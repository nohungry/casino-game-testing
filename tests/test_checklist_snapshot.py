# -*- coding: utf-8 -*-
"""build_snapshot.py：全檢表與 test case 存檔、遊戲商名稱替換、跟公版與跟上次的差異。

資料全部是編造的；要驗證的那一次用命令列執行，準備樣本的在同一個行程裡執行，純函式直接呼叫。
"""

import os, sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from checklist_samples import *  # noqa: E402,F403


class Checklist(unittest.TestCase):
    def prepare(self, template_rows=None):
        s, _ = mk_session(self)
        raw = os.path.join(s, "lists", "raw")
        put_index(self, raw, "index-book", "BOOKPROV0001", "表單", [{"name": "真人", "gid": "11"}])
        put_index(self, raw, "index-template", "BOOKTMPL0001", "公版", TMPL)
        self.assertEqual(run("book_tabs.py", "--session", s, "--provider", "甲:真人").returncode, 0)
        put_capture(self, raw, "template-checklist-真人", template_rows or checklist_rows(ITEMS), book_id="BOOKTMPL0001", gid="23")
        return s, raw

    def build(self, rows, nums=None, gid="11", template_rows=None):
        s, raw = self.prepare(template_rows)
        put_capture(self, raw, "checklist-真人", rows, nums, gid=gid)
        return s, run("build_snapshot.py", "--session", s)

    def refused(self, s, r):
        self.assertEqual(r.returncode, 2)
        self.assertFalse(os.path.exists(os.path.join(s, "lists", "test-list.json")))

    def test_items_prechecks_columns_stats(self):
        s, r = self.build(checklist_rows(ITEMS))
        self.assertEqual(r.returncode, 0, r.stderr)
        c = snap(s)["checklists"]["真人"]
        self.assertEqual([i["id"] for i in c["items"]][:2], ["真人/測試內容/廠商入口圖#1", "真人/測試內容/廠商名稱#1"])
        self.assertEqual(c["prechecks"][0]["id"], "真人/事前確認/是否有大廳#1")
        self.assertEqual([(x["col"], x["provider"], x["platform"]) for x in c["columns"]], [(3, "甲", "PC"), (4, "甲", "MOBILE")])
        self.assertEqual(c["header_rows"], {"site": 1, "date": 2, "provider": 3, "platform": 4})
        self.assertEqual(set(c["stats"]["rows"]), {"已測試", "通過", "未通過", "無法測試", "無此功能"})
        self.assertEqual((c["from"], c["providers_without_column"], snap(s)["cases"]), ("book", [], None))

    def test_provider_without_a_column_is_listed(self):
        self.assertEqual(
            snap(self.build(checklist_rows(ITEMS, providers=(("乙", "PC"), ("乙", "MOBILE"))))[0])["checklists"]["真人"]["providers_without_column"],
            ["甲"],
        )
        self.assertEqual(
            snap(self.build(checklist_rows(ITEMS, providers=(("甲", "MOBILE"),)))[0])["checklists"]["真人"]["providers_without_column"], ["甲"]
        )  # a MOBILE column is not enough

    def test_the_mobile_version_needs_a_mobile_column(self):
        s, raw = self.prepare()
        rewrite(s, lambda info: info.update(platform="MOBILE"), "session.json")
        put_capture(self, raw, "checklist-真人", checklist_rows(ITEMS, providers=(("甲", "PC"), ("乙", "MOBILE"))), gid="11")
        self.assertEqual(run("build_snapshot.py", "--session", s).returncode, 0)
        self.assertEqual(snap(s)["checklists"]["真人"]["providers_without_column"], ["甲"])

    def test_same_name_twice_gets_two_ids(self):
        c = snap(self.build(checklist_rows(ITEMS + [("廠商名稱", "另一處")]))[0])["checklists"]["真人"]
        self.assertIn("真人/測試內容/廠商名稱#2", [i["id"] for i in c["items"]])
        self.assertEqual(c["duplicate_names"], ["廠商名稱"])

    def test_rows_keep_sheet_numbers_when_rows_are_hidden(self):
        rows = checklist_rows(ITEMS)
        nums = list(range(1, len(rows) + 1))
        nums = nums[:8] + [n + 2 for n in nums[8:]]
        c = snap(self.build(rows, nums)[0])["checklists"]["真人"]
        self.assertEqual((c["hidden_rows"], [i["row"] for i in c["items"]]), ([9, 10], [8, 11, 12, 13, 14]))

    def test_blank_rows_and_columns_change_nothing(self):
        base = checklist_rows(ITEMS)
        wide = [r + ["", ""] for r in base]
        blank = [[""] * 6]
        a, b = (snap(self.build(rows)[0])["checklists"]["真人"] for rows in (base, wide[:6] + blank + wide[6:9] + blank + wide[9:] + blank * 3))
        self.assertEqual([(i["id"], i["hash"]) for i in a["prechecks"] + a["items"]], [(i["id"], i["hash"]) for i in b["prechecks"] + b["items"]])
        self.assertEqual((a["columns"], set(a["stats"]["rows"])), (b["columns"], set(b["stats"]["rows"])))

    def test_values_seen_and_cells_filled_from_the_left(self):
        rows = checklist_rows(ITEMS)
        rows[0][3] = rows[1][3] = ""
        rows[5][2:] = ["單一錢包", " 單一錢包 "]
        c = snap(self.build(rows)[0])["checklists"]["真人"]
        self.assertEqual(
            (c["prechecks"][0]["values_seen"], [(x["site"], x["date"]) for x in c["columns"]]), (["單一錢包"], [("示範站", "12/28")] * 2)
        )

    def test_statistics_without_tested_row_is_accepted(self):
        self.assertEqual(self.build(checklist_rows(ITEMS, stats=("通過", "未通過", "無法測試", "無此功能")))[1].returncode, 0)

    def test_zero_width_and_spaces_do_not_change_ids_or_hashes(self):
        a = self.build(checklist_rows(ITEMS))[0]
        b = self.build(checklist_rows([("廠商\u200b入口圖 ", " 看得到這間廠商的圖")] + ITEMS[1:]))[0]
        key = lambda s: [(i["id"], i["hash"]) for i in snap(s)["checklists"]["真人"]["items"]]
        self.assertEqual(key(a), key(b))

    def test_difference_from_the_template(self):
        book = [("廠商入口圖", "說明不同")] + ITEMS[1:4] + [("團隊加的", "自己加")]
        s, _ = self.build(checklist_rows(book))
        self.assertEqual(snap(s)["vs_template"]["真人"], {"only_in_book": ["團隊加的"], "only_in_template": ["遊戲動畫"], "changed": ["廠商入口圖"]})
        same, _ = self.build(checklist_rows(ITEMS))
        self.assertEqual(snap(same)["vs_template"]["真人"], {"only_in_book": [], "only_in_template": [], "changed": []})
        pre, _ = self.build(checklist_rows(ITEMS), template_rows=checklist_rows(ITEMS, prechecks=(("是否有大廳", "說明"), ("公版的題目", "說明"))))
        self.assertEqual(snap(pre)["vs_template"]["真人"]["only_in_template"], ["公版的題目"])
        self.assertEqual(snap(same)["sha256"], snap(self.build(checklist_rows(ITEMS), template_rows=checklist_rows(ITEMS[:2]))[0])["sha256"])

    def test_red_samples(self):
        base = checklist_rows(ITEMS)
        drop = lambda label, col: [r for r in base if r[col] != label]
        for name, rows in (
            ("no_precheck_section", drop("事前確認", 0)),
            ("no_items_section", drop("測試內容", 0)),
            ("no_statistics", checklist_rows(ITEMS, stats=())),
            ("one_verdict_label_missing", checklist_rows(ITEMS, stats=("已測試", "通過", "未通過", "無此功能"))),
            ("extra_label", checklist_rows(ITEMS, stats=("已測試", "通過", "未通過", "無法測試", "無此功能", "略過"))),
            ("header_label_missing", drop("測試平台", 1)),
            ("item_name_blank", checklist_rows(ITEMS[:2] + [("", "只有說明")] + ITEMS[2:])),
            ("no_item_at_all", checklist_rows([])),
        ):
            with self.subTest(name):
                self.refused(*self.build(rows))

    def problems(self, rows, source="browser", hidden_rows=()):
        import build_snapshot

        capture = {"rows": rows, "nums": list(range(1, len(rows) + 1)), "hidden_rows": list(hidden_rows), "source": source}
        parsed, problems = build_snapshot.parse_checklist(capture, "真人")
        self.assertIs(parsed, None)
        return problems

    def test_rows_that_would_be_lost_are_named(self):
        only_results, same_label = checklist_rows(ITEMS), checklist_rows(ITEMS, stats=("已測試", "通過", "未通過", "無法測試", "無此功能", "通過"))
        only_results[9][0] = only_results[9][1] = ""
        only_results[9][3] = "通過"
        self.assertEqual(self.problems(only_results), ["第 10 列：項目名稱空白"])
        self.assertEqual(self.problems(same_label), ["統計區有 2 個「通過」"])

    def test_names_merged_over_two_rows_in_a_csv_are_explained(self):
        """名稱合併成兩列、各有一個說明：csv 的第二列沒有名稱。"""
        note = "；csv 裡合併的儲存格只有第一格有字，是合併的就取消合併，每一格都填上"
        rows, second = checklist_rows(ITEMS), ["", "第二種說明", "", ""]
        for name, at, words in (("in_the_middle", 9, "第 10 列：項目名稱空白"),
                                ("above_the_statistics", 12, "第 13 列：A 欄空白，B 欄的「第二種說明」也不是統計區的標籤；是測試項目就在 A 欄補上名稱，不是就刪掉這一列")):
            for source, more in (("browser", ""), ("csv", note)):
                with self.subTest(name, source=source):
                    self.assertEqual(self.problems([*rows[:at], second, *rows[at:]], source=source), [words + more])

    def test_header_labels_merged_with_the_first_column_are_read_from_a_csv(self):
        rows = checklist_rows(ITEMS)
        merged = [[label, "", *cells] for _, label, *cells in rows[:4]] + rows[4:]
        plain = snap(self.build(rows)[0])["checklists"]["真人"]
        found = snap(self.build(merged)[0])["checklists"]["真人"]
        self.assertEqual((found["header_rows"], found["columns"]), (plain["header_rows"], plain["columns"]))
        label = rows[1][1]
        for name, row in (("missing", None), ("something_else_in_the_second_column", [label, "別的字", *rows[1][2:]])):
            with self.subTest(name):
                self.assertIn(f"「事前確認」上面的 B 欄找不到「{label}」", self.problems([rows[0], *([row] if row else []), *rows[2:]]))

    def test_text_beside_the_statistics_is_named(self):
        """統計區左邊有一格合併的「統計」：不能說缺少看得到的標籤，也不能多出一個項目。"""
        rows = checklist_rows(ITEMS)
        words = "有字，但同一列的 B 欄是統計區的標籤；統計區的 A 欄要空白，是合併的就先取消合併再清空"
        merged, more = "A13、A14、A15、A16、A17", [*rows, ["", "完成率", "", ""]]
        for name, given, filled, cells in (("merged_down", rows, range(12, 17), merged), ("only_the_first_cell", rows, (12,), "A13"), ("over_one_more_label", more, range(12, 18), merged)):
            with self.subTest(name):
                self.assertEqual(self.problems([["統計", *row[1:]] if n in filled else row for n, row in enumerate(given)]), [f"{cells} {words}"])
        both = [list(row) for row in rows]
        for row in both[12:]:
            row[0] = row[1]  # A、B 欄合併，瀏覽器讀的兩格都有字
        self.assertEqual(len(snap(self.build(both)[0])["checklists"]["真人"]["items"]), 5)

    def test_other_text_in_the_statistics_does_not_become_an_item(self):
        """統計區的標題，或 A、B 欄合併的不認得的標籤，讀起來跟測試項目一樣。"""
        rows = checklist_rows(ITEMS)
        both = [[row[1], *row[1:]] for row in rows[12:]]
        words = "第 13 列的「已測試」是統計區的標籤，下面第 {} 列的「未測試」不是；統計區要在最後，中間不能有別的內容：是測試項目就移到統計區上面，不是就刪掉那一列"
        for name, given, want in (
            ("another_label", [*rows[:12], both[0], ["未測試", "未測試", "", ""], *both[1:]], words.format(14)),
            ("after_a_blank_row", [*rows[:12], both[0], [""] * 4, ["未測試", "未測試", "", ""], *both[1:]], words.format(15)),
            ("a_title", [*rows[:12], ["統計", "", "", ""], *rows[12:]], "第 13 列：只有「統計」，會被當成測試項目；是統計區的標題就刪掉這一列，是測試項目就在 B 欄寫說明"),
            ("a_title_over_the_whole_table", [*rows[:12], ["統計"] * 4, [""] * 4, *rows[12:]], "第 13 列：只有「統計」，會被當成測試項目；是統計區的標題就刪掉這一列，是測試項目就在 B 欄寫說明"),
        ):
            with self.subTest(name):
                self.assertEqual(self.problems(given), [want])
        for name, item in (("an_item_with_merged_cells", ["共用錢包", "共用錢包", "", ""]), ("an_item_about_statistics", ["統計", "看後台的統計報表", "", ""])):
            with self.subTest(name):
                self.assertEqual(snap(self.build([*rows[:12], item, *both])[0])["checklists"]["真人"]["items"][-1]["name"], item[0])

    def test_hidden_rows_are_named_when_a_label_is_missing(self):
        rows = checklist_rows(ITEMS)
        for name, hidden, words in (("header", 2, "「事前確認」上面的 B 欄找不到「測試時間」（隱藏的列：第 2 列）"), ("statistics", 15, "最後的統計區缺少「未通過」（隱藏的列：第 15 列）")):
            with self.subTest(name):
                self.assertEqual(self.problems([row for n, row in enumerate(rows, 1) if n != hidden], hidden_rows=[hidden]), [words])

    def test_item_put_above_the_first_section_is_named(self):
        """在「事前確認」上面插入一列，是新增題目時最容易放錯的位置。"""
        lost = "在「事前確認」上面，不屬於任何區段；是項目就移到區段標題下面，是表頭就把文字放在 B 欄、A 欄空白"
        base = checklist_rows(ITEMS)
        for name, at, row, where in (
            ("just_above_the_title", 4, ["是否有新大廳", "說明", "", ""], 5),
            ("with_a_result", 4, ["是否有新大廳", "", "是", "是"], 5),
            ("between_two_header_rows", 2, ["是否有新大廳", "說明", "", ""], 3),
        ):
            with self.subTest(name):
                self.assertEqual(self.problems([*base[:at], row, *base[at:]]), [f"第 {where} 列：{lost}"])

    def test_title_and_other_header_rows_are_not_items(self):
        base = checklist_rows(ITEMS)
        plain = snap(self.build(base)[0])["checklists"]["真人"]
        for name, rows in (("title_above_the_header", [["檢核表", "", "", ""], *base]), ("another_header_row", [*base[:4], ["", "測試人員", "小明", "小明"], *base[4:]])):
            with self.subTest(name):
                c = snap(self.build(rows)[0])["checklists"]["真人"]
                self.assertEqual([i["hash"] for i in c["prechecks"] + c["items"]], [i["hash"] for i in plain["prechecks"] + plain["items"]])

    def test_content_below_the_statistics_is_named(self):
        base = checklist_rows(ITEMS)  # 17 列
        new = ["新項目", "說明", "", ""]
        words = "是測試項目就移到統計區上面，不是就刪掉或移到別的分頁"
        for name, rows, first, count in (("one_item", [*base, new], 18, 1), ("after_a_blank_row", [*base, [""] * 4, new, new], 19, 2),
                                         ("only_a_result", [*base, ["", "", "通過", ""]], 18, 1)):
            with self.subTest(name):
                self.assertEqual(self.problems(rows), [f"統計區下面還有 {count} 列內容，從第 {first} 列開始；{words}"])

    def test_column_without_a_header_beside_the_items_is_named(self):
        """插入一欄寫測法、沒有補表頭：裡面的字不會進清單，要停下來指出。"""
        base = checklist_rows(ITEMS)  # 第 6 列是事前確認的題目，第 8 列起是測試項目，第 13 列起是統計區
        words = "有字，但這一欄的「測試平台」不是 PC 或 MOBILE；是說明就移到 B 欄，是測試結果就補上遊戲商與平台，都不是就刪掉這一欄"
        added = lambda at: [[*row[:at], "", *row[at:]] for row in base]
        for name, row, at in (("beside_an_item", 10, 2), ("beside_a_question", 6, 2), ("to_the_right_of_the_results", 10, 4)):
            with self.subTest(name):
                rows = added(at)
                rows[row - 1][at] = "看後台設定"
                self.assertEqual(self.problems(rows), [f"{'ABCDE'[at]}{row} {words}"])
        for name, head in (("merged_over_the_header", ("備註",) * 4), ("in_the_provider_row", ("", "", "備註", "")), ("a_platform_nobody_uses", ("示範站", "12/28", "甲", "備註"))):
            with self.subTest(name):  # 每一格表頭都有字，看起來像一間叫「備註」的遊戲商
                rows = [[*row, *extra] for row, extra in zip(base, [*([text] for text in head), *[[""]] * 20])]
                rows[5][4] = "看後台設定"
                self.assertEqual(self.problems(rows), [f"E6 {words}"])
        for name, row, cells in (("only_in_the_statistics", 13, ["", "已測試", "0", "", ""]), ("a_title_over_the_whole_table", 8, ["共用項目"] * 5)):
            with self.subTest(name):
                rows = added(2)
                rows[row - 1] = cells
                self.assertEqual(self.build(rows)[1].returncode, 0)

    def test_text_beside_a_section_title_is_named(self):
        """寫在區段標題那一列的字是整區的條件，不屬於任何一項，讀不進清單。"""
        words = "有字，但這一列是「測試內容」的標題，不會讀進清單；寫到各項目的說明，用不到就刪掉"
        for name, col in (("in_the_description", 1), ("in_a_result_column", 3)):
            with self.subTest(name):
                rows = checklist_rows(ITEMS)
                rows[6][col] = "全部用直版測"
                self.assertEqual(self.problems(rows), [f"{'ABCD'[col]}7 {words}"])
        merged = checklist_rows(ITEMS)
        merged[4], merged[6] = ["事前確認"] * 4, ["測試內容"] * 4
        self.assertEqual(self.build(merged)[1].returncode, 0)

    def test_statistics_may_be_merged_or_have_blank_rows(self):
        base = checklist_rows(ITEMS)
        above, labels = base[:-5], base[-5:]
        for name, rows in (
            ("label_merged_over_two_columns", [*above, *([row[1], *row[1:]] for row in labels)]),
            ("merged_and_read_from_a_csv", [*above, *([row[1], "", *row[2:]] for row in labels)]),
            ("a_blank_row_between", [*above, labels[0], [""] * 4, *labels[1:]]),
        ):
            with self.subTest(name):
                s, r = self.build(rows)
                self.assertEqual(r.returncode, 0, r.stderr)
                c = snap(s)["checklists"]["真人"]
                self.assertEqual((len(c["items"]), set(c["stats"]["rows"])), (5, {"已測試", "通過", "未通過", "無法測試", "無此功能"}))

    def test_capture_of_another_tab_is_refused(self):
        self.refused(*self.build(checklist_rows(ITEMS), gid="99"))

    def test_missing_capture_is_refused(self):
        s, _ = self.prepare()
        self.refused(s, run("build_snapshot.py", "--session", s))

    def test_capture_edited_after_the_fact_is_refused(self):
        def text(j):
            j["rows"][8][1] = "改過"

        def row(j):
            del j["rows"][8]
            del j["nums"][8]

        for name, change in (("text", text), ("row_removed", row)):
            with self.subTest(name):
                s, raw = self.prepare()
                f = put_capture(self, raw, "checklist-真人", checklist_rows(ITEMS), gid="11")
                j = load(f)
                change(j)
                write_json(f, j)
                self.refused(s, run("build_snapshot.py", "--session", s))

    def test_csv_capture_with_a_merged_provider_cell(self):
        rows = checklist_rows(ITEMS, providers=(("甲", "PC"), ("", "MOBILE")))
        for gid, rc in (("11", 0), ("12", 2)):
            with self.subTest(gid):
                s, raw = self.prepare()
                f = os.path.join(raw, "t.csv")
                with open(f, "w", encoding="utf-8-sig", newline="") as fh:
                    import csv

                    csv.writer(fh).writerows(rows)
                self.assertEqual(
                    run(
                        "sheet_capture.py",
                        "put-csv",
                        "--dir",
                        raw,
                        "--name",
                        "checklist-真人",
                        "--file",
                        f,
                        "--book-id",
                        "BOOKPROV0001",
                        "--gid",
                        gid,
                    ).returncode,
                    0,
                )
                r = run("build_snapshot.py", "--session", s)
                self.assertEqual(r.returncode, rc)
                if rc == 0:
                    c = snap(s)["checklists"]["真人"]
                    self.assertEqual(([x["provider"] for x in c["columns"]], c["source"], c["hidden_known"]), (["甲", "甲"], "csv", False))


