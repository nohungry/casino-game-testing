# 按清單測試：檔案與欄位

這份文件是清單測試（`/test-checklist`）各個檔案與欄位的唯一定義。流程見 `.claude/skills/test-checklist/SKILL.md`，設計與理由見 [`checklist-run-design.md`](checklist-run-design.md)，AI 可以做什麼見 `CLAUDE.md`。

除了下表註明由 AI 寫的，檔案都由 `scripts/checklist/` 的程式寫入，不要手動改：程式會重算雜湊，改過的檔案會被擋下。JSON 檔的 `schema` 是格式的版本，目前都是 1。

## 1. 測試階段資料夾

一次測試一個資料夾 `reports/checklist-<年月日>-<時分>/`，不進版控。

| 檔案 | 內容 |
|---|---|
| `session.json` | 建立時間、測試種類、這次的表單 |
| `config.json` | 設定檔的有效值 |
| `lists/raw/<名稱>.json` | 讀到的每一個分頁 |
| `lists/tabs.json` | 表單有哪些分頁、哪些改讀公版、還缺哪些 |
| `lists/test-list.json` | 這次要測的清單；之後的程式只認這一份 |
| `plan.json` | 計畫：每一項怎麼測、不測的原因。由 AI 寫 |
| `plan-screen.json` | 最後一次印給測試人員看的確認畫面 |
| `plan-approval.json` | 測試人員的確認紀錄；重新確認時，舊的移到 `plan-approval-history.jsonl` |
| `plan-changes.jsonl` | 測試中決定少測的項目、換上的替補遊戲 |
| `supplements.tsv` | AI 草擬的補測做法，方便貼回 test case 分頁 |
| `row.json` | 正要寫入的一筆結果（第 7 節），每次蓋掉。由 AI 寫 |
| `checks.jsonl` | 每一次觀測的結果與測試人員的裁決 |
| `checks-validated.json` | 每一筆結果算不算數 |
| `audit/`、`audit.jsonl` | 複查包與複查結果 |
| `audit/package-<編號>/readings.json` | 複查代理的判讀（第 10 節）。由 AI 寫 |
| `evidence/` | 截圖。由 AI 寫 |
| `evidence/games-<遊戲商>.json` | 大廳遊戲清單（第 4 節的 `games_evidence`）。由 AI 寫 |
| `status.json` | 每一項的狀態、每間遊戲商的完成度 |
| `summary-<遊戲商>.md` | 報告。遊戲商名稱裡不能當檔名的字換成 `_` |
| `.lock` | 空的檔案。程式寫入時用它擋住別的程式，兩邊才不會互相蓋掉；不用刪。共用的資料夾裡也有 |

每次測試共用的檔案放在 `~/.casino-game-testing/`（可用環境變數 `CHECKLIST_HOME` 改位置），在 repo 外面，清掉 `reports/` 不會影響。

| 檔案 | 內容 |
|---|---|
| `lists-seen.json` | 上次確認過的各份清單，用來列出這次增減了什麼 |
| `plan-cache.json` | 確認過的測法 |
| `decisions.json` | 測試人員決定過「這間遊戲商沒有這個功能」的項目 |

## 2. 設定與清單檔的欄位

### session.json

| 欄位 | 說明 |
|---|---|
| `created_at` | 建立時間；比它早的檔案不能當證據 |
| `mode` | `regression` 回歸測試、`new_provider` 新遊戲商 |
| `book.id` | 測試人員提供的表單（試算表編號） |
| `env_path` | 這次用的設定檔位置 |

### config.json

