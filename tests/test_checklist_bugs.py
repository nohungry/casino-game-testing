# -*- coding: utf-8 -*-
"""bugs.py、bug_records.py 與 bug_rules.py：哪些問題確定、說明怎麼寫、寫在 Buglist 的哪幾格、登記以後又有變化。

表單、站點、遊戲商全部是編造的，不連網路。要驗證命令列與編碼的用 run()，其他的在同一個行程裡執行。
每一種不能登記的情況，都有必須擋下的樣本與應該通過的樣本。
"""

import os, sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from checklist_samples import *  # noqa: E402,F403
import bug_rules  # noqa: E402
import bugs  # noqa: E402
import build_snapshot  # noqa: E402
import checks_validate  # noqa: E402
import common  # noqa: E402
import plan_approve  # noqa: E402
import states  # noqa: E402

GID = "14"
MOTION, NAME, VENDOR, PICTURE = "電子/測試內容/遊戲動畫#1", "電子/測試內容/廠商名稱#1", "電子/測試內容/廠商入口圖#1", "電子/測試內容/遊戲入口圖#1"
KEY = "甲:" + MOTION
HEAD = ["編號", "日期", "站點", "類型", "遊戲商", "問題說明", "圖片/影片", "處理狀態", "測試站複現", "trello卡片連結", "備註"]
LISTED = [
    ["1", "2026/12/20", "示範站", "前台畫面", "甲", "甲 G9 說明頁打開是空白的", "甲_01.png", "已修復", "可複現", "", ""],
    ["2", "2026/12/21", "示範站", "遊戲", "乙", "乙 載入時停在一半", "", "", "可複現", "", ""],
    ["3", "2026/12/21", "示範站", "投注相關", "甲", "甲 G9 派彩以後餘額沒有更新\n注單號：N9\n下注帳號 member01，注單日期 2026/12/21", "", "", "可複現", "", ""],
]
BLANK = [[""] * len(HEAD) for _ in range(8)]
STILL = "轉軸停著，沒有轉動的效果"
MOVING = {"looked_at": "轉軸", "seen": STILL}
FOLDER = {"id": "FOLDER0001"}
PLAN_CHANGED = plan_approve.LABELS["plan_changed"]  # 說法是 plan_approve.py 的
# 這一版拿掉的程式：登記 Bug 不能再用到它們
GONE = {"bets", "bet_rules", "bet_checks", "bills", "judges", "judge_base", "judge_reports", "facts", "facts_status", "facts_report", "setting_rules", "page_capture", "clicks"}


def at(game=None):
    return {"game": game, "entrance": None}


class Registering(unittest.TestCase):
    """一次測試的一站（SITES 可以有好幾站），每個測試開始時沒有任何結果與 Bug 紀錄。PLAN 是計畫裡跟樣本不同的地方（mk_plan 的參數），PLATFORM 是電腦版或手機版。"""

    SITES, PLAN, PLATFORM = ("示範站",), {}, "PC"
    LOGS = ("checks.jsonl", "audit.jsonl", "plan-changes.jsonl", "findings.jsonl", "bugs.jsonl")

    @classmethod
    def setUpClass(cls):
        owner = unittest.TestCase()
        cls.addClassCleanup(owner.doCleanups)
        root, cls.home = temp_dir(owner), temp_dir(owner)
        cls.sessions = []
        for label in cls.SITES:
            session, _ = std_session(owner, home=cls.home, env_text=GOOD_ENV.replace("示範站", label))
            cls.sessions.append(shutil.move(session, os.path.join(root, "checklist-" + label)))
        listed = [{"site": label, "folder": "checklist-" + label, "browser": "playwright"} for label in cls.SITES]
        for session in cls.sessions:
            rewrite(session, lambda info: info.update(platform=cls.PLATFORM, run={"id": "1", "order": "one_by_one", "sessions": listed}), "session.json")
            mk_plan(session, platform=cls.PLATFORM, **cls.PLAN)
            approve(owner, session, cls.home)
        cls.session = cls.sessions[0]

    def setUp(self):
        for session in self.sessions:
            for name in self.LOGS:
                if os.path.exists(os.path.join(session, name)):
                    os.remove(os.path.join(session, name))
            for name in ("fill", "bug-images"):
                shutil.rmtree(os.path.join(session, name), True)
        if os.path.exists(os.path.join(self.home, "declined-bugs.json")):
            os.remove(os.path.join(self.home, "declined-bugs.json"))
        self.list()

    # ---- 測到的結果 ----

    def saw(self, game=None, item=MOTION, verdict="fail", observed=MOVING, session=None):
        """寫一筆結果，回傳它的截圖。"""
        session = session or self.session
        self.assertEqual(add_row(self, session, item, platform=self.PLATFORM, verdict=verdict, observed=observed, target=at(game)).returncode, 0)
        return jsonl(session, "checks.jsonl")[-1]["evidence"][0]["path"]

    def reviewed(self, state="agree", session=None):
        """還沒複查的結果全部複查完。"""
        session = session or self.session
        done = {line["row_sha256"] for line in jsonl(session, "audit.jsonl")}
        for row in checks_validate.validate(session)["rows"]:
            if row["row_sha256"] not in done:
                reading = row["verdict"] if state == "agree" else "pass" if row["verdict"] == "fail" else "fail"
                common.append_jsonl(os.path.join(session, "audit.jsonl"), {"seq": row["seq"], "row_sha256": row["row_sha256"], "state": state, "reading": reading, "seen": "看到…",
                                                                          "reason": "", "package": 1, "planted": 2, "ts": common.now_ts()})

    def certain(self, game="G1", session=None, **kw):
        """同一個對象看到兩次，也複查過；回傳第一張截圖。"""
        shot = self.saw(game, session=session, **kw)
        self.saw(game, session=session, **kw)
        self.reviewed(session=session)
        return shot

    def ruling(self, verdict, *target, item=MOTION, session=None):
        self.done("checks_append.py", "ruling", "--session", session or self.session, "--item", item, "--provider", "甲", *target, "--verdict", verdict, stdin="測試人員說的")

    def declined_earlier(self, **over):
        """別次測試決定過不登記的一筆。"""
        said = {"provider": "甲", "item_hash": None, "texts": ["轉軸沒有轉動效果"], "quote": "這是遊戲本來的樣子", "at": "2026-12-01 10:00:00"}
        write_json(os.path.join(self.home, "declined-bugs.json"), {"schema": 1, "bugs": [{**said, **over}]})

    def item_hash(self):
        return build_snapshot.index_items(load(self.session, "lists", "test-list.json"))[MOTION]["hash"]

    # ---- 執行 ----

    def do(self, script, *args, stdin=None):
        return call(script, *args, stdin=stdin, home=self.home)

    def done(self, script, *args, stdin=None):
        """應該成功；回傳最後一行。"""
        r = self.do(script, *args, stdin=stdin)
        self.assertEqual(r.returncode, 0, r.stdout + r.stderr)
        return last_json(r)

    def bug(self, action, *args, file=None, stdin=None, session=None, expect=0):
        if file is not None:
            path = os.path.join(temp_dir(self), "request.json")
            write_json(path, file)
            args = (*args, "--file", path)
        r = self.do("bugs.py", action, "--session", session or self.session, *args, stdin=stdin)
        self.assertEqual(r.returncode, expect, r.stdout + r.stderr)
        return r

    def refused(self, why, action, *args, **kw):
        """必須擋下，說明裡要有 why，而且什麼都沒有寫。"""
        before = self.written_files()
        r = self.bug(action, *args, expect=2, **kw)
        self.assertRegex(r.stderr, why)
        self.assertEqual(self.written_files(), before)
        return last_json(r)["problems"]

    def written_files(self):
        found = {}
        for session in self.sessions:
            for folder, _, names in os.walk(session):
                found.update({os.path.join(folder, name): read_bytes(os.path.join(folder, name)) for name in names if name != ".lock"})
        path = os.path.join(self.home, "declined-bugs.json")
        return {**found, path: read_bytes(path) if os.path.exists(path) else None}

    def candidates(self, provider="甲", session=None):
        return {one["key"]: one for one in last_json(self.bug("propose", "--provider", provider, session=session))["candidates"]}

    def state(self, key=KEY):
        """一個問題現在的（狀態, 說明）；沒有列出來是 None。"""
        one = self.candidates().get(key)
        return one and (one["state"], one["why"])

    # ---- 表單 ----

    def list(self, *rows, head=HEAD, blank=BLANK, nums=None, gid=GID, name="buglist"):
        """Buglist 分頁現在的樣子，存成擷取檔；沒有給 rows 就是原本那三筆。"""
        put_capture(self, os.path.join(self.session, "lists", "raw"), name, [head, *(rows or LISTED), *blank], nums, gid=gid)

    def write(self, key=KEY, **over):
        """寫一筆說明；沒有給的用可以通過的值。"""
        request = {"key": key, "type": "遊戲", "text": "轉軸沒有轉動的效果", "shots": [evidence(self.session)], **over}
        return last_json(self.bug("write", "--before", "buglist", file={name: value for name, value in request.items() if value is not None}))

    def not_written(self, why, key=KEY, **over):
        request = {"key": key, "type": "遊戲", "text": "轉軸沒有轉動的效果", "shots": [evidence(self.session)], **over}
        return self.refused(why, "write", "--before", "buglist", file={name: value for name, value in request.items() if value is not None})

    def rows(self, folder=FOLDER, expect=0):
        with mock.patch("bugs.image_folder", return_value=folder):
            return self.bug("rows", "--before", "buglist", expect=expect)

    def batch(self, n=1):
        """第 n 批要寫的格子與寫完應該顯示的格子：{位置: 內容}。"""
        found = load(self.session, "fill", f"batch-{n}.json")
        return tuple({common.a1(cell["row"], cell["col"]): cell["value"] for cell in found[part]} for part in ("cells", "recomputed"))

    def pasted(self, n=1, change=lambda rows: rows, args=(), stdin=None):
        """照第 n 批寫進表單（圖片也插好），重新讀取、核對，再記下來；回傳 done 的最後一行。"""
        before, batch = load(self.session, "fill", f"before-{n}.json"), load(self.session, "fill", f"batch-{n}.json")
        rows = dict(zip(before["nums"], (list(row) for row in before["rows"])))
        for cell in batch["cells"] + batch["recomputed"]:
            rows[cell["row"]][cell["col"] - 1] = cell["value"]
        self.shown = change(list(rows.values()))
        put_capture(self, os.path.join(self.session, "lists", "raw"), "buglist", self.shown, before["nums"], gid=GID)
        self.done("sheet_batch.py", "check", "--session", self.session, "--batch", str(n), "--after", "buglist", *args, stdin=stdin)
        return last_json(self.bug("done", "--batch", str(n)))

    def drop(self, n, *rows):
        """第 n 批不寫了；rows 是表單現在的樣子（跟寫之前相同）。"""
        self.list(*rows)
        self.done("sheet_batch.py", "drop", "--session", self.session, "--batch", str(n), "--after", "buglist")

    def edit(self, **cells):
        """登記以後，有人改了表單上的幾格，例如 edit(D5="PC/MB")，再重新讀取；沒有給就只是重新讀取。"""
        for position, value in cells.items():
            self.shown[int(position[1:]) - 1][ord(position[0]) - ord("A")] = value
        put_capture(self, os.path.join(self.session, "lists", "raw"), "buglist", self.shown, gid=GID)

    def left(self, n):
        """第 n 批不寫了，表單跟寫之前相同。"""
        self.edit()
        self.done("sheet_batch.py", "drop", "--session", self.session, "--batch", str(n), "--after", "buglist")
        return last_json(self.bug("done", "--batch", str(n)))

    def registered(self, **over):
        """遊戲動畫在 G1 確定未通過，而且已經登記成第 4 號。"""
        self.certain()
        self.write(**over)
        self.rows()
        return self.pasted()


class Certain(Registering):
    """哪些問題確定、可以登記。"""

    def test_seen_twice_and_reviewed(self):
        shot = self.certain()
        one = self.candidates()[KEY]
        self.assertEqual((one["state"], one["games"], one["sites"], one["label"]), ("to_write", ["G1"], ["示範站"], "遊戲動畫"))
        self.assertEqual((one["seen"][0]["text"], one["seen"][0]["shots"][0]), (f"轉軸：{STILL}", common.absolute(os.path.join(self.session, shot))))
        self.assertEqual((set(one), set(one["seen"][0])), ({"key", "label", "state", "why", "games", "sites", "other_sites", "seen", "changed"}, {"site", "target", "text", "shots", "why"}))

    def test_seen_once(self):
        self.saw("G1")
        self.reviewed()
        state, why = self.state()
        self.assertEqual(state, "to_do")
        self.assertIn("只看到一次", why)
        self.not_written("只看到一次")

    def test_not_reviewed(self):
        for games in (("G1",), ("G1", "G1"), ("G1", "G2")):
            with self.subTest(games):
                self.setUp()
                for game in games:
                    self.saw(game)
                state, why = self.state()
                self.assertEqual(state, "to_do")
                self.assertIn("還沒複查", why)
        self.not_written("還沒複查")

    def test_usually_seen_twice_is_enough(self):
        """工具平常不複查：同一個對象看到兩次，或兩款遊戲各看到一次，就可以登記。只看到一次的一樣要再測。"""
        path = os.path.join(self.session, "review.json")
        asked = read_text(path)
        self.addCleanup(write_text, path, asked)  # 這個資料夾是整組測試共用的
        os.remove(path)
        for games, state in ((("G1",), "to_do"), (("G1", "G1"), "to_write"), (("G1", "G2"), "to_write")):
            with self.subTest(games):
                self.setUp()
                for game in games:
                    self.saw(game)
                self.assertEqual(self.state()[0], state)

    def test_two_games_once_each(self):
        self.saw("G1")
        self.saw("G2")
        self.reviewed()
        one = self.candidates()[KEY]
        self.assertEqual((one["state"], one["games"]), ("to_write", ["G1", "G2"]))

    def test_two_games_but_one_not_reviewed(self):
        self.saw("G1")
        self.reviewed()
        self.saw("G2")
        state, why = self.state()
        self.assertEqual(state, "to_do")
        self.assertIn("G1：只看到一次", why)
        self.assertIn("G2：還沒複查", why)

    def test_a_game_not_certain_is_left_out_of_a_certain_one(self):
        self.certain()
        self.saw("G2")
        one = self.candidates()[KEY]
        self.assertEqual((one["state"], one["games"]), ("to_write", ["G1"]))

    def test_the_review_disagrees(self):
        """複查看到的不同是 AI 自己重看截圖、用 corrects 更正的事：還沒做完（to_do），不是問測試人員（ask）。還不能登記。"""
        disagrees = states.REASON_LABELS["auditor_disagrees"]  # 說法是 states.py 的
        self.assertIn("auditor_disagrees", bug_rules.TO_DO)
        for games in (("G1",), ("G1", "G1"), ("G1", "G2")):
            with self.subTest(games):
                self.setUp()
                for game in games:
                    self.saw(game)
                self.reviewed("disagree")
                state, why = self.state()
                self.assertEqual(state, "to_do")
                self.assertEqual(why, "；".join(f"示範站 {game}：{disagrees}" for game in dict.fromkeys(games)))
        self.not_written(re.escape(disagrees))

    def test_the_review_disagrees_and_another_game_needs_the_tester(self):
        """有一個對象要問測試人員，整筆就還是要問：複查不同意的那一個不會把它變成「還沒做完」。"""
        self.saw("G1")
        self.reviewed("disagree")
        self.saw("G2")
        self.saw("G2", verdict="pass")
        self.reviewed()
        state, why = self.state()
        self.assertEqual(state, "ask")
        self.assertIn(f"G1：{states.REASON_LABELS['auditor_disagrees']}", why)
        self.assertIn("G2：先未通過後通過", why)

    def test_passed_afterwards(self):
        self.saw("G1")
        self.saw("G1", verdict="pass")
        self.reviewed()
        state, why = self.state()
        self.assertEqual(state, "ask")
        self.assertIn("先未通過後通過", why)

    def test_the_tester_ruled(self):
        for verdict, target, want in (("fail", ("--game", "G1"), "to_write"), ("fail", (), "to_write"), ("pass", ("--game", "G1"), None), ("pass", (), None), ("cannot_test", (), None)):
            with self.subTest(verdict=verdict, target=target):
                self.setUp()
                self.saw("G1")
                self.saw("G1") if want is None else None
                self.reviewed()
                self.ruling(verdict, *target)
                self.assertEqual((self.state() or [None])[0], want)

    def test_ruled_as_failing_without_a_failing_row(self):
        for target, games in ((("--game", "G1"), ["G1"]), ((), ["G1"])):
            with self.subTest(target):
                self.setUp()
                self.saw("G1", verdict="pass", observed={"looked_at": "轉軸", "seen": "會轉"})
                self.reviewed()
                self.ruling("fail", *target)
                one = self.candidates()[KEY]
                self.assertEqual((one["state"], one["games"], one["seen"][0]["text"]), ("to_write", games, "轉軸：會轉"))

    def test_an_item_ruled_from_its_case_only(self):
        self.saw(item="case/1", verdict="pass")
        self.reviewed()
        self.ruling("fail", item=VENDOR)
        one = self.candidates()["甲:" + VENDOR]
        self.assertEqual((one["state"], one["games"], one["seen"][0]["text"], one["seen"][0]["shots"]), ("to_write", [], "測試人員裁決未通過「測試人員說的」", []))

    def test_new_rows_after_the_ruling(self):
        self.certain()
        self.ruling("pass")
        self.saw("G1")
        self.reviewed()
        state, why = self.state()
        self.assertEqual(state, "ask")
        self.assertIn("裁決後又有新的紀錄", why)

    def test_a_ruling_on_one_game_does_not_settle_the_others(self):
        self.certain("G2")
        self.certain("G1")
        self.ruling("pass", "--game", "G1")
        self.assertEqual(self.candidates()[KEY]["games"], ["G2"])

    def test_an_item_no_longer_tested(self):
        self.certain()
        self.done("checks_append.py", "skip", "--session", self.session, "--item", MOTION, stdin="不用測")
        state, why = self.state()
        self.assertEqual(state, "ask")
        self.assertIn("指定不測", why)

    def test_a_case_that_failed_is_listed_once(self):
        """廠商入口圖只由 case/1 判定：同一個問題只有 case 那一筆。"""
        self.certain(None, item="case/1")
        self.assertEqual(list(self.candidates()), ["甲:case/1"])

    def test_games_that_do_not_count_towards_the_item(self):
        """替補、第二個會員的遊戲不影響這一項的結果，看到的問題一樣要列出來。"""
        self.certain("G8")
        self.assertEqual((self.state()[0], self.candidates()[KEY]["games"]), ("to_write", ["G8"]))

    def test_texts_that_differ(self):
        sides = {"looked_at": "遊戲商名稱", "seen": "兩處不同", "a": {"where": "前台", "text": "甲"}, "b": {"where": "後台", "text": "申"}}
        self.certain(None, item=NAME, observed=sides)
        self.assertEqual(self.candidates()["甲:" + NAME]["seen"][0]["text"], "遊戲商名稱：兩處不同；前台「甲」；後台「申」")

    def test_a_failure_whose_shot_was_changed_does_not_count(self):
        shot = self.saw("G1")
        write_bytes(os.path.join(self.session, shot), PNG + b"changed")
        self.assertEqual(self.candidates(), {})

    def test_passed_items_are_not_listed(self):
        self.saw("G1", verdict="pass")
        self.reviewed()
        self.assertEqual(self.candidates(), {})

    def test_provider_not_in_this_test(self):
        self.refused("沒有遊戲商「乙」", "propose", "--provider", "乙")


