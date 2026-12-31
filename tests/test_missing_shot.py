# -*- coding: utf-8 -*-
"""缺截圖不計入通過（四種報告輸出口徑一致）與 append_batch 寫入當下的截圖檢查。

判定與驗證器同一份（report_common.resolve_shots）；status 照實保留，只是報告另列「缺截圖」。
測試圖檔一律在測試內以 bytes 產生，不放進 repo。
"""
import contextlib
import importlib.util
import io
import json
import os
import subprocess
import sys
import unittest
from unittest import mock

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from _shots import write_shot  # noqa: E402
from test_games_schema import NEW, Base, GEN_ART, GEN_DETAIL, GEN_QA, gl, nrow, rc, vg, _read  # noqa: E402
from test_batch_tools import APPEND, META2, Dir, res, run  # noqa: E402

MARK = "缺截圖，不計入通過"
COUNT_KEYS = ("missing_shot", "missing_shot_rows")


def scenario():
    """10 款：乾淨通過 1、附條件 2、缺截圖 4、非通過 2、未知 1；缺截圖列 5（不含被重測取代的 idx 12）。"""
    ok = lambda i: [f"ok{i}.png"]                                            # noqa: E731
    rnd = lambda i, r, code, **kw: nrow(i, code=code, name=code, round=r, rounds=None, **kw)   # noqa: E731
    same = lambda i, code, status, **kw: nrow(i, status, code=code, name=code, **kw)   # noqa: E731
    return [
        nrow(1, screenshots=ok(1)),                                          # A 乾淨通過
        nrow(2),                                                             # B 缺欄位
        nrow(3, "PASS_WITH_ANOMALY"),                                        # C 附條件＋缺圖
        nrow(4, "PASS_PARTIAL", screenshots=ok(4)),                          # D 附條件
        nrow(5, "LOAD_FAIL", bet=None),                                      # E 非通過（缺圖也維持非通過）
        rnd(6, 1, "F", screenshots=ok(6)),                                   # F 多列款：第 2 輪的檔不存在
        rnd(7, 2, "F", screenshots=["nope.png"]),
        rnd(8, 1, "G"),                                                      # G 缺圖輪＋失敗輪 → 非通過
        rnd(9, 2, "G", status="LOAD_FAIL", screenshots=ok(9)),
        same(10, "H", "LOAD_FAIL", screenshots=ok(10)),                      # H 重測列本身缺圖
        same(11, "H", "PASS_ON_RETEST", retest_of=10),
        same(12, "I", "PASS_WITH_ANOMALY"),                                  # I 被取代的原列缺圖、重測列有圖
        same(13, "I", "PASS_ON_RETEST", retest_of=12, screenshots=ok(13)),
        nrow(14, "謎之狀態"),                                                  # J 未知
    ]


def js(d, script, *args):
    """跑產生器，回傳它印的那一行 JSON。"""
    p = d.run([script, d.rd, *args])
    if p.returncode != 0:
        raise AssertionError(p.stderr)
    return json.loads(p.stdout.strip().splitlines()[-1])


