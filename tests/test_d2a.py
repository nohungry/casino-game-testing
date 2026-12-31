# -*- coding: utf-8 -*-
"""D2a 測試：算術／即時扣款提醒、推估與中獎呈現、HTML 白名單、內嵌判準、KPI 分母。

執行：python3 -m unittest discover -s tests
fixture 全為合成資料（字母代號、無品牌／站點／帳號）。每個新檢查各有必紅與必綠樣本。
警告類（arith_settle／immediate_debit）一律不得擋全綠：有專門測試在同一資料證明
「warning 數 > 0 而 all_green 仍為真」。
"""
import json
import os
import re
import subprocess
import sys
import tempfile
import unittest

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from test_games_schema import (D, GEN_ART, GEN_DETAIL, GEN_QA, NEW, ABSENT, Base, gl, jl, nrow, rc, vg)  # noqa: E402


def pr(idx, before, bet, win, after, status="PASS", **kw):
    """明確給餘額的通過列（idx＝list_idx；delta 由 after−before 算）。"""
    g = nrow(idx, status, before_bal=before, bet=bet, win=win, after_bal=after, delta=(round(after - before, 2) if before is not None and after is not None else None), **kw)
    return g


def warns(res, cid):
    return res["checks"][cid]["warnings"]


class ArithSettle(Base):
    def test_red_mismatch_is_warning_only(self):
        res = self.v([pr(1, 100.0, 1.0, 5.0, 104.0), pr(2, 104.0, 1.0, 0.0, 99.0)])      # 第 2 列：104−1+0=103≠99
        self.assertEqual(warns(res, "arith_settle"), 1)
        self.assertEqual(res["checks"]["arith_settle"]["evaluated"], 2)
        self.assertEqual(res["rc"], 0)                      # 不是錯誤：不改 rc
        self.assertEqual(res["error_count"], 0)
        self.assertEqual(res["checks"]["arith_settle"]["errors"], 0)
        self.assertEqual(res["checks"]["arith_settle"]["violation_idxs"], [2])

    def test_green_and_tolerance_boundary(self):
        ok = self.v([pr(1, 100.0, 1.0, 5.0, 104.0), pr(2, 104.0, 1.0, 0.0, 103.0)])
        self.assertEqual(warns(ok, "arith_settle"), 0)
        self.assertEqual(ok["checks"]["arith_settle"]["status"], "ok")
        edge = self.v([pr(1, 100.0, 1.0, 0.0, 99.01)])      # 剛好差 0.01：不報（浮點不得誤報）
        self.assertEqual(warns(edge, "arith_settle"), 0)
        over = self.v([pr(1, 100.0, 1.0, 0.0, 99.02)])      # 差 0.02：報
        self.assertEqual(warns(over, "arith_settle"), 1)
        self.assertEqual(warns(self.v([pr(1, 100.01, 1.0, 1.0, 100.02)]), "arith_settle"), 0)    # 浮點不整齊

    def test_skips_are_counted_not_evaluated(self):
        rows = [
            nrow(1, before_bal=100.0, bet=1.0, win=None, est_win=2.0, after_bal=50.0, delta=-50.0),   # 推估款：win null、est_win 有值
            nrow(2, before_bal=100.0, bet=1.0, win=0.0, after_bal=50.0, delta=None),                 # delta null 型態（真人／捕魚）
            nrow(3, "PASS_WITH_ANOMALY", before_bal=100.0, bet=1.0, win=0.0, after_bal=50.0, delta=-50.0),
            nrow(4, before_bal=100.0, bet=1.0, win=0.0, win_is_estimate=True, after_bal=50.0, delta=-50.0),   # 自己標推估
            nrow(5, before_bal=None, bet=1.0, win=0.0, after_bal=50.0, delta=None),
        ]
        res = self.v(rows)
        j = res["checks"]["arith_settle"]
        self.assertEqual((j["evaluated"], j["skipped"], j["warnings"]), (0, 5, 0))
        self.assertEqual(j["status"], "not_evaluated")       # 沒有可驗列＝未評估，不是通過

    def test_non_passing_rows_ignored_and_no_run_meta_is_fatal(self):
        bad = pr(1, 100.0, 1.0, 0.0, 50.0, "BET_UNCONFIRMED", bet_debited=None, bet_record_seen=None)
        self.assertEqual(self.v([bad])["checks"]["arith_settle"]["evaluated"], 0)
        # 算術對不上的樣本：缺證據欄屬 bet_evidence 錯誤（rc 1），算術本身仍只是 warning；沒有 run-meta ＝ 致命（原 legacy 只提醒已移除）
        bad_ev = self.v([pr(1, 100.0, 1.0, 0.0, 50.0, bet_debited=ABSENT, bet_record_seen=ABSENT)])
        self.assertEqual(warns(bad_ev, "arith_settle"), 1)
        self.assertEqual(bad_ev["rc"], 1)
        lg = self.v([pr(1, 100.0, 1.0, 0.0, 50.0, bet_debited=ABSENT, bet_record_seen=ABSENT)], meta=None)
        self.assertEqual(lg["rc"], 2)


