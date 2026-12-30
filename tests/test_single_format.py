# -*- coding: utf-8 -*-
"""只有一種格式（schema_version=2）：拿掉 legacy 之後的紅樣本、正對照與 init 預定清單測試。

背景：全庫的 run 都沒有 schema_version，被當 legacy → 所有錯誤只算提醒、rc 恆 0、報告照樣全綠，真人／捕魚紀錄閘門在真實 run 上不啟動。
現在：無 run-meta／缺版本／版本不是 2 ＝ 致命（rc 2）、報告紅、不算全綠；全綠要靠 init_run_meta 寫好版本、型態與預定清單。

自給自足（不 import 其他測試檔），好在拿掉修改前的版本上直接跑：紅樣本在舊版應該是綠（本檔 RedSamples 在舊版會失敗＝證明缺口真的存在）。
fixture 全為合成資料。
"""
import json
import os
import subprocess
import sys
import tempfile
import unittest

ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), ".."))
QA = os.path.join(ROOT, ".claude", "skills", "qa-report")
GEN_QA = os.path.join(QA, "gen_qa_report.py")
GEN_DETAIL = os.path.join(QA, "gen_detail_only.py")
GEN_ART = os.path.join(ROOT, ".claude", "skills", "test-game-brand", "gen_run_artifacts.py")
INIT = os.path.join(ROOT, "scripts", "init_run_meta.py")
VALIDATOR = os.path.join(ROOT, "scripts", "validate_games_jsonl.py")
MAKE = os.path.join(ROOT, "scripts", "batch", "make_batch.py")
sys.path.insert(0, QA)
sys.path.insert(0, os.path.join(ROOT, "scripts"))
import report_common as rc  # noqa: E402
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from _shots import give_shots  # noqa: E402
import validate_games_jsonl as vg  # noqa: E402


def run(script, *args):
    return subprocess.run([sys.executable, script, *args], capture_output=True, text=True, encoding="utf-8")


def jl(p):
    return json.loads(p.stdout.strip().splitlines()[-1])


def live_rows(n=10, seen=True, list_idx=1, with_list_idx=True):
    """真人一輪一列 n 輪（餘額鏈接得上、同一款共用同一個 list_idx）。seen=None＝只有扣款訊號、沒有紀錄證據。"""
    out = []
    for i in range(1, n + 1):
        before = 1000.0 - 10 * (i - 1)
        r = {"idx": i, "name": "TableA", "code": "T1", "nth": 0, "round": i, "status": "PASS",
             "before_bal": before, "immediate_bal": before - 10, "after_bal": before - 10, "delta": -10.0, "bet": 10.0,
             "win": 0.0, "win_equals_bet": False, "bet_debited": True, "bet_record_seen": seen,
             "spin_time": f"2026-01-01 00:00:{i:02d}", "note": ""}
        if with_list_idx:
            r["list_idx"] = list_idx
        out.append(r)
    return out


def spin_rows():
    return [{"idx": 1, "list_idx": 1, "name": "GameA", "code": "G1", "nth": 0, "rounds": 1, "status": "PASS",
             "before_bal": 1000.0, "immediate_bal": 990.0, "after_bal": 990.0, "delta": -10.0, "bet": 10.0, "win": 0.0,
             "win_equals_bet": False, "bet_debited": True, "bet_record_seen": None,
             "spin_time": "2026-01-01 00:00:01", "note": ""}]


class Dir:
    def __init__(self, rows=(), meta=None, glist=None):
        self.tmp = tempfile.TemporaryDirectory()
        self.rd = self.tmp.name
        self.write_rows(rows)
        if meta is not None:
            self.put("run-meta.json", meta)
        if glist is not None:
            self.put("full-game-list.json", glist)

    def put(self, name, obj):
        with open(os.path.join(self.rd, name), "w", encoding="utf-8") as f:
            f.write(obj if isinstance(obj, str) else json.dumps(obj, ensure_ascii=False))

    def write_rows(self, rows):
        with open(os.path.join(self.rd, "games.jsonl"), "w", encoding="utf-8") as f:
            for r in give_shots(self.rd, list(rows)):
                f.write(json.dumps(r, ensure_ascii=False) + "\n")

    def init(self, *args):
        return run(INIT, "--report-dir", self.rd, *args)

    def read(self, name):
        with open(os.path.join(self.rd, name), encoding="utf-8") as f:
            return json.load(f)

    def snap(self):
        out = {}
        for fn in sorted(os.listdir(self.rd)):
            fp = os.path.join(self.rd, fn)
            if os.path.isdir(fp):
                out[fn] = sorted(os.listdir(fp))
                continue
            with open(fp, "rb") as f:
                out[fn] = f.read()
        return out

    def outputs(self):
        """三支產生器（full／simple 兩版 qa、run-summary、detail）：回傳 [(名稱, returncode, json, 文字)]。"""
        res = []
        for variant in ("full", "simple"):
            out = os.path.join(self.rd, f"_qa-{variant}.html")
            p = run(GEN_QA, self.rd, "--variant", variant, "--out", out)
            res.append((f"qa-{variant}", p, _read(out)))
        out = os.path.join(self.rd, "_detail.html")
        res.append(("detail", run(GEN_DETAIL, self.rd, "--out", out), _read(out)))
        p = run(GEN_ART, self.rd)
        res.append(("art", p, _read(os.path.join(self.rd, "run-summary.md"))))
        return res

    def close(self):
        self.tmp.cleanup()


def _read(path):
    if not os.path.exists(path):
        return ""
    with open(path, encoding="utf-8") as f:
        return f.read()


class Base(unittest.TestCase):
    def mk(self, *a, **kw):
        d = Dir(*a, **kw)
        self.addCleanup(d.close)
        return d

    def assertAllRed(self, d, fatal=True):
        """三支產生器都產得出報告（不當掉）、all_green=false、頁面有致命訊息。"""
        for name, p, text in d.outputs():
            self.assertEqual(p.returncode, 0, (name, p.stderr))             # 不當掉
            j = jl(p)
            self.assertFalse(j["all_green"], (name, j))
            if fatal:
                self.assertEqual(j["schema_rc"], 2, name)
                self.assertIsNone(j["schema_profile"], name)
                self.assertIn("致命", text, name)

    def assertAllGreen(self, d):
        for name, p, text in d.outputs():
            self.assertEqual(p.returncode, 0, (name, p.stderr))
            j = jl(p)
            self.assertTrue(j["all_green"], (name, j.get("coverage_reasons"), j.get("schema_errors"), p.stdout[-300:]))
            self.assertEqual(j["schema_rc"], 0, name)
            self.assertNotIn("致命", text, name)


