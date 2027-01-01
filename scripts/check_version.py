#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""check_version.py — 檢查這個工具是不是最新的版本。每次測試以前執行一次，不管是誰的帳號、哪一台電腦。

用法：python3 scripts/check_version.py

跟 GitHub 上主要的分支（main）比；現在停在別的分支，也跟那個分支在 GitHub 上的內容比。還沒上傳到 GitHub 的更新看不到。
只檢查，不改任何檔案。最後一行是 JSON：
  latest  true 是最新；false 有更新還沒拿；null 查不到
  behind  差幾個更新
  branch  現在的分支
  update  怎麼更新：照順序執行的指令。是空的，表示不能直接更新
  say     要告訴測試人員的話；是最新時是 null
退出碼：0 是最新；1 不是最新；2 查不到。
"""
import json
import os
import shutil
import signal
import subprocess
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
SECONDS = 20  # 最多等 GitHub 幾秒
# 要登入才連得上的，直接當成連不上：不跳出視窗，也不停下來等人輸入
QUIET = {"GIT_TERMINAL_PROMPT": "0", "GCM_INTERACTIVE": "never", "GIT_ASKPASS": "", "SSH_ASKPASS": "", "GIT_SSH_COMMAND": "ssh -oBatchMode=yes"}
HEADS = "refs/heads/"


class Unknown(Exception):
    """查不到是不是最新的版本；內容是原因。"""


def git(root, *arguments, seconds=None):
    """git 的輸出；失敗是 None。seconds 秒還沒做完就停掉，當成查不到。"""
    process = subprocess.Popen(["git", "-C", root, *arguments], stdin=subprocess.DEVNULL, stdout=subprocess.PIPE,
                               stderr=subprocess.DEVNULL, env=dict(os.environ, **QUIET), start_new_session=True)
    try:
        out = process.communicate(timeout=seconds)[0]
    except subprocess.TimeoutExpired:
        # git 會另外開程式去下載：整組一起停，只停 git 的話那一個會一直留著
        if sys.platform == "win32":
            subprocess.run(["taskkill", "/F", "/T", "/PID", str(process.pid)], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
        else:
            os.killpg(process.pid, signal.SIGKILL)
        process.communicate()
        raise Unknown("GitHub 太久沒有回應")
    return out.decode("utf-8", "replace").strip() if process.returncode == 0 else None


def on_github(root, seconds):
    """GitHub 上（主要的分支, {分支: 最新的提交}）。"""
    listed = git(root, "ls-remote", "--symref", "origin", "HEAD", HEADS + "*", seconds=seconds)
    default, tips = "main", {}
    for line in (listed or "").splitlines():
        what, name = line.split("\t")
        if what.startswith("ref: " + HEADS):
            default = what[len("ref: " + HEADS):]
        elif name.startswith(HEADS):
            tips[name[len(HEADS):]] = what
    if default not in tips:
        raise Unknown("連不上 GitHub")
    return default, tips


def lacking(root, here, *there):
    """there 有、here 沒有的更新有幾個。合併用的提交沒有新的內容，不算。"""
    return int(git(root, "rev-list", "--count", "--no-merges", *there, "--not", here))


def how_to_update(root, default, own):
    """拿到最新的要執行哪些指令；不能直接更新是空的。用的都是 git 自己會擋的做法：改過的檔案會被蓋掉時，它不做。"""
    main = "origin/" + default
    if own and git(root, "merge-base", "--is-ancestor", "HEAD", "origin/" + own) is not None and not lacking(root, "origin/" + own, main):
        return [f"git merge --ff-only origin/{own}"]
    if own == default or lacking(root, main, "HEAD"):
        return []
    # 現在的分支沒有自己的內容（已經合併）：換到主要的分支
    if git(root, "rev-parse", "--verify", HEADS + default) is None:
        return [f"git switch -c {default} {main}"]
    return [f"git fetch . {main}:{default}", f"git switch {default}"]


def look(root, branch, seconds):
    default, tips = on_github(root, seconds)
    own = (git(root, "rev-parse", "--abbrev-ref", "@{upstream}") or "").partition("origin/")[2] or branch
    own = own if own in tips else None  # 只有這台電腦有的分支、在 GitHub 上刪掉的分支：只跟主要的分支比
    names = sorted({default, own or default})
    if any(git(root, "rev-parse", "--verify", "refs/remotes/origin/" + name) != tips[name] for name in names):
        if git(root, "fetch", "--quiet", "--no-tags", "origin", *(f"+{HEADS}{name}:refs/remotes/origin/{name}" for name in names), seconds=seconds) is None:
            raise Unknown("連不上 GitHub")
    behind = lacking(root, "HEAD", *(tips[name] for name in names))
    if not behind:
        return {"latest": True, "behind": 0, "branch": branch, "update": [], "say": None}
    update = how_to_update(root, default, own)
    ask = "要先更新再測，還是用現在的版本測？" if update else "現在的分支有自己的內容，不能直接更新，要請維護這個工具的人合併。要先用現在的版本測嗎？"
    return {"latest": False, "behind": behind, "branch": branch, "update": update, "say": f"這個工具有新的版本，這台電腦差 {behind} 個更新。{ask}"}


def check(root=ROOT, seconds=SECONDS):
    """檢查一次。回傳的內容寫在最上面的說明。"""
    branch = None
    try:
        if not shutil.which("git"):
            raise Unknown("這台電腦沒有 git")
        top = git(root, "rev-parse", "--show-toplevel")
        if not top or not os.path.samefile(top, root):
            raise Unknown("這個資料夾不是用 git 下載的")
        branch = git(root, "branch", "--show-current") or None
        return look(root, branch, seconds)
    except Unknown as why:
        return {"latest": None, "behind": None, "branch": branch, "update": [], "say": f"查不到這個工具是不是最新的版本：{why}。"}


def main():
    sys.stdout.reconfigure(encoding="utf-8")
    found = check()
    print(json.dumps(found, ensure_ascii=False))
    return {True: 0, False: 1, None: 2}[found["latest"]]


if __name__ == "__main__":
    sys.exit(main())
