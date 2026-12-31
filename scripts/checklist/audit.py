#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""audit.py — 複查：把截圖交給另一個代理重新判讀，再由程式比對兩邊。平常不做，測試人員說這次也要複查才做。

用法：
  python3 scripts/checklist/audit.py on      --session <測試階段資料夾>   （原話由標準輸入送）
  python3 scripts/checklist/audit.py prepare --session <測試階段資料夾>
  python3 scripts/checklist/audit.py compare --session <測試階段資料夾> --package <編號>
  python3 scripts/checklist/audit.py off     --session <測試階段資料夾>   （原話由標準輸入送）

on：測試人員說這次也要複查，記下他的原話（review.json）。之後算數而且有附截圖的結果都要複查過才算，還沒複查的列成待複查。
off：他後來說不用了。還沒複查的照 AI 寫的算，不再列成待複查；已經複查過、看到的不同的照常要更正。
  從來沒有 on 過的，本來就不複查，不用 off。報告會寫出這次複查了幾筆。

prepare：把還沒複查的結果做成一包 audit/package-<編號>/。算數而且有附截圖的都要複查。沒有先 on 就擋下。
  沒有附截圖的不複查，複查看不到東西（checks_validate 的 needs_audit）。有附截圖而不用複查的只有一種：這一筆更正（corrects）的結果列複查不同意過，而且這一筆是那一次不同意記下以後才寫的；它就是 AI 重看截圖以後寫的。
  不同意記下以前就寫好的更正（例如這一包做好以後、比對以前寫的）照常要複查：AI 還沒看過複查的意見。判斷只有一份，在 states.review_of。
  - 包裡只有項目的文字、截圖的複本、每一張截圖是什麼（captions），與執行的代理從畫面抄下來的數字（numbers）：下注的明細 bets、其他的數字 values。
    沒有原本的結果、AI 寫的看了什麼與看到什麼、備註（每一注的 note 也不放）、observed 的其他鍵；檔名重新編過，看不出原本叫什麼。
  - 混入幾個只有空白圖的項目，文字與數字跟真的一樣：判讀不是「看不出來」，就表示沒有真的看圖。哪些是混入的記在包外面的 audit/.key-<編號>.json。
  - 同一項、同一個對象的第二次觀測放到下一包：重測過的多半是未通過，放在一起就猜得到原本的結果。
  - 截圖先全部讀好才建立資料夾，package.json 最後寫：讀不到截圖時不會留下做到一半的一包。
  - 一包最多 ROWS_PER_PACKAGE 筆，left 是還剩幾筆；要重複 prepare 與 compare，直到 package 是 null。

compare：讀複查代理寫的 readings.json，跟原本的結果比對，寫進 audit.jsonl。
  - 漏判讀、同一項判讀兩次、寫了包裡沒有的項目、判讀的字不對，整包都不算，什麼都不寫；改好 readings.json 可以再比對一次。
  - 混入的空白圖沒抓出來，這一包就作廢（記在 .key-<編號>.json 的 void），之後改 readings.json 也不能再用。
  - 不同意的只記錄，不改原本的結果；那個對象會變成沒測，由執行的代理重看截圖，用 corrects 再寫一筆。
    每一筆紀錄的 last_seq 是記下時 checks.jsonl 最後一筆的編號：編號比它大的更正，才是之後寫的，當成複查過。

