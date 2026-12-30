# -*- coding: utf-8 -*-
"""截圖證據閘門（screenshot_evidence）與報告截圖連結／KPI／csv 的測試。

紅燈正對照優先：每種不合格型態都要讓驗證器變紅，且紅的原因是這條檢查（不是別的檢查）；
綠燈對照證明「共用同檔」「jpg」不會被誤擋。測試圖檔一律在測試內以 bytes 產生，不放進 repo。
"""
import csv
import html
import re
import unicodedata
import json
import os
import sys
import unittest

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from _shots import jpeg_bytes, png_bytes, write_shot  # noqa: E402
from test_games_schema import NEW, Base, D, gl, jl, nrow, vg, rc, _read  # noqa: E402
from test_single_format import live_rows  # noqa: E402

GEN_ART = os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", ".claude", "skills", "test-game-brand", "gen_run_artifacts.py")


class Gate(Base):
    def chk(self, rows, files=None, meta=NEW):
        """shots=False：只建 games.jsonl，截圖檔由本測試自己決定存在與否。"""
        d = self.mk(rows, meta, shots=False)
        for name, data in (files or {}).items():
            write_shot(d.rd, name, data)
        return vg.validate(d.rd)

    def states(self, res):
        return sorted(v["tag"] for v in res["checks"]["screenshot_evidence"]["tagged"])

    def red(self, rows, files=None, tags=None):
        res = self.chk(rows, files)
        self.assertRed(res, "screenshot_evidence")
        # 只有這條檢查紅：證明紅燈是它造成的，不是別的檢查共因
        others = [c for c, j in res["checks"].items() if c != "screenshot_evidence" and j["errors"]]
        self.assertEqual(others, [], others)
        if tags is not None:
            self.assertEqual(self.states(res), sorted(tags))
        return res

    # ---- 紅燈 ----
    def test_missing_field(self):
        self.red([nrow(1)], tags=["missing"])

    def test_null_field(self):
        self.red([nrow(1, screenshots=None)], tags=["missing"])

    def test_not_a_list(self):
        self.red([nrow(1, screenshots="g1.png")], {"g1.png": png_bytes()}, tags=["not_list"])
        self.red([nrow(1, screenshots={"a": "g1.png"})], {"g1.png": png_bytes()}, tags=["not_list"])

    def test_empty_list(self):
        self.red([nrow(1, screenshots=[])], tags=["empty"])

    def test_missing_file(self):
        self.red([nrow(1, screenshots=["nope.png"])], tags=["missing"])

    def test_zero_byte(self):
        self.red([nrow(1, screenshots=["z.png"])], {"z.png": b""}, tags=["empty"])

    def test_wrong_magic_with_png_name(self):
        self.red([nrow(1, screenshots=["fake.png"])], {"fake.png": b"<html>not an image</html>"}, tags=["not_image"])
        # 副檔名 jpg 但內容是 PNG 以外的東西、以及 png 名稱放 JPEG 內容：magic 兩種都接受（只驗「是圖」）
        self.red([nrow(1, screenshots=["fake.jpg"])], {"fake.jpg": b"GIF89a....."}, tags=["not_image"])

    def test_path_escape_and_bad_names(self):
        ok = {"x.png": png_bytes()}
        for bad in ("../x.png", "sub/x.png", "..\\x.png", "a\\b.png", "/etc/passwd.png", "x.txt", "x.png ", "", "..", "x"):
            with self.subTest(bad=bad):
                self.red([nrow(1, screenshots=[bad])], ok, tags=["bad_name"])
        self.red([nrow(1, screenshots=[123])], ok, tags=["bad_name"])

    def test_absolute_path_pointing_at_a_real_valid_image(self):
        res = self.chk([nrow(1, screenshots=["x.png"])], {"x.png": png_bytes()})
        self.assertClean(res)                                # 對照：同一檔用相對名＝綠
        d = self.mk([nrow(1, screenshots=["x.png"])], NEW, shots=False)
        write_shot(d.rd, "x.png")
        absname = os.path.join(d.rd, "screenshots", "x.png")
        d2 = self.mk([nrow(1, screenshots=[absname])], NEW, shots=False)
        res = vg.validate(d2.rd)
        self.assertRed(res, "screenshot_evidence")
        self.assertEqual(self.states(res), ["bad_name"])

    def test_symlink_escape_is_bad_name(self):
        d = self.mk([nrow(1, screenshots=["link.png"])], NEW, shots=False)
        outside = os.path.join(d.rd, "outside.png")
        with open(outside, "wb") as f:
            f.write(png_bytes())
        os.makedirs(os.path.join(d.rd, "screenshots"))
        try:
            os.symlink(outside, os.path.join(d.rd, "screenshots", "link.png"))
        except OSError:
            self.skipTest("no symlink support")
        res = vg.validate(d.rd)
        self.assertRed(res, "screenshot_evidence")
        self.assertEqual(self.states(res), ["bad_name"])

    def test_load_fail_row_without_screenshots_is_red(self):
        lf = nrow(2, "LOAD_FAIL", before_bal=None, after_bal=None, delta=None, bet=None, win=None)
        res = self.red([nrow(1, screenshots=["a.png"]), lf], {"a.png": png_bytes()}, tags=["missing"])
        self.assertEqual([v["idx"] for v in res["checks"]["screenshot_evidence"]["tagged"]], [2])
        # 對照：同一列補上有效失敗截圖＝綠
        lf2 = dict(lf, screenshots=["g2-fail.png"])
        self.assertClean(self.chk([nrow(1, screenshots=["a.png"]), lf2], {"a.png": png_bytes(), "g2-fail.png": png_bytes()}))

    def test_violation_has_idx_name_state_and_no_absolute_path(self):
        res = self.red([nrow(1, screenshots=["nope.png"])], tags=["missing"])
        ex = res["checks"]["screenshot_evidence"]["examples"][0]
        self.assertEqual(ex["idx"], 1)
        self.assertIn("nope.png", ex["msg"])
        d_ = self.mk([nrow(1, screenshots=["nope.png"])], NEW, shots=False)
        ex = vg.validate(d_.rd)["checks"]["screenshot_evidence"]["examples"][0]
        self.assertNotIn(d_.rd, ex["msg"])                           # 訊息不帶絕對路徑
        self.assertNotIn(os.sep + "screenshots" + os.sep, ex["msg"])

    def test_every_listed_file_is_checked_not_just_the_first(self):
        self.red([nrow(1, screenshots=["a.png", "b.png"])], {"a.png": png_bytes()}, tags=["missing"])

    def test_applies_to_every_flow_kind(self):
        meta = {"schema_version": 2, "flow_kind": "live"}
        d = self.mk(live_rows(3, seen=True), meta, shots=False)
        res = vg.validate(d.rd)
        self.assertRed(res, "screenshot_evidence")
        self.assertEqual(self.states(res), ["missing"] * 3)

    def test_screenshots_dir_symlink_is_rejected(self):
        d = self.mk([nrow(1, screenshots=["a.png"])], NEW, shots=False)
        other = self.mk([], NEW)
        write_shot(other.rd, "a.png")
        try:
            os.symlink(os.path.join(other.rd, "screenshots"), os.path.join(d.rd, "screenshots"))
        except OSError:
            self.skipTest("no symlink support")
        res = vg.validate(d.rd)
        self.assertRed(res, "screenshot_evidence")
        self.assertEqual(self.states(res), ["bad_name"])

    def test_case_must_match_listing_exactly_even_on_case_insensitive_fs(self):
        """模擬不分大小寫的檔案系統（isfile／getsize／open 對 G1.PNG 也成功）：只有「檔名須在 listdir 內且大小寫一致」那一行擋得住。"""
        from unittest import mock
        d = self.mk([], NEW)
        write_shot(d.rd, "g1.png")
        self.assertEqual(rc.shot_state(d.rd, "g1.png"), "ok")
        with mock.patch.object(rc.os.path, "isfile", return_value=True), \
                mock.patch.object(rc.os.path, "getsize", return_value=len(png_bytes())), \
                mock.patch("builtins.open", mock.mock_open(read_data=png_bytes())):
            self.assertEqual(rc.shot_state(d.rd, "G1.PNG"), "missing")
            self.assertEqual(rc.shot_state(d.rd, "g1.PNG"), "missing")
            self.assertEqual(rc.shot_state(d.rd, "g1.png"), "ok")        # 對照：大小寫一致照過

    def test_nfd_filename_on_disk_matches_nfc_name_in_row(self):
        """macOS 常把中文檔名存成 NFD；列上寫 NFC 也要判 ok（Linux 可實際建 NFD 檔名）。大小寫仍須一致。"""
        import unicodedata
        nfc = unicodedata.normalize("NFC", "が1.png")
        nfd = unicodedata.normalize("NFD", nfc)
        self.assertNotEqual(nfc, nfd)
        d = self.mk([], NEW)
        try:
            write_shot(d.rd, nfd)
        except OSError:
            self.skipTest("filesystem normalizes names")
        if nfc in os.listdir(os.path.join(d.rd, "screenshots")):
            self.skipTest("filesystem normalizes names")
        self.assertEqual(rc.shot_state(d.rd, nfc), "ok")
        self.assertEqual(rc.shot_state(d.rd, nfd), "ok")
        self.assertEqual(rc.shot_state(d.rd, nfc.replace(".png", ".PNG")), "missing")
        self.assertEqual(rc.shot_counts(d.rd, [{"screenshots": [nfc]}]), (1, 0))      # 計數也要認得同一檔

    # ---- NFC 對照開出的繞過路徑（Linux 直接建 NFD／非標準順序檔名）----
    NFC = unicodedata.normalize("NFC", "\u00e9.png")           # é.png（單一碼位）
    NFD = unicodedata.normalize("NFD", "\u00e9.png")           # e + 結合重音

    def _fs_keeps_forms(self, d):
        write_shot(d.rd, self.NFD)
        names = os.listdir(os.path.join(d.rd, "screenshots"))
        if self.NFC in names or self.NFD not in names:
            self.skipTest("filesystem normalizes names")

    def test_nfc_name_with_nfd_symlink_to_outside_is_bad_name(self):
        d = self.mk([nrow(1, screenshots=[self.NFC])], NEW, shots=False)
        outside = os.path.join(d.rd, "outside.png")
        with open(outside, "wb") as f:
            f.write(png_bytes())
        os.makedirs(os.path.join(d.rd, "screenshots"))
        try:
            os.symlink(outside, os.path.join(d.rd, "screenshots", self.NFD))
        except OSError:
            self.skipTest("no symlink support")
        if self.NFC in os.listdir(os.path.join(d.rd, "screenshots")):
            self.skipTest("filesystem normalizes names")
        self.assertEqual(rc.shot_state(d.rd, self.NFC), "bad_name")
        res = vg.validate(d.rd)
        self.assertRed(res, "screenshot_evidence")
        self.assertEqual(self.states(res), ["bad_name"])

    def test_link_href_uses_the_verified_physical_name(self):
        """NFD 實體檔＋NFC 列名：驗證器判 ok，連結 href 解碼後必須等於實體 NFD 名（不是列上 NFC 名），顯示文字仍是列上名。"""
        import urllib.parse
        d = self.mk([], NEW)
        self._fs_keeps_forms(d)
        listing = rc.shot_listing(d.rd)
        h = rc.shot_links_html(d.rd, {"screenshots": [self.NFC]}, listing)
        m = re.search(r'href="screenshots/([^"]*)"', h)
        self.assertIsNotNone(m, h)
        self.assertEqual(urllib.parse.unquote(m.group(1)), self.NFD)
        self.assertIn(">" + html.escape(self.NFC) + "</a>", h)
        self.assertTrue(os.path.isfile(os.path.join(d.rd, "screenshots", urllib.parse.unquote(m.group(1)))))

    def test_exact_name_wins_over_nfc_lookalike(self):
        d = self.mk([], NEW)
        self._fs_keeps_forms(d)                                      # NFD 檔：有效 PNG
        write_shot(d.rd, self.NFC, b"")                              # NFC 檔：0 byte
        self.assertEqual(rc.shot_state(d.rd, self.NFC), "empty")     # 精確命中優先，不借 NFD 那份有效檔
        self.assertEqual(rc.shot_state(d.rd, self.NFD), "ok")

    def test_nfc_collision_without_exact_name_is_bad_name(self):
        """兩個不同順序的結合字元寫法（都不是 NFC 形）NFC 後相同；列寫 NFC 形、無精確名 → 不任選，bad_name。"""
        a, b = "o\u0328\u0304.png", "o\u0304\u0328.png"
        nfc = unicodedata.normalize("NFC", a)
        self.assertEqual(nfc, unicodedata.normalize("NFC", b))
        self.assertNotIn(nfc, (a, b))
        d = self.mk([nrow(1, screenshots=[nfc])], NEW, shots=False)
        write_shot(d.rd, a)
        write_shot(d.rd, b)
        names = os.listdir(os.path.join(d.rd, "screenshots"))
        if len(names) != 2:
            self.skipTest("filesystem normalizes names")
        self.assertEqual(rc.shot_state(d.rd, nfc), "bad_name")
        res = vg.validate(d.rd)
        self.assertRed(res, "screenshot_evidence")
        self.assertIn("NFC 同名多檔", res["checks"]["screenshot_evidence"]["examples"][0]["msg"])
        self.assertEqual(rc.shot_state(d.rd, a), "ok")               # 精確名仍可用
        self.assertEqual(rc.shot_state(d.rd, b), "ok")

    def test_counts_when_nfc_collides_both_files_unreferenced(self):
        a, b = "o\u0328\u0304.png", "o\u0304\u0328.png"
        nfc = unicodedata.normalize("NFC", a)
        d = self.mk([], NEW)
        write_shot(d.rd, a)
        write_shot(d.rd, b)
        if len(os.listdir(os.path.join(d.rd, "screenshots"))) != 2:
            self.skipTest("filesystem normalizes names")
        self.assertEqual(rc.shot_counts(d.rd, [{"screenshots": [nfc]}]), (0, 2))      # 撞名：誰都不算被引用
        self.assertEqual(rc.shot_counts(d.rd, [{"screenshots": [a]}]), (1, 1))        # 精確指名：只那個算

    def test_listdir_called_once_per_validation(self):
        from unittest import mock
        rows = [nrow(i, screenshots=[f"s{i}.png"]) for i in range(1, 6)]
        d = self.mk(rows, NEW, shots=False)
        for i in range(1, 6):
            write_shot(d.rd, f"s{i}.png")
        with mock.patch.object(rc.os, "listdir", wraps=os.listdir) as m:
            vg.validate(d.rd)
        shot_calls = [c for c in m.call_args_list if str(c.args[0]).endswith("screenshots")]
        self.assertEqual(len(shot_calls), 1)

    # ---- 綠燈 ----
    def test_png_name_with_jpeg_content_is_green(self):
        self.assertClean(self.chk([nrow(1, screenshots=["real-jpeg.png"])], {"real-jpeg.png": jpeg_bytes()}))

    def test_shared_file_across_rows_is_green(self):
        rows = [nrow(1, screenshots=["shared.png"]), nrow(2, screenshots=["shared.png", "own2.png"])]
        res = self.chk(rows, {"shared.png": png_bytes(), "own2.png": png_bytes()})
        self.assertClean(res)
        self.assertEqual(res["checks"]["screenshot_evidence"]["evaluated"], 2)

    def test_live_rows_share_one_record_screenshot(self):
        rows = [dict(r, screenshots=["table-records.png"]) for r in live_rows(10, seen=True)]
        d = self.mk(rows, {"schema_version": 2, "flow_kind": "live"}, shots=False)
        write_shot(d.rd, "table-records.png")
        res = vg.validate(d.rd)
        self.assertEqual(res["checks"]["screenshot_evidence"]["errors"], 0, res["checks"]["screenshot_evidence"])
        self.assertEqual(res["checks"]["screenshot_evidence"]["evaluated"], 10)

    def test_jpg_and_jpeg_and_uppercase_ext(self):
        rows = [nrow(1, screenshots=["a.jpg"]), nrow(2, screenshots=["b.JPEG"]), nrow(3, screenshots=["c.PNG"])]
        self.assertClean(self.chk(rows, {"a.jpg": jpeg_bytes(), "b.JPEG": jpeg_bytes(), "c.PNG": png_bytes()}))

    def test_no_report_dir_is_not_evaluated_not_pass(self):
        items = [(1, nrow(1))]
        C = vg.run_checks(items, [], False, 1, NEW)
        j = C["screenshot_evidence"].to_json()
        self.assertEqual((j["status"], j["evaluated"]), ("not_evaluated", 0))

    def test_unreferenced_counts_only_images(self):
        d = self.mk([nrow(1, screenshots=["a.png"])], NEW, shots=False)
        for n in ("a.png", "orphan.PNG", "orphan2.jpeg"):
            write_shot(d.rd, n)
        for n in (".DS_Store", "Thumbs.db", "notes.txt"):
            with open(os.path.join(d.rd, "screenshots", n), "wb") as f:
                f.write(b"x")
        os.makedirs(os.path.join(d.rd, "screenshots", "sub.png"))      # 目錄不算檔
        with open(os.path.join(d.rd, "games.jsonl"), encoding="utf-8") as f:
            games = [json.loads(x) for x in f]
        self.assertEqual(rc.shot_counts(d.rd, games), (1, 2))

    def test_check_registered_in_titles_and_ids(self):
        self.assertIn("screenshot_evidence", vg.CHECK_IDS)
        self.assertIn("screenshot_evidence", vg.CHECK_TITLES)


