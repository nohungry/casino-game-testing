# -*- coding: utf-8 -*-
"""plan_validate.py：計畫必須逐項齊全，不會測的要有真的原因。

資料全部是編造的；程式一律用命令列執行，只有純函式直接呼叫。
"""

import os, sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from checklist_samples import *  # noqa: E402,F403


class Plan(unittest.TestCase):
    def codes(self, session_kw=None, **over):
        s, _ = std_session(self, **(session_kw or {}))
        mk_plan(s, **over)
        r = run("plan_validate.py", "--session", s)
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
        ("money_visual", dict(entries=edit("金額顯示#1", kind="visual", needs=["look"], will_test=True, skip_reason=None))),
        ("money_visual", dict(entries=edit("金額顯示#1", kind="text_match", needs=["look"], will_test=True, skip_reason=None))),
        ("precheck_kind", dict(entries=edit("是否有大廳#1", kind="visual"))),
        ("precheck_kind", dict(entries=edit("廠商名稱#1", kind="precheck"))),
        ("derive_unknown", dict(entries=edit("廠商入口圖#1", derive_from=["case/9"]))),
        ("no_method", dict(entries=edit("廠商入口圖#1", derive_from=[]))),
        ("no_method", dict(entries=edit("金額顯示#1", own_test=False))),
        ("launch_scope", dict(entries=edit("廠商名稱#1", is_launch=True))),
        ("governs_unknown", dict(entries=edit("是否有大廳#1", governs=["電子/測試內容/不存在#1"]))),
        ("governs_unknown", dict(entries=edit("廠商名稱#1", governs=["電子/測試內容/遊戲動畫#1"]))),
        ("provider_name_in_text", dict(entries=edit("廠商名稱#1", method={"source": "supplement", "text": "比對前台顯示的甲名稱"}))),
        ("provider_name_in_text", dict(entries=edit("遊戲動畫#1", search_places=["樣板商大廳"]))),
        ("entrance_main", dict(providers=lambda ps: [{**ps[0], "entrances": [{**e, "main": True} for e in ps[0]["entrances"]]}])),
        ("games_count", dict(providers=lambda ps: [{**ps[0], "games": ps[0]["games"][1:]}])),
        ("games_duplicate", dict(providers=lambda ps: [{**ps[0], "games": ps[0]["games"] + [{"name": "G1", "role": "backup"}]}])),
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
        ("provider_name_in_text", dict(entries=edit("廠商名稱#1", fail_when="不是甲"))),
        ("derive_not_tested", dict(entries=edit("case/1", will_test=False, skip_reason="tester_excluded", skip_quote="不用"))),  # the only case of 廠商入口圖
        ("derive_not_tested", dict(entries=edit("case/2", will_test=False, skip_reason="tester_excluded", skip_quote="不用"))),  # 遊戲入口圖 has its own test too
        ("derive_unknown", dict(entries=edit("是否有大廳#1", derive_from=["case/1"]))),
        ("skip_reason_untrue", dict(entries=edit("case/1", will_test=False, skip_reason="no_method", method={"source": "case", "text": ""}))),
        ("skip_reason_untrue", dict(entries=edit("廠商入口圖#1", will_test=False, skip_reason="no_method", method={"source": "case", "text": ""}))),
        ("method_missing", dict(entries=edit("廠商名稱#1", method={"source": "supplement", "text": "\u200b \n"}))),
        ("search_places_missing", dict(entries=edit("廠商名稱#1", search_places=["遊戲選單", " "]))),
        ("fail_when_missing", dict(entries=edit("廠商名稱#1", fail_when="\u200b"))),
        ("source_not_case", dict(entries=edit("廠商名稱#1", method={"source": "case", "text": "看名稱"}))),
        ("source_not_case", dict(entries=edit("是否有大廳#1", method={"source": "case", "text": "看大廳"}))),
        ("entrance_id", dict(providers=lambda ps: [{**ps[0], "entrances": [{**ps[0]["entrances"][0], "id": " "}]}])),
        ("entrance_id", dict(providers=lambda ps: [{**ps[0], "entrances": [{**ps[0]["entrances"][0], "id": "9001/1\n不會測 0 項"}]}])),
        ("entrance_id", dict(providers=lambda ps: [{**ps[0], "entrances": [{**e, "id": "9001/1"} for e in ps[0]["entrances"]]}])),
    ]

    def test_red_samples(self):
        for n, (code, over) in enumerate(self.RED):
            with self.subTest(code, n=n):
                rc, codes = self.codes(**over)
                self.assertEqual(rc, 1)
                self.assertIn(code, codes)

    def test_item_of_a_skipped_case_is_decided_in_the_plan_too(self):
        skip = dict(will_test=False, skip_reason="tester_excluded", skip_quote="不用")
        for name, item in (("skipped_as_well", skip), ("tested_by_itself", dict(own_test=True, derive_from=[], method={"source": "supplement", "text": "看圖"}))):
            with self.subTest(name):
                self.assertEqual(self.codes(entries=lambda es: edit("廠商入口圖#1", **item)(edit("case/1", **skip)(es))), (0, []))

    def test_item_without_any_method_may_be_skipped(self):
        self.assertEqual(self.codes(entries=edit("遊戲動畫#1", will_test=False, skip_reason="no_method", method={"source": "supplement", "text": " "})), (0, []))

    def test_methods_are_never_from_a_case_without_test_cases(self):
        self.assertIn("source_not_case", self.codes(dict(env_text=NO_CASES_ENV), entries=edit("廠商名稱#1", method={"source": "case", "text": "看名稱"}))[1])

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
        self.assertEqual(self.codes(two, entries=edit("廠商入口圖#1", own_test=True)), (1, ["source_not_case"]))
        self.assertEqual(self.codes(two, entries=edit("廠商入口圖#1", own_test=True, method={"source": "supplement", "text": "看圖"})), (0, []))


if __name__ == "__main__":
    unittest.main()
