#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""bugs.py — 把確定的 Bug 登記到表單的 Buglist 分頁，不確定的整理給測試人員決定；測試中看到、不屬於任何項目的問題也由它記下。

用法（每個都要 --session <測試階段資料夾>；--file 是 AI 寫的 JSON 檔；擷取檔是剛讀的 Buglist 分頁，在第一站的 lists/raw 裡，名稱不含 .json）：
  python3 scripts/checklist/bugs.py finding --session <資料夾> --file <檔案>                     記下不屬於任何項目的問題
  python3 scripts/checklist/bugs.py propose --session <資料夾> --provider <遊戲商>               列出看到的每一個問題與現在的狀態；不寫檔
  python3 scripts/checklist/bugs.py ask     --session <資料夾> --provider <遊戲商>               印出要請測試人員決定的，並存成 bugs-<遊戲商>.json
  python3 scripts/checklist/bugs.py decide  --session <資料夾> --key <key> --register yes|no [--place <地方>]… [--whole]
                                                                     測試人員的決定；原話由標準輸入送
  python3 scripts/checklist/bugs.py write   --session <資料夾> --before <擷取檔> --file <檔案>   寫一個問題的說明與截圖；再寫一次就換掉
  python3 scripts/checklist/bugs.py rows    --session <資料夾> --before <擷取檔>                 把寫好的做成一批，列出要上傳的截圖
  python3 scripts/checklist/bugs.py done    --session <資料夾> --batch <編號>                    那一批核對以後，列出登記了哪幾筆

順序：propose → write（to_write 的）、ask → decide → write（要登記的）→ rows → 照它印的步驟寫進表單、核對 → done。

一個問題是一間遊戲商的一項，好幾款遊戲、好幾站都有的合成一筆；key 是它的名稱，照抄 propose 印的。Bug 的紀錄都放在第一站的資料夾，
--session 給哪一站都一樣；finding 記在 --session 那一站。哪些算確定，見 bug_rules.py。

propose 的 state：
  to_write     確定的，還沒寫說明：用 write
  written      寫好了：用 rows 做成一批
  in_batch     已經做成一批，還沒核對完
  registered   已經登記；changed 列出登記以後變了的地方，請測試人員看
  add_site     已經登記，後來另一站也看到：用 write 給那一站的截圖（只寫 key 與 shots），再用 rows 加上站點
  to_do        還要再測一次，或還沒複查
  ask          不確定、不屬於任何項目，或決定過不登記以後又在別的遊戲看到、看到的不同：請測試人員決定
  declined     測試人員決定過不登記（這次或以前）；他說要登記時用 decide --register yes
  not_a_bug    寫過 not_a_bug，不登記
  same_as      跟表單上的一筆、或這次的另一筆相同，不另外登記

不用再複查（audit.py off）以後，確定的問題裡還有沒複查過的款或站時，propose 多列 undecided（哪裡）：state 不變、確定的部分照舊登記，
這幾個地方另外在 ask 的 to_decide 與 rows 的 notes 問測試人員。不登記的列在 refused。

decide 怎麼算：
  整個問題是 ask、declined、to_do（沒有確定的部分）：決定是對整個問題的，不寫 --place。
  有確定的部分：只記沒複查過的地方。--place 照 undecided 列的寫、可以寫好幾次，沒有寫就是 undecided 全部；答案不同的地方分開執行。
    已經回答過的地方用 --place 改答案；沒寫 --place 的 yes 不會把之前說不要的帶回來。
    沒有還要問的地方時，no 擋下、什麼都不記。整筆不登記（例如表單那一列被測試人員刪掉）要加 --whole。
說要登記而那一列（這次登記的，或 same_as 寫列號的）還沒寫到的遊戲、站，decide 與 rows 的 notes 會列出，由測試人員自己在表單補。

檔案的欄位（* 沒有用到就不寫；不認得的會擋下）：
  finding  provider, game 沒有就 null, place 在哪裡, seen 看到什麼（跟下注有關的，金額、帳號、注單號也寫在這裡）, shots 截圖
  write    key，加上下面其中一種：
           type 類型（下拉選單有的）, text 問題本身，一到兩句話, shots, different* 跟很像的那一筆不同在哪裡,
             device* 裝置（下拉選單有的：PC、MOBILE、PC/MB）；沒有寫照看到它的畫面（見 device_of()）：
             這次測的那一種，後台畫面的是 PC，電腦版那一次要用手機版看的項目（needs 有 mobile）是 MOBILE。兩種都看到同一個問題寫 PC/MB
             repeat* 測試站複現（下拉選單有的）；沒有寫就是可複現，再試一次沒有再看到的寫無法複現
             bill_nos* 注單號 ["N1", …], round_nos* 局號 ["R1", …], member* 下注帳號, bet_date* 日期，寫成 2026-12-29 或 2026/12/29
             後面這四個是跟下注有關的問題用的，AI 看畫面照抄；程式不查任何紀錄、不核對，只把它們排成說明後面的幾行。
             有注單號就寫注單的日期，沒有（例如後台沒有這張注單）就寫下注的日期。四個只要寫了一個，member 與 bet_date 就都要寫。
             遊戲商與遊戲的名稱由程式加在前面，遊戲很多時放在最後一行；名稱與下注的這幾行，text 都不要寫。
           same_as：表單的列號，或這次另一筆寫好的 key；shots* 是要一起放上去的截圖
             表單那一列的裝置只寫另一種的，rows 不改它，只在 notes 提醒測試人員自己改。device* 同上；併到這次另一筆的，裝置寫在那一筆
           not_a_bug：game_art_english 遊戲美術裡的英文、vague_message 中文但說得模糊的提示、not_provided 「遊戲商未提供」的欄位、
             reel_click_spins 點轉輪區會直接轉一局
  shots 是 ["evidence/<檔名>", …]（--session 那一站的），別站的寫完整路徑；至少一張。

會擋下的：不確定、也沒有測試人員同意的；測試人員決定過不登記的（以後的測試也算）；登記過的；跟表單上同一間遊戲商的 Bug、
  或這次寫好的另一筆很像，卻沒有寫 same_as 或 different 的；沒有截圖的；寫了注單號、局號、帳號或日期，卻沒有 member 與 bet_date 的；
  text 裡有 = & ; 的（瀏覽器工具會把這種內容遮住，讀回來核對不了）。
