# -*- coding: utf-8 -*-
"""scripts/checklist 的 fill.py（把結果填進表單）與 sheet_layout.py（補分頁與欄位）測試。

表單全部是編造的，不連網路。Book 是假的試算表：照程式列的步驟複製分頁與欄位、貼上批次、重算公式，再讀成擷取檔。
- Create、Columns、CopiedTabs：一站，表單缺少分頁或欄位時，從第一次執行 layout 做到 layout-check。
- Sites：好幾站共用一本表單；refuse_while_others_write 也在這裡。
- Results、Records、Status：填全檢表、test case、投注紀錄，列出哪些填了。投注紀錄的每一列是 AI 寫的（record()），程式不讀下注紀錄、不算金額。
- Supplements：全檢表補測的項目先列出來，測試人員說要的才加進 test case 分頁；好幾站時只在第一站的資料夾加一次。
- WholeWay：用命令列、真的結果做一次。
每一條會停下的規則都有必須擋下與應該通過的樣本；擋下時 fill/ 裡的檔案沒有變。
改成只提醒的（全檢表的測試時間跟這次不同、統計跟算出來的不同）與拿掉的（下注紀錄、公式的金額）各有一個「原本擋下、現在通過」的樣本。
"""

import os, sys
from decimal import Decimal  # 只有假的試算表（Book）算公式用；程式不算金額

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from checklist_samples import *  # noqa: E402,F403

FORM = "BOOKPROV0001"
VERDICTS = ("通過", "未通過", "無法測試", "無此功能")
STATS = ("已測試", *VERDICTS)
HEADS = ["測試時間", "測試帳號", "遊戲商", "遊戲名稱", "總投注額", "總輸贏", "進入時資產", "離開時資產", "資產正確性", "", ""]
FORMULAS = ["=正確性", "=輸贏", "=差異"]


def place(position):
    """C8 → (8, 3)。"""
    letters, row = re.fullmatch("([A-Z]+)([0-9]+)", position).groups()
    col = 0
    for letter in letters:
        col = col * 26 + ord(letter) - ord("A") + 1
    return int(row), col


def with_cells(rows, **cells):
    """rows 的複本，寫上 C8="通過" 這樣的格子。"""
    rows = [list(row) for row in rows]
    for position, value in cells.items():
        put(rows, *place(position), value)
    return rows


def put(rows, row, col, value):
    rows += [[] for _ in range(row - len(rows))]
    rows[row - 1] += [""] * (col - len(rows[row - 1]))
    rows[row - 1][col - 1] = value


def checklist(columns, site="示範站", date="12/28", formulas=None):
    """全檢表：columns 是每一欄的（遊戲商, 平台）；統計是公式，formulas 是前幾欄有（沒給就是全部）。第 6 列是事前確認，8～12 是項目，13～17 是統計。"""
    rows = checklist_rows(ITEMS, providers=columns, stats=STATS, site=site, date=date)
    for row, label in zip(rows[-5:], STATS):
        row[2:] = ["=" + label if n < (formulas or 99) else "" for n in range(len(columns))]
    return rows


def records(*rows, formulas=5):
    """投注紀錄：第 1 列是表頭，rows 是各筆的前 8 格，從第 2 列起共 formulas 列有公式。"""
    blank = [[""] * 8] * (formulas - len(rows))
    return [HEADS, *([*row, *FORMULAS] for row in (*rows, *blank))]


OLD = ["2026/12/16 11:16", "member99", "樣板商", "Q1", "10", "0", "100", "90"]
ROW = {"測試時間": "2026/12/29 14:01", "測試帳號": "member01", "遊戲商": "甲", "遊戲名稱": "G1", "總投注額": "30", "總輸贏": "15", "進入時資產": "1000", "離開時資產": "985"}


def record(key="G1", **over):
    """AI 寫的一列投注紀錄：沒有指定的照 ROW，遊戲名稱跟 key 相同。"""
    return {"key": key, **ROW, "遊戲名稱": key, **over}


def rows_file(tc, *rows):
    """records --file 的檔案，回傳路徑。"""
    path = os.path.join(temp_dir(tc), "records.json")
    write_json(path, {"rows": list(rows)})
    return path
CASE_TEMPLATE = with_cells(cases_rows(CASES, sites=("丙站", "丁站")), G2="PASS", H2="FAIL", I2="圖片不見", G3="PASS", H3="無此功能", I3="不同遊戲數量不同", G4="無此報表")
TEMPLATES = {
    ("BOOKTMPL0001", "21"): ("電子遊戲", checklist([("", "")], site="", date="")),
    ("BOOKTMPL0001", "24"): ("投注記錄", records(OLD)),
    ("BOOKCASE0001", "42"): ("甲乙丙案例", CASE_TEMPLATE),
    ("BOOKBUGS0001", "7"): ("Buglist", [["", "", "說明列"], ["編號", "站點", "問題說明"], ["1", "丙站", "公版的 Bug"]]),
}


class Book:
    """假的試算表。tabs 是 {gid: [名稱, 各列]}；= 開頭的格子是公式，讀的時候才算。hidden 是 {gid: 隱藏的列}。"""

    def __init__(self, tabs):
        self.tabs, self.hidden = {gid: [name, with_cells(rows)] for gid, (name, rows) in tabs.items()}, {}

    def gid(self, name):
        return next(gid for gid, (each, _) in self.tabs.items() if each == name)

    def get(self, name, position):
        """一格的文字；沒有這一格是空白。"""
        row, col = place(position)
        rows = self.shown(self.gid(name))
        return rows[row - 1][col - 1] if row <= len(rows) and col <= len(rows[row - 1]) else ""

    def set(self, name, **cells):
        tab = self.tabs[self.gid(name)]
        tab[1] = with_cells(tab[1], **cells)

    def shown(self, gid):
        rows = self.tabs[gid][1]
        return [[self.value(rows, row, col) if text.startswith("=") else text for col, text in enumerate(row)] for row in rows]

    @staticmethod
    def value(rows, row, col):
        """公式算出來的文字：統計是同一欄的個數，投注紀錄照公版的公式。"""
        label = row[col][1:]
        if label in STATS:
            values = [each[col] for each in rows[7:12] if col < len(each)]
            return str(values.count(label) if label in VERDICTS else sum(value in VERDICTS for value in values))
        stake, payout, before, after = (Decimal(text.replace(",", "") or 0) for text in row[4:8])
        found = {"輸贏": payout - stake, "差異": after - before}
        return f"{found[label]:,f}" if label in found else "派彩正確" if found["輸贏"] == found["差異"] else "派彩錯誤"

    def do(self, step, rename=True):
        """照步驟做一次。"""
        if step["step"] == "copy_tab":
            name, rows = TEMPLATES[(step["book_id"], step["gid"])]
            self.tabs[str(100 + len(self.tabs))] = [step["to"] if rename else f"「{name}」的副本", with_cells(rows)]
        elif step["step"] == "rename_tab":
            self.tabs[self.gid(step["tab"])][0] = step["to"]
        else:
            self.copy(step["tab"], step["copy"], step["paste"])

    def copy(self, name, source, target):
        """選 source 複製，貼在 target；target 比較大時重複貼滿。"""
        rows = self.tabs[self.gid(name)][1]
        (top, left), (bottom, right) = map(place, source.split(":"))
        spots = list(map(place, target.split(":")))
        cells = {(row, col): rows[row - 1][col - 1] if col <= len(rows[row - 1]) else "" for row in range(top, bottom + 1) for col in range(left, right + 1)}
        last = max(spots[-1][0], spots[0][0] + bottom - top)
        for row in range(spots[0][0], last + 1):
            for col in range(left, right + 1):
                put(rows, row, spots[0][1] + col - left, cells[(top + (row - spots[0][0]) % (bottom - top + 1), col)])


class Case(unittest.TestCase):
    """一本表單與一站的資料夾。時間每看一次就過一秒，先後才分得出來。"""

    def setUp(self):
        seconds = itertools.count(int(time.time()) - 900)
        for patch in (mock.patch("common.now_ts", lambda: time.strftime("%Y-%m-%d %H:%M:%S", time.localtime(next(seconds)))), mock.patch("plan_approve.approved", lambda session: [])):
            patch.start()
            self.addCleanup(patch.stop)

    def open(self, tabs=None, buglist=("Buglist", [["編號", "站點", "問題說明"], ["1", "示範站", "原有的 Bug"]]), **session_kw):
        """建立資料夾與計畫。tabs 是表單的分頁 {gid: (名稱, 內容)}，另外有 buglist 這一個；清單先照這些分頁讀好。"""
        self.book = Book({"14": buglist, **(tabs or {})})
        self.s, self.home = std_session(self, book=[{"name": name, "gid": gid} for gid, (name, _) in self.book.tabs.items()], **{"case_rows": CASE_TEMPLATE, **session_kw})
        mk_plan(self.s)
        self.read("template-now", book_id="BOOKTMPL0001", gid="21")  # 樣本的公版表頭有寫字，換成跟真的一樣是空白的
        for n, gid in enumerate(self.book.tabs):
            if gid != "14":
                self.read(f"plan-{n}", gid)
        self.day = load(self.s, "session.json")["created_at"][:10]
        return self.s

    def on_phone(self):
        """改成測手機版。"""
        rewrite(self.s, lambda info: info.update(platform="MOBILE"), "session.json")
        mk_plan(self.s, platform="MOBILE")

    def read(self, name, gid=None, book_id=FORM, session=None):
        """讀一個分頁（gid 是 None 就是分頁清單），存成擷取檔。"""
        raw = os.path.join(session or self.s, "lists", "raw")
        if book_id != FORM:
            put_capture(self, raw, name, Book({gid: TEMPLATES[(book_id, gid)]}).shown(gid), book_id=book_id, gid=gid)
        elif gid is None:
            put_index(self, raw, name, FORM, "表單", [{"name": title, "gid": each} for each, (title, _) in self.book.tabs.items()])
        else:
            rows, hidden = self.book.shown(gid), self.book.hidden.get(gid, ())
            nums = [n for n in range(1, len(rows) + 1) if n not in hidden]
            put_capture(self, raw, name, [rows[n - 1] for n in nums], nums, FORM, gid)
        return name

    def again(self, name, session=None):
        """用新的名稱重新讀取名稱是 name 的分頁。"""
        self.reads = getattr(self, "reads", 0) + 1
        return self.read(f"again-{self.reads}", self.book.gid(name), session=session)

    def fill(self, *args, session=None, stdin=None, code=0):
        """執行 fill.py，回傳最後一行。"""
        r = call("fill.py", args[0], "--session", session or self.s, *args[1:], stdin=stdin, home=self.home)
        self.assertEqual(r.returncode, code, r.stdout + r.stderr)
        self.printed = r.stdout
        return last_json(r)

    def stopped(self, why, *args, code=2, session=None, **kw):
        """必須停下，說明要有 why，而且 fill/ 裡的檔案沒有變；回傳各條說明。"""
        before = self.files(session)
        problems = self.fill(*args, code=code, session=session, **kw)["problems"]
        self.assertRegex("\n".join(problems), why)
        self.assertEqual(self.files(session), before)
        return problems

    def files(self, session=None):
        folder = os.path.join(session or self.s, "fill")
        return {name: read_text(os.path.join(folder, name)) for name in sorted(os.listdir(folder))} if os.path.isdir(folder) else {}

    def batch(self, n, session=None):
        return load(session or self.s, "fill", f"batch-{n}.json")

    def cells(self, n, key="cells", session=None):
        """一批要寫的格子：{C8: 要寫的}。"""
        import common

        return {common.a1(cell["row"], cell["col"]): cell["value"] for cell in self.batch(n, session)[key]}

    def paste(self, n, session=None):
        """把一批貼上、重新讀取、核對。"""
        batch = self.batch(n, session)
        for cell in batch["cells"]:
            rows = self.book.tabs[batch["gid"]][1]
            put(rows, cell["row"], cell["col"], cell["value"])
        self.check(n, session)

    def check(self, n, session=None):
        after = self.again(self.book.tabs[self.batch(n, session)["gid"]][0], session)
        r = call("sheet_batch.py", "check", "--session", session or self.s, "--batch", str(n), "--after", after)
        self.assertEqual(r.returncode, 0, r.stdout + r.stderr)

    def read_all(self, to_read, session=None):
        for each in to_read:
            gid = each["gid"] or (None if each["tab"] == "分頁清單" else self.book.gid(each["tab"]))
            self.read(each["name"], gid, each["book_id"], session)

    def follow(self, out, session=None, **how):
        """照 layout 的輸出做：步驟、重新讀取、貼上批次。"""
        for step in out["steps"]:
            self.book.do(step, **how)
        self.read_all(out["to_read"], session)
        for n in out["batches"]:
            self.paste(n, session)

    def lay_out(self, session=None):
        """一直執行 layout 到做完，再核對；回傳每一次的輸出。"""
        found = []
        while not found or not found[-1]["done"]:
            self.assertLess(len(found), 9, found)
            found.append(self.fill("layout", session=session))
            self.follow(found[-1], session)
        self.fill("layout-check", session=session)
        return found


def whole_form(columns=(("甲", "PC"), ("甲", "MOBILE")), sites=("丙站", "示範站"), rows=(), **checklist_kw):
    """什麼分頁都有的表單。全檢表的測試時間是空白，等著補上這次的。"""
    return {"31": ("電子", checklist(list(columns), **{"date": "", **checklist_kw})), "32": ("測試案例-甲", cases_rows(CASES, sites=sites)), "33": ("投注紀錄", records(*rows))}


class Create(Case):
    """表單只有 Buglist：其他分頁都從公版複製。"""

    def steps(self, out):
        return [step["step"] for step in out["steps"]]

    def test_from_a_nearly_empty_form_to_ready_to_fill(self):
        self.open()
        found = self.lay_out()
        self.assertEqual([self.steps(out) for out in found], [["copy_tab", "add_column", "copy_tab", "copy_tab"], [], []])
        self.assertEqual([out["batches"] for out in found], [[], [1, 2, 3], []])
        # 清掉公版的紀錄以後，那一列的公式會跟著變：程式不算金額，這三格不比，但是要說出來
        self.assertEqual(self.cells(3, "recomputed"), {"I2": None, "J2": None, "K2": None})
        self.assertEqual([out["notes"] for out in found], [[], [], ["「投注紀錄」的公式格 I2、J2、K2：會跟著重算，沒有比對顯示的內容"]])
        want = Book({"1": ("全檢表", checklist([("甲", "PC"), ("甲", "MOBILE")], date=self.day.replace("-", "/"))), "2": ("紀錄", records())})
        self.assertEqual(self.book.shown(self.book.gid("電子遊戲")), want.shown("1"))
        self.assertEqual(self.book.shown(self.book.gid("投注紀錄")), want.shown("2"))
        cases = [[text.replace("樣板商", "甲") for text in row] for row in cases_rows(CASES, sites=("示範站", "丁站"))]
        self.assertEqual(self.book.shown(self.book.gid("測試案例-甲")), with_cells(cases, I3="不同遊戲數量不同"))  # 未通過那一列的備註清掉，其他的留著
        self.assertEqual(self.book.get("Buglist", "C2"), "原有的 Bug")
        self.assertEqual([self.fill("layout")[key] for key in ("done", "steps", "batches")], [True, [], []])
        self.assertEqual(load(self.s, "fill", "layout.json")["tabs"]["buglist"], {"name": "Buglist", "gid": "14"})

    def test_tabs_are_put_in_before_the_start_is_recorded_but_results_are_not(self):
        """把分頁放進表單不等計畫（讀完清單就做）；填結果還是要先記下開始。"""
        self.open()
        with mock.patch("plan_approve.approved", lambda session: ["not_approved"]):
            self.assertTrue(self.lay_out()[-1]["done"])
            self.assertEqual(self.fill("results", "--provider", "甲", code=2)["problems"], ["not_approved"])

    def test_a_batch_that_was_dropped_is_made_again(self):
        """做好的批次說不寫了（例如要寫的文字後來改了）：再執行 layout，同樣的格子做成新的一批，不能說成表單跟應該的樣子不同。"""
        self.open()
        self.follow(self.fill("layout"))
        out = self.fill("layout")
        self.assertEqual(out["batches"], [1, 2, 3])
        tab = self.book.tabs[self.batch(2)["gid"]][0]
        r = call("sheet_batch.py", "drop", "--session", self.s, "--batch", "2", "--after", self.again(tab))
        self.assertEqual(r.returncode, 0, r.stdout + r.stderr)
        again = self.fill("layout")
        self.assertEqual(sorted(again["batches"]), [1, 3, 4])
        self.assertEqual(self.cells(4), self.cells(2))
        for n in (1, 3, 4):
            self.paste(n)
        self.assertTrue(self.fill("layout")["done"])
        self.fill("layout-check")

    def test_steps_are_not_listed_again_before_the_form_is_read_again(self):
        self.open()
        first = self.fill("layout")
        again = self.fill("layout")
        self.assertEqual((again["steps"], [each["name"] for each in again["to_read"]]), ([], ["index-book-2"]))
        self.assertIn("上次列的步驟", self.printed)
        self.assertIn(first["steps"][0]["text"], self.printed)
        self.read("index-book-2")  # 讀了，但是還沒有複製：照樣要做
        self.assertEqual(self.steps(self.fill("layout")), ["copy_tab", "add_column", "copy_tab", "copy_tab"])

    def test_a_copy_that_is_not_renamed_yet_only_needs_the_name(self):
        self.open()
        for step in self.fill("layout")["steps"]:
            if step["step"] == "copy_tab":
                self.book.do(step, rename=False)
        self.read("index-book-2")
        out = self.fill("layout")
        self.assertEqual([(step["step"], step["tab"], step["to"]) for step in out["steps"]],
                         [("rename_tab", "「電子遊戲」的副本", "電子遊戲"), ("rename_tab", "「甲乙丙案例」的副本", "測試案例-甲"), ("rename_tab", "「投注記錄」的副本", "投注紀錄")])
        self.follow(out)
        self.lay_out()
        self.assertEqual(len(self.book.tabs), 4)

    def test_each_copy_gets_the_right_name(self):
        """先只複製 Buglist：它的副本不能改名成 test case。"""
        self.open(buglist=("工作表1", [["別的內容"]]))
        steps = self.fill("layout")["steps"]
        self.assertEqual([step["to"] for step in steps if step["step"] == "copy_tab"], ["電子遊戲", "測試案例-甲", "投注紀錄", "Buglist"])
        self.book.do(steps[-1], rename=False)
        self.read("index-now")
        out = self.fill("layout")
        self.assertEqual([(step["tab"], step["to"]) for step in out["steps"] if step["step"] == "rename_tab"], [("「Buglist」的副本", "Buglist")])

    def test_a_tab_the_tester_had_before_is_not_taken_for_a_copy(self):
        self.open({"51": ("舊的副本", [["內容"]])})
        self.assertNotIn("rename_tab", self.steps(self.fill("layout")))

    def test_the_buglist_of_the_template_comes_without_its_records(self):
        self.open(buglist=("工作表1", [["別的內容"]]))
        self.lay_out()
        self.assertEqual(self.book.shown(self.book.gid("Buglist")), [["", "", "說明列"], ["編號", "站點", "問題說明"], ["", "", ""]])

    def test_old_captures_are_read_again_first(self):
        self.open()
        rewrite(self.s, lambda index: index.update(captured_at="2026-01-01 00:00:00"), "lists", "raw", "index-book.json")
        out = self.fill("layout")
        self.assertEqual((out["steps"], [each["name"] for each in out["to_read"]], self.files()), ([], ["index-book-2"], {}))
        self.follow(out)
        self.assertEqual(len(self.fill("layout")["steps"]), 4)


