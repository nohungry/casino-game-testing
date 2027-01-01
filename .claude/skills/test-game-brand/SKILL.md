---
name: test-game-brand
description: 批次測試第三方電子遊戲平台的某個品牌。三個 mode：calibrate（探參數）/ run（批次跑+驗餘額+出報告）/ post（對帳）。這台電腦還沒有該品牌的校準檔時，run 會先自動校準再接著跑。唯一必填參數是品牌名；站點隱含於使用者已導航好的當前頁面（瀏覽器由 AI 開啟空白頁，使用者導航到站點並登入）。使用者建議停在品牌大廳；品牌內選款/進入遊戲由 AI 操作，同站內停錯品牌 AI 會宣告後自行切換；Skill 不跨站、不登入。
---

# test-game-brand

第三方電子遊戲平台**批次測試**。核心堅持：**品牌無預設、站點無預設、Skill 不跨站不登入** —— **瀏覽器由 AI 開啟（開場只開空白頁、不導航站點）**；使用者在該視窗導航到站點、登入、**建議停在該品牌遊戲大廳**，本 Skill 從當前頁接手；**品牌內選款/進入/退出遊戲由 AI 自行操作**（使用者不必自己開遊戲）。**同站內品牌切換可代勞**：當前分頁已是目標站點、只是停在別的品牌分類 → 先宣告「目前停在 X，我切到 <brand>」再點品牌頁籤切換；**不在目標站點／未登入／多個站點分頁分不清哪個是目標 → 停下請使用者放到對的頁面**，不要猜。

## 指令格式
```
/test-game-brand <mode> <brand> [flags]
  mode  : calibrate | run | post
  brand : 品牌 slug（小寫），對應 brands/<brand>.yaml
  flags : --range a-b  --resume-from gNNN  --dry-run
```
先判斷 `<mode>`，照對應段落做。`<brand>` 沒給就先問使用者，不要亂猜。

### 版本（`run`、`calibrate` 一開始就做，每次都做）
執行 `python3 scripts/check_version.py`，照 `CLAUDE.md`「操作慣例」的「每次開測，先看工具是不是最新的版本」做：不是最新，先問使用者要更新還是用現在的版本測，等他回答才往下；查不到就說一聲，往下做。

### 🔴 瀏覽器就緒（所有 mode 的 pre-flight；**post 只走步驟 1**，不找站點分頁、不比對 viewport，改為確認後台分頁存在，見 post mode；步驟 2–5 為 run / calibrate）
1. `browser_tabs list`：開啟／接上瀏覽器（本機 WSL 已實測：零分頁時呼叫即帶起 `about:blank` 視窗，使用者看得到、為滿版；Mac、第二台 Windows 未驗）。**開場／初次進站階段 AI 只開空白頁，不得導航到站點網址**（卡住復原回本次 run 已記下的 `lobby_url`、同站內品牌切換不在此限）。
2. 分支（窮盡）：
   - **全部分頁皆 `about:blank`** → 走步驟 3「停下等使用者」。
   - **有任何非 `about:blank` 分頁** → 交給各 mode 既有 step 判定（是否目標站點、多站分不清、不在目標站點就停下請使用者處理）。
3. 停下時請使用者：在**此視窗**導航到站點、登入、停在該品牌大廳、自行開好後台投注報表分頁；並明說「**看不到瀏覽器視窗請回報**」。這台電腦還沒有 `brands/<brand>.yaml` 時，一併請他確認視窗是滿版（第一次校準沒有基準可以比對）。（post mode 只需請使用者開好後台，見該 mode。）
4. 使用者回覆後：重新 `browser_tabs list`、選定站點分頁，再**重驗登入態**（頁面仍有「登入」鈕＝未登入）才往下。若回覆後仍全為 `about:blank`（例如他在自己另開的瀏覽器導航）→ 再停下說明「請在 AI 開的這個視窗導航」，不往下。跨站導航與登入永不代勞。
5. **站點分頁確定後（所有走 run / calibrate 的分支都做）**：「有非 `about:blank` 分頁」分支是在各 mode 確認站點／大廳分頁之後、抓清單／挑 sample 之前做（run 的步驟 2 末、calibrate 的步驟 1 開頭接著做本步驟 5）。用 `browser_evaluate` 讀 `window.innerWidth/innerHeight` 並記錄。`browser_resize` 被 hook 擋，AI 不調整視窗；頁面內無法判斷視窗是否真的滿版，只做比對：
   - **run** 且有品牌 yaml → 比對 `spin.viewport`。不一致（yaml 沒有記也算）→ 停下，告知「現在 WxH／yaml WxH」，問使用者要把視窗調回原本的大小，還是照現在的大小重新校準（會取代這台電腦原本的 `brands/<brand>.yaml`）。調回後重讀一次再比對；選重新校準就先做 calibrate mode，再接著 run。
   - **calibrate** 且已有 yaml 但不一致 → 不 fail-fast：大聲告知「現在 WxH／yaml WxH」，請使用者確認目前視窗為滿版，再照 calibrate 步驟 1 問是否覆蓋續校準（重新 calibrate 本來就是為了更新 viewport 基準）。
   - **無 yaml（首次 calibrate，包含 run 自動先校準）→ 明確標「無基準、未比對」**，把讀到的 WxH 告知使用者。步驟 3 已經請他確認滿版的，直接往下；一開始就停在站點、沒有經過步驟 3 的，請他確認視窗為滿版後才往下。

---

## Mode: `run`

**前提**：使用者已登入、已停在該品牌的**遊戲列表頁（大廳）**，且已完成上方「瀏覽器就緒」（含步驟 5：viewport 與 yaml `spin.viewport` 比對一致；座標靠 viewport 一致，視窗大小由 MCP config 決定，過程中不改視窗大小）。
- 🔴 **雙分頁 pre-flight**：開跑前用 `browser_tabs list` 確認**同時存在**「站點品牌大廳分頁」與「後台投注報表分頁」。缺後台 → 提醒使用者先開好（提醒不硬擋 run，但講明之後 post 對帳一定要有）；兩分頁都在就記下各自 index，**跑批全程不碰後台分頁**。
- 🔴 **確認該品牌遊戲錢包已有餘額**（不只是登入）：很多第三方電子品牌有**獨立遊戲錢包**，要先從主錢包轉帳進去才能下注。沒轉錢的症狀＝遊戲內餘額 0／下注點了不登錄／後台 0 筆。餘額為 0 就停下請使用者先儲值，不要硬跑（會整批下注未成立，標 BET_UNCONFIRMED／BET_NOT_PLACED）。實際驗證由下方「canary 先行」步驟做，不必只憑口頭提醒。

