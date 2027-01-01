#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""checks_validate.py — 逐筆檢查寫入的結果算不算數。結果就是 AI 寫的：這裡不計算、不比對，只看該寫的有沒有寫齊、截圖還在不在、計畫有沒有改過、有沒有被更正。

用法：
  python3 scripts/checklist/checks_validate.py --session <測試階段資料夾>

每次都從 checks.jsonl 重算，寫成 checks-validated.json。一筆結果不算數的情況（代碼見 kinds.PROBLEM_LABELS）：
  - 該寫的沒有寫齊（kinds.judge）。寫入時就會擋下，所以只有舊版寫的列會這樣；
  - 證據檔在寫入之後被改過或不見了；
  - 清單或計畫改過，這一項要測的內容、預期、未通過的情況、範圍或主要入口跟寫入時不同（targets.basis）。裁決也一樣，不再適用的列在 stale_rulings。
    只改做法的文字或種類不算改過：已經寫的結果照樣算數；
  - 後來的一筆用 corrects 更正了它。一筆只能被更正一次，算第一筆更正它的（corrections）。更正的那一筆之後不算數了，被更正的也不恢復。
不算數的紀錄會一直留著；還要處理的只有 open 列出的：那個對象還要測，之後沒有算數的結果，也沒有裁決。被更正的不列在 open。
逐行紀錄檔（LOGS）裡讀不出來的行列在 bad_lines；測試人員同意作廢的列在 voided_lines。
每一列的 seq 與 ts 是寫入的編號與時間（checks.jsonl 的）：更正是在複查不同意之前還是之後寫的，要靠它們分（states.recorded_before）。
只加註、照樣算數的（flags），報告會列出：
  - texts_differ：AI 寫通過，但 observed 的 a、b 兩處文字不同；
  - late_write：寫入時間比證據晚很多；
  - same_image：有截圖的內容跟同一項、同一個對象之前的觀測完全相同（已經被更正的那幾筆不算），是哪幾張列在 same_images。

