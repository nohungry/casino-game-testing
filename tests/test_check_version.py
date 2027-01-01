# -*- coding: utf-8 -*-
"""scripts/check_version.py 測試。

用真的 git 與這台電腦上的資料夾代替 GitHub：上面有新的更新時，一定要說不是最新；查不到時不能說是最新。
它說的更新做法，照做以後要真的是最新，而且不會蓋掉自己改過的檔案。它自己不改任何檔案。
"""
import os, sys
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from checklist_samples import *  # noqa: E402,F403
import socket
import threading
from http.server import BaseHTTPRequestHandler, HTTPServer

sys.path.insert(0, os.path.join(ROOT, "scripts"))
import check_version  # noqa: E402

PROGRAM = os.path.join("scripts", "check_version.py")
ALONE = {"GIT_CONFIG_GLOBAL": os.devnull, "GIT_CONFIG_NOSYSTEM": "1"}  # 不受這台電腦的 git 設定影響
WHO = ["-c", "user.name=t", "-c", "user.email=t@example.com"]


def remove(folder):
    """git 的檔案是唯讀的，Windows 要先改成可以寫才刪得掉。"""
    def writable(function, path, error):
        with contextlib.suppress(OSError):
            os.chmod(path, 0o700)
            function(path)
    shutil.rmtree(folder, onexc=writable)


class Repositories(unittest.TestCase):
    """hub 代替 GitHub，maker 是做工具的人的電腦，tester 是測試人員的電腦。"""

    @classmethod
    def setUpClass(cls):
        cls.template = tempfile.mkdtemp()
        cls.addClassCleanup(remove, cls.template)
        with mock.patch.dict(os.environ, ALONE):
            hub, maker = os.path.join(cls.template, "hub"), os.path.join(cls.template, "maker")
            cls.git(cls.template, "init", "-q", "--bare", "-b", "main", hub)
            cls.git(cls.template, "clone", "-q", hub, maker)
            write_text(os.path.join(maker, "tool.md"), "第一版\n")
            write_text(os.path.join(maker, "other.md"), "沒有改過\n")
            os.makedirs(os.path.join(maker, "scripts"))
            shutil.copyfile(os.path.join(ROOT, PROGRAM), os.path.join(maker, PROGRAM))
            cls.git(maker, "add", ".")
            cls.git(maker, "commit", "-q", "-m", "第一版")
            cls.git(maker, "push", "-q", "origin", "HEAD:main")

    @staticmethod
    def git(folder, *arguments, ok=True):
        done = subprocess.run(["git", *WHO, *arguments], cwd=folder, capture_output=True, encoding="utf-8")
        if ok and done.returncode:
            raise AssertionError((arguments, done.stderr))
        return done.stdout.strip() if ok else done.returncode

    def setUp(self):
        self.enterContext(mock.patch.dict(os.environ, ALONE))
        self.top = tempfile.mkdtemp()
        self.addCleanup(remove, self.top)
        for name in ("hub", "maker"):
            shutil.copytree(os.path.join(self.template, name), os.path.join(self.top, name))
        self.hub, self.maker, self.tester = (os.path.join(self.top, name) for name in ("hub", "maker", "tester"))
        self.git(self.maker, "remote", "set-url", "origin", self.hub)
        self.git(self.top, "clone", "-q", self.hub, self.tester)

    def publish(self, *versions, branch="main", name="tool.md"):
        """做工具的人上傳幾個更新，一個版本一個。"""
        for version in versions:
            write_text(os.path.join(self.maker, name), version + "\n")
            self.git(self.maker, "add", name)
            self.git(self.maker, "commit", "-q", "-m", version)
        self.git(self.maker, "push", "-q", "origin", f"HEAD:refs/heads/{branch}")

    def look(self, **options):
        """檢查一次；順便確認它沒有改到任何檔案，也沒有換分支。"""
        state = lambda: [self.git(self.tester, *each) for each in (["rev-parse", "HEAD"], ["status", "--porcelain"], ["branch", "--show-current"])]  # noqa: E731
        before = state()
        found = check_version.check(self.tester, **options)
        self.assertEqual(state(), before)
        return found

    def newest(self):
        found = self.look()
        self.assertEqual((found["latest"], found["behind"], found["update"], found["say"]), (True, 0, [], None))

    def old(self, behind):
        found = self.look()
        self.assertEqual((found["latest"], found["behind"]), (False, behind))
        self.assertIn(f"差 {behind} 個更新", found["say"])
        return found

    def follow(self, found):
        """照它說的一個一個做，做不下去就停。回傳有沒有全部做完。"""
        self.assertTrue(found["update"])
        return all(self.git(self.tester, *command.split()[1:], ok=False) == 0 for command in found["update"])

    def text(self, name="tool.md"):
        return read_text(os.path.join(self.tester, name)).strip()


