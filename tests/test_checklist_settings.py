# -*- coding: utf-8 -*-
"""settings.py：記下改了哪些後台設定、改回以後結案、進度與提醒。

站點、帳號與頁面全部是編造的。settings.LABELS 的每一種擋下，都有必須擋下而且什麼都沒有寫的樣本（RefusedTest）；
只提醒不擋的，各有一個照樣記下的樣本（RemindedTest）。
大部分的測試用 bare() 寫的最小資料夾（只有這支程式會讀的那幾個檔），計畫有沒有確認用假的；
真的建立資料夾、寫計畫、確認，再從命令列執行的是 ApprovedPlanTest。hook 的測試在 test_claude_hooks_checklist.py。
"""
import os, sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from checklist_samples import *  # noqa: E402,F403
import common  # noqa: E402
import settings  # noqa: E402

FRONT, ADMIN = "dev-demo.example.com", "dev-demo-admin.example.com"
HOSTS = ("--front-host", FRONT, "--admin-host", ADMIN)
OTHER_ADMIN = "stg-other-admin.example.com"
PAGE = "會員管理 > 編輯會員"
CELL = {"name": "禁止下注", "from": "off", "to": "on"}
DROP = object()  # request() 的值：拿掉那個鍵
BRIEF = ["id", "setting", "page", "target", "cells", "opened_at"]  # status 的 open 每一筆的鍵（規格 2.6）；others 多一個 session


def bare(root, name="checklist-a", admin=ADMIN, site="示範站"):
    """這支程式會讀的最小資料夾：建立時間（一小時前）、站點、計畫的 settings（S1 測試用、S2 準備用）、evidence/。回傳資料夾。"""
    folder = os.path.join(root, name)
    os.makedirs(os.path.join(folder, "evidence"))
    write_json(os.path.join(folder, "session.json"), {"created_at": common.ts_of(time.time() - 3600)})
    write_json(os.path.join(folder, "config.json"), {"site": {"label": site, "front_host": FRONT, "admin_host": admin}})
    write_json(os.path.join(folder, "plan.json"), {"settings": [{"id": "S1", "timing": "test"}, {"id": "S2", "timing": "prepare"}]})
    return folder


def request(tc, session, **over):
    """open 的檔案：一筆合格的內容；over 換掉其中的鍵，值是 DROP 就拿掉。回傳檔案的位置。"""
    content = {"setting": "S1", "page": PAGE, "target": "member01", "cells": [CELL], "shots": [evidence(session)], **over}
    path = os.path.join(temp_dir(tc), "open.json")
    write_json(path, {key: value for key, value in content.items() if value is not DROP})
    return path


class Case(unittest.TestCase):
    """一個測試階段資料夾與它的共用資料夾，每個測試都是新的。計畫當成確認過；要當成沒確認，改 self.unapproved。"""

    def setUp(self):
        self.root, self.home = temp_dir(self), temp_dir(self)
        self.session = bare(self.root)
        self.unapproved = {}  # settings.not_approved 的回傳值
        for target, fake in (("settings.not_approved", lambda session: self.unapproved), ("settings.REPORTS", os.path.join(self.root, "nothing-here"))):
            patched = mock.patch(target, fake)
            patched.start()
            self.addCleanup(patched.stop)

    def do(self, action, *args, stdin=None, session=None):
        return call("settings.py", action, "--session", session or self.session, *args, stdin=stdin, home=self.home)

    def fine(self, *args, **kw):
        r = self.do(*args, **kw)
        self.assertEqual(r.returncode, 0, r.stderr)
        return last_json(r)

    def written(self):
        """兩份紀錄現在的內容：（資料夾裡的, 共用日誌）。"""
        return jsonl(self.session, settings.JOURNAL), jsonl(self.home, settings.JOURNAL)

    def refused(self, codes, *args, **kw):
        """必須擋下，剛好是這幾個原因，什麼都沒有寫；回傳說明。"""
        before = self.written()
        r = self.do(*args, **kw)
        self.assertEqual((r.returncode, sorted(last_json(r)["problems"])), (2, sorted(codes.split())), r.stderr)
        self.assertEqual(self.written(), before)
        return r.stderr

    def open(self, session=None, hosts=HOSTS, **over):
        return self.fine("open", *hosts, "--file", request(self, session or self.session, **over), session=session)

    def close(self, record_id, *more, session=None, stdin=None):
        return self.fine("close", "--id", record_id, "--shot", evidence(session or self.session), *more, session=session, stdin=stdin)

    def read(self, session=None):
        with env_home(self.home):
            return settings.read(session or self.session), settings.still_open(session or self.session)

    def remind(self, root=None):
        r = call("settings.py", "remind", "--root", root or self.root, home=self.home)
        self.assertEqual(r.returncode, 0, r.stderr)
        return r.stdout



