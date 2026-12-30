#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""sites_report.py — 好幾站一起測時，全部站點的報告：每一站做到哪裡，哪些項目不是每一站都通過。不是命令列程式，由 runs.py report 使用。

內容全部由檔案產生。表格每一站一欄：還沒測的、不在那一站範圍的、讀不出來的，都寫在格子裡，不留空白，也不算成通過。
這份只列結果；看到什麼、證據是哪一張截圖，在各站資料夾裡的報告（summary.py 寫的）。
後台還有設定沒改回的站，寫在「各站做到哪裡」那一站的第一行（哪幾筆，編號同 settings.py）。
每一項的結果是 AI 看畫面寫的，這裡只把各站的放在一起，不另外計算或比對；報告開頭每次都寫明這一點，全部通過時也一樣。
"""
import collections
import os

import common
import plan_approve
import status
import summary
from build_snapshot import index_items
from common import case_name, join
from targets import WHOLE_PROVIDER

SECTIONS = {"checklist": "全檢表", "cases": "Case", "prechecks": "事前確認"}  # status.json 裡的三種項目
FINISHED = {"complete": "完成", "complete_with_exclusions": "完成（有同意不測的項目）"}
OUT_OF_SCOPE = "不在這一站的範圍"
JUDGED_BY_AI = "每一項通不通過與金額都由 AI 看畫面判定，程式沒有另外計算或比對；這份只把各站的結果放在一起"


def has_result(item):
    """這一項有沒有測過：有寫過結果，或測試人員決定過。"""
    return item["state"] not in ("not_tested", "excluded") or any(target["rows"] for target in item["targets"].values())


def result_text(item, labels):
    """一項在一站的結果：是什麼、為什麼、哪幾款未通過、哪幾款還沒有結果。"""
    if item["state"] == "answered":
        return f"{labels['answered']}：{item['answer']}"
    failed = [name for name, target in item["targets"].items() if target["state"] == "fail" and name != WHOLE_PROVIDER]
    why = "要在別的站測" if item["reason"] == "other_site" else item["reason"] and summary.reason_text(item["reason"])
    text = labels[item["state"]] + (f"（{join(failed)}）" if failed else "") + (f"：{why}" if why else "")
    return text + (f"；還沒有結果：{join(item['unfinished'])}" if item["state"] == "fail" and item["unfinished"] else "")


class SiteResult:
    """一站的結果。notes 是要先知道的事（計畫沒確認、只測幾項、後台設定還沒改回、還沒開始測）；沒有結果可以看時 providers 是空的，missing 是格子裡要寫的字。"""

    def __init__(self, site):
        self.label, self.session = site.label, site.session
        self.providers, self.snapshot, self.missing, self.notes = {}, None, "還沒測", []
        if not os.path.exists(os.path.join(site.session, "plan.json")):
            self.notes = ["還沒有計畫，每一項都還沒測"]
            return
        try:
            self.read()
        except status.UNREADABLE as e:
            self.providers, self.missing, self.notes = {}, "讀不出來", [f"紀錄讀不出來（{type(e).__name__}：{e}），這份報告沒有它的結果"]

    def read(self):
        found, only = status.build(self.session)["providers"], common.read_session(self.session, "plan.json")["only"]
        self.snapshot = common.read_session(self.session, "lists", "test-list.json")
        self.notes = [plan_approve.LABELS[code] for code in status.approval_problems(self.session)]
        self.notes += [f"只測指定的 {len(only)} 項，清單的其他項目不在這一站的範圍"] if only else []
        still_open = next((provider["settings"]["open"] for provider in found.values()), [])  # 設定是整站的，每一間遊戲商列的都相同
        self.notes += [f"後台還有 {len(still_open)} 筆設定沒改回（{join(still_open)}）"] if still_open else []
        self.providers = found
        if not any(has_result(item) for name in found for item in self.items(name).values()):
            self.providers = {}
            self.notes.append("還沒開始測，每一項都還沒測")

    def items(self, provider):
        """這間遊戲商在這一站範圍裡的項目：{識別碼: status.json 裡的內容}。"""
        return {item_id: item for section in SECTIONS for item_id, item in self.providers.get(provider, {}).get(section, {}).items()}


class SitesReport:
    """sites 是這次的全部站點（runs.Site），照順序。"""

    def __init__(self, sites):
        self.results = [SiteResult(site) for site in sites]
        self.tested = [result for result in self.results if result.providers]
        if self.tested:
            snapshot = self.tested[0].snapshot
            self.index, self.labels = index_items(snapshot), {**snapshot["verdict_labels"], **status.STATE_LABELS}

    def text(self):
        lines = ["# " + summary.one_line(f"全部站點的結果：{join(result.label for result in self.results)}"), "", summary.bullet(f"報告產生時間：{common.now_ts()}；細節看各站資料夾裡的報告"),
                 summary.bullet(JUDGED_BY_AI), *self.different_lists(), "", "## 各站做到哪裡", "", *(line for result in self.results for line in self.about_site(result))]
        providers = dict.fromkeys(name for result in self.tested for name in result.providers)
        return "\n".join([*lines, *(line for name in providers for line in self.about_provider(name))]) + "\n"

    def different_lists(self):
        """清單不同的站：同一個項次可能是不同的 case，放在同一列比會比錯。"""
        first = self.tested[0] if self.tested else None
        others = [result.label for result in self.tested if result.snapshot["sha256"] != first.snapshot["sha256"]]
        return [summary.bullet(f"{join(others)}的清單跟{first.label}不同，同一個項次可能是不同的 case：下面的表格只供參考，以各站自己的報告為準")] if others else []

    def about_site(self, result):
        lines = [summary.bullet(result.label + ("：" if result.notes else "") + "；".join(result.notes))]
        for name, found in result.providers.items():
            done = FINISHED.get(found["completion"]) or (f"還沒完成，還有 {found['can_do']} 件可以做" if found["can_do"] else "還沒完成：能做的都做完了，還有項目沒有測")
            counts = [f"{title} " + join(f"{self.labels[state]} {number}" for state, number in found["counts"][section].items())
                      for section, title in SECTIONS.items() if found["counts"][section]]
            lines.append(summary.bullet("；".join([f"{name}（{found['type']}）：{done}", *counts]), 1))
        return lines

    # ---- 一間遊戲商 ----

    def about_provider(self, name):
        """不是每一站都通過的項目，一站一欄；其他的只寫幾項、在哪幾站通過。"""
        items = {result.label: result.items(name) for result in self.results}
        ids = [item_id for item_id in self.index if any(item_id in found for found in items.values())]
        differ = [item_id for item_id in ids if not self.all_passed([found[item_id] for found in items.values() if item_id in found])]
        lines = ["", f"## {summary.one_line(name)}", ""]
        if differ:
            lines += [f"有測的站裡，有任何一站不是通過的 {len(differ)} 項：", "", self.row(["項目", *items]), "|" + " --- |" * (len(items) + 1)]
            lines += [*(self.item_row(item_id, name, items) for item_id in differ), ""]
        return lines + self.passed_lines([item_id for item_id in ids if item_id not in differ], items)

    @staticmethod
    def all_passed(found):
        """有測這一項的每一站都通過；事前確認是每一站都回答了，而且答案相同。"""
        return {item["state"] for item in found} == {"pass"} or (all(item["state"] == "answered" for item in found) and len({item["answer"] for item in found}) == 1)

    @staticmethod
    def row(cells):
        """表格的一列。文字裡的 | 不能變成另一欄。"""
        return "| " + " | ".join(summary.one_line(text).replace("|", "\\|") for text in cells) + " |"

    def item_row(self, item_id, name, items):
        shown = [result_text(items[result.label][item_id], self.labels) if item_id in items[result.label] else OUT_OF_SCOPE if result.providers else result.missing
                 for result in self.results]
        return self.row([case_name(common.fill_name(self.index[item_id]["label"], name)), *shown])

    def passed_lines(self, ids, items):
        """沒有列出來的有幾項、是在哪幾站通過的；其他站也寫出來，才不會看起來像每一站都測過。"""
        is_question = lambda item_id: self.index[item_id]["section"] == "precheck"
        groups = collections.Counter((is_question(item_id), tuple(label for label, found in items.items() if item_id in found)) for item_id in ids)
        lines = []
        for (question, labels), count in sorted(groups.items(), key=lambda group: group[0][0]):
            others = [f"{result.label}{result.missing}" if not result.providers else f"不在{result.label}的範圍" for result in self.results if result.label not in labels]
            same = f"事前確認 {count} 題，{join(labels)}{'的答案相同' if len(labels) > 1 else '回答了'}" if question else f"另外 {count} 項在{join(labels)}都通過"
            lines.append(summary.bullet("；".join([same, *others])))
        return lines
