# Bug 的寫法與圖片

登記 Bug 時照這裡做。主對話寫說明、登記；Bug 的圖由有瀏覽器的測試員在畫面還在的時候截。

- 這一份寫的是**內容**：說明怎麼寫、圖怎麼截、紅框怎麼畫。
- **步驟與指令**在 `SKILL.md`「十一」與 [`sheet.md`](sheet.md)「登記 Bug」「上傳截圖」。`bug.json` 每一欄的規則在 `scripts/checklist/bugs.py` 的說明。
- `<S>` 是一站的測試階段資料夾（絕對路徑），`<第一站>` 是第一站的。下面例子裡的名稱都是編的。

## 什麼時候登記

1. 先看每一個問題的狀態：`python3 scripts/checklist/bugs.py propose --session '<第一站>' --provider '<遊戲商>'`
2. **確定的直接登記**（`state` 是 `to_write`），不用再問。確定不確定由程式照紀錄判斷，不要自己認定。
3. **不確定的整理給測試人員**（`state` 是 `ask`）：`python3 scripts/checklist/bugs.py ask --session '<第一站>' --provider '<遊戲商>'`。他說要登記才登記，做法在 `SKILL.md`「十二」。
4. 還沒測完的（`to_do`）先不登記：再測一次，或等複查。
5. 測試人員說過不登記的，不要再登記。換個寫法也不行。
6. **跟這間遊戲商無關的問題不登在這張表**。例如站點自己的橫幅破圖、站點的選單打不開、別間遊戲商的問題。這種問題不用 `bugs.py finding` 記，寫在回報，告訴測試人員。
7. **現金版在遊戲裡按 F5 以後回不到站點、要自己關掉分頁：正常，不登記**（`site.md`「各種情況」）。
8. **表單上已經有的那一列，「裝置」不改**，不管是誰登記的。同一個問題在另一種裝置也看到時（`same_as`），`bugs.py rows` 的 `notes` 會提醒是哪一號、現在寫什麼：告訴測試人員，請他自己改成 `PC/MB`。說找不到原本那一列的，照它說的重新執行 `write`。

## 問題說明怎麼寫

`bug.json` 的 `text` 只寫問題本身。

- **簡短**：一到兩句話，照測試人員自己寫的口氣。先看 Buglist 裡已經有的幾筆，照它們的寫法。
- **只寫看到的**：不寫推測的原因，不寫測試過程，不寫「經測試發現」這種開頭。
- **不寫遊戲商與遊戲的名稱**：程式會加在最前面，寫成「遊戲商 遊戲 問題」。遊戲超過 5 款時，名稱放在最後一行；全部的遊戲都有時，只寫全部幾款。
- **寫成遊戲商層級**：
  - 一款遊戲進不去，就寫這間遊戲商進不去。程式加在前面的那一款遊戲就是例子。
  - 兩款遊戲以上下注有問題，就是這間遊戲商下注有問題。不要一款遊戲登一條。
- **只有部分遊戲有的問題併成一條**，列出是哪些遊戲。例如有幾款遊戲的介面是英文。
  - 同一項、好幾款遊戲都看到的，程式會合成一筆，把那幾款遊戲列出來。
  - 分在不同項目的同一個問題：留一筆寫 `text`，其他的寫 `same_as`。
  - 可以先把遊戲都測完，問題蒐集好，再一次登記。
- **好幾站同一個問題只登一條**。站點欄由程式寫成合併的選項，例如 `甲站/乙站`；`text` 不用寫站點。已經登記、後來另一站也看到的（`state` 是 `add_site`），只補那一站的截圖。
- **下注類只附三樣**：下注帳號、注單號、注單日期。寫在 `member`、`bill_nos`、`bet_date`，程式會排在說明後面；`text` 不要再寫一次。
  - 有注單就要附注單號。
  - 後台查不到注單時，到遊戲內的投注紀錄找：有單號寫 `bill_nos`，只有局號寫 `round_nos`。這時 `bet_date` 寫下注的日期。
  - 這幾欄只要寫了一個，`member` 與 `bet_date` 就都要寫。跟下注無關的問題都不寫。
- **用詞**：寫「遊戲入口」「遊戲商入口」，不寫「卡片」。
- **注單類的 Bug 不分 PC 與手機**：`text` 不寫是哪一種畫面。
- **限紅類**（例如下注超過個人限紅還下得成）：`text` 要寫出這個會員的限紅設定，例如「會員限紅 A（1-100）」；`shots` 要有後台那個設定的截圖。
- 不能有 `=`、`&`、`;`。改用全形的符號，或用文字說。

例子。進不去的：

