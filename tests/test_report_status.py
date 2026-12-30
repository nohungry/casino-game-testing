# -*- coding: utf-8 -*-
"""PR-A 測試：狀態分級唯一定義、報告不靜默吞錯。純標準庫 unittest。

執行：uv run python -m unittest discover -s tests（無 uv 時 python3 -m unittest discover -s tests）
fixture 全為合成資料；品牌／站台一律用字母代號。每個新行為各有「必紅」與「必綠」樣本。
"""
import json
import os
import re
import subprocess
import sys
import tempfile
import unittest

ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), ".."))
QA = os.path.join(ROOT, ".claude", "skills", "qa-report")
GEN_QA = os.path.join(QA, "gen_qa_report.py")
GEN_DETAIL = os.path.join(QA, "gen_detail_only.py")
GEN_ART = os.path.join(ROOT, ".claude", "skills", "test-game-brand", "gen_run_artifacts.py")
sys.path.insert(0, QA)
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from _shots import give_shots  # noqa: E402
import report_common as rc  # noqa: E402


ABSENT = object()


def row(idx, status="PASS", **kw):
    """合成一列：餘額鏈每款扣 10。"""
    base = 1000.0 - 10 * (idx if isinstance(idx, int) else 0)
    g = {"idx": idx, "code": f"C{idx}", "name": f"Game{idx}", "status": status,
         "before_bal": base, "after_bal": base - 10, "delta": -10.0, "bet": 10.0, "win": 0.0,
         "spin_time": "2026-01-01 00:00:00", "note": ""}
    if isinstance(status, str) and status.startswith("PASS"):    # new 規則：通過類列兩個證據欄必填（預設＝觀測到扣款、沒看紀錄）
        g.update(bet_debited=True, bet_record_seen=None)
    g.update(kw)
    for k in [k for k, v in g.items() if v is ABSENT]:    # kw 傳 ABSENT＝該欄整個不寫（測缺欄用）
        del g[k]
    return g


class Run:
    """建一個暫存 report_dir 並跑產生器。只有一種格式：一律寫 run-meta（schema_version=2、flow_kind=spin）；
    整數 idx 的列補 list_idx／rounds（沒給才補）並寫對應清單，讓「全 PASS 的乾淨 run」在唯一格式下確實能全綠
    （test_all_pass_is_green 是這個 fixture 的必綠對照：其他測試的 all_green=False 才能歸因於各自要測的壞元素，不是缺 run-meta）。"""

    def __init__(self, rows, raw_lines=()):
        self.tmp = tempfile.TemporaryDirectory()
        self.rd = self.tmp.name
        for g in rows:
            if isinstance(g.get("idx"), int) and not isinstance(g.get("idx"), bool):
                g.setdefault("list_idx", g["idx"])
                g.setdefault("rounds", 1)
        _write(os.path.join(self.rd, "run-meta.json"), json.dumps({"schema_version": 2, "flow_kind": "spin"}))
        lst = sorted({g["list_idx"] for g in rows if isinstance(g.get("list_idx"), int)})
        if lst:
            _write(os.path.join(self.rd, "full-game-list.json"), json.dumps([{"idx": i, "name": f"Game{i}"} for i in lst]))
        with open(os.path.join(self.rd, "games.jsonl"), "w", encoding="utf-8") as f:
            for r in give_shots(self.rd, list(rows)):
                f.write(json.dumps(r, ensure_ascii=False) + "\n")
            for ln in raw_lines:
                f.write(ln + "\n")

    def close(self):
        self.tmp.cleanup()

    def _run(self, args):
        return subprocess.run([sys.executable] + args, capture_output=True, text=True,
                              encoding="utf-8")

    def qa(self, variant="full", input_path=None):
        out = os.path.join(self.rd, f"qa-{variant}.html")
        args = [GEN_QA, self.rd, "--variant", variant, "--out", out]
        if input_path is not None:
            args += ["--input", input_path]
        p = self._run(args)
        return p, _read(out)

    def detail(self):
        out = os.path.join(self.rd, "d.html")
        p = self._run([GEN_DETAIL, self.rd, "--out", out])
        return p, _read(out)

    def art(self):
        p = self._run([GEN_ART, self.rd])
        md = os.path.join(self.rd, "run-summary.md")
        return p, _read(md)


