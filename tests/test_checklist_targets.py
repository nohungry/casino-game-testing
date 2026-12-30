# -*- coding: utf-8 -*-
"""targets.py：每一項要測哪些遊戲、第二個會員的遊戲、只測幾項時的範圍，以及改了計畫的什麼會讓舊的結果不算數。

資料全部是編造的；直接呼叫。
"""

import os, sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from types import SimpleNamespace  # noqa: E402

from checklist_samples import *  # noqa: E402,F403
import build_snapshot  # noqa: E402
import targets  # noqa: E402

MONEY, LOOK = "電子/測試內容/金額顯示#1", "電子/測試內容/遊戲動畫#1"
FIVE = ["G1", "G2", "G3", "G4", "G5"]


class Targets(unittest.TestCase):
    def provider(self, session, changes=(), **over):
        """照這份計畫，第一間遊戲商要測的對象。"""
        plan, snapshot = mk_plan(session, **over), snap(session)
        entries, index = {entry["id"]: entry for entry in plan["entries"]}, build_snapshot.index_items(snapshot)
        return targets.ProviderTargets(SimpleNamespace(plan=plan, entries=entries, snapshot=snapshot, index=index, changes=changes), plan["providers"][0])

    def games(self, provider, item_id=MONEY):
        return [game for game, _ in provider.of(provider.entries[item_id])]

    def test_games_of_the_second_member_are_for_items_that_bet_on_each_game(self):
        """第二個會員的遊戲也要測的項目：逐款遊戲測、而且要下注的。看的是範圍與 needs，不看種類。"""
        s, _ = std_session(self)
        for name, over, games in (
            ("bets_on_each_game", dict(needs=["look", "bet"]), [*FIVE, "G8"]),
            ("with_reports_too", dict(kind="report_field", needs=["look", "bet", "reports"]), [*FIVE, "G8"]),
            ("any_kind", dict(kind="visual", needs=["look", "bet"]), [*FIVE, "G8"]),
            ("does_not_bet", dict(needs=["look"]), FIVE),
            ("reads_reports_only", dict(kind="record_match", needs=["look", "reports"]), FIVE),
            ("once_for_the_provider", dict(scope="provider", needs=["look", "bet"]), [None]),
        ):
            with self.subTest(name):
                self.assertEqual(self.games(self.provider(s, entries=edit("金額顯示#1", **over))), games)
        self.assertEqual(self.games(self.provider(s), LOOK), FIVE)
        entrance = self.provider(s, entries=edit("金額顯示#1", scope="entrance", needs=["look", "bet"]))
        self.assertEqual(entrance.of(entrance.entries[MONEY]), [(None, "9001/1")])

    def test_a_game_listed_for_both_members_is_tested_once(self):
        """新遊戲商每一款都是主要會員要測的；第二個會員也列到的那一款不會變成兩個對象。"""
        s, _ = std_session(self)
        both = lambda ps: [{**ps[0], "games": [{"name": f"G{n}", "role": "main"} for n in range(1, 9)] + [{"name": "G8", "role": "second_member"}]}]
        provider = self.provider(s, providers=both)
        self.assertEqual((self.games(provider), provider.second_games()), ([f"G{n}" for n in range(1, 9)], []))

    def test_replaced_game_stays_with_the_main_member(self):
        s, _ = std_session(self)
        shared = lambda ps: [{**ps[0], "games": [game for game in ps[0]["games"] if game["role"] != "second_member"] + [{"name": "G6", "role": "second_member"}]}]
        replaced = [{"type": "substitute", "provider": "甲", "from": "G1", "to": "G6"}]
        before, after = self.provider(s, providers=shared), self.provider(s, replaced, providers=shared)
        self.assertEqual((self.games(before), before.second_games()), ([*FIVE, "G6"], ["G6"]))
        self.assertEqual((self.games(after), after.second_games()), (["G6", *FIVE[1:]], []))  # 換上來當替補以後，就是主要會員測的

    def test_without_a_second_member(self):
        s, _ = std_session(self)
        alone = self.provider(s, members=MEMBERS[:1])
        self.assertEqual((self.games(alone), alone.second_games()), (FIVE, []))

    def test_nothing_about_members_or_program_judging_is_left(self):
        s, _ = std_session(self)
        provider = self.provider(s)
        for name in ("member_of", "members_for", "main_member", "second_member"):
            with self.subTest(name):
                self.assertFalse(hasattr(provider, name))
        self.assertFalse(hasattr(targets, "SECOND_MEMBER_MONEY"))
        self.assertEqual(targets.JUDGED_BY, ("scope", "expect", "fail_when", "motion"))  # 種類不在裡面：它只是說明用的標籤

    def test_only_the_chosen_items_are_needed(self):
        s, _ = std_session(self)
        launch = "電子/測試內容/遊戲入口圖#1"
        self.assertEqual(len(self.provider(s).items), 9)
        chosen = self.provider(s, only=[launch, LOOK])
        self.assertEqual(chosen.items, [launch, LOOK, "case/2"])  # 判定它的 case 也要
        self.assertTrue(chosen.needs("case/2", "G1", None))
        self.assertFalse(chosen.needs("case/1", None, None))

    def test_item_left_out_of_the_plan_is_still_an_item(self):
        """計畫沒有說只測幾項，卻少了一項：照樣要列出來。"""
        s, _ = std_session(self)
        self.assertIn(LOOK, self.provider(s, entries=lambda es: [entry for entry in es if entry["id"] != LOOK]).items)

    def test_changing_what_is_expected_makes_another_basis(self):
        """改了預期、未通過的情況、範圍、動畫、由誰判定、手機版或第二個會員，舊的結果不再算數；只改做法的文字或種類，照樣算數。"""
        s, _ = std_session(self)
        def basis(**kw):
            provider = self.provider(s, entries=edit("金額顯示#1", **kw))
            return targets.basis_of(provider.index[MONEY], provider.entries[MONEY])
        for change in (dict(scope="provider"), dict(expect="別的"), dict(fail_when="別的"), dict(motion=True), dict(own_test=False),
                       dict(needs=["look", "bet", "mobile"]), dict(needs=["look", "bet", "second_account"])):
            with self.subTest(change):
                self.assertNotEqual(basis(), basis(**change))
        for change in (dict(method={"source": "supplement", "text": "換一種做法"}), dict(method={"source": "case", "text": "照 test case"}),  # 以前改了就要重測
                       dict(kind="record_match"), dict(kind="visual", method={"source": "supplement", "text": "換一種做法"}),  # 以前改了就要重測
                       dict(needs=["look", "bet", "activity"]), dict(search_places=["遊戲選單", "大廳"]), dict(is_launch=True), dict(governs=["case/1"])):
            with self.subTest(change):
                self.assertEqual(basis(), basis(**change))

    def test_the_basis_is_made_of_these_and_nothing_else(self):
        """依據剛好是這幾樣：少一樣，改了它舊的結果還算數；多一樣，不相干的修改會讓全部要重測。"""
        s, _ = std_session(self)
        provider = self.provider(s)
        item, entry = provider.index[MONEY], provider.entries[MONEY]
        made_of = {"scope": entry["scope"], "expect": entry["expect"], "fail_when": entry["fail_when"], "motion": entry["motion"],
                   "by_cases": False, "seen_with": [], "item": item["hash"], "entrance": "9001/1"}
        self.assertEqual(provider.basis(MONEY), sha256(json.dumps(made_of, ensure_ascii=False, separators=(",", ":"), sort_keys=True)))
        self.assertEqual(targets.basis_of(item, {**entry, "needs": ["second_account", "look", "mobile"]}, "9001/1"),
                         sha256(json.dumps({**made_of, "seen_with": ["mobile", "second_account"]}, ensure_ascii=False, separators=(",", ":"), sort_keys=True)))

    def test_fields_of_the_old_plan_are_not_read(self):
        """計畫不再有 params、also_look：沒有這兩欄照樣算得出來，舊計畫留著的也不影響結果。"""
        s, _ = std_session(self)
        without = lambda entries: [{key: value for key, value in entry.items() if key not in ("params", "also_look")} for entry in entries]
        with_them = lambda entries: [{**entry, "params": {"about": "debit"}, "also_look": True} for entry in without(entries)]
        found = []
        for change in (without, with_them):
            provider = self.provider(s, entries=change)
            found.append((provider.basis(LOOK), provider.basis(MONEY), self.games(provider), provider.covers(LOOK)))
        self.assertEqual(found[0], found[1])

    def test_another_main_entrance_makes_another_basis(self):
        """從舊入口測的結果，換了主要入口以後不能再算數；另一個入口的狀態改了沒有關係。"""
        s, _ = std_session(self)
        entrance = lambda name, state="開啟", main=False: {"id": name, "state": state, "main": main}
        def found(*entrances):
            provider = self.provider(s, providers=lambda ps: [{**ps[0], "entrances": list(entrances)}])
            return provider.basis(LOOK), provider.covers(LOOK)
        before = found(entrance("9001/1", main=True), entrance("8002/1"))
        self.assertEqual(found(entrance("9001/1", main=True), entrance("8002/1", "關閉")), before)
        for old, new in zip(before, found(entrance("9001/1"), entrance("8002/1", main=True))):
            self.assertNotEqual(old, new)
        self.assertEqual(before[1][LOOK]["basis_sha256"], before[0])  # 裁決整項時記的，跟結果列的是同一個算法


if __name__ == "__main__":
    unittest.main()