| 欄位 | 說明 |
|---|---|
| `env_file`、`ok` | 設定檔的檔名；固定是 `true` |
| `site` | `label` 站點標籤、`front_host` 前台主機名、`admin_host` 後台主機名 |
| `template_book.id` | 全檢表公版 |
| `template_cases` | case 公版：`book_id`、`gid`、`types` 適用類型、`name` 公版裡寫的遊戲商名稱；沒有是 `null` |
| `template_buglist` | Buglist 公版；沒有是 `null` |
| `bug_image_folder`、`test_accounts` | 放截圖的雲端資料夾、可以改設定的測試帳號；沒有是 `null` |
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
| `cases.<遊戲商>` | test case 用表單還是公版；沒有用到 test case 的遊戲商不在裡面 |
| `unmatched_case_tabs` | 對不上這次任何遊戲商、沒有使用的 test case 分頁 |
| `bet_record`、`buglist` | 投注紀錄分頁、Buglist 分頁：`book` 是表單的、`template` 是公版的；沒有是 `null` |
| `to_create` | 表單缺少的分頁，寫成程式認得的分頁名稱 |
| `unused_tabs` | 表單裡這次沒有用到的分頁；`unmatched_case_tabs` 的不在這裡 |
| `to_capture`、`to_compare` | 要讀的分頁；`to_compare` 是用來跟表單比對差異的公版分頁。每一個有：`key` 擷取檔的名稱、`from` 從哪裡讀（`book` 表單、`template` 全檢表公版、`template_cases` case 公版）、`book_id`、`gid`、`tab_name` 分頁名稱（case 公版是 `null`） |

### lists/test-list.json

| 欄位 | 說明 |
|---|---|
| `built_at` | 產生的時間 |
| `verdict_labels` | 四種結果在表單上的寫法 |
| `checklists.<類型>` | 全檢表；沒有用到的類型不在裡面 |
| `cases` | test case；這次沒有遊戲商用到時是 `null` |
| `diff.<清單名稱>` | 跟上次確認過的同一種清單比：第一次使用時 `first_use` 是 `true`；不是第一次時，`added` 新增、`removed` 刪除（上次的 `id`、`label`）、`changed` 內容改了（`<識別碼>` 對應上次的 `label`）、`renumbered` 內容沒變、只有項次不同。case 照內容對，不照項次：先對內容完全相同的，再對文字最像的 |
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
| `items[]` | 各項 case：`id` 識別碼、`no` 項次、`path` 主測試項目／次項目／子項目（上面有群組標題時，最前面多一個標題）、`action` 測試內容、`expected` 預期結果、`links` 「對應全檢表」欄寫的項目、`hash` 內容的雜湊（不含項次；內容完全相同的，用第幾次出現區分） |
| `list_sha256` | 整份 case 的雜湊 |
| `sources.<遊戲商>` | 這間遊戲商的 case 從哪裡讀的，以及下表的欄位 |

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
- **`{遊戲商}`**：文字裡的遊戲商名稱一律存成 `{遊戲商}`，顯示時才換成這次的遊戲商。同一項 case 換一間遊戲商測、或只有項次改了，雜湊不變，確認過的測法可以沿用。

### lists-seen.json

`lists.<清單名稱>`：`confirmed_at` 上次確認的時間、`items.<識別碼>` 的 `hash` 與 `label`。清單名稱是 `checklist/<類型>` 或 `cases`。

## 3. 檢查種類

「程式」判定的，結果由程式算，AI 填的不算數；「AI」判定的都要複查。第 1 段以後的種類還不能用。

<!-- kinds:begin -->
| 代碼 | 名稱 | 誰判定 | 第幾段開放 |
|---|---|---|---|
| `visual` | 目視 | AI | 1 |
| `text_match` | 文字比對 | 程式 | 1 |
| `precheck` | 事前確認 | AI | 1 |
| `money` | 下注金額 | 程式 | 2 |
| `wallet_carry` | 額度帶入帶出 | 程式 | 2 |
| `record_match` | 紀錄比對 | 程式 | 2 |
| `report_field` | 報表欄位 | 程式 | 2 |
| `flow` | 流程行為 | 程式 | 2 |
| `blocked` | 應被擋下 | 程式 | 3 |
| `unaffected` | 不應受影響 | 程式 | 3 |
| `report_total` | 報表合計 | 程式 | 4 |
<!-- kinds:end -->

一筆結果要算數，要有這些：

