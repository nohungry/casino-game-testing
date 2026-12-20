# -*- coding: utf-8 -*-
"""scripts/known_defects_check.py 測試：14 條規則各有必紅與必綠合成樣本，並驗證 evaluated 三態與退出碼。

樣本在 tests/fixtures/defects/，全為合成碼，不含任何站台／供應商細節。
原則：
- 必紅樣本＝通過基底（all_green.js）加一行缺陷，判決只該落在目標規則（防「紅燈是別條造成的」）。
- 必綠樣本＝基底本身（14 條全 PASS 且全被評估到），另有「近似但合法」樣本防過嚴。
- NOT_EVALUATED 要有正反對照：沒有構造→未評估；有構造→評估（PASS 或 FAIL）。
- 必須出現類規則（D1、D3–D9、D11 前半）缺字仍是 FAIL，不得因「沒有前提」變成未評估。
"""
import os
import subprocess
import sys
import unittest

ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), ".."))
SCRIPT = os.path.join(ROOT, "scripts", "known_defects_check.py")
FIX = os.path.join(ROOT, "tests", "fixtures", "defects")
sys.path.insert(0, os.path.join(ROOT, "scripts"))
import known_defects_check as K  # noqa: E402


def _read(path):
    with open(path, encoding="utf-8") as f:
        return f.read()


def fx(name):
    return os.path.join(FIX, name)


def verdicts(name, profile="run"):
    return {cid.split("-")[0]: v for cid, v, _d, _t in K.check(fx(name), profile)}


def only_fail(name, rule, profile="run"):
    v = verdicts(name, profile)
    fails = sorted(k for k, x in v.items() if x == "FAIL")
    return fails == [rule]


class RedSamples(unittest.TestCase):
    """每條規則的必紅樣本：只有目標規則 FAIL（且因為是 FAIL，必然已被評估）。"""

    CASES = [
        ("D01_red.js", "D1"), ("D02_red.js", "D2"), ("D03_red.js", "D3"), ("D04_red.js", "D4"),
        ("D05_red.js", "D5"), ("D06_red.js", "D6"), ("D07_red.js", "D7"), ("D08_red.js", "D8"),
        ("D09_red.js", "D9"),
        ("D10_red_never_guarded.js", "D10"), ("D10_red_loop_rebind.js", "D10"),
        ("D11_red_snake.js", "D11"), ("D11_red_camel_auth.js", "D11"), ("D11_red_suffix.js", "D11"),
        ("D11_red_no_tolerance.js", "D11"),
        ("D12_red_games_loop.js", "D12"), ("D12_red_pages_header.js", "D12"),
        ("D13_red_R1_ident_from_indexOf.js", "D13"), ("D13_red_R2_split_path.js", "D13"),
        ("D13_red_R3_fused_name.js", "D13"), ("D13_red_R4_name_hash_ord.js", "D13"),
        ("D13_red_R5_roundtrip.js", "D13"),
        ("D14_red.js", "D14"),
    ]

    def test_each_red_sample_fails_only_its_rule(self):
        for name, rule in self.CASES:
            with self.subTest(sample=name):
                self.assertTrue(only_fail(name, rule), f"{name}: {verdicts(name)}")

    def test_every_rule_has_a_red_sample(self):
        covered = {r for _n, r in self.CASES}
        self.assertEqual(covered, {c[0].split("-")[0] for c in K.CHECKS})

    def test_readonly_probe_sees_its_own_rules(self):
        for name, rule in [("D02_red.js", "D2"), ("D10_red_never_guarded.js", "D10"),
                           ("D12_red_games_loop.js", "D12"), ("D13_red_R2_split_path.js", "D13"),
                           ("D14_red.js", "D14"), ("D04_red.js", "D4")]:
            with self.subTest(sample=name):
                self.assertTrue(only_fail(name, rule, "readonly_probe"))

    def test_readonly_probe_does_not_check_betting_rules(self):
        v = verdicts("D01_red.js", "readonly_probe")
        self.assertNotIn("D1", v)          # 不在定義域內，不得假裝評估過
        self.assertEqual(len(v), 6)


