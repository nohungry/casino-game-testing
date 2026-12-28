# -*- coding: utf-8 -*-
"""清單測試各測試模組共用的樣本與小工具（不是測試模組，單獨執行沒有作用）。

測試模組以 from checklist_samples import * 取得這裡的函式，以及這裡匯入的標準函式庫模組。
站點、主機名、遊戲商、帳號、試算表編號全部是編造的。

測試不得碰到本機真正的共用資料夾（~/.casino-game-testing）：匯入這個模組時就把 CHECKLIST_HOME 指到暫存資料夾，
同一個行程裡直接呼叫的函式與 run() 啟動的程式都用它，除非測試自己指定別的。
"""
import atexit
import contextlib
import hashlib
import io
import json
import os
import re
import shutil
import subprocess
import sys
import tempfile
import time
import unittest

ROOT = os.path.abspath(os.path.join(os.path.dirname(os.path.abspath(__file__)), ".."))
CK = os.path.join(ROOT, "scripts", "checklist")
sys.path.insert(0, CK)

SAMPLES_HOME = tempfile.mkdtemp(prefix="checklist-home-")
os.environ["CHECKLIST_HOME"] = SAMPLES_HOME
atexit.register(shutil.rmtree, SAMPLES_HOME, True)

GOOD_ENV = (
    "SITE_LABEL=示範站\n"
    "SITE_FRONT_HOST=dev-demo.example.com\n"
    "SITE_ADMIN_HOST=dev-demo-admin.example.com\n"
    "TEMPLATE_BOOK=https://docs.google.com/spreadsheets/d/BOOKTMPL0001/edit?gid=1#gid=1\n"
    "TEMPLATE_CASES=https://docs.google.com/spreadsheets/d/BOOKCASE0001/edit#gid=42\n"
    "TEMPLATE_CASES_TYPES=電子,小遊戲\n"
    "TEMPLATE_CASES_NAME=樣板商\n"
    "TEMPLATE_BUGLIST=https://docs.google.com/spreadsheets/d/BOOKBUGS0001/edit?gid=7\n"
    "BUG_IMAGE_FOLDER=none\n"
    "TEST_ACCOUNTS=member01,agent01\n"
)
GOOD_BOOK = "https://docs.google.com/spreadsheets/d/BOOKPROV0001/edit"


def run(script, *args, stdin=None, env=None):
    """執行 scripts/checklist/<script>；stdin 是送進標準輸入的文字，env 是另外指定的環境變數。

    執行時關掉 Python 的 UTF-8 模式：在 Windows 上，漏寫 encoding 的 open 會讓測試失敗。
    """
    child_env = {"CHECKLIST_HOME": SAMPLES_HOME, **os.environ, "PYTHONUTF8": "0", **(env or {})}
    child_env.pop("PYTHONIOENCODING", None)
    p = subprocess.run([sys.executable, os.path.join(CK, script), *args], cwd=ROOT, env=child_env,
                       input=(stdin or "").encode("utf-8"), capture_output=True)
    return subprocess.CompletedProcess(p.args, p.returncode, p.stdout.decode("utf-8", "replace"), p.stderr.decode("utf-8", "replace"))


def last_json(proc):
    """程式標準輸出的最後一行；規定是含有 ok 的 JSON 物件，不是就讓測試失敗並顯示程式的錯誤訊息。"""
    line = proc.stdout.rstrip().split("\n")[-1]
    try:
        obj = json.loads(line)
    except ValueError:
        obj = None
    if not isinstance(obj, dict) or "ok" not in obj:
        raise AssertionError(f"最後一行不是含有 ok 的 JSON 物件：{line!r}；stderr：{proc.stderr}")
    return obj


def load(*parts):
    """讀一個 JSON 檔；參數是路徑的各段。"""
    with open(os.path.join(*parts), encoding="utf-8") as f:
        return json.load(f)


def jsonl(*parts):
    """讀一個 jsonl 檔的每一列；檔案不存在是空清單。"""
    path = os.path.join(*parts)
    if not os.path.exists(path):
        return []
    with open(path, encoding="utf-8") as f:
        return [json.loads(line) for line in f]


def sha256(text):
    return hashlib.sha256(text.encode("utf-8")).hexdigest()


