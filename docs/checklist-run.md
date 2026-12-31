# 按清單測試：檔案與欄位

這份文件是清單測試（`/test-checklist`）各個檔案與欄位的唯一定義。流程見 `.claude/skills/test-checklist/SKILL.md`，設計與理由見 [`checklist-run-design.md`](checklist-run-design.md)，AI 可以做什麼見 `CLAUDE.md`。

每一項通不通過、金額對不對，由 AI 看畫面判定、自己計算，寫在結果列。程式不計算、不比對，只記錄、算完成度、產報告、填表、登記 Bug、記下後台設定的改動。

除了下表註明由 AI 寫的，檔案都由 `scripts/checklist/` 的程式寫入，不要手動改。JSON 檔有 `schema` 的，它是格式的版本，目前都是 1。

## 1. 測試階段資料夾

一次測試的每一站各有一個資料夾 `reports/checklist-<年月日>-<時分>-<站點>/`，放在同一層，不進版控。`<年月日>-<時分>` 是這次測試的編號；已經用過時，後面加 `-2`、`-3`。

| 檔案 | 內容 |
|---|---|
| `session.json` | 建立時間、測試種類、這次的表單、這次要跑哪幾站 |
| `config.json` | 這一站設定檔的有效值 |
| `lists/raw/<名稱>.json` | 讀到的每一個分頁（擷取檔）；填表、登記 Bug 前後重新讀的也放這裡 |
| `lists/tabs.json` | 表單有哪些分頁、哪些改讀公版、還缺哪些 |
| `lists/test-list.json` | 這次要測的清單；之後的程式只認這一份 |
| `plan.json` | 計畫：每一項怎麼測、不測的原因（第 4 節）。由 AI 寫 |
| `part.json` | 好幾站時，第一站以外的站自己的部分（第 4 節最後）。由 AI 寫 |
| `plan-screen.json` | 最後一次印給測試人員看的確認畫面 |
| `plan-approval.json` | 測試人員的確認紀錄 |
| `plan-approved.json` | 確認時的整份計畫，欄位同 `plan.json` |
| `plan-approval-history.jsonl` | 重新確認時，舊的確認紀錄移到這裡，一行一筆 |
| `supplements.tsv` | AI 草擬的補測做法，確認計畫時寫的，留著參考。一列一項：類型、全檢表項目、測試內容、預期結果、未通過條件。這些項目要不要加進 Case 分頁，測完以後問測試人員（第 15 節） |
| `plan-changes.jsonl` | 測試中決定少測的項目、換上的替補遊戲 |
| `notes.md` | 測試員的筆記：每一注、在等的事、還沒改回的設定、投注紀錄。由 AI 寫，寫法見 `site.md` |
| `row.json` | 正要寫入的結果（第 7 節），每次蓋掉。由 AI 寫 |
| `checks.jsonl` | 每一次觀測的結果、測試人員的裁決、作廢的行 |
| `checks-validated.json` | 每一筆結果算不算數 |
| `audit/package-<編號>/package.json` | 一包複查：項目的文字與抄下來的數字 |
| `audit/package-<編號>/files/` | 那一包的截圖複本，檔名重新編過 |
| `audit/package-<編號>/readings.json` | 複查代理的判讀（第 10 節）。由 AI 寫 |
| `audit/.key-<編號>.json` | 那一包哪些是混入的、真的項目原本的結果；複查代理不能看 |
| `audit.jsonl` | 複查的結果 |
| `review.json` | 測試人員說這次也要複查（或後來說不用了）時才有：他的原話（第 10 節） |
| `evidence/` | 有問題的畫面的截圖，由 AI 寫；用 `mark_image.py` 加紅框的複本也在這裡。`look`、`film` 開頭的（`look.jpg`、`look-1.jpg`、`film-1.jpg`）是看畫面用的暫存檔，會一直蓋掉 |
| `evidence/games-<遊戲商>.json` | 大廳遊戲清單（第 4 節的 `games_evidence`）。由 AI 寫 |
| `setting.json` | 正要記下的一筆後台設定（第 13 節），每次蓋掉。由 AI 寫 |
| `settings-journal.jsonl` | 改過哪些後台設定、改回了沒有（第 13 節） |
| `finding.json` | 正要記下的、清單上沒有的問題（第 14 節），每次蓋掉。由 AI 寫 |
| `findings.jsonl` | 清單上沒有的問題 |
| `bug.json` | 正要寫的一個 Bug 的說明（第 14 節），每次蓋掉。由 AI 寫；放在第一站的資料夾 |
| `bugs.jsonl` | Bug 的說明、測試人員的決定、做成哪一批、後來有沒有從表單刪掉。只在第一站的資料夾 |
| `bugs-<遊戲商>.json` | 最後一次用 `bugs.py ask` 列給測試人員看的問題。只在第一站的資料夾 |
| `bug-images/` | 要上傳的 Bug 截圖，已經改好檔名。只在第一站的資料夾 |
| `records.json` | 這一站的投注紀錄（第 15 節）。由 AI 寫 |
| `fill/layout.json` | 表單的分頁與欄位補到哪裡 |
| `fill/layout-before-<分頁>.json` | 補之前那個分頁的樣子 |
| `fill/batch-<編號>.json` | 要寫進表單的一批格子 |
| `fill/before-<編號>.json` | 那一批寫之前，分頁的內容 |
| `fill/log.jsonl` | 每一批寫完以後核對的結果 |
| `status.json` | 每一項的狀態、每間遊戲商的完成度 |
| `summary-<遊戲商>.md` | 報告。遊戲商名稱裡不能當檔名的字換成 `_` |
| `.lock` | 空的檔案。程式寫入時用它擋住別的程式，兩邊才不會互相蓋掉；不用刪。共用的資料夾裡也有 |

每次測試共用的檔案放在 `~/.casino-game-testing/`（可用環境變數 `CHECKLIST_HOME` 改位置），在 repo 外面，清掉 `reports/` 不會影響。

| 檔案 | 內容 |
|---|---|
| `lists-seen.json` | 上次確認過的各份清單，用來列出這次增減了什麼 |
| `plan-cache.json` | 確認過的測法 |
| `decisions.json` | 測試人員決定過「這間遊戲商沒有這個功能」的項目 |
| `declined-bugs.json` | 測試人員決定過不登記、或從表單刪掉的 Bug |
| `settings-journal.jsonl` | 每個資料夾改過的後台設定，跟各資料夾裡的那一份相同；清掉 `reports/` 以後還提醒得到 |

資料夾外面另外有兩種：

| 檔案 | 內容 |
|---|---|
| `reports/checklist-<編號>-全部站點.md` | 好幾站時，全部站點的報告（`runs.py report` 寫），跟各站的資料夾放在同一層 |
| `reports/site-notes/<站點>.md` | 站點筆記：這一站前後台的樣子，下次測同一站還用得到。由 AI 寫，不寫密碼 |

Bug 複驗（`/test-checklist retest`）用另一種資料夾 `reports/retest-<年月日>-<時分>/`，裡面的檔案由 `retest.py` 寫。它的欄位還沒有列在這份文件：以 `retest.py` 的檔頭為準。

## 2. 設定與清單檔的欄位

### session.json

| 欄位 | 說明 |
|---|---|
| `created_at` | 建立時間；比它早的檔案不能當證據 |
| `mode` | `regression` 回歸測試、`new_provider` 新遊戲商 |
| `platform` | `PC` 電腦版、`MOBILE` 手機版；舊的資料夾沒有這一欄，是電腦版 |
| `book.id` | 測試人員提供的表單（試算表編號） |
| `env_path` | 這一站用的設定檔位置 |
| `images` | 放 Bug 截圖的雲端資料夾：`id` 是資料夾編號。這次沒有是 `null` |
| `run` | 這次要跑哪幾站。每一站的 `session.json` 記同一份，加站時一起更新 |
| `run.id`、`run.order` | 這次測試的編號；`one_by_one` 一站一站跑、`together` 同時跑 |
| `run.sessions[]` | 每一站，照要跑的順序：`site` 站點名稱、`folder` 資料夾名稱、`browser` 用哪一個瀏覽器 |

### config.json

| 欄位 | 說明 |
|---|---|
| `env_file`、`ok` | 設定檔的檔名；固定是 `true` |
| `site` | `label` 站點標籤、`front_host` 前台主機名、`admin_host` 後台主機名 |
| `template_book.id` | 全檢表公版 |
| `template_cases` | Case 公版：`book_id`、`gid`、`types` 適用類型、`name` 公版裡寫的遊戲商名稱；沒有是 `null` |
| `template_buglist` | Buglist 公版；沒有是 `null` |
| `bug_image_folder`、`test_accounts` | 放截圖的雲端資料夾（同 `session.json` 的 `images`）、可以改設定的測試帳號；沒有是 `null` |
| `sha256` | 以上內容的雜湊 |

### lists/raw/&lt;名稱&gt;.json

| 欄位 | 說明 |
|---|---|
| `kind` | `sheet` 一個分頁、`index` 一本試算表的分頁清單 |
| `book_id`、`gid` | 讀取腳本實際讀的試算表與分頁 |
| `complete` | 網頁有沒有讀完整；不是 `true` 的不會存檔 |
| `rows`、`nums` | 每一列的儲存格文字、每一列在試算表上的列號 |
| `title`、`tabs` | 只有 `index`：試算表名稱、每個分頁的 `name` 與 `gid` |
| `source` | `browser` 瀏覽器讀取、`csv` 測試人員下載、`manual` 人工輸入分頁清單 |
| `captured_at` | 存檔的時間 |
| `hidden_rows`、`hidden_known` | 隱藏的列號，最後面隱藏的列看不出來；csv 完全看不出來，`hidden_known` 是 `false` |
| `sha256` | 讀取腳本輸出內容的雜湊 |

### lists/tabs.json