class RedSamples(Base):
    """紅樣本：在拿掉 legacy 之前，這些 run 全是 rc 0／all_green=true（缺口真的存在）；現在全紅。"""

    def test_daily_sop_shape_hand_written_meta_without_version_or_flow_kind(self):
        """每日 SOP 形狀：手寫 run-meta 只有 category 等欄位；10 列真人一輪一列、PASS、只有 bet_debited=true、沒有紀錄證據。"""
        d = self.mk(live_rows(10, seen=None), meta={"category": "live", "brand": "B", "lobby_url": "https://example.invalid/"},
                    glist=[{"idx": 1, "name": "TableA"}])
        v = vg.validate(d.rd)
        self.assertEqual(v["rc"], 2)
        self.assertTrue(vg.blocks_green(v))
        self.assertAllRed(d)
        p = run(VALIDATOR, d.rd)
        self.assertEqual(p.returncode, 2)

    def test_no_run_meta_at_all(self):
        d = self.mk(live_rows(10, seen=None), glist=[{"idx": 1, "name": "TableA"}])
        self.assertEqual(vg.validate(d.rd)["rc"], 2)
        self.assertAllRed(d)

    def test_schema_version_1(self):
        d = self.mk(live_rows(10, seen=None), meta={"schema_version": 1, "flow_kind": "live"}, glist=[{"idx": 1, "name": "TableA"}])
        self.assertEqual(vg.validate(d.rd)["rc"], 2)
        self.assertAllRed(d)

    def test_version_missing_but_flow_kind_present_is_not_silently_new(self):
        """手寫 run-meta 有 flow_kind 沒版本：不得默默當成 2（否則 10 列有效紀錄證據的真人 run 會全綠）。"""
        d = self.mk(live_rows(10, seen=True), meta={"flow_kind": "live"}, glist=[{"idx": 1, "name": "TableA"}])
        self.assertEqual(vg.validate(d.rd)["rc"], 2)
        self.assertAllRed(d)

    def test_valid_v2_with_fake_debit_only_is_red_by_record_gate(self):
        """版本正確但真人列只有扣款訊號：紀錄閘門在真實格式上啟動（這才是這次改動要讓它在真 run 上生效的東西）。"""
        d = self.mk(live_rows(10, seen=None), meta={"schema_version": 2, "flow_kind": "live"}, glist=[{"idx": 1, "name": "TableA"}])
        v = vg.validate(d.rd)
        self.assertEqual(v["rc"], 1)
        self.assertGreaterEqual(v["checks"]["record_gate"]["errors"], 10)
        self.assertAllRed(d, fatal=False)


class PositiveControls(Base):
    """正對照：init 之後的同形狀資料可以全綠（紅樣本的紅確實來自缺版本／缺證據，不是 fixture 本身有問題）。"""

    def test_live_after_init_with_game_all_green_full_and_simple(self):
        d = self.mk()
        r = d.init("--flow-kind", "live", "--game", "TableA")
        self.assertEqual(r.returncode, 0, r.stderr)
        d.write_rows(live_rows(10, seen=True))                 # round 1..10 一款多輪共用 list_idx=1
        self.assertEqual(vg.validate(d.rd)["rc"], 0, vg.validate(d.rd)["checks"])
        self.assertAllGreen(d)

    def test_spin_after_init_with_game_all_green(self):
        d = self.mk()
        self.assertEqual(d.init("--flow-kind", "spin", "--game", "GameA").returncode, 0)
        d.write_rows(spin_rows())
        self.assertAllGreen(d)

    def test_without_game_there_is_no_list_so_not_green(self):
        """不帶 --game ＝沒有預定清單：覆蓋判定擋綠（無清單），輸出提醒。"""
        d = self.mk()
        r = d.init("--flow-kind", "live")
        self.assertEqual(r.returncode, 0, r.stderr)
        self.assertIn("沒有預定清單", r.stdout)
        self.assertFalse(os.path.exists(os.path.join(d.rd, "full-game-list.json")))
        d.write_rows(live_rows(10, seen=True))
        self.assertAllRed(d, fatal=False)
        for name, p, _ in d.outputs():
            self.assertIn("no_list", [x["code"] for x in jl(p)["coverage_reason_codes"]], name)

    def test_planned_list_not_run_is_red(self):
        """init 帶 --game A --game B，只跑 A：B 沒跑到＝不綠（覆蓋缺 list_idx 2）。"""
        d = self.mk()
        self.assertEqual(d.init("--flow-kind", "live", "--game", "TableA", "--game", "TableB").returncode, 0)
        d.write_rows(live_rows(10, seen=True, list_idx=1))
        v = vg.validate(d.rd)
        self.assertEqual(v["rc"], 0)                            # 格式沒問題；擋綠的是覆蓋
        self.assertAllRed(d, fatal=False)
        for name, p, _ in d.outputs():
            j = jl(p)
            self.assertIn("missing", [x["code"] for x in j["coverage_reason_codes"]], name)
        # 對照：兩款都跑到就綠
        rows = live_rows(10, seen=True, list_idx=1)
        b = live_rows(10, seen=True, list_idx=2)
        for i, r in enumerate(b, 11):
            r["idx"], r["name"], r["code"] = i, "TableB", "T2"
            r["spin_time"] = f"2026-01-01 00:01:{i - 10:02d}"
            r["before_bal"] = 900.0 - 10 * (i - 11)
            r["immediate_bal"] = r["after_bal"] = r["before_bal"] - 10
        d.write_rows(rows + b)
        self.assertAllGreen(d)

    def test_rows_without_list_idx_do_not_cover_the_planned_game(self):
        """runner 漏帶 list_idx：預定清單的款算沒跑到（不是靠名稱猜）。"""
        d = self.mk()
        self.assertEqual(d.init("--flow-kind", "live", "--game", "TableA").returncode, 0)
        d.write_rows(live_rows(10, seen=True, with_list_idx=False))
        self.assertAllRed(d, fatal=False)


