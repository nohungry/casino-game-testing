# -*- coding: utf-8 -*-
"""plan_render.py 與 plan_approve.py：確認畫面列出什麼、確認後改了東西會不會被發現。

資料全部是編造的；要驗證的那一次用命令列執行，準備樣本的在同一個行程裡執行，純函式直接呼叫。
"""

import os, sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from checklist_samples import *  # noqa: E402,F403
import plan_approve  # noqa: E402
import plan_render  # noqa: E402
import plan_validate  # noqa: E402
from test_checklist_runs import LOOK, SITE_CASE, few_items, own_parts, with_lists  # noqa: E402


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
            "按清單測試計畫　回歸測試\n每一項通不通過由 AI 看畫面判定，金額由 AI 自己算；下注前後的餘額與未通過的才留截圖\n站點：示範站　前台 dev-demo.example.com　後台 dev-demo-admin.example.com",
            "會員：member01（上層代理 agent01）　第二個會員：member02（上層代理 agent01）\n",
            "\n甲（電子）主要入口 9001/1（開啟）　其他入口：8002/1（開啟）\n",
            "遊戲：G1、G2、G3、G4、G5　替補：G6、G7　第二個會員：G8\n",
            "結果會填進表單「表單」，全檢表只填 PC 欄\n　表單沒有、要從公版複製過去的分頁：電子遊戲、測試案例-甲、投注紀錄\n　確定的 Bug 會直接登記在 Buglist，截圖不上傳",
            "全檢表 電子 5 項、事前確認 1 題（讀公版）：第一次使用這份清單，請核對項數",
            "test case 3 項：第一次使用這份清單",
            "甲：讀公版，「樣板商」換成「甲」共 3 處",
            "不會測 2 項：",
            "金額顯示：要在別的站測，另外開一次",
            "\n這次不下注\n這次不改後台設定\n",
            "\n打不開時換成替補，看的是這一項的結果（請核對）：遊戲入口圖\n",
            "\n事前確認沒有寫管哪些項目的（請核對）：是否有大廳\n",
            "  - 廠商名稱（整間一次；文字比對）：比對前台顯示的甲名稱與後台的遊戲商名稱；未通過：",
            "  - 遊戲動畫（每款遊戲、看動畫）：看畫面；未通過：",
        )
        for n in ("跟公版不同", "沒有使用", "隱藏的列", "寫法不同", "由 csv 讀入", "沒有這間遊戲商的欄位", "這次清單少了", "不能填無此功能", "這一版", "只測這",
                  "提到", "結果欄", "主要會員也測", "程式", *plan_validate.TO_CHECK.values()):
            self.assertNotIn(n, out)

    def test_the_mobile_version_says_what_is_filled(self):
        s, home = std_session(self)
        rewrite(s, lambda info: info.update(platform="MOBILE"), "session.json")
        mk_plan(s, platform="MOBILE")
        out = run("plan_render.py", "--session", s, env={"CHECKLIST_HOME": home}).stdout.replace("\r\n", "\n")
        self.has(out, "後台 dev-demo-admin.example.com　平台：手機版\n", "結果會填進表單「表單」，全檢表只填 MOBILE 欄，測試案例分頁不填\n")
        self.assertNotIn("PC 欄", out)

    def test_the_main_entrance_is_shown_with_its_state(self):
        """選到關閉的入口當主要入口，整次都測錯地方。"""
        entrance = lambda name, state, main: {"id": name, "state": state, "main": main}
        shown = lambda *entrances: self.screen(providers=lambda ps: [{**ps[0], "entrances": list(entrances)}])
        self.has(shown(entrance("9001/1", "關閉", True), entrance("9002/1", "開啟", False), entrance("9003/1", "維護", False)),
                 "\n甲（電子）主要入口 9001/1（關閉）　其他入口：9002/1（開啟）、9003/1（維護）\n")
        self.has(shown(entrance("9001/1", "開啟", True)), "\n甲（電子）主要入口 9001/1（開啟）\n")

    def test_which_item_decides_that_a_game_does_not_open(self):
        """標錯了，會因為別的項目未通過就換掉一款遊戲。"""
        words = "打不開時換成替補，看的是這一項的結果（請核對）："
        wrong = lambda es: edit("遊戲動畫#1", is_launch=True)(edit("遊戲入口圖#1", is_launch=False)(es))
        self.assertIn(f"\n{words}遊戲動畫\n", self.screen(entries=wrong))
        alone = lambda ps: [{**ps[0], "games": [game for game in ps[0]["games"] if game["role"] != "backup"]}]
        self.assertNotIn(words, self.screen(providers=alone))  # 沒有替補，不會換
        self.assertIn(f"\n{words}電子 遊戲入口圖、捕魚 遊戲入口圖\n", self.screen(dict(providers=[("甲", "電子"), ("乙", "捕魚")])))

    def test_the_case_tab_without_a_column_for_this_site(self):
        tabs = dict(book=({"name": "Buglist", "gid": "14"}, {"name": "測試案例", "gid": "15"}))
        line = "　甲：test case 分頁沒有「示範站」的結果欄，會新增一欄；現在有的是：別的站\n"
        self.assertIn(line, self.screen(dict(tabs, case_rows=cases_rows(CASES, sites=("別的站",)))))
        self.assertNotIn("結果欄", self.screen(dict(tabs, case_rows=cases_rows(CASES, sites=("別的站", " 示範站")))))
        self.assertNotIn("結果欄", self.screen(dict(case_rows=cases_rows(CASES, sites=("別的站",)))))  # 從公版複製過去的，欄位會改成這一站

    def test_workbook_with_its_own_tabs(self):
        own = dict(
            book=({"name": "電子", "gid": "11"}, {"name": "測試案例", "gid": "15"}, {"name": "測試案例-丙", "gid": "16"}, {"name": "電子（舊）", "gid": "17"}),
            columns=["乙"],
            nums=list(range(1, 9)) + list(range(11, 20)),
            template_items=ITEMS + [("公版新增", "說明")],
        )
        self.has(
            self.screen(own),
            "要從公版複製過去的分頁：Buglist、投注紀錄\n",
            "沒有使用：測試案例-丙",
            "表單裡這次沒有用到的分頁：電子（舊）",
            "（讀表單）",
            "跟公版不同：表單少了 公版新增",
            "全檢表「電子」分頁裡沒有這間遊戲商的欄位，會新增：甲",
            "隱藏的列（不算項目）：電子 第 9、10 列",
            "甲：讀表單分頁「測試案例」，還留著公版的名稱「樣板商」3 處，已當成「甲」",
        )
        named = {**own, "case_rows": cases_rows([("入口", "", "", "看甲的入口", "有入口")])}  # 表單裡直接寫這間遊戲商的名稱
        self.assertIn("　甲：讀表單分頁「測試案例」\n", self.screen(named))
        other = {**own, "case_rows": cases_rows([("入口", "", "", "看 丁 的入口", "有 樣板 商 入口")])}
        self.has(self.screen(other), "裡面沒有「甲」也沒有「樣板商」，請確認不是別間的", "還有 1 處寫法不同、沒有換：case 1「")

    def test_where_the_bugs_go(self):
        no_buglist = re.sub("TEMPLATE_BUGLIST=.*", "TEMPLATE_BUGLIST=none", GOOD_ENV)
        known, images, unknown = "確定的 Bug 會直接登記在 Buglist，", "截圖上傳到設定檔寫的雲端資料夾", "表單沒有 Buglist，設定檔也沒有寫公版：Bug 只列在報告，不登記"
        for name, kw, there, absent in (
            ("own_tab", dict(env_text=no_buglist), known, unknown),
            ("from_the_template", dict(book=ONE_TAB), known, unknown),
            ("nowhere", dict(env_text=no_buglist, book=ONE_TAB), unknown, known),
            ("with_a_folder_for_images", dict(images="https://drive.google.com/drive/folders/FOLDER0001"), known + images, "截圖不上傳"),
        ):
            with self.subTest(name):
                out = self.screen(kw)
                self.assertIn(there, out)
                self.assertNotIn(absent, out)

    def test_nowhere_to_write_the_bets(self):
        import checklist_samples

        line = "　表單與公版都沒有投注紀錄的分頁：這次不填投注紀錄\n"
        self.assertNotIn(line, self.screen())
        with mock.patch.object(checklist_samples, "TMPL", [tab for tab in TMPL if tab["name"] != "投注記錄"]):
            self.assertIn(line, self.screen())

    def test_only_the_chosen_items(self):
        launch, name = "電子/測試內容/遊戲入口圖#1", "電子/測試內容/廠商名稱#1"
        self.has(self.screen(only=[name, launch]), "只測這 3 項，清單的其他 6 項不在這次範圍：\n  - 廠商名稱\n  - 遊戲入口圖\n  - case 2 遊戲入口／遊戲列表／圖與名稱：看 甲 底下每款遊戲（用來判定上面的項目）\n結果會填進")

    BET = ("下注：AI 照畫面下注；下注前後的餘額、贏分、注單由 AI 讀出來自己算，寫在結果；下注前後的餘額留截圖\n"
           "　　　投注額由 AI 照規則選：每款遊戲先下最低的，再選幾種別款遊戲還沒下過的；同一間遊戲商的遊戲合起來，每一種都要下過（含最高）\n"
           "　　　贏與輸都要看到：最低的投注額最多再下 20 局\n"
           "　　　遊戲裡有「購買免費遊戲」的，要測的每一款遊戲買一次並玩完\n"
           "　　　遊戲內的紀錄在下注 1.5 小時以後還沒出現的，再下一注確認\n")

    def test_who_and_whether_money_is_bet(self):
        """下注那一段寫的是 AI 怎麼下、金額誰算；程式不抽投注額、不核對，畫面上不能再這樣寫。"""
        second = "　　　第二個會員只下最低的投注額\n"
        tested = lambda **kw: edit("金額顯示#1", will_test=True, skip_reason=None, **kw)
        out = self.screen(entries=tested())
        self.has(out, f"\n{self.BET}{second}這次不改後台設定\n")
        for gone in ("這次不下注", "隨機抽", "程式", "超過餘額", "照一般下注核對"):
            self.assertNotIn(gone, out)
        out = self.screen(entries=tested(), members=[{"name": "member01", "role": "main", "agent": None}])
        self.has(out, "會員：member01　第二個會員：沒有\n", "　替補：G6、G7\n", f"\n{self.BET}這次不改後台設定\n")
        self.assertNotIn("第二個會員只下", out)
        self.has(self.screen(entries=tested(kind="visual")), self.BET)  # 要不要下注只看計畫寫的 needs，不看種類
        self.assertIn("\n這次不下注\n", self.screen(entries=tested(needs=["look"])))

    def test_bets_placed_only_once_are_said(self):
        """要下注的項目沒有一項是每款遊戲都測的，前面卻寫每款遊戲都會下：要說出不是每款都下得到。計畫不會因此被擋下。"""
        line = f"　　　甲{plan_validate.TO_CHECK['bets_once']}（請核對）\n"
        tested = lambda **kw: edit("金額顯示#1", will_test=True, skip_reason=None, **kw)
        self.assertIn(self.BET + line, self.screen(entries=tested(scope="provider")))
        self.assertNotIn(line, self.screen(entries=tested()))
        both = lambda es: edit("case/3", will_test=True, skip_reason=None)(tested(scope="provider")(es))
        self.assertNotIn(line, self.screen(entries=both))  # 另外有一項是每款遊戲都測的
        self.assertIn(line, self.screen(entries=tested(scope="provider", kind="visual")))  # 只看 needs：種類寫成目視也一樣
        every = lambda ps: [{**ps[0], "games": [{"name": f"G{n}", "role": "main"} for n in range(1, 9)] + [{"name": "G8", "role": "second_member"}]}]
        self.assertIn(line, self.screen(dict(mode="new_provider"), providers=every, entries=tested(scope="provider")))  # 新遊戲商原本會被擋下，現在印得出來

    def test_a_second_member_without_an_item_is_said(self):
        """第二個會員的遊戲由逐款遊戲測、要下注的項目測，或由寫明要用他的項目測；一項都沒有，就等於沒有測。"""
        line, second = "　　　第二個會員沒有要測的項目：要下注的沒有一項是每款遊戲都測的，也沒有一項寫要用第二個會員（請核對）\n", "　　　第二個會員只下最低的投注額\n"
        tested = lambda **kw: edit("金額顯示#1", will_test=True, skip_reason=None, **kw)
        for name, kw, wanted in (
            ("every_game", {}, second),
            ("every_game_whatever_the_kind", dict(kind="visual"), second),
            ("once", dict(scope="provider"), line),
            ("every_entrance", dict(scope="entrance"), line),
            ("whole_provider_by_him", dict(scope="provider", needs=["look", "bet", "second_account"]), second),
        ):
            with self.subTest(name):
                text = self.screen(entries=tested(**kw))
                self.assertEqual([each in text for each in (line, second)], [wanted == line, wanted == second])
        left = edit("金額顯示#1", will_test=True, skip_reason=None, own_test=False, derive_from=["case/1"], method={"source": "case", "text": "照 test case"})
        self.assertIn(line, self.screen(entries=left))  # 只由 case 判定的，它自己寫的範圍與下注沒有人照著做

    def test_what_the_ai_does_for_an_item_is_listed(self):
        """每一項後面的括號：範圍、AI 要做的事（照計畫寫的 needs）、要不要看動畫，以及種類的說法。看畫面每一項都要，不另外寫。"""
        both = lambda es: edit("廠商名稱#1", kind="report_total", needs=["look", "reports"])(edit("金額顯示#1", will_test=True, skip_reason=None)(es))
        out = self.screen(entries=both)
        self.has(out, "  - 廠商名稱（整間一次、讀報表；報表合計）：", "  - 金額顯示（每款遊戲、下注；下注金額）：", "  - 遊戲動畫（每款遊戲、看動畫）：", "  - 遊戲入口圖（每款遊戲）：")
        for gone in ("也看畫面", "扣款與派彩", "看畫面、", "、看畫面"):
            self.assertNotIn(gone, out)
        self.has(self.screen(entries=edit("遊戲入口圖#1", needs=["look", "mobile"])), "  - 遊戲入口圖（每款遊戲、看手機版畫面）：")
        everything = edit("金額顯示#1", will_test=True, skip_reason=None, kind="visual", motion=True, needs=["activity", "settings", "second_account", "reports", "bet", "mobile", "look"])
        self.has(self.screen(entries=everything), "  - 金額顯示（每款遊戲、看手機版畫面、下注、讀報表、用第二個會員、改後台設定、站上要有活動、看動畫）：看畫面；未通過：")

    def test_settings_that_will_change_are_listed_one_by_one(self):
        """設定照計畫寫的印：哪一頁（page）、改成什麼與怎麼改回（to）。程式不比對後台的頁面，寫得對不對由測試人員在這裡看。"""
        member = dict(level="member", target="member01")
        prepare = dict(timing="prepare", items=[])
        out = self.screen(settings=[
            setting(page="遊戲維護", to="新增一筆緊急維護（狀態：開），測完刪掉那一筆"),
            setting(id="S2", setting="bet_ban", page="會員管理＞編輯會員", to="禁止下注改成開，最後改回關", **member, **prepare),
            setting(id="S3", setting="credit", page="會員管理＞額度增減", to="扣除 1,950.5，測完加回", **member),
            setting(id="S4", setting="credit", page="會員管理＞額度增減", to="增加 1,000，不收回", **member, **prepare),
            setting(id="S5", setting="provider_switch", level="agent", target="agent01", page="代理管理\n遊戲商開關", to="{遊戲商}改成關，\n測完改回開", affects=["member02", "member09"]),
            setting(id="S6", setting="hall_switch", target="8002/1", page="遊戲館管理", to="8002/1 的狀態改成關、備註改成「測試」，測完改回"),
            setting(id="S7", setting="bill_delete", level="bill", target=None, page="注單管理", to="刪除這次自己下的一張注單，看過報表再恢復"),
        ])
        listed = out.split("\n這次不下注\n")[1].split("打不開時換成替補")[0]  # 只改設定、沒有項目要下注的，不會另外下注
        self.assertEqual(listed, """會改的後台設定（準備）：整個測試期間都改著，最後改回
  - S2 禁止下注（甲，會員 member01）：在「會員管理＞編輯會員」頁：禁止下注改成開，最後改回關
  - S4 額度增減（甲，會員 member01）：在「會員管理＞額度增減」頁：增加 1,000，不收回
會改的後台設定（測試）：測完那幾項馬上改回
  - S1 緊急維護（甲，入口 9001/1）：在「遊戲維護」頁：新增一筆緊急維護（狀態：開），測完刪掉那一筆；為了測 遊戲動畫
　　　同站的其他人也會受影響
  - S3 額度增減（甲，會員 member01）：在「會員管理＞額度增減」頁：扣除 1,950.5，測完加回；為了測 遊戲動畫
  - S5 遊戲商開關（甲，代理 agent01）：在「代理管理 遊戲商開關」頁：甲改成關， 測完改回開；為了測 遊戲動畫
　　　不在 TEST_ACCOUNTS、也會受影響的帳號：member02、member09（這個代理底下各層的都要列，請核對）
  - S6 遊戲館開關（甲，入口 8002/1）：在「遊戲館管理」頁：8002/1 的狀態改成關、備註改成「測試」，測完改回；為了測 遊戲動畫
　　　同站的其他人也會受影響
  - S7 刪除並恢復注單（甲）：在「注單管理」頁：刪除這次自己下的一張注單，看過報表再恢復；為了測 遊戲動畫
""")
        for gone in ("最多改", "改回空白", "只下一注", "程式"):
            self.assertNotIn(gone, out)

    def test_settings_written_in_an_unusual_way_are_said(self):
        """設定寫得不尋常的（plan_validate.to_check）不擋，印在那一筆底下請測試人員核對；寫得尋常的不印。"""
        doubt = lambda code, *names: f"　　　{plan_validate.TO_CHECK[code]}{'：' + '、'.join(names) if names else ''}（請核對）"
        site, member = dict(page="遊戲館管理", to="狀態改成關，測完改回開"), dict(level="member", target="member01", page="會員管理", to="禁止下注改成開，測完改回關")
        text = self.screen(settings=[
            setting(setting="hall_switch", timing="prepare", items=[], **site),
            setting(id="S2", setting="bet_ban", items=[], **member),
            setting(id="S3", setting="bet_ban", items=["電子/測試內容/金額顯示#1", "電子/測試內容/廠商名稱#1"], **member),
            setting(id="S4", setting="provider_switch", level="agent", target="agent01", page="代理管理", to="甲改成關，測完改回開", items=[]),
        ], entries=lambda es: es)
        parts = dict(zip(("S1", "S2", "S3", "S4"), (part.splitlines() for part in re.split(r"\n  - S\d ", text.split("打不開時換成替補")[0])[1:])))
        self.assertIn(doubt("setting_prepare_site"), parts["S1"])  # 整站的寫成整個測試期間都改著：原本會擋下
        self.assertIn(doubt("setting_no_items"), parts["S2"])
        self.assertIn(doubt("setting_items_not_tested", "金額顯示", "廠商名稱"), parts["S3"])  # 一項不會測，一項沒有寫需要改設定；印的是名稱，不是識別碼
        self.assertIn(doubt("setting_affects_missing", "member02"), parts["S4"])  # 他就在這個代理底下，不在 TEST_ACCOUNTS
        self.assertEqual({name: sum("（請核對）" in line for line in part) for name, part in parts.items()}, {"S1": 1, "S2": 1, "S3": 1, "S4": 3})  # 各印在自己那一筆底下
        usual = self.screen(settings=[setting(**site), setting(id="S2", setting="bet_ban", **member)])
        for code in ("setting_prepare_site", "setting_no_items", "setting_items_not_tested", "setting_affects_missing", "setting_missing"):
            self.assertNotIn(plan_validate.TO_CHECK[code], usual)

    def test_an_item_that_needs_a_setting_without_one_is_said(self):
        """需要改後台設定、卻沒有一筆設定是為了它的項目：原本會擋下，現在列在設定的最後，連同是哪幾間遊戲商沒有。"""
        head = f"{plan_validate.TO_CHECK['setting_missing']}（請核對）：\n"
        needs = edit("遊戲動畫#1", needs=["look", "settings"])
        self.assertIn(f"\n這次不改後台設定\n{head}  - 遊戲動畫（甲）\n打不開時換成替補", self.screen(entries=needs))
        listed = self.screen(settings=[setting(items=["電子/測試內容/遊戲動畫#1"])])
        self.assertNotIn(head, listed)
        two = dict(providers=[("甲", "電子"), ("乙", "電子")])
        text = self.screen(two, settings=[setting(items=["電子/測試內容/遊戲動畫#1"])])  # 只有甲有一筆
        self.assertIn(f"{head}  - 遊戲動畫（乙）\n", text)

    def test_whatever_the_plan_checker_wants_checked_is_printed(self):
        """plan_validate.to_check() 之後多了別種要核對的事，畫面上也印得出來，不會沒有人看到。"""
        s, _ = std_session(self)
        mk_plan(s, settings=[setting()])
        made = dict(code="made_up", names=[], text="")
        more = [dict(made, about="provider", id="甲", names=["G1"]), dict(made, about="setting", id="S1"), dict(made, about="entry", id="電子/測試內容/廠商名稱#1")]
        with mock.patch.dict(plan_validate.TO_CHECK, {"made_up": "編出來的一種"}), mock.patch("plan_validate.to_check", return_value=more):
            lines = plan_render.render(s)
        self.assertEqual([line for line in lines if "編出來的一種" in line],
                         ["　　　編出來的一種（請核對）", "甲：編出來的一種：G1（請核對）", "廠商名稱：編出來的一種（請核對）"])  # 關於一筆設定的印在那一筆底下
        self.assertEqual([line for line in plan_render.render(s) if "編出來的一種" in line], [])

    def test_who_is_under_the_agent_is_for_the_tester_to_check(self):
        """程式只知道每個會員的上一層代理，看不出更上面的：不能說「沒有」別的帳號，也不能說測的會員一定在底下。"""
        everyone = GOOD_ENV.replace("TEST_ACCOUNTS=member01,agent01", "TEST_ACCOUNTS=member01,member02,agent01")
        switch = setting(setting="provider_switch", level="agent", target="agent01", page="代理管理", to="甲改成關，測完改回開")
        none, under = "　　　計畫沒有列出其他會受影響的帳號：這個代理底下各層有 TEST_ACCOUNTS 以外的帳號就要列（請核對）\n", "請核對他在不在 agent01 底下，在底下才會受影響\n"
        missing = f"　　　{plan_validate.TO_CHECK['setting_affects_missing']}：member02（請核對）\n"
        text = self.screen(dict(env_text=everyone), settings=[switch])
        self.has(text, none)
        self.assertNotIn(under, text)
        self.assertNotIn(missing, text)
        self.assertIn(none + missing, self.screen(settings=[switch]))  # member02 不在 TEST_ACCOUNTS：原本要列進 affects 才能過，現在印出來請核對
        self.assertNotIn(missing, self.screen(settings=[{**switch, "affects": ["member02"]}]))
        member = lambda name, role, agent: {"name": name, "role": role, "agent": agent}
        members = [member("member01", "main", "agent02"), member("member02", "second", None)]
        self.has(self.screen(dict(env_text=everyone), settings=[switch], members=members),
                 f"　　　member01 的上層代理是 agent02，不是 agent01：{under}", f"　　　member02 沒有寫上層代理：{under}")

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
        self.assertEqual(part, "  - 電子 廠商入口圖：case 1 遊戲入口／遊戲商入口／電腦版：看甲的遊戲商入口（整間一次；目視）\n")
        alone = edit("廠商入口圖#1", own_test=True, derive_from=[], method={"source": "supplement", "text": "看入口圖"})
        self.assertNotIn("由 test case 判定", self.screen(entries=alone))

    def test_an_item_left_to_a_case_is_shown_as_the_case_tests_it(self):
        """只由 case 判定的，算數的是 case 怎麼測；項目自己寫的範圍、種類沒有作用，不能印成會那樣測。"""
        bets = edit("case/3", will_test=True, skip_reason=None)
        left = edit("金額顯示#1", own_test=False, derive_from=["case/3", "case/2"], method={"source": "case", "text": "照 test case"}, will_test=True, skip_reason=None, scope="provider")
        text = self.screen(entries=lambda es: left(bets(es)))
        self.has(text, "  - 金額顯示：case 3 開遊戲並下注／下注／每款遊戲：每款遊戲下一注（每款遊戲、下注；下注金額）、"
                       "case 2 遊戲入口／遊戲列表／圖與名稱：看 甲 底下每款遊戲（每款遊戲；目視）\n")
        self.assertEqual(text.count("  - 金額顯示"), 1)
        s, home = std_session(self)
        mk_plan(s)
        approve(self, s, home)
        changed = dict(home=home, items=[*ITEMS[:3], ("金額顯示", "可正確顯示金額與派彩"), ITEMS[4]])
        self.has(self.screen(changed, entries=lambda es: left(bets(es))), "新項目與補測（請特別看）：\n", "\n  - 金額顯示：由 test case 判定，見上面\n")

    def test_cases_tested_only_once_are_listed(self):
        """範圍是 AI 寫的；每款遊戲都要測的 case 寫成只測一次，要讓測試人員看得出來。"""
        head = "不是每款遊戲都測的 test case（請核對）：\n"
        self.assertEqual(self.screen().split(head)[1].split("新項目與補測")[0], "  - case 1 遊戲入口／遊戲商入口／電腦版：看甲的遊戲商入口（整間一次）\n")
        text = self.screen(entries=edit("case/2", scope="entrance"))
        self.assertIn("  - case 2 遊戲入口／遊戲列表／圖與名稱：看 甲 底下每款遊戲（每個入口）\n", text.split(head)[1])
        self.assertNotIn(head, self.screen(entries=edit("case/1", scope="game")))

    def test_how_every_case_is_tested_is_listed(self):
        """要下注的 case 被寫成看一眼就好時，要讓測試人員看得出來。"""
        head, bets = "其他 test case 怎麼測（請核對）：\n", "提到下注，但計畫沒有要下注的項目（請核對）：\n"
        text = self.screen()
        listed = text.split(head)[1].splitlines()[:2]
        self.assertEqual([line.split("）：")[0] + "）" for line in listed], ["  - case 1 遊戲入口／遊戲商入口／電腦版：看甲的遊戲商入口（整間一次）", "  - case 2 遊戲入口／遊戲列表／圖與名稱：看 甲 底下每款遊戲（每款遊戲）"])
        self.assertNotIn(bets, text)
        looks = edit("case/3", will_test=True, skip_reason=None, kind="visual", needs=["look"], scope="game", motion=True,
                     method={"source": "case", "text": "看下注按鈕"}, expect="有按鈕", fail_when="沒有按鈕")
        text = self.screen(dict(case_rows=cases_rows([*CASES[:2], (*CASES[2][:4], "轉輪轉動後停止")])), entries=looks)
        self.assertIn("  - case 3 開遊戲並下注／下注／每款遊戲：每款遊戲下一注（每款遊戲、看動畫）：看下注按鈕；未通過：沒有按鈕\n", text.split(head)[1])
        self.assertEqual(text.split(bets)[1].splitlines()[0], "  - case 3 開遊戲並下注／下注／每款遊戲：每款遊戲下一注")
        look = dict(will_test=True, skip_reason=None, scope="game")
        words = dict(case_rows=cases_rows([*CASES[:2], (*CASES[2][:4], "轉輪轉動後停止")]))
        # 只看計畫寫的 needs，不看種類：寫了要下注就不列（原本種類是目視的照樣列）；種類寫下注金額、needs 卻沒有下注的照樣列（原本會擋下）
        self.assertNotIn(bets, self.screen(words, entries=edit("case/3", **look, kind="visual", needs=["look", "bet"])))
        self.assertNotIn(bets, self.screen(words, entries=edit("case/3", will_test=True, skip_reason=None)))
        self.assertIn(bets + "  - case 3 ", self.screen(words, entries=edit("case/3", **look, kind="money", needs=["look"])))
        self.assertIn(bets + "  - case 3 ", self.screen(words, entries=edit("case/3", **look, kind="flow", needs=["look"])))
        self.assertIn(bets + "  - 廠商名稱\n", self.screen(dict(items=[ITEMS[0], ("廠商名稱", "下注頁的名稱相同"), *ITEMS[2:]])))  # 比對文字也一樣
        # 只由 case 判定的項目，看判定它的那幾個 case：沒有一個要下注才列
        moving = dict(items=[*ITEMS[:4], ("遊戲動畫", "投注時動畫有在動")])
        by_case = lambda *cases: edit("遊戲動畫#1", own_test=False, derive_from=list(cases), method={"source": "case", "text": "照 test case"})
        self.assertIn(bets + "  - 遊戲動畫\n", self.screen(moving, entries=by_case("case/2")))
        tested = edit("case/3", will_test=True, skip_reason=None)
        self.assertNotIn(bets, self.screen(moving, entries=lambda es: by_case("case/2", "case/3")(tested(es))))
        changed = edit("case/2", method={"source": "supplement", "text": "看圖片"})
        self.assertEqual(self.screen(entries=changed).count("case 2 遊戲入口／遊戲列表／圖與名稱：看 甲 底下每款遊戲"), 1)  # 列在新項目與補測，不再列一次

    TOO_LIGHT = {"bet": "提到下注，但計畫沒有要下注的項目（請核對）：\n", "setting": "提到禁止、關閉、維護這類設定，但計畫沒有要改設定的項目（請核對）：\n",
                 "report": "提到報表、反水、歷史紀錄，但計畫沒有要讀報表的項目（請核對）：\n", "motion": "提到動畫、視訊，但計畫沒有寫要看動畫的項目（請核對）：\n",
                 "mobile": "提到手機，但看的是電腦版的項目（請核對）：\n"}

    def test_items_that_may_be_tested_too_lightly_are_listed(self):
        """文字提到要下注、改設定、讀報表、看動畫、看手機版，計畫卻沒有要做：可能只看了一眼，列出來請測試人員核對。

        只看計畫寫的 needs 與 motion，不看檢查種類。每一個樣本的計畫都通過檢查：維護、禁玩這類字原本會擋下，現在只列出來。
        """
        said = self.TOO_LIGHT
        for name, item, plan, wanted in (
            ("限制對押", "正確阻擋", {}, ["setting"]),
            ("關閉聊天室", "進不去", {}, ["setting"]),
            ("聊天室開關", "關掉以後進不去", dict(kind="flow"), ["setting"]),
            ("年齡提示", "看得到未成年禁止進入的圖示", {}, ["setting"]),
            ("維護中開啟遊戲", "正確提示", {}, ["setting"]),
            ("關閉遊戲館", "正確提示", {}, ["setting"]),
            ("禁玩", "正確提示", {}, ["setting"]),
            ("峰頂值", "正確提示", {}, ["setting"]),
            ("上限", "設定餘額上限以後進不去", {}, ["setting"]),
            ("贈禮開關", "正確提示", {}, ["setting"]),
            ("禁止投注", "正確提示", {}, ["bet", "setting"]),
            ("不能玩", "設定禁止下注以後進不去", {}, ["bet", "setting"]),
            ("拆帳的數字", "統計正確", {}, ["report"]),
            ("反水", "計算正確", {}, ["report"]),
            ("錢包歷史", "顯示正確", {}, ["report"]),
            ("遊戲視訊", "看得到", {}, ["motion"]),
            ("手機版入口", "圖片正常", {}, ["mobile"]),
            ("手機版派彩", "正確", dict(kind="money", needs=["look", "bet"]), ["mobile"]),
            ("觀戰", "禁止進入", dict(needs=["look", "settings"]), []),
            ("維護中開啟遊戲", "正確提示", dict(needs=["look", "settings"]), []),
            ("禁止投注", "正確提示", dict(needs=["look", "bet", "settings"]), []),
            ("統計報表", "看得到兩層代理", dict(needs=["look", "reports"]), []),
            ("遊戲視訊", "看得到", dict(motion=True), []),
            ("手機版入口", "圖片正常", dict(needs=["look", "mobile"]), []),
            ("反水", "計算正確", dict(kind="report_total"), ["report"]),  # 種類寫了報表合計，needs 沒有寫要讀報表
            ("觀戰", "禁止進入", dict(kind="blocked"), ["setting"]),
            ("統計報表", "看得到兩層代理", dict(kind="visual", needs=["look", "reports"]), []),  # 種類寫目視，needs 有寫
            ("派彩", "可正確增加額度", {}, []),  # 金額的字眼不列：金額由 AI 看畫面自己算
            ("購買遊戲", "可正確扣除額度", dict(kind="money", needs=["look", "bet"]), []),
            ("關閉聊天室", "進不去", dict(will_test=False, skip_reason="other_site"), []),
        ):
            with self.subTest(name, plan=plan):
                text = self.screen(dict(items=[*ITEMS, (name, item)]), entries=edit(f"{name}#1", **plan))
                self.assertEqual([key for key, words in said.items() if words + f"  - {name}\n" in text], wanted)

    def test_an_item_left_to_cases_is_too_light_when_none_of_them_does_it(self):
        """只由 case 判定的項目，看的是判定它的那幾個 case：沒有一個要改設定才列。這種寫法原本會擋下（維護這類字）。"""
        said, chat = self.TOO_LIGHT["setting"], dict(items=[*ITEMS, ("維護時的聊天室", "進不去")])
        by_case = lambda *cases: edit("維護時的聊天室#1", own_test=False, derive_from=list(cases), needs=["look", "settings"], method={"source": "case", "text": "照 test case"})
        self.assertIn(said + "  - 維護時的聊天室\n", self.screen(chat, entries=by_case("case/1", "case/2")))  # 它自己寫的 needs 沒有人照著做
        one_does = lambda es: edit("case/2", needs=["look", "settings"])(by_case("case/1", "case/2")(es))
        self.assertNotIn(said, self.screen(chat, entries=one_does))
        self.assertNotIn(said, self.screen(dict(prechecks=(("是否有維護公告", "說明"), ("是否有阻擋對押", "說明")))))  # 事前確認問的是有沒有

    def test_what_the_plan_checker_found_is_listed_with_the_words_of_the_screen(self):
        """plan_validate.to_check() 說「提到要改設定的字、卻沒有要改」的項目，跟畫面自己找的（禁止、關閉這類字）列在同一個標題底下。"""
        names = ("維護中開啟遊戲", "禁玩", "年齡提示")
        s, home = std_session(self, items=[*ITEMS, *((name, "正確提示") for name in names[:2]), (names[2], "看得到未成年禁止進入的圖示")])
        mk_plan(s)
        found = [each["id"].split("/")[-1][:-2] for each in plan_validate.to_check(s) if each["code"] == "setting_not_planned"]
        self.assertEqual(found, list(names[:2]))  # 「禁止」不在它的字裡
        text = "\n".join(plan_render.render(s))
        self.assertIn(self.TOO_LIGHT["setting"] + "".join(f"  - {name}\n" for name in names), text)
        self.assertEqual(text.count("  - 禁玩\n"), 1)  # 兩邊都找到的只列一次
        other = [dict(code="setting_not_planned", about="entry", id="電子/測試內容/廠商名稱#1", names=["編的字"], text="")]
        with mock.patch("plan_validate.to_check", return_value=other):  # 它找到、畫面的字沒有的，也列
            self.assertIn(self.TOO_LIGHT["setting"] + "  - 廠商名稱\n", "\n".join(plan_render.render(s)))

    def test_rows_taken_as_titles_are_listed(self):
        """漏了項次的 case 會被當成群組標題；確認畫面要看得到，不然這一項就不見了。"""
        base, rest = cases_rows(CASES), [""] * 6
        rows = [*base[:2], ["", "看樣板商有沒有搜尋", *rest], base[2], ["", "遊戲入口", *rest], ["", "只有一項", *rest], base[3]]
        words = "　甲：沒有項次、當成群組標題的列（是一項 case 就在表單補上項次）："
        self.has(self.screen(dict(case_rows=rows)), f"{words}第 3 列「看甲有沒有搜尋」（case 2）、第 5 列「遊戲入口」（跟上一列合併，當成空白列）、第 6 列「只有一項」（case 3）\n",
                 "  - case 2 看甲有沒有搜尋／遊戲入口／遊戲列表／圖與名稱：看 甲 底下每款遊戲")
        self.has(self.screen(dict(case_rows=[base[0], ["", "活動期間", *rest], *base[1:]])), "第 2 列「活動期間」（case 1～3）")
        self.assertNotIn("群組標題", self.screen())

    def test_names_follow_the_provider_of_each_entry(self):
        self.has(
            self.screen(dict(providers=[("甲", "電子"), ("乙", "捕魚")])),
            "比對前台顯示的甲名稱",
            "比對前台顯示的乙名稱",
            "乙：沒有 test case",
            "  - 電子 金額顯示：要在別的站測，另外開一次",
            "  - 捕魚 金額顯示：要在別的站測，另外開一次",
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
        service, closed = ("客服", "", "", "看樣板商的客服", "看得到"), ("停用", "", "", "看停用的樣板商", "進不去")
        s, home = std_session(self, case_rows=cases_rows([*CASES, service, closed]))
        mk_plan(s)
        approve(self, s, home)
        text = self.screen(dict(home=home))
        self.has(text, "這次清單少了：上次的 case 4 客服：看甲的客服、上次的 case 5 停用：看停用的甲\n")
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
            "遊戲：全部 8 款：G1、G2、G3、G4、G5、G6、G7、G8　第二個會員：G8（主要會員也測 G8）\n",
        )

    def test_refused_for_an_invalid_plan(self):
        s, _ = std_session(self)
        mk_plan(s, platform="MOBILE")
        r = run("plan_render.py", "--session", s)
        self.assertEqual(r.returncode, 1)
        self.assertNotIn("按清單測試計畫", r.stdout)