class Reports(Base):
    def run_all(self, rows, meta=NEW, glist=None):
        d = self.mk(rows, meta, shots=False, glist=glist)
        for r in rows:
            for n in r.get("screenshots") or []:
                if n.startswith("ok"):
                    write_shot(d.rd, n)
        out = {"full": js(d, GEN_QA), "simple": js(d, GEN_QA, "--variant", "simple"),
               "detail": js(d, GEN_DETAIL), "art": js(d, GEN_ART)}
        text = {"full": _read(out["full"]["out"]), "simple": _read(out["simple"]["out"]),
                "detail": _read(out["detail"]["out"]), "art": _read(out["art"]["out_md"])}
        return out, text

    def test_counts_agree_across_four_outputs_and_sum_to_total(self):
        out, text = self.run_all(scenario())
        for k, j in out.items():
            with self.subTest(out=k):
                clean = j["clean_pass"] if k == "art" else j["pass"]
                got = (clean, j["conditional_pass"], j.get("missing_shot"), j["fail"], j["unknown"])
                self.assertEqual(got, (1, 2, 4, 2, 1))
                self.assertEqual(sum(got), 10)
                self.assertEqual(j.get("missing_shot_rows"), 5)
                self.assertFalse(j["all_green"])
                self.assertIn("缺截圖列 5 列", text[k])
                self.assertIn("因此不計入通過 4 款", text[k])

    def assert_blocked_by_shot_only(self, j, errors):
        """不綠的原因是截圖：覆蓋不擋、沒有其他非乾淨款，驗證器錯誤數正好是缺截圖列數。"""
        self.assertFalse(j["coverage_blocks"], j["coverage_reasons"])
        self.assertEqual((j["conditional_pass"], j["fail"], j["unknown"]), (0, 0, 0))
        self.assertEqual(j["schema_errors"], errors)

    def test_only_the_screenshot_file_decides_all_green(self):
        rows = [nrow(1, screenshots=["ok1.png"]), nrow(2, screenshots=["ok2.png"])]
        green, _ = self.run_all(rows, glist=gl(2))
        for k, j in green.items():
            with self.subTest(positive=k):
                self.assertTrue(j["all_green"])
        rows = [rows[0], nrow(2, screenshots=["nope.png"])]
        red, _ = self.run_all(rows, glist=gl(2))
        for k, j in red.items():
            with self.subTest(out=k):
                self.assertFalse(j["all_green"])
                self.assert_blocked_by_shot_only(j, 1)
        d = self.mk(rows, shots=False, glist=gl(2))
        write_shot(d.rd, "ok1.png")
        checks = vg.validate(d.rd)["checks"]
        self.assertEqual([k for k, v in checks.items() if v["errors"]], ["screenshot_evidence"])

    def test_missing_shot_figure_is_shown_in_each_kpi(self):
        out, text = self.run_all(scenario())                            # 4 款、5 列：數字分得開
        self.assertIn('<span>缺截圖（不計入通過） <b class="neg">4</b></span>', text["simple"])
        self.assertIn('<div class="num">4</div><div class="lab">缺截圖款（下注成立但沒有有效截圖，不計入通過）</div>', text["full"])
        self.assertIn('<span>缺截圖（不計入通過） <b class="neg">4</b></span>', text["detail"])

    def test_missing_shot_outranks_conditional_pass_within_one_game(self):
        same = dict(code="P", name="P", rounds=None)
        out, _ = self.run_all([nrow(1, "PASS_WITH_ANOMALY", round=1, screenshots=["ok1.png"], **same),
                               nrow(2, round=2, **same)])
        for k, j in out.items():
            with self.subTest(out=k):
                clean = j["clean_pass"] if k == "art" else j["pass"]
                self.assertEqual((clean, j["conditional_pass"], j["missing_shot"], j["fail"], j["unknown"]),
                                 (0, 0, 1, 0, 0))

    def test_status_is_shown_as_is_and_each_missing_row_is_marked(self):
        out, text = self.run_all(scenario())
        marked = 6                                                      # 5 列＋被取代的原列 idx 12
        for k in ("full", "simple", "detail"):
            with self.subTest(out=k):
                self.assertEqual(text[k].count(f">{MARK}</div>"), marked)
                self.assertIn(f'<span class="st cond">PASS</span><div class="noshot"', text[k])   # 照實顯示、不用綠色
        detail_table = text["art"].split("## 逐款明細表")[1]
        self.assertEqual(detail_table.count(f"（{MARK}）"), marked)
        self.assertIn(f"PASS（{MARK}）", detail_table)

    def test_pass_figures_exclude_missing_shot(self):
        out, text = self.run_all(scenario())
        self.assertEqual(out["art"]["pass_delta"], -10.0)                # 只有 A；缺圖款的任何列都不算
        self.assertEqual(out["full"]["games_covered"], 3)                # 1 乾淨＋2 附條件
        self.assertEqual(out["simple"]["games_covered"], 3)
        self.assertIn("乾淨通過 1/10", text["full"])
        self.assertIn("1 款乾淨通過", text["simple"])
        self.assertIn("缺截圖 4 款（不計入通過）", text["simple"])
        self.assertIn("缺截圖 4 款（不計入通過）", text["full"])
        self.assertIn("4 款缺截圖（不計入通過）", text["full"])
        self.assertIn("缺截圖（下注成立但沒有有效截圖，不計入通過）：4 款（5 列）", text["art"])
        non_clean = text["art"].split("## 非乾淨通過款")[1].split("## 逐款明細表")[0]
        self.assertIn("| 2 | C2 |", non_clean)

    def test_earlier_duplicate_without_shot_follows_last_row_and_says_rows_and_games_apart(self):
        """同款重複執行（沒有 retest_of）：款以最後一行為準；較早的缺圖列照列照標，但沒有任何款因此不算通過。"""
        same = dict(code="D", name="D")
        full_list = [{"idx": 1, "name": "D"}, {"idx": 2, "name": "D"}]
        ok_out, _ = self.run_all([nrow(1, screenshots=["ok1.png"], **same), nrow(2, screenshots=["ok2.png"], **same)],
                                 glist=full_list)
        out, text = self.run_all([nrow(1, **same), nrow(2, screenshots=["ok2.png"], **same)], glist=full_list)
        for k, j in ok_out.items():                                       # 正對照：同樣的列與清單，圖都在就全綠
            with self.subTest(positive=k):
                self.assertTrue(j["all_green"])
        for k, j in out.items():
            with self.subTest(out=k):
                self.assertEqual(j["clean_pass"] if k == "art" else j["pass"], 1)
                self.assertEqual([j[x] for x in COUNT_KEYS], [0, 1])
                self.assertFalse(j["all_green"])                          # 驗證器仍逐列擋全綠
                self.assert_blocked_by_shot_only(j, 1)
                self.assertIn("缺截圖列 1 列", text[k])
                self.assertIn("因此不計入通過 0 款", text[k])
                self.assertNotIn("缺截圖 0 款", text[k])
                self.assertNotIn("缺截圖款（", text[k])
                self.assertNotIn("缺截圖（不計入通過）", text[k])
                self.assertNotIn("不計入通過）：0 款", text[k])

    def test_status_is_not_rewritten(self):
        d = self.mk([nrow(1)], shots=False)
        before = _read(os.path.join(d.rd, "games.jsonl"))
        for g in (GEN_QA, GEN_DETAIL, GEN_ART):
            js(d, g)
        self.assertEqual(_read(os.path.join(d.rd, "games.jsonl")), before)

    def test_every_invalid_screenshot_form_counts_as_missing(self):
        forms = {"欄位缺": None, "非陣列": "ok1.png", "空陣列": [], "檔不存在": ["nope.png"],
                 "帶路徑": ["screenshots/ok1.png"], "副檔名": ["ok1.txt"], "非字串": [1],
                 "兩張一壞": ["ok1.png", "nope.png"], "0 byte": ["empty.png"], "非圖檔": ["text.png"]}
        for label, shots in forms.items():
            with self.subTest(label):
                d = self.mk([nrow(1, screenshots=shots)], shots=False)
                write_shot(d.rd, "ok1.png")
                write_shot(d.rd, "empty.png", b"")
                write_shot(d.rd, "text.png", b"not an image")
                j = js(d, GEN_ART)
                self.assertEqual((j["clean_pass"], j.get("missing_shot")), (0, 1))

    def test_all_with_shots_is_unchanged(self):
        out, text = self.run_all([nrow(1, screenshots=["ok1.png"]), nrow(2, screenshots=["ok2.png"])])
        for k, j in out.items():
            with self.subTest(out=k):
                self.assertEqual([j[x] for x in COUNT_KEYS], [0, 0])
                self.assertNotIn("缺截圖", text[k])

    def test_fatal_level_shows_no_missing_shot_statistic(self):
        out, text = self.run_all(scenario(), meta=None)
        self.assertEqual(out["full"]["present_level"], "fatal")
        self.assertNotIn("缺截圖款（", text["full"])
        self.assertNotIn("缺截圖（不計入通過）", text["simple"])

    def test_summary_without_report_dir_says_not_evaluated_instead_of_zero(self):
        summ = rc.summarize_games([nrow(1)])
        self.assertIsNone(summ[rc.NO_SHOT])
        self.assertIsNone(summ["row_" + rc.NO_SHOT])


