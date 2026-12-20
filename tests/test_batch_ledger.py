# -*- coding: utf-8 -*-
"""scripts/batch/make_batch.py 的「出批帳本」測試。

設計（使用者裁示：自動重跑預設關閉，由人指定款號）：
- 待跑＝在清單內且從未出過批（帳本 issued_list_idx，只增不減）；出過批的款只能靠 --rerun 回到批次。
- 結果檔有沒有列、什麼狀態都不影響「是否出過批」。
- 帳本不在、壞檔、舊格式、結果檔／清單換過 → 退出 2。
- 最後有一個固定 seed 的隨機操作序列性質測試：任何曾出過批的款出現在新批 ⇒ 該款在本次 --rerun 內。
"""
import json
import os
import random
import shutil
import subprocess
import sys
import tempfile
import unittest

ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), ".."))
MAKE = os.path.join(ROOT, "scripts", "batch", "make_batch.py")
APPEND = os.path.join(ROOT, "scripts", "batch", "append_batch.py")
STATE = "make_batch.state.json"


def run(*args):
    return subprocess.run([sys.executable, *args], capture_output=True, text=True)


class Run:
    """一個 run 目錄：清單、樣板、結果檔、（可選）run-meta、出批帳本。"""
    def __init__(self, n_games=6, rows=None, meta=None, state="auto", codes=True, tpl="const CODES = __CODES__;\n"):
        self.tmp = tempfile.TemporaryDirectory()
        self.rd = os.path.realpath(self.tmp.name)
        self.list = os.path.join(self.rd, "list.json")
        self.games = os.path.join(self.rd, "games.jsonl")
        self.tpl = os.path.join(self.rd, "t.js")
        self.out = os.path.join(self.rd, "out.js")
        self.state = os.path.join(self.rd, STATE)
        self.n_games = n_games
        json.dump({"games": [{"idx": i, "name": f"G{i}", "code": (f"C{i}" if codes else None)} for i in range(1, n_games + 1)]},
                  open(self.list, "w"))
        open(self.tpl, "w").write(tpl)
        if meta is not None:
            json.dump(meta, open(os.path.join(self.rd, "run-meta.json"), "w"))
        if rows is not None:
            self.write_rows(rows)
            if state == "auto":
                self.write_state(sorted({r["list_idx"] for r in rows if isinstance(r.get("list_idx"), int)}))
        if isinstance(state, list):
            self.write_state(state)

    def close(self):
        self.tmp.cleanup()

    def write_rows(self, rows, mode="w"):
        with open(self.games, mode) as f:
            for r in rows:
                f.write(json.dumps(r) + "\n")

    def fp(self):
        sys.path.insert(0, os.path.join(ROOT, "scripts", "batch"))
        import make_batch
        games = json.load(open(self.list))["games"]
        return make_batch.list_fingerprint(games)

    def write_state(self, issued, **kw):
        d = {"results": "games.jsonl", "list_fingerprint": self.fp(), "issued_list_idx": issued}
        d.update(kw)
        json.dump(d, open(self.state, "w"))

    def issued(self):
        return json.load(open(self.state))["issued_list_idx"]

    def mk(self, *extra, n="3", results=None, lst=None, out=None):
        return run(MAKE, "--list", lst or self.list, "--results", results or self.games, "--template", self.tpl,
                   "--out", out or self.out, "-n", n, *extra)

    def batch(self, out=None):
        p = out or self.out
        if not os.path.exists(p):
            return None
        txt = open(p, encoding="utf-8").read()
        return [c[2] for c in json.loads(txt[txt.index("= ") + 2: txt.rindex(";")])]


class Base(unittest.TestCase):
    def run_dir(self, **kw):
        d = Run(**kw)
        self.addCleanup(d.close)
        return d


def row(k, status="PASS", idx=None, **kw):
    r = {"idx": idx or k, "list_idx": k, "status": status, "code": f"C{k}"}
    r.update(kw)
    return r


