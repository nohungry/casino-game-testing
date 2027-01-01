# -*- coding: utf-8 -*-
"""scripts/checklist 的 config.py、session_init.py、host_check.py、common.py 測試。

資料全部是編造的。每條檢查都有必須擋下與應該通過的樣本：
- 設定檔：RED 是必須擋下的寫法，並確認每一種都是因為指到的那個鍵被擋下，不是碰巧被別條規則擋下。
- 公版放在 .env、每一站一個 .env.<站點>：沒有寫的公版用 .env 的，沒有寫的站點資料一定擋下。
- 公版的預設檔（DefaultTemplates）：.env 沒填的公版用預設檔的；預設檔的值用同一套檢查，填錯時說出是預設檔的值。
  預設檔都是假的，放在設定檔的暫存資料夾裡；repo 裡真的那一份只檢查五個鍵有沒有填對。
- 測試階段資料夾：輸入不對時什麼都不建立；同一分鐘開兩次不互相覆蓋；一次好幾站時，要嘛全部建立，要嘛一個都沒有。
- 主機名核對、共用工具（逐行紀錄檔寫到一半當機、寫檔失敗、共用資料夾位置）。
"""
import os, sys
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from checklist_samples import *  # noqa: E402,F403


class Config(unittest.TestCase):
    def cfg(self, text, name=".env"):
        r = run("config.py", "--env", write_env(self, text, name))
        return r, last_json(r)

    def refused_keys(self, text):
        """這份設定檔必須被擋下；回傳各條問題指到的鍵。"""
        import config
        got, problems = config.load(write_env(self, text))
        self.assertIs(got, None)
        return [p.split("：")[0] for p in problems]

    def with_value(self, key, value):
        """GOOD_ENV 換掉一個鍵的值。"""
        return re.sub(f"(?m)^{key}=.*$", f"{key}={value}", GOOD_ENV)

    def test_good_env_prints_effective_values_only(self):
        r, j = self.cfg(GOOD_ENV + "OTHER_PRIVATE=hunter2\nhunter2 without a key\n")
        self.assertEqual(r.returncode, 0, r.stderr)
        self.assertEqual(j["site"], {"label": "示範站", "front_host": "dev-demo.example.com", "admin_host": "dev-demo-admin.example.com"})
        self.assertEqual(j["template_book"], {"id": "BOOKTMPL0001"})
        self.assertEqual(j["template_cases"], {"book_id": "BOOKCASE0001", "gid": "42", "types": ["電子", "小遊戲"], "name": "樣板商"})
        self.assertEqual(j["template_buglist"], {"book_id": "BOOKBUGS0001", "gid": "7"})
        self.assertIs(j["bug_image_folder"], None)
        self.assertEqual(j["test_accounts"], ["member01", "agent01"])
        self.assertNotIn("hunter2", r.stdout + r.stderr)
        self.assertEqual(j["env_file"], ".env")

    def test_bom_and_crlf(self):
        self.assertEqual(self.cfg(GOOD_ENV)[1]["sha256"], self.cfg("\ufeff" + GOOD_ENV.replace("\n", "\r\n"))[1]["sha256"])

    def test_host_case_is_normalised(self):
        self.assertEqual(self.cfg(GOOD_ENV.replace("dev-demo.example.com", "DEV-Demo.Example.com"))[1]["site"]["front_host"], "dev-demo.example.com")

    def test_the_folder_for_images_is_not_a_setting_any_more(self):
        """每次測試另外給；舊的設定檔裡還有這一行時不理它，也不影響雜湊。"""
        import config
        old = write_env(self, GOOD_ENV + "BUG_IMAGE_FOLDER=https://drive.google.com/drive/folders/FOLDER0009\n")
        self.assertEqual(config.load(old), config.load(write_env(self, GOOD_ENV)))
        given = config.load(old, {"id": "FOLDER0001"})[0]
        self.assertEqual((config.load(old)[0]["bug_image_folder"], given["bug_image_folder"]), (None, {"id": "FOLDER0001"}))
        self.assertNotEqual(given["sha256"], config.load(old)[0]["sha256"])

    RED = [  # (name, old, new, text the problem must contain)
        ("blank", "TEMPLATE_CASES_NAME=樣板商", "TEMPLATE_CASES_NAME=", "TEMPLATE_CASES_NAME"),
        ("missing", "TEMPLATE_CASES_NAME=樣板商\n", "", "TEMPLATE_CASES_NAME"),
        ("no_marker", "dev-demo.example.com", "demo.example.com", "SITE_FRONT_HOST"),
        ("substring_only_latest", "dev-demo.example.com", "latest.example.com", "SITE_FRONT_HOST"),
        ("substring_only_backstage", "dev-demo-admin.example.com", "backstage-admin.example.com", "SITE_ADMIN_HOST"),
        ("marker_only_as_domain_ending", "dev-demo.example.com", "demo.example.test", "SITE_FRONT_HOST"),
        ("marker_only_inside_an_encoded_name", "dev-demo.example.com", "xn--test-uz9hq79h.example.com", "SITE_FRONT_HOST"),
        ("port", "dev-demo.example.com", "dev-demo.example.com:8443", "SITE_FRONT_HOST"),
        ("scheme", "dev-demo.example.com", "https://dev-demo.example.com", "SITE_FRONT_HOST"),
        ("wildcard", "dev-demo.example.com", "*.dev.example.com", "SITE_FRONT_HOST"),
        ("cases_without_gid", "/edit#gid=42", "/edit", "TEMPLATE_CASES"),
        ("buglist_without_gid", "/edit?gid=7", "/edit", "TEMPLATE_BUGLIST"),
        ("unknown_type", "電子,小遊戲", "電子,賽馬", "TEMPLATE_CASES_TYPES"),
        ("types_none_while_cases_set", "TEMPLATE_CASES_TYPES=電子,小遊戲", "TEMPLATE_CASES_TYPES=none", "TEMPLATE_CASES_TYPES"),
        ("template_book_none", "TEMPLATE_BOOK=https://docs.google.com/spreadsheets/d/BOOKTMPL0001/edit?gid=1#gid=1", "TEMPLATE_BOOK=none",
         "TEMPLATE_BOOK"),
        ("published_link", "BOOKTMPL0001/edit?gid=1#gid=1", "e/2PACX-abc/pubhtml?gid=1", "TEMPLATE_BOOK"),
        ("account_with_a_space", "member01,agent01", "member 01,agent01", "TEST_ACCOUNTS"),
        ("site_that_cannot_be_a_file_name", "示範站", "示範/站", "SITE_LABEL"),
        ("site_that_ends_with_a_dot", "示範站", "示範站.", "SITE_LABEL"),
        ("site_with_an_invisible_character", "示範站", "示範\u200b站", "SITE_LABEL"),
    ]

    def test_red_samples(self):
        for name, old, new, needle in self.RED:
            with self.subTest(name):
                self.assertIn(old, GOOD_ENV)
                r, j = self.cfg(GOOD_ENV.replace(old, new))
                self.assertEqual(r.returncode, 2)
                self.assertTrue(any(needle in p for p in j["problems"]))
                self.assertIn("錯誤：", r.stderr)

    def test_all_problems_reported_together(self):
        self.assertEqual(len(self.cfg(GOOD_ENV.replace("TEMPLATE_CASES_NAME=樣板商", "TEMPLATE_CASES_NAME=").replace("示範站", ""))[1]["problems"]), 2)

    def test_no_case_template_at_all(self):
        env = (GOOD_ENV.replace("TEMPLATE_CASES=https://docs.google.com/spreadsheets/d/BOOKCASE0001/edit#gid=42", "TEMPLATE_CASES=none")
               .replace("電子,小遊戲", "none").replace("樣板商", "none"))
        self.assertIs(self.cfg(env)[1]["template_cases"], None)
        r, j = self.cfg(env.replace("TEMPLATE_CASES_NAME=none", "TEMPLATE_CASES_NAME=樣板商"))
        self.assertEqual(r.returncode, 2)
        self.assertIn("TEMPLATE_CASES_NAME", " ".join(j["problems"]))

    def test_case_template_that_names_no_provider(self):
        self.assertIs(self.cfg(GOOD_ENV.replace("TEMPLATE_CASES_NAME=樣板商", "TEMPLATE_CASES_NAME=none"))[1]["template_cases"]["name"], None)

    def test_file_names(self):
        for name, rc in ((".env", 0), (".env.demo", 0), (".env.example", 2), (".env.Example", 2), ("site.env", 2)):
            with self.subTest(name):
                self.assertEqual(self.cfg(GOOD_ENV, name)[0].returncode, rc)

    def test_no_marker_message_points_to_existing_command(self):
        self.assertIn("/test-game-brand run", " ".join(self.cfg(GOOD_ENV.replace("dev-demo.example.com", "demo.example.com"))[1]["problems"]))

    def test_each_red_sample_is_refused_for_its_own_key_only(self):
        for name, old, new, key in self.RED:
            with self.subTest(name):
                self.assertEqual(self.refused_keys(GOOD_ENV.replace(old, new)), [key])

    def test_none_where_a_value_is_needed(self):
        for key in ("SITE_LABEL", "SITE_FRONT_HOST", "SITE_ADMIN_HOST", "TEMPLATE_BOOK"):
            with self.subTest(key):
                self.assertEqual(self.refused_keys(self.with_value(key, "none")), [key])

    def test_none_in_another_spelling_or_inside_a_list(self):
        for key, value in (("TEST_ACCOUNTS", "None"), ("TEST_ACCOUNTS", "none,member01"), ("TEMPLATE_CASES_NAME", "NONE")):
            with self.subTest(key, value=value):
                self.assertEqual(self.refused_keys(self.with_value(key, value)), [key])

    def test_blank_types_do_not_suggest_none_when_cases_are_set(self):
        for env, suggested in ((GOOD_ENV, False), (self.with_value("TEMPLATE_CASES", "none"), True)):
            with self.subTest(suggested):
                text = re.sub("(?m)^TEMPLATE_CASES_TYPES=.*$", "TEMPLATE_CASES_TYPES=", env)
                problem = next(p for p in self.cfg(text)[1]["problems"] if p.startswith("TEMPLATE_CASES_TYPES"))
                self.assertEqual("沒有就填 none" in problem, suggested)

    def test_types_given_without_a_case_template(self):
        env = self.with_value("TEMPLATE_CASES", "none").replace("樣板商", "none")
        self.assertEqual(self.refused_keys(env), ["TEMPLATE_CASES_TYPES"])

    def test_every_marker_is_accepted(self):
        import config
        for host in ("stage.example.com", "stg2.example.com", "demo-test.example.com", "uat-1.example.com", "a.qa.example.com",
                     "dev10-b.example.com", "stage.xn--fiq228c.example.com"):
            with self.subTest(host):
                self.assertEqual(config.load(write_env(self, self.with_value("SITE_FRONT_HOST", host)))[1], [])

    def test_refused_host_points_to_the_other_command(self):
        for name, host in (("no_marker", "demo.example.com"), ("marker_is_only_the_beginning", "devices.example.com"), ("none", "none"),
                           ("not_a_host_name", "dev-demo.example.com:8443")):
            with self.subTest(name):
                problem, = self.cfg(self.with_value("SITE_FRONT_HOST", host))[1]["problems"]
                self.assertTrue(problem.endswith("模擬正式環境請用 /test-game-brand run"), problem)

    def test_sheet_links(self):
        import config
        book = "https://docs.google.com/spreadsheets/d/BOOKPROV0001"
        for text, need_gid, want in (
            (book + "/edit", False, ("BOOKPROV0001", None)),
            (book + "/edit?usp=sharing&gid=7", True, ("BOOKPROV0001", "7")),
            (book + "/edit?gid=1#gid=42", True, ("BOOKPROV0001", "42")),
            (book + "/edit", True, None),
            (book + "/edit#gid=42x", True, None),
            (book + "/edit#gid=42 註解", False, None),
            ("https://docs.google.com/spreadsheets/u/1/d/BOOKPROV0001/edit#gid=7", True, ("BOOKPROV0001", "7")),
            ("https://docs.google.com/spreadsheets/d/e/2PACX-abc/pubhtml?gid=1", False, None),
            ("https://docs.google.com/document/d/BOOKPROV0001/edit", False, None),
            ("https://docs.google.com.example.com/spreadsheets/d/BOOKPROV0001/edit", False, None),
        ):
            with self.subTest(text, need_gid=need_gid):
                got = config.sheet_link(text, need_gid)
                self.assertEqual(got and (got["book_id"], got["gid"]), want)

    def test_all_types_and_a_space_after_the_comma(self):
        import config
        c = config.load(write_env(self, self.with_value("TEMPLATE_CASES_TYPES", "電子, 真人,小遊戲,捕魚,體育,彩票")))[0]
        self.assertEqual(c["template_cases"]["types"], ["電子", "真人", "小遊戲", "捕魚", "體育", "彩票"])

    def test_commented_out_keys_are_ignored(self):
        import config
        text = "# SITE_LABEL=另一站\n  #SITE_LABEL=另一站\n\n" + GOOD_ENV
        self.assertEqual(config.load(write_env(self, text)), config.load(write_env(self, GOOD_ENV)))

    def test_key_given_twice(self):
        self.assertEqual(self.refused_keys(GOOD_ENV + "SITE_FRONT_HOST=dev-other.example.com\n"), ["SITE_FRONT_HOST"])

    def test_untouched_example_is_refused_for_every_key(self):
        import config
        with open(os.path.join(ROOT, ".env.example"), encoding="utf-8") as f:
            self.assertEqual(self.refused_keys(f.read()), list(config.REQUIRED_KEYS))

    def test_file_names_that_only_look_right(self):
        import config
        for name in (".envrc", ".env."):
            with self.subTest(name):
                self.assertIn("檔名", config.load(os.path.join(temp_dir(self), name))[1][0])

    def test_file_missing_or_not_utf8(self):
        path = write_env(self, "")
        with open(path, "wb") as f:
            f.write(GOOD_ENV.encode("cp950"))
        for name, env, needle in (("missing", path + ".missing", "sites.py"), ("not_utf8", path, "UTF-8")):
            with self.subTest(name):
                r = run("config.py", "--env", env)
                self.assertEqual(r.returncode, 2)
                self.assertIn(needle, last_json(r)["problems"][0])

    def test_refused_value_is_not_printed(self):
        r, j = self.cfg(self.with_value("TEST_ACCOUNTS", "member01/hunter2"))
        self.assertEqual(r.returncode, 2)
        self.assertNotIn("hunter2", r.stdout + r.stderr)

    def test_out_file_holds_the_printed_settings(self):
        out = os.path.join(temp_dir(self), "effective.json")
        self.assertEqual(run("config.py", "--env", write_env(self, self.with_value("SITE_LABEL", "")), "--out", out).returncode, 2)
        self.assertFalse(os.path.exists(out))
        r = run("config.py", "--env", write_env(self, GOOD_ENV), "--out", out)
        self.assertEqual(load(out), last_json(r))

    def test_out_must_not_replace_a_settings_file(self):
        env = write_env(self, GOOD_ENV)
        for name in (".env", ".ENV", ".env.other"):
            with self.subTest(name):
                out = os.path.join(os.path.dirname(env), name)
                r = run("config.py", "--env", env, "--out", out)
                self.assertEqual((r.returncode, "--out" in last_json(r)["problems"][0]), (2, True))
        self.assertEqual((read_text(env), os.listdir(os.path.dirname(env))), (GOOD_ENV, [".env"]))

    def test_hash_covers_the_settings_and_not_itself(self):
        import config
        c = config.load(write_env(self, GOOD_ENV))[0]
        self.assertEqual(config.content_hash({k: v for k, v in c.items() if k not in ("ok", "sha256")}), c["sha256"])
        self.assertNotEqual(config.load(write_env(self, GOOD_ENV.replace("示範站", "另一站")))[0]["sha256"], c["sha256"])


