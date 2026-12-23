# -*- coding: utf-8 -*-
"""報告頂端呈現分級：不綠時不得維持綠色／通過字樣（斷言針對頂端區塊與 class，不只是字串存在）。

分級：全綠＝ok（呈現不變）；不綠＝notgreen（琥珀、保留數字但標「列狀態，不含格式／覆蓋判定」、lead 前置「不算全綠」）；
驗證器致命（rc=2）＝fatal（紅、不得出現任何通過數字／百分比、simple 的 PASS 降級為灰色「PASS（未驗證）」）。
"""
import os
import re
import sys
import unittest

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from test_single_format import GEN_QA, Base, jl, live_rows, run, spin_rows  # noqa: E402
import report_common as rc  # noqa: E402

M = "init_run_meta"


def top_full(text):
    """full 版頂端：verdict 卡片＋關鍵指標區（到第 02 區之前）。"""
    a = text.index('<div class="verdict ')
    b = text.index('<span class="sec-no">02</span>')
    return text[a:b]


def top_simple(text):
    """simple 版頂端：KPI 列＋結論＋警示（到明細表之前）。"""
    a = text.index('<div class="kpi">')
    b = text.index("<table><thead>")
    return text[a:b]


def pick(d):
    res = {}
    for name, p, text in d.outputs():
        assert p.returncode == 0, (name, p.stderr)
        res[name] = (jl(p), text)
    return res