class InitGameList(Base):
    def test_list_format_is_what_coverage_reads(self):
        d = self.mk()
        self.assertEqual(d.init("--flow-kind", "spin", "--game", "A", "--game", " B ").returncode, 0)
        data = d.read("full-game-list.json")
        self.assertEqual(data, {"games": [{"idx": 1, "name": "A", "nth": 0, "source": "init_run_meta"},
                                {"idx": 2, "name": "B", "nth": 0, "source": "init_run_meta"}]})
        lst = rc.load_game_list(os.path.join(d.rd, "full-game-list.json"))
        self.assertEqual([g["idx"] for g in lst], [1, 2])
        self.assertEqual(rc.lkey(lst[0]["idx"]), 1)

    def test_anchor_written_idempotent_and_conflict(self):
        d = self.mk()
        self.assertEqual(d.init("--flow-kind", "live", "--game", "A", "--game", " B ").returncode, 0)
        self.assertEqual(d.read("run-meta.json")["planned_games"], ["A", "B"])
        before = d.snap()
        self.assertEqual(d.init("--flow-kind", "live", "--game", "A", "--game", "B").returncode, 0)
        self.assertEqual(d.snap(), before)
        d2 = self.mk()
        d2.put("run-meta.json", {"schema_version": 2, "flow_kind": "live", "planned_games": ["X"]})
        before = d2.snap()
        self.assertEqual(d2.init("--flow-kind", "live", "--game", "A").returncode, 2)
        self.assertEqual(d2.snap(), before)
        r = d.init("--flow-kind", "live", "--extra", '{"planned_games":["Z"]}')
        self.assertEqual(r.returncode, 2)
        d3 = self.mk()
        self.assertEqual(d3.init("--flow-kind", "live").returncode, 0)
        self.assertNotIn("planned_games", d3.read("run-meta.json"))

    def test_idempotent_same_list(self):
        d = self.mk()
        self.assertEqual(d.init("--flow-kind", "live", "--game", "A").returncode, 0)
        before = d.snap()
        r = d.init("--flow-kind", "live", "--game", "A")
        self.assertEqual(r.returncode, 0, r.stderr)
        self.assertIn("未改動", r.stdout)
        self.assertEqual(d.snap(), before)

    def test_different_list_is_refused_without_writing(self):
        d = self.mk()
        self.assertEqual(d.init("--flow-kind", "live", "--game", "A").returncode, 0)
        before = d.snap()
        for args in (("--game", "B"), ("--game", "A", "--game", "B"), ("--game", "a")):
            r = d.init("--flow-kind", "live", *args)
            self.assertEqual(r.returncode, 2, args)
            self.assertEqual(d.snap(), before, args)
        self.assertEqual(d.init("--flow-kind", "spin", "--game", "A").returncode, 2)     # flow_kind 衝突照舊拒絕
        self.assertEqual(d.snap(), before)

    def test_conflict_with_foreign_list_file_or_broken_file(self):
        for payload in ('{"source":"unenumerable","games":[]}', "{broken", json.dumps([{"idx": 1, "name": "Other"}])):
            d = self.mk(glist=payload)
            before = d.snap()
            r = d.init("--flow-kind", "live", "--game", "A")
            self.assertEqual(r.returncode, 2, payload)
            self.assertEqual(d.snap(), before, payload)        # 連 run-meta 也沒寫（先驗後寫）
        # 同內容但是頂層 list 寫法：視為相同
        d = self.mk(glist=[{"idx": 1, "name": "A", "nth": 0, "source": "init_run_meta"}])
        self.assertEqual(d.init("--flow-kind", "live", "--game", "A").returncode, 0)

    def test_bad_names_refused(self):
        d = self.mk()
        for args in (("--game", ""), ("--game", "  "), ("--game", "A", "--game", "A")):
            r = d.init("--flow-kind", "live", *args)
            self.assertEqual(r.returncode, 2, args)
            self.assertEqual(sorted(os.listdir(d.rd)), ["games.jsonl"], args)

    def test_game_refused_when_rows_exist_and_no_list_yet(self):
        d = self.mk(live_rows(2), meta={"schema_version": 2, "flow_kind": "live"})
        before = d.snap()
        r = d.init("--flow-kind", "live", "--game", "A")
        self.assertEqual(r.returncode, 2)
        self.assertIn("開跑前", r.stderr)
        self.assertEqual(d.snap(), before)
        self.assertFalse(os.path.exists(os.path.join(d.rd, "full-game-list.json")))

    def test_rerun_of_same_init_mid_run_is_idempotent_even_with_rows(self):
        """段中重跑同一條 init（結果檔已有列、run-meta 與清單都已寫好、內容相同）＝冪等 rc 0、不改任何檔。"""
        d = self.mk()
        self.assertEqual(d.init("--flow-kind", "live", "--game", "TableA").returncode, 0)
        d.write_rows(live_rows(3, seen=True))
        before = d.snap()
        r = d.init("--flow-kind", "live", "--game", "TableA")
        self.assertEqual(r.returncode, 0, r.stderr)
        self.assertEqual(d.snap(), before)
        self.assertEqual(d.init("--flow-kind", "live", "--game", "TableB").returncode, 2)    # 內容不同照舊拒絕
        self.assertEqual(d.snap(), before)


