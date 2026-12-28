# -*- coding: utf-8 -*-
"""status.py：一個項目的狀態、彙總到遊戲商、完成度。

資料全部是編造的；要驗證的那一次用命令列執行，準備樣本的在同一個行程裡執行，純函式直接呼叫。
"""

import os, sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from checklist_samples import *  # noqa: E402,F403
import status  # noqa: E402


def R(seq, verdict, audit=True, sha=None, valid=True, evaluated=True, answer=None):
    return {
        "seq": seq,
        "valid": valid,
        "evaluated": evaluated,
        "verdict": verdict,
        "needs_audit": audit,
        "row_sha256": sha or f"h{seq}",
        "answer": answer,
    }


def A(sha, state="agree"):
    return {"row_sha256": sha, "state": state}


def U(seq, verdict, answer=None, rows=None, disagreed=False):
    """裁決。rows 是裁決當時的結果列；沒給就是編號比它小的那幾筆、當時跟現在相同（由 state_of 填）。disagreed 是當時複查已經不同意。"""
    return {"seq": seq, "verdict": verdict, "answer": answer, "quote": "…", "based_on": rows and [as_ruled(r, disagreed) for r in rows]}


def as_ruled(row, disagreed=False):
    return {**{key: row[key] for key in ("seq", "valid", "verdict", "answer")}, "disagreed": disagreed}


def state_of(rows, rulings, audits, remembered):
    earlier = lambda ruling: [as_ruled(r) for r in rows if r["seq"] < ruling["seq"]]
    return status.target_state(rows, [{**u, "based_on": u["based_on"] or earlier(u)} for u in rulings], audits, remembered)


F = lambda seq: R(seq, "fail", audit=False)
LOST = lambda seq, verdict, answer=None: R(seq, verdict, valid=False, answer=answer)  # 截圖後來被改過或不見了


class TargetState(unittest.TestCase):
    CASES = [  # name, rows, rulings, audits, remembered, expected state, expected reason
        ("pass_reviewed", [R(1, "pass")], [], [A("h1")], False, "pass", None),
        ("pass_not_reviewed", [R(1, "pass")], [], [], False, "unaudited", None),
        ("pass_review_of_older_version", [R(1, "pass", sha="new")], [], [A("old")], False, "unaudited", None),
        ("program_judged_needs_no_review", [R(1, "pass", audit=False)], [], [], False, "pass", None),
        ("auditor_disagrees", [R(1, "pass")], [], [A("h1", "disagree")], False, "pending_human", "auditor_disagrees"),
        (
            "later_agreeing_row_does_not_settle_it",
            [R(1, "pass"), R(2, "pass")],
            [],
            [A("h1", "disagree"), A("h2")],
            False,
            "pending_human",
            "auditor_disagrees",
        ),
        ("no_rows", [], [], [], False, "not_tested", "no_valid_row"),
        ("only_rejected_rows", [R(1, None, valid=False, evaluated=False)], [], [], False, "not_tested", "rows_rejected"),
        ("evidence_replaced_later_does_not_count", [R(1, "pass", valid=False)], [], [A("h1")], False, "not_tested", "rows_rejected"),
        ("rejected_row_does_not_hide_a_good_one", [R(1, None, valid=False), R(2, "pass")], [], [A("h2")], False, "pass", None),
        ("one_fail", [F(1)], [], [], False, "not_tested", "fail_not_reproduced"),
        ("two_fails", [F(1), F(2)], [], [], False, "fail", None),
        ("two_fails_not_reviewed", [R(1, "fail"), R(2, "fail")], [], [A("h1")], False, "unaudited", None),
        ("fail_then_pass", [F(1), R(2, "pass")], [], [A("h2")], False, "pending_human", "fail_then_pass"),
        ("pass_then_two_fails", [R(1, "pass"), F(2), F(3)], [], [A("h1")], False, "fail", None),
        ("no_feature_first_time", [R(1, "no_feature")], [], [A("h1")], False, "pending_human", "first_no_feature"),
        ("no_feature_remembered", [R(1, "no_feature")], [], [A("h1")], True, "no_feature", None),
        ("remembered_still_needs_review", [R(1, "no_feature")], [], [], True, "unaudited", None),
        ("cannot_test_beats_pass", [R(1, "pass"), R(2, "cannot_test")], [], [A("h1"), A("h2")], False, "cannot_test", None),
        ("answered", [R(1, "answered", answer="是")], [], [A("h1")], False, "answered", None),
        (
            "answers_differ",
            [R(1, "answered", answer="否"), R(2, "answered", answer="是")],
            [],
            [A("h1"), A("h2")],
            False,
            "pending_human",
            "answers_differ",
        ),
        ("answer_ruled", [R(1, "answered", answer="否"), R(2, "answered", answer="是")], [U(3, "answered", "是")], [], False, "answered", "ruled"),
        (
            "answer_after_a_ruling",
            [R(1, "answered", answer="否"), R(3, "answered", answer="否")],
            [U(2, "answered", "是")],
            [],
            False,
            "pending_human",
            "new_rows_after_ruling",
        ),
        ("ruling_decides", [F(1)], [U(2, "pass")], [], False, "pass", "ruled"),
        ("ruled_no_feature_needs_nothing_else", [R(1, "no_feature")], [U(2, "no_feature")], [], False, "no_feature", "ruled"),
        ("row_after_ruling_reopens", [F(1), F(3)], [U(2, "pass")], [], False, "pending_human", "new_rows_after_ruling"),
        ("newest_ruling_wins", [R(1, "pass")], [U(2, "fail"), U(3, "pass")], [], False, "pass", "ruled"),
        ("failure_with_lost_evidence_then_pass", [LOST(1, "fail"), R(2, "pass")], [], [A("h2")], False, "pending_human", "lost_evidence_differs"),
        ("cannot_test_with_lost_evidence_then_pass", [LOST(1, "cannot_test"), R(2, "pass")], [], [A("h2")], False, "pending_human", "lost_evidence_differs"),
        (
            "other_answer_with_lost_evidence",
            [LOST(1, "answered", "否"), R(2, "answered", answer="是")],
            [],
            [A("h2")],
            False,
            "pending_human",
            "lost_evidence_differs",
        ),
        ("same_result_with_lost_evidence", [LOST(1, "pass"), R(2, "pass")], [], [A("h2")], False, "pass", None),
        ("better_result_with_lost_evidence", [LOST(1, "pass"), F(2), F(3)], [], [], False, "fail", None),
        ("one_failure_left_after_the_other_was_lost", [LOST(1, "fail"), F(2)], [], [], False, "not_tested", "fail_not_reproduced"),
        ("only_a_failure_with_lost_evidence", [LOST(1, "fail")], [], [], False, "not_tested", "rows_rejected"),
        ("ruled_row_lost_its_evidence", [LOST(1, "fail")], [U(2, "pass", rows=[F(1)])], [], False, "pending_human", "ruled_rows_changed"),
        ("ruled_row_is_judged_differently_now", [R(1, "fail")], [U(2, "pass", rows=[R(1, "pass")])], [], False, "pending_human", "ruled_rows_changed"),
        ("ruled_after_the_evidence_was_lost", [LOST(1, "fail")], [U(2, "pass", rows=[LOST(1, "fail")])], [], False, "pass", "ruled"),
        ("row_the_ruling_did_not_know", [R(1, "pass"), F(2)], [U(3, "pass", rows=[R(1, "pass")])], [], False, "pending_human", "new_rows_after_ruling"),
        ("ruled_row_is_gone", [], [U(2, "pass", rows=[R(1, "pass")])], [], False, "pending_human", "ruled_rows_changed"),
        ("review_disagrees_after_the_ruling", [R(1, "pass")], [U(2, "pass")], [A("h1", "disagree")], False, "pending_human", "ruled_rows_changed"),
        ("review_disagrees_about_another_row_after_the_ruling", [R(1, "pass")], [U(2, "pass")], [A("other", "disagree")], False, "pass", "ruled"),
        ("ruled_after_the_review_disagreed", [R(1, "pass")], [U(2, "pass", rows=[R(1, "pass")], disagreed=True)], [A("h1", "disagree")], False, "pass", "ruled"),
        ("review_agrees_after_the_ruling", [R(1, "pass")], [U(2, "fail")], [A("h1")], False, "fail", "ruled"),
        ("no_feature_and_pass", [R(1, "no_feature"), R(2, "pass")], [], [A("h1"), A("h2")], True, "pending_human", "no_feature_and_pass"),
        ("no_feature_then_two_fails", [R(1, "no_feature"), F(2), F(3)], [], [], True, "fail", None),
        ("no_feature_and_pass_then_two_fails", [R(1, "no_feature"), R(2, "pass"), F(3), F(4)], [], [], True, "fail", None),
    ]

    def test_cases(self):
        for name, rows, rulings, audits, remembered, state, reason in self.CASES:
            with self.subTest(name):
                got = state_of(rows, rulings, audits, remembered)
                self.assertEqual((got["state"], got["rows"]), (state, [r["seq"] for r in rows]))
                if reason:
                    self.assertEqual(got["reason"], reason)

    def test_answers(self):
        self.assertEqual(state_of([R(1, "answered", answer="是")], [], [A("h1")], False)["answer"], "是")
        self.assertEqual(state_of([R(1, "answered", answer="否")], [U(2, "answered", "是")], [], False)["answer"], "是")

    def test_every_state_and_reason_has_a_chinese_text(self):
        used = {state_of(r, u, a, m)["reason"] for _, r, u, a, m, _, _ in self.CASES} - {None}
        self.assertEqual(used - set(status.REASON_LABELS), set())
        self.assertEqual(set(status.STATE_LABELS) | {"pass", "fail", "no_feature", "cannot_test"}, set(status.STATES))

    def test_every_state_is_reachable(self):
        self.assertEqual(
            {state_of(r, u, a, m)["state"] for _, r, u, a, m, _, _ in self.CASES} | {"excluded"}, set(status.STATES)
        )


