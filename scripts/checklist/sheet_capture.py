#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""sheet_capture.py — 核對從試算表讀到的內容，存成擷取檔 <資料夾>/<名稱>.json。

用法（每個動作都要先寫 --dir <資料夾> --name <名稱>，reader-check 除外）：
  python3 scripts/checklist/sheet_capture.py reader-check [--file <讀取腳本>]
  python3 scripts/checklist/sheet_capture.py piece … --index <第幾段> --check <這一段的核對碼>        （內容從標準輸入）
  python3 scripts/checklist/sheet_capture.py put … --check <全部內容的核對碼> --reader-check <讀取腳本的核對碼> (--pieces <段數> | --file <檔案>)
  python3 scripts/checklist/sheet_capture.py put-csv … --file <csv 檔> --book-id <試算表編號> --gid <分頁的 gid>
  python3 scripts/checklist/sheet_capture.py put-index … --book-id <試算表編號> --title <試算表名稱> --tab <分頁名稱>=<gid> [--tab …]

為什麼要核對：sheet_reader.js 在瀏覽器讀到的內容要分成好幾段，由 AI 抄過來，可能抄錯或漏抄；貼進頁面的腳本也可能不完整。
所以腳本在頁面上先算好每一段、全部內容、腳本自己的核對碼（SHA-256 的前 12 個字），這裡重算一次，有一項不同就不存。

各動作：
  - reader-check：repo 裡讀取腳本的核對碼。跟瀏覽器回報的 readerCheck 相同，才是同一支腳本。
  - piece：暫存一段。結尾多出來的換行會去掉（內容本身沒有換行字元）；跟核對碼不同就不存，重送那一段。
  - put：把第 0 段起的各段接起來，核對兩個核對碼、網頁有沒有讀完整、格式，都通過才存。
    缺了幾段、有幾段壞掉、或段數寫少了，說出是哪幾段，暫存的各段都留著，補好再執行一次。
    除此之外不論有沒有通過，暫存的各段都會刪除，重來時從第 0 段送起。
  - put-csv：測試人員自己下載的分頁。合併的儲存格只有第一格有文字；看不出哪些列被隱藏，所以 hidden_known 是 false。
  - put-index：瀏覽器不能用時，人工輸入的分頁清單。
同名的擷取檔會換成新的；沒有通過時，原本的不變。

很長的數字（例如注單號）在擷取檔裡是記號 〔數字N位#HHHHHHHH〕，不是原本的數字：瀏覽器工具會把那種數字遮住，所以讀取腳本先換掉
（換法見 common.mark_numbers）。put-csv 與 put-index 存檔時也照同樣的換法換，三種來源讀到的才一樣。
更早存的擷取檔裡還是原本的數字；要跟現在讀的比對時用 marked_rows()。

之後的程式只用 load_capture() 讀擷取檔。它重算一次雜湊與隱藏的列，存檔以後被改過的不會拿來用。

