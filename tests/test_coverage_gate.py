# -*- coding: utf-8 -*-
"""PR-C2 測試：覆蓋判定、清單載入、敘述矛盾偵測、idx 非整數。純標準庫 unittest。

fixture 全為合成資料（字母代號、無品牌詞）。每個行為各有「必紅」與「必綠」樣本。
"""
import json
import os
import sys
import tempfile
import unittest

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from test_games_schema import (D, NEW, Base, gl, jl, nrow, _read, GEN_QA, GEN_ART, GEN_DETAIL)  # noqa: E402
import report_common as rc  # noqa: E402


def rows_of(*list_idx, **kw):
    """list_idx 給定的合成列；idx 依序 1..n（執行序），list_idx 獨立（可跳號）。"""
    out = []
    for i, li in enumerate(list_idx, 1):
        out.append(nrow(i, list_idx=li, code=f"C{li}", name=f"Game{li}", **kw))
    return out


def meta(**kw):
    m = dict(NEW)
    m.update(kw)
    return m


class Gate(Base):
    """三支產生器同一 fixture 的 all_green／rc 一律一致。"""

    def three(self, d):
        a = d.art()[0]
        q = d.qa("simple")[0]
        f = d.qa("full")[0]
        t = d.detail()[0]
        return a, q, f, t

    def greens(self, d):
        ps = self.three(d)
        for p in ps:
            self.assertEqual(p.returncode, 0, p.stderr)
        gs = [jl(p)["all_green"] for p in ps]
        self.assertEqual(len(set(gs)), 1, f"四個輸出的 all_green 不一致：{gs}")
        return gs[0]

    def cov(self, rows, glist, m=None):
        return rc.coverage_check(rows, glist, NEW if m is None else m)


class CoverageUnit(Gate):
    def test_same_count_different_members_blocked(self):
        # 款數相等（2＝2）但成員不同：預期 {1,3}、實跑 {1,2}
        c = self.cov(rows_of(1, 2), [{"idx": i} for i in (1, 2, 3)], meta(planned_list_idx=[1, 3]))
        self.assertTrue(c["blocks"])
        self.assertEqual(c["missing"], [3])
        # 必綠對照：成員相同
        c = self.cov(rows_of(1, 3), [{"idx": i} for i in (1, 2, 3)], meta(planned_list_idx=[1, 3]))
        self.assertFalse(c["blocks"])

    def test_full_list_partial_blocked_and_full_green(self):
        gl3 = gl(3)
        self.assertTrue(self.cov(rows_of(1, 2), gl3)["blocks"])
        self.assertIn("清單 3 款只跑 2 款", self.cov(rows_of(1, 2), gl3)["reasons"][0])
        c = self.cov(rows_of(1, 2, 3), gl3)
        self.assertFalse(c["blocks"])
        self.assertEqual(c["text"], "3/3")

    def test_status_does_not_matter_for_coverage(self):
        # 跑過但 FAIL 仍算覆蓋（覆蓋不看狀態）
        c = self.cov(rows_of(1, 2, 3, status="LOAD_FAIL"), gl(3))
        self.assertFalse(c["blocks"])
        self.assertEqual(c["text"], "3/3")

    def test_outside_list_is_hint_not_coverage(self):
        c = self.cov(rows_of(1, 2, 9), gl(2))
        self.assertFalse(c["blocks"])
        self.assertEqual(c["outside"], [9])
        self.assertTrue(any("不在清單內" in n for n in c["notes"]))
        # 清單外的款不能補洞：跑 {1,9}，清單 {1,2} → 缺 2
        c = self.cov(rows_of(1, 9), gl(2))
        self.assertTrue(c["blocks"])
        self.assertEqual(c["missing"], [2])

    def test_partial_confirmed_numbers_must_match(self):
        g = gl(5)
        r = rows_of(1, 2, 3)
        bad = self.cov(r, g, meta(partial_confirmed={"missing_list_idx": [4], "note": "x"}))
        self.assertTrue(bad["blocks"])                                   # 數字對不上
        self.assertIn("不符", bad["reasons"][0])
        bad = self.cov(r, g, meta(partial_confirmed={"missing_list_idx": [4, 6]}))
        self.assertTrue(bad["blocks"])                                   # 款數相同但成員不同
        bad = self.cov(r, g, meta(partial_confirmed={"missing_list_idx": [4, 5, 6]}))
        self.assertTrue(bad["blocks"])                                   # 多報
        ok = self.cov(r, g, meta(partial_confirmed={"missing_list_idx": [5, 4], "note": "只驗前三款"}))
        self.assertFalse(ok["blocks"])
        self.assertTrue(any("測試人員確認本次只跑 3/5 款" in n and "只驗前三款" in n for n in ok["notes"]))

    def test_planned_unfinished_blocked_finished_green(self):
        g = gl(10)
        m = meta(planned_list_idx=[2, 3, 4], planned_source="--range 2-4")
        self.assertTrue(self.cov(rows_of(2, 3), g, m)["blocks"])         # 指定了沒跑滿
        ok = self.cov(rows_of(2, 3, 4), g, m)
        self.assertFalse(ok["blocks"])                                    # 跑滿＝放行
        self.assertTrue(any("依指定範圍只跑 3/10 款" in n and "--range 2-4" in n for n in ok["notes"]))
        # 沒指定卻少跑：擋
        self.assertTrue(self.cov(rows_of(2, 3, 4), g)["blocks"])

    def test_planned_must_be_subset_of_list(self):
        c = self.cov(rows_of(1, 2), gl(3), meta(planned_list_idx=[1, 2, 99]))
        self.assertTrue(c["blocks"])
        self.assertTrue(any("清單外" in r for r in c["reasons"]))

    def test_no_list(self):
        c = self.cov(rows_of(1, 2), None)
        self.assertTrue(c["blocks"])
        self.assertIn("覆蓋率未知（無清單）", c["reasons"][0])
        self.assertEqual(c["text"], "未知（無清單）")
        ok = self.cov(rows_of(1, 2), None, meta(partial_confirmed={"no_list": True, "note": "n"}))
        self.assertFalse(ok["blocks"])
        self.assertTrue(any("無清單" in n for n in ok["notes"]))
        # no_list: false 不放行
        self.assertTrue(self.cov(rows_of(1, 2), None, meta(partial_confirmed={"no_list": False}))["blocks"])

    def test_unplaced_rows_do_not_cover(self):
        r = rows_of(1, 2)
        del r[1]["list_idx"]
        c = self.cov(r, gl(2))
        self.assertTrue(c["blocks"])
        self.assertEqual(c["unplaced"], 1)
        self.assertTrue(any("缺 list_idx" in n for n in c["notes"]))

    def test_shape_errors_block_in_new(self):
        r, g = rows_of(1, 2), gl(2)
        for bad in (meta(planned_list_idx="1,2"), meta(planned_list_idx=[]), meta(planned_list_idx=[1, "2"]),
                    meta(planned_list_idx=[True]), meta(partial_confirmed=[1]),
                    meta(partial_confirmed={"missing_list_idx": ["3"]}),
                    meta(partial_confirmed={"no_list": "yes"})):
            c = self.cov(r, g, bad)
            self.assertTrue(c["blocks"], bad)
        # 必綠：形狀正確
        self.assertFalse(self.cov(r, g, meta(planned_list_idx=[1, 2], partial_confirmed={"missing_list_idx": []}))["blocks"])

    def test_truncates_many_missing(self):
        c = self.cov(rows_of(1), gl(100))
        self.assertIn("共 99 款", c["reasons"][0])
        self.assertLess(len(c["reasons"][0]), 200)


