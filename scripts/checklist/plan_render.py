#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""plan_render.py — 印出計畫的確認畫面，給測試人員看過再決定要不要開始。

用法：
  python3 scripts/checklist/plan_render.py --session <測試階段資料夾> [--same-as <第一站的資料夾>]

內容全部由檔案產生（plan.json、清單存檔、設定檔），AI 不自己寫，也不刪改。沒有的情況不印。
計畫有問題時不印畫面，改列出問題（同 plan_validate.py）。
印出的內容同時存成 plan-screen.json；plan_approve.py 用它核對，確認的就是最後印出的這一份計畫。

畫面寫的是 AI 會怎麼測：每一項通不通過由 AI 看畫面判定，金額由 AI 自己算，程式不計算也不比對。
  - 下注：投注額由 AI 照規則選，下注前後的餘額、贏分、注單由 AI 讀出來寫在結果；計畫裡沒有投注額。
  - 會改的後台設定：照計畫寫的 page（哪一頁）、to（改成什麼、怎麼改回）印。
  - 每一項後面的括號：範圍、AI 要做的事（照 needs：下注、讀報表、改後台設定…）、種類的說法。
  - 「請核對」的各行是提醒，不擋，只看計畫的 needs 與清單的文字。plan_validate.to_check() 回傳的每一件都會印：
    要下注卻沒有一項是每款遊戲都測的印在下注那一段，關於一筆設定的印在那一筆底下，需要改設定卻沒有設定的印在設定的最後；
    另外列出文字提到下注、設定、報表、動畫、手機，計畫卻沒有要做的項目（TOO_LIGHT）。

--same-as：好幾站的測法大多相同，第二站起不用整份再看一次。只印這一站自己的部分（站點、會員、入口、遊戲、下注、會改的設定），
項目只列跟第一站不同的；全部相同就寫「每一項的測法跟第一站相同」。
  - 第一站要先印過完整的確認畫面，清單要相同。
  - 印出以後，第一站的計畫改了，這一次印的就不算：重印第一站的，再重印這一站的，才能確認。這一站確認完以後就不受影響。
  - 好幾站的畫面可以一次印完，測試人員一次確認，再逐站執行 plan_approve.py。

