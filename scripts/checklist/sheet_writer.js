// sheet_writer.js — 在測試人員已登入 Google 的瀏覽器裡，把 sheet_batch.py 做好的一批貼進試算表。
//
// 用法：在那本試算表的一般編輯頁面，先執行兩個標記行之間的全部文字，後面接一個呼叫；網頁重新整理以前，之後只要執行呼叫：
//   await checklistWriter("where")              目前分頁的 gid，以及名稱框的內容
//   await checklistWriter("focus")              把輸入位置移到名稱框，接著用鍵盤打範圍
//   await checklistWriter("typed", "F12:F30")   打完範圍、按 Enter 之前核對
//   await checklistWriter("paste", …)           按 Enter 之後貼上；整行照抄 sheet_batch.py show 印的，不要自己寫
//
// 為什麼要分成幾步：試算表只接受鍵盤打進名稱框的範圍。用滑鼠點名稱框再打字，字曾經打進儲存格，所以由腳本移動輸入位置，
// 打完先核對，再按 Enter。
//
// paste 核對這些，有一項不對就丟錯誤，什麼都不貼：
//   - 呼叫的最後一個值，是這支腳本、範圍、內容、原本的內容、試算表編號、gid 合起來的雜湊；不同就是抄錯、漏抄，或貼進頁面的腳本不完整。
//   - 開著的是那一本試算表的那一個分頁（公版與表單的分頁 gid 可能相同），選取的是那個範圍，輸入位置在儲存格。
//   - 選取的格子現在的內容，每一格都是 was 寫的；was 是 null 就是全部空白。都沒有公式。
//     做完這一批以後，測試人員可能剛好填了或改了其中一格。
//     內容用「複製」事件讀：試算表會把選取的內容放進事件裡，不會動到這台電腦的剪貼簿。
//     算出空白的公式，文字裡看不出來；試算表自己用的那一份（compact-table）才有，寫成開頭是 = 的字串。沒有那一份就不貼。
//     很長的數字（例如注單號）讀取時已經換成記號（見 sheet_reader.js），was 裡是記號：格子現在的內容與 was 都先用同樣的換法換過再比。
//     數字不同，記號就不同，照樣擋下；錯誤裡印的也是記號。要貼的內容（values）不換，照原本的數字貼。
// 一格有好幾行時，整格用雙引號包起來（裡面的雙引號寫兩次），試算表才會放在同一格；複製出來的也是這樣，只有一行的不包。
// 內容全部是空白的一塊是清空：送出 Delete 鍵，再讀一次看是不是真的空白。按鍵要送給複製之前的那個輸入位置，複製以後它會移走。
// 貼上只表示試算表收下了；寫得對不對，要重新讀取整個分頁，用 sheet_batch.py check 核對。
//
// 雜湊先算好，之後到貼上（或清空）都沒有 await：核對過的分頁與範圍，不會在貼上之前變掉。
// 標記行之間只放這個函式：雜湊由它的全部文字算出，AI 也要整段貼上，所以說明寫在這裡、不寫在裡面。