```json
{"key": "<propose 印的 key>", "type": "<類型欄的選項>", "text": "進入遊戲後一直停在載入畫面，無法進入",
 "shots": ["evidence/bug-g1-loading.png"]}
```

下注的：

```json
{"key": "<propose 印的 key>", "type": "<類型欄的選項>", "text": "點擊 Spin 下注後跳出連線異常，餘額已扣款，沒有派彩",
 "shots": ["evidence/bug-g1-spin.png", "evidence/bug-g1-bills.png"],
 "bill_nos": ["B1001"], "member": "member01", "bet_date": "2026-12-29"}
```

遊戲商是甲、在遊戲一與遊戲二看到時，第二個例子寫進表單的是：

```text
甲 遊戲一、遊戲二 點擊 Spin 下注後跳出連線異常，餘額已扣款，沒有派彩
注單號：B1001
下注帳號 member01，注單日期 2026/12/29
```

## 圖片

- **每一條 Bug 都要有圖**。`shots` 至少一張，沒有圖程式會擋下。
- **異常的地方用紅框框起來**。框的內容要跟 `text` 講的是同一件事：`text` 說餘額不對，就框餘額，不要框整個畫面。做法見「紅框」。
- **圖要清楚，Bug 的圖存 png**：`browser_take_screenshot` 的 `type` 寫 `png`，`scale` 寫 `css`，不截整頁，`filename` 寫 `<S>/evidence/<檔名>.png`。數字看不清楚就重截。
- **「甲跟乙不一致」兩邊都要截**。例如遊戲內的投注紀錄一張、後台注單一張，各框出不一樣的那個數字。`shots` 先放這一邊，再放另一邊。
- **牽涉後台設定的，設定畫面也要截**，框出那一格。例如限紅、禁止下注、遊戲商開關。
- **「沒有注單」**：在後台的投注報表篩這間遊戲商與這個會員，時間包含下注的時間，按查詢，截查無資料的畫面。畫面要看得到查詢條件。要說沒有注單，至少在下注 15 分鐘以後再查一次。
- **有紅框的圖只放進 `bug.json` 的 `shots`**。結果列的 `evidence` 照舊放沒有框的截圖：複查代理只看截圖判讀，紅框等於先告訴它看哪裡。
- **檔名是遊戲商名稱加 Bug 編號**：名稱不帶類型，編號是 Buglist 的編號，寫兩位數；同一條的第二張起加 `_2`、`_3`。例如甲電子第 1 號的兩張是 `甲_01.png`、`甲_01_2.png`。不用自己改：`python3 scripts/checklist/bugs.py rows --session '<第一站>' --before '<名稱>'` 會把 `shots` 照順序複製到 `<第一站>/bug-images`，改成這個檔名，副檔名不變。上傳與放進圖片欄照 `sheet.md`「上傳截圖」與「登記 Bug」。同一條的每一張圖都放在圖片欄的同一格，一行一張，不放在備註欄。
- 未通過要再操作一次才算數（`site.md`「各種情況」）。第二次看到時，順便照下面截一張有紅框的 png，之後就不用回來補。

## 紅框

兩種做法。畫面還在就用第一種。

框線畫在框的內側，所以框要比異常的地方大一點，每一邊多留 10 個像素左右，才不會蓋到要看的東西。

### 畫面還在：先在畫面上加框，再截圖

測試員在自己的瀏覽器做。`browser_…` 是派發時給的那個瀏覽器的工具。

