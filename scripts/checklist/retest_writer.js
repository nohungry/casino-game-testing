// retest_writer.js — 在測試人員已登入 Google 的瀏覽器裡，把一條 Bug 的複驗結果寫進 Buglist 分頁：
// 處理狀態那一格換成新的值，問題說明那一格在原文下面加幾行。只動這兩格，原文不重貼（原文裡的紅字、檔案連結才不會不見）。
//
// 用法：在那本試算表的一般編輯頁面，先執行兩個標記行之間的全部文字，後面接一個呼叫；網頁重新整理以前，之後只要執行呼叫：
//   await checklistRetest("where")          目前分頁的 gid、名稱框的內容、輸入位置在不在儲存格、這支腳本的核對碼
//   await checklistRetest("focus")          把輸入位置移到名稱框，接著用鍵盤打那一格的位置
//   await checklistRetest("typed", "F12")   打完位置、按 Enter 之前核對
//   await checklistRetest("same", …)        選著那一格、沒有在編輯：內容跟讀取時相同才回傳，不同就丟錯誤。只讀
//   await checklistRetest("set", …)         選著那一格、沒有在編輯：內容跟讀取時相同，才換成新的值（處理狀態）
//   await checklistRetest("editing", …)     那一格在編輯中：編輯框裡的字跟讀取時相同才回傳。只讀
//   await checklistRetest("append", …)      那一格在編輯中：在輸入位置貼上一行字，再看編輯框裡多出來的是不是剛好那一行
// 後面四個整行照抄 retest.py text --before 印的，不要自己寫。
//
// 為什麼用腳本貼：瀏覽器工具直接在儲存格打中文，字不會進去。貼上用的是「貼上」事件，不動到這台電腦的剪貼簿。
// 選一格分成 focus、用鍵盤打位置、typed、按 Enter 四步：用滑鼠點名稱框再打字，字曾經打進儲存格。
//
// same、set、editing、append 核對這些，有一項不對就丟錯誤，什麼都不寫：
//   - 呼叫的最後一個值，是這支腳本與前面六個值合起來的雜湊；不同就是抄錯、漏抄，或貼進頁面的腳本不完整。
//   - 開著的是那一本試算表的那一個分頁，名稱框是那一格，輸入位置在儲存格。
//   - 那一格現在的內容（去掉多餘的空白以後）的核對碼，等於呼叫裡給的：讀取以後有人改過，或列的位置變了，就不會寫。
//     same、set 用「複製」事件讀選取的那一格；editing、append 讀編輯框裡的字。
//     沒有進入編輯時編輯框是空的，核對碼對不上，所以 append 不會在沒有編輯的格子上貼（那樣會把整格換掉）。
//     很長的數字（例如注單號）讀取時已經換成記號（見 sheet_reader.js），程式算核對碼用的也是記號：這裡把那一格現在的內容一行一行
//     用同樣的換法換過再算（asRead；retest.py 的 check_code 相同）。數字不同，記號就不同，照樣擋下。要貼的字不換，照原本的數字貼。
// 核對碼與雜湊算好以後，重新讀一次那一格；之後到貼上都沒有 await，核對過的內容不會在貼上之前變掉。
// set 貼上以後再讀一次，要是新的值；append 貼上以後，編輯框裡的字要是原本的加上那一行。不是就丟錯誤：
//   append 還沒有按 Enter，按 Esc 就放棄這次編輯，原本的內容不變。
// 貼上只表示試算表收下了；寫得對不對，要重新讀取整個分頁，用 retest.py check 核對。字的顏色這支腳本不管。
//
// 標記行之間只放這個函式：雜湊由它的全部文字算出，AI 也要整段貼上，所以說明寫在這裡、不寫在裡面。

