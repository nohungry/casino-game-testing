# -*- coding: utf-8 -*-
"""防復發：文件不得再出現已退役的判準／流程字樣（PR-D1）。

背景：PASS 判準、注額規則、brands yaml 性質等曾在多份文件各寫一份，彼此矛盾。裁示後只在 CLAUDE.md
定義一次；這個測試掃 repo 內的 markdown、SKILL、agent 檔與 brands/_*.yaml，舊寫法一出現就紅。

每條規則都附「正對照」：一段取自改前文件的真實舊句，pattern 必須命中它（否則 pattern 是壞的、
測試會恆綠，等於沒守）。歷史紀錄檔 docs/acceptance-fixtures.md 不掃（它本來就記載當年的實測值與說法）。
"""
import os
import re
import tempfile
import unittest

ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), ".."))
EXCLUDE = {os.path.join("docs", "acceptance-fixtures.md")}
SKIP_DIRS = {".git", "reports", "node_modules", ".venv", "__pycache__", "tests"}

# (名稱, pattern, 取自改前文件的舊句)
RETIRED = [
    ("delta0_forbidden", r"delta\s*==\s*0[^\n]{0,40}(不准|不得|一律不)",
     "🔴 **驗餘額才能 PASS**：`delta==0`/讀不到/不確定一律不准 PASS。"),
    ("delta0_forbidden_runner", r"delta\s*==\s*0[^\n]{0,40}(不准|不得|一律不)",
     "`delta == 0` → status=`SPIN_NO_DELTA`（**絕對不准標 PASS**）。"),
    ("no_delta_no_pass", r"(無|沒有)\s*(balance\s*)?delta\s*不准|no PASS without|absolutely no PASS",
     "balance:  # PASS 的唯一可靠依據；無 delta 不准 PASS"),
    ("no_delta_no_pass_en", r"(無|沒有)\s*(balance\s*)?delta\s*不准|no PASS without|absolutely no PASS",
     "absolutely no PASS without confirmed balance delta。"),
    ("graph_delta_branch", r"delta\s*≠\s*0[^\n]{0,20}PASS|\"delta==0\"\s*-->",
     'GV -- "delta==0" --> GN["SPIN_NO_DELTA"]'),
    ("nonzero_delta_is_pass", r"delta\s*(!=|≠)\s*0[^\n]{0,40}PASS",
     "- `delta != 0`（通常 ≈ `-bet.default`）→ status=`PASS`。"),
    ("rebet_for_clean_delta", r"重下一注|已重注",
     "這不是可驗的 delta。**重下一注取乾淨 delta**（大多會輸=−bet）"),
    ("bet_over_20_ask", r"投注額\s*>\s*20|>20\s*就停下",
     "🔴 **投注額 > 20 一律先請示使用者**：預設用低籌碼（如 3）跑。"),
    ("bet_default_as_amount", r"用\s*`bet\.default`",
     "（注額用 `bet.default`，並遵守下方「投注額上限」鐵則）"),
    ("dangling_bet_limit_ref", r"投注額上限",
     "並遵守下方「投注額上限」鐵則"),
    ("old_project_example_values", r"取自舊專案|舊專案已驗證",
     "# 範例值取自舊專案已驗證的某品牌參數（初跑曾 65/247 款假 PASS"),
    ("calibrator_no_switch", r"不換品牌",
     "不跨站不登入不換品牌；不直接寫檔"),
    ("step_implemented_headings", r"Step\s*[0-9]+(-[0-9]+)?，已實作|；Step\s*[0-9]+\s*敲定",
     "## Mode: `run`（Step 4-5，已實作）"),
    ("debit_only_pass", r"`bet_debited(`\s*為|\s*==)\s*(true|真)[^\n]{0,6}(∧|且)",
     "PASS ⇔ `bet_debited == true` ∧ AFTER 讀值穩定（讀兩次一致）"),
    ("no_debit_is_not_placed", r"沒觀測到扣款[^\n]{0,40}BET_NOT_PLACED",
     "**沒觀測到扣款**（含讀不到餘額、不確定）一律不准 PASS：標 `BET_NOT_PLACED`"),
    ("win_unread_is_anomaly", r"`win`\s*讀不到而無法驗公式",
     "已觀測到扣款，但公式對不上，或 `win` 讀不到而無法驗公式 → 不標乾淨 `PASS`"),
    ("no_env_claim", r"無\s*`\.env`",
     "repo 無 `sites/`、無 `.env`；每次跑由使用者開瀏覽器準備好狀態"),
    # 瀏覽器改由 AI 開啟（開場只開空白頁）；使用者只負責導航站點、登入、開後台分頁。
    # 注意：「後台分頁由使用者開」仍是合法語意，pattern 不得誤殺（不再由…、…開瀏覽器分頁、已手動開好後台）。
    ("user_opens_browser_self", r"(使用者|你)自己開瀏覽器",
     "- **站點與帳號**：使用者自己開瀏覽器、登入、建議停在該品牌遊戲大廳（另開好後台投注報表分頁）"),
    ("user_opens_browser_by", r"(?<!不再)由使用者開瀏覽器(?!分頁)",
     "每次跑由使用者開瀏覽器準備好狀態"),
    # 下兩條 pattern 相同，因為舊句分屬 README 與 architecture-plan 兩種節點寫法，各要一句正對照
    ("user_label_opens_browser", r"(你|使用者準備)[：:]\s*開瀏覽器",
     'U["👤 你：開瀏覽器 · 登入 · 視窗滿版 · 停在品牌大廳<br/>(+後台投注報表分頁)"]'),
    ("user_label_opens_browser_prep", r"(你|使用者準備)[：:]\s*開瀏覽器",
     'PREP["👤 使用者準備：開瀏覽器 · 登入 · 視窗滿版 · 停在品牌大廳 (+後台投注報表分頁)"]'),
    ("user_prepared_current_page", r"(使用者已開好的|你開好的)當前頁",
     "站點隱含於使用者已開好的當前頁面。"),
    ("user_prepared_current_page_you", r"(使用者已開好的|你開好的)當前頁",
     "Skill 只從你開好的當前頁接手。"),
    ("user_manually_prepares_page", r"你手動準備頁面",
     "整條測試流水線：**你手動準備頁面 → calibrate（首次）→ run"),
    ("user_drags_to_maximize", r"把 Chromium 視窗\*{0,2}拉到滿版",
     "3. **你自己**：把 Chromium 視窗**拉到滿版**（座標靠滿版維持一致"),
    ("remind_user_maximize", r"跑前先提醒使用者維持滿版",
     "跑前先提醒使用者維持滿版、過程中不要改視窗大小"),
    ("remind_user_maximize_calibrator", r"編排層會提醒使用者滿版",
     "（校準前編排層會提醒使用者滿版）"),
    ("runner_user_opened_browser", r"使用者已開好、已登入",
     "在**使用者已開好、已登入、已停在大廳**的瀏覽器分頁上"),
    # 拿掉驗證器的 legacy（舊格式）profile：只有 schema_version=2 一種格式，缺版本即致命。下列舊說法不得復活。
    ("legacy_profile_phrase", r"以舊版規則檢查|legacy\s*(profile|不擋全綠|只提示|只當提醒|不評估)|--profile\s+auto|缺欄＝舊版規則",
     "**缺欄或 `schema_version=1` → legacy**（同樣檢查只當提醒，輸出明示「以舊版規則檢查」，不影響全綠判定）。"),
    ("legacy_profile_phrase_cli", r"以舊版規則檢查|legacy\s*(profile|不擋全綠|只提示|只當提醒|不評估)|--profile\s+auto|缺欄＝舊版規則",
     "`uv run scripts/validate_games_jsonl.py <report_dir> [--profile auto|new|legacy] [--json]`；rc：0 無錯（或 legacy）"),
    ("profile_leftover", r"在\s*new profile|不分 profile|new profile\s*(下|一律)",
     "通過類列（`PASS`…）在 new profile 一律必帶 `bet_debited`、`bet_record_seen`"),
    ("profile_leftover_doc", r"在\s*new profile|不分 profile|new profile\s*(下|一律)",
     "`bad_idx_rows`（games 有 `idx` 非整數的列；不分 profile、含不可列舉都加）"),
    ("old_data_not_blocking_green", r"舊資料[^\n]{0,12}不擋全綠|run-meta 沒有版本＝驗證器當舊資料|驗證器把 run 當舊資料",
     "沒有這一步，驗證器把 run 當舊資料、新規則永遠不會觸發。"),
    # 上層代理的設定由測試人員設定，AI 只查看、不改：舊的授權說法不得復活
    ("agent_switch_left_on", r"打開以後就留著",
     "替測試帳號或它的上層代理開這間遊戲商的，打開以後就留著，不用改回。"),
    ("agent_in_ai_scope", r"與它們的上層代理",
     "對象只限測試帳號與它們的上層代理、這次遊戲商的入口、這次自己下的注單"),
]


