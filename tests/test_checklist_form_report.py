# -*- coding: utf-8 -*-
"""form_report.py：看到的問題登記到哪裡、結果填了哪些，報告裡都看得到；還沒做的不會讓人以為做完了。資料全部是編造的。"""

import os, sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from checklist_ledger import *  # noqa: E402,F403
from form_report import BugReport, FillReport  # noqa: E402
import bug_records  # noqa: E402
import common  # noqa: E402
import sheet_layout  # noqa: E402


class Bugs(Finished):
    """看到的問題登記到哪裡。"""

    def bugs(self, action, *args, stdin=None):
        r = call("bugs.py", action, "--session", self.session, *args, stdin=stdin, home=self.home)
        self.assertEqual(r.returncode, 0, r.stderr)
        return last_json(r)

    def test_nothing_seen(self):
        text = self.report()
        self.assertEqual((line(text, "Bug"), section(text, "Bug")), ("Bug：目前沒有看到", ""))

    def test_what_the_tester_has_to_decide(self):
        path = os.path.join(temp_dir(self), "finding.json")
        write_json(path, {"provider": "甲", "game": "G1", "place": "規則頁", "seen": "倍率寫錯", "shots": [evidence(self.session)]})
        key = self.bugs("finding", "--file", path)["key"]
        text = self.report()
        self.assertEqual(line(text, "Bug"), "Bug：待測試人員決定 1 筆")
        self.assertEqual(section(text, "Bug"), "- 規則頁：要請測試人員決定；示範站 G1：不屬於任何項目；倍率寫錯")
        self.bugs("decide", "--key", key, "--register", "no", stdin="這是遊戲商的規則")
        text = self.report()
        self.assertEqual(line(text, "Bug"), "Bug：不登記 1 筆")
        self.assertIn("- Bug「規則頁」：不登記「這是遊戲商的規則」", section(text, "測試人員的裁決"))

    def test_a_failure_that_has_to_be_seen_again(self):
        self.assertEqual(add_row(self, self.session, "遊戲入口圖#1", target={"game": "G1", "entrance": None}, verdict="fail").returncode, 0)
        self.assertEqual(line(self.report(), "Bug"), "Bug：還要再測或複查 1 筆")

    def test_records_that_cannot_be_used(self):
        """計畫的範圍在確認後改過、紀錄壞了：不能說沒有看到。"""
        rewrite(self.session, lambda plan: edit(CASE, needs=["look", "activity"])(plan["entries"]), "plan.json")
        self.assertEqual(line(self.report(), "Bug"), "Bug：這一站的結果現在不能用，看到的問題沒有算進來")
        self.start_again()
        write_text(os.path.join(self.session, "bugs.jsonl"), "{壞掉\n")
        self.assertRegex(line(self.report(), "Bug"), r"\ABug：讀不到登記的紀錄（bugs.jsonl 第 1 行讀不出來")