### 1. 載入並驗證 brand 參數
- 讀 `brands/<brand>.yaml`。不存在 → 告訴使用者「這台電腦還沒有 <brand> 的校準檔，先校準再接著測」，照下方 calibrate mode 做完、寫好檔案，再從本 mode 步驟 2 往下。不用請使用者另外下 calibrate 指令，也不要從別台電腦複製（座標只適用那台電腦的畫面）。🔴 這份 yaml 是**本機快取**：機制類欄位可沿用；座標、注額、等待時間只當提示，交給 runner 現場驗證（欄位性質見 `brands/_schema.yaml`）。
- `_calibration_gaps` 非空 → 停下，列出缺的欄位請使用者補，**不要硬跑**（防 default 偷渡）。

### 2. 確認品牌頁 + 記下 lobby_url
- 用 `browser_evaluate` 讀 `location.href` 與頁面現況。
- **同站停錯品牌 → 自行修正**：當前頁是目標站點的遊戲列表、只是選著別的品牌分類 → 宣告「目前停在 X，我切到 <brand>」，點站內品牌頁籤切過去，再記 `lobby_url`。
- **跨線問題 → 停下**：還在登入頁/後台/不是目標站點/多站分頁分不清 → 提示使用者放到對的頁面後再跑。**Skill 不跨站導航、不登入。**
- 確認停在目標品牌列表頁後，記當前 URL 為 `lobby_url`。
- 接著做上方「瀏覽器就緒」步驟 5（讀 viewport 比對 yaml，不一致就停下問使用者）。
- **決定這次怎麼下注（`stake_mode`），任何下注前（canary 與批次以前）定下來**（步驟 1 自動校準試下的那一注固定是最低注，不算在「任何下注前」內）：讀 `location.hostname`，執行 `python3 scripts/pick_stakes.py environment --host <主機名>`，看輸出的 `stake_mode`：
  - `sample`＝測試環境：**每次開跑前問使用者**這次用哪一種——抽測（`sample`，建議：每款遊戲抽幾種投注額，全部遊戲合起來每一種都要下過）或只下最低注（`lowest`：較高的投注額不會測到）。
  - `lowest`＝沒有測試標記：只下最低的投注額，不問，也不得改成 `sample`。
  - 使用者說這次是模擬正式環境、或這次測捕魚（一場記一列，看不出下的是哪一種）→ 不管程式的結果，一律 `lowest`，不問。
  - 其他不問的情況：使用者的指令或這次對話已經說了用哪一種（照他說的；非測試站仍只能 `lowest`）；接著跑上次中斷的 run（步驟 4，沿用原本 `run-meta.json` 的 `stake_mode`；原本沒寫的，問使用者上次用哪一種，補寫後再續跑，不自己判斷；要換另一種就開新的 run 資料夾）；`--dry-run` 不下注（照程式輸出的值寫）。
  開跑前告訴使用者這次用哪一種。規則見 `CLAUDE.md`「注額規則」。

### 3. 抓遊戲清單
- 用 `browser_snapshot` 或 `browser_evaluate`，依 `launch.selector_pattern` 抓出當前頁所有遊戲（名稱 + 出現順序）。
- 建立清單：`idx`(從 1 起的**清單序**；寫進 games.jsonl 時存成 `list_idx`，games.jsonl 自己的 `idx` 是**執行序**，見 `docs/games-jsonl-schema.md`)、`name`、`nth`(同名第幾個)、`code`(遊戲代碼，能從卡片圖檔路徑/啟動參數抓到就記——它是對帳與報告的可靠 join 鍵；抓不到留 null)。
- 套用 `--range a-b`（只留清單序 `list_idx` 為 a..b 的款）與 `--resume-from gNNN`（NNN 指清單序 `list_idx`，從該款起續跑；與截圖檔名的 `g{idx}` 執行序不同）。
- 把抓到的清單與總數回報給使用者確認數量合理。

### 4. 建報告資料夾
- `reports/<brand>-<YYYYMMDD-HHMM>/`，內含 `screenshots/`。
- 時間戳用 `date +%Y%m%d-%H%M`（Bash 取，不要自己編）。
- **使用者說要接著跑上次中斷的**：沿用上次的資料夾，不開新的，也不改 `run-meta.json` 已經有的欄位。`stake_mode` 原本沒寫的，問使用者上次用哪一種，補寫後再續跑，不自己判斷；要換另一種就開新的 run 資料夾。🔴 上次可能有一注下了、還沒有記就中斷，直接重下會重複下注。派批以前先打開一款遊戲讀餘額（代替步驟 5，不另外下注），跟 `games.jsonl` 最後一次讀到的 `after_bal` 比：
  - 相同 → 沒有漏記。還沒有列的遊戲、使用者指定的注數還沒下滿的，照步驟 6 接著派；抽到的投注額只下了一部分的，步驟 6.6 會列出來補下。
  - 不同 → 先查遊戲內投注紀錄／後台注單。有這一注就補一列，再接著派：`bet`、`win`、`spin_time` 照紀錄，`before_bal`、`after_bal` 是剛才比的那兩個餘額，`bet_record_seen` 寫 `true`、`bet_debited` 寫 `null`，`note` 寫「中斷後照投注紀錄補記」；`screenshots` 必填，照下一條「中斷後補記的截圖」（沒有截圖不計入通過、也不算全綠）。查不到就把兩個餘額告訴使用者，由他決定要不要接著跑。
  - **中斷後補記的截圖**：優先截遊戲內投注紀錄；只查得到後台注單時也存到 `report_dir/screenshots/`（這是該列的下注證據，不是 post 對帳頁，不放 `backoffice/`），畫面只留該筆、不帶到別的會員或帳號；`screenshots` 列純檔名。檔名：單款 runner 的列與手補列用 `g{idx}-record.png`；經 `append_batch.py` 併入的補列用 `L{list_idx}-{YYYYMMDD-HHMMSS}-record.png`（`idx` 到 append 寫入時才決定）。
