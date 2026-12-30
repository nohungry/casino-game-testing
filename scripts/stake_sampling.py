#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""stake_sampling.py — 決定一款遊戲要下哪幾種投注額。不是命令列程式，由其他程式以 import 使用。

規則（測試環境）：
  - 每款遊戲先下最低的一種，再隨機抽幾種（至少 FEW 種；可以選的不到這麼多就全部）。
  - 先抽同一間遊戲商還沒有下過的。剩下的遊戲愈少，一款要抽的就愈多，所以全部遊戲測完時，每一種投注額都下過。
  - 抽哪幾種由程式決定，不由 AI 挑。同一個 seed 每次結果都相同，事後可以重算。
"""
import random
from decimal import Decimal

FEW = 3  # 最低的那一種以外，每款遊戲至少再抽幾種


def choose(stakes, covered, games_left, seed, few=FEW):
    """這款遊戲要下的投注額，依原本由低到高的順序。

    stakes：這款遊戲可以選的投注額（畫面上的文字，由低到高）。covered：同一間遊戲商已經下過的。
    games_left：還沒抽過的遊戲有幾款，含這一款。
    """
    lowest, *others = stakes
    done = {Decimal(stake) for stake in covered}
    new = [stake for stake in others if Decimal(stake) not in done]
    old = [stake for stake in others if Decimal(stake) in done]
    share = -(-len(new) // max(games_left, 1))  # 沒下過的平均分給剩下的遊戲，無條件進位
    draw = random.Random(seed)
    picked = draw.sample(new, min(max(few, share), len(new)))
    picked += draw.sample(old, min(max(few - len(picked), 0), len(old)))
    return [stake for stake in stakes if stake == lowest or stake in picked]