| 欄位 | 說明 |
|---|---|
| `book_title` | 表單的名稱 |
| `providers` | 這次的遊戲商：`name`、`type` |
| `types.<類型>` | 全檢表用表單（`use` 是 `book`）還是公版（`template`），以及兩邊的分頁 |
| `cases.<遊戲商>` | Case 用表單還是公版；沒有用到 Case 的遊戲商不在裡面 |
| `unmatched_case_tabs` | 對不上這次任何遊戲商、沒有使用的 Case 分頁 |
| `bet_record`、`buglist` | 投注紀錄分頁、Buglist 分頁：`book` 是表單的、`template` 是公版的；沒有是 `null` |
| `to_create` | 表單缺少的分頁，寫成程式認得的分頁名稱 |
| `unused_tabs` | 表單裡這次沒有用到的分頁；`unmatched_case_tabs` 的不在這裡 |
| `to_capture`、`to_compare` | 要讀的分頁；`to_compare` 是用來跟表單比對差異的公版分頁。每一個有：`key` 擷取檔的名稱、`from` 從哪裡讀（`book` 表單、`template` 全檢表公版、`template_cases` Case 公版）、`book_id`、`gid`、`tab_name` 分頁名稱（Case 公版是 `null`） |

### lists/test-list.json

| 欄位 | 說明 |
|---|---|
| `built_at` | 產生的時間 |
| `verdict_labels` | 四種結果在表單上的寫法 |
| `checklists.<類型>` | 全檢表；沒有用到的類型不在裡面 |
| `cases` | Case；這次沒有遊戲商用到時是 `null` |
| `diff.<清單名稱>` | 跟上次確認過的同一種清單比：第一次使用時 `first_use` 是 `true`；不是第一次時，`added` 新增、`removed` 刪除（上次的 `id`、`label`）、`changed` 內容改了（`<識別碼>` 對應上次的 `label`）、`renumbered` 內容沒變、只有項次不同。Case 照內容對，不照項次：先對內容完全相同的，再對文字最像的 |
| `vs_template.<類型>` | 表單的全檢表跟公版的差異：`only_in_book` 只有表單有、`only_in_template` 只有公版有、`changed` 說明不同。確認畫面上的差異會重新比對，不用這裡的 |
| `sha256` | 清單內容的雜湊（不含 `built_at`、`diff`、`vs_template`） |

`checklists.<類型>` 與 `cases.sources.<遊戲商>` 都記著從哪裡讀的：

| 欄位 | 說明 |
|---|---|
| `source_key`、`capture_sha256` | 擷取檔的名稱與雜湊 |
| `from`、`source` | 表單還是公版（同 `tabs.json`）；怎麼讀的（同擷取檔） |
| `book_id`、`gid`、`tab_name` | 哪一本試算表的哪一個分頁 |
| `hidden_rows`、`hidden_known` | 隱藏的列（同擷取檔） |

`checklists.<類型>` 另外有：

| 欄位 | 說明 |
|---|---|
| `header_rows` | 測試站點 `site`、測試時間 `date`、測試遊戲商 `provider`、測試平台 `platform` 各在第幾列 |
| `columns[]` | 每一個結果欄：`col` 第幾欄（從 1 起），以及那一欄的 `site`、`date`、`provider`、`platform` |
| `prechecks[]`、`items[]` | 事前確認、測試項目：`id` 識別碼、`row` 第幾列、`name` 名稱、`desc` 說明、`hash` 內容的雜湊；事前確認另有 `values_seen`，那一列在表單裡已經填過的值 |
| `stats.rows` | 統計區每個標籤在第幾列 |
| `duplicate_names` | 出現不只一次的項目名稱 |
| `providers_without_column` | 沒有電腦版欄位的遊戲商 |

`cases` 有：

| 欄位 | 說明 |
|---|---|
| `items[]` | 各項 Case：`id` 識別碼、`no` 項次、`path` 主測試項目／次項目／子項目（上面有群組標題時，最前面多一個標題）、`action` 測試內容、`expected` 預期結果、`links` 「對應全檢表」欄寫的項目、`hash` 內容的雜湊（不含項次；內容完全相同的，用第幾次出現區分） |
| `list_sha256` | 整份 Case 的雜湊 |
| `sources.<遊戲商>` | 這間遊戲商的 Case 從哪裡讀的，以及下表的欄位 |

| `sources.<遊戲商>` 的欄位 | 說明 |
|---|---|
| `columns` | 項次 `no`、主測試項目 `main`、次項目 `sub`、子項目 `detail`、測試內容 `action`、預期結果 `expected`、備註 `note`、對應全檢表 `link` 各在第幾欄；沒有這一欄是 `null` |
| `site_columns[]` | 各站的結果欄：`col`、`label` |
| `values_seen` | 結果欄裡已經填過的值 |
| `rows` | 每一項在第幾列 |
| `replaced` | 每個名稱換掉幾處 |
| `leftover_template_name` | 表單的分頁裡還留著幾處公版的名稱 |
| `group_titles[]` | 沒有項次、當成群組標題的列：`row` 第幾列、`title` 寫了什麼、`cases` 下面有哪幾項；合併的儲存格多蓋住、當成空白列的，`cases` 是空的 |
| `near_misses[]` | 寫法不同、沒有換掉的名稱：`id` 哪一項、`field` 哪一欄（`path`、`action`、`expected`）、`text` 原文 |

- **識別碼**：`<類型>/<區段>/<名稱>#<第幾次出現>` 或 `case/<項次>`。同名的項目各有自己的識別碼。
- **`{遊戲商}`**：文字裡的遊戲商名稱一律存成 `{遊戲商}`，顯示時才換成這次的遊戲商。同一項 Case 換一間遊戲商測、或只有項次改了，雜湊不變，確認過的測法可以沿用。

### lists-seen.json

`lists.<清單名稱>`：`confirmed_at` 上次確認的時間、`items.<識別碼>` 的 `hash` 與 `label`。清單名稱是 `checklist/<類型>` 或 `cases`。

## 3. 檢查種類

每一種都由 AI 看畫面判定，金額也由 AI 自己算。種類只是說明用的標籤，寫在計畫的 `kind`：不決定誰判定，也不決定結果要寫什麼。事前確認一定是 `precheck`，其他項目選最接近的一種。

<!-- kinds:begin -->
| 代碼 | 名稱 |
|---|---|
| `visual` | 目視 |
| `text_match` | 文字比對 |
| `precheck` | 事前確認 |
| `money` | 下注金額 |
| `wallet_carry` | 額度帶入帶出 |
| `record_match` | 紀錄比對 |
| `report_field` | 報表欄位 |
| `flow` | 流程行為 |
| `blocked` | 應被擋下 |
| `unaffected` | 不應受影響 |
| `report_total` | 報表合計 |
<!-- kinds:end -->

### 一筆結果要寫什麼

每一種種類都一樣，寫在結果列（第 7 節）。沒有寫齊，寫入時就擋下，並說出要補什麼。

| 結果 | 必要內容 |
|---|---|
| 通過、未通過 | `observed.looked_at` 看了什麼、`observed.seen` 看到什麼，都要有字。有金額的，`seen` 寫出讀到的數字與算式 |
| 未通過 | 另外要至少一張截圖。其他的結果不用附 |
| 事前確認 | `verdict` 是 `answered`；`observed.answer` 是答案：是、否，或那一格在表單裡出現過的值 |
| 無此功能 | `observed.searched`：計畫列出的每一個地方都找過，每處寫 `place` 哪裡；那一處有附截圖時加上 `evidence` 第幾張（從 0 起） |
| 無法測試 | `reason_code`：下面「無法測試的原因」之一 |

`observed` 另外可以寫下面這幾個鍵。有寫的，程式只看型態，不看內容對不對：

| 鍵 | 寫什麼 |
|---|---|
| `bets` | 下注的明細，一注一個物件。每個值照畫面上的字寫成文字，沒讀到的寫 `null`，不推算 |
| `values` | 下注以外讀到的數字：名稱對應文字 |
| `shots` | 有附截圖時，每一張是什麼：文字的清單，順序與個數跟 `evidence` 相同 |
| `a`、`b` | 兩個地方的文字：各有 `where` 在哪裡看到、`text` 讀到的文字 |

- `bets` 每一注的鍵不限。報告認得這幾個，照這個順序印：`member` 會員、`game` 遊戲、`stake` 投注額、`before` 下注前餘額、`after` 結算後餘額、`win` 贏分、`bill_no` 注單號、`round_no` 局號、`at` 下注的時間、`note` 備註。其他的鍵接在後面。
- `a`、`b` 兩處的文字不同、結果卻寫通過時，照樣寫入，照 AI 寫的算。重算時加上 `texts_differ` 的註記（第 9 節），報告會列出來請人看一次。
- `observed` 其他的鍵原樣存，報告照原樣印。
- 複查代理（第 10 節）看得到 `bets`（不含每一注的 `note`）、`values`、`shots`，看不到 `looked_at`、`seen` 與其他的鍵。

有下注明細的一筆（寫成 `row.json`）：

```json
{"item_id": "case/3", "provider": "甲", "platform": "PC", "target": {"game": "遊戲一", "entrance": null},
 "kind": "money", "verdict": "pass", "reason_code": null, "note": "",
 "evidence": ["evidence/g1-before.jpg", "evidence/g1-after.jpg"],
 "observed": {
   "looked_at": "遊戲一，member01，下最低的 1.00 一注",
   "seen": "下注前 1,000.00，投注 1.00，贏分 0.50，結算後 999.50；1,000.00−1.00+0.50=999.50，相符。遊戲內的紀錄多一筆，局號 R1001",
   "bets": [{"member": "member01", "game": "遊戲一", "stake": "1.00", "before": "1,000.00", "after": "999.50", "win": "0.50",
             "bill_no": null, "round_no": "R1001", "at": "2026-12-29 15:02:11", "note": null}],
   "values": {"離開遊戲以後站點錢包的餘額": "999.50"},
   "shots": ["下注前：投注額與餘額", "結算後：餘額與贏分"]
 }}
```

看錯或寫錯的結果列不能改：再寫一筆完整的，加上 `corrects`（第 7 節）。

### 無法測試的原因

| 代碼 | 說明 |
|---|---|
| `no_win_in_rounds` | 輪數上限內沒有中獎 |
| `precondition_missing` | 缺前置條件，例如活動目前沒有進行 |
| `environment_down` | 環境不通：正常狀態下也失敗 |
| `bo_not_reported` | 後台到時限仍未回報：注結算以後等到時限再查，還是沒有注單 |
| `ingame_record_missing` | 遊戲內紀錄到時限仍未出現 |
| `balance_short` | 餘額不足，而且不能補 |
| `result_not_out` | 到時限還沒有開獎或結算 |

