// sheet_reader.js — 在測試人員已登入 Google 的瀏覽器裡讀試算表。只讀，不改試算表的任何內容。
//
// 用法：在那本試算表的一般編輯頁面，先執行兩個標記行之間的全部文字，後面接一個呼叫；網頁重新整理以前，之後只要執行呼叫：
//   await checklistReader("sheet", "<試算表編號>", "<gid>")   讀一個分頁
//   await checklistReader("index", "<試算表編號>")            讀試算表名稱，以及每個分頁的名稱與 gid
//   await checklistReader("parts", 0, 6)                      取出剛才讀到的內容，第 0 段到第 5 段
//   await checklistReader("check")                            只算這支腳本的核對碼
// 取出的內容交給 sheet_capture.py 核對、存檔。
//
// 內容要分段取出，因為瀏覽器工具會截掉約 1,000 字以後的文字。每一段、全部內容、這支腳本各有核對碼，
// 抄錯、漏抄、貼上的腳本跟 repo 裡的不同，sheet_capture.py 都會擋下。
// 核對碼是 SHA-256 的前 12 個字：瀏覽器工具會把整串 64 個字遮掉，AI 看不到。它只用來發現抄錯，12 個字就夠。
//
// 讀取規則：
//   - 一列是有 <th id="…R<n>"> 的 <tr>，列號是 n+1。隱藏的列不在網頁上，由中間缺少的列號得知。
//   - 隱藏的欄也不在網頁上，後面每一欄的位置都會少一。欄號由 <th id="…C<n>"> 得知，中間有缺就不算讀完整，hiddenColumns 列出是哪幾欄；
//     最右邊隱藏的看不出來。每一列的格數也要跟欄數相同，不同就是位置對不上。
//   - 合併的儲存格，範圍內每一格都填同樣的文字。class 有 freezebar 的格子是凍結窗格的分隔線，不是內容。
//   - complete 是 false：網頁不是試算表的內容（例如沒有登入、沒有權限）、伺服器回報錯誤、只收到一部分、有隱藏的欄，
//     或是分頁清單裡有任何一個分頁讀不出名稱或 gid。漏掉一個分頁時，後面的程式會以為表單沒有它。
//   - 不能用 DOMParser（試算表頁面的 Trusted Types 規定會擋下），所以用文字比對拆解網頁。
//   - pack 是 sheet 與 index 取得網頁之後的步驟，不連網路，測試用它。
//
// 沒有選的下拉選單，格子裡是一個看不見的字元（U+200B），讀的時候去掉：它不是內容，AI 抄的時候也容易漏掉。
// 很長的數字（至少 13 個數字，數字之間最多夾一個空白或一個 -，例如注單號）整段換成記號 〔數字N位#HHHHHHHH〕：
//   瀏覽器工具會把這種數字當成卡號遮住，那一段的核對碼就對不上。N 是有幾個數字，HHHHHHHH 是那一段原文的 32 位元 FNV-1a 雜湊：
//   看不到原本的數字，只看得出有沒有變。每一格的文字、分頁清單的名稱與標題，在算核對碼、分段以前就換好。
//   marked 這個函式在 common.py（mark_numbers）、sheet_writer.js、retest_writer.js 各有同樣的一份，結果要逐字相同。
// 標記行之間只放這個函式：核對碼由它的全部文字算出，AI 每次也要整段貼上，所以說明寫在這裡、不寫在裡面。

