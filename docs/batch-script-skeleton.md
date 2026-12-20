# 批次腳本通用骨架

**適用範圍：電子遊戲、一款一輪、有餘額可驗。真人、捕魚等以遊戲內／平台紀錄為閘門的型態不適用**（餘額與 delta 規則不同，本檔的工具與降級規則不為它們設計）。

某家供應商的遊戲是否能用通用做法跑，常常要臨時寫一支瀏覽器端批次腳本（`browser_run_code_unsafe` 執行的 .js），一次跑一批款。本檔定義**所有這類腳本**必須遵守的介面與流程骨架；站台／供應商細節（選擇器、座標、開啟方式、退出方式、讀值方式）不屬於這裡，每次現場判斷。

腳本寫好後、開跑前先跑 `python3 scripts/known_defects_check.py <腳本>`（見 `docs/known-defects-check.md`），非 0 不得開跑。

## 工具鏈
```
make_batch.py   清單檔＋結果檔＋樣板 → 本批腳本（只自動重跑「確定沒下注」的款）
  ↓ 在瀏覽器執行本批腳本，回傳 JSON 陣列
append_batch.py 把回傳併進 games.jsonl（idx＝最大＋1、補證據欄、缺證據降級、晚入帳校正）
```
```bash
python3 scripts/batch/make_batch.py --list <report_dir>/full-game-list.json --results <report_dir>/games.jsonl \
    --template <樣板.js> --out <本批腳本.js> -n 8
python3 scripts/batch/append_batch.py --report-dir <report_dir> <批次回傳.json>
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
| `note` | 字串 | 異常細節。**不要寫餘額數字**：晚入帳校正會改餘額，說明裡的舊數字不會被改寫 |

其餘欄位（耗時、手勢、重試次數等任何診斷資訊）可以自由多帶，append 會原樣寫進該列，不做硬編。

🔴 **一輪一列**：每個物件是「一款一輪」的結果。回傳含 `rounds` 或 `round` 且不是 `1`（多輪合併列、輪序 ≥2）→ append 整批拒收（退出碼 2、不寫任何東西）。**本工具不支援同款多輪**：同一 `list_idx` 再出現一列，一律視為重試（不是下一輪），不要把多輪拆成多列、也不要加總成一列。`gid`、`game_type` 若腳本有回傳而命令列沒給 `--gid-prefix`／`--game-type`，原樣寫進該列；命令列給了則以命令列為準。

append 對回傳做的事（腳本作者要知道）：
- `status` 是 `BET_NOT_PLACED` 但 `bet_debited`、`bet_record_seen` 沒有**兩欄皆 `false`**（含 `null`、缺欄、有 `true`）→ 降級為 `BET_UNCONFIRMED`。make_batch 也只重跑兩欄皆 `false` 的款；`LOAD_FAIL` 要兩欄都不是 `true` 且 `betid` 為空才會被重跑。
- `status` 是 `PASS` 但缺 `before_bal`／`after_bal`／`bet` 任一，或 `before_bal`、`after_bal`、`bet` 不是正數 → 降級為 `BAL_UNREADABLE`；`bet_debited=true` 卻與 `immediate_bal`／紀錄筆數矛盾（沒看到餘額下降，且紀錄證據不成立）→ 降級 `BET_UNCONFIRMED`；runner 自帶重測類 status（`PASS_ON_RETEST` 等）→ 整批拒收（`PASS_ON_RETEST` 只由 append 產生）；金額字串逗號只收嚴格千分位，括號負數、Unicode 負號、K／M 尾綴、小數逗號整批拒收（缺值不得靠 append 寫成通過）。
- 🔴 **「可重跑」是鍵白名單（預設拒絕）**：`scripts/batch/_rerun.py` 的 `rerun_problem` 是 make_batch 與 append 共用的唯一述詞。一列只有在**所有非空的鍵都在允許集合內**、且值符合「沒下注」時才可重跑；允許集合外的鍵只要非空（含沒看過的欄位、任何注單號別名）就不重跑。允許集合＝身分與說明欄（`idx`、`list_idx`、`code`、`name`、`gid`、`game_type`、`status`、`note`、`error*`、`fail_stage`、`http_status`、`vendor`、診斷計數與時間戳等，完整列表見該檔檔頭）；`LOAD_FAIL` 另允許 `bet_debited`／`bet_record_seen` 為 false 或 null、`rounds_attempted` 在 `rounds_count` 明確為 0 時可為任意非負整數（只是嘗試次數）、`bet` 為 0 或 null（沒進下注步驟時腳本常填的預設值；非 0 數字或其他型別仍不重跑），其餘（餘額、`win`、`delta`、`rec_count_*`、`spin_time`、注單號）都必須空；`BET_NOT_PLACED` 要求兩欄都存在且為 false、餘額／`immediate_bal`／紀錄筆數有值時須無變動、`win` 與注單號必須空。append 端 `BET_NOT_PLACED` 不符就降級 `BET_UNCONFIRMED`（印鍵名），`LOAD_FAIL` 不符就警告（印鍵名）。
- 非通過類卻回傳了 `true` 證據或注單號 → 大聲警告（可能已下注，重跑前先查遊戲內紀錄）。
- 同款（`list_idx`）已有上一列時，本列視為重試：上一次非通過類且本列不是乾淨 `PASS` → append 寫 `retest_of`（指向上一次的 `idx`）；`status` 照觀測寫。觀測為乾淨 `PASS` 的重試列（重試成功）→ append 將 status 改寫為 `PASS_ON_RETEST` 並寫 `retest_of`（schema 規定帶 `retest_of` 的列不得是乾淨 `PASS`）；`PASS_ON_RETEST` 與 `PASS` 一樣參與晚入帳校正。
- 新列與既有同款列 `spin_time` 相同（非 null）或 `betid` 有交集 → 視為重複 append，整批拒收。
- `status` 是 `PASS` 但 `bet_debited`、`bet_record_seen` 都不是 `true`（含兩個都沒回傳）→ 降級為 `BET_UNCONFIRMED` 並印出款數。**腳本漏回傳證據欄不會被靜默當成通過。**
- `win` 為 `null` → 寫 `win=null`、`win_equals_bet=null`，`est_win＝after − before + bet`；絕不把推估填進 `win`。
- 相鄰兩款都是 `PASS` 且上一款 `after_bal` 與下一款 `before_bal` 差 > 0.001 → 視為晚入帳，只改上一款的 `after_bal`／`delta`（`win` 為 null 時一併改 `est_win`；觀測的 `win` 不動）。保護：下一款 `before_bal` 讀不到或 ≤ 0（常是還沒載入）不校正並警告；校正到上一批最後一列（跨批界）另列一行標明；差額為負（少錢方向）仍校正但印 🔴 紅字。
- 🔴 **已知風險：少錢也會被當成上一款輸局。** 校正不分方向，真的少錢（不是晚入帳）會被改成上一款的輸局而看不出來。`win` 為觀測值時驗證器 `arith_settle` 會黃色提醒；`win` 為 null 時差額由 `est_win` 吸收、`arith_settle` 恆略過。這類校正只能靠後台對帳發現。

## 流程骨架（每款）
順序是固定的；站台細節在各步驟內臨場判斷。

1. **進場**：從大廳開啟該款（新分頁或同頁，現場看）。卡住 60 秒 → 開新分頁從大廳 URL 重來，標 `STUCK_RECOVERED`。
2. **就緒閘門**：餘額已載入且非零、下注鈕存在且可點。畫面靜止、網路靜默都不是完成證據（靜止同時相容「完成」與「根本沒動」）；要搭配正面事件。逾時 → `LOAD_FAIL`（此時尚未下注）。
3. **讀 before**：讀餘額與（若有）投注紀錄筆數，**並真的看一眼截圖**確認讀值與畫面一致。
4. **確認注額**：當下可選的最低注；調注逐格截圖確認，防回捲；絕不點全押。
5. **下注**：點下注。座標點擊要先驗落點命中的是目標元素。
6. **結算前讀 immediate**：點下注後、結算動畫開始前讀一次餘額 → `immediate_bal`，與 `before_bal − bet` 比（容差 0.01）決定 `bet_debited`。扣款可能延後，沒看到扣款不等於沒下注，所以此欄只填觀測。
7. **等結算完**：等中獎動畫結束，**讀兩次一致**才算穩定。不得只用「值不再變」判完成。
8. **讀 after 與 win**：讀 `after_bal`；畫面讀得到中獎金額就填 `win`，讀不到填 `null`。
9. **讀紀錄筆數**：開遊戲內投注紀錄（或平台注單），看筆數是否多一筆 → `bet_record_seen`、`rec_count_after`；能取到注單號就填 `betid`。
10. **截圖**：成功與失敗都截（路徑一律在 `report_dir/screenshots/` 下，完整路徑，不用裸檔名）。
11. **退出**：回大廳，確認回得去再處理下一款。
12. **回傳**：該款物件加進陣列；整批結束回傳陣列。批次中途失敗要回傳「已完成款的陣列」，**錯誤說明另放**（另存檔或印到 stderr／工具輸出），**不要混進陣列**：append 只收 JSON 陣列，每個元素都必須是一款的結果物件，混入說明字串或錯誤物件會整批拒收。不要整批丟掉（已下注的款不補回來就對不上帳）。
    - 🔴 **批次回傳遺失、或 append 被拒收時（瀏覽器工具斷線、輸出被截斷、append 退出 2），不要直接重跑 `make_batch.py`**（被拒收時修正輸入後重新 append 同一批）：那些款可能已經下注，重跑＝重複下注。先到遊戲內投注紀錄（或後台注單）查這批每款是否已有注單，已有的依觀測補列（經 append 併入），確認真的沒下注的才讓 make_batch 重新排進待跑。重複併入同一批回傳會被 append 的重複防線拒收。
    - 機械防線：make_batch 每次寫出批次腳本時，先在 run 目錄寫狀態檔 `make_batch.state.json`（結果檔檔名、清單指紋、出批當下結果檔最大 `idx`、本批款號），再寫批次腳本；換 `--out` 檔名擋不掉它。下次若上一批的款在結果檔沒有 `idx` 更大的新列（含「重試批」被拒收或遺失），make_batch 退出 2、並刪除既有的舊批次腳本；確認已補列或確認沒下注後，用 `--ack-missing-batch <款號清單>` 放行，款號必須與缺漏清單完全相符（會印出放行的款號）。**連跑兩次 make_batch 中間沒有 append 就會停下**。批次中途失敗只回傳已完成款時，沒回傳的款也會觸發，同樣先確認再放行。
    - 🔴 **換清單、重編號、改 code 或名稱，要開新的 run 目錄**：清單指紋與狀態檔不符、結果檔檔名不符、`--results` 不在 `--report-dir` 內、結果檔不存在但 run 目錄已有 run-meta、清單內非 null 的 `code` 重複，都退出 2。
    - 🔴 **重複 append 的偵測盲區**：重複偵測靠同款 `spin_time` 相同或 `betid` 有交集；兩者皆空（null／空字串）的批次被重複 append 偵測不到，會多出重試列並吃掉該款的重試額度。

判準與不可違反的規則以專案 `CLAUDE.md` 為準，本檔只定義腳本與工具之間的介面。
