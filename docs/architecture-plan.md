# casino-game-testing — Skill + Subagent 自動化第三方電子遊戲平台批次測試

## Context

先前已在舊專案（外部、不入本 repo）完成某品牌全 247 款測試（覆蓋率 99.6%）。流程已驗證可行，但測試邏輯散在臨時對話與 ad-hoc 操作中，**新品牌要重新一輪手做**。

本專案目標：把流程抽象成可重用的 Skill + Subagent，但**保持「品牌無預設、站點無預設」**：
- **brand 參數**（SPIN 座標等）：由 AI 在 calibrate 模式產生，寫到本機 `brands/<brand>.yaml`（gitignored）
- **站點與帳號**：瀏覽器由 AI 開啟（只開空白頁、不導航站點）；使用者在該視窗導航到站點、登入、建議停在該品牌遊戲大廳（並自行開好後台投注報表分頁），Skill 從當前頁面接手（`/test-checklist` 另有規定，見 CLAUDE.md）
- **Skill 不跨站不登入**：品牌內選款/進入/退出遊戲、同站內品牌切換由 AI 操作（切換前宣告）；只做「批次驅動 + 餘額驗證 + 報告產出」

QA 整組（Win/Mac/Linux/WSL）共用同一份 repo；跨平台 MCP 自啟 Chromium，不依賴 9225 port 轉發。

關鍵歷史教訓：先前 65 款翻車是因 agent click SPIN 後沒驗證餘額變化就回報 PASS。新架構必須在 subagent 內強制驗證下注成立與結算（判準本文見 `CLAUDE.md`）。

## 核心設計原則

| 原則 | 表現 |
|------|------|
| 品牌無預設 | repo 不存任何 brand yaml 種子；calibrate 才產生；產出在 `brands/`（gitignored） |
| 站點無預設 | repo 無 `sites/`、不 commit 任何站點設定（本機 `.env` 不 commit）；每次跑由 AI 開空白瀏覽器、使用者導航/登入準備好狀態 |
| Skill 不跨站不登入 | 使用者建議停在品牌大廳；品牌內選款/進入遊戲、同站品牌切換由 AI 操作（先宣告）；不在目標站點/未登入才停下 |
| 跨平台 | `.mcp.json` 不寫死 CDP URL；MCP 自啟 Chromium |
| 下注成立後派彩才能 PASS | subagent 強制流程 BEFORE → 下注 → 確認下注成立 → 等結算 → AFTER → 驗 `after == before − bet + win`；規則本文只在 `CLAUDE.md` |
| 卡住換新分頁 | 60s 無回應就觸發；新 tab 用 run 開始時記下的 lobby URL |

## 架構

### 端到端流程（詳細）

涵蓋分支：viewport fail-fast、啟動模式偵測（頁內 iframe／新分頁）、每款驗下注成立與結算的各 status、卡住換新分頁、以及校準耗時的記錄與呈現。

