# -*- coding: utf-8 -*-
"""真人／捕魚／other 的注單紀錄閘門（flow_kind、record_gate、rec_count）、init_run_meta、批次工具依型態拒收。

全為合成資料。SAMPLES 是純資料（紅樣本＋正對照），同一份樣本可餵給「改前的 main 驗證器」記錄缺口存在
（scratchpad 的 driver 會這樣做）：每個紅樣本都是「單一變因」——改前它在別的檢查都乾淨，只缺這條新規則，
所以改前是綠、改後才紅（判準原則 1／2：紅樣本證明閘門在危險態真的拒絕，不是靠別的檢查碰巧擋下）。
"""
import json
import os
import subprocess
import sys
import tempfile
import unittest

ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), ".."))
sys.path.insert(0, os.path.join(ROOT, "scripts"))
sys.path.insert(0, os.path.join(ROOT, ".claude", "skills", "qa-report"))
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from _shots import give_shots  # noqa: E402
import validate_games_jsonl as vg  # noqa: E402

APPEND = os.path.join(ROOT, "scripts", "batch", "append_batch.py")
MAKE = os.path.join(ROOT, "scripts", "batch", "make_batch.py")
INIT = os.path.join(ROOT, "scripts", "init_run_meta.py")

_UNSET = object()
META2_SPIN = {"schema_version": 2, "flow_kind": "spin"}


def lrow(idx, status="PASS", **kw):
    """真人一輪一列（合成）：預設證據完整（seen=true、筆數 +1、扣款觀測到），delta 有值。"""
    r = {"idx": idx, "list_idx": 1, "id": f"g{idx:03d}", "code": "T1", "name": "TableA", "nth": 0, "round": idx,
         "status": status, "before_bal": 1000.0, "immediate_bal": 990.0, "after_bal": 990.0, "delta": -10.0,
         "bet": 10.0, "win": 0.0, "win_equals_bet": False, "est_win": None, "bet_debited": True, "bet_record_seen": True,
         "rec_count_before": idx - 1, "rec_count_after": idx, "spin_time": f"2026-01-01 00:00:{idx:02d}", "note": ""}
    for k, v in kw.items():
        if v is _UNSET:
            r.pop(k, None)
        else:
            r[k] = v
    return r


def frow(idx, status="PASS", **kw):
    """捕魚一場一列（合成）：rounds=1；場層級筆數 0→3（一張注單涵蓋多發，增量可 >1）。"""
    r = {"idx": idx, "list_idx": 1, "id": f"g{idx:03d}", "code": "F1", "name": "FishA", "nth": 0, "rounds": 1,
         "status": status, "before_bal": 1000.0, "immediate_bal": None, "after_bal": 940.0, "delta": -60.0,
         "bet": 60.0, "win": None, "est_win": 0.0, "win_equals_bet": None, "bet_debited": True, "bet_record_seen": True,
         "rec_count_before": 0, "rec_count_after": 3, "shots": 6, "spin_time": f"2026-01-01 00:00:{idx:02d}", "note": ""}
    for k, v in kw.items():
        if v is _UNSET:
            r.pop(k, None)
        else:
            r[k] = v
    return r


def srow(idx, status="PASS", **kw):
    """電子（spin）一輪一列：預設帶 round 與 rec_count（0→0）、seen=null，flow_kind=spin 時不受 record_gate 影響。"""
    base = {"rec_count_before": 0, "rec_count_after": 0, "bet_record_seen": None}
    base.update(kw)
    return lrow(idx, status, **base)


LIVE = {"schema_version": 2, "flow_kind": "live"}
FISH = {"schema_version": 2, "flow_kind": "fishing"}
OTHER = {"schema_version": 2, "flow_kind": "other"}
SPIN = {"schema_version": 2, "flow_kind": "spin"}