class ImmediateDebit(Base):
    def test_red_and_green(self):
        red = self.v([pr(1, 100.0, 1.0, 0.0, 99.0, immediate_bal=97.0)])
        self.assertEqual(warns(red, "immediate_debit"), 1)
        self.assertEqual((red["rc"], red["error_count"]), (0, 0))
        self.assertEqual(red["checks"]["immediate_debit"]["violation_idxs"], [1])
        self.assertEqual(warns(self.v([pr(1, 100.0, 1.0, 0.0, 99.0, immediate_bal=99.0)]), "immediate_debit"), 0)
        self.assertEqual(warns(self.v([pr(1, 100.0, 1.0, 0.0, 99.0, immediate_bal=99.01)]), "immediate_debit"), 0)  # 邊界
        self.assertEqual(warns(self.v([pr(1, 100.0, 1.0, 0.0, 99.0, immediate_bal=99.02)]), "immediate_debit"), 1)

    def test_skip_when_not_observed_or_missing_values(self):
        for kw in (dict(bet_debited=False, immediate_bal=50.0), dict(bet_debited=None, immediate_bal=50.0),
                   dict(bet_debited=True, immediate_bal=None), dict(bet_debited=True, immediate_bal=ABSENT)):
            res = self.v([pr(1, 100.0, 1.0, 0.0, 99.0, **kw)])
            self.assertEqual(warns(res, "immediate_debit"), 0, kw)
            self.assertEqual(res["checks"]["immediate_debit"]["status"], "not_evaluated", kw)   # 無可驗列＝未評估
        self.assertEqual(warns(self.v([pr(1, None, 1.0, 0.0, 99.0, immediate_bal=50.0)]), "immediate_debit"), 0)


class SchemaVersionHintRemoved(Base):
    """原 SchemaVersionHint 兩個測試（legacy 漏標版本提醒）隨 legacy 一併刪除；改驗「缺版本即致命」讓漏標不可能靜默通過。"""

    def test_missing_version_is_fatal_so_no_hint_needed(self):
        self.assertNotIn("schema_version_hint", vg.CHECK_IDS)
        for meta in (None, {}, {"schema_version": 1}):
            res = self.v([nrow(1), nrow(2)], meta=meta)        # nrow 的通過列帶 bet_debited：以前只會得到一條黃色提醒
            self.assertEqual(res["rc"], 2, meta)
            self.assertIsNone(res["profile"])
            self.assertNotIn("schema_version_hint", res["checks"])


def rc_not_eval(v):
    return vg.not_evaluated(v)


class WarningsNeverBlockGreen(Base):
    """arith／immediate 警告：warning 數 > 0，但 rc 為 0、四個輸出的 all_green 仍為真。"""

    def rows(self):
        return [pr(1, 100.0, 1.0, 0.0, 99.0), pr(2, 99.0, 1.0, 0.0, 90.0, immediate_bal=50.0), pr(3, 90.0, 1.0, 0.0, 89.0)]

    def test_new_profile_all_green_with_warnings(self):
        d = self.mk(self.rows(), NEW, glist=gl(3))
        res = vg.validate(d.rd)
        self.assertGreater(res["warning_count"], 0)
        self.assertEqual(warns(res, "arith_settle"), 1)
        self.assertEqual(warns(res, "immediate_debit"), 1)
        self.assertFalse(vg.blocks_green(res))
        for p in (d.art()[0], d.qa("simple")[0], d.qa("full")[0], d.detail()[0]):
            self.assertEqual(p.returncode, 0, p.stderr)
            self.assertTrue(jl(p)["all_green"], p.stdout[-300:])

    def test_control_real_error_still_blocks(self):
        rows = self.rows()
        rows[0] = pr(1, 100.0, 1.0, 0.0, 99.0, bet_debited=None, bet_record_seen=None)    # 無下注證據＝錯誤（對照組）
        d = self.mk(rows, NEW, glist=gl(3))
        self.assertTrue(vg.blocks_green(vg.validate(d.rd)))
        self.assertFalse(jl(d.qa("simple")[0])["all_green"])


class YellowReminder(Base):
    def test_banner_lists_idx_in_html_and_md(self):
        rows = [pr(1, 100.0, 1.0, 0.0, 99.0), pr(2, 99.0, 1.0, 0.0, 90.0, immediate_bal=50.0)]
        res = self.v(rows, meta=NEW)
        h = vg.banner_html(res)
        self.assertIn("結算算式對不上", h)
        self.assertIn("idx 2", h)
        self.assertIn("點下注後餘額", h)
        self.assertIn("#FBF0DC", h)                               # 黃色框（與報告既有警示黃同色）
        self.assertTrue(any("結算算式對不上" in x and "2" in x for x in vg.banner_md(res)))
        self.assertEqual(vg.yellow_items(self.v(rows, meta=None)), [])      # 致命時不列黃框（整份已是紅的）
        clean = self.v([pr(1, 100.0, 1.0, 0.0, 99.0)])
        self.assertNotIn("結算算式對不上", vg.banner_html(clean))

    def test_banner_shows_n_of_m_when_many(self):
        rows = [pr(i, 1000.0 - i * 10, 1.0, 0.0, 1.0 + i) for i in range(1, 41)]        # 40 列全對不上
        h = vg.banner_html(self.v(rows))
        self.assertIn("顯示 30/40", h)


