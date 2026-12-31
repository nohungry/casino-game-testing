# -*- coding: utf-8 -*-
"""states.py 與 status.py：一個項目的狀態、彙總到遊戲商、完成度。

每一筆結果是 AI 寫的，這裡測的是幾筆合起來算什麼：複查看到的不同由 AI 用 corrects 更正、第一次判定無此功能直接算、
還沒改回的後台設定算未完成；程式不讀下注與注單。
資料全部是編造的；要驗證的那一次用命令列執行，準備樣本的在同一個行程裡執行，純函式直接呼叫。
"""

import ast, os, sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from checklist_samples import *  # noqa: E402,F403
import states  # noqa: E402
import status  # noqa: E402


def clock(ahead):
    """這段期間（with）程式記下的時間，比現在晚 ahead 秒；負的是早幾秒。只對同一個行程裡執行的程式（call、add_row、review_all）有用。"""
    return mock.patch("common.now_ts", lambda: time.strftime("%Y-%m-%d %H:%M:%S", time.localtime(time.time() + ahead)))


def frozen_clock():
    """這段期間（with）程式記下的時間都是同一秒。跟 clock 一樣，只對同一個行程裡執行的程式有用。"""
    now = time.strftime("%Y-%m-%d %H:%M:%S")
    return mock.patch("common.now_ts", lambda: now)


def AT(minute, second=0):
    """樣本的時間：10 點幾分幾秒。第 n 筆結果列在第 n 分鐘寫入，它的複查在同一分鐘的第 30 秒記下（比下一筆早）。"""
    return f"2026-12-29 10:{minute:02d}:{second:02d}"


def R(seq, verdict, audit=True, sha=None, valid=True, evaluated=True, answer=None, corrects=(), ts=None):
    """checks_validate 算過的一筆結果列；只有 target_state 會讀的欄位。ts 是寫入的時間，沒給就是 AT(seq)。"""
    return {
        "seq": seq,
        "ts": ts or AT(seq),
        "valid": valid,
        "evaluated": evaluated,
        "verdict": verdict,
        "problems": [],
        "needs_audit": audit,
        "row_sha256": sha or f"h{seq}",
        "answer": answer,
        "corrects": list(corrects),
        "corrected_by": None,
    }


def CHANGED(seq):
    """清單或計畫改過以前寫的結果列。"""
    return {**R(seq, None, valid=False, evaluated=False), "problems": ["entry_changed"]}


def FIXED(seq, by):
    """被後來的第 by 筆更正的結果列：不算數，也不用複查。"""
    return {**R(seq, None, audit=False, valid=False, evaluated=False), "problems": ["corrected"], "corrected_by": by}


def A(sha, state="agree", ts=None, last_seq=None):
    """一筆複查，跟 audit.py 寫的一樣記著是第幾筆結果列的（雜湊是 h<編號> 的那一筆；其他的雜湊不屬於任何一筆）。

    ts 是複查結果記下的時間；沒給就是那一筆結果列寫入之後 30 秒，比下一筆結果列早。
    last_seq 是記下時 checks.jsonl 最後一筆的編號；沒給就是以前的紀錄，沒有這一欄。
    """
    seq = int(sha[1:]) if sha[1:].isdigit() else 0
    return {"seq": seq, "row_sha256": sha, "state": state, "ts": ts or AT(seq, 30), **({} if last_seq is None else {"last_seq": last_seq})}


def U(seq, verdict, answer=None, rows=None, disagreed=False):
    """裁決。rows 是裁決當時的結果列；沒給就是編號比它小的那幾筆、當時跟現在相同（由 state_of 填）。disagreed 是當時複查已經不同意。"""
    return {"seq": seq, "verdict": verdict, "answer": answer, "quote": "…", "based_on": rows and [as_ruled(r, disagreed) for r in rows]}


def as_ruled(row, disagreed=False):
    return {**{key: row[key] for key in ("seq", "valid", "verdict", "answer")}, "disagreed": disagreed}


def state_of(rows, rulings, audits, remembered):
    earlier = lambda ruling: [as_ruled(r) for r in rows if r["seq"] < ruling["seq"]]
    return status.target_state(rows, [{**u, "based_on": u["based_on"] or earlier(u)} for u in rulings], audits, remembered)


F = lambda seq: R(seq, "fail", audit=False)
LOST = lambda seq, verdict, answer=None, corrects=(): R(seq, verdict, valid=False, answer=answer, corrects=corrects)  # 截圖後來被改過或不見了
P = lambda seq, *corrects: R(seq, "pass", corrects=corrects)  # 通過；後面是它更正的那幾筆
FAILS = lambda seq, *corrects: R(seq, "fail", corrects=corrects)  # 未通過（要複查的），其他同上


