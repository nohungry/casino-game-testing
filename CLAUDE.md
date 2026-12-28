# CLAUDE.md

給在這個 repo 工作的 Claude Code 的專案指引。團隊共用，會被 commit。
細節文件：使用說明見 [`README.md`](README.md)，完整架構見 [`docs/architecture-plan.md`](docs/architecture-plan.md)。

## 這個專案是什麼
第三方電子遊戲平台的**批次測試自動化**：Skill `/test-game-brand`（calibrate 探參數 / run 批次跑+驗餘額 / post 對帳）+ Skill `/qa-report`（產 HTML 報告，`--simple` 精簡版）+ 四個 subagent（game-batch-runner、brand-calibrator、backoffice-reconciler、qa-report-writer）。另有 Skill `/test-checklist`（按 test case 與全檢表逐項測：plan 讀清單寫計畫 / run 測試與複查 / status 看進度）與它的 subagent checklist-auditor。

## 核心不變量（不可違反）
- **品牌無預設、站點無預設** — repo 不存任何品牌參數、帳號、網址。
- **Skill 不跨站、不登入** — **瀏覽器由 AI 開啟**（`browser_tabs list` 帶起空白頁；AI 開場／初次進站只開空白頁、**不得導航到站點網址**；卡住復原回本次 run 已記下的 lobby_url、同站內品牌切換不在此限），使用者在該視窗導航到站點、登入、**建議停在該品牌遊戲大廳**並自行開好後台投注報表分頁，Skill 從當前頁接手；**品牌內選款、進入/退出遊戲由 AI 自行操作**（calibrate 自挑大廳第一款當 sample、run 逐款自開）。**同站內品牌切換 AI 可代勞**：當前分頁已是目標站點、只是停在別的品牌分類時，AI 先宣告再切到目標品牌；**不在目標站點／未登入／多站分不清目標**才停下請使用者處理。跨站導航與登入永不代勞。（`/test-checklist` 另見「按清單測試的額外授權」）
- **驗餘額才能 PASS（debit-then-credit 協定）** — 只 click SPIN 不驗餘額＝假 PASS（先前 65 款翻車根因）。PASS ⇔ 下注成立（證據二擇一：① 點下注後、結算前觀測到餘額先扣款 `immediate_bal ≈ before_bal − bet`，`bet_debited` 為真；② 觀測到遊戲內投注紀錄或注單筆數多一筆，`bet_record_seen` 為真）∧ 結算讀值穩定（讀兩次一致）∧ `after_bal == before_bal − bet + win`。
  - **保本局**：`win == bet`、淨 `delta` 為 0 是合法的乾淨 PASS，但必須用結構化欄位標記（`win_equals_bet`，不是只寫 note）；欄位定義見 `docs/games-jsonl-schema.md`。
  - **兩項證據都沒觀測到**（含讀不到、不確定、沒去看）一律不准 PASS：標 `BET_UNCONFIRMED`（下注未確認，非通過類，不等於未下注）；只有**正面證據沒下注**（餘額沒動且紀錄沒多一筆，兩欄皆 `false`）才標 `BET_NOT_PLACED`；讀不到餘額標 `BAL_UNREADABLE`。淨額為 0 本身不是判準，要看下注有沒有成立。
  - **讀不到 win**：下注成立證據已有＋結算讀值穩定 → 仍是乾淨 `PASS`；`win` 與 `win_equals_bet` 留 null，推算值（`after − before + bet`）寫進 `est_win` 並在報告標「推估」。`PASS_WITH_ANOMALY` 只用於「觀測到的 win」代入公式對不上。
  - 真人／捕魚等以遊戲內或平台紀錄為閘門的型態，`delta` 可為 null 的既有規則照舊（見 `docs/games-jsonl-schema.md`），本協定不改它。