class Approval(unittest.TestCase):
    H = ("--front-host", "dev-demo.example.com", "--admin-host", "dev-demo-admin.example.com")

    def ok(self, **plan):
        s, home = std_session(self)
        mk_plan(s, **plan)
        approve(self, s, home)
        return s, home

    def after(self, changes, **plan):
        """確認過以後，逐一做 changes（{名稱: 改動}）的每一種，回傳 {名稱: plan_approve.approved() 的代碼}。每一種都從剛確認完的樣子開始。"""
        s, _ = self.ok(**plan)
        env, kept = load(s, "session.json")["env_path"], s + "-kept"
        env_text = read_text(env)
        shutil.copytree(s, kept)
        self.addCleanup(shutil.rmtree, kept, True)
        found = {}
        for name, change in changes.items():
            change(s)
            found[name] = plan_approve.approved(s)
            shutil.rmtree(s)
            shutil.copytree(kept, s)
            write_text(env, env_text)
        self.assertEqual(plan_approve.approved(s), [])  # 還原以後跟剛確認完一樣：上面每一種都只差那一個改動
        return found

    def assert_codes(self, found, names, codes):
        self.assertEqual({name: found[name] for name in names}, dict.fromkeys(names, codes))

    def show(self, s, home):
        return run("plan_render.py", "--session", s, env={"CHECKLIST_HOME": home})

    def cli(self, verb, s, *args, home=None, stdin="可以"):
        return run("plan_approve.py", verb, "--session", s, *args, stdin=stdin, env={"CHECKLIST_HOME": home} if home else None)

    def test_check_passes_after_approval(self):
        s, _ = self.ok()
        r = self.cli("check", s, *self.H)
        self.assertEqual((r.returncode, last_json(r), r.stderr), (0, {"ok": True}, ""))
        rec = load(s, "plan-approval.json")
        self.assertEqual((rec["quote"], rec["book"]), ("可以", {"id": "BOOKPROV0001", "title": "表單"}))
        self.assertEqual(load(s, "plan-approved.json"), load(s, "plan.json"))  # 整份計畫另存一份：之後看得出確認時是怎麼寫的
        self.assertEqual(plan_approve.reworded(s), [])

    # ---- 確認以後要重新確認的只有範圍 ----

    def test_only_the_scope_of_the_plan_has_to_be_confirmed_again(self):
        """做法、預期、未通過的情況、要找的地方、檢查種類改了不用重新確認（原本改一個字就擋下）；其他的都是範圍，改了要重新確認。"""
        entries = lambda change: lambda s: rewrite(s, lambda plan: change(plan["entries"]), "plan.json")
        plan = lambda change: lambda s: rewrite(s, change, "plan.json")
        from_case = {"source": "case", "text": "照 test case"}
        wording = {
            "method": entries(edit("廠商名稱#1", method={"source": "supplement", "text": "看前台的名稱"})),
            "expect": entries(edit("廠商名稱#1", expect="名稱相同")),
            "fail_when": entries(edit("廠商名稱#1", fail_when="名稱不同")),
            "search_places": entries(edit("廠商名稱#1", search_places=["大廳", "遊戲選單"])),
            "kind": entries(edit("廠商名稱#1", kind="visual")),
            "all_five_of_every_item": plan(lambda p: [e.update(method={"source": "supplement", "text": "都改了"}, expect="甲", fail_when="乙", search_places=[], kind="flow") for e in p["entries"]]),
        }
        scope = {
            "will_test": entries(edit("遊戲動畫#1", will_test=False, skip_reason="tester_excluded", skip_quote="這項不用")),
            "skip_reason": entries(edit("金額顯示#1", skip_reason="tester_excluded", skip_quote="這項不用")),
            "needs": entries(edit("廠商名稱#1", needs=["look", "mobile"])),
            "scope": entries(edit("廠商名稱#1", scope="game")),
            "motion": entries(edit("遊戲動畫#1", motion=False)),
            "is_launch": entries(edit("遊戲動畫#1", is_launch=True)),
            "own_test": entries(edit("遊戲入口圖#1", own_test=False)),
            "derive_from": entries(edit("遊戲入口圖#1", derive_from=[])),
            "governs": entries(edit("是否有大廳#1", governs=["電子/測試內容/遊戲入口圖#1"])),
            "left_to_its_case": entries(edit("遊戲入口圖#1", own_test=False, method=from_case)),  # 連同做法一起改，也是改了範圍
            "an_item_taken_out": plan(lambda p: p["entries"].pop()),
            "items_in_another_order": plan(lambda p: p["entries"].reverse()),
            "only_a_few_items": plan(lambda p: p.update(only=["電子/測試內容/廠商名稱#1"])),
            "member": plan(lambda p: p["members"][0].update(agent="agent02")),
            "second_member_gone": plan(lambda p: p.update(members=p["members"][:1])),
            "game": plan(lambda p: p["providers"][0]["games"][0].update(role="backup")),
            "entrance": plan(lambda p: p["providers"][0]["entrances"][0].update(state="關閉")),
            "setting": plan(lambda p: p.update(settings=[setting()])),
            "platform": plan(lambda p: p.update(platform="MOBILE")),
            "a_field_the_program_does_not_know": entries(edit("廠商名稱#1", params={"about": "all"})),
        }
        found = self.after({**wording, **scope})
        self.assert_codes(found, wording, [])
        self.assert_codes(found, scope, ["plan_changed"])

    def test_what_a_setting_changes_is_part_of_the_scope(self):
        """會改的後台設定，連同在哪一頁、改成什麼的文字，都是測試人員確認的範圍。"""
        change = lambda **kw: lambda s: rewrite(s, lambda plan: plan["settings"][0].update(kw), "plan.json")
        changes = {"page": change(page="別的頁"), "to": change(to="改成別的"), "target": change(target="8002/1"), "timing": change(timing="prepare"),
                   "items": change(items=[]), "affects": change(affects=["member09"]), "taken_out": lambda s: rewrite(s, lambda plan: plan.update(settings=[]), "plan.json")}
        self.assert_codes(self.after(changes, settings=[setting()]), changes, ["plan_changed"])

    def test_what_was_reworded_after_the_approval_is_listed(self):
        """確認以後改過文字的項目不擋，但要列得出來：原本怎麼寫、現在怎麼寫，報告會印給測試人員看。"""
        s, home = self.ok()
        name, moving = "電子/測試內容/廠商名稱#1", "電子/測試內容/遊戲動畫#1"
        was = {entry["id"]: entry for entry in load(s, "plan.json")["entries"]}
        method = {"source": "supplement", "text": "看前台的名稱"}
        rewrite(s, lambda plan: edit("遊戲動畫#1", kind="flow", search_places=["大廳"])(edit("廠商名稱#1", method=method, expect="名稱相同")(plan["entries"])), "plan.json")
        self.assertEqual(plan_approve.reworded(s), [
            {"id": name, "field": "method", "was": was[name]["method"], "now": method},
            {"id": name, "field": "expect", "was": "正常顯示", "now": "名稱相同"},
            {"id": moving, "field": "search_places", "was": ["遊戲選單"], "now": ["大廳"]},
            {"id": moving, "field": "kind", "was": "visual", "now": "flow"},
        ])
        r = self.cli("check", s, *self.H)
        self.assertEqual((r.returncode, last_json(r)), (0, {"ok": True}))
        self.assertIn(f"確認後改過文字的有 2 項（{name}、{moving}）", r.stderr)
        self.assertEqual(self.cli("approve", s, *self.H, "--replace", home=home).returncode, 2)  # 再確認一次的話，照樣要先看過現在這一份
        self.show(s, home)
        self.assertEqual(self.cli("approve", s, *self.H, "--replace", home=home).returncode, 0)
        self.assertEqual((plan_approve.reworded(s), load(s, "plan-approved.json")), ([], load(s, "plan.json")))
        s, _ = std_session(self)
        mk_plan(s)
        self.assertEqual(plan_approve.reworded(s), [])  # 還沒確認的計畫沒有「確認時的樣子」可以比

    def test_the_plan_that_was_approved_is_kept_as_it_was(self):
        """另存的 plan-approved.json 是「確認時怎麼寫」的依據。不見了、被改過（例如改錯檔案）就不能用：擋下來重新確認，不能當成沒有改過文字。"""
        s, home = self.ok()
        kept = os.path.join(s, "plan-approved.json")
        original = read_text(kept)
        rewrite(s, lambda plan: plan["entries"][0].update(expect="確認後改的"), "plan.json")
        self.assertEqual((plan_approve.approved(s), len(plan_approve.reworded(s))), ([], 1))
        for name, damage in (
            ("gone", lambda: os.remove(kept)),
            ("edited_instead_of_the_plan", lambda: rewrite(s, lambda plan: plan["entries"][0].update(expect="確認後改的"), "plan-approved.json")),
            ("cut_short", lambda: write_text(kept, original[:200])),
            ("not_a_plan", lambda: write_text(kept, "[]")),
        ):
            with self.subTest(name):
                damage()
                self.assertEqual((plan_approve.approved(s), plan_approve.reworded(s), plan_approve.approved_plan(s)), (["approved_plan_changed"], [], None))
                r = self.cli("check", s, *self.H)
                self.assertEqual((r.returncode, last_json(r)["problems"]), (1, ["approved_plan_changed"]))
                self.assertIn("plan-approved.json", r.stderr)
                write_text(kept, original)
        write_text(kept, json.dumps(json.loads(original), sort_keys=True))  # 內容相同、寫法不同的不算
        self.assertEqual((plan_approve.approved(s), len(plan_approve.reworded(s))), ([], 1))
        os.remove(kept)
        self.show(s, home)
        self.assertEqual(self.cli("approve", s, *self.H, "--replace", home=home).returncode, 0)  # 重新確認就好了
        self.assertEqual((plan_approve.approved(s), plan_approve.reworded(s)), ([], []))

    def test_a_record_of_an_older_version_has_to_be_confirmed_again(self):
        """舊版的確認紀錄沒有記範圍、也沒有另存計畫：不會當掉，說要重新確認。"""
        s, _ = self.ok()
        rewrite(s, lambda record: record.pop("scope_sha256"), "plan-approval.json")
        os.remove(os.path.join(s, "plan-approved.json"))
        r = self.cli("check", s, *self.H)
        self.assertEqual((r.returncode, last_json(r)["problems"]), (1, ["plan_changed", "approved_plan_changed"]))

    def test_the_games_of_the_lobby_are_compared_by_name(self):
        """大廳的遊戲清單只比有哪些遊戲：重新讀過、遊戲相同的不算改過（原本檔案有一個字不同就擋下）。"""
        path = lambda s: os.path.join(s, "evidence", "games-甲.json")
        games = lambda change: lambda s: rewrite(s, change, "evidence", "games-甲.json")
        same = {
            "read_again": games(lambda lobby: lobby.update(captured_at="2026-12-30 09:00:00")),
            "in_another_order": games(lambda lobby: lobby["games"].reverse()),
            "with_something_else_written": games(lambda lobby: lobby.update(note="重讀")),
        }
        differ = {
            "one_more": games(lambda lobby: lobby["games"].append("G9")),
            "one_less": games(lambda lobby: lobby["games"].pop()),
            "renamed": games(lambda lobby: lobby["games"].__setitem__(0, "G1 新版")),
            "of_another_provider": games(lambda lobby: lobby.update(provider="乙")),
            "a_name_twice": games(lambda lobby: lobby["games"].append("G1")),
            "gone": lambda s: os.remove(path(s)),
            "cut_short": lambda s: write_text(path(s), "{"),
        }
        found = self.after({**same, **differ})
        self.assert_codes(found, same, [])
        self.assert_codes(found, differ, ["games_changed"])
        s, _ = self.ok()
        provider = load(s, "plan.json")["providers"][0]
        rewrite(s, lambda lobby: lobby.update(games=[]), "evidence", "games-甲.json")
        no_games = plan_approve.games_sha256(s, provider)
        os.remove(path(s))
        self.assertEqual((no_games is None, plan_approve.games_sha256(s, provider)), (False, None))  # 讀不到不是「一款遊戲都沒有」

    def test_only_this_site_of_the_settings_file_is_compared(self):
        """設定檔只比這一站的前台、後台主機名與 TEST_ACCOUNTS。公版的連結、放 Bug 截圖的資料夾之後改了不算（原本會擋下）：清單已經讀好了。"""
        env_path = lambda s: load(s, "session.json")["env_path"]
        env = lambda change: lambda s: write_text(env_path(s), change(read_text(env_path(s))))
        line = lambda key, value: lambda text: re.sub(f"(?m)^{key}=.*$", f"{key}={value}", text)
        same = {
            "another_template_book": env(line("TEMPLATE_BOOK", "https://docs.google.com/spreadsheets/d/BOOKTMPL0002/edit")),
            "no_buglist_template": env(line("TEMPLATE_BUGLIST", "none")),
            "a_template_that_is_not_a_link": env(line("TEMPLATE_CASES", "亂寫的")),
            "a_template_key_taken_out": env(lambda text: re.sub("(?m)^TEMPLATE_CASES_NAME=.*\n", "", text)),
            "another_label": env(line("SITE_LABEL", "別的名字")),
            "accounts_in_another_order": env(line("TEST_ACCOUNTS", "agent01, member01")),
            "another_folder_for_images": lambda s: rewrite(s, lambda info: info.update(images={"id": "FOLDER0002"}), "session.json"),
        }
        differ = {
            "front_host": env(line("SITE_FRONT_HOST", "dev-other.example.com")),
            "admin_host": env(line("SITE_ADMIN_HOST", "dev-other-admin.example.com")),
            "an_account_more": env(line("TEST_ACCOUNTS", "member01,agent01,member02")),
            "an_account_less": env(line("TEST_ACCOUNTS", "member01")),
            "no_account": env(line("TEST_ACCOUNTS", "none")),
            "host_of_a_live_site": env(line("SITE_FRONT_HOST", "www.example.com")),
            "accounts_taken_out": env(lambda text: re.sub("(?m)^TEST_ACCOUNTS=.*\n", "", text)),
            "host_written_twice": env(lambda text: text + "SITE_ADMIN_HOST=dev-demo-admin.example.com\n"),
            "gone": lambda s: os.remove(env_path(s)),
            "not_utf8": lambda s: write_text(env_path(s), read_text(env_path(s)), encoding="utf-16"),
        }
        found = self.after({**same, **differ})
        self.assert_codes(found, same, [])
        self.assert_codes(found, differ, ["env_changed"])

    def test_a_folder_made_before_images_were_asked_for(self):
        """以前建立的資料夾，session.json 沒有這兩個鍵：可以接著做，不會當掉。"""
        s, _ = self.ok()
        rewrite(s, lambda info: [info.pop(key) for key in ("images", "run")], "session.json")
        self.assertEqual(self.cli("check", s).returncode, 0)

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
            ("invalid_plan", self.H, "可以", "平台（platform）", {"platform": "MOBILE"}, None),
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
        mk_plan(s, entries=edit("遊戲動畫#1", will_test=False, skip_reason="tester_excluded", skip_quote="這項不用"))  # 改了範圍，要重新確認
        self.show(s, home)
        used = os.path.join(s, "supplements.tsv")
        os.remove(used)
        os.mkdir(used)  # cannot be replaced, like a file that is open in a spreadsheet program
        kept = lambda: [read_bytes(os.path.join(s, name)) for name in ("plan-approval.json", "plan-approved.json")]
        before = kept()
        again = lambda: self.cli("approve", s, *self.H, "--replace", home=home, stdin="改好了，可以")
        r = again()
        self.assertEqual(r.returncode, 2)
        self.assertIn("supplements.tsv", last_json(r)["problems"][0])
        self.assertEqual((kept(), jsonl(s, "plan-approval-history.jsonl")), (before, []))
        self.assertEqual(plan_approve.approved(s), ["plan_changed"])  # 原本的確認還在，另存的也還是原本那一份
        os.rmdir(used)
        self.assertEqual(again().returncode, 0)
        self.assertEqual(len(jsonl(s, "plan-approval-history.jsonl")), 1)
        self.assertEqual((plan_approve.approved(s), load(s, "plan-approved.json")), ([], load(s, "plan.json")))

    def test_the_record_and_the_kept_plan_are_replaced_together(self):
        """確認紀錄與另存的計畫只換了其中一個的話，原本的確認就不能用了：其中一個被別的程式開著，兩個都不動。"""
        s, home = self.ok()
        mk_plan(s, entries=edit("遊戲動畫#1", will_test=False, skip_reason="tester_excluded", skip_quote="這項不用"))
        self.show(s, home)
        kept = lambda: [read_bytes(os.path.join(s, name)) for name in ("plan-approval.json", "plan-approved.json")]
        before = kept()
        for name in ("plan-approved.json", "plan-approval.json"):
            with self.subTest(name), mock.patch("os.replace", side_effect=self.cannot_replace(name)):
                r = call("plan_approve.py", "approve", "--session", s, *self.H, "--replace", stdin="改好了，可以", home=home)
                self.assertEqual((r.returncode, kept()), (2, before))
                self.assertIn(name, last_json(r)["problems"][0])
                self.assertEqual([each for each in os.listdir(s) if each.startswith(".tmp-")], [])
        self.assertEqual(plan_approve.approved(s), ["plan_changed"])

    @staticmethod
    def cannot_replace(name):
        """os.replace 的替身：name 這個檔案被別的程式開著，換不掉也不能改名；其他照常。"""
        real = os.replace

        def replace(source, target):
            if os.path.basename(target) == name:
                raise PermissionError(13, "檔案正在使用中", source, None, target)
            return real(source, target)

        return replace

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
        r = self.cli("approve", s, *self.H, home=home)
        self.assertEqual((r.returncode, last_json(r)["problems"]), (2, [plan_approve.LABELS["env_changed"]]))
        self.assertFalse(os.path.exists(os.path.join(s, "plan-approval.json")))
        self.assertFalse(os.path.exists(os.path.join(s, "plan-approved.json")))
        write_text(p, text.replace("BOOKTMPL0001", "BOOKTMPL0002"))  # 公版換了一本：這一站的資料沒有變，可以確認
        self.assertEqual(self.cli("approve", s, *self.H, home=home).returncode, 0)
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
            ("plan_changed", lambda s: rewrite(s, lambda p: edit("遊戲動畫#1", will_test=False, skip_reason="tester_excluded", skip_quote="這項不用")(p["entries"]), "plan.json")),
            ("approved_plan_changed", lambda s: os.remove(os.path.join(s, "plan-approved.json"))),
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


