# -*- coding: utf-8 -*-
"""kinds.py：種類只是名稱；一筆結果列該寫的有沒有寫齊。寫齊了，結果就是 AI 寫的那一個；沒寫齊就不算數。

每一種種類都要有算數的與不算數的樣本。資料全部是編造的；直接呼叫純函式。
"""

import os, sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from checklist_samples import *  # noqa: E402,F403
import kinds  # noqa: E402

CODES = ["visual", "text_match", "precheck", "money", "wallet_carry", "record_match", "report_field", "flow", "blocked", "unaffected", "report_total"]
# 整合時會拿掉的程式：這一組的程式不能再匯入它們
REMOVED = {"bets", "bet_rules", "bet_checks", "bills", "judges", "judge_base", "judge_reports", "facts", "facts_status", "facts_report", "setting_rules",
           "page_capture", "clicks"}
MINE = ("kinds.py", "checks_append.py", "checks_validate.py", "audit.py", "targets.py")


def ev(n, t0=1_700_000_000):
    return [{"path": f"evidence/{i}.png", "mtime_epoch": t0 + i, "sha256": f"{i:064x}"} for i in range(n)]


STILL = [{**e, "sha256": "0" * 64} for e in ev(3)]  # 時間不同、內容完全一樣的三張
LOOKED = {"looked_at": "入口", "seen": "圖正常"}
SEARCHED = {"searched": [{"place": "遊戲選單", "evidence": 0}]}
BETS = {"bets": [{"member": "member01", "game": "遊戲一", "stake": "1.00", "before": "1,000.00", "after": "999.50", "win": "0.50", "bill_no": None, "note": None}],
        "values": {"投注報表總計": "16,424.53"}, "shots": ["下注前"]}
SIDES = lambda a, b, where=("前台", "後台"): {"a": {"where": where[0], "text": a}, "b": {"where": where[1], "text": b}}


def planned(kind="visual", **over):
    """計畫裡的一項：judge() 會看的欄位。"""
    return {"kind": kind, "motion": False, "search_places": ["遊戲選單"], "allowed": ["是", "否"] if kind == "precheck" else None, **over}


def wrote(kind="visual", verdict="pass", observed=LOOKED, files=1, **over):
    """一筆結果列；files 是幾張截圖，或截圖的清單。"""
    return {"kind": kind, "provider": "甲", "verdict": verdict, "observed": observed, "evidence": ev(files) if isinstance(files, int) else files, "reason_code": None, **over}


def answer(value, **over):
    return wrote("precheck", "answered", {"answer": value}, **over)


def every_kind(kind):
    """事前確認以外的每一種都一樣：{"green": [(結果列, 計畫的那一項, 結果)], "red": [(結果列, 計畫的那一項, 不算數的原因)]}。"""
    E = planned(kind)
    return {
        "green": [
            (wrote(kind), E, "pass"),
            (wrote(kind, "fail", {"looked_at": "入口", "seen": "圖破了"}), E, "fail"),
            (wrote(kind, "no_feature", SEARCHED), E, "no_feature"),
            (wrote(kind, "cannot_test", {}, reason_code="environment_down"), E, "cannot_test"),
            (wrote(kind, observed={**LOOKED, **BETS, "自己加的": [1, {"x": None}]}), E, "pass"),  # 其他的鍵不管
        ],
        "red": [
            (wrote(kind, files=0), E, "evidence_missing"),
            (wrote(kind, "fail", files=0), E, "evidence_missing"),
            (wrote(kind, observed={"looked_at": "入口"}), E, "observed_missing"),
            (wrote(kind, "fail", {"seen": "圖破了"}), E, "observed_missing"),
            (wrote(kind, observed=BETS), E, "observed_missing"),  # 只抄了數字，沒有寫看了什麼、看到什麼
            (wrote(kind, "answered"), E, "verdict_not_allowed"),
            (wrote(kind, None), E, "verdict_not_allowed"),  # 舊版由程式寫的列沒有結果
            (wrote(kind, "no_feature", LOOKED), E, "search_incomplete"),
            (wrote(kind, "cannot_test", LOOKED), E, "reason_missing"),
            (wrote(kind, "cannot_test", {}, reason_code="later"), E, "reason_missing"),
            (wrote(kind), planned("precheck"), "entry_changed"),
            (wrote(kind, files=2), planned(kind, motion=True), "motion_needs_three"),
        ],
    }


