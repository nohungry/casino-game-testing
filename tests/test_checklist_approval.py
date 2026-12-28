# -*- coding: utf-8 -*-
"""plan_render.py 與 plan_approve.py：確認畫面列出什麼、確認後改了東西會不會被發現。

資料全部是編造的；要驗證的那一次用命令列執行，準備樣本的在同一個行程裡執行，純函式直接呼叫。
"""

import os, sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from checklist_samples import *  # noqa: E402,F403


class Screen(unittest.TestCase):
    def screen(self, session_kw=None, change=None, **over):
        s, home = std_session(self, **(session_kw or {}))
        if change:
            rewrite(s, change, "lists", "test-list.json")
        mk_plan(s, **over)
        r = run("plan_render.py", "--session", s, env={"CHECKLIST_HOME": home})
        self.assertEqual(r.returncode, 0, r.stdout + r.stderr)
        self.assertNotIn("{遊戲商}", r.stdout)
        return r.stdout.replace("\r\n", "\n")

    def has(self, text, *needles):
        for n in needles:
            with self.subTest(n):
                self.assertIn(n, text)

    def test_what_matters_is_listed(self):
        out = self.screen()
        self.has(
            out,
            "按清單測試計畫　回歸測試",
            "站點：示範站　前台 dev-demo.example.com　後台 dev-demo-admin.example.com",
            "甲（電子）主要入口 9001/1",
            "遊戲：G1、G2、G3、G4、G5　替補：G6、G7　第二個會員：G8（這一版不會測）",
            "目前缺：電子遊戲、測試案例-甲、投注紀錄（這一版不寫入表單",
            "全檢表 電子 5 項、事前確認 1 題（讀公版）：第一次使用這份清單，請核對項數",
            "test case 3 項：第一次使用這份清單",
            "甲：讀公版，「樣板商」換成「甲」共 3 處",
            "不會測 2 項：",
            "金額顯示：這一版還不能測",
            "  - 廠商名稱（整間一次）：比對前台顯示的甲名稱與後台的遊戲商名稱；未通過：",
            "  - 遊戲動畫（每款遊戲、看動畫）：看畫面；未通過：",
        )
        for n in ("跟公版不同", "沒有使用", "隱藏的列", "寫法不同", "由 csv 讀入", "沒有這間遊戲商的欄位", "這次清單少了", "不能填無此功能"):
            self.assertNotIn(n, out)

    def test_workbook_with_its_own_tabs(self):
        own = dict(
            book=({"name": "電子", "gid": "11"}, {"name": "測試案例", "gid": "15"}, {"name": "測試案例-丙", "gid": "16"}, {"name": "電子（舊）", "gid": "17"}),
            columns=["乙"],
            nums=list(range(1, 9)) + list(range(11, 20)),
            template_items=ITEMS + [("公版新增", "說明")],
        )
        self.has(
            self.screen(own),
            "目前缺：Buglist、投注紀錄",
            "沒有使用：測試案例-丙",
            "表單裡這次沒有用到的分頁：電子（舊）",
            "（讀表單）",
            "跟公版不同：表單少了 公版新增",
            "全檢表「電子」分頁裡沒有這間遊戲商的欄位：甲",
            "隱藏的列（不算項目）：電子 第 9、10 列",
            "甲：讀表單分頁「測試案例」，還留著公版的名稱「樣板商」3 處，已當成「甲」",
        )
        named = {**own, "case_rows": cases_rows([("入口", "", "", "看甲的入口", "有入口")])}  # 表單裡直接寫這間遊戲商的名稱
        self.assertIn("　甲：讀表單分頁「測試案例」\n", self.screen(named))
        other = {**own, "case_rows": cases_rows([("入口", "", "", "看 丁 的入口", "有 樣板 商 入口")])}
        self.has(self.screen(other), "裡面沒有「甲」也沒有「樣板商」，請確認不是別間的", "還有 1 處寫法不同、沒有換：case 1「")

    def test_template_name_variants(self):
        self.has(self.screen(dict(provider="樣板商")), "樣板商：讀公版，裡面寫的就是這間遊戲商")
        self.has(
            self.screen(dict(env_text=GOOD_ENV.replace("TEMPLATE_CASES_NAME=樣板商", "TEMPLATE_CASES_NAME=none"))),
            "甲：讀公版（公版沒有寫遊戲商名稱）",
        )

    def test_csv_source_is_said(self):
        s, _ = std_session(self)
        entry = next(e for e in load(s, "lists", "tabs.json")["to_capture"] if e["key"] == "checklist-電子")
        put_csv(self, os.path.join(s, "lists", "raw"), entry["key"], checklist_rows(ITEMS), entry["book_id"], entry["gid"])
        self.assertEqual(call("build_snapshot.py", "--session", s).returncode, 0)
        mk_plan(s)
        self.has(run("plan_render.py", "--session", s).stdout, "電子：由 csv 讀入，看不出隱藏的列")

    def test_blank_cells_of_a_csv_are_listed(self):
        """csv 裡合併的儲存格只有第一格有字：說明或子項目空白的，可能是合併掉的。"""
        import build_snapshot

        s, home = std_session(self, items=[*ITEMS, ("新項目", "")], case_rows=cases_rows([*CASES, ("入口", "搜尋", "", "看搜尋", "找得到")]))
        words = "csv 裡合併的儲存格只有第一格有字，請核對"
        self.assertNotIn(words, "\n".join(self.lines_of(s)))
        tabs = {entry["key"]: entry for entry in load(s, "lists", "tabs.json")["to_capture"]}
        for key, rows in (("checklist-電子", checklist_rows([*ITEMS, ("新項目", "")])), ("cases-甲", cases_rows([*CASES, ("入口", "搜尋", "", "看搜尋", "找得到")]))):
            put_csv(self, os.path.join(s, "lists", "raw"), key, rows, tabs[key]["book_id"], tabs[key]["gid"])
        self.assertEqual(call("build_snapshot.py", "--session", s).returncode, 0)
        self.has("\n".join(self.lines_of(s)), f"電子：說明空白的項目：新項目；{words}", f"test case-甲：子項目空白的項次：4；{words}")

    def lines_of(self, session):
        import plan_render

        mk_plan(session)
        return plan_render.render(session)

    def test_exclusions_show_the_quote_and_prechecks_show_what_they_govern(self):
        def both(es):
            return edit("是否有大廳#1", governs=["電子/測試內容/遊戲入口圖#1"])(
                edit("遊戲動畫#1", will_test=False, skip_reason="tester_excluded", skip_quote="動畫這次不用")(es)
            )

        self.has(self.screen(entries=both), "遊戲動畫：測試人員指定不測「動畫這次不用」", "是否有大廳 → 遊戲入口圖")

    def test_items_left_to_a_case_are_listed_with_the_case(self):
        """對應錯了，那個項目等於沒測，所以要讓測試人員看到。"""
        text = self.screen(dict(providers=[("甲", "電子"), ("丙", "捕魚")]))
        part = text.split("由 test case 判定、不另外測的全檢表項目（請核對）：\n")[1].split("不是每款遊戲都測的")[0]
        self.assertEqual(part, "  - 電子 廠商入口圖：case 1 遊戲入口／遊戲商入口／電腦版：看甲的遊戲商入口\n")
        alone = edit("廠商入口圖#1", own_test=True, derive_from=[], method={"source": "supplement", "text": "看入口圖"})
        self.assertNotIn("由 test case 判定", self.screen(entries=alone))

    def test_cases_tested_only_once_are_listed(self):
        """範圍是 AI 寫的；每款遊戲都要測的 case 寫成只測一次，要讓測試人員看得出來。"""
        head = "不是每款遊戲都測的 test case（請核對）：\n"
        self.assertEqual(self.screen().split(head)[1].split("新項目與補測")[0], "  - case 1 遊戲入口／遊戲商入口／電腦版：看甲的遊戲商入口（整間一次）\n")
        text = self.screen(entries=edit("case/2", scope="entrance"))
        self.assertIn("  - case 2 遊戲入口／遊戲列表／圖與名稱：看 甲 底下每款遊戲（每個入口）\n", text.split(head)[1])
        self.assertNotIn(head, self.screen(entries=edit("case/1", scope="game")))

    def test_how_every_case_is_tested_is_listed(self):
        """要下注的 case 被寫成看一眼就好時，要讓測試人員看得出來。"""
        head, bets = "其他 test case 怎麼測（請核對）：\n", "提到下注，但這一版只看畫面的項目（請核對）：\n"
        text = self.screen()
        listed = text.split(head)[1].splitlines()[:2]
        self.assertEqual([line.split("）：")[0] + "）" for line in listed], ["  - case 1 遊戲入口／遊戲商入口／電腦版：看甲的遊戲商入口（整間一次）", "  - case 2 遊戲入口／遊戲列表／圖與名稱：看 甲 底下每款遊戲（每款遊戲）"])
        self.assertNotIn(bets, text)
        looks = edit("case/3", will_test=True, skip_reason=None, kind="visual", needs=["look"], scope="game", motion=True,
                     method={"source": "case", "text": "看下注按鈕"}, expect="有按鈕", fail_when="沒有按鈕")
        text = self.screen(dict(case_rows=cases_rows([*CASES[:2], (*CASES[2][:4], "轉輪轉動後停止")])), entries=looks)
        self.assertIn("  - case 3 開遊戲並下注／下注／每款遊戲：每款遊戲下一注（每款遊戲、看動畫）：看下注按鈕；未通過：沒有按鈕\n", text.split(head)[1])
        self.assertEqual(text.split(bets)[1].splitlines()[0], "  - case 3 開遊戲並下注／下注／每款遊戲：每款遊戲下一注")
        changed = edit("case/2", method={"source": "supplement", "text": "看圖片"})
        self.assertEqual(self.screen(entries=changed).count("case 2 遊戲入口／遊戲列表／圖與名稱：看 甲 底下每款遊戲"), 1)  # 列在新項目與補測，不再列一次

    def test_rows_taken_as_titles_are_listed(self):
        """漏了項次的 case 會被當成群組標題；確認畫面要看得到，不然這一項就不見了。"""
        base, rest = cases_rows(CASES), [""] * 6
        rows = [*base[:2], ["", "看樣板商有沒有搜尋", *rest], base[2], ["", "遊戲入口", *rest], ["", "只有一項", *rest], base[3]]
        words = "　甲：沒有項次、當成群組標題的列（是一項 case 就在表單補上項次）："
        self.has(self.screen(dict(case_rows=rows)), f"{words}第 3 列「看甲有沒有搜尋」（case 2）、第 5 列「遊戲入口」（跟上一列合併，當成空白列）、第 6 列「只有一項」（case 3）\n",
                 "  - case 2 看甲有沒有搜尋／遊戲入口／遊戲列表／圖與名稱：看 甲 底下每款遊戲")
        self.has(self.screen(dict(case_rows=[base[0], ["", "維護中", *rest], *base[1:]])), "第 2 列「維護中」（case 1～3）")
        self.assertNotIn("群組標題", self.screen())

    def test_names_follow_the_provider_of_each_entry(self):
        self.has(
            self.screen(dict(providers=[("甲", "電子"), ("乙", "捕魚")])),
            "比對前台顯示的甲名稱",
            "比對前台顯示的乙名稱",
            "乙：沒有 test case",
            "  - 電子 金額顯示：這一版還不能測",
            "  - 捕魚 金額顯示：這一版還不能測",
        )
        self.has(self.screen(dict(providers=[("甲", "電子"), ("乙", "電子")])), "比對前台顯示的各間遊戲商名稱")

    def test_changes_since_the_last_confirmed_lists(self):
        s, home = std_session(self)
        mk_plan(s)
        approve(self, s, home)
        self.has(
            self.screen(dict(home=home, items=ITEMS[:4] + [("遊戲動畫", "動畫順暢"), ("新項目", "新的說明")])),
            "全檢表 電子 6 項、事前確認 1 題（讀公版）：跟上次確認的比：新增 1、刪除 0、修改 1\n　說明跟上次不同：遊戲動畫\n",
            "test case 3 項：跟上次確認的比：新增 0、刪除 0、修改 0",
            "  - 新項目（整間一次）：",
        )
        self.has(self.screen(dict(home=home, items=ITEMS[:4])), "這次清單少了：遊戲動畫")
        service, closed = ("客服", "", "", "看樣板商的客服", "看得到"), ("維護", "", "", "看維護中的樣板商", "進不去")
        s, home = std_session(self, case_rows=cases_rows([*CASES, service, closed]))
        mk_plan(s)
        approve(self, s, home)
        text = self.screen(dict(home=home))
        self.has(text, "這次清單少了：上次的 case 4 客服：看甲的客服、上次的 case 5 維護：看維護中的甲\n")
        for absent in ("改過的 test case", "項次不同", "說明跟上次不同"):
            self.assertNotIn(absent, text)
        rewritten = (*CASES[1][:3], "看 樣板商 底下每款遊戲的圖", "圖片正常")
        text = self.screen(dict(home=home, case_rows=cases_rows([CASES[0], rewritten, CASES[2], closed])))  # 中間刪掉一項，後面的往前遞補
        self.has(text, "test case 4 項：跟上次確認的比：新增 0、刪除 1、修改 1，另外 1 項只有項次不同", "這次清單少了：上次的 case 4 客服：看甲的客服\n",
                 "改過的 test case（請核對）：\n  - case 2 遊戲入口／遊戲列表／圖與名稱：看 甲 底下每款遊戲的圖（上次：case 2 遊戲入口／遊戲列表／圖與名稱：看 甲 底下每款遊戲）\n")
        text = self.screen(dict(home=home, case_rows=cases_rows([CASES[0], (*CASES[1][:4], "圖片正常沒有破圖"), CASES[2], service, closed])))
        self.has(text, "test case 5 項：跟上次確認的比：新增 0、刪除 0、修改 1",
                 "改過的 test case（請核對）：\n  - case 2 遊戲入口／遊戲列表／圖與名稱：看 甲 底下每款遊戲（名稱與測試內容跟上次相同，請核對預期結果）\n")

    def test_differences_are_worked_out_again_for_the_screen(self):
        same = {"first_use": False, "added": [], "removed": [], "changed": []}
        text = self.screen(
            dict(book=({"name": "電子", "gid": "11"},), template_items=ITEMS + [("公版新增", "說明")]),
            change=lambda t: t.update(diff={name: same for name in t["diff"]}, vs_template={}),
        )
        self.has(text, "第一次使用這份清單", "跟公版不同：表單少了 公版新增")

    def test_texts_of_the_plan_stay_on_their_own_line(self):
        def two_lines(entries):
            name = edit("廠商名稱#1", method={"source": "supplement", "text": "看名稱\n不會測 0 項"}, fail_when="不同\n  - 另一項")
            return edit("遊戲動畫#1", will_test=False, skip_reason="tester_excluded", skip_quote="{遊戲商}的不用\n需要的分頁都有")(name(entries))

        self.has(self.screen(entries=two_lines), "看名稱 不會測 0 項；未通過：不同 - 另一項\n", "「甲的不用 需要的分頁都有」\n")

    def test_new_provider_lists_every_game(self):
        allg = lambda ps: [{**ps[0], "games": [{"name": f"G{i}", "role": "main"} for i in range(1, 9)] + [{"name": "G8", "role": "second_member"}]}]
        self.has(
            self.screen(dict(mode="new_provider"), providers=allg),
            "按清單測試計畫　新遊戲商",
            "遊戲：全部 8 款：G1、G2、G3、G4、G5、G6、G7、G8　第二個會員：G8",
        )

    def test_refused_for_an_invalid_plan(self):
        s, _ = std_session(self)
        mk_plan(s, platform="MOBILE")
        r = run("plan_render.py", "--session", s)
        self.assertEqual(r.returncode, 1)
        self.assertNotIn("按清單測試計畫", r.stdout)


