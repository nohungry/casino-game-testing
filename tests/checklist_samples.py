# -*- coding: utf-8 -*-
"""清單測試各測試模組共用的樣本與小工具（不是測試模組，單獨執行沒有作用）。

測試模組以 from checklist_samples import * 取得這裡的函式，以及這裡匯入的標準函式庫模組。
站點、主機名、遊戲商、帳號、試算表編號全部是編造的。

測試不得碰到本機真正的共用資料夾（~/.casino-game-testing）：匯入這個模組時就把 CHECKLIST_HOME 指到暫存資料夾，
同一個行程裡直接呼叫的函式與 run() 啟動的程式都用它，除非測試自己指定別的。
"""
import atexit
import contextlib
import csv
import hashlib
import importlib
import io
import itertools
import json
import os
import re
import shutil
import subprocess
import sys
import tempfile
import time
import unittest
from decimal import Decimal
from types import SimpleNamespace
from unittest import mock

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
    "TEST_ACCOUNTS=member01,agent01\n"
)
GOOD_BOOK = "https://docs.google.com/spreadsheets/d/BOOKPROV0001/edit"
NO_CASES_ENV = re.sub(r"(?m)^(TEMPLATE_CASES\w*)=.*$", r"\1=none", GOOD_ENV)  # 沒有 case 公版

# 公版那本試算表的分頁；ONE_TAB 是剛建好、什麼都沒有的試算表（一定會有一個分頁）
TMPL = [
    {"name": "電子遊戲", "gid": "21"},
    {"name": "捕魚遊戲", "gid": "22"},
    {"name": "真人遊戲", "gid": "23"},
    {"name": "小遊戲", "gid": "25"},
    {"name": "投注記錄", "gid": "24"},
]
ONE_TAB = [{"name": "工作表1", "gid": "0"}]

# 全檢表的項目（名稱, 說明）
ITEMS = [
    ("廠商入口圖", "看得到這間廠商的圖"),
    ("廠商名稱", "名稱跟這間廠商相同"),
    ("遊戲入口圖", "看得到這款遊戲的圖"),
    ("金額顯示", "可正確顯示金額"),
    ("遊戲動畫", "動畫有在動"),
]
# case 公版的內容（主測試項目, 次項目, 子項目, 測試內容, 預期結果）；裡面的遊戲商名稱是「樣板商」
CASES = [
    ("遊戲入口", "遊戲商入口", "電腦版", "看樣板商的遊戲商入口", "有樣板商入口、圖片正常"),
    ("遊戲入口", "遊戲列表", "圖與名稱", "看 樣板商 底下每款遊戲", "圖片正常"),
    ("開遊戲並下注", "下注", "每款遊戲", "每款遊戲下一注", "扣款、派彩正確"),
]


def _child_env(env):
    """子行程的環境變數。關掉 Python 的 UTF-8 模式：在 Windows 上，漏寫 encoding 的 open 會讓測試失敗。"""
    found = {"CHECKLIST_HOME": SAMPLES_HOME, **os.environ, "PYTHONUTF8": "0", **(env or {})}
    found.pop("PYTHONIOENCODING", None)
    return found


def run(script, *args, stdin=None, env=None):
    """執行 scripts/checklist/<script>；stdin 是送進標準輸入的文字，env 是另外指定的環境變數。"""
    p = subprocess.run([sys.executable, os.path.join(CK, script), *args], cwd=ROOT, env=_child_env(env),
                       input=(stdin or "").encode("utf-8"), capture_output=True)
    return subprocess.CompletedProcess(p.args, p.returncode, p.stdout.decode("utf-8", "replace"), p.stderr.decode("utf-8", "replace"))