def _read(path):
    if not os.path.exists(path):
        return ""
    with open(path, encoding="utf-8") as f:
        return f.read()


def _write(path, text):
    with open(path, "w", encoding="utf-8") as f:
        f.write(text)


def last_json(p):
    return json.loads(p.stdout.strip().splitlines()[-1])


class ClassifyStatus(unittest.TestCase):
    def test_tiers(self):
        self.assertEqual(rc.classify_status("PASS"), rc.CLEAN_PASS)
        for s in ("PASS_PARTIAL", "PASS_WITH_ANOMALY", "PASS_ON_RETEST", "PASS_LATE_SETTLED",
                  "PASS_PENDING_BO"):
            self.assertEqual(rc.classify_status(s), rc.CONDITIONAL_PASS, s)
        for s in ("PASS_BET_NOT_MINIMUM", "PASS_MANUAL_RETEST", "PASS_UNSETTLED"):
            self.assertEqual(rc.classify_status(s), rc.CONDITIONAL_PASS, s)
        for s in ("LOAD_FAIL", "SPIN_NO_DELTA", "BET_NOT_PLACED", "BET_UNCONFIRMED", "FAIL", "DRY_RUN", "LAUNCH_OK",
                  "STUCK_RECOVERED"):
            self.assertEqual(rc.classify_status(s), rc.FAIL, s)

    def test_bet_unconfirmed_is_non_pass_and_not_reconciler_source(self):
        # 必紅：下注未確認不是通過類（不進對帳來源 A）、也不是未知；必綠：它進非通過
        self.assertEqual(rc.classify_status("BET_UNCONFIRMED"), rc.FAIL)
        self.assertFalse(rc.is_passing_family("BET_UNCONFIRMED"))
        self.assertIn("BET_UNCONFIRMED", rc.FAIL_STATUSES)
        self.assertNotIn("BET_UNCONFIRMED", rc.CONDITIONAL_PASS_STATUSES)

    def test_unknown_never_counts_as_pass(self):
        # 必紅樣本：舊邏輯 startswith("PASS") 會把這些全當通過
        for s in ("PASS（遊戲內逐發扣款驗證）；後台未結算", "PASS_SOMETHING_NEW", "pass", "PASSED",
                  "", None, 3, "PARTIAL", "EXTRA_IN_BO"):
            self.assertEqual(rc.classify_status(s), rc.UNKNOWN, repr(s))

    def test_summarize_all_green(self):
        self.assertTrue(rc.summarize_statuses([row(1), row(2)])["all_green"])          # 必綠
        self.assertFalse(rc.summarize_statuses([])["all_green"])                         # 空集合不算全綠
        for bad in ("PASS_WITH_ANOMALY", "LOAD_FAIL", "整句中文狀態"):                    # 必紅
            self.assertFalse(rc.summarize_statuses([row(1), row(2, bad)])["all_green"], bad)
        # 壞行 > 0 不算全綠（必紅）；0 則全綠（必綠）
        self.assertFalse(rc.summarize_statuses([row(1), row(2)], bad_lines=1)["all_green"])
        self.assertTrue(rc.summarize_statuses([row(1), row(2)], bad_lines=0)["all_green"])