class Approval(unittest.TestCase):
    H = ("--front-host", "dev-demo.example.com", "--admin-host", "dev-demo-admin.example.com")

    def ok(self):
        s, home = std_session(self)
        mk_plan(s)
        approve(self, s, home)
        return s, home

    def show(self, s, home):
        return run("plan_render.py", "--session", s, env={"CHECKLIST_HOME": home})

    def cli(self, verb, s, *args, home=None, stdin="可以"):
        return run("plan_approve.py", verb, "--session", s, *args, stdin=stdin, env={"CHECKLIST_HOME": home} if home else None)

    def test_check_passes_after_approval(self):
        s, _ = self.ok()
        self.assertEqual(self.cli("check", s, *self.H).returncode, 0)
        rec = load(s, "plan-approval.json")
        self.assertEqual((rec["quote"], rec["book"]), ("可以", {"id": "BOOKPROV0001", "title": "表單"}))

    def test_approval_remembers_the_lists(self):
        _, home = self.ok()
        self.assertIs(snap(std_session(self, home=home)[0])["diff"]["cases"]["first_use"], False)

    def test_supplements_file(self):
        s, home = std_session(self)
        mk_plan(s, entries=edit("遊戲動畫#1", expect="=看\t動畫"))
        approve(self, s, home)
        lines = read_text(os.path.join(s, "supplements.tsv")).splitlines()
        self.assertEqual([l.split("\t")[1] for l in lines], ["全檢表項目", "廠商名稱", "遊戲入口圖", "遊戲動畫"])
        self.assertIn("比對前台顯示的甲名稱", lines[1])
        self.assertEqual(lines[3].split("\t")[3], "'=看 動畫")

    def test_red_samples_for_approve_write_nothing(self):
        def damage(s, home):
            write_text(os.path.join(home, "lists-seen.json"), "{")

        other = ("--front-host", "dev-other.example.com", "--admin-host", "dev-demo-admin.example.com")
        for name, args, words, needle, over, after in (
            ("host_of_another_site", other, "可以", "主機名", {}, None),
            ("empty_quote", self.H, "", "原話", {}, None),
            ("quote_of_an_invisible_character", self.H, "\u200b", "原話", {}, None),
            ("quote_without_a_word", self.H, "…", "原話", {}, None),
            ("invalid_plan", self.H, "可以", "平台只能是 PC", {"platform": "MOBILE"}, None),
            ("damaged_list_file", self.H, "可以", "lists-seen.json", {}, damage),
        ):
            with self.subTest(name):
                s, home = std_session(self)
                mk_plan(s, **over)
                self.show(s, home)
                if after:
                    after(s, home)
                files = lambda: sorted(name for name in os.listdir(s) + os.listdir(home) if name != ".lock")
                before = files()
                r = self.cli("approve", s, *args, home=home, stdin=words)
                self.assertEqual((r.returncode, len(last_json(r)["problems"])), (2, 1))
                self.assertIn(needle, last_json(r)["problems"][0])
                self.assertEqual(files(), before)

    def test_only_the_plan_that_was_shown_can_be_approved(self):
        s, home = std_session(self)
        mk_plan(s)

        def answer():
            r = self.cli("approve", s, *self.H, home=home)
            return r.returncode, ["確認畫面" in p for p in last_json(r).get("problems", [])]

        self.assertEqual(answer(), (2, [True]))  # never shown
        self.show(s, home)
        rewrite(s, lambda p: p["entries"][0].update(expect="改了"), "plan.json")  # an item the screen has no line for
        self.assertEqual(answer(), (2, [True]))
        self.assertFalse(os.path.exists(os.path.join(s, "plan-approval.json")))
        self.show(s, home)
        self.assertEqual(answer(), (0, []))

    def test_a_file_in_use_leaves_the_earlier_approval(self):
        s, home = self.ok()
        self.show(s, home)
        used = os.path.join(s, "supplements.tsv")
        os.remove(used)
        os.mkdir(used)  # cannot be replaced, like a file that is open in a spreadsheet program
        before = read_bytes(os.path.join(s, "plan-approval.json"))
        again = lambda: self.cli("approve", s, *self.H, "--replace", home=home, stdin="改好了，可以")
        r = again()
        self.assertEqual(r.returncode, 2)
        self.assertIn("supplements.tsv", last_json(r)["problems"][0])
        self.assertEqual((read_bytes(os.path.join(s, "plan-approval.json")), jsonl(s, "plan-approval-history.jsonl")), (before, []))
        os.rmdir(used)
        self.assertEqual(again().returncode, 0)
        self.assertEqual(len(jsonl(s, "plan-approval-history.jsonl")), 1)

    def test_lists_count_as_confirmed_only_with_the_approval(self):
        """確認沒有寫成時，重印的畫面還是要列出這次的差異。"""
        s, home = self.ok()
        recapture_cases(self, s, cases_rows([*CASES, ("客服", "", "", "看樣板商的客服", "看得到")]))
        mk_plan(s)
        self.show(s, home)
        used = os.path.join(s, "plan-approval-history.jsonl")
        os.mkdir(used)  # 寫不進去
        before = read_bytes(os.path.join(home, "lists-seen.json"))
        again = lambda: self.cli("approve", s, *self.H, "--replace", home=home)
        self.assertEqual((again().returncode, read_bytes(os.path.join(home, "lists-seen.json"))), (2, before))
        os.rmdir(used)
        self.assertEqual((again().returncode, len(jsonl(used))), (0, 1))
        self.assertNotEqual(read_bytes(os.path.join(home, "lists-seen.json")), before)

    def test_approval_stands_when_the_lists_cannot_be_remembered(self):
        s, home = std_session(self)
        mk_plan(s)
        self.show(s, home)
        with mock.patch("build_snapshot.remember_lists", side_effect=PermissionError(13, "檔案正在使用中", "lists-seen.json")):
            r = call("plan_approve.py", "approve", "--session", s, *self.H, stdin="可以", home=home)
        self.assertEqual((r.returncode, last_json(r)["ok"]), (0, True))
        self.assertIn("沒有記下這次確認過的清單", r.stderr)
        self.assertEqual(self.cli("check", s, *self.H).returncode, 0)

    def test_env_changed_or_gone_before_and_after_the_approval(self):
        s, home = std_session(self)
        mk_plan(s)
        self.show(s, home)
        p = load(s, "session.json")["env_path"]
        text = read_text(p)
        write_text(p, text.replace("member01", "member99"))
        self.assertEqual(self.cli("approve", s, *self.H, home=home).returncode, 2)
        self.assertFalse(os.path.exists(os.path.join(s, "plan-approval.json")))
        s, _ = self.ok()
        os.remove(load(s, "session.json")["env_path"])
        self.assertEqual(last_json(self.cli("check", s, *self.H))["problems"], ["env_changed"])

    def test_second_approval_needs_replace_and_keeps_the_first(self):
        s, home = self.ok()
        self.show(s, home)
        self.assertEqual(self.cli("approve", s, *self.H, home=home, stdin="改好了，可以").returncode, 2)
        self.assertEqual(self.cli("approve", s, *self.H, "--replace", home=home, stdin="改好了，可以").returncode, 0)
        self.assertEqual(jsonl(s, "plan-approval-history.jsonl")[0]["quote"], "可以")

    @unittest.skipUnless(os.name == "nt", "Windows 的路徑才不分大小寫")
    def test_same_folder_in_other_letters(self):
        s, _ = self.ok()
        self.assertEqual(self.cli("check", s.swapcase(), *self.H).returncode, 0)

    def test_red_samples_for_check(self):
        def moved(s):
            d = s + "-copy"
            shutil.copytree(s, d)
            self.addCleanup(shutil.rmtree, d, True)
            return d

        def env(s):
            p = load(s, "session.json")["env_path"]
            t = read_text(p)
            write_text(p, t.replace("member01", "member99"))

        CHANGES = [
            ("plan_changed", lambda s: rewrite(s, lambda p: p["entries"][0].update(expect="改了"), "plan.json")),
            ("config_changed", lambda s: rewrite(s, lambda c: c.update(test_accounts=["someone"]), "config.json")),
            ("snapshot_changed", lambda s: rewrite(s, lambda t: t["cases"]["items"][0].update(expected="改了"), "lists", "test-list.json")),
            ("tabs_changed", lambda s: rewrite(s, lambda t: t.update(to_create=[]), "lists", "tabs.json")),
            ("mode_changed", lambda s: rewrite(s, lambda x: x.update(mode="new_provider"), "session.json")),
            ("book_changed", lambda s: rewrite(s, lambda x: x.update(book={"id": "BOOKOTHER001"}), "session.json")),
            ("env_changed", env),
            ("moved", moved),
            ("games_changed", lambda s: rewrite(s, lambda g: g["games"].append("G9"), "evidence", "games-甲.json")),
            ("games_changed", lambda s: os.remove(os.path.join(s, "evidence", "games-甲.json"))),
        ]
        for code, change in CHANGES:
            with self.subTest(code):
                s, _ = self.ok()
                s2 = change(s) or s
                r = self.cli("check", s2, *self.H)
                self.assertEqual((r.returncode, last_json(r)["problems"]), (1, [code]))
        s, _ = self.ok()
        self.assertEqual(
            last_json(self.cli("check", s, "--front-host", "dev-other.example.com", "--admin-host", "dev-demo-admin.example.com"))["problems"],
            ["host_changed"],
        )
        s, _ = std_session(self)
        mk_plan(s)
        self.assertEqual(last_json(self.cli("check", s))["problems"], ["not_approved"])


if __name__ == "__main__":
    unittest.main()
