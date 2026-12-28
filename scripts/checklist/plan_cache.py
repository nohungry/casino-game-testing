#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""plan_cache.py — 沿用確認過的測法：清單內容沒變的項目，不用每次重新想怎麼測。

用法：
  python3 scripts/checklist/plan_cache.py store   --session <測試階段資料夾>     確認計畫之後：記下這次的測法
  python3 scripts/checklist/plan_cache.py suggest --session <測試階段資料夾>     寫計畫之前：列出可以沿用的

以項目內容的雜湊對應，跟遊戲商無關，所以換一間遊戲商測也能沿用（測法裡的名稱寫成 {遊戲商}）。
項目改過、或它依據的 case 改過，就不沿用。會不會測、不測的原因與原話，每次重新決定，不記。
存在共用資料夾的 plan-cache.json。

最後一行輸出：store 是 {"ok", "stored": 這次記了幾項}；suggest 是 {"ok", "known": {識別碼: 測法}, "unknown": [識別碼]}。
退出碼：0 成功；2 計畫還沒確認，或檔案讀不到（沒有寫入任何東西）。
"""
import os
import sys

import build_snapshot
import common
import plan_approve
from common import Refused

CACHE = "plan-cache.json"
KEPT = ("scope", "kind", "method", "own_test", "expect", "fail_when", "search_places", "needs", "motion", "is_launch")
LINKS = {"derive_from": "derive_from_hashes", "governs": "governs_hashes"}  # 指到其他項目的欄位，存成那些項目的雜湊


def cache_path():
    return os.path.join(common.home_dir(), CACHE)


def read_cache():
    path = cache_path()
    return common.read_json(path) if os.path.exists(path) else {"schema": 1, "items": {}}


def do_store(session, index):
    codes = plan_approve.approved(session)
    if codes:
        return common.fail(codes, labels=plan_approve.LABELS)
    tested = [entry for entry in common.read_session(session, "plan.json")["entries"] if entry["will_test"]]
    with common.locked_home():
        cache = read_cache()
        for entry in tested:
            links = {stored: [index[item]["hash"] for item in entry[field]] for field, stored in LINKS.items()}
            cache["items"][index[entry["id"]]["hash"]] = {**{key: entry[key] for key in KEPT}, **links, "stored_at": common.now_ts()}
        common.write_json_atomic(cache_path(), cache)
    common.emit({"ok": True, "stored": len(tested)})
    return common.EXIT_OK


def do_suggest(session, index):
    cached = read_cache()["items"]
    by_hash = {item["hash"]: item_id for item_id, item in index.items()}
    known, unknown = {}, []
    for item_id, item in index.items():
        record = cached.get(item["hash"])
        if not record or any(link not in by_hash for stored in LINKS.values() for link in record[stored]):
            unknown.append(item_id)
            continue
        links = {field: [by_hash[link] for link in record[stored]] for field, stored in LINKS.items()}
        known[item_id] = {**{key: record[key] for key in KEPT}, **links}
    common.emit({"ok": True, "known": known, "unknown": unknown})
    return common.EXIT_OK


def main(argv=None):
    common.setup_io()
    ap = common.ArgParser(description=__doc__.split("\n")[0])
    actions = ap.add_subparsers(dest="action", required=True)
    for name, do, text in (("store", do_store, "記下這次確認過的測法"), ("suggest", do_suggest, "列出可以沿用的測法")):
        p = actions.add_parser(name, help=text)
        p.add_argument("--session", required=True, help="session_init.py 建立的資料夾")
        p.set_defaults(do=do)
    a = ap.parse_args(argv)
    try:
        return a.do(a.session, build_snapshot.index_items(common.read_session(a.session, "lists", "test-list.json")))
    except Refused as e:
        return common.fail(list(e.args))
    except (OSError, ValueError, KeyError, TypeError) as e:
        return common.fail([f"讀不到 {a.session} 裡的檔案或 {cache_path()}（{type(e).__name__}）"])


if __name__ == "__main__":
    sys.exit(main())