# 本次「AI 開瀏覽器」新增的規則名（負對照測試用）
NEW_BROWSER_RULES = {
    "user_opens_browser_self", "user_opens_browser_by", "user_label_opens_browser",
    "user_label_opens_browser_prep", "user_prepared_current_page", "user_prepared_current_page_you",
    "user_manually_prepares_page", "user_drags_to_maximize", "remind_user_maximize",
    "remind_user_maximize_calibrator", "runner_user_opened_browser",
}


def _scan_files(root=ROOT):
    """只掃明列的根（不 walk 整個工作目錄：被 gitignore 的本機 md、瀏覽器工具快照不該讓測試隨環境變紅）。"""
    out = []
    for fn in ("CLAUDE.md", "README.md"):
        if os.path.isfile(os.path.join(root, fn)):
            out.append(fn)
    for sub in ("docs", ".claude/agents", ".claude/skills"):
        for dp, dns, fns in os.walk(os.path.join(root, *sub.split("/"))):
            dns[:] = [d for d in dns if d not in SKIP_DIRS]
            for fn in fns:
                if fn.endswith(".md"):
                    out.append(os.path.relpath(os.path.join(dp, fn), root))
    bdir = os.path.join(root, "brands")
    if os.path.isdir(bdir):
        for fn in os.listdir(bdir):
            if fn.startswith("_") and fn.endswith(".yaml"):
                out.append(os.path.join("brands", fn))
    return sorted(f for f in set(out) if f not in EXCLUDE)