class NotGreenReason(Base):
    def test_reason_mentions_screenshots_when_that_is_the_only_error(self):
        d = self.mk([nrow(1)], NEW, shots=False)
        res = vg.validate(d.rd)
        txt = rc.not_green_reason(res, {"reasons": []})
        self.assertIn("截圖", txt)
        self.assertNotEqual(txt, "有非乾淨通過的列或檢查未通過")

    def test_reason_mentions_screenshots_when_mixed_with_other_errors(self):
        d = self.mk([nrow(1, rounds=ABSENT_ROUNDS)], NEW, shots=False)
        res = vg.validate(d.rd)
        self.assertGreater(res["error_count"], res["checks"]["screenshot_evidence"]["errors"])
        self.assertIn("截圖", rc.not_green_reason(res, {"reasons": []}))

    def test_generator_banner_blocks_green_and_says_why(self):
        d = self.mk([nrow(1), nrow(2)], NEW, glist=gl(2), shots=False)
        p, h = d.qa("simple")
        self.assertFalse(jl(p)["all_green"])
        self.assertIn("不算全綠", h)
        self.assertIn("截圖", h[h.index("不算全綠"):h.index("不算全綠") + 400])


ABSENT_ROUNDS = None   # rounds=None 會讓 row_shape 紅（與截圖錯誤並存）