class AgentSettings(Case):
    """上層代理的設定 AI 不改：計畫寫著改在代理的、或要改的對象是計畫裡的上層代理，open 都擋下。"""

    def plan(self):
        write_json(os.path.join(self.session, "plan.json"), {"members": [{"name": "member01", "role": "main", "agent": self.agent}],
                                                            "settings": [{"id": "S1", "timing": "test", "level": "member", "target": "member01"},
                                                                         {"id": "S2", "timing": "prepare", "level": "agent", "target": "agent01"},
                                                                         {"id": "S3", "timing": "test", "level": "site", "target": "9001"},
                                                                         {"id": "S4", "timing": "test", "level": "bill", "target": None}]})

    agent = "agent01"

    def opened(self, **over):
        self.plan()
        return self.do("open", *HOSTS, "--file", request(self, self.session, **over))

    def test_refused(self):
        for name, over in (("planned_at_the_agent", dict(setting="S2", target="甲的代理")), ("target_is_the_agent", dict(target="agent01")),
                           ("written_another_way", dict(target=" Agent01 ")), ("not_restored_either", dict(target="agent01", restore=False))):
            with self.subTest(name):
                r = self.opened(**over)
                self.assertEqual(r.returncode, 2, r.stdout)
                self.assertRegex(r.stderr, "上層代理的設定由測試人員")
                self.assertFalse(os.path.exists(os.path.join(self.session, "settings-journal.jsonl")))

    def test_the_member_is_still_allowed(self):
        self.assertEqual(self.opened().returncode, 0)

    def test_a_member_setting_takes_only_the_target_the_plan_wrote(self):
        """改會員的那一筆，對象寫成別的字就擋：計畫沒寫上層代理、代理寫在一句話裡、或是更上層的代理，程式認不出是代理。"""
        for agent in ("agent01", None):
            # 全形寫的代理帳號、更上一層的代理（計畫沒有寫到）一樣擋
            for target in ("agent01（member01 的上層代理）", "代理 agent01", "ａｇｅｎｔ０１", "master99", "member01（會員）", "ｍｅｍｂｅｒ０１", "member02"):
                with self.subTest(agent=agent, target=target):
                    self.agent = agent
                    r = self.opened(target=target)
                    self.assertEqual(r.returncode, 2, r.stdout)
                    self.assertRegex(r.stderr, "照抄計畫那一筆的 target")
                    self.assertFalse(os.path.exists(os.path.join(self.session, "settings-journal.jsonl")))

    def test_the_usual_ways_of_writing_the_target(self):
        for over in (dict(target="member01"), dict(target=" Member01 "), dict(setting="S3", target="9001/1"), dict(setting="S4", target="B1001")):
            with self.subTest(over=over):
                self.assertEqual(self.opened(**over).returncode, 0)