class Ledger(Base):
    def test_first_batch_takes_list_order_and_records_issued(self):
        d = self.run_dir()
        r = d.mk(n="3")
        self.assertEqual(r.returncode, 0, r.stderr)
        self.assertEqual(d.batch(), [1, 2, 3])
        self.assertEqual(d.issued(), [1, 2, 3])
        self.assertIn("待跑（從未出過批）剩餘 3 款", r.stdout)
        st = json.load(open(d.state))
        self.assertEqual(st["results"], "games.jsonl")
        self.assertTrue(st["list_fingerprint"])

    def test_issued_games_never_return_automatically_whatever_the_rows_say(self):
        """出過批的款：LOAD_FAIL、BET_NOT_PLACED（兩欄 false）、沒有列、全都不會自動回到批次。"""
        rows = [row(1, "LOAD_FAIL"), row(2, "BET_NOT_PLACED", bet_debited=False, bet_record_seen=False)]
        d = self.run_dir(rows=rows, meta={"schema_version": 2}, state=[1, 2, 3])        # 3 出過批但沒有列
        r = d.mk(n="10")
        self.assertEqual(r.returncode, 0, r.stderr)
        self.assertEqual(d.batch(), [4, 5, 6])
        self.assertNotIn("確定沒下注", r.stdout)
        self.assertNotIn("可重跑", r.stdout)

    def test_issued_without_rows_is_listed_loudly_every_time(self):
        d = self.run_dir(rows=[row(1)], state=[1, 2, 3])
        for expect in ("list_idx [2, 3]", "list_idx [2, 3, 4]"):      # 第二次連剛出批、還沒回傳的 4 也一起列
            r = d.mk(n="1")
            self.assertEqual(r.returncode, 0, r.stderr)
            self.assertIn("🔴 出過批但結果檔沒有列", r.stdout)
            self.assertIn(expect, r.stdout)
        self.assertEqual(sorted(d.issued()), [1, 2, 3, 4, 5])

    def test_rows_not_in_ledger_still_count_as_issued(self):
        d = self.run_dir(rows=[row(1)], state=[])                          # 人工補列：帳本沒記
        d.mk(n="10")
        self.assertEqual(d.batch(), [2, 3, 4, 5, 6])

    def test_all_done_when_every_game_issued_and_prints_nonpass(self):
        rows = [row(1, "LOAD_FAIL"), row(2), row(3, "STUCK_RECOVERED")]
        d = self.run_dir(n_games=3, rows=rows)
        open(d.out, "w").write("old")
        r = d.mk(n="5")
        self.assertEqual(r.returncode, 0, r.stderr)
        self.assertIn("ALL_DONE", r.stdout)
        self.assertFalse(os.path.exists(d.out))                             # 舊腳本被刪
        self.assertIn("[LOAD_FAIL｜列上未見下注跡象（僅供參考）] 1 款：list_idx [1]", r.stdout)
        self.assertIn("[STUCK_RECOVERED｜不在參考範圍", r.stdout)
        self.assertIn("--rerun", r.stdout)

    def test_all_done_with_nothing_wrong_is_plain(self):
        d = self.run_dir(n_games=2, rows=[row(1), row(2)])
        r = d.mk()
        self.assertIn("ALL_DONE", r.stdout)
        self.assertEqual(r.returncode, 0)

    def test_reference_marker_wording_and_traces(self):
        rows = [row(1, "LOAD_FAIL"), row(2, "LOAD_FAIL", betid=["B1"]), row(3, "LOAD_FAIL", bo_gamename="X"),
                row(4, "BET_NOT_PLACED", bet_debited=False, bet_record_seen=False),
                row(5, "BET_NOT_PLACED", bet_debited=None)]
        d = self.run_dir(n_games=5, rows=rows, meta={"schema_version": 2})
        r = d.mk()
        out = r.stdout
        self.assertIn("列上未見下注跡象（僅供參考）", out)
        self.assertIn("列上有下注跡象或無法判斷：betid", out)
        self.assertIn("列上有下注跡象或無法判斷：bo_gamename", out)
        self.assertIn("列上有下注跡象或無法判斷：bet_debited", out)
        for banned in ("確定沒下注", "可重跑", "自動重跑"):
            self.assertNotIn(banned, out)
        old = self.run_dir(n_games=1, rows=[row(1, "BET_NOT_PLACED", bet_debited=False, bet_record_seen=False)])   # 無 run-meta
        self.assertIn("無法判斷", old.mk().stdout)

    # ---- --rerun ----
    def test_rerun_appends_user_named_games_without_using_n(self):
        d = self.run_dir(rows=[row(1, "LOAD_FAIL"), row(2, "BET_UNCONFIRMED")], state=[1, 2])
        r = d.mk("--rerun", "2,1", n="2")
        self.assertEqual(r.returncode, 0, r.stderr)
        self.assertEqual(d.batch(), [3, 4, 1, 2])
        self.assertIn("使用者指定重跑", r.stdout)
        self.assertEqual(d.issued(), [1, 2, 3, 4])

    def test_rerun_rejects_unknown_passed_and_garbage(self):
        d = self.run_dir(n_games=4, rows=[row(1), row(2, "PASS_UNSETTLED"), row(3, "LOAD_FAIL")], state=[1, 2, 3])
        before = open(d.state).read()
        for arg in ("9", "1", "2", "3,1", "abc", "", "3,x"):
            with self.subTest(arg=arg):
                r = d.mk("--rerun", arg)
                if arg == "3":
                    continue
                self.assertEqual(r.returncode, 2, (arg, r.stdout))
                self.assertFalse(os.path.exists(d.out))
        self.assertEqual(open(d.state).read(), before)                    # 拒收時帳本不動
        self.assertEqual(d.mk("--rerun", "3").returncode, 0)             # 對照：非通過款可被使用者指定

    def test_rerun_of_pending_game_is_harmless_and_deduped(self):
        d = self.run_dir()
        d.mk("--rerun", "1,5", n="2")
        self.assertEqual(d.batch(), [1, 2, 5])

    def test_ack_missing_batch_flag_is_gone(self):
        d = self.run_dir()
        self.assertEqual(d.mk("--ack-missing-batch", "1").returncode, 2)

    def test_rerun_flag_help_says_ai_must_not_pass_it(self):
        out = "".join(run(MAKE, "--help").stdout.split())
        self.assertIn("AI編排層不得自行帶", out)

    # ---- 帳本不在／壞／舊格式 ----
    def test_ledger_missing_with_rows_or_run_meta_is_refused_without_delete_advice(self):
        for kw in (dict(rows=[row(1)], state=None), dict(meta={"schema_version": 2}, state=None)):
            with self.subTest(kw=list(kw)):
                d = self.run_dir(**kw)
                open(d.out, "w").write("old")
                r = d.mk()
                self.assertEqual(r.returncode, 2)
                self.assertIn("沒有出批帳本", r.stderr)
                self.assertNotIn("刪除", r.stderr)
                self.assertFalse(os.path.exists(d.out))

    def test_fresh_directory_is_the_only_first_batch(self):
        d = self.run_dir()
        r = d.mk()
        self.assertEqual(r.returncode, 0, r.stderr)
        self.assertIn("視為第一批", r.stdout)
        d2 = self.run_dir(rows=[], state=None)                          # 結果檔存在但空
        self.assertEqual(d2.mk().returncode, 0)

    def test_corrupt_old_format_and_malformed_state_are_refused(self):
        d = self.run_dir()
        for label, content, msg in (("壞檔", "{oops", "無法解析"),
                                    ("舊格式", json.dumps({"results": "games.jsonl", "list_fingerprint": d.fp(), "max_idx": 0,
                                                         "list_idx": [1]}), "舊格式"),
                                    ("型別錯", json.dumps({"results": "games.jsonl", "list_fingerprint": d.fp(),
                                                         "issued_list_idx": ["a"]}), "無法解析")):
            with self.subTest(label):
                open(d.state, "w").write(content)
                r = d.mk()
                self.assertEqual(r.returncode, 2)
                self.assertIn(msg, r.stderr)
                self.assertNotIn("刪除", r.stderr)

    # ---- 身分錨定 ----
    def test_results_name_and_list_fingerprint_are_checked(self):
        d = self.run_dir(rows=[row(1)], state=[1])
        other = os.path.join(d.rd, "other.jsonl")
        open(other, "w").write(json.dumps(row(1)) + "\n")
        r = d.mk(results=other)
        self.assertEqual(r.returncode, 2)
        self.assertIn("games.jsonl", r.stderr)
        r = d.mk(results=os.path.join(d.rd, "game.jsonl"))              # 打錯檔名
        self.assertEqual(r.returncode, 2)
        json.dump({"games": [{"idx": i, "name": f"R{i}", "code": f"C{i}"} for i in range(1, 7)]}, open(d.list, "w"))
        r = d.mk()
        self.assertEqual(r.returncode, 2)
        self.assertIn("新的 run 目錄", r.stderr)

    def test_renumbered_or_extended_list_is_refused_with_or_without_codes(self):
        d = self.run_dir(n_games=3, rows=[row(1), row(2), row(3)])
        json.dump({"games": [{"idx": 7 - i, "name": f"G{i}", "code": None} for i in (1, 2, 3)]}, open(d.list, "w"))
        self.assertEqual(d.mk().returncode, 2)
        json.dump({"games": [{"idx": i, "name": f"G{i}", "code": f"C{i}"} for i in (1, 2, 3, 4)]}, open(d.list, "w"))
        self.assertEqual(d.mk().returncode, 2)

    def test_duplicate_non_null_codes_refused_and_null_codes_fine(self):
        d = self.run_dir(n_games=2)
        json.dump({"games": [{"idx": 1, "name": "a", "code": "X"}, {"idx": 2, "name": "b", "code": "X"}]}, open(d.list, "w"))
        self.assertEqual(d.mk().returncode, 2)
        json.dump({"games": [{"idx": 1, "name": "a", "code": None}, {"idx": 2, "name": "b", "code": None}]}, open(d.list, "w"))
        self.assertEqual(d.mk().returncode, 0)

    def test_results_must_live_in_report_dir_and_symlink_resolves(self):
        d = self.run_dir(rows=[row(1)], state=[1])
        elsewhere = self.run_dir()
        link = os.path.join(elsewhere.rd, "games.jsonl")
        os.symlink(d.games, link)
        r = d.mk("--report-dir", elsewhere.rd, results=link)
        self.assertEqual(r.returncode, 2)
        alias = os.path.join(d.rd, "alias.jsonl")
        os.symlink(d.games, alias)
        r = d.mk(results=alias)                                          # realpath＝games.jsonl，同一身分：照常通過
        self.assertEqual(r.returncode, 0, r.stderr)
        self.assertEqual(d.batch(), [2, 3, 4])

    def test_results_missing_with_ledger_means_empty_results_not_first_batch(self):
        d = self.run_dir(rows=[row(1)], state=[1, 2])
        os.rename(d.games, d.games + ".bak")
        r = d.mk(n="1")
        self.assertEqual(r.returncode, 0, r.stderr)
        self.assertEqual(d.batch(), [3])                                 # 1、2 仍是出過批，不會重新排進去
        self.assertIn("出過批但結果檔沒有列", r.stdout)
        self.assertIn("list_idx [1, 2]", r.stdout)

    # ---- 輸入檢查（自舊版移植）----
    def test_orphan_rows_bad_lines_stray_and_code_mismatch_are_refused(self):
        d = self.run_dir(n_games=2, rows=[{"idx": 1, "status": "PASS"}], state=[])
        r = d.mk()
        self.assertEqual(r.returncode, 2)
        self.assertIn("list_idx", r.stderr)
        d = self.run_dir(n_games=2, state=[])
        open(d.games, "w").write('{"idx":1,"list_idx":1,"status":"PASS"}\nxx\n')
        self.assertEqual(d.mk().returncode, 2)
        d = self.run_dir(n_games=2, rows=[row(99)], state=[])
        r = d.mk()
        self.assertEqual(r.returncode, 2)
        self.assertIn("99", r.stderr)
        d = self.run_dir(n_games=2, rows=[row(1, code="OTHER")], state=[1])
        r = d.mk()
        self.assertEqual(r.returncode, 2)
        self.assertIn("code", r.stderr)
        d = self.run_dir(n_games=3, rows=[row(1, code=None), {"idx": 2, "list_idx": 2, "status": "PASS"}], state=[1, 2])
        self.assertEqual(d.mk().returncode, 0)                            # null code 不算不符

    def test_template_placeholder_and_custom_placeholder(self):
        d = self.run_dir(tpl="no placeholder\n")
        self.assertEqual(d.mk().returncode, 2)
        d = self.run_dir(tpl="X = @@LIST@@;\n")
        r = d.mk("--placeholder", "@@LIST@@", n="1")
        self.assertEqual(r.returncode, 0, r.stderr)
        self.assertEqual(d.batch(), [1])

    def test_bad_list_is_refused(self):
        d = self.run_dir()
        json.dump([{"idx": 1, "name": "a"}, {"idx": 1, "name": "b"}], open(d.list, "w"))
        self.assertEqual(d.mk().returncode, 2)

    def test_out_must_not_alias_inputs_state_or_run_meta_and_dir_must_exist(self):
        d = self.run_dir(meta={"schema_version": 2}, rows=[row(1)], state=[1])
        for target in (d.tpl, d.list, d.games, os.path.join(d.rd, "run-meta.json"), d.state):
            with self.subTest(target=os.path.basename(target)):
                before = open(target).read()
                r = d.mk(out=target)
                self.assertEqual(r.returncode, 2)
                self.assertEqual(open(target).read(), before)
        link = os.path.join(d.rd, "lnk.js")
        os.symlink(d.tpl, link)
        self.assertEqual(d.mk(out=link).returncode, 2)
        r = d.mk(out=os.path.join(d.rd, "nodir", "o.js"))
        self.assertEqual(r.returncode, 2)
        self.assertIn("--out 的目錄不存在", r.stderr)
        self.assertNotIn("Traceback", r.stderr)

    def test_stale_out_deleted_on_any_exit_2_and_state_written_before_out(self):
        d = self.run_dir()
        d.mk(n="2")
        self.assertTrue(os.path.exists(d.out))
        r = d.mk("--rerun", "99")
        self.assertEqual(r.returncode, 2)
        self.assertFalse(os.path.exists(d.out))
        self.assertIn("已刪除", r.stdout)
        d2 = self.run_dir()
        os.makedirs(os.path.join(d2.rd, "dirasout.js"))
        r = d2.mk(out=os.path.join(d2.rd, "dirasout.js"))
        self.assertNotEqual(r.returncode, 0)
        self.assertEqual(d2.issued(), [1, 2, 3])                          # 先寫帳本、後寫 --out

    def test_double_make_without_append_does_not_repeat_games(self):
        """操作變更：連跑兩次 make_batch 中間沒 append，第二次拿到的是新款，不是同一批。"""
        d = self.run_dir(n_games=6)
        d.mk(n="2")
        self.assertEqual(d.batch(), [1, 2])
        r = d.mk(n="2")
        self.assertEqual(d.batch(), [3, 4])
        self.assertIn("list_idx [1, 2]", r.stdout)
        self.assertIn("🔴 出過批但結果檔沒有列", r.stdout)

    # ---- 第五輪兩份報告的 B 類重現 ----
    def test_r5_late_return_cannot_mask_a_lost_batch(self):
        d = self.run_dir(n_games=9)
        d.mk(n="3")                                                        # 批 1：[1,2,3]，回傳遺失
        d.mk(n="3")                                                        # 批 2：[4,5,6]
        d.write_rows([row(4, idx=1), row(5, idx=2), row(6, idx=3)])        # 批 2 回傳補進來
        d.write_rows([row(1, "LOAD_FAIL", idx=4)], mode="a")                # 遲到的批 1 回傳只補了一款
        r = d.mk(n="3")
        self.assertEqual(r.returncode, 0, r.stderr)
        self.assertEqual(d.batch(), [7, 8, 9])
        self.assertIn("list_idx [2, 3]", r.stdout)                          # 批 1 還遺失的款仍被大聲列出

    def test_r5_results_shrink_vanish_restore_do_not_reissue(self):
        d = self.run_dir(n_games=6)
        d.mk(n="3")
        d.write_rows([row(1), row(2), row(3)])
        backup = open(d.games).read()
        d.mk(n="3")                                                        # 批 2 [4,5,6] 出批
        for label in ("縮水", "清空", "消失", "還原舊備份"):
            with self.subTest(label):
                if label == "縮水":
                    d.write_rows([row(1)])
                elif label == "清空":
                    open(d.games, "w").write("")
                elif label == "消失":
                    os.unlink(d.games)
                else:
                    open(d.games, "w").write(backup)
                r = d.mk(n="3")
                self.assertEqual(r.returncode, 0, r.stderr)
                self.assertIn("ALL_DONE", r.stdout)
                self.assertIsNone(d.batch())

    def test_r5_rename_or_clear_results_after_all_done(self):
        d = self.run_dir(n_games=2)
        d.mk(n="2")
        d.write_rows([row(1), row(2)])
        self.assertIn("ALL_DONE", d.mk().stdout)
        os.rename(d.games, os.path.join(d.rd, "old.jsonl"))
        self.assertIn("ALL_DONE", d.mk().stdout)
        r = d.mk(results=os.path.join(d.rd, "old.jsonl"))
        self.assertEqual(r.returncode, 2)                                  # 換了結果檔名

    def test_r5_deleted_state_with_rows_is_refused_and_copy_to_new_dir_too(self):
        d = self.run_dir(n_games=4)
        d.mk(n="2")
        d.write_rows([row(1), row(2)])
        os.unlink(d.state)
        r = d.mk(n="2")
        self.assertEqual(r.returncode, 2)
        self.assertIn("沒有出批帳本", r.stderr)
        new = self.run_dir(n_games=4, rows=[row(1), row(2)], state=None)   # 只複製結果檔到新目錄
        self.assertEqual(new.mk().returncode, 2)

    def test_r5_ledger_and_results_gone_together_is_a_new_run_known_limit(self):
        d = self.run_dir(n_games=4)
        d.mk(n="2")
        os.unlink(d.state)                                                  # 帳本與結果檔一起消失（結果檔本來就沒寫）
        r = d.mk(n="2")
        self.assertEqual(r.returncode, 0)                                   # 工具無從得知：寫在已知限制
        self.assertEqual(d.batch(), [1, 2])


