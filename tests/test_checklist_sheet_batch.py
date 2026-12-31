# -*- coding: utf-8 -*-
"""scripts/checklist 的 sheet_batch.py（做成一批、寫完核對）與 sheet_writer.js（在瀏覽器貼上）測試。

表單與網頁全部是編造的，不連網路。
- Runs、New、Check：直接呼叫函式。每一條規則都有必須擋下與應該通過的樣本；擋下時不寫任何檔。
  公式格（recomputed）三種都有：給了內容的照樣核對；沒有給內容（None）的不比；只提醒（remind）的不同不算沒寫好。
- Commands：用命令列執行。
- WriterJs：用 node 在假的試算表頁面執行寫入腳本，做法跟在瀏覽器裡相同：貼上標記行之間的全部文字，後面接呼叫。
"""

import os, sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from checklist_samples import *  # noqa: E402,F403

GID = "21"
# 全檢表分頁：C 欄是甲的 PC，D 欄是甲的 MOBILE；第 8～12 列是項目，第 13～17 列是統計
ROWS = [row[:2] + ["0", "0"] if n > 12 else row for n, row in enumerate(checklist_rows(ITEMS), 1)]


def cell(position, value, about="說明"):
    """一格：cell("C8", "通過")。"""
    letters, row = re.fullmatch("([A-Z]+)([0-9]+)", position).groups()
    col = 0
    for letter in letters:
        col = col * 26 + ord(letter) - ord("A") + 1
    return {"row": int(row), "col": col, "value": value, "about": about}


def filled(rows, *cells):
    """rows 的複本，cells 寫進去以後的樣子；列、欄不夠就補空白。"""
    rows = [list(row) for row in rows]
    for c in cells:
        rows += [[] for _ in range(c["row"] - len(rows))]
        row = rows[c["row"] - 1]
        row += [""] * (c["col"] - len(row))
        row[c["col"] - 1] = c["value"]
    return rows


RESULTS = [cell(f"C{8 + i}", value, ITEMS[i][0]) for i, value in enumerate(("通過", "通過", "未通過", "通過", "通過"))]
STATS = [cell(f"C{13 + i}", value, label) for i, (label, value) in enumerate((("已測試", "5"), ("通過", "4"), ("未通過", "1"), ("無法測試", "0"), ("無此功能", "0")))]
GOOD = filled(ROWS, *RESULTS, *STATS)  # 五格結果都寫好、統計也重算以後


class Sheet(unittest.TestCase):
    """表單的一個分頁，以及讀它、做一批、核對的捷徑。"""

    def setUp(self):
        self.s, self.home = mk_session(self)

    def read(self, name, rows, *cells, nums=None, gid=GID, book_id="BOOKPROV0001", minutes_ago=0):
        """讀一次分頁（rows 再寫上 cells），存成 lists/raw/<name>.json。"""
        put_capture(self, os.path.join(self.s, "lists", "raw"), name, filled(rows, *cells), nums, book_id, gid)
        if minutes_ago:
            at = time.strftime("%Y-%m-%d %H:%M:%S", time.localtime(time.time() - minutes_ago * 60))
            rewrite(self.s, lambda capture: capture.update(captured_at=at), "lists", "raw", name + ".json")
        return name

    def new(self, cells=RESULTS, recomputed=(), before=None, gid=GID, **kw):
        """用讀好的 before 做一批；沒給就先讀分頁。"""
        import sheet_batch

        before = before or self.read("before", kw.pop("rows", ROWS), gid=gid, **kw)
        return sheet_batch.new(self.s, "全檢表結果", gid, "電子", before, cells, recomputed)

    def check(self, *cells, rows=ROWS, n=1, quote=None, name="after", **kw):
        """分頁變成 rows 再寫上 cells 以後，重新讀取並核對。"""
        import sheet_batch

        return sheet_batch.check(self.s, n, self.read(name, rows, *cells, **kw), quote)

    def refused(self, why, do, *args, **kw):
        """必須擋下，說明要有 why，而且 fill/ 裡的檔案沒有變；回傳各條說明。"""
        import common

        before = self.files()
        with self.assertRaisesRegex(common.Refused, why) as caught:
            do(*args, **kw)
        self.assertEqual(self.files(), before)
        return caught.exception.args

    def files(self):
        """fill/ 裡每個檔案的內容。"""
        folder = os.path.join(self.s, "fill")
        return {name: read_text(os.path.join(folder, name)) for name in sorted(os.listdir(folder))} if os.path.isdir(folder) else {}

    def log(self):
        return jsonl(self.s, "fill", "log.jsonl")

    def batch_file(self, n=1):
        return load(self.s, "fill", f"batch-{n}.json")

    def waiting(self):
        """還沒核對的批次編號。"""
        import sheet_batch

        return [batch["n"] for batch in sheet_batch.unchecked(self.s)]


class Runs(unittest.TestCase):
    def runs(self, *cells):
        import sheet_batch

        return sheet_batch.runs_of(cells)

    def test_adjacent_cells_become_one_rectangle_of_at_most_60_cells(self):
        for name, places, want in (
            ("one_cell", ["F12"], ["F12"]),
            ("a_column", ["C8", "C9", "C10"], ["C8:C10"]),
            ("a_gap_in_the_column", ["C8", "C9", "C11"], ["C8:C9", "C11"]),
            ("a_gap_in_the_row", ["A1", "B1", "D1"], ["A1:B1", "D1"]),
            ("in_any_order", ["B2", "A1", "A2", "B1"], ["A1:B2"]),
            ("rows_of_different_width", ["A1", "B1", "A2"], ["A1:B1", "A2"]),
            ("two_columns_apart", ["C8", "E8", "C9", "E9"], ["C8:C9", "E8:E9"]),
            ("one_down_and_one_right", ["C8", "D9"], ["C8", "D9"]),
            ("from_top_to_bottom", ["A1", "B1", "A2", "A3", "B3"], ["A1:B1", "A2", "A3:B3"]),
            ("after_column_z", ["Z1", "AA1"], ["Z1:AA1"]),
            ("a_long_column", [f"C{row}" for row in range(1, 76)], ["C1:C60", "C61:C75"]),
            ("a_wide_block", [f"{col}{row}" for row in range(41, 61) for col in "ABCDEFGH"], ["A41:H47", "A48:H54", "A55:H60"]),
            ("a_wide_row", [f"{first}{col}1" for first in ("", "A", "B") for col in "ABCDEFGHIJKLMNOPQRSTUVWXYZ"], ["A1:BH1", "BI1:BZ1"]),
        ):
            with self.subTest(name):
                runs = self.runs(*(cell(position, "甲") for position in places))
                self.assertEqual([run["range"] for run in runs], want)
                self.assertEqual(sum(len(row) for run in runs for row in run["values"]), len(places))

    def test_values_stay_with_their_cells(self):
        self.assertEqual(self.runs(cell("B2", "乙2"), cell("A2", "甲2"), cell("A1", "甲1"), cell("B1", "乙1")), [{"range": "A1:B2", "values": [["甲1", "乙1"], ["甲2", "乙2"]], "was": None}])

    def test_cells_to_clear_are_blocks_of_their_own(self):
        """整欄空白的內容貼上去會少清一欄，所以清空不能跟貼上放在同一塊。"""
        cells = [{**cell(position, value), "was": was} if was else cell(position, value)
                 for position, value, was in (("A1", "新", "舊"), ("B1", "", "乙"), ("A2", "", "丙"), ("B2", "", "丁"), ("A3", "戊", None), ("A4", "己", "庚"))]
        self.assertEqual(self.runs(*cells), [{"range": "A1", "values": [["新"]], "was": [["舊"]]}, {"range": "A3:A4", "values": [["戊"], ["己"]], "was": [[""], ["庚"]]},
                                             {"range": "B1", "values": [[""]], "was": [["乙"]]}, {"range": "A2:B2", "values": [["", ""]], "was": [["丙", "丁"]]}])

    def test_text_the_sheet_would_change_is_typed_with_a_quote(self):
        for value, typed in (("=A1", "'=A1"), ("+1 局", "'+1 局"), ("-5 分", "'-5 分"), ("@甲", "'@甲"), ("'Spin' 沒有翻譯", "''Spin' 沒有翻譯"), ('"Spin" 沒有翻譯', "'\"Spin\" 沒有翻譯"),
                             ("-", "'-"), ("-007", "'-007"), ("007", "'007"), ("00.5", "'00.5"),
                             ("-5", "-5"), ("-0.5", "-0.5"), ("0", "0"), ("0.5", "0.5"), ("1234.5", "1234.5"), ("08:30", "08:30"), ("12/28", "12/28"), ("007 遊戲", "007 遊戲"), ("甲=乙", "甲=乙"),
                             ("=A1\n第二行", "'=A1\n第二行"), ("第一行\n=A1", "第一行\n=A1"), ("5\n6", "5\n6")):
            with self.subTest(value):
                self.assertEqual(self.runs(cell("F1", value))[0]["values"], [[typed]])