class TargetState(unittest.TestCase):
    CASES = [  # name, rows, rulings, audits, remembered, expected state, expected reason
        ("pass_reviewed", [R(1, "pass")], [], [A("h1")], False, "pass", None),
        ("pass_not_reviewed", [R(1, "pass")], [], [], False, "unaudited", None),
        ("pass_review_of_older_version", [R(1, "pass", sha="new")], [], [A("old")], False, "unaudited", None),
        ("a_row_that_needs_no_review", [R(1, "pass", audit=False)], [], [], False, "pass", None),
        # 複查看到的不同：算沒測，等 AI 重看截圖、用 corrects 再寫一筆；不是等測試人員
        ("auditor_disagrees", [R(1, "pass")], [], [A("h1", "disagree")], False, "not_tested", "auditor_disagrees"),
        (
            "later_agreeing_row_does_not_settle_it",
            [R(1, "pass"), R(2, "pass")],
            [],
            [A("h1", "disagree"), A("h2")],
            False,
            "not_tested",
            "auditor_disagrees",
        ),
        # 同一筆複查了兩次（例如同一批做了兩包）：有一次不同意就要更正，不能靠另一次同意蓋掉
        ("a_later_agreement_does_not_clear_a_disagreement", [R(1, "pass")], [], [A("h1", "disagree"), A("h1")], False, "not_tested", "auditor_disagrees"),
        ("a_later_disagreement_counts", [R(1, "pass")], [], [A("h1"), A("h1", "disagree")], False, "not_tested", "auditor_disagrees"),
        ("reviewed_twice_and_agreed_twice", [R(1, "pass")], [], [A("h1"), A("h1")], False, "pass", None),
        ("no_rows", [], [], [], False, "not_tested", "no_valid_row"),
        ("only_rejected_rows", [R(1, None, valid=False, evaluated=False)], [], [], False, "not_tested", "rows_rejected"),
        ("evidence_replaced_later_does_not_count", [R(1, "pass", valid=False)], [], [A("h1")], False, "not_tested", "rows_rejected"),
        ("rejected_row_does_not_hide_a_good_one", [R(1, None, valid=False), R(2, "pass")], [], [A("h2")], False, "pass", None),
        ("one_fail", [F(1)], [], [], False, "not_tested", "fail_not_reproduced"),
        ("two_fails", [F(1), F(2)], [], [], False, "fail", None),
        ("two_fails_not_reviewed", [R(1, "fail"), R(2, "fail")], [], [A("h1")], False, "unaudited", None),
        ("fail_then_pass", [F(1), R(2, "pass")], [], [A("h2")], False, "pending_human", "fail_then_pass"),
        ("pass_then_two_fails", [R(1, "pass"), F(2), F(3)], [], [A("h1")], False, "fail", None),
        # 第一次判定無此功能：直接算，原因留著，報告才列得出來請測試人員看一次；記住過的沒有原因
        ("no_feature_first_time", [R(1, "no_feature")], [], [A("h1")], False, "no_feature", "first_no_feature"),
        ("no_feature_remembered", [R(1, "no_feature")], [], [A("h1")], True, "no_feature", None),
        ("first_no_feature_still_needs_review", [R(1, "no_feature")], [], [], False, "unaudited", None),
        ("remembered_still_needs_review", [R(1, "no_feature")], [], [], True, "unaudited", None),
        ("first_no_feature_the_review_disagrees", [R(1, "no_feature")], [], [A("h1", "disagree")], False, "not_tested", "auditor_disagrees"),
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
        ("ruled_row_has_another_result_now", [R(1, "fail")], [U(2, "pass", rows=[R(1, "pass")])], [], False, "pending_human", "ruled_rows_changed"),
        ("ruled_after_the_evidence_was_lost", [LOST(1, "fail")], [U(2, "pass", rows=[LOST(1, "fail")])], [], False, "pass", "ruled"),
        ("row_the_ruling_did_not_know", [R(1, "pass"), F(2)], [U(3, "pass", rows=[R(1, "pass")])], [], False, "pending_human", "new_rows_after_ruling"),
        ("ruled_row_is_gone", [], [U(2, "pass", rows=[R(1, "pass")])], [], False, "pending_human", "ruled_rows_changed"),
        ("review_disagrees_after_the_ruling", [R(1, "pass")], [U(2, "pass")], [A("h1", "disagree")], False, "pending_human", "ruled_rows_changed"),
        ("review_disagrees_about_another_row_after_the_ruling", [R(1, "pass")], [U(2, "pass")], [A("other", "disagree")], False, "pass", "ruled"),
        ("ruled_after_the_review_disagreed", [R(1, "pass")], [U(2, "pass", rows=[R(1, "pass")], disagreed=True)], [A("h1", "disagree")], False, "pass", "ruled"),
        ("review_agrees_after_the_ruling", [R(1, "pass")], [U(2, "fail")], [A("h1")], False, "fail", "ruled"),
        ("tested_before_the_plan_changed", [CHANGED(1)], [], [], False, "not_tested", "entry_changed"),
        ("rejected_again_after_the_plan_changed", [CHANGED(1), R(2, None, valid=False, evaluated=False)], [], [], False, "not_tested", "rows_rejected"),
        ("no_feature_and_pass", [R(1, "no_feature"), R(2, "pass")], [], [A("h1"), A("h2")], True, "pending_human", "no_feature_and_pass"),
        ("no_feature_then_two_fails", [R(1, "no_feature"), F(2), F(3)], [], [], True, "fail", None),
        ("no_feature_and_pass_then_two_fails", [R(1, "no_feature"), R(2, "pass"), F(3), F(4)], [], [], True, "fail", None),
        # 更正（corrects）：被更正的那一筆複查不同意過，更正它的這一筆就算數，不再複查一次
        ("corrected_after_the_review_disagreed", [FIXED(1, 2), P(2, 1)], [], [A("h1", "disagree")], False, "pass", None),
        ("corrected_before_any_review", [FIXED(1, 2), P(2, 1)], [], [], False, "unaudited", None),
        ("corrected_a_row_the_review_agreed_with", [FIXED(1, 2), P(2, 1)], [], [A("h1")], False, "unaudited", None),
        (
            "a_correction_the_review_itself_disagrees_with",
            [FIXED(1, 2), P(2, 1)],
            [],
            [A("h1", "disagree"), A("h2", "disagree")],
            False,
            "not_tested",
            "auditor_disagrees",
        ),
        (
            "the_disagreement_is_about_a_row_it_does_not_correct",
            [R(1, "pass"), FIXED(2, 4), R(3, "fail"), R(4, "fail", corrects=[2])],
            [],
            [A("h1", "disagree"), A("h3")],
            False,
            "unaudited",
            None,
        ),
        (
            "a_correction_does_not_settle_another_disagreement",
            [R(1, "pass"), FIXED(2, 3), P(3, 2)],
            [],
            [A("h1", "disagree"), A("h2", "disagree")],
            False,
            "not_tested",
            "auditor_disagrees",
        ),
        ("several_rows_corrected_at_once", [FIXED(1, 3), FIXED(2, 3), P(3, 1, 2)], [], [A("h2", "disagree")], False, "pass", None),
        # 更正要寫在那一次不同意記下以後才算：之前就寫好的（例如複查包做好以後、比對以前），AI 沒看過複查的意見，照常要複查
        ("corrected_before_the_disagreement_was_recorded", [FIXED(1, 2), P(2, 1)], [], [A("h1", "disagree", AT(2, 30))], False, "unaudited", None),
        ("corrected_in_the_same_second_as_the_disagreement", [FIXED(1, 2), P(2, 1)], [], [A("h1", "disagree", AT(2))], False, "unaudited", None),
        # 複查有記下當時最後一筆的編號：同一秒寫的也分得出先後
        ("corrected_in_the_same_second_after_the_disagreement", [FIXED(1, 2), P(2, 1)], [], [A("h1", "disagree", AT(2), last_seq=1)], False, "pass", None),
        ("corrected_in_the_same_second_before_the_disagreement", [FIXED(1, 2), P(2, 1)], [], [A("h1", "disagree", AT(2), last_seq=2)], False, "unaudited", None),
        ("corrected_a_second_after_the_disagreement", [FIXED(1, 2), P(2, 1)], [], [A("h1", "disagree", AT(1, 59))], False, "pass", None),
        ("corrected_before_the_disagreement_then_reviewed", [FIXED(1, 2), P(2, 1)], [], [A("h1", "disagree", AT(2, 30)), A("h2", ts=AT(3))], False, "pass", None),
        (
            "corrected_before_the_disagreement_and_the_review_disagrees_with_it_too",
            [FIXED(1, 2), P(2, 1)],
            [],
            [A("h1", "disagree", AT(2, 30)), A("h2", "disagree", AT(3))],
            False,
            "not_tested",
            "auditor_disagrees",
        ),
        (
            "corrected_between_two_disagreements",  # 第一次不同意以後重看過了；同一筆後來又被不同意一次，不影響
            [FIXED(1, 2), P(2, 1)],
            [],
            [A("h1", "disagree"), A("h1", "disagree", AT(2, 30))],
            False,
            "pass",
            None,
        ),
        (
            "of_two_corrected_rows_one_was_disagreed_with_before",  # 更正的兩筆裡，只要有一筆的不同意在這一筆之前
            [FIXED(1, 3), FIXED(2, 3), P(3, 1, 2)],
            [],
            [A("h1", "disagree", AT(3, 30)), A("h2", "disagree")],
            False,
            "pass",
            None,
        ),
        # 一筆只能被更正一次（checks_validate 只把它列在第一筆更正它的 corrects）：後面再引用它的，corrects 是空的，照常要複查
        ("a_second_row_that_names_the_disagreed_row", [FIXED(1, 2), P(2, 1), P(3)], [], [A("h1", "disagree")], False, "unaudited", None),
        ("a_correction_of_the_correction_is_reviewed", [FIXED(1, 2), FIXED(2, 3), P(3, 2)], [], [A("h1", "disagree")], False, "unaudited", None),
        # 被更正的不再算：未通過被更正以後，不是「先未通過後通過」，也不算一次未通過
        ("corrected_failure_no_longer_counts", [FIXED(1, 2), P(2, 1)], [], [A("h2")], False, "pass", None),
        ("corrected_into_a_failure_has_to_be_seen_again", [FIXED(1, 2), FAILS(2, 1)], [], [A("h1", "disagree")], False, "not_tested", "fail_not_reproduced"),
        ("corrected_into_a_failure_seen_twice", [FIXED(1, 2), FAILS(2, 1), R(3, "fail")], [], [A("h1", "disagree"), A("h3")], False, "fail", None),
        ("corrected_into_a_failure_the_second_is_not_reviewed", [FIXED(1, 2), FAILS(2, 1), R(3, "fail")], [], [A("h1", "disagree")], False, "unaudited", None),
        ("only_the_corrected_row_is_left", [FIXED(1, 2), LOST(2, "pass", corrects=[1])], [], [A("h1", "disagree")], False, "not_tested", "rows_rejected"),
        ("corrected_then_the_plan_changed", [FIXED(1, 2), {**CHANGED(2), "corrects": [1]}], [], [], False, "not_tested", "entry_changed"),
        (
            "correction_after_a_ruling_reopens_it",
            [FIXED(1, 3), P(3, 1)],
            [U(2, "pass", rows=[R(1, "pass")])],
            [A("h1", "disagree")],
            False,
            "pending_human",
            "new_rows_after_ruling",
        ),
    ]

    def test_cases(self):
        for name, rows, rulings, audits, remembered, state, reason in self.CASES:
            with self.subTest(name):
                got = state_of(rows, rulings, audits, remembered)
                self.assertEqual((got["state"], got["reason"], got["rows"]), (state, reason, [r["seq"] for r in rows]))

    def test_answers(self):
        self.assertEqual(state_of([R(1, "answered", answer="是")], [], [A("h1")], False)["answer"], "是")
        self.assertEqual(state_of([R(1, "answered", answer="否")], [U(2, "answered", "是")], [], False)["answer"], "是")
        self.assertEqual(state_of([FIXED(1, 2), R(2, "answered", answer="是", corrects=[1])], [], [A("h1", "disagree")], False)["answer"], "是")

    def test_every_state_and_reason_has_a_chinese_text(self):
        used = {state_of(r, u, a, m)["reason"] for _, r, u, a, m, _, _ in self.CASES} - {None}
        self.assertEqual(used - set(status.REASON_LABELS), set())
        self.assertEqual(set(status.STATE_LABELS) | {"pass", "fail", "no_feature", "cannot_test"}, set(status.STATES))

    def test_every_state_is_reachable(self):
        self.assertEqual(
            {state_of(r, u, a, m)["state"] for _, r, u, a, m, _, _ in self.CASES} | {"excluded"}, set(status.STATES)
        )

    def test_a_row_that_used_to_wait_for_data_no_longer_holds_the_result(self):
        """以前最新的一筆在等資料（注單、開獎）時，前面的通過先不算；現在沒有這種狀態，那樣的一筆只是不算數的紀錄。"""
        waiting = {**R(2, None, valid=False, evaluated=False), "waiting": True, "problems": ["waiting_record"]}
        got = state_of([R(1, "pass"), waiting], [], [A("h1")], False)
        self.assertEqual((got["state"], got["reason"]), ("pass", None))
        self.assertEqual([code for code in status.REASON_LABELS if code.startswith("waiting")], [])


