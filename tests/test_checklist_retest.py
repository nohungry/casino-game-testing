# -*- coding: utf-8 -*-
"""scripts/checklist/retest.py（Bug 複驗的紀錄）與 retest_writer.js（在瀏覽器把結果寫進 Buglist）測試。

- 複驗資料夾與設定檔都在暫存資料夾裡，不碰這台電腦真的設定檔與 reports/；站點、主機名、遊戲商、表單編號全部是編造的。
- 每一種擋下各有一個會擋下的樣本，旁邊有會過的樣本；擋下以後，紀錄檔一個字都沒有變。
- 程式不判定：樣本裡通不通過都是直接給的，測的是記錄、排出要寫的內容、寫完以後的核對。
- WriterJs：用 node 在假的試算表頁面執行寫入腳本，做法跟在瀏覽器裡相同：貼上標記行之間的全部文字，後面接呼叫。
"""

import os, sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from checklist_samples import *  # noqa: E402,F403
import common  # noqa: E402
import retest  # noqa: E402

GID = "14"
FOLDER_LINK = "https://drive.google.com/drive/folders/FOLDER0001"
HEAD = ["編號", "日期", "站點", "類型", "遊戲商", "問題說明", "圖片/影片", "處理狀態", "測試站複現", "trello卡片連結", "備註"]
SITES = {"甲站": ("dev-a.example.com", "dev-a-admin.example.com"), "乙站": ("dev-b.example.com", "dev-b-admin.example.com")}
FIRST = "甲 遊戲一 按下注會跳出連線異常\n注單號：B1001"  # 第 2 列的問題說明，兩行


def bug(no, sites, text, status="已修復"):
    """Buglist 的一列。"""
    return [no, "12/20", sites, "功能", "甲", text, "", status, "可複現", "", ""]


# 表頭在第 1 列；第 2 列勾了兩站，第 3、4 列各一站，第 4 列還在處理
ROWS = [HEAD, bug("1", "甲站/乙站", FIRST), bug("2", "甲站", "甲 遊戲二 名稱顯示成英文"), bug("3", "乙站", "甲 載入畫面有別的廠商字樣", "處理中")]


def changed(rows, row, status=None, add=(), text=None, **cells):
    """rows 的複本，第 row 列（從 1 起）改過：處理狀態、問題說明下面加的幾行（或整格換掉），cells 是其他欄（表頭文字=新的值）。"""
    rows = [list(line) for line in rows]
    line = rows[row - 1]
    if status is not None:
        line[7] = status
    line[5] = text if text is not None else "\n".join([line[5], *add])
    for title, value in cells.items():
        line[HEAD.index(title)] = value
    return rows


class Retest(unittest.TestCase):
    """一個建立好的複驗資料夾：Buglist 讀成 buglist，還沒有列清單。"""

    def setUp(self):
        self.root, self.settings = temp_dir(self), temp_dir(self)
        for label, (front, admin) in SITES.items():
            write_text(os.path.join(self.settings, f".env.{label}"), f"SITE_LABEL={label}\nSITE_FRONT_HOST={front}\nSITE_ADMIN_HOST={admin}\nTEST_ACCOUNTS=none\n")
        day = mock.patch("retest.today", return_value="12/29")
        day.start()
        self.addCleanup(day.stop)
        self.folder = self.start()["folder"]
        self.read("buglist", ROWS)

    def start(self, images=FOLDER_LINK, book=GOOD_BOOK):
        r = call("retest.py", "start", "--book", book, "--images", images, "--root", self.root, "--dir", self.settings)
        self.assertEqual(r.returncode, 0, r.stderr)
        return last_json(r)

    def read(self, name, rows, nums=None, gid=GID, book_id="BOOKPROV0001", minutes_ago=0, folder=None):
        """把 Buglist 分頁讀成擷取檔；minutes_ago 是幾分鐘以前讀的。"""
        folder = folder or self.folder
        put_capture(self, os.path.join(folder, "lists", "raw"), name, rows, nums, book_id=book_id, gid=gid)
        if minutes_ago:
            when = time.strftime("%Y-%m-%d %H:%M:%S", time.localtime(time.time() - minutes_ago * 60))
            rewrite(folder, lambda capture: capture.update(captured_at=when), "lists", "raw", name + ".json")

    def log(self):
        return jsonl(self.folder, "retests.jsonl")

    def kept(self):
        """紀錄檔與清單現在的內容：擋下以後要跟原本相同。"""
        return [read_bytes(path) if os.path.exists(path) else None for path in (os.path.join(self.folder, name) for name in ("retests.jsonl", "retest-list.json"))]

    def go(self, action, *args, stdin=None):
        r = call("retest.py", action, "--folder", self.folder, *map(str, args), stdin=stdin)
        self.said = r.stdout
        return r.returncode, last_json(r)

    def ok(self, action, *args, **kw):
        code, j = self.go(action, *args, **kw)
        self.assertEqual((code, j["ok"]), (0, True), j)
        return j

    def refused(self, action, *args, code=2, **kw):
        """必須擋下，而且紀錄與清單都沒有變；回傳各條說明接起來的文字。"""
        before = self.kept()
        got, j = self.go(action, *args, **kw)
        self.assertEqual((got, j["ok"], self.kept()), (code, False, before), j)
        return "\n".join(j["problems"])

    def list(self, *args):
        return self.ok("list", "--capture", "buglist", *(args or ("--status", "已修復")))

    def host(self, *sites):
        for site in sites or SITES:
            self.ok("host", "--site", site, "--front-host", SITES[site][0], "--admin-host", SITES[site][1], "--dir", self.settings)

    def result_file(self, **content):
        path = os.path.join(self.folder, "result.json")
        write_json(path, content)
        return path

    def given(self, row, site, verdict="pass", text="已經正常", shots=None):
        """一站合格的結果的內容。"""
        return {"row": row, "site": site, "verdict": verdict, "text": text, "shots": [evidence(self.folder)] if shots is None else shots}

    def result(self, row, site, verdict="pass", text="已經正常", shots=None):
        return self.ok("result", "--file", self.result_file(**self.given(row, site, verdict, text, shots)))

    def ready(self, *results):
        """列清單、核對主機名，並記下幾站的結果 (列, 站, 結果[, 看到什麼])。"""
        self.list()
        self.host()
        for each in results:
            self.result(*each)

    def write(self, row, rows, before="buglist", after="after"):
        """印出步驟（寫之前是 before），再把寫完以後的樣子 rows 讀成 after。"""
        printed = self.ok("text", "--row", row, "--before", before)
        self.read(after, rows)
        return printed


class Start(Retest):
    def test_it_makes_the_folder(self):
        made = self.start()
        folder = made["folder"]
        self.assertRegex(os.path.basename(folder), r"^retest-\d{8}-\d{4}(-\d+)?$")
        self.assertEqual((os.path.dirname(folder), made["raw"], made["evidence"]), (common.absolute(self.root), folder + "/lists/raw", folder + "/evidence"))
        self.assertEqual((made["book_id"], made["images"], made["reminders"]), ("BOOKPROV0001", True, []))
        self.assertEqual([os.path.isdir(made[name]) for name in ("raw", "evidence")], [True, True])
        info = load(folder, "retest.json")
        self.assertEqual((info["schema"], info["book"], info["images"]), (1, {"id": "BOOKPROV0001"}, {"id": "FOLDER0001"}))
        self.assertLess(abs(common.epoch_of(info["created_at"]) - time.time()), 60)

    def test_a_second_one_in_the_same_minute_gets_its_own_folder(self):
        with mock.patch("common.now_ts", return_value="2026-12-29 15:20:07"):
            names = [os.path.basename(self.start()["folder"]) for _ in range(3)]
        self.assertEqual(names, ["retest-20261229-1520", "retest-20261229-1520-2", "retest-20261229-1520-3"])

    def test_without_an_image_folder(self):
        made = self.start(images="none")
        self.assertEqual((made["images"], load(made["folder"], "retest.json")["images"]), (False, None))

    def test_what_is_refused_makes_nothing(self):
        write_text(os.path.join(self.settings, ".env"), GOOD_ENV)  # 公版是 BOOKTMPL0001、BOOKCASE0001、BOOKBUGS0001
        link = "https://docs.google.com/spreadsheets/d/"
        for name, args, why in (
            ("not_a_sheet", ("--book", "https://example.com/sheet"), "--book：要填 Bug 表單"),
            ("published_link", ("--book", link + "e/2PACX-1vABC/pubhtml"), "--book：要填 Bug 表單"),
            ("the_template_book", ("--book", link + "BOOKTMPL0001/edit"), "公版"),
            ("the_template_buglist", ("--book", link + "BOOKBUGS0001/edit?gid=7"), "公版"),
            ("folder_is_not_a_link", ("--book", GOOD_BOOK, "--images", "FOLDER0001"), "--images：要填雲端資料夾的連結"),
            ("both_wrong", ("--book", "x", "--images", "y"), "--images"),
        ):
            with self.subTest(name):
                before = sorted(os.listdir(self.root))
                r = call("retest.py", "start", *args, "--root", self.root, "--dir", self.settings)
                self.assertEqual((r.returncode, sorted(os.listdir(self.root))), (2, before))
                self.assertIn(why, "\n".join(last_json(r)["problems"]))
        r = call("retest.py", "start", "--book", link + "BOOKPROV0001/edit#gid=5", "--root", self.root, "--dir", self.settings)
        self.assertEqual((r.returncode, last_json(r)["images"]), (0, False))  # 這間遊戲商的表單，沒有寫 --images 就是沒有

    def test_a_settings_file_that_cannot_be_read_is_said(self):
        write_bytes(os.path.join(self.settings, ".env"), "TEMPLATE_BOOK=公版\n".encode("cp950"))
        r = call("retest.py", "start", "--book", GOOD_BOOK, "--root", self.root, "--dir", self.settings)
        self.assertEqual(r.returncode, 0)
        self.assertRegex(last_json(r)["reminders"][0], r"\.env 讀不到，沒有核對這本是不是公版")

    def test_a_folder_that_cannot_be_made_leaves_nothing(self):
        with mock.patch("common.write_json_atomic", side_effect=PermissionError(13, "存取被拒", "retest.json")):
            before = sorted(os.listdir(self.root))
            r = call("retest.py", "start", "--book", GOOD_BOOK, "--root", self.root, "--dir", self.settings)
        self.assertEqual((r.returncode, sorted(os.listdir(self.root))), (2, before))
        self.assertIn("存取被拒", last_json(r)["problems"][0])