class Findings(Registering):
    """不屬於任何項目的問題：一律由測試人員決定。"""

    FOUND = {"provider": "甲", "game": "G1", "place": "遊戲說明頁", "seen": "說明頁的字超出框外"}

    def find(self, **over):
        return last_json(self.bug("finding", file={**self.FOUND, "shots": [evidence(self.session)], **over}))["key"]

    def test_always_the_testers_decision(self):
        key = self.find()
        self.assertEqual(key, "甲:F1@示範站")
        self.assertEqual(self.find(game=None, seen="載入圖不清楚"), "甲:F2@示範站")
        self.assertEqual(self.state(key)[0], "ask")
        self.not_written("測試人員決定", key)
        self.bug("decide", "--key", key, "--register", "yes", stdin="要登記")
        self.assertEqual(self.state(key)[0], "to_write")
        self.assertEqual(self.write(key, text="說明頁的字超出框外")["text"], "甲 G1 說明頁的字超出框外")

    def test_declined_in_another_test(self):
        for item_hash in (None, "別的項目"):  # 以前是在某一項看到的也算
            self.declined_earlier(item_hash=item_hash, texts=["說明頁的文字超出框外"])
            self.assertEqual(self.state(self.find())[0], "declined")
        self.assertEqual(self.state(self.find(seen="載入圖不清楚"))[0], "ask")

    def test_written_wrong_and_written_again(self):
        """寫錯的再記一筆：對的說要登記，寫錯的說不要，對的那一筆不受影響。"""
        wrong, right = self.find(seen="說明頁的文字超出匡外"), self.find()
        self.bug("decide", "--key", right, "--register", "yes", stdin="登記這一筆")
        self.bug("decide", "--key", wrong, "--register", "no", stdin="這筆寫錯了")
        self.assertEqual((self.state(wrong)[0], self.state(right)[0]), ("declined", "to_write"))

    def test_a_game_that_is_not_in_the_plan(self):
        key = self.find(game="G99")
        self.assertEqual(self.candidates()[key]["seen"][0]["target"], "G99")

    def test_refused(self):
        for why, over in (
            ("欄位：place", {"place": None}),
            ("欄位：note", {"note": "多的"}),
            ("欄位：seen", {"seen": "…"}),
            ("沒有遊戲商「乙」", {"provider": "乙"}),
            ("至少一張截圖", {"shots": []}),
            ("沒有這張截圖", {"shots": ["evidence/nope.png"]}),
            ("欄位：bets", {"bets": []}),  # 不再有這一欄：哪幾注寫在 seen
            ("欄位：bets", {"bets": ["B9"]}),
        ):
            with self.subTest(why, over=over):
                self.refused(why, "finding", file={**self.FOUND, "shots": [evidence(self.session)], **over})

    def test_one_about_a_bet_needs_no_record_of_it(self):
        """原本要先有那一注的紀錄（沒有 B9 這一注）才記得下來；現在哪一注、金額多少，由 AI 寫在 seen。"""
        self.assertEqual([name for name in os.listdir(self.session) if name.startswith(("bets", "bills", "movements"))], [])
        key = self.find(place="餘額", seen="下注 1.00 以後餘額少了 2.00，注單號 N100")
        one = self.candidates()[key]
        self.assertEqual((one["state"], one["seen"][0]["text"]), ("ask", "下注 1.00 以後餘額少了 2.00，注單號 N100"))
        self.assertEqual(jsonl(self.session, "findings.jsonl")[0].keys(), {"id", "ts", "provider", "game", "place", "seen", "shots"})

    def test_plan_changed_after_approval(self):
        with mock.patch("plan_approve.approved", return_value=["plan_changed"]):
            self.refused(re.escape(PLAN_CHANGED), "finding", file={**self.FOUND, "shots": [evidence(self.session)]})


class Writing(Registering):
    """AI 寫的說明與截圖。"""

    def setUp(self):
        super().setUp()
        self.certain()

    def test_the_program_adds_the_names(self):
        wrote = self.write(text=" 轉軸沒有轉動的效果。 \n只有數字會變")
        self.assertEqual((wrote["state"], wrote["text"]), ("written", "甲 G1 轉軸沒有轉動的效果。\n只有數字會變"))
        self.assertEqual(self.state()[0], "written")

    def test_the_text_itself(self):
        self.write(text="轉軸沒有轉動的效果。只有數字會變。")
        for why, text in (("一到兩句話", "轉軸沒有動。數字會變。聲音正常。"), ("一到兩句話", "轉軸沒有動\n數字會變\n聲音正常"), ("要寫問題是什麼", "…"),
                          ("不能有 =", "畫面顯示 a=b"), ("不能有 &", "畫面顯示 A&B"), ("不能有 ;", "轉軸沒有動;數字會變"), ("程式會加上", "甲 G1 轉軸沒有動")):
            with self.subTest(text):
                self.not_written(why, text=text)

    def test_type_has_to_be_one_the_sheet_uses(self):
        self.not_written("類型只能是：前台畫面、遊戲、投注相關", type="動畫")
        self.not_written("類型只能是", type=None)
        self.write(type="投注相關")
        self.list([*LISTED[0][:3], "", *LISTED[0][4:]])
        self.not_written("要寫 type", type=None)
        self.write(type="動畫")  # 整欄都是空白，沒有可以對照的
        self.list(LISTED[0][:3] + LISTED[0][4:], head=HEAD[:3] + HEAD[4:])
        self.write(type=None)  # 沒有這一欄就不用寫

    def test_type_can_be_another_choice_of_the_same_dropdown(self):
        """新表單登記過一筆以後，第二筆可以是公版下拉選單的別種類型。"""
        self.list([*LISTED[0][:3], "投注相關", *LISTED[0][4:]])
        self.write(type="前台畫面")
        self.not_written("類型只能是", type="動畫")
        self.list([*LISTED[0][:3], "畫面錯誤", *LISTED[0][4:]])  # 這本表單用別的選項，只能寫用過的
        self.not_written("類型只能是：畫面錯誤", type="前台畫面")
        self.write(type="畫面錯誤")

    def test_repeat_is_chosen_by_the_ai(self):
        """測試站複現：由 AI 選，不請測試人員選。沒有寫就是可複現，因為確定的都看到過兩次。"""
        self.not_written("測試站複現只能是：可複現、無法複現", repeat="有時候")
        self.write()
        self.write(repeat="無法複現")
        self.list([*LISTED[0][:8], "是", *LISTED[0][9:]])  # 這本表單用別的選項
        self.not_written("測試站複現只能是：是", repeat=None)
        self.write(repeat="是")

    def test_shots(self):
        self.not_written("至少一張截圖", shots=[])
        self.not_written("沒有這張截圖", shots=["evidence/nope.png"])
        self.not_written("要是截圖", shots=[evidence(self.session, "text.png", content=b"text")])
        write_bytes(os.path.join(self.session, "outside.png"), PNG)
        self.not_written("要放在", shots=["outside.png"])
        self.write(shots=[evidence(self.session), common.absolute(os.path.join(self.session, evidence(self.session)))])

    def test_unknown_or_missing_fields(self):
        self.not_written("欄位：sameas", sameas=2)
        self.not_written("欄位：text", text=3)
        self.not_written("只能寫一個", not_a_bug="game_art_english")
        self.not_written("只能寫一個", text=None)
        self.not_written("沒有「甲:case/9」", key="甲:case/9")

    def test_not_a_bug(self):
        self.not_written("not_a_bug 只能是", text=None, not_a_bug="too_small")
        self.write(text=None, shots=None, not_a_bug="game_art_english")
        self.assertEqual(self.state(), ("not_a_bug", "遊戲美術裡的英文"))
        self.assertIsNone(last_json(self.rows())["batch"])
        self.bug("decide", "--key", KEY, "--register", "yes", stdin="這個要登記")
        self.assertEqual(self.state()[0], "to_write")

    def test_a_row_that_looks_the_same(self):
        self.list(*LISTED, ["4", "", "", "", "甲", "甲 G9 轉軸沒有轉動效果\n注單號：N8\n局號 R8\n下注帳號 member01，注單日期 2026/12/21"], ["5", "", "", "", "乙", "乙 轉軸沒有轉動的效果"])
        problems = self.not_written("第 5 列.*轉軸沒有轉動效果")
        self.assertEqual(len(problems), 1)
        self.not_written("第 5 列", different="…")
        self.assertEqual(self.write(different="那一筆是 G9，這次是 G1")["state"], "written")
        self.rows()  # 說明過不同的，不再擋
        self.assertEqual(self.batch()[0]["A7"], "6")

    def test_names_of_the_games_do_not_count(self):
        """同一個問題列了很多款遊戲，還是看得出來。"""
        self.list(*LISTED, ["4", "", "", "", "甲", "甲 G1、G2、G3、G4、G5、G6、G7、G8 轉軸不動"])
        self.not_written("第 5 列", text="轉軸不會動")

    def test_a_row_of_the_provider_without_that_column(self):
        self.list(["1", "甲 G9 轉軸沒有轉動效果"], ["2", "乙 轉軸沒有轉動的效果"], head=["編號", "問題說明"], blank=[["", ""]])
        self.assertEqual(len(self.not_written("第 2 列")), 1)

    def test_the_same_problem_is_already_listed(self):
        self.write(text=None, shots=None, same_as=2)
        state, why = self.state()
        self.assertEqual(state, "same_as")
        self.assertIn("說明頁打開是空白的", why)
        self.not_written("第 3 列不是甲的 Bug", text=None, same_as=3)
        self.not_written("第 9 列不是甲的 Bug", text=None, same_as=9)  # 空白的
        self.not_written("第 99 列不是甲的 Bug", text=None, same_as=99)

    def test_same_as_another_one_of_this_test(self):
        self.certain(None, item="case/1", observed={"looked_at": "入口", "seen": "圖沒有出現"})
        self.not_written("還沒寫好", text=None, same_as="甲:case/1")
        self.not_written("還沒寫好", text=None, same_as=KEY)
        self.write()
        self.not_written("還沒寫好", text=None, same_as=KEY)
        self.not_written("轉軸沒有轉動的效果", key="甲:case/1", text="轉軸沒有轉動效果")
        self.write("甲:case/1", text=None, same_as=KEY)
        self.assertEqual(self.state("甲:case/1")[0], "same_as")
        self.not_written("還沒寫好", text=None, same_as="甲:case/1")
        self.rows()
        self.assertEqual(self.batch()[0]["F5"], "甲 G1 轉軸沒有轉動的效果")
        self.assertEqual(self.batch()[1]["G5"], "甲_04.png\n甲_04_2.png")  # 併過來的截圖也放上去
        self.assertNotIn("A6", self.batch()[0])

    def test_one_that_was_merged_and_then_declined(self):
        self.certain("G2", item=PICTURE, observed={"looked_at": "圖", "seen": "圖不清楚"})
        self.write()
        self.write("甲:" + PICTURE, text=None, shots=None, same_as=KEY)
        self.assertEqual(self.candidates()[KEY]["games"], ["G1", "G2"])
        self.bug("decide", "--key", "甲:" + PICTURE, "--register", "no", stdin="這不是問題")
        self.assertEqual(self.candidates()[KEY]["games"], ["G1"])

    def test_the_one_it_was_merged_into_is_no_longer_a_bug(self):
        self.certain(None, item="case/1", observed={"looked_at": "入口", "seen": "圖沒有出現"})
        self.write("甲:case/1", text="入口的圖沒有出現")
        self.write(text=None, same_as="甲:case/1")
        self.ruling("pass", item="case/1")
        state, why = self.state()
        self.assertEqual(state, "to_write")
        self.assertIn("甲:case/1", why)

    def test_declined_before(self):
        self.bug("decide", "--key", KEY, "--register", "no", stdin="這個不用登記")
        state, why = self.state()
        self.assertEqual(state, "declined")
        self.assertIn("這個不用登記", why)
        self.not_written("這個不用登記")
        os.remove(os.path.join(self.session, "bugs.jsonl"))  # 之後的另一次測試
        self.assertEqual(self.state()[0], "declined")
        self.not_written("這個不用登記")
        self.bug("decide", "--key", KEY, "--register", "yes", stdin="這次要登記")
        self.write()
        os.remove(os.path.join(self.session, "bugs.jsonl"))
        self.assertEqual(self.state()[0], "to_write")

    def test_text_like_one_declined_before(self):
        """清單改過、項目不同時，由寫好的說明看得出可能是同一個問題；別間遊戲商的不算。"""
        self.declined_earlier(item_hash="別的項目")
        self.assertEqual(self.state()[0], "to_write")
        self.not_written("這是遊戲本來的樣子")
        self.bug("decide", "--key", KEY, "--register", "yes", stdin="這是不同的問題，要登記")
        self.assertEqual(self.write()["state"], "written")
        os.remove(os.path.join(self.session, "bugs.jsonl"))
        self.assertEqual(self.write()["state"], "written")  # 說過要登記，以後也不再擋

    def test_a_decision_for_another_provider(self):
        for item_hash in (None, self.item_hash()):
            self.declined_earlier(provider="乙", item_hash=item_hash)
            self.assertEqual(self.write()["state"], "written")

    def test_said_yes_and_then_written_in_other_words(self):
        """測試人員說了要登記，說明換個寫法，剛好像以前不登記的另一個問題，也不再擋。"""
        self.declined_earlier(item_hash="別的項目", texts=["按鈕的顏色太淡"])
        self.not_written("這是遊戲本來的樣子", text="按鈕的顏色太淡了")
        self.bug("decide", "--key", KEY, "--register", "yes", stdin="要登記")
        self.assertEqual(self.write(text="按鈕的顏色太淡了")["state"], "written")

    def test_what_was_written_is_remembered_too(self):
        self.write(text="按鈕的顏色太淡")
        self.bug("decide", "--key", KEY, "--register", "no", stdin="不用")
        self.assertEqual(common.read_json(os.path.join(self.home, "declined-bugs.json"))["bugs"][0]["texts"], ["按鈕的顏色太淡", f"轉軸：{STILL}"])

    def test_the_same_item_declined_for_another_problem(self):
        """同一項以前決定過不登記，這次看到的不同：可能是另一個問題，要再問。"""
        self.bug("decide", "--key", KEY, "--register", "no", stdin="這個不用登記")
        os.remove(os.path.join(self.session, "bugs.jsonl"))
        os.remove(os.path.join(self.session, "checks.jsonl"))
        self.saw("G1", observed={"looked_at": "背景", "seen": "整個畫面都是黑的"})
        self.reviewed()
        self.assertEqual(self.state()[0], "to_do")  # 還沒確定的，先測完
        self.certain(observed={"looked_at": "背景", "seen": "整個畫面都是黑的"})
        state, why = self.state()
        self.assertEqual(state, "ask")
        self.assertRegex(why, "這個不用登記.*這次 示範站 G1 看到的不同")
        self.certain("G2")  # G2 看到的跟以前決定的一樣，G1 還是要問
        self.assertRegex(self.state()[1], "這次 示範站 G1 看到的不同")

    def test_yes_to_another_problem_of_the_same_item(self):
        self.declined_earlier(item_hash=self.item_hash(), texts=["聲音沒有出來"])
        self.assertEqual(self.state()[0], "ask")
        self.bug("decide", "--key", KEY, "--register", "yes", stdin="這個要登記")
        os.remove(os.path.join(self.session, "bugs.jsonl"))
        self.assertEqual(self.state()[0], "to_write")  # 說過要登記，以後的測試不再問

    def test_declined_and_then_seen_in_another_game(self):
        self.bug("decide", "--key", KEY, "--register", "no", stdin="這款遊戲本來就這樣")
        self.saw("G2")
        self.assertEqual(self.state()[0], "declined")
        self.certain("G2")
        state, why = self.state()
        self.assertEqual(state, "ask")
        self.assertRegex(why, "這款遊戲本來就這樣.*示範站 G2 也看到")

    def test_declined_file_is_damaged(self):
        write_text(os.path.join(self.home, "declined-bugs.json"), "{")
        self.refused("declined-bugs.json 壞了", "propose", "--provider", "甲")

    def test_buglist_not_read_yet_or_another_tab(self):
        self.refused("要先讀取那個分頁", "write", "--before", "nothing", file={"key": KEY, "not_a_bug": "game_art_english"})
        self.list(gid="99", name="other")
        self.refused("另一個分頁", "write", "--before", "other", file={"key": KEY, "not_a_bug": "game_art_english"})

    def test_plan_changed_after_approval(self):
        with mock.patch("plan_approve.approved", return_value=["plan_changed"]):
            self.not_written(re.escape(PLAN_CHANGED))