```mermaid
flowchart TD
    PREP["🤖 AI 開空白瀏覽器 → 👤 使用者準備：導航站點 · 登入 · 停在品牌大廳 (+後台投注報表分頁) → 🤖 AI 讀 viewport（有 yaml 時比對，首次 calibrate 無基準未比對）"] --> SK["編排層 Skill /test-game-brand<br/>(不跨站、不登入，從當前頁接手；品牌內選款由 AI 操作)"]
    SK --> MODE{"mode?"}

    %% ---------- calibrate ----------
    MODE -- "calibrate" --> C0["記 started_at (date)"]
    C0 --> C1["brand-calibrator 探參數<br/>viewport 唯讀 · SPIN 用餘額變化實測 · 截圖"]
    C1 --> C2["半互動：關鍵欄位 (SPIN/餘額) 截圖給使用者確認"]
    C2 --> C3{"探得齊全?"}
    C3 -- "否" --> CG["寫入 _calibration_gaps<br/>(非空 → 擋住 run)"]
    C3 -- "是" --> CW["寫 brands/&lt;brand&gt;.yaml"]
    CW --> C4["記 ended_at → 產 calib-meta.json<br/>(started/ended/seconds, source: measured)"]

    %% ---------- run ----------
    MODE -- "run" --> R0["讀 location.href = lobby_url<br/>讀 window viewport"]
    R0 --> RVP{"viewport == yaml.spin.viewport?"}
    RVP -- "否" --> RFAIL["⛔ fail-fast 停下：請維持滿版或重新 calibrate"]
    RVP -- "是" --> R1["抓遊戲清單 · 套 --range · 分批 (batch.size)"]
    R1 --> R2["建 report_dir · 寫 run-meta.json<br/>(嵌最近 calib-meta 的 calibration)"]
    R2 --> LOOP

    subgraph LOOP["每款迴圈 — game-batch-runner（序列）"]
      direction TD
      G1["啟動：點 lobby tile (img alt=遊戲名)"] --> G2{"啟動模式?"}
      G2 -- "頁內 iframe 覆蓋層" --> G3["等 iframe 出現"]
      G2 -- "新分頁" --> G3b["browser_tabs 切過去"]
      G3 --> G4["載入 → 過 intro → 截 bal-before (讀餘額×2)"]
      G3b --> G4
      G4 --> G5["記 spin_time → SPIN (canvas 座標點) → 確認下注成立證據（立即扣款 或 投注紀錄多一筆，二擇一） → 等結算"]
      G5 --> G6["截 bal-after (讀餘額×2) → 驗 after == before − bet + win"]
      G6 --> GV{"判定"}
      GV -- "下注成立（立即扣款或紀錄多一筆）∧ 算術成立<br/>(含保本 delta 0，win_equals_bet 標記)" --> GP["PASS"]
      GV -- "下注成立證據都沒觀測到" --> GN["BET_UNCONFIRMED／BET_NOT_PLACED"]
      GV -- "讀不到餘額" --> GU["BAL_UNREADABLE"]
      GV -- "OOPS 彈窗" --> GO["重試 / OOPS_UNRECOVERED"]
      GV -- "卡住 / 60s 無回應" --> GS["開新分頁回 lobby_url<br/>STUCK_RECOVERED"]
      GP --> GX["退出 (回大廳/關 iframe) → append games.jsonl"]
      GN --> GX
      GU --> GX
      GO --> GX
      GS --> GX
    end

    LOOP --> AGG["彙整：run-summary.md（逐款明細表）+ games.csv"]

    %% ---------- qa-report ----------
    AGG --> QA["/qa-report → gen_qa_report.py<br/>讀 games.jsonl + run-meta.calibration"]
    C4 -. "校準時間供報告" .-> QA
    QA --> QH[("qa-report.html<br/>裁決 · 指標 · 時間投入(校準vs執行) · 餘額鏈 · 逐款明細 · 證據 · 建議")]

    %% ---------- post ----------
    MODE -- "post" --> P0["👤 開後台 bet-report · 篩好條件 · 停結果頁"]
    P0 --> P1["backoffice-reconciler 翻頁讀 + 跟 games.jsonl 對帳"]
    P1 --> P2[("reconcile.md：matched / missing_in_bo / extra_in_bo + 金額加總")]
```

🔴 圖中粗節點即四大鐵則落點：**RVP**（滿版/viewport fail-fast）、**GV**（下注成立後派彩才 PASS）、**GS**（卡住換新分頁）、**PREP/SK**（品牌·站點無預設、不導航不登入）。

### 資料夾結構