| 結果 | 必要內容 |
|---|---|
| 任何結果 | 至少一個證據檔 |
| 無此功能 | `observed.searched`：計畫列出的每一個地方都找過，每處寫 `place` 哪裡、`evidence` 第幾張截圖（從 0 起） |
| 無法測試 | `reason_code`：下表的原因之一 |
| 目視 | `observed.looked_at` 看了什麼、`observed.seen` 看到什麼；動畫類要三張不同時間的截圖，通過的話內容不能全部相同 |
| 文字比對 | `observed.a` 與 `observed.b`，各有 `where` 在哪裡看到、`text` 讀到的文字；都不能是空的，而且要是兩個不同的地方 |
| 事前確認 | `observed.answer`：是、否，或那一格在表單裡出現過的值 |

### 無法測試的原因

| 代碼 | 說明 |
|---|---|
| `no_win_in_rounds` | 輪數上限內沒有中獎 |
| `precondition_missing` | 缺前置條件，例如活動目前沒有進行 |
| `environment_down` | 環境不通：正常狀態下也失敗 |
| `bo_not_reported` | 後台到時限仍未回報 |
| `ingame_record_missing` | 遊戲內紀錄到時限仍未出現 |

### 不會測的原因

| 代碼 | 說明 |
|---|---|
| `no_method` | 沒有測法 |
| `capability_off` | 這一版還不能測 |
| `no_account` | 缺帳號 |
| `tester_excluded` | 測試人員指定不測，要附原話 |

## 4. 計畫（plan.json）

由 AI 寫，`plan_validate.py` 檢查。`method.text`、`expect`、`fail_when`、`search_places` 要提到遊戲商時寫 `{遊戲商}`；寫了名稱、或很像名稱的字，都會被擋下。也不寫 case 的編號（`case 3`、案例 3）或「同上」：表單增刪以後會變，記住的測法就指到別的 case。

| 欄位 | 說明 |
|---|---|
| `schema` | 固定是 1 |
| `snapshot_sha256` | 計畫依據的清單（`test-list.json` 的 `sha256`） |
| `platform` | 固定是 `PC` |
| `providers[]` | 每間遊戲商：`name`、`type`、`entrances`、`total_games`、`games_evidence`、`games` |
| `providers[].entrances[]` | 入口：`id` 平台編號與排序（不重複）、`state` 狀態、`main` 是不是主要入口（剛好一個） |
| `providers[].total_games` | 大廳一共有幾款遊戲 |
| `providers[].games_evidence` | 大廳遊戲清單的檔案 `evidence/<檔名>`：`provider` 遊戲商、`games` 每一款遊戲的名稱、`captured_at` 讀取的時間。遊戲只用名稱辨認：多餘的空白要去掉，同名的在後面加編號分開 |
| `providers[].games[]` | 要測的遊戲：`role` 是 `main` 主要、`backup` 替補、`second_member` 第二個會員 |
| `entries[]` | 清單的每一項剛好一筆 |

每一筆 `entries[]`：

| 欄位 | 說明 |
|---|---|
| `id` | 清單的識別碼 |
| `scope` | 範圍：`game` 每款遊戲、`entrance` 每個入口、`provider` 整間遊戲商 |
| `kind` | 檢查種類（第 3 節） |
| `method` | `text` 是做法。`source` 是 `case` 照 test case，或 `supplement` 補測，由 AI 自己寫。全檢表項目只由 case 判定的寫 `case`，自己測的寫 `supplement`；事前確認寫 `supplement` |
| `own_test`、`derive_from` | 全檢表項目：自己測，或由哪些 case 判定；`own_test` 是 `false` 時只看那些 case，適用的每一間遊戲商都要有。那些 case 這次都要測；有一個不測，這一項要改成自己測，或也寫不會測 |
| `expect`、`fail_when` | 預期、什麼情況算未通過；兩個不能一樣 |
| `search_places` | 要找過哪些地方，才能說沒有這個功能 |
| `needs` | 需要的能力：`look` 看畫面、`bet` 下注、`reports` 讀報表、`second_account` 第二個帳號、`settings` 改設定、`activity` 活動 |
| `will_test`、`skip_reason`、`skip_quote` | 會不會測；不會測的原因（第 3 節）；測試人員指定不測時的原話。會測的項目，原因與原話是 `null` |
| `motion` | 動畫或視訊：要三張不同時間的截圖 |
| `is_launch` | 「開啟遊戲」的項目：打不開就是這一項未通過，換替補遊戲也不會消失。有列替補的遊戲商至少要有一個；範圍是 `game`，而且要有自己的結果：全檢表項目只由 case 判定時，標在那個 case |
| `governs` | 只有事前確認：這一題答「是」時，哪些項目不能整間填無此功能 |

