#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""checks_validate.py — 逐筆檢查寫入的結果算不算數；能由程式算的結果由程式算。

用法：
  python3 scripts/checklist/checks_validate.py --session <測試階段資料夾>

每次都從 checks.jsonl 重算，寫成 checks-validated.json。一筆結果不算數的情況（代碼見 kinds.PROBLEM_LABELS）：
  - 必要的內容不齊（kinds.judge）；
  - 證據檔在寫入之後被改過或不見了；
  - 清單或計畫改過，這一項要測的內容或判斷方式跟寫入時不同（basis_of）。裁決也一樣，不再適用的列在 stale_rulings。
三個逐行紀錄檔裡讀不出來的行列在 bad_lines；測試人員同意作廢的列在 voided_lines。
寫入時間比證據晚很多的加註 late_write，報告會列出，但仍然算數。

最後一行輸出 {"ok", "counts"}。
退出碼：0 每一筆都算數；1 有不算數的結果，或有讀不出來的行（檔案照樣寫）；2 計畫或清單讀不到。
"""
import os
import sys

import build_snapshot
import common
import kinds

CHECKS, CHANGES, AUDITS = "checks.jsonl", "plan-changes.jsonl", "audit.jsonl"
LOGS = (CHECKS, CHANGES, AUDITS)  # 逐行紀錄檔，寫過的行不改不刪
OUTPUT = "checks-validated.json"
JUDGED_BY = ("kind", "scope", "expect", "fail_when", "motion")  # 計畫裡決定怎麼判斷的欄位；做法另外取 method 的文字


def basis_of(item, entry):
    """這一項測什麼、怎麼判斷，算成一個雜湊。寫進每一筆結果與裁決；之後清單或計畫改過就會不同，那一筆不再算數。"""
    basis = {key: entry[key] for key in JUDGED_BY}
    return common.sha256_text(common.canon_sorted({**basis, "method": entry["method"]["text"], "item": item["hash"]}))


def precheck_questions(snapshot):
    return {question["id"]: question for checklist in snapshot["checklists"].values() for question in checklist["prechecks"]}


class Validator:
    def __init__(self, session):
        self.session = session
        self.entries = {entry["id"]: entry for entry in common.read_session(session, "plan.json")["entries"]}
        snapshot = common.read_session(session, "lists", "test-list.json")
        self.index = build_snapshot.index_items(snapshot)
        self.questions = precheck_questions(snapshot)

    def still_planned(self, record):
        """這筆結果或裁決寫入時測的內容，跟現在的清單與計畫是不是相同。"""
        item, entry = self.index.get(record["item_id"]), self.entries.get(record["item_id"])
        return bool(item and entry) and basis_of(item, entry) == record["basis_sha256"]

    def evidence_intact(self, row):
        paths = [(os.path.join(self.session, file["path"]), file["sha256"]) for file in row["evidence"]]
        return all(os.path.isfile(path) and common.sha256_file(path) == sha256 for path, sha256 in paths)

    def judge(self, row, allowed):
        if not self.still_planned(row):
            return {"problems": ["entry_changed"], "evaluated": False, "verdict": None}
        entry = self.entries[row["item_id"]]
        places = [common.fill_name(place, row["provider"]) for place in entry["search_places"]]
        return kinds.judge(row, {**entry, "search_places": places, "allowed": allowed})

    def check(self, row):
        """一筆結果列的檢查結果。evaluated 是有算出結果；證據檔後來被改過或不見的，有結果但不算數。"""
        question = self.questions.get(row["item_id"])
        allowed = kinds.allowed_answers(question) if question else None
        judged = self.judge(row, allowed)
        flags = [code for code in judged["problems"] if code == "ai_verdict_differs"]
        problems = [code for code in judged["problems"] if code not in flags]
        if not self.evidence_intact(row):
            problems.append("evidence_changed")
        newest = max((file["mtime_epoch"] for file in row["evidence"]), default=None)
        if newest is not None and common.epoch_of(row["ts"]) - newest > kinds.LATE_WRITE_MINUTES * 60:
            flags.append("late_write")
        content = {key: value for key, value in row.items() if key not in ("seq", "ts")}
        by_ai = kinds.KINDS[row["kind"]]["judge"] == "ai" or judged["verdict"] in ("no_feature", "cannot_test")
        return {
            "seq": row["seq"],
            "key": [row["item_id"], row["provider"], row["target"]["game"], row["target"]["entrance"]],
            "kind": row["kind"],
            "valid": not problems,
            "evaluated": judged["evaluated"],
            "verdict": judged["verdict"],
            "answer": row["observed"].get("answer") if question else None,
            "allowed": allowed,
            "evidence": [file["path"] for file in row["evidence"]],
            "problems": problems,
            "flags": flags,
            "row_sha256": common.sha256_text(common.canon_sorted(content)),
            "needs_audit": not problems and by_ai,
        }


def unreadable_lines(session, voids):
    """三個紀錄檔裡讀不出來的行：還沒處理的、測試人員同意作廢的。作廢紀錄要跟那一行的內容相符。"""
    quotes = {(void["log"], void["line"], void["line_sha256"]): void["quote"] for void in voids}
    bad, voided = [], []
    for log in LOGS:
        for number, raw, record in common.jsonl_lines(os.path.join(session, log)):
            if record is not None:
                continue
            quote = quotes.get((log, number, common.sha256_bytes(raw)))
            if quote is None:
                bad.append({"log": log, "line": number})
            else:
                voided.append({"log": log, "line": number, "quote": quote})
    return bad, voided


def validate(session):
    """checks-validated.json 的內容。還沒有任何紀錄時，各項都是空的。"""
    validator = Validator(session)
    path = os.path.join(session, CHECKS)
    records = common.read_jsonl(path)[0]
    of_type = {name: [record for record in records if record["type"] == name] for name in ("row", "ruling", "void_line")}
    rows = [validator.check(row) for row in of_type["row"]]
    in_force = [ruling for ruling in of_type["ruling"] if validator.still_planned(ruling)]
    bad_lines, voided_lines = unreadable_lines(session, of_type["void_line"])
    return {
        "schema": 1,
        "generated_at": common.now_ts(),
        "checks_sha256": common.sha256_file(path) if os.path.exists(path) else common.sha256_bytes(b""),
        "bad_lines": bad_lines,
        "voided_lines": voided_lines,
        "rows": rows,
        "rulings": in_force,
        "stale_rulings": [ruling for ruling in of_type["ruling"] if ruling not in in_force],
        "counts": {
            "rows": len(rows),
            "valid": sum(row["valid"] for row in rows),
            "rejected": sum(not row["valid"] for row in rows),
            "late": sum("late_write" in row["flags"] for row in rows),
            "bad_lines": len(bad_lines),
        },
    }


def main(argv=None):
    common.setup_io()
    ap = common.ArgParser(description=__doc__.split("\n")[0])
    ap.add_argument("--session", required=True, help="session_init.py 建立的資料夾")
    a = ap.parse_args(argv)
    try:
        result = validate(a.session)
        common.write_json_atomic(os.path.join(a.session, OUTPUT), result)
    except (OSError, ValueError, KeyError, TypeError) as e:
        return common.fail([f"--session：讀不到 {a.session} 裡的計畫、清單或結果（{type(e).__name__}）"])
    for row in result["rows"]:
        for code in row["problems"]:
            print(f"第 {row['seq']} 筆 {row['key'][0]}：{kinds.PROBLEM_LABELS[code]}", file=sys.stderr)
    for bad in result["bad_lines"]:
        print(f"{bad['log']} 第 {bad['line']} 行讀不出來", file=sys.stderr)
    ok = not result["counts"]["rejected"] and not result["bad_lines"]
    common.emit({"ok": ok, "counts": result["counts"]})
    return common.EXIT_OK if ok else common.EXIT_FAIL


if __name__ == "__main__":
    sys.exit(main())
