# -*- coding: utf-8 -*-
"""plan_cache.py：沿用確認過的測法，不沿用不測的決定。

資料全部是編造的；要驗證的那一次用命令列執行，準備樣本的在同一個行程裡執行，純函式直接呼叫。
"""

import os, sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from checklist_samples import *  # noqa: E402,F403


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

    def test_skip_decisions_are_never_reused(self):
        s, home = self.stored(entries=edit("遊戲動畫#1", will_test=False, skip_reason="tester_excluded", skip_quote="這次不用"))
        text = read_text(os.path.join(home, "plan-cache.json"))
        self.assertNotIn("這次不用", text)
        self.assertNotIn("skip_reason", text)
        self.assertIn(self.ITEM + "遊戲動畫#1", self.suggest(s, home)["unknown"])


if __name__ == "__main__":
    unittest.main()