## 5. 確認紀錄（plan-approval.json）

由 `plan_approve.py` 寫入。只有最後印出的確認畫面就是現在這份計畫時才能確認：`plan-screen.json` 存著那次印出的 `lines` 每一行、`plan_sha256` 計畫的雜湊。之後每次寫入結果前都重新計算，不同就擋下。

| 欄位 | 說明 |
|---|---|
| `plan_sha256`、`snapshot_sha256`、`config_sha256`、`tabs_sha256` | 確認時計畫、清單、設定、分頁的雜湊 |
| `games_sha256.<遊戲商>` | 確認時大廳遊戲清單檔案的雜湊 |
| `screen_sha256` | 測試人員看過的那一份 `plan-screen.json` 的雜湊 |
| `mode`、`book`、`hosts` | 測試種類、表單的編號與名稱、主機名（`front` 前台、`admin` 後台） |
| `session_dir` | 資料夾位置；搬動或複製就不適用 |
| `quote`、`approved_at` | 測試人員的原話、時間 |

## 6. 沿用的測法（plan-cache.json）

`items.<項目內容的雜湊>`：`scope`、`kind`、`method`、`own_test`、`expect`、`fail_when`、`search_places`、`needs`、`motion`、`is_launch`，以及 `derive_from_hashes`、`governs_hashes`（指到的項目的雜湊）、`stored_at`。會不會測、不測的原因與原話不記。

## 7. 結果與裁決（checks.jsonl）

一行一筆，只能由 `checks_append.py` 寫入，寫過的不改不刪。`type` 決定是哪一種。

### 結果列（`type` 是 `row`）

| 欄位 | 說明 |
|---|---|
| `seq`、`ts` | 編號、寫入時間；由程式給 |
| `item_id`、`provider`、`platform` | 哪一項、哪間遊戲商、固定是 `PC` |
| `label` | 寫入當時這一項的名稱，遊戲商寫成 `{遊戲商}`；清單改過以後，報告照這個名稱列；由程式填 |
| `target` | 對象：`game` 哪款遊戲、`entrance` 哪個入口；整間測一次的兩個都是 `null` |
| `kind`、`scope` | 寫入當時計畫的檢查種類與範圍 |
| `basis_sha256` | 寫入當時這一項的內容、做法、預期、未通過的情況、檢查種類、範圍、`motion`、是不是只由 case 判定，合起來的雜湊；之後清單或計畫改了其中任何一個，這一筆就不算數 |
| `verdict` | `pass` 通過、`fail` 未通過、`no_feature` 無此功能、`cannot_test` 無法測試；事前確認是 `answered` |
| `observed` | 實際看到的，必要內容見第 3 節 |
| `evidence[]` | 證據檔：`path`、`mtime` 與 `mtime_epoch` 檔案時間、`sha256` |
| `method` | 計畫裡這一項的 `method.source`；由程式填 |
| `reason_code` | 無法測試的原因；其他是 `null` |
| `note` | 補充說明 |

寫入時給程式的檔案不用寫 `type`、`seq`、`ts`、`label`、`scope`、`basis_sha256`、`method`，`evidence` 只寫路徑（`evidence/<檔名>`）。

證據檔要是截圖（png、jpg、webp），直接放在 `evidence/` 裡、不分子資料夾。同一張截圖不能當成同一項同一個對象的第二次觀測；重新操作後要存成新的檔名。重新截的圖內容剛好完全相同時可以寫入，會註記 `same_image`，列在報告最前面。

### 裁決（`type` 是 `ruling`）