class BugsOfOtherSitesAndProviders(unittest.TestCase):
    """好幾站、好幾間遊戲商一起登記 Bug 時，一份報告裡寫的是哪一站看到的、誰說的話。資料直接給，不經過 bugs.py。"""

    SITES = [SimpleNamespace(label="示範站", session="first"), SimpleNamespace(label="乙站", session="second")]

    def report(self, found, decided=()):
        with mock.patch("form_report.bugs.about", return_value=found), mock.patch("form_report.read_log", return_value=list(decided)), \
                mock.patch("form_report.runs.sites_of", return_value=self.SITES):
            return BugReport("first", "甲", "示範站", usable=True)

    @staticmethod
    def bug(sites, **over):
        seen = [{"site": site, "target": "G1", "text": "圖破了", "shots": [], "why": None} for site in sites]
        return {"key": "甲:case/1", "label": "case 1 入口", "state": "registered", "why": "第 4 號", "games": ["G1"], "sites": list(sites), "other_sites": {}, "seen": seen,
                "changed": [], **over}

    def test_a_bug_seen_on_another_site_names_the_sites(self):
        """別站也看到的，連站點一起寫；只有這一站看到的不用。"""
        self.assertEqual(self.report([self.bug(["示範站", "乙站"])]).lines(), ["Case 1 入口（示範站、乙站、G1）：已經登記；第 4 號"])
        self.assertEqual(self.report([self.bug(["乙站"])]).lines(), ["Case 1 入口（乙站、G1）：已經登記；第 4 號"])
        self.assertEqual(self.report([self.bug(["示範站"])]).lines(), ["Case 1 入口（G1）：已經登記；第 4 號"])

    def test_what_the_tester_said_about_another_provider_stays_out(self):
        """Bug 的紀錄是各間遊戲商一起的：別間遊戲商的原話不寫在這一份。"""
        said = [{"type": "decided", "key": "甲:case/1", "register": False, "quote": "這是甲的規則"}, {"type": "decided", "key": "乙:case/1", "register": True, "quote": "乙的要登記"},
                {"type": "written", "key": "甲:case/1", "way": "text", "quote": "不是原話"}]
        self.assertEqual(self.report([self.bug(["示範站"])], said).decisions(), ["Bug「Case 1 入口」：不登記「這是甲的規則」"])

    def test_a_bug_the_tester_deleted(self):
        """測試人員從表單刪掉的要列出來；不算已登記，也不算還要做的。"""
        why = "第 5 號，2026-12-31 10:00:00 讀的表單上已經沒有"
        found = self.report([self.bug(["示範站"]), self.bug(["示範站"], key="甲:case/2", label="case 2 列表", state="removed", why=why)])
        self.assertEqual((found.total(), found.lines()[1]), ("Bug：已登記 1 筆、測試人員刪除 1 筆", f"Case 2 列表（G1）：測試人員刪除；{why}"))

    def test_every_state_is_counted_once(self):
        """開頭那一行沒有算到的狀態，會讓人以為沒有那幾筆。"""
        self.assertEqual(sorted(state for states in BugReport.WORDS.values() for state in states), sorted(bug_records.STATES))

    def test_a_bug_to_decide_shows_what_was_seen_once(self):
        """要測試人員決定的附上看到什麼，同樣的字只寫一次；其他狀態不附。"""
        asked = self.bug(["示範站", "乙站"], state="ask", why="示範站 G1：複查看到的不同")
        self.assertEqual(self.report([asked]).lines(), ["Case 1 入口（示範站、乙站、G1）：要請測試人員決定；示範站 G1：複查看到的不同；圖破了"])


def tab(**over):
    """fill.progress() 裡的一個分頁。"""
    return {"provider": "甲", "tab": "電子遊戲", "read_at": "2026-12-28 12:00:00", "filled": 7, "to_write": 0, "conflicts": [], "by_others": [], "no_result": [], "hidden": [], **over}


def cell(label, why):
    return {"id": label, "label": label, "why": why}