# name -> (rows, meta, 期望：{check_id: 新版該檢查的 errors 數}；改前 main 驗證器的總判決 rc 都該是 0)
RED = {
    # 假扣款：只有扣款訊號、沒有紀錄證據（bet_record_seen 欄存在且為 null）——改前 main 放行（bet_debited=true 就夠）
    "live_fake_debit_seen_null": ([lrow(1, bet_record_seen=None, rec_count_before=_UNSET, rec_count_after=_UNSET)], LIVE, {"record_gate": 1}),
    "live_fake_debit_seen_false": ([lrow(1, bet_record_seen=False, rec_count_before=_UNSET, rec_count_after=_UNSET)], LIVE, {"record_gate": 1}),
    # 紀錄 1→3：seen=true 但增量 2（疑似重複下注）
    "live_rec_1_to_3": ([lrow(1, rec_count_before=1, rec_count_after=3)], LIVE, {"rec_count": 1}),
    # seen=false 但筆數增加（兩個證據互相矛盾；扣款為 true 所以 bet_evidence 放行）
    "live_seen_false_but_rec_up": ([lrow(1, bet_record_seen=False, rec_count_before=1, rec_count_after=2)], LIVE, {"rec_count": 1}),
    # 字串 "true" 不算布林：改前 main 在 null_vs_zero 也會紅，所以這個樣本的「單一變因」是 record_gate 要多報一筆
    "live_seen_string_true": ([lrow(1, bet_record_seen="true", rec_count_before=_UNSET, rec_count_after=_UNSET)], LIVE, {"record_gate": 1}),
    # 筆數剛好 +1 只認 +1：筆數 1→3 且 seen 缺（None）→ 沒有證據
    "live_rec_up_two_no_seen": ([lrow(1, bet_record_seen=None, rec_count_before=1, rec_count_after=3)], LIVE, {"record_gate": 1, "rec_count": 1}),
    "live_rec_not_int": ([lrow(1, bet_record_seen=None, rec_count_before="1", rec_count_after="2")], LIVE, {"record_gate": 1, "rec_count": 2}),
    "other_pass_no_record": ([lrow(1, bet_record_seen=None, rec_count_before=_UNSET, rec_count_after=_UNSET)], OTHER, {"record_gate": 1}),
    "fishing_session_pass_no_record": ([frow(1, bet_record_seen=None, rec_count_before=_UNSET, rec_count_after=_UNSET)], FISH, {"record_gate": 1}),
    "fishing_session_seen_true_but_rec_flat": ([frow(1, rec_count_before=2, rec_count_after=2)], FISH, {"rec_count": 1}),
    "fishing_shots_bad_type": ([frow(1, shots="6")], FISH, {"rec_count": 1}),
    "fishing_shots_old_list_encoding": ([frow(1, shots=[{"rec_count_before": 0}])], FISH, {"rec_count": 1}),
    "fishing_shot_details_bad_type": ([frow(1, shot_details=[1, 2])], FISH, {"rec_count": 1}),
    # M1 紅樣本：同條件但筆數 3→3（沒增加）→ 沒有任何證據（bet_evidence 與 record_gate 都紅）
    "live_rec_flat_debited_null": ([lrow(4, bet_debited=None, bet_record_seen=None, rec_count_before=3, rec_count_after=3)], LIVE, {"bet_evidence": 1, "record_gate": 1}),
    "live_rec_flat_seen_absent": ([lrow(4, bet_debited=None, bet_record_seen=_UNSET, rec_count_before=3, rec_count_after=3)], LIVE, {"bet_evidence": 1, "record_gate": 1}),
    # M3：live run 的列覆寫 spin：沒有 note＝錯誤（繞過閘門的入口）
    "live_run_row_override_spin_no_note": ([lrow(1), srow(2, code="S9", list_idx=2, name="Sub", flow_kind="spin", round=1, note="")], LIVE, {"flow_kind": 1}),
    "live_run_row_override_spin_note_missing": ([lrow(1), srow(2, code="S9", list_idx=2, name="Sub", flow_kind="spin", round=1, note=_UNSET)], LIVE, {"flow_kind": 1}),
    "row_flow_kind_null": ([srow(1, flow_kind=None)], SPIN, {"flow_kind": 1}),
    # M5：PENDING_BO 不吃負證據
    "fishing_pending_bo_with_seen_false": ([frow(1, status="PASS_PENDING_BO", bet_record_seen=False, rec_count_before=_UNSET, rec_count_after=_UNSET)], FISH, {"record_gate": 1}),
    "fishing_pending_bo_with_flat_counts": ([frow(1, status="PASS_PENDING_BO", bet_record_seen=None, rec_count_before=2, rec_count_after=2)], FISH, {"record_gate": 1}),
    "live_pending_bo_is_not_exempt": ([lrow(1, status="PASS_PENDING_BO", bet_record_seen=None, rec_count_before=_UNSET, rec_count_after=_UNSET)], LIVE, {"record_gate": 1}),
    # 型態分流鍵：缺、非枚舉、列覆寫非枚舉
    "flow_kind_missing": ([srow(1)], {"schema_version": 2}, {"flow_kind": 1}),
    "flow_kind_not_enum": ([srow(1)], {"schema_version": 2, "flow_kind": "live_baccarat"}, {"flow_kind": 1}),
    "flow_kind_row_override_not_enum": ([srow(1, flow_kind="live_baccarat")], SPIN, {"flow_kind": 1}),
}
GREEN = {
    "live_seen_true_debited_null": ([lrow(1, bet_debited=None, rec_count_before=_UNSET, rec_count_after=_UNSET)], LIVE),
    # 筆數 3→4、seen 為 null：以 bet_debited=true 滿足既有 bet_evidence（bet_evidence 不在本次修改範圍，缺欄仍是錯誤）
    "live_rec_exactly_plus_one_seen_null": ([lrow(4, bet_debited=None, bet_record_seen=None, rec_count_before=3, rec_count_after=4)], LIVE),
    "live_rec_plus_one_seen_field_absent": ([lrow(4, bet_debited=None, bet_record_seen=_UNSET, rec_count_before=3, rec_count_after=4)], LIVE),
    "fishing_rec_up_debited_null_seen_absent": ([frow(1, bet_debited=None, bet_record_seen=_UNSET, rec_count_before=0, rec_count_after=2)], FISH),
    "live_all_delta_null_with_evidence": ([lrow(1, delta=None, win=None, win_equals_bet=None, before_bal=None, after_bal=None, immediate_bal=None),
                                           lrow(2, delta=None, win=None, win_equals_bet=None, before_bal=None, after_bal=None, immediate_bal=None)], LIVE),
    "other_with_record": ([lrow(1)], OTHER),
    "fishing_session_with_record_and_flat_shots": ([frow(1, shot_details=[{"rec_count_before": 0, "rec_count_after": 0},
                                                                   {"rec_count_before": 0, "rec_count_after": 0},
                                                                   {"rec_count_before": 0, "rec_count_after": 3}])], FISH),
    "fishing_session_rec_up_two_is_fine": ([frow(1, bet_record_seen=None, rec_count_before=0, rec_count_after=2)], FISH),
    "fishing_pending_bo_without_record": ([frow(1, status="PASS_PENDING_BO", bet_record_seen=None, rec_count_before=_UNSET, rec_count_after=_UNSET)], FISH),
    # 電子 run 帶 round＋rec_count（0→0），flow_kind=spin：不受 record_gate／rec_count 影響
    "spin_with_round_and_rec_count": ([srow(1), srow(2)], SPIN),
    # 捕魚段的 crash 替補款：列覆寫 flow_kind=spin（run 層級是 fishing）
    "fishing_run_spin_substitute_row": ([frow(1), srow(2, code="S9", list_idx=2, name="CrashSub", flow_kind="spin", round=1,
                                                      note="替補款：捕魚進不去，改用電子")], FISH),
}


