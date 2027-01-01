# 批次腳本通用骨架

**適用範圍：電子遊戲（`flow_kind=spin`）、一款一輪、有餘額可驗。真人、捕魚、other 等以遊戲內／平台紀錄為閘門的型態不適用**（`make_batch`／`append_batch` 遇 run 或列的 `flow_kind` 不是 `spin`、或 v2 缺 `flow_kind`，一律退出 2、不寫任何檔；`append_batch` 沒有 run-meta 時須帶 `--flow-kind spin` 才會自動建立）（餘額與 delta 規則不同，本檔的工具與降級規則不為它們設計）。

**只用在每款遊戲下一注的時候**（run-meta 的 `stake_mode` 是 `lowest`；沒有寫時兩支工具照收、在 stderr 提醒補寫，不代填，沒補寫的報告不算全綠）。測試環境抽測投注額（`sample`）時，一款遊戲下好幾注、一注記一列，由 `game-batch-runner` 逐注下，不寫批次腳本；`make_batch`／`append_batch` 遇到一樣退出 2、不寫任何檔。

某家供應商的遊戲是否能用通用做法跑，常常要臨時寫一支瀏覽器端批次腳本（`browser_run_code_unsafe` 執行的 .js），一次跑一批款。本檔定義**所有這類腳本**必須遵守的介面與流程骨架；站台／供應商細節（選擇器、座標、開啟方式、退出方式、讀值方式）不屬於這裡，每次現場判斷。

腳本寫好後、開跑前先跑 `python3 scripts/known_defects_check.py <腳本>`（見 `docs/known-defects-check.md`），非 0 不得開跑。

## 工具鏈
```
make_batch.py   清單檔＋出批帳本＋樣板 → 本批腳本（待跑優先；列上未見下注跡象的 LOAD_FAIL 款自動重跑一次；--rerun 只能由使用者指定）
  ↓ 在瀏覽器執行本批腳本，回傳 JSON 陣列
append_batch.py 把回傳併進 games.jsonl（idx＝最大＋1、補證據欄、缺證據降級、晚入帳校正）
```
```bash
python3 scripts/init_run_meta.py --report-dir <report_dir> --flow-kind spin --extra '{"stake_mode":"lowest"}'   # 新 run 先寫 run-meta（缺它 make_batch 退出 2）
python3 scripts/batch/make_batch.py --first-batch --list <report_dir>/full-game-list.json --results <report_dir>/games.jsonl \
    --template <樣板.js> --out <本批腳本.js> -n 8 [--rerun <款號,款號>]   # --rerun 只能由使用者指定，AI 編排層不得自行帶
python3 scripts/batch/append_batch.py --report-dir <report_dir> [--flow-kind spin] <批次回傳.json>   # --flow-kind 只在要自動建 run-meta 時需要；--first-batch 只在第一批帶
```
樣板裡放一個佔位字串（預設 `__CODES__`），make_batch 會換成 `[[code, name, list_idx], …]`（`list_idx`＝清單序）。

## 每款必須回傳的欄位
回傳是 JSON 陣列，每款一個物件。**沒觀測到的值一律填 `null`（不填 0、不填空字串、不用推測值）**——結構化欄位只放觀測值。