### 不會測的原因

| 代碼 | 說明 |
|---|---|
| `no_method` | 沒有測法 |
| `settings_off` | 需要改設定，但設定檔的 `TEST_ACCOUNTS` 是 `none` |
| `no_account` | 需要第二個會員，但這次沒有 |
| `other_site` | 要在別的站測，另外開一次。程式看不出來，請測試人員在確認畫面核對 |
| `tester_excluded` | 測試人員指定不測，要附原話 |

## 4. 計畫（plan.json）

由 AI 寫，`plan_validate.py` 檢查。每一項通不通過由 AI 看畫面判定，所以 `plan_validate.py` 只擋格式不對、跟清單或設定檔對不起來的計畫，不管這樣測夠不夠；可能測得太少的地方列在確認畫面，由測試人員核對（見這一節最後）。`entries[]` 與 `settings[]` 的每一筆只能有下面列的欄位，多寫別的鍵會被擋下。

`method.text`、`expect`、`fail_when`、`search_places` 要提到遊戲商時寫 `{遊戲商}`；寫了名稱、或很像名稱的字，都會被擋下。也不寫 Case 的編號（`case 3`、案例 3）或「同上」：表單增刪以後會變，記住的測法就指到別的 Case。這次的遊戲名稱、帳號、入口編號也盡量不寫：寫了照樣能測，但是 `plan_cache.py store` 不會記住那個做法（列在 `not_stored`），下次要重新寫。

| 欄位 | 說明 |
|---|---|
| `schema` | 固定是 1 |
| `snapshot_sha256` | 計畫依據的清單（`test-list.json` 的 `sha256`） |
| `platform` | 跟 `session.json` 的 `platform` 相同 |
| `members[]` | 這次用的會員：`name` 帳號、`role` 是 `main` 主要會員（剛好一個）或 `second` 第二個會員（沒有就不寫）、`agent` 上層代理，不知道是 `null` |
| `only` | 只測幾項時，列出那幾項的識別碼；測全部是 `null` |
| `providers[]` | 每間遊戲商：`name`、`type`、`entrances`、`total_games`、`games_evidence`、`games` |
| `providers[].entrances[]` | 入口：`id` 平台編號與排序（不重複）、`state` 狀態、`main` 是不是主要入口（剛好一個） |
| `providers[].total_games` | 大廳一共有幾款遊戲 |
| `providers[].games_evidence` | 大廳遊戲清單的檔案 `evidence/<檔名>`：`provider` 遊戲商、`games` 每一款遊戲的名稱、`captured_at` 讀取的時間。遊戲只用名稱辨認：多餘的空白要去掉，同名的在後面加編號分開 |
| `providers[].games[]` | 要測的遊戲：`name` 名稱、`role` 是 `main` 主要、`backup` 替補、`second_member` 第二個會員。回歸測試主要遊戲 5 款（大廳不到 5 款就全部）。新遊戲商每一款都是 `main`，沒有替補。沒有第二個會員時不列 `second_member`；有的時候要列，而且是一款不同的遊戲（新遊戲商每一款都是主要遊戲，就挑其中一款多寫一筆：那一款兩個會員都要下注）。第二個會員的遊戲只測範圍是 `game`、而且 `needs` 有 `bet` 的項目 |
| `settings[]` | 會改的後台設定；不改是 `[]`。設定檔的 `TEST_ACCOUNTS` 是 `none` 時一定是 `[]` |
| `entries[]` | 清單的每一項剛好一筆；`only` 有列時，剛好是那幾項加上判定它們的 Case |

計畫不寫投注額：由 AI 照規則選（每款遊戲先下最低的，再選幾種別款遊戲還沒下過的；這間遊戲商的遊戲合起來，每一種都下過），自己記在筆記，程式不抽。有任何會測、而且 `needs` 有 `bet` 的項目，這次就會下注。

每一筆 `settings[]`：

| 欄位 | 說明 |
|---|---|
| `id` | `S` 加數字，不重複 |
| `setting`、`level` | 改哪一種設定、改在哪一層：`member` 會員、`agent` 代理、`site` 整站的入口、`bill` 注單。可以改的只有 `scripts/checklist/codes.py` 的 `SETTINGS` 列的十種，各自只能改在它允許的 `level`；不在裡面的設定一律不改 |
| `timing` | `prepare` 是為了能開始測而改，整個測試期間都改著，最後改回（替測試帳號開的遊戲商留著，不用改回）；`test` 是為了測某幾項而改，測完馬上改回。`site` 與 `bill` 通常是 `test`：寫成 `prepare` 不擋，確認畫面會列出來 |
| `target` | `member` 是這次的會員帳號，`agent` 是代理帳號，都要在 `TEST_ACCOUNTS`；`site` 是入口編號，`providers` 那幾間遊戲商都要有這個入口，一筆只改一個入口；`bill` 不檢查，寫 `null` 就可以。改在代理的，程式看不出會員在不在它底下，列在確認畫面核對 |
| `providers` | 為哪幾間遊戲商而改：這次測的，至少一間、不重複 |
| `page` | 在後台的哪一頁改，照畫面上的名稱寫 |
| `to` | 改成什麼、測完怎麼改回。`page` 與 `to` 是印在確認畫面給測試人員看的文字，程式不比對後台的頁面 |
| `items` | 為了測哪幾項，要是計畫裡有的項目。`test` 卻沒有列，或列的項目不會測、`needs` 沒有 `settings`，都不擋，確認畫面會列出來 |
| `affects` | 可以不寫。改在 `agent` 時，代理底下各層、不在 `TEST_ACCOUNTS` 的帳號；底下的會員沒有列到的，確認畫面會列出來 |

每一筆 `entries[]`：

| 欄位 | 說明 |
|---|---|
| `id` | 清單的識別碼 |
| `scope` | 範圍：`game` 每款遊戲、`entrance` 每個入口、`provider` 整間遊戲商。要下注的項目沒有一項是 `game` 時不擋，確認畫面會列出來：只下過一款遊戲就會算測完 |
| `kind` | 檢查種類（第 3 節）的代碼。只是說明用的標籤，不影響誰判定：每一項都由 AI 看畫面判定，金額也由 AI 自己算。事前確認一定是 `precheck`、範圍是 `provider`，其他項目不能用 |
| `method` | `text` 是做法。`source` 是 `case` 照 Case，或 `supplement` 補測，由 AI 自己寫。全檢表項目只由 Case 判定的寫 `case`，自己測的寫 `supplement`；事前確認寫 `supplement` |
| `own_test`、`derive_from` | 全檢表項目：自己測，或由哪些 Case 判定；`own_test` 是 `false` 時只看那些 Case，適用的每一間遊戲商都要有；這一項自己寫的範圍、能力沒有人照著做。那些 Case 這次都要測；有一個不測，這一項要改成自己測，或也寫不會測 |
| `expect`、`fail_when` | 預期、什麼情況算未通過；兩個不能一樣 |
| `search_places` | 要找過哪些地方，才能說沒有這個功能 |
| `needs` | 需要的能力，照做法寫：`look` 看畫面、`mobile` 看手機版畫面、`bet` 下注、`reports` 讀報表、`second_account` 用第二個會員、`settings` 改後台設定、`activity` 站上要有活動。會測的項目寫了 `second_account`，這次就要有第二個會員；寫了 `settings`，`TEST_ACCOUNTS` 就不能是 `none`。項目的文字提到維護、關閉遊戲館、禁玩、禁止投注（下注）、峰頂、餘額上限、贈禮開關卻沒有 `settings`（只由 Case 判定的，看那些 Case），或有 `settings` 卻有適用的遊戲商沒有一筆 `settings[]` 的 `items` 列到它，都不擋，確認畫面會列出來 |
| `will_test`、`skip_reason`、`skip_quote` | 會不會測；不會測的原因（第 3 節）；測試人員指定不測時的原話。會測的項目，原因與原話是 `null` |
| `motion` | 動畫或視訊：看有沒有在動。測的時候隔一點時間看三次畫面 |
| `is_launch` | 「開啟遊戲」的項目：打不開就是這一項未通過，換替補遊戲也不會消失。有列替補的遊戲商至少要有一個；範圍是 `game`，而且要有自己的結果：全檢表項目只由 Case 判定時，標在那個 Case |
| `governs` | 只有事前確認：這一題答「是」時，哪些項目不能整間填無此功能 |

`plan_validate.py` 不擋、列在確認畫面請測試人員核對的（`plan_validate.to_check()` 給，`plan_render.py` 印；`plan_validate.py` 的輸出沒有它們）：

- 要下注的項目沒有一項是每款遊戲都測的。
- 項目的文字提到要改後台設定才看得出結果的字，計畫卻沒有要改設定；需要改設定，卻沒有一筆設定是為了測它而改的。
- 整站的設定或刪除注單寫成整個測試期間都改著；測完馬上改回的設定沒有寫是為了測哪一項，或列的項目不會測、`needs` 沒有 `settings`。
- 改在代理的設定，底下還有不在 `TEST_ACCOUNTS` 的會員沒有列在 `affects`。

### part.json

好幾站時，測法只寫在第一站的 `plan.json`。其他站各寫一份 `part.json`，`runs.py copy-plan` 用它加上第一站的每一項，寫出那一站的 `plan.json`，再檢查一次。四個鍵都要有，沒有就寫 `[]`；欄位同 `plan.json`：

| 欄位 | 說明 |
|---|---|
| `providers` | 那一站的入口與遊戲。不用寫 `type` |
| `members` | 那一站用的會員 |
| `settings` | 那一站要改的設定；`target` 是那一站的入口編號、會員或代理 |
| `entries` | 只寫要跟第一站不同的那幾項，每一筆都要寫完整；不重複 |

那一站的 `only` 由程式決定：清單裡有指定在那一站測的 Case（主測試項目、次項目、子項目有一格剛好是站點名稱），就只測那幾項；沒有的話，測試人員這次只選幾項時跟第一站相同，否則測全部。指定在那一站測、第一站寫要在別的站測（`other_site`）的項目，帶過去改成會測。

## 5. 確認紀錄（plan-approval.json）

