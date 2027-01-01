#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""build_snapshot.py — 把讀到的分頁整理成這次要測的清單，存成 lists/test-list.json。之後的程式只認這一份。

用法：
  python3 scripts/checklist/build_snapshot.py --session <測試階段資料夾>

執行前要先用 book_tabs.py 產生 lists/tabs.json，並把裡面 to_capture 與 to_compare 列出的分頁都讀進 lists/raw/。

做的事：
  1. 每一份擷取檔都核對：存檔以後沒有被改過、是 tabs.json 列的那一本試算表的那一個分頁。
  2. 整理全檢表與 test case（分頁規定的樣子見 sheet_parse.py）。不同就停下，列出全部問題。
  3. test case 裡的遊戲商名稱換成 {遊戲商}。公版裡一次都找不到 TEMPLATE_CASES_NAME 那個名稱就停下，
     不會用著別間遊戲商的名稱測。寫法不同、沒有換的列在 near_misses。
  4. 表單與公版都有的全檢表，記下兩邊的差異（vs_template）。
  5. 跟上次確認過的同一種清單比對（diff）。上次的清單存在共用資料夾的 lists-seen.json，確認計畫時才更新。
     這兩種差異不算清單的內容；印確認畫面時會重新比對。

一次測試只用一份 test case：兩間遊戲商的內容（名稱以外）不同時停下，請分開測。

