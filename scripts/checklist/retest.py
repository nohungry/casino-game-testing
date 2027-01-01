#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""retest.py — Bug 複驗的紀錄：記下每一站複驗的結果，排出要寫回 Buglist 的內容，寫完以後核對。

到站點上重現、看畫面、決定有沒有修好，都是 AI 做的；這支程式不判定、不計算，只記錄與核對格式。流程見 .claude/skills/test-checklist/retest.md。

用法（<資料夾> 是 start 建立的複驗資料夾；<擷取檔> 是 sheet_capture.py 存在 <資料夾>/lists/raw 的 Buglist 分頁，只寫名稱、不含 .json）：
  python3 scripts/checklist/retest.py start  --book <Bug 表單連結> [--images <雲端資料夾連結>|none] [--root reports]
  python3 scripts/checklist/retest.py list   --folder <資料夾> --capture <擷取檔> [--status <處理狀態> …] [--row <列號> …]
  python3 scripts/checklist/retest.py host   --folder <資料夾> --site <站點> --front-host <主機名> --admin-host <主機名> [--label <設定檔的站點名稱>]
  python3 scripts/checklist/retest.py result --folder <資料夾> --file <JSON 檔>
  python3 scripts/checklist/retest.py decide --folder <資料夾> --row <列號> --verdict pass|fail [--site <站點>]     （測試人員的原話由標準輸入送）
  python3 scripts/checklist/retest.py text   --folder <資料夾> --row <列號> [--before <擷取檔>]
  python3 scripts/checklist/retest.py check  --folder <資料夾> --row <列號> --after <擷取檔> [--accept]              （--accept 的原話由標準輸入送）
  python3 scripts/checklist/retest.py status --folder <資料夾>

start 與 host 另外有 --dir <資料夾>：設定檔（sites.py 寫的 .env 與 .env.<站點>）在哪裡，預設 repo 根目錄。只讀，只看站點名稱、主機名與公版是哪幾本。

順序：start → 讀 Buglist 分頁 → list → 每一站 host → 一條一條做：每一站 result（要測試人員判斷的再 decide）→ text →
      重新讀 Buglist → text --before → 照印出的步驟寫進表單 → 再讀一次 → check。核對過了才做下一條。

資料夾裡的檔案，除了截圖都由程式寫：
  retest.json       {"schema", "created_at", "book": {"id"}, "images": {"id"} 或 null}
  retest-list.json  {"schema", "listed_at", "book_id", "gid", "capture": {"name", "sha256", "captured_at"}, "chosen": {"status", "rows"},
                     "bugs": [{"row", "key", 各欄的文字, "sites": 拆開的站點, "lines": 問題說明的每一行}]}
  retests.jsonl     一行一筆，type 是：host 核對過主機名的站；result 一站的結果；decision 測試人員的判斷與原話；
                    prepared 印出步驟時要寫的內容；done 核對過的（寫了什麼、前後兩份擷取檔、別的格子變了的、不同的地方與原話）
  evidence/         AI 截的圖；upload/ 是改好檔名、要上傳的複本；writes/ 是印出步驟時的那一份擷取檔，核對時用

團隊的規則，這支程式照著排：
  - Bug 的站點那一格勾了哪幾站，每一站都要有結果，才排得出要寫的內容。
  - 每一站都通過：處理狀態寫「複測通過」，問題說明不加字。
  - 有一站沒通過：處理狀態寫「複測未通過」，問題說明原文的下面加「MM/DD複驗結果：」與各站的結果（日期是印出步驟那一天），
    只勾一站時寫成一行；好幾站時每站一行，前面寫站名。沒通過那幾站的截圖放在這段說明的下面，不放圖片那一欄。
  - 技術回覆的說法算不算通過，由測試人員判斷：結果記 ask，他回答以後用 decide 記下原話。

各動作：
  start   建立 <root>/retest-<年月日>-<時分>/（裡面有 evidence/、lists/raw/）與 retest.json。同一分鐘已經有了就加 -2、-3。
          --book 是公版的那一本就擋下：複驗的結果會寫進表單，公版是大家共用的。
  list    從擷取檔找出 Bug（表頭以下、問題說明有字的列）。不給 --status 與 --row：只列出處理狀態各有幾條，不寫檔。
          給了就寫 retest-list.json：處理狀態是其中一種的，加上 --row 指定的列。再執行一次會換掉清單；記過的結果還在：
          用編號與問題說明認同一條 Bug，列號變了照樣對得上，說明被改過的就當成另一條、要重新複驗。
  host    核對那一站前台、後台分頁的主機名，就是設定檔（sites.py 寫的）裡那一站的。核對過的站才能記結果。
          Buglist 上的站名跟設定檔的站點名稱寫法不同時，用 --label 給設定檔的名稱。
  result  記一站的結果。檔案是 {"row": 列號, "site": 站點, "verdict": "pass"｜"fail"｜"ask", "text": 這一站看到什麼（一行）,
          "shots": ["evidence/<檔名>", …]}。同一條同一站再記一次，就用後面那一筆。
  decide  測試人員對 ask 的判斷。不寫 --site 就是這一條全部在等的站。
  text    這一條每一站都有結果了沒有（state）；都有了就輸出要寫什麼，並把沒通過那幾站的截圖複製到 upload/、改好檔名。
          加 --before 是要寫了：核對這一列在剛讀的擷取檔裡還是清單上的內容（編號、問題說明、處理狀態、站點），
          記下這次要寫的內容，印出每一步與貼上的呼叫。擷取檔要是 30 分鐘內讀的，也不能早於上一條核對時讀的。
          印過以後不加 --before 再執行，會再印一次同樣的步驟（寫到一半中斷時用）。
  check   寫完以後，拿新讀的擷取檔跟 text --before 那一份比：處理狀態是要寫的值；問題說明是原文加上那幾行（通過的沒有加）。
          相同才記這一條做完了。別的格子變了的列在 others：是別人同時在改，不擋，但要告訴測試人員。
          --accept：不同的地方測試人員說明過了，原話連同不同的地方一起記下，這一條算做完。
  status  每一條、每一站做到哪裡，還沒做的是哪些。

會擋下的（紀錄與清單都不變）：
  - 格式不對：缺欄位、多了不認得的欄位、text 不是一行或有 = & ;（瀏覽器工具會把這種內容遮住，寫完讀不回來核對）。
    text 裡有 〔數字N位#HHHHHHHH〕 這種記號的也擋下：那是讀取時代替很長數字的記號（見 common.mark_numbers），不是原本的數字，寫進表單沒有意義。
  - 截圖不在這個資料夾的 evidence/ 裡、不是圖片、比這次複驗開始的時間還早、已經用在另一站的結果。
  - 列號不在清單裡；站點不是那一條勾的；那一站還沒有用 host 核對過主機名；那一條已經做完。
  - 擷取檔不是這次的表單、不是列清單時的那個分頁、存檔以後被改過；表頭找不到問題說明、處理狀態、站點。
  - 要寫的時候（text --before）：擷取檔是 30 分鐘以前讀的，或早於上一條核對時讀的；這一列被隱藏、篩選掉了；
    這一列的內容跟列清單時不同（有人改過，或列的位置變了）：重新執行 list。
  - 核對的時候（check）：還沒有印過步驟；新的擷取檔是印出步驟以前讀的、讀的方式跟寫之前不同、隱藏的列跟寫之前不同。