- 🔴 **每段開跑前先跑 `python3 scripts/init_run_meta.py --report-dir <report_dir> --flow-kind <spin|live|fishing|other> [--extra '{"brand":…,"lobby_url":…,"stake_mode":…,…}'] [--game <預定要測的款或桌名>]…`**：它寫入 `"schema_version": 2` 與 `flow_kind`（型態分流鍵，必填、無預設、不從遊戲名推定；電子＝`spin`、真人＝`live`、捕魚＝`fishing`、sports／lottery／單注等其餘分類＝`other`，一律從嚴）。已存在的 run-meta 只補缺的鍵、值衝突即報錯（不覆蓋）。沒有這一步（run-meta 缺或沒有 `schema_version`），驗證器與三支產生器一律致命、整份報告紅、不算全綠；只有一種格式，沒有舊格式可降級。**每日單款／單桌段一律帶 `--game <款名或桌名>`**（一段只測 1 款或 1 桌就一個 `--game`）：它寫出預定清單 `full-game-list.json`（`{"games":[{"idx":1,"name":…,"nth":0,"source":"init_run_meta"}]}`，`idx` 從 1 起；清單只能由 init 寫，不得手改、覆寫、刪除或換成不可列舉檔），同時在 run-meta 寫錨點 `planned_games`（名稱依序）。報告看到錨點就視為預定清單：清單與錨點對不上＝擋綠（`plan_shape`），`partial_confirmed` 一律無效，`planned_list_idx` 被忽略（不能用它把預定項排除）。該段所有列的 `list_idx` 都帶 1（同一款多輪共用同一個 `list_idx`）；預定的款／桌沒跑到、或沒給清單，報告都不算全綠。init 對「已有結果列且缺 run-meta／缺版本」的目錄、以及「已有結果列且尚無清單時帶 `--game`」一律拒絕（exit 2）：請開新目錄；段中重跑同一條 init（run-meta 與清單都已寫好、內容相同）是冪等 rc 0。**預定清單帶名稱比對**：報告會逐列比對該預定項目的名稱（去頭尾空白逐字）；預定 A 實跑 B（含捕魚進不去改跑電子替補）一律不綠，報告列出預定名與實際名。型態由編排層在這裡決定，runner 不自報；捕魚段若某列實為替補的電子款，由該列覆寫 `flow_kind=spin` 並在 `note` 註明替補。欄位定義見 `docs/games-jsonl-schema.md`。
- 其餘欄位寫進同一個 `run-meta.json`（可用上面的 `--extra`）：brand、lobby_url、`stake_mode`（步驟 2 決定的 `sample` 或 `lowest`；沒有寫或寫錯，報告不算全綠）、range、總款數、batch size、起始時間（`schema_version: 2` 由上一步寫入；缺欄＝致命、不算全綠）。批次工具 `make_batch`／`append_batch` 只服務 `spin`：run 或列的 `flow_kind` 是 `live`／`fishing`／`other`（或 v2 缺 `flow_kind`）一律退出 2、不寫任何檔——真人／捕魚／other 不走批次工具。⚠ 捕魚對帳 `rounds_mismatch`（一場一列對多張後台單）是已知口徑缺口，不是供應商缺陷，勿誤判。
- 🔴 **預定範圍 `planned_list_idx`（覆蓋判定用）**＝預定要跑的清單序（使用者指定，或依使用者指令由 AI 挑出）。**寫入時點是「範圍確定、開跑前」**，不一定是建資料夾當下：
  - 使用者明確指定（只跑 1 款、抽樣 N 款、`--range`、`--resume-from K`＝K 到清單尾）→ 建資料夾時就能寫；
  - 使用者只說數量、由 AI 自挑款（例：「電子跑 1 款 10 輪」）→ **挑完、派批／開跑前**才把挑出的清單序寫進 `planned_list_idx`；
  - `planned_source` 一律寫使用者原話（字串，如「電子跑 1 款 10 輪」）。使用者沒指定、要跑整份清單 → 不寫這兩欄（＝預期為全清單）。日常 SOP 已指定範圍者不再追問。
  - **換款**（載入失敗等需換另一款）：原款**必須留一列失敗紀錄**（runner 本來就寫 `LOAD_FAIL` 等，不得刪列）；替代款的清單序**追加**進 `planned_list_idx`。`planned_list_idx` **只能追加、不能刪除**。
  - **canary**（step 5，編排層自己跑第一款）的注單不寫進 `games.jsonl`，所以 canary 那款不算已跑、也不算 planned；若它同時是預定要跑的款，仍要在正式批次跑一次。
  - 不可列舉清單（見下）不需要寫 planned（不參與判定）。**捕魚、真人是否可列舉，依該站清單檔而定**（清單檔是不可列舉標記檔就走不可列舉，否則照一般清單）。
  欄位定義見 `docs/games-jsonl-schema.md`「run-meta 欄位」。
- 🔴 **把 step 3 抓到的完整清單（含 range 外的全部）寫成 `report_dir/full-game-list.json`**：`{"games":[{"idx":1,"name":"…","nth":0,"code":"…"},…]}`。**step 3 抓到的清單項一律不得帶 `source` 鍵**（`source` 是 init 預定清單專用的標記，帶了會被當成預定清單、套用嚴格規則）。🔴 **已用 `init_run_meta.py --game` 寫過預定清單的段（清單項帶 `"source":"init_run_meta"`）不得再寫或覆寫 `full-game-list.json`**——預定清單只能由 init 寫，手改或覆寫會讓名稱比對失效（部分項沒標記、標記拼錯都直接擋綠）。qa-report 的「代碼」欄與對帳的 join 都靠它；不寫這檔，代碼欄會退化成純序號。**例外**：真人等不可列舉型態，清單檔改寫成帶標記的不可列舉檔（`games` 缺或為空 ＋ `source:"unenumerable"`／`enumerable:false`／`unenumerable:true` 任一，見 step 7）；其餘型態清單必須非空、每項有互不重複的整數 `idx`，否則擋全綠。
- 🕒 **嵌校準時間（供 qa-report 呈現「校準 vs 執行」）**：找該品牌最近一個 `reports/<brand>-calib-*/calib-meta.json`，把它整包塞進 run-meta 的 `calibration` 欄（保留 `source`）。找不到就略過此欄（報告會顯示「—」，不阻擋）。範例：
  `run-meta.json` 內 `"calibration": {"started_at":...,"ended_at":...,"seconds":...,"viewport":[W,H],"source":"measured"}`。