class Canonicalise(unittest.TestCase):
    TABLE = [
        ("看樣板商入口", ["樣板商"], "看{遊戲商}入口", {"樣板商": 1}),
        ("ZED9 與 zed9", ["Zed9"], "{遊戲商} 與 {遊戲商}", {"Zed9": 2}),
        ("aqxb 到 QX 大廳", ["QX"], "aqxb 到 {遊戲商} 大廳", {"QX": 1}),
        ("QX電子、QX2、(QX)", ["QX"], "{遊戲商}電子、QX2、({遊戲商})", {"QX": 2}),
        ("A+ (電子) 入口", ["A+ (電子)"], "{遊戲商} 入口", {"A+ (電子)": 1}),
        ("甲乙 與 甲", ["甲", "甲乙"], "{遊戲商} 與 {遊戲商}", {"甲": 1, "甲乙": 1}),
        ("看樣板商入口", ["樣板商", "遊戲"], "看{遊戲商}入口", {"樣板商": 1, "遊戲": 0}),
        ("沒有名稱", ["樣板商", ""], "沒有名稱", {"樣板商": 0}),
        ("QX 與 qx", ["qx", "QX"], "{遊戲商} 與 {遊戲商}", {"qx": 2, "QX": 0}),
        ("QX 與 qx", ["QX", "qx"], "{遊戲商} 與 {遊戲商}", {"QX": 2, "qx": 0}),
    ]

    def test_table(self):
        import build_snapshot

        for text, names, want, counts in self.TABLE:
            with self.subTest(text, names=names):
                self.assertEqual(build_snapshot.canonicalise(text, names), (want, counts))

    def test_result_does_not_depend_on_the_hash_seed(self):
        probe = os.path.join(temp_dir(self), "probe.py")
        write_text(probe, f"import json, sys\nsys.path.insert(0, {CK!r})\nfrom sheet_parse import canonicalise\n"
                          "print(json.dumps({'ok': True, 'counts': canonicalise('QX', ['qx', 'QX', 'Qx', 'qX'])[1]}))\n")
        for seed in "0123":
            with self.subTest(seed):
                self.assertEqual(last_json(run(probe, env={"PYTHONHASHSEED": seed}))["counts"], {"qx": 1, "QX": 0, "Qx": 0, "qX": 0})

    def test_near_misses(self):
        import build_snapshot

        for text, name, n in (
            ("看 zed 99 入口", "Zed99", 1),
            ("Zed-99、ＺＥＤ９９", "Zed99", 2),
            ("Zed99AB 大廳", "Zed99", 1),
            ("看{遊戲商}入口", "Zed99", 0),
            ("樣板 商", "樣板商", 1),
            ("aqxb", "QX", 0),
            ("Q X", "QX", 1),
            ("QX2、QXAB", "QX", 2),
            ("看樣板商 （電子）", "樣板商（電子）", 1),
            ("樣板\n商、樣\u200b板商", "樣板商", 2),
            ("樣板\u200b 商", "樣\u200b板商", 1),
            ("ZedNine、Zed-Nine、zed_nine", "Zed Nine", 3),
            ("Zed Nine", "Zed-Nine", 1),
            ("樣板{遊戲商}商", "樣板商", 0),
            ("a . b", ".", 1),
            ("樣板・商、樣板/商、樣板–商、樣板～商、樣板|商", "樣板商", 5),
            ("樣\u00ad板商、樣\u200e板商、樣\u202a板商、樣\u2060板商、樣\u061c板商", "樣板商", 5),
            ("Zed–Nine、Zed/Nine、Zed, Nine", "ZedNine", 3),
            ("QX、Q", "Q-X", 1),
            ("樣板的商", "樣板商", 0),
        ):
            with self.subTest(text):
                self.assertEqual(len(build_snapshot.near_misses(text, name)), n)