1. 先截一張沒有框的，照 `site.md` 的寫法。結果列要用它。
2. 在那張圖上讀出異常那一塊的位置：左、上、寬、高，單位是圖上的像素，左上角是 0,0。截圖用 `scale` 是 `css`、不截整頁時，圖上的像素就是頁面上的位置。
3. 用 `browser_evaluate` 執行下面這一段，`function` 填整段。`BOXES` 改成剛才讀到的位置；要框好幾個地方就放好幾組。

   ```js
   () => {
     const BOXES = [[120, 340, 400, 90]];  // 每一個框：[左, 上, 寬, 高]，用截圖上的像素
     const LINE = Math.max(3, Math.round(Math.min(window.innerWidth, window.innerHeight) * 0.004));  // 框線的粗細
     for (const [left, top, width, height] of BOXES) {
       const box = document.createElement('div');
       box.className = 'checklist-bug-mark';
       box.style.cssText = `position:fixed;left:${left}px;top:${top}px;width:${width}px;height:${height}px;box-sizing:border-box;border:${LINE}px solid #FF0000;pointer-events:none;z-index:2147483647`;
       document.documentElement.appendChild(box);
     }
     return document.querySelectorAll('.checklist-bug-mark').length;
   }
   ```

   它在最上層的頁面加上紅色的框，回傳現在有幾個框。框不會擋住滑鼠，也不會動到遊戲。遊戲在內嵌框架或畫布裡也一樣：框畫在整個頁面的最上面。
4. 截圖，存成 png：`browser_take_screenshot` 的 `type` 寫 `png`，`scale` 寫 `css`，不截整頁，`filename` 寫 `<S>/evidence/<檔名>.png`。
5. 用 `browser_evaluate` 執行下面這一段，把框拿掉。它回傳拿掉了幾個；再執行一次要是 0。

   ```js
   () => {
     const marks = document.querySelectorAll('.checklist-bug-mark');
     marks.forEach((mark) => mark.remove());
     return marks.length;
   }
   ```
6. **用 Read 看一次剛截的圖**：框有沒有框到 `text` 講的地方，有沒有蓋到要看的數字。沒有框到就改 `BOXES`，重做第 3 到 5 步，存成新的檔名。

- 第 3 步到第 5 步中間不要做別的事。框留在畫面上，之後每一張截圖都會有框。
- 頁面重新整理或換頁以後框就不見了，要再加一次。
- 框的位置不對、怎麼調都對不上：先把框拿掉，截一張沒有框的 png，改用下面的做法。

### 畫面不在了：用 mark_image.py 在 png 上補框

主對話與測試員都可以做。它在截圖的複本上畫框，原圖不會變。

1. 用 Read 看那張 png，讀出異常那一塊的位置：左、上、寬、高，單位是圖上的像素，左上角是 0,0。
2. 畫框：

   `python3 scripts/checklist/mark_image.py --session '<S>' --shot 'evidence/<檔名>.png' --box '<x>,<y>,<寬>,<高>'`

   - 例如 `--box 600,300,420,180`：左 600、上 300、寬 420、高 180。
   - 要框好幾個地方，就寫好幾個 `--box`。
   - 新的圖存成原檔名後面加 `-marked`，例如 `evidence/bug-g1-spin-marked.png`。
   - 要自己取名就加 `--out`：`python3 scripts/checklist/mark_image.py --session '<S>' --shot 'evidence/<檔名>.png' --box '<x>,<y>,<寬>,<高>' --out 'evidence/<新檔名>.png'`
   - 已經有同名的圖不會蓋掉：換一個 `--out`。
   - 框線是紅色，粗細是圖片短邊的 0.4%，至少 3 個像素。
3. **用 Read 看一次輸出的 `file` 那張圖**：框有沒有框到 `text` 講的地方。
   - 沒有框到：改 `--box`，換一個 `--out`，再畫一次。
   - Read 顯示的圖可能比原圖小。輸出的 `size` 是原圖的寬與高；框偏了就照比例修正。
4. `bug.json` 的 `shots` 放輸出的 `out`。別站的截圖放輸出的 `file`（完整路徑）。

被擋下時照它說的改。常見的：

- **不是 png**（例如 jpg）：這支程式只收 png。畫面還能重現，就重現以後照「畫面還在」重新截一張。
- **不能重現，又只有 jpg**：不要自己決定。告訴測試人員這一條的圖沒有紅框與原因，由他決定。
- **框超出圖片**：它會說圖片的寬與高，照著改位置。
- **框太小**：框線會把裡面蓋滿。把框放大。

## 登記以前：確認是 Buglist 分頁

貼錯分頁會把別的分頁寫壞。動手以前看分頁名稱與 gid。

1. **讀 Buglist 以前**：Buglist 分頁的名稱與 gid 在 `<第一站>/lists/tabs.json` 的 `buglist`。表單原本沒有這個分頁、後來才從公版複製進來的，重新讀一次分頁清單，找名稱是 Buglist 的那一個。
2. **貼上以前**：`python3 scripts/checklist/sheet_batch.py show --session '<第一站>' --batch <編號>` 印的第一行有「登記 Bug」與分頁名稱，第二行是網址。這三樣要相同：
   - 那一行網址裡 `gid` 後面的數字。
   - Chrome 那個分頁網址列裡 `gid` 後面的數字。
   - `await checklistWriter("where")` 回傳的 `gid`。

   畫面下方選到的分頁名稱也要是第一行印的那一個。
3. **放圖片以前**：圖片欄是在格子裡按 `@` 放的，程式不會替你核對分頁。再看一次網址的 gid 與畫面下方的分頁名稱；名稱框要是 `bugs.py rows` 輸出的 `image_cells` 列的那一格。
4. 有一樣不同：不要貼，也不要打字。切到對的分頁，再做一次。
5. 已經貼到別的分頁：在試算表按 Ctrl+Z 復原，重新讀取那個分頁，並告訴測試人員。