M = planned(motion=True)
SAMPLES = {kind: every_kind(kind) for kind in CODES if kind != "precheck"}
MORE = {
    "visual": {
        "green": [
            (wrote(files=3), M, "pass"),
            (wrote(verdict="no_feature", observed=SEARCHED), M, "no_feature"),
            (wrote(verdict="no_feature", observed={"searched": [{"place": " 遊戲\u200b選單 ", "evidence": 0}]}), planned(), "no_feature"),
            (wrote(verdict="cannot_test", observed={}, reason_code="environment_down"), M, "cannot_test"),
            (wrote(verdict="fail", files=STILL), M, "fail"),  # 沒有在動，就是未通過
            (wrote(files=[*STILL[:2], ev(3)[2]]), M, "pass"),  # 三張裡有一張不同，就是有在動
            *[(wrote(verdict="no_feature", observed={"searched": [{"place": place, "evidence": 0}]}), planned(search_places=["{遊戲商}的選單"]), "no_feature")
              for place in ("甲的選單", "{遊戲商}的選單")],
        ],
        "red": [
            (wrote(observed={"looked_at": "入口", "seen": ""}), planned(), "observed_missing"),
            (wrote(observed={"looked_at": "入口", "seen": "…"}), planned(), "observed_missing"),
            (wrote(observed={"looked_at": "入口", "seen": "\u3164"}), planned(), "observed_missing"),  # 看不見的字元
            (wrote(observed={"looked_at": "", "seen": "圖正常"}), planned(), "observed_missing"),
            (wrote(observed={"looked_at": 1, "seen": ["圖正常"]}), planned(), "observed_missing"),
            (wrote(files=[ev(1)[0]] * 3), M, "motion_needs_three"),
            (wrote(files=STILL), M, "motion_same_image"),
            (wrote(verdict="no_feature", observed={"searched": [{"place": "乙的選單", "evidence": 0}]}), planned(search_places=["{遊戲商}的選單"]), "search_incomplete"),
            (wrote(verdict="no_feature", observed={**LOOKED, "searched": []}), planned(), "search_incomplete"),
            (wrote(verdict="no_feature", observed={"searched": [{"evidence": 0}]}), planned(), "search_incomplete"),
            (wrote(verdict="no_feature", observed={"searched": [{"place": "遊戲選單", "evidence": 1}]}), planned(), "search_incomplete"),  # 沒有那一張截圖
            (wrote(verdict="no_feature", observed={"searched": [{"place": "遊戲選單", "evidence": True}]}), planned(), "search_incomplete"),
            (wrote(verdict="no_feature", observed=SEARCHED), planned(search_places=["遊戲選單", "設定頁"]), "search_incomplete"),
            (wrote(verdict="no_feature", observed={"searched": "遊戲選單"}), planned(), "search_incomplete"),  # 舊的紀錄可能不是清單
            (wrote(verdict="no_feature", observed={"searched": ["遊戲選單"]}), planned(), "search_incomplete"),
        ],
    },
    "text_match": {
        "green": [(wrote("text_match", "fail", {**LOOKED, **SIDES("甲", "乙")}), planned("text_match"), "fail")],
        "red": [(wrote("text_match", observed=SIDES("甲", "甲")), planned("text_match"), "observed_missing")],  # 只寫兩處的文字不夠：每一種都要寫看了什麼、看到什麼
    },
    "flow": {
        "green": [(wrote("flow", files=3), planned("flow", motion=True), "pass")],
        "red": [(wrote("flow", files=STILL), planned("flow", motion=True), "motion_same_image")],  # 動畫的檢查不分種類
    },
}
for kind, more in MORE.items():
    for colour in ("green", "red"):
        SAMPLES[kind][colour] += more[colour]
