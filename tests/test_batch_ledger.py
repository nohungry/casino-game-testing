# -*- coding: utf-8 -*-
"""scripts/batch/make_batch.py 的「出批帳本」測試。

設計（使用者裁示：自動重跑只限 LOAD_FAIL；BET_NOT_PLACED 不自動重跑）：
- 待跑＝在清單內且從未出過批（帳本 issued_list_idx／issued_count，只增不減）；結果檔有沒有列都不影響「是否出過批」。
- 出過批的款只有兩條路回到批次：符合自動重跑條件（有列、所有列 LOAD_FAIL、每列未見下注跡象、出批次數 < 2），或使用者 --rerun。
- 出過批沒有列的款、BET_NOT_PLACED 款永不自動回來，每次輸出都列出。
- 帳本不在、讀不出來、舊格式、結果檔／清單換過 → 退出 2；新 run 目錄第一次出批要 --first-batch。
- 最後有固定 seed 的隨機操作序列性質測試，用獨立預期模型逐批精確比對。
"""
import json
import os
import random
import shutil
import subprocess
import sys
import tempfile
import unittest

# 型態必填（flow_kind 不給預設）：共用的 v2 run-meta
META2 = {"schema_version": 2, "flow_kind": "spin"}
ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), ".."))
MAKE = os.path.join(ROOT, "scripts", "batch", "make_batch.py")
APPEND = os.path.join(ROOT, "scripts", "batch", "append_batch.py")
STATE = "make_batch.state.json"


def run(*args):
    return subprocess.run([sys.executable, *args], capture_output=True, text=True)