SITE_LINES, TEMPLATE_LINES = ("".join(line for line in GOOD_ENV.splitlines(True) if line.startswith("TEMPLATE_") == shared) for shared in (False, True))


def site_env(label="示範站", front="dev-demo.example.com", admin="dev-demo-admin.example.com"):
    """只有站點四個鍵的設定檔。"""
    return SITE_LINES.replace("示範站", label).replace("dev-demo.example.com", front).replace("dev-demo-admin.example.com", admin)


JIA = site_env("甲站", "dev-a.example.com", "dev-a-admin.example.com")
YI = site_env("乙站", "dev-b.example.com", "dev-b-admin.example.com")


class SharedTemplates(unittest.TestCase):
    """公版放在 .env，每一站一個 .env.<站點>。"""

    def load(self, shared, own, name=".env.乙站"):
        """同一個資料夾裡有 .env（shared；None 是沒有）與這一站的設定檔（own），讀這一站的。"""
        import config
        path = write_env(self, own, name)
        if shared is not None:
            write_text(os.path.join(os.path.dirname(path), ".env"), shared)
        return config.load(path)

    def refused_keys(self, shared, own):
        got, problems = self.load(shared, own)
        self.assertIsNone(got)
        return [problem.split("：")[0] for problem in problems]

    def test_a_site_uses_the_templates_in_env(self):
        import config
        got, problems = self.load(TEMPLATE_LINES, SITE_LINES)
        self.assertEqual(problems, [])
        self.assertEqual({**got, "env_file": ".env", "sha256": None}, {**config.load(write_env(self, GOOD_ENV))[0], "sha256": None})
        self.assertEqual(got["env_file"], ".env.乙站")

    def test_a_template_written_in_the_site_file_is_the_one_used(self):
        own = SITE_LINES + "TEMPLATE_BUGLIST=https://docs.google.com/spreadsheets/d/BOOKBUGS0002/edit?gid=8\n"
        got, _ = self.load(TEMPLATE_LINES, own)
        self.assertEqual((got["template_buglist"], got["template_book"]), ({"book_id": "BOOKBUGS0002", "gid": "8"}, {"id": "BOOKTMPL0001"}))
        self.assertEqual(self.refused_keys(TEMPLATE_LINES, SITE_LINES + "TEMPLATE_BOOK=\n"), ["TEMPLATE_BOOK"])  # 有寫、空白：不拿 .env 的來補

    def test_what_belongs_to_a_site_is_never_taken_from_env(self):
        """少寫了後台主機名，不能用到別站的。"""
        for key in ("SITE_LABEL", "SITE_FRONT_HOST", "SITE_ADMIN_HOST", "TEST_ACCOUNTS"):
            with self.subTest(key):
                self.assertEqual(self.refused_keys(GOOD_ENV, re.sub(f"(?m)^{key}=.*\n", "", YI)), [key])

    def test_a_template_that_neither_file_has(self):
        self.assertEqual(self.refused_keys(re.sub("(?m)^TEMPLATE_BOOK=.*\n", "", TEMPLATE_LINES), SITE_LINES), ["TEMPLATE_BOOK"])
        self.assertEqual(self.refused_keys(None, SITE_LINES), [line.split("=")[0] for line in TEMPLATE_LINES.splitlines()])
        self.assertEqual(self.load(None, GOOD_ENV)[1], [])  # 自己都有寫，不需要 .env

    def test_env_that_cannot_be_read_is_named(self):
        import config
        for own, says in ((SITE_LINES, True), (GOOD_ENV, False)):  # 自己都有寫時用不到 .env，它壞了也沒關係
            with self.subTest(says):
                path = write_env(self, own, ".env.乙站")
                write_bytes(os.path.join(os.path.dirname(path), ".env"), TEMPLATE_LINES.encode("cp950"))
                problems = config.load(path)[1]
                self.assertEqual([problem.split(" 不是 UTF-8")[0].endswith(".env") for problem in problems], [True] if says else [])