由 `plan_approve.py` 寫入。計畫沒有問題、最後印出的確認畫面就是現在這份計畫（連文字都不能改過）、主機名跟設定檔相同、設定檔裡這一站的資料沒有改過，才能確認。

`plan-screen.json` 存著最後一次印的確認畫面：`lines` 印出的每一行、`plan_sha256` 整份計畫的雜湊、`content_sha256` 畫面內容的雜湊（不含清單跟上次確認的比較：同一次的另一站先確認以後，比較的結果會變，看過的畫面還是算數）。用 `--same-as` 印的另外有 `same_as`：`folder` 是第一站的資料夾名稱、`plan_sha256` 是當時第一站計畫的雜湊；第一站的計畫之後改了，這一次印的就不算。

| 欄位 | 說明 |
|---|---|
| `plan_sha256` | 確認時整份計畫的雜湊。用來核對 `plan-approved.json` 就是確認時的那一份 |
| `scope_sha256` | 確認時計畫範圍的雜湊：整份計畫去掉每一項的 `method`、`expect`、`fail_when`、`search_places`、`kind`。之後比的是它 |
| `snapshot_sha256`、`config_sha256`、`tabs_sha256` | 確認時清單、`config.json`、`lists/tabs.json` 的雜湊 |
| `games_sha256.<遊戲商>` | 確認時大廳遊戲清單裡遊戲名稱的雜湊，排序以後算：不管順序，也不管讀取的時間。讀不到是 `null` |
| `screen_sha256` | 測試人員看過的那一份 `plan-screen.json` 的雜湊 |
| `mode`、`book`、`hosts` | 測試種類、表單的 `id` 與 `title`、主機名（`front` 前台、`admin` 後台） |
| `session_dir` | 資料夾位置；搬動或複製就不適用 |
| `quote`、`approved_at` | 測試人員的原話、時間 |

確認時，整份計畫另存成 `plan-approved.json`，跟確認紀錄一起換。重新確認要加 `--replace`，舊的紀錄附加到 `plan-approval-history.jsonl`。

之後每次寫入結果與裁決、記下要改的設定、填表、登記 Bug 以前都重新核對，不同就擋下，說出代碼：

| 代碼 | 說明 |
|---|---|
| `not_approved` | 計畫還沒有經過測試人員確認 |
| `plan_changed` | 計畫的範圍在確認後改過（比 `scope_sha256`）：遊戲商、入口、遊戲、會員、`only`、要改的設定，每一項的 `scope`、`needs`、會不會測與不測的原因、`motion`、`is_launch`、由哪些 Case 判定、`governs`，以及項目的增減 |
| `approved_plan_changed` | `plan-approved.json` 不見了、讀不出來，或跟 `plan_sha256` 不同 |
| `snapshot_changed`、`config_changed`、`tabs_changed` | 清單存檔、`config.json`、`lists/tabs.json` 在確認後被改過 |
| `games_changed` | 大廳遊戲清單裡的遊戲跟確認時不同，或那個檔案不見了、讀不出來。重新讀過、遊戲相同就不算 |
| `mode_changed`、`book_changed` | 測試種類、表單跟確認時不同 |
| `env_changed` | 設定檔（`.env`）現在寫的，跟這次開始時不同，或設定檔讀不到。只比這一站的前台主機名、後台主機名與 `TEST_ACCOUNTS`（帳號不管順序）；公版的連結、放 Bug 截圖的資料夾之後改了不算 |
| `moved` | 資料夾是搬動或複製來的 |
| `host_changed` | 瀏覽器的前台或後台主機名跟設定檔不同；有給主機名時才核對 |

只改每一項的文字（`method`、`expect`、`fail_when`、`search_places`、`kind`）不用重新確認，照樣可以寫入。`plan_approve.reworded()` 列出改了哪幾項：`id` 哪一項、`field` 哪一欄、`was` 確認時的值、`now` 現在的值；報告「確認後改過文字的項目」照它列。改了 `expect` 或 `fail_when` 的項目，以前的結果不再算數（第 7 節的 `basis_sha256`）；只改 `method` 或 `kind` 的照樣算數。`search_places` 多列了地方的，以前的無此功能沒有找過那裡，也不再算數。

## 6. 沿用的測法（plan-cache.json）

`items.<項目內容的雜湊>`：`scope`、`kind`、`method`、`own_test`、`expect`、`fail_when`、`search_places`、`needs`、`motion`、`is_launch`，以及 `derive_from_hashes`、`governs_hashes`（指到的項目的雜湊）、`stored_at`。會不會測、不測的原因與原話不記。

`plan_cache.py store` 記的是確認時的那一份（`plan-approved.json`），不是現在的 `plan.json`：確認以後才改的做法與預期，測試人員沒有看過，不記。那一份跟確認紀錄的 `plan_sha256` 不同時，什麼都不記。文字裡寫了這次的遊戲名稱、帳號或入口編號的測法也不記，列在輸出的 `not_stored`。

## 7. 結果與裁決（checks.jsonl）

一行一筆，只能由 `checks_append.py` 寫入，寫過的不改不刪。`type` 決定是哪一種。

### 結果列（`type` 是 `row`）

| 欄位 | 說明 |
|---|---|
| `seq`、`ts` | 編號、寫入時間；由程式給 |
| `item_id`、`provider`、`platform` | 哪一項、哪間遊戲商、跟計畫相同的平台 |
| `label` | 寫入當時這一項的名稱，遊戲商寫成 `{遊戲商}`；清單改過以後，報告照這個名稱列；由程式填 |
| `target` | 對象：`game` 哪款遊戲、`entrance` 哪個入口；整間測一次的兩個都是 `null` |
| `kind`、`scope` | 檢查種類（要跟計畫相同）；寫入當時計畫的範圍，由程式填 |
| `basis_sha256` | 這一筆還算不算數的依據，由程式填：寫入當時這一項的內容、範圍、預期、未通過的情況、`motion`、是不是只由 Case 判定、要不要手機版與第二個會員（`needs` 的 `mobile`、`second_account`）、主要入口，合起來的雜湊。之後清單或計畫改了其中一樣，這一筆就不算數。做法的文字與種類不算在裡面 |
| `verdict` | `pass` 通過、`fail` 未通過、`no_feature` 無此功能、`cannot_test` 無法測試；事前確認是 `answered`。就是 AI 寫的，程式不改 |
| `observed` | 實際看到的，要寫什麼見第 3 節 |
| `evidence[]` | 附的截圖，沒有附是空的：`path`、`mtime` 與 `mtime_epoch` 檔案時間、`sha256` |
| `reason_code` | 無法測試的原因；其他是 `null` |
| `note` | 補充說明；有 `corrects` 時是更正的原因 |
| `corrects` | 這一筆更正了哪幾筆結果列的編號；沒有是 `[]` |
| `method` | 計畫裡這一項的 `method.source`；由程式填 |

寫入時給程式的檔案（`row.json`）只寫 `item_id`、`provider`、`platform`、`target`、`kind`、`verdict`、`observed`、`evidence`、`reason_code`、`note`，要更正時加 `corrects`；`evidence` 只寫路徑（`evidence/<檔名>`），不附截圖可以不寫。可以是一筆，也可以是好幾筆的清單：全部檢查過才一起寫，有任何一筆不行就一筆都不寫，並說出是第幾筆。

附的截圖要是 png、jpg 或 webp，直接放在 `evidence/` 裡、不分子資料夾，而且是這次測試建立以後才有的。`look.jpg`、`look-1.jpg`、`film-1.jpg` 這種檔名是看畫面用的暫存檔，不能附。同一張截圖不能當成同一項同一個對象的第二次觀測；重新操作後要存成新的檔名。重新截的圖內容剛好完全相同時可以寫入，會註記 `same_image`，列在報告最前面。「開啟遊戲」與動畫的項目（`is_launch`、`motion`），內容已經當成別款遊戲證據的截圖不能再用來證明通過或無此功能（無此功能至少一張是這款遊戲自己的就可以）；其他項目可以共用，例如同一注的截圖可以證明好幾項。

**更正**（`corrects`）：看錯或寫錯的結果列，用新的一筆更正。

- 只能更正已經寫入、同一項、同一間遊戲商、同一個對象的結果列；裁決與同一個檔案裡還沒寫入的不行。`note` 要寫原因。
- 一筆只能被更正一次。已經被更正過的，要更正的是更正它的那一筆。
- 被更正的不再算數（第 9 節的 `corrected`），它用過的截圖這一筆可以再用。更正的那一筆之後不算數了，被更正的也不恢復。
- 複查不同意以後才寫的更正，照它寫的算，不用再複查（第 10 節）。

### 裁決（`type` 是 `ruling`）

| 欄位 | 說明 |
|---|---|
| `seq`、`ts`、`item_id`、`label`、`provider`、`scope`、`basis_sha256` | 同結果列 |
| `target` | 只裁決一款遊戲或一個入口；兩個都是 `null` 時裁決整項 |
| `verdict`、`answer` | 測試人員決定的結果；事前確認是 `answered` 加上答案 |
| `quote` | 測試人員的原話 |
| `based_on[]` | 裁決當時依據的結果列：`seq`、當時的 `valid`、`verdict`、`answer`（同第 9 節），以及複查當時是不是不同意 `disagreed`。之後多了或少了結果列，或這幾筆的值變了，就要重新確認 |
| `covers` | 裁決整項時，當時整項包含哪些部分：`<識別碼>`（它自己、判定它的 Case）的 `basis_sha256` 與 `targets` 要測的遊戲或入口（`-` 是整間測一次）。之後變了就要重新確認。只裁決一款遊戲或一個入口時是 `null` |

### 作廢的行（`type` 是 `void_line`）

`log` 哪一個紀錄檔（`checks.jsonl`、`plan-changes.jsonl`、`audit.jsonl`、`settings-journal.jsonl`、`findings.jsonl`、`bugs.jsonl`）、`line` 讀不出來的行號、`line_sha256` 那一行的雜湊、`quote` 測試人員的原話，以及 `ts`。只有讀不出來的行可以作廢。

### decisions.json

`no_feature.<站點>|<遊戲商>|<項目雜湊>`：`quote`、`at`。之後同站同遊戲商測到同一項沒有這個功能時，不用再請測試人員看。那一次只要有遊戲是通過或未通過，就照樣要看；測試人員對這一項有別的裁決時，這裡的紀錄會刪掉。

