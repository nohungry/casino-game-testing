# -*- coding: utf-8 -*-
"""整條流程：從一本表單到三間遊戲商的報告。資料全部是編造的。

EndToEnd 照 .claude/skills/test-checklist/SKILL.md 的順序，每一支程式都用命令列執行，準備樣本的也是。
甲、乙是電子（表單沒有清單，讀公版），丙是捕魚（沒有 test case，全檢表由 csv 讀入）。
每一筆結果都是 AI 看畫面寫的結果列，下注的明細也寫在裡面；沒有下注、注單的紀錄檔，程式不計算也不比對。
複查看到的不同由 AI 重看截圖、用 corrects 更正；改過的後台設定記下來，改回以前報告一直提醒。
"""

import csv
import os, sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from checklist_ledger import *  # noqa: E402,F403


class EndToEnd(unittest.TestCase):
    HOSTS = ("--front-host", "dev-demo.example.com", "--admin-host", "dev-demo-admin.example.com")
    PROVIDERS = {"甲": "電子", "乙": "電子", "丙": "捕魚"}

    def setUp(self):
        self.root, self.home = temp_dir(self), temp_dir(self)
        self.session = None
        # 樣本的小工具平常在同一個行程裡執行程式，這裡改成命令列，編碼與參數才會真的測到
        commands = mock.patch("checklist_samples.call", lambda script, *args, stdin=None, home=None: run(
            script, *args, stdin=stdin, env={"CHECKLIST_HOME": home or self.home}))
        commands.start()
        self.addCleanup(commands.stop)

    # ---- 執行程式 ----

    def go(self, script, *args, **kw):
        folder = ("--session", self.session) if self.session and script != "sheet_capture.py" else ()
        return run(script, *args, *folder, env={"CHECKLIST_HOME": self.home}, **kw)

    def ok(self, script, *args, **kw):
        r = self.go(script, *args, **kw)
        self.assertEqual(r.returncode, 0, r.stdout + r.stderr)
        return last_json(r)

    def capture(self, action, entry, *args, **kw):
        self.ok("sheet_capture.py", action, "--dir", self.raw, "--name", entry["key"], *args, **kw)

    def report(self, provider):
        return read_text(os.path.join(self.session, f"summary-{provider}.md"))

    def status(self, provider):
        return load(self.session, "status.json")["providers"][provider]

    # ---- plan ----

    def start(self):
        env = write_env(self, GOOD_ENV)
        self.session = self.ok("session_init.py", "--env", env, "--book", GOOD_BOOK, "--mode", "regression", "--images", "none", "--root", self.root)["session"]
        an_hour_ago = time.strftime("%Y-%m-%d %H:%M:%S", time.localtime(time.time() - 3600))  # 樣本的截圖時間不會比它早
        rewrite(self.session, lambda content: content.update(created_at=an_hour_ago), "session.json")
        self.raw = os.path.join(self.session, "lists", "raw")
        self.ok("host_check.py", *self.HOSTS)
        self.assertEqual(self.go("host_check.py", "--front-host", "dev-other.example.com", *self.HOSTS[2:]).returncode, 1)

    def choose_tabs(self):
        put_index(self, self.raw, "index-book", "BOOKPROV0001", "表單", [{"name": "Buglist", "gid": "14"}])
        put_index(self, self.raw, "index-template", "BOOKTMPL0001", "公版", TMPL)
        named = [arg for name, type_name in self.PROVIDERS.items() for arg in ("--provider", f"{name}:{type_name}")]
        tabs = self.ok("book_tabs.py", *named)
        self.assertEqual(tabs["to_create"], ["電子遊戲", "捕魚遊戲", "測試案例-甲", "測試案例-乙", "投注紀錄"])
        self.assertEqual((list(tabs["cases"]), tabs["to_compare"]), (["甲", "乙"], []))
        self.to_capture = {entry["key"]: entry for entry in tabs["to_capture"]}
        self.assertEqual(list(self.to_capture), ["checklist-電子", "checklist-捕魚", "cases-甲", "cases-乙"])

    def read_in_pieces(self, entry, rows):
        """瀏覽器讀到的內容分段抄過來；後面的段先送，結尾多一個換行。"""
        text = sheet_payload(rows, book_id=entry["book_id"], gid=entry["gid"])
        pieces = [text[i : i + 100] for i in range(0, len(text), 100)]
        for i, piece in reversed(list(enumerate(pieces))):
            self.capture("piece", entry, "--index", str(i), "--check", check_code(piece), stdin=piece + "\n")
        self.capture("put", entry, "--check", check_code(text), "--reader-check", reader_check(), "--pieces", str(len(pieces)))

    def read_from_csv(self, entry, rows):
        path = os.path.join(self.root, "download.csv")
        with open(path, "w", encoding="utf-8-sig", newline="") as f:
            csv.writer(f).writerows(rows)
        self.capture("put-csv", entry, "--file", path, "--book-id", entry["book_id"], "--gid", entry["gid"])

    def read_lists(self):
        columns = [(name, platform) for name in ("甲", "乙") for platform in ("PC", "MOBILE")]
        self.read_in_pieces(self.to_capture["checklist-電子"], checklist_rows(ITEMS, providers=columns))
        self.read_from_csv(self.to_capture["checklist-捕魚"], checklist_rows(ITEMS, providers=(("丙", "PC"), ("丙", "MOBILE"))))
        for key in ("cases-甲", "cases-乙"):
            entry = self.to_capture[key]
            put_capture(self, self.raw, key, cases_rows(CASES), book_id=entry["book_id"], gid=entry["gid"])
        self.ok("build_snapshot.py")

    def write_plan(self):
        for name in self.PROVIDERS:
            lobby = {"provider": name, "games": [f"G{i}" for i in range(1, 9)], "captured_at": "2026-12-28 10:00:00"}
            write_json(os.path.join(self.session, "evidence", f"games-{name}.json"), lobby)
        self.assertEqual(self.ok("plan_cache.py", "suggest")["known"], {})
        self.plan = mk_plan(self.session, settings=[setting()])  # 計畫列了一筆要改的後台設定
        self.ok("plan_validate.py")

    def confirm_plan(self):
        r = self.go("plan_render.py")
        self.assertEqual(r.returncode, 0, r.stderr)
        for text in (
            "表單沒有、要從公版複製過去的分頁：電子遊戲、捕魚遊戲、測試案例-甲、測試案例-乙、投注紀錄",
            "甲：讀公版，「樣板商」換成「甲」共 3 處",
            "乙：讀公版，「樣板商」換成「乙」共 3 處",
            "捕魚：由 csv 讀入",
            "比對前台顯示的各間遊戲商名稱",
            "比對前台顯示的丙名稱",
        ):
            with self.subTest(text):
                self.assertIn(text, r.stdout)
        self.assertNotIn("{遊戲商}", r.stdout)
        self.ok("plan_approve.py", "approve", *self.HOSTS, stdin="可以\n")
        self.ok("plan_cache.py", "store")
        known = self.ok("plan_cache.py", "suggest")["known"]
        self.assertEqual(set(known), {entry["id"] for entry in self.plan["entries"] if entry["will_test"]})

    # ---- run ----

    def add(self, suffix, code=0, **over):
        r = add_row(self, self.session, suffix, **over)
        self.assertEqual(r.returncode, code, r.stdout + r.stderr)
        return last_json(r)

    BET = {"member": "member01", "game": "G1", "stake": "1.00", "before": "1,000.00", "after": "999.50", "win": "0.50", "bill_no": "N7", "round_no": None,
           "at": "2026-12-29 15:02:11", "note": None}  # AI 從畫面抄下來的一注
    WITH_A_BET = {"looked_at": "G1，最低投注額下一注", "seen": "下注前 1,000.00，投注 1.00，贏分 0.50，結算後 999.50；1000.00−1.00+0.50=999.50，相符",
                  "bets": [BET], "values": {"投注報表總計": "16,424.53"}, "shots": ["結算後"]}

    def check_first_provider(self):
        """只測甲：case 1 未通過兩次，其他通過；case 2 的 G1 另外記了一注。乙、丙一項都沒測。"""
        self.ok("plan_approve.py", "check", *self.HOSTS)
        fill_all(self, self.session, providers=("甲",), skip=("case/1", "case/2"))
        self.add("case/1", provider="甲", verdict="fail")
        self.add("case/1", provider="甲", verdict="fail")
        self.add("case/2", provider="甲", observed=self.WITH_A_BET)
        for game in ("G2", "G3", "G4", "G5"):
            self.add("case/2", provider="甲", target={"game": game, "entrance": None})
        self.add("捕魚/測試內容/廠商名稱#1", code=2, provider="甲")  # 捕魚的項目不能記在電子遊戲商
        self.add("case/2", code=2, provider="甲", observed={"looked_at": "G1", "seen": ""})  # 沒寫看到什麼：寫入時就擋下
        self.assertEqual([name for name in os.listdir(self.session) if name.split(".")[0] in ("bets", "movements", "bills", "captures")], [])  # 沒有下注、注單的紀錄檔

    def before_the_review(self):
        """平常照 AI 寫的算，沒有要等複查的。測試人員說這次也要複查：每一筆要複查過才算，文字比對的也一樣。"""
        self.ok("checks_validate.py")
        self.ok("summary.py")
        self.assertEqual(self.status("甲")["reasons"]["unaudited"], 0)
        self.assertNotIn("## 待複查", self.report("甲"))
        self.ok("audit.py", "on", stdin="這次也要複查")
        self.ok("checks_validate.py")
        self.ok("summary.py")
        found = self.status("甲")
        self.assertEqual(found["counts"]["cases"], {"not_tested": 1, "unaudited": 2})
        self.assertEqual(found["counts"]["checklist"], {"not_tested": 1, "unaudited": 4})
        self.assertIn("## 待複查", self.report("甲"))

    def review(self):
        """分成兩包：case 1 的第二次觀測在第二包。每一筆都要複查。"""
        rows = {row["seq"]: row for row in jsonl(self.session, "checks.jsonl")}
        self.assertEqual([self.review_package(rows) for _ in range(2)], [(len(rows) - 1, 1, 1), (1, 0, 0)])
        self.assertIsNone(self.ok("audit.py", "prepare")["package"])

    def review_package(self, rows):
        """複查一包，回傳真的項目幾筆、還剩幾筆、看法不同幾筆。代理只看截圖與項目的文字；它對 case 2 的 G3 看法不同。"""
        prepared = self.ok("audit.py", "prepare")
        folder = os.path.join(self.session, "audit", f"package-{prepared['package']}")
        entries, key = load(folder, "package.json")["entries"], load(self.session, "audit", f".key-{prepared['package']}.json")
        self.assertEqual(len(key["planted"]), min(2, len(key["real"])))
        readings = []
        for entry in entries:
            audit_id, real = entry["audit_id"], key["real"].get(entry["audit_id"])
            self.assertEqual((entry["provider"], re.findall("樣板商|{遊戲商}", json.dumps(entry, ensure_ascii=False))), ("甲", []))
            shown = [read_bytes(os.path.join(folder, name)) for name in entry["files"]]
            if real:
                row = rows[real["seq"]]
                self.assertEqual(shown, [read_bytes(os.path.join(self.session, file["path"])) for file in row["evidence"]])
                self.assertEqual(real["expected"], row["observed"].get("answer", row["verdict"]))
                # 複查代理拿到 AI 抄下來的數字自己再算一次，但看不到 AI 寫的看法
                bets = row["observed"].get("bets")
                self.assertEqual(entry["numbers"]["bets"], bets and [{key: value for key, value in bet.items() if key != "note"} for bet in bets])
                self.assertEqual((entry["numbers"]["values"], entry["captions"]), (row["observed"].get("values"), row["observed"].get("shots")))
                self.assertNotIn("相符", json.dumps(entry, ensure_ascii=False))
            differs = real and (rows[real["seq"]]["item_id"], entry["target"]["game"]) == ("case/2", "G3")
            reading = "fail" if differs else real["expected"] if real else "cannot_judge"
            readings.append({"audit_id": audit_id, "reading": reading, "seen": "圖是別款的" if differs else "看到…", "reason": ""})
        write_json(os.path.join(folder, "readings.json"), readings)
        compared = self.ok("audit.py", "compare", "--package", str(prepared["package"]))
        self.assertEqual(compared["agree"] + compared["disagree"], len(key["real"]))
        return len(key["real"]), prepared["left"], compared["disagree"]

    def check_reports(self):
        self.assertEqual(self.ok("summary.py")["files"], ["summary-甲.md", "summary-乙.md", "summary-丙.md"])
        first, second, third = map(self.status, self.PROVIDERS)
        self.assertEqual([each["completion"] for each in (first, second, third)], ["incomplete"] * 3)
        self.assertEqual(first["counts"]["checklist"], {"fail": 1, "pass": 2, "not_tested": 2})
        self.assertEqual(first["counts"]["cases"], {"fail": 1, "not_tested": 2})
        # 複查看到的不同不問測試人員：算沒測，不用重測，等 AI 重看截圖更正
        self.assertNotIn("## 待人工確認", self.report("甲"))
        self.assertIn("圖是別款的", section(self.report("甲"), "沒測"))
        self.assertEqual([(found["to_test"], found["to_correct"]) for found in (first["cases"]["case/2"],)], [([], ["G3"])])
        self.assertEqual(re.findall(r"(?m)^## (.+)$", self.report("甲"))[-2:], ["這次沒有涵蓋", "每一項的結果"])
        self.assertIn("每一項通不通過與金額都由 AI 看畫面判定，程式沒有另外計算或比對", section(self.report("甲"), "這次沒有涵蓋"))
        self.assertIn("第 1 注：會員 member01、遊戲 G1、投注 1.00、下注前 1,000.00、結算後 999.50、贏分 0.50、注單號 N7、時間 2026-12-29 15:02:11；讀到：投注報表總計 16,424.53（evidence/",
                      section(self.report("甲"), "每一項的結果"))
        states = {item["state"] for part in ("checklist", "cases", "prechecks") for item in second[part].values()}
        self.assertEqual(states, {"not_tested"})
        self.assertEqual((set(third["counts"]["checklist"]), third["counts"]["cases"]), ({"not_tested"}, {}))

        self.assertIn("Case 1 遊戲入口／遊戲商入口／電腦版：看甲的遊戲商入口", self.report("甲"))
        self.assertIn("廠商入口圖", self.report("甲"))
        self.assertIn("Case 1 遊戲入口／遊戲商入口／電腦版：看乙的遊戲商入口", self.report("乙"))
        for name in self.PROVIDERS:
            for text in ("樣板商", "{遊戲商}"):
                self.assertNotIn(text, self.report(name))

    def after_the_review(self):
        """等到時鐘走過複查記下結果的那一秒。更正要晚於那一次不同意才當成複查過；時間只記到秒，同一秒寫的分不出先後，會照常送去複查。"""
        recorded = max(line["ts"] for line in jsonl(self.session, "audit.jsonl"))
        while time.strftime("%Y-%m-%d %H:%M:%S") <= recorded:
            time.sleep(0.05)

    def correct(self):
        """AI 重看 case 2 的 G3 那張截圖，用 corrects 再寫一筆：原本那一筆不算，新的這一筆不用再複查。同一筆不能再被引用一次。"""
        wrong = next(row for row in jsonl(self.session, "checks.jsonl") if (row["item_id"], row["target"]["game"]) == ("case/2", "G3"))
        again = dict(provider="甲", target=wrong["target"], evidence=[file["path"] for file in wrong["evidence"]], observed={"looked_at": "G3 的圖", "seen": "是 G3 的圖，複查看的是旁邊那一款"})
        self.after_the_review()
        self.add("case/2", code=2, **again, corrects=[wrong["seq"]])  # 沒寫原因不行
        self.add("case/2", code=2, **again, note="沒有說要更正哪一筆")  # 同一張截圖不能當成第二次觀測
        corrected = self.add("case/2", **again, corrects=[wrong["seq"]], note="重看截圖：圖是 G3 的")["seq"]
        said = self.add("case/2", code=2, provider="甲", target=wrong["target"], corrects=[wrong["seq"]], note="再引用一次複查不同意過的那一筆")["problems"][0]
        self.assertIn(f"第 {wrong['seq']} 筆已經被第 {corrected} 筆更正過", said)  # 不然每一筆引用它的都不用複查
        self.assertIsNone(self.ok("audit.py", "prepare")["package"])
        self.ok("summary.py")
        found = self.status("甲")
        self.assertEqual((found["cases"]["case/2"]["state"], found["cases"]["case/2"]["to_correct"]), ("pass", []))
        self.assertEqual(found["counts"]["checklist"], {"fail": 1, "pass": 3, "not_tested": 1})
        corrected = section(self.report("甲"), "AI 更正過的")
        for text in ("原本寫通過，更正為通過；原因：重看截圖：圖是 G3 的", "是 G3 的圖，複查看的是旁邊那一款", "複查：未通過；圖是別款的"):
            with self.subTest(text):
                self.assertIn(text, corrected)
        self.assertNotIn("被拒絕的列", self.report("甲"))

    def rule(self):
        self.ok("checks_append.py", "ruling", "--item", "case/1", "--provider", "甲", "--verdict", "pass", stdin="入口圖已確認正常\n")
        self.ok("summary.py")
        self.assertEqual(self.status("甲")["counts"]["checklist"], {"pass": 4, "not_tested": 1})
        self.assertIn("入口圖已確認正常", self.report("甲"))
        self.assertNotIn("入口圖已確認正常", self.report("乙"))

    def change_a_setting(self):
        """改後台設定以前先記下：計畫沒有列的不能改。改了還沒改回，每一份報告都提醒、完成度是未完成；改回以後只剩筆數。"""
        path = os.path.join(self.root, "setting.json")
        change = {"setting": "S1", "page": "遊戲維護設定", "target": "9001/1", "cells": [{"name": "狀態", "from": "關", "to": "開"}], "shots": [evidence(self.session)]}
        self.assertIn("- 設定：這次沒有改後台設定\n", self.report("甲"))
        write_json(path, {**change, "setting": "S9"})
        self.assertEqual(self.go("settings.py", "open", *self.HOSTS, "--file", path).returncode, 2)
        write_json(path, change)
        opened = self.ok("settings.py", "open", *self.HOSTS, "--file", path)
        self.assertEqual((opened["id"], opened["open"]), ("T1", ["T1"]))
        self.ok("summary.py")
        found = self.status("甲")
        self.assertEqual((found["settings"], found["reasons"]["settings_open"], found["completion"]), ({"changed": 1, "open": ["T1"]}, ["T1"], "incomplete"))
        for name in self.PROVIDERS:  # 設定不分遊戲商：同一個站點，每一份都列
            with self.subTest(name):
                self.assertIn("- 設定：改過 1 筆，T1 還沒改回\n", self.report(name))
                self.assertIn("- T1　遊戲維護設定　9001/1：狀態 原本「關」改成「開」（evidence/", section(self.report(name), "還沒改回的設定"))
        self.assertEqual(self.ok("settings.py", "close", "--id", "T1", "--shot", evidence(self.session))["open"], [])
        self.ok("summary.py")
        self.assertEqual(self.status("甲")["settings"], {"changed": 1, "open": []})
        self.assertIn("- 設定：改過 1 筆，沒有還沒改回的\n", self.report("甲"))
        self.assertEqual(section(self.report("甲"), "還沒改回的設定"), "")

    def reword_after_approval(self):
        """確認以後改計畫的文字：都不用重新確認，照樣能寫，報告列出原本與現在的寫法。

        只改做法的文字與種類：已經寫的結果照樣算數。改了預期：那一項以前的結果不再算數，照新的預期重看原本的截圖、用 corrects 再寫一筆。
        """
        name = "電子/測試內容/廠商名稱#1"
        change = lambda **over: rewrite(self.session, lambda plan: edit(name, **over)(plan["entries"]), "plan.json")
        reworded = lambda: section(self.report("甲"), "確認後改過文字的項目") + "\n"
        now = lambda: (lambda found: (found["state"], found["reason"]))(self.status("甲")["checklist"][name])
        self.assertEqual(now(), ("pass", None))
        change(kind="visual", method={"source": "supplement", "text": "看前台顯示的{遊戲商}名稱"})
        self.ok("plan_approve.py", "check", *self.HOSTS)
        self.ok("summary.py")
        self.assertIn("- 廠商名稱：做法原本是「比對前台顯示的甲名稱與後台的遊戲商名稱」（補測做法），現在是「看前台顯示的甲名稱」（補測做法）\n", reworded())
        self.assertIn("- 廠商名稱：檢查種類原本是文字比對，現在是目視\n", reworded())
        self.assertEqual(now(), ("pass", None))  # 原本那一筆與它的複查都還算數
        change(expect="前後台的名稱一字不差")
        self.ok("plan_approve.py", "check", *self.HOSTS)
        self.ok("summary.py")
        self.assertIn("- 廠商名稱：預期結果原本是「正常顯示」，現在是「前後台的名稱一字不差」\n", reworded())
        self.assertEqual(now(), ("not_tested", "entry_changed"))
        old = next(row for row in jsonl(self.session, "checks.jsonl") if row["type"] == "row" and (row["item_id"], row["provider"]) == (name, "甲"))
        self.add(name, provider="甲", evidence=[file["path"] for file in old["evidence"]], corrects=[old["seq"]], note="預期改過了，照新的預期重看同一張截圖")
        self.ok("summary.py")
        self.assertEqual(now(), ("unaudited", None))  # 不用重新操作；這一筆是照新的預期重新判定的，照常要複查

    def change_the_scope_after_approval(self):
        """確認以後改了範圍（這一項要不要測）：不能再寫，要重新確認。"""
        name = "電子/測試內容/廠商名稱#1"
        lines = len(jsonl(self.session, "checks.jsonl"))
        rewrite(self.session, lambda plan: edit(name, will_test=False, skip_reason="no_account")(plan["entries"]), "plan.json")
        self.assertEqual(self.add(name, code=2, provider="甲")["problems"], ["plan_changed"])
        self.assertEqual(len(jsonl(self.session, "checks.jsonl")), lines)
        self.ok("summary.py")
        self.assertIn("計畫在確認後被改過", self.report("甲"))

    def test_from_one_workbook_to_three_summaries(self):
        self.start()
        self.choose_tabs()
        self.read_lists()
        self.write_plan()
        self.confirm_plan()
        self.check_first_provider()
        self.before_the_review()
        self.review()
        self.check_reports()
        self.correct()
        self.rule()
        self.change_a_setting()
        self.reword_after_approval()
        self.change_the_scope_after_approval()


if __name__ == "__main__":
    unittest.main()
