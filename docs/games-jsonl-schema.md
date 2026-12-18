# games.jsonl 格式規格（唯一真源）

`games.jsonl` 由 `game-batch-runner` 寫出，由 `gen_run_artifacts.py`／`gen_qa_report.py`／`reconcile_bo.py` 讀取，
由 `scripts/validate_games_jsonl.py` 驗證。**欄位定義只在本檔**；runner／SKILL／reconciler 文件只引用本檔並保留範例。
程式端的別名與狀態分級在 `.claude/skills/qa-report/report_common.py`。

## 規則版本（schema_version）
- `run-meta.json` 的 `schema_version`（整數）決定驗證器用哪套規則：**>=2 → new**（錯誤計入、報告頂端亮紅且不算全綠）；
  **缺欄或 1 → legacy**（同樣檢查只當提醒，輸出明示「以舊版規則檢查」，不影響全綠判定）。
- `run-meta.json` 存在但壞掉、或 `schema_version` 是怪值（非整數、<1）＝致命，不會靜默降為 legacy。
- 目前版本：**2**。run mode 建 `run-meta.json` 時一律寫 `"schema_version": 2`。
- 舊 run 不回填；新規則沒有真實資料驗過，只靠合成樣本測試（見 `tests/test_games_schema.py`）。

## 編號
| 欄 | 意義 |
|---|---|
| `idx` | **執行序**：寫入該列時「檔內現有最大 idx ＋ 1」，整檔唯一、遞增。補跑／重測也是新 idx。餘額鏈、截圖檔名（`g{idx}-*.png`）都用它。 |
| `id` | 執行序識別字串（如 `g001`）。**不是代碼來源**：報告的代碼欄只認 `code`，或以 `list_idx` 查清單且名稱吻合；查無／被名稱守門拒絕時一律留空，不從 `id` 推。 |
| `list_idx` | **清單序**：對應 `full-game-list.json` 的 `idx`。code／名稱查表用它（無 `list_idx` 才退回 `idx`，僅限舊資料）。`--range` 指的是它。 |

`lobby_idx`、`run_idx` 等不是別名（舊資料有重複／語義不明），驗證器與報告不讀。

## 兩種列形（同款不得混用）
- **一款一行**：必填 `rounds`（整數 >=0，該列含幾輪）；`bet`／`delta`／`win` 為該款合計。
- **一輪一行**：必填 `round`（輪序整數 >=1），同款多列；每列是該輪的 `bet`／`delta`／`win`。
- 通過類（`PASS` 與附條件通過）列的 `rounds` 必須 >=1；非通過列可填實際嘗試輪數、`0` 或 `null`（沒量到）。
- `rounds` 與 `round` 不得同列並存；`rounds` 不得是 list（舊版寫法）；局號不可寫進 `round`（用 `round_id`）。
- 同款（判定規則見最後一節：`code` 優先，其次 `list_idx`，其次正規化 `name`；union-find 分組）若既有 `rounds` 列又有 `round` 列＝混用，驗證器報錯；
  同款同 `round` 重複出現且後者沒有 `retest_of`＝報錯。

## 重測
- 重測＝**另補一行新紀錄**：新 `idx`、同款（`list_idx` 同原列）、`status` 為重測類（`PASS_ON_RETEST`、`PASS_MANUAL_RETEST`；
  重測仍失敗則寫該次失敗的 status；目前 SKILL 6.5 流程在重測仍失敗時不補行，補行也合法）、**必填 `retest_of`＝原列 `idx`**。
- 不得使用巢狀 `retest` 物件；不得用「編號重複」推斷重測。
- 重測類 status 必帶 `retest_of`；帶 `retest_of` 的列 status 不得是乾淨 `PASS`（否則一個假 PASS 就能抹掉原列的失敗）。
- `retest_of` 須指向**存在、唯一、idx 較小、同款**的列；多列重測同一原列（分叉）視為歧義，報錯且不採用。
- 統計與覆蓋率「同款取最後一次」：被合法 `retest_of` 指到的原列不計入統計（`report_common.effective_rows`）；
  一輪一行時重測列與原列的 `round` 必須相同，否則視為斷鏈。斷鏈一律不採用、全部列照計並由驗證器報錯。legacy 資料若帶合法 `retest_of`，一樣套用取代。**餘額鏈永遠算全部列。**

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
- 每列預期輪數：`rounds_count`→`rounds_attempted`→`rounds`（整數，舊版 list 取長度）→一輪一行列（`round` 為 1..1000 的整數、無 `rounds`）固定 1。
  一輪一行**只檢查每列 1 張單，不檢查同款逐輪列數**。輪數與後台張數不符會擋全平。
- 後台標準檔 `bo-rows.jsonl` 的局號正名 `round_id`（`round` 為向下相容別名），與 games 的 `round`（輪序）無關。

## null 規則
沒量到的值一律填 `null`，**不填 0、不填空字串**。

驗證器只檢查這些量測欄：`bet`、`delta`、`win`、`before_bal`、`after_bal`。選擇理由與判定：
- 型別必須是數字或 null；空字串＝**錯誤**；字串數字／布林＝**錯誤**（報告會靜默當成沒值）。
- `bet`、`before_bal`、`after_bal` 為 0＝**警告**（下注額 0、餘額 0 幾乎不可能是真實量測）。
- NaN／Infinity（`json` 會讀進來）不是數值：`null_vs_zero` 報錯，`pass_needs_measure` 視為沒有數值 delta。
- `delta`、`win` 的 0 是**合法值**（輸局 `win=0`；`win==bet` 保本 `delta=0`），只有 status 是沒進到量測步驟的
  `LOAD_FAIL`／`BAL_UNREADABLE`／`DRY_RUN`／`LAUNCH_OK` 時才警告。
