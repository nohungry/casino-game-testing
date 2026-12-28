# -*- coding: utf-8 -*-
"""checks_append.py：結果、裁決、少測、替補的寫入規定。

資料全部是編造的；要驗證的那一次用命令列執行，準備樣本的在同一個行程裡執行，純函式直接呼叫。
"""

import os, sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from checklist_samples import *  # noqa: E402,F403


class Append(unittest.TestCase):
    IMG, PRE = "電子/測試內容/遊戲入口圖#1", "電子/事前確認/是否有大廳#1"

    def setUp(self):
        self.s, self.home = self.fresh()

    def fresh(self, approved=True, session_kw=None, **plan):
        s, home = std_session(self, **(session_kw or {}))
        mk_plan(s, **plan)
        if approved:
            approve(self, s, home)
        return s, home

    def cli(self, verb, *args, s=None, stdin=None):
        return run("checks_append.py", verb, "--session", s or self.s, *args, stdin=stdin, env={"CHECKLIST_HOME": self.home}).returncode

    def ruling(self, item, *args, provider="甲", quote="照測試人員說的", s=None):
        return self.cli("ruling", "--item", item, "--provider", provider, *args, s=s, stdin=quote)

    G = staticmethod(lambda g: {"game": g, "entrance": None})

    def test_row_gets_sequence_time_and_evidence_details(self):
        self.assertEqual([add_row(self, self.s, x).returncode for x in ("case/1", "廠商名稱#1")], [0, 0])
        a, b = jsonl(self.s, "checks.jsonl")
        self.assertEqual((a["seq"], b["seq"], a["type"], a["scope"]), (1, 2, "row", "provider"))
        self.assertEqual(a["label"], "case 1 遊戲入口／遊戲商入口／電腦版：看{遊戲商}的遊戲商入口")
        self.assertRegex(a["ts"], r"^\d{4}-\d\d-\d\d \d\d:\d\d:\d\d$")
        self.assertEqual(len(a["evidence"][0]["sha256"]), 64)

    def test_time_and_sequence_come_from_the_program(self):
        add_row(self, self.s, "case/1", ts="2020-01-01 00:00:00", seq=99)
        a = jsonl(self.s, "checks.jsonl")[0]
        self.assertNotEqual(a["ts"], "2020-01-01 00:00:00")
        self.assertEqual(a["seq"], 1)

    def outside(s):
        p = os.path.join(os.path.dirname(s), "outside.png")
        write_bytes(p, b"x")
        return p

    RED = [
        ("not_approved", "case/1", {}),
        ("item_will_not_be_tested", "金額顯示#1", {}),
        ("item_answered_by_its_case", "廠商入口圖#1", {}),
        ("unknown_provider", "case/1", dict(provider="丙")),
        ("mobile", "case/1", dict(platform="MOBILE")),
        ("kind_differs", "case/1", dict(kind="text_match")),
        ("verdict_word", "case/1", dict(verdict="ok")),
        ("precheck_with_a_result", "是否有大廳#1", dict(verdict="pass")),
        ("game_scope_without_game", "遊戲入口圖#1", dict(target=G(None))),
        ("game_not_planned", "遊戲入口圖#1", dict(target=G("G99"))),
        ("provider_scope_with_game", "case/1", dict(target=G("G1"))),
        ("evidence_missing", "case/1", dict(evidence=["evidence/nope.png"])),
        ("evidence_outside", "case/1", lambda s: dict(evidence=["../" + os.path.basename(Append.outside(s))])),
        ("evidence_with_dots", "case/1", lambda s: dict(evidence=["evidence/../" + evidence(s)])),
        ("evidence_absolute", "case/1", lambda s: dict(evidence=[os.path.join(s, evidence(s))])),
        ("evidence_older_than_session", "case/1", lambda s: dict(evidence=[evidence(s, age=7200)])),
        ("evidence_from_the_drive_root", "case/1", lambda s: dict(evidence=[os.path.splitdrive(Append.outside(s))[1].replace("\\", "/")])),
        ("evidence_not_in_its_folder", "case/1", dict(evidence=["plan.json"])),
        ("observed_not_an_object", "case/1", dict(observed="正常")),
        ("target_without_entrance", "case/1", dict(target={"game": None})),
        ("evidence_not_a_list", "case/1", lambda s: dict(evidence=evidence(s))),
        ("searched_not_objects", "case/1", dict(verdict="no_feature", observed={"searched": ["遊戲選單"]})),
        ("searched_points_to_no_file", "case/1", dict(verdict="no_feature", observed={"searched": [{"place": "遊戲選單", "evidence": 1}]})),
        ("compared_text_not_an_object", "廠商名稱#1", dict(observed={"a": "甲", "b": "甲"})),
        ("looked_at_is_a_number", "case/1", dict(observed={"looked_at": 5, "seen": "正常"})),
        ("seen_is_a_list", "case/1", dict(observed={"looked_at": "畫面", "seen": ["正常"]})),
        ("answer_is_a_number", "是否有大廳#1", dict(observed={"answer": 1})),
        ("evidence_with_a_single_dot", "case/1", lambda s: dict(evidence=[evidence(s).replace("/", "/./")])),
        ("evidence_with_two_slashes", "case/1", lambda s: dict(evidence=[evidence(s).replace("/", "//")])),
        ("evidence_name_ends_with_a_dot", "case/1", lambda s: dict(evidence=[evidence(s) + "."])),
        ("evidence_name_ends_with_a_space", "case/1", lambda s: dict(evidence=[evidence(s) + " "])),
        ("evidence_is_the_folder", "case/1", dict(evidence=["evidence/"])),
        ("evidence_is_a_text_file", "case/1", lambda s: dict(evidence=[evidence(s, "結論.txt", content=b"pass")])),
        ("evidence_only_has_the_name_of_an_image", "case/1", lambda s: dict(evidence=[evidence(s, "a.png", content=b"pass")])),
    ]

    def test_red_samples_write_nothing(self):
        for name, suffix, over in self.RED:
            with self.subTest(name):
                s, _ = self.fresh(approved=name != "not_approved")
                self.assertEqual(add_row(self, s, suffix, **(over(s) if callable(over) else over)).returncode, 2)
                self.assertEqual(jsonl(s, "checks.jsonl"), [])

    def test_item_of_another_type_is_refused(self):
        s, _ = self.fresh(session_kw=dict(providers=[("甲", "電子"), ("乙", "捕魚")]))
        self.assertEqual(add_row(self, s, "電子/測試內容/廠商名稱#1", provider="乙").returncode, 2)
        self.assertEqual(add_row(self, s, "case/1", provider="乙").returncode, 2)
        self.assertEqual(add_row(self, s, "捕魚/測試內容/廠商名稱#1").returncode, 0)

    def test_entrance_scope(self):
        s, _ = self.fresh(entries=edit("case/1", scope="entrance"))
        for target, rc in (
            ({"game": None, "entrance": "9001/1"}, 0),
            ({"game": None, "entrance": "8002/1"}, 0),
            ({"game": None, "entrance": "7777/1"}, 2),
            ({"game": "G1", "entrance": "9001/1"}, 2),
            ({"game": None, "entrance": None}, 2),
        ):
            with self.subTest(target):
                self.assertEqual(add_row(self, s, "case/1", target=target).returncode, rc)

    def test_half_written_tail_does_not_swallow_the_next_row(self):
        add_row(self, self.s, "case/1")
        f = os.path.join(self.s, "checks.jsonl")
        append_bytes(f, '{"type":"row","seq":2,"item_id":"電'.encode("utf-8")[:-1])
        self.assertEqual(add_row(self, self.s, "廠商名稱#1").returncode, 0)  # cut inside a character
        lines = read_bytes(f).splitlines()
        self.assertEqual((len(lines), json.loads(lines[2])["seq"]), (3, 2))
        self.assertEqual(
            [self.cli("void-line", "--line", n, stdin=q) for n, q in (("1", "作廢"), ("9", "作廢"), ("2", ""), ("2", "當機留下的，作廢"))],
            [2, 2, 2, 0],
        )

    def test_ruling_records_quote_and_rows_it_was_based_on(self):
        add_row(self, self.s, "case/1", verdict="fail")
        self.assertEqual(self.ruling("case/1", "--verdict", "pass", quote="這個算通過"), 0)
        r = jsonl(self.s, "checks.jsonl")[1]
        self.assertEqual((r["type"], r["seq"], r["quote"], r["answer"]), ("ruling", 2, "這個算通過", None))
        self.assertEqual(r["based_on"], [{"seq": 1, "valid": True, "verdict": "fail", "answer": None, "disagreed": False}])

    def test_words_are_stored_exactly_as_sent(self):
        """金額、引號、反引號、換行都照原樣；只去掉 here-document 最後多出來的那個換行。"""
        add_row(self, self.s, "case/1", verdict="fail")
        words = "可以跳過，$100 以下的 `date` 不用管；\"這張\"與 '那張' 都算\n第二行\n"
        self.assertEqual(self.ruling("case/1", "--verdict", "pass", quote=words + "\n"), 0)
        self.assertEqual(jsonl(self.s, "checks.jsonl")[1]["quote"], words)

    def test_ruling_without_a_target_covers_the_item_and_its_cases(self):
        for x, t in (("遊戲入口圖#1", "G1"), ("遊戲入口圖#1", "G2"), ("case/2", "G1")):
            add_row(self, self.s, x, target=self.G(t))
        self.assertEqual(self.ruling(self.IMG, "--verdict", "cannot_test"), 0)
        self.assertEqual(self.ruling(self.IMG, "--game", "G2", "--verdict", "pass"), 0)
        a, b = jsonl(self.s, "checks.jsonl")[-2:]
        self.assertEqual((a["target"], b["target"]), (self.G(None), self.G("G2")))
        self.assertEqual([[x["seq"] for x in r["based_on"]] for r in (a, b)], [[1, 2, 3], [2]])
        main = ["G1", "G2", "G3", "G4", "G5"]
        self.assertEqual(({part: x["targets"] for part, x in a["covers"].items()}, b["covers"]), ({self.IMG: main, "case/2": main}, None))

    def test_ruling_knows_that_the_review_disagreed(self):
        add_row(self, self.s, "case/1")
        review_all(self, self.s, real="fail")
        self.assertEqual(self.ruling("case/1", "--verdict", "pass"), 0)
        self.assertIs(jsonl(self.s, "checks.jsonl")[1]["based_on"][0]["disagreed"], True)

    def test_ruling_needs_an_observation_with_evidence_of_the_current_plan(self):
        rule = lambda: self.ruling("case/1", "--verdict", "pass")
        self.assertEqual(add_row(self, self.s, "case/1", evidence=[]).returncode, 0)  # written, but never counts
        self.assertEqual(rule(), 2)
        add_row(self, self.s, "case/1")
        self.assertEqual(rule(), 0)
        mk_plan(self.s, entries=edit("case/1", expect="別的預期"))
        approve(self, self.s, self.home, replace=True)
        self.assertEqual(rule(), 2)  # nobody has looked at what the plan asks for now

    def test_precheck_is_ruled_with_an_answer(self):
        add_row(self, self.s, "是否有大廳#1")
        self.assertEqual(self.ruling(self.PRE, "--answer", "否"), 0)
        r = jsonl(self.s, "checks.jsonl")[1]
        self.assertEqual((r["verdict"], r["answer"]), ("answered", "否"))

    def test_ruling_red_samples_write_nothing(self):
        for x in ("case/1", "是否有大廳#1", "遊戲入口圖#1"):
            add_row(self, self.s, x)
        for name, item, args, kw in (
            ("empty_quote", "case/1", ["--verdict", "pass"], dict(quote="")),
            ("quote_of_invisible_characters", "case/1", ["--verdict", "pass"], dict(quote="\u200b\n")),
            ("unknown_item", "case/9", ["--verdict", "pass"], {}),
            ("unknown_provider", "case/1", ["--verdict", "pass"], dict(provider="丙")),
            ("game_not_planned", self.IMG, ["--game", "G99", "--verdict", "pass"], {}),
            ("verdict_word", "case/1", ["--verdict", "ok"], {}),
            ("nothing_observed", "case/2", ["--verdict", "pass"], {}),
            ("game_not_observed", self.IMG, ["--game", "G2", "--verdict", "pass"], {}),
            ("item_will_not_be_tested", "電子/測試內容/金額顯示#1", ["--verdict", "no_feature"], {}),
            ("verdict_on_a_precheck", self.PRE, ["--verdict", "pass"], {}),
            ("answer_on_an_item", "case/1", ["--answer", "是"], {}),
            ("answer_not_allowed", self.PRE, ["--answer", "也許"], {}),
            ("remember_a_pass", "case/1", ["--verdict", "pass", "--remember"], {}),
            ("remember_a_single_game", self.IMG, ["--game", "G1", "--verdict", "no_feature", "--remember"], {}),
        ):
            with self.subTest(name):
                self.assertEqual(self.ruling(item, *args, **kw), 2)
                self.assertEqual(len(jsonl(self.s, "checks.jsonl")), 3)
        self.assertFalse(os.path.exists(os.path.join(self.home, "decisions.json")))

    def test_only_a_remembered_no_feature_goes_to_home(self):
        add_row(self, self.s, "遊戲動畫#1")
        args = ("電子/測試內容/遊戲動畫#1", "--verdict", "no_feature")
        f = os.path.join(self.home, "decisions.json")
        self.assertEqual(self.ruling(*args), 0)
        self.assertFalse(os.path.exists(f))
        self.assertEqual(self.ruling(*args, "--remember"), 0)
        keys = list(load(f)["no_feature"])
        self.assertEqual(len(keys), 1)
        self.assertTrue(keys[0].startswith("示範站|甲|"))

    def test_another_ruling_takes_the_remembered_no_feature_back(self):
        anim, f = "電子/測試內容/遊戲動畫#1", os.path.join(self.home, "decisions.json")
        for name, args, left in (("the_same_result", ("--game", "G1", "--verdict", "no_feature"), 1), ("one_game_has_it", ("--game", "G1", "--verdict", "pass"), 0),
                                 ("the_whole_item", ("--verdict", "fail"), 0)):
            with self.subTest(name):
                add_row(self, self.s, "遊戲動畫#1")
                self.assertEqual(self.ruling(anim, "--verdict", "no_feature", "--remember"), 0)
                self.assertEqual(self.ruling(anim, *args), 0)
                self.assertEqual(len(load(f)["no_feature"]), left)

    def test_remember_writes_nothing_when_the_decisions_cannot_be_read(self):
        add_row(self, self.s, "遊戲動畫#1")
        for name, text in (("broken", "{"), ("other_content", '{"schema": 1}')):
            with self.subTest(name):
                write_text(os.path.join(self.home, "decisions.json"), text)
                args = ("--item", "電子/測試內容/遊戲動畫#1", "--provider", "甲", "--verdict", "no_feature", "--remember")
                r = run("checks_append.py", "ruling", "--session", self.s, *args, stdin="沒有", env={"CHECKLIST_HOME": self.home})
                self.assertEqual(r.returncode, 2)
                self.assertIn("decisions.json", last_json(r)["problems"][0])
                self.assertEqual(len(jsonl(self.s, "checks.jsonl")), 1)

    def test_every_refusal_says_what_is_wrong(self):
        """擋下來時要說對原因，測試人員才知道怎麼處理。"""
        s, home = self.fresh(session_kw=dict(providers=[("甲", "電子"), ("乙", "電子")]))

        def says(text, verb, *args, words="照測試人員說的"):
            with self.subTest(text, verb=verb):
                r = call("checks_append.py", verb, "--session", s, *args, stdin=words, home=home)
                self.assertEqual(r.returncode, 2)
                self.assertIn(text, last_json(r)["problems"][0])

        def done(verb, *args):
            self.assertEqual(call("checks_append.py", verb, "--session", s, *args, stdin="照測試人員說的", home=home).returncode, 0)

        self.assertIn("沒有這個證據檔", last_json(add_row(self, s, "case/1", evidence=["evidence/nope.png"]))["problems"][0])
        add_row(self, s, "case/1")
        add_row(self, s, "是否有大廳#1")
        says("還沒有任何附截圖的觀測", "ruling", "--item", "case/1", "--provider", "乙", "--verdict", "pass")  # 只看過甲的
        says("事前確認要用 --answer", "ruling", "--item", self.PRE, "--provider", "甲", "--answer", "否", "--verdict", "pass")
        says("清單裡沒有 case/9", "skip", "--item", "case/9")
        says("計畫沒有要測", "unskip", "--item", "電子/測試內容/金額顯示#1")
        done("skip", "--item", "case/1", "--provider", "甲")
        says("計畫沒有遊戲商「丙」", "unskip", "--item", "case/1", "--provider", "丙")
        says("清單裡沒有 case/9", "unskip", "--item", "case/9", "--provider", "乙")
        says("沒有「這次不測」的決定", "unskip", "--item", "case/1", "--provider", "乙")  # 不測的是甲
        done("unskip", "--item", "case/1")
        replace = lambda name, old, new: ("substitute", "--provider", name, "--from", old, "--to", new)
        says("計畫沒有遊戲商「丙」", *replace("丙", "G1", "G6"))
        for game, backup in (("G1", "G6"), ("G6", "G7"), ("G7", None)):
            for _ in range(3):
                add_row(self, s, self.IMG, target=self.G(game), verdict="fail")
            if backup:
                done(*replace("甲", game, backup))
        says("已經換成「G6」", *replace("甲", "G1", "G7"))
        says("替補遊戲都用完了", *replace("甲", "G7", "G8"))
        says("沒有第 99 行", "void-line", "--line", "99")

    def test_answers_seen_in_the_sheet_belong_to_their_own_question(self):
        s, home, _ = case_session(self, prechecks=(("是否有大廳", ""), ("錢包", "")), age_minutes=60)
        entry = next(e for e in load(s, "lists", "tabs.json")["to_capture"] if e["key"] == "checklist-電子")
        rows = checklist_rows(ITEMS, (("是否有大廳", ""), ("錢包", "")))
        next(r for r in rows if r[0] == "錢包")[2] = "單一錢包"
        put_capture(self, os.path.join(s, "lists", "raw"), entry["key"], rows, book_id=entry["book_id"], gid=entry["gid"])
        self.assertEqual(call("build_snapshot.py", "--session", s, home=home).returncode, 0)
        write_json(os.path.join(s, "evidence", "games-甲.json"), {"provider": "甲", "games": [f"G{n}" for n in range(1, 9)], "captured_at": "2026-12-28 10:00:00"})
        mk_plan(s)
        approve(self, s, home)
        for item, rc in ((self.PRE, 2), ("電子/事前確認/錢包#1", 0)):
            with self.subTest(item):
                self.assertEqual(add_row(self, s, item).returncode, 0)
                self.assertEqual(self.ruling(item, "--answer", "單一錢包", s=s), rc)

    def test_a_screenshot_that_was_replaced_is_not_a_new_observation(self):
        """新的畫面存成舊的檔名，先前那一筆的證據就不見了。"""
        p = evidence(self.s)
        self.assertEqual(add_row(self, self.s, "case/1", verdict="fail", evidence=[p]).returncode, 0)
        evidence(self.s, os.path.basename(p), content=PNG + b"another screen")
        self.assertIn("已經用在同一項", last_json(add_row(self, self.s, "case/1", verdict="fail", evidence=[p]))["problems"][0])

    def test_the_same_observation_cannot_be_written_twice(self):
        p = evidence(self.s)
        self.assertEqual([add_row(self, self.s, "case/1", verdict="fail", evidence=[p]).returncode for _ in range(2)], [0, 2])
        self.assertEqual(len(jsonl(self.s, "checks.jsonl")), 1)

    def test_the_same_screenshot_under_another_name_is_not_a_second_observation(self):
        p = evidence(self.s)
        self.assertEqual(add_row(self, self.s, "case/1", verdict="fail", evidence=[p]).returncode, 0)
        original = os.path.join(self.s, p)
        copied = evidence(self.s, content=read_bytes(original))
        os.utime(os.path.join(self.s, copied), (os.path.getmtime(original),) * 2)
        for name, over in (
            ("capital_letters", dict(evidence=["evidence/" + os.path.basename(p).upper()])),
            ("another_key_in_the_target", dict(evidence=[p], target={"game": None, "entrance": None, "x": 1})),
            ("copy_with_the_same_time", dict(evidence=[copied])),
        ):
            with self.subTest(name):
                self.assertEqual(add_row(self, self.s, "case/1", verdict="fail", **over).returncode, 2)
        self.assertEqual(len(jsonl(self.s, "checks.jsonl")), 1)

    def test_a_new_screenshot_that_looks_the_same_is_a_second_observation(self):
        same = PNG + b"broken image"
        for age in (5, 0):
            self.assertEqual(add_row(self, self.s, "case/1", verdict="fail", evidence=[evidence(self.s, age=age, content=same)]).returncode, 0)

    def test_target_keeps_only_its_two_fields(self):
        self.assertEqual(add_row(self, self.s, "case/1", target={"entrance": None, "game": None, "x": 1}).returncode, 0)
        self.assertEqual(jsonl(self.s, "checks.jsonl")[0]["target"], self.G(None))

    def test_ruling_on_what_the_current_plan_no_longer_has(self):
        anim = "電子/測試內容/遊戲動畫#1"
        for x, g in ((anim, "G1"), (self.IMG, "G7"), (self.IMG, "G1")):
            self.assertEqual(add_row(self, self.s, x, target=self.G(g)).returncode, 0)
        mk_plan(
            self.s,
            entries=edit("遊戲動畫#1", will_test=False, skip_reason="tester_excluded", skip_quote="這次不用"),
            providers=lambda ps: [{**ps[0], "games": [g for g in ps[0]["games"] if g["name"] != "G7"]}],
        )
        approve(self, self.s, self.home, replace=True)
        for name, item, args, rc in (
            ("no_longer_tested", anim, ["--game", "G1"], 2),
            ("game_no_longer_planned", self.IMG, ["--game", "G7"], 2),
            ("entrance_on_a_game_item", self.IMG, ["--game", "G1", "--entrance", "9001/1"], 2),
            ("still_planned", self.IMG, ["--game", "G1"], 0),
        ):
            with self.subTest(name):
                self.assertEqual(self.ruling(item, *args, "--verdict", "pass"), rc)

    def test_skip_needs_the_testers_words_and_a_known_item(self):
        item = "電子/測試內容/遊戲動畫#1"
        self.assertEqual(self.cli("skip", "--item", item, "--provider", "丙", stdin="這次不用測"), 2)
        self.assertEqual(
            [self.cli("skip", "--item", i, stdin=q) for i, q in ((item, ""), ("case/9", "這次不用測"), (item, "這次不用測"))], [2, 2, 0]
        )
        self.assertEqual([(x["type"], x["provider"]) for x in jsonl(self.s, "plan-changes.jsonl")], [("skip", None)])

    def test_nothing_is_written_for_an_item_the_tester_left_out(self):
        """指定不測以後寫的結果與裁決不會算，所以不收；改回要測才能寫。"""
        write = lambda: (add_row(self, self.s, "case/1").returncode, self.ruling("case/1", "--verdict", "pass"))
        self.assertEqual(write(), (0, 0))
        self.assertEqual(self.cli("skip", "--item", "case/1", stdin="這次不用測"), 0)
        self.assertEqual((write(), len(jsonl(self.s, "checks.jsonl"))), ((2, 2), 2))
        r = add_row(self, self.s, "case/1")
        self.assertIn("這次不用測", last_json(r)["problems"][0])
        self.assertEqual(self.cli("unskip", "--item", "case/1", stdin="還是要測"), 0)
        self.assertEqual(write(), (0, 0))

    def test_only_a_decision_in_force_can_be_taken_back(self):
        item = "電子/測試內容/遊戲動畫#1"
        back = lambda *args, item=item, words="還是要測": self.cli("unskip", "--item", item, *args, stdin=words)
        self.assertEqual(back(), 2)  # 沒有決定過不測
        self.assertEqual(self.cli("skip", "--item", item, stdin="這次不用測"), 0)
        self.assertEqual([back(words=""), back(item="case/9"), back("--provider", "丙"), back(), back()], [2, 2, 2, 0, 2])
        self.assertEqual([x["type"] for x in jsonl(self.s, "plan-changes.jsonl")], ["skip", "unskip"])
        left_out = "電子/測試內容/金額顯示#1"  # 計畫本來就不測的，說錯了也要能改回來
        self.assertEqual((back(item=left_out), self.cli("skip", "--item", left_out, stdin="金額不用測"), back(item=left_out), back(item=left_out)), (2, 0, 0, 2))

    def test_substitute_only_after_three_failed_launches_and_in_order(self):
        s, _ = self.fresh()  # 計畫裡「開啟遊戲」的項目是遊戲入口圖
        sub = lambda to, frm="G1": self.cli("substitute", "--provider", "甲", "--from", frm, "--to", to, s=s)
        fail = lambda g="G1", item="遊戲入口圖#1": add_row(self, s, item, target=self.G(g), verdict="fail")
        for _ in range(3):
            fail(item="遊戲動畫#1")  # 別的項目未通過，不是打不開
        self.assertEqual(sub("G6"), 2)
        fail()
        fail()
        self.assertEqual(sub("G6"), 2)
        fail()
        self.assertEqual(sub("G7"), 2)
        self.assertEqual(sub("G6"), 0)  # backups are used in their planned order
        for _ in range(3):
            fail("G8")
        self.assertEqual(sub("G7", "G8"), 2)  # G8 is not a main game
        self.assertEqual(sub("G7", "G2"), 2)  # it was other games that did not open
        line = jsonl(s, "plan-changes.jsonl")[0]
        self.assertEqual((line["type"], line["provider"], line["from"], line["to"]), ("substitute", "甲", "G1", "G6"))

    def test_a_replaced_game_is_not_replaced_again_but_its_backup_can_be(self):
        s, _ = self.fresh()
        sub = lambda frm, to: self.cli("substitute", "--provider", "甲", "--from", frm, "--to", to, s=s)
        for g in ("G1", "G6"):
            for _ in range(3):
                add_row(self, s, "遊戲入口圖#1", target=self.G(g), verdict="fail")
        self.assertEqual([sub("G1", "G6"), sub("G1", "G7"), sub("G6", "G7")], [0, 2, 0])
        self.assertEqual([(x["from"], x["to"]) for x in jsonl(s, "plan-changes.jsonl")], [("G1", "G6"), ("G6", "G7")])

    def test_failed_launches_that_do_not_count_do_not_allow_a_substitute(self):
        s, _ = self.fresh()
        sub = lambda: self.cli("substitute", "--provider", "甲", "--from", "G1", "--to", "G6", s=s)
        fail = lambda **kw: self.assertEqual(add_row(self, s, "遊戲入口圖#1", target=self.G("G1"), verdict="fail", **kw).returncode, 0)
        for _ in range(3):
            fail(evidence=[])
        self.assertEqual(sub(), 2)
        for _ in range(3):
            fail()
        for record in jsonl(s, "checks.jsonl")[3:]:
            os.remove(os.path.join(s, record["evidence"][0]["path"]))
        self.assertEqual(sub(), 2)  # 截圖不見了，不算數
        for _ in range(3):
            fail()
        self.assertEqual(sub(), 0)

    def test_a_game_that_opened_after_all_is_not_replaced(self):
        """三次打不開之後又打得開，或測試人員說打得開：換掉它，這款遊戲就不會再測。"""
        img = "電子/測試內容/遊戲入口圖#1"
        passed = lambda s: self.assertEqual(add_row(self, s, "遊戲入口圖#1", target=self.G("G1")).returncode, 0)
        ruled = lambda *args: lambda s: self.assertEqual(self.ruling(img, *args, s=s), 0)

        def another_game(s):  # 打得開；對整項裁決未通過，說的是別款遊戲
            passed(s)
            for _ in range(2):
                add_row(self, s, "遊戲入口圖#1", target=self.G("G2"), verdict="fail")
            self.assertEqual(self.ruling(img, "--verdict", "fail", s=s), 0)

        def another_game_opens(s):  # 裁決通過的是別款遊戲
            add_row(self, s, "遊戲入口圖#1", target=self.G("G2"), verdict="fail")
            self.assertEqual(self.ruling(img, "--game", "G2", "--verdict", "pass", s=s), 0)

        def lost(s):  # 打得開那一次的截圖後來不見了，不會因此變成打不開
            passed(s)
            os.remove(os.path.join(s, jsonl(s, "checks.jsonl")[-1]["evidence"][0]["path"]))

        for name, after, rc in (("passed_later", passed, 2), ("passed_then_lost", lost, 2), ("ruled_pass", ruled("--game", "G1", "--verdict", "pass"), 2),
                                ("ruled_fail", ruled("--game", "G1", "--verdict", "fail"), 0), ("whole_item_ruled_pass", ruled("--verdict", "pass"), 2),
                                ("whole_item_ruled_fail", ruled("--verdict", "fail"), 0), ("ruled_fail_because_of_another_game", another_game, 2),
                                ("another_game_ruled_pass", another_game_opens, 0)):
            with self.subTest(name):
                s, _ = self.fresh()
                for _ in range(3):
                    add_row(self, s, "遊戲入口圖#1", target=self.G("G1"), verdict="fail")
                after(s)
                r = run("checks_append.py", "substitute", "--session", s, "--provider", "甲", "--from", "G1", "--to", "G6")
                self.assertEqual(r.returncode, rc, r.stdout)
                if rc:
                    self.assertIn("打得開", last_json(r)["problems"][0])
        s, _ = self.fresh()
        passed(s)
        for _ in range(3):
            add_row(self, s, "遊戲入口圖#1", target=self.G("G1"), verdict="fail")
        self.assertEqual(self.cli("substitute", "--provider", "甲", "--from", "G1", "--to", "G6", s=s), 0)  # 先打得開，後來三次都打不開

    def test_failed_launches_are_counted_again_after_the_game_opened(self):
        """打得開（通過，或測試人員裁決通過）以後，又有三次打不開就能換；測試人員說這款打不開時，之前的全部算。"""
        img = "電子/測試內容/遊戲入口圖#1"
        steps = {"一筆未通過": lambda s: add_row(self, s, "遊戲入口圖#1", target=self.G("G1"), verdict="fail"), "一筆通過": lambda s: add_row(self, s, "遊戲入口圖#1", target=self.G("G1")),
                 "這款裁決通過": lambda s: self.ruling(img, "--game", "G1", "--verdict", "pass", s=s), "這款裁決未通過": lambda s: self.ruling(img, "--game", "G1", "--verdict", "fail", s=s),
                 "整項裁決通過": lambda s: self.ruling(img, "--verdict", "pass", s=s), "整項裁決未通過": lambda s: self.ruling(img, "--verdict", "fail", s=s),
                 "動畫裁決通過": lambda s: (add_row(self, s, "遊戲動畫#1", target=self.G("G1")), self.ruling("電子/測試內容/遊戲動畫#1", "--game", "G1", "--verdict", "pass", s=s))}
        bad, good = "一筆未通過", "一筆通過"
        for done, rc, words in (
            ((bad, good, "這款裁決通過", bad, bad), 2, "未通過 2 次"), ((bad, good, "這款裁決通過", bad, bad, bad), 0, ""), ((bad, "整項裁決通過", bad, bad, bad, "整項裁決未通過"), 0, ""),
            ((bad, bad, bad, "這款裁決通過", "這款裁決未通過"), 0, ""), ((bad, bad, good, "這款裁決未通過"), 2, "未通過 2 次"), ((bad, bad, bad, "動畫裁決通過"), 0, ""),
            ((bad, bad, bad, "這款裁決未通過", good), 2, "打得開（"), ((bad, bad, bad, "這款裁決未通過", good, bad, bad), 2, "未通過 2 次"),
        ):
            with self.subTest(done):
                s, _ = self.fresh()
                for step in done:
                    steps[step](s)
                r = run("checks_append.py", "substitute", "--session", s, "--provider", "甲", "--from", "G1", "--to", "G6")
                self.assertEqual((r.returncode, words in r.stdout), (rc, True), r.stdout)

    def test_failed_launches_are_counted_for_one_item(self):
        """全檢表與 case 都標成開啟遊戲時，一次打不開會寫兩筆；兩次不能當成四次。"""
        s, _ = self.fresh(entries=lambda entries: edit("case/2", is_launch=True)(entries))
        sub = lambda: self.cli("substitute", "--provider", "甲", "--from", "G1", "--to", "G6", s=s)
        for _ in range(2):
            shot = evidence(s)
            for item in ("遊戲入口圖#1", "case/2"):
                self.assertEqual(add_row(self, s, item, target=self.G("G1"), verdict="fail", evidence=[shot]).returncode, 0)
        self.assertEqual(sub(), 2)
        self.assertEqual(add_row(self, s, "case/2", target=self.G("G1"), verdict="fail").returncode, 0)
        self.assertEqual(sub(), 0)

    def test_the_skipped_launch_item_is_named(self):
        s, _ = self.fresh()
        self.assertEqual(self.cli("skip", "--item", "電子/測試內容/遊戲入口圖#1", stdin="入口圖不用測", s=s), 0)
        r = run("checks_append.py", "substitute", "--session", s, "--provider", "甲", "--from", "G1", "--to", "G6")
        self.assertEqual(r.returncode, 2)
        self.assertRegex(last_json(r)["problems"][0], "這次不測 .*遊戲入口圖#1.*unskip")

    def test_the_source_of_the_method_comes_from_the_plan(self):
        for item in ("case/1", "遊戲動畫#1"):
            self.assertEqual(add_row(self, self.s, item, method="supplement").returncode, 0)
        self.assertEqual([row["method"] for row in jsonl(self.s, "checks.jsonl")], ["case", "supplement"])

    def test_programs_that_write_at_the_same_time_lose_nothing(self):
        """兩個視窗接著做同一次測試：每一筆都要在，編號不能重複。"""
        folder, started = temp_dir(self), []
        for g in ("G1", "G2", "G3", "G4", "G5"):
            write_json(os.path.join(folder, g + ".json"), row(self.s, "遊戲動畫#1", target=self.G(g)))
        for g in ("G1", "G2", "G3", "G4", "G5"):
            started.append(start("checks_append.py", "row", "--session", self.s, "--file", os.path.join(folder, g + ".json")))
        self.assertEqual([process.wait(60) for process in started], [0] * 5)
        rows = jsonl(self.s, "checks.jsonl")
        self.assertEqual((sorted(r["seq"] for r in rows), sorted(r["target"]["game"] for r in rows)), ([1, 2, 3, 4, 5], ["G1", "G2", "G3", "G4", "G5"]))

    def test_decisions_of_several_sessions_are_all_remembered(self):
        sessions = [self.fresh(session_kw=dict(home=self.home, provider=name))[0] for name in ("甲", "乙", "丁")]
        started = []
        for s, name in zip(sessions, ("甲", "乙", "丁")):
            add_row(self, s, "遊戲動畫#1", provider=name)
            args = ("--item", "電子/測試內容/遊戲動畫#1", "--provider", name, "--verdict", "no_feature", "--remember")
            started.append(start("checks_append.py", "ruling", "--session", s, *args, stdin="沒有", env={"CHECKLIST_HOME": self.home}))
        self.assertEqual([process.wait(60) for process in started], [0] * 3)
        self.assertEqual(sorted(key.split("|")[1] for key in load(self.home, "decisions.json")["no_feature"]), sorted(["甲", "乙", "丁"]))

    def test_a_damaged_line_of_the_other_logs_can_be_voided(self):
        for log in ("audit.jsonl", "plan-changes.jsonl"):
            append_bytes(os.path.join(self.s, log), b'{"type":')
        void = lambda log, line: self.cli("void-line", "--log", log, "--line", line, stdin="當機留下的，作廢")
        self.assertEqual([void("audit.jsonl", "1"), void("plan-changes.jsonl", "1")], [0, 0])
        self.assertEqual([void("audit.jsonl", "2"), void("plan.json", "1")], [2, 2])
        self.assertEqual([(x["log"], x["line"]) for x in jsonl(self.s, "checks.jsonl")], [("audit.jsonl", 1), ("plan-changes.jsonl", 1)])


if __name__ == "__main__":
    unittest.main()
