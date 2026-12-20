# -*- coding: utf-8 -*-
"""scripts/batch/make_batch.py、append_batch.py 測試。

全為合成資料，不含任何站台／供應商細節。每個行為各有必綠與必紅樣本：
- 證據欄：有 true 維持 PASS（必綠）／皆非 true 降級（必紅）
- idx＝既有最大＋1（不是行數＋1）、缺 list_idx 報錯且不寫任何東西、未知狀態保留
- 重跑篩選：逐 status 斷言歸屬（白名單是正面列舉）
- 晚入帳：win 觀測／win null／無差額／跨批邊界／被降級的款不參與
- run-meta：建立、版本不符報錯（含缺欄）、舊資料沒有 run-meta 時拒絕
- append 產出必須通過驗證器（new profile，0 錯誤）
"""
import json
import os
import subprocess
import sys
import tempfile
import unittest

ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), ".."))
APPEND = os.path.join(ROOT, "scripts", "batch", "append_batch.py")
MAKE = os.path.join(ROOT, "scripts", "batch", "make_batch.py")
VALIDATOR = os.path.join(ROOT, "scripts", "validate_games_jsonl.py")
sys.path.insert(0, os.path.join(ROOT, ".claude", "skills", "qa-report"))
import report_common as rc  # noqa: E402


def run(script, *args, stdin=None):
    return subprocess.run([sys.executable, script, *args], capture_output=True, text=True, input=stdin)


def res(list_idx, status="PASS", **kw):
    """runner 回傳的一款結果（合成）。預設：注額 10、扣款觀測到、輸局。"""
    r = {"list_idx": list_idx, "code": f"C{list_idx}", "list_name": f"Game{list_idx}", "status": status,
         "before_bal": 1000.0 - 10 * list_idx, "after_bal": 990.0 - 10 * list_idx, "bet": 10.0, "win": 0.0,
         "bet_debited": True, "bet_record_seen": None, "spin_time": f"2026-01-01 00:00:{list_idx:02d}"}
    r.update(kw)
    for k in [k for k, v in r.items() if v is _DROP]:
        del r[k]
    return r


_DROP = object()


class Dir:
    def __init__(self, rows=None, meta=None, raw_results=None):
        self.tmp = tempfile.TemporaryDirectory()
        self.rd = self.tmp.name
        self.games = os.path.join(self.rd, "games.jsonl")
        self.meta = os.path.join(self.rd, "run-meta.json")
        if rows is not None:
            with open(self.games, "w", encoding="utf-8") as f:
                for r in rows:
                    f.write(json.dumps(r) + "\n")
        if raw_results is not None:
            with open(self.games, "w", encoding="utf-8") as f:
                f.write(raw_results)
        if meta is not None:
            with open(self.meta, "w", encoding="utf-8") as f:
                f.write(meta if isinstance(meta, str) else json.dumps(meta))

    def batch_file(self, data, double_encode=False):
        p = os.path.join(self.rd, "batch-in.json")
        with open(p, "w", encoding="utf-8") as f:
            text = json.dumps(data)
            f.write(json.dumps(text) if double_encode else text)
        return p

    def append(self, data, *extra, **kw):
        return run(APPEND, "--report-dir", self.rd, *extra, self.batch_file(data, **kw))

    def rows(self):
        with open(self.games, encoding="utf-8") as f:
            return [json.loads(x) for x in f if x.strip()]

    def read_meta(self):
        with open(self.meta, encoding="utf-8") as f:
            return json.load(f)

    def snapshot(self):
        return {n: open(os.path.join(self.rd, n), "rb").read() for n in sorted(os.listdir(self.rd))
                if n != "batch-in.json"}

    def validate(self):
        r = run(VALIDATOR, self.rd, "--json")
        return r.returncode, json.loads(r.stdout)

    def close(self):
        self.tmp.cleanup()


class Base(unittest.TestCase):
    def mk(self, **kw):
        d = Dir(**kw)
        self.addCleanup(d.close)
        return d


class EvidenceColumns(Base):
    def test_green_debited_true_stays_pass(self):
        d = self.mk(meta={"schema_version": 2})
        r = d.append([res(1, bet_debited=True, bet_record_seen=None)])
        self.assertEqual(r.returncode, 0, r.stderr)
        row = d.rows()[0]
        self.assertEqual((row["status"], row["bet_debited"], row["bet_record_seen"]), ("PASS", True, None))
        self.assertNotIn("降級", r.stdout)

    def test_green_record_seen_true_stays_pass(self):
        d = self.mk(meta={"schema_version": 2})
        d.append([res(1, bet_debited=None, bet_record_seen=True)])
        self.assertEqual(d.rows()[0]["status"], "PASS")

    def test_red_neither_true_is_downgraded_loudly(self):
        for deb, rec in ((None, None), (False, False), (False, None), (None, False)):
            with self.subTest(debited=deb, record=rec):
                d = self.mk(meta={"schema_version": 2})
                r = d.append([res(1, bet_debited=deb, bet_record_seen=rec), res(2)])
                self.assertEqual(r.returncode, 0, r.stderr)
                rows = d.rows()
                self.assertEqual(rows[0]["status"], "BET_UNCONFIRMED")
                self.assertEqual(rows[1]["status"], "PASS")
                self.assertIn("降級 1 款", r.stdout)
                self.assertIn("[1]", r.stdout)
                self.assertIn("append 降級", rows[0]["note"])
                self.assertIsNone(rows[0]["rounds"])

    def test_evidence_columns_written_as_null_when_runner_omits_them(self):
        d = self.mk(meta={"schema_version": 2})
        r = d.append([res(1, bet_debited=_DROP, bet_record_seen=_DROP)])
        self.assertEqual(r.returncode, 0, r.stderr)
        row = d.rows()[0]
        self.assertIn("bet_debited", row)
        self.assertIn("bet_record_seen", row)
        self.assertIsNone(row["bet_debited"])
        self.assertEqual(row["status"], "BET_UNCONFIRMED")      # 缺證據 → 降級，不是靜默通過

    def test_evidence_is_never_inferred_from_betid(self):
        d = self.mk(meta={"schema_version": 2})
        d.append([res(1, bet_debited=None, bet_record_seen=None, betid=["5001"])])
        row = d.rows()[0]
        self.assertIsNone(row["bet_record_seen"])
        self.assertEqual(row["status"], "BET_UNCONFIRMED")

    def test_non_boolean_evidence_is_rejected(self):
        d = self.mk(meta={"schema_version": 2})
        r = d.append([res(1, bet_debited="true")])
        self.assertEqual(r.returncode, 2)
        self.assertFalse(os.path.exists(d.games))

    def test_other_passing_status_without_evidence_warns_but_is_not_rewritten(self):
        d = self.mk(meta={"schema_version": 2})
        r = d.append([res(1, status="PASS_PENDING_BO", bet_debited=None, bet_record_seen=None)])
        self.assertEqual(d.rows()[0]["status"], "PASS_PENDING_BO")
        self.assertIn("只降級 PASS", r.stdout)


class IdxAndShape(Base):
    def test_idx_is_max_plus_one_not_row_count(self):
        existing = [{"idx": 1, "list_idx": 1}, {"idx": 2, "list_idx": 2}, {"idx": 7, "list_idx": 3}]
        d = self.mk(rows=[dict(r, status="LOAD_FAIL", name="x", rounds=0, before_bal=None, after_bal=None,
                               bet=None, win=None, delta=None) for r in existing], meta={"schema_version": 2})
        d.append([res(4), res(5)])
        self.assertEqual([r["idx"] for r in d.rows()][-2:], [8, 9])
        self.assertEqual(d.rows()[-1]["id"], "g009")

    def test_idx_starts_at_one_on_empty(self):
        d = self.mk()
        d.append([res(4)])
        self.assertEqual(d.rows()[0]["idx"], 1)

    def test_missing_list_idx_is_an_error_and_writes_nothing(self):
        d = self.mk(rows=[], meta={"schema_version": 2})
        before = d.snapshot()
        bad = res(2)
        del bad["list_idx"]
        r = d.append([res(1), bad])
        self.assertEqual(r.returncode, 2)
        self.assertIn("list_idx", r.stderr)
        self.assertEqual(d.snapshot(), before)           # 第一款也不能寫進去（先驗後寫）

    def test_idx_is_not_confused_with_list_idx(self):
        d = self.mk(meta={"schema_version": 2})
        r = res(5)
        r["idx"] = 999                                     # runner 的 idx 是它自己的欄，不是執行序
        d.append([r])
        row = d.rows()[0]
        self.assertEqual((row["idx"], row["list_idx"]), (1, 5))

    def test_unknown_status_is_kept_and_warned(self):
        d = self.mk(meta={"schema_version": 2})
        r = d.append([res(1, status="SOMETHING_NEW", bet_debited=None)])
        self.assertEqual(d.rows()[0]["status"], "SOMETHING_NEW")
        self.assertEqual(rc.classify_status("SOMETHING_NEW"), rc.UNKNOWN)
        self.assertIn("未知 status", r.stdout)

    def test_known_blocked_style_statuses_are_not_squashed(self):
        d = self.mk(meta={"schema_version": 2})
        d.append([res(1, status="LOAD_FAIL", before_bal=None, after_bal=None, bet=None, win=None,
                      bet_debited=None, bet_record_seen=None),
                  res(2, status="BET_NOT_PLACED", bet_debited=False, bet_record_seen=False,
                      before_bal=1000.0, after_bal=1000.0, win=None)])
        self.assertEqual([r["status"] for r in d.rows()], ["LOAD_FAIL", "BET_NOT_PLACED"])

    def test_pass_note_does_not_assume_betid(self):
        d = self.mk(meta={"schema_version": 2})
        for n, bid in enumerate((_DROP, None, []), 1):
            r = d.append([res(n, betid=bid)])          # 同款同 spin_time 重複 append 會被擋（建議 10），故每次換款
            self.assertEqual(r.returncode, 0, (bid, r.stderr))
        self.assertTrue(all("注單" not in x["note"] for x in d.rows()))
        d.append([res(4, betid=["5001", "5002"])])
        self.assertIn("5001", d.rows()[-1]["note"])

    def test_runner_note_is_kept(self):
        d = self.mk(meta={"schema_version": 2})
        d.append([res(1, note="自己的說明")])
        self.assertEqual(d.rows()[0]["note"], "自己的說明")

    def test_double_encoded_json_and_error_object(self):
        d = self.mk(meta={"schema_version": 2})
        self.assertEqual(d.append([res(1)], double_encode=True).returncode, 0)
        r = d.append({"fatal": "boom"})
        self.assertEqual(r.returncode, 2)
        self.assertEqual(len(d.rows()), 1)

    def test_currency_strings_parse_and_empty_string_is_null_not_zero(self):
        d = self.mk(meta={"schema_version": 2})
        d.append([res(1, before_bal="NT$1,000.00", after_bal="NT$990.00", bet="NT$10.00", win="")])
        row = d.rows()[0]
        self.assertEqual((row["before_bal"], row["after_bal"], row["bet"]), (1000.0, 990.0, 10.0))
        self.assertIsNone(row["win"])
        self.assertEqual(row["est_win"], 0.0)
        r = d.append([res(2, bet="abc")])
        self.assertEqual(r.returncode, 2)

    def test_optional_gid_and_game_type_are_parameters_not_constants(self):
        d = self.mk(meta={"schema_version": 2})
        d.append([res(1)])
        self.assertNotIn("gid", d.rows()[0])
        self.assertNotIn("game_type", d.rows()[0])
        d.append([res(2)], "--gid-prefix", "v/", "--game-type", "slot")
        self.assertEqual(d.rows()[1]["gid"], "v/C2")
        self.assertEqual(d.rows()[1]["game_type"], "slot")

    def test_bad_lines_in_results_refuse_to_append(self):
        d = self.mk(raw_results='{"idx":1}\nnot json\n', meta={"schema_version": 2})
        before = d.snapshot()
        r = d.append([res(1)])
        self.assertEqual(r.returncode, 2)
        self.assertEqual(d.snapshot(), before)


