# 讀寫試算表、上傳截圖

`test-checklist` 的主對話用到試算表時照這裡做。測試員不用。

- 全部在測試人員已登入 Google 的 Chrome（Claude in Chrome）做。先問過測試人員可不可以用。
- 一律開新的分頁，做完就關掉。
- 只動這次的表單，而且只寫程式列出的格子。別人的欄位不動。公版只讀與複製。
- 不刪除任何檔案，也不丟垃圾桶：表單、分頁、雲端資料夾裡的截圖都一樣。多出來的、放錯的，告訴測試人員，由他決定。
- 好幾站時一次只做一站：一站的批次核對完，才做下一站的。
- 擷取檔（讀到的分頁）都存在那一站自己的 `<S>/lists/raw`。

## 讀

讀分頁清單與讀一個分頁都用這個做法：

1. 開那本試算表的一般編輯網址 `https://docs.google.com/spreadsheets/d/<試算表編號>/edit`。不要換成匯出或網頁檢視的網址。
2. 執行 `scripts/checklist/sheet_reader.js` 兩個標記行之間的全部文字，最後加一行呼叫。腳本照貼，不刪改。貼過一次就留在頁面上，網頁重新整理以前只要執行那一行。
   - 讀分頁清單：`await checklistReader("index", "<試算表編號>")`
   - 讀一個分頁：`await checklistReader("sheet", "<試算表編號>", "<gid>")`
3. 看回傳的 `complete`。
   - `hiddenColumns` 有列出欄：請測試人員先取消隱藏那幾欄（填完可以再隱藏），再讀一次。隱藏的欄讀不到，後面的欄會對錯位置。
   - 其他原因不是 `true`：重讀一次。還是一樣就停下，請測試人員看是不是沒有登入或沒有權限。
4. 同一頁執行 `await checklistReader("parts", 0, 6)`、`await checklistReader("parts", 6, 12)`…，直到拿完 `count` 段。說 `checklistReader` 沒有定義時，是網頁重新整理過了，從第 2 步重來。
5. 每一段都原文存起來，內容用加引號的 here-document 送：

   ```bash
   python3 scripts/checklist/sheet_capture.py piece --dir '<S>/lists/raw' --name '<名稱>' --index <i> --check <那一段的 check> <<'PIECE'
   <那一段的 text>
   PIECE
   ```
6. 存成擷取檔：`python3 scripts/checklist/sheet_capture.py put --dir '<S>/lists/raw' --name '<名稱>' --check <全部內容的 check> --reader-check <readerCheck> --pieces <count>`

`<名稱>`：讀清單時照 `SKILL.md` 寫的名稱。填表時重新讀同一個分頁，在後面加編號（例如 `checklist-電子-2`），不要蓋掉之前的。

某一段被擋下就重送一次。回傳的內容顯示成 `[BLOCKED: …]`，或同一段被擋下兩次，是瀏覽器工具遮住了它認為敏感的文字（例如很長的數字、同時有 `=` 與 `&` 或 `;` 的文字）。**不要想辦法繞過**：

- 分頁清單（`index-` 開頭的）改用「瀏覽器不能用時」的 `put-index`。
- 分頁的內容請測試人員下載成 csv，改用 `put-csv`。填表前後要用同一種方式讀，所以那個分頁之後都用 csv。

擷取檔存好以後不要手動改，改過的會被擋下。

## 寫

要寫的格子都由程式算好。一批是一個分頁。每一批都是：先讀、貼上、再讀一次核對。