### 5. 🐤 canary 先行（切批前，編排層自己跑第一款）
- 派批前，編排層先自己開**大廳第一款**（用該款當下最低注、下 1 注）驗四件事：**遊戲錢包有錢**（餘額非 0）、**遊戲開啟方式**（新分頁或同頁 iframe）、**餘額讀法**（DOM 文字或 canvas 截圖判讀、在畫面哪個位置）、**下注成立可驗**（點下注後餘額先扣款，或遊戲內投注紀錄／注單多一筆，擇一）。
- `sample` 時順便看這款遊戲最高的投注額：餘額沒有比它多，就告訴使用者要儲值到比它多，不用停下來等；到最後沒有一款遊戲下得了的，報告不算全綠。
- canary 失敗＝錢包 0 → 停下請使用者儲值/轉帳，**不派批**。其餘三項的觀察寫進派批 prompt，讓每個 batch-runner 起跑就有現場情報。
- canary 產生的注單（剛校準過的話，還有校準時試下的那一注），post 對帳時會多出現在後台 → 列 `extra_in_bo` 並註明「canary」或「校準」，不是漏帳。
- 測完關閉 canary 遊戲分頁回大廳，再開始切批。

### 6. 切批 + 派發 game-batch-runner
- **先看 `stake_mode`，兩種的記錄方式不同**：
  - `lowest`：每款遊戲下一注、記一列。可以用臨時批次腳本與批次工具（`make_batch`／`append_batch`，見下）。
  - `sample`：一款遊戲下好幾種投注額，**一注記一列**（同一個 `list_idx`，`round` 1、2、3…），一律由 `game-batch-runner` 逐注下。批次工具一款遊戲只記一列，不適用，會退出 2。
  - 使用者指定輪數（一款遊戲下好幾注）時，派批帶 `rounds_per_game`；兩種都是一注記一列、不用批次工具。`sample` 先把抽到的每一種各下一輪，剩下的輪數從最低的再輪一次；抽到的種類比指定的輪數多時，照抽到的下完；開跑前先告訴使用者可能會多下幾輪。
- 依 `batch.size`（預設 8）把清單切成數批；`sample` 每款遊戲要下好幾注，一批的遊戲數減半。
- 對每批，用 **Agent 工具 spawn `game-batch-runner`**（subagent_type: `game-batch-runner`），prompt 帶入：完整 `brand_params`、`lobby_url`、該批 `games`、`report_dir` 絕對路徑、`flags`、**`expected_start_balance`**（上一批回報的結束餘額；首批＝canary 後餘額）——runner 開批第一款讀到的 before 若明顯偏離（>1 個注額），note 記「疑前批晚結算入帳/錢包同步」供對帳留意，不擋跑。`sample` 另外帶 **`games_left`**（還沒輪到的遊戲有幾款，包含這一批的）：第一批是這次要跑的遊戲數，之後用上一批回報的。
- `batch.parallel_batches==1`（預設）：**一批跑完再下一批**（共用同一個瀏覽器分頁，不能並行搶滑鼠/座標）。>1 時才考慮多分頁並行（目前保守，先序列）。
- 每個 batch-runner 自己 append `games.jsonl`；你收集它的回報。
- 🔴 **臨時批次腳本開跑前先跑缺陷檢查器**：為某家供應商臨時寫（或改寫）瀏覽器批次腳本時，每次重寫後、開跑前先 `python3 scripts/known_defects_check.py <腳本>`（下注用的腳本走預設 `--profile run`）；**退出碼非 0 不得開跑**——1＝有規則 FAIL，修腳本；3＝規則全部 NOT_EVALUATED（沒有任何可評估的程式碼形狀，不是通過），要先說明為什麼沒評估到。規則只認特定拼法，PASS 不保證沒有缺陷，見 `docs/known-defects-check.md`。腳本必須回傳的欄位與流程骨架見 `docs/batch-script-skeleton.md`，結果用 `scripts/batch/append_batch.py` 併入 games.jsonl。批次工具適用範圍：電子、一款一輪、有餘額可驗；真人、捕魚、抽測投注額（`stake_mode` 是 `sample`）不適用。append 被拒收或批次回傳遺失時，不要直接重跑 make_batch（那批款可能已下注），出過批但沒有結果列的款會 🔴 列出、不會自動回來，make_batch 照常出新的待跑款。