class RecordTest(Case):
    """應該記得下來的。原本要先開導航限制、先把全部設定讀一次、先有一注確認過會員、同一時間只能有一種測試設定，現在都不用。"""

    def test_open_then_close(self):
        before = evidence(self.session)
        self.assertEqual(self.open(shots=[before], note="測禁止下注"), {"ok": True, "id": "T1", "open": ["T1"], "reminders": []})
        own, shared = self.written()
        self.assertEqual((own, len(own)), (shared, 1))
        line, file = own[0], os.path.join(self.session, before)
        self.assertEqual(line, {"session": common.absolute(self.session), "site": "示範站", "admin_host": ADMIN, "seq": 1, "ts": line["ts"], "type": "open", "id": "T1", "setting": "S1",
                                "timing": "test", "page": PAGE, "target": "member01", "cells": [CELL], "note": "測禁止下注", "restore": True,
                                "shots": [{"path": before, "mtime": common.ts_of(os.path.getmtime(file)), "sha256": common.sha256_file(file)}]})
        records, still = self.read()
        self.assertEqual(records, [{"id": "T1", "setting": "S1", "page": PAGE, "target": "member01", "cells": [CELL], "shots": [before], "note": "測禁止下注", "restore": True,
                                    "opened_at": line["ts"], "closed_at": None, "closing_shots": [], "closing_note": None, "left": None}])
        self.assertEqual(still, records)
        after = evidence(self.session)
        self.assertEqual(self.fine("close", "--id", "T1", "--shot", after, "--shot", before, "--note", "畫面上是 off"), {"ok": True, "id": "T1", "open": []})
        own, shared = self.written()
        self.assertEqual((own, len(own)), (shared, 2))
        self.assertEqual({key: own[1][key] for key in ("session", "seq", "type", "id", "note", "left")},
                         {"session": common.absolute(self.session), "seq": 2, "type": "close", "id": "T1", "note": "畫面上是 off", "left": None})
        (record,), still = self.read()
        self.assertEqual((record["closed_at"], record["closing_shots"], record["closing_note"], record["left"], still), (own[1]["ts"], [after, before], "畫面上是 off", None, []))
        self.assertEqual({key: record[key] for key in ("shots", "note", "opened_at")}, {"shots": [before], "note": "測禁止下注", "opened_at": line["ts"]})

    def test_screenshots_are_optional(self):
        """改以前的值在 cells，改回以後看到的值寫在 --note：兩邊都不用截圖。"""
        for number, over in enumerate((dict(shots=[]), dict(shots=DROP)), 1):
            with self.subTest(over=over):
                self.assertEqual(self.open(**over)["id"], f"T{number}")
                self.assertEqual(self.fine("close", "--id", f"T{number}", "--note", "禁止下注 off")["open"], [])
        records, still = self.read()
        self.assertEqual([(each["shots"], each["closing_shots"], each["closing_note"]) for each in records], [([], [], "禁止下注 off")] * 2)
        self.assertEqual(still, [])

    def test_change_that_stays(self):
        """restore 是 false：記下來，但不算還沒改回。"""
        found = self.open(setting="S2", page="額度管理", cells=[{"name": "餘額", "from": "1,000.00", "to": "1,500.00"}], restore=False)
        self.assertEqual((found["id"], found["open"]), ("T1", []))
        records, still = self.read()
        self.assertEqual(([each["restore"] for each in records], still, self.fine("status")["open"], self.remind()), ([False], [], [], ""))
        self.assertEqual(self.open()["open"], ["T2"])  # 對照：要改回的那一筆算
        self.assertEqual(self.close("T1")["open"], ["T2"])  # 後來還是改回了，也記得下來

    def test_tester_decides_to_leave_it(self):
        self.open()
        self.assertEqual(self.close("T1", "--left", stdin="這個先留著，明天還要測\n")["open"], [])
        (record,), still = self.read()
        self.assertEqual((record["left"], bool(record["closed_at"]), len(record["closing_shots"]), still), ("這個先留著，明天還要測", True, 1, []))
        self.assertIn("由測試人員決定結案「這個先留著，明天還要測」", self.do("status").stdout)

    def test_several_records(self):
        self.assertEqual([self.open(setting=name)["id"] for name in ("S1", "S2")], ["T1", "T2"])
        self.assertEqual(self.close("T1")["open"], ["T2"])
        self.assertEqual(self.open()["id"], "T3")
        self.assertEqual(self.open(setting="S2")["open"], ["T2", "T3", "T4"])
        own, shared = self.written()
        self.assertEqual(([line["seq"] for line in shared], own), ([1, 2, 3, 4, 5], shared))
        self.assertEqual([each["id"] for each in self.read()[0]], ["T1", "T2", "T3", "T4"])