class MakeBatchOldDir(Base):
    def args(self, d, *extra):
        return (MAKE, "--list", os.path.join(d.rd, "full-game-list.json"), "--results", os.path.join(d.rd, "games.jsonl"),
                "--template", os.path.join(d.rd, "t.js.txt"), "--out", os.path.join(d.rd, "out.js"), "--report-dir", d.rd, *extra)

    def test_old_dir_with_ledger_and_rows_but_no_run_meta_is_refused_and_writes_nothing(self):
        """舊目錄＝有帳本、有結果列、沒有 run-meta。fixture 帶帳本，讓「舊資料」這道新閘門自己來拒絕
        （沒帳本的目錄會先被「沒有出批帳本」擋下，那在改前也是 exit 2，沒有鑑別力）。改前這個情境 exit 0 照常出批。"""
        d = self.mk([], meta={"schema_version": 2, "flow_kind": "spin"},
                    glist={"games": [{"idx": 1, "name": "G1", "code": "C1"}, {"idx": 2, "name": "G2", "code": "C2"}]})
        d.put("t.js.txt", "const L = __CODES__;")
        r = run(*self.args(d, "--first-batch", "-n", "1"))
        self.assertEqual(r.returncode, 0, r.stderr)                          # 正對照：有合格 run-meta 時第一批照常出
        d.write_rows([{"idx": 1, "list_idx": 1, "code": "C1", "status": "PASS"}])
        os.unlink(os.path.join(d.rd, "run-meta.json"))                       # 變成舊目錄
        out = os.path.join(d.rd, "out.js")
        os.unlink(out)
        before = d.snap()
        r = run(*self.args(d, "-n", "1"))
        self.assertEqual(r.returncode, 2, (r.stdout, r.stderr))
        self.assertIn("舊資料", r.stderr)
        self.assertNotIn("init_run_meta", r.stderr)                          # 不叫人跑會死路的 init
        self.assertFalse(os.path.exists(out))
        self.assertEqual(d.snap(), before)                                   # 帳本與其他檔位元組不變


class PlanClosedRules(Base):
    """預定清單封閉規則：清單只要有任一項帶 source 鍵就套用——每列必須歸到預定項且名稱相符、不接受確認放行、標記形狀不對就擋。
    每個紅樣本在「沒有這組規則」的版本上都是綠（只比 list_idx、確認欄可轉綠）：用 strict 判定關掉後的對照版本驗證過。"""
    M = "init_run_meta"

    def ent(self, i, name, mark=True, **kw):
        e = {"idx": i, "name": name, "nth": 0}
        if mark:
            e["source"] = self.M
        e.update(kw)
        return e

    def setup(self, rows, glist, kind="live", meta_extra=None):
        meta = {"schema_version": 2, "flow_kind": kind}
        meta.update(meta_extra or {})
        return self.mk(rows, meta=meta, glist={"games": glist})

    def codes_red(self, d, want, expect_in_text=()):
        for name, p, text in d.outputs():
            self.assertEqual(p.returncode, 0, (name, p.stderr))
            j = jl(p)
            self.assertFalse(j["all_green"], name)
            self.assertEqual({x["code"] for x in j["coverage_reason_codes"]}, set(want), name)
            for t in expect_in_text:
                self.assertIn(t, text, (name, t))

    def rows_a(self, n=10):
        return live_rows(n, seen=True)

    # --- 規則 1：每列歸屬 ---
    def test_one_correct_row_plus_nine_without_list_idx(self):
        r = self.rows_a()
        for x in r[1:]:
            x["name"] = "B"
            x.pop("list_idx")
        self.codes_red(self.setup(r, [self.ent(1, "TableA")]), {"plan_unbound_rows"}, ("B",))

    def test_one_correct_row_plus_nine_with_foreign_list_idx(self):
        r = self.rows_a()
        for x in r[1:]:
            x["name"], x["list_idx"] = "B", 2
        self.codes_red(self.setup(r, [self.ent(1, "TableA")]), {"plan_unbound_rows"}, ("B",))

    # --- 規則 2：不接受確認放行 ---
    def test_substitute_with_missing_list_idx_confirmation_still_red(self):
        for with_idx, want in ((False, {"zero_ran", "plan_unbound_rows"}), (True, {"zero_ran", "plan_unbound_rows"})):
            r = spin_rows()
            r[0].update(name="SlotSub", flow_kind="spin", note="替補")
            if with_idx:
                r[0]["list_idx"] = 2
            else:
                del r[0]["list_idx"]
            d = self.setup(r, [self.ent(1, "FishGame")], kind="fishing",
                           meta_extra={"partial_confirmed": {"missing_list_idx": [1], "note": "x"}})
            self.codes_red(d, want, ("FishGame", "SlotSub", "不接受確認放行"))

    def test_no_list_and_list_unusable_confirmations_are_void_for_plan(self):
        dup = [self.ent(1, "TableA"), self.ent(1, "TableA")]
        d = self.setup(self.rows_a(), dup, meta_extra={"partial_confirmed": {"list_unusable": "list_idx_bad"}})
        self.codes_red(d, {"list_idx_bad"})
        bad_idx = [self.ent(1, "TableA"), self.ent(1.5, "TableB")]
        d = self.setup(self.rows_a(), bad_idx, meta_extra={"partial_confirmed": {"list_unusable": "list_idx_bad", "no_list": True}})
        self.codes_red(d, {"list_idx_bad"})

    def test_confirmations_still_work_for_non_plan_lists(self):
        """對照：沒有 source 的清單，確認放行照舊（本次不動既有流程）。"""
        d = self.setup(self.rows_a(), [{"idx": 1, "name": "TableA"}, {"idx": 2, "name": "TableB"}],
                       meta_extra={"partial_confirmed": {"missing_list_idx": [2], "note": "刻意"}})
        for name, p, text in d.outputs():
            self.assertTrue(jl(p)["all_green"], name)

    # --- 規則 3：標記形狀 ---
    def test_partial_marker_misspelled_marker_and_empty_name(self):
        both = self.rows_a(2)
        b = live_rows(2, seen=True, list_idx=2)
        for i, r in enumerate(b, 3):
            r["idx"], r["name"], r["code"] = i, "TableB", "T2"
            r["spin_time"] = f"2026-01-01 00:01:{i:02d}"
            r["before_bal"] = 900.0 - 10 * (i - 3)
            r["immediate_bal"] = r["after_bal"] = r["before_bal"] - 10
        rows = both + b
        self.codes_red(self.setup(rows, [self.ent(1, "TableA"), self.ent(2, "TableB", mark=False)]), {"plan_shape"})
        self.codes_red(self.setup(self.rows_a(), [self.ent(1, "TableA", source="init_run_mata")]), {"plan_shape"})
        empty = self.rows_a()
        for x in empty:
            x["name"] = ""
        self.codes_red(self.setup(empty, [self.ent(1, "")]), {"plan_shape"})
        nonestr = self.rows_a()
        for x in nonestr:
            x.pop("name")
        self.codes_red(self.setup(nonestr, [self.ent(1, None)]), {"plan_shape"})

    # --- 規則 4：報告印比對狀態 ---
    def test_report_prints_comparison_status(self):
        d = self.setup(self.rows_a(), [self.ent(1, "TableA")])
        for name, p, text in d.outputs():
            self.assertTrue(jl(p)["all_green"], name)
            self.assertIn("預定名稱比對：1 項已比對", text, name)
        d2 = self.setup(self.rows_a(), [{"idx": 1, "name": "TableA", "nth": 0}])
        for name, p, text in d2.outputs():
            self.assertIn("預定名稱比對：未套用（清單非 init 寫入）", text, name)

    # --- 規則 5：預定清單忽略 planned_list_idx（含形狀錯），name_mismatch 照報 ---
    def test_name_mismatch_reported_and_planned_list_idx_ignored(self):
        r = self.rows_a()
        for x in r:
            x["name"] = "OtherTable"
        for bad in ("x", [1], [1, 2]):
            d = self.setup(r, [self.ent(1, "TableA")], meta_extra={"planned_list_idx": bad})
            self.codes_red(d, {"name_mismatch"}, ("OtherTable", "已忽略"))

    def test_shape_error_notice_text(self):
        d = self.setup(self.rows_a(), [self.ent(1, "TableA", source="init_run_mata")])
        self.codes_red(d, {"plan_shape"}, ("名稱比對未能完整進行",))

    # --- 規則 7：被重測取代的錯名列仍紅 ---
    def test_retest_replaced_wrong_name_row_still_red(self):
        r = self.rows_a(2)
        r[0].update(status="LOAD_FAIL", name="Wrong", bet_debited=None, bet_record_seen=None)
        r[1].update(status="PASS_ON_RETEST", retest_of=1)
        d = self.setup(r, [self.ent(1, "TableA")])
        for name, p, text in d.outputs():
            self.assertFalse(jl(p)["all_green"], name)
            self.assertIn("name_mismatch", {x["code"] for x in jl(p)["coverage_reason_codes"]}, name)

    def test_correct_plan_with_whitespace_variants_stays_green(self):
        r = self.rows_a()
        for i, x in enumerate(r):
            x["name"] = ["TableA", " TableA", "TableA\u3000", "\tTableA "][i % 4]
        d = self.setup(r, [self.ent(1, " TableA ")])
        for name, p, text in d.outputs():
            self.assertTrue(jl(p)["all_green"], name)