class Run:
    """一個 run 目錄：清單、樣板、結果檔、（可選）run-meta、出批帳本。"""
    def __init__(self, n_games=6, rows=None, meta="auto", state="auto", codes=True, tpl="const CODES = __CODES__;\n", counts=None):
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
        if meta == "auto":
            # 只有一種格式：已有結果列／帳本的目錄必須有合格 run-meta 才出得了批。測帳本邏輯的樣本預設帶 META2；
            # 要測「沒有 run-meta」的拒收就明確傳 meta=None（見 test_old_dir_without_run_meta_is_refused）。
            meta = META2 if (rows is not None or isinstance(state, list)) else None
        if meta is not None:
            json.dump(meta, open(os.path.join(self.rd, "run-meta.json"), "w"))
        if rows is not None:
            self.write_rows(rows)
            if state == "auto":
                self.write_state(sorted({r["list_idx"] for r in rows if isinstance(r.get("list_idx"), int)}), counts)
        if isinstance(state, list):
            self.write_state(state, counts)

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

    def write_state(self, issued, counts=None, **kw):
        c = {str(k): 1 for k in issued}
        c.update({str(k): v for k, v in (counts or {}).items()})
        d = {"results": "games.jsonl", "list_fingerprint": self.fp(), "issued_list_idx": issued, "issued_count": c}
        d.update(kw)
        json.dump(d, open(self.state, "w"))

    def issued(self):
        return json.load(open(self.state))["issued_list_idx"]

    def counts(self):
        return {int(k): v for k, v in json.load(open(self.state))["issued_count"].items()}

    def mk(self, *extra, n="3", results=None, lst=None, out=None):
        meta_p = os.path.join(self.rd, "run-meta.json")
        fresh = ((not os.path.exists(meta_p) or getattr(self, "_auto_meta", False)) and not os.path.exists(self.state)
                 and not (os.path.exists(self.games) and os.path.getsize(self.games) > 0))
        if fresh:
            # 全新目錄：型態必填，編排層會先 init_run_meta 再帶 --first-batch（make_batch 對沒有 run-meta 的全新目錄退出 2，見 test_live_fishing_gate）
            if not os.path.exists(meta_p):
                json.dump(META2, open(meta_p, "w"))
                self._auto_meta = True
            if "--first-batch" not in extra:
                extra = ("--first-batch", *extra)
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
    def test_cp950_console_can_print_red_marks(self):
        """繁中 Windows 預設編碼印不出 🔴：不得因此以退出碼 1 收場。"""
        d = self.run_dir()
        self.assertEqual(d.mk(n="3").returncode, 0)
        r = subprocess.run([sys.executable, MAKE, "--list", d.list, "--results", d.games, "--template", d.tpl,
                            "--out", d.out, "-n", "3"], capture_output=True,
                           env={**os.environ, "PYTHONIOENCODING": "cp950"})
        self.assertEqual(r.returncode, 0, r.stderr.decode("utf-8", "replace"))
        self.assertIn("🔴 結果檔不存在", r.stdout.decode("utf-8"))
        self.assertEqual(d.batch(), [4, 5, 6])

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

    def test_auto_rerun_only_for_clean_rows_and_never_for_lost_batches(self):
        """兩態：乾淨 LOAD_FAIL 被自動排回；BNP、沒有列的款、有跡象的款不會。"""
        rows = [row(1, "LOAD_FAIL"), row(2, "BET_NOT_PLACED", bet_debited=False, bet_record_seen=False, before_bal=1000.0, immediate_bal=1000.0, after_bal=1000.0),
                row(4, "LOAD_FAIL", retries=2), row(5, "LOAD_FAIL", bo_gamename="X")]
        d = self.run_dir(rows=rows, meta=META2, state=[1, 2, 3, 4, 5])        # 3 出過批但沒有列
        r = d.mk(n="10")
        self.assertEqual(r.returncode, 0, r.stderr)
        self.assertEqual(d.batch(), [6, 1])                                                # 待跑優先，自動重跑在後；BNP 不自動重跑
        self.assertEqual(d.counts(), {1: 2, 2: 1, 3: 1, 4: 1, 5: 1, 6: 1})
        self.assertIn("自動重跑 [1]", r.stdout)
        self.assertIn("BET_NOT_PLACED 點過下注，扣款可能延後", r.stdout)
        self.assertIn("只代表結果檔的列上未見下注跡象", r.stdout)
        self.assertIn("list_idx [3]", r.stdout)                                           # 沒有列：大聲列出
        self.assertIn("列上有下注跡象或無法判斷：retries", r.stdout)
        self.assertIn("列上有下注跡象或無法判斷：bo_gamename", r.stdout)
        self.assertNotIn("確定沒下注", r.stdout.replace("不代表確定沒下注", ""))
        self.assertNotIn("可重跑", r.stdout)

    def test_auto_rerun_shares_n_with_pending_pending_first(self):
        d = self.run_dir(n_games=6, rows=[row(1, "LOAD_FAIL"), row(2, "LOAD_FAIL")], state=[1, 2])
        r = d.mk(n="3")
        self.assertEqual(d.batch(), [3, 4, 5])                                             # 待跑已佔滿 -n
        self.assertIn("其餘留待下一批", r.stdout)
        d.write_rows([row(3, idx=3), row(4, idx=4), row(5, idx=5)], mode="a")
        r = d.mk(n="3")
        self.assertEqual(d.batch(), [6, 1, 2])

    def test_retry_cap_counts_ledger_not_rows(self):
        d = self.run_dir(n_games=1, rows=[row(1, "LOAD_FAIL")], state=[1], counts={1: 2})  # 帳本記 2 次、結果檔只有 1 列
        r = d.mk(n="1")
        self.assertNotIn(1, d.batch() or [])
        self.assertIn("已達重試上限", r.stdout)
        d2 = self.run_dir(n_games=1, rows=[row(1, "LOAD_FAIL"), row(1, "LOAD_FAIL", idx=2), row(1, "LOAD_FAIL", idx=3)], state=[1], counts={1: 1})
        d2.mk(n="1")                                                                        # 帳本記 1 次、結果檔 3 列：仍可重試
        self.assertIn(1, d2.batch())

    def test_rerun_counts_toward_the_cap(self):
        d = self.run_dir(n_games=1, rows=[row(1, "LOAD_FAIL")], state=[1])
        d.mk("--rerun", "1", n="1")                                                         # 使用者指定重跑，帳本 1→2
        self.assertEqual(d.counts()[1], 2)
        d.write_rows([row(1, "LOAD_FAIL", idx=2)], mode="a")
        r = d.mk(n="1")
        self.assertNotIn(1, d.batch() or [])
        self.assertIn("已達重試上限", r.stdout)

    def test_last_row_status_decides_and_every_row_must_be_clean(self):
        d = self.run_dir(n_games=3, rows=[row(1, "LOAD_FAIL", idx=1), row(1, "STUCK_RECOVERED", idx=2),
                                         row(2, "STUCK_RECOVERED", idx=3), row(2, "LOAD_FAIL", idx=4),
                                         row(3, "BET_UNCONFIRMED", idx=5)], state=[1, 2, 3])
        r = d.mk(n="5")
        self.assertIsNone(d.batch())                                                       # 1 最後狀態不在範圍；2 的舊列不乾淨；3 狀態不在範圍
        self.assertIn("ALL_DONE", r.stdout)

    def test_old_format_load_fail_rows_are_not_auto_rerun(self):
        """歷史腳本寫死的欄位（retries／rounds_attempted／bet）可能代表下注回合：不自動重跑。"""
        old = [row(1, "LOAD_FAIL", rounds_attempted=1, rounds_count=1, bet=0),
               row(2, "LOAD_FAIL", rounds_attempted=3, rounds_count=0, retries=2, after_read_time="2026-01-01 00:00:00"),
               row(3, "LOAD_FAIL", bet=0, bet_debited=None, bet_record_seen=None)]          # 3 只有「bet=0」：視為沒下注值，可重跑
        d = self.run_dir(n_games=3, rows=old, state=[1, 2, 3])
        d.mk(n="5")
        self.assertEqual(d.batch(), [3])

    def test_success_after_auto_rerun_closes_the_game(self):
        d = self.run_dir(n_games=1, meta=META2, state=None)
        d.mk("--first-batch", n="1")
        p = os.path.join(d.rd, "r1.json")
        json.dump([{"list_idx": 1, "code": "C1", "status": "LOAD_FAIL"}], open(p, "w"))
        self.assertEqual(run(APPEND, "--report-dir", d.rd, "--flow-kind", "spin", p).returncode, 0)
        d.mk(n="1")
        self.assertEqual(d.batch(), [1])                                                   # 自動重跑
        json.dump([{"list_idx": 1, "code": "C1", "status": "PASS", "before_bal": 100.0, "after_bal": 90.0, "bet": 10.0,
                    "win": 0, "bet_debited": True, "spin_time": "2026-01-01 00:00:02"}], open(p, "w"))
        self.assertEqual(run(APPEND, "--report-dir", d.rd, "--flow-kind", "spin", p).returncode, 0)
        rows = [json.loads(x) for x in open(d.games)]
        self.assertEqual(rows[-1]["status"], "PASS_ON_RETEST")
        self.assertIn("ALL_DONE", d.mk(n="1").stdout)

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

    def test_all_done_when_every_game_issued_and_prints_held(self):
        rows = [row(1, "LOAD_FAIL", retries=1), row(2), row(3, "STUCK_RECOVERED")]
        d = self.run_dir(n_games=3, rows=rows)
        open(d.out, "w").write("old")
        r = d.mk(n="5")
        self.assertEqual(r.returncode, 0, r.stderr)
        self.assertIn("ALL_DONE", r.stdout)
        self.assertFalse(os.path.exists(d.out))                             # 舊腳本被刪
        self.assertIn("[LOAD_FAIL｜列上有下注跡象或無法判斷：retries", r.stdout)
        self.assertIn("[STUCK_RECOVERED｜最後狀態 STUCK_RECOVERED 不在自動重跑範圍", r.stdout)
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
        d = self.run_dir(n_games=5, rows=rows, meta=META2)
        r = d.mk()
        out = r.stdout
        self.assertIn("自動重跑候選（只代表結果檔的列上未見下注跡象，不代表確定沒下注）共 1 款：list_idx [1]", out)
        self.assertIn("列上有下注跡象或無法判斷：betid", out)
        self.assertIn("列上有下注跡象或無法判斷：bo_gamename", out)
        self.assertIn("BET_NOT_PLACED 點過下注，扣款可能延後；如需重跑由使用者 --rerun 指定", out)
        self.assertIn("list_idx [4, 5]", out)
        self.assertNotIn("確定沒下注", out.replace("不代表確定沒下注", ""))
        self.assertNotIn("可重跑", out)

    def test_old_dir_without_run_meta_is_refused(self):
        """有結果列但沒有 run-meta（舊資料）：一律拒收 exit 2、不寫批次檔、不寫帳本（原本會放行並把 BNP 標「無法判斷」）。"""
        old = self.run_dir(n_games=1, rows=[row(1, "BET_NOT_PLACED", bet_debited=False, bet_record_seen=False)], meta=None)
        r = old.mk()
        self.assertEqual(r.returncode, 2)
        self.assertIn("舊資料", r.stderr)
        self.assertIsNone(old.batch())
        self.assertEqual(old.issued(), [1])                                                 # 帳本沒被動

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
        for kw in (dict(rows=[row(1)], state=None), dict(meta=META2, state=None)):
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
        d2 = self.run_dir(rows=[], state=None, meta=None)                          # 結果檔存在但空
        self.assertEqual(d2.mk().returncode, 0)

    def test_corrupt_old_format_and_malformed_state_are_refused(self):
        d = self.run_dir()
        for label, content, msg in (("壞檔", "{oops", "無法解析"),
                                    ("舊格式", json.dumps({"results": "games.jsonl", "list_fingerprint": d.fp(), "max_idx": 0,
                                                         "list_idx": [1]}), "舊格式"),
                                    ("上一版格式（沒有 issued_count）", json.dumps({"results": "games.jsonl", "list_fingerprint": d.fp(),
                                                                                  "issued_list_idx": [1]}), "舊格式"),
                                    ("型別錯", json.dumps({"results": "games.jsonl", "list_fingerprint": d.fp(),
                                                         "issued_list_idx": ["a"], "issued_count": {"a": 1}}), "無法解析"),
                                    ("次數與帳本不一致", json.dumps({"results": "games.jsonl", "list_fingerprint": d.fp(),
                                                                    "issued_list_idx": [1, 2], "issued_count": {"1": 1}}), "無法解析"),
                                    ("次數 0", json.dumps({"results": "games.jsonl", "list_fingerprint": d.fp(),
                                                         "issued_list_idx": [1], "issued_count": {"1": 0}}), "無法解析")):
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
        d = self.run_dir(meta=META2, rows=[row(1)], state=[1])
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
    META = META2

    def test_missing_stake_mode_is_a_reminder_only(self):
        for meta, warned in ((META2, True), ({**META2, "stake_mode": "lowest"}, False)):
            with self.subTest(warned=warned):
                d = self.run_dir(meta=meta, state=None)
                r = d.mk("--first-batch", n="2")
                self.assertEqual(r.returncode, 0, r.stderr)
                self.assertEqual(d.batch(), [1, 2])
                self.assertEqual("沒有寫 stake_mode" in r.stderr, warned, r.stderr)
                self.assertNotIn("stake_mode", r.stdout)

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


