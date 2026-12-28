#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""kinds.py — 檢查種類，以及一筆結果列在什麼情況算數、結果是什麼。不是命令列程式，由其他程式以 import kinds 使用。

judge() 是唯一決定一筆結果列值多少的地方。能由程式算的種類（judge 是 program），結果由程式算，AI 填的不算數。
欄位與代碼的說明寫在 docs/checklist-run.md；那份文件裡的種類表要跟 KINDS 相同（測試會核對）。
"""
from common import fill_name, is_said, norm

STAGE_AVAILABLE = 1  # 做到第幾段；更後面的種類與能力一律還不能用

KINDS = {
    "visual": {"label": "目視", "judge": "ai", "stage": 1},
    "text_match": {"label": "文字比對", "judge": "program", "stage": 1},
    "precheck": {"label": "事前確認", "judge": "ai", "stage": 1},
    "money": {"label": "下注金額", "judge": "program", "stage": 2},
    "wallet_carry": {"label": "額度帶入帶出", "judge": "program", "stage": 2},
    "record_match": {"label": "紀錄比對", "judge": "program", "stage": 2},
    "report_field": {"label": "報表欄位", "judge": "program", "stage": 2},
    "flow": {"label": "流程行為", "judge": "program", "stage": 2},
    "blocked": {"label": "應被擋下", "judge": "program", "stage": 3},
    "unaffected": {"label": "不應受影響", "judge": "program", "stage": 3},
    "report_total": {"label": "報表合計", "judge": "program", "stage": 4},
}
# 一個項目需要什麼才能測，各在第幾段開放：看畫面、下注、讀報表、第二個帳號、改設定、活動
CAPABILITIES = {"look": 1, "bet": 2, "reports": 2, "second_account": 2, "settings": 3, "activity": 4}

VERDICTS = ("pass", "fail", "no_feature", "cannot_test")
CANNOT_TEST_REASONS = {
    "no_win_in_rounds": "輪數上限內沒有中獎",
    "precondition_missing": "缺前置條件",
    "environment_down": "環境不通",
    "bo_not_reported": "後台到時限仍未回報",
    "ingame_record_missing": "遊戲內紀錄到時限仍未出現",
}
SKIP_REASONS = {
    "no_method": "沒有測法",
    "capability_off": "這一版還不能測",
    "no_account": "缺帳號",
    "tester_excluded": "測試人員指定不測",
}
MONEY_TERMS = ("金額", "額度", "派彩", "扣款", "餘額", "注單", "輸贏")  # 文字裡有這些字的項目，不能只靠看畫面判定
BET_TERMS = ("下注", "投注")  # 有這些字、又不下注就測的項目，列在確認畫面請測試人員核對
LATE_WRITE_MINUTES = 30  # 寫入時間比證據晚超過這麼久，列為事後補登

# 一筆結果列不算數的原因；evidence_changed 由 checks_validate.py 判斷
PROBLEM_LABELS = {
    "kind_not_available": "這一版還不能做這種檢查",
    "evidence_missing": "沒有證據檔",
    "search_incomplete": "該找的地方沒有找完",
    "reason_missing": "沒有寫無法測試的原因",
    "observed_missing": "沒有寫看了什麼、看到什麼",
    "motion_needs_three": "動畫要三張不同時間的截圖",
    "motion_same_image": "動畫的截圖內容都一樣，看不出有在動",
    "empty_side": "比對的其中一邊沒有文字",
    "same_place": "比對的兩邊寫的是同一個地方",
    "answer_not_allowed": "答案不在可選的答案裡",
    "verdict_not_allowed": "這種檢查不能填這個結果",
    "evidence_changed": "證據檔在登記後被改過或不見了",
    "entry_changed": "清單或計畫改過，這筆不再算數",
}


class NotCounted(Exception):
    """這筆結果列不算數；參數是 PROBLEM_LABELS 的代碼。"""


def allowed_answers(precheck_item):
    """事前確認的一題可以填的答案：是、否，加上那一列在表單裡已經出現過的值。"""
    return list(dict.fromkeys(["是", "否", *precheck_item.get("values_seen", [])]))


def _judge_no_feature(row, entry):
    """計畫列出的地方都找過，而且每一處都有截圖。{遊戲商} 換成名稱再比，兩種寫法都可以。"""
    files = len(row["evidence"])
    named = lambda place: norm(fill_name(place or "", row["provider"]))
    searched = {named(s.get("place")) for s in row["observed"].get("searched") or []
                if type(s.get("evidence")) is int and 0 <= s["evidence"] < files}
    if any(named(place) not in searched for place in entry["search_places"]):
        raise NotCounted("search_incomplete")
    return "no_feature"


def _judge_cannot_test(row):
    if row.get("reason_code") not in CANNOT_TEST_REASONS:
        raise NotCounted("reason_missing")
    return "cannot_test"


def _judge_visual(row, entry):
    if row["verdict"] not in ("pass", "fail"):
        raise NotCounted("verdict_not_allowed")
    if not all(is_said(row["observed"].get(key)) for key in ("looked_at", "seen")):
        raise NotCounted("observed_missing")
    if entry["motion"] and len({e["mtime_epoch"] for e in row["evidence"]}) < 3:
        raise NotCounted("motion_needs_three")
    if entry["motion"] and row["verdict"] == "pass" and len({e["sha256"] for e in row["evidence"]}) < 2:
        raise NotCounted("motion_same_image")
    return row["verdict"]


def texts_differ(observed):
    """文字比對的兩處寫的不同；沒有兩處可以比的是 False。"""
    texts = [norm(observed[side]["text"]) for side in ("a", "b") if side in observed]
    return len(texts) == 2 and texts[0] != texts[1]


def _judge_text_match(row):
    sides = [row["observed"].get(side) for side in ("a", "b")]
    if not all(isinstance(side, dict) and is_said(side.get("where")) and isinstance(side.get("text"), str) for side in sides):
        raise NotCounted("observed_missing")
    if norm(sides[0]["where"]) == norm(sides[1]["where"]):  # 同一個地方跟自己比，永遠相同
        raise NotCounted("same_place")
    if not all(norm(side["text"]) for side in sides):
        raise NotCounted("empty_side")
    return "fail" if texts_differ(row["observed"]) else "pass"


def _judge_precheck(row, entry):
    if row["observed"].get("answer") not in entry["allowed"]:
        raise NotCounted("answer_not_allowed")
    return "answered"


def _verdict(row, entry):
    """這筆結果列的結果；不算數就丟 NotCounted。順序有意義：前面的規則先決定。"""
    if row["kind"] != entry["kind"]:
        raise NotCounted("entry_changed")
    if KINDS[row["kind"]]["stage"] > STAGE_AVAILABLE:
        raise NotCounted("kind_not_available")
    if not row["evidence"]:
        raise NotCounted("evidence_missing")
    if row["verdict"] == "no_feature":
        return _judge_no_feature(row, entry)
    if row["verdict"] == "cannot_test":
        return _judge_cannot_test(row)
    if row["kind"] == "visual":
        return _judge_visual(row, entry)
    if row["kind"] == "text_match":
        return _judge_text_match(row)
    return _judge_precheck(row, entry)


def judge(row, entry):
    """一筆結果列算不算數、結果是什麼。

    row 是結果列；entry 是計畫裡的那一項，事前確認另外要有 "allowed"（可以填的答案）。
    回傳 {"problems": [代碼], "evaluated": 算不算數, "verdict": 結果或 None}。
    程式算出的結果跟 AI 填的不同時，用程式算的，並在 problems 註明 ai_verdict_differs；這筆仍然算數。
    """
    try:
        verdict = _verdict(row, entry)
    except NotCounted as e:
        return {"problems": list(e.args), "evaluated": False, "verdict": None}
    differs = verdict != row["verdict"]
    return {"problems": ["ai_verdict_differs"] if differs else [], "evaluated": True, "verdict": verdict}
