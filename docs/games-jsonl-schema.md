# games.jsonl 格式規格（唯一真源）

`games.jsonl` 由 `game-batch-runner` 寫出，由 `gen_run_artifacts.py`／`gen_qa_report.py`／`reconcile_bo.py` 讀取，
由 `scripts/validate_games_jsonl.py` 驗證。**欄位定義只在本檔**；runner／SKILL／reconciler 文件只引用本檔並保留範例。
程式端的別名與狀態分級在 `.claude/skills/qa-report/report_common.py`。

## 規則版本（schema_version）
- **只有一種格式：`schema_version=2`**。`run-meta.json` 必須存在、可解析、`schema_version` 為整數 2；驗證器的錯誤計入 rc、報告頂端亮紅且不算全綠。
- **缺 run-meta、缺 `schema_version`、`schema_version=1`（或任何不是 2 的值）、run-meta 壞掉＝致命（rc 2）**，報告頂端亮紅「致命」、`all_green=false`；不降級成提醒、不默默當成 2。沒有「舊格式」、沒有 `--profile` 選項。
  致命訊息依結果檔有無列分流：結果檔 0 列＝尚未初始化（請先對該 run 目錄執行 `init_run_meta`）；結果檔已有列＝舊資料、不支援（`init_run_meta` 對「已有列且缺 run-meta／缺版本」的目錄會拒絕（exit 2），所以不叫人去初始化，改請**開新的 run 目錄重跑**）。
- **每段開跑前**由編排層呼叫 `scripts/init_run_meta.py --report-dir <dir> --flow-kind <型態> [--game <名稱>]…`，同時寫入 `schema_version`、`flow_kind` 與預定清單（`full-game-list.json`，見下節）；不靠散文記得。run mode 建 `run-meta.json` 時一律寫 `"schema_version": 2`。
- 過去的 run（沒有 `schema_version`）不補版本、不補產報告：重產只會得到「致命：缺版本，請開新目錄」；要再測請開新目錄重跑。
- 驗證器輸出的 `profile` 欄（報告 JSON 的 `schema_profile`）只剩兩種值：`"new"`（有合格 run-meta、進入檢查）與 `null`（致命）；沒有 `"legacy"`。

## run-meta 欄位（覆蓋判定用，PR-C2）
`run-meta.json` 除 `schema_version` 外，下列欄位由 SKILL 編排層寫入，`report_common.coverage_check` 讀取（三支產生器共用）。
| 欄 | 型別 | 說明 |
|---|---|---|
| `schema_version` | 整數 | 見上節；**必填且只能是 2**，缺欄或其他值＝致命。 |
| `flow_kind` | 字串 | **型態分流鍵，必填**（`spin`／`live`／`fishing`／`other`）。由編排層開跑前寫入（`init_run_meta.py`），runner 不自報；**缺或非枚舉＝錯誤，不給預設、不從 `game_type` 或遊戲名推定**。`other`＝sports／lottery／單注類等枚舉以外的分類，一律從嚴（與真人同閘門）。**列上可覆寫**：該列自帶 `flow_kind` 時只認列上的值（例：捕魚段的 crash 替補款覆寫成 `spin` 並在 `note` 註明替補；列上值非枚舉＝錯誤，不退回 run 層級）。舊 run 不回填（沒有版本＝致命，見上節）。 |
| `stake_mode` | 字串 | 這次怎麼選投注額：`sample`＝測試環境，每款遊戲抽幾種，全部遊戲合起來每一種都要下過；`lowest`＝只下最低的。開跑前寫入：`/test-game-brand run` 在測試環境先問使用者用抽測還是只下最低注，其他情況照 `scripts/pick_stakes.py environment` 的結果（模擬正式環境、捕魚一律 `lowest`）。`init_run_meta.py` 只收這兩個值。`sample` 時對照 `stake-plan.json` 與 games.jsonl，還有沒下的、餘額不夠而沒有一款遊戲下過的、餘額的變化跟 `bet` 對不上的（只看 `spin` 列），都不算全綠。`lowest` 時同一款遊戲下過不只一種 `bet`、或標了 `PASS_BET_NOT_MINIMUM`，不算全綠（`spin`、`live` 的一列一注才比）。沒看到下過較高的時仍可全綠，但報告寫「看不出是不是最低注，請看調注截圖」（紀錄裡沒有能證明那是最低注的資料，例如每款固定下同一個高注看不出來），並寫比得了幾款、幾列不比與原因。沒有寫、或寫了別的值，也不算全綠（沒有寫時報告附 `init_run_meta.py` 的補寫指令；寫錯的值那支工具不覆蓋，直接改 `run-meta.json`）。只豁免 2026-12-29 抽測上線以前的舊 run：有下注金額的列 `spin_time` 全部讀得出來且早於該日；一列下注金額都沒有的，看其他列讀得出來的時間；任何一列（不論有沒有金額）讀得出來的時間不早於該日，就不豁免。限制：時間是紀錄裡自己填的，填成舊日期可以繞過這一條。 |
| `planned_list_idx` | 非空整數 list | **預定要跑的清單序**（使用者指定，或依使用者指令由 AI 挑出）：指定範圍（1 款、抽樣、`--range`、`--resume-from`；`--resume-from K` ＝K 到清單尾）所含的 `list_idx`，或 AI 自挑款時「挑完、開跑前」寫入的清單序。換款時**只能追加、不能刪除**（原款須留失敗列）。**必須是 `full-game-list.json` idx 的子集**，否則擋綠。未指定範圍就**不寫**（預期＝全清單）；不可列舉清單不需要寫。canary 不寫進 games.jsonl，不算 planned。**對預定清單（init `--game` 寫出，或 run-meta 有 `planned_games`）無效**：一律忽略並在報告加註，預期集合固定為整份預定清單（不判形狀錯，因為 SKILL 流程會讓 AI 寫下合法的 `[1]` 或 `[1,2]`）。 |
| `planned_source` | 字串 | 使用者指令原文（只用於報告提示，不參與判定）；有 `planned_list_idx` 卻缺或為空時只提示、不擋。 |
| `partial_confirmed` | object | 測試人員確認：`missing_list_idx`（整數 list，**須與實際缺款完全相同**；對缺款、預期範圍內 0 款、有列缺 `list_idx` 都適用）、`no_list: true`（確認本次無清單）、`list_unusable`（字串，**值須等於當前原因碼** `"empty_list"` 或 `"list_idx_bad"`，確認清單不可用）；`note` 為說明。對不上＝未確認。**對預定清單一律無效**（見下方封閉規則）。 |

