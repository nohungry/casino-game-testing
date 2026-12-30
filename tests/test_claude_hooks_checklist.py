# -*- coding: utf-8 -*-
"""scripts/claude-hooks/checklist-remind.py：開始對話時，提醒按清單測試還沒改回的後台設定。照 Claude Code 的方式，真的用標準輸入執行。

站點全部是編造的。紀錄由 settings.py 自己寫，不在這裡手寫紀錄行：格式改了這裡會跟著失敗，不會變成「讀不懂，所以沒有提醒」而照樣通過。
"""
import os, sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from checklist_samples import *  # noqa: E402,F403
import common  # noqa: E402
import settings  # noqa: E402
import test_checklist_settings as samples  # noqa: E402

HOOKS = os.path.join(ROOT, "scripts", "claude-hooks")


def run_hook(path, given, home):
    """照 Claude Code 的方式執行一個 hook；given 是標準輸入（字典或位元組）。回傳它印的 JSON，什麼都沒印是 None。"""
    text = given if isinstance(given, bytes) else json.dumps(given, ensure_ascii=False).encode("utf-8")
    env = {**os.environ, "CHECKLIST_HOME": home, "PYTHONUTF8": "0"}
    p = subprocess.run([sys.executable, path], input=text, capture_output=True, env=env)
    if p.returncode or p.stderr:
        raise AssertionError((p.returncode, p.stderr.decode("utf-8", "replace")))
    return json.loads(p.stdout) if p.stdout.strip() else None


class RemindTest(unittest.TestCase):
    """checklist-remind.py：在另一個資料夾裡執行，不讀這個 repo 的 reports/。"""

    def setUp(self):
        self.root, self.home = temp_dir(self), temp_dir(self)
        self.reports = os.path.join(self.root, "reports")
        self.hook = os.path.join(self.root, "scripts", "claude-hooks", "checklist-remind.py")
        os.makedirs(os.path.dirname(self.hook))
        shutil.copy(os.path.join(HOOKS, "checklist-remind.py"), self.hook)

    def with_programs(self):
        shutil.copytree(os.path.join(ROOT, "scripts"), os.path.join(self.root, "scripts"), dirs_exist_ok=True, ignore=shutil.ignore_patterns("__pycache__"))

    def said(self, source="startup"):
        """hook 給使用者與 Claude 看的文字；什麼都沒印是 None。"""
        found = run_hook(self.hook, {"source": source}, self.home)
        if found is None:
            return None
        self.assertEqual((found["hookSpecificOutput"]["hookEventName"], found["hookSpecificOutput"]["additionalContext"]), ("SessionStart", found["systemMessage"]))
        return found["systemMessage"]

    def record(self, session, action, *args, stdin=None):
        """用 settings.py 記一筆或結案；計畫當成確認過。"""
        with mock.patch("settings.not_approved", lambda session: {}), mock.patch("settings.REPORTS", self.reports):
            r = call("settings.py", action, "--session", session, *args, stdin=stdin, home=self.home)
        self.assertEqual(r.returncode, 0, r.stderr)

    def test_nothing_was_changed(self):
        self.with_programs()
        self.assertIsNone(self.said())
        os.makedirs(os.path.join(self.reports, "checklist-empty"))
        self.assertIsNone(self.said())

    def test_listed_until_it_is_put_back(self):
        self.with_programs()
        session = samples.bare(self.reports, "checklist-x")
        self.record(session, "open", *samples.HOSTS, "--file", samples.request(self, session))
        for where in ("in both journals", "only in the folder under reports"):
            with self.subTest(where):
                text = self.said()
                self.assertIn(f"示範站（{common.absolute(session)}）", text)
                self.assertIn(f"T1 S1 {samples.PAGE}（member01）：禁止下注「off」→「on」", text)
                self.assertIn("還沒改回", text)
            if os.path.exists(os.path.join(self.home, settings.JOURNAL)):
                os.remove(os.path.join(self.home, settings.JOURNAL))
        self.record(session, "close", "--id", "T1", "--shot", evidence(session))
        self.assertIsNone(self.said())  # 同一筆改回以後就不再提醒

    def test_folder_that_is_gone_is_still_listed(self):
        """清掉 reports/ 以後，共用日誌還記得。"""
        self.with_programs()
        session = samples.bare(self.reports, "checklist-x")
        self.record(session, "open", *samples.HOSTS, "--file", samples.request(self, session, setting="S2"))
        shutil.rmtree(self.reports)
        text = self.said("resume")
        self.assertTrue("T1 S2" in text and "已經不在" in text and "準備用的" in text, text)
        self.record(session, "close", "--id", "T1", "--left", stdin="我自己改回了")
        self.assertIsNone(self.said("resume"))

    def test_programs_cannot_run(self):
        """看不到的時候要說看不到，不能當成沒有要提醒的。"""
        self.assertIn("settings.py remind", self.said())  # 沒有那支程式
        self.with_programs()
        os.makedirs(os.path.join(self.home, settings.JOURNAL))  # 紀錄檔的位置是一個資料夾，讀不了
        text = self.said()
        self.assertTrue("看不到" in text and "settings.py remind" in text, text)


if __name__ == "__main__":
    unittest.main()