class Cases(unittest.TestCase):
    def ok(self, *a, **kw):
        s, home, r = case_session(self, *a, **kw)
        self.assertEqual(r.returncode, 0, r.stderr)
        return snap(s)["cases"]

    def refused(self, *a, **kw):
        s, _, r = case_session(self, *a, **kw)
        self.assertEqual(r.returncode, 2)
        self.assertFalse(os.path.exists(os.path.join(s, "lists", "test-list.json")))
        return " ".join(last_json(r)["problems"])

    def test_template_name_becomes_the_placeholder_and_is_counted(self):
        c = self.ok()
        src = c["sources"]["甲"]
        self.assertEqual([i["id"] for i in c["items"]], ["case/1", "case/2", "case/3"])
        self.assertEqual((c["items"][0]["action"], c["items"][0]["expected"]), ("看{遊戲商}的遊戲商入口", "有{遊戲商}入口、圖片正常"))
        self.assertEqual(c["items"][1]["path"], ["遊戲入口", "遊戲列表", "圖與名稱"])
        self.assertEqual((src["from"], src["replaced"], src["leftover_template_name"], src["near_misses"]), ("template_cases", {"樣板商": 3}, 0, []))
        self.assertEqual(src["site_columns"], [{"col": 7, "label": "示範站"}])
        self.assertEqual(src["rows"]["case/2"], 3)

    def test_name_in_the_group_column_and_other_spellings(self):
        c = self.ok(cases_rows([("樣板商入口", "大廳", "", "看樣板商入口", "有 樣板 商 入口")]))
        src = c["sources"]["甲"]
        self.assertEqual((c["items"][0]["path"], src["replaced"]), (["{遊戲商}入口", "大廳", ""], {"樣板商": 2}))
        self.assertEqual([(m["id"], m["field"]) for m in src["near_misses"]], [("case/1", "expected")])

    def test_invisible_characters_inside_the_name(self):
        plain = self.ok()
        c = self.ok(cases_rows([tuple(x.replace("樣板商", "樣\u200b板商") for x in case) for case in CASES]))
        self.assertEqual((c["items"], c["sources"]["甲"]["replaced"]), (plain["items"], {"樣板商": 3}))

    def test_name_written_with_another_symbol_is_listed(self):
        for symbol in "・/–":
            with self.subTest(symbol):
                c = self.ok(cases_rows([*CASES, ("入口", "", "", f"看樣板{symbol}商的大廳", "看得到")]))
                self.assertEqual([(m["id"], m["field"], m["text"]) for m in c["sources"]["甲"]["near_misses"]], [("case/4", "action", f"樣板{symbol}商")])

    def test_every_invisible_character_inside_the_name(self):
        plain = self.ok()
        for code in (0x00AD, 0x061C, 0x200E, 0x202A, 0x202E, 0x2060, 0x2066):
            with self.subTest(hex(code)):
                c = self.ok(cases_rows([tuple(x.replace("樣板商", f"樣{chr(code)}板商") for x in case) for case in CASES]))
                self.assertEqual((c["items"], c["sources"]["甲"]["replaced"]), (plain["items"], {"樣板商": 3}))

    def test_name_broken_over_two_lines_is_listed(self):
        src = self.ok(cases_rows([CASES[0], ("入口", "", "", "看圖片", "有樣板\n商入口")]))["sources"]["甲"]
        self.assertEqual([(m["id"], m["field"]) for m in src["near_misses"]], [("case/2", "expected")])

    def test_same_cases_for_another_provider_have_the_same_hashes(self):
        a, b = self.ok(provider="甲"), self.ok(provider="乙")
        self.assertEqual([i["hash"] for i in a["items"]], [i["hash"] for i in b["items"]])
        self.assertEqual(a["list_sha256"], b["list_sha256"])

    def test_two_providers_with_the_same_cases_share_one_list(self):
        mine = cases_rows([tuple(x.replace("樣板商", "甲") for x in c) for c in CASES])
        c = self.ok({"甲": mine, "乙": cases_rows(CASES)}, providers=[("甲", "電子"), ("乙", "電子")], book=({"name": "測試案例-甲", "gid": "15"},))
        self.assertEqual(len(c["items"]), 3)
        self.assertEqual((c["sources"]["甲"]["replaced"], c["sources"]["乙"]["replaced"]), ({"甲": 3, "樣板商": 0}, {"樣板商": 3}))

    def test_two_providers_with_different_cases_are_refused(self):
        text = self.refused(
            {"甲": cases_rows(CASES[:1]), "乙": cases_rows(CASES)},
            providers=[("甲", "電子"), ("乙", "電子")],
            book=({"name": "測試案例-甲", "gid": "15"},),
        )
        self.assertIn("甲", text)
        self.assertIn("乙", text)

    def test_template_without_the_configured_name_is_refused(self):
        self.assertIn("TEMPLATE_CASES_NAME", self.refused(cases_rows([tuple(x.replace("樣板商", "別的字") for x in c) for c in CASES])))

    def test_template_that_names_no_provider(self):
        self.assertEqual(
            self.ok(env_text=GOOD_ENV.replace("TEMPLATE_CASES_NAME=樣板商", "TEMPLATE_CASES_NAME=none"))["items"][0]["action"], "看樣板商的遊戲商入口"
        )

    def test_no_case_template_configured(self):
        self.assertIs(self.ok(env_text=NO_CASES_ENV), None)  # and no case tab in the workbook: no cases
        c = self.ok(cases_rows([("入口", "", "", "看甲入口", "有入口")]), env_text=NO_CASES_ENV, book=({"name": "測試案例", "gid": "15"},))
        src = c["sources"]["甲"]
        self.assertEqual(
            (c["items"][0]["action"], src["replaced"], src["leftover_template_name"], src["near_misses"]), ("看{遊戲商}入口", {"甲": 1}, 0, [])
        )

    def test_case_tab_in_the_workbook_wins_and_leftover_template_name_is_counted(self):
        c = self.ok(
            cases_rows([("遊戲入口", "遊戲商入口", "電腦版", "看甲的遊戲商入口", "有樣板商入口、圖片正常")]),
            book=({"name": "測試案例", "gid": "15"},),
        )
        src = c["sources"]["甲"]
        self.assertEqual((src["from"], src["gid"], src["leftover_template_name"]), ("book", "15", 1))
        self.assertEqual((c["items"][0]["action"], c["items"][0]["expected"]), ("看{遊戲商}的遊戲商入口", "有{遊戲商}入口、圖片正常"))
        self.assertEqual(
            self.ok(provider="樣板商", book=({"name": "測試案例", "gid": "15"},))["sources"]["樣板商"]["leftover_template_name"], 0
        )  # the provider the template was written for: nothing is left over

    def test_provider_name_with_pattern_characters(self):
        import common

        name = "A+ (電子)\\1"
        c = self.ok(cases_rows([("遊戲入口", "入口", "", f"看 {name} 入口", "有入口")]), provider=name, book=({"name": "測試案例", "gid": "15"},))
        action = c["items"][0]["action"]
        self.assertEqual(action, "看 {遊戲商} 入口")
        self.assertEqual(common.fill_name(action, name), f"看 {name} 入口")

    def test_blank_group_cells_mean_the_row_above(self):
        full = cases_rows(
            [("甲組", "一", "", "看樣板商", "好"), ("甲組", "一", "", "看圖", "好"), ("甲組", "二", "", "看字", "好"), ("乙組", "", "", "看色", "好")]
        )
        blank = [list(r) for r in full]
        blank[2][1] = blank[2][2] = ""
        blank[3][1] = ""  # as typed by hand, or a csv of merged cells
        merged = [list(r) for r in full]
        merged[2][2] = ""  # the reader repeats a merged 主測試項目 on every row
        a, b, c = self.ok(full), self.ok(blank), self.ok(merged)
        self.assertEqual([i["path"] for i in b["items"]], [["甲組", "一", ""], ["甲組", "一", ""], ["甲組", "二", ""], ["乙組", "", ""]])
        self.assertEqual(a["list_sha256"], b["list_sha256"])
        self.assertEqual(a["list_sha256"], c["list_sha256"])

    def test_result_cells_already_in_the_tab(self):
        rows = cases_rows(CASES)
        rows[1][6], rows[3][6] = "PASS", " PASS "
        self.assertEqual(self.ok(rows)["sources"]["甲"]["values_seen"], ["PASS"])

    def test_number_gap_names_the_hidden_rows(self):
        import build_snapshot

        rows = cases_rows(CASES)
        parsed, problems = build_snapshot.parse_cases(
            {"rows": [rows[0], rows[1], rows[3]], "nums": [1, 2, 48], "hidden_rows": [47], "hidden_known": True}, []
        )
        self.assertIs(parsed, None)
        self.assertEqual(problems, ["第 48 列：項次是 3，應該是 2（隱藏的列：第 47 列）"])

    def test_first_wrong_number_is_named(self):
        base = cases_rows(CASES)
        for name, numbers, where in (("skipped", ["1", "2", "4"], "第 4 列：項次是 4，應該是 3"), ("repeated", ["1", "2", "2"], "第 4 列：項次是 2，應該是 3"),
                                     ("moved", ["1", "3", "2"], "第 3 列：項次是 3，應該是 2"), ("starts_at_two", ["2", "3", "4"], "第 2 列：項次是 2，應該是 1")):
            with self.subTest(name):
                self.assertEqual(self.problems([base[0], *([number, *row[1:]] for number, row in zip(numbers, base[1:]))]), [where])
        self.assertEqual(self.problems(base[:1]), ["沒有任何一項 case"])

    def problems(self, rows, source="browser"):
        import build_snapshot

        capture = {"rows": rows, "nums": list(range(1, len(rows) + 1)), "hidden_rows": [], "source": source}
        parsed, problems = build_snapshot.parse_cases(capture, [])
        self.assertIs(parsed, None)
        return problems

    def test_number_column_without_a_header(self):
        """項次的表頭是空的，下面都是編號：認得。"""
        base = cases_rows(CASES)
        blank = [["", *base[0][1:]], *base[1:]]
        c = self.ok(blank)
        self.assertEqual((c["items"], c["sources"]["甲"]["columns"]["no"]), (self.ok(base)["items"], 1))
        words = [blank[0], *(["入口", *row[1:]] for row in base[1:])]
        two = [["", *row] if n == 0 else [row[0], *row] for n, row in enumerate(blank)]
        beside = [["", *base[0]], *([row[0], *row] for row in base[1:])]
        for name, rows, first in (("cells_are_not_numbers", words, "第一列表頭沒有「項次」"), ("two_such_columns", two, "第一列表頭沒有「項次」"),
                                  ("beside_the_real_one", beside, "第一列表頭 A1 空白，但 A2 有字")):
            with self.subTest(name):
                self.assertTrue(self.problems(rows)[0].startswith(first), self.problems(rows))

    def test_numbers_written_in_other_ways(self):
        rows = cases_rows(CASES)
        rows[1][0], rows[2][0], rows[3][0] = "１", "2.", "3.0"
        self.assertEqual(self.ok(rows)["items"], self.ok()["items"])
        for wrong in ("3.5", "第3項", "-3"):
            with self.subTest(wrong):
                self.assertEqual(self.problems([*rows[:3], [wrong, *rows[3][1:]]]), [f"第 4 列：項次不是數字：{wrong}"])

    def test_title_of_a_group_stays_in_front_of_its_cases(self):
        """標題常常是整組的條件（例如維護中）：下面的 case 有自己的主測試項目時也要留著。"""
        base = cases_rows([*CASES[:2], ("遊戲入口", "遊戲列表", "名稱", "看名稱", "正確")])
        plain = self.ok(base)["items"]
        for name, title in (("in_its_own_column", ["", "維護中", *[""] * 6]), ("merged_across_the_table", ["維護中"] * 8), ("from_a_csv", ["維護中", *[""] * 7])):
            with self.subTest(name):
                items = self.ok([*base[:2], title, *base[2:]])["items"]
                self.assertEqual([item["path"] for item in items], [plain[0]["path"], ["維護中", *plain[1]["path"]], ["維護中", *plain[2]["path"]]])
                self.assertEqual([item["hash"] == before["hash"] for item, before in zip(items, plain)], [True, False, False])

    def test_which_rows_were_taken_as_titles_is_kept(self):
        """漏了項次、只寫在一格的 case 看起來也是標題：每一個標題蓋到哪幾項都要留著，給測試人員看。"""
        base, rest = cases_rows(CASES), [""] * 6
        source = self.ok([*base[:2], ["", "看樣板商有沒有搜尋", *rest], *base[2:]])["sources"]["甲"]
        self.assertEqual((source["group_titles"], source["replaced"]), ([{"row": 3, "title": "看{遊戲商}有沒有搜尋", "cases": [2, 3]}], {"樣板商": 5}))
        self.assertEqual(self.ok()["sources"]["甲"]["group_titles"], [])

    def test_merged_cell_over_an_empty_row_is_not_a_title(self):
        """合併的主測試項目往下多蓋一列空白列：讀起來跟標題一樣，不能加在後面別的主測試項目前面。"""
        base, rest = cases_rows(CASES), [""] * 6
        plain, extra = self.ok(base)["items"], ["", "遊戲入口", *rest]
        for name, rows, row in (("in_the_middle", [*base[:2], extra, *base[2:]], 3), ("before_another_group", [*base[:3], extra, base[3]], 4),
                                ("at_the_end", [*base, ["", "開遊戲並下注", *rest]], 5)):
            with self.subTest(name):
                found = self.ok(rows)
                self.assertEqual(found["items"], plain)
                self.assertEqual([(title["row"], title["cases"]) for title in found["sources"]["甲"]["group_titles"]], [(row, [])])
        self.assertEqual(self.ok([*base[:2], [""] * 8, *base[2:]])["sources"]["甲"]["group_titles"], [])  # 整列空白的不用列出來
        for name, row, title in (("main_and_sub", ["", "遊戲入口", "遊戲列表", *rest[1:]], "遊戲入口／遊戲列表"), ("only_the_sub", ["", "", "遊戲列表", *rest[1:]], "遊戲列表"),
                                 ("all_three", ["", "遊戲入口", "遊戲列表", "圖與名稱", *rest[2:]], "遊戲入口／遊戲列表／圖與名稱")):
            with self.subTest(name):
                found = self.ok([*base[:3], row, row, base[3]])
                self.assertEqual((found["items"], found["sources"]["甲"]["group_titles"]), (plain, [{"row": n, "title": title, "cases": []} for n in (4, 5)]))
        for name, row in (("one_cell", ["", "維護中", *rest]), ("the_whole_width", ["維護中"] * 8), ("from_the_second_column", ["", *["維護中"] * 7])):
            with self.subTest(name):  # 標題自己合併成兩列
                two = self.ok([base[0], row, row, *base[1:]])
                self.assertEqual([title["cases"] for title in two["sources"]["甲"]["group_titles"]], [[1, 2, 3], []])
                self.assertEqual((two["items"][0]["path"][0], len(two["items"])), ("維護中", 3))
        s, raw = self.csv_session([*base[:3], extra, base[3]])  # csv 合併的只有第一格有字，所以這是真的標題
        self.assertEqual(snap(s)["cases"]["items"][2]["path"], ["遊戲入口", *plain[2]["path"]])

    def csv_session(self, rows):
        """test case 由 csv 讀入的資料夾，清單已經存檔。"""
        s, home, _ = case_session(self)
        entry = next(e for e in load(s, "lists", "tabs.json")["to_capture"] if e["key"] == "cases-甲")
        raw = os.path.join(s, "lists", "raw")
        put_csv(self, raw, entry["key"], rows, entry["book_id"], entry["gid"])
        r = call("build_snapshot.py", "--session", s, home=home)
        self.assertEqual(r.returncode, 0, r.stderr)
        return s, raw

    def test_title_without_cases_is_named(self):
        """寫在一格裡的 case 看起來跟標題一樣，不能當成沒有這一列。"""
        base, rest = cases_rows(CASES), [""] * 6
        alone = "下面沒有 case；是一項 case 就補上項次與其他欄，不是就刪掉這一列"
        number = "開頭是數字；是一項 case 就把項次與內容分開填，是標題就去掉前面的數字"
        for name, rows, want in (
            ("at_the_end", [*base, ["", "看大廳有沒有搜尋", *rest]], f"第 5 列：只有「看大廳有沒有搜尋」，{alone}"),
            ("above_another_title", [base[0], ["", "看搜尋", *rest], ["", "甲組", *rest], *base[1:]], f"第 2 列：只有「看搜尋」，{alone}"),
            ("with_its_number", [*base, ["4. 看遊戲名稱", "", *rest]], f"第 5 列：「4. 看遊戲名稱」{number}"),
            ("with_a_full_width_number", [*base[:3], ["", "３看遊戲名稱", *rest], base[3]], f"第 4 列：「３看遊戲名稱」{number}"),
        ):
            with self.subTest(name):
                self.assertEqual(self.problems(rows), [want])

    def test_blank_cells_that_take_the_meaning_away(self):
        base = cases_rows(CASES)
        merged = "；csv 裡合併的儲存格只有第一格有字，是合併的就取消合併，每一格都填上"
        for column, words in ((4, "測試內容空白"), (5, "預期結果空白")):
            rows = [list(row) for row in base]
            rows[2][column] = " "
            for source, note in (("browser", ""), ("csv", merged)):
                with self.subTest(words, source=source):
                    self.assertEqual(self.problems(rows, source), [f"第 3 列：{words}{note}"])
        same = [base[0], base[1], ["2", "", "", "", "看圖", "好", "", ""]]
        self.assertEqual(self.problems(same, "csv"), [f"第 3 列：主測試項目、次項目、子項目都空白{merged}"])
        same[2][3] = "圖片"
        self.assertEqual(self.ok(same)["items"][1]["path"], ["遊戲入口", "遊戲商入口", "圖片"])

    def test_csv_without_group_cells_is_accepted(self):
        """沒有這三欄、或整組都只靠標題的 csv：上面沒有可以合併的儲存格，不用補。"""
        base = [row[:1] + row[4:] for row in cases_rows(CASES)]
        s, _ = self.csv_session(base)
        self.assertEqual([item["path"] for item in snap(s)["cases"]["items"]], [["", "", ""]] * 3)
        titled = [cases_rows(CASES)[0], ["維護中", *[""] * 7], *([row[0], "", "", "", *row[4:]] for row in cases_rows(CASES)[1:])]
        s, _ = self.csv_session(titled)
        self.assertEqual([item["path"] for item in snap(s)["cases"]["items"]], [["維護中", "", ""]] * 3)
        below = [*cases_rows(CASES)[:2], ["維護中", *[""] * 7], *titled[3:]]
        s, _ = self.csv_session(below)  # 標題上面的 case 有寫主測試項目，跟標題下面的無關
        self.assertEqual([item["path"][0] for item in snap(s)["cases"]["items"]], ["遊戲入口", "維護中", "維護中"])

    def test_column_without_a_header_right_of_the_expected_result(self):
        """預期結果合併成兩欄的 csv，或多加一欄忘了寫表頭：後面那一欄的字會不見。"""
        rows = [[*row[:6], "", *row[6:]] for row in cases_rows(CASES)]
        self.assertEqual(self.ok(rows)["items"], self.ok()["items"])
        self.assertEqual(len(self.ok([rows[0], ["維護中"] * 9, *rows[1:]])["items"]), 3)  # 橫跨整列的標題
        rows[2][6] = "後台：狀態為關閉"
        self.assertEqual(self.problems(rows), ["第一列表頭 G1 空白，但 G3 有字；補上表頭，是合併的儲存格就取消合併"])

    def test_text_in_any_column_without_a_number_is_named(self):
        """只有次項目、備註或結果有字的列，不能當成沒有這一列。"""
        base = cases_rows(CASES)  # 4 列
        words = "是一項 case 就補上項次；是標題就只留標題，其他格清空；在表單上是空白列的話，是合併的儲存格蓋到，刪掉這一列"
        for name, row, where in (
            ("only_the_second_group", ["", "", "緊急維護", "", "", "", "", ""], "「次項目」"),
            ("two_groups", ["", "維護", "緊急維護", "", "", "", "", ""], "「主測試項目」「次項目」"),
            ("only_the_note", ["", "", "", "", "", "", "", "待補"], "「備註」"),
            ("only_the_result", ["", "", "", "", "", "", "PASS", ""], "「示範站」"),
            ("title_with_a_result", ["", "維護", "", "", "", "", "PASS", ""], "「主測試項目」「示範站」"),
        ):
            with self.subTest(name):
                self.assertEqual(self.problems([*base, row]), [f"第 5 列：項次空白，但{where}有字；{words}"])
        cleared = [*base[:3], ["", "", "", "", "", "", "PASS", "只剩結果"]]  # 最後一項的文字被清掉，項次仍然連續
        self.assertEqual(self.problems(cleared), [f"第 4 列：項次空白，但「示範站」「備註」有字；{words}"])
        self.assertEqual(self.problems([*base, base[3]]), ["第 5 列：項次是 3，應該是 4"])  # 同一列貼了兩次
        passed = [base[0], *[[*row[:6], "PASS", ""] for row in base[1:3]], ["", "", "", "", "", "", "PASS", ""]]  # 上一列的結果也是 PASS
        self.assertEqual(self.problems(passed), [f"第 4 列：項次空白，但「示範站」有字；{words}"])
        self.assertEqual(self.problems([*base, ["", "維護", "緊急維護", *[""] * 5]], "csv"), [f"第 5 列：項次空白，但「主測試項目」「次項目」有字；{words.split('；在表單上')[0]}"])

    def test_columns_left_of_the_expected_result_must_be_known(self):
        """改了名的欄位不能被當成某個站的結果欄，裡面的字會不見。"""
        base = cases_rows(CASES)
        renamed, blank, unused = ([list(r) for r in base] for _ in range(3))
        renamed[0][3], blank[0][3], unused[0][3] = "細項", "", ""
        for r in unused[1:]:
            r[3] = ""
        known = "「預期結果」左邊只能是：項次、主測試項目、次項目、子項目、測試內容、備註、對應全檢表"
        self.assertEqual(self.problems(renamed), [f"第一列表頭 D1「細項」不是認得的欄位；{known}"])
        self.assertEqual(self.problems(blank), [f"第一列表頭 D1 空白，但 D2 有字；{known}"])
        self.assertEqual(self.ok(unused)["items"][0]["path"], ["遊戲入口", "遊戲商入口", ""])

    def test_group_title_rows_count_for_the_rows_below(self):
        for name, title in (
            ("in_its_own_column", ["", "乙組"] + [""] * 6),
            ("merged_across_the_table", ["乙組"] * 8),
            ("merged_and_read_from_a_csv", ["乙組"] + [""] * 7),
        ):
            with self.subTest(name):
                rows = cases_rows([("甲組", "一", "", "看樣板商", "好"), ("", "", "", "看圖", "好")])
                rows.insert(2, title)
                c = self.ok(rows)
                self.assertEqual(([i["path"] for i in c["items"]], c["sources"]["甲"]["values_seen"]), ([["甲組", "一", ""], ["乙組", "", ""]], []))

    def test_index_and_applies(self):
        import build_snapshot as b

        s, _, _ = case_session(self, providers=[("甲", "電子"), ("乙", "捕魚")])
        t = snap(s)
        ix = b.index_items(t)
        self.assertEqual(len(ix), 15)  # 2 types × (5 items + 1 pre-check) + 3 cases
        self.assertEqual(
            (ix["case/1"]["name"], ix["case/1"]["label"], ix["case/1"]["text"]),
            ("case 1", "case 1 遊戲入口／遊戲商入口／電腦版：看{遊戲商}的遊戲商入口", "遊戲入口／遊戲商入口／電腦版；看{遊戲商}的遊戲商入口；預期：有{遊戲商}入口、圖片正常"),
        )
        a, z = {"name": "甲", "type": "電子"}, {"name": "乙", "type": "捕魚"}
        self.assertEqual(
            [b.applies(t, i, p) for i, p in (("case/1", a), ("case/1", z), ("捕魚/測試內容/廠商名稱#1", a), ("捕魚/測試內容/廠商名稱#1", z))],
            [True, False, False, True],
        )

    def test_two_items_with_one_name_can_be_told_apart(self):
        import build_snapshot as b

        ix = b.index_items(snap(case_session(self, items=ITEMS + [("廠商名稱", "另一處")])[0]))
        self.assertEqual([ix[f"電子/測試內容/廠商名稱#{k}"]["label"] for k in (1, 2)], ["廠商名稱（第 1 個）", "廠商名稱（第 2 個）"])
        self.assertEqual(ix["電子/測試內容/遊戲動畫#1"]["label"], "遊戲動畫")

    def test_label_of_a_case_with_line_breaks_is_one_line(self):
        import build_snapshot as b

        ix = b.index_items(snap(case_session(self, cases_rows([("入口", "", "", "看樣板商\n再看圖片", "好")]))[0]))
        self.assertEqual((ix["case/1"]["label"], ix["case/1"]["text"]), ("case 1 入口：看{遊戲商} 再看圖片", "入口；看{遊戲商}\n再看圖片；預期：好"))

    def test_link_column(self):
        rows = cases_rows(CASES, link_col=True)
        rows[1][-1] = "廠商入口圖、廠商名稱"
        self.assertEqual(self.ok(rows)["items"][0]["links"], ["廠商入口圖", "廠商名稱"])

    def test_red_samples(self):
        base = cases_rows(CASES)
        copy = lambda: [list(r) for r in base]
        gap, dup, empty, nohdr, nonum = copy(), copy(), copy(), copy(), copy()
        gap[3][0] = "4"
        dup[3][0] = "2"
        empty[2][4] = ""
        nohdr[0][5] = "預期"
        nonum.append(["", "維護", "", "", "新加的還沒編號", "進不去", "", ""])
        only_expected = copy()
        only_expected.append(["", "", "", "", "", "只有預期", "", ""])
        for name, rows in (
            ("number_gap", gap),
            ("number_repeated", dup),
            ("action_blank", empty),
            ("header_renamed", nohdr),
            ("content_without_a_number", nonum),
            ("expected_without_a_number", only_expected),
        ):
            with self.subTest(name):
                self.refused(rows)
        for name, row, why in (
            ("same_text_in_two_separate_cells", ["", "緊急維護", "", "", "緊急維護", "", "", ""], "項次空白"),
            ("only_the_detail_column", ["", "維護", "", "維護中不能進入遊戲", "", "", "", ""], "項次空白"),
            ("number_with_a_letter", ["4a", "維護", "", "", "開啟維護", "進不去", "", ""], "項次不是數字：4a"),
        ):
            with self.subTest(name):
                text = self.refused(base + [row])
                self.assertIn("第 5 列", text)
                self.assertIn(why, text)
        twice = [r + [r[5]] for r in base]
        self.assertIn("第一列表頭 F1、I1 都是「預期結果」；是合併的儲存格就取消合併，不是就改掉其中一個", self.refused(twice))
        self.assertEqual(len(self.ok([r + [r[7]] for r in base])["items"]), 3)  # 備註合併成兩欄：內容用不到，不必擋
        self.refused(
            base[:1], book=({"name": "測試案例", "gid": "15"},)
        )  # a tab with only its header row (from the workbook, so that the template name is not what refuses it)