- **注額規則** — 用該款當下可選的**最低注**直接跑，不需請示（brand yaml 的 `bet.*` 只當提示，注額以現場畫面為準）。仍要先請示的三種：① 無法用最低注；② 刻意押高；③ 單注佔主錢包 >10%。調注一律逐格截圖確認，防回捲（按到底可能跳回最大值）；絕不點「全押／all-in」；crash 類「兩注面板」同回合兩注合計也要算進單注金額。
- **滿版、不 resize** — 座標靠瀏覽器滿版維持一致；**一律不呼叫 `browser_resize`**。viewport 只「讀+比對」，不一致 fail-fast。AI 無法、也不負責把視窗調成滿版（resize 被 hook 擋）：視窗大小由 MCP config 決定，AI 開啟瀏覽器後讀 viewport 與品牌 yaml `spin.viewport` 比對，不一致就大聲停下請使用者處理（首次 calibrate 無基準，改請使用者確認滿版；重新 calibrate（已有 yaml）遇不一致改為告知新舊 WxH 並問是否覆蓋、不 fail-fast；頁面內無法判斷視窗是否真的滿版，只能靠這個比對）。
- **卡住換新分頁** — 60s 無回應 → 開新 tab 從 lobby URL 重啟，標 `STUCK_RECOVERED`，不在原頁 debug。（`/test-checklist` 另見「按清單測試的額外授權」）
- **後台** — run／post 不在後台切換頁面、不改查詢條件、不改任何設定（翻頁、開注單詳情、用同樣的條件重按查詢可以）；後台分頁由使用者準備。唯一例外見「按清單測試的額外授權」。

（「不 resize」與「截圖歸位」兩條已由 `.claude/settings.json` 的 PreToolUse hook **機器強制**：`browser_resize` 一律 deny、裸檔名截圖一律 deny。被擋到就照提示改，不要繞。）

## 按清單測試的額外授權（只適用 `/test-checklist`）
上面的規則照樣適用，只多開放這兩項：
1. **後台唯讀**：在使用者已登入的後台查看遊戲商入口設定頁。可以點選單、查詢、翻頁；不儲存、不刪除、不匯出、不切換開關。條件：先執行 `scripts/checklist/host_check.py`，確認前後台主機名等於設定檔的值。
2. **試算表只讀**：在使用者已登入 Google 的瀏覽器，開啟設定檔列出的公版與使用者這次提供的表單，只讀。

這條流程的截圖放在該次資料夾的 `evidence/`；遊戲打不開或卡住時，照它的 SKILL 寫進結果，不用 `STUCK_RECOVERED`。它不用校正過的座標點擊，所以不比對 viewport；一樣不呼叫 `browser_resize`。
下注、讀其他報表、改設定、寫入表單、登記 Bug 尚未開放；`/test-game-brand` 的三個 mode 與既有四個 subagent 永遠不適用本節。

## 判準設計原則（寫閘門、判準、檢查器、批次腳本時套用）
每條＝原則；例為去識別化的真實失敗型態。

1. **通過樣本不驗證判準** — 驗證力來自反例，先問「哪個樣本能讓它變紅」。例：8/8 全過就宣告判準正確，但裡面沒有任何會讓它失敗的樣本。
2. **閘門要在壞的那一態證明** — 新增或修改閘門必須量到它在危險態真的拒絕，「我沒放寬」只是自述。例：只在正常局跑過，從沒在會誤下注的情境確認擋得住。
3. **偵測器要有正對照** — 沒有已知陽性，PASS 分不出「沒發生」與「我瞎了」；恆 false 的旗標長得跟嚴格的閘門一樣，每個布林訊號要記本次有沒有量到兩態。例：全庫零觸發，卻從沒用刻意植入的壞樣本確認它看得見。
4. **檢查器要 profile，不是放寬** — 守衛擋到自己時，以「原始威脅仍擋得住嗎」判斷該不該改；新規則先全庫乾跑逐支看判決變動。例：寬版新規則讓數十支誤報，才證偽「安全」的宣稱。
5. **保守失敗必須大聲** — 保守方向只有在失敗可見時才算對，閘門回 false 也不等於它分辨出原因（有共因就不得歸功）。例：過嚴的守衛悄悄跳過一批項目，結果檔看起來與全部成功一樣。
6. **有上限的走訪要回報截斷** — 有預算的掃描必須輸出有沒有被截斷，否則「沒找到」與「沒掃完」分不出來。例：節點掃描達上限即停，回報「無危險節點」。
7. **有紀錄不等於有覆蓋** — 不得用「結果檔裡有沒有這列」當剩餘工作的過濾條件，覆蓋看成功狀態。例：續跑只重跑查無的項目，失敗的列因此永遠不會被重跑。
8. **資金閘門用絕對區間，確認只認權威記錄** — 相對錨點會被延遲事件騙過；只看餘額訊號會兩個方向都被騙。例：遲到的授權扣款被讀成第二次扣款。
9. **結構化欄位只放觀測值** — 機器讀的欄位沒觀測就填 null，推測只進自由文字；裁決用獨立的三態欄，不寫在描述裡。`est_win` 是裁示允許的專用推估欄，不得回填 `win`。例：把推估的編號填進欄位，之後成為看起來正常的錯值。
10. **不得有用缺席定義的類別** — 「兩個標記都沒有」不是一個類別，可能是第三種未知型態，分類要有正面證據。例：兩種已知外殼標記皆缺，被判載入失敗，實為另一種外殼，整批可用項目差點放棄。
11. **靜止不代表完成** — 「值不再變」同時相容真的完成與根本沒動，須搭配正面事件。例：餘額停止變化即判結算完成，其實流程根本沒啟動。
12. **弱訊號會共用前提，驗證量不可恆等於通過值** — 多條訊號指向同一結論不等於多份證據；0==0、錨點沒命中、長度恰好不變都會讓檢查恆通過，要直接量事件本身。例：兩個來源比對一致，實際是同一塊記憶體；輸局兩邊都是 0 證明不了單位一致。
13. **全綠批次要說自己沒測到什麼** — 全數 PASS 零異常最易產生虛假信心；結論附未涵蓋範圍，並用對照組區分「真的壞」與「環境整體壞」。例：8/8 PASS 的報告同時列出未測的分支與未跑的對照組。
14. **判準矛盾就是模型錯了** — 判準給出矛盾結果時，退回原始畫面或資料重建機制，不要再疊判準。例：多個判準互相打架，加第四個只是把錯誤模型固化。
15. **散文規則復發要轉機械檢查** — 每換目標就重寫腳本，已修的缺陷會原樣復活；同一條規則復發兩次以上就轉成檢查器條目。例：同一個誤觸問題在新腳本再現，因為規則只存在於文字。

