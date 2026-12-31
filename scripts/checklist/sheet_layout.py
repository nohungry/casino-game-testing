#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""sheet_layout.py — 表單缺少的分頁與欄位：看表單現在的樣子，算出還要做什麼。只有計算，不寫檔；指令與用法在 fill.py。

  - Form：一站看到的表單。每個分頁用最後讀的那一份擷取檔，照試算表與 gid 找，不看名稱。
  - Layout：還要讀哪些分頁（to_read）、要在試算表做的步驟（steps）、要寫的格子（writes）、跟應該的樣子不同的地方（changed）。
  - Checklist、CaseTab、record_columns()：全檢表、test case、投注紀錄的欄位各在哪裡；填結果時也用。

表單原有的分頁只新增這一站的欄位，其他的一格都不動。從公版複製來的分頁：
  - 清掉公版帶過來的結果、紀錄、未通過那幾列的備註：跟公版同一格相同的才清，不同的是別人寫的，不清，列出來。
  - test case 裡公版寫的遊戲商名稱，逐格換成這間的。站點欄依序改成這次的各站；不夠的，各站自己新增一欄。
  - 有隱藏的列就停下：看不到是不是還留著公版的內容。
  - 別站補好、核對過的，當成原有的分頁。
只抽測「其他站」那幾項 case 的站，不替它新增欄位。

全檢表的欄位，測試站點、遊戲商、平台都相同才是這一站的；站點、時間空白的補上。時間不同、下面有結果的是以前測的，另外新增一欄；
時間不同、還沒有結果的欄照用（不改它的時間），並且提醒時間不同（notes）；這一站寫過結果以後，還是認得那一欄。
電腦版與手機版各開一次測試，各用自己平台的那一欄：測電腦版時兩種平台的欄一起新增，測手機版時只補手機版的。
新增的欄位放在全部內容的右邊，不移動原有的欄。