class WinColumns(Base):
    def test_observed_win_is_kept_and_est_win_null(self):
        d = self.mk(meta={"schema_version": 2})
        d.append([res(1, win=25.0, after_bal=1005.0 - 10 - 0, before_bal=990.0)])
        row = d.rows()[0]
        self.assertEqual(row["win"], 25.0)
        self.assertIsNone(row["est_win"])
        self.assertIs(row["win_equals_bet"], False)

    def test_win_equals_bet_flag(self):
        d = self.mk(meta={"schema_version": 2})
        d.append([res(1, win=10.0, before_bal=990.0, after_bal=990.0)])
        row = d.rows()[0]
        self.assertIs(row["win_equals_bet"], True)
        self.assertEqual(row["status"], "PASS")           # 保本局是合法的乾淨 PASS
        self.assertEqual(row["delta"], 0.0)

    def test_unreadable_win_goes_to_est_win_never_to_win(self):
        d = self.mk(meta={"schema_version": 2})
        d.append([res(1, win=None, before_bal=990.0, after_bal=1000.0)])     # 淨 +10、注 10 → 推估中獎 20
        row = d.rows()[0]
        self.assertIsNone(row["win"])
        self.assertIsNone(row["win_equals_bet"])
        self.assertEqual(row["est_win"], 20.0)

    def test_runner_supplied_est_win_is_ignored(self):
        d = self.mk(meta={"schema_version": 2})
        r = d.append([res(1, win=5.0, est_win=123.0, before_bal=990.0, after_bal=985.0)])
        self.assertIsNone(d.rows()[0]["est_win"])
        self.assertIn("est_win", r.stdout)

    def test_failed_rows_keep_null_not_zero_bet(self):
        d = self.mk(meta={"schema_version": 2})
        d.append([res(1, status="LOAD_FAIL", before_bal=None, after_bal=None, bet=None, win=None,
                      bet_debited=None, bet_record_seen=None)])
        row = d.rows()[0]
        self.assertIsNone(row["bet"])
        self.assertIsNone(row["est_win"])


class LateCredit(Base):
    def pair(self, first, second, existing=None):
        d = self.mk(rows=existing, meta={"schema_version": 2})
        r = d.append([first, second])
        self.assertEqual(r.returncode, 0, r.stderr)
        return d, r

    def test_observed_win_row_only_balance_and_delta_change(self):
        a = res(1, before_bal=1000.0, after_bal=995.0, win=5.0)
        b = res(2, before_bal=985.0, after_bal=975.0)      # 下一款起手餘額比上一款讀到的少 10
        d, r = self.pair(a, b)
        prev = d.rows()[0]
        self.assertEqual(prev["after_bal"], 985.0)
        self.assertEqual(prev["delta"], -15.0)
        self.assertEqual(prev["win"], 5.0)                 # 觀測值不動（非 0，才分得出「沒動」與「被改成 0」）
        self.assertIsNone(prev["est_win"])
        self.assertIn("晚入帳校正", prev["note"])
        self.assertIn("晚入帳校正 1 款", r.stdout)
        self.assertIn("win 是觀測值", r.stdout)
        self.assertIn("arith_settle", r.stdout)              # 驗證器的算術提醒會黃色提示（已上線）
        self.assertNotIn("等報告", r.stdout)                  # 過時文案：「算術檢查要等…上線」

    def test_null_win_row_updates_est_win(self):
        a = res(1, before_bal=1000.0, after_bal=990.0, win=None)
        b = res(2, before_bal=1010.0, after_bal=1000.0)
        d, _ = self.pair(a, b)
        prev = d.rows()[0]
        self.assertIsNone(prev["win"])
        self.assertEqual(prev["after_bal"], 1010.0)
        self.assertEqual(prev["delta"], 10.0)
        self.assertEqual(prev["est_win"], 20.0)            # delta 10 + bet 10

    def test_no_difference_changes_nothing(self):
        a = res(1, before_bal=1000.0, after_bal=990.0)
        b = res(2, before_bal=990.0, after_bal=980.0)
        d, r = self.pair(a, b)
        self.assertEqual(d.rows()[0]["after_bal"], 990.0)
        self.assertNotIn("晚入帳校正", d.rows()[0]["note"])
        self.assertNotIn("晚入帳校正", r.stdout)
        # 差額在門檻內（0.001）也不動
        d2, _ = self.pair(res(1, before_bal=1000.0, after_bal=990.0), res(2, before_bal=990.0005, after_bal=980.0))
        self.assertEqual(d2.rows()[0]["after_bal"], 990.0)

    def test_original_value_is_not_stored_anywhere(self):
        a = res(1, before_bal=1000.0, after_bal=990.0)
        b = res(2, before_bal=1234.0, after_bal=1224.0)
        d, _ = self.pair(a, b)
        prev = d.rows()[0]
        self.assertNotIn("990", prev["note"])
        self.assertFalse([k for k in prev if "orig" in k or "raw" in k or "before_fix" in k])

    def test_cross_batch_boundary_rewrites_last_existing_row(self):
        d = self.mk(meta={"schema_version": 2})
        d.append([res(1, before_bal=1000.0, after_bal=990.0)])
        r = d.append([res(2, before_bal=1000.0, after_bal=990.0)])
        self.assertEqual(r.returncode, 0, r.stderr)
        rows = d.rows()
        self.assertEqual(rows[0]["after_bal"], 1000.0)
        self.assertEqual(rows[0]["delta"], 0.0)

    def test_downgraded_or_non_pass_rows_do_not_participate(self):
        a = res(1, before_bal=1000.0, after_bal=990.0, bet_debited=None, bet_record_seen=None)   # → BET_UNCONFIRMED
        b = res(2, before_bal=1234.0, after_bal=1224.0)
        d, _ = self.pair(a, b)
        self.assertEqual(d.rows()[0]["after_bal"], 990.0)
        self.assertEqual(d.rows()[0]["status"], "BET_UNCONFIRMED")
        c = res(3, status="LOAD_FAIL", before_bal=None, after_bal=None, bet=None, win=None, bet_debited=None)
        d2, _ = self.pair(res(1, before_bal=1000.0, after_bal=990.0), c)
        self.assertEqual(d2.rows()[0]["after_bal"], 990.0)


def load_append():
    import importlib.util
    spec = importlib.util.spec_from_file_location("append_batch_t", APPEND)
    m = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(m)
    return m


class EvidenceVsStatus(Base):
    """雙審必修 1（append 端）：BET_NOT_PLACED 必須兩欄皆 false；非通過類卻有 true 證據或注單號要大聲。"""
    def test_bet_not_placed_without_both_false_is_downgraded_loudly(self):
        for deb, rec in ((False, None), (None, False), (None, None), (True, False), (False, True), (True, True)):
            with self.subTest(debited=deb, record=rec):
                d = self.mk(meta={"schema_version": 2})
                r = d.append([res(1, status="BET_NOT_PLACED", bet_debited=deb, bet_record_seen=rec)])
                self.assertEqual(r.returncode, 0, r.stderr)
                self.assertEqual(d.rows()[0]["status"], "BET_UNCONFIRMED")
                self.assertIn("🔴", r.stdout)
                self.assertIn("BET_NOT_PLACED", r.stdout)

    def test_bet_not_placed_with_both_false_is_kept(self):
        d = self.mk(meta={"schema_version": 2})
        r = d.append([res(1, status="BET_NOT_PLACED", bet_debited=False, bet_record_seen=False,
                          before_bal=1000.0, after_bal=1000.0, win=None)])
        self.assertEqual(d.rows()[0]["status"], "BET_NOT_PLACED")
        self.assertNotIn("降級", r.stdout)

    def test_non_passing_row_with_true_evidence_or_betid_warns(self):
        for label, kw in (("debited", {"bet_debited": True}), ("record", {"bet_record_seen": True}),
                          ("betid", {"betid": ["5001"]})):
            with self.subTest(label):
                d = self.mk(meta={"schema_version": 2})
                r = d.append([res(1, status="LOAD_FAIL", before_bal=None, after_bal=None, bet=None, win=None,
                                  **{"bet_debited": None, "bet_record_seen": None, **kw})])
                self.assertEqual(d.rows()[0]["status"], "LOAD_FAIL")      # 只警告不改狀態
                self.assertIn("非通過類", r.stdout)
                self.assertIn("可能已下注", r.stdout)

    def test_clean_load_fail_does_not_warn(self):
        d = self.mk(meta={"schema_version": 2})
        r = d.append([res(1, status="LOAD_FAIL", before_bal=None, after_bal=None, bet=None, win=None,
                          bet_debited=None, bet_record_seen=None)])
        self.assertNotIn("非通過類", r.stdout)


class RetestOf(Base):
    def lf(self, k, **kw):
        return res(k, status="LOAD_FAIL", before_bal=None, after_bal=None, bet=None, win=None,
                   bet_debited=None, bet_record_seen=None, spin_time=None, **kw)

    def test_failed_retry_row_points_to_previous_row_of_same_game(self):
        d = self.mk(meta={"schema_version": 2})
        d.append([self.lf(1), res(2)])
        r = d.append([self.lf(1)])
        self.assertEqual(r.returncode, 0, r.stderr)
        rows = d.rows()
        self.assertEqual(rows[-1]["retest_of"], 1)
        self.assertNotIn("retest_of", rows[0])
        self.assertNotIn("retest_of", rows[1])
        rc_, rep = d.validate()
        self.assertEqual(rep["checks"]["retest_of"]["errors"], 0)

    def test_chain_points_to_latest_not_first(self):
        d = self.mk(meta={"schema_version": 2})
        d.append([self.lf(1)])
        d.append([self.lf(1)])
        d.append([self.lf(1)])
        self.assertEqual([r.get("retest_of") for r in d.rows()], [None, 1, 2])

    def test_status_is_written_as_observed_not_forced(self):
        d = self.mk(meta={"schema_version": 2})
        d.append([self.lf(1)])
        d.append([res(1, status="PASS_UNSETTLED")])
        self.assertEqual(d.rows()[-1]["status"], "PASS_UNSETTLED")
        self.assertEqual(d.rows()[-1]["retest_of"], 1)

    def test_clean_pass_retry_becomes_pass_on_retest_with_retest_of(self):
        """使用者裁示：上一次非通過類、本次觀測為乾淨 PASS → status 改寫 PASS_ON_RETEST＋retest_of，且驗證器 0 錯誤。"""
        d = self.mk(meta={"schema_version": 2})
        d.append([self.lf(1)])
        r = d.append([res(1, spin_time="2026-02-02 00:00:01")])
        self.assertEqual(r.returncode, 0, r.stderr)
        row = d.rows()[-1]
        self.assertEqual((row["status"], row["retest_of"]), ("PASS_ON_RETEST", 1))
        self.assertEqual(row["rounds"], 1)
        self.assertIn("PASS_ON_RETEST", r.stdout)
        rc_, rep = d.validate()
        self.assertEqual(rep["error_count"], 0, json.dumps(rep["checks"], ensure_ascii=False)[:2000])
        self.assertEqual(rc_, 0)

    def test_retest_without_evidence_is_still_downgraded_not_retest_pass(self):
        d = self.mk(meta={"schema_version": 2})
        d.append([self.lf(1)])
        d.append([res(1, bet_debited=None, bet_record_seen=None, spin_time="2026-02-02 00:00:01")])
        row = d.rows()[-1]
        self.assertEqual(row["status"], "BET_UNCONFIRMED")
        self.assertEqual(row["retest_of"], 1)

    def test_retest_row_est_win_and_late_credit_participation(self):
        d = self.mk(meta={"schema_version": 2})
        d.append([self.lf(1)])
        r = d.append([res(1, win=None, before_bal=990.0, after_bal=1000.0, spin_time="2026-02-02 00:00:01"),
                      res(2, before_bal=1010.0, after_bal=1000.0)])
        rows = d.rows()
        self.assertEqual(rows[1]["status"], "PASS_ON_RETEST")
        self.assertEqual(rows[1]["after_bal"], 1010.0)             # 重測列作為「上一款」被晚入帳校正
        self.assertEqual(rows[1]["est_win"], 30.0)                 # 校正後淨 +20、注 10；未校正前是 20
        self.assertIsNone(rows[1]["win"])
        d2 = self.mk(meta={"schema_version": 2})
        d2.append([self.lf(1)])
        d2.append([res(2, before_bal=1000.0, after_bal=990.0),
                   res(1, before_bal=1000.0, after_bal=990.0, spin_time="2026-02-02 00:00:01")])
        self.assertEqual(d2.rows()[1]["after_bal"], 1000.0)        # 重測列作為「下一款」其起手餘額也校正上一款
        self.assertEqual(d2.rows()[-1]["status"], "PASS_ON_RETEST")

    def test_runner_supplied_retest_of_is_ignored(self):
        d = self.mk(meta={"schema_version": 2})
        r = d.append([res(1, retest_of=77)])
        self.assertNotIn("retest_of", d.rows()[0])
        self.assertIn("retest_of", r.stdout)

    def test_no_retest_of_when_previous_row_is_passing(self):
        d = self.mk(meta={"schema_version": 2})
        d.append([res(1)])
        r = d.append([self.lf(1)])
        self.assertNotIn("retest_of", d.rows()[-1])        # 不讓一列失敗抹掉已通過的原列
        self.assertIn("已有通過", r.stdout)