class CoverageGenerators(Gate):
    def test_partial_blocks_all_four_outputs_consistently(self):
        d = self.mk(rows_of(1, 2), meta=NEW, glist=gl(3))
        self.assertFalse(self.greens(d))
        self.assertIn("清單 3 款只跑 2 款", d.art()[1])
        self.assertIn("覆蓋率：2/3", d.art()[1])
        self.assertIn("清單 3 款只跑 2 款", d.qa("simple")[1])
        self.assertIn("清單 3 款只跑 2 款", d.qa("full")[1])
        self.assertIn("清單 3 款只跑 2 款", d.detail()[1])
        # 必綠
        ok = self.mk(rows_of(1, 2, 3), meta=NEW, glist=gl(3))
        self.assertTrue(self.greens(ok))

    def test_confirmed_partial_green_everywhere(self):
        m = meta(partial_confirmed={"missing_list_idx": [3], "note": "刻意"})
        d = self.mk(rows_of(1, 2), meta=m, glist=gl(3))
        self.assertTrue(self.greens(d))
        self.assertIn("測試人員確認本次只跑 2/3 款", d.qa("simple")[1])
        self.assertIn("測試人員確認本次只跑 2/3 款", d.art()[1])

    def test_planned_green_everywhere(self):
        m = meta(planned_list_idx=[2], planned_source="只測第 2 款")
        d = self.mk(rows_of(2), meta=m, glist=gl(3))
        self.assertTrue(self.greens(d))
        self.assertIn("依指定範圍只跑 1/3 款", d.art()[1])

    def test_no_list_blocked_unless_no_list_confirmed(self):
        d = self.mk(rows_of(1, 2), meta=NEW)
        self.assertFalse(self.greens(d))
        md = d.art()[1]
        self.assertIn("覆蓋率：未知（無清單）", md)
        self.assertNotIn("覆蓋率：2/2", md)
        leg = self.mk(rows_of(1, 2), meta=None)                 # 無 run-meta：致命，四個輸出一致為紅（原 legacy 全綠已移除）
        self.assertFalse(self.greens(leg))
        ok = self.mk(rows_of(1, 2), meta=meta(partial_confirmed={"no_list": True, "note": "n"}))
        self.assertTrue(self.greens(ok))

    def test_shape_error_blocks(self):
        d = self.mk(rows_of(1, 2), meta=meta(planned_list_idx="x"), glist=gl(2))
        self.assertFalse(self.greens(d))
        self.assertIn("planned_list_idx 形狀錯", d.art()[1])

    def test_same_fixture_consistent_over_matrix(self):
        cases = [
            (rows_of(1, 2), NEW, gl(2)), (rows_of(1), NEW, gl(2)), (rows_of(1, 2), None, gl(5)),     # 無 run-meta（致命）：四輸出仍須一致
            (rows_of(1, 2, status="LOAD_FAIL"), NEW, gl(2)), (rows_of(1, 2), NEW, None),
            (rows_of(1, 2), meta(partial_confirmed=[1]), gl(2)),
        ]
        for r, m, g in cases:
            self.greens(self.mk(r, meta=m, glist=g))        # greens 內部斷言四輸出一致


class ListLoading(Gate):
    def test_top_level_list_readable(self):
        d = self.mk(rows_of(1, 2), meta=NEW, glist=gl(2))      # glist 本身即頂層 list
        self.assertTrue(self.greens(d))
        wrapped = self.mk(rows_of(1, 2), meta=NEW, glist={"games": gl(2)})
        self.assertTrue(self.greens(wrapped))
        self.assertEqual(rc.load_game_list(os.path.join(d.rd, "full-game-list.json")), gl(2))

    def test_broken_list_nonzero_exit(self):
        for text in ("{not json", "{}", "3", '"x"', "null", '{"games": 3}', '["a", "b"]', "[1]"):
            d = self.mk(rows_of(1), meta=NEW)
            with open(os.path.join(d.rd, "full-game-list.json"), "w", encoding="utf-8") as f:
                f.write(text)
            for name, p in zip(("art", "simple", "full", "detail"), self.three(d)):
                self.assertNotEqual(p.returncode, 0, f"{name} 對壞清單 {text!r} 應非零退出")
                self.assertIn("full-game-list.json", p.stderr, name)
        # 必綠對照：缺檔不是壞檔
        self.assertEqual(self.three(self.mk(rows_of(1), meta=NEW))[0].returncode, 0)

    def test_run_meta_top_level_list_no_crash(self):
        d = self.mk(rows_of(1, 2), meta="[1, 2]", glist=gl(2))
        for p in self.three(d):
            self.assertEqual(p.returncode, 0, p.stderr)
            self.assertFalse(jl(p)["all_green"])                   # 驗證器 fatal → 不綠
            self.assertNotIn("Traceback", p.stderr)
        bad = self.mk(rows_of(1, 2), meta="{oops", glist=gl(2))
        for p in self.three(bad):
            self.assertEqual(p.returncode, 0, p.stderr)
            self.assertFalse(jl(p)["all_green"])


class NarrativeConflict(Gate):
    def conflicts(self, text, green):
        return rc.narrative_conflicts({"verdict": {"paragraphs": [text]}}, green)

    def test_negated_not_flagged(self):
        for t in ("本次非全綠", "並非全綠", "不算全綠", "未達全綠", "尚未全綠", "無法全綠", "不是全綠",
                  "全綠：否", "全綠：否（覆蓋不足）", "是否全綠需人確認", "「非」全綠", "<b>非</b>全綠"):
            self.assertEqual(self.conflicts(t, False), [], t)

    def test_affirmative_flagged_only_when_not_green(self):
        for t in ("本次全綠", "結果全綠，可放行", "<b>全</b>綠", "全綠：是"):
            self.assertEqual(len(self.conflicts(t, False)), 1, t)
            self.assertEqual(self.conflicts(t, True), [], t)            # 真全綠時不報

    def test_no_false_pass_claim_flagged_any_state(self):
        for t in ("無假 PASS", "無假PASS", "無  假   pass", "<i>無假</i> PASS"):
            self.assertEqual(len(self.conflicts(t, True)), 1, t)
            self.assertEqual(len(self.conflicts(t, False)), 1, t)
        self.assertEqual(self.conflicts("沒有假的結果", True), [])

    def test_recursive_all_string_fields(self):
        nar = {"a": [{"b": {"c": ["x", "全綠"]}}], "alerts": ["ok"]}
        self.assertEqual(len(rc.narrative_conflicts(nar, False)), 1)

    def test_report_shows_red_box_both_variants_and_keeps_all_green(self):
        d = self.mk(rows_of(1, 2, status="LOAD_FAIL"), meta=NEW, glist=gl(2))
        inp = os.path.join(d.rd, "nar.json")
        with open(inp, "w", encoding="utf-8") as f:
            json.dump({"verdict": {"paragraphs": ["本次全綠，無假 PASS"]}}, f, ensure_ascii=False)
        for variant in ("simple", "full"):
            out = os.path.join(d.rd, f"q-{variant}.html")
            p = d.run([GEN_QA, d.rd, "--variant", variant, "--out", out, "--input", inp])
            self.assertEqual(p.returncode, 0, p.stderr)
            j = jl(p)
            self.assertFalse(j["all_green"])
            self.assertEqual(j["narrative_conflicts"], 2)
            self.assertIn("敘述與判定矛盾", _read(out))
        # 必綠：否定句不出現紅框
        with open(inp, "w", encoding="utf-8") as f:
            json.dump({"verdict": {"paragraphs": ["本次非全綠"]}}, f, ensure_ascii=False)
        out = os.path.join(d.rd, "q2.html")
        p = d.run([GEN_QA, d.rd, "--variant", "simple", "--out", out, "--input", inp])
        self.assertNotIn("敘述與判定矛盾", _read(out))
        self.assertEqual(jl(p)["narrative_conflicts"], 0)


