# -*- coding: utf-8 -*-
"""PR-C1 測試：games.jsonl 欄位定案、驗證器、別名、同款取最後一次、code 名稱守門、文件防漂移。

執行：uv run python -m unittest discover -s tests
fixture 全為合成資料；品牌／站台一律不出現。每條檢查各有「必紅」與「必綠」樣本；
空檔、全 null、截斷、例外都要明確回報，不得假通過。
"""
import importlib.util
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
VALIDATOR = os.path.join(ROOT, "scripts", "validate_games_jsonl.py")
RUNNER_MD = os.path.join(ROOT, ".claude", "agents", "game-batch-runner.md")
SCHEMA_MD = os.path.join(ROOT, "docs", "games-jsonl-schema.md")
SKILL_MD = os.path.join(ROOT, ".claude", "skills", "test-game-brand", "SKILL.md")
sys.path.insert(0, QA)
sys.path.insert(0, os.path.join(ROOT, "scripts"))
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from _shots import give_shots, materialize_shots  # noqa: E402
import report_common as rc  # noqa: E402
import validate_games_jsonl as vg  # noqa: E402


def _load(path, name):
    spec = importlib.util.spec_from_file_location(name, path)
    m = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(m)
    return m


genqa = _load(GEN_QA, "genqa_for_test")


ABSENT = object()


def nrow(idx, status="PASS", **kw):
    """new 規格下合法的一款一行。餘額鏈每款扣 10；spin_time 隨 idx 遞增。"""
    base = 1000.0 - 10 * idx
    g = {"idx": idx, "list_idx": idx, "code": f"C{idx}", "name": f"Game{idx}", "rounds": 1, "status": status,
         "before_bal": base, "after_bal": base - 10, "delta": -10.0, "bet": 10.0, "win": 0.0,
         "spin_time": f"2026-01-01 00:{idx // 60:02d}:{idx % 60:02d}", "note": ""}
    if isinstance(status, str) and status.startswith("PASS"):    # new 規則：通過類列兩個證據欄必填（預設＝觀測到扣款、沒看紀錄）
        g.update(bet_debited=True, bet_record_seen=None)
    g.update(kw)
    for k in [k for k, v in g.items() if v is ABSENT]:    # kw 傳 ABSENT＝該欄整個不寫（測缺欄用）
        del g[k]
    return g


class D:
    """暫存 report_dir。meta=None 不寫 run-meta；meta=dict 寫 JSON；meta=str 原樣寫入（造壞檔）。"""

    def __init__(self, rows=(), meta=None, raw=(), glist=None, games_text=None, shots=True):
        self.tmp = tempfile.TemporaryDirectory()
        self.rd = self.tmp.name
        rows = list(rows)
        if shots == "materialize":
            materialize_shots(self.rd, rows)
        elif shots:     # 既有 fixture 一律補上有效截圖（不放寬檢查）；紅燈測試傳 shots=False 並自己寫 screenshots
            rows = give_shots(self.rd, rows)
        if games_text is None:
            games_text = "".join(json.dumps(r, ensure_ascii=False) + "\n" for r in rows) + "".join(x + "\n" for x in raw)
        if games_text is not False:
            with open(os.path.join(self.rd, "games.jsonl"), "w", encoding="utf-8") as f:
                f.write(games_text)
        if meta is not None:
            with open(os.path.join(self.rd, "run-meta.json"), "w", encoding="utf-8") as f:
                f.write(meta if isinstance(meta, str) else json.dumps(meta))
        if glist is not None:
            with open(os.path.join(self.rd, "full-game-list.json"), "w", encoding="utf-8") as f:
                json.dump(glist, f, ensure_ascii=False)

    def close(self):
        self.tmp.cleanup()

    def run(self, args):
        return subprocess.run([sys.executable] + args, capture_output=True, text=True, encoding="utf-8")

    def qa(self, variant="simple"):
        out = os.path.join(self.rd, f"qa-{variant}.html")
        p = self.run([GEN_QA, self.rd, "--variant", variant, "--out", out])
        return p, _read(out)

    def art(self):
        p = self.run([GEN_ART, self.rd])
        return p, _read(os.path.join(self.rd, "run-summary.md"))

    def detail(self):
        out = os.path.join(self.rd, "d.html")
        p = self.run([GEN_DETAIL, self.rd, "--out", out])
        return p, _read(out)


def _read(path):
    if not os.path.exists(path):
        return ""
    with open(path, encoding="utf-8") as f:
        return f.read()


NEW = {"schema_version": 2, "flow_kind": "spin"}


def gl(n):
    """合成清單：idx 1..n（PR-C2：new 規格全綠需要清單才算覆蓋）。"""
    return [{"idx": i, "name": f"Game{i}"} for i in range(1, n + 1)]


class Base(unittest.TestCase):
    def tearDown(self):
        for d in getattr(self, "_ds", []):
            d.close()

    def mk(self, rows=(), meta=NEW, **kw):
        d = D(rows, meta, **kw)
        self._ds = getattr(self, "_ds", []) + [d]
        return d

    def v(self, rows, meta=NEW, **kw):
        return vg.validate(self.mk(rows, meta, **kw).rd)

    def errs(self, res, cid):
        return res["checks"][cid]["errors"]

    def assertRed(self, res, cid):
        self.assertEqual(res["rc"], 1, f"{cid}: {res['checks'][cid]}")
        self.assertGreater(self.errs(res, cid), 0, cid)

    def assertClean(self, res):
        self.assertEqual(res["rc"], 0, json.dumps(res["checks"], ensure_ascii=False)[:600])
        self.assertEqual(res["error_count"], 0)