class CopiedTabs(Case):
    """剛從公版複製進來的分頁：內容要跟公版相同，別人寫的不清。"""

    def copied(self, **how):
        self.open(**how)
        self.follow(self.fill("layout"))

    def test_a_cell_that_differs_from_the_template(self):
        self.copied()
        self.book.set("測試案例-甲", E4="別的內容")
        self.again("測試案例-甲")
        problems = self.stopped("E4：應該是「每款遊戲下一注」，現在是「別的內容」", "layout", code=1)
        self.assertEqual(len(problems), 1)
        self.book.set("測試案例-甲", E4="每款遊戲下一注")
        self.again("測試案例-甲")
        self.assertEqual(self.fill("layout")["batches"], [1, 2, 3])

    def test_what_the_tester_explained_is_accepted_and_recorded(self):
        self.copied()
        self.book.set("測試案例-甲", E4="別的內容")
        self.again("測試案例-甲")
        self.assertEqual(self.fill("layout", "--accept", stdin="我改的\n")["batches"], [1, 2, 3])
        accepted, = load(self.s, "fill", "layout.json")["accepted"]
        self.assertEqual((accepted["quote"], len(accepted["differences"])), ("我改的", 1))
        for n in (1, 2, 3):
            self.paste(n)
        self.assertEqual(self.lay_out()[-1]["done"], True)
        self.assertEqual(self.book.get("測試案例-甲", "E4"), "別的內容")

    def test_a_result_somebody_typed_is_not_cleared(self):
        self.copied()
        self.book.set("測試案例-甲", G3="FAIL")  # 公版是 PASS
        self.again("測試案例-甲")
        self.stopped("G3：應該是「PASS」，現在是「FAIL」", "layout", code=1)
        self.fill("layout", "--accept", stdin="剛寫的\n")
        self.assertNotIn("G3", self.cells(2))
        self.assertIn("G2", self.cells(2))

    def test_hidden_rows_may_still_hold_the_content_of_the_template(self):
        self.copied()
        self.book.hidden[self.book.gid("測試案例-甲")] = (3,)
        self.again("測試案例-甲")
        self.stopped("第 3 列是隱藏的", "layout")
        self.book.hidden.clear()
        self.again("測試案例-甲")
        self.assertEqual(self.fill("layout")["batches"], [1, 2, 3])

    def test_both_sides_are_read_the_same_way(self):
        self.copied()
        gid = self.book.gid("測試案例-甲")
        put_csv(self, os.path.join(self.s, "lists", "raw"), "by-hand", self.book.shown(gid), gid=gid)
        self.stopped("要用同一種方式重新讀取", "layout")
        self.again("測試案例-甲")
        self.assertEqual(self.fill("layout")["batches"], [1, 2, 3])

    def test_a_copy_of_the_wrong_tab_has_no_buglist_heads(self):
        import sheet_layout

        self.open()
        layout = sheet_layout.Layout(sheet_layout.Form(self.s))
        tab = next(tab for tab in layout.tabs if tab.key == "buglist")
        capture = lambda rows: {"nums": list(range(1, len(rows) + 1)), "rows": rows, "hidden_rows": []}
        rows = TEMPLATES[("BOOKBUGS0001", "7")][1]
        grid, _, _ = layout.fit_buglist(tab, capture(rows), capture(rows))
        self.assertEqual({(cell["row"], cell["value"]) for cell in grid.cells()}, {(3, "")})
        with self.assertRaisesRegex(sheet_layout.Refused, "找不到表頭"):
            layout.fit_buglist(tab, capture(rows[2:]), capture(rows[2:]))

    def test_other_spellings_of_the_template_name_are_shown_to_the_tester(self):
        self.copied()
        self.assertEqual(self.fill("layout")["notes"], [])
        rewrite(self.s, lambda found: found["cases"]["sources"]["甲"].update(near_misses=[{"text": "樣-板-商"}, {"text": "樣-板-商"}]), "lists", "test-list.json")
        for n in (1, 2, 3):
            self.paste(n)
        self.assertIn("樣-板-商", self.fill("layout")["notes"][0])

    def test_rows_that_were_hidden_in_the_template(self):
        """讀公版的時候看不到的列，不能說是多出來的，也不能當成比對過。"""
        self.copied()
        raw, template = os.path.join(self.s, "lists", "raw"), TEMPLATES[("BOOKCASE0001", "42")][1]
        put_capture(self, raw, "template-hidden", [template[0], template[1], template[3]], [1, 2, 4], "BOOKCASE0001", "42")
        out = self.fill("layout")
        self.assertRegex(out["notes"][0], "「測試案例-甲」第 3 列.*沒有比對")
        self.assertEqual({cell: value for cell, value in self.cells(2).items() if cell.endswith("3")}, {"G3": "", "H3": "", "E3": "看 甲 底下每款遊戲"})

    def test_many_differences_are_cut_short_in_the_open(self):
        self.copied()
        self.book.set("測試案例-甲", **{f"{col}4": "別的字" for col in "BCDEFGH"})
        self.again("測試案例-甲")
        with mock.patch("sheet_batch.MOST_LISTED", 5):
            self.assertEqual(len(self.stopped("「測試案例-甲」還有 2 格不同，沒有列出", "layout", code=1)), 6)

    def test_something_changed_after_the_batches(self):
        self.copied()
        for n in self.fill("layout")["batches"]:
            self.paste(n)
        self.book.set("電子遊戲", B9="改過的說明")
        self.again("電子遊戲")
        self.stopped("B9：應該是「名稱跟這間廠商相同」，現在是「改過的說明」", "layout-check", code=1)
        self.stopped("還沒有補好", "records", "--file", rows_file(self, record()))
        self.assertIn("checklist-電子", self.fill("layout-check", "--accept", stdin="我改的\n")["tabs"])

    def test_the_check_waits_for_everything(self):
        self.open()
        self.stopped("還沒有補完", "layout-check")
        self.follow(self.fill("layout"))
        self.stopped("還沒有補完", "layout-check")  # 有要寫的格子
        self.assertEqual([self.fill("layout")["batches"] for _ in range(2)], [[1, 2, 3]] * 2)  # 還沒核對以前不會再做一次
        self.stopped("還沒有補完", "layout-check")
        for n in (1, 2, 3):
            self.paste(n)
        self.fill("layout-check")


class Columns(Case):
    """表單原有的分頁：只新增這一站的欄位。"""

    def test_a_pair_of_columns_and_a_site_column_are_added(self):
        self.open(whole_form([("乙", "PC"), ("乙", "MOBILE")], sites=("丙站",), date="12/20"), columns=["乙"], case_rows=cases_rows(CASES, sites=("丙站",)))
        self.book.set("電子", C8="通過", C9="未通過")
        self.book.set("測試案例-甲", G2="PASS", H2="備註的字")
        self.again("電子"), self.again("測試案例-甲")
        found = self.lay_out()
        self.assertEqual([(step["copy"], step["paste"], step["for"]) for step in found[0]["steps"]], [("C1:D17", "E1", ["甲 PC", "甲 MOBILE"]), ("G1:G4", "I1", ["示範站"])])
        rows = self.book.shown("31")
        month_day = self.day[5:].replace("-", "/")  # 分頁裡的時間只寫月日，就照它
        self.assertEqual([row[4:] for row in rows[:4]], [["示範站"] * 2, [month_day] * 2, ["甲"] * 2, ["PC", "MOBILE"]])
        self.assertEqual({text for row in rows[4:12] for text in row[4:]}, {""})
        self.assertEqual([row[2] for row in rows[7:9]], ["通過", "未通過"])
        self.assertEqual([row[2:] for row in rows[12:15]], [["2", "0", "0", "0"], ["1", "0", "0", "0"], ["1", "0", "0", "0"]])
        self.assertEqual([row[6:] for row in self.book.shown("32")], [["丙站", "備註", "示範站"], ["PASS", "備註的字", ""], ["", "", ""], ["", "", ""]])

    def test_a_form_that_has_everything_only_gets_the_blank_head(self):
        self.open(whole_form(site=""))
        found = self.lay_out()
        self.assertEqual([(out["steps"], out["batches"]) for out in found], [([], [1]), ([], [])])
        day = self.day.replace("-", "/")
        self.assertEqual(self.cells(1), {"C1": "示範站", "C2": day})

    def test_what_was_pasted_is_not_the_column_to_copy(self):
        self.open(whole_form([("乙", "PC"), ("乙", "MOBILE")], date="12/20"), columns=["乙"])
        self.book.set("電子", C8="通過")
        self.again("電子")
        out = self.fill("layout")
        self.follow(out)
        self.book.set("電子", E8="未通過")
        self.again("電子")
        self.stopped("E8 是「未通過」，跟複製來源 C8 的「通過」不同", "layout")
        self.book.set("電子", E8="通過")
        self.again("電子")
        self.lay_out()

    def test_the_pasted_column_may_already_be_cleared_by_hand(self):
        self.open(whole_form([("乙", "PC"), ("乙", "MOBILE")], date="12/20"), columns=["乙"])
        self.book.set("電子", C8="通過", D8="通過")
        self.again("電子")
        self.follow(self.fill("layout"))
        self.book.set("電子", E8="", F8="", F1="")
        self.again("電子")
        self.lay_out()
        self.assertEqual([row[4:] for row in self.book.shown("31")[2:4]], [["甲"] * 2, ["PC", "MOBILE"]])

    def test_a_part_of_the_column_is_not_enough(self):
        """只貼到一半，統計的公式就不會有。"""
        self.open(whole_form([("乙", "PC"), ("乙", "MOBILE")], date="12/20"), columns=["乙"])
        out = self.fill("layout")
        self.book.copy("電子", "C1:D12", "E1")
        self.again("電子")
        self.stopped("E13 是空白，跟複製來源 C13 的「0」不同", "layout")
        self.book.do(out["steps"][0])
        self.again("電子")
        self.lay_out()

    def test_a_neighbour_tested_on_the_same_day(self):
        """複製來源的時間、站點跟這次的相同：複製過來就是對的，不用再寫，也不能當成多出來的。"""
        self.open(whole_form([("乙", "PC"), ("乙", "MOBILE")]), columns=["乙"])
        day = self.day.replace("-", "/")
        self.book.set("電子", C2=day, D2=day, C8="通過")
        self.again("電子")
        self.lay_out()
        self.assertEqual([row[4:] for row in self.book.shown("31")[:4]], [["示範站"] * 2, [day] * 2, ["甲"] * 2, ["PC", "MOBILE"]])
        self.assertEqual(self.book.get("電子", "E8"), "")

    def test_steps_that_were_not_done_are_listed_again(self):
        self.open(whole_form([("乙", "PC"), ("乙", "MOBILE")], date="12/20"), columns=["乙"])
        steps = self.fill("layout")["steps"]
        self.again("電子")
        self.assertEqual(self.fill("layout")["steps"], steps)

    def test_a_cell_of_somebody_else_changed_while_adding(self):
        self.open(whole_form([("乙", "PC"), ("乙", "MOBILE")], date="12/20"), columns=["乙"])
        self.follow(self.fill("layout"))
        self.book.set("電子", D9="通過")
        self.again("電子")
        self.stopped("D9：應該是空白，現在是「通過」", "layout", code=1)
        self.assertEqual(self.fill("layout", "--accept", stdin="乙的測試員寫的\n")["batches"], [1])

    def test_the_date_of_another_day(self):
        """原本停下請測試人員改時間：現在照用那一欄，只提醒，時間不替他改。下面有別人寫的結果的是以前測的，不能用。"""
        self.open(whole_form(date="12/01"))
        out = self.fill("layout")
        note, = out["notes"]
        self.assertRegex(note, "^「電子」C2 的測試時間是「12/01」，跟這次開始的日期 " + self.day.replace("-", "/") + " 不同：這次的結果寫在這一欄；時間不對的話，請測試人員改$")
        self.assertEqual((out["done"], out["steps"], out["batches"], self.files()), (True, [], [], {}))
        self.assertIn("提醒：" + note, self.printed)
        self.book.set("電子", C8="通過")  # 有結果的是以前測的，不能用
        self.again("電子")
        out = self.fill("layout")
        self.assertEqual(([step["for"] for step in out["steps"]], out["notes"]), ([["甲 PC", "甲 MOBILE"]], []))

    def test_the_date_of_another_day_is_said_at_the_check_too(self):
        self.open(whole_form(date="12/01"))
        self.fill("layout")
        note, = self.fill("layout-check")["notes"]
        self.assertIn("C2 的測試時間是「12/01」", note)
        self.assertEqual(self.book.get("電子", "C2"), "12/01")

    def test_a_blank_column_of_another_day_is_not_used_when_there_is_one_for_today(self):
        self.open(whole_form([("甲", "PC"), ("甲", "MOBILE"), ("甲", "PC")], date="12/01"))
        self.book.set("電子", E2="")
        self.again("電子")
        out = self.fill("layout")
        note, = out["notes"]
        self.assertRegex(note, "C2 的測試時間是「12/01」.*不同：這次寫在 E 欄，沒有用這一欄$")
        self.assertEqual((out["steps"], self.cells(1)), ([], {"E2": self.day[5:].replace("-", "/")}))

    def test_a_head_this_site_filled_does_not_make_the_results_below_its_own(self):
        """時間不同的欄，這一站只補過表頭的站名，下面的結果是別人後來寫的：是以前測的，另外新增一欄。"""
        self.open(whole_form(date="12/01", site=""))
        self.lay_out()
        self.assertEqual(self.cells(1), {"C1": "示範站"})
        self.book.set("電子", C8="通過")
        self.again("電子")
        out = self.fill("layout")
        self.assertEqual(([step["for"] for step in out["steps"]], out["notes"]), ([["甲 PC", "甲 MOBILE"]], []))

    def test_two_blank_columns_of_another_day(self):
        """兩欄都可以用，看不出要寫在哪一欄：照舊停下。"""
        self.open(whole_form([("甲", "PC"), ("甲", "PC")], date="12/01"))
        self.stopped("C、D 欄都是 示範站 甲 PC，看不出要寫在哪一欄", "layout")

    def test_todays_date_in_either_form(self):
        self.open(whole_form())
        for text in (self.day[5:].replace("-", "/"), self.day.replace("-", "/")):
            with self.subTest(text):
                self.book.set("電子", C2=text, D2=text)
                self.again("電子")
                self.assertEqual(self.fill("layout")["done"], True)

    def test_two_columns_of_the_same_site_and_provider(self):
        self.open(whole_form([("甲", "PC"), ("甲", "PC")]))
        self.stopped("C、D 欄都是 示範站 甲 PC", "layout")
        self.open(whole_form(sites=("示範站", "示範站")))
        self.stopped("有 2 欄的表頭都是「示範站」", "layout")

    def test_the_column_of_another_site_is_not_used(self):
        self.open(whole_form(site="丙站"))
        self.assertEqual([step["for"] for step in self.fill("layout")["steps"]], [["甲 PC", "甲 MOBILE"]])

    def test_only_the_missing_platform(self):
        self.open(whole_form([("甲", "MOBILE"), ("乙", "PC")], date="12/20"), columns=["乙"])
        self.book.set("電子", C2="")
        self.again("電子")
        self.assertEqual([(step["for"], step["copy"]) for step in self.fill("layout")["steps"]], [(["甲 PC"], "D1:D17")])

    def test_the_mobile_version_only_needs_its_own_column(self):
        self.open(whole_form([("甲", "PC"), ("乙", "PC"), ("乙", "MOBILE")], date="12/20"), columns=["乙"])
        self.on_phone()
        self.assertEqual([(step["for"], step["copy"]) for step in self.fill("layout")["steps"]], [(["甲 MOBILE"], "E1:E17")])

    def test_the_mobile_column_made_on_another_day_is_used_until_somebody_writes_in_it(self):
        """電腦版先測，欄位是那一天加的；手機版隔天測，照用那一欄。下面有別人寫的結果，就是以前測的。"""
        self.open(whole_form(date="12/01"))
        self.on_phone()
        out = self.fill("layout")
        note, = out["notes"]
        self.assertRegex(note, "D2 的測試時間是「12/01」.*不同：這次的結果寫在這一欄")
        self.assertEqual(out["steps"], [])
        self.book.set("電子", D8="通過")
        self.again("電子")
        self.assertEqual([step["for"] for step in self.fill("layout")["steps"]], [["甲 MOBILE"]])

    def test_a_capture_that_is_old_is_read_again(self):
        self.open(whole_form([("乙", "PC"), ("乙", "MOBILE")], date="12/20"), columns=["乙"])
        with mock.patch("sheet_batch.minutes_since", lambda ts: 30):
            out = self.fill("layout")
        self.assertEqual((out["steps"], [each["name"] for each in out["to_read"]], self.files()), ([], ["checklist-電子-2"], {}))
        with mock.patch("sheet_batch.minutes_since", lambda ts: 29):
            self.assertEqual(len(self.fill("layout")["steps"]), 1)

    def test_a_tab_whose_heads_cannot_be_read(self):
        self.open(whole_form())
        self.book.set("電子", B3="別的字")
        self.again("電子")
        self.stopped("「電子」分頁：", "layout")

    def test_a_capture_that_was_edited(self):
        self.open(whole_form(site=""))
        rewrite(self.s, lambda capture: capture["rows"][0].append("改過"), "lists", "raw", "plan-1.json")
        self.stopped("plan-1", "layout")
        self.again("電子")
        os.remove(os.path.join(self.s, "lists", "raw", "plan-1.json"))
        self.assertEqual(self.fill("layout")["batches"], [1])

    def test_no_column_to_copy_from(self):
        self.open(whole_form([("乙", "")], formulas=0), columns=["乙"])
        self.stopped("沒有可以照著複製的結果欄", "layout")

    def test_columns_of_the_case_tab_moved(self):
        self.open(whole_form())
        self.book.set("測試案例-甲", E1="預期結果", F1="測試內容")
        self.again("測試案例-甲")
        self.stopped("測試內容、預期結果 不在原本那一欄", "layout")

    def test_a_tab_of_the_form_was_renamed_or_deleted(self):
        self.open({**whole_form(), "61": ("別人的分頁", [["內容"]])})
        self.book.tabs["61"][0] = "改了名稱"
        self.read("index-now")
        self.stopped("「別人的分頁」分頁，現在叫「改了名稱」", "layout", code=1)
        self.fill("layout", "--accept", stdin="我改的\n")
        del self.book.tabs["61"]
        self.read("index-now-2")
        self.stopped("「改了名稱」分頁，現在不見了", "layout", code=1)
        del self.book.tabs["33"]
        self.read("index-now-3")
        self.stopped("原有的分頁找不到了：投注紀錄", "layout")


