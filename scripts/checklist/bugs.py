#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""bugs.py — 把確定的 Bug 登記到表單的 Buglist 分頁，不確定的整理給測試人員決定；測試中看到、不屬於任何項目的問題也由它記下。

用法（每個都要 --session <測試階段資料夾>；--file 是 AI 寫的 JSON 檔；擷取檔是剛讀的 Buglist 分頁，在第一站的 lists/raw 裡，名稱不含 .json）：
  python3 scripts/checklist/bugs.py finding --session <資料夾> --file <檔案>                     記下不屬於任何項目的問題
  python3 scripts/checklist/bugs.py propose --session <資料夾> --provider <遊戲商>               列出看到的每一個問題與現在的狀態；不寫檔
  python3 scripts/checklist/bugs.py ask     --session <資料夾> --provider <遊戲商>               印出要請測試人員決定的，並存成 bugs-<遊戲商>.json
  python3 scripts/checklist/bugs.py decide  --session <資料夾> --key <key> --register yes|no     測試人員的決定；原話由標準輸入送
  python3 scripts/checklist/bugs.py write   --session <資料夾> --before <擷取檔> --file <檔案>   寫一個問題的說明與截圖；再寫一次就換掉
  python3 scripts/checklist/bugs.py rows    --session <資料夾> --before <擷取檔>                 看登記過的還在不在表單上；把寫好的做成一批，列出要上傳的截圖
  python3 scripts/checklist/bugs.py done    --session <資料夾> --batch <編號>                    那一批核對以後，列出登記了哪幾筆

順序：propose → write（to_write 的）、ask → decide → write（要登記的）→ rows → 照它印的步驟寫進表單、核對 → done。

一個問題是一間遊戲商的一項，好幾款遊戲、好幾站都有的合成一筆；key 是它的名稱，照抄 propose 印的。Bug 的紀錄都放在第一站的資料夾，
--session 給哪一站都一樣；finding 記在 --session 那一站。哪些算確定，見 bug_rules.py。

propose 的 state：
  to_write     確定的，還沒寫說明：用 write
  written      寫好了：用 rows 做成一批
  in_batch     已經做成一批，還沒核對完
  registered   已經登記；changed 列出登記以後變了的地方，請測試人員看。另一種裝置也看到的，用 write 補那一次測試的截圖（寫 key 與 shots），再用 rows
  add_site     已經登記，後來另一站也看到：用 write 給那一站的截圖（寫 key 與 shots），再用 rows 加上站點
  removed      登記過，後來表單上沒有那一列了：測試人員刪掉的，不再登記，也不用問他原因。他說還是要登記時用 decide --register yes，再從 write 開始，用新的編號
  to_do        還要再測一次，或還沒複查
  ask          不確定、不屬於任何項目，或決定過不登記以後又在別的遊戲看到、看到的不同：請測試人員決定
  declined     測試人員決定過不登記（這次或以前），或以前的測試登記過、被他從表單刪掉；併到刪掉的那一筆的也是。他說要登記時用 decide --register yes
  not_a_bug    寫過 not_a_bug，不登記
  same_as      跟表單上的一筆、或這次的另一筆相同，不另外登記

檔案的欄位（* 沒有用到就不寫；不認得的會擋下）：
  finding  provider, game 沒有就 null, place 在哪裡, seen 看到什麼（跟下注有關的，金額、帳號、注單號也寫在這裡）, shots 截圖
  write    key，加上下面其中一種：
           type 類型（下拉選單有的）, text 問題本身，一到兩句話, shots, different* 跟很像的那一筆不同在哪裡,
             device* 裝置（下拉選單有的：PC、MOBILE、PC/MB）；沒有寫就是這次測的那一種，後台畫面的是 PC。兩種都看到同一個問題寫 PC/MB
             repeat* 測試站複現（下拉選單有的）；沒有寫就是可複現，再試一次沒有再看到的寫無法複現
             bill_nos* 注單號 ["N1", …], round_nos* 局號 ["R1", …], member* 下注帳號, bet_date* 日期，寫成 2026-12-29 或 2026/12/29
             後面這四個是跟下注有關的問題用的，AI 看畫面照抄；程式不查任何紀錄、不核對，只把它們排成說明後面的幾行。
             有注單號就寫注單的日期，沒有（例如後台沒有這張注單）就寫下注的日期。四個只要寫了一個，member 與 bet_date 就都要寫。
             遊戲商與遊戲的名稱由程式加在前面，遊戲很多時放在最後一行；名稱與下注的這幾行，text 都不要寫。
           same_as：表單的列號，或這次另一筆寫好的 key；併到這次另一筆的，shots* 是要一起放上去的截圖，裝置寫在那一筆。那一筆被測試人員刪掉了，這一筆就跟著不登記
             表單那一列的裝置只寫另一種的，rows 會把它改成 PC/MB，device* 同上；截圖不會放進表單，要補在那一列就對登記它的那一次測試執行 write
           not_a_bug：game_art_english 遊戲美術裡的英文、vague_message 中文但說得模糊的提示、not_provided 「遊戲商未提供」的欄位、
             reel_click_spins 點轉輪區會直接轉一局
  shots 是 ["evidence/<檔名>", …]（--session 那一站的），別站的寫完整路徑；至少一張。
    替登記過的補截圖時，也收另一次測試的（電腦版與手機版是兩次測試）：同一本表單、同一間遊戲商、另一種裝置，放在那一次的 evidence/ 裡，寫完整路徑。
    rows 會把裝置改成 PC/MB。補錯了、不用補了：還沒執行 rows 以前，寫 [] 再執行一次
    原本的說明不夠完整，加寫新的 text，rows 會換掉原本的；different 與下注的四個欄位可以跟著寫，下注的沒有寫就留著原本的那幾行。別的欄位不能寫

