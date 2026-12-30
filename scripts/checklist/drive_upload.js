// drive_upload.js — 在測試人員已登入 Google 的瀏覽器裡，把登記 Bug 用的截圖放進設定檔指定的雲端硬碟資料夾。
// 只新增檔案；不改名、不刪除、不改共用權限（權限由測試人員先在資料夾設好）。
//
// 用法：先開那個資料夾的頁面，執行兩個標記行之間的全部文字，後面接一個呼叫；網頁重新整理以前，之後只要執行呼叫：
//   checklistUpload("prepare", "<資料夾編號>")     在頁面放一個自己的檔案欄位，名稱是「清單測試上傳」
//     → 用瀏覽器工具的 file_upload 把截圖放進這個欄位（不要點它，點了會跳出電腦的選檔視窗）
//   checklistUpload("intercept", "<資料夾編號>")   暫時攔下雲端硬碟自己的檔案欄位，回傳準備好的檔名
//     → 按「新增」→「檔案上傳」（不會跳出選檔視窗）
//   checklistUpload("send", "<資料夾編號>")        把截圖交給雲端硬碟上傳，並恢復被攔下的功能
//   checklistUpload("list", ["甲站_1.png", …])     上傳完成後，核對每個檔名都剛好有一個檔案
//   checklistUpload("restore")                     中途放棄時用：恢復被攔下的功能，拿掉自己的欄位
//
// 規則：
//   - 每一步都核對目前頁面就是那個資料夾，不是就丟錯誤，什麼都不做。
//   - send 沒有攔到雲端硬碟的欄位時丟錯誤，不會當成已經上傳。
//   - list 只看得到畫面上已經載入的列。檔名列在 missing 時，先把清單往下捲再執行一次；仍然沒有才是沒有上傳成功。
//     同一個檔名有兩個檔案的列在 repeated，插入連結前要先請測試人員處理。
//   - 儲存格裡的圖片連結用試算表的檔案標籤：在格子輸入 @ 與檔名，再點選單裡那個檔案。
//   - 重新整理頁面也會恢復被攔下的功能。
//
// 標記行之間只放這個函式：AI 每次要整段貼上，所以說明寫在這裡、不寫在裡面。

// BEGIN uploader
function checklistUpload(op, a) {
  globalThis.checklistUpload = checklistUpload;
  const LABEL = "清單測試上傳";
  const own = () => document.getElementById("checklist-upload");
  const inFolder = (id) => {
    const here = (location.pathname.match(/\/folders\/([\w-]+)/) || [])[1] || "";
    if (!id || here !== id) throw new Error(`目前的頁面不是指定的資料夾（現在是 ${here || location.pathname}），什麼都沒有做`);
  };
  const restore = () => {
    const kept = globalThis.checklistKept;
    if (kept) {
      Object.assign(HTMLInputElement.prototype, { click: kept.click, showPicker: kept.showPicker });
      EventTarget.prototype.dispatchEvent = kept.dispatchEvent;
      delete globalThis.checklistKept;
    }
    if (own()) own().remove();
  };

  if (op === "restore") {
    restore();
    return { restored: true };
  }
  if (op === "list") {
    const result = { found: [], missing: [], repeated: [] };
    for (const name of a) {
      const same = Array.from(document.querySelectorAll("[data-id]")).filter((e) => (e.innerText || "").trim() === name);
      const count = new Set(same.map((e) => e.getAttribute("data-id"))).size;
      result[["missing", "found"][count] || "repeated"].push(name);
    }
    return result;
  }
  inFolder(a);
  if (op === "prepare") {
    restore();
    const input = Object.assign(document.createElement("input"), { type: "file", multiple: true, id: "checklist-upload" });
    input.setAttribute("aria-label", LABEL);
    input.style.cssText = "position:fixed;left:4px;top:4px;width:120px;height:24px;opacity:0.01;z-index:2147483647";
    document.body.appendChild(input);
    return { input: LABEL };
  }
  const files = own() ? Array.from(own().files) : [];
  if (!files.length) throw new Error("還沒有放進任何截圖：先執行 prepare，再用 file_upload 放進檔案");
  const names = files.map((file) => file.name);
  if (op === "intercept") {
    if (globalThis.checklistKept) return { ready: names };
    const { click, showPicker } = HTMLInputElement.prototype, { dispatchEvent } = EventTarget.prototype;
    const kept = globalThis.checklistKept = { click, showPicker, dispatchEvent, input: null };
    const catches = (e) => e instanceof HTMLInputElement && e.type === "file" && e !== own() && Boolean(kept.input = e);
    HTMLInputElement.prototype.click = function () { if (!catches(this)) return click.call(this); };
    HTMLInputElement.prototype.showPicker = function () { if (!catches(this)) return showPicker.call(this); };
    EventTarget.prototype.dispatchEvent = function (event) {
      return event.type === "click" && catches(this) ? true : dispatchEvent.call(this, event);
    };
    return { ready: names };
  }
  if (op === "send") {
    const target = (globalThis.checklistKept || {}).input;
    if (!target) throw new Error("沒有攔到雲端硬碟的檔案上傳，截圖還沒有上傳：先執行 intercept，再按「新增」→「檔案上傳」");
    target.files = own().files;
    restore();
    for (const type of ["input", "change"]) target.dispatchEvent(new Event(type, { bubbles: true }));
    return { sent: names };
  }
  throw new Error(`沒有 ${op} 這個動作`);
}
// END uploader

if (typeof module !== "undefined") module.exports = { checklistUpload };