class ReviewOf(unittest.TestCase):
    """一筆結果列複查過了沒有。audit.py 用它決定哪些還要複查，裁決用它記下當時複查同不同意。"""

    def test_own_review(self):
        row = R(1, "pass")
        for audits, want in (([], None), ([A("h1")], "agree"), ([A("h1", "disagree")], "disagree"), ([A("h2", "disagree")], None),
                             ([A("h1", "disagree"), A("h1")], "disagree"), ([A("h1"), A("h1", "disagree")], "disagree"), ([A("h1"), A("h1")], "agree")):
            with self.subTest(audits):
                self.assertEqual(states.review_of(row, audits), want)

    def test_a_correction_of_a_row_the_review_disagreed_with_counts_as_reviewed(self):
        row = P(3, 1, 2)
        for name, audits, want in (
            ("disagreed_with_one_of_them", [A("h1"), A("h2", "disagree")], "agree"),
            ("agreed_with_all_of_them", [A("h1"), A("h2")], None),  # 沒有人不同意過：這一筆是 AI 自己改的，照樣要複查
            ("none_of_them_reviewed", [], None),
            ("disagreed_with_a_row_it_does_not_correct", [A("h4", "disagree")], None),
            ("its_own_review_comes_first", [A("h2", "disagree"), A("h3", "disagree")], "disagree"),
            ("its_own_agreement", [A("h3")], "agree"),
        ):
            with self.subTest(name):
                self.assertEqual(states.review_of(row, audits), want)
                self.assertIs(states.looked_again(row, audits), name in ("disagreed_with_one_of_them", "its_own_review_comes_first"))

    def test_the_correction_has_to_be_written_after_the_disagreement_was_recorded(self):
        """更正的那一筆在第 3 分鐘寫入；它更正的第 1 筆被不同意的時間不同。之前就寫好的更正，AI 沒看過複查的意見。"""
        row = P(3, 1)
        for name, recorded, want in (
            ("long_before", AT(1, 30), "agree"),
            ("a_second_before", AT(2, 59), "agree"),
            ("the_same_second", AT(3), None),  # 這些是以前的紀錄，只有時間：同一秒的分不出先後，當成之前
            ("a_second_after", AT(3, 1), None),
            ("long_after", AT(9), None),
            ("the_day_before", "2026-12-28 23:59:59", "agree"),
            ("the_day_after", "2026-12-30 00:00:00", None),
        ):
            with self.subTest(name):
                audits = [A("h1", "disagree", recorded)]
                self.assertEqual((states.review_of(row, audits), states.looked_again(row, audits)), (want, want == "agree"))
        audits = [A("h1", "disagree", AT(9)), A("h1", "disagree", AT(2))]  # 不同意過兩次：有一次在這一筆之前就算
        self.assertEqual(states.review_of(row, audits), "agree")

    def test_the_number_kept_by_the_review_decides_not_the_clock(self):
        """複查記下了當時最後一筆的編號（last_seq）：編號比它大的才是之後寫的。時間是同一秒、比較早、比較晚都不影響。"""
        row = P(3, 1)
        for last_seq, want in ((1, "agree"), (2, "agree"), (3, None), (4, None)):
            for recorded in (AT(2), AT(3), AT(4)):
                with self.subTest(last_seq=last_seq, recorded=recorded):
                    audits = [A("h1", "disagree", recorded, last_seq)]
                    self.assertEqual((states.review_of(row, audits), states.looked_again(row, audits)), (want, want == "agree"))

    def test_an_agreement_recorded_earlier_is_not_a_disagreement(self):
        """只看不同意的那一次是什麼時候記下的：同一筆之前被同意過，不會讓後來的不同意變成「之前」。"""
        self.assertIsNone(states.review_of(P(3, 1), [A("h1", ts=AT(1, 30)), A("h1", "disagree", AT(3, 30))]))
        self.assertEqual(states.review_of(P(3, 1), [A("h1", "disagree", AT(1, 30)), A("h1", ts=AT(3, 30))]), "agree")

    def test_a_row_that_corrects_nothing_is_not_reviewed_by_other_rows(self):
        self.assertIsNone(states.review_of(R(2, "pass"), [A("h1", "disagree")]))

    def test_what_a_ruling_keeps_about_a_row(self):
        row = R(1, "answered", answer="是")
        self.assertEqual(states.as_ruled(row, [A("h1", "disagree")]), {"seq": 1, "valid": True, "verdict": "answered", "answer": "是", "disagreed": True})
        self.assertIs(states.as_ruled(row, [A("h1")])["disagreed"], False)
        self.assertIs(states.as_ruled(P(2, 1), [A("h1", "disagree")])["disagreed"], False)  # 更正它的那一筆不是「複查不同意」