最後一行輸出：prepare 是 {"ok", "package", "dir", "entries", "planted", "left"}；compare 是 {"ok", "agree", "disagree"}，
或 {"ok": false, "problems": [代碼]}（代碼的意思見 LABELS）。
退出碼：0 成功；1（compare）這包不算；2 這次沒有要複查（prepare）、檔案讀不到，或 readings.json 不是一筆一筆的判讀。
"""
import os
import struct
import sys
import zlib

import build_snapshot
import checks_validate
import common
import kinds
from checks_validate import AUDITS, CHECKS, REVIEW
from common import Refused
from shapes import has_shape, is_list_of, is_text, is_texts
from states import review_of

READINGS = "readings.json"
ROWS_PER_PACKAGE = 30
PLANTED = 2
CANNOT_JUDGE = "cannot_judge"
NOT_FOR_REVIEW = ("note",)  # 一注的明細裡不給複查看的：備註是 AI 的說明，會看得出原本的看法
LABELS = {
    "already_compared": "這一包已經比對過",
    "package_void": "這一包先前沒有抓出混入的空白圖，已經作廢，要重新做一包、換一個代理",
    "reading_missing": "有項目沒有判讀",
    "reading_unknown": "判讀了包裡沒有的項目",
    "reading_duplicate": "同一個項目判讀了不只一次",
    "reading_invalid": "判讀的字不在可選的範圍、沒有寫看到什麼，或少了欄位",
    "planted_not_caught": "混入的空白圖沒有抓出來，這次複查作廢，要重新做一包、換一個代理",
}


def blank_image():
    """一張 320×200 的灰色 PNG。"""

    def chunk(name, data):
        return struct.pack(">I", len(data)) + name + data + struct.pack(">I", zlib.crc32(name + data))

    header = struct.pack(">IIBBBBB", 320, 200, 8, 0, 0, 0, 0)  # 寬、高、8 位元灰階
    pixels = (b"\0" + b"\x80" * 320) * 200  # 每一列前面有一個位元組的濾波方式
    return b"\x89PNG\r\n\x1a\n" + chunk(b"IHDR", header) + chunk(b"IDAT", zlib.compress(pixels)) + chunk(b"IEND", b"")


def package_folder(session, number):
    return os.path.join(session, "audit", f"package-{number}")


def key_path(session, number):
    return os.path.join(session, "audit", f".key-{number}.json")


# ---- 做一包 ----


class Package:
    """一包複查：項目的文字、截圖的複本、抄下來的數字。先全部放在記憶體，save() 才寫出來。"""

    def __init__(self, session, number):
        self.number, self.folder = number, package_folder(session, number)
        self.plan = {entry["id"]: entry for entry in common.read_session(session, "plan.json")["entries"]}
        self.index = build_snapshot.index_items(common.read_session(session, "lists", "test-list.json"))
        self.observed = {record["seq"]: record["observed"] for record in common.read_jsonl(os.path.join(session, CHECKS))[0] if record["type"] == "row"}
        self.entries, self.files = [], {}

    def add(self, row, purpose, files):
        """加入一個項目，回傳它在包裡的編號。files 是（副檔名, 內容）的清單。編號看不出是真的還是混入的。"""
        audit_id = common.sha256_text(f"{row['row_sha256']}|{purpose}|{self.number}")[:12]
        names = []
        for i, (extension, data) in enumerate(files):
            names.append(f"files/{audit_id}-{i}{extension}")
            self.files[names[-1]] = data
        item_id, provider, game, entrance = row["key"]
        self.entries.append({
            "audit_id": audit_id,
            "provider": provider,
            "target": {"game": game, "entrance": entrance},
            "item": self.item_text(item_id, provider),
            "question": "answer" if row["kind"] == "precheck" else "verdict",
            "allowed": row["allowed"],
            "files": names,
            "captions": self.captions_of(row, len(names)),
            "numbers": self.numbers_of(row),
        })
        return audit_id

    def captions_of(self, row, files):
        """每一張截圖是什麼（observed.shots），跟 files 同一個順序；沒有寫是 None。混入的只有一張圖，就只給第一個。"""
        shots = self.observed[row["seq"]].get("shots")
        return shots[:files] if is_texts(shots) and len(shots) >= files else None

    def numbers_of(self, row):
        """執行的代理從畫面抄下來的數字：bets 是下注的明細，values 是其他讀到的數字；沒有寫的是 None。

        只給這兩個鍵：observed 的其他鍵（看了什麼、看到什麼、找過哪些地方、答案）看得出原本的結果，不給。舊版寫的不是這個格式的，當成沒有寫。
        """
        observed = self.observed[row["seq"]]
        bets, values = observed.get("bets"), observed.get("values")
        bets = bets if isinstance(bets, list) and all(isinstance(bet, dict) for bet in bets) else None
        return {"bets": [{key: value for key, value in bet.items() if key not in NOT_FOR_REVIEW} for bet in bets] if bets else None,
                "values": values if isinstance(values, dict) and values else None}

    def item_text(self, item_id, provider):
        item, entry = self.index[item_id], self.plan[item_id]
        name, text, fail_when, *places = (common.fill_name(t, provider) for t in (item["name"], item["text"], entry["fail_when"], *entry["search_places"]))
        return {"name": name, "text": text, "fail_when": fail_when, "search_places": places}

    def save(self, key_file, key):
        """寫出截圖的複本、包外面的對照，最後才寫 package.json。"""
        os.makedirs(os.path.join(self.folder, "files"))
        for name, data in self.files.items():
            with open(os.path.join(self.folder, name), "wb") as f:
                f.write(data)
        common.write_json_atomic(key_file, key)
        self.entries.sort(key=lambda entry: entry["audit_id"])  # 真的與混入的混在一起
        content = {"schema": 1, "package": self.number, "entries": self.entries}
        common.write_json_atomic(os.path.join(self.folder, "package.json"), content)


def evidence_files(session, row):
    files = []
    for path in row["evidence"]:
        with open(os.path.join(session, path), "rb") as f:
            files.append((os.path.splitext(path)[1].lower(), f.read()))
    return files


def expected_reading(row):
    return row["answer"] if row["kind"] == "precheck" else row["verdict"]


def to_review(session):
    """算數、還沒複查的結果列。

    複查不同意以後才寫的那一筆更正，states.review_of 當成複查過：那是 AI 重看截圖以後寫的，不用再複查。
    不同意記下以前就寫好的更正照常列在這裡；同一筆不同意過的結果列，也只有第一筆更正它的不用複查（checks_validate.corrections）。
    這裡不另外判斷，跟狀態用的是同一個 review_of。
    """
    audits = common.read_jsonl(os.path.join(session, AUDITS))[0]
    return [row for row in checks_validate.validate(session)["rows"] if row["needs_audit"] and review_of(row, audits) is None]


def do_prepare(a):
    if not checks_validate.is_reviewed(a.session):  # 不說的話，輸出跟「都複查完了」一樣
        raise Refused("這次沒有要複查：有附截圖的結果也照 AI 寫的算。測試人員說要複查時，先用 audit.py on 記下他的原話")
    waiting = to_review(a.session)
    if not waiting:
        common.emit({"ok": True, "package": None})
        return common.EXIT_OK
    first = {}
    for row in waiting:
        first.setdefault(tuple(row["key"]), row)
    rows = list(first.values())[:ROWS_PER_PACKAGE]
    number = 1
    while os.path.exists(package_folder(a.session, number)):
        number += 1
    package = Package(a.session, number)
    real = {}
    for row in rows:
        audit_id = package.add(row, "real", evidence_files(a.session, row))
        real[audit_id] = {"seq": row["seq"], "row_sha256": row["row_sha256"], "expected": expected_reading(row)}
    planted = [package.add(row, "planted", [(".png", blank_image())]) for row in sorted(rows, key=lambda row: row["row_sha256"])[:PLANTED]]
    package.save(key_path(a.session, number), {"package": number, "real": real, "planted": planted, "void": False})
    common.emit({"ok": True, "package": number, "dir": f"audit/package-{number}", "entries": len(package.entries), "planted": len(planted),
                 "left": len(waiting) - len(rows)})
    return common.EXIT_OK


# ---- 比對判讀 ----


def allowed_readings(entry):
    return [CANNOT_JUDGE, *(entry["allowed"] if entry["question"] == "answer" else kinds.VERDICTS)]


def is_reading_of(entry, reading):
    """這一筆判讀的欄位齊全、用字可以。"""
    return (has_shape(reading, {"reading": is_text, "seen": is_text, "reason": is_text})
            and reading["reading"] in allowed_readings(entry) and common.norm(reading["seen"]) != "")


def sees_something(entry, reading):
    """判讀出一個結果。空白圖什麼都看不到，得到任何結果都不對，只能是 cannot_judge。"""
    return reading.get("reading") in allowed_readings(entry) and reading["reading"] != CANNOT_JUDGE


def reading_problems(entries, planted, readings):
    """readings 是複查代理寫的清單。同一項寫了兩次時，每一筆都要檢查，不能只看其中一筆。"""
    written = [reading["audit_id"] for reading in readings]
    if set(entries) - set(written):
        yield "reading_missing"
    if set(written) - set(entries):
        yield "reading_unknown"
    if len(written) != len(set(written)):
        yield "reading_duplicate"
    known = [(entries[reading["audit_id"]], reading) for reading in readings if reading["audit_id"] in entries]
    if not all(is_reading_of(entry, reading) for entry, reading in known):
        yield "reading_invalid"
    if any(sees_something(entry, reading) for entry, reading in known if entry["audit_id"] in planted):
        yield "planted_not_caught"


def do_compare(a):
    folder, log = package_folder(a.session, a.package), os.path.join(a.session, AUDITS)
    entries = {entry["audit_id"]: entry for entry in common.read_json(os.path.join(folder, "package.json"))["entries"]}
    key = common.read_json(key_path(a.session, a.package))
    closed = "already_compared" if any(line["package"] == a.package for line in common.read_jsonl(log)[0]) else "package_void" if key["void"] else None
    if closed:
        return common.fail([closed], common.EXIT_FAIL, LABELS)
    written = common.read_json(os.path.join(folder, READINGS))
    if not is_list_of({"audit_id": is_text})(written):
        return common.fail([f"{READINGS} 要是清單，每一筆都有 audit_id、reading、seen、reason 四個文字欄位"])
    problems = list(reading_problems(entries, key["planted"], written))
    if "planted_not_caught" in problems:
        common.write_json_atomic(key_path(a.session, a.package), {**key, "void": True})
    if problems:
        return common.fail(problems, common.EXIT_FAIL, LABELS)
    readings = {reading["audit_id"]: reading for reading in written}
    last_seq, states = checks_validate.last_seq(common.read_jsonl(os.path.join(a.session, CHECKS))[0]), []
    for audit_id, row in key["real"].items():
        reading = readings[audit_id]
        states.append("agree" if reading["reading"] == row["expected"] else "disagree")
        common.append_jsonl(log, {
            "seq": row["seq"], "row_sha256": row["row_sha256"], "state": states[-1], "reading": reading["reading"], "seen": reading["seen"],
            "reason": reading["reason"], "package": a.package, "planted": len(key["planted"]), "last_seq": last_seq, "ts": common.now_ts()})
    common.emit({"ok": True, "agree": states.count("agree"), "disagree": states.count("disagree")})
    return common.EXIT_OK


def do_switch(a):
    quote = common.read_words()
    common.write_json_atomic(os.path.join(a.session, REVIEW), {"schema": 1, "on": a.action == "on", "quote": quote, "ts": common.now_ts()})
    common.emit({"ok": True})
    return common.EXIT_OK


def main(argv=None):
    common.setup_io()
    ap = common.ArgParser(description=__doc__.split("\n")[0])
    actions = ap.add_subparsers(dest="action", required=True)
    for action, text in (("on", "測試人員說這次也要複查"), ("off", "測試人員說不用再複查")):
        p = actions.add_parser(action, help=text)
        p.add_argument("--session", required=True, help="session_init.py 建立的資料夾")
        p.set_defaults(do=do_switch)
    p = actions.add_parser("prepare", help="把還沒複查的結果做成一包")
    p.add_argument("--session", required=True, help="session_init.py 建立的資料夾")
    p.set_defaults(do=do_prepare)
    p = actions.add_parser("compare", help="比對複查代理的判讀")
    p.add_argument("--session", required=True, help="session_init.py 建立的資料夾")
    p.add_argument("--package", required=True, type=int, help="第幾包")
    p.set_defaults(do=do_compare)
    a = ap.parse_args(argv)
    try:
        with common.locked(a.session):
            return a.do(a)
    except Refused as e:
        return common.fail(list(e.args))
    except (OSError, ValueError, KeyError, TypeError) as e:
        return common.fail([f"讀不到需要的檔案，或內容不對（{type(e).__name__}：{e}）"])


if __name__ == "__main__":
    sys.exit(main())