| 欄位 | 說明 |
|---|---|
| `seq`、`ts`、`item_id`、`label`、`provider`、`scope`、`basis_sha256` | 同結果列 |
| `target` | 只裁決一款遊戲或一個入口；兩個都是 `null` 時裁決整項 |
| `verdict`、`answer` | 測試人員決定的結果；事前確認是 `answered` 加上答案 |
| `quote` | 測試人員的原話 |
| `based_on[]` | 裁決當時依據的結果列：`seq`、當時的 `valid`、`verdict`、`answer`（同第 9 節），以及複查當時是不是不同意 `disagreed`。至少一筆有截圖。之後多了或少了結果列，或這幾筆的值變了，就要重新確認 |
| `covers` | 裁決整項時，當時整項包含哪些部分：`<識別碼>`（它自己、判定它的 case）的 `basis_sha256` 與 `targets` 要測的遊戲或入口（`-` 是整間測一次）。之後變了就要重新確認。只裁決一款遊戲或一個入口時是 `null` |

### 作廢的行（`type` 是 `void_line`）

`log` 哪一個紀錄檔（`checks.jsonl`、`plan-changes.jsonl`、`audit.jsonl`）、`line` 讀不出來的行號、`line_sha256` 那一行的雜湊、`quote` 測試人員的原話。

### decisions.json

`no_feature.<站點>|<遊戲商>|<項目雜湊>`：`quote`、`at`。之後同站同遊戲商測到同一項沒有這個功能時，不用再問。那一次只要有遊戲是通過或未通過，就照樣要問；測試人員對這一項有別的裁決時，這裡的紀錄會刪掉。

## 8. 計畫變更（plan-changes.jsonl）

| `type` | 欄位 |
|---|---|
| `skip` 這次不測、`unskip` 改回要測 | `item_id`、`label` 與 `item_hash` 當時這一項的名稱與內容的雜湊、`provider`（`null` 是全部遊戲商）、`quote`。以最新的一筆為準；清單改過、雜湊不同時不再適用 |
| `substitute` 換替補 | `provider`、`from` 打不開的遊戲、`to` 替補。同一個 `is_launch` 的項目在那款遊戲算數的未通過要有三次。打得開（通過，或測試人員裁決通過）以後重新算，最後一次打得開的不能換；測試人員裁決這款未通過時，之前的未通過全部算（對整項裁決未通過，不算對這款遊戲的裁決）。計畫改過以後，`from` 不再要測、或 `to` 不是計畫的替補時不再適用 |

## 9. 驗證結果（checks-validated.json）

每次從 `checks.jsonl` 重算；`generated_at` 是重算的時間，`checks_sha256` 是當時那個檔案的雜湊。

| 欄位 | 說明 |
|---|---|
| `rows[]` | 每一筆結果：`key`（項目、遊戲商、遊戲、入口）、`kind`、`evaluated` 有沒有算出結果、`valid` 算不算數、`verdict` 結果、`answer` 答案、`allowed` 事前確認可選的答案、`evidence` 證據檔、`problems` 不算數的原因、`flags` 註記、`needs_audit` 要不要複查、`row_sha256` 內容的雜湊。截圖後來被改過或不見的，有結果但不算數 |
| `open` | 要重測的結果的編號：不算數，那個對象現在還要測，之後沒有算數的結果、也沒有裁決 |
| `bad_lines`、`voided_lines` | 三個紀錄檔裡讀不出來的行；已經作廢的行。都有 `log`、`line` |
| `rulings`、`stale_rulings` | 有效的裁決；清單或計畫改過、不再適用的裁決 |
| `counts` | 筆數：`rows`、`valid`、`rejected`、`open`、`late`、`bad_lines` |

`problems` 的代碼：

| 代碼 | 說明 |
|---|---|
| `kind_not_available` | 這一版還不能做這種檢查 |
| `evidence_missing` | 沒有證據檔 |
| `search_incomplete` | 該找的地方沒有找完 |
| `reason_missing` | 沒有寫無法測試的原因 |
| `observed_missing` | 沒有寫看了什麼、看到什麼 |
| `motion_needs_three` | 動畫要三張不同時間的截圖 |
| `motion_same_image` | 動畫的截圖內容都一樣，看不出有在動 |
| `empty_side` | 比對的其中一邊沒有文字 |
| `same_place` | 比對的兩邊寫的是同一個地方 |
| `answer_not_allowed` | 答案不在可選的答案裡 |
| `verdict_not_allowed` | 這種檢查不能填這個結果 |
| `evidence_changed` | 證據檔在登記後被改過或不見了 |
| `entry_changed` | 清單或計畫改過，這筆不再算數：項目的內容或判斷方式跟寫入時不同，或這間遊戲商現在不測這一項（類型改過、從計畫拿掉） |