class Sites(Case):
    """好幾站共用一本表單，一次只有一站寫。"""

    def add_site(self, label, only=None, plan=True):
        """再加一站：複製第一站現在的資料夾，放在同一層。"""
        other = os.path.join(os.path.dirname(self.s), "other-" + label).replace(os.sep, "/")
        shutil.copytree(self.s, other)
        rewrite(other, lambda config: config["site"].update(label=label), "config.json")
        mine = load(self.s, "session.json").get("run", {"sessions": [{"site": "示範站", "folder": os.path.basename(self.s), "browser": "playwright"}]})
        self.run_of = {"id": "20261229-1500", "order": "together", "sessions": [*mine["sessions"], {"site": label, "folder": os.path.basename(other), "browser": "playwright-2"}]}
        for each in self.run_of["sessions"]:
            rewrite(os.path.join(os.path.dirname(self.s), each["folder"]), lambda info: info.update(run=self.run_of), "session.json")
        rewrite(other, lambda data: data.update(only=only), "plan.json")
        if not plan:
            os.remove(os.path.join(other, "plan.json"))
        return other

    def test_each_site_gets_its_own_columns(self):
        self.open()
        second, third = self.add_site("乙站"), self.add_site("戊站")
        self.lay_out()
        self.assertEqual(self.book.shown(self.book.gid("測試案例-甲"))[0][6:], ["示範站", "乙站", "備註"])  # 公版只有兩個站點欄
        mine = self.book.shown(self.book.gid("電子遊戲"))
        found = self.lay_out(second)
        self.assertEqual([[step["step"] for step in out["steps"]] for out in found], [[], [], ["add_column"], [], []])  # 先讀分頁清單，再讀分頁
        now = self.book.shown(self.book.gid("電子遊戲"))
        self.assertEqual([row[:4] for row in now], mine)
        self.assertEqual(now[0][2:], ["示範站", "示範站", "乙站", "乙站"])
        self.lay_out(third)
        self.assertEqual(self.book.shown(self.book.gid("測試案例-甲"))[0][6:], ["示範站", "乙站", "備註", "戊站"])
        self.assertEqual(len(self.book.tabs), 4)

    def test_one_site_at_a_time_adds_columns(self):
        self.open()
        second = self.add_site("乙站")
        self.follow(self.fill("layout"))
        self.stopped("示範站 的分頁與欄位還沒有補完", "layout", session=second)
        self.lay_out()
        self.lay_out(second)

    def test_a_site_without_a_plan_does_not_hold_the_others(self):
        self.open()
        self.add_site("乙站", plan=False)
        self.lay_out()
        self.assertEqual(self.book.shown(self.book.gid("測試案例-甲"))[0][6:8], ["示範站", "乙站"])

    def shared(self, gid="31", session=None):
        """第一站剛讀的 gid 分頁，可不可以寫。"""
        import fill

        self.reads = getattr(self, "reads", 0) + 1
        fill.refuse_while_others_write(self.s, gid, self.read(f"again-{self.reads}", gid))

    def test_another_site_has_not_checked_its_batch(self):
        import fill, sheet_batch

        self.open(whole_form())
        second = self.add_site("乙站")
        self.shared()
        sheet_batch.new(second, "結果", "31", "電子", self.again("電子", second), [{"row": 6, "col": 4, "value": "是", "about": "說明"}])
        with self.assertRaisesRegex(fill.Refused, "乙站 在同一個分頁的第 1 批還沒有核對") as caught:
            self.shared()
        self.assertIn(second, caught.exception.args[0])
        self.shared("32")  # 別的分頁不受影響
        before = self.again("電子")
        self.paste(1, second)
        with self.assertRaisesRegex(fill.Refused, "是 乙站 寫完以前讀的"):
            fill.refuse_while_others_write(self.s, "31", before)
        self.shared()

    def test_another_site_is_adding_columns_to_the_tab(self):
        import fill

        self.open(whole_form(site="丙站"))
        second = self.add_site("乙站")
        self.follow(self.fill("layout", session=second), second)
        with self.assertRaisesRegex(fill.Refused, "乙站 還在補同一個分頁"):
            self.shared()
        self.shared("33")
        self.lay_out(second)
        self.shared()

    def test_what_another_site_is_writing_is_not_called_wrong(self):
        """別站貼到一半，看到的不同不是貼錯：說是哪一站在寫。"""
        import sheet_batch

        self.open(whole_form([("乙", "PC"), ("乙", "MOBILE")], date="12/20"), columns=["乙"])
        second = self.add_site("乙站")
        self.follow(self.fill("layout"))
        sheet_batch.new(second, "結果", "31", "電子", self.again("電子", second), [{"row": 6, "col": 4, "value": "是", "about": "說明"}])
        self.book.set("電子", D6="是")
        self.again("電子")
        self.stopped("乙站 在同一個分頁的第 1 批還沒有核對", "layout")

    def test_all_batches_or_none(self):
        import fill

        self.open(whole_form())
        good = {"purpose": "結果", "gid": "31", "tab": "電子", "before": self.again("電子"), "cells": [{"row": 6, "col": 4, "value": "是", "about": "說明"}], "recomputed": []}
        bad = {**good, "gid": "32", "tab": "測試案例-甲", "before": self.again("測試案例-甲"), "cells": [{"row": 2, "col": 7, "value": "多  空白", "about": "說明"}]}
        with self.assertRaisesRegex(fill.Refused, "G2（說明）"):
            fill.make(self.s, [good, bad])
        self.assertEqual(self.files(), {})
        self.assertEqual(fill.make(self.s, [good]), [1])

    def test_a_batch_is_not_made_while_another_site_writes(self):
        """results、records、layout 都用同一個檢查。"""
        import sheet_batch

        self.open(whole_form(site=""))
        second = self.add_site("乙站")
        sheet_batch.new(second, "結果", "31", "電子", self.again("電子", second), [{"row": 6, "col": 4, "value": "是", "about": "說明"}])
        self.again("電子")
        self.stopped("乙站 在同一個分頁的第 1 批還沒有核對", "layout")
        self.paste(1, second)
        self.again("電子")
        self.assertEqual(self.fill("layout")["batches"], [1])


class Filling(Case):
    """分頁與欄位都已經補好的表單；各項的結果用 have() 指定。"""

    ALL = {"是否有大廳#1": ("answered", None, "是"), "廠商入口圖#1": "pass", "廠商名稱#1": "fail", "遊戲入口圖#1": "no_feature", "金額顯示#1": "cannot_test"}

    def setUp(self):
        super().setUp()
        patch = mock.patch("status.build", lambda session: self.built)
        patch.start()
        self.addCleanup(patch.stop)

    def ready(self, tabs=None, **session_kw):
        self.open(tabs or whole_form(), **session_kw)
        self.laid_out()
        self.have()

    def laid_out(self, session=None, **over):
        import sheet_layout

        tabs = {key: {"name": self.book.tabs[gid][0], "gid": gid} for key, gid in {"checklist-電子": "31", "cases-甲": "32", "bets": "33"}.items()}
        os.makedirs(os.path.join(session or self.s, "fill"), exist_ok=True)
        write_json(os.path.join(session or self.s, "fill", "layout.json"), {**sheet_layout.NEW_STATE, "at": "2026-12-29 10:00:00", "checked_at": "2026-12-29 10:05:00", "tabs": tabs, **over})

    def have(self, found=None):
        """每一項的結果 {識別碼的結尾: 狀態，或（狀態, 原因, 答案）}；沒寫的都還沒測。"""
        states, sections = {}, {"checklist": "item", "cases": "case", "prechecks": "precheck"}
        import build_snapshot

        index = build_snapshot.index_items(snap(self.s))
        for item_id in index:
            given = next((state for end, state in (found or {}).items() if item_id.endswith(end)), "not_tested")
            state, reason, answer = given if isinstance(given, tuple) else (given, "no_valid_row" if given == "not_tested" else None, None)
            states[item_id] = {"state": state, "reason": reason, "answer": answer}
        self.built = {"providers": {"甲": {name: {i: state for i, state in states.items() if index[i]["section"] == section} for name, section in sections.items()}}}

    def results(self, **kw):
        """重新讀取兩個分頁，執行 results，回傳（全檢表, test case）兩個分頁的。"""
        self.again("電子"), self.again("測試案例-甲")
        self.out = self.fill("results", "--provider", "甲", **kw)
        return self.out["tabs"]

    def labels(self, about, how):
        return [each["label"].split("／")[-1].split("：")[0] for each in about[how]]


class TypeInTheName(Filling):
    """遊戲商名稱最後是類型（甲電子），公版寫的是「樣板商電子」。"""

    NAME = "甲電子"

    def test_the_type_word_is_written_once_and_moved_rows_are_still_found(self):
        cases = [("遊戲入口", "遊戲商入口", "電腦版", "看樣板商電子的入口", "有 樣板商 入口"), *CASES[1:]]
        rows = cases_rows(cases, sites=("丙站", "丁站"))
        with mock.patch.dict(TEMPLATES, {("BOOKCASE0001", "42"): ("甲乙丙案例", rows)}):
            self.open(provider=self.NAME, case_rows=rows)
            self.lay_out()
        tab = f"測試案例-{self.NAME}"
        self.assertEqual((self.book.get(tab, "E2"), self.book.get(tab, "F2")), ("看甲電子的入口", "有 甲電子 入口"))
        self.have({"case/1": "pass"})
        self.built["providers"][self.NAME] = self.built["providers"].pop("甲")
        self.book.tabs[self.book.gid(tab)][1].insert(1, [""] * 9)  # 有人在第一條上面加了一列：整個分頁要重新對
        with mock.patch.object(Book, "value", lambda *a: "0"):
            self.again("電子遊戲"), self.again(tab)
            out = self.fill("results", "--provider", self.NAME)
        self.assertEqual(self.cells(out["batches"][-1]), {"G3": "PASS"})