class LateCreditGuards(Base):
    def test_next_start_balance_zero_does_not_correct_and_warns(self):
        d = self.mk(meta={"schema_version": 2})
        r = d.append([res(1, before_bal=1000.0, after_bal=990.0, win=None), res(2, before_bal=0.0, after_bal=-10.0)])
        self.assertEqual(r.returncode, 0, r.stderr)
        prev = d.rows()[0]
        self.assertEqual((prev["after_bal"], prev["delta"], prev["est_win"]), (990.0, -10.0, 0.0))
        self.assertNotIn("晚入帳校正", prev["note"])
        self.assertEqual(d.rows()[1]["status"], "BAL_UNREADABLE")      # 起手餘額 0 的 PASS 先被降級（S2），不會進到校正

    def test_next_start_balance_null_or_negative_never_corrects(self):
        m = load_append()
        for b in (None, 0, 0.0, -5.0):
            with self.subTest(b=b):
                prev = {"idx": 1, "status": "PASS", "before_bal": 1000.0, "after_bal": 990.0, "bet": 10.0,
                        "win": None, "delta": -10.0, "est_win": 0.0, "note": ""}
                cur = {"idx": 2, "status": "PASS", "before_bal": b, "after_bal": 0.0}
                fixes, warns = [], []
                self.assertFalse(m.late_credit_fix(prev, cur, fixes, warns))
                self.assertEqual(prev["after_bal"], 990.0)
                self.assertEqual(fixes, [])
                self.assertTrue(any("不校正" in w for w in warns))

    def test_money_missing_direction_is_corrected_but_red(self):
        d = self.mk(meta={"schema_version": 2})
        r = d.append([res(1, before_bal=1000.0, after_bal=990.0, win=None), res(2, before_bal=900.0, after_bal=890.0)])
        prev = d.rows()[0]
        self.assertEqual(prev["after_bal"], 900.0)            # 仍校正（12-18 裁示：任何差額都校正）
        self.assertIn("🔴", r.stdout)
        self.assertIn("少錢", r.stdout)
        self.assertIn("後台", r.stdout)

    def test_money_arrives_direction_is_not_red(self):
        d = self.mk(meta={"schema_version": 2})
        r = d.append([res(1, before_bal=1000.0, after_bal=990.0, win=None), res(2, before_bal=1010.0, after_bal=1000.0)])
        self.assertEqual(d.rows()[0]["after_bal"], 1010.0)
        self.assertNotIn("少錢", r.stdout)

    def test_cross_batch_correction_is_listed_separately(self):
        d = self.mk(meta={"schema_version": 2})
        d.append([res(1, before_bal=1000.0, after_bal=990.0)])
        r = d.append([res(2, before_bal=1000.0, after_bal=990.0)])
        self.assertIn("跨批界", r.stdout)
        d2 = self.mk(meta={"schema_version": 2})
        r2 = d2.append([res(1, before_bal=1000.0, after_bal=990.0), res(2, before_bal=1000.0, after_bal=990.0)])
        self.assertNotIn("跨批界", r2.stdout)

    def test_next_not_pass_but_has_before_bal_does_not_correct(self):
        """存活變異防線：拿掉「下一款必須 PASS」條件時，這支必須變紅。"""
        a = res(1, before_bal=1000.0, after_bal=990.0)
        for st in ("BET_UNCONFIRMED", "LOAD_FAIL", "BET_NOT_PLACED"):
            with self.subTest(st=st):
                d = self.mk(meta={"schema_version": 2})
                b = res(2, status=st, before_bal=1234.0, after_bal=1234.0, bet_debited=False, bet_record_seen=False)
                d.append([a, b])
                self.assertEqual(d.rows()[0]["after_bal"], 990.0)
                self.assertNotIn("晚入帳校正", d.rows()[0]["note"])

    def test_prev_not_pass_but_next_pass_does_not_correct(self):
        d = self.mk(meta={"schema_version": 2})
        d.append([res(1, status="BET_UNCONFIRMED", before_bal=1000.0, after_bal=990.0, bet_debited=None), res(2, before_bal=1234.0, after_bal=1224.0)])
        self.assertEqual(d.rows()[0]["after_bal"], 990.0)

    def test_null_win_correction_says_arith_settle_cannot_see_it(self):
        d = self.mk(meta={"schema_version": 2})
        r = d.append([res(1, before_bal=1000.0, after_bal=990.0, win=None), res(2, before_bal=1010.0, after_bal=1000.0)])
        self.assertIn("arith_settle", r.stdout)
        self.assertIn("後台", r.stdout)


class PassNeedsMeasures(Base):
    def test_pass_missing_before_after_or_bet_is_not_pass(self):
        for f in ("before_bal", "after_bal", "bet"):
            with self.subTest(f):
                d = self.mk(meta={"schema_version": 2})
                r = d.append([res(1, **{f: None})])
                self.assertEqual(r.returncode, 0, r.stderr)
                row = d.rows()[0]
                self.assertEqual(row["status"], "BAL_UNREADABLE")
                self.assertIsNone(row["rounds"])
                self.assertIn("🔴", r.stdout)
                self.assertIn(f, r.stdout)

    def test_note_never_claims_est_win_when_it_is_null(self):
        d = self.mk(meta={"schema_version": 2})
        m = load_append()
        row = {"status": "PASS", "bet_debited": True, "bet_record_seen": None, "betid": None, "win": None, "est_win": None}
        self.assertNotIn("est_win 為推估值", m.build_note(row))
        row["est_win"] = 20.0
        self.assertIn("est_win 為推估值", m.build_note(row))

    def test_complete_pass_stays_pass(self):
        d = self.mk(meta={"schema_version": 2})
        d.append([res(1)])
        self.assertEqual(d.rows()[0]["status"], "PASS")

    def test_other_status_missing_measures_untouched(self):
        d = self.mk(meta={"schema_version": 2})
        d.append([res(1, status="PASS_PENDING_BO", before_bal=None)])
        self.assertEqual(d.rows()[0]["status"], "PASS_PENDING_BO")      # 只管乾淨 PASS


class MultiRoundAndPassthrough(Base):
    def test_rounds_or_round_not_one_rejects_whole_batch(self):
        for kw in ({"rounds": 5}, {"round": 2}, {"rounds": 0}, {"rounds": "1"}, {"rounds": True}, {"rounds": [1, 2]},
                   {"round": 3, "rounds": 1}):
            with self.subTest(kw=kw):
                d = self.mk(rows=[], meta={"schema_version": 2})
                before = d.snapshot()
                r = d.append([res(1), res(2, **kw)])
                self.assertEqual(r.returncode, 2)
                self.assertIn("一輪一列", r.stderr)
                self.assertEqual(d.snapshot(), before)

    def test_rounds_one_null_or_absent_is_accepted(self):
        for kw in ({"rounds": 1}, {"round": 1}, {"rounds": None}, {}):
            with self.subTest(kw=kw):
                d = self.mk(meta={"schema_version": 2})
                self.assertEqual(d.append([res(1, **kw)]).returncode, 0)
                self.assertEqual(d.rows()[0]["rounds"], 1)

    def test_runner_gid_and_game_type_are_kept_when_cli_absent(self):
        d = self.mk(meta={"schema_version": 2})
        d.append([res(1, gid="v/X", game_type="slot", extra_diag=7)])
        row = d.rows()[0]
        self.assertEqual((row["gid"], row["game_type"], row["extra_diag"]), ("v/X", "slot", 7))

    def test_cli_values_win_over_runner_values(self):
        d = self.mk(meta={"schema_version": 2})
        d.append([res(1, gid="v/X", game_type="slot")], "--gid-prefix", "p/", "--game-type", "fish")
        row = d.rows()[0]
        self.assertEqual((row["gid"], row["game_type"]), ("p/C1", "fish"))


class DuplicateAppendGuard(Base):
    def test_same_game_same_spin_time_is_refused(self):
        d = self.mk(meta={"schema_version": 2})
        d.append([res(1)])
        before = d.snapshot()
        r = d.append([res(1)])
        self.assertEqual(r.returncode, 2)
        self.assertIn("重複", r.stderr)
        self.assertEqual(d.snapshot(), before)

    def test_same_game_overlapping_betid_is_refused_including_scalar(self):
        d = self.mk(meta={"schema_version": 2})
        d.append([res(1, betid="5001", spin_time="2026-01-01 00:00:01")])
        r = d.append([res(1, betid=["5001", "5002"], spin_time="2026-02-02 00:00:01")])
        self.assertEqual(r.returncode, 2)

    def test_legitimate_retry_is_accepted(self):
        d = self.mk(meta={"schema_version": 2})
        d.append([res(1, status="LOAD_FAIL", before_bal=None, after_bal=None, bet=None, win=None,
                      bet_debited=None, bet_record_seen=None, spin_time=None)])
        r = d.append([res(1, status="LOAD_FAIL", before_bal=None, after_bal=None, bet=None, win=None,
                          bet_debited=None, bet_record_seen=None, spin_time=None)])
        self.assertEqual(r.returncode, 0, r.stderr)           # 兩邊 spin_time 都是 null 不算相同
        r = d.append([res(1, spin_time="2026-03-03 00:00:01", betid=["9"])])
        self.assertEqual(r.returncode, 0, r.stderr)

    def test_different_game_same_spin_time_is_fine(self):
        d = self.mk(meta={"schema_version": 2})
        d.append([res(1, spin_time="2026-01-01 00:00:01")])
        self.assertEqual(d.append([res(2, spin_time="2026-01-01 00:00:01")]).returncode, 0)