// BEGIN writer
async function checklistWriter(op, range, values, was, book, gid, sha256) {
  globalThis.checklistWriter = checklistWriter;
  const script = checklistWriter.toString().replace(/\r\n?/g, "\n");
  const digest = await crypto.subtle.digest("SHA-256", new TextEncoder().encode(JSON.stringify([script, range, values, was, book, gid])));
  const found = Array.from(new Uint8Array(digest), (byte) => byte.toString(16).padStart(2, "0")).join("");

  const box = document.querySelector("#t-name-box");
  if (!box) throw new Error("這一頁沒有名稱框，不是試算表的編輯頁面");
  const openGid = new URLSearchParams(location.hash.slice(1)).get("gid");

  if (op === "where") return { gid: openGid, nameBox: box.value };
  if (op === "focus") {
    box.focus();
    box.select();
    if (document.activeElement !== box) throw new Error("輸入位置沒有移到名稱框，不要打字");
    return { focused: true };
  }
  if (op === "typed") {
    if (document.activeElement !== box || box.value !== range) {
      throw new Error(`「${range}」沒有打進名稱框（名稱框現在是「${box.value}」）；按 Esc 取消，不要按 Enter，再從 focus 重來`);
    }
    return { typed: range };
  }
  if (op !== "paste") throw new Error(`沒有 ${op} 這個動作`);

  const refuse = (why) => { throw new Error(`什麼都沒有貼：${why}`); };
  if (found !== sha256) refuse("呼叫或腳本跟批次檔的不同，有地方抄錯或漏抄；重新照抄整支腳本與 show 印的那一行");
  if ((location.pathname.match(/\/d\/([\w-]+)/) || [])[1] !== book) refuse("開著的試算表不是要寫的那一本");
  if (openGid !== gid) refuse(`開著的分頁是 gid=${openGid}，要寫的是 gid=${gid}`);
  if (box.value !== range) refuse(`選取的是「${box.value}」，要寫的是「${range}」`);
  const cell = document.activeElement;
  if (cell.id !== "waffle-rich-text-editor") refuse("輸入位置不在儲存格：還沒有按 Enter，或開著對話框");
  const send = (type, clipboardData) => !cell.dispatchEvent(new ClipboardEvent(type, { clipboardData, bubbles: true, cancelable: true }));
  const norm = (text) => text.replace(/[\u00ad\u061c\u115f\u1160\u180e\u200b-\u200f\u202a-\u202e\u2060-\u206f\u3164\ufeff\uffa0]/g, "").split(/\s+/).filter(Boolean).join(" ");
  const marked = (text) => text.replace(/[0-9](?:[ -]?[0-9]){12,}/g, (found) => {
    let hash = 0x811c9dc5;
    for (const char of found) hash = Math.imul(hash ^ char.charCodeAt(0), 0x01000193) >>> 0;
    return `〔數字${found.replace(/[ -]/g, "").length}位#${hash.toString(16).padStart(8, "0")}〕`;
  });
  const shown = () => {
    const now = new DataTransfer(), table = "application/x-vnd.google-spreadsheet-compact-table+json", rows = [[]];
    if (!send("copy", now) || !["text/plain", table].every((type) => now.types.includes(type))) refuse("讀不到選取的格子現在的內容");
    const content = (() => { try { return JSON.parse(now.getData(table)); } catch { return null; } })();
    if (content === null || typeof content !== "object") refuse("讀不到選取的格子現在的內容");
    delete content[10]; // 下拉選單的規則，裡面也有 "="，不是格子的公式
    if (JSON.stringify(content).includes('"=')) refuse("選取的格子有公式");
    const eachCell = /(?:"((?:[^"]|"")*[\t\n](?:[^"]|"")*)"(?=[\t\n]|$)|([^\t\n]*))(\t|\n|$)/gy;
    for (const [, lines, line, end] of now.getData("text/plain").replace(/\r\n?/g, "\n").matchAll(eachCell)) {
      rows.at(-1).push(norm(marked(lines === undefined ? line : lines.replaceAll('""', '"'))));
      if (!end) break;
      if (end === "\n") rows.push([]);
    }
    return rows;
  };
  const at = (rows, r, c) => marked(rows?.[r]?.[c] ?? "");
  const before = shown();
  const clearing = values.flat().every((value) => value === "");
  // 合併的儲存格：讀取時每一格都是同樣的字，複製時只有第一格有。清空時，左邊或上面連著同樣的字、第一格還是那些字的空白格，當成合併的
  const merged = (r, c, dr, dc) => {
    for (let n = 1; at(was, r - n * dr, c - n * dc) === at(was, r, c) && r - n * dr >= 0 && c - n * dc >= 0; n++) {
      if (at(before, r - n * dr, c - n * dc) !== "") return at(before, r - n * dr, c - n * dc) === at(was, r, c);
    }
    return false;
  };
  for (const rows of [before, was ?? []]) rows.forEach((row, r) => row.forEach((_, c) => {
    const [now, old] = [at(before, r, c), at(was, r, c)];
    if (now !== old && !(clearing && now === "" && (merged(r, c, 0, 1) || merged(r, c, 1, 0)))) {
      refuse(`選取範圍的第 ${r + 1} 列第 ${c + 1} 欄，現在是${now ? `「${now}」` : "空白"}，應該是${old ? `「${old}」` : "空白"}`);
    }
  }));
  const cells = values.flat().length;
  if (clearing) {
    for (const type of ["keydown", "keyup"]) cell.dispatchEvent(new KeyboardEvent(type, { key: "Delete", code: "Delete", keyCode: 46, which: 46, bubbles: true, cancelable: true }));
    for (let tries = 0; shown().flat().some(Boolean); tries++) {
      if (tries === 10) throw new Error("沒有清空；可能沒有編輯權限。看畫面選取的範圍對不對，再用鍵盤按一次 Delete");
      await new Promise((resolve) => setTimeout(resolve, 200));
    }
    return { cleared: range, cells };
  }
  const oneCell = (value) => (value.includes("\n") ? `"${value.replaceAll('"', '""')}"` : value);
  const text = new DataTransfer();
  text.setData("text/plain", values.map((row) => row.map(oneCell).join("\t")).join("\n"));
  if (!send("paste", text)) refuse("試算表沒有接收貼上的內容；可能沒有編輯權限");
  return { pasted: range, cells };
}
// END writer
