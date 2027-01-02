#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""summary.py — 重新計算完成度，並替每間遊戲商寫一份文字報告。報告的內容全部由檔案產生，AI 不自己寫，也不刪改。

用法：
  python3 scripts/checklist/summary.py --session <測試階段資料夾>

寫出 status.json 與 summary-<遊戲商>.md。一站一個資料夾，報告只寫這一站的。報告依序是：
  完成度、設定、Bug、填表的總計（含產生時間、事後補登、前後截圖相同、AI 寫通過但抄下的兩處文字不同、被拒絕的紀錄）、各狀態的項數、
  未通過、沒測（複查看到的不同接在這裡）、
  還沒改回的設定、待複查、待人工確認、無此功能與無法測試、判定沒有這個功能的（請看一次）、AI 更正過的、其他發現、Bug、表單、
  確認後改過文字的項目、測試人員的裁決與指定不測、不影響結果的其他遊戲與入口、這次沒有涵蓋、每一項的結果。
沒有內容的章節不寫；「這次沒有涵蓋」每次都寫，全部通過時也一樣。
每一項通不通過、金額對不對，都是 AI 看畫面寫在結果列的；這支程式只把紀錄排成文字，不計算、不比對。登記 Bug 與填表的文字在 form_report.py。

最後一行輸出 {"ok": true, "files": ["summary-<遊戲商>.md", …]}。
退出碼：0 已寫入；2 檔案讀不到，或有一個檔案被別的程式開著、寫不進去（這時每一個都維持原本的內容）。
"""
import os
import re
import sys

import build_snapshot
import checks_append
import common
import fill
import kinds
import plan_approve
import plan_render
import runs
import settings
import status
from audit import CANNOT_JUDGE
from bug_records import FINDINGS
from checks_validate import REVIEW_OFF
from common import case_name, in_brackets, join
from form_report import BugReport, FillReport, accepted_differences
from plan_validate import names_with_role
from targets import WHOLE_PROVIDER, ProviderTargets, for_second_member_too

NO_RESULT = (*status.WITHOUT_RESULT, *status.OPEN)  # 一款遊戲是這幾種時，等於沒有測到結果
BY_AI = "每一項通不通過與金額都由 AI 看畫面判定，程式沒有另外計算或比對；沒有附截圖的結果沒有複查"  # 「這次沒有涵蓋」固定的第一行
FIRST_NO_FEATURE = ("no_feature", "first_no_feature")  # AI 這次第一次判定沒有這個功能，還沒有人看過

# AI 記在 observed.bets 的一注：鍵 → 報告裡的說法，照這個順序寫；其他的鍵照原樣接在後面
BET_WORDS = {"member": "會員", "game": "遊戲", "stake": "投注", "before": "下注前", "after": "結算後", "win": "贏分", "bill_no": "注單號", "round_no": "局號",
             "at": "時間", "note": "備註"}
# 計畫裡確認以後可以改、不用重新確認的欄位（plan_approve.reworded）→ 報告裡的說法
REWORDED = {"method": "做法", "expect": "預期結果", "fail_when": "未通過的條件", "search_places": "要找的地方", "kind": "檢查種類"}

# 換行、定位、控制字元與連續的空白，合成一個空格；全形空格是報告自己用的分隔，留著
GAPS = re.compile(r"(?:[^\S\u3000]|[\x00-\x1f\x7f-\x9f])+")
# markdown 與 HTML 的符號：前面加反斜線就照原樣顯示。夾在字中間的底線、後面不是代碼的 & 本來就不算
SYMBOLS = re.compile(r"[\\`*\[\]<>~$]|(?<!\w)_+|_+(?!\w)|&(?=#?\w+;)")
SYMBOLS_AT_START = re.compile(r"^(?:[-+]|#{1,6}(?=\s|$)|\d{1,9}[.)](?=\s|$))")  # 只有在最前面才算的：清單、標題


def one_line(text):
    """放進報告的文字。清單、畫面、測試人員與代理寫的字裡什麼都可能有：一定變成一行，而且照原樣顯示，才不會冒出假的章節或讓後面的內容不見。"""
    text = GAPS.sub(" ", common.ZERO_WIDTH.sub("", text)).strip()
    text = SYMBOLS.sub(lambda found: "".join("\\" + symbol for symbol in found[0]), text)
    return SYMBOLS_AT_START.sub(lambda found: found[0][:-1] + "\\" + found[0][-1], text)


def bullet(text, level=0):
    """報告的一行。每一行都要用這裡產生。"""
    return f"{'  ' * level}- {one_line(text)}"


def line_name(line):
    """紀錄檔的一行，例如 checks.jsonl 第 4 行。"""
    return f"{line['log']} 第 {line['line']} 行"


def reason_text(code):
    """狀態的原因，給人看的說法。不認得的代碼（例如舊版計畫寫的）照原樣印：報告的其他部分要照樣寫得出來。"""
    return status.REASON_LABELS.get(code) or kinds.SKIP_REASONS.get(code, code)


def target_name(target):
    """一個對象的名稱；整間測一次的沒有名稱。"""
    return target["game"] or target["entrance"]


# ---- 一筆結果列看到了什麼 ----


def as_text(value):
    """AI 寫的一個值；不是文字的照 JSON 的寫法印，不會因為樣子跟預期不同就印不出來。"""
    return value if isinstance(value, str) else common.canon(value)


def is_written(value):
    """有寫東西：null、空字串、空的清單與物件都是沒有讀到。"""
    return value is not None and value != "" and value != [] and value != {}


def bet_text(bet):
    """AI 記下的一注：會員、遊戲、各個金額、注單號、時間。沒有讀到的不寫；金額照 AI 寫的印，程式不算。"""
    if not isinstance(bet, dict):
        return as_text(bet)
    known = [f"{words} {as_text(bet[key])}" for key, words in BET_WORDS.items() if is_written(bet.get(key))]
    return join(known + [f"{key} {as_text(value)}" for key, value in bet.items() if key not in BET_WORDS and is_written(value)])


def is_side(value):
    """文字比對的一邊：在哪裡、寫什麼。"""
    return isinstance(value, dict) and all(isinstance(value.get(key), str) for key in ("where", "text"))


def is_searched(value):
    """無此功能時找過的地方。"""
    return isinstance(value, list) and bool(value) and all(isinstance(each, dict) and isinstance(each.get("place"), str) for each in value)


def observed_text(record, with_note=True):
    """一筆結果列看到了什麼：AI 寫的看了什麼、看到什麼、比對的兩處文字、記下的每一注與讀到的數字、答案、找過的地方。

    observed 裡其他的鍵照原樣印在後面，不會沒有人看到。截圖的說明（shots）跟截圖寫在一起，見 Report.evidence_text。
    """
    observed, found, printed = record["observed"], [], {"looked_at", "seen", "answer", "shots"}
    if record["verdict"] == "cannot_test":
        found.append(kinds.CANNOT_TEST_REASONS.get(record["reason_code"], "沒有寫原因"))
    if observed.get("looked_at") or observed.get("seen"):
        found.append(f"{as_text(observed.get('looked_at') or '')}：{as_text(observed.get('seen') or '')}")
    for side in ("a", "b"):
        if is_side(observed.get(side)):
            found.append(f"{observed[side]['where']}「{observed[side]['text']}」")
            printed.add(side)
    if isinstance(observed.get("bets"), list):
        found += [f"第 {nth} 注：{bet_text(bet)}" for nth, bet in enumerate(observed["bets"], 1)]
        printed.add("bets")
    if isinstance(observed.get("values"), dict):
        found += [f"讀到：{join(f'{name} {as_text(value)}' for name, value in observed['values'].items())}"] if observed["values"] else []
        printed.add("values")
    if observed.get("answer") is not None:
        found.append(f"答案：{as_text(observed['answer'])}")
    if is_searched(observed.get("searched")):
        found.append(f"找過：{join(common.fill_name(searched['place'], record['provider']) for searched in observed['searched'])}")
        printed.add("searched")
    found += [f"{key}：{as_text(value)}" for key, value in observed.items() if key not in printed and is_written(value)]
    if with_note and common.norm(record["note"]):
        found.append(f"備註：{record['note']}")
    return "；".join(found) or "沒有寫看到什麼"


def setting_text(record):
    """改過的一筆後台設定（settings.read 的一筆）：編號、哪一頁、哪個對象，每一格原本的值與改成什麼，改以前的截圖，什麼時候記下的。"""
    cells = join(f"{cell['name']} 原本「{cell['from']}」改成「{cell['to']}」" for cell in record["cells"])
    note = f"；備註：{record['note']}" if common.norm(record["note"]) else ""
    return f"{'　'.join(filter(None, (record['id'], record['page'], record['target'])))}：{cells}{in_brackets(record['shots'])}，{record['opened_at']} 記下{note}"


class Report:
    """一間遊戲商的報告。

    current 是 status.json 的內容，info 是 session.json 的，approval 是確認紀錄（沒有就是 None），filled 是填表的進度（fill.progress），
    reworded 是確認以後改過文字的項目（plan_approve.reworded）；changed 是這一站改過的後台設定（settings.read），
    not_restored 是其中還沒改回的（settings.still_open）。設定不分遊戲商，每一份報告都列。
    """

    def __init__(self, data, provider, current, info, approval, filled, reworded=(), changed=(), not_restored=()):
        self.data, self.provider, self.info, self.approval = data, provider, info, approval
        self.name, self.targets = provider["name"], ProviderTargets(data, provider)
        self.found, self.generated_at = current["providers"][self.name], current["generated_at"]
        self.reworded, self.changed, self.not_restored = list(reworded), list(changed), list(not_restored)
        self.bugs = BugReport(data.session, self.name, data.site, usable=not (self.found["reasons"]["approval"] or self.found["reasons"]["bad_lines"]))
        self.filled = FillReport(filled, self.name)
        self.all_rows = [{**row, "record": data.records[row["seq"]]} for row in data.checks["rows"]]
        self.rows = [row for row in self.all_rows if row["key"][1] == self.name]
        self.by_number = {row["seq"]: row for row in self.rows}
        self.items = {**self.found["checklist"], **self.found["cases"], **self.found["prechecks"]}
        self.entries = {item_id: data.entries[item_id] for item_id in self.items if item_id in data.entries}
        self.state_labels = {**data.snapshot["verdict_labels"], **status.STATE_LABELS}

    # ---- 共用 ----

    def label(self, item_id):
        """一項的名稱；清單已經沒有這一項時，用寫入當時的，沒有寫過的只有編號。"""
        item = self.data.index.get(item_id)
        if item:
            return case_name(common.fill_name(item["label"], self.name))
        rows = self.rows_of(item_id)
        return self.label_then(rows[-1]["record"]) if rows else item_id

    def label_then(self, record):
        """寫入當時這一項的名稱。清單改過以後，同一個編號可能已經是別的 case。"""
        return case_name(common.fill_name(record["label"], record["provider"] or self.name))

    def labels(self, item_ids):
        return join(self.label(item_id) for item_id in item_ids)

    def in_state(self, state):
        return [(item_id, item) for item_id, item in self.items.items() if item["state"] == state]

    def still_open(self, state):
        """要列在沒測、待複查或待人工確認的項目：這一項就是這種狀態，或算在別的狀態、但還有遊戲（或入口）是這種。"""
        return [(item_id, item) for item_id, item in self.items.items()
                if item["state"] == state or any(item["targets"][name]["state"] == state for name in item["unfinished"])]

    def counted_as(self, item, state):
        """算在別的狀態時註明是哪一種，項數才對得起來。"""
        return "" if item["state"] == state else f"，這一項算在{self.state_labels[item['state']]}"

    @staticmethod
    def targets_in(item, *states):
        """一項裡是這幾種狀態的遊戲或入口；整間測一次的沒有名稱，不列。"""
        return [name for name, target in item["targets"].items() if target["state"] in states and name != WHOLE_PROVIDER]

    @staticmethod
    def cases_in(item, state):
        return [case for case, found in item.get("parts", {"cases": {}})["cases"].items() if found == state]

    def rows_of(self, *item_ids):
        return [row for row in self.rows if row["key"][0] in item_ids]

    def rows_numbered(self, numbers):
        """這間遊戲商編號是這幾個的結果列，照編號排；別間遊戲商的、沒有的編號略過。"""
        return [self.by_number[number] for number in sorted(set(numbers)) if number in self.by_number]

    def answered_by(self, item_id):
        return self.entries[item_id]["derive_from"] if item_id in self.entries else []

    def own_rulings(self, rulings):
        return [ruling for ruling in rulings if ruling["provider"] == self.name]

    def newest_ruling(self, item_id, name=None):
        """對一項（name 是 None）或它的一個對象，最新的裁決。"""
        found = [r for r in self.own_rulings(self.data.checks["rulings"]) if r["item_id"] == item_id and target_name(r["target"]) == name]
        return max(found, key=lambda ruling: ruling["seq"], default=None)

    def skip_quote(self, item_id):
        """這一項由測試人員指定不測時的原話；不是就是 None。"""
        during = self.targets.skip_of(item_id)
        return during["quote"] if during else self.entries[item_id]["skip_quote"] if self.left_out(item_id, "tester_excluded") else None

    def left_out(self, item_id, reason):
        """計畫裡因為這個原因不測的項目。"""
        entry = self.entries[item_id]
        return not entry["will_test"] and entry["skip_reason"] == reason

    def evidence_text(self, row):
        """一筆結果列的截圖，寫在括號裡。AI 寫了每一張是什麼（observed.shots，跟截圖一樣多）就接在檔名後面；數目對不起來的另外列，不硬配。"""
        captions, files = row["record"]["observed"].get("shots"), row["evidence"]
        if not is_written(captions):
            return in_brackets(files)
        if isinstance(captions, list) and len(captions) == len(files):
            return in_brackets(f"{path} {as_text(caption)}" if is_written(caption) else path for path, caption in zip(files, captions))
        return f"{in_brackets(files)}；截圖的說明：{as_text(captions)}"

    def row_text(self, row, with_note=True):
        """一筆結果列看到了什麼，加上截圖；不算數的註明。"""
        refused = "" if row["valid"] else "，這筆不算數"
        return f"{observed_text(row['record'], with_note)}{self.evidence_text(row)}{refused}"

    def claimed(self, record):
        """AI 在這一筆寫的結果；事前確認寫的是答案。"""
        if record["verdict"] == "answered":
            return f"答案「{as_text(record['observed'].get('answer'))}」"
        return self.state_labels.get(record["verdict"], record["verdict"])

    # ---- 各章節：每個都回傳一行一行的文字，沒有內容就是空的 ----

    def overview(self):
        """這是哪一站的報告、完成度與總計，以及不能只看完成度的事。"""
        others = [site.label for site in runs.sites_of(self.data.session) if site.label != self.data.site]
        lines = [f"這份只有{self.data.site}的結果；這次另外還測 {join(others)}，各有自己的報告"] if others else []
        lines += [self.approval_problem()] if self.found["reasons"]["approval"] else []
        return list(map(bullet, [*lines, self.completion(), self.about_settings(), self.bugs.total(), self.filled.total(), f"報告產生時間：{self.generated_at}"])) + self.doubts()

    def completion(self):
        reasons, bad_lines = self.found["reasons"], [line_name(line) for line in self.data.checks["bad_lines"]]
        if self.found["completion"] != "incomplete":
            return "完成度：完成" + ("（有同意不測的項目）" if self.found["completion"] == "complete_with_exclusions" else "")
        counts = [f"沒測 {reasons['not_tested']}", f"待複查 {reasons['unaudited']}", f"待人工確認 {reasons['pending_human']}"]
        if reasons["failed_unfinished"]:
            counts.append(f"未通過但還沒測完 {reasons['failed_unfinished']}")
        if reasons["to_redo"]:
            counts.append(f"要重測的紀錄 {reasons['to_redo']} 筆")
        if bad_lines:
            counts.append(f"紀錄損壞 {len(bad_lines)} 行{in_brackets(bad_lines)}")
        if reasons["settings_open"]:
            counts.append(f"還沒改回的設定 {len(reasons['settings_open'])} 筆")
        return f"完成度：未完成（{join(counts)}）"

    def about_settings(self):
        """後台設定改過幾筆、哪幾筆還沒改回；細節在「還沒改回的設定」。"""
        now = self.found["settings"]
        if not now["changed"]:
            return "設定：這次沒有改後台設定"
        return f"設定：改過 {now['changed']} 筆，" + (f"{join(now['open'])} 還沒改回" if now["open"] else "沒有還沒改回的")

    def doubts(self):
        """看結果時要知道的事：事後補登、前後兩次的截圖相同、AI 寫通過但它抄下的兩處文字不同、被拒絕的紀錄。

        這幾種照樣算數（被拒絕的除外），結果還是 AI 寫的；列出來是請人看一次。AI 自己更正掉的不算被拒絕，列在「AI 更正過的」。
        """
        lines, late = [], [f"{self.row_label(row)}：證據 {max(file['mtime'] for file in row['record']['evidence'])}，寫入 {row['record']['ts']}"
                for row in self.rows if "late_write" in row["flags"]]
        same = [f"{self.row_label(row)}：{join(row['same_images'])}" for row in self.rows if row["same_images"]]
        differ = [f"{self.row_label(row)}：{self.row_text(row)}" for row in self.rows if "texts_differ" in row["flags"] and row["valid"]]
        rejected = [f"{self.row_label(row)}：{self.refused_text(row)}" for row in self.rows if not row["valid"] and not row.get("corrected_by")]
        for heading, found in (("事後補登：", late), ("跟之前的觀測內容完全相同的截圖：", same),
                               ("AI 寫通過，但它抄下的兩處文字不同（請看一次）：", differ), ("被拒絕的列：", rejected),
                               ("計畫裡已經沒有的遊戲商，之前的紀錄（以前的報告不再更新）：", self.removed_providers())):
            if found:
                lines += [bullet(heading), *(bullet(text, 1) for text in found)]
        return lines

    def removed_providers(self):
        """計畫改過以後不再測的遊戲商，之前測到什麼。它們的報告不再更新，所以寫在每一份報告裡。只列 AI 填未通過的，與測試人員裁決未通過的。"""
        planned, lines = [provider["name"] for provider in self.data.plan["providers"]], []
        for name in dict.fromkeys(row["key"][1] for row in self.all_rows if row["key"][1] not in planned):
            rows = [row for row in self.all_rows if row["key"][1] == name]
            rulings = [ruling for ruling in (*self.data.checks["rulings"], *self.data.checks["stale_rulings"]) if ruling["provider"] == name]
            lines.append(f"{name}：{len(rows)} 筆紀錄")
            lines += [f"{name}　{self.row_label(row)}：{self.refused_text(row)}" for row in rows
                      if row["record"]["verdict"] == "fail" and not row.get("corrected_by")]
            lines += [f"{name}　{self.ruling_text(ruling)}" for ruling in rulings if ruling["verdict"] == "fail"]
        return lines

    def refused_text(self, row):
        """一筆不算數的結果：為什麼，以及 AI 當時填了什麼、看到什麼。看到未通過、只是沒寫完整的，也要看得到。"""
        claimed = row["record"]["verdict"]
        why = join(kinds.PROBLEM_LABELS.get(code, code) for code in row["problems"])
        filled_in = f"填的是{self.state_labels[claimed]}；" if claimed in kinds.VERDICTS else ""  # 事前確認的答案本來就會寫出來
        return f"{why}；{filled_in}{observed_text(row['record'])}{self.evidence_text(row)}"

    def approval_problem(self):
        codes = self.found["reasons"]["approval"]
        if "not_approved" in codes:
            return "計畫還沒確認"
        return "資料夾在確認後被搬動或複製過，結果不能用" if codes == ["moved"] else "計畫在確認後被改過，結果不能用"

    def row_label(self, row):
        name = target_name(row["record"]["target"])
        return self.label_then(row["record"]) + in_brackets([name] if name else [])

    def counts(self):
        def line(title, items, counts):
            return bullet(f"{title} {len(items)} 項：" + "　".join(f"{self.state_labels[state]} {number}" for state, number in counts.items()))

        lines = [line("全檢表", self.found["checklist"], self.found["counts"]["checklist"])]
        if self.found["cases"]:
            lines.append(line("Case", self.found["cases"], self.found["counts"]["cases"]))
        answered = self.found["counts"]["prechecks"].get("answered", 0)
        return [*lines, bullet(f"事前確認 {answered}／{len(self.found['prechecks'])}")]

    def failed(self):
        lines = []
        for item_id, item in self.in_state("fail"):
            names, cases = self.targets_in(item, "fail"), self.cases_in(item, "fail")
            through_cases = [f"見 {self.labels(cases)}"] if cases else []
            if len(names) > 1:  # 每款遊戲壞的地方可能不同，各列一行
                rows = [(name, self.shown_failure(item_id, item, [name])) for name in names]
                lines += [bullet(f"{self.label(item_id)}{in_brackets(names)}"), *(bullet(f"{name}：{self.row_text(row)}", 1) for name, row in rows),
                          *(bullet(text, 1) for text in through_cases)]
                continue
            ruling = self.newest_ruling(item_id)
            itself = (ruling and ruling["verdict"] == "fail") or any(target["state"] == "fail" for target in item["targets"].values())
            row = self.shown_failure(item_id, item, names) if itself else None  # 只因為 case 未通過的，自己的紀錄不是原因
            why = ([self.row_text(row)] if row else []) + through_cases
            lines.append(bullet(f"{self.label(item_id)}{in_brackets(names)}：{'；'.join(why) or reason_text(item['reason'])}"))
        return lines

    def shown_failure(self, item_id, item, names):
        """未通過的依據：最新一筆未通過的觀測。由裁決決定、又沒有這種觀測時，用裁決看的那幾筆裡最新的。names 是未通過的對象，空的是全部。"""
        rows = [row for row in self.rows_of(item_id) if not names or (target_name(row["record"]["target"]) or WHOLE_PROVIDER) in names]
        failing = [row for row in rows if row["valid"] and row["verdict"] == "fail"]
        if not failing and "ruled" in (item["reason"], *(item["targets"][name]["reason"] for name in names)):
            failing = rows or self.rows_of(*self.answered_by(item_id))
        return failing[-1] if failing else None

    def not_tested(self):
        """沒測的項目與原因。複查看到的跟執行寫的不同時（要重看截圖、用 corrects 再寫一筆），兩邊各看到什麼接在下面。"""
        lines = []
        for item_id, item in self.still_open("not_tested"):
            by_reason = {}
            for name, target in item["targets"].items():
                if target["state"] == "not_tested":
                    by_reason.setdefault(target["reason"], []).extend([] if name == WHOLE_PROVIDER else [name])
            found = [self.why_not_tested(item_id, code) + in_brackets(names) for code, names in (by_reason or {item["reason"]: []}).items()]
            lines.append(bullet(f"{self.label(item_id)}：{'；'.join(found)}{self.counted_as(item, 'not_tested')}"))
            lines += [bullet(text, 1) for name, target in item["targets"].items() for text in self.seen_differently(name, target)]
            if item_id in self.entries and not self.entries[item_id]["will_test"]:  # 測過以後計畫才改成不測
                lines += self.failures_on(item_id, None, self.rows_of(item_id), "之前看到的未通過")
        return lines

    def seen_differently(self, name, target):
        """複查不同意的對象：執行時看到什麼、複查看到什麼。其他原因的是空的。"""
        if (target["state"], target["reason"]) != ("not_tested", "auditor_disagrees"):
            return []
        where = "" if name == WHOLE_PROVIDER else f"{name}　"
        return [where + text for row in self.rows_numbered(target["rows"]) for text in self.disagreement(row)]

    def why_not_tested(self, item_id, code):
        """沒測的原因；要在別的站測的，寫出是哪一站。站名是 case 的次項目，全檢表的項目沒有寫是哪一站。"""
        cases = self.data.snapshot["cases"]["items"] if self.data.snapshot["cases"] else []
        site = next((case["path"][1] for case in cases if case["id"] == item_id), "") if code == "other_site" else ""
        if not site:
            return reason_text(code)
        return f"要在別的站測：{site}" + ("，見那一站的報告" if site in [each.label for each in runs.sites_of(self.data.session)] else "")

    @staticmethod
    def in_groups(groups):
        """（標題, 文字的清單）的清單，寫成兩層。"""
        return [line for heading, texts in groups for line in (bullet(f"{heading}：" if texts else heading), *(bullet(text, 1) for text in texts))]

    def settings_left(self):
        """還沒改回的後台設定，一筆一行；接著是現在也還是改過的樣子的另外兩種：登記時就寫不用改回的、測試人員決定不改回的。"""
        lines = [bullet(setting_text(record)) for record in self.not_restored]
        groups = (("登記時寫明不用改回的（現在還是改過的樣子）", [setting_text(record) for record in self.changed if not record["restore"]]),
                  ("測試人員決定不改回的（原話在「測試人員的裁決與指定不測」）", [setting_text(record) for record in self.changed if record["left"]]))
        return lines + self.in_groups([group for group in groups if group[1]])

    def settings_said(self):
        """測試人員決定不改回後台設定時說的話。"""
        return [f"設定 {'　'.join(filter(None, (record['id'], record['page'], record['target'])))}：不改回「{record['left']}」" for record in self.changed if record["left"]]

    def waiting_for_review(self):
        return [bullet(self.label(item_id) + in_brackets(self.targets_in(item, "unaudited")) + self.counted_as(item, "unaudited"))
                for item_id, item in self.still_open("unaudited")]

    def decisions(self):
        """測試人員說過的每一句話，以及它造成什麼結果；給測試人員核對有沒有抄錯。"""
        lines = [bullet(f"計畫確認：「{self.approval['quote']}」")] if self.approval else []
        for ruling in self.own_rulings(self.data.checks["rulings"]):
            lines += [bullet(self.ruling_text(ruling) + self.still_failed(ruling)), *self.failures_before(ruling)]
        for ruling in self.own_rulings(self.data.checks["stale_rulings"]):
            lines.append(bullet(f"{self.ruling_text(ruling)}；清單或計畫改過，這個裁決不再適用"))
        for item_id in dict.fromkeys(change["item_id"] for change in self.targets.skips):
            lines.append(bullet(self.said_during_the_test(item_id)))
            lines += self.failures_on(item_id, None, self.rows_of(item_id)) if self.targets.skip_of(item_id) else []
        for item_id, _ in self.in_state("excluded"):
            lines += self.exclusion(item_id)
        lines += [bullet(text) for text in (*self.settings_said(), *self.bugs.decisions())] + self.in_groups(accepted_differences(self.data.session))
        return lines + [bullet(f"{line_name(line)}作廢「{line['quote']}」") for line in self.data.checks["voided_lines"]]

    def still_failed(self, ruling):
        """裁決整項無此功能或無法測試，但判定它的 case 未通過：說明它為什麼還是未通過。"""
        failed = self.items[ruling["item_id"]]["state"] == "fail" and ruling["verdict"] in status.WITHOUT_RESULT
        return "；判定它的 Case 未通過，這一項還是未通過" if failed and ruling is self.newest_ruling(ruling["item_id"]) else ""

    def failures_before(self, ruling):
        """最新的裁決之前看到的未通過。裁決未通過、現在也算未通過的不用寫，「未通過」那裡已經有。"""
        item_id, name = ruling["item_id"], target_name(ruling["target"])
        now = self.items[item_id]["targets"].get(name, self.items[item_id])
        if ruling is not self.newest_ruling(item_id, name) or (ruling["verdict"] == "fail" and now["state"] == "fail"):
            return []
        return self.failures_on(item_id, name, [row for row in self.rows_of(item_id) if row["seq"] < ruling["seq"]])

    def failures_on(self, item_id, name, rows, words="決定之前看到的未通過"):
        """rows 裡看到的未通過，每款遊戲（或入口）列最新的一筆；name 是只看哪一款，None 是整項。

        不影響結果的遊戲列在另外的章節；計畫改成不測的項目已經沒有對象，看到過的都列在這裡。
        """
        newest, targets = {}, self.items[item_id]["targets"]
        for row in rows:
            seen_on = target_name(row["record"]["target"])
            counted = seen_on == name if name else not targets or (seen_on or WHOLE_PROVIDER) in targets
            if row["valid"] and row["verdict"] == "fail" and counted:
                newest[seen_on] = row
        return [bullet(f"{words}：{f'{seen_on}：' if seen_on else ''}{self.row_text(row)}", 1) for seen_on, row in newest.items()]

    def ruling_text(self, ruling):
        name = target_name(ruling["target"])
        result = ruling["answer"] if ruling["answer"] is not None else self.state_labels[ruling["verdict"]]
        return f"{self.label_then(ruling)}{in_brackets([name] if name else [])}：{result}「{ruling['quote']}」"

    def said_during_the_test(self, item_id):
        """測試中說過這一項不測、要測的每一句話，依先後。"""
        said = [change for change in self.targets.skips if change["item_id"] == item_id]
        words = "，後來".join(f"{'不測' if change['type'] == 'skip' else '要測'}「{change['quote']}」" for change in said)
        changed = said[-1]["item_hash"] != self.data.index.get(item_id, {}).get("hash")
        return f"{self.label_then(said[-1])}：測試中{words}" + ("；清單改過，不再適用" if changed else "")

    def exclusion(self, item_id):
        """計畫確認時就決定不測的，以及跟著 case 不測的；測試中決定的列在 said_during_the_test。"""
        if self.targets.skip_of(item_id):
            return []
        if self.skip_quote(item_id):
            return [bullet(f"{self.label(item_id)}：計畫確認時「{self.skip_quote(item_id)}」"), *self.failures_on(item_id, None, self.rows_of(item_id))]
        cases = {case: self.skip_quote(case) for case in self.answered_by(item_id) if case in self.items}
        return [bullet(f"{self.label(item_id)}：跟著 {self.label(case)} 不測「{quote}」") for case, quote in cases.items() if quote]

    def without_a_result(self):
        """以無此功能或無法測試作結的項目：原因，以及是誰決定的。"""
        return [bullet(f"{self.label(item_id)}：{self.state_labels[state]}{self.why_untestable(item_id)}，{join(self.decided_by(item_id, item))}")
                for state in ("no_feature", "cannot_test") for item_id, item in self.in_state(state)]

    def why_untestable(self, item_id):
        codes = dict.fromkeys(row["record"]["reason_code"] for row in self.rows_of(item_id) if row["valid"] and row["verdict"] == "cannot_test")
        return in_brackets([kinds.CANNOT_TEST_REASONS.get(code, "沒有寫原因") for code in codes])

    def decided_by(self, item_id, item):
        """測試人員這次的裁決、判定它的 case、AI 這次第一次判定的，或以前決定過而記住的。逐款遊戲各自決定的，有幾種就寫幾種。"""
        if self.newest_ruling(item_id):
            return ["測試人員裁決"]
        reasons = dict.fromkeys(target["reason"] for target in item["targets"].values() if target["state"] == item["state"])
        cases = self.cases_in(item, item["state"])
        return [*([f"見 {self.labels(cases)}"] if cases else []), *(self.who_decided(item_id, reason) for reason in reasons)]

    def who_decided(self, item_id, reason):
        """一個對象沒有測到結果，是誰說的：測試人員的裁決、AI 這次第一次判定沒有這個功能（還沒有人看過），或測試人員以前決定過、記住的。"""
        if reason == "ruled":
            return "測試人員裁決"
        if reason == "first_no_feature":
            return "AI 這次判定，還沒有人看過，見「判定沒有這個功能的」"
        earlier = self.data.no_feature.get(checks_append.decision_key(self.data.site, self.name, self.data.index[item_id]["hash"]))
        return f"以前決定過「{earlier['quote']}」（{earlier['at']}）" if earlier else "找不到是誰決定的"

    def no_feature_to_look_at(self):
        """AI 這次第一次判定沒有這個功能的：直接算無此功能，不擋完成，但還沒有人看過。列出找過哪些地方與截圖，請測試人員看一次。

        測試人員對整項裁決過的、指定不測的不用再看；他只裁決其中幾款遊戲時，其他款照樣列。以前決定過而記住的（--remember）不在這裡。
        """
        lines = []
        for item_id, item in self.items.items():
            if item["state"] == "excluded" or self.newest_ruling(item_id):
                continue
            for name, target in item["targets"].items():
                if (target["state"], target["reason"]) == FIRST_NO_FEATURE:
                    rows = [row for row in self.rows_numbered(target["rows"]) if row["valid"] and row["verdict"] == "no_feature"]
                    heading = f"{self.label(item_id)}　{item_id}" + ("" if name == WHOLE_PROVIDER else f"　{name}")
                    lines.append(bullet(f"{heading}：{'；'.join(self.row_text(row) for row in rows)}{self.counted_as(item, 'no_feature')}"))
        return lines

    def corrected(self):
        """AI 用 corrects 更正過的結果：原本寫什麼、更正成什麼、原因，兩邊各看到什麼與截圖；被更正的那一筆複查看到的不同也附上。"""
        lines = []
        for row in self.rows:
            numbers = row.get("corrects") or []
            if not numbers:
                continue
            earlier, record = self.rows_numbered(numbers), row["record"]
            was = join(dict.fromkeys(self.claimed(each["record"]) for each in earlier)) or f"第 {join(numbers)} 筆（找不到）"
            again = f"；後來又被第 {row['corrected_by']} 筆更正" if row.get("corrected_by") else ""
            lines.append(bullet(f"{self.row_label(row)}：原本寫{was}，更正為{self.claimed(record)}；原因：{record['note']}"))
            lines.append(bullet(f"更正的第 {row['seq']} 筆：{self.row_text(row, with_note=False)}{again}", 1))
            for each in earlier:
                lines += [bullet(f"原本的第 {each['seq']} 筆：{self.row_text(each)}", 1), *(bullet(text, 1) for text in self.objections(each))]
        return lines

    def other_findings(self):
        """測試中看到、不屬於任何項目的問題（bugs.py finding 記在 findings.jsonl）。"""
        seen = [each for each in common.read_jsonl(os.path.join(self.data.session, FINDINGS))[0] if each["provider"] == self.name]
        return [bullet(f"{'　'.join(filter(None, (each['game'], each['place'])))}：{each['seen']}{in_brackets(each.get('shots') or [])}") for each in seen]

    def reworded_items(self):
        """計畫確認以後改過文字的項目。這幾欄（REWORDED）改了不用重新確認，所以列出原本與現在的寫法，給測試人員核對。"""
        return [bullet(f"{self.label(each['id'])}：{REWORDED.get(each['field'], each['field'])}原本是{self.plan_text(each['field'], each['was'])}，"
                       f"現在是{self.plan_text(each['field'], each['now'])}") for each in self.reworded if each["id"] in self.items]

    def plan_text(self, field, value):
        """計畫裡一個欄位的值，寫成文字；{遊戲商} 換成名稱。"""
        if field == "kind" and value in kinds.KINDS:
            return kinds.KINDS[value]["label"]
        if isinstance(value, dict) and isinstance(value.get("text"), str):  # 做法：來源與文字
            source = {"case": "照 test case", "supplement": "補測做法"}.get(value.get("source"), value.get("source"))
            return f"「{common.fill_name(value['text'], self.name)}」" + in_brackets([source] if source else [])
        if isinstance(value, list):
            return join(self.plan_text(field, each) for each in value) or "沒有寫"
        if value is None or value == "":
            return "沒有寫"
        return f"「{common.fill_name(as_text(value), self.name)}」"

    def others(self):
        """被換掉的、替補、第二個會員的遊戲，以及主要入口以外的入口：有測到的都列出，未通過的附上看到什麼。"""
        lines = []
        for name, items in (*self.found["other_games"].items(), *self.found["other_entrances"].items()):
            for item_id, found in items.items():
                failing = [row for row in self.rows_numbered(found["rows"]) if row["valid"] and row["verdict"] == "fail"]
                seen = f"；{self.row_text(failing[-1])}" if failing else ""
                lines.append(bullet(f"{name}　{self.label(item_id)}：{self.state_labels[found['state']]}{seen}"))
        return lines

    # ---- 待人工確認 ----

    def to_decide(self):
        """要測試人員決定的事。同一件事只問一次：只因為 case 而待確認的項目，指向那個 case。"""
        lines = []
        for item_id, item in self.still_open("pending_human"):
            cases, reason = self.only_through_cases(item_id, item), self.asked_as_a_whole(item_id, item)
            if cases:
                lines.append(bullet(f"{self.label(item_id)}　{item_id}：見 {self.labels(cases)}"))
            elif reason:
                lines += [bullet(f"{self.label(item_id)}　{item_id}：{reason_text(reason)}{self.counted_as(item, 'pending_human')}"),
                          *(bullet(text, 1) for text in self.WHOLE_ITEM[reason](self, item_id, item))]
            else:
                for name, target in item["targets"].items():
                    if target["state"] == "pending_human":
                        first, *details = self.target_to_decide(item_id, name, target)
                        lines += [first + self.counted_as(item, "pending_human"), *details]
        return lines

    def only_through_cases(self, item_id, item):
        """自己沒有要確認的事、只因為 case 而待確認時，是哪幾個 case。"""
        own = item.get("parts", {}).get("own") == "pending_human" or item["reason"] == "precheck_says_exists" or self.newest_ruling(item_id)
        return [] if own or item["state"] != "pending_human" else self.cases_in(item, "pending_human")

    def asked_as_a_whole(self, item_id, item):
        """要對整項決定的原因；逐款遊戲（或入口）決定的是 None。"""
        if item["state"] != "pending_human":  # 算在別的狀態的，只有自己測的部分全部無法測試時一次問完
            return next((target["reason"] for target in item["targets"].values() if target["reason"] in status.UNTESTABLE), None)
        about_a_part = item["reason"] in self.REOPENED and not self.newest_ruling(item_id)  # 是對其中一個對象的裁決要重新確認
        return item["reason"] if item["reason"] in self.WHOLE_ITEM and not about_a_part else None

    def target_to_decide(self, item_id, name, target):
        """一款遊戲、一個入口或整間測一次的項目，要決定什麼。"""
        heading = f"{self.label(item_id)}　{item_id}" + ("" if name == WHOLE_PROVIDER else f"　{name}")
        rows = self.rows_numbered(target["rows"])
        if target["reason"] in self.REOPENED:
            details = self.after_ruling(self.newest_ruling(item_id, None if name == WHOLE_PROVIDER else name), rows)
        else:
            details = [f"{self.result_text(row)}；{self.row_text(row)}" for row in rows if row["evaluated"]]
        return [bullet(f"{heading}：{reason_text(target['reason'])}"), *(bullet(text, 1) for text in details)]

    def result_text(self, row):
        return self.state_labels[row["verdict"]] if row["verdict"] else "沒有結果"

    def disagreement(self, row):
        """複查不同意的一筆：執行時看到什麼、複查看到什麼。"""
        reviews = self.objections(row)
        return [f"執行：{self.result_text(row)}；{self.row_text(row)}", *reviews] if reviews else []

    def objections(self, row):
        """複查不同意這一筆時，複查看到什麼。"""
        readings = {**self.state_labels, CANNOT_JUDGE: "看不出來"}
        return [f"複查：{readings.get(audit['reading'], audit['reading'])}；{audit['seen']}；{audit['reason']}"
                for audit in self.data.audits if audit["row_sha256"] == row["row_sha256"] and audit["state"] == "disagree"]

    def after_ruling(self, ruling, rows):
        """先前的裁決，以及之後多出來的、不見了的、或現在的值跟當時不同的結果列。"""
        then, lines = {row["seq"]: row for row in ruling["based_on"]}, [f"先前的裁決：「{ruling['quote']}」"]
        for row in rows:
            now, before = status.as_ruled(row, self.data.audits), then.pop(row["seq"], None)
            if now != before:
                what = "當時依據、後來變了的紀錄" if before else "之後的紀錄"
                lines += [f"{what}：{self.result_text(row)}；{self.row_text(row)}", *(self.objections(row) if now["disagreed"] else [])]
        return lines + [f"當時依據的第 {number} 筆紀錄不見了" for number in then]

    def rows_with_cases(self, item_id):
        return self.rows_of(item_id, *self.answered_by(item_id))

    def not_passed(self, item_id, item):
        """現在還不是通過的對象；未通過的附上看到什麼。再對整項決定一次之前，這些都要看得到。"""
        failing = [(name, self.shown_failure(item_id, item, [name])) for name, target in item["targets"].items() if target["state"] == "fail"]
        others = [(state, self.targets_in(item, state)) for state in NO_RESULT]
        return [*(f"{'這一項自己測的' if name == WHOLE_PROVIDER else name}：未通過" + (f"；{self.row_text(row)}" if row else "") for name, row in failing),
                *(f"{self.state_labels[state]}：{join(names)}" for state, names in others if names)]

    def after_item_ruling(self, item_id, item):
        return self.after_ruling(self.newest_ruling(item_id), self.rows_with_cases(item_id)) + self.not_passed(item_id, item)

    def another_scope(self, item_id, item):
        """對整項的裁決當時包含哪些部分、現在包含哪些，只列不同的；再加上之後的紀錄。"""
        then, now = self.newest_ruling(item_id)["covers"], self.targets.covers(item_id)
        names = lambda part: join("整間測一次" if name == WHOLE_PROVIDER else name for name in part["targets"])
        lines = []
        for part in dict.fromkeys([*then, *now]):
            if part not in now:
                lines.append(f"{self.label(part)}：裁決時算在內，現在不算")
            elif part not in then:
                lines.append(f"{self.label(part)}：裁決時不算在內，現在要算")
            elif names(then[part]) != names(now[part]):
                lines.append(f"{self.label(part)}：裁決時是 {names(then[part])}，現在是 {names(now[part])}")
            elif then[part] != now[part]:
                lines.append(f"{self.label(part)}：做法或判斷方式改過")
        ruled, *later = self.after_ruling(self.newest_ruling(item_id), self.rows_with_cases(item_id))
        return [ruled, *lines, *later, *self.not_passed(item_id, item)]

    def rulings_on_parts(self, item_id, item):
        """對整項的裁決，以及之後對其中一款遊戲、一個入口或一個 case 的裁決，和那一部分的紀錄。"""
        whole = self.newest_ruling(item_id)
        lines = [f"整項的裁決：{self.state_labels[whole['verdict']]}「{whole['quote']}」"]
        for ruling in self.own_rulings(self.data.checks["rulings"]):
            if ruling["seq"] > whole["seq"] and ruling["item_id"] in (item_id, *self.answered_by(item_id)):
                name = target_name(ruling["target"])
                rows = [row for row in self.rows_of(ruling["item_id"]) if name in (None, target_name(row["record"]["target"]))]
                lines += [f"之後的裁決：{self.ruling_text(ruling)}", *(f"紀錄：{self.result_text(row)}；{self.row_text(row)}" for row in rows)]
        return lines + self.not_passed(item_id, item)

    def untestable(self, _item_id, item):
        """每一款遊戲為什麼沒有結果。"""
        numbers = [number for target in item["targets"].values() for number in target["rows"]]
        return [(f"{target_name(row['record']['target'])}：" if target_name(row["record"]["target"]) else "") + self.row_text(row)
                for row in self.rows_numbered(numbers) if row["valid"]]

    def says_exists(self, item_id, item):
        """先前對整項的裁決，以及答「是」的事前確認。"""
        ruling = self.newest_ruling(item_id)
        lines = [f"先前的裁決：「{ruling['quote']}」"] if ruling else []
        for question, found in self.found["prechecks"].items():
            if found["answer"] == "是" and question in self.entries and item_id in self.entries[question]["governs"]:
                rows = [row for row in self.rows_of(question) if row["valid"]]
                lines.append(f"{self.label(question)}：是{in_brackets(rows[-1]['evidence'] if rows else [])}")
        return lines + self.not_passed(item_id, item)

    REOPENED = ("new_rows_after_ruling", "ruled_rows_changed")  # 裁決要重新確認；可能是對整項的，也可能是對一款遊戲或一個入口的
    # 要對整項決定的原因，以及要列出什麼；其他原因逐款遊戲（或入口）決定
    WHOLE_ITEM = {
        "new_rows_after_ruling": after_item_ruling,
        "ruled_rows_changed": after_item_ruling,
        "ruled_scope_changed": another_scope,
        "newer_ruling_on_a_part": rulings_on_parts,
        "cannot_test_unconfirmed": untestable,
        "all_cannot_test": untestable,
        "precheck_says_exists": says_exists,
    }

    # ---- 這次沒有涵蓋 ----

    def not_covered(self):
        tested = [entry for item_id, entry in self.entries.items() if entry["will_test"] and self.items[item_id]["state"] != "excluded"]
        elsewhere = [item_id for item_id in self.entries if self.left_out(item_id, "other_site")]
        supplements = [entry for entry in tested if entry["id"] in self.found["checklist"] and entry["method"]["source"] == "supplement"]
        lines = [
            BY_AI,
            *self.out_of_scope(),
            self.mobile_line(tested),
            self.games_line(),
            self.second_member_line(tested),
            f"補測做法：{len(supplements)} 項",
            "複查的對照樣本是空白圖，只能證明複查有看截圖",
        ]
        if elsewhere:
            lines.append(f"要在別的站測：{len(elsewhere)} 項")
        if not self.found["cases"]:
            lines.append("沒有 Case，只測了全檢表")
        more = (self.left_out_of_the_lists, self.entrances_not_looked_at, self.replaced_games_that_open, self.games_without_result,
                self.review_off, self.corrections_not_reviewed, self.one_sided_signals, self.same_failure_everywhere)
        return [bullet(line) for line in [*lines, *(line for find in more for line in find())]]

    def mobile_line(self, tested):
        """電腦版與手機版各開一次測試，這一次沒有測的是哪一種。測電腦版時，Case 指定要看手機版畫面的那幾項另外看過。"""
        if self.data.plan["platform"] == "MOBILE":
            return "這份只有手機版的結果（全檢表填 MOBILE 欄，測試案例分頁不填）"
        seen = sum("mobile" in entry["needs"] for entry in tested)
        return (f"手機版：只有 {seen} 項用手機版的畫面看，其他都是電腦版" if seen else "手機版") + "（MOBILE 欄留空）"

    def out_of_scope(self):
        """只測幾項的計畫：清單裡這間遊戲商還有幾項這次沒有測。測全部的，沒有這一行。"""
        if self.data.plan["only"] is None:
            return []
        listed = [item_id for item_id in self.data.index if build_snapshot.applies(self.data.snapshot, item_id, self.provider)]
        return [f"計畫只測 {len(self.targets.items)} 項，清單的其他 {len(listed) - len(self.targets.items)} 項不在這次範圍"]

    def second_member_line(self, tested):
        """第二個會員的遊戲只測逐款遊戲、要下注的項目（targets.for_second_member_too）。"""
        too, games = sum(map(for_second_member_too, tested)), names_with_role(self.provider, "second_member")
        if not too or not games:
            return "沒有用第二個會員測"
        return f"第二個會員只測 {join(games)}，而且只測逐款遊戲、要下注的 {too} 項"

    def left_out_of_the_lists(self):
        """這間遊戲商用的清單裡，讀取時沒有讀到或看不出來的地方。"""
        cases = self.data.snapshot["cases"]
        sources = {"全檢表": self.data.snapshot["checklists"][self.provider["type"]], "test case": cases and cases["sources"].get(self.name)}
        return [line for name, source in sources.items() if source for line in plan_render.source_lines(name, source)]

    def entrances_not_looked_at(self):
        """主要入口以外的入口，要逐個入口看的項目裡還沒有算數的紀錄的。"""
        lines = []
        items = [item_id for item_id, entry in self.entries.items()
                 if entry["scope"] == "entrance" and self.targets.needs(item_id, None, self.targets.main_entrance)]
        for entrance in self.provider["entrances"]:
            seen = self.found["other_entrances"].get(entrance["id"], {})
            missing = [item_id for item_id in items if item_id not in seen]
            if not entrance["main"] and (missing or not seen):
                lines.append(f"其他入口 {entrance['id']}（{entrance['state']}）沒有看" + (f"的項目：{self.labels(missing)}" if seen else ""))
        return lines

    def replaced_games_that_open(self):
        """換成替補以後，複查或測試人員又確認打得開的遊戲：其他項目已經改測替補，沒有測它。"""
        found = []
        for change in self.targets.substitutes:
            game = change["from"]
            launches = [item for item in self.items.values() if game in item["targets"]]  # 換掉以後還留著原本那一款的，只有開啟遊戲的項目
            opens = [item["targets"][game]["state"] == "pass" or (item["state"], item["reason"]) == ("pass", "ruled") for item in launches]
            if opens and all(opens):
                found.append(f"「{game}」後來確認打得開，但已經換成「{change['to']}」，其他項目沒有測「{game}」")
        return found

    def games_line(self):
        sampled = self.found["sampled"]
        if self.info["mode"] == "new_provider":
            line = f"遊戲：全部 {sampled['total_games']} 款"
        else:
            line = f"遊戲抽測 {len(sampled['main'])}／{sampled['total_games']} 款：{join(sampled['main'])}"
        for heading, changes in (("替補", self.targets.substitutes), ("計畫改過、不再使用的替補", self.targets.outdated_substitutes)):
            if changes:
                line += f"　{heading}：{join(change['from'] + '→' + change['to'] for change in changes)}"
        return line

    def games_without_result(self):
        """沒有測到結果的遊戲。還沒測完的不在這裡，列在沒測、待複查、待人工確認；要對整項決定的也不在，待人工確認那裡逐款列了。"""
        found = []
        for item_id, item in self.items.items():
            if item["state"] == "excluded" or (item["state"] == "pending_human" and item["reason"] in self.WHOLE_ITEM):
                continue
            state, open_now = self.state_labels[item["state"]], item["state"] in status.OPEN
            others = [other for other in NO_RESULT if other != item["state"]]
            games = [f"{name}：{self.state_labels[item['targets'][name]['state']]}" for name in self.targets_in(item, *others) if name not in item["unfinished"]]
            if games:
                found.append(f"{state}{'，另' if open_now else '但'}有遊戲沒有結果：{self.label(item_id)}{in_brackets(games)}")
            own = item["targets"].get(WHOLE_PROVIDER, {})
            if item["state"] == "pass" and own.get("state") == "no_feature":
                found.append(f"通過，但這一項自己的檢查是無此功能，{self.who_decided(item_id, own['reason'])}：{self.label(item_id)}")
        return found

    def review_off(self):
        """測試人員說這次不用再複查：他的原話，與有附截圖、沒有複查就算數的有幾筆。"""
        path = os.path.join(self.data.session, REVIEW_OFF)
        if not os.path.exists(path):
            return []
        reviewed = {audit["row_sha256"] for audit in self.data.audits}
        rows = [row for row in self.rows if row["valid"] and row["evidence"] and row["row_sha256"] not in reviewed]
        return [f"測試人員說不用再複查「{one_line(common.read_json(path)['quote'])}」：有附截圖、沒有複查的 {len(rows)} 筆，照 AI 寫的算"]

    def corrections_not_reviewed(self):
        """複查看到的不同，AI 重看截圖以後更正的：照它更正的算，那一筆沒有再複查一次（states.review_of）。有幾筆要說出來。"""
        reviewed = {audit["row_sha256"] for audit in self.data.audits}
        rows = [row for row in self.rows if row["valid"] and row["row_sha256"] not in reviewed
                and any(self.objections(each) for each in self.rows_numbered(row.get("corrects") or []))]
        return [f"複查看到的不同、AI 重看截圖以後更正的 {len(rows)} 筆，照它更正的算，沒有再複查一次（見「AI 更正過的」）"] if rows else []

    def one_sided_signals(self):
        """用過、但這次只出現過一種狀態的訊號：分不出是真的都這樣，還是它看不見另一種。"""
        numbers = {row["row_sha256"] for row in self.rows}
        compared = {row["verdict"] for row in self.rows if row["kind"] == "text_match" and row["valid"]} & {"pass", "fail"}
        reviewed = {audit["state"] for audit in self.data.audits if audit["row_sha256"] in numbers}
        words = (("文字比對", compared, {"pass": "一致", "fail": "不一致"}), ("複查", reviewed, {"agree": "同意", "disagree": "不同意"}))
        found = [f"{signal}只出現過{names[state]}" for signal, states, names in words if len(states) == 1 for state in states]
        return [f"這次只看到一種狀態的訊號：{join(found)}"] if found else []

    def same_failure_everywhere(self):
        return [f"{self.label(item_id)}：每款遊戲都未通過，未排除環境問題" for item_id, item in self.in_state("fail")
                if self.entries[item_id]["scope"] == "game" and item["targets"] and all(target["state"] == "fail" for target in item["targets"].values())]

    # ---- 每一項的結果 ----

    def results(self):
        """每一項、每個對象現在的狀態，以及依據的那一筆看到什麼、截圖是哪幾張。通過的也列，給想逐項核對的人看。

        整間測一次的寫在同一行；逐款遊戲、逐個入口的一個對象一行。狀態是跟著 case 來的，原因寫在那個 case 自己的那一行，這裡不重複。
        """
        lines = []
        for item_id, item in self.items.items():
            parts, own = item.get("parts", {"own": None, "cases": {}}), item["targets"].get(WHOLE_PROVIDER)
            by_cases = parts["own"] != item["state"] and item["state"] in parts["cases"].values() and not self.newest_ruling(item_id)
            text = f"{self.label(item_id)}：{self.state_text(item_id, item, why=not by_cases)}{self.cases_text(item)}"
            if own:
                text += ("" if own["state"] == item["state"] else f"；這一項自己測的：{self.state_text(item_id, own)}") + self.basis_text(own)
            lines.append(bullet(text))
            lines += [bullet(f"{name}：{self.state_text(item_id, target)}{self.basis_text(target)}", 1)
                      for name, target in item["targets"].items() if name != WHOLE_PROVIDER]
        return lines

    def state_text(self, item_id, found, why=True):
        """一項或一個對象的狀態與原因；事前確認連答案。why 是 False 就不寫原因。"""
        text = self.state_labels[found["state"]] + (f"：{found['answer']}" if found.get("answer") is not None else "")
        reason = found["reason"] if why else None
        words = reason and (self.why_not_tested(item_id, reason) if reason == "other_site" else reason_text(reason))
        return text + in_brackets([words] if words else [])

    def cases_text(self, item):
        """全檢表的項目由哪幾個 case 判定、各是什麼狀態。"""
        cases = item.get("parts", {"cases": {}})["cases"]
        return "；見 " + join(f"{self.label(case)}（{self.state_labels[state]}）" for case, state in cases.items()) if cases else ""

    def basis_text(self, target):
        """一個對象依據的那一筆結果列：最新一筆算數、而且結果跟現在的狀態相同的；沒有相同的，用最新一筆算數的。都沒有就是空的。"""
        rows = [row for row in self.rows_numbered(target["rows"]) if row["valid"]]
        shown = [row for row in rows if row["verdict"] == target["state"]] or rows
        return f"；{self.row_text(shown[-1])}" if shown else ""

    # ---- 合起來 ----

    def text(self):
        title = f"# 清單測試結果　{one_line(self.data.site)}　{one_line(self.name)}　{self.provider['type']}　{common.PLATFORMS[self.data.plan['platform']]}　{self.info['created_at'][:10]}"
        sections = (
            ("未通過", self.failed()),
            ("沒測", self.not_tested()),
            ("還沒改回的設定", self.settings_left()),
            ("待複查", self.waiting_for_review()),
            ("待人工確認", self.to_decide()),
            ("無此功能與無法測試", self.without_a_result()),
            ("判定沒有這個功能的（請看一次）", self.no_feature_to_look_at()),
            ("AI 更正過的", self.corrected()),
            ("其他發現（清單上沒有的問題，不影響完成度）", self.other_findings()),
            ("Bug（登記到哪裡）", list(map(bullet, self.bugs.lines()))),
            ("表單（填了哪些）", self.in_groups(self.filled.details())),
            ("確認後改過文字的項目（請核對）", self.reworded_items()),
            ("測試人員的裁決與指定不測（請核對原話）", self.decisions()),
            ("其他遊戲與入口（不影響結果）", self.others()),
            ("這次沒有涵蓋", self.not_covered()),
            ("每一項的結果", self.results()),
        )
        blocks = [title, "\n".join(self.overview()), "\n".join(self.counts())]
        blocks += [f"## {heading}\n\n" + "\n".join(lines) for heading, lines in sections if lines]
        return "\n\n".join(blocks) + "\n"


def file_name(provider_name):
    return f"summary-{common.safe_name(provider_name)}.md"


def filled_so_far(session, current):
    """結果填進表單的進度（fill.progress）。這兩種情況比不出來，報告的其他部分照樣要寫得出來。"""
    listed = {provider["name"] for provider in common.read_session(session, "lists", "tabs.json")["providers"]}
    if listed != set(current["providers"]):
        problem = "清單與計畫的遊戲商不同：計畫改好、確認過以後，才看得出填了哪些"
    elif not any(common.same_path(site.session, session) for site in runs.sites_of(session)):
        problem = "這個資料夾是複製的，或改過名稱：在原本的資料夾執行，才看得出填了哪些"
    else:
        return fill.progress(session, current)
    return {"tabs": [], "records": None, "problems": [problem]}


def reports(session):
    """（status.json 的內容, {檔名: 報告}）。"""
    data = status.Data(session)
    current = status.build_from(data)
    info, filled = common.read_session(session, "session.json"), filled_so_far(session, current)
    approval = common.read_session(session, plan_approve.RECORD) if os.path.exists(os.path.join(session, plan_approve.RECORD)) else None
    reworded, changed, not_restored = plan_approve.reworded(session), settings.read(session), settings.still_open(session)
    return current, {file_name(provider["name"]): Report(data, provider, current, info, approval, filled, reworded, changed, not_restored).text()
                     for provider in data.plan["providers"]}


def main(argv=None):
    common.setup_io()
    ap = common.ArgParser(description=__doc__.split("\n")[0])
    ap.add_argument("--session", required=True, help="session_init.py 建立的資料夾")
    a = ap.parse_args(argv)
    try:
        current, texts = reports(a.session)
    except status.UNREADABLE as e:
        return common.fail([f"--session：讀不到 {a.session} 裡需要的檔案（{type(e).__name__}：{e}）"])
    contents = {**texts, status.OUTPUT: common.json_text(current)}  # status.json 最後換：它是新的，報告就一定也是新的
    try:
        common.write_texts_atomic({os.path.join(a.session, name): text for name, text in contents.items()})
    except OSError as e:
        return common.fail([common.cannot_write(e)])
    common.emit({"ok": True, "files": list(texts)})
    return common.EXIT_OK


if __name__ == "__main__":
    sys.exit(main())