class RefusedTest(Case):
    """必須擋下、而且什麼都沒有寫的；settings.LABELS 的每一個代碼都在這裡。"""

    def refuse_open(self, codes, hosts=HOSTS, **over):
        return self.refused(codes, "open", *hosts, "--file", request(self, self.session, **over))

    def test_file_that_is_not_filled_in(self):
        for name, over in (
            *((f"no {key}", {key: DROP}) for key in ("setting", "page", "target", "cells")),
            ("setting is not text", dict(setting=1)),
            ("page says nothing", dict(page="  ")),
            ("target says nothing", dict(target="——")),
            ("no cells", dict(cells=[])),
            ("cells is one cell", dict(cells=CELL)),
            ("cell without a name", dict(cells=[{**CELL, "name": ""}])),
            ("cell without the value before", dict(cells=[CELL, {"name": "餘額上限", "to": "1"}])),
            ("cell value is not text", dict(cells=[{**CELL, "to": True}])),
            ("cell with something else", dict(cells=[{**CELL, "row": "甲"}])),
            ("shots is one name", dict(shots="evidence/a.png")),
            ("note is not text", dict(note=None)),
            ("restore is not yes or no", dict(restore="false")),
            ("a key nobody knows", dict(restor=False)),
        ):
            with self.subTest(name):
                self.assertIn(next(iter(over)), self.refuse_open("bad_shape", **over))
        self.open(note="", restore=True, cells=[{"name": "備註", "from": "", "to": ""}])  # 對照：原本是空的值、沒寫 note 都可以

    def test_the_agent_is_for_the_tester(self):
        """上層代理的設定由測試人員設定：AI 記不下來，就不會改。"""
        write_json(os.path.join(self.session, "plan.json"), {"members": [{"name": "member01", "role": "main", "agent": "agent01"}],
                                                            "settings": [{"id": "S1", "timing": "test", "level": "member", "target": "member01"}]})
        self.refuse_open("agent_setting", target="agent01")
        self.refuse_open("target_differs", target="member02")

    def test_file_that_cannot_be_read(self):
        folder = temp_dir(self)
        write_text(os.path.join(folder, "list.json"), "[]")
        write_text(os.path.join(folder, "broken.json"), "{壞掉")
        self.refused("bad_shape", "open", *HOSTS, "--file", os.path.join(folder, "list.json"))
        for name in ("broken.json", "missing.json"):
            with self.subTest(name):
                before = self.written()
                r = self.do("open", *HOSTS, "--file", os.path.join(folder, name))
                self.assertEqual((r.returncode, "--file" in last_json(r)["problems"][0], self.written()), (2, True, before))

    def test_screenshots_have_to_be_from_this_test(self):
        self.open()
        good = evidence(self.session)
        for name in ("words.png", "notes.txt"):
            write_text(os.path.join(self.session, "evidence", name), "不是圖")
        write_bytes(os.path.join(self.session, "outside.png"), PNG)
        os.mkdir(os.path.join(self.session, "evidence", "folder.png"))
        for name, shot, why in (
            ("not in evidence", "outside.png", "不在 evidence/"),
            ("in a folder below", "evidence/sub/a.png", "不在 evidence/"),
            ("the whole path", common.absolute(os.path.join(self.session, good)), "不在 evidence/"),
            ("no such file", "evidence/missing.png", "沒有 evidence/missing.png"),
            ("a folder", "evidence/folder.png", "沒有 evidence/folder.png"),
            ("text called png", "evidence/words.png", "不是圖檔"),
            ("not a picture", "evidence/notes.txt", "不是圖檔"),
            ("older than this test", evidence(self.session, age=7200), "還早"),
        ):
            with self.subTest(name):
                self.assertIn(why, self.refuse_open("shot_bad", setting="S2", shots=[good, shot]))
                self.assertIn(why, self.refused("shot_bad", "close", "--id", "T1", "--shot", good, "--shot", shot))

    def test_another_site(self):
        for name, hosts in (("another back office", (*HOSTS[:3], OTHER_ADMIN)), ("another front", ("--front-host", "stg-other.example.com", *HOSTS[2:])),
                            ("the two the other way round", ("--front-host", ADMIN, "--admin-host", FRONT))):
            with self.subTest(name):
                self.refuse_open("host_changed", hosts=hosts)
        self.open(hosts=("--front-host", f" {FRONT.upper()} ", "--admin-host", ADMIN))  # 對照：同一個主機名，大小寫與空白不同

    def test_plan_that_is_not_approved(self):
        for codes in ("not_approved", "plan_changed", "config_changed moved"):
            with self.subTest(codes):
                self.unapproved = {code: f"說明 {code}" for code in codes.split()}
                # 計畫不能用的時候，主機名、編號、截圖都不用看
                self.assertIn(f"說明 {codes.split()[0]}", self.refuse_open(codes, hosts=(*HOSTS[:3], OTHER_ADMIN), setting="S9", shots=["evidence/missing.png"]))
        self.unapproved = {}
        self.open()
        self.unapproved = {"plan_changed": "計畫改過"}
        self.assertEqual(self.close("T1")["open"], [])  # 結案不看計畫：改過也要記得下「已經改回」

    def test_setting_that_is_not_in_the_plan(self):
        for name in ("S9", "s1", "", "maintenance_now"):
            with self.subTest(name):
                self.assertIn(f"（{name}）", self.refuse_open("setting_unknown", setting=name))

    def test_everything_wrong_is_listed_at_once(self):
        self.refuse_open("host_changed setting_unknown shot_bad", hosts=(*HOSTS[:3], OTHER_ADMIN), setting="S9", shots=["evidence/missing.png"])

    def test_shared_journal_cannot_be_written(self):
        shared, real = os.path.join(self.home, settings.JOURNAL), common.append_jsonl

        def no_room(path, obj):
            if common.same_path(path, shared):
                raise OSError(28, "No space left on device", path)
            real(path, obj)

        with mock.patch("common.append_jsonl", side_effect=no_room):
            self.assertIn("No space left", self.refuse_open("journal_not_writable"))
        with mock.patch("common.append_jsonl"):  # 寫了，但是讀不回來
            self.assertIn("讀不回來", self.refuse_open("journal_not_writable"))
        self.open()
        with mock.patch("common.append_jsonl", side_effect=no_room):
            self.refused("journal_not_writable", "close", "--id", "T1", "--shot", evidence(self.session))

    def test_close(self):
        self.open()
        shot = evidence(self.session)
        self.assertIn("（T9）", self.refused("id_unknown", "close", "--id", "T9", "--shot", shot))
        self.refused("id_unknown", "close", "--id", "S1", "--shot", shot)
        for said in ((), ("--note", ""), ("--note", "。。。")):  # 沒有截圖，也沒有寫看到什麼
            with self.subTest(said=said):
                self.refused("nothing_seen", "close", "--id", "T1", *said)
                self.refused("nothing_seen", "close", "--id", "T1", *said, "--left", stdin="先留著")
        for words in ("", "\n", "。。。"):
            with self.subTest(words=words):
                before = self.written()
                r = self.do("close", "--id", "T1", "--shot", shot, "--left", stdin=words)
                self.assertEqual((r.returncode, "原話" in r.stderr, self.written()), (2, True, before))
        self.close("T1")
        self.assertIn("T1 在", self.refused("already_closed", "close", "--id", "T1", "--shot", shot))
        self.refused("already_closed", "close", "--id", "T1", "--shot", shot, "--left", stdin="先留著")

    def test_folder_that_was_deleted(self):
        self.open()
        shot = evidence(self.session)
        shutil.rmtree(self.session)
        self.assertEqual([each["id"] for each in self.fine("status")["open"]], ["T1"])  # 共用日誌還記得
        self.refused("folder_gone", "close", "--id", "T1")
        self.refused("folder_gone", "close", "--id", "T1", "--shot", shot)
        self.refused("folder_gone", "close", "--id", "T1", "--shot", shot, "--left", stdin="我自己改回了")
        self.assertEqual(self.fine("close", "--id", "T1", "--left", stdin="我自己改回了"), {"ok": True, "id": "T1", "open": []})
        (record,), still = self.read()
        self.assertEqual((record["left"], record["closing_shots"], still, os.path.exists(self.session)), ("我自己改回了", [], [], False))

    def test_folder_that_never_was(self):
        nowhere = os.path.join(self.root, "checklist-nowhere")
        for args in (("status",), ("open", *HOSTS, "--file", request(self, self.session)), ("close", "--id", "T1", "--left")):
            with self.subTest(args[0]):
                r = self.do(*args, session=nowhere, stdin="可以")
                self.assertEqual((r.returncode, last_json(r)["ok"], os.path.exists(nowhere), self.written()), (2, False, False, ([], [])))
                self.assertIn("沒有", r.stderr)
        self.assertEqual(self.read(nowhere), ([], []))

    def test_command_lines_that_cannot_be_read(self):
        for args in (("open", *HOSTS), ("open", "--file", "x.json"), ("close", "--shot", "evidence/a.png"), ("guard", "on"), ("register", "--setting", "S1")):
            with self.subTest(args):
                self.assertEqual((self.do(*args).returncode, self.written()), (2, ([], [])))

    def test_every_refusal_is_here(self):
        """LABELS 加了新的代碼，這個類別就要有它的樣本。"""
        here = read_text(os.path.abspath(__file__)).split("class RefusedTest")[1].split("class RemindedTest")[0]
        self.assertEqual([code for code in settings.LABELS if f'"{code}"' not in here], [])


