# -*- coding: utf-8 -*-
"""scripts/checklist/runs.py 測試：同一次測試的各站找得到彼此、每一站測什麼、清單與計畫帶到其他站、全部站點的進度與報告；拿掉的程式搬走以後，這一組的指令照樣能做。"""
import os
import shutil
import sys
import unittest

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from checklist_samples import *  # noqa: E402,F403
import build_snapshot  # noqa: E402
import common  # noqa: E402
import runs  # noqa: E402

TEMPLATE_LINES = "".join(line for line in GOOD_ENV.splitlines(True) if line.startswith("TEMPLATE_"))


def site_env(label, templates=TEMPLATE_LINES):
    """一站的設定檔內容；主機名用站點名稱的編號，各站不同。"""
    host = "dev-" + "".join(f"{ord(char):x}" for char in label)
    return f"SITE_LABEL={label}\nSITE_FRONT_HOST={host}.example.com\nSITE_ADMIN_HOST={host}-admin.example.com\nTEST_ACCOUNTS=member01,agent01\n{templates}"


def several(tc, *labels, envs=None, **lists):
    """同一次測試好幾站，第一站已經有清單；回傳各站的資料夾。envs 是 {站點: 設定檔內容}，沒寫的用 site_env()；lists 是 case_session() 的參數。"""
    files = [arg for label in labels for arg in ("--env", write_env(tc, (envs or {}).get(label) or site_env(label)))]
    r = call("session_init.py", *files, "--mode", "regression", "--book", GOOD_BOOK, "--images", "none", "--root", temp_dir(tc))
    tc.assertEqual(r.returncode, 0, r.stderr)
    paths = [site["session"] for site in last_json(r)["sessions"]]
    for path in paths:
        review_on(path)
    made, _, done = case_session(tc, **lists)  # 清單跟站點無關，借用另外做好的
    tc.assertEqual(done.returncode, 0, done.stderr)
    shutil.copytree(os.path.join(made, "lists"), os.path.join(paths[0], "lists"), dirs_exist_ok=True)
    return paths


def with_lists(tc, *labels, **kw):
    """several() 的各站，清單都複製好、大廳的遊戲清單都讀好：每一站的遊戲名稱不同。建立時間是一小時前。"""
    paths = several(tc, *labels, **kw)
    tc.assertEqual(call("runs.py", "copy-lists", "--from", paths[0]).returncode, 0)
    for number, path in enumerate(paths, 1):
        rewrite(path, lambda info: info.update(created_at=common.ts_of(time.time() - 3600)), "session.json")
        write_json(os.path.join(path, "evidence", "games-甲.json"), {"provider": "甲", "games": [f"{number}G{n}" for n in range(1, 9)], "captured_at": common.now_ts()})
    return paths


def own_parts(session, number, **over):
    """那一站自己的部分（copy-plan --file 的內容）：入口、會員跟第一站不同。number 是第幾站。"""
    made = mk_plan(session)
    os.remove(os.path.join(session, "plan.json"))
    provider = {key: value for key, value in made["providers"][0].items() if key != "type"}
    provider["entrances"] = [{"id": f"700{number}/1", "state": "開啟", "main": True}]
    members = [{"name": f"member{number}1", "role": "main", "agent": "agent01"}, {"name": f"member{number}2", "role": "second", "agent": "agent01"}]
    return {"providers": [provider], "members": members, "settings": [], "entries": [], **over}


def few_items(session, number, **over):
    """只測幾項 case 的那一站：沒有測開啟遊戲，不列替補。"""
    parts = own_parts(session, number, **over)
    parts["providers"][0]["games"] = [game for game in parts["providers"][0]["games"] if game["role"] != "backup"]
    return parts


class Runs(unittest.TestCase):
    def group(self, order="together", labels=("甲站", "乙站", "丙站")):
        """同一次測試的好幾站，回傳各站的資料夾。"""
        root = temp_dir(self)
        folders = [f"checklist-20261229-1500-{label}" for label in labels]
        sessions = [{"site": label, "folder": folder, "browser": runs.browser_for(order, n)} for n, (label, folder) in enumerate(zip(labels, folders))]
        for label, folder in zip(labels, folders):
            os.mkdir(os.path.join(root, folder))
            write_json(os.path.join(root, folder, "session.json"), {"run": {"id": "20261229-1500", "order": order, "sessions": sessions}})
            write_json(os.path.join(root, folder, "config.json"), {"site": {"label": label}})
        return [os.path.join(root, folder) for folder in folders]

    def test_every_site_finds_the_others(self):
        paths = self.group()
        want = [runs.Site("甲站", common.absolute(paths[0]), "playwright"), runs.Site("乙站", common.absolute(paths[1]), "playwright-2"),
                runs.Site("丙站", common.absolute(paths[2]), "playwright-3")]
        for path, own in zip(paths, want):
            self.assertEqual((runs.sites_of(path), runs.site_of(path), runs.is_multi(path)), (want, own, True))
        self.assertEqual(runs.site_of(paths[1] + os.sep), want[1])

    def test_one_site(self):
        path = self.group(labels=("甲站",))[0]
        self.assertEqual((runs.site_of(path), runs.is_multi(path)), (runs.Site("甲站", common.absolute(path), "playwright"), False))
        write_json(os.path.join(path, "session.json"), {"created_at": "2026-12-29 15:00:00"})
        self.assertEqual(runs.sites_of(path), [runs.Site("甲站", common.absolute(path), "playwright")])

    def test_missing_site_is_not_ignored(self):
        paths = self.group()
        shutil.rmtree(paths[1])
        with self.assertRaises(common.Refused) as caught:
            runs.sites_of(paths[0])
        self.assertEqual(len(caught.exception.args), 1)
        self.assertIn("找不到 乙站 的測試階段資料夾", caught.exception.args[0])

    def test_a_copied_folder_is_not_one_of_the_sites(self):
        """複製來的資料夾讀得到其他站，但自己不在裡面。"""
        paths = self.group()
        shutil.copytree(paths[0], paths[0] + "-x")
        self.assertEqual(len(runs.sites_of(paths[0] + "-x")), 3)
        with self.assertRaisesRegex(common.Refused, "是複製來的"):
            runs.site_of(paths[0] + "-x")

    def test_browsers(self):
        self.assertEqual([runs.browser_for("together", n) for n in range(6)], ["playwright", "playwright-2", "playwright-3", "playwright-4", "playwright", "playwright-2"])
        self.assertEqual({runs.browser_for("one_by_one", n) for n in range(6)}, {"playwright"})