覆蓋判定：清單項的 `idx` 必須是互不重複的整數；缺、壞（小數、布林、非數字）或重複→擋綠並指出是哪些項，須 `list_unusable:"list_idx_bad"` 確認才放行。空清單檔（`[]`／`{"games":[]}`，且無不可列舉標記）＝形狀錯，擋綠；`no_list` 不適用，須 `partial_confirmed.list_unusable` 確認。已跑集合＝games 列的 `list_idx`（任何狀態都算跑過，不看 status）；預期集合＝`planned_list_idx`，無則＝清單全部 idx；
缺款＝預期−已跑。缺款為空→放行（有 planned 且小於清單時提示「依指定範圍只跑 M/N 款」）；缺款非空→只有 `partial_confirmed.missing_list_idx` 與缺款集合完全相同才放行
（提示「測試人員確認本次只跑 M/N 款」；有缺 `list_idx` 的列、預期範圍內實跑 0 款也一樣，確認吻合就放行），否則擋綠，原因「清單 N 款只跑 M 款，缺 list_idx …」。清單外的款只提示、不算覆蓋；缺 `list_idx` 的列無法歸位、不算覆蓋。
無清單檔→擋綠「覆蓋率未知（無清單）」，`partial_confirmed.no_list: true` 才放行。上列欄位形狀錯→擋綠並說明。
**預定清單由 init 寫入**：`init_run_meta.py --game NAME`（可重複，順序＝清單序、`idx` 從 1 起）寫出 `full-game-list.json`＝`{"games":[{"idx":1,"name":"NAME","nth":0,"source":"init_run_meta"},…]}`（清單只能由 init 寫，不得手改或覆寫）。每日單款／單桌段只有 1 項（帶一個 `--game`）；**games 列的 `list_idx` 必須帶對應清單項的 `idx`，同一款多輪（一輪一行）的列共用同一個 `list_idx`**（覆蓋以 `list_idx` 的集合判定，多列共用同一個不會誤判）。預定清單內的款／桌沒跑到（沒有任何帶該 `list_idx` 的列）＝擋綠；沒給 `--game` 就沒有清單，報告因「無清單」不算全綠（除非 `partial_confirmed.no_list` 確認）。**預定清單的封閉規則**（清單只要有**任一項**帶 `"source"` 鍵，**或** run-meta 有 `planned_games` 錨點，就套用；`init --game` 寫出的每項都帶 `"source":"init_run_meta"`）：
1. 每一列都必須歸到某個預定項（`list_idx` 在清單內）且 `name`（Python `str.strip()`：去頭尾空白，含全形空白與 NBSP，**不去零寬空白**；內部逐字）等於預定名；缺 `list_idx`、`list_idx` 在清單外、名稱不符一律擋綠（`plan_unbound_rows`／`name_mismatch`，`data_fix`），報告列「預定名 vs 實際名」與 idx。被重測取代的錯名列仍計入（保守、可見）。
2. **第二錨點 `planned_games`**：`init --game` 同時在 run-meta 寫 `"planned_games":[名稱…]`（依序對應 idx 1..N；只補不覆蓋、相同冪等、不同退出 2；`--extra` 不得帶此鍵）。run-meta 有此鍵＝init 曾寫預定清單，之後清單被洗掉標記、換成不可列舉檔、刪除、清空、頂層放 `source`、名稱或順序被改，一律 `plan_shape`（`data_fix`）；錨點本身形狀錯（非空字串 list 以外）也是 `plan_shape`。清單有標記但 run-meta 無錨點時照本規則其餘各點（不放寬）。此鍵不影響驗證器的其他檢查。
3. **不接受任何確認放行**：`partial_confirmed` 的 `missing_list_idx`／`no_list`／`list_unusable` 對這種清單一律無效（報告註明已忽略）。每日段的預定項沒測到（含捕魚進不去改跑電子替補）**沒有任何方法變綠**，替補款自己的下注驗證照常。
4. 標記形狀不對就擋（`plan_shape`）：部分項有標記部分沒有、`source` 值不是 `"init_run_meta"`（拼錯不會被當成沒標記）、帶標記項 `name` 不是非空字串（空名稱會讓比對恆通過）。
5. 報告（四個輸出）印一行：「預定名稱比對：N 項已比對」；非 init 寫的清單印「未套用（清單非 init 寫入）」。
沒有任何項帶 `source` 的清單（SKILL run mode 抓的清單、手寫清單）完全不套用：全庫實測有清單名與列名不同語言的 run（5 個目錄），不同源。
**名稱比對的極限**：比的是 runner 寫進列的 `name`（runner 須寫「實際進到那一款」的名稱）；若 runner 進了 B 卻寫 A，機械上看不出來，只能靠截圖／後台遊戲名人工核對。錨點同理只防「清單被改」，防不了 runner 寫錯 `name`；預定項沒測到（含替補）沒有任何方法變綠。**批次工具流程的限制**：`append_batch` 以 `game_name or name or list_name` 回填列名，腳本沒回遊戲內名稱時回填的是清單名，名稱比對恆通過；若回填譯名則誤紅。預定清單（`init --game`）主要給每日段手動 runner，搭配批次工具時名稱比對的保證較弱。**已知極限**：未帶 `--game` 的段，事後手寫的清單不論有沒有標記，機械上都分不出是不是預定的，可以綠；init 拒收只擋住透過 init 補錨點這條路。
已存在 `full-game-list.json` 時 init：內容相同＝冪等；不同＝退出 2、不覆蓋。結果檔已有列且尚無清單時帶 `--game`＝退出 2（預定清單須在開跑前寫入，不可事後補）。**區分**：每日段（一段 1 款或 1 桌）一律用 `init --game` 寫預定清單；「不可列舉標記檔」只限 SKILL run mode 的真人品牌批次、無法事先列出桌清單時。
`full-game-list.json` 可為頂層 list 或 `{"games":[…]}`；檔案存在但 JSON 壞／形狀不對＝產生器非零退出，不當作沒清單。
**不可列舉清單**：頂層是 object、`games` 缺或為空 list、且帶任一標記（`source` 必須**完全等於小寫** `"unenumerable"`，大小寫或空白不同不算；`"source":"unenumerable"`、`"enumerable":false`、`"unenumerable":true`）的標記檔（真人等無法列出遊戲的型態；例 `{"source":"unenumerable","note":"…","games":[]}`）→ 覆蓋率顯示「不可列舉（以對帳為準）」，**不擋全綠、不需 `partial_confirmed`**；但 games 有效列數為 0 時判非全綠（原因「不可列舉清單且無任何測試紀錄」）。`games` 非空時有標記也照一般清單處理。沒有標記的空清單＝形狀錯；object 既無 `games` 也無標記＝形狀錯、非零退出。**例外**：不可列舉時 run-meta 的 `planned_list_idx`／`partial_confirmed` 形狀錯只提示、不擋全綠（沒有清單可比對，這些欄位不參與判定）。
覆蓋率顯示字樣（run-summary「覆蓋率」與 qa 報告 KPI 一致，「總款數」在無法得知時也用同一字樣）：
- `X/N`：清單內跑過 X 款／清單 N 款（未寫 `planned_list_idx`）；
- `指定範圍 M/K；清單內跑過 X/N`：有 `planned_list_idx` 時；
- `未知（無清單）`（沒有清單檔）、`未知（空清單）`（清單檔存在但 0 項）、`未知（清單 idx 有誤）`（清單項 idx 缺／壞／重複）、`不可列舉（以對帳為準）`（不可列舉標記檔）。
**遊戲代碼比對（只提醒）**：每列的 `code` 對它 `list_idx` 那一項清單的 `code`（轉成字串、去頭尾空白後比）。不一致、或清單項有 `code` 而列沒有＝報告列出 `list_idx` 與兩邊的值；清單或列沒有 `code`、對不到清單項、清單 idx 重複的列比不了，報告寫出「N／M 列可比」。全部可比且一致時不顯示；沒有清單時不比。不影響全綠與覆蓋數字。
清單項必須用 `idx` 欄存清單序（`run_idx`／`lobby_idx` 不當別名；缺 `idx` 時擋綠並提示偵測到的欄名）。清單 `idx` 接受整數或純數字字串（如 `"3"`）；games 列的 `list_idx` 必須是整數（字串不算、視為缺）。
`partial_confirmed` 放行還要求預期範圍內實跑至少 1 款（有 `planned_list_idx` 看指定範圍內，沒有看清單內），否則擋綠。
run-summary「覆蓋率」：未寫 `planned_list_idx` 時＝清單內跑過的款／清單款（X/N）；有 `planned_list_idx` 時分開顯示「指定範圍 M/K；清單內跑過 X/N」（M＝預期範圍內跑過、K＝預期款數、X＝清單內跑過、N＝清單款數；實跑超出指定範圍的款另以提示列出）。無清單時顯示「未知（無清單）」。qa 報告另保留「通過類款數」（乾淨＋附條件通過）。
另：`idx` 不是整數的列（null、小數、布林、字串、缺欄）不進餘額鏈、報告註明列數，且一律不算全綠。