class Betting(Registering):
    """跟下注有關的問題：注單號、局號、帳號、日期是 AI 看畫面抄在 write 的檔案裡的，程式只排版，不讀任何下注或注單的紀錄。"""

    SEEN = {"bill_nos": ["N100"], "round_nos": ["R7"], "member": "member01", "bet_date": "2026-12-29"}
    LAST = "下注帳號 member01，注單日期 2026/12/29"

    def setUp(self):
        super().setUp()
        self.certain()

    def text(self, key=KEY, **over):
        """寫好以後，說明的每一行。"""
        return self.write(key, type="投注相關", text="餘額比應該的少", **over)["text"].split("\n")

    def test_the_four_fields_are_laid_out(self):
        self.assertEqual(self.text(**self.SEEN), ["甲 G1 餘額比應該的少", "注單號：N100", "局號 R7", self.LAST])
        record = jsonl(self.session, "bugs.jsonl")[-1]
        self.assertEqual((record["lines"], set(record)), (["注單號：N100", "局號 R7", self.LAST], {"type", "ts", "key", "way", "shots", "text", "bug_type", "device", "repeat", "lines", "different", "similar"}))
        self.assertEqual(self.text(**{**self.SEEN, "bill_nos": ["X1", "X2", "X1"], "round_nos": []})[1:], ["注單號：X1、X2", self.LAST])  # 重複的只寫一次
        self.assertEqual(self.text(**{**self.SEEN, "bet_date": "2026/1/5"})[-1], "下注帳號 member01，注單日期 2026/01/05")
        self.rows()
        self.assertEqual(self.batch()[0]["F5"], "甲 G1 餘額比應該的少\n注單號：N100\n局號 R7\n下注帳號 member01，注單日期 2026/01/05")

    def test_without_a_bill_number_it_is_the_date_of_the_bet(self):
        """問題就是後台沒有這張注單：沒有注單號一樣寫得進去，日期是下注的日期。"""
        self.assertEqual(self.text(member="member01", bet_date="2026-12-29")[1:], ["下注帳號 member01，下注日期 2026/12/29"])
        self.assertEqual(self.text(round_nos=["R7"], member="member01", bet_date="2026-12-29")[1:], ["局號 R7", "下注帳號 member01，下注日期 2026/12/29"])
        self.assertEqual(self.text(bill_nos=[], round_nos=[], member="member01", bet_date="2026-12-29")[1:], ["下注帳號 member01，下注日期 2026/12/29"])

    def test_no_record_of_the_bet_is_needed(self):
        """原本這一注要先登記在 bets.jsonl、也要有注單號（沒有 B9 這一注、還沒有注單號、要寫是哪一注）才寫得進去；現在照 AI 抄的寫。"""
        self.assertEqual([name for name in os.listdir(self.session) if name.startswith(("bets", "bills", "movements"))], [])
        self.assertEqual(self.text(bill_nos=["X9"], member="member01", bet_date="2026-12-29")[1:], ["注單號：X9", self.LAST])
        self.assertEqual(self.text(), ["甲 G1 餘額比應該的少"])  # 四個都可以不寫

    def test_numbers_need_the_account_and_the_date(self):
        for name, fields in (("bill_only", {"bill_nos": ["N100"]}), ("round_only", {"round_nos": ["R7"]}), ("no_date", {"bill_nos": ["N100"], "member": "member01"}),
                             ("no_member", {"round_nos": ["R7"], "bet_date": "2026-12-29"}), ("member_only", {"member": "member01"}), ("date_only", {"bet_date": "2026-12-29"})):
            with self.subTest(name):
                problems = self.not_written("就要有 member 與 bet_date", type="投注相關", **fields)
                self.assertEqual(len(problems), 1)
        self.assertEqual(self.text(bill_nos=["N100"], member="member01", bet_date="2026-12-29")[1:], ["注單號：N100", self.LAST])  # 補了就過

    def test_the_fields_have_to_be_written_properly(self):
        for name, value in (("bill_nos", "N100"), ("bill_nos", [""]), ("bill_nos", ["N1\nN2"]), ("bill_nos", [100]), ("round_nos", [None]), ("round_nos", [" R7"]),
                            ("member", ""), ("member", ["member01"]), ("member", "member01\n注單號：N1"), ("bet_date", "12/29"), ("bet_date", "2026-12-29 15:02:11"),
                            ("bet_date", "2026-02-30"), ("bet_date", "2026-12/29"), ("bet_date", 20261229), ("bet_date", "")):
            with self.subTest(name, value=value):
                self.not_written(f"欄位：{name}", **{**self.SEEN, name: value})
        self.text(**self.SEEN)

    def test_bets_is_no_longer_a_field(self):
        self.not_written("欄位：bets", bets=["B1"])
        self.not_written("欄位：bets", bets=[], **self.SEEN)

    def test_an_item_that_does_not_need_a_bet_gets_no_reminder(self):
        """遊戲動畫只要看畫面：四個都沒有寫也不提醒。要下注才測得到的項目見 NeedsBet。"""
        self.assertEqual([entry["needs"] for entry in load(self.session, "plan.json")["entries"] if entry["id"] == MOTION], [["look"]])
        r = self.bug("write", "--before", "buglist", file={"key": KEY, "type": "投注相關", "text": "餘額比應該的少", "shots": [evidence(self.session)]})
        self.assertEqual((last_json(r)["state"], last_json(r)["reminders"], "提醒" in r.stdout), ("written", [], False))

    def test_a_finding_about_a_bet(self):
        """不屬於任何項目的也一樣由 AI 寫；它不在計畫裡，看不出跟下注有沒有關係，沒有寫也不提醒。"""
        found = {"provider": "甲", "game": "G1", "place": "餘額", "seen": "下注 1.00 以後餘額少了 2.00", "shots": [evidence(self.session)]}
        key = last_json(self.bug("finding", file=found))["key"]
        self.bug("decide", "--key", key, "--register", "yes", stdin="要")
        self.assertEqual(self.text(key, **self.SEEN), ["甲 G1 餘額比應該的少", "注單號：N100", "局號 R7", self.LAST])
        self.assertEqual(self.write(key, type="投注相關", text="餘額比應該的少")["reminders"], [])

    def test_the_lines_do_not_count_when_two_bugs_are_compared(self):
        """登記以後，表單上那一筆多了下注的那幾行；同一個問題再寫一次，還是看得出來很像。"""
        self.text(**self.SEEN)
        self.rows()
        self.pasted()
        self.assertIn("注單號：N100\n局號 R7\n" + self.LAST, self.shown[4][5])
        self.certain(None, item="case/1", observed={"looked_at": "餘額", "seen": "少了"})
        self.not_written("第 5 列", key="甲:case/1", type="投注相關", text="餘額比應該的少")
        self.not_written("第 5 列", key="甲:case/1", type="投注相關", text="餘額比應該的少", bill_nos=["N200"], member="member02", bet_date="2026-12-30")
        self.assertEqual(self.write("甲:case/1", text=None, shots=None, same_as=5)["state"], "same_as")

    def test_only_lays_out(self):
        """bet_lines() 給什麼就排什麼，不檢查。"""
        lines = bug_rules.bet_lines
        self.assertEqual(lines([], [], None, None), [])
        self.assertEqual(lines(["N1", "N2", "N1"], ["R1", "R1"], "member01", "2026/12/29"), ["注單號：N1、N2", "局號 R1", "下注帳號 member01，注單日期 2026/12/29"])
        self.assertEqual(lines([], ["R1"], "member01", "2026/12/29"), ["局號 R1", "下注帳號 member01，下注日期 2026/12/29"])
        self.assertEqual((lines([], [], "member01", None), lines(["N1"], [], None, "2026/12/29")), (["下注帳號 member01"], ["注單號：N1", "注單日期 2026/12/29"]))
        whole = bug_rules.full_text("甲", ["G1"], "餘額比應該的少", lines(["N1"], ["R1"], "member01", "2026/12/29"))
        self.assertEqual(whole, "甲 G1 餘額比應該的少\n注單號：N1\n局號 R1\n下注帳號 member01，注單日期 2026/12/29")
        self.assertEqual(bug_rules.problem_only(whole, ["甲", "G1"]), "餘額比應該的少")
        self.assertEqual(bug_rules.bet_lines_in(whole), ["注單號：N1", "局號 R1", "下注帳號 member01，注單日期 2026/12/29"])
        self.assertEqual(bug_rules.bet_lines_in("甲 G1 餘額比應該的少\n第二輪也是"), [])

    def test_many_games_go_on_the_last_line(self):
        """遊戲很多時名稱放在最後一行，第一行就看得到問題；全部的遊戲都有時只寫幾款。比對像不像時不看那一行。"""
        games, bet = [f"G{n}" for n in range(1, bug_rules.MANY_GAMES + 2)], ["注單號：N1", "下注帳號 member01，注單日期 2026/12/29"]
        few = games[:-1]
        self.assertEqual(bug_rules.full_text("甲", few, "餘額比應該的少", [], few), f"甲 {'、'.join(few)} 餘額比應該的少")
        for every, last in (([*games, "G99"], f"有這個問題的遊戲（{len(games)} 款）：{'、'.join(games)}"), ([], f"有這個問題的遊戲（{len(games)} 款）：{'、'.join(games)}"),
                            (games, f"有這個問題的遊戲：全部 {len(games)} 款"), ([*games, *games], f"有這個問題的遊戲：全部 {len(games)} 款")):
            with self.subTest(every=every):
                whole = bug_rules.full_text("甲", games, "餘額比應該的少", bet, every)
                self.assertEqual(whole.split("\n"), ["甲 餘額比應該的少", *bet, last])
                self.assertEqual(bug_rules.problem_only(whole, ["甲", *games]), "餘額比應該的少")
                self.assertEqual(bug_rules.bet_lines_in(whole), bet)

    def test_dates(self):
        for written, shown in (("2026-12-29", "2026/12/29"), ("2026/12/29", "2026/12/29"), ("2026-1-5", "2026/01/05"), ("2028/02/29", "2028/02/29")):
            self.assertEqual(bugs.date_of(written), shown)
        for written in ("2026-12/29", "26-12-29", "12-29", "2026-13-01", "2026-02-30", "2026-12-29 ", "2026.12.29", "", None, 20261229, ["2026-12-29"]):
            with self.subTest(written=written):
                self.assertIsNone(bugs.date_of(written))

    def test_the_removed_programs_are_not_used(self):
        """下注、注單、判定的程式這一版拿掉了：這三支不能再匯入它們，也不再叫 AI 去執行。"""
        import ast

        def imported(source):
            """程式匯入的模組，寫在函式裡面的也算。"""
            nodes = list(ast.walk(ast.parse(source)))
            return {alias.name.split(".")[0] for node in nodes if isinstance(node, ast.Import) for alias in node.names} | {
                (node.module or "").split(".")[0] for node in nodes if isinstance(node, ast.ImportFrom)}

        self.assertEqual(imported("import os, bets\n\ndef f():\n    from bills import Bills\n    import facts.more\n"), {"os", "bets", "bills", "facts"})  # 看得到才算數
        for name in ("bugs.py", "bug_rules.py", "bug_records.py"):
            with self.subTest(name):
                source = read_text(os.path.join(CK, name))
                self.assertEqual(imported(source) & GONE, set())
                self.assertIn("common", imported(source))
                for words in ("bets.py", "bills.py", "bets.jsonl", "bills.jsonl", "movements.jsonl"):
                    self.assertNotIn(words, source)


class NeedsBet(Registering):
    """計畫寫著要下注才測得到的項目（needs 有 bet）：說明沒有下注帳號與日期時只提醒，不擋下。"""

    PLAN = {"entries": edit("遊戲動畫#1", needs=["look", "bet"])}

    def setUp(self):
        super().setUp()
        self.certain()

    def written(self, **more):
        """寫一筆說明：（最後一行, 印出來的全部）。"""
        r = self.bug("write", "--before", "buglist", file={"key": KEY, "type": "投注相關", "text": "餘額比應該的少", "shots": [evidence(self.session)], **more})
        return last_json(r), r.stdout

    def seen(self, key=KEY):
        """一個問題在各個對象看到的，程式裡的每一欄（propose 沒有印出來的也在）。"""
        import bug_records

        with env_home(self.home):
            return bug_records.Run(self.session).candidates("甲")[key]["seen"]

    def test_reminded_and_still_written(self):
        """原本擋下（要寫是哪一注）；現在寫得進去，提醒印出來，也放在輸出。"""
        wrote, shown = self.written()
        self.assertEqual((wrote["state"], wrote["text"], len(wrote["reminders"])), ("written", "甲 G1 餘額比應該的少", 1))
        self.assertRegex(wrote["reminders"][0], "要下注才測得到.*沒有下注帳號與日期.*member、bet_date")
        self.assertIn("提醒：" + wrote["reminders"][0], shown)
        self.rows()
        self.assertEqual(self.batch()[0]["F5"], "甲 G1 餘額比應該的少")  # 提醒不會寫進表單

    def test_no_reminder_once_the_account_and_the_date_are_written(self):
        for fields in ({"member": "member01", "bet_date": "2026-12-29"}, Betting.SEEN):
            with self.subTest(fields=fields):
                wrote, shown = self.written(**fields)
                self.assertEqual((wrote["state"], wrote["reminders"], "提醒" in shown), ("written", [], False))

    def test_half_written_is_refused_not_just_reminded(self):
        problems = self.not_written("就要有 member 與 bet_date", type="投注相關", bill_nos=["N100"])
        self.assertEqual(len(problems), 1)

    def test_other_ways_of_writing_get_no_reminder(self):
        """寫成不算 Bug、或跟表單上的一筆相同：沒有說明，不用提醒。"""
        self.assertEqual(self.write(text=None, shots=None, not_a_bug="game_art_english")["reminders"], [])
        self.assertEqual(self.write(text=None, shots=None, same_as=2)["reminders"], [])

    def test_which_items_need_a_bet(self):
        """看計畫那一項的 needs，是 AI 寫的。同一份計畫裡，不用下注的項目不算。"""
        self.assertEqual([bug_rules.about_betting({"needs": needs}) for needs in (["look", "bet"], ["bet"], ["look"], ["look", "reports"], [])], [True, True, False, False, False])
        self.assertEqual([entry["about_betting"] for entry in self.seen()], [True])
        self.certain(None, item="case/1", observed={"looked_at": "入口", "seen": "圖沒有出現"})
        self.assertEqual([entry["about_betting"] for entry in self.seen("甲:case/1")], [False])
        r = self.bug("write", "--before", "buglist", file={"key": "甲:case/1", "type": "前台畫面", "text": "入口的圖沒有出現", "shots": [evidence(self.session)]})
        self.assertEqual((last_json(r)["state"], last_json(r)["reminders"]), ("written", []))