class Tmp:
    def __init__(self, rows, meta):
        self.tmp = tempfile.TemporaryDirectory()
        self.rd = self.tmp.name
        with open(os.path.join(self.rd, "games.jsonl"), "w", encoding="utf-8") as f:
            for r in give_shots(self.rd, list(rows)):
                f.write(json.dumps(r) + "\n")
        if meta is not None:
            with open(os.path.join(self.rd, "run-meta.json"), "w", encoding="utf-8") as f:
                json.dump(meta, f)

    def close(self):
        self.tmp.cleanup()


def errs(res, cid):
    return res["checks"][cid]["errors"]


class Samples(unittest.TestCase):
    def check(self, rows, meta):
        d = Tmp(rows, meta)
        self.addCleanup(d.close)
        return vg.validate(d.rd)

    def test_red_samples_turn_red_on_the_intended_check(self):
        for name, (rows, meta, expect) in RED.items():
            with self.subTest(name):
                res = self.check(rows, meta)
                self.assertEqual(res["rc"], 1, (name, res["checks"]))
                for cid, n in expect.items():
                    self.assertEqual(errs(res, cid), n, (name, cid, res["checks"][cid]["examples"]))
                    self.assertGreater(res["checks"][cid]["evaluated"], 0, (name, cid))        # 規則真的評估過，不是零觸發

    def test_green_controls_are_green_and_evaluated(self):
        for name, (rows, meta) in GREEN.items():
            with self.subTest(name):
                res = self.check(rows, meta)
                self.assertEqual(res["rc"], 0, (name, [(c, j["examples"]) for c, j in res["checks"].items() if j["errors"]]))
                self.assertEqual(res["error_count"], 0)
                if meta["flow_kind"] != "spin":
                    self.assertGreater(res["checks"]["record_gate"]["evaluated"], 0, name)     # 正對照：非 spin 列在綠樣本裡也真的被評估
                    if "pending_bo" not in name:
                        self.assertGreater(res["checks"]["rec_count"]["evaluated"], 0, name)

    def test_each_red_check_has_a_green_twin_on_both_states(self):
        """每條新規則兩態都量到：紅樣本讓它 errors>0，綠樣本讓它 evaluated>0 且 errors==0。"""
        for cid in ("flow_kind", "record_gate", "rec_count"):
            red = [n for n, (_, _, ex) in RED.items() if cid in ex]
            self.assertTrue(red, cid)
        for cid in ("record_gate", "rec_count"):
            ok = []
            for name, (rows, meta) in GREEN.items():
                res = self.check(rows, meta)
                j = res["checks"][cid]
                if j["evaluated"] > 0 and j["errors"] == 0:
                    ok.append(name)
            self.assertTrue(ok, cid)

    def test_pure_spin_run_marks_gates_not_applicable_not_unevaluated(self):
        res = self.check([srow(1)], SPIN)
        for cid in ("record_gate", "rec_count"):
            self.assertEqual(res["checks"][cid]["status"], "not_applicable")
        self.assertNotIn("record_gate", vg.not_evaluated(res))
        self.assertNotIn("rec_count", vg.not_evaluated(res))
        self.assertEqual(vg.not_applicable(res), ["record_gate", "rec_count"])
        self.assertIn("本 run 無真人／捕魚／other 列", vg.banner_html(res))
        self.assertIn("不適用", vg.render_text(res))          # CLI 文字輸出不得 KeyError

    def test_unresolved_kind_is_not_applicable_but_loud(self):
        """flow_kind 缺：不得把 record_gate 標成「不適用」（那是未評估）；flow_kind 本身已是錯誤。"""
        res = self.check([lrow(1, bet_record_seen=None, rec_count_before=_UNSET, rec_count_after=_UNSET)], {"schema_version": 2})
        self.assertEqual(res["checks"]["record_gate"]["status"], "not_evaluated")
        self.assertIn("record_gate", vg.not_evaluated(res))
        self.assertEqual(res["checks"]["record_gate"]["skipped"], 1)     # 不默認成任何型態
        self.assertEqual(res["rc"], 1)

    def test_non_spin_all_null_delta_is_warning_not_error(self):
        rows, meta = GREEN["live_all_delta_null_with_evidence"]
        res = self.check(rows, meta)
        j = res["checks"]["pass_needs_measure"]
        self.assertEqual(j["errors"], 0)
        self.assertEqual(j["warnings"], 1)
        self.assertIn("未經機械驗證", j["examples"][0]["msg"])
        self.assertEqual(res["rc"], 0)                                   # 警告不擋全綠

    def test_unverified_settlement_note_reaches_banner_and_summary(self):
        rows, meta = GREEN["live_all_delta_null_with_evidence"]
        res = self.check(rows, meta)
        self.assertIn("結算讀值未經機械驗證", vg.banner_html(res))
        self.assertTrue(any("結算讀值未經機械驗證" in x for x in vg.banner_md(res)))
        rows2, meta2 = GREEN["live_seen_true_debited_null"]
        self.assertNotIn("結算讀值未經機械驗證", vg.banner_html(self.check(rows2, meta2)))      # 有 delta 的對照不出現

    def test_separate_shot_rows_collide_with_shape_mix(self):
        """捕魚逐發若另開 round 列會撞 shape_mix：這是「發放在場列內」的實測理由。"""
        shot = frow(2, bet_record_seen=None, rec_count_before=0, rec_count_after=0)
        shot.pop("rounds")
        shot["round"] = 1
        res = self.check([frow(1), shot], FISH)
        self.assertGreater(errs(res, "shape_mix"), 0)

    def test_m3_live_run_never_not_applicable_even_with_zero_rows(self):
        res = self.check([], LIVE)
        for cid in ("record_gate", "rec_count"):
            self.assertEqual(res["checks"][cid]["status"], "not_evaluated", cid)
        self.assertNotIn("本 run 無真人", vg.banner_html(res))
        self.assertEqual(vg.not_applicable(res), [])

    def test_m3_override_spin_with_note_is_green_but_warns_with_idx(self):
        rows = [lrow(1), srow(2, code="S9", list_idx=2, name="Sub", flow_kind="spin", round=1, note="替補：進不去真人桌改用電子")]
        res = self.check(rows, LIVE)
        self.assertEqual(res["rc"], 0, res["checks"]["flow_kind"])
        j = res["checks"]["flow_kind"]
        self.assertEqual(j["warnings"], 1)
        self.assertEqual(j["examples"][0]["idx"], 2)
        # 危險態：覆寫 spin 且只有扣款（無紀錄證據）＝閘門被繞過，驗證器沒有紅 → 靠警告列 idx 讓人看見
        rows[1] = srow(2, code="S9", list_idx=2, name="Sub", flow_kind="spin", round=1, note="替補", bet_record_seen=None)
        self.assertEqual(self.check(rows, LIVE)["checks"]["flow_kind"]["warnings"], 1)

    def test_s1_override_rows_are_listed_in_banner_with_idx(self):
        rows = [lrow(1), srow(2, code="S9", list_idx=2, name="Sub", flow_kind="spin", round=1, note="替補")]
        res = self.check(rows, LIVE)
        self.assertEqual(vg.override_idxs(res), [2])
        self.assertIn("此列未套注單紀錄閘門（替補覆寫）", vg.banner_html(res))
        self.assertIn("idx 2", vg.banner_html(res))
        self.assertTrue(any("idx 2" in x and "替補覆寫" in x for x in vg.banner_md(res)))
        self.assertEqual(vg.override_idxs(self.check([lrow(1)], LIVE)), [])      # 對照：沒覆寫就不出現

    def test_m1_spin_row_bet_evidence_unchanged(self):
        """spin 列的 bet_evidence 行為不變：筆數 +1 對 spin 不算證據；缺欄／兩欄無 true 仍紅。"""
        r = srow(1, bet_debited=None, bet_record_seen=None, rec_count_before=3, rec_count_after=4)
        self.assertEqual(errs(self.check([r], SPIN), "bet_evidence"), 1)
        r = srow(1, bet_debited=None, bet_record_seen=_UNSET)
        self.assertEqual(errs(self.check([r], SPIN), "bet_evidence"), 1)

    def test_extras_warnings(self):
        res = self.check([frow(1, rounds=2)], FISH)
        self.assertEqual(res["checks"]["rec_count"]["warnings"], 1)           # 捕魚一場一列
        res = self.check([lrow(1, bet_record_seen=True, rec_count_before=5, rec_count_after=None)], LIVE)
        self.assertEqual(res["checks"]["rec_count"]["warnings"], 1)           # 半觀測
        res = self.check([lrow(1, bet_record_seen=None, bet_debited=True, rec_count_before=5, rec_count_after=4)], LIVE)
        self.assertEqual(res["checks"]["rec_count"]["warnings"], 1)           # 筆數減少
        self.assertEqual(res["checks"]["rec_count"]["errors"], 0)

    def test_unverified_note_uses_structured_tag(self):
        rows, meta = GREEN["live_all_delta_null_with_evidence"]
        res = self.check(rows, meta)
        self.assertEqual([v["tag"] for v in res["checks"]["pass_needs_measure"]["tagged"]], ["unverified_settlement"])

    def test_spin_rows_all_null_delta_still_error(self):
        """正對照：整檔無 delta＝錯誤仍只對 spin 列成立（沒有被放寬）；型態無法判定的列同樣照 spin 算。"""
        spin_rows = [srow(1, delta=None)]
        self.assertEqual(errs(self.check(spin_rows, SPIN), "pass_needs_measure"), 1)
        self.assertEqual(errs(self.check(spin_rows, {"schema_version": 2}), "pass_needs_measure"), 1)

    def test_mixed_run_nonspin_rows_do_not_hide_spin_all_null(self):
        rows = [frow(1), srow(2, delta=None, code="S9", list_idx=2, name="Sub", flow_kind="spin", round=1)]
        res = self.check(rows, FISH)
        self.assertEqual(errs(res, "pass_needs_measure"), 1)             # 替補 spin 列全無 delta：不因旁邊有捕魚列而放過

    def test_no_run_meta_or_no_version_is_fatal_not_legacy(self):
        """原 legacy 測試改寫成反例：沒有 run-meta／缺 schema_version／schema_version=1 都是致命（rc 2），沒有降級提醒的路。"""
        for label, meta in (("無 run-meta", None), ("缺版本", {"flow_kind": "live"}), ("v1", {"schema_version": 1, "flow_kind": "live"})):
            with self.subTest(label):
                res = vg.validate(self._dir([lrow(1, bet_record_seen=None)], meta))
                self.assertEqual(res["rc"], 2)
                self.assertIsNone(res["profile"])
                self.assertTrue(vg.blocks_green(res))

    def _dir(self, rows, meta):
        d = Tmp(rows, meta)
        self.addCleanup(d.close)
        return d.rd

    def test_fishing_shots_only_without_session_is_not_a_thing(self):
        """逐發明細在場列內：場列缺 bet_record_seen 欄同樣被 bet_evidence 擋（既有規則不變）。"""
        res = self.check([frow(1, bet_record_seen=_UNSET, rec_count_before=_UNSET, rec_count_after=_UNSET)], FISH)
        self.assertGreater(errs(res, "bet_evidence"), 0)


