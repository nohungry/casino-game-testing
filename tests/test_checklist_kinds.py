# -*- coding: utf-8 -*-
"""kinds.py：每一種檢查什麼情況算通過、什麼情況不算有效的紀錄。每一種都要有應該通過與必須擋下的樣本。

資料全部是編造的；直接呼叫純函式。
"""

import os, sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from checklist_samples import *  # noqa: E402,F403
import kinds  # noqa: E402


def ev(n, t0=1_700_000_000):
    return [{"path": f"evidence/{i}.png", "mtime_epoch": t0 + i, "sha256": f"{i:064x}"} for i in range(n)]


STILL = [{**e, "sha256": "0" * 64} for e in ev(3)]  # 時間不同、內容完全一樣的三張
V = {"kind": "visual", "provider": "甲", "verdict": "pass", "observed": {"looked_at": "入口", "seen": "圖正常"}, "evidence": ev(1)}
E = {"kind": "visual", "motion": False, "search_places": ["遊戲選單"], "allowed": ["是", "否"]}
M, X, P = {**E, "motion": True}, {**E, "kind": "text_match"}, {**E, "kind": "precheck"}
T = lambda a, b, v="pass", where=("前台", "後台"): {
    "kind": "text_match",
    "provider": "甲",
    "verdict": v,
    "evidence": ev(1),
    "observed": {"a": {"where": where[0], "text": a}, "b": {"where": where[1], "text": b}},
}
SEARCHED = {"searched": [{"place": "遊戲選單", "evidence": 0}]}
Q = lambda answer: {"kind": "precheck", "provider": "甲", "verdict": "answered", "observed": {"answer": answer}, "evidence": ev(1)}

SAMPLES = {  # kind -> {"green": [(row, entry, verdict)], "red": [(row, entry, problem)]}
    "visual": {
        "green": [
            (V, E, "pass"),
            ({**V, "evidence": ev(3)}, M, "pass"),
            ({**V, "verdict": "no_feature", "observed": SEARCHED}, M, "no_feature"),
            ({**V, "verdict": "no_feature", "observed": {"searched": [{"place": " 遊戲\u200b選單 ", "evidence": 0}]}}, E, "no_feature"),
            ({**V, "verdict": "cannot_test", "observed": {}, "reason_code": "environment_down"}, M, "cannot_test"),
            ({**V, "verdict": "fail", "evidence": STILL}, M, "fail"),  # 沒有在動，就是未通過
            ({**V, "evidence": [*STILL[:2], ev(3)[2]]}, M, "pass"),  # 三張裡有一張不同，就是有在動
            *[({**V, "verdict": "no_feature", "observed": {"searched": [{"place": place, "evidence": 0}]}}, {**E, "search_places": ["{遊戲商}的選單"]}, "no_feature")
              for place in ("甲的選單", "{遊戲商}的選單")],
        ],
        "red": [
            ({**V, "evidence": []}, E, "evidence_missing"),
            ({**V, "observed": {"looked_at": "入口", "seen": ""}}, E, "observed_missing"),
            ({**V, "observed": {"looked_at": "入口", "seen": "…"}}, E, "observed_missing"),
            ({**V, "observed": {"looked_at": "入口", "seen": "\u3164"}}, E, "observed_missing"),  # 看不見的字元
            ({**V, "evidence": ev(2)}, M, "motion_needs_three"),
            ({**V, "evidence": [ev(1)[0]] * 3}, M, "motion_needs_three"),
            ({**V, "evidence": STILL}, M, "motion_same_image"),
            ({**V, "verdict": "no_feature", "observed": {"searched": [{"place": "乙的選單", "evidence": 0}]}}, {**E, "search_places": ["{遊戲商}的選單"]}, "search_incomplete"),
            ({**V, "verdict": "no_feature", "observed": {**V["observed"], "searched": []}}, E, "search_incomplete"),
            ({**V, "verdict": "no_feature", "observed": {"searched": [{"evidence": 0}]}}, E, "search_incomplete"),
            ({**V, "verdict": "cannot_test"}, E, "reason_missing"),
            ({**V, "verdict": "no_feature", "observed": {"searched": [{"place": "遊戲選單", "evidence": 1}]}}, E, "search_incomplete"),
            ({**V, "observed": {"looked_at": "", "seen": "圖正常"}}, E, "observed_missing"),
            ({**V, "observed": {"looked_at": 1, "seen": ["圖正常"]}}, E, "observed_missing"),
            ({**V, "verdict": "answered"}, E, "verdict_not_allowed"),
            (V, X, "entry_changed"),
        ],
    },
    "text_match": {
        "green": [
            (T("甲  遊戲 ", "甲\u200b 遊戲"), X, "pass"),
            (T("甲", "乙", "fail"), X, "fail"),
            ({**T("", ""), "verdict": "no_feature", "observed": SEARCHED}, X, "no_feature"),
            ({**T("甲", ""), "verdict": "cannot_test", "reason_code": "environment_down"}, X, "cannot_test"),
        ],
        "red": [
            (T("", ""), X, "empty_side"),
            (T("甲", ""), X, "empty_side"),
            ({**T("甲", "甲"), "evidence": []}, X, "evidence_missing"),
            ({**T("甲", "甲"), "observed": {}}, X, "observed_missing"),
            (T("甲", "甲", where=("前台", "")), X, "observed_missing"),
            (T("甲", "甲", where=(" \u200b", "後台")), X, "observed_missing"),
            (T("甲", 1), X, "observed_missing"),
            (T("甲", "甲", where=("前台選單", "前台\u200b選單 ")), X, "same_place"),
            (T("甲", "乙", "pass"), X, "ai_verdict_differs"),
            ({**T("", ""), "verdict": "no_feature", "observed": SEARCHED}, {**X, "search_places": ["遊戲選單", "設定頁"]}, "search_incomplete"),
        ],
    },
    "precheck": {
        "green": [(Q("是"), P, "answered")],
        "red": [
            (Q("也許"), P, "answer_not_allowed"),
            (Q(["是"]), P, "answer_not_allowed"),
            ({**Q("是"), "evidence": []}, P, "evidence_missing"),
        ],
    },
}