## 8. 計畫變更（plan-changes.jsonl）

每一筆都有 `type` 與 `ts`。

| `type` | 欄位 |
|---|---|
| `skip` 這次不測、`unskip` 改回要測 | `item_id`、`label` 與 `item_hash` 當時這一項的名稱與內容的雜湊、`provider`（`null` 是全部遊戲商）、`quote`。以最新的一筆為準；清單改過、雜湊不同時不再適用 |
| `substitute` 換替補 | `provider`、`from` 打不開的遊戲、`to` 替補。同一個 `is_launch` 的項目在那款遊戲算數的未通過要有三次。打得開（通過，或測試人員裁決通過）以後重新算，最後一次打得開的不能換；測試人員裁決這款未通過時，之前的未通過全部算（對整項裁決未通過，不算對這款遊戲的裁決）。被更正的結果列不算。計畫改過以後，`from` 不再要測、或 `to` 不是計畫的替補時不再適用 |

## 9. 驗證結果（checks-validated.json）

每次從 `checks.jsonl` 與現在的計畫、清單、截圖檔重算。結果就是 AI 寫的：這裡只看該寫的有沒有寫齊、附的截圖還在不在、清單與計畫有沒有改過、有沒有被更正。`generated_at` 是重算的時間，`checks_sha256` 是當時那個檔案的雜湊。

| 欄位 | 說明 |
|---|---|
| `rows[]` | 每一筆結果列，欄位見下表 |
| `open` | 要重測的結果的編號：不算數，那個對象現在還要測，之後沒有算數的結果、也沒有裁決。被更正的不在這裡 |
| `bad_lines`、`voided_lines` | 紀錄檔裡讀不出來的行；已經作廢的行。都有 `log`、`line`，作廢的另有 `quote` |
| `rulings`、`stale_rulings` | 有效的裁決；清單或計畫改過、不再適用的裁決 |
| `counts` | 筆數：`rows`、`valid`、`rejected` 不算數（被更正的也在裡面）、`open`、`late` 事後補登、`bad_lines` |

`rows[]` 的每一筆：

| 欄位 | 說明 |
|---|---|
| `seq`、`ts` | 結果列的編號、寫入時間 |
| `key` | 項目、遊戲商、遊戲、入口 |
| `kind` | 結果列寫的檢查種類 |
| `evaluated` | 該寫的都寫齊了、有結果 |
| `valid` | 算不算數：`problems` 是空的。截圖後來被改過或不見的，有結果但不算數 |
| `verdict`、`answer` | 結果；事前確認的答案。不算數而且沒有結果的，`verdict` 是 `null` |
| `allowed` | 事前確認可選的答案；其他是 `null` |
| `evidence` | 證據檔的路徑 |
| `problems` | 不算數的原因，代碼見下表 |
| `flags`、`same_images` | 註記；跟之前的觀測內容完全相同的是哪幾張截圖 |
| `row_sha256` | 這一筆內容的雜湊（不含編號與時間） |
| `needs_audit` | 要不要複查。平常都是 `false`；測試人員說這次要複查時，算數而且有附截圖的是 `true`（第 10 節） |
| `corrects`、`corrected_by` | 這一筆真的更正了哪幾筆；被哪一筆更正，沒有是 `null` |

`problems` 的代碼：

| 代碼 | 說明 |
|---|---|
| `evidence_missing` | 未通過沒有附截圖 |
| `search_incomplete` | 該找的地方沒有找完 |
| `reason_missing` | 沒有寫無法測試的原因 |
| `observed_missing` | 沒有寫看了什麼、看到什麼 |
| `answer_not_allowed` | 答案不在可選的答案裡 |
| `verdict_not_allowed` | 這種檢查不能填這個結果：事前確認只能是 `answered`，其他的只能是四種結果 |
| `evidence_changed` | 證據檔在登記後被改過或不見了 |
| `entry_changed` | 清單或計畫改過，這筆不再算數：項目的內容或判斷方式跟寫入時不同，或這間遊戲商現在不測這一項（類型改過、從計畫拿掉） |
| `corrected` | 後來的一筆用 `corrects` 更正了它，這筆不再算數；`corrected_by` 是更正它的那一筆的編號。更正的那一筆之後不算數了，這一筆也不恢復 |

前八個是該寫的沒有寫齊。寫入時就會擋下，所以多半是舊版寫的列；計畫後來多列了要找的地方時，以前的無此功能也會變成 `search_incomplete`。

`flags` 只加註，照樣算數，報告會列出來：`texts_differ` AI 寫通過，但 `observed` 的 `a`、`b` 兩處文字不同；`late_write` 寫入時間比證據晚 30 分鐘以上；`same_image` 有截圖的內容跟同一項、同一個對象之前的觀測完全相同（已經被更正的那幾筆不算），是哪幾張列在 `same_images`。

## 10. 複查

平常不複查：結果寫好就算。測試人員說這次也要複查（`review.json` 的 `on` 是 `true`），算數而且有附截圖的結果才都要複查過；沒有附截圖的不複查，複查看不到東西。有附截圖而不用複查的只有一種：複查不同意以後，AI 重看截圖、用 `corrects` 寫的更正（它更正的那一筆複查不同意過，而且不同意是在這一筆寫入以前記下的）。更正寫在複查結果出來以前的，照常複查。先後看編號（`audit.jsonl` 的 `last_seq`），不看時間，同一秒寫的也分得出來。

### audit/package-&lt;編號&gt;/package.json

`package` 是第幾包。`entries[]`：`audit_id` 包裡的編號、`provider`、`target`、`item`（`name`、`text`、`fail_when`、`search_places`）、`question`（`verdict` 判斷結果、`answer` 選答案）、`allowed` 可選的答案、`files` 截圖複本、`captions` 每一張截圖是什麼（結果列的 `observed.shots`，沒寫是 `null`）、`numbers` 執行的代理從畫面抄下來的數字。

`numbers` 一律有兩個鍵：`bets` 是下注的明細（`observed.bets`，每一注不含 `note`），`values` 是其他讀到的數字（`observed.values`）；沒有寫的是 `null`。包裡沒有原本的結果，也沒有 `looked_at`、`seen` 與 `observed` 其他的鍵。金額的項目，複查代理從截圖讀出數字、自己算一次，再跟 `numbers` 對；截圖上看不到那個數字就是 `cannot_judge`。

一包最多 30 筆，混入的空白圖另計。同一項同一個對象的第二次觀測放到下一包。

`audit/.key-<編號>.json` 記著 `package` 第幾包、`planted` 哪些是混入的、`real` 真的項目對應的結果列（`seq`、`row_sha256`）與原本的結果（`expected`）、`void` 這一包是不是作廢；複查代理不能看。混入的空白圖只有判讀成 `cannot_judge` 才算抓到，否則這一包就作廢，不能再比對。

### readings.json

複查代理寫的判讀，每一項剛好一筆：`audit_id`、`reading`、`seen` 看到什麼、`reason` 理由，都是文字。`reading` 是四種結果或可選的答案，看不出來是 `cannot_judge`。

### audit.jsonl

| 欄位 | 說明 |
|---|---|
| `seq`、`row_sha256` | 複查的是哪一筆結果 |
| `state` | `agree` 同意、`disagree` 不同意 |
| `reading`、`seen`、`reason` | 複查代理的判讀 |
| `package`、`planted`、`ts` | 第幾包、混入幾個樣本、記下的時間 |
| `last_seq` | 記下時 `checks.jsonl` 最後一筆的 `seq`：編號比它大的結果列與裁決，就是這次複查以後才寫的。以前的紀錄沒有這一欄，只看 `ts`，同一秒的當成分不出先後 |

同一筆複查過不只一次時，有一次不同意就是不同意。不同意的只記錄，不改原本的結果。

### review.json

測試人員說這次也要複查，或後來說不用了，由 `audit.py on`、`audit.py off` 寫的；沒有這個檔就是不複查。

| 欄位 | 說明 |
|---|---|
| `schema` | 固定是 1 |
| `on` | `true` 要複查，`false` 不用了 |
| `quote` | 他的原話 |
| `ts` | 記下的時間 |

不用了以後，還沒複查的照 AI 寫的算，不再列成待複查；已經複查過、看到的不同的，照常要更正。報告的「這次沒有涵蓋」會寫複查了多少。

## 11. 狀態

`status.py` 每次從紀錄重新算，不手寫。每一筆結果通不通過是 AI 寫的；這裡只決定幾筆合起來算什麼、還差哪一步。

| 代碼 | 名稱 | 說明 |
|---|---|---|
| `pass`、`fail`、`no_feature`、`cannot_test` | 通過、未通過、無此功能、無法測試 | 已經有結果 |
| `answered` | 已回答 | 事前確認有答案 |
| `not_tested` | 沒測 | 沒有算數的結果，或不會測 |
| `unaudited` | 待複查 | 有結果，複查代理還沒看 |
| `pending_human` | 待人工確認 | 要測試人員決定 |
| `excluded` | 指定不測 | 測試人員指定這次不測 |

### 一項在一個對象上的狀態

對象是一款遊戲、一個入口，或整間遊戲商。依序判斷，先符合的決定：

1. 有裁決：照最新的裁決。裁決後又有新的結果列，或依據的那幾筆變了（包括複查後來不同意），就是待人工確認。
2. 沒有算數的結果列：沒測。被更正的列不算數。
3. 先未通過、後通過：待人工確認。未通過只出現一次：沒測，要再測一次。一次無此功能、一次通過，或事前確認前後答案不同：待人工確認。看得出是哪一筆寫錯的，用 `corrects` 更正它，就不會到這裡。
4. 有一筆的截圖被改過或不見了，而且把它算進去結果會不同：待人工確認。
5. 其他取最差的結果：未通過、無法測試、無此功能、通過。這次要複查時，決定結果的那幾筆裡，有附截圖的都要複查過，還沒複查是待複查。複查不同意：沒測，原因是 `auditor_disagrees`。這種不用重測，也不問測試人員：AI 重看截圖，用 `corrects` 再寫一筆，照它寫的算。
6. 第一次判定無此功能：直接是無此功能，原因是 `first_no_feature`，報告列在「判定沒有這個功能的（請看一次）」。以前記住過（`decisions.json`）、這一次也沒有任何遊戲通過或未通過的，沒有原因，不再列。

