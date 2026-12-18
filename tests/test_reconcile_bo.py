# -*- coding: utf-8 -*-
"""PR-B 測試：reconcile_bo.py 對帳計算。純標準庫 unittest，合成資料（遊戲 A/B/C、單號 X0001…）。

執行：uv run python -m unittest discover -s tests
每個規則各有必紅（該抓的壞資料要被抓）與必綠（正常資料不誤報）樣本。
"""
import json
import os
import subprocess
import sys
import tempfile
import unittest

ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), ".."))
SCRIPT = os.path.join(ROOT, ".claude", "skills", "test-game-brand", "reconcile_bo.py")


def bo(betid, valid=10, wl=-10, ba=None, game="GameA", rnd=None, **kw):
    r = {"betid": betid, "game": game, "bet_time": "2026-01-01 00:00:00", "round": rnd,
         "bet_amount": valid if ba is None else ba, "valid_bet": valid, "winlose": wl}
    r.update(kw)
    return r


def gm(idx, ids, bet=10, delta=-10, status="PASS", name=None, origin="bo_betid", **kw):
    g = {"idx": idx, "name": name or f"Game{idx}", "status": status, "bet": bet, "delta": delta,
         "rounds_count": 1 if not isinstance(ids, list) else len(ids)}
    if origin:
        g[origin] = ids
    g.update(kw)
    return g


class Case:
    def __init__(self, games, bo_rows, meta=None, raw_bo_lines=(), raw_games_lines=(), write_meta=True):
        self.tmp = tempfile.TemporaryDirectory()
        self.rd = self.tmp.name
        os.makedirs(os.path.join(self.rd, "backoffice"))
        with open(os.path.join(self.rd, "games.jsonl"), "w", encoding="utf-8") as f:
            for g in games:
                f.write(json.dumps(g, ensure_ascii=False) + "\n")
            for ln in raw_games_lines:
                f.write(ln + "\n")
        with open(os.path.join(self.rd, "backoffice", "bo-rows.jsonl"), "w", encoding="utf-8") as f:
            for r in bo_rows:
                f.write(json.dumps(r, ensure_ascii=False) + "\n")
            for ln in raw_bo_lines:
                f.write(ln + "\n")
        if write_meta:
            n = len([r for r in bo_rows if not any(w in str(v) for v in r.values() for w in ("小計", "總計"))])
            with open(os.path.join(self.rd, "backoffice", "bo-meta.json"), "w") as f:
                json.dump(meta if meta is not None else {"page_total": n + len(raw_bo_lines)}, f)

    def run(self):
        p = subprocess.run([sys.executable, SCRIPT, self.rd], capture_output=True, text=True)
        self.proc = p
        out = os.path.join(self.rd, "backoffice", "reconcile-calc.json")
        self.R = None
        if os.path.isfile(out):
            with open(out, encoding="utf-8") as f:
                self.R = json.load(f)
        return self

    def close(self):
        self.tmp.cleanup()


def sc(games, bo_rows, **kw):
    c = Case(games, bo_rows, **kw).run()
    return c


def ten_main_seven_sub(sub_round=True, placeholder=None):
    # 前 7 款各帶一張子單（+2）：該款玩家淨額 -10+2 = -8
    games = [gm(i, f"X{i:04d}", delta=-8 if i <= 7 else -10) for i in range(1, 11)]
    bos = []
    for i in range(1, 11):
        rnd = placeholder or f"R{i:03d}"
        bos.append(bo(f"X{i:04d}", rnd=rnd))
    # 7 張子單：掛在局號 R001..R007，輸贏 +2 合計 14；games delta 要吃進去
    for i in range(1, 8):
        rnd = placeholder or (f"R{i:03d}" if sub_round else None)
        bos.append(bo(f"S{i:04d}", valid=0, wl=2, ba=0, rnd=rnd))
    return games, bos


class TestSubOrders(unittest.TestCase):
    def test_ten_main_seven_sub_all_green(self):
        games, bos = ten_main_seven_sub()
        c = sc(games, bos)
        try:
            R = c.R
            self.assertEqual(c.proc.returncode, 0, c.proc.stderr)
            self.assertEqual(R["matched"]["count"], 10)
            self.assertEqual(R["sub_restored"]["count"], 7)
            self.assertEqual(R["sub_unrestored"]["count"], 0)
            self.assertEqual(R["extra_in_bo"]["count"], 0)
            self.assertTrue(R["amounts"]["A1"]["ok"])
            self.assertTrue(R["amounts"]["A2"]["ok"])
            self.assertTrue(R["all_reconciled"], R["blockers"])
        finally:
            c.close()

    def test_sub_without_round_unrestored(self):
        games, bos = ten_main_seven_sub(sub_round=False)
        c = sc(games, bos)
        try:
            R = c.R
            self.assertEqual(R["sub_unrestored"]["count"], 7)
            self.assertEqual(R["sub_restored"]["count"], 0)
            self.assertEqual(R["extra_in_bo"]["count"], 0)
            self.assertFalse(R["all_reconciled"])
            self.assertFalse(R["amounts"]["A2"]["ok"])
            self.assertEqual(R["sub_unrestored"]["items"][0]["reason"], "無局號")
            self.assertTrue(any("子注單" in n for n in R["amounts"]["notes"]))
        finally:
            c.close()

    def test_placeholder_round_not_restored(self):
        games, bos = ten_main_seven_sub(placeholder="PLACEHOLDER")
        c = sc(games, bos)
        try:
            R = c.R
            self.assertEqual(R["sub_unrestored"]["count"], 7)
            self.assertEqual(R["sub_restored"]["count"], 0)
            self.assertFalse(R["all_reconciled"])
        finally:
            c.close()


class TestBoRoundKeyNames(unittest.TestCase):
    """後台標準檔局號：round_id 正名與 round 別名兩種寫法，子單都要真的掛回主單。"""

    def _rewrite(self, bos, key):
        out = []
        for r in bos:
            r = dict(r)
            v = r.pop("round", None)
            if key == "round_id" or v is not None:
                r[key] = v
            out.append(r)
        return out

    def test_both_spellings_restore_subs(self):
        for key in ("round_id", "round"):
            games, bos = ten_main_seven_sub()
            c = sc(games, self._rewrite(bos, key))
            try:
                self.assertEqual(c.R["sub_restored"]["count"], 7, key)
                self.assertEqual(c.R["sub_unrestored"]["count"], 0, key)
                self.assertTrue(c.R["all_reconciled"], (key, c.R["blockers"]))
            finally:
                c.close()

    def test_wrong_key_does_not_restore(self):                       # 必紅對照：局號寫在不認得的欄名 → 掛不回
        games, bos = ten_main_seven_sub()
        c = sc(games, self._rewrite(bos, "roundX"))
        try:
            self.assertEqual(c.R["sub_restored"]["count"], 0)
            self.assertFalse(c.R["all_reconciled"])
        finally:
            c.close()


class TestAmounts(unittest.TestCase):
    def test_bet_amount_zero_valid_nonzero(self):
        c = sc([gm(1, "X0001", bet=0.2, delta=-0.2)], [bo("X0001", valid=0.2, wl=-0.2, ba=0)])
        try:
            R = c.R
            self.assertTrue(R["amounts"]["A1"]["ok"])
            self.assertEqual(len(R["platform_bug_zero_bet_amount"]), 1)
            self.assertTrue(R["all_reconciled"], R["blockers"])
            self.assertFalse(R["amounts"]["bet_amount_column"]["affects_verdict"])
        finally:
            c.close()

    def test_a1_mismatch_red(self):
        c = sc([gm(1, "X0001", bet=10)], [bo("X0001", valid=9, wl=-10)])
        try:
            self.assertFalse(c.R["amounts"]["A1"]["ok"])
            self.assertFalse(c.R["all_reconciled"])
        finally:
            c.close()

    def test_a2_includes_restored_sub(self):
        # 一主單 + 已掛回子單：games delta 含子單
        c = sc([gm(1, "X0001", bet=10, delta=-8)],
               [bo("X0001", rnd="R1"), bo("S0001", valid=0, wl=2, ba=0, rnd="R1")])
        try:
            self.assertTrue(c.R["amounts"]["A2"]["ok"], c.R["amounts"])
            self.assertTrue(c.R["all_reconciled"], c.R["blockers"])
        finally:
            c.close()


class TestSubtotalAndCount(unittest.TestCase):
    def _rows(self):
        return [gm(1, "X0001")], [bo("X0001")]

    def test_subtotal_excluded_and_count_match(self):
        games, rows = self._rows()
        rows.append({"betid": "", "game": "小計", "bet_amount": "10", "valid_bet": "10", "winlose": "-10"})
        rows.append({"betid": None, "game": "總計", "bet_amount": "10", "valid_bet": "10", "winlose": "-10"})
        c = sc(games, rows, meta={"page_total": 1})
        try:
            R = c.R
            self.assertEqual(R["bo"]["subtotal_excluded"], 2)
            self.assertEqual(R["bo"]["rows_after_filter"], 1)
            self.assertEqual(R["bo"]["count_check"], "match")
            self.assertEqual(R["extra_in_bo"]["count"], 0)
            self.assertTrue(R["all_reconciled"], R["blockers"])
        finally:
            c.close()

    def test_page_total_mismatch(self):
        games, rows = self._rows()
        c = sc(games, rows, meta={"page_total": 5})
        try:
            self.assertEqual(c.R["bo"]["count_check"], "mismatch")
            self.assertFalse(c.R["all_reconciled"])
        finally:
            c.close()

    def test_page_total_null_unverified(self):
        games, rows = self._rows()
        c = sc(games, rows, meta={"page_total": None})
        try:
            self.assertEqual(c.R["bo"]["count_check"], "unverified")
            self.assertFalse(c.R["all_reconciled"])
        finally:
            c.close()

    def test_no_betid_non_subtotal_red(self):
        games, rows = self._rows()
        rows.append({"betid": "", "game": "GameB", "bet_amount": "5", "valid_bet": "5", "winlose": "-5"})
        c = sc(games, rows, meta={"page_total": 2})
        try:
            R = c.R
            self.assertEqual(len(R["no_betid_rows"]), 1)
            self.assertEqual(R["classes"]["main"]["count"], 1)
            self.assertFalse(R["all_reconciled"])
        finally:
            c.close()


class TestZeroAmount(unittest.TestCase):
    def test_bet_type_2_is_void(self):
        c = sc([gm(1, "X0001", bet=0, delta=0)], [bo("X0001", valid=0, wl=0, ba=10, bet_type=2)])
        try:
            R = c.R
            self.assertEqual(R["classes"]["void"]["count"], 1)
            self.assertEqual(R["matched"]["void"], 1)
            self.assertEqual(R["extra_in_bo"]["count"], 0)
            self.assertTrue(R["all_reconciled"], R["blockers"])
        finally:
            c.close()

    def test_state_cancel_is_void(self):
        c = sc([gm(1, "X0001", bet=0, delta=0)], [bo("X0001", valid=0, wl=0, ba=10, state="已取消")])
        try:
            self.assertEqual(c.R["classes"]["void"]["count"], 1)
        finally:
            c.close()

    def test_void_unmatched_is_extra(self):
        c = sc([gm(1, "X0001")], [bo("X0001"), bo("X0002", valid=0, wl=0, ba=10, state="不結算")])
        try:
            self.assertEqual(c.R["extra_in_bo"]["count"], 1)
        finally:
            c.close()

    def test_no_discriminator_unknown_not_extra(self):
        c = sc([gm(1, "X0001")], [bo("X0001"), bo("X0002", valid=0, wl=0, ba=10)])
        try:
            R = c.R
            self.assertEqual(R["classes"]["zero_unknown"]["count"], 1)
            self.assertEqual(R["extra_in_bo"]["count"], 0)
            self.assertEqual(R["classes"]["void"]["count"], 0)
            self.assertFalse(R["all_reconciled"])
        finally:
            c.close()