class Rows(Registering):
    """寫在 Buglist 的哪幾格。"""

    def setUp(self):
        super().setUp()
        self.certain()
        self.shot = self.saw("G2")
        self.saw("G2")
        self.reviewed()
        self.write(shots=[self.shot, evidence(self.session, "red.jpg", content=b"\xff\xd8\xff")])

    def test_cells(self):
        r = self.rows()
        cells, shown = self.batch()
        self.assertEqual(cells, {"A5": "4", "B5": time.strftime("%Y/%m/%d"), "C5": "示範站", "D5": "遊戲", "E5": "甲", "F5": "甲 G1、G2 轉軸沒有轉動的效果", "I5": "可複現"})
        self.assertEqual(shown, {"G5": "甲_04.png\n甲_04_2.jpg"})
        found = last_json(r)
        self.assertEqual((found["batch"], found["upload"]["files"], found["image_cells"], found["skipped"]),
                         (1, ["甲_04.png", "甲_04_2.jpg"], [{"cell": "G5", "add": ["甲_04.png", "甲_04_2.jpg"]}], []))
        self.assertEqual(read_bytes(os.path.join(found["upload"]["folder"], "甲_04.png")), read_bytes(os.path.join(self.session, self.shot)))
        for words in ("https://drive.google.com/drive/folders/FOLDER0001", "sheet_batch.py show", "--batch 1", "bugs.py done"):
            self.assertIn(words, r.stdout)
        self.assertEqual(self.state(), ("in_batch", "在第 1 批，還沒核對完"))
        self.not_written("在第 1 批")

    def test_file_names_use_the_provider_without_its_type(self):
        names = {"甲電子": "甲", "甲 小遊戲": "甲", "甲真人": "甲", "甲": "甲", "電子": "電子", "甲電子2": "甲電子2", "電子甲": "電子甲"}
        self.assertEqual({name: bug_rules.short_name(name) for name in names}, names)
        with mock.patch.object(bug_rules, "short_name", side_effect=lambda provider: f"{provider}/丙"):  # 檔名用的是它的回傳值，不能放在檔名裡的字換成 _
            self.rows()
        self.assertEqual(self.batch()[1], {"G5": "甲_丙_04.png\n甲_丙_04_2.jpg"})

    def test_without_an_image_folder(self):
        found = last_json(self.rows(folder=None))
        self.assertEqual((self.batch()[1], found["upload"], found["image_cells"]), ({}, None, []))
        self.assertFalse(os.path.exists(os.path.join(self.session, "bug-images")))

    def test_the_folder_comes_from_the_config(self):
        folder = temp_dir(self)
        for value in (FOLDER, None):
            write_json(os.path.join(folder, "config.json"), {"bug_image_folder": value})
            self.assertEqual(bugs.image_folder(folder), value)

    def test_date_is_written_the_way_the_sheet_does(self):
        for shown, want in (("2026-12-21", "%Y-%m-%d"), ("12/21", "%m/%d"), ("", "%Y/%m/%d")):
            with self.subTest(shown):
                shutil.rmtree(os.path.join(self.session, "fill"), True)
                self.list(["1", shown, *LISTED[0][2:]])
                self.assertEqual(self.date(), time.strftime(want))

    def date(self):
        import sheet_capture

        sheet = bug_rules.Buglist(sheet_capture.load_capture(os.path.join(self.session, "lists", "raw", "buglist.json"))[0])
        return sheet.date_text(time.strftime("%Y-%m-%d"))

    def test_months_and_days_without_a_zero(self):
        self.list(["1", "2026/1/5", *LISTED[0][2:]])
        import sheet_capture

        sheet = bug_rules.Buglist(sheet_capture.load_capture(os.path.join(self.session, "lists", "raw", "buglist.json"))[0])
        self.assertEqual((sheet.date_text("2027-02-03"), sheet.date_text("2027-12-13")), ("2027/2/3", "2027/12/13"))

    def test_the_first_bug_of_a_new_list(self):
        self.list(BLANK[0])
        found = last_json(self.rows())
        self.assertEqual((self.batch()[0]["A2"], self.batch()[1]["G2"]), ("1", "甲_01.png\n甲_01_2.jpg"))
        self.assertEqual(self.batch()[0]["I2"], "可複現")
        self.assertNotIn("測試站複現", "".join(found["notes"]))

    def test_the_repeat_the_ai_chose(self):
        self.write(shots=[self.shot], repeat="無法複現")
        self.rows()
        self.assertEqual(self.batch()[0]["I5"], "無法複現")

    def test_columns_in_another_order_or_missing(self):
        self.list(["說明一", "", "7"], head=["問題說明", "備 註", "編號"], blank=[["", "", ""]] * 3)
        found = last_json(self.rows())
        self.assertEqual(self.batch(), ({"A3": "甲 G1、G2 轉軸沒有轉動的效果", "C3": "8"}, {}))
        self.assertIn("日期、站點、裝置、類型、遊戲商、圖片/影片、測試站複現", "".join(found["notes"]))
        self.assertIsNone(found["upload"])

    def test_a_title_above_the_headings(self):
        self.list(HEAD, *LISTED, head=["Bug 清單"] + [""] * 10)
        self.rows()
        self.assertEqual(self.batch()[0]["A6"], "4")

    def test_headings_missing(self):
        self.list(["1", "說明"], head=["編號", "狀況"], blank=[["", ""]])
        self.rows(expect=2)
        problems = last_json(self.rows(expect=2))["problems"]
        self.assertRegex(problems[0], "缺少 問題說明.*現在的表頭是：編號、狀況")

    def test_numbers_continue_from_the_highest(self):
        self.list(LISTED[0], ["7", *LISTED[1][1:]], ["", *LISTED[2][1:]])
        self.rows()
        self.assertEqual(self.batch()[0]["A5"], "8")

    def test_no_number_to_continue_from(self):
        self.list(["Bug-1", *LISTED[0][1:]])
        self.assertRegex(last_json(self.rows(expect=2))["problems"][0], "不知道下一筆是幾號")

    def test_a_row_with_only_dropdowns_is_blank(self):
        self.list(*LISTED, ["", "", "", "", "", "", "", "未處理", "", "", ""])
        self.rows()
        self.assertEqual(self.batch()[0]["A5"], "4")

    def test_hidden_rows_above_the_last_bug(self):
        self.list(LISTED[0], ["5", *LISTED[1][1:]], nums=[1, 3, 6, *range(7, 15)])
        found = last_json(self.rows())
        self.assertEqual(self.batch()[0]["A7"], "6")
        self.assertIn("第 2、4、5 列看不到，沒有比對內容是否重複", "".join(found["notes"]))

    def test_hidden_rows_that_make_the_number_unsure(self):
        for name, rows, nums in (("after_the_last_bug", LISTED[:2], [1, 2, 3, *range(5, 13)]), ("after_a_blank_row", [*LISTED[:2], BLANK[0]], [1, 2, 3, 4, *range(6, 14)]), ("numbers_out_of_order", [["9", *LISTED[0][1:]], LISTED[1]], [1, 3, 4, *range(5, 13)])):
            with self.subTest(name):
                self.list(*rows, nums=nums)
                self.assertRegex(last_json(self.rows(expect=2))["problems"][0], "清除篩選")

    def test_no_blank_row_was_read(self):
        """最後面的列可能是被篩選掉的，不能當成空白的寫。"""
        self.list(blank=[])
        self.assertRegex(last_json(self.rows(expect=2))["problems"][0], "第 5 列沒有讀到")
        path = os.path.join(temp_dir(self), "tab.csv")
        with open(path, "w", encoding="utf-8", newline="") as f:
            csv.writer(f).writerows([HEAD, *LISTED])
        self.done("sheet_capture.py", "put-csv", "--dir", os.path.join(self.session, "lists", "raw"), "--name", "buglist", "--file", path, "--book-id", "BOOKPROV0001", "--gid", GID)
        self.rows()  # 下載的檔案每一列都有
        self.assertEqual(self.batch()[0]["A5"], "4")

    def test_a_similar_one_appeared_meanwhile(self):
        self.list(*LISTED, ["4", "", "", "", "甲", "甲 G2 轉軸沒有轉動效果"])
        found = last_json(self.rows())
        self.assertIsNone(found["batch"])
        self.assertRegex(found["skipped"][0]["why"], "第 5 列")

    def test_no_longer_certain(self):
        self.ruling("pass")
        self.assertIsNone(last_json(self.rows())["batch"])
        self.setUp()
        self.saw("G1", verdict="pass")
        self.saw("G2", verdict="pass")
        self.reviewed()
        found = last_json(self.rows())
        self.assertIsNone(found["batch"])
        self.assertRegex(found["skipped"][0]["why"], "先未通過後通過")

    def test_nothing_to_register(self):
        os.remove(os.path.join(self.session, "bugs.jsonl"))
        self.assertIsNone(last_json(self.rows())["batch"])

    def test_the_earlier_batch_has_to_be_finished_first(self):
        self.rows()
        self.certain(None, item="case/1", observed={"looked_at": "入口", "seen": "圖沒有出現"})
        self.write("甲:case/1", text="入口的圖沒有出現")
        self.assertRegex(last_json(self.rows(expect=2))["problems"][0], "第 1 批.*還沒有核對")
        self.pasted()
        self.rows()
        self.assertEqual((self.batch(2)[0]["A6"], self.batch(2)[0]["F6"]), ("5", "甲 入口的圖沒有出現"))

    def test_a_batch_file_that_was_damaged(self):
        """照說明刪掉壞掉的批次檔以後，裡面的 Bug 要能再做一批。"""
        self.rows()
        shutil.rmtree(os.path.join(self.session, "fill"))
        self.assertEqual(self.state()[0], "written")
        self.rows()
        self.pasted()
        self.assertEqual(self.state(), ("registered", "第 4 號"))

    def test_a_capture_that_is_too_old(self):
        rewrite(self.session, lambda capture: capture.update(captured_at="2026-01-01 00:00:00"), "lists", "raw", "buglist.json")
        self.assertRegex(last_json(self.rows(expect=2))["problems"][0], "重新讀取")
        self.assertEqual(self.state()[0], "written")


class DeviceColumn(Registering):
    """表單有「裝置」欄。MINE 是這次測的那一種，OTHER 是另一種。"""

    MINE, OTHER = "PC", "MOBILE"
    CASE, ENTRY = "甲:case/1", {"looked_at": "入口", "seen": "圖沒有出現"}

    @staticmethod
    def line(row, device):
        """沒有「裝置」欄的一列，在站點後面加上它。"""
        return [*row[:3], device, *row[3:]]

    def sheet(self, *devices, rows=LISTED):
        """表單有「裝置」欄，每一筆寫的是 devices；沒有給的是空白。"""
        devices = [*devices, *[""] * (len(rows) - len(devices))]
        self.list(*map(self.line, rows, devices), head=self.line(HEAD, "裝置"), blank=[self.line(row, "") for row in BLANK])