- 通過類（`PASS` 與附條件通過）的列 `delta` 應是數字：個別列缺＝**警告**（部分型態如真人／捕魚以遊戲內紀錄為閘門）；
  **所有**通過類列都沒有數值 `delta`＝**錯誤**（整檔沒有任何餘額變化證據，防全 null 假通過）（`pass_needs_measure`）。
- 警告不影響結果碼與全綠；錯誤才會。

## 統計口徑（四支工具一致）
先套 `retest_of` 取代（`effective_rows`），再**逐款以最後一行為準**分級（`report_common.game_grades`／`summarize_games`；款的判定見最後一節的「同款」）：
- 非逐輪的同款多列（沒有 `retest_of` 的重複執行）→ 取 `idx` 最大的那一行（「以新行為準」）：先 LOAD_FAIL 後 PASS＝該款通過；先 PASS 後 FAIL＝該款非通過。
- 一輪一行（各列 `round` 不同）→ 同一輪重複的列先取最後一行，再對各輪取最差（未知＞非通過＞附條件通過＞乾淨通過）：10 輪中任一輪（最後一次）失敗＝該款非通過。
- 邊界：缺 `idx` 的列排在有 `idx` 者之前（有 `idx` 的優先當最後一行）；同 `idx` 取檔內較後者；同款若既有無 `round` 的列又有逐輪列，無 `round` 的列另取最後一行，再與各輪一起取最差。
- `all_green` 仍逐**列**判（任何一列非乾淨就不算全綠），不受「以最後一行為準」影響；因此「款以最後一次計為通過」但同款較早列非乾淨時，報告仍非全綠，且三支工具都會註明「N 列非乾淨（同款以最後一次計為通過）」。
「N 款」指標（乾淨通過／覆蓋率／已覆蓋款數）都用不重複款數；一輪一行的 1 款×10 輪算 1 款。重試列數＝實際被採用的 `retest_of` 連結數；沒有 `retest_of` 的舊資料另顯示「同款重複執行 N 列」（不含一輪一行的合法多列），並註明「以最後一次為準」。
名詞：run-summary 的「覆蓋率」＝跑過的款／清單款數；qa 報告的「通過類款數」＝逐款分級為乾淨或附條件通過的款數（JSON 鍵 `games_covered`）。列數（執行列、明細表、餘額鏈）仍是全部列。

## 欄位清單
<!-- fields:begin -->
- 必填：`idx`、`name`、`status`、`rounds`（一款一行）或 `round`（一輪一行）
- 建議：`list_idx`、`code`、`gid`
- 量測：`bet`、`delta`、`win`、`before_bal`、`after_bal`
- 時間：`before_read_time`、`spin_time`、`after_read_time`
- 注單號／局號：`betid`、`ingame_betid`、`ingame_bet_id`、`round_id`、`ingame_round_id`、`bo_betid`、`bo_betids`
- 重測：`retest_of`（禁用：`retest`）
- 其他：`id`、`nth`、`bo_gamename`、`oops_count`、`retries`、`screenshots`、`note`
<!-- fields:end -->

`spin_time`／三個時間欄格式 `YYYY-MM-DD HH:MM:SS`（與後台 `betTime` 同時區）；驗證器也接受 ISO-8601（`T` 分隔、`Z`／±hh:mm）。
`idx` 順序必須與 `spin_time` 順序一致（空值跳過；同檔混用有時區與無時區＝不可比，報錯）。

## status 字彙
唯一定義處是 `report_common.py` 的分級表（乾淨通過／附條件通過／非通過）；未登記的值一律當「未知」亮紅。
runner 文件 `.claude/agents/game-batch-runner.md` 的 status 清單區塊必須等於該分級表的聯集（有測試守住）。
重測類 status＝`report_common.RETEST_STATUSES`。

## 驗證器（`scripts/validate_games_jsonl.py`）
`uv run scripts/validate_games_jsonl.py <report_dir> [--profile auto|new|legacy] [--json]`；rc：0 無錯（或 legacy）、
1 new 有錯、2 致命。檢查項（每項輸出 evaluated／skipped／violations；evaluated==0 標「未評估」而非通過）：

| 檢查 | 內容 |
|---|---|
| `parse` | 壞行、最後一行被截斷、空檔／全壞行（無資料可驗＝錯誤） |
| `status_vocab` | status 在分級表內 |
| `required_fields` | `idx` 整數、`name` 非空；`list_idx` 缺＝警告 |
| `row_shape` | `rounds` 整數 或 `round` 整數，二選一 |
| `shape_mix` | 同款列形混用、同款同輪重複 |
| `idx_order` | `idx` 整數、唯一、遞增 |
| `idx_vs_spin_time` | `idx` 順序與 `spin_time` 一致；無法解析的非空值報錯；可比不足 2 列標「未驗」 |
| `retest_nested` | 巢狀 `retest` 物件 |
| `retest_of` | 指向存在／唯一／較早／同款、非乾淨 PASS、無分叉；重測類 status 必帶 `retest_of` |
| `alias_conflict` | `betid` 與別名、`round_id` 與別名同列不同值 |
| `null_vs_zero` | 見「null 規則」 |
| `pass_needs_measure` | 通過類列 `delta` 應是數字（個別缺＝警告；全缺＝錯誤） |

legacy 時不評估 `required_fields`、`row_shape`、`shape_mix`（舊資料沒有這些欄），其餘當提醒。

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
- `list_idx` 在 new 為警告而非必填。
- 0 值只對 `bet`／`before_bal`／`after_bal`（以及特定 status 下的 `delta`／`win`）警告，且不影響結果碼。