class Links(Base):
    def mk2(self, rows, files=(), **kw):
        d = self.mk(rows, NEW, glist=gl(len(rows)), shots=False, **kw)
        for n in files:
            write_shot(d.rd, n)
        return d

    def pages(self, d):
        out = {}
        for v in ("full", "simple"):
            p, h = d.qa(v)
            self.assertEqual(p.returncode, 0, p.stderr)
            out[v] = h
        p, h = d.detail()
        self.assertEqual(p.returncode, 0, p.stderr)
        out["detail"] = h
        return out

    def test_links_present_in_all_three_pages_with_attrs_and_note(self):
        d = self.mk2([nrow(1, screenshots=["g1-spin.png"])], ["g1-spin.png"])
        for k, h in self.pages(d).items():
            self.assertIn('<a href="screenshots/g1-spin.png" target="_blank" rel="noopener">g1-spin.png</a>', h, k)
            self.assertIn("連結需與 screenshots 資料夾放在一起才能開啟", h, k)
            self.assertNotIn("<img", h, k)

    def test_filename_with_quote_and_angle_is_escaped_and_url_quoted(self):
        name = 'a"b<c>&d e.png'
        d = self.mk2([nrow(1, screenshots=[name])], [name])
        for k, h in self.pages(d).items():
            self.assertNotIn('a"b<c>', h, k)
            self.assertNotIn("<c>", h, k)
            self.assertIn('href="screenshots/a%22b%3Cc%3E%26d%20e.png"', h, k)
            self.assertIn(html.escape(name), h, k)

    def test_missing_file_gets_marker_but_still_listed(self):
        d = self.mk2([nrow(1, screenshots=["gone.png"])])
        for k, h in self.pages(d).items():
            self.assertIn("gone.png", h, k)
            self.assertIn("缺", h, k)

    def test_no_field_marker(self):
        d = self.mk2([nrow(1)])
        for k, h in self.pages(d).items():
            self.assertIn("無截圖", h, k)

    def test_bad_name_is_text_not_link(self):
        d = self.mk2([nrow(1, screenshots=["../evil.png"])])
        for k, h in self.pages(d).items():
            self.assertNotIn('href="screenshots/..', h, k)
            self.assertNotIn("evil.png\" target", h, k)
            self.assertIn("../evil.png", h, k)
            self.assertIn("檔名不合規則", h, k)

    def test_fatal_level_still_shows_links(self):
        d = self.mk([nrow(1, screenshots=["g1.png"])], None, glist=gl(1), shots=False)     # 無 run-meta＝致命
        write_shot(d.rd, "g1.png")
        for v in ("full", "simple"):
            p, h = d.qa(v)
            self.assertEqual(p.returncode, 0, p.stderr)
            self.assertIn('class="verdict fatal"' if v == "full" else "致命", h)
            self.assertIn('<a href="screenshots/g1.png"', h, v)
        p, h = d.detail()
        self.assertIn('<a href="screenshots/g1.png"', h)

    def test_detail_only_shows_blocked_state_for_screenshot_violations(self):
        d = self.mk2([nrow(1), nrow(2, screenshots=["gone.png"])])
        p, h = d.detail()
        self.assertEqual(p.returncode, 0, p.stderr)
        self.assertIn("無截圖", h)                                   # 缺欄位那列
        self.assertIn("（缺：檔案不存在）", h)                       # 檔案不存在那列
        self.assertIn("2 項錯誤（不算全綠）", h)                      # 頂端驗證器紅框：擋綠＋點名這條檢查與兩列違規
        self.assertIn("[screenshot_evidence] 行 1 idx=1", h)
        self.assertIn("[screenshot_evidence] 行 2 idx=2", h)

    def test_no_repo_paths_in_new_html(self):
        import re
        pat = re.compile(r"\.py\b|docs/|\.claude/|CLAUDE\.md|SKILL\.md|scripts/")
        d = self.mk2([nrow(1, screenshots=["g1.png"]), nrow(2)], ["g1.png"])
        for k, h in self.pages(d).items():
            self.assertEqual(pat.findall(h), [], k)