class TestJoinKey(unittest.TestCase):
    def test_betid_only_not_found_is_unconfirmed_not_missing(self):
        c = sc([gm(1, "G999", origin="betid")], [bo("X0001")], meta={"page_total": 1})
        try:
            R = c.R
            self.assertEqual(R["missing_in_bo"]["count"], 0)
            self.assertEqual(R["unconfirmed_origin"]["count"], 1)
            self.assertFalse(R["all_reconciled"])
        finally:
            c.close()

    def test_betid_only_found_is_matched(self):
        c = sc([gm(1, "X0001", origin="betid")], [bo("X0001")])
        try:
            self.assertEqual(c.R["matched"]["count"], 1)
            self.assertEqual(c.R["unconfirmed_origin"]["count"], 0)
        finally:
            c.close()

    def test_bo_betid_not_found_is_missing(self):
        c = sc([gm(1, "X9999")], [bo("X0001")], meta={"page_total": 1})
        try:
            self.assertEqual(c.R["missing_in_bo"]["count"], 1)
            self.assertEqual(c.R["extra_in_bo"]["count"], 1)
        finally:
            c.close()

    def test_empty_list_is_no_betid(self):
        c = sc([gm(1, [], origin="betid")], [bo("X0001")], meta={"page_total": 1})
        try:
            R = c.R
            self.assertEqual(R["missing_in_bo"]["count"], 1)
            self.assertEqual(R["unconfirmed_origin"]["count"], 0)
        finally:
            c.close()

    def test_comma_and_space_normalized(self):
        c = sc([gm(1, "X 1,234")], [bo("X1234")])
        try:
            self.assertEqual(c.R["matched"]["count"], 1)
            self.assertEqual(c.R["missing_in_bo"]["count"], 0)
        finally:
            c.close()
        c = sc([gm(1, "X1234")], [bo("X1,234 ")])
        try:
            self.assertEqual(c.R["matched"]["count"], 1)
        finally:
            c.close()

    def test_non_passing_booked_not_extra(self):
        games = [gm(1, "X0001"), gm(2, "X0002", status="SPIN_NO_DELTA", bet=0, delta=0)]
        c = sc(games, [bo("X0001"), bo("X0002")])
        try:
            R = c.R
            self.assertEqual(R["extra_in_bo"]["count"], 0)
            self.assertEqual(R["not_passing_booked"]["count"], 1)
        finally:
            c.close()


class TestRounds(unittest.TestCase):
    def test_rounds_ten_found_eight_mismatch(self):
        ids = [f"X{i:04d}" for i in range(1, 11)]
        g = gm(1, ids, bet=100, delta=-80)
        g["rounds_count"] = 10
        c = sc([g], [bo(i, rnd=f"R{i}") for i in ids[:8]])
        try:
            R = c.R
            self.assertEqual(R["rounds_mismatch"]["count"], 1)
            self.assertEqual(R["rounds_mismatch"]["items"][0]["found_in_bo"], 8)
            self.assertFalse(R["all_reconciled"])
        finally:
            c.close()

    def test_rounds_ten_found_ten_ok(self):
        ids = [f"X{i:04d}" for i in range(1, 11)]
        g = gm(1, ids, bet=100, delta=-100)
        c = sc([g], [bo(i, rnd=f"R{i}") for i in ids])
        try:
            R = c.R
            self.assertEqual(R["rounds_mismatch"]["count"], 0)
            self.assertTrue(R["all_reconciled"], R["blockers"])
        finally:
            c.close()

    def test_rounds_unknown_counted(self):
        g = gm(1, "X0001")
        del g["rounds_count"]
        c = sc([g], [bo("X0001")])
        try:
            self.assertEqual(c.R["rounds_unknown"]["count"], 1)
        finally:
            c.close()


class TestNewSchemaRounds(unittest.TestCase):
    """新 schema：整數 rounds／一輪一行 round 也要讓「輪數不符擋全平」生效。"""

    def _case(self, g, rows):
        c = sc([g], rows)
        self.addCleanup(c.close)
        return c.R

    def test_int_rounds_mismatch_blocks(self):                       # 必紅
        g = gm(1, ["X1", "X2"], bet=20, delta=-20)
        del g["rounds_count"]
        g["rounds"] = 3
        R = self._case(g, [bo("X1"), bo("X2")])
        self.assertEqual(R["rounds_mismatch"]["count"], 1)
        self.assertEqual(R["rounds_unknown"]["count"], 0)
        self.assertFalse(R["all_reconciled"])

    def test_int_rounds_match_ok(self):                              # 必綠
        g = gm(1, ["X1", "X2"], bet=20, delta=-20)
        del g["rounds_count"]
        g["rounds"] = 2
        R = self._case(g, [bo("X1"), bo("X2")])
        self.assertEqual(R["rounds_mismatch"]["count"], 0)
        self.assertEqual(R["rounds_unknown"]["count"], 0)
        self.assertTrue(R["all_reconciled"], R["blockers"])

    def test_per_round_row_two_ids_blocks(self):                     # 必紅：逐輪列一列兩單號
        g = gm(1, ["X1", "X2"], bet=20, delta=-20)
        del g["rounds_count"]
        g["round"] = 1
        R = self._case(g, [bo("X1"), bo("X2")])
        self.assertEqual(R["rounds_mismatch"]["count"], 1)
        self.assertFalse(R["all_reconciled"])

    def test_per_round_row_one_id_ok(self):                          # 必綠
        g = gm(1, "X1")
        del g["rounds_count"]
        g["round"] = 4
        R = self._case(g, [bo("X1")])
        self.assertEqual(R["rounds_mismatch"]["count"], 0)
        self.assertEqual(R["rounds_unknown"]["count"], 0)
        self.assertTrue(R["all_reconciled"], R["blockers"])

    def test_bad_rounds_and_legacy_round_id_value(self):
        g = gm(1, "X1")
        del g["rounds_count"]
        g["rounds"] = "3"
        self.assertEqual(self._case(g, [bo("X1")])["rounds_parse_failures"]["count"], 1)
        g2 = gm(1, "X1")
        del g2["rounds_count"]
        g2["round"] = 123456789                                      # 舊資料把局號寫在 round：照舊視為未知，不當輪序
        self.assertEqual(self._case(g2, [bo("X1")])["rounds_unknown"]["count"], 1)

    def test_bo_round_id_canonical_and_round_alias(self):
        for key in ("round_id", "round"):
            sub = bo("S1", valid=0, wl=0, ba=0, state="x")
            sub.pop("round", None)
            sub[key] = "R1"
            main = bo("M1", rnd=None)
            main[key] = "R1"
            c = sc([gm(1, "M1")], [main, sub])
            self.addCleanup(c.close)
            self.assertIsNotNone(c.R, key)
            self.assertEqual(c.proc.returncode, 0, c.proc.stderr)
        both = bo("M1")
        both["round_id"] = "R1"
        both["round"] = "R2"                                         # 正名與別名同列不同值＝歧義，非零退出
        c = sc([gm(1, "M1")], [both])
        self.addCleanup(c.close)
        self.assertNotEqual(c.proc.returncode, 0)


class TestNumbers(unittest.TestCase):
    def test_comma_and_plus_parsed(self):
        c = sc([gm(1, "X0001", bet=1234.5, delta=2)],
               [bo("X0001", valid="1,234.5", wl="+2", ba="1,234.5")])
        try:
            R = c.R
            self.assertEqual(R["number_parse_failures"], [])
            self.assertTrue(R["amounts"]["A1"]["ok"])
            self.assertTrue(R["amounts"]["A2"]["ok"])
        finally:
            c.close()

    def test_unparsable_counted_not_zero(self):
        c = sc([gm(1, "X0001"), gm(2, "X0002")], [bo("X0001"), bo("X0002", valid="abc", wl=0, ba=10)])
        try:
            R = c.R
            self.assertEqual(len(R["number_parse_failures"]), 1)
            self.assertEqual(R["number_parse_failures"][0]["field"], "valid_bet")
            # 不可被當 0 歸進「不結算」或 sub
            self.assertEqual(R["classes"]["void"]["count"], 0)
            self.assertEqual(R["classes"]["zero_unknown"]["count"], 0)
            self.assertFalse(R["all_reconciled"])
        finally:
            c.close()


class TestStuckN1(unittest.TestCase):
    def test_extra_same_name_as_stuck(self):
        games = [gm(1, "X0001"), gm(2, None, status="STUCK_RECOVERED", name="GameZ", bet=0, delta=0,
                                    origin=None)]
        c = sc(games, [bo("X0001"), bo("X0002", game="GameZ", wl=-5)])
        try:
            R = c.R
            self.assertEqual(R["extra_in_bo"]["count"], 1)
            self.assertEqual(R["suspected_stuck_debited"]["count"], 1)
            self.assertFalse(R["all_reconciled"])
        finally:
            c.close()

    def test_extra_other_name_not_flagged(self):
        games = [gm(1, "X0001"), gm(2, None, status="STUCK_RECOVERED", name="GameZ", bet=0, delta=0,
                                    origin=None)]
        c = sc(games, [bo("X0001"), bo("X0002", game="GameQ")])
        try:
            self.assertEqual(c.R["extra_in_bo"]["count"], 1)
            self.assertEqual(c.R["suspected_stuck_debited"]["count"], 0)
        finally:
            c.close()


class TestFatalAndBadLines(unittest.TestCase):
    def test_missing_required_column_exits_nonzero(self):
        rows = [{"betid": "X0001", "game": "GameA", "winlose": -10, "bet_amount": 10}]  # 缺 valid_bet
        c = sc([gm(1, "X0001")], rows)
        try:
            self.assertNotEqual(c.proc.returncode, 0)
            self.assertIn("valid_bet", c.proc.stderr)
            self.assertIsNone(c.R)
        finally:
            c.close()

    def test_alias_ambiguity_exits_nonzero(self):
        r = bo("X0001")
        r["有效投注"] = 99  # 與 valid_bet=10 衝突
        c = sc([gm(1, "X0001")], [r])
        try:
            self.assertNotEqual(c.proc.returncode, 0)
            self.assertIn("歧義", c.proc.stderr)
        finally:
            c.close()

    def test_alias_same_value_ok(self):
        r = bo("X0001")
        r["有效投注"] = "10"
        c = sc([gm(1, "X0001")], [r])
        try:
            self.assertEqual(c.proc.returncode, 0, c.proc.stderr)
        finally:
            c.close()

    def test_chinese_aliases_read(self):
        r = {"注單": "X0001", "投注遊戲": "GameA", "局號": "R1", "投注額": "10", "輸贏": "-10", "有效投注": "10"}
        c = sc([gm(1, "X0001")], [r])
        try:
            self.assertEqual(c.R["matched"]["count"], 1)
            self.assertTrue(c.R["all_reconciled"], c.R["blockers"])
        finally:
            c.close()

    def test_bad_bo_line_counted_red(self):
        c = sc([gm(1, "X0001")], [bo("X0001")], raw_bo_lines=["{not json"], meta={"page_total": 1})
        try:
            self.assertEqual(c.R["bo"]["bad_lines"], 1)
            self.assertFalse(c.R["all_reconciled"])
        finally:
            c.close()

    def test_bad_games_line_counted_red(self):
        c = sc([gm(1, "X0001")], [bo("X0001")], raw_games_lines=["{oops"])
        try:
            self.assertEqual(c.R["games"]["bad_lines"], 1)
            self.assertFalse(c.R["all_reconciled"])
        finally:
            c.close()

    def test_clean_case_all_green(self):
        c = sc([gm(1, "X0001"), gm(2, "X0002")], [bo("X0001"), bo("X0002")])
        try:
            self.assertTrue(c.R["all_reconciled"], c.R["blockers"])
            self.assertIn("all_reconciled：是", c.proc.stdout)
        finally:
            c.close()

    def test_no_source_a_not_vacuously_green(self):
        c = sc([gm(1, "X0001", status="SPIN_NO_DELTA")], [bo("X0001")])
        try:
            self.assertFalse(c.R["all_reconciled"])
        finally:
            c.close()

    def test_duplicate_betid_red(self):
        c = sc([gm(1, "X0001")], [bo("X0001"), bo("X0001")], meta={"page_total": 2})
        try:
            self.assertEqual(len(c.R["duplicate_betids"]), 1)
            self.assertFalse(c.R["all_reconciled"])
        finally:
            c.close()


# ======================================================================
# 雙審退回後補強：每個 blocker 單獨觸發、斷言 blockers 的具體內容
# ======================================================================
sys.path.insert(0, os.path.dirname(SCRIPT))
sys.path.insert(0, os.path.join(ROOT, ".claude", "skills", "qa-report"))
import reconcile_bo as rb  # noqa: E402


def base_games(n=2, **kw):
    return [gm(i, f"X{i:04d}", **kw) for i in range(1, n + 1)]


def base_bo(n=2):
    return [bo(f"X{i:04d}") for i in range(1, n + 1)]