class Results(Filling):
    """全檢表與 test case。"""

    def test_only_the_pc_column_of_this_provider(self):
        self.ready(whole_form([("乙", "PC"), ("乙", "MOBILE"), ("甲", "PC"), ("甲", "MOBILE")]), columns=["乙", "甲"])
        self.have(self.ALL)
        about, cases = self.results()
        self.assertEqual(self.cells(1), {"E6": "是", "E8": "通過", "E9": "未通過", "E10": "無此功能", "E11": "無法測試"})
        self.assertEqual(self.cells(1, "recomputed"), {"E13": "4", "E14": "1", "E15": "1", "E16": "1", "E17": "1"})
        self.assertEqual((about["filled"], about["to_write"], self.out["batches"], self.out["notes"]), (0, 5, [1], []))
        self.assertEqual([(each["id"][-6:], each["why"]) for each in about["no_result"]], [("遊戲動畫#1", "沒測：還沒有紀錄")])
        self.assertEqual((cases["to_write"], len(cases["no_result"])), (0, 3))
        self.paste(1)
        about, _ = self.results()
        self.assertEqual((about["filled"], about["to_write"], self.out["batches"]), (5, 0, []))

    def test_the_mobile_version_is_written_in_the_mobile_column_only(self):
        """test case 分頁一站只有一欄，是電腦版的結果：測手機版時不讀也不寫。"""
        self.open(whole_form([("乙", "PC"), ("乙", "MOBILE"), ("甲", "PC"), ("甲", "MOBILE")]), columns=["乙", "甲"])
        self.on_phone()
        self.laid_out()
        self.have({**self.ALL, "case/1": "fail"})
        about, = self.results()
        self.assertEqual((about["tab"], self.out["batches"]), ("電子", [1]))
        self.assertEqual(self.cells(1), {"F6": "是", "F8": "通過", "F9": "未通過", "F10": "無此功能", "F11": "無法測試"})
        self.paste(1)
        about, = self.results()
        self.assertEqual((about["filled"], about["to_write"]), (5, 0))

    def test_statistics_that_do_not_follow_are_only_said(self):
        """原本停下、要測試人員說明才能結束：統計不是公式（或公式的範圍不對），寫完以後跟算出來的個數不同，只提醒，這一批照樣算寫好。"""
        rows = with_cells(checklist([("甲", "PC"), ("甲", "MOBILE")], date=""), **{f"C{row}": "0" for row in range(13, 18)})
        self.ready({**whole_form(), "31": ("電子", rows)})
        self.have(self.ALL)
        self.results()
        soft = self.batch(1)["recomputed"]
        self.assertEqual(([cell["value"] for cell in soft], {cell["remind"] for cell in soft}), (["4", "1", "1", "1", "1"], {True}))
        for cell in self.batch(1)["cells"]:
            put(self.book.tabs["31"][1], cell["row"], cell["col"], cell["value"])
        r = call("sheet_batch.py", "check", "--session", self.s, "--batch", "1", "--after", self.again("電子"))
        found = last_json(r)
        self.assertEqual((r.returncode, found["differences"], len(found["notes"])), (0, [], 5), r.stderr)
        self.assertEqual(found["notes"][0], "C13（統計 已測試）：算出來是「4」，現在是「0」，原本是「0」")
        self.assertIn("提醒：C13（統計 已測試）", r.stdout)
        about, _ = self.results()  # 這一批結束了，可以接著做下一批
        self.assertEqual((about["filled"], self.out["batches"]), (5, []))

    def test_a_column_with_the_date_of_another_day_is_used_and_said(self):
        """原本停下：時間不同的空欄照用。寫過結果以後還是認得出是這一站的欄，不會當成以前測的、再新增一欄。"""
        self.ready(whole_form(date="12/01"))
        self.have(self.ALL)
        self.results()
        note, = self.out["notes"]
        self.assertRegex(note, "C2 的測試時間是「12/01」.*不同：這次的結果寫在這一欄")
        self.assertEqual(sorted(self.cells(1)), ["C10", "C11", "C6", "C8", "C9"])
        self.paste(1)
        about, _ = self.results()
        self.assertEqual((about["filled"], self.out["batches"], self.out["notes"]), (5, [], [note]))
        self.assertEqual(self.fill("status")["notes"], [note])
        out = self.fill("layout")
        self.assertEqual((out["steps"], out["batches"], out["notes"]), ([], [], [note]))

    def test_a_column_somebody_filled_on_another_day_is_not_this_run(self):
        """時間不同、下面有別人寫的結果：是以前測的，不能寫在那一欄。"""
        self.ready(whole_form(date="12/01"))
        self.book.set("電子", C8="通過")
        self.have(self.ALL)
        self.again("電子"), self.again("測試案例-甲")
        self.stopped("沒有 示範站 甲 PC 的欄位了", "results", "--provider", "甲")

    def test_a_column_this_site_only_cleared_is_not_its_own(self):
        """這一站寫過又清掉，現在下面只有別人寫的結果：不是這一站寫的結果，照舊當成以前測的。"""
        self.ready(whole_form(date="12/01"))
        self.have({"廠商入口圖#1": "pass"})
        self.results()
        self.paste(1)
        self.have()
        self.results()
        self.assertEqual([(cell["value"], cell["was"]) for cell in self.batch(2)["cells"]], [("", "通過")])
        self.paste(2)
        self.results()  # 整欄又是空的，還是可以用
        self.book.set("電子", C9="未通過")
        self.again("電子"), self.again("測試案例-甲")
        self.stopped("沒有 示範站 甲 PC 的欄位了", "results", "--provider", "甲")

    def test_the_words_of_the_case_tab(self):
        self.ready()
        self.have({"case/1": "pass", "case/2": "fail", "case/3": "no_feature"})
        self.results()
        self.assertEqual(self.cells(1), {"H2": "PASS", "H3": "FAIL", "H4": "無此功能"})
        self.assertEqual(self.cells(1, "recomputed"), {})

    def test_words_already_used_in_the_case_tab(self):
        self.ready()
        rewrite(self.s, lambda plan: [entry.update(kind="report_field") for entry in plan["entries"] if entry["id"] == "case/3"], "plan.json")
        self.have({"case/1": "pass", "case/2": "cannot_test", "case/3": "no_feature"})
        _, about = self.results()  # 公版出現過「無此報表」
        self.assertEqual(self.cells(1), {"H2": "PASS", "H4": "無此報表"})
        self.assertRegex(about["no_result"][0]["why"], "無法測試.*沒有「無法測試」這種寫法")
        r = call("sheet_batch.py", "drop", "--session", self.s, "--batch", "1", "--after", self.again("測試案例-甲"))
        self.assertEqual(r.returncode, 0, r.stderr)
        self.book.set("測試案例-甲", G2="Pass", G3="無法測試")
        self.results()
        self.assertEqual(self.cells(2)["H3"], "無法測試")

    def test_the_spelling_of_the_tab(self):
        self.ready(whole_form(), case_rows=cases_rows(CASES, sites=("丙站", "示範站")))
        rewrite(self.s, lambda plan: [entry.update(kind="report_field") for entry in plan["entries"] if entry["id"] == "case/3"], "plan.json")
        self.book.set("測試案例-甲", G2="Pass")
        self.have({"case/1": "pass", "case/3": "no_feature"})  # 報表類的項目，但是這個分頁沒有出現過「無此報表」
        self.results()
        self.assertEqual(self.cells(1), {"H2": "Pass", "H4": "無此功能"})

    def test_cells_somebody_else_wrote_are_listed_and_kept(self):
        self.ready()
        self.book.set("電子", C8="未通過", C9="未通過", C12="通過")
        self.have(self.ALL)
        about, _ = self.results()
        self.assertEqual(self.labels(about, "conflicts"), ["廠商入口圖"])
        self.assertIn("C8 已經寫「未通過」，這次的結果是「通過」", about["conflicts"][0]["why"])
        self.assertIn("C12 已經寫「通過」", about["by_others"][0]["why"])
        self.assertEqual((about["filled"], self.cells(1)), (1, {"C6": "是", "C10": "無此功能", "C11": "無法測試"}))

    def test_a_result_that_changed_afterwards(self):
        self.ready()
        self.have({"廠商入口圖#1": "pass", "廠商名稱#1": "pass"})
        self.results()
        self.paste(1)
        self.have({"廠商入口圖#1": "fail", "廠商名稱#1": ("pending_human", "ruled_rows_changed", None)})
        self.results()
        self.assertEqual([(cell["value"], cell["was"]) for cell in self.batch(2)["cells"]], [("未通過", "通過"), ("", "通過")])
        self.assertEqual(self.cells(2, "recomputed"), {"C13": "1", "C14": "0", "C15": "1", "C16": "0", "C17": "0"})
        self.paste(2)
        self.book.set("電子", C8="無此功能")  # 別人後來改了，就不是自己寫的
        about, _ = self.results()
        self.assertEqual((self.labels(about, "conflicts"), self.out["batches"]), (["廠商入口圖"], []))

    def test_hidden_rows_are_listed_and_the_others_filled(self):
        self.ready()
        self.have(self.ALL)
        self.book.hidden = {"31": (9, 12), "32": (3,)}
        about, _ = self.results()
        self.assertEqual((self.labels(about, "hidden"), self.labels(about, "no_result")), (["廠商名稱"], ["遊戲動畫"]))
        self.assertEqual(sorted(self.cells(1)), ["C10", "C11", "C6", "C8"])

    def test_rows_that_moved_are_found_again(self):
        self.ready()
        self.have({**self.ALL, "case/1": "pass"})
        self.book.tabs["31"][1].insert(7, ["新增的項目", "說明", "", ""])
        self.book.tabs["32"][1].insert(1, [""] * 9)
        with mock.patch.object(Book, "value", lambda *a: "0"):
            self.results()
            self.assertEqual(self.cells(1), {"C6": "是", "C9": "通過", "C10": "未通過", "C11": "無此功能", "C12": "無法測試"})
            self.assertEqual(self.cells(2), {"H3": "PASS"})

    def test_moved_rows_cannot_be_found_when_some_are_hidden(self):
        self.ready()
        self.have(self.ALL)
        self.book.tabs["31"][1].insert(7, ["新增的項目", "說明", "", ""])
        self.book.hidden = {"31": (11,)}
        self.again("電子")
        self.stopped("又有隱藏的列（第 11 列），分不出每一項在哪一列", "results", "--provider", "甲")

    def test_an_item_that_was_changed(self):
        """文字改過的那一項不填，列出來；其他的照樣填。改回來就能填。"""
        self.ready()
        self.have({**self.ALL, "case/1": "pass", "case/2": "pass"})
        self.book.set("電子", B9="別的說明"), self.book.set("測試案例-甲", F3="別的結果")
        about, cases = self.results()
        self.assertEqual([[each["id"][-6:] for each in tab["conflicts"]] for tab in (about, cases)], [["廠商名稱#1"], ["case/2"]])
        self.assertIn("找不到內容相同的這一項", cases["conflicts"][0]["why"])
        self.assertEqual((sorted(self.cells(1)), self.cells(2)), (["C10", "C11", "C6", "C8"], {"H2": "PASS"}))
        for n in (1, 2):
            self.paste(n)
        self.book.set("電子", B9="名稱跟這間廠商相同"), self.book.set("測試案例-甲", F3="圖片正常")
        self.results()
        self.assertEqual((self.cells(3), self.cells(4)), ({"C9": "未通過"}, {"H3": "PASS"}))

    def test_a_changed_item_without_a_result(self):
        self.ready()
        self.book.set("電子", B9="別的說明")
        about, _ = self.results()
        self.assertEqual((about["conflicts"], len(about["no_result"])), ([], 6))

    def test_the_numbers_of_the_case_tab_are_broken(self):
        self.ready()
        self.book.set("測試案例-甲", A3="7")
        self.again("電子"), self.again("測試案例-甲")
        self.stopped("「測試案例-甲」分頁：", "results", "--provider", "甲")

    def test_the_column_is_gone(self):
        self.ready()
        for name, cells, back in (("電子", {"C3": "丁"}, {"C3": "甲"}), ("測試案例-甲", {"H1": "丁站"}, {"H1": "示範站"})):
            with self.subTest(name):
                self.book.set(name, **cells)
                self.again("電子"), self.again("測試案例-甲")
                self.stopped("沒有 示範站 .*的欄位了", "results", "--provider", "甲")
                self.book.set(name, **back)
        self.results()

    def test_a_provider_that_is_not_in_this_run(self):
        self.ready()
        self.stopped("這次沒有「乙」，只有 甲", "results", "--provider", "乙")

    def test_tabs_and_columns_come_first(self):
        self.ready()
        self.again("電子"), self.again("測試案例-甲")
        self.laid_out(checked_at=None)
        self.stopped("先執行 fill.py layout", "results", "--provider", "甲")
        self.laid_out()
        self.results()

    def test_the_batch_before_and_old_captures(self):
        self.ready()
        self.have({"廠商入口圖#1": "pass"})
        self.results()
        self.stopped("第 1 批（甲 的結果）還沒有核對", "results", "--provider", "甲")
        self.paste(1)
        self.have({"廠商入口圖#1": "pass", "廠商名稱#1": "pass"})
        name = self.again("電子")
        rewrite(self.s, lambda capture: capture.update(captured_at="2099-01-01 00:00:00"), "lists", "raw", name + ".json")
        with mock.patch("sheet_batch.minutes_since", lambda ts: 31):
            self.stopped("31 分鐘前讀的", "results", "--provider", "甲")

    def test_no_batch_at_all_when_one_tab_cannot_be_written(self):
        self.ready()
        self.have({"廠商入口圖#1": "pass", "case/1": "pass"})
        self.again("電子"), self.again("測試案例-甲")
        import sheet_batch

        sheet_batch.new(self.s, "別的", "32", "測試案例-甲", self.again("測試案例-甲"), [{"row": 4, "col": 9, "value": "字", "about": "備註"}])
        self.stopped("「測試案例-甲」分頁的第 1 批（別的）還沒有核對", "results", "--provider", "甲")

    def test_a_site_that_only_samples_a_case(self):
        """只抽測「其他站」那個 case 的站，結果寫在每一個站點欄；其他站不管那個 case。"""
        cases = [CASES[0], ("其他站抽測", "乙站", "", *CASES[1][3:]), CASES[2]]
        self.ready({**whole_form(), "32": ("測試案例-甲", cases_rows(cases, sites=("丙站", "示範站")))}, case_rows=cases_rows(cases, sites=("丙站", "示範站")))
        second = Sites.add_site(self, "乙站", only=["case/2"])
        self.have({"廠商入口圖#1": "pass", "case/1": "pass", "case/2": "pass"})
        _, about = self.results()
        self.assertEqual((self.cells(2), self.labels(about, "no_result")), ({"H2": "PASS"}, ["每款遊戲"]))
        for n in (1, 2):
            self.paste(n)
        self.again("測試案例-甲", second)
        out = self.fill("results", "--provider", "甲", session=second)
        self.assertEqual(self.cells(1, session=second), {"G3": "PASS", "H3": "PASS"})
        self.assertEqual([about["tab"] for about in out["tabs"]], ["測試案例-甲"])
        self.assertEqual(self.fill("layout", session=second)["steps"], [])


class Again(Filling):
    """重測：layout --again 給上次那一站的資料夾，這次的結果填回上次寫的那幾格。"""

    def last_time(self, found, date="", tabs=None):
        """上次測的：另一個資料夾、同一本表單，寫過 found 的結果、核對過。做完以後 self.s 是這次的資料夾，表單上留著上次的結果。"""
        self.open(tabs or whole_form(date=date))
        rewrite(self.s, lambda info: info.update(created_at="2026-12-01 10:00:00"), "session.json")
        self.lay_out()
        self.have(found)
        self.results()
        for n in self.out["batches"]:
            self.paste(n)
        book, self.old = self.book, self.s
        self.s, self.home = std_session(self, book=[{"name": name, "gid": gid} for gid, (name, _) in book.tabs.items()], case_rows=CASE_TEMPLATE)
        mk_plan(self.s)
        self.read("template-now", book_id="BOOKTMPL0001", gid="21")
        self.day = load(self.s, "session.json")["created_at"][:10]
        self.look()

    def look(self):
        """讀分頁清單與每一個分頁。"""
        self.reads = getattr(self, "reads", 0) + 1
        self.read(f"index-book-{self.reads}")
        for name in ("電子", "測試案例-甲", "投注紀錄", "Buglist"):
            self.again(name)

    def lay_out_again(self, *more):
        out = self.fill("layout", "--again", self.old, *more)
        for n in out["batches"]:
            self.paste(n)
        self.look()
        self.assertEqual(self.fill("layout")["done"], True, self.printed)
        self.fill("layout-check")
        return out

    def test_without_it_the_column_of_last_time_is_not_used(self):
        """對照：沒有給 --again 時照舊，上次那一欄是以前測的，要另外新增欄位。"""
        self.last_time(self.ALL)
        self.assertEqual([step["step"] for step in self.fill("layout")["steps"]], ["add_column"])

    def test_the_same_cells_are_filled_with_the_new_results(self):
        self.last_time({**self.ALL, "case/1": "pass", "case/2": "fail"})
        out = self.lay_out_again()
        self.assertEqual(out["steps"], [])  # 不新增欄位
        self.have({**self.ALL, "廠商名稱#1": "pass", "case/1": "pass", "case/2": "pass"})
        about, cases = self.results()
        self.assertEqual((about["filled"], about["to_write"], about["conflicts"]), (4, 1, []))
        self.assertEqual((cases["filled"], cases["to_write"], cases["conflicts"]), (1, 1, []))
        first, second = self.out["batches"]
        self.assertEqual((self.cells(first), self.cells(second)), ({"C9": "通過"}, {"H3": "PASS"}))

    def test_the_date_of_the_column_becomes_the_date_of_this_run(self):
        self.last_time(self.ALL)
        n, = self.lay_out_again()["batches"]
        self.assertEqual((self.cells(n), self.batch(n)["cells"][0]["was"]), ({"C2": self.day.replace("-", "/")}, "2026/12/01"))
        self.have(self.ALL)
        self.results()
        self.assertEqual(self.out["notes"], [])

    def test_the_date_of_the_other_platform_is_kept(self):
        """上次新增了 PC 與 MOBILE 兩欄、都寫了測試時間；這次只重測 PC，MOBILE 那一欄還是上次的。"""
        self.last_time(self.ALL, tabs=whole_form([("乙", "PC"), ("乙", "MOBILE")]))
        self.assertEqual((self.book.get("電子", "E2"), self.book.get("電子", "F2")), ("2026/12/01", "2026/12/01"))
        n, = self.lay_out_again()["batches"]
        self.assertEqual(self.cells(n), {"E2": self.day.replace("-", "/")})

    def test_the_column_of_another_site_keeps_its_date(self):
        """別站同一天測的那一欄，不是這一站的：不動。"""
        rows = with_cells(checklist([("甲", "PC"), ("甲", "PC")], date=""), C1="丙站", C2="2026/12/01")
        self.last_time(self.ALL, tabs={**whole_form(), "31": ("電子", rows)})
        n, = self.lay_out_again()["batches"]
        self.assertEqual(self.cells(n), {"D2": self.day.replace("-", "/")})

    def test_a_date_that_came_with_the_column(self):
        """上次那一欄是整欄複製來的，測試時間已經是上次那一天、不是程式寫的：下面是上次的結果，也換成這次的。"""
        self.last_time(self.ALL, date="12/01")
        n, = self.lay_out_again()["batches"]
        self.assertEqual(self.cells(n), {"C2": self.day.replace("-", "/")[5:]})

    def test_a_date_that_is_not_the_day_of_last_time_is_kept(self):
        """測試時間不是上次那一天，是測試人員寫的：不改，只提醒。"""
        self.last_time(self.ALL, date="11/20")
        out = self.fill("layout", "--again", self.old)
        self.assertEqual((out["steps"], out["batches"]), ([], []))
        self.assertRegex(out["notes"][0], "C2 的測試時間是「11/20」")

    def test_what_somebody_changed_since_is_kept(self):
        """上次寫未通過，測試人員自己改成通過：是他的，這次的結果不同也不蓋掉。"""
        self.last_time(self.ALL)
        self.lay_out_again()
        self.book.set("電子", C9="通過")
        self.have({**self.ALL, "廠商名稱#1": "fail"})
        about, _ = self.results()
        self.assertEqual((self.labels(about, "conflicts"), self.out["batches"]), (["廠商名稱"], []))

    def test_what_has_no_result_this_time_is_not_cleared(self):
        self.last_time(self.ALL)
        self.lay_out_again()
        self.have({"廠商入口圖#1": "pass"})
        about, _ = self.results()
        self.assertEqual((about["filled"], about["to_write"], self.out["batches"]), (1, 0, []))
        kept = next(each for each in about["no_result"] if each["id"].endswith("廠商名稱#1"))
        self.assertIn("留著上次的「未通過」", kept["why"])

    def test_what_this_run_wrote_itself_is_cleared_as_before(self):
        self.last_time(self.ALL)
        self.lay_out_again()
        self.have({**self.ALL, "廠商名稱#1": "pass"})
        self.results()
        self.paste(self.out["batches"][0])
        self.have({"廠商入口圖#1": "pass"})
        self.results()
        self.assertEqual(self.cells(self.out["batches"][0]), {"C9": ""})

    def test_the_rows_of_the_bets_are_replaced_by_their_key(self):
        self.last_time(self.ALL)
        self.s, new = self.old, self.s
        self.again("投注紀錄")
        self.paste(self.fill("records", "--file", rows_file(self, record("G1"), record("G2")))["batches"][0])
        self.s = new
        self.look()
        self.lay_out_again()
        self.again("投注紀錄")
        out = self.fill("records", "--file", rows_file(self, record("G1", 總投注額="50", 離開時資產="965"), record("G3")))
        self.assertEqual((out["to_write"], out["conflicts"]), (2, []))
        self.assertEqual({k: v for k, v in self.cells(out["batches"][0]).items() if k[1:] == "2"}, {"E2": "50", "H2": "965"})
        self.assertEqual(self.cells(out["batches"][0])["D4"], "G3")
        self.paste(out["batches"][0])
        self.book.set("投注紀錄", E3="999")  # 測試人員改過上次的 G2：這次沒有寫它，不算這次的列
        self.again("投注紀錄")
        found = self.fill("status")["records"]
        self.assertEqual((found["filled"], found["conflicts"]), (2, []))

    def test_only_a_folder_of_the_same_site_and_form(self):
        self.last_time(self.ALL)
        self.stopped("就是這一次的資料夾", "layout", "--again", self.s)
        rewrite(self.old, lambda info: info["book"].update(id="BOOKOTHER001"), "session.json")
        self.stopped("不是同一本表單", "layout", "--again", self.old)
        rewrite(self.old, lambda info: info["book"].update(id=FORM), "session.json")
        with mock.patch("fill.runs.site_of", lambda session: mock.Mock(label="丙站" if session == self.old else "示範站", session=session)):
            self.stopped("不是同一站", "layout", "--again", self.old)
        self.stopped("讀不到|找不到|沒有", "layout", "--again", self.old + "-no")


