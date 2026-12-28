# -*- coding: utf-8 -*-
"""audit.py：複查包看不到原結果，混入的空白圖沒被抓到時整次作廢。

資料全部是編造的；要驗證的那一次用命令列執行，準備樣本的在同一個行程裡執行，純函式直接呼叫。
"""

import os, sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from checklist_samples import *  # noqa: E402,F403


class Audit(unittest.TestCase):
    def setUp(self):
        self.s = self.fresh(
            "case/1", ("遊戲入口圖#1", "G1"), ("遊戲入口圖#1", "G2"), "廠商名稱#1"
        )  # the last one is judged by the program: not reviewed

    def fresh(self, *rows):
        s, home = std_session(self)
        mk_plan(s)
        approve(self, s, home)
        for x in rows:
            self.assertEqual(
                (add_row(self, s, x) if isinstance(x, str) else add_row(self, s, x[0], target={"game": x[1], "entrance": None})).returncode, 0
            )
        return s

    def prepare(self, s=None):
        s = s or self.s
        j = last_json(run("audit.py", "prepare", "--session", s))
        d = os.path.join(s, "audit", f"package-{j['package']}")
        return d, load(d, "package.json"), load(s, "audit", f".key-{j['package']}.json")

    def answer(self, d, pkg, key, planted="cannot_judge", real=None, drop=None, seen="看到…", extra=(), s=None):
        rs = [
            {
                "audit_id": e["audit_id"],
                "reading": planted if e["audit_id"] in key["planted"] else (real or key["real"][e["audit_id"]]["expected"]),
                "seen": seen,
                "reason": "",
            }
            for e in pkg["entries"]
            if e["audit_id"] != drop
        ] + list(extra)
        write_json(os.path.join(d, "readings.json"), rs)
        return self.compare(pkg, s)

    def compare(self, pkg, s=None):
        return run("audit.py", "compare", "--session", s or self.s, "--package", str(pkg["package"]))

    def log(self, s=None):
        return jsonl(s or self.s, "audit.jsonl")

    def test_a_second_observation_of_the_same_game_goes_into_the_next_package(self):
        """重測過的多半是未通過；同一包裡看得到兩次，就猜得到原本的結果。"""
        s = self.fresh(("遊戲入口圖#1", "G1"), ("遊戲入口圖#1", "G1"), ("遊戲入口圖#1", "G2"), "case/1", ("遊戲入口圖#1", "G1"))
        packages = []
        for want_left in (2, 1, 0):
            j = last_json(run("audit.py", "prepare", "--session", s))
            folder, key = os.path.join(s, "audit", f"package-{j['package']}"), load(s, "audit", f".key-{j['package']}.json")
            packages.append(sorted(row["seq"] for row in key["real"].values()))
            self.assertEqual(j["left"], want_left)
            self.assertEqual(self.answer(folder, load(folder, "package.json"), key, s=s).returncode, 0)
        self.assertEqual(packages, [[1, 3, 4], [2], [5]])

    def test_package_hides_the_runners_conclusion_and_file_names(self):
        d, pkg, key = self.prepare()
        text = json.dumps(pkg, ensure_ascii=False)
        self.assertEqual((len(pkg["entries"]), len(key["real"]), len(key["planted"])), (5, 3, 2))
        for word in ('"verdict":', '"observed"', '"seen"', '"seq"', '"note"', '"evidence"'):
            self.assertNotIn(word, text)
        for line in jsonl(self.s, "checks.jsonl"):
            for ev in line["evidence"]:
                self.assertNotIn(os.path.basename(ev["path"]), text)
        self.assertEqual(
            sorted((e["item"]["name"], e["target"]["game"] or "") for e in pkg["entries"] if e["audit_id"] in key["real"]),
            [("case 1", ""), ("遊戲入口圖", "G1"), ("遊戲入口圖", "G2")],
        )
        for e in pkg["entries"]:
            for f in e["files"]:
                self.assertRegex(f, r"^files/[0-9a-f]{12}-\d+\.[a-z0-9]+$")
                self.assertTrue(os.path.isfile(os.path.join(d, f)))
        self.assertEqual([e["audit_id"] for e in pkg["entries"]], sorted(e["audit_id"] for e in pkg["entries"]))

    def test_real_files_are_exact_copies_and_planted_ones_are_blank_images(self):
        d, pkg, key = self.prepare()
        rows = {l["seq"]: l for l in jsonl(self.s, "checks.jsonl")}
        read = lambda f: read_bytes(os.path.join(d, f))
        for e in pkg["entries"]:
            if e["audit_id"] in key["planted"]:
                self.assertEqual(len(e["files"]), 1)
                self.assertEqual(read(e["files"][0])[:8], b"\x89PNG\r\n\x1a\n")
            else:
                self.assertEqual(
                    [hashlib.sha256(read(f)).hexdigest() for f in e["files"]],
                    [ev["sha256"] for ev in rows[key["real"][e["audit_id"]]["seq"]]["evidence"]],
                )

    def test_planted_entries_borrow_a_real_item_and_target(self):
        _, pkg, key = self.prepare()
        shape = lambda e: (e["provider"], e["target"], e["item"])
        real = [shape(e) for e in pkg["entries"] if e["audit_id"] in key["real"]]
        for e in pkg["entries"]:
            if e["audit_id"] in key["planted"]:
                self.assertIn(shape(e), real)

    def test_agreement_and_disagreement_are_recorded_per_row(self):
        self.assertEqual(self.answer(*self.prepare()).returncode, 0)
        self.assertEqual(sorted((l["state"], l["planted"]) for l in self.log()), [("agree", 2)] * 3)
        s = self.fresh("case/1", "遊戲入口圖#1")
        self.assertEqual(self.answer(*self.prepare(s), real="fail", s=s).returncode, 0)
        self.assertEqual({l["state"] for l in self.log(s)}, {"disagree"})
        self.assertEqual(len(jsonl(s, "checks.jsonl")), 2)
        s = self.fresh("case/1")
        self.assertEqual(self.answer(*self.prepare(s), real="cannot_judge", s=s).returncode, 0)
        self.assertEqual([l["state"] for l in self.log(s)], ["disagree"])

    def test_red_samples_record_nothing(self):
        for name, kw in (
            ("planted_not_caught", dict(planted="pass")),
            ("planted_not_caught", dict(planted="fail")),
            ("planted_not_caught", dict(planted="no_feature")),
            ("planted_not_caught", dict(planted="cannot_test")),
            ("reading_missing", dict(drop="first")),
            ("reading_invalid", dict(real="looks fine")),
            ("reading_invalid", dict(seen="")),
            ("reading_unknown", dict(extra=[{"audit_id": "0" * 12, "reading": "pass", "seen": "看到…", "reason": ""}])),
        ):
            with self.subTest(name, **{key: str(value) for key, value in kw.items()}):
                d, pkg, key = self.prepare()
                kw = {"drop": pkg["entries"][0]["audit_id"]} if kw.get("drop") else kw
                r = self.answer(d, pkg, key, **kw)
                self.assertEqual(r.returncode, 1)
                self.assertIn(name, last_json(r)["problems"])
                self.assertEqual(self.log(), [])

    def test_a_void_package_stays_void(self):
        """沒抓出混入的空白圖以後，把那幾筆判讀改掉再比對一次，不能就算數。"""
        d, pkg, key = self.prepare()
        self.assertEqual(last_json(self.answer(d, pkg, key, planted="pass"))["problems"], ["planted_not_caught"])
        r = self.answer(d, pkg, key)
        self.assertEqual((r.returncode, last_json(r)["problems"], self.log()), (1, ["package_void"], []))
        self.assertEqual(self.answer(*self.prepare()).returncode, 0)  # 新的一包不受影響

    def test_a_mistake_in_writing_does_not_make_the_package_void(self):
        d, pkg, key = self.prepare()
        self.assertEqual(self.answer(d, pkg, key, drop=list(key["real"])[0]).returncode, 1)
        self.assertEqual(self.answer(d, pkg, key).returncode, 0)

    def test_nothing_is_left_behind_when_a_screenshot_cannot_be_read(self):
        with mock.patch("audit.evidence_files", side_effect=PermissionError(13, "檔案正在使用中")):
            self.assertEqual(call("audit.py", "prepare", "--session", self.s).returncode, 2)
        self.assertEqual(os.listdir(os.path.join(self.s, "audit")), [])
        self.assertEqual(self.prepare()[1]["package"], 1)

    def test_two_readings_of_one_entry_are_never_merged(self):
        for name, which, reading, codes in (
            ("real_entry", "real", "fail", {"reading_duplicate"}),
            ("planted_entry", "planted", "no_feature", {"reading_duplicate", "planted_not_caught"}),
        ):
            for first in (True, False):
                with self.subTest(name, first=first):
                    d, pkg, key = self.prepare()
                    self.assertEqual(self.answer(d, pkg, key, extra=[{"audit_id": "0" * 12}]).returncode, 1)  # writes readings.json
                    readings = load(d, "readings.json")[:-1]
                    second = {"audit_id": list(key[which])[0], "reading": reading, "seen": "看到…", "reason": ""}
                    write_json(os.path.join(d, "readings.json"), [second, *readings] if first else [*readings, second])
                    r = self.compare(pkg)
                    self.assertEqual((r.returncode, set(last_json(r)["problems"])), (1, codes))
                    self.assertEqual(self.log(), [])

    def test_reading_with_a_missing_or_wrong_field_is_invalid(self):
        for name, change in (
            ("no_seen", lambda x: x.pop("seen")),
            ("seen_is_a_number", lambda x: x.update(seen=5)),
            ("seen_only_looks_empty", lambda x: x.update(seen="\u200b ")),
            ("reading_is_a_list", lambda x: x.update(reading=["pass"])),
            ("no_reason", lambda x: x.pop("reason")),
        ):
            with self.subTest(name):
                d, pkg, key = self.prepare()
                self.answer(d, pkg, key, extra=[{"audit_id": "0" * 12}])
                readings = load(d, "readings.json")[:-1]
                change(next(x for x in readings if x["audit_id"] in key["real"]))
                write_json(os.path.join(d, "readings.json"), readings)
                r = self.compare(pkg)
                self.assertEqual((r.returncode, last_json(r)["problems"]), (1, ["reading_invalid"]))
        for name, content in (("not_a_list", {"readings": []}), ("no_audit_id", [{"reading": "pass"}])):
            with self.subTest(name):
                write_json(os.path.join(d, "readings.json"), content)
                r = self.compare(pkg)
                self.assertEqual(r.returncode, 2)
                self.assertIn("readings.json 要是清單", last_json(r)["problems"][0])
        self.assertEqual(self.log(), [])

    def test_an_unknown_word_for_a_blank_picture_can_be_corrected(self):
        """空白圖寫成規定以外的字，是寫法不對，不是看出了結果：改好再比對一次就可以。"""
        d, pkg, key = self.prepare()
        self.assertEqual(last_json(self.answer(d, pkg, key, planted="看不到"))["problems"], ["reading_invalid"])
        self.assertEqual(self.answer(d, pkg, key).returncode, 0)

    def test_many_rows_are_reviewed_in_several_packages(self):
        import audit

        with mock.patch.object(audit, "ROWS_PER_PACKAGE", 2):
            j = last_json(call("audit.py", "prepare", "--session", self.s))
            self.assertEqual((j["entries"], j["planted"], j["left"]), (4, 2, 1))  # three rows wait: two of them, two planted, one left
            self.assertEqual(review_all(self, self.s), 2)
        self.assertEqual(sorted(l["seq"] for l in self.log()), [1, 2, 3])

    def test_no_readings_and_compare_twice(self):
        d, pkg, key = self.prepare()
        self.assertEqual(self.compare(pkg).returncode, 2)
        self.assertEqual(self.answer(d, pkg, key).returncode, 0)
        r = self.answer(d, pkg, key)
        self.assertEqual(r.returncode, 1)
        self.assertIn("already_compared", last_json(r)["problems"])
        self.assertEqual(len(self.log()), 3)

    def test_only_new_rows_are_packaged(self):
        self.assertIs(last_json(run("audit.py", "prepare", "--session", self.fresh()))["package"], None)
        self.assertEqual(review_all(self, self.s), 1)
        self.assertIs(last_json(run("audit.py", "prepare", "--session", self.s))["package"], None)
        add_row(self, self.s, "遊戲入口圖#1", target={"game": "G3", "entrance": None})
        j = last_json(run("audit.py", "prepare", "--session", self.s))
        self.assertEqual((j["entries"], j["planted"]), (2, 1))

    def test_precheck_is_reviewed_by_its_answer(self):
        for name, kw, rc, states in (
            ("same", {}, 0, ["agree"]),
            ("other_answer", dict(real="否"), 0, ["disagree"]),
            ("cannot_judge", dict(real="cannot_judge"), 0, ["disagree"]),
            ("a_result_word", dict(real="pass"), 1, []),
            ("planted_answered", dict(planted="是"), 1, []),
        ):
            with self.subTest(name):
                s = self.fresh("是否有大廳#1")
                d, pkg, key = self.prepare(s)
                self.assertTrue(all(e["question"] == "answer" and "是" in e["allowed"] for e in pkg["entries"]))
                self.assertEqual(self.answer(d, pkg, key, s=s, **kw).returncode, rc)
                self.assertEqual([l["state"] for l in self.log(s)], states)

    def test_case_text_carries_the_provider_name(self):
        text = json.dumps(self.prepare()[1], ensure_ascii=False)
        self.assertIn("看甲的遊戲商入口；預期：有甲入口、圖片正常", text)
        self.assertNotIn("{遊戲商}", text)
        self.assertNotIn("樣板商", text)

    def test_agent_file_has_a_description_and_no_browser_or_shell_tools(self):
        head = read_text(os.path.join(ROOT, ".claude", "agents", "checklist-auditor.md")).split("---")[1].splitlines()
        self.assertIn("tools: Read, Write", head)
        self.assertTrue(any(l.startswith("description: ") and len(l) > 20 for l in head))

    def test_agent_file_says_blank_pictures_are_never_a_result(self):
        """混入的空白圖只有 cannot_judge 才算抓到，代理要知道；即使那一項的未通過情況寫著空白。"""
        line = next(l for l in read_text(os.path.join(ROOT, ".claude", "agents", "checklist-auditor.md")).splitlines() if "全部" in l and "空白" in l)
        self.assertIn("`cannot_judge`", line)
        self.assertIn("`fail_when`", line)


if __name__ == "__main__":
    unittest.main()