class GreenSamples(unittest.TestCase):
    def test_base_is_all_pass_and_all_evaluated(self):
        for profile, n in (("run", 14), ("readonly_probe", 6)):
            v = verdicts("all_green.js", profile)
            self.assertEqual(len(v), n)
            self.assertEqual(set(v.values()), {"PASS"}, v)

    def test_near_miss_shapes_are_not_blocked(self):
        v = verdicts("near_miss_green.js")
        self.assertEqual(set(v.values()), {"PASS"}, v)

    def test_comment_and_string_mentions_do_not_trigger_ban_rules(self):
        src = _read(fx("all_green.js")) + "\n// x !== null\nconst s = 'y !== null';\n"
        v = {c.split("-")[0]: x for c, x, _d, _t in K.check_source(src)}
        self.assertEqual(v["D2"], "PASS")


class Evaluated(unittest.TestCase):
    def test_ban_only_rules_not_evaluated_without_their_construct(self):
        v = verdicts("ne_minimal.js")
        for r in ("D2", "D10", "D12", "D13", "D14"):
            self.assertEqual(v[r], "NOT_EVALUATED", r)

    def test_must_appear_rules_still_fail_when_marker_missing(self):
        v = verdicts("ne_minimal.js")
        for r in ("D1", "D3", "D4", "D5", "D6", "D7", "D8", "D9", "D11"):
            self.assertEqual(v[r], "FAIL", r)

    def test_positive_controls_flip_not_evaluated_to_evaluated(self):
        # 同一個最小腳本，加上各規則的構造後，必須從 NOT_EVALUATED 變成被評估（PASS 或 FAIL）
        base = "const x = 1;\n"
        cases = {
            "D2": base + "if (x != null) { }\n",
            "D10": base + "let st = probe();\nif (st && st.a) { }\n",
            "D12": base + "for (const g of [1]) { g; }\n",
            "D13": base + "const nodeKey = el.getAttribute('k');\n",
            "D14": base + "const f = () => 1;\nf();\n",
        }
        for rule, src in cases.items():
            with self.subTest(rule=rule):
                v = {c.split("-")[0]: x for c, x, _d, _t in K.check_source(src)}
                self.assertNotEqual(v[rule], "NOT_EVALUATED", v)
                v0 = {c.split("-")[0]: x for c, x, _d, _t in K.check_source(base)}
                self.assertEqual(v0[rule], "NOT_EVALUATED")

    def test_multi_bound_const_function_is_not_counted_as_evaluated(self):
        src = "const a = () => 1;\nconst b = () => { const a = () => 2; return a(); };\n"
        hits, skipped, ev = K.d14_hits(src)
        self.assertEqual(ev, 1)       # 只有 b；a 綁定兩次（檔案層順序無意義）被跳過並列名
        self.assertEqual(skipped, ["a"])

    def test_array_typed_watch_var_is_not_evaluated(self):
        _h, skipped, ev = K.d10_hits("const row = items.filter(x => x);\nrow = row.map(y => y);\nrow.length;\n")
        self.assertEqual(ev, 0)
        self.assertTrue(skipped)

    def test_no_executable_code_means_everything_not_evaluated(self):
        v = verdicts("ne_comment_only.js")
        self.assertEqual(set(v.values()), {"NOT_EVALUATED"})
        self.assertEqual(len(v), 14)