class Listing(Retest):
    def test_without_a_choice_it_only_counts(self):
        j = self.ok("list", "--capture", "buglist")
        self.assertEqual((j["written"], j["statuses"], j["bugs"], j["gid"]), (False, {"已修復": 2, "處理中": 1}, [], GID))
        self.assertFalse(os.path.exists(os.path.join(self.folder, "retest-list.json")))
        self.assertIn("沒有寫清單", self.said)

    def test_by_status(self):
        j = self.list()
        self.assertEqual(j["bugs"], [
            {"row": 2, "no": "1", "date": "12/20", "sites": ["甲站", "乙站"], "device": "", "type": "功能", "provider": "甲", "text": FIRST, "status": "已修復", "state": "missing"},
            {"row": 3, "no": "2", "date": "12/20", "sites": ["甲站"], "device": "", "type": "功能", "provider": "甲", "text": "甲 遊戲二 名稱顯示成英文", "status": "已修復", "state": "missing"}])
        self.assertEqual((j["written"], j["sites"], j["no_sites"], j["notes"]), (True, ["甲站", "乙站"], [], []))
        listed = load(self.folder, "retest-list.json")
        self.assertEqual((listed["gid"], listed["book_id"], listed["chosen"], [each["row"] for each in listed["bugs"]]),
                         (GID, "BOOKPROV0001", {"status": ["已修復"], "rows": []}, [2, 3]))

    def test_by_row_and_by_both(self):
        self.assertEqual([each["row"] for each in self.list("--row", 4)["bugs"]], [4])
        self.assertEqual([each["row"] for each in self.list("--row", 4, "--row", 4, "--status", "已修復")["bugs"]], [2, 3, 4])
        self.assertEqual([each["row"] for each in self.list("--status", "處理中", "--status", " 已修復 ")["bugs"]], [2, 3, 4])

    def test_every_way_of_writing_several_sites(self):
        for written, sites in (("甲站/乙站", ["甲站", "乙站"]), ("甲站／乙站", ["甲站", "乙站"]), ("甲站, 乙站", ["甲站", "乙站"]), ("甲站、乙站，丙站", ["甲站", "乙站", "丙站"]),
                               ("甲站\n乙站", ["甲站", "乙站"]), ("甲站；乙站;甲站", ["甲站", "乙站"]), (" 乙站 (2) ", ["乙站 (2)"]), ("Site-A/site-a", ["Site-A"])):
            with self.subTest(written):
                self.read("buglist", [HEAD, bug("1", written, "說明")])
                self.assertEqual(self.list("--row", 2)["bugs"][0]["sites"], sites)

    def test_the_header_is_found_below_a_title_and_however_it_is_spaced(self):
        head = ["編 號", "日期", "站點 ", "類型", "遊戲商", "問題\n說明", "圖片／影片", "處理狀態", "測試站複現", "Trello 卡片連結", "備 註", "裝 置"]
        rows = [["遊戲商 Bug 紀錄", *[""] * 11], head, *[[*line[:9], "https://example.com/card", "看過", "PC"] for line in ROWS[1:]]]
        self.read("buglist", rows)
        self.assertEqual([(each["row"], each["no"]) for each in self.list()["bugs"]], [(3, "1"), (4, "2")])
        self.assertEqual(sorted(retest.Sheet(load(self.folder, "lists", "raw", "buglist.json"), "buglist").cols), sorted(retest.COLUMNS))

    def test_columns_may_be_in_another_order_and_some_may_be_missing(self):
        self.read("buglist", [["處理狀態", "問題說明", "站點"], ["已修復", "說明一", "甲站"]])
        self.assertEqual(self.list()["bugs"], [{"row": 2, "no": "", "date": "", "sites": ["甲站"], "device": "", "type": "", "provider": "", "text": "說明一", "status": "已修復", "state": "missing"}])

    def test_the_device_of_each_one(self):
        """表單有「裝置」欄：清單列出每一條是哪一種，才知道要用電腦版還是手機版驗。"""
        self.read("buglist", [[*line[:3], device, *line[3:]] for line, device in zip(ROWS, ("裝 置", "PC/MB", "MOBILE", "PC"))])
        self.assertEqual([each["device"] for each in self.list("--row", 2, "--row", 3, "--row", 4)["bugs"]], ["PC/MB", "MOBILE", "PC"])

    def test_a_list_made_before_there_was_a_device(self):
        """以前列的清單沒有這一欄：照樣記結果、排出要寫的內容、看做到哪裡。"""
        self.list()
        rewrite(self.folder, lambda listed: [each.pop("device") for each in listed["bugs"]], "retest-list.json")
        self.host()
        self.result(3, "甲站")
        self.assertEqual(self.ok("text", "--row", 3, "--before", "buglist")["cells"]["status"], "H3")
        self.assertEqual([each["state"] for each in self.ok("status")["bugs"]], ["missing", "pass"])

    def test_what_is_refused(self):
        self.read("no-status", [[title for title in HEAD if title != "處理狀態"], *[line[:7] + line[8:] for line in ROWS[1:]]])
        self.read("two-sites", [[*HEAD, "站點"], *[[*line, "乙站"] for line in ROWS[1:]]])
        self.read("same-twice", [*ROWS, ROWS[1]])
        self.read("no-site", [HEAD, bug("1", "", "說明一"), bug("2", " ", "說明二")])
        self.read("another-book", ROWS, book_id="BOOKTMPL0001")
        put_index(self, os.path.join(self.folder, "lists", "raw"), "index", "BOOKPROV0001", "表單", [{"name": "Buglist", "gid": GID}])
        self.read("edited", ROWS)
        rewrite(self.folder, lambda capture: capture["rows"][1].__setitem__(7, "已修復了"), "lists", "raw", "edited.json")
        for name, args, why in (
            ("row_is_the_header", ("--capture", "buglist", "--row", 1), "第 1 列不是 Bug.*Bug 在第 2～4 列"),
            ("row_is_blank", ("--capture", "buglist", "--row", 2, "--row", 9), "第 9 列不是 Bug"),
            ("no_such_status", ("--capture", "buglist", "--status", "已修正"), "沒有處理狀態是「已修正」的 Bug；這一欄現在有：「已修復」、「處理中」"),
            ("column_missing", ("--capture", "no-status", "--row", 2), "不像 Buglist 分頁：找不到 處理狀態 的欄位（表頭現在是：編號、日期"),
            ("column_twice", ("--capture", "two-sites", "--row", 2), "有兩欄都是 站點"),
            ("two_rows_alike", ("--capture", "same-twice", "--status", "已修復"), "第 2、5 列的編號與問題說明完全相同"),
            ("no_site_ticked", ("--capture", "no-site", "--status", "已修復"), "第 2、3 列）站點都是空白"),
            ("capture_of_another_book", ("--capture", "another-book", "--row", 2), "另一本試算表"),
            ("capture_is_a_list_of_tabs", ("--capture", "index", "--row", 2), "是分頁清單"),
            ("capture_changed_by_hand", ("--capture", "edited", "--row", 2), "存檔以後被改過"),
            ("capture_not_read", ("--capture", "missing", "--row", 2), "要先讀取那個分頁"),
        ):
            with self.subTest(name):
                self.assertRegex(self.refused("list", *args), why)
        self.assertFalse(os.path.exists(os.path.join(self.folder, "retest-list.json")))
        self.assertEqual([each["row"] for each in self.ok("list", "--capture", "same-twice", "--row", 3)["bugs"]], [3])  # 沒有選到一樣的那兩列就可以

    def test_a_folder_that_is_not_a_retest_folder(self):
        for folder in (self.root, os.path.join(self.root, "missing")):
            r = call("retest.py", "status", "--folder", folder)
            self.assertEqual(r.returncode, 2)
            self.assertIn("不是 retest.py start 建立的複驗資料夾", last_json(r)["problems"][0])

    def test_what_it_could_not_see_is_said(self):
        """隱藏的列、沒有對到的處理狀態、站點空白的列：照樣列出其他的，但是都要說。"""
        rows = [*ROWS, bug("4", "", "甲 沒有勾站點"), bug("5", "乙站", "甲 另一個問題")]
        self.read("buglist", rows, nums=[1, 2, 3, 4, 7, 8])
        j = self.list("--status", "已修復", "--status", "待複測")
        self.assertEqual(([each["row"] for each in j["bugs"]], j["no_sites"]), ([2, 3, 8], [7]))
        self.assertEqual([re.sub("[，：（].*", "", note) for note in j["notes"]], ["第 5、6 列是隱藏的", "沒有處理狀態是「待複測」的 Bug", "第 7 列"])
        self.assertIn("提醒：第 5、6 列是隱藏的", self.said)
        put_csv(self, os.path.join(self.folder, "lists", "raw"), "from-csv", ROWS, gid=GID)
        self.assertEqual(self.ok("list", "--capture", "from-csv", "--row", 2)["notes"], [])  # 下載的檔案裡，隱藏的列也在

    def test_listing_again_keeps_results_with_the_bug_not_with_the_row(self):
        self.ready((3, "甲站", "fail", "還是英文"))
        self.assertEqual([each["state"] for each in self.list()["bugs"]], ["missing", "fail"])
        self.read("buglist", [HEAD, bug("9", "甲站", "別人剛加的"), *ROWS[1:]])  # 上面多了一列：原本的第 3 列現在是第 4 列
        self.assertEqual([(each["row"], each["no"], each["state"]) for each in self.list()["bugs"]], [(2, "9", "missing"), (3, "1", "missing"), (4, "2", "fail")])
        self.read("buglist", changed(ROWS, 3, text="甲 遊戲二 名稱顯示成簡體"))  # 說明被改過：當成另一條，要重新複驗
        self.assertEqual([(each["row"], each["state"]) for each in self.list()["bugs"]], [(2, "missing"), (3, "missing")])


class Hosts(Retest):
    def setUp(self):
        super().setUp()
        self.list()

    def host_args(self, site="甲站", front=None, admin=None, *more):
        return ("--site", site, "--front-host", front or SITES["甲站"][0], "--admin-host", admin or SITES["甲站"][1], "--dir", self.settings, *more)

    def test_the_tabs_are_the_site_in_the_settings(self):
        j = self.ok("host", *self.host_args(front=" DEV-A.example.com "))
        self.assertEqual(j, {"ok": True, "site": "甲站", "label": "甲站", "front_host": "dev-a.example.com", "admin_host": "dev-a-admin.example.com", "left": ["乙站"]})
        self.assertEqual(self.ok("host", "--site", "乙站", "--front-host", SITES["乙站"][0], "--admin-host", SITES["乙站"][1], "--dir", self.settings)["left"], [])
        self.assertEqual([(record["type"], record["site"]) for record in self.log()], [("host", "甲站"), ("host", "乙站")])

    def test_a_site_written_another_way_in_the_settings(self):
        write_text(os.path.join(self.settings, ".env.甲站"), "SITE_LABEL=A 站\nSITE_FRONT_HOST=dev-a.example.com\nSITE_ADMIN_HOST=dev-a-admin.example.com\nTEST_ACCOUNTS=none\n")
        self.assertRegex(self.refused("host", *self.host_args()), "設定檔裡沒有站點「甲站」（有的是：乙站、A 站）.*sites.py add.*--label")
        self.assertEqual(self.ok("host", *self.host_args(), "--label", "a 站")["label"], "A 站")

    def test_what_is_refused(self):
        write_text(os.path.join(self.settings, ".env.丙站"), "SITE_LABEL=丙站\nSITE_FRONT_HOST=www.example.com\nSITE_ADMIN_HOST=dev-c-admin.example.com\nTEST_ACCOUNTS=none\n")
        self.read("buglist", [*ROWS, bug("4", "丙站", "丙站的問題")])
        self.list("--status", "已修復")
        for name, args, code, why in (
            ("front_is_another_site", self.host_args(front=SITES["乙站"][0]), 1, "「甲站」分頁的前台或後台主機名跟設定檔不同，先不要操作.*前台是 dev-a.example.com"),
            ("admin_is_another_site", self.host_args(admin=SITES["乙站"][1]), 1, "主機名跟設定檔不同"),
            ("front_and_admin_swapped", self.host_args(front=SITES["甲站"][1], admin=SITES["甲站"][0]), 1, "主機名跟設定檔不同"),
            ("a_site_without_the_test_mark", self.host_args(front="www.example.com", admin="admin.example.com"), 1, "主機名跟設定檔不同"),
            ("site_not_to_be_retested", self.host_args("丁站"), 2, "「丁站」不是這次要複驗的站點；這次要複驗的是：甲站、乙站、丙站"),
            ("settings_of_the_site_are_wrong", self.host_args("丙站", "www.example.com", "dev-c-admin.example.com"), 2, "「丙站」的前台或後台主機名沒有填好"),
            ("label_not_in_the_settings", self.host_args(), 2, "設定檔裡沒有站點「戊站」"),
        ):
            with self.subTest(name):
                more = ("--label", "戊站") if name == "label_not_in_the_settings" else ()
                self.assertRegex(self.refused("host", *args, *more, code=code), why)
        self.assertEqual(self.log(), [])

    def test_no_list_yet(self):
        os.unlink(os.path.join(self.folder, "retest-list.json"))
        self.assertIn("還沒有列出要複驗的 Bug", self.refused("host", *self.host_args()))