```
~/project/casino-game-testing/
├── README.md                              # QA 上手 6 步
├── .gitignore                             # brands/*.yaml、reports/、tmp/、settings.local.json
├── .mcp.json                              # playwright + chrome-devtools，不寫死 CDP URL
├── .claude/
│   ├── settings.json                      # 團隊共用 hooks（禁 resize / 截圖歸位 / hooksPath 自動設定）
│   ├── settings.local.json                # 權限允許（gitignored，每人本機）
│   ├── skills/
│   │   ├── test-game-brand/               # SKILL.md + gen_run_artifacts.py（run 產物）
│   │   │                                  #   + reconcile_bo.py（對帳算數）
│   │   ├── qa-report/                     # SKILL.md + gen_qa_report.py + report_common.py
│   │   │                                  #   + gen_detail_only.py + qa-report-template.html
│   │   ├── test-checklist/SKILL.md        # 按 test case 與全檢表逐項測（plan / run / status）
│   │   └── git-commit/SKILL.md
│   └── agents/                            # subagent
│       ├── game-batch-runner.md
│       ├── brand-calibrator.md
│       ├── backoffice-reconciler.md
│       ├── qa-report-writer.md
│       └── checklist-auditor.md           # 清單測試的複查：只看截圖，沒有瀏覽器
├── hooks/pre-commit                        # git hook（呼叫 secret-scan；core.hooksPath=hooks）
├── scripts/
│   ├── secret-scan.sh                      # 進版前敏感掃描
│   ├── validate_games_jsonl.py             # games.jsonl 格式驗證器
│   ├── checklist/                          # /test-checklist 的程式：讀設定與清單、檢查計畫、
│   │                                       #   寫結果、複查、算完成度、出報告
│   └── claude-hooks/                       # Claude Code PreToolUse/SessionStart hook 腳本
├── tests/                                  # unittest（python3 -m unittest discover -s tests）
├── brands/
│   ├── _schema.yaml                       # 欄位定義（git track，給 AI 對照）
│   └── _template.yaml                     # 空白範本（git track）
│   # brands/<brand>.yaml                   # AI 校準產出的本機快取（gitignored）
├── docs/
│   ├── architecture-plan.md
│   ├── games-jsonl-schema.md              # games.jsonl 欄位規格（唯一真源）
│   ├── checklist-run.md                   # 清單測試的檔案與欄位（唯一定義）
│   ├── checklist-run-design.md            # 清單測試的設計與分段
│   ├── mac-dryrun-checklist.md
│   └── acceptance-fixtures.md             # 歷史驗收基準（具體品牌/數值集中在這）
├── .env.example                           # 清單測試的設定範本；.env 只在本機（gitignored）
├── pyproject.toml / uv.lock / .python-version   # uv 管的 Python 3.13 環境（零第三方依賴）
├── reports/checklist-<YYYYMMDD-HHMM>/      # 清單測試一次一個資料夾（gitignored），內容見 docs/checklist-run.md
└── reports/<brand>-<YYYYMMDD-HHMM>/        # 全 gitignored
    ├── run-summary.md
    ├── games.jsonl / games.csv / full-game-list.json / run-meta.json
    ├── reconcile.md / qa-report.html / qa-report-simple.html
    ├── screenshots/g{NNN}-{loaded|bal-before|spin|bal-after}.png
    └── backoffice/
```

### Skill: `test-game-brand`

唯一必填 arg 是 **brand 名**（站點隱含於使用者準備好的當前頁面）。

| Mode | 指令 | 使用者前置動作 | Skill 動作 |
|------|------|---------------|-----------|
| `calibrate` | `calibrate <brand>` | 停在該品牌遊戲大廳 | AI 自挑大廳第一款進入當 sample → 探出 SPIN 座標 / 介紹頁 / bet / OOPS pattern → 寫 `brands/<brand>.yaml` |
| `run` | `run <brand>` | 停在該 brand 的遊戲列表頁 | 讀當前頁 URL（記為 lobby URL）→ 抓遊戲清單 → 切批 → spawn batch-runner → 彙整報告 |
| `post` | `post <brand>` | 開後台 bet-report、篩好條件 | 讀當前頁資料 → 對帳 `games.jsonl` → 寫 `reconcile.md` |

擴充 flag：`--range a-b`（指 `list_idx`）、`--resume-from g042`（NNN 指 `list_idx`）、`--dry-run`。

### Skill: `test-checklist`

照團隊的 test case 與全檢表逐項測試一間或多間遊戲商，只用在測試環境。清單在試算表，每次開跑重新讀；工具不存清單。

| 動作 | 做什麼 |
|------|--------|
| `plan <表單連結> <遊戲商>:<類型>` | 讀 `.env`（站點、公版位置）→ 讀這間遊戲商的表單，沒有的分頁改讀公版、換上遊戲商名稱 → 存成這次的清單 → 看大廳與後台的遊戲商入口（唯讀）→ 寫計畫 → 測試人員確認 |
| `run` | 照計畫逐項測，測完一項就寫一筆結果附截圖 → `checklist-auditor` 只看截圖複查 → 算完成度、出報告 |
| `status` | 從紀錄重新算：做到哪、還剩什麼 |