class FirstBatchFlag(Base):
    META = {"schema_version": 2}

    def test_run_meta_without_ledger_or_rows_needs_flag_and_hint(self):
        d = self.run_dir(meta=self.META, state=None)
        r = d.mk()
        self.assertEqual(r.returncode, 2)
        self.assertIn("--first-batch", r.stderr)                      # 錯誤訊息提示旗標
        self.assertFalse(os.path.exists(d.state))
        r = d.mk("--first-batch", n="2")
        self.assertEqual(r.returncode, 0, r.stderr)
        self.assertEqual(d.batch(), [1, 2])
        self.assertEqual(d.issued(), [1, 2])

    def test_flag_with_empty_or_missing_results_is_allowed(self):
        d = self.run_dir(meta=self.META, rows=[], state=None)          # 結果檔存在但 0 列
        self.assertEqual(d.mk("--first-batch").returncode, 0)

    def test_flag_with_rows_is_refused(self):
        d = self.run_dir(meta=self.META, rows=[row(1)], state=None)
        open(d.out, "w").write("old")
        r = d.mk("--first-batch")
        self.assertEqual(r.returncode, 2)
        self.assertIn("第一次出批", r.stderr)
        self.assertFalse(os.path.exists(d.state))
        self.assertFalse(os.path.exists(d.out))

    def test_flag_with_existing_ledger_is_refused_and_ledger_untouched(self):
        d = self.run_dir()
        d.mk(n="2")
        before = open(d.state).read()
        r = d.mk("--first-batch")
        self.assertEqual(r.returncode, 2)
        self.assertEqual(open(d.state).read(), before)

    def test_rows_without_flag_hint_does_not_suggest_flag(self):
        d = self.run_dir(rows=[row(1)], state=None)
        self.assertNotIn("--first-batch", d.mk().stderr)


