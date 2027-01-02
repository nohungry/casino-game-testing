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
        for session in self.sessions:
            if os.path.exists(os.path.join(session, "review-off.json")):
                os.remove(os.path.join(session, "review-off.json"))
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


class ReviewTurnedOff(Registering):
    """測試人員說這次不用再複查（audit.py off）以後：沒有複查過的未通過不直接登記，請他決定。真的複查過而且同意的照舊。"""

    UNREVIEWED = "測試人員說不用再複查，這裡沒有複查過"

    def off(self):
        self.done("audit.py", "off", "--session", self.session, stdin="不用再複查了")

    def test_seen_twice_but_never_reviewed(self):
        self.saw("G1")
        self.saw("G1")
        self.off()
        self.assertEqual(self.state(), ("ask", f"示範站 G1：{self.UNREVIEWED}"))
        self.not_written(self.UNREVIEWED)
        self.bug("decide", "--key", KEY, "--register", "yes", stdin="要登記")
        one = self.candidates()[KEY]
        self.assertEqual((one["state"], one["games"]), ("to_write", ["G1"]))
        self.assertEqual(self.write()["state"], "written")

    def test_two_games_once_each_never_reviewed(self):
        self.saw("G1")
        self.saw("G2")
        self.off()
        self.assertEqual(self.state(), ("ask", f"示範站 G1：{self.UNREVIEWED}；示範站 G2：{self.UNREVIEWED}"))
        self.not_written(self.UNREVIEWED)

    def test_one_game_reviewed_and_one_not_is_not_reproduced(self):
        self.saw("G1")
        self.reviewed()
        self.saw("G2")
        self.off()
        state, why = self.state()
        self.assertEqual(state, "ask")
        self.assertIn("G1：只看到一次", why)
        self.assertIn(f"G2：{self.UNREVIEWED}", why)

    def test_only_one_of_the_two_rows_was_reviewed(self):
        self.saw("G1")
        self.reviewed()
        self.saw("G1")
        self.off()
        self.assertEqual(self.state()[0], "ask")

    def test_seen_only_once_is_still_to_be_tested_again(self):
        self.saw("G1")
        self.off()
        state, why = self.state()
        self.assertEqual(state, "to_do")
        self.assertIn("只看到一次", why)

    def test_reviewed_and_agreed_is_registered_as_before(self):
        for games in (("G1", "G1"), ("G1", "G2")):
            with self.subTest(games):
                self.setUp()
                for game in games:
                    self.saw(game)
                self.reviewed()
                self.off()
                self.assertEqual(self.state(), ("to_write", ""))

    # ---- 一部分複查過、一部分沒有：複查過的照舊登記，沒複查的要問，不能無聲消失 ----

    def asked(self):
        return last_json(self.bug("ask", "--provider", "甲"))["to_decide"]

    def one(self):
        return self.candidates()[KEY]

    def undecided(self):
        return self.one().get("undecided", [])

    def another_game(self, game="G2"):
        self.saw(game)
        self.saw(game)

    def noted(self):
        return "".join(last_json(self.rows())["notes"])

    def report(self):
        import form_report

        with mock.patch.object(common, "home_dir", return_value=self.home):
            found = form_report.BugReport(self.session, "甲", "示範站", usable=True)
            return "".join(found.lines()), found.total(), "".join(found.decisions())

    def decide(self, register, words="測試人員說的", *args):
        return self.bug("decide", "--key", KEY, "--register", register, *args, stdin=words).stdout

    def not_decided(self, why, register, *args):
        self.refused(why, "decide", "--key", KEY, "--register", register, *args, stdin="測試人員說的")

    def kept(self):
        """現在算數的遊戲、說不要的地方、還沒問到的地方。"""
        one = self.one()
        return one["games"], one.get("refused", []), one.get("undecided", [])

    def two_to_ask(self):
        self.certain()
        self.off()
        self.another_game("G2")
        self.another_game("G3")

    G2, G3 = "示範站 G2", "示範站 G3"

    def test_one_yes_one_no_in_either_order(self):
        for order in ((("yes", self.G2), ("no", self.G3)), (("no", self.G3), ("yes", self.G2))):
            with self.subTest(order):
                self.setUp()
                self.two_to_ask()
                for register, place in order:
                    self.decide(register, "這一款這樣", "--place", place)
                self.assertEqual((self.kept(), self.state()[0], self.asked()), ((["G1", "G2"], [self.G3], []), "to_write", []))
                self.assertEqual(self.write()["text"], "甲 G1、G2 轉軸沒有轉動的效果")

    def test_several_places_at_once(self):
        self.two_to_ask()
        self.decide("no", "都不用", "--place", self.G2, "--place", self.G3)
        self.assertEqual(self.kept(), (["G1"], [self.G2, self.G3], []))

    def test_an_answer_can_be_changed(self):
        self.two_to_ask()
        self.decide("yes", "都要")
        self.decide("no", "G2 改成不要", "--place", self.G2)
        self.assertEqual(self.kept(), (["G1", "G3"], [self.G2], []))
        self.decide("yes", "G2 還是要", "--place", self.G2)
        self.assertEqual(self.kept(), (["G1", "G2", "G3"], [], []))

    def test_yes_without_a_place_does_not_bring_back_what_he_refused(self):
        self.certain()
        self.off()
        self.another_game("G2")
        self.decide("no", "不要")
        self.not_decided("--place.*示範站 G2", "yes")
        self.another_game("G3")
        self.decide("yes", "要")
        self.assertEqual(self.kept(), (["G1", "G3"], [self.G2], []))

    def test_a_place_that_cannot_be_answered(self):
        self.two_to_ask()
        for register, args, why in (("no", ("--place", "示範站 G9"), "示範站 G9.*可以寫的.*示範站 G2.*示範站 G3"),
                                    ("no", ("--place", "示範站 G1"), "可以寫的"),
                                    ("no", ("--place", self.G2, "--whole"), "--whole.*--place"),
                                    ("yes", ("--whole",), "--whole 只用在")):
            with self.subTest(args):
                self.not_decided(why, register, *args)

    TWO_STEPS = "順序不能反.*--register yes.*--register no --place"

    def test_one_yes_one_no_when_nothing_was_reviewed(self):
        """整個問題都沒複查：--place 不能直接用，照訊息教的兩步做。"""
        self.another_game("G1")
        self.another_game("G2")
        self.off()
        self.assertEqual(self.state()[0], "ask")
        for register in ("yes", "no"):
            self.not_decided(f"{self.TWO_STEPS}.*示範站 G1、示範站 G2", register, "--place", self.G2)
        self.decide("yes", "G1 要")
        self.decide("no", "G2 不要", "--place", self.G2)
        self.assertEqual(self.kept(), (["G1"], [self.G2], []))
        self.assertEqual(self.write()["text"], "甲 G1 轉軸沒有轉動的效果")
        self.assertEqual(load(self.home, "declined-bugs.json")["bugs"] if os.path.exists(os.path.join(self.home, "declined-bugs.json")) else [], [])

    def test_what_he_refused_before_is_named_for_the_second_step(self):
        """以前整筆說不要、後來又看到沒複查的新款：第一步的 yes 會把以前不要的算回來，訊息要列出第二步還要寫誰。"""
        self.another_game("G1")
        self.off()
        self.decide("no", "G1 不用")
        self.another_game("G2")
        self.assertEqual(self.state()[0], "ask")
        self.not_decided(f"{self.TWO_STEPS}.*以前說過不要的也要列在第二步：示範站 G1", "no", "--place", self.G2)
        self.assertRegex(self.decide("yes", "G2 要"), "算進來的：示範站 G1、示範站 G2")
        self.decide("no", "G1 照舊不要", "--place", "示範站 G1")
        self.assertEqual(self.kept(), (["G2"], ["示範站 G1"], []))

    def test_refused_in_another_test_is_only_said_in_words(self):
        """以前的測試決定過不登記：紀錄沒有記是哪幾款，只能提醒。"""
        self.another_game("G1")
        self.off()
        self.declined_earlier(item_hash=self.item_hash(), texts=["完全不同的說明文字"])
        self.assertEqual(self.state()[0], "ask")
        self.not_decided(f"{self.TWO_STEPS}.*以前的測試決定過不登記這一項.*不要的也要列在第二步", "no", "--place", "示範站 G1")

    def test_nothing_refused_before_adds_nothing_to_the_message(self):
        self.another_game("G1")
        self.off()
        r = self.bug("decide", "--key", KEY, "--register", "no", "--place", "示範站 G1", stdin="不用", expect=2)
        self.assertIn("順序不能反", r.stderr)
        self.assertNotIn("以前", r.stderr)

    def test_the_two_steps_are_not_taught_when_they_do_not_work(self):
        """沒有執行 off 的 ask（先未通過後通過）：說要以後也沒有「沒複查的地方」可以說不要。"""
        self.saw("G1")
        self.saw("G1", verdict="pass")
        self.reviewed()
        self.assertEqual(self.state()[0], "ask")
        r = self.bug("decide", "--key", KEY, "--register", "no", "--place", "示範站 G1", stdin="不用", expect=2)
        self.assertNotIn("順序不能反", r.stderr)
        self.assertIn("不要寫 --place", r.stderr)

    def test_a_place_when_the_whole_problem_is_asked(self):
        self.another_game("G1")
        self.off()
        self.not_decided("整個問題", "yes", "--place", "示範站 G1")

    def test_no_again_does_not_cancel_the_confirmed_part(self):
        """取消整筆要明確加 --whole：第二次 no 不能把已經確定的一起取消，也不寫任何紀錄。"""
        self.registered()
        self.off()
        self.another_game()
        self.decide("no", "這個不用")
        self.not_decided("--whole", "no")
        self.assertEqual((self.state()[0], self.kept()), ("registered", (["G1"], [self.G2], [])))
        self.assertFalse(os.path.exists(os.path.join(self.home, "declined-bugs.json")))

    def test_a_confirmed_problem_is_cancelled_only_with_whole(self):
        for registered in (False, True):
            with self.subTest(registered=registered):
                self.setUp()
                self.registered() if registered else self.certain()
                self.not_decided("--whole", "no")
                printed = self.decide("no", "整筆都不要", "--whole")
                self.assertRegex(printed, "一起取消.*示範站 G1")
                self.assertEqual(self.state()[0], "declined")
                self.assertEqual(len(load(self.home, "declined-bugs.json")["bugs"]), 1)

    def test_whole_says_every_place_it_cancels(self):
        self.two_to_ask()
        self.decide("yes", "G2 要", "--place", self.G2)
        self.assertRegex(self.decide("no", "整筆都不要", "--whole"), "一起取消.*示範站 G1、示範站 G2、示範站 G3")

    # ---- 併到表單既有的那一列：那一列不是程式寫的，說要登記的要由測試人員補 ----

    ON_ROW = "表單第 2 列的說明沒有寫到 G2，請測試人員自己補"

    def same_as_a_row(self):
        self.certain()
        self.off()
        self.another_game()
        self.write(text=None, shots=None, same_as=2)

    def row_now(self, text):
        self.list([*LISTED[0][:5], text, *LISTED[0][6:]], *LISTED[1:])

    def test_yes_for_a_problem_that_is_a_row_of_the_sheet(self):
        self.same_as_a_row()
        self.assertIn(self.ON_ROW, self.decide("yes", "要"))
        self.assertIn(self.ON_ROW, self.noted())
        self.row_now("甲 G9、G2 說明頁打開是空白的")
        self.assertNotIn("沒有寫到", self.noted())

    def test_no_for_a_problem_that_is_a_row_of_the_sheet(self):
        self.same_as_a_row()
        self.assertNotIn("沒有寫到", self.decide("no", "不要"))
        self.assertNotIn("沒有寫到", self.noted())

    def test_another_row_that_took_the_number_does_not_hide_the_reminder(self):
        self.same_as_a_row()
        self.decide("yes", "要")
        self.row_now("甲 G2 說明頁打開是空白的")  # 沒有原本寫的 G9：不是原本那一列
        noted = self.noted()
        self.assertRegex(noted, "找不到原本那一列.*甲 G9 說明頁打開是空白的.*沒辦法確認有沒有寫到 G2.*請測試人員自己看")
        self.assertNotIn("第 2 列的說明沒有寫到", noted)  # 第 2 列現在是別的 Bug，不能叫他去改

    def row_of_site(self, site, number="1"):
        """第 2 列換成同說明的一列，站點是 site、編號是 number。"""
        self.list([number, LISTED[0][1], site, *LISTED[0][3:]], *LISTED[1:])

    def test_the_same_words_on_another_site_is_not_that_row(self):
        for number in ("1", ""):
            with self.subTest(number=number):
                self.setUp()
                if not number:
                    self.list(["", *LISTED[0][1:]], *LISTED[1:])
                self.same_as_a_row()
                self.decide("yes", "要")
                self.row_of_site("別的站", number)
                noted = self.noted()
                self.assertRegex(noted, "找不到原本那一列.*沒辦法確認有沒有寫到 G2")
                self.assertNotIn("表單第 2 列的說明沒有寫到", noted)

    def test_a_row_that_only_gained_a_site_is_still_that_row(self):
        self.same_as_a_row()
        self.decide("yes", "要")
        self.row_of_site("示範站/別的站")
        self.assertIn(self.ON_ROW, self.noted())

    def test_the_registered_row_cannot_be_found_any_more(self):
        self.registered()
        self.off()
        self.another_game()
        self.decide("yes", "要")
        self.list()
        noted = self.noted()
        self.assertRegex(noted, "找不到原本那一列.*沒辦法確認有沒有寫到 G2.*請測試人員自己看")
        self.assertNotIn("第 4 號的說明沒有寫到", noted)

    def test_a_longer_name_does_not_count_as_the_shorter_one(self):
        names = ["甲", "Sweet Bonanza", "Sweet Bonanza 1000", "轉盤", "大轉盤", "G1", "G10"]
        for text, name, found in (("甲 Sweet Bonanza 1000 打不開", "Sweet Bonanza", False), ("甲 Sweet Bonanza、Sweet Bonanza 1000 打不開", "Sweet Bonanza", True),
                                  ("甲 大轉盤 打不開", "轉盤", False), ("甲 大轉盤、轉盤 打不開", "轉盤", True), ("甲 G10 打不開", "G1", False), ("甲 G1、G10 打不開", "G1", True)):
            with self.subTest(text, name=name):
                self.assertEqual(bugs.mentions(text, name, names), found)

    def test_changing_to_no_after_it_was_written_says_to_take_it_out(self):
        """說要、登記了以後改成不要：說明裡那一款程式不改，要說出來。"""
        self.certain()
        self.off()
        self.another_game()
        self.decide("yes", "要")
        self.write()
        self.rows()
        self.pasted()
        self.assertRegex(self.decide("no", "G2 不要了", "--place", self.G2), "G2 已經寫在第 4 號的說明裡.*請測試人員自己改")

    def test_the_text_of_the_registered_one_already_has_the_game(self):
        self.registered()
        self.off()
        self.another_game()
        self.decide("yes", "要")
        rows = [list(row) for row in self.shown]
        row = next(row for row in rows if row[0] == "4")
        row[5] = row[5].replace("G1 ", "G1、G2 ")
        self.list(*rows, blank=[])
        self.assertNotIn("沒有寫到", self.noted())


    def test_a_game_reviewed_twice_is_registered_and_the_other_is_asked(self):
        self.certain()
        self.off()
        self.another_game()
        one = self.one()
        self.assertEqual((one["state"], one["games"], one.get("undecided")), ("to_write", ["G1"], ["示範站 G2"]))
        self.assertIn(self.UNREVIEWED, [entry["why"] for entry in one["seen"]])
        r = self.bug("ask", "--provider", "甲")
        self.assertEqual(last_json(r)["to_decide"], [KEY])
        self.assertRegex(r.stdout, "示範站 G2.*沒有複查過")
        self.assertEqual(self.write()["text"], "甲 G1 轉軸沒有轉動的效果")
        self.assertRegex(self.noted(), "遊戲動畫.*示範站 G2.*沒有複查過")
        self.assertEqual(self.batch()[0]["F5"], "甲 G1 轉軸沒有轉動的效果")

    def test_seen_after_it_was_registered(self):
        self.registered()
        self.off()
        self.another_game()
        self.assertEqual((self.one()["state"], self.undecided(), self.asked()), ("registered", ["示範站 G2"], [KEY]))
        self.assertRegex(self.noted(), "示範站 G2.*沒有複查過")
        lines, total, _ = self.report()
        self.assertRegex(lines, "示範站 G2 沒有複查過，沒有登記")
        self.assertNotIn("（G1、G2）", lines)
        self.assertRegex(total, "待測試人員決定 1 筆")

    def test_the_tester_says_yes(self):
        self.registered()
        self.off()
        self.another_game()
        self.decide("yes", "這個也要登記")
        one = self.one()
        self.assertEqual((one["games"], one.get("undecided"), self.asked()), (["G1", "G2"], None, []))
        self.assertIn("G2", one["changed"][0])

    def test_two_games_reviewed_once_each_and_a_third_not(self):
        """G1、G2 各看到一次、複查過，已經確定；G3 只看到一次、沒複查：另外問，不能無聲漏掉。"""
        self.saw("G1")
        self.saw("G2")
        self.reviewed()
        self.off()
        self.saw("G3")
        one = self.one()
        self.assertEqual((one["state"], one["games"], one.get("undecided")), ("to_write", ["G1", "G2"], ["示範站 G3"]))
        self.assertEqual(self.asked(), [KEY])

    def test_yes_after_registering_says_the_text_lacks_the_game(self):
        """已經登記的那一條，程式不改說明：說要登記以後，要說出少了哪一款、由誰補。"""
        self.registered()
        self.off()
        self.another_game()
        lacking = "第 4 號的說明沒有寫到 G2.*請測試人員自己在表單那一條補上"
        r = self.bug("decide", "--key", KEY, "--register", "yes", stdin="也要登記")
        self.assertRegex(r.stdout, lacking)
        self.assertRegex(self.noted(), lacking)
        self.assertRegex(self.report()[0], "登記以後在 G2 也看到")

    def test_the_tester_says_no(self):
        """只針對沒複查的那一部分：確定的照舊，不重複問；之後又有新的再問。"""
        for registered in (False, True):
            with self.subTest(registered=registered):
                self.setUp()
                if registered:
                    self.registered()
                else:
                    self.certain()
                self.off()
                self.another_game()
                self.decide("no", "這個不用")
                state = "registered" if registered else "to_write"
                self.assertEqual((self.one()["state"], self.one()["games"], self.undecided(), self.asked()), (state, ["G1"], [], []))
                self.assertNotIn("沒有複查過", self.noted())
                self.assertNotIn("沒有寫到", self.noted())
                self.assertFalse(os.path.exists(os.path.join(self.home, "declined-bugs.json")) and load(self.home, "declined-bugs.json")["bugs"])
                self.assertRegex(self.report()[0], "示範站 G2 沒有複查過，測試人員決定不登記")
                self.assertRegex(self.report()[2], "遊戲動畫.*示範站 G2.*不登記「這個不用」")
                self.another_game("G3")
                self.assertEqual((self.undecided(), self.asked()), (["示範站 G3"], [KEY]))
                self.decide("yes", "這個要")
                self.assertEqual((self.one()["games"], self.undecided()), (["G1", "G3"], []))  # 說不要的 G2 不跟著算進來

    def test_the_tester_changes_his_mind(self):
        self.registered()
        self.off()
        self.another_game()
        self.decide("no", "這個不用")
        self.decide("yes", "還是要", "--place", self.G2)
        self.assertEqual((self.one()["games"], self.undecided()), (["G1", "G2"], []))

    def test_yes_after_it_was_written_as_not_a_bug_needs_a_new_text(self):
        self.certain()
        self.off()
        self.another_game()
        self.write(text=None, shots=None, not_a_bug="game_art_english")
        self.decide("yes", "這個要登記")
        self.assertEqual(self.one()["state"], "to_write")

    def test_the_whole_problem_was_declined_and_a_new_game_appears(self):
        self.another_game("G1")
        self.off()
        self.decide("no", "不用")
        self.assertEqual(self.one()["state"], "declined")
        self.another_game()
        state, why = self.state()
        self.assertEqual(state, "ask")
        self.assertIn("G2", why)

    def test_a_correction_nobody_reviewed_is_not_taken_as_unreviewed(self):
        """複查不同意以後寫的更正本來就不用複查：它沒有任何複查紀錄，有沒有執行 off 都照確定的算。"""
        for turned_off in (False, True):
            with self.subTest(off=turned_off):
                self.setUp()
                self.saw("G1")
                self.reviewed("disagree")
                audits = jsonl(self.session, "audit.jsonl")
                audits[0]["ts"] = "2000-01-01 00:00:00"
                write_text(os.path.join(self.session, "audit.jsonl"), "".join(json.dumps(line, ensure_ascii=False) + "\n" for line in audits))
                self.saw("G2")
                self.reviewed()
                self.assertEqual(add_row(self, self.session, MOTION, platform=self.PLATFORM, verdict="fail", observed=MOVING, target=at("G1"), corrects=[1], note="重看截圖").returncode, 0)
                self.assertEqual(len(jsonl(self.session, "audit.jsonl")), 2)  # 更正那一筆沒有複查紀錄
                if turned_off:
                    self.off()
                self.assertEqual((self.state(), self.undecided()), (("to_write", ""), []))

    def test_declined_in_another_test_is_decided_as_a_whole(self):
        """整個問題因為以前的決定而不登記時，說一次要登記就要算數，不能只記到沒複查的那幾個地方。"""
        self.certain()
        self.off()
        self.another_game()
        self.declined_earlier(item_hash=self.item_hash(), texts=[f"轉軸：{STILL}"])
        self.assertEqual((self.one()["state"], self.undecided()), ("declined", []))
        self.decide("yes", "這次要登記")
        self.assertEqual((self.one()["state"], self.one()["games"]), ("to_write", ["G1", "G2"]))

    def test_all_reviewed_is_not_asked(self):
        self.certain()
        self.certain("G2")
        self.off()
        self.assertEqual((self.one()["games"], self.undecided(), self.asked()), (["G1", "G2"], [], []))

    def test_review_left_on_is_not_asked(self):
        self.registered()
        self.another_game()
        self.assertEqual((self.one()["state"], self.undecided(), self.asked()), ("registered", [], []))

    def test_the_testers_ruling_still_counts(self):
        for target in (("--game", "G1"), ()):
            with self.subTest(target):
                self.setUp()
                self.saw("G1")
                self.off()
                self.ruling("fail", *target)
                self.assertEqual(self.state()[0], "to_write")

    def test_a_correction_after_a_disagreement_counts_as_reviewed(self):
        self.saw("G1")
        self.reviewed("disagree")
        audits = jsonl(self.session, "audit.jsonl")
        audits[0]["ts"] = "2000-01-01 00:00:00"  # 不同意記下以後才寫的更正
        write_text(os.path.join(self.session, "audit.jsonl"), "".join(json.dumps(line, ensure_ascii=False) + "\n" for line in audits))
        self.assertEqual(add_row(self, self.session, MOTION, platform=self.PLATFORM, verdict="fail", observed=MOVING, target=at("G1"), corrects=[1], note="重看截圖").returncode, 0)
        self.saw("G2")
        self.reviewed()
        self.off()
        self.assertEqual(self.state(), ("to_write", ""))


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
        self.bug("decide", "--key", "甲:" + PICTURE, "--register", "no", "--whole", stdin="這不是問題")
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
        self.bug("decide", "--key", KEY, "--register", "no", "--whole", stdin="這個不用登記")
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
        self.bug("decide", "--key", KEY, "--register", "no", "--whole", stdin="不用")
        self.assertEqual(common.read_json(os.path.join(self.home, "declined-bugs.json"))["bugs"][0]["texts"], ["按鈕的顏色太淡", f"轉軸：{STILL}"])

    def test_the_same_item_declined_for_another_problem(self):
        """同一項以前決定過不登記，這次看到的不同：可能是另一個問題，要再問。"""
        self.bug("decide", "--key", KEY, "--register", "no", "--whole", stdin="這個不用登記")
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
        self.bug("decide", "--key", KEY, "--register", "no", "--whole", stdin="這款遊戲本來就這樣")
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