class New(Sheet):
    def test_what_a_batch_holds(self):
        batch = self.new(recomputed=STATS)
        self.assertEqual((batch, list(self.files())), (load(self.s, "fill", "batch-1.json"), ["batch-1.json", "before-1.json"]))
        self.assertEqual(batch["runs"], [{"range": "C8:C12", "values": [["通過"], ["通過"], ["未通過"], ["通過"], ["通過"]], "was": None}])
        self.assertEqual((batch["n"], batch["purpose"], batch["book_id"], batch["gid"], batch["tab"]), (1, "全檢表結果", "BOOKPROV0001", GID, "電子"))
        self.assertEqual((batch["cells"], batch["recomputed"]), (RESULTS, STATS))
        self.assertEqual(load(self.s, "fill", "before-1.json"), load(self.s, "lists", "raw", "before.json"))

    def test_cells_that_already_have_the_content_are_not_written_again(self):
        rows = filled(ROWS, cell("C8", "通過"), cell("C9", "通過 \u200b"), cell("E1", "1,234.50"))
        batch = self.new([*RESULTS, cell("E1", "1234.5")], rows=rows)
        self.assertEqual(([run["range"] for run in batch["runs"]], batch["cells"]), (["C10:C12"], RESULTS[2:]))

    def test_nothing_left_to_write_makes_no_batch(self):
        self.assertIsNone(self.new(rows=GOOD))
        self.assertIsNone(self.new([]))
        self.assertEqual(self.files(), {})

    def test_cells_put_in_by_hand_are_a_batch_of_their_own(self):
        """沒有要貼上的，但有寫完要顯示內容的格子（只補 Bug 的圖片）：照樣做一批，才核對得到。只有公式、只提醒的，或已經是那個內容的，不做。"""
        picture, formula = cell("F1", "甲_04.png\n甲_04_2.png", "第 4 號的圖片"), cell("C13", None, "公式")
        for name, given, rows in (("formula", [formula], ROWS), ("only_reminds", [{**each, "remind": True} for each in STATS], ROWS), ("already_there", [picture], filled(ROWS, picture))):
            with self.subTest(name):
                self.assertIsNone(self.new([], recomputed=given, rows=rows))
                self.assertEqual(self.files(), {})
        batch = self.new([], recomputed=[picture, formula], rows=filled(ROWS, cell("F1", "甲_04.png")))
        self.assertEqual((batch["n"], batch["cells"], batch["runs"], batch["recomputed"]), (1, [], [], [picture, formula]))
        self.assertEqual(self.waiting(), [1])

    def test_cells_may_come_from_a_generator(self):
        self.assertEqual(self.new(c for c in RESULTS)["cells"], RESULTS)

    def test_cells_with_other_content_are_all_listed(self):
        problems = self.refused("", self.new, rows=filled(ROWS, cell("C8", "未通過"), cell("C9", "通過"), cell("C11", "7")))
        self.assertEqual(len(problems), 2)
        self.assertIn("C8（廠商入口圖）：已經寫「未通過」，跟要寫的「通過」不同", problems[0])
        self.assertIn("C11（金額顯示）：已經寫「7」", problems[1])

    def test_content_that_is_named_can_be_replaced_or_cleared(self):
        old = filled(ROWS, cell("C8", "未通過"), cell("C9", "FAIL"), cell("C10", "1,234.50"), cell("C12", "舊的\n兩行"))
        cells = [{**cell("C8", "通過"), "was": "未通過"}, {**cell("C9", ""), "was": "FAIL"}, {**cell("C10", "7"), "was": "1234.5"}, {**cell("C11", "通過"), "was": "未通過"},
                 {**cell("C12", "新的"), "was": "舊的\n兩行"}, {**cell("D8", ""), "was": "PASS"}, {**cell("A9", ITEMS[1][0]), "was": "別的"}]
        batch = self.new(cells, rows=old)
        self.assertEqual(batch["cells"], [cells[0], cells[1], {**cells[2], "was": "1,234.50"}, cell("C11", "通過"), {**cells[4], "was": "舊的 兩行"}])
        self.assertEqual([(run["range"], run["was"]) for run in batch["runs"]], [("C8", [["未通過"]]), ("C10:C12", [["1,234.50"], [""], ["舊的 兩行"]]), ("C9", [["FAIL"]])])

    def test_content_that_changed_since_is_not_replaced(self):
        problems = self.refused("", self.new, [{**cell("C8", "通過"), "was": "未通過"}, {**cell("C9", ""), "was": "FAIL"}, {**cell("C10", "甲/乙"), "was": "甲"}],
                                rows=filled(ROWS, cell("C8", "無此功能"), cell("C9", "PASS"), cell("C10", "甲")))
        self.assertEqual([(p[:2], "不是原本的「" in p) for p in problems], [("C8", True), ("C9", True)])
        self.assertIn("現在是「無此功能」，不是原本的「未通過」，不會換掉", problems[0])

    def test_what_was_there_must_be_text(self):
        for was in ("", " \u200b", None, 5):
            with self.subTest(repr(was)):
                self.assertEqual(len(self.refused(r"C8（說明）：was 是原本寫什麼", self.new, [{**cell("C8", "通過"), "was": was}], rows=filled(ROWS, cell("C8", "未通過")))), 1)

    def test_content_that_only_looks_like_the_same_number_is_not_the_same(self):
        self.refused("已經寫「7」", self.new, [cell("F1", "007")], rows=filled(ROWS, cell("F1", "7")))

    def test_value_must_be_text_without_blank_lines_or_extra_spaces(self):
        for value in ("", " ", "第一行\n\n第三行", "第一行\n", "\n第二行", "第一行 \n第二行", "第一行\r\n第二行", "甲\t乙", "甲  乙", " 甲", "甲\u200b", None, 5):
            with self.subTest(repr(value)):
                self.refused(r"F1（說明）：要是文字", self.new, [cell("F1", value)])
                self.assertEqual(len(self.refused(r"C3（說明）：要是文字", self.new, [cell("C3", value)])), 1)  # C3 已經有內容
                if value is not None:  # 公式格可以不給內容，見 test_a_formula_cell_may_come_without_content
                    self.refused(r"C13（說明）：要是文字", self.new, recomputed=[cell("C13", value)])

    def test_a_cell_can_be_listed_only_once(self):
        self.refused(r"C8（廠商入口圖、說明）：同一格列了 2 次", self.new, [*RESULTS, cell("C8", "通過")])

    def test_a_formula_cell_cannot_be_written(self):
        self.refused(r"C13（說明、已測試）：同一格列了 2 次", self.new, [cell("C13", "0")], recomputed=STATS)
        self.refused(r"C13（說明、公式）：同一格列了 2 次", self.new, [cell("C13", "0")], recomputed=[cell("C13", None, "公式")])  # 沒有給內容的也一樣

    def test_a_formula_cell_may_come_without_content(self):
        """原本擋下、現在通過：表單自己算的公式格，程式不算它應該顯示什麼，value 是 None。要寫的格子（cells）還是一定要有內容。"""
        formulas = [cell(f"C{row}", None, "公式") for row in (13, 14)]
        batch = self.new(recomputed=formulas)
        self.assertEqual((batch["cells"], batch["recomputed"]), (RESULTS, formulas))
        self.assertEqual(load(self.s, "fill", "batch-1.json")["recomputed"], formulas)
        self.refused(r"F1（說明）：要是文字", self.new, [cell("F1", None)], recomputed=formulas, gid="99")
        self.refused(r"C13（公式）：was 是原本寫什麼", self.new, recomputed=[{**formulas[0], "was": ""}], gid="99")

    def test_hidden_rows_cannot_be_written_or_checked(self):
        kw = dict(rows=ROWS[:8] + ROWS[9:], nums=[n for n in range(1, 18) if n != 9])
        self.refused("C9（廠商名稱）：第 9 列是隱藏的", self.new, **kw)
        self.refused("C9（說明）：第 9 列是隱藏的", self.new, RESULTS[2:], recomputed=[cell("C9", "5")], **kw)
        self.refused("C9（公式）：第 9 列是隱藏的", self.new, RESULTS[2:], recomputed=[cell("C9", None, "公式")], **kw)
        self.assertEqual(self.new(RESULTS[2:], recomputed=STATS, **kw)["n"], 1)

    def test_only_this_book_and_this_tab(self):
        self.refused("另一個分頁", self.new, book_id="BOOKTMPL0001")  # 公版的同一個分頁
        self.refused("另一個分頁", self.new, before=self.read("another", ROWS, gid="99"))
        self.refused("missing.json", self.new, before="missing")

    def test_tab_must_have_been_read_within_30_minutes(self):
        self.refused("31 分鐘前讀的", self.new, minutes_ago=31)
        self.assertEqual(self.new(minutes_ago=29)["n"], 1)

    def test_every_problem_is_listed_at_once(self):
        problems = self.refused("", self.new, [*RESULTS, cell("C9", "通過"), cell("E1", "")], rows=filled(ROWS, cell("C8", "未通過")))
        self.assertEqual(sorted(p[:2] for p in problems), ["C8", "C9", "E1"])

    def test_the_batch_before_must_be_checked_first(self):
        self.new(RESULTS[:2])
        self.refused(r"第 1 批（全檢表結果）還沒有核對.*show --batch 1.*check --batch 1.*drop --batch 1", self.new)  # 還沒寫
        self.refused("第 1 批", self.new, rows=filled(ROWS, *RESULTS[:2]))  # 寫了，還沒核對
        self.refused("第 1 批", self.new, rows=GOOD)  # 已經沒有要寫的，還是要先核對
        self.assertEqual(self.new([cell("A1", "甲")], rows=[["", "別的分頁"]], gid="99")["n"], 2)
        self.assertEqual(self.waiting(), [1, 2])
        self.check(*RESULTS[:2])
        self.assertEqual((self.new(before="after")["n"], self.waiting()), (3, [2, 3]))

    def test_content_read_before_the_last_check_is_too_old(self):
        self.new(RESULTS[:2])
        self.read("old", ROWS, minutes_ago=5)
        self.read("old-99", ROWS, minutes_ago=5, gid="99")
        self.check(*RESULTS[:2])
        self.refused("上一批核對之前讀的", self.new, before="old")
        self.assertEqual(self.new(before="old-99", gid="99")["n"], 2)
        self.assertEqual(self.new(before="after")["cells"], RESULTS[2:])

    def test_number_of_a_finished_batch_is_not_used_again(self):
        self.new(RESULTS[:2])
        self.check(*RESULTS[:2])
        for name in ("batch-1.json", "before-1.json"):
            os.unlink(os.path.join(self.s, "fill", name))
        self.assertEqual((self.new(before="after")["n"], self.waiting()), (2, [2]))

    def test_saving_that_stops_halfway_leaves_no_batch(self):
        """只存了批次、沒有存寫之前的內容：貼上以後就沒辦法核對。"""
        self.read("before", ROWS)
        rename, renamed = os.replace, []

        def only_one(source, target):
            if renamed:
                raise OSError(28, "磁碟已滿", target)
            renamed.append(target)
            rename(source, target)

        with mock.patch("os.replace", side_effect=only_one), self.assertRaises(OSError):
            self.new(before="before")
        self.assertEqual((len(self.files()), self.waiting()), (1, []))
        self.assertEqual(self.new(before="before")["n"], 1)

    def test_folder_name_with_brackets(self):
        renamed = os.path.join(temp_dir(self), "[甲] 回歸")
        shutil.copytree(self.s, renamed)
        self.s = renamed
        self.new()
        self.check(*RESULTS)
        self.assertEqual(self.new(STATS, rows=ROWS[:12])["n"], 2)