class Results(Retest):
    def setUp(self):
        super().setUp()
        self.ready()

    def test_a_result_is_recorded(self):
        shot = evidence(self.folder)
        j = self.ok("result", "--file", self.result_file(row=2, site="甲站", verdict="fail", text="按下注後仍跳出連線異常", shots=[shot]))
        self.assertEqual(j, {"ok": True, "row": 2, "site": "甲站", "verdict": "fail", "state": "missing", "missing": ["乙站"]})
        record = self.log()[-1]
        self.assertEqual({key: record[key] for key in ("type", "row", "no", "site", "verdict", "text")},
                         {"type": "result", "row": 2, "no": "1", "site": "甲站", "verdict": "fail", "text": "按下注後仍跳出連線異常"})
        self.assertEqual(record["shots"], [{"path": shot, "sha256": common.sha256_file(os.path.join(self.folder, *shot.split("/")))}])
        self.assertEqual(self.result(2, "乙站")["state"], "fail")

    def test_the_later_result_of_a_site_is_the_one_that_counts(self):
        self.result(3, "甲站", "fail", "還是英文")
        self.assertEqual(self.ok("text", "--row", 3)["state"], "fail")
        self.assertEqual(self.result(3, "甲站", "pass")["state"], "pass")
        self.assertEqual(self.result(3, "甲站", "ask", "技術說遊戲商未提供")["state"], "ask")

    def test_a_pass_does_not_need_a_shot(self):
        """已經正常的不用截圖：寫看到什麼就好。"""
        self.result(2, "甲站", shots=[])
        self.assertEqual(jsonl(self.folder, "retests.jsonl")[-1]["shots"], [])

    def test_the_site_is_found_whatever_its_case(self):
        self.read("buglist", [HEAD, bug("1", "Site-A", "說明")])
        self.list("--row", 2)
        write_text(os.path.join(self.settings, ".env.site-a"), "SITE_LABEL=site-a\nSITE_FRONT_HOST=dev-s.example.com\nSITE_ADMIN_HOST=dev-s-admin.example.com\nTEST_ACCOUNTS=none\n")
        self.ok("host", "--site", "SITE-A", "--front-host", "dev-s.example.com", "--admin-host", "dev-s-admin.example.com", "--dir", self.settings)
        self.assertEqual(self.result(2, "site-a")["site"], "Site-A")

    def test_what_is_refused(self):
        good = self.given(2, "甲站")
        self.result(2, "乙站", shots=[evidence(self.folder, "of-b.png")])
        old = evidence(self.folder, "old.png", age=3600)
        write_bytes(os.path.join(self.folder, "evidence", "text.png"), b"not an image")
        write_bytes(os.path.join(self.folder, "outside.png"), PNG)
        for name, change, why in (
            ("key_missing", {"text": None}, "缺少、不認得，或值不對的欄位：text"),
            ("key_unknown", {"note": "多的"}, "值不對的欄位：note"),
            ("verdict_unknown", {"verdict": "通過"}, "值不對的欄位：verdict"),
            ("row_is_text", {"row": "2"}, "值不對的欄位：row"),
            ("text_is_blank", {"text": "　"}, "值不對的欄位：text"),
            ("text_has_two_lines", {"text": "第一行\n第二行"}, "值不對的欄位：text"),
            ("text_has_a_sign_the_browser_hides", {"text": "餘額 a=1"}, "text 不能有 =：瀏覽器工具會把這種內容遮住"),
            ("row_not_listed", {"row": 4}, "第 4 列不在要複驗的清單裡；清單上是第 2、3 列"),
            ("site_not_ticked", {"row": 3, "site": "乙站"}, "「乙站」不是第 3 列（編號 2）勾的站點；第 3 列（編號 2）勾的是：甲站"),
            ("a_fail_without_a_shot", {"verdict": "fail", "shots": []}, "shots 要有至少一張這一站的截圖"),
            ("a_question_without_a_shot", {"verdict": "ask", "shots": []}, "shots 要有至少一張這一站的截圖"),
            ("shot_outside_the_evidence_folder", {"shots": ["outside.png"]}, "截圖要放在這個資料夾的 evidence/ 裡"),
            ("shot_by_a_path_that_leaves_the_folder", {"shots": ["evidence/../outside.png"]}, "截圖要放在這個資料夾的 evidence/ 裡"),
            ("shot_missing", {"shots": ["evidence/none.png"]}, "沒有這張截圖：evidence/none.png"),
            ("shot_is_not_an_image", {"shots": ["evidence/text.png"]}, "要是截圖（png、jpg、webp）：evidence/text.png"),
            ("shot_older_than_this_retest", {"shots": [old]}, "比這次複驗開始的時間還早"),
            ("shot_of_another_site", {"shots": ["evidence/of-b.png"]}, "已經用在「乙站」的結果，每一站要有自己的截圖"),
        ):
            with self.subTest(name):
                content = {key: value for key, value in {**good, **change}.items() if value is not None}
                self.assertRegex(self.refused("result", "--file", self.result_file(**content)), why)
        write_text(os.path.join(self.folder, "result.json"), "{不是 JSON")
        self.assertIn("不是 JSON", self.refused("result", "--file", os.path.join(self.folder, "result.json")))
        write_json(os.path.join(self.folder, "result.json"), [good])
        self.assertIn("要是一個 JSON 物件", self.refused("result", "--file", os.path.join(self.folder, "result.json")))
        self.assertEqual(self.ok("result", "--file", self.result_file(**good))["state"], "pass")  # 沒有改壞的那一份會過

    def test_a_site_whose_tabs_were_not_checked(self):
        os.unlink(os.path.join(self.folder, "retests.jsonl"))
        self.host("乙站")
        self.assertRegex(self.refused("result", "--file", self.result_file(**self.given(2, "甲站"))), "「甲站」還沒有核對過主機名，不能記結果：先執行 retest.py host")
        self.assertEqual(self.result(2, "乙站")["missing"], ["甲站"])


class Decide(Retest):
    def setUp(self):
        super().setUp()
        self.ready((2, "甲站", "ask", "技術回覆遊戲商未提供，報表那一欄還是空白"), (2, "乙站", "pass"))

    def test_the_tester_says_it_passes(self):
        asked = self.ok("text", "--row", 2)
        self.assertEqual((asked["state"], asked["status"], [(each["site"], each["text"]) for each in asked["ask"]]),
                         ("ask", None, [("甲站", "技術回覆遊戲商未提供，報表那一欄還是空白")]))
        j = self.ok("decide", "--row", 2, "--verdict", "pass", stdin="這個算通過，遊戲商本來就不給\n")
        self.assertEqual(j, {"ok": True, "row": 2, "sites": ["甲站"], "verdict": "pass", "state": "pass"})
        self.assertEqual((self.log()[-1]["type"], self.log()[-1]["quote"]), ("decision", "這個算通過，遊戲商本來就不給"))
        self.assertEqual(self.ok("text", "--row", 2)["status"], "複測通過")

    def test_the_tester_says_it_does_not(self):
        self.ok("decide", "--row", 2, "--verdict", "fail", "--site", "甲站", stdin="不算")
        j = self.ok("text", "--row", 2)
        self.assertEqual((j["status"], j["append"]), ("複測未通過", "12/29複驗結果：\n甲站：未通過，技術回覆遊戲商未提供，報表那一欄還是空白\n乙站：通過"))

    def test_a_new_result_replaces_what_was_decided(self):
        self.ok("decide", "--row", 2, "--verdict", "pass", stdin="算通過")
        self.assertEqual(self.result(2, "甲站", "fail", "重新整理以後那一欄又不見了")["state"], "fail")

    def test_what_is_refused(self):
        for name, args, stdin, why in (
            ("no_words", ("--row", 2, "--verdict", "pass"), "", "沒有收到測試人員的原話"),
            ("words_are_only_marks", ("--row", 2, "--verdict", "pass"), "。。。\n", "沒有收到測試人員的原話"),
            ("site_is_not_waiting", ("--row", 2, "--verdict", "pass", "--site", "乙站"), "算通過", "第 2 列（編號 1）的「乙站」沒有在等測試人員判斷"),
            ("site_not_ticked", ("--row", 3, "--verdict", "pass", "--site", "乙站"), "算通過", "不是第 3 列（編號 2）勾的站點"),
            ("row_has_nothing_waiting", ("--row", 3, "--verdict", "pass"), "算通過", "第 3 列（編號 2）沒有在等測試人員判斷"),
            ("row_not_listed", ("--row", 4, "--verdict", "pass"), "算通過", "第 4 列不在要複驗的清單裡"),
        ):
            with self.subTest(name):
                self.assertIn(why, self.refused("decide", *args, stdin=stdin))
        r = call("retest.py", "decide", "--folder", self.folder, "--row", "2", "--verdict", "ask", stdin="算通過")
        self.assertEqual((r.returncode, last_json(r)["ok"]), (2, False))  # 只能是 pass 或 fail