class GeneratorsStatus(unittest.TestCase):
    def tearDown(self):
        for r in getattr(self, "_runs", []):
            r.close()

    def mk(self, rows, raw=()):
        r = Run(rows, raw)
        self._runs = getattr(self, "_runs", []) + [r]
        return r

    def test_unknown_status_not_green_and_listed(self):
        weird = "PASS（遊戲內逐發扣款驗證）；後台未結算"
        r = self.mk([row(1), row(2, weird)])
        for variant in ("full", "simple"):
            p, html = r.qa(variant)
            self.assertEqual(p.returncode, 0, p.stderr)
            j = last_json(p)
            self.assertEqual(j["unknown"], 1)
            self.assertFalse(j["all_green"])
            self.assertEqual(j["pass"], 1)
            self.assertIn("未知狀態 1 列", html)
            self.assertIn(weird, html)                     # 原值照列
            self.assertIn(f'class="st unk">{weird}', html)   # 明細列 chip 亮紅
        p, html = r.detail()
        self.assertEqual(last_json(p)["unknown"], 1)
        self.assertIn("未知狀態 1 列", html)
        self.assertIn('class="st unk">', html)
        p, md = r.art()
        self.assertEqual(last_json(p)["unknown"], 1)
        self.assertIn("未知狀態 1 列", md)

    def test_betid_label_mentions_game_side_fallback(self):
        r = Run([row(1)])
        try:
            p, md = r.art()
            self.assertIn("注單號（bo_betid，無則遊戲端 betid）：", md)
            self.assertNotIn("已記後台注單號", md)
        finally:
            r.close()

    def test_conditional_pass_not_green_and_counts_agree(self):
        r = self.mk([row(1), row(2), row(3, "PASS_WITH_ANOMALY")])
        cleans = []
        for variant in ("full", "simple"):
            p, html = r.qa(variant)
            j = last_json(p)
            cleans.append(j["pass"])
            self.assertEqual(j["conditional_pass"], 1)
            self.assertEqual(j["unknown"], 0)
            self.assertFalse(j["all_green"])
            self.assertIn("附條件通過 1 列", html)
            self.assertIn('class="st cond">PASS_WITH_ANOMALY', html)          # 明細列 chip
        _, full = r.qa("full")
        self.assertIn('chip warn">乾淨通過', full)                              # verdict chip 非綠
        self.assertNotIn('chip pass">乾淨通過', full)
        _, simple = r.qa("simple")
        self.assertIsNone(re.search(r'乾淨通過 <b class="pos">', simple))      # KPI 不亮綠
        self.assertIn('class="st cond">PASS_WITH_ANOMALY', r.detail()[1])
        p, _ = r.detail()
        j = last_json(p); cleans.append(j["pass"])
        self.assertEqual(j["conditional_pass"], 1); self.assertFalse(j["all_green"])
        p, _ = r.art()
        j = last_json(p); cleans.append(j["clean_pass"])
        self.assertEqual(j["conditional_pass"], 1); self.assertFalse(j["all_green"])
        self.assertEqual(cleans, [2, 2, 2, 2])             # 四個產物的乾淨通過數一致

    def test_all_pass_is_green(self):
        r = self.mk([row(1), row(2), row(3)])
        for variant in ("full", "simple"):
            p, html = r.qa(variant)
            j = last_json(p)
            self.assertTrue(j["all_green"]); self.assertEqual(j["pass"], 3)
            if variant == "full":
                self.assertIn('chip pass">乾淨通過', html)
            else:
                self.assertIsNotNone(re.search(r'乾淨通過 <b class="pos">', html))
            self.assertFalse(re.search(r"未知狀態 \d+ 列", html))     # 沒有紅色未知警示
            self.assertFalse(re.search(r"附條件通過 [1-9]\d* 列", html))
        self.assertTrue(last_json(r.detail()[0])["all_green"])
        self.assertTrue(last_json(r.art()[0])["all_green"])

    def test_invalid_severity_shown_raw_with_red_flag(self):
        r = self.mk([row(1)])
        nar = os.path.join(r.rd, "nar.json")
        _write(nar, json.dumps({"defects": [{"id": "X-1", "sev": "P5", "title": "t"},
                                            {"id": "X-2", "sev": "P2", "title": "u"}]}))
        for variant in ("full", "simple"):
            p, html = r.qa(variant, nar)
            self.assertEqual(p.returncode, 0, p.stderr)
            self.assertIn("無效嚴重度：P5", html)
            self.assertIn("chip sev-bad", html)
            # 只有 P2 一筆走一般樣式；P5 不得被改成 P3
            self.assertNotIn('chip p3">P3', html)
        # 必綠：全有效 → 沒有紅標
        _write(nar, json.dumps({"defects": [{"id": "X-2", "sev": "p2", "title": "u"}]}))
        p, html = r.qa("simple", nar)
        self.assertNotIn("無效嚴重度", html)
        self.assertNotIn("chip sev-bad", html)
        self.assertIn('chip p2">P2', html)

    def test_bad_input_json_exits_nonzero(self):
        r = self.mk([row(1)])
        bad = os.path.join(r.rd, "bad.json")
        _write(bad, "{not json")
        p, _ = r.qa("full", bad)
        self.assertNotEqual(p.returncode, 0)
        self.assertIn("ERROR", p.stderr)
        p, _ = r.qa("full", os.path.join(r.rd, "missing.json"))   # 給了但不存在也是失敗
        self.assertNotEqual(p.returncode, 0)
        # 給了 --input 但內容不是 object（含 null/[]/0/""）一律失敗，不得靜默當成 {}
        for payload in ("null", "[]", "0", '""', "[1]"):
            _write(bad, payload)
            p, _ = r.qa("full", bad)
            self.assertNotEqual(p.returncode, 0, payload)
        p, _ = r.qa("full", "")                                     # --input "" 也算有給
        self.assertNotEqual(p.returncode, 0)
        good = os.path.join(r.rd, "good.json")                     # 必綠
        _write(good, "{}")
        self.assertEqual(r.qa("full", good)[0].returncode, 0)
        self.assertEqual(r.qa("full")[0].returncode, 0)            # 沒給 --input：維持現行

    def test_null_idx_does_not_crash(self):
        r = self.mk([row(2), row(None), row(1)])
        for variant in ("full", "simple"):
            p, _ = r.qa(variant)
            self.assertEqual(p.returncode, 0, p.stderr)
        self.assertEqual(r.detail()[0].returncode, 0, r.detail()[0].stderr)
        self.assertEqual(r.art()[0].returncode, 0, r.art()[0].stderr)
        # idx 全為 null（兩個 None 比較曾會 TypeError）
        r2 = self.mk([row(None), row(None)])
        self.assertEqual(r2.qa("full")[0].returncode, 0)
        self.assertEqual(r2.art()[0].returncode, 0)
        order = [g["idx"] for g in sorted([row(None), row(2), row(1)], key=rc.idx_sort_key)]
        self.assertEqual(order, [1, 2, None])

    def test_bad_jsonl_lines_reported_in_html(self):
        r = self.mk([row(1), row(2)], raw=["{broken"])
        for variant in ("full", "simple"):
            p, html = r.qa(variant)
            self.assertEqual(last_json(p)["bad_lines"], 1)
            self.assertIn("1 行壞資料", html)
        self.assertIn("1 行壞資料", r.detail()[1])
        self.assertIn("1 行壞資料", r.art()[1])
        clean = self.mk([row(1), row(2)])                          # 必綠：無壞行 → 無警示
        for variant in ("full", "simple"):
            self.assertNotIn("壞資料", clean.qa(variant)[1])

    def test_report_text_has_no_overclaims(self):
        r = self.mk([row(1), row(2)])
        for variant in ("full", "simple"):
            p, html = r.qa(variant)
            for phrase in ("無假 PASS", "證明每一筆都是真實", "delta≠0 才 PASS", "驗證真實下注",
                           "逐筆真實下注", "確認真實下注", "為何這條線是證據"):
                self.assertNotIn(phrase, html, f"{variant}: {phrase}")
        self.assertIn("不能證明筆數", r.qa("full")[1])

    def test_games_covered_and_pass_delta_exclude_unknown(self):
        rows = [row(1), row(2, "PASS_SOMETHING_NEW", delta=-50.0),
                row(3, "PASS_ON_RETEST", delta=-70.0), row(4, "LAUNCH_OK")]
        r = self.mk(rows)
        j = last_json(r.qa("full")[0])
        self.assertEqual(j["games_covered"], 2)      # 乾淨 + 附條件；未知（含 PASS_ 開頭）與非通過不計
        self.assertEqual(j["unknown"], 1); self.assertEqual(j["fail"], 1)
        a = last_json(r.art()[0])
        self.assertEqual(a["pass_delta"], -10.0)     # 只含乾淨通過款

    def test_bad_lines_block_all_green(self):
        r = self.mk([row(1), row(2)], raw=["{broken"])
        for variant in ("full", "simple"):
            j = last_json(r.qa(variant)[0])
            self.assertFalse(j["all_green"])
        self.assertFalse(last_json(r.detail()[0])["all_green"])
        self.assertFalse(last_json(r.art()[0])["all_green"])
        _, full = r.qa("full")
        self.assertIn('chip warn">乾淨通過', full)

    def test_severity_missing_or_non_string(self):
        r = self.mk([row(1)])
        nar = os.path.join(r.rd, "nar.json")
        for sev, shown in ((None, "（未填）"), (5, "5"), (["P1"], "P1"), ({"a": 1}, "a"), ("", "（未填）")):
            d = {"id": "X-1", "title": "t"}
            if sev is not None:
                d["sev"] = sev
            _write(nar, json.dumps({"defects": [d]}))
            for variant in ("full", "simple"):
                p, html = r.qa(variant, nar)
                self.assertEqual(p.returncode, 0, f"{sev!r}: {p.stderr[-200:]}")
                self.assertIn("chip sev-bad", html, repr(sev))
                self.assertIn("無效嚴重度：", html)
                self.assertIn(shown, html)
                self.assertNotIn('chip p3">P3', html)

    def test_non_object_jsonl_line_counts_as_bad(self):
        r = self.mk([row(1)], raw=["[1,2]", "42", '"x"', "null"])
        j = last_json(r.qa("simple")[0])
        self.assertEqual(j["bad_lines"], 4)
        self.assertEqual(j["total"], 1)
        self.assertIn("4 行壞資料", r.qa("simple")[1])
        rows, bad = rc.load_jsonl_ex(os.path.join(r.rd, "games.jsonl"))
        self.assertEqual((len(rows), bad), (1, 4))

    def test_reconciler_doc_lists_exactly_conditional_values(self):
        # 防漂移：agent 不跑程式，文件必須完整列舉；列舉須等於 CONDITIONAL_PASS_STATUSES
        doc = _read(os.path.join(ROOT, ".claude", "agents", "backoffice-reconciler.md"))
        # 只看「來源 A =」那一行（其他段落提到 PASS_* 不算數）；找不到或多於一行就失敗
        lines = [ln for ln in doc.splitlines() if "來源 A =" in ln]
        self.assertEqual(len(lines), 1, f"來源 A 定義行應恰好 1 行，實際 {len(lines)}")
        self.assertEqual(set(re.findall(r"(?<![A-Z_])PASS_[A-Z_]+", lines[0])),
                         set(rc.CONDITIONAL_PASS_STATUSES))
        r = self.mk([row(1)])
        _, html = r.qa("full")                       # 預設 pass_def 文案也由集合組出
        for v in rc.CONDITIONAL_PASS_STATUSES:
            self.assertIn(v, html)

    def test_passing_family_for_reconciler_source(self):
        # 計畫固定用例：PASS_WITH_ANOMALY 應進 reconciler 來源（乾淨＋附條件）
        self.assertTrue(rc.is_passing_family("PASS"))
        self.assertTrue(rc.is_passing_family("PASS_WITH_ANOMALY"))
        for s in ("LOAD_FAIL", "PASS（整句中文）；後台未結算", None):
            self.assertFalse(rc.is_passing_family(s), repr(s))