### 合成一項的狀態

- 逐款遊戲的項目看每款主要遊戲，換過替補的看替補；`is_launch` 的項目另外保留原本打不開的那一款。逐款遊戲、而且要下注的項目，第二個會員的遊戲也要有結果。逐個入口的項目只看主要入口。
- 有任何一個是未通過、待人工確認、待複查、沒測，就是它（照這個順序）；其餘有一個通過就是通過；全部無此功能才是無此功能；全部無法測試時待人工確認，已經由測試人員逐個裁決過的就是無法測試。
- 只有一個對象、而且是無法測試時，也是待人工確認。這兩種，還沒裁決過的對象都標成待人工確認；整項因為 Case 算在未通過時，也還是要測試人員確認。
- 全檢表的一項由自己的結果與 `derive_from` 的 Case 合起來，規則相同。
- 事前確認答「是」的功能，`governs` 列出的項目不能整間是無此功能，改為待人工確認。測試人員裁決整項無此功能時已經答「是」的，照裁決；裁決以後才變成「是」的，或那一題的結果列在裁決以後才被更正的，要重新確認。
- 對整項的裁決優先於以上規則；只有裁決無此功能或無法測試、而判定它的 Case 有未通過的，整項還是未通過。之後要測的遊戲、入口或依據的 Case 變了，它或它的 Case 多了結果列、依據的那幾筆變了，或又對其中一部分做了不同的裁決，就是待人工確認。
- 測試人員指定不測的是指定不測；計畫寫明不會測的是沒測，原因是第 3 節「不會測的原因」的代碼。

### 原因

| 代碼 | 說明 |
|---|---|
| `new_rows_after_ruling` | 裁決後又有新的紀錄 |
| `ruled_rows_changed` | 裁決依據的紀錄後來變了 |
| `ruled_scope_changed` | 裁決後，要測的遊戲、入口或依據的 Case 變了 |
| `newer_ruling_on_a_part` | 裁決整項之後，又對其中一部分做了不同的裁決 |
| `ruled` | 測試人員裁決 |
| `rows_rejected` | 紀錄被拒絕 |
| `entry_changed` | 清單或計畫改過，以前的結果不算，要重測 |
| `entrance_changed` | 主要入口換過，從舊入口測的結果不算，要重測 |
| `no_valid_row` | 還沒有紀錄 |
| `fail_then_pass` | 先未通過後通過 |
| `fail_not_reproduced` | 未通過只出現一次，還沒重現 |
| `answers_differ` | 前後答案不同 |
| `no_feature_and_pass` | 一次說沒有這個功能，一次說通過 |
| `lost_evidence_differs` | 有一筆截圖被改過或不見了，它的結果跟其他的不同 |
| `auditor_disagrees` | 複查看到的不同：重看截圖，用 `corrects` 再寫一筆 |
| `first_no_feature` | 第一次判定沒有這個功能，請看一次 |
| `cannot_test_unconfirmed` | 無法測試，待確認 |
| `all_cannot_test` | 每款遊戲都無法測試 |
| `precheck_says_exists` | 事前確認說有這個功能 |
| `no_plan_entry` | 計畫裡沒有這一項 |

## 12. 完成度（status.json）

| 代碼 | 說明 |
|---|---|
| `complete` | 每一項都有結果，要測的每一款遊戲也都有；沒有讀不出來的行、確認紀錄相符、沒有要重測的結果、後台設定沒有還沒改回的。要在別的站測的不影響。第一次判定的無此功能算有結果 |
| `complete_with_exclusions` | 同上，但有測試人員指定不測的項目 |
| `incomplete` | 其餘，原因在 `reasons`。未完成只是顯示出來，不擋任何指令 |

`providers.<遊戲商>`：

| 欄位 | 說明 |
|---|---|
| `type`、`completion` | 遊戲商類型、完成度 |
| `can_do` | 還有幾件事可以做：還沒有結果（沒測、待複查、待人工確認）、有結果要重測，或還有遊戲、入口沒有結果的項目數；後台有設定還沒改回再加 1。計畫寫明不會測的、指定不測的、要在別的站測的不算 |
| `reasons` | `not_tested`、`unaudited`、`pending_human` 各幾項（要在別的站測的不算）；`failed_unfinished` 未通過、但還有遊戲或入口沒有結果的項數；`rejected_rows` 不算數的結果列（被更正的不算在裡面）、`to_redo` 其中要重測的（第 9 節的 `open`）、`late_writes` 事後補登、`bad_lines` 讀不出來的行；`approval` 確認紀錄不符的代碼（第 5 節，`env_changed` 不列：設定檔之後會改去測別的，不影響這一次）；`settings_open` 還沒改回的設定的編號 |
| `counts` | 全檢表 `checklist`、Case `cases`、事前確認 `prechecks` 各狀態的項數 |
| `checklist`、`cases`、`prechecks` | 每一項的 `state`、`reason`、`targets`（各對象的 `state`、`reason`、`rows` 結果列編號；整間測一次的對象名稱是 `-`）、`unfinished`（還沒有結果的遊戲或入口；對整項決定過的是空的）、`to_test`（其中沒測、要去測的）、`to_correct`（其中複查看到的不同：不用重測，重看截圖、用 `corrects` 再寫一筆；不會同時在 `to_test`）。事前確認另有 `answer`，全檢表另有 `parts`（`own` 自己的狀態、`cases` 各 Case 的狀態） |
| `settings` | `changed` 這一站記過幾筆後台設定、`open` 還沒改回的編號（第 13 節）。設定不分遊戲商：同一站的每一間都列同一份 |
| `other_games` | 不影響結果的遊戲（被換掉的、替補、第二個會員的），有算數的結果才列：`<遊戲>.<識別碼>` 的 `state`、`reason`、`rows` |
| `other_entrances` | 主要入口以外的入口，寫法同上；不影響完成度 |
| `sampled` | `main` 計畫的主要遊戲、`substitutes` 換過的替補（`from`、`to`）、`total_games` 大廳的遊戲數 |

`generated_at` 是計算的時間，`inputs` 是當時 `checks.jsonl`、計畫、清單的雜湊（`checks_sha256`、`plan_sha256`、`snapshot_sha256`）。`status.py --list` 列出每一次測試的資料夾 `session`、`created_at`、`mode`、遊戲商 `providers`、有沒有確認 `approved`、`completion`、`can_do`；檔案讀不出來的，`error` 說是什麼問題。

報告 `summary-<遊戲商>.md` 由 `summary.py` 從上面的檔案，與設定、登記 Bug、填表的紀錄產生，跟 `status.json` 一起寫入：有一個被別的程式開著、寫不進去時，全部維持原本的內容。報告只把紀錄排成文字，不計算、不比對。報告是 markdown；清單、畫面與原話裡的符號（例如 `<`、`*`）前面加了反斜線，開啟後照原樣顯示。

- 開頭：這是哪一站的（好幾站時）、確認紀錄不符的說明、完成度、設定、Bug、填表、產生時間。設定那一行有三種寫法：這次沒有改後台設定；改過幾筆、哪幾筆還沒改回；改過幾筆、沒有還沒改回的。接著是要請人看一次的：事後補登、跟之前的觀測內容完全相同的截圖、AI 寫通過但抄下的兩處文字不同、被拒絕的列。再來是各狀態的項數。
- 章節照這個順序，沒有內容的不寫：未通過、沒測（複查看到的不同接在這裡）、還沒改回的設定、待複查、待人工確認、無此功能與無法測試、判定沒有這個功能的（請看一次）、AI 更正過的、其他發現、Bug、表單、確認後改過文字的項目、測試人員的裁決與指定不測、其他遊戲與入口、這次沒有涵蓋、每一項的結果。
- 「這次沒有涵蓋」每次都寫，第一行固定是：每一項通不通過與金額都由 AI 看畫面判定，程式沒有另外計算或比對。
- 「每一項的結果」列出每一項、每個對象的狀態、依據的那一筆看到什麼與截圖。

好幾站時，`runs.py report` 另外寫一份全部站點的報告：每一站做到哪裡（後台還有哪幾筆設定沒改回也寫在這裡），以及有任何一站不是通過的項目，一站一欄。

## 13. 後台設定的紀錄（settings-journal.jsonl）

改一筆設定以前先執行 `settings.py open` 記下，記下來了才改；改回以後執行 `settings.py close`。程式只記錄，不讀後台的頁面、不比對內容：有沒有改對、有沒有改回，由 AI 看畫面，把看到的值寫下來；不用附截圖。

`open` 的檔案（`setting.json`）：

```json
{"setting": "S1", "page": "遊戲維護設定", "target": "9001/1",
 "cells": [{"name": "狀態", "from": "關", "to": "開"}],
 "note": "", "restore": true}
```

| 欄位 | 說明 |
|---|---|
| `setting` | 計畫 `settings[]` 的 `id`；計畫沒有列的設定不改 |
| `page`、`target` | 在後台的哪一頁、改哪個對象，照畫面寫 |
| `cells[]` | 改的每一格，至少一格：`name` 欄名、`from` 原本的值、`to` 改成什麼，都照畫面上的文字寫。新增一筆、額度增減、刪除注單也用同一種寫法 |
| `shots` | 改以前那一頁的截圖 `evidence/<檔名>`。不用附，可以不寫；原本的值在 `cells` 的 `from` |
| `note` | 說明；可以不寫 |
| `restore` | 可以不寫，預設 `true`。`false` 是不用改回的（例如補測試額度、替測試帳號開這間遊戲商）：記下來，但不算還沒改回 |

紀錄先寫共用資料夾的那一份，讀回來確認，再寫測試階段資料夾的那一份；這個資料夾的行，兩份相同。一行一筆，寫過的不改不刪：