class Check(Sheet):
    def test_exactly_what_was_planned_passes_and_is_logged(self):
        self.new(recomputed=STATS)
        self.assertEqual(self.waiting(), [1])
        record = self.check(rows=GOOD)
        self.assertEqual((self.log(), self.waiting()), ([record], []))
        self.assertEqual({key: record[key] for key in ("batch", "gid", "after", "differences", "not_written", "hidden_rows", "not_compared", "notes", "quote")},
                         {"batch": 1, "gid": GID, "after": "after", "differences": [], "not_written": [], "hidden_rows": [], "not_compared": [], "notes": [], "quote": None})

    def test_six_cells_in_six_different_rows(self):
        cells = [cell(f"C{row}", "通過") for row in (1, 3, 5, 7, 9, 11)]
        rows = [["", "", "", str(n)] for n in range(12)]
        self.new(cells, rows=rows)
        self.assertEqual(self.check(*cells, rows=rows)["differences"], [])

    def test_content_replaced_or_cleared(self):
        old = filled(ROWS, cell("C8", "未通過"), cell("C9", "FAIL"))
        done = [{**cell("C8", "通過"), "was": "未通過"}, {**cell("C9", ""), "was": "FAIL"}, cell("C10", "通過")]
        for gid, (cells, want) in enumerate(((done, []),
                                             ([done[0], cell("C10", "通過")], ["C9（說明）：應該是空白，現在是「FAIL」，原本是「FAIL」"]),
                                             (done[1:], ["C8（說明）：應該是「通過」，現在是「未通過」，原本是「未通過」"]),
                                             ([cell("C8", ""), *done[1:]], ["C8（說明）：應該是「通過」，現在是空白，原本是「未通過」"])), 100):
            with self.subTest(want):
                n = self.new(done, rows=old, gid=str(gid))["n"]
                self.assertEqual(self.check(*cells, rows=old, n=n, gid=str(gid))["differences"], want)

    def test_rows_added_below_the_last_one(self):
        rows = [["編號", "說明"], ["1", "舊的"]]
        cells = [cell("A3", "2"), cell("B3", "新的"), cell("A4", "3"), cell("B4", "=新的")]
        self.new(cells, rows=rows)
        self.assertEqual(self.check(*cells, rows=rows)["differences"], [])

    def test_a_cell_with_several_lines(self):
        text = "金額多扣 0.10\n注單號：A1\n下注帳號 member01"
        for gid, (shown, passes) in enumerate(((text, True), (text.replace("\n", " "), True), ("金額多扣 0.10\n注單號：A1", False), (text.replace("\n", ""), False)), 100):
            with self.subTest(shown):
                n = self.new([cell("F1", text), cell("F2", "甲")], gid=str(gid))["n"]
                record = self.check(cell("F1", shown), cell("F2", "甲"), n=n, gid=str(gid))
                self.assertEqual(record["not_written"], [] if passes else ["F1"])
                self.assertTrue(passes or record["differences"][0].startswith("F1（說明）：應該是「金額多扣 0.10 注單號：A1 下注帳號 member01」，現在是「"))
        self.assertIsNone(self.new([cell("F1", text)], rows=filled(ROWS, cell("F1", text)), gid="200"))
        self.refused("F1（說明）：已經寫「別的」，跟要寫的「金額多扣 0.10 注單號：A1 下注帳號 member01」不同", self.new, [cell("F1", text)], rows=filled(ROWS, cell("F1", "別的")), gid="201")

    def test_the_same_number_shown_another_way_passes(self):
        for gid, (value, shown, passes) in enumerate((("1234.5", "1,234.50", True), ("1234.5", "NT$1,234.5", True), ("5", "5", True), ("-5", "-5.00", True), ("1234.5", "1,234.51", False),
                                                      ("007", "7", False), ("12/28", "2026/12/28", False), ("5", "5 分", False), ("0", "", False),
                                                      ("2026/12/30 00:03", "2026/12/30 0:03", True), ("2026/12/30 09:59", "2026/12/30 9:59", True), ("2026/12/30 00:03", "2026/12/30 0:04", False),
                                                      ("2026/12/30 10:03", "2026/12/30 1:03", False)), 100):
            with self.subTest(f"{value} → {shown}"):
                n = self.new([cell("F1", value), cell("F2", "甲")], gid=str(gid))["n"]
                self.assertEqual(self.check(cell("F1", shown), cell("F2", "甲"), n=n, gid=str(gid))["not_written"], [] if passes else ["F1"])

    def test_red_samples_say_what_is_wrong_and_are_not_logged(self):
        self.new(recomputed=STATS)
        for name, cells, rows, want in (
            ("wrong_value", [cell("C10", "通過")], GOOD, ["C10（遊戲入口圖）：應該是「未通過」，現在是「通過」，原本是空白"]),
            ("one_cell_missing", [cell("C12", "")], GOOD, ["C12（遊戲動畫）：應該是「通過」，現在是空白，原本是空白"]),
            ("one_row_lower", [*STATS, *({**c, "row": c["row"] + 1} for c in RESULTS[:-1])], ROWS,
             ["C8（廠商入口圖）：應該是「通過」，現在是空白，原本是空白", "C10（遊戲入口圖）：應該是「未通過」，現在是「通過」，原本是空白", "C11（金額顯示）：應該是「通過」，現在是「未通過」，原本是空白"]),
            ("mobile_column", [cell("D8", "通過")], GOOD, ["D8：不是這一批要寫的格子，但是變了：現在是「通過」，原本是空白"]),
            ("statistics_not_recomputed", [cell("C14", "0")], GOOD, ["C14（通過）：應該是「4」，現在是「0」，原本是「0」"]),
            ("statistics_of_mobile", [cell("D13", "1")], GOOD, ["D13：不是這一批要寫的格子，但是變了：現在是「1」，原本是「0」"]),
            ("text_replaced", [cell("A9", "別的項目")], GOOD, ["A9：不是這一批要寫的格子，但是變了：現在是「別的項目」，原本是「廠商名稱」"]),
            ("text_removed", [cell("C3", "")], GOOD, ["C3：不是這一批要寫的格子，但是變了：現在是空白，原本是「甲」"]),
            ("text_below_the_table", [cell("A30", "C8")], GOOD, ["A30：不是這一批要寫的格子，但是變了：現在是「C8」，原本是空白"]),
        ):
            with self.subTest(name):
                record = self.check(*cells, rows=rows)
                self.assertEqual((record["differences"], self.log(), self.waiting()), (want, [], [1]))
                self.assertEqual(record["not_written"], [line.partition("（")[0] for line in want if "應該是" in line])  # 這裡的統計給了內容，沒有顯示也算沒寫好
        self.assertEqual(self.check(rows=GOOD)["differences"], [])

    def test_formula_cells_without_content_are_not_compared(self):
        """沒有給內容的公式格：寫完以後顯示什麼都不算不同，紀錄裡說出哪幾格沒有比。其他的格子照樣核對。"""
        formulas = [cell(f"C{row}", None, "公式") for row in (13, 14, 15)]
        for name, cells, want in (
            ("recalculated", [*RESULTS, cell("C13", "5"), cell("C14", "派彩錯誤"), cell("C15", "")], []),
            ("not_recalculated", RESULTS, []),
            ("a_formula_that_was_not_listed", [*RESULTS, cell("C13", "5"), cell("C16", "9")], ["C16：不是這一批要寫的格子，但是變了：現在是「9」，原本是「0」"]),
            ("a_cell_of_the_batch_is_missing", [*RESULTS[1:], cell("C13", "4")], ["C8（廠商入口圖）：應該是「通過」，現在是空白，原本是空白"]),
            ("a_cell_beside_it", [*RESULTS, cell("D13", "5")], ["D13：不是這一批要寫的格子，但是變了：現在是「5」，原本是「0」"]),
        ):
            with self.subTest(name):
                self.setUp()
                self.new(recomputed=formulas)
                record = self.check(*cells)
                self.assertEqual((record["differences"], record["not_compared"], record["notes"]), (want, ["C13", "C14", "C15"], []))
                self.assertEqual((self.log(), self.waiting()), ([], [1]) if want else ([record], []))

    def test_cells_that_only_remind(self):
        """原本擋下、現在通過：全檢表的統計跟算出來的不同，只提醒，這一批照樣算寫好。沒有 remind 的照舊擋下（test_red_samples 的 statistics_not_recomputed）。"""
        soft = [{**each, "remind": True} for each in STATS]
        self.new(recomputed=soft)
        self.assertEqual(self.batch_file()["recomputed"], soft)
        record = self.check(*RESULTS)  # 結果都寫了，統計還是 0
        self.assertEqual(record["notes"], ["C13（已測試）：算出來是「5」，現在是「0」，原本是「0」", "C14（通過）：算出來是「4」，現在是「0」，原本是「0」",
                                           "C15（未通過）：算出來是「1」，現在是「0」，原本是「0」"])
        self.assertEqual((record["differences"], record["not_written"], record["not_compared"], self.log(), self.waiting()), ([], [], [], [record], []))

    def test_no_reminder_when_the_numbers_are_right_or_the_batch_is_not_written(self):
        soft = [{**each, "remind": True} for each in STATS]
        for name, cells, rows, differences, not_written in (
            ("recalculated", [], GOOD, [], []),
            ("shown_another_way", [cell("C13", "5.00")], GOOD, [], []),
            ("nothing_written", [], ROWS, None, ["C8", "C9", "C10", "C11", "C12"]),
            ("one_cell_missing", RESULTS[1:], ROWS, ["C8（廠商入口圖）：應該是「通過」，現在是空白，原本是空白"], ["C8"]),  # 統計也不對，但是先把格子寫好
        ):
            with self.subTest(name):
                self.setUp()
                self.new(recomputed=soft)
                record = self.check(*cells, rows=rows)
                self.assertEqual((record["notes"], record["not_written"]), ([], not_written))
                self.assertEqual(record["differences"], [mock.ANY] if differences is None else differences)
        self.setUp()
        self.new(recomputed=soft)  # 別的格子變了還是不算寫好；這一批的格子都寫了，提醒照列
        record = self.check(*RESULTS, cell("D8", "通過"))
        self.assertEqual((len(record["differences"]), len(record["notes"]), self.waiting()), (1, 3, [1]))

    def test_an_item_that_was_not_tested_must_stay_blank(self):
        self.new(RESULTS[:4])
        self.assertEqual(self.check(*RESULTS)["differences"], ["C12：不是這一批要寫的格子，但是變了：現在是「通過」，原本是空白"])

    def test_nothing_written_is_said_once(self):
        self.new(recomputed=STATS)
        record = self.check()
        self.assertEqual((len(record["differences"]), record["not_written"], self.log()), (1, ["C8", "C9", "C10", "C11", "C12", "C13", "C14", "C15"], []))
        self.assertIn("一格都沒有寫進去", record["differences"][0])

    def test_cells_put_in_by_hand(self):
        """圖片格不是貼上的：沒有放、放錯都不算寫好，紀錄也寫得出是哪一格。"""
        picture = cell("F1", "甲_04.png\n甲_04_2.png", "第 4 號的圖片")
        rows = filled(ROWS, cell("F1", "甲_04.png"))
        self.new([], recomputed=[picture], rows=rows)
        record = self.check(rows=rows)
        self.assertEqual((len(record["differences"]), record["not_written"], self.log(), self.waiting()), (1, ["F1"], [], [1]))
        self.assertIn("一格都沒有寫進去", record["differences"][0])
        record = self.check(cell("F1", "甲_04.png\n甲_05.png"), rows=rows)
        self.assertEqual((record["differences"], record["not_written"]), (["F1（第 4 號的圖片）：應該是「甲_04.png 甲_04_2.png」，現在是「甲_04.png 甲_05.png」，原本是「甲_04.png」"], ["F1"]))
        record = self.check(rows=[["多出來的一列"], *rows])
        self.assertEqual((record["differences"][0], self.waiting()), ("第 1 列（第 4 號的圖片）的內容，現在在第 2 列：有人增加、刪除或移動了列，這一批不要再貼", [1]))
        record = self.check(picture, rows=rows)
        self.assertEqual((record["differences"], record["not_written"], self.log(), self.waiting()), ([], [], [record], []))

    def test_cells_put_in_by_hand_together_with_others(self):
        """跟要貼的格子在同一批，圖片沒有放、測試人員說明過的，或整批不寫了：紀錄也要看得出圖片沒有放。"""
        import sheet_batch

        picture = cell("F1", "甲_04.png", "第 4 號的圖片")
        self.new([cell("F2", "甲")], recomputed=[picture])
        self.assertEqual(self.check(cell("F2", "甲"), quote="圖我自己放")["not_written"], ["F1"])
        self.new([cell("F3", "乙")], recomputed=[picture])
        self.assertEqual(sheet_batch.drop(self.s, 2, self.read("now", ROWS))["not_written"], ["F3", "F1"])

    def test_a_row_inserted_by_someone_does_not_print_the_whole_tab(self):
        rows = [[f"項目{n}", f"說明{n}", ""] for n in range(1, 41)]
        self.new([cell("C1", "通過")], rows=rows)
        found = self.check(rows=[["多出來的一列"], *filled(rows, cell("C1", "通過"))])["differences"]
        self.assertEqual(len(found), 1 + 1 + 30 + 1)
        self.assertIn("第 1 列（說明）的內容，現在在第 2 列", found[0])
        self.assertIn("還有 53 格也變了", found[-1])  # A 欄 41 格、B 欄 41 格、C2，減去列出的 30 格

    def test_rows_or_columns_that_moved_are_said_first(self):
        """寫之前有人增加、刪除、移動了列或欄：結果會落在別的項目，第一條就要說，不能只列出一大堆不同的格子。"""
        above, below = ROWS[:7], ROWS[7:]
        column = [row[:2] + [""] + row[2:] for row in ROWS]
        swapped = [*ROWS[:7], ROWS[8], ROWS[7], *ROWS[9:]]
        for name, rows, want in (
            ("inserted", [*above, ["新加的項目", "說明"], *below], "第 8 列（廠商入口圖）的內容，現在在第 9 列"),
            ("deleted", [*ROWS[:5], *ROWS[6:]], "第 8 列（廠商入口圖）的內容，現在在第 7 列"),
            ("deleted_one_of_these", [*ROWS[:7], *ROWS[8:]], "第 8 列（廠商入口圖）現在是原本第 9 列的內容"),
            ("sorted", swapped, "第 8 列（廠商入口圖）的內容，現在在第 9 列"),
            ("column", column, "第 C 欄（廠商入口圖）的內容，現在在第 D 欄"),
        ):
            with self.subTest(name):
                self.setUp()
                self.new()
                found = self.check(*RESULTS, rows=rows)["differences"]
                self.assertIn(want, found[0])
                self.assertIn("這一批不要再貼", found[0])
        twice = [*above, ROWS[7], ROWS[7], *ROWS[9:]]  # 第 8、9 列本來就一樣
        edited = [ITEMS[0][0], "改過的說明"]
        for name, before, rows in (("typo_fixed", ROWS, [*above, edited, *ROWS[8:]]), ("row_below", ROWS, [*ROWS, ["新加的項目", "說明"]]), ("row_copied", ROWS, [*ROWS, ROWS[7]]),
                                   ("one_of_two_alike", twice, [*above, edited, ROWS[7], *ROWS[9:]])):
            with self.subTest(name):
                self.setUp()
                self.new(rows=before)
                found = self.check(*RESULTS, rows=rows)["differences"]
                self.assertTrue(found and not any("不要再貼" in line for line in found), found)

    def test_results_on_another_item_cannot_be_accepted(self):
        moved = [*ROWS[:7], ["新加的項目", "說明"], *ROWS[7:]]
        placed_right = [{**each, "row": each["row"] + 1} for each in RESULTS]
        self.new()
        self.assertIn("C8、C10、C11 寫到別的項目了", self.check(*RESULTS, rows=moved)["differences"][1])  # 其他幾格剛好跟下一項的結果相同
        self.refused("C8.*寫到別的項目.*復原", self.check, *RESULTS, rows=moved, quote="我加了一列")
        self.assertEqual(self.waiting(), [1])
        # 復原了；C8 是測試人員自己替新的那一項填的
        self.assertEqual(self.check(cell("C8", "無此功能"), rows=moved, quote="我加了一列")["not_written"], [f"C{n}" for n in range(8, 13)])
        self.setUp()
        self.new()
        self.check(*placed_right, rows=moved, quote="貼好以後我才加了一列")  # 結果跟著項目一起往下移，沒有寫錯
        self.assertEqual(self.waiting(), [])

    def test_content_that_moved_along_with_another_item_is_not_this_batch(self):
        rows = filled(ROWS, cell("C9", "通過"))  # 第 9 列本來就寫好了，之後跟第 8 列對調；這一批還沒有貼
        self.new(RESULTS[:1], rows=rows)
        self.assertEqual(self.check(rows=[*rows[:7], rows[8], rows[7], *rows[9:]], quote="我換了順序")["misplaced"], [])

    def test_content_cleared_or_replaced_on_another_item_cannot_be_accepted(self):
        old = filled(ROWS, *(cell(f"C{n}", "無法測試") for n in range(8, 13)))
        moved = [*old[:7], old[8], old[7], *old[9:]]
        for name, value, seen in (("cleared", "", ""), ("replaced", "通過", "通過")):
            with self.subTest(name):
                self.setUp()
                self.new([{**cell("C8", value, "廠商入口圖"), "was": "無法測試"}], rows=old)
                self.refused("C8.*寫到別的項目", self.check, cell("C8", seen), rows=moved, quote="我換了順序")
                self.assertEqual(self.check(rows=moved, quote="我換了順序")["not_written"], ["C8"])

    def test_captures_that_cannot_be_compared_are_refused(self):
        self.new()
        self.read("early", ROWS, *RESULTS, minutes_ago=1)
        put_csv(self, os.path.join(self.s, "lists", "raw"), "csv", filled(ROWS, *RESULTS), gid=GID)
        self.read("other_tab", ROWS, *RESULTS, gid="99")
        self.read("template", ROWS, *RESULTS, book_id="BOOKTMPL0001")
        written = filled(ROWS, *RESULTS)
        self.read("hidden", written[:8] + written[9:], nums=[n for n in range(1, 18) if n != 9])
        self.read("edited", written)
        rewrite(self.s, lambda capture: capture["rows"].pop(), "lists", "raw", "edited.json")
        import sheet_batch

        for name, why in (("early", "做這一批之前讀的"), ("csv", "寫之前是從瀏覽器讀的，這次是下載的 csv"), ("other_tab", "另一個分頁"), ("template", "另一個分頁"),
                          ("hidden", "第 9 列"), ("edited", "被改過"), ("missing", "missing.json")):
            with self.subTest(name):
                self.refused(why, sheet_batch.check, self.s, 1, name)

    def test_rows_hidden_all_along_are_named_in_the_record(self):
        hidden_6 = [n for n in range(1, 18) if n != 6]
        self.new([cell("C9", "通過")], rows=ROWS[:5] + ROWS[6:], nums=hidden_6)
        written = filled(ROWS, cell("C9", "通過"))
        self.refused("第 6 列，寫之前與現在有一次是隱藏的", self.check, rows=written)  # 測試人員取消隱藏了
        record = self.check(rows=written[:5] + written[6:], nums=hidden_6)
        self.assertEqual((record["differences"], record["hidden_rows"]), ([], [6]))

    def test_csv_downloaded_before_and_after(self):
        import sheet_batch

        raw = os.path.join(self.s, "lists", "raw")
        put_csv(self, raw, "before", ROWS, gid=GID)
        self.new(before="before")
        put_csv(self, raw, "after", filled(ROWS, *RESULTS), gid=GID)
        self.assertEqual(sheet_batch.check(self.s, 1, "after")["differences"], [])

    def test_reading_again_under_the_same_name_still_compares_with_what_was_there(self):
        self.new()
        self.assertEqual(len(self.check(*RESULTS, cell("D8", "通過"), name="before")["differences"]), 1)

    def test_batch_that_does_not_exist_or_was_edited(self):
        self.refused("沒有第 1 批", self.check, *RESULTS)
        self.new()
        self.refused("沒有第 2 批", self.check, *RESULTS, n=2)
        good = self.files()
        for name, change in (
            ("value", lambda: rewrite(self.s, lambda batch: batch["cells"][2].update(value="通過"), "fill", "batch-1.json")),
            ("no_hash", lambda: rewrite(self.s, lambda batch: batch.pop("sha256"), "fill", "batch-1.json")),
            ("not_json", lambda: write_text(os.path.join(self.s, "fill", "batch-1.json"), "{")),
            ("content_before", lambda: rewrite(self.s, lambda capture: capture["rows"][7].__setitem__(3, "通過"), "fill", "before-1.json")),
            ("another_capture_as_before", lambda: shutil.copy(os.path.join(self.s, "lists", "raw", "after.json"), os.path.join(self.s, "fill", "before-1.json"))),
            ("content_before_is_gone", lambda: os.unlink(os.path.join(self.s, "fill", "before-1.json"))),
        ):
            with self.subTest(name):
                change()
                self.refused("第 1 批的檔案壞了或被改過.*請測試人員看過表單.*batch-1.json 與 before-1.json", self.check, *RESULTS)
                self.refused("第 1 批", self.new)
                for file, text in good.items():
                    write_text(os.path.join(self.s, "fill", file), text)
        self.assertEqual(self.check(*RESULTS)["differences"], [])

    def test_what_the_tester_changed_is_logged_with_the_words(self):
        self.new()
        record = self.check(*RESULTS, cell("D8", "通過"), quote="MOBILE 是我填的")
        self.assertEqual((self.log(), self.waiting(), record["quote"]), ([record], [], "MOBILE 是我填的"))
        self.assertEqual((len(record["differences"]), record["not_written"]), (1, []))

    def test_accepted_batch_still_says_which_cells_are_not_written(self):
        self.new()
        self.assertEqual(self.check(*RESULTS[1:], cell("D8", "通過"), quote="C8 我清掉了")["not_written"], ["C8"])

    def test_batch_that_will_not_be_written(self):
        import sheet_batch

        self.new()
        self.refused("寫完以後要重新讀取", sheet_batch.drop, self.s, 1, self.read("early", ROWS, minutes_ago=1))
        self.refused("可能已經寫了一部分", sheet_batch.drop, self.s, 1, self.read("part", ROWS, RESULTS[0]))
        self.refused("可能已經寫了一部分", sheet_batch.drop, self.s, 1, self.read("elsewhere", ROWS, cell("D8", "通過")))
        record = sheet_batch.drop(self.s, 1, self.read("now", ROWS))
        self.assertEqual((self.log(), self.waiting(), record["not_written"]), ([record], [], ["C8", "C9", "C10", "C11", "C12"]))
        self.assertEqual(self.new(before="now")["n"], 2)

    def test_a_finished_batch_is_not_checked_again(self):
        import sheet_batch

        self.new(RESULTS[:2])
        self.check(*RESULTS[:2])
        self.new(before="after")
        for do in (sheet_batch.check, sheet_batch.drop):  # 分頁上已經有第 2 批，拿來核對第 1 批一定不同
            with self.subTest(do.__name__):
                self.refused("第 1 批已經核對過，或已經說不寫了", do, self.s, 1, self.read("later", ROWS, *RESULTS))
        self.assertEqual(self.check(*RESULTS, n=2)["differences"], [])

    def test_a_finished_batch_that_is_damaged_does_not_matter(self):
        self.new(RESULTS[:2])
        self.check(*RESULTS[:2])
        write_text(os.path.join(self.s, "fill", "batch-1.json"), "{")
        self.refused("第 1 批已經核對過", self.check, *RESULTS[:2])
        self.assertEqual(self.new(before="after")["n"], 2)

    def test_record_cut_off_by_a_crash_must_be_written_again(self):
        self.new()
        self.check(*RESULTS)
        path = os.path.join(self.s, "fill", "log.jsonl")
        write_text(path, read_text(path)[:40])
        self.assertEqual(self.waiting(), [1])
        self.assertEqual((self.check(*RESULTS)["differences"], self.waiting()), ([], []))


