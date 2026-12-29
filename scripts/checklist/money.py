#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""money.py — 把畫面上的金額文字變成數字，並比對兩個金額。不是命令列程式，由其他程式以 import 使用。

  - 金額一律存畫面上的文字，要算的時候才用 amount() 變成 Decimal；不用浮點數。
  - 看不懂的文字（空白、「-」、萬、K、括號）是 None，不猜。
  - 兩邊的小數位數不同時，截到較少的那一邊再比，但至少比到兩位：沒有小數的當成 .00，不能因為一邊只顯示整數就算相同。
  - 差 0.01 以內算相同，另外標出來（off_by_cent），列在報告的「其他發現」。
"""
import re
from decimal import ROUND_DOWN, Decimal

import common

MONEY = re.compile(r"([+-]?)(?:NT\$|TWD|\$)?\s*([+-]?)((?:\d{1,3}(?:,\d{3})+|\d+)(?:\.\d+)?)", re.I)
PLACES = 2  # 至少比到小數第幾位
CENT = Decimal("0.01")


def amount(text):
    """畫面上的金額文字變成 Decimal；看不懂就是 None。"""
    found = MONEY.fullmatch(common.norm(text)) if isinstance(text, str) else None
    if not found or (found[1] and found[2]):
        return None
    value = Decimal(found[3].replace(",", ""))
    return -value if "-" in (found[1], found[2]) else value


def places(value):
    return max(0, -value.as_tuple().exponent)


def compare(one, other):
    """兩個 Decimal 是 equal（相同）、off_by_cent（差 0.01）還是 differs（不同）。"""
    unit = Decimal(1).scaleb(-max(PLACES, min(places(one), places(other))))
    gap = abs(one.quantize(unit, ROUND_DOWN) - other.quantize(unit, ROUND_DOWN))
    return "equal" if gap == 0 else "off_by_cent" if gap <= CENT else "differs"


def total(values):
    return sum(values, Decimal(0))


def text_of(value):
    """Decimal 變回文字：不用科學記號，去掉尾端多餘的 0。"""
    text = f"{value:f}"
    text = text.rstrip("0").rstrip(".") if "." in text else text
    return "0" if text in ("-0", "") else text