class ExistingRowIdx(Base):
    def test_non_integer_existing_idx_is_refused(self):
        for bad in ("3", 3.0, True, None):
            with self.subTest(bad=bad):
                d = self.mk(rows=[{"idx": 1, "list_idx": 1, "status": "LOAD_FAIL"},
                                  {"idx": bad, "list_idx": 2, "status": "LOAD_FAIL"}], meta={"schema_version": 2})
                before = d.snapshot()
                r = d.append([res(5)])
                self.assertEqual(r.returncode, 2)
                self.assertNotIn("Traceback", r.stderr)
                self.assertIn("idx", r.stderr)
                self.assertEqual(d.snapshot(), before)

    def test_last_existing_row_missing_idx_is_clean_error(self):
        d = self.mk(rows=[{"idx": 1, "list_idx": 1, "status": "PASS"}, {"list_idx": 2, "status": "PASS"}],
                    meta={"schema_version": 2})
        r = d.append([res(5)])
        self.assertEqual(r.returncode, 2)
        self.assertNotIn("Traceback", r.stderr)


class SecondReviewAppend(Base):
    def test_bet_not_placed_with_betid_is_downgraded(self):
        d = self.mk(meta={"schema_version": 2})
        r = d.append([res(1, status="BET_NOT_PLACED", bet_debited=False, bet_record_seen=False, betid=["5001"],
                          before_bal=1000.0, after_bal=1000.0, win=None)])
        self.assertEqual(d.rows()[0]["status"], "BET_UNCONFIRMED")
        self.assertIn("🔴", r.stdout)

    def test_bet_not_placed_contradicted_by_balance_or_records_is_downgraded(self):
        base = dict(status="BET_NOT_PLACED", bet_debited=False, bet_record_seen=False, before_bal=1000.0,
                    after_bal=1000.0, immediate_bal=1000.0, bet=10.0, win=None, rec_count_before=3, rec_count_after=3)
        for label, kw in (("after≠before", {"after_bal": 990.0}), ("rec 增加", {"rec_count_after": 4}),
                          ("immediate 已扣", {"immediate_bal": 990.0})):
            with self.subTest(label):
                d = self.mk(meta={"schema_version": 2})
                r = d.append([res(1, **dict(base, **kw))])
                self.assertEqual(d.rows()[0]["status"], "BET_UNCONFIRMED")
                self.assertIn("🔴", r.stdout)
        d = self.mk(meta={"schema_version": 2})
        d.append([res(1, **base)])
        self.assertEqual(d.rows()[0]["status"], "BET_NOT_PLACED")             # 對照：全部一致才保留

    def test_load_fail_with_record_up_or_immediate_debit_warns(self):
        base = dict(status="LOAD_FAIL", bet_debited=None, bet_record_seen=None, before_bal=None, after_bal=None,
                    immediate_bal=None, bet=None, win=None, spin_time=None)
        for label, kw in (("rec 增加", {"rec_count_before": 3, "rec_count_after": 4}),
                          ("immediate 有值", {"immediate_bal": 990.0, "before_bal": 1000.0})):
            with self.subTest(label):
                d = self.mk(meta={"schema_version": 2})
                r = d.append([res(1, **dict(base, **kw))])
                self.assertEqual(d.rows()[0]["status"], "LOAD_FAIL")
                self.assertIn("可能已下注", r.stdout)
        d = self.mk(meta={"schema_version": 2})
        r = d.append([res(1, **base)])
        self.assertNotIn("可能已下注", r.stdout)

    def test_blank_spin_time_is_null_not_a_duplicate_key(self):
        for blank in ("", "   "):
            with self.subTest(blank=repr(blank)):
                d = self.mk(meta={"schema_version": 2})
                lf = dict(status="LOAD_FAIL", before_bal=None, after_bal=None, bet=None, win=None,
                          bet_debited=None, bet_record_seen=None, spin_time=blank)
                d.append([res(1, **lf)])
                r = d.append([res(1, **lf)])
                self.assertEqual(r.returncode, 0, r.stderr)
                self.assertIsNone(d.rows()[0]["spin_time"])

    def test_every_rejection_says_the_batch_may_have_bet(self):
        d = self.mk(meta={"schema_version": 2})
        for bad in ([res(1, rounds=5)], {"fatal": 1}, [res(1, bet="abc")]):
            r = d.append(bad)
            self.assertEqual(r.returncode, 2)
            self.assertIn("可能已下注", r.stderr)
            self.assertIn("不要重跑 make_batch", r.stderr)

    def test_multi_round_guidance_is_gone_and_repeat_means_retry(self):
        d = self.mk(meta={"schema_version": 2})
        r = d.append([res(1, rounds=5)])
        self.assertNotIn("每輪一個物件", r.stderr)
        self.assertIn("重試", r.stderr)
        for rel in ("docs/batch-script-skeleton.md", "scripts/batch/append_batch.py"):
            txt = open(os.path.join(ROOT, rel), encoding="utf-8").read()
            with self.subTest(rel):
                self.assertNotIn("每輪回傳一", txt)
                self.assertNotIn("每輪一個物件", txt)
                self.assertNotIn("拆成每輪", txt)
                self.assertIn("不支援同款多輪", txt)

    def test_pass_with_nonpositive_before_is_downgraded_without_est_win(self):
        for b in (0.0, -5.0):
            with self.subTest(b=b):
                d = self.mk(meta={"schema_version": 2})
                r = d.append([res(1, before_bal=b, after_bal=b - 10, win=None)])
                row = d.rows()[0]
                self.assertEqual(row["status"], "BAL_UNREADABLE")
                self.assertIsNone(row["est_win"])
                self.assertIn("🔴", r.stdout)

    def test_scope_and_blind_spot_documented(self):
        for rel in ("docs/batch-script-skeleton.md", "scripts/batch/append_batch.py", ".claude/skills/test-game-brand/SKILL.md"):
            txt = open(os.path.join(ROOT, rel), encoding="utf-8").read()
            with self.subTest(rel):
                self.assertIn("真人", txt)
                self.assertIn("捕魚", txt)
        sk = open(os.path.join(ROOT, "docs/batch-script-skeleton.md"), encoding="utf-8").read()
        self.assertIn("偵測不到", sk)
        self.assertIn("被拒收", sk)
        self.assertIn("--ack-missing-batch", sk)


