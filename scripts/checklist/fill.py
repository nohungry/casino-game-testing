#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""fill.py — 把結果填進測試人員給的表單：補上缺少的分頁與欄位，填全檢表、test case 與投注紀錄，把測試人員說要的補測項目加進 test case 分頁，列出哪些填了、哪些還沒填。

用法：
  python3 scripts/checklist/fill.py layout       --session <資料夾> [--accept] [--again <以前的資料夾> …]
                                                                                          表單還缺什麼、要做哪些步驟；一直執行到 done 是 true
  python3 scripts/checklist/fill.py layout-check --session <資料夾> [--accept]            都補好以後整張核對；通過了才能填
  python3 scripts/checklist/fill.py results      --session <資料夾> --provider <遊戲商>   已經確定的結果做成批次
  python3 scripts/checklist/fill.py records      --session <資料夾> --file <JSON 檔>      AI 寫的投注紀錄做成批次
  python3 scripts/checklist/fill.py supplements  --session <第一站的資料夾> --provider <遊戲商> [--item <識別碼> …]
                                                                                          全檢表補測的項目：列出可以加進 test case 分頁的；給 --item 才做成批次
  python3 scripts/checklist/fill.py status       --session <資料夾>                       哪些填了、哪些還沒填與原因（只看，不寫）

這支程式不連試算表。分頁先用瀏覽器讀成擷取檔（lists/raw/<名稱>.json），程式照 gid 自己找每個分頁最後讀的那一份，不用指定名稱。
要寫的格子做成批次（sheet_batch.py）：照 show 貼上、重新讀取分頁、check；同一個分頁的批次核對完，才能做下一批。
程式只找位置、保護表單上別人寫的內容；每一項的結果與投注紀錄的每一個數字都是 AI 給的，程式不算金額、不判定。
notes 是提醒：不用停下，但要告訴測試人員。

layout --again：重測同一本表單時，給以前測這一站的資料夾（可以好幾個；只要給一次，記在 fill/layout.json）。那時候寫的格子也算自己寫的：
  - 結果填回原本那一欄，不另外新增；那一欄的測試時間換成這次的。
  - 結果不同的換成新的。寫過以後被測試人員改過的不動，列在 conflicts。這次還沒有結果的，留著上次的，不清成空白。
  - 投注紀錄的 key 跟以前相同的，換掉原本那一列；不同的接在最後面。
  沒有給的話，以前那一欄當成以前測的，另外新增一欄。

layout：每次都照表單現在的樣子重新算，做過的不再列。輸出有四種，照這個順序做，再執行一次：
  - steps：在試算表做的步驟。copy_tab 從公版複製分頁並改名、rename_tab 只差改名、add_column 複製一欄（或相鄰兩欄）貼到右邊。
  - to_read：要讀的分頁與建議的擷取檔名稱。有步驟時，做完步驟才讀。gid 是 null 的是分頁清單，或剛新增、gid 要看網址的分頁。
  - batches：清掉公版帶過來的內容、換遊戲商名稱、寫表頭，都由程式做成批次。
  - 跟應該的樣子不同的地方（退出碼 1）：例如貼錯欄、原有的內容變了。在試算表復原，重新讀取；測試人員說明過的，加 --accept，原話由標準輸入送。
補哪些、清哪些、哪一欄才是這一站的，規則見 sheet_layout.py。紀錄在 fill/layout.json；分頁原本的樣子存在 fill/layout-before-<分頁>.json。
全檢表裡這一站這間遊戲商的欄，測試時間跟這次開始的日期不同、下面還沒有結果：照用那一欄，在 notes 提醒（results、status 也會提醒）。

results：用剛讀的內容重新找每一項在哪一列（列移動過也找得到）。文字改過、找不到的那一項不填，列在 conflicts，其他的照樣填。
  - 全檢表只寫這一站這間遊戲商、這次測的平台（PC 或 MOBILE）那一欄：通過、未通過、無此功能、無法測試；事前確認寫答案。
    統計的公式不寫；寫完以後跟算出來的個數不同，sheet_batch.py check 只提醒，不停下。
  - test case 寫這一站的欄：PASS、FAIL、無此功能；報表類的項目沒有這個功能，而且分頁裡出現過「無此報表」時寫它。分頁裡沒有「無法測試」這種寫法時，無法測試的留空。
  - 測手機版時不寫 test case：那裡一站只有一欄，是電腦版的結果。supplements 也不能用。
  - 只抽測「其他站」那幾項 case 的站，寫在那一列的每一個站點欄，不填全檢表。
  - 還沒有確定結果的留空，列出原因。以前自己寫的、現在變了的換成新的；別人寫的不動，列出來。隱藏的列不填，列出來。

records：每一列由 AI 寫在 --file 的 JSON 檔；程式只檢查格式、找位置、做成批次，不讀別的紀錄、不算金額。
  {"rows": [{"key": "member01 遊戲一", "測試時間": "2026/12/29 14:01", "測試帳號": "member01", "遊戲商": "甲", "遊戲名稱": "遊戲一",
             "總投注額": "30", "總輸贏": "15", "進入時資產": "1000", "離開時資產": "985"}]}
  - 格式（不合的全部列出來，什麼都不做）：每一列要有 key 與八個表頭，不能有別的鍵；值都是一行文字，沒有多餘的空白。
    key 與前四欄要有字；金額四欄寫純數字（1000.5；不加千分位、幣別、正號），沒讀到的給空字串，那一格留空白。key 不能重複。
  - key 自己取，同一列每次都用同一個：寫過的列，之後數字變了，程式照 key 找回原本那一列來改；換了 key 會多寫一列。
    每次給全部的列：之前寫過、這次沒有給的列不動，列在 notes。
  - 給 AI 的規則，程式不檢查：一個會員一款遊戲一列。總投注額含贈禮（在遊戲名稱後面註明）；總輸贏是派彩合計，不是淨輸贏，表單的公式才會對。
    進入時資產是這款遊戲第一注之前的餘額，離開時資產是最後一注結算以後的。測試時間照分頁裡已經有的寫法。
    一本表單有好幾站時，測試帳號後面自己註明站名，例如 member01（示範站）；沒有寫的列在 notes。
  - 新的列寫在最後一筆的下一列。後面三欄是表單的公式，不寫，也不比顯示的內容：寫完重新讀分頁以後，公式顯示「派彩錯誤」的由 AI 自己核對、說明。
    公式的列數不夠時先列出 extend_formulas（往下複製公式），重新讀取以後才做批次。
  - 寫過的列有一格被別人改過，或要寫的格子已經有別的內容：整列都不寫，列在 conflicts。

supplements：全檢表有、test case 沒有寫到，由 AI 自己寫測法去測的項目（計畫裡 method.source 是 supplement 的全檢表項目），結果填在全檢表。
  程式不會自己把它們加進 test case 分頁：先列出來，由 AI 問測試人員哪幾條要加；他說要的才用 --item 加，沒說要的不動。
  好幾站共用一本表單時只加一次，在第一站的資料夾做，每一站的結果一起寫。
  - 不給 --item：只看，不寫。用 test case 分頁最後讀的內容，不管是什麼時候讀的。
    items 是至少一站測過（有寫過結果，或測試人員決定過）、分頁裡還沒有的：識別碼、名稱、測試內容（計畫現在寫的做法）、預期結果、每一站現在的情況。
    added 是分頁裡已經有的：有一列的測試內容跟它相同，而且那一列的主測試項目、次項目或子項目是這個項目名稱。
    測試內容相同、項目名稱卻不是它的那一列不算：做法寫得一樣的可能是另一項。這種照樣列在 items，並在 notes 說是第幾列，由測試人員看是不是同一項。
    left_out 是還不能加的與原因：每一站都還沒測過，或計畫沒有寫做法、預期結果。這間遊戲商沒有 test case 分頁時三種都是空的，原因在 notes。
  - 給 --item（可以好幾個，識別碼照上面列的）：每一項加一列，接在最後一條 case 的下面，做成一批。欄位照分頁現在的表頭找，寫這幾格：
    項次接著編；項目名稱寫在主測試項目（沒有那一欄就寫次項目，再沒有就寫子項目；三欄都沒有時，寫在測試內容的最前面）；測試內容；預期結果；
    每一站的結果，寫在那一站的欄，照分頁裡已經有的寫法（同 results）；備註寫「全檢表補測」。
    還沒有確定結果的站留空，原因在 rows 的 sites：待複查、待人工確認、沒測、還沒有計畫、計畫的確認紀錄不符、只測指定 case 的站。
    加過的列程式不會再改：之後結果變了、留空的有了結果，由測試人員直接改那一格。
  - 會停下的（什麼都不寫）：不是第一站的資料夾；這間遊戲商沒有 test case 分頁；--item 不是補測的項目（不在清單或計畫裡、是 case 或事前確認、
    只由 case 判定）、每一站都還沒測過、已經加過、同一項寫了兩次；最後一條 case 下面不是空白的列，或是隱藏的列；有結果要寫的站在分頁裡沒有欄位。
    其他同 results：計畫要確認過；分頁要是 30 分鐘內讀的、上一批核對過、別站沒有在寫；要寫的格子不是空白的不會蓋掉。
    分頁最後面隱藏的列，讀的時候看不出來（同投注紀錄）：貼上時 sheet_writer.js 會再核對要寫的格子是空白的。
  - notes：新增的列程式只寫文字，沒有設下拉選單與格式；加過的列不會再改；分頁裡測試內容相同、項目名稱不同的列；留空的結果；
    分頁沒有備註欄、沒有可以寫項目名稱的欄；最後一條 case 在群組標題下面（新增的列會被讀成同一組）。

