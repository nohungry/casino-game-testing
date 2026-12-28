#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""checks_validate.py — 逐筆檢查寫入的結果算不算數；能由程式算的結果由程式算。

用法：
  python3 scripts/checklist/checks_validate.py --session <測試階段資料夾>

每次都從 checks.jsonl 重算，寫成 checks-validated.json。一筆結果不算數的情況（代碼見 kinds.PROBLEM_LABELS）：
  - 必要的內容不齊（kinds.judge）；
  - 證據檔在寫入之後被改過或不見了；
  - 計畫重新確認後，這一項的檢查種類或範圍改了。範圍改了的裁決也不再適用，列在 stale_rulings。
讀不出來的行列在 bad_lines；測試人員同意作廢的列在 voided_lines。
寫入時間比證據晚很多的加註 late_write，報告會列出，但仍然算數。

最後一行輸出 {"ok", "counts"}。
退出碼：0 每一筆都算數；1 有不算數的結果，或有讀不出來的行（檔案照樣寫）；2 計畫或清單讀不到。
"""
import os
import sys

import common
import kinds
from checks_append import CHECKS

OUTPUT = "checks-validated.json"


def precheck_questions(snapshot):
    return {question["id"]: question for checklist in snapshot["checklists"].values() for question in checklist["prechecks"]}


class Validator:
    def __init__(self, session):
        self.session = session
        self.entries = {entry["id"]: entry for entry in common.read_session(session, "plan.json")["entries"]}
        self.questions = precheck_questions(common.read_session(session, "lists", "test-list.json"))

    def still_planned(self, record, keys):
        """這筆紀錄寫入時的檢查種類、範圍，跟現在的計畫是不是相同。"""
        entry = self.entries.get(record["item_id"])
        return entry is not None and all(entry[key] == record[key] for key in keys)

    def evidence_intact(self, row):
        paths = [(os.path.join(self.session, file["path"]), file["sha256"]) for file in row["evidence"]]
        return all(os.path.isfile(path) and common.sha256_file(path) == sha256 for path, sha256 in paths)

    def judge(self, row, allowed):
        if not self.still_planned(row, ("kind", "scope")):
            return {"problems": ["entry_changed"], "evaluated": False, "verdict": None}
        entry = self.entries[row["item_id"]]
        places = [common.fill_name(place, row["provider"]) for place in entry["search_places"]]
        return kinds.judge(row, {**entry, "search_places": places, "allowed": allowed})

    def check(self, row):
        """一筆結果列的檢查結果。"""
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


def unreadable_lines(lines):
    """讀不出來的行分成兩種：還沒處理的行號、已經作廢的。作廢紀錄要跟那一行的內容相符。"""
    voids = {(record["line"], record["line_sha256"]): record["quote"] for _, _, record in lines if record and record["type"] == "void_line"}
    bad, voided = [], []
    for number, raw, record in lines:
        if record is not None:
            continue
        quote = voids.get((number, common.sha256_bytes(raw)))
        if quote is None:
            bad.append(number)
        else:
            voided.append({"line": number, "quote": quote})
    return bad, voided


def validate(session):
    """checks-validated.json 的內容。還沒有任何紀錄時，各項都是空的。"""
    validator = Validator(session)
    path = os.path.join(session, CHECKS)
    lines = common.jsonl_lines(path)
    records = [record for _, _, record in lines if record]
    rows = [validator.check(record) for record in records if record["type"] == "row"]
    rulings = [record for record in records if record["type"] == "ruling"]
    in_force = [ruling for ruling in rulings if validator.still_planned(ruling, ("scope",))]
    bad_lines, voided_lines = unreadable_lines(lines)
    return {
        "schema": 1,
        "generated_at": common.now_ts(),
        "checks_sha256": common.sha256_file(path) if os.path.exists(path) else common.sha256_bytes(b""),
        "bad_lines": bad_lines,
        "voided_lines": voided_lines,
        "rows": rows,
        "rulings": in_force,
        "stale_rulings": [ruling for ruling in rulings if ruling not in in_force],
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
    if result["bad_lines"]:
        print(f"{CHECKS} 第 {'、'.join(map(str, result['bad_lines']))} 行讀不出來", file=sys.stderr)
    ok = not result["counts"]["rejected"] and not result["bad_lines"]
    common.emit({"ok": ok, "counts": result["counts"]})
    return common.EXIT_OK if ok else common.EXIT_FAIL


if __name__ == "__main__":
    sys.exit(main())