class Roles(unittest.TestCase):
    """case 寫著要在哪一站測的，那一站只測那幾個 case。"""

    def only(self, *labels, cases, title=None):
        """{站點: 只測哪幾個 case}。title 是最後一項 case 上面那一列的群組標題。"""
        rows = cases_rows(cases)
        if title:
            rows.insert(-1, [title, *[""] * (len(rows[0]) - 1)])
        paths = several(self, *labels, case_rows=rows)
        r = run("runs.py", "roles", "--session", paths[0])
        self.assertEqual(r.returncode, 0, r.stderr)
        sites = last_json(r)["sites"]
        self.assertEqual([(site["session"], site["browser"]) for site in sites], [(site.session, site.browser) for site in runs.sites_of(paths[0])])
        return {site["site"]: site["only"] for site in sites}

    def test_no_case_names_a_site(self):
        self.assertEqual(self.only("甲站", "乙站", cases=CASES), {"甲站": None, "乙站": None})

    def test_cases_for_one_site(self):
        look = ("看 樣板商 的入口", "正常")
        for name, path, counts in (
            ("sub", ("其他站", "Zed9", ""), True), ("main", ("Zed9", "入口", ""), True), ("detail", ("其他站", "入口", "Zed9"), True),
            ("other_case_and_spaces", ("其他站", " zED9\u200b ", ""), True), ("only_part_of_the_cell", ("其他站", "Zed9 大廳", ""), False),
            ("another_site", ("其他站", "丙站", ""), False),
        ):
            with self.subTest(name):
                self.assertEqual(self.only("甲站", "Zed9", cases=[*CASES, (*path, *look), ("其他站", "丁站", "", *look)]), {"甲站": None, "Zed9": ["case/4"] if counts else None})

    def test_a_named_site_is_the_only_one(self):
        look = ("看 樣板商 的入口", "正常")
        self.assertEqual(self.only("乙站", cases=[*CASES, ("其他站", "乙站", "", *look), ("", "", "手機版", *look)]), {"乙站": ["case/4", "case/5"]})  # 空白的沿用上面那一列

    def test_a_title_above_the_cases_is_not_one_of_the_three_cells(self):
        look = ("看 樣板商 的入口", "正常")
        self.assertEqual(self.only("甲站", "Zed9", cases=[*CASES, ("入口", "大廳", "", *look)], title="Zed9"), {"甲站": None, "Zed9": None})
        self.assertEqual(self.only("甲站", "Zed9", cases=[*CASES, ("", "大廳", "", *look)], title="Zed9"), {"甲站": None, "Zed9": ["case/4"]})  # 標題就是主測試項目

    def named(self, *labels, cases):
        paths = several(self, *labels, case_rows=cases_rows([*CASES, *cases]))
        return last_json(call("runs.py", "roles", "--session", paths[0]))["named_sites"]

    def test_sites_named_by_cases_but_not_chosen(self):
        """清單指定要抽測的站，這次沒有選的要說出來，才能問測試人員要不要加。"""
        look = ("看 樣板商 的入口", "正常")
        for name, cases, wanted in (
            ("not_chosen", [("其他站", "丙站", "", *look), ("", "", "手機版", *look), ("", "丁站", "", *look)], ["丙站", "丁站"]),
            ("chosen", [("其他站", " zed9 ", "", *look), ("其他站", "入口", "Zed9", *look)], []),
            ("longer_heading_and_the_same_name_twice", [("其他站抽測", "QX", "", *look), ("其他站", "qx", "", *look)], ["QX"]),
            ("other_headings", [("別的項目", "丙站", "", *look)], []),
            ("no_name", [("其他站", "", "", *look)], []),
        ):
            with self.subTest(name):
                self.assertEqual(self.named("甲站", "Zed9", cases=cases), wanted)

    def test_a_list_without_cases(self):
        path = several(self, "甲站")[0]
        rewrite(path, lambda snapshot: snapshot.update(cases=None), "lists", "test-list.json")
        j = last_json(run("runs.py", "roles", "--session", path))
        self.assertEqual((j["sites"][0]["only"], j["named_sites"]), (None, []))

    def test_there_is_no_list_yet(self):
        path = several(self, "甲站", "乙站")[1]
        for session, says in ((path, "copy-lists"), (path + "-x", "--session")):
            with self.subTest(says):
                r = run("runs.py", "roles", "--session", session)
                self.assertEqual((r.returncode, says in last_json(r)["problems"][0]), (2, True))