## 編號
| 欄 | 意義 |
|---|---|
| `idx` | **執行序**：寫入該列時「檔內現有最大 idx ＋ 1」，整檔唯一、遞增。補跑／重測也是新 idx。餘額鏈、截圖檔名（`g{idx}-*.png`）都用它。 |
| `id` | 執行序識別字串（如 `g001`）。**不是代碼來源**：報告的代碼欄只認 `code`，或以 `list_idx` 查清單且名稱吻合；查無／被名稱守門拒絕時一律留空，不從 `id` 推。 |
| `list_idx` | **清單序**：對應 `full-game-list.json` 的 `idx`。code／名稱查表用它（無 `list_idx` 才退回 `idx`，僅供名稱／代碼查表；覆蓋判定只認 `list_idx`）。`--range` 指的是它。 |

`lobby_idx`、`run_idx` 等不是別名（曾有重複／語義不明的情形），驗證器與報告不讀。

## 兩種列形（同款不得混用）
- **一款一行**：必填 `rounds`（整數 >=0，該列含幾輪）；`bet`／`delta`／`win` 為該款合計。
- **一輪一行**：必填 `round`（輪序整數 >=1），同款多列；每列是該輪的 `bet`／`delta`／`win`。
- 通過類（`PASS` 與附條件通過）列的 `rounds` 必須 >=1；非通過列可填實際嘗試輪數、`0` 或 `null`（沒量到）。
- `rounds` 與 `round` 不得同列並存；`rounds` 不得是 list（已不接受的寫法）；局號不可寫進 `round`（用 `round_id`）。
- 同款（判定規則見最後一節：`code` 優先，其次 `list_idx`，其次正規化 `name`；union-find 分組）若既有 `rounds` 列又有 `round` 列＝混用，驗證器報錯；
  同款同 `round` 重複出現且後者沒有 `retest_of`＝報錯；大廳把同一款遊戲列兩次時，各自從 `round` 1 編起，但要 `full-game-list.json` 證明：兩列的 `list_idx` 都在清單內（清單 idx 不重複），兩項都有 `code`、彼此相同且等於列的 `code`，才不算重複。證明不了（清單編號填錯、沒有清單或壞清單、清單項沒有 `code`）＝報錯：`list_idx` 填錯就改正；大廳真的列了兩次就在清單那兩項補上相同的 `code`；真的重測就帶 `retest_of`。