最後一行輸出 {"ok", "counts", "open"}。
退出碼：0 沒有要處理的；1 有要重測的結果，或有讀不出來的行（檔案照樣寫）；2 計畫或清單讀不到，或結果寫不進去。
"""
import functools
import os
import sys

import build_snapshot
import common
import kinds
from targets import NO_TARGET, WHOLE_PROVIDER, ProviderTargets, target_name

CHECKS, CHANGES, AUDITS = "checks.jsonl", "plan-changes.jsonl", "audit.jsonl"
# 逐行紀錄檔，寫過的行不改不刪；後面幾個由 settings.py、bugs.py 寫
LOGS = (CHECKS, CHANGES, AUDITS, "settings-journal.jsonl", "findings.jsonl", "bugs.jsonl")
OUTPUT = "checks-validated.json"
REVIEW = "review.json"  # 測試人員這次要不要複查（audit.py on、off 寫的）；沒有這個檔就是不複查


def is_reviewed(session):
    """這次有附截圖的結果，要不要由另一個代理再看一次截圖。平常不用，測試人員說要才有。"""
    path = os.path.join(session, REVIEW)
    return os.path.exists(path) and common.read_json(path)["on"]


def reviewed_rows(session):
    """不複查的時候，以前複查過的那幾筆（內容的雜湊）：看到的不同的照常要更正。這次要複查時是 None，有附截圖的都要。"""
    if is_reviewed(session):
        return None
    return {audit["row_sha256"] for audit in common.read_jsonl(os.path.join(session, AUDITS))[0]}


def last_seq(records):
    """checks.jsonl 最後一筆的編號，還沒有是 0。結果列與裁決用同一組編號，之後寫的一定比它大。"""
    return max((record.get("seq", 0) for record in records), default=0)


def precheck_questions(snapshot):
    return {question["id"]: question for checklist in snapshot["checklists"].values() for question in checklist["prechecks"]}


class Validator:
    def __init__(self, session):
        self.session = session
        self.plan = plan = common.read_session(session, "plan.json")
        self.entries = {entry["id"]: entry for entry in plan["entries"]}
        self.snapshot = common.read_session(session, "lists", "test-list.json")
        self.index = build_snapshot.index_items(self.snapshot)
        self.questions = precheck_questions(self.snapshot)
        self.changes = common.read_jsonl(os.path.join(session, CHANGES))[0]
        self.targets = {provider["name"]: ProviderTargets(self, provider) for provider in plan["providers"]}
        self.reviewed = reviewed_rows(session)
        self.hash_of = functools.cache(self._hash_of)  # 同一張截圖常常是好幾筆的證據，只算一次

    def _hash_of(self, name):
        path = os.path.join(self.session, name)
        return common.sha256_file(path) if os.path.isfile(path) else None

    def still_planned(self, record):
        """這筆結果或裁決寫入時測的內容，跟現在的清單與計畫是不是相同，而且現在還是要測這間遊戲商的這一項。"""
        item_id, provider = record["item_id"], self.targets.get(record["provider"])
        if not provider or item_id not in provider.items or item_id not in self.entries:  # 清單改過、遊戲商從計畫拿掉或類型改過
            return False
        return provider.basis(item_id) == record["basis_sha256"]

    def judge(self, row, allowed):
        """該寫的有沒有寫齊（kinds.judge），照計畫現在的種類看。

        種類只是說明用的標籤：確認以後只改了種類，已經寫的結果照樣算數。
        事前確認填的是答案、其他種類填的是結果，兩邊互換就不是同一種紀錄，照 kinds.judge 原本的算法不算數。
        """
        if not self.still_planned(row):
            return {"problems": ["entry_changed"], "evaluated": False, "verdict": None}
        entry = self.entries[row["item_id"]]
        same_form = (row["kind"] == "precheck") == (entry["kind"] == "precheck")
        return kinds.judge({**row, "kind": entry["kind"]} if same_form else row, {**entry, "allowed": allowed})

    def check(self, row):
        """一筆結果列的檢查結果。evaluated 是該寫的都寫齊了、有結果；證據檔後來被改過或不見的，有結果但不算數。

        ts 是寫入的時間，原樣抄過來。corrects、corrected_by、same_images 之後由 mark_corrected()、flag_same_images() 填。
        """
        question = self.questions.get(row["item_id"])
        allowed = kinds.allowed_answers(question) if question else None
        judged = self.judge(row, allowed)
        problems = list(judged["problems"])
        if any(self.hash_of(file["path"]) != file["sha256"] for file in row["evidence"]):
            problems.append("evidence_changed")
        flags = ["texts_differ"] if judged["verdict"] == "pass" and kinds.texts_differ(row["observed"]) else []
        newest = max((file["mtime_epoch"] for file in row["evidence"]), default=None)
        if newest is not None and common.epoch_of(row["ts"]) - newest > kinds.LATE_WRITE_MINUTES * 60:
            flags.append("late_write")
        content = {key: value for key, value in row.items() if key not in ("seq", "ts")}
        row_sha256 = common.sha256_text(common.canon_sorted(content))
        return {
            "seq": row["seq"],
            "ts": row["ts"],
            "key": key_of(row),
            "kind": row["kind"],
            "valid": not problems,
            "evaluated": judged["evaluated"],
            "verdict": judged["verdict"],
            "answer": row["observed"].get("answer") if question else None,
            "allowed": allowed,
            "evidence": [file["path"] for file in row["evidence"]],
            "problems": problems,
            "flags": flags,
            "row_sha256": row_sha256,
            # 測試人員說這次要複查時，算數而且有附截圖的都要；沒有附的，複查看不到東西。平常不複查，只看以前複查過的那幾筆同不同意
            "needs_audit": bool(row["evidence"]) and not problems and (self.reviewed is None or row_sha256 in self.reviewed),
            "same_images": [],
            "corrects": [],
            "corrected_by": None,
        }

    def still_needed(self, row):
        """這筆結果的對象，現在是不是還要有結果。"""
        item_id, provider, game, entrance = row["key"]
        return provider in self.targets and self.targets[provider].needs(item_id, game, entrance)


def key_of(record):
    """一筆結果列說的是哪一項、哪間遊戲商、哪個對象：[項目, 遊戲商, 遊戲, 入口]。"""
    return [record["item_id"], record["provider"], record["target"]["game"], record["target"]["entrance"]]


def corrections(records):
    """每一筆結果列真的更正了哪幾筆：{編號: [被它更正的編號]}。records 是 checks.jsonl 的結果列，照寫入的順序。

    更正的要是同一項、同一間遊戲商、同一個對象、編號比較小的結果列；不是的不理（寫入時就會擋下）。
    一筆只能被更正一次：已經被前面的一筆更正過的，後面的再寫進 corrects 也不算。寫入時也會擋下，這裡防的是舊的紀錄。
    不然複查不同意過的那一筆可以一再被引用，引用它的每一筆都會被當成複查以後重看截圖寫的，不用複查（states.review_of）。
    checks_append.py 寫入時用的也是這個函式：兩邊算的是同一件事。
    """
    by_seq, taken, found = {record["seq"]: record for record in records}, set(), {}
    for record in records:
        written = record.get("corrects")
        numbers = [seq for seq in (written if isinstance(written, list) else []) if type(seq) is int]
        found[record["seq"]] = [seq for seq in dict.fromkeys(numbers) if seq < record["seq"] and seq in by_seq and seq not in taken
                                and key_of(by_seq[seq]) == key_of(record)]
        taken.update(found[record["seq"]])
    return found


def mark_corrected(records, rows):
    """被後來的一筆更正（corrects）的列不再算數，也不用複查；corrected_by 是更正它的那一筆。每一列的 corrects 只列它真的更正的（corrections）。

    只看有沒有被更正過，不看更正的那一筆現在算不算數：它後來不算數了，被更正的也不恢復。
    """
    by_seq, found = {row["seq"]: row for row in rows}, corrections(records)
    for row in rows:
        row["corrects"] = found[row["seq"]]
        for seq in row["corrects"]:
            by_seq[seq].update(valid=False, evaluated=False, verdict=None, problems=["corrected"], needs_audit=False, corrected_by=row["seq"])


def settled_later(row, rows, rulings):
    """這筆結果之後，同一個對象有算數的結果，或有裁決（對這個對象的，或對整項的）。"""
    item_id, provider, game, entrance = row["key"]
    about_it = ({"game": game, "entrance": entrance}, NO_TARGET)
    return (any(later["valid"] and later["key"] == row["key"] and later["seq"] > row["seq"] for later in rows)
            or any(ruling["seq"] > row["seq"] and (ruling["item_id"], ruling["provider"]) == (item_id, provider) and ruling["target"] in about_it
                   for ruling in rulings))


def flag_same_images(records, rows):
    """同一項同一個對象，有截圖的內容跟之前的觀測完全相同時加註，並列出是哪幾張。重新操作後畫面一樣也會這樣，所以不擋，由測試人員看。

    寫這一筆的時候已經被更正的（由它更正的，或更早就被別筆更正的）不算：那幾筆不再算數，更正時本來就可以用原本的截圖。
    要在 mark_corrected() 之後呼叫。
    """
    used = {}  # 對象 → [(那一筆, 它每張截圖的雜湊)]
    for record, row in zip(records, rows):
        earlier = used.setdefault(tuple(row["key"]), [])
        seen = {sha256 for before, hashes in earlier if before["corrected_by"] is None or before["corrected_by"] > row["seq"] for sha256 in hashes}
        row["same_images"] = [file["path"] for file in record["evidence"] if file["sha256"] in seen]
        if row["same_images"]:
            row["flags"].append("same_image")
        earlier.append((row, {file["sha256"] for file in record["evidence"]}))


def unreadable_lines(session, voids):
    """紀錄檔裡讀不出來的行：還沒處理的、測試人員同意作廢的。作廢紀錄要跟那一行的內容相符。"""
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
    mark_corrected(of_type["row"], rows)
    flag_same_images(of_type["row"], rows)
    in_force = [ruling for ruling in of_type["ruling"] if validator.still_planned(ruling)]
    to_redo = [row["seq"] for row in rows if not row["valid"] and row["corrected_by"] is None and validator.still_needed(row)
               and not settled_later(row, rows, in_force)]
    bad_lines, voided_lines = unreadable_lines(session, of_type["void_line"])
    return {
        "schema": 1,
        "generated_at": common.now_ts(),
        "checks_sha256": common.sha256_file(path) if os.path.exists(path) else common.sha256_bytes(b""),
        "bad_lines": bad_lines,
        "voided_lines": voided_lines,
        "rows": rows,
        "open": to_redo,
        "rulings": in_force,
        "stale_rulings": [ruling for ruling in of_type["ruling"] if ruling not in in_force],
        "counts": {
            "rows": len(rows),
            "valid": sum(row["valid"] for row in rows),
            "rejected": sum(not row["valid"] for row in rows),  # 不算數的，被更正的也在裡面
            "open": len(to_redo),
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
    except (OSError, ValueError, KeyError, TypeError) as e:
        return common.fail([f"--session：讀不到 {a.session} 裡的計畫、清單或結果（{type(e).__name__}）"])
    try:
        common.write_json_atomic(os.path.join(a.session, OUTPUT), result)
    except OSError as e:
        return common.fail([common.cannot_write(e)])
    for row in result["rows"]:
        if row["seq"] in result["open"]:
            item_id, provider, *target = row["key"]
            where = "，".join(name for name in (provider, target_name(*target)) if name != WHOLE_PROVIDER)
            print(f"第 {row['seq']} 筆 {item_id}（{where}）：{'、'.join(kinds.PROBLEM_LABELS[code] for code in row['problems'])}", file=sys.stderr)
    for bad in result["bad_lines"]:
        print(f"{bad['log']} 第 {bad['line']} 行讀不出來", file=sys.stderr)
    ok = not result["open"] and not result["bad_lines"]
    common.emit({"ok": ok, "counts": result["counts"], "open": result["open"]})
    return common.EXIT_OK if ok else common.EXIT_FAIL


if __name__ == "__main__":
    sys.exit(main())