class KeyWhitelistRerun(Base):
    """第三輪：可重跑＝鍵白名單。非 null 且不在允許集合的鍵一律不重跑（預設拒絕，不是預設放行）。"""
    def make_says(self, row, status):
        return load_make().classify_game([dict(row, status=status)], True)[0] == "rerun"

    # 兩份審查報告的攻擊樣本（每一列都必須「不重跑」）
    ATTACKS = [
        ("LF after<before", "LOAD_FAIL", dict(before_bal=1000.0, after_bal=990.0, bet=10.0)),
        ("LF win=5", "LOAD_FAIL", dict(win=5)),
        ("LF win=0", "LOAD_FAIL", dict(win=0)),
        ("LF delta=-10 only", "LOAD_FAIL", dict(delta=-10)),
        ("LF imm>before", "LOAD_FAIL", dict(before_bal=1000.0, immediate_bal=1040.0)),
        ("LF after>before", "LOAD_FAIL", dict(before_bal=1000.0, after_bal=1040.0)),
        ("LF ingame_betid", "LOAD_FAIL", dict(ingame_betid=["B1"])),
        ("LF ingame_bet_id", "LOAD_FAIL", dict(ingame_bet_id="B1")),
        ("LF round_id", "LOAD_FAIL", dict(round_id="R1")),
        ("LF ingame_round_id", "LOAD_FAIL", dict(ingame_round_id="R1")),
        ("LF bo_betid", "LOAD_FAIL", dict(bo_betid="X9")),
        ("LF bo_betids", "LOAD_FAIL", dict(bo_betids=["X9"])),
        ("LF rec_after only", "LOAD_FAIL", dict(rec_count_after=5)),
        ("LF rounds=1", "LOAD_FAIL", dict(rounds=1)),
        ("LF spin_time set", "LOAD_FAIL", dict(spin_time="2026-12-20 10:00:00")),
        ("LF bet_time alias", "LOAD_FAIL", dict(bet_time="2026-12-20 10:00:00")),
        ("LF win_gross alias", "LOAD_FAIL", dict(win_gross=3)),
        ("LF bal_before alias", "LOAD_FAIL", dict(bal_before=1000.0)),
        ("LF est_win", "LOAD_FAIL", dict(est_win=10)),
        ("LF rounds_attempted=1 alone", "LOAD_FAIL", dict(rounds_attempted=1)),
        ("LF rounds_attempted=1 rounds_count=1", "LOAD_FAIL", dict(rounds_attempted=1, rounds_count=1)),
        ("LF rounds_count=2", "LOAD_FAIL", dict(rounds_count=2)),
        ("LF bet=1", "LOAD_FAIL", dict(bet=1)),
        ("LF bet=10.0", "LOAD_FAIL", dict(bet=10.0)),
        ("LF bet str 0 (raw file)", "LOAD_FAIL", dict(bet="0")),
        ("LF bet true", "LOAD_FAIL", dict(bet=True)),
        ("LF bo_gamename", "LOAD_FAIL", dict(bo_gamename="Some Game")),
        ("LF unknown key", "LOAD_FAIL", dict(some_unknown_signal="x")),
        ("LF unknown key number", "LOAD_FAIL", dict(zz_count=3)),
        ("LF bet_debited true", "LOAD_FAIL", dict(bet_debited=True)),
        ("BNP win=5", "BET_NOT_PLACED", dict(win=5)),
        ("BNP win=10 bal equal", "BET_NOT_PLACED", dict(win=10)),
        ("BNP win=0", "BET_NOT_PLACED", dict(win=0)),
        ("BNP delta=-10 bal null", "BET_NOT_PLACED", dict(before_bal=None, after_bal=None, immediate_bal=None, delta=-10)),
        ("BNP delta=-10 bal equal", "BET_NOT_PLACED", dict(delta=-10)),
        ("BNP imm>before", "BET_NOT_PLACED", dict(immediate_bal=1040.0)),
        ("BNP imm>before after null", "BET_NOT_PLACED", dict(immediate_bal=1040.0, after_bal=None)),
        ("BNP imm<before", "BET_NOT_PLACED", dict(immediate_bal=990.0)),
        ("BNP ingame_betid", "BET_NOT_PLACED", dict(ingame_betid=["B1"])),
        ("BNP round_id", "BET_NOT_PLACED", dict(round_id="R1")),
        ("BNP bo_betid", "BET_NOT_PLACED", dict(bo_betid="X")),
        ("BNP rec_after only up", "BET_NOT_PLACED", dict(rec_count_before=3, rec_count_after=5)),
        ("BNP after<before", "BET_NOT_PLACED", dict(after_bal=990.0)),
        ("BNP betid", "BET_NOT_PLACED", dict(betid=["B"])),
        ("BNP est_win", "BET_NOT_PLACED", dict(est_win=10)),
        ("BNP win_equals_bet", "BET_NOT_PLACED", dict(win_equals_bet=True)),
        ("BNP unknown key", "BET_NOT_PLACED", dict(some_unknown_signal="x")),
        ("BNP bet_debited missing", "BET_NOT_PLACED", dict(bet_debited=_DROP)),
        ("BNP before str", "BET_NOT_PLACED", dict(before_bal="$1,000.00", after_bal="1000")),
    ]
    CONTROLS = [
        ("LF bare", "LOAD_FAIL", {}),
        ("LF with identity/description keys", "LOAD_FAIL", dict(name="g", note="x", error_message="e", gid="g", game_type="slot",
                                                               nth=0, rounds=None, retries=2)),
        ("LF rounds_attempted=1 with rounds_count=0", "LOAD_FAIL", dict(rounds_attempted=1, rounds_count=0)),
        ("LF bet=0", "LOAD_FAIL", dict(bet=0)),
        ("LF bet=0.0", "LOAD_FAIL", dict(bet=0.0)),
        ("LF bet null", "LOAD_FAIL", dict(bet=None)),
        ("BNP bare", "BET_NOT_PLACED", {}),
        ("BNP balances equal", "BET_NOT_PLACED", dict(before_bal=1000.0, after_bal=1000.0, immediate_bal=1000.0, bet=10.0)),
        ("BNP spin_time set (clicked spin, no debit)", "BET_NOT_PLACED", dict(spin_time="2026-12-20 10:00:00")),
        ("BNP all balances null", "BET_NOT_PLACED", dict(before_bal=None, after_bal=None, immediate_bal=None)),
    ]

    def base(self, status):
        if status == "LOAD_FAIL":
            return dict(idx=1, list_idx=1, code="C1", name="G", bet_debited=None, bet_record_seen=None, betid=None)
        return dict(idx=1, list_idx=1, code="C1", name="G", bet_debited=False, bet_record_seen=False, betid=None,
                    before_bal=1000.0, after_bal=1000.0, immediate_bal=1000.0)

    def build(self, status, kw):
        r = self.base(status)
        for k, v in kw.items():
            if v is _DROP:
                r.pop(k, None)
            else:
                r[k] = v
        return r

    def test_attack_samples_never_rerun_and_controls_do(self):
        for name, st, kw in self.ATTACKS:
            with self.subTest(name):
                self.assertFalse(self.make_says(self.build(st, kw), st))
        for name, st, kw in self.CONTROLS:
            with self.subTest(name):
                self.assertTrue(self.make_says(self.build(st, kw), st))

    def test_attack_samples_append_agrees(self):
        """同一列：append 對 BNP 降級、對 LOAD_FAIL 警告（並印出鍵名）；對照列則維持。"""
        for name, st, kw in self.ATTACKS + self.CONTROLS:
            row = self.build(st, kw)
            expect_rerun = (name, st, kw) in self.CONTROLS
            if name in ("BNP before str", "LF bet str 0 (raw file)"):
                continue          # 字串金額經 append 正規化成數字後是合法列；字串型別錯只會出現在手改的結果檔
            with self.subTest(name):
                d = self.mk(meta={"schema_version": 2})
                send = {k: v for k, v in row.items() if k not in ("idx", "list_idx")}
                send["status"] = st
                for k in ("bet_debited", "bet_record_seen", "before_bal", "after_bal", "bet", "win", "spin_time", "betid"):
                    send.setdefault(k, _DROP)
                r = d.append([res(1, **send)])
                if r.returncode == 2:                      # 型別錯被整批拒收也算擋下
                    self.assertFalse(expect_rerun)
                    continue
                kept = d.rows()[0]["status"] == st
                if st == "BET_NOT_PLACED":
                    self.assertEqual(kept, expect_rerun, r.stdout)
                else:
                    self.assertEqual("不符「沒下注」" not in r.stdout, expect_rerun, r.stdout)
                if not expect_rerun:
                    self.assertTrue("🔴" in r.stdout or "不符「沒下注」" in r.stdout)

    def test_property_random_rows_with_arbitrary_extra_keys(self):
        """固定 seed：任意額外鍵與值。可重跑 ⇒ 所有非空鍵 ⊆ 允許集合且值合規；兩支工具結論一致。"""
        import random
        mod = load_rerun()
        rnd = random.Random(20261220)
        key_pool = ["before_bal", "after_bal", "immediate_bal", "bet", "win", "delta", "est_win", "win_equals_bet",
                    "rec_count_before", "rec_count_after", "spin_time", "betid", "ingame_betid", "round_id", "bo_betid",
                    "rounds", "note", "name", "zz_unknown", "foo_bar", "bet_debited", "bet_record_seen"]
        val_pool = [None, "", [], 0, 0.0, 1, 5, -10, 1000.0, 990.0, "x", ["B1"], True, False, "2026-01-01 00:00:01"]
        seen_true = seen_false = 0
        for n in range(120):
            st = rnd.choice(["LOAD_FAIL", "BET_NOT_PLACED"])
            row = self.base(st)
            for _ in range(rnd.randint(0, 4)):
                row[rnd.choice(key_pool)] = rnd.choice(val_pool)
            ok = mod.rerun_problem(row, st, True) is None
            mk = self.make_says(row, st)
            self.assertEqual(ok, mk)
            if ok:
                seen_true += 1
                allowed = mod.allowed_keys(st)
                for k, v in row.items():
                    if v is None or v == "" or v == []:
                        continue
                    self.assertIn(k, allowed, f"{st} 可重跑但非空鍵 {k} 不在允許集合：{row}")
                    if k in ("win", "est_win", "win_equals_bet", "betid", "ingame_betid", "round_id", "bo_betid", "zz_unknown", "foo_bar"):
                        self.fail(f"不應可重跑：{row}")
                    if st == "LOAD_FAIL":
                        self.assertNotIn(k, ("before_bal", "after_bal", "immediate_bal", "delta", "spin_time",
                                             "rec_count_before", "rec_count_after"), str(row))
                        if k == "bet":
                            self.assertTrue(v == 0 and v is not False, str(row))
            else:
                seen_false += 1
        self.assertGreater(seen_true, 5)          # 正對照：隨機樣本裡確實有可重跑與不可重跑兩態
        self.assertGreater(seen_false, 30)

    def test_append_normalizes_string_zero_bet_then_agrees(self):
        """append 把 bet="0" 正規化成 0.0 後寫入；寫入後的列可重跑，且 append 不警告。bet="5" 則不可。"""
        lf = dict(status="LOAD_FAIL", before_bal=None, after_bal=None, win=None, bet_debited=None,
                  bet_record_seen=None, spin_time=None)
        d = self.mk(meta={"schema_version": 2})
        r = d.append([res(1, bet="0", **lf)])
        self.assertEqual(d.rows()[0]["bet"], 0.0)
        self.assertNotIn("不符「沒下注」", r.stdout)
        self.assertTrue(self.make_says(d.rows()[0], "LOAD_FAIL"))
        d = self.mk(meta={"schema_version": 2})
        r = d.append([res(1, bet="5", **lf)])
        self.assertIn("不符「沒下注」", r.stdout)
        self.assertFalse(self.make_says(d.rows()[0], "LOAD_FAIL"))

    def test_betid_keys_come_from_report_common_alias(self):
        mod = load_rerun()
        for k in rc.ALIAS["betid"] + ("bo_betid", "bo_betids", "round_id", "ingame_round_id"):
            self.assertIn(k, mod.TRACE_KEYS, k)
            for st in ("LOAD_FAIL", "BET_NOT_PLACED"):
                self.assertIsNotNone(mod.rerun_problem(dict(self.base(st), **{k: "X1"}), st, True), (k, st))


def load_rerun():
    import importlib.util
    spec = importlib.util.spec_from_file_location("rerun_t", os.path.join(ROOT, "scripts", "batch", "_rerun.py"))
    m = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(m)
    return m


class ThirdReviewAppend(Base):
    def test_clean_pass_needs_positive_bet_and_after(self):
        for kw in ({"bet": 0.0}, {"bet": -5.0}, {"after_bal": 0.0}, {"after_bal": -1.0}):
            with self.subTest(kw=kw):
                d = self.mk(meta={"schema_version": 2})
                r = d.append([res(1, win=None, before_bal=10.0, **kw)])
                self.assertEqual(d.rows()[0]["status"], "BAL_UNREADABLE", r.stdout)
                self.assertIn("🔴", r.stdout)
                self.assertIsNone(d.rows()[0]["est_win"])

    def test_amount_strings_strict_thousands_only(self):
        bad = ["(5.00)", "−5.00", "–5", "1.5K", "2M", "1,5", "1.234,56", "1,00", "12,34,567", "1,2345", "5 K"]
        for v in bad:
            with self.subTest(v=v):
                d = self.mk(meta={"schema_version": 2})
                r = d.append([res(1, before_bal=v)])
                self.assertEqual(r.returncode, 2, (v, r.stdout))
                self.assertFalse(os.path.exists(d.games))
        good = {"1,234.50": 1234.5, "$1,000": 1000.0, "NT$1,000.00": 1000.0, "1,000 USD": 1000.0, "-2.50": -2.5,
                "1,234,567": 1234567.0, "12.5": 12.5, "0.5": 0.5}
        for v, exp in good.items():
            with self.subTest(v=v):
                d = self.mk(meta={"schema_version": 2})
                d.append([res(1, before_bal=v, after_bal=1.0, win=None)])
                self.assertEqual(d.rows()[0]["before_bal"], exp)

    def test_evidence_flag_contradicted_by_raw_fields_is_downgraded(self):
        base = dict(bet_debited=True, bet_record_seen=None, before_bal=1000.0, immediate_bal=1000.0, after_bal=990.0)
        cases = [
            ("debited 但 immediate 沒降、無紀錄證據", base, "BET_UNCONFIRMED"),
            ("debited 但 immediate 沒降、紀錄 False", dict(base, bet_record_seen=False), "BET_UNCONFIRMED"),
            ("debited 但 immediate 沒降、紀錄 True 但筆數沒增加", dict(base, bet_record_seen=True, rec_count_before=3, rec_count_after=3), "BET_UNCONFIRMED"),
            ("debited 但 immediate 沒降、紀錄 True 筆數增加（扣款延後）", dict(base, bet_record_seen=True, rec_count_before=3, rec_count_after=4), "PASS"),
            ("debited 但 immediate 沒降、紀錄 True 無筆數", dict(base, bet_record_seen=True), "PASS"),
            ("debited 且 immediate 有降", dict(base, immediate_bal=990.0), "PASS"),
            ("debited 但 immediate 缺", dict(base, immediate_bal=None), "PASS"),
        ]
        for name, kw, expect in cases:
            with self.subTest(name):
                d = self.mk(meta={"schema_version": 2})
                r = d.append([res(1, **kw)])
                self.assertEqual(d.rows()[0]["status"], expect, r.stdout)
                if expect != "PASS":
                    self.assertIn("🔴", r.stdout)

    def test_runner_retest_statuses_reject_the_whole_batch(self):
        for st in ("PASS_ON_RETEST", "PASS_MANUAL_RETEST"):
            with self.subTest(st=st):
                d = self.mk(rows=[], meta={"schema_version": 2})
                before = d.snapshot()
                r = d.append([res(1), res(2, status=st)])
                self.assertEqual(r.returncode, 2)
                self.assertIn(st, r.stderr)
                self.assertEqual(d.snapshot(), before)


class RunMeta(Base):
    def test_created_with_schema_version_2_when_absent(self):
        d = self.mk()
        r = d.append([res(1)])
        self.assertEqual(r.returncode, 0, r.stderr)
        self.assertEqual(d.read_meta(), {"schema_version": 2})

    def test_wrong_version_is_an_error_and_writes_nothing(self):
        for meta in ({"schema_version": 1}, {"schema_version": 3}, {"brand": "x"}, {"schema_version": "2"}, {"schema_version": True}):
            with self.subTest(meta=meta):
                d = self.mk(meta=meta)
                before = d.snapshot()
                r = d.append([res(1)])
                self.assertEqual(r.returncode, 2)
                self.assertIn("schema_version", r.stderr)
                self.assertEqual(d.snapshot(), before)

    def test_existing_version_2_meta_is_left_untouched(self):
        d = self.mk(meta={"schema_version": 2, "brand": "x", "total": 5})
        d.append([res(1)])
        self.assertEqual(d.read_meta(), {"schema_version": 2, "brand": "x", "total": 5})

    def test_broken_meta_is_an_error_not_overwritten(self):
        d = self.mk(meta="{oops")
        r = d.append([res(1)])
        self.assertEqual(r.returncode, 2)
        self.assertEqual(open(d.meta).read(), "{oops")

    def test_legacy_results_without_meta_are_not_silently_upgraded(self):
        d = self.mk(rows=[{"idx": 1, "list_idx": 1, "name": "x", "status": "PASS"}])
        r = d.append([res(2)])
        self.assertEqual(r.returncode, 2)
        self.assertFalse(os.path.exists(d.meta))


