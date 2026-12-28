#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""book_tabs.py — 看測試人員給的表單有哪些分頁：已經有的讀表單，沒有的改讀公版，並列出要新增哪些。

用法：
  python3 scripts/checklist/book_tabs.py --session <測試階段資料夾> --provider <遊戲商>:<類型> [--provider …]

執行前要先讀好兩份分頁清單，存在 lists/raw/：index-book.json（表單）、index-template.json（全檢表公版）。

規則：
  - 全檢表分頁：名稱是類型名稱，後面可以有「遊戲」兩個字。
  - 投注紀錄分頁：投注紀錄、投注記錄、下注紀錄、下注記錄都算。Buglist 不分大小寫，可以有空格。
  - test case 分頁：名稱以「測試案例」開頭，後面是遊戲商名稱（例如 測試案例-甲）。名稱照字面比對，不分大小寫。
    對不上這次任何一間遊戲商的，列在 unmatched_case_tabs，不使用。
  - 只寫「測試案例」、沒有遊戲商名稱的分頁：這次只有一間遊戲商會用到 test case 時就是它的；看不出是誰的就停下。
  - 哪些類型有 case 公版，由設定檔的 TEMPLATE_CASES_TYPES 決定。
  - 兩間遊戲商的名稱只差大小寫、空格或括號等符號時，分不出檔案與分頁是哪一間的，要分開測。

結果寫進 lists/tabs.json：to_capture 是接下來要讀的分頁，to_compare 是表單與公版都有、要拿來比對差異的公版分頁，
to_create 是表單缺少的分頁（這一版只列出，不寫入表單）。