| 欄位 | 型別 | 說明 |
|---|---|---|
| `list_idx` | 整數，必填 | 清單序（樣板收到的第三個元素）。缺則 append 整批報錯、不寫任何東西。不要回傳成 `idx`：`idx` 是執行序，由 append 決定 |
| `code` | 字串或 null | 遊戲代碼（對帳 join 鍵） |
| `status` | 字串，必填 | 合法值見 `.claude/agents/game-batch-runner.md` 的 status 清單；append 不改寫、不壓縮，未知值會原樣保留並警告 |
| `name`／`game_name`／`list_name` | 字串 | 遊戲名（遊戲內讀到的優先，其次清單名） |
| `before_bal` | 數字或 null | 下注前餘額（接受 `"$1,000.00"` 這種帶幣別與千分位的字串，空字串視為 null） |
| `bet` | 數字或 null | 本款實際注額（現場最低注，見 CLAUDE.md 注額規則） |
| `immediate_bal` | 數字或 null | 點下注後、結算動畫前讀到的餘額 |
| `bet_debited` | `true`／`false`／`null` | 是否**觀測到**立即扣款（`immediate_bal ≈ before_bal − bet`，容差 0.01）。沒去看或讀不到＝`null`，不是 `false` |
| `rec_count_before`／`rec_count_after` | 整數或 null | 遊戲內投注紀錄（或平台注單）下注前後筆數，可選 |
| `bet_record_seen` | `true`／`false`／`null` | 是否**觀測到**紀錄／注單多一筆。沒去看＝`null` |
| `after_bal` | 數字或 null | 結算後餘額（讀兩次一致才可填） |
| `win` | 數字或 null | 畫面讀到的中獎金額。**讀不到就是 `null`**；畫面空白代表「沒中獎」時，腳本若確實觀測到「結算完成且中獎欄為空」**且 `after ≈ before − bet` 成立**（容差 0.01）才可回傳 `0`，否則回傳 `null`；不確定一律 `null`（append 會用餘額差算 `est_win` 並在報告標「推估」） |
| `delta` | 數字或 null | 可省略；省略且 before／after 都有時由 append 算 |
| `betid` | 陣列或 null | 遊戲端注單號。**僅供對帳參考，append 不會用它推斷下注證據**；沒拿到填 `null` 或 `[]` |
| `spin_time` | 字串或 null | `YYYY-MM-DD HH:MM:SS`（與後台同時區）或 ISO-8601，貼近點下注瞬間 |
| `screenshots` | 字串陣列，**必填**（每列至少 1 張，失敗列也要） | 純檔名（不含 `/`、`\`、`..`，副檔名 png／jpg／jpeg），相對 `report_dir/screenshots/`；只列實際存下、真的存在的檔。截不到是唯一例外，填 `[]` 並在 `note` 寫明原因，驗證器會留紅。驗證器 `screenshot_evidence` 逐檔檢查，缺／空／非圖檔＝錯誤、擋全綠；append 寫入當下逐檔檢查，缺欄位、帶路徑、副檔名錯、檔案不存在、0 byte、非圖檔都會印警告（不拒收，款已下注）。看到警告只能補列當時已存下的圖；當時沒存就維持不通過，不得拿別款、別列或事後重截的圖頂替。**檔名每次嘗試唯一**，重跑不得覆蓋前一次的圖，格式見下方「截圖檔名」 |
| `note` | 字串 | 異常細節。**不要寫餘額數字**：晚入帳校正會改餘額，說明裡的舊數字不會被改寫 |

其餘欄位（耗時、手勢等診斷資訊；`LOAD_FAIL` 列例外，見下）可以自由多帶，append 會原樣寫進該列，不做硬編。`LOAD_FAIL` 多帶不在允許集合的非空鍵只影響參考標記（標「列上有下注跡象或無法判斷」，不自動重跑，status 不變）；`BET_NOT_PLACED` 多帶鍵或有下注跡象會被 append 降級為 `BET_UNCONFIRMED`。runner 自帶的 `rerun_marker` 一律被丟棄。

🔴 **一輪一列**：每個物件是「一款一輪」的結果。回傳含 `rounds` 或 `round` 且不是 `1`（多輪合併列、輪序 ≥2）→ append 整批拒收（退出碼 2、不寫任何東西）。**本工具不支援同款多輪**：同一 `list_idx` 再出現一列，一律視為重試（不是下一輪），不要把多輪拆成多列、也不要加總成一列。`gid`、`game_type` 若腳本有回傳而命令列沒給 `--gid-prefix`／`--game-type`，原樣寫進該列；命令列給了則以命令列為準。

append 對回傳做的事（腳本作者要知道）：
- `status` 是 `BET_NOT_PLACED` 但 `bet_debited`、`bet_record_seen` 沒有**兩欄皆 `false`**（含 `null`、缺欄、有 `true`）→ 降級為 `BET_UNCONFIRMED`。`BET_NOT_PLACED` 缺 `before_bal`／`after_bal`／`immediate_bal` 任一（缺席不是證據）即降級為 `BET_UNCONFIRMED`。`bet_record_seen=true` 但兩個紀錄筆數都有值且沒增加、又沒有撐得住的扣款證據的 `PASS`，同樣降級 `BET_UNCONFIRMED`。
- `status` 是 `PASS` 但缺 `before_bal`／`after_bal`／`bet` 任一，或 `before_bal`、`after_bal`、`bet` 不是正數 → 降級為 `BAL_UNREADABLE`；`bet_debited=true` 卻與 `immediate_bal`／紀錄筆數矛盾（沒看到餘額下降，且紀錄證據不成立）→ 降級 `BET_UNCONFIRMED`；runner 自帶重測類 status（`PASS_ON_RETEST` 等）→ 整批拒收（`PASS_ON_RETEST` 只由 append 產生）；金額字串逗號只收嚴格千分位，括號負數、Unicode 負號、K／M 尾綴、小數逗號整批拒收（缺值不得靠 append 寫成通過）。
- 🔴 **「列上有沒有下注跡象」是參考標記（鍵白名單、預設拒絕），不是資金閘門**：`scripts/batch/_rerun.py` 的 `rerun_problem`／`reference_marker` 是 make_batch 與 append 共用的唯一述詞。一列只有在**所有非空的鍵都在允許集合內**、且值符合「沒看到下注」時才標「列上未見下注跡象（僅供參考）」；允許集合外的鍵只要非空（含沒看過的欄位、任何注單號別名）、別名與正名不一致、`verdict` 與 `status` 不一致，都標「列上有下注跡象或無法判斷：<鍵>」。允許集合為身分與說明欄；`before_read_time`、`after_read_time`、`retries` 不在其內（常在下注之後才寫入）。`LOAD_FAIL` 另允許 `bet_debited`／`bet_record_seen` 為 false 或 null、`bet` 為 0 或 null；`rounds_attempted`／`rounds_count` 只認 0／false。**歷史腳本的 `bet=0`、`rounds_attempted=1`、`rounds_count` 常由 status 推出或寫死，值不帶資訊；標記只看得到結果檔那一列，runner 實際下了注卻只回乾淨 `LOAD_FAIL` 時任何工具都看不出來。**append 端 `BET_NOT_PLACED` 有跡象就降級 `BET_UNCONFIRMED`（印鍵名，狀態誠實性），`LOAD_FAIL` 有跡象就警告（印鍵名）。
- 非通過類卻回傳了 `true` 證據或注單號 → 大聲警告（可能已下注；重跑只能由使用者以 `--rerun` 指定，先查遊戲內紀錄）。
- 同款（`list_idx`）已有上一列時，本列視為重試：上一次非通過類且本列不是乾淨 `PASS` → append 寫 `retest_of`（指向上一次的 `idx`）；`status` 照觀測寫。觀測為乾淨 `PASS` 的重試列（重試成功）→ append 將 status 改寫為 `PASS_ON_RETEST` 並寫 `retest_of`（schema 規定帶 `retest_of` 的列不得是乾淨 `PASS`）；`PASS_ON_RETEST` 與 `PASS` 一樣參與晚入帳校正。
- 新列與既有同款列 `spin_time` 相同（非 null）或 `betid` 有交集 → 視為重複 append，整批拒收。
- `status` 是 `PASS` 但 `bet_debited`、`bet_record_seen` 都不是 `true`（含兩個都沒回傳）→ 降級為 `BET_UNCONFIRMED` 並印出款數。**腳本漏回傳證據欄不會被靜默當成通過。**
- `win` 為 `null` → 寫 `win=null`、`win_equals_bet=null`，`est_win＝after − before + bet`；絕不把推估填進 `win`。
- 相鄰兩款都是 `PASS` 且上一款 `after_bal` 與下一款 `before_bal` 差 > 0.001 → 視為晚入帳，只改上一款的 `after_bal`／`delta`（`win` 為 null 時一併改 `est_win`；觀測的 `win` 不動）。保護：下一款 `before_bal` 讀不到或 ≤ 0（常是還沒載入）不校正並警告；校正到上一批最後一列（跨批界）另列一行標明；差額為負（少錢方向）仍校正但印 🔴 紅字。
- 🔴 **已知風險：少錢也會被當成上一款輸局。** 校正不分方向，真的少錢（不是晚入帳）會被改成上一款的輸局而看不出來。`win` 為觀測值時驗證器 `arith_settle` 會黃色提醒；`win` 為 null 時差額由 `est_win` 吸收、`arith_settle` 恆略過。這類校正只能靠後台對帳發現。

## 截圖檔名（批次腳本）
本節只管批次腳本自己截的圖；事後照投注紀錄／注單補列的截圖照 `test-game-brand` SKILL.md「中斷後補記的截圖」那條（經 `append_batch.py` 併入的補列用 `L{list_idx}-{YYYYMMDD-HHMMSS}-record.png`；單款 runner 的列與手補列用 `g{idx}-record.png`）。

格式：`L{list_idx}-{YYYYMMDD-HHMMSS}-{tag}.png`，例如 `L7-20261231-153012-fail.png`、`L7-20261231-153020-after.png`。

- 時間戳是腳本**截圖當下**取的（本機時間），不是寫死在樣板裡、也不沿用上一次的值；`make_batch` 只給 `[code, name, list_idx]`，沒有批次編號可用。
- `tag` 寫這張是什麼（`before`／`after`／`fail`／`record` 等）；同一秒同一個 `tag` 要截兩張就再加序號。
- 不要用 `g{idx}`：`idx` 是 append 寫入時才決定的。
- 重跑同一款一定是新檔名，前一次的圖原樣保留。append 發現回傳的檔名已被檔內同款舊列使用會印警告。

## 流程骨架（每款）
順序是固定的；站台細節在各步驟內臨場判斷。

1. **進場**：從大廳開啟該款（新分頁或同頁，現場看）。卡住 60 秒 → 開新分頁從大廳 URL 重來，標 `STUCK_RECOVERED`。🔴 `LOAD_FAIL` 只用於「還沒做第 5 步（點下注）」就失敗：**做過第 5 步（已點下注）之後，任何失敗都不得回 `LOAD_FAIL`**（改回 `BET_UNCONFIRMED`、`BET_NOT_PLACED` 等依觀測的狀態）；自動重跑只信任 `LOAD_FAIL`。回 `LOAD_FAIL`、或離開／開新分頁之前，先截一張失敗圖（檔名格式見「截圖檔名」，`tag` 用 `fail`）並列進該列；卡死的分頁截不到時不要反覆重試；截不到是唯一例外，沒有任何已存下的圖就填 `[]`，並在 `note` 寫明原因，驗證器會留紅。
2. **就緒閘門**：餘額已載入且非零、下注鈕存在且可點。畫面靜止、網路靜默都不是完成證據（靜止同時相容「完成」與「根本沒動」）；要搭配正面事件。逾時 → `LOAD_FAIL`（此時尚未下注；離開前先截失敗圖並列進該列）。
3. **讀 before**：讀餘額與（若有）投注紀錄筆數，**並真的看一眼截圖**確認讀值與畫面一致。
4. **確認注額**：當下可選的最低注；調注逐格截圖確認，防回捲；絕不點全押。
5. **下注**：點下注。座標點擊要先驗落點命中的是目標元素。
6. **結算前讀 immediate**：點下注後、結算動畫開始前讀一次餘額 → `immediate_bal`，與 `before_bal − bet` 比（容差 0.01）決定 `bet_debited`。扣款可能延後，沒看到扣款不等於沒下注，所以此欄只填觀測。
7. **等結算完**：等中獎動畫結束，**讀兩次一致**才算穩定。不得只用「值不再變」判完成。
8. **讀 after 與 win**：讀 `after_bal`；畫面讀得到中獎金額就填 `win`，讀不到填 `null`。
9. **讀紀錄筆數**：開遊戲內投注紀錄（或平台注單），看筆數是否多一筆 → `bet_record_seen`、`rec_count_after`；能取到注單號就填 `betid`。
10. **截圖**：成功與失敗都截（路徑一律在 `report_dir/screenshots/` 下，完整路徑，不用裸檔名；檔名照「截圖檔名」格式，每次嘗試唯一），**並把檔名（純檔名）列進回傳物件的 `screenshots`**；失敗列也要至少列 1 張。截不到是唯一例外，填 `[]` 並在 `note` 寫明原因，驗證器會留紅。
11. **退出**：回大廳，確認回得去再處理下一款。
12. **回傳**：該款物件加進陣列；整批結束回傳陣列。批次中途失敗要回傳「已完成款的陣列」，**錯誤說明另放**（另存檔或印到 stderr／工具輸出），**不要混進陣列**：append 只收 JSON 陣列，每個元素都必須是一款的結果物件，混入說明字串或錯誤物件會整批拒收。不要整批丟掉（已下注的款不補回來就對不上帳）。
    - 🔴 **批次回傳遺失、或 append 被拒收時（瀏覽器工具斷線、輸出被截斷、append 退出 2），那些款可能已經下注**：被拒收時修正輸入後重新 append 同一批；回傳遺失時先到遊戲內投注紀錄（或後台注單）查這批每款是否已有注單，已有的依觀測補列（經 append 併入；該列的截圖照 `test-game-brand` SKILL.md「中斷後補記的截圖」那條規則）。重複併入同一批回傳會被 append 的重複防線拒收。
    - 機械防線＝出批帳本：make_batch 每次出批先把本批款號累加進 run 目錄 `make_batch.state.json` 的 `issued_list_idx` 與每款出批次數 `issued_count`（只增不減），再寫批次腳本。待跑＝清單內從未出過批；**自動重跑**一款 ⇔ ① 出過批且結果檔有它的列、② 該款所有列的狀態都是 `LOAD_FAIL`（只限 `LOAD_FAIL`；`BET_NOT_PLACED` 是點過下注後才判、扣款可能延後，不自動重跑，列出原因由使用者 `--rerun`）、③ 該款每一列的參考標記都是「列上未見下注跡象（僅供參考）」、④ 帳本記的出批次數 < 2（上限 1 次，數帳本不數結果列，`--rerun` 也計次）。批次＝待跑款優先、自動重跑款在後（合計佔 `-n`），`--rerun` 款附在後面不佔 `-n`。「自動重跑」只代表列上未見跡象，不代表確定沒下注。出過批但**沒有結果列**的款（回傳遺失、append 被拒收、遲到的舊批回傳只補一部分）永不自動回來，每次 🔴 列出，要重跑只能由**使用者**以 `--rerun <款號,...>` 指定（拒收清單外款號與已是通過類的款），**AI 編排層不得自行帶 `--rerun`**。不符自動條件的非通過款（已達重試上限、列上有下注跡象或無法判斷：<鍵>、狀態不在範圍）列在「不自動重跑的非通過款」並附原因。連跑兩次 make_batch 中間沒 append，第二次拿到的是新款而不是同一批。帳本不在但 run 目錄有 run-meta 或結果檔有列、帳本讀不出來或缺欄位（含舊格式：沒有 `issued_list_idx`／`issued_count`）→ 退出 2（錯誤訊息不建議刪帳本）。**新 run 目錄的第一次出批要帶 `--first-batch`**（只在帳本不存在且結果檔不存在或 0 列時放行；編排層只在新建 run 目錄後的第一次 make_batch 帶，之後不得再帶；與 `--rerun` 不同，不需使用者指定；帳本已存在或結果檔有列時帶它一律退出 2）。
    - 🔴 不要手動刪除、還原或編輯 `make_batch.state.json`；需要重來就開新的 run 目錄。
    - 🔴 **`LOAD_FAIL` 列只回身分、狀態、說明**（`list_idx`、`code`、`name`／`game_name`、`status`、`note`／`error_*`、`fail_stage`、`screenshots` 等），**不帶** `rounds_attempted`、`rounds_count`、`retries`、`before_read_time`／`after_read_time`、餘額、`spin_time`、注單號：這些欄位不在參考標記的允許集合內，一帶就不會被自動重跑（`bet` 為 0 或 null 仍可自動重跑，但建議不帶）。照這個格式寫的新腳本，乾淨的載入失敗才會被自動重跑；**舊格式列（歷史腳本寫死的 `retries`、`rounds_attempted` 等，可能代表下注回合）不會被自動重跑**，要重跑由使用者以 `--rerun` 指定。append 會把當下對該列的判斷落檔成 `rerun_marker`（`no_trace`／`trace_or_unknown`），make_batch 不會把「有跡象」覆蓋成「未見」。`screenshots` 在 `_rerun.py` 的允許集合內，LOAD_FAIL 列帶它不影響自動重跑（失敗列仍必須有截圖，否則驗證器擋綠）。
    - 已知限制：**帳本與結果檔一起消失等同新的 run，工具無從得知**；runner 實際下了注卻只回一列乾淨 `LOAD_FAIL` 時參考標記看不出來；適用範圍僅電子、一款一輪（真人、捕魚等以遊戲內／平台紀錄為閘門的型態不適用）。
    - 🔴 **換清單、重編號、改 code 或名稱，要開新的 run 目錄**：清單指紋與狀態檔不符、結果檔檔名不符、`--results` 不在 `--report-dir` 內、帳本不在但 run 目錄已有 run-meta 或結果列、清單內非 null 的 `code` 重複，都退出 2。
    - 🔴 **重複 append 的偵測盲區**：重複偵測靠同款 `spin_time` 相同或 `betid` 有交集；兩者皆空（null／空字串）的批次被重複 append 偵測不到，會多出一列重複的結果（同款同一局被算兩列，局數與餘額鏈都會被污染）。

判準與不可違反的規則以專案 `CLAUDE.md` 為準，本檔只定義腳本與工具之間的介面。