class Devices(Registering):
    """Buglist 的「裝置」欄。新的一筆沒有寫就是這次測的那一種；表單上已經有的同一個問題不另外登記；那一列只寫另一種的，程式不改，只提醒測試人員。"""

    MINE, OTHER = "PC", "MOBILE"
    CASE, ENTRY = "甲:case/1", {"looked_at": "入口", "seen": "圖沒有出現"}

    def setUp(self):
        super().setUp()
        self.certain()
        self.sheet(self.OTHER)

    @staticmethod
    def line(row, device):
        """沒有「裝置」欄的一列，在站點後面加上它。"""
        return [*row[:3], device, *row[3:]]

    def sheet(self, *devices, rows=LISTED):
        """表單有「裝置」欄，每一筆寫的是 devices；沒有給的是空白。"""
        devices = [*devices, *[""] * (len(rows) - len(devices))]
        self.list(*map(self.line, rows, devices), head=self.line(HEAD, "裝置"), blank=[self.line(row, "") for row in BLANK])

    def same(self, row=2, key=KEY, **over):
        """這個問題跟表單第 row 列是同一個。"""
        return self.write(key, text=None, shots=None, same_as=row, **over)

    def changed(self):
        """rows 的最後一行裡跟裝置有關的：（第幾批, 沒有寫的, 提醒）。"""
        found = last_json(self.rows())
        return found["batch"], found["skipped"], found["notes"]

    def reminded(self, who="第 1 號", now=None, seen=None):
        """只有一則提醒，沒有做批次：說是哪一列、寫什麼、這次在哪裡看到。"""
        batch, skipped, notes = self.changed()
        self.assertEqual((batch, skipped, len(notes)), (None, [], 1), notes)
        self.assertEqual(notes[0], f"{who}的裝置寫「{now or self.OTHER}」，同一個問題這次在 {seen or self.MINE} 也看到；程式不改表單上已經有的裝置，請測試人員自己改成 PC/MB")
        self.assertFalse(os.path.exists(os.path.join(self.session, "fill")))

    def without_device(self):
        """紀錄改成還沒有 device 的時候寫的樣子。"""
        records = jsonl(self.session, "bugs.jsonl")
        for record in records:
            del record["device"]
        write_text(os.path.join(self.session, "bugs.jsonl"), "".join(json.dumps(record, ensure_ascii=False) + "\n" for record in records))

    # ---- 新的一筆 ----

    def test_a_new_one_gets_the_device_of_this_test(self):
        self.write()
        self.assertIsNone(jsonl(self.session, "bugs.jsonl")[0]["device"])  # 沒有寫的不存預設值：併進別的項目以後，預設可能不同
        found = last_json(self.rows())
        self.assertEqual((self.batch()[0]["A5"], self.batch()[0]["D5"], self.batch()[0]["E5"], found["notes"]), ("4", self.MINE, "遊戲", []))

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
        """後台的問題，手機版那一次也是在電腦上看到的：表單寫 PC 或 MOBILE 都對，不用提醒。AI 寫了 device 的照它的。"""
        for now, device, seen in (("PC", None, None), ("PC", "PC", None), ("PC", "PC/MB", "PC 與 MOBILE"), ("MOBILE", None, "PC" if self.MINE == "PC" else None), ("MOBILE", "PC", "PC")):
            with self.subTest(now=now, device=device):
                self.sheet(now, rows=[[*LISTED[0][:3], "後台畫面", *LISTED[0][4:]], *LISTED[1:]])
                self.same(device=device)
                if seen:
                    self.reminded(now=now, seen=seen)
                else:
                    self.assertEqual(self.changed(), (None, [], []))

    def test_the_other_device_is_only_reminded(self):
        """表單上那一列只寫另一種裝置：不改（那一列可能是別人登記的，程式認不出來），只提醒。"""
        self.same()
        r = self.rows()
        self.assertIn(f"注意：第 1 號的裝置寫「{self.OTHER}」", r.stdout)
        self.assertNotIn("devices", last_json(r))
        self.reminded()
        self.assertEqual(self.state()[0], "same_as")

    def test_nothing_to_remind(self):
        for now in (self.MINE, "PC/MB"):
            with self.subTest(now):
                self.sheet(now)
                self.same()
                self.assertEqual(self.changed(), (None, [], []))

    def test_this_time_seen_on_both(self):
        """這次兩種裝置都看過：表單寫的跟這次測的相同，也要提醒。"""
        self.sheet(self.MINE)
        self.same(device="PC/MB")
        self.reminded(now=self.MINE, seen="PC 與 MOBILE")

    def test_blank_or_written_in_another_way(self):
        """看不出原本是哪一種裝置：不改，只提醒。"""
        for now, shown in (("", "第 1 號的裝置是空白的"), ("手機板", "第 1 號的裝置寫「手機板」")):
            with self.subTest(now):
                self.sheet(now)
                self.same()
                batch, skipped, notes = self.changed()
                self.assertEqual((batch, skipped, len(notes)), (None, [], 1))
                self.assertRegex(notes[0], f"^{shown}，沒有改.*{self.MINE}")

    def test_a_row_without_a_number(self):
        self.sheet(self.OTHER, rows=[["", *LISTED[0][1:]], *LISTED[1:]])
        self.same()
        self.reminded(who="第 2 列")

    def test_two_problems_on_the_same_row(self):
        self.certain(None, item="case/1", observed=self.ENTRY)
        for now in (self.OTHER, ""):  # 同一列只提醒一次
            with self.subTest(now):
                self.sheet(now)
                self.same()
                self.same(key=self.CASE)
                self.assertEqual(len(self.changed()[2]), 1)

    def test_together_with_a_new_one(self):
        self.certain(None, item="case/1", observed=self.ENTRY)
        self.same()
        self.write(self.CASE, type="前台畫面", text="入口的圖沒有出現")
        found = last_json(self.rows())
        cells = self.batch()[0]
        self.assertEqual((cells.get("D2"), cells["D5"], cells["G5"], len(cells), len(found["notes"])), (None, self.MINE, "甲 入口的圖沒有出現", 8, 1))
        self.assertEqual([bug["no"] for bug in self.pasted()["registered"]], [4])

    def test_the_row_moved(self):
        self.same()
        self.sheet("PC/MB", self.OTHER, rows=[LISTED[1], LISTED[0]])
        self.reminded()

    def test_the_row_was_edited_or_the_number_was_used_again(self):
        """原本那一列刪掉以後遞補的列可能編到同一號，同站、同遊戲商、說明只差幾個字：說明不完全相同就不認。"""
        self.same()
        for text in ("甲 G9 說明頁打開以後是空白的", "甲 G8 說明頁打開是空白的", "甲 G8 規則頁打開是空白的"):
            with self.subTest(text):
                shutil.rmtree(os.path.join(self.session, "fill"), True)
                self.sheet(self.OTHER, rows=[[*LISTED[0][:5], text, *LISTED[0][6:]], *LISTED[1:]])
                self.not_found("找不到.*第 2 列.*說明改過，或已經是別的問題.*重新執行 write")

    def test_only_the_spaces_differ(self):
        self.same()
        self.sheet("PC/MB", self.OTHER, rows=[LISTED[1], [*LISTED[0][:5], " 甲 G9  說明頁打開是空白的 ", *LISTED[0][6:]]])
        self.reminded()

    def test_only_the_provider_differs(self):
        """編號、站點、說明都相同，遊戲商那一欄不同：不是同一列。"""
        self.same()
        self.sheet(self.OTHER, rows=[[*LISTED[0][:4], "乙", *LISTED[0][5:]], *LISTED[1:]])
        self.not_found()

    def not_found(self, why="找不到.*第 2 列.*說明頁打開是空白的.*重新執行 write"):
        batch, skipped, notes = self.changed()
        self.assertEqual((batch, [each["key"] for each in skipped], notes), (None, [KEY], []))
        self.assertRegex(skipped[0]["why"], why)

    def test_the_row_is_gone(self):
        """原本那一列現在是別的問題，也沒有說明相同的列；或有兩列都相同：不猜是哪一列。"""
        self.same()
        for name, rows in (("another_problem", LISTED[1:]), ("twice", [LISTED[1], LISTED[0], LISTED[0]])):
            with self.subTest(name):
                self.sheet(self.OTHER, self.OTHER, self.OTHER, rows=rows)
                self.not_found()

    @staticmethod
    def look_alikes(number):
        """跟原本那一列很像、卻是別的 Bug 的三種。number 是它們的編號。"""
        date, site, kind, provider, text = LISTED[0][1:6]
        rest = LISTED[0][6:]
        return {"another_game": [number, date, site, kind, provider, text.replace("G9", "G8"), *rest],
                "another_provider": [number, date, site, kind, "乙", text.replace("甲", "乙", 1), *rest],
                "another_site": [number, date, "別的站", kind, provider, text, *rest]}

    def test_the_row_was_replaced_by_one_that_looks_the_same(self):
        """原本那一列刪掉了，遞補上來的很像、卻是別的 Bug：不可以說成是它。有編號與沒有編號的表單都一樣。"""
        for number, other_number in (("1", "4"), ("", "")):
            first = [number, *LISTED[0][1:]]
            self.sheet(self.OTHER, rows=[first, *LISTED[1:]])
            self.same()
            for name, other in self.look_alikes(other_number).items():
                with self.subTest(number=number, name=name):
                    shutil.rmtree(os.path.join(self.session, "fill"), True)  # 上一種紅了留下的批次，不讓它擋住這一種
                    self.sheet(self.OTHER, rows=[other, *LISTED[1:]])
                    self.not_found()

    def test_a_look_alike_was_inserted_above(self):
        """上方插入同說明、不同站的一列：提醒的是原本那一列（現在在第 3 列）。"""
        for number, other_number, who in (("1", "4", "第 1 號"), ("", "", "第 3 列")):
            with self.subTest(number):
                first = [number, *LISTED[0][1:]]
                self.sheet(self.OTHER, rows=[first, *LISTED[1:]])
                self.same()
                self.sheet("PC/MB", self.OTHER, rows=[self.look_alikes(other_number)["another_site"], first, *LISTED[1:]])
                self.reminded(who=who)

    def test_a_record_that_did_not_note_which_row_it_was(self):
        """以前寫的紀錄沒有記原本那一列的編號、站點、遊戲商：讀得進來，但認不出是哪一列，請它重新寫。"""
        self.same()
        records = jsonl(self.session, "bugs.jsonl")
        del records[-1]["listed"]
        write_text(os.path.join(self.session, "bugs.jsonl"), "".join(json.dumps(record, ensure_ascii=False) + "\n" for record in records))
        self.not_found("舊的紀錄.*第 2 列.*認不出是哪一列.*重新執行 write")
        self.same()
        self.reminded()

    def test_no_longer_a_problem(self):
        self.same()
        self.ruling("pass")
        self.assertEqual(self.changed(), (None, [], []))

    def test_same_as_another_one_of_this_test(self):
        """併到這次的另一筆：裝置寫在那一筆，這裡寫了不會有用，所以擋下。"""
        self.certain(None, item="case/1", observed=self.ENTRY)
        self.write()
        self.not_written("裝置寫在 甲:.*device", key=self.CASE, text=None, shots=None, same_as=KEY, device="PC/MB")
        self.same(KEY, key=self.CASE)
        self.rows()
        self.assertEqual(self.batch()[0]["D5"], self.MINE)

    # ---- 沒有這一欄、舊的紀錄 ----

    def test_a_sheet_without_the_column(self):
        self.list()
        self.same()
        self.assertEqual(self.changed(), (None, [], ["表單沒有這幾欄，沒有寫：裝置"]))
        self.write(device="PC/MB")
        self.assertEqual(self.changed()[2], ["表單沒有這幾欄，沒有寫：裝置"])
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
        self.assertEqual(self.changed(), (None, [], []))
        self.sheet(self.OTHER)
        self.reminded()