class CopyLists(unittest.TestCase):
    """清單只從試算表讀一次，其他站用複製的。"""

    def copy(self, session):
        r = call("runs.py", "copy-lists", "--from", session)
        return r.returncode, last_json(r)

    def ok(self, session):
        code, j = self.copy(session)
        self.assertEqual((code, j["ok"]), (0, True), j)
        return {site["site"]: site["copied"] for site in j["sites"]}

    def refused(self, session):
        code, j = self.copy(session)
        self.assertEqual((code, j["ok"]), (2, False))
        return j["problems"]

    def files(self, session):
        """清單的全部檔案與修改時間。"""
        found = [os.path.join(folder, name) for folder, _, names in os.walk(os.path.join(session, "lists")) for name in names]
        return {os.path.relpath(path, session).replace(os.sep, "/"): os.stat(path).st_mtime_ns for path in found}

    def test_every_other_site_gets_the_same_list(self):
        paths = several(self, "甲站", "乙站", "丙站")
        r = run("runs.py", "copy-lists", "--from", paths[0])
        self.assertEqual(last_json(r), {"ok": True, "sites": [{"site": label, "session": path, "copied": True} for label, path in zip(("乙站", "丙站"), paths[1:])]})
        for path in paths[1:]:
            self.assertEqual((snap(path)["sha256"], build_snapshot.is_current(path, snap(path)), sorted(self.files(path))), (snap(paths[0])["sha256"], True, sorted(self.files(paths[0]))))

    def test_again_changes_nothing(self):
        paths = several(self, "甲站", "乙站")
        self.ok(paths[0])
        before = self.files(paths[1])
        self.assertEqual(self.ok(paths[0]), {"乙站": False})
        self.assertEqual(self.files(paths[1]), before)

    def test_a_copy_that_was_not_finished_is_done_again(self):
        """清單存檔最後才寫：沒有它的，或讀到的分頁少了的，都重新複製。"""
        paths = several(self, "甲站", "乙站")
        self.ok(paths[0])
        for gone in ("lists/test-list.json", "lists/raw/index-book.json"):
            with self.subTest(gone):
                os.remove(os.path.join(paths[1], gone))
                self.assertEqual(self.ok(paths[0]), {"乙站": True})
                self.assertTrue(build_snapshot.is_current(paths[1], snap(paths[1])))

    def test_only_what_the_list_is_made_of(self):
        """填表單前後另外讀的分頁，各站自己讀，不複製。"""
        paths = several(self, "甲站", "乙站")
        put_capture(self, os.path.join(paths[0], "lists", "raw"), "before-fill", [["1"]])
        self.ok(paths[0])
        self.assertEqual(set(self.files(paths[0])) - set(self.files(paths[1])), {"lists/raw/before-fill.json"})

    def test_a_site_with_a_different_list(self):
        paths = several(self, "甲站", "乙站", "丙站")
        other, _, _ = case_session(self, items=ITEMS[:3])
        shutil.copytree(os.path.join(other, "lists"), os.path.join(paths[2], "lists"), dirs_exist_ok=True)
        before = self.files(paths[2])
        problem, = self.refused(paths[0])
        self.assertRegex(problem, "「丙站」.*不同的清單.*test-list.json")
        self.assertEqual((self.files(paths[1]), self.files(paths[2])), ({}, before))  # 一站不行，全部都還沒複製
        os.remove(os.path.join(paths[2], "lists", "test-list.json"))  # 照說明做
        self.assertEqual(self.ok(paths[0]), {"乙站": True, "丙站": True})

    def test_the_first_site_has_to_be_ready(self):
        paths = several(self, "甲站", "乙站")
        recapture = {"key": "checklist-電子", "book_id": "BOOKTMPL0001", "gid": "21"}
        put_capture(self, os.path.join(paths[0], "lists", "raw"), recapture["key"], checklist_rows(ITEMS[:3]), book_id=recapture["book_id"], gid=recapture["gid"])
        self.assertIn("build_snapshot.py", self.refused(paths[0])[0])  # 重新讀過分頁，還沒重新整理清單
        self.assertIn("build_snapshot.py", self.refused(paths[1])[0])  # 還沒有清單
        self.assertIn("--from", self.refused(paths[0] + "-x")[0])
        self.assertEqual(self.files(paths[1]), {})

    def test_sites_with_different_templates(self):
        """清單由公版來：公版不同的站不能用同一份。"""
        for key, old, new in (("TEMPLATE_BOOK", "BOOKTMPL0001", "BOOKTMPL0002"), ("TEMPLATE_CASES_NAME", "樣板商", "別的名稱"), ("TEMPLATE_BUGLIST", "BOOKBUGS0001", "BOOKBUGS0002")):
            with self.subTest(key):
                paths = several(self, "甲站", "乙站", envs={"乙站": site_env("乙站", TEMPLATE_LINES.replace(old, new))})
                self.assertRegex(self.refused(paths[0])[0], "「乙站」.*公版.*不同")
                self.assertEqual(self.files(paths[1]), {})

    def test_the_copy_is_checked(self):
        paths = several(self, "甲站", "乙站")
        with mock.patch.object(build_snapshot, "build", return_value={**snap(paths[0]), "sha256": "0" * 64}):
            self.assertIn("「乙站」", self.refused(paths[0])[0])
        self.assertNotIn("lists/test-list.json", self.files(paths[1]))

    def test_a_file_that_cannot_be_written(self):
        paths = several(self, "甲站", "乙站")
        with mock.patch("os.replace", side_effect=PermissionError(13, "正在使用中", paths[1])):
            self.assertRegex(self.refused(paths[0])[0], "寫不進 .*正在使用中")

    def test_only_one_site(self):
        self.assertEqual(self.ok(several(self, "甲站")[0]), {})


SITE_CASE = ("其他站", "乙站", "", "看 樣板商 的入口", "正常")
LOOK = dict(kind="visual", needs=["look"])
JUDGED_BY_AI = "每一項通不通過與金額都由 AI 看畫面判定，程式沒有另外計算或比對；這份只把各站的結果放在一起"
# AI 看到兩邊的名稱不同、寫成未通過的結果列。程式不比對文字，結果就是 AI 寫的
NAMES_DIFFER = dict(verdict="fail", observed={"looked_at": "前台與後台的遊戲商名稱", "seen": "前台寫「甲」，後台寫「別的」，兩邊不同"})