class ValidatorAcceptsOutput(Base):
    def test_mixed_batch_has_zero_errors_in_new_profile(self):
        d = self.mk()
        batch = [
            res(1, betid=["5001"]),                                                  # 乾淨 PASS，有注單號
            res(2, win=None, before_bal=990.0 - 10, after_bal=990.0 - 10 - 10 + 30),  # win 讀不到 → est_win
            res(3, win=10.0, before_bal=1000.0, after_bal=1000.0),                  # 保本
            res(4, bet_debited=None, bet_record_seen=None),                          # 降級
            res(5, status="LOAD_FAIL", before_bal=None, after_bal=None, bet=None, win=None,
                bet_debited=None, bet_record_seen=None),
            res(6, bet_debited=None, bet_record_seen=True),
        ]
        # 讓餘額鏈連續（第 2、3、6 款的起手餘額接上一款）
        batch[1]["before_bal"] = 990.0 - 10 * 0 - 0
        r = d.append(batch)
        self.assertEqual(r.returncode, 0, r.stderr)
        rc_, rep = d.validate()
        self.assertEqual(rep["profile"], "new")
        self.assertEqual(rep["error_count"], 0, json.dumps(rep["checks"], ensure_ascii=False)[:3000])
        self.assertEqual(rc_, 0)

    def test_validator_would_flag_the_old_tool_shape(self):
        """正對照：舊工具會寫的形狀（PASS 無證據欄、win 與 est_win 並存）在新驗證器下確實是錯，
        證明上面的 0 錯誤不是驗證器瞎了。"""
        d = self.mk(rows=[{"idx": 1, "list_idx": 1, "name": "x", "code": "c", "rounds": 1, "status": "PASS",
                           "before_bal": 100.0, "after_bal": 90.0, "delta": -10.0, "bet": 10.0, "win": 0.0, "est_win": 0.0,
                           "spin_time": "2026-01-01 00:00:01"}], meta={"schema_version": 2})
        rc_, rep = d.validate()
        self.assertGreater(rep["error_count"], 0)
        self.assertEqual(rc_, 1)


def load_make():
    import importlib.util
    spec = importlib.util.spec_from_file_location("make_batch_t", MAKE)
    m = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(m)
    return m