class Version(Repositories):
    def test_the_same_as_github_is_the_newest(self):
        self.newest()

    def test_updates_on_github_are_counted_and_can_be_taken(self):
        self.publish("第二版", "第三版")
        write_text(os.path.join(self.tester, "other.md"), "自己改過\n")
        found = self.old(2)
        self.assertIn("要先更新再測，還是用現在的版本測", found["say"])
        self.assertTrue(self.follow(found))
        self.assertEqual((self.text(), self.text("other.md")), ("第三版", "自己改過"))
        self.newest()

    def test_a_file_changed_here_is_not_overwritten(self):
        self.publish("第二版")
        write_text(os.path.join(self.tester, "tool.md"), "自己改過\n")
        self.assertFalse(self.follow(self.old(1)))
        self.assertEqual(self.text(), "自己改過")
        self.old(1)

    def test_changes_not_uploaded_are_no_reason_to_update(self):
        self.commit_here("自己的一版")
        self.newest()

    def commit_here(self, text):
        write_text(os.path.join(self.tester, "tool.md"), text + "\n")
        self.git(self.tester, "commit", "-q", "-a", "-m", text)

    def test_own_changes_and_new_ones_cannot_be_put_together_here(self):
        self.commit_here("自己的一版")
        self.publish("第二版")
        found = self.old(1)
        self.assertEqual(found["update"], [])
        self.assertRegex(found["say"], "不能直接更新.*先用現在的版本測")


class Branches(Repositories):
    """測試人員不一定停在主要的分支。"""

    def setUp(self):
        super().setUp()
        self.publish("分支的版本", branch="work")
        self.git(self.tester, "fetch", "-q")
        self.git(self.tester, "switch", "-q", "work")

    def merge(self):
        """分支合併進主要的分支，用合併的提交，跟 GitHub 的按鈕一樣。"""
        self.git(self.maker, "fetch", "-q")
        self.git(self.maker, "switch", "-q", "--detach", "origin/main")
        self.git(self.maker, "merge", "-q", "--no-ff", "-m", "合併", "origin/work")
        self.git(self.maker, "push", "-q", "origin", "HEAD:main")

    def test_a_branch_ahead_of_main_is_the_newest(self):
        self.newest()

    def test_the_merge_itself_is_not_an_update(self):
        self.merge()
        self.newest()

    def test_updates_of_this_branch(self):
        self.publish("分支的下一版", branch="work")
        self.assertTrue(self.follow(self.old(1)))
        self.assertEqual((self.git(self.tester, "branch", "--show-current"), self.text()), ("work", "分支的下一版"))
        self.newest()

    def test_the_branch_has_another_name_here(self):
        self.git(self.tester, "switch", "-q", "-c", "mine", "--track", "origin/work")
        self.publish("分支的下一版", branch="work")
        self.assertTrue(self.follow(self.old(1)))
        self.assertEqual((self.git(self.tester, "branch", "--show-current"), self.text()), ("mine", "分支的下一版"))

    def test_an_old_branch_goes_to_main(self):
        """分支已經合併，之後的更新只在主要的分支：停在舊的分支，不能說是最新。分支在 GitHub 上刪掉了也一樣。"""
        self.merge()
        self.publish("合併以後的版本")
        for gone in (False, True):
            with self.subTest(gone=gone):
                if gone:
                    self.git(self.tester, "switch", "-q", "work")
                    self.git(self.maker, "push", "-q", "origin", ":work")
                self.assertTrue(self.follow(self.old(1)))
                self.assertEqual((self.git(self.tester, "branch", "--show-current"), self.text()), ("main", "合併以後的版本"))
                self.newest()

    def test_main_was_never_on_this_computer(self):
        """下載時就指定分支的，這台電腦沒有主要的分支，git 也只記得那一個分支。"""
        self.merge()
        self.publish("合併以後的版本")
        for only in ([], ["--single-branch"]):
            with self.subTest(only):
                self.tester = os.path.join(self.top, "tester" + "-".join(only) + "-b")
                self.git(self.top, "clone", "-q", "-b", "work", *only, self.hub, self.tester)
                self.assertTrue(self.follow(self.old(1)))
                self.assertEqual((self.git(self.tester, "branch", "--show-current"), self.text()), ("main", "合併以後的版本"))
                self.newest()

    def test_a_branch_still_being_worked_on_when_main_moves(self):
        """分支有主要的分支沒有的內容，主要的分支也有新的：要有人合併，測試人員不能自己更新。"""
        self.git(self.maker, "switch", "-q", "--detach", "origin/main")
        self.publish("別人的更新", name="other.md")
        self.assertEqual(self.old(1)["update"], [])

    def test_no_branch_at_all(self):
        self.git(self.tester, "switch", "-q", "--detach", "origin/main")
        self.newest()
        self.git(self.maker, "switch", "-q", "--detach", "origin/main")
        self.publish("第二版")
        self.assertTrue(self.follow(self.old(1)))
        self.assertEqual(self.text(), "第二版")