def run(script, *args, stdin=None):
    return subprocess.run([sys.executable, script, *args], capture_output=True, text=True, input=stdin)


class QaReportConsumes(unittest.TestCase):
    """報告消費端：新狀態（not_applicable／not_evaluated／spin_override／unverified_settlement）不崩潰且頂端有顯示（full 與 simple）。"""
    QA = os.path.join(ROOT, ".claude", "skills", "qa-report", "gen_qa_report.py")

    def render(self, rows, meta, variant):
        t = tempfile.TemporaryDirectory()
        self.addCleanup(t.cleanup)
        with open(os.path.join(t.name, "games.jsonl"), "w", encoding="utf-8") as f:
            f.write("".join(json.dumps(r) + "\n" for r in give_shots(t.name, list(rows))))
        with open(os.path.join(t.name, "run-meta.json"), "w", encoding="utf-8") as f:
            json.dump(meta, f)
        with open(os.path.join(t.name, "full-game-list.json"), "w", encoding="utf-8") as f:
            json.dump({"source": "unenumerable", "note": "x", "games": []}, f)
        out = os.path.join(t.name, "o.html")
        p = subprocess.run([sys.executable, self.QA, t.name, "--variant", variant, "--out", out], capture_output=True, text=True)
        self.assertEqual(p.returncode, 0, p.stderr[-300:])
        with open(out, encoding="utf-8") as f:
            return f.read()

    def test_new_states_render_in_both_variants(self):
        cases = [([srow(1)], SPIN, "本 run 無真人"),
                 (GREEN["live_all_delta_null_with_evidence"][0], LIVE, "未經機械驗證"),
                 ([lrow(1), srow(2, code="S9", list_idx=2, name="Sub", flow_kind="spin", round=1, note="替補")], LIVE, "替補覆寫"),
                 ([lrow(1, bet_record_seen=None, rec_count_before=_UNSET, rec_count_after=_UNSET)], LIVE, "沒有注單紀錄證據")]
        for rows, meta, needle in cases:
            for variant in ("full", "simple"):
                with self.subTest(needle=needle, variant=variant):
                    self.assertIn(needle, self.render(rows, meta, variant))

    def test_clean_live_run_shows_none_of_the_four_markers(self):
        """反例：證據齊全、delta 有值、無覆寫的乾淨 live run，四個特徵字串都不得出現（否則上面的 assertIn 分不出「顯示」與「恆顯示」）。"""
        markers = ("本 run 無真人", "未經機械驗證", "替補覆寫", "沒有注單紀錄證據")
        for variant in ("full", "simple"):
            html = self.render([lrow(1)], LIVE, variant)
            for m in markers:
                with self.subTest(marker=m, variant=variant):
                    self.assertNotIn(m, html)


