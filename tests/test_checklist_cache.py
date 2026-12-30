# -*- coding: utf-8 -*-
"""plan_cache.py：沿用確認過的測法，不沿用不測的決定，也不記確認以後才改的文字。

資料全部是編造的；要驗證的那一次用命令列執行，準備樣本的在同一個行程裡執行，純函式直接呼叫。
"""

import os, sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from checklist_samples import *  # noqa: E402,F403

import plan_cache  # noqa: E402

APPROVED = "plan-approved.json"  # plan_approve.py 在確認時另存的整份計畫


class Cache(unittest.TestCase):
    def stored(self, **plan):
        s, home = std_session(self)
        mk_plan(s, **plan)
        approve(self, s, home)
        self.assertEqual(run("plan_cache.py", "store", "--session", s, env={"CHECKLIST_HOME": home}).returncode, 0)
        return s, home

    def suggest(self, s, home):
        r = run("plan_cache.py", "suggest", "--session", s, env={"CHECKLIST_HOME": home})
        self.assertEqual(r.returncode, 0, r.stderr)
        return last_json(r)

    ITEM = "電子/測試內容/"

    def test_first_use_knows_nothing(self):
        j = self.suggest(*std_session(self))
        self.assertEqual((j["known"], len(j["unknown"])), ({}, 9))  # 5 items, 1 pre-check, 3 cases

    def test_store_needs_approval(self):
        s, home = std_session(self)
        mk_plan(s)
        self.assertEqual(run("plan_cache.py", "store", "--session", s, env={"CHECKLIST_HOME": home}).returncode, 2)
        self.assertFalse(os.path.exists(os.path.join(home, "plan-cache.json")))

    def test_unchanged_items_are_known_changed_ones_are_not(self):
        _, home = self.stored(entries=edit("是否有大廳#1", governs=[self.ITEM + "遊戲動畫#1"]))
        j = self.suggest(std_session(self, home=home, items=[ITEMS[0], ("廠商名稱", "說明改了")] + ITEMS[2:])[0], home)
        self.assertEqual(
            (j["known"][self.ITEM + "廠商入口圖#1"]["derive_from"], j["known"][self.ITEM + "廠商入口圖#1"]["kind"]), (["case/1"], "visual")
        )
        self.assertIn(self.ITEM + "廠商名稱#1", j["unknown"])
        self.assertEqual(j["known"]["電子/事前確認/是否有大廳#1"]["governs"], [self.ITEM + "遊戲動畫#1"])

    def test_the_label_and_the_needs_carry_over(self):
        """沿用的測法，連同種類的標籤與需要的能力；給出來的欄位就是計畫一項要寫的那幾個，沒有舊版的 params、also_look。"""
        _, home = self.stored(entries=edit("金額顯示#1", will_test=True, skip_reason=None, needs=["look", "mobile", "bet"]))
        known = self.suggest(std_session(self, home=home)[0], home)["known"][self.ITEM + "金額顯示#1"]
        self.assertEqual([known[key] for key in ("kind", "needs")], ["money", ["look", "mobile", "bet"]])
        import plan_validate

        decided_each_time = {"id", "will_test", "skip_reason", "skip_quote"}
        self.assertEqual(set(known), set(plan_validate.ENTRY_SHAPE) - decided_each_time)
        self.assertEqual(set(plan_cache.KEPT) | set(plan_cache.LINKS), set(known))

    def test_records_of_earlier_versions_are_still_known(self):
        """上一版記的多了 params、also_look，更早的沒有這兩欄：兩種都讀得到，給出來的都沒有這兩欄。"""
        _, home = self.stored()
        path = os.path.join(home, "plan-cache.json")
        cache = load(path)
        for n, record in enumerate(cache["items"].values()):
            if n % 2:
                record.update(params={"about": "all"}, also_look=True)
        write_json(path, cache)
        known = self.suggest(std_session(self, home=home)[0], home)["known"]
        self.assertEqual((len(known), {key for record in known.values() for key in record} & {"params", "also_look"}), (7, set()))

    def test_cases_that_only_got_another_number_are_known(self):
        """中間刪掉一項，後面的往前遞補：確認過的測法還是要認得。"""
        _, home = self.stored()
        j = self.suggest(std_session(self, home=home, case_rows=cases_rows(CASES[1:]))[0], home)
        self.assertEqual((j["known"]["case/1"]["scope"], j["known"][self.ITEM + "遊戲入口圖#1"]["derive_from"]), ("game", ["case/1"]))  # 原本的 case 2
        self.assertIn(self.ITEM + "廠商入口圖#1", j["unknown"])  # 它依據的 case 刪掉了

    def test_methods_carry_over_to_another_provider(self):
        _, home = self.stored()
        j = self.suggest(std_session(self, provider="乙", home=home)[0], home)
        self.assertIn("case/1", j["known"])
        self.assertEqual(j["known"][self.ITEM + "廠商名稱#1"]["method"]["text"], "比對前台顯示的{遊戲商}名稱與後台的遊戲商名稱")

    def test_item_is_unknown_again_when_something_it_relies_on_changed(self):
        _, home = self.stored(entries=edit("是否有大廳#1", governs=[self.ITEM + "遊戲動畫#1"]))
        j = self.suggest(
            std_session(
                self, home=home, case_rows=cases_rows([CASES[0][:4] + ("有樣板商入口",)] + CASES[1:]), items=ITEMS[:4] + [("遊戲動畫", "說明改了")]
            )[0],
            home,
        )
        for i in (self.ITEM + "廠商入口圖#1", "case/1", "電子/事前確認/是否有大廳#1"):
            self.assertIn(i, j["unknown"])
        self.assertIn("case/2", j["known"])

    def test_methods_that_only_fit_this_run_are_not_remembered(self):
        """寫了這次的遊戲、帳號或入口的測法，換一間遊戲商照用，就會去測別間的東西；沒有記的要說出來。"""
        look = lambda text: {"source": "supplement", "text": text}
        moves = self.ITEM + "遊戲動畫#1"
        for name, change, names in (
            ("game", dict(method=look("進 G1 看右上角")), ["G1"]),
            ("backup_game", dict(search_places=["G7 的選單"]), ["G7"]),
            ("member", dict(expect="MEMBER01 看得到"), ["member01"]),
            ("agent", dict(fail_when="agent01 看不到"), ["agent01"]),
            ("entrance", dict(method=look("從 8002/1 進去")), ["8002/1"]),
            ("several", dict(method=look("用 member02 從 9001/1 進 G8")), ["G8", "9001/1", "member02"]),
            ("nothing_of_this_run", dict(method=look("進第 1 款遊戲看 G10 的 19001/1 大廳")), []),
        ):
            with self.subTest(name):
                s, home = std_session(self)
                mk_plan(s, entries=edit("遊戲動畫#1", **change))
                approve(self, s, home)
                r = run("plan_cache.py", "store", "--session", s, env={"CHECKLIST_HOME": home})
                self.assertEqual((r.returncode, last_json(r)["not_stored"]), (0, {moves: names} if names else {}))
                self.assertEqual(last_json(r)["stored"], 6 if names else 7)
                self.assertEqual("、".join(names) in r.stderr if names else r.stderr, True if names else "")
                j = self.suggest(std_session(self, provider="乙", home=home)[0], home)
                self.assertEqual((moves in j["known"], moves in j["unknown"]), (not names, bool(names)))

    def test_an_account_written_only_in_the_settings_file_counts(self):
        s, home = std_session(self, env_text=GOOD_ENV.replace("TEST_ACCOUNTS=member01,agent01", "TEST_ACCOUNTS=member01,agent01,agent09"))
        mk_plan(s, entries=edit("遊戲動畫#1", expect="agent09 看得到"))
        approve(self, s, home)
        self.assertEqual(last_json(call("plan_cache.py", "store", "--session", s, home=home))["not_stored"], {self.ITEM + "遊戲動畫#1": ["agent09"]})

    # ---- 記的是測試人員確認的那一份 ----

    def reworded(self, expect="確認以後才改的預期"):
        """確認過的計畫，之後只改了一項的預期；回傳（資料夾, 共用資料夾）。"""
        s, home = std_session(self)
        mk_plan(s)
        approve(self, s, home)
        if not os.path.exists(os.path.join(s, APPROVED)):  # 確認時還不會另存的版本：當成它存了
            write_json(os.path.join(s, APPROVED), load(s, "plan.json"))
        mk_plan(s, entries=edit("遊戲動畫#1", expect=expect))
        return s, home

    def store(self, s, home):
        """執行 store；有沒有確認、範圍改了沒有是 plan_approve 的事，這裡當成它說可以。"""
        with mock.patch("plan_approve.approved", return_value=[]):
            return call("plan_cache.py", "store", "--session", s, home=home)

    def test_words_changed_after_the_approval_are_not_remembered(self):
        """確認以後改做法、預期不用重新確認；那些字沒有人看過，記下的要是確認時的那一份。"""
        s, home = self.reworded()
        r = self.store(s, home)
        self.assertEqual((r.returncode, last_json(r)["stored"]), (0, 7), r.stderr)
        text = read_text(os.path.join(home, "plan-cache.json"))
        self.assertEqual(("確認以後才改的預期" in text, "正常顯示" in text), (False, True))
        self.assertEqual(self.suggest(std_session(self, home=home)[0], home)["known"][self.ITEM + "遊戲動畫#1"]["expect"], "正常顯示")

    def test_names_of_this_run_are_looked_for_in_the_approved_words(self):
        """確認以後才寫進這次的遊戲名稱：記的是確認時的字，所以照記；確認時就寫了的，改掉以後還是不記。"""
        s, home = self.reworded("進 G1 看")
        self.assertEqual(last_json(self.store(s, home))["not_stored"], {})
        s, home = std_session(self)
        mk_plan(s, entries=edit("遊戲動畫#1", expect="進 G1 看"))
        approve(self, s, home)
        if not os.path.exists(os.path.join(s, APPROVED)):
            write_json(os.path.join(s, APPROVED), load(s, "plan.json"))
        mk_plan(s)
        self.assertEqual(last_json(self.store(s, home))["not_stored"], {self.ITEM + "遊戲動畫#1": ["G1"]})

    def test_the_approved_plan_must_be_the_one_the_tester_saw(self):
        """另存的那一份被改過、或不見了而計畫又改過：都不是確認紀錄記下的那一份，一項都不記。"""
        def gone(s):
            os.remove(os.path.join(s, APPROVED))

        def edited(s):
            rewrite(s, lambda plan: plan["entries"][0].update(expect="直接改另存的那一份"), APPROVED)

        for name, change in (("gone", gone), ("edited", edited)):
            with self.subTest(name):
                s, home = self.reworded()
                change(s)
                r = self.store(s, home)
                self.assertEqual((r.returncode, last_json(r)["ok"], os.path.exists(os.path.join(home, "plan-cache.json"))), (2, False, False))
                self.assertIn("不是測試人員確認的那一份計畫", r.stderr)
                self.assertIn(APPROVED if name == "edited" else "plan.json", r.stderr)

    def test_a_folder_without_the_approved_copy_uses_the_plan(self):
        """確認時還不會另存的資料夾：計畫就是確認的那一份（雜湊相同），照舊從 plan.json 記。"""
        s, home = std_session(self)
        mk_plan(s, entries=edit("遊戲動畫#1", expect="確認時就是這樣寫"))
        approve(self, s, home)
        if os.path.exists(os.path.join(s, APPROVED)):
            os.remove(os.path.join(s, APPROVED))
        r = self.store(s, home)
        self.assertEqual((r.returncode, last_json(r)["stored"]), (0, 7), r.stderr)
        self.assertIn("確認時就是這樣寫", read_text(os.path.join(home, "plan-cache.json")))

    def test_approving_then_rewording_then_storing_with_the_real_programs(self):
        """整條路都用真的程式：確認（另存 plan-approved.json）、改預期（不用重新確認）、store 記下確認時的字。"""
        s, home = std_session(self)
        mk_plan(s)
        approve(self, s, home)
        mk_plan(s, entries=edit("遊戲動畫#1", expect="確認以後才改的預期"))
        r = run("plan_cache.py", "store", "--session", s, env={"CHECKLIST_HOME": home})
        self.assertEqual((r.returncode, r.stderr), (0, ""))
        self.assertEqual(self.suggest(std_session(self, home=home)[0], home)["known"][self.ITEM + "遊戲動畫#1"]["expect"], "正常顯示")

    def test_skip_decisions_are_never_reused(self):
        s, home = self.stored(entries=edit("遊戲動畫#1", will_test=False, skip_reason="tester_excluded", skip_quote="這次不用"))
        text = read_text(os.path.join(home, "plan-cache.json"))
        self.assertNotIn("這次不用", text)
        self.assertNotIn("skip_reason", text)
        self.assertIn(self.ITEM + "遊戲動畫#1", self.suggest(s, home)["unknown"])


if __name__ == "__main__":
    unittest.main()