### 6.5 收尾重試一輪（只自動重跑 LOAD_FAIL）
- 🔴 **自動重跑由 `scripts/batch/make_batch.py` 依出批帳本執行**（run 目錄 `make_batch.state.json` 的 `issued_list_idx`、`issued_count`，只增不減）：待跑＝清單內從未出過批的款；一款被自動排回批次 ⇔ ① 出過批且結果檔有它的列、② 該款所有列的狀態都是 `LOAD_FAIL`（最後一列也是）、③ 該款每一列的參考標記都是「列上未見下注跡象（僅供參考）」、④ 帳本記的出批次數 < 2（自動重試上限 1，數帳本不數結果列；`--rerun` 指定的出批也計次）。批次組成：待跑款優先，自動重跑款在後，合計佔 `-n`；`--rerun` 指定款附在本批後面不佔 `-n`。**`BET_NOT_PLACED` 不自動重跑**（它是點過下注之後才判，扣款可能延後入帳，重跑會重複下注）：列在「不自動重跑的非通過款」並註明原因，如需重跑由使用者以 `--rerun` 指定。「自動重跑」只代表結果檔那幾列上未見下注跡象，**不代表確定沒下注**：參考標記不是資金閘門。**出過批但結果檔沒有列的款（回傳遺失，可能已下注）永不自動回來**，每次都 🔴 列出，只能由使用者以 `--rerun <款號,...>` 指定（已是通過類的款與清單外款號會被拒收）；列上有跡象、已達上限、狀態不在範圍的款列在「不自動重跑的非通過款」並附原因。**編排層（AI）不得自行帶 `--rerun`，款號只能來自使用者的明確指定**；新建 run 目錄（已寫 run-meta）後的**第一次** `make_batch` 要帶 `--first-batch`（只在那一次帶，之後不得再帶；與 `--rerun` 不同，不需使用者指定；帳本已存在或結果檔有列時帶它會退出 2）。**舊格式列不會自動重跑**：歷史腳本在 `LOAD_FAIL` 列上寫死的 `retries`、`rounds_attempted` 等可能代表下注回合；新腳本的 `LOAD_FAIL` 列只回身分、狀態、說明（見 `docs/batch-script-skeleton.md`）。🔴 不要手動刪除、還原或編輯 `make_batch.state.json`；需要重來就開新的 run 目錄。
- 🔴 `STUCK_RECOVERED` **不自動重試**：卡住重開時可能已扣款，重試＝可能重複下注（它的狀態不在自動重跑範圍）。列清單由人決定（重試前先查遊戲內投注紀錄／後台注單），只能由使用者以 `--rerun` 指定。
- 自動重跑與 `--rerun` 重跑同樣由 append 寫 `retest_of`／`PASS_ON_RETEST`（兩條路徑相同）。
- 重試的結果在 games.jsonl **補一行新紀錄**：批次路徑由 `scripts/batch/append_batch.py` 寫入，新 `idx`（檔內最大值＋1）、同 `list_idx`，**status 照重試時的觀測寫**（不預設成重測類）；使用者以 `--rerun` 指定的重跑：上一次是非通過類且本列不是乾淨 `PASS` 時，append 寫 **`retest_of`＝該款上一次的 idx**；重試成功（觀測為乾淨 `PASS`）時 append 將 status 改寫為 `PASS_ON_RETEST` 並寫 `retest_of`（驗證器規定帶 `retest_of` 的列不得是乾淨 `PASS`）；證據不足被降級的列照降級後的 status 寫。重試時要重新觀測 `bet_debited`、`bet_record_seen`，不得沿用原列的值；不得用巢狀 `retest` 物件。非批次路徑手補列同樣用重測類（`PASS_ON_RETEST` 等，屬通過類，必填 `retest_of` 並帶齊證據欄，見 `docs/games-jsonl-schema.md` 的 `bet_evidence`）；照投注紀錄／注單補的列，截圖照「中斷後補記的截圖」那條規則。統計與覆蓋率「同款取最後一次」（由 `retest_of` 決定；沒有 `retest_of` 的同款重複執行取 `idx` 最大那一行，一輪一行則逐輪取最後一行再取最差），餘額鏈全部列都算。仍失敗 → 照觀測再補一列（帶 `retest_of`），summary 註明「已重試 1 次」；欄位規格見 `docs/games-jsonl-schema.md`。
- `BET_UNCONFIRMED` **不自動重試**（狀態不在自動重跑範圍，只能由使用者以 `--rerun` 指定，見上）；若人工或之後決定重試 `BET_UNCONFIRMED`，**重試前必須先查遊戲內投注紀錄／後台注單**（那一注可能已成立，直接再下注會重複下注），已有紀錄就補觀測而非重下（多半是環境未開放下注、重試昂貴），summary 建議人工/開發確認即可。
- **抽測投注額（`stake_mode` 是 `sample`）不走批次帳本**：全部遊戲跑完後，`LOAD_FAIL` 的遊戲由編排層再派一次 `game-batch-runner`（只再一次）。第一注的列帶 `retest_of`、`round` 跟原列相同，通過標 `PASS_ON_RETEST`；後面幾種投注額的 `round` 接著往下編。其他狀態同樣不自動重試。

### 6.6 每一種投注額都下過了嗎（只有 `stake_mode` 是 `sample` 時；`--dry-run` 不下注，不用做）
全部遊戲（含上一步的重試）跑完後，執行 `python3 scripts/pick_stakes.py status --report-dir <report_dir>`。退出碼 0＝都下過了。退出碼 1＝照輸出的分類處理，處理完再執行一次；同一種投注額只補一次，還是沒下成就留著，報告會列出來、不算全綠。
- `to_bet`（抽到了還沒下）、`never_bet`（沒有一款遊戲下過）：派 `game-batch-runner` 回列出的那款遊戲補下，prompt 帶 `stakes`（要補的那幾種）。
- `undrawn`（下過注但沒有抽過，多半是投注額沒有讀完整）：派 `game-batch-runner` 回那款遊戲重讀一次投注額，再抽、補下，`games_left` 給 1。
- 🔴 `not_passed`（下了但沒有通過）：**不可以直接再下**，那一注可能已經成立。照 6.5 先查遊戲內投注紀錄／後台注單，列給使用者決定。使用者決定重下的，補的那一列帶 `retest_of`，`round` 跟原列相同，通過標 `PASS_ON_RETEST`。
- 🔴 `amount_unclear`（標了通過，但餘額的變化跟寫的投注額對不上，多半是投注額沒有調成功）：**也不可以直接再下**。查遊戲內投注紀錄／後台注單，那一注是下了多少、贏了多少，照紀錄改正那一列的 `bet`、`win`，再執行一次；改成別的金額的，原本那一種會回到 `to_bet`。紀錄跟寫的一樣、還是對不上的，列給使用者決定。
- `over_balance`（餘額不夠沒有下）：別的遊戲下過同一種的，只列給使用者看，不影響全綠。沒有一款遊戲下過的，請使用者儲值，再派 `game-batch-runner` 回那款遊戲補下，prompt 帶 `stakes`；不儲值就留著，報告不算全綠。`status` 看的是紀錄裡讀到的餘額，不知道已經儲值。
- `removed`（重列投注額時拿掉的）：只列給使用者看，不自己補下。

