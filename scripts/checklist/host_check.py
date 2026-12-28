#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""host_check.py — 核對瀏覽器現在的前台、後台主機名，是不是這次設定檔寫的那兩個。

用法：
  python3 scripts/checklist/host_check.py --session <測試階段資料夾> --front-host <主機名> --admin-host <主機名>

查看大廳或後台之前先執行。兩個主機名從瀏覽器分頁的網址讀出，去掉頭尾空白、轉成小寫後，要跟資料夾裡 config.json 的完全相同；
任何一個不同就停下，不要繼續操作。

最後一行輸出 {"ok": true}，或 {"ok": false, "problems": ["host_changed"]}。
退出碼：0 相同；1 不同；2 輸入不對（例如讀不到 config.json）。
"""
import os
import sys

import common


def host_problems(session, front_host, admin_host):
    """兩個主機名都跟設定檔相同時回傳 []，否則回傳 ["host_changed"]。"""
    site = common.read_json(os.path.join(session, "config.json"))["site"]
    seen = [host.strip().lower() for host in (front_host, admin_host)]
    return [] if seen == [site["front_host"], site["admin_host"]] else ["host_changed"]


def main(argv=None):
    common.setup_io()
    ap = common.ArgParser(description=__doc__.split("\n")[0])
    ap.add_argument("--session", required=True, help="session_init.py 建立的資料夾")
    ap.add_argument("--front-host", required=True, help="前台分頁網址裡的主機名")
    ap.add_argument("--admin-host", required=True, help="後台分頁網址裡的主機名")
    a = ap.parse_args(argv)
    try:
        problems = host_problems(a.session, a.front_host, a.admin_host)
    except (OSError, ValueError, KeyError, TypeError):
        return common.fail([f"--session：讀不到 {a.session} 裡的 config.json"])
    if problems:
        print("瀏覽器的前台或後台主機名跟這次的設定檔不同，先不要操作", file=sys.stderr)
        return common.fail(problems, common.EXIT_FAIL)
    common.emit({"ok": True})
    return common.EXIT_OK


if __name__ == "__main__":
    sys.exit(main())