最後一行輸出 {"ok": true, …}：
  start  {"folder", "raw", "evidence", "book_id", "images": 有沒有圖片資料夾, "reminders"}
  list   {"written", "capture", "gid", "statuses": {處理狀態: 幾條}, "bugs": [{"row", "no", "date", "sites", "device": 裝置那一欄的字, "type", "provider", "text", "status", "state"}],
          "sites": 要複驗的站, "no_sites": 站點空白、沒有列進去的, "notes": 提醒}
  host   {"site", "label", "front_host", "admin_host", "left": 還沒核對的站}
  result {"row", "site", "verdict", "state", "missing": 還沒有結果的站}
  decide {"row", "sites", "verdict", "state"}
  text   {"row", "no", "state": "missing"｜"ask"｜"pass"｜"fail"｜"done", "sites": {站點: 結果}, "missing", "ask", "status", "append",
          "images": [{"shot", "site", "name"}], "upload": {"from", "files", "folder", "to"}, "not_uploaded", "prepared": 印過步驟了沒有}；
          印過步驟的（加 --before，或之後再看）多 {"was", "cells": {"status", "text"}, "keys": 要按幾次 Shift+←}，並且在前面印出步驟
  check  {"row", "no", "status", "added": 加了幾行, "others", "others_total", "accepted", "left": 還沒做完的列}
  status {"folder", "bugs": [{"row", "no", "state", "sites", "written", "prepared"}], "counts": 各 state 幾條, "by_site": {站點: 每一條的結果與看到什麼},
          "ask": 等測試人員判斷的, "decided": 他判斷過的與原話, "hosts": 核對過主機名的站, "hosts_left": 還沒核對的站,
          "others": 寫表單時別的格子有變的, "earlier": 做完以後不在現在清單裡的, "bad_lines": 紀錄檔讀不出來的行}
