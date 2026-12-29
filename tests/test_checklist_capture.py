# -*- coding: utf-8 -*-
"""scripts/checklist 的 sheet_reader.js（在瀏覽器讀試算表）與 sheet_capture.py（核對後存檔）測試。

網頁與內容全部是編造的，不連網路。
- Capture：每一項核對都有必須擋下與應該通過的樣本；擋下時不寫任何檔。
- ReaderJs：用 node 執行讀取腳本，輸出要跟 Python 組出來的逐字相同，兩端算的核對碼也要相同。
"""
import os, sys
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from checklist_samples import *  # noqa: E402,F403

ODD = [["項目", "說明"], ["第一行\n第二行", '引號"與\\反斜線'], ["表情😀", "零寬\u200b字元"], ["=SUM(A1)", ""]]


class Capture(unittest.TestCase):
    def setUp(self):
        self.d = tempfile.mkdtemp()
        self.addCleanup(shutil.rmtree, self.d, True)

    def piece(self, i, text, sent=None):
        return run("sheet_capture.py", "piece", "--dir", self.d, "--name", "k", "--index", str(i), "--check", check_code(text),
                   stdin=text if sent is None else sent).returncode

    def put(self, text, sha=None, rh=None, pieces=None, count=None):
        args = ["put", "--dir", self.d, "--name", "k", "--check", sha or check_code(text), "--reader-check", rh or reader_check()]
        if pieces is None:
            f = os.path.join(self.d, "in.json")
            with open(f, "w", encoding="utf-8", newline="") as h:
                h.write(text)
            args += ["--file", f]
        else:
            for i, c in pieces:
                self.assertEqual(self.piece(i, c), 0)
            args += ["--pieces", str(len(pieces) if count is None else count)]
        return run("sheet_capture.py", *args)

    def test_odd_characters_survive(self):
        r = self.put(sheet_payload(ODD, gid="77"))
        self.assertEqual(r.returncode, 0, r.stderr)
        c = load(self.d, "k.json")
        self.assertEqual((c["rows"], c["book_id"], c["gid"], c["source"], c["hidden_known"]), (ODD, "BOOKPROV0001", "77", "browser", True))

    def test_hidden_rows_from_row_numbers(self):
        for nums, hidden in (([1, 2, 5], [3, 4]), ([2, 3, 5], [1, 4]), ([1, 2, 3], [])):
            with self.subTest(nums):
                self.put(sheet_payload([["a"], ["b"], ["c"]], nums))
                self.assertEqual(load(self.d, "k.json")["hidden_rows"], hidden)

    def test_twelve_pieces_in_any_order_with_trailing_line_breaks(self):
        t = sheet_payload(ODD + [["a b", " c "]] * 6)
        size = -(-len(t) // 12)
        parts = [t[i * size:(i + 1) * size] for i in range(12)]
        self.assertTrue(all(parts) and "".join(parts) == t)
        for i in reversed(range(12)):
            self.assertEqual(self.piece(i, parts[i], sent=parts[i] + ("\r\n" if i % 2 else "\n")), 0)
        self.assertEqual(self.put(t, pieces=[], count=12).returncode, 0)

    def test_piece_ending_in_a_space_keeps_it(self):
        t = sheet_payload([["a b"]])
        i = t.index("a b") + 2
        self.assertEqual(self.put(t, pieces=[(0, t[:i]), (1, t[i:])]).returncode, 0)

    def test_a_forgotten_piece_can_be_sent_afterwards(self):
        t = sheet_payload(ODD)
        for i, c in ((0, t[:20]), (2, t[40:])):
            self.piece(i, c)
        first = self.put(t, pieces=[], count=3)
        self.assertEqual(first.returncode, 2)
        self.assertIn("1", " ".join(last_json(first)["problems"]))
        self.assertEqual(self.piece(1, t[20:40]), 0)
        self.assertEqual(self.put(t, pieces=[], count=3).returncode, 0)

    def test_changed_piece_is_refused_at_once(self):
        self.assertEqual(self.piece(0, "abc", sent="abd"), 2)
        self.assertFalse(os.path.exists(os.path.join(self.d, ".pieces", "k")) and os.listdir(os.path.join(self.d, ".pieces", "k")))

    def test_retry_with_fewer_pieces_after_a_refusal(self):
        t = sheet_payload(ODD)
        self.assertEqual(self.put(t, sha="0" * 64, pieces=[(0, t[:20]), (1, t[20:40]), (2, t[40:])]).returncode, 2)
        self.assertEqual(self.put(t, pieces=[], count=3).returncode, 2)  # 被擋下的那次送的各段已經刪除
        self.assertEqual(self.put(t, pieces=[(0, t[:50]), (1, t[50:])]).returncode, 0)

    def test_red_samples_write_nothing(self):
        t = sheet_payload(ODD)
        for name, kw in (
            ("content_changed", dict(text=t.replace("第一行", "第1行"), sha=check_code(t))),
            ("reader_changed", dict(text=t, rh="0" * 64)),
            ("incomplete_page", dict(text=sheet_payload(ODD, complete=False))),
            ("missing_piece", dict(text=t, pieces=[(0, t[:20]), (2, t[20:])], count=2)),
            ("row_numbers_not_increasing", dict(text=sheet_payload([["a"], ["b"]], [2, 2]))),
            ("lengths_differ", dict(text=sheet_payload([["a"], ["b"]], [1]))),
            ("cell_not_text", dict(text=sheet_payload([[1]]))),
            ("index_without_tabs", dict(text=index_payload("表單", []))),
            ("tab_without_gid", dict(text=index_payload("表單", [{"name": "電子", "gid": ""}]))),
            ("index_without_title", dict(text=index_payload("", [{"name": "電子", "gid": "1"}]))),
            ("no_rows", dict(text=sheet_payload([]))),
            ("row_number_zero", dict(text=sheet_payload([["a"], ["b"]], [0, 1]))),
            ("tab_without_name", dict(text=index_payload("表單", [{"name": "", "gid": "1"}]))),
            ("gid_not_digits", dict(text=index_payload("表單", [{"name": "電子", "gid": "1a"}]))),
        ):
            with self.subTest(name):
                self.assertEqual(self.put(**kw).returncode, 2)
                self.assertFalse(os.path.exists(os.path.join(self.d, "k.json")))

    def test_csv_and_typed_index(self):
        f = os.path.join(self.d, "t.csv")
        with open(f, "w", encoding="utf-8-sig", newline="") as h:
            h.write('a,"x\ny"\r\nb,c\r\n')
        self.assertEqual(run("sheet_capture.py", "put-csv", "--dir", self.d, "--name", "c", "--file", f, "--book-id", "BOOKPROV0001",
                             "--gid", "11").returncode, 0)
        c = load(self.d, "c.json")
        self.assertEqual((c["rows"], c["nums"], c["hidden_known"], c["source"], c["gid"]), ([["a", "x\ny"], ["b", "c"]], [1, 2], False, "csv", "11"))
        self.assertEqual(run("sheet_capture.py", "put-index", "--dir", self.d, "--name", "i", "--book-id", "BOOKPROV0001",
                             "--title", "表單", "--tab", "A=B=11", "--tab", "Buglist=14").returncode, 0)
        i = load(self.d, "i.json")
        self.assertEqual((i["tabs"], i["source"]), ([{"name": "A=B", "gid": "11"}, {"name": "Buglist", "gid": "14"}], "manual"))

    def test_long_numbers_in_a_csv_and_a_typed_index_are_saved_as_marks(self):
        """csv 與人工輸入的分頁清單，存檔時跟讀取腳本用同樣的換法，兩種讀法讀到的才一樣。12 個數字的不換；兩串不同的數字，記號不同。"""
        import sheet_capture
        f = os.path.join(self.d, "t.csv")
        with open(f, "w", encoding="utf-8-sig", newline="") as h:
            h.write('注單號：1234567890123456、6543210987654321,"1234-5678-9012-3456\n1234 5678 9012 3456"\r\n123456789012,甲\r\n')
        self.assertEqual(run("sheet_capture.py", "put-csv", "--dir", self.d, "--name", "c", "--file", f, "--book-id", "BOOKPROV0001",
                             "--gid", "11").returncode, 0)
        marked = [["注單號：〔數字16位#cb17f1f3〕、〔數字16位#1ad8ac53〕", "〔數字16位#6dd754dc〕\n〔數字16位#85841e81〕"], ["123456789012", "甲"]]
        self.assertEqual(load(self.d, "c.json")["rows"], marked)
        self.assertEqual(sheet_capture.load_capture(os.path.join(self.d, "c.json"))[1], [])
        self.assertEqual(run("sheet_capture.py", "put-index", "--dir", self.d, "--name", "i", "--book-id", "BOOKPROV0001",
                             "--title", "表單 1234567890123456", "--tab", "Case 1234-5678-9012-3456=11", "--tab", "Buglist 123456789012=14").returncode, 0)
        i = load(self.d, "i.json")
        self.assertEqual((i["title"], i["tabs"]), ("表單 〔數字16位#cb17f1f3〕", [{"name": "Case 〔數字16位#6dd754dc〕", "gid": "11"}, {"name": "Buglist 123456789012", "gid": "14"}]))

    def test_a_capture_saved_before_numbers_were_marked_can_still_be_compared(self):
        """更早存的擷取檔裡是原本的數字：marked_rows 換成記號，才能跟現在讀的比對。擷取檔本身不改；已經換過的再換一次不會變。"""
        import sheet_capture
        raw = [["注單號：1234567890123456", "123456789012"], ["1234567890123457", ""]]
        marked = [["注單號：〔數字16位#cb17f1f3〕", "123456789012"], ["〔數字16位#ca17f060〕", ""]]
        old, _ = sheet_capture.load_capture(put_capture(self, self.d, "old", raw))
        new, _ = sheet_capture.load_capture(put_capture(self, self.d, "new", marked))
        self.assertEqual((sheet_capture.marked_rows(old), sheet_capture.marked_rows(new), old["rows"]), (marked, marked, raw))
        self.assertNotEqual(old["sha256"], new["sha256"])

    def test_edited_capture_is_noticed_on_reading(self):
        import sheet_capture
        p = put_capture(self, self.d, "x", ODD)
        self.assertEqual(sheet_capture.load_capture(p)[1], [])
        j = load(p)
        del j["rows"][-1]
        del j["nums"][-1]
        with open(p, "w", encoding="utf-8") as h:
            json.dump(j, h, ensure_ascii=False)
        self.assertTrue(sheet_capture.load_capture(p)[1])

    def refused(self, r):
        """必須是程式自己擋下的；回傳各條說明。只看退出碼不夠：找不到程式檔時 Python 也是 2。"""
        self.assertEqual(r.returncode, 2, r.stdout + r.stderr)
        return last_json(r)["problems"]

    def test_each_refusal_says_why(self):
        t = sheet_payload(ODD)
        tab = {"name": "電子", "gid": "11"}
        for name, kw, why in (
            ("content_changed", dict(text=t, sha="0" * 12), "核對碼"),
            ("reader_changed", dict(text=t, rh="0" * 64), "sheet_reader.js"),
            ("missing_pieces", dict(text=t, pieces=[(0, t[:20]), (2, t[20:])], count=4), "第 1、3 段"),
            ("incomplete_page", dict(text=sheet_payload([], complete=False)), "沒有讀完整"),
            ("complete_is_a_text", dict(text=sheet_payload(ODD, complete="true")), "沒有讀完整"),
            ("no_rows", dict(text=sheet_payload([])), "一列都沒有"),
            ("no_text_in_any_cell", dict(text=sheet_payload([["", " "], ["\u200b"]])), "每一格都是空白"),
            ("cell_not_text", dict(text=sheet_payload([["a", 1]])), "不是文字"),
            ("row_not_a_list", dict(text=sheet_payload(["ab"])), "不是文字"),
            ("row_number_twice", dict(text=sheet_payload([["a"], ["b"]], [2, 2])), "列號"),
            ("row_number_zero", dict(text=sheet_payload([["a"], ["b"]], [0, 1])), "列號"),
            ("row_number_not_a_number", dict(text=sheet_payload([["a"], ["b"]], [True, 2])), "列號"),
            ("lengths_differ", dict(text=sheet_payload([["a"], ["b"]], [1])), "2 列內容、1 個列號"),
            ("gid_not_text", dict(text=sheet_payload(ODD, gid=77)), "gid"),
            ("book_id_empty", dict(text=sheet_payload(ODD, book_id="")), "試算表編號"),
            ("book_id_is_a_whole_link", dict(text=sheet_payload(ODD, book_id=GOOD_BOOK)), "試算表編號"),
            ("two_tabs_with_one_gid", dict(text=index_payload("表單", [tab, {"name": "測試案例", "gid": "11"}])), "gid 都是 11"),
            ("index_without_title", dict(text=index_payload("", [tab])), "試算表的名稱"),
            ("index_without_tabs", dict(text=index_payload("表單", [])), "一個分頁都沒有"),
            ("tab_without_gid", dict(text=index_payload("表單", [tab, {"name": "真人", "gid": ""}])), "第 2 個分頁"),
            ("tab_without_name", dict(text=index_payload("表單", [tab, {"name": "", "gid": "12"}])), "第 2 個分頁"),
            ("tab_gid_not_digits", dict(text=index_payload("表單", [tab, {"name": "真人", "gid": "1a"}])), "第 2 個分頁"),
            ("tab_with_another_key", dict(text=index_payload("表單", [{**tab, "url": "x"}])), "第 1 個分頁"),
            ("not_json", dict(text="{"), "格式"),
            ("unknown_kind", dict(text=t.replace('"kind":"sheet"', '"kind":"cases"')), "格式"),
            ("keys_in_another_order", dict(text='{"book_id":"BOOKPROV0001","kind":"sheet"' + t[t.index(',"gid"'):]), "格式"),
            ("extra_spaces", dict(text=json.dumps(json.loads(t), ensure_ascii=False)), "格式"),
            ("half_an_emoji", dict(text=sheet_payload([["x"]]).replace('"x"', '"\\ud83d"')), "格式"),
        ):
            with self.subTest(name):
                problem, = self.refused(self.put(**kw))
                self.assertIn(why, problem)

    def test_both_hashes_wrong_are_reported_together(self):
        self.assertEqual(len(self.refused(self.put(sheet_payload(ODD), sha="0" * 64, rh="0" * 64))), 2)

    def test_changed_piece_says_which_one(self):
        r = run("sheet_capture.py", "piece", "--dir", self.d, "--name", "k", "--index", "3", "--check", check_code("abc"), stdin="abd")
        self.assertIn("第 3 段", self.refused(r)[0])

    def test_piece_that_is_not_utf8(self):
        p = subprocess.run([sys.executable, os.path.join(CK, "sheet_capture.py"), "piece", "--dir", self.d, "--name", "k", "--index", "0",
                            "--check", "0" * 12], input="項目".encode("cp950"), capture_output=True)
        r = subprocess.CompletedProcess(p.args, p.returncode, p.stdout.decode("utf-8"), p.stderr.decode("utf-8", "replace"))
        self.assertIn("UTF-8", self.refused(r)[0])

    def test_put_deletes_its_own_pieces_in_every_case(self):
        t = sheet_payload(ODD)
        self.assertEqual(run("sheet_capture.py", "piece", "--dir", self.d, "--name", "other", "--index", "0", "--check", check_code("x"),
                             stdin="x").returncode, 0)
        for name, kw, rc in (("accepted", {}, 0), ("refused", dict(rh="0" * 64), 2)):
            with self.subTest(name):
                self.assertEqual(self.put(t, pieces=[(0, t[:50]), (1, t[50:])], **kw).returncode, rc)
                self.assertEqual(os.listdir(os.path.join(self.d, ".pieces")), ["other"])

    def pieces_kept(self):
        folder = os.path.join(self.d, ".pieces", "k")
        return sorted(os.listdir(folder)) if os.path.isdir(folder) else []

    def test_wrong_number_of_pieces_deletes_nothing(self):
        t = sheet_payload(ODD)
        for i, c in enumerate((t[:20], t[20:40], t[40:])):
            self.assertEqual(self.piece(i, c), 0)
        for count, why in ((2, "第 2 段"), (0, "--pieces"), (-1, "--pieces"), (4, "第 3 段")):
            with self.subTest(count):
                self.assertIn(why, self.refused(self.put(t, pieces=[], count=count))[0])
                self.assertEqual(self.pieces_kept(), ["0.json", "1.json", "2.json"])
        self.assertEqual(self.put(t, pieces=[], count=3).returncode, 0)

    def test_pieces_left_by_an_earlier_longer_read_do_not_matter(self):
        for i in range(4):
            self.piece(i, "舊的")
        t = sheet_payload(ODD)
        self.assertEqual(self.put(t, pieces=[(0, t[:50]), (1, t[50:])]).returncode, 0)
        self.assertEqual((load(self.d, "k.json")["rows"], self.pieces_kept()), (ODD, []))

    def test_piece_number_must_not_be_negative(self):
        self.assertEqual((self.piece(-1, "x"), self.pieces_kept()), (2, []))

    def test_damaged_piece_is_named_and_the_others_are_kept(self):
        t = sheet_payload(ODD)
        for i, c in enumerate((t[:20], t[20:40], t[40:])):
            self.piece(i, c)
        for name, text in (("cut", '"ab'), ("not_a_text", "12")):
            with self.subTest(name):
                write_text(os.path.join(self.d, ".pieces", "k", "1.json"), text)
                self.assertIn("第 1 段", self.refused(self.put(t, pieces=[], count=3))[0])
        self.assertEqual(self.piece(1, t[20:40]), 0)
        self.assertEqual(self.put(t, pieces=[], count=3).returncode, 0)

    def test_refused_put_keeps_the_earlier_capture(self):
        path = put_capture(self, self.d, "k", ODD)
        before = load(path)
        self.refused(self.put(sheet_payload([["a"]]), rh="0" * 64))
        self.assertEqual(load(path), before)

    def test_what_a_capture_holds(self):
        tabs = [{"name": "電子", "gid": "21"}]
        for path, payload, extra in (
            (put_capture(self, self.d, "s", [["a"], ["b"]], [2, 4], gid="7"), sheet_payload([["a"], ["b"]], [2, 4], gid="7"),
             {"hidden_rows": [1, 3], "hidden_known": True}),
            (put_index(self, self.d, "i", "BOOKTMPL0001", "公版", tabs), index_payload("公版", tabs, book_id="BOOKTMPL0001"), {}),
        ):
            with self.subTest(os.path.basename(path)):
                capture = load(path)
                self.assertRegex(capture.pop("captured_at"), r"^\d{4}-\d\d-\d\d \d\d:\d\d:\d\d$")
                self.assertEqual(capture, {**json.loads(payload), "schema": 1, "source": "browser", "sha256": sha256(payload), **extra})

    def test_name_must_not_point_outside_the_folder(self):
        raw = os.path.join(self.d, "raw")
        os.mkdir(raw)
        for name in ("..", ".", "", "../x", "a/b", "a\\b", "C:x"):
            with self.subTest(name):
                self.refused(run("sheet_capture.py", "put", "--dir", raw, "--name", name, "--check", "0" * 12, "--reader-check", "0" * 12,
                                 "--pieces", "1"))
                self.assertEqual((os.listdir(self.d), os.listdir(raw)), (["raw"], []))
        put_capture(self, raw, "cases-A+ (電子)", ODD)
        self.assertEqual(os.listdir(raw), ["cases-A+ (電子).json"])

    def test_folder_must_exist(self):
        r = run("sheet_capture.py", "piece", "--dir", os.path.join(self.d, "typo"), "--name", "k", "--index", "0", "--check", check_code("x"), stdin="x")
        self.assertIn("typo", self.refused(r)[0])
        self.assertEqual(os.listdir(self.d), [])

    def test_wrong_command_line_also_ends_with_json(self):
        zero = "0" * 12
        for args in ((), ("put", "--dir", self.d, "--name", "k", "--check", zero, "--reader-check", zero),
                     ("put", "--dir", self.d, "--name", "k", "--check", zero, "--reader-check", zero, "--pieces", "1", "--file", "x")):
            with self.subTest(args):
                self.refused(run("sheet_capture.py", *args))

    def put_csv(self, data, gid="11"):
        f = os.path.join(self.d, "t.csv")
        with open(f, "wb") as h:
            h.write(data)
        return run("sheet_capture.py", "put-csv", "--dir", self.d, "--name", "c", "--file", f, "--book-id", "BOOKPROV0001", "--gid", gid)

    def test_csv_red_samples(self):
        good = '項目,說明\r\n甲,"第一行\n第二行"\r\n'.encode("utf-8")
        for name, data, gid, why in (("not_utf8", "項目,說明\r\n".encode("cp950"), "11", "UTF-8"), ("cut_inside_quotes", good[:-6], "11", "csv"),
                                     ("empty", b"", "11", "一列都沒有"), ("gid_is_not_a_number", good, "11x", "gid"),
                                     ("only_blank_lines", b"\r\n,\r\n", "11", "每一格都是空白"),
                                     ("login_page", b"<!DOCTYPE html>\n<html><body>Sign in</body></html>", "11", "網頁")):
            with self.subTest(name):
                self.assertIn(why, self.refused(self.put_csv(data, gid))[0])
                self.assertFalse(os.path.exists(os.path.join(self.d, "c.json")))
        self.assertEqual(self.put_csv(good).returncode, 0)

    def test_csv_file_that_does_not_exist(self):
        missing = os.path.join(self.d, "missing.csv")
        r = run("sheet_capture.py", "put-csv", "--dir", self.d, "--name", "c", "--file", missing, "--book-id", "BOOKPROV0001", "--gid", "11")
        self.assertIn("missing.csv", self.refused(r)[0])

    def test_typed_index_red_samples(self):
        for name, title, tabs, why in (("no_gid", "表單", ["電子"], "第 1 個分頁"), ("no_name", "表單", ["=11"], "第 1 個分頁"),
                                       ("full_width_digits", "表單", ["電子=11", "真人=１２"], "第 2 個分頁"), ("no_title", "", ["電子=11"], "名稱")):
            with self.subTest(name):
                r = run("sheet_capture.py", "put-index", "--dir", self.d, "--name", "i", "--book-id", "BOOKPROV0001", "--title", title,
                        *[arg for tab in tabs for arg in ("--tab", tab)])
                problem, = self.refused(r)
                self.assertIn(why, problem)
                self.assertEqual(os.listdir(self.d), [])

    def test_load_capture(self):
        import sheet_capture
        sheet = put_capture(self, self.d, "s", ODD)
        index = put_index(self, self.d, "i", "BOOKPROV0001", "表單", [{"name": "電子", "gid": "11"}])
        self.assertEqual(self.put_csv("甲,乙\r\n".encode("utf-8")).returncode, 0)
        for path in (sheet, index, os.path.join(self.d, "c.json")):
            with self.subTest(path):
                self.assertEqual(sheet_capture.load_capture(path), (load(path), []))
        for name, path, change, why in (
            ("cell", sheet, {"rows": ODD[:-1] + [["=SUM(A2)", ""]]}, "被改過"),
            ("row_numbers", sheet, {"nums": [1, 2, 3, 5]}, "被改過"),
            ("another_tab", sheet, {"gid": "99"}, "被改過"),
            ("another_book", index, {"book_id": "BOOKOTHER001"}, "被改過"),
            ("hidden_rows", sheet, {"hidden_rows": [9]}, "被改過"),
            ("hidden_rows_of_a_csv", os.path.join(self.d, "c.json"), {"hidden_known": True}, "被改過"),
            ("tab_name", index, {"tabs": [{"name": "真人", "gid": "11"}]}, "被改過"),
            ("other_kind", sheet, {"kind": "index"}, "讀不出來"),
            ("unknown_kind", sheet, {"kind": ["sheet"]}, "讀不出來"),
        ):
            with self.subTest(name):
                self.write_and_refuse(json.dumps({**load(path), **change}, ensure_ascii=False), why)
        without = lambda key: json.dumps({k: v for k, v in load(sheet).items() if k != key}, ensure_ascii=False)
        for name, text in (("not_json", '{"kind":'), ("not_an_object", "[]"), ("half_an_emoji", json.dumps({**load(index), "title": "\ud83d"})),
                           ("no_hidden_rows", without("hidden_rows")), ("no_source", without("source"))):
            with self.subTest(name):
                self.write_and_refuse(text, "讀不出來")
        self.assertIn("missing.json", sheet_capture.load_capture(os.path.join(self.d, "missing.json"))[1][0])

    def write_and_refuse(self, text, why):
        """把內容寫成擷取檔；load_capture 必須不給內容，說明要包含 why。"""
        import sheet_capture
        path = os.path.join(self.d, "changed.json")
        with open(path, "w", encoding="utf-8") as h:
            h.write(text)
        capture, problems = sheet_capture.load_capture(path)
        self.assertIs(capture, None)
        self.assertIn(why, problems[0])

    def test_reader_check_covers_everything_between_the_markers(self):
        with open(os.path.join(CK, "sheet_reader.js"), encoding="utf-8") as h:
            text = h.read()
        f = os.path.join(self.d, "reader.js")
        for name, old, new, want in (
            ("note_before_the_marker", "// BEGIN reader\n", "// 說明\n// BEGIN reader\n", "same"),
            ("space_after_the_function", "\n// END reader\n", " \n// END reader\n", "other"),
            ("no_begin", "// BEGIN reader\n", "", "refused"),
            ("no_end", "// END reader\n", "", "refused"),
            ("marker_is_not_a_whole_line", "// BEGIN reader\n", "// BEGIN reader v2\n", "refused"),
        ):
            with self.subTest(name):
                self.assertEqual(text.count(old), 1)
                with open(f, "w", encoding="utf-8", newline="") as h:
                    h.write(text.replace(old, new))
                r = run("sheet_capture.py", "reader-check", "--file", f)
                if want == "refused":
                    self.assertIn("標記", self.refused(r)[0])
                else:
                    self.assertEqual("same" if last_json(r)["check"] == reader_check() else "other", want)
        self.assertIn("missing.js", self.refused(run("sheet_capture.py", "reader-check", "--file", os.path.join(self.d, "missing.js")))[0])


def table(columns, *trs):
    """一個分頁的網頁：columns 是看得到的各欄（A 欄是 0），trs 是各列裡的 <td>。"""
    heads = "".join(f'<th id="0C{n}"></th>' for n in columns)
    return f"<table><tr><th></th>{heads}</tr>" + "".join(f'<tr><th id="0R{i}"></th>{tr}</tr>' for i, tr in enumerate(trs)) + "</table>"


@unittest.skipUnless(shutil.which("node"), "node not installed")
class ReaderJs(unittest.TestCase):
    SHEET = ('<table><tr><th></th><th id="0C0">A</th><th id="0C1">B</th><th id="0C2">C</th></tr>'
             '<tr><th id="0R0" class="row-headers-background"><div>1</div></th><td class="s0" colspan="2">A &amp; B</td>'
             '<td class="freezebar-cell"></td><td>x<br>y</td></tr>'
             '<tr><th id="0R1"><div>2</div></th><td rowspan="2">m</td><td>&#20013;</td><td></td></tr>'
             '<tr><th id="0R3"><div>4</div></th><td>n</td><td>&lt;p&gt;</td></tr></table>')
    INDEX = ('<html><head><title>示範 &amp; 表單 - Google 試算表</title></head><body><script>var items = [];'
             'items.push({name: "\\u96fb\\u5b50", pageUrl: "https:\\/\\/example.com\\/a?x=1", gid: "11",initialSheet: ("11" == gid)});'
             'items.push({name: "A \\x26 \\x22B\\x22 = C", pageUrl: "", gid: "1234567890"});</script></body></html>')
    META = {"kind": "sheet", "book_id": "BOOKPROV0001", "gid": "1"}

    def js(self, body, *argv, reader=None):
        code = ("const {checklistReader:f}=require(process.argv[1]);const a=process.argv.slice(2);(async()=>{" + body
                + "})().then(x=>process.stdout.write(JSON.stringify(x)))")
        r = subprocess.run(["node", "-e", code, reader or os.path.join(CK, "sheet_reader.js"), *argv], capture_output=True)
        self.assertEqual(r.returncode, 0, r.stderr.decode("utf-8", "replace"))
        return json.loads(r.stdout.decode("utf-8"))

    def pack(self, meta, html):
        return self.js("const r=await f('pack',JSON.parse(a[0]),a[1]);r.parts=await f('parts',0,r.count);return r",
                       json.dumps(meta), html)

    def test_sheet_payload_is_what_python_builds(self):
        r = self.pack(self.META, self.SHEET)
        want = sheet_payload([["A & B", "A & B", "x\ny"], ["m", "中", ""], ["m", "n", "<p>"]], [1, 2, 4])
        self.assertEqual(("".join(p["text"] for p in r["parts"]), r["check"], r["complete"], r["readerCheck"]),
                         (want, check_code(want), True, reader_check()))

    def test_blank_dropdown_is_read_as_blank(self):
        """沒有選的下拉選單，格子裡有一個看不見的字元；它不是內容，AI 抄的時候也容易漏掉。"""
        r = self.pack(self.META, table(range(4), "<td>&#8203;</td><td>\u200b</td><td>通\u200b過</td><td>無此功能</td>"))
        self.assertEqual("".join(p["text"] for p in r["parts"]), sheet_payload([["", "", "通過", "無此功能"]]))

    def test_index_payload(self):
        r = self.pack({"kind": "index", "book_id": "BOOKPROV0001"}, self.INDEX)
        want = index_payload("示範 & 表單", [{"name": "電子", "gid": "11"}, {"name": 'A & "B" = C', "gid": "1234567890"}])
        self.assertEqual(("".join(p["text"] for p in r["parts"]), r["complete"]), (want, True))

    def test_page_that_was_not_read_is_incomplete(self):
        for meta in (self.META, {"kind": "index", "book_id": "BOOKPROV0001"}):
            with self.subTest(meta["kind"]):
                self.assertIs(self.pack(meta, "<html><head><title>登入</title></head><body>請先登入</body></html>")["complete"], False)

    def test_pieces_never_split_an_emoji_and_reach_python_unchanged(self):
        for cell in ("😀" * 900, "x" + "😀" * 900):
            with self.subTest(cell[0]):
                r = self.pack(self.META, table([0], f"<td>{cell}</td>"))
                want = sheet_payload([[cell]])
                d = tempfile.mkdtemp()
                self.addCleanup(shutil.rmtree, d, True)
                self.assertEqual("".join(p["text"] for p in r["parts"]), want)
                self.assertTrue(r["count"] > 1 and all(len(p["text"].encode("utf-16-le")) <= 1600 for p in r["parts"]))
                for p in r["parts"]:
                    self.assertEqual(run("sheet_capture.py", "piece", "--dir", d, "--name", "k", "--index", str(p["i"]),
                                         "--check", p["check"], stdin=p["text"] + "\n").returncode, 0)
                self.assertEqual(run("sheet_capture.py", "put", "--dir", d, "--name", "k", "--check", r["check"],
                                     "--reader-check", r["readerCheck"], "--pieces", str(r["count"])).returncode, 0)

    def test_pasted_once_it_stays_on_the_page(self):
        """瀏覽器工具每次執行都是獨立的：腳本不留在頁面上，取出每一段都要再貼一次整支腳本。"""
        self.assertEqual(self.js("const before=typeof checklistReader;await f('check');return [before,(await checklistReader('check')).readerCheck]"),
                         ["undefined", reader_check()])

    def test_check_values_are_short_enough_to_be_seen(self):
        """瀏覽器工具會把太長的字串遮掉，AI 就沒有核對碼可以送。"""
        r = self.pack(self.META, self.SHEET)
        codes = [r["check"], r["readerCheck"], self.js("return await f('check')")["readerCheck"], *(p["check"] for p in r["parts"])]
        self.assertEqual({len(code) for code in codes}, {12})

    def test_reader_check_does_not_depend_on_line_endings(self):
        with open(os.path.join(CK, "sheet_reader.js"), encoding="utf-8", newline="") as h:
            text = h.read().replace("\r\n", "\n")
        d = tempfile.mkdtemp()
        self.addCleanup(shutil.rmtree, d, True)
        for name, t in (("lf.js", text), ("crlf.js", text.replace("\n", "\r\n"))):
            with self.subTest(name):
                p = os.path.join(d, name)
                with open(p, "w", encoding="utf-8", newline="") as h:
                    h.write(t)
                self.assertEqual(self.js("return await f('check')", reader=p)["readerCheck"], reader_check())
                self.assertEqual(last_json(run("sheet_capture.py", "reader-check", "--file", p))["check"], reader_check())

    def payload(self, meta, html):
        """讀取腳本對這個網頁的輸出（各段接起來）。"""
        return "".join(p["text"] for p in self.pack(meta, html)["parts"])

    def rows(self, columns, *trs):
        """一個分頁的各列；columns 是有幾欄，trs 是每一列裡的 <td>。"""
        return json.loads(self.payload(self.META, table(range(columns), *trs)))["rows"]

    def test_hidden_columns_are_named_and_the_tab_is_not_saved(self):
        """隱藏的欄不在網頁上：照樣存的話，後面的欄號都會少一，結果會填進別間遊戲商的欄。"""
        letters = range(28)
        for name, columns, hidden in (
            ("none", letters, []), ("in_the_middle", [0, 2, 3], ["B"]), ("first_two", [2, 3], ["A", "B"]), ("two_places", [0, 2, 4], ["B", "D"]),
            ("after_column_z", [n for n in letters if n not in (25, 26)], ["Z", "AA"]),
        ):
            with self.subTest(name):
                r = self.pack(self.META, table(columns, "<td>甲</td>" * len(columns)))
                self.assertEqual((r["hiddenColumns"], r["complete"]), (hidden, not hidden))

    def test_rows_that_do_not_line_up_with_the_columns_are_incomplete(self):
        two = "<td>甲</td><td>乙</td>"
        for name, html, complete in (("same", table(range(2), two, two), True), ("one_cell_more", table(range(2), two, two + "<td>丙</td>"), False), ("one_cell_less", table(range(2), two, "<td>甲</td>"), False),
                                     ("merged_past_the_last_column", table(range(2), two, '<td>甲</td><td colspan="2">乙</td>'), False), ("no_column_letters", table([], two), False)):
            with self.subTest(name):
                r = self.pack(self.META, html)
                self.assertEqual((r["complete"], r["hiddenColumns"]), (complete, []))

    def test_page_with_column_letters_freeze_bars_and_styles(self):
        bar = '<td class="freezebar-cell freezebar-vertical-handle"></td>'
        html = ('<style>.s0{color:#000}</style><div class="ritz"><table class="waffle"><thead><tr><th class="row-header freezebar-origin-ltr"></th>'
                '<th id="77C0" style="width:100px" class="column-headers-background">A</th><th id="77C1">B</th></tr></thead><tbody>'
                '<tr style="height: 20px"><th id="77R0" style="height: 20px" class="row-headers-background"><div>1</div></th>'
                f'<td class="s0" dir="ltr">項目</td>{bar}<td class="s1 softmerge"><div class="softmerge-inner" style="left:-1px">很長的說明</div></td></tr>'
                f'<tr><th style="height:3px" class="freezebar-cell freezebar-horizontal-handle"></th><td class="freezebar-cell"></td>{bar}</tr>'
                f'<tr><th id="77R11" class="row-headers-background"><div>12</div></th><td>甲</td>{bar}<td>乙</td></tr></tbody></table></div>')
        self.assertEqual(self.payload({**self.META, "gid": "77"}, html), sheet_payload([["項目", "很長的說明"], ["甲", "乙"]], [1, 12], gid="77"))

    def test_merged_cells(self):
        for name, columns, trs, want in (
            ("block", 3, ('<td colspan="2" rowspan="2">m</td><td>a</td>', "<td>b</td>", "<td>c</td><td>d</td><td>e</td>"),
             [["m", "m", "a"], ["m", "m", "b"], ["c", "d", "e"]]),
            ("last_column", 2, ('<td>a</td><td rowspan="2">m</td>', "<td>b</td>", "<td>c</td><td>d</td>"), [["a", "m"], ["b", "m"], ["c", "d"]]),
            ("different_heights", 3, ('<td rowspan="2">m</td><td rowspan="3">n</td><td>a</td>', "<td>b</td>", "<td>c</td><td>d</td>"),
             [["m", "n", "a"], ["m", "n", "b"], ["c", "n", "d"]]),
            ("next_block_right_below", 2, ('<td rowspan="2">m</td><td>a</td>', "<td>b</td>", '<td rowspan="2">n</td><td>c</td>', "<td>d</td>"),
             [["m", "a"], ["m", "b"], ["n", "c"], ["n", "d"]]),
        ):
            with self.subTest(name):
                self.assertEqual(self.rows(columns, *trs), want)

    def test_text_of_a_cell(self):
        cells = (("a<br>b<br/>c<br />d", "a\nb\nc\nd"), ('<a href="https://example.com/?a=1&amp;b=2">連結</a>', "連結"), ("&quot;&#39;&nbsp;", "\"' "),
                 ("&#x4e2d;&#X4E2D;", "中中"), ("&amp;lt;br&amp;gt;", "&lt;br&gt;"), ("&#38;lt;", "&lt;"), ("a & b &copy;", "a & b &copy;"), ("", ""))
        self.assertEqual(self.rows(1, *(f"<td>{html}</td>" for html, _ in cells)), [[want] for _, want in cells])

    def test_special_characters_are_written_the_same_way_in_both_languages(self):
        codes = [*range(1, 32), 0x7F, 0xA0, 0x200C, 0x2028, 0x2029, 0xFEFF, 0x1F600]
        r = self.pack(self.META, table([0], "<td>" + "".join(f"&#{code};" for code in codes) + "</td>"))
        rows = [["".join(map(chr, codes))]]
        self.assertEqual(("".join(p["text"] for p in r["parts"]), r["check"]), (sheet_payload(rows), check_code(sheet_payload(rows))))
        self.assertEqual(load(put_capture(self, temp_dir(self), "k", rows))["rows"], rows)

    OF_INDEX = {"kind": "index", "book_id": "BOOKPROV0001"}

    # 很長的數字：（格子裡的文字, 換過以後）。記號裡的雜湊是另外算好寫在這裡的，兩邊算錯都看得出來
    NUMBERS = (
        ("1234567890123456", "〔數字16位#cb17f1f3〕"),
        ("1234-5678-9012-3456", "〔數字16位#6dd754dc〕"),  # 有 - 的：雜湊連中間的 - 一起算，跟沒有 - 的不同
        ("1234 5678 9012 3456", "〔數字16位#85841e81〕"),  # 有空白的
        ("1234567890123", "〔數字13位#18172ffc〕"),  # 剛好 13 個
        ("123456789012", "123456789012"),  # 12 個：不換
        ("0912-345-678", "0912-345-678"),
        ("2026/12/29 14:01", "2026/12/29 14:01"),
        ("1234567890123457", "〔數字16位#ca17f060〕"),  # 差一個數字，記號不同
        ("注單號：1234567890123456、6543210987654321", "注單號：〔數字16位#cb17f1f3〕、〔數字16位#1ad8ac53〕"),  # 一格裡兩串
        ("12  1234567890123456  34", "12  〔數字16位#cb17f1f3〕  34"),  # 隔兩個空白的不連在一起
        ("1234567890123--4", "〔數字13位#18172ffc〕--4"),
        ("1234567890\n1234567890", "1234567890\n1234567890"),  # 換行隔開的是兩串，各 10 個
        ("１２３４５６７８９０１２３４５６", "１２３４５６７８９０１２３４５６"),  # 全形的數字不算
        ("9" * 300, "〔數字300位#bec0a341〕"),
    )

    def test_long_numbers_become_the_same_marks_in_both_languages(self):
        """瀏覽器工具會把很長的數字遮住，那一段的核對碼就對不上：讀取腳本先換成記號。腳本與 common.mark_numbers 的結果要逐字相同。"""
        import common
        r = self.pack(self.META, table([0], *(f"<td>{text.replace(chr(10), '<br>')}</td>" for text, _ in self.NUMBERS)))
        payload, want = "".join(p["text"] for p in r["parts"]), [[marked] for _, marked in self.NUMBERS]
        self.assertEqual((json.loads(payload)["rows"], r["complete"]), (want, True))
        self.assertEqual([[common.mark_numbers(text)] for text, _ in self.NUMBERS], want)
        self.assertEqual((payload, r["check"]), (sheet_payload(want), check_code(sheet_payload(want))))
        for text in (payload, *(marked for _, marked in self.NUMBERS)):  # 換完以後沒有剩下很長的數字，再換一次也不會變
            self.assertIsNone(common.LONG_NUMBER.search(text))
            self.assertEqual(common.mark_numbers(text), text)
        self.assertIsNotNone(common.LONG_NUMBER.search(sheet_payload([[text] for text, _ in self.NUMBERS])))  # 沒有換的話是找得到的

    def test_long_numbers_in_the_title_and_the_tab_names_become_marks(self):
        html = ('<html><head><title>表單 1234567890123456 - Google Sheets</title></head><body><script>'
                'items.push({name: "Case 1234-5678-9012-3456", pageUrl: "", gid: "11"});items.push({name: "Buglist 123456789012", pageUrl: "", gid: "1234567890"});'
                "</script></body></html>")
        self.assertEqual(self.payload(self.OF_INDEX, html), index_payload("表單 〔數字16位#cb17f1f3〕", [
            {"name": "Case 〔數字16位#6dd754dc〕", "gid": "11"}, {"name": "Buglist 123456789012", "gid": "1234567890"}]))

    def test_the_three_scripts_replace_long_numbers_with_the_same_function(self):
        """marked 在讀取與兩支寫入腳本裡是同樣的一份，一個字都不差：寫入腳本用它比對格子現在的內容，換法不同就每一格都對不上。"""
        found = [re.findall(r"(?s)\n  const marked = .*?\n  \}\);\n", read_text(os.path.join(CK, name))) for name in ("sheet_reader.js", "sheet_writer.js", "retest_writer.js")]
        self.assertEqual(([len(each) for each in found], len({each[0] for each in found})), ([1, 1, 1], 1))

    def test_index_names_and_titles(self):
        html = ("<html><title>A - Google B &lt;C&gt; - Google Sheets</title><script>"
                r"""items.push({name: "\\n \/ \' \" \n \t \x41\u4e2d", pageUrl: "x", gid: "0"});"""
                r"""items.push({name: "gid: \"5\"", pageUrl: "gid\x3d6", gid: "7"});</script></html>""")
        self.assertEqual(self.payload(self.OF_INDEX, html), index_payload("A - Google B <C>", [
            {"name": "\\n / ' \" \n \t A中", "gid": "0"}, {"name": 'gid: "5"', "gid": "7"}]))
        self.assertIs(self.pack(self.OF_INDEX, html.replace("title>", "p>"))["complete"], False)

    def test_index_with_a_tab_that_cannot_be_read_is_incomplete(self):
        entry = lambda gid: f'items.push({{name: "分頁", pageUrl: "x"{gid}}});'
        page = lambda *entries: f"<html><title>表單 - Google Sheets</title><script>{''.join(entries)}</script></html>"
        good, last = entry(', gid: "11"'), entry(', gid: "14"')
        self.assertIs(self.pack(self.OF_INDEX, page(good, last))["complete"], True)
        for name, html in (
            ("no_gid", page(good, entry(""), last)),
            ("gid_without_quotes", page(entry(", gid: 11"), last)),
            ("gid_in_single_quotes", page(good, entry(", gid: '12'"))),
            ("name_in_single_quotes", page(good, "items.push({name: '分頁', gid: \"12\"});")),
            ("cut_after_the_first_tab", page(good, last).split(last)[0]),
            ("cut_inside_the_second_tab", page(good, last)[:page(good, last).index(last) + 20]),
        ):
            with self.subTest(name):
                self.assertIs(self.pack(self.OF_INDEX, html)["complete"], False)

    def test_failed_answer_is_incomplete_whatever_it_contains(self):
        body = ("globalThis.fetch=async u=>({status:Number(a[0]),ok:a[0]==='200',text:async()=>a[1]});"
                "const r=await f(a[2],'BOOKPROV0001','77');return [r.status,r.complete]")
        for op, html in (("sheet", self.SHEET), ("index", self.INDEX)):
            for status, complete in (("200", True), ("500", False)):
                with self.subTest(op, status=status):
                    self.assertEqual(self.js(body, status, html, op), [int(status), complete])

    def test_failed_read_does_not_leave_the_tab_read_before(self):
        body = ("globalThis.fetch=async()=>({status:200,ok:true,text:async()=>a[0]});await f('sheet','BOOKPROV0001','1');"
                "globalThis.fetch=async()=>{throw new Error('斷線')};const errors=[];"
                "for(const call of [()=>f('sheet','BOOKPROV0001','2'),()=>f('parts',0,1)])await call().catch(e=>errors.push(e.message));return errors")
        dropped, nothing_read = self.js(body, self.SHEET)
        self.assertEqual(dropped, "斷線")
        self.assertIn("還沒有讀過", nothing_read)

    def test_what_is_fetched(self):
        body = ("const urls=[];globalThis.fetch=async u=>{urls.push(u);return {status:Number(a[0]),ok:a[0]==='200',text:async()=>a[1]}};"
                "const r=await f(a[2],'BOOKPROV0001','77');return {...r,urls,parts:await f('parts',0,r.count)}")
        page = "/spreadsheets/d/BOOKPROV0001/htmlview"
        for op, html, url, meta in (("sheet", self.SHEET, page + "/sheet?headers=true&gid=77", {**self.META, "gid": "77"}),
                                    ("index", self.INDEX, page, {"kind": "index", "book_id": "BOOKPROV0001"})):
            with self.subTest(op):
                r = self.js(body, "200", html, op)
                self.assertEqual((r.pop("urls"), r.pop("status")), ([url], 200))
                self.assertEqual((r, r["complete"]), (self.pack(meta, html), True))
                r = self.js(body, "403", "<title>要求存取權</title>", op)
                self.assertEqual((r["status"], r["complete"]), (403, False))

    def test_parts_gives_the_pieces_asked_for(self):
        body = "const r=await f('pack',JSON.parse(a[0]),a[1]);return [r.count,await f('parts',0,r.count),await f('parts',1,3)]"
        count, everything, some = self.js(body, json.dumps(self.META), table([0], f"<td>{'甲乙丙' * 1000}</td>"))
        self.assertEqual([p["i"] for p in everything], list(range(count)))
        self.assertEqual([p["check"] for p in everything], [check_code(p["text"]) for p in everything])
        self.assertEqual((len(some), some), (2, everything[1:3]))

    def test_calls_that_cannot_work_are_errors(self):
        for op in ("parts", "sheets"):
            with self.subTest(op):
                self.assertIn(op, self.js("try{return [await f(a[0],0,1)]}catch(e){return e.message}", op))

    def test_lone_carriage_returns_are_line_breaks_too(self):
        with open(os.path.join(CK, "sheet_reader.js"), encoding="utf-8") as h:
            text = h.read()
        path = os.path.join(temp_dir(self), "cr.js")
        with open(path, "w", encoding="utf-8", newline="") as h:
            h.write(text.replace("\n", "\r"))
        self.assertEqual(self.js("return await f('check')", reader=path), {"readerCheck": reader_check()})
        self.assertEqual(last_json(run("sheet_capture.py", "reader-check", "--file", path))["check"], reader_check())


if __name__ == "__main__":
    unittest.main()