class RemindedTest(Case):
    """只提醒、照樣記下的：同一筆設定還開著、別的資料夾同一個後台有沒改回的、共用日誌少了紀錄。這幾種原本都擋下。"""

    def test_same_setting_is_still_open(self):
        self.open()
        found = self.open()
        self.assertEqual((found["id"], found["open"], len(found["reminders"])), ("T2", ["T1", "T2"], 1))
        self.assertTrue("S1" in found["reminders"][0] and "T1" in found["reminders"][0], found["reminders"])
        self.assertEqual(self.open(setting="S2")["reminders"], [])  # 對照：開著的是別筆設定

    def test_same_back_office_in_another_folder(self):
        other = bare(self.root, "checklist-b")
        self.open(session=other)
        r = self.do("open", *HOSTS, "--file", request(self, self.session))
        found = last_json(r)
        self.assertEqual((r.returncode, found["id"], found["open"], len(found["reminders"])), (0, "T1", ["T1"], 1))
        self.assertTrue("checklist-b 的 T1 S1" in found["reminders"][0] and f"提醒：{found['reminders'][0]}" in r.stdout, r.stdout)
        r = self.do("status")
        self.assertEqual([(each["session"], each["id"], sorted(each)) for each in last_json(r)["others"]], [(common.absolute(other), "T1", sorted(["session", *BRIEF]))])
        self.assertIn("checklist-b 的 T1 S1", r.stdout)
        os.remove(os.path.join(self.home, settings.JOURNAL))  # 共用日誌不見了，那個資料夾自己的那一份還在
        self.assertEqual(len(self.fine("status")["others"]), 1)
        self.close("T1", session=other)
        self.assertEqual(self.fine("status")["others"], [])
        self.assertEqual(["別的資料夾" in text for text in self.open(setting="S2")["reminders"]], [False])  # 只剩共用日誌補回去的那一條

    def test_other_folders_that_do_not_matter(self):
        elsewhere = bare(self.root, "checklist-c", admin=OTHER_ADMIN, site="另一站")
        self.open(session=elsewhere, hosts=(*HOSTS[:3], OTHER_ADMIN))
        closed, staying = bare(self.root, "checklist-d"), bare(self.root, "checklist-e")
        self.open(session=closed)
        self.close("T1", session=closed)
        self.open(session=staying, restore=False)
        self.assertEqual((self.open()["reminders"], self.fine("status")["others"]), ([], []))
        text = self.remind()  # 提醒不分後台：每個資料夾還沒改回的都列
        self.assertEqual([name in text for name in ("checklist-a", "checklist-c", "checklist-d", "checklist-e")], [True, True, False, False])

    def test_shared_journal_is_gone(self):
        self.open()
        os.remove(os.path.join(self.home, settings.JOURNAL))
        r = self.do("status")
        self.assertEqual(([each["id"] for each in last_json(r)["open"]], "少了這個資料夾的 1 筆" in r.stdout), (["T1"], True))
        found = self.open(setting="S2")
        self.assertEqual((found["id"], found["open"], ["補回去" in text for text in found["reminders"]]), ("T2", ["T1", "T2"], [True]))
        own, shared = self.written()
        self.assertEqual((own, len(own)), (shared, 2))
        self.assertNotIn("少了", self.do("status").stdout)