class Degrade(Base):
    def init_dir(self, flow, game, rows):
        d = self.mk()
        self.assertEqual(d.init("--flow-kind", flow, "--game", game).returncode, 0)
        d.write_rows(rows)
        return d

    # (a) 忘了 init：run-meta 手寫、沒有版本 → 致命
    def forgot_init(self):
        d = self.mk(live_rows(10, seen=True),
                    meta={"site": "x", "segment": "live", "brand": "T9真人", "table": "TableA"})
        return pick(d)

    def test_a_fatal_has_no_pass_numbers_and_red_frame(self):
        res = self.forgot_init()
        full, simple = res["qa-full"][1], res["qa-simple"][1]
        tf, ts = top_full(full), top_simple(simple)
        for label, top in (("full", tf), ("simple", ts)):
            self.assertNotIn("乾淨通過", top, label)
            self.assertNotIn("通過類款數", top, label)
            self.assertIsNone(re.search(r"\d+\s*%", top), label)
            self.assertIsNone(re.search(r"通過[^<，。]{0,10}\d+\s*/\s*\d+", top), label)
            self.assertIn("致命：資料無法驗證", top, label)
        self.assertRegex(tf, r'<div class="verdict fatal">')              # 邊框 class：致命＝紅，不是 ok
        self.assertIn('<span class="chip fail">', tf)
        self.assertNotIn('class="chip pass"', tf)
        self.assertNotIn('class="chip warn"', tf)
        self.assertNotIn('class="metric ok"', tf)                          # 指標區沒有任何綠色數字
        self.assertIn("verdict.fatal{border-left-color:var(--red)}", full)
        self.assertIn('<div class="concl fatal">', ts)
        self.assertIn(".concl.fatal{border-left-color:var(--neg)}", simple)

    def test_a_simple_pass_cells_degrade_to_neutral(self):
        simple = self.forgot_init()["qa-simple"][1]
        self.assertNotIn('class="st pass"', simple)
        self.assertEqual(len(re.findall(r'<span class="st skip">PASS（未驗證）</span>', simple)), 10)
        self.assertIn("<th>狀態（未驗證，不可採信）</th>", simple)

    def test_a_detail_and_summary(self):
        res = self.forgot_init()
        det = res["detail"][1]
        self.assertNotIn('class="st pass"', det)
        self.assertIn("PASS（未驗證）", det)
        self.assertNotIn("乾淨通過", det[:det.index("<table>")])
        md = res["art"][1]
        self.assertIn("致命：資料無法驗證", md)
        self.assertNotIn("乾淨通過（PASS）", md)

    # (b) 捕魚替補：預定 FishGame 實跑 SlotSub
    def subst(self):
        r = spin_rows()
        r[0].update(name="SlotSub", flow_kind="spin", note="捕魚進不去，改跑電子替補")
        return pick(self.init_dir("fishing", "FishGame", r))

    def test_b_substitute_coverage_kpi_and_lead(self):
        res = self.subst()
        for name in ("qa-full", "qa-simple", "detail"):
            self.assertFalse(res[name][0]["all_green"], name)
        tf, ts = top_full(res["qa-full"][1]), top_simple(res["qa-simple"][1])
        self.assertIn("預定項目已測 0/1（名稱不符）", tf)
        self.assertIn("預定項目已測 0/1（名稱不符）", ts)
        self.assertIn("預定項目已測 0/1（名稱不符）", res["detail"][1])
        self.assertIn("預定項目已測 0/1（名稱不符）", res["art"][1])
        self.assertNotIn('<div class="num">1/1</div><div class="lab">覆蓋率', tf)
        self.assertIsNone(re.search(r"覆蓋率（跑過款/清單款） <b[^>]*>1/1", ts))
        self.assertIn("不算全綠：", re.search(r'<p class="lead">(.*?)</p>', tf, re.S).group(1))
        self.assertIn("不算全綠：", re.search(r'<div class="concl notgreen">(.*?)</div>', ts, re.S).group(1))
        self.assertIn('<div class="verdict notgreen">', tf)
        self.assertNotIn('class="chip pass"', tf)
        self.assertIn("列狀態，不含格式／覆蓋判定", tf)
        self.assertIn("列狀態，不含格式／覆蓋判定", ts)
        self.assertNotIn('class="metric ok"', tf)
        for top in (tf, ts):
            self.assertIn("預定名稱比對：1 項已比對，其中 1 項不符", top)
            self.assertRegex(top, r"通過類款數（含附條件）[^<]*（列狀態，不含格式／覆蓋判定）")
        self.assertIn('<span class="st pass">PASS</span>', res["qa-simple"][1])      # notgreen：逐列 PASS 維持綠色
        self.assertIn("verdict.notgreen{border-left-color:var(--amber)}", res["qa-full"][1])

    # (c) rc=1：格式錯誤（缺下注證據欄）、非致命
    def test_c_rc1_not_green_style(self):
        r = spin_rows()
        del r[0]["bet_debited"], r[0]["bet_record_seen"]
        d = self.init_dir("spin", "GameA", r)
        res = pick(d)
        for name in ("qa-full", "qa-simple", "detail", "art"):
            self.assertEqual(res[name][0]["schema_rc"], 1, name)
            self.assertFalse(res[name][0]["all_green"], name)
        tf, ts = top_full(res["qa-full"][1]), top_simple(res["qa-simple"][1])
        self.assertIn('<div class="verdict notgreen">', tf)
        self.assertIn('<div class="concl notgreen">', ts)
        self.assertNotIn('class="chip pass"', tf)
        self.assertNotIn('class="metric ok"', tf)
        self.assertNotIn('class="pos">1/1', ts)
        self.assertNotIn('<b class="pos">', re.sub(r"淨輸贏.*?</span>", "", ts))      # KPI 沒有綠色（淨輸贏另計）
        self.assertIn("不算全綠：", re.search(r'<p class="lead">(.*?)</p>', tf, re.S).group(1))
        self.assertIn("列狀態，不含格式／覆蓋判定", tf)
        self.assertIn("列狀態，不含格式／覆蓋判定", ts)
        self.assertIn("列狀態，不含格式／覆蓋判定", res["art"][1])

    # (d) 全綠正對照：呈現不變
    def test_d_green_control_unchanged(self):
        d = self.init_dir("live", "TableA", live_rows(10, seen=True))
        res = pick(d)
        for name in ("qa-full", "qa-simple", "detail", "art"):
            self.assertTrue(res[name][0]["all_green"], name)
        tf, ts = top_full(res["qa-full"][1]), top_simple(res["qa-simple"][1])
        self.assertIn('<div class="verdict ok">', tf)
        self.assertIn('<span class="chip pass">乾淨通過 1/1（100%）</span>', tf)
        self.assertIn('class="metric ok"', tf)
        self.assertNotIn("不算全綠：", tf)
        self.assertNotIn("列狀態，不含格式／覆蓋判定", tf + ts)
        self.assertIn('<div class="concl ok">', ts)
        self.assertIn('<b class="pos">1/1</b>', ts)
        self.assertIn("預定名稱比對：1 項已比對", res["qa-full"][1])
        self.assertNotIn("其中", re.search(r"預定名稱比對：[^<]*", res["qa-full"][1]).group(0))      # 全符維持原文
        self.assertNotIn("通過類款數（含附條件）· 全庫（列狀態", tf)
        self.assertNotIn("通過類款數（含附條件）·全庫（列狀態", ts)
        self.assertEqual(len(re.findall(r'class="st pass">PASS</span>', res["qa-simple"][1])), 10)
        self.assertIn("覆蓋率 <b>1/1</b>", res["detail"][1])