class BadIdx(Gate):
    def fixture(self, bad_idx, profile_meta=NEW):
        rows = [nrow(1), nrow(2), nrow(3), nrow(4)]
        rows[2]["idx"] = bad_idx          # 第 3 款 idx 壞；list_idx 仍在 → 覆蓋仍齊
        return self.mk(rows, meta=profile_meta, glist=gl(4))

    def test_non_integer_idx_not_green_and_not_in_chain(self):
        for bad in (None, 3.5, True, "3", 3.0):
            d = self.fixture(bad, NEW)
            self.assertFalse(self.greens(d), bad)
            d = self.fixture(bad)
            p, html = d.qa("full")
            self.assertNotIn("gNone", html, bad)
            self.assertIn("1 列無有效 idx，未納入餘額鏈", html)
            self.assertIn("1 列無有效 idx，未納入餘額鏈", d.qa("simple")[1])
            self.assertIn("1 列無有效 idx，未納入餘額鏈", d.detail()[1])
            self.assertIn("1 列無有效 idx，未納入餘額鏈", d.art()[1])
            self.assertEqual(jl(p)["bad_idx_rows"], 1)

    def test_chain_excludes_bad_idx_rows(self):
        rows = [nrow(1), nrow(2), nrow(3)]
        rows.append(nrow(4, before_bal=5000.0, after_bal=4990.0))   # 若進鏈會製造斷點與曲線點
        rows[-1]["idx"] = None
        d = self.mk(rows, meta=NEW, glist=gl(3))
        j = jl(d.qa("full")[0])
        self.assertEqual(j["chain_breaks"], 0)
        self.assertEqual(j["end_bal"], 960.0)
        # 必綠：全整數 idx 時沒有這段說明
        ok = self.mk([nrow(1), nrow(2)], meta=NEW, glist=gl(2))
        self.assertNotIn("無有效 idx", ok.qa("full")[1])
        self.assertTrue(self.greens(ok))


UNENUM = {"brand": "X", "enumerable": False, "note": "n"}


class Unenumerable(Gate):
    def test_one_pass_row_green(self):
        for marker in (UNENUM, {"unenumerable": True}):
            d = self.mk(rows_of(1), meta=NEW, glist=marker)
            self.assertTrue(self.greens(d), marker)
            self.assertIn("覆蓋率：不可列舉（以對帳為準）", d.art()[1])
            self.assertIn("不可列舉（以對帳為準）", d.qa("simple")[1])

    def test_zero_rows_blocked(self):
        d = self.mk([], meta=NEW, glist=UNENUM)
        for p in self.three(d):
            self.assertEqual(p.returncode, 0, p.stderr)
            self.assertFalse(jl(p)["all_green"])
        c = rc.coverage_check([], [], NEW, unenumerable=True)
        self.assertTrue(c["blocks"])
        self.assertIn("不可列舉清單且無任何測試紀錄", c["reasons"][0])
        self.assertFalse(rc.coverage_check(rows_of(1), [], NEW, unenumerable=True)["blocks"])      # 必綠對照：有一列就不擋

    def test_zero_rows_blocked_without_marker_too(self):
        # 一般情況（有清單／無清單）games 0 列，三支 all_green 本來就是 false
        for m, g in ((NEW, gl(2)), (NEW, None)):
            d = self.mk([], meta=m, glist=g)
            for p in self.three(d):
                self.assertFalse(jl(p)["all_green"], (m, g))

    def test_object_without_marker_is_still_shape_error(self):
        for text in ('{"brand": "X"}', '{"enumerable": true}', '{"unenumerable": false}', '{"enumerable": "no"}'):
            d = self.mk(rows_of(1), meta=NEW)
            with open(os.path.join(d.rd, "full-game-list.json"), "w", encoding="utf-8") as f:
                f.write(text)
            for p in self.three(d):
                self.assertNotEqual(p.returncode, 0, text)
        # 有標記但同時有 games 鍵：照一般清單處理
        d = self.mk(rows_of(1, 2), meta=NEW, glist={"enumerable": False, "games": gl(2)})
        self.assertEqual(jl(d.art()[0])["coverage"], "2/2")