class Records(Case):
    """投注紀錄。每一列是 AI 寫的（record()），程式只找位置、做成批次。"""

    def ready(self, *rows, tab=None, **kw):
        form = whole_form()
        self.open({**form, "33": ("投注紀錄", tab or records(*rows, **kw))})
        Filling.laid_out(self)

    def records(self, *rows, code=0):
        self.again("投注紀錄")
        self.out = self.fill("records", "--file", rows_file(self, *rows), code=code)
        return self.out

    def row(self, n, row):
        """第 n 批寫在第 row 列的 A～H。"""
        cells = self.cells(n)
        return [cells.get(f"{col}{row}", "") for col in "ABCDEFGH"]

    def test_each_row_is_written_as_given(self):
        self.ready()
        rows = record("G1"), record("G2", 測試時間="2026/12/29 14:05", 總投注額="5", 總輸贏="0", 進入時資產="985", 離開時資產="980")
        self.records(*rows)
        self.assertEqual(self.row(1, 2), ["2026/12/29 14:01", "member01", "甲", "G1", "30", "15", "1000", "985"])
        self.assertEqual(self.row(1, 3), ["2026/12/29 14:05", "member01", "甲", "G2", "5", "0", "985", "980"])
        self.assertEqual(self.cells(1, "recomputed"), dict.fromkeys(["I2", "J2", "K2", "I3", "J3", "K3"]))  # 公式格只登記是哪幾格，程式不算
        self.assertEqual({cell["row"]: cell["record"] for cell in self.batch(1)["cells"]}, {2: "G1", 3: "G2"})
        self.assertEqual({key: self.out[key] for key in ("filled", "to_write", "conflicts", "notes", "steps", "batches")},
                         {"filled": 0, "to_write": 2, "conflicts": [], "notes": [], "steps": [], "batches": [1]})
        self.assertEqual(sorted(self.out), ["batches", "conflicts", "filled", "notes", "ok", "read_at", "steps", "tab", "to_read", "to_write"])
        self.assertIn("看這幾列的公式有沒有顯示「派彩錯誤」", self.printed)
        self.paste(1)  # 公式跟著重算了，核對照樣通過
        self.assertEqual([self.book.get("投注紀錄", cell) for cell in ("I2", "J2", "K2")], ["派彩正確", "-15", "-15"])
        self.records(*rows)
        self.assertEqual((self.out["filled"], self.out["to_write"], self.out["batches"]), (2, 0, []))

    def test_a_row_the_formula_calls_wrong_is_written_as_given(self):
        """原本由程式算出差多少、說明原因，公式格要等於程式算的：現在照 AI 給的寫，公式顯示什麼不比，由 AI 重新讀分頁以後自己看。"""
        self.ready()
        self.records(record("G1", 總投注額="10", 總輸贏="0", 進入時資產="100", 離開時資產="60"))
        self.assertEqual((self.row(1, 2)[4:], self.cells(1, "recomputed")), (["10", "0", "100", "60"], {"I2": None, "J2": None, "K2": None}))
        self.assertEqual((self.out["to_write"], "wrong" in self.out, "left" in self.out), (1, False, False))
        self.paste(1)
        self.assertEqual(self.book.get("投注紀錄", "I2"), "派彩錯誤")
        self.assertEqual(jsonl(self.s, "fill", "log.jsonl")[0]["not_compared"], ["I2", "J2", "K2"])

    def test_an_amount_nobody_could_read_is_left_blank(self):
        """原本贏分沒讀到的整列先不寫：現在 AI 給空字串，那一格留空白，其他的照寫；之後讀到了再補。"""
        self.ready()
        unread = record("G1", 總輸贏="", 進入時資產="")
        self.records(unread)
        self.assertEqual((self.row(1, 2)[4:], sorted(self.cells(1))), (["30", "", "", "985"], ["A2", "B2", "C2", "D2", "E2", "H2"]))
        self.paste(1)
        self.records(unread)
        self.assertEqual((self.out["filled"], self.out["to_write"]), (1, 0))
        self.records(record("G1", 總輸贏="15", 進入時資產=""))
        self.assertEqual((self.cells(2), self.out["to_write"]), ({"F2": "15"}, 1))

    def test_the_bet_logs_are_not_read(self):
        """原本讀 bets.jsonl、movements.jsonl，讀不出來的行會列出來：現在不讀，檔案在不在、壞不壞都一樣。"""
        self.ready()
        for name in ("bets.jsonl", "movements.jsonl", "bills.jsonl"):
            append_text(os.path.join(self.s, name), "{壞掉\n")
        self.records(record("G1"))
        self.assertEqual((self.out["to_write"], self.out["notes"], self.row(1, 2)[3]), (1, [], "G1"))

    def test_the_file_must_have_the_right_shape(self):
        self.ready()
        self.again("投注紀錄")
        good = record("G1")
        without = lambda key: {name: value for name, value in good.items() if name != key}
        for name, content, why in (
            ("not_json", "{", "不是 UTF-8 的 JSON"),
            ("not_utf8", "{\"rows\": []}".encode("utf-16"), "不是 UTF-8 的 JSON"),
            ("a_list", [good], "只有 rows 這一個鍵"),
            ("another_key_beside_rows", {"rows": [good], "site": "示範站"}, "只有 rows 這一個鍵"),
            ("rows_is_not_a_list", {"rows": good}, "只有 rows 這一個鍵"),
            ("a_row_is_not_an_object", {"rows": ["G1"]}, "^第 1 列要是一個物件$"),
            ("no_key", {"rows": [without("key")]}, "^第 1 列：key 要是一行文字"),
            ("blank_key", {"rows": [{**good, "key": ""}]}, "^第 1 列：key 要是一行文字"),
            ("key_with_extra_spaces", {"rows": [{**good, "key": "G1 "}]}, "^第 1 列：key 要是一行文字"),
            ("key_is_a_number", {"rows": [{**good, "key": 1}]}, "^第 1 列：key 要是一行文字"),
            ("a_head_is_missing", {"rows": [record("G2"), without("總輸贏")]}, "^第 2 列（G1）：少了 總輸贏；"),
            ("a_formula_column_is_given", {"rows": [{**good, "資產正確性": "派彩正確"}]}, "^第 1 列（G1）：不認得的鍵 資產正確性；"),
            ("a_key_nobody_knows", {"rows": [{**good, "備註": "看過了"}]}, "不認得的鍵 備註"),
            ("two_lines", {"rows": [{**good, "遊戲名稱": "G1\n第二行"}]}, "遊戲名稱 要是一行文字"),
            ("extra_spaces", {"rows": [{**good, "測試帳號": " member01"}]}, "測試帳號 要是一行文字"),
            ("blank_name", {"rows": [{**good, "遊戲商": ""}]}, "遊戲商 要是一行文字，要有字"),
            ("blank_time", {"rows": [{**good, "測試時間": ""}]}, "測試時間 要是一行文字，要有字"),
            ("name_is_null", {"rows": [{**good, "遊戲名稱": None}]}, "遊戲名稱 要是一行文字"),
            ("amount_is_a_number", {"rows": [{**good, "總投注額": 30}]}, "總投注額 要是純數字的文字.*：30$"),
            ("amount_is_null", {"rows": [{**good, "總輸贏": None}]}, "總輸贏 要是純數字的文字"),
            ("amount_with_commas", {"rows": [{**good, "進入時資產": "1,000.00"}]}, "進入時資產 要是純數字的文字"),
            ("amount_with_currency", {"rows": [{**good, "離開時資產": "NT$985"}]}, "離開時資產 要是純數字的文字"),
            ("amount_in_words", {"rows": [{**good, "總輸贏": "沒讀到"}]}, "總輸贏 要是純數字的文字"),
            ("amount_with_a_plus", {"rows": [{**good, "總輸贏": "+15"}]}, "總輸贏 要是純數字的文字"),
            ("amount_of_spaces", {"rows": [{**good, "總輸贏": " "}]}, "總輸贏 要是純數字的文字"),
            ("same_key_twice", {"rows": [good, record("G2"), record("G1", 遊戲名稱="G3")]}, "^key「G1」用了 2 次（第 1、3 列）"),
        ):
            with self.subTest(name):
                path = os.path.join(temp_dir(self), "records.json")
                if isinstance(content, bytes):
                    write_bytes(path, content)
                else:
                    write_text(path, content) if isinstance(content, str) else write_json(path, content)
                self.assertEqual(len(self.stopped(why, "records", "--file", path)), 1)
        self.stopped("^--file：讀不到 .*missing.json", "records", "--file", os.path.join(temp_dir(self), "missing.json"))
        every = self.stopped("key 要是一行文字", "records", "--file", rows_file(self, without("key"), {**good, "總輸贏": "1,5", "遊戲商": ""}, good))
        self.assertEqual([problem[:6] for problem in every], ["第 1 列：", "第 2 列（", "第 2 列（", "key「G1"])  # 全部一次列出來
        r = call("fill.py", "records", "--session", self.s, home=self.home)
        self.assertEqual((r.returncode, "--file" in last_json(r)["problems"][0]), (2, True))
        for name, row in (("amounts_may_be_blank", record("G1", 總投注額="", 總輸贏="", 進入時資產="", 離開時資產="")), ("zero_and_decimals_and_minus", record("G1", 總投注額="0", 總輸贏="0.50", 進入時資產="-1", 離開時資產="1000.5"))):
            with self.subTest(name):
                self.assertEqual(self.fill("records", "--file", rows_file(self, row))["to_write"], 1)
                self.assertEqual(call("sheet_batch.py", "drop", "--session", self.s, "--batch", str(self.out_batch()), "--after", self.again("投注紀錄")).returncode, 0)
        self.assertEqual(self.records()["to_write"], 0)  # 一列都沒有也可以

    def out_batch(self):
        import sheet_batch

        return sheet_batch.unchecked(self.s)[-1]["n"]

    def test_a_row_written_before_is_found_by_its_key(self):
        self.ready()
        self.records(record("G1", 總投注額="10", 總輸贏="0", 進入時資產="100", 離開時資產="90"))
        self.paste(1)
        self.records(record("G1", 總投注額="20", 總輸贏="30", 進入時資產="100", 離開時資產="110"))
        self.assertEqual([(cell["value"], cell["was"], cell["record"]) for cell in self.batch(2)["cells"]], [("20", "10", "G1"), ("30", "0", "G1"), ("110", "90", "G1")])
        self.paste(2)
        self.book.set("投注紀錄", F2="31")
        self.records(record("G1", 總投注額="30", 總輸贏="30", 進入時資產="100", 離開時資產="100"))
        conflict, = self.out["conflicts"]
        self.assertEqual(conflict["row"], "G1")
        self.assertIn("F2（總輸贏）是「31」，這次是「30」", conflict["why"])
        self.assertEqual((self.out["batches"], self.out["to_write"]), ([], 0))  # 整列都不寫，不會只改一半

    def test_a_row_that_is_not_given_again_is_left_alone_and_said(self):
        """之前寫過、這次沒有給的列不動，列在 notes：換了 key 的話，同一筆紀錄會多寫一列。"""
        self.ready()
        self.records(record("G1"), record("G2"))
        self.paste(1)
        self.records(record("G2"), record("另一個名稱", 遊戲名稱="G1"))
        self.assertEqual((self.out["filled"], self.out["to_write"], self.row(2, 4)[3]), (1, 1, "G1"))
        note, = self.out["notes"]
        self.assertRegex(note, "這次的檔案沒有給的列，沒有動：G1（第 2 列）。只是換了 key 的話")
        self.paste(2)
        self.assertEqual([self.book.get("投注紀錄", cell) for cell in ("D2", "D3", "D4")], ["G1", "G2", "G1"])

    def test_the_site_is_written_by_the_ai_when_there_are_several(self):
        """原本由程式在帳號後面加站名：現在照 AI 寫的，沒有寫的只提醒。"""
        self.ready()
        Sites.add_site(self, "乙站")
        self.records(record("G1"), record("G2", 測試帳號="member01（示範站）"))
        self.assertEqual((self.row(1, 2)[1], self.row(1, 3)[1], self.out["to_write"]), ("member01", "member01（示範站）", 2))
        note, = self.out["notes"]
        self.assertRegex(note, "測試帳號後面要註明站名，例如 member01（示範站）。這幾列沒有寫「示範站」：G1$")

    def test_after_the_last_record_with_only_some_heads(self):
        rows = with_cells(records(OLD, OLD), A1="", E1="", F1="", G1="", H1="", D3="")
        self.ready(tab=rows)
        self.records(record("G1"))
        self.assertEqual(self.row(1, 4)[1:4], ["member01", "甲", "G1"])

    def test_heads_that_cannot_be_found(self):
        self.ready()
        path = rows_file(self, record("G1"))
        for name, cells in (("too_few", dict(B1="", C1="", D1="")), ("moved", dict(B1="遊戲商", C1="測試帳號"))):
            with self.subTest(name):
                good = self.book.tabs["33"][1]
                self.book.tabs["33"][1] = with_cells(good, **{**dict(A1="", E1="", F1="", G1="", H1=""), **cells})
                self.again("投注紀錄")
                self.stopped("找不到表頭", "records", "--file", path)
                self.book.tabs["33"][1] = good
        self.records(record("G1"))

    def test_more_rows_with_formulas_are_needed(self):
        self.ready(OLD, formulas=2)
        path = rows_file(self, record("G1"), record("G2"), record("G3"))
        self.again("投注紀錄")
        self.out = self.fill("records", "--file", path)
        step, = self.out["steps"]
        self.assertEqual((step["copy"], step["paste"], self.out["batches"], self.out["to_write"]), ("I3:K3", "I4:K5", [], 3))
        self.assertEqual(self.files().keys(), {"layout.json"})
        self.book.do(step)
        self.read_all(self.out["to_read"])
        self.assertEqual(self.fill("records", "--file", path)["batches"], [1])
        self.assertEqual(sorted(self.cells(1, "recomputed")), ["I3", "I4", "I5", "J3", "J4", "J5", "K3", "K4", "K5"])
        self.paste(1)
        self.assertEqual(self.book.get("投注紀錄", "D5"), "G3")

    def test_steps_are_not_listed_from_an_old_capture(self):
        self.ready(OLD, formulas=1)
        self.again("投注紀錄")
        with mock.patch("sheet_batch.minutes_since", lambda ts: 31):
            self.stopped("31 分鐘前讀的", "records", "--file", rows_file(self, record("G1")))
        self.assertEqual(len(self.records(record("G1"))["steps"]), 1)

    def test_a_tab_without_formulas(self):
        self.ready(formulas=0)
        self.records(record("G1"))
        self.assertEqual((self.row(1, 2)[3], self.cells(1, "recomputed"), self.out["steps"]), ("G1", {}, []))
        self.paste(1)
        self.assertEqual(jsonl(self.s, "fill", "log.jsonl")[0]["not_compared"], [])

    def test_a_formula_cell_that_was_not_there_is_still_somebody_elses(self):
        """沒有公式的列，後面三欄不是這一批的：寫完以後多出內容，照舊是別人改的。"""
        self.ready(formulas=0)
        self.records(record("G1"))
        for cell in self.batch(1)["cells"]:
            put(self.book.tabs["33"][1], cell["row"], cell["col"], cell["value"])
        self.book.set("投注紀錄", I2="派彩正確")
        r = call("sheet_batch.py", "check", "--session", self.s, "--batch", "1", "--after", self.again("投注紀錄"))
        self.assertEqual((r.returncode, last_json(r)["problems"]), (1, ["I2：不是這一批要寫的格子，但是變了：現在是「派彩正確」，原本是空白"]))

    def test_hidden_rows_after_the_last_record(self):
        self.ready(OLD, OLD)
        path = rows_file(self, record("G1"))
        self.book.hidden = {"33": (4,)}
        self.again("投注紀錄")
        self.stopped("第 4 列是隱藏的", "records", "--file", path)
        self.book.hidden = {"33": (2, 6)}
        self.records(record("G1"))
        self.assertEqual(self.row(1, 4)[3], "G1")

    def test_a_changed_row_waits_for_the_formulas_too(self):
        """先貼公式再做批次：一起做的話，公式的格子會被當成別人改的。"""
        self.ready(formulas=1)
        first = record("G1", 總投注額="10", 總輸贏="0", 進入時資產="100", 離開時資產="90")
        self.records(first)
        self.paste(1)
        rows = {**first, "總投注額": "20", "離開時資產": "80"}, record("G2")
        self.records(*rows)
        self.assertEqual((len(self.out["steps"]), self.out["batches"], self.out["to_write"]), (1, [], 2))
        self.book.do(self.out["steps"][0])
        self.records(*rows)
        self.assertEqual((self.out["steps"], self.row(2, 3)[3]), ([], "G2"))
        self.paste(2)

    def test_no_steps_are_listed_while_another_site_writes(self):
        """要先補公式、還不會做批次的時候，別站在同一個分頁寫也要停下。"""
        import sheet_batch

        self.ready(OLD, formulas=1)
        second = Sites.add_site(self, "乙站")
        sheet_batch.new(second, "投注紀錄", "33", "投注紀錄", self.again("投注紀錄", second), [{"row": 3, "col": 4, "value": "G9", "about": "說明"}])
        self.again("投注紀錄")
        path = rows_file(self, record("G1", 測試帳號="member01（示範站）"))
        self.stopped("乙站 在同一個分頁的第 1 批還沒有核對", "records", "--file", path)
        r = call("sheet_batch.py", "drop", "--session", second, "--batch", "1", "--after", self.again("投注紀錄", second))
        self.assertEqual(r.returncode, 0, r.stderr)
        self.again("投注紀錄")
        self.assertEqual(len(self.fill("records", "--file", path)["steps"]), 1)

    def test_a_form_without_the_tab(self):
        self.ready()
        rewrite(self.s, lambda state: state["tabs"].pop("bets"), "fill", "layout.json")
        self.stopped("表單與公版都沒有投注紀錄分頁", "records", "--file", rows_file(self, record("G1")))

    def test_the_tab_was_never_read(self):
        self.ready()
        raw = os.path.join(self.s, "lists", "raw")
        for name in os.listdir(raw):
            if load(raw, name).get("gid") == "33":
                os.remove(os.path.join(raw, name))
        self.stopped("還沒有讀過「投注紀錄」分頁", "records", "--file", rows_file(self, record("G1")))

    def test_the_batch_before_and_other_sites(self):
        import sheet_batch

        self.ready()
        path = rows_file(self, record("G1"))
        self.records(record("G1"))
        self.again("投注紀錄")
        self.stopped("第 1 批（投注紀錄）還沒有核對", "records", "--file", path)
        self.paste(1)
        second = Sites.add_site(self, "乙站")
        sheet_batch.new(second, "投注紀錄", "33", "投注紀錄", self.again("投注紀錄", second), [{"row": 3, "col": 4, "value": "G9", "about": "說明"}])
        self.again("投注紀錄")
        self.stopped("乙站 在同一個分頁的第 2 批還沒有核對", "records", "--file", rows_file(self, record("G1", 測試帳號="member01（示範站）")))