### 7. 彙整報告（腳本產出，不手刻）
- 🕒 先用 Bash `date '+%Y-%m-%d %H:%M:%S'` 把 **`ended_at`** 寫回 `run-meta.json`（qa-report 執行耗時的 fallback 來源）。
- 跑 **`uv run .claude/skills/test-game-brand/gen_run_artifacts.py <report_dir>`**（無 uv 退 `python3`）：從 `games.jsonl` 確定性產出 `run-summary.md` + `games.csv`（含注單號/後台遊戲名欄；run 完注單號（bo_betid）空白屬正常，post 釘回後重跑即帶入）。**不要手刻這兩份**——數字要可被人工核對。
- 🔴 腳本開頭會跑 games.jsonl 格式驗證（`scripts/validate_games_jsonl.py`，可單獨執行）：有錯 → run-summary 頂端亮紅、JSON `all_green` 為 false、`schema_errors` 為錯誤數；run-meta 缺或沒有 `schema_version`（含舊資料）＝致命（`schema_rc` 為 2）、頂端亮紅、不算全綠，沒有降級提醒。看到紅字要先修 games.jsonl 再重產，不得略過。截圖證據的紅字只能補列當時已存下的圖；當時沒存就維持不通過，不得拿別款、別列或事後重截的圖頂替。
- 🔴 **覆蓋擋綠的處理（只有 SKILL 編排層做，產生器與 subagent 不問人）**：腳本輸出 JSON 的 `coverage_blocks` 為 true（run-summary 頂端紅字「不算全綠」）時，先看 `coverage_reason_codes`（每條 `{code, kind, text}`）：
  - **全部 `kind=="confirmable"`** 才停下來問測試人員。`confirmable` 有六種，**確認欄位寫對就一定放行**：
    - `missing`（有缺款）、`zero_ran`（預定範圍內實跑 0 款）、`unplaced_rows`（有列缺 `list_idx`）：把缺的 `list_idx` 與偵測到的問題列給測試人員看，問「是否刻意只跑部分」（**帶 `"source":"init_run_meta"` 標記的預定清單不走這個流程**：它不接受確認放行，缺款／替補一律照實不綠，寫了 `partial_confirmed` 也會被忽略）；確認後寫 `partial_confirmed`＝`{"missing_list_idx":[…實際缺的整數，須與腳本列出的完全相同…],"note":"…"}`（已寫但數字對不上＝未確認，要重問）；
    - `no_list`（無清單檔）：問是否確認本次沒有清單（清單依據＝當下站點→遊戲商→當下遊戲列表）；確認後寫 `{"no_list":true,"note":"…"}`；
    - `empty_list`（清單檔是空的、無不可列舉標記）、`list_idx_bad`（清單項 idx 缺／壞／重複，含只有 `run_idx`／`lobby_idx` 的情況）：說明偵測到的問題（照腳本原因文字，含偵測到的欄名，以及「清單有效 idx N 項、其中已跑 X 項」這組數字——要讓測試人員知道確認後連同未跑的有效款一併放行），問「**是否確認本次清單不可用**」；確認後寫 `{"list_unusable":"<當前原因碼>","note":"…"}`，值必須**等於當前原因碼**（`"empty_list"` 或 `"list_idx_bad"`），對不上＝未確認，要重問。`no_list` 對這兩種不適用。
    **有寫 `planned_list_idx` 時，無清單／空清單／清單 idx 有誤也照樣比對 planned：指定範圍沒跑滿會另有一條 `missing`、`zero_ran` 或 `unplaced_rows`原因，須兩條各自確認（清單那條＋`missing_list_idx`）都寫才放行。**
    **未確認就維持非全綠**，不得自行寫入任何確認欄位。確認寫入後再重產。
  - **只要有任一條 `kind=="data_fix"`**（`planned_not_subset`、`planned_shape`、`name_mismatch`（預定名與列名不符）、`plan_unbound_rows`（有列沒歸到預定項）、`plan_shape`（預定清單標記形狀錯）、`partial_confirmed_shape`（含 `list_unusable` 不是字串）、`bad_idx_rows`（games 有 `idx` 非整數的列）、`unenumerable_no_rows`）→ **不要問人、不要寫任何確認欄位**，直接回報「需修正資料」並列出每條原因文字，修好資料再重產。
  - 清單項一律以 **`idx` 欄**存清單序（`run_idx`／`lobby_idx` 不當別名；偵測到時原因文字會點名欄名）。
  - 真人等**不可列舉**型態：`full-game-list.json` 寫成不可列舉標記檔——`games` 缺或為空，並帶任一標記：`"source":"unenumerable"`、`"enumerable":false`、`"unenumerable":true`（例：`{"source":"unenumerable","note":"…","games":[]}`）；**已用 `init --game` 寫過預定清單的段（run-meta 有 `planned_games`）不得改寫成不可列舉標記檔，也不得刪除清單**（會被擋為 `plan_shape`）；覆蓋以 post 對帳為準，腳本顯示「不可列舉（以對帳為準）」、不擋全綠、**不用停下來問人**（但一列測試紀錄都沒有仍非全綠）。沒有標記的空清單走上面的 `empty_list`。
  開跑時已指定範圍且實跑＝預定範圍 → 腳本直接放行並提示「依指定範圍只跑 M/N 款」，不用問。
- 🔴 **兩版報告都產**：彙整完成後，依 `/qa-report` 流程**只派一次** `qa-report-writer`（`variant=full`，草擬一次 `qa-report-input.json` 並產完整版）；精簡版**不再派 writer**（兩次草擬會互相覆蓋同一份輸入檔），由編排層直接用同一份輸入跑 `uv run .claude/skills/qa-report/gen_qa_report.py "<report_dir>" --input "<report_dir>/qa-report-input.json" --reviewer "<reviewer>" --variant simple`（無 uv 用 `python3`）。兩版：完整版 `qa-report.html` 與精簡核對版 `qa-report-simple.html` 兩份都要有；單獨手動叫 `/qa-report` 且不指定版型時只產完整版。
- 腳本輸出的 JSON（各 status 計數、PASS 總 delta）拿來回報使用者；🔴 明確標示「乾淨通過」數（腳本 JSON `clean_pass`；附條件通過 `conditional_pass`、非通過 `fail`、未知 `unknown`、缺截圖 `missing_shot`（款數；缺截圖的列數是 `missing_shot_rows`）另列，`clean_pass`＋`conditional_pass`＋`missing_shot`＋`fail`＋`unknown`＝總款數；`all_green` 為 false 不得說全綠）＝ 下注成立（立即扣款或投注紀錄多一筆）且結算算術成立（`win` 讀不到時以推估標記）的款數，**不是只 click 成功的款數**。既有 `run-meta.json` 其他欄不動。
- 完成訊息也要寫投注額測到哪裡：照 `run-summary.md` 開頭的那幾句（可以選的有幾種、下過幾種、哪些沒下；只下最低注時照抄「看不出是不是最低注」那一句與幾列不比，不要寫成已確認只下最低注）。