class ReviewFixes(Gate):
    def test_bad_list_entries_block(self):
        r = rows_of(1)
        glist = [{"idx": 1}] + [{"name": f"n{i}"} for i in range(9)]       # 10 項只有 1 項有 idx
        c = self.cov(r, glist)
        self.assertTrue(c["blocks"])
        self.assertIn("9 項 idx 缺／壞", c["reasons"][0])
        for bad in (2.5, True, "x", None):
            self.assertTrue(self.cov(r, [{"idx": 1}, {"idx": bad}])["blocks"], bad)
        dup = self.cov(rows_of(1, 2), [{"idx": 1}, {"idx": 2}, {"idx": 2}])
        self.assertTrue(dup["blocks"])
        self.assertIn("重複", dup["reasons"][0])
        self.assertFalse(self.cov(rows_of(1, 2), [{"idx": 1}, {"idx": 2}])["blocks"])   # 必綠

    def test_unenumerable_shape_error_only_notes(self):
        for bad in (meta(planned_list_idx="x"), meta(partial_confirmed=[1])):
            c = rc.coverage_check(rows_of(1), [], bad, unenumerable=True)
            self.assertFalse(c["blocks"])
            self.assertEqual(c["reasons"], [])
            self.assertTrue(any("形狀錯" in n for n in c["notes"]))
        d = self.mk(rows_of(1), meta=meta(planned_list_idx="x"), glist=UNENUM)
        self.assertTrue(self.greens(d))
        self.assertNotIn("覆蓋不足，不算全綠", d.qa("simple")[1])
        # 對照：同樣形狀錯在一般清單仍擋
        self.assertTrue(rc.coverage_check(rows_of(1), gl(1), meta(planned_list_idx="x"))["blocks"])

    def test_reasons_iff_blocks_invariant(self):
        glists = [None, [], gl(3), [{"idx": 1}, {"idx": 1}], [{"name": "a"}]]
        metas = [{}, NEW, meta(planned_list_idx=[1]), meta(planned_list_idx="x"), meta(planned_list_idx=[9]),
                 meta(partial_confirmed={"missing_list_idx": [3]}), meta(partial_confirmed={"no_list": True}),
                 meta(partial_confirmed=5)]
        rowsets = [[], rows_of(1), rows_of(1, 2, 3), rows_of(1, 9)]
        n = 0
        for g in glists:
            for m in metas:
                for rs in rowsets:
                    for un in (False, True):
                        c = rc.coverage_check(rs, g, m, unenumerable=un)
                        self.assertEqual(bool(c["reasons"]), c["blocks"], (g, m, len(rs), un))
                        n += 1
        self.assertGreater(n, 300)

    def test_reasons_iff_blocks_invariant_for_plan_lists(self):
        """帶標記（或有錨點）的預定清單形狀：reasons 與 blocks 一一對應，且所有原因 kind 都是 data_fix（沒有確認放行的路）。"""
        mk = lambda i, name, **kw: dict({"idx": i, "name": name, "nth": 0, "source": "init_run_meta"}, **kw)
        glists = [
            [mk(1, "Game1")],                                          # 單項標記
            [mk(1, "Game1"), {"idx": 2, "name": "Game2"}],             # 混寫
            [mk(1, "Game1", source="init_run_mata")],                  # 拼錯
            [mk(1, "")],                                               # 空名
            [mk(1, "Game1"), mk(1, "Game1")],                          # 重複 idx 帶標記
            [mk(1, "Game1"), mk(2, "Game2")],
        ]
        anchored = [None, ["Game1"], ["Game1", "Game2"], ["Other"]]
        confirm = [{}, {"partial_confirmed": {"missing_list_idx": [2], "note": "x"}},
                   {"partial_confirmed": {"no_list": True, "list_unusable": "list_idx_bad"}},
                   {"planned_list_idx": [1]}, {"planned_list_idx": "x"}]
        def named(rows, name):
            return [dict(r, name=name) for r in rows]
        rowsets = [[], rows_of(1), rows_of(1, 2), rows_of(1, 7), named(rows_of(1), "Wrong"),
                   [dict(r, list_idx=True) for r in rows_of(1)], [dict(r, list_idx=None) for r in rows_of(1)]]
        n = 0
        for g in glists + [None, [], [{"idx": 1, "name": "Game1"}]]:
            for an in anchored:
                if an is None and not any(isinstance(e, dict) and "source" in e for e in (g or [])):
                    continue                                   # 非預定清單：不在本不變量範圍（上一個測試涵蓋）
                for cf in confirm:
                    m = meta(**cf)
                    if an is not None:
                        m["planned_games"] = an
                    for rs in rowsets:
                        for un in (False, True):
                            c = rc.coverage_check(rs, g, m, unenumerable=un)
                            self.assertEqual(bool(c["reasons"]), c["blocks"], (g, an, cf, len(rs), un))
                            self.assertTrue(all(x["kind"] == "data_fix" for x in c["reason_codes"]), (g, an, cf, c["reason_codes"]))
                            n += 1
        self.assertGreater(n, 800)
        # 方向性：不能只驗「一致」，要有必須擋的樣本
        m = meta(); m["planned_games"] = ["Other"]
        self.assertTrue(rc.coverage_check(rows_of(1), [mk(1, "Game1")], m)["blocks"])           # 錨點與清單名稱不同
        self.assertTrue(rc.coverage_check(named(rows_of(1), "Wrong"), [mk(1, "Game1")], meta())["blocks"])   # 名稱不符列
        m["planned_games"] = ["Game1"]
        self.assertFalse(rc.coverage_check(rows_of(1), [mk(1, "Game1")], m)["blocks"])           # 正對照

    def test_planned_overrun_display(self):
        m = meta(planned_list_idx=[1], planned_source="只測 1")
        c = self.cov(rows_of(1, 2, 3), gl(5), m)
        self.assertFalse(c["blocks"])
        self.assertEqual(c["text"], "指定範圍 1/1；清單內跑過 3/5")
        self.assertTrue(any("指定範圍外的 2 款" in n for n in c["notes"]))
        self.assertEqual(self.cov(rows_of(1, 2, 3), gl(5))["text"], "3/5")      # 無 planned 時維持單一數字
        d = self.mk(rows_of(1, 2, 3), meta=m, glist=gl(5))
        self.assertTrue(self.greens(d))
        for out in (d.art()[1], d.qa("simple")[1], d.qa("full")[1], d.detail()[1]):
            self.assertIn("指定範圍 1/1", out)
            self.assertIn("清單內跑過 3/5", out)

    def test_empty_list_file_is_shape_error(self):
        c = self.cov(rows_of(1), [], meta(partial_confirmed={"no_list": True}))
        self.assertTrue(c["blocks"])                                    # 不能用 no_list 放行
        self.assertTrue(any("空" in r for r in c["reasons"]))
        self.assertEqual(c["text"], "未知（空清單）")                     # 不得顯示成「無清單」
        for payload in ({"games": []}, []):
            d = self.mk(rows_of(1), meta=NEW, glist=payload)
            self.assertFalse(self.greens(d))
            self.assertIn("清單是空的", d.art()[1])
        self.assertFalse(self.cov(rows_of(1), None, meta(partial_confirmed={"no_list": True}))["blocks"])   # 對照：真的無清單可放行

    def test_confirmed_partial_with_zero_ran_released(self):
        m = meta(partial_confirmed={"missing_list_idx": [1, 2, 3], "note": "x"})
        c = self.cov(rows_of(9), gl(3), m)                              # 只跑了清單外的款：預期範圍內 0 款，確認數字吻合→放行
        self.assertFalse(c["blocks"])
        # 未確認／確認值不符→擋（confirmable／zero_ran）
        for mm in (NEW, meta(partial_confirmed={"missing_list_idx": [1, 2]})):
            c = self.cov(rows_of(9), gl(3), mm)
            self.assertTrue(c["blocks"])
            self.assertEqual([(x["code"], x["kind"]) for x in c["reason_codes"]], [("zero_ran", "confirmable")])

    def test_planned_without_source_hint_only(self):
        c = self.cov(rows_of(1), gl(1), meta(planned_list_idx=[1]))
        self.assertFalse(c["blocks"])
        self.assertTrue(any("缺 planned_source" in n for n in c["notes"]))
        c = self.cov(rows_of(1), gl(1), meta(planned_list_idx=[1], planned_source="  "))
        self.assertTrue(any("缺 planned_source" in n for n in c["notes"]))
        c = self.cov(rows_of(1), gl(1), meta(planned_list_idx=[1], planned_source="x"))
        self.assertFalse(any("缺 planned_source" in n for n in c["notes"]))

    def test_detail_json_has_coverage_reasons(self):
        d = self.mk(rows_of(1), meta=NEW, glist=gl(3))
        self.assertTrue(jl(d.detail()[0])["coverage_reasons"])

    def test_n3_tweaks(self):
        def conf(t, g=False):
            return rc.narrative_conflicts({"x": t}, g)
        # 只剝 HTML 標籤樣式：「< 100 … > 0」不被吃掉，後面的「全綠」仍被掃到
        self.assertEqual(len(conf("當 a < 全綠 且 b > 0")), 1)                      # 舊的 <[^>]*> 會把「全綠」整段吃掉
        self.assertEqual(len(conf("&lt;b&gt;全綠&lt;/b&gt;")), 1)                  # unescape 後再剝標籤
        self.assertEqual(len(conf("&#20840;綠")), 1)                                  # 實體還原
        self.assertEqual(conf("&lt;b&gt;非&lt;/b&gt;全綠"), [])
        # 無假 PASS 變體
        for t in ("沒有假 PASS", "沒有 假PASS", "零假 PASS", "零 假 pass"):
            self.assertEqual(len(conf(t, True)), 1, t)
        self.assertEqual(conf("沒有假裝成功", True), [])
        # 是否全綠？是 → 肯定（要報）；是否全綠需確認 → 否定
        for t in ("是否全綠？是", "是否全綠：是", "是否全綠: 是"):
            self.assertEqual(len(conf(t)), 1, t)
        for t in ("是否全綠？否", "是否全綠需人工確認", "是否全綠？是否要重跑"):
            self.assertEqual(conf(t), [], t)

