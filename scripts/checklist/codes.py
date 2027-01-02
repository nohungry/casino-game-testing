#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""codes.py — 計畫裡要改的後台設定用的代碼，以及給人看的說法。不是命令列程式，由其他程式以 import 使用。

  - SETTINGS：可以改的後台設定。不在這裡的設定一律不改（密碼、權限、金流都不在裡面）。
  - LEVELS：設定改在哪一層。
  - TIMINGS：什麼時候改、什麼時候改回。
在後台的哪一頁改、改成什麼、怎麼改回，是計畫裡 AI 寫的文字（page、to），印在確認畫面給測試人員看；程式不比對頁面內容。
"""

# 代理的設定由測試人員事先設定好，AI 不改：沒有一種設定的 levels 有 agent；代理這個代碼留著，給擋下時的說明用
LEVELS = {"member": "會員", "agent": "代理", "site": "整站的入口", "bill": "注單"}

# label：給人看的名稱；levels：這種設定可以改在哪幾層（LEVELS 的代碼）
SETTINGS = {
    "bet_ban": {"label": "禁止下注", "levels": ("member",)},
    "balance_cap": {"label": "餘額上限", "levels": ("member",)},
    "gift": {"label": "贈禮功能", "levels": ("member",)},
    "provider_switch": {"label": "遊戲商開關", "levels": ("member",)},
    "live_limit": {"label": "真人限紅", "levels": ("member",)},
    "hall_switch": {"label": "遊戲館開關", "levels": ("site",)},
    "maintenance_now": {"label": "緊急維護", "levels": ("site",)},
    "maintenance_plan": {"label": "例行維護", "levels": ("site",)},
    "credit": {"label": "額度增減", "levels": ("member",)},
    "bill_delete": {"label": "刪除並恢復注單", "levels": ("bill",)},
}
TIMINGS = {"prepare": "準備", "test": "測試"}  # 準備：為了能開始測，整個階段維持；測試：為了測某一項，測完就改回