# 假的試算表頁面。page 是頁面的樣子，steps 依序做：文字是一段 JavaScript（第一段連同整支寫入腳本執行，之後只寫呼叫），
# {"type"} 是用鍵盤打字，{"press"} 是按鍵。回傳每一段的結果或錯誤、貼上的內容、名稱框的字
FAKE_SHEET = r"""
const fs = require("fs");
const [file, given] = process.argv.slice(1);
const { page, steps } = JSON.parse(given);
const script = fs.readFileSync(file, "utf8").replace(/\r\n?/g, "\n").split("// BEGIN writer\n")[1].split("\n// END writer")[0].replaceAll("\n", page.newline);

globalThis.DataTransfer = class {
  held = new Map();
  setData(type, text) { this.held.set(type, text); }
  getData(type) { return this.held.get(type) ?? ""; }
  get types() { return Object.freeze([...this.held.keys()]); }
};
globalThis.ClipboardEvent = class extends Event {
  constructor(type, init) { super(type, init); this.clipboardData = init.clipboardData; }
};
globalThis.KeyboardEvent = class extends Event {
  constructor(type, init) { super(type, init); Object.assign(this, { key: init.key, keyCode: init.keyCode }); }
};
const pasted = [], results = [];
let deletes = 0;
const cell = Object.assign(new EventTarget(), { id: page.cellId, value: "" });
const offscreen = Object.assign(new EventTarget(), { id: "", value: "" });  // 複製以後，輸入位置移到這裡；它不收 Delete
for (const place of [cell, offscreen]) {
  place.addEventListener("copy", (event) => {
    if (page.copied === null || !event.bubbles) return;  // 試算表在外層接收事件
    for (const [type, text] of Object.entries(page.copied)) event.clipboardData.setData(type, text);
    document.activeElement = offscreen;
    if (page.answers) event.preventDefault();
  });
  place.addEventListener("paste", (event) => {
    if (!page.pastes || !event.bubbles) return;
    pasted.push(Object.fromEntries(event.clipboardData.held));
    event.preventDefault();
  });
}
cell.addEventListener("keydown", (event) => {
  if (event.key !== "Delete" || event.keyCode !== 46 || !event.bubbles) return;
  deletes += 1;
  const clear = () => { page.copied = page.blank; };  // 真的試算表不擋下預設動作
  if (page.clears === "later") setTimeout(clear, 300);
  else if (page.clears) clear();
});
const box = { id: "t-name-box", value: page.box, selected: false, select() { this.selected = true; }, focus() { if (page.focusable) document.activeElement = box; } };
globalThis.location = { pathname: page.path, hash: page.hash };
globalThis.document = { activeElement: page.active === "box" ? box : cell, querySelector: (what) => (what === "#t-name-box" && page.box !== null ? box : null) };

const AsyncFunction = (async () => {}).constructor;
(async () => {
  for (const [i, step] of steps.entries()) {
    const at = document.activeElement;
    if (step.type) at.value = at.selected ? step.type : at.value + step.type;
    else if (step.press) document.activeElement = cell;
    else {
      const text = (i ? "" : script.replace(...page.miscopied) + page.newline) + "return " + step;
      const running = new AsyncFunction(text)().catch((error) => ({ error: error.message }));
      if (page.hashWhileRunning) location.hash = page.hashWhileRunning;
      results.push(await running);
    }
  }
  process.stdout.write(JSON.stringify({ results, pasted, deletes, box: box.value }));
})();
"""
TABLE = "application/x-vnd.google-spreadsheet-compact-table+json"  # 試算表另外附的一份；真的試算表 2026-12-29 的樣子，公式在 "8"
BLANK_CELLS = {"text/plain": "\r\n", "text/html": '<table data-sheets-root="1"><tr><td></td></tr></table>', TABLE: '{"1":1,"2":[-3,194],"3":{},"4":[{"2":4224,"15":"Arial"}],"5":[-3,0],"15":{"1":3,"2":1},"20":3}'}
# 有下拉選單的空白格（真的試算表 2026-12-29 的樣子）：規則在 "10"，裡面也有 "="，不是格子的公式
DROPDOWN = ('{"1":1,"2":[-6,194,-2,210],"3":{},"4":[{"2":4096,"15":"Arial"}],"5":[-8,0],"10":[{"1":{"1":{"1":24,"2":[{"1":0,"5":{"1":{"1":0},"2":{"1":2,"2":"PC"}}}],"7":0},'
            '"2":{"1":{"1":[{"1":4,"6":0},{"1":2,"3":"TRIM","4":1},{"1":3,"5":{"1":2,"2":"PC"}},{"1":2,"3":"EXACT","4":2},{"1":1,"2":"="}]},"3":"R0]FTRIM:1]LSPC]]FEXACT:2]S"}}}],"20":8}')
