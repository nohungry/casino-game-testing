---
name: qa-report
description: 把一次 run 的測試結果產成「QA Manager 視角」的單檔 HTML 報告（裁決 + 關鍵指標 + 餘額鏈曲線 + 逐款明細表 + 建議）。逐款明細表含每款進入前/後金額、win、SPIN 時間，供人工逐筆核對。當使用者說「產 QA 報告」「出 HTML 報告」「qa-report」時用。讀現成 report_dir，不跑遊戲、不導航、不登入。
---

# qa-report

把某次 `run` 的產物（`games.jsonl` 等）整理成一份 **QA Manager 角度、可直接交付/呈現的單檔 HTML**（`qa-report.html`）。純 HTML+CSS、可離線開。**所有數字、餘額鏈曲線、逐款明細表都由產生器腳本從資料算出**（可被人工逐筆核對），只有裁決與建議文字是 AI 草擬。

## 指令格式
```
/qa-report [brand | report_dir] [--reviewer 名] [--simple]
```
- 給 **brand**（品牌 slug）：取該品牌最近一次**非 calib** 的 `reports/<brand>-*/`（多個時列出讓使用者選）。
- 給 **report_dir 路徑**：直接用該資料夾。
- 都沒給：列出 `reports/` 下可用的 run 讓使用者選，不亂猜。
- `--reviewer`：報告署名，預設 `QA`。
- `--simple`：產**精簡核對版** `qa-report-simple.html`（摘要卡 + 核對結論 + 含注單號的滿版逐款明細表），適合日常快速核對。**不給 `--simple`（單叫 `/qa-report` 不指定版型）＝只產官方完整版** `qa-report.html`；兩版都要就跑兩次。run 結束時由 `test-game-brand` 的彙整步驟兩版都產（那邊明講兩版，不靠預設）。

## 步驟
1. **定位 report_dir**：
   - 確認資料夾存在且有 `games.jsonl`；沒有 → 停下提示「該 run 沒有 games.jsonl，請先 `/test-game-brand run`」。
   - brand 對到多個資料夾時，列出（含時戳）讓使用者挑，不要自己選最新就跑。
2. **派發 `qa-report-writer`**（subagent_type: `qa-report-writer`），prompt 帶入 `report_dir` 絕對路徑、`reviewer`、`variant`（`full`｜`simple`，依 `--simple` 決定，預設 full）。
   - 它讀資料 → 草擬裁決/建議寫 `qa-report-input.json` → 跑 `.claude/skills/qa-report/gen_qa_report.py`（帶 `--variant`）→ 產 `report_dir/qa-report.html`（simple 時為 `qa-report-simple.html`）。
   - 🔴 **同一個 run 要產兩版時 writer 只派一次**：第二版不要再派 writer（會重寫並覆蓋 `qa-report-input.json`），直接用同一份輸入再跑一次產生器（改 `--variant`）；`/test-game-brand run` 結束的兩版報告即照此做。