class JournalTest(Case):
    """紀錄檔、進度、提醒，與給別的程式用的 read、still_open。"""

    def test_shared_journal_lost_its_first_lines(self):
        """兩份合起來照順序算：共用日誌只剩結案的那一行，也不會把它當成接不上。"""
        self.open()
        self.close("T1")
        shared = os.path.join(self.home, settings.JOURNAL)
        write_text(shared, read_text(shared).split("\n", 1)[1])
        found = self.fine("status")
        self.assertEqual((found["records"], found["open"], found["bad_lines"], self.read()[1]), (1, [], [], []))
        self.assertEqual(self.open()["id"], "T2")
        self.assertEqual(sorted(line["seq"] for line in jsonl(shared)), [1, 2, 3])  # 少了的那一行補回去了

    def test_folder_copy_cannot_be_written(self):
        """共用日誌記下了就算數：回報成沒有寫入的話，會再記一次。"""
        own, real = os.path.join(self.session, settings.JOURNAL), common.append_jsonl

        def not_here(path, obj):
            if common.same_path(path, own):
                raise PermissionError(13, "Permission denied", path)
            real(path, obj)

        with mock.patch("common.append_jsonl", side_effect=not_here):
            r = self.do("open", *HOSTS, "--file", request(self, self.session))
        self.assertEqual((r.returncode, last_json(r)["id"], "注意" in r.stderr, [len(each) for each in self.written()]), (0, "T1", True, [0, 1]))
        self.assertEqual(self.close("T1")["open"], [])  # 資料夾裡只有結案的那一行，合起來還是接得上
        found = self.fine("status")
        self.assertEqual((found["records"], found["open"], found["bad_lines"], [len(each) for each in self.written()]), (1, [], [], [1, 2]))

    def test_lines_that_cannot_be_read(self):
        self.open()
        self.close("T1")
        self.open(setting="S2")
        opening, closing = self.written()[1][:2]
        strange = [
            "{寫到一半",
            "[1, 2]",
            json.dumps({**closing, "seq": 9, "type": "register"}, ensure_ascii=False),  # 不認得的種類
            json.dumps({key: value for key, value in {**closing, "seq": 10}.items() if key != "left"}, ensure_ascii=False),  # 少一個鍵
            json.dumps({**closing, "seq": 11, "id": "T9"}, ensure_ascii=False),  # 沒有 open 的 close
            json.dumps({**closing, "seq": 12}, ensure_ascii=False),  # 已經結案的又 close
            json.dumps({**opening, "seq": 13}, ensure_ascii=False),  # 編號重複的 open：不能把結案的那一筆變回還沒改回
        ]
        for folder in (self.home, self.session):
            append_text(os.path.join(folder, settings.JOURNAL), "\n".join(strange) + "\n")
        r = self.do("status")
        found = last_json(r)
        self.assertEqual(found["bad_lines"], [*({"log": log, "line": number} for log in ("共用日誌", "資料夾裡的") for number in (4, 5, 6, 7)), *({"log": "共用日誌", "line": number} for number in (8, 9, 10))])
        self.assertEqual((found["records"], [each["id"] for each in found["open"]], r.stdout.count("讀不懂")), (2, ["T2"], 11))
        records, still = self.read()
        self.assertEqual(([each["id"] for each in records], [each["id"] for each in still], "T2 S2" in self.remind()), (["T1", "T2"], ["T2"], True))
        self.assertEqual(self.open()["id"], "T3")  # 之後照樣記得下來，編號與順序接著排
        append_text(os.path.join(self.home, settings.JOURNAL), json.dumps({**opening, "seq": 20, "id": "T7"}, ensure_ascii=False) + "\n")  # 中間的編號不見了
        self.assertEqual(self.open(setting="S2")["id"], "T8")  # 接在最大的編號後面，不會跟 T7 重複
        with env_home(self.home):
            self.assertEqual([line["seq"] for _, line in settings.lines_of(settings.shared_path())[0]][-4:], [13, 14, 20, 21])

    def test_line_that_could_not_be_read_later_is_not_written(self):
        with env_home(self.home):
            with self.assertRaises(ValueError):
                settings.Journal(self.session).write("open", id="X1", setting="S1", timing=None, page=PAGE, target="member01", cells=[CELL], shots=[], note="", restore=True)
            with self.assertRaises(ValueError):
                settings.Journal(self.session).write("note", id="T1", shots=[], note="")
        self.assertEqual(self.written(), ([], []))

    def test_status(self):
        self.assertEqual(self.fine("status"), {"ok": True, "records": 0, "open": [], "others": [], "bad_lines": []})
        self.open()
        self.open(setting="S2", restore=False)
        cells = [{"name": "甲電子", "from": "關", "to": "開"}, {"name": "備註", "from": "", "to": "測試用\n第二行"}]
        self.open(setting="S2", page="會員管理 > 遊戲商", cells=cells)
        self.close("T1")
        r = self.do("status")
        found = last_json(r)
        self.assertEqual((found["records"], [list(each) for each in found["open"]], found["open"][0]["id"], found["open"][0]["cells"]), (3, [BRIEF], "T3", cells))
        for text in (f"T1 S1 {PAGE}（member01）：禁止下注「off」→「on」，", " 改回\n", "T2 S2", "不用改回\n", "T3 S2 會員管理 > 遊戲商（member01）：甲電子「關」→「開」、備註「」→「測試用 第二行」，",
                     "還沒改回（準備用的，全部測完才改回）\n"):
            self.assertIn(text, r.stdout)

    def test_remind(self):
        self.assertEqual(self.remind(), "")
        self.open()
        self.open(setting="S2")
        self.open(restore=False)
        text = self.remind()
        for part in (f"示範站（{common.absolute(self.session)}）", f"T1 S1 {PAGE}（member01）：禁止下注「off」→「on」", "T2 S2", f"close --session '{common.absolute(self.session)}' --id <編號> --note '<改回以後畫面上的值>'"):
            self.assertIn(part, text)
        self.assertEqual(("T3 S1" in text, text.count("準備用的"), text.count("還沒改回")), (False, 1, 3))  # 不用改回的不提醒；「還沒改回」標題一次、兩筆各一次
        self.close("T1")
        self.assertEqual(("T1 S1" in self.remind(), "T2 S2" in self.remind()), (False, True))
        os.remove(os.path.join(self.home, settings.JOURNAL))
        self.assertIn("T2 S2", self.remind())  # 共用日誌不見了，從資料夾裡的那一份也找得到
        self.assertEqual(self.remind(temp_dir(self)), "")  # 對照：別的地方沒有紀錄
        self.close("T2")
        self.assertEqual(self.remind(), "")

    def test_remind_about_a_folder_that_was_deleted(self):
        self.open()
        shutil.rmtree(self.session)
        text = self.remind(temp_dir(self))
        self.assertTrue("T1 S1" in text and "已經不在" in text and "--left" in text and "--note" not in text, text)
        self.fine("close", "--id", "T1", "--left", stdin="那天我自己改回了")
        self.assertEqual(self.remind(), "")

    def test_folder_that_was_moved(self):
        """資料夾裡那一份記的是原本的位置：搬過以後還讀得到，結案以後原本的位置也不再提醒。"""
        self.open()
        old, moved = common.absolute(self.session), os.path.join(self.root, "checklist-moved")
        os.rename(self.session, moved)
        self.assertEqual(([each["id"] for each in self.read(moved)[1]], self.fine("status", session=moved)["others"]), (["T1"], []))
        self.assertEqual(self.close("T1", session=moved)["open"], [])
        shared = jsonl(self.home, settings.JOURNAL)
        self.assertEqual(([(line["session"], line["type"]) for line in shared], jsonl(moved, settings.JOURNAL)), ([(old, "open"), (old, "close")], shared))
        self.assertEqual((self.read(moved)[1], self.read(old)[1], self.remind()), ([], [], ""))

    def test_moved_folder_closed_from_the_old_place(self):
        self.open()
        moved = os.path.join(self.root, "checklist-moved")
        os.rename(self.session, moved)
        self.fine("close", "--id", "T1", "--left", stdin="改回了")  # 用原本的位置結案：那個資料夾已經不在
        self.assertEqual((self.read(moved)[1], self.fine("status", session=moved)["bad_lines"], self.remind()), ([], [], ""))