// BEGIN retest
async function checklistRetest(op, cell, text, check, book, gid, sha256) {
  globalThis.checklistRetest = checklistRetest;
  const hex = async (value, bytes) => {
    const digest = await crypto.subtle.digest("SHA-256", new TextEncoder().encode(value));
    return Array.from(new Uint8Array(digest, 0, bytes), (byte) => byte.toString(16).padStart(2, "0")).join("");
  };
  const norm = (value) => (value || "").replace(/[\u00ad\u061c\u115f\u1160\u180e\u200b-\u200f\u202a-\u202e\u2060-\u206f\u3164\ufeff\uffa0]/g, "")
    .split(/[\s\x1c-\x1f\x85]+/).filter(Boolean).join(" ");
  const marked = (text) => text.replace(/[0-9](?:[ -]?[0-9]){12,}/g, (found) => {
    let hash = 0x811c9dc5;
    for (const char of found) hash = Math.imul(hash ^ char.charCodeAt(0), 0x01000193) >>> 0;
    return `〔數字${found.replace(/[ -]/g, "").length}位#${hash.toString(16).padStart(8, "0")}〕`;
  });
  const asRead = (value) => (value || "").split("\n").map((line) => marked(norm(marked(line)))).filter(Boolean).join(" ");
  const script = checklistRetest.toString().replace(/\r\n?/g, "\n");
  const box = document.querySelector("#t-name-box");
  if (!box) throw new Error("這一頁沒有名稱框，不是試算表的編輯頁面");
  const openGid = () => new URLSearchParams(location.hash.slice(1)).get("gid");
  const input = document.activeElement;
  const inCell = Boolean(input) && input.id === "waffle-rich-text-editor";

  if (op === "where") return { gid: openGid(), nameBox: box.value, inCell, script: await hex(script, 6) };
  if (op === "focus") {
    box.focus();
    box.select();
    if (document.activeElement !== box) throw new Error("輸入位置沒有移到名稱框，不要打字");
    return { focused: true };
  }
  if (op === "typed") {
    if (input !== box || box.value !== cell) {
      throw new Error(`「${cell}」沒有打進名稱框（名稱框現在是「${box.value}」）；按 Esc 取消，不要按 Enter，再從 focus 重來`);
    }
    return { typed: cell };
  }
  const editing = op === "editing" || op === "append";
  if (!editing && op !== "same" && op !== "set") throw new Error(`沒有 ${op} 這個動作`);

  const stop = (why) => { throw new Error(`什麼都沒有寫：${why}`); };
  const shown = (value) => (value ? `「${value.length > 40 ? `${value.slice(0, 40)}…` : value}」` : "空白");
  const send = (type, clipboardData) => !input.dispatchEvent(new ClipboardEvent(type, { clipboardData, bubbles: true, cancelable: true }));
  const selected = () => {
    const now = new DataTransfer(), table = "application/x-vnd.google-spreadsheet-compact-table+json";
    if (!send("copy", now) || !["text/plain", table].every((type) => now.types.includes(type))) return null;
    const plain = now.getData("text/plain").replace(/\r\n?/g, "\n");
    const lines = plain.match(/^"((?:[^"]|"")*[\t\n](?:[^"]|"")*)"$/);
    if (!lines && /[\t\n]/.test(plain)) return null;
    return { text: asRead(lines ? lines[1].replaceAll('""', '"') : plain), formula: now.getData(table).includes('"=') };
  };
  const read = editing ? () => ({ text: asRead(input.innerText), formula: false }) : selected;
  const place = () => {
    if ((location.pathname.match(/\/d\/([\w-]+)/) || [])[1] !== book) stop("開著的試算表不是要寫的那一本");
    if (openGid() !== gid) stop(`開著的分頁是 gid=${openGid()}，要寫的是 gid=${gid}`);
    if (box.value !== cell) stop(`選取的是「${box.value}」，要寫的是「${cell}」`);
  };

  place();
  if (!inCell) stop("輸入位置不在儲存格：還沒有按 Enter，或開著對話框");
  if ((op === "set" || op === "append") && (typeof text !== "string" || !norm(text) || /[\t\n\r]/.test(text))) stop("要貼的字要是一行，不能是空白");
  const first = read();
  if (!first) stop("讀不到選取的那一格現在的內容；要選單獨一格，而且不在編輯中");
  const seen = await hex(first.text, 6);
  const wanted = await hex(JSON.stringify([script, op, cell, text, check, book, gid]), 32);

  place();
  const now = read();
  if (!now || now.text !== first.text || (editing && document.activeElement !== input)) stop("核對的時候，這一格的內容或輸入位置變了；再做一次");
  if (wanted !== sha256) stop("呼叫或腳本跟程式印的不同，有地方抄錯或漏抄；重新照抄整支腳本與 text --before 印的那一行");
  if (seen !== check && editing) {
    stop(`${cell} 編輯框裡現在是${shown(now.text)}，跟讀取時的內容不同：還沒有進入編輯，或讀取以後有人改過。先按 Esc，再重新讀取分頁`);
  }
  if (seen !== check) stop(`${cell} 現在是${shown(now.text)}，跟讀取時的內容不同：有人改過，或列的位置變了。重新讀取分頁`);
  if (op === "same") return { same: cell };
  if (op === "editing") return { editing: cell };
  if (now.formula) stop("這一格有公式");

  const pasted = new DataTransfer();
  pasted.setData("text/plain", text);
  if (!send("paste", pasted)) stop("試算表沒有接收貼上的內容；可能沒有編輯權限");
  const after = [editing ? now.text : "", asRead(text)].filter(Boolean).join(" ");
  for (let tries = 0; (read() || {}).text !== after; tries++) {
    if (tries === 10 && editing) {
      throw new Error(`貼上以後，${cell} 編輯框裡的字不是原本的加上這一行：按 Esc 放棄這次編輯（還沒有按 Enter，原本的內容不會變），再重新讀取分頁，看這一格有沒有被改到`);
    }
    if (tries === 10) {
      throw new Error(`貼上以後，${cell} 不是「${text}」：下拉選單可能沒有這個選項，或沒有編輯權限。畫面上有提示就截圖、按取消；重新讀取分頁，告訴測試人員`);
    }
    await new Promise((resolve) => setTimeout(resolve, 200));
  }
  return op === "set" ? { set: cell } : { appended: cell, chars: Array.from(text).length };
}
// END retest
