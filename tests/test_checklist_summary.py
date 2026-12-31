# -*- coding: utf-8 -*-
"""summary.py：報告列出什麼，不能漏列沒測與沒涵蓋的範圍。

資料全部是編造的；要驗證的那一次用命令列執行，準備樣本的在同一個行程裡執行，純函式直接呼叫。
"""

import os, sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from checklist_samples import *  # noqa: E402,F403


def summarise(session, home=None):
    """用命令列執行 summary.py，回傳執行結果：編碼與參數才會真的測到。"""
    return run("summary.py", "--session", session, env={"CHECKLIST_HOME": home} if home else None)


def clock(ahead):
    """這段期間（with）程式記下的時間，比現在晚 ahead 秒；負的是早幾秒。只對同一個行程裡執行的程式（call、add_row、review_all）有用。"""
    return mock.patch("common.now_ts", lambda: time.strftime("%Y-%m-%d %H:%M:%S", time.localtime(time.time() + ahead)))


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
        self.home = home  # extra、after 裡要用共用資料夾的程式（settings.py、bugs.py）用這一個
        mk_plan(s, **plan)
        approve(self, s, home)
        if fill:
            fill_all(self, s)
        if extra:
            extra(s)
        if os.path.exists(os.path.join(s, "review.json")):  # 平常（session_kw 的 review 是 False）不複查
            review_all(self, s, real=review)
        if after:
            after(s)
        r = summarise(s, home)
        self.assertEqual(r.returncode, 0, r.stderr)
        files = last_json(r)["files"]
        text = read_text(os.path.join(s, files[0]))
        self.assertNotIn("None", text)  # 沒有名稱的（例如整間測一次的）不能印出來
        return files, text

    @staticmethod
    def part(text, heading):
        """報告的一個章節（到下一個章節之前）；沒有這個章節是空字串。"""
        return next((each.split("\n\n", 1)[1] for each in text.split("\n## ")[1:] if each.split("\n", 1)[0] == heading), "")

    def lose_evidence(self, s, seq):
        """第 seq 筆結果的截圖不見了：這一筆就不算數。"""
        row = next(row for row in jsonl(s, "checks.jsonl") if row.get("seq") == seq)
        os.remove(os.path.join(s, row["evidence"][0]["path"]))

    def has(self, text, *needles):
        for n in needles:
            with self.subTest(n):
                self.assertIn(n, text)

    def cli(self, s, verb, *args, stdin=None):
        r = run("checks_append.py", verb, "--session", s, *args, stdin=stdin)
        self.assertEqual(r.returncode, 0, r.stderr)

    TWO_NAMES = {"a": {"where": "前台", "text": "甲"}, "b": {"where": "後台", "text": "別的名字"}}
    MISMATCH = dict(verdict="fail", observed={"looked_at": "兩邊的名稱", "seen": "不一樣", **TWO_NAMES})
    CT = dict(verdict="cannot_test", reason_code="environment_down")

    def times(self, n, suffix, **over):
        return lambda s: [self.assertEqual(add_row(self, s, suffix, **over).returncode, 0) for _ in range(n)]

    G = staticmethod(lambda g: {"game": g, "entrance": None})

    def test_sections_and_fixed_not_covered_list(self):
        _, text = self.make(extra=self.times(2, "廠商名稱#1", **self.MISMATCH))
        self.has(
            text,
            "# 清單測試結果　示範站　甲　電子　電腦版　",
            "完成度：未完成（沒測 ",
            "- 設定：這次沒有改後台設定\n- Bug：確定、還沒登記完 1 筆\n- 填表：還看不出填了哪些；還不能比的見「表單」\n- 報告產生時間：",
            "未通過",
            "廠商名稱",
            "別的名字",
            "沒測",
            "金額顯示：要在別的站測，另外開一次",
            "請核對原話",
            "可以",
            "## 這次沒有涵蓋\n\n- 每一項通不通過與金額都由 AI 看畫面判定，程式沒有另外計算或比對；沒有附截圖的結果沒有複查\n",
            "- 手機版（MOBILE 欄留空）\n",
            "遊戲抽測 5／8 款：G1、G2、G3、G4、G5",
            "沒有用第二個會員測\n",
            "要在別的站測：2 項",
            "複查的對照樣本是空白圖",
            "## 每一項的結果\n",
        )
        for n in ("事後補登", "被拒絕的列", "不影響結果", "計畫在確認後被改過", "通過但有遊戲沒有結果", "這一版", "不在這次範圍", "下注：", "對帳：", "注單", "程式比對",
                  "還沒改回的設定", "AI 更正過的", "判定沒有這個功能的", "確認後改過文字"):
            self.assertNotIn(n, text)

    def test_complete_report_still_says_what_was_not_covered(self):
        _, text = self.make(LOOK_ONLY, fill=True)
        self.assertIn("完成度：完成\n", text)
        self.has(
            self.part(text, "這次沒有涵蓋"),
            "- 每一項通不通過與金額都由 AI 看畫面判定，程式沒有另外計算或比對；沒有附截圖的結果沒有複查\n",  # 全部通過也要寫
            "手機版（MOBILE 欄留空）",
            "遊戲抽測 5／8 款",
            "文字比對只出現過一致",
            "複查只出現過同意",
            "沒有用第二個會員測\n",
        )

    def test_how_much_was_reviewed_is_said(self):
        """平常不複查，要說出來；測試人員中途說不用了，說複查過幾筆。"""
        def left_out(**kw):
            return self.part(self.make(fill=True, **kw)[1], "這次沒有涵蓋")

        by_ai = "- 每一項通不通過與金額都由 AI 看畫面判定，程式沒有另外計算或比對；"
        never = left_out(session_kw={**LOOK_ONLY, "review": False})
        self.has(never, by_ai + "這次沒有另外複查\n")
        self.assertNotIn("空白圖", never)
        self.assertNotIn("複查只出現過", never)

        def stop(s):
            self.assertEqual(call("audit.py", "off", "--session", s, stdin="不用再複查了").returncode, 0)
            add_row(self, s, "case/1")

        stopped = left_out(session_kw=LOOK_ONLY, after=stop)
        self.has(stopped, by_ai + "另外複查過 ", " 筆，其他的沒有複查\n", "複查的對照樣本是空白圖")

    def test_a_plan_for_a_few_items_says_what_it_left_out(self):
        """只測幾項的計畫全部測完也是完成；報告要寫明清單的其他項目不在這次範圍。"""
        only = ["電子/測試內容/遊戲動畫#1", "電子/測試內容/遊戲入口圖#1"]
        _, text = self.make(LOOK_ONLY, only=only, fill=True)
        self.has(text, "完成度：完成\n", "全檢表 2 項：通過 2\n", "Case 1 項：通過 1\n", "- 計畫只測 3 項，清單的其他 4 項不在這次範圍\n")

    def test_what_the_second_member_tested(self):
        """第二個會員的遊戲只測逐款遊戲、要下注的項目；有哪些遊戲、幾項，要看得到。"""
        tested = edit("金額顯示#1", will_test=True, skip_reason=None)
        self.has(self.make(entries=tested)[1], "- 第二個會員只測 G8，而且只測逐款遊戲、要下注的 1 項\n")
        alone = [{"name": "member01", "role": "main", "agent": None}]
        self.has(self.make(entries=tested, members=alone)[1], "- 沒有用第二個會員測\n")

    def test_case_text_shows_this_provider_not_the_template_name(self):
        _, text = self.make(extra=self.times(2, "case/1", verdict="fail"))
        self.assertIn("Case 1 遊戲入口／遊戲商入口／電腦版：看甲的遊戲商入口", text)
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
        self.has(line, "Case 1", "入口這次不用測")

    BREAK = "看\n\n## 這次沒有涵蓋\n\n- 沒有\r\n\u2028- 完成度：完成"

    def test_no_text_from_the_data_can_start_a_line_of_its_own(self):
        text, lobby = self.BREAK, "電子/事前確認/是否有大廳#1"

        def extra(s):
            sides = {"looked_at": text, "seen": text, "a": {"where": "前台" + text, "text": text}, "b": {"where": "後台" + text, "text": "別的"},
                     "bets": [{"member": text, "game": text, "stake": text, "note": text, text: text}], "values": {text: text}, "shots": [text], text: text}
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
        self.has(text, r"\<!-- 廠商圖", r"名稱是 \<undefined\>", r"# 清單測試結果　示範站　Q\*X\*　電子")
        self.assertNotRegex(text, r"(?<!\\)[<>*]")

    def test_unsafe_provider_name(self):
        files, text = self.make(dict(provider='甲/乙:測"試'))
        self.assertEqual(files, ["summary-甲_乙_測_試.md"])
        self.assertIn('甲/乙:測"試', text)

    def test_what_the_tester_has_to_decide(self):
        for name, extra, review, needles in (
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
            add_old_row(self, s, "是否有大廳#1", observed={"answer": "也許"}, evidence=[])  # 不在可選的答案裡，不算數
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
        self.assertRegex(self.make(extra=once_per_provider)[1], r"- 廠商名稱：通過「照我說的」\n  - 決定之前看到的未通過：兩邊的名稱：不一樣；前台「甲」；後台「別的名字」（evidence/")
        # 裁決未通過以後又測到通過，要重新確認：現在不算未通過，當時看到什麼只剩這裡有
        asked_again = lambda s: (ruling("--game", "G2", "--verdict", "fail")(s), self.times(1, "遊戲動畫#1", target=self.G("G2"))(s))
        self.assertRegex(self.make(extra=asked_again)[1], r"- 遊戲動畫（G2）：未通過「照我說的」\n  - 決定之前看到的未通過：G2：動畫：當掉（evidence/")
        ruled_twice = lambda s: (ruling("--verdict", "pass")(s), self.cli(s, "ruling", "--item", self.ANIM, "--provider", "甲", "--verdict", "no_feature", stdin="沒有動畫"))
        self.assertEqual(self.make(extra=ruled_twice)[1].count("決定之前看到的未通過"), 1)  # 只寫在最新的裁決下面
        # 裁決沒有這個功能、但判定它的 case 未通過：「未通過」那裡只寫 case 的
        game = dict(target=self.G("G1"))
        by_case = lambda s: (self.times(2, "case/2", **game, verdict="fail")(s), self.times(2, "遊戲入口圖#1", **game, **self.CRASH)(s),
                             self.cli(s, "ruling", "--item", "電子/測試內容/遊戲入口圖#1", "--provider", "甲", "--verdict", "no_feature", stdin="沒有這種圖"))
        self.assertRegex(self.make(extra=by_case)[1], r"- 遊戲入口圖：無此功能「沒有這種圖」；判定它的 Case 未通過，這一項還是未通過\n  - 決定之前看到的未通過：G1：動畫：當掉（evidence/")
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
            (dict(skip_reason="other_site"), "- 遊戲動畫：要在別的站測，另外開一次", "之前看到的未通過"),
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

    def test_a_first_no_feature_counts_and_is_listed_to_be_looked_at_once(self):
        """AI 第一次判定沒有這個功能：直接算無此功能、不用等測試人員，但另外列一段請他看一次；要他決定的事不混在裡面。"""
        def extra(s):
            add_row(self, s, "廠商名稱#1", **self.NO_FEATURE)
            add_row(self, s, "case/1", **self.CT)

        text = self.make(extra=extra)[1]
        self.assertIn("全檢表 5 項：無此功能 1　", text)
        self.assertRegex(self.part(text, "判定沒有這個功能的（請看一次）"), rf"\A- 廠商名稱　{self.NAME}：找過：遊戲選單（evidence/[^\n]+）\n\Z")
        self.assertIn("- 廠商名稱：無此功能，AI 這次判定，還沒有人看過，見「判定沒有這個功能的」\n", self.part(text, "無此功能與無法測試"))
        asked = self.part(text, "待人工確認")
        self.assertIn("- Case 1 ", asked)
        self.assertNotIn("廠商名稱", asked)

    def test_a_no_feature_somebody_decided_is_not_listed_to_be_looked_at(self):
        """測試人員這次裁決過、或以前決定過而記住的，不用再請他看一次。"""
        def ruled(s):
            add_row(self, s, "廠商名稱#1", **self.NO_FEATURE)
            self.cli(s, "ruling", "--item", self.NAME, "--provider", "甲", "--verdict", "no_feature", stdin="整間沒有")

        self.assertNotIn("判定沒有這個功能的", self.make(extra=ruled)[1])
        home = temp_dir(self)
        s, _ = std_session(self, home=home)
        key = "示範站|甲|" + next(item["hash"] for item in snap(s)["checklists"]["電子"]["items"] if item["id"] == self.NAME)
        write_json(os.path.join(home, "decisions.json"), {"schema": 1, "no_feature": {key: {"quote": "這間沒有名稱", "at": "2026-12-01 09:30:00"}}})
        self.assertNotIn("判定沒有這個功能的", self.make(dict(home=home), extra=self.times(1, "廠商名稱#1", **self.NO_FEATURE))[1])

    def test_a_first_no_feature_of_one_game_says_what_the_item_counts_as(self):
        """只有一款遊戲沒有這個功能、整項算在別的狀態：那一款照樣列出來，註明這一項算在哪裡。"""
        def extra(s):
            self.times(2, "遊戲動畫#1", target=self.G("G1"), verdict="fail")(s)
            add_row(self, s, "遊戲動畫#1", target=self.G("G2"), **self.NO_FEATURE)

        text = self.make(extra=extra)[1]
        self.assertRegex(self.part(text, "判定沒有這個功能的（請看一次）"), rf"\A- 遊戲動畫　{self.ANIM}　G2：找過：遊戲選單（evidence/[^\n]+），這一項算在未通過\n\Z")

    def test_a_ruling_on_one_game_leaves_the_other_first_no_features_listed(self):
        """測試人員只裁決了其中一款：那一款不用再看，其他款 AI 第一次判定的照樣列；整項是誰決定的，兩種都寫。"""
        games = ("G1", "G2", "G3", "G4", "G5")

        def extra(s):
            for game in games:
                add_row(self, s, "遊戲動畫#1", target=self.G(game), **self.NO_FEATURE)
            self.cli(s, "ruling", "--item", self.ANIM, "--provider", "甲", "--game", "G1", "--verdict", "no_feature", stdin="這款沒有動畫")

        text = self.make(extra=extra)[1]
        listed = self.part(text, "判定沒有這個功能的（請看一次）").splitlines()
        self.assertEqual([line.split("：")[0] for line in listed], [f"- 遊戲動畫　{self.ANIM}　{game}" for game in games[1:]])
        self.assertIn("- 遊戲動畫：無此功能，測試人員裁決、AI 這次判定，還沒有人看過，見「判定沒有這個功能的」\n", self.part(text, "無此功能與無法測試"))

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

    def test_what_the_review_saw_differently_is_listed_under_not_tested(self):
        """複查看到的跟執行寫的不同：算沒測（不用問測試人員，AI 重看截圖再用 corrects 寫一筆），兩邊各看到什麼接在那一項下面。"""
        import states

        why = re.escape(states.REASON_LABELS["auditor_disagrees"])  # 原因的說法由 states.py 決定
        text = self.make(extra=self.times(1, "case/1", observed={"looked_at": "入口", "seen": "圖正常"}), review="fail")[1]
        self.assertRegex(self.part(text, "沒測"), rf"- Case 1 [^\n]+：{why}\n  - 執行：通過；入口：圖正常（evidence/[^\n]+）\n  - 複查：未通過；看到…；\n")
        self.assertNotIn("## 待人工確認", text)
        by_game = self.make(extra=self.times(1, "case/2", target=self.G("G3"), observed={"looked_at": "G3 的圖", "seen": "圖正常"}), review="fail")[1]
        self.assertRegex(self.part(by_game, "沒測"), rf"- Case 2 [^\n]+：還沒有紀錄（G1、G2、G4、G5）；{why}（G3）\n"
                                                   r"  - G3　執行：通過；G3 的圖：圖正常（evidence/[^\n]+）\n  - G3　複查：未通過；看到…；\n")

    def test_only_the_review_that_disagrees_is_shown(self):
        def extra(s):
            add_row(self, s, "case/1", observed={"looked_at": "入口", "seen": "第一次"})
            review_all(self, s, seen="複查同意")
            add_row(self, s, "case/1", observed={"looked_at": "入口", "seen": "第二次"})

        part = self.part(self.make(extra=extra, review="fail")[1], "沒測")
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
        self.assertIn("- 沒測，另有遊戲沒有結果：遊戲動畫（G1：無法測試、G5：無此功能）\n", self.part(text, "這次沒有涵蓋"))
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
        self.assertIn("- 通過，但這一項自己的檢查是無此功能，以前決定過「這間沒有名稱」（2026-12-01 09:30:00）：廠商名稱\n", self.part(text, "這次沒有涵蓋"))
        self.assertNotIn("判定沒有這個功能的", text)
        first_time = self.make(extra=both, entries=edit("廠商名稱#1", derive_from=["case/1"]))[1]  # 沒有人決定過：AI 這次判定的
        self.assertIn("- 通過，但這一項自己的檢查是無此功能，AI 這次判定，還沒有人看過，見「判定沒有這個功能的」：廠商名稱\n", self.part(first_time, "這次沒有涵蓋"))
        self.assertRegex(self.part(first_time, "判定沒有這個功能的（請看一次）"), rf"\A- 廠商名稱　{self.NAME}：找過：遊戲選單（evidence/[^\n]+），這一項算在通過\n\Z")

    def test_a_rejected_result_shows_what_was_claimed_and_seen(self):
        """寫的時候格式不齊的進不來；寫進來以後截圖不見的不算數，報告要看得到它當時填什麼、看到什麼。"""
        def extra(s):
            add_row(self, s, "遊戲動畫#1", target=self.G("G1"), verdict="fail", observed={"looked_at": "動畫", "seen": "完全不動"})
            add_row(self, s, "是否有大廳#1")
            for seq in (1, 2):
                self.lose_evidence(s, seq)

        head = self.make(extra=extra)[1].split("全檢表")[0]
        self.assertRegex(head, r"完成度：未完成（.*、要重測的紀錄 2 筆）")
        line = next(line for line in head.splitlines() if "遊戲動畫（G1）" in line)
        self.assertRegex(line, "證據檔在登記後被改過或不見了；填的是未通過；動畫：完全不動（evidence/.+）$")
        self.assertIn("證據檔在登記後被改過或不見了；答案：是（evidence/", head)

    def test_what_is_not_written_in_full_never_gets_in(self):
        """沒寫看了什麼、答案不在選項裡：寫入時就擋下，報告裡不會有這種列。"""
        got = []

        def extra(s):
            got.append(s)
            self.assertEqual(add_row(self, s, "遊戲動畫#1", target=self.G("G1"), verdict="fail", observed={"looked_at": "", "seen": "完全不動"}).returncode, 2)
            self.assertEqual(add_row(self, s, "是否有大廳#1", observed={"answer": "也許"}).returncode, 2)

        text = self.make(extra=extra)[1]
        self.assertEqual(jsonl(got[0], "checks.jsonl"), [])
        for words in ("被拒絕的列", "完全不動", "也許"):
            self.assertNotIn(words, text)

    def test_two_texts_that_differ_behind_a_pass_are_at_the_top(self):
        """AI 寫通過、但它抄下的兩處文字不同：照 AI 寫的算通過，報告開頭列出來請人看一次。寫未通過的、兩處相同的不列。"""
        words = "AI 寫通過，但它抄下的兩處文字不同"
        seen = {"looked_at": "兩邊的名稱", "seen": "一樣", **self.TWO_NAMES}
        text = self.make(extra=self.times(1, "廠商名稱#1", observed=seen))[1]
        self.assertRegex(text.split("全檢表")[0], rf"- {words}（請看一次）：\n  - 廠商名稱：兩邊的名稱：一樣；前台「甲」；後台「別的名字」（evidence/[^\n]+）\n")
        self.assertIn("全檢表 5 項：通過 1　", text)  # 結果還是 AI 寫的
        self.assertNotIn("以程式的為準", text)
        for name, extra in (("fail", self.times(2, "廠商名稱#1", **self.MISMATCH)), ("same", self.times(1, "廠商名稱#1"))):
            with self.subTest(name):
                self.assertNotIn(words, self.make(extra=extra)[1])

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
        self.has(text, "入口算通過", "Case 1 遊戲入口／遊戲商入口／電腦版：看甲的遊戲商入口：裁決時算在內，現在不算", "Case 2 遊戲入口／遊戲列表／圖與名稱：看 甲 底下每款遊戲：裁決時不算在內，現在要算")
        self.has(decide(self.make(extra=by_case, after=judged_differently)[1]), "入口算通過", "Case 1 遊戲入口／遊戲商入口／電腦版：看甲的遊戲商入口：做法或判斷方式改過")

        def first_case_left(s):
            recapture_cases(self, s, cases_rows(CASES[:1]))
            mk_plan(s, entries=edit("廠商入口圖#1", derive_from=["case/1"]))
            approve(self, s, quote="清單少了一項", replace=True)

        def by_two_cases(s):
            self.times(1, "case/2", target=self.G("G1"))(s)
            by_case(s)

        text = decide(self.make(extra=by_two_cases, after=first_case_left, entries=edit("廠商入口圖#1", derive_from=["case/1", "case/2"]))[1])
        self.has(text, "Case 2 遊戲入口／遊戲列表／圖與名稱：看 甲 底下每款遊戲：裁決時算在內，現在不算")  # 清單已經沒有這個 case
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
        self.assertNotIn("不再適用", next(line for line in lines if "Case 1" in line and "廠商入口圖" not in line))
        lines = said(self.make(extra=extra, after=another_case)[1])
        self.assertIn("- Case 1 遊戲入口／遊戲商入口／電腦版：看甲的遊戲商入口：測試中不測「入口這次不用測」；清單改過，不再適用", lines)

    def test_a_result_from_before_the_list_changed_keeps_its_own_name(self):
        """同一個編號後來是別的 case：之前看到的未通過不能寫在新的 case 名下。"""
        def another_case(s):
            recapture_cases(self, s, cases_rows([("遊戲入口", "廣告", "文字", "看廣告的文字", "文字正常"), CASES[1]]))
            mk_plan(s)
            approve(self, s, quote="清單改過", replace=True)

        head = self.make(extra=self.times(2, "case/1", **self.CRASH), after=another_case)[1].split("全檢表")[0]
        self.has(head, "  - Case 1 遊戲入口／遊戲商入口／電腦版：看甲的遊戲商入口：清單或計畫改過，這筆不再算數；填的是未通過；動畫：當掉（evidence/")
        self.assertNotIn("看廣告的文字", head)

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
        gone = "Case 1 遊戲入口／遊戲商入口／電腦版：看乙的遊戲商入口"
        refused = "清單或計畫改過，這筆不再算數；填的是未通過；動畫：當掉（evidence/"
        mine = self.make(both, extra=extra, after=lambda s: rewrite(s, lambda t: t["cases"]["sources"].pop("乙"), "lists", "test-list.json"))[1]
        other = read_text(os.path.join(got[0], "summary-乙.md"))
        self.has(other, f"被拒絕的列：\n  - {gone}：{refused}", f"- {gone}：通過「乙的入口算通過」；清單或計畫改過，這個裁決不再適用\n")
        self.assertNotIn(gone, mine)
        mine = self.make(both, extra=extra, after=lambda s: rewrite(s, lambda p: p["providers"].pop(1), "plan.json"))[1]
        self.has(mine, f"- 計畫裡已經沒有的遊戲商，之前的紀錄（以前的報告不再更新）：\n  - 乙：3 筆紀錄\n  - 乙　{gone}：{refused}", "  - 清單與計畫的遊戲商不同：計畫改好、確認過以後，才看得出填了哪些\n")
        self.assertEqual(mine.count("  - 乙　"), 2)

        def not_said_by_the_ai(s):  # AI 都填通過：一筆它抄下的兩處文字不同（程式不比，不列），一筆由測試人員裁決未通過（要列）
            self.times(1, "廠商名稱#1", provider="乙", observed={"looked_at": "兩邊的名稱", "seen": "一樣", **self.TWO_NAMES})(s)
            for provider, words in (("甲", "圖是空白的"), ("乙", "圖是別間的")):
                self.times(1, "case/1", provider=provider)(s)
                self.cli(s, "ruling", "--item", "case/1", "--provider", provider, "--verdict", "fail", stdin=words)

        mine = self.make(both, extra=not_said_by_the_ai, after=lambda s: rewrite(s, lambda p: p["providers"].pop(1), "plan.json"))[1]
        self.has(mine, f"  - 乙：2 筆紀錄\n  - 乙　{gone}：未通過「圖是別間的」\n")
        self.assertEqual(mine.count("  - 乙　"), 1)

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
        self.has(text, "全檢表 5 項：未通過 1　沒測 4\n", "Case 3 項：沒測 3\n", "事前確認 0／1\n")
        fail = text.split("## 未通過\n")[1].split("## 沒測\n")[0]
        gap = next(l for l in text.split("## 沒測\n")[1].splitlines() if "Case 2" in l)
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

        for name, before, more in (("own_check_only", extra, ""), ("with_a_case", with_case, r"  - 見 Case 2 [^\n]+\n")):
            with self.subTest(name):
                part = self.make(extra=before)[1].split("## 未通過\n\n")[1]
                self.assertRegex(part, r"\A- 遊戲入口圖（G1、G2）\n  - G1：動畫：當掉（evidence/[^\n]+）\n  - G2：動畫：當掉（evidence/[^\n]+）\n" + more + r"(- Case 2|\n)")

    def test_a_whole_item_ruled_as_failed_shows_what_was_seen(self):
        def ruled(s):
            add_row(self, s, "廠商名稱#1")
            self.cli(s, "ruling", "--item", self.NAME, "--provider", "甲", "--verdict", "fail", stdin="名稱少了一個字")

        self.assertRegex(self.make(extra=ruled)[1], r"\n- 廠商名稱：畫面：正常；前台「同一個名稱」；後台「同一個名稱」（evidence/[^\n]+）\n")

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
        self.assertRegex(part, r"- Case 1 [^\n]+　case/1　9001/1：裁決後又有新的紀錄\n  - 先前的裁決：「這個入口算通過」\n  - 之後的紀錄：未通過；動畫：當掉")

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
            add_row(self, s, "廠商名稱#1")
            self.lose_evidence(s, 2)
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

        self.has(self.make(extra=extra)[1], "通過但有遊戲沒有結果：Case 2 遊戲入口／遊戲列表／圖與名稱：看 甲 底下每款遊戲（G5：無此功能）")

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
        line = next(line for line in part("判定沒有這個功能的（請看一次）").splitlines() if "遊戲動畫" in line)
        self.has(line, self.ANIM, "G2", "遊戲選單", "，這一項算在未通過")
        self.assertNotIn("## 待人工確認", text)  # 第一次判定無此功能不用等測試人員；無法測試的只有一款，也不用
        self.assertIn("未通過但有遊戲沒有結果：遊戲動畫（G2：無此功能、G3：無法測試）", part("這次沒有涵蓋"))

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
        self.assertIn("- 廠商入口圖：見 Case 1 ", text.split("## 未通過")[1].split("## ")[0])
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
        self.assertRegex(failed, r"- 廠商入口圖：見 Case 1 [^（\n]+\n- 遊戲入口圖：見 Case 2 [^（\n]+\n")  # 無法測試的那一筆不是未通過的原因
        still = "；判定它的 Case 未通過，這一項還是未通過\n"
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
        self.assertEqual(part[0], "- 遊戲入口圖：見 Case 2 遊戲入口／遊戲列表／圖與名稱：看 甲 底下每款遊戲")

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
            add_row(self, s, "廠商名稱#1")
            self.lose_evidence(s, 2)
            add_row(self, s, "是否有大廳#1")

        def cut(s):
            append_text(os.path.join(s, "checks.jsonl"), '{"type":"row","seq":')

        self.has(
            self.make(extra=extra, after=cut)[1].split("全檢表")[0],
            "事後補登：",
            "Case 1 遊戲入口／遊戲商入口／電腦版：看甲的遊戲商入口",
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
        self.assertIn(f"  - Case 1 遊戲入口／遊戲商入口／電腦版：看甲的遊戲商入口：證據 {row['evidence'][0]['mtime']}，寫入 {row['ts']}\n", text)

    def test_a_folder_that_cannot_be_read_is_refused(self):
        """資料夾不存在、還沒有計畫、計畫讀不出來：退出碼 2，什麼都不寫，說出是哪裡讀不到。"""
        s, home = std_session(self)
        for name, folder, broken in (("no_folder", s + "-none", None), ("no_plan", s, None), ("bad_plan", s, "{壞掉")):
            with self.subTest(name):
                if broken:
                    write_text(os.path.join(s, "plan.json"), broken)
                r = summarise(folder, home)
                self.assertEqual((r.returncode, last_json(r)["ok"]), (2, False))
                self.assertIn("讀不到", r.stderr)
                self.assertEqual([each for each in os.listdir(s) if each.startswith(("summary-", "status"))], [])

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
            r = summarise(got[0])
        self.assertEqual(r.returncode, 2)
        self.has(r.stderr, "寫不進", "summary-乙.md", "被別的程式開著就先關掉")
        self.assertEqual([read_bytes(path) for path in files], before)
        self.assertEqual([name for name in os.listdir(got[0]) if name.startswith(".tmp-")], [])
        self.assertEqual(summarise(got[0]).returncode, 0)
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

        self.has(self.make(extra=extra)[1], "通過但有遊戲沒有結果：Case 2 遊戲入口／遊戲列表／圖與名稱：看 甲 底下每款遊戲（G5：無法測試）")

    def test_result_set_by_a_ruling_or_by_a_case_is_explained(self):
        def extra(s):
            add_row(self, s, "case/1", observed={"looked_at": "入口", "seen": "舊版的圖"})
            self.cli(s, "ruling", "--item", "case/1", "--provider", "甲", "--verdict", "fail", stdin="這是舊圖，算未通過")

        lines = self.make(extra=extra)[1].split("## 未通過\n")[1].split("## 沒測\n")[0].splitlines()
        self.assertTrue(any("Case 1" in l and "舊版的圖" in l for l in lines))
        self.assertTrue(any("廠商入口圖" in l and "見 Case 1" in l for l in lines))

    def test_other_entrances(self):
        text = self.make(
            entries=edit("case/1", scope="entrance"), extra=self.times(2, "case/1", target={"game": None, "entrance": "8002/1"}, verdict="fail")
        )[1]
        self.has(text.split("不影響結果")[1], "8002/1", "Case 1 遊戲入口／遊戲商入口／電腦版：看甲的遊戲商入口", "未通過", "正常", "evidence/")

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
        self.assertEqual([line for line in first if re.match("- (補測做法|沒有 Case)", line)], ["- 補測做法：3 項"])
        self.assertEqual([line for line in third if re.match("- (補測做法|沒有 Case)", line)], ["- 補測做法：4 項", "- 沒有 Case，只測了全檢表"])
        skipped = self.make(extra=lambda s: self.cli(s, "skip", "--item", self.ANIM, stdin="動畫不用測"))[1]
        self.assertIn("- 補測做法：2 項\n", skipped)

    def test_items_for_another_site_say_which_site(self):
        """要在別的站測的 Case 寫出是哪一站；這次也有測那一站的，指到那一站的報告。"""
        also_run = lambda *labels: lambda s: self.other_sites(s, *labels)
        for name, others, want in (("not_this_time", (), "要在別的站測：下注\n"), ("another_one", ("乙站",), "要在別的站測：下注\n"),
                                   ("in_this_run", ("乙站", "下注"), "要在別的站測：下注，見那一站的報告\n")):
            with self.subTest(name):
                text = self.make(extra=also_run(*others))[1]
                self.assertRegex(text.split("## 沒測")[1], rf"\n- Case 3 [^\n]+：{want}")
                head = f"- 這份只有示範站的結果；這次另外還測 {'、'.join(others)}，各有自己的報告\n"
                self.assertEqual(head in text, bool(others))

    def other_sites(self, s, *labels):
        """這次另外還測這幾站。"""
        folders = [os.path.basename(s), *(f"{os.path.basename(s)}-{label}" for label in labels)]
        sessions = [{"site": label, "folder": folder, "browser": "playwright"} for label, folder in zip(("示範站", *labels), folders)]
        for folder in folders[1:]:
            os.makedirs(os.path.join(os.path.dirname(s), folder), exist_ok=True)
            write_json(os.path.join(os.path.dirname(s), folder, "session.json"), {})
        if labels:
            rewrite(s, lambda info: info.update(run={"id": "20261229-1500", "order": "one_by_one", "sessions": sessions}), "session.json")

    def test_the_report_of_the_mobile_version(self):
        s, home = std_session(self)
        rewrite(s, lambda info: info.update(platform="MOBILE"), "session.json")
        mk_plan(s, platform="MOBILE", entries=edit("case/1", needs=["look", "mobile"]))
        approve(self, s, home)
        r = summarise(s, home)
        self.assertEqual(r.returncode, 0, r.stderr)
        text = read_text(os.path.join(s, last_json(r)["files"][0]))
        self.assertIn("# 清單測試結果　示範站　甲　電子　手機版　", text)
        self.assertIn("- 這份只有手機版的結果（全檢表填 MOBILE 欄，測試案例分頁不填）\n", text)
        self.assertNotIn("電腦版的畫面", text)

    def test_items_seen_on_a_phone_are_counted(self):
        text = self.make(entries=edit("case/1", needs=["look", "mobile"]))[1]
        self.assertIn("- 手機版：只有 1 項用手機版的畫面看，其他都是電腦版（MOBILE 欄留空）\n", text)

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
        first_time = self.make(extra=self.times(1, "廠商名稱#1", **self.NO_FEATURE))[1]  # 沒有人決定過
        self.assertEqual(part(first_time), ["- 廠商名稱：無此功能，AI 這次判定，還沒有人看過，見「判定沒有這個功能的」"])

    def test_items_that_could_not_be_tested_are_named_with_the_reason(self):
        def extra(s):
            add_row(self, s, "case/1", **self.CT)
            self.cli(s, "ruling", "--item", "case/1", "--provider", "甲", "--verdict", "cannot_test", stdin="這次就不測了")

        text = self.make(extra=extra)[1]
        self.assertEqual(
            text.split("## 無此功能與無法測試\n\n")[1].split("\n\n")[0].splitlines(),
            ["- 廠商入口圖：無法測試，見 Case 1 遊戲入口／遊戲商入口／電腦版：看甲的遊戲商入口", "- Case 1 遊戲入口／遊戲商入口／電腦版：看甲的遊戲商入口：無法測試（環境不通），測試人員裁決"])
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
            "Case 2",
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
                 "- Case 1 遊戲入口／遊戲商入口／電腦版：看甲的遊戲商入口：通過「這張算通過」；清單或計畫改過，這個裁決不再適用\n")

    def test_ruling_on_one_game_that_no_longer_applies_keeps_the_game_and_the_result(self):
        def extra(s):
            add_row(self, s, "遊戲動畫#1", target=self.G("G2"))
            self.cli(s, "ruling", "--item", self.ANIM, "--provider", "甲", "--game", "G2", "--verdict", "fail", stdin="我看是卡住的")

        def again(s):
            mk_plan(s, entries=edit("遊戲動畫#1", expect="動畫順暢"))
            approve(self, s, quote="預期改了", replace=True)

        self.assertIn("- 遊戲動畫（G2）：未通過「我看是卡住的」；清單或計畫改過，這個裁決不再適用\n", self.make(extra=extra, after=again)[1])

    def test_plan_changed_after_the_approval_is_said_first(self):
        """確認以後改了範圍（這裡是這一項需要什麼）：結果不能用，寫在最前面。"""
        _, text = self.make(LOOK_ONLY, fill=True, after=lambda s: rewrite(s, lambda p: p["entries"][0].update(needs=["look", "activity"]), "plan.json"))
        self.assertIn("計畫在確認後被改過", "\n".join(text.splitlines()[:3]))
        self.assertIn("完成度：未完成", text)

    def test_moved_folder_is_not_called_a_changed_plan(self):
        got = []
        self.make(LOOK_ONLY, fill=True, after=got.append)
        d = got[0] + "-copy"
        shutil.copytree(got[0], d)
        self.addCleanup(shutil.rmtree, d, True)
        self.assertEqual(summarise(d).returncode, 0)
        text = read_text(os.path.join(d, "summary-甲.md"))
        head = "\n".join(text.splitlines()[:3])
        self.assertIn("資料夾在確認後被搬動或複製過", head)
        self.assertNotIn("計畫在確認後被改過", head)
        self.assertIn("  - 這個資料夾是複製的，或改過名稱：在原本的資料夾執行，才看得出填了哪些\n", text)

    # ---- 每一項的結果 ----

    def test_every_item_is_listed_at_the_end_with_what_was_seen(self):
        """最後一段：通過的也逐項列出狀態、看到什麼、截圖；逐款遊戲的一款一行，只由 case 判定的指到那個 case。"""
        text = self.make(LOOK_ONLY, fill=True)[1]
        self.assertEqual(text.split("\n## ")[-1].split("\n")[0], "每一項的結果")
        lines = self.part(text, "每一項的結果").splitlines()
        items = [line for line in lines if line.startswith("- ")]
        self.assertEqual([line[2:].split("：")[0] for line in items],
                         ["廠商入口圖", "廠商名稱", "遊戲入口圖", "遊戲動畫", "Case 1 遊戲入口／遊戲商入口／電腦版", "Case 2 遊戲入口／遊戲列表／圖與名稱", "是否有大廳"])
        self.assertEqual(items[0], "- 廠商入口圖：通過；見 Case 1 遊戲入口／遊戲商入口／電腦版：看甲的遊戲商入口（通過）")
        self.assertRegex(items[1], r"^- 廠商名稱：通過；畫面：正常；前台「同一個名稱」；後台「同一個名稱」（evidence/[^、）]+）$")
        self.assertRegex(items[4], r"^- Case 1 [^\n]+看甲的遊戲商入口：通過；畫面：正常（evidence/[^、）]+）$")
        self.assertRegex(items[6], r"^- 是否有大廳：已回答：是；答案：是（evidence/[^、）]+）$")
        at = lines.index("- 遊戲動畫：通過")
        self.assertEqual([line.split("：")[0] for line in lines[at + 1 : at + 6]], ["  - G1", "  - G2", "  - G3", "  - G4", "  - G5"])
        for line in lines[at + 1 : at + 6]:
            self.assertRegex(line, r"^  - G\d：通過；畫面：正常（evidence/[^、）]+、evidence/[^、）]+、evidence/[^、）]+）$")  # 動畫的三張截圖
        self.assertEqual(len(lines), 7 + 3 * 5)

    def test_results_show_each_target_with_its_state_and_the_row_behind_it(self):
        """每個對象各自的狀態與原因；依據的是最新一筆算數、結果相同的那一筆。裁決決定的也寫出看到過什麼。"""
        def extra(s):
            for seen in ("破圖一", "破圖二"):
                add_row(self, s, "遊戲入口圖#1", target=self.G("G2"), verdict="fail", observed={"looked_at": "入口", "seen": seen})
            add_row(self, s, "遊戲入口圖#1", target=self.G("G1"), observed={"looked_at": "入口", "seen": "圖正常"})
            add_row(self, s, "遊戲入口圖#1", target=self.G("G3"), **self.CT)
            add_row(self, s, "遊戲入口圖#1", target=self.G("G3"), observed={"looked_at": "入口", "seen": "後來打得開"})  # 算無法測試：依據的是前一筆
            add_row(self, s, "廠商名稱#1")
            self.cli(s, "ruling", "--item", self.NAME, "--provider", "甲", "--verdict", "fail", stdin="名稱少了一個字")

        lines = self.part(self.make(extra=extra)[1], "每一項的結果").splitlines()
        at = next(i for i, line in enumerate(lines) if line.startswith("- 遊戲入口圖："))
        self.assertRegex(lines[at], r"^- 遊戲入口圖：未通過；見 Case 2 [^（]+（沒測）$")
        self.assertRegex(lines[at + 1], r"^  - G1：通過；入口：圖正常（evidence/[^）]+）$")
        self.assertRegex(lines[at + 2], r"^  - G2：未通過；入口：破圖二（evidence/[^）]+）$")
        self.assertRegex(lines[at + 3], r"^  - G3：無法測試；環境不通；畫面：正常（evidence/[^）]+）$")
        self.assertEqual(lines[at + 4 : at + 6], ["  - G4：沒測（還沒有紀錄）", "  - G5：沒測（還沒有紀錄）"])
        self.assertRegex(next(line for line in lines if line.startswith("- 廠商名稱：")),
                         r"^- 廠商名稱：未通過（測試人員裁決）；畫面：正常；前台「同一個名稱」；後台「同一個名稱」（evidence/[^）]+）$")
        self.assertIn("- 金額顯示：沒測（要在別的站測，另外開一次）", lines)
        self.assertRegex(next(line for line in lines if line.startswith("- Case 3 ")), r"：沒測（要在別的站測：下注）$")
        self.assertIn("- 廠商入口圖：沒測；見 Case 1 遊戲入口／遊戲商入口／電腦版：看甲的遊戲商入口（沒測）", lines)  # 原因寫在 case 那一行
        self.assertRegex(next(line for line in lines if line.startswith("- Case 1 ")), r"：沒測（還沒有紀錄）$")

    def test_bets_values_and_captions_written_by_the_ai_are_in_the_report(self):
        """AI 記下的每一注、讀到的數字、每一張截圖是什麼，照它寫的印出來；程式不算。"""
        seen = {"looked_at": "G1，最低投注額下一注", "seen": "下注前 1,000.00，投注 1.00，贏分 0.50，結算後 999.50，相符",
                "bets": [{"member": "member01", "game": "G1", "stake": "1.00", "before": "1,000.00", "after": "999.50", "win": "0.50", "bill_no": None, "round_no": "R7",
                          "at": "2026-12-29 15:02:11", "note": None}],
                "values": {"投注報表總計": "16,424.53"}, "shots": ["下注前", "結算後"]}

        def extra(s):
            shots = [evidence(s, name=name) for name in ("g1-before.png", "g1-after.png")]
            self.assertEqual(add_row(self, s, "case/2", target=self.G("G1"), observed=seen, evidence=shots).returncode, 0)

        line = next(line for line in self.part(self.make(extra=extra)[1], "每一項的結果").splitlines() if line.startswith("  - G1：通過；G1，"))
        self.assertEqual(line, "  - G1：通過；G1，最低投注額下一注：下注前 1,000.00，投注 1.00，贏分 0.50，結算後 999.50，相符；"
                               "第 1 注：會員 member01、遊戲 G1、投注 1.00、下注前 1,000.00、結算後 999.50、贏分 0.50、局號 R7、時間 2026-12-29 15:02:11；"
                               "讀到：投注報表總計 16,424.53（evidence/g1-before.png 下注前、evidence/g1-after.png 結算後）")

    # ---- AI 更正過的 ----

    def test_what_the_ai_corrected_after_a_review_is_listed_with_both_rows(self):
        """複查看到的不同，AI 重看截圖以後用 corrects 再寫一筆：原本寫什麼、更正成什麼、原因、兩邊的截圖、複查看到什麼都列出來；不用再複查一次。"""
        def extra(s):
            add_row(self, s, "case/1", observed={"looked_at": "入口", "seen": "圖正常"})
            with clock(-60):  # 複查的意見是一分鐘以前記下的：之後才寫的更正，才是看過意見、重看截圖寫的
                review_all(self, s, real="fail", seen="圖是別間的")
            seen = {"looked_at": "入口", "seen": "是別間的圖"}
            self.times(1, "case/1", verdict="fail", observed=seen, corrects=[1], note="重看截圖，圖是別間遊戲商的")(s)
            self.assertIsNone(last_json(call("audit.py", "prepare", "--session", s))["package"])  # 更正的這一筆不用再複查
            self.times(1, "case/1", verdict="fail", observed=seen)(s)  # 未通過要看到兩次才算；這一筆是新的觀測，照樣要複查

        text = self.make(extra=extra)[1]
        self.assertRegex(self.part(text, "AI 更正過的"),
                         r"\A- Case 1 [^\n]+：原本寫通過，更正為未通過；原因：重看截圖，圖是別間遊戲商的\n"
                         r"  - 更正的第 2 筆：入口：是別間的圖（evidence/[^\n]+）\n"
                         r"  - 原本的第 1 筆：入口：圖正常（evidence/[^\n]+），這筆不算數\n  - 複查：未通過；圖是別間的；\n\Z")
        self.assertIn("Case 3 項：未通過 1　沒測 2\n", text)  # 照 AI 更正以後寫的算
        self.assertIn("- 複查看到的不同、AI 重看截圖以後更正的 1 筆，照它更正的算，沒有再複查一次（見「AI 更正過的」）\n", self.part(text, "這次沒有涵蓋"))
        import states

        for words in ("被拒絕的列", states.REASON_LABELS["auditor_disagrees"], "## 待複查", "## 待人工確認", "要重測的紀錄"):
            self.assertNotIn(words, text)

    def test_a_row_the_ai_corrected_by_itself_no_longer_counts(self):
        """AI 自己發現寫錯：被更正的那一筆不算。沒有更正的話，先未通過後通過要問測試人員。"""
        wrong = dict(verdict="fail", observed={"looked_at": "入口", "seen": "破圖"})
        right = dict(observed={"looked_at": "入口", "seen": "圖正常"})
        corrected = lambda s: (self.times(1, "case/1", **wrong)(s), self.times(1, "case/1", **right, corrects=[1], note="剛才看的是別的分頁")(s))
        text = self.make(extra=corrected)[1]
        self.assertRegex(self.part(text, "AI 更正過的"), r"\A- Case 1 [^\n]+：原本寫未通過，更正為通過；原因：剛才看的是別的分頁\n"
                                                        r"  - 更正的第 2 筆：入口：圖正常（evidence/[^\n]+）\n  - 原本的第 1 筆：入口：破圖（evidence/[^\n]+），這筆不算數\n\Z")
        self.assertIn("Case 3 項：通過 1　沒測 2\n", text)
        self.assertNotIn("被拒絕的列", text)
        self.assertNotIn("沒有再複查一次", text)  # 這一筆更正的不是複查不同意過的，照樣複查了
        waiting = self.make(extra=self.times(1, "case/1", **wrong), after=self.times(1, "case/1", **right, corrects=[1], note="剛才看的是別的分頁"))[1]
        self.assertIn("- Case 1 ", self.part(waiting, "待複查"))  # 還沒複查的時候是待複查，不能說成不用複查
        self.assertNotIn("沒有再複查一次", waiting)
        without = self.make(extra=lambda s: (self.times(1, "case/1", **wrong)(s), self.times(1, "case/1", **right)(s)))[1]
        self.assertIn("先未通過後通過", self.part(without, "待人工確認"))
        self.assertNotIn("AI 更正過的", without)

    def test_a_correction_corrected_again_says_so(self):
        """更正的那一筆後來又被更正：兩次都列，前一次註明。"""
        def extra(s):
            self.times(1, "case/1", observed={"looked_at": "入口", "seen": "第一次寫的"})(s)
            self.times(1, "case/1", observed={"looked_at": "入口", "seen": "第二次寫的"}, corrects=[1], note="第一次寫錯")(s)
            self.times(1, "case/1", observed={"looked_at": "入口", "seen": "第三次寫的"}, corrects=[2], note="第二次也寫錯")(s)

        part = self.part(self.make(extra=extra)[1], "AI 更正過的")
        self.assertRegex(part, r"  - 更正的第 2 筆：入口：第二次寫的（evidence/[^\n]+），這筆不算數；後來又被第 3 筆更正\n  - 原本的第 1 筆：入口：第一次寫的")
        self.assertRegex(part, r"  - 更正的第 3 筆：入口：第三次寫的（evidence/[^\n]+）\n  - 原本的第 2 筆：入口：第二次寫的")

    # ---- 還沒改回的設定 ----

    def change_setting(self, s, **over):
        """用 settings.py open 記下一筆改過的後台設定，回傳編號。"""
        path, site = os.path.join(temp_dir(self), "setting.json"), load(s, "config.json")["site"]
        write_json(path, {"setting": "S1", "page": "遊戲維護設定", "target": "9001/1", "cells": [{"name": "狀態", "from": "關", "to": "開"}],
                          "shots": [evidence(s, name="before-change.png")], **over})
        r = call("settings.py", "open", "--session", s, "--front-host", site["front_host"], "--admin-host", site["admin_host"], "--file", path, home=self.home)
        self.assertEqual(r.returncode, 0, r.stdout + r.stderr)
        return last_json(r)["id"]

    def close_setting(self, s, *args, stdin=None):
        r = call("settings.py", "close", "--session", s, "--id", "T1", "--shot", evidence(s, name="after-change.png"), *args, stdin=stdin, home=self.home)
        self.assertEqual(r.returncode, 0, r.stdout + r.stderr)

    WITH_SETTING = dict(session_kw=LOOK_ONLY, fill=True, settings=[setting()])  # 每一項都通過，計畫要改一筆後台設定

    def test_a_setting_not_changed_back_is_at_the_top_and_in_its_own_section(self):
        """改過、還沒改回的後台設定：完成度是未完成（只是顯示），開頭一行，另外一段寫哪一頁、哪個對象、原本與改成什麼、截圖。"""
        text = self.make(**self.WITH_SETTING, extra=self.change_setting)[1]
        self.assertIn("- 完成度：未完成（沒測 0、待複查 0、待人工確認 0、還沒改回的設定 1 筆）\n- 設定：改過 1 筆，T1 還沒改回\n", text)
        self.assertRegex(self.part(text, "還沒改回的設定"),
                         r"\A- T1　遊戲維護設定　9001/1：狀態 原本「關」改成「開」（evidence/before-change.png），\d{4}-\d\d-\d\d \d\d:\d\d:\d\d 記下\n\Z")

    def test_a_setting_changed_back_is_only_counted(self):
        text = self.make(**self.WITH_SETTING, extra=lambda s: (self.change_setting(s), self.close_setting(s)))[1]
        self.assertIn("- 完成度：完成\n- 設定：改過 1 筆，沒有還沒改回的\n", text)
        self.assertNotIn("## 還沒改回的設定", text)
        self.assertIn("- 設定：這次沒有改後台設定\n", self.make(**self.WITH_SETTING)[1])

    def test_settings_that_stay_changed_on_purpose_are_listed_too(self):
        """登記時寫明不用改回的、測試人員決定不改回的：不算還沒改回，但現在還是改過的樣子，要看得到；測試人員的原話另外列。"""
        credit = dict(restore=False, page="會員額度", target="member01", cells=[{"name": "餘額", "from": "1,000.00", "to": "1,500.00"}], note="補測試額度")
        text = self.make(**self.WITH_SETTING, extra=lambda s: self.change_setting(s, **credit))[1]
        self.assertIn("- 完成度：完成\n- 設定：改過 1 筆，沒有還沒改回的\n", text)
        self.assertRegex(self.part(text, "還沒改回的設定"), r"\A- 登記時寫明不用改回的（現在還是改過的樣子）：\n"
                         r"  - T1　會員額度　member01：餘額 原本「1,000.00」改成「1,500.00」（evidence/before-change.png），[^\n]+ 記下；備註：補測試額度\n\Z")
        left = lambda s: (self.change_setting(s), self.close_setting(s, "--left", stdin="這個先不要改回，明天還要用"))
        text = self.make(**self.WITH_SETTING, extra=left)[1]
        self.assertIn("- 完成度：完成\n- 設定：改過 1 筆，沒有還沒改回的\n", text)
        self.assertRegex(self.part(text, "還沒改回的設定"), r"\A- 測試人員決定不改回的（原話在「測試人員的裁決與指定不測」）：\n  - T1　遊戲維護設定　9001/1：狀態 原本「關」改成「開」[^\n]+\n\Z")
        self.assertIn("- 設定 T1　遊戲維護設定　9001/1：不改回「這個先不要改回，明天還要用」\n", self.part(text, "測試人員的裁決與指定不測（請核對原話）"))

    def test_settings_are_in_the_report_of_every_provider(self):
        """後台設定不分遊戲商：同一個站點、同一個會員，每一份報告都列。"""
        got = []
        both = dict(providers=[("甲", "電子"), ("乙", "電子")])
        self.make(both, settings=[setting()], extra=lambda s: (got.append(s), self.change_setting(s)))
        for name in ("甲", "乙"):
            with self.subTest(name):
                text = read_text(os.path.join(got[0], f"summary-{name}.md"))
                self.has(text, "- 設定：改過 1 筆，T1 還沒改回\n", "## 還沒改回的設定\n\n- T1　遊戲維護設定　9001/1：", "、還沒改回的設定 1 筆）\n")

    # ---- 其他發現、確認後改過文字的項目 ----

    def test_something_seen_that_belongs_to_no_item(self):
        """測試中看到、清單上沒有的問題（bugs.py finding 記的）：只列這間遊戲商的。"""
        got = []

        def extra(s):
            got.append(s)
            for provider, game, seen in (("甲", "G1", "倍率寫錯"), ("甲", None, "跑馬燈蓋住入口"), ("乙", "G2", "乙的問題")):
                path = os.path.join(temp_dir(self), "finding.json")
                write_json(path, {"provider": provider, "game": game, "place": "規則頁", "seen": seen, "shots": [evidence(s, name=f"{seen}.png")]})
                r = call("bugs.py", "finding", "--session", s, "--file", path, home=self.home)
                self.assertEqual(r.returncode, 0, r.stdout + r.stderr)

        heading = "其他發現（清單上沒有的問題，不影響完成度）"
        mine = self.make(dict(providers=[("甲", "電子"), ("乙", "電子")]), extra=extra)[1]
        self.assertEqual(self.part(mine, heading), "- G1　規則頁：倍率寫錯（evidence/倍率寫錯.png）\n- 規則頁：跑馬燈蓋住入口（evidence/跑馬燈蓋住入口.png）\n")
        self.assertEqual(self.part(read_text(os.path.join(got[0], "summary-乙.md")), heading), "- G2　規則頁：乙的問題（evidence/乙的問題.png）\n")
        self.assertNotIn("其他發現", self.make()[1])

    def test_items_reworded_after_the_approval_are_listed(self):
        """確認以後只改做法、預期這幾欄不用重新確認（結果照樣能用），所以報告要列出原本與現在的寫法給測試人員核對。"""
        def reword(s):
            def change(plan):
                edit("case/1", expect="入口圖片是{遊戲商}的", search_places=["首頁", "遊戲選單"])(plan["entries"])
                edit("廠商名稱#1", kind="visual", method={"source": "supplement", "text": "看前台的名稱"})(plan["entries"])
                edit("捕魚/測試內容/遊戲動畫#1", fail_when="捕魚的動畫不動")(plan["entries"])  # 別種類型的項目，不在這份報告

            rewrite(s, change, "plan.json")

        heading = "確認後改過文字的項目（請核對）"
        text = self.make(dict(providers=[("甲", "電子"), ("丙", "捕魚")]), after=reword)[1]
        self.assertNotIn("計畫在確認後被改過", text)
        self.assertEqual(self.part(text, heading).splitlines(), [
            "- 廠商名稱：做法原本是「比對前台顯示的甲名稱與後台的遊戲商名稱」（補測做法），現在是「看前台的名稱」（補測做法）",
            "- 廠商名稱：檢查種類原本是文字比對，現在是目視",
            "- Case 1 遊戲入口／遊戲商入口／電腦版：看甲的遊戲商入口：預期結果原本是「正常顯示」，現在是「入口圖片是甲的」",
            "- Case 1 遊戲入口／遊戲商入口／電腦版：看甲的遊戲商入口：要找的地方原本是「遊戲選單」，現在是「首頁」、「遊戲選單」",
        ])
        self.assertNotIn(heading, self.make()[1])


class Reasons(unittest.TestCase):
    def test_a_reason_the_program_does_not_know_is_shown_as_it_is(self):
        """舊版計畫寫的原因代碼現在不認得：照原樣印，不能讓整份報告產不出來。"""
        import summary

        self.assertEqual([summary.reason_text(code) for code in ("no_valid_row", "other_site", "capability_off")], ["還沒有紀錄", "要在別的站測，另外開一次", "capability_off"])


class ObservedText(unittest.TestCase):
    """一筆結果列看到了什麼：AI 寫的照樣印，樣子跟預期不同的也不會印不出來、不會漏掉。"""

    def text(self, observed, **over):
        import summary

        return summary.observed_text({"verdict": "pass", "reason_code": None, "note": "", "provider": "甲", "observed": observed, **over})

    def test_what_was_looked_at_and_seen(self):
        self.assertEqual(self.text({"looked_at": "入口", "seen": "圖正常"}), "入口：圖正常")
        self.assertEqual(self.text({"looked_at": "入口", "seen": "圖正常"}, note="第二次看"), "入口：圖正常；備註：第二次看")
        self.assertEqual(self.text({}), "沒有寫看到什麼")
        self.assertEqual(self.text({"looked_at": "入口", "seen": "打不開"}, verdict="cannot_test", reason_code="environment_down"), "環境不通；入口：打不開")
        self.assertEqual(self.text({}, verdict="cannot_test"), "沒有寫原因")

    def test_a_note_can_be_left_out(self):
        import summary

        record = {"verdict": "pass", "reason_code": None, "note": "更正的原因", "provider": "甲", "observed": {"looked_at": "入口", "seen": "圖正常"}}
        self.assertEqual(summary.observed_text(record, with_note=False), "入口：圖正常")

    def test_each_bet_is_written_in_a_fixed_order_without_what_was_not_read(self):
        bet = {"note": "免費遊戲", "win": "0.50", "member": "member01", "stake": "1.00", "bill_no": None, "round_no": "", "game": "遊戲一", "before": "1,000.00", "after": "999.50",
               "at": "2026-12-29 15:02:11", "immediate": "999.00"}
        self.assertEqual(self.text({"bets": [bet, {"member": "member02", "stake": "2"}]}),
                         "第 1 注：會員 member01、遊戲 遊戲一、投注 1.00、下注前 1,000.00、結算後 999.50、贏分 0.50、時間 2026-12-29 15:02:11、備註 免費遊戲、immediate 999.00；"
                         "第 2 注：會員 member02、投注 2")

    def test_values_answer_and_places(self):
        self.assertEqual(self.text({"values": {"投注報表總計": "16,424.53", "筆數": "3"}}), "讀到：投注報表總計 16,424.53、筆數 3")
        self.assertEqual(self.text({"answer": "是"}, verdict="answered"), "答案：是")
        self.assertEqual(self.text({"searched": [{"place": "{遊戲商}的選單", "evidence": 0}, {"place": "首頁", "evidence": 1}]}, verdict="no_feature"), "找過：甲的選單、首頁")
        self.assertEqual(self.text({"a": {"where": "前台", "text": "甲"}, "b": {"where": "後台", "text": "乙"}}), "前台「甲」；後台「乙」")

    def test_keys_the_program_does_not_know_are_printed_as_they_are(self):
        self.assertEqual(self.text({"looked_at": "報表", "seen": "有這一注", "rows": [{"bet": "B1"}], "page": "投注報表", "empty": "", "nothing": None}),
                         '報表：有這一注；rows：[{"bet":"B1"}]；page：投注報表')

    def test_shapes_that_are_not_as_expected_do_not_stop_the_report(self):
        """舊版寫的列、或寫得不照規定的：照原樣印，不能讓整份報告產不出來。"""
        self.assertEqual(self.text({"bets": ["B1", "B2"]}), "第 1 注：B1；第 2 注：B2")  # 舊版寫的是編號
        self.assertEqual(self.text({"bets": "B1", "values": ["1"], "a": "前台", "searched": "首頁"}), 'bets：B1；values：["1"]；a：前台；searched：首頁')
        self.assertEqual(self.text({"a": {"where": "前台", "text": "甲"}}), "前台「甲」")
        self.assertEqual(self.text({"looked_at": 3, "seen": ["x"]}), '3：["x"]')


if __name__ == "__main__":
    unittest.main()