退出碼：0 成功；1 核對不符（host 的主機名不同、check 跟應該的樣子不同），沒有記；2 輸入不對，或不能做（紀錄與清單都沒有變）。
"""
import os
import re
import shutil
import sys
import time

import common
import config
import sheet_capture
from common import Refused, norm
from shapes import is_count, is_evidence_path, is_one_line, is_texts, one_of

REPO = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
INFO, LIST, LOG = "retest.json", "retest-list.json", "retests.jsonl"
FOLDERS = ("evidence", "lists/raw")
UPLOAD, BEFORE = "upload", "writes"  # 改好檔名、要上傳的截圖；印出步驟時的那一份擷取檔
WRITER = os.path.join(os.path.dirname(os.path.abspath(__file__)), "retest_writer.js")
WRITER_FUNCTION = re.compile(r"^// BEGIN retest\n(.*)\n// END retest$", re.MULTILINE | re.DOTALL)

PASSED, FAILED = "複測通過", "複測未通過"  # 處理狀態那一格要寫的字
VERDICTS = ("pass", "fail", "ask")
VERDICT_LABELS = {"pass": "通過", "fail": "未通過", "ask": "等測試人員判斷", None: "還沒有結果"}
FRESH_MINUTES = 30  # 寫之前的內容，最多可以是幾分鐘前讀的
MOST_LISTED = 30  # 別的格子變了的，最多列出幾格
NOT_IN_TEXT = "=&;"
IMAGE_STARTS = {".png": b"\x89PNG\r\n\x1a\n", ".jpg": b"\xff\xd8\xff", ".jpeg": b"\xff\xd8\xff", ".webp": b"RIFF"}

# Buglist 的欄位：代號 → 表頭可以怎麼寫（第一個是說明裡用的）
COLUMNS = {"no": ("編號",), "date": ("日期",), "site": ("站點",), "device": ("裝置",), "type": ("類型",), "provider": ("遊戲商",), "text": ("問題說明",),
           "images": ("圖片/影片", "圖片影片"), "repeat": ("測試站複現",), "card": ("trello卡片連結", "卡片連結"), "status": ("處理狀態",), "note": ("備註",)}
REQUIRED = ("site", "text", "status")
SITE_BREAK = re.compile("[/／、,，;；\n]")  # 站點那一格裡，站與站之間的符號

NOT_PASSED = """\
這一條還沒有寫好。處理完以後，重新讀取整個分頁，再執行 check：
  - 還沒寫、漏寫的：照 text --before 印的步驟把那一步再做一次。那一格已經有一部分新的內容時，腳本會說內容不同、不會貼：
    請測試人員看過那一格，由他補上，再用 --accept 結束。
  - 寫錯、寫到別格的：在試算表復原（Ctrl+Z），再做一次。
  - 列的位置變了：不要再貼。告訴測試人員，重新讀取、重新執行 list。
  - 測試人員自己改的、或他說這樣就可以：執行 check 時加 --accept，原話由標準輸入送。"""


class Failed(Exception):
    """核對不符：沒有記。參數是不同的地方，一個參數一條。"""


def today():
    """今天，寫在複驗結果前面的寫法：12/29。"""
    return time.strftime("%m/%d")


def is_name(value):
    return is_one_line(value) and common.is_said(value)


def quoted(text):
    return f"「{text}」" if text else "空白"


def as_read(line):
    """一行字讀回來以後、比對用的樣子：很長的數字換成記號（common.mark_numbers），去掉多餘的空白。已經是這個樣子的，再做一次不會變。

    擷取檔裡是記號；這次要寫的字、更早列的清單裡是原本的數字。兩邊都用它換過才比得起來；數字不同，記號就不同。
    """
    return common.mark_numbers(norm(common.mark_numbers(line)))


def check_code(text):
    """跟 retest_writer.js 算的核對碼相同：一行一行換成比對用的樣子（as_read），空白的行不算，用空格接起來，雜湊的前 12 個字。"""
    return common.sha256_text(" ".join(filter(None, map(as_read, text.split("\n")))))[:12]


# ---- 複驗資料夾 ----


def read_info(folder):
    """資料夾的 retest.json；不是 start 建立的就丟 Refused。"""
    try:
        info = common.read_json(os.path.join(folder, INFO))
        if not (isinstance(info["book"]["id"], str) and common.epoch_of(info["created_at"])):
            raise ValueError
    except (OSError, ValueError, LookupError, TypeError):
        raise Refused(f"--folder：{common.absolute(folder)} 不是 retest.py start 建立的複驗資料夾") from None
    return info


def read_list(folder):
    try:
        return common.read_json(os.path.join(folder, LIST))
    except FileNotFoundError:
        raise Refused("還沒有列出要複驗的 Bug：先讀 Buglist 分頁，再執行 retest.py list --status 或 --row") from None


def bug_at(listed, row):
    """清單上第 row 列的那一條。"""
    found = next((bug for bug in listed["bugs"] if bug["row"] == row), None)
    if not found:
        raise Refused(f"第 {row} 列不在要複驗的清單裡；清單上是第 {common.join(bug['row'] for bug in listed['bugs'])} 列")
    return found


def read_capture(folder, name, info, gid=None):
    """Buglist 分頁的擷取檔 lists/raw/<name>.json。沒有、被改過、是別本試算表或別的分頁，丟 Refused。"""
    capture, problems = sheet_capture.load_capture(os.path.join(folder, "lists", "raw", name + ".json"))
    if problems:
        raise Refused(*problems)
    if capture["kind"] != "sheet":
        raise Refused(f"{name} 是分頁清單，不是 Buglist 分頁的內容")
    if capture["book_id"] != info["book"]["id"]:
        raise Refused(f"{name} 是另一本試算表的內容，不是這次的 Bug 表單；重新讀取")
    if gid is not None and capture["gid"] != gid:
        raise Refused(f"{name} 是另一個分頁（gid {capture['gid']}），列清單時讀的是 gid {gid}；重新讀取 Buglist 分頁")
    return capture


def minutes_since(ts):
    return int((time.time() - common.epoch_of(ts)) // 60)


# ---- Buglist 分頁 ----


def heading(text):
    """表頭的文字：空白、全形的斜線、大小寫不同，算同一個。"""
    return "".join(norm(text).split()).replace("／", "/").casefold()


KNOWN = {heading(title): name for name, titles in COLUMNS.items() for title in titles}


def lines_in(cell):
    """一格的每一行，比對用的樣子（as_read）；空白的行不算。"""
    return [line for line in map(as_read, cell.split("\n")) if line]


def sites_in(cell):
    """站點那一格勾了哪幾站：合併的選項（甲站/乙站）與複選的（甲站, 乙站）都拆開，同一站只算一次。"""
    found = {}
    for name in map(norm, SITE_BREAK.split(cell)):
        if name:
            found.setdefault(name.casefold(), name)
    return list(found.values())


def key_of(no, lines):
    """認同一條 Bug 用的：由編號與問題說明算出。列號變了還是同一條；說明改了就是另一條。"""
    return common.sha256_text(common.canon([no, lines]))[:16]


class Sheet:
    """Buglist 分頁的內容；name 是說明裡給人看的擷取檔名稱。列與欄都從 1 起。少了必要的欄位，或同一個欄位有兩欄，丟 Refused。"""

    def __init__(self, capture, name):
        self.rows = dict(zip(capture["nums"], sheet_capture.marked_rows(capture)))  # 更早存的擷取檔裡，很長的數字還不是記號
        titles = {row: [KNOWN.get(heading(cell)) for cell in line] for row, line in self.rows.items()}
        self.header = max(titles, key=lambda row: len(set(titles[row]) - {None}))  # 上面可能還有標題列
        found = titles[self.header]
        lacking = [COLUMNS[each][0] for each in REQUIRED if each not in found]
        if lacking:
            shown = common.join(filter(None, map(norm, self.rows[self.header]))) or "空白"
            raise Refused(f"{name} 不像 Buglist 分頁：找不到 {common.join(lacking)} 的欄位（表頭現在是：{shown}）。"
                          "讀錯分頁就重新讀取；真的少了欄位，請測試人員補上")
        twice = [COLUMNS[each][0] for each in COLUMNS if found.count(each) > 1]
        if twice:
            raise Refused(f"{name} 的表頭有兩欄都是 {common.join(twice)}，不知道要讀哪一欄、寫哪一欄；請測試人員改掉其中一欄的名稱，再重新讀取")
        self.cols = {each: found.index(each) + 1 for each in COLUMNS if each in found}
        self.bugs = [row for row in self.rows if row > self.header and self.lines(row, "text")]

    def cell(self, row, name):
        line, col = self.rows.get(row, []), self.cols.get(name, 0)
        return line[col - 1] if 0 < col <= len(line) else ""

    def lines(self, row, name):
        return lines_in(self.cell(row, name))

    def bug(self, row):
        """一條 Bug：各欄的文字，加上拆開的站點（sites）、問題說明的每一行（lines）、認同一條用的 key。"""
        about = {name: norm(self.cell(row, name)) for name in COLUMNS if name != "text"}
        lines = self.lines(row, "text")
        return {"row": row, "key": key_of(about["no"], lines), **about, "sites": sites_in(self.cell(row, "site")), "lines": lines}

    def texts(self):
        """{(列, 欄): 文字}，只有有字的格子。"""
        return {(row, col): text for row, line in self.rows.items() for col, cell in enumerate(line, 1) if (text := norm(cell))}


def about(bug):
    """輸出裡的一條 Bug。"""
    return {"row": bug["row"], "no": bug["no"], "date": bug["date"], "sites": bug["sites"], "device": bug["device"], "type": bug["type"], "provider": bug["provider"],
            "text": "\n".join(bug["lines"]), "status": bug["status"]}


def which(bug):
    """說明裡怎麼稱呼一條 Bug。"""
    return f"第 {bug['row']} 列" + (f"（編號 {bug['no']}）" if bug["no"] else "")


# ---- 紀錄 ----


class Log:
    """retests.jsonl：host 核對過的站、result 每一站的結果、decision 測試人員的判斷、prepared 印出步驟時要寫的內容、done 核對過的。"""

    def __init__(self, folder):
        self.path = os.path.join(folder, LOG)
        self.records, self.bad = common.read_jsonl(self.path)

    def add(self, kind, **content):
        record = {"type": kind, "ts": common.now_ts(), **content}
        common.append_jsonl(self.path, record)
        self.records.append(record)
        return record

    def of(self, kind):
        return [record for record in self.records if record.get("type") == kind]

    def hosts(self):
        """{站點（小寫）: 最後一次核對的紀錄}。"""
        return {record["site"].casefold(): record for record in self.of("host")}

    def done(self, key):
        return next((record for record in reversed(self.of("done")) if record["key"] == key), None)

    def prepared(self, key):
        """這一條最後一次印出步驟時記的內容；之後又記了結果或判斷、或已經做完，就不算。"""
        found = None
        for record in self.records:
            if record.get("key") == key and record.get("type") in ("result", "decision", "prepared", "done"):
                found = record if record["type"] == "prepared" else None
        return found

    def results(self, bug):
        """{站點: 最新的結果 {"verdict", "text", "shots", "quote"}；還沒有是 None}。ask 以後測試人員的判斷算在同一筆，quote 是他的原話。"""
        found, names = dict.fromkeys(bug["sites"]), {site.casefold(): site for site in bug["sites"]}
        for record in self.records:
            site = names.get(str(record.get("site", "")).casefold())
            if record.get("key") != bug["key"] or site is None:
                continue
            if record["type"] == "result":
                found[site] = {"verdict": record["verdict"], "text": record["text"], "shots": record["shots"], "quote": None}
            elif record["type"] == "decision" and found[site] and found[site]["verdict"] == "ask":
                found[site] = {**found[site], "verdict": record["verdict"], "quote": record["quote"]}
        return found


def state_of(log, bug):
    """（這一條做到哪裡, 各站的結果）。有站還沒有結果是 missing，有站在等測試人員是 ask；都有了才是 pass 或 fail；核對過是 done。"""
    results = log.results(bug)
    verdicts = [result and result["verdict"] for result in results.values()]
    if log.done(bug["key"]):
        return "done", results
    return next(name for name, hit in (("missing", None in verdicts), ("ask", "ask" in verdicts), ("fail", "fail" in verdicts), ("pass", True)) if hit), results


def verdicts_of(results):
    return {site: result and result["verdict"] for site, result in results.items()}


# ---- 要寫什麼 ----


def composed(bug, results, day):
    """（處理狀態要寫的字, 加在問題說明下面的每一行）。每一站都有通過或未通過的結果時才能呼叫。"""
    if all(result["verdict"] == "pass" for result in results.values()):
        return PASSED, []
    start = f"{day}複驗結果："
    if len(results) == 1:
        return FAILED, [start + next(iter(results.values()))["text"]]
    return FAILED, [start, *(f"{site}：通過" if result["verdict"] == "pass" else f"{site}：未通過，{result['text']}" for site, result in results.items())]


def images_of(folder, info, bug, results):
    """沒通過那幾站的截圖，照站點的順序：[{"shot", "site", "name"}]。name 是上傳用的檔名，只有英數字：打 @ 找檔案時打得出來；
    用截圖內容的雜湊取名，同一張圖每次都是同一個名字，換了圖就是另一個名字。截圖在記下結果以後被換過、不見了，丟 Refused。
    """
    number = bug["no"] if re.fullmatch("[0-9A-Za-z]+", bug["no"]) else f"r{bug['row']}"
    start = f"retest_{number.zfill(2)}_{info['created_at'][5:7]}{info['created_at'][8:10]}"
    found = {}
    for site, result in results.items():
        for shot in result["shots"] if result["verdict"] == "fail" else []:
            path = os.path.join(folder, *shot["path"].split("/"))
            if not os.path.isfile(path) or common.sha256_file(path) != shot["sha256"]:
                raise Refused(f"{shot['path']} 在記下「{site}」的結果以後不見了或被換過；重新截圖，再記一次這一站的結果")
            found.setdefault(shot["sha256"], {"shot": shot["path"], "site": site, "name": f"{start}_{shot['sha256'][:8]}{os.path.splitext(path)[1].lower()}"})
    return list(found.values())


def copy_for_upload(folder, images):
    """把要上傳的截圖用新的檔名複製到 upload/；回傳那個資料夾。已經有的不再複製。"""
    target = os.path.join(folder, UPLOAD)
    os.makedirs(target, exist_ok=True)
    for image in images:
        if not os.path.exists(os.path.join(target, image["name"])):
            shutil.copyfile(os.path.join(folder, *image["shot"].split("/")), os.path.join(target, image["name"]))
    return common.absolute(target)


# ---- 設定檔裡的站點與公版 ----


def settings_files(folder):
    """資料夾裡每一個設定檔 [(檔名, 填的（鍵, 文字）)]；讀不到的，第二項是 None。只看鍵與值，不印出來。"""
    found = []
    for name in sorted(os.listdir(folder)) if os.path.isdir(folder) else []:
        path = os.path.join(folder, name)
        if config.is_settings_file(name) and os.path.isfile(path):
            try:
                found.append((name, config.pairs_in(config.read_lines(path))))
            except Refused:
                found.append((name, None))
    return found


def template_books(files):
    """設定檔裡的公版是哪幾本試算表（編號）。"""
    links = (config.sheet_link(text) for _, pairs in files for key, text in pairs or [] if key in config.TEMPLATE_KEYS)
    return {link["book_id"] for link in links if link}


def sites_in_settings(files):
    """設定檔裡的每一站 [{"label", "front_host", "admin_host"}]；主機名填錯的是 None。"""
    found = []
    for _, pairs in files:
        values, _ = config.check(("SITE_LABEL", "SITE_FRONT_HOST", "SITE_ADMIN_HOST"), pairs or [])
        if values.get("SITE_LABEL"):
            found.append({"label": values["SITE_LABEL"], "front_host": values.get("SITE_FRONT_HOST"), "admin_host": values.get("SITE_ADMIN_HOST")})
    return found


# ---- start ----


def new_folder(root, created_at):
    """建立這次的資料夾並回傳；這一分鐘已經有了，就在後面加 -2、-3。"""
    digits = re.sub("[^0-9]", "", created_at)
    first = os.path.join(root, f"retest-{digits[:8]}-{digits[8:12]}")
    for number in range(1, 1000):
        folder = first if number == 1 else f"{first}-{number}"
        try:
            os.mkdir(folder)
            return folder
        except FileExistsError:
            continue
    raise Refused(f"{common.absolute(root)} 裡同一分鐘的複驗資料夾太多了；等一分鐘再執行")


def do_start(a):
    book, files, images, problems = config.sheet_link(a.book), settings_files(a.dir), None, []
    if not book:
        problems.append(f"--book：要填 Bug 表單（試算表）的連結，{config.WHICH_LINK}：{config.SHEET_FORM}")
    elif book["book_id"] in template_books(files):
        problems.append("--book：這是設定檔裡的公版，不是遊戲商的 Bug 表單；複驗的結果會寫進表單，公版是大家共用的，請給那間遊戲商的表單")
    if a.images != "none":
        try:
            images = config.parse_folder(a.images.strip())
        except ValueError as e:
            problems.append(f"--images：{e}")
    if problems:
        raise Refused(*problems)
    reminders = [f"設定檔 {name} 讀不到，沒有核對這本是不是公版；用 sites.py list 看原因" for name, pairs in files if pairs is None]
    created = common.now_ts()
    os.makedirs(a.root, exist_ok=True)
    folder = new_folder(a.root, created)
    try:
        for each in FOLDERS:
            os.makedirs(os.path.join(folder, *each.split("/")))
        common.write_json_atomic(os.path.join(folder, INFO), {"schema": 1, "created_at": created, "book": {"id": book["book_id"]}, "images": images})
    except BaseException:
        shutil.rmtree(folder, ignore_errors=True)  # 不留下建到一半的資料夾
        raise
    for reminder in reminders:
        print(f"提醒：{reminder}")
    return {"folder": common.absolute(folder), "raw": common.absolute(os.path.join(folder, "lists", "raw")), "evidence": common.absolute(os.path.join(folder, "evidence")),
            "book_id": book["book_id"], "images": images is not None, "reminders": reminders}


# ---- list ----


def chosen_from(sheet, bugs, statuses, rows):
    """要複驗的：處理狀態是其中一種的，加上指定的列。指定的列不是 Bug、一條都沒有選到、有兩條分不出來，丟 Refused。"""
    not_bugs = [row for row in rows if row not in sheet.bugs]
    if not_bugs:
        where = f"Bug 在第 {sheet.bugs[0]}～{sheet.bugs[-1]} 列" if sheet.bugs else "這個分頁沒有 Bug"
        raise Refused(f"第 {common.join(not_bugs)} 列不是 Bug（問題說明是空白的，或在表頭以上）；{where}")
    chosen = [bug for bug in bugs if bug["status"] in statuses or bug["row"] in rows]
    if not chosen:
        raise Refused(f"沒有處理狀態是{common.join(map(quoted, statuses))}的 Bug；這一欄現在有：{common.join(map(quoted, dict.fromkeys(bug['status'] for bug in bugs))) or '沒有 Bug'}")
    keys = [bug["key"] for bug in bugs]
    same = [bug["row"] for bug in bugs if keys.count(bug["key"]) > 1 and bug["key"] in {each["key"] for each in chosen}]
    if same:
        raise Refused(f"第 {common.join(same)} 列的編號與問題說明完全相同，程式分不出是哪一條；請測試人員看過（刪掉重複的，或補上編號），再重新讀取")
    return chosen


def do_list(a):
    info = read_info(a.folder)
    capture = read_capture(a.folder, a.capture, info)
    sheet = Sheet(capture, a.capture)
    bugs = [sheet.bug(row) for row in sheet.bugs]
    counts = {}
    for bug in bugs:
        counts[bug["status"]] = counts.get(bug["status"], 0) + 1
    notes = []
    if capture["hidden_rows"] and capture["hidden_known"]:
        notes.append(f"第 {common.join(capture['hidden_rows'])} 列是隱藏的（或被篩選掉），沒有讀到，裡面可能有要複驗的 Bug；請測試人員清除篩選、取消隱藏，再重新讀取")
    found = {"capture": a.capture, "gid": capture["gid"], "statuses": counts}
    statuses, rows = [norm(status) for status in a.status or []], sorted(set(a.row or []))
    if not (a.status or a.row):
        print(f"{a.capture}：{len(bugs)} 條 Bug。" + "；".join(f"處理狀態{quoted(status)} {count} 條" for status, count in counts.items()))
        print("還沒有選要複驗哪些，沒有寫清單：問過測試人員以後，加 --status <處理狀態> 或 --row <列號> 再執行一次")
        return {"written": False, **found, "bugs": [], "sites": [], "no_sites": [], "notes": notes}
    with common.locked(a.folder):
        chosen, log = chosen_from(sheet, bugs, statuses, rows), Log(a.folder)
        listed = [bug for bug in chosen if bug["sites"]]
        no_sites = [bug for bug in chosen if not bug["sites"]]
        if not listed:
            raise Refused(f"選到的 Bug（第 {common.join(bug['row'] for bug in chosen)} 列）站點都是空白，不知道要在哪一站複驗；請測試人員填上站點，再重新讀取")
        notes += [f"沒有處理狀態是{quoted(status)}的 Bug" for status in statuses if status not in counts]
        notes += [f"{which(bug)}的站點是空白，沒有列進去；請測試人員填上站點，再重新讀取" for bug in no_sites]
        about_capture = {"name": a.capture, "sha256": capture["sha256"], "captured_at": capture["captured_at"]}
        common.write_json_atomic(os.path.join(a.folder, LIST), {
            "schema": 1, "listed_at": common.now_ts(), "book_id": capture["book_id"], "gid": capture["gid"], "capture": about_capture,
            "chosen": {"status": statuses, "rows": rows}, "bugs": listed})
    for note in notes:
        print(f"提醒：{note}")
    sites = list({site.casefold(): site for bug in listed for site in bug["sites"]}.values())
    return {"written": True, **found, "bugs": [{**about(bug), "state": state_of(log, bug)[0]} for bug in listed], "sites": sites,
            "no_sites": [bug["row"] for bug in no_sites], "notes": notes}


# ---- host ----


def sites_to_retest(listed):
    """清單上要複驗的每一站，照出現的順序；同一站只算一次。"""
    return list({site.casefold(): site for bug in listed["bugs"] for site in bug["sites"]}.values())


def site_named(name, sites, where):
    """sites 裡名稱是 name 的那一站（不分大小寫）；沒有就丟 Refused。where 是這幾站是哪裡的。"""
    found = next((site for site in sites if site.casefold() == norm(name).casefold()), None)
    if not found:
        raise Refused(f"「{name}」不是{where}的站點；{where}的是：{common.join(sites) or '沒有'}")
    return found


def do_host(a):
    read_info(a.folder)
    with common.locked(a.folder):
        sites, log = sites_to_retest(read_list(a.folder)), Log(a.folder)
        site = site_named(a.site, sites, "這次要複驗")
        label, known = a.label or site, sites_in_settings(settings_files(a.dir))
        found = next((each for each in known if config.same_label(each["label"], label)), None)
        if not found:
            raise Refused(f"設定檔裡沒有站點「{label}」（有的是：{common.join(each['label'] for each in known) or '沒有'}）。"
                          "新的站：問測試人員前台網址、後台網址與測試帳號，用 sites.py add 寫進去；是其中一站的另一種寫法：加 --label '<設定檔的站點名稱>'")
        if not (found["front_host"] and found["admin_host"]):
            raise Refused(f"設定檔裡「{found['label']}」的前台或後台主機名沒有填好；用 sites.py list 看原因，用 sites.py add 更正")
        seen = [host.strip().lower() for host in (a.front_host, a.admin_host)]
        if seen != [found["front_host"], found["admin_host"]]:
            raise Failed(f"「{site}」分頁的前台或後台主機名跟設定檔不同，先不要操作：分頁開成別站的，或網址不是測試站。"
                         f"設定檔的前台是 {found['front_host']}、後台是 {found['admin_host']}")
        log.add("host", site=site, label=found["label"], front_host=seen[0], admin_host=seen[1])
        return {"site": site, "label": found["label"], "front_host": seen[0], "admin_host": seen[1], "left": [each for each in sites if each.casefold() not in log.hosts()]}


# ---- result、decide ----

RESULT = {"row": is_count, "site": is_name, "verdict": one_of(VERDICTS), "text": is_name, "shots": is_texts}


def read_result(path):
    """AI 寫的一站的結果；缺少、多出來、或值不對的欄位全部列出來。"""
    try:
        found = common.read_json(path)
    except (OSError, ValueError) as e:
        raise Refused(f"--file：讀不到 {path}，或不是 JSON（{type(e).__name__}）") from None
    if not isinstance(found, dict):
        raise Refused(f"--file：{path} 要是一個 JSON 物件")
    wrong = [key for key in (*RESULT, *found) if key not in RESULT or key not in found or not RESULT[key](found[key])]
    if wrong:
        raise Refused(f"缺少、不認得，或值不對的欄位：{common.join(dict.fromkeys(wrong))}。要剛好有 row（列號，數字）、site（站點）、"
                      f"verdict（{common.join(VERDICTS)}）、text（這一站看到什麼，一行字）、shots（截圖的清單）")
    used = [char for char in NOT_IN_TEXT if char in found["text"]]
    if used:
        raise Refused(f"text 不能有 {' '.join(used)}：瀏覽器工具會把這種內容遮住，寫進表單以後讀不回來核對；換個寫法，例如用全形的符號或用文字說明")
    mark = common.NUMBER_MARK.search(found["text"])
    if mark:
        raise Refused(f"text 裡有「{mark[0]}」：那是讀取時代替很長數字的記號，不是原本的數字，不能寫進表單；照這一站畫面上看到的數字寫，看不到就不要寫那串數字")
    return found


def is_image(path):
    """副檔名是截圖的格式，內容的開頭也是那一種。"""
    start = IMAGE_STARTS.get(os.path.splitext(path)[1].lower())
    if not start:
        return False
    with open(path, "rb") as f:
        return f.read(len(start)) == start


def shots_of(folder, info, request, site, log):
    """（截圖的位置與雜湊, 哪裡不對）。要在這個資料夾的 evidence/ 裡、真的是圖片、是這次複驗截的，而且沒有用在別站的結果。通過的可以沒有截圖。"""
    names = request["shots"]
    created, found, problems = common.epoch_of(info["created_at"]), [], [] if names or request["verdict"] == "pass" else ["shots 要有至少一張這一站的截圖"]
    elsewhere = {shot["sha256"]: record["site"] for record in log.of("result") if record["site"].casefold() != site.casefold() for shot in record["shots"]}
    for name in dict.fromkeys(names):
        path = os.path.join(folder, *name.split("/"))
        if not is_evidence_path(name):
            problems.append(f"截圖要放在這個資料夾的 evidence/ 裡，寫成 evidence/<檔名>：{name}")
        elif not os.path.isfile(path):
            problems.append(f"沒有這張截圖：{name}")
        elif not is_image(path):
            problems.append(f"要是截圖（png、jpg、webp）：{name}")
        elif os.path.getmtime(path) < created:
            problems.append(f"這張截圖比這次複驗開始的時間還早，不是這次截的：{name}")
        elif (sha256 := common.sha256_file(path)) in elsewhere:
            problems.append(f"這張截圖已經用在「{elsewhere[sha256]}」的結果，每一站要有自己的截圖：{name}")
        else:
            found.append({"path": name, "sha256": sha256})
    return found, problems


def refuse_if_done(log, bug):
    if log.done(bug["key"]):
        raise Refused(f"{which(bug)}已經寫進表單、核對過了，不能再改；要再複驗一次，另外開始一次複驗（retest.py start）")


def do_result(a):
    info, request = read_info(a.folder), read_result(a.file)
    with common.locked(a.folder):
        bug, log = bug_at(read_list(a.folder), request["row"]), Log(a.folder)
        site = site_named(request["site"], bug["sites"], f"{which(bug)}勾")
        refuse_if_done(log, bug)
        if site.casefold() not in log.hosts():
            raise Refused(f"「{site}」還沒有核對過主機名，不能記結果：先執行 retest.py host --site '{site}'，主機名從那一站前台、後台分頁現在的網址讀")
        shots, problems = shots_of(a.folder, info, request, site, log)
        if problems:
            raise Refused(*problems)
        log.add("result", key=bug["key"], row=bug["row"], no=bug["no"], site=site, verdict=request["verdict"], text=request["text"], shots=shots)
        state, results = state_of(log, bug)
        return {"row": bug["row"], "site": site, "verdict": request["verdict"], "state": state, "missing": [each for each, result in results.items() if not result]}


def do_decide(a):
    read_info(a.folder)
    with common.locked(a.folder):
        bug, log = bug_at(read_list(a.folder), a.row), Log(a.folder)
        refuse_if_done(log, bug)
        waiting = [site for site, result in log.results(bug).items() if result and result["verdict"] == "ask"]
        sites = [site_named(a.site, bug["sites"], f"{which(bug)}勾")] if a.site else waiting
        not_waiting = [site for site in sites if site not in waiting]
        if not sites or not_waiting:
            raise Refused(f"{which(bug)}{'的「' + common.join(not_waiting) + '」' if not_waiting else ''}沒有在等測試人員判斷的結果；"
                          "decide 只用來記他對 ask 的判斷，其他的結果用 result 再記一次")
        for site in sites:
            log.add("decision", key=bug["key"], row=bug["row"], no=bug["no"], site=site, verdict=a.verdict, quote=a.quote)
        return {"row": bug["row"], "sites": sites, "verdict": a.verdict, "state": state_of(log, bug)[0]}


# ---- text ----


def writer_script():
    """retest_writer.js 兩個標記行之間的文字。換行一律當成 LF，跟腳本在瀏覽器裡算雜湊的方式相同。"""
    with open(WRITER, encoding="utf-8") as f:
        function = WRITER_FUNCTION.search(f.read())
    if not function:
        raise Refused(f"{WRITER} 裡找不到標記行 // BEGIN retest 與 // END retest")
    return function[1]


def writer_call(script, op, cell, text, now, info, gid):
    """在瀏覽器執行的一個呼叫。now 是那一格現在應該的內容；最後一個值是腳本與前面六個值合起來的雜湊，retest_writer.js 用它核對有沒有抄錯。"""
    given = [op, cell, text, check_code(now), info["book"]["id"], gid]
    return f'await checklistRetest({", ".join(map(common.canon, given))}, "{common.sha256_text(common.canon([script, *given]))}")'


def refuse_unless_fresh(capture, name, log):
    """寫之前的內容要是剛讀的，也不能早於上一條核對時讀的。"""
    minutes = minutes_since(capture["captured_at"])
    if minutes >= FRESH_MINUTES:
        raise Refused(f"lists/raw/{name}.json 是 {minutes} 分鐘前讀的，之後可能有人改過表單；重新讀取 Buglist 分頁，再執行一次")
    if any(record["after"]["captured_at"] > capture["captured_at"] for record in log.of("done")):
        raise Refused(f"lists/raw/{name}.json 是上一條核對以前讀的，裡面可能沒有那一條寫的內容；重新讀取 Buglist 分頁，再執行一次")


def refuse_unless_same(sheet, bug, name, hidden):
    """這一列在剛讀的內容裡，還是清單上的那一條：編號、問題說明、處理狀態、站點都相同。hidden 是那一份裡隱藏的列。"""
    if bug["row"] in hidden:
        raise Refused(f"{which(bug)}在 {name} 裡是隱藏的（或被篩選掉），讀不到內容，不能寫；請測試人員清除篩選、取消隱藏，再重新讀取")
    now = sheet.bug(bug["row"]) if bug["row"] in sheet.bugs else None
    changed = [COLUMNS[each][0] for each, same in (("no", now and now["no"] == bug["no"]), ("text", now and now["lines"] == list(map(as_read, bug["lines"]))),
                                                   ("status", now and now["status"] == bug["status"]), ("site", now and now["sites"] == bug["sites"])) if not same]
    if not changed:
        return
    moved = [row for row in sheet.bugs if row != bug["row"] and sheet.bug(row)["key"] == bug["key"]]
    where = f"這一條現在在第 {common.join(moved)} 列，有人增加或刪除了列。" if moved else ""
    raise Refused(f"{which(bug)}在 {name} 裡的{common.join(changed)}跟列清單時不同：有人改過。{where}"
                  f"用這一份擷取檔重新執行 retest.py list（原本的 --status、--row 照給），把變了的地方告訴測試人員，再用新的清單做。"
                  f"是這次自己寫到一半的：執行 retest.py text --row {bug['row']}（不加 --before）再看一次步驟，把剩下的做完，重新讀取，執行 check")


STEPS = """\
{title}
{link}