class EstWinAndWinKinds(Base):
    def gen(self, rows, variant="full", meta=NEW):
        d = self.mk(rows, meta, glist=gl(len(rows)))
        p, html_ = d.qa(variant)
        self.assertEqual(p.returncode, 0, p.stderr)
        return jl(p), html_

    def rows(self):
        return [
            pr(1, 100.0, 1.0, 5.0, 104.0),                                                      # 畫面讀到 win>0
            pr(2, 104.0, 1.0, 0.0, 104.5, bet_debited=True),                                    # 畫面讀到 win=0，餘額（前款晚入帳）看似中獎＝不算
            pr(3, 104.5, 1.0, None, 104.5, est_win=1.0),                                        # 推估款（win null）：104.5 > 104.5−1
            pr(4, 104.5, 1.0, None, 103.5, est_win=0.0),                                        # 推估款、輸局
            pr(5, 103.5, 1.0, 3.0, 105.5, est_win=3.0),                                         # win 與 est_win 並存＝來源不明
            pr(6, 105.5, 1.0, 9.0, 113.5, win_is_estimate=True),                                # 自標推估
        ]

    def test_counts_split_observed_vs_inferred(self):
        j, _ = self.gen(self.rows())
        self.assertEqual(j["wins_observed"], 1)
        self.assertEqual(j["wins_inferred"], 3)                       # 列 3（推估）、5、6
        self.assertEqual(j["est_win_games"], 4)                      # 列 3、4（est_win）、5（win 與 est_win 並存）、6（win_is_estimate）

    def test_est_win_count_in_summary_and_does_not_affect_green(self):
        j, h = self.gen(self.rows())
        self.assertIn("4 款中獎值為推估（待後台對帳）", h)
        jg, hg = self.gen([pr(1, 100.0, 1.0, None, 99.0, est_win=0.0)])
        self.assertTrue(jg["all_green"])                                  # 不影響全綠
        self.assertEqual(jg["est_win_games"], 1)
        j0, h0 = self.gen([pr(1, 100.0, 1.0, 0.0, 99.0)])
        self.assertEqual(j0["est_win_games"], 0)
        self.assertIn("0 款中獎值為推估", h0)
        _, hs = self.gen([pr(1, 100.0, 1.0, None, 99.0, est_win=0.0)], "simple")
        self.assertIn("1 款中獎值為推估（待後台對帳）", hs)

    def test_basis_sentence_for_inferred_rows(self):
        _, h = self.gen(self.rows())
        self.assertIn("結算後 104.50 &gt; 下注前 104.50 − 注 1.00", h)
        self.assertIn("結算後 113.50 &gt; 下注前 105.50 − 注 1.00", h)
        self.assertNotIn("結算後 104.50 &gt; 下注前 104.00", h)          # 觀測 win=0 的列不得附推定依據
        _, hs = self.gen(self.rows(), "simple")
        self.assertIn("結算後 104.50 &gt; 下注前 104.50 − 注 1.00", hs)
        self.assertNotIn("結算後 104.50 &gt; 下注前 104.00", hs)

    def test_wording_never_calls_inferred_observed(self):
        for variant in ("full", "simple"):
            _, h = self.gen(self.rows(), variant)
            self.assertNotIn("觀察到中獎", h)
        _, h = self.gen(self.rows())
        self.assertIn("畫面讀到中獎", h)
        self.assertIn("依餘額推定", h)

    def test_not_placed_row_is_never_an_inferred_win(self):
        # 沒下注成立的列：餘額沒動，「結算後 > 下注前 − 注」恆成立，不得被推定成中獎（全庫乾跑曾發現 20 列誤判）
        bad = pr(1, 100.0, 1.0, None, 100.0, "BET_NOT_PLACED", bet_debited=False, bet_record_seen=False)
        bad["delta"] = None
        j, h = self.gen([bad])
        self.assertEqual((j["wins_observed"], j["wins_inferred"]), (0, 0))
        self.assertNotIn("推定中獎：", h)
        self.assertEqual(rc.win_kind(bad), (None, None))
        self.assertEqual(rc.win_kind(pr(1, 100.0, 1.0, None, 100.0))[0], "inferred")             # 對照：同數字、通過類才推定

    def test_float_noise_loss_is_not_inferred_win(self):
        j, _ = self.gen([pr(1, 100.1, 0.1, None, 100.0, est_win=0.0)])       # 100.0 > 100.1−0.1 的浮點雜訊
        self.assertEqual(j["wins_inferred"], 0)


class EmbeddedCriteria(Base):
    def test_no_repo_internal_path_in_report(self):
        rows = [pr(1, 100.0, 1.0, 0.0, 99.0), pr(2, 99.0, 1.0, 0.0, 98.0)]
        d = self.mk(rows, NEW, glist=gl(2))
        for variant in ("full", "simple"):
            _, h = d.qa(variant)
            self.assertNotIn(".claude/agents", h)
            self.assertNotIn("runner 定義檔", h)
            self.assertNotIn("game-batch-runner", h)
        _, h = d.qa("full")
        for s in ("下注成立證據二擇一", "結算讀兩次一致", "after == before − bet + win", "推估款金額待後台對帳",
                  "真人／捕魚以遊戲內或平台紀錄為閘門"):
            self.assertIn(s, h)
        _, hs = d.qa("simple")
        self.assertIn("下注成立證據二擇一", hs)

    def test_source_files_have_no_agent_path(self):
        for f in (GEN_QA,):
            txt = open(f, encoding="utf-8").read()
            self.assertNotIn(".claude/agents/game-batch-runner.md", txt)
        self.assertNotIn(".claude/agents/game-batch-runner.md",
                         open(os.path.join(os.path.dirname(__file__), "..", ".claude", "agents", "qa-report-writer.md"), encoding="utf-8").read())


