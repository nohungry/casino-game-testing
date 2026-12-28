#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""states.py — 一個項目的狀態怎麼決定、怎麼彙總。只有規則，不讀檔；由 status.py 使用。

  - target_state()：一項在一個對象（一款遊戲、一個入口或整間遊戲商）上的狀態。
  - roll_up()：一項在各款遊戲的狀態，合成這一項的狀態。
  - combine()：全檢表的一項同時由自己與幾個 case 判定時，合成一個狀態。
"""
RESULTS = ("pass", "fail", "no_feature", "cannot_test", "answered")  # 已經有結果
OPEN = ("not_tested", "unaudited", "pending_human")  # 還沒有結果
STATES = (*RESULTS, *OPEN, "excluded")

# 四種結果用清單存檔的 verdict_labels（跟表單的下拉選單相同）
STATE_LABELS = {"answered": "已回答", "not_tested": "沒測", "unaudited": "待複查", "pending_human": "待人工確認", "excluded": "指定不測"}
REASON_LABELS = {
    "new_rows_after_ruling": "裁決後又有新的紀錄",
    "ruled": "測試人員裁決",
    "rows_rejected": "紀錄被拒絕",
    "no_valid_row": "還沒有紀錄",
    "fail_then_pass": "先未通過後通過",
    "fail_not_reproduced": "未通過只出現一次，還沒重現",
    "answers_differ": "前後答案不同",
    "auditor_disagrees": "複查不同意",
    "first_no_feature": "第一次判定無此功能",
    "cannot_test_unconfirmed": "無法測試，待確認",
    "all_cannot_test": "每款遊戲都無法測試",
    "precheck_says_exists": "事前確認說有這個功能",
    "no_plan_entry": "計畫裡沒有這一項",
}
# 同一個對象有好幾種結果時，取最前面的（由差到好）
WORST_FIRST = ("fail", "cannot_test", "no_feature", "pass", "answered")
# 彙總時，有任何一個就是它
FIRST_MATCH = ("fail", "pending_human", "unaudited", "not_tested", "pass")


def _verdict_of(counted):
    """算數的結果列合起來是什麼，回傳（結果, 還不能算結果的原因）。"""
    verdicts = [row["verdict"] for row in counted]
    if "fail" in verdicts and "pass" in verdicts[verdicts.index("fail"):]:
        return None, "fail_then_pass"
    if verdicts.count("fail") == 1:
        return None, "fail_not_reproduced"
    verdict = next(v for v in WORST_FIRST if v in verdicts)
    if verdict == "answered" and len({row["answer"] for row in counted}) > 1:
        return None, "answers_differ"
    return verdict, None


def target_state(rows, rulings, audits, remembered):
    """一個對象的狀態：{"state", "reason", "rows": [結果列的編號], "answer"}。

    rows 與 rulings 是這個對象的結果列與有效的裁決，依編號排好；audits 是複查紀錄；
    remembered 是測試人員以前決定過「這間遊戲商沒有這個功能」。依序判斷，先符合的決定：
      1. 有裁決：照最新的裁決。裁決之後又有新的結果列，就要重新確認。
      2. 沒有算數的結果列：沒測。
      3. 先未通過、後通過：待人工確認。未通過只有一次：還沒重現，算沒測。答案前後不同：待人工確認。
      4. 其他取最差的結果，而且決定結果的那幾筆都要複查過：不同意就待人工確認，還沒複查就待複查。
      5. 第一次判定無此功能：待人工確認。
    """
    numbers = [row["seq"] for row in rows]

    def state(name, reason=None, answer=None):
        return {"state": name, "reason": reason, "rows": numbers, "answer": answer}

    if rulings:
        newest = max(rulings, key=lambda ruling: ruling["seq"])
        if any(number > newest["seq"] for number in numbers):
            return state("pending_human", "new_rows_after_ruling")
        return state(newest["verdict"], "ruled", newest["answer"])
    counted = [row for row in rows if row["valid"] and row["evaluated"]]
    if not counted:
        return state("not_tested", "rows_rejected" if rows else "no_valid_row")
    verdict, reason = _verdict_of(counted)
    if reason:
        return state("not_tested" if reason == "fail_not_reproduced" else "pending_human", reason)
    to_review = {row["row_sha256"] for row in counted if row["verdict"] == verdict and row["needs_audit"]}
    if any(audit["row_sha256"] in to_review and audit["state"] == "disagree" for audit in audits):
        return state("pending_human", "auditor_disagrees")
    if to_review - {audit["row_sha256"] for audit in audits}:
        return state("unaudited")
    if verdict == "no_feature" and not remembered:
        return state("pending_human", "first_no_feature")
    return state(verdict, answer=counted[-1]["answer"])


def _merge(states, otherwise):
    if not states:
        raise ValueError("沒有任何狀態可以彙總")
    found = next((state for state in FIRST_MATCH if state in states), None)
    return found or ("no_feature" if set(states) == {"no_feature"} else otherwise)


def roll_up(states):
    """各款遊戲（或入口）的狀態合成一項的狀態。全部無法測試（可能夾著無此功能）時要測試人員確認。"""
    return _merge(states, "pending_human")


def combine(states):
    """全檢表的一項由幾個部分判定時的狀態。部分是無法測試的，都已經由測試人員裁決過。"""
    return _merge(states, "cannot_test")