class DefaultTemplates(unittest.TestCase):
    """公版的預設值放在跟著工具進版的預設檔，新電腦沒有 .env 也不用問。

    這裡的預設檔都是假的，放在設定檔的暫存資料夾裡：預設檔的位置從設定檔的資料夾算起，所以 repo 裡真的那一份用不到。
    """

    def folder(self, defaults=None, shared=None, own=SITE_LINES, name=".env.乙站"):
        """一個資料夾：這一站的設定檔（own）、.env（shared）、預設檔（defaults）；None 是沒有那個檔。回傳這一站設定檔的位置。"""
        import config
        path = write_env(self, own, name)
        if shared is not None:
            write_text(os.path.join(os.path.dirname(path), ".env"), shared)
        if defaults is not None:
            target = os.path.join(os.path.dirname(path), *config.DEFAULTS.split("/"))
            os.makedirs(os.path.dirname(target))
            write_bytes(target, defaults if isinstance(defaults, bytes) else defaults.encode("utf-8"))
        return path

    def load(self, *args, **kw):
        import config
        return config.load(self.folder(*args, **kw))

    def refused(self, *args, **kw):
        """必須擋下；回傳（各條問題指到的鍵, 各條問題）。"""
        got, problems = self.load(*args, **kw)
        self.assertIsNone(got)
        return [problem.split("：")[0] for problem in problems], problems

    def test_the_defaults_are_beside_the_programs(self):
        """設定檔在 repo 根目錄，從那裡算起，預設檔就在程式的那個資料夾。"""
        import config
        self.assertEqual(os.path.normpath(os.path.join(ROOT, config.DEFAULTS)), os.path.join(CK, "default-templates.env"))
        self.assertIn(config.DEFAULTS, config.FROM_DEFAULTS)

    def test_the_real_defaults_fill_every_template(self):
        """repo 裡真的那一份：五個鍵都有填，而且過得了檢查，新電腦才不用問。只看有沒有問題，值不會印出來。"""
        import config
        if not os.path.exists(os.path.join(ROOT, config.DEFAULTS)):
            self.skipTest(f"{config.DEFAULTS} 還沒有建立")
        self.assertEqual(config.check(config.TEMPLATE_KEYS, config.defaults_in(ROOT))[1], [])

    def test_a_new_computer_needs_no_env(self):
        """只有站點的設定檔與預設檔：有效設定跟五個鍵都自己寫的一樣。"""
        import config
        path = self.folder(TEMPLATE_LINES)
        got, problems = config.load(path)
        self.assertEqual(problems, [])
        self.assertEqual({**got, "env_file": ".env", "sha256": None}, {**config.load(write_env(self, GOOD_ENV))[0], "sha256": None})
        r = run("config.py", "--env", path)
        self.assertEqual((r.returncode, last_json(r)), (0, got))
        self.assertEqual(self.refused(None)[0], list(config.TEMPLATE_KEYS))  # 沒有預設檔：跟以前一樣，缺的鍵就是沒有填

    def test_each_key_is_taken_from_the_first_file_that_fills_it(self):
        """站點的設定檔自己寫的 → .env 有填的 → 預設檔。none 也是有填；空白的不算，寫了兩行空白也一樣。"""
        book, bugs = (f"https://docs.google.com/spreadsheets/d/{name}/edit?gid=8" for name in ("BOOKTMPL0002", "BOOKBUGS0002"))
        shared = f"TEMPLATE_BOOK={book}\nTEMPLATE_BUGLIST=none\nTEMPLATE_CASES=\nTEMPLATE_CASES_NAME=\nTEMPLATE_CASES_NAME=\n"
        got, problems = self.load(TEMPLATE_LINES, shared)
        self.assertEqual(problems, [])
        self.assertEqual((got["template_book"], got["template_buglist"], got["template_cases"]),
                         ({"id": "BOOKTMPL0002"}, None, {"book_id": "BOOKCASE0001", "gid": "42", "types": ["電子", "小遊戲"], "name": "樣板商"}))
        got, _ = self.load(TEMPLATE_LINES, shared, SITE_LINES + f"TEMPLATE_BUGLIST={bugs}\n")
        self.assertEqual((got["template_book"], got["template_buglist"]), ({"id": "BOOKTMPL0002"}, {"book_id": "BOOKBUGS0002", "gid": "8"}))

    def test_a_blank_written_in_the_site_file_is_not_filled_from_elsewhere(self):
        """.env.<站點> 自己寫了卻空白是填錯：不拿 .env 或預設檔的來補，說明也不說是預設檔的。"""
        import config
        for shared in (None, TEMPLATE_LINES):
            with self.subTest(shared is None):
                keys, problems = self.refused(TEMPLATE_LINES, shared, SITE_LINES + "TEMPLATE_BOOK=\n")
                self.assertEqual((keys, config.DEFAULTS in problems[0]), (["TEMPLATE_BOOK"], False))

    def test_env_with_a_site_in_it_uses_the_defaults_for_the_templates_it_leaves_out(self):
        """一個 .env 放全部的鍵（以前的寫法）：公版空白或沒寫的用預設檔的。範本照抄成 .env，只剩站點的鍵要填。"""
        import config
        usual = config.load(write_env(self, GOOD_ENV))[0]
        for name, pattern, new in (("blank", "(?m)^(TEMPLATE_\\w+)=.*$", r"\1="), ("not_written", "(?m)^TEMPLATE_.*\n", "")):
            with self.subTest(name):
                own = re.sub(pattern, new, GOOD_ENV)
                self.assertEqual(self.load(TEMPLATE_LINES, own=own, name=".env"), (usual, []))
                self.assertEqual(self.refused(None, own=own, name=".env")[0], list(config.TEMPLATE_KEYS))  # 沒有預設檔就擋下
        with open(os.path.join(ROOT, ".env.example"), encoding="utf-8") as f:
            self.assertEqual(self.refused(TEMPLATE_LINES, own=f.read(), name=".env")[0], list(config.SITE_KEYS))

    def test_the_defaults_are_checked_by_the_same_rules_and_named(self):
        """Config.RED 裡公版的每一種填錯：寫在預設檔時擋下的說明，跟寫在 .env 時相同，只多了「用的是預設檔的值」。"""
        import config
        samples = [sample for sample in Config.RED if sample[3].startswith("TEMPLATE_")]
        self.assertEqual(len(samples), 8)
        for name, old, new, key in samples:
            with self.subTest(name):
                self.assertIn(old, TEMPLATE_LINES)
                wrong = TEMPLATE_LINES.replace(old, new)
                in_env, in_defaults = self.refused(None, wrong)[1], self.refused(wrong)[1]
                written = re.search(f"(?m)^{key}=", wrong) is not None  # 整行拿掉的那一種：哪裡都沒有，沒有哪個檔可以說
                self.assertEqual(([problem.split("：")[0] for problem in in_env], config.DEFAULTS in in_env[0]), ([key], False))
                self.assertEqual(in_defaults, [problem.replace("：", "：" + config.FROM_DEFAULTS, 1) if written else problem for problem in in_env])

    def test_a_key_written_twice_in_the_defaults(self):
        import config
        keys, problems = self.refused(TEMPLATE_LINES + "TEMPLATE_BOOK=https://docs.google.com/spreadsheets/d/BOOKTMPL0002/edit\n")
        self.assertEqual((keys, problems[0].startswith("TEMPLATE_BOOK：" + config.FROM_DEFAULTS), "不只一次" in problems[0]), (["TEMPLATE_BOOK"], True, True))

    def test_none_in_env_beside_defaults_that_are_not_none(self):
        """.env 只把 TEMPLATE_CASES 填成 none：類型與名稱還是預設檔的，要擋下並說出是預設檔的值，不能悄悄當成沒有 case 公版。"""
        import config
        keys, problems = self.refused(TEMPLATE_LINES, "TEMPLATE_CASES=none\n")
        self.assertEqual((keys, [config.FROM_DEFAULTS in problem for problem in problems]), (["TEMPLATE_CASES_TYPES", "TEMPLATE_CASES_NAME"], [True, True]))
        got, problems = self.load(TEMPLATE_LINES, "TEMPLATE_CASES=none\nTEMPLATE_CASES_TYPES=none\nTEMPLATE_CASES_NAME=none\n")
        self.assertEqual((problems, got["template_cases"], got["template_book"]), ([], None, {"id": "BOOKTMPL0001"}))

    def test_defaults_that_cannot_be_read_are_named_when_they_are_needed(self):
        """預設檔不是 UTF-8：用得到時說出是哪一個檔；.env 或站點的設定檔五個鍵都有填，就用不到它。"""
        broken = TEMPLATE_LINES.encode("cp950")
        problems = self.load(broken)[1]
        self.assertEqual(len(problems), 1)
        self.assertRegex(problems[0], r"default-templates\.env 不是 UTF-8")
        for name, shared, own in (("env_fills_every_key", TEMPLATE_LINES, SITE_LINES), ("the_site_file_writes_every_key", None, GOOD_ENV)):
            with self.subTest(name):
                self.assertEqual(self.load(broken, shared, own)[1], [])

    def test_what_belongs_to_a_site_is_never_taken_from_the_defaults(self):
        """預設檔裡就算寫了站點的鍵，站點少寫的也不拿它的來補。"""
        for key in ("SITE_LABEL", "SITE_FRONT_HOST", "SITE_ADMIN_HOST", "TEST_ACCOUNTS"):
            with self.subTest(key):
                self.assertEqual(self.refused(GOOD_ENV, own=re.sub(f"(?m)^{key}=.*\n", "", YI))[0], [key])

    def test_what_is_worked_out_again_later_is_the_same(self):
        """測到一半重新讀設定檔來比的地方（plan_approve.env_still_gives）：公版用預設檔時算出來一樣；只比站點的鍵，預設檔的公版換了不算。"""
        import config, plan_approve
        path = self.folder(TEMPLATE_LINES, own=JIA, name=".env.甲站")
        r = call("session_init.py", "--env", path, "--mode", "regression", "--book", GOOD_BOOK, "--images", "none", "--root", temp_dir(self))
        self.assertEqual(r.returncode, 0, r.stdout + r.stderr)
        session = last_json(r)["session"]
        self.assertEqual((load(session, "config.json"), plan_approve.env_still_gives(session)), (config.load(path)[0], True))
        write_text(os.path.join(os.path.dirname(path), *config.DEFAULTS.split("/")), TEMPLATE_LINES.replace("BOOKTMPL0001", "BOOKTMPL0002"))
        self.assertEqual((config.load(path)[0]["template_book"], plan_approve.env_still_gives(session)), ({"id": "BOOKTMPL0002"}, True))
        write_text(path, JIA.replace("dev-a-admin", "dev-c-admin"))
        self.assertIs(plan_approve.env_still_gives(session), False)