// BEGIN reader
async function checklistReader(op, a, b) {
  globalThis.checklistReader = checklistReader;
  const checkOf = async (text) => {
    const digest = await crypto.subtle.digest("SHA-256", new TextEncoder().encode(text));
    return Array.from(new Uint8Array(digest, 0, 6), (byte) => byte.toString(16).padStart(2, "0")).join("");
  };
  const readerCheck = () => checkOf(checklistReader.toString().replace(/\r\n?/g, "\n"));

  const ENTITIES = { nbsp: " ", lt: "<", gt: ">", quot: '"', amp: "&" };
  const decodeHtml = (text) => text.replace(/&(?:#(\d+)|#[xX]([0-9a-fA-F]+)|(nbsp|lt|gt|quot|amp));/g,
    (_, decimal, hex, name) => (name ? ENTITIES[name] : String.fromCodePoint(decimal ? Number(decimal) : parseInt(hex, 16))));
  const ESCAPES = { n: "\n", t: "\t" };
  const decodeJs = (text) => text.replace(/\\(?:x([0-9a-fA-F]{2})|u([0-9a-fA-F]{4})|(["'\\/nt]))/g,
    (_, x, u, char) => (char ? ESCAPES[char] || char : String.fromCharCode(parseInt(x || u, 16))));

  const marked = (text) => text.replace(/[0-9](?:[ -]?[0-9]){12,}/g, (found) => {
    let hash = 0x811c9dc5;
    for (const char of found) hash = Math.imul(hash ^ char.charCodeAt(0), 0x01000193) >>> 0;
    return `〔數字${found.replace(/[ -]/g, "").length}位#${hash.toString(16).padStart(8, "0")}〕`;
  });

  const lettersOf = (n) => (n < 0 ? "" : lettersOf(Math.floor(n / 26) - 1) + String.fromCharCode(65 + (n % 26)));

  const readSheet = (html) => {
    const rows = [], nums = [], merged = [];
    const cols = Array.from(html.matchAll(/<th\b[^>]*\sid="[^"]*C(\d+)"/g), ([, n]) => Number(n));
    const hidden = Array.from({ length: Math.max(0, ...cols) }, (_, n) => n).filter((n) => !cols.includes(n)).map((n) => lettersOf(n));
    for (const [, tr] of html.matchAll(/<tr\b[^>]*>([\s\S]*?)<\/tr>/g)) {
      const head = tr.match(/<th\b[^>]*\sid="[^"]*R(\d+)"/);
      if (!head) continue;
      const row = [];
      const fillFromAbove = () => {
        for (let cell; (cell = merged[row.length]) && cell.left; cell.left--) row.push(cell.text);
      };
      for (const [, attrs, inner] of tr.matchAll(/<td\b([^>]*)>([\s\S]*?)<\/td>/g)) {
        if (attrs.includes("freezebar")) continue;
        fillFromAbove();
        const span = (name) => Number((attrs.match(new RegExp(`\\s${name}="(\\d+)"`)) || [0, 1])[1]);
        const text = marked(decodeHtml(inner.replace(/<br\b[^>]*>/gi, "\n").replace(/<[^>]*>/g, "")).replace(/\u200B/g, ""));
        for (let n = span("colspan"); n > 0; n--) {
          merged[row.length] = { text, left: span("rowspan") - 1 };
          row.push(text);
        }
      }
      fillFromAbove();
      rows.push(row);
      nums.push(Number(head[1]) + 1);
    }
    const aligned = rows.every((row) => row.length === cols.length);
    return { complete: html.includes("</table>") && aligned && hidden.length === 0, rows, nums, hidden };
  };

  const readIndex = (html) => {
    const head = html.match(/<title\b[^>]*>([\s\S]*?)<\/title>/);
    const title = head ? marked(decodeHtml(head[1]).replace(/^([\s\S]*) - Google .*$/, "$1")) : "";
    const items = html.matchAll(/items\.push\(\{name: "((?:[^"\\]|\\.)*)"(?:(?!items\.push\()[\s\S])*?gid: "(\d+)"/g);
    const tabs = Array.from(items, ([, name, gid]) => ({ name: marked(decodeJs(name)), gid }));
    const listed = html.split("items.push(").length - 1;
    return { complete: title !== "" && listed > 0 && tabs.length === listed && html.includes("</html>"), title, tabs };
  };

  const split = (text) => {
    const pieces = [];
    for (let start = 0, end; start < text.length; start = end) {
      end = start + 800;
      if (/[\uD800-\uDBFF]/.test(text.charAt(end - 1))) end--;
      pieces.push(text.slice(start, end));
    }
    return pieces;
  };

  const pack = async ({ kind, book_id, gid, ok = true }, html) => {
    const { hidden, ...found } = kind === "sheet" ? { gid, ...readSheet(html) } : readIndex(html);
    found.complete = found.complete && ok;
    const payload = JSON.stringify({ kind, book_id, ...found });
    globalThis.checklistPayload = payload;
    return { complete: found.complete, hiddenColumns: hidden, count: split(payload).length, check: await checkOf(payload), readerCheck: await readerCheck() };
  };

  if (op === "check") return { readerCheck: await readerCheck() };
  if (op === "pack") return pack(a, b);
  if (op === "sheet" || op === "index") {
    globalThis.checklistPayload = undefined;
    const page = `/spreadsheets/d/${a}/htmlview`;
    const response = await fetch(op === "sheet" ? `${page}/sheet?headers=true&gid=${b}` : page);
    const read = { kind: op, book_id: a, gid: b, ok: response.ok };
    return { status: response.status, ...await pack(read, await response.text()) };
  }
  if (op === "parts" && globalThis.checklistPayload) {
    const pieces = split(globalThis.checklistPayload).map((text, i) => ({ i, text })).slice(a, b);
    return Promise.all(pieces.map(async ({ i, text }) => ({ i, check: await checkOf(text), text })));
  }
  throw new Error(`不能執行 ${op}：沒有這個動作，或這個頁面上還沒有讀過內容（重新整理後要再讀一次）`);
}
// END reader

if (typeof module !== "undefined") module.exports = { checklistReader };