會擋下的：不確定、也沒有測試人員同意的；測試人員決定過不登記的、從表單刪掉的（以後的測試也算）；登記過、又沒有要補的；跟表單上同一間遊戲商的 Bug、
  或這次寫好的另一筆很像，卻沒有寫 same_as 或 different 的；沒有截圖的，截圖不是這次測試的（上面說的另一次測試除外）；登記以後有人改過說明，卻寫了新的 text 的；寫了注單號、局號、帳號或日期，卻沒有 member 與 bet_date 的；
  text 裡有 = & ; 的（瀏覽器工具會把這種內容遮住，讀回來核對不了）。
只提醒、不擋下的：計畫寫這一項要下注才測得到（needs 有 bet），說明卻沒有下注帳號與日期。提醒印在前面，也放在 write 輸出的 reminders。

最後一行輸出 {"ok": true, …}：
  finding {"key"}；write {"key", "state", "text", "reminders": [提醒，沒有是 []]}；decide {"key", "state", "text"}；ask {"to_decide": [key], "file"}；
  propose {"candidates": [{"key", "label", "state", "why", "games", "sites", "other_sites", "seen", "changed"}], "sites": 不能用的站與原因}；
  rows {"batch": 編號，沒有要寫的是 null, "bugs", "devices": 表單上改了裝置的 [{"no", "cell", "was", "value"}], "upload": {"folder", "files"},
        "image_cells": [{"cell", "add"}], "removed": 這次才發現被測試人員刪掉的 [{"no", "key"}], "skipped": 這次沒有寫的與原因, "notes"}；
  done {"registered", "not_registered"}