class CopyPlan(unittest.TestCase):
    """測法只寫一次：其他站用第一站的項目，入口、遊戲、會員、設定換成自己的。"""

    def copy(self, first, to, parts):
        path = os.path.join(temp_dir(self), "parts.json")
        write_json(path, parts)
        r = run("runs.py", "copy-plan", "--from", first, "--to", to, "--file", path)
        return r.returncode, last_json(r)

    def refused(self, first, to, parts):
        code, j = self.copy(first, to, parts)
        self.assertEqual((code, j["ok"]), (2, False), j)
        return j["problems"]

    def test_the_tests_are_the_same_and_the_rest_is_its_own(self):
        paths = with_lists(self, "甲站", "乙站")
        first, own = mk_plan(paths[0]), own_parts(paths[1], 2)
        own["settings"] = [setting(target="7002/1")]
        own["entries"] = edit("遊戲動畫#1", needs=["look", "settings"])([entry for entry in first["entries"] if entry["id"].endswith("遊戲動畫#1")])
        code, j = self.copy(paths[0], paths[1], own)
        self.assertEqual((code, j), (0, {"ok": True, "problems": [], "counts": {"entries": 9, "will_test": 7, "skipped": {"other_site": 2}}}))
        made = load(paths[1], "plan.json")
        self.assertEqual({key: made[key] for key in ("members", "settings", "only")}, {"members": own["members"], "settings": own["settings"], "only": None})
        self.assertEqual(made["providers"], [{**own["providers"][0], "type": "電子"}])
        self.assertEqual(made["entries"], [entry if not entry["id"].endswith("遊戲動畫#1") else own["entries"][0] for entry in mk_plan(paths[0])["entries"]])
        self.assertEqual({key: made[key] for key in ("schema", "snapshot_sha256", "platform")}, {key: first[key] for key in ("schema", "snapshot_sha256", "platform")})

    def test_problems_are_listed_like_the_plan_checker_does(self):
        """有問題的計畫留著，讓 AI 直接改；列出的內容跟 plan_validate.py 相同。"""
        paths = with_lists(self, "甲站", "乙站")
        mk_plan(paths[0])
        own = own_parts(paths[1], 2)
        own["providers"][0]["entrances"][0]["main"] = False
        code, j = self.copy(paths[0], paths[1], own)
        self.assertEqual((code, [found["code"] for found in j["problems"]]), (1, ["entrance_main"]))
        self.assertEqual(j, last_json(run("plan_validate.py", "--session", paths[1])))

    def test_a_provider_the_first_site_does_not_have(self):
        paths = with_lists(self, "甲站", "乙站")
        mk_plan(paths[0])
        own = own_parts(paths[1], 2)
        own["providers"][0]["name"] = "乙"
        code, j = self.copy(paths[0], paths[1], own)
        self.assertEqual((code, "provider_mismatch" in [found["code"] for found in j["problems"]]), (1, True))

    def test_a_site_that_tests_only_its_cases(self):
        """指定在這一站測的 case，第一站寫的是要在別的站測；帶過去要改成會測，不然那一站等於什麼都沒測。"""
        paths = with_lists(self, "甲站", "乙站", case_rows=cases_rows([*CASES, SITE_CASE]))
        elsewhere = edit("case/4", method={"source": "case", "text": "看入口"}, will_test=False, skip_reason="other_site", **LOOK)
        mk_plan(paths[0], entries=elsewhere)
        copied = [entry for entry in load(paths[0], "plan.json")["entries"] if entry["id"] == "case/4"]
        for given in ([], copied):  # 沒有另外給，或照抄第一站的
            with self.subTest(given=len(given)):
                code, j = self.copy(paths[0], paths[1], few_items(paths[1], 2, entries=given))
                self.assertEqual((code, j["counts"]), (0, {"entries": 1, "will_test": 1, "skipped": {}}))
                made = load(paths[1], "plan.json")
                self.assertEqual((made["only"], [(entry["id"], entry["will_test"], entry["skip_reason"]) for entry in made["entries"]]), (["case/4"], [("case/4", True, None)]))

    def test_only_what_was_said_to_be_tested_elsewhere_is_turned_on(self):
        """測試人員指定不測的，到了那一站還是不測。"""
        paths = with_lists(self, "甲站", "乙站", case_rows=cases_rows([*CASES, SITE_CASE, ("其他站", "乙站", "手機版", "看 樣板商 的圖", "正常")]))
        mk_plan(paths[0], entries=lambda es: edit("case/4", will_test=False, skip_reason="tester_excluded", skip_quote="這項不用")(
            edit("case/5", method={"source": "case", "text": "看圖"}, will_test=False, skip_reason="other_site")(es)))
        code, j = self.copy(paths[0], paths[1], few_items(paths[1], 2))
        self.assertEqual((code, j["counts"]), (0, {"entries": 2, "will_test": 1, "skipped": {"tester_excluded": 1}}))

    def test_a_case_that_has_no_method_yet_is_a_problem(self):
        paths = with_lists(self, "甲站", "乙站", case_rows=cases_rows([*CASES, SITE_CASE]))
        mk_plan(paths[0], entries=edit("case/4", method={"source": "case", "text": ""}, will_test=False, skip_reason="other_site"))
        code, j = self.copy(paths[0], paths[1], few_items(paths[1], 2))
        self.assertEqual((code, [(found["code"], found["id"]) for found in j["problems"]]), (1, [("method_missing", "case/4")]))
        written = edit("case/4", method={"source": "case", "text": "看入口"}, will_test=True, skip_reason=None)(load(paths[0], "plan.json")["entries"][-1:])
        self.assertEqual(self.copy(paths[0], paths[1], few_items(paths[1], 2, entries=written))[0], 0)

    def test_entries_the_site_does_not_need_are_a_problem(self):
        """給了用不到的項目，或清單沒有的，要說出來，不能當作沒看到。"""
        paths = with_lists(self, "甲站", "乙站", case_rows=cases_rows([*CASES, SITE_CASE]))
        entries = mk_plan(paths[0])["entries"]
        extra = [entry for entry in entries if entry["id"] == "case/1"]
        code, j = self.copy(paths[0], paths[1], few_items(paths[1], 2, entries=[*extra, {**extra[0], "id": "case/99"}]))
        self.assertEqual((code, [found["code"] for found in j["problems"]]), (1, ["item_not_in_only", "item_unknown"]))

    def test_the_tester_chose_a_few_items(self):
        """這次只測幾項的，每一站都一樣。"""
        paths = with_lists(self, "甲站", "乙站")
        chosen = ["電子/測試內容/遊戲入口圖#1"]
        mk_plan(paths[0], only=chosen)
        self.assertEqual(self.copy(paths[0], paths[1], own_parts(paths[1], 2))[0], 0)
        made = load(paths[1], "plan.json")
        self.assertEqual((made["only"], {entry["id"] for entry in made["entries"]}), (chosen, {*chosen, "case/2"}))

    def test_from_a_site_that_tests_only_its_cases(self):
        """拿只測指定 case 的那一站當第一站：全部都要測的站不能也變成只測那幾項。"""
        paths = with_lists(self, "甲站", "乙站", case_rows=cases_rows([*CASES, SITE_CASE]))
        parts = few_items(paths[1], 2)
        mk_plan(paths[1], only=["case/4"], providers=[{**parts["providers"][0], "type": "電子"}])
        code, j = self.copy(paths[1], paths[0], own_parts(paths[0], 1))
        self.assertEqual((code, load(paths[0], "plan.json")["only"], {found["code"] for found in j["problems"]}), (1, None, {"item_missing", "launch_missing"}))

    def test_red_samples_write_nothing(self):
        paths = with_lists(self, "甲站", "乙站", "丙站")
        own, plan = own_parts(paths[1], 2), mk_plan(paths[0])
        other = with_lists(self, "甲站", "乙站")
        mk_plan(other[0])
        bad, no_shape = with_lists(self, "甲站", "乙站"), with_lists(self, "甲站", "乙站")
        mk_plan(bad[0], platform="MOBILE")
        mk_plan(no_shape[0], entries=[{}])
        for name, first, to, parts, says in (
            ("itself", paths[0], paths[0], own, "--to"),
            ("another_test", paths[0], other[1], own, "--to"),
            ("no_plan_yet", paths[2], paths[1], own, "「丙站」還沒有計畫"),
            ("the_first_plan_has_a_problem", bad[0], bad[1], own_parts(bad[1], 2), "「甲站」的計畫還有問題"),
            ("the_first_plan_is_not_complete", no_shape[0], no_shape[1], own_parts(no_shape[1], 2), "「甲站」的計畫還有問題"),
            ("a_key_is_missing", paths[0], paths[1], {key: value for key, value in own.items() if key != "settings"}, "--file：settings 不對"),
            ("a_key_too_many", paths[0], paths[1], {**own, "only": ["case/1"]}, "--file：only 不對"),
            ("not_an_object", paths[0], paths[1], [own], "--file：providers、members、settings、entries 不對"),
            ("empty", paths[0], paths[1], None, "--file：providers、members、settings、entries 不對"),
            ("providers_is_not_a_list", paths[0], paths[1], {**own, "providers": own["providers"][0]}, "--file：providers 不對"),
            ("entries_without_id", paths[0], paths[1], {**own, "entries": [{"will_test": True}]}, "--file：entries 不對"),
            ("the_same_entry_twice", paths[0], paths[1], {**own, "entries": plan["entries"][:1] * 2}, f"--file：entries 裡 {plan['entries'][0]['id']} 寫了不只一次"),
        ):
            with self.subTest(name):
                self.assertIn(says, self.refused(first, to, parts)[0])
                self.assertFalse(first != to and os.path.exists(os.path.join(to, "plan.json")))
        self.assertEqual(load(paths[0], "plan.json"), plan)
        self.assertEqual(self.refused(bad[0], bad[1], own_parts(bad[1], 2))[1:], run("plan_validate.py", "--session", bad[0]).stderr.replace("錯誤：", "").splitlines()[:1])  # 是什麼問題也列出來

    def test_the_file_cannot_be_read(self):
        paths = with_lists(self, "甲站", "乙站")
        mk_plan(paths[0])
        broken = os.path.join(temp_dir(self), "parts.json")
        write_text(broken, "{")
        for path in (broken, broken + ".x"):
            r = call("runs.py", "copy-plan", "--from", paths[0], "--to", paths[1], "--file", path)
            self.assertEqual((r.returncode, last_json(r)["problems"][0].startswith("--file：讀不到")), (2, True), r.stdout)

    def test_sites_with_different_lists(self):
        paths = several(self, "甲站", "乙站")
        write_json(os.path.join(paths[0], "evidence", "games-甲.json"), {"provider": "甲", "games": ["G1"], "captured_at": common.now_ts()})
        mk_plan(paths[0], members=MEMBERS[:1])
        own = {"providers": [], "members": [], "settings": [], "entries": []}
        self.assertIn("copy-lists", self.refused(paths[0], paths[1], own)[0])  # 那一站還沒有清單
        other, _, _ = case_session(self, items=ITEMS[:3])
        shutil.copytree(os.path.join(other, "lists"), os.path.join(paths[1], "lists"), dirs_exist_ok=True)
        self.assertRegex(self.refused(paths[0], paths[1], own)[0], "「乙站」的清單跟「甲站」不同.*copy-lists")

    def test_a_file_that_cannot_be_written(self):
        paths = with_lists(self, "甲站", "乙站")
        mk_plan(paths[0])
        path = os.path.join(temp_dir(self), "parts.json")
        write_json(path, own_parts(paths[1], 2))
        with mock.patch("os.replace", side_effect=PermissionError(13, "正在使用中", paths[1])):
            r = call("runs.py", "copy-plan", "--from", paths[0], "--to", paths[1], "--file", path)
        self.assertEqual(r.returncode, 2)
        self.assertRegex(last_json(r)["problems"][0], "寫不進 .*正在使用中")


