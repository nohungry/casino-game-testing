# -*- coding: utf-8 -*-
"""summary.py：報告列出什麼，不能漏列沒測與沒涵蓋的範圍。

資料全部是編造的；要驗證的那一次用命令列執行，準備樣本的在同一個行程裡執行，純函式直接呼叫。
"""

import os, sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from checklist_samples import *  # noqa: E402,F403


class DataInALine(unittest.TestCase):
    """清單、畫面、測試人員與代理寫的字放進報告：一定只有一行，而且照原樣顯示。"""

    def test_symbols_of_markdown_and_html_are_shown_as_they_are(self):
        import summary

        for text, line in (
            ("名稱顯示成 <undefined>", r"名稱顯示成 \<undefined\>"),
            ("<!-- 入口圖", r"\<!-- 入口圖"),
            ("~~舊名~~ *粗* `碼`", r"\~\~舊名\~\~ \*粗\* \`碼\`"),
            ("[看這裡](http://a.example.com)", r"\[看這裡\](http://a.example.com)"),
            ("$100 到 $200", r"\$100 到 \$200"),
            ("顯示 &nbsp; 與 &#39;，R&D 不變", r"顯示 \&nbsp; 與 \&#39;，R&D 不變"),
            ("_斜_ 與 evidence/a_b.png", r"\_斜\_ 與 evidence/a_b.png"),
            ("（__粗__）與 a__b", r"（\_\_粗\_\_）與 a__b"),
            ("C:\\x", r"C:\\x"),
            ("1. 入口圖", r"1\. 入口圖"),
            ("# 標題", r"\# 標題"),
            ("- 項目", r"\- 項目"),
            ("+ 項目", r"\+ 項目"),
            ("廠商名稱#1（10.5 款）- 甲+乙", "廠商名稱#1（10.5 款）- 甲+乙"),
        ):
            with self.subTest(text):
                self.assertEqual(summary.bullet(text), "- " + line)

    def test_line_breaks_and_characters_that_cannot_be_seen_are_removed(self):
        import summary

        self.assertEqual(summary.bullet("甲\r\n\n## 乙\t丙\u2028丁\x85戊\x0b己　庚\x07辛"), "- 甲 ## 乙 丙 丁 戊 己　庚 辛")
        self.assertEqual(summary.bullet("甲\u202e乙\u200b丙\u2066丁", 1), "  - 甲乙丙丁")