## 截圖（`screenshots`，必填）
- 每列必填，值是**檔名陣列**，檔名相對 `report_dir/screenshots/`，每列至少 1 張；失敗列的失敗截圖（如 `g{idx}-fail.png`）也要列進該列。
- 純檔名規則：不含 `/`、`\`、`..`，不是絕對路徑，副檔名限 png／jpg／jpeg（大小寫不拘）；驗證器對每個檔名驗存在、非空、magic bytes。
- 真人（一輪一列）每輪至少 1 張、捕魚（一場一列）每場至少 1 張；同一張截圖可被多列共用（例如注單紀錄頁）。
- 張數與命名不固定，**寫實際存檔的**；不得從 `idx` 推測檔名。
- **缺截圖不計入通過**：通過類列（乾淨或附條件）只要 `screenshots` 欄不合格或任一張無效（判定與驗證器同一份 `resolve_shots`），`status` 照實保留、不改寫，但報告把它另列「缺截圖」，不計入乾淨通過或附條件通過。計數單位沿用「款」：被計入的列中任一列缺截圖，整款就是缺截圖（未知、非通過仍優先，維持原分類）；五類（乾淨通過／附條件通過／缺截圖／非通過／未知）加總＝款數。明細表狀態照實顯示並註記「缺截圖，不計入通過」；JSON 為 `missing_shot`（款數）、`missing_shot_rows`（列數）。
- 批次腳本的截圖檔名格式與唯一性見 `docs/batch-script-skeleton.md`「截圖檔名」。
- 🔴 檢查的極限：只證明「檔案存在、非空、是圖檔、路徑合規」，**不證明截圖內容與該列相關**（同一張圖被所有列共用、或貼錯款的圖，一樣會過）；內容真偽仍靠人工與後台對帳。
- `games.csv` 的 `screenshots` 欄是該列檔名以分號相連。檔名以 `=`、`+`、`-`、`@` 開頭時，CSV 內會前置單引號（防 Excel 當公式執行）；比對檔名以 `games.jsonl` 為準。

## 重測
- 重測＝**另補一行新紀錄**：新 `idx`、同款（`list_idx` 同原列）、`status` 為重測類（`PASS_ON_RETEST`、`PASS_MANUAL_RETEST`；
  重測仍失敗則寫該次失敗的 status；批次路徑（`append_batch.py`）重測仍失敗時會補行並帶 `retest_of`，不補行也合法；批次路徑重測成功（觀測為乾淨 PASS）時由 append 改寫為 `PASS_ON_RETEST` 並帶 `retest_of`）、**必填 `retest_of`＝原列 `idx`**。
- 不得使用巢狀 `retest` 物件；不得用「編號重複」推斷重測。
- `rerun_marker`（可選，批次路徑 `append_batch.py` 對 `LOAD_FAIL`／`BET_NOT_PLACED` 列寫入）：`no_trace`＝append 當下列上未見下注跡象，`trace_or_unknown`＝有跡象或無法判斷；僅供 make_batch 的自動重跑參考，不是資金閘門。
- 重測類 status 必帶 `retest_of`；帶 `retest_of` 的列 status 不得是乾淨 `PASS`（否則一個假 PASS 就能抹掉原列的失敗）。
- `retest_of` 須指向**存在、唯一、idx 較小、同款**的列；多列重測同一原列（分叉）視為歧義，報錯且不採用。
- 統計與覆蓋率「同款取最後一次」：被合法 `retest_of` 指到的原列不計入統計（`report_common.effective_rows`）；
  一輪一行時重測列與原列的 `round` 必須相同，否則視為斷鏈。斷鏈一律不採用、全部列照計並由驗證器報錯。**餘額鏈永遠算全部列。**

## 型態分流與注單紀錄閘門（`flow_kind`）
`flow_kind` 決定一列走哪套通過閘門（run-meta 層級，列上可覆寫；見上節）。維持 `schema_version=2`：`flow_kind` 必填。

| 型態 | 通過類列的閘門 |
|---|---|
| `spin` | 既有規則（`bet_evidence`：扣款或紀錄二擇一、`arith_settle` 等）；`record_gate`／`rec_count` 不適用 |
| `live`、`other` | `record_gate`：`bet_record_seen` 為布林 `true`，**或** `rec_count_after == rec_count_before + 1`（剛好 +1；兩個筆數都須是非負整數）。`bet_debited` 可為 null，**單獨為 true 不算**（餘額訊號兩個方向都會騙）。`rec_count` 一致性：`bet_record_seen=true` 但兩筆數都有值且沒增加＝錯誤；`false` 但筆數增加＝錯誤；筆數一次增加 >=2＝錯誤（疑似重複下注）；`bet_record_seen` 必須是布林（字串 `"true"` 不算證據、`null_vs_zero` 也報錯） |
| `fishing` | **以「場」為單位**（見下）：場列通過須 `bet_record_seen` 為 `true` 或 `rec_count_after > rec_count_before`（一張注單涵蓋多發，增量可為 0／1／2，所以**不套**「剛好 +1」與「>=2 報錯」）；紀錄沒觀測時只能標 `PASS_PENDING_BO`（見下）（12-20 裁示：部分捕魚拿不到注單號），且仍受 `bet_evidence` 約束 |

**捕魚「場」與「發」的表示法**（不改任何既有欄位編碼）：
- 一場＝`games.jsonl` 的**一列**（`flow_kind=fishing`、`rounds=1`）；`status`、`bet_record_seen`、`rec_count_before`／`rec_count_after`（整場開始前／結束後的注單紀錄筆數）都是**場層級**的值，閘門只看這一列。`bet` 是整場投入總額（不是單發注額），`delta` 通常為 null 或不作為閘門（餘額是輔助，不是證據）。
- 「發」＝場列內的欄位，**不另開 `games.jsonl` 列**：`shots`（非負**整數**＝本場發射總數，誤觸也計；歷史資料的 `shots` 就是整數發數，語意維持不變）與選填 `shot_details`（object 的 list，逐發明細，內容不受閘門約束，例如每發 `rec_count_before`／`rec_count_after` 可為 0→0）。`shots_total` 已取消（不存在這個欄位；`shots` 本身就是發數）。
- 逐發不另開列的理由（已用合成樣本實測）：另開 `round` 列會與場列的 `rounds` 撞 `shape_mix`（同款列形混用＝錯誤），且逐發列也會被 `record_gate`／`bet_evidence` 與全綠逐列判到。
- 捕魚一場一列：通過列應 `rounds=1` 且不用 `round` 形狀，否則 `rec_count` 警告。
- `shots` 不是非負整數（含舊的 list 寫法）、`shot_details` 不是 object 的 list＝`rec_count` 錯誤；只放觀測值，沒量到填 null。
- **已知缺口（P2，未解）**：`reconcile_bo.py` 以 `rounds`／`rounds_count` 當每列預期注單張數；捕魚一場一列 `rounds:1` 但後台可能有多張單（合成實測：1 列對 3 張 → `rounds_mismatch`、不算全平）。**這是對帳端口徑問題，不是供應商缺陷，勿據此判供應商有問題**；也不得為了讓它變綠而把 `rounds_count` 改成實際張數（那會讓檢查恆等於通過值）。
- **筆數證據的 `bet_evidence` 互動**：`live`／`other` 列 `rec_count_after == rec_count_before + 1`、捕魚場列筆數增加，本身就是紀錄證據：`bet_evidence` 對這些列放行，`bet_debited` 可為 null、`bet_record_seen` 欄可缺。`spin` 列的 `bet_evidence` 不變（筆數不算證據）。
- **`PASS_PENDING_BO`（僅捕魚場列）**：只在「紀錄沒觀測」時成立——`bet_record_seen` 為 null／缺，且兩個筆數至少一個為 null／缺；`bet_record_seen=false`、或兩筆數都有值卻沒增加＝負證據，不得標 PENDING_BO。真人／other 沒有這個例外。
- **列覆寫 `flow_kind`**：非 `spin` 的 run 裡，列覆寫成 `spin`（替補款）是繞過注單紀錄閘門的入口：一律 `flow_kind` 警告（列出 idx）；覆寫 `spin` 而 `note` 為空或缺＝錯誤，須在 `note` 註明替補原因。列上 `"flow_kind": null` 視為非枚舉＝錯誤：沒要覆寫就不要寫這個欄位。非 spin 的 run 不會把 `record_gate`／`rec_count` 標不適用（含 0 列；0 列是「未評估」）。
- `rec_count` 警告：筆數減少（after<before）、或只觀測到一邊（一邊 null）——前者多半是讀成可見列數而非總數。
- `delta` 全 null 的真人／捕魚／other 通過列：驗證器只加一則警告（結算讀值未經機械驗證，輸贏金額請以後台為準），不擋全綠；`pass_needs_measure` 的「整檔沒有任何數值 delta＝錯誤」只計 `spin`（與型態無法判定）的列。

`record_gate`／`rec_count` 在整個 run 都是 `spin` 列時標 `not_applicable`（不適用≠未評估；報告 banner 寫明「本 run 無真人／捕魚／other 列」）。有列型態無法判定時不標不適用（未評估要大聲），且該列的 `record_gate` 記 skipped、不默認成任何型態；`flow_kind` 缺漏本身是錯誤。

## 注單號與局號
| 欄 | 意義 |
|---|---|
| `bo_betid`／`bo_betids` | **後台**注單號（post 對帳釘回；多輪用陣列）。 |
| `betid` | **遊戲端**注單號。`ingame_betid`、`ingame_bet_id` 是別名（讀取時補進 `betid`）。 |
| `round_id` | 遊戲局號。`ingame_round_id` 是別名。 |
| `round` | 輪序（小整數），**不是**局號。 |

- 別名與正名同列但值不同＝報錯（`alias_conflict`）。
- 顯示注單號時 `bo_betid` 優先、退回 `betid`（`betid_str`）；`betid` 不再從 `bo_betid` 回填。

## 與對帳（reconcile_bo.py）的對應
- 每列預期輪數：`rounds_count`→`rounds_attempted`→`rounds`（整數；list 寫法已不接受，由驗證器報錯）→一輪一行列（`round` 為 1..1000 的整數、無 `rounds`）固定 1。
  一輪一行**只檢查每列 1 張單，不檢查同款逐輪列數**。輪數與後台張數不符會擋全平。
- 後台標準檔 `bo-rows.jsonl` 的局號正名 `round_id`（`round` 為向下相容別名），與 games 的 `round`（輪序）無關。

## null 規則
沒量到的值一律填 `null`，**不填 0、不填空字串**。

驗證器只檢查這些量測欄：`bet`、`delta`、`win`、`est_win`、`before_bal`、`immediate_bal`、`after_bal`（外加三個三態欄 `bet_debited`、`bet_record_seen`、`win_equals_bet`，見下節）。選擇理由與判定：
- 型別必須是數字或 null；空字串＝**錯誤**；字串數字／布林＝**錯誤**（報告會靜默當成沒值）。
- `bet`、`before_bal`、`after_bal` 為 0＝**警告**（下注額 0、餘額 0 幾乎不可能是真實量測）。
- NaN／Infinity（`json` 會讀進來）不是數值：`null_vs_zero` 報錯，`pass_needs_measure` 視為沒有數值 delta。
- `delta`、`win` 的 0 是**合法值**（輸局 `win=0`；`win==bet` 保本 `delta=0`），只有 status 是沒進到量測步驟的
  `LOAD_FAIL`／`BAL_UNREADABLE`／`DRY_RUN`／`LAUNCH_OK` 時才警告。
- 通過類（`PASS` 與附條件通過）的列 `delta` 應是數字：個別列缺＝**警告**（部分型態如真人／捕魚以遊戲內紀錄為閘門）；
  **所有** `spin`（含型態無法判定）的通過類列都沒有數值 `delta`＝**錯誤**（整檔沒有任何餘額變化證據，防全 null 假通過）（`pass_needs_measure`）；`live`／`fishing`／`other` 通過列不計入這條（以注單紀錄為閘門），它們 `delta` 全 null 時只加一則警告「結算讀值未經機械驗證」。
- 警告不影響結果碼與全綠；錯誤才會。

## 下注成立證據欄（debit-then-credit，判準本文在 CLAUDE.md）
| 欄 | 型別 | 意義 |
|---|---|---|
| `immediate_bal` | 數字或 null | 點下注後、結算動畫前讀到的餘額；沒讀到填 null。 |
| `bet_debited` | `true`／`false`／null | 證據 (a)：是否**觀測到**點下注後立即扣款（`immediate_bal ≈ before_bal − bet`）。`true`＝觀測到；`false`＝明確觀測到沒扣；`null`＝沒觀測到、沒去看或無法判斷。**不得用推測填 `true`**（結構化欄位只放觀測值）。 |
| `bet_record_seen` | `true`／`false`／null | 證據 (b)：是否**觀測到**遊戲內投注紀錄或平台注單筆數多了一筆。`true`＝觀測到多一筆；`false`＝明確看了紀錄、沒多；`null`＝沒去看或看不清。 |
| `win_equals_bet` | `true`／`false`／null | 觀測到的 `win` 是否等於 `bet`（保本局）。`win` 沒讀到填 null。保本局淨 `delta` 為 0 是合法的乾淨 `PASS`，用這欄標記而不是只寫 `note`。 |
| `est_win` | 數字或 null | **推估**中獎值（`after_bal − before_bal + bet`），僅在 `win` 讀不到（`win` 為 null）時填；報告一律標「推估」。`win` 有觀測值時填 null。 |

- 下注成立證據**二擇一**（僅限 `flow_kind=spin`；`live`／`other`／`fishing` 只認紀錄證據＝`bet_record_seen` 或筆數證據，單獨扣款不算，見「型態分流與注單紀錄閘門」）：`bet_debited == true` 或 `bet_record_seen == true`。兩者皆未觀測到 → 不得 `PASS`：
  - 兩欄皆為 `false`（有正面證據沒下注：餘額沒動且紀錄沒多一筆）→ `BET_NOT_PLACED`；
  - 其餘（任一為 `null` 且另一個不是 `true`）→ `BET_UNCONFIRMED`（下注未確認；非通過類，不是「未下注」）。
- `win` 有觀測值：PASS 要求 `after_bal == before_bal − bet + win`（容差 0.01），對不上＝`PASS_WITH_ANOMALY`。
- `win` 讀不到（null）：下注成立證據已有＋結算讀值穩定即乾淨 `PASS`；`win` 留 null、`win_equals_bet` 留 null，推算值寫 `est_win`（報告標「推估」）。`est_win` 是專用推估欄，不得回填 `win`，兩者不得同時有值。
- 報告呈現（D2a）：摘要列「N 款中獎值為推估（待後台對帳）」（`est_win` 有值、`win` 與 `est_win` 並存、或 `win_is_estimate` 為 true 的款；只統計，不影響全綠）。
  「中獎」分兩類：**畫面讀到**（`win` 為觀測值且 >0，只看 `win`）／**依餘額推定**（`win` 為 null 或來源不明時，結算後 > 下注前 − 注額；明細附依據句，
  可能受前一款派彩晚入帳影響；**只對通過類列推定**——下注沒成立的列〔`BET_NOT_PLACED`、`LOAD_FAIL` 等〕餘額沒動時這個不等式恆成立，推定會把沒下注誤報成中獎）。`win` 觀測為 0 就不算中獎，即使餘額看似增加。報告不得把推定寫成「觀察到中獎」。
- 驗證器除檢查型別外（`bet_debited`／`bet_record_seen`／`win_equals_bet` 必須是布林或 null，字串「true」＝錯誤；`est_win`、`immediate_bal` 與 `before_bal` 同為數字或 null，空字串／字串數字／布林＝錯誤；填 0 不警告），另有兩條機械規則（錯誤計入 rc、不算全綠）：
  - `bet_evidence`：通過類列（含附條件通過）的 `bet_debited` 與 `bet_record_seen` **兩欄必填**（值可為 null，代表沒觀測），且**至少一個為 `true`**。缺任一欄（含兩欄皆缺、只寫一欄）、或兩欄都沒有 `true`（含兩欄皆 null）→ 錯誤；一 true 一缺欄也是錯誤（缺欄＝沒交代另一證據的觀測狀態）。真人／捕魚等以遊戲內或平台紀錄為閘門的型態同樣適用：通常 `bet_record_seen` 為 `true`，`bet_debited` 照實填 `true`／`false`／`null`，不得省略欄位。非通過類列（`BET_UNCONFIRMED` 等）不受此規則管。
  - `win_consistency`：`win_equals_bet` 為布林但與觀測的 `win`／`bet` 矛盾（容差 0.01）→ 錯誤；`win` 為 null 卻 `win_equals_bet` 非 null → 錯誤；`win` 與 `est_win` 同時非 null → 錯誤。
  限制：驗證器只能擋「欄位彼此矛盾」，擋不住「欄位本身是推測填的」（觀測真偽仍靠截圖與後台對帳）。
- 真人／捕魚等以遊戲內或平台紀錄為閘門的型態，通過列 `delta` 可為 null 的既有規則（見「null 規則」）照舊。

## 統計口徑（四支工具一致）
先套 `retest_of` 取代（`effective_rows`），再**逐款以最後一行為準**分級（`report_common.game_grades`／`summarize_games`；款的判定見最後一節的「同款」）：
- 非逐輪的同款多列（沒有 `retest_of` 的重複執行）→ 取 `idx` 最大的那一行（「以新行為準」）：先 LOAD_FAIL 後 PASS＝該款通過；先 PASS 後 FAIL＝該款非通過。
- 一輪一行（各列 `round` 不同）→ 同一輪重複的列先取最後一行，再對各輪取最差（未知＞非通過＞缺截圖＞附條件通過＞乾淨通過）：10 輪中任一輪（最後一次）失敗＝該款非通過。
- 邊界：缺 `idx` 的列排在有 `idx` 者之前（有 `idx` 的優先當最後一行）；同 `idx` 取檔內較後者；同款若既有無 `round` 的列又有逐輪列，無 `round` 的列另取最後一行，再與各輪一起取最差。
- `all_green` 仍逐**列**判（任何一列非乾淨就不算全綠），不受「以最後一行為準」影響；因此「款以最後一次計為通過」但同款較早列非乾淨時，報告仍非全綠，且三支工具都會註明「N 列非乾淨（同款以最後一次計為通過）」。
「N 款」指標（乾淨通過／覆蓋率／已覆蓋款數）都用不重複款數；一輪一行的 1 款×10 輪算 1 款。重試列數＝實際被採用的 `retest_of` 連結數；沒有 `retest_of` 的重複執行另顯示「同款重複執行 N 列」（不含一輪一行的合法多列），並註明「以最後一次為準」。
名詞：run-summary 的「覆蓋率」＝跑過的款／清單款數；qa 報告的「通過類款數」＝逐款分級為乾淨或附條件通過的款數（JSON 鍵 `games_covered`）。列數（執行列、明細表、餘額鏈）仍是全部列。

## 欄位清單
<!-- fields:begin -->
- 必填：`idx`、`name`、`status`、`rounds`（一款一行）或 `round`（一輪一行）、`screenshots`（非空陣列，見 screenshot_evidence）；通過類列 `bet_debited`、`bet_record_seen` 也必填（值可 null，至少一 true，見 bet_evidence）
- 建議：`list_idx`、`code`、`gid`
- 型態與紀錄筆數（非 spin 列用）：`flow_kind`（列上覆寫）、`rec_count_before`、`rec_count_after`、`shots`、`shot_details`
- 量測：`bet`、`delta`、`win`、`est_win`、`before_bal`、`immediate_bal`、`after_bal`
- 下注成立證據（三態布林或 null）：`bet_debited`、`bet_record_seen`、`win_equals_bet`；推估：`est_win`
- 時間：`before_read_time`、`spin_time`、`after_read_time`
- 注單號／局號：`betid`、`ingame_betid`、`ingame_bet_id`、`round_id`、`ingame_round_id`、`bo_betid`、`bo_betids`
- 重測：`retest_of`（禁用：`retest`）
- 其他：`id`、`nth`、`bo_gamename`、`oops_count`、`retries`、`note`
<!-- fields:end -->

`spin_time`／三個時間欄格式 `YYYY-MM-DD HH:MM:SS`（與後台 `betTime` 同時區）；驗證器也接受 ISO-8601（`T` 分隔、`Z`／±hh:mm）。
`idx` 順序必須與 `spin_time` 順序一致（空值跳過；同檔混用有時區與無時區＝不可比，報錯）。

## status 字彙
唯一定義處是 `report_common.py` 的分級表（乾淨通過／附條件通過／非通過）；未登記的值一律當「未知」亮紅。
runner 文件 `.claude/agents/game-batch-runner.md` 的 status 清單區塊必須等於該分級表的聯集（有測試守住）。
重測類 status＝`report_common.RETEST_STATUSES`。

## 驗證器（`scripts/validate_games_jsonl.py`）
`uv run scripts/validate_games_jsonl.py <report_dir> [--json]`；rc：0 無錯、
1 有錯、2 致命。檢查項（每項輸出 evaluated／skipped／violations；evaluated==0 標「未評估」而非通過）：

| 檢查 | 內容 |
|---|---|
| `parse` | 壞行、最後一行被截斷、空檔／全壞行（無資料可驗＝錯誤） |
| `status_vocab` | status 在分級表內 |
| `required_fields` | `idx` 整數、`name` 非空；`list_idx` 缺＝警告 |
| `row_shape` | `rounds` 整數 或 `round` 整數，二選一 |
| `shape_mix` | 同款列形混用、同款同輪重複（`list_idx` 不同時，清單兩項的 `code` 相同且等於列的 `code` 才不算；沒有 `list_idx` 就當成重複） |
| `idx_order` | `idx` 整數、唯一、遞增 |
| `idx_vs_spin_time` | `idx` 順序與 `spin_time` 一致；無法解析的非空值報錯；可比不足 2 列標「未驗」 |
| `retest_nested` | 巢狀 `retest` 物件 |
| `retest_of` | 指向存在／唯一／較早／同款、非乾淨 PASS、無分叉；重測類 status 必帶 `retest_of` |
| `alias_conflict` | `betid` 與別名、`round_id` 與別名同列不同值 |
| `null_vs_zero` | 見「null 規則」 |
| `pass_needs_measure` | 通過類列 `delta` 應是數字（個別缺＝警告）；`spin`（含型態無法判定）通過列全缺＝錯誤；真人／捕魚／other 通過列 `delta` 全 null＝警告（結算讀值未經機械驗證） |
| `bet_evidence` | 通過類列兩證據欄必填（可為 null）且至少一個為 `true`；缺欄、或兩欄皆無 `true`＝錯誤；非 spin 列的筆數證據（live／other +1、捕魚增加）視為紀錄證據而放行 |
| `win_consistency` | `win_equals_bet` 與 `win`／`bet` 矛盾、`win` 為 null 而 `win_equals_bet` 非 null、`win` 與 `est_win` 並存＝錯誤 |
| `arith_settle` | 通過類列 `after_bal == before_bal − bet + win`（容差 0.01），對不上＝**警告**（只提醒）；略過：`win` 為 null、`est_win` 有值或 `win_is_estimate` 為 true（推估款，算式由 `after−before+bet` 反推、恆成立）、`delta` 為 null 的型態、`PASS_WITH_ANOMALY`、缺任一數值 |
| `immediate_debit` | 觀測到 `bet_debited` 為 true 時，若 `immediate_bal`、`before_bal`、`bet` 都有值，要求 `immediate_bal ≈ before_bal − bet`（容差 0.01），對不上＝**警告**（只提醒） |
| `flow_kind` | run-meta 必須有 `flow_kind`（`spin`／`live`／`fishing`／`other`）；缺、非枚舉＝錯誤；列上 `flow_kind` 覆寫也須在枚舉內 |
| `record_gate` | `live`／`other` 通過類列：`bet_record_seen` 為 `true` 或筆數剛好 +1；`fishing` 場列：`bet_record_seen` 為 `true` 或筆數增加，否則只能 `PASS_PENDING_BO`；無真人／捕魚／other 列時標 `not_applicable` |
| `rec_count` | 紀錄筆數型別與一致性（真人／other／捕魚場列）：非負整數；`seen=true` 但沒增加、`seen=false` 但增加＝錯誤；真人／other 增量 >=2＝錯誤；捕魚 `shots`／`shot_details` 型別；無真人／捕魚／other 列時標 `not_applicable` |
| `screenshot_evidence` | 每列 `screenshots` 必須是**非空陣列**（欄位缺、null、非陣列、空陣列＝錯誤），每個檔名都要通過：純檔名（無 `/`、`\`、`..`、非絕對路徑）、副檔名 png／jpg／jpeg、真實路徑在 `report_dir/screenshots/` 內、檔案存在、非 0 byte、開頭是 PNG／JPEG magic bytes。**所有 status 與所有 flow_kind 的列都適用**（含 `LOAD_FAIL`、`BET_UNCONFIRMED` 等失敗列）；同一檔可被多列共用（真人整桌紀錄頁、捕魚場列）。違規訊息帶 idx、檔名與狀態（`missing`／`empty`／`not_image`／`bad_name`）。不從 `idx` 推檔名、不掃目錄。報告明細表「截圖」欄以相對連結呈現；全綠檢查另見擋綠原因 |

所有檢查一律評估，沒有任何檢查因「舊格式」被略過。

**提醒類檢查（`arith_settle`、`immediate_debit`）一律只產生 warning**：不改 rc、不改 status、不進全綠的阻擋條件
（全綠只看 `blocks_green` ＝ rc 為 1／2，或投注額還沒下完、應該只下最低的卻下過較高的、沒寫或寫錯 `stake_mode`（抽測上線前的舊 run 除外），見 `stake_mode`）。報告頂端另有**黃色提醒框**列出對不上的 `idx`（超過 30 筆標「顯示 N/M」）。
容差 0.01 沿用「`win_equals_bet`／PASS 公式」的既有定義；比較前先取 6 位小數，避免浮點雜訊誤報。`arith_settle` 與 `immediate_debit`
的「略過」要計入 `skipped`，沒有任何可驗列時標「未評估」而不是通過。
**產出必標 `schema_version` 與 `flow_kind`**（`scripts/init_run_meta.py` 每段開跑前寫入；批次工具 `append_batch` 自動建 run-meta 時須帶 `--flow-kind spin`，且只接受 spin，`make_batch`／`append_batch` 遇 `live`／`fishing`／`other`（run 或列層級）、或 v2 缺 `flow_kind`，以及 `stake_mode` 是 `sample`（一款遊戲要記好幾列）一律退出 2、不寫任何檔）。`make_batch` 對「沒有 run-meta／壞檔／缺版本」的目錄（含已有結果列的舊目錄）一律退出 2、不寫帳本、不寫 `--out`，提示「舊資料請開新目錄」。`stake_mode` 沒有寫時兩支工具照收、只在 stderr 提醒補寫（不代填）。缺版本不會被默默當成 2：整份報告致命、不算全綠。

**已知盲區與適用範圍**
- **0901 版 append 的回填列**：舊工具把推估值直接填進 `win`，且沒有 `est_win`／`win_is_estimate` 標記。這類列（`win` 有值、卻無 `est_win`、`win_is_estimate`）**無法與觀測值區分**，報告可能把它計為「畫面讀到中獎」，`arith_settle` 對它恆通過（`win` 由同一公式反推）。不要用 `win_source` 之類自由文字判斷（結構化欄位只放觀測值，裁決不住在自由文字）；這是已知盲區，不是已解決。
- `arith_settle`：`rounds` 為 list 的列（舊多輪寫法，一列＝多輪合併）一律略過；`immediate_debit`：`rounds` > 1 或為 list 的列略過（`immediate_bal` 只對應其中一輪）。
- 真人／捕魚列若 `delta` 填了數值，`arith_settle` 會照一般列評估（只有 `delta` 為 null 才略過）；這類型態以遊戲內或平台紀錄為閘門，對不上時請以紀錄為準。

## 本規格自行選定的細節（請人確認）
- 「同款」分組（唯一定義是 `report_common.game_groups_ex` 的演算法，下列是它的描述；不是逐對規則）：
  1. 有 `code`（strip）的列依 `code` 成群；`code` 不同絕不併。
  2. 沒有 `code`、有 `list_idx` 的列先依 `list_idx` 彼此成群，再以**整群**去找第 1 層的候選群。
  3. 只有 `name` 的列各自去找所有既有群的候選；沒有候選者彼此依正規化 `name`（NFKC、去空白、不分大小寫）成群。
  - 併入條件只有一條：**候選群恰好一個**才併入。候選＝該群至少一列與之「同款比對為真」且沒有任何一對為假。
    （兩列比對：都有 `code` 比 `code`；否則都有 `list_idx` 比 `list_idx`；否則比正規化 `name`；都不可比＝不可比。）
  - 候選 >=2 個、或與同時併入同一群的其他單位互相衝突 → **自成一款並列入歧義**（驗證器警告、三份報告頂端灰色提醒，不影響全綠）。
  - 保證：同群內任兩列不會有「比對為假」；`code` 相同必同群；結果與輸入順序無關（窮舉測試守住）。
  - 理由：同一款在不同批次／重排後 `list_idx` 可能不同，以 `code` 為準才不會拆開同款；沒有 `code` 的列不當橋把不同款併起來。
- 重測類 status 集合：`PASS_ON_RETEST`、`PASS_MANUAL_RETEST`。
- `list_idx` 在驗證器層級是警告而非必填；但覆蓋判定只認 `list_idx`，缺了就算沒跑到預定清單的款（擋綠），所以每列都應帶。
- 0 值只對 `bet`／`before_bal`／`after_bal`（以及特定 status 下的 `delta`／`win`）警告，且不影響結果碼。

**沒有可用清單時的 planned 比對**：無清單、空清單、清單 idx 有誤這三種情況下，若有 `planned_list_idx`，仍以 `缺款 = planned − 已跑 list_idx` 比對（planned 本身是整數集合，不需要清單）；缺款非空時另加一條 confirmable 原因（`missing`／`zero_ran`／`unplaced_rows`），須 `missing_list_idx` 吻合才放行，清單那條仍要 `no_list`／`list_unusable` 確認，兩條各自確認、都過才全綠。覆蓋文字附「；指定範圍 M/K」。清單不可用時無法判斷 planned 是否為清單子集，**不檢查**。`list_idx_bad` 原因文字附「清單有效 idx N 項、其中已跑 X 項」。不可列舉清單不參與（planned 不參與判定）。

## 擋綠原因分類（`coverage_check` 的 `reason_codes`）
`coverage_check` 回傳 `reasons`（字串 list）與一一對應的 `reason_codes`（`{code, kind, text}`；三支產生器 JSON 輸出 `coverage_reason_codes`）。`kind` 只有兩種，且**放行與 kind 完全一致**：`confirmable` 的原因，確認欄位寫對就一定放行；`data_fix` 的原因，寫任何確認都不能放行（有測試守住）。
- `confirmable`（SKILL 編排層停下來問測試人員）：
  - `missing`（有缺款）、`zero_ran`（預期範圍內實跑 0 款）、`unplaced_rows`（有列缺 `list_idx`）→ `partial_confirmed.missing_list_idx` ＝實際缺款；已寫但對不上＝未確認、要重問；
  - `no_list`（無清單檔）→ `partial_confirmed.no_list: true`；
  - `empty_list`（空清單檔）、`list_idx_bad`（清單項 idx 缺／壞／重複，含只有 `run_idx`／`lobby_idx`）→ `partial_confirmed.list_unusable` ＝當前原因碼；放行後提示「測試人員確認清單不可用：…」，覆蓋文字維持「未知（空清單）」／「未知（清單 idx 有誤）」；有 planned 時附「；指定範圍 M/K」後綴。
- `data_fix`（需修正資料，不問人、不寫確認欄位）：`planned_not_subset`、`planned_shape`、`partial_confirmed_shape`（含 `list_unusable` 不是字串）、`bad_idx_rows`（games 有 `idx` 非整數的列；含不可列舉都加）、`unenumerable_no_rows`。