退出碼：0 成功；2 輸入不對，或不能做（沒有寫紀錄，也沒有做成批次）。
"""
import contextlib
import datetime
import itertools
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
from bug_records import FINDINGS, NOT_A_BUG, REGISTERING, STATES, Run, finding_key, place_of, said_before, save_declined
from bug_rules import COLUMNS, Buglist, alike, bet_lines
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
MAY_WRITE = ("to_write", "written", "registered", "add_site", "not_a_bug", "same_as")
# 說明裡下注的那幾行：欄位沒有寫齊的（擋下），與跟下注有關卻都沒有寫的（只提醒）
HALF_WRITTEN = "寫了 bill_nos、round_nos、member、bet_date 其中一個，就要有 member 與 bet_date：下注的帳號，以及注單的日期（沒有注單號就寫下注的日期）"
NOT_WRITTEN = ("計畫寫這一項要下注才測得到，說明裡卻沒有下注帳號與日期：畫面上看得到的話，在檔案加上 member、bet_date"
               "（有注單號、局號的再加 bill_nos、round_nos），重新執行 write；看不到就不用")
NOT_ON_THE_ROW = ("跟表單第 {} 列相同的，截圖不會放進表單。要補在那一列的話，對登記它的那一次測試執行 write：--session 給那一次的資料夾，"
                  "key 照那一次 propose 印的，shots 寫這幾張的完整路徑")
TAKE_BACK = "不用補了的話，重新執行 write，shots 寫 []"
WITH_TEXT = ("different", "bill_nos", "round_nos", "member", "bet_date")  # 替登記過的換掉說明（text）時，可以一起寫的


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


def shots_of(sites, session, names, elsewhere=None):
    """（截圖的站點、路徑與雜湊, 哪裡不對）。要在這次其中一站的 evidence/ 裡，而且真的是圖片。

    elsewhere(資料夾) 看的是別的資料夾的 evidence/ 裡的截圖，回傳（{"site", "device"}, None）或（None, 為什麼不收）；沒有給就都不收。
    """
    found, wrong = [], [] if names else ["shots 要有至少一張截圖"]
    for name in names:
        path = os.path.join(session, name)
        folder, inside = os.path.split(os.path.realpath(os.path.dirname(path)))
        label = next((site.label for site in sites if common.same_path(os.path.join(site.session, "evidence"), os.path.dirname(path))), None)
        about, why = ({"site": label}, None) if label else elsewhere(folder) if elsewhere and inside == "evidence" else (None, None)
        if about is None:
            wrong.append(f"截圖要放在這次測試的 evidence/ 裡：{name}" + (f"（{why}）" if why else ""))
        elif not os.path.isfile(path):
            wrong.append(f"沒有這張截圖：{name}")
        elif not is_image(path):
            wrong.append(f"要是截圖（png、jpg、webp）：{name}")
        else:
            found.append({**about, "path": common.absolute(path), "sha256": common.sha256_file(path)})
    return found, wrong


def other_test(run, provider, folder):
    """放在另一次測試的截圖：（{"site": 哪一站, "device": 哪一種裝置}, None）或（None, 為什麼不收）；不是測試階段資料夾的，兩個都是 None。

    電腦版與手機版是兩次測試，登記在同一本表單的同一列。只收同一本表單、同一間遊戲商、另一種裝置的那一次。
    """
    if not os.path.isfile(os.path.join(folder, "session.json")):
        return None, None
    try:
        site, device, mine = runs.site_of(folder), common.platform_of(folder), common.platform_of(run.session)
        books = [common.read_session(session, "session.json")["book"]["id"] for session in (run.session, folder)]
        if books[0] != books[1]:
            return None, "那一次測試用的不是同一本表單"
        if {device, mine} != set(common.PLATFORMS):
            return None, f"那一次測試也是{common.PLATFORMS[mine]}，不是另一種裝置"
        if not os.path.isfile(os.path.join(folder, "plan.json")):
            return None, f"那一次測試還沒有計畫，看不出有沒有測{provider}"
        if provider not in [each["name"] for each in common.read_session(folder, "plan.json")["providers"]]:
            return None, f"那一次測試沒有測{provider}"
    except Refused as e:
        return None, "；".join(e.args)
    except (OSError, ValueError, LookupError, TypeError) as e:
        return None, f"那一次測試的紀錄讀不出來（{type(e).__name__}）"
    return {"site": site.label, "device": device}, None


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
    parts = (("ask", "要請你決定要不要登記到 Buglist", [one for one in found if one["state"] == "ask"]),
             ("to_do", "還沒測完，現在不用決定", [one for one in found if one["state"] == "to_do"]),
             ("left_out", "沒有登記，請看一下對不對", [one for one in found if one["state"] in ("not_a_bug", "same_as", "declined", "removed")]),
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
    for entry in one["seen"]:
        yield f"   {place_of(entry)}　看到：{entry['text']}"
        for shot in entry["shots"]:
            yield f"     截圖 {shot}"


def do_decide(run, a):
    one, found = run.find(a.key)
    register = a.register == "yes"
    if register and run.log.is_removed(a.key) and not one["seen"]:
        raise Refused(f"{one['label']}：{one['why']}，而且現在不算未通過，沒有要登記的；結果不對的話，先更正結果")
    if register:
        if run.log.is_removed(a.key):
            forget_removed(run, one, found)
        changed = [*run.declined_like(one["provider"], run.texts_of(one)), *run.declined_item(one)]
        run.declined = [entry for entry in run.declined if entry not in changed]
    else:
        run.declined.append(run.declined_entry(one, a.quote, common.now_ts()))
    save_declined(run.declined)  # 先改共用的紀錄：寫不進去就什麼都不記，再執行一次就好
    run.log.add("decided", key=a.key, register=register, quote=a.quote, covers=[place_of(entry) for entry in one["seen"]])
    return result_of(run, a.key)


def result_of(run, key):
    """寫入以後，這個問題現在的狀態；寫好的附上要寫進表單的說明，不換說明的是 None。"""
    one, _ = run.find(key)
    return {"key": key, "state": one["state"], "text": run.new_text(one) if one["state"] == "written" else None}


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


def tidy(text):
    """去掉多餘的空白與空白的行。"""
    return "\n".join(filter(None, map(norm, text.split("\n"))))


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


def device_of(run, written, bug_type):
    """一個問題的裝置：AI 寫的 device；沒有寫（更早的紀錄也沒有）是這次測的那一種。後台只在電腦上看，手機版那一次看到的也是 PC。"""
    return written.get("device") or ("PC" if bug_type == BACK_OFFICE else common.platform_of(run.session))


def similar_ones(run, sheet, one, found, text):
    """跟 text 很像的 Bug，表單上的與這次寫好的另一筆：[(給人看的說明, 比對用的文字)]。登記過的，不算它自己那一列。"""
    names, bug = run.names(one["provider"]), run.log.registered.get(one["key"])
    mine = sheet.row_of(bug["no"]) if bug else None
    for row in sheet.similar(one["provider"], problem_only(text, names), names):
        if row != mine:
            yield f"第 {row} 列（{sheet.text(row, 'text')}）", sheet.problem(row, names)
    for key, other in found.items():
        waiting = run.waiting(key)
        if key != one["key"] and other["state"] == "written" and waiting and "text" in waiting and alike(problem_only(waiting["text"], names), problem_only(text, names)):
            yield f"這次寫好的 {key}（{waiting['text']}）", problem_only(waiting["text"], names)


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
    text = tidy(request["text"])
    chosen = {"device": device_of(run, request, request["type"]), "repeat": request["repeat"] or CHOICES["repeat"][0]}
    similar = list(similar_ones(run, sheet, one, found, text))
    problems = [*text_problems(one["provider"], text), *type_problems(sheet, request["type"])]
    problems += [problem for name, value in chosen.items() for problem in choice_problems(sheet, name, value)]
    if not common.is_said(request["different"]):
        problems += [f"跟{where}很像：同一個問題就寫 same_as，不同的寫 different 說明不同在哪裡" for where, _ in similar]
    if one["key"] not in run.log.decided:
        merge = "；那一筆是這次測試登記的，就改寫 same_as（它的 key），這一筆跟著不登記"
        problems += [f"很像的問題{said_before(entry)}{merge if entry['quote'] is None else ''}；測試人員說要登記的話，先執行 decide"
                     for entry in run.declined_like(one["provider"], [text])]
    lines, wrong, reminders = lines_for_bets(one, request)
    content = {"text": text, "bug_type": request["type"], **chosen, "lines": lines, "different": request["different"], "similar": [known for _, known in similar]}
    return content, problems + wrong, reminders


def written_as_same(run, sheet, one, found, request):
    """跟表單上的一列、或這次寫好的另一筆相同：（要記下來的內容, 哪裡不對, 提醒）。"""
    same_as, device = request["same_as"], request["device"]
    if isinstance(same_as, int):
        if not (same_as in sheet.rows and sheet.is_about(same_as, one["provider"])):
            return {}, [f"表單第 {same_as} 列不是{one['provider']}的 Bug"], []
        content = {"same_as": same_as, "text": sheet.text(same_as, "text"), "device": device}
        return content, list(choice_problems(sheet, "device", device)) if device else [], [NOT_ON_THE_ROW.format(same_as)] if request["shots"] else []
    ready = same_as != one["key"] and same_as in found and (found[same_as]["state"] in REGISTERING or run.log.is_removed(same_as))
    problems = [] if ready else [f"{same_as} 還沒寫好，不能併過去；先寫那一筆，再寫這一筆的 same_as"]
    return {"same_as": same_as}, problems + ([f"併到這次的另一筆，裝置寫在 {same_as} 那一筆；這裡不要寫 device"] if device else []), []


def text_changed(sheet, row, bug):
    """登記以後，有人改過這一列的說明：回傳為什麼不能換掉；沒有改過是 None。"""
    now = sheet.text(row, "text")
    if not sheet_batch.same(bug["text"], now):
        return f"第 {bug['no']} 號的說明登記以後有人改過，不會換掉：重新執行 write，不要寫 text，要補充的告訴測試人員。現在寫的是「{now}」"


def written_again(run, sheet, one, found, bug, request):
    """替登記過的換掉說明：（要記下來的內容, 哪裡不對, 提醒）。規則跟新的一筆相同；沒有寫下注的欄位，就留著原本的那幾行。"""
    text, row, kept = tidy(request["text"]), sheet.row_of(bug["no"]), bug_rules.bet_lines_in(bug["text"])
    problems = [*text_problems(one["provider"], text), *filter(None, [text_changed(sheet, row, bug) if row else None])]
    if not common.is_said(request["different"]):
        problems += [f"跟{where}很像：不同的問題就寫 different 說明不同在哪裡；是同一個問題的話，請測試人員決定留哪一筆"
                     for where, _ in similar_ones(run, sheet, one, found, text)]
    lines, wrong, reminders = lines_for_bets(one, request)
    if kept and not lines:
        lines, reminders = kept, []
    return {"text": text, "lines": lines, "different": request["different"]}, problems + wrong, reminders


def more_shots(run, session, one, bug, request, waiting):
    """替已經登記的一筆補截圖：（截圖, 哪裡不對）。後來也看到的站要有那一站的；沒有這種站時，要有另一種裝置、還沒放進表單的。

    waiting 是上次寫了、還沒放進表單的截圖：shots 寫 [] 就是不補了。
    """
    taken_back = waiting and request["shots"] == [] and request["text"] is None
    shots, wrong = ([], []) if taken_back else shots_of(run.sites, session, request["shots"] or [], lambda folder: other_test(run, one["provider"], folder))
    lacking = [label for label in one["sites"] if label not in {*bug["sites"], *(shot["site"] for shot in shots)}]
    if lacking:
        wrong.append(f"要有{'、'.join(lacking)}的截圖（寫完整路徑）")
    elif not (wrong or taken_back) and one["state"] == "registered" and not any("device" in shot and shot not in bug["shots"] for shot in shots):
        wrong.append(f"第 {bug['no']} 號已經登記過，之後只能補另一種裝置、還沒放進表單的截圖：同一本表單、同一間遊戲商的另一次測試的 evidence/ 裡，寫完整路徑")
    return shots, wrong


def do_write(run, a):
    request = read_request(a.file, WRITE, WRITE_OPTIONAL)
    added = run.log.added.pop(request["key"], {"shots": []})  # 上次補的截圖，這次會換掉：照還沒補以前的樣子看
    one, found = run.find(request["key"])
    if one["state"] not in MAY_WRITE:
        raise Refused(f"{one['label']}：{STATES[one['state']]}，現在不能寫（{one['why']}）")
    _, _, sheet = read_buglist(run.session, a.before)
    bug = run.log.registered.get(one["key"])
    allowed = ("shots", *(("text", *WITH_TEXT) if request["text"] is not None else ())) if bug else WRITE_OPTIONAL
    given = [name for name in WRITE_OPTIONAL if name not in allowed and request[name] is not None]
    if given:
        raise Refused(f"第 {bug['no']} 號已經登記過，只能寫 shots（要補的截圖）；要換掉說明才寫 text，下注的欄位跟著 text 寫。不要寫 {'、'.join(given)}")
    ways = ["shots"] if bug else [way for way in ("text", "same_as", "not_a_bug") if request[way] is not None]
    if len(ways) != 1:
        raise Refused("text、same_as、not_a_bug 要寫一個，而且只能寫一個")
    way, content, problems, reminders = ways[0], {}, [], []
    if way == "text":
        content, problems, reminders = written_as_text(run, sheet, one, found, request)
    elif way == "same_as":
        content, problems, reminders = written_as_same(run, sheet, one, found, request)
    elif way == "not_a_bug":
        content = {"not_a_bug": request["not_a_bug"]}
        problems = [] if request["not_a_bug"] in NOT_A_BUG else [f"not_a_bug 只能是：{'、'.join(NOT_A_BUG)}"]
    elif request["text"] is not None:
        content, problems, reminders = written_again(run, sheet, one, found, bug, request)
    if bug:
        shots, wrong = more_shots(run, a.session, one, bug, request, [shot for shot in added["shots"] if shot not in bug["shots"]])
    else:
        shots, wrong = shots_of(run.sites, a.session, request["shots"] or []) if way == "text" or request["shots"] else ([], [])
    if problems or wrong:
        raise Refused(*problems, *wrong)
    run.log.add("written", key=one["key"], way=way, shots=shots, **content)
    for reminder in reminders:
        print(f"提醒：{reminder}")
    return {**result_of(run, one["key"]), "reminders": reminders}


# ---- 登記過的還在不在表單上 ----


def on_the_sheet(run, sheet, bug, removed):
    """登記的一筆（bug）在表單上：有說明完全相同的列，或有它的編號。測試人員會改寫說明，也可能改編號，有一樣還在就算。

    已經刪掉的（removed），它的編號可能給了別的 Bug：說明也要很像，才是那一筆回來了。
    """
    names = run.names(bug["provider"])
    want = problem_only(bug["text"], names)
    return any(sheet_batch.same(bug["text"], sheet.text(row, "text")) or sheet.text(row, "no") == str(bug["no"]) and (not removed or alike(sheet.problem(row, names), want))
               for row in sheet.bugs)


def rows_on_sheet(run, sheet, name):
    """登記過的每一筆，還在不在剛讀的表單上：（跟上次看的不同的, 要說的話）。前面的是 on_sheet 紀錄，由 remember_rows() 記下來。

    沒有讀到的列看不出來，不算刪掉（Buglist.would_show）。
    """
    registered = run.log.registered
    if registered and sheet.read_at < run.log.last_read:
        return [], [f"lists/raw/{name}.json 是上次核對或上次看以前讀的，沒有看登記過的還在不在；要看的話，重新讀取分頁，再執行一次"]
    moved, unsure = [], []
    for key, bug in registered.items():
        removed = run.log.is_removed(key)
        there = on_the_sheet(run, sheet, bug, removed)
        if there != removed:  # 跟上次看的一樣
            continue
        if there or sheet.would_show(bug["no"]):
            moved.append({"key": key, "no": bug["no"], "there": there, "read_at": sheet.read_at})
        else:
            unsure.append(bug["no"])
    gone, back = ([record["no"] for record in moved if record["there"] is there] for there in (False, True))
    notes = ((gone, "第 {} 號不在表單上了，標成測試人員刪除：不會再登記，也不用問他原因"), (back, "第 {} 號又在表單上了，改回已經登記"),
             (unsure, "沒有看到第 {} 號，看不出是不是刪掉了：請測試人員清除篩選（或取消隱藏）；沒有篩選的話，在最後一筆下面加一列空白的。重新讀取分頁，再執行一次"))
    return moved, [text.format("、".join(map(str, sorted(numbers)))) for numbers, text in notes if numbers]


def with_merged(run, one, found):
    """登記過的這一筆，與併到它的別的項目：same_as 寫的是它的 key，或它在表單上的那一列。"""
    yield one
    for key, each in found.items():
        written = run.log.written.get(key, {})
        to = written.get("same_as")
        bug = run.log.registered_as(written["text"]) if isinstance(to, int) else None
        if to == one["key"] or bug and bug["key"] == one["key"]:
            yield each


def forget_removed(run, one, found):
    """刪掉的這一筆又要算了：它與併到它的別的項目，都從共用的紀錄拿掉。測試人員說過話的（有 quote）不動。"""
    for each in with_merged(run, one, found):
        like, item_hash = run.declined_like(each["provider"], run.texts_of(each)), run.item_hash(each)
        run.declined = [entry for entry in run.declined if not (entry["quote"] is None and entry["item_hash"] == item_hash and entry in like)]


def mark_rows(run, moved):
    """照剛看到的樣子算：哪幾筆不在表單上了、哪幾筆又回來了。這裡還沒有存，存的是 remember_rows()。

    刪掉的也放進共用的紀錄，以後的測試才不會再登記；回來的從那裡拿掉。併到那一筆的別的項目也各記一筆：以後的測試在那幾項看到，是同一個問題。
    """
    for record in moved:
        one, found = run.find(record["key"])
        if record["there"]:
            forget_removed(run, one, found)
        else:
            run.declined += [run.declined_entry(each, None, record["read_at"]) for each in with_merged(run, one, found)]
    run.log.rows.update({record["key"]: record for record in moved})


def remember_rows(run, moved):
    """把 mark_rows() 標的存起來。先存共用的紀錄：寫不進去就什麼都不記，再執行一次就好。"""
    if moved:
        save_declined(run.declined)
    for record in moved:
        run.log.add("on_sheet", **record)


# ---- 寫進表單 ----


class Batch:
    """要寫進 Buglist 的一批：新的 Bug 接在最後一筆後面；已經登記、後來另一站或另一種裝置也看到的，加上站點、裝置與截圖，有新的說明就換掉；
    跟表單上的一列相同、那一列只寫另一種裝置的，只改裝置。"""

    def __init__(self, run, sheet, folder):
        self.run, self.sheet = run, sheet
        self.with_images = folder is not None and "images" in sheet.cols
        self.cells, self.recomputed, self.bugs, self.skipped, self.images = [], [], [], [], {}
        self.devices, self.unclear = {}, {}  # {列: 要改的裝置格}、{列: 為什麼沒有改}：好幾個問題指到同一列，只算一次
        new = []
        for one in [one for provider in run.providers for one in run.candidates(provider).values()]:
            written = run.log.written.get(one["key"])
            if one["state"] == "written" and one["key"] in run.log.registered:
                self.add_to(one, run.log.registered[one["key"]])
            elif one["state"] == "written" and not self.appeared(one, written):
                new.append((one, written))
            elif one["state"] == "same_as" and isinstance(written["same_as"], int) and "device" in sheet.cols:
                self.add_device(one, written)
            elif one["state"] == "add_site" or (written and written["way"] == "text" and one["state"] in ("to_do", "ask")):
                self.skip(one, f"{STATES[one['state']]}（{one['why']}）")
        number = sheet.next_number(run.log.numbers) if new else None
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
        text = self.run.new_text(one)
        for name, value in (("no", str(number)), ("date", self.sheet.date_text(common.now_ts()[:10])), ("site", self.sheet.site_text(one["sites"])),
                            ("device", device_of(self.run, written, written["bug_type"])), ("type", written["bug_type"]), ("provider", one["provider"]), ("text", text),
                            ("repeat", written.get("repeat") or CHOICES["repeat"][0])):
            self.cell(row, name, value, number)
        self.add_images(one["provider"], number, row, one["shots"])
        self.bugs.append({"key": one["key"], "no": number, "provider": one["provider"], "label": one["label"], "sites": one["sites"], "games": one["games"], "text": text,
                          "shots": one["shots"], "cells": [common.a1(row, self.sheet.cols[name]) for name in bug_rules.REQUIRED]})

    def add_to(self, one, bug):
        """已經登記的一筆（bug）：加上後來也看到的站點與裝置，圖片接在原本的後面；寫了新的說明就換掉原本的，有人改過的不換。"""
        names, number, new, text = self.run.names(one["provider"]), bug["no"], self.run.new_shots(one), self.run.new_text(one)
        row = self.sheet.row_of(number)
        if row is None or not alike(self.sheet.problem(row, names), problem_only(bug["text"], names)):
            return self.skip(one, f"表單上找不到第 {number} 號，或它的說明已經是別的問題；請測試人員看過，自己補上（{one['why']}）")
        now, more = self.sheet.text(row, "site"), set(one["sites"]) - set(bug["sites"])
        shown = sorted(bug_rules.sites_in(now))
        if more and shown not in (sorted(bug["sites"]), sorted(one["sites"])):
            return self.skip(one, f"第 {number} 號的站點現在是「{now}」，不是登記時的「{'/'.join(bug['sites'])}」；請測試人員看過，自己加上站點")
        changed = text and text_changed(self.sheet, row, bug)
        if changed:
            return self.skip(one, changed)
        start = len(self.cells)
        if more and shown != sorted(one["sites"]):  # 已經有人加上的就不用寫
            self.cell(row, "site", self.sheet.site_text(one["sites"]), number, was=now)
        if text:
            self.cell(row, "text", text, number, was=self.sheet.text(row, "text"))
        for device in {shot["device"] for shot in new if "device" in shot} if "device" in self.sheet.cols else ():
            self.see_device(row, "PC" if self.sheet.text(row, "type") == BACK_OFFICE else device, device)
        pictures, cells = self.add_images(one["provider"], number, row, new, len(bug["shots"])), self.cells[start:]
        if not (cells or pictures):
            return self.skip(one, f"第 {number} 號這次沒有要寫的格子，圖片也沒有放：沒有給資料夾，或表單沒有「{COLUMNS['images']}」欄" + ("" if more else f"。{TAKE_BACK}"))
        entry = {**bug, **({"text": text, "games": one["games"]} if text else {}), "sites": one["sites"] if more else bug["sites"], "shots": one["shots"],
                 "cells": [common.a1(cell["row"], cell["col"]) for cell in cells]}
        entry.pop("images", None)  # 上次補的那幾張
        if pictures:
            entry["images"] = {"cell": common.a1(row, self.sheet.cols["images"]), "shots": new}
        self.bugs.append(entry)

    def add_device(self, one, written):
        """跟表單上的一列是同一個問題：那一列只寫另一種裝置的，改成兩種都有。看不出原本是哪一種的不改，只提醒。"""
        names, bug = self.run.names(one["provider"]), self.run.log.registered_as(written["text"])
        row = self.sheet.row_about(written["same_as"], written["text"], names)
        if row is None and bug:  # 是這次登記的，後來由程式換過說明：用現在的說明找
            row = self.sheet.row_about(written["same_as"], sheet_batch.as_shown(bug["text"]), names)
        if row is None:
            return self.skip(one, f"表單上找不到原本第 {written['same_as']} 列的那個問題（{written['text']}），沒有看它的裝置；重新執行 write，same_as 寫現在的列號，"
                                  "測試人員刪掉的就不用再寫")
        self.see_device(row, device_of(self.run, written, self.sheet.text(row, "type")), written.get("device") or common.platform_of(self.run.session))

    def see_device(self, row, mine, tested):
        """這一列的問題在 mine 這種裝置也看到：那一列只寫另一種的，改成兩種都有。tested 是哪一種的測試：後台的問題在手機版那一次看到，mine 是 PC，那一列寫 PC 或 MOBILE 都對。"""
        now, number = self.sheet.text(row, "device"), self.sheet.text(row, "no")
        about = f"{f'第 {number} 號' if number else f'第 {row} 列'}的{COLUMNS['device']}"
        if now in (mine, tested, BOTH) or row in self.devices:
            return
        if {now, mine} <= set(CHOICES["device"]):
            self.devices[row] = {"row": row, "col": self.sheet.cols["device"], "value": BOTH, "was": now, "about": about}
            self.cells.append(self.devices[row])
        else:
            self.unclear[row] = f"{about}{f'寫「{now}」' if now else '是空白的'}，沒有改；同一個問題這次在 {mine} 也看到，請告訴測試人員"

    def add_images(self, provider, number, row, shots, count=0):
        """圖片格寫完以後應該顯示的檔名，接在那一格原本的後面；回傳有沒有要放的。貼上的檔名不會變成連結，所以由 AI 在那一格用 @ 插入，這裡只供核對。

        檔名是遊戲商名稱（不帶類型）_編號，同一筆的第二張起加 _2、_3，例如 甲_01、甲_01_2。count 是登記過幾張；那一格已經有的檔名（有人自己放的）跳過不用。
        """
        if not (self.with_images and shots):
            return False
        start, already = f"{common.safe_name(bug_rules.short_name(provider))}_{number:02d}", self.sheet.lines(row, "images") if row in self.sheet.rows else []
        used = {os.path.splitext(name)[0] for name in already}
        free = (name for n in itertools.count(count + 1) if (name := f"{start}_{n}" if n > 1 else start) not in used)
        names = [next(free) + os.path.splitext(shot["path"])[1].lower() for shot in shots]
        self.images.update(zip(names, (shot["path"] for shot in shots)))
        self.recomputed.append({"row": row, "col": self.sheet.cols["images"], "value": "\n".join([*already, *names]), "about": f"第 {number} 號的圖片", "add": names})
        return True

    def notes(self):
        """寫入以前要讓人知道的事。"""
        if self.sheet.hidden:
            yield f"{self.sheet.hidden_text()}，沒有比對內容是否重複"
        yield from self.unclear.values()
        lacking = [title for name, title in COLUMNS.items() if name not in self.sheet.cols]
        if lacking:
            yield f"表單沒有這幾欄，沒有寫：{'、'.join(lacking)}"


STEPS = """\
接下來：
  1. {upload}
  2. {paste}
  3. {images}
  4. 重新讀取 Buglist 分頁，執行 sheet_batch.py check --session '{session}' --batch {n} --after <擷取檔>
  5. 執行 bugs.py done --session '{session}' --batch {n}"""


def do_rows(run, a):
    gid, tab, sheet = read_buglist(run.session, a.before)
    moved, about_rows = rows_on_sheet(run, sheet, a.before)
    mark_rows(run, moved)  # 做得成這一批，才由 remember_rows() 存起來
    folder = image_folder(run.session)
    batch = Batch(run, sheet, folder)
    result = {"batch": None, "bugs": [], "devices": [], "upload": None, "image_cells": [], "removed": [{"no": each["no"], "key": each["key"]} for each in moved if not each["there"]],
              "skipped": batch.skipped, "notes": [*about_rows, *batch.notes()]}
    for line in (*result["notes"], *(f"這次沒有寫 {each['label']}：{each['why']}" for each in batch.skipped)):
        print(f"注意：{line}")
    if not (batch.bugs or batch.devices):
        remember_rows(run, moved)
        print("沒有要登記的")
        return result
    images = common.absolute(os.path.join(run.session, IMAGES))
    if batch.images:
        os.makedirs(images, exist_ok=True)
    for name, path in batch.images.items():
        shutil.copyfile(path, os.path.join(images, name))
    n = sheet_batch.new(run.session, PURPOSE, gid, tab, a.before, batch.cells, [{key: cell[key] for key in ("row", "col", "value", "about")} for cell in batch.recomputed])["n"]
    run.log.add("batch", batch=n, bugs=batch.bugs)
    remember_rows(run, moved)
    cells = [{"cell": common.a1(cell["row"], cell["col"]), "add": cell["add"]} for cell in batch.recomputed]
    upload = {"folder": images, "files": list(batch.images)} if batch.images else None
    devices = [{"no": sheet.text(cell["row"], "no"), "cell": common.a1(cell["row"], cell["col"]), "was": cell["was"], "value": cell["value"]} for cell in batch.devices.values()]
    print(f"第 {n} 批：" + "、".join([*(f"第 {bug['no']} 號（{bug['label']}）" for bug in batch.bugs), *(f"{cell['about']}改成 {cell['value']}" for cell in batch.devices.values())]))
    print(STEPS.format(
        n=n, session=run.session,
        paste=f"執行 sheet_batch.py show --session '{run.session}' --batch {n}，照它印的貼上" if batch.cells else "這一批沒有要貼上的格子",
        upload=f"用 drive_upload.js 把 {images} 裡的 {'、'.join(batch.images)} 上傳到 {config.DRIVE}folders/{folder['id']}" if upload else "沒有要上傳的截圖",
        images="；".join(f"在 {cell['cell']} 輸入 @ 與檔名，選那個檔案，一行一個：{'、'.join(cell['add'])}" for cell in cells) or "沒有要放的圖片"))
    return {**result, "batch": n, "bugs": [{"no": bug["no"], "key": bug["key"]} for bug in batch.bugs], "devices": devices, "upload": upload, "image_cells": cells}


def do_done(run, a):
    if a.batch not in run.log.batches:
        raise Refused(f"第 {a.batch} 批不是登記 Bug 的")
    if a.batch not in run.log.checked:
        raise Refused(f"第 {a.batch} 批還沒有核對：寫完以後重新讀取 Buglist 分頁，執行 sheet_batch.py check --batch {a.batch}")
    written = run.log.registered_in(a.batch)
    registered = [bug for bug in run.log.batches[a.batch] if bug in written]  # 圖片沒有放好的，跟 written 裡的不同，不算
    left = [bug for bug in run.log.batches[a.batch] if bug not in registered]
    for bug in left:
        known = run.log.registered.get(bug["key"])  # 之前就登記過的，這一批是補上去的
        result, again = ("補好", "補") if known else ("登記", "登記")
        only_shots = known and set(bug["sites"]) <= set(known["sites"])
        print(f"第 {bug['no']} 號（{bug['label']}）沒有{result}：表單上沒有寫成，或寫了以後被改過；還要{again}的話，重新執行 rows" + (f"；{TAKE_BACK}" if only_shots else ""))
    return {"registered": [{"no": bug["no"], "key": bug["key"]} for bug in registered], "not_registered": [{"no": bug["no"], "key": bug["key"]} for bug in left]}


# ---- 命令列 ----


def build_parser():
    ap = common.ArgParser(description=__doc__.split("\n")[0])
    actions = ap.add_subparsers(dest="action", required=True)

    def action(name, do, text, writes=True, shared=False, **arguments):
        """writes：會寫進紀錄或表單，要先核對計畫的確認紀錄。shared：也會改共用的紀錄（declined-bugs.json）。"""
        p = actions.add_parser(name, help=text)
        p.add_argument("--session", required=True, help="session_init.py 建立的資料夾")
        for argument, options in arguments.items():
            p.add_argument("--" + argument, required=True, **options)
        p.set_defaults(do=do, writes=writes, shared=shared)

    file, provider = {"help": "AI 寫的 JSON 檔"}, {"help": "遊戲商"}
    before = {"type": sheet_capture.capture_name, "help": "剛讀的 Buglist 擷取檔名稱（在第一站的 lists/raw 裡，不含 .json）"}
    action("finding", do_finding, "記下不屬於任何項目的問題", file=file)
    action("propose", do_propose, "列出看到的每一個問題與狀態", writes=False, provider=provider)
    action("ask", do_ask, "整理給測試人員決定的", writes=False, provider=provider)
    action("decide", do_decide, "測試人員的決定；原話由標準輸入送", shared=True, key={"help": "哪一個問題"}, register={"choices": ("yes", "no"), "help": "要不要登記"})
    action("write", do_write, "寫一個問題的說明與截圖", before=before, file=file)
    action("rows", do_rows, "看登記過的還在不在，把寫好的做成一批", shared=True, before=before)
    action("done", do_done, "列出那一批登記了哪幾筆", writes=False, batch={"type": int, "help": "批次的編號"})
    return ap


def perform(a):
    """執行一個動作，回傳最後一行的內容；計畫的確認紀錄不符時是退出碼。"""
    session = a.session if a.do is do_finding else runs.sites_of(a.session)[0].session
    with common.locked(session):
        codes = plan_approve.approved(session) if a.writes else []
        if codes:
            return common.fail(codes, labels=plan_approve.LABELS)
        if a.do is do_finding:
            return do_finding(a)
        with common.locked_home() if a.shared else contextlib.nullcontext():  # 讀紀錄以前就鎖好：做到一半才發現在等別的程式，會只寫了一部分
            return a.do(Run(session), a)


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