class Text(Retest):
    def test_until_every_site_has_a_result_there_is_nothing_to_write(self):
        self.ready((2, "甲站", "fail", "還是連線異常"))
        j = self.ok("text", "--row", 2)
        self.assertEqual((j["state"], j["sites"], j["missing"], j["status"], j["append"], j["images"]), ("missing", {"甲站": "fail", "乙站": None}, ["乙站"], None, None, []))
        self.assertRegex(self.refused("text", "--row", 2, "--before", "buglist"), "還有站沒有結果（乙站），不能寫")
        self.result(2, "乙站", "ask", "技術說遊戲商未提供")
        self.assertRegex(self.refused("text", "--row", 2, "--before", "buglist"), "還在等測試人員判斷（乙站），不能寫")

    def test_every_site_passes(self):
        self.ready((2, "甲站"), (2, "乙站"))
        j = self.ok("text", "--row", 2)
        self.assertEqual({key: j[key] for key in ("state", "status", "append", "images", "upload", "not_uploaded")},
                         {"state": "pass", "status": "複測通過", "append": None, "images": [], "upload": None, "not_uploaded": []})

    def test_one_site_ticked_and_it_fails(self):
        self.ready((3, "甲站", "fail", "遊戲二的名稱還是英文，以前的注單也沒有改"))
        j = self.ok("text", "--row", 3)
        self.assertEqual((j["status"], j["append"]), ("複測未通過", "12/29複驗結果：遊戲二的名稱還是英文，以前的注單也沒有改"))

    def test_several_sites_and_one_fails(self):
        shots = [evidence(self.folder, "a-1.png"), evidence(self.folder, "a-2.PNG"), evidence(self.folder, "a-3.jpg", content=b"\xff\xd8\xff" + b"jpg")]
        self.ready((2, "乙站", "pass", "已經正常", None), (2, "甲站", "fail", "按下注後仍跳出連線異常", shots))
        j = self.ok("text", "--row", 2)
        self.assertEqual(j["append"], "12/29複驗結果：\n甲站：未通過，按下注後仍跳出連線異常\n乙站：通過")  # 照 Buglist 上站點的順序
        names = [image["name"] for image in j["images"]]
        for shot, name in zip(shots, names):
            self.assertRegex(name, rf"^retest_01_\d{{4}}_{common.sha256_file(os.path.join(self.folder, *shot.split('/')))[:8]}\.(png|jpg)$")
        self.assertEqual(([(image["shot"], image["site"]) for image in j["images"]], [name.isascii() for name in names]), ([(shot, "甲站") for shot in shots], [True] * 3))
        self.assertEqual(j["upload"], {"from": self.folder + "/upload", "files": names, "folder": "FOLDER0001", "to": FOLDER_LINK})
        self.assertEqual((j["prepared"], "await checklistRetest" in self.said), (False, False))  # 還沒有印過步驟：只說要寫什麼
        self.assertEqual([read_bytes(os.path.join(self.folder, "upload", name)) for name in names], [read_bytes(os.path.join(self.folder, *shot.split("/"))) for shot in shots])
        self.assertEqual(self.ok("text", "--row", 2)["images"], j["images"])  # 同一張圖每次都是同一個檔名

    def test_a_bug_without_a_number_is_named_by_its_row(self):
        self.read("buglist", [HEAD, bug("", "甲站", "沒有編號的"), bug("B-7", "甲站", "編號有符號的"), bug("A7", "甲站", "編號是英數字的")])
        self.list()
        self.host("甲站")
        for row, start in ((2, "retest_r2_"), (3, "retest_r3_"), (4, "retest_A7_")):
            self.result(row, "甲站", "fail", "還沒修好")
            self.assertTrue(self.ok("text", "--row", row)["images"][0]["name"].startswith(start))

    def test_without_an_image_folder_the_shots_are_only_listed(self):
        self.folder = self.start(images="none")["folder"]
        self.read("buglist", ROWS)
        self.ready((3, "甲站", "fail", "還是英文"))
        j = self.ok("text", "--row", 3)
        self.assertEqual((j["images"], j["upload"], len(j["not_uploaded"])), ([], None, 1))
        self.assertIn("這次沒有給 Bug 圖片資料夾", self.said)
        self.write(3, changed(ROWS, 3, "複測未通過", ["12/29複驗結果：還是英文"]))
        self.assertNotIn("三、圖片", self.said)
        self.assertEqual(self.ok("check", "--row", 3, "--after", "after")["added"], 1)

    def test_a_shot_replaced_after_the_result_was_recorded(self):
        shot = evidence(self.folder, "a.png")
        self.ready((3, "甲站", "fail", "還是英文", [shot]))
        write_bytes(os.path.join(self.folder, "evidence", "a.png"), PNG + b"another")
        self.assertRegex(self.refused("text", "--row", 3), "evidence/a.png 在記下「甲站」的結果以後不見了或被換過")

    def test_the_steps_for_a_row_that_fails(self):
        shot = evidence(self.folder, "a.png")
        self.ready((2, "甲站", "fail", "按下注後仍跳出連線異常", [shot]), (2, "乙站"))
        j = self.ok("text", "--row", 2, "--before", "buglist")
        name = j["images"][0]["name"]
        self.assertEqual((j["cells"], j["was"], j["status"], j["keys"]), ({"status": "H2", "text": "F2"}, "已修復", "複測未通過", 10 + 18 + 5 + 2))
        said = self.said.splitlines()
        self.assertEqual(said[:2], [f"第 2 列（編號 1）：H2 處理狀態「已修復」→「複測未通過」；F2 問題說明下面加 3 行、放 1 張圖。",
                                    f"https://docs.google.com/spreadsheets/d/BOOKPROV0001/edit?gid={GID}#gid={GID}"])
        calls = [re.match(r'\s*await checklistRetest\("(\w+)", "(\w+)", (null|"[^"]*"),', line).groups() for line in said if line.lstrip().startswith('await checklistRetest("')]
        self.assertEqual(calls, [("same", "F2", "null"), ("set", "H2", '"複測未通過"'), ("editing", "F2", "null"), ("append", "F2", '"12/29複驗結果："'),
                                 ("append", "F2", '"甲站：未通過，按下注後仍跳出連線異常"'), ("append", "F2", '"乙站：通過"'), ("editing", "F2", "null")])
        for words in ("按 Shift+← 共 35 次", "「文字顏色」，選「紅色」", "三、圖片", f"  {name}", f"script 要是 {common.sha256_text(retest.writer_script())[:12]}",
                      f"四、等 4 秒", f"retest.py check --folder '{self.folder}' --row 2 --after", "瀏覽器工具寫不進去時：請測試人員把 H2 選成「複測未通過」"):
            self.assertIn(words, self.said)
        self.assertEqual(said[-4:-1], ["12/29複驗結果：", "甲站：未通過，按下注後仍跳出連線異常", "乙站：通過"])
        record = self.log()[-1]
        self.assertEqual({key: record[key] for key in ("type", "row", "day", "status", "was", "lines", "cells", "keys")},
                         {"type": "prepared", "row": 2, "day": "12/29", "status": "複測未通過", "was": "已修復", "cells": j["cells"], "keys": 35,
                          "lines": ["12/29複驗結果：", "甲站：未通過，按下注後仍跳出連線異常", "乙站：通過"]})
        self.assertEqual(record["before"]["name"], "buglist")
        self.assertEqual(load(self.folder, "writes", f"before-{record['key']}.json"), load(self.folder, "lists", "raw", "buglist.json"))

    def test_the_steps_for_a_row_that_passes_only_change_the_status(self):
        self.ready((3, "甲站"))
        j = self.ok("text", "--row", 3, "--before", "buglist")
        self.assertEqual((j["cells"], j["keys"], j["append"]), ({"status": "H3", "text": "F3"}, 0, None))
        self.assertEqual(re.findall(r'await checklistRetest\("(\w+)", "(\w+)"', self.said), [("typed", "F3"), ("same", "F3"), ("set", "H3")])
        self.assertIn("第 3 列（編號 2）：H3 處理狀態「已修復」→「複測通過」；F3 問題說明不加字。", self.said)
        self.assertIn("二、等 4 秒", self.said)
        for words in ("Shift+←", "文字顏色", "瀏覽器工具寫不進去時"):
            self.assertNotIn(words, self.said)

    def test_the_cells_are_where_the_columns_are_now(self):
        """列清單以後有人在前面加了一欄：位置照剛讀的那一份。"""
        self.ready((3, "甲站"))
        self.read("wider", [["優先", *HEAD], *[["高", *line] for line in ROWS[1:]]])
        self.assertEqual(self.ok("text", "--row", 3, "--before", "wider")["cells"], {"status": "I3", "text": "G3"})

    def test_a_status_that_is_already_the_one_to_write(self):
        self.read("buglist", changed(ROWS, 3, "複測未通過"))
        self.list("--row", 3)
        self.host("甲站")
        self.result(3, "甲站", "fail", "還是英文")
        self.ok("text", "--row", 3, "--before", "buglist")
        self.assertIn("一、處理狀態：H3 已經是「複測未通過」，不用寫。", self.said)
        self.assertEqual(re.findall(r'await checklistRetest\("(same|set|editing|append)"', self.said), ["editing", "append", "editing"])  # 最後一個是放圖片以前的

    def test_before_writing_the_row_must_still_be_the_bug_that_was_listed(self):
        self.ready((3, "甲站"))
        for name, rows, why in (
            ("text_changed", changed(ROWS, 3, add=["補充：手機版也一樣"]), "第 3 列（編號 2）在 now 裡的問題說明跟列清單時不同：有人改過"),
            ("status_changed", changed(ROWS, 3, "處理中"), "在 now 裡的處理狀態跟列清單時不同"),
            ("site_changed", changed(ROWS, 3, 站點="甲站/乙站"), "在 now 裡的站點跟列清單時不同"),
            ("number_changed", changed(ROWS, 3, 編號="7"), "在 now 裡的編號跟列清單時不同"),
            ("row_cleared", changed(ROWS, 3, text=""), "編號、問題說明、處理狀態、站點跟列清單時不同"),
            ("a_row_added_above", [HEAD, bug("9", "乙站", "別人剛加的"), *ROWS[1:]], "這一條現在在第 4 列，有人增加或刪除了列。用這一份擷取檔重新執行 retest.py list"),
        ):
            with self.subTest(name):
                self.read("now", rows)
                self.assertRegex(self.refused("text", "--row", 3, "--before", "now"), why)
        self.read("now", [ROWS[0], ROWS[1], ROWS[3]], nums=[1, 2, 4])  # 第 3 列被篩選掉了
        self.assertRegex(self.refused("text", "--row", 3, "--before", "now"), "第 3 列（編號 2）在 now 裡是隱藏的（或被篩選掉），讀不到內容，不能寫")
        self.read("now", changed(ROWS, 3, 備註="技術：已上版", 日期="12/21"))  # 別的欄位變了不管
        self.ok("text", "--row", 3, "--before", "now")

    def test_before_writing_the_capture_must_be_fresh(self):
        self.ready((3, "甲站"), (2, "甲站"), (2, "乙站"))
        self.read("old", ROWS, minutes_ago=31)
        self.assertRegex(self.refused("text", "--row", 3, "--before", "old"), "old.json 是 3[01] 分鐘前讀的，之後可能有人改過表單")
        self.read("recent", ROWS, minutes_ago=29)
        self.read("other-tab", ROWS, gid="15")
        self.assertRegex(self.refused("text", "--row", 3, "--before", "other-tab"), "是另一個分頁（gid 15），列清單時讀的是 gid 14")
        self.ok("text", "--row", 3, "--before", "recent")
        self.write(3, changed(ROWS, 3, "複測通過"), before="buglist", after="after-3")
        self.ok("check", "--row", 3, "--after", "after-3")
        self.assertRegex(self.refused("text", "--row", 2, "--before", "recent"), "recent.json 是上一條核對以前讀的，裡面可能沒有那一條寫的內容")
        self.ok("text", "--row", 2, "--before", "after-3")  # 上一條核對用的那一份可以接著用

    def test_looking_again_after_the_steps_were_printed_prints_the_same_steps(self):
        """寫到一半中斷、步驟不見了：不加 --before 再執行，印出來的跟那一次一樣，日期也是。"""
        self.ready((3, "甲站", "fail", "還是英文"))
        first = self.ok("text", "--row", 3, "--before", "buglist")
        printed, records = self.said, len(self.log())
        with mock.patch("retest.today", return_value="12/30"):
            again = self.ok("text", "--row", 3)
            self.assertEqual((again, self.said, len(self.log())), (first, printed, records))
            self.assertEqual((again["prepared"], again["append"], again["cells"]), (True, "12/29複驗結果：還是英文", {"status": "H3", "text": "F3"}))
            self.assertEqual(self.ok("text", "--row", 3, "--before", "buglist")["append"], "12/30複驗結果：還是英文")  # 重新印一次，就是那一天
        self.result(3, "甲站", "fail", "還是英文，手機版也是")  # 結果變了：之前印的不算
        again = self.ok("text", "--row", 3)
        self.assertEqual((again["prepared"], again["append"], "await checklistRetest" in self.said), (False, "12/29複驗結果：還是英文，手機版也是", False))