### run mode 驗收（Test 2）
歷史驗收基準（含具體品牌/數值）見 `docs/acceptance-fixtures.md`——具體值屬歷史紀錄、非預設，勿當校準參數用。

---

## Mode: `calibrate`

**前提**：使用者已登入、已停在該品牌的**遊戲列表頁（大廳）**（同站停錯品牌時 AI 宣告後自行切換，同 run mode 規則），且已完成上方「瀏覽器就緒」（由 `run` 自動帶起時也一樣；首次 calibrate 無 yaml 基準，viewport **未比對**，僅記錄 WxH 並請使用者確認為滿版；已有 yaml 但 viewport 不一致時**不 fail-fast**，告知兩邊 WxH、請使用者確認滿版後問是否覆蓋續校準；calibrate 只讀當下 viewport，run 時要一致，所以校準當下就要是日後跑批的視窗狀態）。**sample 遊戲由 AI 自行挑選進入**：預設挑**大廳第一款**，點開等載入完成；載入失敗（卡 loading 超過 ~60s）自動換下一款，並把換款原因記進 calib-meta。使用者不必自己開遊戲。
**什麼時候問使用者**：AI 自動探測，並用最低注試下一注。用這一注驗證過的欄位直接寫檔，不用再問；只有探不到、或沒有驗證到的才截圖問使用者。探不到的進 `_calibration_gaps`，不用 default 偷渡。

### 1. 準備
- 先依 run 步驟 2 的規則確認停在目標品牌大廳，再做上方「瀏覽器就緒」步驟 5（讀 viewport；無 yaml＝無基準未比對）。
- 若 `brands/<brand>.yaml` 已存在 → 提示會覆蓋，先問使用者要不要續校準（viewport 與 yaml 不一致時一併告知兩邊 WxH，並請使用者確認目前為滿版）。`run` 比對不一致時已經答應重新校準的，不用再問一次。
- 建 `reports/<brand>-calib-<YYYYMMDD-HHMM>/` 放探測截圖（時間戳用 `date` 取）。
- 🕒 **記校準起點（fallback 用）**：用 Bash `date '+%Y-%m-%d %H:%M:%S'` 取 `calib_started_at`。校準時間的**主真源是 calibrator 回傳的 `timing`**（步驟 4），這份自記值只在它缺漏時當備援。

### 2. 派發 brand-calibrator 探測
- spawn `brand-calibrator`（subagent_type: `brand-calibrator`），給 `brand`、`calib_dir`、**大廳現況**（lobby_url、大廳分頁 index）。
- calibrator **自行從大廳挑第一款遊戲點開當 sample**（開新分頁或同頁 iframe 依站點現場判斷），載入失敗自動換下一款並記錄。
- 它回傳：`draft_yaml`、`field_confidence`、`needs_confirm`、`calibration_gaps`、`screenshots`、`sample_game`（實際用了哪款、是否換過款）。

### 3. 🔴 只問沒有驗證到的
- `needs_confirm` 與 `calibration_gaps` 都是空的 → 不用問，直接做步驟 4。先看一次 `field_confidence`：`spin.xy` 與 `balance` 不是 high 的話，就算 calibrator 沒有列，也要問。
- 有列出的，逐一**呈現給使用者**，附上對應截圖路徑：
  - **spin.xy**：顯示候選座標與標注截圖，問使用者「SPIN 是否在這？」。
  - **balance 讀法**：說明是文字讀到還是要靠截圖視覺判讀，給 balance-region 截圖確認金額格式對不對。
  - 其他列出的欄位也一併確認。
- 用 AskUserQuestion 或直接提問；使用者更正的值覆蓋 draft。

### 4. 寫入 yaml
- 驗證過的與使用者確認的值寫 `brands/<brand>.yaml`（符合 `_schema.yaml` 結構）。
- 仍未確定的欄位 → 留在 `_calibration_gaps`（**非空代表此 yaml 還不能 run**，明確告知使用者要補哪些才能跑 run）。
- 🕒 **產 calib-meta.json（時間單一真源＝calibrator 回傳的 `timing`）**：起訖優先取 calibrator 回傳的 `timing.started_at/ended_at`；calibrator 沒回傳才用步驟 1 自記的 `calib_started_at` ＋ 當下 `date` 當備援。在 `calib_dir/` 產：
  ```json
  {"brand":"<brand>","viewport":[W,H],"started_at":"<started_at>","ended_at":"<ended_at>","seconds":<差秒數>,"source":"measured","sample_game":"<sample 名(code)>"}
  ```
  （`source:"measured"` 代表當場實記；秒數用 Bash/python 由起訖相減，不要心算。這份供 `run`／`qa-report` 呈現「座標校準·判定耗時」。）
- 落地後回報：哪些 high/med/low、gaps 還剩什麼、校準耗時。沒有 gaps：由 `run` 自動帶起的直接接著跑，單獨執行的告訴使用者可以 `run` 了。

### calibrate mode 驗收（Test 1）
歷史驗收基準見 `docs/acceptance-fixtures.md`——內含的座標是**當年那台機器的實測值，絕非預設座標**，勿拿來校準。

## Mode: `post`

對帳：把某次 run 的 `games.jsonl` 跟後台 bet-report 比對，產 `reconcile.md`。