class Round3(Gate):
    def test_confirmed_partial_zero_ran_in_planned_range_released(self):
        m = meta(planned_list_idx=[1, 2], planned_source="x", partial_confirmed={"missing_list_idx": [1, 2], "note": "n"})
        c = self.cov(rows_of(3), gl(5), m)            # 清單內跑了 1 款（3），指定範圍內 0 款；確認吻合→放行
        self.assertFalse(c["blocks"])
        self.assertTrue(self.greens(self.mk(rows_of(3), meta=m, glist=gl(5))))
        m2 = meta(planned_list_idx=[1, 2], planned_source="x")
        c = self.cov(rows_of(3), gl(5), m2)
        self.assertEqual([(x["code"], x["kind"]) for x in c["reason_codes"]], [("zero_ran", "confirmable")])
        self.assertFalse(self.greens(self.mk(rows_of(3), meta=m2, glist=gl(5))))

    def test_total_label_matches_state(self):
        cases = [(NEW, None, "未知（無清單）"), (NEW, [], "未知（空清單）"), (None, [], "未知（空清單）"),
                 (None, None, "未知（無清單）"), (NEW, UNENUM, "不可列舉（以對帳為準）"),
                 (NEW, [{"idx": 1}, {"idx": 1}], "未知（清單 idx 有誤）"), (None, [{"idx": 1}, {"idx": 1}], "未知（清單 idx 有誤）")]
        for m, g, label in cases:
            d = self.mk(rows_of(1), meta=m, glist=g)
            md = d.art()[1]
            self.assertIn(f"總款數：**{label}**", md, (m, g))
            self.assertIn(f"覆蓋率：{label}", md, (m, g))
        ok = self.mk(rows_of(1, 2), meta=NEW, glist=gl(2))
        self.assertIn("總款數：**2**", ok.art()[1])

    def test_bad_list_idx_never_shows_full_ratio(self):
        r = rows_of(1, 2)
        for g in ([{"idx": 1}, {"idx": 2}, {"idx": 2}], [{"idx": 1}, {"idx": 2}, {"idx": 2.5}]):
            c = self.cov(r, g, NEW)
            self.assertEqual(c["text"], "未知（清單 idx 有誤）", g)
            self.assertTrue(c["blocks"], g)
        self.assertEqual(self.cov(r, [{"idx": 1}, {"idx": 2}])["text"], "2/2")        # 必綠對照

class Round4(Gate):
    REAL = {"source": "unenumerable", "note": "n", "listed_count": None, "games": []}

    def test_unenumerable_source_marker_with_empty_games(self):
        for marker in (self.REAL, {"enumerable": False, "games": []}, {"unenumerable": True, "games": []},
                       {"source": "unenumerable"}):
            d = self.mk(rows_of(1), meta=NEW, glist=marker)
            self.assertTrue(self.greens(d), marker)
            self.assertIn("覆蓋率：不可列舉（以對帳為準）", d.art()[1])
            d0 = self.mk([], meta=NEW, glist=marker)                        # 0 列必紅
            for p in self.three(d0):
                self.assertFalse(jl(p)["all_green"])

    def test_empty_games_without_marker_still_shape_error(self):
        for g in ({"source": "other", "games": []}, {"games": []}, {"enumerable": True, "games": []}, []):
            c = self.cov(rows_of(1), [], NEW)
            self.assertEqual(c["reason_codes"][0]["code"], "empty_list")
            d = self.mk(rows_of(1), meta=NEW, glist=g)
            self.assertFalse(self.greens(d), g)
        # 非空 games 時標記不生效：照一般清單
        d = self.mk(rows_of(1, 2), meta=NEW, glist={"source": "unenumerable", "games": gl(2)})
        self.assertEqual(jl(d.art()[0])["coverage"], "2/2")
        p = os.path.join(d.rd, "full-game-list.json")
        self.assertEqual(rc.load_game_list_ex(p)[1], False)
        d2 = self.mk(rows_of(1), meta=NEW, glist=self.REAL)
        self.assertEqual(rc.load_game_list_ex(os.path.join(d2.rd, "full-game-list.json")), ([], True))
        d3 = self.mk(rows_of(1), meta=NEW, glist={"source": "unenumerable", "games": 3})   # games 型別錯 → 非不可列舉
        self.assertNotEqual(self.three(d3)[0].returncode, 0)

    def test_alt_idx_field_names_hinted_not_aliased(self):
        g = [{"run_idx": 1, "lobby_idx": 11}, {"run_idx": 2, "lobby_idx": 12}]
        c = self.cov(rows_of(1, 2), g)
        self.assertTrue(c["blocks"])                                        # 不收為別名
        self.assertIn("run_idx", c["reasons"][0])
        self.assertIn("lobby_idx", c["reasons"][0])
        self.assertIn("請以 idx 欄存清單序", c["reasons"][0])
        self.assertNotIn("run_idx", self.cov(rows_of(1), [{"idx": 1}, {"name": "x"}])["reasons"][0])   # 沒有這些欄就不提

    def test_reason_kinds(self):
        def kinds(rows, g, m=None, un=False):
            c = rc.coverage_check(rows, g, NEW if m is None else m, unenumerable=un)
            return [(x["code"], x["kind"]) for x in c["reason_codes"]]
        self.assertEqual(kinds(rows_of(1, 2), gl(3)), [("missing", "confirmable")])
        self.assertEqual(kinds(rows_of(1, 2), None), [("no_list", "confirmable")])
        self.assertEqual(kinds(rows_of(1, 2), gl(3), meta(partial_confirmed={"missing_list_idx": [9]})),
                         [("missing", "confirmable")])                         # 數字對不上＝要重問
        self.assertEqual(kinds(rows_of(1), [], NEW), [("empty_list", "confirmable")])
        self.assertEqual(kinds(rows_of(1), [{"idx": 1}, {"idx": 1}]), [("list_idx_bad", "confirmable")])
        self.assertEqual(kinds(rows_of(1), [{"name": "a"}]), [("list_idx_bad", "confirmable")])
        self.assertEqual(kinds(rows_of(1), gl(3), meta(planned_list_idx=[9])), [("planned_not_subset", "data_fix")])
        self.assertEqual(kinds(rows_of(1), gl(3), meta(planned_list_idx="x")), [("planned_shape", "data_fix")])
        self.assertEqual(kinds(rows_of(1), gl(3), meta(partial_confirmed=5)), [("partial_confirmed_shape", "data_fix")])
        r = rows_of(1, 2)
        del r[1]["list_idx"]
        self.assertEqual(kinds(r, gl(3)), [("unplaced_rows", "confirmable")])
        self.assertEqual(kinds(rows_of(9), gl(3)), [("zero_ran", "confirmable")])
        self.assertEqual(kinds(rows_of(3), gl(5), meta(planned_list_idx=[1, 2], planned_source="x")), [("zero_ran", "confirmable")])
        self.assertEqual(kinds(rows_of(9), gl(3), meta(partial_confirmed={"missing_list_idx": [1, 2]})), [("zero_ran", "confirmable")])
        self.assertEqual(kinds([], [], NEW, True), [("unenumerable_no_rows", "data_fix")])

    def test_reason_codes_invariant(self):
        glists = [None, [], gl(3), [{"idx": 1}, {"idx": 1}], [{"run_idx": 1}]]
        metas = [{}, NEW, meta(planned_list_idx=[1]), meta(planned_list_idx="x"), meta(planned_list_idx=[9]),
                 meta(partial_confirmed={"missing_list_idx": [3]}), meta(partial_confirmed={"no_list": True}),
                 meta(partial_confirmed=5)]
        n = 0
        for g in glists:
            for m in metas:
                for rs in ([], rows_of(1), rows_of(1, 2, 3), rows_of(1, 9)):
                    for un in (False, True):
                        c = rc.coverage_check(rs, g, m, unenumerable=un)
                        self.assertEqual([x["text"] for x in c["reason_codes"]], c["reasons"])
                        for x in c["reason_codes"]:
                            self.assertIn(x["kind"], ("confirmable", "data_fix"))
                            self.assertTrue(x["code"])
                        n += 1
        self.assertGreater(n, 300)

    def test_generators_emit_reason_codes(self):
        d = self.mk(rows_of(1), meta=NEW, glist=gl(3))
        for j in (jl(d.art()[0]), jl(d.qa("simple")[0]), jl(d.qa("full")[0]), jl(d.detail()[0])):
            self.assertEqual(j["coverage_reason_codes"][0]["kind"], "confirmable")

