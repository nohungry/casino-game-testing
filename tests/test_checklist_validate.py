# -*- coding: utf-8 -*-
"""checks_validate.py：哪些結果列有效，能由程式算的由程式算。

資料全部是編造的；程式一律用命令列執行，只有純函式直接呼叫。
"""

import os, sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from checklist_samples import *  # noqa: E402,F403


class Validate(unittest.TestCase):
    def setUp(self):
        self.s, self.home = std_session(self)
        mk_plan(self.s)
        approve(self, self.s, self.home)

    def result(self, s=None):
        s = s or self.s
        r = run("checks_validate.py", "--session", s)
        return r.returncode, load(s, "checks-validated.json")

    def one(self, suffix, **over):
        self.assertEqual(add_row(self, self.s, suffix, **over).returncode, 0)
        rc, j = self.result()
        return rc, j["rows"][-1]

    NO_TEXT = {"a": {"where": "前台", "text": ""}, "b": {"where": "後台", "text": ""}}

    def test_no_rows_yet(self):
        rc, j = self.result()
        self.assertEqual((rc, j["rows"], j["bad_lines"], j["checks_sha256"]), (0, [], [], hashlib.sha256(b"").hexdigest()))

    def test_valid_rows(self):
        for suffix, verdict, audit, answer in (
            ("case/1", "pass", True, None),
            ("廠商名稱#1", "pass", False, None),
            ("遊戲動畫#1", "pass", True, None),
            ("是否有大廳#1", "answered", True, "是"),
        ):
            with self.subTest(suffix):
                rc, r = self.one(suffix)
                self.assertEqual(
                    (rc, r["valid"], r["verdict"], r["needs_audit"], r["answer"], r["problems"], r["flags"]),
                    (0, True, verdict, audit, answer, [], []),
                )
                self.assertTrue(r["evidence"][0].startswith("evidence/"))

    def test_text_mismatch_becomes_fail_and_is_flagged(self):
        rc, r = self.one("廠商名稱#1", verdict="pass", observed={"a": {"where": "前台", "text": "甲"}, "b": {"where": "後台", "text": "乙"}})
        self.assertEqual((rc, r["valid"], r["verdict"], r["flags"]), (0, True, "fail", ["ai_verdict_differs"]))

    def test_empty_side_is_not_evaluated(self):
        rc, r = self.one("廠商名稱#1", observed=self.NO_TEXT)
        self.assertEqual((rc, r["valid"], r["evaluated"], r["verdict"]), (1, False, False, None))

    def test_program_judged_item_can_be_no_feature_and_is_reviewed(self):
        rc, r = self.one("廠商名稱#1", verdict="no_feature", observed={"searched": [{"place": "遊戲選單", "evidence": 0}]})
        self.assertEqual((rc, r["verdict"], r["needs_audit"]), (0, "no_feature", True))

    def test_motion_item_with_one_screenshot_is_not_evaluated(self):
        self.assertEqual(self.one("遊戲動畫#1", evidence=[evidence(self.s)])[1]["problems"], ["motion_needs_three"])

    def test_places_are_compared_with_the_providers_name(self):
        s, home = std_session(self)
        mk_plan(s, entries=edit("case/1", search_places=["{遊戲商}大廳"]))
        approve(self, s, home)
        for place in ("甲大廳", "乙大廳"):
            add_row(self, s, "case/1", verdict="no_feature", observed={"searched": [{"place": place, "evidence": 0}]})
        self.assertEqual([r["problems"] for r in self.result(s)[1]["rows"]], [[], ["search_incomplete"]])

    def test_evidence_replaced_after_writing_is_rejected(self):
        add_row(self, self.s, "case/1")
        append_bytes(os.path.join(self.s, jsonl(self.s, "checks.jsonl")[0]["evidence"][0]["path"]), b"x")
        self.assertEqual(self.result()[1]["rows"][0]["problems"], ["evidence_changed"])

    def test_evidence_deleted_after_writing_is_rejected(self):
        add_row(self, self.s, "case/1")
        os.remove(os.path.join(self.s, jsonl(self.s, "checks.jsonl")[0]["evidence"][0]["path"]))
        self.assertEqual(self.result()[1]["rows"][0]["problems"], ["evidence_changed"])

    def test_program_judged_item_that_cannot_be_tested_is_reviewed(self):
        self.assertIs(self.one("廠商名稱#1", verdict="cannot_test", reason_code="environment_down")[1]["needs_audit"], True)

    def test_void_line_counts_only_for_the_same_text(self):
        f = os.path.join(self.s, "checks.jsonl")
        add_row(self, self.s, "case/1")
        append_bytes(f, b'{"type":"row","seq":2,"a')
        self.assertEqual(run("checks_append.py", "void-line", "--session", self.s, "--line", "2", "--quote", "當機留下的").returncode, 0)
        self.assertEqual(self.result()[1]["bad_lines"], [])
        data = read_bytes(f)
        write_bytes(f, data.replace(b'"seq":2,"a', b'"seq":2,"b'))
        self.assertEqual(self.result()[1]["bad_lines"], [{"log": "checks.jsonl", "line": 2}])

    def test_unreadable_lines_of_the_other_logs_are_reported_too(self):
        for log in ("plan-changes.jsonl", "audit.jsonl"):
            append_bytes(os.path.join(self.s, log), b'{"type":')
        rc, j = self.result()
        self.assertEqual((rc, j["bad_lines"], j["counts"]["bad_lines"]), (1, [{"log": n, "line": 1} for n in ("plan-changes.jsonl", "audit.jsonl")], 2))
        run("checks_append.py", "void-line", "--session", self.s, "--log", "audit.jsonl", "--line", "1", "--quote", "當機留下的")
        self.assertEqual(self.result()[1]["bad_lines"], [{"log": "plan-changes.jsonl", "line": 1}])

    def test_late_write_is_flagged(self):
        self.assertEqual(self.one("case/1", evidence=[evidence(self.s, age=45 * 60)])[1]["flags"], ["late_write"])
        self.assertEqual(self.one("廠商名稱#1")[1]["flags"], [])

    def test_truncated_last_line_is_reported(self):
        add_row(self, self.s, "case/1")
        append_bytes(os.path.join(self.s, "checks.jsonl"), '{"type":"row","seq":2,"item_id":"電'.encode("utf-8")[:-1])  # cut inside a character
        rc, j = self.result()
        damaged = [{"log": "checks.jsonl", "line": 2}]
        self.assertEqual((rc, j["bad_lines"], j["counts"]["rows"], j["rows"][0]["valid"]), (1, damaged, 1, True))
        add_row(self, self.s, "廠商名稱#1")
        rc, j = self.result()
        self.assertEqual((rc, j["bad_lines"], j["counts"]["rows"]), (1, damaged, 2))
        run("checks_append.py", "void-line", "--session", self.s, "--line", "2", "--quote", "當機留下的")
        rc, j = self.result()
        self.assertEqual((rc, j["bad_lines"], j["voided_lines"]), (0, [], [{**damaged[0], "quote": "當機留下的"}]))

    def test_rows_and_rulings_of_an_older_plan(self):
        add_row(self, self.s, "case/1", verdict="fail")
        run("checks_append.py", "ruling", "--session", self.s, "--item", "case/1", "--provider", "甲", "--verdict", "pass", "--quote", "算通過")
        self.assertEqual((len(self.result()[1]["rulings"]), self.result()[1]["stale_rulings"]), (1, []))
        mk_plan(self.s, entries=edit("case/1", scope="game"))
        approve(self, self.s, self.home, quote="改成逐款", replace=True)
        rc, j = self.result()
        self.assertEqual(
            (rc, j["rows"][0]["valid"], j["rows"][0]["problems"], j["rulings"], len(j["stale_rulings"])), (1, False, ["entry_changed"], [], 1)
        )
        mk_plan(self.s, entries=edit("case/1", kind="text_match"))
        approve(self, self.s, self.home, quote="改成比對文字", replace=True)
        self.assertEqual(self.result()[1]["rows"][0]["problems"], ["entry_changed"])

    def test_what_makes_an_item_have_to_be_tested_again(self):
        """改了怎麼判斷，先前的結果與裁決就不算數；改別的地方不影響。"""
        method = lambda text: {"source": "case", "text": text}
        for name, suffix, over, again in (
            ("method", "case/1", dict(method=method("換一種做法")), True),
            ("expect", "case/1", dict(expect="別的預期"), True),
            ("fail_when", "case/1", dict(fail_when="別的情況"), True),
            ("motion", "case/1", dict(motion=True), True),
            ("places_to_search", "case/1", dict(search_places=["遊戲選單", "大廳"]), False),
            ("another_item", "case/2", dict(expect="別的預期"), False),
        ):
            with self.subTest(name):
                s, home = std_session(self)
                mk_plan(s)
                approve(self, s, home)
                add_row(self, s, "case/1")
                rule = ("--item", "case/1", "--provider", "甲", "--verdict", "pass", "--quote", "算通過")
                self.assertEqual(run("checks_append.py", "ruling", "--session", s, *rule).returncode, 0)
                mk_plan(s, entries=edit(suffix, **over))
                approve(self, s, home, replace=True)
                rc, j = self.result(s)
                self.assertEqual((rc, j["rows"][0]["problems"], len(j["stale_rulings"])), (1, ["entry_changed"], 1) if again else (0, [], 0))

    def test_results_of_a_replaced_case_do_not_move_to_the_new_one(self):
        add_row(self, self.s, "case/1")
        add_row(self, self.s, "廠商名稱#1")
        before = self.result()[1]["rows"][0]["row_sha256"]
        recapture_cases(self, self.s, cases_rows([("遊戲入口", "遊戲商入口", "電腦版", "檢查大廳的退出按鈕", "可以回到首頁"), *CASES[1:]]))
        mk_plan(self.s)
        approve(self, self.s, self.home, replace=True)
        self.assertEqual([r["problems"] for r in self.result()[1]["rows"]], [["entry_changed"], []])
        add_row(self, self.s, "case/1")
        self.assertEqual([r["valid"] for r in self.result()[1]["rows"]], [False, True, True])
        self.assertNotEqual(self.result()[1]["rows"][2]["row_sha256"], before)

    def test_row_hash_ignores_sequence_and_time(self):
        when = time.time() - 60

        def one(another_row_first):
            s, home = std_session(self)
            mk_plan(s)
            approve(self, s, home)
            if another_row_first:
                add_row(self, s, "廠商名稱#1")
            p = evidence(s, "same.png")
            os.utime(os.path.join(s, p), (when, when))
            add_row(self, s, "case/1", evidence=[p])
            return self.result(s)[1]["rows"][-1]

        a, b = one(False), one(True)
        self.assertEqual((a["seq"], b["seq"]), (1, 2))
        self.assertEqual(a["row_sha256"], b["row_sha256"])


if __name__ == "__main__":
    unittest.main()