最後一行輸出 tabs.json 的內容加上 "ok": true。
退出碼：0 成功；2 輸入不對，或分頁對不起來（沒有寫入任何東西）。
"""
import os
import re
import sys

import common
import sheet_capture
from common import Refused

BET_RECORD_NAMES = ("投注紀錄", "投注記錄", "下注紀錄", "下注記錄")
CASE_TAB = "測試案例"
LABEL_SEPARATORS = re.compile(r"[ \-－_()（）:：]")


def tab_label(text):
    """分頁名稱去掉「測試案例」之後，或遊戲商名稱，去掉空格與括號等分隔符號的樣子，用來互相比對。"""
    return LABEL_SEPARATORS.sub("", common.norm(text)).lower()


def hard_to_tell_apart(one, other):
    """兩個名稱的檔名會相同（Windows 的檔名不分大小寫），或同一個分頁名稱兩間都對得上。"""
    same_file = common.safe_name(one).lower() == common.safe_name(other).lower()
    return same_file or tab_label(one) == tab_label(other) != ""


def parse_providers(values):
    """--provider 的值變成 [{"name", "type"}…]；不合規定的一次全部列出。"""
    providers, problems = [], []
    for value in values:
        name, separator, type_name = (common.norm(part) for part in value.rpartition(":"))
        alike = next((p["name"] for p in providers if hard_to_tell_apart(p["name"], name)), None)
        if not separator or not name:
            problems.append(f"--provider 要寫成 <遊戲商>:<類型>：{value}")
        elif type_name not in common.TYPES:
            problems.append(f"沒有「{type_name}」這個類型，只能是：{'、'.join(common.TYPES)}")
        elif any(p["name"] == name for p in providers):
            problems.append(f"遊戲商「{name}」寫了不只一次")
        elif alike:
            problems.append(f"遊戲商「{alike}」與「{name}」的名稱太接近，分不出檔案與分頁是哪一間的，請分開測")
        else:
            providers.append({"name": name, "type": type_name})
    if problems:
        raise Refused(*problems)
    return providers


def read_index(session, key, book_id):
    """一份分頁清單；不是 book_id 這本試算表的就擋下。"""
    capture, problems = sheet_capture.load_capture(os.path.join(session, "lists", "raw", key + ".json"))
    if problems:
        raise Refused(*problems)
    if capture["kind"] != "index" or capture["book_id"] != book_id:
        raise Refused(f"lists/raw/{key}.json 不是這次那本試算表的分頁清單；重新讀分頁清單，或用 put-index 輸入")
    return capture


def tab_ref(tab):
    return {"name": tab["name"], "gid": tab["gid"]} if tab else None


def first_tab(tabs, matches):
    return tab_ref(next((tab for tab in tabs if matches(common.norm(tab["name"]))), None))


def is_bet_record(name):
    return name in BET_RECORD_NAMES


def is_buglist(name):
    return name.replace(" ", "").lower() == "buglist"


def checklist_tab(tabs, type_name, where):
    """一本試算表裡，某個類型的全檢表分頁；沒有就是 None，兩個以上看不出用哪一個。"""
    found = [tab for tab in tabs if common.norm(tab["name"]) in (type_name, type_name + "遊戲")]
    if len(found) > 1:
        raise Refused(f"{where}有 {len(found)} 個「{type_name}」的全檢表分頁：{'、'.join(tab['name'] for tab in found)}")
    return tab_ref(found[0]) if found else None


def choose_checklists(types, book_tabs, template_tabs):
    """每個類型用表單的還是公版的全檢表。"""
    chosen = {}
    for type_name in types:
        book = checklist_tab(book_tabs, type_name, "表單裡")
        template = checklist_tab(template_tabs, type_name, "公版裡")
        if not book and not template:
            raise Refused(f"表單與公版都沒有「{type_name}」的全檢表分頁")
        chosen[type_name] = {"use": "book" if book else "template", "book": book, "template": template}
    return chosen


def owner_of_plain_tab(providers, owners, case_types):
    """只寫「測試案例」的分頁屬於哪一間；看不出來時是 None。"""
    using = [p["name"] for p in providers if p["type"] in case_types or p["name"] in owners]
    if not using and len(providers) == 1:
        using = [providers[0]["name"]]
    return using[0] if len(using) == 1 else None


def assign_case_tabs(providers, book_tabs, case_types):
    """表單裡的 test case 分頁各屬於哪一間遊戲商，回傳（{遊戲商: 分頁}, 對不上的分頁名稱）。"""
    owners, unmatched, plain = {}, [], []

    def give(name, tab):
        if name in owners:
            raise Refused(f"遊戲商「{name}」有兩個 test case 分頁：{owners[name]['name']}、{tab['name']}")
        owners[name] = tab

    for tab in book_tabs:
        name = common.norm(tab["name"])
        if not name.startswith(CASE_TAB):
            continue
        label = tab_label(name[len(CASE_TAB):])
        owner = next((p["name"] for p in providers if tab_label(p["name"]) == label), None)
        if not label:
            plain.append(tab)
        elif owner:
            give(owner, tab)
        else:
            unmatched.append(tab["name"])
    for tab in plain:
        owner = owner_of_plain_tab(providers, owners, case_types)
        if not owner:
            raise Refused(f"看不出分頁「{tab['name']}」是哪一間遊戲商的，請在名稱後面加上遊戲商，例如 {CASE_TAB}-{providers[0]['name']}")
        give(owner, tab)
    return owners, unmatched


def choose_cases(providers, owners, case_types):
    """會用到 test case 的遊戲商，用表單的還是公版的。"""
    using = [p["name"] for p in providers if p["name"] in owners or p["type"] in case_types]
    return {name: {"use": "book" if name in owners else "template", "book": tab_ref(owners.get(name))} for name in using}


def tabs_to_create(checklists, cases, bet_record, buglist, config):
    """表單缺少、之後要從公版放進去的分頁。寫成這支程式認得的分頁名稱，測試人員照著加就讀得到。"""
    missing = [choice["template"]["name"] for choice in checklists.values() if choice["use"] == "template"]
    missing += [f"{CASE_TAB}-{name}" for name, choice in cases.items() if choice["use"] == "template"]
    if not buglist and config["template_buglist"]:
        missing.append("Buglist")
    if not bet_record["book"] and bet_record["template"]:
        missing.append("投注紀錄")
    return missing


def tabs_not_used(tabs, chosen, unmatched):
    """表單裡沒有用到的分頁名稱。名稱寫得不一樣的全檢表會在這裡，不然看起來只是缺少那個分頁。"""
    used = {tab["gid"] for tab in chosen if tab}
    return [tab["name"] for tab in tabs if tab["gid"] not in used and tab["name"] not in unmatched]


def capture_entry(key, source, book_id, tab):
    return {"key": key, "from": source, "book_id": book_id, "gid": tab["gid"], "tab_name": tab.get("name")}


def tabs_to_read(checklists, cases, book_id, config):
    """接下來要讀的分頁，以及要拿來跟表單比對的公版分頁。"""
    template_id = config["template_book"]["id"]
    ids = {"book": book_id, "template": template_id}
    to_capture = [capture_entry(f"checklist-{t}", c["use"], ids[c["use"]], c[c["use"]]) for t, c in checklists.items()]
    for name, choice in cases.items():
        key = "cases-" + common.safe_name(name)
        if choice["use"] == "book":
            to_capture.append(capture_entry(key, "book", book_id, choice["book"]))
        else:
            template = config["template_cases"]
            to_capture.append(capture_entry(key, "template_cases", template["book_id"], {"gid": template["gid"]}))
    to_compare = [capture_entry(f"template-checklist-{t}", "template", template_id, c["template"])
                  for t, c in checklists.items() if c["book"] and c["template"]]
    return to_capture, to_compare


def build(session, providers):
    """tabs.json 的內容。"""
    config = common.read_json(os.path.join(session, "config.json"))
    book_id = common.read_json(os.path.join(session, "session.json"))["book"]["id"]
    book = read_index(session, "index-book", book_id)
    template = read_index(session, "index-template", config["template_book"]["id"])
    case_types = config["template_cases"]["types"] if config["template_cases"] else []

    checklists = choose_checklists(dict.fromkeys(p["type"] for p in providers), book["tabs"], template["tabs"])
    owners, unmatched = assign_case_tabs(providers, book["tabs"], case_types)
    cases = choose_cases(providers, owners, case_types)
    bet_record = {"book": first_tab(book["tabs"], is_bet_record), "template": first_tab(template["tabs"], is_bet_record)}
    buglist = first_tab(book["tabs"], is_buglist)
    to_capture, to_compare = tabs_to_read(checklists, cases, book_id, config)
    return {
        "schema": 1,
        "book_title": book["title"],
        "providers": providers,
        "types": checklists,
        "cases": cases,
        "unmatched_case_tabs": unmatched,
        "unused_tabs": tabs_not_used(book["tabs"], [*(c["book"] for c in (*checklists.values(), *cases.values())), bet_record["book"], buglist], unmatched),
        "bet_record": bet_record,
        "buglist": {"book": buglist},
        "to_create": tabs_to_create(checklists, cases, bet_record, buglist, config),
        "to_capture": to_capture,
        "to_compare": to_compare,
    }


def main(argv=None):
    common.setup_io()
    ap = common.ArgParser(description=__doc__.split("\n")[0])
    ap.add_argument("--session", required=True, help="session_init.py 建立的資料夾")
    ap.add_argument("--provider", required=True, action="append", metavar="遊戲商:類型", help="這次測的遊戲商，可重複")
    a = ap.parse_args(argv)
    try:
        tabs = build(a.session, parse_providers(a.provider))
        common.write_json_atomic(os.path.join(a.session, "lists", "tabs.json"), tabs)
    except Refused as e:
        return common.fail(list(e.args))
    except (OSError, ValueError, KeyError, TypeError) as e:
        return common.fail([f"--session：{a.session} 不是完整的測試階段資料夾（{type(e).__name__}）"])
    common.emit({**tabs, "ok": True})
    return common.EXIT_OK


if __name__ == "__main__":
    sys.exit(main())