class ValidatorChecks(Base):
    def test_baseline_green(self):
        res = self.v([nrow(1), nrow(2), nrow(3)])
        self.assertClean(res)
        self.assertEqual(res["profile"], "new")
        self.assertEqual(res["warning_count"], 0)

    def test_status_vocab(self):
        self.assertRed(self.v([nrow(1), nrow(2, "PASS（整句中文）")]), "status_vocab")
        self.assertRed(self.v([nrow(1), nrow(2, None)]), "status_vocab")
        self.assertClean(self.v([nrow(1), nrow(2, "LOAD_FAIL", delta=None, before_bal=None, after_bal=None, bet=None, win=None)]))

    def test_required_fields(self):
        r = nrow(2)
        del r["name"]
        self.assertRed(self.v([nrow(1), r]), "required_fields")
        bad_idx = nrow(2)
        bad_idx["idx"] = "2"
        self.assertRed(self.v([nrow(1), bad_idx]), "required_fields")
        self.assertRed(self.v([nrow(1), nrow(2, name="  ")]), "required_fields")
        self.assertRed(self.v([nrow(1), nrow(2, list_idx="2")]), "required_fields")

    def test_list_idx_missing_is_warning_only(self):
        r = nrow(2)
        del r["list_idx"]
        res = self.v([nrow(1), r])
        self.assertClean(res)
        self.assertEqual(res["warning_count"], 1)

    def test_row_shape(self):
        no_marker = nrow(2)
        del no_marker["rounds"]
        self.assertRed(self.v([nrow(1), no_marker]), "row_shape")
        both = nrow(2, round=1)
        self.assertRed(self.v([nrow(1), both]), "row_shape")
        self.assertRed(self.v([nrow(1), nrow(2, rounds=[1, 2])]), "row_shape")      # 舊版 list
        self.assertRed(self.v([nrow(1), nrow(2, rounds="1")]), "row_shape")
        self.assertRed(self.v([nrow(1), nrow(2, rounds=True)]), "row_shape")
        pr = nrow(2, round=0)
        del pr["rounds"]
        self.assertRed(self.v([nrow(1), pr]), "row_shape")                           # round>=1
        ok = nrow(2, round=1)
        del ok["rounds"]
        self.assertClean(self.v([nrow(1), ok]))
        zero = nrow(2, "LOAD_FAIL", rounds=0, delta=None)
        self.assertClean(self.v([nrow(1), zero]))                                    # rounds=0 合法

    def test_round_looks_like_round_id_is_warning(self):
        r = nrow(2, round=123456789)
        del r["rounds"]
        res = self.v([nrow(1), r])
        self.assertClean(res)
        self.assertGreaterEqual(res["warning_count"], 1)

    def test_shape_mix(self):
        a = nrow(1, list_idx=7, code="K7")
        b = nrow(2, list_idx=7, code="K7", round=1)
        del b["rounds"]
        self.assertRed(self.v([a, b]), "shape_mix")                                  # 同款混用
        c = nrow(2, list_idx=8, round=1)
        del c["rounds"]
        self.assertClean(self.v([a, c]))                                             # 不同款各自一種列形

    def test_duplicate_round_needs_retest_of(self):
        def pr(idx, rnd, **kw):
            r = nrow(idx, list_idx=5, code="K5", round=rnd, **kw)
            del r["rounds"]
            return r
        self.assertRed(self.v([pr(1, 1), pr(2, 2), pr(3, 2)]), "shape_mix")          # 必紅：輪序重複沒標重測
        res = self.v([pr(1, 1), pr(2, 2, status="SPIN_NO_DELTA", delta=0.0), pr(3, 2, status="PASS_ON_RETEST", retest_of=2)])
        self.assertClean(res)                                                        # 必綠：明確 retest_of

    def test_same_game_listed_twice(self):
        """大廳把同一款遊戲列了兩次（清單兩項同一個 code）：各自從第 1 輪起算，不是重複。"""
        def pr(idx, place, rnd):
            r = nrow(idx, list_idx=place, code="K5", round=rnd)
            del r["rounds"]
            return r
        twice = [{"idx": 5, "code": "K5"}, {"idx": 9, "code": "K5"}]
        self.assertClean(self.v([pr(1, 5, 1), pr(2, 5, 2), pr(3, 9, 1), pr(4, 9, 2)], glist=twice))
        self.assertRed(self.v([pr(1, 5, 1), pr(2, 9, 1), pr(3, 9, 1)], glist=twice), "shape_mix")   # 同一個清單序才是重複
        self.assertRed(self.v([pr(1, 5, 1), pr(2, None, 1)], glist=twice), "shape_mix")             # 不知道是哪一個，當成重複
        self.assertRed(self.v([pr(1, None, 1), pr(2, 5, 1)], glist=twice), "shape_mix")
        self.assertRed(self.v([pr(1, [5], 1), pr(2, "5", 1)], glist=twice), "shape_mix")            # 清單序不是整數，等於不知道

    def test_two_list_numbers_need_the_list_to_prove_it(self):
        """A 測兩次、第二次的清單編號填成 B 的：清單證明不了大廳把 A 列了兩次，就是重複。"""
        def pr(idx, place, **kw):
            r = nrow(idx, list_idx=place, code="KA", round=1, **kw)
            del r["rounds"]
            return r
        rows = [pr(1, 1), pr(2, 2)]
        a, b = {"idx": 1, "code": "KA"}, {"idx": 2, "code": "KB"}
        for name, glist in (("other game", [a, b]), ("no list", None), ("no code", [a, {"idx": 2}]), ("neither has code", [{"idx": 1}, {"idx": 2}]),
                            ("not in list", [a]), ("duplicate list idx", [a, {"idx": 2, "code": "KA"}, {"idx": 2, "code": "KA"}]),
                            ("list codes are another game", [{"idx": 1, "code": "KB"}, {"idx": 2, "code": "KB"}]),
                            ("entries not objects", [1, 2]), ("broken", {"nope": 1}),
                            ("unenumerable", {"source": "unenumerable", "games": []})):
            with self.subTest(name):
                res = self.v(rows, glist=glist)
                self.assertRed(res, "shape_mix")
                msg = res["checks"]["shape_mix"]["examples"][0]["msg"]
                self.assertIn("list_idx 填錯就改正", msg)
                self.assertIn("清單那兩項補上相同的 code", msg)
                self.assertIn("retest_of", msg)
        # 第一列填錯、第二列填對：兩邊都要對得上，只看後面那一列不夠
        self.assertRed(self.v([pr(1, 2), pr(2, 1)], glist=[a, b]), "shape_mix")
        # 必綠：清單真的把 A 列了兩次（型別與前後空白不同也算同一個 code）
        self.assertClean(self.v(rows, glist=[a, {"idx": "2", "code": " KA "}]))
        # 必綠：真的重測就帶 retest_of（沒有清單也一樣）
        self.assertClean(self.v([pr(1, 1, status="SPIN_NO_DELTA", delta=0.0), pr(2, 2, status="PASS_ON_RETEST", retest_of=1)]))

    def test_two_list_numbers_without_report_dir_stay_as_before(self):
        """直接呼叫 run_checks、沒傳清單：照舊；傳 None（沒有清單）才當成重複。"""
        items = []
        for idx in (1, 2):
            r = nrow(idx, list_idx=idx, code="KA", round=1)
            del r["rounds"]
            items.append((idx, r))
        self.assertEqual(vg.run_checks(items, [], False, 2, NEW)["shape_mix"].violations, [])
        self.assertEqual(len(vg.run_checks(items, [], False, 2, NEW, glist=None)["shape_mix"].violations), 1)

    def test_idx_order(self):
        self.assertRed(self.v([nrow(1), nrow(2), nrow(2, code="x", list_idx=9)]), "idx_order")   # 重複
        self.assertRed(self.v([nrow(1), nrow(3), nrow(2, spin_time="2026-01-01 05:00:00")]), "idx_order")  # 倒退
        self.assertClean(self.v([nrow(1), nrow(2), nrow(5), nrow(9)]))               # 有跳號但遞增＝合法

    def test_idx_vs_spin_time(self):
        res = self.v([nrow(1, spin_time="2026-01-01 00:10:00"), nrow(2, spin_time="2026-01-01 00:05:00")])
        self.assertRed(res, "idx_vs_spin_time")
        # 必綠：ISO-Z 全 Z 且順序對；空值跳過
        res = self.v([nrow(1, spin_time="2026-01-01T00:00:01Z"), nrow(2, spin_time=None),
                      nrow(3, spin_time="2026-01-01T00:00:09.250Z")])
        self.assertClean(res)
        self.assertEqual(res["checks"]["idx_vs_spin_time"]["evaluated"], 1)
        # 同刻（相等）合法
        self.assertClean(self.v([nrow(1, spin_time="2026-01-01 00:00:01"), nrow(2, spin_time="2026-01-01 00:00:01")]))

    def test_spin_time_z_vs_space_is_not_comparable(self):
        res = self.v([nrow(1, spin_time="2026-01-01T00:00:01Z"), nrow(2, spin_time="2026-01-01 00:00:09")])
        self.assertRed(res, "idx_vs_spin_time")

    def test_spin_time_offsets_compared_in_utc(self):
        # +08:00 的 08:00:00 ＝ 00:00:00Z，早於 00:00:30Z → idx1 晚於 idx2 才該紅
        ok = self.v([nrow(1, spin_time="2026-01-01T08:00:00+08:00"), nrow(2, spin_time="2026-01-01T00:00:30Z")])
        self.assertClean(ok)
        bad = self.v([nrow(1, spin_time="2026-01-01T08:01:00+08:00"), nrow(2, spin_time="2026-01-01T00:00:30Z")])
        self.assertRed(bad, "idx_vs_spin_time")

    def test_spin_time_unparseable_not_skipped(self):
        self.assertRed(self.v([nrow(1), nrow(2, spin_time="昨天")]), "idx_vs_spin_time")
        self.assertRed(self.v([nrow(1), nrow(2, spin_time=12345)]), "idx_vs_spin_time")

    def test_spin_time_all_null_is_not_evaluated_not_ok(self):
        res = self.v([nrow(1, spin_time=None), nrow(2, spin_time="")])
        c = res["checks"]["idx_vs_spin_time"]
        self.assertEqual(c["status"], "not_evaluated")
        self.assertIn("不足 2 列", c["note"])
        self.assertIn("未評估", vg.render_text(res))

    def test_retest_nested(self):
        self.assertRed(self.v([nrow(1), nrow(2, retest={"status": "PASS"})]), "retest_nested")
        self.assertClean(self.v([nrow(1), nrow(2, retest=None)]))

    def test_retest_of(self):
        orig = nrow(1, "SPIN_NO_DELTA", delta=0.0)
        good = nrow(2, "PASS_ON_RETEST", list_idx=1, code="C1", name="Game1", retest_of=1)
        self.assertClean(self.v([orig, good]))
        # 必紅：各種斷鏈
        self.assertRed(self.v([orig, dict(good, retest_of=99)]), "retest_of")                       # 不存在
        self.assertRed(self.v([orig, dict(good, retest_of="1")]), "retest_of")                      # 非整數
        self.assertRed(self.v([orig, dict(good, retest_of=2)]), "retest_of")                        # 指自己
        self.assertRed(self.v([orig, dict(good, list_idx=2, code="C2", name="Other")]), "retest_of")  # 不同款
        self.assertRed(self.v([orig, dict(good, status="PASS_ON_RETEST", retest_of=None)]), "retest_of")  # 重測類缺 retest_of
        # 🔴 乾淨 PASS 帶 retest_of 不得取代原失敗列（否則假全綠）
        self.assertRed(self.v([orig, dict(good, status="PASS")]), "retest_of")
        # 分叉：兩列重測同一原列
        third = nrow(3, "PASS_ON_RETEST", list_idx=1, code="C1", name="Game1", retest_of=1)
        self.assertRed(self.v([orig, good, third]), "retest_of")
        # 必綠：重測仍失敗（status 是失敗類）＋再重測成功的鏈
        again = nrow(3, "SPIN_NO_DELTA", list_idx=1, code="C1", name="Game1", retest_of=1, delta=0.0)
        final = nrow(4, "PASS_ON_RETEST", list_idx=1, code="C1", name="Game1", retest_of=3)
        self.assertClean(self.v([orig, again, final]))

    def test_alias_conflict(self):
        self.assertRed(self.v([nrow(1), nrow(2, betid="A1", ingame_betid="A2")]), "alias_conflict")
        self.assertRed(self.v([nrow(1), nrow(2, ingame_betid="A1", ingame_bet_id="A2")]), "alias_conflict")
        self.assertRed(self.v([nrow(1), nrow(2, round_id="R1", ingame_round_id="R2")]), "alias_conflict")
        self.assertClean(self.v([nrow(1), nrow(2, betid="A1", ingame_betid="A1", round_id="R1", ingame_round_id="R1")]))
        self.assertClean(self.v([nrow(1), nrow(2, betid="A1", bo_betid="B9")]))     # bo_betid 是另一個語義，不算別名衝突

    def test_debit_fields_tristate_and_break_even_pass(self):
        # 必綠：保本局（win==bet、淨 delta 0）帶完整扣款觀測欄，是零錯零警告的乾淨 PASS
        be = nrow(2, delta=0.0, win=10.0, before_bal=990.0, immediate_bal=980.0, after_bal=990.0,
                  bet_debited=True, win_equals_bet=True)
        ok = self.v([nrow(1, before_bal=1000.0, after_bal=990.0), be])
        self.assertClean(ok)
        self.assertEqual(ok["warning_count"], 0, ok["checks"])
        self.assertEqual(rc.classify_status("PASS"), rc.CLEAN_PASS)
        # 必紅：三態欄放字串／數字（會被當成「有值」靜默通過）→ null_vs_zero
        self.assertRed(self.v([nrow(1), nrow(2, bet_debited="true")]), "null_vs_zero")
        self.assertRed(self.v([nrow(1), nrow(2, bet_debited=1)]), "null_vs_zero")
        self.assertRed(self.v([nrow(1), nrow(2, win_equals_bet="yes")]), "null_vs_zero")
        self.assertRed(self.v([nrow(1), nrow(2, immediate_bal="980")]), "null_vs_zero")
        # 必綠：true／false／null 都不報
        for val in (True, False, None):
            self.assertClean(self.v([nrow(1), nrow(2, bet_debited=val, bet_record_seen=True, win_equals_bet=False, immediate_bal=980.0)]))
        self.assertClean(self.v([nrow(1), nrow(2)]))
        # 三態欄缺席本身不由 null_vs_zero 報（證據欄缺席由 bet_evidence 擋）；沒有 run-meta ＝ 致命，不降級
        nov = self.v([nrow(1, win_equals_bet=ABSENT, immediate_bal=ABSENT), nrow(2, win_equals_bet=ABSENT, immediate_bal=ABSENT)])
        self.assertEqual(self.errs(nov, "null_vs_zero"), 0)
        self.assertEqual(self.v([nrow(1, bet_debited=ABSENT, bet_record_seen=ABSENT)], meta=None)["rc"], 2)

    def test_bet_record_seen_and_est_win_types(self):
        # 必紅：新三態欄放字串／數字；est_win 放字串／布林
        self.assertRed(self.v([nrow(1), nrow(2, bet_record_seen="true")]), "null_vs_zero")
        self.assertRed(self.v([nrow(1), nrow(2, bet_record_seen=1)]), "null_vs_zero")
        self.assertRed(self.v([nrow(1), nrow(2, est_win="5")]), "null_vs_zero")
        self.assertRed(self.v([nrow(1), nrow(2, est_win=True)]), "null_vs_zero")
        # 必綠：三態與 null／缺欄；est_win 0 合法（推估輸局）
        for val in (True, False, None):
            self.assertClean(self.v([nrow(1), nrow(2, bet_debited=True, bet_record_seen=val)]))
        self.assertClean(self.v([nrow(1), nrow(2, win=None, est_win=0.0), nrow(3, win=None, est_win=12.5)]))
        # est_win 缺席本身合法（null_vs_zero 不報）；bet_record_seen 缺欄由 bet_evidence 擋（見 test_bet_evidence_rule），不再有「legacy 缺欄不報」
        ok = self.v([nrow(1, est_win=ABSENT), nrow(2, est_win=ABSENT)])
        self.assertEqual(self.errs(ok, "null_vs_zero"), 0)
        # 同樣的缺欄資料沒有 run-meta ＝ 致命，不降級
        self.assertEqual(self.v([nrow(1, bet_record_seen=ABSENT, est_win=ABSENT)], meta=None)["rc"], 2)

    # ---- D1 機械防線：bet_evidence／win_consistency（每條必紅必綠；錯誤計入 rc）----
    def test_bet_evidence_rule(self):
        # 必紅：通過類、兩欄都存在、沒有任一為 true
        for a, b in ((False, False), (False, None), (None, False), (None, None)):
            res = self.v([nrow(1, bet_debited=True, bet_record_seen=None), nrow(2, bet_debited=a, bet_record_seen=b)])
            self.assertRed(res, "bet_evidence")
            self.assertEqual(self.errs(res, "bet_evidence"), 1, (a, b))
        # 附條件通過類同樣適用
        self.assertRed(self.v([nrow(1), nrow(2, "PASS_WITH_ANOMALY", bet_debited=False, bet_record_seen=False)]), "bet_evidence")
        # 必綠：任一為 true；非通過類不受此規則管
        for a, b in ((True, None), (None, True), (True, False), (False, True), (True, True)):
            self.assertClean(self.v([nrow(1), nrow(2, bet_debited=a, bet_record_seen=b)]))
        # 通過類列缺欄＝錯誤（兩欄必填，值可為 null）
        for kw in (dict(bet_debited=None, bet_record_seen=ABSENT),      # PASS＋只寫 bet_debited:null
                   dict(bet_debited=ABSENT, bet_record_seen=None),
                   dict(bet_debited=ABSENT, bet_record_seen=ABSENT),    # 兩欄皆缺
                   dict(bet_debited=True, bet_record_seen=ABSENT),      # 一 true 一缺欄也紅
                   dict(bet_debited=ABSENT, bet_record_seen=True)):
            res = self.v([nrow(1), nrow(2, **kw)])
            self.assertRed(res, "bet_evidence")
            self.assertEqual(self.errs(res, "bet_evidence"), 1, kw)
        self.assertRed(self.v([nrow(1), nrow(2, "PASS_WITH_ANOMALY", bet_debited=ABSENT, bet_record_seen=ABSENT)]), "bet_evidence")
        # 必綠：非通過類缺欄不受管
        self.assertClean(self.v([nrow(1), nrow(2, "LOAD_FAIL", delta=None, before_bal=None, after_bal=None, bet=None, win=None)]))
        # 沒有 run-meta（舊資料）＝ 致命 rc 2，不再有「legacy 兩欄皆缺不報」
        self.assertEqual(self.v([nrow(1, bet_debited=ABSENT, bet_record_seen=ABSENT)], meta=None)["rc"], 2)
        ok = self.v([nrow(1), nrow(2, "BET_UNCONFIRMED", bet_debited=None, bet_record_seen=None)])
        self.assertEqual(self.errs(ok, "bet_evidence"), 0)
        # 缺欄不再被略過：兩欄皆缺的通過類列每列都被評估、都算錯誤（原 legacy 的 evaluated=0／skipped=2 已不存在）
        shape = self.v([nrow(1, bet_debited=ABSENT, bet_record_seen=ABSENT),
                        nrow(2, bet_debited=ABSENT, bet_record_seen=ABSENT)])
        self.assertEqual(shape["checks"]["bet_evidence"]["evaluated"], 2)
        self.assertEqual(shape["checks"]["bet_evidence"]["skipped"], 0)
        self.assertEqual(shape["checks"]["bet_evidence"]["errors"], 2)
        # 沒有下注證據的壞資料沒有 run-meta ＝ 致命（不是只提醒）
        lg = self.v([nrow(1), nrow(2, bet_debited=False, bet_record_seen=False)], meta=None)
        self.assertEqual(lg["rc"], 2)
        self.assertIsNone(lg["profile"])

    def test_win_consistency_rule(self):
        # 必紅：win_equals_bet 與觀測值矛盾（兩個方向）
        self.assertRed(self.v([nrow(1), nrow(2, win=10.0, win_equals_bet=False)]), "win_consistency")
        self.assertRed(self.v([nrow(1), nrow(2, win=0.0, win_equals_bet=True)]), "win_consistency")
        # 必紅：win 為 null 卻有 win_equals_bet 布林
        self.assertRed(self.v([nrow(1), nrow(2, win=None, win_equals_bet=False)]), "win_consistency")
        self.assertRed(self.v([nrow(1), nrow(2, win=None, win_equals_bet=True)]), "win_consistency")
        # 必紅：win 與 est_win 同時非 null（含 0）
        self.assertRed(self.v([nrow(1), nrow(2, win=5.0, est_win=5.0)]), "win_consistency")
        self.assertRed(self.v([nrow(1), nrow(2, win=0.0, est_win=0.0)]), "win_consistency")
        # 必綠：一致；容差 0.01；win null＋win_equals_bet null＋est_win；缺欄
        self.assertClean(self.v([nrow(1), nrow(2, win=10.0, win_equals_bet=True)]))
        self.assertClean(self.v([nrow(1), nrow(2, win=10.005, win_equals_bet=True)]))
        self.assertClean(self.v([nrow(1), nrow(2, win=3.0, win_equals_bet=False)]))
        self.assertClean(self.v([nrow(1), nrow(2, win=None, win_equals_bet=None, est_win=2.0)]))
        self.assertClean(self.v([nrow(1), nrow(2, win=5.0, est_win=None)]))
        self.assertClean(self.v([nrow(1), nrow(2)]))
        # 型別錯（字串）由 null_vs_zero 報，不在這裡重複報
        self.assertEqual(self.errs(self.v([nrow(1), nrow(2, win_equals_bet="yes")]), "win_consistency"), 0)
        # 同樣的矛盾資料沒有 run-meta ＝ 致命（不是「只提醒」）
        lg = self.v([nrow(1), nrow(2, win=5.0, est_win=5.0)], meta=None)
        self.assertEqual(lg["rc"], 2)

    def test_new_rules_report_through_generator(self):
        # 合成 run：new profile＋清單＋PASS＋兩欄皆 false → all_green=false；一 true 一 null → 可全綠
        bad = self.mk([nrow(1, bet_debited=True, bet_record_seen=None),
                       nrow(2, bet_debited=False, bet_record_seen=False)], glist=gl(2))
        good = self.mk([nrow(1, bet_debited=True, bet_record_seen=None),
                        nrow(2, bet_debited=None, bet_record_seen=True)], glist=gl(2))
        for variant in ("simple", "full"):
            jb = json.loads(bad.qa(variant)[0].stdout.strip().splitlines()[-1])
            self.assertFalse(jb["all_green"], variant)
            self.assertEqual(jb["schema_errors"], 1)
            jg = json.loads(good.qa(variant)[0].stdout.strip().splitlines()[-1])
            self.assertTrue(jg["all_green"], variant)

    def test_null_vs_zero(self):
        res = self.v([nrow(1), nrow(2, bet="")])
        self.assertRed(res, "null_vs_zero")
        self.assertIn("空字串", res["checks"]["null_vs_zero"]["examples"][0]["msg"])   # 訊息要講對原因（填 null）
        self.assertRed(self.v([nrow(1), nrow(2, before_bal="")]), "null_vs_zero")
        self.assertRed(self.v([nrow(1), nrow(2, delta="-10")]), "null_vs_zero")     # 字串數字
        self.assertRed(self.v([nrow(1), nrow(2, win=True)]), "null_vs_zero")
        # D2a：fixture 的餘額須與注額算術一致（否則新增的 arith_settle 提醒會多算一個警告），故同步補 after_bal／delta
        z = self.v([nrow(1), nrow(2, bet=0.0, after_bal=980.0, delta=0.0)])
        self.assertClean(z)
        self.assertEqual(z["warning_count"], 1)                                      # 0 只警告
        self.assertEqual(self.v([nrow(1), nrow(2, before_bal=0, after_bal=-10.0)])["warning_count"], 1)
        # 必綠：delta=0／win=0 是合法值（保本、輸局），不得警告
        ok = self.v([nrow(1), nrow(2, delta=0.0, win=0.0, status="PASS_PARTIAL")])
        self.assertClean(ok)
        self.assertEqual(ok["warning_count"], 0)
        # 沒進量測步驟卻填 0 → 警告
        w = self.v([nrow(1), nrow(2, "LOAD_FAIL", delta=0, win=0, before_bal=None, after_bal=None, bet=None)])
        self.assertClean(w)
        self.assertEqual(w["warning_count"], 2)

    def test_pass_needs_measure(self):
        # 個別缺 delta＝警告（以遊戲內紀錄為閘門的型態，delta 可為 null），不擋
        one = self.v([nrow(1), nrow(2, delta=None)])
        self.assertClean(one)
        self.assertEqual(one["checks"]["pass_needs_measure"]["warnings"], 1)
        # 全 null：所有通過類列都沒有數值 delta → 錯誤，不得假通過
        allnull = [nrow(i, before_bal=None, after_bal=None, delta=None, bet=None, win=None) for i in (1, 2, 3)]
        res = self.v(allnull)
        self.assertRed(res, "pass_needs_measure")
        self.assertEqual(self.errs(res, "pass_needs_measure"), 1)
        self.assertEqual(res["checks"]["pass_needs_measure"]["warnings"], 3)
        # 全是失敗類、本來就沒有 delta：沒有通過類列可驗 → 不報錯（但標未評估）
        fails = self.v([nrow(1, "SPIN_NO_DELTA", delta=None), nrow(2, "LOAD_FAIL", delta=None, bet=None, win=None, before_bal=None, after_bal=None)])
        self.assertClean(fails)
        self.assertEqual(fails["checks"]["pass_needs_measure"]["status"], "not_evaluated")

    def test_parse_bad_truncated_empty(self):
        res = self.v([nrow(1)], raw=["{not json"])
        self.assertRed(res, "parse")
        self.assertEqual(res["bad_lines"], 1)
        self.assertTrue(any("截斷" in e["msg"] for e in res["checks"]["parse"]["examples"]))
        full = json.dumps(nrow(2))
        res = self.v([nrow(1)], raw=[full[: len(full) // 2]])
        self.assertTrue(any("截斷" in e["msg"] and e["msg"].startswith("非合法 JSON") for e in res["checks"]["parse"]["examples"]))
        self.assertEqual(res["checks"]["parse"]["errors"], 1)        # 截斷尾行只算一筆，不重複計
        self.assertEqual(res["rc"], 1)
        self.assertRed(self.v([nrow(1)], raw=["[1,2]"]), "parse")                    # 合法 JSON 但非 object
        # 🔴 空檔／全壞行：不得因為「沒有違規列」而通過
        self.assertRed(self.v([]), "parse")
        res = self.v([], raw=["oops", "oops2"])
        self.assertRed(res, "parse")
        self.assertEqual(res["rows"], 0)

    def test_examples_truncation_reported(self):
        rows = [nrow(i, "WEIRD") for i in range(1, 31)]
        res = self.v(rows)
        c = res["checks"]["status_vocab"]
        self.assertEqual(c["errors"], 30)
        self.assertEqual(len(c["examples"]), vg.MAX_EXAMPLES)
        self.assertTrue(c["examples_truncated"])
        self.assertEqual(res["error_count"], 30)
        self.assertIn("只顯示前", vg.render_text(res))
        banner = vg.banner_html(res)
        self.assertIn("30 項錯誤", banner)
        self.assertIn(f"顯示 8/30", banner)

    def test_not_evaluated_is_not_ok(self):
        res = self.v([nrow(1), nrow(2)])
        self.assertEqual(res["checks"]["retest_of"]["status"], "not_evaluated")
        self.assertEqual(res["checks"]["retest_of"]["evaluated"], 0)


class ValidatorProfile(Base):
    def test_no_meta_is_fatal_not_legacy(self):
        """原 legacy 測試改寫：沒有 run-meta ＝ 致命（rc 2），沒有降級提醒、沒有「以舊版規則檢查」。"""
        res = self.v([nrow(1), nrow(2, "整句")], meta=None)
        self.assertEqual(res["rc"], 2)
        self.assertIsNone(res["profile"])
        self.assertTrue(vg.blocks_green(res))
        self.assertIn("舊資料", res["fatal"])
        self.assertNotIn("舊版規則", vg.render_text(res))
        self.assertIn("致命", vg.banner_html(res))

    def test_same_file_only_version_2_is_checked(self):
        """原 new-vs-legacy 對照改寫：同一份資料只有 schema_version=2 會進檢查（rc 1），缺版本／v1 都是致命（rc 2）。"""
        rows = [nrow(1), nrow(2, "整句")]
        self.assertEqual(self.v(rows, meta=NEW)["rc"], 1)
        self.assertEqual(self.v(rows, meta={"x": 1})["rc"], 2)
        self.assertEqual(self.v(rows, meta={"flow_kind": "spin"})["rc"], 2)          # 有 flow_kind 沒版本：不默默當 new
        res = self.v(rows, meta={"schema_version": 1})
        self.assertEqual(res["rc"], 2)
        self.assertIsNone(res["profile"])

    def test_profile_option_is_gone(self):
        """原「強制 legacy／new」測試改寫：--profile 已移除，傳了就是 argparse 拒絕；預設呼叫對 v2 乾淨資料 rc 0。"""
        d = self.mk([nrow(1), nrow(2)], meta=NEW)
        for val in ("legacy", "new", "auto"):
            p = d.run([VALIDATOR, d.rd, "--profile", val])
            self.assertNotEqual(p.returncode, 0)
            self.assertIn("unrecognized arguments", p.stderr)
        self.assertEqual(d.run([VALIDATOR, d.rd]).returncode, 0)
        with self.assertRaises(TypeError):
            vg.validate(d.rd, "legacy")

    def test_broken_meta_is_fatal_not_legacy(self):
        for meta in ("{broken", "[1]", {"schema_version": "2"}, {"schema_version": 0}, {"schema_version": True},
                     {"schema_version": None}, {"schema_version": 2.0}, {"schema_version": 3}):
            res = self.v([nrow(1)], meta=meta)
            self.assertEqual(res["rc"], 2, repr(meta))
            self.assertTrue(res["fatal"])
        # 原「較高版本→new＋注意」改寫：只認整數 2，3 也是致命（沒有「大於等於 2 就當新格式」）
        res3 = self.v([nrow(1)], meta={"schema_version": 3})
        self.assertEqual(res3["rc"], 2)
        self.assertIsNone(res3["profile"])

    def test_missing_files_fatal(self):
        d = self.mk(meta=NEW, games_text=False)
        self.assertEqual(vg.validate(d.rd)["rc"], 2)
        self.assertEqual(vg.validate(os.path.join(d.rd, "nope"))["rc"], 2)
        p = d.run([VALIDATOR, d.rd])
        self.assertEqual(p.returncode, 2)

    def test_cli_rc_and_json_line(self):
        d = self.mk([nrow(1), nrow(2, "整句")])
        p = d.run([VALIDATOR, d.rd])
        self.assertEqual(p.returncode, 1)
        j = json.loads(p.stdout.splitlines()[0])
        self.assertEqual(j["error_count"], 1)
        self.assertIn("status_vocab", p.stdout)

    def test_safe_validate_exception_is_red(self):
        res = vg.safe_validate(None)
        self.assertEqual(res["rc"], 2)
        self.assertIn("驗證器例外", res["fatal"])
        self.assertTrue(vg.blocks_green(res))
        self.assertIn("致命", vg.banner_html(res))


class RetestEffective(unittest.TestCase):
    def test_no_retest_of_is_noop(self):
        rows = [nrow(i, list_idx=1, round=i) for i in range(1, 11)]           # 一輪一行：同款 10 列
        kept, info = rc.effective_rows(rows)
        self.assertEqual(len(kept), 10)
        self.assertEqual(info, {"superseded": 0, "broken": 0})
        same_name = [nrow(1, name="Same", code="X", list_idx=None), nrow(2, name="Same", code="X", list_idx=None)]
        self.assertEqual(len(rc.effective_rows(same_name)[0]), 2)              # 同名同代碼也不去重

    def test_chain_keeps_last_only(self):
        a = nrow(1, "SPIN_NO_DELTA", delta=0.0)
        b = nrow(2, "SPIN_NO_DELTA", delta=0.0, retest_of=1)
        c = nrow(3, "PASS_ON_RETEST", retest_of=2)
        for k in ("list_idx", "code", "name"):
            b[k] = a[k]
            c[k] = a[k]
        kept, info = rc.effective_rows([a, b, c, nrow(4)])
        self.assertEqual([g["idx"] for g in kept], [3, 4])
        self.assertEqual(info["superseded"], 2)

    def test_broken_links_drop_nothing(self):
        a = nrow(1, "SPIN_NO_DELTA", delta=0.0)
        same = {"list_idx": 1, "code": "C1", "name": "Game1"}
        cases = {
            "missing": [a, dict(nrow(2, "PASS_ON_RETEST", retest_of=77), **same)],
            "clean_pass": [a, dict(nrow(2, "PASS", retest_of=1), **same)],
            "other_game": [a, nrow(2, "PASS_ON_RETEST", retest_of=1)],
            "self": [a, dict(nrow(2, "PASS_ON_RETEST", retest_of=2), **same)],
            "forward": [dict(a, retest_of=2), dict(nrow(2, "PASS_ON_RETEST"), **same)],
            "fork": [a, dict(nrow(2, "PASS_ON_RETEST", retest_of=1), **same), dict(nrow(3, "PASS_ON_RETEST", retest_of=1), **same)],
            "dup_idx": [a, dict(a, idx=1), dict(nrow(3, "PASS_ON_RETEST", retest_of=1), **same)],
        }
        for name, rows in cases.items():
            kept, info = rc.effective_rows(rows)
            self.assertEqual(len(kept), len(rows), name)
            self.assertGreaterEqual(info["broken"], 1, name)

    def test_same_game_and_groups(self):
        self.assertIsNone(rc.same_game({"list_idx": 1}, {"code": "x"}))        # 不可比≠相等
        self.assertTrue(rc.same_game({"name": "Ａ B"}, {"name": "a b"}))
        self.assertTrue(rc.same_game({"list_idx": 1, "code": "x"}, {"list_idx": 2, "code": "x"}))   # 同 code 不同 list_idx＝同款（聚合形狀）
        self.assertFalse(rc.same_game({"list_idx": 1, "code": "x", "name": "N"}, {"list_idx": 1, "code": "y", "name": "N"}))  # code 不同即不同款
        self.assertFalse(rc.same_game({"list_idx": 1}, {"list_idx": 2}))      # 都沒 code 才看 list_idx
        # union-find：缺 code 的列依 list_idx 併進有 code 的款；不可比的列各自一款
        rows = [{"code": "x", "list_idx": 1}, {"code": "x", "list_idx": 2}, {"list_idx": 2}, {"code": "y", "list_idx": 3}, {}]
        self.assertEqual(rc.game_groups(rows), [[0, 1], [2], [3], [4]])   # 第 3 列 list_idx=2 與第 1 列（list_idx=1）衝突 → 不是候選，不併
        self.assertEqual(rc.game_groups([]), [])

    def test_bridge_samples_all_rounds(self):
        for rows in ([{"name": "X"}, {"name": "X", "code": "1"}, {"name": "X", "code": "2"}],
                     [{"list_idx": 1}, {"list_idx": 1, "code": "1"}, {"list_idx": 1, "code": "2"}],
                     [{"list_idx": 5, "name": "Y"}, {"list_idx": 6, "name": "Y"}, {"name": "Y"}]):
            groups, amb = rc.game_groups_ex(rows)
            self.assertEqual(groups, [[0], [1], [2]], rows)
            self.assertTrue(amb, rows)

    def test_list_idx_unit_is_placed_as_a_whole(self):
        # A、B 同 list_idx=5：整群看，B 與 code1 的列衝突 → 只剩 code2 一個候選 → 整群併入；逐列看 A 會有 2 個候選而歧義
        rows = [{"list_idx": 5, "name": "X"}, {"list_idx": 5, "name": "Y"}, {"code": "1", "name": "X"},
                {"code": "2", "list_idx": 5, "name": "X"}]
        self.assertEqual(rc.game_groups_ex(rows), ([[0, 1, 3], [2]], []))

    def test_exhaustive_grouping_invariants(self):
        """窮舉 code∈{無,1,2}、list_idx∈{無,5,6}、name∈{X,Y} 的所有 3 列與 4 列組合（含重複）。"""
        bad = grouping_violations(rc.game_groups_ex, (3, 4))
        self.assertEqual({k: len(v) for k, v in bad.items()}, {}, {k: v[:3] for k, v in bad.items()})

    def test_no_code_row_is_not_a_bridge(self):
        for key in ({"name": "X"}, {"list_idx": 1}):
            bridge = dict(key)
            rows = [bridge, dict(key, code="1"), dict(key, code="2")]
            groups, amb = rc.game_groups_ex(rows)
            self.assertEqual(groups, [[0], [1], [2]], key)                 # 不同 code 絕不被橋併起來
            self.assertEqual(amb, [0], key)
            # 必綠：只有 1 個候選 code 群 → 併入、無歧義
            groups, amb = rc.game_groups_ex(rows[:2] + [dict(key)])
            groups, amb = rc.game_groups_ex([dict(key, code="1"), dict(key)])
            self.assertEqual((groups, amb), ([[0, 1]], []), key)

    def test_code_whitespace_normalized(self):
        self.assertEqual(rc.game_groups([{"code": " K1 "}, {"code": "K1"}, {"code": "K2"}]), [[0, 1], [2]])

    def test_name_only_merging(self):
        self.assertEqual(rc.game_groups([{"name": "A b"}, {"name": "ａB"}, {"name": "Z"}]), [[0, 1], [2]])   # 必綠：正規化後同名才併
        self.assertEqual(rc.game_groups([{"name": "A"}, {"name": "B"}]), [[0], [1]])                           # 必紅對照：不同名不併
        self.assertEqual(rc.game_groups([{"name": "A", "list_idx": 1}, {"name": "A", "list_idx": 2}]), [[0], [1]])  # 都有 list_idx 就以它為準
        self.assertEqual(rc.game_groups([{"name": "A", "code": "1"}, {"name": "A", "code": "2"}]), [[0], [1]])



class AliasNormalize(unittest.TestCase):
    def test_new_aliases(self):
        rows = rc.normalize_games([{"ingame_betid": "A1"}, {"ingame_bet_id": "A2"}, {"ingame_round_id": "R1"},
                                   {"betid": "keep", "ingame_betid": "other"}])
        self.assertEqual(rows[0]["betid"], "A1")
        self.assertEqual(rows[1]["betid"], "A2")
        self.assertEqual(rows[2]["round_id"], "R1")
        self.assertEqual(rows[3]["betid"], "keep")                                # 不覆蓋既有值

    def test_no_bo_betid_backfill(self):
        r = rc.normalize_games([{"bo_betid": "B1"}, {"bo_betids": ["B2", "B3"]}])
        self.assertIsNone(r[0].get("betid"))
        self.assertIsNone(r[1].get("betid"))
        self.assertEqual(rc.betid_str(r[0]), "B1")                                # 顯示仍 bo 優先
        self.assertEqual(rc.betid_str(r[1]), "B2, B3")
        self.assertEqual(rc.betid_str({"bo_betid": "B", "betid": "G"}), "B")
        self.assertEqual(rc.betid_str({"betid": "G"}), "G")
        self.assertEqual(rc.betid_origin({"bo_betid": "B", "betid": "G"}), "bo")
        self.assertEqual(rc.betid_origin(rc.normalize_games([{"ingame_betid": "G"}])[0]), "ingame")

    def test_round_not_aliased_to_round_id(self):
        r = rc.normalize_games([{"round": 3}, {"round_no": 4}, {"lobby_idx": 5}])
        for g in r:
            self.assertIsNone(g.get("round_id"))
            self.assertIsNone(g.get("list_idx"))


class CodeOf(unittest.TestCase):
    def gl(self, *entries):
        return {e["idx"]: e for e in entries}

    def test_list_idx_priority_over_idx(self):
        gl = self.gl({"idx": 5, "name": "Five", "code": "K5"}, {"idx": 2, "name": "Two", "code": "K2"})
        g = {"idx": 2, "list_idx": 5, "name": "Five"}
        self.assertEqual(genqa.code_of(g, gl), "K5")                              # 必綠
        g_legacy = {"idx": 2, "name": "Two"}
        self.assertEqual(genqa.code_of(g_legacy, gl), "K2")                       # 無 list_idx 才用 idx
        g_missing = {"idx": 2, "list_idx": 99, "name": "Two"}
        self.assertEqual(genqa.code_of(g_missing, gl), "")                        # list_idx 查不到不退回 idx

    def test_name_guard_red_and_green(self):
        gl = self.gl({"idx": 1, "name": "Alpha", "code": "K1"})
        rej = {}
        self.assertEqual(genqa.code_of({"idx": 9, "list_idx": 1, "name": "Beta"}, gl, rej), "")   # 必紅：名稱不符
        self.assertEqual(rej, {9: ("Alpha", "Beta")})
        rej2 = {}
        self.assertEqual(genqa.code_of({"idx": 9, "list_idx": 1, "name": " ＡＬＰＨＡ "}, gl, rej2), "K1")  # 必綠：全半形／空白
        self.assertEqual(rej2, {})
        self.assertEqual(genqa.code_of({"idx": 9, "list_idx": 1, "name": "alpha"}, gl), "K1")      # 大小寫

    def test_own_code_wins_and_missing_name_adopts(self):
        gl = self.gl({"idx": 1, "name": "Alpha", "code": "K1"}, {"idx": 2, "code": "K2"})
        self.assertEqual(genqa.code_of({"idx": 1, "code": 77, "name": "Zzz"}, gl), "77")
        self.assertEqual(genqa.code_of({"idx": 2, "list_idx": 2, "name": "Whatever"}, gl), "K2")   # 清單無名＝無從比對
        self.assertEqual(genqa.code_of({"idx": 1, "list_idx": 1}, gl), "K1")                       # 列無名

    def test_lobby_idx_not_alias_and_str_keys(self):
        gl = self.gl({"idx": 4, "name": "Four", "code": "K4"})
        self.assertEqual(genqa.code_of({"idx": 8, "lobby_idx": 4, "name": "Four"}, gl), "")
        self.assertEqual(genqa.code_of({"idx": 8, "list_idx": 4, "name": "Four"}, {rc.lkey("4"): gl[4]}), "K4")
        self.assertEqual(genqa.code_of({"idx": 8, "list_idx": "4", "name": "Four"}, gl), "K4")    # 純數字字串容忍（驗證器另報錯）

    def test_execution_order_1_2_5_3_4_codes_not_shifted(self):
        gl = {"games": [{"idx": i, "name": f"G{i}", "code": f"K{i}"} for i in range(1, 6)]}
        order = [1, 2, 5, 3, 4]                                                    # 補跑造成的執行順序
        rows = [{"idx": n, "list_idx": li, "name": f"G{li}", "rounds": 1, "status": "PASS", "before_bal": 1000 - 10 * n,
                 "after_bal": 990 - 10 * n, "delta": -10.0, "bet": 10.0, "win": 0.0,
                 "spin_time": f"2026-01-01 00:00:{n:02d}"} for n, li in enumerate(order, 1)]
        d = D(rows, NEW, glist=gl)
        try:
            p, html = d.qa("full")
            self.assertEqual(p.returncode, 0, p.stderr)
            j = json.loads(p.stdout.strip().splitlines()[-1])
            self.assertEqual(j["code_rejected"], 0)
            self.assertEqual(j["chain_breaks"], 0)
            cells = re.findall(r'<td class="num">(\d+)</td><td class="num">(K\d)</td>', html)
            self.assertEqual(cells, [(str(n), f"K{li}") for n, li in enumerate(order, 1)])
            # 必紅對照：拿掉 list_idx（舊寫法）時 idx 5 會查到清單第 5 款，名稱守門擋下錯位
            for r in rows:
                del r["list_idx"]
            d2 = D(rows, None, glist=gl)
            try:
                p2, _ = d2.qa("simple")
                self.assertGreater(json.loads(p2.stdout.strip().splitlines()[-1])["code_rejected"], 0)
            finally:
                d2.close()
        finally:
            d.close()


class GeneratorIntegration(Base):
    def test_new_errors_turn_report_red_and_not_green(self):
        d = self.mk([nrow(1), nrow(2, "整句")])
        # 對照：只改 status 為合法值，其餘相同 → 全綠
        clean = self.mk([nrow(1), nrow(2)], glist=gl(2))
        for variant in ("simple", "full"):
            p, html = clean.qa(variant)
            j = json.loads(p.stdout.strip().splitlines()[-1])
            self.assertTrue(j["all_green"], variant)
            self.assertEqual(j["schema_errors"], 0)
            p, html = d.qa(variant)
            j = json.loads(p.stdout.strip().splitlines()[-1])
            self.assertFalse(j["all_green"])
            self.assertEqual(j["schema_profile"], "new")
            self.assertIn("1 項錯誤（不算全綠）", html)

    def test_schema_only_error_blocks_green(self):
        # status 全是 PASS（舊邏輯全綠），僅 idx 重複 → 驗證器紅 → 不得全綠
        d = self.mk([nrow(1), nrow(1, list_idx=2, code="C2", name="Game2")])
        for variant in ("simple", "full"):
            j = json.loads(d.qa(variant)[0].stdout.strip().splitlines()[-1])
            self.assertFalse(j["all_green"], variant)
            self.assertEqual(j["schema_errors"], 1)
        p, md = d.art()
        ja = json.loads(p.stdout.strip().splitlines()[-1])
        self.assertFalse(ja["all_green"])
        self.assertIn("格式驗證：1 項錯誤", md)
        self.assertIn("全綠：否", md)

    def test_artifacts_green_when_clean_new(self):
        d = self.mk([nrow(1), nrow(2)], glist=gl(2))
        p, md = d.art()
        ja = json.loads(p.stdout.strip().splitlines()[-1])
        self.assertTrue(ja["all_green"])
        self.assertEqual(ja["schema_profile"], "new")
        self.assertIn("全綠：是", md)
        self.assertNotIn("以舊版規則檢查", md)

    def test_no_run_meta_is_red_on_all_three_generators(self):
        """原 legacy 灰色提醒測試改寫：無 run-meta ＝ 三支產生器都不當掉、all_green=false、頁面／摘要有致命訊息、沒有「以舊版規則檢查」。"""
        d = self.mk([nrow(1), nrow(2)], meta=None, glist=gl(2))
        for variant in ("simple", "full"):
            p, html = d.qa(variant)
            self.assertEqual(p.returncode, 0, p.stderr)
            j = json.loads(p.stdout.strip().splitlines()[-1])
            self.assertFalse(j["all_green"])
            self.assertIsNone(j["schema_profile"])
            self.assertEqual(j["schema_rc"], 2)
            self.assertIn("致命", html)
            self.assertNotIn("以舊版規則檢查", html)
        p, md = d.art()
        self.assertEqual(p.returncode, 0, p.stderr)
        self.assertIn("致命", md)
        self.assertFalse(json.loads(p.stdout.strip().splitlines()[-1])["all_green"])

    def test_fatal_meta_turns_report_red(self):
        d = self.mk([nrow(1), nrow(2)], meta="{broken")
        j = json.loads(d.qa("simple")[0].stdout.strip().splitlines()[-1])
        self.assertFalse(j["all_green"])
        self.assertEqual(j["schema_rc"], 2)
        self.assertIn("致命", d.qa("simple")[1])

    def test_retest_replaces_original_in_stats_but_not_chain(self):
        a = nrow(1, "SPIN_NO_DELTA", delta=0.0, after_bal=990.0)
        a["before_bal"] = 990.0
        b = nrow(2, "PASS_ON_RETEST", list_idx=1, code="C1", name="Game1", retest_of=1, before_bal=990.0, after_bal=980.0)
        d = self.mk([a, b])
        j = json.loads(d.qa("simple")[0].stdout.strip().splitlines()[-1])
        self.assertEqual(j["fail"], 0)                                           # 原列被取代，不計非通過
        self.assertEqual(j["conditional_pass"], 1)
        self.assertEqual(j["superseded_rows"], 1)
        self.assertEqual(j["total"], 2)                                          # 列數仍是全部
        self.assertFalse(j["all_green"])                                         # 附條件通過仍非全綠
        ja = json.loads(d.art()[0].stdout.strip().splitlines()[-1])
        self.assertEqual(ja["fail"], 0)
        self.assertEqual(ja["superseded_rows"], 1)
        # 必紅對照：沒有 retest_of（不能靠同名推斷）→ 失敗列照計
        b2 = dict(b)
        del b2["retest_of"]
        b2["status"] = "PASS"
        j2 = json.loads(self.mk([a, b2], glist=gl(1)).qa("simple")[0].stdout.strip().splitlines()[-1])
        self.assertEqual(j2["superseded_rows"], 0)                               # 沒有 retest_of：不算取代
        self.assertEqual((j2["fail"], j2["pass"]), (0, 1))                       # 款以最後一行（PASS）為準
        self.assertFalse(j2["all_green"])                                        # all_green 仍逐列判，失敗列還在

    def test_retest_clean_pass_cannot_launder_failure(self):
        a = nrow(1, "SPIN_NO_DELTA", delta=0.0)
        b = nrow(2, "PASS", list_idx=1, code="C1", name="Game1", retest_of=1)
        j = json.loads(self.mk([a, b]).qa("simple")[0].stdout.strip().splitlines()[-1])
        self.assertEqual(j["superseded_rows"], 0)                                # 斷鏈不採用取代
        self.assertFalse(j["all_green"])                                         # 逐列判＋格式驗證錯誤，兩道都擋
        self.assertGreaterEqual(j["schema_errors"], 1)

    def test_code_reject_flag_visible_in_report(self):
        gl = {"games": [{"idx": 1, "name": "Alpha", "code": "K1"}]}
        r = nrow(1, name="Beta")
        del r["code"]
        d = self.mk([r], glist=gl)
        p, html = d.qa("simple")
        j = json.loads(p.stdout.strip().splitlines()[-1])
        self.assertEqual(j["code_rejected"], 1)
        self.assertIn("遊戲名稱不符未採用", html)
        self.assertNotIn('<td class="n">K1</td>', html)      # 代碼欄留空（代碼比對的提醒會印清單的值，不算採用）
        # 必綠：名稱一致 → 採用、無警示
        r2 = nrow(1, name="Alpha")
        del r2["code"]
        p, html = self.mk([r2], glist=gl).qa("simple")
        self.assertIn('<td class="n">K1</td>', html)
        self.assertNotIn("遊戲名稱不符未採用", html)

    def test_detail_only_all_green_follows_validator(self):
        bad = self.mk([nrow(1), nrow(1, list_idx=2, code="C2", name="Game2")])            # 僅 idx 重複
        p, html = bad.detail()
        j = json.loads(p.stdout.strip().splitlines()[-1])
        self.assertFalse(j["all_green"])
        self.assertEqual(j["schema_errors"], 1)
        self.assertIn("1 項錯誤（不算全綠）", html)
        ok = self.mk([nrow(1), nrow(2)], glist=gl(2))
        self.assertTrue(json.loads(ok.detail()[0].stdout.strip().splitlines()[-1])["all_green"])
        leg = self.mk([nrow(1), nrow(2)], meta=None)                                      # 無 run-meta＝致命、紅（原 legacy 全綠已移除）
        p, html = leg.detail()
        self.assertEqual(p.returncode, 0, p.stderr)
        self.assertFalse(json.loads(p.stdout.strip().splitlines()[-1])["all_green"])
        self.assertIn("致命", html)
        self.assertNotIn("以舊版規則檢查", html)

    def test_detail_only_stats_use_effective_rows(self):
        a = nrow(1, "SPIN_NO_DELTA", delta=0.0)
        b = nrow(2, "PASS_ON_RETEST", list_idx=1, code="C1", name="Game1", retest_of=1)
        p, html = self.mk([a, b]).detail()
        j = json.loads(p.stdout.strip().splitlines()[-1])
        self.assertEqual((j["fail"], j["conditional_pass"], j["superseded_rows"], j["rows"]), (0, 1, 1, 2))
        self.assertIn("1 列被重測取代", html)
        p, html = self.mk([a, dict(b, retest_of=None)], glist=gl(1)).detail()      # 對照：無 retest_of 不取代（但最後一行為準）
        j = json.loads(p.stdout.strip().splitlines()[-1])
        self.assertEqual((j["superseded_rows"], j["games"], j["all_green"]), (0, 1, False))

    def test_full_variant_denominator_uses_effective_rows(self):
        a = nrow(1, "SPIN_NO_DELTA", delta=0.0, after_bal=990.0)
        a["before_bal"] = 990.0
        b = nrow(2, "PASS", list_idx=1, code="C1", name="Game1", retest_of=1)   # 乾淨 PASS 不得取代（對照）
        c = nrow(3, list_idx=3)
        d = nrow(4, "PASS_ON_RETEST", list_idx=1, code="C1", name="Game1", retest_of=1, before_bal=990.0, after_bal=980.0)
        run = self.mk([a, c, d])
        for variant in ("full", "simple"):
            p, html = run.qa(variant)
            j = json.loads(p.stdout.strip().splitlines()[-1])
            self.assertEqual((j["total"], j["effective_total"], j["pass"]), (3, 2, 1), variant)
            self.assertIn("1/2", html, variant)                                     # 分子分母同一集合
            self.assertNotIn("1/3", html, variant)
            self.assertIn("1 列被重測取代", html, variant)
            self.assertIn("SPIN_NO_DELTA", html, variant)                           # 明細仍列全部列
        # 無重測時分母＝全部列、不出現註記
        p, html = self.mk([nrow(1), nrow(2)]).qa("full")
        self.assertIn("2/2", html)
        self.assertNotIn("被重測取代", html)

    def test_detail_only_betid_uses_betid_str(self):
        rows = [nrow(1, bo_betid="B<1>", betid="GAMEID"), nrow(2, betid="G2"),
                nrow(3, bo_betids=["B3", "B4"])]
        p, html = self.mk(rows).detail()
        self.assertEqual(p.returncode, 0, p.stderr)
        self.assertIn('<td class="bid">B&lt;1&gt;</td>', html)                   # bo 優先、逐元素跳脫
        self.assertNotIn("GAMEID", html)
        self.assertIn('<td class="bid">G2</td>', html)
        self.assertIn('<td class="bid">B3<br>B4</td>', html)                     # <br> 本身不被跳脫


def _runner_status_block():
    txt = open(RUNNER_MD, encoding="utf-8").read()
    m = re.search(r"<!-- status-list:begin -->(.*?)<!-- status-list:end -->", txt, re.S)
    return m.group(1) if m else None


def _runner_examples():
    txt = open(RUNNER_MD, encoding="utf-8").read()
    sec = txt[txt.index("## games.jsonl 每行格式"):]
    return [json.loads(b) for b in re.findall(r"```json\n(.*?)\n```", sec, re.S)]


class DocDrift(Base):
    def test_runner_status_list_equals_report_common(self):
        blk = _runner_status_block()
        self.assertIsNotNone(blk, "runner 文件缺 status-list 區塊")
        doc = set(re.findall(r"`([A-Z_]+)`", blk))
        code = set(rc.CLEAN_PASS_STATUSES | rc.CONDITIONAL_PASS_STATUSES | rc.FAIL_STATUSES)
        self.assertEqual(doc, code)
        lines = {ln.split("：")[0].lstrip("- "): set(re.findall(r"`([A-Z_]+)`", ln)) for ln in blk.strip().splitlines()}
        self.assertEqual(lines["乾淨通過"], set(rc.CLEAN_PASS_STATUSES))
        self.assertEqual(lines["附條件通過"], set(rc.CONDITIONAL_PASS_STATUSES))
        self.assertEqual(lines["非通過"], set(rc.FAIL_STATUSES))
        self.assertTrue(rc.RETEST_STATUSES <= rc.CONDITIONAL_PASS_STATUSES)

    def test_runner_examples_pass_new_rules(self):
        ex = _runner_examples()
        self.assertGreaterEqual(len(ex), 2)
        res = self.v(ex, shots="materialize")
        self.assertClean(res)
        self.assertEqual(res["warning_count"], 0, res["checks"])
        # 範例列單獨每一列也要過（只含第一列）
        self.assertClean(self.v(ex[:1], shots="materialize"))
        # 必紅對照：拿掉範例的 rounds → 驗證器必須抓到（證明這個測試有鑑別力）
        broken = [dict(ex[0])] + ex[1:]
        del broken[0]["rounds"]
        self.assertRed(self.v(broken, shots="materialize"), "row_shape")

    def test_schema_doc_lists_validator_fields(self):
        txt = open(SCHEMA_MD, encoding="utf-8").read()
        m = re.search(r"<!-- fields:begin -->(.*?)<!-- fields:end -->", txt, re.S)
        self.assertIsNotNone(m)
        fields = set(re.findall(r"`([a-z_]+)`", m.group(1)))
        need = {"idx", "list_idx", "name", "status", "rounds", "round", "retest_of", "retest", "spin_time", "round_id",
                "code", "gid", *vg.NUM_FIELDS}
        for names in vg.ALIAS_GROUPS.values():
            need |= set(names)
        self.assertEqual(need - fields, set())
        for cid in vg.CHECK_IDS:
            self.assertIn(f"`{cid}`", txt, f"schema 文件缺檢查項 {cid}")
        self.assertEqual(set(vg.CHECK_IDS), set(vg.CHECK_TITLES))

    def test_docs_mention_schema_version_and_reference(self):
        skill = open(SKILL_MD, encoding="utf-8").read()
        runner = open(RUNNER_MD, encoding="utf-8").read()
        self.assertIn('"schema_version": 2', skill)
        self.assertIn(f"schema_version\": {vg.SCHEMA_VERSION}", skill)
        self.assertIn("docs/games-jsonl-schema.md", skill)
        self.assertIn("docs/games-jsonl-schema.md", runner)
        self.assertIn("retest_of", skill)
        self.assertIn("list_idx", skill)
        self.assertNotIn("全 repo 唯一真源", runner)


def jl(p):
    return json.loads(p.stdout.strip().splitlines()[-1])


def _row(c, l, n):
    r = {"name": n}
    if c:
        r["code"] = c
    if l:
        r["list_idx"] = l
    return r


EXH_TYPES = [_row(c, l, n) for c in (None, "1", "2") for l in (None, 5, 6) for n in ("X", "Y")]


def grouping_violations(fn, sizes):
    """分組不變量：(a) 同群內無任何一對 same_game 為 False；(b) code 相同必同群；(c) 輸入排列不影響結果（以列身分比較）；
    (d) 沒有 code、與 >=2 個不同 code 的列 same_game 為 True、且（連同它的 list_idx 單位）與全部列都沒有 False 的列（完全相容的橋），不得與任何有 code 的列同群；(e) 歧義列的群內不得有 code 列。
    回傳 {不變量: [違規的組合索引]}。"""
    import itertools
    bad = {}
    for k in sizes:
        for combo in itertools.combinations_with_replacement(range(len(EXH_TYPES)), k):
            rows = [EXH_TYPES[i] for i in combo]
            groups, amb = fn(rows)
            gid = {p: gi for gi, ps in enumerate(groups) for p in ps}
            errs = set()
            if any(rc.same_game(rows[i], rows[j]) is False for ps in groups for i in ps for j in ps if i < j):
                errs.add("a")
            for c in {r["code"] for r in rows if r.get("code")}:
                if len({gid[p] for p, r in enumerate(rows) if r.get("code") == c}) > 1:
                    errs.add("b")
            base = {frozenset(ps) for ps in groups}
            for perm in list(itertools.permutations(range(k)))[:24]:
                g2, a2 = fn([rows[q] for q in perm])
                if {frozenset(perm[p] for p in ps) for ps in g2} != base or {perm[p] for p in a2} != set(amb):
                    errs.add("c")
                    break
            for p, r in enumerate(rows):
                if r.get("code"):
                    continue
                codes = {rows[q]["code"] for q in range(k) if rows[q].get("code") and rc.same_game(r, rows[q]) is True}
                unit = [u for u in range(k) if not rows[u].get("code") and (u == p or (r.get("list_idx") and rows[u].get("list_idx") == r["list_idx"]))]
                clean = all(rc.same_game(rows[u], rows[q]) is not False for u in unit for q in range(k) if q != u)
                if clean and len(codes) >= 2 and any(rows[q].get("code") for q in range(k) if gid[q] == gid[p]):
                    errs.add("d")
            if any(rows[q].get("code") for p in amb for q in groups[gid[p]]):
                errs.add("e")
            for e in errs:
                bad.setdefault(e, []).append(combo)
    return bad


def prow(idx, li, rnd, status="PASS", **kw):
    """一輪一行（同款多列）。"""
    r = nrow(idx, status, list_idx=li, code=f"K{li}", name=f"G{li}", round=rnd, **kw)
    del r["rounds"]
    return r


def grow(idx, li, status="PASS", **kw):
    return nrow(idx, status, list_idx=li, code=f"K{li}", name=f"G{li}", **kw)


class PerGameAccounting(Base):
    """四支工具的「N 款」口徑一致：先套 retest_of 取代，再逐款以最後一行為準分級。"""

    def tools(self, rows, glist=None):
        d = self.mk(rows, glist=glist)
        art = jl(d.art()[0])
        qs, qf, det = jl(d.qa("simple")[0]), jl(d.qa("full")[0]), jl(d.detail()[0])
        return d, art, qs, qf, det

    def test_ten_rounds_one_game_coverage_one_of_ten(self):
        gl = {"games": [{"idx": i, "name": f"G{i}", "code": f"K{i}"} for i in range(1, 11)]}
        rows = [prow(i, 1, i) for i in range(1, 11)]
        d, art, qs, qf, det = self.tools(rows, gl)
        self.assertEqual(art["games"], 1)
        self.assertEqual((art["clean_pass"], art["conditional_pass"], art["fail"]), (1, 0, 0))
        self.assertIn("覆蓋率：1/10", d.art()[1])
        for q in (qs, qf):
            self.assertEqual((q["games_distinct"], q["games_covered"], q["pass"], q["total"], q["effective_total"]), (1, 1, 1, 10, 1))
            self.assertEqual(q["retry_rows"], 0)
        self.assertEqual((det["games"], det["pass"], det["rows"]), (1, 1, 10))
        self.assertIn("<small>/1</small>", d.qa("full")[1])
        self.assertIn("總款數 <b>1</b> · 總列數 <b>10</b>", d.detail()[1])

    def test_worst_grade_per_game(self):
        # 一款 2 輪：一輪失敗一輪通過、無重測 → 該款非通過（不得被通過列稀釋）
        a = self.tools([prow(1, 1, 1, "SPIN_NO_DELTA", delta=0.0), prow(2, 1, 2)])
        self.assertEqual((a[1]["clean_pass"], a[1]["fail"], a[1]["games"]), (0, 1, 1))
        b = self.tools([prow(1, 1, 1), prow(2, 1, 2, "PASS_PARTIAL")])
        self.assertEqual((b[1]["clean_pass"], b[1]["conditional_pass"]), (0, 1))
        c = self.tools([prow(1, 1, 1, "SPIN_NO_DELTA", delta=0.0), prow(2, 1, 2, "整句")])
        self.assertEqual((c[1]["unknown"], c[1]["fail"]), (1, 0))                         # 未知視同最差
        for t in (a, b, c):
            self.assertFalse(t[1]["all_green"])

    def test_last_row_wins_without_retest_of(self):
        def grade(rows):
            a = self.tools(rows)[1]
            return (a["games"], a["clean_pass"], a["conditional_pass"], a["fail"], a["all_green"])
        # 舊格式、無 retest_of：先 LOAD_FAIL 後 PASS → 該款通過（但 all_green 仍逐列判＝否）
        self.assertEqual(grade([grow(1, 1, "LOAD_FAIL", rounds=None, delta=None), grow(2, 1)]), (1, 1, 0, 0, False))
        # 先 PASS 後 FAIL → 非通過
        self.assertEqual(grade([grow(1, 1), grow(2, 1, "SPIN_NO_DELTA", delta=0.0)])[:4], (1, 0, 0, 1))
        # 一輪一行 10 輪，第 3 輪 FAIL → 非通過
        rows = [prow(i, 1, i, "SPIN_NO_DELTA" if i == 3 else "PASS", **({"delta": 0.0} if i == 3 else {})) for i in range(1, 11)]
        self.assertEqual(grade(rows)[:4], (1, 0, 0, 1))
        # 同 round 重複：先 FAIL 後 PASS → 該輪通過（款通過）；反過來則非通過
        self.assertEqual(grade([prow(1, 1, 1), prow(2, 1, 2, "SPIN_NO_DELTA", delta=0.0), prow(3, 1, 2)])[:4], (1, 1, 0, 0))
        self.assertEqual(grade([prow(1, 1, 1), prow(2, 1, 2), prow(3, 1, 2, "SPIN_NO_DELTA", delta=0.0)])[:4], (1, 0, 0, 1))
        # 順序不看檔案位置而看 idx：idx 大者在檔案前面也算最後
        late_first = grow(9, 1)
        early_fail = grow(2, 1, "SPIN_NO_DELTA", delta=0.0)
        self.assertEqual(grade([late_first, early_fail])[:4], (1, 1, 0, 0))

    def test_last_is_by_idx_not_file_position(self):
        late_first = dict(grow(9, 1))
        early_fail = dict(grow(2, 1, "SPIN_NO_DELTA", delta=0.0))
        self.assertEqual(rc.game_grades([late_first, early_fail]), [rc.CLEAN_PASS])      # 檔案順序倒置也以 idx 最大者為準
        self.assertEqual(rc.game_grades([early_fail, late_first]), [rc.CLEAN_PASS])
        self.assertEqual(rc.game_grades([grow(9, 1, "SPIN_NO_DELTA", delta=0.0), grow(2, 1)]), [rc.FAIL])

    def test_last_wins_but_not_green_is_explained(self):
        rows = [grow(1, 1, "LOAD_FAIL", rounds=None, delta=None), grow(2, 1)]
        d = self.mk(rows, glist=gl(1))
        p, md = d.art()
        j = jl(p)
        self.assertFalse(j["all_green"])
        self.assertEqual((j["clean_pass"], j["fail"]), (1, 0))
        self.assertIn("任一列非乾淨（含同款較早列）", md)
        self.assertIn("1 列非乾淨（同款以最後一次計為通過）", md)
        self.assertIn("同款重複執行 1 列，以最後一次為準", md)
        for variant in ("simple", "full"):
            self.assertIn("1 列非乾淨（同款以最後一次計為通過）", d.qa(variant)[1], variant)
        self.assertIn("1 列非乾淨（同款以最後一次計為通過）", d.detail()[1])
        # 必綠：全乾淨、或較早列也不是乾淨但款本身非通過 → 不出現這句
        clean = self.mk([grow(1, 1), grow(2, 2)])
        self.assertNotIn("列非乾淨（同款", clean.art()[1])
        self.assertNotIn("列非乾淨（同款", clean.qa("simple")[1])
        failing = self.mk([grow(1, 1), grow(2, 1, "SPIN_NO_DELTA", delta=0.0)])
        self.assertNotIn("列非乾淨（同款", failing.art()[1])

    def test_last_tie_and_missing_idx_boundaries(self):
        a, b = grow(5, 1), grow(5, 1, "SPIN_NO_DELTA", delta=0.0)
        self.assertEqual(rc.game_grades([a, b]), [rc.FAIL])          # 同 idx 取檔內較後者
        self.assertEqual(rc.game_grades([b, a]), [rc.CLEAN_PASS])
        noidx = dict(grow(1, 1, "SPIN_NO_DELTA", delta=0.0))
        del noidx["idx"]
        self.assertEqual(rc.game_grades([noidx, grow(2, 1)]), [rc.CLEAN_PASS])   # 缺 idx 排在有 idx 者之前（有 idx 的是最後一行）
        self.assertEqual(rc.game_grades([grow(2, 1), noidx]), [rc.CLEAN_PASS])
        # 無 round 的列與逐輪列並存：無 round 的列另取最後一行，再與各輪取最差
        mixed = [grow(1, 1, "SPIN_NO_DELTA", delta=0.0), grow(2, 1), prow(3, 1, 1), prow(4, 1, 2)]
        for r in mixed[2:]:
            r["code"] = "K1"
        self.assertEqual(rc.game_grades(mixed), [rc.CLEAN_PASS])
        mixed[3]["status"] = "SPIN_NO_DELTA"
        self.assertEqual(rc.game_grades(mixed), [rc.FAIL])

    def test_dup_note_says_last_wins(self):
        d = self.mk([grow(1, 1, "LOAD_FAIL", rounds=None, delta=None), grow(2, 1)])
        self.assertIn("以最後一次為準", d.qa("simple")[1])

    def test_full_chain_scenario_four_tools_agree(self):
        rows = [
            grow(1, 1, "LOAD_FAIL", rounds=None, delta=None, bet=None, win=None, before_bal=None, after_bal=None),
            grow(2, 2),
            prow(3, 3, 1), prow(4, 3, 2), prow(5, 3, 3),
            grow(6, 4, "SPIN_NO_DELTA", delta=0.0),
            grow(7, 1, "PASS_ON_RETEST", retest_of=1),
        ]
        d, art, qs, qf, det = self.tools(rows)
        self.assertEqual(art["rows"], 7)
        want = {"games": 4, "clean_pass": 2, "conditional_pass": 1, "fail": 1}
        self.assertEqual({k: art[k] for k in want}, want)
        for q in (qs, qf):
            self.assertEqual((q["games_distinct"], q["pass"], q["conditional_pass"], q["fail"], q["retry_rows"]), (4, 2, 1, 1, 1))
            self.assertEqual(q["superseded_rows"], 1)
        self.assertEqual((det["games"], det["pass"], det["conditional_pass"], det["fail"], det["superseded_rows"]), (4, 2, 1, 1, 1))
        self.assertIn("<small>/4</small>", d.qa("full")[1])

    def test_retry_rows_is_adopted_links_not_row_minus_distinct(self):
        # 兩列同款重複執行但沒有 retest_of：不是被採用的重測連結 → retry_rows=0
        rows = [grow(1, 1), grow(2, 1)]
        _, art, qs, qf, det = self.tools(rows)
        self.assertEqual(qs["retry_rows"], 0)
        self.assertEqual(qs["games_distinct"], 1)

    def test_games_covered_excludes_failed_games(self):
        _, art, qs, qf, det = self.tools([grow(1, 1), grow(2, 2, "SPIN_NO_DELTA", delta=0.0)])
        self.assertEqual((qs["games_distinct"], qs["games_covered"]), (2, 1))


class AggregatorShapeGrouping(Base):
    """同 code、不同／缺 list_idx 要併成一款；同款不得被拆開（以最後一行為準）。"""

    def test_same_code_different_list_idx_one_game_worst_grade(self):
        a = nrow(1, list_idx=3, code="Q1", name="Q")
        c = nrow(2, code="Q1", name="Q")
        del c["list_idx"]
        b = nrow(3, "SPIN_NO_DELTA", list_idx=9, code="Q1", name="Q", delta=0.0)   # 最後一行是失敗
        rows = [a, c, b]
        art = jl(self.mk(rows).art()[0])
        self.assertEqual((art["games"], art["clean_pass"], art["fail"]), (1, 0, 1))      # 1 款非通過
        d = self.mk(rows)
        for q in (jl(d.qa("simple")[0]), jl(d.qa("full")[0])):
            self.assertEqual((q["games_distinct"], q["pass"], q["fail"]), (1, 0, 1))
        self.assertEqual(jl(d.detail()[0])["games"], 1)
        # 對照：不同 code 才是不同款
        rows2 = [a, dict(b, code="Q2"), dict(c, code="Q3")]
        self.assertEqual(jl(self.mk(rows2).art()[0])["games"], 3)

    def test_ambiguity_visible(self):
        rows = [dict(grow(1, 5), code="K1"), dict(grow(2, 5), code="K2"), grow(3, 5)]
        del rows[2]["code"]
        d = self.mk(rows)
        res = vg.validate(d.rd)
        self.assertEqual(res["rc"], 0)
        self.assertGreaterEqual(res["checks"]["shape_mix"]["warnings"], 1)
        self.assertIn("自成一款", d.art()[1])
        self.assertIn("自成一款", d.qa("simple")[1])
        self.assertIn("自成一款", d.detail()[1])
        self.assertEqual(jl(d.art()[0])["games"], 3)

    def test_shape_mix_uses_same_grouping(self):
        a = nrow(1, list_idx=3, code="Q1", name="Q")
        b = prow(2, 9, 1)
        b["code"] = "Q1"
        b["name"] = "Q"
        self.assertRed(self.v([a, b]), "shape_mix")                                      # 不同 list_idx 但同 code → 仍判混用

    def test_dup_rows_and_retry_display(self):
        # 舊資料無 retest_of：顯示「同款重複執行」；一輪一行的合法多列不算
        d = self.mk([grow(1, 1), grow(2, 1), prow(3, 2, 1), prow(4, 2, 2)])
        j = jl(d.qa("simple")[0])
        self.assertEqual((j["dup_rows"], j["retry_rows"]), (1, 0))
        self.assertIn("同款重複執行 1 列", d.qa("simple")[1])
        r = self.mk([grow(1, 1, "LOAD_FAIL", rounds=None, delta=None), grow(2, 1, "PASS_ON_RETEST", retest_of=1)])
        j2 = jl(r.qa("simple")[0])
        self.assertEqual(j2["retry_rows"], 1)
        self.assertIn("含 1 列重試", r.qa("simple")[1])

    def test_labels_renamed(self):
        _, html = self.mk([grow(1, 1)]).qa("simple")
        self.assertIn("通過類款數", html)
        self.assertNotIn("已覆蓋款數", html)
        self.assertIn("一輪一行時，每一輪寫入前各取一次 idx", open(RUNNER_MD, encoding="utf-8").read())


class CodeOfNeverFromId(unittest.TestCase):
    def test_id_is_not_a_code_source(self):
        gl = {1: {"idx": 1, "name": "Alpha", "code": "K1"}}
        for g in (
            {"idx": 5, "id": "g005", "list_idx": 1, "name": "Beta"},       # 名稱守門拒絕
            {"idx": 5, "id": "g005", "list_idx": 99, "name": "Alpha"},      # list_idx 查無
            {"idx": 5, "id": "g005", "name": "Alpha"},                      # 無 list_idx、idx 查無
        ):
            self.assertEqual(genqa.code_of(g, gl), "", g)
        self.assertEqual(genqa.code_of({"idx": 5, "id": "g005"}, {}), "")   # 完全沒有清單也不從 id 推
        self.assertEqual(genqa.code_of({"idx": 5, "id": "g005", "list_idx": 1, "name": "Alpha"}, gl), "K1")   # 必綠

    def test_wording_aligned(self):
        for rel in (".claude/skills/qa-report/gen_qa_report.py", ".claude/skills/qa-report/report_common.py",
                    ".claude/agents/backoffice-reconciler.md", ".claude/skills/test-game-brand/reconcile_bo.py"):
            txt = open(os.path.join(ROOT, rel), encoding="utf-8").read()
            self.assertNotIn("遊戲端局號", rel + txt)
            self.assertNotIn("補進空的 betid", txt)
        doc = open(SCHEMA_MD, encoding="utf-8").read()
        self.assertIn("不是代碼來源", doc)


class NumericAndShape(Base):
    def test_nan_infinity_not_numeric(self):
        for bad in (float("nan"), float("inf"), float("-inf")):
            res = self.v([nrow(1), nrow(2, delta=bad)])
            self.assertRed(res, "null_vs_zero")
            res = self.v([nrow(1, delta=bad), nrow(2, delta=bad)])
            self.assertEqual(self.errs(res, "pass_needs_measure"), 1)                  # 全是非數值 delta → 整檔錯
            self.assertFalse(rc.num(bad))
        self.assertTrue(rc.num(1.5))
        self.assertClean(self.v([nrow(1), nrow(2, delta=-1e9)]))

    def test_passing_rounds_must_be_positive(self):
        self.assertRed(self.v([nrow(1), nrow(2, rounds=0)]), "row_shape")
        self.assertRed(self.v([nrow(1), nrow(2, rounds=None)]), "row_shape")
        self.assertRed(self.v([nrow(1), nrow(2, "PASS_PARTIAL", rounds=0)]), "row_shape")
        self.assertClean(self.v([nrow(1), nrow(2, "SPIN_NO_DELTA", rounds=0, delta=0.0), nrow(3, "LOAD_FAIL", rounds=None, delta=None)]))

    def test_retest_status_stripped(self):
        self.assertRed(self.v([nrow(1), nrow(2, " PASS_ON_RETEST ")]), "retest_of")        # 重測類缺 retest_of
        self.assertEqual(rc.classify_status(" PASS_ON_RETEST "), rc.CONDITIONAL_PASS)

    def test_retest_round_must_match(self):
        orig = prow(1, 1, 2, "SPIN_NO_DELTA", delta=0.0)
        ok = prow(2, 1, 2, "PASS_ON_RETEST", retest_of=1)
        bad = prow(2, 1, 3, "PASS_ON_RETEST", retest_of=1)
        self.assertClean(self.v([orig, ok]))
        self.assertEqual(len(rc.effective_rows([orig, ok])[0]), 1)
        self.assertRed(self.v([orig, bad]), "retest_of")
        self.assertEqual(len(rc.effective_rows([orig, bad])[0]), 2)                          # 不取代

    def test_retest_of_game_unknown_not_adopted(self):                                       # M9
        orig = {"idx": 1, "status": "LOAD_FAIL"}
        rt = {"idx": 2, "status": "PASS_ON_RETEST", "retest_of": 1, "code": "X"}
        kept, info = rc.effective_rows([orig, rt])
        self.assertEqual((len(kept), info["broken"]), (2, 1))
        self.assertIsNone(rc.same_game(orig, rt))

    def test_old_row_shape_is_error_no_skip_list(self):
        """原 legacy 跳過清單測試改寫：舊式 rounds=list 的列形在唯一格式下就是錯誤（原本 legacy 整條略過）；沒有任何檢查被略過。"""
        res = self.v([nrow(1, rounds=[1, 2]), {"idx": 2, "name": "X", "status": "PASS", "delta": -1.0}])
        self.assertEqual(res["rc"], 1)
        self.assertFalse(hasattr(vg, "LEGACY_SKIP"))
        for cid, j in res["checks"].items():
            self.assertNotIn(j["status"], ("skipped_legacy", "skipped_new"), cid)
        self.assertEqual(self.v([nrow(1, rounds=[1, 2])], meta=None)["rc"], 2)

    def test_not_evaluated_listed_in_grey_box(self):
        res = self.v([nrow(1), nrow(2)])
        ne = vg.not_evaluated(res)
        self.assertIn("retest_of", ne)
        html = vg.banner_html(res)
        self.assertIn("未評估，不等於通過", html)
        self.assertIn("retest_of", html)
        self.assertTrue(any("未評估的檢查" in x for x in vg.banner_md(res)))
        self.assertEqual(vg.not_evaluated(self.v([nrow(1), nrow(2)], meta=None)), [])        # 致命時不列（整份就是紅的）
        # 不影響全綠
        d = self.mk([nrow(1), nrow(2)], glist=gl(2))
        self.assertTrue(jl(d.qa("simple")[0])["all_green"])


class DocsMatchCode(Base):
    def test_schema_table_section_only(self):
        txt = open(SCHEMA_MD, encoding="utf-8").read()
        sec = txt[txt.index("## 驗證器"):txt.index("## 本規格自行選定")]
        rows = re.findall(r"^\| `([a-z_]+)` \|", sec, re.M)
        self.assertEqual(set(rows), set(vg.CHECK_IDS))
        self.assertEqual(len(rows), len(vg.CHECK_IDS))

    def test_runner_examples_cover_shapes(self):
        ex = _runner_examples()
        by_idx = {e["idx"]: e for e in ex}
        self.assertTrue(any("round" in e and "rounds" not in e for e in ex), "缺一輪一行範例")
        rt = [e for e in ex if e.get("retest_of") is not None]
        self.assertTrue(rt)
        for e in rt:
            self.assertEqual(rc.classify_status(by_idx[e["retest_of"]]["status"]), rc.FAIL)   # 原列是失敗狀態
        txt = open(RUNNER_MD, encoding="utf-8").read()
        self.assertIn("寫入該列時", txt)
        self.assertNotIn("每款開跑前先讀 `games.jsonl` 現有最大", txt)
        res = self.v(ex, shots="materialize")
        self.assertClean(res)
        self.assertEqual(res["warning_count"], 0, res["checks"])


if __name__ == "__main__":
    unittest.main()