class ListIdxBadDenominator(Base):
    def rows(self):
        return [pr(1, 100.0, 1.0, 0.0, 99.0), pr(2, 99.0, 1.0, 0.0, 98.0)]

    def run3(self, meta, glist):
        d = self.mk(self.rows(), meta, glist=glist)
        out = {}
        for variant in ("full", "simple"):
            p, h = d.qa(variant)
            self.assertEqual(p.returncode, 0, p.stderr)
            out[variant] = (jl(p), h)
        return out

    def test_denominator_hidden_when_list_idx_bad(self):
        bad = [{"idx": 1, "name": "G1"}, {"idx": 1, "name": "G1dup"}, {"idx": 3, "name": "G3"}]      # 重複 idx
        cases = {"new_unconfirmed": (NEW, bad),
                 "new_confirmed": ({**NEW, "partial_confirmed": {"list_unusable": "list_idx_bad"}}, bad)}
        for name, (meta, gl_) in cases.items():
            o = self.run3(meta, gl_)
            for variant, (j, h) in o.items():
                self.assertTrue(j["list_idx_bad"], (name, variant))
                self.assertIn("清單編號有誤，分母不可信", h, (name, variant))
                self.assertNotIn("2/3", h, (name, variant))          # 不得出現「通過 / 清單款」分母
                self.assertNotIn("<small>/3</small>", h, (name, variant))
                self.assertNotIn("·全庫", h, (name, variant))
                self.assertNotIn("· 全庫", h, (name, variant))

    def test_control_denominator_shown_when_list_ok(self):
        o = self.run3(NEW, gl(3))
        for variant, (j, h) in o.items():
            self.assertFalse(j["list_idx_bad"])
            self.assertNotIn("清單編號有誤", h)
            self.assertIn("2/3", h)
            self.assertTrue("·全庫" in h or "· 全庫" in h)

    def test_coverage_flag(self):
        bad = rc.coverage_check([{"idx": 1, "list_idx": 1}], [{"idx": 1}, {"idx": 1}], NEW)
        self.assertTrue(bad["list_idx_bad"])
        self.assertFalse(rc.coverage_check([{"idx": 1, "list_idx": 1}], [{"idx": 1}], NEW)["list_idx_bad"])
        self.assertFalse(rc.coverage_check([{"idx": 1, "list_idx": 1}], None, NEW)["list_idx_bad"])


class FinalAllGreenRedundancy(unittest.TestCase):
    def test_bad_idx_rows_term_is_covered_by_blocks(self):
        summ = {"all_green": True}
        cov = rc.coverage_check([{"idx": "x", "list_idx": 1}], [{"idx": 1}], NEW)
        self.assertTrue(cov["blocks"])                       # coverage_check 已把 bad_idx_rows 轉成擋綠原因
        self.assertFalse(rc.final_all_green(summ, False, cov))
        self.assertFalse(rc.final_all_green(summ, False, {"blocks": False, "bad_idx_rows": 1}))   # 冗餘項保留：即使 blocks 漏了也擋
        self.assertTrue(rc.final_all_green(summ, False, {"blocks": False, "bad_idx_rows": 0}))


class SanitizeUnit(unittest.TestCase):
    def test_red_samples_become_inert_text(self):
        S = rc.sanitize_html_fragment
        for bad in ('<script>alert(1)</script>', '<img src=x onerror=alert(1)>', '<b onclick="x()">t</b>',
                    '<a href="javascript:alert(1)">l</a>', '<B onclick=1>x</B>', '<br/>', '<strong>x</strong>',
                    '<i style="x">y</i>', '<code class="a">z</code>', '<br onclick=1>'):
            out = S(bad)
            for live in ("<script", "<img", "<a ", "<b ", "<B ", "<i ", "<code ", "<br ", "<br/", "<strong"):
                self.assertNotIn(live, out, (bad, out))
            self.assertNotIn("<", re.sub(r"</?(?:b|code|i)>|<br>", "", out, flags=re.I), (bad, out))

    def test_green_whitelist_kept(self):
        S = rc.sanitize_html_fragment
        self.assertEqual(S("a <b>x</b> <code>y</code> <i>z</i><br>w"), "a <b>x</b> <code>y</code> <i>z</i><br>w")
        self.assertEqual(S("x<5 & y>3"), "x&lt;5 &amp; y&gt;3")
        self.assertEqual(S(None), None)
        self.assertEqual(S(5), "5")                                   # 非字串先轉文字（不再原樣放行）
        self.assertEqual(S(["<script>"]), "['&lt;script&gt;']")
        self.assertEqual(S('a "b" \'c\''), 'a "b" \'c\'')              # quote=False：引號不跳脫
        self.assertEqual(S("&nbsp;"), "&amp;nbsp;")                    # 既有 entity 顯示為字面

    def test_only_ten_fields_and_non_strings_untouched(self):
        nar = {"title": "<b>t</b>", "sub": "<script>", "alerts": ["<script>x</script>", 5, None],
               "defects_note": "<img onerror=1>",
               "defects": [{"id": "<b>", "title": "<i>", "observed": "<script>", "repro": "<b onclick=1>", "evidence": "e",
                            "control": "c", "excluded": "x", "note": "<a href=javascript:1>"}, "junk"],
               "verdict": {"chips": ["<b>c</b>"], "paragraphs": ["<script>p</script>", "<b>ok</b>"]},
               "method": {"pass_def": "<img onerror=1>", "coverage": {"k": "<b>"}, "flow": [{"t": "<b>", "d": "<script>"}, "junk"]},
               "summary": {"win_note": "<script>", "manual_confirms": [{"id": "<b>", "text": "<script>"}]},
               "evidence_note": "<script>", "recommendations": [{"title": "<b>", "body": "<script>"}]}
        out = rc.sanitize_narrative(nar)
        self.assertEqual(out["title"], "<b>t</b>")                                  # 插入點已 esc 的欄位不動
        self.assertEqual(out["sub"], "<script>")
        self.assertEqual(out["defects"][0]["id"], "<b>")
        self.assertEqual(out["verdict"]["chips"], ["<b>c</b>"])
        self.assertEqual(out["method"]["coverage"], {"k": "<b>"})
        self.assertEqual(out["method"]["flow"][0]["t"], "<b>")
        self.assertEqual(out["recommendations"][0]["title"], "<b>")
        self.assertEqual(out["alerts"], ["&lt;script&gt;x&lt;/script&gt;", "5"])   # None 元素視為缺席
        self.assertEqual(out["defects"][1], "junk")
        self.assertEqual(out["defects"][0]["observed"], "&lt;script&gt;")
        self.assertEqual(out["verdict"]["paragraphs"], ["&lt;script&gt;p&lt;/script&gt;", "<b>ok</b>"])
        for path in (("defects_note",), ("method", "pass_def"), ("summary", "win_note"), ("evidence_note",)):
            v = out
            for k in path:
                v = v[k]
            self.assertTrue(v.startswith("&lt;"), path)
        self.assertEqual(out["summary"]["manual_confirms"][0]["id"], "<b>")
        self.assertEqual(out["summary"]["manual_confirms"][0]["text"], "&lt;script&gt;")
        self.assertEqual(out["recommendations"][0]["body"], "&lt;script&gt;")
        self.assertEqual(nar["alerts"][0], "<script>x</script>")                     # 不改原物件
        self.assertEqual(rc.sanitize_narrative([1])[0], 1)                           # 非 dict 原樣


