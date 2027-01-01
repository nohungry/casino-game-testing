#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""states.py — 一個項目的狀態怎麼決定、怎麼彙總。只有規則，不讀檔；status.py、audit.py、checks_append.py、bug_rules.py 都用這裡的規則。

一筆結果列通不通過是 AI 寫的（kinds.judge 只看該寫的有沒有寫齊）。這裡不改它，只決定幾筆合起來算什麼、還差哪一步。

  - target_state()：一項在一個對象（一款遊戲、一個入口或整間遊戲商）上的狀態。
  - review_of()：一筆結果複查過了沒有、同不同意。
  - recorded_before()：一筆複查是不是在一筆結果列（或裁決）寫入以前就記下了。
  - looked_again()：一筆更正是不是複查不同意以後才寫的；是的話當成複查過。
  - reopened()：裁決之後情況有沒有變，要不要重新確認。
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
    "ruled_rows_changed": "裁決依據的紀錄後來變了",
    "ruled_scope_changed": "裁決後，要測的遊戲、入口或依據的 case 變了",
    "newer_ruling_on_a_part": "裁決整項之後，又對其中一部分做了不同的裁決",
    "ruled": "測試人員裁決",
    "rows_rejected": "紀錄被拒絕",
    "entry_changed": "清單或計畫改過，以前的結果不算，要重測",
    "entrance_changed": "主要入口換過，從舊入口測的結果不算，要重測",
    "no_valid_row": "還沒有紀錄",
    "fail_then_pass": "先未通過後通過",
    "fail_not_reproduced": "未通過只出現一次，還沒重現",
    "answers_differ": "前後答案不同",
    "no_feature_and_pass": "一次說沒有這個功能，一次說通過",
    "lost_evidence_differs": "有一筆截圖被改過或不見了，它的結果跟其他的不同",
    "auditor_disagrees": "複查看到的不同：重看截圖，用 corrects 再寫一筆",
    "first_no_feature": "第一次判定沒有這個功能，請看一次",
    "cannot_test_unconfirmed": "無法測試，待確認",
    "all_cannot_test": "每款遊戲都無法測試",
    "precheck_says_exists": "事前確認說有這個功能",
    "no_plan_entry": "計畫裡沒有這一項",
}
UNTESTABLE = ("cannot_test_unconfirmed", "all_cannot_test")  # 一項自己測的部分全部無法測試，要測試人員確認
WITHOUT_RESULT = ("no_feature", "cannot_test")  # 有結論，但沒有看到東西是好是壞
# 同一個對象有好幾種結果時，取最前面的（由差到好）
WORST_FIRST = ("fail", "cannot_test", "no_feature", "pass", "answered")
# 彙總時，有任何一個就是它
FIRST_MATCH = ("fail", "pending_human", "unaudited", "not_tested", "pass")


def recorded_before(audit, record):
    """這一筆複查是不是在 record（checks.jsonl 的結果列或裁決）寫入以前就記下了。

    看編號：複查記下時，checks.jsonl 最後一筆是第幾號，寫在 last_seq；編號比它大的，就是之後才寫的。寫結果、寫裁決與記複查
    鎖的是同一個資料夾，不會同時寫，所以同一秒寫的也分得出先後，電腦的時間被調過也不影響。
    更早的紀錄沒有 last_seq，只能看時間（ts 都是 common.now_ts() 的寫法，照字面比就是先後）。時間只到秒，同一秒的分不出先後，不算在以前。
    """
    return audit["last_seq"] < record["seq"] if "last_seq" in audit else audit["ts"] < record["ts"]


def looked_again(row, audits):
    """這一筆是不是複查不同意以後、AI 重看截圖寫的更正：它更正的那幾筆（corrects）裡，有一筆的不同意是在這一筆寫入以前記下的（recorded_before）。

    row 的 corrects 是 checks_validate 算過的：一筆只能被更正一次，所以複查不同意過的那一筆，只有第一筆更正它的算。
    更正寫在複查結果出來以前（例如複查包做好以後、比對以前），AI 還沒看過複查的意見，不算，照常送去複查。
    """
    return any(audit["seq"] in row["corrects"] and audit["state"] == "disagree" and recorded_before(audit, row) for audit in audits)


def review_of(row, audits):
    """一筆結果列的複查：agree 同意、disagree 不同意；None 是還沒複查。

    複查過不只一次時，有一次不同意就是不同意：那要由 AI 重看截圖、用 corrects 更正，不能靠再複查一次蓋掉。
    這一筆自己沒有複查過、但它是複查不同意以後重看截圖寫的更正（looked_again）：當成複查過（agree），照它寫的算，不用再複查一次。
    哪些結果列還要複查（audit.py）、狀態（target_state）、裁決記下的（as_ruled）、登記 Bug（bug_rules.py）用的都是這一個判斷。
    """
    own = {audit["state"] for audit in audits if audit["row_sha256"] == row["row_sha256"]}
    if own:
        return "disagree" if "disagree" in own else "agree"
    return "agree" if looked_again(row, audits) else None