class PlanAnchor(Base):
    """第二錨點 run-meta.planned_games（init --game 寫入）與 planned_list_idx 不得縮小預期範圍。每個紅樣本在錨點／忽略規則之前都是綠。"""
    M = "init_run_meta"

    def ent(self, i, name, mark=True):
        e = {"idx": i, "name": name, "nth": 0}
        if mark:
            e["source"] = self.M
        return e

    def mkd(self, rows, glist, anchor, kind="live", extra=None, raw_glist=False):
        meta = {"schema_version": 2, "flow_kind": kind}
        if anchor is not None:
            meta["planned_games"] = anchor
        meta.update(extra or {})
        gl = glist if (raw_glist or glist is None) else {"games": glist}
        return self.mk(rows, meta=meta, glist=gl)

    def red(self, d, want):
        for name, p, text in d.outputs():
            self.assertEqual(p.returncode, 0, (name, p.stderr))
            j = jl(p)
            self.assertFalse(j["all_green"], name)
            self.assertEqual({x["code"] for x in j["coverage_reason_codes"]}, set(want), name)

    def green(self, d):
        for name, p, text in d.outputs():
            self.assertEqual(p.returncode, 0, (name, p.stderr))
            self.assertTrue(jl(p)["all_green"], name)

    def rows_a(self):
        return live_rows(10, seen=True, list_idx=1)

    # --- M2：planned_list_idx 不得排除預定項 ---
    def test_planned_list_idx_cannot_exclude_planned_item(self):
        r = spin_rows()
        r[0].update(name="SlotSub", flow_kind="spin", note="替補", list_idx=2)
        for planned in ([2], [1], "x"):
            d = self.mkd(r, [self.ent(1, "FishGame"), self.ent(2, "SlotSub")], ["FishGame", "SlotSub"], kind="fishing",
                         extra={"planned_list_idx": planned, "planned_source": "x"})
            self.red(d, {"missing"})
            for name, p, text in d.outputs():
                self.assertIn("FishGame", text, name)

    def test_planned_list_idx_valid_values_stay_green_when_all_run(self):
        a = live_rows(10, seen=True, list_idx=1)
        b = live_rows(10, seen=True, list_idx=2)
        for i, x in enumerate(b, 11):
            x["idx"], x["name"], x["code"] = i, "TableB", "T2"
            x["spin_time"] = f"2026-01-01 00:01:{i - 10:02d}"
            x["before_bal"] = 900.0 - 10 * (i - 11)
            x["immediate_bal"] = x["after_bal"] = x["before_bal"] - 10
        for planned in ([1, 2], [1], [2]):
            d = self.mkd(a + b, [self.ent(1, "TableA"), self.ent(2, "TableB")], ["TableA", "TableB"],
                         extra={"planned_list_idx": planned, "planned_source": "x"})
            self.green(d)
            for name, p, text in d.outputs():
                self.assertIn("已忽略", text, (planned, name))

    # --- S2：錨點 ---
    def test_anchor_positive_controls(self):
        self.green(self.mkd(self.rows_a(), [self.ent(1, "TableA")], ["TableA"]))
        self.green(self.mkd(spin_rows(), [self.ent(1, "GameA")], ["GameA"], kind="spin"))

    def test_anchor_vs_tampered_list(self):
        a = self.rows_a()
        b = [dict(x, name="B") for x in self.rows_a()]
        nolidx = [{k: v for k, v in x.items() if k != "list_idx"} for x in b]
        cases = {
            "D2 清單刪除 + no_list": (a, None, {"partial_confirmed": {"no_list": True, "note": "x"}}),
            "D2b 清單刪除": (a, None, {}),
            "D3 換成不可列舉標記檔": (b, {"source": "unenumerable", "games": []}, {}),
            "D3b 不可列舉 enumerable:false": (b, {"enumerable": False, "note": "n"}, {}),
            "D4 標記被洗掉": (b, [self.ent(1, "TableA", mark=False)], {}),
            "D5 標記洗掉＋缺 list_idx＋確認": (nolidx, [self.ent(1, "TableA", mark=False)],
                                          {"partial_confirmed": {"missing_list_idx": [1]}}),
            "D6 清空 + list_unusable": (a, [], {"partial_confirmed": {"list_unusable": "empty_list"}}),
            "D7 空 games + 頂層 source": (a, {"games": [], "source": self.M}, {}),
            "D8 頂層 source、項目沒標記": (b, {"source": self.M, "games": [self.ent(1, "TableA", mark=False)]}, {}),
            "清單名稱被改成列名": (b, [self.ent(1, "B")], {}),
            "清單順序被換": (a, [self.ent(2, "TableA"), self.ent(1, "TableB")], {}),
        }
        for label, (rows, gl, extra) in cases.items():
            d = self.mkd(rows, gl, ["TableA"], extra=extra, raw_glist=not isinstance(gl, list))
            with self.subTest(label):
                for name, p, text in d.outputs():
                    self.assertEqual(p.returncode, 0, (label, name, p.stderr))
                    j = jl(p)
                    self.assertFalse(j["all_green"], (label, name))
                    self.assertIn("plan_shape", {x["code"] for x in j["coverage_reason_codes"]}, (label, name))

    def test_anchor_without_marked_list_and_bad_anchor_shape(self):
        for anchor in ([], "TableA", [1], [" "], None):
            d = self.mkd(self.rows_a(), [self.ent(1, "TableA")], anchor, extra={"planned_games": anchor})
            self.red(d, {"plan_shape"})

    def test_marked_list_without_anchor_keeps_closed_rules(self):
        self.green(self.mkd(self.rows_a(), [self.ent(1, "TableA")], None))
        b = [dict(x, name="B") for x in self.rows_a()]
        self.red(self.mkd(b, [self.ent(1, "TableA")], None), {"name_mismatch"})

    # --- 端到端：真實 init --game → 寫列 → 破壞 → 產生器 → 紅 ---
    def test_end_to_end_init_then_tamper_is_red(self):
        def fresh():
            d = self.mk()
            self.assertEqual(d.init("--flow-kind", "live", "--game", "TableA").returncode, 0)
            d.write_rows(self.rows_a())
            self.green(d)                                  # 未破壞：綠（正對照）
            return d
        d = fresh()
        os.remove(os.path.join(d.rd, "full-game-list.json"))
        self.red(d, {"plan_shape"})
        d = fresh()
        d.put("full-game-list.json", {"games": [self.ent(1, "TableA", mark=False)]})
        self.red(d, {"plan_shape"})
        d = fresh()
        d.put("full-game-list.json", {"source": "unenumerable", "games": []})
        self.red(d, {"plan_shape"})

    def test_init_refuses_late_anchor_even_with_handwritten_marked_list(self):
        d = self.mk()
        self.assertEqual(d.init("--flow-kind", "live").returncode, 0)        # 無 --game：沒有錨點
        d.write_rows(self.rows_a())
        d.put("full-game-list.json", {"games": [self.ent(1, "TableA")]})     # 事後手寫帶標記清單
        before = d.snap()
        r = d.init("--flow-kind", "live", "--game", "TableA")
        self.assertEqual(r.returncode, 2, (r.stdout, r.stderr))
        self.assertEqual(d.snap(), before)

    def test_init_lost_list_message_when_anchored(self):
        d = self.mk()
        self.assertEqual(d.init("--flow-kind", "live", "--game", "TableA").returncode, 0)
        d.write_rows(live_rows(10, seen=True, list_idx=1))
        os.remove(os.path.join(d.rd, "full-game-list.json"))
        before = d.snap()
        r = d.init("--flow-kind", "live", "--game", "TableA")
        self.assertEqual(r.returncode, 2)
        self.assertIn("清單檔遺失，與 run-meta 錨點對不上，不重建", r.stderr)
        self.assertNotIn("不可事後補", r.stderr)
        self.assertEqual(d.snap(), before)

    def test_init_without_game_reports_existing_plan(self):
        d = self.mk()
        self.assertEqual(d.init("--flow-kind", "live", "--game", "TableA").returncode, 0)
        r = d.init("--flow-kind", "live")
        self.assertEqual(r.returncode, 0)
        self.assertIn("已有預定清單", r.stdout)
        self.assertNotIn("沒有預定清單", r.stdout)

    def test_anchor_key_does_not_change_validator(self):
        d = self.mkd(self.rows_a(), [self.ent(1, "TableA")], ["TableA"])
        d2 = self.mkd(self.rows_a(), [self.ent(1, "TableA")], None)
        v1, v2 = T_validate(d.rd), T_validate(d2.rd)
        self.assertEqual((v1["rc"], v1.get("errors"), v1.get("fatal")), (v2["rc"], v2.get("errors"), v2.get("fatal")))