def ok_ret(k, **kw):
    r = dict(list_idx=k, code=f"C{k}", status="PASS", before_bal=1000.0, immediate_bal=990.0, after_bal=990.0, bet=10.0, win=0,
             bet_debited=True, bet_record_seen=None, spin_time=f"2026-12-20 10:00:{k:02d}")
    r.update(kw)
    return r


def lf_ret(k, **kw):
    r = dict(list_idx=k, code=f"C{k}", status="LOAD_FAIL")
    r.update(kw)
    return r


def bnp_ret(k, **kw):
    r = dict(list_idx=k, code=f"C{k}", status="BET_NOT_PLACED", before_bal=1000.0, immediate_bal=1000.0, after_bal=1000.0, bet=10.0,
             bet_debited=False, bet_record_seen=False)
    r.update(kw)
    return r


class AutoRerunOnlyLoadFail(Base):
    """最終雙審後裁示：自動重跑只限 LOAD_FAIL；BET_NOT_PLACED 點過下注後才判，扣款可能延後，只能由使用者 --rerun。"""
    def first(self, n_games, rows):
        d = self.run_dir(n_games=n_games)
        d.mk("--first-batch", n=str(n_games))
        p = os.path.join(d.rd, "ret.json")
        json.dump(rows, open(p, "w"))
        r = run(APPEND, "--report-dir", d.rd, "--flow-kind", "spin", p)
        self.assertEqual(r.returncode, 0, r.stderr)
        return d, r

    def test_bnp_clean_row_is_never_auto_rerun_and_reason_is_printed(self):
        d, _ = self.first(2, [bnp_ret(1), lf_ret(2)])
        r = d.mk(n="5")
        self.assertEqual(d.batch(), [2])                                    # 只有 LOAD_FAIL 回來
        self.assertIn("BET_NOT_PLACED 點過下注，扣款可能延後；如需重跑由使用者 --rerun 指定", r.stdout)
        self.assertIn("list_idx [1]", r.stdout)

    def test_review_repro_next_game_starts_one_bet_short(self):
        """審查重現：BNP 之後下一款起手少一注（扣款延後入帳）；待跑用完後 BNP 不得被自動重派。"""
        d, _ = self.first(3, [ok_ret(1, before_bal=101, immediate_bal=100, after_bal=100, bet=1),
                              bnp_ret(2, before_bal=100, immediate_bal=100, after_bal=100, bet=1, rec_count_before=5, rec_count_after=5),
                              ok_ret(3, before_bal=99, immediate_bal=98, after_bal=98, bet=1)])
        r = d.mk(n="3")
        self.assertIsNone(d.batch())
        self.assertIn("ALL_DONE", r.stdout)

    def test_review_repro_cross_batch_boundary(self):
        d = self.run_dir(n_games=4)
        d.mk("--first-batch", n="2")
        p = os.path.join(d.rd, "r1.json")
        json.dump([ok_ret(1), bnp_ret(2)], open(p, "w"))
        self.assertEqual(run(APPEND, "--report-dir", d.rd, "--flow-kind", "spin", p).returncode, 0)
        d.mk(n="2")
        self.assertEqual(d.batch(), [3, 4])
        json.dump([ok_ret(3, before_bal=990.0, immediate_bal=980.0, after_bal=980.0), ok_ret(4, before_bal=980.0, immediate_bal=970.0, after_bal=970.0)], open(p, "w"))
        self.assertEqual(run(APPEND, "--report-dir", d.rd, "--flow-kind", "spin", p).returncode, 0)
        d.mk(n="2")
        self.assertIsNone(d.batch())                                        # 2 是 BNP：不自動重派

    def test_bnp_with_missing_balances_is_downgraded_and_never_auto(self):
        for name, kw in (("after=null", dict(after_bal=None)), ("immediate=null", dict(immediate_bal=None)),
                         ("before=null", dict(before_bal=None)),
                         ("全 null", dict(before_bal=None, after_bal=None, immediate_bal=None, bet=None))):
            with self.subTest(name):
                d, r = self.first(1, [bnp_ret(1, **kw)])
                st = [json.loads(x)["status"] for x in open(d.games)]
                self.assertEqual(st, ["BET_UNCONFIRMED"], r.stdout)          # 缺席不是證據
                d.mk(n="1")
                self.assertIsNone(d.batch())

    def test_load_fail_keys_append_drops_still_block_auto_rerun_end_to_end(self):
        """S3：append 會丟棄或改寫的鍵（rounds、round、est_win、win_equals_bet），append 看到有跡象、落檔後 make_batch 也必須同結論。"""
        for name, kw, expect_auto in (("乾淨", {}, True), ("game_name（骨架合法欄位）", dict(game_name="zz"), True),
                                      ("rounds=1", dict(rounds=1), False), ("round=1", dict(round=1), False),
                                      ("est_win=5", dict(est_win=5), False), ("win_equals_bet=true", dict(win_equals_bet=True), False),
                                      ("retries=1", dict(retries=1), False), ("rounds_attempted=1", dict(rounds_attempted=1), False)):
            with self.subTest(name):
                d, r = self.first(1, [lf_ret(1, **kw)])
                warned = "make_batch 不會自動重跑它" in r.stdout
                d.mk(n="1")
                self.assertEqual(d.batch() == [1], expect_auto, (name, r.stdout))
                self.assertEqual(warned, not expect_auto, (name, r.stdout))     # append 的警告與實際行為一致

    def test_marker_is_persisted_and_make_batch_never_overrides_trace_to_clean(self):
        d, _ = self.first(2, [lf_ret(1, est_win=5), lf_ret(2)])
        rows = {json.loads(x)["list_idx"]: json.loads(x) for x in open(d.games)}
        self.assertEqual(rows[1]["rerun_marker"], "trace_or_unknown")
        self.assertEqual(rows[2]["rerun_marker"], "no_trace")
        for k in (1, 2):                                                    # 手動把 est_win 之類的痕跡洗掉，落檔標記仍優先
            rows[k].pop("est_win", None)
        with open(d.games, "w") as f:
            for k in (1, 2):
                f.write(json.dumps(rows[k]) + "\n")
        d.mk(n="2")
        self.assertEqual(d.batch(), [2])