class Diff(unittest.TestCase):
    MORE = ("維護", "緊急維護", "", "開啟維護", "進不去")

    def test_first_use_then_compared_with_the_last_confirmed_lists(self):
        s1, home, r1 = case_session(self)
        self.assertEqual(last_json(r1)["diff_counts"], {"checklist/電子": {"first_use": True}, "cases": {"first_use": True}})
        remember(home, s1)
        changed = [CASES[0], CASES[1][:4] + ("圖片正常沒有破圖",), self.MORE]
        d = snap(case_session(self, cases_rows(changed), provider="乙", home=home)[0])["diff"]  # another provider, same lists
        self.assertEqual(d["cases"], {"first_use": False, "added": ["case/3"], "removed": [{"id": "case/3", "label": self.label(3, CASES[2])}],
                                      "changed": {"case/2": self.label(2, CASES[1])}, "renumbered": []})
        self.assertEqual(d["checklist/電子"], {"first_use": False, "added": [], "removed": [], "changed": {}, "renumbered": []})

    @staticmethod
    def label(number, case):
        """一項 case 存進清單時的名稱。"""
        path = "／".join(text for text in case[:3] if text)
        return f"case {number} {path}：{case[3]}".replace("樣板商", "{遊戲商}")

    def test_cases_are_compared_by_their_content_not_by_their_number(self):
        """中間刪掉或多加一項，後面的項次都會跟著改：要說出是哪一項，其他的只是項次不同。"""
        a, b, c = CASES
        d, new_b = self.MORE, (*b[:3], "看樣板商底下每款遊戲的圖片", b[4])
        gone = lambda number, case: {"id": f"case/{number}", "label": self.label(number, case)}
        for name, before, now, want in (
            ("deleted_in_the_middle", (a, b, c, d), (a, c, d), dict(removed=[gone(2, b)], renumbered=["case/2", "case/3"])),
            ("added_in_the_middle", (a, b, c), (a, d, b, c), dict(added=["case/2"], renumbered=["case/3", "case/4"])),
            ("two_changed_places", (a, b, c), (b, a, c), dict(renumbered=["case/1", "case/2"])),
            ("deleted_and_the_next_one_rewritten", (a, b, c, d), (new_b, c, d), dict(removed=[gone(1, a)], changed={"case/1": self.label(2, b)}, renumbered=["case/2", "case/3"])),
            ("one_of_two_with_the_same_text", (a, b, b), (a, b), dict(removed=[gone(3, b)])),
            ("only_the_expected_result", (a, b, c), (a, (*b[:4], "圖片正常沒有破圖"), c), dict(changed={"case/2": self.label(2, b)})),
            ("two_with_the_same_text_both_changed", (b, b), ((*b[:4], "沒有破圖"),) * 2, dict(changed={"case/1": self.label(1, b), "case/2": self.label(2, b)})),
            ("two_that_look_like_the_same_old_one", (a, b), (a, (*b[:4], "沒有破圖"), new_b), dict(added=["case/3"], changed={"case/2": self.label(2, b)})),
        ):
            with self.subTest(name):
                s, home, _ = case_session(self, cases_rows(before))
                remember(home, s)
                found = snap(case_session(self, cases_rows(now), home=home)[0])["diff"]["cases"]
                self.assertEqual(found, {"first_use": False, "added": [], "removed": [], "changed": {}, "renumbered": [], **want})

    def test_half_of_the_text_must_be_the_same(self):
        import build_snapshot

        case = lambda sha256, text: {"case/1": {"hash": sha256, "label": f"case 1 {text}"}}
        for before, now, want in (("甲乙", "甲丙", {"case/1": "case/1"}), ("甲乙丙", "甲丁戊", {})):
            with self.subTest(now):
                self.assertEqual(build_snapshot._same_cases(case("a", before), case("b", now)), want)

    def test_checklist_items_are_compared_by_their_name(self):
        """全檢表照名稱對：改名就是少一項、多一項，文字再像也一樣；只改說明的才算修改。"""
        s1, home = std_session(self)
        remember(home, s1)
        renamed, described = ("遊戲動畫效果", ITEMS[4][1]), (ITEMS[0][0], "說明改了")
        diff = snap(std_session(self, home=home, items=[described, *ITEMS[1:4], renamed])[0])["diff"]["checklist/電子"]
        prefix = "電子/測試內容/"
        self.assertEqual((diff["added"], [item["id"] for item in diff["removed"]], list(diff["changed"]), diff["renumbered"]),
                         ([prefix + "遊戲動畫效果#1"], [prefix + "遊戲動畫#1"], [prefix + "廠商入口圖#1"], []))

    def test_only_confirmed_lists_are_remembered(self):
        s1, home, _ = case_session(self)
        remember(home, s1)
        self.assertEqual(
            snap(case_session(self, cases_rows(CASES[:2]), home=home)[0])["diff"]["cases"]["removed"],
            [{"id": "case/3", "label": "case 3 開遊戲並下注／下注／每款遊戲：每款遊戲下一注"}],
        )  # never confirmed
        d = snap(case_session(self, cases_rows(CASES + [self.MORE]), home=home)[0])["diff"]["cases"]
        self.assertEqual((d["added"], d["removed"]), (["case/4"], []))  # still compared with s1

    def test_remembering_one_list_keeps_the_others(self):
        s1, home, _ = case_session(self)
        remember(home, s1)
        s2, _, _ = case_session(self, providers=[("乙", "捕魚")], home=home)
        remember(home, s2)
        d = snap(case_session(self, providers=[("甲", "電子"), ("乙", "捕魚")], home=home)[0])["diff"]
        self.assertEqual({k: x["first_use"] for k, x in d.items()}, {"checklist/電子": False, "checklist/捕魚": False, "cases": False})

    def test_damaged_file_of_confirmed_lists_is_named(self):
        for name, text in (("not_json", '{"lists": '), ("another_shape", '{"lists": {"cases": []}}'), ("no_lists", "{}")):
            with self.subTest(name):
                home = temp_dir(self)
                write_text(os.path.join(home, "lists-seen.json"), text)
                s, _, r = case_session(self, home=home)
                self.assertEqual((r.returncode, os.path.exists(os.path.join(s, "lists", "test-list.json"))), (2, False))
                self.assertIn("lists-seen.json", last_json(r)["problems"][0])

    def test_unreadable_file_of_confirmed_lists_is_named(self):
        home = temp_dir(self)
        os.mkdir(os.path.join(home, "lists-seen.json"))  # 讀它會丟 OSError，跟檔案被鎖住時一樣
        s, _, r = case_session(self, home=home)
        self.assertEqual((r.returncode, os.path.exists(os.path.join(s, "lists", "test-list.json"))), (2, False))
        problem, = last_json(r)["problems"]
        self.assertIn("lists-seen.json", problem)
        self.assertIn("關掉後再執行一次", problem)
        self.assertNotIn("book_tabs.py", problem)

    def test_folder_without_the_tab_list(self):
        s, _ = mk_session(self)
        problem, = last_json(run("build_snapshot.py", "--session", s))["problems"]
        self.assertIn("book_tabs.py", problem)

    def test_list_that_cannot_be_written(self):
        s, _, _ = case_session(self)
        with mock.patch("common.write_json_atomic", side_effect=PermissionError(13, "檔案正在使用中", "test-list.json")):
            problem, = last_json(call("build_snapshot.py", "--session", s))["problems"]
        self.assertIn("寫不進", problem)

    def test_snapshot_hash_ignores_build_time_and_diff(self):
        s1, home, _ = case_session(self)
        a = snap(s1)["sha256"]
        remember(home, s1)
        self.assertEqual(snap(case_session(self, home=home)[0])["sha256"], a)


if __name__ == "__main__":
    unittest.main()