class Blk(unittest.TestCase):
    def check(self, c, *needles):
        """blockers 恰好是 needles 各自出現一次（順序無關）。"""
        try:
            self.assertEqual(c.proc.returncode, 0, c.proc.stderr)
            b = c.R["blockers"]
            self.assertEqual(len(b), len(needles), b)
            for n in needles:
                self.assertEqual(len([x for x in b if n in x]), 1, (n, b))
            self.assertFalse(c.R["all_reconciled"])
        finally:
            c.close()


class TestSingleBlockers(Blk):
    def test_baseline_clean(self):
        c = sc(base_games(), base_bo())
        try:
            self.assertEqual(c.R["blockers"], [])
            self.assertTrue(c.R["all_reconciled"])
        finally:
            c.close()

    def test_parse_fail_only(self):
        c = sc(base_games(), base_bo() + [bo("X0003", valid="abc", wl=0, ba=0)])
        self.check(c, "數字解析失敗")

    def test_missing_value_not_zero(self):
        rows = base_bo() + [{"betid": "X0003", "game": "GameA", "bet_amount": 0, "winlose": 0}]  # 缺 valid_bet
        c = sc(base_games(), rows)
        self.check(c, "數字解析失敗")

    def test_unknown_class_negative_winlose(self):
        c = sc(base_games(), base_bo() + [bo("X0003", valid=0, wl=-3, ba=0)])
        self.assertEqual(c.R["classes"]["unknown"]["count"], 1)
        self.check(c, "未知類別")

    def test_unknown_class_betamount_positive(self):
        c = sc(base_games(), base_bo() + [bo("X0003", valid=0, wl=3, ba=5)])
        self.assertEqual(c.R["classes"]["unknown"]["count"], 1)
        self.check(c, "未知類別")

    def test_sub_negative_winlose_is_unknown(self):
        c = sc(base_games(), base_bo() + [bo("S1", valid=0, wl=-2, ba=0, rnd="R1")])
        self.assertEqual(c.R["classes"]["unknown"]["count"], 1)
        self.assertEqual(c.R["classes"]["sub"]["count"], 0)
        self.check(c, "未知類別")

    def test_missing_only(self):
        games = base_games() + [gm(3, "X0003", bet=0, delta=0)]
        c = sc(games, base_bo())
        self.assertEqual(c.R["missing_in_bo"]["count"], 1)
        self.check(c, "missing_in_bo")

    def test_missing_when_no_ids(self):
        games = base_games() + [gm(3, None, bet=0, delta=0, origin=None)]
        c = sc(games, base_bo())
        self.assertEqual(c.R["missing_in_bo"]["count"], 1)
        self.check(c, "missing_in_bo")

    def test_unconfirmed_only(self):
        games = base_games() + [gm(3, "G3", bet=0, delta=0, origin="betid")]
        c = sc(games, base_bo())
        self.assertEqual(c.R["missing_in_bo"]["count"], 0)
        self.check(c, "來源未確認")

    def test_rounds_mismatch_only_with_amounts_flat(self):
        g = gm(1, ["X0001", "X0002"], bet=20, delta=-20)
        g["rounds_count"] = 3
        c = sc([g], base_bo())
        self.assertTrue(c.R["amounts"]["A1"]["ok"] and c.R["amounts"]["A2"]["ok"])
        self.check(c, "輪數核對不符")

    def test_rounds_ids_count_vs_expected(self):
        # ids 比預期輪數多（但後台全找到）也算不符
        g = gm(1, ["X0001", "X0002"], bet=20, delta=-20)
        g["rounds_count"] = 1
        c = sc([g], base_bo())
        self.check(c, "輪數核對不符")

    def test_rounds_ids_exceed_expected_though_found_equals_expected(self):
        g = gm(1, ["X0001", "X0002", "X0003"], bet=20, delta=-20)
        g["rounds_count"] = 2
        c = sc([g], base_bo())
        try:
            self.assertEqual(c.R["rounds_mismatch"]["count"], 1)
            self.assertEqual(c.R["rounds_mismatch"]["items"][0]["ids_in_games"], 3)
        finally:
            c.close()

    def test_rounds_not_counting_sub_as_found(self):
        # games 的第二個 id 其實是子單：不計入 found
        g = gm(1, ["X0001", "S0001"], bet=10, delta=-8)
        g["rounds_count"] = 2
        c = sc([g], [bo("X0001", rnd="R1"), bo("S0001", valid=0, wl=2, ba=0, rnd="R1")])
        self.assertEqual(c.R["rounds_mismatch"]["count"], 1)
        self.assertEqual(c.R["rounds_mismatch"]["items"][0]["found_in_bo"], 1)

    def test_games_missing_bet(self):
        g = gm(1, "X0001", bet=None, delta=0)
        c = sc([g], [bo("X0001", valid=0, wl=0, ba=0, state="不結算")])
        self.check(c, "缺 bet/delta")

    def test_games_missing_delta(self):
        g = gm(1, "X0001", bet=0, delta=None)
        c = sc([g], [bo("X0001", valid=0, wl=0, ba=0, state="不結算")])
        self.check(c, "缺 bet/delta")

    def test_a1_unbalanced_blockers(self):
        games = base_games() + [gm(3, "G3", bet=5, delta=0, origin="betid")]
        c = sc(games, base_bo())
        self.assertFalse(c.R["amounts"]["A1"]["ok"])
        self.assertTrue(c.R["amounts"]["A2"]["ok"])
        self.check(c, "來源未確認", "A1 不平")

    def test_a2_unbalanced_blockers(self):
        games = base_games() + [gm(3, "G3", bet=0, delta=5, origin="betid")]
        c = sc(games, base_bo())
        self.assertTrue(c.R["amounts"]["A1"]["ok"])
        self.assertFalse(c.R["amounts"]["A2"]["ok"])
        self.check(c, "來源未確認", "A2 不平")

    def test_partial_missing_confirmed(self):
        g = gm(1, ["X0001", "X0002", "X0003"], bet=20, delta=-20)
        c = sc([g], base_bo())
        R = c.R
        self.assertEqual(R["missing_in_bo"]["count"], 0)
        self.assertEqual(R["partial_missing_ids"]["count"], 1)
        self.assertEqual(R["partial_missing_ids"]["items"][0]["ids_not_found"], ["X0003"])
        self.check(c, "部分單號查無", "輪數核對不符")

    def test_shared_id_across_games(self):
        games = [gm(1, "X0001"), gm(2, "X0001", bet=0, delta=0), gm(3, "X0002")]
        c = sc(games, base_bo())
        self.assertEqual(c.R["shared_ids_across_games"]["count"], 1)
        self.check(c, "多個 games 列")

    def test_dup_id_within_row(self):
        g = gm(1, ["X0001", "X0001"])
        g["rounds_count"] = 1
        c = sc([g], [bo("X0001")])
        self.assertEqual(c.R["duplicate_ids_in_games_row"]["count"], 1)
        self.check(c, "同列重複注單號")

    def test_per_game_diff_only(self):
        games = [gm(1, "X0001", delta=-9), gm(2, "X0002", delta=-11)]
        c = sc(games, base_bo())
        self.assertTrue(c.R["amounts"]["A2"]["ok"])
        self.assertEqual(c.R["per_game_diffs"]["out_of_tolerance"], 2)
        self.check(c, "逐筆金額差異")

    def test_per_game_diff_green_and_includes_restored_sub(self):
        g = gm(1, "X0001", bet=10, delta=-8)
        c = sc([g], [bo("X0001", rnd="R1"), bo("S1", valid=0, wl=2, ba=0, rnd="R1")])
        self.assertEqual(c.R["per_game_diffs"]["count"], 1)
        self.assertEqual(c.R["per_game_diffs"]["out_of_tolerance"], 0)
        c.close()

    def test_extra_only_and_a1_ignores_extra(self):
        c = sc(base_games(), base_bo() + [bo("X0099", valid=50, wl=-50)])
        self.assertTrue(c.R["amounts"]["A1"]["ok"])
        self.check(c, "extra_in_bo")

    def test_no_source_a(self):
        c = sc([gm(1, "X0001", status="SPIN_NO_DELTA")], [bo("X0001")])
        self.check(c, "無來源 A")


class TestSourceAFamily(Blk):
    def test_conditional_pass_is_source_a_missing_detected(self):
        games = base_games() + [gm(3, "X0003", status="PASS_PARTIAL", bet=0, delta=0)]
        c = sc(games, base_bo())
        self.assertEqual(c.R["games"]["source_a"], 3)
        self.check(c, "missing_in_bo")

    def test_conditional_pass_matched(self):
        games = [gm(1, "X0001", status="PASS_PENDING_BO"), gm(2, "X0002")]
        c = sc(games, base_bo())
        self.assertEqual(c.R["matched"]["count"], 2)
        c.close()

    def test_non_pass_not_missing(self):
        games = base_games() + [gm(3, "X0003", status="SPIN_NO_DELTA", bet=0, delta=0)]
        c = sc(games, base_bo())
        self.assertEqual(c.R["games"]["source_a"], 2)
        self.assertEqual(c.R["missing_in_bo"]["count"], 0)
        self.assertTrue(c.R["all_reconciled"], c.R["blockers"])
        c.close()

    def test_unknown_status_not_source_a(self):
        games = base_games() + [gm(3, "X0003", status="PASS（整句中文）", bet=0, delta=0)]
        c = sc(games, base_bo())
        self.assertEqual(c.R["games"]["source_a"], 2)
        c.close()


class TestNonPassBooked(unittest.TestCase):
    """R1：非通過／未知狀態款後台有單不擋全平，仍列出；未知狀態加註建議。"""

    def test_nonpass_booked_not_blocking(self):
        games = base_games() + [gm(3, "X0003", status="SPIN_NO_DELTA", bet=0, delta=0)]
        c = sc(games, base_bo() + [bo("X0003")])
        try:
            R = c.R
            self.assertEqual(R["not_passing_booked"]["count"], 1)
            self.assertNotIn("suggestion", R["not_passing_booked"]["items"][0])
            self.assertEqual(R["extra_in_bo"]["count"], 0)
            self.assertTrue(R["all_reconciled"], R["blockers"])
        finally:
            c.close()

    def test_unknown_status_booked_suggests_retry(self):
        games = base_games() + [gm(3, "X0003", status="待查", bet=0, delta=0)]
        c = sc(games, base_bo() + [bo("X0003")])
        try:
            R = c.R
            self.assertEqual(R["not_passing_booked"]["items"][0]["suggestion"], "建議同款再投注一次")
            self.assertTrue(R["all_reconciled"], R["blockers"])
            self.assertIn("建議同款再投注一次", c.proc.stdout)
        finally:
            c.close()