class Session(unittest.TestCase):
    def init(self, *envs, book=GOOD_BOOK, root=None, images="none", order=(), name=".env"):
        """envs 是各站設定檔的內容（沒給就是 GOOD_ENV），各放在自己的資料夾。"""
        given = [arg for text in envs or (GOOD_ENV,) for arg in ("--env", write_env(self, text, name))]
        return run("session_init.py", *given, "--mode", "regression", "--book", book, "--images", images, *order, "--root", root)

    def several(self, *envs, root, order=()):
        """同一次測試好幾站，時間固定在 2026-12-29 15:00；回傳最後一行。"""
        given = [arg for text in envs for arg in ("--env", write_env(self, text + TEMPLATE_LINES))]
        with mock.patch("common.now_ts", return_value="2026-12-29 15:00:00"):
            r = call("session_init.py", *given, "--mode", "regression", "--book", GOOD_BOOK, "--images", "none", *order, "--root", root)
        return last_json(r)

    def root(self):
        d = tempfile.mkdtemp()
        self.addCleanup(shutil.rmtree, d, True)
        return d

    def test_creates_folder_with_config_and_session(self):
        s, home = mk_session(self, review=False)
        self.assertRegex(os.path.basename(s), r"^checklist-\d{8}-\d{4}-示範站$")
        sess = load(s, "session.json")
        self.assertEqual((sess["mode"], sess["book"], sess["images"]), ("regression", {"id": "BOOKPROV0001"}, None))
        self.assertEqual((sess["schema"], set(sess)), (1, {"schema", "created_at", "mode", "platform", "book", "env_path", "images", "run"}))
        self.assertEqual(sess["platform"], "PC")  # 沒有說的是電腦版
        self.assertTrue(os.path.isabs(sess["env_path"]))
        self.assertEqual(load(s, "config.json")["site"]["label"], "示範站")
        for d in ("lists/raw", "evidence", "audit"):
            self.assertTrue(os.path.isdir(os.path.join(s, d)))
        # 只有這幾樣：沒有 captures（擷取頁面內容的程式拿掉了，畫面由 AI 看），也沒有 review.json（平常不複查）
        self.assertEqual((sorted(os.listdir(s)), os.listdir(os.path.join(s, "lists"))), (["audit", "config.json", "evidence", "lists", "session.json"], ["raw"]))

    def test_one_site_is_a_run_too(self):
        s, _ = mk_session(self)
        folder = os.path.basename(s)
        self.assertEqual(load(s, "session.json")["run"], {
            "id": folder.removeprefix("checklist-").removesuffix("-示範站"), "order": "one_by_one",
            "sessions": [{"site": "示範站", "folder": folder, "browser": "playwright"}]})

    def test_several_sites(self):
        import runs
        for order, browsers in (((), ["playwright", "playwright"]), (("--order", "together"), ["playwright", "playwright-2"])):
            with self.subTest(order):
                root = self.root()
                j = self.several(JIA, YI, root=root, order=order)
                paths = [os.path.join(root, f"checklist-20261229-1500-{site}").replace("\\", "/") for site in ("甲站", "乙站")]
                self.assertEqual(j, {"ok": True, "session": paths[0], "sessions": [
                    {"site": site, "session": path, "browser": browser} for site, path, browser in zip(("甲站", "乙站"), paths, browsers)]})
                about = [load(path, "session.json") for path in paths]
                self.assertEqual((about[0]["run"], about[0]["run"]["id"]), (about[1]["run"], "20261229-1500"))
                self.assertNotEqual(about[0]["env_path"], about[1]["env_path"])
                self.assertEqual([load(path, "config.json")["site"]["front_host"] for path in paths], ["dev-a.example.com", "dev-b.example.com"])
                self.assertEqual([[tuple(site) for site in runs.sites_of(path)] for path in paths], [list(zip(("甲站", "乙站"), paths, browsers))] * 2)

    def test_the_mobile_version_uses_the_one_phone_browser(self):
        """手機版的瀏覽器只有一個：各站都用它，所以只能一站一站測。"""
        root = self.root()
        sites = self.several(JIA, YI, root=root, order=("--platform", "MOBILE"))["sessions"]
        self.assertEqual([site["browser"] for site in sites], ["playwright-mobile"] * 2)
        self.assertEqual([load(site["session"], "session.json")["platform"] for site in sites], ["MOBILE"] * 2)
        for name, options, says in (("together", ("--platform", "MOBILE", "--order", "together"), "只有一個"), ("unknown", ("--platform", "TABLET"), "--platform")):
            with self.subTest(name):
                root = self.root()
                j = self.several(JIA, YI, root=root, order=options)
                self.assertEqual((j["ok"], os.listdir(root)), (False, []))
                self.assertIn(says, "\n".join(j["problems"]))

    def test_the_same_site_or_host_twice(self):
        """兩站的主機名相同，就會在同一個後台改兩次設定。"""
        for name, other, says in (
            ("same_site", JIA, "「甲站」"),
            ("same_name", site_env("甲站", "dev-c.example.com", "dev-c-admin.example.com"), "「甲站」"),
            ("same_front", site_env("丙站", "dev-a.example.com", "dev-c-admin.example.com"), "dev-a.example.com"),
            ("same_admin", site_env("丙站", "dev-c.example.com", "dev-a-admin.example.com"), "dev-a-admin.example.com"),
            ("front_is_the_others_admin", site_env("丙站", "dev-a-admin.example.com", "dev-c-admin.example.com"), "dev-a-admin.example.com"),
        ):
            with self.subTest(name):
                root = self.root()
                j = self.several(JIA, YI, other, root=root)
                self.assertEqual((j["ok"], len(j["problems"]), says in j["problems"][0], os.listdir(root)), (False, 1, True, []))

    def test_names_that_differ_only_in_case_are_the_same_folder(self):
        root = self.root()
        j = self.several(site_env("QX", "dev-a.example.com", "dev-a-admin.example.com"), site_env("qx", "dev-b.example.com", "dev-b-admin.example.com"), root=root)
        self.assertEqual((j["ok"], os.listdir(root)), (False, []))

    def test_second_session_same_minute(self):
        root = self.root()
        folders = [[os.path.basename(each["session"]) for each in self.several(*envs, root=root)["sessions"]] for envs in ((JIA,), (JIA,), (YI,))]
        self.assertEqual(folders, [["checklist-20261229-1500-甲站"], ["checklist-20261229-1500-2-甲站"], ["checklist-20261229-1500-3-乙站"]])

    def test_all_sites_take_the_next_number_together(self):
        root = self.root()
        os.mkdir(os.path.join(root, "checklist-20261229-1500-乙站"))
        j = self.several(JIA, YI, root=root)
        self.assertEqual([os.path.basename(each["session"]) for each in j["sessions"]], ["checklist-20261229-1500-2-甲站", "checklist-20261229-1500-2-乙站"])
        self.assertEqual({load(each["session"], "session.json")["run"]["id"] for each in j["sessions"]}, {"20261229-1500-2"})
        self.assertEqual(os.listdir(os.path.join(root, "checklist-20261229-1500-乙站")), [])

    def test_bad_input_creates_nothing(self):
        root = self.root()
        for env, book in ((GOOD_ENV.replace("示範站", ""), GOOD_BOOK), (GOOD_ENV, "not-a-link")):
            self.assertEqual(self.init(env, book=book, root=root).returncode, 2)
            self.assertEqual(os.listdir(root), [])

    def test_the_folder_for_images(self):
        root = self.root()
        for link in ("https://drive.google.com/drive/folders/FOLDER0001", "https://drive.google.com/drive/u/0/folders/FOLDER0001?usp=sharing"):
            with self.subTest(link):
                s = last_json(self.init(images=link, root=root))["session"]
                self.assertEqual((load(s, "session.json")["images"], load(s, "config.json")["bug_image_folder"]), ({"id": "FOLDER0001"},) * 2)
        made = os.listdir(root)
        for wrong in ("None", "", "https://docs.google.com/spreadsheets/d/BOOKBUGS0001/edit"):
            with self.subTest(wrong):
                r = self.init(images=wrong, root=root)
                self.assertEqual((r.returncode, [problem.split("：")[0] for problem in last_json(r)["problems"]], os.listdir(root)), (2, ["--images"], made))
        r = run("session_init.py", "--env", write_env(self, GOOD_ENV), "--mode", "regression", "--book", GOOD_BOOK, "--root", root)
        self.assertEqual((r.returncode, "--images" in last_json(r)["problems"][0], os.listdir(root)), (2, True, made))  # 沒有問就不能開始

    def test_problems_say_which_file(self):
        problems = self.several(JIA, YI.replace("乙站", ""), root=self.root())["problems"]
        self.assertEqual(len(problems), 1)
        self.assertRegex(problems[0], r"\.env.*SITE_LABEL")

    def test_the_template_workbook_is_not_a_providers_workbook(self):
        root = self.root()
        r = self.init(book="https://docs.google.com/spreadsheets/d/BOOKTMPL0001/edit", root=root)
        self.assertEqual((r.returncode, os.listdir(root)), (2, []))
        self.assertIn("公版", last_json(r)["problems"][0])

    def test_hosts_are_compared_with_the_config(self):
        s, _ = mk_session(self)
        go = lambda f, a: run("host_check.py", "--session", s, "--front-host", f, "--admin-host", a).returncode
        self.assertEqual(go("dev-demo.example.com", "DEV-demo-admin.example.com"), 0)
        self.assertEqual(go("dev-other.example.com", "dev-demo-admin.example.com"), 1)
        self.assertEqual(go("dev-demo.example.com", "dev-demo.example.com"), 1)
        import host_check
        self.assertEqual(host_check.host_problems(s, "dev-other.example.com", "dev-demo-admin.example.com"), ["host_changed"])

    def test_kind_of_test(self):
        self.assertEqual(load(mk_session(self, mode="new_provider")[0], "session.json")["mode"], "new_provider")
        root = self.root()
        r = run("session_init.py", "--env", write_env(self, GOOD_ENV), "--mode", "other", "--book", GOOD_BOOK, "--images", "none", "--root", root)
        self.assertEqual((r.returncode, last_json(r)["ok"], os.listdir(root)), (2, False, []))

    def test_nothing_is_left_when_writing_fails_half_way(self):
        """兩站各寫兩個檔案；不管停在第幾個，全部都不留。"""
        import common
        write = common.write_json_atomic
        for allowed in range(4):
            with self.subTest(allowed):
                root, done = self.root(), []

                def until_full(path, obj):
                    if len(done) == allowed:
                        raise OSError(28, "磁碟已滿")
                    done.append(path)
                    write(path, obj)

                with mock.patch("common.write_json_atomic", side_effect=until_full):
                    j = self.several(JIA, YI, root=root)
                self.assertEqual((j["ok"], "磁碟已滿" in j["problems"][0], len(done), os.listdir(root)), (False, True, allowed, []))

    def test_problems_of_settings_and_links_are_reported_together(self):
        r = self.init(GOOD_ENV.replace("示範站", ""), book="not-a-link", images="not-a-link", root=self.root())
        self.assertEqual(len(last_json(r)["problems"]), 3)

    def test_paths_are_stored_with_forward_slashes(self):
        s, _ = mk_session(self)
        self.assertNotIn("\\", s + load(s, "session.json")["env_path"])

    def test_host_check_without_a_readable_config(self):
        r = run("host_check.py", "--session", self.root(), "--front-host", "dev-demo.example.com", "--admin-host", "dev-demo-admin.example.com")
        self.assertEqual((r.returncode, last_json(r)["ok"]), (2, False))