PAGE = {"path": "/spreadsheets/d/BOOKPROV0001/edit", "hash": f"#gid={GID}", "box": "A1", "active": "cell", "cellId": "waffle-rich-text-editor",
        "copied": BLANK_CELLS, "blank": BLANK_CELLS, "answers": True, "pastes": True, "clears": True, "focusable": True, "newline": "\n", "miscopied": ["", ""], "hashWhileRunning": None}


def on_page(tc, *steps, **page):
    """在假的試算表頁面上做幾步。"""
    given = json.dumps({"page": {**PAGE, **page}, "steps": steps})
    r = subprocess.run(["node", "-e", FAKE_SHEET, os.path.join(CK, "sheet_writer.js"), given], capture_output=True)
    tc.assertEqual(r.returncode, 0, r.stderr.decode("utf-8", "replace"))
    return json.loads(r.stdout.decode("utf-8"))


class Commands(Sheet):
    def setUp(self):
        self.s, self.home = std_session(self)
        mk_plan(self.s)
        approve(self, self.s, self.home)

    def cli(self, action, *args, n=1, stdin=None):
        return run("sheet_batch.py", action, "--session", self.s, "--batch", str(n), *args, stdin=stdin, env={"CHECKLIST_HOME": self.home})

    def test_check_exit_codes(self):
        self.new()
        self.read("bad", ROWS, *RESULTS, cell("D8", "通過"))
        for name, args, stdin, code in (
            ("differences", ("--after", "bad"), None, 1),
            ("no_such_capture", ("--after", "missing"), None, 2),
            ("path_instead_of_a_name", ("--after", "../raw/bad"), None, 2),
            ("accepted_without_words", ("--after", "bad", "--accept"), "", 2),
            ("accepted", ("--after", "bad", "--accept"), "我改的\n", 0),
            ("finished", ("--after", "bad"), None, 2),
        ):
            with self.subTest(name):
                r = self.cli("check", *args, stdin=stdin)
                self.assertEqual((r.returncode, last_json(r)["ok"]), (code, code == 0), r.stderr)
                if name == "differences":
                    self.assertIn("D8", last_json(r)["problems"][0])
                    self.assertIn("這一批還沒有寫好", r.stdout)
        self.assertEqual([(record["quote"], len(record["differences"])) for record in self.log()], [("我改的", 1)])

    def test_folder_that_does_not_exist(self):
        r = run("sheet_batch.py", "show", "--session", os.path.join(self.s, "missing"), "--batch", "1")
        self.assertEqual((r.returncode, last_json(r)["ok"]), (2, False))
        self.assertIn("讀不到需要的檔案", last_json(r)["problems"][0])

    def test_check_says_which_rows_were_not_compared(self):
        hidden_6 = [n for n in range(1, 18) if n != 6]
        written = filled(ROWS, *RESULTS)
        self.new(rows=ROWS[:5] + ROWS[6:], nums=hidden_6)
        self.read("after", written[:5] + written[6:], nums=hidden_6)
        r = self.cli("check", "--after", "after")
        self.assertEqual((r.returncode, last_json(r)["hidden_rows"]), (0, [6]))
        self.assertIn("第 6 列是隱藏的，沒有比對", r.stdout)

    def test_check_prints_the_reminders_and_what_was_not_compared(self):
        self.new(recomputed=[{**STATS[0], "remind": True}, cell("C14", None, "公式")])
        self.read("after", ROWS, *RESULTS)
        r = self.cli("check", "--after", "after")
        found = last_json(r)
        self.assertEqual((r.returncode, found["notes"], found["not_compared"]), (0, ["C13（已測試）：算出來是「5」，現在是「0」，原本是「0」"], ["C14"]), r.stderr)
        self.assertIn("提醒：C13（已測試）", r.stdout)
        self.assertIn("不用重做這一批", r.stdout)
        self.assertIn("公式格 C14：會跟著重算，沒有比對顯示的內容", r.stdout)
        self.assertEqual(self.waiting(), [])

    def test_nothing_without_the_testers_approval_of_the_plan(self):
        self.new()
        self.read("good", ROWS, *RESULTS)
        self.read("same", ROWS)
        rewrite(self.s, lambda plan: plan.update(platform="電腦"), "plan.json")
        for action, args in (("show", ()), ("paste-text", ()), ("check", ("--after", "good")), ("drop", ("--after", "same"))):
            with self.subTest(action):
                r = self.cli(action, *args)
                self.assertEqual((r.returncode, last_json(r)["problems"]), (2, ["plan_changed"]))
        self.assertEqual(self.log(), [])

    def test_batch_that_is_finished_is_not_shown_again(self):
        self.assertEqual([self.cli(action).returncode for action in ("show", "paste-text")], [2, 2])  # 還沒有第 1 批
        self.new()
        self.assertEqual([self.cli(action).returncode for action in ("show", "paste-text")], [0, 0])
        self.read("same", ROWS)
        self.assertEqual(self.cli("drop", "--after", "same").returncode, 0)
        for action in ("show", "paste-text"):
            with self.subTest(action):
                r = self.cli(action)
                self.assertEqual(r.returncode, 2)
                self.assertIn("已經說不寫了", last_json(r)["problems"][0])

    def test_batch_made_a_while_ago_says_to_check_before_pasting(self):
        import sheet_batch

        self.new()
        for minutes, said in ((29, []), (31, ["31 分鐘前做的，之後可能有人改過表單"])):
            def made(batch):
                batch.update(created_at=time.strftime("%Y-%m-%d %H:%M:%S", time.localtime(time.time() - minutes * 60)))
                batch.update(sha256=sheet_batch.content_hash(batch))

            rewrite(self.s, made, "fill", "batch-1.json")
            for action in ("show", "paste-text"):
                with self.subTest(f"{action}, {minutes}"):
                    r = self.cli(action)
                    self.assertEqual((r.returncode, re.findall("[0-9]+ 分鐘前做的，之後可能有人改過表單", r.stdout)), (0, said))

    def test_the_folder_is_locked_while_working(self):
        import common

        self.new()
        self.read("good", ROWS, *RESULTS)
        tried = []

        def approved(session):
            with self.assertRaises(common.Refused), common.locked(session, seconds=0):
                pass
            tried.append(session)
            return []

        with mock.patch("plan_approve.approved", side_effect=approved):
            r = call("sheet_batch.py", "check", "--session", self.s, "--batch", "1", "--after", "good")
        self.assertEqual((r.returncode, tried), (0, [self.s]))

    @unittest.skipUnless(shutil.which("node"), "node not installed")
    def test_what_show_prints_pastes_exactly_the_batch(self):
        odd = [cell("A41", "=甲"), cell("B41", "引號\"與\\反斜線"), cell("A42", "-5"), cell("B42", "提示「\"OK\"」\n注單號：A1")]
        self.new([*RESULTS, *odd])
        r = self.cli("show")
        self.assertEqual((r.returncode, last_json(r)), (0, {"ok": True, "batch": 1}))
        lines = r.stdout.splitlines()
        self.assertEqual(lines[:2], ["第 1 批（全檢表結果）：「電子」分頁，2 塊、9 格", f"https://docs.google.com/spreadsheets/d/BOOKPROV0001/edit?gid={GID}#gid={GID}"])
        blocks = [(lines[i - 1], line) for i, line in enumerate(lines) if line.startswith('await checklistWriter("paste", ')]
        self.assertEqual([place for place, _ in blocks], ["C8:C12", "A41:B42"])
        self.assertEqual(re.findall(r'await checklistWriter\("(\w+)"', r.stdout), ["where", "focus", "typed", "paste", "paste"])
        steps = ['await checklistWriter("where")']
        for place, call in blocks:
            steps += ['await checklistWriter("focus")', {"type": place}, f'await checklistWriter("typed", "{place}")', {"press": "Enter"}, call]
        done = on_page(self, *steps)
        self.assertEqual(done["results"], [{"gid": GID, "nameBox": "A1"}, {"focused": True}, {"typed": "C8:C12"}, {"pasted": "C8:C12", "cells": 5},
                                           {"focused": True}, {"typed": "A41:B42"}, {"pasted": "A41:B42", "cells": 4}])
        self.assertEqual(done["pasted"], [{"text/plain": "通過\n通過\n未通過\n通過\n通過"}, {"text/plain": "'=甲\t引號\"與\\反斜線\n-5\t\"提示「\"\"OK\"\"」\n注單號：A1\""}])

    def test_a_merged_cell_is_pasted_by_hand(self):
        """只寫合併儲存格的其中一格：選不到剛好那一格，貼不了；讀回來，另外幾格也變了。"""
        self.new([cell("C40", "說明")])
        self.assertRegex(self.cli("show").stdout, "合併的儲存格.*paste-text(.|\n)*--accept")
        merged = [cell("C40", "說明"), cell("D40", "說明")]
        self.assertEqual(len(self.check(*merged)["differences"]), 1)
        self.assertEqual(self.check(*merged, quote="C40 跟 D40 是合併的")["not_written"], [])
        self.assertEqual(self.waiting(), [])

    def test_show_and_paste_text_say_what_is_replaced_and_what_is_cleared(self):
        rows = filled(ROWS, cell("C8", "舊的"), cell("C10", "FAIL"), cell("C11", "FAIL"))
        self.new([{**cell("C8", "新的"), "was": "舊的"}, {**cell("C10", ""), "was": "FAIL"}, {**cell("C11", ""), "was": "FAIL"}, cell("C12", "通過")], rows=rows)
        shown = [line for line in self.cli("show").stdout.splitlines() if not line.startswith(("await", "{"))]
        self.assertEqual(shown[-8:], ["", "（換掉原本的內容）", "C8", "", "C12", "", "（清空原本的內容）", "C10:C11"])
        self.assertEqual(self.cli("paste-text").stdout.splitlines()[-14:-1],
                         ["", "C8 現在要是下面的內容，不同就不要貼：", "舊的", "相同就點 C8 貼上：", "新的", "", "點 C12 貼上（C12 現在要是空白，已經有內容就不要貼）：", "通過", "",
                          "C10:C11 現在要是下面的內容，不同就不要清：", "FAIL", "FAIL", "相同就選 C10:C11 按 Delete"])

    def test_nothing_to_paste(self):
        """這一批只有不是貼上的格子：不印貼上的步驟，說是哪幾格、要顯示什麼。"""
        self.new([], recomputed=[cell("F1", "甲_04.png\n甲_04_2.png", "第 4 號的圖片"), cell("C13", None, "公式")])
        for action in ("show", "paste-text"):
            with self.subTest(action):
                r = self.cli(action)
                self.assertEqual((r.returncode, last_json(r)), (0, {"ok": True, "batch": 1}), r.stderr)
                self.assertIn("第 1 批（全檢表結果）：「電子」分頁，0 塊、0 格", r.stdout)
                self.assertRegex(r.stdout, "沒有要貼上的格子(.|\n)*F1（第 4 號的圖片）(.|\n)*甲_04.png(.|\n)*甲_04_2.png")
                for words in ("checklistWriter", "Ctrl+Shift+V", "C13"):
                    self.assertNotIn(words, r.stdout)

    def test_text_to_paste_by_hand(self):
        self.new([cell("A2", "1"), cell("B2", "甲"), cell("A3", "2"), cell("B3", "=乙\n\"丁\""), cell("D2", "丙")], rows=[["編號", "說明", "", "備註"]])
        r = self.cli("paste-text")
        self.assertEqual((r.returncode, last_json(r)), (0, {"ok": True, "batch": 1}))
        self.assertIn("「電子」分頁", r.stdout)
        self.assertIn("Ctrl+Shift+V", r.stdout)
        self.assertEqual(r.stdout.splitlines()[-8:-1], ["點 A2 貼上（A2:B3 現在要是空白，已經有內容就不要貼）：", "1\t甲", "2\t\"'=乙", "\"\"丁\"\"\"", "", "點 D2 貼上（D2 現在要是空白，已經有內容就不要貼）：", "丙"])