class TestDiscriminatorAliases(unittest.TestCase):
    """後台原始中文／駝峰欄名也要被認得；整檔無判別欄時只警示不擋。"""

    def _run(self, **kw):
        c = sc([gm(1, "X0001")], [bo("X0001"), bo("X0002", valid=0, wl=0, ba=10, **kw)])
        try:
            return c.R["classes"]["void"]["count"], c.R["classes"]["zero_unknown"]["count"], c.R
        finally:
            c.close()

    def test_result_aliases(self):
        for k in ("遊戲結果", "gameResult"):
            self.assertEqual(self._run(**{k: "和"})[:2], (1, 0), k)

    def test_state_aliases(self):
        for k in ("狀態", "注單狀態", "betStatus"):
            self.assertEqual(self._run(**{k: "已取消"})[:2], (1, 0), k)

    def test_bet_type_aliases(self):
        for k in ("投注類型", "betType"):
            self.assertEqual(self._run(**{k: "2"})[:2], (1, 0), k)

    def test_unknown_alias_not_read(self):
        self.assertEqual(self._run(隨便欄="和")[:2], (0, 1))

    def test_missing_discriminator_warns_not_blocks(self):
        c = sc([gm(1, "X0001")], [bo("X0001")])
        try:
            self.assertTrue(c.R["void_discriminator_missing"])
            self.assertTrue(c.R["all_reconciled"], c.R["blockers"])
            self.assertIn("不結算判別未生效", c.proc.stdout)
        finally:
            c.close()

    def test_partial_rows_with_discriminator_no_warning(self):
        c = sc([gm(1, "X0001")], [bo("X0001"), bo("X0002", 遊戲結果="輸")])
        try:
            self.assertFalse(c.R["void_discriminator_missing"])
        finally:
            c.close()

    def test_bet_type_only_no_warning(self):
        c = sc([gm(1, "X0001")], [bo("X0001", 投注類型="閒")])
        try:
            self.assertFalse(c.R["void_discriminator_missing"])
        finally:
            c.close()

    def test_multi_state_columns_merge_void(self):
        r2 = bo("X0002", valid=0, wl=0, ba=10, 狀態="已結算", 注單狀態="取消")
        c = sc([gm(1, "X0001")], [bo("X0001"), r2])
        try:
            self.assertEqual(c.proc.returncode, 0, c.proc.stderr)
            self.assertEqual(c.R["classes"]["void"]["count"], 1)
        finally:
            c.close()

    def test_merge_segments_judged_separately(self):
        cases = [
            dict(result="和", 遊戲結果="已結算"),            # 整格和在第一段
            dict(result="Settled non", 遊戲結果="Void"),      # 英文否定不外溢到下一段
            dict(state="Not", 注單狀態="Cancelled"),
            dict(state="不結算", 注單狀態="已結算"),          # 字樣在第一欄
        ]
        for kw in cases:
            self.assertEqual(self._run(**kw)[:2], (1, 0), kw)

    def test_numeric_codes_merged_still_warn(self):
        c = sc([gm(1, "X0001")], [bo("X0001", state="1", 注單狀態="3")])
        try:
            self.assertTrue(c.R["void_discriminator_missing"])
        finally:
            c.close()

    def test_multi_result_columns_merge_void(self):
        r2 = bo("X0002", valid=0, wl=0, ba=10, result="輸", 遊戲結果="和局")
        c = sc([gm(1, "X0001")], [bo("X0001"), r2])
        try:
            self.assertEqual(c.proc.returncode, 0, c.proc.stderr)
            self.assertEqual(c.R["classes"]["void"]["count"], 1)
        finally:
            c.close()

    def test_multi_state_columns_normal_ok(self):
        c = sc([gm(1, "X0001")], [bo("X0001", 狀態="已結算", 注單狀態="正常")])
        try:
            self.assertEqual(c.proc.returncode, 0, c.proc.stderr)
            self.assertEqual(c.R["classes"]["void"]["count"], 0)
        finally:
            c.close()

    def test_numeric_code_state_still_warns(self):
        c = sc([gm(1, "X0001")], [bo("X0001", betStatus=3)])
        try:
            self.assertTrue(c.R["void_discriminator_missing"])
        finally:
            c.close()

    def test_bet_type_ambiguity_still_fatal(self):
        c = sc([gm(1, "X0001")], [bo("X0001", bet_type="1", 投注類型="2")])
        try:
            self.assertNotEqual(c.proc.returncode, 0)
        finally:
            c.close()

    def test_discriminator_present_no_warning(self):
        c = sc([gm(1, "X0001")], [bo("X0001", 遊戲結果="輸")])
        try:
            self.assertFalse(c.R["void_discriminator_missing"])
            self.assertNotIn("不結算判別未生效", c.proc.stdout)
        finally:
            c.close()


class TestVoidWording(unittest.TestCase):
    """R2：和局／整格「和」才算；取消／不結算含字即算。"""

    def _cls(self, **kw):
        c = sc([gm(1, "X0001")], [bo("X0001"), bo("X0002", valid=0, wl=0, ba=10, **kw)])
        try:
            return c.R["classes"]["void"]["count"], c.R["classes"]["zero_unknown"]["count"]
        finally:
            c.close()

    def test_draw_phrases(self):
        self.assertEqual(self._cls(result="和局"), (1, 0))
        self.assertEqual(self._cls(result="和"), (1, 0))
        self.assertEqual(self._cls(result=" 和 "), (1, 0))
        self.assertEqual(self._cls(state="莊閒和局"), (1, 0))

    def test_sum_word_not_void(self):
        self.assertEqual(self._cls(result="總和 12"), (0, 1))
        self.assertEqual(self._cls(state="和諧"), (0, 1))

    def test_cancel_and_nosettle_contain(self):
        self.assertEqual(self._cls(state="用戶已取消"), (1, 0))
        self.assertEqual(self._cls(result="本局不結算"), (1, 0))

    def test_bet_type_2_string_and_int(self):
        self.assertEqual(self._cls(bet_type="2"), (1, 0))
        self.assertEqual(self._cls(bet_type=2), (1, 0))
        self.assertEqual(self._cls(bet_type=1), (0, 1))

    def test_discriminator_present_but_no_match_reason(self):
        c = sc([gm(1, "X0001")], [bo("X0001"), bo("X0002", valid=0, wl=0, ba=10, result="贏")])
        try:
            self.assertIn("有判別欄", c.R["classes"]["zero_unknown"]["items"][0]["reason"])
        finally:
            c.close()


class TestSubNameRule(unittest.TestCase):
    """R3：兩邊都有遊戲名須相同；任一邊無遊戲名只看局號。"""

    def _run(self, main_game, sub_game):
        games = [gm(1, "X0001", delta=-8)]
        rows = [bo("X0001", game=main_game, rnd="R1"), bo("S1", valid=0, wl=2, ba=0, rnd="R1", game=sub_game)]
        return sc(games, rows)

    def test_same_name_hung(self):
        c = self._run("GameA", " GameA ")
        try:
            self.assertEqual(c.R["sub_restored"]["count"], 1)
            self.assertTrue(c.R["all_reconciled"], c.R["blockers"])
        finally:
            c.close()

    def test_different_name_unrestored(self):
        c = self._run("GameA", "GameB")
        try:
            self.assertEqual(c.R["sub_unrestored"]["count"], 1)
            self.assertIn("遊戲名", c.R["sub_unrestored"]["items"][0]["reason"])
            self.assertFalse(c.R["all_reconciled"])
        finally:
            c.close()

    def test_missing_name_either_side_hung(self):
        for m, sname in (("GameA", None), (None, "GameB"), (None, None)):
            c = self._run(m, sname)
            try:
                self.assertEqual(c.R["sub_restored"]["count"], 1, (m, sname))
            finally:
                c.close()

    def test_sub_round_of_unmatched_main_not_hung(self):
        games = [gm(1, "X0001")]
        rows = [bo("X0001", rnd="R1"), bo("X0099", rnd="R9"), bo("S1", valid=0, wl=2, ba=0, rnd="R9")]
        c = sc(games, rows)
        try:
            R = c.R
            self.assertEqual(R["sub_unrestored"]["count"], 1)
            self.assertEqual(R["sub_unrestored"]["items"][0]["reason"], "局號對到的主單未配對")
            self.assertEqual(R["extra_in_bo"]["count"], 1)
        finally:
            c.close()

    def test_round_shared_with_nonmatching_order_not_hung(self):
        # 主單局號與另一張（extra）單相同 → 不唯一，不掛
        games = [gm(1, "X0001", delta=-8)]
        rows = [bo("X0001", rnd="R1"), bo("X0099", rnd="R1"), bo("S1", valid=0, wl=2, ba=0, rnd="R1")]
        c = sc(games, rows)
        try:
            self.assertEqual(c.R["sub_unrestored"]["count"], 1)
        finally:
            c.close()


class TestSubtotalVariants(unittest.TestCase):
    def test_hejia_word_excluded(self):
        rows = base_bo() + [{"betid": "", "game": "合計", "bet_amount": "20", "valid_bet": "20", "winlose": "-20"}]
        c = sc(base_games(), rows, meta={"page_total": 2})
        try:
            self.assertEqual(c.R["bo"]["subtotal_excluded"], 1)
            self.assertTrue(c.R["all_reconciled"], c.R["blockers"])
        finally:
            c.close()

    def test_real_order_with_subtotal_word_in_game_name_kept(self):
        rows = [bo("X0001"), bo("X0002", game="小計賽事")]
        c = sc(base_games(), rows, meta={"page_total": 2})
        try:
            self.assertEqual(c.R["bo"]["subtotal_excluded"], 0)
            self.assertEqual(c.R["matched"]["count"], 2)
        finally:
            c.close()

    def test_whitespace_betid_with_subtotal_word_excluded(self):
        rows = base_bo() + [{"betid": "  ", "game": "總計", "bet_amount": "20", "valid_bet": "20", "winlose": "-20"}]
        c = sc(base_games(), rows, meta={"page_total": 2})
        try:
            self.assertEqual(c.R["bo"]["subtotal_excluded"], 1)
        finally:
            c.close()


class TestBetidColumns(unittest.TestCase):
    def test_bo_betids_list_column(self):
        g = gm(1, ["X0001", "X0002"], origin="bo_betids", bet=20, delta=-20)
        c = sc([g], base_bo())
        try:
            self.assertEqual(c.R["matched"]["count"], 2)
            self.assertEqual(c.R["unconfirmed_origin"]["count"], 0)
            self.assertTrue(c.R["all_reconciled"], c.R["blockers"])
        finally:
            c.close()

    def test_union_of_bo_betid_and_bo_betids(self):
        g = gm(1, "X0001", bet=20, delta=-20)
        g["bo_betids"] = ["X0002"]
        g["rounds_count"] = 2
        c = sc([g], base_bo())
        try:
            self.assertEqual(c.R["matched"]["count"], 2)
            self.assertTrue(c.R["all_reconciled"], c.R["blockers"])
        finally:
            c.close()

    def test_union_overlap_deduped_no_dup_blocker(self):
        g = gm(1, "X0001")
        g["bo_betids"] = ["X0001"]
        g["rounds_count"] = 1
        c = sc([g], [bo("X0001")])
        try:
            self.assertTrue(c.R["all_reconciled"], c.R["blockers"])
        finally:
            c.close()

    def test_bo_betid_wins_over_betid(self):
        g = gm(1, "X0001")
        g["betid"] = "G-INGAME"
        c = sc([g], [bo("X0001")])
        try:
            self.assertEqual(c.R["unconfirmed_origin"]["count"], 0)
            self.assertEqual(c.R["matched"]["via_unconfirmed_origin"], 0)
        finally:
            c.close()

    def test_matched_via_unconfirmed_counted(self):
        c = sc([gm(1, "X0001", origin="betid")], [bo("X0001")])
        try:
            self.assertEqual(c.R["matched"]["via_unconfirmed_origin"], 1)
        finally:
            c.close()


class TestRoundsFallback(Blk):
    def _g(self, **kw):
        g = gm(1, ["X0001", "X0002"], bet=20, delta=-20)
        del g["rounds_count"]
        g.update(kw)
        return g

    def test_rounds_attempted_used(self):
        c = sc([self._g(rounds_attempted=2)], base_bo())
        self.assertEqual(c.R["rounds_unknown"]["count"], 0)
        self.assertTrue(c.R["all_reconciled"], c.R["blockers"])
        c.close()

    def test_rounds_attempted_mismatch(self):
        c = sc([self._g(rounds_attempted=3)], base_bo())
        self.check(c, "輪數核對不符")

    def test_rounds_list_len_used(self):
        c = sc([self._g(rounds=[{}, {}])], base_bo())
        self.assertEqual(c.R["rounds_unknown"]["count"], 0)
        self.assertTrue(c.R["all_reconciled"], c.R["blockers"])
        c.close()

    def test_rounds_list_len_mismatch(self):
        c = sc([self._g(rounds=[{}, {}, {}])], base_bo())
        self.check(c, "輪數核對不符")

    def test_rounds_unknown_prominent_in_markdown(self):
        c = sc([self._g()], base_bo())
        try:
            self.assertEqual(c.R["rounds_unknown"]["count"], 1)
            self.assertIn("輪數未知 1 列", c.proc.stdout)
        finally:
            c.close()


class TestN1Strict(unittest.TestCase):
    def test_only_stuck_recovered_flags(self):
        games = [gm(1, "X0001"), gm(2, None, status="SPIN_NO_DELTA", name="GameZ", bet=0, delta=0, origin=None)]
        c = sc(games, [bo("X0001"), bo("X0002", game="GameZ")])
        try:
            self.assertEqual(c.R["extra_in_bo"]["count"], 1)
            self.assertEqual(c.R["suspected_stuck_debited"]["count"], 0)
        finally:
            c.close()

    def test_bo_gamename_path(self):
        stuck = {"idx": 2, "status": "STUCK_RECOVERED", "bet": 0, "delta": 0, "bo_gamename": "GameZ"}
        c = sc([gm(1, "X0001"), stuck], [bo("X0001"), bo("X0002", game="GameZ")])
        try:
            self.assertEqual(c.R["suspected_stuck_debited"]["count"], 1)
        finally:
            c.close()

    def test_stuck_game_with_ids_not_flagged_when_matched(self):
        # 卡住款後台有單且 games 有記單號 → 屬非通過款已落單，不是 extra
        games = [gm(1, "X0001"), gm(2, "X0002", status="STUCK_RECOVERED", name="GameZ", bet=0, delta=0)]
        c = sc(games, [bo("X0001"), bo("X0002", game="GameZ")])
        try:
            self.assertEqual(c.R["extra_in_bo"]["count"], 0)
            self.assertEqual(c.R["not_passing_booked"]["count"], 1)
        finally:
            c.close()