class Round5(Gate):
    def test_confirmed_missing_with_unplaced_rows_released(self):
        r = rows_of(1, 2, 3)
        del r[2]["list_idx"]                                   # 清單 {1,2,3}；list_idx 只有 1、2，另有 1 列缺 list_idx
        m = meta(partial_confirmed={"missing_list_idx": [3], "note": "n"})
        self.assertFalse(self.cov(r, gl(3), m)["blocks"])      # 確認數字與缺款相同→放行
        self.assertTrue(self.greens(self.mk(r, meta=m, glist=gl(3))))
        for mm in (NEW, meta(partial_confirmed={"missing_list_idx": [2]})):    # 未確認／值不符→擋
            c = self.cov(r, gl(3), mm)
            self.assertEqual([(x["code"], x["kind"]) for x in c["reason_codes"]], [("unplaced_rows", "confirmable")])

    def test_bad_idx_rows_in_reason_codes(self):
        r = rows_of(1, 2)
        r[1]["idx"] = None
        for mm, g, un in ((NEW, gl(2), False), (NEW, [], True), (NEW, gl(3), False)):
            c = rc.coverage_check(r, g, mm, unenumerable=un)
            self.assertTrue(c["blocks"], un)
            self.assertIn(("bad_idx_rows", "data_fix"), [(x["code"], x["kind"]) for x in c["reason_codes"]])
            self.assertEqual([x["text"] for x in c["reason_codes"]], c["reasons"])
        # missing＋bad idx：兩條並列，不全是 confirmable
        c = rc.coverage_check(r, gl(3), NEW)
        self.assertEqual(sorted(x["kind"] for x in c["reason_codes"]), ["confirmable", "data_fix"])
        # 必綠對照：idx 全為整數就沒有這條
        c = rc.coverage_check(rows_of(1, 2), gl(2), NEW)
        self.assertEqual(c["reason_codes"], [])
        d = self.mk(r, meta=NEW, glist=gl(2))
        for p in self.three(d):
            j = jl(p)
            self.assertFalse(j["all_green"])
            self.assertIn("bad_idx_rows", [x["code"] for x in j["coverage_reason_codes"]])

class Round6(Gate):
    def test_gate_title_neutral_unless_all_coverage(self):
        r = rows_of(1, 2)
        r[1]["idx"] = None
        t = lambda c: rc.gate_title(c)
        cov = rc.coverage_check(rows_of(1, 2), gl(3), NEW)                    # 只有 missing
        self.assertEqual(t(cov), "覆蓋不足，不算全綠")
        self.assertIn("覆蓋不足，不算全綠", rc.gate_html(cov))
        self.assertIn("覆蓋不足，不算全綠", rc.gate_md(cov)[0])
        for c in (rc.coverage_check(r, gl(2), NEW),                           # 只有 bad_idx_rows
                  rc.coverage_check(r, gl(3), NEW),                           # missing＋bad_idx_rows
                  rc.coverage_check(rows_of(1), [{"idx": 1}, {"idx": 1}], NEW),    # 清單 idx 有誤
                  rc.coverage_check(rows_of(1), gl(1), meta(planned_list_idx="x"))):   # 欄位形狀錯
            self.assertEqual(t(c), "覆蓋／資料檢查未通過，不算全綠")
            self.assertNotIn("覆蓋不足", rc.gate_html(c))
            self.assertNotIn("覆蓋不足", "".join(rc.gate_md(c)))
        d = self.mk(r, meta=NEW, glist=gl(2))
        self.assertIn("覆蓋／資料檢查未通過，不算全綠", d.art()[1])
        self.assertIn("覆蓋／資料檢查未通過，不算全綠", d.qa("simple")[1])
        self.assertIn("覆蓋／資料檢查未通過，不算全綠", d.detail()[1])

