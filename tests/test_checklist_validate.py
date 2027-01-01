# -*- coding: utf-8 -*-
"""checks_validate.py：哪些結果列算數。結果就是 AI 寫的；程式只看該寫的有沒有寫齊、截圖還在不在、計畫有沒有改過、有沒有被更正。

現在該寫的沒寫齊在寫入時就會擋下；舊版寫的那種列用 add_old_row() 做出來，重算時要標成不算數。

資料全部是編造的；要驗證的那一次用命令列執行，準備樣本的在同一個行程裡執行，純函式直接呼叫。
"""

import inspect, os, sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from checklist_samples import *  # noqa: E402,F403
import checks_validate  # noqa: E402

ROW_KEYS = ["seq", "ts", "key", "kind", "valid", "evaluated", "verdict", "answer", "allowed", "evidence", "problems", "flags", "row_sha256", "needs_audit",
            "same_images", "corrects", "corrected_by"]


class Validate(unittest.TestCase):
    def setUp(self):
        self.s, self.home = std_session(self)
        mk_plan(self.s)
        approve(self, self.s, self.home)

    def result(self, s=None):
        s = s or self.s
        r = run("checks_validate.py", "--session", s)
        return r.returncode, load(s, "checks-validated.json")

    def one(self, suffix, old=False, **over):
        """寫入一筆並重算，回傳退出碼與這一筆的檢查結果。old＝像舊版程式那樣，該寫的沒寫齊也寫進去。"""
        self.assertEqual((add_old_row if old else add_row)(self, self.s, suffix, **over).returncode, 0)
        rc, j = self.result()
        return rc, j["rows"][-1]

    def change_last_record(self, **over):
        """把 checks.jsonl 最後一筆改成別的樣子：舊版寫的、或手動改過的紀錄。"""
        records = jsonl(self.s, "checks.jsonl")
        records[-1].update(over)
        write_text(os.path.join(self.s, "checks.jsonl"), "".join(json.dumps(record, ensure_ascii=False) + "\n" for record in records))

    LOOKED = {"looked_at": "前台與後台的名稱", "seen": "看起來一樣"}
    sides = staticmethod(lambda a, b: {"a": {"where": "前台", "text": a}, "b": {"where": "後台", "text": b}})

    def test_no_rows_yet(self):
        rc, j = self.result()
        self.assertEqual((rc, j["rows"], j["bad_lines"], j["checks_sha256"]), (0, [], [], hashlib.sha256(b"").hexdigest()))

    def test_valid_rows(self):
        for suffix, verdict, answer in (
            ("case/1", "pass", None),
            ("廠商名稱#1", "pass", None),  # 文字比對也是 AI 判定的，一樣要複查
            ("遊戲動畫#1", "pass", None),
            ("是否有大廳#1", "answered", "是"),
        ):
            with self.subTest(suffix):
                rc, r = self.one(suffix)
                self.assertEqual(
                    (rc, r["valid"], r["evaluated"], r["verdict"], r["needs_audit"], r["answer"], r["problems"], r["flags"]),
                    (0, True, True, verdict, True, answer, [], []),
                )
                self.assertTrue(r["evidence"][0].startswith("evidence/"))
                self.assertEqual((r["corrects"], r["corrected_by"], r["same_images"]), ([], None, []))

    def test_what_a_checked_row_has(self):
        """每一列剛好是這些鍵；沒有等資料、下注編號、由誰寫的這些舊的鍵。"""
        rc, r = self.one("case/1")
        self.assertEqual(list(r), ROW_KEYS)
        self.assertEqual(r["ts"], jsonl(self.s, "checks.jsonl")[0]["ts"])  # 寫入的時間原樣抄過來：更正是在複查不同意之前還是之後寫的，靠它分
        j = self.result()[1]
        self.assertEqual(list(j), ["schema", "generated_at", "checks_sha256", "bad_lines", "voided_lines", "rows", "open", "rulings", "stale_rulings", "counts"])
        self.assertEqual(j["counts"], {"rows": 1, "valid": 1, "rejected": 0, "open": 0, "late": 0, "bad_lines": 0})
        self.assertEqual(list(inspect.signature(checks_validate.validate).parameters), ["session"])  # 不收下注與注單的紀錄

    def test_the_result_is_what_the_ai_wrote(self):
        """每一種檢查都照 AI 寫的，程式不改：以前程式會把兩處文字不同的改成未通過、把一邊沒有文字的當成不算數。"""
        for name, verdict, observed, flags in (
            ("texts_differ_and_the_ai_says_pass", "pass", {**self.LOOKED, **self.sides("甲", "乙")}, ["texts_differ"]),  # 只加提醒
            ("texts_differ_and_the_ai_says_fail", "fail", {**self.LOOKED, **self.sides("甲", "乙")}, []),
            ("one_side_is_empty", "pass", {**self.LOOKED, **self.sides("甲", "")}, ["texts_differ"]),
            ("both_sides_are_empty", "pass", {**self.LOOKED, **self.sides("", "")}, []),
            ("the_same_text", "fail", {**self.LOOKED, **self.sides("甲", "甲")}, []),
            ("no_texts_written", "pass", self.LOOKED, []),
        ):
            with self.subTest(name):
                rc, r = self.one("廠商名稱#1", verdict=verdict, observed=observed)
                self.assertEqual((rc, r["valid"], r["evaluated"], r["verdict"], r["flags"], r["needs_audit"]), (0, True, True, verdict, flags, True))

    def test_a_result_without_a_picture_counts_and_is_not_reviewed(self):
        """複查只看截圖，沒有附的沒有東西可以看：照 AI 寫的算。對照：同樣的結果有附截圖的要複查（test_valid_rows 與下一個測試）。"""
        for suffix, over in (("case/1", {}), ("遊戲動畫#1", {}), ("是否有大廳#1", {}),
                             ("廠商名稱#1", dict(verdict="no_feature", observed={"searched": [{"place": "遊戲選單"}]})),
                             ("廠商名稱#1", dict(verdict="cannot_test", reason_code="environment_down"))):
            with self.subTest(suffix, **over):
                rc, r = self.one(suffix, evidence=[], **over)
                self.assertEqual((rc, r["valid"], r["evaluated"], r["needs_audit"], r["evidence"], r["problems"], r["flags"]), (0, True, True, False, [], [], []))

    def test_usually_a_result_with_a_picture_is_not_reviewed_either(self):
        """工具平常不複查：有附截圖的也照 AI 寫的算，其他的檢查不變。對照：打開複查的在 test_valid_rows。"""
        os.remove(os.path.join(self.s, "review.json"))
        for suffix, over, verdict in (("case/1", {}, "pass"), ("case/1", dict(verdict="fail"), "fail"), ("是否有大廳#1", {}, "answered")):
            with self.subTest(suffix, **over):
                rc, r = self.one(suffix, **over)
                self.assertEqual((rc, r["valid"], r["evaluated"], r["verdict"], r["needs_audit"], len(r["evidence"])), (0, True, True, verdict, False, 1))

    def test_no_feature_and_cannot_test_are_reviewed_too(self):
        rc, r = self.one("廠商名稱#1", verdict="no_feature", observed={"searched": [{"place": "遊戲選單", "evidence": 0}]})
        self.assertEqual((rc, r["verdict"], r["needs_audit"]), (0, "no_feature", True))
        rc, r = self.one("廠商名稱#1", verdict="cannot_test", reason_code="environment_down")
        self.assertEqual((rc, r["verdict"], r["needs_audit"]), (0, "cannot_test", True))

    def test_an_incomplete_row_of_an_older_version_does_not_count(self):
        """該寫的沒寫齊，現在寫入時就擋下；舊的紀錄裡有的，重算時不算數，也不複查。"""
        for name, suffix, over, problem in (
            ("a_fail_without_a_picture", "case/1", dict(verdict="fail", evidence=[]), "evidence_missing"),
            ("nothing_seen", "case/1", dict(observed={"looked_at": "畫面"}), "observed_missing"),
            ("text_match_with_the_texts_only", "廠商名稱#1", dict(observed=self.sides("甲", "甲")), "observed_missing"),
            ("no_reason", "case/1", dict(verdict="cannot_test"), "reason_missing"),
            ("answer_not_allowed", "是否有大廳#1", dict(observed={"answer": "也許"}), "answer_not_allowed"),
        ):
            with self.subTest(name):
                self.assertEqual(add_row(self, self.s, suffix, **over).returncode, 2)  # 現在寫不進去
                rc, r = self.one(suffix, old=True, **over)
                self.assertEqual((rc, r["valid"], r["evaluated"], r["verdict"], r["problems"], r["needs_audit"]), (1, False, False, None, [problem], False))

    def test_a_row_written_by_the_program_from_the_logs_has_to_be_written_again(self):
        """舊版 from-logs 寫的列沒有結果（當時每次由程式重算）：現在不算數，列在要重測的。多出來的 from_logs 不影響。"""
        self.one("case/1")
        self.change_last_record(verdict=None, from_logs=True, observed={"bets": ["B1"]})
        rc, j = self.result()
        self.assertEqual((rc, j["rows"][0]["problems"], j["rows"][0]["evaluated"], j["open"]), (1, ["verdict_not_allowed"], False, [1]))
        self.assertEqual(list(j["rows"][0]), ROW_KEYS)
        self.change_last_record(verdict="pass", from_logs=False, observed={"bets": ["B1"], "looked_at": "餘額", "seen": "正常"})  # 舊版 AI 寫的，鍵比現在多
        rc, j = self.result()
        self.assertEqual((rc, j["rows"][0]["valid"], j["rows"][0]["verdict"]), (0, True, "pass"))

    def test_places_are_compared_with_the_providers_name(self):
        s, home = std_session(self)
        mk_plan(s, entries=edit("case/1", search_places=["{遊戲商}大廳"]))
        approve(self, s, home)
        for place in ("甲大廳", "乙大廳", "{遊戲商}大廳"):
            add_old_row(self, s, "case/1", verdict="no_feature", observed={"searched": [{"place": place, "evidence": 0}]})
        self.assertEqual([r["problems"] for r in self.result(s)[1]["rows"]], [[], ["search_incomplete"], []])

    def test_only_what_still_has_to_be_tested_again_is_a_problem(self):
        """不算數的紀錄會一直留著；重測好、指定不測、不用再測的遊戲，就不用再處理。"""
        image = "電子/測試內容/遊戲入口圖#1"
        found = lambda: (lambda rc, j: (rc, j["open"], j["counts"]["rejected"], j["counts"]["open"]))(*self.result())
        bad = lambda suffix, **over: self.assertEqual(add_old_row(self, self.s, suffix, observed={"looked_at": "畫面"}, **over).returncode, 0)
        add_row(self, self.s, "case/1")
        bad("case/1")
        self.assertEqual(found(), (1, [2], 1, 1))  # 先前那一筆算數，但後來這次沒有記好
        add_row(self, self.s, "case/1")
        self.assertEqual(found(), (0, [], 1, 0))
        bad("遊戲動畫#1", target={"game": "G7", "entrance": None})  # 替補，還沒用到
        self.assertEqual(found(), (0, [], 2, 0))
        bad("遊戲動畫#1")
        self.assertEqual(found(), (1, [5], 3, 1))
        r = run("checks_validate.py", "--session", self.s)
        self.assertIn("遊戲動畫#1（甲，G1）", r.stderr)
        self.assertNotIn("case/1", r.stderr)
        for _ in range(3):
            add_row(self, self.s, image, verdict="fail")
        self.assertEqual(run("checks_append.py", "substitute", "--session", self.s, "--provider", "甲", "--from", "G1", "--to", "G6").returncode, 0)
        self.assertEqual(found(), (0, [], 3, 0))  # G1 換掉了
        bad("廠商名稱#1")
        self.assertEqual(found()[:2], (1, [9]))
        self.assertEqual(run("checks_append.py", "skip", "--session", self.s, "--item", "電子/測試內容/廠商名稱#1", stdin="這次不用測").returncode, 0)
        self.assertEqual(found()[:2], (0, []))

    def test_what_settles_a_rejected_row(self):
        """重測還是不算數、裁決在它之前、裁決的是別的遊戲，都還是要重測。"""
        image = "電子/測試內容/遊戲入口圖#1"
        opened = lambda: self.result()[1]["open"]

        def rule(item, *args):
            r = call("checks_append.py", "ruling", "--session", self.s, "--item", item, "--provider", "甲", "--verdict", "pass", *args, stdin="算通過", home=self.home)
            self.assertEqual(r.returncode, 0, r.stderr)

        for _ in range(2):
            add_old_row(self, self.s, "case/1", observed={"looked_at": "畫面"})
        self.assertEqual(opened(), [1, 2])
        add_row(self, self.s, "case/1")
        self.assertEqual(opened(), [])
        rule("case/1")
        add_old_row(self, self.s, "case/1", observed={"looked_at": "畫面"})
        self.assertEqual(opened(), [5])  # 裁決在這一筆之前
        rule("case/1")
        self.assertEqual(opened(), [])
        for game in ("G1", "G2"):
            add_row(self, self.s, image, target={"game": game, "entrance": None})
        os.remove(os.path.join(self.s, jsonl(self.s, "checks.jsonl")[6]["evidence"][0]["path"]))
        self.assertEqual(opened(), [7])
        rule(image, "--game", "G2")
        self.assertEqual(opened(), [7])
        rule(image, "--game", "G1")
        self.assertEqual(opened(), [])

    def test_a_whole_item_ruling_settles_its_rejected_rows(self):
        add_row(self, self.s, "遊戲入口圖#1")
        add_old_row(self, self.s, "遊戲入口圖#1", observed={"looked_at": "畫面"})
        self.assertEqual(self.result()[1]["open"], [2])
        args = ("--item", "電子/測試內容/遊戲入口圖#1", "--provider", "甲", "--verdict", "pass")
        self.assertEqual(call("checks_append.py", "ruling", "--session", self.s, *args, stdin="算通過", home=self.home).returncode, 0)
        self.assertEqual(self.result()[1]["open"], [])

    def test_the_result_names_the_log_it_was_made_from(self):
        add_row(self, self.s, "case/1")
        self.assertEqual(self.result()[1]["checks_sha256"], hashlib.sha256(read_bytes(os.path.join(self.s, "checks.jsonl"))).hexdigest())

    def test_the_same_picture_in_two_observations_is_flagged(self):
        """重測後畫面一樣，截圖內容也可能完全相同：仍然算數，但要讓測試人員知道。"""
        same = lambda: [evidence(self.s, content=PNG + b"broken image")]
        for suffix, over in (("case/1", {}), ("case/1", {}), ("case/2", {}), ("case/2", dict(target={"game": "G2", "entrance": None}))):
            self.assertEqual(add_row(self, self.s, suffix, verdict="fail", evidence=same(), **over).returncode, 0)
        rc, j = self.result()
        self.assertEqual((rc, [r["flags"] for r in j["rows"]]), (0, [[], ["same_image"], [], []]))
        self.assertEqual(add_row(self, self.s, "case/1", verdict="fail", evidence=[evidence(self.s), *same()]).returncode, 0)
        last = self.result()[1]["rows"][-1]  # 兩張裡只有一張相同：只列那一張
        self.assertEqual((last["flags"], last["same_images"]), (["same_image"], last["evidence"][1:]))

    def test_a_result_for_an_item_the_provider_no_longer_has_does_not_count(self):
        """遊戲商的類型改過、或遊戲商從計畫拿掉：之前的結果不能算，也不能就這樣不見。"""
        for name, change in (("another_type", lambda p: p["providers"][1].update(type="真人")), ("removed", lambda p: p["providers"].pop(1))):
            with self.subTest(name):
                s, home = std_session(self, providers=[("甲", "電子"), ("乙", "小遊戲")])
                mk_plan(s)
                approve(self, s, home)
                for provider in ("甲", "乙"):
                    self.assertEqual(add_row(self, s, "case/1", provider=provider).returncode, 0)
                rewrite(s, change, "plan.json")
                rewrite(s, lambda t: t["cases"]["sources"].pop("乙"), "lists", "test-list.json")
                rc, j = self.result(s)
                self.assertEqual((rc, [r["problems"] for r in j["rows"]], j["open"]), (0, [[], ["entry_changed"]], []))  # 已經不用測，不必重測

    def test_evidence_replaced_after_writing_is_rejected(self):
        add_row(self, self.s, "case/1")
        append_bytes(os.path.join(self.s, jsonl(self.s, "checks.jsonl")[0]["evidence"][0]["path"]), b"x")
        self.assertEqual(self.result()[1]["rows"][0]["problems"], ["evidence_changed"])

    def test_evidence_deleted_after_writing_is_rejected(self):
        add_row(self, self.s, "case/1")
        os.remove(os.path.join(self.s, jsonl(self.s, "checks.jsonl")[0]["evidence"][0]["path"]))
        self.assertEqual(self.result()[1]["rows"][0]["problems"], ["evidence_changed"])

    def test_void_line_counts_only_for_the_same_text(self):
        f = os.path.join(self.s, "checks.jsonl")
        add_row(self, self.s, "case/1")
        append_bytes(f, b'{"type":"row","seq":2,"a')
        self.assertEqual(run("checks_append.py", "void-line", "--session", self.s, "--line", "2", stdin="當機留下的").returncode, 0)
        self.assertEqual(self.result()[1]["bad_lines"], [])
        data = read_bytes(f)
        write_bytes(f, data.replace(b'"seq":2,"a', b'"seq":2,"b'))
        self.assertEqual(self.result()[1]["bad_lines"], [{"log": "checks.jsonl", "line": 2}])

    def test_unreadable_lines_of_the_other_logs_are_reported_too(self):
        for log in ("plan-changes.jsonl", "audit.jsonl"):
            append_bytes(os.path.join(self.s, log), b'{"type":')
        rc, j = self.result()
        self.assertEqual((rc, j["bad_lines"], j["counts"]["bad_lines"]), (1, [{"log": n, "line": 1} for n in ("plan-changes.jsonl", "audit.jsonl")], 2))
        run("checks_append.py", "void-line", "--session", self.s, "--log", "audit.jsonl", "--line", "1", stdin="當機留下的")
        self.assertEqual(self.result()[1]["bad_lines"], [{"log": "plan-changes.jsonl", "line": 1}])

    def test_which_logs_are_read(self):
        """每一個逐行紀錄檔壞掉的行都要報；下注、額度變動、注單的紀錄檔已經沒有了，留著舊的也不會擋著完成。"""
        logs = ("checks.jsonl", "plan-changes.jsonl", "audit.jsonl", "settings-journal.jsonl", "findings.jsonl", "bugs.jsonl")
        self.assertEqual(checks_validate.LOGS, logs)
        for log in ("bets.jsonl", "movements.jsonl", "bills.jsonl"):
            append_bytes(os.path.join(self.s, log), b'{"type":')
        self.assertEqual(self.result()[:1] + (self.result()[1]["bad_lines"],), (0, []))
        for log in logs:
            append_bytes(os.path.join(self.s, log), b'{"type":')
        rc, j = self.result()
        self.assertEqual((rc, j["bad_lines"]), (1, [{"log": log, "line": 1} for log in logs]))

    def test_late_write_is_flagged(self):
        self.assertEqual(self.one("case/1", evidence=[evidence(self.s, age=45 * 60)])[1]["flags"], ["late_write"])
        self.assertEqual(self.result()[1]["counts"]["late"], 1)
        self.assertEqual(self.one("廠商名稱#1")[1]["flags"], [])

    def test_truncated_last_line_is_reported(self):
        add_row(self, self.s, "case/1")
        append_bytes(os.path.join(self.s, "checks.jsonl"), '{"type":"row","seq":2,"item_id":"電'.encode("utf-8")[:-1])  # cut inside a character
        rc, j = self.result()
        damaged = [{"log": "checks.jsonl", "line": 2}]
        self.assertEqual((rc, j["bad_lines"], j["counts"]["rows"], j["rows"][0]["valid"]), (1, damaged, 1, True))
        add_row(self, self.s, "廠商名稱#1")
        rc, j = self.result()
        self.assertEqual((rc, j["bad_lines"], j["counts"]["rows"]), (1, damaged, 2))
        run("checks_append.py", "void-line", "--session", self.s, "--line", "2", stdin="當機留下的")
        rc, j = self.result()
        self.assertEqual((rc, j["bad_lines"], j["voided_lines"]), (0, [], [{**damaged[0], "quote": "當機留下的"}]))

    def test_rows_and_rulings_of_an_older_plan(self):
        add_row(self, self.s, "case/1", verdict="fail")
        run("checks_append.py", "ruling", "--session", self.s, "--item", "case/1", "--provider", "甲", "--verdict", "pass", stdin="算通過")
        self.assertEqual((len(self.result()[1]["rulings"]), self.result()[1]["stale_rulings"]), (1, []))
        mk_plan(self.s, entries=edit("case/1", scope="game"))
        approve(self, self.s, self.home, quote="改成逐款", replace=True)
        rc, j = self.result()
        self.assertEqual(
            (rc, j["rows"][0]["valid"], j["rows"][0]["problems"], j["rulings"], len(j["stale_rulings"])), (0, False, ["entry_changed"], [], 1)
        )
        self.assertEqual(j["open"], [])  # 現在逐款測，整間測一次的那一筆不用重測
        mk_plan(self.s, entries=edit("case/1", expect="別的預期"))
        approve(self, self.s, self.home, quote="改了預期", replace=True)
        rc, j = self.result()
        self.assertEqual((rc, j["rows"][0]["problems"], j["open"], len(j["stale_rulings"])), (1, ["entry_changed"], [1], 1))
        mk_plan(self.s, entries=edit("case/1", kind="text_match", method={"source": "case", "text": "換一種做法"}))
        approve(self, self.s, self.home, quote="只改種類與做法", replace=True)
        rc, j = self.result()  # 範圍、預期都跟寫入時相同：那一筆與裁決又算數
        self.assertEqual((rc, j["rows"][0]["valid"], j["rows"][0]["problems"], j["open"], len(j["rulings"]), j["stale_rulings"]), (0, True, [], [], 1, []))

    def test_what_makes_an_item_have_to_be_tested_again(self):
        """改了預期、未通過的情況、是不是看動畫，先前的結果與裁決就不算數；只改做法的文字、種類或別的地方，照樣算數。"""
        method = lambda text: {"source": "case", "text": text}
        for name, suffix, over, again in (
            ("expect", "case/1", dict(expect="別的預期"), True),
            ("fail_when", "case/1", dict(fail_when="別的情況"), True),
            ("motion", "case/1", dict(motion=True), True),
            ("method", "case/1", dict(method=method("換一種做法")), False),  # 以前改了做法的文字就要重測
            ("kind", "case/1", dict(kind="flow"), False),  # 以前改了種類就要重測
            ("method_and_kind", "case/1", dict(method=method("換一種做法"), kind="text_match"), False),
            ("places_to_search", "case/1", dict(search_places=["遊戲選單", "大廳"]), False),
            ("another_item", "case/2", dict(expect="別的預期"), False),
        ):
            with self.subTest(name):
                s, home = std_session(self)
                mk_plan(s)
                approve(self, s, home)
                add_row(self, s, "case/1")
                rule = ("--item", "case/1", "--provider", "甲", "--verdict", "pass")
                self.assertEqual(run("checks_append.py", "ruling", "--session", s, *rule, stdin="算通過").returncode, 0)
                mk_plan(s, entries=edit(suffix, **over))
                approve(self, s, home, replace=True)
                rc, j = self.result(s)
                self.assertEqual((rc, j["rows"][0]["problems"], len(j["stale_rulings"])), (1, ["entry_changed"], 1) if again else (0, [], 0))

    def test_a_row_filled_in_another_way_does_not_count_after_the_kind_changed(self):
        """種類只是說明用的標籤，改了照樣算數。但事前確認填的是答案、其他種類填的是結果：互換以後，舊的那一筆不是同一種紀錄，不算數。"""
        add_row(self, self.s, "case/1")
        add_row(self, self.s, "是否有大廳#1")
        change = lambda suffix, kind: rewrite(self.s, lambda plan: edit(suffix, kind=kind)(plan["entries"]), "plan.json")  # 確認以後直接改計畫的種類
        change("case/1", "flow")
        rc, j = self.result()
        self.assertEqual((rc, [(r["valid"], r["verdict"], r["kind"]) for r in j["rows"]]), (0, [(True, "pass", "visual"), (True, "answered", "precheck")]))
        change("case/1", "precheck")
        change("是否有大廳#1", "visual")
        rc, j = self.result()
        self.assertEqual((rc, [r["problems"] for r in j["rows"]], j["open"]), (1, [["entry_changed"], ["entry_changed"]], [1, 2]))

    def test_another_main_entrance_means_testing_again(self):
        """從舊的入口測的，不代表新的入口也正常。"""
        add_row(self, self.s, "case/1")
        rewrite(self.s, lambda plan: [each.update(main=not each["main"]) for each in plan["providers"][0]["entrances"]], "plan.json")
        approve(self, self.s, self.home, replace=True)
        rc, j = self.result()
        self.assertEqual((rc, j["rows"][0]["problems"], j["open"]), (1, ["entry_changed"], [1]))

    def test_results_of_a_replaced_case_do_not_move_to_the_new_one(self):
        add_row(self, self.s, "case/1")
        add_row(self, self.s, "廠商名稱#1")
        before = self.result()[1]["rows"][0]["row_sha256"]
        recapture_cases(self, self.s, cases_rows([("遊戲入口", "遊戲商入口", "電腦版", "檢查大廳的退出按鈕", "可以回到首頁"), *CASES[1:]]))
        mk_plan(self.s)
        approve(self, self.s, self.home, replace=True)
        self.assertEqual([r["problems"] for r in self.result()[1]["rows"]], [["entry_changed"], []])
        add_row(self, self.s, "case/1")
        self.assertEqual([r["valid"] for r in self.result()[1]["rows"]], [False, True, True])
        self.assertNotEqual(self.result()[1]["rows"][2]["row_sha256"], before)

    def test_a_rejected_row_of_an_item_now_left_to_its_case_is_not_open(self):
        add_old_row(self, self.s, "遊戲動畫#1", target={"game": "G1", "entrance": None}, observed={"looked_at": "畫面"})
        rc, j = self.result()
        self.assertEqual((rc, j["open"]), (1, [1]))
        mk_plan(self.s, entries=edit("遊戲動畫#1", own_test=False, derive_from=["case/2"], method={"source": "case", "text": "照 test case"}))
        approve(self, self.s, self.home, quote="看 case 就好", replace=True)
        rc, j = self.result()
        self.assertEqual((rc, j["open"], j["counts"]["rejected"]), (0, [], 1))

    def test_row_hash_ignores_sequence_and_time(self):
        when = time.time() - 60

        def one(another_row_first):
            s, home = std_session(self)
            mk_plan(s)
            approve(self, s, home)
            if another_row_first:
                add_row(self, s, "廠商名稱#1")
            p = evidence(s, "same.png")
            os.utime(os.path.join(s, p), (when, when))
            add_row(self, s, "case/1", evidence=[p])
            return self.result(s)[1]["rows"][-1]

        a, b = one(False), one(True)
        self.assertEqual((a["seq"], b["seq"]), (1, 2))
        self.assertEqual(a["row_sha256"], b["row_sha256"])


