# -*- coding: utf-8 -*-
"""scripts/checklist/sites.py 測試：AI 問了以後，用它把站點與公版寫進設定檔。

設定檔都在暫存資料夾裡，不碰這台電腦真的設定檔；資料全部是編造的。
公版的預設檔也是假的，放在同一個暫存資料夾裡；repo 裡真的那一份，這裡用不到。
每一種擋下的情況都確認設定檔一個字都沒有變，旁邊有應該通過的樣本。
"""

import os, sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from checklist_samples import *  # noqa: E402,F403
import common  # noqa: E402
import config  # noqa: E402

LINK = "https://docs.google.com/spreadsheets/d/"
TEMPLATES = {"--book": LINK + "BOOKTMPL0001/edit", "--cases": LINK + "BOOKCASE0001/edit#gid=42", "--cases-types": "電子,小遊戲", "--cases-name": "樣板商",
             "--buglist": LINK + "BOOKBUGS0001/edit?gid=7"}
JIA = {"--label": "甲站", "--front": "dev-a.example.com", "--admin": "dev-a-admin.example.com", "--accounts": "member01,agent01"}
YI = {"--label": "乙站", "--front": "dev-b.example.com", "--admin": "dev-b-admin.example.com", "--accounts": "none"}


def without(key, text=GOOD_ENV):
    """設定檔的內容去掉名稱以 key 開頭的鍵。"""
    return re.sub(f"(?m)^{key}\\w*=.*\n", "", text)


ONLY_TEMPLATES = without("(?:SITE|TEST)")  # 只有公版的五個鍵：預設檔的樣子
READY = {"ready": True, "problems": [], "defaults": []}  # 公版五個鍵用的都是 .env 填的