class Unknown(Repositories):
    """查不到的時候要說出來，不能當成最新；也不能卡住。"""

    def unknown(self, why, folder=None, **options):
        found = check_version.check(folder or self.tester, **options)
        self.assertEqual((found["latest"], found["behind"], found["update"]), (None, None, []))
        self.assertRegex(found["say"], f"查不到.*{why}")

    def test_no_connection(self):
        self.git(self.tester, "remote", "set-url", "origin", os.path.join(self.top, "nothing-here"))
        self.unknown("連不上")

    def test_not_downloaded_with_git(self):
        plain = os.path.join(self.top, "plain")
        os.makedirs(plain)
        self.unknown("不是用 git 下載的", plain)
        inside = os.path.join(self.tester, "copy")  # 放在別的 git 資料夾裡面的，不能拿外面那一個來比
        os.makedirs(inside)
        self.unknown("不是用 git 下載的", inside)

    def test_no_git(self):
        with mock.patch.dict(os.environ, {"PATH": self.top}):
            self.unknown("沒有 git")

    def test_a_server_that_never_answers(self):
        """不能一直等：時間到就停，git 另外開的下載程式也要停掉。"""
        with socket.create_server(("127.0.0.1", 0)) as server:
            self.git(self.tester, "remote", "set-url", "origin", f"http://127.0.0.1:{server.getsockname()[1]}/x")
            began = time.monotonic()
            self.unknown("太久沒有回應", seconds=2)
            self.assertLess(time.monotonic() - began, 15)
            server.settimeout(5)
            connection = server.accept()[0]
            with connection:
                connection.settimeout(10)
                while True:  # 下載程式停了，連線才會斷；還在的話這裡會逾時
                    try:
                        if not connection.recv(4096):
                            break
                    except ConnectionResetError:
                        break

    def test_it_never_asks_for_a_password(self):
        class Private(BaseHTTPRequestHandler):
            def do_GET(self):
                self.send_response(401)
                self.send_header("WWW-Authenticate", 'Basic realm="x"')
                self.end_headers()

            def log_message(self, *arguments):
                pass

        server = HTTPServer(("127.0.0.1", 0), Private)
        self.addCleanup(server.server_close)
        threading.Thread(target=server.serve_forever, daemon=True).start()
        self.addCleanup(server.shutdown)
        asks, asked = os.path.join(self.top, "ask.sh"), os.path.join(self.top, "asked")  # 有人來要密碼，就會有 asked 這個檔案
        write_text(asks, f"#!/bin/sh\necho x > '{asked.replace(os.sep, '/')}'\necho x\n")
        os.chmod(asks, 0o755)
        self.git(self.tester, "remote", "set-url", "origin", f"http://127.0.0.1:{server.server_port}/x")
        with mock.patch.dict(os.environ, {"GIT_ASKPASS": asks}):
            self.git(self.tester, "ls-remote", "origin", ok=False)
            self.assertTrue(os.path.exists(asked))  # 平常的 git 會問
            os.remove(asked)
            self.unknown("連不上")
        self.assertFalse(os.path.exists(asked))


class CommandLine(Repositories):
    def start(self):
        done = subprocess.run([sys.executable, os.path.join(self.tester, PROGRAM)], cwd=self.top, capture_output=True, encoding="utf-8")
        self.assertEqual(done.stderr, "")
        return done.returncode, json.loads(done.stdout.splitlines()[-1])

    def test_exit_codes_and_the_last_line(self):
        self.assertEqual(self.start(), (0, {"latest": True, "behind": 0, "branch": "main", "update": [], "say": None}))
        self.publish("第二版")
        code, found = self.start()
        self.assertEqual((code, found["latest"], found["update"]), (1, False, ["git merge --ff-only origin/main"]))
        self.git(self.tester, "remote", "remove", "origin")
        code, found = self.start()
        self.assertEqual((code, found["latest"]), (2, None))


class EveryTestStartsWithIt(unittest.TestCase):
    """不管誰、哪一台電腦：兩種測試都先檢查版本，才做別的。"""

    COMMAND = "python3 scripts/check_version.py"
    SKILLS = os.path.join(ROOT, ".claude", "skills")

    def test_checklist(self):
        skill = read_text(os.path.join(self.SKILLS, "test-checklist", "SKILL.md"))
        first = skill.split("回覆以前只執行這一行：")[1].split("\n")[0]
        self.assertTrue(first.startswith(f"`{self.COMMAND};"), first)
        commands = skill.split("## 指令\n")[1].split("\n## ")[0]
        self.assertIn(self.COMMAND, commands)  # run 與 retest 也先做

    def test_game_brand(self):
        skill = read_text(os.path.join(self.SKILLS, "test-game-brand", "SKILL.md"))
        self.assertLess(skill.index(self.COMMAND), skill.index("瀏覽器就緒（所有 mode"))

    def test_rule_is_in_claude_md(self):
        self.assertIn(self.COMMAND, read_text(os.path.join(ROOT, "CLAUDE.md")))


if __name__ == "__main__":
    unittest.main()