@unittest.skipUnless(shutil.which("node"), "node not installed")
class WriterJs(Sheet):
    def call(self, cells=RESULTS):
        """貼上這幾格的呼叫；cells 只有一塊。"""
        import sheet_batch

        run, = sheet_batch.runs_of(cells)
        return sheet_batch.paste_call({"book_id": "BOOKPROV0001", "gid": GID}, run)

    def test_paste_red_samples_paste_nothing(self):
        call = self.call()
        self.assertEqual(on_page(self, call, box="C8:C12")["pasted"], [{"text/plain": "通過\n通過\n未通過\n通過\n通過"}])
        with_dropdown = on_page(self, call, box="C8:C12", copied={**BLANK_CELLS, TABLE: DROPDOWN})  # 下拉選單的規則不是公式：照樣貼
        self.assertEqual(with_dropdown["pasted"], [{"text/plain": "通過\n通過\n未通過\n通過\n通過"}])
        for name, page, text, why in (
            ("template_open_in_the_same_browser", dict(path="/spreadsheets/d/BOOKTMPL0001/edit"), call, "不是要寫的那一本"),
            ("another_tab", dict(hash="#gid=99"), call, "gid=99"),
            ("gid_that_only_starts_the_same", dict(hash=f"#gid={GID}0"), call, f"gid={GID}0"),
            ("no_gid_in_the_address", dict(hash=""), call, "gid=null"),
            ("another_tab_opened_while_running", dict(hashWhileRunning="#gid=99"), call, "gid=99"),
            ("another_range", dict(box="C9:C13"), call, "C9:C13"),
            ("only_the_first_cell", dict(box="C8"), call, "「C8」"),
            ("enter_was_not_pressed", dict(active="box"), call, "輸入位置不在儲存格"),
            ("a_dialog_has_the_focus", dict(cellId="find-input"), call, "輸入位置不在儲存格"),
            ("someone_filled_a_cell", dict(copied={**BLANK_CELLS, "text/plain": "\r\n\r\n無此功能\r\n\r\n"}), call, "第 3 列第 1 欄，現在是「無此功能」，應該是空白"),
            ("someone_filled_a_cell_beside_it", dict(copied={**BLANK_CELLS, "text/plain": "\t甲\r\n\t"}), call, "第 1 列第 2 欄，現在是「甲」，應該是空白"),
            ("a_formula_that_shows_nothing", dict(copied={**BLANK_CELLS, TABLE: '{"1":1,"2":[203,194],"3":{"1":[2],"4":[""]},"5":[-2,0],"8":["=IF(R[0]C[1]=1,1,)"],"9":[0],"20":2}'}), call, "有公式"),
            ("a_formula_in_a_cell_with_a_dropdown", dict(copied={**BLANK_CELLS, TABLE: DROPDOWN.replace('"20":8', '"8":["=counta(R15C[0]:R46C[0])"],"9":[0],"20":8')}), call, "有公式"),
            ("cells_that_are_not_json", dict(copied={**BLANK_CELLS, TABLE: "不是 JSON"}), call, "讀不到"),
            ("content_cannot_be_read", dict(copied=None), call, "讀不到"),
            ("content_without_text", dict(copied={"text/html": "", TABLE: BLANK_CELLS[TABLE]}), call, "讀不到"),
            ("formulas_cannot_be_read", dict(copied={key: text for key, text in BLANK_CELLS.items() if key != TABLE}), call, "讀不到"),
            ("content_not_from_the_sheet", dict(answers=False), call, "讀不到"),
            ("sheet_does_not_take_it", dict(pastes=False), call, "沒有接收"),
            ("a_value_copied_wrong", {}, call.replace("未通過", "通過"), "有地方抄錯或漏抄"),
            ("a_row_left_out", {}, call.replace('["通過"],', "", 1), "有地方抄錯或漏抄"),
            ("another_place", dict(box="C9:C13"), call.replace("C8:C12", "C9:C13"), "有地方抄錯或漏抄"),
            ("another_book_in_the_call", dict(path="/spreadsheets/d/BOOKTMPL0001/edit"), call.replace("BOOKPROV0001", "BOOKTMPL0001"), "有地方抄錯或漏抄"),
            ("another_tab_in_the_call", dict(hash="#gid=99"), call.replace(f'"{GID}"', '"99"'), "有地方抄錯或漏抄"),
            ("hash_of_another_call", {}, call[:-66] + self.call(RESULTS[1:])[-66:], "有地方抄錯或漏抄"),
            ("hash_left_out", {}, call[:-68] + ")", "有地方抄錯或漏抄"),
            ("script_copied_wrong", dict(miscopied=["選取範圍的第", "選取的第"]), call, "有地方抄錯或漏抄"),
            ("not_a_spreadsheet", dict(box=None), call, "沒有名稱框"),
            ("unknown_word", {}, call.replace('"paste"', '"write"'), "沒有 write 這個動作"),
        ):
            with self.subTest(name):
                done = on_page(self, text, **{"box": "C8:C12", **page})
                self.assertIn(why, done["results"][0].get("error", "沒有擋下"))
                self.assertEqual(done["pasted"], [])

    # 換掉與清空：C8 原本是「未通過」，D8 是兩行、有引號的，C9 空白，D9 是開頭有引號的一行；複製出來的寫法是真的試算表 2026-12-29 的樣子
    OLD = {"text/plain": '未通過\t"第一行\n有 ""引號"" 的"\r\n \u200b\t"乙" 開頭'}
    WAS = [("C8", "未通過"), ("D8", "第一行 有 \"引號\" 的"), ("C9", None), ("D9", "\"乙\" 開頭")]

    def replacing(self, value, positions=("C8", "D8", "C9", "D9")):
        return [{**cell(position, value), "was": was} if was else cell(position, value) for position, was in self.WAS if position in positions]

    def test_content_is_replaced_only_when_it_is_exactly_what_was_there(self):
        call = self.call(self.replacing("新"))
        page = dict(box="C8:D9", copied={**BLANK_CELLS, **self.OLD})
        done = on_page(self, call, **page)
        self.assertEqual((done["results"], done["pasted"], done["deletes"]), ([{"pasted": "C8:D9", "cells": 4}], [{"text/plain": "新\t新\n新\t新"}], 0))
        for name, change, why in (
            ("one_cell_changed", ("未通過", "通過"), "第 1 列第 1 欄，現在是「通過」，應該是「未通過」"),
            ("one_cell_cleared", ("未通過", ""), "第 1 列第 1 欄，現在是空白，應該是「未通過」"),
            ("blank_cell_filled", (" \u200b", "丙"), "第 2 列第 1 欄，現在是「丙」，應該是空白"),
            ("line_added", ("第一行", "第零行\n第一行"), "第 1 列第 2 欄，現在是「第零行 第一行"),
            ("cells_moved_down", ("未通過", "\t\r\n未通過"), "第 1 列第 1 欄，現在是空白"),
        ):
            with self.subTest(name):
                done = on_page(self, call, **{**page, "copied": {**BLANK_CELLS, "text/plain": self.OLD["text/plain"].replace(*change, 1)}})
                self.assertIn(why, done["results"][0].get("error", "沒有擋下"))
                self.assertEqual((done["pasted"], done["deletes"]), ([], 0))
        for text in (call.replace('"未通過"', '"通過"'), call.replace('[["未通過","第一行 有', '[["第一行 有'), re.sub(r'\[\["未通過".*?\]\]', "null", call)):
            self.assertNotEqual(text, call)
            self.assertIn("有地方抄錯或漏抄", on_page(self, text, **page)["results"][0].get("error", "沒有擋下"))

    def test_cells_are_cleared_only_when_they_hold_exactly_what_was_there(self):
        call = self.call(self.replacing("", ("D8", "D9")))
        old = {**BLANK_CELLS, "text/plain": '"第一行\n有 ""引號"" 的"\r\n"乙" 開頭'}
        for name, page, result, deletes in (
            ("cleared", {}, {"cleared": "D8:D9", "cells": 2}, 1),
            ("shown_a_moment_later", dict(clears="later"), {"cleared": "D8:D9", "cells": 2}, 1),
            ("nothing_happens", dict(clears=False), {"error": "沒有清空；可能沒有編輯權限。看畫面選取的範圍對不對，再用鍵盤按一次 Delete"}, 1),
            ("changed", dict(copied={**old, "text/plain": "別的\r\n\"乙\" 開頭"}), {"error": "什麼都沒有貼：選取範圍的第 1 列第 1 欄，現在是「別的」，應該是「第一行 有 \"引號\" 的」"}, 0),
            ("already_blank", dict(copied=BLANK_CELLS), {"error": "什麼都沒有貼：選取範圍的第 1 列第 1 欄，現在是空白，應該是「第一行 有 \"引號\" 的」"}, 0),
        ):
            with self.subTest(name):
                done = on_page(self, call, **{"box": "D8:D9", "copied": old, **page})
                self.assertEqual((done["results"], done["pasted"], done["deletes"]), ([result], [], deletes))

    def test_merged_cells_can_be_cleared_but_not_written(self):
        """合併的儲存格：讀取時每一格都是同樣的字，複製出來只有第一格有。清空可以；要寫字的照樣擋下，由測試人員貼。"""
        was = lambda value, places: [{**cell(place, value), "was": text} for place, text in places]
        across = self.call(was("", [("C8", "未通過"), ("D8", "未通過"), ("C9", "通過"), ("D9", "通過")]))
        down = self.call(was("", [("C8", "未通過"), ("C9", "未通過"), ("C10", "未通過")]))
        for name, call, box, copied, result, deletes in (
            ("merged_across", across, "C8:D9", "未通過\t\r\n通過\t", {"cleared": "C8:D9", "cells": 4}, 1),
            ("merged_down", down, "C8:C10", "未通過\r\n\r\n", {"cleared": "C8:C10", "cells": 3}, 1),
            ("first_cell_changed", across, "C8:D9", "別的\t\r\n通過\t", {"error": "什麼都沒有貼：選取範圍的第 1 列第 1 欄，現在是「別的」，應該是「未通過」"}, 0),
            ("first_cell_is_blank_too", across, "C8:D9", "\t\r\n通過\t", {"error": "什麼都沒有貼：選取範圍的第 1 列第 1 欄，現在是空白，應該是「未通過」"}, 0),
            ("blank_beside_another_text", across, "C8:D9", "未通過\t\r\n別的\t", {"error": "什麼都沒有貼：選取範圍的第 2 列第 1 欄，現在是「別的」，應該是「通過」"}, 0),
        ):
            with self.subTest(name):
                done = on_page(self, call, box=box, copied={**BLANK_CELLS, "text/plain": copied})
                self.assertEqual((done["results"], done["pasted"], done["deletes"]), ([result], [], deletes))
        writing = self.call(was("新", [("C8", "未通過"), ("D8", "未通過")]))
        done = on_page(self, writing, box="C8:D8", copied={**BLANK_CELLS, "text/plain": "未通過\t"})
        self.assertEqual((done["results"], done["pasted"]), ([{"error": "什麼都沒有貼：選取範圍的第 1 列第 2 欄，現在是空白，應該是「未通過」"}], []))

    def test_script_checked_out_on_windows_gives_the_same_call(self):
        import sheet_batch

        windows = os.path.join(temp_dir(self), "sheet_writer.js")
        write_text(windows, read_text(sheet_batch.WRITER).replace("\n", "\r\n"))
        call = self.call()
        with mock.patch("sheet_batch.WRITER", windows):
            self.assertEqual(self.call(), call)

    def test_blank_cells_and_other_accounts_and_line_endings_are_fine(self):
        for name, page in (("empty_text", dict(copied={**BLANK_CELLS, "text/plain": ""})), ("only_tabs", dict(copied={**BLANK_CELLS, "text/plain": "\t\t\r\n\t\t"})),
                           ("second_google_account", dict(path="/spreadsheets/u/1/d/BOOKPROV0001/edit")), ("windows_line_endings", dict(newline="\r\n"))):
            with self.subTest(name):
                self.assertEqual(on_page(self, self.call(), **{"box": "C8:C12", **page})["results"], [{"pasted": "C8:C12", "cells": 5}])

    def test_range_typed_into_a_cell_is_noticed_before_enter(self):
        typed = 'await checklistWriter("typed", "F12")'
        for name, steps, page, why in (
            ("typed_into_the_cell", ['await checklistWriter("where")', {"type": "F12"}, typed], {}, "按 Esc 取消，不要按 Enter"),
            ("typed_into_the_cell_while_the_box_shows_it", ['await checklistWriter("where")', {"type": "F12"}, typed], dict(box="F12"), "按 Esc 取消，不要按 Enter"),
            ("another_range", ['await checklistWriter("focus")', {"type": "F1"}, typed], {}, "「F1」"),
            ("the_box_did_not_take_the_focus", ['await checklistWriter("focus")'], dict(focusable=False), "沒有移到名稱框"),
        ):
            with self.subTest(name):
                self.assertIn(why, on_page(self, *steps, **page)["results"][-1].get("error", "沒有擋下"))
        done = on_page(self, 'await checklistWriter("focus")', {"type": "F12"}, typed)
        self.assertEqual((done["results"][-1], done["box"]), ({"typed": "F12"}, "F12"))


if __name__ == "__main__":
    unittest.main()