最後一行輸出 {"ok": true, …}：reader-check 附 check，三個 put 附 capture（擷取檔的路徑）。
退出碼：0 成功；2 輸入不對，或沒有通過核對（沒有存任何東西）。
"""
import argparse
import csv
import io
import json
import os
import re
import shutil
import sys

import common
from common import Refused

READER = os.path.join(os.path.dirname(os.path.abspath(__file__)), "sheet_reader.js")
READER_FUNCTION = re.compile(r"^// BEGIN reader\n(.*)\n// END reader$", re.MULTILINE | re.DOTALL)
DIGITS = re.compile("[0-9]+")
BOOK_ID = re.compile("[A-Za-z0-9_-]+")
# 讀取腳本輸出的兩種內容，各有哪些鍵。雜湊是照這個順序算的，順序不同就對不上
PAYLOAD_KEYS = {
    "sheet": ("kind", "book_id", "gid", "complete", "rows", "nums"),
    "index": ("kind", "book_id", "complete", "title", "tabs"),
}


def check_code(text):
    """跟讀取腳本給的核對碼算法相同：雜湊的前 12 個字。"""
    return common.sha256_text(text)[:12]


def reader_text(path=READER):
    """讀取腳本兩個標記行之間的文字。換行一律當成 LF（用文字模式讀檔就會轉換），跟腳本在瀏覽器裡算核對碼的方式相同。"""
    with open(path, encoding="utf-8") as f:
        function = READER_FUNCTION.search(f.read())
    if not function:
        raise Refused(f"{path} 裡找不到標記行 // BEGIN reader 與 // END reader")
    return function[1]


def reader_hash(path=READER):
    return common.sha256_text(reader_text(path))


def payload_hash(capture):
    """由讀取腳本輸出的那幾個鍵算雜湊；存檔時加上的鍵（schema、source 等）不算在內。"""
    return common.sha256_text(common.canon({key: capture[key] for key in PAYLOAD_KEYS[capture["kind"]]}))


def about_hidden_rows(payload, source):
    """由列號與來源得知的隱藏列。網頁上每一列都有列號，中間（含最前面）缺的就是隱藏的；最後面隱藏的看不出來。"""
    if payload["kind"] != "sheet":
        return {}
    nums = payload["nums"]
    return {"hidden_rows": sorted(set(range(1, nums[-1])) - set(nums)), "hidden_known": source == "browser"}


def load_capture(path):
    """讀擷取檔，回傳（內容, []）。沒有這個檔、讀不出來、存檔以後被改過，都回傳（None, [說明]）。"""
    try:
        capture = common.read_json(path)
        hidden = {key: capture[key] for key in ("hidden_rows", "hidden_known") if capture["kind"] == "sheet"}
        unchanged = capture["sha256"] == payload_hash(capture) and hidden == about_hidden_rows(capture, capture["source"])
    except FileNotFoundError:
        return None, [f"沒有 {path}，要先讀取那個分頁"]
    except (OSError, ValueError, LookupError, TypeError):
        return None, [f"{path} 讀不出來，或不是 sheet_capture.py 存的檔"]
    if not unchanged:
        return None, [f"{path} 存檔以後被改過，要重新讀取那個分頁"]
    return capture, []


def marked_rows(capture):
    """一個分頁每一格的文字，很長的數字都換成記號。現在存的擷取檔本來就換過了，再換一次不會變；更早存的還是原本的數字，換過才能跟現在讀的比對。"""
    return [[common.mark_numbers(cell) for cell in row] for row in capture["rows"]]


def is_filled(value):
    return isinstance(value, str) and value != ""


def is_gid(value):
    return isinstance(value, str) and DIGITS.fullmatch(value) is not None


def is_book_id(value):
    return isinstance(value, str) and BOOK_ID.fullmatch(value) is not None


def is_row_of_text(row):
    return isinstance(row, list) and all(isinstance(cell, str) for cell in row)


def is_tab(tab):
    return isinstance(tab, dict) and tuple(tab) == ("name", "gid") and is_filled(tab["name"]) and is_gid(tab["gid"])


def sheet_problems(payload):
    """一個分頁的內容有哪些地方不合規定。"""
    rows, nums = payload["rows"], payload["nums"]
    if not is_gid(payload["gid"]):
        yield "分頁的 gid 只能是數字"
    if not isinstance(rows, list) or not all(is_row_of_text(row) for row in rows):
        yield "有的儲存格不是文字"
    elif not rows:
        yield "一列都沒有讀到"
    elif not any(common.norm(cell) for row in rows for cell in row):
        yield "每一格都是空白"
    if not isinstance(nums, list) or not all(type(n) is int and n > 0 for n in nums) or any(a >= b for a, b in zip(nums, nums[1:])):
        yield "列號要是由小到大、不重複的正整數"
    elif isinstance(rows, list) and len(rows) != len(nums):
        yield f"有 {len(rows)} 列內容、{len(nums)} 個列號，數目不同"


def index_problems(payload):
    """分頁清單有哪些地方不合規定。"""
    if not is_filled(payload["title"]):
        yield "沒有試算表的名稱"
    tabs = payload["tabs"]
    if not isinstance(tabs, list) or not tabs:
        yield "一個分頁都沒有"
        return
    for number, tab in enumerate(tabs, 1):
        if not is_tab(tab):
            yield f"第 {number} 個分頁不對：要有名稱，gid 只能是數字"
    gids = [tab["gid"] for tab in tabs if is_tab(tab)]
    for gid in dict.fromkeys(gid for gid in gids if gids.count(gid) > 1):
        yield f"有 {gids.count(gid)} 個分頁的 gid 都是 {gid}"


def payload_problems(payload):
    """要存的內容有哪些地方不合規定。三種來源都要通過。"""
    if payload["complete"] is not True:
        return ["網頁沒有讀完整：可能沒有登入、沒有權限、開錯頁面，或有隱藏的欄（讀取腳本回傳的 hiddenColumns）"]
    problems = [] if is_book_id(payload["book_id"]) else ["試算表編號不對：只能有英文字母、數字、底線、連字號"]
    return problems + list(sheet_problems(payload) if payload["kind"] == "sheet" else index_problems(payload))


def save(a, payload, source):
    """內容合規定就存成擷取檔，不合就丟 Refused。"""
    problems = payload_problems(payload)
    if problems:
        raise Refused(*problems)
    about = {"schema": 1, "source": source, "captured_at": common.now_ts(), "sha256": payload_hash(payload)}
    capture = {**payload, **about, **about_hidden_rows(payload, source)}
    path = os.path.join(a.dir, a.name + ".json")
    common.write_json_atomic(path, capture)
    return {"capture": path.replace(os.sep, "/")}


def pieces_folder(a):
    return os.path.join(a.dir, ".pieces", a.name)


def piece_path(a, index):
    return os.path.join(pieces_folder(a), f"{index}.json")


def check_no_piece_missing(a):
    """第 0 段到第 --pieces 減 1 段都要暫存過，缺任何一段就丟 Refused。"""
    missing = [str(i) for i in range(a.pieces) if not os.path.exists(piece_path(a, i))]
    if missing:
        raise Refused(f"缺少第 {'、'.join(missing)} 段；其他段還留著，補送這幾段後再執行一次")


def read_piece(path):
    """暫存的一段；檔案壞了是 None。"""
    try:
        text = common.read_json(path)
    except ValueError:
        return None
    return text if isinstance(text, str) else None


def join_pieces(a):
    """把暫存的第 0 段到第 --pieces 減 1 段依序接起來。"""
    pieces = [read_piece(piece_path(a, i)) for i in range(a.pieces)]
    broken = [str(i) for i, text in enumerate(pieces) if text is None]
    if broken:
        raise Refused(f"暫存的第 {'、'.join(broken)} 段壞了；其他段還留著，重送這幾段後再執行一次")
    return "".join(pieces)


def check_no_piece_left_out(text, a):
    """內容跟核對碼不同、後面又還有暫存的段：是 --pieces 寫少了。內容對得上時，多的是上一次讀取留下的，不用管。"""
    stored = sorted(int(name.removesuffix(".json")) for name in os.listdir(pieces_folder(a)) if DIGITS.fullmatch(name.removesuffix(".json")))
    more = [str(i) for i in stored if i >= a.pieces]
    if more and check_code(text) != a.check:
        raise Refused(f"前 {a.pieces} 段接起來跟讀取腳本算的核對碼不同，另外還暫存了第 {'、'.join(more)} 段；--pieces 要寫全部的段數。各段都還留著")


def read_exactly(path):
    """檔案的全部文字，換行不轉換。"""
    with open(path, encoding="utf-8", newline="") as f:
        return f.read()


def compare_checks(text, a):
    """核對內容與讀取腳本的核對碼；兩個都不同時一起說明，免得送兩次才知道。"""
    problems = []
    if check_code(text) != a.check:
        problems.append("內容的核對碼跟讀取腳本算的不同，有地方抄錯或漏抄")
    if a.reader_check != check_code(reader_text()):
        problems.append("在瀏覽器執行的讀取腳本跟 repo 裡的 sheet_reader.js 不同，請重新貼上整段再讀一次")
    if problems:
        raise Refused(*problems)


def parse_payload(text):
    """讀取腳本輸出的文字變回物件。寫法要完全相同，load_capture 之後才能由內容重算出同樣的雜湊。"""
    try:
        payload = json.loads(text)
    except ValueError:
        payload = None
    if not isinstance(payload, dict) or tuple(payload) != PAYLOAD_KEYS.get(str(payload.get("kind"))) or common.canon(payload) != text:
        raise Refused("內容不是讀取腳本輸出的格式")
    return payload


def do_reader_check(a):
    return {"check": check_code(reader_text(a.file))}


def do_piece(a):
    text = sys.stdin.read().rstrip("\r\n")
    if check_code(text) != a.check:
        raise Refused(f"第 {a.index} 段跟讀取腳本算的核對碼不同，沒有存；請重送這一段")
    common.write_json_atomic(piece_path(a, a.index), text)
    return {}


def do_put(a):
    if a.file is None:
        check_no_piece_missing(a)
        text = join_pieces(a)
        check_no_piece_left_out(text, a)
    else:
        text = read_exactly(a.file)
    try:
        compare_checks(text, a)
        return save(a, parse_payload(text), "browser")
    finally:
        shutil.rmtree(pieces_folder(a), ignore_errors=True)


def do_put_csv(a):
    with open(a.file, encoding="utf-8-sig", newline="") as f:
        text = f.read()
    if text.lstrip().lower().startswith(("<!doctype html", "<html")):
        raise Refused(f"{a.file} 是網頁，不是 csv 檔；可能下載時沒有登入，請重新下載")
    try:
        rows = [[common.mark_numbers(cell) for cell in row] for row in csv.reader(io.StringIO(text, newline=""), strict=True)]  # 跟讀取腳本一樣，很長的數字換成記號
    except csv.Error as e:
        raise Refused(f"{a.file} 不是完整的 csv 檔（{e}），請重新下載")
    return save(a, {"kind": "sheet", "book_id": a.book_id, "gid": a.gid, "complete": True, "rows": rows, "nums": list(range(1, len(rows) + 1))}, "csv")


def do_put_index(a):
    tabs = [{"name": common.mark_numbers(name), "gid": gid} for name, _, gid in (tab.rpartition("=") for tab in a.tab)]
    return save(a, {"kind": "index", "book_id": a.book_id, "complete": True, "title": common.mark_numbers(a.title), "tabs": tabs}, "manual")


def existing_folder(path):
    """--dir 的值。資料夾要已經存在：打錯字時不會在別的地方建立新資料夾。"""
    if not os.path.isdir(path):
        raise argparse.ArgumentTypeError(f"沒有這個資料夾：{path}")
    return path


def capture_name(name):
    """--name 的值。它也是 put 要刪除的暫存資料夾的名稱，所以不能指到別的資料夾（例如 ..）。"""
    if common.safe_name(name) != name or not name.strip(". "):
        raise argparse.ArgumentTypeError('不能是空白或只有點，也不能有 / \\ : * ? " < > |')
    return name


def whole_number(least):
    """--index 與 --pieces 的值：least 以上的整數。"""

    def parse(text):
        if not DIGITS.fullmatch(text) or int(text) < least:
            raise argparse.ArgumentTypeError(f"要是 {least} 以上的整數")
        return int(text)

    return parse


def build_parser():
    ap = common.ArgParser(description=__doc__.split("\n")[0])
    actions = ap.add_subparsers(dest="action", required=True)
    where = common.ArgParser(add_help=False)
    where.add_argument("--dir", required=True, type=existing_folder, help="擷取檔放在哪個資料夾（測試階段資料夾的 lists/raw）")
    where.add_argument("--name", required=True, type=capture_name, help="擷取檔的名稱，不含 .json")

    p = actions.add_parser("reader-check", help="算讀取腳本的核對碼")
    p.add_argument("--file", default=READER, help="讀取腳本（預設是 repo 裡的 sheet_reader.js）")
    p.set_defaults(do=do_reader_check)

    p = actions.add_parser("piece", parents=[where], help="暫存瀏覽器取出的一段內容（從標準輸入）")
    p.add_argument("--index", required=True, type=whole_number(0), help="第幾段，從 0 起")
    p.add_argument("--check", required=True, help="讀取腳本算的這一段的核對碼")
    p.set_defaults(do=do_piece)

    p = actions.add_parser("put", parents=[where], help="核對瀏覽器讀到的內容並存檔")
    p.add_argument("--check", required=True, help="讀取腳本算的全部內容的核對碼")
    p.add_argument("--reader-check", required=True, help="讀取腳本回報的 readerCheck")
    content = p.add_mutually_exclusive_group(required=True)
    content.add_argument("--pieces", type=whole_number(1), help="總共幾段；每一段都要先用 piece 暫存")
    content.add_argument("--file", help="內容已經是一個檔案時，檔案的位置")
    p.set_defaults(do=do_put)

    p = actions.add_parser("put-csv", parents=[where], help="把測試人員下載的 csv 存成擷取檔")
    p.add_argument("--file", required=True, help="csv 檔的位置")
    p.add_argument("--book-id", required=True, help="試算表編號")
    p.add_argument("--gid", required=True, help="分頁的 gid")
    p.set_defaults(do=do_put_csv)

    p = actions.add_parser("put-index", parents=[where], help="把人工輸入的分頁清單存成擷取檔")
    p.add_argument("--book-id", required=True, help="試算表編號")
    p.add_argument("--title", required=True, help="試算表的名稱")
    p.add_argument("--tab", required=True, action="append", metavar="名稱=GID", help="一個分頁，可重複；名稱本身可以有 =")
    p.set_defaults(do=do_put_index)
    return ap


def main(argv=None):
    common.setup_io()
    a = build_parser().parse_args(argv)
    try:
        result = a.do(a)
    except Refused as e:
        return common.fail(list(e.args))
    except UnicodeDecodeError:
        return common.fail(["內容不是 UTF-8 編碼"])
    except OSError as e:
        return common.fail([f"{e.filename}：讀不到或寫不進去（{e.strerror}）"])
    common.emit({"ok": True, **result})
    return common.EXIT_OK


if __name__ == "__main__":
    sys.exit(main())