SENT = {k: f"哨兵{k}XYZ" for k in ("title", "title_simple", "sub", "chip", "para", "para2", "alert", "method",
                                 "passdef", "winnote", "evnote", "rec", "reviewer",
                                 "brand", "date", "time", "site", "account", "viewport", "unknown",
                                 "dtitle", "dobs", "dnote", "dtitle2", "shot", "flow", "mc")}
TOP_KEYS = ("title", "title_simple", "sub", "chip", "para", "para2", "alert",
            "reviewer", "brand", "date", "time", "site", "account", "viewport", "unknown")     # 頂端區塊不得出現（非 ok）
HEAD_ONLY_KEYS = ("title", "title_simple", "sub", "chip", "reviewer", "brand", "date", "time", "site", "account",
                  "viewport", "unknown")                                        # notgreen：整頁任何位置都不得出現
BODY_KEYS = ("method", "passdef", "winnote", "evnote", "rec")                       # 原位置保留（notgreen／ok）
NAR = {"reviewer": SENT["reviewer"], "title": SENT["title"], "title_simple": SENT["title_simple"], "sub": SENT["sub"],
       "brand": SENT["brand"], "date": SENT["date"], "time_range": SENT["time"], "site": SENT["site"],
       "account": SENT["account"], "viewport": SENT["viewport"], "mystery_key": SENT["unknown"],
       "defects": [{"id": "D1", "sev": "P2", "side": "平台", "title": SENT["dtitle"], "scope": "s", "status": "open",
                    "observed": SENT["dobs"]},
                   {"id": "D2", "sev": "P3", "side": "平台", "title": SENT["dtitle2"], "scope": "s", "status": "open"}],
       "defects_note": SENT["dnote"],
       "evidence_shots": [[SENT["shot"], "d"]],
       "verdict": {"chips": [SENT["chip"]], "paragraphs": [SENT["para"], SENT["para2"]]},
       "alerts": [SENT["alert"]],
       "method": {"coverage": {SENT["method"]: "v"}, "pass_def": SENT["passdef"],
                  "flow": [{"t": SENT["flow"], "d": "d"}]},
       "summary": {"win_note": SENT["winnote"], "manual_confirms": [{"id": "g1", "name": SENT["mc"], "text": "t"}]},
       "evidence_note": SENT["evnote"],
       "recommendations": [{"title": SENT["rec"], "pri": "P2", "owner": "QA", "body": "b"}]}


def gen_with_input(d, variant="full"):
    import json
    d.put("nar.json", json.dumps(NAR, ensure_ascii=False))
    out = os.path.join(d.rd, f"_n-{variant}.html")
    p = run(GEN_QA, d.rd, "--variant", variant, "--input", os.path.join(d.rd, "nar.json"), "--out", out)
    assert p.returncode == 0, p.stderr
    with open(out, encoding="utf-8") as f:
        return jl(p), f.read()


def head_full(text):
    """full 版整個頂端：<title>、標題、副標、meta、verdict 卡、關鍵指標（到第 02 區之前）。"""
    return text[:text.index('<span class="sec-no">02</span>')]


def head_simple(text):
    return text[:text.index("<table><thead>")]


def supp_block(text):
    m = re.search(r'<div class="nar-supp".*?</div>', text, re.S)
    return m.group(0) if m else ""