1. 寫之前先重新讀那個分頁。`fill.py`、`bugs.py` 用剛讀的內容做成批次。格子裡已經有別的內容時，程式會停下或把它列出來：把位置與內容告訴測試人員，不要自己蓋掉。
2. `python3 scripts/checklist/sheet_batch.py show --session '<S>' --batch <編號>`，照印出的步驟做：
   - **貼上以前，先確認是對的分頁**（以前貼錯過分頁）。`show` 印的第一行有分頁名稱，第二行是網址。開那個網址，看兩個地方：畫面下方選到的分頁名稱，是第一行印的那一個；網址列的 gid，是第二行網址裡的那一個。有一個不對就不要貼，也不要打字：先切到對的分頁。
   - 再在那個分頁執行一次 `scripts/checklist/sheet_writer.js` 兩個標記行之間的全部文字，最後加一行 `await checklistWriter("where")`。回傳的 gid 要跟網址的相同。
   - 之後每一塊依序是：`focus` → 用鍵盤打範圍 → `typed` → Enter → 等 1 秒 → `paste` → 等 2 秒。
   - 貼上的呼叫整行照抄，不要自己寫。
   - 一次 `browser_batch` 可以放好幾塊。有一步出錯，後面的不會做。
   - 印出「換掉原本的內容」「清空原本的內容」的，是程式記得原本寫什麼、這次要改掉的格子。現在的內容跟記的不同就不會寫。
3. 等 4 秒，重新讀那個分頁。
4. `python3 scripts/checklist/sheet_batch.py check --session '<S>' --batch <編號> --after '<新的名稱>'`。通過了才算寫好。印出的提醒告訴測試人員。
5. 不同的地方是別人剛好在改：告訴測試人員是哪幾格。他說明過以後，加 `--accept` 並附原話：

   ```bash
   python3 scripts/checklist/sheet_batch.py check --session '<S>' --batch <編號> --after '<新的名稱>' --accept <<'QUOTE'
   <原話>
   QUOTE
   ```
6. 這一批不寫了：重新讀那個分頁，執行 `python3 scripts/checklist/sheet_batch.py drop --session '<S>' --batch <編號> --after '<新的名稱>'`。

直接在格子上打中文不會進去，要改文字一律用上面的做法。

## 補分頁與欄位

每執行一次 `fill.py layout`，照這個順序做完它列出的三樣，再執行一次，直到 `done` 是 `true`：

1. `steps`：要在試算表做的步驟。每一個步驟的 `text` 寫了要做什麼，做法在下面。做完一個就在畫面上確認一次。
2. `to_read`：要重新讀的分頁。名稱用它建議的。
3. `batches`：程式做好的批次（清空複製來的內容、換掉遊戲商名稱、填表頭）。照「寫」寫進去。

`done` 是 `true` 以後，執行 `fill.py layout-check`。通過了才能填結果。

各種步驟的做法。這幾種是用鍵盤與選單做的，程式不會替你核對分頁：每一個步驟動手以前，先確認開著的是對的那一本、對的分頁。看網址的試算表編號與 gid，以及畫面下方選到的分頁名稱。

- **從公版複製一個分頁**（`copy_tab`，一個約 25 秒）：
  1. 開公版的那個分頁，按分頁名稱右邊的箭頭，游標移到「複製到」，截圖。
  2. 按「現有試算表」，等 8 秒。
  3. 點選檔視窗上面的搜尋框，貼上這本表單的網址，按 Enter，等 5 秒，截圖。
  4. 要只剩一本、名稱是這次的表單、下面寫「已選取 1 個項目」，才按「插入」。
  5. 等 6 秒，出現有「完成」「開啟」兩個按鈕的視窗，按「完成」。視窗的標題可能翻譯得很奇怪，不用管。
  6. 表單最後面會多一個「「原名」的副本」。下拉選單、凍結列、統計公式都會帶過來，公版不會變。

  公版的選單裡也有「刪除」「重新命名」，只能用「複製到」。
- **改分頁名稱**（`rename_tab`）：只改剛複製進來的。在分頁名稱點兩下 → 輸入 → Enter → 等 2 秒。要改好幾個時從最右邊開始，左邊的位置才不會跑掉。
- **新增一欄**（`add_column`）：在名稱框輸入步驟寫的 `copy` 範圍、Enter → Ctrl+C → 名稱框輸入 `paste` 的位置、Enter → Ctrl+V。格式、下拉選單、統計公式都會帶過來，內容也會。內容先不用清，程式會做成批次清掉。
- **往下複製公式**（`extend_formulas`，填投注紀錄時才有）：做法同新增一欄，照步驟寫的 `copy` 與 `paste`。

