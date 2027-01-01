# -*- coding: utf-8 -*-
"""scripts/pick_stakes.py 測試，以及跟它有關的批次工具、報告與文件。

資料全部是編造的。每一條「拒絕」都有必須擋下的樣本；同一個 run 資料夾不改那個地方時，要能通過。
"""
import contextlib
import io
import json
import os
import re
import shlex
import subprocess
import sys
import tempfile
import unittest
from unittest import mock

ROOT = os.path.abspath(os.path.join(os.path.dirname(os.path.abspath(__file__)), ".."))
SCRIPTS = os.path.join(ROOT, "scripts")
QA = os.path.join(ROOT, ".claude", "skills", "qa-report")
SKILL = os.path.join(ROOT, ".claude", "skills", "test-game-brand")
for folder in (SCRIPTS, os.path.join(SCRIPTS, "checklist"), QA, os.path.join(ROOT, "tests")):
    sys.path.insert(0, folder)

import common  # noqa: E402
import pick_stakes  # noqa: E402
import report_common  # noqa: E402
import validate_games_jsonl as vg  # noqa: E402
from _shots import give_shots  # noqa: E402

PROGRAM = os.path.join(SCRIPTS, "pick_stakes.py")
LOBBY = "https://dev-demo.example.com/lobby"
EIGHTEEN = ["0.20", "0.50", "1", "2", "3", "5", "8", "10", "20", "30", "50", "80", "100", "200", "300", "500", "800", "1,000"]
SMALL = ["1", "2", "5", "10"]  # 只有四種：每款遊戲都會全部抽到


def run(script, *args):
    """另外開一個行程執行，會測到命令列與編碼。"""
    p = subprocess.run([sys.executable, script, *map(str, args)], capture_output=True, cwd=ROOT)
    return p.returncode, p.stdout.decode("utf-8"), p.stderr.decode("utf-8")


def call(*args):
    """在同一個行程執行 pick_stakes.py，回傳（退出碼, 最後一行的 JSON, 標準錯誤）。"""
    out, err = io.StringIO(), io.StringIO()
    with mock.patch("common.setup_io"), contextlib.redirect_stdout(out), contextlib.redirect_stderr(err):
        try:
            code = pick_stakes.main([str(arg) for arg in args])
        except SystemExit as e:  # 命令列參數不對
            code = e.code
    return code, json.loads(out.getvalue().rstrip().split("\n")[-1]), err.getvalue()


class Run:
    """一個暫存的 run 資料夾；記一注就是輸掉整注，餘額跟著減少。meta 的值是 None 就是不寫那個鍵。"""

    def __init__(self, tc, balance=100000.0, **meta):
        folder = tempfile.TemporaryDirectory()
        tc.addCleanup(folder.cleanup)
        self.dir, self.balance, self.rows = folder.name, balance, []
        meta = {"schema_version": 2, "flow_kind": "spin", "lobby_url": LOBBY, "stake_mode": "sample", **meta}
        self.write("run-meta.json", {key: value for key, value in meta.items() if value is not None})

    def path(self, name):
        return os.path.join(self.dir, name)

    def write(self, name, content):
        with open(self.path(name), "w", encoding="utf-8") as f:
            f.write(content if isinstance(content, str) else json.dumps(content, ensure_ascii=False))

    def read(self, name):
        with open(self.path(name), encoding="utf-8") as f:
            return f.read()

    def draws(self):
        return json.loads(self.read("stake-plan.json"))["draws"]

    def files(self):
        """每個檔案的內容；.lock 是空的鎖檔，不算。"""
        return {name: self.read(name) for name in sorted(os.listdir(self.dir)) if name != ".lock"}

    def pick(self, list_idx, stakes=EIGHTEEN, games_left=1, *flags):
        self.write("stakes.json", stakes)
        return call("pick", "--report-dir", self.dir, "--list-idx", list_idx, "--stakes-file", self.path("stakes.json"),
                    "--games-left", games_left, *flags)

    def status(self):
        return call("status", "--report-dir", self.dir)

    def bet(self, list_idx, stake, status="PASS", **over):
        amount = float(stake.replace(",", ""))
        before, self.balance, idx = self.balance, round(self.balance - amount, 2), len(self.rows) + 1
        turn = 1 + sum(row["list_idx"] == list_idx for row in self.rows)
        self.rows.append({
            "idx": idx, "list_idx": list_idx, "code": f"QX{list_idx}", "name": f"遊戲{list_idx}", "round": turn, "status": status,
            "before_bal": before, "immediate_bal": self.balance, "after_bal": self.balance, "delta": -amount, "bet": amount, "win": 0.0,
            "bet_debited": True, "bet_record_seen": None, "win_equals_bet": False,
            "spin_time": f"2026-12-30 00:{idx // 60:02d}:{idx % 60:02d}", "note": "", **over})
        self.save()

    def save(self):
        self.write("games.jsonl", "".join(json.dumps(row, ensure_ascii=False) + "\n" for row in self.rows))

    def play(self, games=5, stakes=EIGHTEEN):
        """每款遊戲抽一次，抽到的都下；回傳每款抽到的。"""
        self.write("full-game-list.json", [{"idx": n, "name": f"遊戲{n}", "nth": 0} for n in range(1, games + 1)])
        picks = []
        for list_idx in range(1, games + 1):
            picks.append(self.pick(list_idx, stakes, games - list_idx + 1)[1]["to_bet"])
            for stake in picks[-1]:
                self.bet(list_idx, stake)
        return picks


def short_of_balance(tc):
    """兩款遊戲都抽到 SMALL 四種；第一款全部下了，第二款剩 10，最高的 10 不夠下。"""
    run_ = Run(tc, balance=36.0)
    run_.write("full-game-list.json", [{"idx": 1, "name": "遊戲1"}, {"idx": 2, "name": "遊戲2"}])
    for list_idx, stakes in ((1, SMALL), (2, SMALL[:3])):
        run_.pick(list_idx, SMALL)
        for stake in stakes:
            run_.bet(list_idx, stake)
    return run_


class Environment(unittest.TestCase):
    def test_marker_means_sampling(self):
        for host in ("dev-demo.example.com", "Demo-STG2.example.com", "uat.example.com"):
            with self.subTest(host):
                self.assertEqual(call("environment", "--host", host)[:2], (0, {"ok": True, "test_environment": True, "stake_mode": "sample"}))

    def test_no_marker_means_lowest_only(self):
        for host in ("www.example.com", "latest.example.com", "demo.example.test"):
            with self.subTest(host):
                self.assertEqual(call("environment", "--host", host)[:2], (0, {"ok": True, "test_environment": False, "stake_mode": "lowest"}))

    def test_anything_but_a_host_is_refused(self):
        for host in ("https://dev-demo.example.com", "dev-demo.example.com:8443", "dev-demo.example.com/lobby", "dev", ""):
            with self.subTest(host):
                code, answer, _ = call("environment", "--host", host)
                self.assertEqual((code, answer["ok"]), (2, False))
                self.assertIn("location.hostname", answer["problems"][0])

    def test_command_line(self):
        code, out, _ = run(PROGRAM, "environment", "--host", "dev-demo.example.com")
        self.assertEqual((code, json.loads(out.split("\n")[-2])["stake_mode"]), (0, "sample"))