公式格只登記、不替表單算：全檢表的統計算出應該是幾個，寫完以後不同只提醒；投注紀錄後面三欄不算金額，也不比顯示的內容。
"""
import copy
import itertools
import os
import re
from typing import NamedTuple

import book_tabs
import common
import config
import money
import runs
import sheet_batch
import sheet_capture
import sheet_parse
from common import Refused, a1, norm
from sheet_batch import as_shown, quoted, texts

STATE = "layout.json"
# at 最後一次執行 layout 的時間；steps 上次列的步驟；read 列步驟時看的是哪一份擷取檔；columns 新增的欄（照哪一欄複製）；before 存了原本樣子的分頁；
# settled 複製來、已經核對過的分頁；tabs 各分頁的名稱與 gid；original 表單原有的分頁；accepted 測試人員說明過的不同；checked_at 核對過的時間
NEW_STATE = {"schema": 1, "at": None, "steps": [], "read": {}, "columns": {}, "before": [], "settled": [], "tabs": {}, "original": None, "accepted": [],
             "checked_at": None, "again": []}
PC, MOBILE = sheet_parse.PLATFORMS
FIRST = sheet_parse.FIRST_RESULT_COLUMN
VERDICTS = tuple(sheet_parse.VERDICT_LABELS.values())
RECORD_HEADS = ("測試時間", "測試帳號", "遊戲商", "遊戲名稱", "總投注額", "總輸贏", "進入時資產", "離開時資產", "資產正確性")  # 照這個順序相連；後面兩欄是輸贏與資產差異的公式
BUGLIST_HEADS = {"編號", "問題說明"}
COPY_NAME = re.compile("副本|^Copy of ")  # 試算表替複製來的分頁取的名稱
DAY = re.compile(r"(?:(\d{4})[/.-])?(\d{1,2})[/.-](\d{1,2})")


def alike(one, other):
    return norm(one).casefold() == norm(other).casefold()


def same_day(text, day):
    """表頭的測試時間（12/29、2026/12/29）是不是 day（2026-12-29）；沒寫年份的只看月日。"""
    found, (year, month, date) = DAY.match(text), day.split("-")
    return bool(found) and found[1] in (None, year) and (int(found[2]), int(found[3])) == (int(month), int(date))


def day_text(day, seen):
    """測試時間的寫法：分頁裡已經有只寫月日的就照它，其他寫成 2026/12/29。"""
    year, month, date = day.split("-")
    short = any(found and found[1] is None for found in map(DAY.fullmatch, seen))
    return f"{month}/{date}" if short else f"{year}/{month}/{date}"


# ---- 一站看到的表單 ----


class Tab(NamedTuple):
    key: str  # checklist-<類型>、cases-<遊戲商>、bets、buglist；重新讀取時，擷取檔用這個名稱加編號
    kind: str
    owner: str  # 類型或遊戲商；投注紀錄與 Buglist 是空字串
    title: str  # 新增時用的分頁名稱
    found: dict | None  # 現在表單裡的 {"name", "gid"}
    source: dict | None  # 測試前表單沒有這個分頁時，公版的 {"book_id", "gid", "name"}；name 不知道是 None

    @property
    def name(self):
        return self.found["name"] if self.found else self.title


def state_of(session):
    """fill/layout.json；還沒有就是空的。"""
    path = sheet_batch.file_of(session, STATE)
    return common.read_json(path) if os.path.exists(path) else copy.deepcopy(NEW_STATE)


def other_sites(session):
    return [site for site in runs.sites_of(session) if not common.same_path(site.session, session)]


def written(session, gid):
    """這一站在這個分頁寫過、也核對過的格子：{(列, 欄): 批次裡的那一格}。"""
    found = {}
    for n, record in sorted(sheet_batch.checked(session).items()):
        if record["gid"] == gid:
            found.update({(cell["row"], cell["col"]): cell for cell in sheet_batch.load(session, n)["cells"] if a1(cell["row"], cell["col"]) not in record["not_written"]})
    return found


def newest_captures(session):
    """{(試算表, 分頁的 gid；分頁清單是 None): (擷取檔名稱, 內容)}，同一個分頁取最後讀的。"""
    folder, found, problems = os.path.join(session, "lists", "raw"), [], []
    for name in filter(lambda name: name.endswith(".json"), os.listdir(folder)):
        path = os.path.join(folder, name)
        capture, wrong = sheet_capture.load_capture(path)
        problems += wrong
        if capture:
            found.append((capture["captured_at"], os.stat(path).st_mtime_ns, name.removesuffix(".json"), capture))
    if problems:
        raise Refused(*problems)
    return {(capture["book_id"], capture.get("gid")): (name, capture) for _, _, name, capture in sorted(found, key=lambda each: each[:3])}


class Form:
    """這次的設定與清單、表單有哪些分頁、每個分頁最後一次讀到的內容。建立時讀一次。"""

    def __init__(self, session, again=None):
        """again 是以前測這一站的資料夾（重測）；None 是照 fill/layout.json 記的。"""
        settings, self.lists, self.snapshot = (common.read_session(session, *path) for path in (("config.json",), ("lists", "tabs.json"), ("lists", "test-list.json")))
        info = common.read_session(session, "session.json")
        self.session, self.site, self.others = session, runs.site_of(session), other_sites(session)
        self.book_id, self.day, self.platform = info["book"]["id"], info["created_at"][:10], common.platform_of(session)
        self.template_id, self.template_cases, self.template_buglist = settings["template_book"]["id"], settings["template_cases"], settings["template_buglist"]
        self.captures, self.state, self.sampled = newest_captures(session), state_of(session), self.sampled_by(self.site)
        others = [state_of(site.session) for site in self.others]
        self.settled = {gid for state in (self.state, *others) for gid in state["settled"]}
        self.others_at = [state["at"] for state in others if state["at"]]
        self.again = self.state["again"] = self.state.get("again", []) if again is None else again

    def written(self, gid):
        """這一站在這個分頁寫過的格子。重測時加上以前寫過的，那些格子的 again 是那一次的日期；這次也寫過的，照這次的。"""
        day = lambda session: common.read_session(session, "session.json")["created_at"][:10]
        before = {spot: {**cell, "again": day(session)} for session in self.again for spot, cell in written(session, gid).items()}
        return {**before, **written(self.session, gid)}

    def sampled_by(self, site):
        """那一站只抽測寫著它站名的 case（例如「其他站抽測」）時，是哪幾項；其他情況是空的。還沒有計畫的站，看清單裡有沒有寫它的站名。"""
        cases, plan = self.snapshot["cases"], os.path.join(site.session, "plan.json")
        named = [case["id"] for case in cases["items"] if any(alike(text, site.label) for text in case["path"])] if cases else []
        only = common.read_json(plan)["only"] if os.path.exists(plan) else named
        return only if only and set(only) <= set(named) else []

    def read(self, book_id, gid):
        """最後讀的（擷取檔名稱, 內容）；沒有讀過是（None, None）。"""
        return self.captures.get((book_id, gid), (None, None))

    def names(self, type_name):
        """這個類型的遊戲商。"""
        return [provider["name"] for provider in self.lists["providers"] if provider["type"] == type_name]

    def tabs(self):
        """這次要用到的分頁。只抽測幾項 case 的站不用全檢表。"""
        index, lists = self.read(self.book_id, None)[1]["tabs"], self.lists
        from_book = lambda tab: tab and {"book_id": self.template_id, **tab}
        found = [Tab(f"checklist-{name}", "checklist", name, (choice["template"] or choice["book"])["name"], book_tabs.checklist_tab(index, name, "表單裡"),
                     None if choice["book"] else from_book(choice["template"])) for name, choice in lists["types"].items() if not self.sampled]
        owners, _ = book_tabs.assign_case_tabs(lists["providers"], index, self.template_cases["types"] if self.template_cases else [])
        case_source = self.template_cases and {"book_id": self.template_cases["book_id"], "gid": self.template_cases["gid"], "name": None}
        found += [Tab("cases-" + common.safe_name(name), "cases", name, f"{book_tabs.CASE_TAB}-{name}", owners.get(name), None if choice["book"] else case_source)
                  for name, choice in lists["cases"].items()]
        bug_source = self.template_buglist and {**self.template_buglist, "name": None}
        for key, title, matches, source in (("bets", "投注紀錄", book_tabs.is_bet_record, from_book(lists["bet_record"]["template"])), ("buglist", "Buglist", book_tabs.is_buglist, bug_source)):
            in_book, tab = lists["bet_record" if key == "bets" else key]["book"], book_tabs.first_tab(index, matches)
            if tab or in_book or source:  # 測試前兩邊都沒有的，之後測試人員自己加了也用
                found.append(Tab(key, key, "", title, tab, None if in_book else source))
        gone = [tab.title for tab in found if not tab.found and not tab.source]
        if gone:
            raise Refused(f"表單原有的分頁找不到了：{'、'.join(gone)}；可能被刪掉或改名，請測試人員改回來，再重新讀取分頁清單")
        return found


# ---- 各種分頁 ----


class Grid:
    """一個分頁。shown 是現在的文字，now 是改完以後的；put() 改一格，cells() 是真的要寫的。"""

    def __init__(self, capture):
        self.capture, self.shown = capture, texts(capture)
        self.now, self.puts, self.formulas = dict(self.shown), {}, []
        self.notes = []  # 要讓人知道、但是不用停下的事

    def get(self, row, col):
        return self.now.get((row, col), "")

    def put(self, row, col, value, about):
        self.now[(row, col)], self.puts[(row, col)] = as_shown(value), (value, about)

    def clear(self, col, rows):
        for row in rows:
            if self.get(row, col):
                self.put(row, col, "", "清空")

    def width(self):
        return max(col for _, col in (*self.shown, *self.now))

    def came_with(self, template):
        """公版帶過來的格子：跟公版同一格相同；公版那一列是隱藏的，看不到內容，也算。"""
        was, hidden = texts(template), set(template["hidden_rows"])
        return {(row, col) for (row, col), text in self.shown.items() if was.get((row, col)) == text or row in hidden}

    def cells(self):
        return [{"row": row, "col": col, "value": value, "about": about, **({"was": self.shown[(row, col)]} if (row, col) in self.shown else {})}
                for (row, col), (value, about) in sorted(self.puts.items()) if as_shown(value) != self.shown.get((row, col), "")]

    def recomputed(self):
        """寫完以後會跟著變的公式格（sheet_batch.new 的 recomputed）。"""
        return self.formulas


class Checklist(Grid):
    """全檢表分頁。mine 是這一站在這個分頁寫過的格子（Form.written()）：用來認出這一站已經寫過結果的欄。platform 是這次測的平台。"""

    def __init__(self, capture, type_name, where, mine=None, platform=PC):
        super().__init__(capture)
        parsed, problems = sheet_parse.parse_checklist(capture, type_name)
        if problems:
            raise Refused(*(f"「{where}」分頁：{problem}" for problem in problems))
        self.mine = mine or {}
        self.where, self.platform, self.parsed, self.heads, self.stats = where, platform, parsed, parsed["header_rows"], parsed["stats"]["rows"]
        self.items = [item["row"] for item in parsed["items"]]
        self.rows = [*self.heads.values(), *(item["row"] for item in parsed["prechecks"]), *self.items]
        results = set(self.rows[len(self.heads):])
        self.mine_cols = {col for (row, col), cell in self.mine.items() if row in results and cell["value"]}  # 這一站寫過結果的欄
        if capture["source"] == "csv":  # csv 裡合併的表頭只有第一格有字
            for column in parsed["columns"]:
                for key in ("site", "date", "provider"):
                    self.now.setdefault((self.heads[key], column["col"]), column[key])

    def head(self, col):
        return {key: self.get(row, col) for key, row in self.heads.items()}

    def has_results(self, col):
        return any(self.get(row, col) for row in self.rows[len(self.heads):])

    def own(self, site, provider, platform, day):
        """這一站這間遊戲商的欄位是第幾欄；沒有是 None。

        這次測的平台，測試時間跟這次開始的日期不同的欄，下面還沒有結果、或結果是這一站寫的：沒有時間相符的欄可以用時照用，不停下，在 notes 提醒時間不同。
        時間不同、下面有別人寫的結果的，是以前測的，不用。
        """
        found, other_day = [], []
        for col in range(FIRST, self.width() + 1):
            head = self.head(col)
            if not (alike(head["provider"], provider) and alike(head["platform"], platform) and (not head["site"] or alike(head["site"], site))):
                continue
            if not head["date"] or same_day(head["date"], day):
                found.append(col)
            elif platform == self.platform and (col in self.mine_cols or not self.has_results(col)):
                other_day.append(col)
        used = not found and len(other_day) == 1
        for col in other_day if found or used else ():
            doing = "這次的結果寫在這一欄；時間不對的話，請測試人員改" if used else f"這次寫在 {a1(1, found[0])[:-1]} 欄，沒有用這一欄"
            note = f"「{self.where}」{a1(self.heads['date'], col)} 的測試時間是「{self.get(self.heads['date'], col)}」，跟這次開始的日期 {day.replace('-', '/')} 不同：{doing}"
            if note not in self.notes:
                self.notes.append(note)
        found = found or other_day
        if len(found) > 1:
            raise Refused(f"「{self.where}」的 {'、'.join(a1(1, col)[:-1] for col in found)} 欄都是 {site} {provider} {platform}，看不出要寫在哪一欄；請測試人員刪掉多的，再重新讀取分頁")
        return found[0] if found else None

    def day_of(self, day):
        """測試時間照這個分頁的寫法。"""
        return day_text(day, [self.get(self.heads["date"], col) for col in range(FIRST, self.width() + 1)])

    def renew_day(self, provider, day):
        """重測：這間遊戲商、這個平台、以前那一次寫過的欄，測試時間是那一天的，換成這次的。是別的日期就不動。"""
        for col in range(FIRST, self.width() + 1):
            head = self.head(col)
            days = {cell["again"] for spot, cell in self.mine.items() if spot[1] == col and cell.get("again")}
            if any(same_day(head["date"], each) for each in days) and alike(head["provider"], provider) and alike(head["platform"], self.platform) and not same_day(head["date"], day):
                self.put(self.heads["date"], col, self.day_of(day), "表頭 測試時間")

    def put_head(self, col, site, day, provider, platform):
        """表頭空白的格子寫上這一站的；已經有字的不動。"""
        date = self.day_of(day)
        for key, value in (("site", site), ("date", date), ("provider", provider), ("platform", platform)):
            if not self.get(self.heads[key], col):
                self.put(self.heads[key], col, value, f"表頭 {provider} {platform}")

    def ready(self):
        """有格式、還沒有人用的欄：表頭與結果都是空白，但有統計的數字，或這次清掉了內容。"""
        formatted = lambda col: any(self.shown.get((row, col)) for row in (*self.rows, *self.stats.values()))
        return [col for col in range(FIRST, self.width() + 1) if formatted(col) and not any(self.get(row, col) for row in self.rows)]

    def count(self, cells, label, col):
        values = [cells.get((row, col), "") for row in self.items]
        return values.count(label) if label in VERDICTS else sum(value in VERDICTS for value in values)  # 不是四種結果的是「已測試」

    def recomputed(self):
        """有改到結果的欄，統計應該變成多少：現在的數字加上這次增減的。統計是空白的欄沒有公式，不算。"""
        changed = sorted({col for row, col in self.puts if row in self.items and self.get(row, col) != self.shown.get((row, col), "")})
        found = []
        for col, (label, row) in itertools.product(changed, self.stats.items()):
            now = money.amount(self.shown.get((row, col)))
            if now is not None:
                value = now + self.count(self.now, label, col) - self.count(self.shown, label, col)
                found.append({"row": row, "col": col, "value": money.text_of(value), "about": f"統計 {label}", "remind": True})  # 寫完以後不同只提醒
        return found


class CaseTab(Grid):
    """test case 分頁。columns 是清單存檔記的，各種欄位在第幾欄。"""

    def __init__(self, capture, columns, where):
        super().__init__(capture)
        self.where, self.top, self.rows, self.columns = where, capture["nums"][0], capture["nums"], columns
        moved = [label for label, key in sheet_parse.CASE_COLUMNS.items() if columns[key] and self.get(self.top, columns[key]) not in (label, "")]
        if moved:
            raise Refused(f"「{where}」分頁的欄位跟這次的清單不同：{'、'.join(moved)} 不在原本那一欄；請測試人員把表單改回來，再重新讀取分頁")

    def labels(self):
        """{第幾欄: 站點名稱}：預期結果右邊，不是固定欄位的。"""
        found = {col: self.get(self.top, col) for col in range(self.columns["expected"] + 1, self.width() + 1)}
        return {col: text for col, text in found.items() if text and text not in sheet_parse.CASE_COLUMNS}

    def own(self, site):
        found = [col for col, text in self.labels().items() if alike(text, site)]
        if len(found) > 1:
            raise Refused(f"「{self.where}」有 {len(found)} 欄的表頭都是「{site}」，看不出要寫在哪一欄；請測試人員把其中一欄改名，再重新讀取分頁")
        return found[0] if found else None

    def replace_name(self, name, provider, spots):
        """spots 裡寫的公版遊戲商名稱換成這間的。"""
        for row, line in zip(self.capture["nums"], self.capture["rows"]):
            for col, raw in enumerate(line, 1):
                text, times = sheet_parse.canonicalise(raw, [name])
                if any(times.values()) and (row, col) in spots and self.get(row, col):
                    value = common.fill_name(text, provider)
                    self.put(row, col, "\n".join(filter(None, map(norm, value.split("\n")))), "遊戲商名稱")


def record_columns(capture, where):
    """投注紀錄分頁的（表頭第幾列, {表頭: 第幾欄}）。只寫了幾欄表頭的表單，寫了的位置都對得上時，空白的照固定的順序認。"""
    shown = texts(capture)
    for top in capture["nums"]:
        heads = {text: col for (row, col), text in shown.items() if row == top and text in RECORD_HEADS}
        if len(heads) == len(RECORD_HEADS):
            return top, heads
        first = {col - RECORD_HEADS.index(text) for text, col in heads.items()}
        if len(heads) >= 3 and len(first) == 1:
            cols = {text: min(first) + nth for nth, text in enumerate(RECORD_HEADS)}
            if min(first) > 0 and all(shown.get((top, col), text) == text for text, col in cols.items()):
                return top, cols
    raise Refused(f"「{where}」分頁找不到表頭：要有一列依序寫 {'、'.join(RECORD_HEADS)}；請測試人員補上表頭，再重新讀取分頁")


def record_formulas(shown, row, cols):
    """投注紀錄一列後面的三格公式（資產正確性、輸贏、資產差異）：資料寫進去以後會跟著重算，只登記是哪幾格，value 是 None。

    程式不算金額，所以不知道它們應該顯示什麼，核對時也不比；顯示「派彩錯誤」時由 AI 重新讀分頁以後自己看。沒有公式（現在空白）的不算。
    """
    first = cols[RECORD_HEADS[-1]]
    return [{"row": row, "col": col, "value": None, "about": "公式"} for col in range(first, first + 3) if shown.get((row, col))]


# ---- 還要做什麼 ----


def new_name(session, key):
    """重新讀取一個分頁時，擷取檔的名稱：用過的就加編號，不蓋掉之前的。"""
    taken = lambda name: os.path.exists(os.path.join(session, "lists", "raw", name + ".json"))
    return next(name for n in itertools.count(1) if not taken(name := key if n == 1 else f"{key}-{n}"))


def tab_url(book_id, gid):
    return f"{config.SHEETS}{book_id}/edit?gid={gid}#gid={gid}"


class Layout:
    """比對表單現在的樣子，算出還要做什麼。to_read 是還要讀的分頁：有步驟時，做完步驟再讀；gid 是 None 的是分頁清單，或剛新增、還不知道 gid 的分頁。"""

    def __init__(self, form):
        self.form, self.state, self.tabs = form, form.state, form.tabs()
        self.to_read, self.steps, self.writes, self.waiting, self.changed, self.notes = [], [], [], [], [], []
        self.read, self.baselines, self.changed_tabs, self.columns = {}, {}, {}, dict(form.state["columns"])
        self.unchecked = {batch["gid"]: batch["n"] for batch in sheet_batch.unchecked(form.session)}
        self.original = form.state["original"] or book_tabs.read_index(form.session, "index-book", form.book_id)["tabs"]
        name, index = form.read(form.book_id, None)
        now = {tab["gid"]: tab["name"] for tab in index["tabs"]}
        self.changed += [f"表單原有的「{tab['name']}」分頁，" + (f"現在叫「{now[tab['gid']]}」" if tab["gid"] in now else "現在不見了")
                         for tab in self.original if now.get(tab["gid"]) != tab["name"]]
        missing = [tab for tab in self.tabs if not tab.found]
        if missing:
            self.ask("index-book", form.book_id, None, "分頁清單")
        if missing and self.is_new("", name, index):
            self.read[""] = [name, index["captured_at"]]
            self.create(missing, index["tabs"])
        for tab in self.tabs:
            if tab.found:
                self.look(tab)

    def is_new(self, key, name, capture):
        """能不能照這一份列步驟、寫格子：30 分鐘內讀的，不是上次列步驟時看的那一份（步驟可能已經做了），也不是別站補分頁以前讀的。"""
        fresh = sheet_batch.minutes_since(capture["captured_at"]) < sheet_batch.FRESH_MINUTES
        return fresh and self.state["read"].get(key) != [name, capture["captured_at"]] and all(capture["captured_at"] > at for at in self.form.others_at)

    def ask(self, key, book_id, gid, title):
        """要讀這個分頁。"""
        self.to_read.append({"name": new_name(self.form.session, key), "book_id": book_id, "gid": gid, "tab": title})

    def ask_template(self, tab):
        """公版的投注紀錄與 Buglist 沒有讀過：要跟複製來的比對。"""
        if self.form.read(tab.source["book_id"], tab.source["gid"])[1] is None:
            self.ask("template-" + tab.key, tab.source["book_id"], tab.source["gid"], f"公版的{tab.title}")

    def create(self, missing, index):
        """表單沒有的分頁：從公版複製；已經複製進來、還沒改名的，只要改名。"""
        known = {tab["gid"] for tab in (*self.original, *(tab.found for tab in self.tabs if tab.found))}
        copies = [tab["name"] for tab in index if tab["gid"] not in known and COPY_NAME.search(tab["name"])]
        names = {tab.key: tab.source["name"] or ("Buglist" if tab.kind == "buglist" else "") for tab in missing}  # 副本的名稱裡有原本的名稱；test case 公版的名稱不知道
        for tab in missing:
            source, others = names[tab.key], list(filter(None, names.values()))
            name = next((name for name in copies if (source in name if source else not any(other in name for other in others))), None)
            if name:
                copies.remove(name)
                self.steps.append({"step": "rename_tab", "tab": name, "to": tab.title,
                                   "text": f"把剛複製進來的「{name}」分頁改名成「{tab.title}」；它不是從公版的這個分頁複製來的，就先不要動，告訴測試人員"})
            else:
                which = f"「{source}」" if source else " test case "
                self.steps.append({"step": "copy_tab", **tab.source, "to": tab.title,
                                   "text": f"把公版的{which}分頁（{tab_url(tab.source['book_id'], tab.source['gid'])}）複製到這本表單，再把最後面多出來的副本改名成「{tab.title}」"})
                template = self.form.read(tab.source["book_id"], tab.source["gid"])[1]
                if tab.kind in ("checklist", "cases"):  # 清單就是讀公版的這個分頁，先列出複製進來以後要新增的欄
                    _, steps, columns = self.fit(tab, template, template)
                    self.steps, self.columns[tab.key] = self.steps + steps, columns
            self.ask(tab.key, self.form.book_id, None, tab.title)
            self.ask_template(tab)

    def look(self, tab):
        """表單有的分頁：還缺什麼、跟應該的樣子有沒有不同。"""
        form, gid = self.form, tab.found["gid"]
        copied = tab.source is not None and gid not in form.settled  # 從公版複製來、還沒核對過的
        if gid in self.unchecked:
            self.waiting.append(self.unchecked[gid])
        if gid in self.unchecked or not (copied or tab.kind in ("checklist", "cases")):  # 原有的投注紀錄與 Buglist 沒有要補的
            return
        name, capture = form.read(form.book_id, gid)
        template = form.read(tab.source["book_id"], tab.source["gid"])[1] if copied else None
        if copied:
            self.ask_template(tab)
        if capture is None:
            self.ask(tab.key, form.book_id, gid, tab.name)
        if capture is None or (copied and template is None):
            return
        if copied:
            refuse_unless_comparable(tab, capture, template)
        grid, steps, columns = self.fit(tab, capture, template)
        cells = grid.cells()
        if (steps or cells) and not self.is_new(tab.key, name, capture):
            self.ask(tab.key, form.book_id, gid, tab.name)
            return
        self.columns[tab.key] = columns
        if tab.key in self.state["before"]:
            before = common.read_json(before_file(form.session, tab))
        elif copied or steps or cells:
            before = self.baselines[tab.key] = template or capture
        else:
            return
        differences = self.differences(tab, capture, before, grid, bool(steps or cells))
        if differences:
            self.changed += differences
            self.changed_tabs[tab.key] = capture
        if steps:
            self.steps, self.read[tab.key] = self.steps + steps, [name, capture["captured_at"]]
            self.ask(tab.key, form.book_id, gid, tab.name)
        elif cells:
            self.writes.append({"purpose": f"補分頁與欄位：{tab.name}", "gid": gid, "tab": tab.name, "before": name, "cells": cells,
                                "recomputed": grid.recomputed()})

    def differences(self, tab, capture, before, grid, unfinished):
        """現在的樣子跟應該的不同在哪裡。應該的樣子是原本的，加上每一站核對過的批次。

        新增的欄，補好以前不比；補好以後，結果那幾列要是空白。表頭對了才認得出是這一站的，統計是公式，這兩種不用比。
        批次裡登記成公式的格子（沒有給內容，或不同只提醒的）會跟著重算，不知道應該顯示什麼，也不比。
        有一邊是隱藏的列不能比，寫在 notes；沒有比的公式格也寫在 notes。
        """
        want, now, hidden = texts(before), grid.shown, {*before["hidden_rows"], *capture["hidden_rows"]}
        if hidden:
            self.notes.append(f"「{tab.name}」第 {'、'.join(map(str, sorted(hidden)))} 列，現在或之前讀的時候是隱藏的，沒有比對")
        formulas = set()
        for site in runs.sites_of(self.form.session):
            for record in sheet_batch.checked(site.session).values():
                if record["gid"] == capture["gid"] and before["captured_at"] <= record["read_at"] <= capture["captured_at"]:
                    batch = sheet_batch.load(site.session, record["batch"])
                    lost = set(record["not_written"])  # 說過不寫的批次、沒有寫進去的格子：應該的樣子還是原本的
                    kept = [cell for cell in batch["cells"] if a1(cell["row"], cell["col"]) not in lost]
                    for cell in (*kept, *(batch["recomputed"] if kept else ())):
                        spot, loose = (cell["row"], cell["col"]), sheet_batch.is_formula(cell) or sheet_batch.only_reminds(cell)
                        (formulas.add if loose else formulas.discard)(spot)
                        if not loose:
                            want[spot] = as_shown(cell["value"])
        if formulas:
            spots = sorted(formulas)
            listed = "、".join(a1(*spot) for spot in spots[:sheet_batch.MOST_LISTED]) + (f" 等 {len(spots)} 格" if len(spots) > sheet_batch.MOST_LISTED else "")
            self.notes.append(f"「{tab.name}」的公式格 {listed}：會跟著重算，沒有比對顯示的內容")
        added = {column["col"] for column in self.columns[tab.key]}
        not_results = {*grid.heads.values(), *grid.stats.values()} if tab.kind == "checklist" else {grid.top} if tab.kind == "cases" else ()
        differ = [(row, col) for row, col in sorted(want.keys() | now.keys()) if not sheet_batch.same(want.get((row, col), ""), now.get((row, col), ""))
                  and row not in hidden and (row, col) not in formulas and not (col in added and (unfinished or row in not_results))]
        lines = [f"「{tab.name}」{a1(*spot)}：應該是{quoted(want.get(spot))}，現在是{quoted(now.get(spot))}" for spot in differ[:sheet_batch.MOST_LISTED]]
        return lines + ([f"「{tab.name}」還有 {len(differ) - len(lines)} 格不同，沒有列出"] if len(differ) > len(lines) else [])

    # ---- 各種分頁要改什麼：（改完的 Grid, 新增欄位的步驟, 新增的欄） ----

    def fit(self, tab, capture, template):
        return {"checklist": self.fit_checklist, "cases": self.fit_cases, "bets": self.fit_bets, "buglist": self.fit_buglist}[tab.kind](tab, capture, template)

    def fit_checklist(self, tab, capture, template):
        form, label, day = self.form, self.form.site.label, self.form.day
        grid = Checklist(capture, tab.owner, tab.name, form.written(tab.found["gid"]) if tab.found else None, form.platform)
        self.clear_copies(tab, grid)
        for row, col in grid.came_with(template) if template else ():
            if col >= FIRST and row in grid.rows:
                grid.put(row, col, "", "公版帶過來的內容")
        needs = []
        for name in form.names(tab.owner):
            grid.renew_day(name, day)
            col = grid.own(label, name, form.platform, day)
            if col:
                grid.put_head(col, label, day, name, form.platform)
            else:
                needs += [(name, form.platform)] if form.platform == MOBILE or grid.own(label, name, MOBILE, day) else [(name, PC), (name, MOBILE)]
        self.notes += [note for note in grid.notes if note not in self.notes]

        def like(need):
            """照哪一欄複製：同一個平台最右邊的；沒有就是最右邊的結果欄。"""
            platforms = {col: grid.head(col)["platform"].upper() for col in range(FIRST, grid.width() + 1)}
            same = [col for col, platform in platforms.items() if platform == need[1]] or [col for col, platform in platforms.items() if platform]
            if not same:
                raise Refused(f"「{tab.name}」分頁沒有可以照著複製的結果欄，沒辦法新增 {need[0]} 的欄位；請測試人員先加一欄，寫上測試平台 PC，再重新讀取分頁")
            return max(same)

        return grid, *self.place(tab, grid, needs, grid.ready(), like, lambda col, need: grid.put_head(col, label, day, *need))

    def fit_cases(self, tab, capture, template):
        form, label = self.form, self.form.site.label
        grid = CaseTab(capture, form.snapshot["cases"]["sources"][tab.owner]["columns"], tab.name)
        self.clear_copies(tab, grid)
        if template:
            self.clean_cases(tab, grid, CaseTab(template, grid.columns, tab.name), grid.came_with(template))
        needs = [] if form.sampled or grid.own(label) else [(label,)]
        ready = [] if grid.labels() else [grid.width() + 1]  # 一個站點欄都沒有，沒有格式可以複製，直接寫表頭
        return grid, *self.place(tab, grid, needs, ready, lambda need: max(grid.labels()), lambda col, need: grid.put(grid.top, col, need[0], "表頭 站點"))

    def clean_cases(self, tab, grid, template, came):
        """從公版複製來的 test case：清掉結果與未通過那幾列的備註，換掉遊戲商名稱，站點欄改成這次的各站。"""
        labels, note = template.labels(), grid.columns["note"]
        failed = {row for (row, col), text in template.shown.items() if col in labels and text.upper() == "FAIL"}
        for row, col in came:
            if row != grid.top and (col in labels or (col == note and row in failed)):
                grid.put(row, col, "", "公版帶過來的內容")
        name = self.form.template_cases["name"]
        if name and not alike(name, tab.owner):
            grid.replace_name(name, tab.owner, came)
            others = [found["text"] for found in self.form.snapshot["cases"]["sources"][tab.owner]["near_misses"]]
            if others:
                self.notes.append(f"「{tab.name}」裡公版遊戲商名稱的其他寫法不會換，請測試人員看過：{'、'.join(dict.fromkeys(others))}")
        sites = [site.label for site in runs.sites_of(self.form.session) if not self.form.sampled_by(site)]
        free = [col for col, text in labels.items() if (grid.top, col) in came and not any(alike(text, site) for site in sites)]
        for col, site in zip(free, [site for site in sites if not grid.own(site)]):
            grid.put(grid.top, col, site, "表頭 站點")

    def fit_bets(self, tab, capture, template):
        grid = Grid(capture)
        if template:
            top, cols = record_columns(capture, tab.name)
            data = [cols[text] for text in RECORD_HEADS[:-1]]
            for row, col in grid.came_with(template):
                if row > top and col in data:
                    grid.put(row, col, "", "公版帶過來的紀錄")
            grid.formulas = [cell for row in sorted({row for row, _ in grid.puts}) for cell in record_formulas(grid.shown, row, cols)]
        return grid, [], []

    def fit_buglist(self, tab, capture, template):
        grid = Grid(capture)
        if template:
            top = next((row for row in capture["nums"] if BUGLIST_HEADS <= {text for (each, _), text in grid.shown.items() if each == row}), None)
            if top is None:
                raise Refused(f"「{tab.name}」分頁找不到表頭（有一列要寫 {'、'.join(sorted(BUGLIST_HEADS))}），分不出哪些是公版的紀錄；請測試人員看是不是複製錯分頁")
            for row, col in grid.came_with(template):
                if row > top:
                    grid.put(row, col, "", "公版帶過來的紀錄")
        return grid, [], []

    def pasted(self, tab, grid):
        """照步驟新增、已經有內容的欄。還是空白的是還沒貼，步驟重新列。"""
        filled = {col for _, col in grid.shown}
        return [each for each in self.state["columns"].get(tab.key, []) if each["col"] in filled]

    def unlike_source(self, tab, grid, column):
        """照步驟貼上的欄，跟複製來源不同的第一格在第幾列；沒有是 None。貼上以後已經清空的，或複製以後別人才在來源那一欄寫字的，不算不同；統計的公式要一起貼過來。"""
        here, source = (lambda row: grid.shown.get((row, column["col"]))), (lambda row: grid.shown.get((row, column["from"])))
        was = texts(common.read_json(before_file(self.form.session, tab))) if tab.key in self.state["before"] else {}
        wrong = [row for row in grid.rows if here(row) not in (None, source(row), was.get((row, column["from"])))]
        wrong += [row for row in (grid.stats.values() if tab.kind == "checklist" else ()) if source(row) and not here(row)]
        return wrong[0] if wrong else None

    def clear_copies(self, tab, grid):
        """剛貼上、還跟複製來源相同的欄，內容全部不要。"""
        for each in self.pasted(tab, grid):
            if self.unlike_source(tab, grid, each) is None:
                grid.clear(each["col"], grid.rows)

    def place(self, tab, grid, needs, ready, like, put_head):
        """needs 的每一個（表頭要寫的）各給一欄，回傳（步驟, 新增的欄）。依序用照步驟複製好的、有格式的空欄；都沒有就列出複製的步驟。"""
        columns, to_copy = self.pasted(tab, grid), []
        copied = {tuple(each["for"]): each for each in columns}
        ready = [col for col in ready if col not in {each["col"] for each in columns}]
        for need in needs:
            if need in copied:
                col, source, wrong = copied[need]["col"], copied[need]["from"], self.unlike_source(tab, grid, copied[need])
                if wrong:
                    raise Refused(f"「{tab.name}」{a1(wrong, col)} 是{quoted(grid.shown.get((wrong, col)))}，跟複製來源 {a1(wrong, source)} 的{quoted(grid.shown.get((wrong, source)))}不同，"
                                  "不像剛複製的欄；在試算表復原，重新複製一次，再重新讀取分頁")
            elif ready:
                col = ready.pop(0)
            else:
                to_copy.append(need)
                continue
            put_head(col, need)
        first, groups = grid.width() + 1, []
        for nth, need in enumerate(to_copy):
            column = {"for": list(need), "col": first + nth, "from": like(need)}
            if groups and column["from"] == groups[-1][-1]["from"] + 1:
                groups[-1].append(column)  # 相鄰的一起複製，合併的表頭才會一起過來
            else:
                groups.append([column])
        bottom = max(row for row, _ in grid.shown)
        steps = [{"step": "add_column", "tab": tab.name, "copy": f"{a1(1, group[0]['from'])}:{a1(bottom, group[-1]['from'])}", "paste": a1(1, group[0]["col"]),
                  "for": [" ".join(column["for"]) for column in group]} for group in groups]
        for step in steps:
            step["text"] = f"「{step['tab']}」分頁新增 {'、'.join(step['for'])} 的欄位：選 {step['copy']} 複製，貼在 {step['paste']}；內容先不用清"
        return steps, columns + [column for group in groups for column in group]


def before_file(session, tab):
    """這個分頁原本的樣子存在哪裡：剛複製來的是公版的內容，其他的是改之前讀的。"""
    return sheet_batch.file_of(session, f"layout-before-{tab.key}.json")


def refuse_unless_comparable(tab, capture, template):
    """複製來的分頁要整張看得到，而且跟公版是用同一種方式讀的。"""
    if capture["hidden_rows"]:
        raise Refused(f"從公版複製來的「{tab.name}」分頁，第 {'、'.join(map(str, capture['hidden_rows']))} 列是隱藏的，看不到是不是還留著公版的內容；"
                      "這是剛複製進來的分頁，可以直接清除篩選、取消隱藏，再重新讀取分頁")
    if capture["source"] != template["source"]:
        raise Refused(f"「{tab.name}」分頁與公版，一個{sheet_batch.SOURCES[capture['source']]}，一個{sheet_batch.SOURCES[template['source']]}；"
                      "合併的儲存格讀起來不同，不能比對，要用同一種方式重新讀取")