P = planned("precheck")
SAMPLES["precheck"] = {
    "green": [(answer("是"), P, "answered"), (answer("單一錢包"), planned("precheck", allowed=["是", "否", "單一錢包"]), "answered")],
    "red": [
        (answer("也許"), P, "answer_not_allowed"),
        (answer(["是"]), P, "answer_not_allowed"),
        (wrote("precheck", "answered", LOOKED), P, "answer_not_allowed"),  # 沒有寫答案
        (answer("是", files=0), P, "evidence_missing"),
        (wrote("precheck", "pass", {"answer": "是", **LOOKED}), P, "verdict_not_allowed"),
        (wrote("precheck", "no_feature", {"answer": "是", **SEARCHED}), P, "verdict_not_allowed"),
        (wrote("precheck", "cannot_test", {"answer": "是"}, reason_code="environment_down"), P, "verdict_not_allowed"),
        (answer("是"), planned(), "entry_changed"),
    ],
}

# 以前由程式比對、算出來的，現在照 AI 寫的：（說明, 結果列, 計畫的那一項）。每一筆以前都不算數，或會被程式改成別的結果
X, MONEY = planned("text_match"), planned("money")
NOW_AS_WRITTEN = [
    ("兩處的文字不同，AI 寫通過", wrote("text_match", observed={**LOOKED, **SIDES("甲", "乙")}), X),
    ("比對的一邊沒有文字", wrote("text_match", observed={**LOOKED, **SIDES("甲", "")}), X),
    ("比對的兩邊寫同一個地方", wrote("text_match", observed={**LOOKED, **SIDES("甲", "甲", ("前台選單", "前台\u200b選單 "))}), X),
    ("文字比對沒有寫兩處的文字", wrote("text_match"), X),
    ("下注金額沒有列出是哪幾注", wrote("money"), MONEY),
    ("下注金額的未通過由 AI 寫", wrote("money", "fail", {"looked_at": "結算後的餘額", "seen": "下注前 1,000.00，投注 1.00，結算後 998.00；少了 1.00"}), MONEY),
    ("沒有中獎的原因不跟下注紀錄核對", wrote("money", "cannot_test", {}, reason_code="no_win_in_rounds"), MONEY),
    ("報表合計不用寫兩份報表的讀數", wrote("report_total"), planned("report_total")),
    ("應被擋下不用寫是哪一批設定", wrote("blocked"), planned("blocked")),
]


def judge(row, entry):
    return kinds.judge({"target": {"game": "G1", "entrance": None}, **row}, entry)