程式說跟應該的樣子不同（退出碼 1）：

- 複製錯、貼錯、改錯名稱的：在試算表復原，重新讀那個分頁，再執行一次。
- 測試人員自己改的：請他說明，再加 `--accept` 並附原話：

  ```bash
  python3 scripts/checklist/fill.py layout --session '<S>' --accept <<'QUOTE'
  <原話>
  QUOTE
  ```

## 填投注紀錄

一站測完以後做。每一列由你寫。程式只檢查格式、找位置、做成批次，不算金額。

1. 找出這一站的每一注。兩個來源都要看：
   - `<S>/checks.jsonl` 裡結果列的下注明細（`observed` 的 `bets`）。同一注出現在好幾筆結果裡，只算一次。被更正的結果列不用，用更正它的那一筆：`<S>/checks-validated.json` 裡 `corrected_by` 有編號的，就是被更正的。
   - `<S>/notes.md` 的「每一注」與「投注紀錄」：測試員記的。沒有寫成結果的注，也要算進去。
   - 兩邊的合計不同時，重看那幾注的截圖，以截圖為準。分不出來就請這一站的測試員查。
2. 一個會員、一款遊戲一列，寫成 `<S>/records.json`：

   ```json
   {"rows": [{"key": "member01 遊戲一", "測試時間": "2026/12/29 14:01", "測試帳號": "member01", "遊戲商": "甲", "遊戲名稱": "遊戲一",
              "總投注額": "30", "總輸贏": "15", "進入時資產": "1000", "離開時資產": "985"}]}
   ```

   - `key` 自己取，同一列每次都用同一個。之後數字變了，程式照 `key` 找回那一列來改；換了 `key` 會多寫一列。
   - 每次都給全部的列。
   - **測試時間**：這個會員在這款遊戲第一注的時間，照分頁裡已經有的寫法。
   - **測試帳號**：會員帳號。好幾站共用一本表單時，後面加站名，例如 `member01（甲站）`。
   - **總投注額**：每一注投注額的合計。贈禮也算進去，並在遊戲名稱後面註明。
   - **總輸贏**：每一注派彩（贏分）的合計，不是淨輸贏。表單的公式用它算。
   - **進入時資產**：這款遊戲第一注下注前的遊戲內餘額。
   - **離開時資產**：最後一注結算後的遊戲內餘額。
   - 金額寫純數字，例如 `1000.5`。不加千分位、幣別、正號。
   - 沒讀到的金額給空字串。不要用別的數字倒推。
   - 合計自己加，把算式寫在回覆裡，例如 `10+10+10=30`。加完再加一次核對。
3. 重新讀投注紀錄分頁。
4. `python3 scripts/checklist/fill.py records --session '<S>' --file '<S>/records.json'`
   - `steps` 有列出步驟（有公式的空白列不夠）：先照「補分頁與欄位」的「往下複製公式」做，重新讀分頁，再執行一次。
   - `conflicts` 是表單上已經有別的內容、整列沒有寫的：告訴測試人員。
5. 照「寫」的步驟寫進去、核對。
6. 寫完重新讀分頁，看每一列後面三欄的公式。這三欄不是你寫的，程式也不比。顯示不正確的（例如「派彩錯誤」），回去對那一列的截圖：
   - 抄錯或加錯：改 `records.json`，用同一個 `key`，再從第 3 步做一次。
   - 數字都對：是這款遊戲的金額有問題。照 `SKILL.md`「十一」登記，並告訴測試人員。

## 登記 Bug