# 要拿掉的程式：下注、注單、由程式判定、頁面擷取
REMOVED = {"bets", "bet_rules", "bet_checks", "bills", "judges", "judge_base", "judge_reports", "facts", "facts_status", "facts_report", "setting_rules",
           "page_capture", "clicks"}


class Imports(unittest.TestCase):
    def test_states_and_status_do_not_import_a_removed_program(self):
        for name, uses in (("states.py", set()), ("status.py", {"checks_validate", "settings", "states"})):  # uses：一定找得到的，確認真的有讀到匯入
            with self.subTest(name):
                nodes = list(ast.walk(ast.parse(read_text(os.path.join(CK, name)))))
                imported = {alias.name for node in nodes if isinstance(node, ast.Import) for alias in node.names}
                imported |= {node.module for node in nodes if isinstance(node, ast.ImportFrom)}
                self.assertEqual((imported & REMOVED, uses - imported), (set(), set()))

    def test_nothing_status_needs_loads_a_removed_program(self):
        """status.py 用到的每一支程式（它們再用到的也算）都不能載入要拿掉的：那些檔案搬走以後，status.py 要照樣能執行。"""
        code = "import json, sys, status; print(json.dumps(sorted(sys.modules)))"
        r = subprocess.run([sys.executable, "-B", "-c", code], cwd=CK, capture_output=True, text=True, encoding="utf-8")
        self.assertEqual(r.returncode, 0, r.stderr)
        loaded = set(json.loads(r.stdout))
        self.assertEqual((loaded & REMOVED, {"states", "settings", "checks_validate"} - loaded), (set(), set()))


MAIN = ("G1", "G2", "G3", "G4", "G5")