檢查都在 `scripts/checklist/` 的程式裡：讀到的內容有沒有抄錯、清單的每一項是不是都在計畫裡、確認後有沒有改過、截圖是不是這次產生的、結果算不算數、完成度。AI 只負責操作瀏覽器、判讀畫面、寫計畫。這條流程額外可以做的事只在 `CLAUDE.md`「按清單測試的額外授權」定義。

目前是第 1a 段：只測看畫面的項目，不下注、不改後台、不寫入表單。後面各段見 [`checklist-run-design.md`](checklist-run-design.md) 第 8 節。

### Subagent

**1. `game-batch-runner`** — 批次執行 8-10 款。

每款流程（依 `brands/<brand>.yaml` 設定）：
```
locate img[alt=name].nth(n)  → load (load_timeout_ms)
→ intro click × N  → screenshot loaded
→ BEFORE_BAL = iframe BALANCE
→ 以現場最低注下注（click spin.xy）→ 確認下注成立 → wait settle → AFTER_BAL
→ if OOPS modal: click OK, retry once
→ status = PASS / BET_UNCONFIRMED / BET_NOT_PLACED / BAL_UNREADABLE / OOPS_UNRECOVERED / LOAD_FAIL / STUCK_RECOVERED
   （完整 status 清單與分級以 report_common.py 為準）
→ exit (回到大廳 → 確定)
→ append jsonl 一行
```

**CRITICAL RULE**：PASS 判準（debit-then-credit）只在 `CLAUDE.md` 定義，runner 檔寫怎麼做。
**Stuck rule**：60s 無回應 → 開新 tab 從 run 起始時記下的 lobby URL → 繼續下一款（規則本文見 `CLAUDE.md`）。

**2. `brand-calibrator`** — 跑 1 款 sample，回傳完整 brand yaml。SPIN 找不到時 ±50px 8 方向重試最多 6 次，仍失敗就寫 `_calibration_gaps` 請使用者人工確認，**禁止用 default 偷渡**（65 款翻車根因）。

互動程度已定案：**半互動**（AI 自動探測、關鍵欄位截圖給使用者確認後才寫 yaml）。

**3. `backoffice-reconciler`** — 從**當前已開好的後台 bet-report 頁**讀資料（不導航、不篩選 — 使用者已準備好）。翻頁抓 snapshot → 比對 `games.jsonl`（配對優先序 `bo_betid` 精準 join ＞ `code`/slug ＞ 名稱/語義 ＞ 時間窗最後手段）→ 釘回注單號 → 產 `reconcile.md`（含 missing_in_bo / extra_in_bo 兩張表）。

**4. `qa-report-writer`** — 讀一次 run 的 report_dir，草擬 QA Manager 裁決/建議寫 `qa-report-input.json`，跑 `gen_qa_report.py`（`--variant full|simple`）產單檔 HTML 報告。數字一律由腳本算，AI 只寫敘述。由 `/qa-report` skill 派發；run 結束兩版都產，單叫 `/qa-report` 不指定時產完整版。

**5. `checklist-auditor`** — 由 `/test-checklist` 的 `run` 派發。沒有瀏覽器，也看不到原本的結果：只讀一個複查包（項目文字與截圖複本），寫下自己的判讀，再由程式比對兩邊。包裡混了空白圖，沒抓出來就整包不算。

### Brand config（`brands/_schema.yaml`，是文件、不是真資料）

`brands/<brand>.yaml` 是 calibrate 產出的**本機快取**（gitignored、與機器／螢幕綁定），不是權威資料。`_schema.yaml` 只定義**共同骨架**，不含任何範例值；每欄標記：

- **可快取**：站點機制類，下次 run 直接沿用（`launch`、`balance.source`／`text_pattern`／`retry_reads`、`oops`、`exit` 的選擇器、`batch`…）。
- **只當提示、每次現量**：座標（`intro.click_xy`、`spin.xy`）、最低注／步進（`bet.*`）、各種等待與逾時（`load_timeout_ms`、`post_load_settle_ms`、`spin.settle_ms`、`exit.wait_after_ms`）等。runner 點前必須現場驗證命中、注額以現場最低注為準，yaml 值只是起點。

骨架之外，品牌的特殊結構（多供應商、多殼層、API 取餘額…）一律寫成 `_` 開頭的自由註記欄（例如 `_notes`、`_vendors`），runner 讀作情報、不當權威。`_calibration_gaps` 非空＝探不到、待人工確認的欄位清單，**非空即擋 run**（防 default 偷渡）。calibrate 保留半互動確認：spin.xy、balance 讀法截圖給使用者確認後才落地。

