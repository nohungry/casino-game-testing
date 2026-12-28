# -*- coding: utf-8 -*-
"""book_tabs.py：表單有哪些分頁、缺的改讀公版、test case 分頁屬於哪一間遊戲商。

資料全部是編造的；要驗證的那一次用命令列執行，準備樣本的在同一個行程裡執行，純函式直接呼叫。
"""

import os, sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from checklist_samples import *  # noqa: E402,F403


class Tabs(unittest.TestCase):
    def go(self, providers, book, book_id="BOOKPROV0001", template_id="BOOKTMPL0001", env_text=GOOD_ENV, template=TMPL):
        s, _ = mk_session(self, env_text=env_text)
        raw = os.path.join(s, "lists", "raw")
        put_index(self, raw, "index-book", book_id, "甲 遊戲商", book)
        put_index(self, raw, "index-template", template_id, "公版", template)
        return run("book_tabs.py", "--session", s, *[a for p in providers for a in ("--provider", p)])

    def caps(self, j, key="to_capture"):
        return [(c["key"], c["from"], c["book_id"], c["gid"]) for c in j[key]]

    def test_workbook_with_only_a_buglist_gets_everything_from_the_templates(self):
        j = last_json(self.go(["甲:電子"], [{"name": "Buglist", "gid": "14"}]))
        self.assertEqual((j["types"]["電子"]["use"], j["cases"]), ("template", {"甲": {"use": "template", "book": None}}))
        self.assertEqual(j["to_create"], ["電子遊戲", "測試案例-甲", "投注紀錄"])
        self.assertEqual(self.caps(j), [("checklist-電子", "template", "BOOKTMPL0001", "21"), ("cases-甲", "template_cases", "BOOKCASE0001", "42")])
        self.assertEqual(j["to_compare"], [])

    def test_new_workbook_also_needs_a_buglist(self):
        j = last_json(self.go(["甲:電子"], ONE_TAB))
        self.assertEqual((j["to_create"], j["unused_tabs"]), (["電子遊戲", "測試案例-甲", "Buglist", "投注紀錄"], ["工作表1"]))

    def test_the_names_of_missing_tabs_are_names_the_program_accepts(self):
        """測試人員照列出來的名稱把分頁加進表單，就要讀得到。"""
        providers = ["甲:電子", "乙:小遊戲", "丙:真人"]
        missing = last_json(self.go(providers, ONE_TAB))["to_create"]
        added = last_json(self.go(providers, [{"name": name, "gid": str(n)} for n, name in enumerate(missing, 11)]))
        self.assertEqual((len(missing), added["to_create"], added["unmatched_case_tabs"], added["unused_tabs"]), (7, [], [], []))

    def test_tabs_already_in_the_workbook_win(self):
        j = last_json(
            self.go(
                ["甲:電子"],
                [
                    {"name": "電子", "gid": "11"},
                    {"name": "測試案例", "gid": "15"},
                    {"name": "下注紀錄", "gid": "13"},
                    {"name": "Buglist", "gid": "14"},
                ],
            )
        )
        self.assertEqual((j["types"]["電子"]["use"], j["cases"]["甲"]["use"], j["to_create"]), ("book", "book", []))
        self.assertEqual(self.caps(j), [("checklist-電子", "book", "BOOKPROV0001", "11"), ("cases-甲", "book", "BOOKPROV0001", "15")])
        self.assertEqual(self.caps(j, "to_compare"), [("template-checklist-電子", "template", "BOOKTMPL0001", "21")])

    def test_two_providers_one_named_case_tab(self):
        j = last_json(self.go(["甲:電子", "乙:小遊戲"], [{"name": "測試案例-甲", "gid": "15"}, {"name": "測試案例-丙", "gid": "16"}]))
        self.assertEqual((j["cases"]["甲"]["use"], j["cases"]["乙"]["use"], j["unmatched_case_tabs"]), ("book", "template", ["測試案例-丙"]))
        self.assertIn("測試案例-乙", j["to_create"])
        self.assertEqual(j["unused_tabs"], [])  # 對不上的 test case 分頁已經另外列出

    def test_type_without_a_case_template(self):
        j = last_json(self.go(["丙:真人"], ONE_TAB))
        self.assertEqual((j["cases"], [c["key"] for c in j["to_capture"]]), ({}, ["checklist-真人"]))
        self.assertEqual(last_json(self.go(["丙:真人"], [{"name": "測試案例", "gid": "15"}]))["cases"]["丙"]["use"], "book")

    def test_templates_that_are_not_configured(self):
        env = NO_CASES_ENV.replace("TEMPLATE_BUGLIST=https://docs.google.com/spreadsheets/d/BOOKBUGS0001/edit?gid=7", "TEMPLATE_BUGLIST=none")
        no_bets = [t for t in TMPL if t["name"] != "投注記錄"]
        j = last_json(self.go(["甲:電子"], ONE_TAB, env_text=env, template=no_bets))
        self.assertEqual((j["cases"], j["to_create"], [c["key"] for c in j["to_capture"]]), ({}, ["電子遊戲"], ["checklist-電子"]))
        self.assertEqual(last_json(self.go(["甲:電子"], [{"name": "測試案例", "gid": "15"}], env_text=env))["cases"]["甲"]["use"], "book")

    def test_provider_name_is_literal(self):
        j = last_json(self.go(["A+ (電子):電子"], [{"name": "測試案例-A+ (電子)", "gid": "15"}, {"name": "測試案例-A", "gid": "16"}]))
        self.assertEqual(
            (j["cases"]["A+ (電子)"]["book"]["gid"], j["to_capture"][1]["key"], j["unmatched_case_tabs"]), ("15", "cases-A+ (電子)", ["測試案例-A"])
        )

    def test_who_a_case_tab_belongs_to(self):
        for name, providers, tab, owner in (
            ("case_of_letters_is_ignored", ["QX:電子"], "測試案例-qx", "QX"),
            ("plain_tab_and_one_provider_with_cases", ["甲:電子", "丙:真人"], "測試案例", "甲"),
            ("full_width_hyphen", ["甲:電子"], "測試案例－甲", "甲"),
            ("full_width_colon", ["甲:電子"], "測試案例：甲", "甲"),
            ("colon", ["甲:電子"], "測試案例:甲", "甲"),
            ("underscore", ["Zed 9:電子"], "測試案例_zed9", "Zed 9"),
        ):
            with self.subTest(name):
                self.assertEqual(
                    last_json(self.go(providers, [{"name": tab, "gid": "15"}]))["cases"], {owner: {"use": "book", "book": {"name": tab, "gid": "15"}}}
                )

    def test_tab_names_with_spaces_and_invisible_characters(self):
        names = (" 電子\u200b ", "測試案例\u200b 甲", " 下注記錄", "Bug  List")
        j = last_json(self.go(["甲:電子"], [{"name": name, "gid": str(n)} for n, name in enumerate(names, 11)]))
        self.assertEqual((j["to_create"], [c["gid"] for c in j["to_capture"]], j["bet_record"]["book"]["gid"]), ([], ["11", "12"], "13"))

    def refused(self, r):
        """必須擋下，而且沒有寫入 tabs.json；回傳各條說明接起來的文字。"""
        self.assertEqual(r.returncode, 2, r.stdout + r.stderr)
        self.assertFalse(os.path.exists(os.path.join(r.args[r.args.index("--session") + 1], "lists", "tabs.json")))
        return " ".join(last_json(r)["problems"])

    def test_red_samples(self):
        plain = [{"name": "測試案例", "gid": "15"}]
        for name, providers, book, why in (
            ("type_nowhere", ["甲:彩票"], ONE_TAB, "都沒有「彩票」"),
            ("not_a_type", ["甲:賽馬"], ONE_TAB, "沒有「賽馬」這個類型"),
            ("same_provider_twice", ["甲:電子", "甲:真人"], ONE_TAB, "不只一次"),
            ("no_type", ["甲"], ONE_TAB, "要寫成"),
            ("empty_name", [":電子"], ONE_TAB, "要寫成"),
            ("same_safe_name", ["甲/乙:電子", "甲:乙:電子"], ONE_TAB, "「甲/乙」與「甲:乙」"),
            ("names_differ_only_in_letter_case", ["QX:電子", "qx:小遊戲"], ONE_TAB, "「QX」與「qx」"),
            ("names_differ_only_in_a_separator", ["Zed 9:電子", "Zed-9:小遊戲"], ONE_TAB, "「Zed 9」與「Zed-9」"),
            ("two_tabs_for_one_type", ["甲:電子"], [{"name": "電子", "gid": "11"}, {"name": "電子遊戲", "gid": "19"}], "2 個「電子」"),
            ("plain_case_tab_two_providers", ["甲:電子", "乙:小遊戲"], plain, "看不出分頁"),
            ("plain_case_tab_and_nobody_uses_the_template", ["甲:真人", "丙:真人"], plain, "看不出分頁"),
            ("plain_case_tab_beside_a_named_one", ["甲:電子", "乙:小遊戲"], [{"name": "測試案例-甲", "gid": "16"}, *plain], "看不出分頁"),
            ("two_case_tabs_one_provider", ["甲:電子"], [{"name": "測試案例-甲", "gid": "15"}, {"name": "測試案例（甲）", "gid": "16"}],
             "兩個 test case 分頁"),
        ):
            with self.subTest(name):
                self.assertIn(why, self.refused(self.go(providers, book)))

    def test_index_of_another_workbook_is_refused(self):
        self.assertIn("index-book", self.refused(self.go(["甲:電子"], ONE_TAB, book_id="BOOKOTHER001")))
        self.assertIn("index-template", self.refused(self.go(["甲:電子"], ONE_TAB, template_id="BOOKOTHER001")))


if __name__ == "__main__":
    unittest.main()