class InitRunMeta(unittest.TestCase):
    def mk(self, meta=_UNSET, games=None):
        t = tempfile.TemporaryDirectory()
        self.addCleanup(t.cleanup)
        if meta is not _UNSET:
            with open(os.path.join(t.name, "run-meta.json"), "w", encoding="utf-8") as f:
                f.write(meta if isinstance(meta, str) else json.dumps(meta))
        if games is not None:
            with open(os.path.join(t.name, "games.jsonl"), "w", encoding="utf-8") as f:
                f.write(games)
        return t.name

    def read(self, d):
        with open(os.path.join(d, "run-meta.json"), encoding="utf-8") as f:
            return json.load(f)

    def test_creates_with_version_and_kind(self):
        d = self.mk()
        r = run(INIT, "--report-dir", d, "--flow-kind", "live")
        self.assertEqual(r.returncode, 0, r.stderr)
        self.assertEqual(self.read(d), {"schema_version": 2, "flow_kind": "live"})
        self.assertEqual(os.listdir(d), ["run-meta.json"])               # 沒留暫存檔

    def test_extra_fields_are_merged_but_not_version_or_kind(self):
        d = self.mk()
        self.assertEqual(run(INIT, "--report-dir", d, "--flow-kind", "spin", "--extra", '{"brand":"B","range":"1-3"}').returncode, 0)
        self.assertEqual(self.read(d), {"schema_version": 2, "flow_kind": "spin", "brand": "B", "range": "1-3"})
        d2 = self.mk()
        r = run(INIT, "--report-dir", d2, "--flow-kind", "spin", "--extra", '{"flow_kind":"live"}')
        self.assertEqual(r.returncode, 2)
        self.assertFalse(os.path.exists(os.path.join(d2, "run-meta.json")))

    def test_invalid_flow_kind_rejected_and_nothing_written(self):
        for bad in ("live_baccarat", "", "SPIN", "fish"):
            d = self.mk()
            r = run(INIT, "--report-dir", d, "--flow-kind", bad)
            self.assertEqual(r.returncode, 2, bad)
            self.assertEqual(os.listdir(d), [])
        self.assertNotEqual(run(INIT, "--report-dir", self.mk()).returncode, 0)    # 不給 --flow-kind＝參數錯誤，沒有預設

    def test_existing_meta_keeps_fields_and_is_idempotent(self):
        d = self.mk(meta={"brand": "B", "lobby_url": "x"})
        self.assertEqual(run(INIT, "--report-dir", d, "--flow-kind", "fishing").returncode, 0)
        m = self.read(d)
        self.assertEqual(m, {"brand": "B", "lobby_url": "x", "schema_version": 2, "flow_kind": "fishing"})
        before = open(os.path.join(d, "run-meta.json"), "rb").read()
        self.assertEqual(run(INIT, "--report-dir", d, "--flow-kind", "fishing").returncode, 0)
        self.assertEqual(open(os.path.join(d, "run-meta.json"), "rb").read(), before)

    def test_conflicts_are_errors_and_do_not_overwrite(self):
        for meta, args in (({"schema_version": 2, "flow_kind": "live"}, ["--flow-kind", "spin"]),
                           ({"schema_version": 1}, ["--flow-kind", "spin"]),
                           ({"brand": "B"}, ["--flow-kind", "spin", "--extra", '{"brand":"C"}'])):
            d = self.mk(meta=meta)
            before = open(os.path.join(d, "run-meta.json"), "rb").read()
            r = run(INIT, "--report-dir", d, *args)
            self.assertEqual(r.returncode, 2, (meta, args))
            self.assertEqual(open(os.path.join(d, "run-meta.json"), "rb").read(), before)

    def test_broken_meta_and_old_data_are_refused(self):
        d = self.mk(meta="{broken")
        self.assertEqual(run(INIT, "--report-dir", d, "--flow-kind", "spin").returncode, 2)
        self.assertEqual(open(os.path.join(d, "run-meta.json")).read(), "{broken")
        d = self.mk(games='{"idx":1}\n')                                  # 結果檔已有列、沒有 run-meta＝舊資料
        self.assertEqual(run(INIT, "--report-dir", d, "--flow-kind", "spin").returncode, 2)
        self.assertFalse(os.path.exists(os.path.join(d, "run-meta.json")))
        d = self.mk(meta={"brand": "B"}, games='{"idx":1}\n')            # 有 run-meta 但缺 schema_version 且已有列
        self.assertEqual(run(INIT, "--report-dir", d, "--flow-kind", "spin").returncode, 2)

    def test_non_int_schema_version_refused(self):
        d = self.mk(meta={"schema_version": 2.0})
        before = open(os.path.join(d, "run-meta.json"), "rb").read()
        self.assertEqual(run(INIT, "--report-dir", d, "--flow-kind", "spin").returncode, 2)
        self.assertEqual(open(os.path.join(d, "run-meta.json"), "rb").read(), before)

    def test_v2_with_rows_missing_flow_kind_is_filled_with_warning(self):
        d = self.mk(meta={"schema_version": 2}, games='{"idx":1}\n')
        r = run(INIT, "--report-dir", d, "--flow-kind", "spin")
        self.assertEqual(r.returncode, 0, r.stderr)
        self.assertIn("結果檔已有列", r.stderr)
        self.assertEqual(self.read(d)["flow_kind"], "spin")

    def test_missing_dir_rejected(self):
        self.assertEqual(run(INIT, "--report-dir", "/nonexistent-xyz", "--flow-kind", "spin").returncode, 2)

    def test_written_meta_makes_validator_use_new_profile_with_kind(self):
        d = self.mk(games=json.dumps(srow(1)) + "\n")
        self.assertEqual(run(INIT, "--report-dir", d, "--flow-kind", "spin").returncode, 2)   # 已有列＝舊資料，拒絕
        d = self.mk()
        run(INIT, "--report-dir", d, "--flow-kind", "spin")
        with open(os.path.join(d, "games.jsonl"), "w", encoding="utf-8") as f:
            f.write(json.dumps(give_shots(d, [srow(1)])[0]) + "\n")
        res = vg.validate(d)
        self.assertEqual(res["profile"], "new")
        self.assertEqual(res["rc"], 0, res["checks"])