class NarratorInput(Base):
    """敘述輸入白名單：非 ok 時頂端只放產生器內容（哨兵法：每個敘述欄位放獨特字串）。"""

    def rows10(self):
        return live_rows(10, seen=True)

    def notgreen_dir(self):
        d = self.mk()
        self.assertEqual(d.init("--flow-kind", "live", "--game", "OtherTable").returncode, 0)     # 名稱不符 → notgreen、rc 0
        d.write_rows(self.rows10())
        return d

    def fatal_dir(self):
        return self.mk(self.rows10(), meta={"site": "x"}, glist=[{"idx": 1, "name": "TableA"}])

    def ok_dir(self):
        d = self.mk()
        self.assertEqual(d.init("--flow-kind", "live", "--game", "TableA").returncode, 0)
        d.write_rows(self.rows10())
        return d

    def test_notgreen_top_has_no_sentinel_and_supplement_block_has_paragraphs(self):
        d = self.notgreen_dir()
        for variant, head in (("full", head_full), ("simple", head_simple)):
            j, text = gen_with_input(d, variant)
            self.assertFalse(j["all_green"])
            self.assertEqual(j["present_level"], "notgreen")
            h = head(text)
            for k in TOP_KEYS:
                self.assertNotIn(SENT[k], h, (variant, k))
            sb = supp_block(text)
            self.assertIn("敘述者補充（未經機械驗證，以上方判定為準）", sb)
            self.assertIn(SENT["para"], sb)
            self.assertIn(SENT["para2"], sb)
            for k in HEAD_ONLY_KEYS:                                 # 標頭欄位／title／sub／chips／未知鍵：整頁任何位置都沒有
                self.assertNotIn(SENT[k], text, (variant, k))
            self.assertIn(SENT["alert"], sb)                         # alerts 不得靜默消失：搬進補充區塊
            self.assertNotIn(SENT["alert"], h)
            self.assertIn(SENT["dtitle"], text)                      # defects 照位置顯示、並標「未經機械驗證」
            self.assertIn("敘述者填寫，未經機械驗證", text)
            lead = re.search(r'<p class="lead">(.*?)</p>', h, re.S) if variant == "full" else re.search(r'<div class="concl notgreen">(.*?)</div>', h, re.S)
            self.assertTrue(lead.group(1).startswith("<b>不算全綠："))
            self.assertIn("乾淨通過 1/1（100%）（列狀態，不含格式／覆蓋判定）" if variant == "full" else "乾淨通過（列狀態，不含格式／覆蓋判定）", h)
        j, text = gen_with_input(d, "full")
        for k in BODY_KEYS + ("shot", "flow", "mc"):
            self.assertIn(SENT[k], text, k)                          # 其餘白名單欄位照原位置
            self.assertNotIn(SENT[k], head_full(text), k)
        self.assertIn(SENT["dnote"], text)                           # defects_note 在缺陷節（含「未經機械驗證」標示）

    def test_notgreen_header_values_come_from_run_meta_not_narrative(self):
        import json
        d = self.notgreen_dir()
        mp = os.path.join(d.rd, "run-meta.json")
        with open(mp, encoding="utf-8") as f:
            meta = json.load(f)
        meta.update({"account": "metaacct", "display_name": "MetaBrand", "lobby_url": "https://meta.example/x?gamePlatformId=7",
                     "viewport": [1908, 912]})
        with open(mp, "w", encoding="utf-8") as f:
            json.dump(meta, f)
        j, text = gen_with_input(d, "full")
        for k in HEAD_ONLY_KEYS:
            self.assertNotIn(SENT[k], text, k)
        for v in ("metaacct", "MetaBrand", "meta.example", "1908×912"):
            self.assertIn(v, head_full(text), v)                     # 標頭值來自 run-meta

    def test_notgreen_without_run_meta_fields_shows_defaults(self):
        d = self.notgreen_dir()
        j, text = gen_with_input(d, "full")
        h = head_full(text)
        for k in HEAD_ONLY_KEYS:
            self.assertNotIn(SENT[k], text, k)
        self.assertIn("產出 / Reviewer", h)
        self.assertRegex(h, r'Reviewer</div><div class="v">QA</div>')

    def test_fatal_drops_entire_narrative_everywhere(self):
        d = self.fatal_dir()
        for variant in ("full", "simple"):
            j, text = gen_with_input(d, variant)
            self.assertEqual(j["schema_rc"], 2)
            self.assertEqual(j["present_level"], "fatal")
            for k, v in SENT.items():
                self.assertNotIn(v, text, (variant, k))              # 含 defects／defects_note／evidence_shots／method.flow／manual_confirms
            self.assertIn("敘述輸入因資料致命未採用", text)
            self.assertNotIn("缺陷清單", text)
        for name, p, text in d.outputs():                            # detail／run-summary 不吃敘述，同樣乾淨
            for k, v in SENT.items():
                self.assertNotIn(v, text, (name, k))
        self.assertEqual(supp_block(text), "")

    def test_fatal_without_input_has_no_dropped_note(self):
        d = self.fatal_dir()
        for name, p, text in d.outputs():
            self.assertNotIn("敘述輸入因資料致命未採用", text, name)

    def test_ok_keeps_everything_and_generator_main_chip_leads(self):
        d = self.ok_dir()
        for variant in ("full", "simple"):
            j, text = gen_with_input(d, variant)
            self.assertTrue(j["all_green"])
            self.assertEqual(j["present_level"], "ok")
            for k in ("sub", "alert", "chip") if variant == "full" else ("alert",):
                self.assertIn(SENT[k], text, (variant, k))
            if variant == "simple":
                self.assertIn(SENT["title_simple"], text)
            self.assertEqual(supp_block(text), "")
        j, text = gen_with_input(d, "full")
        chips = re.findall(r'<span class="chip ([a-z]+)">([^<]*)</span>', head_full(text))
        self.assertEqual(chips[0], ("pass", "乾淨通過 1/1（100%）"))                 # 主 chip 由產生器產生、套主樣式
        self.assertEqual(chips[1][0], "clean")
        self.assertIn((("clean"), SENT["chip"]), chips[2:])                          # 敘述 chips 接在後面、不套主樣式
        self.assertEqual(sum(1 for c in chips if c[0] == "pass"), 1)
        self.assertIn(SENT["para"], re.search(r'<p class="lead">(.*?)</p>', text, re.S).group(1))     # ok：敘述 lead 照舊