`flags`：`ai_verdict_differs` 程式算的結果跟 AI 填的不同，用程式的；`late_write` 寫入時間比證據晚 30 分鐘以上；`same_image` 有截圖的內容跟同一項、同一個對象之前的觀測完全相同，是哪幾張列在 `same_images`。

## 10. 複查

### audit/package-&lt;編號&gt;/package.json

`entries[]`：`audit_id` 包裡的編號、`provider`、`target`、`item`（`name`、`text`、`fail_when`、`search_places`）、`question`（`verdict` 判斷結果、`answer` 選答案）、`allowed` 可選的答案、`files` 截圖複本。一包最多 30 筆，混入的空白圖另計。同一項同一個對象的第二次觀測放到下一包。

`audit/.key-<編號>.json` 記著 `planted` 哪些是混入的、`real` 真的項目原本的結果（`expected`）、`void` 這一包是不是作廢；複查代理不能看。混入的空白圖只有判讀成 `cannot_judge` 才算抓到，否則這一包就作廢，不能再比對。

### readings.json

複查代理寫的判讀，每一項剛好一筆：`audit_id`、`reading`、`seen` 看到什麼、`reason` 理由，都是文字。`reading` 是四種結果或可選的答案，看不出來是 `cannot_judge`。

### audit.jsonl

| 欄位 | 說明 |
|---|---|
| `seq`、`row_sha256` | 複查的是哪一筆結果 |
| `state` | `agree` 同意、`disagree` 不同意 |
| `reading`、`seen`、`reason` | 複查代理的判讀 |
| `package`、`planted`、`ts` | 第幾包、混入幾個樣本、時間 |

## 11. 狀態

`status.py` 每次從紀錄重新算，不手寫。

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
2. 沒有算數的結果列：沒測。
3. 先未通過、後通過：待人工確認。未通過只出現一次：沒測，要再測一次。一次無此功能、一次通過，或事前確認前後答案不同：待人工確認。
4. 有一筆的截圖被改過或不見了，而且把它算進去結果會不同：待人工確認。
5. 其他取最差的結果：未通過、無法測試、無此功能、通過。決定結果的那幾筆都要複查過；不同意是待人工確認，還沒複查是待複查。
6. 第一次判定無此功能：待人工確認。以前記住過、這一次也沒有任何遊戲通過或未通過，就不用再問。

### 合成一項的狀態

- 逐款遊戲的項目看每款主要遊戲，換過替補的看替補；`is_launch` 的項目另外保留原本打不開的那一款。逐個入口的項目只看主要入口。
- 有任何一個是未通過、待人工確認、待複查、沒測，就是它（照這個順序）；其餘有一個通過就是通過；全部無此功能才是無此功能；全部無法測試時待人工確認，已經由測試人員逐個裁決過的就是無法測試。
- 只有一個對象、而且是無法測試時，也是待人工確認。這兩種，還沒裁決過的對象都標成待人工確認；整項因為 case 算在未通過時，也還是要測試人員確認。
- 全檢表的一項由自己的結果與 `derive_from` 的 case 合起來，規則相同。
- 事前確認答「是」的功能，`governs` 列出的項目不能整間是無此功能，改為待人工確認。測試人員裁決整項無此功能時已經答「是」的，照裁決；裁決以後才變成「是」的，要重新確認。
- 對整項的裁決優先於以上規則；只有裁決無此功能或無法測試、而判定它的 case 有未通過的，整項還是未通過。之後要測的遊戲、入口或依據的 case 變了，它或它的 case 多了結果列、依據的那幾筆變了，或又對其中一部分做了不同的裁決，就是待人工確認。