class Devices(DeviceColumn):
    """Buglist 的「裝置」欄。新的一筆沒有寫就是這次測的那一種；表單上已經有的同一個問題，原本只寫另一種的改成 PC/MB，不另外登記。"""

    def setUp(self):
        super().setUp()
        self.certain()
        self.sheet(self.OTHER)

    def same(self, row=2, key=KEY, **over):
        """這個問題跟表單第 row 列是同一個。"""
        return self.write(key, text=None, shots=None, same_as=row, **over)

    def changed(self):
        """rows 的最後一行裡跟裝置有關的：（第幾批, 改了哪幾格, 沒有寫的, 提醒）。"""
        found = last_json(self.rows())
        return found["batch"], found["devices"], found["skipped"], found["notes"]

    def without_device(self):
        """紀錄改成還沒有 device 的時候寫的樣子。"""
        records = jsonl(self.session, "bugs.jsonl")
        for record in records:
            del record["device"]
        write_text(os.path.join(self.session, "bugs.jsonl"), "".join(json.dumps(record, ensure_ascii=False) + "\n" for record in records))

    # ---- 新的一筆 ----

    def test_a_new_one_gets_the_device_of_this_test(self):
        self.write()
        self.assertEqual(jsonl(self.session, "bugs.jsonl")[0]["device"], self.MINE)
        found = last_json(self.rows())
        self.assertEqual((self.batch()[0]["A5"], self.batch()[0]["D5"], self.batch()[0]["E5"], found["devices"], found["notes"]), ("4", self.MINE, "遊戲", [], []))

    def test_seen_on_both(self):
        self.write(device="PC/MB")
        self.rows()
        self.assertEqual(self.batch()[0]["D5"], "PC/MB")

    def test_it_has_to_be_one_of_the_choices(self):
        self.not_written("裝置只能是：MOBILE、PC、PC/MB；寫在 device" if self.OTHER == "MOBILE" else "裝置只能是：PC、MOBILE、PC/MB；寫在 device", device="手機")
        self.not_written("裝置只能是", text=None, shots=None, same_as=2, device="手機")
        self.not_written("欄位：device", device=["PC"])
        self.sheet("手機板", "電腦板")  # 這本表單用別的選項，只能寫用過的
        self.not_written("裝置只能是：手機板、電腦板；寫在 device")
        self.write(device="電腦板")
        self.rows()
        self.assertEqual(self.batch()[0]["D5"], "電腦板")

    def test_one_about_the_back_office(self):
        """後台只在電腦上看：手機版那一次看到的也是 PC。"""
        self.write(type="後台畫面")
        self.rows()
        self.assertEqual(self.batch()[0]["D5"], "PC")

    # ---- 跟表單上的一列相同 ----

    def test_a_row_about_the_back_office(self):
        """後台的問題，手機版那一次也是在電腦上看到的：表單寫 PC 或 MOBILE 都對，不用改。AI 寫了 device 的照它的。"""
        for now, device, changes in (("PC", None, False), ("PC", "PC", False), ("PC", "PC/MB", True), ("MOBILE", None, self.MINE == "PC"), ("MOBILE", "PC", True)):
            with self.subTest(now=now, device=device):
                self.sheet(now, rows=[[*LISTED[0][:3], "後台畫面", *LISTED[0][4:]], *LISTED[1:]])
                self.same(device=device)
                self.assertEqual(self.changed()[1:], ([{"no": "1", "cell": "D2", "was": now, "value": "PC/MB"}] if changes else [], [], []))
                shutil.rmtree(os.path.join(self.session, "fill"), True)

    def test_the_other_device_is_added_to_the_same_row(self):
        self.same()
        r = self.rows()
        self.assertEqual((self.batch(), load(self.session, "fill", "batch-1.json")["cells"][0]["was"]), (({"D2": "PC/MB"}, {}), self.OTHER))
        found = last_json(r)
        self.assertEqual((found["batch"], found["bugs"], found["upload"], found["skipped"], found["notes"]), (1, [], None, [], []))
        self.assertEqual(found["devices"], [{"no": "1", "cell": "D2", "was": self.OTHER, "value": "PC/MB"}])
        self.assertIn("第 1 批：第 1 號的裝置改成 PC/MB", r.stdout)
        done = self.pasted()
        self.assertEqual((done["registered"], done["not_registered"], self.state()[0]), ([], [], "same_as"))
        self.assertEqual(self.changed(), (None, [], [], []))  # 寫完就沒有要寫的

    def test_nothing_to_change(self):
        for now in (self.MINE, "PC/MB"):
            with self.subTest(now):
                self.sheet(now)
                self.same()
                self.assertEqual(self.changed(), (None, [], [], []))

    def test_this_time_seen_on_both(self):
        """這次兩種裝置都看過：表單寫的跟這次測的相同，也要改。"""
        self.sheet(self.MINE)
        self.same(device="PC/MB")
        self.rows()
        self.assertEqual(self.batch()[0], {"D2": "PC/MB"})

    def test_blank_or_written_in_another_way(self):
        """看不出原本是哪一種裝置：不改，只提醒。"""
        for now, shown in (("", "第 1 號的裝置是空白的"), ("手機板", "第 1 號的裝置寫「手機板」")):
            with self.subTest(now):
                self.sheet(now)
                self.same()
                batch, devices, skipped, notes = self.changed()
                self.assertEqual((batch, devices, skipped, len(notes)), (None, [], [], 1))
                self.assertRegex(notes[0], f"^{shown}，沒有改.*{self.MINE}")

    def test_a_row_without_a_number(self):
        self.sheet(self.OTHER, rows=[["", *LISTED[0][1:]], *LISTED[1:]])
        self.same()
        self.assertEqual(self.changed()[1], [{"no": "", "cell": "D2", "was": self.OTHER, "value": "PC/MB"}])
        self.assertEqual(load(self.session, "fill", "batch-1.json")["cells"][0]["about"], "第 2 列的裝置")

    def test_two_problems_on_the_same_row(self):
        self.certain(None, item="case/1", observed=self.ENTRY)
        for now, count in ((self.OTHER, (1, 0)), ("", (0, 1))):  # 只改一次，也只提醒一次
            with self.subTest(now):
                self.sheet(now)
                self.same()
                self.same(key=self.CASE)
                _, devices, _, notes = self.changed()
                self.assertEqual((len(devices), len(notes)), count)
                shutil.rmtree(os.path.join(self.session, "fill"), True)

    def test_together_with_a_new_one(self):
        self.certain(None, item="case/1", observed=self.ENTRY)
        self.same()
        self.write(self.CASE, type="前台畫面", text="入口的圖沒有出現")
        r = self.rows()
        cells = self.batch()[0]
        self.assertEqual((cells["D2"], cells["D5"], cells["G5"], len(cells)), ("PC/MB", self.MINE, "甲 入口的圖沒有出現", 9))
        self.assertIn("第 1 批：第 4 號（", r.stdout)
        self.assertIn("、第 1 號的裝置改成 PC/MB", r.stdout)
        self.assertEqual([bug["no"] for bug in self.pasted()["registered"]], [4])
        self.assertEqual(self.changed(), (None, [], [], []))

    def test_the_row_moved(self):
        self.same()
        self.sheet("PC", self.OTHER, rows=[LISTED[1], LISTED[0]])
        self.assertEqual(self.changed()[1], [{"no": "1", "cell": "D3", "was": self.OTHER, "value": "PC/MB"}])

    def test_the_row_was_edited_a_little(self):
        self.same()
        self.sheet(self.OTHER, rows=[[*LISTED[0][:5], "甲 G9 說明頁打開以後是空白的", *LISTED[0][6:]], *LISTED[1:]])
        self.assertEqual(self.changed()[1], [{"no": "1", "cell": "D2", "was": self.OTHER, "value": "PC/MB"}])

    def test_the_row_is_gone(self):
        """原本那一列現在是別的問題，也沒有說明相同的列；或有兩列都相同：不猜是哪一列。"""
        self.same()
        for name, rows in (("another_problem", LISTED[1:]), ("twice", [LISTED[1], LISTED[0], LISTED[0]])):
            with self.subTest(name):
                self.sheet(self.OTHER, self.OTHER, self.OTHER, rows=rows)
                batch, devices, skipped, _ = self.changed()
                self.assertEqual((batch, devices, [each["key"] for each in skipped]), (None, [], [KEY]))
                self.assertRegex(skipped[0]["why"], "找不到.*第 2 列.*說明頁打開是空白的.*重新執行 write")

    def test_screenshots_are_not_put_on_a_row_of_the_sheet(self):
        """跟表單上的一列相同，截圖不會放進表單：不能不說，要提醒怎麼補。"""
        self.assertEqual(self.same()["reminders"], [])
        reminders = self.write(type=None, text=None, same_as=2)["reminders"]
        self.assertEqual(len(reminders), 1)
        self.assertRegex(reminders[0], "第 2 列.*截圖.*登記它的那一次測試")
        self.assertEqual((self.changed()[0], self.batch()), (1, ({"D2": "PC/MB"}, {})))

    def test_no_longer_a_problem(self):
        self.same()
        self.ruling("pass")
        self.assertEqual(self.changed(), (None, [], [], []))

    def test_same_as_another_one_of_this_test(self):
        """併到這次的另一筆：裝置寫在那一筆，這裡寫了不會有用，所以擋下。"""
        self.certain(None, item="case/1", observed=self.ENTRY)
        self.write()
        self.not_written("裝置寫在 甲:.*device", key=self.CASE, text=None, shots=None, same_as=KEY, device="PC/MB")
        self.same(KEY, key=self.CASE)
        self.rows()
        self.assertEqual(self.batch()[0]["D5"], self.MINE)

    def test_the_row_was_deleted(self):
        """用列號併過去的那一列，測試人員刪掉了：這一筆當場就跟著不登記，不會先叫人重新寫列號。"""
        self.write()
        self.rows()
        self.pasted()
        self.certain(None, item="case/1", observed=self.ENTRY)
        self.same(5, key=self.CASE)
        self.shown = [row for row in self.shown if row[0] != "4"]
        self.edit()
        self.assertEqual(self.changed()[:3], (None, [], []))
        self.assertEqual((self.state()[0], self.state(self.CASE)[0]), ("removed", "declined"))

    # ---- 沒有這一欄、舊的紀錄 ----

    def test_a_sheet_without_the_column(self):
        self.list()
        self.same()
        batch, devices, skipped, notes = self.changed()
        self.assertEqual((batch, devices, skipped, notes), (None, [], [], ["表單沒有這幾欄，沒有寫：裝置"]))
        self.write(device="PC/MB")
        self.assertEqual(self.changed()[3], ["表單沒有這幾欄，沒有寫：裝置"])
        self.assertNotIn("PC/MB", self.batch()[0].values())

    def test_records_written_before_there_was_a_device(self):
        self.write()
        self.without_device()
        self.rows()
        self.assertEqual(self.batch()[0]["D5"], self.MINE)

    def test_the_same_row_in_records_written_before_there_was_a_device(self):
        self.same()
        self.without_device()
        self.sheet("PC", rows=[[*LISTED[0][:3], "後台畫面", *LISTED[0][4:]], *LISTED[1:]])
        self.assertEqual(self.changed(), (None, [], [], []))
        self.sheet(self.OTHER)
        self.rows()
        self.assertEqual(self.batch()[0], {"D2": "PC/MB"})


class DevicesOnPhone(Devices):
    """手機版的那一次測試：每一項都跟電腦版相同，只是兩種裝置對調。"""

    PLATFORM, MINE, OTHER = "MOBILE", "MOBILE", "PC"


class OtherTest(DeviceColumn):
    """電腦版與手機版是兩次測試，共用一本表單。這次已經登記的，另一次也看到同一個問題：補上那一次的截圖，裝置改成兩種都有。"""

    ONLY_PICTURE = ({}, {"H5": "甲_04.png\n甲_04_2.png"})

    def setUp(self):
        super().setUp()
        self.sheet()
        self.registered()  # 第 4 號，在第 5 列
        self.there = self.other_test()

    def other_test(self, folder="checklist-other", label="示範站", **info):
        """另一次測試的資料夾：跟這次的相同，只有裝置是另一種。info 換掉 session.json 的欄位。"""
        session = os.path.join(os.path.dirname(self.session), folder)
        shutil.copytree(self.session, session)
        self.addCleanup(shutil.rmtree, session)
        run = {"id": "2", "order": "one_by_one", "sessions": [{"site": label, "folder": folder, "browser": "playwright-mobile"}]}
        rewrite(session, lambda found: found.update({"platform": self.OTHER, "run": run, **info}), "session.json")
        rewrite(session, lambda plan: plan.update(platform=self.OTHER), "plan.json")
        return session

    def shot(self, session=None, **kw):
        """另一次測試的一張截圖，完整路徑。"""
        session = session or self.there
        return common.absolute(os.path.join(session, evidence(session, **kw)))

    def add(self, *shots, **over):
        """替已經登記的補截圖。"""
        return self.write(**{"type": None, "text": None, "shots": list(shots), **over})

    def not_added(self, why, *shots, **over):
        return self.not_written(why, **{"type": None, "text": None, "shots": list(shots), **over})

    def test_the_screenshot_and_the_device_are_added(self):
        shot = self.shot()
        self.assertEqual(self.add(shot)["state"], "written")
        self.assertEqual(self.state()[1], f"第 4 號要補上{common.PLATFORMS[self.OTHER]}的截圖")
        record = jsonl(self.session, "bugs.jsonl")[-1]
        self.assertEqual((record["way"], record["shots"]), ("shots", [{"site": "示範站", "device": self.OTHER, "path": shot, "sha256": common.sha256_file(shot)}]))
        r = self.rows()
        self.assertEqual(self.batch(2), ({"D5": "PC/MB"}, {"H5": "甲_04.png\n甲_04_2.png"}))
        found = last_json(r)
        self.assertEqual((found["bugs"], found["devices"], found["skipped"], found["notes"]),
                         ([{"no": 4, "key": KEY}], [{"no": "4", "cell": "D5", "was": self.MINE, "value": "PC/MB"}], [], []))
        self.assertEqual((found["upload"]["files"], found["image_cells"]), (["甲_04_2.png"], [{"cell": "H5", "add": ["甲_04_2.png"]}]))
        self.assertEqual(read_bytes(os.path.join(found["upload"]["folder"], "甲_04_2.png")), read_bytes(shot))
        self.assertEqual(self.pasted(2)["registered"], [{"no": 4, "key": KEY}])
        self.assertEqual((self.state(), self.candidates()[KEY]["changed"]), (("registered", "第 4 號"), []))
        self.assertIsNone(last_json(self.rows())["batch"])  # 補過就沒有要寫的

    def test_only_the_picture_when_the_sheet_already_says_both(self):
        """另一次測試寫 same_as 時已經改過裝置：這一批沒有要貼的，只放圖片，一樣要核對過才算。"""
        self.edit(D5="PC/MB")
        self.add(self.shot())
        r = self.rows()
        self.assertEqual((self.batch(2), last_json(r)["devices"]), (self.ONLY_PICTURE, []))
        self.assertIn("這一批沒有要貼上的格子", r.stdout)
        self.assertNotIn("sheet_batch.py show", r.stdout)
        self.assertEqual(self.pasted(2)["registered"], [{"no": 4, "key": KEY}])
        self.assertEqual(self.state()[0], "registered")

    def test_a_batch_that_was_not_written(self):
        """整批不寫了的，截圖還沒有放進表單：要能再做一批。"""
        for name, device in (("with_the_device", self.MINE), ("only_the_picture", "PC/MB")):
            with self.subTest(name):
                n = 2 if device == self.MINE else 4
                self.edit(D5=device)
                self.add(self.shot())
                self.rows()
                self.assertEqual(self.left(n)["not_registered"], [{"no": 4, "key": KEY}])
                self.assertEqual(self.state()[0], "written")
                self.rows()
                self.assertEqual(self.batch(n + 1), self.batch(n))
                self.left(n + 1)

    def test_a_batch_with_a_new_one_that_was_not_written(self):
        """同一批裡還有新的一筆：整批不寫了，只補圖片的這一筆也不能算補好。"""
        self.edit(D5="PC/MB")
        self.certain(None, item="case/1", observed=self.ENTRY)
        self.write(self.CASE, type="前台畫面", text="入口的圖沒有出現")
        self.add(self.shot())
        self.rows()
        self.assertEqual({bug["key"] for bug in self.left(2)["not_registered"]}, {KEY, self.CASE})
        self.assertEqual((self.state()[0], self.state(self.CASE)[0]), ("written", "written"))

    def test_where_the_screenshot_may_come_from(self):
        """只收同一本表單、同一間遊戲商、另一種裝置的那一次測試。其他的照舊擋下，並說哪裡不對。"""
        mine = common.PLATFORMS[self.MINE]

        def broken(name, content):
            return lambda there: write_text(os.path.join(there, name), content)

        def without_provider(there):
            rewrite(there, lambda plan: plan.update(providers=[each for each in plan["providers"] if each["name"] != "甲"]), "plan.json")

        for name, why, change in (
            ("another_book", "不是同一本表單", lambda there: rewrite(there, lambda info: info["book"].update(id="BOOKOTHER001"), "session.json")),
            ("provider_not_tested_there", "沒有測甲", without_provider),
            ("the_same_device", f"也是{mine}", lambda there: rewrite(there, lambda info: info.update(platform=self.MINE), "session.json")),
            ("no_plan", "還沒有計畫", lambda there: os.remove(os.path.join(there, "plan.json"))),
            ("damaged_session", "讀不出來", broken("session.json", "{")),
            ("damaged_plan", "讀不出來", broken("plan.json", "{}")),
            ("copied_folder", "複製來的", lambda there: rewrite(there, lambda info: info["run"]["sessions"][0].update(folder="checklist-other"), "session.json")),
            ("not_a_test", "要放在", lambda there: os.remove(os.path.join(there, "session.json"))),
        ):
            with self.subTest(name):
                there = self.other_test("checklist-" + name)
                shot = self.shot(there)
                change(there)
                problems = self.not_added(why, shot)
                self.assertEqual(len(problems), 1)
                self.assertRegex(problems[0], f"要放在.*{re.escape(shot)}")
        outside, missing = os.path.join(self.there, "outside.png"), os.path.join(self.there, "evidence", "none.png")
        write_bytes(outside, PNG)
        for why, shot in (("要放在", outside), ("要放在", os.path.join(self.there, "evidence", "..", "outside.png")), ("沒有這張截圖", missing), ("要是截圖", self.shot(content=b"text"))):
            with self.subTest(why):
                self.not_added(why, shot)
        self.assertEqual(self.add(self.shot())["state"], "written")

    def test_only_after_it_was_registered(self):
        """還沒登記的、測試中看到不屬於任何項目的，照舊只收這次測試的截圖。"""
        self.certain(None, item="case/1", observed=self.ENTRY)
        self.not_written("要放在這次測試的", self.CASE, text="入口的圖沒有出現", shots=[self.shot()])
        self.refused("要放在這次測試的", "finding", file={"provider": "甲", "game": None, "place": "大廳", "seen": "載入圖不清楚", "shots": [self.shot()]})

    def test_nothing_new(self):
        """已經登記的只能補另一種裝置還沒有放的截圖；沒有新的就擋下，不能記成好像有補。"""
        shot = self.shot()
        self.add(shot)
        self.rows()
        self.pasted(2)
        for name, shots in (("already_on_the_sheet", [shot]), ("of_this_test", [evidence(self.session)]), ("both", [shot, evidence(self.session)])):
            with self.subTest(name):
                self.not_added("第 4 號.*另一種裝置", *shots)
        self.not_added("至少一張截圖")
        self.add(self.shot())  # 另外一張可以
        self.rows()
        self.assertEqual(self.batch(3), ({}, {"H5": "甲_04.png\n甲_04_2.png\n甲_04_3.png"}))

    def test_the_picture_was_not_put_in(self):
        """裝置貼好了、圖片沒有放進去，測試人員說明以後結束那一批：截圖還沒有補好，不能忘掉；再做一批，只剩圖片。"""
        self.add(self.shot())
        self.rows()
        self.edit(D5="PC/MB")
        check = ("sheet_batch.py", "check", "--session", self.session, "--batch", "2", "--after", "buglist")
        self.assertEqual(self.do(*check).returncode, 1)
        self.done(*check, "--accept", stdin="圖等一下再放")
        r = self.bug("done", "--batch", "2")
        self.assertEqual((last_json(r)["registered"], last_json(r)["not_registered"]), ([], [{"no": 4, "key": KEY}]))
        self.assertRegex(r.stdout, "第 4 號（遊戲動畫）沒有補好：.*重新執行 rows；不用補了.*shots 寫 \\[\\]")
        self.assertEqual(self.state(), ("written", f"第 4 號要補上{common.PLATFORMS[self.OTHER]}的截圖"))
        self.rows()
        self.assertEqual(self.batch(3), self.ONLY_PICTURE)

    def test_the_text_was_changed_but_the_picture_was_not_put_in(self):
        """說明換好了、圖片沒有放：記得的是新的說明。之後不補圖片、或再補別張，都找得到那一列，不會當成有人改過。"""
        text = "甲 G1 停止鍵按了沒有反應"
        self.add(self.shot(), text="停止鍵按了沒有反應")
        self.rows()
        self.edit(D5="PC/MB", G5=text)
        self.done("sheet_batch.py", "check", "--session", self.session, "--batch", "2", "--after", "buglist", "--accept", stdin="圖不用放")
        self.assertEqual(self.state(), ("written", f"第 4 號要補上{common.PLATFORMS[self.OTHER]}的截圖"))
        self.assertEqual(self.add()["state"], "registered")
        self.add(self.shot())
        self.rows()
        self.assertEqual(self.batch(3), self.ONLY_PICTURE)

    def test_taken_back(self):
        """補錯了，或測試人員說不用放：shots 寫 [] 就不補了。沒有要補的，不能寫空的。"""
        self.not_added("至少一張截圖")
        self.add(self.shot())
        self.assertEqual(self.add()["state"], "registered")
        self.assertEqual((self.state(), last_json(self.rows())["batch"]), (("registered", "第 4 號"), None))
        self.not_added("至少一張截圖")

    def test_written_again(self):
        """再寫一次就換掉：看的是還沒補以前的樣子，不會要求補原本那一張的站點。"""
        self.add(self.shot(self.other_test("checklist-c", "丙站")))
        self.assertEqual(self.state()[1], f"第 4 號要加上丙站、補上{common.PLATFORMS[self.OTHER]}的截圖")
        self.not_added("第 4 號.*另一種裝置", evidence(self.session))
        shot = self.shot()
        self.add(shot)
        self.assertEqual(self.state()[1], f"第 4 號要補上{common.PLATFORMS[self.OTHER]}的截圖")
        found = last_json(self.rows())
        self.assertEqual((self.batch(2)[0], found["upload"]["files"]), ({"D5": "PC/MB"}, ["甲_04_2.png"]))
        self.assertEqual(read_bytes(os.path.join(found["upload"]["folder"], "甲_04_2.png")), read_bytes(shot))

    def test_seen_on_another_site(self):
        """那一張是另一站的：站點也加上去。之後不能說那一站現在不算未通過。"""
        self.add(self.shot(self.other_test("checklist-c", "丙站")))
        self.rows()
        self.assertEqual(self.batch(2)[0], {"C5": "示範站/丙站", "D5": "PC/MB"})
        self.pasted(2)
        one = self.candidates()[KEY]
        self.assertEqual((one["state"], one["sites"], one["changed"]), ("registered", ["示範站", "丙站"], []))

    def test_a_site_somebody_added_already(self):
        self.edit(C5="丙站/示範站", D5="PC/MB")
        self.add(self.shot(self.other_test("checklist-c", "丙站")))
        self.rows()
        self.assertEqual(self.batch(2), self.ONLY_PICTURE)

    def test_one_about_the_back_office(self):
        """後台只在電腦上看，兩次測試都是 PC：只補截圖，裝置不動。"""
        self.certain(None, item="case/1", observed=self.ENTRY)
        self.write(self.CASE, type="後台畫面", text="入口的圖沒有出現")
        self.rows()
        self.pasted(2)
        self.assertEqual(self.shown[5][3], "PC")
        self.add(self.shot(), key=self.CASE)
        self.rows()
        self.assertEqual(self.batch(3), ({}, {"H6": "甲_05.png\n甲_05_2.png"}))

    def test_a_device_nobody_can_tell(self):
        """看不出原本是哪一種裝置：不改，提醒；截圖照樣補。"""
        for now, shown in (("", "第 4 號的裝置是空白的"), ("手機板", "第 4 號的裝置寫「手機板」")):
            with self.subTest(now):
                self.edit(D5=now)
                self.add(self.shot())
                found = last_json(self.rows())
                n = found["batch"]
                self.assertEqual((self.batch(n), found["devices"], len(found["notes"])), (self.ONLY_PICTURE, [], 1))
                self.assertRegex(found["notes"][0], f"^{shown}，沒有改.*{self.OTHER}")
                self.left(n)

    def test_a_sheet_without_the_column(self):
        self.shown = [[*row[:3], *row[4:]] for row in self.shown]
        self.edit()
        self.add(self.shot())
        found = last_json(self.rows())
        self.assertEqual((self.batch(2), found["notes"]), (({}, {"G5": "甲_04.png\n甲_04_2.png"}), ["表單沒有這幾欄，沒有寫：裝置"]))

    def test_without_an_image_folder(self):
        """這次沒有要放圖片：裝置照改。裝置也不用改的，沒有東西可以寫，要說原因。"""
        self.add(self.shot())
        self.rows(folder=None)
        self.assertEqual(self.batch(2), ({"D5": "PC/MB"}, {}))
        self.left(2)
        for now, notes in (("PC/MB", []), ("手機板", ["第 4 號的裝置寫「手機板」，沒有改"])):
            with self.subTest(now):
                self.edit(D5=now)
                found = last_json(self.rows(folder=None))
                self.assertEqual((found["batch"], [each["key"] for each in found["skipped"]], [note.split("；")[0] for note in found["notes"]]), (None, [KEY], notes))
                self.assertRegex(found["skipped"][0]["why"], "^第 4 號這次沒有要寫的格子，圖片也沒有放：沒有給資料夾")

    def test_pictures_somebody_added_by_hand(self):
        """有人自己在圖片格加過圖：檔名不能跟它重複。"""
        self.edit(D5="PC/MB", H5="甲_04.png\n甲_04_2.png")
        self.add(self.shot())
        self.rows()
        self.assertEqual(self.batch(2)[1], {"H5": "甲_04.png\n甲_04_2.png\n甲_04_3.png"})

    def test_only_the_screenshots_are_written(self):
        """類型、裝置這些不會跟著改：寫了就擋下，不能當成有改。"""
        for field, value in (("type", "前台畫面"), ("device", "PC/MB"), ("repeat", "無法複現"), ("same_as", 2), ("not_a_bug", "vague_message")):
            for text in (None, "轉軸停著不動"):
                with self.subTest(field=field, text=text):
                    self.not_added(f"第 4 號.*不要寫 {field}", self.shot(), text=text, **{field: value})

    def test_with_a_new_text(self):
        """補另一種裝置的截圖時，說明也可以一起換。只換說明、沒有要補的截圖，不行。"""
        self.not_added("至少一張截圖", text="轉軸停著不動")
        self.not_added("第 4 號.*另一種裝置", evidence(self.session), text="轉軸停著不動")
        self.assertEqual(self.add(self.shot(), text="轉軸停著不動")["text"], "甲 G1 轉軸停著不動")
        self.not_added("至少一張截圖", text="轉軸停著不動")  # 寫 [] 是不補了，不能只留下說明
        self.assertEqual(self.state()[1], f"第 4 號要補上{common.PLATFORMS[self.OTHER]}的截圖、換掉說明")
        self.rows()
        self.assertEqual(self.batch(2), ({"D5": "PC/MB", "G5": "甲 G1 轉軸停著不動"}, {"H5": "甲_04.png\n甲_04_2.png"}))
        self.pasted(2)
        self.assertEqual(self.state(), ("registered", "第 4 號"))

    def test_merged_into_the_row_before_its_text_changed(self):
        """用列號併過去以後，程式換掉了那一列的說明：還是認得出是哪一列，不用重新寫列號；之後被測試人員刪掉，也跟著不登記。"""
        self.certain(None, item="case/1", observed=self.ENTRY)
        self.write(self.CASE, type=None, text=None, shots=None, same_as=5)
        self.add(self.shot(), text="轉軸停著不動")
        self.rows()
        self.pasted(2)
        found = last_json(self.rows())
        self.assertEqual((found["batch"], found["skipped"], self.state(self.CASE)[0]), (None, [], "same_as"))
        with self.subTest("another_bug_has_the_number"):  # 內容完全不同：不能去改那一列的裝置
            rows = [list(row) for row in self.shown]
            self.edit(G5="甲 G9 背景的顏色跟其他遊戲不一樣", D5=self.OTHER)
            found = last_json(self.rows())
            self.assertEqual((found["batch"], [each["key"] for each in found["skipped"]]), (None, [self.CASE]))
            self.shown = rows
        self.shown = [row for row in self.shown if row[0] != "4"]
        self.edit()
        self.assertEqual([bug["no"] for bug in last_json(self.rows())["removed"]], [4])
        self.assertEqual((self.state()[0], self.state(self.CASE)[0]), ("removed", "declined"))

    def test_the_row_is_not_there(self):
        self.add(self.shot())
        self.shown[4][6] = "甲 G1 入口的圖沒有出現"
        self.edit()
        found = last_json(self.rows())
        self.assertEqual((found["batch"], [each["key"] for each in found["skipped"]]), (None, [KEY]))
        self.assertRegex(found["skipped"][0]["why"], "第 4 號")