class DevicesOnPhone(Devices):
    """手機版的那一次測試：每一項都跟電腦版相同，只是兩種裝置對調。"""

    PLATFORM, MINE, OTHER = "MOBILE", "MOBILE", "PC"


class MobileOnlyItems(Registering):
    """計畫寫這一項要用手機版的畫面看（needs 有 mobile）：電腦版那一次測到的，裝置不是 PC。遊戲動畫要看手機版，case/1 不用。"""

    PLAN = {"entries": edit("遊戲動畫#1", needs=["look", "mobile"])}
    CASE, ENTRY = "甲:case/1", {"looked_at": "入口", "seen": "圖沒有出現"}

    def setUp(self):
        super().setUp()
        self.certain()

    def sheet(self, device="", kind="前台畫面"):
        """表單有「裝置」欄，第 2 列（第 1 號）寫 device。"""
        line = lambda row, value: [*row[:3], value, *row[3:]]
        self.list(line([*LISTED[0][:3], kind, *LISTED[0][4:]], device), *(line(row, "") for row in LISTED[1:]), head=line(HEAD, "裝置"), blank=[line(row, "") for row in BLANK])

    def device_written(self, n=1):
        self.rows()
        return self.batch(n)[0]["D5"]

    def test_the_default_is_mobile(self):
        self.sheet()
        self.write()
        self.assertEqual(self.device_written(), "MOBILE")

    def test_what_the_ai_wrote_comes_first(self):
        for device in ("PC", "PC/MB"):
            with self.subTest(device):
                self.setUp()
                self.sheet()
                self.write(device=device)
                self.assertEqual(self.device_written(), device)
                shutil.rmtree(os.path.join(self.session, "fill"), True)

    def test_the_back_office_is_still_pc(self):
        self.sheet()
        self.write(type="後台畫面")
        self.assertEqual(self.device_written(), "PC")

    def test_an_item_that_is_not_about_the_phone_is_still_pc(self):
        self.certain(None, item="case/1", observed=self.ENTRY)
        self.sheet()
        self.write(self.CASE, type="前台畫面", text="入口的圖沒有出現")
        self.assertEqual(self.device_written(), "PC")

    def test_one_problem_of_both_kinds_of_items_is_both(self):
        """併成一個問題的兩項，一項要看手機版、一項不用：兩種裝置都有。誰併到誰都一樣。"""
        for first, second in ((KEY, self.CASE), (self.CASE, KEY)):
            with self.subTest(first=first):
                self.setUp()
                self.certain(None, item="case/1", observed=self.ENTRY)
                self.sheet()
                self.write(first)
                self.write(second, text=None, shots=None, same_as=first)
                self.assertEqual(self.device_written(), "PC/MB")
                shutil.rmtree(os.path.join(self.session, "fill"), True)

    def same(self):
        self.write(text=None, shots=None, same_as=2)
        return last_json(self.rows())

    def test_a_row_that_says_mobile_is_not_said_to_be_seen_on_pc_too(self):
        for now in ("MOBILE", "PC/MB"):
            with self.subTest(now):
                self.sheet(now)
                found = self.same()
                self.assertEqual((found["batch"], found["notes"], found["skipped"]), (None, [], []))

    def test_a_row_that_says_pc_is_reminded(self):
        self.sheet("PC")
        self.assertEqual(self.same()["notes"], ["第 1 號的裝置寫「PC」，同一個問題這次在 MOBILE 也看到；程式不改表單上已經有的裝置，請測試人員自己改成 PC/MB"])

    # ---- 併到已經登記的那一筆 ----

    REMIND = "第 4 號的裝置寫「PC」，同一個問題這次在 MOBILE 也看到；程式不改表單上已經有的裝置，請測試人員自己改成 PC/MB"

    def merged_later(self, first=CASE, second=KEY, now=None, text=None):
        """first 先登記成第 4 號，second 之後寫 same_as 併進去；now、text 是表單上那一列後來被改成的裝置、說明。回傳 rows 的最後一行。"""
        self.certain(None, item="case/1", observed=self.ENTRY)
        self.sheet()
        self.write(first, type="前台畫面", text="入口的圖沒有出現")
        self.rows()
        self.pasted()
        changed = [list(row) for row in self.shown]
        row = next(row for row in changed if row[0] == "4")
        row[3], row[6] = now or row[3], text or row[6]
        head = [*HEAD[:3], "裝置", *HEAD[3:]]
        self.list(*changed, head=head, blank=[])
        self.write(second, text=None, shots=None, same_as=first)
        return last_json(self.rows())

    def test_merged_into_a_registered_one_that_says_pc_is_reminded(self):
        found = self.merged_later()
        self.assertEqual((found["batch"], found["notes"], found["skipped"]), (None, [self.REMIND], []))

    def test_merged_into_a_registered_one_that_has_the_device(self):
        for now, first, second in (("PC/MB", self.CASE, KEY), ("MOBILE", self.CASE, KEY), (None, KEY, self.CASE)):
            with self.subTest(now=now, first=first):
                self.setUp()
                found = self.merged_later(first, second, now=now) if now else None
                if found is None:  # 先登記的是手機版項目（寫 MOBILE），併進來的看手機版以外：PC 不在那一格
                    self.assertIn("這次在 PC 也看到", "".join(self.merged_later(first, second)["notes"]))
                else:
                    self.assertEqual(found["notes"], [])

    def test_the_registered_row_is_another_problem_now(self):
        found = self.merged_later(text="甲 別的問題")
        self.assertEqual((found["notes"], [each["key"] for each in found["skipped"]]), ([], [KEY]))
        self.assertRegex(found["skipped"][0]["why"], "第 4 號.*說明改過，或已經是別的問題")

    def test_a_row_about_the_back_office_may_say_either(self):
        for now in ("PC", "MOBILE"):
            with self.subTest(now):
                self.sheet(now, kind="後台畫面")
                self.assertEqual(self.same()["notes"], [])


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
        self.bug("decide", "--key", KEY, "--register", "no", "--whole", stdin="刪掉，這不是問題")
        state, why = self.state()
        self.assertEqual(state, "declined")
        self.assertIn("第 4 號", why)

    def test_another_test_declined_the_item(self):
        """這次已經登記的，不因為別次測試的決定改變。"""
        self.registered()
        for texts in (["轉軸沒有轉動的效果"], ["聲音沒有出來"]):
            self.declined_earlier(item_hash=self.item_hash(), texts=texts)
            self.assertEqual(self.state()[0], "registered")

    def test_the_tester_removed_the_row(self):
        self.registered()
        self.list()
        self.certain(None, item="case/1", observed={"looked_at": "入口", "seen": "圖沒有出現"})
        self.write("甲:case/1", text="入口的圖沒有出現")
        found = last_json(self.rows())
        self.assertRegex("".join(found["notes"]), "第 4 號不在表單上.*decide --register no --whole")
        self.assertEqual(self.batch(2)[0]["A5"], "5")  # 用過的編號不再用：截圖的檔名會相同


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
            self.refused(re.escape(PLAN_CHANGED), "decide", "--key", KEY, "--register", "no", "--whole", stdin="不用", session=self.second)
        self.bug("decide", "--key", KEY, "--register", "no", "--whole", stdin="不用", session=self.second)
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
        self.not_written("只要寫 shots", shots=[common.absolute(os.path.join(self.second, evidence(self.second)))])
        self.write(type=None, text=None, shots=[common.absolute(os.path.join(self.second, evidence(self.second)))])
        self.assertEqual(self.state()[0], "written")
        self.rows()
        self.assertEqual(self.batch(2), ({"C5": "甲站/乙站"}, {"G5": "甲_04.png\n甲_04_2.png"}))
        self.assertEqual(self.pasted(2)["registered"], [{"no": 4, "key": KEY}])
        self.assertEqual((self.state()[0], self.candidates()[KEY]["sites"]), ("registered", ["甲站", "乙站"]))

    def add_second_site(self):
        self.certain("G1", session=self.first)
        self.write()
        self.rows()
        self.pasted()
        self.certain("G1", session=self.second)
        self.write(type=None, text=None, shots=[common.absolute(os.path.join(self.second, evidence(self.second)))])

    def test_the_registered_row_moved_or_is_gone(self):
        self.add_second_site()
        rows = self.shown
        self.list(*rows[1:2], ["", *[""] * 10], *rows[2:5])
        self.rows()
        self.assertEqual(self.batch(2)[0], {"C6": "甲站/乙站"})
        self.drop(2, *rows[1:2], ["", *[""] * 10], *rows[2:5])
        for name, changed in (("gone", rows[1:4]), ("another_problem", [*rows[1:4], [*rows[4][:5], "甲 G1 入口的圖沒有出現", *rows[4][6:]]]),
                              ("site_changed", [*rows[1:4], [*rows[4][:2], "丙站", *rows[4][3:]]])):
            with self.subTest(name):
                self.list(*changed)
                found = last_json(self.rows())
                self.assertIsNone(found["batch"])
                self.assertRegex(found["skipped"][0]["why"], "第 4 號")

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