class Pick(unittest.TestCase):
    def test_lowest_first_then_a_few_in_screen_texts(self):
        run_ = Run(self)
        code, answer, _ = run_.pick(1, games_left=9)
        self.assertEqual((code, answer["ok"], answer["list_idx"]), (0, True, 1))
        self.assertEqual(answer["picked"][0], "0.20")
        self.assertEqual(len(answer["picked"]), 4)
        self.assertEqual(answer["picked"], [stake for stake in EIGHTEEN if stake in answer["picked"]])
        self.assertEqual(answer["to_bet"], answer["picked"])

    def test_every_draw_is_recorded_with_what_it_was_drawn_from(self):
        run_ = Run(self)
        run_.pick(1, games_left=2)
        run_.bet(1, "0.20")
        picked = run_.pick(2)[1]["picked"]
        first, second = run_.draws()
        self.assertEqual((first["list_idx"], first["covered"], first["games_left"]), (1, [], 2))
        self.assertEqual((second["list_idx"], second["stakes"], second["covered"], second["games_left"], second["picked"]),
                         (2, EIGHTEEN, ["0.2"], 1, picked))
        self.assertEqual(second["seed"], os.path.basename(run_.dir) + "|2")

    def test_five_games_together_cover_every_stake(self):
        picks = Run(self).play(5)
        self.assertEqual({stake for pick in picks for stake in pick}, set(EIGHTEEN))
        for pick in picks:
            self.assertEqual(pick[0], "0.20")
            self.assertLessEqual(len(pick), 6)

    def test_only_verified_stakes_count_as_covered(self):
        """沒有通過的不算下過，後面的遊戲還會抽到；不知道是哪一款遊戲的列也不算。"""
        run_ = Run(self)
        run_.pick(1, SMALL, 2)
        run_.bet(1, "1")
        run_.bet(1, "10", "BET_UNCONFIRMED")
        run_.bet(None, "2")
        run_.pick(2, SMALL)
        self.assertEqual(run_.draws()[1]["covered"], ["1"])

    def test_the_same_game_again_gives_the_same_draw(self):
        run_ = Run(self)
        first = run_.pick(1, games_left=3)[1]["picked"]
        run_.bet(1, first[0])
        run_.bet(1, first[1], "BET_UNCONFIRMED")
        before = run_.read("stake-plan.json")
        for flags in ((), ("--replace",)):
            code, answer, _ = run_.pick(1, [stake.replace(",", "") for stake in EIGHTEEN], 1, *flags)
            self.assertEqual((code, answer["picked"], answer["to_bet"]), (0, first, first[2:]))
        self.assertEqual(run_.read("stake-plan.json"), before)

    def test_a_different_menu_needs_replace(self):
        run_ = Run(self)
        run_.pick(1)
        before = run_.files()
        code, answer, _ = run_.pick(1, ["0.20", "0.50", "0.70"])
        self.assertEqual(code, 2)
        for text in ("1,000", "0.70", "--replace"):
            self.assertIn(text, answer["problems"][0])
        self.assertEqual(run_.read("stake-plan.json"), before["stake-plan.json"])
        self.assertEqual(run_.pick(1, ["0.20", "0.50", "0.70"], 1, "--replace")[1]["picked"], ["0.20", "0.50", "0.70"])
        self.assertEqual(run_.pick(1, ["0.20", "0.50", "0.70"])[1]["picked"], ["0.20", "0.50", "0.70"])
        old, new = run_.draws()
        self.assertEqual((old["stakes"], new["stakes"]), (EIGHTEEN, ["0.20", "0.50", "0.70"]))

    def refused(self, run_, needle, stakes=EIGHTEEN, list_idx=1, games_left=1):
        """必須擋下，而且什麼都沒有寫。"""
        run_.write("stakes.json", stakes)
        before = run_.files()
        code, answer, _ = run_.pick(list_idx, stakes, games_left)
        self.assertEqual((code, answer["ok"]), (2, False))
        self.assertIn(needle, "\n".join(answer["problems"]))
        self.assertEqual(run_.files(), before)

    def test_runs_that_must_not_be_sampled(self):
        for name, meta, needle in (
                ("lowest only", {"stake_mode": "lowest"}, "stake_mode"),
                ("stake_mode missing", {"stake_mode": None}, "stake_mode"),
                ("stake_mode misspelled", {"stake_mode": "Sample"}, "stake_mode"),
                ("no lobby address", {"lobby_url": None}, "lobby_url"),
                ("not a test site", {"lobby_url": "https://www.example.com/lobby"}, "lobby_url"),
                ("marker only in the path", {"lobby_url": "https://www.example.com/dev/test"}, "lobby_url"),
                ("marker only before the @", {"lobby_url": "https://a.test.b@www.example.com/"}, "lobby_url"),
                ("unreadable address", {"lobby_url": "https://[dev.example.com/"}, "lobby_url"),
                ("fishing", {"flow_kind": "fishing"}, "捕魚")):
            with self.subTest(name):
                self.refused(Run(self, **meta), needle)
        for meta in ({}, {"flow_kind": "live"}, {"flow_kind": "other"}, {"lobby_url": "https://demo.stg.example.com:8443/"}):
            with self.subTest(meta):
                self.assertEqual(Run(self, **meta).pick(1)[0], 0)

    def test_every_problem_is_listed_at_once(self):
        code, answer, _ = Run(self, lobby_url=None, flow_kind="fishing").pick(1, ["5", "1"])
        self.assertEqual((code, len(answer["problems"])), (2, 3))

    def test_unusable_stake_lists(self):
        for name, stakes, needle in (
                ("not JSON", "1, 2, 5", "JSON"), ("an object", {"stakes": ["1"]}, "JSON"), ("empty", [], "JSON"), ("numbers", [1, 2], "JSON"),
                ("not a number", ["1", "1K"], "1K"), ("blank", ["", "1"], "「」"), ("zero", ["0", "1"], "「0」"), ("negative", ["-1", "1"], "「-1」"),
                ("high to low", ["1", "5", "2"], "「2」"), ("twice", ["5", "5.00"], "「5.00」")):
            with self.subTest(name):
                self.refused(Run(self), needle, stakes)
        self.assertEqual(Run(self).pick(1, ["5"])[1]["picked"], ["5"])

    def test_missing_files(self):
        run_ = Run(self)
        args = ["pick", "--list-idx", 1, "--games-left", 1]
        code, answer, _ = call(*args, "--report-dir", run_.dir, "--stakes-file", run_.path("none.json"))
        self.assertEqual((code, "none.json" in answer["problems"][0]), (2, True))
        run_.write("stakes.json", ["1"])
        code, answer, _ = call(*args, "--report-dir", run_.path("none"), "--stakes-file", run_.path("stakes.json"))
        self.assertEqual((code, "--report-dir" in answer["problems"][0]), (2, True))
        self.assertFalse(os.path.exists(run_.path("none")))

    def test_counts_start_at_one(self):
        self.refused(Run(self), "--games-left", games_left=0)
        self.refused(Run(self), "--list-idx", list_idx=0)

    def test_unreadable_records(self):
        for name, content in (("run-meta.json", "{"), ("run-meta.json", "[]"), ("games.jsonl", '{"idx": 1\n'), ("stake-plan.json", "{"), ("stake-plan.json", "[]"),
                              ("stake-plan.json", {"draws": [{"list_idx": 1}]}), ("stake-plan.json", {"draws": [{"list_idx": 1, "stakes": ["?"], "picked": ["1"]}]}),
                              ("stake-plan.json", {"draws": [{"list_idx": "1", "stakes": ["1"], "picked": ["1"]}]})):
            with self.subTest(f"{name} {content}"):
                run_ = Run(self)
                run_.write(name, content)
                self.refused(run_, name)

    def test_waits_until_the_other_program_has_written(self):
        run_ = Run(self)
        run_.write("stakes.json", SMALL)
        with common.locked(run_.dir):
            started = subprocess.Popen([sys.executable, PROGRAM, "pick", "--report-dir", run_.dir, "--list-idx", "2", "--stakes-file",
                                        run_.path("stakes.json"), "--games-left", "1"], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
            with self.assertRaises(subprocess.TimeoutExpired):
                started.wait(2)
            run_.write("stake-plan.json", {"draws": [{"list_idx": 1, "stakes": SMALL, "picked": SMALL}]})
        self.assertEqual(started.wait(), 0)
        self.assertEqual([draw["list_idx"] for draw in run_.draws()], [1, 2])

    def test_a_file_that_cannot_be_written(self):
        run_ = Run(self)
        with mock.patch("common.write_json_atomic", side_effect=PermissionError(13, "存取被拒", run_.path("stake-plan.json"))):
            code, answer, _ = run_.pick(1)
        self.assertEqual((code, answer["ok"]), (2, False))
        self.assertIn("stake-plan.json", answer["problems"][0])


class Status(unittest.TestCase):
    def left(self, run_, code=1):
        """還沒做完的各類；同時核對退出碼與 ok。"""
        got, answer, _ = run_.status()
        self.assertEqual((got, answer["ok"]), (code, code == 0), answer)
        return {key: value for key, value in answer.items() if value and key not in ("ok", "problems", "offered", "passed")}

    def test_everything_bet(self):
        run_ = Run(self)
        run_.play(5)
        code, answer, _ = run_.status()
        self.assertEqual((code, answer["ok"], answer["offered"], answer["passed"]), (0, True, 18, 18))
        self.assertEqual(self.left(run_, 0), {})

    def test_nothing_drawn_is_not_complete(self):
        self.assertEqual(self.left(Run(self)), {})

    def test_drawn_but_not_bet(self):
        run_ = Run(self)
        run_.pick(1, SMALL)
        run_.bet(1, "1")
        run_.bet(1, "10")
        self.assertEqual(self.left(run_), {"to_bet": [{"list_idx": 1, "stakes": ["2", "5"]}]})

    def test_bet_but_not_verified(self):
        """沒有通過的另外列，不會跟「還沒下」混在一起：直接再下可能是第二注。"""
        for status in ("BET_UNCONFIRMED", "BET_NOT_PLACED", "BAL_UNREADABLE", "整句中文"):
            with self.subTest(status):
                run_ = Run(self)
                run_.pick(1, SMALL)
                for stake in SMALL[:3]:
                    run_.bet(1, stake)
                run_.bet(1, "10", status)
                self.assertEqual(self.left(run_), {"not_passed": [{"list_idx": 1, "stakes": ["10"]}]})

    def test_conditional_pass_counts_as_bet(self):
        run_ = Run(self)
        run_.pick(1, ["1"])
        run_.bet(1, "1", "PASS_WITH_ANOMALY")
        self.assertEqual(self.left(run_, 0), {})

    def test_retested_row_replaces_the_earlier_one(self):
        run_ = Run(self)
        run_.pick(1, ["1"])
        run_.bet(1, "1", "BET_UNCONFIRMED")
        self.left(run_)
        run_.bet(1, "1", "PASS_ON_RETEST", round=1, retest_of=1)
        self.assertEqual(self.left(run_, 0), {})
        run_.bet(1, "1", "BET_UNCONFIRMED", round=1, retest_of=2)
        self.assertEqual(self.left(run_), {"not_passed": [{"list_idx": 1, "stakes": ["1"]}]})

    def test_a_row_with_several_bets_says_nothing_about_the_stake(self):
        for shape, code in (({"rounds": 5}, 1), ({"rounds": 1}, 0)):
            with self.subTest(shape):
                run_ = Run(self)
                run_.pick(1, ["5"])
                run_.bet(1, "5", round=None, **shape)
                self.assertEqual(run_.status()[0], code)

    def test_a_row_without_a_stake_does_not_count(self):
        for bet in (None, True, "?"):
            with self.subTest(bet):
                run_ = Run(self)
                run_.pick(1, ["1"])
                run_.bet(1, "1", bet=bet)
                self.assertEqual(self.left(run_), {"to_bet": [{"list_idx": 1, "stakes": ["1"]}]})

    def test_played_without_a_draw(self):
        run_ = Run(self)
        run_.pick(1, ["1"])
        run_.bet(1, "1")
        run_.bet(2, "1")
        self.assertEqual(self.left(run_), {"undrawn": [{"list_idx": 2, "stakes": ["1"]}]})
        run_.pick(2, ["1"])
        self.assertEqual(self.left(run_, 0), {})

    def test_played_without_a_draw_in_one_row(self):
        """一列記了好幾注，看不出下過哪幾種：還是要列出來。"""
        run_ = Run(self)
        run_.pick(1, ["1"])
        run_.bet(1, "1")
        run_.bet(2, "5", round=None, rounds=5)
        self.assertEqual(self.left(run_), {"undrawn": [{"list_idx": 2, "stakes": []}]})

    def test_played_without_a_draw_and_not_verified(self):
        """沒有抽過、下了也沒有通過：先列成沒有通過，不能叫人直接再下。載入失敗、沒有下注的不算。"""
        run_ = Run(self)
        run_.pick(1, ["1"])
        run_.bet(1, "1")
        run_.bet(2, "1", "LOAD_FAIL", bet=None)
        run_.bet(3, "1", "LOAD_FAIL", bet=0)
        self.assertEqual(self.left(run_, 0), {})
        run_.bet(2, "1", "BET_UNCONFIRMED")
        self.assertEqual(self.left(run_), {"not_passed": [{"list_idx": 2, "stakes": ["1"]}]})
        run_.bet(2, "2")
        self.assertEqual(self.left(run_), {"not_passed": [{"list_idx": 2, "stakes": ["1"]}], "undrawn": [{"list_idx": 2, "stakes": ["2"]}]})

    def test_stakes_no_game_has_bet(self):
        """--games-left 報多了，後面沒有遊戲可以抽：抽到的都下了，還是有沒下過的，分給第一款遊戲。"""
        run_ = Run(self)
        for list_idx in (1, 2):
            for stake in run_.pick(list_idx, games_left=9)[1]["to_bet"]:
                run_.bet(list_idx, stake)
        rest = [stake for stake in EIGHTEEN if float(stake.replace(",", "")) not in [row["bet"] for row in run_.rows]]
        self.assertEqual(self.left(run_), {"never_bet": [{"list_idx": 1, "stakes": rest}]})
        for stake in rest:
            run_.bet(1, stake)
        self.assertEqual(self.left(run_, 0), {})

    def test_a_stake_only_one_game_offers(self):
        run_ = Run(self)
        run_.pick(1, ["1"])
        run_.write("stake-plan.json", {"draws": run_.draws() + [{"list_idx": 2, "stakes": ["1", "7"], "picked": ["1"]}]})
        run_.bet(1, "1")
        run_.bet(2, "1")
        self.assertEqual(self.left(run_), {"never_bet": [{"list_idx": 2, "stakes": ["7"]}]})
        run_.bet(2, "7", "BET_UNCONFIRMED")
        self.assertEqual(self.left(run_), {"not_passed": [{"list_idx": 2, "stakes": ["7"]}]})

    def test_not_enough_balance_for_a_stake_no_game_has_bet(self):
        """每一種都要下過：餘額不夠、沒有一款遊戲下過的也不算做完，儲值補下以後才算。"""
        run_ = Run(self, balance=18.0)
        run_.pick(1, SMALL)
        for stake in SMALL[:3]:
            run_.bet(1, stake)
        self.assertEqual(run_.balance, 10.0)  # 剛好等於最高的投注額：下了就把餘額用完，也不下
        self.assertEqual(self.left(run_), {"over_balance": [{"list_idx": 1, "stakes": ["10"]}]})
        run_.balance = 1000.0
        run_.bet(1, "10")
        self.assertEqual(self.left(run_, 0), {})

    def test_not_enough_balance_is_only_listed_when_another_game_has_bet_it(self):
        run_ = short_of_balance(self)
        self.assertEqual(self.left(run_, 0), {"over_balance": [{"list_idx": 2, "stakes": ["10"]}]})
        run_.bet(1, "1", win=10.0, after_bal=19.0)  # 別款遊戲贏了，現在餘額夠了：變成還沒下
        self.assertEqual(self.left(run_), {"to_bet": [{"list_idx": 2, "stakes": ["10"]}]})

    def test_the_balance_while_that_game_was_played_counts(self):
        """玩那款遊戲時餘額夠、漏下的，後來餘額變少也不能說成餘額不夠。"""
        run_ = Run(self)
        run_.pick(1, SMALL)
        run_.bet(1, "1")
        run_.bet(1, "2")
        run_.balance = 19.0
        run_.pick(2, SMALL)
        for stake in SMALL:
            run_.bet(2, stake)
        self.assertEqual(self.left(run_), {"to_bet": [{"list_idx": 1, "stakes": ["5", "10"]}]})

    def test_not_enough_balance_where_no_game_drew_it(self):
        run_ = Run(self, balance=6.0)
        run_.write("stake-plan.json", {"draws": [{"list_idx": 1, "stakes": ["1", "7"], "picked": ["1"]}]})
        run_.bet(1, "1")
        self.assertEqual(self.left(run_), {"over_balance": [{"list_idx": 1, "stakes": ["7"]}]})

    def test_balance_never_read_means_not_bet(self):
        run_ = Run(self)
        run_.pick(1, ["1", "2"])
        run_.bet(1, "1", after_bal=None)
        self.assertEqual(self.left(run_), {"to_bet": [{"list_idx": 1, "stakes": ["2"]}]})

    def test_last_balance_that_was_read_counts(self):
        run_ = Run(self, balance=8.0)
        run_.pick(1, SMALL)
        run_.bet(1, "1")
        run_.bet(1, "2", "BAL_UNREADABLE", after_bal=None)
        self.assertEqual(self.left(run_), {"to_bet": [{"list_idx": 1, "stakes": ["5"]}], "not_passed": [{"list_idx": 1, "stakes": ["2"]}],
                                           "over_balance": [{"list_idx": 1, "stakes": ["10"]}]})

    def test_stakes_dropped_by_a_new_list_stay_visible(self):
        """重抽時清單變短，拿掉的投注額要看得見，不能就這樣算全部下過；也不能說成是餘額不夠。"""
        run_ = Run(self, balance=9.0)
        run_.pick(1, SMALL)
        run_.bet(1, "1")
        run_.bet(1, "2")
        run_.pick(1, SMALL[:2], 1, "--replace")
        self.assertEqual(self.left(run_, 0), {"removed": [{"list_idx": 1, "stakes": ["5", "10"]}]})
        run_.bet(1, "5", "BET_UNCONFIRMED")
        self.assertEqual(self.left(run_), {"not_passed": [{"list_idx": 1, "stakes": ["5"]}], "removed": [{"list_idx": 1, "stakes": ["10"]}]})

    WRONG = {"win_read": {"immediate_bal": None, "after_bal": 999.0},  # 下注前 1,000，寫了下 10，其實只扣 1
             "win_not_read": {"win": None, "win_equals_bet": None, "est_win": 9.0, "immediate_bal": 999.0, "after_bal": 999.0},
             "lost_more_than_the_stake": {"win": None, "win_equals_bet": None, "est_win": -10.0, "immediate_bal": None, "after_bal": 980.0}}
    FINE = {"lost": {},
            "won": {"win": 30.0, "after_bal": 1020.0},
            "one_cent_off": {"after_bal": 990.01},
            "payout_came_before_the_first_reading": {"win": 5.0, "immediate_bal": 995.0, "after_bal": 995.0, "bet_debited": None, "bet_record_seen": True},
            "win_not_read": {"win": None, "win_equals_bet": None, "est_win": 9.0, "after_bal": 999.0},
            "taken_later": {"win": None, "win_equals_bet": None, "est_win": 9.0, "immediate_bal": 1000.0, "after_bal": 999.0,
                            "bet_debited": None, "bet_record_seen": True},
            "no_balance_read": {"before_bal": None, "immediate_bal": None, "after_bal": None, "bet_debited": None, "bet_record_seen": True},
            "balance_before_the_bet_not_read": {"before_bal": None, "delta": None}}

    def ten_after_one(self, over, **meta):
        """可以選 1 和 10，兩種都標了通過；下 10 的那一注，讀到的餘額照 over。"""
        run_ = Run(self, balance=1001.0, **meta)
        run_.pick(1, ["1", "10"])
        run_.bet(1, "1")
        run_.bet(1, "10", **over)
        return run_

    def test_amount_that_the_balance_contradicts(self):
        """投注額沒有調成功：寫了 10，餘額的變化不是 10，就不能算下過 10。"""
        for name, over in self.WRONG.items():
            with self.subTest(name):
                run_ = self.ten_after_one(over)
                self.assertEqual(self.left(run_), {"amount_unclear": [{"list_idx": 1, "stakes": ["10"]}]})
                run_.pick(2, ["1", "10"])
                self.assertEqual(run_.draws()[1]["covered"], ["1"])
                self.assertEqual(run_.pick(1, ["1", "10"])[1]["to_bet"], [])  # 還沒查清楚，不能叫人直接再下
        for name, over in self.FINE.items():
            with self.subTest(name):
                self.assertEqual(self.left(self.ten_after_one(over), 0), {})

    def test_amount_corrected_after_checking_the_record(self):
        run_ = self.ten_after_one(self.WRONG["win_read"])
        run_.rows[1]["bet"] = 1.0  # 查了投注紀錄，那一注其實是 1
        run_.save()
        self.assertEqual(self.left(run_), {"to_bet": [{"list_idx": 1, "stakes": ["10"]}]})
        run_.balance = 999.0
        run_.bet(1, "10")
        self.assertEqual(self.left(run_, 0), {})

    def test_amount_of_live_games_is_left_to_the_record(self):
        """真人以投注紀錄為準，餘額的變化對不上不算。"""
        self.assertEqual(self.left(self.ten_after_one(self.WRONG["win_read"], flow_kind="live"), 0), {})
        self.assertEqual(self.left(self.ten_after_one({**self.WRONG["win_read"], "flow_kind": "live"}), 0), {})
        self.left(self.ten_after_one({**self.WRONG["win_read"], "flow_kind": "spin"}, flow_kind="live"), 1)

    def test_amount_unclear_in_a_game_without_a_draw(self):
        run_ = self.ten_after_one(self.WRONG["win_read"])
        plan = run_.draws()
        plan[0]["list_idx"] = 2
        run_.write("stake-plan.json", {"draws": plan})
        for stake in ("1", "10"):
            run_.bet(2, stake)
        run_.bet(1, "5", "BET_UNCONFIRMED")
        self.assertEqual(self.left(run_), {"undrawn": [{"list_idx": 1, "stakes": ["1"]}], "amount_unclear": [{"list_idx": 1, "stakes": ["10"]}],
                                           "not_passed": [{"list_idx": 1, "stakes": ["5"]}]})

    def test_problems_name_the_games(self):
        run_ = Run(self)
        run_.pick(1, SMALL)
        run_.bet(1, "1")
        code, answer, err = run_.status()
        self.assertIn("遊戲1", "".join(answer["problems"]))
        self.assertIn("2、5、10", "".join(answer["problems"]))
        self.assertIn("遊戲1", err)

    def test_refused_when_the_run_is_not_sampled_or_unreadable(self):
        for mode, needle in (("lowest", "只下最低"), (None, "沒有寫"), ("Sample", "Sample")):
            with self.subTest(mode):
                code, answer, _ = Run(self, stake_mode=mode).status()
                self.assertEqual((code, len(answer["problems"])), (2, 1))
                self.assertIn(needle, answer["problems"][0])
        run_ = Run(self)
        run_.write("games.jsonl", "{\n")
        self.assertEqual(run_.status()[0], 2)

    def test_command_line(self):
        run_ = Run(self)
        run_.pick(1, SMALL)
        run_.bet(1, "1")
        code, out, err = run(PROGRAM, "status", "--report-dir", run_.dir)
        self.assertEqual((code, json.loads(out.rstrip().split("\n")[-1])["to_bet"]), (1, [{"list_idx": 1, "stakes": ["2", "5", "10"]}]))
        self.assertIn("遊戲1", err)


class BatchTools(unittest.TestCase):
    """批次工具一款遊戲只記一列，抽測時不能用。"""

    def make(self, run_):
        run_.write("list.json", [{"idx": 1, "name": "遊戲1", "code": "QX1"}])
        run_.write("runner.tpl.js", "const games = __CODES__;")
        return run(os.path.join(SCRIPTS, "batch", "make_batch.py"), "--list", run_.path("list.json"), "--results", run_.path("games.jsonl"),
                   "--template", run_.path("runner.tpl.js"), "--out", run_.path("batch.js"), "--first-batch")

    def append(self, run_):
        run_.write("result.json", [{"list_idx": 1, "code": "QX1", "list_name": "遊戲1", "status": "PASS", "before_bal": 100.0, "after_bal": 99.0,
                                    "bet": 1.0, "win": 0.0, "bet_debited": True, "bet_record_seen": None, "spin_time": "2026-01-01 00:00:01"}])
        return run(os.path.join(SCRIPTS, "batch", "append_batch.py"), "--report-dir", run_.dir, run_.path("result.json"))

    def test_sampled_runs_are_refused(self):
        for mode in ("sample", "Lowest"):
            for tool, output in ((self.make, "batch.js"), (self.append, "games.jsonl")):
                with self.subTest(f"{mode} {output}"):
                    run_ = Run(self, stake_mode=mode)
                    code, _, err = tool(run_)
                    self.assertEqual(code, 2)
                    self.assertIn("stake_mode", err)
                    self.assertFalse(os.path.exists(run_.path(output)))

    def test_one_bet_per_game_is_accepted(self):
        for mode in ("lowest", None):
            for tool, output in ((self.make, "batch.js"), (self.append, "games.jsonl")):
                with self.subTest(f"{mode} {output}"):
                    run_ = Run(self, stake_mode=mode)
                    code, _, err = tool(run_)
                    self.assertEqual(code, 0, err)
                    self.assertTrue(os.path.exists(run_.path(output)))


class Reports(unittest.TestCase):
    """四種報告的開頭都看得到投注額測到哪裡；還有沒下的就不算全綠。"""

    def shoot(self, run_):
        """還沒有 screenshots 的列補上有效截圖（每列必附截圖才能全綠）。"""
        run_.rows = give_shots(run_.dir, run_.rows)
        run_.save()

    def reports(self, run_, shoot=True):
        """{報告: (all_green, 內容)}"""
        if shoot:
            self.shoot(run_)
        found = {}
        for name, script, *args in (("summary", os.path.join(SKILL, "gen_run_artifacts.py")),
                                    ("detail", os.path.join(QA, "gen_detail_only.py"), "--out", run_.path("detail.html")),
                                    ("full", os.path.join(QA, "gen_qa_report.py"), "--variant", "full", "--out", run_.path("full.html")),
                                    ("simple", os.path.join(QA, "gen_qa_report.py"), "--variant", "simple", "--out", run_.path("simple.html"))):
            code, out, err = run(script, run_.dir, *args)
            self.assertEqual(code, 0, err)
            found[name] = (json.loads(out.rstrip().split("\n")[-1])["all_green"], run_.read(args[-1] if args else "run-summary.md"))
        return found

    def expect(self, run_, green, *texts):
        for name, (all_green, content) in self.reports(run_).items():
            with self.subTest(name):
                self.assertEqual(all_green, green)
                for text in texts:
                    self.assertIn(text, content)

    def played(self, *stakes, **run_args):
        """一款遊戲，SMALL 四種都抽到，下了 stakes 這幾種。"""
        run_ = Run(self, **run_args)
        run_.write("full-game-list.json", [{"idx": 1, "name": "遊戲1"}])
        run_.pick(1, SMALL)
        for stake in stakes:
            run_.bet(1, stake)
        return run_

    def test_all_stakes_bet(self):
        run_ = self.played(*SMALL)
        self.shoot(run_)
        self.assertEqual(vg.validate(run_.dir)["rc"], 0)
        self.expect(run_, True, "可以選的有 4 種，下過 4 種")

    def test_sampled_rows_need_screenshots(self):
        """抽到的都下了，但有一注沒附截圖：只被截圖證據擋下；附齊就全綠。"""
        run_ = self.played(*SMALL)
        self.shoot(run_)
        kept = run_.rows[2].pop("screenshots")
        run_.save()
        found = vg.validate(run_.dir)
        self.assertTrue(found["stakes"]["ok"], found["stakes"])
        self.assertEqual((found["error_count"], found["checks"]["screenshot_evidence"]["errors"]), (1, 1))
        self.assertTrue(report_common.not_green_reason(found, {}).startswith("截圖證據不合格 1 項"))
        for name, (all_green, _) in self.reports(run_, shoot=False).items():
            with self.subTest(name):
                self.assertFalse(all_green)
        run_.rows[2]["screenshots"] = kept
        run_.save()
        for name, (all_green, _) in self.reports(run_, shoot=False).items():
            with self.subTest(name):
                self.assertTrue(all_green)

    def test_a_stake_is_left(self):
        run_ = self.played("1", "2", "5")
        self.expect(run_, False, "可以選的有 4 種，下過 3 種", "抽到了還沒有下", "遊戲1")
        self.assertRegex(self.reports(run_)["full"][1], "不算全綠：投注額抽測")

    def test_colour_and_label_follow_the_result(self):
        """還沒下完是紅色、寫明不算全綠；都下過、只有餘額不夠的是黃色；都下過是灰色。"""
        for run_, colour, label, ending in ((self.played(*SMALL[:3]), vg._RED, "警示", "（不算全綠）"),
                                            (self.played(*SMALL[:3], balance=18.0), vg._RED, "警示", "（不算全綠）"),
                                            (short_of_balance(self), vg._YELLOW, "提醒", ""),
                                            (self.played(*SMALL), vg._GREY, "提醒", "")):
            with self.subTest(f"{label}{ending}"):
                found = vg.validate(run_.dir)
                first = found["stakes"]["lines"][0] + ending
                self.assertIn(f'<div style="{colour}">{first}<', vg.banner_html(found))
                self.assertIn(f"- [{label}] {first}", vg.banner_md(found))
                self.assertIn(first, vg.render_text(found).split("\n"))

    def test_no_draw_at_all(self):
        run_ = self.played(*SMALL)
        os.remove(run_.path("stake-plan.json"))
        self.expect(run_, False, "還沒有任何一款遊戲抽過投注額")

    def test_unreadable_plan(self):
        run_ = self.played(*SMALL)
        run_.write("stake-plan.json", "{")
        self.expect(run_, False, "stake-plan.json")

    def test_a_stake_nobody_could_afford_is_not_green(self):
        self.expect(self.played("1", "2", "5", balance=18.0), False, "可以選的有 4 種，下過 3 種", "餘額不夠", "儲值")

    def test_not_enough_balance_is_shown_without_blocking(self):
        self.expect(short_of_balance(self), True, "可以選的有 4 種，下過 4 種", "餘額不夠")

    def test_amount_that_the_balance_contradicts_is_not_green(self):
        run_ = self.played("1", "2", "5")
        run_.bet(1, "10", win=None, win_equals_bet=None, est_win=9.0, immediate_bal=run_.balance - 1, after_bal=run_.balance - 1)
        self.expect(run_, False, "可以選的有 4 種，下過 3 種", "餘額的變化對不上")

    def test_lowest_only_says_so(self):
        """固定下 1,000 也沒有資料能證明是不是最低注：不說只下了最低的，全綠照舊。"""
        for stake in ("1", "1,000"):
            with self.subTest(stake):
                run_ = self.played(stake, stake_mode="lowest")
                self.expect(run_, True, "看不出是不是最低注，請看調注截圖（1 款遊戲）", "較高的投注額沒有抽測")
                self.assertNotIn("只下最低的投注額，", self.reports(run_)["summary"][1])

    def test_lowest_only_with_several_rounds_or_games(self):
        """同一種下好幾輪、每款遊戲最低的不同，都還是只下最低的。"""
        run_ = self.played("1", "1", stake_mode="lowest")
        run_.write("full-game-list.json", [{"idx": 1, "name": "遊戲1"}, {"idx": 2, "name": "遊戲2"}])
        run_.bet(2, "5")
        self.expect(run_, True, "看不出是不是最低注，請看調注截圖（2 款遊戲）")
        self.assertEqual(len(vg.validate(run_.dir)["stakes"]["lines"]), 1)

    def test_lowest_only_but_more_was_bet(self):
        """只下最低的時候，同一款遊戲有兩種投注額、或標了不是最低的，不能說只下了最低的。"""
        for name, stakes, status, amounts in (("two amounts", ("1", "1,000"), "PASS", "1.00、1,000.00"),
                                              ("marked", ("5",), "PASS_BET_NOT_MINIMUM", "5.00")):
            with self.subTest(name):
                run_ = self.played(stake_mode="lowest")
                for stake in stakes:
                    run_.bet(1, stake, status)
                self.expect(run_, False, "應該只下最低的投注額", f"「遊戲1」 {amounts}")
                self.assertNotIn("看不出是不是最低注", self.reports(run_)["summary"][1])

    def test_lowest_only_leaves_out_what_is_not_one_stake(self):
        """捕魚一列是整場合計、其他型態每種玩法的最低注不同、沒有下成的：都不拿來比。"""
        for name, meta, over, why in (("fishing", {"flow_kind": "fishing"}, {"round": None, "rounds": 1}, "捕魚一列是整場合計"),
                                      ("other", {"flow_kind": "other"}, {}, "其他型態每種玩法的最低注不同"),
                                      ("several rounds in one row", {}, {"round": None, "rounds": 5}, "一列合併多輪"),
                                      ("not placed", {}, {"status": "BET_NOT_PLACED"}, "沒有下成")):
            with self.subTest(name):
                run_ = Run(self, stake_mode="lowest", **meta)
                run_.bet(1, "1", **{key: value for key, value in over.items() if key != "status"})
                run_.bet(1, "5", **over)
                found = vg.validate(run_.dir)["stakes"]
                self.assertTrue(found["ok"])
                placed = name == "not placed"      # 這一種只有第二列沒下成，第一列照樣可以比
                self.assertIn("（1 款遊戲）" if placed else "沒有可以比投注額的列，看不出是不是最低注", found["lines"][0])
                skipped = 1 if placed else 2
                self.assertEqual(found["lines"][1], f"另有 {skipped} 列不比投注額：{why} {skipped} 列")
        run_ = Run(self, stake_mode="lowest", flow_kind="live")
        run_.bet(1, "1")
        run_.bet(1, "5")
        self.assertFalse(vg.validate(run_.dir)["stakes"]["ok"])

    def test_lowest_only_says_what_was_recorded_when_there_is_no_amount(self):
        """沒記下注金額不等於沒下成：照觀測到的說。"""
        run_ = Run(self, stake_mode="lowest")
        run_.bet(1, "1")
        run_.bet(2, "1", bet=None)
        run_.bet(3, "1", bet=0)
        self.assertEqual(vg.validate(run_.dir)["stakes"]["lines"][1], "另有 2 列不比投注額：沒有記下注金額 2 列")

    def test_unclear_way_of_betting_is_not_green(self):
        """忘了寫、或寫錯 stake_mode：可能只測了最低的，不能算全綠。"""
        for mode in (None, "Sample"):
            with self.subTest(mode):
                self.expect(self.played("1", stake_mode=mode), False, "stake_mode")

    def test_runs_from_before_sampling_stay_the_same(self):
        """還沒有抽測的時候測的，沒有 stake_mode：下過注的列都早於上線日，報告照舊（有沒有站點網址都一樣）。"""
        for lobby in (LOBBY, None):
            with self.subTest(lobby=lobby):
                run_ = self.played(stake_mode=None, lobby_url=lobby)
                run_.bet(1, "1", spin_time="2026-12-28 23:59:59")
                run_.bet(1, "1", spin_time="2026-12-28T23:59:59")
                self.expect(run_, True)
                self.assertIs(vg.validate(run_.dir)["stakes"], None)
                self.assertNotIn("投注額", "".join(vg.banner_md(vg.validate(run_.dir))))

    def test_no_stake_mode_is_not_green_without_proof_it_is_old(self):
        """沒寫 stake_mode、下過注的列看不出全是上線前的：沒有站點網址也不略過。"""
        for name, times in (("new", ("2026-12-30 00:00:00",)), ("first day", ("2026-12-29 00:00:00",)),
                            ("first day in another time zone", ("2026-12-29T07:00:00+08:00",)),
                            ("one new", ("2026-12-28 00:00:00", "2026-12-30 00:00:00")), ("one without time", ("2026-12-28 00:00:00", None)),
                            ("time only", ("12:00:00",)), ("garbage", ("0000",))):
            for lobby in (LOBBY, None):
                with self.subTest(name, lobby=lobby):
                    run_ = Run(self, stake_mode=None, lobby_url=lobby)
                    for spin_time in times:
                        run_.bet(1, "1", spin_time=spin_time)
                    found = vg.validate(run_.dir)["stakes"]
                    self.assertFalse(found["ok"])
                    self.assertIn("沒有寫 stake_mode", found["lines"][0])

    def test_a_new_row_without_an_amount_is_not_old(self):
        """下注列都是舊的，但有一列（沒記注額的通過列）是上線後測的：不豁免。"""
        for kind in ("spin", "fishing"):
            with self.subTest(kind):
                run_ = Run(self, stake_mode=None, flow_kind=kind)
                run_.bet(1, "1", spin_time="2026-12-20 10:00:00")
                run_.bet(2, "1", bet=None, spin_time="2026-12-30 10:00:00")
                self.assertFalse((vg.validate(run_.dir)["stakes"] or {"ok": True})["ok"])

    def test_no_stake_mode_and_nothing_bet(self):
        """全部載入失敗、沒有任何下注列：看其他列的時間。"""
        for name, spin_time, old in (("old", "2026-12-28 10:00:00", True), ("new", "2026-12-30 10:00:00", False), ("no time", None, False)):
            with self.subTest(name):
                run_ = Run(self, stake_mode=None)
                run_.bet(1, "1", "LOAD_FAIL", bet=None, spin_time=spin_time)
                run_.bet(2, "1", "LOAD_FAIL", bet=None, spin_time=None)
                found = vg.validate(run_.dir)["stakes"]
                self.assertEqual(found is None, old, found)

    def test_the_command_in_the_message_fills_it_in(self):
        """訊息裡的補寫指令照抄就能用。"""
        run_ = self.played("1", stake_mode=None)
        line = vg.validate(run_.dir)["stakes"]["lines"][1]
        self.assertIn("sample或lowest擇一", line)     # 沒有預設值：照抄不改會被 init 擋下
        command = shlex.split(line[line.index("python3 "):].split("；或直接")[0].replace("sample或lowest擇一", "lowest"))
        done = subprocess.run([sys.executable, *command[1:]], capture_output=True, text=True, encoding="utf-8", cwd=ROOT)
        self.assertEqual(done.returncode, 0, done.stderr)
        self.expect(run_, True, "看不出是不是最低注")

    def test_the_command_keeps_the_path_and_flow_kind(self):
        """路徑有空白與引號、型態不是 spin：指令照樣能用。"""
        folder = tempfile.TemporaryDirectory(prefix="run dir 'q\" ")
        self.addCleanup(folder.cleanup)
        meta_path = os.path.join(folder.name, "run-meta.json")
        meta = {"schema_version": 2, "flow_kind": "fishing"}
        with open(meta_path, "w", encoding="utf-8") as f:
            json.dump(meta, f)
        line = vg.stake_result(folder.name, meta, [])["lines"][1]
        for text in ("repo 根", '直接在 run-meta.json 加上 "stake_mode"'):
            self.assertIn(text, line)
        command = shlex.split(line[line.index("python3 "):].split("；或直接")[0].replace("sample或lowest擇一", "sample"))
        done = subprocess.run([sys.executable, *command[1:]], capture_output=True, text=True, encoding="utf-8", cwd=ROOT)
        self.assertEqual(done.returncode, 0, done.stderr)
        with open(meta_path, encoding="utf-8") as f:
            self.assertEqual(json.load(f), {**meta, "stake_mode": "sample"})

    def test_no_command_until_flow_kind_is_fixed(self):
        for meta in ({}, {"flow_kind": "slot"}, {"flow_kind": ["spin"]}):
            with self.subTest(meta=meta):
                lines = vg.stake_result("x", meta, [])["lines"]
                self.assertNotIn("init_run_meta", "".join(lines))
                self.assertIn("先修好", lines[1])
                self.assertIn("flow_kind", lines[1])

    def test_a_wrong_value_is_not_sent_to_init(self):
        """寫錯的值 init 不會覆蓋，不能叫人跑 init。"""
        for value in ("Sample", ""):
            with self.subTest(value=value):
                lines = vg.validate(self.played("1", stake_mode=value).dir)["stakes"]["lines"]
                self.assertNotIn("init_run_meta", "".join(lines))
                self.assertIn("run-meta.json", lines[0])


class InitStakeMode(unittest.TestCase):
    """init 只收 sample／lowest：寫錯的值它之後不會覆蓋，當場擋下。"""

    def init(self, value):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        done = subprocess.run([sys.executable, os.path.join(ROOT, "scripts", "init_run_meta.py"), "--report-dir", folder.name,
                               "--flow-kind", "spin", "--extra", json.dumps(value), "--game", "遊戲1"],
                              capture_output=True, text=True, encoding="utf-8")
        return done, sorted(os.listdir(folder.name))

    def test_only_the_two_values(self):
        for value in ("lowset", "Sample", "LOWEST", " lowest", "", None, True, 1, ["sample"], {"a": 1}):
            with self.subTest(value=value):
                done, files = self.init({"stake_mode": value})
                self.assertEqual((done.returncode, files), (2, []), done.stderr)
                self.assertIn("stake_mode", done.stderr)
        for extra in ({"stake_mode": "sample"}, {"stake_mode": "lowest"}, {"brand": "x"}):
            with self.subTest(extra=extra):
                done, files = self.init(extra)
                self.assertEqual((done.returncode, files), (0, ["full-game-list.json", "run-meta.json"]), done.stderr)


class Docs(unittest.TestCase):
    """文件裡的指令要跟程式相同。"""

    FILES = ("CLAUDE.md", "README.md", ".claude/skills/test-game-brand/SKILL.md", ".claude/agents/game-batch-runner.md",
             ".claude/agents/brand-calibrator.md", "docs/architecture-plan.md", "docs/batch-script-skeleton.md", "docs/mac-dryrun-checklist.md",
             "brands/_schema.yaml", "brands/_template.yaml")
    REPLACED = ("npx playwright install", "現場最低注為準", "畫面的最低注為準", "半互動", "先跑 `calibrate <brand>`")  # 改規則以前的說法

    def texts(self):
        for name in self.FILES:
            with open(os.path.join(ROOT, name), encoding="utf-8") as f:
                yield name, f.read()

    def test_every_command_is_accepted(self):
        seen = set()
        for name, text in self.texts():
            for command in re.findall(r"python3 scripts/pick_stakes\.py ((?:environment|pick|status)[^`\n]*)", text):
                with self.subTest(f"{name}: {command}"):
                    args = shlex.split(re.sub(r"<[^>]*>", "1", command).replace("[--replace]", "--replace"))
                    seen.add((name.rsplit("/")[-1], pick_stakes.build_parser().parse_args(args).action))
        self.assertLessEqual({("CLAUDE.md", "environment"), ("SKILL.md", "environment"), ("SKILL.md", "status"), ("game-batch-runner.md", "pick")}, seen)

    def test_calibrator_can_switch_to_the_tab_a_game_opens(self):
        with open(os.path.join(ROOT, ".claude", "agents", "brand-calibrator.md"), encoding="utf-8") as f:
            self.assertRegex(f.read(), r"(?m)^tools: .*\bmcp__playwright__browser_tabs\b")

    def test_runner_knows_every_field_it_is_given(self):
        """SKILL 派發時帶的，runner 的「輸入」要寫怎麼用。"""
        with open(os.path.join(ROOT, ".claude", "agents", "game-batch-runner.md"), encoding="utf-8") as f:
            inputs = f.read().split("## 你會收到的輸入")[1].split("\n## ")[0]
        skill = dict(self.texts())[".claude/skills/test-game-brand/SKILL.md"]
        for field in ("games_left", "stakes", "rounds_per_game", "expected_start_balance"):
            with self.subTest(field):
                self.assertRegex(inputs, rf"(?m)^- `{field}`")
                self.assertRegex(skill, rf"`{field}`")

    def test_runner_marks_a_bet_that_is_not_the_lowest(self):
        """一款遊戲只下一注時沒有別的可以比，程式只能從狀態知道下的不是最低的。"""
        runner = dict(self.texts())[".claude/agents/game-batch-runner.md"]
        self.assertRegex(runner, r"`lowest` 時點下注後才發現實際下的比最低的高：[^。]*`PASS_BET_NOT_MINIMUM`[^。]*停下回報")

    def test_every_kind_of_stake_left_is_explained(self):
        skill = dict(self.texts())[".claude/skills/test-game-brand/SKILL.md"].split("### 6.6")[1].split("\n### ")[0]
        for kind in {**pick_stakes.LEFT, **pick_stakes.TOLD}:
            self.assertIn(f"`{kind}`", skill)

    def test_no_file_still_has_the_old_rule(self):
        for name, text in self.texts():
            for old in self.REPLACED:
                self.assertNotIn(old, text, name)

    def test_browser_is_installed_with_the_version_mcp_uses(self):
        for name in ("README.md", "docs/mac-dryrun-checklist.md"):
            self.assertIn("npx -y @playwright/mcp@latest install-browser chromium", dict(self.texts())[name])


if __name__ == "__main__":
    unittest.main()