class OtherTestOnPhone(OtherTest):
    """登記的是手機版那一次，補的是電腦版的截圖。"""

    PLATFORM, MINE, OTHER = "MOBILE", "MOBILE", "PC"


class Done(Registering):
    """登記以後。"""

    def test_registered_once(self):
        found = self.registered()
        self.assertEqual((found["registered"], found["not_registered"]), ([{"no": 4, "key": KEY}], []))
        self.assertEqual(self.state()[0], "registered")
        self.assertIn("第 4 號", self.state()[1])
        self.not_written("第 4 號")
        self.assertIsNone(last_json(self.rows())["batch"])

    def test_not_checked_yet(self):
        self.certain()
        self.write()
        self.rows()
        self.refused("還沒有核對", "done", "--batch", "1")
        self.refused("第 2 批不是登記 Bug 的", "done", "--batch", "2")

    def test_a_row_that_was_not_written(self):
        self.certain()
        self.certain(None, item="case/1", observed={"looked_at": "入口", "seen": "圖沒有出現"})
        self.write()
        self.write("甲:case/1", text="入口的圖沒有出現")
        self.rows()

        def only_the_first(rows):
            rows[5] = list(BLANK[0])
            return rows

        found = self.pasted(change=only_the_first, args=("--accept",), stdin="第二筆先不要")
        self.assertEqual((found["registered"], [bug["key"] for bug in found["not_registered"]]), ([{"no": 4, "key": KEY}], ["甲:case/1"]))
        self.assertEqual((self.state()[0], self.state("甲:case/1")[0]), ("registered", "written"))
        self.rows()
        self.assertEqual(self.batch(2)[0]["A6"], "5")

    def test_dropped(self):
        self.certain()
        self.write()
        self.rows()
        self.drop(1)
        self.assertEqual(last_json(self.bug("done", "--batch", "1"))["registered"], [])
        self.assertEqual(self.state()[0], "written")

    def test_the_result_changed_later(self):
        self.registered()
        self.assertEqual(self.candidates()[KEY]["changed"], [])
        self.ruling("pass")
        one = self.candidates()[KEY]
        self.assertEqual(one["state"], "registered")
        self.assertIn("示範站現在不算未通過（通過）", one["changed"][0])

    def test_seen_in_another_game_later(self):
        self.registered()
        self.certain("G3")
        self.assertIn("G3", self.candidates()[KEY]["changed"][0])

    def test_declined_after_it_was_registered(self):
        self.registered()
        self.bug("decide", "--key", KEY, "--register", "no", stdin="刪掉，這不是問題")
        state, why = self.state()
        self.assertEqual(state, "declined")
        self.assertIn("第 4 號", why)

    def test_another_test_declined_the_item(self):
        """這次已經登記的，不因為別次測試的決定改變。"""
        self.registered()
        for texts in (["轉軸沒有轉動的效果"], ["聲音沒有出來"]):
            self.declined_earlier(item_hash=self.item_hash(), texts=texts)
            self.assertEqual(self.state()[0], "registered")


