"""stake_sampling.py：每款抽幾種投注額，全部遊戲合起來每一種都下到。"""
import os
import sys
import unittest

sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "scripts"))

from stake_sampling import FEW, choose

EIGHTEEN = [str(n) for n in (1, 2, 3, 5, 8, 10, 15, 20, 30, 50, 80, 100, 200, 300, 500, 800, 1000, 1500)]


def run_provider(lists, seed="甲"):
    """依序替每一款遊戲抽，回傳每款抽到的。"""
    covered, picks = [], []
    for nth, stakes in enumerate(lists):
        picks.append(choose(stakes, covered, len(lists) - nth, f"{seed}|{nth}"))
        covered += picks[-1]
    return picks


class ChooseTest(unittest.TestCase):
    def test_five_games_cover_every_stake(self):
        picks = run_provider([EIGHTEEN] * 5)
        self.assertEqual({stake for pick in picks for stake in pick}, set(EIGHTEEN))

    def test_each_game_gets_only_a_few(self):
        for pick in run_provider([EIGHTEEN] * 5):
            self.assertLessEqual(len(pick), 6)
            self.assertGreaterEqual(len(pick), 1 + FEW)

    def test_the_lowest_comes_first_and_order_is_kept(self):
        for pick in run_provider([EIGHTEEN] * 5):
            self.assertEqual(pick[0], "1")
            self.assertEqual(pick, [stake for stake in EIGHTEEN if stake in pick])

    def test_many_games_still_get_a_few_each(self):
        picks = run_provider([EIGHTEEN] * 40)
        self.assertEqual({len(pick) for pick in picks}, {1 + FEW})

    def test_one_game_gets_every_stake(self):
        self.assertEqual(run_provider([EIGHTEEN]), [EIGHTEEN])

    def test_few_choices_are_all_taken(self):
        self.assertEqual(choose(["1", "2"], [], 9, "甲"), ["1", "2"])
        self.assertEqual(choose(["0.20"], ["0.2"], 1, "甲"), ["0.20"])

    def test_same_amount_written_differently_counts_as_covered(self):
        pick = choose(["1", "2.00", "3", "4", "5", "6"], ["2", "3"], 3, "甲")
        self.assertEqual(pick, ["1", "4", "5", "6"])

    def test_same_seed_same_result_and_other_seed_differs(self):
        self.assertEqual(run_provider([EIGHTEEN] * 5), run_provider([EIGHTEEN] * 5))
        self.assertNotEqual(run_provider([EIGHTEEN] * 5), run_provider([EIGHTEEN] * 5, seed="乙"))


if __name__ == "__main__":
    unittest.main()
