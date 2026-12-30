# -*- coding: utf-8 -*-
"""狀態與報告的測試共用的樣本：看畫面的項目都測完、也複查完的測試階段，以及讀出狀態與報告的小工具（不是測試模組）。

資料全部是編造的。結果列都是 AI 寫的那一種（checks_append.py row）；沒有下注、注單的紀錄檔。
"""
import contextlib

from checklist_samples import *  # noqa: F401,F403
import plan_approve
import status
import summary

ANIM, CASE = "電子/測試內容/遊戲動畫#1", "case/2"
MAIN = ("G1", "G2", "G3", "G4", "G5")


@contextlib.contextmanager
def judged(rows):
    """這段期間，checks_validate 算出來的結果列改成這樣：{編號: {欄位: 值}}。用來組出要有很多真的紀錄才會出現的結果。"""
    validate = status.checks_validate.validate

    def changed(*args):
        result = validate(*args)
        for row in result["rows"]:
            row.update(rows.get(row["seq"], {}))
        return result

    with mock.patch("status.checks_validate.validate", changed):
        yield


def state_now(session, home, provider="甲", rows=None):
    """status.json 裡一間遊戲商的內容；rows 是要改的結果列（見 judged）。"""
    with env_home(home), judged(rows or {}):
        return status.build(session)["providers"][provider]


def report_now(session, home, provider="甲", rows=None):
    """一間遊戲商的報告；其他同 state_now。"""
    with env_home(home), judged(rows or {}):
        return summary.reports(session)[1][summary.file_name(provider)]


def section(text, heading):
    """報告的一個章節；沒有就是空字串。"""
    return next((part.split("\n\n", 1)[1].strip("\n") for part in text.split("## ")[1:] if part.startswith(heading)), "")


def line(text, start):
    """第一行這樣開頭的，去掉前面的符號。"""
    return next((each[2:] for each in text.splitlines() if each.startswith(f"- {start}")), None)


class Finished(unittest.TestCase):
    """看畫面的項目都測完、也複查完的測試階段；每個測試開始時回到剛測完的樣子。"""

    SESSION, PROVIDER = LOOK_ONLY, "甲"
    ENTRIES, NOT_TESTED = staticmethod(lambda entries: entries), ()  # 計畫的項目怎麼改；先不測的項目
    LOGS = ("findings.jsonl", "bugs.jsonl", "plan-changes.jsonl", "settings-journal.jsonl")  # 測試裡寫的紀錄，每個測試開始前清掉

    @classmethod
    def setUpClass(cls):
        owner = unittest.TestCase()
        cls.addClassCleanup(owner.doCleanups)
        cls.session, cls.home = std_session(owner, **cls.SESSION)
        mk_plan(cls.session, entries=cls.ENTRIES)
        approve(owner, cls.session, cls.home)
        fill_all(owner, cls.session, skip=cls.NOT_TESTED)
        review_all(owner, cls.session)
        cls.saved = {name: read_text(os.path.join(cls.session, name)) for name in ("checks.jsonl", "plan.json", plan_approve.RECORD, plan_approve.APPROVED)}

    def setUp(self):
        for folder in (self.session, self.home):  # 設定的紀錄在共用資料夾也有一份
            for name in self.LOGS:
                if os.path.exists(os.path.join(folder, name)):
                    os.remove(os.path.join(folder, name))
        self.start_again()

    def start_again(self):
        """結果列、計畫與它的確認紀錄回到剛測完的樣子。"""
        for name, text in self.saved.items():
            write_text(os.path.join(self.session, name), text)

    def now(self, **kw):
        return state_now(self.session, self.home, self.PROVIDER, **kw)

    def report(self, **kw):
        text = report_now(self.session, self.home, self.PROVIDER, **kw)
        self.assertNotIn("None", text)  # 沒有值的不能印出來
        return text

    def assert_complete(self, **kw):
        found = self.now(**kw)
        self.assertEqual((found["completion"], found["can_do"]), ("complete", 0), found["reasons"])
        return found