class SanitizeEndToEnd(Base):
    def gen(self, nar, variant):
        rows = [pr(1, 100.0, 1.0, 0.0, 99.0), pr(2, 99.0, 1.0, 0.0, 98.0)]
        d = self.mk(rows, NEW, glist=gl(2))
        inp = os.path.join(d.rd, "in.json")
        with open(inp, "w", encoding="utf-8") as f:
            json.dump(nar, f, ensure_ascii=False)
        out = os.path.join(d.rd, "o.html")
        p = d.run([GEN_QA, d.rd, "--variant", variant, "--out", out, "--input", inp])
        self.assertEqual(p.returncode, 0, p.stderr)
        with open(out, encoding="utf-8") as f:
            return f.read()

    EVIL = ('<script>alert(1)</script><img src=x onerror=alert(1)><b onclick="x()">t</b>'
            '<a href="javascript:alert(1)">l</a>'
            "<a href='javascript:alert(2)'>l</a><a href=javascript:alert(3)>l</a><A HREF=\"x\">l</A>"
            '<a onclick="alert(4)" href="screenshots/x.png">l</a><a  href="screenshots/x.png" target="_blank" rel="noopener" onclick=1>l</a>')

    def nar(self):
        E = self.EVIL
        return {"alerts": [E], "defects_note": E,
                "defects": [{"id": "D1", "sev": "P2", "side": "s", "title": "t", "scope": "x", "status": "open",
                             "observed": E, "repro": E, "evidence": E, "control": E, "excluded": E, "note": E}],
                "verdict": {"paragraphs": [E, E]}, "method": {"pass_def": E, "flow": [{"t": "x", "d": E}]},
                "summary": {"win_note": E, "manual_confirms": [{"id": "g1", "name": "n", "text": E}]},
                "evidence_note": E, "recommendations": [{"title": "r", "body": E}]}

    def test_no_live_markup_from_any_of_the_ten_fields(self):
        for variant in ("full", "simple"):
            h = self.gen(self.nar(), variant)
            for live in ("<script", "<img", '<b onclick'):
                self.assertNotIn(live, h, (variant, live))
            # 明細表有產生器自己的截圖相對連結；每個 <a ...> 開標籤都必須完全等於產生器固定形狀，敘事欄位注入的任何變體都算違規
            shape = re.compile(r'<a href="screenshots/[^"]*" target="_blank" rel="noopener">')
            bad = [m.group(0) for m in re.finditer(r'<a\b[^>]*>', h, re.I) if not shape.fullmatch(m.group(0))]
            self.assertEqual(bad, [], variant)
            self.assertIn("&lt;script&gt;", h)

    def test_anchor_shape_check_goes_red_on_raw_payloads(self):
        """正對照：同一條「每個 <a> 必須是固定形狀」的檢查，餵未跳脫的 EVIL 與各種變體一定會抓到（否則上面的綠燈沒有鑑別力）。"""
        shape = re.compile(r'<a href="screenshots/[^"]*" target="_blank" rel="noopener">')
        def bad(h):
            return [m.group(0) for m in re.finditer(r'<a\b[^>]*>', h, re.I) if not shape.fullmatch(m.group(0))]
        self.assertEqual(bad('<a href="screenshots/x.png" target="_blank" rel="noopener">x</a>'), [])
        self.assertEqual(len(bad(self.EVIL)), 6)
        for v in ("<a href='x'>", "<a href=x>", '<A HREF="x">', '<a onclick=1 href="screenshots/x.png" target="_blank" rel="noopener">',
                  '<a href="screenshots/x.png" target="_blank" rel="noopener" onclick=1>'):
            self.assertEqual(len(bad(v)), 1, v)

    def test_whitelisted_tags_and_generator_html_survive(self):
        h = self.gen({"verdict": {"paragraphs": ["第一段 <b>粗體</b> 與 <code>c</code>"]}}, "full")
        self.assertIn("<b>粗體</b>", h)
        self.assertIn("<code>c</code>", h)
        h2 = self.gen({}, "full")                                 # 沒有敘述輸入：產生器預設文案的 <b> 不被跳脫
        self.assertIn("<b>2 款乾淨通過</b>", h2)
        self.assertNotIn("&lt;b&gt;", h2)