3. **回報**：
   - 🔴 **明確向測試人員宣告「報告已產生完畢」**：逐份列出產出的**絕對路徑**，並註明「HTML 為單檔、不依賴網路；截圖為相對連結，需與 screenshots 資料夾放在一起才能開啟」。產兩版就兩份路徑都列。**不自動複製到 repo 外**（如 Windows Downloads）——使用者開口要求時才複製。
   - 關鍵數字（總款數 / 乾淨通過 / 附條件通過 / 異常款 / 餘額鏈斷點 / 截圖數（＝列上引用且有效的不重複張數；另有 `screenshots_unreferenced`＝目錄內未被任何列引用的張數）/ 淨 delta）—— 以腳本輸出為準。
   - 資料品質提醒（例：此 run 無 `spin_time`/`win` → 明細表該兩欄空白屬正常）。
   - 🔴 下注成立但沒有有效截圖的款不計入通過（`status` 照實保留），JSON 另列 `missing_shot`（款數）、`missing_shot_rows`（列數）；大於 0 時回報要一併列出，不得併進通過數。
   - 🔴 腳本輸出 JSON 的 `pass` **只算乾淨通過**；另有 `conditional_pass`、`fail`、`unknown`、`all_green`、`bad_lines`。`all_green` 為 false（附條件通過／非通過／未知／壞行任一不為 0，或 games.jsonl 驗證器有錯或致命（缺 run-meta／缺版本）、覆蓋不足、投注額還沒下完、應該只下最低的卻下過較高的、沒寫或寫錯注額模式（抽測上線前的舊 run 除外）、有 idx 非整數的列；JSON 另有 `coverage`、`coverage_reasons`）時不得回報成全綠；敘述若與判定矛盾（非全綠卻寫全綠、或寫「無假 PASS」），報告頂端會亮紅警示；未知狀態與壞行報告內會亮紅。
   - 🔴 **黃色提醒框**（驗證器的提醒類檢查）：結算算式對不上（`arith_settle`）、點下注後餘額與「下注前 − 注額」不符（`immediate_debit`）。這些**只提醒、不改狀態、不擋 `all_green`**；有出現就在回報中列出 idx 請人對照截圖，不要因為它是黃色就略過。容差 0.01，規格見 `docs/games-jsonl-schema.md`。已知盲區：0901 版 append 回填的列（`win` 有值卻無 `est_win`／`win_is_estimate`）無法辨識，可能被計為「畫面讀到」、`arith_settle` 對其恆通過，見規格文件。
   - 🔴 **中獎與推估的呈現**：報告摘要有「N 款中獎值為推估（待後台對帳）」（只統計、不影響全綠）；「中獎」分「畫面讀到」與「依餘額推定」兩類，推定列在明細附依據句（結算後 > 下注前 − 注額，可能受前一款派彩晚入帳影響）；只對通過類列推定（下注沒成立的列餘額沒動，不等式恆成立，不能算中獎）。回報時不要把推定說成「觀察到中獎」。JSON 另有 `wins_observed`、`wins_inferred`、`est_win_games`、`list_idx_bad`（`wins`＝兩類合計，保留給舊讀者）。
   - 🔴 **清單編號有誤（`list_idx_bad`）時報告不顯示「款數/清單款數」分母**，並加註「清單編號有誤，分母不可信」。
   - 若有非乾淨通過款或餘額鏈斷點，**特別點出**，並說明已在報告 verdict／建議中標示。🔴 餘額鏈斷點**只標出、不擋全綠**（`all_green` 不看斷點）；它只能佐證金額相接，查驗靠逐款明細表。

## 產出內容
**官方完整版 `qa-report.html`**：標題列(meta) → 測試結論裁決 → 01 關鍵指標 → 02 餘額鏈 SVG 曲線 → 03 方法與覆蓋 → 04 輸贏摘要 → **05 逐款明細表（編號/代碼/遊戲名/進入前/進入後/delta/中獎/SPIN時間/注單號/狀態，順序同遊戲序列表，供人工逐筆核對）** → 06 證據完整性 → 07 建議 → footer 來源檔。
**精簡核對版 `qa-report-simple.html`**（`--simple`）：摘要卡（款數/PASS/異常/投注合計/淨 delta/已記注單號）→ 核對結論一段 → 滿版逐款明細表（多「投注/後台輸贏/備註」欄，注單號可逐筆對後台）。