### 原因

| 代碼 | 說明 |
|---|---|
| `new_rows_after_ruling` | 裁決後又有新的紀錄 |
| `ruled_rows_changed` | 裁決依據的紀錄後來變了 |
| `ruled_scope_changed` | 裁決後，要測的遊戲、入口或依據的 case 變了 |
| `newer_ruling_on_a_part` | 裁決整項之後，又對其中一部分做了不同的裁決 |
| `ruled` | 測試人員裁決 |
| `rows_rejected` | 紀錄被拒絕 |
| `no_valid_row` | 還沒有紀錄 |
| `fail_then_pass` | 先未通過後通過 |
| `fail_not_reproduced` | 未通過只出現一次，還沒重現 |
| `answers_differ` | 前後答案不同 |
| `no_feature_and_pass` | 一次說沒有這個功能，一次說通過 |
| `lost_evidence_differs` | 有一筆截圖被改過或不見了，它的結果跟其他的不同 |
| `auditor_disagrees` | 複查不同意 |
| `first_no_feature` | 第一次判定無此功能 |
| `cannot_test_unconfirmed` | 無法測試，待確認 |
| `all_cannot_test` | 每款遊戲都無法測試 |
| `precheck_says_exists` | 事前確認說有這個功能 |
| `no_plan_entry` | 計畫裡沒有這一項 |

不會測的項目，原因是第 3 節的代碼。

## 12. 完成度（status.json）

| 代碼 | 說明 |
|---|---|
| `complete` | 每一項都有結果，要測的每一款遊戲也都有 |
| `complete_with_exclusions` | 除了指定不測的，每一項都有結果 |
| `incomplete` | 其餘；計畫在確認後被改過、紀錄有讀不出來的行、有結果要重測，也是這一種 |

`providers.<遊戲商>`：

| 欄位 | 說明 |
|---|---|
| `type`、`completion` | 遊戲商類型、完成度 |
| `can_do` | 還有事可以做的項數：要測、要複查、要測試人員決定、要重測的。這一版不能測的、指定不測的不算。`completion` 是 `incomplete`、這裡是 0，就是只剩這一版不能測的 |
| `reasons` | `not_tested`、`unaudited`、`pending_human` 各幾項；`failed_unfinished` 未通過、但還有遊戲沒有結果的項數；`rejected_rows` 被拒絕的紀錄、`to_redo` 其中要重測的（第 9 節的 `open`）、`late_writes` 事後補登、`bad_lines` 讀不出來的行；`approval` 確認紀錄不符的代碼 |
| `counts` | 全檢表 `checklist`、test case `cases`、事前確認 `prechecks` 各狀態的項數 |
| `checklist`、`cases`、`prechecks` | 每一項的 `state`、`reason`、`targets`（各對象的狀態與結果列編號）、`unfinished`（沒測、待複查或待人工確認的遊戲或入口，`-` 是整間測一次的；對整項決定過的是空的）、`to_test`（其中沒測、要去測的）；事前確認另有 `answer`，全檢表另有 `parts`（`own` 自己的狀態、`cases` 各 case 的狀態） |
| `other_games` | 不影響結果的遊戲（被換掉的、替補、第二個會員的），有算數的結果才列：`<遊戲>.<識別碼>` 的 `state`、`reason`、`rows` |
| `other_entrances` | 主要入口以外的入口，寫法同上；不影響完成度 |
| `sampled` | `main` 計畫的主要遊戲、`substitutes` 換過的替補、`total_games` 大廳的遊戲數 |

`generated_at` 是計算的時間，`inputs` 是當時各檔案的雜湊。`status.py --list` 列出每一次測試的資料夾、遊戲商、有沒有確認、完成度、`can_do`；檔案讀不出來的，`error` 說是什麼問題。

報告 `summary-<遊戲商>.md` 由 `summary.py` 從上面的檔案產生，跟 `status.json` 一起寫入：有一個被別的程式開著、寫不進去時，全部維持原本的內容。報告是 markdown；清單、畫面與原話裡的符號（例如 `<`、`*`）前面加了反斜線，開啟後照原樣顯示。