class TestMetaAndCli(unittest.TestCase):
    def _count(self, meta):
        c = sc([gm(1, "X0001")], [bo("X0001")], meta=meta)
        try:
            return c.R["bo"]["count_check"]
        finally:
            c.close()

    def test_page_total_variants(self):
        self.assertEqual(self._count({"page_total": 1}), "match")
        self.assertEqual(self._count({"page_total": "1"}), "match")
        self.assertEqual(self._count({"page_total": 1.0}), "match")
        self.assertEqual(self._count({"page_total": 2}), "mismatch")
        self.assertEqual(self._count({"page_total": 0}), "mismatch")
        for bad in (-1, True, False, 1.5, "abc", "", [1], {"a": 1}):
            self.assertEqual(self._count({"page_total": bad}), "unverified", bad)
        self.assertEqual(self._count({}), "unverified")

    def test_meta_file_absent(self):
        c = sc([gm(1, "X0001")], [bo("X0001")], write_meta=False)
        try:
            self.assertEqual(c.R["bo"]["count_check"], "unverified")
            self.assertEqual(c.proc.returncode, 0, c.proc.stderr)
        finally:
            c.close()

    def test_meta_invalid_json_fatal(self):
        c = Case([gm(1, "X0001")], [bo("X0001")])
        with open(os.path.join(c.rd, "backoffice", "bo-meta.json"), "w") as f:
            f.write("{oops")
        c.run()
        try:
            self.assertEqual(c.proc.returncode, 2)
        finally:
            c.close()

    def test_unicode_minus(self):
        c = sc([gm(1, "X0001")], [bo("X0001", wl="−10", valid="10", ba="10")])
        try:
            self.assertEqual(c.R["number_parse_failures"], [])
            self.assertTrue(c.R["all_reconciled"], c.R["blockers"])
        finally:
            c.close()

    def test_cli_bo_meta_out_args(self):
        c = Case(base_games(), base_bo())
        alt = tempfile.TemporaryDirectory()
        try:
            bo_alt = os.path.join(alt.name, "x.jsonl")
            meta_alt = os.path.join(alt.name, "m.json")
            out_alt = os.path.join(alt.name, "outdir")
            os.replace(os.path.join(c.rd, "backoffice", "bo-rows.jsonl"), bo_alt)
            with open(meta_alt, "w") as f:
                json.dump({"page_total": 2}, f)
            os.remove(os.path.join(c.rd, "backoffice", "bo-meta.json"))
            p = subprocess.run([sys.executable, SCRIPT, c.rd, "--bo", bo_alt, "--meta", meta_alt,
                                "--out", out_alt], capture_output=True, text=True)
            self.assertEqual(p.returncode, 0, p.stderr)
            with open(os.path.join(out_alt, "reconcile-calc.json"), encoding="utf-8") as f:
                R = json.load(f)
            self.assertTrue(R["all_reconciled"], R["blockers"])
            self.assertFalse(os.path.exists(os.path.join(c.rd, "backoffice", "reconcile-calc.json")))
        finally:
            alt.cleanup()
            c.close()

    def test_bo_file_missing_fatal(self):
        c = Case(base_games(), base_bo())
        os.remove(os.path.join(c.rd, "backoffice", "bo-rows.jsonl"))
        c.run()
        try:
            self.assertEqual(c.proc.returncode, 2)
        finally:
            c.close()

    def test_empty_bo_file_fatal(self):
        c = sc(base_games(), [])
        try:
            self.assertEqual(c.proc.returncode, 2)
            self.assertIn("後台查無", c.proc.stderr)
        finally:
            c.close()

    def test_tolerance_arg_widens(self):
        games = [gm(1, "X0001", bet=10.3, delta=-10.3)]
        c = Case(games, [bo("X0001")]).run()
        p = subprocess.run([sys.executable, SCRIPT, c.rd, "--tolerance", "0.5"], capture_output=True, text=True)
        try:
            self.assertFalse(c.R["all_reconciled"])  # 預設 0.01：不平
            with open(os.path.join(c.rd, "backoffice", "reconcile-calc.json"), encoding="utf-8") as f:
                R2 = json.load(f)
            self.assertEqual(p.returncode, 0)
            self.assertTrue(R2["all_reconciled"], R2["blockers"])
        finally:
            c.close()

    def test_tolerance_invalid_fatal(self):
        c = Case(base_games(), base_bo())
        try:
            for bad in ("-1", "nan", "inf", "abc"):
                p = subprocess.run([sys.executable, SCRIPT, c.rd, "--tolerance", bad],
                                   capture_output=True, text=True)
                self.assertEqual(p.returncode, 2, (bad, p.stderr))
        finally:
            c.close()

    def test_missing_each_required_column(self):
        for col in ("betid", "valid_bet", "winlose", "bet_amount"):
            rows = [{k: v for k, v in bo("X0001").items() if k != col}]
            c = sc([gm(1, "X0001")], rows)
            try:
                self.assertEqual(c.proc.returncode, 2, col)
                self.assertIn(col, c.proc.stderr)
            finally:
                c.close()

    def test_bad_line_numbers_in_json(self):
        c = Case([gm(1, "X0001")], [bo("X0001")], raw_bo_lines=["{bad"], raw_games_lines=["{bad2"],
                 meta={"page_total": 1}).run()
        try:
            self.assertEqual(c.R["bo"]["bad_line_numbers"], [2])
            self.assertEqual(c.R["games"]["bad_line_numbers"], [2])
        finally:
            c.close()


class TestParseNum(unittest.TestCase):
    def test_ok(self):
        for s, v in (("1,234.5", 1234.5), ("+2", 2.0), ("-3", -3.0), ("−3", -3.0), (" 7 ", 7.0),
                     ("1,234,567", 1234567.0), (".5", 0.5), ("0", 0.0), (3, 3.0), (2.5, 2.5)):
            self.assertEqual(rb.parse_num(s), v, s)

    def test_rejected(self):
        for s in ("1.234,5", "12,34", "1,2,3", "abc", "", None, True, "nan", "inf", "1e3", "--1",
                  "1,23", [1], float("nan"), float("inf")):
            self.assertIsNone(rb.parse_num(s), repr(s))

    def test_thousands_unparsable_flagged_in_cli(self):
        c = sc(base_games(), base_bo() + [bo("X0003", valid="12,34", wl=0, ba=0)])
        try:
            self.assertEqual(len(c.R["number_parse_failures"]), 1)
        finally:
            c.close()

    def test_norm_id(self):
        self.assertEqual(rb.norm_id(" X 1,234 "), "X1234")

    def test_id_list_empty_forms(self):
        for v in (None, "", [], [""], [None], "  "):
            self.assertEqual(rb.id_list(v), [], repr(v))

    def test_void_hint_exact_vs_contains(self):
        self.assertTrue(rb.void_hint({"result": "和"}))
        self.assertFalse(rb.void_hint({"result": "和諧"}))
        self.assertTrue(rb.void_hint({"state": "和局"}))


class TestMarkdown(unittest.TestCase):
    def test_markdown_sections(self):
        c = sc(base_games(), base_bo())
        try:
            out = c.proc.stdout
            for needle in ("all_reconciled", "### 筆數", "### 分類", "### 金額", "逐筆差異",
                           "以「來源未確認」單號對上"):
                self.assertIn(needle, out)
        finally:
            c.close()


# ======================================================================
# 第二輪雙審退回後：U1/U3、D1-D7、存活變異補洞
# ======================================================================
def line_of(out, prefix):
    for ln in out.splitlines():
        if ln.startswith(prefix):
            return ln
    return ""


class TestSurvivorGaps(Blk):
    def test_per_game_bet_half(self):
        games = [gm(1, "X0001", bet=12), gm(2, "X0002", bet=8)]
        c = sc(games, base_bo())
        self.assertTrue(c.R["amounts"]["A1"]["ok"] and c.R["amounts"]["A2"]["ok"])
        self.check(c, "逐筆金額差異")

    def test_shared_id_pass_and_load_fail(self):
        games = [gm(1, "X0001"), gm(2, "X0001", status="LOAD_FAIL", bet=0, delta=0), gm(3, "X0002")]
        c = sc(games, base_bo())
        self.check(c, "多個 games 列")

    def test_unconfirmed_partial_listed_and_blocks(self):
        g = gm(1, ["X0001", "G9"], origin="betid", bet=10, delta=-10)
        del g["rounds_count"]
        c = sc([g], [bo("X0001")])
        self.assertEqual(c.R["unconfirmed_origin"]["items"][0]["ids_not_found"], ["G9"])
        self.check(c, "來源未確認")

    def test_rounds_count_zero_not_unknown(self):
        g = gm(1, "X0001")
        g["rounds_count"] = 0
        c = sc([g], [bo("X0001")])
        try:
            self.assertEqual(c.R["rounds_unknown"]["count"], 0)
            self.assertEqual(c.R["rounds_mismatch"]["count"], 1)
        finally:
            c.close()

    def test_dup_in_bo_betids_column(self):
        g = gm(1, ["X0001", "X0001"], origin="bo_betids")
        g["rounds_count"] = 1
        c = sc([g], [bo("X0001")])
        self.assertEqual(c.R["duplicate_ids_in_games_row"]["count"], 1)
        self.check(c, "同列重複注單號")

    def test_multi_ids_all_absent_is_missing_not_partial(self):
        games = [gm(1, ["X9001", "X9002"], bet=0, delta=0), gm(2, "X0001")]
        c = sc(games, [bo("X0001")])
        self.assertEqual(c.R["missing_in_bo"]["count"], 1)
        self.assertEqual(c.R["partial_missing_ids"]["count"], 0)
        self.check(c, "missing_in_bo")

    def test_unrestored_sub_blocker_alone(self):
        # 子單局號 R9 無對應；games delta 不含它 → A2 平，只剩子注單 blocker
        c = sc([gm(1, "X0001", delta=-10)], [bo("X0001", rnd="R1"), bo("S1", valid=0, wl=2, ba=0, rnd="R9")])
        self.assertTrue(c.R["amounts"]["A2"]["ok"])
        self.assertEqual(c.R["sub_unrestored"]["items"][0]["reason"], "局號無對應主單")
        self.check(c, "子注單所屬局未還原")

    def test_tolerance_boundary_default(self):
        c = sc([gm(1, "X0001", bet=20.01, delta=-20.01)], [bo("X0001", valid=20, wl=-20)])
        try:
            self.assertTrue(c.R["all_reconciled"], c.R["blockers"])
        finally:
            c.close()
        c = sc([gm(1, "X0001", bet=20.02, delta=-20.02)], [bo("X0001", valid=20, wl=-20)])
        try:
            self.assertFalse(c.R["amounts"]["A1"]["ok"])
            self.assertFalse(c.R["amounts"]["A2"]["ok"])
        finally:
            c.close()
        c = sc([gm(1, "X0001", bet=20.05, delta=-20.05)], [bo("X0001", valid=20, wl=-20)])
        try:
            self.assertFalse(c.R["all_reconciled"])
        finally:
            c.close()

    def test_round_unique_across_void_and_main(self):
        games = [gm(1, "X0001", delta=-8)]
        rows = [bo("X0001", rnd="R1"), bo("V1", valid=0, wl=0, ba=10, rnd="R1", state="不結算"),
                bo("S1", valid=0, wl=2, ba=0, rnd="R1")]
        c = sc(games, rows)
        try:
            self.assertEqual(c.R["sub_unrestored"]["items"][0]["reason"], "局號不唯一")
        finally:
            c.close()

    def test_a2_note_condition(self):
        rows = [bo("X0001", rnd="R1"), bo("S1", valid=0, wl=2, ba=0, rnd="R9")]
        c = sc([gm(1, "X0001", delta=-8)], rows)  # 差 +2 等於未還原子單 +2
        try:
            self.assertTrue(any("子注單未掛回" in n for n in c.R["amounts"]["notes"]))
        finally:
            c.close()
        c = sc([gm(1, "X0001", delta=-7)], rows)  # 差 +3 ≠ +2
        try:
            self.assertFalse(any("子注單未掛回" in n for n in c.R["amounts"]["notes"]))
        finally:
            c.close()

    def test_bet_type_2_point_0(self):
        c = sc([gm(1, "X0001")], [bo("X0001"), bo("X0002", valid=0, wl=0, ba=10, bet_type="2.0")])
        try:
            self.assertEqual(c.R["classes"]["void"]["count"], 1)
        finally:
            c.close()

    def test_negative_games_bet(self):
        c = sc([gm(1, "X0001", bet=-10)], [bo("X0001")])
        try:
            self.assertFalse(c.R["amounts"]["A1"]["ok"])
            self.assertTrue(any("A1" in b for b in c.R["blockers"]))
        finally:
            c.close()

    def test_matched_games_field(self):
        rows = [bo("X0001"), bo("X0002", valid=0, wl=0, ba=10, result="輸"),
                bo("X0003", valid=0, wl=0, ba=10, result="輸")]
        games = [gm(1, "X0001"), gm(2, "X0002", status="LOAD_FAIL", bet=0, delta=0)]
        c = sc(games, rows)
        try:
            items = {it["betid"]: it for it in c.R["classes"]["zero_unknown"]["items"]}
            self.assertTrue(items["X0002"]["matched_games"])
            self.assertFalse(items["X0003"]["matched_games"])
        finally:
            c.close()