class AllSites(unittest.TestCase):
    """全部站點的報告與進度：每一站都看得到，還沒測的、只測幾項的都寫清楚。"""

    def setUp(self):
        self.home = temp_dir(self)

    def sites(self, *labels, plan=None, parts=None, **lists):
        """各站都有計畫、都確認過，還沒有結果。parts 是 {站點: 產生那一站自己的部分的函式}，None 是還沒有計畫。"""
        paths = with_lists(self, *labels, **lists)
        mk_plan(paths[0], **(plan or {}))
        approve(self, paths[0], self.home)
        for number, (label, path) in enumerate(zip(labels[1:], paths[1:]), 2):
            made = {"乙站": own_parts, **(parts or {})}.get(label)
            if made:
                file = os.path.join(temp_dir(self), "parts.json")
                write_json(file, made(path, number))
                r = call("runs.py", "copy-plan", "--from", paths[0], "--to", path, "--file", file)
                self.assertEqual(r.returncode, 0, r.stdout)
                approve(self, path, self.home)
        return paths

    def report(self, session):
        r = call("runs.py", "report", "--session", session)
        self.assertEqual(r.returncode, 0, r.stdout)
        file = last_json(r)["file"]
        text = read_text(file)
        self.assertNotIn("None", text)
        self.assertIn(f"\n- {JUDGED_BY_AI}\n", text)  # 全部通過、什麼都還沒測時也要寫
        return file, text

    def row(self, text, name):
        """表格裡這一項的每一格；沒有列出來是 None。"""
        found = [line for line in text.splitlines() if line.startswith(f"| {name} |")]
        return [each.strip() for each in found[0].strip("|").split("|")][1:] if found else None

    def test_every_site_has_a_column(self):
        """甲站測完，乙站有一項未通過，丙站還沒有計畫。"""
        paths = self.sites("甲站", "乙站", "丙站", items=LOOK_ONLY["items"], case_rows=LOOK_ONLY["case_rows"])
        fill_all(self, paths[0])
        review_all(self, paths[0])
        fill_all(self, paths[1], skip=("廠商名稱#1", "遊戲動畫#1"))
        for _ in range(2):  # 未通過要再做一次才算
            self.assertEqual(add_row(self, paths[1], "廠商名稱#1", **NAMES_DIFFER).returncode, 0)
        review_all(self, paths[1])
        r = run("runs.py", "report", "--session", paths[1])
        file = last_json(r)["file"]
        run_id = load(paths[0], "session.json")["run"]["id"]
        self.assertEqual((r.returncode, file), (0, common.absolute(os.path.join(os.path.dirname(paths[0]), f"checklist-{run_id}-全部站點.md"))))
        text = read_text(file)
        self.assertIn("\n- 甲站\n  - 甲（電子）：完成；全檢表 通過 4；Case 通過 2；事前確認 已回答 1\n", text)
        self.assertIn("\n- 乙站\n  - 甲（電子）：還沒完成，還有 1 件可以做；全檢表 通過 2、未通過 1、沒測 1；Case 通過 2；事前確認 已回答 1\n", text)
        self.assertIn("\n- 丙站：還沒有計畫，每一項都還沒測\n", text)
        self.assertIn("\n| 項目 | 甲站 | 乙站 | 丙站 |\n| --- | --- | --- | --- |\n", text)
        self.assertEqual(self.row(text, "廠商名稱"), ["通過", "未通過", "還沒測"])
        self.assertEqual(self.row(text, "遊戲動畫"), ["通過", "沒測：還沒有紀錄", "還沒測"])
        self.assertEqual([line.split(" | ")[0] for line in text.splitlines() if line.startswith("| ")][2:], ["| 廠商名稱", "| 遊戲動畫"])  # 其他的不列
        self.assertIn("\n- 另外 4 項在甲站、乙站都通過；丙站還沒測\n- 事前確認 1 題，甲站、乙站的答案相同；丙站還沒測\n", text)

    def test_a_site_that_tests_only_its_cases(self):
        """乙站只測指定的那一項：其他的不能看起來像乙站也通過。"""
        elsewhere = edit("case/3", method={"source": "case", "text": "看入口"}, will_test=False, skip_reason="other_site", **LOOK)
        paths = self.sites("甲站", "乙站", plan={"entries": elsewhere}, parts={"乙站": few_items}, items=LOOK_ONLY["items"], case_rows=cases_rows([*CASES[:2], SITE_CASE]))
        for path in paths:
            fill_all(self, path)
            review_all(self, path)
        _, text = self.report(paths[0])
        self.assertIn("\n- 乙站：只測指定的 1 項，清單的其他項目不在這一站的範圍\n  - 甲（電子）：完成；Case 通過 1\n", text)
        self.assertEqual(self.row(text, "Case 3 其他站／乙站：看 甲 的入口"), ["沒測：要在別的站測", "通過"])
        self.assertIsNone(self.row(text, "廠商名稱"))
        self.assertIn("\n- 另外 6 項在甲站都通過；不在乙站的範圍\n", text)
        self.assertEqual(add_row(self, paths[0], "廠商名稱#1", **NAMES_DIFFER).returncode, 0)
        self.assertEqual(self.row(self.report(paths[0])[1], "廠商名稱"), ["沒測：未通過只出現一次，還沒重現", "不在這一站的範圍"])

    def test_a_site_that_did_all_it_can(self):
        """能做的都做完、還有不會測的項目：不能寫成完成，也不能寫還有 0 件可以做。"""
        alone = dict(needs=["look", "bet", "second_account"], skip_reason="no_account")
        paths = self.sites("甲站", "乙站", plan={"members": MEMBERS[:1], "entries": lambda es: edit("case/3", **alone)(edit("金額顯示#1", **alone)(es))}, parts={"乙站": None})
        fill_all(self, paths[0])
        review_all(self, paths[0])
        self.assertIn("  - 甲（電子）：還沒完成：能做的都做完了，還有項目沒有測；", self.report(paths[0])[1])

    def test_results_that_someone_still_has_to_look_at(self):
        """複查看到的不同的、第一次判定沒有這個功能的，都不是通過：要列在表格裡，並寫出原因。"""
        paths = self.sites("甲站", "乙站")
        self.assertEqual(add_row(self, paths[0], "廠商名稱#1").returncode, 0)
        review_all(self, paths[0], real="fail")  # AI 寫通過，複查從截圖看到的是未通過
        not_there = dict(verdict="no_feature", observed={"searched": [{"place": "遊戲選單", "evidence": 0}]})
        self.assertEqual(add_row(self, paths[1], "廠商名稱#1", **not_there).returncode, 0)
        review_all(self, paths[1])
        import status  # 用到才匯入：算狀態的程式有問題時，這個檔案其他的測試照樣能跑
        why = status.REASON_LABELS
        self.assertEqual(self.row(self.report(paths[0])[1], "廠商名稱"), [f"沒測：{why['auditor_disagrees']}", f"無此功能：{why['first_no_feature']}"])

    def test_a_setting_that_was_not_put_back(self):
        """後台有一筆設定還沒改回：那一站不算完成，而且要說是哪一筆，不能只寫還有 1 件可以做。"""
        paths = self.sites("甲站", "乙站", plan={"settings": [setting()]}, parts={"乙站": None}, **LOOK_ONLY)
        site, file = load(paths[0], "config.json")["site"], os.path.join(temp_dir(self), "open.json")
        hosts = ("--front-host", site["front_host"], "--admin-host", site["admin_host"])

        def change(**over):
            """記下要改一筆設定，回傳它的編號。"""
            cells = [{"name": "狀態", "from": "關", "to": "開"}]
            write_json(file, {"setting": "S1", "page": "遊戲維護設定", "target": "9001/1", "cells": cells, "shots": [evidence(paths[0])], **over})
            r = call("settings.py", "open", "--session", paths[0], *hosts, "--file", file, home=self.home)
            self.assertEqual(r.returncode, 0, r.stdout)
            return last_json(r)["id"]

        self.assertEqual(change(), "T1")
        self.assertIn("\n- 甲站：後台還有 1 筆設定沒改回（T1）；還沒開始測，每一項都還沒測\n", self.report(paths[0])[1])
        fill_all(self, paths[0])
        review_all(self, paths[0])
        self.assertIn("\n- 甲站：後台還有 1 筆設定沒改回（T1）\n  - 甲（電子）：還沒完成，還有 1 件可以做；全檢表 通過 4；", self.report(paths[1])[1])
        self.assertEqual(call("settings.py", "close", "--session", paths[0], "--id", "T1", "--shot", evidence(paths[0]), home=self.home).returncode, 0)
        self.assertIn("\n- 甲站\n  - 甲（電子）：完成；", self.report(paths[0])[1])
        self.assertEqual(change(restore=False), "T2")  # 不用改回的（例如補測試額度）不算
        self.assertIn("\n- 甲站\n  - 甲（電子）：完成；", self.report(paths[0])[1])

    def test_answers_that_differ(self):
        paths = self.sites("甲站", "乙站")
        for path, answer in zip(paths, "是否"):
            self.assertEqual(add_row(self, path, "是否有大廳#1", observed={"answer": answer}).returncode, 0)
            review_all(self, path)
        self.assertEqual(self.row(self.report(paths[0])[1], "是否有大廳"), ["已回答：是", "已回答：否"])

    def test_games_that_failed_and_games_without_a_result(self):
        """各站測的遊戲不同，寫出是哪幾款；整項未通過、還有遊戲沒測完的也要看得到。"""
        paths = self.sites("甲站", "乙站")
        for _ in range(2):
            self.assertEqual(add_row(self, paths[0], "遊戲入口圖#1", target={"game": "1G1", "entrance": None}, verdict="fail").returncode, 0)
        review_all(self, paths[0])
        self.assertEqual(self.row(self.report(paths[0])[1], "遊戲入口圖"), ["未通過（1G1）；還沒有結果：1G2、1G3、1G4、1G5", "還沒測"])

    def test_a_result_that_does_not_count_yet(self):
        """只有一筆還沒重現的未通過：這一站已經開始測了，那一項也要看得到。"""
        paths = self.sites("甲站", "乙站")
        self.assertEqual(add_row(self, paths[1], "廠商名稱#1", **NAMES_DIFFER).returncode, 0)
        text = self.report(paths[0])[1]
        self.assertIn("\n- 甲站：還沒開始測，每一項都還沒測\n- 乙站\n", text)
        self.assertEqual(self.row(text, "廠商名稱"), ["還沒測", "沒測：未通過只出現一次，還沒重現"])

    def test_nothing_has_been_tested_yet(self):
        """每一項都還沒測時，不用把整份清單列一遍，但不能看起來像沒有問題。"""
        paths = self.sites("甲站", "乙站")
        _, text = self.report(paths[0])
        for label in ("甲站", "乙站"):
            self.assertIn(f"\n- {label}：還沒開始測，每一項都還沒測\n", text)
        self.assertNotIn("| 項目 |", text)
        self.assertNotIn("都通過", text)

    def test_a_plan_that_is_not_confirmed(self):
        paths = self.sites("甲站", "乙站")
        fill_all(self, paths[0])
        os.remove(os.path.join(paths[0], "plan-approval.json"))
        self.assertIn("\n- 甲站：還沒有記下開始測試（先執行 plan_approve.py approve；不用請測試人員確認計畫）\n  - 甲（電子）：還沒完成", self.report(paths[1])[1])

    def test_a_site_that_cannot_be_read(self):
        """有一站的紀錄壞掉，其他站照樣要看得到。"""
        paths = self.sites("甲站", "乙站")
        fill_all(self, paths[0])
        write_text(os.path.join(paths[1], "plan.json"), "{")
        _, text = self.report(paths[0])
        self.assertRegex(text, "\n- 乙站：紀錄讀不出來（JSONDecodeError.*），這份報告沒有它的結果\n")
        self.assertEqual(self.row(text, "金額顯示"), ["沒測：要在別的站測", "讀不出來"])

    def test_sites_with_different_lists(self):
        """清單不同時，同一個項次可能是別的 case。"""
        paths = self.sites("甲站", "乙站")
        for path in paths:
            self.assertEqual(add_row(self, path, "廠商名稱#1").returncode, 0)
        words = "乙站的清單跟甲站不同，同一個項次可能是不同的 case"
        self.assertNotIn(words, self.report(paths[0])[1])
        recapture_cases(self, paths[1], cases_rows([CASES[1], CASES[0], CASES[2]]))
        self.assertIn(words, self.report(paths[0])[1])

    def test_text_from_the_list_stays_in_its_cell(self):
        paths = self.sites("甲站", "乙站", items=[("名稱|圖 <b>", "說明"), *ITEMS[1:]])
        self.assertEqual(add_row(self, paths[0], "廠商名稱#1").returncode, 0)
        line = next(line for line in self.report(paths[0])[1].splitlines() if line.startswith("| 名稱"))
        self.assertEqual(line, "| 名稱\\|圖 \\<b\\> | 沒測：還沒有紀錄 | 還沒測 |")

    def test_only_one_site(self):
        """只有一站時不另外產生：看那一站的報告。"""
        path = self.sites("甲站")[0]
        self.assertEqual(last_json(run("runs.py", "report", "--session", path)), {"ok": True, "file": None})
        self.assertEqual([name for name in os.listdir(os.path.dirname(path)) if name.endswith(".md")], [])

    def test_red_samples(self):
        paths = self.sites("甲站", "乙站")
        for action in ("report", "list"):
            with self.subTest(action):
                r = run("runs.py", action, "--session", paths[0] + "-x")
                self.assertEqual((r.returncode, last_json(r)["problems"][0].startswith("--session")), (2, True))
        with mock.patch("os.replace", side_effect=PermissionError(13, "正在使用中", "x.md")):
            r = call("runs.py", "report", "--session", paths[0])
        self.assertEqual(r.returncode, 2)
        self.assertRegex(last_json(r)["problems"][0], "寫不進 .*正在使用中")

    def test_progress_of_every_site(self):
        paths = self.sites("甲站", "乙站", "丙站")
        fill_all(self, paths[0])
        review_all(self, paths[0])
        os.remove(os.path.join(paths[1], "plan-approval.json"))
        r = run("runs.py", "list", "--session", paths[2])
        self.assertEqual(r.returncode, 0, r.stderr)
        sites = last_json(r)["sites"]
        self.assertEqual([(site["site"], site["session"], site["browser"]) for site in sites], [(site.label, site.session, site.browser) for site in runs.sites_of(paths[0])])
        self.assertEqual([(site["approved"], site["completion"], site["can_do"]) for site in sites], [(True, {"甲": "complete"}, {"甲": 0}), (False, {"甲": "incomplete"}, {"甲": 7}), (False, {}, {})])


