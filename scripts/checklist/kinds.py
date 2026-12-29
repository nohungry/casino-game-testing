#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""kinds.py — 檢查種類的名稱、各種代碼的說法，以及一筆結果列該寫的有沒有寫齊。不是命令列程式，由其他程式以 import kinds 使用。

每一項通不通過由 AI 看畫面決定，金額也由 AI 自己算；這裡不計算、不比對。種類只是說明用的標籤，不決定誰判定。
judge() 只看一筆結果列該寫的有沒有寫齊：寫齊了，結果就是 AI 寫的那一個；沒寫齊就不算數。
寫入時（checks_append.py）與重算時（checks_validate.py）用的是同一個 judge()。
欄位與代碼的說明寫在 docs/checklist-run.md；那份文件裡的種類表與代碼表要跟這裡相同（測試會核對）。
"""
from common import fill_name, is_said, norm

KINDS = {
    "visual": {"label": "目視"},
    "text_match": {"label": "文字比對"},
    "precheck": {"label": "事前確認"},
    "money": {"label": "下注金額"},
    "wallet_carry": {"label": "額度帶入帶出"},
    "record_match": {"label": "紀錄比對"},
    "report_field": {"label": "報表欄位"},
    "flow": {"label": "流程行為"},
    "blocked": {"label": "應被擋下"},
    "unaffected": {"label": "不應受影響"},
    "report_total": {"label": "報表合計"},
}
# 測一個項目需要什麼
NEEDS = {
    "look": "看畫面",
    "mobile": "看手機版畫面",
    "bet": "下注",
    "reports": "讀報表",
    "second_account": "用第二個會員",
    "settings": "改後台設定",
    "activity": "站上要有活動",
}

VERDICTS = ("pass", "fail", "no_feature", "cannot_test")
CANNOT_TEST_REASONS = {
    "no_win_in_rounds": "輪數上限內沒有中獎",
    "precondition_missing": "缺前置條件",
    "environment_down": "環境不通",
    "bo_not_reported": "後台到時限仍未回報",
    "ingame_record_missing": "遊戲內紀錄到時限仍未出現",
    "balance_short": "餘額不足，而且不能補",
    "result_not_out": "到時限還沒有開獎或結算",
}
SKIP_REASONS = {
    "no_method": "沒有測法",
    "settings_off": "設定檔沒有開放改設定（TEST_ACCOUNTS 是 none）",
    "no_account": "缺帳號",
    "other_site": "要在別的站測，另外開一次",
    "tester_excluded": "測試人員指定不測",
}
BET_TERMS = ("下注", "投注")  # 項目的文字有這些字、計畫卻沒有要下注的，確認畫面會列出來請測試人員核對
LATE_WRITE_MINUTES = 30  # 寫入時間比證據晚超過這麼久，列為事後補登

# 一筆結果列不算數的原因。前八個由 judge() 判斷；evidence_changed、corrected 由 checks_validate.py 判斷，entry_changed 兩邊都會
PROBLEM_LABELS = {
    "evidence_missing": "沒有證據檔",
    "search_incomplete": "該找的地方沒有找完",
    "reason_missing": "沒有寫無法測試的原因",
    "observed_missing": "沒有寫看了什麼、看到什麼",
    "motion_needs_three": "動畫要三張不同時間的截圖",
    "motion_same_image": "動畫的截圖內容都一樣，看不出有在動",
    "answer_not_allowed": "答案不在可選的答案裡",
    "verdict_not_allowed": "這種檢查不能填這個結果",
    "evidence_changed": "證據檔在登記後被改過或不見了",
    "entry_changed": "清單或計畫改過，這筆不再算數",
    "corrected": "後來的一筆更正了它，這筆不再算數",
}


class NotCounted(Exception):
    """這筆結果列不算數；參數是 PROBLEM_LABELS 的代碼。"""


def require(condition, code):
    if not condition:
        raise NotCounted(code)


def check_text(kind):
    """這種檢查給人看的說法。"""
    return KINDS[kind]["label"]


def allowed_answers(precheck_item):
    """事前確認的一題可以填的答案：是、否，加上那一列在表單裡已經出現過的值。"""
    return list(dict.fromkeys(["是", "否", *precheck_item.get("values_seen", [])]))


def texts_differ(observed):
    """observed 寫了兩處的文字（a、b 各有 text），而且兩處不同。沒有寫、只寫一處、寫的不是文字，都是 False。

    只用來提醒：AI 寫通過、兩處的文字卻不同時，報告會列出來；結果仍然是 AI 寫的。
    """
    sides = [observed.get(side) for side in ("a", "b")]
    texts = [norm(side["text"]) for side in sides if isinstance(side, dict) and isinstance(side.get("text"), str)]
    return len(texts) == 2 and texts[0] != texts[1]


def _no_feature(row, entry):
    """計畫列出的地方都找過，而且每一處都有截圖。{遊戲商} 換成名稱再比，兩種寫法都可以。"""
    files = len(row["evidence"])
    named = lambda place: norm(fill_name(place or "", row["provider"]))
    written = row["observed"].get("searched")
    searched = {named(s.get("place")) for s in (written if isinstance(written, list) else [])
                if isinstance(s, dict) and isinstance(s.get("place"), str) and type(s.get("evidence")) is int and 0 <= s["evidence"] < files}
    require(all(named(place) in searched for place in entry["search_places"]), "search_incomplete")


def _looked(row, entry):
    """通過或未通過：要寫看了什麼、看到什麼。動畫類另外要三張不同時間的截圖，寫通過的話內容不能全部相同。"""
    require(row["verdict"] in ("pass", "fail"), "verdict_not_allowed")
    require(all(is_said(row["observed"].get(key)) for key in ("looked_at", "seen")), "observed_missing")
    if entry["motion"]:
        require(len({file["mtime_epoch"] for file in row["evidence"]}) >= 3, "motion_needs_three")
        require(row["verdict"] == "fail" or len({file["sha256"] for file in row["evidence"]}) > 1, "motion_same_image")


def _check(row, entry):
    """該寫的沒有寫齊就丟 NotCounted。順序有意義：前面的規則先決定。每一種種類都一樣，只有事前確認填的是答案。"""
    require(row["kind"] == entry["kind"], "entry_changed")
    require(row["evidence"], "evidence_missing")
    if row["kind"] == "precheck":
        require(row["verdict"] == "answered", "verdict_not_allowed")
        require(row["observed"].get("answer") in entry["allowed"], "answer_not_allowed")
    elif row["verdict"] == "no_feature":
        _no_feature(row, entry)
    elif row["verdict"] == "cannot_test":
        require(row.get("reason_code") in CANNOT_TEST_REASONS, "reason_missing")
    else:
        _looked(row, entry)


def judge(row, entry):
    """一筆結果列算不算數、結果是什麼。

    row 是結果列，evidence 是寫入時記下的 {"path", "mtime_epoch", "sha256"}；entry 是計畫裡的那一項，事前確認另外要有 "allowed"（可以填的答案）。
    回傳 {"problems": [PROBLEM_LABELS 的代碼], "evaluated": 算不算數, "verdict": 結果或 None}。
    算數的時候，結果就是 AI 寫的那一個：程式不另外算，也不改。
    """
    try:
        _check(row, entry)
    except NotCounted as e:
        return {"problems": list(e.args), "evaluated": False, "verdict": None}
    return {"problems": [], "evaluated": True, "verdict": row["verdict"]}