class AddSites(unittest.TestCase):
    """測到一半加站：加在同一次測試裡，其他的都跟原本的相同。"""
    BING = site_env("丙站", "dev-c.example.com", "dev-c-admin.example.com")

    def first(self, *envs, order="together"):
        """15:00 開始的一次測試，回傳各站的資料夾。"""
        given = [arg for text in envs or (JIA,) for arg in ("--env", write_env(self, text + TEMPLATE_LINES))]
        with mock.patch("common.now_ts", return_value="2026-12-29 15:00:00"):
            r = call("session_init.py", *given, "--mode", "new_provider", "--book", GOOD_BOOK, "--images", "https://drive.google.com/drive/folders/FOLDER0001",
                     "--order", order, "--root", temp_dir(self))
        self.assertEqual(r.returncode, 0, r.stdout)
        return [site["session"] for site in last_json(r)["sessions"]]

    def add(self, session, *envs, templates=None, options=()):
        given = [arg for text in envs for arg in ("--env", write_env(self, text + (templates or TEMPLATE_LINES)))]
        return call("session_init.py", "--add-to", session, *given, *options)

    def refused(self, session, *envs, **kw):
        """不能加；原本的站與資料夾都不變。回傳說明。"""
        root = os.path.dirname(session)
        files = lambda: {name: read_bytes(os.path.join(root, name, "session.json")) for name in os.listdir(root)}
        before = files()
        r = self.add(session, *envs, **kw)
        self.assertEqual((r.returncode, last_json(r)["ok"], files()), (2, False, before))
        return "\n".join(last_json(r)["problems"])

    def test_the_new_sites_join_the_same_test(self):
        paths = self.first(JIA)
        with mock.patch("common.now_ts", return_value="2026-12-29 16:30:00"):
            j = last_json(self.add(paths[0], YI, self.BING))
        root = os.path.dirname(paths[0])
        want = [{"site": site, "session": f"{root}/checklist-20261229-1500-{site}", "browser": browser}
                for site, browser in (("甲站", "playwright"), ("乙站", "playwright-2"), ("丙站", "playwright-3"))]
        self.assertEqual(j, {"ok": True, "session": paths[0], "sessions": want})
        about = [load(site["session"], "session.json") for site in want]
        self.assertEqual([info["run"] for info in about], [{"id": "20261229-1500", "order": "together", "sessions": [
            {"site": site["site"], "folder": os.path.basename(site["session"]), "browser": site["browser"]} for site in want]}] * 3)
        same = lambda info: {key: info[key] for key in ("schema", "mode", "platform", "book", "images")}
        self.assertEqual([same(info) for info in about], [same(about[0])] * 3)
        self.assertEqual([info["created_at"] for info in about], ["2026-12-29 15:00:00", "2026-12-29 16:30:00", "2026-12-29 16:30:00"])
        self.assertEqual([load(site["session"], "config.json")["bug_image_folder"] for site in want], [{"id": "FOLDER0001"}] * 3)
        self.assertEqual(set(os.listdir(want[2]["session"])), set(os.listdir(paths[0])) - {".lock"})

    def test_from_any_site_and_browsers_take_turns(self):
        paths = self.first(JIA, YI)
        sites = [site_env(f"第{n}站", f"dev-{n}.example.com", f"dev-{n}-admin.example.com") for n in (3, 4, 5)]
        self.assertEqual([site["browser"] for site in last_json(self.add(paths[1], *sites))["sessions"]], ["playwright", "playwright-2", "playwright-3", "playwright-4", "playwright"])
        paths = self.first(JIA, order="one_by_one")
        self.assertEqual([site["browser"] for site in last_json(self.add(paths[0], YI))["sessions"]], ["playwright"] * 2)

    def test_a_site_added_to_the_mobile_version_is_mobile_too(self):
        paths = self.first(JIA, order="one_by_one")
        rewrite(paths[0], lambda info: info.update(platform="MOBILE"), "session.json")
        rewrite(paths[0], lambda info: info["run"]["sessions"][0].update(browser="playwright-mobile"), "session.json")
        sites = last_json(self.add(paths[0], YI))["sessions"]
        self.assertEqual([site["browser"] for site in sites], ["playwright-mobile"] * 2)
        self.assertEqual(load(sites[1]["session"], "session.json")["platform"], "MOBILE")

    def test_a_folder_made_before_the_mobile_version_is_pc(self):
        paths = self.first(JIA)
        rewrite(paths[0], lambda info: info.pop("platform"), "session.json")
        sites = last_json(self.add(paths[0], YI))["sessions"]
        self.assertEqual([site["browser"] for site in sites], ["playwright", "playwright-2"])
        self.assertEqual(load(sites[1]["session"], "session.json")["platform"], "PC")

    def test_red_samples(self):
        paths = self.first(JIA, YI)
        for name, env, says in (
            ("already_there", JIA, "「甲站」"),
            ("the_same_host", site_env("丙站", "dev-c.example.com", "dev-b-admin.example.com"), "dev-b-admin.example.com"),
            ("a_wrong_setting", self.BING.replace("SITE_LABEL=丙站", "SITE_LABEL="), "SITE_LABEL"),
        ):
            with self.subTest(name):
                self.assertIn(says, self.refused(paths[0], env))
        self.assertRegex(self.refused(paths[0], self.BING, templates=TEMPLATE_LINES.replace("BOOKTMPL0001", "BOOKTMPL0002")), "「丙站」用的公版跟「甲站」不同")
        self.assertIn("「丙站」", self.refused(paths[0], self.BING, self.BING))

    def test_what_comes_from_the_first_site_cannot_be_given(self):
        paths = self.first()
        for option in (("--mode", "regression"), ("--book", GOOD_BOOK), ("--images", "none"), ("--order", "together"), ("--root", os.path.dirname(paths[0]))):
            with self.subTest(option[0]):
                self.assertRegex(self.refused(paths[0], YI, options=option), f"--add-to.*{option[0]}")

    def test_the_folder_is_not_a_site_of_a_test(self):
        paths = self.first(JIA, YI)
        shutil.copytree(paths[0], paths[0] + "-x")
        self.assertIn("是複製來的", self.refused(paths[0] + "-x", self.BING))
        shutil.rmtree(paths[0] + "-x")
        for name, folder in (("no_folder", paths[0] + "-y"), ("not_a_test", temp_dir(self))):
            with self.subTest(name):
                r = self.add(folder, self.BING)
                self.assertEqual((r.returncode, last_json(r)["problems"][0].startswith("--add-to")), (2, True), r.stdout)
        shutil.rmtree(paths[1])
        self.assertIn("找不到 乙站 的測試階段資料夾", self.refused(paths[0], self.BING))

    def test_a_folder_that_is_not_complete(self):
        for name, file, text in (("not_json", "session.json", "{"), ("no_site", "config.json", "{}")):
            with self.subTest(name):
                paths = self.first()
                write_text(os.path.join(paths[0], file), text)
                self.assertRegex(self.refused(paths[0], YI), "--add-to：.* 不是完整的測試階段資料夾")

    def test_a_folder_from_before_runs_were_recorded(self):
        paths = self.first()
        rewrite(paths[0], lambda info: info.pop("run"), "session.json")
        self.assertIn("沒有記這次要跑哪幾站", self.refused(paths[0], YI))

    def test_a_folder_with_the_same_name_is_not_touched(self):
        paths = self.first()
        there = paths[0].replace("甲站", "乙站")
        os.mkdir(there)
        r = self.add(paths[0], YI)
        self.assertEqual((r.returncode, os.listdir(there)), (2, []))
        self.assertRegex(last_json(r)["problems"][0], f"{os.path.basename(there)} 已經有了.*刪掉再執行一次")
        self.assertEqual(len(load(paths[0], "session.json")["run"]["sessions"]), 1)

    def test_everything_is_as_before_when_one_file_cannot_be_written(self):
        """新的站建好了、原本的站有一個寫不進去：新的刪掉，原本的都不變。留著的話，會有一站找不到資料夾，整次測試都不能做。"""
        paths, replace = self.first(JIA, YI), os.replace
        second = os.path.normcase(os.path.abspath(os.path.join(paths[1], "session.json")))
        for name, only_when_changing in (("already_in_use", False), ("in_use_after_the_first_was_changed", True)):

            def in_use(source, target):
                if os.path.normcase(os.path.abspath(target)) == second and not (only_when_changing and source == target):
                    raise PermissionError(13, "正在使用中", target)
                replace(source, target)

            with self.subTest(name), mock.patch("os.replace", side_effect=in_use):
                self.assertIn("正在使用中", self.refused(paths[0], self.BING))