# 每一項由 AI 看畫面判定以後拿掉的程式（scripts/checklist/<名稱>.py）：之後會搬走，這一組的程式不能再用到
REMOVED = ("bets", "bet_rules", "bet_checks", "bills", "judges", "judge_base", "judge_reports", "facts", "facts_status", "facts_report",
           "setting_rules", "page_capture", "clicks")
# 先讓這幾支程式一匯入就找不到，再執行後面給的那一支：跟檔案已經搬走一樣
AS_IF_GONE = """
import os, runpy, sys
gone = set(sys.argv[1].split(","))
class Gone:
    def find_spec(self, name, path=None, target=None):
        if name in gone:
            raise ModuleNotFoundError(f"No module named {name!r}", name=name)
sys.meta_path.insert(0, Gone())
sys.argv = sys.argv[2:]
sys.path.insert(0, os.path.dirname(os.path.abspath(sys.argv[0])))
runpy.run_path(sys.argv[0], run_name="__main__")
"""


def run_without_removed(script, *args):
    """同 run()，但拿掉的程式當成已經搬走。script 是 scripts/checklist 裡的檔名，或別處的完整路徑。"""
    env = {**os.environ, "PYTHONUTF8": "0"}
    env.pop("PYTHONIOENCODING", None)
    p = subprocess.run([sys.executable, "-c", AS_IF_GONE, ",".join(REMOVED), os.path.join(CK, script), *args], cwd=ROOT, env=env, capture_output=True)
    return subprocess.CompletedProcess(p.args, p.returncode, p.stdout.decode("utf-8", "replace"), p.stderr.decode("utf-8", "replace"))