class ReviewTurnedOffSites(Registering):
    """好幾站：一站複查過、另一站沒有。"""

    SITES = ("甲站", "乙站")

    def setUp(self):
        super().setUp()
        self.first, self.second = self.sessions

    def seen_unreviewed_on_the_other_site(self, registered):
        if registered:
            self.registered()
        else:
            self.certain("G1", session=self.first)
        for session in self.sessions:
            self.done("audit.py", "off", "--session", session, stdin="不用再複查了")
        self.saw("G1", session=self.second)
        self.saw("G1", session=self.second)
        one = self.candidates()[KEY]
        self.assertEqual((one["sites"], one.get("undecided")), (["甲站"], ["乙站 G1"]))
        self.assertEqual(last_json(self.bug("ask", "--provider", "甲"))["to_decide"], [KEY])
        return one

    def test_before_registering(self):
        self.assertEqual(self.seen_unreviewed_on_the_other_site(False)["state"], "to_write")
        self.bug("decide", "--key", KEY, "--register", "yes", stdin="要")
        self.write()
        self.rows()
        self.assertEqual(self.batch()[0]["C5"], "甲站/乙站")

    def test_after_registering(self):
        self.assertEqual(self.seen_unreviewed_on_the_other_site(True)["state"], "registered")
        self.bug("decide", "--key", KEY, "--register", "yes", stdin="要")
        self.assertEqual(self.candidates()[KEY]["state"], "add_site")

    def report(self):
        import form_report

        with mock.patch.object(common, "home_dir", return_value=self.home):
            return "".join(form_report.BugReport(self.first, "甲", "甲站", usable=True).lines())

    def test_the_report_does_not_say_the_other_site_is_registered(self):
        self.seen_unreviewed_on_the_other_site(True)
        for words in ("沒有登記，待測試人員決定", "測試人員決定不登記"):
            with self.subTest(words):
                found = self.report()
                self.assertNotRegex(found, "（[^）]*乙站[^）]*）")
                self.assertIn(f"乙站 G1 沒有複查過，{words}", found)
                self.bug("decide", "--key", KEY, "--register", "no", stdin="乙站不用") if words.startswith("沒有登記") else None

    def test_yes_for_a_row_of_the_sheet_says_the_site_and_game_to_add(self):
        self.certain("G1", session=self.first)
        for session in self.sessions:
            self.done("audit.py", "off", "--session", session, stdin="不用再複查了")
        self.saw("G1", session=self.second)
        self.saw("G1", session=self.second)
        self.write(text=None, shots=None, same_as=2)
        words = "表單第 2 列的說明沒有寫到 G1、乙站，請測試人員自己補"
        self.assertIn(words, self.bug("decide", "--key", KEY, "--register", "yes", stdin="要").stdout)
        self.assertIn(words, "".join(last_json(self.rows())["notes"]))
        self.list([*LISTED[0][:2], f"{LISTED[0][2]}/乙站", *LISTED[0][3:5], "甲 G9、G1 說明頁打開是空白的", *LISTED[0][6:]], *LISTED[1:])
        self.assertNotIn("沒有寫到", "".join(last_json(self.rows())["notes"]))

    def test_say_no(self):
        self.seen_unreviewed_on_the_other_site(True)
        printed = self.bug("decide", "--key", KEY, "--register", "no", stdin="乙站不用").stdout
        self.assertNotIn("已經寫在", printed)  # G1 在甲站仍然算數
        one = self.candidates()[KEY]
        self.assertEqual((one["state"], one["sites"], one.get("undecided")), ("registered", ["甲站"], None))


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