class ExitCodes(unittest.TestCase):
    def run_cli(self, *args):
        return subprocess.run([sys.executable, SCRIPT, *args], capture_output=True, text=True)

    def test_green_exits_0_and_prints_three_states(self):
        r = self.run_cli(fx("all_green.js"))
        self.assertEqual(r.returncode, 0, r.stdout)
        self.assertIn("NOT_EVALUATED 0", r.stdout)

    def test_fail_exits_1(self):
        r = self.run_cli(fx("D13_red_R4_name_hash_ord.js"))
        self.assertEqual(r.returncode, 1, r.stdout)
        self.assertIn("[FAIL]", r.stdout)

    def test_all_not_evaluated_exits_3(self):
        r = self.run_cli(fx("ne_comment_only.js"))
        self.assertEqual(r.returncode, 3, r.stdout)
        self.assertIn("NOT_EVALUATED", r.stdout)

    def test_partial_not_evaluated_with_pass_exits_0_but_says_so(self):
        # readonly_probe：加上讀取管線自檢字樣＋一個 null 比較，其餘四條沒構造 → PASS＋NOT_EVALUATED 並存
        import tempfile
        with tempfile.TemporaryDirectory() as d:
            p = os.path.join(d, "probe.js")
            with open(p, "w", encoding="utf-8") as f:
                f.write("const probe_str = 'ok';\nif (a != null) { }\n")
            r = self.run_cli("--profile", "readonly_probe", p)
        self.assertEqual(r.returncode, 0, r.stdout)
        self.assertIn("未評估到", r.stdout)

    def test_exit_code_function_logic(self):
        P, F, N = "PASS", "FAIL", "NOT_EVALUATED"
        row = lambda v: ("D0", v, "", "")
        self.assertEqual(K.exit_code({"a": [row(P), row(N)]}), 0)
        self.assertEqual(K.exit_code({"a": [row(N), row(N)]}), 3)
        self.assertEqual(K.exit_code({"a": [row(F), row(N)]}), 1)
        # 多檔：一個全未評估、另一個全 PASS → 仍是 3（不得被別的檔案蓋掉）
        self.assertEqual(K.exit_code({"a": [row(N)], "b": [row(P)]}), 3)
        # 有 FAIL 優先於 3
        self.assertEqual(K.exit_code({"a": [row(N)], "b": [row(F)]}), 1)

    def test_parameter_errors_exit_2(self):
        self.assertEqual(self.run_cli("--profile", "nope", fx("all_green.js")).returncode, 2)
        self.assertEqual(self.run_cli("--profile").returncode, 2)
        self.assertEqual(self.run_cli().returncode, 2)
        self.assertEqual(self.run_cli("/nonexistent/file.js").returncode, 2)

    def test_legacy_profile_removed(self):
        self.assertEqual(self.run_cli("--profile", "legacy_run", fx("all_green.js")).returncode, 2)


class Housekeeping(unittest.TestCase):
    def test_rule_count_matches_docs_and_profiles(self):
        self.assertEqual(len(K.CHECKS), 14)
        doc = K.__doc__
        self.assertIn("規則共 14 條", doc)
        self.assertIn(f"只跑不依賴下注路徑的 {len(K.PROFILES['readonly_probe'])} 條", doc)
        self.assertEqual(sorted(K.PROFILES), ["readonly_probe", "run"])
        ids = {c[0] for c in K.CHECKS}
        self.assertTrue(set(K.PROFILES["readonly_probe"]) <= ids)

    def test_no_legacy_waiver_machinery(self):
        for name in ("LEGACY_WAIVERS", "MONEY_CRITICAL"):
            self.assertFalse(hasattr(K, name), name)

    def test_script_and_fixtures_carry_no_run_history(self):
        import re
        texts = [_read(SCRIPT)]
        for f in os.listdir(FIX):
            texts.append(_read(os.path.join(FIX, f)))
        blob = "\n".join(texts)
        # 去識別化：不得殘留單一 run／供應商的歷史標記（批次代號、X-nnn 裁示編號、四位數款號、reports 路徑）
        for pat in (r"X-\d{2,3}", r"\bidx\s*\d{3,4}\b", r"reports/"):
            self.assertIsNone(re.search(pat, blob), pat)


if __name__ == "__main__":
    unittest.main()
