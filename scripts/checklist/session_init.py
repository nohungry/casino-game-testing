#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""session_init.py — 開始一次清單測試：檢查設定檔與表單連結，建立這次的資料夾。

用法：
  python3 scripts/checklist/session_init.py --env .env --mode regression|new_provider --book <表單連結> [--root reports]

--mode：regression 是回歸測試，new_provider 是新遊戲商。--book：測試人員提供的這間遊戲商的表單（試算表連結）。

做的事：
  1. 檢查設定檔（規則見 config.py）與表單連結；有問題就一次全部列出，不建立任何東西。
     表單不能是全檢表公版那一本：結果會填進表單，公版是大家共用的。
  2. 建立 <root>/checklist-<年月日>-<時分>；已經有同名的資料夾時，名稱後面加 -2、-3…，不動原本的。
  3. 在裡面寫入 config.json（這次的有效設定）與 session.json（建立時間、測試種類、表單、設定檔的位置），
     並建立空的 lists/raw、evidence、audit。

最後一行輸出 {"ok": true, "session": "<資料夾的絕對路徑>"}。
退出碼：0 成功；2 輸入不對（沒有建立任何東西）。
"""
import os
import re
import shutil
import sys

import common
import config

MODES = ("regression", "new_provider")
FOLDERS = ("lists/raw", "evidence", "audit")


def new_folder(root, created_at):
    """建立這次的資料夾並回傳路徑；名稱取自建立時間，同名的已經存在就換下一個編號。"""
    digits = re.sub("[^0-9]", "", created_at)
    name = f"checklist-{digits[:8]}-{digits[8:12]}"
    os.makedirs(root, exist_ok=True)
    number = 1
    while True:
        path = os.path.join(root, name if number == 1 else f"{name}-{number}")
        try:
            os.mkdir(path)
            return path
        except FileExistsError:
            number += 1


def fill_folder(session, effective, info):
    """在新建的資料夾裡建立子資料夾與兩個設定檔。session.json 最後寫：有它的資料夾才算建立完成。"""
    for folder in FOLDERS:
        os.makedirs(os.path.join(session, folder))
    common.write_json_atomic(os.path.join(session, "config.json"), effective)
    common.write_json_atomic(os.path.join(session, "session.json"), info)


def main(argv=None):
    common.setup_io()
    ap = common.ArgParser(description=__doc__.split("\n")[0])
    ap.add_argument("--env", required=True, help="設定檔的位置，檔名是 .env 或 .env.<名稱>")
    ap.add_argument("--mode", required=True, choices=MODES, help="regression 回歸測試；new_provider 新遊戲商")
    ap.add_argument("--book", required=True, help="這間遊戲商的表單（試算表連結）")
    ap.add_argument("--root", default="reports", help="資料夾建立在哪裡（預設 reports）")
    a = ap.parse_args(argv)

    effective, problems = config.load(a.env)
    book = config.sheet_link(a.book)
    if not book:
        problems.append(f"--book：要填試算表的連結，{config.WHICH_LINK}：{config.SHEET_FORM}")
    elif effective and book["book_id"] == effective["template_book"]["id"]:
        problems.append("--book：這是設定檔裡的全檢表公版，不是這間遊戲商的表單；結果會填進表單，請另外提供一本")
    if problems:
        return common.fail(problems)

    created_at = common.now_ts()
    try:
        session = new_folder(a.root, created_at)
    except OSError as e:
        return common.fail([f"--root：沒辦法在 {a.root} 建立資料夾（{e.strerror}）"])
    info = {"schema": 1, "created_at": created_at, "mode": a.mode, "book": {"id": book["book_id"]}, "env_path": common.absolute(a.env)}
    try:
        fill_folder(session, effective, info)
    except OSError as e:
        shutil.rmtree(session, ignore_errors=True)  # 不留下建到一半的資料夾
        return common.fail([f"--root：沒辦法在 {a.root} 寫入檔案（{e.strerror}）"])
    common.emit({"ok": True, "session": common.absolute(session)})
    return common.EXIT_OK


if __name__ == "__main__":
    sys.exit(main())
