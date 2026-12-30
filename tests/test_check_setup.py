# -*- coding: utf-8 -*-
"""scripts/check_setup.py 測試。

每一項檢查都有「可以」與「還缺」的樣本；還缺的一定說得出怎麼補。沒有加 --fix 時什麼都不改；
加了 --fix 也不蓋掉已經有的檔案，設定檔填的值不會印出來。
"""
import os, sys
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from checklist_samples import *  # noqa: E402,F403
from unittest import mock

sys.path.insert(0, os.path.join(ROOT, "scripts"))
import check_setup  # noqa: E402

SERVER = {"command": "npx", "args": ["-y", "@playwright/mcp@latest", "--browser", "chromium"]}
ALONE = {"command": "npx", "args": SERVER["args"] + ["--isolated"]}
MOBILE = {"command": "npx", "args": ALONE["args"] + ["--device", "iPhone 15"]}
EXAMPLE = {"mcpServers": {"playwright": SERVER, "playwright-2": ALONE, "playwright-3": ALONE, "playwright-4": ALONE, "playwright-mobile": MOBILE}}


class Setup(unittest.TestCase):
    def setUp(self):
        self.root = temp_dir(self)
        write_json(os.path.join(self.root, ".mcp.json.example"), EXAMPLE)

    def at(self, name):
        return os.path.join(self.root, name)

    def ready(self, check, fix=False):
        """這一項是「可以」；回傳說明。"""
        about, how = check(self.root, fix)
        self.assertIsNone(how, (about, how))
        return about

    def missing(self, check, fix=False):
        """這一項是「還缺」；回傳怎麼補。"""
        about, how = check(self.root, fix)
        self.assertTrue(how, about)
        return how

    # ---- Python 與 Node.js

    def test_python3_must_be_new_enough(self):
        for version in ((3, 12, 0), (3, 13, 5), (4, 0, 0)):
            with self.subTest(version), mock.patch.object(check_setup, "version_of", return_value=version):
                self.ready(check_setup.check_python)
        for version in ((3, 11, 9), (2, 7, 18)):
            with self.subTest(version), mock.patch.object(check_setup, "version_of", return_value=version):
                self.assertIn("3.1", self.missing(check_setup.check_python))

    def test_python_without_the_name_python3(self):
        with mock.patch.object(check_setup, "version_of", return_value=None):
            for system, says in (("win32", "Copy-Item"), ("darwin", "brew"), ("linux", "套件")):
                with self.subTest(system), mock.patch.object(sys, "platform", system):
                    self.assertIn(says, self.missing(check_setup.check_python))

    def test_node_needs_both_commands(self):
        for found, ok in (({"node", "npx"}, True), ({"node"}, False), (set(), False)):
            with self.subTest(found), mock.patch.object(check_setup, "version_of", lambda name: (22, 1, 0) if name in found else None):
                (self.ready if ok else self.missing)(check_setup.check_node)

    def test_reads_the_version_a_command_prints(self):
        self.assertEqual(check_setup.version_of(sys.executable)[:2], sys.version_info[:2])
        self.assertIsNone(check_setup.version_of("no-such-command-here"))

    def test_a_command_that_fails_has_no_version(self):
        """Windows 沒有裝 Python 時，python3 是商店的捷徑：有這個檔案，但是執行會失敗。"""
        for code, version in ((0, (3, 13, 0)), (9009, None)):
            done = subprocess.CompletedProcess([], code, stdout=b"Python 3.13.0")
            with self.subTest(code), mock.patch.object(check_setup.subprocess, "run", return_value=done):
                self.assertEqual(check_setup.version_of(sys.executable), version)

    # ---- 瀏覽器

    def test_browser_folder(self):
        with mock.patch.dict(os.environ, {"PLAYWRIGHT_BROWSERS_PATH": self.at("browsers")}):
            self.assertIn("install-browser chromium", self.missing(check_setup.check_browser))
            os.makedirs(self.at("browsers/chromium_headless_shell-1"))
            self.missing(check_setup.check_browser)  # 只有沒有視窗的那一種，不能用
            os.makedirs(self.at("browsers/chromium-1"))
            self.ready(check_setup.check_browser)

    # ---- .mcp.json

    def test_mcp_is_copied_only_when_asked(self):
        self.assertIn("--fix", self.missing(check_setup.check_mcp))
        self.assertFalse(os.path.exists(self.at(".mcp.json")))
        self.assertIn("再開一次", self.ready(check_setup.check_mcp, fix=True))
        self.assertEqual(read_bytes(self.at(".mcp.json")), read_bytes(self.at(".mcp.json.example")))
        self.assertNotIn("再開一次", self.ready(check_setup.check_mcp))

    def test_mcp_gets_only_the_missing_part(self):
        own = {"command": "npx", "args": SERVER["args"] + ["--executable-path", "/opt/chrome", "--other"]}
        write_json(self.at(".mcp.json"), {"mcpServers": {"playwright": own, "mine": {"command": "x"}}, "extra": 1})
        before = read_bytes(self.at(".mcp.json"))
        self.assertIn("--fix", self.missing(check_setup.check_mcp))
        self.assertEqual(read_bytes(self.at(".mcp.json")), before)
        self.assertIn("playwright-mobile", self.ready(check_setup.check_mcp, fix=True))
        now = load(self.at(".mcp.json"))
        self.assertEqual(now["extra"], 1)
        chrome = ["--executable-path", "/opt/chrome"]
        self.assertEqual(now["mcpServers"], {
            "playwright": own, "mine": {"command": "x"}, **{name: {"command": "npx", "args": ALONE["args"] + chrome} for name in ("playwright-2", "playwright-3", "playwright-4")},
            "playwright-mobile": {"command": "npx", "args": MOBILE["args"] + chrome}})

    def test_browsers_that_run_together_do_not_share_a_login(self):
        """同時跑的幾個瀏覽器沒有 --isolated，會搶同一份瀏覽器資料；只有平常用的 playwright 可以留著登入。"""
        for name in ("playwright-2", "playwright-3", "playwright-4", "playwright-mobile"):
            with self.subTest(name):
                servers = {each: dict(server) for each, server in EXAMPLE["mcpServers"].items()}
                servers[name] = {"command": "npx", "args": ["mine", "--device", "iPhone 13"], "env": {"A": "1"}}
                write_json(self.at(".mcp.json"), {"mcpServers": servers})
                about, how = check_setup.check_mcp(self.root, False)
                self.assertEqual((name in about, "--isolated" in about, "--fix" in how), (True, True, True))
                self.assertIn("再開一次", self.ready(check_setup.check_mcp, fix=True))
                servers[name]["args"] = ["mine", "--device", "iPhone 13", "--isolated"]
                self.assertEqual(load(self.at(".mcp.json")), {"mcpServers": servers})
                self.assertNotIn("再開一次", self.ready(check_setup.check_mcp))

    def test_a_server_without_arguments(self):
        servers = {**EXAMPLE["mcpServers"], "playwright": {"command": "x"}, "playwright-2": {"command": "x"}}
        write_json(self.at(".mcp.json"), {"mcpServers": servers})
        self.missing(check_setup.check_mcp)
        self.ready(check_setup.check_mcp, fix=True)
        now = load(self.at(".mcp.json"))["mcpServers"]
        self.assertEqual((now["playwright"], now["playwright-2"]), ({"command": "x"}, {"command": "x", "args": ["--isolated"]}))

    def test_the_browsers_are_the_ones_the_tests_use(self):
        import runs
        self.assertEqual(check_setup.SERVERS, (*runs.BROWSERS, "playwright-mobile"))

    def test_mcp_that_cannot_be_read_is_left_alone(self):
        for text in ("{", "[]", "{}", '{"mcpServers": []}', '{"mcpServers": {"playwright-2": 1}}'):
            with self.subTest(text):
                write_text(self.at(".mcp.json"), text)
                self.missing(check_setup.check_mcp, fix=True)
                self.assertEqual(read_text(self.at(".mcp.json")), text)

    def test_the_real_example_has_every_browser(self):
        self.assertLessEqual(set(check_setup.SERVERS), set(check_setup.read_servers(os.path.join(ROOT, ".mcp.json.example"))))

    # ---- 設定檔

    def test_settings_do_not_have_to_be_filled_by_hand(self):
        """沒有填不算缺：第一次執行時 AI 會問，再寫進去。什麼都不建立。"""
        site = "".join(line for line in GOOD_ENV.splitlines(True) if not line.startswith("TEMPLATE_"))
        for name, files in (("nothing", {}), ("only_a_site", {".env.甲站": site}), ("a_site_that_is_wrong", {".env": GOOD_ENV.replace("dev-demo-admin", "demo-admin")}),
                            ("only_templates", {".env": GOOD_ENV.replace(site.split("TEST")[0], "").replace("TEST_ACCOUNTS=member01,agent01\n", "")})):
            with self.subTest(name):
                for file, text in files.items():
                    write_text(self.at(file), text)
                before = sorted(os.listdir(self.root))
                for fix in (False, True):
                    self.assertIn("第一次執行 /test-checklist 時會問，不用自己填", self.ready(check_setup.check_env, fix))
                self.assertEqual(sorted(os.listdir(self.root)), before)
                for file in files:
                    os.remove(self.at(file))

    def test_settings_that_are_ready(self):
        write_text(self.at(".env"), GOOD_ENV)
        self.assertRegex(self.ready(check_setup.check_env, fix=True), "公版.*1 站")
        self.assertEqual(read_text(self.at(".env")), GOOD_ENV)

    def test_values_in_the_settings_are_never_shown(self):
        write_text(self.at(".env"), GOOD_ENV.replace("dev-demo.example.com", "hunter2").replace("BOOKTMPL0001", "BOOKTMPL0001 hunter2"))
        self.assertNotIn("hunter2", " ".join(filter(None, check_setup.check_env(self.root, False))))

    def test_settings_cannot_be_read_with_an_old_python(self):
        """這時該做的是換 Python（另一項會說），這一項不能當掉。"""
        for printed in (b'{"ok":false,"problems":["x"]}\n', b""):
            with self.subTest(printed), mock.patch.object(check_setup.subprocess, "run", return_value=subprocess.CompletedProcess([], 2, stdout=printed)):
                self.assertIn("第一次執行", self.ready(check_setup.check_env))

    # ---- 進版前的掃描

    def test_hooks_are_turned_on_only_when_asked(self):
        subprocess.run(["git", "init", "-q", self.root], check=True)
        self.missing(check_setup.check_hooks)
        self.missing(check_setup.check_hooks)
        self.ready(check_setup.check_hooks, fix=True)
        self.ready(check_setup.check_hooks)

    def test_hooks_outside_a_git_folder(self):
        with mock.patch.dict(os.environ, {"GIT_CEILING_DIRECTORIES": os.path.dirname(self.root), "GIT_CONFIG_GLOBAL": self.at("none")}):
            self.missing(check_setup.check_hooks, fix=True)

    # ---- 整支程式

    def said(self, results, *arguments):
        """各項檢查的結果是 results 時，程式印的字與退出碼。"""
        seen = []
        checks = [lambda root, fix, each=each: seen.append(fix) or each for each in results]
        out = io.StringIO()
        out.reconfigure = lambda **kw: None
        with mock.patch.object(check_setup, "CHECKS", checks), mock.patch.object(sys, "stdout", out):
            code = check_setup.main(list(arguments))
        return code, out.getvalue(), seen

    def test_exit_code_and_next_step(self):
        code, text, seen = self.said([("甲", None), ("乙", None)])
        self.assertEqual((code, seen), (0, [False, False]))
        self.assertTrue(text.rstrip().endswith("輸入 /test-checklist"), text)
        code, text, seen = self.said([("甲", None), ("乙", "這樣補"), ("丙", "那樣補")], "--fix")
        self.assertEqual((code, seen), (1, [True, True, True]))
        self.assertIn("還缺 2 項", text)
        self.assertIn("這樣補", text)
        self.assertNotIn("輸入 /test-checklist", text)

    def test_unknown_argument_checks_nothing(self):
        for arguments in (["--fxi"], ["--fix", "x"]):
            with self.subTest(arguments):
                code, text, seen = self.said([("甲", None)], *arguments)
                self.assertEqual((code, seen), (1, []))
                self.assertIn("用法", text)


if __name__ == "__main__":
    unittest.main()