class Sites(unittest.TestCase):
    def setUp(self):
        self.folder = temp_dir(self)

    def at(self, name):
        return os.path.join(self.folder, name)

    def files(self):
        """設定檔與內容；資料夾不算（假的預設檔放在 scripts 資料夾裡）。"""
        return {name: read_text(self.at(name)) for name in sorted(os.listdir(self.folder)) if os.path.isfile(self.at(name))}

    def write(self, name, text):
        write_text(self.at(name), text)

    def defaults(self, text):
        """在放設定檔的資料夾裡放一份預設檔，回傳它的位置。text 是位元組時原樣寫入。"""
        path = self.at(os.path.join(*config.DEFAULTS.split("/")))
        os.makedirs(os.path.dirname(path), exist_ok=True)
        write_bytes(path, text if isinstance(text, bytes) else text.encode("utf-8"))
        return path

    def go(self, action, given=None, *more, **changed):
        """執行一個動作，回傳（退出碼, 最後一行）。given 是各參數；changed 換掉其中幾個（front="…"）。"""
        given = {**(given or {}), **{"--" + key.replace("_", "-"): value for key, value in changed.items()}}
        r = call("sites.py", action, *(text for pair in given.items() for text in pair), *more, "--dir", self.folder)
        return r.returncode, last_json(r)

    def ok(self, *args, **kw):
        code, j = self.go(*args, **kw)
        self.assertEqual((code, j["ok"]), (0, True), j)
        return j

    def refused(self, *args, **kw):
        """必須擋下，而且設定檔都沒有變；回傳各條說明。"""
        before = self.files()
        code, j = self.go(*args, **kw)
        self.assertEqual((code, j["ok"], self.files()), (2, False, before))
        return j["problems"]

    def options(self, problems):
        return [problem.split("：")[0] for problem in problems]

    # ---- list

    def test_nothing_written_yet(self):
        """沒有 .env，也沒有預設檔：跟以前一樣，五個鍵都還沒有填。"""
        j = self.ok("list")
        self.assertEqual((j["templates"]["ready"], len(j["templates"]["problems"]), j["templates"]["defaults"], j["sites"]), (False, 5, [], []))

    def test_first_use(self):
        """第一次用：寫公版，再寫兩站，列出來就能直接開始測。"""
        self.assertEqual(self.ok("templates", TEMPLATES), {"ok": True, "templates": READY})
        added = [self.ok("add", site)["site"] for site in (JIA, YI)]
        self.assertEqual(self.ok("list"), {"ok": True, "templates": READY, "sites": sorted(added, key=lambda site: site["env"])})
        self.assertEqual(added[0], {"label": "甲站", "env": common.absolute(self.at(".env.甲站")), "front_host": "dev-a.example.com", "admin_host": "dev-a-admin.example.com",
                                    "accounts": ["member01", "agent01"], "problems": []})
        self.assertEqual((added[1]["label"], added[1]["accounts"]), ("乙站", None))
        for site in added:
            effective, problems = config.load(site["env"])
            self.assertEqual((problems, effective["site"]["label"], effective["template_cases"]["name"]), ([], site["label"], "樣板商"))
        r = call("session_init.py", "--env", added[0]["env"], "--env", added[1]["env"], "--mode", "regression", "--book", GOOD_BOOK, "--images", "none",
                 "--root", temp_dir(self))
        self.assertEqual([site["site"] for site in last_json(r)["sessions"]], ["甲站", "乙站"])

    def test_env_with_a_site_in_it_is_a_site_too(self):
        """以前一個檔案放全部的鍵；只有公版、或站點的鍵都空白的 .env 不算一站。"""
        for text, sites in ((GOOD_ENV, ["示範站"]), (without("(?:SITE|TEST)"), []), (re.sub("(?m)^((?:SITE|TEST).*)=.*$", r"\1=", GOOD_ENV), [])):
            with self.subTest(sites):
                self.write(".env", text)
                j = self.ok("list")
                self.assertEqual(([site["label"] for site in j["sites"]], j["templates"]["ready"]), (sites, True))

    def test_what_is_wrong_with_a_site_or_the_templates(self):
        self.write(".env", GOOD_ENV.replace("樣板商", ""))
        self.write(".env.乙站", "SITE_LABEL=乙站\nSITE_FRONT_HOST=demo.example.com\nTEST_ACCOUNTS=member01\n")
        self.write(".env.丙站", "SITE_LABEL=丙站\nSITE_FRONT_HOST=dev-c.example.com\nSITE_ADMIN_HOST=dev-c-admin.example.com\nTEST_ACCOUNTS=none\nTEMPLATE_BOOK=none\n")
        write_bytes(self.at(".env.丁站"), "SITE_LABEL=丁站\n".encode("cp950"))
        j = self.ok("list")
        self.assertEqual((j["templates"]["ready"], self.options(j["templates"]["problems"])), (False, ["TEMPLATE_CASES_NAME"]))
        found = {os.path.basename(site["env"]): site for site in j["sites"]}
        self.assertEqual({name: self.options(site["problems"]) for name, site in found.items() if name != ".env.丁站"},
                         {".env": [], ".env.乙站": ["SITE_FRONT_HOST", "SITE_ADMIN_HOST"], ".env.丙站": ["TEMPLATE_BOOK"]})  # 公版的問題只列一次
        self.assertEqual((found[".env.乙站"]["front_host"], found[".env.乙站"]["accounts"]), (None, ["member01"]))
        self.assertEqual((found[".env.丁站"]["label"], "UTF-8" in found[".env.丁站"]["problems"][0]), (None, True))

    def test_the_example_and_other_files_are_not_sites(self):
        for name in (".env.example", ".envrc", "site.env"):
            self.write(name, GOOD_ENV)
        os.mkdir(self.at(".env.d"))
        self.assertEqual(self.ok("list")["sites"], [])

    def test_only_what_may_be_seen_is_printed(self):
        """公版的連結、不是這個工具的內容、填錯的值，都不印出來。"""
        self.write(".env", GOOD_ENV + "OTHER_PRIVATE=hunter2\n")
        self.write(".env.乙站", "SITE_LABEL=乙站\nSITE_FRONT_HOST=hunter2\nSITE_ADMIN_HOST=dev-b-admin.example.com\nTEST_ACCOUNTS=member01/hunter2\n")
        for args in (("list",), ("templates", "--book", LINK + "BOOKNEWT0001/edit", "--cases", "none", "--cases-types", "none", "--cases-name", "none", "--buglist", "none")):
            with self.subTest(args[0]):
                r = run("sites.py", *args, "--dir", self.folder)
                said = r.stdout + r.stderr
                self.assertEqual([word for word in ("hunter2", "BOOKTMPL0001", "BOOKCASE0001", "BOOKBUGS0001") if word in said], [])

    # ---- 公版的預設檔

    def test_a_new_computer_is_not_asked_for_the_templates(self):
        """新電腦沒有 .env：預設檔五個鍵都有填，公版就是填好了，只要寫站點就能開始測。預設檔的連結一樣不印。"""
        self.defaults(ONLY_TEMPLATES)
        r = run("sites.py", "list", "--dir", self.folder)
        self.assertEqual(last_json(r), {"ok": True, "templates": {"ready": True, "problems": [], "defaults": list(config.TEMPLATE_KEYS)}, "sites": []})
        self.assertEqual([word for word in ("BOOKTMPL0001", "BOOKCASE0001", "BOOKBUGS0001") if word in r.stdout + r.stderr], [])
        added = [self.ok("add", site)["site"] for site in (JIA, YI)]
        self.assertEqual(([site["problems"] for site in added], sorted(self.files())), ([[], []], [".env.乙站", ".env.甲站"]))
        for site in added:
            effective, problems = config.load(site["env"])
            self.assertEqual((problems, effective["template_book"], effective["template_cases"]["name"]), ([], {"id": "BOOKTMPL0001"}, "樣板商"))
        r = call("session_init.py", "--env", added[0]["env"], "--env", added[1]["env"], "--mode", "regression", "--book", GOOD_BOOK, "--images", "none",
                 "--root", temp_dir(self))
        self.assertEqual([site["site"] for site in last_json(r)["sessions"]], ["甲站", "乙站"])

    def test_env_is_used_before_the_defaults_key_by_key(self):
        """.env 有填的用 .env 的（none 也是有填）；空白的、沒有寫的才用預設檔的。"""
        self.defaults(ONLY_TEMPLATES)
        self.write(".env", "TEMPLATE_BUGLIST=none\nTEMPLATE_BOOK=\n")
        self.assertEqual(self.ok("list")["templates"],
                         {"ready": True, "problems": [], "defaults": ["TEMPLATE_BOOK", "TEMPLATE_CASES", "TEMPLATE_CASES_TYPES", "TEMPLATE_CASES_NAME"]})
        effective = config.load(self.ok("add", JIA)["site"]["env"])[0]
        self.assertEqual((effective["template_book"], effective["template_buglist"]), ({"id": "BOOKTMPL0001"}, None))

    def test_templates_are_written_to_env_and_the_defaults_are_left_alone(self):
        """templates 照舊寫這台電腦的 .env，之後用 .env 的。跟預設檔不同不用加 --replace；預設檔一個字都不變。"""
        path = self.defaults(ONLY_TEMPLATES)
        new = {**TEMPLATES, "--book": LINK + "BOOKTMPL0002/edit", "--cases-name": "別的名稱"}
        self.assertEqual(self.ok("templates", new)["templates"], READY)
        self.assertEqual((read_text(path), sorted(self.files())), (ONLY_TEMPLATES, [".env"]))
        effective = config.load(self.ok("add", JIA)["site"]["env"])[0]
        self.assertEqual((effective["template_book"], effective["template_cases"]["name"]), ({"id": "BOOKTMPL0002"}, "別的名稱"))
        self.assertRegex(self.refused("templates", TEMPLATES)[0], "--book、--cases-name.*--replace")  # 跟 .env 原本填的不同才要
        self.assertEqual(read_text(path), ONLY_TEMPLATES)

    def test_what_is_wrong_says_which_file_it_is_in(self):
        """預設檔填錯的，說明寫明是預設檔的值；.env 填錯的不寫，也不會悄悄改用預設檔裡對的值。填錯的值都不印。"""
        wrong = "TEMPLATE_BOOK=不是連結 hunter2"
        self.defaults(re.sub("(?m)^TEMPLATE_BOOK=.*$", wrong, ONLY_TEMPLATES))
        r = run("sites.py", "list", "--dir", self.folder)
        found = last_json(r)["templates"]
        self.assertEqual((found["ready"], found["defaults"], len(found["problems"])), (False, list(config.TEMPLATE_KEYS), 1))
        self.assertTrue(found["problems"][0].startswith("TEMPLATE_BOOK：" + config.FROM_DEFAULTS), found["problems"])
        self.assertIn(config.DEFAULTS, config.FROM_DEFAULTS)
        self.assertNotIn("hunter2", r.stdout + r.stderr)
        self.assertEqual(self.ok("add", JIA)["site"]["problems"], [])  # 公版的問題只列在 templates

        self.defaults(ONLY_TEMPLATES)
        self.write(".env", wrong + "\n")
        r = run("sites.py", "list", "--dir", self.folder)
        found = last_json(r)["templates"]
        self.assertEqual((found["ready"], found["defaults"], self.options(found["problems"])), (False, list(config.TEMPLATE_KEYS[1:]), ["TEMPLATE_BOOK"]))
        self.assertNotIn(config.DEFAULTS, found["problems"][0])
        self.assertNotIn("hunter2", r.stdout + r.stderr)
        self.assertIn("--book", self.refused("templates", TEMPLATES)[0])  # 填錯的也是填過，確定要換掉才加 --replace
        self.assertEqual(self.ok("templates", TEMPLATES, "--replace")["templates"], READY)

    def test_defaults_that_cannot_be_read(self):
        """預設檔不是 UTF-8：用得到的時候說出是哪一個檔；.env 五個鍵都有填就用不到它，壞了也沒關係。"""
        self.defaults(ONLY_TEMPLATES.encode("cp950"))
        found = self.ok("list")["templates"]
        self.assertEqual((found["ready"], found["defaults"], len(found["problems"])), (False, [], 1))
        self.assertRegex(found["problems"][0], r"default-templates\.env 不是 UTF-8")
        self.assertEqual(self.ok("add", JIA)["site"]["problems"], [])  # 讀不到的原因只列在 templates
        self.write(".env", ONLY_TEMPLATES)
        self.assertEqual(self.ok("list")["templates"], READY)

    def test_the_defaults_are_never_a_site(self):
        """預設檔裡就算寫了站點的鍵，它也不是一站；站點少寫的鍵不會拿它的來補。"""
        self.defaults(GOOD_ENV)
        self.assertEqual(self.ok("list")["sites"], [])
        self.write(".env.乙站", "SITE_LABEL=乙站\nSITE_FRONT_HOST=dev-b.example.com\nTEST_ACCOUNTS=none\n")
        site, = self.ok("list")["sites"]
        self.assertEqual((site["admin_host"], self.options(site["problems"])), (None, ["SITE_ADMIN_HOST"]))

    # ---- add

    def test_an_address_becomes_a_host(self):
        for given in ("https://dev-a.example.com/login?next=//x#top", "HTTPS://DEV-A.example.com:8443", "dev-a.example.com:8443/lobby", "dev-a.example.com/a//b", " dev-a.example.com ",
                      "https://" + "member01:hunter2@dev-a.example.com/"):
            with self.subTest(given):
                self.assertEqual(self.ok("add", JIA, "--replace", front=given)["site"]["front_host"], "dev-a.example.com")
                self.assertEqual(self.files()[".env.甲站"], "SITE_LABEL=甲站\nSITE_FRONT_HOST=dev-a.example.com\nSITE_ADMIN_HOST=dev-a-admin.example.com\nTEST_ACCOUNTS=member01,agent01\n")

    def test_what_is_given_is_checked_by_the_rules_of_the_settings(self):
        for option, wrong in (("front", "https://www.example.com/dev"), ("front", "https://"), ("admin", "none"), ("admin", "*.dev.example.com"), ("accounts", "member 01"), ("accounts", ""),
                              ("accounts", "None"), ("label", "none"), ("label", ""), ("label", "甲/站"), ("label", "甲站."), ("label", ".."), ("label", "example"), ("label", "EXAMPLE")):
            with self.subTest(option, wrong=wrong):
                self.assertEqual(self.options(self.refused("add", JIA, **{option: wrong})), ["--" + option])
        self.assertEqual(self.options(self.refused("add", JIA, front="x", admin="y", accounts="甲", label="a:b")), ["--label", "--front", "--admin", "--accounts"])

    def test_a_line_break_does_not_add_a_line(self):
        self.ok("templates", TEMPLATES, cases_name="樣板商\nSITE_LABEL=x")
        self.assertEqual(len(self.files()[".env"].splitlines()), 5)
        self.ok("add", JIA, accounts="member01,\nagent01")
        self.assertEqual(self.files()[".env.甲站"].splitlines()[3:], ["TEST_ACCOUNTS=member01,agent01"])

    def test_the_same_site_again(self):
        """內容相同就照樣成功；不同的要加 --replace，不會悄悄換掉。"""
        self.ok("add", JIA)
        before = os.stat(self.at(".env.甲站")).st_mtime_ns
        self.ok("add", JIA, front="https://dev-a.example.com/", accounts="member01, agent01")
        self.assertEqual(os.stat(self.at(".env.甲站")).st_mtime_ns, before)
        problem, = self.refused("add", JIA, front="dev-c.example.com", accounts="none")
        self.assertRegex(problem, "「甲站」.*--front、--accounts.*--replace")
        self.assertEqual(self.ok("add", JIA, "--replace", front="dev-c.example.com", accounts="none")["site"]["front_host"], "dev-c.example.com")
        self.assertEqual(self.files(), {".env.甲站": "SITE_LABEL=甲站\nSITE_FRONT_HOST=dev-c.example.com\nSITE_ADMIN_HOST=dev-a-admin.example.com\nTEST_ACCOUNTS=none\n"})

    def test_a_site_that_is_in_another_file_is_changed_there(self):
        """「示範站」原本跟公版寫在一起：改那個檔案，不另外寫一份，公版與其他的行都留著。"""
        self.write(".env", "# 說明\n" + GOOD_ENV + "OTHER_PRIVATE=1\n")
        shown = self.ok("add", {"--label": "示範站", "--front": "dev-new.example.com", "--admin": "dev-demo-admin.example.com", "--accounts": "none"}, "--replace")["site"]
        self.assertEqual((os.path.basename(shown["env"]), shown["accounts"], shown["problems"]), (".env", None, []))
        self.assertEqual(self.files(), {".env": "# 說明\n" + GOOD_ENV.replace("dev-demo.example.com", "dev-new.example.com").replace("member01,agent01", "none") + "OTHER_PRIVATE=1\n"})

    def test_a_host_of_another_site(self):
        self.ok("add", JIA)
        for name, changed in (("front", dict(front="dev-a.example.com")), ("admin", dict(admin="dev-a-admin.example.com")), ("front_is_the_others_admin", dict(front="dev-a-admin.example.com"))):
            with self.subTest(name):
                problem, = self.refused("add", YI, "--replace", **changed)
                self.assertRegex(problem, "「甲站」.*主機名相同")
        self.ok("add", YI)

    def test_a_site_whose_name_was_wrong(self):
        """兩個主機名都相同就是同一站：不會多出一站，確定是改名稱才加 --replace。"""
        self.ok("add", JIA)
        problem, = self.refused("add", JIA, label="甲一站")
        self.assertRegex(problem, "「甲站」.*--label.*--replace")
        self.assertEqual(self.ok("add", JIA, "--replace", label="甲一站")["site"]["label"], "甲一站")
        self.assertEqual([site["label"] for site in self.ok("list")["sites"]], ["甲一站"])

    def test_a_file_name_that_belongs_to_another_site(self):
        """.env.乙站 裡寫的是甲站：不能因為檔名相同就換掉。"""
        self.write(".env.乙站", "SITE_LABEL=甲站\nSITE_FRONT_HOST=dev-a.example.com\nSITE_ADMIN_HOST=dev-a-admin.example.com\nTEST_ACCOUNTS=none\n")
        problem, = self.refused("add", YI, "--replace")
        self.assertRegex(problem, r"\.env\.乙站.*「甲站」")
        os.rename(self.at(".env.乙站"), self.at(".env.QX"))
        self.ok("add", YI)
        self.refused("add", {**YI, "--front": "dev-c.example.com", "--admin": "dev-c-admin.example.com"}, "--replace", label="qx")  # Windows 上是同一個檔案

    def test_names_that_differ_only_in_case_are_the_same_site(self):
        self.ok("add", JIA, label="QX")
        self.refused("add", YI, label="qx")
        self.ok("add", YI, "--replace", label="qx")
        self.assertEqual([site["label"] for site in self.ok("list")["sites"]], ["qx"])

    def test_a_site_file_that_was_not_finished(self):
        """空白的不算填過，直接寫進去；填錯的要加 --replace 才換掉；讀不出來的不動。"""
        for text in ("SITE_LABEL=甲站\nSITE_FRONT_HOST=\n", "SITE_LABEL=\n"):
            self.write(".env.甲站", text)
            self.assertEqual(self.ok("add", JIA)["site"]["problems"], [])
        self.write(".env.甲站", "SITE_LABEL=甲站\nSITE_FRONT_HOST=dev-a\nSITE_FRONT_HOST=dev-a.example.com\n")
        self.assertIn("--front", self.refused("add", JIA)[0])
        self.assertEqual(self.ok("add", JIA, "--replace")["site"]["problems"], [])
        write_bytes(self.at(".env.甲站"), "SITE_LABEL=甲站\n".encode("cp950"))
        with self.assertRaises(UnicodeDecodeError):
            self.files()
        code, j = self.go("add", JIA, "--replace")
        self.assertEqual((code, "UTF-8" in j["problems"][0], read_bytes(self.at(".env.甲站"))), (2, True, "SITE_LABEL=甲站\n".encode("cp950")))

    # ---- templates

    def test_templates_keep_the_other_lines(self):
        """Windows 記事本存的檔（BOM、CRLF）、沒有換行結尾的，一樣可以。"""
        rest = without("TEMPLATE_").rstrip("\n")
        self.write(".env", "\ufeff# 說明\r\n" + rest.replace("\n", "\r\n") + "\r\nTEMPLATE_BOOK=\r\nTEMPLATE_BOOK=\r\nOTHER=1")
        self.ok("templates", TEMPLATES)
        lines = self.files()[".env"].splitlines()
        self.assertEqual(lines, ["# 說明", *rest.split("\n"), f"TEMPLATE_BOOK={TEMPLATES['--book']}", "OTHER=1", f"TEMPLATE_CASES={TEMPLATES['--cases']}", "TEMPLATE_CASES_TYPES=電子,小遊戲",
                                 "TEMPLATE_CASES_NAME=樣板商", f"TEMPLATE_BUGLIST={TEMPLATES['--buglist']}"])

    def test_templates_that_are_already_there(self):
        self.write(".env", GOOD_ENV)
        self.ok("templates", TEMPLATES)
        self.assertEqual(self.files()[".env"], GOOD_ENV)  # 連結的寫法不同、指到的地方相同：不用換
        new = {**TEMPLATES, "--book": LINK + "BOOKTMPL0002/edit", "--buglist": "none"}
        problem, = self.refused("templates", new)
        self.assertRegex(problem, "--book、--buglist.*--replace")
        self.assertEqual(self.ok("templates", new, "--replace")["templates"], READY)
        self.assertEqual(config.load(self.at(".env"))[0]["template_book"], {"id": "BOOKTMPL0002"})
        self.assertEqual(without("TEMPLATE_", self.files()[".env"]), without("TEMPLATE_"))

    def test_templates_are_checked_by_the_rules_of_the_settings(self):
        for option, wrong in (("book", "none"), ("book", "https://example.com/"), ("cases", LINK + "BOOKCASE0001/edit"), ("cases_types", "電子,賽馬"), ("cases_types", "none"),
                              ("cases_name", ""), ("buglist", "x")):
            with self.subTest(option, wrong=wrong):
                self.assertEqual(self.options(self.refused("templates", TEMPLATES, **{option: wrong})), ["--" + option.replace("_", "-")])
        self.assertEqual(self.options(self.refused("templates", TEMPLATES, book="x", buglist="y")), ["--book", "--buglist"])
        self.ok("templates", TEMPLATES, cases="none", cases_types="none", cases_name="none", buglist="none")

    def test_every_question_has_to_be_asked(self):
        for action, given in (("add", JIA), ("templates", TEMPLATES)):
            for option in given:
                with self.subTest(option):
                    self.assertIn(option, self.refused(action, {key: value for key, value in given.items() if key != option})[0])

    # ---- 寫檔

    def test_two_programs_do_not_write_at_the_same_time(self):
        """鎖在共用資料夾，不在 repo 根目錄留檔案。"""
        real = common.locked
        with common.locked_home(), mock.patch.object(common, "locked", lambda folder: real(folder, 0)):
            self.assertIn("另一支程式正在寫", self.refused("add", JIA)[0])
            self.assertIn("另一支程式正在寫", self.refused("templates", TEMPLATES)[0])
            self.ok("list")
        self.ok("add", JIA)
        self.assertEqual(sorted(self.files()), [".env.甲站"])

    def test_a_file_that_cannot_be_written(self):
        self.ok("add", JIA)
        with mock.patch("os.replace", side_effect=PermissionError(13, "正在使用中", self.at(".env.甲站"))):
            self.assertRegex(self.refused("add", JIA, "--replace", accounts="none")[0], "寫不進 .*正在使用中")

    def test_settings_files_are_never_committed(self):
        """.gitignore 擋得到每一種檔名，中文的也是；範本不擋。"""
        shutil.copy(os.path.join(ROOT, ".gitignore"), self.folder)
        subprocess.run(["git", "init", "-q", self.folder], check=True)
        for site in (JIA, {**YI, "--label": "乙站 (2)"}, {"--label": "Zed9", "--front": "dev-z.example.com", "--admin": "dev-z-admin.example.com", "--accounts": "none"}):
            self.ok("add", site)
        self.ok("templates", TEMPLATES)
        self.write(".env.example", "")
        listed = subprocess.run(["git", "-C", self.folder, "-c", "core.quotepath=off", "status", "--porcelain", "-uall"], capture_output=True, encoding="utf-8").stdout
        self.assertEqual(sorted(line[3:] for line in listed.splitlines()), [".env.example", ".gitignore"])