class KpiAndCsv(Base):
    def test_kpi_counts_referenced_valid_vs_unreferenced(self):
        rows = [nrow(1, screenshots=["a.png", "shared.png"]), nrow(2, screenshots=["shared.png", "missing.png", "zero.png"])]
        d = self.mk(rows, NEW, glist=gl(2), shots=False)
        for n in ("a.png", "shared.png", "orphan1.png", "orphan2.jpg"):
            write_shot(d.rd, n)
        write_shot(d.rd, "zero.png", b"")
        p, h = d.qa("full")
        j = jl(p)
        self.assertEqual(j["screenshots"], 2)                    # a、shared（不重複；missing／zero 不算有效）
        self.assertEqual(j["screenshots_unreferenced"], 2)       # orphan1、orphan2（被引用但無效的 zero 不算未引用）
        self.assertIn("列上引用且有效", h)
        self.assertIn("未被任何列引用", h)

    def test_narrator_evidence_note_cannot_override_mechanical_counts(self):
        d = self.mk([nrow(1, screenshots=["a.png"])], NEW, glist=gl(1), shots=False)
        write_shot(d.rd, "a.png")
        nf = os.path.join(d.rd, "nar.json")
        with open(nf, "w", encoding="utf-8") as f:
            json.dump({"evidence_note": "共 999 張截圖"}, f)
        out = os.path.join(d.rd, "o.html")
        p = d.run([os.path.join(os.path.dirname(GEN_ART), "..", "qa-report", "gen_qa_report.py"), d.rd, "--variant", "full", "--input", nf, "--out", out])
        self.assertEqual(p.returncode, 0, p.stderr)
        h = _read(out)
        self.assertIn("共 999 張截圖", h)
        self.assertIn("列上引用且有效 <b>1 張</b>", h)

    def test_unreferenced_counts_even_when_no_row_has_screenshots(self):
        d = self.mk([nrow(1)], NEW, glist=gl(1), shots=False)
        write_shot(d.rd, "x.png")
        j = jl(d.qa("full")[0])
        self.assertEqual((j["screenshots"], j["screenshots_unreferenced"]), (0, 1))

    def test_csv_formula_guard_on_screenshots_cell(self):
        rows = [nrow(1, screenshots=["=cmd.png"]), nrow(2, screenshots=["+x.png"]), nrow(3, screenshots=["@y.png", "b.png"]),
                nrow(4, screenshots=["-z.png"]), nrow(5, screenshots=["ok.png"])]
        d = self.mk(rows, NEW, glist=gl(5), shots=False)
        p, _ = d.art()
        self.assertEqual(p.returncode, 0, p.stderr)
        with open(os.path.join(d.rd, "games.csv"), encoding="utf-8-sig", newline="") as f:
            got = [x["screenshots"] for x in csv.DictReader(f)]
        self.assertEqual(got, ["'=cmd.png", "'+x.png", "'@y.png;b.png", "'-z.png", "ok.png"])

    def test_csv_has_screenshots_column_semicolon_joined(self):
        rows = [nrow(1, screenshots=["a.png", "b.png"]), nrow(2, screenshots=["c.png"])]
        d = self.mk(rows, NEW, glist=gl(2), shots=False)
        for n in ("a.png", "b.png", "c.png"):
            write_shot(d.rd, n)
        p, _ = d.art()
        self.assertEqual(p.returncode, 0, p.stderr)
        with open(os.path.join(d.rd, "games.csv"), encoding="utf-8-sig", newline="") as f:
            r = list(csv.DictReader(f))
        self.assertEqual([x["screenshots"] for x in r], ["a.png;b.png", "c.png"])


if __name__ == "__main__":
    unittest.main()