class Status(Filling):
    """只看：哪些填了、哪些還沒填。"""

    def test_what_is_filled_and_what_is_not(self):
        self.ready()
        self.have(self.ALL)
        self.results()
        self.paste(1)
        before = self.files()
        found = self.fill("status")
        checklist_tab, cases = found["tabs"]
        self.assertEqual((checklist_tab["filled"], self.labels(checklist_tab, "no_result")), (5, ["遊戲動畫"]))
        self.assertEqual((cases["filled"], len(cases["no_result"])), (0, 3))
        self.assertEqual((found["records"], found["problems"], found["notes"]), ({"tab": "投注紀錄", "read_at": mock.ANY, "filled": 0, "conflicts": []}, [], []))
        self.assertIn("已經填好 5 格", self.printed)
        self.assertEqual(self.files(), before)

    def test_the_rows_of_records_this_site_wrote(self):
        """投注紀錄的每一列是 AI 給的，程式沒有存：只看這一站寫過、核對過的列，現在還是不是寫的內容。"""
        self.ready()
        self.again("投注紀錄")
        self.fill("records", "--file", rows_file(self, record("G1"), record("G2", 進入時資產="")))
        found = self.fill("status")["records"]
        self.assertEqual((found["filled"], found["conflicts"]), (0, []))  # 還沒核對的不算寫過，也不算被改掉
        self.paste(1)
        self.assertEqual((self.fill("status")["records"]["filled"], self.fill("status")["records"]["conflicts"]), (2, []))
        self.assertIn("這一站寫過的列，2 列還是寫的內容", self.printed)
        before = self.files()
        self.book.set("投注紀錄", F3="99", A2="")
        self.again("投注紀錄")
        found = self.fill("status")["records"]
        self.assertEqual((found["filled"], [each["row"] for each in found["conflicts"]], sorted(found)), (0, ["G1", "G2"], ["conflicts", "filled", "read_at", "tab"]))
        self.assertEqual([each["why"] for each in found["conflicts"]], ["A2（測試時間）寫的是「2026/12/29 14:01」，現在是空白", "F3（總輸贏）寫的是「15」，現在是「99」"])
        self.assertEqual(self.files(), before)

    def test_a_tab_that_cannot_be_compared_does_not_hide_the_others(self):
        self.ready()
        self.book.set("電子", C3="丁")
        self.book.set("投注紀錄", **{f"{col}1": "" for col in "ABCDEFGHI"})
        self.again("電子"), self.again("投注紀錄")
        found = self.fill("status")
        self.assertEqual(([about["tab"] for about in found["tabs"]], found["records"]), (["測試案例-甲"], None))
        self.assertRegex("\n".join(found["problems"]), "沒有 示範站 甲 PC 的欄位了[^\n]*\n[^\n]*找不到表頭")

    def test_before_the_tabs_are_ready(self):
        self.ready()
        self.laid_out(checked_at=None)
        found = self.fill("status")
        self.assertEqual((found["tabs"], found["records"], found["notes"]), ([], None, []))
        self.assertIn("先執行 fill.py layout", found["problems"][0])


def everything(folder):
    """資料夾裡的每一個檔案與內容；.lock 是程式排隊用的空檔，不算。"""
    paths = [os.path.join(where, name) for where, _, names in os.walk(folder) for name in names if name != ".lock"]
    return {os.path.relpath(path, folder): read_bytes(path) for path in paths}