一本表單有好幾站時，一次只做一站：別站在同一個分頁的批次還沒核對，或分頁與欄位還沒補完，就會停下。

最後一行輸出 {"ok": true, …}：
  layout {"done", "steps", "to_read", "batches"（還沒核對的批次編號）, "notes"}；layout-check {"tabs": {分頁的代號: {"name", "gid"}}, "notes"}；
  results {"batches", "tabs", "notes"}；tabs 每一筆 {"provider", "tab", "read_at" 分頁什麼時候讀的, "filled" 已經填好的格數, "to_write" 要寫的格數,
    "conflicts" 別人寫了不同內容、或這一項的文字改過的, "by_others" 沒有結果、但別人寫了字的, "no_result" 沒有結果的, "hidden" 在隱藏的列的}，後四種是 [{"id", "label", "why"}]；
  records {"batches", "steps", "to_read", "tab", "read_at", "filled" 已經是檔案裡寫的內容的列數, "to_write" 要寫的列數,
    "conflicts" 表單上有別的內容、整列沒有寫的 [{"row" 那一列的 key, "why"}], "notes"}；
  supplements 不給 --item {"batches"（一定是 []）, "tab", "read_at"（沒有 test case 分頁時都是 null）, "items" [{"id", "label", "method", "expect", "sites"}],
    "added" [{"id", "label", "row" 在第幾列}], "left_out" [{"id", "label", "why"}], "notes"}；
    sites 是這次的每一站各一筆 {"site", "state" 全檢表這一項在那一站的狀態（結果不能用是 null）, "value" 那一站的欄要寫的字（留空是空字串）, "text" 現在的情況}；
  supplements --item {"batches", "tab", "read_at", "rows" 新增的每一列 [{"id", "label", "row" 第幾列, "no" 項次, "sites"}], "notes"}；
  status {"tabs" 同 results, "records" {"tab", "read_at", "filled" 這一站寫過、現在還是那個內容的列數, "conflicts" 寫過以後被改掉的 [{"row", "why"}]}（不能比是 null）,
    "problems" 還不能比的與原因, "notes"}。