def T_validate(rd):
    return vg.validate(rd)


class UnenumerableNotesUnchanged(Base):
    """不可列舉＋無錨點：notes／reasons 與 HEAD 6a9e291 逐字相同（期望文字取自 HEAD 實測），不得多出 empty_list 提醒。"""
    def test_notes_and_reasons_same_as_head(self):
        rows = spin_rows()
        base = "清單不可列舉，覆蓋以 post 對帳為準"
        for gl in ([], None):
            for m, want in (({"schema_version": 2}, [base]),
                            ({"schema_version": 2, "partial_confirmed": {"list_unusable": "empty_list"}}, [base]),
                            ({"schema_version": 2, "planned_list_idx": "x"},
                             ["run-meta 的 planned_list_idx 形狀錯（須為非空整數 list，實際 'x'）", base])):
                c = rc.coverage_check(rows, gl, m, unenumerable=True)
                self.assertEqual(c["notes"], want, (gl, m))
                self.assertEqual(c["reasons"], [], (gl, m))
                self.assertFalse(c["blocks"])

    def test_anchored_unenumerable_gets_plan_shape_only(self):
        c = rc.coverage_check(spin_rows(), [], {"schema_version": 2, "planned_games": ["A"]}, unenumerable=True)
        self.assertEqual([x["code"] for x in c["reason_codes"]], ["plan_shape"])


