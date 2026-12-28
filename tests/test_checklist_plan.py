# -*- coding: utf-8 -*-
"""plan_validate.py：計畫必須逐項齊全，不會測的要有真的原因。

資料全部是編造的；要驗證的那一次用命令列執行，準備樣本的在同一個行程裡執行，純函式直接呼叫。
不合格的樣本很多，只有第一個用命令列執行，其他的在同一個行程裡執行。
"""

import os, sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from checklist_samples import *  # noqa: E402,F403


class Plan(unittest.TestCase):
    def codes(self, session_kw=None, execute=run, **over):
        s, _ = std_session(self, **(session_kw or {}))
        mk_plan(s, **over)
        r = execute("plan_validate.py", "--session", s)
        return r.returncode, [p["code"] for p in last_json(r)["problems"]]

    def test_standard_plans_are_valid(self):
        for name, kw in (
            ("one", {}),
            ("same_type", dict(providers=[("甲", "電子"), ("乙", "電子")])),
            ("two_types", dict(providers=[("甲", "電子"), ("乙", "捕魚")])),
            ("look_only", LOOK_ONLY),
        ):
            with self.subTest(name):
                self.assertEqual(self.codes(kw), (0, []))

    game1 = lambda role: (lambda ps: [{**ps[0], "games": ps[0]["games"][:-1] + [{"name": role, "role": "second_member"}]}])
    RED = [
        ("snapshot_mismatch", dict(snapshot_sha256="0" * 64)),
        ("platform_not_pc", dict(platform="MOBILE")),
        ("provider_mismatch", dict(providers=lambda ps: [{**ps[0], "name": "乙"}])),
        ("provider_mismatch", dict(providers=lambda ps: [{**ps[0], "type": "真人"}])),
        ("item_missing", dict(entries=lambda es: es[1:])),
        ("item_missing", dict(entries=lambda es: [e for e in es if e["id"] != "case/2"])),
        ("item_duplicate", dict(entries=lambda es: es + [dict(es[0])])),
        ("item_unknown", dict(entries=lambda es: es + [{**es[0], "id": "電子/測試內容/不存在#1"}])),
        ("kind_unknown", dict(entries=edit("廠商名稱#1", kind="guess"))),
        ("scope_unknown", dict(entries=edit("廠商名稱#1", scope="site"))),
        ("kind_not_available", dict(entries=edit("金額顯示#1", will_test=True, skip_reason=None))),
        ("capability_off", dict(entries=edit("廠商名稱#1", needs=["look", "settings"]))),
        ("needs_unknown", dict(entries=edit("廠商名稱#1", needs=["look", "luck"]))),
        ("fail_when_missing", dict(entries=edit("廠商名稱#1", fail_when=""))),
        ("search_places_missing", dict(entries=edit("廠商名稱#1", search_places=[]))),
        ("skip_reason_bad", dict(entries=edit("金額顯示#1", skip_reason="later"))),
        ("skip_reason_untrue", dict(entries=edit("遊戲入口圖#1", will_test=False, skip_reason="capability_off"))),
        ("skip_quote_missing", dict(entries=edit("遊戲動畫#1", will_test=False, skip_reason="tester_excluded"))),
        ("skip_quote_missing", dict(entries=edit("遊戲動畫#1", will_test=False, skip_reason="tester_excluded", skip_quote="…"))),
        ("money_visual", dict(entries=edit("金額顯示#1", kind="visual", needs=["look"], will_test=True, skip_reason=None))),
        ("money_visual", dict(entries=edit("金額顯示#1", kind="text_match", needs=["look"], will_test=True, skip_reason=None))),
        ("precheck_kind", dict(entries=edit("是否有大廳#1", kind="visual"))),
        ("precheck_kind", dict(entries=edit("廠商名稱#1", kind="precheck"))),
        ("derive_unknown", dict(entries=edit("廠商入口圖#1", derive_from=["case/9"]))),
        ("no_method", dict(entries=edit("廠商入口圖#1", derive_from=[]))),
        ("no_method", dict(entries=edit("金額顯示#1", own_test=False))),
        ("launch_scope", dict(entries=edit("廠商名稱#1", is_launch=True))),
        ("launch_not_recorded", dict(entries=edit("廠商入口圖#1", is_launch=True, scope="game"))),
        ("launch_missing", dict(entries=edit("遊戲入口圖#1", is_launch=False))),
        ("launch_missing", dict(entries=edit("遊戲入口圖#1", will_test=False, skip_reason="tester_excluded", skip_quote="不用"))),
        ("governs_unknown", dict(entries=edit("是否有大廳#1", governs=["電子/測試內容/不存在#1"]))),
        ("governs_unknown", dict(entries=edit("廠商名稱#1", governs=["電子/測試內容/遊戲動畫#1"]))),
        ("provider_name_in_text", dict(entries=edit("廠商名稱#1", method={"source": "supplement", "text": "比對前台顯示的甲名稱"}))),
        ("provider_name_in_text", dict(entries=edit("遊戲動畫#1", search_places=["樣板商大廳"]))),
        ("provider_name_in_text", dict(entries=edit("廠商名稱#1", method={"source": "supplement", "text": "比對前台的樣\u200b板商名稱"}))),
        ("provider_name_alike", dict(entries=edit("廠商名稱#1", method={"source": "supplement", "text": "比對前台的樣板\n商名稱"}))),
        ("provider_name_alike", dict(entries=edit("廠商名稱#1", expect="看到樣板・商"))),
        ("entrance_main", dict(providers=lambda ps: [{**ps[0], "entrances": [{**e, "main": True} for e in ps[0]["entrances"]]}])),
        ("games_count", dict(providers=lambda ps: [{**ps[0], "games": ps[0]["games"][1:]}])),
        ("games_duplicate", dict(providers=lambda ps: [{**ps[0], "games": ps[0]["games"] + [{"name": "G1", "role": "backup"}]}])),
        ("games_duplicate", dict(providers=lambda ps: [{**ps[0], "games": ps[0]["games"] + [{"name": "G8", "role": "second_member"}]}])),
        ("games_not_in_lobby", dict(providers=game1("G99"))),
        ("second_member_same", dict(providers=game1("G1"))),
        ("second_member_missing", dict(providers=lambda ps: [{**ps[0], "games": [g for g in ps[0]["games"] if g["role"] != "second_member"]}])),
        ("games_evidence", dict(providers=lambda ps: [{**ps[0], "total_games": 9}])),
        ("games_evidence", dict(providers=lambda ps: [{**ps[0], "games_evidence": "evidence/nope.json"}])),
        ("bad_shape", dict(entries=lambda es: [{k: v for k, v in e.items() if k != "motion"} for e in es])),
        ("bad_shape", dict(entries=edit("遊戲動畫#1", will_test="false"))),
        ("bad_shape", dict(entries=edit("遊戲動畫#1", search_places="遊戲選單"))),
        (
            "bad_shape",
            dict(providers=lambda ps: [{**ps[0], "games": [{**g, "role": "spare"} if g["role"] == "backup" else g for g in ps[0]["games"]]}]),
        ),
        ("skip_reason_untrue", dict(entries=edit("遊戲入口圖#1", will_test=False, skip_reason="no_account"))),
        ("skip_reason_untrue", dict(entries=edit("遊戲入口圖#1", will_test=False, skip_reason="no_method"))),
        ("entrance_main", dict(providers=lambda ps: [{**ps[0], "entrances": [{**e, "main": False} for e in ps[0]["entrances"]]}])),
        ("fail_when_missing", dict(entries=edit("廠商名稱#1", expect=""))),
        ("precheck_kind", dict(entries=edit("是否有大廳#1", scope="game"))),
        ("governs_unknown", dict(entries=edit("是否有大廳#1", governs=["電子/事前確認/是否有大廳#1"]))),
        ("provider_name_in_text", dict(entries=edit("廠商名稱#1", expect="看到甲"))),
        ("other_case_in_text", dict(entries=edit("遊戲動畫#1", expect="跟 Case/12 一樣"))),
        ("other_case_in_text", dict(entries=edit("遊戲動畫#1", fail_when="跟 test case３不同"))),
        ("other_case_in_text", dict(entries=edit("遊戲動畫#1", search_places=["case 2 的畫面"]))),
        ("provider_name_in_text", dict(entries=edit("廠商名稱#1", fail_when="不是甲"))),
        ("derive_not_tested", dict(entries=edit("case/1", will_test=False, skip_reason="tester_excluded", skip_quote="不用"))),  # the only case of 廠商入口圖
        ("derive_not_tested", dict(entries=edit("case/2", will_test=False, skip_reason="tester_excluded", skip_quote="不用"))),  # 遊戲入口圖 has its own test too
        ("derive_unknown", dict(entries=edit("是否有大廳#1", derive_from=["case/1"]))),
        ("skip_reason_untrue", dict(entries=edit("case/1", will_test=False, skip_reason="no_method", method={"source": "case", "text": ""}))),
        ("skip_reason_untrue", dict(entries=edit("廠商入口圖#1", will_test=False, skip_reason="no_method", method={"source": "case", "text": ""}))),
        ("method_missing", dict(entries=edit("廠商名稱#1", method={"source": "supplement", "text": "\u200b \n"}))),
        ("search_places_missing", dict(entries=edit("廠商名稱#1", search_places=["遊戲選單", " "]))),
        ("fail_when_missing", dict(entries=edit("廠商名稱#1", fail_when="\u200b"))),
        ("fail_when_missing", dict(entries=edit("廠商名稱#1", fail_when="。"))),
        ("fail_when_missing", dict(entries=edit("廠商名稱#1", expect="…"))),
        ("fail_when_missing", dict(entries=edit("廠商名稱#1", fail_when="\u3164"))),  # 看不見的字元，但算是文字
        ("fail_when_same", dict(entries=edit("廠商名稱#1", expect="兩邊相同", fail_when=" 兩邊相同\n"))),
        ("method_missing", dict(entries=edit("廠商名稱#1", method={"source": "supplement", "text": "-"}))),
        ("search_places_missing", dict(entries=edit("廠商名稱#1", search_places=["遊戲選單", "-"]))),
        ("source_wrong", dict(entries=edit("廠商名稱#1", method={"source": "case", "text": "看名稱"}))),
        ("source_wrong", dict(entries=edit("是否有大廳#1", method={"source": "case", "text": "看大廳"}))),
        ("source_wrong", dict(entries=edit("遊戲入口圖#1", method={"source": "case", "text": "只看第一款，其他當成一樣"}))),  # 自己測又有 case：畫面不會列出這個測法
        ("source_wrong", dict(entries=edit("廠商入口圖#1", method={"source": "supplement", "text": "逐款打開核對"}))),  # 只由 case 判定：這個測法不會有人做
        ("skip_not_used", dict(entries=edit("廠商名稱#1", skip_reason="capability_off"))),
        ("skip_not_used", dict(entries=edit("廠商名稱#1", skip_quote="不用"))),
        ("entrance_id", dict(providers=lambda ps: [{**ps[0], "entrances": [{**ps[0]["entrances"][0], "id": " "}]}])),
        ("entrance_id", dict(providers=lambda ps: [{**ps[0], "entrances": [{**ps[0]["entrances"][0], "id": "9001/1\n不會測 0 項"}]}])),
        ("entrance_id", dict(providers=lambda ps: [{**ps[0], "entrances": [{**e, "id": "9001/1"} for e in ps[0]["entrances"]]}])),
    ]

    def test_red_samples(self):
        for n, (code, over) in enumerate(self.RED):
            with self.subTest(code, n=n):
                rc, codes = self.codes(execute=call if n else run, **over)
                self.assertEqual(rc, 1)
                self.assertIn(code, codes)

    def test_other_spellings_of_a_name_with_a_space(self):
        spelled = lambda text: self.codes(dict(provider="Zed 9"), entries=edit("廠商名稱#1", method={"source": "supplement", "text": f"看 {text} 大廳"}))
        for text, code in (("Zed  9", "provider_name_in_text"), ("Zed\n9", "provider_name_in_text"), ("Zed9", "provider_name_alike"), ("Ｚed 9", "provider_name_alike")):
            with self.subTest(text):
                self.assertEqual(spelled(text), (1, [code]))
        self.assertEqual(spelled("{遊戲商}"), (0, []))

    def test_methods_that_point_to_another_case_are_refused(self):
        """測法會記住、下次照用，case 的編號與順序卻會變。"""
        codes = lambda text: self.codes(entries=edit("遊戲動畫#1", method={"source": "supplement", "text": text}))
        for text in ("照case 3 進入遊戲，再看動畫", "照案例3進入遊戲", "跟項次 12 一樣", "同上，再切換聲音開關", "如上，換一款遊戲"):
            with self.subTest(text):
                self.assertEqual(codes(text), (1, ["other_case_in_text"]))
        for text in ("照 test case，3 張截圖都要看得出在動", "看不同上架時間的 3 款遊戲", "看 showcase 3 的動畫"):
            with self.subTest(text):
                self.assertEqual(codes(text), (0, []))

    def test_wrong_fields_are_named(self):
        s, _ = std_session(self)
        without = lambda *names: lambda es: [{k: v for k, v in e.items() if k not in names} if e["id"].endswith("遊戲動畫#1") else e for e in es]
        nth = [e["id"] for e in mk_plan(s)["entries"]].index("電子/測試內容/遊戲動畫#1")
        for name, over, want in (
            ("two_missing", dict(entries=without("motion", "needs")), ("電子/測試內容/遊戲動畫#1", "needs、motion")),
            ("wrong_type", dict(entries=edit("遊戲動畫#1", will_test="false")), ("電子/測試內容/遊戲動畫#1", "will_test")),
            ("no_name", dict(entries=without("id")), (f"entries[{nth}]", "id")),
            ("provider", dict(providers=lambda ps: [{**ps[0], "total_games": "8"}]), ("甲", "total_games")),
            ("no_schema", dict(schema=None), (None, "schema")),
            ("another_schema", dict(schema=2), (None, "schema")),
        ):
            with self.subTest(name):
                mk_plan(s, **over)
                found, = last_json(run("plan_validate.py", "--session", s))["problems"]
                self.assertEqual((found["code"], found["id"], found["text"].rpartition("：")[2]), ("bad_shape", *want))

    def test_launch_item_may_be_a_case_and_is_not_needed_without_backups(self):
        plain = edit("遊戲入口圖#1", is_launch=False)
        self.assertEqual(self.codes(entries=lambda es: edit("case/2", is_launch=True)(plain(es))), (0, []))
        self.assertEqual(self.codes(dict(games=("G1", "G2", "G3")), entries=plain), (0, []))

    def test_launch_item_is_needed_for_each_provider(self):
        two = dict(providers=[("甲", "電子"), ("乙", "捕魚")])
        rc, codes = self.codes(two, entries=edit("捕魚/測試內容/遊戲入口圖#1", is_launch=False))
        self.assertEqual((rc, codes), (1, ["launch_missing"]))

    def test_lists_must_come_from_the_tabs_read_now(self):
        """重做 book_tabs.py 或重讀分頁之後沒有重新整理清單：少掉的項目在畫面與報告上都看不出來。"""
        def providers_are(*names):
            def change(s):
                self.assertEqual(call("book_tabs.py", "--session", s, *(arg for name in names for arg in ("--provider", name))).returncode, 0)
                write_json(os.path.join(s, "evidence", "games-乙.json"), {**load(s, "evidence", "games-甲.json"), "provider": "乙"})
            return change

        def more_cases(s):
            entry = next(e for e in load(s, "lists", "tabs.json")["to_capture"] if e["key"] == "cases-甲")
            put_capture(self, os.path.join(s, "lists", "raw"), "cases-甲", cases_rows([*CASES, CASES[0]]), book_id=entry["book_id"], gid=entry["gid"])

        def a_case_tab_was_added(s):
            """只重新讀了表單的分頁清單，沒有重做 book_tabs.py。"""
            tabs = [{"name": "Buglist", "gid": "14"}, {"name": "測試案例-甲", "gid": "15"}]
            put_index(self, os.path.join(s, "lists", "raw"), "index-book", "BOOKPROV0001", "表單", tabs)
            self.assertIn("book_tabs.py", last_json(call("build_snapshot.py", "--session", s))["problems"][0])

        def a_tab_is_gone(s):
            os.remove(os.path.join(s, "lists", "raw", "checklist-電子.json"))

        for name, change in (("added_provider_of_another_type", providers_are("甲:電子", "乙:捕魚")), ("renamed_provider", providers_are("乙:電子")),
                             ("added_provider_of_the_same_type", providers_are("甲:電子", "乙:電子")), ("tab_read_again", more_cases), ("tab_gone", a_tab_is_gone),
                             ("tab_added_to_the_workbook", a_case_tab_was_added)):
            with self.subTest(name):
                s, _ = std_session(self)
                change(s)
                mk_plan(s)
                r = run("plan_validate.py", "--session", s)
                self.assertEqual(r.returncode, 1)
                self.assertIn("lists_outdated", [p["code"] for p in last_json(r)["problems"]])

    def test_item_of_a_skipped_case_is_decided_in_the_plan_too(self):
        skip = dict(will_test=False, skip_reason="tester_excluded", skip_quote="不用")
        for name, item in (("skipped_as_well", skip), ("tested_by_itself", dict(own_test=True, derive_from=[], method={"source": "supplement", "text": "看圖"}))):
            with self.subTest(name):
                self.assertEqual(self.codes(entries=lambda es: edit("廠商入口圖#1", **item)(edit("case/1", **skip)(es))), (0, []))

    def test_item_without_any_method_may_be_skipped(self):
        self.assertEqual(self.codes(entries=edit("遊戲動畫#1", will_test=False, skip_reason="no_method", method={"source": "supplement", "text": " "})), (0, []))

    def test_methods_are_never_from_a_case_without_test_cases(self):
        self.assertIn("source_wrong", self.codes(dict(env_text=NO_CASES_ENV), entries=edit("廠商名稱#1", method={"source": "case", "text": "看名稱"}))[1])

    def test_money_in_the_path_of_a_case_counts(self):
        case = lambda *path: dict(case_rows=cases_rows([*CASES, (*path, "開啟遊戲看畫面", "顯示正確")]))
        self.assertEqual(self.codes(case("遊戲畫面", "大小", "顯示")), (0, []))
        for path in (("餘額與派彩", "大小", "顯示"), ("遊戲畫面", "額度", "顯示"), ("遊戲畫面", "大小", "注單")):
            with self.subTest(path):
                self.assertEqual(self.codes(case(*path)), (1, ["money_visual"]))

    def test_the_list_of_games_must_be_the_lobby_of_this_provider(self):
        for name, path, wrong in (
            ("of_another_provider", "evidence/games-乙.json", {"provider": "乙"}),
            ("outside_the_evidence_folder", "lobby.json", {}),
            ("outside_by_another_spelling", "evidence/../lobby.json", {}),
            ("blank_name", "evidence/lobby.json", {"games": ["G1", "G2", "G3", "G4", "G5", "G6", "G8", " "]}),
            ("name_of_two_lines", "evidence/lobby.json", {"games": ["G1", "G2", "G3", "G4", "G5", "G6", "G8", "G7\nG9"]}),
            ("two_games_of_one_name", "evidence/lobby.json", {"games": ["G1", "G2", "G3", "G4", "G5", "G6", "G8", "G8"]}),
            ("not_names", "evidence/lobby.json", {"games": 8}),
        ):
            with self.subTest(name):
                s, _ = std_session(self)
                mk_plan(s, providers=lambda ps: [{**ps[0], "games_evidence": path}])
                write_json(os.path.join(s, path), {**load(s, "evidence", "games-甲.json"), **wrong})
                self.assertIn("games_evidence", [p["code"] for p in last_json(run("plan_validate.py", "--session", s))["problems"]])

    def test_edited_snapshot_is_noticed(self):
        s, _ = std_session(self)
        mk_plan(s)
        f = os.path.join(s, "lists", "test-list.json")
        j = load(f)
        j["cases"]["items"][0]["expected"] = "改了"
        write_json(f, j)
        self.assertIn("snapshot_mismatch", [p["code"] for p in last_json(run("plan_validate.py", "--session", s))["problems"]])

    def test_skipped_entries_need_no_method_details(self):
        self.assertEqual(self.codes(entries=edit("金額顯示#1", fail_when="", search_places=[])), (0, []))

    def test_new_provider_needs_every_lobby_game(self):
        self.assertIn("games_count", self.codes(dict(mode="new_provider"))[1])  # the default plan has 5 main games of 8
        allg = lambda ps: [{**ps[0], "games": [{"name": f"G{i}", "role": "main"} for i in range(1, 9)] + [{"name": "G8", "role": "second_member"}]}]
        self.assertEqual(self.codes(dict(mode="new_provider"), providers=allg), (0, []))
        self.assertIn(
            "games_count",
            self.codes(
                dict(mode="new_provider"), providers=lambda ps: [{**allg(ps)[0], "games": allg(ps)[0]["games"] + [{"name": "G8", "role": "backup"}]}]
            )[1],
        )

    def test_governs_stays_inside_its_type(self):
        self.assertIn(
            "governs_unknown",
            self.codes(
                dict(providers=[("甲", "電子"), ("乙", "捕魚")]), entries=edit("電子/事前確認/是否有大廳#1", governs=["捕魚/測試內容/遊戲動畫#1"])
            )[1],
        )

    def test_fewer_than_five_games_in_the_lobby(self):
        few = dict(games=("G1", "G2", "G3"))
        self.assertEqual(self.codes(few), (0, []))  # all three are main; the second member reuses one
        self.assertIn("games_count", self.codes(few, providers=lambda ps: [{**ps[0], "games": ps[0]["games"][1:]}])[1])

    def test_item_left_to_a_case_needs_that_case_at_every_provider(self):
        two = dict(providers=[("丙", "捕魚"), ("丁", "捕魚")], book=({"name": "測試案例-丙", "gid": "15"},))
        self.assertIn("no_method", self.codes(two)[1])  # 丁 has no test cases
        self.assertEqual(self.codes(two, entries=edit("廠商入口圖#1", own_test=True)), (1, ["source_wrong"]))
        self.assertEqual(self.codes(two, entries=edit("廠商入口圖#1", own_test=True, method={"source": "supplement", "text": "看圖"})), (0, []))


if __name__ == "__main__":
    unittest.main()