class RunnerSuppliedMarker(Base):
    """runner 自帶的 rerun_marker 不得左右判斷：只有 append 對 LOAD_FAIL／BET_NOT_PLACED 列寫入落檔標記。"""
    def first(self, rows):
        d = self.run_dir(n_games=len(rows))
        d.mk("--first-batch", n=str(len(rows)))
        p = os.path.join(d.rd, "ret.json")
        json.dump(rows, open(p, "w"))
        r = run(APPEND, "--report-dir", d.rd, "--flow-kind", "spin", p)
        self.assertEqual(r.returncode, 0, r.stderr)
        return d, [json.loads(x) for x in open(d.games)]

    def test_runner_no_trace_plus_dropped_key_never_auto_reruns(self):
        for key, val in (("round", 1), ("est_win", 5), ("rounds", 1), ("win_equals_bet", True)):
            with self.subTest(key):
                d, rows = self.first([lf_ret(1, rerun_marker="no_trace", **{key: val})])
                self.assertEqual(rows[0]["rerun_marker"], "trace_or_unknown")
                d.mk(n="1")
                self.assertIsNone(d.batch())

    def test_runner_marker_never_lands_on_other_statuses(self):
        pass_row = ok_ret(1, rerun_marker="no_trace")
        unconf = ok_ret(2, bet_debited=None, bet_record_seen=None, rerun_marker="trace_or_unknown")     # 降級成 BET_UNCONFIRMED
        stuck = lf_ret(3, status="STUCK_RECOVERED", rerun_marker="no_trace")
        d, rows = self.first([pass_row, unconf, stuck])
        by = {r["list_idx"]: r for r in rows}
        self.assertEqual(by[2]["status"], "BET_UNCONFIRMED")
        for k in (1, 2, 3):
            self.assertNotIn("rerun_marker", by[k], by[k]["status"])

    def test_runner_marker_on_load_fail_is_replaced_by_append_value(self):
        d, rows = self.first([lf_ret(1, rerun_marker="trace_or_unknown"), lf_ret(2, rerun_marker="no_trace")])
        self.assertEqual([r["rerun_marker"] for r in rows], ["no_trace", "no_trace"])           # 以 append 當下判斷為準（乾淨列）


