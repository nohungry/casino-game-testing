# 寫計畫

`test-checklist` 的主對話寫 `<第一站>/plan.json` 時照這裡做。欄位的定義見 [`docs/checklist-run.md`](../../../docs/checklist-run.md)「計畫（plan.json）」。

測試時，每一項通不通過由 AI 看畫面判定，金額由 AI 自己算。所以計畫要寫到測試員照著做就知道：看哪裡、讀哪幾個數字、怎麼算、什麼情況算未通過。`plan_validate.py` 只檢查格式與範圍，不檢查這樣測夠不夠。

## 先讀這些

1. `python3 scripts/checklist/plan_cache.py suggest --session '<第一站>'`：`known` 是上次確認過的測法，照用；`unknown` 要自己寫。
2. `<第一站>/lists/test-list.json`：這次的清單。每一項剛好寫一筆：Case、全檢表的測試項目、事前確認都要。
3. 測試員先看一遍留下的：`<第一站>/notes.md`、站點筆記 `reports/site-notes/<站點>.md`、大廳遊戲清單 `<第一站>/evidence/games-<遊戲商>.json`。入口、會員與上層代理、各種設定在後台哪一頁，都從這裡來。

最上層：`schema` 是 1。`snapshot_sha256` 抄清單的 `sha256`。`platform` 抄 `session.json` 的：電腦版 `PC`，手機版抽測 `MOBILE`。`only` 照 `runs.py roles` 列的（測全部是 `null`）。

## 每一項怎麼寫

一筆的樣子：

```json
{"id": "<識別碼>", "scope": "game", "kind": "money",
 "method": {"source": "supplement", "text": "進入遊戲，用最低的投注額下一注。讀遊戲內的下注前餘額、投注額、贏分、結算後餘額。"},
 "derive_from": [], "own_test": true,
 "expect": "結算後餘額等於下注前餘額減投注額加贏分。",
 "fail_when": "結算後餘額跟算出來的不同，或下注以後餘額沒有變。",
 "search_places": ["遊戲內的餘額與投注額"], "needs": ["look", "bet"],
 "will_test": true, "skip_reason": null, "skip_quote": null, "motion": false, "is_launch": false, "governs": []}
```

- **做法**（`method` 的 `text`）：一步一步寫出要做什麼、看哪個畫面。寫「看」，不寫「截圖」：什麼時候留圖，照 `site.md`「看畫面與留圖」。
- **跟錢有關的項目**（扣款、派彩、餘額、注單、報表的數字）：做法要寫出讀哪幾個數字、在哪裡讀。預期（`expect`）寫出算式。未通過的情況（`fail_when`）寫哪個數字對不上。
- **要跟別處核對的項目**（遊戲內紀錄、後台注單、報表的合計）：寫出兩邊各在哪裡、比哪幾欄、合計怎麼加。要對哪幾份報表、每一份看哪幾欄，照 `backoffice.md`「報表互相核對」列的寫。
- **未通過的情況**要具體，看畫面就能判斷，例如「圖片破圖、空白，或顯示別間遊戲商的圖」。不能跟預期寫成一樣。「沒有這個功能」不寫進未通過的情況：沒有的功能，結果是無此功能，不是未通過。
- **應該被擋下的項目**（維護、關閉遊戲館、禁玩、禁止下注、餘額上限、贈禮開關、金額不足）：預期寫做不到、餘額沒有變、後台沒有注單，設定改回以後做得到。提示訊息的文字只記錄，不寫成通過的條件，也不寫進未通過的情況。贈禮開關只寫「贈送」能不能按，不用真的送出。判定的做法在 `backoffice.md`「應該被擋下的項目」；金額不足的條件不一樣，也在那一節。
- **遊戲進行中才設定餘額上限的項目**：做法寫明用哪一種結算比較慢的局（例如免費遊戲、要等開獎的局）。一般的一局幾秒就結算，來不及送出設定。順序在 `backoffice.md`「遊戲進行中才設定餘額上限」。
- **要找的地方**（`search_places`）：事前確認以外，每一項都要列出要看過哪些畫面，才能說沒有這個功能。
- **需要什麼**（`needs`）照做法寫：只看畫面 `look`、看手機版 `mobile`、要下注 `bet`、要讀後台的報表或注單 `reports`、要用第二個會員 `second_account`、要改後台設定 `settings`、站上要有活動 `activity`。
- **種類**（`kind`）只是說明用的標籤，選最接近的一種，不影響怎麼判定。可以選的見 `docs/checklist-run.md`「檢查種類」。事前確認一定是 `precheck`，範圍是 `provider`。
- **範圍**（`scope`）：看遊戲商入口的是 `entrance`。沒有寫只看一次的，就是 `game`，每款遊戲都測。報表、後台設定這類整間看一次就夠的是 `provider`。
- **要下注的項目，至少一項的範圍是 `game`**：都寫成整間測一次，只下過一款遊戲就會算測完。範圍是 `game`、而且 `needs` 有 `bet` 的項目，第二個會員的遊戲也要測。
- **遊戲商名稱**：做法、預期、未通過的情況、要找的地方，一律寫 `{遊戲商}`，不寫真的名稱。
- **每一項的文字單獨看就懂**：測法會記住、下次照用，Case 的編號與順序卻會變。不寫「照 Case 3 進入遊戲」或「同上」，直接寫出怎麼做。這次的遊戲名稱、帳號、入口編號也不要寫進去。
- **Case 涵蓋全檢表項目**：Case 的測試內容與預期結果有寫到那個項目的重點，才放進 `derive_from`，`own_test` 寫 `false`，`method` 的 `source` 寫 `case`。沒有對應的 Case，或只碰到一部分，`own_test` 寫 `true`，自己寫測法，`source` 寫 `supplement`。事前確認也寫 `supplement`。
- **動畫、視訊**：`motion` 寫 `true`，測的時候隔一點時間看三次畫面。
- **開啟遊戲的項目**：`is_launch` 寫 `true`，換替補要靠它的結果。全檢表項目只由 Case 判定時，標在那個 Case。有列替補就一定要有一項。
- **事前確認問「有沒有某功能」的**：把跟那個功能有關的項目列進 `governs`。
- **不測**（`will_test` 寫 `false`）只有這幾種原因：`settings_off` 沒有測試帳號、不能改設定；`no_account` 沒有第二個會員，也建不了（先照 `backoffice.md`「建立測試帳號」建一個）；`other_site` 要在別的站測；`tester_excluded` 測試人員指定不測，要在 `skip_quote` 附原話；`no_method` 沒有測法。項目麻煩、要等很久、要改設定，都不是不測的理由。想不出測法時先問測試人員，不要自己寫 `no_method`。
- 不寫 `params`、`also_look`：寫了會被擋下。