def as_ruled(row, audits):
    """一筆結果列現在的值，以及複查是不是不同意。裁決時跟著記下來，之後不同就要重新確認。"""
    return {**{key: row[key] for key in ("seq", "valid", "verdict", "answer")}, "disagreed": review_of(row, audits) == "disagree"}


def reopened(ruling, rows, audits):
    """裁決要重新確認的原因；不用就是 None。rows 是現在的結果列：多了、少了，或是當時那幾筆現在的值不同，都要重新確認。"""
    then, now = ({row["seq"]: row for row in found} for found in (ruling["based_on"], [as_ruled(row, audits) for row in rows]))
    if set(now) - set(then):
        return "new_rows_after_ruling"
    return "ruled_rows_changed" if now != then else None


def _verdict_of(rows):
    """幾筆結果列合起來是什麼，回傳（結果, 還不能算結果的原因）。"""
    verdicts = [row["verdict"] for row in rows]
    if "fail" in verdicts and "pass" in verdicts[verdicts.index("fail"):]:
        return None, "fail_then_pass"
    if verdicts.count("fail") == 1:
        return None, "fail_not_reproduced"
    if "fail" not in verdicts and {"pass", "no_feature"} <= set(verdicts):
        return None, "no_feature_and_pass"
    verdict = next(v for v in WORST_FIRST if v in verdicts)
    if verdict == "answered" and len({row["answer"] for row in rows}) > 1:
        return None, "answers_differ"
    return verdict, None


def target_state(rows, rulings, audits, remembered):
    """一個對象的狀態：{"state", "reason", "rows": [結果列的編號], "answer"}。

    rows 與 rulings 是這個對象的結果列（checks_validate 算過的，要有 ts）與有效的裁決，依編號排好；audits 是複查紀錄（audit.jsonl）；
    remembered 是測試人員以前決定過「這間遊戲商沒有這個功能」。依序判斷，先符合的決定：
      1. 有裁決：照最新的裁決。裁決之後情況變了（reopened），就要重新確認。
      2. 沒有算數的結果列：沒測。原因看最新的一筆：清單或計畫改過，或紀錄被拒絕。被後來的一筆更正的（corrected）不算數。
      3. 先未通過、後通過：待人工確認。未通過只有一次：還沒重現，算沒測。
         一次無此功能、一次通過，或答案前後不同：待人工確認。看得出是哪一筆寫錯的，用 corrects 更正它就不會到這裡。
      4. 有結果、但截圖後來被改過或不見的那幾筆不算數；把它們算進去結果會不同時，待人工確認。
      5. 其他取最差的結果；決定結果的那幾筆裡，有附截圖的都要複查過（review_of）。
         複查不同意：算沒測，原因是 auditor_disagrees。不用重測、也不問測試人員：AI 重看截圖，用 corrects 再寫一筆。還沒複查：待複查。
         不同意記下以後才寫的那一筆更正當成複查過；之前就寫好的更正照常要複查（looked_again）。
      6. 第一次判定無此功能：直接算無此功能，原因是 first_no_feature；報告另外列出來，請測試人員看一次。
    """
    numbers = [row["seq"] for row in rows]

    def state(name, reason=None, answer=None):
        return {"state": name, "reason": reason, "rows": numbers, "answer": answer}

    if rulings:
        newest = max(rulings, key=lambda ruling: ruling["seq"])
        why = reopened(newest, rows, audits)
        return state("pending_human", why) if why else state(newest["verdict"], "ruled", newest["answer"])
    counted = [row for row in rows if row["valid"] and row["evaluated"]]
    if not counted:
        rejected = "entry_changed" if rows and "entry_changed" in rows[-1]["problems"] else "rows_rejected"
        return state("not_tested", rejected if rows else "no_valid_row")
    verdict, reason = _verdict_of(counted)
    if reason:
        return state("not_tested" if reason == "fail_not_reproduced" else "pending_human", reason)
    if _verdict_of([row for row in rows if row["evaluated"]]) != (verdict, None):
        return state("pending_human", "lost_evidence_differs")
    reviews = [review_of(row, audits) for row in counted if row["verdict"] == verdict and row["needs_audit"]]
    if "disagree" in reviews:
        return state("not_tested", "auditor_disagrees")
    if None in reviews:
        return state("unaudited")
    if verdict == "no_feature" and not remembered:
        return state("no_feature", "first_no_feature")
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
    """各部分的狀態合成一項的狀態，部分是無法測試的都已經由測試人員裁決過：全檢表的一項由幾個部分判定，或逐款遊戲都裁決過。"""
    return _merge(states, "cannot_test")