MAIN = ("G1", "G2", "G3", "G4", "G5")


class RollUp(unittest.TestCase):
    CASES = [
        (["pass"] * 5, "pass"),
        (["pass"] * 4 + ["fail"], "fail"),
        (["pass"] * 4 + ["not_tested"], "not_tested"),
        (["pass", "no_feature"], "pass"),
        (["no_feature"] * 3, "no_feature"),
        (["pass", "cannot_test"], "pass"),
        (["cannot_test"] * 3, "pending_human"),
        (["cannot_test", "no_feature"], "pending_human"),
        (["pass", "unaudited"], "unaudited"),
        (["unaudited", "not_tested"], "unaudited"),
        (["fail", "pending_human", "not_tested"], "fail"),
        (["pending_human", "not_tested"], "pending_human"),
    ]

    def test_order(self):
        for states, want in self.CASES:
            with self.subTest(states):
                self.assertEqual(status.roll_up(states), want)
                self.assertEqual(
                    status.combine(states), "cannot_test" if set(states) <= {"cannot_test", "no_feature"} and "cannot_test" in states else want
                )
        for f in (status.roll_up, status.combine):
            self.assertRaises(ValueError, f, [])


class Build(unittest.TestCase):
    ITEM, NAME, ANIM, PRE, FIRST = (
        "電子/測試內容/遊戲入口圖#1",
        "電子/測試內容/廠商名稱#1",
        "電子/測試內容/遊戲動畫#1",
        "電子/事前確認/是否有大廳#1",
        "電子/測試內容/廠商入口圖#1",
    )

    def setUp(self):
        self.s, self.home = self.fresh()

    def fresh(self, session_kw=None, home=None, **plan):
        s, home = std_session(self, home=home, **(session_kw or {}))
        mk_plan(s, **plan)
        approve(self, s, home)
        return s, home

    def full(self, skip=(), **kw):
        s, home = self.fresh(LOOK_ONLY, **kw)
        fill_all(self, s, skip=skip)
        review_all(self, s)
        return s, home

    def st(self, s=None, home=None, provider="甲"):
        s = s or self.s
        self.assertEqual(run("status.py", "--session", s, env={"CHECKLIST_HOME": home or self.home}).returncode, 0)
        return load(s, "status.json")["providers"][provider]

    def games(self, suffix, names, s=None, **over):
        for g in names:
            self.assertEqual(add_row(self, s or self.s, suffix, target={"game": g, "entrance": None}, **over).returncode, 0)

    def cli(self, verb, *args, s=None, home=None, stdin=None):
        r = run("checks_append.py", verb, "--session", s or self.s, *args, stdin=stdin, env={"CHECKLIST_HOME": home or self.home})
        self.assertEqual(r.returncode, 0, r.stderr)

    def rule(self, item, *args, provider="甲", **kw):
        self.cli("ruling", "--item", item, "--provider", provider, *args, stdin="照測試人員說的", **kw)

    NF = dict(verdict="no_feature", observed={"searched": [{"place": "遊戲選單", "evidence": 0}]})
    CT = dict(verdict="cannot_test", reason_code="environment_down")

    def test_untouched_session_is_incomplete_and_says_why(self):
        p = self.st()
        item = p["checklist"]["電子/測試內容/金額顯示#1"]
        self.assertEqual((p["completion"], item["state"], item["reason"]), ("incomplete", "not_tested", "capability_off"))
        self.assertEqual(
            (p["counts"]["checklist"], p["prechecks"][self.PRE]["state"], p["reasons"]["approval"]), ({"not_tested": 5}, "not_tested", [])
        )

    def test_game_item_needs_every_main_game_and_its_review(self):
        own = lambda: self.st()["checklist"][self.ITEM]["parts"]["own"]
        self.games("遊戲入口圖#1", MAIN[:4])
        review_all(self, self.s)
        self.assertEqual(own(), "not_tested")
        self.games("遊戲入口圖#1", MAIN[4:])
        self.assertEqual(own(), "unaudited")
        review_all(self, self.s)
        self.assertEqual(own(), "pass")

    def test_checklist_item_combines_its_own_test_and_its_cases(self):
        item = lambda: self.st()["checklist"][self.ITEM]
        self.games("遊戲入口圖#1", MAIN)
        review_all(self, self.s)
        self.assertEqual((item()["state"], item()["parts"]), ("not_tested", {"own": "pass", "cases": {"case/2": "not_tested"}}))
        self.games("case/2", MAIN)
        review_all(self, self.s)
        self.assertEqual((item()["state"], item()["parts"]["cases"]), ("pass", {"case/2": "pass"}))

    def test_item_answered_only_by_a_case(self):
        add_row(self, self.s, "case/1")
        review_all(self, self.s)
        item = self.st()["checklist"][self.FIRST]
        self.assertEqual((item["state"], item["parts"]), ("pass", {"own": None, "cases": {"case/1": "pass"}}))

    def test_an_item_left_to_its_case_later_does_not_keep_its_own_results(self):
        """自己測出來的未通過，改計畫以後只由 case 判定：那幾筆不再算數，但是要列在被拒絕的紀錄，不能就這樣不見。"""
        s, home = self.fresh(LOOK_ONLY)
        for _ in range(2):
            self.games("遊戲入口圖#1", ("G1",), s, verdict="fail")
        fill_all(self, s, skip=("遊戲入口圖#1",))
        review_all(self, s)
        self.assertEqual(self.st(s, home)["checklist"][self.ITEM]["state"], "fail")
        by_case = edit("遊戲入口圖#1", own_test=False, is_launch=False, method={"source": "case", "text": "照 test case"})
        self.replan(s, home, entries=lambda entries: edit("case/2", is_launch=True)(by_case(entries)))
        p = self.st(s, home)
        self.assertEqual((p["checklist"][self.ITEM]["state"], p["reasons"]["rejected_rows"], p["reasons"]["to_redo"]), ("pass", 2, 0))

    def test_evidence_replaced_after_the_review_undoes_the_result(self):
        s, home = self.full()
        f = next(r["evidence"][0]["path"] for r in jsonl(s, "checks.jsonl") if r["item_id"] == "case/1")
        append_bytes(os.path.join(s, f), b"x")
        p = self.st(s, home)
        self.assertEqual(
            (p["completion"], p["cases"]["case/1"]["state"], p["cases"]["case/1"]["reason"], p["reasons"]["rejected_rows"]),
            ("incomplete", "not_tested", "rows_rejected", 1),
        )

    def delete_evidence(self, s, *numbers):
        """刪掉這幾筆結果列的截圖。"""
        for r in jsonl(s, "checks.jsonl"):
            if r["seq"] in numbers:
                os.remove(os.path.join(s, r["evidence"][0]["path"]))

    def test_deleting_the_screenshots_of_a_failure_does_not_make_it_pass(self):
        for verdict in ("fail", "fail", "pass"):
            add_row(self, self.s, "case/1", verdict=verdict)
        review_all(self, self.s)
        case = lambda: (lambda x: (x["state"], x["reason"]))(self.st()["cases"]["case/1"])
        self.assertEqual(case(), ("pending_human", "fail_then_pass"))
        self.delete_evidence(self.s, 1, 2)
        self.assertEqual(case(), ("pending_human", "lost_evidence_differs"))
        self.rule("case/1", "--verdict", "pass")  # the tester knows about the missing screenshots
        self.assertEqual(case(), ("pass", "ruled"))

    def test_ruling_is_asked_again_when_its_evidence_changes(self):
        self.games("遊戲入口圖#1", MAIN, verdict="fail")
        add_row(self, self.s, "case/1", verdict="fail")
        self.rule("case/1", "--verdict", "pass")
        self.rule(self.ITEM, "--verdict", "pass")
        both = lambda: (lambda p: (p["cases"]["case/1"]["reason"], p["checklist"][self.ITEM]["reason"]))(self.st())
        self.assertEqual(both(), ("ruled", "ruled"))
        self.delete_evidence(self.s, 5, 6)
        self.assertEqual(both(), ("ruled_rows_changed", "ruled_rows_changed"))

    def test_a_replaced_case_has_to_be_tested_again(self):
        s, home = self.full()
        self.assertEqual(self.st(s, home)["completion"], "complete")
        recapture_cases(self, s, cases_rows([("遊戲入口", "遊戲商入口", "電腦版", "檢查大廳的退出按鈕", "可以回到首頁"), CASES[1]]))
        mk_plan(s)
        approve(self, s, home, replace=True)
        p = self.st(s, home)
        self.assertEqual((p["completion"], p["cases"]["case/1"]["state"], p["cases"]["case/1"]["reason"]), ("incomplete", "not_tested", "rows_rejected"))
        self.assertEqual((p["cases"]["case/2"]["state"], p["checklist"][self.FIRST]["state"]), ("pass", "not_tested"))
        add_row(self, s, "case/1")
        self.assertEqual(self.st(s, home)["cases"]["case/1"]["state"], "unaudited")
        review_all(self, s)
        self.assertEqual(self.st(s, home)["completion"], "complete")

    def test_later_ruling_on_a_part_reopens_the_item(self):
        item = lambda: (lambda x: (x["state"], x["reason"]))(self.st(s, home)["checklist"][self.ITEM])
        asked = ("pending_human", "newer_ruling_on_a_part")
        s, home = self.full()
        rule = lambda name, *args: self.rule(name, *args, s=s, home=home)
        rule(self.ITEM, "--verdict", "pass")
        rule(self.ITEM, "--game", "G1", "--verdict", "pass")
        self.assertEqual(item(), ("pass", "ruled"))  # says the same
        rule(self.ITEM, "--game", "G2", "--verdict", "fail")
        self.assertEqual(item(), asked)
        rule(self.ITEM, "--verdict", "fail")
        self.assertEqual(item(), ("fail", "ruled"))
        rule("case/2", "--verdict", "pass")
        self.assertEqual(item(), asked)

    def test_ruling_on_the_whole_item_is_asked_again_when_it_covers_something_else(self):
        """裁決整項以後，換了它自己的測法、依據的 case、主要入口或要測的遊戲：新的部分沒有人看過。"""
        method = lambda source: {"source": source, "text": "看畫面"}
        by_case, own = edit("廠商入口圖#1", method=method("case")), edit("廠商入口圖#1", own_test=True, method=method("supplement"))
        entrance = edit("case/1", scope="entrance")
        turn = lambda providers: [{**p, "entrances": [{**e, "main": not e["main"]} for e in p["entrances"]]} for p in providers]
        others = self.games_as(("G6", "main"), *[(g, "main") for g in MAIN[1:]], ("G1", "backup"), ("G7", "backup"), ("G8", "second_member"))
        asked = ("pending_human", "ruled_scope_changed")
        for name, item, row_on, before, after, want in (
            ("tests_itself_now", self.FIRST, "case/1", dict(entries=by_case), dict(entries=own), ("unaudited", None)),  # 測法改了，裁決不再適用
            ("another_case", self.FIRST, "case/1", {}, dict(entries=edit("廠商入口圖#1", derive_from=["case/2"])), asked),
            ("another_main_entrance", "case/1", "case/1", dict(entries=entrance), dict(entries=entrance, providers=turn), asked),
            ("another_game", self.ANIM, "遊戲動畫#1", {}, dict(providers=others), asked),
            ("a_case_it_uses_is_judged_differently", self.FIRST, "case/1", {}, dict(entries=edit("case/1", expect="別的預期")), asked),
            ("something_else_changed", self.ANIM, "遊戲動畫#1", {}, dict(entries=edit("case/1", expect="別的預期")), ("pass", "ruled")),
        ):
            with self.subTest(name):
                s, home = self.fresh(**before)
                add_row(self, s, row_on)
                self.rule(item, "--verdict", "pass", s=s, home=home)
                state = lambda: (lambda p: {**p["checklist"], **p["cases"]}[item])(self.st(s, home))
                self.assertEqual((state()["state"], state()["reason"]), ("pass", "ruled"))
                self.replan(s, home, **after)
                self.assertEqual((state()["state"], state()["reason"]), want)

    def test_ruling_on_the_whole_item_is_asked_again_after_a_substitute(self):
        s, home = self.fresh()
        self.games("遊戲動畫#1", ("G1",), s)
        self.rule(self.ANIM, "--verdict", "pass", s=s, home=home)
        self.replace_g1(s, home)
        x = self.st(s, home)["checklist"][self.ANIM]
        self.assertEqual((x["state"], x["reason"]), ("pending_human", "ruled_scope_changed"))
        self.rule(self.ANIM, "--verdict", "pass", s=s, home=home)
        self.assertEqual(self.st(s, home)["checklist"][self.ANIM]["state"], "pass")

    def test_ruled_cannot_test_settles_the_case_and_the_item_it_answers(self):
        states = lambda: (lambda p: (p["cases"]["case/1"]["state"], p["cases"]["case/1"]["reason"], p["checklist"][self.FIRST]["state"]))(self.st())
        add_row(self, self.s, "case/1", **self.CT)
        review_all(self, self.s)
        self.assertEqual(states(), ("pending_human", "cannot_test_unconfirmed", "pending_human"))
        self.rule("case/1", "--verdict", "cannot_test")
        self.assertEqual(states(), ("cannot_test", "ruled", "cannot_test"))

    def test_ruling_on_the_item_decides_it_until_a_new_row_arrives(self):
        item = lambda: (lambda x: (x["state"], x["reason"]))(self.st()["checklist"][self.ITEM])
        self.games("遊戲入口圖#1", MAIN, **self.CT)
        review_all(self, self.s)
        self.rule(self.ITEM, "--verdict", "cannot_test")
        self.assertEqual(item(), ("cannot_test", "ruled"))
        self.games("case/2", MAIN[:1])
        self.assertEqual(item(), ("pending_human", "new_rows_after_ruling"))  # a row of a case it is answered by reopens it too

    def test_substitute_replaces_the_game_for_other_items_but_not_for_the_launch_item(self):
        s, home = self.fresh()
        for _ in range(3):
            self.games("遊戲入口圖#1", ("G1",), s, verdict="fail")
        self.cli("substitute", "--provider", "甲", "--from", "G1", "--to", "G6", s=s)
        used = ("G2", "G3", "G4", "G5", "G6")
        self.games("遊戲入口圖#1", used, s)
        self.games("case/2", used, s)
        review_all(self, s)
        p = self.st(s, home)
        self.assertEqual(
            (sorted(p["checklist"][self.ITEM]["targets"]), p["checklist"][self.ITEM]["parts"]["own"]), (["G1", "G2", "G3", "G4", "G5", "G6"], "fail")
        )  # G1 could not be opened: that is the result
        self.assertEqual(
            (sorted(p["cases"]["case/2"]["targets"]), p["cases"]["case/2"]["state"], p["sampled"]["substitutes"]),
            (list(used), "pass", [{"from": "G1", "to": "G6"}]),
        )

    def replan(self, s, home, **plan):
        mk_plan(s, **plan)
        approve(self, s, home, replace=True)

    @staticmethod
    def games_as(*roles):
        """計畫裡的遊戲改成這些（名稱, 角色）。"""
        return lambda providers: [{**p, "games": [{"name": name, "role": role} for name, role in roles]} for p in providers]

    def replace_g1(self, s, home, to="G6"):
        for _ in range(3):
            self.games("遊戲入口圖#1", ("G1",), s, verdict="fail")
        self.cli("substitute", "--provider", "甲", "--from", "G1", "--to", to, s=s, home=home)

    def test_substitute_that_the_plan_no_longer_has_is_not_used(self):
        """換過替補以後改計畫：替補不在計畫裡就用回原本那一款，可以再換；原本那一款不測了，替補也不用測。"""
        tested = lambda: (lambda p: (sorted(p["checklist"][self.ANIM]["targets"]), p["sampled"]["substitutes"]))(self.st(s, home))
        s, home = self.fresh()
        self.replace_g1(s, home)
        self.assertEqual(tested(), (["G2", "G3", "G4", "G5", "G6"], [{"from": "G1", "to": "G6"}]))
        main = [(g, "main") for g in MAIN]
        self.replan(s, home, providers=self.games_as(*main, ("G7", "backup"), ("G8", "second_member")))
        self.assertEqual(tested(), (list(MAIN), []))
        self.cli("substitute", "--provider", "甲", "--from", "G1", "--to", "G7", s=s, home=home)  # 三次打不開的紀錄還在
        self.assertEqual(tested(), (["G2", "G3", "G4", "G5", "G7"], [{"from": "G1", "to": "G7"}]))
        self.replan(s, home, providers=self.games_as(*main[1:], ("G8", "main"), ("G7", "backup"), ("G1", "second_member")))
        self.assertEqual(tested(), (["G2", "G3", "G4", "G5", "G8"], []))

    def test_rows_on_games_that_do_not_count_are_listed(self):
        s, home = self.fresh()
        for _ in range(2):
            self.games("遊戲動畫#1", ("G1", "G7"), s, verdict="fail")
        for _ in range(3):
            self.games("遊戲入口圖#1", ("G1",), s, verdict="fail")
        self.cli("substitute", "--provider", "甲", "--from", "G1", "--to", "G6", s=s)
        self.games("遊戲動畫#1", ("G2", "G3", "G4", "G5", "G6"), s)
        self.games("遊戲動畫#1", ("G8",), s, evidence=[])  # does not count: nothing to list
        review_all(self, s)
        p = self.st(s, home)
        self.assertEqual((p["checklist"][self.ANIM]["state"], sorted(p["checklist"][self.ANIM]["targets"])), ("pass", ["G2", "G3", "G4", "G5", "G6"]))
        self.assertEqual({game: {i: x["state"] for i, x in items.items()} for game, items in p["other_games"].items()},
                         {"G1": {self.ANIM: "fail"}, "G7": {self.ANIM: "fail"}})

    def test_other_entrances_are_listed_and_never_count(self):
        s, home = self.fresh(entries=edit("case/1", scope="entrance"))
        at = lambda e, **kw: add_row(self, s, "case/1", target={"game": None, "entrance": e}, **kw)
        for _ in range(2):
            at("8002/1", verdict="fail")
        review_all(self, s)
        p = self.st(s, home)
        self.assertEqual((p["cases"]["case/1"]["state"], p["other_entrances"]["8002/1"]["case/1"]["state"]), ("not_tested", "fail"))
        at("9001/1")
        review_all(self, s)
        p = self.st(s, home)
        self.assertEqual((p["cases"]["case/1"]["state"], list(p["cases"]["case/1"]["targets"])), ("pass", ["9001/1"]))

    def test_precheck_answer_and_contradiction(self):
        s, home = self.full()
        p = self.st(s, home)["prechecks"][self.PRE]
        self.assertEqual((p["state"], p["answer"]), ("answered", "是"))
        add_row(self, s, "是否有大廳#1", observed={"answer": "否"})
        review_all(self, s)
        self.assertEqual(self.st(s, home)["prechecks"][self.PRE]["reason"], "answers_differ")
        self.rule(self.PRE, "--answer", "是", s=s, home=home)
        p = self.st(s, home)["prechecks"][self.PRE]
        self.assertEqual((p["state"], p["answer"], p["reason"]), ("answered", "是", "ruled"))

    def test_no_feature_must_agree_with_the_precheck(self):
        for answer, want in (("是", ("pending_human", "precheck_says_exists")), ("否", ("no_feature", None))):
            with self.subTest(answer):
                s, home = self.fresh(LOOK_ONLY, entries=edit("是否有大廳#1", governs=[self.ANIM]))
                add_row(self, s, "是否有大廳#1", observed={"answer": answer})
                self.games("遊戲動畫#1", MAIN, s, **self.NF)
                review_all(self, s)
                for g in MAIN:
                    self.rule(self.ANIM, "--game", g, "--verdict", "no_feature", s=s, home=home)
                x = self.st(s, home)["checklist"][self.ANIM]
                self.assertEqual(x["state"], want[0])
                if want[1]:
                    self.assertEqual(x["reason"], want[1])
                    self.rule(self.ANIM, "--verdict", "no_feature", s=s, home=home)
                    self.assertEqual(self.st(s, home)["checklist"][self.ANIM]["state"], "no_feature")

    def test_no_feature_is_asked_again_when_the_precheck_becomes_yes_afterwards(self):
        """裁決整項沒有這個功能的時候，事前確認還不是「是」；之後變成「是」，兩個說法不能都留著。"""
        s, home = self.full(entries=edit("是否有大廳#1", governs=[self.ANIM]), skip=("是否有大廳#1", "遊戲動畫#1"))
        add_row(self, s, "是否有大廳#1", observed={"answer": "否"})
        self.games("遊戲動畫#1", MAIN, s, **self.NF)
        review_all(self, s)
        item = lambda: (lambda x: (x["state"], x["reason"]))(self.st(s, home)["checklist"][self.ANIM])
        nothing = lambda: self.rule(self.ANIM, "--verdict", "no_feature", s=s, home=home)
        nothing()
        self.assertEqual(item(), ("no_feature", "ruled"))
        self.rule(self.PRE, "--answer", "是", s=s, home=home)
        self.assertEqual(item(), ("pending_human", "precheck_says_exists"))
        nothing()  # 知道事前確認說有，還是決定沒有
        self.assertEqual((item(), self.st(s, home)["completion"]), (("no_feature", "ruled"), "complete"))
        self.rule(self.PRE, "--answer", "是", s=s, home=home)
        self.assertEqual(item(), ("no_feature", "ruled"))
        self.rule(self.ANIM, "--verdict", "pass", s=s, home=home)
        self.assertEqual(item(), ("pass", "ruled"))

    def test_a_precheck_that_says_it_exists_only_matters_when_nothing_was_found(self):
        s, home = self.full(entries=edit("是否有大廳#1", governs=[self.ANIM]))
        p = self.st(s, home)
        self.assertEqual((p["prechecks"][self.PRE]["answer"], p["checklist"][self.ANIM]["state"]), ("是", "pass"))

    def test_remembered_no_feature_is_per_provider_and_site(self):
        s, home = self.fresh()
        add_row(self, s, "廠商名稱#1", **self.NF)
        review_all(self, s)
        self.assertEqual(self.st(s, home)["checklist"][self.NAME]["reason"], "first_no_feature")
        self.rule(self.NAME, "--verdict", "no_feature", "--remember", s=s, home=home)
        for name, kw, want in (
            ("same", {}, "no_feature"),
            ("other_provider", dict(provider="乙"), "pending_human"),
            ("other_site", dict(env_text=GOOD_ENV.replace("示範站", "另一站")), "pending_human"),
        ):
            with self.subTest(name):
                s2, _ = self.fresh(kw, home=home)
                add_row(self, s2, "廠商名稱#1", **self.NF)
                review_all(self, s2)
                self.assertEqual(self.st(s2, home, kw.get("provider", "甲"))["checklist"][self.NAME]["state"], want)

    def test_a_remembered_no_feature_is_not_used_once_the_feature_was_seen(self):
        s, home = self.fresh()
        self.games("遊戲動畫#1", MAIN, s, **self.NF)
        self.rule(self.ANIM, "--verdict", "no_feature", "--remember", s=s, home=home)
        s, _ = self.fresh(home=home)
        self.games("遊戲動畫#1", MAIN, s, **self.NF)
        review_all(self, s)
        anim = lambda: (lambda x: (x["state"], x["reason"], sorted({t["reason"] for t in x["targets"].values()}, key=str)))(self.st(s, home)["checklist"][self.ANIM])
        self.assertEqual(anim(), ("no_feature", None, [None]))
        self.games("遊戲動畫#1", ("G1",), s)
        review_all(self, s)
        self.assertEqual(anim(), ("pending_human", "no_feature_and_pass", ["first_no_feature", "no_feature_and_pass"]))

    def test_rows_of_one_provider_do_not_count_for_another(self):
        s, home = self.fresh(dict(LOOK_ONLY, providers=[("甲", "電子"), ("乙", "電子")]))
        fill_all(self, s, providers=("甲",))
        review_all(self, s)
        a, b = self.st(s, home), self.st(s, home, "乙")
        self.assertEqual(
            (a["completion"], b["completion"], b["counts"]["checklist"], b["counts"]["cases"]),
            ("complete", "incomplete", {"not_tested": 4}, {"not_tested": 2}),
        )

    def test_decisions_for_one_provider_do_not_count_for_another(self):
        s, home = self.fresh(dict(providers=[("甲", "電子"), ("乙", "電子")]))
        here = dict(s=s, home=home)
        self.cli("skip", "--item", self.ANIM, "--provider", "甲", stdin="這次不用測", **here)
        add_row(self, s, "case/1", verdict="fail")
        self.rule("case/1", "--verdict", "pass", **here)
        for _ in range(3):
            self.games("遊戲入口圖#1", ("G1",), s, verdict="fail")
        self.cli("substitute", "--provider", "甲", "--from", "G1", "--to", "G6", **here)
        self.assertEqual(
            [
                (p["checklist"][self.ANIM]["state"], p["cases"]["case/1"]["state"], p["sampled"]["substitutes"])
                for p in (self.st(s, home), self.st(s, home, "乙"))
            ],
            [("excluded", "pass", [{"from": "G1", "to": "G6"}]), ("not_tested", "not_tested", [])],
        )

    def test_cannot_test_in_every_game_needs_the_tester(self):
        self.games("case/2", MAIN, **self.CT)
        review_all(self, self.s)
        x = self.st()["cases"]["case/2"]
        self.assertEqual((x["state"], x["reason"]), ("pending_human", "all_cannot_test"))

    def test_cannot_test_confirmed_game_by_game_is_not_asked_again(self):
        """逐款遊戲都裁決無法測試以後，不用再問一次整項。"""
        self.games("case/2", MAIN, **self.CT)
        review_all(self, self.s)
        found = lambda: (lambda x: (x["state"], x["reason"]))(self.st()["cases"]["case/2"])
        for game in MAIN[1:]:
            self.rule("case/2", "--game", game, "--verdict", "cannot_test")
        self.assertEqual(found(), ("pending_human", "all_cannot_test"))
        self.rule("case/2", "--game", MAIN[0], "--verdict", "cannot_test")
        self.assertEqual(found(), ("cannot_test", "ruled"))
        self.rule("case/2", "--game", MAIN[0], "--verdict", "no_feature")
        self.assertEqual(found(), ("cannot_test", "ruled"))

    def test_failure_in_one_game_does_not_hide_the_games_left(self):
        def anim():
            p = self.st(s, home)
            found = p["checklist"][self.ANIM]
            return p["completion"], p["reasons"]["failed_unfinished"], found["state"], found["unfinished"], found["to_test"]

        s, home = self.full(skip=("遊戲動畫#1",))
        for _ in range(2):
            self.games("遊戲動畫#1", MAIN[:1], s, verdict="fail")
        review_all(self, s)
        self.assertEqual(anim(), ("incomplete", 1, "fail", list(MAIN[1:]), list(MAIN[1:])))
        self.games("遊戲動畫#1", MAIN[1:], s)
        self.assertEqual(anim(), ("incomplete", 1, "fail", list(MAIN[1:]), []))  # 只差複查，不用再測
        review_all(self, s)
        self.assertEqual(anim(), ("complete", 0, "fail", [], []))

    def test_failed_case_does_not_hide_the_own_part_of_the_item(self):
        s, home = self.full(skip=("遊戲入口圖#1", "case/2"))
        for _ in range(2):
            self.games("case/2", MAIN, s, verdict="fail")
        review_all(self, s)
        p = self.st(s, home)
        self.assertEqual((p["completion"], p["checklist"][self.ITEM]["state"], p["checklist"][self.ITEM]["unfinished"]), ("incomplete", "fail", list(MAIN)))
        self.assertEqual((p["cases"]["case/2"]["state"], p["cases"]["case/2"]["unfinished"]), ("fail", []))

    def test_own_part_that_could_not_be_tested_still_waits_behind_a_failed_case(self):
        """自己的檢查無法測試、case 未通過：整項是未通過，但無法測試的部分還是要問測試人員。"""
        s, home = self.full(skip=("遊戲入口圖#1", "case/2"))
        for _ in range(2):
            self.games("case/2", MAIN, s, verdict="fail")
        self.games("遊戲入口圖#1", MAIN, s, **self.CT)
        review_all(self, s)

        def found():
            p = self.st(s, home)
            item = p["checklist"][self.ITEM]
            return p["completion"], p["can_do"], item["state"], item["unfinished"], item["to_test"], {target["reason"] for target in item["targets"].values()}

        self.assertEqual(found(), ("incomplete", 1, "fail", list(MAIN), [], {"all_cannot_test"}))
        for game in MAIN:
            self.rule(self.ITEM, "--game", game, "--verdict", "cannot_test", s=s, home=home)
        self.assertEqual(found(), ("complete", 0, "fail", [], [], {"ruled"}))

    def test_a_ruling_without_a_result_does_not_hide_a_failed_case(self):
        """測試人員確認的是自己的檢查沒有結果；判定它的 case 未通過，整項還是未通過。說整項通過的，照裁決。"""
        s, home = self.full(skip=("遊戲入口圖#1", "case/2"))
        for _ in range(2):
            self.games("case/2", MAIN, s, verdict="fail")
        self.games("遊戲入口圖#1", MAIN, s, **self.CT)
        review_all(self, s)
        for verdict, state in (("cannot_test", "fail"), ("no_feature", "fail"), ("pass", "pass")):
            with self.subTest(verdict):
                self.rule(self.ITEM, "--verdict", verdict, s=s, home=home)
                p = self.st(s, home)
                item = p["checklist"][self.ITEM]
                self.assertEqual((p["completion"], item["state"], item["unfinished"], item["to_test"]), ("complete", state, [], []))
        self.games("case/2", MAIN[:1], s, verdict="fail")
        self.assertEqual(self.st(s, home)["checklist"][self.ITEM]["reason"], "new_rows_after_ruling")

    def test_ruling_on_the_whole_item_covers_the_games_left(self):
        s, home = self.full(skip=("遊戲動畫#1",))
        self.games("遊戲動畫#1", MAIN[:1], s)
        self.rule(self.ANIM, "--verdict", "fail", s=s, home=home)
        p = self.st(s, home)
        self.assertEqual((p["completion"], p["checklist"][self.ANIM]["unfinished"]), ("complete", []))

    def test_item_answered_only_by_a_skipped_case_is_excluded_with_it(self):
        self.cli("skip", "--item", "case/1", stdin="這次不用測")
        x = self.st()["checklist"][self.FIRST]
        self.assertEqual((x["state"], x["parts"]), ("excluded", {"own": None, "cases": {"case/1": "excluded"}}))

    def test_a_skip_does_not_move_to_another_test(self):
        """case 只有編號：清單改過，同一個編號變成別的測試時，先前的「不測」不能算在新的上面。"""
        s, home = self.full(skip=("case/1",))
        self.cli("skip", "--item", "case/1", stdin="這次不用測", s=s, home=home)
        self.assertEqual(self.st(s, home)["completion"], "complete_with_exclusions")
        recapture_cases(self, s, cases_rows([("遊戲入口", "遊戲商入口", "電腦版", "檢查大廳的退出按鈕", "可以回到首頁"), CASES[1]]))
        self.replan(s, home)
        p = self.st(s, home)
        self.assertEqual((p["completion"], p["cases"]["case/1"]["state"], p["checklist"][self.FIRST]["state"]), ("incomplete", "not_tested", "not_tested"))

    def test_a_skip_can_be_taken_back(self):
        s, home = self.fresh(dict(providers=[("甲", "電子"), ("乙", "電子")]))
        states = lambda: [self.st(s, home, name)["checklist"][self.ANIM]["state"] for name in ("甲", "乙")]
        self.cli("skip", "--item", self.ANIM, stdin="這次不用測", s=s, home=home)
        self.assertEqual(states(), ["excluded", "excluded"])
        self.cli("unskip", "--item", self.ANIM, "--provider", "甲", stdin="甲還是要測", s=s, home=home)
        self.assertEqual(states(), ["not_tested", "excluded"])
        self.cli("skip", "--item", self.ANIM, "--provider", "甲", stdin="算了，不測", s=s, home=home)
        self.cli("unskip", "--item", self.ANIM, "--provider", "乙", stdin="乙要測", s=s, home=home)
        self.assertEqual(states(), ["excluded", "not_tested"])

    def test_newest_ruling_on_an_item_wins(self):
        self.games("遊戲入口圖#1", MAIN[:1])
        self.rule(self.ITEM, "--verdict", "fail")
        self.rule(self.ITEM, "--verdict", "pass")
        self.assertEqual(self.st()["checklist"][self.ITEM]["state"], "pass")

    def test_nothing_to_test_is_not_complete(self):
        """清單裡沒有這間遊戲商的項目：是清單沒有準備好，不是測完了。"""
        nothing = {"bad_lines": 0, "approval": [], "failed_unfinished": 0, "to_redo": 0}
        for found, want in (([], "incomplete"), (["pass"], "complete"), (["pass", "excluded"], "complete_with_exclusions")):
            with self.subTest(found):
                self.assertEqual(status.ProviderStatus.completion(found, nothing), want)

    def test_complete(self):
        p = self.st(*self.full())
        self.assertEqual((p["completion"], p["counts"]), ("complete", {"checklist": {"pass": 4}, "cases": {"pass": 2}, "prechecks": {"answered": 1}}))

    def test_what_keeps_it_incomplete(self):
        s, home = self.full(skip=("遊戲動畫#1",))
        p = self.st(s, home)
        self.assertEqual((p["completion"], p["reasons"]["not_tested"]), ("incomplete", 1))
        s, home = self.full()
        self.games("case/2", ("G1",), s)
        p = self.st(s, home)
        self.assertEqual((p["completion"], p["reasons"]["unaudited"]), ("incomplete", 2))  # case/2 and the item it answers
        s, home = self.full()
        add_row(self, s, "case/1", **self.CT)
        review_all(self, s)
        p = self.st(s, home)
        self.assertEqual((p["completion"], p["reasons"]["pending_human"]), ("incomplete", 2))
        s, home = self.full()
        append_text(os.path.join(s, "checks.jsonl"), '{"type":"row","seq":')
        p = self.st(s, home)
        self.assertEqual((p["completion"], p["reasons"]["bad_lines"]), ("incomplete", 1))
        self.cli("void-line", "--line", str(len(read_text(os.path.join(s, "checks.jsonl")).splitlines())), stdin="當機留下的", s=s, home=home)
        self.assertEqual(self.st(s, home)["completion"], "complete")

    def test_a_rejected_result_that_has_to_be_repeated_keeps_it_incomplete(self):
        """通過之後又看到不同的結果，但那一筆寫得不完整：不能照先前的通過算完成。"""
        s, home = self.full()
        self.games("遊戲動畫#1", ("G1",), s, verdict="fail", observed={"looked_at": "", "seen": "完全不動"})
        p = self.st(s, home)
        self.assertEqual((p["completion"], p["checklist"][self.ANIM]["state"], p["reasons"]["to_redo"]), ("incomplete", "pass", 1))
        for _ in range(2):
            self.games("遊戲動畫#1", ("G1",), s, verdict="fail")
        review_all(self, s)
        p = self.st(s, home)
        self.assertEqual((p["completion"], p["checklist"][self.ANIM]["state"], p["reasons"]["to_redo"]), ("complete", "fail", 0))

    def test_a_rejected_result_of_one_provider_does_not_hold_up_the_other(self):
        s, home = self.fresh({**LOOK_ONLY, "providers": [("甲", "電子"), ("乙", "電子")]})
        fill_all(self, s)
        review_all(self, s)
        self.games("遊戲動畫#1", ("G1",), s, provider="甲", evidence=[])
        self.assertEqual([self.st(s, home, name)["reasons"]["to_redo"] for name in ("甲", "乙")], [1, 0])
        self.assertEqual([self.st(s, home, name)["completion"] for name in ("甲", "乙")], ["incomplete", "complete"])

    def test_damaged_lines_of_the_other_logs_keep_it_incomplete(self):
        s, home = self.full()
        end_of = {log: len(jsonl(s, log)) + 1 for log in ("audit.jsonl", "plan-changes.jsonl")}
        for log in end_of:
            append_text(os.path.join(s, log), '{"type":')
        p = self.st(s, home)
        self.assertEqual((p["completion"], p["reasons"]["bad_lines"]), ("incomplete", 2))
        for log, line in end_of.items():
            self.cli("void-line", "--log", log, "--line", str(line), stdin="當機留下的", s=s, home=home)
        self.assertEqual(self.st(s, home)["completion"], "complete")

    def test_an_untested_case_or_precheck_alone_keeps_it_incomplete(self):
        for name, kw in (("case", dict(entries=edit("遊戲入口圖#1", derive_from=[]), skip=("case/2",))), ("precheck", dict(skip=("是否有大廳#1",)))):
            with self.subTest(name):
                p = self.st(*self.full(**kw))
                self.assertEqual((p["completion"], p["counts"]["checklist"], p["reasons"]["not_tested"]), ("incomplete", {"pass": 4}, 1))

    def test_exclusions(self):
        self.cli("skip", "--item", self.ANIM, stdin="這次不用測")
        p = self.st()
        self.assertEqual((p["checklist"][self.ANIM]["state"], p["completion"]), ("excluded", "incomplete"))  # one skip does not finish a session
        s, home = self.full(skip=("遊戲動畫#1",))
        self.cli("skip", "--item", self.ANIM, stdin="這次不用測", s=s, home=home)
        self.assertEqual(self.st(s, home)["completion"], "complete_with_exclusions")
        out = edit("遊戲動畫#1", will_test=False, skip_reason="tester_excluded", skip_quote="這次不用")
        self.assertEqual(self.st(*self.full(entries=out))["completion"], "complete_with_exclusions")
        self.assertEqual(self.st(*self.full(entries=out, skip=("case/2",)))["completion"], "incomplete")

    def test_plan_changed_after_the_approval(self):
        s, home = self.full()
        rewrite(s, lambda p: edit("遊戲動畫#1", will_test=False, skip_reason="tester_excluded", skip_quote="編的")(p["entries"]), "plan.json")
        p = self.st(s, home)
        self.assertEqual((p["completion"], p["reasons"]["approval"]), ("incomplete", ["plan_changed"]))

    def test_env_edited_for_the_next_session_does_not_undo_a_finished_one(self):
        s, home = self.full()
        f = load(s, "session.json")["env_path"]
        t = read_text(f)
        write_text(f, t.replace("member01", "member99"))
        p = self.st(s, home)
        self.assertEqual((p["completion"], p["reasons"]["approval"]), ("complete", []))
        self.assertEqual(add_row(self, s, "case/1").returncode, 2)  # writing is still refused

    def test_entry_taken_out_of_the_plan_is_not_tested(self):
        s, home = self.full()
        rewrite(s, lambda p: p.update(entries=[e for e in p["entries"] if e["id"] != self.ANIM]), "plan.json")
        p = self.st(s, home)
        x = p["checklist"][self.ANIM]
        self.assertEqual(
            (p["completion"], x["state"], x["reason"], p["reasons"]["approval"]), ("incomplete", "not_tested", "no_plan_entry", ["plan_changed"])
        )

    def test_an_output_that_cannot_be_written_is_named(self):
        """說的是寫不進哪個檔案，不是讀不到計畫。"""
        for script, output in (("checks_validate.py", "checks-validated.json"), ("plan_render.py", "plan-screen.json"),
                               ("status.py", "status.json"), ("summary.py", "status.json")):
            with self.subTest(script):
                s, home = self.full(skip=("遊戲動畫#1",))
                self.assertEqual(run(script, "--session", s, env={"CHECKLIST_HOME": home}).returncode, 0)
                os.unlink(os.path.join(s, output))
                os.makedirs(os.path.join(s, output))  # 同名的資料夾：每一種系統都換不掉
                r = run(script, "--session", s, env={"CHECKLIST_HOME": home})
                self.assertEqual(r.returncode, 2, r.stderr)
                self.assertRegex(r.stderr, f"寫不進 .*{re.escape(output)}（")
                self.assertEqual([name for name in os.listdir(s) if name.startswith(".tmp-")], [])

    def test_list_leaves_out_other_folders_and_shows_the_newest_first(self):
        root = os.path.dirname(self.s)
        os.makedirs(os.path.join(root, "not-a-session"))
        new = last_json(run("session_init.py", "--env", write_env(self, GOOD_ENV), "--mode", "regression", "--book", GOOD_BOOK, "--root", root))[
            "session"
        ]
        j = last_json(run("status.py", "--list", "--root", root, env={"CHECKLIST_HOME": self.home}))
        self.assertEqual(
            [(x["session"], x["approved"], x["providers"], x["completion"], x["can_do"]) for x in j["sessions"]],
            [(new, False, [], {}, {}), (self.s, True, ["甲（電子）"], {"甲": "incomplete"}, {"甲": 7})],
        )
        self.assertEqual([x["error"] for x in j["sessions"]], [None, None])

    def sessions(self):
        root = os.path.dirname(self.s)
        return last_json(run("status.py", "--list", "--root", root, env={"CHECKLIST_HOME": self.home}))["sessions"]

    def test_what_can_still_be_done_leaves_out_what_this_version_cannot_test(self):
        """有金額類項目的計畫，這一版永遠不會是完成；要分得出還能做的，跟只剩這一版做不到的。"""
        can_do = lambda: self.sessions()[0]["can_do"]
        self.assertEqual(can_do(), {"甲": 7})  # 全檢表 4、case 2、事前確認 1；金額顯示與 case 3 這一版不能測
        fill_all(self, self.s)
        self.assertEqual(can_do(), {"甲": 6})  # 等複查；廠商名稱由程式判定
        review_all(self, self.s)
        self.assertEqual((can_do(), self.sessions()[0]["completion"]), ({"甲": 0}, {"甲": "incomplete"}))
        for _ in range(2):
            self.games("遊戲動畫#1", ("G1",), verdict="fail")
        self.games("遊戲動畫#1", ("G2",), verdict="fail")
        review_all(self, self.s)
        self.assertEqual(can_do(), {"甲": 1})  # G2 只未通過一次
        self.cli("skip", "--item", self.ANIM, stdin="這次不用測")
        self.assertEqual(can_do(), {"甲": 0})
        self.games("case/2", ("G1",), evidence=[])
        self.assertEqual(can_do(), {"甲": 1})  # 這一筆要重測

    def test_list_shows_a_finished_session_as_approved_after_the_env_changes(self):
        f = load(self.s, "session.json")["env_path"]
        write_text(f, read_text(f).replace("member01", "member99"))
        self.assertIs(self.sessions()[0]["approved"], True)

    def test_list_says_which_session_cannot_be_read(self):
        write_text(os.path.join(self.s, "plan.json"), "{")
        found, = self.sessions()
        self.assertEqual((found["approved"], found["completion"]), (False, {}))
        self.assertIn("JSONDecodeError", found["error"])
        write_text(os.path.join(self.s, "session.json"), "{")
        self.assertIn("session.json", self.sessions()[0]["error"])


if __name__ == "__main__":
    unittest.main()