## 會員、遊戲、入口

- **遊戲商**（`providers`）：每一間寫 `name`、`type`（類型）、`entrances`、`total_games`、`games_evidence`、`games`。樣子見最下面「好幾站」的範例。
- **大廳的遊戲**：`games_evidence` 寫大廳遊戲清單的檔案。`total_games` 要等於那份清單的遊戲數。要測的遊戲，名稱照那份清單寫。
- **會員**（`members`）：一個 `main`、一個 `second`，各寫上層代理。只有一個帳號時不寫 `second`；需要的話可以建一個（`backoffice.md`「建立測試帳號」）。
- **要測的遊戲**（回歸測試）：5 款遊戲是 `main`，挑不同玩法、包含大廳排在前面的。再列 2 款以上的遊戲當 `backup`，與 1 款不同的遊戲當 `second_member`。
- **要測的遊戲**（新遊戲商）：全部遊戲都是 `main`，沒有替補。再挑 1 款以上的遊戲多寫一筆 `second_member`。
- **入口**：`id` 是「平台編號/排序」。前台會員實際看到的那一個，`main` 寫 `true`。

## 要改的後台設定（`settings`）

測試員只改這裡列出的設定。一筆的樣子：

```json
{"id": "S1", "setting": "bet_ban", "timing": "test", "level": "member", "target": "member01", "providers": ["甲"],
 "page": "會員資料的下注設定", "to": "禁止下注改成開；測完改回關", "items": ["<識別碼>"]}
```

可以改的只有這十種。密碼、角色、權限不在裡面，不能改：

| 代碼（`setting`） | 是什麼 | 可以用的層級（`level`） |
|---|---|---|
| `bet_ban` | 禁止下注 | `member` |
| `balance_cap` | 餘額上限 | `member` |
| `gift` | 贈禮功能 | `member` |
| `provider_switch` | 遊戲商開關 | `member`、`agent` |
| `live_limit` | 真人限紅 | `member` |
| `hall_switch` | 遊戲館開關 | `site` |
| `maintenance_now` | 緊急維護 | `site` |
| `maintenance_plan` | 例行維護 | `site` |
| `credit` | 額度增減 | `member` |
| `bill_delete` | 刪除並恢復注單 | `bill` |