class AppendShotCheck(unittest.TestCase):
    def mk(self, **kw):
        d = Dir(**kw)
        self.addCleanup(d.close)
        return d

    def append_raw(self, d, data):
        """不經 helper 的 batch_file（它會替每個檔名造出有效圖檔）。"""
        p = os.path.join(d.rd, "in.json")
        with open(p, "w", encoding="utf-8") as f:
            json.dump(data, f)
        return run(APPEND, "--report-dir", d.rd, "--flow-kind", "spin", p)

    def test_each_bad_file_is_named_with_reason_and_row_is_still_written(self):
        cases = {"screenshots/a.png": "帶路徑", "a.txt": "副檔名須為", "nope.png": "檔案不存在",
                 "empty.png": "檔案為 0 byte", "text.png": "內容不是圖檔"}
        d = self.mk(meta=META2)
        write_shot(d.rd, "a.png")
        write_shot(d.rd, "a.txt")
        write_shot(d.rd, "empty.png", b"")
        write_shot(d.rd, "text.png", b"nope")
        r = self.append_raw(d, [res(i, screenshots=[n]) for i, n in enumerate(cases, 1)])
        self.assertEqual(r.returncode, 0, r.stderr)
        self.assertEqual(len(d.rows()), len(cases))
        self.assertEqual({x["status"] for x in d.rows()}, {"PASS"})
        for i, (name, why) in enumerate(cases.items(), 1):
            with self.subTest(name):
                self.assertRegex(r.stdout, rf"list_idx={i}：截圖 '{name}' 不合格（[^）]*{why}")
        self.assertIn("只能補列當時已存下的圖；當時沒存就維持不通過，不得拿別款、別列或事後重截的圖頂替", r.stdout)
        self.assertNotIn("請補截圖檔名", r.stdout)

    def test_non_string_and_blank_elements_get_one_warning_without_a_wrong_reason(self):
        d = self.mk(meta=META2)
        write_shot(d.rd, "a.png")
        r = self.append_raw(d, [res(1, screenshots=[None]), res(2, screenshots=[7]), res(3, screenshots=["a.png", ""]),
                                res(4, screenshots=["a.png "]), res(5, screenshots=[".."])])
        self.assertEqual(r.returncode, 0, r.stderr)
        for i in (1, 2, 3):
            with self.subTest(i):
                self.assertEqual(r.stdout.count(f"list_idx={i}："), 1)
        self.assertNotIn("副檔名須為", r.stdout)
        for i in (4, 5):
            self.assertRegex(r.stdout, rf"list_idx={i}：截圖 .* 不合格（檔名不合規則）")

    def test_missing_field_warning_does_not_ask_for_a_substitute(self):
        d = self.mk(meta=META2)
        r = self.append_raw(d, [res(1, screenshots=[])])
        self.assertIn("不得拿別款、別列或事後重截的圖頂替", r.stdout)
        self.assertNotIn("請補截圖檔名", r.stdout)

    def test_non_string_element_is_not_reported_as_not_returned(self):
        d = self.mk(meta=META2)
        write_shot(d.rd, "a.png")
        r = self.append_raw(d, [res(1, screenshots=[7]), res(2, screenshots=["a.png", None]), res(3, screenshots=[])])
        for i in (1, 2):
            self.assertIn(f"list_idx={i}：screenshots 陣列含非字串元素", r.stdout)
            self.assertNotIn(f"list_idx={i}：runner 沒有回傳 screenshots", r.stdout)
        self.assertIn("list_idx=3：runner 沒有回傳 screenshots", r.stdout)

    def test_cp950_console_still_exits_zero_and_prints_the_warning(self):
        """繁中 Windows 預設編碼印不出警告符號：資料已寫入就不得以退出碼 1 收場。"""
        d = self.mk(meta=META2)
        p = os.path.join(d.rd, "in.json")
        with open(p, "w", encoding="utf-8") as f:
            json.dump([res(1, screenshots=["nope.png"])], f)
        r = subprocess.run([sys.executable, APPEND, "--report-dir", d.rd, "--flow-kind", "spin", p],
                           capture_output=True, env={**os.environ, "PYTHONIOENCODING": "cp950"})
        self.assertEqual(r.returncode, 0, r.stderr.decode("utf-8", "replace"))
        self.assertEqual(len(d.rows()), 1)
        self.assertIn("⚠ list_idx=1：截圖 'nope.png' 不合格", r.stdout.decode("utf-8"))

    def test_valid_file_no_warning(self):
        d = self.mk(meta=META2)
        write_shot(d.rd, "a.png")
        r = self.append_raw(d, [res(1, screenshots=["a.png"])])
        self.assertEqual(r.returncode, 0, r.stderr)
        self.assertNotIn("截圖", r.stdout)

    def test_screenshot_directory_is_listed_once_per_run(self):
        spec = importlib.util.spec_from_file_location("append_batch_ut", APPEND)
        ab = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(ab)
        d = self.mk(meta=META2)
        p = d.batch_file([res(1), res(2), res(3)])
        calls = []
        real = rc.shot_listing

        def counting(rd):
            calls.append(rd)
            return real(rd)

        with mock.patch.dict(ab.resolve_shots.__globals__, {"shot_listing": counting}), \
                mock.patch.object(ab, "shot_listing", counting, create=True), \
                contextlib.redirect_stdout(io.StringIO()):
            self.assertEqual(ab.main(["--report-dir", d.rd, "--flow-kind", "spin", p]), 0)
        self.assertEqual(len(calls), 1)


class AppendReusedShotName(unittest.TestCase):
    """重跑沿用同款舊列的檔名＝上一次的圖可能已被覆蓋。"""
    WARN = "已被同款舊列"

    def go(self, list_idx, name):
        d = Dir(meta=META2)
        self.addCleanup(d.close)
        d.append([res(1, "LOAD_FAIL", screenshots=["L1-a.png"], bet_debited=None, bet=None, win=None,
                      before_bal=None, after_bal=None, spin_time=None)])
        r = d.append([res(list_idx, screenshots=[name])])
        self.assertEqual(r.returncode, 0, r.stderr)
        self.assertEqual(len(d.rows()), 2)
        return r.stdout

    def test_same_game_same_name_warns(self):
        self.assertIn(f"list_idx=1：截圖檔名 'L1-a.png' {self.WARN} idx=1 使用", self.go(1, "L1-a.png"))

    def test_same_game_new_name_does_not_warn(self):
        self.assertNotIn(self.WARN, self.go(1, "L1-b.png"))

    def test_other_game_sharing_a_file_does_not_warn(self):
        self.assertNotIn(self.WARN, self.go(2, "L1-a.png"))


if __name__ == "__main__":
    unittest.main()
