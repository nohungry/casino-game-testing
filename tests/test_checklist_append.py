# -*- coding: utf-8 -*-
"""checks_append.py：結果、裁決、少測、替補的寫入規定。結果是 AI 寫的，程式只看該寫的有沒有寫齊；沒寫齊的當場擋下。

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
    LOOKED = {"looked_at": "畫面", "seen": "正常"}

    def test_row_gets_sequence_time_and_evidence_details(self):
        self.assertEqual([add_row(self, self.s, x).returncode for x in ("case/1", "廠商名稱#1")], [0, 0])
        a, b = jsonl(self.s, "checks.jsonl")
        self.assertEqual((a["seq"], b["seq"], a["type"], a["scope"]), (1, 2, "row", "provider"))
        self.assertEqual(list(a), ["type", "seq", "ts", "label", "scope", "basis_sha256", "item_id", "provider", "platform", "target", "kind", "verdict", "observed",
                                   "evidence", "reason_code", "note", "corrects", "method"])  # 沒有 from_logs
        self.assertEqual(a["corrects"], [])
        self.assertEqual(a["label"], "case 1 遊戲入口／遊戲商入口／電腦版：看{遊戲商}的遊戲商入口")
        self.assertRegex(a["ts"], r"^\d{4}-\d\d-\d\d \d\d:\d\d:\d\d$")
        self.assertEqual(len(a["evidence"][0]["sha256"]), 64)

    def test_time_and_sequence_come_from_the_program(self):
        add_row(self, self.s, "case/1", ts="2020-01-01 00:00:00", seq=99)
        a = jsonl(self.s, "checks.jsonl")[0]
        self.assertNotEqual(a["ts"], "2020-01-01 00:00:00")
        self.assertEqual(a["seq"], 1)

    def test_the_platform_of_a_row_is_the_one_of_the_plan(self):
        s, home = std_session(self)
        rewrite(s, lambda info: info.update(platform="MOBILE"), "session.json")
        mk_plan(s, platform="MOBILE")
        approve(self, s, home)
        self.assertEqual([add_row(self, s, "case/1", platform=platform).returncode for platform in ("PC", "MOBILE")], [2, 0])
        self.assertEqual([row["platform"] for row in jsonl(s, "checks.jsonl")], ["MOBILE"])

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
        ("evidence_is_the_picture_that_is_overwritten", "case/1", lambda s: dict(evidence=[evidence(s, "look.png")])),
        ("evidence_is_one_of_the_pictures_that_are_overwritten", "case/1", lambda s: dict(evidence=[evidence(s), evidence(s, "Look-2.png")])),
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

    def test_ruling_needs_an_observation_of_the_current_plan(self):
        rule = lambda: self.ruling("case/1", "--verdict", "pass")
        self.assertEqual(rule(), 2)  # 什麼都還沒看
        add_row(self, self.s, "case/1", evidence=[])
        self.assertEqual(rule(), 0)  # 看過就可以裁決，不一定要有截圖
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
        for name in ("look-1.png", "film-1.png", "film-3-1.png"):  # 後面兩個是連拍的：整段一張、第 3 步的
            self.assertIn("看畫面用的暫存檔", last_json(add_row(self, s, "case/1", evidence=[evidence(s, name)]))["problems"][0], name)
        add_row(self, s, "case/1")
        add_row(self, s, "是否有大廳#1")
        says("還沒有任何觀測", "ruling", "--item", "case/1", "--provider", "乙", "--verdict", "pass")  # 只看過甲的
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
        fail = lambda write=add_row, **kw: self.assertEqual(write(self, s, "遊戲入口圖#1", target=self.G("G1"), verdict="fail", **kw).returncode, 0)
        for _ in range(3):
            fail(add_old_row, evidence=[])  # 舊版寫的、沒有截圖的列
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

    def several(self, *rows, s=None):
        """一個檔案好幾筆，一起寫；回傳（退出碼, 最後一行）。"""
        path = os.path.join(temp_dir(self), "rows.json")
        write_json(path, list(rows))
        r = call("checks_append.py", "row", "--session", s or self.s, "--file", path)
        return r.returncode, last_json(r)

    def test_several_rows_in_one_file(self):
        rows = [row(self.s, "遊戲動畫#1", target=self.G(g)) for g in ("G1", "G2")]
        self.assertEqual(self.several(*rows, row(self.s, "case/1")), (0, {"ok": True, "seqs": [1, 2, 3]}))
        self.assertEqual(self.several(row(self.s, "廠商名稱#1")), (0, {"ok": True, "seqs": [4]}))
        self.assertEqual(last_json(add_row(self, self.s, "case/1")), {"ok": True, "seq": 5})
        self.assertEqual([(x["seq"], x["target"]["game"]) for x in jsonl(self.s, "checks.jsonl")], [(1, "G1"), (2, "G2"), (3, None), (4, None), (5, None)])

    def test_one_bad_row_and_none_is_written(self):
        """全部檢查過才寫，每一筆不行的都說出是第幾筆。"""
        good = lambda **over: row(self.s, "case/1", **over)
        shot = [evidence(self.s)]
        for name, rows, words in (
            ("two_of_four", [good(), good(verdict="ok"), good(), good(evidence=["evidence/nope.png"])], ["第 2 筆：verdict 只能是", "第 4 筆：沒有這個證據檔"]),
            ("the_same_observation_twice", [good(evidence=shot), good(evidence=shot)], ["第 2 筆：這張截圖已經用在同一項"]),
            ("not_an_object", [good(), "x"], ["第 2 筆：缺少欄位"]),
            ("list_in_a_list", [[good()]], ["第 1 筆：缺少欄位"]),
            ("empty", [], ["空的清單"]),
        ):
            with self.subTest(name):
                rc, said = self.several(*rows)
                self.assertEqual((rc, len(said["problems"])), (2, len(words)), said)
                for problem, word in zip(said["problems"], words):
                    self.assertIn(word, problem)
                self.assertEqual(jsonl(self.s, "checks.jsonl"), [])

    ANIM = "遊戲動畫#1"

    def same_shots(self, count=3, name=b"playing", s=None):
        """內容固定的幾張截圖，每次都是新的檔名；一張比一張晚一秒。"""
        return [evidence(s or self.s, age=count - n, content=PNG + name + bytes([n])) for n in range(count)]

    def test_a_screenshot_of_one_game_does_not_prove_another(self):
        self.assertEqual(add_row(self, self.s, self.ANIM, target=self.G("G1"), evidence=self.same_shots()).returncode, 0)
        for name, shots in (("all", self.same_shots()), ("one_of_three", [*self.same_shots(1), evidence(self.s), evidence(self.s)])):
            with self.subTest(name):
                r = add_row(self, self.s, self.ANIM, target=self.G("G2"), evidence=shots)
                self.assertEqual(r.returncode, 2)
                self.assertIn("已經當成別款遊戲的證據（第 1 筆：電子/測試內容/遊戲動畫#1，甲，G1）", last_json(r)["problems"][0])
                self.assertEqual(shots[1] in last_json(r)["problems"][0], name == "all")  # 只說是哪幾張
        self.assertEqual(add_row(self, self.s, self.ANIM, target=self.G("G2")).returncode, 0)
        self.assertEqual(len(jsonl(self.s, "checks.jsonl")), 2)

    def test_shots_shared_inside_one_file_are_found_too(self):
        rows = [row(self.s, self.ANIM, target=self.G(g), evidence=self.same_shots()) for g in ("G1", "G2", "G3")]
        rc, said = self.several(row(self.s, "case/1"), *rows)
        self.assertEqual((rc, [problem[:6] for problem in said["problems"]]), (2, ["第 3 筆：", "第 4 筆："]))
        self.assertIn("這個檔案的第 2 筆", said["problems"][0])
        self.assertEqual(jsonl(self.s, "checks.jsonl"), [])

    def test_games_of_two_providers_are_different_games(self):
        s, _ = self.fresh(session_kw=dict(providers=[("甲", "電子"), ("丁", "電子")]))
        for name, rc in (("甲", 0), ("丁", 2)):
            self.assertEqual(add_row(self, s, self.ANIM, provider=name, evidence=self.same_shots(s=s)).returncode, rc)

    def test_when_a_screenshot_may_be_used_again(self):
        self.assertEqual(add_row(self, self.s, self.ANIM, target=self.G("G1"), evidence=self.same_shots()).returncode, 0)
        found = lambda places: {"searched": [{"place": "遊戲選單", "evidence": n} for n in range(places)]}
        for name, item, over, rc in (
            ("another_item_of_the_same_game", "case/2", dict(target=self.G("G1")), 0),
            ("an_item_of_the_whole_provider", "case/1", {}, 0),
            ("none_of_them_opens", self.ANIM, dict(target=self.G("G2"), verdict="fail"), 0),
            ("cannot_be_tested", self.ANIM, dict(target=self.G("G3"), verdict="cannot_test", reason_code="environment_down"), 0),
            ("no_feature_with_a_screen_of_its_own", self.ANIM, dict(target=self.G("G4"), verdict="no_feature", observed=found(4), own=1), 0),
            ("no_feature_without_one", self.ANIM, dict(target=self.G("G5"), verdict="no_feature", observed=found(3)), 2),
        ):
            with self.subTest(name):
                shots = self.same_shots() + [evidence(self.s) for _ in range(over.pop("own", 0))]
                self.assertEqual(add_row(self, self.s, item, evidence=shots, **over).returncode, rc)

    def test_a_screenshot_may_be_shared_by_items_that_are_not_about_launch_or_motion(self):
        """只管「開啟遊戲」與動畫的項目：其他項目，一張後台注單或大廳的截圖可以證明好幾款遊戲。"""
        s, _ = self.fresh(entries=lambda entries: edit("金額顯示#1", kind="money", needs=["look", "bet"], will_test=True, skip_reason=None)(entries))
        page = lambda: self.same_shots(1, b"one page with several games", s=s)
        for item, game, rc in (("case/2", "G1", 0), ("case/2", "G2", 0),  # 以前看畫面的項目一律擋下
                               ("金額顯示#1", "G1", 0), ("金額顯示#1", "G2", 0), ("遊戲入口圖#1", "G3", 2)):
            with self.subTest(item, game=game):
                r = add_row(self, s, item, target=self.G(game), evidence=page())
                self.assertEqual((r.returncode, "已經當成別款遊戲的證據" in r.stdout), (rc, rc == 2), r.stdout)
        self.assertEqual(add_row(self, s, "遊戲入口圖#1", target=self.G("G3"), verdict="fail", evidence=page()).returncode, 0)  # 未通過不限制

    def test_a_corrected_row_is_not_the_evidence_of_another_game(self):
        """截圖記到別款遊戲去了：更正那一筆以後，這張截圖才能用在它真正的那一款。"""
        shots = lambda: self.same_shots(name=b"the game that was opened")
        wrong = last_json(add_row(self, self.s, self.ANIM, target=self.G("G1"), evidence=shots()))["seq"]
        self.assertEqual(add_row(self, self.s, self.ANIM, target=self.G("G2"), evidence=shots()).returncode, 2)
        self.assertEqual(add_row(self, self.s, self.ANIM, target=self.G("G1"), corrects=[wrong], note="那三張是另一款遊戲的畫面，重新拍了").returncode, 0)
        self.assertEqual(add_row(self, self.s, self.ANIM, target=self.G("G2"), evidence=shots()).returncode, 0)

    def money(self):
        """計畫裡金額顯示（下注金額，逐款遊戲）也要測的測試階段。"""
        return self.fresh(entries=lambda entries: edit("金額顯示#1", kind="money", needs=["look", "bet"], will_test=True, skip_reason=None)(entries))[0]

    BETS = [{"member": "member01", "game": "G1", "stake": "1.00", "before": "1,000.00", "after": "999.50", "win": "0.50", "bill_no": None, "round_no": None,
             "at": "2026-12-29 15:02:11", "note": None}]

    def test_every_kind_is_written_by_the_ai(self):
        """金額的項目也是 AI 自己算、自己寫結果：以前 pass、fail 只能由程式從下注紀錄寫，其他的鍵沒寫齊也會擋下。"""
        s = self.money()
        seen = "下注前 1,000.00，投注 1.00，贏分 0.50，結算後 999.50；1000.00−1.00+0.50=999.50，相符"
        for game, verdict, observed in (
            ("G1", "pass", {"looked_at": "最低投注額下一注", "seen": seen, "bets": self.BETS, "values": {"投注報表總計": "16,424.53"}, "shots": ["結算後"]}),
            ("G2", "fail", {"looked_at": "最低投注額下一注", "seen": "下注前 1,000.00，投注 1.00，沒有中獎，結算後 998.00；少了 1.00"}),
            ("G3", "pass", {**self.LOOKED, "bets": [], "自己加的": {"rounds": 3, "free": [True, None]}}),  # 其他的鍵原樣存
            ("G4", "cannot_test", {}),
            ("G5", "no_feature", {"searched": [{"place": "遊戲選單", "evidence": 0}]}),
        ):
            with self.subTest(verdict, game=game):
                r = add_row(self, s, "金額顯示#1", target=self.G(game), verdict=verdict, observed=observed, reason_code="no_win_in_rounds" if verdict == "cannot_test" else None)
                self.assertEqual(r.returncode, 0, r.stdout)
                self.assertEqual(jsonl(s, "checks.jsonl")[-1]["observed"], observed)
        self.assertEqual(run("checks_validate.py", "--session", s).returncode, 0)  # 寫得進去的，重算時就算數
        self.assertEqual([(row["valid"], row["verdict"]) for row in load(s, "checks-validated.json")["rows"]],
                         [(True, "pass"), (True, "fail"), (True, "pass"), (True, "cannot_test"), (True, "no_feature")])

    def test_there_is_no_from_logs(self):
        r = run("checks_append.py", "from-logs", "--session", self.s, "--provider", "甲")
        self.assertEqual((r.returncode, last_json(r)["ok"]), (2, False))
        self.assertIn("from-logs", last_json(r)["problems"][0])

    def test_an_incomplete_row_is_refused_and_told_what_to_add(self):
        """該寫的沒有寫齊、或程式會看的鍵型態不對：不寫入，並說出要補什麼。每一種檢查都一樣。"""
        s = self.money()
        for name, suffix, over, words in (
            ("a_fail_without_a_picture", "case/1", dict(verdict="fail", evidence=[]), "未通過沒有附截圖：evidence 至少要有一張看得到問題的截圖"),
            ("nothing_looked_at", "case/1", dict(observed={"seen": "正常"}), "沒有寫看了什麼、看到什麼：通過、未通過都要在 observed 寫 looked_at"),
            ("nothing_seen_on_a_fail", "case/1", dict(verdict="fail", observed={"looked_at": "畫面"}), "looked_at（看了什麼）與 seen（看到什麼"),
            ("seen_is_only_punctuation", "case/1", dict(observed={"looked_at": "畫面", "seen": "…"}), "都要有字"),
            ("text_match_with_the_texts_only", "廠商名稱#1", dict(observed={"a": {"where": "前台", "text": "甲"}, "b": {"where": "後台", "text": "甲"}}), "looked_at"),
            ("money_with_the_numbers_only", "金額顯示#1", dict(target=self.G("G1"), observed={"bets": self.BETS}), "有金額的寫出讀到的數字與算式"),
            ("no_reason", "case/1", dict(verdict="cannot_test"), "沒有寫無法測試的原因：無法測試要在 reason_code 寫原因，只能是 no_win_in_rounds（輪數上限內沒有中獎）"),
            ("unknown_reason", "金額顯示#1", dict(target=self.G("G1"), verdict="cannot_test", reason_code="later"), "environment_down（環境不通）"),
            ("places_not_searched", "case/1", dict(verdict="no_feature", observed={}), "該找的地方沒有找完：無此功能要在 observed.searched 寫出計畫列的每一個地方（遊戲選單）"),
            ("another_place_searched", "case/1", dict(verdict="no_feature", observed={"searched": [{"place": "大廳", "evidence": 0}]}), "計畫列的每一個地方（遊戲選單）"),
            ("answer_not_allowed", "是否有大廳#1", dict(observed={"answer": "也許"}), "答案不在可選的答案裡：observed.answer 只能是 是、否"),
            ("no_answer", "是否有大廳#1", dict(observed=self.LOOKED), "observed.answer 只能是 是、否"),
            ("bets_not_a_list", "金額顯示#1", dict(target=self.G("G1"), observed={**self.LOOKED, "bets": self.BETS[0]}), "observed 的 bets 要是清單，一注一個物件"),
            ("a_bet_is_a_number_of_the_old_log", "金額顯示#1", dict(target=self.G("G1"), observed={**self.LOOKED, "bets": ["B1"]}), "observed 的 bets 要是清單"),
            ("an_amount_is_a_number", "金額顯示#1", dict(target=self.G("G1"), observed={**self.LOOKED, "bets": [{**self.BETS[0], "stake": 1.0}]}), "金額照畫面上的字寫、加引號"),
            ("values_not_an_object", "case/1", dict(observed={**self.LOOKED, "values": ["16,424.53"]}), "observed 的 values 要是物件，值都是文字"),
            ("a_value_is_a_number", "case/1", dict(observed={**self.LOOKED, "values": {"投注報表總計": 16424.53}}), "observed 的 values 要是物件"),
            ("a_value_is_null", "case/1", dict(observed={**self.LOOKED, "values": {"投注報表總計": None}}), "observed 的 values 要是物件"),
            ("shots_not_texts", "case/1", dict(observed={**self.LOOKED, "shots": [1]}), "observed 的 shots 要是文字的清單"),
            ("fewer_shots_than_evidence", "case/1", dict(observed={**self.LOOKED, "shots": []}), "observed 的 shots 要跟 evidence 一樣多（1 個）"),
            ("more_shots_than_evidence", "case/1", dict(observed={**self.LOOKED, "shots": ["下注前", "結算後"]}), "observed 的 shots 要跟 evidence 一樣多（1 個）"),
            ("a_place_is_a_text", "廠商名稱#1", dict(observed={**self.LOOKED, "a": "甲", "b": "甲"}), 'observed 的 a 要是{"where"'),
            ("a_place_on_another_kind", "case/1", dict(observed={**self.LOOKED, "b": {"where": "後台"}}), 'observed 的 b 要是{"where"'),
        ):
            with self.subTest(name):
                r = add_row(self, s, suffix, **(over() if callable(over) else over))
                self.assertEqual(r.returncode, 2, r.stdout)
                self.assertIn(words, "\n".join(last_json(r)["problems"]))
                self.assertEqual(jsonl(s, "checks.jsonl"), [])
        r = add_row(self, s, "case/1", observed={"looked_at": 1, "seen": 2, "values": 3})  # 每一個不對的鍵都說
        self.assertEqual([problem.split(" 要是")[0] for problem in last_json(r)["problems"]], ["observed 的 looked_at", "observed 的 seen", "observed 的 values"])

    def test_a_result_does_not_need_a_picture(self):
        """平常不附截圖：evidence 寫空的清單、整個不寫都可以，每一種結果都一樣。只有未通過一定要附（上面的 a_fail_without_a_picture）。"""
        s = self.money()
        for name, suffix, over in (
            ("pass", "case/1", {}),
            ("motion", "遊戲動畫#1", {}),
            ("money", "金額顯示#1", dict(target=self.G("G1"), observed={**self.LOOKED, "bets": self.BETS})),
            ("no_feature", "case/1", dict(verdict="no_feature", observed={"searched": [{"place": "遊戲選單"}]})),
            ("cannot_test", "case/1", dict(verdict="cannot_test", observed={}, reason_code="environment_down")),
            ("precheck", "是否有大廳#1", {}),
        ):
            content = row(s, suffix, evidence=[], **over)
            for written in (content, {key: value for key, value in content.items() if key != "evidence"}):
                with self.subTest(name, keys=len(written)):
                    path = os.path.join(temp_dir(self), "row.json")
                    write_json(path, written)
                    r = call("checks_append.py", "row", "--session", s, "--file", path)
                    self.assertEqual(r.returncode, 0, r.stdout)
                    self.assertEqual(jsonl(s, "checks.jsonl")[-1]["evidence"], [])

    def test_only_the_names_of_the_pictures_that_are_overwritten_are_refused(self):
        """look、look-1 與連拍的 film-1、film-3-1 是看畫面用的暫存檔；名稱裡只是有這幾個字的照收。"""
        for name in ("lookup.png", "g1-look.png", "look-a.png", "looks-1.png", "g1-film-1.png", "film-a.png", "films-1.png"):
            with self.subTest(name):
                self.assertEqual(add_row(self, self.s, "case/1", evidence=[evidence(self.s, name)]).returncode, 0)

    def test_what_may_be_left_out_of_observed(self):
        """bets、values、shots、a、b 都可以不寫；寫了、型態也對就收。"""
        both = {"a": {"where": "前台", "text": "甲"}, "b": {"where": "後台", "text": "乙"}}
        for name, suffix, observed, reminded in (
            ("nothing_more", "case/1", self.LOOKED, False),
            ("one_caption_for_each_screenshot", "case/1", {**self.LOOKED, "shots": ["大廳"]}, False),
            ("texts_that_differ_and_a_pass", "廠商名稱#1", {**self.LOOKED, **both}, True),  # 只印提醒，結果照 AI 寫的
            ("texts_on_another_kind", "case/1", {**self.LOOKED, **both}, True),
            ("only_one_side", "廠商名稱#1", {**self.LOOKED, "a": both["a"]}, False),
            ("the_same_text_on_both_sides", "廠商名稱#1", {**self.LOOKED, "a": both["a"], "b": {"where": "後台", "text": " 甲 "}}, False),
            ("null_for_what_was_not_read", "case/1", {**self.LOOKED, "bets": [{"stake": "1.00", "win": None}], "values": {}}, False),
        ):
            with self.subTest(name):
                r = add_row(self, self.s, suffix, observed=observed)
                self.assertEqual(r.returncode, 0, r.stdout)
                self.assertEqual(jsonl(self.s, "checks.jsonl")[-1]["observed"], observed)
                self.assertEqual((f"提醒：第 {last_json(r)['seq']} 筆" in r.stderr, "兩處文字不同" in r.stderr), (reminded, reminded), r.stderr)
        r = add_row(self, self.s, "廠商名稱#1", verdict="fail", observed={**self.LOOKED, **both})  # 寫未通過就沒有什麼好提醒的
        self.assertEqual((r.returncode, r.stderr), (0, ""))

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
        logs = ("audit.jsonl", "plan-changes.jsonl", "settings-journal.jsonl", "findings.jsonl", "bugs.jsonl")
        for log in (*logs, "bets.jsonl", "movements.jsonl", "bills.jsonl"):
            append_bytes(os.path.join(self.s, log), b'{"type":')
        void = lambda log, line: self.cli("void-line", "--log", log, "--line", line, stdin="當機留下的，作廢")
        self.assertEqual([void(log, "1") for log in logs], [0] * len(logs))
        self.assertEqual([void("audit.jsonl", "2"), void("plan.json", "1")], [2, 2])
        self.assertEqual([void(log, "1") for log in ("bets.jsonl", "movements.jsonl", "bills.jsonl")], [2, 2, 2])  # 已經沒有這幾個紀錄檔
        self.assertEqual([(x["log"], x["line"]) for x in jsonl(self.s, "checks.jsonl")], [(log, 1) for log in logs])


class Corrects(unittest.TestCase):
    """用新的一筆更正之前看錯或寫錯的結果列。"""

    IMG = "遊戲入口圖#1"
    G = staticmethod(lambda g: {"game": g, "entrance": None})

    def setUp(self):
        self.s, self.home = std_session(self, providers=[("甲", "電子"), ("乙", "電子")])
        mk_plan(self.s)
        approve(self, self.s, self.home)

    def add(self, suffix="case/1", **over):
        r = add_row(self, self.s, suffix, **over)
        self.assertEqual(r.returncode, 0, r.stdout)
        return last_json(r)["seq"]

    def shots_of(self, seq):
        return [file["path"] for file in jsonl(self.s, "checks.jsonl")[seq - 1]["evidence"]]

    def test_a_row_names_the_rows_it_corrects(self):
        first, second = self.add(verdict="fail"), self.add(verdict="fail")
        third = self.add(corrects=[second, first, second], note="前兩筆把載入中的畫面當成破圖")
        self.assertEqual(jsonl(self.s, "checks.jsonl")[third - 1]["corrects"], [second, first])  # 不重複
        self.assertEqual(self.add(corrects=[]), 4)  # 沒有要更正的，不用寫原因

    def test_the_screenshots_of_the_corrected_row_may_be_used_again(self):
        """同一張截圖重看以後改結果，不用重新操作；沒有寫 corrects 就照舊擋下。"""
        first = self.add(verdict="fail")
        shots = self.shots_of(first)
        r = add_row(self, self.s, "case/1", evidence=shots)
        self.assertEqual(r.returncode, 2)
        self.assertIn(f"已經用在同一項的另一次觀測（第 {first} 筆）", last_json(r)["problems"][0])
        self.assertIn("在 corrects 寫它的編號、在 note 寫原因", last_json(r)["problems"][0])  # 說出怎麼更正
        second = self.add(evidence=shots, corrects=[first], note="重看截圖：圖有出來，只是還在載入")
        r = add_row(self, self.s, "case/1", verdict="fail", evidence=shots)
        self.assertEqual(r.returncode, 2)  # 第一筆被更正了，這張現在是第二筆的截圖：不更正它就不能再用
        self.assertIn(f"已經用在同一項的另一次觀測（第 {second} 筆）", last_json(r)["problems"][0])
        third = self.add(verdict="fail", evidence=shots, corrects=[second], note="還是破圖")  # 更正過的再更正一次：第一筆早就不算數，不用（也不能）再寫它
        self.assertEqual(jsonl(self.s, "checks.jsonl")[third - 1]["corrects"], [second])

    def test_a_row_that_was_corrected_cannot_be_corrected_again(self):
        """已經被更正過的列不能再寫進 corrects：不然複查不同意過的那一筆可以一再被引用，引用它的每一筆都不用複查。說明要說出現在該更正哪一筆。"""
        def refused(corrects, *words):
            before = len(jsonl(self.s, "checks.jsonl"))
            r = add_row(self, self.s, "case/1", corrects=corrects, note="重看截圖以後更正")
            self.assertEqual((r.returncode, len(jsonl(self.s, "checks.jsonl"))), (2, before), r.stdout)
            for text in words:
                self.assertIn(text, last_json(r)["problems"][0])

        first = self.add()
        second = self.add(corrects=[first], note="複查看到的不同，重看截圖")
        once = "一筆結果列只能被更正一次"
        refused([first], f"corrects 寫的第 {first} 筆已經被第 {second} 筆更正過；{once}。要更正的話，更正第 {second} 筆：corrects 寫 [{second}]")
        refused([first, second], f"第 {first} 筆已經被第 {second} 筆更正過")  # 連同更正它的那一筆一起寫也不行
        refused([second, first], f"第 {first} 筆已經被第 {second} 筆更正過")
        third = self.add(corrects=[second], note="第二筆的說明寫得不清楚")  # 對照：更正的是更正它的那一筆
        refused([first], f"第 {first} 筆已經被第 {second} 筆更正過，第 {second} 筆後來又被第 {third} 筆更正；{once}。要更正的話，更正第 {third} 筆：corrects 寫 [{third}]")
        refused([second], f"第 {second} 筆已經被第 {third} 筆更正過；{once}。要更正的話，更正第 {third} 筆：corrects 寫 [{third}]")
        other = self.add("廠商名稱#1")  # 對照：別項沒有被更正過的列照常可以更正
        self.add("廠商名稱#1", corrects=[other], note="名稱看錯了")
        self.assertEqual([row["corrects"] for row in jsonl(self.s, "checks.jsonl")], [[], [first], [second], [], [other]])

    def test_two_rows_of_one_file_cannot_correct_the_same_row(self):
        first = self.add(verdict="fail")
        path = os.path.join(temp_dir(self), "rows.json")
        again = lambda: row(self.s, "case/1", corrects=[first], note="第一筆看錯了")
        write_json(path, [again(), again()])
        r = call("checks_append.py", "row", "--session", self.s, "--file", path)
        self.assertEqual((r.returncode, len(jsonl(self.s, "checks.jsonl"))), (2, 1))
        self.assertEqual(len(last_json(r)["problems"]), 1)
        self.assertIn(f"第 2 筆：corrects 寫的第 {first} 筆已經被這個檔案的第 1 筆更正過；一筆結果列只能被更正一次。這個檔案的第 1 筆還沒寫入、不能被更正：這個檔案裡，更正它的只留一筆",
                      last_json(r)["problems"][0])
        write_json(path, [again(), row(self.s, "廠商名稱#1")])  # 對照：只有一筆更正它
        self.assertEqual(call("checks_append.py", "row", "--session", self.s, "--file", path).returncode, 0)

    def test_a_row_corrected_twice_in_an_old_log_is_corrected_by_the_first(self):
        """舊的紀錄裡同一筆被更正兩次：算第一筆更正它的（跟 checks_validate 同一個算法），第二筆還算數，可以被更正。"""
        first = self.add()
        second = self.add(corrects=[first], note="重看截圖")
        third = self.add()
        records = jsonl(self.s, "checks.jsonl")
        records[third - 1]["corrects"] = [first]
        write_text(os.path.join(self.s, "checks.jsonl"), "".join(json.dumps(record, ensure_ascii=False) + "\n" for record in records))
        r = add_row(self, self.s, "case/1", corrects=[first], note="再更正一次")
        self.assertEqual(r.returncode, 2)
        self.assertIn(f"第 {first} 筆已經被第 {second} 筆更正過；一筆結果列只能被更正一次。要更正的話，更正第 {second} 筆", last_json(r)["problems"][0])
        r = add_row(self, self.s, "case/1", evidence=self.shots_of(third))
        self.assertIn(f"已經用在同一項的另一次觀測（第 {third} 筆）", last_json(r)["problems"][0])  # 第三筆沒有更正到誰，它自己還算數
        self.add(evidence=self.shots_of(third), corrects=[third], note="第三筆的結論寫反了")
        self.add(corrects=[second], note="第二筆也寫錯")

    def test_what_cannot_be_corrected(self):
        mine = self.add(self.IMG, target=self.G("G1"), verdict="fail")
        other_game = self.add(self.IMG, target=self.G("G2"), verdict="fail")
        other_item = self.add("遊戲動畫#1", target=self.G("G1"))
        other_provider = self.add(self.IMG, target=self.G("G1"), provider="乙", verdict="fail")
        ruling = ("ruling", "--session", self.s, "--item", "電子/測試內容/遊戲入口圖#1", "--provider", "甲", "--game", "G1", "--verdict", "fail")
        ruled = last_json(call("checks_append.py", *ruling, stdin="這款打不開", home=self.home))["seq"]
        why = "看錯了"
        for name, corrects, note, words in (
            ("a_row_that_does_not_exist", [99], why, "第 99 筆不是已經寫入的結果列"),
            ("a_ruling", [ruled], why, f"第 {ruled} 筆不是已經寫入的結果列"),
            ("another_game", [other_game], why, f"第 {other_game} 筆是 電子/測試內容/遊戲入口圖#1（甲，G2），跟這一筆不是同一項、同一間遊戲商、同一個對象"),
            ("another_item", [other_item], why, "遊戲動畫#1（甲，G1）"),
            ("another_provider", [other_provider], why, "（乙，G1）"),
            ("one_of_them_is_another_game", [mine, other_game], why, f"第 {other_game} 筆"),
            ("no_reason", [mine], "", "在 note 寫更正的原因"),
            ("a_reason_of_punctuation", [mine], "…", "在 note 寫更正的原因"),
            ("not_a_list", mine, why, "corrects 要是結果列編號的清單"),
            ("a_text", [str(mine)], why, "corrects 要是結果列編號的清單"),
            ("true", [True], why, "corrects 要是結果列編號的清單"),
            ("null", None, why, "corrects 要是結果列編號的清單"),
        ):
            with self.subTest(name):
                r = add_row(self, self.s, self.IMG, target=self.G("G1"), corrects=corrects, note=note)
                self.assertEqual(r.returncode, 2, r.stdout)
                self.assertIn(words, last_json(r)["problems"][0])
                self.assertEqual(len(jsonl(self.s, "checks.jsonl")), 5)
        self.add(self.IMG, target=self.G("G1"), corrects=[mine], note=why)

    def test_after_the_plan_changed_the_old_screenshot_can_be_judged_again(self):
        """改了預期，舊的結果不再算數；照新的預期重看原本的截圖、用 corrects 再寫一筆，就不用重新操作。"""
        def checked():
            rc = call("checks_validate.py", "--session", self.s).returncode
            found = load(self.s, "checks-validated.json")
            return rc, found["open"], {row["seq"]: (row["valid"], row["verdict"], row["problems"]) for row in found["rows"]}

        first = self.add()
        mk_plan(self.s, entries=edit("case/1", expect="別的預期"))
        approve(self, self.s, self.home, replace=True)
        self.assertEqual(checked(), (1, [first], {first: (False, None, ["entry_changed"])}))  # 對照：沒有更正以前要重測
        second = self.add(evidence=self.shots_of(first), corrects=[first], note="預期改過了，照新的預期重看同一張截圖")
        self.assertEqual(checked(), (0, [], {first: (False, None, ["corrected"]), second: (True, "pass", [])}))

    def test_a_row_of_the_same_file_cannot_be_corrected(self):
        """還沒寫入的沒有編號；同一個檔案裡前一筆寫錯，就直接改那一筆。"""
        first = self.add(verdict="fail")
        path = os.path.join(temp_dir(self), "rows.json")
        write_json(path, [row(self.s, "case/1", verdict="fail"), row(self.s, "case/1", corrects=[first + 1], note="上一筆看錯了")])
        r = call("checks_append.py", "row", "--session", self.s, "--file", path)
        self.assertEqual(r.returncode, 2)
        self.assertIn(f"第 2 筆：corrects 寫的第 {first + 1} 筆不是已經寫入的結果列", last_json(r)["problems"][0])
        self.assertEqual(len(jsonl(self.s, "checks.jsonl")), 1)

    def test_a_corrected_row_is_not_counted_as_a_failed_launch_nor_as_an_opened_game(self):
        """三次打不開才能換替補、最後一次打得開就不能換：被更正的那幾筆都不算。"""
        fail = lambda **over: self.add(self.IMG, target=self.G("G1"), verdict="fail", **over)

        def substitute():
            r = run("checks_append.py", "substitute", "--session", self.s, "--provider", "甲", "--from", "G1", "--to", "G6", env={"CHECKLIST_HOME": self.home})
            return r.returncode, last_json(r).get("problems", [""])[0]

        fail()
        fail(corrects=[fail()], note="上一筆記錯畫面了，重新記一次")
        rc, said = substitute()
        self.assertEqual((rc, "未通過 2 次" in said), (2, True), said)  # 寫了三筆，算數的只有兩筆
        third = fail()
        opened = self.add(self.IMG, target=self.G("G1"), corrects=[third], note="其實打得開，只是載入比較久")
        rc, said = substitute()
        self.assertEqual((rc, "打得開" in said), (2, True), said)
        fail(corrects=[opened], note="重看截圖：停在載入畫面，沒有進到遊戲")
        self.assertEqual(substitute()[0], 0)  # 打得開的那一筆被更正了：三次未通過


if __name__ == "__main__":
    unittest.main()