`bug.json` 怎麼寫見 `SKILL.md`「十一」。問題說明怎麼寫、圖片的規則、在截圖上標紅框的做法，照 [`bugs.md`](bugs.md)。Bug 的紀錄都放在第一站的資料夾。

1. 重新讀 Buglist 分頁。`bugs.py write` 與 `bugs.py rows` 的 `--before` 都用這一次的擷取檔名稱。
2. `python3 scripts/checklist/bugs.py rows --session '<第一站>' --before '<名稱>'`：把寫好的做成一批，並列出要上傳的截圖（`upload`）與圖片欄要加的檔名（`image_cells`）。`skipped` 是這次沒有寫的與原因。
3. 上傳截圖（下一節）。這次沒有給圖片資料夾就跳過，圖片欄留空。
4. 照「寫」把這一批寫進去。圖片欄不在這一批裡，下一步另外做。
5. 圖片欄：選那一格 → 按 `@` → 輸入檔名 → 等 3 秒 → 點選單裡那個檔案 → Enter。一格放好幾張就重複，一行一張。沒有跳出選單時，改成只寫檔名，並告訴測試人員。
6. 替已經登記的 Bug 加上另一站的截圖時：在那一格按 Enter 進入編輯，移到最後，換行再加。原本的檔名是連到檔案的，不要整格重貼。
7. 重新讀 Buglist，執行 `sheet_batch.py check`。
8. `python3 scripts/checklist/bugs.py done --session '<第一站>' --batch <編號>`：列出登記了哪幾筆（`registered`）與沒有寫成的（`not_registered`）。沒有寫成的重新做第 1、2 步。

## 上傳截圖

1. 要上傳的截圖看 `bugs.py rows` 輸出的 `upload`：`folder` 是放截圖的資料夾（`<第一站>/bug-images`），`files` 是已經改好的檔名。
2. 開雲端資料夾 `https://drive.google.com/drive/folders/<資料夾編號>`。資料夾編號是 `<第一站>/config.json` 的 `bug_image_folder.id`；`bugs.py rows` 印的步驟裡也有這個網址。
3. 執行 `scripts/checklist/drive_upload.js` 兩個標記行之間的全部文字，最後加 `checklistUpload("prepare", "<資料夾編號>")`。
4. 用 `find` 找「清單測試上傳」這個檔案欄位，用 `file_upload` 把截圖放進去。不要點它。
5. `checklistUpload("intercept", "<資料夾編號>")`
6. 按「新增」→「檔案上傳」。不會跳出選檔視窗。
7. `checklistUpload("send", "<資料夾編號>")`，等上傳完成。
8. `checklistUpload("list", ["<檔名>", …])`：都在 `found` 才算成功。在 `missing` 的，先把清單往下捲再執行一次。在 `repeated` 的是同名的檔案有兩個，請測試人員處理，不要自己刪。
9. 中途放棄：`checklistUpload("restore")`。

資料夾的權限由測試人員設定，不要改。

## 瀏覽器不能用時

- **讀分頁清單**：請測試人員給每個分頁的名稱，以及點到那個分頁時網址裡的 gid。每個分頁一個 `--tab`，全部都要列：

  `python3 scripts/checklist/sheet_capture.py put-index --dir '<S>/lists/raw' --name '<名稱>' --book-id '<試算表編號>' --title '<試算表名稱>' --tab '<分頁名稱>=<gid>'`
- **讀一個分頁**：請測試人員把那個分頁下載成 csv：

  `python3 scripts/checklist/sheet_capture.py put-csv --dir '<S>/lists/raw' --name '<名稱>' --file '<csv 檔>' --book-id '<試算表編號>' --gid <gid>`
- **寫**：`python3 scripts/checklist/sheet_batch.py paste-text --session '<S>' --batch <編號>`，把印出的內容給測試人員貼上。貼完再讀一次，執行 `sheet_batch.py check`。
- **截圖**：請測試人員自己上傳，圖片欄先寫檔名。