## 敘述輸入（`qa-report-input.json`）的警示與缺陷欄位
- `alerts`（字串 list，可含簡單 HTML）：全綠（ok）時**兩版無條件渲染**的警示框（不綠 notgreen 時改放「敘述者補充」區塊、致命 fatal 時整份不採用，見下方「三級呈現」）（完整版接在「測試結論」裁決段內、精簡版接在核對結論之後、明細表之前）。發現的問題一律放這裡，不要只寫進 `verdict.paragraphs[1:]`（精簡版只取首段，會漏掉）。
- `defects`（list，缺席則整節不輸出）：缺陷登記表，每項 `id`、`sev`（`P1`／`P2`／`P3`，其他值原樣顯示並標紅，不會被靜默改成 P3）、`side`（歸屬側）、`title`、`scope`、`status`；完整版另有逐項卡片欄 `observed`／`repro`／`evidence`／`control`／`excluded`／`note`；精簡版只出彙總表。`defects_note`＝缺陷節的說明段。
- 餘額鏈斷點（相鄰兩列的前款 `after_bal` 與後款 `before_bal` 不相接）：比對往前帶**錨點**（最後一個有數值的 `after_bal`，只用 `after_bal`），中間 `after_bal` 非數的列不會被靜默跳過；報告同時給 `anchor_idx` 與跨越列數，說明斷點歸屬位置的模糊範圍。
- **HTML 白名單**：writer 的十個敘述欄位（`alerts`、`defects_note`、`defects` 的 `observed`／`repro`／`evidence`／`control`／`excluded`／`note`、`verdict.paragraphs`、`method.pass_def`、`method.flow[].d`、`summary.manual_confirms[].text`、`summary.win_note`、`evidence_note`、`recommendations[].body`）在產生器載入輸入時統一處理：先全部跳脫，只還原**無屬性**的 `<b>`、`<code>`、`<i>`、`<br>`。其他標籤與屬性（`<script>`、`<img onerror=…>`、`<a href=…>`、`<br/>`、`<strong>`）會變成可見文字，不會生效。需要強調請只用這四種。這十欄若給了非字串（數字、list、dict），一律先轉成文字再跳脫（stderr 會警告欄位名）；既有 HTML entity（如 `&nbsp;`）也會被跳脫而以字面顯示。PASS 判準摘要（方法節一段、精簡版一行）與中獎分類句（畫面讀到 X／依餘額推定 Y）由產生器固定顯示，`pass_def`、`verdict.paragraphs`、`win_note` 都無法取代，writer 文字只接在後面或另列。
- **判準摘要內嵌**：完整版方法節固定段、精簡版結論下固定行直接寫出電子遊戲的通過判準（預設結論段不含判準；下注成立證據二擇一、結算讀兩次一致、`after == before − bet + win`、推估款金額待後台對帳；真人／捕魚以遊戲內或平台紀錄為閘門），不再引用 repo 內部路徑。writer 自寫 `pass_def` 時同樣不要引用 repo 內部檔案路徑。
- **三級呈現與敘述輸入白名單（頂端不得維持綠色／通過字樣）**：全綠＝ok（呈現不變）；不綠（rc 1、覆蓋擋、狀態不綠）＝notgreen；致命（驗證器 rc=2）＝fatal。
  - **主 chip 任何級別都由產生器產生**（乾淨通過 N/M）；writer 的 chips 只在 ok 級別接在後面、不取代主 chip，writer 不要寫通過數字。
  - **notgreen**：邊框琥珀；頂端（頁面 title／title_simple、副標、chips、lead／結論、verdict 卡內 alerts）只放產生器內容：**只採用白名單鍵**（paragraphs、alerts、method、summary、evidence_note、recommendations、defects、defects_note、evidence_shots；用 allowlist 不是剔除清單），其餘所有鍵——含 title／title_simple／sub／chips／verdict，以及標頭欄位 brand／date／time_range／reviewer／site／account／viewport 和未知鍵——一律忽略，標頭值只用 run-meta／資料／CLI（缺就顯示預設或「—」）；lead 前置「不算全綠：<原因>」；敘述 paragraphs 與 alerts 下移到獨立的「敘述者補充（未經機械驗證，以上方判定為準）」區塊；defects／defects_note 照缺陷節顯示並標「敘述者填寫，未經機械驗證」；method／summary／evidence／recommendations 照原位置。「乾淨通過」「通過類款數」都加註「（列狀態，不含格式／覆蓋判定）」。
  - **fatal**：邊框紅；整份敘述輸入（所有欄位）都不採用，只印一行「敘述輸入因資料致命未採用」；不顯示任何通過數字／百分比，覆蓋率顯示「覆蓋不可驗證（資料致命）」，逐列 PASS 降級為灰色「PASS（未驗證）」並在表頭註明（full、simple、detail、run-summary 一致）；綠底說明框（餘額鏈說明、完整性檢核）改中性。
  - **覆蓋與分母**：預定清單有名稱不符等問題時，覆蓋率顯示「預定項目已測 0/1（名稱不符）」而不是 1/1；「通過類款數·全庫」只有覆蓋不擋、或原因碼僅 missing／zero_ran 時才顯示 N/M（分子只算清單內的款），其餘只顯示分子並標「（覆蓋不完整，無分母）」；有分母時分子一律只算清單內的款（清單外通過款不進分子）；full lead 的「全庫 N 款」與 run-summary 的「總款數」同此白名單（不可信時不寫全庫／加註不作可信分母）。
  - 產生器 stdout JSON 有 `present_level`（ok／notgreen／fatal），致命時 `coverage` 不輸出 N/N。JSON 的 `games_covered`／`library_total` 是原始值，頁面顯示以 `coverage_text`／分母白名單為準。
