"""money.py：金額文字與比對。"""
import os
import sys
import unittest
from decimal import Decimal

sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "scripts", "checklist"))

import money


class AmountTest(unittest.TestCase):
    def test_what_a_screen_shows(self):
        for text, value in (("1,234.50", "1234.50"), ("NT$1", "1"), ("$ 2.5", "2.5"), ("-3", "-3"), ("-$3", "-3"), ("$-3", "-3"), ("+4.00", "4.00"),
                            (" 5\u200b ", "5"), ("TWD 6", "6"), ("1234567", "1234567")):
            self.assertEqual(money.amount(text), Decimal(value), text)

    def test_unreadable_is_none(self):
        for text in ("", "-", "遊戲商未提供", "1.2萬", "3K", "(5)", "1,23", "12,34.5", "1.2.3", "--1", "+-1", "1 2", None, 5):
            self.assertIsNone(money.amount(text), text)


class CompareTest(unittest.TestCase):
    def check(self, one, other, result):
        self.assertEqual(money.compare(Decimal(one), Decimal(other)), result)
        self.assertEqual(money.compare(Decimal(other), Decimal(one)), result)

    def test_the_longer_one_is_cut_to_the_shorter(self):
        self.check("123.456", "123.45", "equal")
        self.check("123.459", "123.45", "equal")
        self.check("-0.019", "-0.01", "equal")

    def test_one_cent_is_marked(self):
        self.check("123.456", "123.46", "off_by_cent")
        self.check("10.00", "10.01", "off_by_cent")

    def test_more_than_one_cent_differs(self):
        self.check("10.00", "10.02", "differs")
        self.check("0", "0.5", "differs")

    def test_a_whole_number_is_not_equal_to_one_with_decimals(self):
        self.check("100", "100.50", "differs")
        self.check("100", "100.00", "equal")

    def test_text_of(self):
        for value, text in (("10.00", "10"), ("0.50", "0.5"), ("1E+3", "1000"), ("-0.00", "0"), ("100", "100")):
            self.assertEqual(money.text_of(Decimal(value)), text)

    def test_total(self):
        self.assertEqual(money.total([]), Decimal(0))
        self.assertEqual(money.total([Decimal("0.1"), Decimal("0.2")]), Decimal("0.3"))


if __name__ == "__main__":
    unittest.main()