class Check(Retest):
    def setUp(self):
        super().setUp()
        self.ready((2, "甲站", "fail", "按下注後仍跳出連線異常"), (2, "乙站"), (3, "甲站"))
        self.lines = ["12/29複驗結果：", "甲站：未通過，按下注後仍跳出連線異常", "乙站：通過"]

    def test_a_row_that_passes(self):
        self.write(3, changed(ROWS, 3, "複測通過"))
        j = self.ok("check", "--row", 3, "--after", "after")
        self.assertEqual(j, {"ok": True, "row": 3, "no": "2", "status": "複測通過", "added": 0, "others": [], "others_total": 0, "accepted": False, "left": [2]})
        record = self.log()[-1]
        self.assertEqual((record["type"], record["status"], record["lines"], record["differences"], record["quote"], record["after"]["name"]),
                         ("done", "複測通過", [], [], None, "after"))
        self.assertEqual(self.ok("text", "--row", 3)["state"], "done")

    def test_a_row_that_fails_with_its_shots_below_the_text(self):
        name = self.write(2, ROWS)["images"][0]["name"]
        self.read("after", changed(ROWS, 2, "複測未通過", [*self.lines, name]))
        j = self.ok("check", "--row", 2, "--after", "after")
        self.assertEqual((j["status"], j["added"], j["left"]), ("複測未通過", 3, [3]))
        self.assertEqual(self.log()[-1]["images"], [name])
        done = self.ok("text", "--row", 2)
        self.assertEqual((done["state"], done["status"], done["append"]), ("done", "複測未通過", "\n".join(self.lines)))

    def test_what_is_not_as_it_should_be_is_not_recorded(self):
        name = self.write(2, ROWS)["images"][0]["name"]
        full = [*self.lines, name]
        for case, rows, why in (
            ("nothing_written", ROWS, ["H2（處理狀態）：應該是「複測未通過」，現在是「已修復」", "F2（問題說明）：原文下面應該加上「12/29複驗結果： 甲站.*」，現在沒有加"]),
            ("status_not_written", changed(ROWS, 2, add=full), ["H2（處理狀態）：應該是「複測未通過」，現在是「已修復」"]),
            ("status_is_another_word", changed(ROWS, 2, "複測通過", full), ["H2（處理狀態）：應該是「複測未通過」，現在是「複測通過」"]),
            ("text_not_written", changed(ROWS, 2, "複測未通過"), ["F2（問題說明）：原文下面應該加上.*現在沒有加"]),
            ("a_line_left_out", changed(ROWS, 2, "複測未通過", [self.lines[0], self.lines[2], name]), ["F2（問題說明）：原文下面應該加上.*現在多的是「12/29複驗結果： 乙站：通過"]),
            ("shot_left_out", changed(ROWS, 2, "複測未通過", self.lines), ["F2（問題說明）：原文下面應該加上"]),
            ("a_word_wrong", changed(ROWS, 2, "複測未通過", [self.lines[0], self.lines[1].replace("仍", "還"), self.lines[2], name]), ["F2（問題說明）：原文下面應該加上"]),
            ("joined_to_the_last_line", changed(ROWS, 2, "複測未通過", text=FIRST + "\n".join(full)), ["F2（問題說明）：原文跟寫之前不同"]),
            ("the_whole_cell_replaced", changed(ROWS, 2, "複測未通過", text="\n".join(full)), ["F2（問題說明）：原文跟寫之前不同，現在是「12/29複驗結果：.*原本是「甲 遊戲一"]),
            ("written_on_the_row_below", changed(changed(ROWS, 3, "複測未通過", full), 2), ["H2（處理狀態）", "F2（問題說明）"]),
            ("a_row_added_above_after_it_was_read", [HEAD, bug("9", "乙站", "別人剛加的"), *changed(ROWS, 2, "複測未通過", full)[1:]],
             ["H2（處理狀態）", "F2（問題說明）", "這一條的內容現在在第 3 列：有人增加或刪除了列"]),
            ("a_column_added_after_it_was_read", [["優先", *line] for line in changed(ROWS, 2, "複測未通過", full)], ["表頭的位置跟寫之前不同"]),
        ):
            with self.subTest(case):
                self.read("after", rows)
                problems = self.refused("check", "--row", 2, "--after", "after", code=1).split("\n")
                self.assertEqual(len(problems), len(why), problems)
                for problem, words in zip(problems, why):
                    self.assertRegex(problem, words)
                self.assertIn("這一條還沒有寫好", self.said)
        self.read("after", changed(ROWS, 2, "複測未通過", full))
        self.ok("check", "--row", 2, "--after", "after")

    def test_a_row_that_passes_must_not_get_any_text(self):
        self.write(3, changed(ROWS, 3, "複測通過", ["12/29複驗結果：通過"]))
        self.assertRegex(self.refused("check", "--row", 3, "--after", "after", code=1), "F3（問題說明）：原文下面應該沒有加字，現在多的是「12/29複驗結果：通過」")

    def test_what_others_changed_meanwhile_is_listed_but_does_not_stop_it(self):
        rows = changed(changed(ROWS, 3, "複測通過", 備註="技術：已上版"), 4, "已修復", ["補充"])
        rows.append(bug("4", "乙站", "別人新登記的"))
        self.write(3, rows)
        j = self.ok("check", "--row", 3, "--after", "after")
        self.assertEqual(j["others_total"], 11)
        self.assertEqual(j["others"][:3], ["K3：現在是「技術：已上版」，原本是空白", "F4：現在是「甲 載入畫面有別的廠商字樣 補充」，原本是「甲 載入畫面有別的廠商字樣」", "H4：現在是「已修復」，原本是「處理中」"])
        self.assertIn("別的格子有 11 格跟寫之前不同", self.said)
        self.assertEqual(self.ok("status")["others"], [{"row": 3, "no": "2", "cells": j["others"], "total": 11}])

    def test_a_long_list_of_other_changes_says_how_many_were_left_out(self):
        self.write(3, [*changed(ROWS, 3, "複測通過"), *[bug(str(n), "乙站", f"別人新登記的 {n}") for n in range(10, 20)]])
        j = self.ok("check", "--row", 3, "--after", "after")
        self.assertEqual((len(j["others"]), j["others_total"]), (retest.MOST_LISTED, 80))
        self.assertIn("還有 50 格沒有列出", self.said)

    def test_the_tester_explains_a_difference(self):
        self.write(3, changed(ROWS, 3, "複測通過", ["12/29 我自己補一句"]))
        self.assertIn("沒有收到測試人員的原話", self.refused("check", "--row", 3, "--after", "after", "--accept", stdin=""))
        j = self.ok("check", "--row", 3, "--after", "after", "--accept", stdin="那一句是我加的\n")
        self.assertEqual((j["accepted"], j["status"]), (True, "複測通過"))
        record = self.log()[-1]
        self.assertEqual((record["quote"], len(record["differences"])), ("那一句是我加的", 1))
        self.assertEqual(self.ok("status")["counts"]["done"], 1)

    def test_what_cannot_be_checked(self):
        self.assertRegex(self.refused("check", "--row", 3, "--after", "buglist"), "第 3 列（編號 2）還沒有印出寫入的步驟.*text --row 3 --before")
        self.write(3, changed(ROWS, 3, "複測通過"))
        self.read("early", changed(ROWS, 3, "複測通過"), minutes_ago=5)
        self.read("other-tab", changed(ROWS, 3, "複測通過"), gid="15")
        self.read("hidden", changed(ROWS, 3, "複測通過"), nums=[1, 2, 3, 5])
        put_csv(self, os.path.join(self.folder, "lists", "raw"), "from-csv", changed(ROWS, 3, "複測通過"), gid=GID)
        for name, after, why in (
            ("read_before_the_steps_were_printed", "early", "early.json 是印出寫入步驟以前讀的"),
            ("another_tab", "other-tab", "是另一個分頁（gid 15）"),
            ("a_row_hidden_meanwhile", "hidden", "第 4 列，寫之前與現在有一次是隱藏的"),
            ("read_another_way", "from-csv", "用不同的方式讀的"),
            ("not_read", "missing", "要先讀取那個分頁"),
            ("row_not_listed", "after", "第 4 列不在要複驗的清單裡"),
        ):
            with self.subTest(name):
                self.assertRegex(self.refused("check", "--row", 4 if name == "row_not_listed" else 3, "--after", after), why)
        self.read("shifted", [HEAD, bug("9", "乙站", "別人剛加的", "處理中"), *ROWS[1:]])
        self.ok("list", "--capture", "shifted", "--status", "已修復")  # 印出步驟以後列號變了（現在是第 4 列）：要重新印
        self.assertRegex(self.refused("check", "--row", 4, "--after", "after"), "第 4 列（編號 2）還沒有印出寫入的步驟，或印出以後又記了新的結果、重新列過清單")
        self.assertEqual(self.ok("text", "--row", 4)["prepared"], False)
        self.list()
        self.result(3, "甲站", "fail", "重新整理以後又是英文")  # 印出步驟以後結果變了：要重新印
        self.assertRegex(self.refused("check", "--row", 3, "--after", "after"), "印出以後又記了新的結果")
        self.result(3, "甲站")
        self.ok("text", "--row", 3, "--before", "buglist")
        key = self.log()[-1]["key"]
        saved = os.path.join(self.folder, "writes", f"before-{key}.json")
        kept = read_bytes(saved)
        rewrite(self.folder, lambda capture: capture["rows"][2].__setitem__(7, "複測通過"), "writes", f"before-{key}.json")
        self.assertRegex(self.refused("check", "--row", 3, "--after", "after"), "寫之前的那一份內容不見了或被改過")
        os.unlink(saved)
        self.assertRegex(self.refused("check", "--row", 3, "--after", "after"), "寫之前的那一份內容不見了或被改過")
        write_bytes(saved, kept)
        self.read("after", changed(ROWS, 3, "複測通過"))
        self.ok("check", "--row", 3, "--after", "after")

    def test_a_row_that_is_done_cannot_be_done_again(self):
        self.write(3, changed(ROWS, 3, "複測通過"))
        self.ok("check", "--row", 3, "--after", "after")
        for action, args, stdin in (("check", ("--row", 3, "--after", "after"), None), ("text", ("--row", 3, "--before", "after"), None),
                                    ("result", ("--file", self.result_file(**self.given(3, "甲站", "fail", "又壞了"))), None), ("decide", ("--row", 3, "--verdict", "fail"), "不算")):
            with self.subTest(action):
                self.assertRegex(self.refused(action, *args, stdin=stdin), "第 3 列（編號 2）已經寫進表單、核對過了")

    def test_nothing_to_write_is_checked_against_the_same_capture(self):
        self.read("buglist", changed(ROWS, 3, "複測通過"))
        self.list("--row", 3)
        self.result(3, "甲站")
        self.ok("text", "--row", 3, "--before", "buglist")
        self.assertIn("一、處理狀態：H3 已經是「複測通過」，不用寫。", self.said)
        self.assertIn(f"二、沒有要寫的。直接執行（用剛才那一份擷取檔）：\n  python3 scripts/checklist/retest.py check --folder '{self.folder}' --row 3 --after 'buglist'", self.said)
        self.assertEqual(self.ok("check", "--row", 3, "--after", "buglist")["status"], "複測通過")

    def test_a_bug_retested_again_after_it_was_done_is_a_new_one(self):
        self.write(2, changed(ROWS, 2, "複測未通過", self.lines + [self.ok("text", "--row", 2)["images"][0]["name"]]))
        self.ok("check", "--row", 2, "--after", "after")
        self.read("buglist", load(self.folder, "lists", "raw", "after.json")["rows"])
        j = self.list("--status", "複測未通過")
        self.assertEqual([(each["row"], each["state"]) for each in j["bugs"]], [(2, "missing")])
        self.assertEqual(self.ok("status")["earlier"], [{"row": 2, "no": "1", "status": "複測未通過"}])