class TestMarkdownLines(unittest.TestCase):
    def test_blockers_listed_each(self):
        c = sc(base_games(), base_bo() + [bo("X0099", valid=5, wl=-5)], meta={"page_total": 99})
        try:
            out = c.proc.stdout
            for b in c.R["blockers"]:
                self.assertIn("  - 🔴 " + b, out)
            self.assertGreaterEqual(len(c.R["blockers"]), 2)
        finally:
            c.close()

    def test_a1_a2_verdict_words(self):
        c = sc(base_games(), base_bo())
        try:
            self.assertTrue(line_of(c.proc.stdout, "- A1").endswith("→ 平"))
            self.assertTrue(line_of(c.proc.stdout, "- A2").endswith("→ 平"))
        finally:
            c.close()
        games = base_games() + [gm(3, "G3", bet=5, delta=0, origin="betid")]
        c = sc(games, base_bo())
        try:
            self.assertTrue(line_of(c.proc.stdout, "- A1").endswith("→ 不平"))
            self.assertTrue(line_of(c.proc.stdout, "- A2").endswith("→ 平"))
        finally:
            c.close()

    def test_per_game_diff_line(self):
        c = sc([gm(1, "X0001", delta=-9), gm(2, "X0002", delta=-11)], base_bo())
        try:
            self.assertIn("  - idx=1 bet 差 +0.00、delta 差 +1.00", c.proc.stdout)
            self.assertIn("  - idx=2 bet 差 +0.00、delta 差 -1.00", c.proc.stdout)
        finally:
            c.close()

    def test_stuck_amount_line(self):
        games = [gm(1, "X0001"), gm(2, None, status="STUCK_RECOVERED", name="GameZ", bet=0, delta=0, origin=None)]
        c = sc(games, [bo("X0001"), bo("X0002", game="GameZ", valid=7, wl=-7)])
        try:
            self.assertIn("- 疑似卡住款已扣款 1 張，有效投注 7.00、輸贏 -7.00", c.proc.stdout)
        finally:
            c.close()

    def test_note_line(self):
        rows = [bo("X0001", rnd="R1"), bo("S1", valid=0, wl=2, ba=0, rnd="R9")]
        c = sc([gm(1, "X0001", delta=-8)], rows)
        try:
            self.assertIn("- 註：A2 差額", c.proc.stdout)
        finally:
            c.close()

    def test_nonpass_lines(self):
        games = [gm(1, "X0001"),
                 gm(2, "X0002", status="待查", bet=0, delta=0),            # 未知、有單
                 gm(3, None, status="待查2", bet=0, delta=0, origin=None),  # 未知、無單
                 gm(4, None, status="LOAD_FAIL", bet=0, delta=0, origin=None)]
        c = sc(games, [bo("X0001"), bo("X0002", valid=10, wl=-10)])
        try:
            out = c.proc.stdout
            self.assertIn("- 後台有單 1 款：", out)
            self.assertIn("- 後台無單 2 款：", out)
            self.assertIn("  - idx=2 status='待查'（未知狀態）bet 差 -10.00、delta 差 +10.00；建議同款再投注一次", out)
            self.assertIn("  - idx=3 status='待查2'（未知狀態）；建議同款再投注一次", out)
            self.assertIn("  - idx=4 status='LOAD_FAIL'（非通過）", out)
            self.assertNotIn("LOAD_FAIL'（非通過）；建議", out)
        finally:
            c.close()


class TestU1UnknownGroups(unittest.TestCase):
    def test_unbooked_groups_and_not_blocking(self):
        games = base_games() + [gm(3, None, status="待查", bet=0, delta=0, origin=None),
                                gm(4, "G4", status="LOAD_FAIL", bet=0, delta=0, origin="betid")]
        c = sc(games, base_bo())
        try:
            R = c.R
            u = {it["games_idx"]: it for it in R["not_passing_unbooked"]["items"]}
            self.assertEqual(set(u), {3, 4})
            self.assertEqual(u[3]["suggestion"], "建議同款再投注一次")
            self.assertNotIn("suggestion", u[4])
            self.assertTrue(R["all_reconciled"], R["blockers"])
        finally:
            c.close()

    def test_booked_group_has_bet_delta_diffs(self):
        games = base_games() + [gm(3, "X0003", status="待查", bet=5, delta=-5)]
        c = sc(games, base_bo() + [bo("X0003", valid=10, wl=-8)])
        try:
            it = c.R["not_passing_booked"]["items"][0]
            self.assertEqual((it["bet_diff"], it["delta_diff"]), (-5.0, 3.0))
            self.assertEqual(it["suggestion"], "建議同款再投注一次")
            self.assertEqual(c.R["not_passing_unbooked"]["count"], 0)
            self.assertTrue(c.R["all_reconciled"], c.R["blockers"])
        finally:
            c.close()


class TestU3ZeroWinSub(Blk):
    def _run(self, z, main_kw=None, games=None):
        rows = [bo("X0001", rnd="R1", **(main_kw or {})), z]
        return sc(games or [gm(1, "X0001")], rows)

    def test_hung_to_main(self):
        c = self._run(bo("Z1", valid=0, wl=0, ba=0, rnd="R1"))
        try:
            R = c.R
            self.assertEqual(R["zero_win_sub_restored"]["count"], 1)
            self.assertEqual(R["classes"]["zero_unknown"]["count"], 0)
            self.assertTrue(R["all_reconciled"], R["blockers"])
            self.assertTrue(R["amounts"]["A1"]["ok"] and R["amounts"]["A2"]["ok"])
        finally:
            c.close()

    def test_no_match_round_still_blocks(self):
        c = self._run(bo("Z1", valid=0, wl=0, ba=0, rnd="R9"))
        self.assertIn("局號無對應主單", c.R["classes"]["zero_unknown"]["items"][0]["reason"])
        self.check(c, "零額單類型未判定")

    def test_name_mismatch_blocks_name_missing_hangs(self):
        c = self._run(bo("Z1", valid=0, wl=0, ba=0, rnd="R1", game="GameB"))
        self.check(c, "零額單類型未判定")
        c = self._run(bo("Z1", valid=0, wl=0, ba=0, rnd="R1", game=None))
        try:
            self.assertEqual(c.R["zero_win_sub_restored"]["count"], 1)
        finally:
            c.close()

    def test_other_result_state_text_still_hangs(self):
        for kw in ({"result": "已結算"}, {"state": "輸"}, {"result": "未取消"}, {"result": "非和局"},
                   {"bet_type": 1}, {"bet_type": "1"}):
            c = self._run(bo("Z1", valid=0, wl=0, ba=0, rnd="R1", **kw))
            try:
                self.assertEqual(c.R["zero_win_sub_restored"]["count"], 1, kw)
                self.assertEqual(c.R["classes"]["zero_unknown"]["count"], 0, kw)
                self.assertTrue(c.R["all_reconciled"], (kw, c.R["blockers"]))
            finally:
                c.close()

    def test_void_wording_goes_to_void_not_hung(self):
        for kw in ({"result": "已取消"}, {"state": "不結算"}, {"result": "和局"}, {"result": "和"},
                   {"bet_type": 2}, {"bet_type": "2.0"}):
            c = self._run(bo("Z1", valid=0, wl=0, ba=0, rnd="R1", **kw))
            try:
                self.assertEqual(c.R["zero_win_sub_restored"]["count"], 0, kw)
                self.assertEqual(c.R["classes"]["void"]["count"], 1, kw)
                # 不結算單自己沒對上任何 games 列 → extra
                self.assertEqual(c.R["extra_in_bo"]["count"], 1, kw)
            finally:
                c.close()

    def test_with_bet_amount_not_hung(self):
        c = self._run(bo("Z1", valid=0, wl=0, ba=10, rnd="R1"))
        self.check(c, "零額單類型未判定")

    def test_not_unique_round_blocks(self):
        rows = [bo("X0001", rnd="R1"), bo("V1", valid=0, wl=0, ba=10, rnd="R1", state="不結算"),
                bo("Z1", valid=0, wl=0, ba=0, rnd="R1")]
        c = sc([gm(1, "X0001")], rows)
        self.assertIn("局號不唯一", c.R["classes"]["zero_unknown"]["items"][0]["reason"])
        c.close()

    def test_hung_to_nonpass_main(self):
        games = [gm(1, "X0001"), gm(2, "X0002", status="LOAD_FAIL", bet=0, delta=0)]
        rows = [bo("X0001"), bo("X0002", rnd="R2"), bo("Z2", valid=0, wl=0, ba=0, rnd="R2")]
        c = sc(games, rows)
        try:
            self.assertEqual(c.R["zero_win_sub_restored"]["to_nonpass"], 1)
            self.assertEqual(c.R["classes"]["zero_unknown"]["count"], 0)
            self.assertTrue(c.R["all_reconciled"], c.R["blockers"])
        finally:
            c.close()


class TestD1Reasons(unittest.TestCase):
    def _missing(self, games, rows):
        c = sc(games, rows)
        try:
            return c.R["missing_in_bo"]["items"], c.R
        finally:
            c.close()

    def test_id_is_sub_not_reported_as_absent(self):
        items, R = self._missing([gm(1, "X0001"), gm(2, "S1", bet=0, delta=0)],
                                 [bo("X0001"), bo("S1", valid=0, wl=2, ba=0, rnd="R5")])
        self.assertEqual(len(items), 1)
        self.assertIn("子注單／零額單", items[0]["reason"])
        self.assertNotIn("查無", items[0]["reason"])
        self.assertEqual(items[0]["ids_in_other_class"], {"S1": "子注單"})
        self.assertFalse(R["all_reconciled"])

    def test_id_is_zero_row_not_reported_as_absent(self):
        items, _ = self._missing([gm(1, "X0001"), gm(2, "Z1", bet=0, delta=0)],
                                 [bo("X0001"), bo("Z1", valid=0, wl=0, ba=10, result="輸")])
        self.assertIn("子注單／零額單", items[0]["reason"])
        self.assertEqual(items[0]["ids_in_other_class"], {"Z1": "零額單"})

    def test_truly_absent_still_says_absent(self):
        items, _ = self._missing([gm(1, "X0001"), gm(2, "X9", bet=0, delta=0)], [bo("X0001")])
        self.assertEqual(items[0]["reason"], "bo_betid 於後台查無")
        self.assertEqual(items[0]["ids_in_other_class"], {})

    def test_mixed_reason(self):
        items, _ = self._missing([gm(1, ["S1", "X9"], bet=0, delta=0)],
                                 [bo("S1", valid=0, wl=2, ba=0, rnd="R5")])
        self.assertIn("部分單號後台查無", items[0]["reason"])