class MakeBatch(Base):
    def setup_make(self, results, n_games=6, tpl="const CODES = __CODES__;\n", meta=None):
        d = self.mk(meta=meta)
        self.glist = os.path.join(d.rd, "list.json")
        json.dump({"games": [{"idx": i, "name": f"G{i}", "code": f"C{i}"} for i in range(1, n_games + 1)]},
                  open(self.glist, "w"))
        self.tpl = os.path.join(d.rd, "t.js")
        open(self.tpl, "w").write(tpl)
        self.out = os.path.join(d.rd, "out.js")
        if results is not None:
            with open(d.games, "w") as f:
                for r in results:
                    f.write(json.dumps(r) + "\n")
        return d

    def make(self, d, *extra):
        return run(MAKE, "--list", self.glist, "--results", d.games, "--template", self.tpl, "--out", self.out, *extra)

    def codes(self):
        txt = open(self.out, encoding="utf-8").read()
        return json.loads(txt[txt.index("= ") + 2: txt.rindex(";")])

    def test_first_run_takes_first_n_and_fills_template(self):
        d = self.setup_make(None)
        r = self.make(d, "-n", "3")
        self.assertEqual(r.returncode, 0, r.stderr)
        self.assertEqual(self.codes(), [["C1", "G1", 1], ["C2", "G2", 2], ["C3", "G3", 3]])
        self.assertIn("剩餘可自動執行 3 款", r.stdout)         # 分母來自清單，不是寫死的款數

    def test_rerun_classification_matrix(self):
        """逐 status 斷言：只有證據相符的 LOAD_FAIL／BET_NOT_PLACED 會被重跑；通過類算已跑；其餘（含未知）排除。"""
        rerun = {"LOAD_FAIL", "BET_NOT_PLACED"}
        clean = set(rc.CLEAN_PASS_STATUSES)
        conditional = set(rc.CONDITIONAL_PASS_STATUSES)
        others = (set(rc.FAIL_STATUSES) - rerun) | {"TOTALLY_UNKNOWN", "", None, 7}
        self.assertEqual(rerun, {"LOAD_FAIL", "BET_NOT_PLACED"})
        m = load_make()
        def g(s):
            return [{"status": s, "bet_debited": False, "bet_record_seen": False}]
        for s in sorted(rerun):
            self.assertEqual(m.classify_game(g(s), True)[0], "rerun", s)
        for s in sorted(clean):
            self.assertEqual(m.classify_game(g(s), True)[0], "done", s)
        for s in sorted(conditional):                      # 下注已成立：不重跑，但要另列出來，不能只算進「已通過」
            self.assertEqual(m.classify_game(g(s), True)[0], "conditional", s)
        for s in sorted(others, key=repr):
            self.assertEqual(m.classify_game(g(s), True)[0], "excluded", repr(s))
        self.assertEqual(m.classify_game([], True)[0], "pending")
        # 多列：任一列可能已下注 → 不重跑；任一列通過 → 已跑
        lf = {"status": "LOAD_FAIL"}
        self.assertEqual(m.classify_game([lf, {"status": "BET_UNCONFIRMED"}], True)[0], "excluded")
        self.assertEqual(m.classify_game([{"status": "BET_UNCONFIRMED"}, lf], True)[0], "excluded")
        self.assertEqual(m.classify_game([lf], True)[0], "rerun")
        self.assertEqual(m.classify_game([lf, {"status": "PASS_ON_RETEST"}], True)[0], "conditional")
        self.assertEqual(m.classify_game([{"status": "PASS_UNSETTLED"}, {"status": "PASS"}], True)[0], "done")

    def test_end_to_end_selection_and_excluded_report(self):
        results = [
            {"idx": 1, "list_idx": 1, "status": "PASS"},
            {"idx": 2, "list_idx": 2, "status": "LOAD_FAIL"},
            {"idx": 3, "list_idx": 3, "status": "BET_UNCONFIRMED"},
            {"idx": 4, "list_idx": 4, "status": "PASS_UNSETTLED"},
            {"idx": 5, "list_idx": 5, "status": "BET_NOT_PLACED", "bet_debited": False, "bet_record_seen": False},
            {"idx": 6, "list_idx": 6, "status": "PASS_PENDING_BO"},
            {"idx": 7, "list_idx": 7, "status": "STUCK_RECOVERED"},
            {"idx": 8, "list_idx": 8, "status": "BRAND_NEW_STATUS"},
        ]
        d = self.setup_make(results, n_games=10, meta={"schema_version": 2})
        r = self.make(d, "-n", "10")
        self.assertEqual(r.returncode, 0, r.stderr)
        self.assertEqual([c[2] for c in self.codes()], [9, 10, 2, 5])     # 未跑 9、10 排前；重跑 2、5；其餘一律不重跑
        out = r.stdout
        self.assertIn("不自動重跑", out)
        self.assertIn("共 3 款", out)                                       # 3、7、8
        for must in ("[BET_UNCONFIRMED] 1 款：list_idx [3]", "[STUCK_RECOVERED] 1 款：list_idx [7]",
                     "[BRAND_NEW_STATUS] 1 款：list_idx [8]"):
            self.assertIn(must, out)
        self.assertIn("附條件通過（不重跑）2", out)
        self.assertIn("[PASS_UNSETTLED] 1 款：list_idx [4]", out)
        self.assertIn("[PASS_PENDING_BO] 1 款：list_idx [6]", out)
        self.assertIn("重跑 2 款", out)

    def test_a_row_existing_does_not_mean_covered(self):
        """有列但狀態是可重跑的 → 要排進待跑（舊工具會因為『有這列』而永遠跳過）。"""
        d = self.setup_make([{"idx": 1, "list_idx": 1, "status": "LOAD_FAIL"}], n_games=2)
        self.make(d, "-n", "2")
        self.assertEqual([c[2] for c in self.codes()], [2, 1])          # 待跑 2 排前；有列但可重跑的 1 仍排進來

    def test_all_done_writes_nothing(self):
        d = self.setup_make([{"idx": i, "list_idx": i, "status": "PASS"} for i in (1, 2)], n_games=2)
        r = self.make(d)
        self.assertEqual(r.returncode, 0)
        self.assertIn("ALL_DONE", r.stdout)
        self.assertFalse(os.path.exists(self.out))

    def test_all_done_but_excluded_remain_is_said_out_loud(self):
        d = self.setup_make([{"idx": 1, "list_idx": 1, "status": "PASS"},
                             {"idx": 2, "list_idx": 2, "status": "STUCK_RECOVERED"}], n_games=2)
        r = self.make(d)
        self.assertIn("ALL_DONE（但仍有不自動重跑的款", r.stdout)

    def test_orphan_rows_and_bad_lines_are_refused(self):
        d = self.setup_make([{"idx": 1, "status": "PASS"}], n_games=2)       # 缺 list_idx
        r = self.make(d)
        self.assertEqual(r.returncode, 2)
        self.assertIn("list_idx", r.stderr)
        self.assertFalse(os.path.exists(self.out))
        d2 = self.setup_make(None, n_games=2)
        open(d2.games, "w").write('{"idx":1,"list_idx":1,"status":"PASS"}\nxx\n')
        self.assertEqual(self.make(d2).returncode, 2)

    def test_missing_placeholder_and_bad_list_are_errors(self):
        d = self.setup_make(None, tpl="no placeholder\n")
        self.assertEqual(self.make(d).returncode, 2)
        d2 = self.setup_make(None)
        json.dump([{"idx": 1, "name": "a"}, {"idx": 1, "name": "b"}], open(self.glist, "w"))
        self.assertEqual(self.make(d2).returncode, 2)

    def test_custom_placeholder(self):
        d = self.setup_make(None, tpl="X = @@LIST@@;\n")
        r = self.make(d, "-n", "1", "--placeholder", "@@LIST@@")
        self.assertEqual(r.returncode, 0, r.stderr)
        self.assertEqual(self.codes(), [["C1", "G1", 1]])


    # ---- 重跑白名單的證據條件（雙審必修 1）----
    def rerun_ids(self, results, n_games=3, meta=None, args=("-n", "10")):
        d = self.setup_make(results, n_games=n_games, meta=meta)
        r = self.make(d, *args)
        self.assertEqual(r.returncode, 0, r.stderr)
        got = [c[2] for c in self.codes()] if os.path.exists(self.out) else []
        return got, r

    def test_red_contradicting_evidence_rows_never_rerun(self):
        """Fable 實測的三種列：有證據矛盾，必須不進重跑，且印出原因。"""
        results = [
            {"idx": 1, "list_idx": 1, "status": "BET_NOT_PLACED", "bet_debited": False,
             "bet_record_seen": True, "betid": ["5001"]},
            {"idx": 2, "list_idx": 2, "status": "LOAD_FAIL", "bet_debited": True, "bet_record_seen": None,
             "betid": ["5002"]},
            {"idx": 3, "list_idx": 3, "status": "BET_NOT_PLACED"},               # 兩欄缺
        ]
        got, r = self.rerun_ids(results, meta={"schema_version": 2})
        self.assertEqual(got, [])
        self.assertIn("ALL_DONE", r.stdout)
        self.assertIn("證據", r.stdout)                                          # 大聲說原因
        for k in (1, 2, 3):
            self.assertIn(str(k), r.stdout)

    def test_bet_not_placed_needs_both_fields_false_on_every_row(self):
        ok = {"status": "BET_NOT_PLACED", "bet_debited": False, "bet_record_seen": False}
        for label, row in (("debited null", dict(ok, bet_debited=None)), ("record null", dict(ok, bet_record_seen=None)),
                           ("debited true", dict(ok, bet_debited=True)), ("record true", dict(ok, bet_record_seen=True)),
                           ("字串 false", dict(ok, bet_debited="false")), ("缺欄", {"status": "BET_NOT_PLACED"})):
            with self.subTest(label):
                got, _ = self.rerun_ids([dict(row, idx=1, list_idx=1)], n_games=1, meta={"schema_version": 2})
                self.assertEqual(got, [])
        got, _ = self.rerun_ids([dict(ok, idx=1, list_idx=1)], n_games=1, meta={"schema_version": 2})
        self.assertEqual(got, [1])                                               # 正對照：兩欄皆 false 才重跑

    def test_load_fail_needs_no_true_evidence_and_empty_betid(self):
        base = {"status": "LOAD_FAIL", "bet_debited": None, "bet_record_seen": None, "betid": None}
        for label, row in (("debited true", dict(base, bet_debited=True)), ("record true", dict(base, bet_record_seen=True)),
                           ("betid", dict(base, betid=["5001"])), ("betid 純量", dict(base, betid="5001"))):
            with self.subTest(label):
                got, _ = self.rerun_ids([dict(row, idx=1, list_idx=1)], n_games=1, meta={"schema_version": 2})
                self.assertEqual(got, [])
        for label, row in (("全 null", base), ("betid 空陣列", dict(base, betid=[])), ("欄位全缺", {"status": "LOAD_FAIL"}),
                           ("兩欄 false", dict(base, bet_debited=False, bet_record_seen=False))):
            with self.subTest(label):
                got, _ = self.rerun_ids([dict(row, idx=1, list_idx=1)], n_games=1, meta={"schema_version": 2})
                self.assertEqual(got, [1])

    def test_load_fail_with_nonnull_delta_is_not_rerun(self):
        got, _ = self.rerun_ids([{"idx": 1, "list_idx": 1, "status": "LOAD_FAIL", "delta": -10.0}], n_games=1,
                                meta={"schema_version": 2})
        self.assertEqual(got, [])         # 第三輪：鍵白名單，LOAD_FAIL 的 delta 非空即不重跑

    def test_old_schema_bet_not_placed_is_never_rerun(self):
        row = {"idx": 1, "list_idx": 1, "status": "BET_NOT_PLACED", "bet_debited": False, "bet_record_seen": False}
        for meta in (None, {"schema_version": 1}, {"brand": "x"}):
            with self.subTest(meta=meta):
                got, r = self.rerun_ids([row], n_games=1, meta=meta)
                self.assertEqual(got, [])
                self.assertIn("舊", r.stdout)
        got, _ = self.rerun_ids([row], n_games=1, meta={"schema_version": 2})
        self.assertEqual(got, [1])

    # ---- 重跑上限、待跑優先（雙審必修 2）----
    def test_retry_cap_and_pending_first(self):
        lf = lambda i, k: {"idx": i, "list_idx": k, "status": "LOAD_FAIL"}
        results = [lf(1, 1), lf(2, 2), lf(3, 3), lf(4, 1), lf(5, 2), lf(6, 3)]
        d = self.setup_make(results, n_games=5, meta={"schema_version": 2})
        r = self.make(d, "-n", "3")
        self.assertEqual(r.returncode, 0, r.stderr)
        self.assertEqual([c[2] for c in self.codes()], [4, 5])
        self.assertIn("重試上限", r.stdout)
        self.assertIn("list_idx [1, 2, 3]", r.stdout)

    def test_pending_goes_before_rerun_even_with_larger_idx(self):
        results = [{"idx": 1, "list_idx": 1, "status": "LOAD_FAIL"}]
        d = self.setup_make(results, n_games=3, meta={"schema_version": 2})
        self.make(d, "-n", "2")
        self.assertEqual([c[2] for c in self.codes()], [2, 3])                    # 重跑款 1 被擠到下一批
        self.make(d, "-n", "3", "--ack-missing-batch", "2,3")
        self.assertEqual([c[2] for c in self.codes()], [2, 3, 1])

    def test_one_retry_allowed_then_capped(self):
        d = self.setup_make([{"idx": 1, "list_idx": 1, "status": "LOAD_FAIL"}], n_games=1, meta={"schema_version": 2})
        self.make(d)
        self.assertEqual([c[2] for c in self.codes()], [1])                       # 1 列：還可重試 1 次
        with open(d.games, "a") as f:
            f.write(json.dumps({"idx": 2, "list_idx": 1, "status": "LOAD_FAIL"}) + "\n")
        os.unlink(self.out)
        r = self.make(d)
        self.assertIn("ALL_DONE", r.stdout)                                        # 2 列：到頂

    # ---- ALL_DONE 清舊腳本（建議 9）----
    def test_all_done_removes_stale_out_file(self):
        d = self.setup_make([{"idx": 1, "list_idx": 1, "status": "PASS"}], n_games=1)
        open(self.out, "w").write("const CODES = [[\"C9\",\"old\",9]];\n")
        r = self.make(d)
        self.assertIn("ALL_DONE", r.stdout)
        self.assertFalse(os.path.exists(self.out))
        self.assertIn("舊", r.stdout)

    # ---- 清單換過（建議 11）----
    def test_stray_list_idx_is_refused(self):
        d = self.setup_make([{"idx": 1, "list_idx": 99, "status": "PASS"}], n_games=2)
        r = self.make(d)
        self.assertEqual(r.returncode, 2)
        self.assertIn("99", r.stderr)
        self.assertFalse(os.path.exists(self.out))

    def test_code_mismatch_with_list_is_refused(self):
        d = self.setup_make([{"idx": 1, "list_idx": 1, "status": "PASS", "code": "OTHER"}], n_games=2)
        r = self.make(d)
        self.assertEqual(r.returncode, 2)
        self.assertIn("code", r.stderr)

    def test_null_code_on_either_side_is_not_a_mismatch(self):
        d = self.setup_make([{"idx": 1, "list_idx": 1, "status": "PASS", "code": None},
                             {"idx": 2, "list_idx": 2, "status": "PASS"}], n_games=3)
        r = self.make(d)
        self.assertEqual(r.returncode, 0, r.stderr)
        d2 = self.setup_make([{"idx": 1, "list_idx": 1, "status": "PASS", "code": "C1"}], n_games=2)
        json.dump({"games": [{"idx": 1, "name": "G1", "code": None}, {"idx": 2, "name": "G2", "code": None}]},
                  open(self.glist, "w"))
        self.assertEqual(self.make(d2).returncode, 0)


    # ---- 第二輪雙審 M1／S1：BET_NOT_PLACED 與 LOAD_FAIL 的更多證據 ----
    def test_red_bet_not_placed_with_betid_never_reruns(self):
        row = {"idx": 1, "list_idx": 1, "status": "BET_NOT_PLACED", "bet_debited": False, "bet_record_seen": False,
               "betid": ["5001"]}
        got, _ = self.rerun_ids([row], n_games=1, meta={"schema_version": 2})
        self.assertEqual(got, [])
        got, _ = self.rerun_ids([dict(row, betid=[])], n_games=1, meta={"schema_version": 2})
        self.assertEqual(got, [1])                                           # 對照

    def test_red_record_count_up_or_immediate_debit_never_reruns(self):
        for st in ("LOAD_FAIL", "BET_NOT_PLACED"):
            base = {"idx": 1, "list_idx": 1, "status": st, "bet_debited": False, "bet_record_seen": False}
            if st == "BET_NOT_PLACED":
                base.update(rec_count_before=3, rec_count_after=3, before_bal=1000.0, bet=10.0, immediate_bal=1000.0)
            for label, kw in (("rec 增加", {"rec_count_after": 4}), ("immediate 已扣", {"immediate_bal": 990.0})):
                with self.subTest(st=st, label=label):
                    got, r = self.rerun_ids([dict(base, **kw)], n_games=1, meta={"schema_version": 2})
                    self.assertEqual(got, [])
                    self.assertIn("證據不符", r.stdout)
            with self.subTest(st=st, label="對照"):
                got, _ = self.rerun_ids([base], n_games=1, meta={"schema_version": 2})
                self.assertEqual(got, [1])

    # ---- M3c：上一批腳本的款在結果檔完全沒列 → 停 ----
    def test_missing_previous_batch_stops_until_appended_or_acked(self):
        d = self.setup_make(None, n_games=4)
        self.assertEqual(self.make(d, "-n", "2").returncode, 0)
        r = self.make(d, "-n", "2")
        self.assertEqual(r.returncode, 2)
        self.assertIn("[1, 2]", r.stderr)
        self.assertIn("append", r.stderr)
        r = self.make(d, "-n", "2", "--ack-missing-batch", "1,2")
        self.assertEqual(r.returncode, 0, r.stderr)
        self.assertIn("放行", r.stdout)
        with open(d.games, "w") as f:                            # 對照：款都已有列就不擋
            for i in (1, 2):
                f.write(json.dumps({"idx": i, "list_idx": i, "status": "PASS"}) + "\n")
        self.assertEqual(self.make(d, "-n", "2").returncode, 0)

    def test_partial_append_still_stops_for_the_missing_one(self):
        d = self.setup_make(None, n_games=4)
        self.make(d, "-n", "2")
        with open(d.games, "w") as f:
            f.write(json.dumps({"idx": 1, "list_idx": 1, "status": "PASS"}) + "\n")
        r = self.make(d, "-n", "2")
        self.assertEqual(r.returncode, 2)
        self.assertIn("[2]", r.stderr)

    # ---- 送審前收斂 1：重試批被拒收／遺失（款已有舊列）也要擋；sidecar 綁結果檔不綁 --out ----
    def test_rerun_batch_not_appended_stops_next_make(self):
        d = self.setup_make([{"idx": 1, "list_idx": 1, "status": "LOAD_FAIL"}], n_games=1, meta={"schema_version": 2})
        r = self.make(d)
        self.assertEqual([c[2] for c in self.codes()], [1])                 # 排它重試
        r = self.make(d)                                                    # 沒 append 就再跑
        self.assertEqual(r.returncode, 2, r.stdout + r.stderr)
        self.assertIn("[1]", r.stderr)
        self.assertEqual(self.make(d, "--ack-missing-batch", "1").returncode, 0)
        with open(d.games, "a") as f:                                       # 對照：append 了新列（idx 更大）就放行
            f.write(json.dumps({"idx": 2, "list_idx": 1, "status": "LOAD_FAIL"}) + "\n")
        r = self.make(d)
        self.assertEqual(r.returncode, 0, r.stderr)                         # 此時該款到上限 → ALL_DONE，不被擋

    def test_sidecar_binds_to_results_not_out_name(self):
        d = self.setup_make(None, n_games=4)
        self.assertEqual(self.make(d, "-n", "2").returncode, 0)
        other = os.path.join(d.rd, "batch2.js")
        r = run(MAKE, "--list", self.glist, "--results", d.games, "--template", self.tpl, "--out", other, "-n", "2")
        self.assertEqual(r.returncode, 2, r.stdout)
        self.assertFalse(os.path.exists(other))

    # ---- S5／S6／S8 ----
    def test_out_must_not_alias_inputs(self):
        d = self.setup_make(None, n_games=2)
        for target in (self.tpl, self.glist, d.games):
            with self.subTest(target=os.path.basename(target)):
                before = open(target).read() if os.path.exists(target) else None
                r = run(MAKE, "--list", self.glist, "--results", d.games, "--template", self.tpl, "--out", target)
                self.assertEqual(r.returncode, 2)
                self.assertEqual(open(target).read() if os.path.exists(target) else None, before)

    def test_missing_results_is_announced_and_missing_out_dir_is_clean_error(self):
        d = self.setup_make(None, n_games=2)
        r = self.make(d)
        self.assertIn("結果檔不存在", r.stdout)
        r = run(MAKE, "--list", self.glist, "--results", d.games, "--template", self.tpl,
                "--out", os.path.join(d.rd, "nodir", "o.js"))
        self.assertEqual(r.returncode, 2)
        self.assertNotIn("Traceback", r.stderr)


    # ---- 第三輪：身分錨定在 report-dir ----
    def run_make(self, d, *extra, results=None, lst=None, out=None, n="3"):
        return run(MAKE, "--list", lst or self.glist, "--results", results or d.games, "--template", self.tpl,
                   "--out", out or self.out, "-n", n, *extra)

    def test_state_file_lives_in_report_dir_with_identity(self):
        d = self.setup_make(None, n_games=4)
        self.assertEqual(self.make(d, "-n", "2").returncode, 0)
        st = json.load(open(os.path.join(d.rd, "make_batch.state.json")))
        self.assertEqual(st["results"], "games.jsonl")
        self.assertEqual(st["list_idx"], [1, 2])
        self.assertEqual(st["max_idx"], 0)
        self.assertTrue(st["list_fingerprint"])

    def test_renumbered_list_with_null_codes_is_refused(self):
        d = self.setup_make(None, n_games=3)
        json.dump({"games": [{"idx": i, "name": f"G{i}", "code": None} for i in (1, 2, 3)]}, open(self.glist, "w"))
        self.assertEqual(self.make(d, "-n", "3").returncode, 0)
        with open(d.games, "w") as f:
            for i in (1, 2, 3):
                f.write(json.dumps({"idx": i, "list_idx": i, "status": "PASS"}) + "\n")
        json.dump({"games": [{"idx": 7 - i, "name": f"G{i}", "code": None} for i in (1, 2, 3)]}, open(self.glist, "w"))
        r = self.make(d, "-n", "3")
        self.assertEqual(r.returncode, 2, r.stdout)
        self.assertIn("新的 run 目錄", r.stderr)

    def test_renumbered_list_with_codes_is_refused(self):
        d = self.setup_make(None, n_games=3)
        self.make(d, "-n", "3")
        with open(d.games, "w") as f:
            for i in (1, 2, 3):
                f.write(json.dumps({"idx": i, "list_idx": i, "status": "PASS", "code": f"C{i}"}) + "\n")
        json.dump({"games": [{"idx": 7 - i, "name": f"G{i}", "code": f"C{i}"} for i in (1, 2, 3)]}, open(self.glist, "w"))
        self.assertEqual(self.make(d, "-n", "3").returncode, 2)

    def test_fingerprint_alone_catches_renamed_or_extended_list(self):
        """只有指紋能抓到的換清單：idx／code 都對得上，但名稱變了或多了款。"""
        d = self.setup_make(None, n_games=3)
        self.assertEqual(self.make(d, "-n", "1").returncode, 0)
        with open(d.games, "w") as f:
            f.write(json.dumps({"idx": 1, "list_idx": 1, "status": "PASS", "code": "C1"}) + "\n")
        json.dump({"games": [{"idx": i, "name": f"Renamed{i}", "code": f"C{i}"} for i in (1, 2, 3)]}, open(self.glist, "w"))
        r = self.make(d, "-n", "1")
        self.assertEqual(r.returncode, 2, r.stdout)
        self.assertIn("新的 run 目錄", r.stderr)
        json.dump({"games": [{"idx": i, "name": f"G{i}", "code": f"C{i}"} for i in (1, 2, 3, 4)]}, open(self.glist, "w"))
        self.assertEqual(self.make(d, "-n", "1").returncode, 2)
        json.dump({"games": [{"idx": i, "name": f"G{i}", "code": f"C{i}"} for i in (1, 2, 3)]}, open(self.glist, "w"))
        self.assertEqual(self.make(d, "-n", "1").returncode, 0)        # 對照：清單還原就放行

    def test_duplicate_non_null_codes_in_list_are_refused(self):
        d = self.setup_make(None, n_games=2)
        json.dump({"games": [{"idx": 1, "name": "a", "code": "X"}, {"idx": 2, "name": "b", "code": "X"}]}, open(self.glist, "w"))
        r = self.make(d)
        self.assertEqual(r.returncode, 2)
        self.assertIn("code", r.stderr)
        json.dump({"games": [{"idx": 1, "name": "a", "code": None}, {"idx": 2, "name": "b", "code": None}]}, open(self.glist, "w"))
        self.assertEqual(self.make(d).returncode, 0)                     # 對照：null 不算重複

    def test_results_typo_or_other_file_after_first_batch_is_refused(self):
        d = self.setup_make(None, n_games=4)
        self.make(d, "-n", "2")
        r = self.run_make(d, results=os.path.join(d.rd, "game.jsonl"))              # 打錯檔名（不存在）
        self.assertEqual(r.returncode, 2)
        other = os.path.join(d.rd, "other.jsonl")
        open(other, "w").write(json.dumps({"idx": 1, "list_idx": 1, "status": "PASS"}) + "\n")
        r = self.run_make(d, results=other)                                           # 另一個存在的檔
        self.assertEqual(r.returncode, 2)
        self.assertIn("games.jsonl", r.stderr)

    def test_missing_results_is_first_batch_only_when_dir_is_pristine(self):
        d = self.setup_make(None, n_games=2)
        self.assertEqual(self.make(d).returncode, 0)                                  # 乾淨目錄：第一批
        d2 = self.setup_make(None, n_games=2, meta={"schema_version": 2})
        r = self.make(d2)
        self.assertEqual(r.returncode, 2)                                             # 有 run-meta 卻沒結果檔
        self.assertIn("結果檔", r.stderr)

    def test_results_symlink_to_same_file_is_same_identity_but_other_dir_is_refused(self):
        d = self.setup_make([{"idx": 1, "list_idx": 1, "status": "PASS"}], n_games=3)
        self.make(d, "-n", "2")
        alias = os.path.join(d.rd, "alias.jsonl")
        os.symlink(d.games, alias)
        r = self.run_make(d, results=alias)                                           # realpath 相同 → 同一身分
        self.assertNotIn("Traceback", r.stderr)
        elsewhere = self.mk()
        os.symlink(d.games, os.path.join(elsewhere.rd, "games.jsonl"))
        r = self.run_make(d, "--report-dir", elsewhere.rd, results=os.path.join(elsewhere.rd, "games.jsonl"))
        self.assertEqual(r.returncode, 2)                                             # realpath 不在 report-dir 內

    def test_out_must_not_alias_runmeta_or_state(self):
        d = self.setup_make(None, n_games=2, meta={"schema_version": 2})
        open(d.games, "w").write(json.dumps({"idx": 1, "list_idx": 1, "status": "PASS"}) + "\n")
        for target in (os.path.join(d.rd, "run-meta.json"), os.path.join(d.rd, "make_batch.state.json")):
            with self.subTest(target=os.path.basename(target)):
                open(target, "w").write('{"schema_version": 2}')
                before = open(target).read()
                r = self.run_make(d, out=target)
                self.assertEqual(r.returncode, 2)
                self.assertEqual(open(target).read(), before)
                os.unlink(target) if target.endswith("state.json") else None
        # symlink 指到輸入檔也算同路徑
        link = os.path.join(d.rd, "lnk.js")
        os.symlink(self.tpl, link)
        self.assertEqual(self.run_make(d, out=link).returncode, 2)

    def test_stale_out_is_deleted_on_any_exit_2(self):
        d = self.setup_make(None, n_games=4)
        self.make(d, "-n", "2")                                  # 寫出 out 與 state
        self.assertTrue(os.path.exists(self.out))
        r = self.make(d, "-n", "2")                               # 上一批沒 append → 退出 2
        self.assertEqual(r.returncode, 2)
        self.assertFalse(os.path.exists(self.out))                # 舊腳本不得留著被誤執行
        self.assertIn("已刪除", r.stdout)

    def test_ack_requires_exact_list_of_missing(self):
        d = self.setup_make(None, n_games=4)
        self.make(d, "-n", "2")
        for bad in ("1", "1,2,3", "2,1,9", "abc", ""):
            with self.subTest(bad=bad):
                self.assertEqual(self.make(d, "-n", "2", "--ack-missing-batch", bad).returncode, 2)
        r = self.make(d, "-n", "2", "--ack-missing-batch", "2,1")
        self.assertEqual(r.returncode, 0, r.stderr)                # 順序無關、集合相等才放行
        self.assertIn("[1, 2]", r.stdout)

    def test_state_is_written_before_out(self):
        d = self.setup_make(None, n_games=2)
        os.makedirs(os.path.join(d.rd, "dirasout.js"))            # --out 是目錄 → 寫 out 會失敗
        r = self.run_make(d, out=os.path.join(d.rd, "dirasout.js"))
        self.assertNotEqual(r.returncode, 0)