class Kinds(unittest.TestCase):
    def test_every_available_kind_has_red_and_green_samples(self):
        for k, d in kinds.KINDS.items():
            if d["stage"] <= kinds.STAGE_AVAILABLE:
                self.assertTrue(SAMPLES.get(k, {}).get("green") and SAMPLES[k]["red"], f"{k} 缺樣本")

    def test_samples(self):
        for k, d in SAMPLES.items():
            for n, (row, entry, verdict) in enumerate(d["green"]):
                with self.subTest(k, green=n):
                    self.assertEqual(kinds.judge(row, entry), {"problems": [], "evaluated": True, "verdict": verdict})
            for n, (row, entry, problem) in enumerate(d["red"]):
                with self.subTest(k, red=n):
                    j = kinds.judge(row, entry)
                    self.assertIn(problem, j["problems"])
                    self.assertEqual(j["evaluated"], problem == "ai_verdict_differs")

    def test_text_mismatch_is_a_fail_not_an_invalid_row(self):
        j = kinds.judge(T("甲", "乙", "pass"), X)
        self.assertEqual((j["evaluated"], j["verdict"]), (True, "fail"))

    def test_later_stage_kind_is_not_available(self):
        self.assertEqual(kinds.judge({**V, "kind": "money"}, {**E, "kind": "money"})["problems"], ["kind_not_available"])

    def test_every_problem_has_a_chinese_text(self):
        used = {p for d in SAMPLES.values() for _, _, p in d["red"]} - {"ai_verdict_differs"}
        self.assertEqual(set(kinds.PROBLEM_LABELS), used | {"kind_not_available", "evidence_changed"})

    def test_allowed_answers(self):
        self.assertEqual(kinds.allowed_answers({"values_seen": ["否", "單一錢包"]}), ["是", "否", "單一錢包"])

    def test_document_lists_every_kind(self):
        table = read_text(os.path.join(ROOT, "docs", "checklist-run.md")).split("<!-- kinds:begin -->")[1].split("<!-- kinds:end -->")[0]
        who = {"ai": "AI", "program": "程式"}
        self.assertEqual(table.strip().splitlines()[2:], [f"| `{k}` | {d['label']} | {who[d['judge']]} | {d['stage']} |" for k, d in kinds.KINDS.items()])


if __name__ == "__main__":
    unittest.main()