def jl(p):
    return json.loads(p.stdout.strip().splitlines()[-1])


class BetEvidenceRuns(unittest.TestCase):
    """合成 run：下注成立證據二擇一、win 讀不到的推估（D1）。"""

    def _gen(self, rows):
        r = Run(rows)        # Run 一律寫 run-meta（schema_version=2）、list_idx／rounds 與清單：全綠需要覆蓋成立
        self.addCleanup(r.close)
        p, html = r.qa()
        self.assertEqual(p.returncode, 0, p.stderr)
        return jl(p), html

    def test_record_seen_without_immediate_debit_is_clean_pass(self):
        # (i) 立即扣款看不到（null）但紀錄多一筆 → 乾淨 PASS、全綠
        rows = [row(1, bet_debited=True, bet_record_seen=None),
                row(2, bet_debited=None, bet_record_seen=True)]
        j, _ = self._gen(rows)
        self.assertTrue(j["all_green"], j)
        self.assertEqual(j["pass"], 2)

    def test_both_evidence_missing_is_unconfirmed_not_all_green(self):
        # (ii-a) 兩者皆未觀測：status 必須是 BET_UNCONFIRMED（非通過），整批不全綠
        rows = [row(1, bet_debited=True), row(2, "BET_UNCONFIRMED", bet_debited=None, bet_record_seen=None)]
        j, html = self._gen(rows)
        self.assertFalse(j["all_green"], j)
        self.assertEqual(j["pass"], 1)
        self.assertEqual(j["fail"], 1)
        self.assertIn("BET_UNCONFIRMED", html)

    def test_pass_with_both_evidence_false_is_blocked(self):
        # (ii-b) 有鑑別力：status=PASS 但兩欄皆 false（或 false／null）→ 驗證器擋下，不得全綠
        for bad in ((False, False), (False, None), (None, None)):
            rows = [row(1, bet_debited=True, bet_record_seen=None),
                    row(2, bet_debited=bad[0], bet_record_seen=bad[1])]
            j, html = self._gen(rows)
            self.assertFalse(j["all_green"], (bad, j))
            self.assertGreaterEqual(j["schema_errors"], 1, bad)
            self.assertIn("bet_evidence", html)
        # 必綠對照（同批）：兩欄一 true 一 null／一 true 一 false → 可全綠
        for ok in ((True, None), (None, True), (True, False), (False, True)):
            rows = [row(1, bet_debited=True, bet_record_seen=None), row(2, bet_debited=ok[0], bet_record_seen=ok[1])]
            j, _ = self._gen(rows)
            self.assertTrue(j["all_green"], (ok, j))
            self.assertEqual(j["schema_errors"], 0, ok)
        # 沒有 run-meta（舊資料）：致命、不全綠、不產生下注證據判決（原 legacy「同樣資料不擋」已移除）
        r = Run([row(1, bet_debited=False, bet_record_seen=False)])
        self.addCleanup(r.close)
        os.unlink(os.path.join(r.rd, "run-meta.json"))
        p, _html = r.qa()
        self.assertEqual(p.returncode, 0, p.stderr)
        j = jl(p)
        self.assertFalse(j["all_green"], j)
        self.assertEqual(j["schema_rc"], 2)

    def test_win_null_negative_est_win_with_evidence_is_clean_pass(self):
        # 守住使用者否決的代決：win=null、est_win 為負、兩證據欄齊且有 true → 乾淨 PASS 全綠（不得被降級或要求補 win）
        rows = [row(1, bet_debited=True, bet_record_seen=None, win=None, est_win=-3.0, win_equals_bet=None)]
        j, _ = self._gen(rows)
        self.assertTrue(j["all_green"], j)
        self.assertEqual(j.get("schema_profile"), "new")

    def test_win_null_estimated_pass_is_green_and_report_marks_estimate(self):
        # (iii) win 讀不到：乾淨 PASS、全綠；est_win 顯示且標「推估」；沒推估的列不出現該字樣
        rows = [row(1, bet_debited=True, win=None, est_win=0.0, win_equals_bet=None)]
        j, html = self._gen(rows)
        self.assertTrue(j["all_green"], j)
        self.assertIn('class="est"', html)
        self.assertIn("推估", html)
        j0, html0 = self._gen([row(1, bet_debited=True)])
        self.assertNotIn('class="est"', html0)
        # 觀測到 win 時不得被 est_win 蓋掉顯示
        j1, html1 = self._gen([row(1, bet_debited=True, win=5.0, est_win=99.0)])
        self.assertNotIn("99.00", html1)


if __name__ == "__main__":
    unittest.main()