class Common(unittest.TestCase):
    def test_fill_name_is_a_literal_replacement(self):
        import common
        self.assertEqual(common.fill_name("看{遊戲商}入口，{遊戲商}", "A\\1+ (電子)"), "看A\\1+ (電子)入口，A\\1+ (電子)")

    def test_fill_name_keeps_the_type_word_once(self):
        """公版寫「樣板商電子」、這間的名稱是「甲電子」：換完是「甲電子」，不是「甲電子電子」。"""
        import common
        self.assertEqual(common.fill_name("查 {遊戲商}電子的投注額，看 {遊戲商} 入口", "甲電子"), "查 甲電子的投注額，看 甲電子 入口")
        self.assertEqual(common.fill_name("查 {遊戲商} 電子的投注額", "甲電子"), "查 甲電子的投注額")
        self.assertEqual(common.fill_name("{遊戲商}小遊戲、{遊戲商}電子", "甲小遊戲"), "甲小遊戲、甲小遊戲電子")  # 別的類型照留
        self.assertEqual(common.fill_name("查 {遊戲商}電子的投注額", "甲"), "查 甲電子的投注額")  # 名稱沒有類型：文字裡的照留
        self.assertEqual(common.fill_name("查 {遊戲商}電子的投注額", "A\\1電子"), "查 A\\1電子的投注額")  # 名稱裡的符號照字面

    def test_jsonl_missing_file_and_half_written_tail(self):
        import common
        f = os.path.join(tempfile.mkdtemp(), "x.jsonl")
        self.addCleanup(shutil.rmtree, os.path.dirname(f), True)
        self.assertEqual(common.read_jsonl(f), ([], []))
        common.append_jsonl(f, {"n": 1})
        with open(f, "a", encoding="utf-8") as h:
            h.write('{"n":')
        common.append_jsonl(f, {"n": 3})
        self.assertEqual(common.read_jsonl(f), ([{"n": 1}, {"n": 3}], [2]))

    def test_home_dir_default_is_outside_repo(self):
        import common
        old = os.environ.pop("CHECKLIST_HOME", None)
        try:
            self.assertFalse(os.path.abspath(common.home_dir()).startswith(os.path.abspath(ROOT) + os.sep))
            self.assertEqual(os.path.basename(common.home_dir()), ".casino-game-testing")
        finally:
            if old is not None:
                os.environ["CHECKLIST_HOME"] = old

    def test_setup_io_makes_all_three_streams_utf8(self):
        probe = os.path.join(temp_dir(self), "probe.py")
        with open(probe, "w", encoding="utf-8") as f:
            f.write(f"import sys\nsys.path.insert(0, {CK!r})\nimport common\ncommon.setup_io()\n"
                    "text = sys.stdin.read()\nprint(text, file=sys.stderr)\ncommon.emit({'ok': True, 'text': text})\n")
        r = run(probe, stdin="甲😀")
        self.assertEqual((last_json(r)["text"], r.stderr.strip()), ("甲😀", "甲😀"))

    def test_jsonl_line_that_is_not_an_object_is_a_bad_line(self):
        import common
        f = os.path.join(temp_dir(self), "x.jsonl")
        with open(f, "w", encoding="utf-8") as h:
            h.write('{"n":1}\n[1]\n12\n')
        self.assertEqual(common.read_jsonl(f), ([{"n": 1}], [2, 3]))

    def test_jsonl_is_exactly_one_line_per_object(self):
        import common
        f = os.path.join(temp_dir(self), "x.jsonl")
        common.append_jsonl(f, {"b": 1, "a": "甲\n乙"})
        common.append_jsonl(f, {"n": 2})
        with open(f, "rb") as h:
            self.assertEqual(h.read().decode("utf-8"), '{"b":1,"a":"甲\\n乙"}\n{"n":2}\n')

    def test_line_cut_in_the_middle_of_a_character(self):
        import common
        f = os.path.join(temp_dir(self), "x.jsonl")
        common.append_jsonl(f, {"t": "甲"})
        with open(f, "ab") as h:
            h.write('{"t":"乙'.encode("utf-8")[:-1])
        common.append_jsonl(f, {"t": "丙"})
        self.assertEqual(common.read_jsonl(f), ([{"t": "甲"}, {"t": "丙"}], [2]))

    def test_write_json_makes_the_folder_and_survives_a_failure(self):
        import common
        path = os.path.join(temp_dir(self), "new", "x.json")
        common.write_json_atomic(path, {"甲": 1})
        with self.assertRaises(TypeError):
            common.write_json_atomic(path, {"甲": object()})
        with mock.patch("os.replace", side_effect=OSError), self.assertRaises(OSError):
            common.write_json_atomic(path, {"甲": 2})
        self.assertEqual((common.read_json(path), os.listdir(os.path.dirname(path))), ({"甲": 1}, ["x.json"]))

    def test_several_files_are_written_together_or_not_at_all(self):
        import common
        folder = temp_dir(self)
        one, two = (os.path.join(folder, name) for name in ("a.md", "b.md"))
        common.write_texts_atomic({one: "甲", two: "乙"})
        rename = os.replace

        def held(source, target):  # 第二個檔案被別的程式開著
            if target == two:
                raise PermissionError(13, "正在使用中", target)
            rename(source, target)

        with mock.patch("os.replace", side_effect=held), self.assertRaises(PermissionError):
            common.write_texts_atomic({one: "新的甲", two: "新的乙"})
        self.assertEqual([read_text(one), read_text(two), *sorted(os.listdir(folder))], ["甲", "乙", "a.md", "b.md"])

    def test_a_full_disk_is_reported_with_the_file(self):
        """磁碟滿了的錯誤裡沒有檔名，要說出是哪一個檔案寫不進去。"""
        import common
        folder = temp_dir(self)
        path, real = os.path.join(folder, "x.json"), os.fdopen

        class Full:
            def __init__(self, *args, **kw):
                self.file = real(*args, **kw)

            def __enter__(self):
                return self

            def __exit__(self, *_):
                self.file.close()

            def write(self, _):
                raise OSError(28, "No space left on device")

        with mock.patch("os.fdopen", Full), self.assertRaises(OSError) as raised:
            common.write_text_atomic(path, "甲")
        said = common.cannot_write(raised.exception)
        self.assertEqual((common.absolute(path) in said, "No space left on device" in said, os.listdir(folder)), (True, True, []))

    def test_a_folder_is_written_by_one_program_at_a_time(self):
        import common
        folder = temp_dir(self)

        def free(seconds=0.1):
            try:
                with common.locked(folder, seconds):
                    return True
            except common.Refused as e:
                self.assertIn(common.absolute(folder), str(e))
                return False

        with common.locked(folder):
            self.assertFalse(free())
        self.assertTrue(free())
        holding = f"import sys, time\nsys.path.insert(0, {CK!r})\nimport common\nwith common.locked({folder!r}):\n    print('ok', flush=True)\n    time.sleep(60)"
        other = subprocess.Popen([sys.executable, "-X", "utf8", "-c", holding], stdout=subprocess.PIPE)
        with other.stdout:
            other.stdout.readline()
        self.assertFalse(free())
        other.kill()  # 寫到一半當掉：鎖跟著放開，不用人去清
        other.wait()
        self.assertTrue(free(5))

    def test_canonical_text_and_hash(self):
        import common
        obj = {"b": [1, None], "a": "甲"}
        self.assertEqual((common.canon(obj), common.canon_sorted(obj)), ('{"b":[1,null],"a":"甲"}', '{"a":"甲","b":[1,null]}'))
        self.assertEqual(common.sha256_text("甲"), sha256("甲"))

    def test_text_helpers(self):
        import common
        self.assertEqual([common.norm(s) for s in (None, "\ufeff 甲\u200b \n\t乙\u3000")], ["", "甲 乙"])
        self.assertEqual([common.safe_name(s) for s in ('a/b\\c:d*e?f"g<h>i|j\n', "", "甲")], ["a_b_c_d_e_f_g_h_i_j_", "_", "甲"])
        self.assertEqual([common.a1(row, col) for row, col in ((14, 3), (1, 26), (1, 27), (2, 703))], ["C14", "Z1", "AA1", "AAA2"])

    def test_words_for_reports(self):
        """各份報告共用的寫法（原本在只給下注用的程式裡，那支拿掉了）。"""
        import common
        self.assertEqual((common.join(["甲", 2]), common.join(name for name in ())), ("甲、2", ""))
        self.assertEqual([common.in_brackets(texts) for texts in (["甲", "乙"], [], iter(["甲"]))], ["（甲、乙）", "", "（甲）"])
        self.assertEqual([common.case_name(label) for label in ("case 3 看入口", "case 看入口", "showcase 3")], ["Case 3 看入口", "case 看入口", "showcase 3"])