TEN_FIELD_SETTERS = {
    "alerts": lambda nar, v: nar.update(alerts=[v]),
    "defects_note": lambda nar, v: nar.update(defects=[dict(DEF)], defects_note=v),    # 需有 defects 該節才渲染
    "defects.observed": lambda nar, v: nar.update(defects=[dict(DEF, observed=v)]),
    "defects.repro": lambda nar, v: nar.update(defects=[dict(DEF, repro=v)]),
    "defects.evidence": lambda nar, v: nar.update(defects=[dict(DEF, evidence=v)]),
    "defects.control": lambda nar, v: nar.update(defects=[dict(DEF, control=v)]),
    "defects.excluded": lambda nar, v: nar.update(defects=[dict(DEF, excluded=v)]),
    "defects.note": lambda nar, v: nar.update(defects=[dict(DEF, note=v)]),
    "verdict.paragraphs": lambda nar, v: nar.update(verdict={"paragraphs": [v, "ok"]}),    # payload 放索引 0（精簡版只讀索引 0）
    "method.pass_def": lambda nar, v: nar.update(method={"pass_def": v}),
    "method.flow.d": lambda nar, v: nar.update(method={"flow": [{"t": "x", "d": v}]}),
    "manual_confirms.text": lambda nar, v: nar.update(summary={"manual_confirms": [{"id": "g1", "name": "n", "text": v}]}),
    "summary.win_note": lambda nar, v: nar.update(summary={"win_note": v}),
    "evidence_note": lambda nar, v: nar.update(evidence_note=v),
    "recommendations.body": lambda nar, v: nar.update(recommendations=[{"title": "r", "body": v}]),
}
DEF = {"id": "D1", "sev": "P2", "side": "s", "title": "t", "scope": "x", "status": "open"}
PAYLOADS = ([["<script>alert(1)</script>"]], {"x": "<script>alert(1)</script>"}, [{"x": "<img src=x onerror=alert(1)>"}],
            {"<script>k</script>": 1}, 7340915)
# 各版本實際渲染的欄位（其餘組合明示略過，並反向斷言標記確實沒出現，避免空過）
SIMPLE_RENDERED = {"alerts", "verdict.paragraphs"}


def _escaped_marker(payload):
    """payload 經 str() 後以跳脫形式出現在輸出的標記字串。"""
    if isinstance(payload, int):
        return str(payload)
    return "&lt;script&gt;" if "script" in str(payload) else "&lt;img src=x onerror=alert(1)&gt;"


class SanitizeNonStringBypass(SanitizeEndToEnd):
    def test_non_string_payloads_never_leave_live_markup(self):
        for field, setter in TEN_FIELD_SETTERS.items():
            for payload in PAYLOADS:
                nar = {}
                setter(nar, payload)
                marker = _escaped_marker(payload)
                for variant in ("full", "simple"):
                    h = self.gen(nar, variant)
                    for live in ("<script", "<img src=x onerror", "onerror=alert(1)>"):
                        self.assertNotIn(live, h, (field, variant, payload))
                    if variant == "simple" and field not in SIMPLE_RENDERED:
                        # 精簡版不渲染此欄：明示略過正對照，並確認標記確實不在輸出（不是空過）
                        self.assertNotIn(marker, h, (field, variant, payload))
                        continue
                    self.assertIn(marker, h, ("正對照：跳脫後的文字必須出現", field, variant, payload))

    # 兩版各自「alerts 有內容」的辨識：精簡版 div.alerts；完整版是 gen_qa_report 內聯樣式的 <ul style="background:#fff8e6…">
    ALERT_MARK = {"simple": '<div class="alerts">', "full": '<ul style="background:#fff8e6'}
    ABSENT_INPUTS = ("", "   ", False, 0, [""], ["   "], None, [])

    def test_absent_like_values_are_treated_as_absent_table(self):
        # 單一正規化規則：缺席類輸入 × {verdict.paragraphs, alerts} × {full, simple}
        for val in self.ABSENT_INPUTS:
            for variant in ("full", "simple"):
                h = self.gen({"verdict": {"paragraphs": val}}, variant)
                self.assertIn("逐列見下方明細表", h, ("paragraphs 缺席應回預設結論", val, variant))   # 只出現在預設結論段
                h = self.gen({"alerts": val}, variant)
                self.assertNotIn(self.ALERT_MARK[variant], h, ("alerts 缺席不得出框", val, variant))
        # 正對照：非空輸入在同一組合下確實出現（否則上面的 assertNotIn 可能是辨識條件失效）
        for variant in ("full", "simple"):
            self.assertIn(self.ALERT_MARK[variant], self.gen({"alerts": "單一提醒"}, variant), variant)
            self.assertIn(self.ALERT_MARK[variant], self.gen({"alerts": ["", "有字"]}, variant), variant)
            h = self.gen({"verdict": {"paragraphs": "單一結論"}}, variant)
            self.assertIn("單一結論", h)
            self.assertNotIn("逐列見下方明細表", h)                      # 有 writer 結論時預設結論段不出現
        # 混合：["", "有字"] → 「有字」為首段（精簡版只讀索引 0，不得是空白）；alerts 出現
        for variant in ("full", "simple"):
            h = self.gen({"verdict": {"paragraphs": ["", "有字"]}}, variant)
            self.assertIn("有字", h, variant)
            self.assertNotIn("逐列見下方明細表", h, variant)
            lead = '<p class="lead">有字</p>' if variant == "full" else None
            if lead:
                self.assertIn(lead, h)
            h = self.gen({"alerts": ["", "有字"]}, variant)
            self.assertIn("<li>有字</li>" if variant == "full" else "有字", h, variant)
            self.assertNotIn("<li></li>", h, variant)

    def test_normalizer_unit_table(self):
        for k, v in (("alerts", None), ("alerts", [None, "  ", False, 0, ""])):
            nar = rc.sanitize_narrative({k: v})
            self.assertNotIn(k, nar, v)
        self.assertEqual(rc.sanitize_narrative({"alerts": ["", "有字", None, 0]})["alerts"], ["有字"])
        self.assertEqual(rc.sanitize_narrative({"verdict": {"paragraphs": ["   ", "<b>x</b>"]}})["verdict"]["paragraphs"], ["<b>x</b>"])
        self.assertNotIn("paragraphs", rc.sanitize_narrative({"verdict": {"paragraphs": ["   "]}})["verdict"])

    def test_whole_field_given_as_list_or_dict(self):
        # 應為 list 的欄位給了 dict／單一值：不得迭代出未跳脫的鍵
        for nar in ({"alerts": {"<script>k</script>": "v"}}, {"alerts": "<script>s</script>"},
                    {"verdict": {"paragraphs": {"<script>k</script>": "v"}}}):
            for variant in ("full", "simple"):
                self.assertNotIn("<script", self.gen(nar, variant), (nar, variant))

    def test_stderr_warns_field_name_and_exit_zero(self):
        d = self.mk([pr(1, 100.0, 1.0, 0.0, 99.0)], NEW, glist=gl(1))
        inp = os.path.join(d.rd, "in.json")
        with open(inp, "w", encoding="utf-8") as f:
            json.dump({"evidence_note": ["<script>"]}, f)
        p = d.run([GEN_QA, d.rd, "--variant", "full", "--out", os.path.join(d.rd, "o.html"), "--input", inp])
        self.assertEqual(p.returncode, 0, p.stderr)
        self.assertIn("evidence_note", p.stderr)

    def test_string_control_still_clean(self):
        h = self.gen({"alerts": ["純文字提醒"]}, "full")
        self.assertIn("<li>純文字提醒</li>", h)


