#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""form_report.py — 報告裡跟表單有關的部分：看到的問題登記到哪裡、結果填了哪些。不是命令列程式，由 summary.py 使用。

  - BugReport：總計那一行、每一個問題現在的情況、測試人員對它說過的話；資料來自 bugs.py。
  - FillReport：總計那一行、每個分頁還有哪些沒填；資料來自 fill.py，比的是最後一次讀到的表單內容。
    投注紀錄的每一列是 AI 給的、程式沒有存，所以只說這一站寫過的列現在還在不在；還有幾列沒寫，看不出來。
  - accepted_differences()：表單跟應該的樣子不同，測試人員說過沒關係的。
"""
import bugs
import common
import runs
import sheet_batch
import sheet_layout
from bug_records import BUGS, STATES, place_of, read_log
from common import case_name, in_brackets, join


class BugReport:
    """一間遊戲商看到的問題登記到哪裡。站點可能有好幾個，Bug 是合起來登記的；usable 是這一站的結果現在能不能用。"""

    # 開頭那一行的說法 → 算在裡面的狀態（bug_records.STATES）
    WORDS = {"已登記": ("registered",), "確定、還沒登記完": ("to_write", "written", "in_batch", "add_site"), "待測試人員決定": ("ask",),
             "還要再測或複查": ("to_do",), "不登記": ("declined", "not_a_bug", "same_as")}

    def __init__(self, session, provider, site, usable):
        self.site, self.usable, self.found, self.decided, self.problem = site, usable, [], [], None
        try:
            self.found = bugs.about(session, provider)
            self.decided = [record for record in read_log(runs.sites_of(session)[0].session, BUGS)
                            if record["type"] == "decided" and record["key"].startswith(f"{provider}:")]
        except common.Refused as e:
            self.problem = "；".join(e.args)

    def total(self):
        if self.problem:
            return f"Bug：讀不到登記的紀錄（{self.problem}）"
        counts = [f"{words} {count} 筆" for words, states in self.WORDS.items()
                  if (count := sum(each["state"] in states or ("ask" in states and bool(each.get("undecided"))) for each in self.found))]
        return "Bug：" + "；".join([*([join(counts)] if counts else []), *([] if self.usable else ["這一站的結果現在不能用，看到的問題沒有算進來"])] or ["目前沒有看到"])

    def lines(self):
        """每一個問題現在的情況。要測試人員決定的，附上看到什麼。"""
        return [f"{case_name(each['label'])}{in_brackets(self.where(each))}：{'；'.join(filter(None, self.about(each)))}" for each in self.found]

    def where(self, bug):
        """哪幾款遊戲；別站也看到的，連站點一起寫。"""
        left_out = {*bug.get("undecided", ()), *bug.get("refused", ())}  # 沒有算進來的地方另外寫，不列在「已經登記」旁邊
        sites = dict.fromkeys(entry["site"] for entry in bug["seen"] if place_of(entry) not in left_out)
        return [*(sites if set(sites) - {self.site} else ()), *bug["games"]]

    @staticmethod
    def about(bug):
        seen = dict.fromkeys(entry["text"] for entry in bug["seen"]) if bug["state"] == "ask" else ()
        left = [f"{'、'.join(bug[key])} 沒有複查過，{words}" for key, words in (("undecided", "沒有登記，待測試人員決定"), ("refused", "測試人員決定不登記")) if bug.get(key)]
        return [STATES[bug["state"]], bug["why"], *seen, *bug["changed"], *left]

    def decisions(self):
        """測試人員說要不要登記的每一句話。"""
        names = {each["key"]: case_name(each["label"]) for each in self.found}
        part = lambda record: f"（只針對沒有複查的 {'、'.join(record['covers'])}）" if record.get("part") else ""
        return [f"Bug「{names.get(record['key'], record['key'])}」{part(record)}：{'登記' if record['register'] else '不登記'}「{record['quote']}」" for record in self.decided]


class FillReport:
    """一間遊戲商的結果填了哪些。progress 是 fill.progress() 的內容：分頁是這間遊戲商的，投注紀錄是全部遊戲商一起的。"""

    # fill.py 的代碼 → 總計那一行的說法
    COUNTED = {"filled": "已經填好", "to_write": "還要寫", "no_result": "還沒有結果", "by_others": "還沒有結果但有別人寫的字", "conflicts": "要測試人員看過才能寫",
               "hidden": "在隱藏的列而沒有填"}
    # 沒有填的格子 → 說明
    NOT_WRITTEN = {"conflicts": "沒有寫，要請測試人員看過", "hidden": "沒有填", "by_others": "沒有結果，表單上的字不是程式寫的，沒有動"}

    def __init__(self, progress, provider):
        self.tabs = [tab for tab in progress["tabs"] if tab["provider"] == provider]
        self.records, self.problems, self.notes = progress["records"], progress["problems"], progress.get("notes") or []

    def total(self):
        count = lambda key: sum(len(tab[key]) if isinstance(tab[key], list) else tab[key] for tab in self.tabs)
        done = join(f"{words} {count(key)} 格" for key, words in self.COUNTED.items() if key == "filled" or count(key)) if self.tabs else "還看不出填了哪些"
        return f"填表：{done}" + ("；還不能比的見「表單」" if self.problems else "")

    def details(self):
        """[(分頁, 沒有填的各是哪些)]，再來是投注紀錄、填表時的提醒，最後是還不能比的。"""
        found = [(f"{self.tab_name(tab)}：已經填好 {tab['filled']} 格、還要寫 {tab['to_write']} 格", self.cells_left(tab)) for tab in self.tabs]
        if self.records:
            changed = [f"寫過以後被改掉，沒有再動：{each['row']}：{each['why']}" for each in self.records["conflicts"]]
            found.append((f"{self.tab_name(self.records)}，全部遊戲商：這一站寫過的列有 {self.records['filled']} 列還是寫的內容；還有幾列沒寫，這裡看不出來", changed))
        found += [("填表時的提醒", self.notes)] if self.notes else []
        return found + ([("還不能比的", self.problems)] if self.problems else [])

    @staticmethod
    def tab_name(tab):
        return f"「{tab['tab']}」（{tab['read_at']} 讀的）"

    def cells_left(self, tab):
        """一個分頁沒有填的格子，原因相同的寫在一起。"""
        lines = []
        for key, words in self.NOT_WRITTEN.items():
            labels = {}
            for cell in tab[key]:
                labels.setdefault(cell["why"], []).append(case_name(cell["label"]))
            lines += [f"{words}：{why}：{join(names)}" for why, names in labels.items()]
        return lines


def accepted_differences(session):
    """測試人員說明過的，表單跟應該的樣子不同的地方：[（什麼時候與原話, 哪些地方）]。表單是全部遊戲商一起的，每一份報告都寫。"""
    adding = [("補分頁與欄位時", each) for each in sheet_layout.state_of(session)["accepted"]]
    writing = [(f"寫完第 {n} 批以後", each) for n, each in sheet_batch.checked(session).items() if each["quote"] is not None]
    return [(f"表單跟應該的樣子不同（{when}）：接受「{each['quote']}」", each["differences"]) for when, each in adding + writing]