開始前：在這個分頁執行 scripts/checklist/retest_writer.js 兩個標記行之間的全部文字，後面接 await checklistRetest("where")。
  回傳的 gid 要是 {gid}，script 要是 {script}；不同就重新貼整段。
下面寫「選 {text}」的地方都照這樣做，別的格子換成它的位置：
  執行 await checklistRetest("focus") → 用鍵盤打 {text} → 執行 await checklistRetest("typed", "{text}") → 按 Enter。
呼叫整行照抄，不要自己寫。有一步出現錯誤就停下，照錯誤說的處理；那一格還在編輯中就先按 Esc，原本的內容不會變。
每一步怎麼做、出錯怎麼辦，見 .claude/skills/test-checklist/retest.md 的「五、寫回 Buglist」。"""
STATUS_STEPS = """\

一、處理狀態：{status_cell} 從{was}換成「{status}」
  1. 選 {text}，執行（確認這一列還是這一條 Bug）：
     {same}
  2. 選 {status_cell}，執行：
     {set}"""
STATUS_KEPT = "\n一、處理狀態：{status_cell} 已經是「{status}」，不用寫。"
TEXT_STEPS = """\

二、問題說明：在 {text} 原文的下面加 {count} 行，紅字
  1. 選 {text}，再按一次 Enter 進入編輯，執行：
     {editing}
  2. 按 Ctrl+End，把輸入位置移到最後。
{appends}
  {n}. 按 Shift+← 共 {keys} 次：選到的要剛好是新加的這 {count} 行，原文一個字都沒有選到。
  {n1}. 按工具列的「文字顏色」，選「紅色」。放大看這一格：新加的 {count} 行是紅色，原文的顏色沒有變。
  {n2}. 執行 await checklistRetest("where")：inCell 是 true 才按 Enter，把這次編輯存起來。"""
APPEND_STEP = """\
  {n}. 按 Ctrl+Enter 換行，執行：
     {call}"""
IMAGE_STEPS = """\