class CriteriaAlwaysShown(Base):
    WRITER = {"verdict": {"paragraphs": ["writer 結論段一", "writer 段二"]},
              "method": {"pass_def": "writer 自寫的狀態判定"},
              "summary": {"win_note": "writer 中獎補充"}}

    def gen(self, nar, variant):
        d = self.mk([pr(1, 100.0, 1.0, 0.0, 99.0), pr(2, 99.0, 1.0, 5.0, 103.0)], NEW, glist=gl(2))
        inp = os.path.join(d.rd, "in.json")
        with open(inp, "w", encoding="utf-8") as f:
            json.dump(nar, f, ensure_ascii=False)
        out = os.path.join(d.rd, "o.html")
        p = d.run([GEN_QA, d.rd, "--variant", variant, "--out", out, "--input", inp])
        self.assertEqual(p.returncode, 0, p.stderr)
        return open(out, encoding="utf-8").read()

    def test_summary_present_with_writer_overrides(self):
        for variant in ("full", "simple"):
            h = self.gen(self.WRITER, variant)
            self.assertIn("writer 結論段一", h)
            for s in ("下注成立證據二擇一", "真人／捕魚以遊戲內或平台紀錄為閘門"):
                self.assertIn(s, h, variant)
        hf = self.gen(self.WRITER, "full")
        self.assertIn("writer 自寫的狀態判定", hf)                  # writer 文字仍在，只是不能取代摘要

    def test_summary_not_duplicated_in_default(self):
        for variant in ("full", "simple"):
            self.assertEqual(self.gen({}, variant).count("下注成立證據二擇一"), 1, variant)

    def test_win_class_sentence_fixed_with_writer_win_note(self):
        h = self.gen(self.WRITER, "full")
        self.assertIn("列畫面讀到中獎", h)
        self.assertIn("列依餘額推定中獎", h)
        self.assertIn("款中獎值為推估", h)
        self.assertIn("writer 中獎補充", h)
        self.assertLess(h.index("列畫面讀到中獎"), h.index("writer 中獎補充"))     # writer 文字接在後面
        h0 = self.gen({}, "full")
        self.assertIn("列畫面讀到中獎", h0)
        self.assertIn("最大幾筆", h0)