class R5Leftovers(Base):
    """第五輪攻擊腳本 b.py 的 B5／B6：先前沒有對應測試的兩條。"""
    def test_b5_first_batch_rejected_by_append_then_make_lists_them_loudly(self):
        d = self.run_dir(n_games=6)
        d.mk(n="3")
        p = os.path.join(d.rd, "ret.json")
        json.dump([{"list_idx": 1, "code": "C1", "status": "PASS", "rounds": 2},
                   {"list_idx": 2, "code": "C2", "status": "LOAD_FAIL"}, {"list_idx": 3, "code": "C3", "status": "LOAD_FAIL"}],
                  open(p, "w"))
        self.assertEqual(run(APPEND, "--report-dir", d.rd, p).returncode, 2)      # 整批拒收，結果檔沒有任何列
        r = d.mk(n="3")
        self.assertEqual(r.returncode, 0, r.stderr)
        self.assertEqual(d.batch(), [4, 5, 6])                                     # 1-3 不會被當成待跑重新派
        self.assertIn("🔴 出過批但結果檔沒有列", r.stdout)
        self.assertIn("list_idx [1, 2, 3]", r.stdout)

    def test_b6_repeated_load_fail_never_returns_without_user_rerun(self):
        d = self.run_dir(n_games=1)
        d.mk(n="1")
        d.write_rows([row(1, "LOAD_FAIL")])
        for _ in range(3):                                                         # 原先靠 ack 繞過重試上限
            r = d.mk(n="1")
            self.assertEqual(r.returncode, 0, r.stderr)
            self.assertIsNone(d.batch())
            self.assertIn("ALL_DONE", r.stdout)
        r = d.mk("--rerun", "1")
        self.assertEqual(d.batch(), [1])                                           # 使用者指定才回到批次