class Filled(unittest.TestCase):
    """結果填了哪些。"""

    RECORDS = {"tab": "投注紀錄", "read_at": "2026-12-28 13:00:00", "filled": 3, "conflicts": []}  # fill.progress() 的 records

    def about(self, *tabs, records=None, problems=(), **more):
        found = FillReport({"tabs": list(tabs), "records": records, "problems": list(problems), **more}, "甲")
        return found.total(), found.details()

    def test_nothing_written_yet(self):
        self.assertEqual(self.about(problems=["分頁還沒補好"]), ("填表：還看不出填了哪些；還不能比的見「表單」", [("還不能比的", ["分頁還沒補好"])]))
        self.assertEqual(self.about(tab(provider="乙"))[0], "填表：還看不出填了哪些")

    def test_one_tab_cannot_be_compared(self):
        self.assertEqual(self.about(tab(), problems=["「測試案例-甲」分頁：找不到表頭"])[0], "填表：已經填好 7 格；還不能比的見「表單」")

    def test_everything_written(self):
        self.assertEqual(self.about(tab()), ("填表：已經填好 7 格", [("「電子遊戲」（2026-12-28 12:00:00 讀的）：已經填好 7 格、還要寫 0 格", [])]))

    def test_cells_that_were_not_written(self):
        """每一種都算進開頭那一行，也說是哪幾項、為什麼；沒有結果的只算格數，「沒測」那裡已經有。"""
        left = tab(to_write=2, no_result=[cell("動畫", "沒測")], conflicts=[cell("case 1 入口", "D5 已經寫「FAIL」"), cell("case 2 列表", "D5 已經寫「FAIL」")],
                   hidden=[cell("名稱", "在隱藏的列")], by_others=[cell("金額", "D9 已經寫「?」；沒測")])
        total, details = self.about(tab(), left)
        self.assertEqual(total, "填表：已經填好 14 格、還要寫 2 格、還沒有結果 1 格、還沒有結果但有別人寫的字 1 格、要測試人員看過才能寫 2 格、在隱藏的列而沒有填 1 格")
        self.assertEqual(details[1][1], ["沒有寫，要請測試人員看過：D5 已經寫「FAIL」：Case 1 入口、Case 2 列表", "沒有填：在隱藏的列：名稱", "沒有結果，表單上的字不是程式寫的，沒有動：D9 已經寫「?」；沒測：金額"])

    def test_bet_records(self):
        """投注紀錄的每一列是 AI 給的，程式沒有存：只說這一站寫過的列還在不在，並寫明還有幾列沒寫看不出來。"""
        heading = "「投注紀錄」（2026-12-28 13:00:00 讀的），全部遊戲商：這一站寫過的列有 3 列還是寫的內容；還有幾列沒寫，這裡看不出來"
        self.assertEqual(self.about(tab(), records=self.RECORDS)[1][1:], [(heading, [])])
        changed = [{"row": "member01 遊戲一", "why": "E9（總投注額）寫的是「30」，現在是「35」"}]
        self.assertEqual(self.about(tab(), records={**self.RECORDS, "conflicts": changed})[1][1:],
                         [(heading, ["寫過以後被改掉，沒有再動：member01 遊戲一：E9（總投注額）寫的是「30」，現在是「35」"])])
        self.assertEqual(self.about(tab(), records=None)[1][1:], [])  # 沒有投注紀錄分頁、或還不能比

    def test_reminders_from_filling_are_listed(self):
        """填表時只提醒、不停下的事（統計不符這類）要看得到；沒有就不寫，舊的進度沒有這個鍵也不會出錯。"""
        notes = ["「電子遊戲」分頁的統計跟算出來的不同：已測試 寫 7，算出來是 6"]
        self.assertEqual(self.about(tab(), notes=notes, problems=["分頁還沒補好"])[1][1:], [("填表時的提醒", notes), ("還不能比的", ["分頁還沒補好"])])
        self.assertEqual(self.about(tab(), notes=[])[1][1:], [])
        self.assertEqual(self.about(tab())[1][1:], [])


class NotFilledYet(Finished):
    def test_the_report_says_so(self):
        text = self.report()
        self.assertEqual(line(text, "填表"), "填表：還看不出填了哪些；還不能比的見「表單」")
        self.assertIn("- 還不能比的：\n  - 表單的分頁與欄位還沒有補好", section(text, "表單"))
        self.assertNotIn("接受「", text)

    def test_what_the_tester_said_about_the_form_is_quoted(self):
        """只列測試人員說過話的；核對相同的批次沒有原話。"""
        os.makedirs(os.path.join(self.session, "fill"), exist_ok=True)
        self.addCleanup(shutil.rmtree, os.path.join(self.session, "fill"))
        write_json(os.path.join(self.session, "fill", "layout.json"), {**sheet_layout.NEW_STATE, "accepted": [{"at": "2026-12-28 12:00:00", "differences": ["「Buglist」不見了"], "quote": "我刪的"}]})
        for n, quote, differences in ((1, None, []), (2, "這格我改的", ["D5：應該是「PASS」", "D6：不是這一批要寫的格子"])):
            common.append_jsonl(os.path.join(self.session, "fill", "log.jsonl"), {"batch": n, "quote": quote, "differences": differences})
        said = section(self.report(), "測試人員的裁決").splitlines()[-5:]
        self.assertEqual(said, ["- 表單跟應該的樣子不同（補分頁與欄位時）：接受「我刪的」：", "  - 「Buglist」不見了",
                                "- 表單跟應該的樣子不同（寫完第 2 批以後）：接受「這格我改的」：", "  - D5：應該是「PASS」", "  - D6：不是這一批要寫的格子"])


if __name__ == "__main__":
    unittest.main()
