#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""bug_rules.py — 登記 Bug 的規則：哪些問題確定、說明怎麼寫、寫在 Buglist 的哪幾格。只讀，不寫檔；不是命令列程式，由 bug_records.py 與 bugs.py 使用。

  - SiteResults：一站看到哪些未通過，各是確定的，還是為什麼還不能確定。
  - bet_lines()：注單號、局號、帳號與日期那幾行。內容是 AI 看畫面抄的，這裡只排版，不查任何紀錄。
  - Buglist：Buglist 分頁的欄位、編號、空白列，以及跟新的說明很像的 Bug。

確定的：同一個對象（一款遊戲、一個入口或整間）未通過兩次以上、需要複查的都複查同意（states.target_state 算成未通過），或測試人員裁決未通過；
同一項在兩個以上的對象各看到一次、都複查同意的，也算重現過。測試人員裁決不是未通過的不列。
測試人員說不用再複查（audit.py off）以後，沒有複查過的不算確定，請他決定要不要登記；複查過而且同意的照舊。
不影響結果的遊戲與入口（替補、第二個會員的）看到的問題一樣算。只由 case 判定的項目，問題列在那個 case，不重複列。
"""
import difflib
import functools
import os
import re

import common
import plan_approve
import status
from checks_validate import CHECKS
from common import Refused, norm
from states import OPEN, REASON_LABELS, STATE_LABELS, review_of
from targets import NO_TARGET, WHOLE_PROVIDER, target_name

ONCE, UNAUDITED = "once", "unaudited"
UNREVIEWED = "unreviewed"  # 測試人員說不用再複查（audit.py off），沒有複查過：要他決定，所以不在 TO_DO
# 還要再測、再複查，或複查看到的不同、要 AI 自己重看截圖用 corrects 更正的；都不用問測試人員
TO_DO = (ONCE, UNAUDITED, "auditor_disagrees")
WHY = {**REASON_LABELS, ONCE: "只看到一次，要再測一次", UNAUDITED: "還沒複查", UNREVIEWED: "測試人員說不用再複查，這裡沒有複查過", "excluded": "看到以後，測試人員指定不測", "finding": "不屬於任何項目"}

ALIKE = 0.6  # 兩段說明的相似度到這個數字，就當成可能是同一個問題
MANY_GAMES = 5  # 遊戲比這個數目多時，名稱放在說明的最後一行：排在前面會看不到問題是什麼
GAMES_LINE = "有這個問題的遊戲"
ADDED_LINE = re.compile(f"注單號[:：]|局號 |下注帳號 |{GAMES_LINE}")  # 說明裡由程式加上的那幾行

COLUMNS = {"no": "編號", "date": "日期", "site": "站點", "device": "裝置", "type": "類型", "provider": "遊戲商", "text": "問題說明",
           "images": "圖片/影片", "repeat": "測試站複現"}
REQUIRED = ("no", "text")


def on_phone(entry):
    """計畫寫這一項要用手機版的畫面看（needs 有 mobile）：電腦版那一次看到的，裝置也是手機。"""
    return "mobile" in entry["needs"]


def about_betting(entry):
    """計畫裡的這一項要下注才測得到：說明裡通常要有帳號、注單號、日期，沒有寫時 bugs.py 會提醒。"""
    return "bet" in entry["needs"]


# ---- 一站看到的未通過 ----


class SiteResults:
    """一站目前的結果。計畫還沒確認、檔案讀不出來時，problem 說明原因，這一站當成什麼都還沒看到。"""

    def __init__(self, site):
        self.label, self.session, self.data, self.found, self.problem = site.label, site.session, None, {}, None
        if not os.path.isfile(os.path.join(site.session, "plan.json")):
            self.problem = "還沒有計畫"
            return
        try:
            self.data = status.Data(site.session)
            broken = [f"{line['log']} 第 {line['line']} 行" for line in self.data.checks["bad_lines"]]
            if self.data.approval:
                self.problem = "；".join(plan_approve.LABELS[code] for code in self.data.approval)
            elif broken:
                self.problem = f"{'、'.join(broken)}讀不出來；測試人員同意後，用 checks_append.py void-line 作廢"
            else:
                self.found = status.build_from(self.data)["providers"]
        except status.UNREADABLE as e:
            self.problem = f"檔案讀不出來（{type(e).__name__}：{e}）"

    def items(self, provider):
        """{項目: 現在的狀態}，全檢表的項目與 case。"""
        found = self.found.get(provider, {"checklist": {}, "cases": {}})
        return {**found["checklist"], **found["cases"]}

    def failures(self, provider):
        """看到未通過的每一項：{項目: [每個對象一筆]}。why 是還不能確定的原因，確定的是 None。"""
        rows, found = {}, {}
        for row in self.data.checks["rows"] if provider in self.found else []:
            if row["key"][1] == provider:
                rows.setdefault(row["key"][0], {}).setdefault(target_name(*row["key"][2:]), []).append(row)
        for item_id, item in self.items(provider).items():
            seen = rows.get(item_id, {})
            failing = {name: kept for name, each in seen.items() if (kept := [row for row in each if row["valid"] and row["verdict"] == "fail"])}
            why = self.why_not_certain(provider, item_id, item, seen, failing)
            if why:
                found[item_id] = [self.about(provider, item_id, name, failing.get(name) or seen.get(name, []), code) for name, code in why.items()]
        return found

    def why_not_certain(self, provider, item_id, item, seen, failing):
        """{對象: 還不能確定的原因，確定的是 None}。seen、failing 是各對象的結果列與其中未通過的。"""
        if item["state"] == "excluded":
            return dict.fromkeys(failing, "excluded")
        ruling = self.ruling(provider, item_id)
        if ruling and item["state"] == "pending_human":  # 裁決以後情況又變了，要重新確認
            return dict.fromkeys(failing, item["reason"])
        if ruling:
            return dict.fromkeys(failing or seen or [WHOLE_PROVIDER]) if ruling["verdict"] == "fail" else {}
        others = {**self.found[provider]["other_games"], **self.found[provider]["other_entrances"]}
        targets = {**{name: items[item_id] for name, items in others.items() if item_id in items}, **item["targets"]}
        why = {}
        for name, target in targets.items():
            if target["state"] == "fail":
                why[name] = None
            elif name in failing and target["state"] in OPEN:
                once = target["reason"] == "fail_not_reproduced"
                why[name] = self.why_once(failing[name][0]) if once else target["reason"] or target["state"]
        reproduced = [name for name, code in why.items() if code in (None, ONCE)]
        # 不用再複查以後，沒複查過的照 AI 寫的算結果，但不直接算確定：本來會確定的（兩次以上，或兩個對象各一次）改成請測試人員決定
        unreviewed = [name for name in reproduced if targets[name]["reason"] != "ruled" and self.has_unreviewed(failing.get(name, []))]
        agreed = [name for name in reproduced if name not in unreviewed]
        why = {**why, **dict.fromkeys(agreed)} if len(agreed) > 1 else why
        return {**why, **{name: UNREVIEWED for name in unreviewed if why[name] is None or len(reproduced) > 1}}

    def has_unreviewed(self, rows):
        """有附截圖、卻沒有複查過的結果列（照常要複查時，這樣的對象是待複查，不會走到確定）。"""
        return any(row["evidence"] and review_of(row, self.data.audits) is None for row in rows)

    def ruling(self, provider, item_id):
        """對整項最新的裁決；沒有就是 None。"""
        found = [ruling for ruling in self.data.checks["rulings"]
                 if (ruling["provider"], ruling["item_id"], ruling["target"]) == (provider, item_id, NO_TARGET)]
        return max(found, key=lambda ruling: ruling["seq"], default=None)

    def why_once(self, row):
        """只看到一次的那一筆，還差什麼。"""
        review = review_of(row, self.data.audits)
        return "auditor_disagrees" if review == "disagree" else UNAUDITED if row["needs_audit"] and review is None else ONCE

    @functools.cached_property
    def records(self):
        return {record["seq"]: record for record in common.read_jsonl(os.path.join(self.session, CHECKS))[0] if record["type"] == "row"}

    def about(self, provider, item_id, name, rows, code):
        """在一個對象上看到什麼。"""
        from summary import observed_text  # 不放在檔頭：報告也要列出 Bug，互相匯入會失敗

        item, texts = self.data.index[item_id], [observed_text(self.records[row["seq"]]) for row in rows]
        ruling = self.ruling(provider, item_id)
        text = "；".join(dict.fromkeys(texts)) or (f"測試人員裁決未通過「{ruling['quote']}」" if ruling else "")
        return {"site": self.label, "target": name, "game": next((row["key"][2] for row in rows), None), "why": code, "text": text,
                "shots": [self.path(path) for row in rows for path in row["evidence"]],
                "label": common.fill_name(item["label"], provider), "item_hash": item["hash"], "about_betting": about_betting(self.data.entries[item_id]),
                "on_phone": on_phone(self.data.entries[item_id])}

    def finding(self, record):
        """不屬於任何項目的一個問題，寫成跟 about() 一樣的欄位；一律要測試人員決定。它不在計畫裡，看不出跟下注有沒有關係。"""
        return {"site": self.label, "target": record["game"] or WHOLE_PROVIDER, "game": record["game"], "why": "finding",
                "text": record["seen"], "shots": [self.path(path) for path in record["shots"]],
                "label": record["place"], "item_hash": None, "about_betting": False, "on_phone": False}

    def path(self, name):
        return common.absolute(os.path.join(self.session, name))

    def state_text(self, provider, item_id):
        """這一站在這一項測到哪裡。"""
        if self.problem:
            return self.problem
        item = self.items(provider).get(item_id)
        if not item:
            return "這一站不測這一項"
        labels = {**self.data.snapshot["verdict_labels"], **STATE_LABELS, "not_tested": "還沒測到這一項"}
        return labels[item["state"]]


# ---- 說明的文字 ----


def short_name(provider):
    """遊戲商名稱去掉最後的類型（甲電子 是 甲），截圖的檔名用。沒有寫類型、或去掉以後沒有字的，是原本的名稱。"""
    shorter = (provider.removesuffix(kind).strip() for kind in common.TYPES if provider.endswith(kind))
    return next(filter(None, shorter), provider)


def full_text(provider, games, text, lines, every=()):
    """問題說明的全部文字：第一行是遊戲商、遊戲、問題，下注類的後面接 bet_lines()。

    遊戲比 MANY_GAMES 多時，第一行不寫遊戲，改放在最後一行。every 是這間遊戲商要測的全部遊戲：全部都有這個問題時只寫幾款，不列名稱。
    """
    many = len(games) > MANY_GAMES
    named = f"：全部 {len(games)} 款" if every and set(every) <= set(games) else f"（{len(games)} 款）：{'、'.join(games)}"
    return "\n".join([" ".join(filter(None, (provider, "" if many else "、".join(games), text))), *lines, *([GAMES_LINE + named] if many else [])])


def bet_lines(bill_nos, round_nos, member, date):
    """說明裡下注的那幾行，只排版：內容是 AI 看畫面抄的，這裡不查紀錄、不檢查對不對。

    bill_nos、round_nos 是注單號與局號的清單（可以是空的），重複的只寫一次；member 是下注帳號，date 是日期（2026/12/29），沒有就是 None。
    有注單號時日期寫成「注單日期」，沒有（例如問題就是後台沒有這張注單）寫成「下注日期」。給了什麼就寫什麼，四個都沒有就是空的。
    """
    numbers, rounds = ("、".join(dict.fromkeys(values)) for values in (bill_nos, round_nos))
    who = [f"下注帳號 {member}"] if member else []
    when = [f"{'注單' if numbers else '下注'}日期 {date}"] if date else []
    return [*([f"注單號：{numbers}"] if numbers else []), *([f"局號 {rounds}"] if rounds else []), *(["，".join(who + when)] if who or when else [])]


def problem_only(text, names):
    """問題本身，用來比對是不是同一個：去掉程式加上的那幾行、遊戲商與遊戲的名稱（names）、標點。"""
    kept = " ".join(line for line in text.split("\n") if not ADDED_LINE.match(norm(line)))
    for name in sorted(names, key=len, reverse=True):
        kept = kept.replace(name, " ")
    return "".join(char for char in kept if char.isalnum())


def alike(one, other):
    """兩段 problem_only() 的文字很像。"""
    return difflib.SequenceMatcher(None, one, other, autojunk=False).ratio() >= ALIKE


# ---- Buglist 分頁 ----


def heading(text):
    """表頭的文字；空白、全形的斜線不同，算同一個。"""
    return "".join(norm(text).split()).replace("／", "/")


def sites_in(text):
    return [norm(part) for part in re.split("[/／、]", text)]


class Buglist:
    """Buglist 分頁現在的內容。列號從 1 起。表頭缺了必要的欄位就丟 Refused。"""

    def __init__(self, capture):
        lines = dict(zip(capture["nums"], capture["rows"]))
        titles = {row: list(map(heading, line)) for row, line in lines.items() if any(map(norm, line))}
        header = max(titles, key=lambda row: len(set(titles[row]) & set(COLUMNS.values())))  # 上面可能還有標題列
        shown = titles[header]
        lacking = [COLUMNS[name] for name in REQUIRED if COLUMNS[name] not in shown]
        if lacking:
            raise Refused(f"Buglist 分頁缺少 {'、'.join(lacking)} 的欄位，不能登記；表單現在的表頭是：{'、'.join(filter(None, shown))}。"
                          "請測試人員補上欄位，再重新讀取")
        self.cols = {name: shown.index(title) + 1 for name, title in COLUMNS.items() if title in shown}
        self.rows = {row: line for row, line in lines.items() if row > header}
        self.bugs = [row for row in self.rows if self.text(row, "no") or self.text(row, "text")]
        self.last = self.bugs[-1] if self.bugs else header
        self.hidden = [row for row in capture["hidden_rows"] if row > header]
        self.sees_every_row = not capture["hidden_known"]  # 下載的檔案，隱藏的列也在裡面

    def lines(self, row, name):
        """一格的每一行。"""
        col, line = self.cols.get(name, 0), self.rows[row]
        return list(filter(None, map(norm, line[col - 1].split("\n")))) if 0 < col <= len(line) else []

    def text(self, row, name):
        return " ".join(self.lines(row, name))

    def values(self, name):
        """一欄出現過的文字，由上往下。"""
        return list(dict.fromkeys(filter(None, (self.text(row, name) for row in self.rows))))

    def next_number(self, used):
        """下一筆的編號。used 是這次登記過的：那一列被刪掉以後也不再用，截圖的檔名才不會相同。"""
        numbers = [int(text) for row in self.bugs if re.fullmatch("[0-9]+", text := self.text(row, "no"))]
        if self.bugs and not numbers:
            raise Refused("Buglist 的編號那一欄沒有數字，不知道下一筆是幾號；請測試人員看過編號，再重新讀取")
        in_order = all(one < other for one, other in zip(numbers, numbers[1:]))
        if self.hidden and not (in_order and self.hidden[-1] < self.last):
            raise Refused(f"{self.hidden_text()}，不知道裡面有沒有編號更大的 Bug；請測試人員清除篩選（或取消隱藏），再重新讀取")
        return max([*numbers, *used], default=0) + 1

    def hidden_text(self):
        return f"第 {'、'.join(map(str, self.hidden))} 列看不到"

    def blank_rows(self, count):
        """最後一筆之後的 count 列。沒有讀到的列可能是被篩選掉的，不能當成空白。"""
        rows = list(range(self.last + 1, self.last + 1 + count))
        unread = [row for row in rows if row not in self.rows]
        if unread and not self.sees_every_row:
            raise Refused(f"第 {unread[0]} 列沒有讀到，不能確定是空白的：請測試人員清除篩選，再重新讀取；"
                          "沒有篩選還是這樣的話，請他下載這個分頁的 csv，用 sheet_capture.py put-csv 存起來，--before 改用那一份")
        return rows

    def row_of(self, number):
        """編號是 number 的那一列；沒有、或不只一列，是 None。"""
        found = [row for row in self.bugs if self.text(row, "no") == str(number)]
        return found[0] if len(found) == 1 else None

    def listed(self, row):
        """認出一列用的：編號、站點、遊戲商。說明很像的 Bug 可能有好幾筆，只看說明會認錯。"""
        return {"no": self.text(row, "no"), "site": sorted(sites_in(self.text(row, "site"))), "provider": self.text(row, "provider")}

    def row_about(self, row, text, names, listed):
        """說明是 text、原本在第 row 列、listed() 是 listed 的那一列，現在在第幾列。認不出來、或不只一列，是 None。

        只在 listed() 相同的列裡找：先找說明完全相同的（位置變了也算）；只是改了幾個字的，要原本有編號才認得。
        """
        found = [each for each in self.bugs if self.listed(each) == listed]
        same = [each for each in found if self.text(each, "text") == text]
        if row in same or len(same) == 1:
            return row if row in same else same[0]
        edited = not same and listed["no"] and len(found) == 1 and alike(problem_only(self.text(found[0], "text"), names), problem_only(text, names))
        return found[0] if edited else None

    def is_about(self, row, provider):
        """這一列是不是這間遊戲商的 Bug：遊戲商那一欄可能寫簡稱或全名，互相包含就算；沒有那一欄、或沒有填，看說明裡有沒有它的名稱。"""
        name, written, text = (words.casefold() for words in (provider, self.text(row, "provider"), self.text(row, "text")))
        return row in self.bugs and (name in written or written in name if written else name in text)

    def problem(self, row, names):
        return problem_only("\n".join(self.lines(row, "text")), names)

    def similar(self, provider, text, names):
        """這間遊戲商的 Bug 裡，說明跟 text（problem_only 的文字）很像的列。"""
        return [row for row in self.bugs if self.is_about(row, provider) and alike(self.problem(row, names), text)]

    def site_text(self, labels):
        """站點欄要寫的字；那一欄寫過同樣幾站的，順序照它的。"""
        return next((text for text in self.values("site") if sorted(sites_in(text)) == sorted(labels)), "/".join(labels))

    def date_text(self, today):
        """日期欄要寫的字，照那一欄最後一個日期的寫法；試算表會照那一欄的格式顯示，寫法不同，寫完就核對不起來。today 是 2026-12-29。"""
        shown = self.values("date")
        year, month, day = today.split("-")
        if any(re.search(r"(?<!\d)\d(?!\d)", text) for text in shown):
            month, day = month.lstrip("0"), day.lstrip("0")
        last = shown[-1] if shown else ""
        return ("-" if "-" in last else "/").join([*([] if re.fullmatch(r"\d+[/-]\d+", last) else [year]), month, day])