class Corrected(unittest.TestCase):
    """AI 用 corrects 更正之前寫的結果列。"""

    def setUp(self):
        self.s, self.home = std_session(self)
        mk_plan(self.s)
        approve(self, self.s, self.home)

    def rows(self):
        r = run("checks_validate.py", "--session", self.s)
        checked = load(self.s, "checks-validated.json")
        return r.returncode, checked, {row["seq"]: row for row in checked["rows"]}

    def add(self, suffix="case/1", **over):
        r = add_row(self, self.s, suffix, **over)
        self.assertEqual(r.returncode, 0, r.stdout)
        return last_json(r)["seq"]

    def shots_of(self, seq):
        return [file["path"] for file in jsonl(self.s, "checks.jsonl")[seq - 1]["evidence"]]

    def test_a_corrected_row_no_longer_counts(self):
        first = self.add(verdict="fail")
        second = self.add(corrects=[first], note="第一筆把載入中的畫面當成破圖")
        rc, checked, rows = self.rows()
        was = rows[first]
        self.assertEqual((was["valid"], was["evaluated"], was["verdict"], was["problems"], was["needs_audit"], was["corrected_by"], was["corrects"]),
                         (False, False, None, ["corrected"], False, second, []))
        now = rows[second]
        self.assertEqual((now["valid"], now["verdict"], now["problems"], now["needs_audit"], now["corrects"], now["corrected_by"]), (True, "pass", [], True, [first], None))
        self.assertEqual((rc, checked["open"]), (0, []))  # 被更正的不用重測
        self.assertEqual(checked["counts"], {"rows": 2, "valid": 1, "rejected": 1, "open": 0, "late": 0, "bad_lines": 0})
        self.assertEqual(jsonl(self.s, "checks.jsonl")[1]["corrects"], [first])

    def test_without_corrects_both_rows_still_count(self):
        """對照：沒有寫 corrects，兩筆都算數（先未通過後通過，要請測試人員確認）。"""
        self.add(verdict="fail")
        self.add()
        _, checked, rows = self.rows()
        self.assertEqual([(row["valid"], row["verdict"], row["corrected_by"]) for row in rows.values()], [(True, "fail", None), (True, "pass", None)])

    def test_it_is_not_restored_when_the_correcting_row_stops_counting(self):
        first = self.add(verdict="fail")
        second = self.add(corrects=[first], note="看錯了")
        os.remove(os.path.join(self.s, self.shots_of(second)[0]))
        rc, checked, rows = self.rows()
        self.assertEqual((rows[first]["problems"], rows[first]["verdict"], rows[second]["problems"]), (["corrected"], None, ["evidence_changed"]))
        self.assertEqual((rc, checked["open"]), (1, [second]))  # 要重做的是更正的那一筆；被更正的不列
        mk_plan(self.s, entries=edit("case/1", expect="別的預期"))
        approve(self, self.s, self.home, replace=True)
        _, checked, rows = self.rows()
        self.assertEqual((rows[first]["problems"], rows[second]["problems"], checked["open"]), (["corrected"], ["entry_changed", "evidence_changed"], [second]))

    def test_the_screenshot_of_the_corrected_row_is_not_flagged_as_the_same_picture(self):
        first = self.add(verdict="fail")
        shot = self.shots_of(first)
        same = lambda: [evidence(self.s, age=-5, content=read_bytes(os.path.join(self.s, shot[0])))]  # 另一張截圖，內容剛好相同
        second = self.add(evidence=shot, corrects=[first], note="同一張截圖，重看以後是通過")
        third = self.add(evidence=same())  # 另一次觀測
        fourth = self.add(verdict="fail", evidence=shot, corrects=[second], note="第二筆才看錯：更正過的再更正一次，用的還是原本那一張")
        _, _, rows = self.rows()
        self.assertEqual([(rows[seq]["flags"], rows[seq]["same_images"]) for seq in (first, second)], [([], []), ([], [])])
        self.assertEqual((rows[third]["flags"], rows[third]["same_images"]), (["same_image"], rows[third]["evidence"]))
        self.assertEqual((rows[fourth]["flags"], rows[fourth]["same_images"]), (["same_image"], shot))  # 跟還算數的第三筆相同；被更正的第一、二筆不算
        self.s, self.home = std_session(self)  # 對照：沒有另一次觀測，更正兩次都不加註
        mk_plan(self.s)
        approve(self, self.s, self.home)
        first = self.add(verdict="fail")
        second = self.add(evidence=self.shots_of(first), corrects=[first], note="重看以後是通過")
        third = self.add(verdict="fail", evidence=self.shots_of(first), corrects=[second], note="第二筆才看錯")
        self.assertEqual([self.rows()[2][seq]["flags"] for seq in (first, second, third)], [[], [], []])

    def test_a_picture_shared_with_a_row_corrected_later_stays_flagged(self):
        """寫第二筆的時候第一筆還算數：之後第一筆才被更正，第二筆的加註不會跟著不見。"""
        first = self.add(verdict="fail")
        content = read_bytes(os.path.join(self.s, self.shots_of(first)[0]))
        second = self.add(verdict="fail", evidence=[evidence(self.s, age=-5, content=content)])
        self.assertEqual(self.rows()[2][second]["flags"], ["same_image"])
        self.add(verdict="fail", corrects=[first], note="第一筆看的是別的分頁")
        self.assertEqual(self.rows()[2][second]["flags"], ["same_image"])

    def test_a_correction_can_be_corrected(self):
        first = self.add(verdict="fail")
        second = self.add(corrects=[first], note="看錯了")
        third = self.add(verdict="fail", corrects=[second], note="第二筆才看錯，圖真的破了")
        _, checked, rows = self.rows()
        self.assertEqual([rows[seq]["corrected_by"] for seq in (first, second, third)], [second, third, None])
        self.assertEqual([(rows[seq]["valid"], rows[seq]["verdict"]) for seq in (first, second, third)], [(False, None), (False, None), (True, "fail")])
        self.assertEqual(([rows[seq]["corrects"] for seq in (second, third)], checked["open"]), ([[first], [second]], []))

    def rewrite_corrects(self, **corrects):
        """把 checks.jsonl 裡幾筆的 corrects 改掉（{"第幾筆": [編號]}）：舊版寫的，或手動改過的紀錄。"""
        records = jsonl(self.s, "checks.jsonl")
        for record in records:
            record["corrects"] = corrects.get(f"row{record['seq']}", record["corrects"])
        write_text(os.path.join(self.s, "checks.jsonl"), "".join(json.dumps(record, ensure_ascii=False) + "\n" for record in records))

    def test_a_row_is_corrected_only_by_the_first_row_that_corrects_it(self):
        """現在寫入時就擋下；舊的紀錄裡同一筆被更正兩次的，只有第一筆更正它的算，第二筆照一般的結果算（要複查）。"""
        first = self.add(verdict="fail")
        second = self.add(corrects=[first], note="看錯了")
        third = self.add()
        self.assertEqual(add_row(self, self.s, "case/1", corrects=[first], note="再更正一次").returncode, 2)  # 現在寫不進去
        for name, written, taken, second_corrected_by in (
            ("the_same_row_again", [first], [], None),
            ("with_the_row_that_corrected_it", [first, second], [second], third),
            ("the_row_that_corrected_it", [second], [second], third),  # 對照：更正的是更正它的那一筆
        ):
            with self.subTest(name):
                self.rewrite_corrects(**{f"row{third}": written})
                rc, checked, rows = self.rows()
                self.assertEqual((rows[first]["corrected_by"], rows[second]["corrects"], rows[first]["problems"]), (second, [first], ["corrected"]))
                self.assertEqual((rows[third]["corrects"], rows[second]["corrected_by"]), (taken, second_corrected_by))
                self.assertEqual((rows[third]["valid"], rows[third]["needs_audit"], rows[third]["corrected_by"]), (True, True, None))
                self.assertEqual((rc, checked["open"], rows[second]["valid"]), (0, [], second_corrected_by is None))

    def test_only_an_earlier_row_of_the_same_target_can_be_corrected(self):
        """寫入時就會擋下；舊的或手動改過的紀錄裡有的，重算時不理。"""
        other = self.add("廠商名稱#1")
        first = self.add(verdict="fail")
        second = self.add()
        records = jsonl(self.s, "checks.jsonl")
        for name, corrects, taken in (("another_item", [other], []), ("itself", [second], []), ("a_later_row", [9], []), ("not_numbers", ["1", None, [first], True], []),
                                      ("not_a_list", first, []), ("twice", [first, first], [first]), ("one_of_them_is_real", [other, first], [first])):
            with self.subTest(name):
                records[-1]["corrects"] = corrects
                write_text(os.path.join(self.s, "checks.jsonl"), "".join(json.dumps(record, ensure_ascii=False) + "\n" for record in records))
                rc, _, rows = self.rows()
                self.assertEqual((rc, rows[second]["corrects"], rows[other]["valid"], rows[first]["corrected_by"]), (0, taken, True, second if taken else None))

    def test_a_row_without_the_field_corrects_nothing(self):
        """舊版寫的列沒有 corrects。"""
        first = self.add(verdict="fail")
        records = jsonl(self.s, "checks.jsonl")
        del records[-1]["corrects"]
        write_text(os.path.join(self.s, "checks.jsonl"), "".join(json.dumps(record, ensure_ascii=False) + "\n" for record in records))
        rc, _, rows = self.rows()
        self.assertEqual((rc, rows[first]["valid"], rows[first]["corrects"], rows[first]["corrected_by"]), (0, True, [], None))


if __name__ == "__main__":
    unittest.main()
