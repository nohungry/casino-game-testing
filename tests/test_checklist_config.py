# -*- coding: utf-8 -*-
"""scripts/checklist 的 config.py、session_init.py、host_check.py、common.py 測試。

資料全部是編造的。每條檢查都有必須擋下與應該通過的樣本：
- 設定檔：RED 是必須擋下的寫法，並確認每一種都是因為指到的那個鍵被擋下，不是碰巧被別條規則擋下。
- 測試階段資料夾：輸入不對時什麼都不建立；同一分鐘開兩次不互相覆蓋。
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

    def test_folder_links(self):
        for link in ("https://drive.google.com/drive/folders/FOLDER0001", "https://drive.google.com/drive/u/0/folders/FOLDER0001?usp=sharing"):
            with self.subTest(link):
                self.assertEqual(self.cfg(GOOD_ENV.replace("BUG_IMAGE_FOLDER=none", "BUG_IMAGE_FOLDER=" + link))[1]["bug_image_folder"],
                                 {"id": "FOLDER0001"})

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
        ("folder_is_a_sheet", "BUG_IMAGE_FOLDER=none", "BUG_IMAGE_FOLDER=https://docs.google.com/spreadsheets/d/BOOKBUGS0001/edit",
         "BUG_IMAGE_FOLDER"),
        ("account_with_a_space", "member01,agent01", "member 01,agent01", "TEST_ACCOUNTS"),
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
        for key, value in (("TEST_ACCOUNTS", "None"), ("TEST_ACCOUNTS", "none,member01"), ("TEMPLATE_CASES_NAME", "NONE"), ("BUG_IMAGE_FOLDER", "None")):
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
        for name, env, needle in (("missing", path + ".missing", ".env.example"), ("not_utf8", path, "UTF-8")):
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


class Session(unittest.TestCase):
    def init(self, env_text=GOOD_ENV, book=GOOD_BOOK, root=None):
        return run("session_init.py", "--env", write_env(self, env_text), "--mode", "regression", "--book", book, "--root", root)

    def root(self):
        d = tempfile.mkdtemp()
        self.addCleanup(shutil.rmtree, d, True)
        return d

    def test_creates_folder_with_config_and_session(self):
        s, home = mk_session(self)
        self.assertRegex(os.path.basename(s), r"^checklist-\d{8}-\d{4}$")
        sess = load(s, "session.json")
        self.assertEqual((sess["mode"], sess["book"]), ("regression", {"id": "BOOKPROV0001"}))
        self.assertEqual((sess["schema"], set(sess)), (1, {"schema", "created_at", "mode", "book", "env_path"}))
        self.assertTrue(os.path.isabs(sess["env_path"]))
        self.assertEqual(load(s, "config.json")["site"]["label"], "示範站")
        for d in ("lists/raw", "evidence", "audit"):
            self.assertTrue(os.path.isdir(os.path.join(s, d)))

    def test_second_session_same_minute(self):
        root = self.root()
        a, b = (last_json(self.init(root=root))["session"] for _ in range(2))
        self.assertEqual(b, a + "-2")
        self.assertTrue(os.path.isdir(a) and os.path.isdir(b))

    def test_bad_input_creates_nothing(self):
        root = self.root()
        for env, book in ((GOOD_ENV.replace("示範站", ""), GOOD_BOOK), (GOOD_ENV, "not-a-link")):
            self.assertEqual(self.init(env, book, root).returncode, 2)
            self.assertEqual(os.listdir(root), [])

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
        r = run("session_init.py", "--env", write_env(self, GOOD_ENV), "--mode", "other", "--book", GOOD_BOOK, "--root", root)
        self.assertEqual((r.returncode, last_json(r)["ok"], os.listdir(root)), (2, False, []))

    def test_nothing_is_left_when_writing_fails_half_way(self):
        import session_init
        root, out = self.root(), io.StringIO()
        args = ["--env", write_env(self, GOOD_ENV), "--mode", "regression", "--book", GOOD_BOOK, "--root", root]
        failure = mock.patch("common.write_json_atomic", side_effect=OSError(28, "磁碟已滿"))
        with mock.patch("common.setup_io"), failure, contextlib.redirect_stdout(out), contextlib.redirect_stderr(io.StringIO()):
            self.assertEqual(session_init.main(args), 2)
        self.assertEqual((json.loads(out.getvalue())["ok"], os.listdir(root)), (False, []))

    def test_problems_of_settings_and_link_are_reported_together(self):
        r = self.init(GOOD_ENV.replace("示範站", ""), "not-a-link", self.root())
        self.assertEqual(len(last_json(r)["problems"]), 2)

    def test_paths_are_stored_with_forward_slashes(self):
        s, _ = mk_session(self)
        self.assertNotIn("\\", s + load(s, "session.json")["env_path"])

    def test_host_check_without_a_readable_config(self):
        r = run("host_check.py", "--session", self.root(), "--front-host", "dev-demo.example.com", "--admin-host", "dev-demo-admin.example.com")
        self.assertEqual((r.returncode, last_json(r)["ok"]), (2, False))


class Common(unittest.TestCase):
    def test_fill_name_is_a_literal_replacement(self):
        import common
        self.assertEqual(common.fill_name("看{遊戲商}入口，{遊戲商}", "A\\1+ (電子)"), "看A\\1+ (電子)入口，A\\1+ (電子)")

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
