#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""plan_render.py — 印出計畫的確認畫面，給測試人員看過再決定要不要開始。

用法：
  python3 scripts/checklist/plan_render.py --session <測試階段資料夾>

內容全部由檔案產生（plan.json、清單存檔、設定檔），AI 不自己寫，也不刪改。沒有的情況不印。
計畫有問題時不印畫面，改列出問題（同 plan_validate.py）。
印出的內容同時存成 plan-screen.json；plan_approve.py 用它核對，確認的就是最後印出的這一份計畫。

最後一行輸出 {"ok": true}。
退出碼：0 已印出；1 計畫有問題；2 檔案讀不到或寫不進去。
"""
import os
import sys

import build_snapshot
import common
import kinds
import plan_validate
from common import Refused

SCREEN = "plan-screen.json"
SEVERAL = "各間遊戲商"  # 一項適用好幾間遊戲商時，{遊戲商} 顯示成這幾個字


class Texts:
    """把清單與計畫裡的文字變成給人看的樣子：{遊戲商} 換成這一項適用的遊戲商，而且一定是一行。"""

    def __init__(self, snapshot, providers):
        self.snapshot, self.providers = snapshot, providers
        self.index = build_snapshot.index_items(snapshot)
        self.several_types = len(snapshot["checklists"]) > 1

    def fill(self, text, item_id):
        names = [p["name"] for p in self.providers if build_snapshot.applies(self.snapshot, item_id, p)]
        return common.fill_name(common.norm(text), names[0] if len(names) == 1 else SEVERAL)

    def label(self, item_id):
        return self.fill(self.index[item_id]["label"], item_id)

    def label_with_type(self, item_id, label=None):
        """這次有好幾種類型的全檢表時，前面加上類型，才分得出是哪一份的項目。"""
        text = self.fill(label or self.index[item_id]["label"], item_id)
        return f"{item_id.split('/')[0]} {text}" if self.several_types and not item_id.startswith("case/") else text


def join(texts):
    return "、".join(common.norm(str(text)) for text in texts)


def provider_lines(provider, new_provider):
    main, backups, second = (join(plan_validate.names_with_role(provider, role)) for role in plan_validate.ROLES)
    entrance = next(e["id"] for e in provider["entrances"] if e["main"])
    if new_provider:
        games = f"全部 {provider['total_games']} 款：{main}"
    else:
        games = main + (f"　替補：{backups}" if backups else "")
    return [f"{provider['name']}（{provider['type']}）主要入口 {entrance}", f"　遊戲：{games}　第二個會員：{second}（這一版不會測）"]


def workbook_lines(tabs):
    title = f"表單「{common.norm(tabs['book_title'])}」"
    if tabs["to_create"]:
        lines = [f"{title}目前缺：{join(tabs['to_create'])}（這一版不寫入表單，缺的清單改讀公版）"]
    else:
        lines = [f"{title}需要的分頁都有（這一版不寫入表單）"]
    if tabs["unmatched_case_tabs"]:
        lines.append(f"表單裡的測試案例分頁對不上這次的遊戲商，沒有使用：{join(tabs['unmatched_case_tabs'])}")
    if tabs["unused_tabs"]:
        lines.append(f"表單裡這次沒有用到的分頁：{join(tabs['unused_tabs'])}")
    return lines


def change_note(diff):
    if diff["first_use"]:
        return "第一次使用這份清單，請核對項數"
    moved = f"，另外 {len(diff['renumbered'])} 項只有項次不同" if diff["renumbered"] else ""
    return f"跟上次確認的比：新增 {len(diff['added'])}、刪除 {len(diff['removed'])}、修改 {len(diff['changed'])}{moved}"


def checklist_lines(snapshot):
    lines = []
    for type_name, checklist in snapshot["checklists"].items():
        source = "讀表單" if checklist["from"] == "book" else "讀公版"
        note = change_note(snapshot["diff"][f"checklist/{type_name}"])
        lines.append(f"全檢表 {type_name} {len(checklist['items'])} 項、事前確認 {len(checklist['prechecks'])} 題（{source}）：{note}")
        changed = snapshot["diff"][f"checklist/{type_name}"].get("changed", [])
        if changed:
            lines.append("　說明跟上次不同：" + join(item["name"] for item in (*checklist["prechecks"], *checklist["items"]) if item["id"] in changed))
        difference = snapshot["vs_template"].get(type_name, {})
        parts = (("表單少了", "only_in_template"), ("表單多了", "only_in_book"), ("說明不同", "changed"))
        found = [f"{words} {join(difference[key])}" for words, key in parts if difference.get(key)]
        if found:
            lines.append("　跟公版不同：" + "；".join(found))
    return lines


def case_source_text(provider, source, template_name):
    """一間遊戲商的 test case 從哪裡讀、名稱換了幾處。"""
    if source["from"] == "template_cases":
        if not template_name:
            return "讀公版（公版沒有寫遊戲商名稱）"
        if template_name.lower() == provider.lower():
            return "讀公版，裡面寫的就是這間遊戲商"
        return f"讀公版，「{template_name}」換成「{provider}」共 {source['replaced'][template_name]} 處"
    text = f"讀表單分頁「{common.norm(source['tab_name'])}」"
    if source["leftover_template_name"]:
        text += f"，還留著公版的名稱「{template_name}」{source['leftover_template_name']} 處，已當成「{provider}」"
    elif template_name and not any(source["replaced"].values()):
        text += f"，裡面沒有「{provider}」也沒有「{template_name}」，請確認不是別間的"
    return text


def group_title_lines(provider, titles):
    """test case 分頁裡沒有項次、當成群組標題的列。寫在一格裡的 case 看起來也是這樣，所以每一列都列出來。"""
    below = lambda cases: "case " + "～".join(dict.fromkeys(map(str, (cases[0], cases[-1])))) if cases else "跟上一列合併，當成空白列"
    shown = [f"第 {title['row']} 列「{common.fill_name(title['title'], provider)}」（{below(title['cases'])}）" for title in titles]
    return [f"　{provider}：沒有項次、當成群組標題的列（是一項 case 就在表單補上項次）：{join(shown)}"] if shown else []


def case_lines(snapshot, providers, template_name):
    cases = snapshot["cases"]
    lines = [f"test case {len(cases['items'])} 項：{change_note(snapshot['diff']['cases'])}"] if cases else []
    for provider in providers:
        name = provider["name"]
        source = cases["sources"].get(name) if cases else None
        if not source:
            lines.append(f"　{name}：沒有 test case（表單沒有測試案例分頁，設定檔的 case 公版不含{provider['type']}），只測全檢表")
            continue
        lines.append(f"　{name}：{case_source_text(name, source, template_name)}")
        others = [f"{found['id'].replace('/', ' ')}「{found['text']}」" for found in source["near_misses"]]
        if others:
            lines.append(f"　{name}：還有 {len(others)} 處寫法不同、沒有換：{join(others)}")
        lines += group_title_lines(name, source["group_titles"])
    return lines


def source_lines(name, source, blank=None):
    """一份清單讀取時沒有讀到、或看不出來的地方。name 是清單的名稱，source 是清單存檔裡它的來源，blank 見 blank_cells()。"""
    lines = []
    if source["hidden_rows"]:
        lines.append(f"隱藏的列（不算項目）：{name} 第 {join(source['hidden_rows'])} 列")
    if source["source"] == "csv":
        lines.append(f"{name}：由 csv 讀入，看不出隱藏的列，也無法核對是不是這個分頁，請核對項數")
        if blank:
            lines.append(f"{name}：{blank}；csv 裡合併的儲存格只有第一格有字，請核對")
    return lines


def blank_cells(snapshot):
    """{清單的名稱: 哪些項目的說明或子項目空白}。只有 csv 要核對：瀏覽器讀的，合併的每一格都有字。"""
    without_text = {name: [item["name"] for item in c["prechecks"] + c["items"] if not item["desc"]] for name, c in snapshot["checklists"].items()}
    found = {name: f"說明空白的項目：{join(names)}" for name, names in without_text.items() if names}
    cases = snapshot["cases"] or {"items": [], "sources": {}}
    numbers = [case["no"] for case in cases["items"] if not case["path"][-1]]
    return {**found, **({f"test case-{name}": f"子項目空白的項次：{join(numbers)}" for name in cases["sources"]} if numbers else {})}


def attention_lines(snapshot, texts):
    """清單本身要注意的地方：缺欄位、隱藏的列、csv、這次少了哪些項目。"""
    lines = [f"全檢表「{type_name}」分頁裡沒有這間遊戲商的欄位：{join(checklist['providers_without_column'])}"
             for type_name, checklist in snapshot["checklists"].items() if checklist["from"] == "book" and checklist["providers_without_column"]]
    sources = dict(snapshot["checklists"])
    if snapshot["cases"]:
        sources.update({f"test case-{name}": source for name, source in snapshot["cases"]["sources"].items()})
    blank = blank_cells(snapshot)
    for name, source in sources.items():
        lines += source_lines(name, source, blank.get(name))
    last_time = lambda item: "上次的 " if item["id"].startswith("case/") else ""  # 項次會遞補，這次同一個編號可能是別的 case
    removed = [last_time(item) + texts.label_with_type(item["id"], item["label"]) for diff in snapshot["diff"].values() for item in diff.get("removed", [])]
    if removed:
        lines.append(f"這次清單少了：{join(removed)}")
    return lines + rewritten_lines(snapshot, texts)


def rewritten_lines(snapshot, texts):
    """改過的 case，連同上次的文字。是不是同一項由程式照文字判斷，兩邊都列出來，對錯了才看得出來。"""
    def what(item, before):
        same = build_snapshot.without_number(before) == build_snapshot.without_number(texts.index[item]["label"])
        return "名稱與測試內容跟上次相同，請核對預期結果" if same else f"上次：{texts.fill(before, item)}"

    found = [f"  - {texts.label(item)}（{what(item, before)}）" for item, before in snapshot["diff"].get("cases", {}).get("changed", {}).items()]
    return ["改過的 test case（請核對）：", *found] if found else []


def skipped_lines(plan, texts):
    skipped = [entry for entry in plan["entries"] if not entry["will_test"]]
    if not skipped:
        return []
    lines = [f"不會測 {len(skipped)} 項："]
    for entry in skipped:
        quote = f"「{texts.fill(entry['skip_quote'], entry['id'])}」" if entry["skip_reason"] == "tester_excluded" else ""
        lines.append(f"  - {texts.label_with_type(entry['id'])}：{kinds.SKIP_REASONS[entry['skip_reason']]}{quote}")
    return lines


def governs_lines(plan, texts):
    lines = [f"  - {texts.label_with_type(entry['id'])} → {join(texts.label(item) for item in entry['governs'])}"
             for entry in plan["entries"] if entry["governs"]]
    return ["事前確認答「是」時不能填無此功能：", *lines] if lines else []


def left_to_cases_lines(plan, texts):
    """由 case 判定、不另外測的全檢表項目。對應錯了，那個項目等於沒測，所以每一項都列出來。"""
    lines = [f"  - {texts.label_with_type(entry['id'])}：{join(texts.label(case) for case in entry['derive_from'])}"
             for entry in plan["entries"] if entry["will_test"] and entry["derive_from"] and not entry["own_test"]]
    return ["由 test case 判定、不另外測的全檢表項目（請核對）：", *lines] if lines else []


def not_every_game_lines(plan, texts):
    """不是每款遊戲都測的 case。範圍是 AI 寫的，寫錯了等於只看一次，所以每一項都列出來。"""
    lines = [f"  - {texts.label(entry['id'])}（{plan_validate.SCOPES[entry['scope']]}）" for entry in plan["entries"]
             if entry["will_test"] and entry["id"].startswith("case/") and entry["scope"] != "game"]
    return ["不是每款遊戲都測的 test case（請核對）：", *lines] if lines else []


def bets_only_looked_at_lines(plan, texts):
    """文字提到下注、但不下注就測的項目：可能只看了按鈕，沒有測到下注。"""
    lines = [f"  - {texts.label_with_type(entry['id'])}" for entry in plan["entries"]
             if entry["will_test"] and "bet" not in entry["needs"]
             and any(term in texts.index[entry["id"]]["name"] + texts.index[entry["id"]]["text"] for term in kinds.BET_TERMS)]
    return ["提到下注，但這一版只看畫面的項目（請核對）：", *lines] if lines else []


def method_line(entry, texts):
    """一項怎麼測、什麼情況算未通過。"""
    method, fail_when = (texts.fill(text, entry["id"]) for text in (entry["method"]["text"], entry["fail_when"]))
    how = plan_validate.SCOPES[entry["scope"]] + ("、看動畫" if entry["motion"] else "")
    return f"  - {texts.label_with_type(entry['id'])}（{how}）：{method}；未通過：{fail_when}"


def method_lines(plan, snapshot, texts):
    """測法都是 AI 寫的。最需要看的是新的、改過的、由 AI 草擬做法的項目；其他 test case 列在後面，才看得出有沒有寫成別的測法。"""
    changed = {item for diff in snapshot["diff"].values() for key in ("added", "changed") for item in diff.get(key, [])}
    look_closer, other_cases = [], []
    for entry in plan["entries"]:
        if not entry["will_test"] or entry["kind"] == "precheck":
            continue
        if entry["id"] in changed or entry["method"]["source"] == "supplement":
            look_closer.append(method_line(entry, texts))
        elif entry["id"].startswith("case/"):
            other_cases.append(method_line(entry, texts))
    return [*(["新項目與補測（請特別看）：", *look_closer] if look_closer else []),
            *(["其他 test case 怎麼測（請核對）：", *other_cases] if other_cases else [])]


def render(session):
    """確認畫面，一行一個字串。計畫要先通過 plan_validate。"""
    plan, config, mode = (common.read_session(session, name) for name in ("plan.json", "config.json", "session.json"))
    snapshot, tabs = (common.read_session(session, "lists", name) for name in ("test-list.json", "tabs.json"))
    snapshot.update(build_snapshot.differences(session, snapshot, tabs))  # 重新比對，不用存檔裡的
    texts = Texts(snapshot, tabs["providers"])
    new_provider = mode["mode"] == "new_provider"
    site = config["site"]
    return [
        "按清單測試計畫　" + ("新遊戲商" if new_provider else "回歸測試"),
        f"站點：{site['label']}　前台 {site['front_host']}　後台 {site['admin_host']}　平台：電腦版",
        *(line for provider in plan["providers"] for line in provider_lines(provider, new_provider)),
        *workbook_lines(tabs),
        *checklist_lines(snapshot),
        *case_lines(snapshot, tabs["providers"], (config["template_cases"] or {}).get("name")),
        *attention_lines(snapshot, texts),
        *skipped_lines(plan, texts),
        *governs_lines(plan, texts),
        *left_to_cases_lines(plan, texts),
        *not_every_game_lines(plan, texts),
        *bets_only_looked_at_lines(plan, texts),
        *method_lines(plan, snapshot, texts),
    ]


def screen_of(session):
    """現在這份計畫的確認畫面，連同計畫的雜湊：畫面上沒有列出的內容改了，也看得出來。"""
    return {"schema": 1, "plan_sha256": common.sha256_text(common.canon_sorted(common.read_session(session, "plan.json"))), "lines": render(session)}


def main(argv=None):
    common.setup_io()
    ap = common.ArgParser(description=__doc__.split("\n")[0])
    ap.add_argument("--session", required=True, help="session_init.py 建立的資料夾")
    a = ap.parse_args(argv)
    try:
        problems = plan_validate.validate(a.session)
        if problems:
            return common.fail(plan_validate.describe(problems), common.EXIT_FAIL)
        screen = screen_of(a.session)
    except Refused as e:
        return common.fail(list(e.args))
    except (OSError, ValueError, KeyError, TypeError) as e:
        return common.fail([f"--session：讀不到 {a.session} 裡的計畫或清單存檔（{type(e).__name__}）"])
    try:
        common.write_json_atomic(os.path.join(a.session, SCREEN), screen)
    except OSError as e:
        return common.fail([common.cannot_write(e)])
    print("\n".join(screen["lines"]))
    common.emit({"ok": True})
    return common.EXIT_OK


if __name__ == "__main__":
    sys.exit(main())