class Kinds(unittest.TestCase):
    def test_a_kind_is_only_a_name(self):
        self.assertEqual(list(kinds.KINDS), CODES)
        for kind, about in kinds.KINDS.items():
            with self.subTest(kind):
                self.assertEqual(list(about), ["label"])  # 沒有誰判定、需要什麼能力
                self.assertEqual(kinds.check_text(kind), about["label"])
        self.assertEqual(len({about["label"] for about in kinds.KINDS.values()}), len(CODES))

    def test_what_the_plan_used_for_program_judging_is_gone(self):
        for name in ("WAITING", "NOTES", "MONEY_TERMS", "wrong_params", "needs_of", "setting_of", "wrong_fields", "by_evidence_time", "Case"):
            with self.subTest(name):
                self.assertFalse(hasattr(kinds, name))
        for name in ("VERDICTS", "CANNOT_TEST_REASONS", "SKIP_REASONS", "NEEDS", "PROBLEM_LABELS", "BET_TERMS", "LATE_WRITE_MINUTES", "NotCounted", "require"):
            with self.subTest(name):
                self.assertTrue(hasattr(kinds, name))
        self.assertEqual(list(kinds.NEEDS), ["look", "mobile", "bet", "reports", "second_account", "settings", "activity"])

    def test_programs_of_this_group_do_not_import_what_is_being_removed(self):
        for name in MINE:
            with self.subTest(name):
                imported = set(re.findall(r"(?m)^\s*(?:from|import) (\w+)", read_text(os.path.join(CK, name))))
                self.assertEqual(imported & REMOVED, set())
        self.assertEqual(set(re.findall(r"(?m)^(?:from|import) (\w+)", read_text(os.path.join(CK, "kinds.py")))), {"common"})

    def test_every_kind_has_red_and_green_samples(self):
        self.assertEqual(set(SAMPLES), set(kinds.KINDS))
        for kind, samples in SAMPLES.items():
            self.assertTrue(samples["green"] and samples["red"], f"{kind} 缺樣本")
            self.assertEqual({row["kind"] for row, _, _ in samples["green"]}, {kind})

    def test_samples(self):
        for k, d in SAMPLES.items():
            for n, (row, entry, verdict) in enumerate(d["green"]):
                with self.subTest(k, green=n):
                    self.assertEqual(judge(row, entry), {"problems": [], "evaluated": True, "verdict": verdict})
                    self.assertEqual(verdict, row["verdict"])  # 算數的結果就是 AI 寫的
            for n, (row, entry, problem) in enumerate(d["red"]):
                with self.subTest(k, red=n):
                    self.assertEqual(judge(row, entry), {"problems": [problem], "evaluated": False, "verdict": None})

    def test_what_the_program_used_to_decide_now_follows_the_ai(self):
        for name, row, entry in NOW_AS_WRITTEN:
            with self.subTest(name):
                self.assertEqual(judge(row, entry), {"problems": [], "evaluated": True, "verdict": row["verdict"]})

    def test_every_problem_has_a_chinese_text_and_a_sample(self):
        """judge() 會用到的代碼，樣本裡都要有；另外兩個由 checks_validate.py 判斷（test_checklist_validate.py）。"""
        used = {problem for d in SAMPLES.values() for _, _, problem in d["red"]}
        self.assertEqual(set(kinds.PROBLEM_LABELS), used | {"evidence_changed", "corrected"})
        self.assertTrue(all(kinds.PROBLEM_LABELS.values()))

    def test_texts_that_differ(self):
        """只用來提醒，不改結果；沒有兩處文字可以比的不提醒。"""
        for observed, differ in (
            (SIDES("甲", "乙"), True),
            (SIDES("甲", ""), True),
            (SIDES("甲  遊戲 ", "甲\u200b 遊戲"), False),  # 只差空白與看不見的字元
            (SIDES("甲", "甲", ("前台", "前台")), False),
            ({"a": {"where": "前台", "text": "甲"}}, False),
            ({}, False),
            ({"a": "甲", "b": "乙"}, False),  # 舊的紀錄：不是兩處的文字
            ({"a": {"capture": 1, "where": "甲報表"}, "b": {"capture": 2, "where": "乙報表"}}, False),
            ({"a": {"where": "前台", "text": 1}, "b": {"where": "後台", "text": 2}}, False),
        ):
            with self.subTest(observed=observed):
                self.assertIs(kinds.texts_differ(observed), differ)

    def test_allowed_answers(self):
        self.assertEqual(kinds.allowed_answers({"values_seen": ["否", "單一錢包"]}), ["是", "否", "單一錢包"])
        self.assertEqual(kinds.allowed_answers({}), ["是", "否"])

    def test_document_lists_every_code(self):
        """無法測試的原因、不會測的原因、不算數的原因：文件的表剛好是程式裡的這些。"""
        document = read_text(os.path.join(ROOT, "docs", "checklist-run.md"))
        for before, labels in (("### 無法測試的原因", kinds.CANNOT_TEST_REASONS), ("### 不會測的原因", kinds.SKIP_REASONS), ("`problems` 的代碼：", kinds.PROBLEM_LABELS)):
            with self.subTest(before):
                table = document.split(before)[1].split("\n\n")[1]
                self.assertEqual(re.findall(r"(?m)^\| `(\w+)` \|", table), list(labels))

    def test_document_lists_every_kind(self):
        table = read_text(os.path.join(ROOT, "docs", "checklist-run.md")).split("<!-- kinds:begin -->")[1].split("<!-- kinds:end -->")[0]
        self.assertEqual(table.strip().splitlines()[2:], [f"| `{kind}` | {about['label']} |" for kind, about in kinds.KINDS.items()])


if __name__ == "__main__":
    unittest.main()