class AloneTest(unittest.TestCase):
    """status 與 remind 只靠 common、shapes：確認計畫、核對主機名、看截圖的那幾支程式有問題時，也看得到還沒改回的設定。"""

    def test_without_the_other_programs(self):
        root, home = temp_dir(self), temp_dir(self)
        session = bare(root)
        with mock.patch("settings.not_approved", lambda session: {}), mock.patch("settings.REPORTS", root):
            self.assertEqual(call("settings.py", "open", "--session", session, *HOSTS, "--file", request(self, session), home=home).returncode, 0)
        # 另外開一支程式：那幾支一 import 就失敗。settings.py 的檔頭要是 import 了它們，連 status 都跑不了
        code = ("import sys; sys.modules.update(dict.fromkeys(('plan_approve', 'host_check', 'checks_append'))); sys.path.insert(0, sys.argv.pop(1)); "
                "import settings; sys.exit(settings.main(sys.argv[1:]))")

        def alone(*args):
            p = subprocess.run([sys.executable, "-c", code, CK, *args], capture_output=True, env={**os.environ, "CHECKLIST_HOME": home, "PYTHONUTF8": "0"})
            return subprocess.CompletedProcess(p.args, p.returncode, p.stdout.decode("utf-8", "replace"), p.stderr.decode("utf-8", "replace"))

        r = alone("status", "--session", session)
        self.assertEqual((r.returncode, [each["id"] for each in last_json(r)["open"]]), (0, ["T1"]), r.stderr)
        r = alone("remind", "--root", root)
        self.assertEqual((r.returncode, "T1 S1" in r.stdout), (0, True), r.stderr)
        r = alone("open", "--session", session, *HOSTS, "--file", request(self, session))  # 對照：要用到那幾支的指令真的用不了
        self.assertEqual((r.returncode != 0, "plan_approve" in r.stderr), (True, True), r.stderr)