### 1. 🔴 先 `browser_tabs list` 開啟／接上瀏覽器，再提醒使用者手動開好後台（這步一定要做）
- 先走上方「瀏覽器就緒」步驟 1（AI 開空白頁；**post 不比對 viewport**）。後台的導航、登入、篩選仍歸使用者。
- 後台**由 QA 人員手動開啟**，Skill 不導航不登入。下指令前明確提醒使用者：
  「請先在瀏覽器手動開好**後台 bet-report**、**篩好條件**（時間區間涵蓋本次 run、品牌對上、**並用測試帳號篩會員**——全平台當日注量常上千筆，沒用帳號篩會找不到自己的注），並停在結果頁。」
- 使用者確認已開好、已篩好，才往下做。並用 `browser_tabs list` **實際檢查後台分頁存在**（分頁標題/URL 像後台管理系統）再往下，不只憑口頭確認。
- 跑過清單測試（`/test-checklist`）後，先請使用者確認後台的查詢條件：它會在後台查詢、切換頁面，條件可能跟原本篩好的不同。
- 提醒：第三方注單**回報後台可能延遲數分鐘**（有的站點 5-10 分），剛跑完就對帳可能還沒進，`backoffice-reconciler` 會 poll 等候。

### 2. 找對要對帳的 run
- 預設用最近一次 `reports/<brand>-*/`（非 calib）；多個時列出讓使用者選，或吃 flag 指定。
- 讀該 `report_dir/games.jsonl`。沒有或空 → 提示先跑 `run`。

### 3. 派發 backoffice-reconciler
- spawn `backoffice-reconciler`（subagent_type: `backoffice-reconciler`），給 `report_dir`、`brand`、`amount_tolerance`（預設 0.01）。
- 配對鍵由 reconciler 依優先序自行選用（注單號（`bo_betid`）精準 join ＞ `code`/slug ＞ 名稱/語義佐證 ＞ 時間窗最後手段），games.jsonl 記了什麼就用最可靠的，不用在這裡指定。
- 它從**當前後台頁**讀資料、翻頁，存成標準檔 `backoffice/bo-rows.jsonl`＋`bo-meta.json`，釘回 `bo_betid` 後**由 `reconcile_bo.py` 算數**（`uv run .claude/skills/test-game-brand/reconcile_bo.py <report_dir> --tolerance <amount_tolerance>`；產 `backoffice/reconcile-calc.json`），`report_dir/reconcile.md` 的數字取自其輸出，不由 LLM 心算。
- 對帳後 reconciler 會**預設逐筆開「詳情」彈窗讀遊戲名（GameName）做正面確認**（量大降抽查並註明覆蓋率），把配對可信度從時間窗推論升級為遊戲名確認。

### 4. 回報
- 帶出 reconciler 的結果（數字以 `reconcile-calc.json` 為準；`all_reconciled=false` 時列出 `blockers`，不得講成全對）：matched（含每筆**後台注單單號已釘回 games.jsonl 的 `bo_betid` 欄**，多輪用 `bo_betids`；不覆寫遊戲端 `betid`）/ missing_in_bo / extra_in_bo 數、金額是否平、「遊戲內 delta == 後台輸贏」是否逐筆吻合、**遊戲名確認覆蓋率**（詳情彈窗掃了幾筆/全部幾筆）、資料品質警告（後台是否可能沒抓全/疑延遲未回報）。
- 🔴 **特別點出 missing_in_bo**：games.jsonl 標 PASS 卻在後台找不到的款，是最該人工查的（假 PASS 或後台未涵蓋）；但要區分「真缺」與「後台延遲未回報」（後者 poll 後仍無才算缺）。
- 🔴 **自動重產最終報告**：bo_betid/bo_gamename 釘回後，重跑 `gen_run_artifacts.py`（run-summary/CSV 帶入注單號），並重產 qa-report（report_dir 裡既有哪個版型就重產哪個；預設 full+simple 都產，同樣 writer 只派一次、簡版重用同一份 `qa-report-input.json`），最後向使用者宣告最終版路徑（沿用 qa-report 完成宣告規則）。

### post mode 驗收（Test 3）
歷史驗收基準見 `docs/acceptance-fixtures.md`。通則：`reconcile.md` 全數對上、或誠實標出差異與原因。

---

## 鐵則（貫穿所有 mode）
**單一真源是 `CLAUDE.md`**（核心不變量：下注成立後派彩才能 PASS、滿版不 resize、卡住換新分頁、品牌站點無預設；注額規則；判準設計原則；測試產物歸位）。本節只列編排層額外要做的事：
- 🔴 **編排層在 summary 誠實呈現**：不是乾淨通過的款（含 `BET_UNCONFIRMED`、`BET_NOT_PLACED`、`BAL_UNREADABLE`、`PASS_WITH_ANOMALY` 等）不得講成通過；保本局（games.jsonl 的 `win_equals_bet` 為 `true`）算乾淨通過；產生器 JSON 不單獨統計它，要標出時從 games.jsonl 讀。
- 🔴 **spawn subagent 時傳 `report_dir` 絕對路徑**，並要求「所有截圖／中繼檔用該路徑為前綴」（截圖 `filename` 給完整路徑：一般 `report_dir/screenshots/`、對帳頁 `report_dir/backoffice/`、校準圖 `calib_dir/`）。
- 🔴 **遊戲品牌錢包要先有錢**：第三方品牌常有獨立遊戲錢包，需先轉帳；餘額 0 就停下請使用者儲值（見 run 前提）。
- 🔴 **注單單號（後台 `bo_betid`）是對帳的唯一可靠鍵**：前台常看不到注單單號，對帳時由 `backoffice-reconciler` 從後台擷取每筆注單號釘回 games.jsonl（`bo_betid`（多輪 `bo_betids`）/`bo_winlose`，不覆寫遊戲端 `betid`），並交叉驗證「遊戲內 delta == 後台輸贏」。

## 邊界
瀏覽器由 AI 以 `browser_tabs list` 開啟（開場／初次進站只開空白頁）。本 Skill **不**負責跨站導航、登入、開後台、選後台篩選條件 —— 那是使用者跑前的責任；**品牌內選款/進入/退出遊戲、同站內品牌切換則由 AI 操作**（切品牌前先宣告），使用者建議停在品牌大廳。頁面對不上（還在登入頁/不是目標站點/後台當前頁/多站分不清目標）就 fail-fast 提示，不要替使用者跨站操作。**post mode 尤其要先提醒使用者手動開好後台 bet-report 並篩好條件。**