class Hardening(Base):
    """變異存活補強：N3 各字樣、全品項標籤、notgreen 加註（逐處）、detail 樣式、分母白名單、致命 callout、JSON 欄位。"""

    def notgreen_b(self):
        r = spin_rows()
        r[0].update(name="SlotSub", flow_kind="spin", note="替補")
        d = self.mk()
        self.assertEqual(d.init("--flow-kind", "fishing", "--game", "FishGame").returncode, 0)
        d.write_rows(r)
        return d

    def test_n3_flags_each_pass_claim_term_and_fullwidth_forms(self):
        for claim in ("通過率很高", "全數通過", "全部通過", "100%", "１００％", "全數通過"):
            c = rc.narrative_conflicts({"x": claim}, False)
            self.assertEqual(len(c), 1, claim)
            self.assertEqual(c[0], rc.narrative_conflicts({"x": "全數通過"}, False)[0], claim)     # 警示文字固定，不回貼原句（不隨輸入變）
        self.assertEqual(rc.narrative_conflicts({"x": "通過率 100%", "y": "全數通過"}, False).__len__(), 1)     # 只出一條
        self.assertEqual(rc.narrative_conflicts({"x": "通過率 100%"}, True), [])                             # 全綠不管
        self.assertEqual(rc.narrative_conflicts({"x": "全綠"}, False).__len__(), 1)
        self.assertNotIn("前後文字", rc.narrative_conflicts({"x": "前後文字全綠後面文字"}, False)[0])          # 全綠警示也不回貼前後文

    def test_method_tag_blocked_but_not_fatal(self):
        full = pick(self.notgreen_b())["qa-full"][1]
        self.assertIn('<span class="tag">部分／未知</span>', full)           # 覆蓋擋（非致命）不得標「全品項」
        self.assertNotIn('<span class="tag">全品項</span>', full)

    def test_notgreen_note_on_each_pass_figure(self):
        res = pick(self.notgreen_b())
        note = "（列狀態，不含格式／覆蓋判定）"
        self.assertRegex(res["qa-simple"][1], r"乾淨通過" + note + r" <b[^>]*>1/1</b>")
        self.assertIn("乾淨通過款 · 共 1 款" + note, res["qa-full"][1])
        self.assertRegex(res["detail"][1], r"乾淨通過" + note + r" <b>1</b>")
        self.assertIn("乾淨通過（PASS）：1 款**" + note, res["art"][1])
        self.assertNotIn("← 驗收看這個", res["art"][1])

    def test_fatal_detail_header_and_ok_run_summary_keeps_hint(self):
        det = pick(self.mk(live_rows(3, seen=True), meta={"site": "x"}))["detail"][1]
        self.assertIn("<th>狀態（未驗證，不可採信）</th>", det)
        d = self.mk()
        self.assertEqual(d.init("--flow-kind", "live", "--game", "TableA").returncode, 0)
        d.write_rows(live_rows(10, seen=True))
        self.assertIn("← 驗收看這個", pick(d)["art"][1])

    def test_backoffice_winlose_total_class(self):
        def mkd(evidence):
            r = spin_rows()
            r[0].update(bo_winlose=5.0)
            if not evidence:
                del r[0]["bet_debited"], r[0]["bet_record_seen"]
            d = self.mk()
            self.assertEqual(d.init("--flow-kind", "spin", "--game", "GameA").returncode, 0)
            d.write_rows(r)
            return pick(d)
        ok, ng = mkd(True), mkd(False)
        cls = lambda res: re.search(r"後台輸贏合計 <b class=\"([^\"]*)\">", res["detail"][1]).group(1)
        self.assertEqual(cls(ok), "pos")
        self.assertEqual(cls(ng), "")
        self.assertIn('<b class="pos">+5.00</b>', ok["qa-simple"][1].replace("＋", "+")) if "+5.00" in ok["qa-simple"][1] else None
        self.assertNotRegex(ng["qa-simple"][1], r"後台輸贏合計 <b class=\"pos\">")

    def test_denominator_whitelist(self):
        res = pick(self.notgreen_b())
        for name in ("qa-simple", "qa-full"):
            text = res[name][1]
            self.assertIn("覆蓋不完整，無分母", text, name)
            self.assertNotRegex(text, r"通過類款數（含附條件）·\s*全庫", name)
        self.assertNotRegex(top_simple(res["qa-simple"][1]), r"通過類款數[^<]*<b[^>]*>1/1")
        # 12-unbound：預定清單 1 項，另有清單外的列也通過 → 不得顯示 2/1
        a = live_rows(10, seen=True, list_idx=1)
        extra = live_rows(1, seen=True, list_idx=7)[0]
        extra.update(idx=11, name="Other", code="O1", spin_time="2026-01-01 00:01:01", before_bal=900.0,
                     immediate_bal=890.0, after_bal=890.0)
        d = self.mk()
        self.assertEqual(d.init("--flow-kind", "live", "--game", "TableA").returncode, 0)
        d.write_rows(a + [extra])
        sim = pick(d)["qa-simple"][1]
        self.assertNotRegex(sim, r"<b[^>]*>2/1</b>")
        self.assertIn("2（覆蓋不完整，無分母）", sim)
        # missing 情境（清單 2 項、只跑 1 項、另有清單外通過款）：顯示分母、分子只算清單內
        d2 = self.mk(a + [dict(extra)], meta={"schema_version": 2, "flow_kind": "live"},
                     glist=[{"idx": 1, "name": "TableA"}, {"idx": 2, "name": "TableB"}])
        sim2 = pick(d2)["qa-simple"][1]
        self.assertRegex(sim2, r"通過類款數（含附條件）·全庫[^<]*<b[^>]*>1/2</b>")
        self.assertNotRegex(sim2, r"通過類款數[^<]*<b[^>]*>2/2</b>")
        # 正對照：覆蓋不擋時照舊顯示 N/M
        ok = self.mk()
        self.assertEqual(ok.init("--flow-kind", "live", "--game", "TableA").returncode, 0)
        ok.write_rows(live_rows(10, seen=True))
        self.assertRegex(pick(ok)["qa-simple"][1], r"通過類款數（含附條件）·全庫 <b[^>]*>1/1</b>")

    def test_ok_level_numerator_counts_only_listed_games(self):
        # 覆蓋不擋（ok）時，清單外的通過款也不得進分子（修 2/1、3/2）
        a = live_rows(10, seen=True, list_idx=1)
        extra = live_rows(1, seen=True, list_idx=7)[0]
        extra.update(idx=11, name="Other", code="O1", spin_time="2026-01-01 00:01:01", before_bal=900.0,
                     immediate_bal=890.0, after_bal=890.0)
        d = self.mk(a + [extra], meta={"schema_version": 2, "flow_kind": "live"}, glist=[{"idx": 1, "name": "TableA"}])
        res = pick(d)
        self.assertEqual(res["qa-simple"][0]["present_level"], "ok")
        sim = res["qa-simple"][1]
        self.assertRegex(sim, r"通過類款數（含附條件）·全庫 <b[^>]*>1/1</b>")
        self.assertNotRegex(sim, r"<b[^>]*>2/1</b>")
        self.assertRegex(res["qa-full"][1], r'<div class="num">1<small>/1</small></div>')

    def test_unbound_lead_and_run_summary_do_not_claim_library_denominator(self):
        a = live_rows(10, seen=True, list_idx=1)
        extra = live_rows(1, seen=True, list_idx=7)[0]
        extra.update(idx=11, name="Other", code="O1", spin_time="2026-01-01 00:01:01", before_bal=900.0,
                     immediate_bal=890.0, after_bal=890.0)
        d = self.mk()
        self.assertEqual(d.init("--flow-kind", "live", "--game", "TableA").returncode, 0)
        d.write_rows(a + [extra])
        res = pick(d)
        self.assertEqual(res["qa-full"][0]["present_level"], "notgreen")
        lead = re.search(r'<p class="lead">(.*?)</p>', res["qa-full"][1], re.S).group(1)
        self.assertNotIn("全庫", lead)
        self.assertIn("款乾淨通過</b>（", lead)
        self.assertIn("（列狀態，不含格式／覆蓋判定）", lead)
        self.assertIn("覆蓋不完整，不作可信分母", res["art"][1])
        # 正對照：覆蓋不擋時 run-summary 的總款數不加註
        ok = self.mk()
        self.assertEqual(ok.init("--flow-kind", "live", "--game", "TableA").returncode, 0)
        ok.write_rows(live_rows(10, seen=True))
        self.assertNotIn("不作可信分母", pick(ok)["art"][1])

    def test_n3_green_claims_deduped_across_strings(self):
        c = rc.narrative_conflicts({"a": "本次全綠", "b": "確認全綠", "c": {"d": "全綠"}}, False)
        self.assertEqual(len(c), 1)
        self.assertNotIn("原樣保留", c[0] + "".join(rc.narrative_conflicts({"x": "通過率 100%"}, False)))

    def test_fatal_callouts_are_neutral_and_json_fields(self):
        d = self.mk(live_rows(10, seen=True), meta={"site": "x"}, glist=[{"idx": 1, "name": "TableA"}])
        res = pick(d)
        full = res["qa-full"][1]
        self.assertNotIn('class="callout">', full)
        self.assertIn('class="callout neutral"', full)
        for name in ("qa-full", "qa-simple", "detail", "art"):
            j = res[name][0]
            self.assertEqual(j["present_level"], "fatal", name)
            self.assertNotRegex(j["coverage"], r"\d+/\d+", name)
        ok = self.mk()
        self.assertEqual(ok.init("--flow-kind", "live", "--game", "TableA").returncode, 0)
        ok.write_rows(live_rows(10, seen=True))
        okres = pick(ok)
        self.assertNotIn('class="callout neutral"', okres["qa-full"][1])
        for name in ("qa-full", "qa-simple", "detail", "art"):
            self.assertEqual(okres[name][0]["present_level"], "ok", name)
            self.assertEqual(okres[name][0]["coverage"], "1/1", name)