class DocsStateKnownRisks(unittest.TestCase):
    def test_known_risk_is_written_where_users_read_it(self):
        for rel in ("docs/batch-script-skeleton.md", "scripts/batch/append_batch.py"):
            with open(os.path.join(ROOT, rel), encoding="utf-8") as f:
                txt = f.read()
            with self.subTest(rel):
                self.assertIn("少錢也會被當成上一款輸局", txt)
                self.assertIn("arith_settle", txt)
                self.assertIn("後台對帳", txt)

    def test_skeleton_states_one_round_per_row_and_lost_return_rule(self):
        with open(os.path.join(ROOT, "docs/batch-script-skeleton.md"), encoding="utf-8") as f:
            txt = f.read()
        for must in ("一輪一列", "不要直接重跑", "after ≈ before − bet", "錯誤說明另放"):
            self.assertIn(must, txt)

    def test_skill_6_5_matches_tool_policy(self):
        with open(os.path.join(ROOT, ".claude/skills/test-game-brand/SKILL.md"), encoding="utf-8") as f:
            txt = f.read()
        i = txt.index("### 6.5")
        sec = txt[i: txt.index("### 7.", i)]
        self.assertIn("`STUCK_RECOVERED` **不自動重試**", sec)
        self.assertNotIn("`LOAD_FAIL` / `STUCK_RECOVERED`", sec)
        self.assertIn("retest_of", sec)


class NoHardcodedRunConstants(unittest.TestCase):
    def test_tools_carry_no_run_specific_constants(self):
        import re
        for path in (APPEND, MAKE):
            with open(path, encoding="utf-8") as f:
                src = f.read()
            for pat in (r"/\s*(?:50|245|242)\b", r"games-run\.jsonl", r"NT\$\d", r"\b8[0-9]s\b", r"#PlaceBetBtn",
                        r"LAUNCH_FAILED", r"NO_DEBIT"):
                self.assertIsNone(re.search(pat, src), (os.path.basename(path), pat))


if __name__ == "__main__":
    unittest.main()