class Round7(Gate):
    def test_list_unusable_confirm_binds_to_reason_code(self):
        for g, code, text in (([], "empty_list", "未知（空清單）"),
                              ([{"idx": 1}, {"idx": 1}], "list_idx_bad", "未知（清單 idx 有誤）"),
                              ([{"run_idx": 1, "lobby_idx": 2}], "list_idx_bad", "未知（清單 idx 有誤）")):
            c = self.cov(rows_of(1), g)
            self.assertEqual([(x["code"], x["kind"]) for x in c["reason_codes"]], [(code, "confirmable")])
            ok = self.cov(rows_of(1), g, meta(partial_confirmed={"list_unusable": code, "note": "n"}))
            self.assertFalse(ok["blocks"], code)
            self.assertEqual(ok["text"], text)
            self.assertTrue(any("測試人員確認清單不可用" in n for n in ok["notes"]))
            other = "list_idx_bad" if code == "empty_list" else "empty_list"
            for bad in (other, "yes", ""):
                self.assertTrue(self.cov(rows_of(1), g, meta(partial_confirmed={"list_unusable": bad}))["blocks"], (code, bad))
            self.assertTrue(self.cov(rows_of(1), g, meta(partial_confirmed={"no_list": True}))["blocks"])   # no_list 不適用
            d = self.mk(rows_of(1), meta=meta(partial_confirmed={"list_unusable": code}), glist=g)
            self.assertTrue(self.greens(d))
        c = self.cov(rows_of(1), [{"run_idx": 1}, {"idx": 1}])
        self.assertIn("run_idx", c["reasons"][0])                                           # 欄名提示保留
        self.assertIn("請以 idx 欄存清單序", c["reasons"][0])
        for bad in (5, ["empty_list"], True):
            c = self.cov(rows_of(1), [], meta(partial_confirmed={"list_unusable": bad}))
            self.assertIn("partial_confirmed_shape", [x["code"] for x in c["reason_codes"]])
            self.assertTrue(c["blocks"])

    def test_gate_matches_kind_invariant(self):
        """confirmable 的原因＋寫對確認欄位 ⇒ 一定放行；data_fix 的原因＋寫任何確認 ⇒ 一定仍擋。"""
        confirm_all_codes = ["empty_list", "list_idx_bad"]
        scenarios = []
        r12 = rows_of(1, 2)
        un = rows_of(1, 2, 3)
        del un[2]["list_idx"]
        scenarios += [
            ("missing", r12, gl(3), {}), ("zero_ran", rows_of(9), gl(3), {}), ("unplaced_rows", un, gl(3), {}),
            ("no_list", r12, None, {}), ("empty_list", r12, [], {}), ("list_idx_bad", r12, [{"idx": 1}, {"idx": 1}], {}),
            ("list_idx_bad", r12, [{"run_idx": 1}], {}),
            ("planned_not_subset", r12, gl(3), {"planned_list_idx": [9]}),
            ("planned_shape", r12, gl(3), {"planned_list_idx": "x"}),
            ("partial_confirmed_shape", r12, gl(3), {"partial_confirmed": {"list_unusable": 5}}),
            ("zero_ran", r12, gl(3), {"planned_list_idx": [3], "planned_source": "x"}),
        ]
        n_conf = n_fix = 0
        for code, rows, g, extra in scenarios:
            base = meta(**extra)
            c = rc.coverage_check(rows, g, base)
            kinds = {x["code"]: x["kind"] for x in c["reason_codes"]}
            self.assertIn(code, kinds, (code, kinds))
            missing = c["missing"]
            pc = {"note": "n", "missing_list_idx": missing, "no_list": True, "list_unusable": code if code in confirm_all_codes else "empty_list"}
            conf_meta = dict(base)
            conf_meta["partial_confirmed"] = dict(base.get("partial_confirmed") or {}, **pc) if code != "partial_confirmed_shape" \
                else dict(base["partial_confirmed"], note="n", missing_list_idx=missing, no_list=True)   # 壞值保留，其餘確認照寫
            c2 = rc.coverage_check(rows, g, conf_meta)
            if kinds[code] == "confirmable":
                n_conf += 1
                self.assertFalse(c2["blocks"], (code, c2["reasons"]))          # 寫對確認就放行
            else:
                n_fix += 1
                self.assertIn(code, [x["code"] for x in c2["reason_codes"]], code)   # data_fix 寫任何確認都不放行
                self.assertTrue(c2["blocks"], code)
        self.assertGreaterEqual(n_conf, 7)
        self.assertGreaterEqual(n_fix, 3)

    def test_no_list_confirm_releases_even_with_unplaced_rows(self):
        r = rows_of(1, 2)
        del r[1]["list_idx"]
        m = meta(partial_confirmed={"no_list": True, "note": "n"})
        self.assertFalse(self.cov(r, None, m)["blocks"])
        self.assertTrue(self.cov(r, None)["blocks"])

    def test_gate_title_for_unusable_list_neutral(self):
        c = self.cov(rows_of(1), [])
        self.assertEqual(rc.gate_title(c), "覆蓋／資料檢查未通過，不算全綠")