三、圖片：放在 {text} 這段說明的下面，一行一張。截圖要先上傳到 Bug 圖片資料夾
  每一張都做一次：選 {text}，再按一次 Enter 進入編輯，執行那一張的呼叫，按 Ctrl+End，按 Ctrl+Enter 換行，
  打 @ 與檔名，等 3 秒，點選單裡那個檔案，按 Enter。
{images}"""
LAST_STEP = """\

{n}、等 4 秒，重新讀取這個分頁，再執行：
  python3 scripts/checklist/retest.py check --folder '{folder}' --row {row} --after '<新的擷取檔名稱>'"""
NOTHING_TO_WRITE = """\

二、沒有要寫的。直接執行（用剛才那一份擷取檔）：
  python3 scripts/checklist/retest.py check --folder '{folder}' --row {row} --after '{before}'"""
BY_HAND = """\

瀏覽器工具寫不進去時：請測試人員把 {status_cell} 選成「{status}」{by_hand}；他做完以後，照最後一步重新讀取、核對。"""


def steps_text(folder, info, gid, bug, plan):
    """寫進表單的每一步。plan 是這次要寫的內容。"""
    script, cells, lines, names = writer_script(), plan["cells"], plan["lines"], [image["name"] for image in plan["images"]]
    call = lambda op, cell, text, now: writer_call(script, op, cell, text, "\n".join(now), info, gid)
    changes = [f"{cells['status']} 處理狀態{quoted(plan['was'])}→「{plan['status']}」" if plan["was"] != plan["status"] else f"{cells['status']} 處理狀態已經是「{plan['status']}」",
               f"{cells['text']} 問題說明下面加 {len(lines)} 行" + (f"、放 {len(names)} 張圖" if names else "") if lines else f"{cells['text']} 問題說明不加字"]
    link = f"{config.SHEETS}{info['book']['id']}/edit?gid={gid}#gid={gid}"
    parts = [STEPS.format(title=f"{which(bug)}：{'；'.join(changes)}。", link=link, gid=gid, script=common.sha256_text(script)[:12], text=cells["text"])]
    if plan["was"] != plan["status"]:
        parts.append(STATUS_STEPS.format(status_cell=cells["status"], was=quoted(plan["was"]), status=plan["status"], text=cells["text"],
                                         same=call("same", cells["text"], None, bug["lines"]), set=call("set", cells["status"], plan["status"], [plan["was"]])))
    else:
        parts.append(STATUS_KEPT.format(status_cell=cells["status"], status=plan["status"]))
    if lines:
        appends = [APPEND_STEP.format(n=n + 3, call=call("append", cells["text"], line, bug["lines"] + lines[:n])) for n, line in enumerate(lines)]
        parts.append(TEXT_STEPS.format(text=cells["text"], count=len(lines), editing=call("editing", cells["text"], None, bug["lines"]), appends="\n".join(appends),
                                       n=len(lines) + 3, n1=len(lines) + 4, n2=len(lines) + 5, keys=plan["keys"]))
    if names:
        images = [f"  {name}\n     {call('editing', cells['text'], None, bug['lines'] + lines + names[:n])}" for n, name in enumerate(names)]
        parts.append(IMAGE_STEPS.format(text=cells["text"], images="\n".join(images)))
    if plan["was"] == plan["status"] and not lines:
        parts.append(NOTHING_TO_WRITE.format(folder=common.absolute(folder), row=bug["row"], before=plan["before"]["name"]))
    else:
        parts.append(LAST_STEP.format(n="二三四"[bool(lines) + bool(names)], folder=common.absolute(folder), row=bug["row"]))
    if lines:
        by_hand = f"，並把下面這 {len(lines)} 行貼在 {cells['text']} 原文的下面、改成紅色字" + ("，圖片放在它的下面" if names else "")
        parts.append(BY_HAND.format(status_cell=cells["status"], status=plan["status"], by_hand=by_hand) + "\n" + "\n".join(lines))
    return "\n".join(parts)


def current_plan(log, bug):
    """這一條印出步驟時記的內容，還算數的才回傳：之後沒有再記結果，列號也還是那一列。"""
    plan = log.prepared(bug["key"])
    return plan if plan and plan["row"] == bug["row"] else None


def do_text(a):
    info = read_info(a.folder)
    with common.locked(a.folder):
        listed, log = read_list(a.folder), Log(a.folder)
        bug = bug_at(listed, a.row)
        state, results = state_of(log, bug)
        found = {"row": bug["row"], "no": bug["no"], "state": state, "sites": verdicts_of(results), "missing": [site for site, result in results.items() if not result],
                 "ask": [{"site": site, "text": result["text"], "shots": [shot["path"] for shot in result["shots"]]}
                         for site, result in results.items() if result and result["verdict"] == "ask"],
                 "status": None, "append": None, "images": [], "upload": None, "not_uploaded": [], "prepared": False}
        if state == "done":
            done = log.done(bug["key"])
            found.update(status=done["status"], append="\n".join(done["lines"]) or None)
        if state in ("missing", "ask", "done"):
            if a.before:
                raise Refused({"missing": f"{which(bug)}還有站沒有結果（{common.join(found['missing'])}），不能寫：每一站都複驗完、用 result 記下，再執行",
                               "ask": f"{which(bug)}還在等測試人員判斷（{common.join(each['site'] for each in found['ask'])}），不能寫：問過他，用 decide 記下原話，再執行",
                               "done": f"{which(bug)}已經寫進表單、核對過了"}[state])
            return found
        plan = None if a.before else current_plan(log, bug)  # 印過步驟以後再看：內容與日期照印的那一次
        day = plan["day"] if plan else today()
        status, lines = composed(bug, results, day)
        images = images_of(a.folder, info, bug, results)
        found.update(status=status, append="\n".join(lines) or None)
        if images and info["images"]:
            found.update(images=images, upload={"from": copy_for_upload(a.folder, images), "files": [image["name"] for image in images],
                                                "folder": info["images"]["id"], "to": f"{config.DRIVE}folders/{info['images']['id']}"})
        elif images:
            images, found["not_uploaded"] = [], [image["shot"] for image in images]
            print(f"提醒：這次沒有給 Bug 圖片資料夾，截圖不放進表單：{common.join(found['not_uploaded'])}；告訴測試人員截圖在 {common.absolute(os.path.join(a.folder, 'evidence'))}")
        if a.before:
            capture = read_capture(a.folder, a.before, info, listed["gid"])
            refuse_unless_fresh(capture, a.before, log)
            sheet = Sheet(capture, a.before)
            refuse_unless_same(sheet, bug, a.before, capture["hidden_rows"])
            cells = {"status": common.a1(bug["row"], sheet.cols["status"]), "text": common.a1(bug["row"], sheet.cols["text"])}
            plan = {"key": bug["key"], "row": bug["row"], "no": bug["no"], "day": day, "status": status, "was": bug["status"], "lines": lines, "images": images, "cells": cells,
                    "keys": sum(map(len, lines)) + max(0, len(lines) - 1), "before": {"name": a.before, "sha256": capture["sha256"], "captured_at": capture["captured_at"]}}
            common.write_json_atomic(os.path.join(a.folder, BEFORE, f"before-{bug['key']}.json"), capture)  # 之後用同一個名稱重新讀取時，lists/raw 裡的會換掉
            log.add("prepared", **plan)
        text = steps_text(a.folder, info, listed["gid"], bug, plan) if plan else None
    if not plan:
        return found
    print(text)
    return {**found, "prepared": True, "was": plan["was"], "cells": plan["cells"], "keys": plan["keys"]}


# ---- check ----


def refuse_unless_comparable(was, now, plan, after):
    """兩次讀的內容要能整張比對，而且後面那一份是寫完以後讀的。"""
    if now["source"] != was["source"]:
        raise Refused("寫之前與這一次是用不同的方式讀的（瀏覽器、下載的 csv），合併的儲存格讀起來不同；用同一種方式重新讀取")
    nothing_to_write = plan["was"] == plan["status"] and not plan["lines"]
    if now["captured_at"] < (was["captured_at"] if nothing_to_write else plan["ts"]):
        raise Refused(f"lists/raw/{after}.json 是印出寫入步驟以前讀的（{now['captured_at']}）；寫完以後要重新讀取")
    moved = sorted(set(now["hidden_rows"]) ^ set(was["hidden_rows"]))
    if moved:
        raise Refused(f"第 {common.join(moved)} 列，寫之前與現在有一次是隱藏的，不能整張比對；請測試人員改回原本的樣子，再重新讀取")


def differences(bug, plan, before, after):
    """這一條的兩格跟應該的樣子不同的地方，各一條說明；都對就是 []。"""
    row, cells, found = plan["row"], plan["cells"], []
    if (before.header, before.cols) != (after.header, after.cols):
        return ["表頭的位置跟寫之前不同：有人增加、刪除或移動了列或欄，位置對不上了，不要再貼"]
    status, old, lines = norm(after.cell(row, "status")), before.lines(row, "text"), after.lines(row, "text")
    added = list(map(as_read, plan["lines"] + [image["name"] for image in plan["images"]]))  # 讀回來的是記號，要寫的是原本的數字：換過再比
    if status != plan["status"]:
        found.append(f"{cells['status']}（處理狀態）：應該是「{plan['status']}」，現在是{quoted(status)}")
    if lines[:len(old)] != old:
        found.append(f"{cells['text']}（問題說明）：原文跟寫之前不同，現在是{quoted(' '.join(lines))}，原本是{quoted(' '.join(old))}")
    elif lines[len(old):] != added:
        found.append(f"{cells['text']}（問題說明）：原文下面應該{'加上' + quoted(' '.join(added)) if added else '沒有加字'}，現在{'多的是' + quoted(' '.join(lines[len(old):])) if lines[len(old):] else '沒有加'}")
    listed = list(map(as_read, bug["lines"]))
    moved = [each for each in after.bugs if each != row and norm(after.cell(each, "no")) == bug["no"] and after.lines(each, "text")[:len(listed)] == listed]
    if found and moved:
        found.append(f"這一條的內容現在在第 {common.join(moved)} 列：有人增加或刪除了列")
    return found


def others_changed(plan, before, after):
    """不是這一條的兩格、但是變了的格子：（各一條說明，最多 MOST_LISTED 條；總共幾格）。"""
    own = {(plan["row"], before.cols[name]) for name in ("status", "text")}
    was, now = before.texts(), after.texts()
    spots = [spot for spot in sorted(was.keys() | now.keys()) if spot not in own and was.get(spot) != now.get(spot)]
    return [f"{common.a1(*spot)}：現在是{quoted(now.get(spot))}，原本是{quoted(was.get(spot))}" for spot in spots[:MOST_LISTED]], len(spots)


def do_check(a):
    info = read_info(a.folder)
    with common.locked(a.folder):
        listed, log = read_list(a.folder), Log(a.folder)
        bug = bug_at(listed, a.row)
        refuse_if_done(log, bug)
        plan = current_plan(log, bug)
        if not plan:
            raise Refused(f"{which(bug)}還沒有印出寫入的步驟，或印出以後又記了新的結果、重新列過清單：先重新讀取 Buglist，執行 retest.py text --row {bug['row']} --before <擷取檔>")
        was, problems = sheet_capture.load_capture(os.path.join(a.folder, BEFORE, f"before-{bug['key']}.json"))
        if problems or was["sha256"] != plan["before"]["sha256"]:
            raise Refused(f"{which(bug)}寫之前的那一份內容不見了或被改過，沒辦法核對；請測試人員看過這一列，再重新讀取，執行 text --before")
        now = read_capture(a.folder, a.after, info, listed["gid"])
        refuse_unless_comparable(was, now, plan, a.after)
        before, after = Sheet(was, "寫之前的那一份"), Sheet(now, a.after)
        wrong = differences(bug, plan, before, after)
        others, total = others_changed(plan, before, after)
        if wrong and a.quote is None:
            print(NOT_PASSED)
            raise Failed(*wrong)
        log.add("done", key=bug["key"], row=bug["row"], no=bug["no"], status=plan["status"], lines=plan["lines"], images=[image["name"] for image in plan["images"]],
                before=plan["before"], after={"name": a.after, "sha256": now["sha256"], "captured_at": now["captured_at"]},
                differences=wrong, others=others, others_total=total, quote=a.quote)
        left = [each["row"] for each in listed["bugs"] if not log.done(each["key"])]
    if total:
        print(f"別的格子有 {total} 格跟寫之前不同（不是這一條寫的，是別人同時在改）；告訴測試人員：")
        for line in others:
            print(f"  {line}")
        if total > len(others):
            print(f"  還有 {total - len(others)} 格沒有列出")
    return {"row": bug["row"], "no": bug["no"], "status": plan["status"], "added": len(plan["lines"]), "others": others, "others_total": total,
            "accepted": a.quote is not None, "left": left}


# ---- status ----


def do_status(a):
    read_info(a.folder)
    log = Log(a.folder)
    listed = common.read_json(os.path.join(a.folder, LIST)) if os.path.exists(os.path.join(a.folder, LIST)) else {"bugs": []}
    bugs, by_site, ask, decided, counts = [], {}, [], [], dict.fromkeys(("done", "pass", "fail", "ask", "missing"), 0)
    for bug in listed["bugs"]:
        state, results = state_of(log, bug)
        done = log.done(bug["key"])
        counts[state] += 1
        bugs.append({"row": bug["row"], "no": bug["no"], "state": state, "sites": verdicts_of(results), "written": done and done["status"],
                     "prepared": log.prepared(bug["key"]) is not None})
        for site, result in results.items():
            by_site.setdefault(site, []).append({"row": bug["row"], "no": bug["no"], "verdict": result and result["verdict"], "text": result and result["text"]})
            if result and result["verdict"] == "ask":
                ask.append({"row": bug["row"], "no": bug["no"], "site": site, "text": result["text"], "shots": [shot["path"] for shot in result["shots"]]})
            elif result and result["quote"] is not None:
                decided.append({"row": bug["row"], "no": bug["no"], "site": site, "verdict": result["verdict"], "quote": result["quote"]})
    keys, hosts = {bug["key"] for bug in listed["bugs"]}, log.hosts()
    sites = sites_to_retest(listed)
    for bug in bugs:
        shown = "、".join(f"{site} {VERDICT_LABELS[verdict]}" for site, verdict in bug["sites"].items())
        about_state = {"done": f"做完了，處理狀態寫「{bug['written']}」", "pass": "每一站都通過，還沒寫進表單", "fail": "有站沒通過，還沒寫進表單",
                       "ask": "等測試人員判斷", "missing": "還有站沒有結果"}[bug["state"]]
        print(f"{which(bug)}：{about_state}{'（已經印出寫入的步驟，還沒有核對）' if bug['prepared'] else ''}　{shown}")
    return {"folder": common.absolute(a.folder), "bugs": bugs, "counts": counts, "by_site": by_site, "ask": ask, "decided": decided,
            "hosts": [each["site"] for each in hosts.values()], "hosts_left": [site for site in sites if site.casefold() not in hosts],
            "others": [{"row": record["row"], "no": record["no"], "cells": record["others"], "total": record["others_total"]} for record in log.of("done") if record["others_total"]],
            "earlier": [{"row": record["row"], "no": record["no"], "status": record["status"]} for record in log.of("done") if record["key"] not in keys],
            "bad_lines": log.bad}


# ---- 命令列 ----


def build_parser():
    ap = common.ArgParser(description=__doc__.split("\n")[0])
    actions = ap.add_subparsers(dest="action", required=True)
    row, capture = sheet_capture.whole_number(1), sheet_capture.capture_name

    def action(name, do, text, **arguments):
        """一個動作；arguments 是它的參數（名稱裡的 _ 換成 -），除了 start 都要 --folder。"""
        p = actions.add_parser(name, help=text)
        if do is not do_start:
            p.add_argument("--folder", required=True, help="retest.py start 建立的複驗資料夾")
        for argument, options in arguments.items():
            p.add_argument("--" + argument.replace("_", "-"), **options)
        p.set_defaults(do=do)

    settings = {"default": REPO, "help": "設定檔在哪一個資料夾（預設 repo 根目錄）"}
    action("start", do_start, "建立這次複驗的資料夾",
           book={"required": True, "help": "Bug 表單（試算表）的連結"}, images={"default": "none", "help": "放 Bug 截圖的雲端資料夾連結；沒有就寫 none"},
           root={"default": "reports", "help": "資料夾建立在哪裡（預設 reports）"}, dir=settings)
    action("list", do_list, "從 Buglist 的擷取檔列出要複驗的 Bug",
           capture={"required": True, "type": capture, "help": "Buglist 分頁的擷取檔名稱（在 lists/raw 裡，不含 .json）"},
           status={"action": "append", "help": "要複驗的處理狀態，可重複"}, row={"action": "append", "type": row, "help": "要複驗的列號，可重複"})
    action("host", do_host, "核對一站前台、後台分頁的主機名",
           site={"required": True, "help": "Buglist 上的站點"}, front_host={"required": True, "help": "前台分頁網址裡的主機名"},
           admin_host={"required": True, "help": "後台分頁網址裡的主機名"}, label={"help": "設定檔的站點名稱；跟 Buglist 上的寫法不同時才給"}, dir=settings)
    action("result", do_result, "記一站的複驗結果", file={"required": True, "help": "AI 寫的 JSON 檔"})
    action("decide", do_decide, "測試人員對 ask 的判斷；原話由標準輸入送",
           row={"required": True, "type": row, "help": "列號"}, verdict={"required": True, "choices": VERDICTS[:2], "help": "pass 算通過；fail 不算"},
           site={"help": "只判斷這一站；不寫就是這一條全部在等的站"})
    action("text", do_text, "這一條要寫什麼；加 --before 印出寫進表單的步驟",
           row={"required": True, "type": row, "help": "列號"}, before={"type": capture, "help": "剛讀的 Buglist 擷取檔名稱；要寫進表單時才給"})
    action("check", do_check, "寫完以後核對，記這一條做完了",
           row={"required": True, "type": row, "help": "列號"}, after={"required": True, "type": capture, "help": "寫完以後讀的 Buglist 擷取檔名稱"},
           accept={"action": "store_true", "help": "不同的地方，測試人員說明過了；原話由標準輸入送"})
    action("status", do_status, "每一條、每一站做到哪裡")
    return ap


def main(argv=None):
    common.setup_io()
    a = build_parser().parse_args(argv)
    try:
        a.quote = common.read_words() if a.do is do_decide or getattr(a, "accept", False) else None  # 原話先讀完才開始鎖，等輸入時不擋著別的程式
        result = a.do(a)
    except Failed as e:
        return common.fail(list(e.args), common.EXIT_FAIL)
    except Refused as e:
        return common.fail(list(e.args))
    except OSError as e:
        return common.fail([f"讀不到或寫不進 {common.absolute(e.filename2 or e.filename or getattr(a, 'folder', '.'))}（{e.strerror}）；排除以後再執行一次"])
    except (ValueError, LookupError, TypeError) as e:
        return common.fail([f"資料夾裡的檔案內容不對（{type(e).__name__}：{e}）；retest-list.json 與 retests.jsonl 由程式寫，不要手動改"])
    common.emit({"ok": True, **result})
    return common.EXIT_OK


if __name__ == "__main__":
    sys.exit(main())