## Git commit 規範
- 🔴 **commit 訊息絕不加任何 Claude / AI 署名**（不加 `Co-Authored-By: Claude`、不加 `🤖 Generated with Claude Code`）。用 `/git-commit` skill 會自動遵守。
- **絕不 commit**：`reports/`、截圖、token、`.mcp.json`（含本機路徑）、`brands/<brand>.yaml`、`settings.local.json` — `.gitignore` 已擋，別用 `-f` 硬加。
- 含疑似密碼 / token / 本機路徑 / 帳號的改動，commit 前先提醒使用者。

## 環境安裝（重點坑）
完整跨平台步驟見 README「跨平台安裝」。最常踩的：
- **別 `sudo npx`** — 若 Node 用 nvm 裝，sudo 會重設 PATH 導致 `npx: command not found`。npx 用自己身分跑，讓工具自己跳 sudo 裝 apt。
- 中文站點要裝 **CJK 字型**（Debian/Ubuntu：`fonts-noto-cjk`），否則繁中變方塊。
- 改 `.mcp.json` 後要**重啟 Claude Code**。

## 操作慣例
- 開跑測試前**先確認已登入**（頁面還有「登入」鈕＝未登入，讀不到餘額就不能驗 PASS）。
- SPIN 後要**等中獎動畫結算完**再讀 `after_bal`（讀兩次一致才算；立即扣款的觀測另在點下注後、結算前讀一次 `immediate_bal`，見上方協定）；大廳錢包是快取，delta 以**遊戲內餘額**為準。
- canvas/iframe 遊戲沒有可選元素，SPIN 等按鈕用座標點 `page.mouse.click(x,y)`（`browser_run_code_unsafe`），`browser_click` 對 canvas 無效。
- 🔴 **測試產物一律歸位到 `report_dir/`，不准落在 repo 根**：`browser_take_screenshot` 的 `filename` 一律給**完整路徑** `report_dir/screenshots/<名稱>.png`（對帳頁截圖給 `report_dir/backoffice/`）。**裸檔名（如 `x.png`）會被寫到 MCP 的 cwd＝repo 根、到處散落**。無 report_dir 的一次性探測，截到暫存目錄或 calib_dir，也**不要落在 repo 根**。截圖、CSV、TSV、暫存 HTML 等所有中繼檔同理。（`reports/` 與根層影像已 gitignore，但仍要主動歸位，別靠 ignore 兜底。）（`/test-checklist` 另見「按清單測試的額外授權」）
