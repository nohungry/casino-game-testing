#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""SessionStart hook：開始對話時，列出按清單測試還沒改回的後台設定，給使用者與 Claude 都看到。

內容由 scripts/checklist/settings.py remind 產生。都改回了就什麼都不輸出；執行不了時用一行說明，不擋住開始對話（一律用代碼 0 結束）。
"""
import json
import os
import subprocess
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
COMMAND = [sys.executable, "-X", "utf8", os.path.join(ROOT, "scripts", "checklist", "settings.py"), "remind"]


def reminder():
    """要給人看的文字；沒有要提醒的是空字串。"""
    try:
        done = subprocess.run(COMMAND, stdin=subprocess.DEVNULL, stdout=subprocess.PIPE, stderr=subprocess.PIPE, timeout=30)
        text, error = (each.decode("utf-8", "replace").strip() for each in (done.stdout, done.stderr))
        if done.returncode == 0:
            return text
        why = error.splitlines()[-1] if error else f"代碼 {done.returncode}"
    except (OSError, subprocess.SubprocessError) as e:
        why = str(e)
    return f"看不到後台有沒有還沒改回的設定：{why}。按清單測試以前，先執行 python3 scripts/checklist/settings.py remind 看一次。"


def main():
    text = reminder()
    if text:
        print(json.dumps({"systemMessage": text, "hookSpecificOutput": {"hookEventName": "SessionStart", "additionalContext": text}}))


if __name__ == "__main__":
    main()