class FatalCoverageAndTables(Base):
    def fatal_with_list(self):
        return self.mk(live_rows(10, seen=True), meta={"site": "x"}, glist=[{"idx": 1, "name": "TableA"}])

    def test_fatal_never_shows_full_ratio_in_any_output(self):
        res = pick(self.fatal_with_list())
        for name in ("qa-full", "qa-simple", "detail", "art"):
            text = res[name][1]
            self.assertIn("覆蓋不可驗證（資料致命）", text, name)
        self.assertNotRegex(top_full(res["qa-full"][1]), r'<div class="num">1/1</div><div class="lab">覆蓋率')
        self.assertRegex(top_simple(res["qa-simple"][1]), r"覆蓋率（跑過款/清單款） <b[^>]*>覆蓋不可驗證（資料致命）</b>")
        self.assertNotIn("覆蓋率：1/1", res["art"][1])

    def test_fatal_run_summary_has_no_pass_stats(self):
        md = pick(self.fatal_with_list())["art"][1]
        head = md[md.index("## 裁決摘要"):md.index("## 逐款明細表")]
        self.assertNotRegex(head, r"PASS\s+\d+")
        self.assertNotIn("乾淨通過", head)
        self.assertNotIn("各狀態", head)
        self.assertIn("狀態（未驗證，不可採信）", md)
        self.assertEqual(md.count("PASS（未驗證）"), 10)
        self.assertNotRegex(md, r"\| PASS \|")

    def test_fatal_full_detail_table_degraded(self):
        full = pick(self.fatal_with_list())["qa-full"][1]
        self.assertIn("<th>狀態（未驗證，不可採信）</th>", full)
        self.assertEqual(len(re.findall(r'class="st skip">PASS（未驗證）</span>', full)), 10)
        self.assertNotIn('class="st pass">PASS</span>', full)

    def test_method_tag_not_full_when_coverage_blocked(self):
        res = pick(self.fatal_with_list())["qa-full"][1]
        self.assertIn('<span class="tag">部分／未知</span>', res)
        d = self.mk()
        self.assertEqual(d.init("--flow-kind", "live", "--game", "TableA").returncode, 0)
        d.write_rows(live_rows(10, seen=True))
        self.assertIn('<span class="tag">全品項</span>', pick(d)["qa-full"][1])

    def test_net_delta_not_green_unless_ok(self):
        def rows(evidence):
            r = spin_rows()
            r[0].update(win=20.0, delta=10.0, after_bal=1010.0)
            if not evidence:
                del r[0]["bet_debited"], r[0]["bet_record_seen"]
            return r
        for evidence, want_pos in ((True, True), (False, False)):
            d = self.mk()
            self.assertEqual(d.init("--flow-kind", "spin", "--game", "GameA").returncode, 0)
            d.write_rows(rows(evidence))
            res = pick(d)
            m = re.search(r"淨輸贏 delta <b class=\"([^\"]*)\">", res["qa-simple"][1])
            self.assertEqual(m.group(1) == "pos", want_pos, (evidence, m.group(0)))
            m = re.search(r"後台輸贏合計 <b class=\"([^\"]*)\">", res["detail"][1])
            self.assertIsNotNone(m)