def scan_root(root=ROOT):
    """實際掃描路徑：回傳命中清單 ["相對路徑:行號 [規則名] 片段"]。正式測試與正對照共用這一支。"""
    hits = []
    for rel in _scan_files(root):
        with open(os.path.join(root, rel), encoding="utf-8") as f:
            text = f.read()
        for name, pat, _old in RETIRED:
            for m in re.finditer(pat, text):
                line = text.count("\n", 0, m.start()) + 1
                hits.append(f"{rel}:{line} [{name}] {m.group(0)[:50]}")
    return hits


class RetiredPhrases(unittest.TestCase):
    def test_scan_covers_expected_files(self):
        files = _scan_files()
        for must in ("CLAUDE.md", "README.md", os.path.join("docs", "architecture-plan.md"),
                     os.path.join(".claude", "agents", "game-batch-runner.md"),
                     os.path.join(".claude", "skills", "test-game-brand", "SKILL.md"),
                     os.path.join("brands", "_schema.yaml")):
            self.assertIn(must, files, f"掃描清單漏了 {must}")
        self.assertNotIn(os.path.join("docs", "acceptance-fixtures.md"), files)

    def test_positive_control_each_pattern_matches_its_old_sentence(self):
        # 正對照：pattern 必須命中改前的真實舊句，否則這條規則是壞的（恆綠）
        for name, pat, old in RETIRED:
            self.assertRegex(old, pat, f"規則 {name} 命中不了它自己的舊句：pattern 壞了")

    def test_new_browser_wording_not_hit_by_browser_rules(self):
        # 負對照：新寫法與仍合法的語意（後台分頁由使用者開）不得被本次新增的規則命中
        new_sentences = [
            "**瀏覽器由 AI 開啟**（`browser_tabs list` 帶起空白頁），使用者在該視窗導航到站點、登入。",
            "🤖 AI 開空白瀏覽器 → 👤 你：導航站點 · 登入 · 停在品牌大廳",
            "👤 使用者準備：導航站點 · 登入 · 停在品牌大廳",
            "每次跑由 AI 開空白瀏覽器、使用者導航/登入準備好狀態",
            "不再由使用者開瀏覽器，改由 AI 開啟空白頁。",
            "後台分頁仍由使用者開瀏覽器分頁並篩好條件。",
            "後台頁面由使用者手動開好、已篩好條件；使用者已登入、已停在大廳。",
            "請把視窗拉到滿版後再繼續。",
            "請使用者把視窗弄成滿版，AI 不代勞。",
            "Skill 只從你導航好的當前頁接手。視窗大小由 MCP config 決定。",
        ]
        evaluated = 0
        for name, pat, _old in RETIRED:
            if name not in NEW_BROWSER_RULES:
                continue
            evaluated += 1
            for sent in new_sentences:
                self.assertNotRegex(sent, pat, f"規則 {name} 誤殺新寫法：{sent}")
        # 防空轉：被評估的規則數必須等於預期（改名／漏掛會讓上面迴圈變空而恆綠）
        self.assertEqual(evaluated, len(NEW_BROWSER_RULES))
        self.assertGreaterEqual(evaluated, 11)

    def test_planted_old_text_turns_red(self):
        # 必紅：把每條舊句植入暫存根目錄的文件，走實際掃描路徑（_scan_files＋scan_root）必須抓到那一條規則
        with tempfile.TemporaryDirectory() as tmp:
            os.makedirs(os.path.join(tmp, "docs"))
            for i, (name, pat, old) in enumerate(RETIRED):
                with open(os.path.join(tmp, "docs", f"plant{i}.md"), "w", encoding="utf-8") as f:
                    f.write("前文\n" + old + "\n後文\n")
            hits = scan_root(tmp)
            for i, (name, pat, old) in enumerate(RETIRED):
                self.assertTrue(any(h.startswith(os.path.join("docs", f"plant{i}.md") + ":2 [" + name + "]") for h in hits),
                                f"植入的舊句沒被掃描路徑抓到：{name}")
            # 必綠對照：被排除的歷史檔、非 md 檔、tests 目錄即使含舊句也不報
            with tempfile.TemporaryDirectory() as clean:
                os.makedirs(os.path.join(clean, "docs"))
                with open(os.path.join(clean, "docs", "acceptance-fixtures.md"), "w", encoding="utf-8") as f:
                    f.write(RETIRED[0][2])
                with open(os.path.join(clean, "docs", "note.txt"), "w", encoding="utf-8") as f:
                    f.write(RETIRED[0][2])
                os.makedirs(os.path.join(clean, "tests"))
                with open(os.path.join(clean, "tests", "plant.md"), "w", encoding="utf-8") as f:
                    f.write(RETIRED[0][2])
                with open(os.path.join(clean, "docs", "ok.md"), "w", encoding="utf-8") as f:
                    f.write("PASS ⇔ 下注成立 ∧ 公式成立；win==bet 保本是乾淨 PASS。\n")
                self.assertEqual(scan_root(clean), [])

    def test_no_retired_phrase_in_docs(self):
        hits = scan_root(ROOT)
        self.assertEqual(hits, [], "文件出現已退役字樣（判準只在 CLAUDE.md 定義，改成引用）：\n" + "\n".join(hits))


# 產生器 .py 內「印進報告的預設文案」不得再寫舊判準。只掃「驗 delta」「delta≠0」這兩種舊說法；
# 不掃單獨的 delta（表頭／欄位名是資料，合法）。
PY_FILES = (".claude/skills/qa-report/gen_qa_report.py", ".claude/skills/qa-report/gen_detail_only.py",
            ".claude/skills/test-game-brand/gen_run_artifacts.py")
PY_RETIRED = r"驗\s*delta|delta\s*(!=|≠)\s*0"


class RetiredPhrasesInGenerators(unittest.TestCase):
    def test_positive_control(self):
        self.assertRegex("開遊戲→截圖→驗 delta 流程腳本化", PY_RETIRED)
        self.assertRegex("delta≠0 才算通過", PY_RETIRED)
        self.assertNotRegex('<th class="n">delta</th>', PY_RETIRED)

    def test_generators_clean(self):
        for rel in PY_FILES:
            with open(os.path.join(ROOT, rel), encoding="utf-8") as f:
                m = re.search(PY_RETIRED, f.read())
            self.assertIsNone(m, f"{rel} 的報告文案仍有舊判準字樣：{m and m.group(0)}")


if __name__ == "__main__":
    unittest.main()