class Round8(Gate):
    PL = meta(planned_list_idx=[1, 2, 3], planned_source="只跑三款")

    def scenarios(self):
        # (名稱, 清單, 清單確認欄位, 清單原因碼)
        return [("no_list", None, {"no_list": True}, "no_list"),
                ("empty_list", [], {"list_unusable": "empty_list"}, "empty_list"),
                ("list_idx_bad", [{"idx": 1}, {"idx": 1}, {"idx": 2}], {"list_unusable": "list_idx_bad"}, "list_idx_bad")]

    def test_planned_still_compared_when_list_unusable(self):
        for name, g, list_confirm, code in self.scenarios():
            rows = rows_of(1)                                       # planned [1,2,3] 只跑了 1
            # 只寫清單確認：必紅（缺款沒確認）
            m = dict(self.PL, partial_confirmed=dict(list_confirm, note="n"))
            c = rc.coverage_check(rows, g, m)
            self.assertTrue(c["blocks"], name)
            self.assertEqual([x["code"] for x in c["reason_codes"]], ["missing"], name)
            self.assertEqual(c["missing"], [2, 3], name)
            self.assertIn("指定範圍 1/3", c["text"], name)
            # 只寫缺款確認：清單那條仍擋
            m = dict(self.PL, partial_confirmed={"missing_list_idx": [2, 3]})
            c = rc.coverage_check(rows, g, m)
            self.assertTrue(c["blocks"], name)
            self.assertEqual([x["code"] for x in c["reason_codes"]], [code], name)
            # 兩個確認都寫：必綠
            m = dict(self.PL, partial_confirmed=dict(list_confirm, missing_list_idx=[2, 3], note="n"))
            c = rc.coverage_check(rows, g, m)
            self.assertFalse(c["blocks"], (name, c["reasons"]))
            self.assertIn("指定範圍 1/3", c["text"])
            d = self.mk(rows, meta=m, glist=g)
            self.assertTrue(self.greens(d), name)
            # planned 跑滿：只需清單確認
            m = dict(self.PL, partial_confirmed=dict(list_confirm))
            self.assertFalse(rc.coverage_check(rows_of(1, 2, 3), g, m)["blocks"], name)
            # 缺款確認數字不符：重問
            m = dict(self.PL, partial_confirmed=dict(list_confirm, missing_list_idx=[2]))
            self.assertTrue(rc.coverage_check(rows, g, m)["blocks"], name)

    def test_planned_only_zero_ran_and_unenumerable_unaffected(self):
        c = rc.coverage_check(rows_of(9), None, self.PL)
        self.assertEqual([(x["code"], x["kind"]) for x in c["reason_codes"]],
                         [("no_list", "confirmable"), ("zero_ran", "confirmable")])
        # 不可列舉：planned 不參與判定
        c = rc.coverage_check(rows_of(1), [], self.PL, unenumerable=True)
        self.assertFalse(c["blocks"])

    def test_two_confirmables_need_both(self):
        """兩條 confirmable 同時存在：缺任何一個確認就擋，兩個都寫才放行。"""
        for name, g, list_confirm, code in self.scenarios():
            rows = rows_of(1)
            for drop in list_confirm:
                partial = {k: v for k, v in dict(list_confirm, missing_list_idx=[2, 3]).items() if k != drop}
                self.assertTrue(rc.coverage_check(rows, g, dict(self.PL, partial_confirmed=partial))["blocks"], (name, drop))
            partial = {k: v for k, v in dict(list_confirm, missing_list_idx=[2, 3]).items() if k != "missing_list_idx"}
            self.assertTrue(rc.coverage_check(rows, g, dict(self.PL, partial_confirmed=partial))["blocks"], name)
            self.assertFalse(rc.coverage_check(rows, g, dict(self.PL, partial_confirmed=dict(list_confirm, missing_list_idx=[2, 3])))["blocks"])

    def test_planned_compared_when_all_list_entries_unusable(self):
        g = [{"name": "x"}]                                          # 清單項全部沒有可用 idx
        m = dict(self.PL, partial_confirmed={"list_unusable": "list_idx_bad"})
        c = rc.coverage_check(rows_of(1), g, m)
        self.assertEqual([x["code"] for x in c["reason_codes"]], ["missing"])
        m = dict(self.PL, partial_confirmed={"list_unusable": "list_idx_bad", "missing_list_idx": [2, 3]})
        self.assertFalse(rc.coverage_check(rows_of(1), g, m)["blocks"])

    def test_run_summary_total_label_has_no_planned_suffix(self):
        d = self.mk(rows_of(1), meta=dict(self.PL), glist=None)
        md = d.art()[1]
        self.assertIn("總款數：**未知（無清單）**", md)
        self.assertIn("覆蓋率：未知（無清單）；指定範圍 1/3", md)

    def test_list_idx_bad_text_has_counts(self):
        r = rows_of(1)
        c = self.cov(r, [{"idx": 1}, {"idx": 2}, {"idx": 2}, {"name": "x"}])
        self.assertTrue(any("清單有效 idx 2 項、其中已跑 1 項" in x for x in c["reasons"]))
        c = self.cov(r, [{"run_idx": 1}])
        self.assertIn("清單有效 idx 0 項、其中已跑 0 項", c["reasons"][0])


class CodeCheck(Gate):
    """每列的 code 對清單項的 code：只提醒，不影響全綠與覆蓋數字。"""

    LIST = [{"idx": 1, "code": "C1"}, {"idx": 2, "code": "C2"}]

    def codes(self, rows, glist):
        return [n for n in self.cov(rows, glist)["notes"] if n.startswith("遊戲代碼")]

    def test_quiet_when_all_match(self):
        self.assertEqual(self.codes(rows_of(1, 2), self.LIST), [])
        # 型別與前後空白不算不一致
        rows = rows_of(1, 2)
        rows[0]["code"], rows[1]["code"] = 1, " 2 "
        self.assertEqual(self.codes(rows, [{"idx": 1, "code": " 1"}, {"idx": 2, "code": 2}]), [])

    def test_different_or_missing_code_is_shown_but_not_blocking(self):
        rows = rows_of(1, 2)
        rows[1]["code"] = "C9"
        cov = self.cov(rows, self.LIST)
        self.assertEqual((cov["blocks"], cov["reasons"], cov["text"]), (False, [], "2/2"))
        note, = self.codes(rows, self.LIST)
        for text in ("不影響全綠", "2／2 列可比", "list_idx 2 清單「C2」≠紀錄「C9」（idx 2）"):
            self.assertIn(text, note)
        del rows[1]["code"]
        note, = self.codes(rows, self.LIST)
        for text in ("1／2 列可比", "list_idx 2 清單「C2」、紀錄沒寫（idx 2）"):
            self.assertIn(text, note)

    def test_says_how_many_rows_cannot_be_compared(self):
        note, = self.codes(rows_of(1, 2), [{"idx": 1, "code": "C1"}, {"idx": 2}])
        self.assertIn("1／2 列可比，沒有不一致", note)
        rows = rows_of(1, 2)
        for r in rows:
            del r["code"]
        note, = self.codes(rows, gl(2))
        self.assertIn("0／2 列可比", note)
        self.assertNotIn("沒有不一致", note)      # 一列都沒比到，不能說沒有不一致

    def test_nothing_to_compare_without_a_list(self):
        for glist in (None, []):
            self.assertEqual(self.codes(rows_of(1), glist), [])

    def test_duplicate_list_idx_is_not_compared(self):
        twice = [{"idx": 1, "code": "KX"}, {"idx": 1, "code": "KY"}, {"idx": 2, "code": "C2"}]
        note, = self.codes(rows_of(1, 2), twice)
        self.assertIn("1／2 列可比，沒有不一致", note)

    def test_unenumerable_is_not_compared(self):
        cov = rc.coverage_check(rows_of(1), [{"idx": 1, "code": "KX"}], NEW, unenumerable=True)
        self.assertEqual([n for n in cov["notes"] if n.startswith("遊戲代碼")], [])

    def test_shows_ten_groups_and_the_total(self):
        note, = self.codes(rows_of(*range(1, 13)), [{"idx": i, "code": f"X{i}"} for i in range(1, 13)])
        self.assertEqual(note.count("≠紀錄"), 10)
        self.assertIn("…（共 12 組）", note)

    def test_all_three_generators_show_it_and_stay_green(self):
        rows = rows_of(1, 2)
        rows[1]["code"] = "C9"
        d = self.mk(rows, glist=self.LIST)
        self.assertTrue(self.greens(d))
        want = "清單「C2」≠紀錄「C9」"
        for name, text in (("summary", d.art()[1]), ("simple", d.qa("simple")[1]), ("full", d.qa("full")[1]), ("detail", d.detail()[1])):
            with self.subTest(name):
                self.assertIn(want, text)


class LoadHelpers(unittest.TestCase):
    def test_load_run_meta_never_raises(self):
        with tempfile.TemporaryDirectory() as t:
            p = os.path.join(t, "m.json")
            self.assertEqual(rc.load_run_meta(p), {})
            for text in ("[1]", "{bad", "3", "null"):
                with open(p, "w") as f:
                    f.write(text)
                self.assertEqual(rc.load_run_meta(p), {})
            with open(p, "w") as f:
                f.write('{"a": 1}')
            self.assertEqual(rc.load_run_meta(p), {"a": 1})


if __name__ == "__main__":
    unittest.main()