只提醒、不擋下的：計畫寫這一項要下注才測得到（needs 有 bet），說明卻沒有下注帳號與日期。提醒印在前面，也放在 write 輸出的 reminders。

最後一行輸出 {"ok": true, …}：
  finding {"key"}；write {"key", "state", "text", "reminders": [提醒，沒有是 []]}；decide {"key", "state", "text"}；ask {"to_decide": [key], "file"}；
  propose {"candidates": [{"key", "label", "state", "why", "games", "sites", "other_sites", "seen", "changed"，有的話再加 "undecided", "refused"}], "sites": 不能用的站與原因}；
  rows {"batch": 編號，沒有要寫的是 null, "bugs", "upload": {"folder", "files"},
        "image_cells": [{"cell", "add"}], "skipped": 這次沒有寫的與原因, "notes"}；
  done {"registered", "not_registered"}
退出碼：0 成功；2 輸入不對，或不能做（沒有寫紀錄，也沒有做成批次）。
"""
import datetime
import os
import re
import shutil
import sys

import bug_rules
import common
import config
import plan_approve
import runs
import sheet_batch
import sheet_capture
from bug_records import FINDINGS, NOT_A_BUG, REGISTERING, STATES, Run, finding_key, place_of, read_declined, said_before, save_declined
from bug_rules import COLUMNS, UNREVIEWED, Buglist, alike, bet_lines, full_text
from checks_append import is_image
from common import Refused, norm
from shapes import is_one_line, is_texts

IMAGES = "bug-images"  # 要上傳的截圖，已經改好檔名
PURPOSE, TAB = "登記 Bug", "Buglist"
BOTH, BACK_OFFICE = "PC/MB", "後台畫面"  # 裝置：兩種都有；類型：後台的問題
# Buglist 公版下拉選單的選項。測試站複現沒有寫時用第一個：確定的都看到過兩次。裝置沒有寫時見 device_of()
CHOICES = {"type": ("遊戲", "前台畫面", BACK_OFFICE, "投注相關", "入金出金", "其他"), "device": (*common.PLATFORMS, BOTH), "repeat": ("可複現", "無法複現")}
MOST_SENTENCES = 2
NOT_IN_TEXT = "=&;"
MAY_WRITE = ("to_write", "written", "add_site", "not_a_bug", "same_as")
# 說明裡下注的那幾行：欄位沒有寫齊的（擋下），與跟下注有關卻都沒有寫的（只提醒）
HALF_WRITTEN = "寫了 bill_nos、round_nos、member、bet_date 其中一個，就要有 member 與 bet_date：下注的帳號，以及注單的日期（沒有注單號就寫下注的日期）"
NOT_WRITTEN = ("計畫寫這一項要下注才測得到，說明裡卻沒有下注帳號與日期：畫面上看得到的話，在檔案加上 member、bet_date"
               "（有注單號、局號的再加 bill_nos、round_nos），重新執行 write；看不到就不用")


def is_name(value):
    return is_one_line(value) and common.is_said(value)


def problem_only(text, names):
    """這次寫的說明裡問題的那一段（bug_rules.problem_only），很長的數字先換成記號：表單讀回來的是記號，換過才比得出是不是同一個問題。"""
    return bug_rules.problem_only(common.mark_numbers(text), names)


def is_string(value):
    return isinstance(value, str)


def is_names(value):
    """注單號、局號的清單：每一個都是一行字。"""
    return isinstance(value, list) and all(map(is_name, value))


def date_of(value):
    """AI 寫的日期（2026-12-29 或 2026/12/29）排成說明裡的寫法 2026/12/29；不是文字、不是這種寫法、沒有這一天，是 None。"""
    found = re.fullmatch(r"(\d{4})([-/])(\d{1,2})\2(\d{1,2})", value) if isinstance(value, str) else None
    try:
        day = found and datetime.date(*map(int, found.group(1, 3, 4)))
    except ValueError:
        return None
    return day and f"{day.year:04d}/{day.month:02d}/{day.day:02d}"


FINDING = {"provider": is_name, "game": lambda value: value is None or is_name(value), "place": common.is_said, "seen": common.is_said, "shots": is_texts}
WRITE = {"key": is_name}
BET_FIELDS = {"bill_nos": is_names, "round_nos": is_names, "member": is_name, "bet_date": lambda value: date_of(value) is not None}  # 說明裡下注的那幾行，AI 看畫面抄的
WRITE_OPTIONAL = {"type": is_name, "device": is_name, "repeat": is_name, "text": is_string, "shots": is_texts, "different": is_string, **BET_FIELDS,
                  "same_as": lambda value: is_name(value) or type(value) is int, "not_a_bug": is_name}


def about(session, provider):
    """報告用：這間遊戲商看到的每一個問題，跟 propose 列的相同。"""
    run = Run(session)
    return [run.shown(one) for one in run.candidates(provider).values()]


def image_folder(session):
    """放 Bug 截圖的雲端資料夾 {"id"}；這次沒有要放是 None。"""
    return common.read_session(session, "config.json")["bug_image_folder"]


# ---- 讀 AI 寫的檔案 ----


def read_request(path, shape, optional=()):
    """AI 寫的 JSON；缺少、多出來、或值不對的欄位全部列出來。沒有寫的選填欄位是 None。"""
    found, allowed = common.read_json(path), {**shape, **dict(optional)}
    if not isinstance(found, dict):
        raise Refused(f"{path} 要是一個 JSON 物件")
    wrong = [key for key in (*shape, *found) if key not in allowed or key not in found or not allowed[key](found[key])]
    if wrong:
        raise Refused(f"缺少、不認得，或值不對的欄位：{'、'.join(dict.fromkeys(wrong))}（寫法見 bugs.py 的說明）")
    return {**dict.fromkeys(optional), **found}


def shots_of(sites, session, names):
    """（截圖的站點、路徑與雜湊, 哪裡不對）。要在這次其中一站的 evidence/ 裡，而且真的是圖片。"""
    found, wrong = [], [] if names else ["shots 要有至少一張截圖"]
    for name in names:
        path = os.path.join(session, name)
        label = next((site.label for site in sites if common.same_path(os.path.join(site.session, "evidence"), os.path.dirname(path))), None)
        if label is None:
            wrong.append(f"截圖要放在這次測試的 evidence/ 裡：{name}")
        elif not os.path.isfile(path):
            wrong.append(f"沒有這張截圖：{name}")
        elif not is_image(path):
            wrong.append(f"要是截圖（png、jpg、webp）：{name}")
        else:
            found.append({"site": label, "path": common.absolute(path), "sha256": common.sha256_file(path)})
    return found, wrong


# ---- 記下、列出、決定 ----


def do_finding(a):
    record = read_request(a.file, FINDING)
    providers = [provider["name"] for provider in common.read_session(a.session, "plan.json")["providers"]]
    if record["provider"] not in providers:
        raise Refused(f"計畫裡沒有遊戲商「{record['provider']}」，有的是：{'、'.join(providers)}")
    site = runs.site_of(a.session)
    shots, problems = shots_of([site], a.session, record["shots"])
    if problems:
        raise Refused(*problems)
    number = 1 + len(common.jsonl_lines(os.path.join(a.session, FINDINGS)))  # 讀不出來的行也佔一個編號
    record = {"id": f"F{number}", "ts": common.now_ts(), **record, "place": norm(record["place"]), "seen": norm(record["seen"]),
              "shots": [f"evidence/{os.path.basename(shot['path'])}" for shot in shots]}
    common.append_jsonl(os.path.join(a.session, FINDINGS), record)
    return {"key": finding_key(record, site.label)}


def do_propose(run, a):
    found = [run.shown(one) for one in run.candidates(a.provider).values()]
    return {"candidates": found, "sites": {site.label: site.problem for site in run.sites if site.problem}}


def do_ask(run, a):
    """要決定的、還沒測完的、沒有登記的、登記後有變化的，分開列給測試人員看。"""
    found = [run.shown(one) for one in run.candidates(a.provider).values()]
    parts = (("ask", "要請你決定要不要登記到 Buglist", [one for one in found if one["state"] == "ask" or one.get("undecided")]),
             ("to_do", "還沒測完，現在不用決定", [one for one in found if one["state"] == "to_do"]),
             ("left_out", "沒有登記，請看一下對不對", [one for one in found if one["state"] in ("not_a_bug", "same_as", "declined")]),
             ("changed", "已經登記，後來有變化", [one for one in found if one["changed"]]))
    for _, title, listed in parts:
        if listed:
            print(f"{a.provider}：{title}（{len(listed)} 個）")
            for number, one in enumerate(listed, 1):
                print("\n".join(lines_about(number, one)))
            print()
    path = os.path.join(run.session, f"bugs-{common.safe_name(a.provider)}.json")
    common.write_json_atomic(path, {"schema": 1, "provider": a.provider, "generated_at": common.now_ts(), **{name: listed for name, _, listed in parts}})
    return {"to_decide": [one["key"] for one in parts[0][2]], "file": common.absolute(path)}


def lines_about(number, one):
    """給測試人員看的一個問題。"""
    yield f"{number}. {one['label']}：{'；'.join(filter(None, (STATES[one['state']], one['why'], *one['changed'])))}"
    if one.get("undecided"):
        yield f"   {'、'.join(one['undecided'])} 沒有複查過，沒有登記；這幾個地方要不要一起登記（只管這幾個地方，其他的不受影響）"
    for entry in one["seen"]:
        yield f"   {place_of(entry)}　看到：{entry['text']}"
        for shot in entry["shots"]:
            yield f"     截圖 {shot}"


def do_decide(run, a):
    one, _ = run.find(a.key)
    written, register = run.log.written.get(a.key), a.register == "yes"
    # 以前整筆說過不要：紀錄有當時的地方。只有別次測試決定過的，認不出是哪幾款
    before = run.log.decided.get(a.key)
    before = before["covers"] if before and not before["register"] else None
    places = places_asked(one, register, a.place or [], a.whole, before, bool(run.declined_item(one)))
    if places:
        run.log.add("decided", key=a.key, register=register, quote=a.quote, covers=places, part=True)
        print(f"只記在沒有複查過的 {'、'.join(places)}：{'要登記' if register else '不登記'}；其他的部分不受影響")
        now, bug = run.find(a.key)[0], run.log.registered.get(a.key)
        dropped = dict.fromkeys(entry["game"] for entry in one["seen"] if not register and place_of(entry) in places)
        written_there = [game for game in dropped if bug and game in bug["games"] and game not in now["games"]]  # 別站還算數的不列
        if written_there:
            print(f"注意：{'、'.join(written_there)} 已經寫在第 {bug['no']} 號的說明裡；程式不改，要拿掉請測試人員自己改")
        for line in lacking(run, now):
            print(f"注意：{line}")
        return result_of(run, a.key)
    if a.whole:
        cancelled = dict.fromkeys([*(place_of(entry) for entry in one["counted"]), *one["undecided"]])
        print(f"整個問題不登記，一起取消：{'、'.join(cancelled) or one['label']}")
    texts = list(dict.fromkeys([*([written["text"]] if written and written["way"] == "text" else []), *(entry["text"] for entry in one["seen"])]))
    with common.locked_home():  # 先改共用的紀錄：寫不進去就什麼都不記，再執行一次就好
        run.declined = read_declined()
        if register:
            changed = [*run.declined_like(one["provider"], texts), *run.declined_item(one)]
            run.declined = [entry for entry in run.declined if entry not in changed]
        else:
            item_hash = next((entry["item_hash"] for entry in one["seen"]), None)
            run.declined.append({"provider": one["provider"], "item_hash": item_hash, "texts": texts or [one["label"]], "quote": a.quote, "at": common.now_ts()})
        save_declined(run.declined)
    run.log.add("decided", key=a.key, register=register, quote=a.quote, covers=[place_of(entry) for entry in one["seen"]])
    if register:  # 讓漏掉的「不要」看得出來
        print(f"算進來的：{'、'.join(dict.fromkeys(place_of(entry) for entry in run.find(a.key)[0]['counted'])) or '沒有'}")
    return result_of(run, a.key)


def places_asked(one, register, given, whole, refused_before, declined_earlier):
    """這次的決定只管哪幾個沒複查過的地方；空的是對整個問題。不能照給的做就丟 Refused，什麼都不記。

    有確定的部分（整個問題不是 ask、declined，也不是還沒測完）時，沒複查過的地方一個一個記，取消整筆要明確加 --whole。
    """
    if whole and (given or register):
        raise Refused("--whole 是整筆不登記：不能跟 --place 一起寫" if given else "--whole 只用在 --register no")
    answerable = list(dict.fromkeys(place_of(entry) for entry in one["seen"] if entry["why"] == UNREVIEWED))
    if whole or one["state"] in ("ask", "declined", "to_do"):
        if given:
            # 整個問題都沒複查的 ask，說要以後各個地方就能分開回答；其他的 ask 沒有「沒複查的地方」，這兩步行不通
            steps = one["state"] == "ask" and all(entry["why"] == UNREVIEWED for entry in one["seen"]) and answerable
            how = ("。各個地方答案不同時分兩步，順序不能反：先 decide --register yes（不寫 --place），再 decide --register no --place '<不要的地方>'"
                   f"（可以寫好幾個）；可以寫的：{'、'.join(answerable)}") if steps else ""
            if steps and refused_before is not None:  # 第一步的 yes 會把以前不要的也算回來
                listed = [place for place in answerable if place in refused_before]
                how += f"。以前說過不要的也要列在第二步：{'、'.join(listed)}" if listed else ""
            elif steps and declined_earlier:
                how += "。以前的測試決定過不登記這一項，紀錄沒有記是哪幾款；不要的也要列在第二步"
            raise Refused(f"{one['label']}：這個決定是對整個問題的，不要寫 --place{how}")
        return []
    can = f"可以寫的：{'、'.join(answerable)}" if answerable else "沒有可以寫的地方"
    wrong = [place for place in map(norm, given) if place not in answerable]
    if wrong:
        raise Refused(f"沒有「{'、'.join(wrong)}」這個可以回答的地方；{can}")
    places = list(dict.fromkeys(map(norm, given))) or one["undecided"]
    if places:
        return places
    if not register:
        raise Refused(f"{one['label']}：沒有還要問的地方，已經確定的部分不會因為這一次的 no 取消，什麼都沒有記。整筆不登記加 --whole；要改某個地方的答案加 --place（{can}）")
    if one["refused"]:
        raise Refused(f"{one['label']}：沒有還要問的地方；之前說不登記的要改成登記，加 --place（{can}）")
    return []


def mentions(text, name, names):
    """說明裡有沒有寫到這款遊戲：G1 不算寫在 G10 裡；names 是全部的名稱，包住它的較長名稱先拿掉（大轉盤不算寫到轉盤）。"""
    for longer in sorted((other for other in names if other != name and name in other), key=len, reverse=True):
        text = text.replace(longer, " ")
    return re.search(rf"(?<![A-Za-z0-9]){re.escape(name)}(?![A-Za-z0-9])", text) is not None


def same_row(run, sheet, provider, no, text, owner, sites):
    """原本說明是 text、編號是 no、遊戲商欄是 owner、站點是 sites 的那一列，補過字以後現在在第幾列；認不出來是 None。

    原本寫到的名稱與站點都還在、問題本身一樣才算：只比問題本身的話，同一個問題的另一款遊戲、另一站會認成它。
    """
    names = run.names(provider)
    original = [name for name in names if mentions(text, name, names)]
    rows = [sheet.row_of(no)] if no else sheet.bugs
    found = [row for row in rows if row and sheet.text(row, "provider") == owner
             and {norm(site) for site in sites if site} <= set(bug_rules.sites_in(sheet.text(row, "site"))) and all(mentions(sheet.text(row, "text"), name, names) for name in original)
             and problem_only(sheet.text(row, "text"), names) == problem_only(text, names)]
    return found[0] if len(found) == 1 else None


def lacking(run, one, sheet=None):
    """沒複查的部分說要登記，而表單上那一列（這次登記的，或 same_as 寫列號的既有列）還沒寫到的。程式不改寫好的列，要由測試人員補。

    sheet 是剛讀的 Buglist；沒有就照記下的說明。那一列現在已經有的不列。
    """
    key, written = one["key"], run.log.written.get(one["key"])
    said_yes = {place for record in run.log.parts.get(key, []) if record["register"] for place in record["covers"]}
    entries = [entry for entry in one["counted"] if place_of(entry) in said_yes]
    if not entries:
        return
    games = list(dict.fromkeys(entry["game"] for entry in entries if entry["game"]))
    names = run.names(one["provider"])
    unsure = lambda original, missing: f"找不到原本那一列（原本的說明：{original}），沒辦法確認有沒有寫到 {'、'.join(missing)}（測試人員說要登記），請測試人員自己看"
    bug = run.log.registered.get(key) or next((each for bugs in run.log.pending.values() for each in bugs if each["key"] == key), None)
    if bug:
        row = sheet and same_row(run, sheet, one["provider"], str(bug["no"]), " ".join(bug["text"].split("\n")), one["provider"], bug["sites"])
        text = sheet.text(row, "text") if row else bug["text"]
        missing = [game for game in games if game not in bug["games"] and not mentions(text, game, names)]
        if missing:
            yield unsure(" ".join(bug["text"].split("\n")), missing) if sheet and not row else \
                f"第 {bug['no']} 號的說明沒有寫到 {'、'.join(missing)}（測試人員說要登記）；程式不改已經寫好的說明，請測試人員自己在表單那一條補上"
    elif written and written["way"] == "same_as" and isinstance(written["same_as"], int):
        number, text, listed = written["same_as"], written["text"], written.get("listed")
        row = sheet and listed and same_row(run, sheet, one["provider"], listed["no"], text, listed["provider"], listed["site"])
        sites = listed and listed["site"]
        if row:
            number, text, sites = row, sheet.text(row, "text"), bug_rules.sites_in(sheet.text(row, "site"))
        missing = [game for game in games if not mentions(text, game, names)]
        if sites is not None:
            missing += list(dict.fromkeys(entry["site"] for entry in entries if norm(entry["site"]) not in sites))
        if missing:
            yield unsure(written["text"], missing) if sheet and not row else \
                f"表單第 {number} 列的說明沒有寫到 {'、'.join(missing)}，請測試人員自己補（測試人員說要登記；程式不改表單上已經有的那一列）"


def result_of(run, key):
    """寫入以後，這個問題現在的狀態；寫好的附上要寫進表單的說明。"""
    one, _ = run.find(key)
    written = run.log.written.get(key)
    return {"key": key, "state": one["state"], "text": composed(one, written) if one["state"] == "written" and written else None}


def composed(one, written):
    return full_text(one["provider"], one["games"], written["text"], written["lines"], one["every_game"])


# ---- 寫說明 ----


def read_buglist(session, name):
    """剛讀的 Buglist 分頁：(gid, 分頁名稱, Buglist)。開始測試以後才加的分頁，用擷取檔寫的 gid，由表頭確認。"""
    known = common.read_session(session, "lists", "tabs.json")["buglist"]["book"]
    capture, problems = sheet_capture.load_capture(os.path.join(session, "lists", "raw", name + ".json"))
    if problems:
        raise Refused(*problems)
    tab = known or {"name": TAB, "gid": capture.get("gid")}
    capture = sheet_batch.read_tab(session, tab["gid"], name)
    return tab["gid"], tab["name"], Buglist({**capture, "rows": sheet_capture.marked_rows(capture)})  # 更早存的擷取檔裡，很長的數字還不是記號


def text_problems(provider, text):
    """AI 寫的問題本身，哪裡不合規定。"""
    if not common.is_said(text):
        yield "text 要寫問題是什麼"
    if len([part for part in re.split(r"[。！？!?\n]", text) if norm(part)]) > MOST_SENTENCES:
        yield "text 只寫問題本身，一到兩句話，不寫過程"
    used = [char for char in NOT_IN_TEXT if char in text]
    if used:
        yield f"text 不能有 {' '.join(used)}：瀏覽器工具會把這種內容遮住，寫完核對不了；換個寫法，例如用全形的符號或用文字說明"
    if text.startswith(provider):
        yield f"text 不要用遊戲商開頭（{provider}）：遊戲商與遊戲的名稱，程式會加上"


def choices(sheet, name):
    """下拉選單的那一欄可以寫哪些：那一欄用過的；用過公版的選項，公版的其他選項也可以。整欄都是空白時沒有可以對照的，是空的（照寫）。"""
    used, known = sheet.values(name), CHOICES[name]
    return list(dict.fromkeys([*used, *known])) if set(used) & set(known) else used


def type_problems(sheet, value):
    allowed = choices(sheet, "type")
    if allowed and value not in allowed:
        yield f"類型只能是：{'、'.join(allowed)}"
    elif "type" in sheet.cols and value is None:
        yield "要寫 type，是 Buglist 的類型"


def choice_problems(sheet, name, value):
    """裝置、測試站複現：由 AI 選，不請測試人員選。value 是要寫進表單的字。"""
    allowed = choices(sheet, name)
    if allowed and value not in allowed:
        yield f"{COLUMNS[name]}只能是：{'、'.join(allowed)}；寫在 {name}"


def device_of(run, one, written, bug_type):
    """一個問題的裝置：AI 寫的 device；沒有寫（更早的紀錄也沒有）照看到它的畫面。

    後台只在電腦上看，手機版那一次看到的也是 PC。電腦版那一次，計畫寫要用手機版看的項目（needs 有 mobile）是 MOBILE；
    併在一起的項目有要用手機版看的、也有不用的，是 PC/MB。其他的是這次測的那一種。
    """
    if written.get("device"):
        return written["device"]
    if bug_type == BACK_OFFICE:
        return "PC"
    platform = common.platform_of(run.session)
    if platform == "PC" and True in one["on_phone"]:
        return BOTH if False in one["on_phone"] else "MOBILE"
    return platform


def similar_ones(run, sheet, one, found, text):
    """跟 text 很像的 Bug，表單上的與這次寫好的另一筆：[(給人看的說明, 比對用的文字)]。"""
    names = run.names(one["provider"])
    for row in sheet.similar(one["provider"], problem_only(text, names), names):
        yield f"第 {row} 列（{sheet.text(row, 'text')}）", sheet.problem(row, names)
    for key, other in found.items():
        written = run.log.written.get(key)
        if key != one["key"] and other["state"] == "written" and written and alike(problem_only(written["text"], names), problem_only(text, names)):
            yield f"這次寫好的 {key}（{written['text']}）", problem_only(written["text"], names)


def lines_for_bets(one, request):
    """（說明裡下注的那幾行, 哪裡不對, 提醒）。內容是 AI 看畫面抄在檔案裡的：這裡不查任何紀錄，也不看抄得對不對。

    四個欄位只要寫了一個，就要有帳號與日期。都沒有寫、計畫又寫這一項要下注才測得到的，只提醒：畫面上看不到注單時本來就寫不出來。
    """
    numbers, rounds, member, date = request["bill_nos"] or [], request["round_nos"] or [], request["member"], request["bet_date"]
    if not (numbers or rounds or member or date):
        return [], [], [NOT_WRITTEN] if any(entry["about_betting"] for entry in one["counted"]) else []
    if not (member and date):
        return [], [HALF_WRITTEN], []
    return bet_lines(numbers, rounds, member, date_of(date)), [], []


def written_as_text(run, sheet, one, found, request):
    """寫成一筆新的 Bug：（要記下來的內容, 哪裡不對, 提醒）。"""
    text = "\n".join(filter(None, map(norm, request["text"].split("\n"))))
    chosen = {"device": device_of(run, one, request, request["type"]), "repeat": request["repeat"] or CHOICES["repeat"][0]}
    similar = list(similar_ones(run, sheet, one, found, text))
    problems = [*text_problems(one["provider"], text), *type_problems(sheet, request["type"])]
    problems += [problem for name, value in chosen.items() for problem in choice_problems(sheet, name, value)]
    if not common.is_said(request["different"]):
        problems += [f"跟{where}很像：同一個問題就寫 same_as，不同的寫 different 說明不同在哪裡" for where, _ in similar]
    if one["key"] not in run.log.decided:
        problems += [f"很像的問題{said_before(entry)}；測試人員說要登記的話，先執行 decide" for entry in run.declined_like(one["provider"], [text])]
    lines, wrong, reminders = lines_for_bets(one, request)
    # 裝置只記 AI 寫的：預設值到做成一批時才算，之後併進來的項目可能讓它不同
    content = {"text": text, "bug_type": request["type"], **chosen, "device": request["device"], "lines": lines, "different": request["different"], "similar": [known for _, known in similar]}
    return content, problems + wrong, reminders


def written_as_same(run, sheet, one, found, request):
    """跟表單上的一列、或這次寫好的另一筆相同。"""
    same_as, device = request["same_as"], request["device"]
    if isinstance(same_as, int):
        if not (same_as in sheet.rows and sheet.is_about(same_as, one["provider"])):
            return {}, [f"表單第 {same_as} 列不是{one['provider']}的 Bug"]
        content = {"same_as": same_as, "text": sheet.text(same_as, "text"), "listed": sheet.listed(same_as), "device": device}
        return content, list(choice_problems(sheet, "device", device)) if device else []
    ready = same_as != one["key"] and same_as in found and found[same_as]["state"] in REGISTERING
    problems = [] if ready else [f"{same_as} 還沒寫好，不能併過去；先寫那一筆，再寫這一筆的 same_as"]
    return {"same_as": same_as}, problems + ([f"併到這次的另一筆，裝置寫在 {same_as} 那一筆；這裡不要寫 device"] if device else [])


def do_write(run, a):
    request = read_request(a.file, WRITE, WRITE_OPTIONAL)
    one, found = run.find(request["key"])
    if one["state"] not in MAY_WRITE:
        raise Refused(f"{one['label']}：{STATES[one['state']]}，現在不能寫（{one['why']}）")
    _, _, sheet = read_buglist(run.session, a.before)
    bug = run.log.registered.get(one["key"])
    ways = [way for way in ("text", "same_as", "not_a_bug") if request[way] is not None]
    if len(ways) != (0 if bug else 1):
        raise Refused("這一筆已經登記過，只要寫 shots：另一站的截圖" if bug else "text、same_as、not_a_bug 要寫一個，而且只能寫一個")
    way, content, problems, reminders = "shots" if bug else ways[0], {}, [], []
    if way == "text":
        content, problems, reminders = written_as_text(run, sheet, one, found, request)
    elif way == "same_as":
        content, problems = written_as_same(run, sheet, one, found, request)
    elif way == "not_a_bug":
        content = {"not_a_bug": request["not_a_bug"]}
        problems = [] if request["not_a_bug"] in NOT_A_BUG else [f"not_a_bug 只能是：{'、'.join(NOT_A_BUG)}"]
    shots, wrong = shots_of(run.sites, a.session, request["shots"] or []) if way in ("text", "shots") or request["shots"] else ([], [])
    if bug:
        lacking = [label for label in one["sites"] if label not in {*bug["sites"], *(shot["site"] for shot in shots)}]
        wrong += [f"要有{'、'.join(lacking)}的截圖（寫完整路徑）"] if lacking else []
    if problems or wrong:
        raise Refused(*problems, *wrong)
    run.log.add("written", key=one["key"], way=way, shots=shots, **content)
    for reminder in reminders:
        print(f"提醒：{reminder}")
    return {**result_of(run, one["key"]), "reminders": reminders}


# ---- 寫進表單 ----


class Batch:
    """要寫進 Buglist 的一批：新的 Bug 接在最後一筆後面；已經登記、另一站也看到的，只加站點與截圖。

    跟表單上的一列相同（寫列號，或併到這次已經登記的那一筆）、那一列只寫另一種裝置的，不改那一格（可能是別人登記的），只提醒。
    """

    def __init__(self, run, sheet, folder):
        self.run, self.sheet = run, sheet
        self.with_images = folder is not None and "images" in sheet.cols
        self.cells, self.recomputed, self.bugs, self.skipped, self.images = [], [], [], [], {}
        self.devices = {}  # {列: 裝置的提醒}：好幾個問題指到同一列，只提醒一次
        self.undecided = []  # 確定的問題裡沒複查過的地方：還沒問到決定的，與說要登記但說明裡還沒有的
        new = []
        for one in [one for provider in run.providers for one in run.candidates(provider).values()]:
            written = run.log.written.get(one["key"])
            self.undecided += lacking(run, one, sheet)
            if one["undecided"]:
                self.undecided.append(f"{one['label']}：{'、'.join(one['undecided'])} 沒有複查過，沒有登記；要不要一起登記，請測試人員決定（ask、decide）")
            if one["state"] == "written" and one["key"] in run.log.registered:
                self.add_site(one)
            elif one["state"] == "written" and not self.appeared(one, written):
                new.append((one, written))
            elif one["state"] == "same_as" and isinstance(written["same_as"], int) and "device" in sheet.cols:
                self.check_device(one, written, self.row_on_the_sheet(one, written))
            elif one["state"] == "same_as" and written["same_as"] in run.log.registered and "device" in sheet.cols:
                self.check_device(one, written, self.row_of_registered(one, run.log.registered[written["same_as"]]))
            elif one["state"] == "add_site" or (written and written["way"] == "text" and one["state"] in ("to_do", "ask")):
                self.skip(one, f"{STATES[one['state']]}（{one['why']}）")
        number = sheet.next_number([bug["no"] for bug in run.log.registered.values()]) if new else None
        for offset, row in enumerate(sheet.blank_rows(len(new))):
            self.add_new(*new[offset], number + offset, row)

    def skip(self, one, why):
        self.skipped.append({"key": one["key"], "label": one["label"], "why": why})

    def appeared(self, one, written):
        """寫說明以後，表單上多了很像的一筆：不能就這樣登記。"""
        names = self.run.names(one["provider"])
        rows = [row for row in self.sheet.similar(one["provider"], problem_only(written["text"], names), names) if self.sheet.problem(row, names) not in written["similar"]]
        if rows:
            self.skip(one, f"表單第 {'、'.join(map(str, rows))} 列跟它很像，重新執行 write，寫 same_as 或 different")
        return bool(rows)

    def cell(self, row, name, value, number, **more):
        if name in self.sheet.cols and value:
            self.cells.append({"row": row, "col": self.sheet.cols[name], "value": value, "about": f"第 {number} 號的{COLUMNS[name]}", **more})

    def add_new(self, one, written, number, row):
        text = composed(one, written)
        for name, value in (("no", str(number)), ("date", self.sheet.date_text(common.now_ts()[:10])), ("site", self.sheet.site_text(one["sites"])),
                            ("device", device_of(self.run, one, written, written["bug_type"])), ("type", written["bug_type"]), ("provider", one["provider"]), ("text", text),
                            ("repeat", written.get("repeat") or CHOICES["repeat"][0])):
            self.cell(row, name, value, number)
        self.add_images(one, number, row, [], 0)
        self.bugs.append({"key": one["key"], "no": number, "provider": one["provider"], "label": one["label"], "sites": one["sites"], "games": one["games"], "text": text,
                          "shots": one["shots"], "cells": [common.a1(row, self.sheet.cols[name]) for name in bug_rules.REQUIRED]})

    def add_site(self, one):
        bug, names = self.run.log.registered[one["key"]], self.run.names(one["provider"])
        row = self.sheet.row_of(bug["no"])
        if row is None or not alike(self.sheet.problem(row, names), problem_only(bug["text"], names)):
            return self.skip(one, f"表單上找不到第 {bug['no']} 號，或它的說明已經是別的問題；請測試人員看過，自己加上站點")
        now = self.sheet.text(row, "site")
        if sorted(bug_rules.sites_in(now)) != sorted(bug["sites"]):
            return self.skip(one, f"第 {bug['no']} 號的站點現在是「{now}」，不是登記時的「{'/'.join(bug['sites'])}」；請測試人員看過，自己加上站點")
        self.cell(row, "site", self.sheet.site_text(one["sites"]), bug["no"], was=now)
        self.add_images(one, bug["no"], row, self.sheet.lines(row, "images"), len(bug["shots"]))
        self.bugs.append({**bug, "sites": one["sites"], "shots": one["shots"], "cells": [common.a1(row, self.sheet.cols["site"])]})

    def row_on_the_sheet(self, one, written):
        """same_as 寫列號的：那個問題現在在第幾列；認不出來是 None，記在 skipped。"""
        again = "重新執行 write，same_as 寫現在的列號"
        if "listed" not in written:
            return self.skip(one, f"舊的紀錄沒有記下原本第 {written['same_as']} 列（{written['text']}）的編號、站點、遊戲商，認不出是哪一列，沒有看它的裝置；{again}")
        row = self.sheet.row_about(written["same_as"], written["text"], written["listed"])
        if row is None:
            self.skip(one, f"表單上找不到原本第 {written['same_as']} 列的那個問題（{written['text']}）：說明改過，或已經是別的問題，沒有看它的裝置；{again}")
        return row

    def row_of_registered(self, one, bug):
        """併到已經登記的那一筆：它在第幾列。編號找不到、或那一列的說明不是登記時寫的，是 None，記在 skipped。"""
        row = self.sheet.row_of(bug["no"])
        if row is None or sheet_batch.as_shown(self.sheet.text(row, "text")) != sheet_batch.as_shown(bug["text"]):
            return self.skip(one, f"表單上找不到第 {bug['no']} 號，或它的說明改過，或已經是別的問題，沒有看它的裝置；請測試人員看過裝置那一格")
        return row

    def check_device(self, one, written, row):
        """跟表單上的一列是同一個問題：那一列的裝置沒有包括這次看到的，只提醒，不改。"""
        if row is None:
            return
        kind, now, number = self.sheet.text(row, "type"), self.sheet.text(row, "device"), self.sheet.text(row, "no")
        mine = device_of(self.run, one, written, kind)
        about = f"{f'第 {number} 號' if number else f'第 {row} 列'}的{COLUMNS['device']}"
        also = []  # 後台那一列還可以寫哪些：手機版那一次看到的、要用手機版看的項目，寫 MOBILE 也對
        if kind == BACK_OFFICE:
            also = [written.get("device") or common.platform_of(self.run.session), *(["MOBILE"] if one["on_phone"] == {True} and not written.get("device") else [])]
        if now in (mine, BOTH, *also) or row in self.devices:
            return
        if {now, mine} <= set(CHOICES["device"]):
            seen = " 與 ".join(common.PLATFORMS) if mine == BOTH else mine
            self.devices[row] = f"{about}寫「{now}」，同一個問題這次在 {seen} 也看到；程式不改表單上已經有的裝置，請測試人員自己改成 {BOTH}"
        else:
            self.devices[row] = f"{about}{f'寫「{now}」' if now else '是空白的'}，沒有改；同一個問題這次在 {mine} 也看到，請告訴測試人員"

    def add_images(self, one, number, row, already, count):
        """圖片格寫完以後應該顯示的檔名：遊戲商名稱（不帶類型）_編號，同一筆的第二張起加 _2、_3，例如 甲_01、甲_01_2。貼上的檔名不會變成連結，所以由 AI 在那一格用 @ 插入，這裡只供核對。"""
        if not self.with_images:
            return
        shots, start = [shot["path"] for shot in self.run.new_shots(one)], f"{common.safe_name(bug_rules.short_name(one['provider']))}_{number:02d}"
        names = [f"{start}{f'_{n}' if n > 1 else ''}{os.path.splitext(path)[1].lower()}" for n, path in enumerate(shots, count + 1)]
        self.images.update(zip(names, shots))
        self.recomputed.append({"row": row, "col": self.sheet.cols["images"], "value": "\n".join([*already, *names]), "about": f"第 {number} 號的圖片", "add": names})

    def notes(self):
        """寫入以前要讓人知道的事。"""
        cols, registered = self.sheet.cols, self.run.log.registered.values()
        if self.sheet.hidden:
            yield f"{self.sheet.hidden_text()}，沒有比對內容是否重複"
        else:
            yield from (f"之前登記的第 {bug['no']} 號不在表單上了；是測試人員刪掉的話，問他原因，執行 decide --register no --whole，以後才不會再登記"
                        for bug in registered if not self.sheet.row_of(bug["no"]))
        yield from self.devices.values()
        yield from self.undecided
        lacking = [title for name, title in COLUMNS.items() if name not in cols]
        if lacking:
            yield f"表單沒有這幾欄，沒有寫：{'、'.join(lacking)}"


STEPS = """\
接下來：
  1. {upload}
  2. 執行 sheet_batch.py show --session '{session}' --batch {n}，照它印的貼上
  3. {images}
  4. 重新讀取 Buglist 分頁，執行 sheet_batch.py check --session '{session}' --batch {n} --after <擷取檔>
  5. 執行 bugs.py done --session '{session}' --batch {n}"""


def do_rows(run, a):
    gid, tab, sheet = read_buglist(run.session, a.before)
    folder = image_folder(run.session)
    batch = Batch(run, sheet, folder)
    result = {"batch": None, "bugs": [], "upload": None, "image_cells": [], "skipped": batch.skipped, "notes": list(batch.notes())}
    for line in (*result["notes"], *(f"這次沒有寫 {each['label']}：{each['why']}" for each in batch.skipped)):
        print(f"注意：{line}")
    if not batch.bugs:
        print("沒有要登記的")
        return result
    images = common.absolute(os.path.join(run.session, IMAGES))
    if batch.images:
        os.makedirs(images, exist_ok=True)
    for name, path in batch.images.items():
        shutil.copyfile(path, os.path.join(images, name))
    n = sheet_batch.new(run.session, PURPOSE, gid, tab, a.before, batch.cells, [{key: cell[key] for key in ("row", "col", "value", "about")} for cell in batch.recomputed])["n"]
    run.log.add("batch", batch=n, bugs=batch.bugs)
    cells = [{"cell": common.a1(cell["row"], cell["col"]), "add": cell["add"]} for cell in batch.recomputed]
    upload = {"folder": images, "files": list(batch.images)} if batch.images else None
    print(f"第 {n} 批：" + "、".join(f"第 {bug['no']} 號（{bug['label']}）" for bug in batch.bugs))
    print(STEPS.format(
        n=n, session=run.session,
        upload=f"用 drive_upload.js 把 {images} 裡的 {'、'.join(batch.images)} 上傳到 {config.DRIVE}folders/{folder['id']}" if upload else "沒有要上傳的截圖",
        images="；".join(f"在 {cell['cell']} 輸入 @ 與檔名，選那個檔案，一行一個：{'、'.join(cell['add'])}" for cell in cells) or "沒有要放的圖片"))
    return {**result, "batch": n, "bugs": [{"no": bug["no"], "key": bug["key"]} for bug in batch.bugs], "upload": upload, "image_cells": cells}


def do_done(run, a):
    if a.batch not in run.log.batches:
        raise Refused(f"第 {a.batch} 批不是登記 Bug 的")
    if a.batch not in run.log.checked:
        raise Refused(f"第 {a.batch} 批還沒有核對：寫完以後重新讀取 Buglist 分頁，執行 sheet_batch.py check --batch {a.batch}")
    registered = run.log.registered_in(a.batch)
    left = [bug for bug in run.log.batches[a.batch] if bug not in registered]
    for bug in left:
        print(f"第 {bug['no']} 號（{bug['label']}）沒有登記：表單上沒有寫成，或寫了以後被改過；還要登記的話，重新執行 rows")
    return {"registered": [{"no": bug["no"], "key": bug["key"]} for bug in registered], "not_registered": [{"no": bug["no"], "key": bug["key"]} for bug in left]}


# ---- 命令列 ----


def build_parser():
    ap = common.ArgParser(description=__doc__.split("\n")[0])
    actions = ap.add_subparsers(dest="action", required=True)

    def action(name, do, text, writes=True, **arguments):
        """writes：會寫進紀錄或表單，要先核對計畫的確認紀錄。"""
        p = actions.add_parser(name, help=text)
        p.add_argument("--session", required=True, help="session_init.py 建立的資料夾")
        for argument, options in arguments.items():
            p.add_argument("--" + argument, required=True, **options)
        p.set_defaults(do=do, writes=writes)

    file, provider = {"help": "AI 寫的 JSON 檔"}, {"help": "遊戲商"}
    before = {"type": sheet_capture.capture_name, "help": "剛讀的 Buglist 擷取檔名稱（在第一站的 lists/raw 裡，不含 .json）"}
    action("finding", do_finding, "記下不屬於任何項目的問題", file=file)
    action("propose", do_propose, "列出看到的每一個問題與狀態", writes=False, provider=provider)
    action("ask", do_ask, "整理給測試人員決定的", writes=False, provider=provider)
    action("decide", do_decide, "測試人員的決定；原話由標準輸入送", key={"help": "哪一個問題"}, register={"choices": ("yes", "no"), "help": "要不要登記"})
    decide = actions.choices["decide"]
    decide.add_argument("--place", action="append", help="只管哪一個沒複查過的地方（照 undecided 列的）；可以寫好幾次")
    decide.add_argument("--whole", action="store_true", help="有確定部分的問題整筆不登記")
    action("write", do_write, "寫一個問題的說明與截圖", before=before, file=file)
    action("rows", do_rows, "把寫好的做成一批", before=before)
    action("done", do_done, "列出那一批登記了哪幾筆", writes=False, batch={"type": int, "help": "批次的編號"})
    return ap


def perform(a):
    """執行一個動作，回傳最後一行的內容；計畫的確認紀錄不符時是退出碼。"""
    session = a.session if a.do is do_finding else runs.sites_of(a.session)[0].session
    with common.locked(session):
        codes = plan_approve.approved(session) if a.writes else []
        if codes:
            return common.fail(codes, labels=plan_approve.LABELS)
        return do_finding(a) if a.do is do_finding else a.do(Run(session), a)


def main(argv=None):
    common.setup_io()
    a = build_parser().parse_args(argv)
    try:
        a.quote = common.read_words() if a.do is do_decide else None  # 原話先讀完才開始鎖，等輸入時不擋著別的程式
        result = perform(a)
    except Refused as e:
        return common.fail(list(e.args))
    except (OSError, ValueError, KeyError, TypeError) as e:
        return common.fail([f"讀不到需要的檔案，或內容不對（{type(e).__name__}：{e}）"])
    if isinstance(result, int):
        return result
    common.emit({"ok": True, **result})
    return common.EXIT_OK


if __name__ == "__main__":
    sys.exit(main())