class ApprovedPlanTest(unittest.TestCase):
    """真的資料夾、真的計畫與確認，從命令列執行：沒確認不能記、確認了可以、確認以後改了範圍不能、結案不受影響。"""

    def run_it(self, action, *args, stdin=None):
        return run("settings.py", action, *args, stdin=stdin, env={"CHECKLIST_HOME": self.home})

    def test_from_the_command_line(self):
        self.session, self.home = std_session(self)
        plan = mk_plan(self.session, settings=[setting(id="S1")])
        hosts = ("--front-host", FRONT, "--admin-host", ADMIN)
        opening = ("open", "--session", self.session, *hosts, "--file", request(self, self.session, page="遊戲維護設定", target=plan["settings"][0]["target"]))
        r = self.run_it(*opening)
        self.assertEqual((r.returncode, last_json(r)["problems"], jsonl(self.home, settings.JOURNAL)), (2, ["not_approved"], []), r.stderr)
        approve(self, self.session, self.home)
        r = self.run_it(*opening)
        self.assertEqual((r.returncode, last_json(r)), (0, {"ok": True, "id": "T1", "open": ["T1"], "reminders": []}), r.stderr)
        self.assertIn("記下了：T1 S1 遊戲維護設定", r.stdout)
        (line,) = jsonl(self.session, settings.JOURNAL)
        self.assertEqual((line["timing"], line["site"], line["admin_host"]), (plan["settings"][0]["timing"], "示範站", ADMIN))
        r = self.run_it("remind", "--root", os.path.dirname(self.session))
        self.assertEqual((r.returncode, "示範站" in r.stdout, "T1 S1 遊戲維護設定" in r.stdout), (0, True, True), r.stderr)
        rewrite(self.session, lambda plan: plan["settings"][0].update(target="8002/1"), "plan.json")  # 確認以後改了範圍
        r = self.run_it(*opening)
        self.assertEqual((r.returncode, last_json(r)["problems"], len(jsonl(self.home, settings.JOURNAL))), (2, ["plan_changed"], 1), r.stderr)
        r = self.run_it("close", "--session", self.session, "--id", "T1", "--shot", evidence(self.session), "--left", stdin="維護先開著，等一下還要測\n")
        self.assertEqual((r.returncode, last_json(r)), (0, {"ok": True, "id": "T1", "open": []}), r.stderr)
        r = self.run_it("status", "--session", self.session)
        self.assertEqual((r.returncode, last_json(r)["records"], last_json(r)["open"], "維護先開著，等一下還要測" in r.stdout), (0, 1, [], True), r.stderr)
        self.assertEqual(self.run_it("remind", "--root", os.path.dirname(self.session)).stdout, "")


if __name__ == "__main__":
    unittest.main()