class PlannedNameCheck(Base):
    """預定項目名稱比對：只比 list_idx 時，單項清單＋每列 list_idx=1 恆通過（預定 A、實跑 B 仍全綠）。"""

    def planned(self, kind, *games):
        d = self.mk()
        args = ["--flow-kind", kind]
        for g in games:
            args += ["--game", g]
        self.assertEqual(d.init(*args).returncode, 0)
        return d

    def renamed(self, rows, name):
        for r in rows:
            r["name"] = name
        return rows

    def assertNameMismatch(self, d, planned, actual, codes=("name_mismatch",)):
        for name, p, text in d.outputs():
            self.assertEqual(p.returncode, 0, (name, p.stderr))
            j = jl(p)
            self.assertFalse(j["all_green"], name)
            self.assertEqual({x["code"] for x in j["coverage_reason_codes"]}, set(codes), name)       # 恰好等於，不是「包含」
            self.assertIn(planned, text, name)          # 報告列出預定名
            self.assertIn(actual, text, name)           # 與實際名

    def test_planned_a_ran_as_b_is_red(self):
        d = self.planned("live", "PlannedTable")
        d.write_rows(self.renamed(live_rows(10, seen=True), "OtherTable"))
        self.assertEqual(vg.validate(d.rd)["rc"], 0)            # 格式本身沒問題：擋綠的是覆蓋
        self.assertNameMismatch(d, "PlannedTable", "OtherTable")

    def test_same_name_even_with_surrounding_whitespace_is_green(self):
        d = self.planned("live", "TableA")
        rows = live_rows(10, seen=True)
        for i, r in enumerate(rows):
            r["name"] = ["TableA", " TableA ", "\u3000TableA\u3000", "TableA\t"][i % 4]
        d.write_rows(rows)
        self.assertAllGreen(d)

    def test_internal_difference_is_not_forgiven(self):
        d = self.planned("live", "Table A")
        d.write_rows(self.renamed(live_rows(3, seen=True), "TableA"))      # 去頭尾空白而已，不去內部空白、不轉簡繁
        self.assertNameMismatch(d, "Table A", "TableA")

    def test_one_bad_row_among_many_is_red(self):
        d = self.planned("live", "TableA")
        rows = live_rows(10, seen=True)
        rows[6]["name"] = "TableX"
        d.write_rows(rows)
        self.assertNameMismatch(d, "TableA", "TableX")
        for name, p, text in d.outputs():
            self.assertIn("idx 7", text, name)

    def test_two_item_list_one_wrong_name_is_red_only_for_that_one(self):
        d = self.planned("live", "TableA", "TableB")
        a = live_rows(10, seen=True, list_idx=1)
        b = live_rows(10, seen=True, list_idx=2)
        for i, r in enumerate(b, 11):
            r["idx"], r["name"], r["code"] = i, "TableWrong", "T2"
            r["spin_time"] = f"2026-01-01 00:01:{i - 10:02d}"
            r["before_bal"] = 900.0 - 10 * (i - 11)
            r["immediate_bal"] = r["after_bal"] = r["before_bal"] - 10
        d.write_rows(a + b)
        self.assertNameMismatch(d, "TableB", "TableWrong")
        for name, p, text in d.outputs():
            self.assertNotIn("預定「TableA」", text, name)
        for r in b:                                                    # 對照：B 名稱改對就全綠
            r["name"] = "TableB"
        d.write_rows(a + b)
        self.assertAllGreen(d)

    def test_substitute_game_is_honestly_not_green(self):
        """捕魚（預定 FishGame）進不去、改跑電子替補：列覆寫 flow_kind=spin＋note、名稱不同 → 不綠，報告看得到預定名與替補款名。
        替補款自己的下注驗證照常（這份替補資料本身驗證器 rc=0）。"""
        for with_list_idx in (True, False):
            d = self.planned("fishing", "FishGame")
            rows = spin_rows()
            rows[0].update(name="SlotSub", flow_kind="spin", note="替補款：捕魚進不去，改用電子")
            if not with_list_idx:
                del rows[0]["list_idx"]
            d.write_rows(rows)
            self.assertEqual(vg.validate(d.rd)["rc"], 0, vg.validate(d.rd)["checks"])
            want = {"name_mismatch"} if with_list_idx else {"zero_ran", "plan_unbound_rows"}
            for name, p, text in d.outputs():
                self.assertEqual(p.returncode, 0, (name, p.stderr))
                self.assertFalse(jl(p)["all_green"], (name, with_list_idx))
                self.assertEqual({x["code"] for x in jl(p)["coverage_reason_codes"]}, want, (name, with_list_idx))
                self.assertIn("FishGame", text, (name, with_list_idx))
                self.assertIn("SlotSub", text, (name, with_list_idx))

    def test_lists_not_written_by_init_are_not_name_checked(self):
        """沒有 source=init_run_meta 正面標記的清單（SKILL run mode 抓來的清單、手寫清單）不做名稱比對：
        站點顯示名與清單名可能不同源（全庫實測有清單名與列名不同語言的 run），套用會誤殺。"""
        d = self.mk(live_rows(10, seen=True), meta={"schema_version": 2, "flow_kind": "live"},
                    glist={"games": [{"idx": 1, "name": "PlannedTable", "nth": 0}]})
        self.assertAllGreen(d)
        d2 = self.mk(live_rows(10, seen=True), meta={"schema_version": 2, "flow_kind": "live"},
                     glist={"games": [{"idx": 1, "name": "PlannedTable", "nth": 0, "source": "init_run_meta"}]})
        self.assertAllRed(d2, fatal=False)                         # 同一份資料加上正面標記 → 名稱比對啟動、變紅