class Supplements(Filling):
    """全檢表補測的項目加進 test case 分頁：先列出來，測試人員說要的才加。

    表單的 test case 分頁：G、H 欄是丙站、示範站，I 欄是備註，第 2～4 列是 case。計畫裡補測的項目是廠商名稱、遊戲入口圖、金額顯示、遊戲動畫；
    後面三項的做法都寫「看畫面」。廠商入口圖只由 case 判定，不是補測。
    """

    NAME, LAUNCH, AMOUNT, MOTION = (f"電子/測試內容/{name}#1" for name in ("廠商名稱", "遊戲入口圖", "金額顯示", "遊戲動畫"))
    BY_CASE, QUESTION = "電子/測試內容/廠商入口圖#1", "電子/事前確認/是否有大廳#1"
    COMPARE = "比對前台顯示的甲名稱與後台的遊戲商名稱"  # 計畫裡廠商名稱的做法
    NEW_ROWS = "「測試案例-甲」第 {} 列是新增的：程式只寫文字，沒有設下拉選單與格式；要跟上面的列一樣，由測試人員自己設定"
    NOT_CHANGED = "加過的列程式不會再改：之後結果變了、留空的有了結果，由測試人員直接改那一格"
    UNSETTLED = ("pending_human", "cannot_test_unconfirmed", None)

    def setUp(self):
        super().setUp()
        self.elsewhere = {}  # {別站的資料夾名稱: 那一站的結果，或讀的時候丟出的錯誤}
        patch = mock.patch("status.build", self.build)
        patch.start()
        self.addCleanup(patch.stop)

    def build(self, session):
        found = self.elsewhere.get(os.path.basename(session), self.built)
        if isinstance(found, Exception):
            raise found
        return found

    def have(self, found=None, session=None):
        """同 Filling.have，另外寫上各對象：還沒有紀錄的沒有結果列，其他的各有一筆。session 是別站的資料夾：只換那一站的結果。"""
        mine = getattr(self, "built", None)
        super().have(found)
        for section in self.built["providers"]["甲"].values():
            for state in section.values():
                state["targets"] = {"-": {"state": state["state"], "reason": state["reason"], "rows": [] if state["reason"] == "no_valid_row" else [1]}}
        if session:
            self.elsewhere[os.path.basename(session)], self.built = self.built, mine

    def items(self, items):
        return [arg for item in items for arg in ("--item", item)]

    def test_not_for_the_mobile_version(self):
        """新增的列會寫各站的結果，那幾欄是電腦版的。"""
        self.ready()
        self.on_phone()
        self.not_added("手機版")
        self.not_added("手機版", self.NAME)

    def listed(self, **kw):
        """重新讀取 test case 分頁，列出補測的項目（不給 --item）。"""
        self.again("測試案例-甲")
        return self.fill("supplements", "--provider", "甲", **kw)

    def add(self, *items, **kw):
        """重新讀取 test case 分頁，把 items 做成一批。"""
        self.again("測試案例-甲")
        return self.fill("supplements", "--provider", "甲", *self.items(items), **kw)

    def not_added(self, why, *items, **kw):
        """重新讀取 test case 分頁；加 items 必須停下，說明要有 why，什麼都沒有寫。"""
        self.again("測試案例-甲")
        return self.stopped(why, "supplements", "--provider", "甲", *self.items(items), **kw)

    def reword(self, item, **over):
        """確認以後改計畫裡一項的文字。"""
        rewrite(self.s, lambda plan: edit(item, **over)(plan["entries"]), "plan.json")

    # ---- 只列出來 ----

    def test_what_can_be_added_is_listed_and_nothing_is_written(self):
        self.ready()
        self.have({self.NAME: "pass", self.MOTION: self.UNSETTLED, self.LAUNCH: ("not_tested", "fail_not_reproduced", None), self.BY_CASE: "pass", "case/1": "pass"})
        self.again("測試案例-甲")
        before = everything(self.s)
        out = self.fill("supplements", "--provider", "甲")
        self.assertEqual(everything(self.s), before)
        self.assertEqual(sorted(out), ["added", "batches", "items", "left_out", "notes", "ok", "read_at", "tab"])
        self.assertEqual((out["tab"], out["batches"], out["added"], out["notes"]), ("測試案例-甲", [], [], []))
        self.assertEqual(out["items"][0], {"id": self.NAME, "label": "廠商名稱", "method": self.COMPARE, "expect": "正常顯示",
                                           "sites": [{"site": "示範站", "state": "pass", "value": "PASS", "text": "通過"}]})
        # 測過、還沒有確定結果的也列出來：問的時候就要問到，加的時候那一格留空
        self.assertEqual([(each["id"], each["sites"]) for each in out["items"][1:]], [
            (self.LAUNCH, [{"site": "示範站", "state": "not_tested", "value": "", "text": "沒測：未通過只出現一次，還沒重現"}]),
            (self.MOTION, [{"site": "示範站", "state": "pending_human", "value": "", "text": "待人工確認：無法測試，待確認"}])])
        self.assertEqual(out["left_out"], [{"id": self.AMOUNT, "label": "金額顯示", "why": "每一站都還沒測過：示範站 沒測：還沒有紀錄"}])
        for text in ("全檢表補測的項目：可以加進 test case 分頁 3 項，已經加過 0 項，還不能加 1 項", f"  - {self.NAME}　廠商名稱", f"    測試內容：{self.COMPARE}",
                     "    預期結果：正常顯示", "    示範站：通過", "  還不能加：金額顯示：每一站都還沒測過"):
            with self.subTest(text):
                self.assertIn(text, self.printed)

    def test_nothing_was_tested(self):
        self.ready()
        out = self.listed()
        self.assertEqual((out["items"], out["added"], len(out["left_out"])), ([], [], 4))
        self.assertNotIn("問測試人員", self.printed)

    def test_listing_does_not_need_the_approval_but_adding_does(self):
        """只看的不擋；但確認紀錄不符的站，結果現在不能用，所以一項都不能加，原因寫出來。"""
        import plan_approve

        self.ready()
        self.have({self.NAME: "pass"})
        self.again("測試案例-甲")
        with mock.patch("plan_approve.approved", lambda session: ["plan_changed"]):
            before = self.files()
            self.assertEqual(self.fill("supplements", "--provider", "甲", "--item", self.NAME, code=2)["problems"], ["plan_changed"])
            self.assertEqual(self.files(), before)
            out = self.fill("supplements", "--provider", "甲")
        self.assertEqual((out["items"], out["left_out"][0]["why"]), ([], "每一站都還沒測過：示範站 " + plan_approve.LABELS["plan_changed"]))
        self.assertEqual(self.fill("supplements", "--provider", "甲", "--item", self.NAME)["batches"], [1])

    # ---- 加進分頁 ----

    def test_each_chosen_item_gets_a_row_below_the_last_case(self):
        self.ready()
        self.have({self.NAME: "pass", self.MOTION: "fail", self.LAUNCH: "pass"})
        out = self.add(self.NAME, self.MOTION)
        self.assertEqual(self.cells(1), {"A5": "4", "B5": "廠商名稱", "E5": self.COMPARE, "F5": "正常顯示", "H5": "PASS", "I5": "全檢表補測",
                                         "A6": "5", "B6": "遊戲動畫", "E6": "看畫面", "F6": "正常顯示", "H6": "FAIL", "I6": "全檢表補測"})
        batch = self.batch(1)
        self.assertEqual((batch["purpose"], batch["tab"], batch["recomputed"], {key for cell in batch["cells"] for key in cell}), ("甲 的補測項目", "測試案例-甲", [], {"row", "col", "value", "about"}))
        self.assertEqual(sorted(out), ["batches", "notes", "ok", "read_at", "rows", "tab"])
        self.assertEqual((out["batches"], [(each["id"], each["label"], each["row"], each["no"]) for each in out["rows"]]), ([1], [(self.NAME, "廠商名稱", 5, 4), (self.MOTION, "遊戲動畫", 6, 5)]))
        self.assertEqual(out["rows"][1]["sites"], [{"site": "示範站", "state": "fail", "value": "FAIL", "text": "未通過"}])
        self.assertEqual(out["notes"], [self.NEW_ROWS.format("5、6"), self.NOT_CHANGED])
        for text in ("甲「測試案例-甲」", "：加 2 列", "  - 第 6 列，項次 5：遊戲動畫；示範站 FAIL", "提醒：" + self.NOT_CHANGED, "做成第 1 批"):
            with self.subTest(text):
                self.assertIn(text, self.printed)
        self.paste(1)
        self.assertEqual(self.book.shown("32")[4:], [["4", "廠商名稱", "", "", self.COMPARE, "正常顯示", "", "PASS", "全檢表補測"], ["5", "遊戲動畫", "", "", "看畫面", "正常顯示", "", "FAIL", "全檢表補測"]])

    def test_what_was_added_is_not_added_twice(self):
        """加過的另外標出來，再給一次就停下。做法寫得一樣的另一項不算加過：只比測試內容的話，它會被當成加過，就沒有人再問。"""
        self.ready()
        self.have({self.NAME: "pass", self.MOTION: "fail", self.LAUNCH: "pass"})
        self.add(self.NAME, self.MOTION)
        self.paste(1)
        out = self.listed()
        self.assertEqual(out["added"], [{"id": self.NAME, "label": "廠商名稱", "row": 5}, {"id": self.MOTION, "label": "遊戲動畫", "row": 6}])
        self.assertEqual([each["id"] for each in out["items"]], [self.LAUNCH])  # 做法也是「看畫面」，但是第 6 列是遊戲動畫的
        alike = "遊戲入口圖：「測試案例-甲」第 6 列的測試內容跟它相同，但那一列的項目名稱不是它；是同一項就不用再加，請測試人員看過"
        self.assertEqual(out["notes"], [alike])  # 可能是測試人員自己加的同一項：不當成加過，但是要說
        for text in ("  已經加過：遊戲動畫（第 6 列）", "提醒：" + alike):
            with self.subTest(text):
                self.assertIn(text, self.printed)
        self.assertEqual(len(self.not_added("「遊戲動畫」已經加過：「測試案例-甲」第 6 列的項目名稱與測試內容跟它相同", self.MOTION, self.LAUNCH)), 1)
        out = self.add(self.LAUNCH)
        self.assertEqual(self.cells(2), {"A7": "6", "B7": "遊戲入口圖", "E7": "看畫面", "F7": "正常顯示", "H7": "PASS", "I7": "全檢表補測"})
        self.assertEqual(out["notes"], [self.NEW_ROWS.format("7"), self.NOT_CHANGED, alike])

    def test_a_row_the_tester_added_by_hand_counts_as_added(self):
        """照分頁最後讀到的內容看，不看是誰寫的：名稱寫在次項目也認得。"""
        self.ready()
        self.have({self.NAME: "pass", self.MOTION: "pass"})
        self.book.set("測試案例-甲", A5="4", B5="補測", C5="廠商名稱", E5=f" {self.COMPARE}\n", F5="名稱相同")
        out = self.listed()
        self.assertEqual((out["added"], [each["id"] for each in out["items"]]), ([{"id": self.NAME, "label": "廠商名稱", "row": 5}], [self.MOTION]))
        self.not_added("「廠商名稱」已經加過：「測試案例-甲」第 5 列", self.NAME)
        self.add(self.MOTION)
        self.assertEqual((self.cells(1)["A6"], self.cells(1)["B6"]), ("5", "遊戲動畫"))

    def test_the_method_is_written_as_the_plan_says_it_now(self):
        """確認以後改過的做法，照現在的寫。{遊戲商} 換成名稱，分行留著，空白的行與多餘的空白去掉。"""
        self.ready()
        self.reword(self.NAME, method={"source": "supplement", "text": "開大廳  \n\n 看{遊戲商}的名稱"}, expect="跟後台的{遊戲商}相同")
        self.have({self.NAME: "pass"})
        self.assertEqual([(each["method"], each["expect"]) for each in self.listed()["items"]], [("開大廳\n看甲的名稱", "跟後台的甲相同")])
        self.assertIn("    測試內容：開大廳 看甲的名稱\n", self.printed)
        self.add(self.NAME)
        self.assertEqual((self.cells(1)["E5"], self.cells(1)["F5"]), ("開大廳\n看甲的名稱", "跟後台的甲相同"))
        self.paste(1)
        self.assertEqual(self.listed()["added"], [{"id": self.NAME, "label": "廠商名稱", "row": 5}])

    def test_results_are_written_the_way_the_tab_writes_them(self):
        """同 results：照分頁裡的寫法；報表類沒有這個功能寫「無此報表」；分頁沒有「無法測試」這種寫法時留空，原因寫出來。"""
        self.ready()
        self.book.set("測試案例-甲", G2="Pass")
        self.reword(self.MOTION, kind="report_field")
        self.have({self.NAME: "pass", self.MOTION: "no_feature", self.LAUNCH: ("cannot_test", "ruled", None)})
        out = self.add(self.NAME, self.MOTION, self.LAUNCH)
        self.assertEqual({cell: value for cell, value in self.cells(1).items() if cell[0] == "H"}, {"H5": "Pass", "H6": "無此報表"})
        blank, = out["rows"][2]["sites"]
        self.assertEqual((blank["state"], blank["value"]), ("cannot_test", ""))
        self.assertRegex(blank["text"], "^無法測試：測試人員裁決；這個分頁沒有「無法測試」這種寫法")
        self.assertEqual(out["notes"][2], f"留空的結果 1 格，還沒有確定的結果：遊戲入口圖 的 示範站（{blank['text']}）")
        self.assertIn("  - 第 7 列，項次 6：遊戲入口圖；示範站 留空（無法測試：測試人員裁決；", self.printed)

    def test_the_other_actions_still_read_the_tab(self):
        """新增的列項次接著編、測試內容與預期結果都有字：之後列移動過，results 重新對每一條 case 時，整個分頁還是讀得出來。"""
        self.ready(whole_form(date="12/01"))
        self.have({self.NAME: "pass", "case/1": "pass"})
        self.add(self.NAME)
        self.paste(1)
        self.book.tabs["32"][1].insert(1, [""] * 9)
        _, cases = self.results()
        self.assertEqual((self.cells(3), cases["conflicts"], self.out["batches"]), ({"H3": "PASS"}, [], [2, 3]))
        for n in (2, 3):
            self.paste(n)
        out = self.fill("layout")
        self.assertEqual((out["done"], out["steps"], out["batches"]), (True, [], []))
        self.assertEqual(self.listed()["added"], [{"id": self.NAME, "label": "廠商名稱", "row": 6}])

    # ---- 不能加的 ----

    def test_only_a_supplement_that_was_tested_can_be_added(self):
        self.ready()
        self.have({self.NAME: "pass", self.BY_CASE: "pass", "case/1": "pass", self.QUESTION: ("answered", None, "是")})
        for name, item, why in (
            ("not_in_the_list", "電子/測試內容/沒有這一項#1", "^--item：這次的清單沒有「電子/測試內容/沒有這一項#1」；識別碼照不給 --item 時列出的寫$"),
            ("a_case", "case/1", "^--item：「case 1 [^」]+」是一條 case，本來就在 test case 分頁，不是全檢表補測的項目$"),
            ("a_question", self.QUESTION, "^--item：「是否有大廳」是事前確認，不是全檢表補測的項目$"),
            ("judged_by_a_case", self.BY_CASE, "^--item：「廠商入口圖」只由 case 判定，不是補測的項目：test case 分頁已經有判定它的 case$"),
            ("never_tested", self.AMOUNT, "^--item：「金額顯示」還不能加：每一站都還沒測過：示範站 沒測：還沒有紀錄$"),
        ):
            with self.subTest(name):
                self.assertEqual(len(self.not_added(why, item)), 1)
        self.assertEqual(len(self.not_added("^--item：「電子/測試內容/廠商名稱#1」寫了 2 次；一項只加一列$", self.NAME, self.NAME)), 1)
        every = self.not_added("金額顯示", self.NAME, self.AMOUNT, "case/1")  # 有一項不行，可以加的那一項也不加；不行的全部列出來
        self.assertEqual([problem[:12] for problem in every], ["--item：「金額顯示", "--item：「case"])
        self.assertEqual(self.add(self.NAME)["batches"], [1])

    def test_an_item_that_left_the_plan_or_has_no_words(self):
        """確認以後做法與預期可以再改：改成空白的加進去，那一列就沒有測試內容或預期結果，之後整個分頁讀不出來。"""
        self.ready()
        self.have({self.NAME: "pass", self.MOTION: "pass", self.LAUNCH: "pass"})
        self.reword(self.NAME, expect=" \n")
        self.reword(self.MOTION, method={"source": "supplement", "text": "\u200b"})
        rewrite(self.s, lambda plan: plan.update(entries=[entry for entry in plan["entries"] if entry["id"] != self.LAUNCH]), "plan.json")
        out = self.listed()
        self.assertEqual((out["items"], [(each["id"], each["why"]) for each in out["left_out"][::2]]),
                         ([], [(item, "計畫沒有寫做法或預期結果：加進去以後，這個分頁會讀不出來") for item in (self.NAME, self.MOTION)]))
        self.not_added("「廠商名稱」還不能加：計畫沒有寫做法或預期結果", self.NAME)
        self.not_added("「遊戲動畫」還不能加：計畫沒有寫做法或預期結果", self.MOTION)
        self.not_added("^--item：計畫裡沒有「遊戲入口圖」這一項$", self.LAUNCH)

    def test_a_provider_without_a_case_tab_and_an_item_of_another_type(self):
        self.ready(providers=[("甲", "電子"), ("丙", "捕魚")])
        self.have({self.NAME: "pass"})
        other = "捕魚/測試內容/廠商名稱#1"
        said = "丙 這次沒有 test case 分頁：補測的項目沒有地方加，結果只填在全檢表"
        out = self.fill("supplements", "--provider", "丙")
        self.assertEqual({key: out[key] for key in ("tab", "read_at", "items", "added", "left_out", "notes", "batches")},
                         {"tab": None, "read_at": None, "items": [], "added": [], "left_out": [], "notes": [said], "batches": []})
        self.assertIn("提醒：" + said, self.printed)
        self.assertEqual(self.stopped("^" + said + "$", "supplements", "--provider", "丙", "--item", other), [said])
        self.not_added("^--item：「廠商名稱」是捕魚的項目，甲 沒有這一項$", other)
        self.stopped("這次沒有「乙」，只有 甲、丙", "supplements", "--provider", "乙")
        self.assertEqual(self.add(self.NAME)["batches"], [1])

    def test_the_rows_below_the_last_case_must_be_blank_and_visible(self):
        self.ready()
        self.have({self.NAME: "pass", self.MOTION: "pass"})
        # 合併的儲存格多蓋住的一列，讀起來跟上一列相同：分頁讀得出來，但是那一列不是空白的。次項目不是要寫的格子，只看要寫的格子就會漏掉
        self.book.set("測試案例-甲", C5="下注")
        self.not_added("最後一條 case（第 4 列）下面的 C5 是「下注」，不是空白的列", self.NAME)
        self.assertEqual(len(self.listed()["items"]), 2)  # 列出不受影響
        self.book.set("測試案例-甲", C5="", A7="")
        self.book.hidden = {"32": (6,)}
        self.not_added("最後一條 case（第 4 列）下面的第 6 列是隱藏的，看不到有沒有內容", self.NAME, self.MOTION)
        self.assertEqual(sorted(self.add(self.NAME)["rows"][0]), ["id", "label", "no", "row", "sites"])  # 只加一列，用不到隱藏的那一列
        self.assertEqual(self.cells(1)["A5"], "4")

    def test_blank_rows_added_below_before_pasting_do_not_matter(self):
        """分頁的列數不夠貼時，測試人員在最下面加空白列：做好的那一批照樣貼得上、核對得過。"""
        self.ready()
        self.have({self.NAME: "pass"})
        self.add(self.NAME)
        self.book.tabs["32"][1] += [[""] * 9 for _ in range(3)]
        self.paste(1)
        self.assertEqual(self.listed()["added"], [{"id": self.NAME, "label": "廠商名稱", "row": 5}])

    def test_a_cell_somebody_fills_meanwhile_is_not_covered(self):
        """讀了以後、貼上以前有人在那一列寫了字：做批次時看的是剛讀的內容；之後核對會指出來，不算寫好。"""
        self.ready()
        self.have({self.NAME: "pass"})
        self.add(self.NAME)
        for cell in self.batch(1)["cells"]:
            put(self.book.tabs["32"][1], cell["row"], cell["col"], cell["value"])
        self.book.set("測試案例-甲", C5="別人寫的")
        r = call("sheet_batch.py", "check", "--session", self.s, "--batch", "1", "--after", self.again("測試案例-甲"))
        self.assertEqual((r.returncode, last_json(r)["problems"]), (1, ["C5：不是這一批要寫的格子，但是變了：現在是「別人寫的」，原本是空白"]))

    def test_a_tab_that_cannot_be_read_as_cases(self):
        """最後一條 case 在哪裡、哪些加過，都要整個分頁讀得出來才知道：列出與加都停下。"""
        self.ready()
        self.have({self.NAME: "pass"})
        for name, cells, back, why in (
            ("words_below_the_cases", {"I5": "備註的字"}, {"I5": ""}, "^「測試案例-甲」分頁：第 5 列：項次空白，但「備註」有字"),
            ("numbers_out_of_order", {"A3": "7"}, {"A3": "2"}, "^「測試案例-甲」分頁：第 3 列：項次是 7，應該是 2"),
            ("columns_moved", {"E1": "預期結果", "F1": "測試內容"}, {"E1": "測試內容", "F1": "預期結果"}, "測試內容、預期結果 不在原本那一欄"),
        ):
            with self.subTest(name):
                self.book.set("測試案例-甲", **cells)
                self.not_added(why, self.NAME)
                self.stopped(why, "supplements", "--provider", "甲")
                self.book.set("測試案例-甲", **back)
        self.book.hidden = {"32": (3,)}  # 中間隱藏了一條 case：項次接不起來
        self.not_added("項次是 3，應該是 2（隱藏的列：第 3 列）", self.NAME)
        self.book.hidden.clear()
        self.assertEqual(self.add(self.NAME)["batches"], [1])

    def test_tabs_and_columns_come_first(self):
        self.ready()
        self.have({self.NAME: "pass"})
        self.again("測試案例-甲")
        self.laid_out(checked_at=None)
        for items in ((), (self.NAME,)):
            with self.subTest(items):
                self.stopped("先執行 fill.py layout", "supplements", "--provider", "甲", *self.items(items))
        self.laid_out()
        rewrite(self.s, lambda state: state["tabs"].pop("cases-甲"), "fill", "layout.json")
        self.stopped("表單還沒有 甲 的 test case 分頁：先執行 fill.py layout", "supplements", "--provider", "甲", "--item", self.NAME)
        self.laid_out()
        self.assertEqual(self.fill("supplements", "--provider", "甲", "--item", self.NAME)["batches"], [1])

    def test_the_tab_was_never_read(self):
        self.ready()
        raw = os.path.join(self.s, "lists", "raw")
        for name in os.listdir(raw):
            if load(raw, name).get("gid") == "32" and load(raw, name)["book_id"] == FORM:
                os.remove(os.path.join(raw, name))
        self.stopped("還沒有讀過「測試案例-甲」分頁（gid 32）", "supplements", "--provider", "甲")

    def test_the_tab_must_be_fresh_and_nobody_else_writing(self):
        """跟 results 用同一組檢查：分頁是 30 分鐘內讀的、上一批核對過、別站沒有在寫。只列出的不看是什麼時候讀的。"""
        import sheet_batch

        self.ready(whole_form(sites=("示範站", "乙站")))
        second = Sites.add_site(self, "乙站")
        self.have({self.NAME: "pass", self.MOTION: "pass"})
        self.again("測試案例-甲")
        with mock.patch("sheet_batch.minutes_since", lambda ts: 31):
            self.stopped("31 分鐘前讀的", "supplements", "--provider", "甲", "--item", self.NAME)
            # 舊的內容先擋下：哪些加過、哪些不能加，不照舊的內容說
            self.assertEqual(len(self.stopped("^lists/raw/again-[0-9]+.json 是 31 分鐘前讀的", "supplements", "--provider", "甲", "--item", self.AMOUNT)), 1)
            self.assertEqual(len(self.fill("supplements", "--provider", "甲")["items"]), 2)
        sheet_batch.new(second, "結果", "32", "測試案例-甲", self.again("測試案例-甲", second), [{"row": 2, "col": 8, "value": "PASS", "about": "說明"}])
        self.not_added("乙站 在同一個分頁的第 1 批還沒有核對", self.NAME)
        self.paste(1, second)
        self.stopped("是 乙站 寫完以前讀的", "supplements", "--provider", "甲", "--item", self.NAME)  # 第一站還沒有重新讀取
        self.assertEqual(self.add(self.NAME)["batches"], [1])
        self.not_added("第 1 批（甲 的補測項目）還沒有核對，不能做下一批", self.MOTION)
        self.paste(1)
        self.assertEqual(self.add(self.MOTION)["batches"], [2])
        self.assertEqual(self.cells(2)["A6"], "5")

    # ---- 好幾站 ----

    def test_every_site_is_written_in_the_same_row_from_the_first_folder(self):
        self.ready(whole_form(sites=("示範站", "乙站")))
        second = Sites.add_site(self, "乙站")
        self.have({self.NAME: "pass", self.MOTION: "pass"})
        self.have({self.NAME: "fail", self.MOTION: self.UNSETTLED}, session=second)
        self.again("測試案例-甲", second)
        for items in ((), (self.NAME,)):  # 只加一次：別站的資料夾連列出都不做
            with self.subTest(items):
                problem, = self.stopped("^補測的項目只加一次，每一站的結果一起寫：在第一站的資料夾做，改用 --session ", "supplements", "--provider", "甲", *self.items(items), session=second)
                self.assertTrue(problem.endswith(" " + self.s.replace(os.sep, "/")), problem)
        sites = self.listed()["items"][1]["sites"]
        self.assertEqual(sites, [{"site": "示範站", "state": "pass", "value": "PASS", "text": "通過"}, {"site": "乙站", "state": "pending_human", "value": "", "text": "待人工確認：無法測試，待確認"}])
        self.assertIn("    示範站：通過；乙站：待人工確認：無法測試，待確認", self.printed)
        out = self.add(self.NAME, self.MOTION)
        self.assertEqual(self.cells(1), {"A5": "4", "B5": "廠商名稱", "E5": self.COMPARE, "F5": "正常顯示", "G5": "PASS", "H5": "FAIL", "I5": "全檢表補測",
                                         "A6": "5", "B6": "遊戲動畫", "E6": "看畫面", "F6": "正常顯示", "G6": "PASS", "I6": "全檢表補測"})
        self.assertEqual(out["rows"][1]["sites"], sites)
        self.assertEqual(out["notes"], [self.NEW_ROWS.format("5、6"), self.NOT_CHANGED, "留空的結果 1 格，還沒有確定的結果：遊戲動畫 的 乙站（待人工確認：無法測試，待確認）"])
        self.paste(1)
        self.assertEqual(len(self.listed()["added"]), 2)

    def test_a_site_with_a_result_needs_its_column(self):
        """有結果卻沒有地方寫的站：停下，先補那一站的欄位。還沒有結果的站沒有東西要寫，不用它的欄。"""
        self.ready()
        second = Sites.add_site(self, "乙站")
        self.have({self.NAME: "pass"})
        self.have({self.NAME: "fail"}, session=second)
        problem, = self.not_added("^「測試案例-甲」分頁沒有 乙站 的欄位，它的結果沒有地方寫：先在 .* 做完 fill.py layout 與 layout-check，重新讀取這個分頁，再執行一次$", self.NAME)
        self.assertIn(second, problem)
        self.have(session=second)
        out = self.add(self.NAME)
        self.assertEqual((self.cells(1)["H5"], out["rows"][0]["sites"][1], out["notes"]),
                         ("PASS", {"site": "乙站", "state": "not_tested", "value": "", "text": "沒測：還沒有紀錄"}, [self.NEW_ROWS.format("5"), self.NOT_CHANGED]))

    def test_the_first_site_needs_its_column_too(self):
        self.ready(whole_form(sites=("丙站", "丁站")))
        self.have({self.NAME: "pass"})
        self.not_added("分頁沒有 示範站 的欄位，它的結果沒有地方寫", self.NAME)
        self.book.set("測試案例-甲", H1="示範站", G1="示範站")
        self.not_added("有 2 欄的表頭都是「示範站」", self.NAME)

    def test_a_site_whose_results_cannot_be_used_is_left_blank_and_said(self):
        """別站的結果現在不能用：那一格留空，原因寫出來，第一站的照樣寫。"""
        import plan_approve

        def other(**how):
            self.ready(whole_form(sites=("示範站", "乙站")))
            second = Sites.add_site(self, "乙站", **how)
            self.have({self.NAME: "pass"})
            self.have({self.NAME: "fail"}, session=second)
            return os.path.basename(second)

        def added():
            out = self.add(self.NAME)
            self.assertEqual({cell: value for cell, value in self.cells(1).items() if cell[0] in "GH"}, {"G5": "PASS"})
            self.assertEqual((len(out["notes"]), out["notes"][2].split("：")[0]), (3, "留空的結果 1 格，還沒有確定的結果"))
            return out["rows"][0]["sites"][1]

        with self.subTest("no_plan"):
            other(plan=False)
            self.assertEqual(added(), {"site": "乙站", "state": None, "value": "", "text": "還沒有計畫"})
        with self.subTest("approval_does_not_match"):
            name = other()
            with mock.patch("plan_approve.approved", lambda session: ["plan_changed"] if os.path.basename(session) == name else []):
                self.assertEqual(added(), {"site": "乙站", "state": None, "value": "", "text": plan_approve.LABELS["plan_changed"]})
        with self.subTest("records_cannot_be_read"):
            self.elsewhere[other()] = ValueError("壞了")
            self.assertEqual(added(), {"site": "乙站", "state": None, "value": "", "text": "紀錄讀不出來（ValueError：壞了）"})
        with self.subTest("provider_not_tested_there"):
            self.elsewhere[other()] = {"providers": {}}
            self.assertEqual(added(), {"site": "乙站", "state": None, "value": "", "text": "沒有測這間遊戲商"})
        with self.subTest("item_not_tested_there"):
            self.elsewhere[other()] = {"providers": {"甲": {"checklist": {}}}}
            self.assertEqual(added(), {"site": "乙站", "state": None, "value": "", "text": "不在這一站的範圍"})

    def test_a_site_that_only_samples_cases_has_no_cell(self):
        cases = [CASES[0], ("其他站抽測", "乙站", "", *CASES[1][3:]), CASES[2]]
        rows = cases_rows(cases, sites=("丙站", "示範站"))
        self.ready({**whole_form(), "32": ("測試案例-甲", rows)}, case_rows=rows)
        second = Sites.add_site(self, "乙站", only=["case/2"])
        self.have({self.NAME: "pass"})
        self.have({self.NAME: "fail"}, session=second)  # 紀錄裡就算有，這一站不填全檢表，也沒有自己的欄
        out = self.add(self.NAME)
        self.assertEqual((out["rows"][0]["sites"][1], out["notes"]), ({"site": "乙站", "state": None, "value": "", "text": "只測指定的 case，沒有測全檢表"}, [self.NEW_ROWS.format("5"), self.NOT_CHANGED]))
        self.assertEqual({cell: value for cell, value in self.cells(1).items() if cell[0] in "GH"}, {"H5": "PASS"})

    # ---- 分頁的樣子不同 ----

    def test_a_tab_without_a_remark_or_a_name_column(self):
        """欄位照表頭找。沒有備註欄就不寫；沒有可以寫項目名稱的欄，名稱寫在測試內容的最前面，之後照樣認得出加過。"""
        bare = [["項次", "測試內容", "預期結果", "示範站"], *([str(n), case[3], case[4], ""] for n, case in enumerate(CASES[:2], 1))]
        self.ready({**whole_form(), "32": ("測試案例-甲", bare)}, case_rows=bare)
        self.have({self.NAME: "pass", self.MOTION: "pass"})
        out = self.add(self.NAME)
        self.assertEqual(self.cells(1), {"A4": "3", "B4": "廠商名稱：" + self.COMPARE, "C4": "正常顯示", "D4": "PASS"})
        self.assertEqual(out["notes"][2:], ["「測試案例-甲」沒有備註欄：沒有寫「全檢表補測」", "「測試案例-甲」沒有主測試項目、次項目、子項目欄：項目名稱寫在測試內容的最前面"])
        self.paste(1)
        out = self.listed()
        self.assertEqual((out["added"], [each["id"] for each in out["items"]]), ([{"id": self.NAME, "label": "廠商名稱", "row": 4}], [self.MOTION]))

    def test_the_name_goes_to_the_first_name_column_there_is(self):
        rows = [["項次", "子項目", "測試內容", "預期結果", "備註", "示範站"], *([str(n), case[2], case[3], case[4], "", ""] for n, case in enumerate(CASES, 1))]
        self.ready({**whole_form(), "32": ("測試案例-甲", rows)}, case_rows=rows)
        self.have({self.NAME: "pass"})
        out = self.add(self.NAME)
        self.assertEqual((self.cells(1), out["notes"]), ({"A5": "4", "B5": "廠商名稱", "C5": self.COMPARE, "D5": "正常顯示", "E5": "全檢表補測", "F5": "PASS"}, [self.NEW_ROWS.format("5"), self.NOT_CHANGED]))

    def test_a_column_added_after_the_list_was_read_is_found_by_its_head(self):
        """清單讀了以後才加的備註欄：照分頁現在的表頭找，寫得到。"""
        rows = cases_rows(CASES, sites=("示範站",))
        short = [row[:7] for row in rows]
        self.ready({**whole_form(), "32": ("測試案例-甲", rows)}, case_rows=short)
        self.have({self.NAME: "pass"})
        self.add(self.NAME)
        self.assertEqual((self.cells(1)["G5"], self.cells(1)["H5"]), ("PASS", "全檢表補測"))

    def test_a_title_above_the_last_cases_is_said(self):
        """最後一條 case 在群組標題下面：新增的列下次會被讀成同一組，要說出來。"""
        rows = cases_rows(CASES, sites=("丙站", "示範站"))
        rows.insert(3, ["維護中", *[""] * 8])
        self.ready({**whole_form(), "32": ("測試案例-甲", rows)}, case_rows=rows)
        self.have({self.NAME: "pass"})
        out = self.add(self.NAME)
        self.assertEqual((self.cells(1)["A6"], out["rows"][0]["row"]), ("4", 6))
        self.assertEqual(out["notes"][2:], ["「測試案例-甲」最後一條 case 在「維護中」這個標題下面，新增的列下次會被讀成同一組：不是的話，請測試人員在新增的列上面加一列標題"])