class Status(Retest):
    def test_before_anything_is_listed(self):
        j = self.ok("status")
        self.assertEqual((j["bugs"], j["counts"], j["hosts_left"], j["bad_lines"]), ([], {"done": 0, "pass": 0, "fail": 0, "ask": 0, "missing": 0}, [], []))

    def test_every_bug_and_every_site(self):
        self.list("--status", "已修復", "--row", 4)
        self.host("甲站")
        self.result(2, "甲站", "ask", "技術說遊戲商未提供")
        self.result(3, "甲站", "fail", "還是英文")
        j = self.ok("status")
        self.assertEqual(j["folder"], self.folder)
        self.assertEqual(j["bugs"], [
            {"row": 2, "no": "1", "state": "missing", "sites": {"甲站": "ask", "乙站": None}, "written": None, "prepared": False},
            {"row": 3, "no": "2", "state": "fail", "sites": {"甲站": "fail"}, "written": None, "prepared": False},
            {"row": 4, "no": "3", "state": "missing", "sites": {"乙站": None}, "written": None, "prepared": False}])
        self.assertEqual((j["counts"], j["hosts"], j["hosts_left"]), ({"done": 0, "pass": 0, "fail": 1, "ask": 0, "missing": 2}, ["甲站"], ["乙站"]))
        self.assertEqual(j["by_site"], {
            "甲站": [{"row": 2, "no": "1", "verdict": "ask", "text": "技術說遊戲商未提供"}, {"row": 3, "no": "2", "verdict": "fail", "text": "還是英文"}],
            "乙站": [{"row": 2, "no": "1", "verdict": None, "text": None}, {"row": 4, "no": "3", "verdict": None, "text": None}]})
        self.assertEqual(([(each["row"], each["site"], each["text"]) for each in j["ask"]], j["decided"]), ([(2, "甲站", "技術說遊戲商未提供")], []))
        self.assertEqual(self.said.splitlines()[:3], ["第 2 列（編號 1）：還有站沒有結果　甲站 等測試人員判斷、乙站 還沒有結果", "第 3 列（編號 2）：有站沒通過，還沒寫進表單　甲站 未通過",
                                                    "第 4 列（編號 3）：還有站沒有結果　乙站 還沒有結果"])
        self.ok("text", "--row", 3, "--before", "buglist")
        self.assertEqual([each["prepared"] for each in self.ok("status")["bugs"]], [False, True, False])
        self.assertIn("第 3 列（編號 2）：有站沒通過，還沒寫進表單（已經印出寫入的步驟，還沒有核對）", self.said)
        self.ok("decide", "--row", 2, "--verdict", "pass", stdin="遊戲商未提供算通過")
        j = self.ok("status")
        self.assertEqual((j["ask"], j["decided"]), ([], [{"row": 2, "no": "1", "site": "甲站", "verdict": "pass", "quote": "遊戲商未提供算通過"}]))

    def test_a_line_of_the_log_that_cannot_be_read(self):
        self.ready((3, "甲站"))
        append_bytes(os.path.join(self.folder, "retests.jsonl"), '{"type":"result","key":"寫到一半'.encode("utf-8")[:-1] + b"\n")
        j = self.ok("status")
        self.assertEqual((j["bad_lines"], j["counts"]["pass"]), ([4], 1))
        self.assertEqual(self.result(2, "甲站")["missing"], ["乙站"])  # 後面照樣能記


class CommandLine(Retest):
    """用命令列從頭做到尾：編碼、參數、退出碼。"""

    def cli(self, action, *args, stdin=None):
        r = run("retest.py", action, *map(str, args), stdin=stdin)
        return r.returncode, last_json(r), r.stdout

    def test_one_bug_from_start_to_done(self):
        day = time.strftime("%m/%d")
        code, made, _ = self.cli("start", "--book", GOOD_BOOK, "--images", "none", "--root", self.root, "--dir", self.settings)
        folder = made["folder"]
        self.read("buglist", ROWS, folder=folder)
        self.assertEqual(self.cli("list", "--folder", folder, "--capture", "buglist", "--status", "已修復")[1]["sites"], ["甲站", "乙站"])
        for site, (front, admin) in SITES.items():
            self.assertEqual(self.cli("host", "--folder", folder, "--site", site, "--front-host", front, "--admin-host", admin, "--dir", self.settings)[0], 0)
        self.assertEqual(self.cli("host", "--folder", folder, "--site", "甲站", "--front-host", SITES["乙站"][0], "--admin-host", SITES["甲站"][1], "--dir", self.settings)[0], 1)
        path = os.path.join(folder, "result.json")
        for site, verdict, text in (("甲站", "ask", "技術回覆「遊戲商未提供」，注單詳情還是空白"), ("乙站", "fail", "按下注後仍跳出連線異常")):
            write_json(path, {"row": 2, "site": site, "verdict": verdict, "text": text, "shots": [evidence(folder)]})
            self.assertEqual(self.cli("result", "--folder", folder, "--file", path)[0], 0)
        self.assertEqual(self.cli("text", "--folder", folder, "--row", 2)[1]["state"], "ask")
        self.assertEqual(self.cli("decide", "--folder", folder, "--row", 2, "--verdict", "pass", stdin="「遊戲商未提供」算通過\n")[1]["state"], "fail")
        code, j, said = self.cli("text", "--folder", folder, "--row", 2, "--before", "buglist")
        lines = [f"{day}複驗結果：", "甲站：通過", "乙站：未通過，按下注後仍跳出連線異常"]
        self.assertEqual((code, j["append"], j["cells"]), (0, "\n".join(lines), {"status": "H2", "text": "F2"}))
        self.assertIn(f'await checklistRetest("append", "F2", "{lines[2]}", ', said)
        self.read("after", ROWS, folder=folder)
        code, j, said = self.cli("check", "--folder", folder, "--row", 2, "--after", "after")
        self.assertEqual((code, j["ok"], len(j["problems"])), (1, False, 2))
        self.read("after", changed(ROWS, 2, "複測未通過", lines), folder=folder)
        self.assertEqual(self.cli("check", "--folder", folder, "--row", 2, "--after", "after")[1]["left"], [3])
        code, j, said = self.cli("status", "--folder", folder)
        self.assertEqual((code, j["counts"]), (0, {"done": 1, "pass": 0, "fail": 0, "ask": 0, "missing": 1}))
        self.assertIn("第 2 列（編號 1）：做完了，處理狀態寫「複測未通過」", said)

    def test_arguments_that_are_wrong(self):
        for args in (("list", "--folder", self.folder), ("list", "--folder", self.folder, "--capture", "../x"), ("text", "--folder", self.folder, "--row", "0"),
                     ("text", "--folder", self.folder, "--row", "二"), ("check", "--folder", self.folder, "--row", "2"), ("status",), ("start",), ("write", "--folder", self.folder), ()):
            with self.subTest(args):
                r = call("retest.py", *args)
                self.assertEqual((r.returncode, last_json(r)["ok"]), (2, False))
                self.assertIn("命令列參數不對", last_json(r)["problems"][0])

    def test_two_programs_do_not_write_at_the_same_time(self):
        self.list()
        real = common.locked
        with common.locked(self.folder), mock.patch.object(common, "locked", lambda folder: real(folder, 0)):
            self.assertIn("另一支程式正在寫", self.refused("host", "--site", "甲站", "--front-host", SITES["甲站"][0], "--admin-host", SITES["甲站"][1], "--dir", self.settings))
            self.ok("status")


MD = os.path.join(ROOT, ".claude", "skills", "test-checklist", "retest.md")
ACTIONS = ("start", "list", "host", "result", "decide", "text", "check", "status")


class Doc(Retest):
    """retest.md 是 AI 照著做的規範：它寫的指令、範例、輸出的欄位，都要跟程式相同。"""

    def setUp(self):
        super().setUp()
        self.md = read_text(MD)

    def test_every_action_has_a_command_to_copy_and_the_program_takes_it(self):
        commands = re.findall(r"python3 scripts/checklist/retest\.py ([a-z]+)((?:[^`\n<]|<[^<>\n]+>)*)", self.md)
        self.assertEqual(sorted({action for action, _ in commands}), sorted(ACTIONS))
        for action, rest in commands:
            with self.subTest(action + rest):
                with mock.patch.object(sys, "argv", ["retest.py"]):
                    shown = call("retest.py", action, "--help").stdout
                self.assertIn(f"retest.py {action}", shown)
                self.assertEqual([option for option in re.findall(r"--[a-z][a-z0-9-]*", rest) if option not in shown], [])
                self.assertEqual((re.findall(r"<[^<>\n]+>", re.sub(r"'[^']*'", "", rest)), '"' in rest), ([], False))  # 值都放在單引號裡

    def test_the_testers_words_are_sent_by_a_quoted_here_document(self):
        lines = [line.strip() for line in self.md.splitlines() if re.search(r"retest\.py (decide|check [^`\n]*--accept)", line) and "python3 " in line]
        self.assertEqual((len(lines), [line for line in lines if not line.endswith("<<'QUOTE'")], len(re.findall(r"(?m)^ *QUOTE$", self.md))), (2, [], 2))

    def test_the_example_of_a_result_is_accepted(self):
        example, = re.findall(r"```json\n(.*?)```", self.md, re.DOTALL)
        found = retest.read_result(self.result_file(**json.loads(example)))
        self.assertEqual((sorted(found), found["verdict"]), (sorted(retest.RESULT), "fail"))
        for bad in ({**found, "text": "a=1"}, {**found, "verdict": "不通過"}, {key: value for key, value in found.items() if key != "shots"}):
            with self.assertRaises(common.Refused):
                retest.read_result(self.result_file(**bad))

    def test_every_field_the_document_names_is_one_the_program_gives(self):
        """文件說看哪個欄位，程式的輸出就要有那個欄位：改了名稱而文件沒有改，AI 會找不到。"""
        self.ready((2, "甲站", "fail", "還是連線異常"), (2, "乙站"))
        listed, text, status = self.list(), self.ok("text", "--row", 2), self.ok("status")
        made = self.start()
        for where, given, named in (("start", made, ("folder", "book_id")), ("list", listed, ("statuses", "bugs", "sites", "no_sites", "notes")),
                                    ("text", text, ("state", "missing", "status", "append", "images", "upload", "not_uploaded")),
                                    ("upload", text["upload"], ("from", "files", "folder", "to")),
                                    ("status", status, ("counts", "by_site", "ask", "decided", "others", "hosts_left", "bugs")),
                                    ("counts", status["counts"], ("missing", "pass", "fail")), ("one bug", status["bugs"][0], ("prepared",))):
            with self.subTest(where):
                self.assertEqual([name for name in named if name not in given or f"`{name}`" not in self.md], [])
        self.assertEqual([state for state in ("missing", "ask", "pass", "fail") if f"- `{state}`：" not in self.md.split("### 1. 看要寫什麼")[1].split("### 2.")[0]], [])
        self.assertEqual([word for word in (retest.PASSED, retest.FAILED, "MM/DD複驗結果") if word not in self.md], [])

    def test_the_steps_the_document_explains_are_the_steps_the_program_prints(self):
        self.ready((2, "甲站", "fail", "還是連線異常"), (2, "乙站"))
        self.ok("text", "--row", 2, "--before", "buglist")
        for words in ("scripts/checklist/retest_writer.js", 'await checklistRetest("where")', 'await checklistRetest("focus")', 'await checklistRetest("typed", "F', "再按一次 Enter 進入編輯",
                      "按 Ctrl+End", "按 Ctrl+Enter 換行", "按 Shift+←", "「文字顏色」", "「紅色」", "inCell", "打 @ 與檔名，等 3 秒，點選單裡那個檔案", "等 4 秒，重新讀"):
            with self.subTest(words):
                self.assertEqual((words in self.said, words in self.md), (True, True))
        for op in ("same", "set", "editing", "append"):
            with self.subTest(op):
                self.assertEqual((f'await checklistRetest("{op}"' in self.said, f"`{op}`" in self.md), (True, True))

    def test_sections_of_other_documents_it_points_to_exist(self):
        here = os.path.dirname(MD)
        named = re.findall(r"`([a-zA-Z_]+\.md)`「([^」]+)」", self.md)
        self.assertGreaterEqual(len(named), 8)
        for name, title in named:
            with self.subTest(f"{name}「{title}」"):
                headings = [line for line in read_text(os.path.join(here, name)).splitlines() if line.startswith("#")]
                self.assertTrue(any(title in line for line in headings))
        for link in re.findall(r"\]\(([^)#\s]+)\)", self.md):
            self.assertTrue(os.path.isfile(os.path.join(here, link)), link)