class RemovedPrograms(unittest.TestCase):
    """拿掉的程式搬走以後，這一組的每一個指令照樣能做。"""

    def ok(self, script, *args):
        r = run_without_removed(script, *args)
        self.assertEqual(r.returncode, 0, r.stdout + r.stderr)
        return last_json(r)

    def test_a_removed_program_cannot_be_loaded(self):
        """正對照：樣本真的擋得住。用到拿掉的程式就失敗，並說出是哪一支。"""
        script = os.path.join(temp_dir(self), "uses.py")
        for name in REMOVED:
            with self.subTest(name):
                write_text(script, f"import {name}\n")
                r = run_without_removed(script)
                self.assertEqual((r.returncode, f"No module named '{name}'" in r.stderr), (1, True), r.stderr)
        write_text(script, "import sys\nsys.path.insert(0, sys.argv[1])\nimport common\n")  # 留著的程式照樣能用
        r = run_without_removed(script, CK)
        self.assertEqual(r.returncode, 0, r.stderr)

    def test_starting_a_test_needs_only_its_own_programs(self):
        """建立資料夾、看各站測什麼、複製清單，連檢查計畫、算狀態、寫報告的程式都用不到：那幾支有問題時，這幾件事照樣能做。"""
        others = ("plan_validate", "kinds", "status", "states", "summary", "sites_report", "plan_approve", "plan_render", "checks_validate", *REMOVED)
        code = "import json, sys; sys.path.insert(0, sys.argv[1]); import config, runs, session_init, sites; print(json.dumps(sorted(set(sys.modules) & set(sys.argv[2:]))))"
        p = subprocess.run([sys.executable, "-c", code, CK, *others], capture_output=True, text=True)
        self.assertEqual((p.returncode, p.stdout.strip()), (0, "[]"), p.stderr)

    def test_settings_folders_and_lists(self):
        root, home = temp_dir(self), temp_dir(self)
        site = ("--label", "甲站", "--front", "https://dev-a.example.com/lobby", "--admin", "dev-a-admin.example.com", "--accounts", "member01,agent01")
        given = dict(line.split("=", 1) for line in TEMPLATE_LINES.splitlines())  # 公版跟其他樣本用同一份
        templates = [arg for option, key in (("--book", "TEMPLATE_BOOK"), ("--cases", "TEMPLATE_CASES"), ("--cases-types", "TEMPLATE_CASES_TYPES"),
                                             ("--cases-name", "TEMPLATE_CASES_NAME"), ("--buglist", "TEMPLATE_BUGLIST")) for arg in (option, given[key])]
        self.assertEqual(self.ok("sites.py", "templates", *templates, "--dir", home)["templates"]["ready"], True)
        env = self.ok("sites.py", "add", *site, "--dir", home)["site"]["env"]
        self.assertEqual([each["env"] for each in self.ok("sites.py", "list", "--dir", home)["sites"]], [env])
        self.assertEqual(self.ok("config.py", "--env", env)["site"]["label"], "甲站")
        first = self.ok("session_init.py", "--env", env, "--mode", "regression", "--book", GOOD_BOOK, "--images", "none", "--root", root)["session"]
        other = write_env(self, site_env("乙站"))
        self.assertEqual([each["site"] for each in self.ok("session_init.py", "--add-to", first, "--env", other)["sessions"]], ["甲站", "乙站"])
        paths = several(self, "甲站", "乙站")
        self.assertEqual([each["copied"] for each in self.ok("runs.py", "copy-lists", "--from", paths[0])["sites"]], [True])
        self.assertEqual([each["only"] for each in self.ok("runs.py", "roles", "--session", paths[1])["sites"]], [None, None])

    def test_plans_progress_and_the_report_of_all_sites(self):
        """這三個指令還會用到檢查計畫、算狀態、寫報告的程式；它們也不能再用到拿掉的。"""
        paths = with_lists(self, "甲站", "乙站")
        mk_plan(paths[0])
        file = os.path.join(temp_dir(self), "parts.json")
        write_json(file, own_parts(paths[1], 2))
        self.assertEqual(self.ok("runs.py", "copy-plan", "--from", paths[0], "--to", paths[1], "--file", file)["problems"], [])
        self.assertEqual([each["error"] for each in self.ok("runs.py", "list", "--session", paths[0])["sites"]], [None, None])
        self.assertEqual(read_text(self.ok("runs.py", "report", "--session", paths[1])["file"]).count("還沒開始測"), 2)


if __name__ == "__main__":
    unittest.main()