class Removed(Registering):
    """登記以後，測試人員直接把那一列從表單刪掉，沒有說話。"""

    OTHER, MISSING = "甲:case/1", {"looked_at": "入口", "seen": "圖沒有出現"}
    NO_COLUMN = "表單沒有這幾欄，沒有寫：裝置"  # 樣本的表單沒有這一欄，每次都會提醒

    def without(self, *numbers):
        """表單上沒有這幾號了；重新讀取。"""
        self.shown = [row for row in self.shown if row[0] not in numbers]
        self.edit()

    def looked(self):
        """執行 rows：（標成刪除的編號, 提醒, 這次沒有寫的, 第幾批）。"""
        found = last_json(self.rows())
        return [bug["no"] for bug in found["removed"]], [note for note in found["notes"] if note != self.NO_COLUMN], found["skipped"], found["batch"]

    def removed(self):
        """登記成第 4 號，刪掉，rows 也看到了。"""
        self.registered()
        self.without("4")
        self.assertEqual(self.looked()[0], [4])

    def both(self, **over):
        """遊戲動畫登記成第 4 號，另一項也寫好；over 是另一項的寫法。"""
        self.certain()
        self.certain(None, item="case/1", observed=self.MISSING)
        self.write()
        self.write(self.OTHER, **over)
        self.rows()
        self.pasted()

    def known(self):
        """以後的測試也不再登記的。"""
        return load(self.home, "declined-bugs.json")["bugs"] if os.path.exists(os.path.join(self.home, "declined-bugs.json")) else []

    def read_earlier(self):
        """表單的這一份，改成很久以前讀的。"""
        rewrite(self.session, lambda capture: capture.update(captured_at="2026-01-01 00:00:00"), "lists", "raw", "buglist.json")

    def test_marked_without_asking(self):
        """標成測試人員刪除，不用問原因；說過一次就不再說。"""
        self.registered()
        self.assertEqual(self.looked(), ([], [], [], None))
        self.without("4")
        r = self.rows()
        found = last_json(r)
        self.assertEqual((found["removed"], found["skipped"], found["batch"], found["notes"][1:]), ([{"no": 4, "key": KEY}], [], None, [self.NO_COLUMN]))
        self.assertRegex(found["notes"][0], "^第 4 號不在表單上了.*測試人員刪除")
        self.assertIn(found["notes"][0], r.stdout)
        self.assertNotRegex(r.stdout, "decide|原話")
        read_at, record = load(self.session, "lists", "raw", "buglist.json")["captured_at"], jsonl(self.session, "bugs.jsonl")[-1]
        self.assertEqual({name: record[name] for name in record if name != "ts"}, {"type": "on_sheet", "key": KEY, "no": 4, "there": False, "read_at": read_at})
        self.assertEqual(self.state(), ("removed", f"第 4 號，{read_at} 讀的表單上已經沒有"))
        self.assertEqual(self.looked(), ([], [], [], None))

    def test_never_written_back(self):
        """刪掉以後別款遊戲也看到、再寫一次、換一種寫法：都不會寫回表單。"""
        self.removed()
        self.certain("G3")
        self.assertEqual((self.state()[0], self.candidates()[KEY]["changed"]), ("removed", []))
        for name, over in (("again", {}), ("shots", {"type": None, "text": None}), ("same_as", {"type": None, "text": None, "shots": None, "same_as": 2})):
            with self.subTest(name):
                self.not_written("測試人員刪除，現在不能寫（第 4 號", **over)
        self.assertEqual(self.looked(), ([], [], [], None))

    def test_what_was_waiting_is_not_written_either(self):
        """要補的截圖寫好了，還沒放進去，那一列就刪掉了。"""
        self.registered()
        self.certain("G3")
        with mock.patch("bugs.other_test", return_value=({"site": "示範站", "device": "MOBILE"}, None)):
            path = os.path.join(temp_dir(self), "evidence", "mobile.png")
            os.makedirs(os.path.dirname(path))
            write_bytes(path, PNG)
            self.assertEqual(self.write(type=None, text=None, shots=[path])["state"], "written")
        self.without("4")
        self.assertEqual((*self.looked()[::2], self.looked()[3], self.state()[0]), ([4], [], None, "removed"))

    def test_the_number_is_not_used_again(self):
        """用過的編號不再用：截圖的檔名會相同。同一次也登記新的。"""
        self.registered()
        self.without("4")
        self.certain(None, item="case/1", observed=self.MISSING)
        self.write(self.OTHER, text="入口的圖沒有出現")
        self.assertEqual((self.looked()[::3], self.batch(2)[0]["A5"], self.state()[0]), (([4], 2), "5", "removed"))

    def test_still_on_the_sheet(self):
        """整段改寫過、編號改過或清掉、換了位置：都還在，不是刪掉。說明裡很長的注單號，表單讀回來是記號，一樣認得。"""
        self.registered(bill_nos=["1234567890123456"], member="member01", bet_date="2026-12-29")
        rows, row = self.shown, self.shown[4]
        for name, changed in (("rewritten", [*rows[:4], [*row[:5], "完全改寫過的另一段話", *row[6:]], *rows[5:]]), ("another_number", [*rows[:4], ["7", *row[1:]], *rows[5:]]),
                              ("no_number", [*rows[:4], ["", *row[1:]], *rows[5:]]), ("moved", [rows[0], row, *rows[1:4], *rows[5:]]), ("twice", [*rows[:5], row, *rows[5:]])):
            with self.subTest(name):
                self.shown = changed
                self.edit()
                self.assertEqual((self.looked(), self.state()), (([], [], [], None), ("registered", "第 4 號")))

    def test_cannot_tell(self):
        """有隱藏的列、最後一筆後面沒有讀到、用的是核對以前讀的：看不出是不是刪掉了。要說出來，不能當成刪掉。"""
        self.both(text="入口的圖沒有出現")
        rows, raw = self.shown, os.path.join(self.session, "lists", "raw")
        without_row_5 = [*rows[:4], *rows[5:]], [n for n in range(1, len(rows) + 1) if n != 5]  # 前後的列都看得到，第 5 號也在
        for name, shown, nums, numbers in (("hidden", *without_row_5, "4"), ("nothing_after_the_last", rows[:4], None, "4、5")):
            with self.subTest(name):
                put_capture(self, raw, "buglist", shown, nums, gid=GID)
                removed, notes, _, _ = self.looked()
                self.assertEqual((removed, self.state()), ([], ("registered", "第 4 號")))
                self.assertRegex("".join(notes), f"沒有看到第 {numbers} 號，看不出是不是刪掉了.*清除篩選")
        with self.subTest("read_before_the_check"):
            self.without("4")
            self.read_earlier()
            removed, notes, _, _ = self.looked()
            self.assertEqual((removed, self.state()), ([], ("registered", "第 4 號")))
            self.assertRegex("".join(notes), "buglist.json 是上次核對.*以前讀的.*重新讀取")
        with self.subTest("downloaded"):  # 下載的檔案，每一列都在裡面
            put_csv(self, raw, "buglist", rows[:4], gid=GID)
            self.assertEqual((self.looked()[0], self.state()[0]), ([4, 5], "removed"))

    def test_a_sheet_without_blank_rows(self):
        """表單剛好寫滿，最後一筆後面沒有別的列：後面還有編號更大的，那一列要是還在就一定讀得到。重新排過順序的看不出來。"""
        self.both(text="入口的圖沒有出現")
        rows = self.shown[:6]
        self.shown = [rows[0], rows[5], *rows[1:4]]
        self.edit()
        self.assertEqual(self.looked()[0], [])
        self.shown = rows
        self.without("4")
        self.assertEqual(self.looked()[:2], ([4], ["第 4 號不在表單上了，標成測試人員刪除：不會再登記，也不用問他原因"]))
        self.without("5")
        removed, notes, _, _ = self.looked()
        self.assertEqual((removed, self.state(self.OTHER)), ([], ("registered", "第 5 號")))
        self.assertRegex("".join(notes), "沒有看到第 5 號，看不出")

    def test_back_on_the_sheet(self):
        """他復原了那一列：改回已經登記，共用的紀錄也拿掉；以前說過話的不動。更早讀的那一份不算。"""
        self.registered()
        rows = self.shown
        self.declined_earlier(texts=["轉軸沒有轉動的效果"])
        self.without("4")
        self.assertEqual((self.looked()[0], [entry["quote"] for entry in self.known()]), ([4], ["這是遊戲本來的樣子", None]))
        self.shown = rows
        self.edit()
        self.read_earlier()
        self.assertEqual((self.looked()[0], self.state()[0]), ([], "removed"))
        self.edit()
        removed, notes, skipped, batch = self.looked()
        self.assertEqual((removed, skipped, batch, self.state()), ([], [], None, ("registered", "第 4 號")))
        self.assertRegex("".join(notes), "^第 4 號又在表單上了")
        self.assertEqual([entry["quote"] for entry in self.known()], ["這是遊戲本來的樣子"])
        self.assertEqual(self.looked(), ([], [], [], None))

    def test_another_bug_took_the_number(self):
        """刪掉以後，那個編號給了別的 Bug（例如另一次測試登記的）：還是刪掉了。只改了幾個字的，才是同一筆回來了。"""
        self.registered()
        rows, row = self.shown, self.shown[4]
        self.without("4")
        self.assertEqual(self.looked()[0], [4])
        self.shown = [*rows[:4], [*row[:5], "甲 G9 背景的顏色跟其他遊戲不一樣", *row[6:]], *rows[5:]]
        self.edit()
        self.assertEqual((self.looked(), self.state()[0], len(self.known())), (([], [], [], None), "removed", 1))
        self.edit(F5="甲 G1 轉軸沒有轉動的效果，請確認")
        self.assertEqual((self.looked()[1], self.state()[0], self.known()), (["第 4 號又在表單上了，改回已經登記"], "registered", []))

    def another_test(self, *game, item=MOTION, **observed):
        """換一次測試：沒有這一次的紀錄，又在同一項看到問題。"""
        for name in ("bugs.jsonl", "checks.jsonl", "audit.jsonl"):
            if os.path.exists(path := os.path.join(self.session, name)):
                os.remove(path)
        self.certain(*game, item=item, observed=observed)
        return self.state(f"甲:{item}")

    def test_later_tests_do_not_register_it_again(self):
        """以後的測試看到同一個問題也不登記，看到的不同才問。先把那一項改成通過、才發現那一列不見了，一樣記得是哪一項。"""
        self.registered()
        self.ruling("pass")
        self.without("4")
        self.assertEqual(self.looked()[0], [4])
        entry, = self.known()
        self.assertEqual((entry["provider"], entry["item_hash"], entry["texts"], entry["quote"]), ("甲", self.item_hash(), ["轉軸沒有轉動的效果"], None))
        state, why = self.another_test(looked_at="轉軸", seen="沒有轉動的效果")
        self.assertEqual(state, "declined")
        self.assertRegex(why, r"^在 \S+ \S+ 從表單刪掉過（轉軸沒有轉動的效果）$")
        state, why = self.another_test(looked_at="背景", seen="整個畫面都是黑的")
        self.assertEqual(state, "ask")
        self.assertRegex(why, "從表單刪掉過.*這次 示範站 G1 看到的不同")

    def test_the_same_problem_in_another_item(self):
        """刪掉以後，別的項目也看到同一個問題：寫成新的一筆會擋下，併到刪掉的那一筆就好，跟著不登記。"""
        self.removed()
        self.certain(None, item="case/1", observed=self.MISSING)
        self.not_written("從表單刪掉過.*same_as", key=self.OTHER)
        self.assertEqual(self.write(self.OTHER, type=None, text=None, shots=None, same_as=KEY)["state"], "declined")
        self.assertEqual((self.state(self.OTHER)[1], self.looked()), (f"併到 {KEY}，{self.state()[1]}", ([], [], [], None)))

    def test_merged_into_it_before(self):
        """登記以前就併到那一筆的，跟著不登記，不會變成要重新寫；以後的測試在那一項看到，也一樣。"""
        self.both(type=None, text=None, shots=None, same_as=KEY)
        rows = self.shown
        self.assertEqual(self.state(self.OTHER)[0], "same_as")
        for _ in range(2):  # 刪掉、復原、又刪掉
            self.shown = rows
            self.edit()
            self.looked()
            self.assertEqual((self.state(self.OTHER)[0], self.known()), ("same_as", []))
            self.without("4")
            self.assertEqual((self.looked()[::2], self.state()[0], self.state(self.OTHER)[0], len(self.known())), (([4], []), "removed", "declined", 2))
        self.assertEqual(self.another_test(None, item="case/1", **self.MISSING)[0], "declined")

    def test_merged_into_its_row(self):
        """登記以後才看到、用表單的列號併過去的，也跟著不登記。"""
        self.registered(bill_nos=["1234567890123456"], member="member01", bet_date="2026-12-29")
        self.certain(None, item="case/1", observed=self.MISSING)
        self.assertEqual(self.write(self.OTHER, type=None, text=None, shots=None, same_as=5)["state"], "same_as")
        self.without("4")
        self.assertEqual((self.looked()[::2], self.state(self.OTHER)[0], len(self.known())), (([4], []), "declined", 2))

    def test_merged_into_another_row(self):
        """跟表單上別的一列相同的，那一列還在：不能一起當成刪掉，以後的測試才不會漏掉它。"""
        self.both(type=None, text=None, shots=None, same_as=2)
        self.without("4")
        self.assertEqual((self.looked()[0], self.state(self.OTHER)[0], [entry["item_hash"] for entry in self.known()]), ([4], "same_as", [self.item_hash()]))

    def test_registered_again_when_the_tester_says_so(self):
        """他說還是要登記：從寫說明開始，用新的編號。之後再刪掉，也看得出來。"""
        self.removed()
        self.assertEqual(last_json(self.bug("decide", "--key", KEY, "--register", "yes", stdin="還是登記好了"))["state"], "to_write")
        self.assertEqual((self.known(), self.looked()), ([], ([], [], [], None)))
        self.write()
        self.rows()
        self.assertEqual(self.batch(2)[0]["A5"], "5")
        self.pasted(2)
        self.assertEqual((self.looked(), self.state()), (([], [], [], None), ("registered", "第 5 號")))
        self.without("5")
        self.assertEqual((self.looked()[0], self.state()[0]), ([5], "removed"))

    def test_registered_again_with_the_merged_one(self):
        """他說還是要登記：併到那一筆的也跟著算回來，截圖不會少；以後的測試在那一項看到，也照常登記。"""
        self.both(type=None, text=None, same_as=KEY)
        self.assertEqual(self.batch()[1]["G5"], "甲_04.png\n甲_04_2.png")
        self.without("4")
        self.assertEqual((self.looked()[0], len(self.known())), ([4], 2))
        self.bug("decide", "--key", KEY, "--register", "yes", stdin="還是登記好了")
        self.assertEqual(self.known(), [])
        self.write()
        self.assertEqual((self.state()[0], self.state(self.OTHER)[0]), ("written", "same_as"))
        self.rows()
        self.assertEqual(self.batch(2)[1]["G5"], "甲_05.png\n甲_05_2.png")

    def test_nothing_left_to_register(self):
        """那一項已經改成通過：沒有問題可以登記，先把結果更正。"""
        self.removed()
        self.ruling("pass")
        self.refused("現在不算未通過", "decide", "--key", KEY, "--register", "yes", stdin="還是登記好了")

    def test_what_the_tester_said(self):
        """他也說了不登記，在刪掉以前或以後都一樣；之後別款遊戲也看到，不再問。"""
        no = lambda: last_json(self.bug("decide", "--key", KEY, "--register", "no", stdin="這是遊戲商的規則"))["state"]
        self.registered()
        self.assertEqual(no(), "declined")
        self.without("4")
        self.assertEqual((self.looked()[0], self.state()[0], no()), ([4], "removed", "removed"))
        self.certain("G2")
        self.assertEqual(self.state()[0], "removed")

    def test_nothing_is_recorded_when_the_batch_is_refused(self):
        """這一次做不成批次：不見了的也不記，下一次再看。"""
        self.registered()
        self.without("4")
        self.certain(None, item="case/1", observed=self.MISSING)
        self.write(self.OTHER, text="入口的圖沒有出現")
        with mock.patch("sheet_batch.new", side_effect=common.Refused("上一批還沒有核對")):
            self.refused("上一批還沒有核對", "rows", "--before", "buglist")
        self.assertEqual(self.state()[0], "registered")
        self.assertEqual((self.looked()[::3], self.state()[0]), (([4], 2), "removed"))

    def test_nothing_is_written_when_the_shared_record_is_busy(self):
        """刪掉的也要記進共用的紀錄。別的程式正在寫那裡時，這一批也不做，不會做了一半才說沒有寫。"""
        self.registered()
        self.without("4")
        self.certain(None, item="case/1", observed=self.MISSING)
        self.write(self.OTHER, text="入口的圖沒有出現")
        real = common.locked
        with env_home(self.home), common.locked_home(), mock.patch.object(common, "locked", lambda folder: real(folder, 0)):
            self.refused("另一支程式正在寫", "rows", "--before", "buglist")
        self.assertEqual((self.looked()[::3], self.state()[0]), (([4], 2), "removed"))

    def test_shown_to_the_tester(self):
        self.removed()
        r = self.bug("ask", "--provider", "甲")
        self.assertEqual(last_json(r)["to_decide"], [])
        self.assertRegex(r.stdout, "沒有登記，請看一下對不對（1 個）\n.*遊戲動畫.*：測試人員刪除；第 4 號")
        self.assertEqual([one["key"] for one in load(self.session, "bugs-甲.json")["left_out"]], [KEY])