class R5Leftovers(Base):
    """第五輪攻擊腳本 b.py 的 B5／B6：先前沒有對應測試的兩條。"""
    def test_b5_first_batch_rejected_by_append_then_make_lists_them_loudly(self):
        d = self.run_dir(n_games=6)
        d.mk(n="3")
        p = os.path.join(d.rd, "ret.json")
        json.dump([{"list_idx": 1, "code": "C1", "status": "PASS", "rounds": 2},
                   {"list_idx": 2, "code": "C2", "status": "LOAD_FAIL"}, {"list_idx": 3, "code": "C3", "status": "LOAD_FAIL"}],
                  open(p, "w"))
        self.assertEqual(run(APPEND, "--report-dir", d.rd, "--flow-kind", "spin", p).returncode, 2)      # 整批拒收，結果檔沒有任何列
        r = d.mk(n="3")
        self.assertEqual(r.returncode, 0, r.stderr)
        self.assertEqual(d.batch(), [4, 5, 6])                                     # 1-3 不會被當成待跑重新派
        self.assertIn("🔴 出過批但結果檔沒有列", r.stdout)
        self.assertIn("list_idx [1, 2, 3]", r.stdout)

    def test_b6_repeated_load_fail_is_capped_and_ack_cannot_bypass(self):
        d = self.run_dir(n_games=1)
        d.mk(n="1")
        d.write_rows([row(1, "LOAD_FAIL")])
        r = d.mk(n="1")
        self.assertEqual(d.batch(), [1])                                           # 自動重試上限 1：回來一次
        d.write_rows([row(1, "LOAD_FAIL", idx=2)], mode="a")
        for _ in range(3):                                                         # 原先靠 ack 繞過；旗標已不存在
            r = d.mk(n="1")
            self.assertEqual(r.returncode, 0, r.stderr)
            self.assertIsNone(d.batch())
            self.assertIn("已達重試上限", r.stdout)
        self.assertEqual(d.mk("--ack-missing-batch", "1").returncode, 2)
        d.mk("--rerun", "1")
        self.assertEqual(d.batch(), [1])                                           # 使用者指定才回到批次