class Accounts(unittest.TestCase):
    """accounts：測試中才知道的帳號（例如 AI 新建的第二個會員）加進這一站與這次測試，AI 才能自己改它的設定。上層代理不用加。"""

    ENV = GOOD_ENV.replace("TEST_ACCOUNTS=member01,agent01", "TEST_ACCOUNTS=member01") + "OTHER_PRIVATE=hunter2\n"

    def setUp(self):
        self.begin(self.ENV)

    def begin(self, env_text):
        self.session, self.home = std_session(self, env_text=env_text)
        self.env = load(self.session, "session.json")["env_path"]

    def files(self):
        return read_text(self.env), read_text(os.path.join(self.session, "config.json"))

    def go(self, add, session=None):
        r = call("sites.py", "accounts", "--session", session or self.session, "--add", add, home=self.home)
        return r.returncode, last_json(r)

    def codes(self):
        """現在的狀態跟記下開始時的差別。"""
        import plan_approve

        with env_home(self.home):
            return plan_approve.approved(self.session)

    def test_an_upper_agent_is_added_and_the_rest_stays(self):
        env, before = self.files()[0], load(self.session, "config.json")
        self.assertEqual(self.go("agent01, member01"), (0, {"ok": True, "accounts": ["member01", "agent01"]}))
        now = load(self.session, "config.json")
        self.assertEqual({key for key in now if now[key] != before[key]}, {"test_accounts", "sha256"})
        self.assertEqual((now["test_accounts"], now["sha256"]), (["member01", "agent01"], config.content_hash(now)))
        self.assertEqual(self.files()[0], env.replace("TEST_ACCOUNTS=member01\n", "TEST_ACCOUNTS=member01,agent01\n"))
        written = self.files()
        self.assertEqual((self.go("agent01"), self.files()), ((0, {"ok": True, "accounts": ["member01", "agent01"]}), written))  # 已經有的：什麼都不改

    def test_the_plan_may_change_a_new_account_only_after_it_is_added(self):
        """沒有加以前，計畫改這個會員（例如新建的第二個會員）會被擋下；加了以後，記下的開始不再算數，要重新記一次。"""
        mk_plan(self.session)
        approve(self, self.session, self.home)
        self.assertEqual(self.codes(), [])
        mk_plan(self.session, settings=[setting(setting="bet_ban", level="member", target="member02", timing="prepare", items=[], page="會員管理", to="禁止下注改成關，測完改回開")])
        check = lambda: call("plan_validate.py", "--session", self.session, home=self.home)
        self.assertNotEqual(check().returncode, 0)
        self.assertEqual(self.go("member02")[0], 0)
        self.assertEqual(check().returncode, 0, check().stderr)
        self.assertIn("config_changed", self.codes())
        approve(self, self.session, self.home, replace=True)
        self.assertEqual(self.codes(), [])

    def test_what_is_refused_changes_nothing(self):
        before = self.files()
        for add in ("none", "", "agent 01", "agent01,,agent02", "agent01/hunter2"):
            with self.subTest(add):
                code, j = self.go(add)
                self.assertEqual((code, j["ok"], self.files()), (2, False, before))
                self.assertTrue(j["problems"][0].startswith("--add"), j)
                self.assertNotIn("hunter2", str(j))

    def test_a_site_where_nothing_may_be_changed_stays_that_way(self):
        """測試人員說沒有測試帳號（none）：這次不改任何設定，不能用這個動作繞過。"""
        self.begin(self.ENV.replace("TEST_ACCOUNTS=member01", "TEST_ACCOUNTS=none"))
        before = self.files()
        code, j = self.go("agent01")
        self.assertEqual((code, j["ok"], self.files()), (2, False, before))
        self.assertIn("none", j["problems"][0])

    def by_env(self, env, add="agent01", *more):
        r = call("sites.py", "accounts", "--env", env, "--add", add, *more, home=self.home)
        return r.returncode, last_json(r)

    def test_a_retest_has_no_session_so_only_the_settings_file_changes(self):
        """複驗沒有測試階段資料夾：--env 給那一站的設定檔（sites.py list 列的 env），只寫那一個檔案。"""
        env, own = self.files()
        self.assertEqual(self.by_env(self.env), (0, {"ok": True, "accounts": ["member01", "agent01"]}))
        self.assertEqual(self.files(), (env.replace("TEST_ACCOUNTS=member01\n", "TEST_ACCOUNTS=member01,agent01\n"), own))

    def test_an_env_that_may_not_be_changed_is_refused(self):
        """不是設定檔的檔案、不存在的檔案、測試帳號是 none 的站，都不寫；--session 與 --env 只能給一個。"""
        other = os.path.join(os.path.dirname(self.env), "notes.txt")
        write_text(other, read_text(self.env))
        for env in (other, self.env + "x"):
            with self.subTest(os.path.basename(env)):
                code, j = self.by_env(env)
                self.assertEqual((code, j["ok"], read_text(other)), (2, False, self.files()[0]))
                self.assertTrue(j["problems"][0].startswith("--env"), j)
        before = self.files()
        self.assertEqual((self.by_env(self.env, "agent01", "--session", self.session)[0], self.files()), (2, before))
        self.assertEqual(call("sites.py", "accounts", "--add", "agent01", home=self.home).returncode, 2)
        self.begin(self.ENV.replace("TEST_ACCOUNTS=member01", "TEST_ACCOUNTS=none"))
        before = self.files()
        code, j = self.by_env(self.env)
        self.assertEqual((code, self.files()), (2, before))
        self.assertIn("none", j["problems"][0])

    def test_a_folder_or_settings_file_that_is_not_there(self):
        code, j = self.go("agent01", temp_dir(self))
        self.assertEqual((code, j["ok"]), (2, False))
        self.assertTrue(j["problems"][0].startswith("--session"), j)
        written = self.files()[1]
        os.remove(self.env)
        code, j = self.go("agent01")
        self.assertEqual((code, j["ok"], read_text(os.path.join(self.session, "config.json")), os.path.exists(self.env)), (2, False, written, False))


if __name__ == "__main__":
    unittest.main()