class Samples(unittest.TestCase):
    """之後各測試模組都依賴的共用樣本。"""

    def test_session_can_be_dated_back(self):
        for minutes in (0, 60):
            with self.subTest(minutes):
                created = load(mk_session(self, age_minutes=minutes)[0], "session.json")["created_at"]
                age = time.time() - time.mktime(time.strptime(created, "%Y-%m-%d %H:%M:%S"))
                self.assertTrue(0 <= age - minutes * 60 < 30, age)

    def test_programs_run_with_utf8_mode_off_and_a_temporary_home(self):
        probe = os.path.join(temp_dir(self), "probe.py")
        with open(probe, "w", encoding="utf-8") as f:
            f.write("import json, os, sys\n"
                    "seen = {'utf8_mode': sys.flags.utf8_mode, 'io': os.environ.get('PYTHONIOENCODING'), 'home': os.environ['CHECKLIST_HOME']}\n"
                    "print(json.dumps({'ok': True, 'stdin': sys.stdin.buffer.read().decode('utf-8'), **seen}))\n")
        self.assertEqual(last_json(run(probe, stdin="甲", env={"PYTHONIOENCODING": "utf-8"})),
                         {"ok": True, "stdin": "甲", "utf8_mode": 0, "io": None, "home": os.environ["CHECKLIST_HOME"]})
        self.assertEqual(last_json(run(probe, env={"CHECKLIST_HOME": "elsewhere"}))["home"], "elsewhere")
        with mock.patch.dict(os.environ):
            del os.environ["CHECKLIST_HOME"]
            self.assertEqual(last_json(run(probe))["home"], SAMPLES_HOME)

    def test_home_folder_is_never_the_real_one(self):
        import common
        usual = common.home_dir()
        self.assertNotEqual(os.path.basename(usual), ".casino-game-testing")
        with env_home("elsewhere"):
            self.assertEqual(common.home_dir(), "elsewhere")
        self.assertEqual(common.home_dir(), usual)


if __name__ == "__main__":
    unittest.main()