class BatchToolsRejectNonSpin(unittest.TestCase):
    def setUp(self):
        self.t = tempfile.TemporaryDirectory()
        self.addCleanup(self.t.cleanup)
        self.rd = self.t.name

    def meta(self, m):
        with open(os.path.join(self.rd, "run-meta.json"), "w", encoding="utf-8") as f:
            json.dump(m, f)

    def batch(self, data):
        p = os.path.join(self.rd, "batch-in.json")
        with open(p, "w", encoding="utf-8") as f:
            json.dump(data, f)
        return p

    def snap(self):
        return {n: open(os.path.join(self.rd, n), "rb").read() for n in sorted(os.listdir(self.rd)) if n != "batch-in.json"}

    @staticmethod
    def res(li, **kw):
        r = {"list_idx": li, "code": f"C{li}", "list_name": f"G{li}", "status": "PASS", "before_bal": 1000.0, "after_bal": 990.0,
             "bet": 10.0, "win": 0.0, "bet_debited": True, "bet_record_seen": None, "spin_time": f"2026-01-01 00:00:{li:02d}"}
        r.update(kw)
        return r

    def test_known_residual_gap_live_round1_row_without_flow_kind_enters_spin_run(self):
        """已知殘餘缺口（不是預期行為）：列上沒有 flow_kind 時，真人列 round=1 在 spin 的 run 裡照樣被收進去；
        防線只能靠編排層在 run 層級分流（init_run_meta），列級偽裝無從偵測。這個測試只是把缺口釘住、不是背書。"""
        self.meta({"schema_version": 2, "flow_kind": "spin"})
        r = run(APPEND, "--report-dir", self.rd, self.batch([self.res(1, round=1, round_id="R1")]))
        self.assertEqual(r.returncode, 0, r.stderr)           # 沒有列級 flow_kind 時無從得知它是真人（所以編排層必須在 run 層級分流）

    def test_run_level_non_spin_is_rejected_bytes_unchanged(self):
        for kind in ("live", "fishing", "other", "live_baccarat"):
            with self.subTest(kind):
                t = tempfile.TemporaryDirectory()
                self.addCleanup(t.cleanup)
                self.rd = t.name
                self.meta({"schema_version": 2, "flow_kind": kind})
                with open(os.path.join(self.rd, "games.jsonl"), "w", encoding="utf-8") as f:
                    f.write(json.dumps({"idx": 1, "list_idx": 9, "status": "LOAD_FAIL"}) + "\n")
                before = self.snap()
                r = run(APPEND, "--report-dir", self.rd, self.batch([self.res(1)]))
                self.assertEqual(r.returncode, 2, r.stderr)
                self.assertEqual(self.snap(), before)

    def test_row_level_non_spin_rejects_whole_batch(self):
        self.meta({"schema_version": 2, "flow_kind": "spin"})
        before = self.snap()
        r = run(APPEND, "--report-dir", self.rd, self.batch([self.res(1), self.res(2, flow_kind="live")]))
        self.assertEqual(r.returncode, 2, r.stderr)
        self.assertEqual(self.snap(), before)                  # 混入一列 live：整批拒收，第一列也沒寫
        r = run(APPEND, "--report-dir", self.rd, self.batch([self.res(1, flow_kind="live_baccarat")]))
        self.assertEqual(r.returncode, 2)
        self.assertEqual(self.snap(), before)

    def test_spin_control_still_writes(self):
        self.meta({"schema_version": 2, "flow_kind": "spin"})
        r = run(APPEND, "--report-dir", self.rd, self.batch([self.res(1), self.res(2, flow_kind="spin")]))
        self.assertEqual(r.returncode, 0, r.stderr)
        with open(os.path.join(self.rd, "games.jsonl"), encoding="utf-8") as f:
            self.assertEqual(len([x for x in f if x.strip()]), 2)

    def test_missing_flow_kind_is_rejected_not_defaulted(self):
        self.meta({"schema_version": 2})
        before = self.snap()
        r = run(APPEND, "--report-dir", self.rd, self.batch([self.res(1)]))
        self.assertEqual(r.returncode, 2)
        self.assertEqual(self.snap(), before)

    def test_auto_create_meta_needs_explicit_flow_kind(self):
        r = run(APPEND, "--report-dir", self.rd, self.batch([self.res(1)]))
        self.assertEqual(r.returncode, 2)
        self.assertFalse(os.path.exists(os.path.join(self.rd, "run-meta.json")))
        self.assertFalse(os.path.exists(os.path.join(self.rd, "games.jsonl")))
        r = run(APPEND, "--report-dir", self.rd, "--flow-kind", "live", self.batch([self.res(1)]))
        self.assertEqual(r.returncode, 2)
        self.assertEqual(sorted(self.snap()), [])
        r = run(APPEND, "--report-dir", self.rd, "--flow-kind", "spin", self.batch([self.res(1)]))
        self.assertEqual(r.returncode, 0, r.stderr)
        with open(os.path.join(self.rd, "run-meta.json"), encoding="utf-8") as f:
            self.assertEqual(json.load(f), {"schema_version": 2, "flow_kind": "spin"})

    def test_flag_conflicting_with_existing_meta_is_rejected(self):
        self.meta({"schema_version": 2, "flow_kind": "spin"})
        self.assertEqual(run(APPEND, "--report-dir", self.rd, "--flow-kind", "other", self.batch([self.res(1)])).returncode, 2)

    # ---- make_batch
    def make_setup(self, meta, rows=None):
        glist = os.path.join(self.rd, "full-game-list.json")
        with open(glist, "w", encoding="utf-8") as f:
            json.dump({"games": [{"idx": 1, "name": "G1", "code": "C1"}, {"idx": 2, "name": "G2", "code": "C2"}]}, f)
        tpl = os.path.join(self.rd, "t.js.txt")
        with open(tpl, "w", encoding="utf-8") as f:
            f.write("const L = __CODES__;")
        if meta is not None:
            self.meta(meta)
        if rows is not None:
            with open(os.path.join(self.rd, "games.jsonl"), "w", encoding="utf-8") as f:
                for r in rows:
                    f.write(json.dumps(r) + "\n")
        self.out = os.path.join(self.rd, "out.js")
        return ["--list", glist, "--results", os.path.join(self.rd, "games.jsonl"), "--template", tpl, "--out", self.out,
                "--report-dir", self.rd, "--first-batch"]

    def test_make_batch_rejects_non_spin_before_any_write(self):
        for kind in ("live", "fishing", "other", "live_baccarat"):
            with self.subTest(kind):
                t = tempfile.TemporaryDirectory()
                self.addCleanup(t.cleanup)
                self.rd = t.name
                args = self.make_setup({"schema_version": 2, "flow_kind": kind})
                before = self.snap()
                r = run(MAKE, *args)
                self.assertEqual(r.returncode, 2, r.stderr)
                self.assertEqual(self.snap(), before)           # 帳本不存在、--out 不存在
                self.assertFalse(os.path.exists(self.out))

    def test_m2_fresh_dir_without_run_meta_rejected_with_and_without_first_batch(self):
        for extra in ([], ["--first-batch"]):
            with self.subTest(extra):
                t = tempfile.TemporaryDirectory()
                self.addCleanup(t.cleanup)
                self.rd = t.name
                args = self.make_setup(None)
                if not extra:
                    args.remove("--first-batch")
                before = self.snap()
                r = run(MAKE, *args)
                self.assertEqual(r.returncode, 2, r.stderr)
                self.assertIn("init_run_meta", r.stderr)
                self.assertEqual(self.snap(), before)            # 帳本沒建
                self.assertFalse(os.path.exists(self.out))

    def test_m2b_fresh_dir_needs_valid_spin_meta_not_just_any_file(self):
        bad = [("{}", "{}"), ("brand", '{"brand":"B"}'), ("v1", '{"schema_version":1}'), ("v1spin", '{"schema_version":1,"flow_kind":"spin"}'),
               ("broken", "{broken"), ("list", "[]"), ("nokind", '{"schema_version":2}'), ("live", '{"schema_version":2,"flow_kind":"live"}'),
               ("float", '{"schema_version":2.0,"flow_kind":"spin"}'), ("bool", '{"schema_version":true,"flow_kind":"spin"}')]
        for first in (True, False):
            for name, text in bad:
                with self.subTest(name=name, first_batch=first):
                    t = tempfile.TemporaryDirectory()
                    self.addCleanup(t.cleanup)
                    self.rd = t.name
                    args = self.make_setup(None)
                    with open(os.path.join(self.rd, "run-meta.json"), "w", encoding="utf-8") as f:
                        f.write(text)
                    if not first:
                        args.remove("--first-batch")
                    before = self.snap()
                    r = run(MAKE, *args)
                    self.assertEqual(r.returncode, 2, r.stderr)
                    self.assertEqual(self.snap(), before)
                    self.assertFalse(os.path.exists(self.out))
                    self.assertFalse(os.path.exists(os.path.join(self.rd, "make_batch.state.json")))
        # 正對照
        t = tempfile.TemporaryDirectory()
        self.addCleanup(t.cleanup)
        self.rd = t.name
        args = self.make_setup(META2_SPIN)
        r = run(MAKE, *args)
        self.assertEqual(r.returncode, 0, r.stderr)
        self.assertTrue(os.path.exists(self.out))

    def test_m2_old_dir_with_ledger_and_no_run_meta_is_refused(self):
        """原「舊目錄照舊放行」改成一律拒收：exit 2、不動帳本、不寫 --out；提示開新目錄、不叫人跑 init。"""
        args = self.make_setup(META2_SPIN)
        self.assertEqual(run(MAKE, *args).returncode, 0)          # 建帳本
        os.unlink(os.path.join(self.rd, "run-meta.json"))          # 舊目錄：有帳本、沒有 run-meta
        args.remove("--first-batch")
        before = self.snap()
        r = run(MAKE, *args)
        self.assertEqual(r.returncode, 2, r.stderr)
        self.assertIn("舊資料", r.stderr)
        self.assertIn("新的 run 目錄", r.stderr)
        self.assertNotIn("init_run_meta", r.stderr)
        self.assertFalse(os.path.exists(self.out))                         # 上一批留下的 --out 被清掉、沒有新批（避免誤重跑）
        after, before = self.snap(), dict(before)
        before.pop("out.js", None)
        self.assertEqual(after, before)                                    # 帳本位元組不變、沒有新檔

    def test_make_batch_v2_without_flow_kind_rejected_spin_ok(self):
        args = self.make_setup({"schema_version": 2})
        self.assertEqual(run(MAKE, *args).returncode, 2)
        self.assertFalse(os.path.exists(os.path.join(self.rd, "make_batch.state.json")))
        t = tempfile.TemporaryDirectory()
        self.addCleanup(t.cleanup)
        self.rd = t.name
        args = self.make_setup({"schema_version": 2, "flow_kind": "spin"})
        r = run(MAKE, *args)
        self.assertEqual(r.returncode, 0, r.stderr)
        self.assertTrue(os.path.exists(self.out))

    def test_make_batch_rejects_result_rows_with_non_spin_kind(self):
        args = self.make_setup({"schema_version": 2, "flow_kind": "spin"})
        self.assertEqual(run(MAKE, *args).returncode, 0)                  # 第一批：建帳本
        with open(os.path.join(self.rd, "games.jsonl"), "w", encoding="utf-8") as f:
            f.write(json.dumps({"idx": 1, "list_idx": 1, "code": "C1", "status": "PASS", "flow_kind": "live"}) + "\n")
        args.remove("--first-batch")
        before = self.snap()
        r = run(MAKE, *args)
        self.assertEqual(r.returncode, 2)
        self.assertIn("flow_kind", r.stderr)                              # 擋下的原因是型態，不是帳本
        self.assertFalse(os.path.exists(self.out))                        # 舊 --out 被刪、沒有新批
        after = self.snap()
        after_ledger = after.pop("make_batch.state.json")
        before_ledger = before.pop("make_batch.state.json")
        self.assertEqual(after_ledger, before_ledger)                     # 帳本位元組不變


if __name__ == "__main__":
    unittest.main()