def temp_dir(tc):
    """測試結束就刪除的暫存資料夾。"""
    d = tempfile.mkdtemp()
    tc.addCleanup(shutil.rmtree, d, True)
    return d


def write_env(tc, text, name=".env"):
    """把設定檔內容原樣（不轉換換行）寫進新的暫存資料夾，回傳路徑。"""
    path = os.path.join(temp_dir(tc), name)
    with open(path, "w", encoding="utf-8", newline="") as f:
        f.write(text)
    return path


def mk_session(tc, mode="regression", env_text=GOOD_ENV, book=GOOD_BOOK, home=None, age_minutes=0):
    """用 session_init.py 建立測試階段資料夾，回傳（資料夾, 共用資料夾）。age_minutes＝把建立時間改成幾分鐘以前。"""
    home = home or temp_dir(tc)
    r = run("session_init.py", "--env", write_env(tc, env_text), "--mode", mode, "--book", book, "--root", temp_dir(tc),
            env={"CHECKLIST_HOME": home})
    tc.assertEqual(r.returncode, 0, r.stderr)
    session = last_json(r)["session"]
    if age_minutes:
        data = load(session, "session.json")
        data["created_at"] = time.strftime("%Y-%m-%d %H:%M:%S", time.localtime(time.time() - age_minutes * 60))
        with open(os.path.join(session, "session.json"), "w", encoding="utf-8") as f:
            json.dump(data, f, ensure_ascii=False)
    return session, home


@contextlib.contextmanager
def env_home(home):
    """在同一個行程裡直接呼叫程式的函式時，暫時把共用資料夾指到 home。"""
    old = os.environ["CHECKLIST_HOME"]
    os.environ["CHECKLIST_HOME"] = home
    try:
        yield
    finally:
        os.environ["CHECKLIST_HOME"] = old


def reader_hash():
    """讀取腳本兩個標記行之間的文字的雜湊。這裡另外算，不用 sheet_capture.py 的結果，程式算錯時測試才會失敗。"""
    with open(os.path.join(CK, "sheet_reader.js"), encoding="utf-8") as f:
        return sha256(f.read().split("// BEGIN reader\n")[1].split("\n// END reader\n")[0])


def _payload(obj):
    """讀取腳本輸出的寫法：沒有多餘空白的 JSON，鍵照順序。"""
    return json.dumps(obj, ensure_ascii=False, separators=(",", ":"))


def sheet_payload(rows, nums=None, book_id="BOOKPROV0001", gid="1", complete=True):
    """讀取腳本讀一個分頁的輸出。nums 是各列在試算表上的列號，沒給就是從 1 起連續。"""
    nums = list(range(1, len(rows) + 1)) if nums is None else nums
    return _payload({"kind": "sheet", "book_id": book_id, "gid": gid, "complete": complete, "rows": rows, "nums": nums})


def index_payload(title, tabs, book_id="BOOKPROV0001", complete=True):
    """讀取腳本讀分頁清單的輸出。tabs 是 [{"name", "gid"}, …]。"""
    return _payload({"kind": "index", "book_id": book_id, "complete": complete, "title": title, "tabs": tabs})


def _put(tc, d, key, payload):
    """把讀取腳本的輸出用 sheet_capture.py 存成擷取檔 d/key.json，回傳路徑。"""
    source = os.path.join(temp_dir(tc), "payload.json")
    with open(source, "w", encoding="utf-8", newline="") as f:
        f.write(payload)
    r = run("sheet_capture.py", "put", "--dir", d, "--name", key, "--file", source, "--sha256", sha256(payload), "--reader-sha256", reader_hash())
    tc.assertEqual(r.returncode, 0, r.stderr)
    return os.path.join(d, key + ".json")


def put_capture(tc, d, key, rows, nums=None, book_id="BOOKPROV0001", gid="1"):
    """一個分頁的擷取檔，回傳路徑。"""
    return _put(tc, d, key, sheet_payload(rows, nums, book_id, gid))


def put_index(tc, d, key, book_id, title, tabs):
    """一本試算表分頁清單的擷取檔，回傳路徑。"""
    return _put(tc, d, key, index_payload(title, tabs, book_id))