class RandomOperations(Base):
    """固定 seed 的隨機操作序列。測試自帶獨立的預期模型（不呼叫工具的判斷函式）：
    ① 非 --rerun 的批次成員必須精確等於「待跑前 n 款＋符合自動重跑條件①-④的款（補滿 n）」；
    ② 出過批的款出現在新批 ⇒ 在本次 --rerun 內，或符合 ①-④；
    ③ 退出 2 當且僅當模型預測會拒絕（無帳本卻有結果列、--first-batch 衝突、--rerun 指到已通過的款），且舊 --out 已刪；
    ④ 帳本只增不減，出批次數與模型逐款相等。"""
    OPS = ["make", "make", "make", "make_rerun", "append_all", "append_all", "append_partial", "append_none", "late_old_append",
           "rename_results", "clear_results", "restore_backup", "delete_state", "copy_results_to_new_dir"]
    KINDS = ["PASS", "LF_CLEAN", "LF_CLEAN", "LF_CLEAN", "LF_DIRTY", "BNP_CLEAN", "BNP_CLEAN", "BNP_DIRTY", "STUCK"]
    AUTO = ("LOAD_FAIL",)
    CLEAN_KEYS = {"idx", "list_idx", "status", "code"}

    @staticmethod
    def mkrow(k, kind, idx):
        r = row(k, {"PASS": "PASS", "LF_CLEAN": "LOAD_FAIL", "LF_DIRTY": "LOAD_FAIL", "BNP_CLEAN": "BET_NOT_PLACED",
                    "BNP_DIRTY": "BET_NOT_PLACED", "STUCK": "STUCK_RECOVERED"}[kind], idx=idx)
        if kind == "LF_DIRTY":
            r["retries"] = 2
        if kind.startswith("BNP"):
            r.update(bet_debited=False, bet_record_seen=(False if kind == "BNP_CLEAN" else None),
                     before_bal=1000.0, immediate_bal=1000.0, after_bal=1000.0)
        return r

    def oracle_clean(self, r):
        st = r.get("status")
        if st == "LOAD_FAIL":
            return set(r) <= self.CLEAN_KEYS
        return False                              # BET_NOT_PLACED 不自動重跑（點過下注、扣款可能延後）

    def read_rows(self, d):
        if not os.path.exists(d.games):
            return {}
        out = {}
        for ln in open(d.games):
            if ln.strip():
                r = json.loads(ln)
                out.setdefault(r["list_idx"], []).append(r)
        return out

    def test_random_sequences(self):
        stats = dict(held_bnp=0, batches=0, auto=0, rerun=0, refused=0, flag_refused=0, held_dirty=0, held_cap=0, lost=0, rerun_refused=0)
        for seed in range(60):
            rnd = random.Random(1000 + seed)
            d = Run(n_games=rnd.randint(4, 9), meta=META2)
            os.unlink(os.path.join(d.rd, "run-meta.json"))      # 一開始是全新目錄；run-meta 由下面的 first-batch 情形覆蓋
            json.dump(META2, open(os.path.join(d.rd, "run-meta.json"), "w"))
            self.addCleanup(d.close)
            count, batches, snapshot, idx = {}, [], None, 0
            for step in range(16):
                op = rnd.choice(self.OPS)
                if op in ("make", "make_rerun"):
                    had_state = os.path.exists(d.state)
                    rows_now = self.read_rows(d)
                    has_rows = any(rows_now.values())
                    if not had_state and not has_rows:
                        count = {}                              # 帳本與結果檔都不在＝等同新的 run（已知限制）
                    rerun = []
                    if op == "make_rerun" and count:
                        rerun = sorted(rnd.sample(sorted(count), rnd.randint(1, min(2, len(count)))))
                    flag = rnd.random() < 0.4
                    args = (("--rerun", ",".join(map(str, rerun))) if rerun else ()) + (("--first-batch",) if flag else ())
                    n = rnd.randint(2, 6)
                    # ---- 預期 ----
                    passed = {k for k, rs in rows_now.items() if any(r["status"] == "PASS" for r in rs)}
                    expect_2 = (not had_state and has_rows) or (not had_state and not flag) \
                        or (flag and (had_state or has_rows)) or bool(set(rerun) & passed)
                    if not had_state and not has_rows and not flag:
                        expect_2 = True                          # 有 run-meta、無帳本、沒帶 --first-batch
                    r = d.mk(*args, n=str(n))
                    if expect_2:
                        stats["refused"] += 1
                        stats["flag_refused"] += int(flag and (had_state or has_rows))
                        stats["rerun_refused"] += int(bool(set(rerun) & passed))
                        self.assertEqual(r.returncode, 2, f"seed={seed} step={step} 應拒絕：{r.stdout}{r.stderr}")
                        self.assertFalse(os.path.exists(d.out), "退出 2 後舊 --out 必須已刪除")
                        continue
                    self.assertEqual(r.returncode, 0, f"seed={seed} step={step}：{r.stderr}")
                    all_games = list(range(1, d.n_games + 1))
                    issued_eff = set(count) | {k for k, rs in rows_now.items() if rs}
                    for k in issued_eff:
                        count.setdefault(k, 1)
                    pending = [k for k in all_games if k not in issued_eff]
                    elig = []
                    for k in all_games:
                        rs = rows_now.get(k)
                        if k not in issued_eff or not rs or k in passed:
                            continue
                        last = max(rs, key=lambda x: x["idx"])
                        if last["status"] in self.AUTO and all(self.oracle_clean(x) for x in rs) and count[k] < 2:
                            elig.append(k)
                        elif last["status"] == "BET_NOT_PLACED":
                            stats["held_bnp"] += 1
                        elif k in issued_eff and last["status"] in self.AUTO and count[k] >= 2 and all(self.oracle_clean(x) for x in rs):
                            stats["held_cap"] += 1
                        elif last["status"] in self.AUTO:
                            stats["held_dirty"] += 1
                    stats["lost"] += len([k for k in issued_eff if not rows_now.get(k)])
                    exp_pending = pending[:n]
                    exp_auto = elig[:max(0, n - len(exp_pending))]
                    exp = exp_pending + exp_auto + [k for k in rerun if k not in exp_pending and k not in exp_auto]
                    b = d.batch() if exp else None
                    self.assertEqual(b, exp if exp else None, f"seed={seed} step={step} 批次與模型不符")
                    for k in (b or []):
                        self.assertTrue(k not in issued_eff or k in rerun or k in elig,
                                        f"seed={seed} step={step}：款 {k} 出過批卻不符 --rerun 或 ①-④")
                    stats["batches"] += bool(b)
                    stats["auto"] += len(exp_auto)
                    stats["rerun"] += len(rerun)
                    for k in (b or []):
                        count[k] = count.get(k, 0) + 1
                    if b:
                        batches.append(list(b))
                    st = {int(k): v for k, v in json.load(open(d.state))["issued_count"].items()}
                    self.assertEqual(st, count, f"seed={seed} step={step} 帳本次數與模型不符（或帳本減少）")
                elif op in ("append_all", "append_partial") and batches:
                    bt = batches[-1]
                    ks = bt if op == "append_all" else bt[: max(1, len(bt) // 2)]
                    rows = []
                    for k in ks:
                        idx += 1
                        rows.append(self.mkrow(k, rnd.choice(self.KINDS), idx))
                    d.write_rows(rows, mode="a")
                elif op == "late_old_append" and len(batches) > 1:
                    idx += 1
                    d.write_rows([self.mkrow(batches[0][0], rnd.choice(self.KINDS), idx)], mode="a")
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
        # 正對照：兩態都量到
        self.assertGreater(stats["batches"], 25, stats)
        self.assertGreater(stats["auto"], 5, stats)           # 乾淨列真的被自動重跑
        self.assertGreater(stats["held_dirty"], 2, stats)     # 有跡象的列沒被重跑
        self.assertGreater(stats["held_bnp"], 3, stats)       # BET_NOT_PLACED 乾淨列沒被自動重跑
        self.assertGreater(stats["held_cap"], 1, stats)       # 達上限的款沒被重跑
        self.assertGreater(stats["lost"], 2, stats)           # 出過批沒有列的款沒被重跑
        self.assertGreater(stats["rerun"], 2, stats)
        self.assertGreater(stats["flag_refused"], 1, stats)
        self.assertGreater(stats["refused"], 3, stats)
        self.assertGreater(stats["rerun_refused"], 0, stats)


class RealAppendInterop(Base):
    """與真的 append_batch 串起來：重試款帶 retest_of，ledger 不受 append 影響。"""
    def test_make_append_make_cycle(self):
        d = self.run_dir(n_games=3)
        d.mk(n="3")
        p = os.path.join(d.rd, "ret.json")
        json.dump([{"list_idx": 1, "code": "C1", "status": "LOAD_FAIL", "bet_debited": None, "bet_record_seen": None},
                   {"list_idx": 2, "code": "C2", "status": "PASS", "before_bal": 100.0, "after_bal": 90.0, "bet": 10.0,
                    "win": 0, "bet_debited": True, "spin_time": "2026-01-01 00:00:02"}], open(p, "w"))
        r = run(APPEND, "--report-dir", d.rd, "--flow-kind", "spin", p)
        self.assertEqual(r.returncode, 0, r.stderr)
        r = d.mk(n="3")
        self.assertEqual(r.returncode, 0, r.stderr)
        self.assertEqual(d.batch(), [1])                                    # 1 乾淨 LOAD_FAIL：自動重跑；3 沒有列：不重派
        self.assertIn("list_idx [3]", r.stdout)
        self.assertIn("🔴 出過批但結果檔沒有列", r.stdout)


if __name__ == "__main__":
    unittest.main()
