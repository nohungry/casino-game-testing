#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""common.py — 清單測試各程式共用的函式。不是命令列程式，由同一個資料夾的程式以 import common 使用。

每支程式共同的規定：
  - 最先呼叫 setup_io()；命令列參數用 ArgParser 讀。
  - 標準輸出的最後一行是一個含有 ok 的 JSON 物件：成功用 emit()，不成功用 fail()。
  - JSON 檔用 write_json_atomic()、文字檔用 write_text_atomic() 整份寫入，要一起換掉的幾個檔案用 write_texts_atomic()；
    逐行紀錄檔（jsonl）只用 append_jsonl() 往後加，不改寫舊的行。
  - 先讀、核對、再寫的，整段放在 locked() 裡：兩支程式同時寫，會互相蓋掉而沒有人知道。
退出碼：0（EXIT_OK）成功；1（EXIT_FAIL）檢查沒過；2（EXIT_USAGE）輸入不對，沒有寫入任何東西。
"""
import argparse
import contextlib
import hashlib
import json
import os
import re
import sys
import tempfile
import time

try:
    import msvcrt
except ImportError:  # 不是 Windows
    import fcntl

MIN_PYTHON = (3, 12)  # 測過的最舊版本
EXIT_OK, EXIT_FAIL, EXIT_USAGE = 0, 1, 2
TYPES = ("電子", "真人", "小遊戲", "捕魚", "體育", "彩票")
PLACEHOLDER = "{遊戲商}"  # 項目與測法的文字裡，用它代表這次測的遊戲商

# 看不見的字元：零寬空格與連接字元、斷字符號、文字方向的控制字元
ZERO_WIDTH = re.compile("[\u00ad\u061c\u115f\u1160\u180e\u200b-\u200f\u202a-\u202e\u2060-\u206f\u3164\ufeff\uffa0]")
NOT_FOR_FILE_NAMES = re.compile(r'[/\\:*?"<>|\x00-\x1f\x7f-\x9f]')
# 很長的數字：至少 13 個數字，數字之間最多夾一個空白或一個 -。瀏覽器工具會把這種內容當成卡號遮住；NUMBER_MARK 是 mark_numbers() 換上去的記號
LONG_NUMBER = re.compile("[0-9](?:[ -]?[0-9]){12,}")
NUMBER_MARK = re.compile("〔數字[0-9]+位#[0-9a-f]{8}〕")


class Refused(Exception):
    """不能做：程式停下來，什麼都不寫。參數是給使用者看的說明，一個參數一條。"""


def setup_io():
    """標準輸入、輸出、錯誤都改用 UTF-8（Windows 預設不是）。"""
    sys.stdin.reconfigure(encoding="utf-8")
    sys.stdout.reconfigure(encoding="utf-8")
    sys.stderr.reconfigure(encoding="utf-8", errors="backslashreplace")


def read_words():
    """測試人員的原話，從標準輸入讀：一字不改，只去掉最後一個換行（here-document 一定會多一個）。沒有字就丟 Refused。

    不放在命令列參數裡：雙引號裡的 $ 與反引號會先被 shell 換掉，甚至當成指令執行。
    """
    words = "" if sys.stdin.isatty() else sys.stdin.read().removesuffix("\n")
    if not is_said(words):
        raise Refused("沒有收到測試人員的原話：要照抄，用加引號的 here-document 從標準輸入送進來，至少要有一個字")
    return words


class ArgParser(argparse.ArgumentParser):
    """命令列參數不對時，最後一行同樣輸出 {"ok": false, …}，退出碼 2（argparse 原本只印說明文字）。"""

    def error(self, message):
        self.print_usage(sys.stderr)
        self.exit(fail([f"命令列參數不對：{message}"]))


def emit(obj):
    """把結果印成一行 JSON。必須是程式在標準輸出印的最後一行。"""
    print(canon(obj))


def fail(problems, code=EXIT_USAGE, labels=None):
    """問題逐條印到標準錯誤，再輸出 {"ok": false, "problems": […]}；回傳退出碼。problems 是代碼時，labels 是各代碼的說明。"""
    for problem in problems:
        print(f"錯誤：{(labels or {}).get(problem, problem)}", file=sys.stderr)
    emit({"ok": False, "problems": problems})
    return code


def canon(obj):
    """固定寫法的 JSON 文字（沒有多餘空白，鍵照原本的順序），用來算雜湊。"""
    return json.dumps(obj, ensure_ascii=False, separators=(",", ":"))


def canon_sorted(obj):
    """同 canon，但鍵依名稱排序：內容相同、順序不同的物件得到相同的文字。"""
    return json.dumps(obj, ensure_ascii=False, separators=(",", ":"), sort_keys=True)


def sha256_text(s):
    return hashlib.sha256(s.encode("utf-8")).hexdigest()


def sha256_bytes(data):
    return hashlib.sha256(data).hexdigest()


def sha256_file(path):
    with open(path, "rb") as f:
        return sha256_bytes(f.read())


def norm(s):
    """比對用的文字：去掉看不見的字元與頭尾空白，中間連續的空白（含換行）變成一個空格；None 是空字串。"""
    return " ".join(ZERO_WIDTH.sub("", s or "").split())


def mark_numbers(text):
    """文字裡每一段很長的數字（LONG_NUMBER，取最長的一段）整段換成記號 〔數字N位#HHHHHHHH〕。

    N 是那一段有幾個數字，HHHHHHHH 是那一段原文（含中間的空白與 -）的 32 位元 FNV-1a 雜湊。換過的文字再換一次不會變。
    試算表的讀取與寫入腳本（sheet_reader.js、sheet_writer.js、retest_writer.js）裡各有同樣的一份，結果要逐字相同：
    讀回來的格子裡是記號，看不到原本的數字，只看得出有沒有變。程式手上的文字（原本的數字）要跟讀回來的比對時，先用它換過。
    """

    def mark(found):
        code = 0x811C9DC5
        for byte in found[0].encode("ascii"):
            code = (code ^ byte) * 0x01000193 & 0xFFFFFFFF
        return f"〔數字{sum(map(str.isdigit, found[0]))}位#{code:08x}〕"

    return LONG_NUMBER.sub(mark, text)


def is_said(value):
    """有寫字：至少一個看得見的文字或數字。不是文字、空白、只有標點的都不算。"""
    return isinstance(value, str) and any(char.isalnum() for char in norm(value))


def fill_name(text, provider):
    """把 {遊戲商} 換成遊戲商名稱；照字面換，名稱裡的符號沒有特別意思。

    名稱最後已經是類型（甲電子），文字裡 {遊戲商} 後面又接同一個類型的（公版寫「樣板商電子」），類型只留名稱裡的那一個：
    換成「甲電子」，不是「甲電子電子」。
    """
    ending = next((word for word in TYPES if provider.endswith(word)), None)
    if ending:
        text = re.sub(re.escape(PLACEHOLDER) + "[ \u3000]*" + re.escape(ending), lambda _: PLACEHOLDER, text)
    return text.replace(PLACEHOLDER, provider)


def safe_name(s):
    """可以當檔名的文字：Windows 不允許的字元與控制字元換成 _；空的是 _。"""
    return NOT_FOR_FILE_NAMES.sub("_", s) or "_"


def join(texts):
    """報告裡並列的幾樣東西，用頓號接起來；不是文字的先變成文字。"""
    return "、".join(map(str, texts))


def in_brackets(texts):
    """接在一句話後面的補充：（甲、乙）；沒有東西就不寫括號。"""
    texts = list(texts)
    return f"（{join(texts)}）" if texts else ""


def case_name(label):
    """報告裡寫 Case 3；清單存檔的名稱是 case 3。"""
    return re.sub(r"^case (?=\d)", "Case ", label)


def a1(row, col):
    """試算表的儲存格位置；列與欄都從 1 起，a1(14, 3) 是 C14。"""
    letters = ""
    while col:
        col, rest = divmod(col - 1, 26)
        letters = chr(ord("A") + rest) + letters
    return f"{letters}{row}"


def absolute(path):
    """絕對路徑，分隔一律用 /。存進檔案、印出來的絕對路徑都用這個寫法。"""
    return os.path.abspath(path).replace(os.sep, "/")


def same_path(one, other):
    """兩個路徑是不是同一個位置；Windows 的路徑不分大小寫。"""
    return os.path.normcase(os.path.realpath(one)) == os.path.normcase(os.path.realpath(other))


TS_FORMAT = "%Y-%m-%d %H:%M:%S"


def now_ts():
    """現在的本機時間，YYYY-MM-DD HH:MM:SS。"""
    return time.strftime(TS_FORMAT)


def ts_of(epoch):
    """秒數（例如檔案時間）變成 now_ts() 的寫法。"""
    return time.strftime(TS_FORMAT, time.localtime(epoch))


def epoch_of(ts):
    """now_ts() 寫法的時間變回秒數。"""
    return time.mktime(time.strptime(ts, TS_FORMAT))


def home_dir():
    """這台電腦上每次測試共用的資料夾（只回傳位置，不建立）。在 repo 外面，清掉 reports/ 不會影響；可用環境變數 CHECKLIST_HOME 改位置。"""
    return os.environ.get("CHECKLIST_HOME") or os.path.join(os.path.expanduser("~"), ".casino-game-testing")


def read_json(path):
    with open(path, encoding="utf-8") as f:
        return json.load(f)


def read_session(session, *parts):
    """讀測試階段資料夾裡的一個 JSON 檔。"""
    return read_json(os.path.join(session, *parts))


PLATFORMS = {"PC": "電腦版", "MOBILE": "手機版"}  # 全檢表結果欄的「測試平台」；後面是給人看的說法


def platform_of(session):
    """這次測的是哪一個平台（PLATFORMS 的鍵）；舊的資料夾沒有寫，是電腦版。"""
    return read_session(session, "session.json").get("platform", "PC")


LOCK = ".lock"
LOCK_SECONDS = 30


def _lock(f):
    """鎖住檔案；別的程式鎖著時丟 PermissionError 或 BlockingIOError。用作業系統的鎖：程式結束（當機也是）就放開，不會留下要人清掉的。"""
    if os.name == "nt":
        f.seek(0)
        msvcrt.locking(f.fileno(), msvcrt.LK_NBLCK, 1)
    else:
        fcntl.flock(f, fcntl.LOCK_EX | fcntl.LOCK_NB)


def _unlock(f):
    if os.name == "nt":
        f.seek(0)
        msvcrt.locking(f.fileno(), msvcrt.LK_UNLCK, 1)
    else:
        fcntl.flock(f, fcntl.LOCK_UN)


@contextlib.contextmanager
def locked(folder, seconds=LOCK_SECONDS):
    """with 的範圍裡，同一個資料夾只有一支程式在寫。別的程式還沒寫完就等它，超過 seconds 秒丟 Refused。同一支程式不能對同一個資料夾鎖兩次。"""
    give_up = time.monotonic() + seconds
    with open(os.path.join(folder, LOCK), "ab") as f:
        while True:
            try:
                _lock(f)
                break
            except (PermissionError, BlockingIOError):
                if time.monotonic() > give_up:
                    raise Refused(f"另一支程式正在寫 {absolute(folder)}，等了 {seconds} 秒還沒寫完；什麼都沒有寫，請再執行一次") from None
                time.sleep(0.05)
        try:
            yield
        finally:
            _unlock(f)


@contextlib.contextmanager
def locked_home():
    """同 locked()，鎖的是共用資料夾；還沒有這個資料夾就先建立。"""
    os.makedirs(home_dir(), exist_ok=True)
    with locked(home_dir()):
        yield


def write_texts_atomic(texts):
    """寫入 {路徑: 內容}：全部先寫到同一個資料夾的暫存檔，再照順序改名。磁碟滿了，或有一個被別的程式開著時，每一個檔案都維持原本的內容。

    資料夾不存在就建立：共用資料夾（home_dir）在第一次使用的電腦上還不存在。
    """
    written, path = {}, ""
    try:
        for path, text in texts.items():
            folder = os.path.dirname(os.path.abspath(path))
            os.makedirs(folder, exist_ok=True)
            fd, written[path] = tempfile.mkstemp(prefix=".tmp-", dir=folder)
            with os.fdopen(fd, "w", encoding="utf-8", newline="\n") as f:
                f.write(text)
        for path in filter(os.path.exists, texts):
            os.replace(path, path)  # 改成自己的名字，內容不變；Windows 上被別的程式開著的檔案會在這裡失敗，這時一個都還沒換掉
        for path, tmp in written.items():
            os.replace(tmp, path)
    except BaseException as e:
        for tmp in filter(os.path.exists, written.values()):
            os.unlink(tmp)
        if isinstance(e, OSError) and not e.filename:  # 磁碟滿了：錯誤裡沒有寫是哪一個檔案
            raise OSError(e.errno, e.strerror, path) from e
        raise


def write_text_atomic(path, text):
    write_texts_atomic({path: text})


def json_text(obj):
    """JSON 檔的內容。"""
    return json.dumps(obj, ensure_ascii=False, indent=2) + "\n"


def write_json_atomic(path, obj):
    write_text_atomic(path, json_text(obj))


def cannot_write(e):
    """寫入失敗（OSError）給使用者看的說明。"""
    return f"寫不進 {absolute(e.filename2 or e.filename)}（{e.strerror}）；被別的程式開著就先關掉，磁碟滿了就先清出空間，再執行一次"


def _has_unfinished_line(path):
    """檔案有內容、而且最後一個位元組不是換行：上一次寫到一半就中斷。"""
    try:
        with open(path, "rb") as f:
            size = f.seek(0, os.SEEK_END)
            if not size:
                return False
            f.seek(size - 1)
            return f.read(1) != b"\n"
    except FileNotFoundError:
        return False


def append_jsonl(path, obj):
    """在紀錄檔最後加一行，寫進磁碟才返回。上一行沒寫完時先補換行，兩行才不會連在一起、一起讀不出來。"""
    line = canon(obj) + "\n"
    if _has_unfinished_line(path):
        line = "\n" + line
    with open(path, "a", encoding="utf-8", newline="\n") as f:
        f.write(line)
        f.flush()
        os.fsync(f.fileno())


def parse_jsonl_line(line):
    """紀錄檔的一行（bytes）變回物件；不是 UTF-8、不是 JSON、或不是物件，都丟 ValueError。"""
    obj = json.loads(line.decode("utf-8"))
    if not isinstance(obj, dict):
        raise ValueError("不是物件")
    return obj


def jsonl_lines(path):
    """紀錄檔每一行的（行號, 原始內容, 物件）；讀不出來的那一行，物件是 None。行號從 1 起，空白行略過，檔案不存在是 []。

    逐行解碼：中斷可能剛好停在一個中文字的中間，那一行讀不出來，其他行不受影響。
    """
    try:
        with open(path, "rb") as f:
            raw = [(number, line.rstrip(b"\r\n")) for number, line in enumerate(f, 1) if line.strip()]
    except FileNotFoundError:
        return []
    lines = []
    for number, line in raw:
        try:
            lines.append((number, line, parse_jsonl_line(line)))
        except ValueError:
            lines.append((number, line, None))
    return lines


def read_jsonl(path):
    """讀逐行紀錄檔，回傳（各列, 讀不出來的行號）。"""
    lines = jsonl_lines(path)
    return [obj for _, _, obj in lines if obj is not None], [number for number, _, obj in lines if obj is None]


if sys.version_info < MIN_PYTHON:
    setup_io()
    sys.exit(fail(["要用 Python {}.{} 以上，現在是 {}.{}；有 uv 的話，把指令開頭的 python3 改成 uv run python".format(*MIN_PYTHON, *sys.version_info[:2])]))