| 欄位 | 說明 |
|---|---|
| `type` | `open` 記下一筆、`close` 結案 |
| `id` | 這一筆設定的編號 `T1`、`T2`…，照記下的順序；`close` 寫的是它結案的那一筆 |
| `session`、`site`、`admin_host` | 記下時資料夾的位置、站點名稱、後台主機名 |
| `seq`、`ts` | 這個資料夾的第幾行、時間 |
| `shots[]` | 有附的截圖：`path`、`mtime`、`sha256`。`open` 是改以前的，`close` 是改回以後的 |
| `note` | 說明 |
| `setting`、`timing`、`page`、`target`、`cells`、`restore` | 只有 `open`：同上面的檔案；`timing` 是計畫那一筆寫的 `prepare` 或 `test` |
| `left` | 只有 `close`：測試人員決定不改回時的原話（`--left`）；改回的是 `null` |

還沒改回的，是 `restore` 是 `true`、還沒有 `close` 的那幾筆。記下以後沒有改成的也要 `close`。資料夾已經刪掉的，只能由測試人員決定結案（`--left`，不給截圖）。`status.json` 的 `settings` 與報告「還沒改回的設定」用的是同一份紀錄。

## 14. 清單沒有的問題與 Bug

Bug 的紀錄都放在第一站的資料夾；`findings.jsonl` 各站記各站的。

### finding.json 與 findings.jsonl

測試中看到、不屬於任何項目的問題，寫成 `finding.json`，用 `bugs.py finding` 記下：

```json
{"provider": "甲", "game": null, "place": "大廳的公告", "seen": "公告的圖沒有顯示", "shots": ["evidence/lobby.jpg"]}
```

五個鍵都要有，不能多：`provider` 遊戲商、`game` 哪款遊戲（沒有是 `null`）、`place` 在哪裡、`seen` 看到什麼（跟下注有關的，金額、帳號、注單號也寫在這裡）、`shots` 截圖，至少一張。`findings.jsonl` 每一行多 `id`（`F1`、`F2`…）與 `ts`。

### 一個問題的名稱與狀態

一個問題是一間遊戲商的一項，好幾款遊戲、好幾站都有的合成一筆。它的名稱 `key` 是 `<遊戲商>:<識別碼>`；清單沒有的問題是 `<遊戲商>:F<編號>@<站點>`。`bugs.py propose` 列出每一個問題現在的 `state`：

| 代碼 | 說明 |
|---|---|
| `to_write` | 確定的，還沒寫說明 |
| `written` | 寫好了，還沒登記；已經登記過的，是要補的還沒補上去 |
| `in_batch` | 已經做成一批，還沒核對完 |
| `registered` | 已經登記 |
| `add_site` | 已經登記，後來另一站也看到 |
| `removed` | 測試人員刪除：登記過，後來表單上沒有那一列了。不再登記，也不用問他原因 |
| `to_do` | 還沒測完：要再測一次、還沒複查，或複查看到的不同還沒更正 |
| `ask` | 要請測試人員決定 |
| `declined` | 測試人員決定過不登記；以前的測試登記過、被他從表單刪掉的，與這次併到刪掉的那一筆的，也算 |
| `not_a_bug` | 不算 Bug |
| `same_as` | 跟另一筆相同，不另外登記 |

確定的：同一個對象未通過兩次以上，或測試人員裁決未通過；同一項在兩個以上的對象各看到一次的也算。這次要複查時，還要複查都同意。

測試人員刪掉的（`removed`）由 `bugs.py rows` 看：每次執行都找登記過的那幾筆還在不在剛讀的 Buglist 上，沒有要登記的也看。

- 編號與說明都找不到，才算刪掉。他改寫了說明、改了編號、把那一列換了位置，都不算；編號還在、內容完全不同的，當成他改寫過。
- 看不出來的不標，寫在 `notes`：有隱藏的列；或最後一筆下面的列沒有讀到（最後面的可能被篩選掉），看到的編號又沒有比它大的，或沒有照順序排。用的擷取檔比上次核對還早時，這次不看。
- 標了以後，那一列又出現在表單上（說明相同；或編號相同、說明很像），改回 `registered`。
- 不會把它寫回表單，之後在別款遊戲、別站看到也一樣。測試人員說還是要登記，用 `bugs.py decide --register yes`：從寫說明開始，用新的編號。

### bug.json

`bugs.py write` 的檔案，一次寫一個問題。`key` 之外，三種寫法選一種；沒有用到的欄位不要寫，也不能寫 `null`：

```json
{"key": "甲:case/3", "type": "遊戲", "text": "結算後的餘額比應該的少 1.00", "shots": ["evidence/g3-after.jpg"],
 "bill_nos": ["N100"], "round_nos": ["R7"], "member": "member01", "bet_date": "2026-12-29"}
```

| 欄位 | 說明 |
|---|---|
| `key` | 哪一個問題，照抄 `bugs.py propose` 印的 |
| `type`、`text`、`shots` | 新的一筆：Buglist 的類型（那一欄用過的；用過公版的選項，公版的其他選項也可以）、問題本身（一到兩句話，不能有 `=`、`&`、`;`，不用遊戲商開頭）、截圖（至少一張，別站的寫完整路徑） |
| `repeat` | 測試站複現：`可複現` 或 `無法複現`，由 AI 選。沒有寫就是 `可複現`，因為確定的都看到過兩次。這一欄用別的選項的表單，寫那一欄用過的 |
| `device` | 裝置：`PC`、`MOBILE`，或兩種都看到同一個問題的 `PC/MB`。沒有寫就是這次測的那一種；類型是後台畫面的是 `PC`。公版的 Buglist 有「裝置」這一欄；表單少了它，`bugs.py rows` 會在 `notes` 提醒。跟表單上的一列相同（`same_as` 是列號）時也可以寫：那一列只寫另一種的，`bugs.py rows` 把它改成 `PC/MB`。併到這次另一筆的，寫在那一筆，這裡不要寫 |
| `different` | 程式說跟另一筆很像、其實不同時，寫不同在哪裡 |
| `bill_nos`、`round_nos`、`member`、`bet_date` | 跟下注有關的問題：注單號、局號的清單，下注帳號，日期（`2026-12-29` 或 `2026/12/29`；有注單號寫注單的日期，沒有就寫下注的日期）。AI 看畫面照抄，程式只排成說明後面的幾行，不查任何紀錄。四個只要寫了一個，`member` 與 `bet_date` 就都要寫 |
| `same_as` | 跟另一筆相同：表單的列號，或這次另一筆寫好的 `key`（那一筆被測試人員刪掉了，這一筆就跟著不登記）。寫列號的，截圖不會放進表單；要補在那一列，照下面的做法 |
| `not_a_bug` | 不算 Bug：`game_art_english` 遊戲美術裡的英文、`vague_message` 中文但說得模糊的提示、`not_provided` 「遊戲商未提供」的欄位、`reel_click_spins` 點轉輪區會直接轉一局 |

已經登記過的，之後是補上去，寫 `key` 與 `shots`；原本的說明不夠完整時，加寫新的 `text`：

- 後來另一站也看到（`add_site`）：那一站的截圖。
- 另一種裝置也看到：電腦版與手機版是兩次測試，登記在同一本表單的同一列。在登記它的那一次測試補，`shots` 寫另一次測試的截圖，用完整路徑。只收同一本表單、同一間遊戲商、另一種裝置的那一次，而且放在它的 `evidence/` 裡；其他地方的截圖一律擋下。`bugs.py rows` 把那一列的裝置改成 `PC/MB`；那一列還沒有的站，也一起加上。
- 新的 `text` 換掉原本的說明，規則跟新的一筆相同；`different` 與下注的四個欄位可以跟著寫，下注的沒有寫就留著原本的那幾行。遊戲的名稱照現在看到的寫。登記以後有人改過那一列的說明，就不換，程式會說現在寫的是什麼。只換說明、沒有要補的截圖，不能寫。
- 補錯了、不用補了：還沒做成一批以前，`shots` 寫 `[]`，再執行一次。

補的圖片接在原本的後面。圖片放好、核對過，才算補好。`type`、`device`、`repeat` 不能再寫。

### bugs.jsonl

每一筆都有 `type` 與 `ts`。

| `type` | 欄位 |
|---|---|
| `written` 寫好的說明 | `key`、`way` 哪一種寫法（`text`、`same_as`、`not_a_bug`，或替登記過的補截圖的 `shots`）、`shots[]`（`site`、`path`、`sha256`；另一次測試的多一個 `device`，是那一次測的裝置）。`text` 另有 `text`、`bug_type` 類型、`device` 裝置、`repeat` 測試站複現、`lines` 下注的那幾行、`different`、`similar` 寫的時候表單上很像的那幾筆；`shots` 要換掉說明的，另有 `text`、`lines`、`different`；`same_as` 另有 `same_as`，對到表單的列時多 `text`（那一列的說明）與 `device`（沒有寫是 `null`）；`not_a_bug` 另有 `not_a_bug`。再寫一次，用最新的一筆 |
| `decided` 測試人員的決定 | `key`、`register` 要不要登記、`quote` 原話、`covers` 當時看到的是哪幾站、哪幾款遊戲；之後多看到的要再問 |
| `batch` 做成一批 | `batch` 第幾批（`fill/batch-<編號>.json`）、`bugs[]` 這一批的每一筆：`key`、`no` Buglist 的編號、`provider`、`label`、`sites`、`games`、`text` 寫進表單的整段說明、`shots`、`cells` 哪幾格都寫成了才算。替登記過的補圖片時另有 `images`：`cell` 放在哪一格、`shots` 是哪幾張，沒有放好的之後還要補。那一批核對過（`fill/log.jsonl`），寫成的就是已經登記 |
| `on_sheet` 登記的那一列還在不在 | `key`、`no` Buglist 的編號、`there` 在不在表單上、`read_at` 那時的表單是哪時候讀的。跟上次看的不同才記，用最新的一筆 |

### bugs-&lt;遊戲商&gt;.json

`bugs.py ask` 每次重寫：`provider`、`generated_at`，以及四組問題：`ask` 要請測試人員決定的、`to_do` 還沒測完的、`left_out` 沒有登記的（不算 Bug、跟另一筆相同、決定過不登記、測試人員刪掉的）、`changed` 登記以後有變化的。每一個問題：`key`、`label`、`state`、`why` 說明、`games`、`sites`、`other_sites` 還沒算在這個問題裡的站現在的情況、`changed` 登記以後變了的地方、`seen[]` 每一處看到的（`site`、`target`、`text`、`shots`、`why`）。

