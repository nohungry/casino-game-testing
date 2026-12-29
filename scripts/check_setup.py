#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""check_setup.py — 檢查這台電腦裝好沒有、還缺什麼、怎麼補。下載這個工具以後先執行它。

用法：
  python3 scripts/check_setup.py          只檢查，不改任何東西
  python3 scripts/check_setup.py --fix    順便做可以自動做的（已經有的檔案不會蓋掉）：
      - 沒有 .mcp.json 時，從範本複製
      - .mcp.json 少了需要的瀏覽器時，從範本補上那一段；同時開的瀏覽器沒有 --isolated 時補上。其他內容不變
      - 啟用進版前的敏感資料掃描（git 的 core.hooksPath）

每一項印「可以」或「還缺」；還缺的下一行寫怎麼做。程式看不到的事列在最後，要自己確認。
設定檔（.env）不用自己填：第一次執行 /test-checklist 時，AI 會問公版與站點，再用 sites.py 寫進去。填的值不會印出來。
退出碼：0 都可以；1 還缺東西。
"""
import json
import os
import re
import shutil
import subprocess
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
MIN_PYTHON = (3, 12)
# runs.py 的 BROWSERS（同時跑幾站，就用前幾個）與看手機版的 playwright-mobile。這支程式在舊的 Python 也要能執行，所以不能 import runs
SERVERS = ("playwright", "playwright-2", "playwright-3", "playwright-4", "playwright-mobile")
ISOLATED = "--isolated"  # 各開各的瀏覽器資料；沒有的話，同時開的幾個會搶同一份，後開的開不起來。平常用的 playwright 不加，登入才留得住
FIX = "python3 scripts/check_setup.py --fix"
RESTART = "改過 .mcp.json，要關掉 Claude Code 再開一次才會生效"

# 各系統的安裝指令：Windows（PowerShell）、macOS、Linux
# Mac：brew 的 python@3.13 不會給 python3 這個指令，要另外把它的資料夾加進 PATH，再重開終端機
INSTALL_PYTHON = {"win32": "winget install Python.Python.3.13",
                  "darwin": "brew install python@3.13 && echo 'export PATH=\"$(brew --prefix python@3.13)/libexec/bin:$PATH\"' >> ~/.zprofile（做完重開終端機）",
                  "linux": "用系統的套件工具安裝 Python 3.12 以上"}
INSTALL_NODE = {"win32": "winget install OpenJS.NodeJS.LTS", "darwin": "brew install node", "linux": "用 nvm 安裝：https://github.com/nvm-sh/nvm"}
NAME_PYTHON3 = {"win32": "Copy-Item (Get-Command python).Source (Join-Path (Split-Path (Get-Command python).Source) python3.exe)"}
# Windows 的 PowerShell 預設不准執行 npx 的 .ps1，要打 npx.cmd
INSTALL_BROWSER = ("npx.cmd" if sys.platform == "win32" else "npx") + " -y @playwright/mcp@latest install-browser chromium"
BROWSERS = {"win32": "~/AppData/Local/ms-playwright", "darwin": "~/Library/Caches/ms-playwright", "linux": "~/.cache/ms-playwright"}

NOT_SEEN = (
    "Chrome 裝了 Claude in Chrome 擴充功能，而且登入的 Google 帳號可以編輯遊戲商的表單（讀表單、填結果、登記 Bug 都用它）。",
    "要上傳 Bug 截圖的話，那個 Google 帳號可以上傳檔案到放截圖的雲端資料夾。",
)
NEXT = "下一步：在這個資料夾開啟 Claude Code，輸入 /test-checklist"


def for_here(commands):
    return commands.get(sys.platform, commands.get("linux"))


def version_of(command):
    """執行「<指令> --version」得到的版本，例如 (3, 13, 5)；沒有這個指令、或執行不了，是 None。"""
    path = shutil.which(command)
    if not path:
        return None
    try:
        done = subprocess.run([path, "--version"], stdout=subprocess.PIPE, stderr=subprocess.STDOUT, timeout=60)
    except (OSError, subprocess.TimeoutExpired):
        return None
    found = re.search(rb"(\d+)\.(\d+)(?:\.(\d+))?", done.stdout)
    return tuple(int(part or 0) for part in found.groups()) if done.returncode == 0 and found else None


def shown(version):
    return ".".join(map(str, version[:2]))


# ---- 每一項檢查：回傳（說明, 怎麼補）；可以的時候怎麼補是 None ----


def check_python(root, fix):
    """指令與 hook 都寫 python3，所以看的是這個名稱，不是現在執行的這一個。"""
    version = version_of("python3")
    if version and version >= MIN_PYTHON:
        return f"Python {shown(version)}", None
    if version:
        return f"python3 是 {shown(version)}，要 {shown(MIN_PYTHON)} 以上", for_here(INSTALL_PYTHON)
    if sys.version_info >= MIN_PYTHON and for_here(NAME_PYTHON3):  # Windows 的安裝程式只給 python，沒有 python3
        return "有 Python，但沒有 python3 這個指令", for_here(NAME_PYTHON3)
    return "沒有 python3 這個指令", for_here(INSTALL_PYTHON)


def check_node(root, fix):
    version = version_of("node")
    if version and version_of("npx"):
        return f"Node.js {shown(version)}", None
    return "沒有 Node.js（node、npx）", for_here(INSTALL_NODE)


def read_servers(path):
    """MCP 設定檔裡的各個伺服器；讀不懂是 None。"""
    try:
        with open(path, encoding="utf-8-sig") as f:
            servers = json.load(f)["mcpServers"]
    except (ValueError, KeyError, TypeError):
        return None
    return servers if isinstance(servers, dict) and all(isinstance(server, dict) for server in servers.values()) else None


def arguments_of(server):
    return server.get("args") or []


def lacking(servers):
    """（少了哪幾個瀏覽器, 哪幾個沒有 --isolated）。"""
    absent = [name for name in SERVERS if name not in servers]
    return absent, [name for name in SERVERS if name != "playwright" and name in servers and ISOLATED not in arguments_of(servers[name])]


def complete_servers(path, servers, example):
    """補上缺的瀏覽器與 --isolated。自己指定過瀏覽器位置的（WSL），補上的瀏覽器也用同一個。"""
    absent, shared = lacking(servers)
    own = arguments_of(servers.get("playwright", {}))
    at = own.index("--executable-path") if "--executable-path" in own else len(own)
    for name in absent:
        servers[name] = dict(example[name], args=example[name]["args"] + own[at:at + 2])
    for name in shared:
        servers[name]["args"] = arguments_of(servers[name]) + [ISOLATED]
    with open(path, encoding="utf-8-sig") as f:
        whole = json.load(f)
    whole["mcpServers"] = servers
    with open(path, "w", encoding="utf-8", newline="\n") as f:
        json.dump(whole, f, ensure_ascii=False, indent=2)
        f.write("\n")


def check_mcp(root, fix):
    path, example = os.path.join(root, ".mcp.json"), os.path.join(root, ".mcp.json.example")
    if not os.path.exists(path):
        if not fix:
            return "沒有 .mcp.json（AI 用的瀏覽器設定）", FIX
        shutil.copyfile(example, path)
        return f"瀏覽器設定 .mcp.json（剛從範本複製。{RESTART}）", None
    servers = read_servers(path)
    if servers is None:
        return ".mcp.json 讀不懂", "改成正確的 JSON，或把它刪掉再執行 " + FIX
    absent, shared = lacking(servers)
    missing = "、".join(absent + [f"{name} 的 {ISOLATED}" for name in shared])
    if not missing:
        return "瀏覽器設定 .mcp.json", None
    if not fix:
        return f".mcp.json 少了 {missing}", FIX
    complete_servers(path, servers, read_servers(example))
    return f"瀏覽器設定 .mcp.json（剛補上 {missing}。{RESTART}）", None


def check_browser(root, fix):
    folder = os.environ.get("PLAYWRIGHT_BROWSERS_PATH") or os.path.expanduser(for_here(BROWSERS))
    if os.path.isdir(folder) and any(name.startswith("chromium-") for name in os.listdir(folder)):
        return "Playwright 的瀏覽器（開不起來、說找不到瀏覽器時，再執行一次：" + INSTALL_BROWSER + "）", None
    return "沒有 Playwright 的瀏覽器", INSTALL_BROWSER


def check_env(root, fix):
    """設定檔由 AI 問了以後寫，沒有填不算缺。"""
    done = subprocess.run([sys.executable, os.path.join(ROOT, "scripts", "checklist", "sites.py"), "list", "--dir", root],
                          stdout=subprocess.PIPE, stderr=subprocess.DEVNULL)
    result = json.loads((done.stdout.decode("utf-8").splitlines() or ["{}"])[-1])
    sites = [site for site in result.get("sites", []) if not site["problems"]]
    if sites and result["templates"]["ready"]:
        return f"設定檔（公版，與 {len(sites)} 站）", None
    return "設定檔還沒有填好；第一次執行 /test-checklist 時會問，不用自己填", None


def check_hooks(root, fix):
    git = ["git", "-C", root, "config"]
    now = subprocess.run(git + ["core.hooksPath"], stdout=subprocess.PIPE, stderr=subprocess.DEVNULL).stdout.decode("utf-8").strip()
    if now != "hooks" and fix and subprocess.run(git + ["core.hooksPath", "hooks"], stderr=subprocess.DEVNULL).returncode == 0:
        now = "hooks"
    return ("進版前的敏感資料掃描", None) if now == "hooks" else ("還沒啟用進版前的敏感資料掃描", FIX)


CHECKS = (check_python, check_node, check_browser, check_mcp, check_env, check_hooks)


def main(argv=None):
    sys.stdout.reconfigure(encoding="utf-8")
    arguments = sys.argv[1:] if argv is None else argv
    if arguments not in ([], ["--fix"]):
        print(__doc__)
        return 1
    if not shutil.which("git"):
        print("還缺　沒有 git\n　　　怎麼做：安裝 git：https://git-scm.com/downloads")
        return 1
    missing = 0
    for check in CHECKS:
        about, how = check(ROOT, bool(arguments))
        print(f"{'還缺' if how else '可以'}　{about}")
        if how:
            missing += 1
            print(f"　　　怎麼做：{how}")
    print("\n程式看不到，請自己確認：")
    for each in NOT_SEEN:
        print(f"  - {each}")
    print(f"\n還缺 {missing} 項。照上面做完，再執行一次。" if missing else f"\n都可以了。{NEXT}")
    return 1 if missing else 0


if __name__ == "__main__":
    sys.exit(main())
