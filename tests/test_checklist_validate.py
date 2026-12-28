# -*- coding: utf-8 -*-
"""checks_validate.py：哪些結果列有效，能由程式算的由程式算。

資料全部是編造的；要驗證的那一次用命令列執行，準備樣本的在同一個行程裡執行，純函式直接呼叫。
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
        for place in ("甲大廳", "乙大廳", "{遊戲商}大廳"):
            add_row(self, s, "case/1", verdict="no_feature", observed={"searched": [{"place": place, "evidence": 0}]})
        self.assertEqual([r["problems"] for r in self.result(s)[1]["rows"]], [[], ["search_incomplete"], []])

    def test_only_what_still_has_to_be_tested_again_is_a_problem(self):
        """不算數的紀錄會一直留著；重測好、指定不測、不用再測的遊戲，就不用再處理。"""
        image = "電子/測試內容/遊戲入口圖#1"
        found = lambda: (lambda rc, j: (rc, j["open"], j["counts"]["rejected"], j["counts"]["open"]))(*self.result())
        bad = lambda suffix, **over: self.assertEqual(add_row(self, self.s, suffix, evidence=[], **over).returncode, 0)
        add_row(self, self.s, "case/1")
        bad("case/1")
        self.assertEqual(found(), (1, [2], 1, 1))  # 先前那一筆算數，但後來這次沒有記好
        add_row(self, self.s, "case/1")
        self.assertEqual(found(), (0, [], 1, 0))
        bad("遊戲動畫#1", target={"game": "G7", "entrance": None})  # 替補，還沒用到
        self.assertEqual(found(), (0, [], 2, 0))
        bad("遊戲動畫#1")
        self.assertEqual(found(), (1, [5], 3, 1))
        r = run("checks_validate.py", "--session", self.s)
        self.assertIn("遊戲動畫#1（甲，G1）", r.stderr)
        self.assertNotIn("case/1", r.stderr)
        for _ in range(3):
            add_row(self, self.s, image, verdict="fail")
        self.assertEqual(run("checks_append.py", "substitute", "--session", self.s, "--provider", "甲", "--from", "G1", "--to", "G6").returncode, 0)
        self.assertEqual(found(), (0, [], 3, 0))  # G1 換掉了
        bad("廠商名稱#1")
        self.assertEqual(found()[:2], (1, [9]))
        self.assertEqual(run("checks_append.py", "skip", "--session", self.s, "--item", "電子/測試內容/廠商名稱#1", stdin="這次不用測").returncode, 0)
        self.assertEqual(found()[:2], (0, []))

    def test_what_settles_a_rejected_row(self):
        """重測還是不算數、裁決在它之前、裁決的是別的遊戲，都還是要重測。"""
        image = "電子/測試內容/遊戲入口圖#1"
        opened = lambda: self.result()[1]["open"]

        def rule(item, *args):
            r = call("checks_append.py", "ruling", "--session", self.s, "--item", item, "--provider", "甲", "--verdict", "pass", *args, stdin="算通過", home=self.home)
            self.assertEqual(r.returncode, 0, r.stderr)

        for _ in range(2):
            add_row(self, self.s, "case/1", evidence=[])
        self.assertEqual(opened(), [1, 2])
        add_row(self, self.s, "case/1")
        self.assertEqual(opened(), [])
        rule("case/1")
        add_row(self, self.s, "case/1", evidence=[])
        self.assertEqual(opened(), [5])  # 裁決在這一筆之前
        rule("case/1")
        self.assertEqual(opened(), [])
        for game in ("G1", "G2"):
            add_row(self, self.s, image, target={"game": game, "entrance": None})
        os.remove(os.path.join(self.s, jsonl(self.s, "checks.jsonl")[6]["evidence"][0]["path"]))
        self.assertEqual(opened(), [7])
        rule(image, "--game", "G2")
        self.assertEqual(opened(), [7])
        rule(image, "--game", "G1")
        self.assertEqual(opened(), [])

    def test_a_whole_item_ruling_settles_its_rejected_rows(self):
        add_row(self, self.s, "遊戲入口圖#1")
        add_row(self, self.s, "遊戲入口圖#1", evidence=[])
        self.assertEqual(self.result()[1]["open"], [2])
        args = ("--item", "電子/測試內容/遊戲入口圖#1", "--provider", "甲", "--verdict", "pass")
        self.assertEqual(call("checks_append.py", "ruling", "--session", self.s, *args, stdin="算通過", home=self.home).returncode, 0)
        self.assertEqual(self.result()[1]["open"], [])

    def test_the_result_names_the_log_it_was_made_from(self):
        add_row(self, self.s, "case/1")
        self.assertEqual(self.result()[1]["checks_sha256"], hashlib.sha256(read_bytes(os.path.join(self.s, "checks.jsonl"))).hexdigest())

    def test_the_same_picture_in_two_observations_is_flagged(self):
        """重測後畫面一樣，截圖內容也可能完全相同：仍然算數，但要讓測試人員知道。"""
        same = lambda: [evidence(self.s, content=PNG + b"broken image")]
        for suffix, over in (("case/1", {}), ("case/1", {}), ("case/2", {}), ("case/2", dict(target={"game": "G2", "entrance": None}))):
            self.assertEqual(add_row(self, self.s, suffix, verdict="fail", evidence=same(), **over).returncode, 0)
        rc, j = self.result()
        self.assertEqual((rc, [r["flags"] for r in j["rows"]]), (0, [[], ["same_image"], [], []]))
        self.assertEqual(add_row(self, self.s, "case/1", verdict="fail", evidence=[evidence(self.s), *same()]).returncode, 0)
        last = self.result()[1]["rows"][-1]  # 兩張裡只有一張相同：只列那一張
        self.assertEqual((last["flags"], last["same_images"]), (["same_image"], last["evidence"][1:]))

    def test_a_result_for_an_item_the_provider_no_longer_has_does_not_count(self):
        """遊戲商的類型改過、或遊戲商從計畫拿掉：之前的結果不能算，也不能就這樣不見。"""
        for name, change in (("another_type", lambda p: p["providers"][1].update(type="真人")), ("removed", lambda p: p["providers"].pop(1))):
            with self.subTest(name):
                s, home = std_session(self, providers=[("甲", "電子"), ("乙", "小遊戲")])
                mk_plan(s)
                approve(self, s, home)
                for provider in ("甲", "乙"):
                    self.assertEqual(add_row(self, s, "case/1", provider=provider).returncode, 0)
                rewrite(s, change, "plan.json")
                rewrite(s, lambda t: t["cases"]["sources"].pop("乙"), "lists", "test-list.json")
                rc, j = self.result(s)
                self.assertEqual((rc, [r["problems"] for r in j["rows"]], j["open"]), (0, [[], ["entry_changed"]], []))  # 已經不用測，不必重測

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
        self.assertEqual(run("checks_append.py", "void-line", "--session", self.s, "--line", "2", stdin="當機留下的").returncode, 0)
        self.assertEqual(self.result()[1]["bad_lines"], [])
        data = read_bytes(f)
        write_bytes(f, data.replace(b'"seq":2,"a', b'"seq":2,"b'))
        self.assertEqual(self.result()[1]["bad_lines"], [{"log": "checks.jsonl", "line": 2}])

    def test_unreadable_lines_of_the_other_logs_are_reported_too(self):
        for log in ("plan-changes.jsonl", "audit.jsonl"):
            append_bytes(os.path.join(self.s, log), b'{"type":')
        rc, j = self.result()
        self.assertEqual((rc, j["bad_lines"], j["counts"]["bad_lines"]), (1, [{"log": n, "line": 1} for n in ("plan-changes.jsonl", "audit.jsonl")], 2))
        run("checks_append.py", "void-line", "--session", self.s, "--log", "audit.jsonl", "--line", "1", stdin="當機留下的")
        self.assertEqual(self.result()[1]["bad_lines"], [{"log": "plan-changes.jsonl", "line": 1}])

    def test_late_write_is_flagged(self):
        self.assertEqual(self.one("case/1", evidence=[evidence(self.s, age=45 * 60)])[1]["flags"], ["late_write"])
        self.assertEqual(self.result()[1]["counts"]["late"], 1)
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
        run("checks_append.py", "void-line", "--session", self.s, "--line", "2", stdin="當機留下的")
        rc, j = self.result()
        self.assertEqual((rc, j["bad_lines"], j["voided_lines"]), (0, [], [{**damaged[0], "quote": "當機留下的"}]))

    def test_rows_and_rulings_of_an_older_plan(self):
        add_row(self, self.s, "case/1", verdict="fail")
        run("checks_append.py", "ruling", "--session", self.s, "--item", "case/1", "--provider", "甲", "--verdict", "pass", stdin="算通過")
        self.assertEqual((len(self.result()[1]["rulings"]), self.result()[1]["stale_rulings"]), (1, []))
        mk_plan(self.s, entries=edit("case/1", scope="game"))
        approve(self, self.s, self.home, quote="改成逐款", replace=True)
        rc, j = self.result()
        self.assertEqual(
            (rc, j["rows"][0]["valid"], j["rows"][0]["problems"], j["rulings"], len(j["stale_rulings"])), (0, False, ["entry_changed"], [], 1)
        )
        self.assertEqual(j["open"], [])  # 現在逐款測，整間測一次的那一筆不用重測
        mk_plan(self.s, entries=edit("case/1", kind="text_match"))
        approve(self, self.s, self.home, quote="改成比對文字", replace=True)
        rc, j = self.result()
        self.assertEqual((rc, j["rows"][0]["problems"], j["open"]), (1, ["entry_changed"], [1]))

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
                rule = ("--item", "case/1", "--provider", "甲", "--verdict", "pass")
                self.assertEqual(run("checks_append.py", "ruling", "--session", s, *rule, stdin="算通過").returncode, 0)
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

    def test_a_rejected_row_of_an_item_now_left_to_its_case_is_not_open(self):
        add_row(self, self.s, "遊戲動畫#1", target={"game": "G1", "entrance": None}, evidence=[])
        rc, j = self.result()
        self.assertEqual((rc, j["open"]), (1, [1]))
        mk_plan(self.s, entries=edit("遊戲動畫#1", own_test=False, derive_from=["case/2"], method={"source": "case", "text": "照 test case"}))
        approve(self, self.s, self.home, quote="看 case 就好", replace=True)
        rc, j = self.result()
        self.assertEqual((rc, j["open"], j["counts"]["rejected"]), (0, [], 1))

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