# ---- 寫入腳本 ----

# 假的試算表頁面。scenarios 的每一個各在一個新的頁面上做：page 是頁面的樣子，steps 依序做。
# 文字是一段 JavaScript（第一段連同整支寫入腳本執行，之後只寫呼叫）；{"type"} 是用鍵盤打字，{"press"} 是按鍵，{"page"} 是頁面變了。
# 沒有在編輯時（editor 是空的）：複製事件給 copied，貼上會把那一格換掉；編輯中：貼上接在編輯框的字後面。
FAKE_PAGE = r"""
const fs = require("fs");
const [file, given] = process.argv.slice(1);
const whole = fs.readFileSync(file, "utf8").replace(/\r\n?/g, "\n").split("// BEGIN retest\n")[1].split("\n// END retest")[0];
globalThis.DataTransfer = class {
  held = new Map();
  setData(type, text) { this.held.set(type, text); }
  getData(type) { return this.held.get(type) ?? ""; }
  get types() { return Object.freeze([...this.held.keys()]); }
};
globalThis.ClipboardEvent = class extends Event {
  constructor(type, init) { super(type, init); this.clipboardData = init.clipboardData; }
};
const AsyncFunction = (async () => {}).constructor;
const play = async ({ page, steps }) => {
  delete globalThis.checklistRetest;
  const script = whole.replace(...page.miscopied).replaceAll("\n", page.newline);
  const pasted = [], results = [];
  const cell = Object.assign(new EventTarget(), { id: page.cellId, innerText: page.editor });
  const offscreen = Object.assign(new EventTarget(), { id: "" });  // 複製以後，輸入位置移到這裡
  const land = (apply) => { if (page.lands === "later") setTimeout(apply, 300); else if (page.lands !== "never") apply(); };
  for (const place of [cell, offscreen]) {
    place.addEventListener("copy", (event) => {
      if (page.copied === null || !event.bubbles) return;  // 試算表在外層接收事件
      for (const [type, text] of Object.entries(page.copied)) event.clipboardData.setData(type, text);
      document.activeElement = offscreen;
      if (page.answers) event.preventDefault();
    });
    place.addEventListener("paste", (event) => {
      if (!page.pastes || !event.bubbles) return;
      const text = event.clipboardData.getData("text/plain");
      pasted.push(text);
      if (cell.innerText !== "") land(() => { cell.innerText = page.lands === "replaced" ? text : cell.innerText + text; });
      else land(() => { page.copied = { ...page.copied, "text/plain": page.lands === "other" ? "別的值" : text }; });
      event.preventDefault();
    });
  }
  const box = { id: "t-name-box", value: page.box, selected: false, select() { this.selected = true; }, focus() { if (page.focusable) document.activeElement = box; } };
  globalThis.location = { pathname: page.path, hash: page.hash };
  globalThis.document = { activeElement: page.active === "box" ? box : cell, querySelector: (what) => (what === "#t-name-box" && page.box !== null ? box : null) };
  let loaded = false;
  for (const step of steps) {
    const at = document.activeElement;
    if (step.type !== undefined) {
      if (at === box) box.value = box.selected ? step.type : box.value + step.type;
      else cell.innerText += step.type;
      box.selected = false;
    } else if (step.press === "Enter") {
      if (at === box) document.activeElement = cell;
    } else if (step.press === "ctrl+Enter") {
      cell.innerText += "\n";
    } else if (step.page) {
      Object.assign(page, step.page);
      if ("editor" in step.page) cell.innerText = page.editor;
      if ("box" in step.page) box.value = page.box;
      if ("hash" in step.page) location.hash = page.hash;
      document.activeElement = cell;
    } else {
      const running = new AsyncFunction((loaded ? "" : script + page.newline) + "return " + step)().catch((error) => ({ error: error.message }));
      loaded = true;
      if (page.meanwhile) {
        if ("hash" in page.meanwhile) location.hash = page.meanwhile.hash;
        if ("editor" in page.meanwhile) cell.innerText = page.meanwhile.editor;
        if ("copied" in page.meanwhile) page.copied = page.meanwhile.copied;
      }
      results.push(await running);
    }
  }
  return { results, pasted, box: box.value, editor: cell.innerText, copied: page.copied && page.copied["text/plain"] };
};
(async () => {
  const done = [];
  for (const scenario of JSON.parse(fs.readFileSync(given, "utf8"))) done.push(await play(scenario));
  process.stdout.write(JSON.stringify(done));
})();
"""
TABLE = "application/x-vnd.google-spreadsheet-compact-table+json"  # 試算表複製時另外附的一份；公式在裡面寫成開頭是 = 的字串
NO_FORMULA = '{"1":1,"2":[-3,194],"3":{},"4":[{"2":4224,"15":"Arial"}],"5":[-3,0],"15":{"1":3,"2":1},"20":3}'
A_FORMULA = '{"1":1,"2":[203,194],"3":{"1":[2],"4":[""]},"5":[-2,0],"8":["=IF(R[0]C[1]=1,1,)"],"9":[0],"20":2}'
INFO = {"book": {"id": "BOOKPROV0001"}}
OLD_TEXT = '甲 遊戲一 按下注會跳出連線異常\n注單號："B1001"'  # 兩行、有引號的問題說明


def copied(text, table=NO_FORMULA):
    """選著一格時複製出來的內容。有好幾行的，整格用雙引號包起來、裡面的雙引號寫兩次：真的試算表就是這樣。"""
    doubled = text.replace('"', '""')
    return {"text/plain": f'"{doubled}"' if "\n" in text else text, "text/html": "<table></table>", TABLE: table}


PAGE = {"path": "/spreadsheets/d/BOOKPROV0001/edit", "hash": f"#gid={GID}", "box": "H2", "active": "cell", "cellId": "waffle-rich-text-editor", "editor": "",
        "copied": copied("已修復"), "answers": True, "pastes": True, "lands": "now", "focusable": True, "newline": "\n", "miscopied": ["", ""], "meanwhile": None}


def on_pages(tc, *scenarios):
    """每一個 scenario 是（頁面跟 PAGE 不同的地方, 幾步）；回傳各自的結果。"""
    given = os.path.join(temp_dir(tc), "scenarios.json")
    write_json(given, [{"page": {**PAGE, **page}, "steps": list(steps)} for page, steps in scenarios])
    r = subprocess.run(["node", "-e", FAKE_PAGE, os.path.join(CK, "retest_writer.js"), given], capture_output=True)
    tc.assertEqual(r.returncode, 0, r.stderr.decode("utf-8", "replace"))
    return json.loads(r.stdout.decode("utf-8"))


def js(op, cell, text, now):
    """程式印的一個呼叫；now 是那一格現在應該的內容。"""
    return retest.writer_call(retest.writer_script(), op, cell, text, now, INFO, GID)