class TestD2NonpassSubs(unittest.TestCase):
    def test_sub_of_nonpass_main_hung_not_blocking(self):
        games = [gm(1, "X0001"), gm(2, "X0002", status="LOAD_FAIL", bet=10, delta=-8)]
        rows = [bo("X0001"), bo("X0002", rnd="R2"), bo("S2", valid=0, wl=2, ba=0, rnd="R2")]
        c = sc(games, rows)
        try:
            R = c.R
            self.assertEqual(R["sub_restored_nonpass"]["count"], 1)
            self.assertEqual(R["sub_restored_nonpass"]["items"][0]["reason"], "掛回非通過款主單")
            self.assertEqual(R["sub_unrestored"]["count"], 0)
            it = R["not_passing_booked"]["items"][0]
            self.assertEqual((it["bo_valid_bet"], it["bo_winlose"], it["delta_diff"]), (10.0, -8.0, 0.0))
            self.assertTrue(R["all_reconciled"], R["blockers"])
        finally:
            c.close()

    def test_sub_of_nonpass_main_wrong_name_unrestored(self):
        games = [gm(1, "X0001"), gm(2, "X0002", status="LOAD_FAIL", bet=0, delta=0)]
        rows = [bo("X0001"), bo("X0002", rnd="R2"), bo("S2", valid=0, wl=2, ba=0, rnd="R2", game="GameQ")]
        c = sc(games, rows)
        try:
            self.assertEqual(c.R["sub_unrestored"]["count"], 1)
        finally:
            c.close()


class TestD3Negation(unittest.TestCase):
    def test_negated_not_void(self):
        for t in ("未取消", "非和局", "不取消", "無取消", "未不結算"):
            self.assertFalse(rb.void_hint({"state": t}), t)
            self.assertFalse(rb.void_hint({"result": t}), t)

    def test_plain_keywords_void(self):
        for t in ("取消", "已取消", "不結算", "本局不結算", "和局", "莊閒和局", "未取消，取消", "無效取消"):
            self.assertTrue(rb.void_hint({"state": t}), t)

    def test_negated_zero_row_classified_unknown_in_cli(self):
        c = sc([gm(1, "X0001")], [bo("X0001"), bo("X0002", valid=0, wl=0, ba=10, state="未取消")])
        try:
            self.assertEqual(c.R["classes"]["void"]["count"], 0)
            self.assertEqual(c.R["classes"]["zero_unknown"]["count"], 1)
        finally:
            c.close()


class TestD4SimplifiedSubtotal(unittest.TestCase):
    def test_simplified(self):
        for w in ("小计", "总计", "合计"):
            rows = base_bo() + [{"betid": "", "game": w, "bet_amount": "20", "valid_bet": "20", "winlose": "-20"}]
            c = sc(base_games(), rows, meta={"page_total": 2})
            try:
                self.assertEqual(c.R["bo"]["subtotal_excluded"], 1, w)
                self.assertTrue(c.R["all_reconciled"], c.R["blockers"])
            finally:
                c.close()


class TestD5RoundsParse(Blk):
    def _g(self, **kw):
        g = gm(1, "X0001")
        g.update(kw)
        return g

    def test_bad_rounds_count_blocks_separately(self):
        c = sc([self._g(rounds_count="abc")], [bo("X0001")])
        self.assertEqual(c.R["rounds_parse_failures"]["count"], 1)
        self.assertEqual(c.R["rounds_unknown"]["count"], 0)
        self.check(c, "輪數欄位存在但解析不了")

    def test_bad_does_not_fall_through_to_attempted(self):
        c = sc([self._g(rounds_count="abc", rounds_attempted=1)], [bo("X0001")])
        self.assertEqual(c.R["rounds_parse_failures"]["count"], 1)
        c.close()

    def test_bad_attempted(self):
        g = self._g(rounds_attempted=-1)
        del g["rounds_count"]
        c = sc([g], [bo("X0001")])
        self.assertEqual(c.R["rounds_parse_failures"]["items"][0]["field"], "rounds_attempted")
        c.close()

    def test_fraction_is_bad(self):
        c = sc([self._g(rounds_count=1.5)], [bo("X0001")])
        self.assertEqual(c.R["rounds_parse_failures"]["count"], 1)
        c.close()

    def test_null_or_empty_is_absent_not_bad(self):
        for v in (None, ""):
            g = self._g(rounds_count=v)
            c = sc([g], [bo("X0001")])
            try:
                self.assertEqual(c.R["rounds_parse_failures"]["count"], 0, v)
                self.assertEqual(c.R["rounds_unknown"]["count"], 1, v)
            finally:
                c.close()

    def test_string_number_ok(self):
        c = sc([self._g(rounds_count="1")], [bo("X0001")])
        try:
            self.assertEqual(c.R["rounds_parse_failures"]["count"], 0)
            self.assertTrue(c.R["all_reconciled"], c.R["blockers"])
        finally:
            c.close()


class TestD6Reasons(unittest.TestCase):
    def _reason(self, rows, games=None):
        c = sc(games or [gm(1, "X0001")], rows)
        try:
            return c.R["sub_unrestored"]["items"][0]["reason"]
        finally:
            c.close()

    def test_zero_times(self):
        self.assertEqual(self._reason([bo("X0001", rnd="R1"), bo("S1", valid=0, wl=2, ba=0, rnd="R9")]),
                         "局號無對應主單")

    def test_more_than_once(self):
        self.assertEqual(self._reason([bo("X0001", rnd="R1"), bo("X0002", rnd="R1"),
                                       bo("S1", valid=0, wl=2, ba=0, rnd="R1")]), "局號不唯一")

    def test_unmatched_main(self):
        self.assertEqual(self._reason([bo("X0001", rnd="R1"), bo("X0002", rnd="R2"),
                                       bo("S1", valid=0, wl=2, ba=0, rnd="R2")]), "局號對到的主單未配對")

    def test_no_round(self):
        self.assertEqual(self._reason([bo("X0001", rnd="R1"), bo("S1", valid=0, wl=2, ba=0)]), "無局號")


class TestD7Fields(unittest.TestCase):
    def test_none_diff_when_games_number_missing(self):
        games = [gm(1, "X0001"), gm(2, "X0002", status="LOAD_FAIL", bet=None, delta=None)]
        c = sc(games, [bo("X0001"), bo("X0002")])
        try:
            it = c.R["not_passing_booked"]["items"][0]
            self.assertIsNone(it["bet_diff"])
            self.assertIsNone(it["delta_diff"])
            self.assertIn("bet 差 ?、delta 差 ?", c.proc.stdout)
        finally:
            c.close()


# ======================================================================
# 第三輪雙審退回後
# ======================================================================
class TestR3NonpassOtherClass(unittest.TestCase):
    def test_unknown_game_pinned_to_sub_is_booked_not_vanished(self):
        games = base_games() + [gm(3, "S1", status="待查", bet=0, delta=0)]
        c = sc(games, base_bo() + [bo("S1", valid=0, wl=2, ba=0, rnd="R9")])
        try:
            R = c.R
            self.assertEqual(R["not_passing_booked"]["count"], 1)
            it = R["not_passing_booked"]["items"][0]
            self.assertEqual(it["booked_classes"], {"S1": "子注單"})
            self.assertEqual(it["suggestion"], "建議同款再投注一次")
            self.assertEqual(R["not_passing_unbooked"]["count"], 0)
            self.assertIn("單號對到非主單類別：{'S1': '子注單'}", c.proc.stdout)
            self.assertEqual(R["blockers"], ["子注單所屬局未還原 1"])  # 該單自己的類別仍擋
            self.assertFalse(R["all_reconciled"])
        finally:
            c.close()

    def test_failed_game_pinned_to_zero_row(self):
        games = base_games() + [gm(3, "Z1", status="LOAD_FAIL", bet=0, delta=0)]
        c = sc(games, base_bo() + [bo("Z1", valid=0, wl=0, ba=10, result="輸")])
        try:
            it = c.R["not_passing_booked"]["items"][0]
            self.assertEqual(it["booked_classes"], {"Z1": "零額單"})
            self.assertNotIn("suggestion", it)
            self.assertEqual(c.R["not_passing_unbooked"]["count"], 0)
            self.assertEqual(c.R["blockers"], ["零額單類型未判定 1"])
            self.assertFalse(c.R["all_reconciled"])
        finally:
            c.close()

    def test_source_a_never_in_unbooked(self):
        games = base_games() + [gm(3, None, status="待查", bet=0, delta=0, origin=None),
                                gm(4, "X9", status="PASS_PARTIAL", bet=0, delta=0)]
        c = sc(games, base_bo())
        try:
            a_idx = {g["idx"] for g in games if rb.is_passing_family(g["status"])}
            for it in c.R["not_passing_unbooked"]["items"]:
                self.assertNotIn(it["games_idx"], a_idx)
            self.assertEqual([it["games_idx"] for it in c.R["not_passing_unbooked"]["items"]], [3])
        finally:
            c.close()


class TestR3VoidList(unittest.TestCase):
    def test_new_words_are_void(self):
        for t in ("不结算", "作廢", "作废", "撤銷", "撤销", "退款", "無效", "无效", "流局", "平局",
                  "VOID", "Void", "voided", "Cancelled", "CANCEL", "canceled", "refund", "Refunded", "tie", "TIE"):
            self.assertTrue(rb.void_hint({"result": t}), t)
            self.assertTrue(rb.void_hint({"state": "xx " + t}), t)

    def test_negated_or_embedded_not_void(self):
        for t in ("沒取消", "没取消", "未作廢", "not void", "non-cancelled", "non-refund", "uncancelled",
                  "avoided", "tied-up-ish"[:0] + "stied", "已結算", "輸", "贏", "有效"):
            self.assertFalse(rb.void_hint({"result": t}), t)

    def test_cli_hang_vs_void_for_new_words(self):
        for word, expect_void in (("沒取消", False), ("作废", True), ("void", True), ("Refund", True),
                                  ("不结算", True), ("已結算", False)):
            rows = [bo("X0001", rnd="R1"), bo("Z1", valid=0, wl=0, ba=0, rnd="R1", result=word)]
            c = sc([gm(1, "X0001")], rows)
            try:
                R = c.R
                self.assertEqual(R["classes"]["void"]["count"], 1 if expect_void else 0, word)
                self.assertEqual(R["zero_win_sub_restored"]["count"], 0 if expect_void else 1, word)
            finally:
                c.close()


class TestR3RoundKey(Blk):
    def test_placeholder_rounds_never_hang(self):
        for ph in ("遊戲商未提供", "-", "N/A"):
            games = [gm(1, "X0001")]
            rows = [bo("X0001", rnd=ph)] + [bo(f"Z{i}", valid=0, wl=0, ba=0, rnd=ph) for i in range(5)]
            c = sc(games, rows)
            try:
                R = c.R
                self.assertEqual(R["zero_win_sub_restored"]["count"], 0, ph)
                self.assertEqual(R["classes"]["zero_unknown"]["count"], 5, ph)
                self.assertTrue(all(it["reason"].endswith("局號不含數字（視為佔位）") for it in R["classes"]["zero_unknown"]["items"]))
                self.assertFalse(R["all_reconciled"])
            finally:
                c.close()

    def test_round_key_strip_green(self):
        rows = [bo("X0001", rnd=" R1 "), bo("S1", valid=0, wl=2, ba=0, rnd="R1")]
        c = sc([gm(1, "X0001", delta=-8)], rows)
        try:
            self.assertEqual(c.R["sub_restored"]["count"], 1)
            self.assertTrue(c.R["all_reconciled"], c.R["blockers"])
        finally:
            c.close()

    def test_numeric_round_keeps_working(self):
        self.assertEqual(rb.round_key(" 124622192 "), "124622192")
        self.assertIsNone(rb.round_key("遊戲商未提供"))
        self.assertIsNone(rb.round_key(" "))
        self.assertIsNone(rb.round_key(None))