def changed_setting(n=1, restore=True, closed=False, left=None):
    """settings.read() 的一筆：改過的一筆後台設定。closed 是已經改回；left 是測試人員決定不改回時說的話；restore=False 是本來就不用改回的。"""
    done = closed or left is not None
    return {"id": f"T{n}", "setting": "S1", "page": "遊戲維護設定", "target": "9001/1", "cells": [{"name": "狀態", "from": "關", "to": "開"}],
            "shots": ["evidence/setting-before.png"], "note": "", "restore": restore, "opened_at": "2026-12-29 10:00:00",
            "closed_at": "2026-12-29 10:20:00" if done else None, "closing_shots": ["evidence/setting-after.png"] if closed else [],
            "closing_note": "" if done else None, "left": left}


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

    def lost(self, suffix, names, s=None, **over):
        """寫入以後截圖不見了的結果列：不算數。寫得不齊的在寫入時就被擋下，進不了紀錄，所以不算數的列用這個做。"""
        s = s or self.s
        known = {r["seq"] for r in jsonl(s, "checks.jsonl")}
        self.games(suffix, names, s, **over)
        self.delete_evidence(s, *({r["seq"] for r in jsonl(s, "checks.jsonl")} - known))

    def now(self, s=None, home=None, provider="甲", changed=()):
        """status.json 裡一間遊戲商的內容，在同一個行程裡算；changed 是 settings.py 記下的後台設定（CHANGED_SETTING 那樣的紀錄）。"""
        still_open = [record for record in changed if record["restore"] and record["closed_at"] is None]
        with env_home(home or self.home), mock.patch("settings.read", lambda session: list(changed)), mock.patch("settings.still_open", lambda session: still_open):
            return status.build(s or self.s)["providers"][provider]

    def test_untouched_session_is_incomplete_and_says_why(self):
        p = self.st()
        item = p["checklist"]["電子/測試內容/金額顯示#1"]
        self.assertEqual((p["completion"], item["state"], item["reason"]), ("incomplete", "not_tested", "other_site"))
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
        self.assertEqual((p["completion"], p["cases"]["case/1"]["state"], p["cases"]["case/1"]["reason"]), ("incomplete", "not_tested", "entry_changed"))
        self.assertEqual((p["cases"]["case/2"]["state"], p["checklist"][self.FIRST]["state"]), ("pass", "not_tested"))
        add_row(self, s, "case/1")
        self.assertEqual(self.st(s, home)["cases"]["case/1"]["state"], "unaudited")
        review_all(self, s)
        self.assertEqual(self.st(s, home)["completion"], "complete")

    def test_results_from_the_old_main_entrance_have_to_be_tested_again(self):
        """測到一半換了主要入口：從舊入口測的通過不能照樣算，原因說得出是換了入口；換回來以後，原本的又算數。"""
        s, home = self.full()
        moved = lambda providers: [{**p, "entrances": [{**each, "main": not each["main"]} for each in p["entrances"]]} for p in providers]
        self.assertEqual(self.st(s, home)["completion"], "complete")
        self.replan(s, home, providers=moved)
        p = self.st(s, home)
        self.assertEqual((p["completion"], {(case["state"], case["reason"]) for case in p["cases"].values()}), ("incomplete", {("not_tested", "entrance_changed")}))
        self.assertEqual({(name, found["reason"]) for name, found in p["checklist"][self.ANIM]["targets"].items()}, {(name, "entrance_changed") for name in MAIN})
        add_row(self, s, "case/1")
        review_all(self, s)
        self.assertEqual(self.st(s, home)["cases"]["case/1"]["state"], "pass")
        self.replan(s, home, providers=moved, entries=edit("遊戲動畫#1", expect="動畫順暢"))
        self.assertEqual(self.st(s, home)["checklist"][self.ANIM]["reason"], "entry_changed")  # 判斷方式也改過，就不只是入口的關係
        self.replan(s, home)
        self.assertEqual({case["state"] for case in self.st(s, home)["cases"].values()}, {"pass"})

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
            ("another_main_entrance", "case/1", "case/1", dict(entries=entrance), dict(entries=entrance, providers=turn), ("not_tested", "entrance_changed")),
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
        self.lost("遊戲動畫#1", ("G8",), s)  # does not count: nothing to list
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
        """事前確認說有這個功能，項目卻每一款都判定沒有：兩個說法互相矛盾，要測試人員確認。事前確認說沒有的，直接算。"""
        asked = ("pending_human", "precheck_says_exists")
        for answer, first, ruled in (("是", asked, asked), ("否", ("no_feature", "first_no_feature"), ("no_feature", "ruled"))):
            with self.subTest(answer):
                s, home = self.fresh(LOOK_ONLY, entries=edit("是否有大廳#1", governs=[self.ANIM]))
                item = lambda: (lambda x: (x["state"], x["reason"]))(self.st(s, home)["checklist"][self.ANIM])
                add_row(self, s, "是否有大廳#1", observed={"answer": answer})
                self.games("遊戲動畫#1", MAIN, s, **self.NF)
                review_all(self, s)
                self.assertEqual(item(), first)  # 第一次判定就直接算，不用先逐款裁決
                for g in MAIN:
                    self.rule(self.ANIM, "--game", g, "--verdict", "no_feature", s=s, home=home)
                self.assertEqual(item(), ruled)
                if answer == "是":
                    self.rule(self.ANIM, "--verdict", "no_feature", s=s, home=home)
                    self.assertEqual(item(), ("no_feature", "ruled"))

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

    def test_no_feature_is_asked_again_when_a_correction_makes_the_precheck_yes(self):
        """裁決整項沒有這個功能的時候，事前確認前後答案不同、還沒有定論；之後 AI 更正掉答「否」的那一筆，事前確認變成「是」：兩個說法不能都留著。

        當時那一筆「否」還算數，現在看起來卻像從來沒有過：不能因此以為裁決的時候事前確認就已經是「是」。
        """
        s, home = self.full(entries=edit("是否有大廳#1", governs=[self.ANIM]), skip=("是否有大廳#1", "遊戲動畫#1"))
        add_row(self, s, "是否有大廳#1", observed={"answer": "否"})
        add_row(self, s, "是否有大廳#1", observed={"answer": "是"})
        self.games("遊戲動畫#1", MAIN, s, **self.NF)
        review_all(self, s)
        item = lambda: (lambda x: (x["state"], x["reason"]))(self.st(s, home)["checklist"][self.ANIM])
        question = lambda: self.st(s, home)["prechecks"][self.PRE]
        self.assertEqual((question()["state"], question()["reason"]), ("pending_human", "answers_differ"))
        rule = lambda: self.rule(self.ANIM, "--verdict", "no_feature", s=s, home=home)
        rule()
        self.assertEqual(item(), ("no_feature", "ruled"))
        said_no = question()["targets"]["-"]["rows"][0]
        self.assertEqual(add_row(self, s, "是否有大廳#1", observed={"answer": "是"}, corrects=[said_no], note="第一筆看的是別間遊戲商的大廳").returncode, 0)
        review_all(self, s)
        self.assertEqual((question()["state"], question()["answer"]), ("answered", "是"))
        self.assertEqual(item(), ("pending_human", "precheck_says_exists"))
        rule()  # 知道事前確認說有，還是決定沒有：更正在這個裁決以前，不用再問
        self.assertEqual((item(), self.st(s, home)["completion"]), (("no_feature", "ruled"), "complete"))

    def test_a_review_in_the_same_second_as_the_ruling_is_ordered_by_the_number(self):
        """事前確認的「是」要複查過才算。跟裁決整項沒有這個功能在同一秒記下的複查，要分得出先後：

        裁決以後才記下的，事前確認是那時候才變成「是」，要再問一次；裁決以前就記下的，測試人員已經知道，不用再問。
        """
        for name, last, want in (("the_review_came_later", "review", ("pending_human", "precheck_says_exists")), ("the_ruling_came_later", "ruling", ("no_feature", "ruled"))):
            with self.subTest(name):
                s, home = self.full(entries=edit("是否有大廳#1", governs=[self.ANIM]), skip=("是否有大廳#1", "遊戲動畫#1"))
                self.games("遊戲動畫#1", MAIN, s, **self.NF)
                review_all(self, s)
                self.assertEqual(add_row(self, s, "是否有大廳#1", observed={"answer": "是"}).returncode, 0)
                review = lambda: self.assertEqual(review_all(self, s), 1)
                ruling = lambda: self.assertEqual(call("checks_append.py", "ruling", "--session", s, "--item", self.ANIM, "--provider", "甲", "--verdict", "no_feature",
                                                       stdin="照測試人員說的", home=home).returncode, 0)
                with frozen_clock():
                    for step in (ruling, review) if last == "review" else (review, ruling):
                        step()
                times = [jsonl(s, log)[-1]["ts"] for log in ("audit.jsonl", "checks.jsonl")]
                self.assertEqual(times[0], times[1])  # 樣本真的是同一秒
                found = self.st(s, home)
                self.assertEqual((found["prechecks"][self.PRE]["answer"], found["checklist"][self.ANIM]["state"], found["checklist"][self.ANIM]["reason"]), ("是", *want))

    def test_a_precheck_that_says_it_exists_only_matters_when_nothing_was_found(self):
        s, home = self.full(entries=edit("是否有大廳#1", governs=[self.ANIM]))
        p = self.st(s, home)
        self.assertEqual((p["prechecks"][self.PRE]["answer"], p["checklist"][self.ANIM]["state"]), ("是", "pass"))

    def test_remembered_no_feature_is_per_provider_and_site(self):
        """測試人員說過「記住」的，下次同一站、同一間遊戲商不再列成第一次判定；別間遊戲商、別的站照樣列。"""
        found = lambda s, provider="甲": (lambda x: (x["state"], x["reason"]))(self.st(s, home, provider)["checklist"][self.NAME])
        s, home = self.fresh()
        add_row(self, s, "廠商名稱#1", **self.NF)
        review_all(self, s)
        self.assertEqual(found(s), ("no_feature", "first_no_feature"))
        self.rule(self.NAME, "--verdict", "no_feature", "--remember", s=s, home=home)
        self.assertEqual(found(s), ("no_feature", "ruled"))
        for name, kw, want in (
            ("same", {}, None),
            ("other_provider", dict(provider="乙"), "first_no_feature"),
            ("other_site", dict(env_text=GOOD_ENV.replace("示範站", "另一站")), "first_no_feature"),
        ):
            with self.subTest(name):
                s2, _ = self.fresh(kw, home=home)
                add_row(self, s2, "廠商名稱#1", **self.NF)
                review_all(self, s2)
                self.assertEqual(found(s2, kw.get("provider", "甲")), ("no_feature", want))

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
        for found, want in (([], "incomplete"), (["pass"], "complete"), (["pass", "excluded"], "complete_with_exclusions")):
            with self.subTest(found):
                self.assertEqual(status.ProviderStatus.completion(found, self.NOTHING_LEFT), want)

    NOTHING_LEFT = {"bad_lines": 0, "approval": [], "failed_unfinished": 0, "to_redo": 0, "settings_open": []}

    def test_each_thing_left_alone_keeps_it_incomplete(self):
        """每一項都有結果時，剩下這幾種的任何一種就不算完成；只是補登、被拒絕過的紀錄不擋。"""
        done = ["pass", "no_feature", "cannot_test", "answered", "fail"]
        self.assertEqual(status.ProviderStatus.completion(done, self.NOTHING_LEFT), "complete")
        for key, value in (("bad_lines", 1), ("approval", ["plan_changed"]), ("failed_unfinished", 1), ("to_redo", 1), ("settings_open", ["T1"])):
            with self.subTest(key):
                self.assertEqual(status.ProviderStatus.completion(done, {**self.NOTHING_LEFT, key: value}), "incomplete")
        for state in status.OPEN:
            with self.subTest(state):
                self.assertEqual(status.ProviderStatus.completion([*done, state], self.NOTHING_LEFT), "incomplete")
        self.assertEqual(status.ProviderStatus.completion(done, {**self.NOTHING_LEFT, "late_writes": 3, "rejected_rows": 2}), "complete")

    def test_complete(self):
        p = self.st(*self.full())
        self.assertEqual((p["completion"], p["counts"]), ("complete", {"checklist": {"pass": 4}, "cases": {"pass": 2}, "prechecks": {"answered": 1}}))

    def test_usually_nothing_waits_for_a_review(self):
        """工具平常不複查：測完就是完成。未通過一樣要看到兩次。"""
        s, home = self.fresh({**LOOK_ONLY, "review": False})
        fill_all(self, s)
        p = self.st(s, home)
        self.assertEqual((p["completion"], p["reasons"]["unaudited"], p["can_do"]), ("complete", 0, 0))
        self.assertFalse(os.path.exists(os.path.join(s, "audit.jsonl")))
        s, home = self.fresh({**LOOK_ONLY, "review": False})
        for reason, state in (("fail_not_reproduced", "not_tested"), (None, "fail")):
            add_row(self, s, "case/1", verdict="fail")
            case = self.st(s, home)["cases"]["case/1"]
            self.assertEqual((case["state"], case["reason"]), (state, reason))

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
        """通過之後又測了一次，但那一筆的截圖不見了：那一次看到什麼沒有人能確認，不能照先前的通過算完成。"""
        s, home = self.full()
        self.lost("遊戲動畫#1", ("G1",), s)
        p = self.st(s, home)
        self.assertEqual((p["completion"], p["checklist"][self.ANIM]["state"], p["reasons"]["to_redo"], p["can_do"]), ("incomplete", "pass", 1, 1))
        for _ in range(2):
            self.games("遊戲動畫#1", ("G1",), s, verdict="fail")
        review_all(self, s)
        p = self.st(s, home)
        self.assertEqual((p["completion"], p["checklist"][self.ANIM]["state"], p["reasons"]["to_redo"]), ("complete", "fail", 0))

    def test_a_rejected_result_of_one_provider_does_not_hold_up_the_other(self):
        s, home = self.fresh({**LOOK_ONLY, "providers": [("甲", "電子"), ("乙", "電子")]})
        fill_all(self, s)
        review_all(self, s)
        self.lost("遊戲動畫#1", ("G1",), s, provider="甲")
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
        new = last_json(run("session_init.py", "--env", write_env(self, GOOD_ENV), "--mode", "regression", "--book", GOOD_BOOK, "--images", "none", "--root", root))[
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

    def test_items_the_plan_does_not_test(self):
        """要在別的站測的另外開一次測，不影響這一次；沒有測法的，永遠不算完成。兩種在這裡都沒有事可以再做。"""
        no_method = {"source": "supplement", "text": ""}
        for reason, over, completion, not_tested in (("other_site", {}, "complete", 0), ("no_method", {"method": no_method}, "incomplete", 1)):
            with self.subTest(reason):
                p = self.st(*self.full(entries=edit("遊戲動畫#1", will_test=False, skip_reason=reason, **over)))
                self.assertEqual((p["checklist"][self.ANIM]["reason"], p["completion"], p["reasons"]["not_tested"], p["can_do"]), (reason, completion, not_tested, 0))

    def test_what_can_still_be_done(self):
        """還沒測完的數得出還有幾項可以做。"""
        can_do = lambda: self.sessions()[0]["can_do"]
        self.assertEqual(can_do(), {"甲": 7})  # 全檢表 4、case 2、事前確認 1；金額顯示與 case 3 要在別的站測
        fill_all(self, self.s)
        self.assertEqual(can_do(), {"甲": 7})  # 每一項都等複查：算數的結果都要複查，沒有由程式判定的
        review_all(self, self.s)
        self.assertEqual((can_do(), self.sessions()[0]["completion"]), ({"甲": 0}, {"甲": "complete"}))
        for _ in range(2):
            self.games("遊戲動畫#1", ("G1",), verdict="fail")
        self.games("遊戲動畫#1", ("G2",), verdict="fail")
        review_all(self, self.s)
        self.assertEqual(can_do(), {"甲": 1})  # G2 只未通過一次
        self.cli("skip", "--item", self.ANIM, stdin="這次不用測")
        self.assertEqual(can_do(), {"甲": 0})
        self.lost("case/2", ("G1",))
        self.assertEqual(can_do(), {"甲": 1})  # 這一筆要重測

    # ---- 複查看到的不同、更正 ----

    def test_what_the_review_saw_differently_is_corrected_from_the_screenshots(self):
        """複查看到的不同：算沒測，但不用重測（不在 to_test），列在 to_correct。AI 重看截圖、用 corrects 再寫一筆就算數，不用再複查，也不問測試人員。"""
        s, home = self.full(skip=("case/1",))
        add_row(self, s, "case/1")
        review_all(self, s, real="fail")  # 複查代理從截圖讀出來的是未通過
        p = self.st(s, home)
        case = p["cases"]["case/1"]
        self.assertEqual((case["state"], case["reason"], case["unfinished"], case["to_test"], case["to_correct"]),
                         ("not_tested", "auditor_disagrees", ["-"], [], ["-"]))
        self.assertEqual((p["completion"], p["can_do"], p["reasons"]["not_tested"], p["reasons"]["pending_human"]), ("incomplete", 2, 2, 0))  # case/1 與由它判定的廠商入口圖
        wrong, = case["targets"]["-"]["rows"]
        r = add_row(self, s, "case/1", corrects=[wrong], note="重看截圖：入口圖有顯示，複查看的是旁邊另一間的入口")
        self.assertEqual(r.returncode, 0, r.stderr)
        p = self.st(s, home)
        case = p["cases"]["case/1"]
        self.assertEqual((case["state"], case["reason"], case["unfinished"], case["to_correct"], len(case["targets"]["-"]["rows"])), ("pass", None, [], [], 2))
        self.assertEqual((p["completion"], p["can_do"], p["reasons"]["rejected_rows"], p["reasons"]["to_redo"]), ("complete", 0, 0, 0))
        self.assertIsNone(last_json(call("audit.py", "prepare", "--session", s))["package"])  # 複查那邊也不會再拿這一筆去複查

    def disagree_with(self, s, package):
        """複查代理把第 package 包裡真的項目都判讀成未通過（混入的空白圖有抓出來），比對以後回傳不同意幾筆。"""
        folder, key = os.path.join(s, "audit", f"package-{package}"), load(s, "audit", f".key-{package}.json")
        readings = [{"audit_id": entry["audit_id"], "reading": "fail" if entry["audit_id"] in key["real"] else "cannot_judge", "seen": "看到…", "reason": ""}
                    for entry in load(folder, "package.json")["entries"]]
        write_json(os.path.join(folder, "readings.json"), readings)
        return last_json(call("audit.py", "compare", "--session", s, "--package", str(package)))["disagree"]

    def test_a_correction_written_before_the_review_was_compared_is_reviewed(self):
        """複查包做好以後、比對以前，AI 自己先更正了那一筆；比對記下原本那一筆不同意。更正的那一筆沒看過複查的意見：待複查，不能直接算通過。"""
        s, home = self.full(skip=("case/1",))
        first = last_json(add_row(self, s, "case/1"))["seq"]
        package = last_json(call("audit.py", "prepare", "--session", s))["package"]
        with clock(-60):  # 更正是一分鐘以前寫的，比對是現在
            self.assertEqual(add_row(self, s, "case/1", corrects=[first], note="自己發現寫得不清楚，重寫").returncode, 0)
        self.assertEqual(self.disagree_with(s, package), 1)
        p = self.st(s, home)
        case = p["cases"]["case/1"]
        self.assertEqual((case["state"], case["reason"], case["to_test"], case["to_correct"], p["completion"]), ("unaudited", None, [], [], "incomplete"))
        self.assertEqual(review_all(self, s), 1)  # 照常送去複查；複查同意以後才算
        self.assertEqual((self.st(s, home)["cases"]["case/1"]["state"], self.st(s, home)["completion"]), ("pass", "complete"))

    def test_a_row_the_review_disagreed_with_cannot_be_named_by_one_row_after_another(self):
        """複查不同意過的那一筆，只有第一筆更正它的不用複查；再寫一筆引用它的寫不進去，更正「更正它的那一筆」要照常複查。"""
        s, home = self.full(skip=("case/1",))
        wrong = last_json(add_row(self, s, "case/1"))["seq"]
        review_all(self, s, real="fail")
        case = lambda: (lambda found: (found["state"], found["reason"]))(self.st(s, home)["cases"]["case/1"])
        second = last_json(add_row(self, s, "case/1", corrects=[wrong], note="重看截圖：入口圖有顯示"))["seq"]
        self.assertEqual(case(), ("pass", None))
        r = add_row(self, s, "case/1", corrects=[wrong], note="再引用一次")
        self.assertEqual(r.returncode, 2)
        self.assertIn(f"第 {wrong} 筆已經被第 {second} 筆更正過", last_json(r)["problems"][0])
        self.assertEqual(case(), ("pass", None))
        third = last_json(add_row(self, s, "case/1", corrects=[second], note="看了什麼寫得不清楚，重寫"))["seq"]
        self.assertEqual(case(), ("unaudited", None))  # 沒有人不同意過第二筆：更正它的這一筆是 AI 自己改的，要複查
        reviewed = len(jsonl(s, "audit.jsonl"))
        self.assertEqual(review_all(self, s), 1)
        self.assertEqual([line["seq"] for line in jsonl(s, "audit.jsonl")[reviewed:]], [third])
        self.assertEqual((case(), self.st(s, home)["completion"]), (("pass", None), "complete"))

    def test_a_correction_nobody_disagreed_with_is_reviewed_like_any_result(self):
        """沒有人不同意過的結果，AI 自己改寫：那一筆照樣要複查，不能靠更正跳過複查。"""
        s, home = self.full()
        case = lambda: self.st(s, home)["cases"]["case/1"]
        first, = case()["targets"]["-"]["rows"]
        self.assertEqual(add_row(self, s, "case/1", corrects=[first], note="看了什麼寫得不清楚，重寫").returncode, 0)
        found = case()
        self.assertEqual((found["state"], found["to_test"], found["to_correct"], found["targets"]["-"]["rows"][0]), ("unaudited", [], [], first))
        review_all(self, s)
        self.assertEqual((case()["state"], self.st(s, home)["completion"]), ("pass", "complete"))

    def test_games_to_correct_are_not_games_to_test(self):
        s, home = self.full(skip=("遊戲動畫#1",))
        self.games("遊戲動畫#1", MAIN[:2], s)
        review_all(self, s, real="fail")
        anim = self.st(s, home)["checklist"][self.ANIM]
        self.assertEqual((anim["state"], anim["reason"], anim["unfinished"], anim["to_test"], anim["to_correct"]),
                         ("not_tested", "auditor_disagrees", list(MAIN), list(MAIN[2:]), list(MAIN[:2])))

    def test_a_corrected_failure_is_no_longer_a_failure(self):
        """寫錯的未通過用 corrects 更正以後不再算：不是「未通過只出現一次」「先未通過後通過」，也不列在被拒絕的紀錄。沒有更正就照舊問測試人員。"""
        s, home = self.full(skip=("case/1",))
        add_row(self, s, "case/1", verdict="fail")

        def case():
            p = self.st(s, home)
            return p["cases"]["case/1"]["state"], p["cases"]["case/1"]["reason"], p["reasons"]["rejected_rows"], p["reasons"]["to_redo"]

        self.assertEqual(case(), ("not_tested", "fail_not_reproduced", 0, 0))
        wrong, = self.st(s, home)["cases"]["case/1"]["targets"]["-"]["rows"]
        add_row(self, s, "case/1")
        self.assertEqual(case(), ("pending_human", "fail_then_pass", 0, 0))
        self.assertEqual(add_row(self, s, "case/1", corrects=[wrong], note="第一筆看的是別間的入口").returncode, 0)
        review_all(self, s)
        self.assertEqual((case(), self.st(s, home)["completion"]), (("pass", None, 0, 0), "complete"))

    # ---- 第一次判定無此功能 ----

    def test_a_first_no_feature_is_a_result_and_does_not_wait_for_the_tester(self):
        s, home = self.full(skip=("廠商名稱#1",))
        add_row(self, s, "廠商名稱#1", **self.NF)
        self.assertEqual(self.st(s, home)["checklist"][self.NAME]["state"], "unaudited")  # 一樣要先複查
        review_all(self, s)
        p = self.st(s, home)
        name = p["checklist"][self.NAME]
        self.assertEqual((name["state"], name["reason"], name["unfinished"]), ("no_feature", "first_no_feature", []))
        self.assertEqual((p["completion"], p["can_do"], p["reasons"]["pending_human"], p["counts"]["checklist"]), ("complete", 0, 0, {"pass": 3, "no_feature": 1}))

    # ---- 後台設定、下注 ----

    def test_a_setting_not_changed_back_keeps_it_incomplete(self):
        """後台設定改了還沒改回：不算完成，多一件事可以做。改回了、本來就不用改回、測試人員決定不改回的，都不擋。"""
        s, home = self.full()
        for name, changed, still_open in (
            ("nothing_changed", [], []),
            ("not_changed_back", [changed_setting()], ["T1"]),
            ("changed_back", [changed_setting(closed=True)], []),
            ("not_to_change_back", [changed_setting(restore=False)], []),
            ("tester_leaves_it", [changed_setting(left="這一筆先留著，不用改回")], []),
            ("one_of_two", [changed_setting(1, closed=True), changed_setting(2)], ["T2"]),
        ):
            with self.subTest(name):
                p = self.now(s, home, changed=changed)
                self.assertEqual((p["settings"], p["reasons"]["settings_open"]), ({"changed": len(changed), "open": still_open}, still_open))
                self.assertEqual((p["completion"], p["can_do"]), ("incomplete", 1) if still_open else ("complete", 0))

    def test_a_setting_recorded_by_settings_py_shows_until_it_is_changed_back(self):
        """用 settings.py 真的記一筆（不是假的紀錄）：記下以後是未完成，改回以後才算完成。"""
        s, home = self.full(settings=[setting()])
        site, request = load(s, "config.json")["site"], os.path.join(temp_dir(self), "setting.json")
        write_json(request, {"setting": "S1", "page": "遊戲維護設定", "target": "9001/1", "cells": [{"name": "狀態", "from": "關", "to": "開"}],
                             "shots": [evidence(s)]})
        r = call("settings.py", "open", "--session", s, "--front-host", site["front_host"], "--admin-host", site["admin_host"], "--file", request, home=home)
        self.assertEqual((r.returncode, last_json(r)["id"]), (0, "T1"), r.stderr)
        p = self.st(s, home)
        self.assertEqual((p["settings"], p["reasons"]["settings_open"], p["completion"], p["can_do"]), ({"changed": 1, "open": ["T1"]}, ["T1"], "incomplete", 1))
        with env_home(home):
            data = status.Data(s)  # 報告用的是同一份：每一筆的內容，與其中還沒改回的
        self.assertEqual([(each["id"], each["page"], each["cells"][0]["to"]) for each in data.settings], [("T1", "遊戲維護設定", "開")])
        self.assertEqual(([each["id"] for each in data.settings_open], hasattr(data, "facts")), (["T1"], False))
        r = call("settings.py", "close", "--session", s, "--id", "T1", "--shot", evidence(s), home=home)
        self.assertEqual(r.returncode, 0, r.stderr)
        p = self.st(s, home)
        self.assertEqual((p["settings"], p["reasons"]["settings_open"], p["completion"], p["can_do"]), ({"changed": 1, "open": []}, [], "complete", 0))

    def test_settings_are_listed_for_every_provider(self):
        """設定不分遊戲商：同一個站點、同一個會員，沒改回的每一間都列，每一間都多一件事。"""
        s, home = self.fresh(dict(LOOK_ONLY, providers=[("甲", "電子"), ("乙", "電子")]))
        fill_all(self, s, providers=("甲",))
        review_all(self, s)
        before = [self.now(s, home, name) for name in ("甲", "乙")]
        after = [self.now(s, home, name, changed=[changed_setting()]) for name in ("甲", "乙")]
        self.assertEqual([p["settings"] for p in after], [{"changed": 1, "open": ["T1"]}] * 2)
        self.assertEqual([(p["completion"], p["can_do"]) for p in before], [("complete", 0), ("incomplete", 7)])
        self.assertEqual([(p["completion"], p["can_do"]) for p in after], [("incomplete", 1), ("incomplete", 8)])

    def test_a_setting_not_changed_back_does_not_stop_the_program(self):
        """只是顯示未完成：status.py 照樣成功、照樣寫 status.json。"""
        s, home = self.full()
        with mock.patch("settings.read", lambda session: [changed_setting()]), mock.patch("settings.still_open", lambda session: [changed_setting()]):
            r = call("status.py", "--session", s, home=home)
        self.assertEqual((r.returncode, last_json(r)["providers"]["甲"]["completion"]), (0, "incomplete"), r.stderr)
        self.assertEqual(load(s, "status.json")["providers"]["甲"]["settings"], {"changed": 1, "open": ["T1"]})

    def test_an_item_that_needs_bets_is_what_its_rows_say(self):
        """要下注的項目也只看結果列：AI 寫通過、複查同意就是通過。程式不找下注紀錄與注單，也沒有「還沒下完」「注單沒讀」這些原因。"""
        s, home = self.full(entries=edit("廠商名稱#1", kind="money", needs=["look", "bet"]))
        p = self.st(s, home)
        self.assertEqual((p["checklist"][self.NAME]["state"], p["completion"], p["can_do"]), ("pass", "complete", 0))
        for name in ("bets.jsonl", "movements.jsonl", "bills.jsonl"):  # 以前的下注、注單紀錄檔：現在不讀，裡面有讀不出來的行也不影響
            append_text(os.path.join(s, name), '{"type":')
        p = self.st(s, home)
        self.assertEqual((p["completion"], p["reasons"]["bad_lines"]), ("complete", 0))

    def test_what_status_json_has_for_a_provider(self):
        p = self.st(*self.full())
        self.assertEqual(sorted(p), sorted(["type", "completion", "can_do", "reasons", "counts", "checklist", "cases", "prechecks", "settings", "other_games",
                                            "other_entrances", "sampled"]))
        self.assertEqual(sorted(p["reasons"]), sorted([*status.OPEN, "failed_unfinished", "rejected_rows", "to_redo", "late_writes", "bad_lines", "approval",
                                                       "settings_open"]))
        self.assertEqual(p["settings"], {"changed": 0, "open": []})
        item = ["state", "reason", "targets", "unfinished", "to_test", "to_correct"]
        self.assertEqual([sorted(next(iter(p[section].values()))) for section in ("checklist", "cases", "prechecks")],
                         [sorted([*item, "parts"]), sorted(item), sorted([*item, "answer"])])
        self.assertEqual({key for section in ("checklist", "cases", "prechecks") for found in p[section].values() for target in found["targets"].values()
                          for key in target}, {"state", "reason", "rows"})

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