### 跨平台 `.mcp.json`

範本與跨平台安裝步驟（Node／Chromium／系統依賴／字型／WSL 路徑）只維護在 [`README.md`](../README.md)「跨平台安裝」，此處不重複；QA 上手 6 步同樣見 README。MCP 自啟 Chromium 視窗，QA 任何 OS 都可用，不依賴 CDP port 轉發。

## 建置歷程（摘要）

骨架/MCP/schema/四 subagent/三 mode 於 **2026-06-03** 全數建成；其後多品牌實測驗收全部通過：
- **calibrate / run / post 皆 live 驗收**：多個第三方品牌（2026-06 Canvas slot 型 247 款重驗全過、slot 型全量 rerun；2026-06-26 異質玩法型全品牌；**2026-07-07 重測 52 款 48 PASS、對帳 48/48 平、詳情 GameName 全掃零配錯**；2026-07-05 再一 slot 型品牌）。逐案期望值見 `docs/acceptance-fixtures.md`。
- 視窗策略定案「**滿版、不 resize**」（viewport=null + --start-maximized；viewport 只讀+比對），並由 `.claude/settings.json` PreToolUse hook 機器強制（resize / 裸檔名截圖一律 deny）。
- 2026-07-07 起：使用者只需停在品牌大廳（品牌內選款/切換由 AI 操作）、run 有 canary 先行與收尾重試、對帳含詳情彈窗遊戲名正面確認、run 產物由 `gen_run_artifacts.py` 確定性產出。

## Critical Files（現況）

- `.claude/skills/test-game-brand/SKILL.md` ＋ `gen_run_artifacts.py`（run 產物產生器）＋ `reconcile_bo.py`（對帳算數）
- `.claude/skills/qa-report/`（SKILL.md、`gen_qa_report.py`、`report_common.py`、`gen_detail_only.py`、模板）
- `.claude/agents/{game-batch-runner,brand-calibrator,backoffice-reconciler,qa-report-writer}.md`
- `brands/_schema.yaml` + `brands/_template.yaml`（實際 brand yaml gitignored）
- `scripts/validate_games_jsonl.py`（games.jsonl 驗證器）＋ `docs/games-jsonl-schema.md`（欄位規格唯一真源）＋ `tests/`（unittest）
- `.claude/skills/test-checklist/SKILL.md` ＋ `.claude/agents/checklist-auditor.md` ＋ `scripts/checklist/` ＋ `docs/checklist-run.md`（清單測試）＋ `.env.example`
- `.mcp.json(.example)` + `playwright-mcp.config.json` + `.claude/settings.json`（hooks）+ `scripts/`（secret-scan、claude-hooks）

## 關鍵風險與防呆

- **viewport 一致性**：MCP 自啟 Chromium 預設 viewport 不一定符合 calibrate 時。策略＝**一律滿版**（`viewport=null` + `--start-maximized`），brand yaml 記校準當下 viewport，subagent 起手**只讀+比對、不一致 fail-fast**；`browser_resize` 已被 hook 硬擋
- **假 PASS 防線**：判準只在 `CLAUDE.md` 定義（下注成立後派彩）；batch-runner 寫操作做法，報告產生器與驗證器是機械防線（未知 status 亮紅、覆蓋不足不算全綠）
- **stuck tab**：60s 無回應直接開新 tab、navigate 到 run 開始時記下的 lobby URL（見 `CLAUDE.md`）
- **calibrate fallback**：找不到 SPIN 座標時不准用 default 偷渡，必須寫 `_calibration_gaps` 請使用者確認
- **權限隔離**：`settings.local.json` gitignored，避免個人權限污染團隊
- **使用者前置責任**：Skill 不負責跨站導航/登入/後台篩選（`/test-checklist` 另有規定，見 CLAUDE.md）；使用者在 AI 開好的空白視窗導航到站點、登入、停在品牌大廳＋開好後台投注報表分頁即可（品牌內選款/進遊戲由 AI 操作），跑錯頁面 Skill 會 fail-fast（讀 URL 確認模式對不上就停）

## 未決事項

- session 持久化（暫不加 `--user-data-dir`，看實際使用體驗再決定）
