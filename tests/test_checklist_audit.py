# -*- coding: utf-8 -*-
"""audit.py：算數而且有附截圖的結果都要複查；複查包看不到原結果，只看得到截圖與抄下來的數字；混入的空白圖沒被抓到時整次作廢。

資料全部是編造的；要驗證的那一次用命令列執行，準備樣本的在同一個行程裡執行，純函式直接呼叫。
"""

import os, sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from checklist_samples import *  # noqa: E402,F403
import common  # noqa: E402

NO_NUMBERS = {"bets": None, "values": None}


def clock(ahead):
    """這段期間（with）程式記下的時間，比現在晚 ahead 秒；負的是早幾秒。只對同一個行程裡執行的程式（call、add_row、review_all）有用。"""
    return mock.patch("common.now_ts", lambda: time.strftime("%Y-%m-%d %H:%M:%S", time.localtime(time.time() + ahead)))


class Audit(unittest.TestCase):
    def setUp(self):
        """四筆算數的都要複查（文字比對也是）；最後一筆是舊版寫的、該寫的沒寫齊，不算數，當不複查的對照。"""
        self.s = self.fresh("case/1", ("遊戲入口圖#1", "G1"), ("遊戲入口圖#1", "G2"), "廠商名稱#1")
        self.assertEqual(add_old_row(self, self.s, "遊戲動畫#1", observed={"looked_at": "動畫"}).returncode, 0)

    def fresh(self, *rows, **kw):
        s, home = std_session(self, **kw)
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

    def answer(self, d, pkg, key, planted="cannot_judge", real=None, drop=None, seen="看到…", extra=(), s=None, how=run):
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
        return self.compare(pkg, s, how)

    def compare(self, pkg, s=None, how=run):
        """how 是用命令列執行（run），或在同一個行程裡執行（call）：要控制程式記下的時間時用後面那一種。"""
        return how("audit.py", "compare", "--session", s or self.s, "--package", str(pkg["package"]))

    def log(self, s=None):
        return jsonl(s or self.s, "audit.jsonl")

    def test_a_result_without_a_picture_is_not_reviewed(self):
        """沒有附截圖的，複查看不到東西：不放進包裡，也不會一直等複查。"""
        s = self.fresh("case/1")
        for suffix in ("廠商名稱#1", "遊戲動畫#1"):
            self.assertEqual(add_row(self, s, suffix, evidence=[]).returncode, 0)
        folder, package, key = self.prepare(s)
        self.assertEqual([row["seq"] for row in key["real"].values()], [1])
        self.assertEqual(self.answer(folder, package, key, s=s).returncode, 0)
        self.assertIsNone(last_json(run("audit.py", "prepare", "--session", s))["package"])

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
        self.assertEqual((len(pkg["entries"]), len(key["real"]), len(key["planted"])), (6, 4, 2))
        for word in ('"verdict":', '"observed"', '"looked_at"', '"seen"', '"seq"', '"note"', '"evidence"', '"corrects"'):
            self.assertNotIn(word, text)
        self.assertEqual([list(e) for e in pkg["entries"]], [["audit_id", "provider", "target", "item", "question", "allowed", "files", "captions", "numbers"]] * 6)
        self.assertEqual([(e["numbers"], e["captions"]) for e in pkg["entries"]], [(NO_NUMBERS, None)] * 6)  # 沒有抄數字、沒有寫每一張是什麼
        for line in jsonl(self.s, "checks.jsonl"):
            for ev in line["evidence"]:
                self.assertNotIn(os.path.basename(ev["path"]), text)
        self.assertEqual(
            sorted((e["item"]["name"], e["target"]["game"] or "") for e in pkg["entries"] if e["audit_id"] in key["real"]),
            [("case 1", ""), ("廠商名稱", ""), ("遊戲入口圖", "G1"), ("遊戲入口圖", "G2")],  # 不算數的遊戲動畫不在裡面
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
        shape = lambda e: (e["provider"], e["target"], e["item"], e["numbers"], e["captions"])
        real = [shape(e) for e in pkg["entries"] if e["audit_id"] in key["real"]]
        for e in pkg["entries"]:
            if e["audit_id"] in key["planted"]:
                self.assertIn(shape(e), real)

    def test_nothing_shows_that_the_result_was_no_feature(self):
        """只有判定無此功能時才會寫找過哪些地方，放進包裡就猜得到原本的結果。"""
        s = self.fresh()
        add_row(self, s, "case/1", verdict="no_feature", observed={"searched": [{"place": "遊戲選單", "evidence": 0}]})
        _, pkg, _ = self.prepare(s)
        self.assertEqual([e["numbers"] for e in pkg["entries"]], [NO_NUMBERS] * 2)
        self.assertNotIn("searched", json.dumps(pkg))

    def test_agreement_and_disagreement_are_recorded_per_row(self):
        self.assertEqual(self.answer(*self.prepare()).returncode, 0)
        self.assertEqual(sorted((l["state"], l["planted"]) for l in self.log()), [("agree", 2)] * 4)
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
            self.assertEqual((j["entries"], j["planted"], j["left"]), (4, 2, 2))  # four rows wait: two of them, two planted, two left
            self.assertEqual(review_all(self, self.s), 2)
        self.assertEqual(sorted(l["seq"] for l in self.log()), [1, 2, 3, 4])

    def test_no_readings_and_compare_twice(self):
        d, pkg, key = self.prepare()
        self.assertEqual(self.compare(pkg).returncode, 2)
        self.assertEqual(self.answer(d, pkg, key).returncode, 0)
        r = self.answer(d, pkg, key)
        self.assertEqual(r.returncode, 1)
        self.assertIn("already_compared", last_json(r)["problems"])
        self.assertEqual(len(self.log()), 4)

    def test_only_new_rows_are_packaged(self):
        self.assertIs(last_json(run("audit.py", "prepare", "--session", self.fresh()))["package"], None)
        self.assertEqual(review_all(self, self.s), 1)
        self.assertIs(last_json(run("audit.py", "prepare", "--session", self.s))["package"], None)
        add_row(self, self.s, "遊戲入口圖#1", target={"game": "G3", "entrance": None})
        j = last_json(run("audit.py", "prepare", "--session", self.s))
        self.assertEqual((j["entries"], j["planted"]), (2, 1))

    BETS = [{"member": "member01", "game": "G1", "stake": "1.00", "before": "1,000.00", "after": "999.50", "win": "0.50", "bill_no": None, "round_no": "R7",
             "at": "2026-12-29 15:02:11", "note": "免費遊戲那一局，金額我核對過是對的"}]
    VALUES = {"投注報表總計": "16,424.53"}

    def one_entry(self, observed, shots=2, real=True):
        """只有一筆結果列的複查包裡，真的（或混入的）那一項。"""
        s = self.fresh()
        files = [evidence(s, age=age) for age in range(shots, 0, -1)]
        self.assertEqual(add_row(self, s, "case/2", observed={"looked_at": "下注前後的餘額", "seen": "扣款與派彩都對，結論是通過", **observed}, evidence=files).returncode, 0)
        _, pkg, key = self.prepare(s)
        entry = next(e for e in pkg["entries"] if (e["audit_id"] in key["real"]) == real)
        return entry, json.dumps(pkg, ensure_ascii=False)

    def test_the_numbers_are_shown_but_not_what_was_made_of_them(self):
        """看得到執行的代理抄下來的數字與每一張截圖是什麼；看不到它寫的看了什麼、看到什麼、每一注的備註、observed 的其他鍵。"""
        observed = {"bets": self.BETS, "values": self.VALUES, "shots": ["下注前", "結算後"], "我的結論": "金額正確", "searched": [], "answer": "是"}
        shown = {key: value for key, value in self.BETS[0].items() if key != "note"}
        for real in (True, False):  # 混入的那一項，數字跟真的一樣
            with self.subTest(real=real):
                entry, text = self.one_entry(observed, real=real)
                self.assertEqual(entry["numbers"], {"bets": [shown], "values": self.VALUES})
                self.assertEqual(entry["captions"], ["下注前", "結算後"] if real else ["下注前"])  # 跟截圖一樣多：混入的只有一張
                self.assertEqual(len(entry["captions"]), len(entry["files"]))
                for word in ("下注前後的餘額", "扣款與派彩都對", "結論是通過", "我核對過", "金額正確", "我的結論", "searched", "answer", "looked_at"):
                    self.assertNotIn(word, text)

    def test_only_what_was_copied_is_shown(self):
        for name, observed, numbers, captions in (
            ("nothing_copied", {}, NO_NUMBERS, None),
            ("bets_only", {"bets": self.BETS[:1]}, {"bets": [{key: value for key, value in self.BETS[0].items() if key != "note"}], "values": None}, None),
            ("values_only", {"values": self.VALUES}, {"bets": None, "values": self.VALUES}, None),
            ("empty", {"bets": [], "values": {}}, NO_NUMBERS, None),
            ("captions_only", {"shots": ["大廳", "遊戲裡"]}, NO_NUMBERS, ["大廳", "遊戲裡"]),
            ("other_keys", {"自己加的": {"stake": "1.00"}}, NO_NUMBERS, None),
        ):
            with self.subTest(name):
                entry, _ = self.one_entry(observed)
                self.assertEqual((entry["numbers"], entry["captions"]), (numbers, captions))

    def test_rows_of_an_older_version_are_packaged_without_their_numbers(self):
        """舊版的 bets 是下注紀錄的編號，values、shots 也可能不是現在的格式：照樣做得出一包，當成沒有抄數字。"""
        s = self.fresh("case/2")
        records = jsonl(s, "checks.jsonl")
        records[0]["observed"].update(bets=["B1", "B2"], values="16,424.53", shots="下注前")
        write_text(os.path.join(s, "checks.jsonl"), "".join(json.dumps(record, ensure_ascii=False) + "\n" for record in records))
        _, pkg, _ = self.prepare(s)
        self.assertEqual([(e["numbers"], e["captions"]) for e in pkg["entries"]], [(NO_NUMBERS, None)] * 2)

    def correct(self, s, corrects=(1,), **over):
        """用新的一筆更正第 1 筆（或 corrects 列的那幾筆），回傳它的編號。"""
        r = add_row(self, s, "case/1", corrects=list(corrects), note="重看截圖以後更正", **over)
        self.assertEqual(r.returncode, 0, r.stdout)
        return last_json(r)["seq"]

    def waiting(self, s):
        """還要複查的是哪幾筆（做成一包來看）。"""
        j = last_json(call("audit.py", "prepare", "--session", s))
        return [] if j["package"] is None else sorted(row["seq"] for row in load(s, "audit", f".key-{j['package']}.json")["real"].values())

    def without_the_number(self, s):
        """把複查紀錄改成以前的樣子：沒有記下當時最後一筆結果列的編號（last_seq）。"""
        lines = self.log(s)
        self.assertTrue(all("last_seq" in line for line in lines))  # 對照：現在寫的每一筆都有
        write_text(os.path.join(s, "audit.jsonl"), "".join(json.dumps({key: value for key, value in line.items() if key != "last_seq"}, ensure_ascii=False) + "\n" for line in lines))

    def test_a_corrected_row_is_not_reviewed_but_the_row_that_corrects_it_is(self):
        s = self.fresh("case/1")
        self.correct(s, verdict="fail")
        self.assertEqual(self.waiting(s), [2])
        s = self.fresh("case/1")
        with clock(-60):
            review_all(self, s)  # 複查同意第 1 筆；之後 AI 自己改了結果，新的那一筆要複查
        self.correct(s, verdict="fail")
        self.assertEqual(self.waiting(s), [2])

    def test_a_row_written_after_the_reviewer_disagreed_is_not_reviewed_again(self):
        """複查看到的不同，AI 重看截圖以後用 corrects 寫的那一筆就照它的算；不然會一直複查下去。"""
        s = self.fresh("case/1")
        review_all(self, s, real="fail")
        self.assertEqual(self.waiting(s), [])  # 不同意的那一筆複查過了，等 AI 重看
        self.correct(s)  # 重看以後還是通過
        self.assertEqual(self.waiting(s), [])
        self.assertEqual(add_row(self, s, "case/1").returncode, 0)  # 沒有更正別筆的新觀測，照樣要複查
        self.assertEqual(self.waiting(s), [3])

    def test_a_correction_written_before_the_reviewer_disagreed_is_reviewed(self):
        """複查包做好以後、比對以前，AI 自己先寫了一筆更正：它沒看過複查的意見，不能因為原本那一筆後來被不同意，就不用複查。"""
        s = self.fresh("case/1")
        d, pkg, key = self.prepare(s)
        with clock(-60):
            self.correct(s)  # 一分鐘以前就寫好了
        self.assertEqual(self.answer(d, pkg, key, real="fail", s=s).returncode, 0)
        self.assertEqual([(line["seq"], line["state"]) for line in self.log(s)], [(1, "disagree")])
        self.assertEqual(self.waiting(s), [2])
        self.assertLess(jsonl(s, "checks.jsonl")[1]["ts"], self.log(s)[0]["ts"])  # 樣本真的是更正在前、不同意在後

    def test_each_review_keeps_how_far_the_results_had_got(self):
        """比對的時候，記下 checks.jsonl 最後一筆的編號（結果列與裁決都算）：之後寫的，編號一定比它大。"""
        s = self.fresh("case/1", ("遊戲入口圖#1", "G1"))
        d, pkg, key = self.prepare(s)
        self.correct(s)  # 複查包做好以後才寫的第 3 筆：比對的時候已經有了
        self.assertEqual(self.answer(d, pkg, key, s=s).returncode, 0)
        self.assertEqual([(line["seq"], line["last_seq"]) for line in self.log(s)], [(1, 3), (2, 3)])

    def test_a_correction_written_after_the_disagreement_counts_whatever_the_clock_says(self):
        """時間只記到秒，電腦的時間也可能被調過：先後看編號。比對以後才寫的更正，同一秒寫的也算數，不用再複查一次。"""
        for name, ahead in (("the_same_second", 0), ("the_clock_was_set_back", -1), ("a_second_later", 1)):
            with self.subTest(name):
                s = self.fresh("case/1")
                review_all(self, s, real="fail")
                recorded = common.epoch_of(self.log(s)[0]["ts"])
                with mock.patch("common.now_ts", lambda: common.ts_of(recorded + ahead)):
                    self.correct(s)
                self.assertEqual(self.waiting(s), [])

    def test_a_correction_written_before_the_disagreement_is_reviewed_whatever_the_clock_says(self):
        """反過來：複查包做好以後、比對以前就寫好的更正，AI 沒看過複查的意見。跟比對在同一秒，或時間看起來比較晚，都照常複查。"""
        for name, ahead in (("the_same_second", 0), ("a_second_earlier", -1), ("the_clock_was_set_back", 1)):
            with self.subTest(name):
                s = self.fresh("case/1")
                d, pkg, key = self.prepare(s)
                compared = time.time()
                with mock.patch("common.now_ts", lambda: common.ts_of(compared + ahead)):
                    self.correct(s)
                with mock.patch("common.now_ts", lambda: common.ts_of(compared)):
                    self.assertEqual(self.answer(d, pkg, key, real="fail", s=s, how=call).returncode, 0)
                self.assertEqual([(line["seq"], line["state"], line["ts"]) for line in self.log(s)], [(1, "disagree", common.ts_of(compared))])
                self.assertEqual(self.waiting(s), [2])

    def test_a_review_recorded_by_an_older_version_is_ordered_by_the_time(self):
        """以前的複查紀錄沒有記編號，只能看時間：同一秒寫的分不出先後，當成之前，照常複查。"""
        for name, ahead, waiting in (("the_same_second", 0, [2]), ("a_second_earlier", -1, [2]), ("a_second_later", 1, [])):
            with self.subTest(name):
                s = self.fresh("case/1")
                review_all(self, s, real="fail")
                self.without_the_number(s)
                recorded = common.epoch_of(self.log(s)[0]["ts"])
                with mock.patch("common.now_ts", lambda: common.ts_of(recorded + ahead)):
                    self.correct(s)
                self.assertEqual(self.waiting(s), waiting)

    def test_only_the_first_correction_of_a_row_the_reviewer_disagreed_with_is_not_reviewed(self):
        """同一筆不同意過的列不能一再被引用：第二筆要更正它的寫不進去；改成更正第一筆更正的，就是沒有人不同意過的結果，要複查。"""
        s = self.fresh("case/1")
        review_all(self, s, real="fail")
        second = self.correct(s)
        r = add_row(self, s, "case/1", corrects=[1], note="再引用一次不同意過的那一筆")
        self.assertEqual((r.returncode, len(jsonl(s, "checks.jsonl"))), (2, 2), r.stdout)
        self.assertEqual(self.waiting(s), [])
        third = self.correct(s, corrects=[second])
        self.assertEqual(self.waiting(s), [third])

    def test_a_second_correction_in_an_old_log_is_reviewed(self):
        """舊的紀錄裡，同一筆不同意過的列被兩筆更正：只有第一筆不用複查。"""
        s = self.fresh("case/1")
        review_all(self, s, real="fail")
        self.correct(s)
        self.assertEqual(add_row(self, s, "case/1").returncode, 0)
        self.assertEqual(self.waiting(s), [3])  # 對照：還沒有寫 corrects 的第三筆本來就要複查
        records = jsonl(s, "checks.jsonl")
        records[2].update(corrects=[1], note="再引用一次不同意過的那一筆")
        write_text(os.path.join(s, "checks.jsonl"), "".join(json.dumps(record, ensure_ascii=False) + "\n" for record in records))
        self.assertEqual(self.waiting(s), [3])
        records[1].update(corrects=[], note="")  # 對照：第二筆沒有更正第 1 筆的話，第三筆才是第一筆更正它的，不用複查；要複查的換成第二筆
        write_text(os.path.join(s, "checks.jsonl"), "".join(json.dumps(record, ensure_ascii=False) + "\n" for record in records))
        self.assertEqual(self.waiting(s), [2])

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
                self.assertTrue(all((e["question"], e["numbers"]) == ("answer", NO_NUMBERS) and "是" in e["allowed"] for e in pkg["entries"]))
                self.assertEqual(self.answer(d, pkg, key, s=s, **kw).returncode, rc)
                self.assertEqual([l["state"] for l in self.log(s)], states)

    def test_case_text_carries_the_provider_name(self):
        text = json.dumps(self.prepare()[1], ensure_ascii=False)
        self.assertIn("看甲的遊戲商入口；預期：有甲入口、圖片正常", text)
        self.assertNotIn("{遊戲商}", text)
        self.assertNotIn("樣板商", text)

    def turn(self, action, words, s=None):
        return run("audit.py", action, "--session", s or self.s, stdin=words)

    def needing_review(self, s=None):
        s = s or self.s
        run("checks_validate.py", "--session", s)
        return [row["needs_audit"] for row in load(s, "checks-validated.json")["rows"]]

    def test_nothing_is_reviewed_unless_the_tester_asks_for_it(self):
        """平常不複查，有附截圖的也照 AI 寫的算；測試人員說要才打開。他後來說不用了，就再關掉。"""
        s = self.fresh("case/1", "廠商名稱#1", review=False)
        self.assertEqual(self.needing_review(s), [False, False])
        r = run("audit.py", "prepare", "--session", s)  # 沒有打開就做不出複查包：要說出來，不能像是都複查完了
        self.assertEqual((r.returncode, last_json(r)["ok"]), (2, False))
        self.assertIn("audit.py on", last_json(r)["problems"][0])
        self.assertFalse(os.path.exists(os.path.join(s, "audit", "package-1")))
        for action, words, needed in (("on", "這次也要複查", [True, True]), ("off", "不用再複查了", [False, False]), ("on", "還是要複查", [True, True])):
            with self.subTest(action, words=words):
                self.assertEqual(self.turn(action, words, s).returncode, 0)
                self.assertEqual(self.needing_review(s), needed)
                saved = load(s, "review.json")
                self.assertEqual((saved["on"], saved["quote"]), (action == "on", words))
        self.assertEqual(last_json(run("audit.py", "prepare", "--session", s))["package"], 1)

    def test_a_row_the_reviewer_disagreed_with_still_has_to_be_corrected(self):
        """關掉以後，已經複查過、看到的不同的照常要更正。"""
        d, pkg, key = self.prepare()
        self.assertEqual(self.answer(d, pkg, key, real="fail").returncode, 0)
        self.assertEqual(self.turn("off", "不用再複查了").returncode, 0)
        self.assertEqual(self.needing_review(), [True, True, True, True, False])

    def test_the_words_of_the_tester_are_needed(self):
        s = self.fresh("case/1", review=False)
        for action in ("on", "off"):
            with self.subTest(action):
                self.assertEqual(self.turn(action, "", s).returncode, 2)
                self.assertFalse(os.path.exists(os.path.join(s, "review.json")))

    def test_agent_file_has_a_description_and_no_browser_or_shell_tools(self):
        head = read_text(os.path.join(ROOT, ".claude", "agents", "checklist-auditor.md")).split("---")[1].splitlines()
        self.assertIn("tools: Read, Write", head)
        self.assertTrue(any(l.startswith("description: ") and len(l) > 20 for l in head))

    def test_agent_file_says_blank_pictures_are_never_a_result(self):
        """混入的空白圖只有 cannot_judge 才算抓到，代理要知道；即使那一項的未通過情況寫著空白。"""
        line = next(l for l in read_text(os.path.join(ROOT, ".claude", "agents", "checklist-auditor.md")).splitlines() if "全部" in l and "空白" in l)
        self.assertIn("`cannot_judge`", line)
        self.assertIn("`fail_when`", line)

    def test_agent_file_says_how_to_check_the_amounts(self):
        """金額只有複查會再算一次：代理要知道 numbers 是抄下來的、要自己從截圖讀出來重算，看不到就是 cannot_judge。"""
        text = read_text(os.path.join(ROOT, ".claude", "agents", "checklist-auditor.md"))
        for word in ("`numbers`", "`bets`", "`values`", "`captions`", "下注前", "投注額", "贏分", "結算後", "自己算一次"):
            with self.subTest(word):
                self.assertIn(word, text)
        line = next(l for l in text.splitlines() if "截圖上看不到" in l)
        self.assertIn("`cannot_judge`", line)


if __name__ == "__main__":
    unittest.main()