class TestR3NameScopedUniqueness(unittest.TestCase):
    def _rows(self, ga, gb, gs):
        return [bo("X0001", game=ga, rnd="1"), bo("X0002", game=gb, rnd="1"),
                bo("S1", valid=0, wl=2, ba=0, rnd="1", game=gs)]

    def test_both_named_scoped_by_game(self):
        games = [gm(1, "X0001", delta=-8), gm(2, "X0002")]
        c = sc(games, self._rows("GameA", "GameB", "GameA"))
        try:
            self.assertEqual(c.R["sub_restored"]["count"], 1)
            self.assertTrue(c.R["all_reconciled"], c.R["blockers"])
        finally:
            c.close()

    def test_no_names_falls_back_to_global(self):
        games = [gm(1, "X0001", delta=-8), gm(2, "X0002")]
        c = sc(games, self._rows(None, None, None))
        try:
            self.assertEqual(c.R["sub_unrestored"]["items"][0]["reason"], "局號不唯一")
            self.assertFalse(c.R["all_reconciled"])
        finally:
            c.close()

    def test_sub_named_main_unnamed_counts_as_same_round(self):
        games = [gm(1, "X0001", delta=-8), gm(2, "X0002")]
        c = sc(games, self._rows(None, "GameB", "GameA"))
        try:
            # 子單 GameA：X0001 無名（算同局）、X0002 名不同（不算）→ 唯一 → 掛 X0001
            self.assertEqual(c.R["sub_restored"]["count"], 1)
        finally:
            c.close()

    def test_same_name_same_round_twice_not_unique(self):
        games = [gm(1, "X0001", delta=-8), gm(2, "X0002")]
        c = sc(games, self._rows("GameA", "GameA", "GameA"))
        try:
            self.assertEqual(c.R["sub_unrestored"]["items"][0]["reason"], "局號不唯一")
        finally:
            c.close()


class TestR3SurvivorGaps(unittest.TestCase):
    def test_sub_round_only_matches_nonpass_void_not_hung(self):
        games = [gm(1, "X0001"), gm(2, "X0002", status="LOAD_FAIL", bet=0, delta=0)]
        rows = [bo("X0001"), bo("X0002", valid=0, wl=0, ba=10, rnd="R2", state="不結算"),
                bo("S2", valid=0, wl=2, ba=0, rnd="R2")]
        c = sc(games, rows)
        try:
            self.assertEqual(c.R["sub_unrestored"]["items"][0]["reason"], "局號對到的主單未配對")
        finally:
            c.close()

    def test_sub_round_matches_a_void_not_hung(self):
        games = [gm(1, "X0001", bet=0, delta=0)]
        rows = [bo("X0001", valid=0, wl=0, ba=10, rnd="R2", state="不結算"),
                bo("S2", valid=0, wl=2, ba=0, rnd="R2")]
        c = sc(games, rows)
        try:
            self.assertEqual(c.R["sub_unrestored"]["items"][0]["reason"], "局號對到的主單未配對")
        finally:
            c.close()

    def test_zero_win_candidate_pinned_gets_d1_reason(self):
        c = sc([gm(1, "X0001"), gm(2, "Z1", bet=0, delta=0)], [bo("X0001"), bo("Z1", valid=0, wl=0, ba=0)])
        try:
            it = c.R["missing_in_bo"]["items"][0]
            self.assertIn("子注單／零額單", it["reason"])
            self.assertEqual(it["ids_in_other_class"], {"Z1": "零額單"})
        finally:
            c.close()

    def test_unknown_class_pinned_gets_d1_reason(self):
        c = sc([gm(1, "X0001"), gm(2, "U1", bet=0, delta=0)], [bo("X0001"), bo("U1", valid=0, wl=-3, ba=0)])
        try:
            it = c.R["missing_in_bo"]["items"][0]
            self.assertEqual(it["ids_in_other_class"], {"U1": "未知類別"})
            self.assertNotIn("查無", it["reason"])
        finally:
            c.close()

    def test_unconfirmed_lists_other_class(self):
        g = gm(1, ["S1"], origin="betid", bet=0, delta=0)
        c = sc([g, gm(2, "X0001")], [bo("X0001"), bo("S1", valid=0, wl=2, ba=0, rnd="R9")])
        try:
            self.assertEqual(c.R["unconfirmed_origin"]["items"][0]["ids_in_other_class"], {"S1": "子注單"})
        finally:
            c.close()

    def test_nonzero_zero_row_occupies_round(self):
        rows = [bo("X0001", rnd="R1"), bo("V1", valid=0, wl=0, ba=10, rnd="R1", result="輸"),
                bo("S1", valid=0, wl=2, ba=0, rnd="R1")]
        c = sc([gm(1, "X0001", delta=-8)], rows)
        try:
            self.assertEqual(c.R["sub_unrestored"]["items"][0]["reason"], "局號不唯一")
        finally:
            c.close()

    def test_stuck_name_stripped(self):
        stuck = {"idx": 2, "status": "STUCK_RECOVERED", "name": " GameZ ", "bet": 0, "delta": 0}
        c = sc([gm(1, "X0001"), stuck], [bo("X0001"), bo("X0002", game="GameZ")])
        try:
            self.assertEqual(c.R["suspected_stuck_debited"]["count"], 1)
        finally:
            c.close()

    def test_zero_win_count_includes_nonpass_part(self):
        games = [gm(1, "X0001"), gm(2, "X0002", status="LOAD_FAIL", bet=0, delta=0)]
        rows = [bo("X0001"), bo("X0002", rnd="R2"), bo("Z2", valid=0, wl=0, ba=0, rnd="R2")]
        c = sc(games, rows)
        try:
            self.assertEqual(c.R["classes"]["zero_win_sub"]["count"], 1)
            self.assertEqual(c.R["zero_win_sub_restored"]["count"], 0)
            self.assertIn("零贏子單（全 0 零額單）掛回 0（掛回非通過款主單 1）", c.proc.stdout)
        finally:
            c.close()

    def test_markdown_counts_zero_win_and_nonpass_subs(self):
        games = [gm(1, "X0001"), gm(2, "X0002", status="LOAD_FAIL", bet=0, delta=-0)]
        rows = [bo("X0001", rnd="R1"), bo("Z1", valid=0, wl=0, ba=0, rnd="R1"),
                bo("X0002", rnd="R2", valid=10, wl=-8), bo("S2", valid=0, wl=2, ba=0, rnd="R2")]
        c = sc(games, rows)
        try:
            out = c.proc.stdout
            self.assertIn("零贏子單（全 0 零額單）掛回 1（掛回非通過款主單 0）；子注單掛回非通過款主單 1", out)
        finally:
            c.close()

    def test_markdown_rounds_parse_failure_line(self):
        g = gm(1, "X0001")
        g["rounds_count"] = "abc"
        c = sc([g], [bo("X0001")])
        try:
            self.assertIn("輪數欄位存在但解析不了 1 列", c.proc.stdout)
        finally:
            c.close()

    def test_zero_win_note_has_no_discriminator_wording(self):
        c = sc(base_games(), base_bo())
        try:
            self.assertNotIn("無判別欄", c.R["zero_win_sub_restored"]["note"])
        finally:
            c.close()


class TestR3MarkdownReasons(unittest.TestCase):
    def test_reasons_printed(self):
        games = [gm(1, "X0001"), gm(2, "S1", bet=0, delta=0), gm(3, ["X0003", "S3"], bet=10, delta=-10),
                 gm(4, ["G9"], origin="betid", bet=0, delta=0)]
        rows = [bo("X0001", rnd="R1"), bo("S1", valid=0, wl=2, ba=0, rnd="R9"),
                bo("X0003"), bo("S3", valid=0, wl=2, ba=0, rnd="R8"),
                bo("Z7", valid=0, wl=0, ba=10, result="輸")]
        c = sc(games, rows)
        try:
            out = c.proc.stdout
            self.assertIn("### 明細與原因", out)
            self.assertIn("missing_in_bo idx=2 原因：單號在後台但為子注單／零額單（不應釘回）", out)
            self.assertIn("{'S1': '子注單'}", out)
            self.assertIn("已確認來源部分查無或指到非主單 idx=3", out)
            self.assertIn("注單號來源未確認 idx=4", out)
            self.assertIn("子注單所屬局未還原 betid=S1 round_id=R9 原因：局號無對應主單", out)
            self.assertIn("零額單類型未判定 betid=Z7", out)
            self.assertIn("原因：有判別欄但無取消", out)
        finally:
            c.close()

    def test_blocker_text_covers_non_main(self):
        g = gm(1, ["X0001", "S1"], bet=10, delta=-10)
        c = sc([g], [bo("X0001"), bo("S1", valid=0, wl=2, ba=0, rnd="R9")])
        try:
            self.assertTrue(any("指到非主單" in b for b in c.R["blockers"]), c.R["blockers"])
        finally:
            c.close()


# ======================================================================
# 第四輪：英文字首比對、否定只認 not/non、佔位 reason、明細補齊
# ======================================================================
class TestR4English(unittest.TestCase):
    def test_camel_and_prefix_variants_hit(self):
        for t in ("BetCancelled", "RoundVoided", "TieGame", "CancelBet", "voidable", "refunding",
                  "cancellation", "Draw", "PUSH", "ties", "tied", "tie", "Order No: Cancelled",
                  "no refund", "never void"):
            self.assertTrue(rb.void_hint({"result": t}), t)

    def test_suffix_and_embedded_not_hit(self):
        for t in ("tiebreak", "pushy", "drawn", "pushed", "uncancelled", "avoided", "stied", "outdrawn",
                  "已結算", "輸"):
            self.assertFalse(rb.void_hint({"result": t}), t)

    def test_only_not_and_non_negate(self):
        for t in ("not cancelled", "NOT void", "non-refund", "Not Voided", "non cancel"):
            self.assertFalse(rb.void_hint({"result": t}), t)
        for t in ("no cancel", "never void", "without refund", "wasn't void"):
            self.assertTrue(rb.void_hint({"result": t}), t)

    def test_chinese_wu_quxiao_hangs(self):
        rows = [bo("X0001", rnd="R1"), bo("Z1", valid=0, wl=0, ba=0, rnd="R1", result="无取消")]
        c = sc([gm(1, "X0001")], rows)
        try:
            self.assertEqual(c.R["zero_win_sub_restored"]["count"], 1)
            self.assertEqual(c.R["classes"]["void"]["count"], 0)
        finally:
            c.close()


class TestR4PlaceholderReason(unittest.TestCase):
    def test_reasons(self):
        for rnd, want in (("遊戲商未提供", "局號不含數字（視為佔位）"), ("-", "局號不含數字（視為佔位）"),
                          (None, "無局號"), ("", "無局號"), ("  ", "無局號")):
            c = sc([gm(1, "X0001")], [bo("X0001", rnd="R1"), bo("S1", valid=0, wl=2, ba=0, rnd=rnd)])
            try:
                self.assertEqual(c.R["sub_unrestored"]["items"][0]["reason"], want, repr(rnd))
            finally:
                c.close()


class TestR4MarkdownDetails(unittest.TestCase):
    def test_all_detail_lines(self):
        games = [gm(1, "X0001"), gm(2, ["X0002", "X0003"], bet=20, delta=-20), gm(3, "X0006", bet=0, delta=0),
                 gm(4, ["X0010", "G404"], origin="betid", status="LOAD_FAIL", bet=0, delta=0)]
        games[1]["rounds_count"] = 3
        rows = [bo("X0001"), bo("X0002"), bo("X0003"), bo("X0006", valid=0, wl=0, ba=0, state="不結算"),
                bo("X0010", valid=5, wl=-5),
                bo("X0099", valid=7, wl=-7, game="GameQ"),                        # extra
                bo("U1", valid=0, wl=-3, ba=0),                                   # 未知類別
                bo("X0001", valid=1),                                             # 重複
                bo("P1", valid="abc", wl=0, ba=0),                                # 數字解析失敗
                {"betid": "", "game": "GameA", "bet_amount": "5", "valid_bet": "5", "winlose": "-5"}]  # 無單號
        c = sc(games, rows)
        try:
            out = c.proc.stdout
            self.assertIn("  - extra_in_bo betid=X0099 game=GameQ", out)
            self.assertIn("  - 輪數核對不符 idx=2 預期 3、games 單號 2、後台找到 2", out)
            self.assertIn("  - 未知類別注單 betid=U1", out)
            self.assertIn("  - 重複注單號 betid=X0001", out)
            self.assertIn("  - 數字解析失敗 第 9 行 betid=P1 欄 valid_bet 值 'abc'", out)
            self.assertIn("  - 無單號非小計列 第 10 行 game=GameA", out)
            self.assertIn("後台查無單號 ['G404']", out)
        finally:
            c.close()

    def test_nonpass_booked_not_found_ids_in_json(self):
        games = base_games() + [gm(3, ["X0003", "G9"], status="待查", bet=0, delta=0)]
        c = sc(games, base_bo() + [bo("X0003")])
        try:
            self.assertEqual(c.R["not_passing_booked"]["items"][0]["ids_not_found"], ["G9"])
        finally:
            c.close()


if __name__ == "__main__":
    unittest.main()