class SameAs(unittest.TestCase):
    """好幾站的測法相同時，第二站起只印自己的部分，與跟第一站不同的地方。"""

    def setUp(self):
        self.home = temp_dir(self)

    def sites(self, *labels, plan=None, parts=own_parts, **lists):
        """甲站寫好計畫，其他站用 copy-plan 帶過去；回傳各站的資料夾。plan 是 mk_plan() 的參數；parts 由（資料夾, 第幾站）產生那一站自己的部分。"""
        paths = with_lists(self, *(labels or ("甲站", "乙站")), **lists)
        mk_plan(paths[0], **(plan or {}))
        for number, path in enumerate(paths[1:], 2):
            made = os.path.join(temp_dir(self), "parts.json")
            write_json(made, parts(path, number))
            r = call("runs.py", "copy-plan", "--from", paths[0], "--to", path, "--file", made)
            self.assertEqual(r.returncode, 0, r.stdout)
        return paths

    def show(self, session, *same_as):
        r = call("plan_render.py", "--session", session, *(("--same-as", *same_as) if same_as else ()), home=self.home)
        return r.returncode, r.stdout.splitlines()[:-1], last_json(r).get("problems")

    def shown(self, session, *same_as):
        code, lines, problems = self.show(session, *same_as)
        self.assertEqual((code, problems), (0, None))
        return lines

    def approve(self, session):
        site = load(session, "config.json")["site"]
        r = call("plan_approve.py", "approve", "--session", session, "--front-host", site["front_host"], "--admin-host", site["admin_host"], stdin="可以", home=self.home)
        return r.returncode, last_json(r).get("problems")

    def different(self, change, **kw):
        """乙站的項目用 change 改過以後，--same-as 印出來、從「跟甲站不同」起的每一行。"""
        paths = self.sites(**kw)
        rewrite(paths[1], lambda plan: change(plan["entries"]), "plan.json")
        self.shown(paths[0])
        lines = self.shown(paths[1], paths[0])
        return lines[next(n for n, line in enumerate(lines) if "「甲站」" in line):]

    def test_only_the_part_of_its_own_is_printed(self):
        paths = self.sites()
        self.shown(paths[0])
        host = load(paths[1], "config.json")["site"]["front_host"]
        r = run("plan_render.py", "--session", paths[1], "--same-as", paths[0], env={"CHECKLIST_HOME": self.home})
        self.assertEqual(r.stdout.splitlines(), [
            "按清單測試計畫　回歸測試",
            "每一項通不通過由 AI 看畫面判定，金額由 AI 自己算；下注前後的餘額與未通過的才留截圖",
            f"站點：乙站　前台 {host}　後台 {host.replace('.', '-admin.', 1)}　平台：電腦版",
            "會員：member21（上層代理 agent01）　第二個會員：member22（上層代理 agent01）",
            "甲（電子）主要入口 7002/1（開啟）",
            "　遊戲：2G1、2G2、2G3、2G4、2G5　替補：2G6、2G7　第二個會員：2G8",
            "這次不下注",
            "這次不改後台設定",
            "每一項的測法跟「甲站」相同：會測 7 項、不會測 2 項",
            '{"ok":true}',
        ])

    def test_settings_and_bets_of_the_site_are_printed(self):
        """會改的設定一定要列出來：改在哪個入口、哪個會員，各站不同。"""
        change = dict(page="遊戲維護", to="新增一筆緊急維護，測完刪掉那一筆")
        bets = edit("金額顯示#1", will_test=True, skip_reason=None, scope="provider")
        paths = self.sites(plan={"settings": [setting(**change)], "entries": lambda es: bets(edit("遊戲動畫#1", needs=["look", "settings"])(es))},
                           parts=lambda session, number: own_parts(session, number, settings=[setting(target=f"700{number}/1", **change)]))
        self.shown(paths[0])
        lines = self.shown(paths[1], paths[0])
        place = lines.index("下注：AI 照畫面下注；下注前後的餘額、贏分、注單由 AI 讀出來自己算，寫在結果；下注前後的餘額留截圖")
        self.assertEqual(lines[place + 5:place + 10], [
            f"　　　甲{plan_validate.TO_CHECK['bets_once']}（請核對）",  # 第一站也有這一行，這一站照樣印：下注與設定是各站自己的
            "　　　第二個會員沒有要測的項目：要下注的沒有一項是每款遊戲都測的，也沒有一項寫要用第二個會員（請核對）",
            "會改的後台設定（測試）：測完那幾項馬上改回",
            "  - S1 緊急維護（甲，入口 7002/1）：在「遊戲維護」頁：新增一筆緊急維護，測完刪掉那一筆；為了測 遊戲動畫",
            "　　　同站的其他人也會受影響",
        ])
        self.assertEqual(lines[-1], "每一項的測法跟「甲站」相同：會測 8 項、不會測 1 項")

    def test_items_that_differ_are_listed_with_what_differs(self):
        found = self.different(lambda es: edit("廠商名稱#1", method={"source": "supplement", "text": "看前台的名稱"}, expect="一樣")(
            edit("遊戲入口圖#1", search_places=["大廳"])(edit("遊戲動畫#1", will_test=False, skip_reason="tester_excluded", skip_quote="動畫不用")(es))))
        self.assertEqual(found, [
            "跟「甲站」不同的 3 項：",
            "  - 廠商名稱（整間一次；文字比對）：看前台的名稱；未通過：沒有顯示或顯示錯誤（跟「甲站」不同的是：做法、預期）",
            "  - 遊戲入口圖（每款遊戲）：看畫面；未通過：沒有顯示或顯示錯誤（跟「甲站」不同的是：要找的地方）",
            "  - 遊戲動畫：不會測，測試人員指定不測「動畫不用」（「甲站」會測）",
            "其他 6 項的測法跟「甲站」相同：會測 4 項、不會測 2 項",
        ])

    def test_how_an_item_that_is_not_tested_would_be_tested(self):
        """兩站都不測、原因也相同：沒有人會照著做法測，寫得不同也不用列。"""
        found = self.different(edit("金額顯示#1", method={"source": "supplement", "text": "看餘額"}))
        self.assertEqual(found, ["每一項的測法跟「甲站」相同：會測 7 項、不會測 2 項"])

    def test_an_item_the_first_site_does_not_test(self):
        found = self.different(edit("金額顯示#1", will_test=True, skip_reason=None))
        self.assertEqual(found[:2], ["跟「甲站」不同的 1 項：", "  - 金額顯示（每款遊戲、下注；下注金額）：看畫面；未通過：沒有顯示或顯示錯誤（「甲站」不會測：要在別的站測，另外開一次）"])

    def test_items_the_first_site_does_not_have(self):
        """第一站只測幾項、這一站全部都測：第一站沒有的項目都要列出來，才看得到怎麼測。"""
        paths = with_lists(self, "甲站", "乙站")
        mk_plan(paths[0], only=["電子/測試內容/遊戲入口圖#1"])
        entries = mk_plan(paths[1])["entries"]
        self.shown(paths[0])
        lines = self.shown(paths[1], paths[0])
        self.assertEqual(sum("（「甲站」沒有這一項）" in line for line in lines), len(entries) - 2)
        self.assertIn("  - 廠商名稱（整間一次；文字比對）：比對前台顯示的甲名稱與後台的遊戲商名稱；未通過：沒有顯示或顯示錯誤（「甲站」沒有這一項）", lines)
        self.assertIn("  - 金額顯示：不會測，要在別的站測，另外開一次（「甲站」沒有這一項）", lines)
        self.assertEqual(lines[-1], "其他 2 項的測法跟「甲站」相同：會測 2 項、不會測 0 項")

    def test_not_tested_for_another_reason(self):
        found = self.different(edit("金額顯示#1", skip_reason="tester_excluded", skip_quote="這項不用"))
        self.assertEqual(found[1], "  - 金額顯示：不會測，測試人員指定不測「這項不用」（「甲站」不會測：要在別的站測，另外開一次）")

    def test_an_item_judged_by_a_case_is_listed_with_the_case(self):
        found = self.different(edit("廠商名稱#1", kind="visual", own_test=False, derive_from=["case/1"], method={"source": "case", "text": "照 test case"}))
        self.assertEqual(found[1], "  - 廠商名稱：由 test case 判定：case 1 遊戲入口／遊戲商入口／電腦版：看甲的遊戲商入口（整間一次；目視）（跟「甲站」不同的是：檢查種類、做法、判定它的 case、自己測）")

    def test_what_to_check_is_listed_only_when_the_first_site_does_not_have_it(self):
        """可能測得太少的，第一站的畫面沒有列到，這一站就要列。"""
        paths = self.sites(items=[*ITEMS, ("關閉聊天室", "進不去")])
        rewrite(paths[1], lambda plan: edit("遊戲動畫#1", motion=False)(plan["entries"]), "plan.json")
        self.assertIn("提到禁止、關閉、維護這類設定，但計畫沒有要改設定的項目（請核對）：", self.shown(paths[0]))
        lines = self.shown(paths[1], paths[0])
        words = "提到動畫、視訊，但計畫沒有寫要看動畫的項目（請核對）："
        self.assertEqual(lines[lines.index(words) + 1], "  - 遊戲動畫")
        self.assertFalse([line for line in lines if "關閉" in line])

    def test_a_line_that_is_kept_keeps_its_heading(self):
        """同一個標題底下多了一項：標題也要印，才看得懂那一項在說什麼。"""
        first = ["標題一：", "  - 甲", "標題二：", "  - 丙", "一句話"]
        for name, lines, wanted in (
            ("one_more", ["標題一：", "  - 甲", "  - 乙", "  - 丁", "標題二：", "  - 丙", "一句話"], ["標題一：", "  - 乙", "  - 丁"]),
            ("another_heading", ["標題二：", "  - 丙", "標題三：", "  - 乙"], ["標題三：", "  - 乙"]),
            ("the_same", first, []),
        ):
            with self.subTest(name):
                self.assertEqual(plan_render.only_here(lines, first), wanted)

    def test_a_site_that_tests_only_its_cases(self):
        elsewhere = edit("case/4", method={"source": "case", "text": "看入口"}, will_test=False, skip_reason="other_site", **LOOK)
        paths = self.sites(plan={"entries": elsewhere}, parts=few_items, case_rows=cases_rows([*CASES, SITE_CASE]))
        self.shown(paths[0])
        lines = self.shown(paths[1], paths[0])
        case = "case 4 其他站／乙站：看 甲 的入口"
        self.assertEqual(lines[lines.index("只測這 1 項，清單的其他 9 項不在這次範圍："):][:2], ["只測這 1 項，清單的其他 9 項不在這次範圍：", f"  - {case}"])
        self.assertEqual(lines[-2:], ["跟「甲站」不同的 1 項：", f"  - {case}（整間一次）：看入口；未通過：沒有顯示或顯示錯誤（「甲站」不會測：要在別的站測，另外開一次）"])

    def test_the_result_column_of_the_site(self):
        tabs = dict(book=({"name": "Buglist", "gid": "14"}, {"name": "測試案例", "gid": "15"}), case_rows=cases_rows(CASES, sites=("甲站",)))
        paths = self.sites(**tabs)
        self.assertNotIn("結果欄", "".join(self.shown(paths[0])))
        self.assertIn("　甲：test case 分頁沒有「乙站」的結果欄，會新增一欄；現在有的是：甲站", self.shown(paths[1], paths[0]))

    def test_red_samples(self):
        """第一站完整的確認畫面看過了，寫「相同」才有根據。"""
        paths, other = self.sites("甲站", "乙站", "丙站"), self.sites()
        self.shown(other[0])
        for name, same_as, says in (("not_shown_yet", paths[0], "「甲站」完整的確認畫面還沒印過"), ("itself", paths[1], "--same-as"), ("another_test", other[0], "--same-as")):
            with self.subTest(name):
                code, lines, problems = self.show(paths[1], same_as)
                self.assertEqual((code, lines), (2, []))
                self.assertIn(says, problems[0])
                self.assertFalse(os.path.exists(os.path.join(paths[1], "plan-screen.json")))
        self.shown(paths[0])
        self.shown(paths[1], paths[0])
        self.assertIn("「乙站」完整的確認畫面還沒印過", self.show(paths[2], paths[1])[2][0])  # 乙站只印了不同的地方
        rewrite(paths[0], lambda plan: plan["entries"][0].update(expect="改了"), "plan.json")
        self.assertIn("「甲站」完整的確認畫面還沒印過，或印出之後計畫改過", self.show(paths[2], paths[0])[2][0])
        rewrite(paths[0], lambda plan: plan.update(platform="MOBILE"), "plan.json")
        self.assertIn("「甲站」的計畫還有問題", self.show(paths[2], paths[0])[2][0])

    def test_a_different_list(self):
        """清單不同，同一個編號可能是別的 case，不能說相同。"""
        paths = self.sites()
        self.shown(paths[0])
        recapture_cases(self, paths[1], cases_rows([*CASES[:2], ("新的", "", "", "看樣板商的客服", "看得到")]))
        rewrite(paths[1], lambda plan: plan.update(snapshot_sha256=snap(paths[1])["sha256"]), "plan.json")
        self.assertRegex(self.show(paths[1], paths[0])[2][0], "清單跟「甲站」不同.*不加 --same-as")

    def test_the_first_site_changed_after_the_screen_was_printed(self):
        paths = self.sites()
        self.shown(paths[0])
        self.shown(paths[1], paths[0])
        for name, change in (
            ("an_item", lambda plan: plan["entries"][0].update(expect="改了")),
            ("its_own_part", lambda plan: plan["members"][0].update(agent="agent02")),  # 乙站的畫面上看不出來
        ):
            with self.subTest(name):
                rewrite(paths[0], change, "plan.json")
                code, problems = self.approve(paths[1])
                self.assertEqual((code, len(problems), "確認畫面還沒印過" in problems[0]), (2, 1, True))
                self.shown(paths[0])
                self.shown(paths[1], paths[0])
        self.assertEqual([self.approve(path) for path in paths], [(0, None)] * 2)

    def test_what_the_screen_says_changed_but_the_plan_did_not(self):
        """計畫沒有改，但現在印出來的已經不是看過的那一份（這裡是測試種類）：不算看過。"""
        paths = self.sites()
        self.shown(paths[0])
        self.assertTrue(plan_approve.was_shown(paths[0]))
        rewrite(paths[0], lambda info: info.update(mode="new_provider"), "session.json")
        self.assertFalse(plan_approve.was_shown(paths[0]))

    def test_every_screen_is_printed_before_the_tester_answers(self):
        """全部站的畫面一次印完、一次確認。前一站確認以後，跟上次確認的清單比就沒有差別了；看過的畫面還是算數。"""
        paths = self.sites("甲站", "乙站", "丙站")
        self.shown(paths[0])
        self.shown(paths[1], paths[0])
        self.shown(paths[2])  # 印完整的也一樣
        self.assertEqual([self.approve(path) for path in paths], [(0, None)] * 3)


if __name__ == "__main__":
    unittest.main()