@unittest.skipUnless(shutil.which("node"), "node not installed")
class WriterJs(unittest.TestCase):
    def refusals(self, samples, page):
        """每一個樣本（名稱, 頁面不同的地方, 呼叫, 錯誤裡要有的字）都要擋下，而且什麼都沒有貼。"""
        done = on_pages(self, *(({**page, **change}, [text]) for _, change, text, _ in samples))
        for (name, _, _, why), got in zip(samples, done):
            with self.subTest(name):
                self.assertIn(why, got["results"][0].get("error", "沒有擋下"))
                self.assertEqual(got["pasted"], [])

    def test_where_and_selecting_a_cell(self):
        typed = 'await checklistRetest("typed", "F12")'
        where, selected, into_cell, other, stuck, none, unknown = on_pages(
            self,
            ({}, ['await checklistRetest("where")']),
            ({}, ['await checklistRetest("focus")', {"type": "F12"}, typed, {"press": "Enter"}, 'await checklistRetest("where")']),
            ({}, ['await checklistRetest("where")', {"type": "F12"}, typed]),
            ({}, ['await checklistRetest("focus")', {"type": "F1"}, typed]),
            ({"focusable": False}, ['await checklistRetest("focus")']),
            ({"box": None}, ['await checklistRetest("where")']),
            ({}, ['await checklistRetest("write", "H2")']),
        )
        self.assertEqual(where["results"], [{"gid": GID, "nameBox": "H2", "inCell": True, "script": common.sha256_text(retest.writer_script())[:12]}])
        self.assertEqual((selected["results"], selected["box"]),
                         ([{"focused": True}, {"typed": "F12"}, {"gid": GID, "nameBox": "F12", "inCell": True, "script": where["results"][0]["script"]}], "F12"))
        self.assertIn("按 Esc 取消，不要按 Enter", into_cell["results"][-1]["error"])
        self.assertIn("「F1」", other["results"][-1]["error"])
        self.assertIn("沒有移到名稱框", stuck["results"][0]["error"])
        self.assertIn("沒有名稱框", none["results"][0]["error"])
        self.assertIn("沒有 write 這個動作", unknown["results"][0]["error"])

    def test_same_tells_whether_the_selected_cell_is_what_was_read(self):
        call = js("same", "F2", None, OLD_TEXT)
        page = {"box": "F2", "copied": copied(OLD_TEXT)}
        good, spaced = on_pages(self, (page, [call]), ({**page, "copied": copied(OLD_TEXT.replace(" ", " \u200b  ") + " \n")}, [call]))
        self.assertEqual((good["results"], good["pasted"], spaced["results"]), ([{"same": "F2"}], [], [{"same": "F2"}]))
        self.refusals((
            ("someone_added_a_line", {"copied": copied(OLD_TEXT + "\n補充")}, call, "F2 現在是「甲 遊戲一 按下注會跳出連線異常 注單號：\"B1001\" 補充」，跟讀取時的內容不同"),
            ("another_bug_is_in_this_row_now", {"copied": copied("別的 Bug")}, call, "有人改過，或列的位置變了"),
            ("cell_is_blank", {"copied": copied("")}, call, "F2 現在是空白"),
            ("two_cells_selected", {"copied": {**copied(""), "text/plain": "甲\t乙"}}, call, "讀不到選取的那一格現在的內容"),
            ("two_rows_selected", {"copied": {**copied(""), "text/plain": "甲\r\n乙"}}, call, "讀不到選取的那一格現在的內容"),
            ("content_cannot_be_read", {"copied": None}, call, "讀不到"),
            ("content_not_from_the_sheet", {"answers": False}, call, "讀不到"),
            ("another_cell", {"box": "F3"}, call, "選取的是「F3」，要寫的是「F2」"),
            ("the_template_open_in_the_same_browser", {"path": "/spreadsheets/d/BOOKTMPL0001/edit"}, call, "不是要寫的那一本"),
            ("another_tab", {"hash": "#gid=99"}, call, "gid=99"),
            ("enter_was_not_pressed", {"active": "box"}, call, "輸入位置不在儲存格"),
            ("a_dialog_has_the_focus", {"cellId": "find-input"}, call, "輸入位置不在儲存格"),
            ("check_copied_wrong", {}, call.replace(retest.check_code(OLD_TEXT), "0" * 12), "有地方抄錯或漏抄"),
            ("script_copied_wrong", {"miscopied": ["選取的是", "選的是"]}, call, "有地方抄錯或漏抄"),
        ), page)

    def test_set_replaces_the_status_only_when_it_is_what_was_read(self):
        call = js("set", "H2", "複測未通過", "已修復")
        good, later, blank, windows, other_account = on_pages(
            self, ({}, [call]), ({"lands": "later"}, [call]), ({"copied": copied("")}, [js("set", "H2", "複測通過", "")]), ({"newline": "\r\n"}, [call]),
            ({"path": "/spreadsheets/u/1/d/BOOKPROV0001/edit"}, [call]))
        for got in (good, later, windows, other_account):
            self.assertEqual((got["results"], got["pasted"], got["copied"]), ([{"set": "H2"}], ["複測未通過"], "複測未通過"))
        self.assertEqual((blank["results"], blank["pasted"]), ([{"set": "H2"}], ["複測通過"]))
        self.refusals((
            ("someone_changed_the_status", {"copied": copied("處理中")}, call, "H2 現在是「處理中」，跟讀取時的內容不同"),
            ("status_changed_while_checking", {"meanwhile": {"copied": copied("處理中")}}, call, "核對的時候，這一格的內容或輸入位置變了"),
            ("tab_changed_while_checking", {"meanwhile": {"hash": "#gid=99"}}, call, "gid=99"),
            ("a_formula", {"copied": copied("已修復", A_FORMULA)}, call, "這一格有公式"),
            ("sheet_does_not_take_it", {"pastes": False}, call, "沒有接收"),
            ("another_cell", {"box": "H3"}, call, "選取的是「H3」"),
            ("value_copied_wrong", {}, call.replace("複測未通過", "複測通過"), "有地方抄錯或漏抄"),
            ("cell_copied_wrong", {"box": "H3"}, call.replace('"H2"', '"H3"'), "有地方抄錯或漏抄"),
            ("another_book_in_the_call", {"path": "/spreadsheets/d/BOOKTMPL0001/edit"}, call.replace("BOOKPROV0001", "BOOKTMPL0001"), "有地方抄錯或漏抄"),
            ("hash_of_another_call", {}, call[:-66] + js("set", "H2", "複測通過", "已修復")[-66:], "有地方抄錯或漏抄"),
            ("hash_left_out", {}, call[:-68] + ")", "有地方抄錯或漏抄"),
            ("two_lines", {}, js("set", "H2", "複測\n未通過", "已修復"), "要貼的字要是一行"),
            ("nothing_to_paste", {}, js("set", "H2", " ", "已修復"), "要貼的字要是一行"),
        ), {})
        never, another = on_pages(self, ({"lands": "never"}, [call]), ({"lands": "other"}, [call]))
        for got in (never, another):  # 貼了，但是那一格沒有變成要寫的值：下拉選單沒有這個選項
            self.assertEqual(got["pasted"], ["複測未通過"])
            self.assertIn("貼上以後，H2 不是「複測未通過」：下拉選單可能沒有這個選項", got["results"][0]["error"])

    def test_editing_tells_whether_the_cell_is_being_edited(self):
        call = js("editing", "F2", None, OLD_TEXT)
        page = {"box": "F2", "editor": OLD_TEXT, "copied": copied(OLD_TEXT)}
        self.assertEqual(on_pages(self, (page, [call]))[0]["results"], [{"editing": "F2"}])
        self.refusals((
            ("enter_was_not_pressed_so_the_editor_is_empty", {"editor": ""}, call, "F2 編輯框裡現在是空白，跟讀取時的內容不同：還沒有進入編輯"),
            ("someone_changed_it_since", {"editor": OLD_TEXT + "\n補充"}, call, "跟讀取時的內容不同"),
            ("another_cell", {"box": "F3"}, call, "選取的是「F3」"),
            ("the_name_box_has_the_focus", {"active": "box"}, call, "輸入位置不在儲存格"),
        ), page)

    def test_append_adds_one_line_below_what_is_in_the_editor(self):
        lines = ["12/29複驗結果：", "甲站：未通過，按下注後仍跳出連線異常"]
        first, second = js("append", "F2", lines[0], OLD_TEXT), js("append", "F2", lines[1], OLD_TEXT + "\n" + lines[0])
        page = {"box": "F2", "editor": OLD_TEXT}
        newline = {"press": "ctrl+Enter"}
        good, later = on_pages(self, (page, [newline, first, newline, second]), ({**page, "lands": "later"}, [newline, first]))
        self.assertEqual(good["results"], [{"appended": "F2", "chars": 10}, {"appended": "F2", "chars": 18}])
        self.assertEqual((good["pasted"], good["editor"]), (lines, "\n".join([OLD_TEXT, *lines])))
        self.assertEqual(later["results"], [{"appended": "F2", "chars": 10}])
        self.refusals((
            ("not_editing_so_the_paste_would_replace_the_cell", {"editor": "", "copied": copied(OLD_TEXT)}, first, "編輯框裡現在是空白，跟讀取時的內容不同：還沒有進入編輯"),
            ("someone_changed_it_since", {"editor": OLD_TEXT + "\n補充"}, first, "跟讀取時的內容不同"),
            ("editor_changed_while_checking", {"meanwhile": {"editor": OLD_TEXT + "x"}}, first, "核對的時候，這一格的內容或輸入位置變了"),
            ("the_second_line_before_the_first", {}, second, "跟讀取時的內容不同"),
            ("another_cell", {"box": "F3"}, first, "選取的是「F3」"),
            ("another_tab", {"hash": "#gid=99"}, first, "gid=99"),
            ("line_copied_wrong", {}, first.replace("複驗", "復驗"), "有地方抄錯或漏抄"),
            ("two_lines_at_once", {}, js("append", "F2", "\n".join(lines), OLD_TEXT), "要貼的字要是一行"),
            ("sheet_does_not_take_it", {"pastes": False}, first, "沒有接收"),
        ), page)
        no_newline, replaced, never = on_pages(self, (page, [first]), ({**page, "lands": "replaced"}, [newline, first]), ({**page, "lands": "never"}, [newline, first]))
        for got in (no_newline, replaced, never):  # 貼了，但是編輯框裡不是原本的加上這一行：還沒有按 Enter，按 Esc 就不會存
            self.assertEqual(got["pasted"], [lines[0]])
            self.assertIn("貼上以後，F2 編輯框裡的字不是原本的加上這一行：按 Esc 放棄這次編輯", got["results"][0]["error"])

    def test_the_program_and_the_script_drop_the_same_blanks(self):
        """核對碼是去掉多餘的空白以後算的：兩邊去掉的要相同，不然每一格都會說內容不同。"""
        blanks = "\t\n\x0b\x0c\r\x1c\x1d\x1e\x1f \x85\xa0\u1680\u2000\u2001\u2002\u2003\u2004\u2005\u2006\u2007\u2008\u2009\u200a\u2028\u2029\u202f\u205f\u3000"
        unseen = "\u00ad\u061c\u115f\u1160\u180e\u200b\u200c\u200d\u200e\u200f\u202a\u202e\u2060\u206f\u3164\ufeff\uffa0"
        text = "".join(f"字{char}" for char in blanks) + "".join(f"詞{char}" for char in unseen) + "尾"
        self.assertEqual(common.norm(text), " ".join(["字"] * len(blanks)) + " " + "詞" * len(unseen) + "尾")
        got, = on_pages(self, ({"box": "F2", "editor": text}, [js("editing", "F2", None, text)]))
        self.assertEqual(got["results"], [{"editing": "F2"}])

    def test_the_calls_the_program_prints_write_what_check_expects(self):
        """照 text --before 印的每一個呼叫在假的頁面上做一次：都被接受，寫出來的就是 check 要的內容。"""
        tc = Retest("setUp")
        tc.setUp()
        self.addCleanup(tc.doCleanups)
        rows = changed(ROWS, 2, text=OLD_TEXT)
        tc.read("buglist", rows)
        tc.ready((2, "甲站", "fail", "按下注後仍跳出連線異常"), (2, "乙站"))
        printed = tc.ok("text", "--row", 2, "--before", "buglist")
        calls = [line.strip() for line in tc.said.splitlines() if line.lstrip().startswith('await checklistRetest("')]
        same, put, editing, *appends, image = calls
        name, newline = printed["images"][0]["name"], {"press": "ctrl+Enter"}
        status, text, picture = on_pages(
            self,
            ({"box": "F2", "copied": copied(OLD_TEXT)}, [same, {"page": {"box": "H2", "copied": copied("已修復")}}, put]),
            ({"box": "F2", "editor": OLD_TEXT}, [editing, *[step for call in appends for step in (newline, call)]]),
            ({"box": "F2", "editor": "\n".join([OLD_TEXT, *printed["append"].split("\n")])}, [image, newline, {"type": name}]),
        )
        self.assertEqual((status["results"], status["copied"]), ([{"same": "F2"}, {"set": "H2"}], "複測未通過"))
        self.assertEqual([sorted(result) for result in text["results"]], [["editing"], *[["appended", "chars"]] * 3])
        self.assertEqual(sum(result["chars"] for result in text["results"][1:]) + 2, printed["keys"])
        self.assertEqual(picture["results"], [{"editing": "F2"}])
        tc.read("after", changed(rows, 2, status["copied"], text=picture["editor"]))
        self.assertEqual(tc.ok("check", "--row", 2, "--after", "after")["added"], 3)

    def test_script_checked_out_on_windows_gives_the_same_calls(self):
        windows = os.path.join(temp_dir(self), "retest_writer.js")
        write_text(windows, read_text(retest.WRITER).replace("\n", "\r\n"))
        call = js("set", "H2", "複測通過", "已修復")
        with mock.patch("retest.WRITER", windows):
            self.assertEqual(js("set", "H2", "複測通過", "已修復"), call)
        write_text(windows, "// 沒有標記行\n")
        with mock.patch("retest.WRITER", windows), self.assertRaisesRegex(common.Refused, "找不到標記行"):
            retest.writer_script()


if __name__ == "__main__":
    unittest.main()