- `id`：`S` 加數字，不重複。
- `level` 與 `target`：`member` 寫這次的會員，`agent` 寫代理，兩種都要在測試帳號裡（上層代理還不在的，先用 `sites.py accounts` 加進去）。`site` 寫這間遊戲商的入口編號，一筆只改一個入口。`bill` 是這次自己下的注單，`target` 寫 `null`。
- `timing`：`test` 是為了測某幾項而改，測完馬上改回，`items` 列出那幾項。`prepare` 是為了能開始測要先改好的（例如遊戲商沒有開放給測試會員、沒有勾限紅、餘額不夠下最高的投注額），整個測試期間都改著，最後改回；替測試帳號或它的上層代理開這間遊戲商的，打開以後就留著，不用改回。先試一注時已經改好的，也照實列一筆。
- `providers`：為哪幾間遊戲商而改。
- `page`：在後台的哪一頁改，照站點筆記裡這一站的叫法。
- `to`：改成什麼、測完怎麼改回。不用改回的（例如補測試額度）也寫明。
- `items`：為了測哪幾項。這幾項都要會測，而且 `needs` 有 `settings`。
- `affects`（可以不寫）：改代理的設定時，列出它底下不在測試帳號裡的帳號。
- 整站的設定與刪除注單，同站的其他人也會受影響：用 `test`，測完馬上改回。
- 整站的設定（維護、遊戲館開關）的 `to`，還要寫明萬一工具停了要怎麼手動改回：哪一頁、哪個入口、哪一欄改回什麼；維護是刪掉哪一筆。例如「遊戲館開關改成關；測完改回開。手動改回：在這一頁找到這個入口，把開關切回開，按儲存」。確認畫面會印出來，改以前測試人員就看得到。
- 同一次儲存一定要一起填的欄位（例如沒有勾限紅就不能儲存）：寫進同一筆的 `to`，測完一起改回。沒有寫到的欄位，測試員不會填。
- 能改會員的就不改代理。
- 維護、關閉遊戲館、禁玩、禁止下注、餘額上限、贈禮開關、金額不足這類項目，不改設定看不出結果：`needs` 要有 `settings`，這裡要有一筆列到它。金額不足用 `credit`：`to` 寫先把餘額降到多少、測完加回。
- 設定檔的測試帳號是 `none` 時，`settings` 寫 `[]`，需要改設定的項目寫不會測（`settings_off`）。
- 不寫 `cells`、`amount`、`max_minutes`、`may_not_restore`：寫了會被擋下。實際改哪幾格、原本是什麼，測試員改的時候才記。

## 寫完以後

1. `python3 scripts/checklist/plan_validate.py --session '<第一站>'`，改到沒有問題為止。
2. 印出確認畫面以後（`SKILL.md`「七」），貼給測試人員以前先自己看一次有「請核對」的行。那些是提醒，程式不擋。是計畫寫錯的（例如要下注的項目沒有一項是每款遊戲都測、需要改設定卻沒有列設定），先改計畫再重新印。沒有錯就留著，由測試人員決定。

## 好幾站

測法每一站相同，只有入口、遊戲、會員、設定的對象與頁面不同。這些寫在那一站的 `<S>/part.json`，四個鍵都要有，沒有就寫 `[]`：

```json
{"providers": [{"name": "甲", "entrances": [{"id": "101/1", "state": "啟用", "main": true}], "total_games": 60,
                "games_evidence": "evidence/games-甲.json",
                "games": [{"name": "遊戲一", "role": "main"}, {"name": "遊戲二", "role": "main"}, {"name": "遊戲三", "role": "main"},
                          {"name": "遊戲四", "role": "main"}, {"name": "遊戲五", "role": "main"}, {"name": "遊戲六", "role": "backup"},
                          {"name": "遊戲七", "role": "backup"}, {"name": "遊戲八", "role": "second_member"}]}],
 "members": [{"name": "member01", "role": "main", "agent": "agent01"}, {"name": "member02", "role": "second", "agent": "agent01"}],
 "settings": [{"id": "S1", "setting": "bet_ban", "timing": "test", "level": "member", "target": "member01", "providers": ["甲"],
               "page": "會員資料的下注設定", "to": "禁止下注改成開；測完改回關", "items": ["<識別碼>"]}],
 "entries": []}
```

- `providers`、`members`、`settings` 的寫法跟 `plan.json` 相同；`providers` 不用寫 `type`。
- `settings` 的 `target` 是那一站的入口編號、會員或代理，要跟著那一站的 `providers`、`members` 換。
- `entries` 只放那一站做法不同的項目，每一筆都要寫完整；沒有就是 `[]`。
- `runs.py roles` 說只測幾個 Case 的站：遊戲照 Case 寫的數量選，而且跟其他站選的不同。那幾項沒有測開啟遊戲時，不要列替補。
- 寫好以後執行 `python3 scripts/checklist/runs.py copy-plan --from '<第一站>' --to '<S>' --file '<S>/part.json'`。有問題就改 `part.json`，再執行一次。