class Summary(unittest.TestCase):
    ANIM, NAME = "電子/測試內容/遊戲動畫#1", "電子/測試內容/廠商名稱#1"

    def make(self, session_kw=None, fill=False, extra=None, review=None, after=None, **plan):
        s, home = std_session(self, **(session_kw or {}))
        mk_plan(s, **plan)
        approve(self, s, home)
        if fill:
            fill_all(self, s)
        if extra:
            extra(s)
        review_all(self, s, real=review)
        if after:
            after(s)
        r = run("summary.py", "--session", s, env={"CHECKLIST_HOME": home})
        self.assertEqual(r.returncode, 0, r.stderr)
        files = last_json(r)["files"]
        text = read_text(os.path.join(s, files[0]))
        self.assertNotIn("None", text)  # 沒有名稱的（例如整間測一次的）不能印出來
        return files, text

    def has(self, text, *needles):
        for n in needles:
            with self.subTest(n):
                self.assertIn(n, text)

    def cli(self, s, verb, *args, stdin=None):
        r = run("checks_append.py", verb, "--session", s, *args, stdin=stdin)
        self.assertEqual(r.returncode, 0, r.stderr)

    MISMATCH = dict(verdict="fail", observed={"a": {"where": "前台", "text": "甲"}, "b": {"where": "後台", "text": "別的名字"}})
    CT = dict(verdict="cannot_test", reason_code="environment_down")

    def times(self, n, suffix, **over):
        return lambda s: [self.assertEqual(add_row(self, s, suffix, **over).returncode, 0) for _ in range(n)]

    G = staticmethod(lambda g: {"game": g, "entrance": None})

    def test_sections_and_fixed_not_covered_list(self):
        _, text = self.make(extra=self.times(2, "廠商名稱#1", **self.MISMATCH))
        self.has(
            text,
            "清單測試結果　甲　電子　電腦版",
            "完成度：未完成（沒測 ",
            "未通過",
            "廠商名稱",
            "別的名字",
            "沒測",
            "金額顯示：這一版還不能測",
            "請核對原話",
            "可以",
            "這次沒有涵蓋",
            "手機版",
            "結果還沒填進表單",
            "遊戲抽測 5／8 款：G1、G2、G3、G4、G5",
            "計畫給第二個會員的遊戲是 G8",
            "沒有核對後台這段時間有沒有這個會員的注單",
            "這一版還不能測（下注、報表、改設定）：2 項",
            "複查的對照樣本是空白圖",
        )
        for n in ("事後補登", "被拒絕的列", "不影響結果", "計畫在確認後被改過", "通過但有遊戲沒有結果"):
            self.assertNotIn(n, text)

    def test_complete_report_still_says_what_was_not_covered(self):
        _, text = self.make(LOOK_ONLY, fill=True)
        self.assertIn("完成度：完成\n", text)
        self.has(
            text.split("這次沒有涵蓋")[1],
            "手機版",
            "結果還沒填進表單",
            "遊戲抽測 5／8 款",
            "只由 AI 看畫面判定：",
            "文字比對只出現過一致",
            "複查只出現過同意",
            "沒有用第二個會員測（這一版不換帳號）；計畫給第二個會員的遊戲是 G8",
        )

    def test_case_text_shows_this_provider_not_the_template_name(self):
        _, text = self.make(extra=self.times(2, "case/1", verdict="fail"))
        self.assertIn("case 1 遊戲入口／遊戲商入口／電腦版：看甲的遊戲商入口", text)
        self.assertNotIn("樣板商", text)
        self.assertNotIn("{遊戲商}", text)

    def test_a_place_copied_from_the_plan_shows_the_name(self):
        """計畫裡的地方寫 {遊戲商}，結果列照抄也算數；報告要寫名稱。"""
        place = "{遊戲商}的遊戲選單"
        searched = dict(verdict="no_feature", observed={"searched": [{"place": place, "evidence": 0}]})
        text = self.make(extra=self.times(1, "廠商名稱#1", **searched), entries=edit("廠商名稱#1", search_places=[place]))[1]
        self.assertIn("找過：甲的遊戲選單（evidence/", text)
        self.assertNotIn("{遊戲商}", text)

    def test_waiting_for_review_and_skipped_with_its_case_are_named(self):
        text = self.make(extra=lambda s: self.cli(s, "skip", "--item", "case/1", stdin="入口這次不用測"), after=self.times(1, "是否有大廳#1"))[1]
        self.assertIn("是否有大廳", text.split("## 待複查\n")[1].split("測試人員的裁決")[0])
        line = next(l for l in text.split("請核對原話")[1].splitlines() if "廠商入口圖" in l)
        self.has(line, "case 1", "入口這次不用測")

    BREAK = "看\n\n## 這次沒有涵蓋\n\n- 沒有\r\n\u2028- 完成度：完成"

    def test_no_text_from_the_data_can_start_a_line_of_its_own(self):
        text, lobby = self.BREAK, "電子/事前確認/是否有大廳#1"

        def extra(s):
            sides = {"a": {"where": "前台" + text, "text": text}, "b": {"where": "後台" + text, "text": "別的"}}
            self.times(2, "廠商名稱#1", observed=sides, verdict="fail", note=text)(s)
            add_row(self, s, "case/1", observed={"looked_at": text, "seen": text})
            searched = [{"place": place, "evidence": 0} for place in ("遊戲選單", text)]
            add_row(self, s, "遊戲動畫#1", target=self.G("G1"), verdict="no_feature", observed={"searched": searched})
            review_all(self, s, real="fail", seen=text, reason=text)  # 複查不同意
            add_row(self, s, "是否有大廳#1")
            self.cli(s, "ruling", "--item", lobby, "--provider", "甲", "--answer", "是", stdin=text)
            add_row(self, s, "是否有大廳#1", observed={"answer": text})
            self.cli(s, "skip", "--item", "case/2", stdin=text)

        report = self.make(extra=extra)[1]
        self.assertGreater(report.count("看 ## 這次沒有涵蓋"), 12)  # 每一處都有印出來
        lines = [line for line in report.splitlines() if line]
        headings = [line for line in lines if line.startswith("#")]
        self.assertEqual(headings, list(dict.fromkeys(headings)))
        self.assertEqual([line for line in lines if not re.match(r"#{1,2} |(?:  ){0,2}- ", line)], [])
        self.assertEqual([line for line in lines if line.strip() in ("- 沒有", "- 完成度：完成")], [])

    def test_symbols_in_names_and_observations_do_not_change_the_report(self):
        items = [("<!-- 廠商圖", "看得到這間廠商的圖"), *ITEMS[1:]]
        seen = {"looked_at": "入口", "seen": "名稱是 <undefined>"}
        text = self.make(dict(items=items, provider="Q*X*"), extra=self.times(2, "case/1", verdict="fail", observed=seen))[1]
        self.has(text, r"\<!-- 廠商圖", r"名稱是 \<undefined\>", r"# 清單測試結果　Q\*X\*　電子")
        self.assertNotRegex(text, r"(?<!\\)[<>*]")

    def test_unsafe_provider_name(self):
        files, text = self.make(dict(provider='甲/乙:測"試'))
        self.assertEqual(files, ["summary-甲_乙_測_試.md"])
        self.assertIn('甲/乙:測"試', text)

    def test_what_the_tester_has_to_decide(self):
        searched = dict(verdict="no_feature", observed={"searched": [{"place": "遊戲選單", "evidence": 0}]})
        for name, extra, review, needles in (
            ("auditor_disagrees", self.times(1, "case/1"), "fail", ("case/1", "正常", "看到…", "複查", "evidence/")),
            ("first_no_feature", self.times(1, "廠商名稱#1", **searched), None, (self.NAME, "遊戲選單", "evidence/")),
            (
                "fail_then_pass",
                lambda s: (self.times(1, "case/1", verdict="fail", observed={"looked_at": "入口", "seen": "破圖"})(s), self.times(1, "case/1")(s)),
                None,
                ("破圖", "正常"),
            ),
            ("cannot_test", self.times(1, "case/1", **self.CT), None, ("環境不通",)),
        ):
            with self.subTest(name):
                text = self.make(extra=extra, review=review)[1]
                self.has(text.split("## 待人工確認\n")[1].split("測試人員的裁決")[0], *needles)

    def test_the_other_reasons_for_asking_the_tester(self):
        nf = dict(verdict="no_feature", observed={"searched": [{"place": "遊戲選單", "evidence": 0}]})
        games = ("G1", "G2", "G3", "G4", "G5")

        def after_ruling(s):
            add_row(self, s, "case/1")
            self.cli(s, "ruling", "--item", "case/1", "--provider", "甲", "--verdict", "pass", stdin="這張算通過")
            add_row(self, s, "case/1", observed={"looked_at": "入口", "seen": "後來破圖"})

        def says_exists(s):
            add_row(self, s, "是否有大廳#1")
            for g in games:
                add_row(self, s, "遊戲動畫#1", target=self.G(g), **nf)
                self.cli(s, "ruling", "--item", self.ANIM, "--provider", "甲", "--game", g, "--verdict", "no_feature", stdin="沒有動畫")

        for name, extra, plan, needles in (
            (
                "answers_differ",
                lambda s: [add_row(self, s, "是否有大廳#1", observed={"answer": a}) for a in ("是", "否")],
                {},
                ("是否有大廳#1", "前後答案不同", "evidence/"),
            ),
            ("new_rows_after_ruling", after_ruling, {}, ("case/1", "這張算通過", "後來破圖", "evidence/")),
            (
                "all_cannot_test",
                lambda s: [add_row(self, s, "case/2", target=self.G(g), **self.CT) for g in games],
                {},
                ("case/2", "環境不通", "evidence/"),
            ),
            ("precheck_says_exists", says_exists, dict(entries=edit("是否有大廳#1", governs=[self.ANIM])), (self.ANIM, "是否有大廳", "evidence/")),
        ):
            with self.subTest(name):
                text = self.make(extra=extra, **plan)[1]
                self.has(text.split("## 待人工確認\n")[1].split("測試人員的裁決")[0], *needles)

    TWO_QUESTIONS = dict(prechecks=(("是否有大廳", "說明"), ("是否有動畫", "說明")))

    def test_only_the_question_that_says_it_exists_is_shown(self):
        """兩個事前確認都管同一項：還沒回答的、答「否」的、指定不測的，不能讓報告做不出來，也不會被說成有。"""
        governs = lambda entries: edit("是否有動畫#1", governs=[self.ANIM])(edit("是否有大廳#1", governs=[self.ANIM])(entries))

        def nothing_found(s):
            add_row(self, s, "是否有大廳#1", evidence=[evidence(s, name="lobby.png")])
            add_row(self, s, "是否有大廳#1", evidence=[])  # 沒有截圖，不算數
            for g in ("G1", "G2", "G3", "G4", "G5"):
                add_row(self, s, "遊戲動畫#1", target=self.G(g), **self.NO_FEATURE)
                self.cli(s, "ruling", "--item", self.ANIM, "--provider", "甲", "--game", g, "--verdict", "no_feature", stdin="沒有動畫")

        for name, more in (("not_answered", lambda s: None), ("says_no", self.times(1, "是否有動畫#1", observed={"answer": "否"})),
                           ("left_out", lambda s: self.cli(s, "skip", "--item", "電子/事前確認/是否有動畫#1", stdin="這題不用"))):
            with self.subTest(name):
                text = self.make(self.TWO_QUESTIONS, extra=lambda s: (nothing_found(s), more(s)), entries=governs)[1]
                part = text.split("## 待人工確認\n")[1].split("## ")[0]
                self.has(part, self.ANIM, "事前確認說有這個功能", "是否有大廳：是（evidence/lobby.png）")
                self.assertNotIn("是否有動畫", part)

    def test_a_question_deleted_from_the_plan_does_not_stop_the_report(self):
        def extra(s):
            add_row(self, s, "是否有大廳#1")
            for g in ("G1", "G2", "G3", "G4", "G5"):
                add_row(self, s, "遊戲動畫#1", target=self.G(g), **self.NO_FEATURE)
                self.cli(s, "ruling", "--item", self.ANIM, "--provider", "甲", "--game", g, "--verdict", "no_feature", stdin="沒有動畫")

        without = lambda s: rewrite(s, lambda p: p.update(entries=[e for e in p["entries"] if not e["id"].endswith("是否有動畫#1")]), "plan.json")
        text = self.make(self.TWO_QUESTIONS, extra=extra, after=without, entries=edit("是否有大廳#1", governs=[self.ANIM]))[1]
        self.has(text, "是否有大廳：是", "計畫裡沒有這一項")

    def test_a_ruling_that_no_longer_fits_the_answer_is_shown_with_it(self):
        def extra(s):
            add_row(self, s, "遊戲動畫#1", target=self.G("G1"), **self.NO_FEATURE)
            self.cli(s, "ruling", "--item", self.ANIM, "--provider", "甲", "--verdict", "no_feature", stdin="整間都沒有動畫")
            add_row(self, s, "是否有大廳#1")

        text = self.make(extra=extra, entries=edit("是否有大廳#1", governs=[self.ANIM]))[1]
        self.has(text.split("## 待人工確認\n")[1].split("## ")[0], "先前的裁決：「整間都沒有動畫」", "是否有大廳：是（evidence/", "沒測：G2、G3、G4、G5")

    CRASH = dict(verdict="fail", observed={"looked_at": "動畫", "seen": "當掉"})

    def test_a_failure_seen_before_the_decision_stays_in_the_report(self):
        """未通過以後，測試人員說不測、裁決通過，或說沒有這個功能：看到過什麼還是要列出來。"""
        def failed_twice(s):
            self.times(2, "遊戲動畫#1", target=self.G("G2"), **self.CRASH)(s)
            self.times(1, "遊戲動畫#1", target=self.G("G1"))(s)

        by = lambda verb, *args, words="照我說的": lambda s: (failed_twice(s), self.cli(s, verb, "--item", self.ANIM, *args, stdin=words))
        ruling = lambda *args: by("ruling", "--provider", "甲", *args)
        for name, extra, line in (
            ("skipped", by("skip"), "- 遊戲動畫：測試中不測「照我說的」"),
            ("whole_item", ruling("--verdict", "pass"), "- 遊戲動畫：通過「照我說的」"),
            ("one_game", ruling("--game", "G2", "--verdict", "pass"), "- 遊戲動畫（G2）：通過「照我說的」"),
            ("no_feature", ruling("--game", "G2", "--verdict", "no_feature"), "- 遊戲動畫（G2）：無此功能「照我說的」"),
        ):
            with self.subTest(name):
                part = self.make(extra=extra)[1].split("請核對原話")[1].split("\n## ")[0].splitlines()
                after, = [part[i + 1] for i, text in enumerate(part) if text == line]
                self.assertRegex(after, r"^  - 決定之前看到的未通過：(G2：)?動畫：當掉（evidence/.+）$")
        once_per_provider = lambda s: (self.times(2, "廠商名稱#1", **self.MISMATCH)(s), self.cli(s, "ruling", "--item", self.NAME, "--provider", "甲", "--verdict", "pass", stdin="照我說的"))
        self.assertRegex(self.make(extra=once_per_provider)[1], r"- 廠商名稱：通過「照我說的」\n  - 決定之前看到的未通過：前台「甲」；後台「別的名字」（evidence/")
        # 裁決未通過以後又測到通過，要重新確認：現在不算未通過，當時看到什麼只剩這裡有
        asked_again = lambda s: (ruling("--game", "G2", "--verdict", "fail")(s), self.times(1, "遊戲動畫#1", target=self.G("G2"))(s))
        self.assertRegex(self.make(extra=asked_again)[1], r"- 遊戲動畫（G2）：未通過「照我說的」\n  - 決定之前看到的未通過：G2：動畫：當掉（evidence/")
        ruled_twice = lambda s: (ruling("--verdict", "pass")(s), self.cli(s, "ruling", "--item", self.ANIM, "--provider", "甲", "--verdict", "no_feature", stdin="沒有動畫"))
        self.assertEqual(self.make(extra=ruled_twice)[1].count("決定之前看到的未通過"), 1)  # 只寫在最新的裁決下面
        # 裁決沒有這個功能、但判定它的 case 未通過：「未通過」那裡只寫 case 的
        game = dict(target=self.G("G1"))
        by_case = lambda s: (self.times(2, "case/2", **game, verdict="fail")(s), self.times(2, "遊戲入口圖#1", **game, **self.CRASH)(s),
                             self.cli(s, "ruling", "--item", "電子/測試內容/遊戲入口圖#1", "--provider", "甲", "--verdict", "no_feature", stdin="沒有這種圖"))
        self.assertRegex(self.make(extra=by_case)[1], r"- 遊戲入口圖：無此功能「沒有這種圖」；判定它的 case 未通過，這一項還是未通過\n  - 決定之前看到的未通過：G1：動畫：當掉（evidence/")
        for name, extra in (("ruled_fail", ruling("--verdict", "fail")), ("one_ruled_fail", ruling("--game", "G2", "--verdict", "fail")), ("another_game", ruling("--game", "G1", "--verdict", "pass"))):
            with self.subTest(name):
                self.assertNotIn("決定之前看到的未通過", self.make(extra=extra)[1])

    def test_a_failure_seen_before_the_plan_left_the_item_out_stays_in_the_report(self):
        """未通過以後，計畫才改成不測這一項：看到過什麼還是要列出來。"""
        def failed(s):
            for game in ("G2", "G4"):
                self.times(2, "遊戲動畫#1", target=self.G(game), **self.CRASH)(s)
            self.times(1, "遊戲動畫#1", target=self.G("G1"))(s)

        for change, line, words in (
            (dict(skip_reason="tester_excluded", skip_quote="動畫不用測"), "- 遊戲動畫：計畫確認時「動畫不用測」", "決定之前看到的未通過"),
            (dict(skip_reason="capability_off", needs=["look", "bet"]), "- 遊戲動畫：這一版還不能測", "之前看到的未通過"),
        ):
            def left_out(s):
                mk_plan(s, entries=edit("遊戲動畫#1", will_test=False, **change))
                approve(self, s, quote="計畫改過", replace=True)

            with self.subTest(change["skip_reason"]):
                lines = self.make(extra=failed, after=left_out)[1].splitlines()
                below = lines[lines.index(line) + 1 :]
                for shown, game in zip(below, ("G2", "G4")):
                    self.assertRegex(shown, rf"^  - {words}：{game}：動畫：當掉（evidence/.+）$")
                self.assertNotIn("看到的未通過", below[2])

    def test_a_replaced_game_that_opens_after_all_is_named(self):
        """換成替補以後才確認打得開：其他項目沒有測這款，要看得到。"""
        def replaced(s):
            self.times(3, "遊戲入口圖#1", target=self.G("G1"), verdict="fail")(s)
            self.cli(s, "substitute", "--provider", "甲", "--from", "G1", "--to", "G6")

        ruled = lambda *args: lambda s: (replaced(s), self.cli(s, "ruling", "--item", "電子/測試內容/遊戲入口圖#1", "--provider", "甲", *args, stdin="照我說的"))
        line = "- 「G1」後來確認打得開，但已經換成「G6」，其他項目沒有測「G1」\n"
        for name, extra, shown in (("this_game", ruled("--game", "G1", "--verdict", "pass"), True), ("whole_item", ruled("--verdict", "pass"), True),
                                   ("not_ruled", replaced, False), ("ruled_fail", ruled("--verdict", "fail"), False)):
            with self.subTest(name):
                self.assertEqual(line in self.make(extra=extra)[1].split("## 這次沒有涵蓋")[1], shown)

    def test_first_time_answers_are_asked_together_at_the_end(self):
        """第一次判定無此功能的放在一起問；其他要決定的事不能混在裡面。"""
        def extra(s):
            add_row(self, s, "廠商名稱#1", **self.NO_FEATURE)
            add_row(self, s, "case/1", **self.CT)

        lines = self.make(extra=extra)[1].split("## 待人工確認\n\n")[1].split("\n\n")[0].splitlines()
        at = lines.index("- 第一次判定無此功能（請一次確認）：")
        self.assertEqual([line.split("　")[0] for line in lines[at + 1 :]], ["  - 廠商名稱"])
        self.assertTrue(any(line.startswith("- case 1 ") for line in lines[:at]))

    def test_an_item_with_its_own_question_is_not_only_sent_to_the_case(self):
        """自己也有要決定的事時，不能只寫「見 case」。"""
        twice = lambda s, item, **over: [add_row(self, s, item, verdict=verdict, **over) for verdict in ("fail", "pass")]

        def ruled_before(s):
            add_row(self, s, "case/1")
            self.cli(s, "ruling", "--item", "電子/測試內容/廠商入口圖#1", "--provider", "甲", "--verdict", "pass", stdin="入口算通過")
            twice(s, "case/1")

        for item, extra, words in (("遊戲入口圖", lambda s: [twice(s, name, target=self.G("G1")) for name in ("遊戲入口圖#1", "case/2")], "先未通過後通過"),
                                   ("廠商入口圖", ruled_before, "先前的裁決：「入口算通過」")):
            with self.subTest(item):
                lines = self.make(extra=extra)[1].split("## 待人工確認\n\n")[1].splitlines()
                at, = [i for i, line in enumerate(lines) if line.startswith(f"- {item}　")]
                self.assertIn(words, "".join(lines[at : at + 2]))

    def test_only_the_review_that_disagrees_is_shown(self):
        def extra(s):
            add_row(self, s, "case/1", observed={"looked_at": "入口", "seen": "第一次"})
            review_all(self, s, seen="複查同意")
            add_row(self, s, "case/1", observed={"looked_at": "入口", "seen": "第二次"})

        part = self.make(extra=extra, review="fail")[1].split("## 待人工確認\n")[1].split("\n## ")[0]
        self.has(part, "執行：通過；入口：第二次", "複查：未通過；看到…")
        for words in ("第一次", "複查同意"):
            self.assertNotIn(words, part)

    def test_a_ruling_that_it_passes_does_not_depend_on_the_question(self):
        """事前確認說有這個功能，只會推翻「無此功能」的裁決。"""
        def extra(s):
            add_row(self, s, "遊戲動畫#1", target=self.G("G1"))
            self.cli(s, "ruling", "--item", self.ANIM, "--provider", "甲", "--verdict", "pass", stdin="動畫算通過")
            add_row(self, s, "是否有大廳#1")

        self.assertNotIn("## 待人工確認", self.make(extra=extra, entries=edit("是否有大廳#1", governs=[self.ANIM]))[1])

    def test_what_the_tester_should_see_before_ruling_on_the_item_again(self):
        def extra(s):
            self.times(2, "遊戲動畫#1", target=self.G("G2"), **self.CRASH)(s)
            add_row(self, s, "遊戲動畫#1", target=self.G("G3"), **self.CT)
            self.cli(s, "ruling", "--item", self.ANIM, "--provider", "甲", "--verdict", "pass", stdin="動畫算通過")
            add_row(self, s, "遊戲動畫#1", target=self.G("G1"))

        text = self.make(extra=extra)[1]
        self.has(text.split("## 待人工確認\n")[1].split("## ")[0], "動畫算通過", "之後的紀錄：通過", "G2：未通過；動畫：當掉（evidence/", "無法測試：G3", "沒測：G4、G5")

    def test_games_that_could_not_be_tested_are_named_while_the_item_is_open(self):
        def extra(s):
            self.times(1, "遊戲動畫#1", target=self.G("G1"), **self.CT)(s)
            self.times(1, "遊戲動畫#1", target=self.G("G4"))(s)
            self.times(1, "遊戲動畫#1", target=self.G("G5"), **self.NO_FEATURE)(s)

        text = self.make(extra=extra)[1]
        self.assertIn("- 待人工確認，另有遊戲沒有結果：遊戲動畫（G1：無法測試）\n", text.split("## 這次沒有涵蓋")[1])
        every = lambda s: [add_row(self, s, "case/2", target=self.G(g), **self.CT) for g in ("G1", "G2", "G3", "G4", "G5")]
        self.assertNotIn("另有遊戲沒有結果", self.make(extra=every)[1])  # 待人工確認那裡已經逐款列出

    def test_its_own_check_hidden_behind_a_passing_case_is_named(self):
        """以前決定過沒有這個功能、這次自己的檢查也沒有，但是 case 通過：算通過，要說出來。"""
        home = temp_dir(self)
        s, _ = std_session(self, home=home)
        key = "示範站|甲|" + next(item["hash"] for item in snap(s)["checklists"]["電子"]["items"] if item["id"] == self.NAME)
        write_json(os.path.join(home, "decisions.json"), {"schema": 1, "no_feature": {key: {"quote": "這間沒有名稱", "at": "2026-12-01 09:30:00"}}})
        both = lambda s: (add_row(self, s, "廠商名稱#1", **self.NO_FEATURE), add_row(self, s, "case/1"))
        text = self.make(dict(home=home), extra=both, entries=edit("廠商名稱#1", derive_from=["case/1"]))[1]
        self.assertIn("- 通過，但這一項自己的檢查是無此功能，以前決定過「這間沒有名稱」（2026-12-01 09:30:00）：廠商名稱\n", text.split("## 這次沒有涵蓋")[1])

    def test_a_rejected_result_shows_what_was_claimed_and_seen(self):
        def extra(s):
            add_row(self, s, "遊戲動畫#1", target=self.G("G1"), verdict="fail", observed={"looked_at": "", "seen": "完全不動"})
            add_row(self, s, "是否有大廳#1", observed={"answer": "也許"})

        head = self.make(extra=extra)[1].split("全檢表")[0]
        self.assertRegex(head, r"完成度：未完成（.*、要重測的紀錄 2 筆）")
        line = next(line for line in head.splitlines() if "遊戲動畫（G1）" in line)
        self.assertRegex(line, "沒有寫看了什麼、看到什麼；填的是未通過；：完全不動（evidence/.+）$")
        self.assertIn("答案不在可選的答案裡；答案：也許（evidence/", head)

    def test_a_result_that_differs_from_the_comparison_is_at_the_top(self):
        same = {"a": {"where": "前台", "text": "甲"}, "b": {"where": "後台", "text": "甲"}}
        head = self.make(extra=self.times(1, "廠商名稱#1", verdict="fail", observed=same, note="兩邊看起來不同"))[1].split("全檢表")[0]
        self.has(head, "AI 填的結果跟程式比對的不同，以程式的為準：\n  - 廠商名稱：AI 填未通過，程式比對是通過；前台「甲」；後台「甲」；備註：兩邊看起來不同")
        self.assertNotIn("以程式的為準", self.make(extra=self.times(1, "廠商名稱#1"))[1])

    def test_what_reopens_a_ruling_is_shown_with_the_ruling(self):
        def lost(s):
            os.remove(os.path.join(s, jsonl(s, "checks.jsonl")[0]["evidence"][0]["path"]))

        def ruled(s):
            add_row(self, s, "case/1", verdict="fail", observed={"looked_at": "入口", "seen": "破圖"})
            self.cli(s, "ruling", "--item", "case/1", "--provider", "甲", "--verdict", "pass", stdin="這張算通過")

        def by_part(s):
            for g in ("G1", "G2"):
                add_row(self, s, "case/2", target=self.G(g))
            for args, words in ((("--verdict", "pass"), "整項算通過"), (("--game", "G2", "--verdict", "fail"), "這款其實沒過")):
                self.cli(s, "ruling", "--item", "case/2", "--provider", "甲", *args, stdin=words)

        def passed_later(s):
            add_row(self, s, "case/1", verdict="fail", observed={"looked_at": "入口", "seen": "破圖"})
            add_row(self, s, "case/1", observed={"looked_at": "入口", "seen": "圖正常"})

        for name, extra, after, needles in (
            ("ruled_rows_changed", ruled, lost, ("case/1", "這張算通過", "破圖", "這筆不算數")),
            ("newer_ruling_on_a_part", by_part, None, ("case/2", "整項算通過", "G2", "未通過", "這款其實沒過", "紀錄：通過；畫面：正常（evidence/")),
            ("lost_evidence_differs", passed_later, lost, ("case/1", "破圖", "這筆不算數", "圖正常")),
        ):
            with self.subTest(name):
                text = self.make(extra=extra, after=after)[1]
                self.has(text.split("## 待人工確認\n")[1].split("測試人員的裁決")[0], *needles)
                self.assertNotIn("G1：未通過", text)

    def test_what_a_reopened_ruling_covered_then_and_now(self):
        def ruled(s):
            add_row(self, s, "遊戲動畫#1", target=self.G("G1"))
            self.cli(s, "ruling", "--item", self.ANIM, "--provider", "甲", "--verdict", "pass", stdin="動畫算通過")
            self.times(3, "遊戲入口圖#1", target=self.G("G1"), verdict="fail")(s)
            self.cli(s, "substitute", "--provider", "甲", "--from", "G1", "--to", "G6")

        decide = lambda text: text.split("## 待人工確認\n")[1].split("測試人員的裁決")[0]
        self.has(decide(self.make(extra=ruled)[1]), self.ANIM, "動畫算通過", "遊戲動畫：裁決時是 G1、G2、G3、G4、G5，現在是 G2、G3、G4、G5、G6")

        def by_case(s):
            add_row(self, s, "case/1")
            self.cli(s, "ruling", "--item", "電子/測試內容/廠商入口圖#1", "--provider", "甲", "--verdict", "pass", stdin="入口算通過")

        def another_case(s):
            mk_plan(s, entries=edit("廠商入口圖#1", derive_from=["case/2"]))
            approve(self, s, quote="換一個 case", replace=True)

        def judged_differently(s):
            mk_plan(s, entries=edit("case/1", expect="別的預期"))
            approve(self, s, quote="改了預期", replace=True)

        text = decide(self.make(extra=by_case, after=another_case)[1])
        self.has(text, "入口算通過", "case 1 遊戲入口／遊戲商入口／電腦版：看甲的遊戲商入口：裁決時算在內，現在不算", "case 2 遊戲入口／遊戲列表／圖與名稱：看 甲 底下每款遊戲：裁決時不算在內，現在要算")
        self.has(decide(self.make(extra=by_case, after=judged_differently)[1]), "入口算通過", "case 1 遊戲入口／遊戲商入口／電腦版：看甲的遊戲商入口：做法或判斷方式改過")

        def first_case_left(s):
            recapture_cases(self, s, cases_rows(CASES[:1]))
            mk_plan(s, entries=edit("廠商入口圖#1", derive_from=["case/1"]))
            approve(self, s, quote="清單少了一項", replace=True)

        def by_two_cases(s):
            self.times(1, "case/2", target=self.G("G1"))(s)
            by_case(s)

        text = decide(self.make(extra=by_two_cases, after=first_case_left, entries=edit("廠商入口圖#1", derive_from=["case/1", "case/2"]))[1])
        self.has(text, "case 2 遊戲入口／遊戲列表／圖與名稱：看 甲 底下每款遊戲：裁決時算在內，現在不算")  # 清單已經沒有這個 case
        text = decide(self.make(extra=by_case, after=first_case_left, entries=edit("廠商入口圖#1", derive_from=["case/1", "case/2"]))[1])
        self.has(text, "  - case/2：裁決時算在內，現在不算")  # 也沒有寫過它的結果，只有編號

    def test_what_failed_is_shown_when_the_item_is_asked_again(self):
        """自己測的部分裁決未通過，之後判定它的 case 多了一筆：再決定一次之前，看得到之前看到什麼。"""
        item = "電子/測試內容/廠商入口圖#1"

        def ruled(s):
            self.times(1, "廠商入口圖#1", **self.CRASH)(s)
            self.times(1, "廠商入口圖#1")(s)
            self.cli(s, "ruling", "--item", item, "--provider", "甲", "--verdict", "fail", stdin="這是別間的圖")
            self.times(1, "case/1")(s)

        text = self.make(extra=ruled, entries=edit("廠商入口圖#1", own_test=True, method={"source": "supplement", "text": "看畫面"}))[1]
        self.assertRegex(text.split("## 待人工確認\n")[1].split("測試人員的裁決")[0],
                         f"{item}：裁決後又有新的紀錄\n  - 先前的裁決：「這是別間的圖」\n  - 之後的紀錄：通過；[^\n]+\n  - 這一項自己測的：未通過；動畫：當掉（evidence/")

    def test_the_review_after_a_ruling_is_shown(self):
        def ruled(s):
            add_row(self, s, "case/1")
            self.cli(s, "ruling", "--item", "case/1", "--provider", "甲", "--verdict", "pass", stdin="這張算通過")
            review_all(self, s, real="fail", seen="圖是空白的", reason="沒有看到入口圖")

        text = self.make(extra=ruled)[1].split("## 待人工確認\n")[1].split("測試人員的裁決")[0]
        self.has(text, "case/1", "這張算通過", "複查：未通過；圖是空白的；沒有看到入口圖")

    def test_everything_said_about_leaving_an_item_out_is_listed(self):
        """說過不測、後來又說要測；或清單改過、那句話不再適用：都要看得到。"""
        def extra(s):
            self.cli(s, "skip", "--item", self.ANIM, stdin="動畫這次不用測")
            self.cli(s, "unskip", "--item", self.ANIM, stdin="動畫還是要測")
            self.cli(s, "skip", "--item", "case/1", stdin="入口這次不用測")

        def another_case(s):
            recapture_cases(self, s, cases_rows([("遊戲入口", "遊戲商入口", "電腦版", "檢查大廳的退出按鈕", "可以回到首頁"), CASES[1]]))
            mk_plan(s)
            approve(self, s, quote="清單改過", replace=True)

        said = lambda text: text.split("請核對原話")[1].split("## ")[0].splitlines()
        lines = said(self.make(extra=extra)[1])
        self.has(next(line for line in lines if "動畫這次不用測" in line), "遊戲動畫", "後來", "動畫還是要測")
        self.assertNotIn("不再適用", next(line for line in lines if "case 1" in line and "廠商入口圖" not in line))
        lines = said(self.make(extra=extra, after=another_case)[1])
        self.assertIn("- case 1 遊戲入口／遊戲商入口／電腦版：看甲的遊戲商入口：測試中不測「入口這次不用測」；清單改過，不再適用", lines)

    def test_a_result_from_before_the_list_changed_keeps_its_own_name(self):
        """同一個編號後來是別的 case：之前看到的未通過不能寫在新的 case 名下。"""
        def another_case(s):
            recapture_cases(self, s, cases_rows([("遊戲入口", "維護", "文字", "看維護中的文字", "顯示維護中"), CASES[1]]))
            mk_plan(s)
            approve(self, s, quote="清單改過", replace=True)

        head = self.make(extra=self.times(2, "case/1", **self.CRASH), after=another_case)[1].split("全檢表")[0]
        self.has(head, "  - case 1 遊戲入口／遊戲商入口／電腦版：看甲的遊戲商入口：清單或計畫改過，這筆不再算數；填的是未通過；動畫：當掉（evidence/")
        self.assertNotIn("看維護中的文字", head)

    def test_results_of_a_provider_that_no_longer_has_the_item_are_named(self):
        """遊戲商的類型改過、或從計畫拿掉以後，之前的結果與裁決不能讓報告停下，也不能就這樣不見。"""
        got = []

        def extra(s):
            got.append(s)
            self.times(1, "case/1")(s)  # 甲的紀錄不算在乙的筆數裡
            self.times(1, "廠商名稱#1", provider="乙")(s)  # 通過的只算筆數
            self.times(2, "case/1", provider="乙", **self.CRASH)(s)
            self.cli(s, "ruling", "--item", "case/1", "--provider", "乙", "--verdict", "pass", stdin="乙的入口算通過")

        both = dict(providers=[("甲", "電子"), ("乙", "電子")])
        gone = "case 1 遊戲入口／遊戲商入口／電腦版：看乙的遊戲商入口"
        refused = "清單或計畫改過，這筆不再算數；填的是未通過；動畫：當掉（evidence/"
        mine = self.make(both, extra=extra, after=lambda s: rewrite(s, lambda t: t["cases"]["sources"].pop("乙"), "lists", "test-list.json"))[1]
        other = read_text(os.path.join(got[0], "summary-乙.md"))
        self.has(other, f"被拒絕的列：\n  - {gone}：{refused}", f"- {gone}：通過「乙的入口算通過」；清單或計畫改過，這個裁決不再適用\n")
        self.assertNotIn(gone, mine)
        mine = self.make(both, extra=extra, after=lambda s: rewrite(s, lambda p: p["providers"].pop(1), "plan.json"))[1]
        self.has(mine, f"- 計畫裡已經沒有的遊戲商，之前的紀錄（以前的報告不再更新）：\n  - 乙：3 筆紀錄\n  - 乙　{gone}：{refused}")
        self.assertEqual(mine.count("  - 乙　"), 2)

        def not_said_by_the_ai(s):  # AI 填通過：一筆由程式比對出不同，一筆由測試人員裁決未通過
            self.times(1, "廠商名稱#1", provider="乙", observed=self.MISMATCH["observed"])(s)
            for provider, words in (("甲", "圖是空白的"), ("乙", "圖是別間的")):
                self.times(1, "case/1", provider=provider)(s)
                self.cli(s, "ruling", "--item", "case/1", "--provider", provider, "--verdict", "fail", stdin=words)

        mine = self.make(both, extra=not_said_by_the_ai, after=lambda s: rewrite(s, lambda p: p["providers"].pop(1), "plan.json"))[1]
        self.has(mine, "  - 乙：2 筆紀錄\n  - 乙　廠商名稱：清單或計畫改過，這筆不再算數；填的是通過；兩處的文字不同；前台「甲」；後台「別的名字」（evidence/", f"  - 乙　{gone}：未通過「圖是別間的」\n")
        self.assertEqual(mine.count("  - 乙　"), 2)

    def test_substitutes_that_no_longer_fit_the_plan_are_named(self):
        def extra(s):
            self.times(3, "遊戲入口圖#1", target=self.G("G1"), verdict="fail")(s)
            self.cli(s, "substitute", "--provider", "甲", "--from", "G1", "--to", "G6")

        def without_g6(s):
            mk_plan(s, providers=lambda ps: [{**ps[0], "games": [game for game in ps[0]["games"] if game["name"] != "G6"]}])
            approve(self, s, quote="G6 下架了", replace=True)

        line = next(line for line in self.make(extra=extra, after=without_g6)[1].splitlines() if "遊戲抽測" in line)
        self.has(line, "計畫改過、不再使用的替補：G1→G6")
        self.assertNotIn("　替補：", line)

    def test_the_same_picture_twice_is_at_the_top(self):
        def extra(s):
            for more in ([], [evidence(s)]):  # 第二次多了一張不同的，不列
                add_row(self, s, "遊戲入口圖#1", target=self.G("G2"), verdict="fail", evidence=[*more, evidence(s, content=PNG + b"same")])

        head = self.make(extra=extra)[1].split("全檢表")[0]
        self.assertRegex(head, r"- 跟之前的觀測內容完全相同的截圖：\n  - 遊戲入口圖（G2）：evidence/[^、\n]+\n")

    def test_signals_seen_in_both_states_are_not_listed(self):
        def extra(s):
            add_row(self, s, "廠商名稱#1")
            add_row(self, s, "廠商名稱#1", **self.MISMATCH)
            add_row(self, s, "case/1")
            review_all(self, s)
            add_row(self, s, "case/2")

        self.assertNotIn("這次只看到一種狀態的訊號", self.make(extra=extra, review="fail")[1])
        by_eye = lambda s: (add_row(self, s, "廠商名稱#1"), self.times(2, "case/1", verdict="fail")(s))  # 看畫面的未通過，不是文字比對的
        self.assertIn("- 這次只看到一種狀態的訊號：文字比對只出現過一致、複查只出現過同意\n", self.make(extra=by_eye)[1])

    def test_failing_and_missing_games_are_named(self):
        def extra(s):
            for seen in ("破圖一", "破圖二"):
                add_row(self, s, "遊戲入口圖#1", target=self.G("G2"), verdict="fail", observed={"looked_at": "入口", "seen": seen})
            for g in ("G1", "G2", "G3"):
                add_row(self, s, "case/2", target=self.G(g))

        text = self.make(extra=extra)[1]
        self.has(text, "全檢表 5 項：未通過 1　沒測 4\n", "test case 3 項：沒測 3\n", "事前確認 0／1\n")
        fail = text.split("## 未通過\n")[1].split("## 沒測\n")[0]
        gap = next(l for l in text.split("## 沒測\n")[1].splitlines() if "case 2" in l)
        self.has(fail, "G2", "破圖二", "evidence/")
        self.assertNotIn("G1", fail)
        self.has(gap, "G4", "G5")
        self.assertNotIn("G3", gap)
        self.has(text, "- 廠商名稱：還沒有紀錄\n", "- 遊戲動畫：還沒有紀錄（G1、G2、G3、G4、G5）\n")

    def test_every_failing_game_shows_its_own_observation(self):
        def extra(s):
            for game, seen in (("G2", "破圖"), ("G4", "是別款的圖")):
                self.times(2, "遊戲入口圖#1", target=self.G(game), verdict="fail", observed={"looked_at": "入口", "seen": seen})(s)

        fail = self.make(extra=extra)[1].split("## 未通過\n")[1].split("## 沒測\n")[0].splitlines()
        self.assertTrue(any("G2：" in l and "破圖" in l and "evidence/" in l for l in fail))
        self.assertTrue(any("G4：" in l and "是別款的圖" in l and "evidence/" in l for l in fail))

    def test_lines_of_an_item_that_fails_in_several_games(self):
        """每款遊戲一行；判定它的 case 也未通過時，最後指出是哪一個。"""
        def extra(s):
            for game in ("G1", "G2"):
                self.times(2, "遊戲入口圖#1", target=self.G(game), **self.CRASH)(s)
            review_all(self, s)

        def with_case(s):
            extra(s)
            self.times(2, "case/2", target=self.G("G4"), verdict="fail")(s)
            review_all(self, s)

        for name, before, more in (("own_check_only", extra, ""), ("with_a_case", with_case, r"  - 見 case 2 [^\n]+\n")):
            with self.subTest(name):
                part = self.make(extra=before)[1].split("## 未通過\n\n")[1]
                self.assertRegex(part, r"\A- 遊戲入口圖（G1、G2）\n  - G1：動畫：當掉（evidence/[^\n]+）\n  - G2：動畫：當掉（evidence/[^\n]+）\n" + more + r"(- case 2|\n)")

    def test_a_whole_item_ruled_as_failed_shows_what_was_seen(self):
        def ruled(s):
            add_row(self, s, "廠商名稱#1")
            self.cli(s, "ruling", "--item", self.NAME, "--provider", "甲", "--verdict", "fail", stdin="名稱少了一個字")

        self.assertRegex(self.make(extra=ruled)[1], r"\n- 廠商名稱：前台「同一個名稱」；後台「同一個名稱」（evidence/[^\n]+）\n")

        def games(s):  # 逐款遊戲測的項目，沒有哪一款自己是未通過
            add_row(self, s, "遊戲動畫#1", target=self.G("G1"), observed={"looked_at": "動畫", "seen": "會動"})
            self.cli(s, "ruling", "--item", self.ANIM, "--provider", "甲", "--verdict", "fail", stdin="動畫都是舊版的")

        self.assertRegex(self.make(extra=games)[1], r"\n- 遊戲動畫：動畫：會動（evidence/[^\n]+）\n")

    def test_questions_behind_a_failure_are_asked_game_by_game(self):
        """整項已經是未通過，還沒決定的遊戲照樣一款一款問；另一個 case 也在等決定時，不能只指向那個 case。"""
        def fail_then_pass(s, suffix, game):
            self.times(1, suffix, target=self.G(game), **self.CRASH)(s)
            self.times(1, suffix, target=self.G(game))(s)

        def one_game_fails(s):
            fail_then_pass(s, "遊戲動畫#1", "G1")
            self.times(2, "遊戲動畫#1", target=self.G("G2"), **self.CRASH)(s)

        def a_case_fails(s):
            self.times(2, "case/1", verdict="fail")(s)
            fail_then_pass(s, "case/2", "G1")
            fail_then_pass(s, "遊戲入口圖#1", "G2")

        def a_case_waits(s):
            fail_then_pass(s, "case/2", "G3")
            fail_then_pass(s, "遊戲入口圖#1", "G1")
            self.times(2, "遊戲入口圖#1", target=self.G("G2"), **self.CRASH)(s)

        two_cases = dict(entries=edit("遊戲入口圖#1", derive_from=["case/1", "case/2"]))
        for name, item, game, extra, plan in (
            ("another_game_fails", "遊戲動畫", "G1", one_game_fails, {}),
            ("a_case_fails", "遊戲入口圖", "G2", a_case_fails, two_cases),
            ("another_game_fails_and_a_case_waits", "遊戲入口圖", "G1", a_case_waits, {}),
        ):
            with self.subTest(name):
                part = self.make(extra=extra, **plan)[1].split("## 待人工確認\n\n")[1].split("\n## ")[0]
                self.assertRegex(part, rf"- {item}　電子/測試內容/{item}#1　{game}：先未通過後通過，這一項算在未通過\n  - 未通過；動畫：當掉（evidence/[^\n]+）\n  - 通過；")
                self.assertEqual(part.count(f"- {item}　"), 1)

    def test_a_ruling_on_the_entrance_is_asked_again_for_the_entrance(self):
        def extra(s):
            add_row(self, s, "case/1")
            self.cli(s, "ruling", "--item", "case/1", "--provider", "甲", "--entrance", "9001/1", "--verdict", "pass", stdin="這個入口算通過")
            self.times(2, "case/1", **self.CRASH)(s)

        part = self.make(entries=edit("case/1", scope="entrance"), extra=extra)[1].split("## 待人工確認\n\n")[1].split("\n## ")[0]
        self.assertRegex(part, r"- case 1 [^\n]+　case/1　9001/1：裁決後又有新的紀錄\n  - 先前的裁決：「這個入口算通過」\n  - 之後的紀錄：未通過；動畫：當掉")

    def test_first_lines_of_an_unapproved_plan_and_of_a_session_with_exclusions(self):
        s, home = std_session(self)
        mk_plan(s)
        self.assertEqual(run("summary.py", "--session", s, env={"CHECKLIST_HOME": home}).returncode, 0)
        head = read_text(os.path.join(s, "summary-甲.md")).splitlines()[:3]
        self.assertIn("計畫還沒確認", "\n".join(head))
        self.assertNotIn("計畫在確認後被改過", "\n".join(head))
        out = edit("遊戲動畫#1", will_test=False, skip_reason="tester_excluded", skip_quote="這次不用")
        self.assertIn("完成度：完成（有同意不測的項目）\n", self.make(LOOK_ONLY, fill=True, entries=out)[1])

    def test_games_line_of_a_new_provider_and_after_a_substitute(self):
        allg = lambda ps: [{**ps[0], "games": [{"name": f"G{i}", "role": "main"} for i in range(1, 9)] + [{"name": "G8", "role": "second_member"}]}]
        self.has(self.make(dict(mode="new_provider"), providers=allg)[1], "全部 8 款")

        def extra(s):
            self.times(3, "遊戲入口圖#1", target=self.G("G1"), verdict="fail")(s)
            self.cli(s, "substitute", "--provider", "甲", "--from", "G1", "--to", "G6")

        self.has(self.make(extra=extra)[1], "遊戲抽測 5／8 款：G1、G2、G3、G4、G5", "替補：G1→G6")

    def test_records_of_one_provider_stay_out_of_the_other_report(self):
        got = []

        def extra(s):
            got.append(s)
            add_row(self, s, "case/1", evidence=[evidence(s, age=45 * 60)])
            add_row(self, s, "廠商名稱#1", observed={"a": {"where": "前台", "text": ""}, "b": {"where": "後台", "text": ""}})
            self.cli(s, "skip", "--item", self.ANIM, "--provider", "甲", stdin="甲的動畫不用測")
            self.cli(s, "ruling", "--item", "case/1", "--provider", "甲", "--verdict", "pass", stdin="甲的入口算通過")

        mine = self.make(dict(providers=[("甲", "電子"), ("乙", "電子")]), extra=extra)[1]
        other = read_text(os.path.join(got[0], "summary-乙.md"))
        for n in ("事後補登", "被拒絕的列", "甲的動畫不用測", "甲的入口算通過"):
            self.assertIn(n, mine)
            self.assertNotIn(n, other)

    def test_what_was_said_about_the_list_of_another_type_stays_out(self):
        got = []

        def extra(s):
            got.append(s)
            self.cli(s, "skip", "--item", "捕魚/測試內容/遊戲動畫#1", stdin="捕魚的動畫不用測")

        mine = self.make(dict(providers=[("甲", "電子"), ("丙", "捕魚")]), extra=extra)[1]
        self.assertNotIn("捕魚的動畫不用測", mine)
        self.assertIn("捕魚的動畫不用測", read_text(os.path.join(got[0], "summary-丙.md")))

    def test_pass_names_the_games_without_the_feature(self):
        def extra(s):
            for g in ("G1", "G2", "G3", "G4"):
                add_row(self, s, "case/2", target=self.G(g))
            add_row(self, s, "case/2", target=self.G("G5"), verdict="no_feature", observed={"searched": [{"place": "遊戲選單", "evidence": 0}]})
            self.cli(s, "ruling", "--item", "case/2", "--provider", "甲", "--game", "G5", "--verdict", "no_feature", stdin="這款沒有")

        self.has(self.make(extra=extra)[1], "通過但有遊戲沒有結果：case 2 遊戲入口／遊戲列表／圖與名稱：看 甲 底下每款遊戲（G5：無此功能）")

    def test_every_game_left_behind_a_failure_is_listed(self):
        nf = dict(verdict="no_feature", observed={"searched": [{"place": "遊戲選單", "evidence": 0}]})

        def extra(s):
            self.times(2, "遊戲動畫#1", target=self.G("G1"), verdict="fail")(s)
            add_row(self, s, "遊戲動畫#1", target=self.G("G2"), **nf)
            add_row(self, s, "遊戲動畫#1", target=self.G("G3"), **self.CT)

        text = self.make(extra=extra, after=self.times(1, "遊戲動畫#1", target=self.G("G4")))[1]
        part = lambda heading: text.split(f"## {heading}")[1].split("## ")[0]
        self.assertIn("未通過但還沒測完 1", text.split("全檢表")[0])
        self.assertIn("- 遊戲動畫：還沒有紀錄（G5），這一項算在未通過\n", part("沒測"))
        self.assertIn("- 遊戲動畫（G4），這一項算在未通過\n", part("待複查"))
        line = next(line for line in part("待人工確認").splitlines() if "遊戲動畫" in line)
        self.has(line, self.ANIM, "G2", "遊戲選單", "，這一項算在未通過")
        self.assertIn("未通過但有遊戲沒有結果：遊戲動畫（G3：無法測試）", part("這次沒有涵蓋"))

    def test_a_failure_seen_once_behind_a_confirmed_one_is_listed(self):
        def extra(s):
            self.times(2, "遊戲動畫#1", target=self.G("G1"), verdict="fail")(s)
            self.times(1, "遊戲動畫#1", target=self.G("G3"), verdict="fail")(s)

        text = self.make(extra=extra)[1]
        self.assertIn("- 遊戲動畫：還沒有紀錄（G2、G4、G5）；未通過只出現一次，還沒重現（G3），這一項算在未通過\n", text.split("## 沒測")[1].split("## ")[0])

    def test_own_part_left_behind_a_failed_case_is_listed(self):
        def extra(s):
            for g in ("G1", "G2", "G3", "G4", "G5"):
                self.times(2, "case/2", target=self.G(g), verdict="fail")(s)

        text = self.make(extra=extra)[1]
        self.assertIn("- 遊戲入口圖：還沒有紀錄（G1、G2、G3、G4、G5），這一項算在未通過\n", text.split("## 沒測")[1].split("## ")[0])

    def test_own_part_that_could_not_be_tested_behind_a_failed_case_is_asked(self):
        """自己的檢查無法測試、case 未通過：算在未通過，但無法測試的部分還是要問。"""
        games = ("G1", "G2", "G3", "G4", "G5")

        def extra(s):
            self.times(2, "case/1", verdict="fail")(s)
            self.times(1, "廠商入口圖#1", observed={"looked_at": "入口", "seen": "一直轉圈"}, **self.CT)(s)
            for game in games:
                self.times(2, "case/2", target=self.G(game), verdict="fail")(s)
                self.times(1, "遊戲入口圖#1", target=self.G(game), **self.CT)(s)

        text = self.make(extra=extra, entries=edit("廠商入口圖#1", own_test=True, method={"source": "supplement", "text": "看畫面"}))[1]
        self.assertIn("- 廠商入口圖：見 case 1 ", text.split("## 未通過")[1].split("## ")[0])
        asked = text.split("## 待人工確認")[1].split("## ")[0]
        self.has(asked, "- 廠商入口圖　電子/測試內容/廠商入口圖#1：無法測試，待確認，這一項算在未通過\n  - 環境不通；入口：一直轉圈（evidence/",
                 "- 遊戲入口圖　電子/測試內容/遊戲入口圖#1：每款遊戲都無法測試，這一項算在未通過\n  - G1：環境不通；")
        self.assertEqual(asked.count("- 遊戲入口圖"), 1)

    def test_a_ruling_without_a_result_says_why_the_item_still_fails(self):
        """測試人員確認無法測試、沒有這個功能，但判定它的 case 未通過：整項還是未通過，裁決那一行說明原因。"""
        first, games = "電子/測試內容/廠商入口圖#1", "電子/測試內容/遊戲入口圖#1"
        rulings = (("case/1", "fail", "入口是破的"), (first, "cannot_test", "沒辦法測"), (games, "cannot_test", "測不到"), (games, "no_feature", "這個沒有"),
                   (self.NAME, "cannot_test", "名稱沒辦法測"), (self.ANIM, "fail", "動畫是舊的"))

        def ruled(s):
            self.times(1, "case/1", verdict="fail")(s)
            self.times(2, "case/2", target=self.G("G1"), verdict="fail")(s)
            for suffix in ("廠商入口圖#1", "廠商名稱#1"):
                self.times(1, suffix, **self.CT)(s)
            for suffix in ("遊戲入口圖#1", "遊戲動畫#1"):
                self.times(1, suffix, target=self.G("G1"), **self.CT)(s)
            for item, verdict, words in rulings:
                self.cli(s, "ruling", "--item", item, "--provider", "甲", "--verdict", verdict, stdin=words)

        text = self.make(extra=ruled, entries=edit("廠商入口圖#1", own_test=True, method={"source": "supplement", "text": "看畫面"}))[1]
        failed = text.split("## 未通過")[1].split("## ")[0]
        self.assertRegex(failed, r"- 廠商入口圖：見 case 1 [^（\n]+\n- 遊戲入口圖：見 case 2 [^（\n]+\n")  # 無法測試的那一筆不是未通過的原因
        still = "；判定它的 case 未通過，這一項還是未通過\n"
        self.has(text, "- 廠商入口圖：無法測試「沒辦法測」" + still, "- 遊戲入口圖：無此功能「這個沒有」" + still, "- 廠商名稱：無法測試（環境不通），測試人員裁決\n")
        self.assertEqual(text.count(still), 2)  # 被後來的裁決取代的、本來就裁決未通過的、沒有未通過的 case 的，都不用說

    def test_only_its_own_failure_is_shown_as_the_cause(self):
        """因為 case 而未通過的項目：自己的紀錄（通過的，或裁決過的未通過）不是原因。"""
        def extra(s):
            self.times(1, "遊戲入口圖#1", target=self.G("G1"), **self.CRASH)(s)
            for game in ("G1", "G2", "G3", "G4", "G5"):
                self.times(1, "遊戲入口圖#1", target=self.G(game))(s)
            self.cli(s, "ruling", "--item", "電子/測試內容/遊戲入口圖#1", "--provider", "甲", "--game", "G1", "--verdict", "pass", stdin="是我網路斷了")
            self.times(1, "case/2", target=self.G("G3"), verdict="fail")(s)
            self.cli(s, "ruling", "--item", "case/2", "--provider", "甲", "--game", "G3", "--verdict", "fail", stdin="圖是壞的")

        part = self.make(extra=extra)[1].split("## 未通過\n\n")[1].split("\n\n")[0].splitlines()
        self.assertEqual(part[0], "- 遊戲入口圖：見 case 2 遊戲入口／遊戲列表／圖與名稱：看 甲 底下每款遊戲")

    def test_games_not_looked_at_before_a_ruling_on_the_item_are_listed(self):
        def extra(s):
            add_row(self, s, "遊戲動畫#1", target=self.G("G1"))
            self.cli(s, "ruling", "--item", self.ANIM, "--provider", "甲", "--verdict", "no_feature", stdin="都沒有動畫")

        text = self.make(extra=extra)[1]
        self.has(text, "無此功能但有遊戲沒有結果：遊戲動畫（G2：沒測、G3：沒測、G4：沒測、G5：沒測）", "- 遊戲動畫：無此功能，測試人員裁決\n")
        self.assertNotIn("未通過但還沒測完", text)

    def test_voided_line_is_listed_with_its_quote(self):
        def cut(s):
            append_text(os.path.join(s, "checks.jsonl"), '{"type":"row","seq":')
            self.cli(s, "void-line", "--line", "2", stdin="當機留下的，作廢")

        text = self.make(extra=self.times(1, "case/1"), after=cut)[1]
        self.assertNotIn("紀錄損壞", text)
        self.assertIn("當機留下的，作廢", text.split("請核對原話")[1])

    def test_late_rejected_and_damaged_records_are_at_the_top(self):
        def extra(s):
            add_row(self, s, "case/1", evidence=[evidence(s, age=45 * 60)])
            add_row(self, s, "廠商名稱#1", observed={"a": {"where": "前台", "text": ""}, "b": {"where": "後台", "text": ""}})
            add_row(self, s, "是否有大廳#1")

        def cut(s):
            append_text(os.path.join(s, "checks.jsonl"), '{"type":"row","seq":')

        self.has(
            self.make(extra=extra, after=cut)[1].split("全檢表")[0],
            "事後補登：",
            "case 1 遊戲入口／遊戲商入口／電腦版：看甲的遊戲商入口",
            "被拒絕的列：",
            "廠商名稱",
            "紀錄損壞 1 行（checks.jsonl 第 4 行）",
        )

    def test_a_late_row_shows_when_the_picture_was_taken_and_when_it_was_written(self):
        got = []

        def extra(s):
            got.append(s)
            add_row(self, s, "case/1", evidence=[evidence(s, age=45 * 60)])

        text, (row,) = self.make(extra=extra)[1], jsonl(got[0], "checks.jsonl")
        self.assertIn(f"  - case 1 遊戲入口／遊戲商入口／電腦版：看甲的遊戲商入口：證據 {row['evidence'][0]['mtime']}，寫入 {row['ts']}\n", text)

    def test_the_report_says_when_it_was_made(self):
        got = []
        text = self.make(extra=got.append)[1]
        self.assertIn(f"\n- 報告產生時間：{load(got[0], 'status.json')['generated_at']}\n", text.split("全檢表")[0])

    @unittest.skipUnless(os.name == "nt", "只有 Windows 不能換掉別的程式開著的檔案")
    def test_nothing_changes_while_another_program_holds_one_report_open(self):
        got = []
        self.make(dict(providers=[("甲", "電子"), ("乙", "電子")]), extra=got.append)
        files = [os.path.join(got[0], name) for name in ("summary-甲.md", "summary-乙.md", "status.json")]
        before = [read_bytes(path) for path in files]
        add_row(self, got[0], "case/1")
        with open(files[1], "rb"):
            r = run("summary.py", "--session", got[0])
        self.assertEqual(r.returncode, 2)
        self.has(r.stderr, "寫不進", "summary-乙.md", "被別的程式開著就先關掉")
        self.assertEqual([read_bytes(path) for path in files], before)
        self.assertEqual([name for name in os.listdir(got[0]) if name.startswith(".tmp-")], [])
        self.assertEqual(run("summary.py", "--session", got[0]).returncode, 0)
        self.assertNotIn(before[0], [read_bytes(path) for path in files])

    def test_same_failure_in_every_game_is_marked(self):
        every = lambda s: [
            add_row(self, s, "遊戲入口圖#1", target=self.G(g), verdict="fail") for g in ("G1", "G2", "G3", "G4", "G5") for _ in range(2)
        ]
        self.assertIn("未排除環境問題", self.make(extra=every)[1])
        self.assertNotIn("未排除環境問題", self.make(extra=self.times(2, "遊戲入口圖#1", target=self.G("G1"), verdict="fail"))[1])
        by_case = self.make(entries=edit("廠商入口圖#1", scope="game"), extra=self.times(2, "case/1", verdict="fail"))[1]
        self.assertNotIn("未排除環境問題", by_case)  # 只由 case 判定的項目沒有自己的遊戲

    def test_pass_that_hides_an_untestable_game(self):
        def extra(s):
            for g in ("G1", "G2", "G3", "G4"):
                add_row(self, s, "case/2", target=self.G(g))
            add_row(self, s, "case/2", target=self.G("G5"), **self.CT)

        self.has(self.make(extra=extra)[1], "通過但有遊戲沒有結果：case 2 遊戲入口／遊戲列表／圖與名稱：看 甲 底下每款遊戲（G5：無法測試）")

    def test_result_set_by_a_ruling_or_by_a_case_is_explained(self):
        def extra(s):
            add_row(self, s, "case/1", observed={"looked_at": "入口", "seen": "舊版的圖"})
            self.cli(s, "ruling", "--item", "case/1", "--provider", "甲", "--verdict", "fail", stdin="這是舊圖，算未通過")

        lines = self.make(extra=extra)[1].split("## 未通過\n")[1].split("## 沒測\n")[0].splitlines()
        self.assertTrue(any("case 1" in l and "舊版的圖" in l for l in lines))
        self.assertTrue(any("廠商入口圖" in l and "見 case 1" in l for l in lines))

    def test_other_entrances(self):
        text = self.make(
            entries=edit("case/1", scope="entrance"), extra=self.times(2, "case/1", target={"game": None, "entrance": "8002/1"}, verdict="fail")
        )[1]
        self.has(text.split("不影響結果")[1], "8002/1", "case 1 遊戲入口／遊戲商入口／電腦版：看甲的遊戲商入口", "未通過", "正常", "evidence/")

    def test_entrances_nobody_looked_at_are_named(self):
        there = {"game": None, "entrance": "8002/1"}

        def both(entries):
            return edit("case/1", scope="entrance")(edit("廠商名稱#1", scope="entrance")(entries))

        gaps = lambda **kw: [line for line in self.make(**kw)[1].split("## 這次沒有涵蓋")[1].splitlines() if "8002/1" in line]
        self.assertEqual(gaps(), ["- 其他入口 8002/1（開啟）沒有看"])  # 計畫沒有逐個入口的項目
        self.assertEqual(gaps(entries=both, fill=True), ["- 其他入口 8002/1（開啟）沒有看"])
        one = self.times(1, "case/1", target=there)
        self.assertEqual(gaps(entries=both, extra=one), ["- 其他入口 8002/1（開啟）沒有看的項目：廠商名稱"])
        self.assertEqual(gaps(entries=both, extra=lambda s: (one(s), self.times(1, "廠商名稱#1", target=there)(s))), [])
        self.assertEqual(gaps(entries=both, extra=lambda s: (one(s), self.cli(s, "skip", "--item", self.NAME, stdin="名稱不用看"))), [])

    def test_rows_left_out_of_the_lists_are_named(self):
        gaps = lambda text: text.split("## 這次沒有涵蓋")[1]
        own_tab = dict(book=({"name": "電子", "gid": "11"},), columns=["甲"], nums=[*range(1, 9), *range(11, 20)])
        self.assertIn("- 隱藏的列（不算項目）：全檢表 第 9、10 列\n", gaps(self.make(own_tab)[1]))
        self.assertNotIn("隱藏的列", gaps(self.make()[1]))

        s, home = std_session(self, providers=[("甲", "電子"), ("丙", "捕魚")])
        for entry in load(s, "lists", "tabs.json")["to_capture"]:
            rows = {"checklist-捕魚": checklist_rows(ITEMS, providers=(("丙", "PC"),)), "cases-甲": cases_rows(CASES)}.get(entry["key"])
            if rows:
                put_csv(self, os.path.join(s, "lists", "raw"), entry["key"], rows, entry["book_id"], entry["gid"])
        self.assertEqual(call("build_snapshot.py", "--session", s).returncode, 0)
        mk_plan(s)
        self.assertEqual(run("summary.py", "--session", s, env={"CHECKLIST_HOME": home}).returncode, 0)
        first, third = (gaps(read_text(os.path.join(s, f"summary-{name}.md"))) for name in ("甲", "丙"))
        self.assertIn("- test case：由 csv 讀入，看不出隱藏的列", first)
        self.assertNotIn("全檢表：由 csv 讀入", first)  # 那是另一種類型的
        self.assertIn("- 全檢表：由 csv 讀入，看不出隱藏的列", third)

    def test_numbers_and_the_missing_cases_are_exact(self):
        got = []
        self.make(dict(providers=[("甲", "電子"), ("丙", "捕魚")]), extra=got.append)
        first, third = (read_text(os.path.join(got[0], f"summary-{name}.md")).splitlines() for name in ("甲", "丙"))
        self.assertEqual([line for line in first if re.match("- (只由|補測|沒有 test case)", line)], ["- 只由 AI 看畫面判定：5 項", "- 補測做法：3 項"])
        self.assertEqual([line for line in third if re.match("- (只由|補測|沒有 test case)", line)],
                         ["- 只由 AI 看畫面判定：3 項", "- 補測做法：4 項", "- 沒有 test case，只測了全檢表"])
        skipped = self.make(extra=lambda s: self.cli(s, "skip", "--item", self.ANIM, stdin="動畫不用測"))[1]
        self.has(skipped, "- 只由 AI 看畫面判定：4 項\n", "- 補測做法：2 項\n")

    NO_FEATURE = dict(verdict="no_feature", observed={"searched": [{"place": "遊戲選單", "evidence": 0}]})

    def test_items_without_the_feature_are_named_with_who_decided(self):
        part = lambda text: text.split("## 無此功能與無法測試\n\n")[1].split("\n\n")[0].splitlines()

        def ruled(s):
            add_row(self, s, "廠商名稱#1", **self.NO_FEATURE)
            self.cli(s, "ruling", "--item", self.NAME, "--provider", "甲", "--verdict", "no_feature", stdin="整間沒有")

        self.assertEqual(part(self.make(extra=ruled)[1]), ["- 廠商名稱：無此功能，測試人員裁決"])

        def every_game(s):
            for game in ("G1", "G2", "G3", "G4", "G5"):
                add_row(self, s, "遊戲動畫#1", target=self.G(game), **self.NO_FEATURE)
                self.cli(s, "ruling", "--item", self.ANIM, "--provider", "甲", "--game", game, "--verdict", "no_feature", stdin="這款沒有")

        text = self.make(extra=every_game)[1]
        self.assertEqual(part(text), ["- 遊戲動畫：無此功能，測試人員裁決"])
        self.assertNotIn("有遊戲沒有結果", text)  # 整項就是無此功能，不用再逐款列一次

        home = temp_dir(self)
        earlier = {"schema": 1, "no_feature": {}}
        s, _ = std_session(self, home=home)
        key = "示範站|甲|" + next(item["hash"] for item in snap(s)["checklists"]["電子"]["items"] if item["id"] == self.NAME)
        earlier["no_feature"][key] = {"quote": "這間沒有名稱", "at": "2026-12-01 09:30:00"}
        write_json(os.path.join(home, "decisions.json"), earlier)
        text = self.make(dict(home=home), extra=self.times(1, "廠商名稱#1", **self.NO_FEATURE))[1]
        self.assertEqual(part(text), ["- 廠商名稱：無此功能，以前決定過「這間沒有名稱」（2026-12-01 09:30:00）"])

    def test_items_that_could_not_be_tested_are_named_with_the_reason(self):
        def extra(s):
            add_row(self, s, "case/1", **self.CT)
            self.cli(s, "ruling", "--item", "case/1", "--provider", "甲", "--verdict", "cannot_test", stdin="這次就不測了")

        text = self.make(extra=extra)[1]
        self.assertEqual(
            text.split("## 無此功能與無法測試\n\n")[1].split("\n\n")[0].splitlines(),
            ["- 廠商入口圖：無法測試，見 case 1 遊戲入口／遊戲商入口／電腦版：看甲的遊戲商入口", "- case 1 遊戲入口／遊戲商入口／電腦版：看甲的遊戲商入口：無法測試（環境不通），測試人員裁決"])
        self.assertNotIn("無此功能與無法測試", self.make()[1])

    def test_failure_on_a_replaced_game_is_still_reported(self):
        def extra(s):
            self.times(2, "遊戲動畫#1", target=self.G("G1"), verdict="fail", observed={"looked_at": "動畫", "seen": "畫面卡住"})(s)
            self.times(3, "遊戲入口圖#1", target=self.G("G1"), verdict="fail")(s)
            self.cli(s, "substitute", "--provider", "甲", "--from", "G1", "--to", "G6")

        text = self.make(extra=extra)[1]
        self.has(text.split("不影響結果")[1].split("這次沒有涵蓋")[0], "G1", "遊戲動畫", "未通過", "畫面卡住")

    def test_quotes_and_exclusions_are_listed(self):
        def extra(s):
            self.times(2, "廠商名稱#1", **self.MISMATCH)(s)
            self.cli(s, "ruling", "--item", self.NAME, "--provider", "甲", "--verdict", "pass", stdin="後台名稱本來就不同，算通過")
            self.cli(s, "skip", "--item", "case/2", stdin="列表這次不用測")

        out = edit("遊戲動畫#1", will_test=False, skip_reason="tester_excluded", skip_quote="動畫這次不用測")
        self.has(
            self.make(entries=out, extra=extra)[1].split("請核對原話")[1],
            "可以",
            "後台名稱本來就不同，算通過",
            "遊戲動畫",
            "計畫確認時",
            "動畫這次不用測",
            "case 2",
            "測試中",
            "列表這次不用測",
        )

    def test_ruling_from_before_a_changed_plan_is_still_shown(self):
        def extra(s):
            add_row(self, s, "case/1", verdict="fail")
            self.cli(s, "ruling", "--item", "case/1", "--provider", "甲", "--verdict", "pass", stdin="這張算通過")

        def again(s):
            mk_plan(s, entries=edit("case/1", scope="game"))
            approve(self, s, quote="改成逐款", replace=True)

        self.has(self.make(extra=extra, after=again)[1].split("請核對原話")[1], "改成逐款",
                 "- case 1 遊戲入口／遊戲商入口／電腦版：看甲的遊戲商入口：通過「這張算通過」；清單或計畫改過，這個裁決不再適用\n")

    def test_ruling_on_one_game_that_no_longer_applies_keeps_the_game_and_the_result(self):
        def extra(s):
            add_row(self, s, "遊戲動畫#1", target=self.G("G2"))
            self.cli(s, "ruling", "--item", self.ANIM, "--provider", "甲", "--game", "G2", "--verdict", "fail", stdin="我看是卡住的")

        def again(s):
            mk_plan(s, entries=edit("遊戲動畫#1", expect="動畫順暢"))
            approve(self, s, quote="預期改了", replace=True)

        self.assertIn("- 遊戲動畫（G2）：未通過「我看是卡住的」；清單或計畫改過，這個裁決不再適用\n", self.make(extra=extra, after=again)[1])

    def test_plan_changed_after_the_approval_is_said_first(self):
        _, text = self.make(LOOK_ONLY, fill=True, after=lambda s: rewrite(s, lambda p: p["entries"][0].update(expect="改了"), "plan.json"))
        self.assertIn("計畫在確認後被改過", "\n".join(text.splitlines()[:3]))
        self.assertIn("完成度：未完成", text)

    def test_moved_folder_is_not_called_a_changed_plan(self):
        got = []
        self.make(LOOK_ONLY, fill=True, after=got.append)
        d = got[0] + "-copy"
        shutil.copytree(got[0], d)
        self.addCleanup(shutil.rmtree, d, True)
        self.assertEqual(run("summary.py", "--session", d).returncode, 0)
        head = "\n".join(read_text(os.path.join(d, "summary-甲.md")).splitlines()[:3])
        self.assertIn("資料夾在確認後被搬動或複製過", head)
        self.assertNotIn("計畫在確認後被改過", head)


if __name__ == "__main__":
    unittest.main()