最後一行輸出各份清單的項數與差異筆數。
退出碼：0 成功；2 擷取檔或分頁有問題（沒有寫入任何東西）。
"""
import difflib
import os
import re
import sys

import book_tabs
import common
import sheet_capture
from common import Refused
from shapes import has_shape, is_text
from sheet_parse import VERDICT_LABELS, canonicalise, near_misses, parse_cases, parse_checklist

LISTS_SEEN = "lists-seen.json"
NOT_IN_HASH = ("built_at", "diff", "vs_template", "sha256")  # 每次可能不同、但不影響清單內容的鍵
ALIKE = 0.5  # 內容改過的 case，跟上次的文字至少要這麼像（1 是完全相同），才當成同一項


# ---- 清單存檔的共用函式：其他程式用這些，不自己拆存檔的內容 ----


def content_hash(snapshot):
    """清單內容的雜湊；重算就知道存檔有沒有被改過。"""
    return common.sha256_text(common.canon_sorted({k: v for k, v in snapshot.items() if k not in NOT_IN_HASH}))


def _checklist_entries(type_name, checklist):
    for section, key in (("precheck", "prechecks"), ("item", "items")):
        names = [item["name"] for item in checklist[key]]
        for item in checklist[key]:
            nth = item["id"].rpartition("#")[2]
            label = f"{item['name']}（第 {nth} 個）" if names.count(item["name"]) > 1 else item["name"]
            yield {"id": item["id"], "section": section, "type": type_name, "name": item["name"], "text": item["desc"], "label": label,
                   "hash": item["hash"]}


def _case_entry(case):
    name, path = f"case {case['no']}", "／".join(filter(None, case["path"]))
    return {"id": case["id"], "section": "case", "type": None, "name": name,
            "text": "；".join(filter(None, (path, case["action"], f"預期：{case['expected']}"))),
            "label": f"{name} " + "：".join(filter(None, (path, common.norm(case["action"])))),  # 做法一樣、只差站點或狀態的 case，看路徑才分得出來
            "hash": case["hash"]}


def index_items(snapshot):
    """每一項（事前確認、測試項目、case）依識別碼排好。text 是清單上寫的全部內容；label 是給人看的名稱，一定是一行。"""
    entries = [entry for type_name, checklist in snapshot["checklists"].items() for entry in _checklist_entries(type_name, checklist)]
    if snapshot["cases"]:
        entries += [_case_entry(case) for case in snapshot["cases"]["items"]]
    return {entry["id"]: entry for entry in entries}


def applies(snapshot, item_id, provider):
    """這一項適不適用這間遊戲商：全檢表看類型；case 看這間有沒有用到 test case。"""
    if item_id.startswith("case/"):
        return bool(snapshot["cases"]) and provider["name"] in snapshot["cases"]["sources"]
    return item_id.split("/")[0] == provider["type"]


# ---- 跟上次確認過的清單比對 ----


def _lists_in(snapshot):
    """{清單名稱: {識別碼: {"hash", "label"}}}。清單名稱是 checklist/<類型> 或 cases。"""
    lists = {f"checklist/{type_name}": {} for type_name in snapshot["checklists"]}
    if snapshot["cases"]:
        lists["cases"] = {}
    for item in index_items(snapshot).values():
        name = "cases" if item["section"] == "case" else f"checklist/{item['type']}"
        lists[name][item["id"]] = {"hash": item["hash"], "label": item["label"]}
    return lists


def _is_list_seen(value):
    items = value.get("items") if isinstance(value, dict) else None
    return isinstance(items, dict) and all(has_shape(item, {"hash": is_text, "label": is_text}) for item in items.values())


def lists_seen():
    """上次確認過的各份清單；還沒有這個檔案時是空的。檔案讀不到或壞了就丟 Refused，說出是哪一個檔案。"""
    path = os.path.join(common.home_dir(), LISTS_SEEN)
    if not os.path.exists(path):
        return {"schema": 1, "lists": {}}
    try:
        seen = common.read_json(path)
    except OSError as e:
        raise Refused(f"讀不到 {path}（{e.strerror}）；被別的程式開著的話，關掉後再執行一次")
    except ValueError:
        seen = None
    lists = seen.get("lists") if isinstance(seen, dict) else None
    if not isinstance(lists, dict) or not all(map(_is_list_seen, lists.values())):
        raise Refused(f"{path} 壞了，讀不出上次確認過的清單；把這個檔案改名後再執行一次，清單會當成第一次使用，不列出跟上次的差異")
    return seen


def remember_lists(snapshot):
    """把這次的清單記成「上次確認過的」。只換這次有的清單，其他的留著。確認計畫時才呼叫。"""
    with common.locked_home():
        seen = lists_seen()
        for name, items in _lists_in(snapshot).items():
            seen["lists"][name] = {"confirmed_at": common.now_ts(), "items": items}
        common.write_json_atomic(os.path.join(common.home_dir(), LISTS_SEEN), seen)


def without_number(label):
    """case 的名稱去掉項次。"""
    return re.sub(r"^case \d+ ", "", label)


def _same_cases(before, now):
    """{這次的識別碼: 上次的識別碼}。case 的識別碼是項次，中間刪掉一項，後面的都會往前遞補，所以照內容對，不照識別碼。

    先對內容完全相同的，剩下的（內容改過的）對文字最像的；都不像的不對，就是刪掉的與新增的。
    """
    alike = lambda i, old: difflib.SequenceMatcher(None, without_number(before[old]["label"]), without_number(now[i]["label"]), False).ratio()
    by_hash = {item["hash"]: old for old, item in before.items()}
    pairs = {i: by_hash[item["hash"]] for i, item in now.items() if item["hash"] in by_hash}
    left = [old for old in before if old not in pairs.values()]
    scores = [(alike(i, old), i == old, i, old) for i in now for old in left]
    for score, _, i, old in sorted(scores, reverse=True):  # 一樣像的，項次沒變的優先
        if score >= ALIKE and i not in pairs and old not in pairs.values():
            pairs[i] = old
    return pairs


def _changes(name, before, now):
    """一份清單跟上次確認過的差在哪裡。before 與 now 是 _lists_in() 的格式。"""
    pairs = _same_cases(before, now) if name == "cases" else {i: i for i in now if i in before}
    same = {i: (pairs[i], before[pairs[i]]) for i in now if i in pairs}
    return {
        "first_use": False,
        "added": [i for i in now if i not in pairs],
        "removed": [{"id": old, "label": item["label"]} for old, item in before.items() if old not in pairs.values()],
        "changed": {i: item["label"] for i, (_, item) in same.items() if item["hash"] != now[i]["hash"]},
        "renumbered": [i for i, (old, item) in same.items() if i != old and item["hash"] == now[i]["hash"]],
    }


def compare_with_last_time(snapshot):
    seen = lists_seen()["lists"]
    return {name: _changes(name, seen[name]["items"], items) if name in seen else {"first_use": True} for name, items in _lists_in(snapshot).items()}


# ---- 由擷取檔產生清單 ----


def read_capture(session, entry):
    """tabs.json 列的一個分頁的擷取檔；沒有讀過、被改過、或是別的分頁，都擋下。"""
    capture, problems = sheet_capture.load_capture(os.path.join(session, "lists", "raw", entry["key"] + ".json"))
    if problems:
        raise Refused(*problems)
    if capture["kind"] != "sheet" or (capture["book_id"], capture["gid"]) != (entry["book_id"], entry["gid"]):
        raise Refused(f"lists/raw/{entry['key']}.json 是另一個分頁的內容，要重新讀取")
    return capture


def about_source(entry, capture):
    """這份清單從哪裡讀來的。"""
    return {
        "source_key": entry["key"],
        "from": entry["from"],
        "source": capture["source"],
        "book_id": capture["book_id"],
        "gid": capture["gid"],
        "tab_name": entry["tab_name"],
        "capture_sha256": capture["sha256"],
        "hidden_rows": capture["hidden_rows"],
        "hidden_known": capture["hidden_known"],
    }


def parsed_or_refused(entry, result):
    parsed, problems = result
    if problems:
        raise Refused(*(f"{entry['tab_name'] or 'test case 公版'}：{problem}" for problem in problems))
    return parsed


def read_checklist(session, entry, type_name):
    capture = read_capture(session, entry)
    return {**about_source(entry, capture), **parsed_or_refused(entry, parse_checklist(capture, type_name))}


def providers_without_column(checklist, names, platform):
    """分頁裡沒有這個平台的欄位的遊戲商。"""
    have = {column["provider"].lower() for column in checklist["columns"] if column["platform"].upper() == platform}
    return [name for name in names if common.norm(name).lower() not in have]


def difference(checklist, template):
    """表單的全檢表跟公版差在哪些項目（名稱）。"""
    book, other = ({item["id"]: item for item in c["prechecks"] + c["items"]} for c in (checklist, template))
    return {
        "only_in_book": [item["name"] for i, item in book.items() if i not in other],
        "only_in_template": [item["name"] for i, item in other.items() if i not in book],
        "changed": [item["name"] for i, item in book.items() if i in other and other[i]["hash"] != item["hash"]],
    }


def differences(session, snapshot, tabs):
    """這次的清單跟上次確認過的（diff）、跟公版（vs_template）差在哪裡。"""
    templates = {entry["key"]: entry for entry in tabs["to_compare"]}
    vs_template = {type_name: difference(checklist, read_checklist(session, templates[key], type_name))
                   for type_name, checklist in snapshot["checklists"].items() if (key := f"template-checklist-{type_name}") in templates}
    return {"diff": compare_with_last_time(snapshot), "vs_template": vs_template}


def other_spellings(items, name):
    """各項 case 裡寫法不同、沒有換掉的遊戲商名稱。"""
    texts = ((item["id"], field, text) for item in items
             for field, texts in (("path", item["path"]), ("action", [item["action"]]), ("expected", [item["expected"]])) for text in texts)
    return [{"id": i, "field": field, "text": found} for i, field, text in texts for found in near_misses(text, name)]


def read_cases(session, entry, provider, template_name):
    """一間遊戲商的 test case，回傳（各項 case, 來源）。template_name 是 case 公版裡寫的遊戲商名稱；沒有就是 None。"""
    capture = read_capture(session, entry)
    from_template = entry["from"] == "template_cases"
    names = [name for name in ([template_name] if from_template else [provider, template_name]) if name]
    parsed = parsed_or_refused(entry, parse_cases(capture, names))
    if from_template and template_name and not parsed["replaced"][template_name]:
        raise Refused(f"case 公版裡找不到設定檔 TEMPLATE_CASES_NAME 寫的「{template_name}」，沒辦法換成「{provider}」；請核對公版裡寫的名稱")
    left_over = 0
    if not from_template and template_name and template_name.lower() != provider.lower():
        left_over = parsed["replaced"][template_name]
    items = parsed.pop("items")
    source = {
        **about_source(entry, capture),
        **parsed,
        "leftover_template_name": left_over,
        "near_misses": other_spellings(items, template_name) if template_name else [],
    }
    return items, source


def one_case_list(lists):
    """各遊戲商的 test case 必須是同一份。lists 是 {遊戲商: 各項 case}。"""
    same = {name: [(case["id"], case["hash"]) for case in cases] for name, cases in lists.items()}
    first = next(iter(lists))
    for name in lists:
        if same[name] != same[first]:
            raise Refused(f"「{first}」與「{name}」的 test case 內容不同，請分開測")
    return lists[first]


def _read_inputs(session):
    """（tabs.json 的內容, 裡面要讀的分頁依名稱排好, 設定檔的 case 公版）。"""
    try:
        tabs = common.read_session(session, "lists", "tabs.json")
        template_cases = common.read_session(session, "config.json")["template_cases"] or {}
        entries = {entry["key"]: entry for entry in tabs["to_capture"] + tabs["to_compare"]}
        now = book_tabs.build(session, tabs["providers"])
    except (OSError, ValueError, LookupError, TypeError, AttributeError) as e:
        raise Refused(f"--session：{session} 裡的檔案不完整，要先執行 book_tabs.py（{type(e).__name__}）")
    if common.canon_sorted(now) != common.canon_sorted(tabs):
        raise Refused("表單或公版的分頁清單重新讀過，跟 tabs.json 不同；先再執行一次 book_tabs.py")
    return tabs, entries, template_cases


def read_lists(session):
    """現在讀到的分頁整理成的清單內容，不含產生的時間與跟其他清單的差異。"""
    tabs, entries, template_cases = _read_inputs(session)

    checklists = {}
    for type_name in tabs["types"]:
        checklist = read_checklist(session, entries[f"checklist-{type_name}"], type_name)
        names = [p["name"] for p in tabs["providers"] if p["type"] == type_name]
        checklists[type_name] = {**checklist, "providers_without_column": providers_without_column(checklist, names, common.platform_of(session))}

    case_lists, sources = {}, {}
    for provider in tabs["cases"]:
        entry = entries["cases-" + common.safe_name(provider)]
        case_lists[provider], sources[provider] = read_cases(session, entry, provider, template_cases.get("name"))
    cases = None
    if case_lists:
        items = one_case_list(case_lists)
        cases = {"items": items, "list_sha256": common.sha256_text(common.canon([[case["id"], case["hash"]] for case in items])), "sources": sources}

    return {"schema": 1, "verdict_labels": VERDICT_LABELS, "checklists": checklists, "cases": cases}


def is_current(session, snapshot):
    """清單存檔是不是照現在讀到的分頁產生的。遊戲商或分頁改過、沒有重新產生清單時，少掉的項目在存檔裡看不出來。"""
    try:
        return content_hash(read_lists(session)) == content_hash(snapshot)
    except Refused:
        return False


def build(session):
    """lists/test-list.json 的內容。"""
    snapshot = read_lists(session)
    tabs = common.read_session(session, "lists", "tabs.json")
    return {**snapshot, "built_at": common.now_ts(), **differences(session, snapshot, tabs), "sha256": content_hash(snapshot)}


def counts(snapshot):
    """各份清單的項數，以及跟上次比的差異筆數。"""
    result = {type_name: {"items": len(c["items"]), "prechecks": len(c["prechecks"]), "hidden_rows": len(c["hidden_rows"])}
              for type_name, c in snapshot["checklists"].items()}
    result["cases"] = len(snapshot["cases"]["items"]) if snapshot["cases"] else None
    diff_counts = {name: diff if diff["first_use"] else {key: len(diff[key]) for key in ("added", "removed", "changed", "renumbered")}
                   for name, diff in snapshot["diff"].items()}
    return {"counts": result, "diff_counts": diff_counts}


def main(argv=None):
    common.setup_io()
    ap = common.ArgParser(description=__doc__.split("\n")[0])
    ap.add_argument("--session", required=True, help="session_init.py 建立的資料夾")
    a = ap.parse_args(argv)
    try:
        snapshot = build(a.session)
    except Refused as e:
        return common.fail(list(e.args))
    path = os.path.join(a.session, "lists", "test-list.json")
    try:
        common.write_json_atomic(path, snapshot)
    except OSError as e:
        return common.fail([f"寫不進 {path}（{e.strerror}）"])
    common.emit({"ok": True, **counts(snapshot)})
    return common.EXIT_OK


if __name__ == "__main__":
    sys.exit(main())