class NoRepoPathsInHtml(Base):
    PAT = re.compile(r"\.py\b|docs/|\.claude/|CLAUDE\.md|SKILL\.md|scripts/")

    def check(self, d, variants=("full", "simple")):
        for v in variants:
            p, h = d.qa(v)
            self.assertEqual(p.returncode, 0, p.stderr)
            self.assertEqual(self.PAT.findall(h), [], v)
            yield h

    def test_fatal_no_run_meta_box_has_no_filename(self):
        """原 legacy 灰框測試改寫：無 run-meta ＝ 致命紅框；兩種訊息（0 列＝請初始化、已有列＝舊資料請開新目錄）都不得帶 repo 路徑。"""
        d0 = self.mk([], None, glist=gl(1))
        hs = list(self.check(d0))
        self.assertTrue(any("init_run_meta" in h for h in hs))      # 0 列：告訴人去初始化（只寫名稱，不帶 scripts/ 路徑）
        d1 = self.mk([pr(1, 100.0, 1.0, 0.0, 99.0, bet_debited=True)], None, glist=gl(1))
        hs = list(self.check(d1))
        self.assertTrue(any("開新的 run 目錄" in h for h in hs))    # 已有列：舊資料、不叫人跑 init
        self.assertFalse(any("init_run_meta" in h for h in hs))

    def test_yellow_and_grey_warning_boxes_have_no_filename(self):
        rows = [pr(1, 100.0, 1.0, 0.0, 90.0), pr(2, 90.0, 1.0, 0.0, 89.0, bet_debited=True, immediate_bal=10.0)]
        d = self.mk(rows, NEW, glist=gl(2))
        hs = list(self.check(d))
        self.assertTrue(any("結算算式對不上" in h for h in hs))

    def test_validator_grey_warning_banner_has_no_filename(self):
        res = vg.validate(self.mk([nrow(1), nrow(2, delta=None)], NEW).rd)
        self.assertGreater(res["warning_count"], 0)                  # 正對照：確實走到「通過但有警告」灰框
        h = vg.banner_html(res)
        self.assertIn("格式驗證通過，但有", h)
        self.assertNotRegex(h, self.PAT)

    def test_validation_error_red_box_has_no_filename(self):
        rows = [nrow(1, bet_debited=None, bet_record_seen=None)]      # new 規則：通過列兩證據都沒有 true＝錯誤
        d = self.mk(rows, NEW, glist=gl(1))
        res = vg.validate(d.rd)
        self.assertGreater(res["error_count"], 0)                     # 正對照：確實走到紅框
        self.assertIn("項錯誤（不算全綠）", vg.banner_html(res))
        for v in ("full", "simple"):
            p, h = d.qa(v)
            self.assertEqual(p.returncode, 0, p.stderr)
            self.assertIn("項錯誤（不算全綠）", h)
            self.assertEqual(self.PAT.findall(h), [], v)

    def test_not_evaluated_box_has_no_filename(self):
        rows = [nrow(1, delta=None)]
        d = self.mk(rows, NEW, glist=gl(1))
        res = vg.validate(d.rd)
        b = vg.banner_html(res)
        self.assertIn("未評估，不等於通過", b)                           # 正對照：確實走到未評估灰框
        self.assertNotRegex(b, self.PAT)
        for v in ("full", "simple"):
            p, h = d.qa(v)
            self.assertEqual(p.returncode, 0, p.stderr)
            self.assertIn("未評估，不等於通過", h)
            self.assertEqual(self.PAT.findall(h), [], v)

    def test_unknown_status_red_box_has_no_filename(self):
        rows = [pr(1, 100.0, 1.0, 0.0, 99.0), nrow(2, "TOTALLY_NEW_STATUS")]
        d = self.mk(rows, NEW, glist=gl(2))
        hs = list(self.check(d))
        self.assertTrue(any("TOTALLY_NEW_STATUS" in h for h in hs))


class MoreCoverage(Base):
    def test_win_kind_without_balances_falls_back_to_delta(self):
        g = {"status": "PASS", "win": None, "bet": 1.0, "before_bal": None, "after_bal": None, "delta": 2.0}
        k, b = rc.win_kind(g)
        self.assertEqual(k, "inferred")
        self.assertIn("餘額缺值，改用 delta", b)
        self.assertEqual(rc.win_kind(dict(g, delta=-1.0))[0], None)   # 必綠：delta = −注 ＝ 沒中
        self.assertEqual(rc.win_kind(dict(g, delta=None))[0], None)

    def test_est_win_games_counts_games_not_rows(self):
        rows = [pr(1, 100.0, 1.0, None, 99.0, est_win=0.0, name="SameGame", code="X"),
                pr(2, 99.0, 1.0, None, 98.0, est_win=0.0, name="SameGame", code="X")]
        d = self.mk(rows, NEW, glist=gl(2))
        p, _ = d.qa("full")
        self.assertEqual(jl(p)["est_win_games"], 1)

    def test_arith_skips_rounds_list(self):
        legacy_row = pr(1, 100.0, 1.0, 0.0, 90.0, rounds=[1, 2])
        res = self.v([legacy_row], NEW)
        self.assertEqual(warns(res, "arith_settle"), 0)
        self.assertEqual(res["checks"]["arith_settle"]["evaluated"], 0)
        self.assertEqual(res["checks"]["arith_settle"]["skipped"], 1)
        ctrl = self.v([pr(1, 100.0, 1.0, 0.0, 90.0, rounds=1)], NEW)    # 同一組數字、rounds 為整數：照報
        self.assertEqual(warns(ctrl, "arith_settle"), 1)

    def test_immediate_debit_skips_multi_round(self):
        for rs in (3, [1, 2]):
            res = self.v([pr(1, 100.0, 1.0, 0.0, 99.0, bet_debited=True, immediate_bal=10.0, rounds=rs)], NEW)
            self.assertEqual(warns(res, "immediate_debit"), 0, rs)
            self.assertEqual(res["checks"]["immediate_debit"]["skipped"], 1, rs)
        ctrl = self.v([pr(1, 100.0, 1.0, 0.0, 99.0, bet_debited=True, immediate_bal=10.0, rounds=1)], NEW)
        self.assertEqual(warns(ctrl, "immediate_debit"), 1)

    def test_row_with_numeric_delta_is_evaluated(self):
        # 列格式沒有「真人型態」專用欄位（見 docs/games-jsonl-schema.md），故此測試只證明：
        # delta 為數值的列照一般列評估；真人／捕魚列同理（只有 delta 為 null 才略過）
        res = self.v([pr(1, 100.0, 1.0, 0.0, 90.0)])
        self.assertEqual(res["checks"]["arith_settle"]["evaluated"], 1)


if __name__ == "__main__":
    unittest.main()