退出碼：0 成功；1（layout、layout-check）跟應該的樣子不同；2 輸入不對，或不能做（沒有寫入任何東西）。
"""
import os
import sys

import build_snapshot
import common
import kinds
import plan_approve
import runs
import sheet_batch
import sheet_layout
import sheet_parse
import status
from common import Refused, a1, norm
from shapes import is_one_line
from sheet_layout import PC, RECORD_HEADS, CaseTab, Checklist, Form, Grid, Layout, alike, before_file, other_sites, state_of

CASE_VALUES = {"pass": "PASS", "fail": "FAIL", "no_feature": "無此功能", "cannot_test": "無法測試"}
NO_REPORT, REPORT_KINDS = "無此報表", ("report_field", "report_total")
RECORD_FIELDS, RECORD_AMOUNTS = RECORD_HEADS[:8], RECORD_HEADS[4:8]  # 投注紀錄由 AI 給的八欄；後四欄是金額
CHANGED = """\
下面的地方跟應該的樣子不同，沒有做任何事：
  - 複製錯、貼錯、改錯名稱的：在試算表復原，重新讀取那個分頁，再執行一次。
  - 測試人員自己改的：請他說明，執行時加 --accept，原話由標準輸入送。"""


# ---- 做批次 ----


def refuse_while_others_write(session, gid, before):
    """表單是各站共用的，同一個分頁一次只能一站寫：別站在這個分頁的批次還沒核對、還在補這個分頁，或別站寫完以後這一站還沒重新讀取，丟 Refused。

    before 是這一站剛讀的擷取檔名稱。做一批（sheet_batch.new）以前呼叫。
    """
    capture, problems = sheet_batch.read_tab(session, gid, before), []
    for site in other_sites(session):
        waiting = [str(batch["n"]) for batch in sheet_batch.unchecked(site.session) if batch["gid"] == gid]
        state = state_of(site.session)
        adding = not state["checked_at"] and gid in [tab["gid"] for key, tab in state["tabs"].items() if key in state["before"]]
        if waiting:
            problems.append(f"{site.label} 在同一個分頁的第 {'、'.join(waiting)} 批還沒有核對：先在 {site.session} 做完（sheet_batch.py check；不寫了就 drop），再重新讀取這個分頁")
        elif adding:
            problems.append(f"{site.label} 還在補同一個分頁：先在 {site.session} 做完 fill.py layout 與 layout-check，再重新讀取這個分頁")
        elif any(record["gid"] == gid and record["read_at"] > capture["captured_at"] for record in sheet_batch.checked(site.session).values()):
            problems.append(f"lists/raw/{before}.json 是 {site.label} 寫完以前讀的，沒有它寫的內容；請重新讀取這個分頁")
    if problems:
        raise Refused(*problems)


def refuse_unless_ready(session, gid, before):
    """現在可以寫這個分頁：上一批核對過了，內容是剛讀的，別站也沒有在寫。"""
    sheet_batch.refuse_unless_ready(session, sheet_batch.read_tab(session, gid, before), before)
    refuse_while_others_write(session, gid, before)


def make(session, writes):
    """做成批次，回傳各批的編號。全部檢查過才開始做，有一批不行就一批都不做。writes 的每一筆是 sheet_batch.new 的參數。"""
    problems = []
    for each in writes:
        try:
            refuse_unless_ready(session, each["gid"], each["before"])
        except Refused as e:
            problems += e.args
        problems += sheet_batch.cell_problems(sheet_batch.read_tab(session, each["gid"], each["before"]), each["cells"], each["recomputed"])
    if problems:
        raise Refused(*problems)
    return [batch["n"] for each in writes if (batch := sheet_batch.new(session, **each))]


def how_is(value, shown, mine):
    """一格現在的情況。value 是要寫的（沒有結果是空字串），shown 是表單上的，mine 是自己寫過的那一格（沒有是 None）。"""
    if sheet_batch.same(value, shown):
        return "filled" if value else "no_result"
    if not shown or (mine and sheet_batch.same(mine["value"], shown)):
        return "to_write"
    return "conflicts" if value else "by_others"


def left_from_before(value, shown, mine):
    """重測：這次還沒有結果，表單上還是以前那一次寫的。留著，不清成空白。"""
    return not value and bool(shown) and bool(mine) and bool(mine.get("again")) and sheet_batch.same(mine["value"], shown)


# ---- 補分頁與欄位 ----


def again_of(a):
    """layout --again 給的資料夾：以前測同一站、同一本表單的。沒給是 None（照 fill/layout.json 記的）。"""
    if not a.again:
        return None
    book, site, problems = common.read_session(a.session, "session.json")["book"]["id"], runs.site_of(a.session), []
    for path in a.again:
        if common.same_path(path, a.session):
            problems.append(f"--again：{path} 就是這一次的資料夾，要給以前測的那一個")
        elif common.read_session(path, "session.json")["book"]["id"] != book:
            problems.append(f"--again：{path} 不是同一本表單")
        elif not alike(runs.site_of(path).label, site.label):
            problems.append(f"--again：{path} 不是同一站（這次是 {site.label}）")
    if problems:
        raise Refused(*problems)
    return [os.path.abspath(path).replace("\\", "/") for path in a.again]


def save(form, layout, quote, checked=False):
    """存 fill/layout.json 與各分頁原本的樣子。quote 是測試人員對不同的地方的說明，之後就從現在的樣子算起。"""
    state, now = form.state, common.now_ts()
    if layout.changed:
        state["accepted"].append({"at": now, "differences": layout.changed, "quote": quote})
        names = {tab["gid"]: tab["name"] for tab in form.read(form.book_id, None)[1]["tabs"]}
        state["original"] = [{"name": names[tab["gid"]], "gid": tab["gid"]} for tab in layout.original if tab["gid"] in names]
        layout.baselines.update(layout.changed_tabs)
    tabs = {tab.key: tab for tab in layout.tabs}
    state.update(at=now, steps=layout.steps or (state["steps"] if layout.to_read else []), read={**state["read"], **layout.read}, columns=layout.columns,
                 before=sorted({*state["before"], *layout.baselines}), tabs={key: tab.found for key, tab in tabs.items() if tab.found})
    if layout.writes or layout.to_read:
        state["checked_at"] = None
    texts = {before_file(form.session, tabs[key]): common.json_text(capture) for key, capture in layout.baselines.items()}
    if checked:
        copied = [tab.found["gid"] for tab in layout.tabs if tab.source]
        state.update(checked_at=now, settled=sorted({*state["settled"], *copied}), steps=[], read={}, columns={}, before=[])
    common.write_texts_atomic({**texts, sheet_batch.file_of(form.session, sheet_layout.STATE): common.json_text(state)})


def look_at_layout(a, again=None):
    """（Form, Layout）。again 見 again_of。別站還在補就停下；同一個分頁別站還在寫，看到的不同可能是寫到一半，也停下。"""
    for site in other_sites(a.session):
        state = state_of(site.session)
        if state["at"] and not state["checked_at"]:
            raise Refused(f"{site.label} 的分頁與欄位還沒有補完：先在 {site.session} 做完 fill.py layout 與 layout-check，再做這一站")
    form = Form(a.session, again)
    layout = Layout(form)
    keys = {*layout.changed_tabs, *layout.read, *layout.baselines} - {""}
    for tab in layout.tabs:
        if tab.found and tab.key in keys:
            refuse_while_others_write(a.session, tab.found["gid"], form.read(form.book_id, tab.found["gid"])[0])
    return form, layout


def tell_changed(layout):
    print(CHANGED)
    return common.fail(layout.changed, common.EXIT_FAIL)


def do_layout(a):
    form, layout = look_at_layout(a, again_of(a))
    if layout.changed and a.quote is None:
        return tell_changed(layout)
    before = form.state["steps"]
    batches = make(a.session, layout.writes)
    if layout.steps or layout.baselines or layout.changed or form.state["at"] or form.again:  # 只是要讀分頁、還沒有開始補的，不用存
        save(form, layout, a.quote)
    batches = sorted(layout.waiting + batches)
    if layout.steps:
        print("在試算表照順序做：")
    elif layout.to_read and before:
        print("上次列的步驟，做過的不用再做：")
    for nth, step in enumerate(layout.steps or (before if layout.to_read else []), 1):
        print(f"  {nth}. {step['text']}")
    tell_to_read(layout.to_read, bool(layout.steps))
    if batches:
        print(f"第 {'、'.join(map(str, batches))} 批還沒有核對：照 sheet_batch.py show 貼上，重新讀取分頁，執行 sheet_batch.py check")
    tell_notes(layout.notes)
    done = not (layout.steps or layout.to_read or batches)
    print("分頁與欄位都有了，接著執行 fill.py layout-check" if done else "做完以後，再執行一次 fill.py layout")
    return finish({"done": done, "steps": layout.steps, "to_read": layout.to_read, "batches": batches, "notes": layout.notes})


def tell_to_read(to_read, after_steps):
    if to_read:
        print("做完步驟以後，重新讀取：" if after_steps else "先重新讀取：")
    for each in to_read:
        where = f"（gid {each['gid']}）" if each["gid"] else "" if each["name"].startswith("index-book") else "（剛新增的，gid 看分頁清單）"
        print(f"  - {each['tab']}{where}，存成 {each['name']}")


def do_layout_check(a):
    form, layout = look_at_layout(a)
    if layout.to_read or layout.writes or layout.waiting:  # 有步驟時一定也有要讀的
        raise Refused("分頁與欄位還沒有補完，不能核對：先執行 fill.py layout，照它列的做到 done 是 true")
    if layout.changed and a.quote is None:
        return tell_changed(layout)
    save(form, layout, a.quote, checked=True)
    tell_notes(layout.notes)
    print("分頁與欄位核對過了，可以填結果")
    return finish({"tabs": form.state["tabs"], "notes": layout.notes})


def laid_out(session):
    form = Form(session)
    if not form.state["checked_at"]:
        raise Refused("表單的分頁與欄位還沒有補好、核對過：先執行 fill.py layout，照它列的做到 done 是 true，再執行 fill.py layout-check")
    return form


# ---- 全檢表與 test case ----


def reason_of(found):
    """還沒有結果的原因，給人看的。"""
    labels = {**sheet_parse.VERDICT_LABELS, **status.STATE_LABELS}
    reason = found["reason"] and (status.REASON_LABELS.get(found["reason"]) or kinds.SKIP_REASONS.get(found["reason"], found["reason"]))
    return "：".join(filter(None, (labels.get(found["state"], found["state"]), reason)))


def rows_now(items, listed, capture, same_item, read_again, where):
    """{識別碼: 現在第幾列；在隱藏的列是 None，找不到內容相同的是 0}。listed 是清單存檔裡這個分頁的來源，same_item(項目, 列) 看那一列是不是這一項。

    先看原本那一列；有任何一項不在原位（有人增加、刪除過列，或改過文字），就整個分頁重新對：read_again() 是現在的 {內容的雜湊: 第幾列}。
    """
    hidden = set(capture["hidden_rows"])
    if all(item["row"] in hidden or same_item(item, item["row"]) for item in items):
        return {item["id"]: None if item["row"] in hidden else item["row"] for item in items}
    if hidden - set(listed["hidden_rows"]):
        raise Refused(f"「{where}」分頁的列移動過，或項目的文字改過，又有隱藏的列（第 {'、'.join(map(str, sorted(hidden)))} 列），分不出每一項在哪一列；請測試人員取消隱藏，再重新讀取分頁")
    now = read_again()
    return {item["id"]: now.get(item["hash"], 0) for item in items}


class Fill:
    """一個分頁要填的結果。cells 是每一格：項目、位置、要寫的值、現在的情況（how_is 的結果，或 hidden）、原因。"""

    def __init__(self, form, provider, key):
        tab = form.state["tabs"][key]
        self.form, self.provider, self.gid, self.title = form, provider, tab["gid"], tab["name"]
        self.name, self.capture = form.read(form.book_id, self.gid)
        self.mine, self.cells = form.written(self.gid), []
        self.grid = None  # 改完的分頁，由 checklist_fill、cases_fill 放進來
        self.labels = {item_id: common.fill_name(item["label"], provider["name"]) for item_id, item in build_snapshot.index_items(form.snapshot).items()}

    def add(self, item_id, row, cols, value, why):
        """一項的結果，要寫在這幾欄；row 見 rows_now。"""
        for col in cols:
            at, shown = (a1(row, col), self.grid.get(row, col)) if row else ("", "")
            mine = self.mine.get((row, col))
            kept = left_from_before(value, shown, mine)
            how = "no_result" if kept else how_is(value, shown, mine) if row else "no_result" if not value else "hidden" if row is None else "conflicts"
            words = {"hidden": "在隱藏的列，看不到也不能寫", "by_others": f"{at} 已經寫「{shown}」；{why}",
                     "conflicts": f"{at} 已經寫「{shown}」，這次的結果是「{value}」" if row else "分頁裡找不到內容相同的這一項（文字改過，或整列刪掉了），請測試人員看過",
                     **({"no_result": f"{why}；{at} 留著上次的「{shown}」"} if kept else {})}
            self.cells.append({"id": item_id, "label": self.labels[item_id], "row": row, "col": col, "value": value, "how": how, "why": words.get(how, why)})

    def write(self):
        """要寫的這一批（sheet_batch.new 的參數）；沒有要寫的是 None。"""
        for cell in self.cells:
            if cell["how"] == "to_write":
                self.grid.put(cell["row"], cell["col"], cell["value"], cell["label"])
        cells = self.grid.cells()
        return cells and {"purpose": f"{self.provider['name']} 的結果", "gid": self.gid, "tab": self.title, "before": self.name, "cells": cells, "recomputed": self.grid.recomputed()}

    def about(self):
        of = lambda how: [{key: cell[key] for key in ("id", "label", "why")} for cell in self.cells if cell["how"] == how]
        return {"provider": self.provider["name"], "tab": self.title, "read_at": self.capture["captured_at"], "filled": len(of("filled")), "to_write": len(of("to_write")),
                **{how: of(how) for how in ("conflicts", "by_others", "no_result", "hidden")}}


def checklist_fill(form, provider, found):
    """全檢表：只有這一站這間遊戲商、這次測的平台那一欄。"""
    listed, fill = form.snapshot["checklists"][provider["type"]], Fill(form, provider, f"checklist-{provider['type']}")
    fill.grid = grid = Checklist(fill.capture, provider["type"], fill.title, fill.mine, form.platform)
    col = grid.own(form.site.label, provider["name"], form.platform, form.day)
    if col is None:
        raise Refused(f"「{fill.title}」分頁沒有 {form.site.label} {provider['name']} {form.platform} 的欄位了；重新讀取分頁，先執行 fill.py layout")
    now = {item["hash"]: item["row"] for item in grid.parsed["prechecks"] + grid.parsed["items"]}
    as_shown = sheet_batch.as_shown  # 清單存檔裡的文字換成比對用的樣子（很長的數字是記號），才跟分頁上讀到的一樣
    rows = rows_now(listed["prechecks"] + listed["items"], listed, fill.capture, lambda item, row: (grid.get(row, 1), grid.get(row, 2)) == (as_shown(item["name"]), as_shown(item["desc"])),
                    lambda: now, fill.title)
    for item_id, state in {**found["prechecks"], **found["checklist"]}.items():
        value = norm(state["answer"]) if state["state"] == "answered" else sheet_parse.VERDICT_LABELS.get(state["state"], "")
        fill.add(item_id, rows[item_id], [col], value, reason_of(state))
    return fill


def names_in_cases(form, name):
    """test case 分頁裡要當成這間遊戲商的名稱：它自己的，與公版寫的。"""
    return [name, *filter(None, [form.template_cases and form.template_cases["name"]])]


def case_words(state, kind, seen):
    """test case 分頁的一格：（要寫的字，還沒有確定的結果是空字串；現在的情況）。state 是 status.json 裡的那一項，kind 是計畫寫的種類，seen 是分頁裡出現過的寫法。

    PASS、FAIL、無此功能；報表類的項目沒有這個功能，而且分頁裡出現過「無此報表」時寫它。大小寫照分頁裡的。分頁裡沒有「無法測試」這種寫法時，無法測試的留空。
    """
    value, why = CASE_VALUES.get(state["state"], ""), reason_of(state)
    if state["state"] == "no_feature" and kind in REPORT_KINDS and NO_REPORT in seen:
        value = NO_REPORT
    value = next((text for text in seen if text.casefold() == value.casefold()), value)  # 照分頁裡的寫法
    if state["state"] == "cannot_test" and value not in seen:
        value, why = "", f"{why}；這個分頁沒有「{value}」這種寫法，要寫什麼請測試人員決定"
    return value, why


def cases_fill(form, provider, found):
    """test case：這一站的欄；只抽測的站寫在每一個站點欄。"""
    name, source = provider["name"], form.snapshot["cases"]["sources"][provider["name"]]
    fill = Fill(form, provider, "cases-" + common.safe_name(name))
    fill.grid = grid = CaseTab(fill.capture, source["columns"], fill.title)
    own = grid.own(form.site.label)
    cols = list(grid.labels()) if form.sampled else [own] if own else []
    if not cols:
        raise Refused(f"「{fill.title}」分頁沒有 {form.site.label} 的欄位了；重新讀取分頁，先執行 fill.py layout")
    names = names_in_cases(form, name)
    as_shown = lambda text: common.fill_name(sheet_parse.canonicalise(sheet_batch.as_shown(text), names)[0], name).casefold()

    def same_item(case, row):
        number = sheet_parse.NUMBER.fullmatch(grid.get(row, source["columns"]["no"]))
        return bool(number) and int(number[1]) == case["no"] and all(as_shown(grid.get(row, source["columns"][key])) == as_shown(common.fill_name(case[key], name)) for key in ("action", "expected"))

    def read_again():
        parsed, problems = sheet_parse.parse_cases(fill.capture, names)
        if problems:
            raise Refused(*(f"「{fill.title}」分頁：{problem}" for problem in problems))
        rows = {case["hash"]: parsed["rows"][case["id"]] for case in parsed["items"]}
        # 名稱最後是類型的遊戲商（甲電子）：公版寫「樣板商電子」的那幾項，換成「甲電子」以後雜湊跟清單存檔的不同，照換好名稱的文字再對一次
        words = lambda case: tuple(as_shown(common.fill_name(case[key], name)) for key in ("action", "expected"))
        shown = {}
        for case in parsed["items"]:
            shown.setdefault(words(case), []).append(parsed["rows"][case["id"]])
        for case in cases:
            found = shown.get(words(case), [])
            if case["hash"] not in rows and len(found) == 1:
                rows[case["hash"]] = found[0]
        return rows

    cases = [{**case, "row": source["rows"][case["id"]]} for case in form.snapshot["cases"]["items"]]
    rows = rows_now(cases, source, fill.capture, same_item, read_again, fill.title)
    seen = dict.fromkeys([*(grid.get(row, col) for row in rows.values() if row for col in grid.labels()), *source["values_seen"]])
    kind_of = {entry["id"]: entry["kind"] for entry in common.read_session(form.session, "plan.json")["entries"]}
    elsewhere = {case for site in form.others for case in form.sampled_by(site)}  # 由那一站測，結果也由那一站寫
    for item_id, state in found["cases"].items():
        if item_id in elsewhere or (form.sampled and item_id not in form.sampled):
            continue
        fill.add(item_id, rows[item_id], cols, *case_words(state, kind_of.get(item_id), seen))
    return fill


def tabs_to_fill(form, provider):
    """一間遊戲商要填的分頁，各用哪一個函式。"""
    has_cases = form.platform == PC and form.snapshot["cases"] and provider["name"] in form.snapshot["cases"]["sources"]
    return [*([] if form.sampled else [checklist_fill]), *([cases_fill] if has_cases else [])]


LISTED = {"conflicts": "表單上已經有別的內容，沒有寫", "hidden": "沒有填", "by_others": "沒有結果，表單上的字不是程式寫的，沒有動", "no_result": "還沒有結果，留空白"}


def tell_tab(about):
    print(f"{about['provider']}「{about['tab']}」（{about['read_at']} 讀的）：已經填好 {about['filled']} 格，要寫 {about['to_write']} 格")
    for how, words in LISTED.items():
        whys = {}
        for each in about[how]:
            whys.setdefault(each["why"], []).append(each["label"])
        if whys:
            print(f"  {words}：")
            for why, labels in whys.items():
                print(f"    - {why}：{'、'.join(labels)}")
    if about["conflicts"]:
        print("  已經寫了別的結果的：要用這次的，請測試人員先清空那一格；要留著舊的，請他把那一欄的表頭改名，再執行 layout 新增一欄")


def provider_named(form, name):
    """--provider 給的遊戲商；這次沒有就丟 Refused。"""
    provider = next((each for each in form.lists["providers"] if each["name"] == norm(name)), None)
    if provider is None:
        raise Refused(f"--provider：這次沒有「{name}」，只有 {'、'.join(each['name'] for each in form.lists['providers'])}")
    return provider


def do_results(a):
    form = laid_out(a.session)
    provider = provider_named(form, a.provider)
    results = status.build(a.session)["providers"][provider["name"]]
    found = [each(form, provider, results) for each in tabs_to_fill(form, provider)]
    batches = make(a.session, list(filter(None, (each.write() for each in found))))
    tabs, notes = [each.about() for each in found], [note for each in found for note in each.grid.notes]
    for about in tabs:
        tell_tab(about)
    tell_notes(notes)
    tell_batches(batches)
    return finish({"batches": batches, "tabs": tabs, "notes": notes})


def tell_batches(batches):
    print(f"做成第 {'、'.join(map(str, batches))} 批：照 sheet_batch.py show 貼上，重新讀取分頁，執行 sheet_batch.py check" if batches else "沒有要寫的格子")


# ---- 全檢表補測的項目加進 test case 分頁 ----

SUPPLEMENT_NOTE = "全檢表補測"  # 新增的列，備註寫這個
NAME_COLUMNS = ("main", "sub", "detail")  # 項目名稱寫在第一個有的欄：主測試項目、次項目、子項目
NOT_CHANGED_LATER = "加過的列程式不會再改：之後結果變了、留空的有了結果，由測試人員直接改那一格"


def cell_text(text, provider):
    """計畫或清單裡的一段文字寫進一格的樣子：{遊戲商} 換成名稱；可以有好幾行，空白的行與多餘的空白去掉。"""
    return "\n".join(filter(None, map(norm, common.fill_name(text, provider).split("\n"))))


def was_tested(found):
    """這一項在一站測過沒有：有寫過結果，或測試人員決定過（跟全部站點的報告相同）。found 是 status.json 裡的那一項。"""
    return found["state"] not in ("not_tested", "excluded") or any(target["rows"] for target in found["targets"].values())


def checklist_of(site, provider):
    """一站這間遊戲商全檢表每一項現在的狀態：（{識別碼: status.json 裡的那一項}, None）。那一站的結果現在不能用時是（None, 原因）。

    不能用的：還沒有計畫、紀錄讀不出來、計畫的確認紀錄不符（同 status.py，設定檔之後改了不算）、那一站沒有測這間遊戲商。
    """
    if not os.path.exists(os.path.join(site.session, "plan.json")):
        return None, "還沒有計畫"
    try:
        codes = status.approval_problems(site.session)
        found = None if codes else status.build(site.session)["providers"].get(provider)
    except status.UNREADABLE as e:
        return None, f"紀錄讀不出來（{type(e).__name__}：{e}）"
    if codes:
        return None, "；".join(plan_approve.LABELS[code] for code in codes)
    return (found["checklist"], None) if found else (None, "沒有測這間遊戲商")


class Supplements:
    """全檢表補測的項目（計畫裡 method.source 是 supplement 的全檢表項目），哪些可以加進這間遊戲商的 test case 分頁。sites 是這次的全部站點，照順序。

    建立時只看，不寫：items 是至少一站測過、分頁裡還沒有的；added 是分頁裡已經有的；left_out 是還不能加的與原因。
    tab 是 None 時這間遊戲商沒有 test case 分頁，三種都是空的，原因在 notes。writing 是接著要做批次：分頁要是剛讀的、沒有別人在寫，才往下看。
    每一項的 sites 是每一站各一筆 {"site", "state", "value", "text"}：state 是全檢表這一項在那一站的狀態，那一站的結果不能用時是 None；
    value 是那一站的欄要寫的字（case_words），還沒有確定的結果是空字串；text 是現在的情況，或結果不能用的原因。
    """

    def __init__(self, form, provider, sites, writing=False):
        self.form, self.provider, self.name, self.sites = form, provider, provider["name"], sites
        self.tab = self.read_at = None
        self.items, self.added, self.left_out, self.notes, self.texts = [], [], [], [], {}
        cases, key = form.snapshot["cases"], "cases-" + common.safe_name(provider["name"])
        if not (cases and self.name in cases["sources"]):
            self.notes.append(f"{self.name} 這次沒有 test case 分頁：補測的項目沒有地方加，結果只填在全檢表")
            return
        if key not in form.state["tabs"]:
            raise Refused(f"表單還沒有 {self.name} 的 test case 分頁：先執行 fill.py layout，照它列的做到 done 是 true，再執行 fill.py layout-check")
        self.fill = fill = Fill(form, provider, key)
        if fill.capture is None:
            raise Refused(f"還沒有讀過「{fill.title}」分頁（gid {fill.gid}）；讀取以後再執行一次")
        if writing:
            refuse_unless_ready(form.session, fill.gid, fill.name)
        source = cases["sources"][self.name]
        self.grid = CaseTab(fill.capture, source["columns"], fill.title)  # 欄位跟這次的清單不同就停下，同 results
        self.names = names_in_cases(form, self.name)
        parsed, problems = sheet_parse.parse_cases(fill.capture, self.names)  # 分頁現在的樣子：最後一條 case 在哪裡、已經有哪些 case
        if problems:
            raise Refused(*(f"「{fill.title}」分頁：{problem}" for problem in problems))
        self.tab, self.read_at = fill.title, fill.capture["captured_at"]
        self.columns, self.cases, self.rows, self.titles = parsed["columns"], parsed["items"], parsed["rows"], parsed["group_titles"]
        self.name_col = next((self.columns[key] for key in NAME_COLUMNS if self.columns[key]), None)
        self.seen = dict.fromkeys([*(self.grid.get(row, col) for row in self.rows.values() for col in self.grid.labels()), *source["values_seen"]])
        sampling = "只測指定的 case，沒有測全檢表"
        self.results = [(site, *((None, sampling) if form.sampled_by(site) else checklist_of(site, self.name))) for site in sites]
        self.index = build_snapshot.index_items(form.snapshot)
        self.entries = {entry["id"]: entry for entry in common.read_session(form.session, "plan.json")["entries"]}
        for entry in filter(self.is_supplement, self.entries.values()):
            self.sort(entry)

    def is_supplement(self, entry):
        """計畫的這一筆是不是這間遊戲商全檢表補測的項目：全檢表的測試項目，測法是 AI 自己寫的。"""
        item = self.index.get(entry["id"])
        return (bool(item) and item["section"] == "item" and entry["method"]["source"] == "supplement"
                and build_snapshot.applies(self.form.snapshot, entry["id"], self.provider))

    def shown(self, text):
        """比對用的文字：遊戲商名稱的幾種寫法當成同一個，不分大小寫，不管多餘的空白與換行；很長的數字換成記號（分頁上讀到的就是記號）。"""
        return common.fill_name(sheet_parse.canonicalise(sheet_batch.as_shown(text), self.names)[0], self.name).casefold()

    def rows_of(self, name, action):
        """分頁裡測試內容跟這一項相同的列：（項目名稱也是它的那一列, 項目名稱不是它的那一列）；沒有是 None。

        兩樣都相同才算已經有這一項。只比測試內容的話，做法寫得一樣的另一項會被當成加過，就沒有人再問它；所以名稱不同的只提醒，由測試人員看。
        名稱看那一列的主測試項目、次項目、子項目（含上面的群組標題）。分頁沒有可以寫名稱的欄時，名稱寫在測試內容的最前面，只比測試內容。
        """
        same = lambda one, other: self.shown(one) == self.shown(other)
        alike = [case for case in self.cases if same(case["action"], action)]
        named = [case for case in alike if not self.name_col or any(same(part, name) for part in case["path"])]
        others = [case for case in alike if case not in named]
        return tuple(self.rows[found[0]["id"]] if found else None for found in (named, others))

    def sort(self, entry):
        """一項放進 items、added 或 left_out。"""
        item_id, about = entry["id"], {"id": entry["id"], "label": self.fill.labels[entry["id"]]}
        name, method, expect = (cell_text(text, self.name) for text in (self.index[item_id]["name"], entry["method"]["text"], entry["expect"]))
        action = method if self.name_col else f"{name}：{method}"
        sites, tested = [], False
        for site, states, problem in self.results:
            found = states.get(item_id) if states is not None else None
            value, text = case_words(found, entry["kind"], self.seen) if found else ("", problem or "不在這一站的範圍")
            sites.append({"site": site.label, "state": found["state"] if found else None, "value": value, "text": text})
            tested = tested or bool(found and was_tested(found))
        row, alike = self.rows_of(name, action) if method and expect else (None, None)
        if not (method and expect):
            self.left_out.append({**about, "why": "計畫沒有寫做法或預期結果：加進去以後，這個分頁會讀不出來"})
        elif row:
            self.added.append({**about, "row": row})
        elif not tested:
            self.left_out.append({**about, "why": "每一站都還沒測過：" + "；".join(f"{each['site']} {each['text']}" for each in sites)})
        else:
            self.items.append({**about, "method": method, "expect": expect, "sites": sites})
            self.texts[item_id] = {"name": name, "action": action, "expect": expect, "alike": alike}

    def alike_notes(self, items):
        """items 裡，分頁有一列的測試內容跟它相同、項目名稱卻不是它的：可能是測試人員自己加過，要他看。"""
        return [f"{each['label']}：「{self.tab}」第 {self.texts[each['id']]['alike']} 列的測試內容跟它相同，但那一列的項目名稱不是它；是同一項就不用再加，請測試人員看過"
                for each in items if self.texts[each["id"]]["alike"]]

    # ---- 加進分頁 ----

    def why_not(self, item_id):
        """--item 給的這一項不能加的原因；可以加是 None。"""
        item, entry = self.index.get(item_id), self.entries.get(item_id)
        if item is None:
            return f"這次的清單沒有「{item_id}」；識別碼照不給 --item 時列出的寫"
        label = self.fill.labels[item_id]
        if item["section"] != "item":
            return f"「{label}」是{'一條 case，本來就在 test case 分頁' if item['section'] == 'case' else '事前確認'}，不是全檢表補測的項目"
        if not build_snapshot.applies(self.form.snapshot, item_id, self.provider):
            return f"「{label}」是{item['type']}的項目，{self.name} 沒有這一項"
        if entry is None:
            return f"計畫裡沒有「{label}」這一項"
        if entry["method"]["source"] != "supplement":
            return f"「{label}」只由 case 判定，不是補測的項目：test case 分頁已經有判定它的 case"
        added = next((each for each in self.added if each["id"] == item_id), None)
        left = next((each for each in self.left_out if each["id"] == item_id), None)
        if added:
            return f"「{label}」已經加過：「{self.tab}」第 {added['row']} 列的項目名稱與測試內容跟它相同"
        return f"「{label}」還不能加：{left['why']}" if left else None

    def refuse_unless_addable(self, ids):
        """--item 給的每一項都要可以加；有不行的全部列出來，一項都不加。"""
        repeated = [f"--item：「{item_id}」寫了 {ids.count(item_id)} 次；一項只加一列" for item_id in dict.fromkeys(ids) if ids.count(item_id) > 1]
        problems = repeated + [f"--item：{why}" for why in map(self.why_not, dict.fromkeys(ids)) if why]
        if problems:
            raise Refused(*problems)

    def write(self, ids):
        """ids 各加一列，接在最後一條 case 的下面：（要寫的這一批，sheet_batch.new 的參數；新增的每一列 [{"id", "label", "row", "no", "sites"}]）。

        下面那幾列要是看得到的空白列，有結果要寫的站要有自己的欄，不然丟 Refused。該提醒的事加進 notes。
        """
        grid, title, last = self.grid, self.tab, self.cases[-1]
        top = self.rows[last["id"]]
        rows = range(top + 1, top + len(ids) + 1)
        hidden = sorted(set(rows) & set(self.fill.capture["hidden_rows"]))
        if hidden:
            raise Refused(f"「{title}」最後一條 case（第 {top} 列）下面的第 {'、'.join(map(str, hidden))} 列是隱藏的，看不到有沒有內容；"
                          "請測試人員清除篩選、取消隱藏，再重新讀取分頁")
        taken = sorted(spot for spot in grid.shown if spot[0] in rows)
        if taken:
            raise Refused(f"「{title}」最後一條 case（第 {top} 列）下面的 {a1(*taken[0])} 是「{grid.shown[taken[0]]}」，不是空白的列：新的列要接在最後一條 case 的下面。"
                          "請測試人員看過：多的內容移走，合併的儲存格取消合併，再重新讀取分頁")
        chosen = [next(each for each in self.items if each["id"] == item_id) for item_id in ids]
        cols = {site.label: grid.own(site.label) for site in self.sites}
        without = [site for site in self.sites if not cols[site.label] and any(at["value"] for each in chosen for at in each["sites"] if at["site"] == site.label)]
        if without:
            raise Refused(*(f"「{title}」分頁沒有 {site.label} 的欄位，它的結果沒有地方寫：先在 {site.session} 做完 fill.py layout 與 layout-check，"
                            "重新讀取這個分頁，再執行一次" for site in without))
        made = []
        for nth, (row, each) in enumerate(zip(rows, chosen), 1):
            label, texts, no = each["label"], self.texts[each["id"]], last["no"] + nth
            grid.put(row, self.columns["no"], str(no), f"{label} 項次")
            if self.name_col:
                grid.put(row, self.name_col, texts["name"], f"{label} 項目名稱")
            grid.put(row, self.columns["action"], texts["action"], f"{label} 測試內容")
            grid.put(row, self.columns["expected"], texts["expect"], f"{label} 預期結果")
            for at in each["sites"]:
                if at["value"]:
                    grid.put(row, cols[at["site"]], at["value"], f"{label} {at['site']}")
            if self.columns["note"]:
                grid.put(row, self.columns["note"], SUPPLEMENT_NOTE, f"{label} 備註")
            made.append({"id": each["id"], "label": label, "row": row, "no": no, "sites": each["sites"]})
        blank = [f"{each['label']} 的 {at['site']}（{at['text']}）" for each in chosen for at in each["sites"] if cols[at["site"]] and not at["value"]]
        under = next((common.fill_name(each["title"], self.name) for each in reversed(self.titles) if last["no"] in each["cases"]), None)
        self.notes += [
            f"「{title}」第 {'、'.join(map(str, rows))} 列是新增的：程式只寫文字，沒有設下拉選單與格式；要跟上面的列一樣，由測試人員自己設定", NOT_CHANGED_LATER,
            *self.alike_notes(chosen),
            *([f"留空的結果 {len(blank)} 格，還沒有確定的結果：{'；'.join(blank)}"] if blank else []),
            *([] if self.columns["note"] else [f"「{title}」沒有備註欄：沒有寫「{SUPPLEMENT_NOTE}」"]),
            *([] if self.name_col else [f"「{title}」沒有主測試項目、次項目、子項目欄：項目名稱寫在測試內容的最前面"]),
            *([f"「{title}」最後一條 case 在「{under}」這個標題下面，新增的列下次會被讀成同一組：不是的話，請測試人員在新增的列上面加一列標題"] if under else []),
        ]
        cells = grid.cells()
        return {"purpose": f"{self.name} 的補測項目", "gid": self.fill.gid, "tab": title, "before": self.fill.name, "cells": cells, "recomputed": grid.recomputed()}, made


def tell_supplements(found):
    """不給 --item 時印的：可以加的、已經加過的、還不能加的。"""
    where = f"「{found.tab}」（{found.read_at} 讀的）" if found.tab else ""
    print(f"{found.name}{where} 全檢表補測的項目：可以加進 test case 分頁 {len(found.items)} 項，已經加過 {len(found.added)} 項，還不能加 {len(found.left_out)} 項")
    for each in found.items:
        print(f"  - {each['id']}　{each['label']}")
        print(f"    測試內容：{norm(each['method'])}")
        print(f"    預期結果：{norm(each['expect'])}")
        print("    " + "；".join(f"{at['site']}：{at['text']}" for at in each["sites"]))
    if found.items:
        print("  問測試人員哪幾條要加；他說要的才加，一項一個 --item，識別碼照上面的寫。沒說要的不加")
    for each in found.added:
        print(f"  已經加過：{each['label']}（第 {each['row']} 列）")
    for each in found.left_out:
        print(f"  還不能加：{each['label']}：{each['why']}")


def do_supplements(a):
    sites = runs.sites_of(a.session)
    if not common.same_path(sites[0].session, a.session):
        raise Refused(f"補測的項目只加一次，每一站的結果一起寫：在第一站的資料夾做，改用 --session {sites[0].session}")
    form = laid_out(a.session)
    if form.platform != PC:
        raise Refused("這次測的是手機版：test case 分頁的結果欄是電腦版的，補測的項目在電腦版那一次測試加")
    provider = provider_named(form, a.provider)
    found = Supplements(form, provider, sites, writing=bool(a.item))
    if not a.item:
        found.notes += found.alike_notes(found.items)
        tell_supplements(found)
        tell_notes(found.notes)
        return finish({"batches": [], "tab": found.tab, "read_at": found.read_at, "items": found.items, "added": found.added, "left_out": found.left_out,
                       "notes": found.notes})
    if found.tab is None:
        raise Refused(*found.notes)
    found.refuse_unless_addable(a.item)
    write, rows = found.write(a.item)
    batches = make(a.session, [write])
    print(f"{found.name}「{found.tab}」（{found.read_at} 讀的）：加 {len(rows)} 列")
    for each in rows:
        results = "、".join(f"{at['site']} {at['value'] or '留空（' + at['text'] + '）'}" for at in each["sites"])
        print(f"  - 第 {each['row']} 列，項次 {each['no']}：{each['label']}；{results}")
    tell_notes(found.notes)
    tell_batches(batches)
    return finish({"batches": batches, "tab": found.tab, "read_at": found.read_at, "rows": rows, "notes": found.notes})


# ---- 投注紀錄 ----

ROWS_FILE = '--file 的內容要是 {"rows": [每一列]}，只有 rows 這一個鍵；每一列是 {"key": …, ' + "、".join(f'"{head}"' for head in RECORD_FIELDS) + "}"


def is_amount(value):
    """金額的寫法：純數字，試算表不管用什麼格式顯示都核對得出來；沒讀到是空字串。"""
    return value == "" or (isinstance(value, str) and sheet_batch.PLAIN_NUMBER.fullmatch(value) is not None)


def row_problems(nth, row):
    """--file 的第 nth 列哪裡不合格式。"""
    if not isinstance(row, dict):
        return [f"第 {nth} 列要是一個物件"]
    name = f"第 {nth} 列" + (f"（{row['key']}）" if is_one_line(row.get("key")) else "")
    problems = [] if is_one_line(row.get("key")) else [f"{name}：key 要是一行文字，沒有多餘的空白；自己取，同一列每次都用同一個"]
    lacking, unknown = [head for head in RECORD_FIELDS if head not in row], [key for key in row if key not in ("key", *RECORD_FIELDS)]
    if lacking:
        problems.append(f"{name}：少了 {'、'.join(lacking)}；八個表頭都要給，沒讀到的金額給空字串")
    if unknown:
        problems.append(f"{name}：不認得的鍵 {'、'.join(map(str, unknown))}；只能有 key 與八個表頭（後面三欄是表單的公式，不用給）")
    for head in RECORD_FIELDS:
        if head in row and head in RECORD_AMOUNTS and not is_amount(row[head]):
            problems.append(f"{name}：{head} 要是純數字的文字，例如 \"1000.5\"，不加千分位、幣別、正號；沒讀到就給空字串：{row[head]!r}")
        elif head in row and head not in RECORD_AMOUNTS and not is_one_line(row[head]):
            problems.append(f"{name}：{head} 要是一行文字，要有字，沒有多餘的空白：{row[head]!r}")
    return problems


def read_rows(path):
    """records --file 的各列 [{"key", 八個表頭}]。只檢查格式；不合的全部列出來，丟 Refused。"""
    try:
        found = common.read_json(path)
    except OSError as e:
        raise Refused(f"--file：讀不到 {path}（{e.strerror}）") from None
    except ValueError as e:
        raise Refused(f"--file：{path} 不是 UTF-8 的 JSON（{e}）") from None
    if not isinstance(found, dict) or set(found) != {"rows"} or not isinstance(found["rows"], list):
        raise Refused(ROWS_FILE)
    problems = [problem for nth, row in enumerate(found["rows"], 1) for problem in row_problems(nth, row)]
    places = {}
    for nth, row in enumerate(found["rows"], 1):
        if isinstance(row, dict) and is_one_line(row.get("key")):
            places.setdefault(row["key"], []).append(nth)
    problems += [f"key「{key}」用了 {len(rows)} 次（第 {'、'.join(map(str, rows))} 列）：一個 key 是表單上的一列，不能重複" for key, rows in places.items() if len(rows) > 1]
    if problems:
        raise Refused(*problems)
    return found["rows"]


class Records:
    """投注紀錄分頁要寫什麼。rows 是 AI 給的各列（read_rows）；None 是只看這一站寫過的列還在不在。steps 是要先做的步驟；有步驟時還不能做批次。"""

    def __init__(self, form, rows=None):
        if "bets" not in form.state["tabs"]:
            raise Refused("表單與公版都沒有投注紀錄分頁；要填的話，請測試人員在表單新增「投注紀錄」分頁、寫上表頭，再重新讀取分頁清單，執行 fill.py layout")
        self.form, self.gid, self.title = form, form.state["tabs"]["bets"]["gid"], form.state["tabs"]["bets"]["name"]
        self.name, capture = form.read(form.book_id, self.gid)
        if capture is None:
            raise Refused(f"還沒有讀過「{self.title}」分頁（gid {self.gid}）；讀取以後存成 bets，再執行一次")
        self.grid, self.mine = Grid(capture), form.written(self.gid)
        self.steps, self.conflicts, self.notes, self.filled, self.to_write, self.keys = [], [], [], 0, 0, {}
        self.top, self.cols = sheet_layout.record_columns(capture, self.title)
        self.known = {}  # {key: 之前寫在第幾列}；每一格記著是哪一列紀錄的
        for _, cell in sorted(self.mine.items()):
            if isinstance(cell.get("record"), str):
                self.known.setdefault(cell["record"], cell["row"])
        if rows is None:
            self.look_back()
        else:
            self.place(capture, rows)

    def place(self, capture, rows):
        """每一列寫在哪裡：寫過的回到原本那一列，新的依序接在最後一筆下面。"""
        blank = iter(self.blank_rows(capture, sum(row["key"] not in self.known for row in rows)))
        for row in rows:
            self.put(row, self.known[row["key"]] if row["key"] in self.known else next(blank, None))
        given = {row["key"] for row in rows}
        left_out = [f"{key}（第 {row} 列）" for key, row in self.known.items() if key not in given]
        if left_out:
            self.notes.append(f"之前寫過、這次的檔案沒有給的列，沒有動：{'、'.join(left_out)}。只是換了 key 的話，同一筆紀錄會多寫一列，要用原本的 key")
        site = self.form.site.label
        unnamed = [row["key"] for row in rows if self.form.others and site.casefold() not in row["測試帳號"].casefold()]
        if unnamed:
            self.notes.append(f"這本表單有好幾站：測試帳號後面要註明站名，例如 member01（{site}）。這幾列沒有寫「{site}」：{'、'.join(unnamed)}")

    def look_back(self):
        """這一站寫過的每一列，現在還是不是寫的內容。"""
        heads, lines = {col: head for head, col in self.cols.items()}, {}
        for _, cell in sorted(self.mine.items()):
            if isinstance(cell.get("record"), str) and not cell.get("again"):
                lines.setdefault(cell["record"], []).append(cell)
        for key, cells in lines.items():
            changed = [cell for cell in cells if not sheet_batch.same(cell["value"], self.grid.get(cell["row"], cell["col"]))]
            if changed:
                self.conflicts.append({"row": key, "why": "；".join(
                    f"{a1(cell['row'], cell['col'])}（{heads.get(cell['col'], cell['about'])}）寫的是{sheet_batch.quoted(norm(cell['value']))}，"
                    f"現在是{sheet_batch.quoted(self.grid.get(cell['row'], cell['col']))}" for cell in changed)})
            else:
                self.filled += 1

    def blank_rows(self, capture, needed):
        """最後一筆下面的 needed 列。公式不夠時列出步驟，回傳空的。"""
        shown, first = self.grid.shown, self.cols[RECORD_HEADS[-1]]
        data = [self.cols[head] for head in RECORD_HEADS[:-1]]
        last = max((row for row, col in shown if row > self.top and col in data), default=self.top)
        rows, formulas = range(last + 1, last + needed + 1), [row for row, col in shown if row > self.top and col == first]
        hidden = sorted(set(rows) & set(capture["hidden_rows"]))
        if hidden:
            raise Refused(f"「{self.title}」分頁最後一筆下面的第 {'、'.join(map(str, hidden))} 列是隱藏的，看不到有沒有紀錄；請測試人員清除篩選、取消隱藏，再重新讀取分頁")
        without = [row for row in rows if row not in formulas]
        if not (without and formulas):  # 整個分頁都沒有公式的，沒有東西可以複製，直接寫
            return rows
        copy, paste = (f"{a1(top, first)}:{a1(bottom, first + 2)}" for top, bottom in ((max(formulas), max(formulas)), (without[0], rows[-1])))
        self.steps.append({"step": "extend_formulas", "tab": self.title, "copy": copy, "paste": paste,
                           "text": f"「{self.title}」分頁有公式的空白列不夠寫 {needed} 筆：選 {copy} 複製，貼在 {paste}"})
        return []

    def put(self, row, place):
        """一筆紀錄寫在第 place 列；None 是還沒有位置。有一格被別人改過，整列都不寫。"""
        name, spots = row["key"], {head: (place, self.cols[head]) for head in RECORD_FIELDS}
        hows = {head: how_is(row[head], self.grid.get(*spot), self.mine.get(spot)) for head, spot in spots.items()} if place else {}
        others = [head for head, how in hows.items() if how in ("conflicts", "by_others")]
        if others:
            self.conflicts.append({"row": name, "why": "；".join(f"{a1(*spots[head])}（{head}）是「{self.grid.get(*spots[head])}」，這次是{sheet_batch.quoted(row[head])}" for head in others)})
            return
        if place and "to_write" not in hows.values():
            self.filled += 1
            return
        self.to_write += 1
        if place:
            self.keys[place] = name
            for head, how in hows.items():
                if how == "to_write":
                    self.grid.put(*spots[head], row[head], f"{name} {head}")
            self.grid.formulas += sheet_layout.record_formulas(self.grid.shown, place, self.cols)

    def write(self):
        """要寫的這一批（sheet_batch.new 的參數）；沒有要寫的是 None。每一格記著是哪一列紀錄的（key），之後數字變了才找得到。"""
        cells = [{**cell, "record": self.keys[cell["row"]]} for cell in self.grid.cells()]
        return cells and {"purpose": "投注紀錄", "gid": self.gid, "tab": self.title, "before": self.name, "cells": cells, "recomputed": self.grid.recomputed()}

    def about(self):
        """status 與報告用的：寫過的列現在的情況。"""
        return {"tab": self.title, "read_at": self.grid.capture["captured_at"], "filled": self.filled, "conflicts": self.conflicts}


def tell_notes(notes):
    for note in notes:
        print(f"提醒：{note}")


def do_records(a):
    rows = read_rows(a.file)
    found = Records(laid_out(a.session), rows)
    refuse_unless_ready(a.session, found.gid, found.name)
    to_read = [{"name": sheet_layout.new_name(a.session, "bets"), "book_id": found.form.book_id, "gid": found.gid, "tab": found.title}] if found.steps else []
    write = found.write()
    batches = make(a.session, [write] if write and not found.steps else [])
    about = found.about()
    print(f"「{about['tab']}」（{about['read_at']} 讀的）：已經填好 {found.filled} 列，要寫 {found.to_write} 列")
    for each in found.conflicts:
        print(f"  表單上已經有別的內容，整列都沒有寫；請測試人員看過再決定：{each['row']}：{each['why']}")
    tell_notes(found.notes)
    for step in found.steps:
        print(f"先在試算表做：{step['text']}")
    if found.steps:
        tell_to_read(to_read, True)
        print("再執行一次 fill.py records")
    else:
        tell_batches(batches)
        if batches:
            print("後面三欄是表單的公式，程式不比：核對以後，看這幾列的公式有沒有顯示「派彩錯誤」；有的話自己核對數字，告訴測試人員")
    return finish({"batches": batches, "steps": found.steps, "to_read": to_read, "tab": about["tab"], "read_at": about["read_at"], "filled": found.filled,
                   "to_write": found.to_write, "conflicts": found.conflicts, "notes": found.notes})


# ---- 哪些填了 ----


def progress(session, built):
    """現在的表單跟這次的結果比：哪些填了、哪些還沒填與原因。只看，不寫；用最後讀的內容，不管是什麼時候讀的。

    built 是 status.build() 的內容。回傳 {"tabs", "records", "problems", "notes"}：不能比的寫在 problems，其他的照樣列出。報告（summary.py）也可以用。
    全檢表與 test case 是跟這次的結果比。投注紀錄的每一列是 AI 給的，程式沒有存，所以只看這一站寫過、核對過的列：
    records 是 {"tab", "read_at", "filled" 現在還是寫的內容的列數, "conflicts" 寫過以後被改掉的 [{"row" 那一列的 key, "why"}]}；還有幾列沒寫，這裡看不出來。
    """
    tabs, records, problems, notes = [], None, [], []
    try:
        form = laid_out(session)
    except Refused as e:
        return {"tabs": tabs, "records": records, "problems": list(e.args), "notes": notes}
    for provider in form.lists["providers"]:
        for each in tabs_to_fill(form, provider):
            try:
                found = each(form, provider, built["providers"][provider["name"]])
            except Refused as e:
                problems += e.args
            else:
                tabs.append(found.about())
                notes += found.grid.notes
    try:
        records = Records(form).about()
    except Refused as e:
        problems += e.args
    return {"tabs": tabs, "records": records, "problems": problems, "notes": notes}


def do_status(a):
    found = progress(a.session, status.build(a.session))
    for about in found["tabs"]:
        tell_tab(about)
    if found["records"]:
        about = found["records"]
        print(f"「{about['tab']}」（{about['read_at']} 讀的）：這一站寫過的列，{about['filled']} 列還是寫的內容；還有幾列沒寫，這裡看不出來")
        for each in about["conflicts"]:
            print(f"  寫過以後被改掉了，請測試人員看過：{each['row']}：{each['why']}")
    for problem in found["problems"]:
        print(f"還不能比：{problem}")
    tell_notes(found["notes"])
    return finish(found)


# ---- 命令列 ----


def finish(result):
    common.emit({"ok": True, **result})
    return common.EXIT_OK


def build_parser():
    ap = common.ArgParser(description=__doc__.split("\n")[0])
    actions = ap.add_subparsers(dest="action", required=True)

    def action(name, do, text):
        p = actions.add_parser(name, help=text)
        p.add_argument("--session", required=True, help="session_init.py 建立的資料夾")
        p.set_defaults(do=do, accept=False)
        return p

    for name, do, text in (("layout", do_layout, "表單還缺什麼分頁與欄位、要做哪些步驟"), ("layout-check", do_layout_check, "分頁與欄位都補好以後，整張核對")):
        p = action(name, do, text)
        p.add_argument("--accept", action="store_true", help="不同的地方，測試人員說明過了；原話由標準輸入送")
        if name == "layout":
            p.add_argument("--again", action="append", default=[], metavar="資料夾", help="重測：以前測這一站的資料夾，可重複；這次的結果填回那時候寫的那幾格")
    action("results", do_results, "已經確定的結果做成批次").add_argument("--provider", required=True, help="遊戲商")
    action("records", do_records, "AI 寫的投注紀錄做成批次").add_argument("--file", required=True, help='AI 寫的 JSON 檔：{"rows": [每一列]}，寫法見檔頭')
    p = action("supplements", do_supplements, "全檢表補測的項目：列出可以加進 test case 分頁的；給 --item 才做成批次")
    p.add_argument("--provider", required=True, help="遊戲商")
    p.add_argument("--item", action="append", default=[], metavar="識別碼", help="測試人員說要加的項目，可重複；不給就只列出，不寫")
    action("status", do_status, "哪些填了、哪些還沒填與原因")
    return ap


def only_looks(a):
    """這個動作只看、不寫：不用鎖，也不看計畫的確認紀錄。"""
    return a.action == "status" or (a.action == "supplements" and not a.item)


def main(argv=None):
    common.setup_io()
    a = build_parser().parse_args(argv)
    try:
        if only_looks(a):
            return a.do(a)
        a.quote = common.read_words() if a.accept else None  # 原話先讀完才開始鎖，等輸入時不擋著別的程式
        with common.locked(a.session):
            codes = plan_approve.approved(a.session)
            if a.action in ("layout", "layout-check"):  # 把分頁放進表單不等計畫：讀完清單就做
                codes = [code for code in codes if code != "not_approved"]
            if codes:
                return common.fail(codes, labels=plan_approve.LABELS)
            return a.do(a)
    except Refused as e:
        return common.fail(list(e.args))
    except (OSError, ValueError, KeyError, TypeError) as e:
        return common.fail([f"讀不到需要的檔案，或內容不對（{type(e).__name__}：{e}）"])


if __name__ == "__main__":
    sys.exit(main())