class DisplayLabels(unittest.TestCase):
    """_coverage_display：每種擋綠的覆蓋／資料原因都不得顯示裸 N/N。"""

    def cc(self, rows, glist, meta):
        return rc.coverage_check(rows, glist, meta)

    def rows1(self):
        return [{"idx": 1, "list_idx": 1, "name": "A", "status": "PASS"}]

    def test_labels(self):
        base = {"schema_version": 2}
        un = self.cc(self.rows1() + [{"idx": 2, "list_idx": 9, "name": "B", "status": "PASS"}],
                     [{"idx": 1, "name": "A", "source": "init_run_meta"}], dict(base))
        self.assertIn("有列未歸入預定項目", un["display_text"])
        shape = self.cc(self.rows1(), [{"idx": 1, "name": "A", "source": "init_run_mata"}], dict(base))
        self.assertIn("預定清單形狀錯", shape["display_text"])
        self.assertNotRegex(shape["display_text"], r"\d+/\d+")
        bad = self.cc(self.rows1() + [{"idx": "x", "list_idx": 1, "name": "A", "status": "PASS"}],
                      [{"idx": 1, "name": "A"}], dict(base))
        self.assertIn("覆蓋不可信（有列 idx 非整數）", bad["display_text"])
        sub = self.cc(self.rows1(), [{"idx": 1, "name": "A"}], dict(base, planned_list_idx=[1, 5]))
        self.assertIn("指定範圍含清單外項目", sub["display_text"])
        for meta in (dict(base, planned_list_idx="x"), dict(base, partial_confirmed=5)):
            c = self.cc(self.rows1(), [{"idx": 1, "name": "A"}], meta)
            self.assertIn("範圍／確認欄位形狀錯", c["display_text"])
            self.assertNotRegex(c["display_text"], r"\d+/\d+")
        ok = self.cc(self.rows1(), [{"idx": 1, "name": "A"}], dict(base))
        self.assertEqual(ok["display_text"], ok["text"])                     # 正對照：沒問題維持原文字

    def test_fatal_mask_only_for_ratio_text(self):
        c = self.cc(self.rows1(), [{"idx": 1, "name": "A"}], {"schema_version": 2})
        self.assertEqual(rc.coverage_text(c, "fatal"), "覆蓋不可驗證（資料致命）")
        self.assertEqual(rc.coverage_text(c, "ok"), "1/1")
        nolist = self.cc(self.rows1(), None, {"schema_version": 2})
        self.assertEqual(rc.coverage_text(nolist, "fatal"), nolist["display_text"])     # 「未知（無清單）」本來就不是完整覆蓋

    def test_not_green_reason_prefers_fatal_message(self):
        cov = self.cc(self.rows1(), [{"idx": 1, "name": "A", "source": "init_run_meta"}], {"schema_version": 2})
        r = rc.not_green_reason({"fatal": "缺 run-meta.json：測試用致命訊息", "error_count": 3}, cov)
        self.assertIn("測試用致命訊息", r)
        self.assertIn("格式驗證 3 項錯誤", rc.not_green_reason({"fatal": None, "error_count": 3}, {"reasons": []}))
        self.assertTrue(rc.not_green_reason({}, {"reasons": ["覆蓋原因甲"]}).startswith("覆蓋原因甲"))


if __name__ == "__main__":
    unittest.main()