def start(script, *args, stdin="", env=None):
    """開始執行，不等它結束：讓幾支程式同時跑。wait() 回傳退出碼。"""
    process = subprocess.Popen([sys.executable, os.path.join(CK, script), *args], cwd=ROOT, env=_child_env(env),
                               stdin=subprocess.PIPE, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    with process.stdin:
        process.stdin.write(stdin.encode("utf-8"))
    return process


def call(script, *args, stdin=None, home=None):
    """結果跟 run() 相同，但在同一個行程裡執行，快很多。只用來準備樣本；要驗證的那一次用 run()，才會測到編碼與命令列。"""
    module = importlib.import_module(script.removesuffix(".py"))
    out, err = io.StringIO(), io.StringIO()
    with env_home(home or os.environ["CHECKLIST_HOME"]), mock.patch("common.setup_io"), mock.patch("sys.stdin", io.StringIO(stdin or "")):
        with contextlib.redirect_stdout(out), contextlib.redirect_stderr(err):
            try:
                code = module.main(list(args))
            except SystemExit as e:  # 命令列參數不對
                code = e.code
    return subprocess.CompletedProcess([script, *args], code, out.getvalue(), err.getvalue())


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


def read_text(path):
    with open(path, encoding="utf-8") as f:
        return f.read()


def read_bytes(path):
    with open(path, "rb") as f:
        return f.read()


def write_text(path, text, encoding="utf-8"):
    """原樣寫入，不轉換換行。"""
    with open(path, "w", encoding=encoding, newline="") as f:
        f.write(text)


def append_text(path, text):
    with open(path, "a", encoding="utf-8", newline="") as f:
        f.write(text)


def append_bytes(path, data):
    with open(path, "ab") as f:
        f.write(data)


def write_bytes(path, data):
    with open(path, "wb") as f:
        f.write(data)


def write_json(path, obj):
    write_text(path, json.dumps(obj, ensure_ascii=False))


def rewrite(session, change, *parts):
    """讀出資料夾裡的一個 JSON 檔，用 change 就地修改，再寫回去。"""
    path = os.path.join(session, *parts)
    obj = load(path)
    change(obj)
    write_json(path, obj)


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


def review_on(session, quote="這次也要複查"):
    """跟 audit.py on 寫的一樣：有附截圖的結果另外複查。平常（沒有這個檔）不複查。"""
    import common

    write_json(os.path.join(session, "review.json"), {"schema": 1, "on": True, "quote": quote, "ts": common.now_ts()})


def mk_session(tc, mode="regression", env_text=GOOD_ENV, book=GOOD_BOOK, home=None, age_minutes=0, images="none", review=True):
    """用 session_init.py 建立測試階段資料夾，回傳（資料夾, 共用資料夾）。age_minutes＝把建立時間改成幾分鐘以前；images＝放 Bug 截圖的雲端資料夾連結。

    review＝有附截圖的結果要不要另外複查：樣本預設要，複查以後怎麼算才測得到。工具平常不複查，測平常的樣子時寫 False。
    """
    home = home or temp_dir(tc)
    r = call("session_init.py", "--env", write_env(tc, env_text), "--mode", mode, "--book", book, "--images", images, "--root", temp_dir(tc))
    tc.assertEqual(r.returncode, 0, r.stderr)
    session = last_json(r)["session"]
    if review:
        review_on(session)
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


def check_code(text):
    """讀取腳本給的核對碼：雜湊的前 12 個字。"""
    return sha256(text)[:12]


def reader_check():
    """讀取腳本兩個標記行之間的文字的核對碼。這裡另外算，不用 sheet_capture.py 的結果，程式算錯時測試才會失敗。"""
    with open(os.path.join(CK, "sheet_reader.js"), encoding="utf-8") as f:
        return check_code(f.read().split("// BEGIN reader\n")[1].split("\n// END reader\n")[0])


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
    r = call("sheet_capture.py", "put", "--dir", d, "--name", key, "--file", source, "--check", check_code(payload), "--reader-check", reader_check())
    tc.assertEqual(r.returncode, 0, r.stderr)
    return os.path.join(d, key + ".json")


def put_capture(tc, d, key, rows, nums=None, book_id="BOOKPROV0001", gid="1"):
    """一個分頁的擷取檔，回傳路徑。"""
    return _put(tc, d, key, sheet_payload(rows, nums, book_id, gid))


def put_csv(tc, d, key, rows, book_id="BOOKPROV0001", gid="1"):
    """測試人員自己下載的 csv 存成的擷取檔，回傳路徑。"""
    source = os.path.join(temp_dir(tc), "tab.csv")
    with open(source, "w", encoding="utf-8-sig", newline="") as f:
        csv.writer(f).writerows(rows)
    r = call("sheet_capture.py", "put-csv", "--dir", d, "--name", key, "--file", source, "--book-id", book_id, "--gid", gid)
    tc.assertEqual(r.returncode, 0, r.stderr)
    return os.path.join(d, key + ".json")


def put_index(tc, d, key, book_id, title, tabs):
    """一本試算表分頁清單的擷取檔，回傳路徑。"""
    return _put(tc, d, key, index_payload(title, tabs, book_id))


# ---- 清單：全檢表與 test case ----


def checklist_rows(
    items,
    prechecks=(("是否有大廳", "說明"),),
    providers=(("甲", "PC"), ("甲", "MOBILE")),
    stats=("已測試", "通過", "未通過", "無法測試", "無此功能"),
    site="示範站",
    date="12/28",
):
    """一個全檢表分頁的全部儲存格：四列表頭、事前確認、測試內容、統計區。providers 是每一欄的（遊戲商, 平台）。"""
    blank = [""] * len(providers)
    head = [
        ["", "測試站點", *[site] * len(providers)],
        ["", "測試時間", *[date] * len(providers)],
        ["", "測試遊戲商", *[name for name, _ in providers]],
        ["", "測試平台", *[platform for _, platform in providers]],
    ]
    questions = [["事前確認", "", *blank], *[[name, desc, *blank] for name, desc in prechecks]]
    tests = [["測試內容", "", *blank], *[[name, desc, *blank] for name, desc in items]]
    return head + questions + tests + [["", label, *blank] for label in stats]


def cases_rows(cases, sites=("示範站",), link_col=False):
    """一個 test case 分頁的全部儲存格；項次從 1 起。"""
    head = ["項次", "主測試項目", "次項目", "子項目", "測試內容", "預期結果", *sites, "備註", *(["對應全檢表"] if link_col else [])]
    return [head, *[[str(n), *case, *[""] * (len(head) - 6)] for n, case in enumerate(cases, 1)]]


def snap(session):
    """清單存檔。"""
    return load(session, "lists", "test-list.json")


PRECHECKS = (("是否有大廳", "說明"),)


def _rows_for(entry, providers, case_rows, items, template_items, columns, prechecks):
    """tabs.json 列出要讀的一個分頁，對應的樣本內容。"""
    import common

    key = entry["key"]
    if key.startswith("template-checklist-"):
        return checklist_rows(template_items or items, prechecks)
    if key.startswith("checklist-"):
        names = columns or [name for name, type_name in providers if "checklist-" + type_name == key]
        return checklist_rows(items, prechecks, providers=[(name, platform) for name in names for platform in ("PC", "MOBILE")])
    owner = next(name for name, _ in providers if "cases-" + common.safe_name(name) == key)
    rows = case_rows[owner] if isinstance(case_rows, dict) else case_rows
    return rows or cases_rows(CASES)


def case_session(
    tc,
    case_rows=None,
    provider="甲",
    providers=None,
    book=({"name": "Buglist", "gid": "14"},),
    home=None,
    env_text=GOOD_ENV,
    items=ITEMS,
    template_items=None,
    columns=None,
    nums=None,
    prechecks=PRECHECKS,
    mode="regression",
    age_minutes=0,
    images="none",
    review=True,
):
    """從建立資料夾做到清單存檔，回傳（資料夾, 共用資料夾, build_snapshot 的執行結果）。

    預設是最常見的情況：表單只有 Buglist 分頁，全檢表與 test case 都讀公版。
    providers＝[(名稱, 類型)…]，沒給就是一間電子遊戲商 provider；book＝表單有哪些分頁；case_rows＝test case 分頁的內容，
    可以是 {遊戲商: 內容}；columns＝全檢表分頁有哪些遊戲商的欄位；nums＝全檢表各列的列號（中間缺的就是隱藏的列）；
    prechecks＝事前確認的（名稱, 說明）。
    """
    session, home = mk_session(tc, mode=mode, env_text=env_text, home=home, age_minutes=age_minutes, images=images, review=review)
    raw = os.path.join(session, "lists", "raw")
    providers = providers or [(provider, "電子")]
    put_index(tc, raw, "index-book", "BOOKPROV0001", "表單", list(book))
    put_index(tc, raw, "index-template", "BOOKTMPL0001", "公版", TMPL)
    named = [arg for name, type_name in providers for arg in ("--provider", f"{name}:{type_name}")]
    r = call("book_tabs.py", "--session", session, *named)
    tc.assertEqual(r.returncode, 0, r.stderr)
    tabs = load(session, "lists", "tabs.json")
    for entry in tabs["to_capture"] + tabs["to_compare"]:
        rows = _rows_for(entry, providers, case_rows, items, template_items, columns, prechecks)
        numbers = nums if entry["key"].startswith("checklist-") else None
        put_capture(tc, raw, entry["key"], rows, numbers, book_id=entry["book_id"], gid=entry["gid"])
    return session, home, call("build_snapshot.py", "--session", session, home=home)


def recapture_cases(tc, session, rows):
    """test case 分頁的內容改了：重新讀取、重新整理清單。只用在一間遊戲商的樣本。"""
    entry = next(e for e in load(session, "lists", "tabs.json")["to_capture"] if e["key"].startswith("cases-"))
    put_capture(tc, os.path.join(session, "lists", "raw"), entry["key"], rows, book_id=entry["book_id"], gid=entry["gid"])
    r = call("build_snapshot.py", "--session", session)
    tc.assertEqual(r.returncode, 0, r.stderr)


def remember(home, session):
    """把這次的清單記成「上次確認過的」。"""
    import build_snapshot

    with env_home(home):
        build_snapshot.remember_lists(snap(session))


# ---- 計畫 ----

LOOK_ONLY = dict(items=ITEMS[:3] + ITEMS[4:], case_rows=cases_rows(CASES[:2]))  # 沒有金額類的項目：不下注就能全部測完
MEMBERS = [{"name": "member01", "role": "main", "agent": "agent01"}, {"name": "member02", "role": "second", "agent": "agent01"}]


def std_session(tc, mode="regression", home=None, games=("G1", "G2", "G3", "G4", "G5", "G6", "G7", "G8"), **case_kw):
    """清單已存檔、大廳的遊戲清單也讀好的測試階段資料夾，回傳（資料夾, 共用資料夾）。建立時間是一小時前。"""
    import common

    session, home, r = case_session(tc, mode=mode, home=home, age_minutes=60, **case_kw)
    tc.assertEqual(r.returncode, 0, r.stderr)
    for p in load(session, "lists", "tabs.json")["providers"]:
        path = os.path.join(session, "evidence", f"games-{common.safe_name(p['name'])}.json")
        write_json(path, {"provider": p["name"], "games": list(games), "captured_at": common.now_ts()})
    return session, home


def _plan_provider(session, p):
    """計畫裡的一間遊戲商：前 5 款是主要遊戲，接著 2 款替補，第 8 款給第二個會員。"""
    import common

    evidence_file = f"evidence/games-{common.safe_name(p['name'])}.json"
    games = load(session, *evidence_file.split("/"))["games"]
    main = games[:5]
    second = games[7] if len(games) > 7 else next((g for g in games if g not in main), games[0])
    roles = [(g, "main") for g in main] + [(g, "backup") for g in games[5:7]] + [(second, "second_member")]
    return {
        "name": p["name"],
        "type": p["type"],
        "entrances": [{"id": "9001/1", "state": "開啟", "main": True}, {"id": "8002/1", "state": "開啟", "main": False}],
        "total_games": len(games),
        "games_evidence": evidence_file,
        "games": [{"name": g, "role": role} for g, role in roles],
    }


_ELSEWHERE = {"kind": "money", "needs": ["look", "bet"], "will_test": False, "skip_reason": "other_site"}
_FROM_CASE = {"method": {"source": "case", "text": "照 test case"}}
# 各項目在計畫裡跟預設值不同的欄位；derive 是由哪一個 case 判定（那個類型有 case 時才用）
_PLAN_BY_NAME = {
    "廠商入口圖": {"derive": "case/1", "only_by_case": True},
    "廠商名稱": {"kind": "text_match", "method": {"source": "supplement", "text": "比對前台顯示的{遊戲商}名稱與後台的遊戲商名稱"}},
    "遊戲入口圖": {"scope": "game", "derive": "case/2", "is_launch": True},
    "金額顯示": {"scope": "game", **_ELSEWHERE},
    "遊戲動畫": {"scope": "game", "motion": True},
    "case 1": _FROM_CASE,
    "case 2": {"scope": "game", **_FROM_CASE},
    "case 3": {"scope": "game", **_FROM_CASE, **_ELSEWHERE},
}


def _plan_entry(item, case_ids):
    """計畫裡的一項。case_ids 是可以用來判定它的 case；那個類型沒有 case 時是空的。"""
    special = dict(_PLAN_BY_NAME.get(item["name"], {}))
    derive, only_by_case = special.pop("derive", None), special.pop("only_by_case", False)
    entry = {
        "id": item["id"],
        "scope": "provider",
        "kind": "precheck" if item["section"] == "precheck" else "visual",
        "method": {"source": "supplement", "text": "看畫面"},
        "derive_from": [derive] if derive in case_ids else [],
        "own_test": True,
        "expect": "正常顯示",
        "fail_when": "沒有顯示或顯示錯誤",
        "search_places": ["遊戲選單"],
        "needs": ["look"],
        "will_test": True,
        "skip_reason": None,
        "skip_quote": None,
        "motion": False,
        "is_launch": False,
        "governs": [],
        **special,
    }
    if only_by_case and entry["derive_from"]:
        entry.update(own_test=False, **_FROM_CASE)
    if entry["will_test"] is False and entry["skip_reason"] is None:
        raise AssertionError(f"樣本 {item['name']} 不會測，要寫原因")
    return json.loads(json.dumps(entry))  # 各項不共用同一個物件


def setting(**over):
    """計畫裡一筆合格的後台設定：甲的入口開緊急維護，為了測遊戲動畫。affects 可以不寫，樣本沒有寫。"""
    return {
        "id": "S1",
        "setting": "maintenance_now",
        "timing": "test",
        "level": "site",
        "target": "9001/1",
        "providers": ["甲"],
        "page": "遊戲維護設定",
        "to": "新增一筆緊急維護（狀態：開），測完刪掉那一筆",
        "items": ["電子/測試內容/遊戲動畫#1"],
        **over,
    }


def mk_plan(session, **over):
    """寫一份計畫（回歸測試下是合格的）並回傳。over 換掉最上層的鍵；給函式時，傳入預設值、用它回傳的值。

    只給 members、沒有第二個會員時，預設的遊戲不列給它；只給 settings 時，它們列出的項目改成會測而且需要改設定；
    只給 only 時，預設的項目只留那幾項與判定它們的 case。
    """
    import build_snapshot

    snapshot = snap(session)
    index = build_snapshot.index_items(snapshot)
    providers = load(session, "lists", "tabs.json")["providers"]
    with_cases = {p["type"] for p in providers if snapshot["cases"] and p["name"] in snapshot["cases"]["sources"]}
    cases = [i for i, item in index.items() if item["section"] == "case"]
    plan = {
        "schema": 1,
        "snapshot_sha256": build_snapshot.content_hash(snapshot),
        "platform": "PC",
        "members": MEMBERS,
        "only": None,
        "providers": [_plan_provider(session, p) for p in providers],
        "settings": [],
        "entries": [_plan_entry(item, cases if item["type"] in with_cases else []) for item in index.values()],
    }
    for key, value in over.items():
        plan[key] = value(plan[key]) if callable(value) else value
    if "providers" not in over and all(member["role"] != "second" for member in plan["members"]):
        for provider in plan["providers"]:
            provider["games"] = [game for game in provider["games"] if game["role"] != "second_member"]
    if "entries" not in over:
        listed = {item_id for each in plan["settings"] for item_id in each["items"]}
        for entry in plan["entries"]:
            if entry["id"] in listed:
                entry.update(needs=[*entry["needs"], "settings"], will_test=True, skip_reason=None)
        if plan["only"] is not None:
            only = {item_id for entry in plan["entries"] if entry["id"] in plan["only"] for item_id in (entry["id"], *entry["derive_from"])}
            plan["entries"] = [entry for entry in plan["entries"] if entry["id"] in only]
    write_json(os.path.join(session, "plan.json"), plan)
    return plan


def edit(suffix, **kw):
    """回傳一個函式：把識別碼以 suffix 結尾的項目就地改掉，並回傳同一個清單。"""

    def change(entries):
        for entry in entries:
            if entry["id"].endswith(suffix):
                entry.update(kw)
        return entries

    return change


def approve(tc, session, home=None, quote="可以", replace=False):
    """印出確認畫面，再用設定檔的主機名確認計畫。"""
    r = call("plan_render.py", "--session", session, home=home)
    tc.assertEqual(r.returncode, 0, r.stderr)
    site = load(session, "config.json")["site"]
    hosts = ("--front-host", site["front_host"], "--admin-host", site["admin_host"])
    again = ("--replace",) if replace else ()
    r = call("plan_approve.py", "approve", "--session", session, *hosts, *again, stdin=quote, home=home)
    tc.assertEqual(r.returncode, 0, r.stderr)


# ---- 結果列 ----

_SHOT = itertools.count(1)
PNG = b"\x89PNG\r\n\x1a\n"  # PNG 檔固定的開頭


def evidence(session, name=None, age=0, content=None):
    """建立一個證據檔，回傳它在資料夾裡的路徑。age＝檔案時間是幾秒以前。每一張的內容都不同。"""
    name = name or f"shot-{next(_SHOT)}.png"
    path = os.path.join(session, "evidence", name)
    write_bytes(path, PNG + name.encode("utf-8") if content is None else content)
    when = time.time() - age
    os.utime(path, (when, when))
    return "evidence/" + name


def _plan_item(session, suffix):
    """計畫裡識別碼以 suffix 結尾的項目，以及它適用的第一間遊戲商。"""
    import build_snapshot

    plan, snapshot = load(session, "plan.json"), snap(session)
    entry = next(e for e in plan["entries"] if e["id"].endswith(suffix))
    return entry, next(p for p in plan["providers"] if build_snapshot.applies(snapshot, entry["id"], p))


def _main_entrance(provider):
    return next(e["id"] for e in provider["entrances"] if e["main"])


def row(session, suffix, **over):
    """一筆合格的結果列（還沒寫入）；除了證據檔，內容不隨時間或次數改變。"""
    entry, provider = _plan_item(session, suffix)
    looked = {"looked_at": "畫面", "seen": "正常"}  # 通過、未通過的每一種檢查都要寫
    observed = {
        "precheck": {"answer": "是"},
        "text_match": {**looked, "a": {"where": "前台", "text": "同一個名稱"}, "b": {"where": "後台", "text": "同一個名稱"}},
    }.get(entry["kind"], looked)
    result = {
        "item_id": entry["id"],
        "provider": provider["name"],
        "platform": "PC",
        "target": {
            "game": "G1" if entry["scope"] == "game" else None,
            "entrance": _main_entrance(provider) if entry["scope"] == "entrance" else None,
        },
        "kind": entry["kind"],
        "verdict": "answered" if entry["kind"] == "precheck" else "pass",
        "observed": observed,
        "method": entry["method"]["source"],
        "reason_code": None,
        "note": "",
        **over,
    }
    if "evidence" not in over:
        result["evidence"] = [evidence(session, age=age) for age in ((2, 1, 0) if entry["motion"] else (0,))]
    return result


def add_row(tc, session, suffix, **over):
    """用 checks_append.py 寫入一筆結果列，回傳執行結果。"""
    path = os.path.join(temp_dir(tc), "row.json")
    write_json(path, row(session, suffix, **over))
    return call("checks_append.py", "row", "--session", session, "--file", path)


def add_old_row(tc, session, suffix, **over):
    """寫入一筆該寫的沒有寫齊的結果列（例如 evidence=[]），像舊版程式寫的那樣，回傳執行結果。

    現在這種列寫入時就會擋下；舊的紀錄裡還有，重算時要標成不算數。其他的檢查（對象、截圖、計畫的確認）照樣會擋。
    """
    with mock.patch("checks_append.refuse_incomplete"):
        return add_row(tc, session, suffix, **over)


def _targets(entry, provider, substitutes):
    """一項在一間遊戲商要測的對象。"""
    if entry["scope"] == "provider":
        return [{"game": None, "entrance": None}]
    if entry["scope"] == "entrance":
        return [{"game": None, "entrance": _main_entrance(provider)}]
    games = [g["name"] for g in provider["games"] if g["role"] == "main"]
    replaced = {s["from"]: s["to"] for s in substitutes if s["provider"] == provider["name"]}
    used = [replaced.get(g, g) for g in games]
    return [{"game": g, "entrance": None} for g in (dict.fromkeys(games + used) if entry["is_launch"] else used)]


def fill_all(tc, session, skip=(), providers=None):
    """會測的每一項、每個對象，各寫一筆通過的結果列（由 case 判定的項目沒有自己的列）。"""
    import build_snapshot

    plan, snapshot = load(session, "plan.json"), snap(session)
    index = build_snapshot.index_items(snapshot)
    substitutes = [c for c in jsonl(session, "plan-changes.jsonl") if c["type"] == "substitute"]
    for entry in plan["entries"]:
        answered_by_case = index[entry["id"]]["section"] == "item" and not entry["own_test"]
        if not entry["will_test"] or answered_by_case or entry["id"].endswith(tuple(skip)):
            continue
        for provider in plan["providers"]:
            if (providers and provider["name"] not in providers) or not build_snapshot.applies(snapshot, entry["id"], provider):
                continue
            for target in _targets(entry, provider, substitutes):
                r = add_row(tc, session, entry["id"], provider=provider["name"], target=target)
                tc.assertEqual(r.returncode, 0, r.stderr)


# ---- 複查 ----


def review_all(tc, session, real=None, planted="cannot_judge", seen="看到…", reason=""):
    """把要複查的都複查完，回傳複查了幾包。

    real＝真的項目一律判讀成什麼（沒給就跟原結果相同）；planted＝混入的樣本判讀成什麼；seen、reason＝代理寫的看到什麼與理由。
    """
    count = 0
    while True:
        prepared = last_json(call("audit.py", "prepare", "--session", session))
        if prepared["package"] is None:
            return count
        count += 1
        folder = os.path.join(session, "audit", f"package-{prepared['package']}")
        key = load(session, "audit", f".key-{prepared['package']}.json")
        readings = []
        for entry in load(folder, "package.json")["entries"]:
            expected = key["real"].get(entry["audit_id"], {}).get("expected")
            reading = planted if entry["audit_id"] in key["planted"] else real or expected
            readings.append({"audit_id": entry["audit_id"], "reading": reading, "seen": seen, "reason": reason})
        write_json(os.path.join(folder, "readings.json"), readings)
        r = call("audit.py", "compare", "--session", session, "--package", str(prepared["package"]))
        tc.assertEqual(r.returncode, 0, r.stdout + r.stderr)
