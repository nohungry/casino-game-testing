#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""plan_cache.py — 沿用確認過的測法：清單內容沒變的項目，不用每次重新想怎麼測。

用法：
  python3 scripts/checklist/plan_cache.py store   --session <測試階段資料夾>     確認計畫之後：記下這次的測法
  python3 scripts/checklist/plan_cache.py suggest --session <測試階段資料夾>     寫計畫之前：列出可以沿用的

以項目內容的雜湊對應，跟遊戲商無關，所以換一間遊戲商測也能沿用（測法裡的名稱寫成 {遊戲商}）。
項目改過、或它依據的 case 改過，就不沿用。會不會測、不測的原因與原話，每次重新決定，不記。
文字裡寫了這次的遊戲名稱、帳號或入口編號的測法也不記：換一間遊戲商照用，會去測別間的東西。
記的是測試人員確認的那一份計畫（plan-approved.json，plan_approve.py 在確認時另存）：確認以後改過的做法、預期，沒有人看過，不記。
存在共用資料夾的 plan-cache.json。

最後一行輸出：store 是 {"ok", "stored": 這次記了幾項, "not_stored": {識別碼: [寫到的名稱]}}；suggest 是 {"ok", "known": {識別碼: 測法}, "unknown": [識別碼]}。
退出碼：0 成功；2 計畫還沒確認、確認時的計畫找不到或被改過，或檔案讀不到（沒有寫入任何東西）。
"""
import os
import sys

import build_snapshot
import common
import plan_approve
import plan_validate
from common import Refused

CACHE = "plan-cache.json"
APPROVED_PLAN = "plan-approved.json"  # plan_approve.py 在確認時另存的整份計畫
KEPT = ("scope", "kind", "method", "own_test", "expect", "fail_when", "search_places", "needs", "motion", "is_launch")
LINKS = {"derive_from": "derive_from_hashes", "governs": "governs_hashes"}  # 指到其他項目的欄位，存成那些項目的雜湊


def cache_path():
    return os.path.join(common.home_dir(), CACHE)


def read_cache():
    path = cache_path()
    return common.read_json(path) if os.path.exists(path) else {"schema": 1, "items": {}}


def names_of_this_run(plan, accounts):
    """只有這一次才對的名稱：這次的遊戲、入口編號、會員與代理的帳號。只有一個字的不算，會比對到別的字。"""
    names = [game["name"] for provider in plan["providers"] for game in provider["games"]]
    names += [entrance["id"] for provider in plan["providers"] for entrance in provider["entrances"]]
    names += [name for member in plan["members"] for name in (member["name"], member["agent"]) if name]
    return [name for name in dict.fromkeys([*names, *accounts]) if len(name) > 1]


def named_in(entry, names):
    """這一項的文字寫到 names 的哪幾個，照 names 的順序。"""
    times = [build_snapshot.canonicalise(text, names)[1] for text in plan_validate.texts_written(entry)]
    return [name for name in names if any(found.get(name) for found in times)]


def approved_plan(session):
    """測試人員確認的那一份計畫。

    確認以後還可以改做法、預期這些文字，不用重新確認；那些字測試人員沒有看過，不能記成確認過的測法，所以取確認時另存的那一份。
    沒有那個檔的資料夾（確認時還不會另存）用 plan.json。不論取哪一份，都要是確認紀錄記下的那一份計畫（plan_sha256），不是就丟 Refused。
    """
    path = os.path.join(session, APPROVED_PLAN)
    plan = common.read_json(path) if os.path.exists(path) else common.read_session(session, "plan.json")
    if common.sha256_text(common.canon_sorted(plan)) != common.read_session(session, plan_approve.RECORD)["plan_sha256"]:
        raise Refused(f"{path if os.path.exists(path) else os.path.join(session, 'plan.json')} 不是測試人員確認的那一份計畫（確認後不見了或被改過），"
                      "沒有記下任何測法：重新印確認畫面、請測試人員確認以後再執行")
    return plan


def do_store(session, index):
    codes = plan_approve.approved(session)
    if codes:
        return common.fail(codes, labels=plan_approve.LABELS)
    plan, accounts = approved_plan(session), common.read_session(session, "config.json")["test_accounts"] or []
    names, tested = names_of_this_run(plan, accounts), [entry for entry in plan["entries"] if entry["will_test"]]
    only_here = {entry["id"]: found for entry in tested if (found := named_in(entry, names))}
    general = [entry for entry in tested if entry["id"] not in only_here]
    with common.locked_home():
        cache = read_cache()
        for entry in general:
            links = {stored: [index[item]["hash"] for item in entry[field]] for field, stored in LINKS.items()}
            cache["items"][index[entry["id"]]["hash"]] = {**{key: entry[key] for key in KEPT}, **links, "stored_at": common.now_ts()}
        common.write_json_atomic(cache_path(), cache)
    for item_id, found in only_here.items():
        print(f"沒有記 {item_id} 的測法：裡面寫了這次的 {'、'.join(found)}，換一間遊戲商就不對，下次要重新寫", file=sys.stderr)
    common.emit({"ok": True, "stored": len(general), "not_stored": only_here})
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
