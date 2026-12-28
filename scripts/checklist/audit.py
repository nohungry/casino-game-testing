#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""audit.py — 複查：把截圖交給另一個代理重新判讀，再由程式比對兩邊。

用法：
  python3 scripts/checklist/audit.py prepare --session <測試階段資料夾>
  python3 scripts/checklist/audit.py compare --session <測試階段資料夾> --package <編號>

prepare：把還沒複查的結果做成一包 audit/package-<編號>/。要複查的是由 AI 判定的結果、無此功能、無法測試、事前確認。
  - 包裡只有項目的文字與截圖的複本，沒有原本的結果、觀測、備註；檔名重新編過，看不出原本叫什麼。
  - 混入幾個只有空白圖的項目：判讀不是「看不出來」，就表示沒有真的看圖。哪些是混入的記在包外面的 audit/.key-<編號>.json。
  - 同一項、同一個對象的第二次觀測放到下一包：重測過的多半是未通過，放在一起就猜得到原本的結果。
  - 截圖先全部讀好才建立資料夾，package.json 最後寫：讀不到截圖時不會留下做到一半的一包。
  - 一包最多 ROWS_PER_PACKAGE 筆，left 是還剩幾筆；要重複 prepare 與 compare，直到 package 是 null。

compare：讀複查代理寫的 readings.json，跟原本的結果比對，寫進 audit.jsonl。
  - 漏判讀、同一項判讀兩次、寫了包裡沒有的項目、判讀的字不對，整包都不算，什麼都不寫；改好 readings.json 可以再比對一次。
  - 混入的空白圖沒抓出來，這一包就作廢（記在 .key-<編號>.json 的 void），之後改 readings.json 也不能再用。
  - 不同意的只記錄，不改原本的結果；之後列入待人工確認。

最後一行輸出：prepare 是 {"ok", "package", "dir", "entries", "planted", "left"}；compare 是 {"ok", "agree", "disagree"}，
或 {"ok": false, "problems": [代碼]}（代碼的意思見 LABELS）。
退出碼：0 成功；1（compare）這包不算；2 檔案讀不到，或 readings.json 不是一筆一筆的判讀。
"""
import os
import struct
import sys
import zlib

import build_snapshot
import checks_validate
import common
import kinds
from checks_validate import AUDITS
from common import Refused
from shapes import has_shape, is_list_of, is_text

READINGS = "readings.json"
ROWS_PER_PACKAGE = 30
PLANTED = 2
CANNOT_JUDGE = "cannot_judge"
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
    """一包複查：項目的文字、截圖的複本。先全部放在記憶體，save() 才寫出來。"""

    def __init__(self, session, number):
        self.number, self.folder = number, package_folder(session, number)
        self.plan = {entry["id"]: entry for entry in common.read_session(session, "plan.json")["entries"]}
        self.index = build_snapshot.index_items(common.read_session(session, "lists", "test-list.json"))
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
        })
        return audit_id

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


def do_prepare(a):
    done = {line["row_sha256"] for line in common.read_jsonl(os.path.join(a.session, AUDITS))[0]}
    waiting = [row for row in checks_validate.validate(a.session)["rows"] if row["needs_audit"] and row["row_sha256"] not in done]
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
    states = []
    for audit_id, row in key["real"].items():
        reading = readings[audit_id]
        states.append("agree" if reading["reading"] == row["expected"] else "disagree")
        common.append_jsonl(log, {
            "seq": row["seq"], "row_sha256": row["row_sha256"], "state": states[-1], "reading": reading["reading"], "seen": reading["seen"],
            "reason": reading["reason"], "package": a.package, "planted": len(key["planted"]), "ts": common.now_ts()})
    common.emit({"ok": True, "agree": states.count("agree"), "disagree": states.count("disagree")})
    return common.EXIT_OK


def main(argv=None):
    common.setup_io()
    ap = common.ArgParser(description=__doc__.split("\n")[0])
    actions = ap.add_subparsers(dest="action", required=True)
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