- **敘述與判定矛盾警示（N3）**：產生器掃 input 的所有字串，`all_green` 為 false 卻寫了未被否定的「全綠」、或出現「無假 PASS」，報告頂端亮紅警示（不改 `all_green`）。僅輔助、非完整偵測；頂端是否採用敘述靠上方白名單，不靠它。同一份敘述多個「全綠」只出一條警示。這是字串規則，有漏報與誤報（否定寫法、同義說法未涵蓋），**不能當作敘述已審過的證據**；寫敘述時自己避免這些說法。

## 鐵則
- **不跑遊戲、不導航、不登入、不對帳**：只讀現成 report_dir 產報告。
- **數字一律由 `gen_qa_report.py` 算**，編排層與 subagent 都不自行心算或竄改；報告的可信度來自「表是死的、可被人工核對」。
- 報告目前**不嵌入圖片**（無 `<img>`）：明細表「截圖」欄為各列截圖的相對連結（`screenshots/<檔名>`，點開在新分頁），連結需與 `screenshots` 資料夾放在一起才能開啟；KPI 分列「列上引用且有效」與「目錄內未被引用」張數。每列 `screenshots` 必填且檔案須存在、非空、為圖檔（驗證器 `screenshot_evidence`，不合格擋全綠）。嵌入縮圖另案（尚未實作）。`run-summary.md` 不列截圖（只有 `games.csv` 有 `screenshots` 欄）。

## 相依檔案（本 skill 自帶）
- `.claude/skills/qa-report/gen_qa_report.py`：確定性產生器（讀 games.jsonl + run-meta + full-game-list + input.json，算指標/SVG/明細表，套模板輸出 HTML；`--variant simple|full` 選版型）。
- `.claude/skills/qa-report/report_common.py`：共用模組（games.jsonl 壞行容錯載入 + 欄位別名正規化 + 格式化），兩支產生器共用，新舊兩套 jsonl schema 都吃得下。
- `.claude/skills/qa-report/gen_detail_only.py`：只含「逐款明細表」的滿版獨立報告（`--names` 可帶前台遊戲名對照 JSON，鍵＝`code` 代碼）。
- `.claude/skills/qa-report/qa-report-template.html`：HTML 模板（CSS + 區塊骨架 + 佔位符，完整版用；精簡版 CSS 內建於腳本）。
- subagent `qa-report-writer`：編排「讀資料 → 寫 input.json → 跑腳本」。

## 執行環境
- 產生器**用 `uv run` 跑在專案 `.venv`（Python 3.13）**，例如 `uv run .claude/skills/qa-report/gen_qa_report.py <report_dir> …`。首次或 clone 後先 `uv sync` 建環境；`uv` 不在 PATH 時 `export PATH="$HOME/.local/bin:$PATH"`。
- 腳本**純標準庫、零第三方依賴**，故無 uv 時退回 `python3 …` 也能跑（見 README「Python 環境（uv）」）。

## 驗收
對一個既有 run 跑 `/qa-report` → 產 `qa-report.html`：單檔可離線開、指標與 `run-summary.md` 一致、餘額鏈曲線點數＝款數、逐款明細表列數＝款數且可逐筆對照遊戲序列表。歷史驗收用例見 `docs/acceptance-fixtures.md`。