class Sites(Registering):
    """好幾站有同一個問題時只登記一筆。"""

    SITES = ("甲站", "乙站")

    def setUp(self):
        super().setUp()
        self.first, self.second = self.sessions

    def other(self):
        one = self.candidates()[KEY]
        return one["sites"], one["other_sites"]

    def test_one_bug_for_both(self):
        self.certain("G1", session=self.first)
        self.certain("G2", session=self.second)
        self.write()
        self.rows()
        self.assertEqual((self.batch()[0]["C5"], self.batch()[0]["F5"]), ("甲站/乙站", "甲 G1、G2 轉軸沒有轉動的效果"))
        self.assertEqual(self.candidates(), self.candidates(session=self.second))

    def test_the_sheet_wrote_the_sites_in_another_order(self):
        self.certain("G1", session=self.first)
        self.certain("G1", session=self.second)
        self.write()
        self.list([*LISTED[0][:2], "乙站/甲站", *LISTED[0][3:]])
        self.rows()
        self.assertEqual(self.batch()[0]["C3"], "乙站/甲站")

    def test_does_not_wait_for_the_other_site(self):
        self.certain("G1", session=self.first)
        self.assertEqual(self.other(), (["甲站"], {"乙站": "還沒測到這一項"}))
        self.saw("G1", session=self.second)
        self.reviewed(session=self.second)
        self.assertRegex(self.other()[1]["乙站"], "只看到一次")
        for name in ("checks.jsonl", "audit.jsonl"):
            os.remove(os.path.join(self.second, name))
        for game in ("G1", "G2", "G3", "G4", "G5"):
            self.saw(game, verdict="pass", session=self.second)
        self.reviewed(session=self.second)
        self.assertEqual(self.other(), (["甲站"], {"乙站": "通過"}))

    def test_a_site_that_cannot_be_used_is_listed(self):
        self.certain("G1", session=self.first)
        self.certain("G1", session=self.second)
        plan = os.path.join(self.second, "plan.json")
        good = read_bytes(plan)
        self.addCleanup(write_bytes, plan, good)
        rewrite(self.second, lambda found: found["entries"][0].update(needs=["look", "mobile"]), "plan.json")  # 要測的範圍改了；只改做法的文字不用重新確認
        sites, others = self.other()
        self.assertEqual(sites, ["甲站"])
        self.assertIn(PLAN_CHANGED, others["乙站"])
        self.assertIn(PLAN_CHANGED, last_json(self.bug("propose", "--provider", "甲"))["sites"]["乙站"])
        os.remove(plan)
        self.assertEqual(self.other()[1], {"乙站": "還沒有計畫"})

    def test_records_that_cannot_be_read(self):
        self.certain("G1", session=self.first)
        self.certain("G1", session=self.second)
        append_text(os.path.join(self.second, "checks.jsonl"), "{\n")
        self.assertRegex(self.other()[1]["乙站"], "checks.jsonl 第 3 行讀不出來")
        append_text(os.path.join(self.first, "bugs.jsonl"), "{\n")
        self.refused("bugs.jsonl 第 1 行讀不出來", "propose", "--provider", "甲")

    def test_the_records_are_in_the_first_site(self):
        """給哪一站的資料夾都一樣：看的是第一站的計畫有沒有確認。"""
        self.certain("G1", session=self.second)
        with mock.patch("plan_approve.approved", side_effect=lambda session: ["plan_changed"] if common.same_path(session, self.first) else []):
            self.refused(re.escape(PLAN_CHANGED), "decide", "--key", KEY, "--register", "no", stdin="不用", session=self.second)
        self.bug("decide", "--key", KEY, "--register", "no", stdin="不用", session=self.second)
        self.assertEqual([os.path.exists(os.path.join(session, "bugs.jsonl")) for session in self.sessions], [True, False])

    def test_a_problem_only_the_second_site_has(self):
        self.certain("G1", session=self.second)
        shot = common.absolute(os.path.join(self.second, evidence(self.second)))
        self.write(shots=[shot])
        self.rows()
        self.assertEqual((self.batch()[0]["C5"], self.batch()[1]["G5"]), ("乙站", "甲_04.png"))

    def test_another_site_sees_it_after_it_was_registered(self):
        self.certain("G1", session=self.first)
        self.write()
        self.rows()
        self.pasted()
        self.certain("G1", session=self.second)
        state, why = self.state()
        self.assertEqual(state, "add_site")
        self.assertIn("乙站", why)
        self.assertRegex(last_json(self.rows())["skipped"][0]["why"], "乙站")
        self.not_written("乙站的截圖", type=None, text=None)
        self.not_written("不要寫 type", shots=[common.absolute(os.path.join(self.second, evidence(self.second)))])
        self.write(type=None, text=None, shots=[common.absolute(os.path.join(self.second, evidence(self.second)))])
        self.assertEqual(self.state()[0], "written")
        self.rows()
        self.assertEqual(self.batch(2), ({"C5": "甲站/乙站"}, {"G5": "甲_04.png\n甲_04_2.png"}))
        self.assertEqual(self.pasted(2)["registered"], [{"no": 4, "key": KEY}])
        self.assertEqual((self.state()[0], self.candidates()[KEY]["sites"]), ("registered", ["甲站", "乙站"]))

    def test_the_picture_of_the_second_site_was_not_put_in(self):
        """站點加上去了、圖片沒有放進去就結束那一批：再做一批，只剩圖片。那一站的截圖不能說不補。"""
        without = lambda rows: [*rows[:4], [*rows[4][:6], "甲_04.png", *rows[4][7:]], *rows[5:]]
        self.seen_on_the_second_site()
        for text in (None, "停止鍵按了沒有反應"):
            with self.subTest(text):
                self.write(**self.second_site(text=text))
                self.not_written("乙站的截圖", type=None, text=None, shots=[])
                n = last_json(self.rows())["batch"]
                if text is None:
                    self.left(n)
        self.assertEqual(self.pasted(n, change=without, args=("--accept",), stdin="圖等一下再放")["not_registered"], [{"no": 4, "key": KEY}])
        self.assertEqual(self.state(), ("written", "第 4 號要補上乙站的截圖"))
        self.rows()
        self.assertEqual(self.batch(n + 1), ({}, {"G5": "甲_04.png\n甲_04_2.png"}))
        self.assertEqual(self.pasted(n + 1)["registered"], [{"no": 4, "key": KEY}])
        self.assertEqual(self.state(), ("registered", "第 4 號"))

    def seen_on_the_second_site(self, game="G1", **over):
        """在甲站的 G1 登記過（over 是登記時寫的），後來乙站的 game 也看到。"""
        self.certain("G1", session=self.first)
        self.write(**over)
        self.rows()
        self.pasted()
        self.certain(game, session=self.second)

    def second_site(self, **over):
        """乙站的截圖；over 是另外寫的，例如 text。"""
        return {"type": None, "text": None, "shots": [common.absolute(os.path.join(self.second, evidence(self.second)))], **over}

    def add_second_site(self):
        self.seen_on_the_second_site()
        self.write(**self.second_site())

    def test_the_registered_row_moved_or_is_gone(self):
        self.add_second_site()
        rows = self.shown
        self.list(*rows[1:2], ["", *[""] * 10], *rows[2:5])
        self.rows()
        self.assertEqual(self.batch(2)[0], {"C6": "甲站/乙站"})
        self.drop(2, *rows[1:2], ["", *[""] * 10], *rows[2:5])
        for name, changed in (("another_problem", [*rows[1:4], [*rows[4][:5], "甲 G1 入口的圖沒有出現", *rows[4][6:]]]),
                              ("site_changed", [*rows[1:4], [*rows[4][:2], "丙站", *rows[4][3:]]])):
            with self.subTest(name):
                self.list(*changed)
                found = last_json(self.rows())
                self.assertIsNone(found["batch"])
                self.assertRegex(found["skipped"][0]["why"], "第 4 號")
        self.list(*rows[1:4])  # 測試人員刪掉了：乙站的也不用補
        found = last_json(self.rows())
        self.assertEqual((found["batch"], found["skipped"], found["removed"], self.state()[0]), (None, [], [{"no": 4, "key": KEY}], "removed"))

    def test_a_new_text_when_a_site_is_added(self):
        """加了站點，原本的說明不夠完整：可以一起換掉，跟自己原本的說明很像不用解釋。遊戲的名稱照現在看到的寫；核對時，那一格是這一批要寫的。"""
        self.seen_on_the_second_site("G2")
        self.assertIn("G2 也看到", self.candidates()[KEY]["changed"][0])
        found = self.write(**self.second_site(text="轉軸沒有轉動的效果，\n 按鈕也是"))
        text = "甲 G1、G2 轉軸沒有轉動的效果，\n按鈕也是"
        self.assertTrue(bug_rules.alike("轉軸沒有轉動的效果", bug_rules.problem_only(text, ["甲", "G1", "G2"])))
        self.assertEqual((found["state"], found["text"], self.state()[1]), ("written", text, "第 4 號要加上乙站、換掉說明"))
        record = jsonl(self.first, "bugs.jsonl")[-1]
        self.assertEqual((record["way"], record["text"], record["lines"], record["different"]), ("shots", "轉軸沒有轉動的效果，\n按鈕也是", [], None))
        self.rows()
        self.assertEqual(self.batch(2), ({"C5": "甲站/乙站", "F5": text}, {"G5": "甲_04.png\n甲_04_2.png"}))
        self.left(2)
        self.rows()
        self.assertEqual(self.batch(3)[0], {"C5": "甲站/乙站", "F5": text})  # 沒有寫進去的，再做一批還是一樣
        self.assertEqual(self.pasted(3)["registered"], [{"no": 4, "key": KEY}])
        one = self.candidates()[KEY]
        self.assertEqual((one["state"], one["why"], one["changed"]), ("registered", "第 4 號", []))
        self.assertIsNone(last_json(self.rows())["batch"])

    def test_the_text_stays_when_none_is_given(self):
        self.seen_on_the_second_site("G2")
        self.assertIsNone(self.write(**self.second_site())["text"])
        self.rows()
        self.assertEqual(self.batch(2)[0], {"C5": "甲站/乙站"})
        self.pasted(2)
        self.assertIn("G2 也看到", self.candidates()[KEY]["changed"][0])

    def test_the_new_text_follows_the_same_rules(self):
        self.seen_on_the_second_site()
        for name, why, over in (("too_long", "一到兩句話", {"text": "轉軸不動。按鈕不動。背景不動。"}), ("hidden_by_the_browser", "不能有 =", {"text": "轉軸 = 不動"}),
                                ("starts_with_the_provider", "不要用遊戲商開頭", {"text": "甲的轉軸不動"}), ("empty", "text 要寫問題是什麼", {"text": " "}),
                                ("like_another_row", "第 2 列.*很像.*different.*測試人員決定", {"text": "說明頁打開是空白的"}),
                                ("half_a_bet", "member 與 bet_date", {"text": "轉軸停著不動", "bill_nos": ["N1"]}),
                                ("a_bet_without_a_text", "第 4 號.*不要寫 member、bet_date", {"member": "member01", "bet_date": "2026-12-29"}),
                                ("another_field", "第 4 號.*不要寫 repeat", {"text": "轉軸停著不動", "repeat": "無法複現"})):
            with self.subTest(name):
                self.assertEqual(len(self.not_written(why, **self.second_site(**over))), 1)
        self.not_written("乙站的截圖", type=None, text="轉軸停著不動")  # 有新的說明，一樣要有那一站的截圖
        self.assertEqual(self.write(**self.second_site(text="說明頁打開是空白的", different="這一筆是遊戲裡面的說明頁"))["state"], "written")

    def test_a_text_the_tester_changed_is_kept(self):
        """登記以後，測試人員自己改過說明：不會換掉，要說出來；沒有寫 text 的照樣加站點與截圖。"""
        self.seen_on_the_second_site()
        mine, theirs = "甲 G1 轉軸沒有轉動的效果", "甲 G1 轉軸沒有轉動的效果，只有第三輪"
        self.edit(F5=theirs)
        problems = self.not_written("第 4 號的說明.*改過.*不要寫 text", **self.second_site(text="轉軸停著不動"))
        self.assertIn(theirs, problems[0])
        self.edit(F5=mine)
        self.write(**self.second_site(text="轉軸停著不動"))
        self.edit(F5=theirs)  # 寫好說明以後才改的
        found = last_json(self.rows())
        self.assertEqual((found["batch"], [each["key"] for each in found["skipped"]]), (None, [KEY]))
        self.assertRegex(found["skipped"][0]["why"], "第 4 號的說明.*改過.*不要寫 text")
        self.write(**self.second_site())
        self.rows()
        self.assertEqual(self.batch(2)[0], {"C5": "甲站/乙站"})

    def test_bets_in_the_new_text(self):
        """下注的那幾行：沒有重新寫就留著原本的，有寫就換掉。"""
        bet, line = {"bill_nos": ["N1"], "member": "member01", "bet_date": "2026-12-29"}, "注單號：N1\n下注帳號 member01，注單日期 2026/12/29"
        self.seen_on_the_second_site(text="派彩以後餘額沒有更新", different="遊戲不同", **bet)
        self.assertEqual(self.shown[4][5], "甲 G1 派彩以後餘額沒有更新\n" + line)
        for over, lines in (({}, line), ({"bill_nos": ["N1", "N2"], "member": "member02", "bet_date": "2026-12-30"}, "注單號：N1、N2\n下注帳號 member02，注單日期 2026/12/30")):
            with self.subTest(over):
                found = self.write(**self.second_site(text="派彩以後餘額少了 1.00", different="遊戲不同", **over))
                self.assertEqual(found["text"], "甲 G1 派彩以後餘額少了 1.00\n" + lines)
        self.rows()
        self.pasted(2)
        self.assertEqual(self.shown[4][5], "甲 G1 派彩以後餘額少了 1.00\n" + lines)

    def test_the_new_text_is_the_one_known_later(self):
        """換過說明以後，找那一列、決定不登記，看的都是新的說明。"""
        self.seen_on_the_second_site()
        self.write(**self.second_site(text="停止鍵按了沒有反應"))
        self.rows()
        self.pasted(2)
        self.bug("decide", "--key", KEY, "--register", "no", stdin="不用")
        self.assertIn("停止鍵按了沒有反應", load(self.home, "declined-bugs.json")["bugs"][0]["texts"])

    def test_findings_of_two_sites(self):
        keys = []
        for session in self.sessions:
            shot = common.absolute(os.path.join(session, evidence(session)))
            found = {"provider": "甲", "game": None, "place": "大廳", "seen": "載入圖不清楚", "shots": [shot]}
            keys.append(last_json(self.bug("finding", file=found, session=session))["key"])
            self.bug("decide", "--key", keys[-1], "--register", "yes", stdin="要")
        self.assertEqual(keys, ["甲:F1@甲站", "甲:F1@乙站"])
        self.assertTrue(os.path.exists(os.path.join(self.second, "findings.jsonl")))
        self.write(keys[0], text="載入圖不清楚")
        self.write(keys[1], text=None, same_as=keys[0], shots=[found["shots"][0]])
        self.rows()
        self.assertEqual((self.batch()[0]["C5"], self.batch()[1]["G5"]), ("甲站/乙站", "甲_04.png\n甲_04_2.png"))
        self.assertFalse(os.path.exists(os.path.join(self.second, "bugs.jsonl")))


class Asking(Registering):
    """整理給測試人員決定。"""

    def test_what_the_tester_sees(self):
        self.saw("G1")
        self.saw("G1", verdict="pass")
        self.reviewed()
        shot = self.saw(item="case/1", observed={"looked_at": "入口", "seen": "圖沒有出現"})
        found = {"provider": "甲", "game": "G2", "place": "說明頁", "seen": "字超出框外", "shots": [evidence(self.session)]}
        key = last_json(self.bug("finding", file=found))["key"]
        r = self.bug("ask", "--provider", "甲")
        text = r.stdout
        self.assertEqual(last_json(r)["to_decide"], [KEY, key])
        for words in ("先未通過後通過", STILL, "字超出框外", "還沒測完", "圖沒有出現"):
            self.assertIn(words, text)
        saved = load(self.session, "bugs-甲.json")
        self.assertEqual([one["key"] for one in saved["ask"]], [KEY, key])
        self.assertEqual([one["key"] for one in saved["to_do"]], ["甲:case/1"])
        self.assertIn(shot, saved["to_do"][0]["seen"][0]["shots"][0])

    def test_what_was_left_out_is_shown_too(self):
        self.certain()
        self.write(text=None, shots=None, not_a_bug="game_art_english")
        r = self.bug("ask", "--provider", "甲")
        self.assertEqual(last_json(r)["to_decide"], [])
        self.assertIn("遊戲美術裡的英文", r.stdout)

    def test_decide_needs_words_and_a_known_problem(self):
        self.saw("G1")
        self.refused("沒有收到測試人員的原話", "decide", "--key", KEY, "--register", "yes")
        self.refused("沒有「甲:case/1」", "decide", "--key", "甲:case/1", "--register", "no", stdin="不用")
        with mock.patch("plan_approve.approved", return_value=["plan_changed"]):
            self.refused(re.escape(PLAN_CHANGED), "decide", "--key", KEY, "--register", "no", stdin="不用")
        self.bug("decide", "--key", KEY, "--register", "yes", stdin="一次就要登記")
        self.assertEqual(self.state()[0], "to_write")
        self.saw("G2")  # 測試人員沒有看過這一款，還是要複查、再測一次
        self.assertEqual(self.candidates()[KEY]["games"], ["G1"])


class Commands(Registering):
    """用命令列執行：編碼、參數、退出碼，以及給報告用的函式。"""

    def test_from_the_command_line(self):
        self.certain()
        path = os.path.join(temp_dir(self), "bug.json")
        write_json(path, {"key": KEY, "type": "遊戲", "text": "轉軸沒有轉動的效果", "shots": [evidence(self.session)], "bill_nos": ["N100"], "round_nos": ["R7"],
                          "member": "member01", "bet_date": "2026-12-29"})
        env = {"CHECKLIST_HOME": self.home}
        for args, want in ((("propose", "--provider", "甲"), "to_write"),
                           (("write", "--before", "buglist", "--file", path), "甲 G1 轉軸沒有轉動的效果\\n注單號：N100\\n局號 R7\\n下注帳號 member01，注單日期 2026/12/29"),
                           (("rows", "--before", "buglist"), "第 1 批")):
            r = run("bugs.py", *args[:1], "--session", self.session, *args[1:], env=env)
            self.assertEqual(r.returncode, 0, r.stderr)
            self.assertTrue(last_json(r)["ok"])
            self.assertIn(want, r.stdout)
        r = run("bugs.py", "decide", "--session", self.session, "--key", KEY, "--register", "maybe", env=env)
        self.assertEqual((r.returncode, last_json(r)["ok"]), (2, False))

    def test_without_the_removed_programs(self):
        """下注、注單、判定的程式搬走以後照樣能執行。有未通過的結果時才會用到報告的程式（summary.py），所以要用有未通過的資料夾試。"""
        self.certain()
        start = ("import os, runpy, sys\nsys.modules.update(dict.fromkeys({gone!r}))\nsys.argv = sys.argv[1:]\nsys.path.insert(0, os.path.dirname(sys.argv[0]))\n"
                 "{more}runpy.run_path(sys.argv[0], run_name='__main__')\n")
        env = {key: value for key, value in {**os.environ, "CHECKLIST_HOME": self.home, "PYTHONUTF8": "0"}.items() if key != "PYTHONIOENCODING"}  # 同 run()
        args = [os.path.join(CK, "bugs.py"), "propose", "--session", self.session, "--provider", "甲"]
        r = subprocess.run([sys.executable, "-c", start.format(gone=sorted(GONE), more=""), *args], cwd=ROOT, env=env, capture_output=True)
        self.assertEqual(r.returncode, 0, r.stderr.decode("utf-8", "replace"))
        found = json.loads(r.stdout.decode("utf-8").rstrip().split("\n")[-1])
        self.assertEqual([(one["key"], one["state"], one["seen"][0]["text"]) for one in found["candidates"]], [(KEY, "to_write", f"轉軸：{STILL}")])
        r = subprocess.run([sys.executable, "-c", start.format(gone=sorted(GONE), more="import bets\n"), *args], cwd=ROOT, env=env, capture_output=True)
        self.assertIn("import of bets halted", r.stderr.decode("utf-8", "replace"))  # 這樣擋得住：有程式匯入它們就會失敗

    def test_a_folder_that_is_not_a_session(self):
        r = self.do("bugs.py", "propose", "--session", temp_dir(self), "--provider", "甲")
        self.assertEqual((r.returncode, last_json(r)["ok"]), (2, False))

    def test_for_the_report(self):
        self.certain()
        with env_home(self.home):
            self.assertEqual([one["state"] for one in bugs.about(self.session, "甲")], ["to_write"])

    def test_every_state_has_a_description(self):
        for state in bugs.STATES:
            self.assertIn(f"  {state} ", bugs.__doc__)


if __name__ == "__main__":
    unittest.main()