最後一行輸出 {"ok": true}。
退出碼：0 已印出；1 計畫有問題；2 檔案讀不到或寫不進去，或不能用 --same-as。
"""
import os
import sys

import build_snapshot
import common
import kinds
import plan_validate
import runs
from codes import SETTINGS, TIMINGS
from common import Refused
from targets import for_second_member_too

SCREEN = "plan-screen.json"
JUDGED_BY_AI = "每一項通不通過由 AI 看畫面判定，金額由 AI 自己算；下注前後的餘額與未通過的才留截圖"  # 印在標題下面
SEVERAL = "各間遊戲商"  # 一項適用好幾間遊戲商時，{遊戲商} 顯示成這幾個字
WHOSE = {"member": "，會員 ", "agent": "，代理 ", "site": "，入口 "}
UNTIL = {"prepare": "整個測試期間都改著，最後改回", "test": "測完那幾項馬上改回"}
WIN_LOSS_ROUNDS = 20  # 最低的投注額最多再下幾局，到贏與輸都看到為止。局數由 AI 自己數，程式不數；這裡只是畫面上的說法
SETTING_TERMS = ("禁止", "阻擋", "關閉", "開關")  # 項目的文字有這些字，可能要改後台設定才看得出結果；維護、禁玩這類字由 plan_validate.to_check() 找
REPORT_TERMS = ("報表", "統計", "拆帳", "反水", "佔成", "歷史")

left_to_cases = plan_validate.left_to_cases  # 只由 test case 判定的全檢表項目：沒有自己的結果

NOT_COMPARED = {"first_use": False, "added": [], "removed": [], "changed": {}, "renumbered": []}  # 清單跟上次確認的比，當成沒有差別
# 計畫一項的欄位，給人看的說法：跟另一站不同時，說出是哪裡不同
FIELDS = {"will_test": "會不會測", "scope": "範圍", "kind": "檢查種類", "motion": "看動畫", "method": "做法",
          "derive_from": "判定它的 case", "own_test": "自己測", "expect": "預期", "fail_when": "未通過的情況", "search_places": "要找的地方", "needs": "需要的能力",
          "is_launch": "打不開換替補的依據", "governs": "管哪些項目", "skip_reason": "不測的原因", "skip_quote": "不測的原話"}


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


def member_line(plan):
    """這次用的會員，與他們的上層代理。"""
    shown = {member["role"]: member["name"] + (f"（上層代理 {member['agent']}）" if member["agent"] else "") for member in plan["members"]}
    return f"會員：{shown['main']}　第二個會員：{shown.get('second', '沒有')}"


def only_lines(plan, texts):
    """只測幾項時，是哪幾項；其他的這次沒有結果。"""
    if plan["only"] is None:
        return []
    lines = [f"  - {texts.label_with_type(entry['id'])}" + ("" if entry["id"] in plan["only"] else "（用來判定上面的項目）")
             for entry in sorted(plan["entries"], key=lambda entry: entry["id"] not in plan["only"])]
    return [f"只測這 {len(lines)} 項，清單的其他 {len(texts.index) - len(lines)} 項不在這次範圍：", *lines]


def provider_lines(provider, new_provider):
    """一間遊戲商從哪個入口進、測哪些遊戲。入口連同狀態：選到關閉的，或同一間的新舊入口選錯，才看得出來。"""
    main, backups, second = (plan_validate.names_with_role(provider, role) for role in plan_validate.ROLES)
    first, others = (join(f"{each['id']}（{common.norm(each['state']) or '沒有寫狀態'}）" for each in provider["entrances"] if each["main"] is is_main) for is_main in (True, False))
    games = f"全部 {provider['total_games']} 款：{join(main)}" if new_provider else join(main) + (f"　替補：{join(backups)}" if backups else "")
    both = join(game for game in second if game in main)
    if second:
        games += f"　第二個會員：{join(second)}" + (f"（主要會員也測 {both}）" if both else "")
    return [f"{provider['name']}（{provider['type']}）主要入口 {first}" + (f"　其他入口：{others}" if others else ""), f"　遊戲：{games}"]


def workbook_lines(tabs, config, platform):
    """結果填進哪一本表單、要新增哪些分頁、Bug 登記在哪裡。"""
    lines = [f"結果會填進表單「{common.norm(tabs['book_title'])}」，全檢表只填 {platform} 欄" + ("，測試案例分頁不填" if platform == "MOBILE" else "")]
    if tabs["to_create"]:
        lines.append(f"　表單沒有、要從公版複製過去的分頁：{join(tabs['to_create'])}")
    if not any(tabs["bet_record"].values()):
        lines.append("　表單與公版都沒有投注紀錄的分頁：這次不填投注紀錄")
    if tabs["buglist"]["book"] or config["template_buglist"]:
        images = "截圖上傳到設定檔寫的雲端資料夾" if config["bug_image_folder"] else "截圖不上傳"
        lines.append(f"　確定的 Bug 會直接登記在 Buglist，{images}；不確定的，整理好再請測試人員決定")
    else:
        lines.append("　表單沒有 Buglist，設定檔也沒有寫公版：Bug 只列在報告，不登記")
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


def case_lines(snapshot, providers, template_name, site=None):
    """每間遊戲商的 test case 從哪裡讀。site 是這次的站點；None 是不說明結果欄（只測幾項的，不一定會新增）。"""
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
        columns = [common.norm(column["label"]) for column in source["site_columns"]]
        if site and source["from"] != "template_cases" and common.norm(site) not in columns:  # 從公版複製過去的，欄位會改成這一站
            lines.append(f"　{name}：test case 分頁沒有「{site}」的結果欄，會新增一欄" + (f"；現在有的是：{join(columns)}" if columns else ""))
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
    lines = [f"全檢表「{type_name}」分頁裡沒有這間遊戲商的欄位，會新增：{join(checklist['providers_without_column'])}"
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


def why_skipped(entry, texts):
    return kinds.SKIP_REASONS[entry["skip_reason"]] + (f"「{texts.fill(entry['skip_quote'], entry['id'])}」" if entry["skip_reason"] == "tester_excluded" else "")


def skipped_lines(plan, texts):
    lines = [f"  - {texts.label_with_type(entry['id'])}：{why_skipped(entry, texts)}" for entry in plan["entries"] if not entry["will_test"]]
    return [f"不會測 {len(lines)} 項：", *lines] if lines else []


def tested_by_itself(plan):
    """會測、而且有自己的結果的項目。只由 case 判定的不算：它自己寫的範圍、需要的能力沒有人照著做。"""
    return [entry for entry in plan["entries"] if entry["will_test"] and not left_to_cases(entry)]


def doubt_text(doubt, texts):
    """要核對的一件事（plan_validate.to_check() 的一筆）寫成一句；列出的識別碼換成清單上的名稱。「請核對」由印的地方加。"""
    names = [texts.label_with_type(name) if name in texts.index else name for name in doubt["names"]]
    return plan_validate.TO_CHECK[doubt["code"]] + (f"：{join(names)}" if names else "")


def bet_lines(plan, doubts=()):
    """要不要下注、AI 怎麼下、金額誰算。投注額由 AI 照規則選，計畫裡沒有；程式不抽、不算、不比對。doubts 是 plan_validate.to_check() 的結果。"""
    if not any("bet" in entry["needs"] for entry in plan["entries"] if entry["will_test"]):
        return ["這次不下注"]
    lines = ["下注：AI 照畫面下注；下注前後的餘額、贏分、注單由 AI 讀出來自己算，寫在結果；下注前後的餘額留截圖",
             "　　　投注額由 AI 照規則選：每款遊戲先下最低的，再選幾種別款遊戲還沒下過的；同一間遊戲商的遊戲合起來，每一種都要下過（含最高）",
             f"　　　贏與輸都要看到：最低的投注額最多再下 {WIN_LOSS_ROUNDS} 局",
             "　　　遊戲裡有「購買免費遊戲」的，要測的每一款遊戲買一次並玩完",
             "　　　遊戲內的紀錄在下注 1.5 小時以後還沒出現的，再下一注確認"]
    once = [doubt for doubt in doubts if doubt["code"] == "bets_once"]
    if once:
        lines.append(f"　　　{join(doubt['id'] for doubt in once)}{plan_validate.TO_CHECK['bets_once']}（請核對）")
    if plan_validate.member_with_role(plan, "second"):
        his = any(for_second_member_too(entry) or "second_account" in entry["needs"] for entry in tested_by_itself(plan))
        lines.append("　　　第二個會員只下最低的投注額" if his else
                     "　　　第二個會員沒有要測的項目：要下注的沒有一項是每款遊戲都測的，也沒有一項寫要用第二個會員（請核對）")
    return lines


def under_the_agent(setting, members):
    """改在代理的設定會影響誰。計畫只有每個會員的上一層代理，更上面的看不出來，所以都請測試人員核對。"""
    agent, others = setting["target"], join(plan_validate.affected(setting))
    lines = [f"　　　不在 TEST_ACCOUNTS、也會受影響的帳號：{others}（這個代理底下各層的都要列，請核對）" if others else
             "　　　計畫沒有列出其他會受影響的帳號：這個代理底下各層有 TEST_ACCOUNTS 以外的帳號就要列（請核對）"]
    whose = lambda member: f"的上層代理是 {member['agent']}，不是 {agent}" if member["agent"] else "沒有寫上層代理"
    return lines + [f"　　　{member['name']} {whose(member)}：請核對他在不在 {agent} 底下，在底下才會受影響" for member in members if member["agent"] != agent]


def one_setting(setting, texts, members, doubts=()):
    """一筆後台設定，照計畫寫的印：哪一種、改在誰身上、在哪一頁（page）、改成什麼與怎麼改回（to）、為了測哪幾項。

    程式不比對後台的頁面，寫的對不對由測試人員在這裡看。會影響別人的、plan_validate.to_check() 說要核對的，各自多一行。
    """
    level, names = setting["level"], join(setting["providers"])
    written = lambda key: common.fill_name(common.norm(setting[key]), names)
    about = [f"在「{written('page')}」頁：{written('to')}"]
    if setting["items"]:
        about.append(f"為了測 {join(texts.label_with_type(item) for item in setting['items'])}")
    whose = WHOSE[level] + setting["target"] if level in WHOSE and setting["target"] else ""
    lines = [f"  - {setting['id']} {SETTINGS[setting['setting']]['label']}（{names}{whose}）：{'；'.join(about)}"]
    if level == "site":
        lines.append("　　　同站的其他人也會受影響")
    if level == "agent":
        lines += under_the_agent(setting, members)
    return lines + [f"　　　{doubt_text(doubt, texts)}（請核對）" for doubt in doubts if doubt["about"] == "setting" and doubt["id"] == setting["id"]]


def setting_lines(plan, texts, doubts=()):
    """會改的後台設定：為了能開始測的，與為了測某幾項的，分開列。最後列出需要改設定、卻沒有一筆設定是為了它的項目，連同是哪幾間遊戲商沒有。"""
    lines = []
    for timing, until in UNTIL.items():
        found = [line for setting in plan["settings"] if setting["timing"] == timing for line in one_setting(setting, texts, plan["members"], doubts)]
        lines += [f"會改的後台設定（{TIMINGS[timing]}）：{until}", *found] if found else []
    missing = [f"  - {texts.label_with_type(doubt['id'])}（{join(doubt['names'])}）" for doubt in doubts if doubt["code"] == "setting_missing"]
    return [*(lines or ["這次不改後台設定"]), *([f"{plan_validate.TO_CHECK['setting_missing']}（請核對）：", *missing] if missing else [])]


def governs_lines(plan, texts):
    """事前確認管哪些項目。沒有寫的也列出來：答「是」的時候，程式就不會擋它的項目寫成無此功能。"""
    lines = [f"  - {texts.label_with_type(entry['id'])} → {join(texts.label(item) for item in entry['governs'])}"
             for entry in plan["entries"] if entry["governs"]]
    without = [texts.label_with_type(entry["id"]) for entry in plan["entries"] if entry["kind"] == "precheck" and entry["will_test"] and not entry["governs"]]
    return [*(["事前確認答「是」時不能填無此功能：", *lines] if lines else []),
            *([f"事前確認沒有寫管哪些項目的（請核對）：{join(without)}"] if without else [])]


def launch_lines(plan, texts):
    """遊戲打不開時依據哪一項換替補。標錯了，會因為別的項目未通過就換掉一款遊戲。"""
    items = [texts.label_with_type(entry["id"]) for entry in plan["entries"] if entry["is_launch"] and entry["will_test"] and not left_to_cases(entry)]
    has_backups = any(plan_validate.names_with_role(provider, "backup") for provider in plan["providers"])
    return [f"打不開時換成替補，看的是這一項的結果（請核對）：{join(items)}"] if items and has_backups else []


def judging_cases(entry, plan):
    """判定這一項的 case 在計畫裡的那幾筆。"""
    return [case for item in entry["derive_from"] for case in plan["entries"] if case["id"] == item]


def cases_that_judge(entry, plan, texts):
    """判定這一項的 case，連同各是怎麼測的。"""
    return join(f"{texts.label(case['id'])}（{how_it_is_tested(case, always=True)}）" for case in judging_cases(entry, plan))


def left_to_cases_lines(plan, texts):
    """由 case 判定、不另外測的全檢表項目，連同那個 case 怎麼測。對應錯了，那個項目等於沒測，所以每一項都列出來。"""
    lines = [f"  - {texts.label_with_type(entry['id'])}：{cases_that_judge(entry, plan, texts)}" for entry in plan["entries"] if entry["will_test"] and left_to_cases(entry)]
    return ["由 test case 判定、不另外測的全檢表項目（請核對）：", *lines] if lines else []


def not_every_game_lines(plan, texts):
    """不是每款遊戲都測的 case。範圍是 AI 寫的，寫錯了等於只看一次，所以每一項都列出來。"""
    lines = [f"  - {texts.label(entry['id'])}（{plan_validate.SCOPES[entry['scope']]}）" for entry in plan["entries"]
             if entry["will_test"] and entry["id"].startswith("case/") and entry["scope"] != "game"]
    return ["不是每款遊戲都測的 test case（請核對）：", *lines] if lines else []


# 文字提到這些字、計畫卻沒有要做的項目（說法, 字, 計畫的一項怎麼寫算沒有要做, plan_validate.to_check() 的哪一種也列在這裡）。
# 只看 needs 與 motion，不看檢查種類。可能真的不用，所以不擋，列出來請測試人員核對
TOO_LIGHT = (
    ("提到下注，但計畫沒有要下注的項目", kinds.BET_TERMS, lambda entry: "bet" not in entry["needs"], None),
    ("提到禁止、關閉、維護這類設定，但計畫沒有要改設定的項目", SETTING_TERMS, lambda entry: "settings" not in entry["needs"], "setting_not_planned"),
    ("提到報表、反水、歷史紀錄，但計畫沒有要讀報表的項目", REPORT_TERMS, lambda entry: "reports" not in entry["needs"], None),
    ("提到動畫、視訊，但計畫沒有寫要看動畫的項目", ("動畫", "視訊", "影片"), lambda entry: not entry["motion"], None),
    ("提到手機，但看的是電腦版的項目", ("手機",), lambda entry: "mobile" not in entry["needs"], None),
)
# plan_validate.to_check() 的這幾種各有地方印：下注那一段、設定的最後、TOO_LIGHT；關於一筆設定的印在那一筆底下。其他的由 other_doubt_lines() 印
PLACED = ("bets_once", "setting_missing", *(code for _, _, _, code in TOO_LIGHT if code))


def too_light_lines(plan, texts, doubts=()):
    """可能測得太少的項目：TOO_LIGHT 的每一種，有才列。只由 case 判定的項目，看的是判定它的那幾個 case：沒有一個要做，才列。"""
    tested = [entry for entry in plan["entries"] if entry["will_test"] and entry["kind"] != "precheck"]
    said = lambda entry: texts.index[entry["id"]]["name"] + texts.index[entry["id"]]["text"]
    tests = lambda entry: judging_cases(entry, plan) if left_to_cases(entry) else [entry]
    lines = []
    for heading, terms, is_light, code in TOO_LIGHT:
        also = {doubt["id"] for doubt in doubts if doubt["code"] == code}
        found = [f"  - {texts.label_with_type(entry['id'])}" for entry in tested
                 if entry["id"] in also or (any(term in said(entry) for term in terms) and all(map(is_light, tests(entry))))]
        lines += [f"{heading}（請核對）：", *found] if found else []
    return lines


def other_doubt_lines(doubts, texts):
    """plan_validate.to_check() 說要核對、而別的地方沒有印的：照它寫的印，一件一行。它之後多了別種，這裡也印得出來，不會沒有人看到。"""
    who = lambda doubt: texts.label_with_type(doubt["id"]) if doubt["id"] in texts.index else doubt["id"]
    return [f"{who(doubt)}：{doubt_text(doubt, texts)}（請核對）" for doubt in doubts if doubt["code"] not in PLACED and doubt["about"] != "setting"]


def how_it_is_tested(entry, always=False):
    """一項的範圍、AI 要做的事（照 needs：下注、讀報表、改後台設定…；看畫面每一項都要，不另外寫）、要不要看動畫，以及種類的說法。

    種類只是說明用的標籤，不決定誰判定。目視的不另外寫；always 時也寫。
    """
    doing = [words for need, words in kinds.NEEDS.items() if need != "look" and need in entry["needs"]] + (["看動畫"] if entry["motion"] else [])
    how = "、".join([plan_validate.SCOPES[entry["scope"]], *doing])
    return how + (f"；{kinds.KINDS[entry['kind']]['label']}" if always or entry["kind"] != "visual" else "")


def method_line(entry, texts):
    """一項怎麼測、AI 要做什麼、什麼情況算未通過。只由 case 判定的，它自己寫的測法不會有人做。"""
    if left_to_cases(entry):
        return f"  - {texts.label_with_type(entry['id'])}：由 test case 判定，見上面"
    method, fail_when = (texts.fill(text, entry["id"]) for text in (entry["method"]["text"], entry["fail_when"]))
    return f"  - {texts.label_with_type(entry['id'])}（{how_it_is_tested(entry)}）：{method}；未通過：{fail_when}"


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


def sections(session, compared=True):
    """確認畫面的各個部分，照印出的順序：{名稱: 每一行}。計畫要先通過 plan_validate。compared 是 False 時，不寫清單跟上次確認的差在哪裡。"""
    plan, config, mode = (common.read_session(session, name) for name in ("plan.json", "config.json", "session.json"))
    snapshot, tabs = (common.read_session(session, "lists", name) for name in ("test-list.json", "tabs.json"))
    snapshot.update(build_snapshot.differences(session, snapshot, tabs))  # 重新比對，不用存檔裡的
    if not compared:
        snapshot["diff"] = dict.fromkeys(snapshot["diff"], NOT_COMPARED)
    texts = Texts(snapshot, tabs["providers"])
    doubts = plan_validate.to_check(session)  # 不擋下、要請測試人員核對的地方
    new_provider = mode["mode"] == "new_provider"
    site = config["site"]
    return {
        "site": [
            "按清單測試計畫　" + ("新遊戲商" if new_provider else "回歸測試"),
            JUDGED_BY_AI,
            f"站點：{site['label']}　前台 {site['front_host']}　後台 {site['admin_host']}　平台：{common.PLATFORMS[plan['platform']]}",
            member_line(plan),
            *(line for provider in plan["providers"] for line in provider_lines(provider, new_provider)),
            *only_lines(plan, texts),
        ],
        "lists": [
            *workbook_lines(tabs, config, plan["platform"]),
            *checklist_lines(snapshot),
            *case_lines(snapshot, tabs["providers"], (config["template_cases"] or {}).get("name"), site["label"] if plan["only"] is None else None),
            *attention_lines(snapshot, texts),
        ],
        "skipped": skipped_lines(plan, texts),
        "bets_and_settings": [*bet_lines(plan, doubts), *setting_lines(plan, texts, doubts)],
        "to_check": [
            *launch_lines(plan, texts),
            *governs_lines(plan, texts),
            *left_to_cases_lines(plan, texts),
            *not_every_game_lines(plan, texts),
            *too_light_lines(plan, texts, doubts),
            *other_doubt_lines(doubts, texts),
        ],
        "methods": method_lines(plan, snapshot, texts),
    }


def render(session, compared=True):
    """完整的確認畫面，一行一個字串。"""
    return [line for lines in sections(session, compared).values() for line in lines]


# ---- 測法跟另一站相同時，只印不同的 ----


def only_here(lines, others):
    """lines 裡 others 沒有的。縮排的一行留下時，它上面的標題也留，才看得懂那一行在說什麼。"""
    kept, heading = [], []
    for line in lines:
        is_heading = not line.startswith((" ", "　"))
        if is_heading:
            heading = [line]
        if line not in others:
            kept += heading if is_heading else [*heading, line]
            heading = []
    return kept


def compared_fields(entry):
    """兩站的同一項要比哪些內容：FIELDS 的每一欄。不會測的只比原因：其他的沒有人會照著做。"""
    return {key: entry[key] for key in (FIELDS if entry["will_test"] else ("will_test", "skip_reason", "skip_quote"))}


def different_entry(entry, other, plan, texts, label):
    """一項在這一站怎麼測、跟 label 那一站哪裡不同。other 是那一站的同一項，沒有就是 None。"""
    name = texts.label_with_type(entry["id"])
    if not entry["will_test"]:
        line = f"  - {name}：不會測，{why_skipped(entry, texts)}"
    else:
        line = f"  - {name}：由 test case 判定：{cases_that_judge(entry, plan, texts)}" if left_to_cases(entry) else method_line(entry, texts)
    if other is None:
        return f"{line}（「{label}」沒有這一項）"
    if entry["will_test"] and other["will_test"]:
        return f"{line}（跟「{label}」不同的是：{join(words for key, words in FIELDS.items() if entry[key] != other[key])}）"
    return f"{line}（「{label}」{'會測' if other['will_test'] else '不會測：' + why_skipped(other, texts)}）"


def entry_lines(session, first):
    """跟 first 那一站不同的項目，以及其他幾項相同。"""
    plan, theirs = (common.read_session(folder, "plan.json") for folder in (session, first.session))
    texts = Texts(common.read_session(session, "lists", "test-list.json"), common.read_session(session, "lists", "tabs.json")["providers"])
    others = {entry["id"]: entry for entry in theirs["entries"]}
    same = [entry for entry in plan["entries"] if entry["id"] in others and compared_fields(entry) == compared_fields(others[entry["id"]])]
    lines = [different_entry(entry, others.get(entry["id"]), plan, texts, first.label) for entry in plan["entries"] if entry not in same]
    tested = sum(entry["will_test"] for entry in same)
    counts = f"測法跟「{first.label}」相同：會測 {tested} 項、不會測 {len(same) - tested} 項"
    if not lines:
        return [f"每一項的{counts}"]
    return [f"跟「{first.label}」不同的 {len(lines)} 項：", *lines, *([f"其他 {len(same)} 項的{counts}"] if same else [])]


def render_same_as(session, first):
    """只印這一站自己的部分，與跟 first 那一站（runs.Site）不同的地方。"""
    mine, theirs = sections(session), sections(first.session)
    return [*mine["site"], *(line for line in mine["lists"] if line not in theirs["lists"]), *mine["bets_and_settings"],
            *only_here(mine["to_check"], theirs["to_check"]), *entry_lines(session, first)]


# ---- 印出的是哪一份計畫 ----


def plan_sha256(session):
    return common.sha256_text(common.canon_sorted(common.read_session(session, "plan.json")))


def screen_of(session, first=None):
    """現在這份計畫的確認畫面。first 是測法相同的那一站（runs.Site）；沒有就是完整的畫面。

    plan_sha256：畫面上沒有列出的內容改了，也看得出來。
    content_sha256：畫面的內容，不含清單跟上次確認的比較。同一次的另一站先確認以後，比較的結果就變了，看過的畫面還是算數。
    """
    lines = render_same_as(session, first) if first else render(session)
    content = lines if first else render(session, compared=False)
    screen = {"schema": 1, "plan_sha256": plan_sha256(session), "content_sha256": common.sha256_text("\n".join(content)), "lines": lines}
    return {**screen, "same_as": {"folder": os.path.basename(first.session), "plan_sha256": plan_sha256(first.session)}} if first else screen


def shown_in_full(session, same_as):
    """--same-as 指定的那一站（runs.Site）。測試人員看過它完整的確認畫面，這一站寫「相同」才有根據；不是的話丟 Refused。"""
    first = runs.other_site(session, same_as, "--same-as")
    plan, path = runs.plan_of(first), os.path.join(first.session, SCREEN)
    stored = common.read_json(path) if os.path.exists(path) else {}
    if "same_as" in stored or stored.get("plan_sha256") != plan_sha256(first.session):
        raise Refused(f"「{first.label}」完整的確認畫面還沒印過，或印出之後計畫改過：先執行 plan_render.py --session {first.session}（不加 --same-as），再印這一站的")
    if plan["snapshot_sha256"] != common.read_session(session, "plan.json")["snapshot_sha256"]:
        raise Refused(f"這一站的清單跟「{first.label}」不同，不能說測法相同：這一站印完整的確認畫面（不加 --same-as）")
    return first


def main(argv=None):
    common.setup_io()
    ap = common.ArgParser(description=__doc__.split("\n")[0])
    ap.add_argument("--session", required=True, help="session_init.py 建立的資料夾")
    ap.add_argument("--same-as", help="同一次測試、完整的確認畫面已經印過的那一站的資料夾：只印這一站自己的部分，與跟那一站不同的項目")
    a = ap.parse_args(argv)
    try:
        problems = plan_validate.validate(a.session)
        if problems:
            return common.fail(plan_validate.describe(problems), common.EXIT_FAIL)
        screen = screen_of(a.session, shown_in_full(a.session, a.same_as) if a.same_as else None)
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