### declined-bugs.json

`bugs[]`：測試人員決定過不登記的，與他直接從表單刪掉的，以後的測試也算。每一筆：`provider`、`item_hash` 項目內容的雜湊（清單沒有的問題是 `null`）、`texts` 當時的說明、`quote` 原話（直接刪掉、沒有說話的是 `null`）、`at`。從表單刪掉的，併到那一筆的別的項目也各記一筆。之後同一間遊戲商、同一項而且說明很像的，不再登記；測試人員說要登記時，那一筆會刪掉。從表單刪掉的，測試人員說還是要登記、或那一列又出現在表單上時，併到它的那幾筆也一起刪掉（有原話的不動）。

### bug-images/

`bugs.py rows` 把要上傳的截圖複製到這裡，檔名改成 `<遊戲商>_<編號>`（遊戲商名稱去掉最後的類型；編號是 Buglist 的編號，補成兩位數；同一筆好幾張時後面加 `_2`、`_3`。例如 `甲_01.png`、`甲_01_2.png`；圖片格裡已經有的檔名跳過不用），再由 AI 上傳到這次給的雲端資料夾。這次沒有給資料夾，或 Buglist 沒有圖片那一欄，就不複製，Bug 只寫文字。

## 15. 填表（fill/）

程式不連試算表：分頁先讀成擷取檔，要寫的格子做成一批，照步驟貼上以後重新讀取、核對。程式只找位置、保護表單上別人寫的內容；每一項的結果與投注紀錄的每一個數字都是 AI 給的。

### records.json

`fill.py records` 的檔案，每次給這一站全部的列，一個會員一款遊戲一列：

```json
{"rows": [{"key": "member01 遊戲一", "測試時間": "2026/12/29 15:02", "測試帳號": "member01", "遊戲商": "甲", "遊戲名稱": "遊戲一",
           "總投注額": "1", "總輸贏": "0.5", "進入時資產": "1000", "離開時資產": "999.5"}]}
```

- 每一列剛好是 `key` 與八個表頭，值都是一行文字。`key` 自己取、不重複，同一列每次用同一個：寫過的列之後數字變了，程式照 `key` 找回那一列來改。
- 前四欄要有字。金額四欄寫純數字（不加千分位、幣別、正號），沒讀到的給空字串。
- 總輸贏是派彩合計，不是淨輸贏；表單後面三欄是公式，程式不寫、不算，也不比顯示的內容。

### 補測的項目加進 Case 分頁

全檢表有、Case 沒有寫到的項目，由 AI 自己寫做法去測（計畫的 `method.source` 是 `supplement`），結果填在全檢表。程式不會自己把它們加進 Case 分頁：`fill.py supplements` 先列出來，由 AI 問測試人員哪幾條要加；他說要的才加，沒說要的不動。好幾站共用一本表單時只加一次，在第一站的資料夾做，每一站的結果一起寫。

**不給 `--item`**：只列出，不寫任何檔案。輸出有三種項目：

| 欄位 | 說明 |
|---|---|
| `items` | 可以加的：至少一站測過（有寫過結果，或測試人員決定過）、Case 分頁裡還沒有的。每一項有 `id` 識別碼、`label` 名稱、`method` 測試內容（計畫現在寫的做法）、`expect` 預期結果、`sites` |
| `added` | Case 分頁已經有的：最後讀到的內容裡，有一列的測試內容跟它相同，而且那一列的主測試項目、次項目或子項目是這個項目名稱。`row` 是第幾列。測試內容相同、項目名稱不同的列不算（做法寫得一樣的可能是另一項）：那一項照樣列在 `items`，並在 `notes` 說是第幾列，由測試人員看 |
| `left_out` | 還不能加的與原因 `why`：每一站都還沒測過，或計畫沒有寫做法、預期結果 |

`sites` 是這次的每一站各一筆：`site` 站點名稱、`state` 全檢表這一項在那一站的狀態（第 11 節；那一站的結果不能用時是 `null`）、`value` 那一站的欄要寫的字（留空是空字串）、`text` 現在的情況。結果不能用的站：還沒有計畫、紀錄讀不出來、計畫的確認紀錄不符、只測指定 Case 的站。

**給 `--item`**（可以好幾個，值是上面的 `id`）：做成一批（下面的 `fill/batch-<編號>.json`；`purpose` 是遊戲商名稱加上「的補測項目」，`recomputed` 是空的）。每一項加一列，接在最後一條 Case 的下面，欄位照分頁現在的表頭找：

| 寫哪一格 | 內容 |
|---|---|
| 項次 | 接著最後一條 Case 編 |
| 主測試項目 | 項目名稱。沒有這一欄就寫次項目，再沒有就寫子項目；三欄都沒有時，寫在測試內容的最前面 |
| 測試內容、預期結果 | 計畫現在寫的做法與預期，`{遊戲商}` 換成名稱 |
| 每一站的欄 | 那一站的結果，照分頁裡已經有的寫法（同填 Case 的結果）。還沒有確定結果的站留空 |
| 備註 | 全檢表補測 |

- 輸出的 `rows` 是新增的每一列：`id`、`label`、`row` 第幾列、`no` 項次、`sites`（同上）。
- 輸出的 `notes` 是提醒：新增的列程式只寫文字，沒有設下拉選單與格式；哪幾格結果留空與原因；分頁裡測試內容相同、項目名稱不同的列；分頁沒有備註欄或沒有可以寫項目名稱的欄；最後一條 Case 在群組標題下面（新增的列下次會被讀成同一組）。
- 加過的列程式不會再改：之後結果變了、留空的有了結果，由測試人員直接改。
- 會擋下、什麼都不寫的：不是第一站的資料夾；這間遊戲商沒有 Case 分頁；給的項目不是補測的、每一站都還沒測過、已經加過；最後一條 Case 下面不是看得到的空白列；有結果要寫的站在分頁裡沒有欄位。計畫的確認、分頁要是剛讀的、別站沒有在寫，跟填結果相同。
- 分頁最後面隱藏的列，讀的時候看不出來：貼上時 `sheet_writer.js` 會再核對要寫的格子是空白的。

### fill/layout.json

`fill.py layout` 與 `layout-check` 記的：表單的分頁與欄位補到哪裡。

| 欄位 | 說明 |
|---|---|
| `at`、`checked_at` | 最後一次執行 `layout` 的時間；整張核對過的時間，還沒核對是 `null`。核對過才能填結果 |
| `tabs` | 各分頁的 `name` 與 `gid`：`checklist-<類型>`、`cases-<遊戲商>`、`bets` 投注紀錄、`buglist` |
| `steps` | 上次列的、要在試算表做的步驟：`step`（`copy_tab` 從公版複製分頁、`rename_tab` 改名、`add_column` 複製欄位）、`text` 說明，以及那一步用到的：`tab` 哪個分頁、`to` 新的名稱、`copy` 複製的範圍、`paste` 貼在哪裡、`for` 給誰用；複製分頁的另有公版的 `book_id`、`gid`、`name` |
| `read` | 列步驟時看的是哪一份擷取檔 |
| `columns` | 新增的欄：`col` 第幾欄、`from` 照哪一欄複製、`for` 給誰用 |
| `before` | 存了原本樣子的分頁（`fill/layout-before-<分頁>.json`，內容是擷取檔） |
| `settled` | 從公版複製來、已經核對過的分頁的 `gid` |
| `original` | 表單原有的分頁（`name`、`gid`）。測試人員說明過分頁改名或不見以後才記，之後照這一份比；還沒記是 `null`，照開始時讀的分頁清單 |
| `accepted[]` | 測試人員說明過的不同：`at`、`differences`、`quote` |
| `again` | 重測時，以前測這一站的資料夾（`--again`）：那時候寫的格子可以換成這次的結果 |

### fill/batch-&lt;編號&gt;.json 與 fill/before-&lt;編號&gt;.json

一批是同一個分頁、一次寫完的格子。`fill/before-<編號>.json` 是做這一批時那個分頁的擷取檔，核對時跟它比。

| 欄位 | 說明 |
|---|---|
| `n`、`created_at`、`purpose` | 編號、做這一批的時間、用途 |
| `book_id`、`gid`、`tab` | 哪一本試算表的哪一個分頁 |
| `before_sha256` | 寫之前那一份擷取檔的雜湊 |
| `cells[]` | 要寫的格子：`row`、`col`（從 1 起）、`value` 要寫的文字、`about` 這一格是什麼；要換掉原本內容的另有 `was`（原本寫什麼）。投注紀錄的格子另有 `record`（那一列的 `key`） |
| `recomputed[]` | 不用貼上、寫完以後會跟著變的格子，寫法同 `cells`。`value` 有內容的，寫完要顯示它（例如 Bug 的圖片格）；`value` 是 `null` 的是表單的公式，不比內容（投注紀錄後面三欄）；多了 `remind` 的照比，不同只提醒（全檢表的統計）。只補圖片時，一批可以只有這種格子，沒有要貼上的 |
| `runs[]` | 貼上的每一塊：`range` 範圍、`values` 每一格貼的文字、`was` 貼之前應該是什麼（都是空白時是 `null`） |
| `sha256` | 以上內容的雜湊；存檔以後被改過的批次不能用 |

### fill/log.jsonl

每一批結束時一筆：核對相同、測試人員說明過不同的地方（`--accept`），或這一批不寫了。記過的批次就結束了。

| 欄位 | 說明 |
|---|---|
| `batch`、`gid`、`ts` | 第幾批、哪一個分頁、時間 |
| `after`、`read_at` | 寫完以後讀的擷取檔名稱、它是什麼時候讀的 |
| `differences` | 跟應該的樣子不同的地方；完全相同是 `[]` |
| `not_written` | 這一批裡，現在不是要寫的內容的格子，包含沒有放好的圖片格 |
| `misplaced` | 列或欄移動以後，寫到別的項目的格子；記下的一定是空的 |
| `hidden_rows` | 隱藏、沒有比對的列 |
| `not_compared` | `value` 是 `null` 的公式格：沒有比對顯示的內容 |
| `notes` | 提醒：格子都寫好了，但帶 `remind` 的格子顯示的跟算出來的不同 |
| `quote` | 測試人員的原話；沒有是 `null` |