class RandomOperations(Base):
    """固定 seed 的隨機操作序列。模型只追蹤「出過批」的款；斷言：
    ① 任何曾出過批的款出現在新批 ⇒ 該款在本次 --rerun 內；
    ② 無法保證時（沒有帳本卻有結果列）必須退出 2，且舊 --out 已刪；
    ③ 帳本只增不減。"""
    OPS = ["make", "make", "make_rerun", "append_all", "append_partial", "append_none", "late_old_append", "rename_results",
           "clear_results", "restore_backup", "delete_state", "copy_results_to_new_dir"]

    def test_random_sequences(self):
        total_make = total_batches = total_refused = total_rerun = total_flag_refused = 0
        for seed in range(12):
            rnd = random.Random(1000 + seed)
            d = Run(n_games=rnd.randint(4, 9))
            self.addCleanup(d.close)
            issued, batches, snapshot, idx = set(), [], None, 0
            for step in range(14):
                op = rnd.choice(self.OPS)
                if op in ("make", "make_rerun"):
                    had_state = os.path.exists(d.state)
                    has_rows = os.path.exists(d.games) and os.path.getsize(d.games) > 0
                    if not had_state and not has_rows:
                        issued = set()          # 帳本與結果檔都不在＝等同新的 run（已知限制，工具無從得知）
                    rerun = []
                    if op == "make_rerun" and issued:
                        rerun = sorted(rnd.sample(sorted(issued), rnd.randint(1, min(2, len(issued)))))
                    args = ("--rerun", ",".join(map(str, rerun))) if rerun else ()
                    if rnd.random() < 0.4:
                        args += ("--first-batch",)
                    r = d.mk(*args, n=str(rnd.randint(1, 3)))
                    total_make += 1
                    if "--first-batch" in args and (had_state or has_rows):
                        self.assertEqual(r.returncode, 2, "有帳本或結果列時帶 --first-batch 必須退出 2")
                        total_flag_refused += 1
                    if r.returncode == 2:
                        total_refused += 1
                        self.assertFalse(os.path.exists(d.out), "退出 2 後舊 --out 必須已刪除")
                        continue
                    self.assertEqual(r.returncode, 0, r.stderr)
                    if not had_state and has_rows:
                        self.fail("沒有帳本卻有結果列，必須退出 2")
                    b = d.batch()
                    if b:
                        total_batches += 1
                        total_rerun += len(rerun)
                        for k in b:
                            self.assertTrue(k not in issued or k in rerun,
                                            f"seed={seed} step={step}：款 {k} 出過批卻沒被 --rerun 指定就回到批次")
                        batches.append(list(b))
                        issued |= set(b)
                    self.assertTrue(issued <= set(d.issued()), "帳本只增不減")
                elif op in ("append_all", "append_partial") and batches:
                    b = batches[-1]
                    ks = b if op == "append_all" else b[: max(1, len(b) // 2)]
                    rows = []
                    for k in ks:
                        idx += 1
                        rows.append(row(k, rnd.choice(["PASS", "LOAD_FAIL", "BET_NOT_PLACED"]), idx=idx))
                    d.write_rows(rows, mode="a")
                elif op == "late_old_append" and len(batches) > 1:
                    idx += 1
                    d.write_rows([row(batches[0][0], "PASS", idx=idx)], mode="a")
                elif op == "rename_results" and os.path.exists(d.games):
                    snapshot = open(d.games).read()
                    os.rename(d.games, d.games + ".old")
                elif op == "clear_results":
                    open(d.games, "w").write("")
                elif op == "restore_backup" and snapshot is not None:
                    open(d.games, "w").write(snapshot)
                elif op == "delete_state" and os.path.exists(d.state):
                    os.unlink(d.state)
                elif op == "copy_results_to_new_dir" and os.path.exists(d.games) and os.path.getsize(d.games) > 0:
                    nd = Run(n_games=d.n_games)
                    self.addCleanup(nd.close)
                    shutil.copy(d.games, nd.games)
                    json.dump(json.load(open(d.list)), open(nd.list, "w"))
                    self.assertEqual(nd.mk().returncode, 2, "只複製結果檔到新目錄（沒有帳本）必須退出 2")
        # 正對照：序列確實涵蓋了出批、--rerun、退出 2 三種情況
        self.assertGreater(total_batches, 20)
        self.assertGreater(total_rerun, 3)
        self.assertGreater(total_refused, 3)
        self.assertGreater(total_flag_refused, 1)


class RealAppendInterop(Base):
    """與真的 append_batch 串起來：重試款帶 retest_of，ledger 不受 append 影響。"""
    def test_make_append_make_cycle(self):
        d = self.run_dir(n_games=3)
        d.mk(n="3")
        p = os.path.join(d.rd, "ret.json")
        json.dump([{"list_idx": 1, "code": "C1", "status": "LOAD_FAIL", "bet_debited": None, "bet_record_seen": None},
                   {"list_idx": 2, "code": "C2", "status": "PASS", "before_bal": 100.0, "after_bal": 90.0, "bet": 10.0,
                    "win": 0, "bet_debited": True, "spin_time": "2026-01-01 00:00:02"}], open(p, "w"))
        r = run(APPEND, "--report-dir", d.rd, p)
        self.assertEqual(r.returncode, 0, r.stderr)
        r = d.mk(n="3")
        self.assertEqual(r.returncode, 0, r.stderr)
        self.assertIn("ALL_DONE", r.stdout)                                 # 3 出過批但沒列：不重派，只大聲列出
        self.assertIn("list_idx [3]", r.stdout)
        r = d.mk("--rerun", "1")
        self.assertEqual(d.batch(), [1])


if __name__ == "__main__":
    unittest.main()