class WholeWay(unittest.TestCase):
    """命令列、真的確認紀錄、真的結果。"""

    def test_results_and_records_of_a_real_session(self):
        import sheet_layout

        rows = with_cells(checklist([("甲", "PC"), ("甲", "MOBILE")], date=""), C13="0", C14="0", C15="0", C16="0", C17="0", D13="", D14="", D15="", D16="", D17="")
        s, home = std_session(self, book=[{"name": "電子", "gid": "31"}, {"name": "投注紀錄", "gid": "33"}], env_text=NO_CASES_ENV)
        mk_plan(s)
        env, raw = {"CHECKLIST_HOME": home}, os.path.join(s, "lists", "raw")
        r = run("fill.py", "results", "--session", s, "--provider", "甲", env=env)
        self.assertEqual((r.returncode, last_json(r)["problems"]), (2, ["not_approved"]), r.stderr)  # 還沒記下開始：不能填結果（放分頁不用等，見 Create）
        approve(self, s, home)
        fill_all(self, s)
        review_all(self, s)
        put_capture(self, raw, "checklist-now", rows, gid="31")
        put_capture(self, raw, "bets", [HEADS, ["", "", "", "", "", "", "", "", "派彩正確", "0", "0"]], gid="33")
        os.makedirs(os.path.join(s, "fill"), exist_ok=True)
        tabs = {"checklist-電子": {"name": "電子", "gid": "31"}, "bets": {"name": "投注紀錄", "gid": "33"}}
        write_json(os.path.join(s, "fill", "layout.json"), {**sheet_layout.NEW_STATE, "at": "2026-12-29 10:00:00", "checked_at": "2026-12-29 10:05:00", "tabs": tabs})
        r = run("fill.py", "results", "--session", s, "--provider", "甲", env=env)
        self.assertEqual(r.returncode, 0, r.stderr)
        about, = last_json(r)["tabs"]
        self.assertEqual((about["to_write"], [each["label"] for each in about["no_result"]]), (5, ["金額顯示"]))
        self.assertEqual({cell["value"] for cell in load(s, "fill", "batch-1.json")["cells"]}, {"是", "通過"})
        r = run("fill.py", "records", "--session", s, "--file", rows_file(self, record("遊戲一", 測試帳號="member01", 進入時資產="")), env=env)
        found = last_json(r)
        self.assertEqual((r.returncode, found["to_write"], found["batches"], found["conflicts"], found["notes"]), (0, 1, [2], [], []), r.stderr)
        batch = load(s, "fill", "batch-2.json")
        self.assertEqual(([cell["value"] for cell in batch["cells"]], {cell["record"] for cell in batch["cells"]}, [cell["value"] for cell in batch["recomputed"]]),
                         (["2026/12/29 14:01", "member01", "甲", "遊戲一", "30", "15", "985"], {"遊戲一"}, [None, None, None]))
        r = run("fill.py", "records", "--session", s, env=env)
        self.assertEqual((r.returncode, "--file" in last_json(r)["problems"][0]), (2, True))
        r = run("fill.py", "status", "--session", s, env=env)
        found = last_json(r)
        self.assertEqual((r.returncode, found["problems"], found["notes"], found["records"]["filled"]), (0, [], [], 0), r.stderr)

    def test_supplements_of_a_real_session(self):
        """真的計畫、結果與複查：列出補測的項目，加一項進 test case 分頁，核對以後它就是已經加過的。"""
        import sheet_layout

        s, home = std_session(self, book=[{"name": "電子", "gid": "31"}, {"name": "測試案例-甲", "gid": "32"}])
        mk_plan(s)
        env, raw, name = {"CHECKLIST_HOME": home}, os.path.join(s, "lists", "raw"), "電子/測試內容/廠商名稱#1"
        listed = lambda *items: run("fill.py", "supplements", "--session", s, "--provider", "甲", *(arg for item in items for arg in ("--item", item)), env=env)
        rows = cases_rows(CASES)  # 項次到預期結果，G 欄是示範站，H 欄是備註
        put_capture(self, raw, "cases-now", rows, gid="32")
        os.makedirs(os.path.join(s, "fill"), exist_ok=True)
        tabs = {"checklist-電子": {"name": "電子", "gid": "31"}, "cases-甲": {"name": "測試案例-甲", "gid": "32"}}
        write_json(os.path.join(s, "fill", "layout.json"), {**sheet_layout.NEW_STATE, "at": "2026-12-29 10:00:00", "checked_at": "2026-12-29 10:05:00", "tabs": tabs})
        r = listed(name)
        self.assertEqual((r.returncode, last_json(r)["problems"]), (2, ["not_approved"]), r.stderr)  # 計畫還沒確認：不能加
        approve(self, s, home)
        fill_all(self, s)
        r = listed()
        found = last_json(r)
        self.assertEqual((r.returncode, [each["label"] for each in found["items"]], [each["label"] for each in found["left_out"]], found["added"]),
                         (0, ["廠商名稱", "遊戲入口圖", "遊戲動畫"], ["金額顯示"], []), r.stderr)
        self.assertEqual(found["items"][0]["sites"], [{"site": "示範站", "state": "unaudited", "value": "", "text": "待複查"}])  # 測過了，還沒複查：列得出來
        self.assertEqual(found["left_out"][0]["why"], "每一站都還沒測過：示範站 沒測：要在別的站測，另外開一次")
        review_all(self, s)
        found = last_json(listed())
        self.assertEqual(found["items"][0], {"id": name, "label": "廠商名稱", "method": "比對前台顯示的甲名稱與後台的遊戲商名稱", "expect": "正常顯示",
                                             "sites": [{"site": "示範站", "state": "pass", "value": "PASS", "text": "通過"}]})
        self.assertEqual(os.listdir(os.path.join(s, "fill")), ["layout.json"])  # 列出不寫任何東西
        r = listed(name)
        made = last_json(r)
        self.assertEqual((r.returncode, made["batches"], [(each["row"], each["no"]) for each in made["rows"]]), (0, [1], [(5, 4)]), r.stderr)
        new = ["4", "廠商名稱", "", "", "比對前台顯示的甲名稱與後台的遊戲商名稱", "正常顯示", "PASS", "全檢表補測"]
        batch = load(s, "fill", "batch-1.json")
        self.assertEqual(([(cell["row"], cell["col"], cell["value"]) for cell in batch["cells"]], batch["recomputed"]), ([(5, col, text) for col, text in enumerate(new, 1) if text], []))
        self.assertEqual([block["range"] for block in batch["runs"]], ["A5:B5", "E5:H5"])
        put_capture(self, raw, "cases-after", [*rows, new], gid="32")
        r = run("sheet_batch.py", "check", "--session", s, "--batch", "1", "--after", "cases-after", env=env)
        self.assertEqual((r.returncode, last_json(r)["differences"]), (0, []), r.stdout + r.stderr)
        found = last_json(listed())
        self.assertEqual((found["added"], [each["label"] for each in found["items"]]), ([{"id": name, "label": "廠商名稱", "row": 5}], ["遊戲入口圖", "遊戲動畫"]))
        r = listed(name)
        self.assertEqual(r.returncode, 2)
        self.assertRegex(last_json(r)["problems"][0], "^--item：「廠商名稱」已經加過：「測試案例-甲」第 5 列")
        r = run("fill.py", "results", "--session", s, "--provider", "甲", env=env)  # 多了一列以後，原本的 case 照樣填得進去
        cases = last_json(r)["tabs"][1]
        self.assertEqual((r.returncode, cases["tab"], cases["to_write"], cases["conflicts"]), (0, "測試案例-甲", 2, []), r.stderr)

    def test_accept_needs_the_words_of_the_tester(self):
        s, home = std_session(self)
        r = run("fill.py", "layout", "--session", s, "--accept", stdin="", env={"CHECKLIST_HOME": home})
        self.assertEqual(r.returncode, 2)
        self.assertIn("沒有收到測試人員的原話", last_json(r)["problems"][0])