class MakeBatchBadVersionDirs(Base):
    """非全新目錄（有帳本＋結果列）的 run-meta 為 v1／缺版本／2.0：make_batch 各 exit 2、帳本不變、不寫 --out；不叫人跑 init。"""

    def test_each_bad_meta_is_refused(self):
        for label, meta in (("v1", {"schema_version": 1, "flow_kind": "spin"}), ("缺版本", {"flow_kind": "spin"}),
                            ("2.0", {"schema_version": 2.0, "flow_kind": "spin"})):
            d = self.mk([], meta={"schema_version": 2, "flow_kind": "spin"},
                        glist={"games": [{"idx": 1, "name": "G1", "code": "C1"}, {"idx": 2, "name": "G2", "code": "C2"}]})
            d.put("t.js.txt", "const L = __CODES__;")
            args = (MAKE, "--list", os.path.join(d.rd, "full-game-list.json"), "--results", os.path.join(d.rd, "games.jsonl"),
                    "--template", os.path.join(d.rd, "t.js.txt"), "--out", os.path.join(d.rd, "out.js"), "--report-dir", d.rd, "-n", "1")
            self.assertEqual(run(*args, "--first-batch").returncode, 0)
            d.write_rows([{"idx": 1, "list_idx": 1, "code": "C1", "status": "PASS"}])
            os.unlink(os.path.join(d.rd, "out.js"))
            d.put("run-meta.json", meta)
            before = d.snap()
            r = run(*args)
            self.assertEqual(r.returncode, 2, (label, r.stdout, r.stderr))
            self.assertFalse(os.path.exists(os.path.join(d.rd, "out.js")), label)
            self.assertEqual(d.snap(), before, label)
            self.assertIn("舊資料" if label == "缺版本" else "開新的 run 目錄", r.stderr, label)
            if label != "缺版本":
                self.assertNotIn("init_run_meta", r.stderr, label)

    def test_append_batch_refuses_2_0_but_accepts_int_2(self):
        script = os.path.join(ROOT, "scripts", "batch", "append_batch.py")
        d = self.mk([], meta={"schema_version": 2.0, "flow_kind": "spin"})
        d.put("r.json", json.dumps([{"list_idx": 1, "code": "C1", "status": "LOAD_FAIL"}]))
        before = d.snap()
        r = run(script, "--report-dir", d.rd, "--flow-kind", "spin", os.path.join(d.rd, "r.json"))
        self.assertEqual(r.returncode, 2, (r.stdout, r.stderr))
        self.assertIn("schema_version", r.stderr)
        self.assertEqual(d.snap(), before)
        ok = self.mk([], meta={"schema_version": 2, "flow_kind": "spin"})        # 正對照：整數 2 照常寫入
        ok.put("r.json", json.dumps([{"list_idx": 1, "code": "C1", "status": "LOAD_FAIL"}]))
        r = run(script, "--report-dir", ok.rd, "--flow-kind", "spin", os.path.join(ok.rd, "r.json"))
        self.assertEqual(r.returncode, 0, (r.stdout, r.stderr))


class MessageSplit(Base):
    def test_zero_rows_says_run_init_and_rows_says_new_dir(self):
        empty = self.mk(meta=None)
        v0 = vg.validate(empty.rd)
        self.assertEqual(v0["rc"], 2)
        self.assertIn("init_run_meta", v0["fatal"])
        self.assertNotIn("舊資料", v0["fatal"])
        full = self.mk(live_rows(2))
        v1 = vg.validate(full.rd)
        self.assertEqual(v1["rc"], 2)
        self.assertNotIn("init_run_meta", v1["fatal"])           # init 對已有列的目錄一定拒絕，不得叫人跑它
        self.assertIn("舊資料", v1["fatal"])
        self.assertIn("開新的 run 目錄", v1["fatal"])
        self.assertEqual(full.init("--flow-kind", "live").returncode, 2)      # 真的是死路：確認提示沒叫錯
        # 版本不對、已有列：同樣分流
        v2 = vg.validate(self.mk(live_rows(2), meta={"schema_version": 1}).rd)
        self.assertNotIn("init_run_meta", v2["fatal"])
        # 0 列但 schema_version=1：init 會因值衝突拒絕（死路），所以同樣不叫人跑 init
        d1 = self.mk([], meta={"schema_version": 1, "flow_kind": "live"})
        self.assertNotIn("init_run_meta", vg.validate(d1.rd)["fatal"])
        self.assertEqual(d1.init("--flow-kind", "live").returncode, 2)
        # 0 列且缺版本：init 會補版本，這條路是通的
        d3 = self.mk([], meta={"flow_kind": "live"})
        self.assertIn("init_run_meta", vg.validate(d3.rd)["fatal"])
        self.assertEqual(d3.init("--flow-kind", "live").returncode, 0)

    def test_report_html_fatal_has_no_repo_paths(self):
        import re
        pat = re.compile(r"\.py\b|docs/|\.claude/|CLAUDE\.md|SKILL\.md|scripts/")
        for rows in ([], live_rows(2)):
            d = self.mk(rows)
            p = run(GEN_QA, d.rd, "--variant", "full", "--out", os.path.join(d.rd, "_q.html"))
            self.assertEqual(p.returncode, 0, p.stderr)
            self.assertEqual(pat.findall(_read(os.path.join(d.rd, "_q.html"))), [])


class SurfaceRemoved(unittest.TestCase):
    def test_no_legacy_surface_left(self):
        for name in ("LEGACY_SKIP", "NEW_SKIP", "LEGACY_NOTE", "decide_profile", "KNOWN_SCHEMA_VERSION"):
            self.assertFalse(hasattr(vg, name), name)
        self.assertNotIn("schema_version_hint", vg.CHECK_IDS)
        p = run(VALIDATOR, "/nonexistent", "--profile", "legacy")
        self.assertNotEqual(p.returncode, 0)
        self.assertIn("unrecognized arguments", p.stderr)


if __name__ == "__main__":
    unittest.main()
