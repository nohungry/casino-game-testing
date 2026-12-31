// browser_kit.js — 一次做完用的瀏覽器程式：這款遊戲要下的投注額一次下完，後台的報表一次看完。
//
// 怎麼用寫在 .claude/skills/test-checklist/ 的 bet.md「一次下完全部投注額」與 backoffice.md「報表一次看完」。每個瀏覽器載入一次：
// browser_run_code_unsafe 的 filename 填這個檔案的絕對路徑。之後在 code 裡用 page.context().kit 的：
//   scan(page, 網址的字, 要找的字)   列出遊戲畫面上的字與按鈕，和它們在頁面的位置
//   check(page, GAME, 資料夾)        讀一次投注額與餘額，並在要按的地方畫圈、拍一張 look.jpg
//   stakes(page)                     把可選的投注額一格一格走一遍，拼成一張圖
//   bets(page, { first, stakes, film })  一注一注下完：每一注先核對、只按一次、看到結算才換下一注；有不對就停。film 是第一注連拍，看動畫用
//   keep(page, ['g1-b2'])            這幾注有問題，才把按以前與結算後的畫面存成檔案
//   mark(page, 檔名, [[左, 上, 寬, 高]], { from })  登記 Bug 用的圖：加好紅框、存成 png、把框拿掉。from 是已經拍好的圖
//   set(page, 投注額)                把投注額換回某一種
//   steps(page, [步驟……], { url, dir })  這款遊戲的其他步驟一次做完：載入時連拍、開始、選單、紀錄、購買免費遊戲
//   pages(page, { site, dir, pages })  後台一頁一頁打開、填條件、按查詢、等結果回來、把數字讀出來
//   more(page)                       上一件事還沒做完時，接著等、接著拿
//
// 它只操作、記下看到的。不判斷通不通過，不算金額：那是 AI 看畫面做的。
async (page) => {
  const context = page.context();
  const kit = context.kit = context.kit || {};
  const PLACES = ["spin", "plus", "minus"], NUMBERS = ["stake", "balance"], WORDS = [...NUMBERS, "win", "record"];
  const num = (text) => (/\d/.test(text || "") ? Number(text.replace(/[^\d.-]/g, "")) : NaN);

  // ---- 讀遊戲畫面 ----

  // 在遊戲的框架裡執行。走一遍場景，只收看得到的；不按任何東西
  const inGame = ({ paths, all, ends }) => {
    const cc = window.cc, scene = cc && cc.director && cc.director.getScene && cc.director.getScene();
    if (!scene) return null;
    const parts = (node) => node._components || node.components || [];
    const faded = (node) => {
      const fade = typeof node.opacity === "number" ? node : parts(node).find((part) => typeof part.opacity === "number");
      return Boolean(fade) && fade.opacity < 5;
    };
    const said = (node) => {
      const part = parts(node).find((one) => one.enabled !== false && typeof one.string === "string");
      return part ? part.string.replace(/<[^>]*>/g, "").replace(/\s+/g, " ").trim() : null;
    };
    const key = (node) => parts(node).find((part) => typeof part.interactable === "boolean");
    const on = (node) => !key(node) || key(node).interactable;
    const canvas = cc.game.canvas || document.querySelector("canvas");
    const at = canvas.getBoundingClientRect(), size = cc.view.getVisibleSize(), port = cc.view.getViewportRect();
    const kx = at.width / canvas.width, ky = at.height / canvas.height;
    // 遊戲座標的左下角與右上角。只知道中心點的引擎，大小用常見的
    const corners = (node) => {
      const spread = (w, h, x, y) => [[-w * x, -h * y], [w * (1 - x), h * (1 - y)]];
      if (node.convertToWorldSpaceAR) {
        const { cameras = [], main } = cc.Camera || {};
        const camera = cameras.find((one) => one.enabled !== false && one.cullingMask & (1 << (node.groupIndex || 0))) || main;
        return spread(node.width, node.height, node.anchorX, node.anchorY).map(([x, y]) => node.convertToWorldSpaceAR(cc.v2(x, y))).map((point) => (camera ? camera.getWorldToScreenPoint(point) : point));
      }
      const centre = node.worldPosition, by = node.worldScale || { x: 1, y: 1 };
      const shape = parts(node).find((part) => part.contentSize && part.anchorPoint);
      if (!centre) return null;
      return (shape ? spread(shape.contentSize.width * by.x, shape.contentSize.height * by.y, shape.anchorPoint.x, shape.anchorPoint.y) : said(node) === null ? spread(40, 40, 0.5, 0.5) : spread(320, 56, 0.5, 0.5))
        .map(([x, y]) => ({ x: centre.x + x, y: centre.y + y }));
    };
    const box = (node) => {
      const two = corners(node);
      if (!two) return null;
      const [a, b] = two.map(({ x, y }) => [at.left + (port.x + (x / size.width) * port.width) * kx, at.bottom - (port.y + (y / size.height) * port.height) * ky]);
      return [Math.min(a[0], b[0]), Math.min(a[1], b[1]), Math.abs(b[0] - a[0]), Math.abs(b[1] - a[1])];
    };
    const nodes = new Map();
    const walk = (node, path) => {
      const times = {};
      for (const child of node.children) {
        const n = times[child.name] = (times[child.name] === undefined ? -1 : times[child.name]) + 1;
        if (child.active === false || faded(child) || child.name === "RICHTEXT_CHILD") continue;
        const here = (path ? path + "/" : "") + child.name + (n ? "#" + n : "");
        nodes.set(here, child);
        walk(child, here);
      }
    };
    walk(scene, "");
    const keys = [...nodes].filter(([, node]) => key(node) || /btn|button/i.test(node.name));
    // 路徑的結尾是這一段的
    const ending = (want) => [...nodes].filter(([path]) => path === want || path.endsWith("/" + want));
    const about = (node) => ({ text: said(node), box: box(node), on: on(node) }), seen = {}, many = {};
    for (const [name, path] of Object.entries(paths || {})) {
      // 開頭寫 */ 的只給結尾：剛好一個才算找到
      const found = path.startsWith("*/") ? ending(path.slice(2)) : nodes.has(path) ? [[path, nodes.get(path)]] : [];
      seen[name] = found.length === 1 ? about(found[0][1]) : null;
      if (found.length > 1) many[name] = found.length;
    }
    return { seen, many, ...(ends && { found: Object.fromEntries(ends.map((want) => [want, ending(want).map(([path, node]) => ({ path, ...about(node) }))])) }), keys: keys.map(([path]) => path), off: keys.filter(([, node]) => !on(node)).map(([path]) => path),
      ...(all && { texts: [...nodes].filter(([, node]) => said(node)).map(([path, node]) => [path, said(node), box(node)]), buttons: keys.map(([path, node]) => [path, on(node), box(node)]) }) };
  };

  // 在這款遊戲的框架裡讀一次，並說出框架在頁面的哪裡
  const ask = async (page, url, how, what) => {
    const frames = page.frames().filter((frame) => url && frame.url().includes(url));
    if (!frames.length) throw new Error("現在的分頁不是這款遊戲");
    for (const frame of frames) {
      const got = await frame.evaluate(how, what);
      if (!got) continue;
      const place = frame === page.mainFrame() ? { x: 0, y: 0 } : await (await frame.frameElement()).boundingBox();
      return { got, moved: (box) => [box[0] + place.x, box[1] + place.y, box[2], box[3]] };
    }
    throw new Error("這款遊戲讀不到畫面上的字。照 bet.md「一注的步驟」一注一注做");
  };
  const middle = (box) => [Math.round(box[0] + box[2] / 2), Math.round(box[1] + box[3] / 2)];

  kit.scan = async (page, url, find = "") => {
    const { got, moved } = await ask(page, url, inGame, { all: true });
    const wanted = (rows) => rows.filter(([path, what]) => path.includes(find) || String(what).includes(find)).map(([path, what, box]) => [path, what, ...(box ? middle(moved(box)) : [null, null])]);
    return { texts: wanted(got.texts), buttons: wanted(got.buttons) };
  };

  // ---- 確認要按的位置 ----

  // 單號旁邊的按鈕（例如「複製」），與自己就是按鈕的單號那一塊，常常第一注以後才出現，跟這一局結束了沒無關，不看。
  // 單號跟別的數字、要按的按鈕放在同一層時，分不出哪些是單號旁邊的，就全部都看
  const besideRecord = (game) => {
    const home = String(game.record || "").replace(/[^/]*$/, "");
    return home && ![...NUMBERS, "win", ...PLACES].some((name) => String(game[name]).startsWith(home)) ? [home.replace(/^\*/, "")] : [];
  };

  // 讀一次這款遊戲：投注額、餘額、贏分、單號，與現在有哪些按鈕、哪些不能按
  const read = async (page, game = kit.game) => {
    const paths = Object.fromEntries([...WORDS, ...PLACES].filter((name) => typeof game[name] === "string").map((name) => [name, game[name]]));
    const { got, moved } = await ask(page, game.url, game.read || inGame, { paths });
    const kept = (list) => (list || []).filter((path) => !(game.ignore || []).some((part) => path.includes(part)) && !besideRecord(game).some((part) => (path + "/").includes(part)));
    const now = { keys: kept(got.keys), off: kept(got.off), ready: true, boxes: {}, points: {}, lost: [], missing: [] };
    for (const name of [...WORDS, ...PLACES]) {
      if (Array.isArray(game[name])) { now.points[name] = game[name]; continue; }
      const own = game.read && got[name] !== undefined && got[name] !== null ? { text: String(got[name]), box: null } : null;
      const one = (got.seen && got.seen[name]) || own, place = PLACES.includes(name);
      if (!place) now[name] = one ? one.text : null;
      if (!one || (place && !one.box) || (NUMBERS.includes(name) && Number.isNaN(num(one.text)))) {
        const many = got.many && got.many[name] ? `，有 ${got.many[name]} 個` : "";
        if (place || NUMBERS.includes(name)) now.lost.push(`${name}（${game[name] || "沒有寫"}${many}）`);
        else if (game[name]) now.missing.push(`${name}（${game[name]}）`);
        continue;
      }
      if (name === "spin") now.ready = one.on;
      if (place) now.points[name] = middle(moved(one.box));
      else if (one.box) now.boxes[name] = moved(one.box).map(Math.round);
    }
    return now;
  };

  // 按過的下注：檔名連同這一次的資料夾一起記。同一個瀏覽器接著測別間時，檔名可以從頭編
  const pressed = context.checklistPressed = context.checklistPressed || new Set(), inRun = (name, dir = kit.dir) => `${dir}/${name}`;
  const picture = (page, name) => page.screenshot({ path: name && `${kit.dir}/${name}.jpg`, type: "jpeg", quality: 60, scale: "css" });
  // 每一注按以前與結算後的畫面先放在記憶體，只留最近 60 注：有問題的才用 keep 存成檔案。拍不到不影響下注
  const HELD = 60, held = kit.shots = kit.shots || new Map();
  const hold = async (page, name, nth) => {
    const shot = await picture(page).catch(() => null), key = inRun(name);
    held.set(key, Object.assign(held.get(key) || [], { [nth]: shot }));
    if (held.size > HELD) held.delete(held.keys().next().value);
  };
  const windowOf = (page) => page.evaluate(() => [innerWidth, innerHeight]);
  // 紅色的框，畫在整個頁面的最上面。每一個是 [左, 上, 寬, 高]，第五個是圓角
  const frame = (tab, marks, line = 3) => tab.evaluate(({ marks, line }) => {
    for (const [x, y, wide, high, round = "0"] of marks) {
      const mark = document.createElement("div");
      mark.className = "checklist-kit-mark";
      mark.style.cssText = `position:fixed;left:${x}px;top:${y}px;width:${wide}px;height:${high}px;box-sizing:border-box;border:${line}px solid #FF0000;border-radius:${round};pointer-events:none;z-index:2147483647`;
      document.documentElement.appendChild(mark);
    }
  }, { marks, line });
  const unframe = (tab) => tab.evaluate(() => { document.querySelectorAll(".checklist-kit-mark").forEach((mark) => mark.remove()); });
  const touch = () => Boolean(kit.game && kit.game.touch);
  const free = () => { if (kit.job && !kit.job.finished) throw new Error(`上一件事（${kit.job.doing}）還沒做完，先用 more 拿完`); };

  kit.check = async (page, game, dir) => {
    free();
    const now = await read(page, game);
    if (now.lost.length) throw new Error("畫面上找不到，或沒有數字：" + now.lost.join("、"));
    if (!game.area && NUMBERS.some((name) => !now.boxes[name])) throw new Error("不知道數字在畫面的哪裡，GAME 要加 area: [x, y, 寬, 高]");
    const rounds = Object.values(now.points).map(([x, y]) => [x - 14, y - 14, 28, 28, "50%"]);
    const frames = game.area ? [game.area] : ["stake", "balance", "win"].map((name) => now.boxes[name]).filter(Boolean);
    await page.bringToFront();
    kit.dir = dir;
    try {
      await frame(page, [...rounds, ...frames]);
      await picture(page, "look");
    } finally {
      await unframe(page);
    }
    Object.assign(kit, { game, window: await windowOf(page), list: null, main: { keys: now.keys, off: now.off } });
    return { read: Object.fromEntries(WORDS.filter((name) => now[name] !== null).map((name) => [name, now[name]])), points: now.points, missing: now.missing, look: ["evidence/look.jpg"] };
  };

  // ---- 在背景做的工作 ----

  // 先等一段時間，做完了就回傳；還沒做完，用 more 接著等、接著拿。每一筆只回報一次
  const start = (page, doing, wait, work) => {
    const job = kit.job = { doing, finished: false, problem: null, note: "", done: [], skipped: [], left: [], look: [], sent: 0 };
    work(job).catch((error) => { job.problem = error.message; }).then(() => { job.finished = true; });
    return kit.more(page, { wait });
  };

  kit.more = async (page, { wait = 100, again = false } = {}) => {
    const job = kit.job;
    if (!job) throw new Error("沒有在做的事");
    const until = Date.now() + wait * 1000;
    // 做到一半離開遊戲，那個分頁會關掉：換一個還開著的來等
    const closed = () => Boolean(page.isClosed && page.isClosed());
    while (!job.finished && Date.now() < until) await (closed() ? context.pages()[0] : page).waitForTimeout(250).catch((error) => { if (!closed()) throw error; });
    const { sent, ...shown } = job;
    job.sent = job.done.length;
    return { ...shown, done: job.done.slice(again ? 0 : sent) };
  };

  // 拼圖 look-1.jpg、look-2.jpg……：把每一格（或每一步）畫面上要看的地方剪下來排在一起，AI 看一兩張就看完
  const sheet = async (page, rows, most, title = "look", called = (n) => `${title}-${n + 1}.jpg`) => {
    if (!rows.length) return [];
    const files = [], tab = await context.newPage();
    try {
      for (let from = 0; from < rows.length; from += most) {
        await tab.setContent('<body style="margin:8px;display:flex;flex-wrap:wrap;align-content:flex-start;gap:4px 28px;background:#fff;font:bold 16px sans-serif"></body>');
        for (const row of rows.slice(from, from + most)) {
          await tab.evaluate(async ({ text, cuts, zoom }) => {
            const line = document.body.appendChild(document.createElement("div"));
            line.style.cssText = "display:flex;flex:none;gap:8px;align-items:center;white-space:nowrap";
            line.append(text);
            for (const { jpeg, boxes } of cuts) {
              const image = new Image();
              image.src = "data:image/jpeg;base64," + jpeg;
              await image.decode();
              for (const [x, y, wide, high] of boxes || [[0, 0, image.naturalWidth, image.naturalHeight]]) {
                const cut = line.appendChild(document.createElement("canvas"));
                Object.assign(cut, { width: wide * zoom, height: high * zoom });
                cut.getContext("2d").drawImage(image, x, y, wide, high, 0, 0, wide * zoom, high * zoom);
              }
            }
          }, { zoom: touch() ? 2 : 1, ...row });
        }
        const name = called(from / most);
        // 只截到最後一列：手機畫面的分頁很長，下面全是空白
        const clip = await tab.evaluate(() => {
          const ends = [...document.body.children].map((line) => line.getBoundingClientRect()), last = (side) => Math.ceil(Math.max(...ends.map((box) => box[side]))) + 8;
          return { x: 0, y: 0, width: last("right"), height: last("bottom") };
        });
        await tab.screenshot({ path: `${kit.dir}/${name}`, ...(name.endsWith(".png") ? { type: "png" } : { type: "jpeg", quality: 85 }), scale: "css", fullPage: true, clip });
        files.push(`evidence/${name}`);
      }
    } finally {
      await tab.close();
      if (!page.isClosed || !page.isClosed()) await page.bringToFront();
    }
    return files;
  };
  const cut = (jpeg, now, names) => ({
    jpeg: jpeg.toString("base64"),
    boxes: kit.game.area ? [kit.game.area] : names.map((name) => now.boxes[name]).filter(Boolean).map(([x, y, wide, high]) => [Math.max(0, x - 8), Math.max(0, y - 8), wide + 16, high + 16]),
  });

  kit.keep = async (page, names = []) => {
    free();
    if (!names.length) throw new Error("沒有寫要存哪幾注，例如 ['g1-b2']");
    const lost = names.filter((name) => !(held.get(inRun(name)) || []).some(Boolean));
    if (lost.length) throw new Error(`${lost.join("、")} 沒有圖（只留最近 ${HELD} 注），什麼都沒有存。要圖就到遊戲內紀錄或後台注單截`);
    const files = [];
    for (const name of names) for (const [nth, shot] of held.get(inRun(name)).entries()) {
      if (shot) files.push(...await sheet(page, [{ text: "", zoom: 1, cuts: [{ jpeg: shot.toString("base64") }] }], 1, "", () => `${name}-${nth}.png`));
    }
    return files;
  };

  kit.mark = async (page, name, boxes = [], { from, dir = kit.dir } = {}) => {
    if (/^(look|film)/i.test(name)) throw new Error("look、film 開頭的是會被蓋掉的暫存檔名，換一個");
    if (!boxes.length) throw new Error("沒有寫要框哪裡，例如 [[120, 340, 400, 90]]");
    if (!boxes.every((box) => Array.isArray(box) && box.length === 4 && box.every((n) => n >= 0))) throw new Error("每一個框是一組 [左、上、寬、高]，例如 [[120, 340, 400, 90]]");
    if (!dir) throw new Error("第一次要寫 dir");
    kit.dir = dir;
    const tab = from ? await context.newPage() : page;
    try {
      if (from) {
        await tab.setContent('<body style="margin:0"><input type="file"><img style="display:block"></body>');
        await tab.setInputFiles("input", `${dir}/${from.split("/").pop()}`);
      }
      const [width, height] = !from ? await windowOf(page) : await tab.evaluate(async () => {
        const field = document.querySelector("input"), image = document.querySelector("img");
        image.src = URL.createObjectURL(field.files[0]);
        field.remove();
        await image.decode();
        return [image.naturalWidth, image.naturalHeight];
      });
      if (boxes.some(([x, y, wide, high]) => x + wide > width || y + high > height)) throw new Error(`框超出圖片，圖是 ${width}×${height}`);
      await frame(tab, boxes, Math.max(3, Math.round(Math.min(width, height) * 0.004)));
      await tab.screenshot({ path: `${dir}/${name}.png`, type: "png", scale: "css", ...(from && { fullPage: true, clip: { x: 0, y: 0, width, height } }) });
    } finally {
      await (from ? tab.close().then(() => page.bringToFront()) : unframe(page));
    }
    return `evidence/${name}.png`;
  };

  // ---- 投注額 ----

  const press = async (page, [x, y]) => {
    if (touch()) return page.touchscreen.tap(x, y);
    await page.mouse.move(x, y);
    await page.waitForTimeout(100);
    await page.mouse.down();
    await page.waitForTimeout(60);
    return page.mouse.up();
  };

  // 按一次加或減，等投注額換好。沒有變就再按一次（可能沒按到）；還是沒有變，回傳原本的
  const step = async (page, way) => {
    const from = await read(page);
    for (let tries = 0; tries < 2; tries++) {
      await press(page, from.points[way]);
      for (let waited = 0; waited < 1500; waited += 60) {
        await page.waitForTimeout(60);
        let next = (await read(page)).stake, before = from.stake;
        while (next !== before) {  // 有的遊戲數字會跑一下：等到兩次一樣
          before = next;
          await page.waitForTimeout(150);
          next = (await read(page)).stake;
        }
        if (next !== from.stake) return next;
      }
    }
    return from.stake;
  };

  kit.stakes = async (page, { wait } = {}) => {
    free();
    if (!kit.game) throw new Error("還沒用 check 確認過要按的位置，沒有按任何東西");
    kit.list = null;
    return start(page, "stakes", wait, async (job) => {
      const MOST = 120;
      // 往一個方向走到底。走到底有兩種樣子：再按不會變，或跳到另一頭
      const walk = async (way, visit) => {
        let now = (await read(page)).stake;
        for (let n = 0; n < MOST; n++) {
          await visit(now);
          const next = await step(page, way);
          if (next === now) return { jumped: false };
          if (way === "plus" ? num(next) < num(now) : num(next) > num(now)) return { jumped: true };
          now = next;
        }
        throw new Error(`投注額超過 ${MOST} 種，沒有走完`);
      };
      const list = [], back = [], rows = [];
      await page.bringToFront();
      const down = await walk("minus", async () => {});
      if (down.jumped) await step(page, "plus");
      const up = await walk("plus", async (stake) => {
        list.push(stake);
        rows.push({ text: stake, cuts: [cut(await picture(page), await read(page), ["stake"])] });
      });
      if (list.length < 2) throw new Error("加減鍵按了，投注額都沒有變：位置不對，或這款遊戲只有一種投注額");
      // 往下再走一次：兩次看到的一樣才算走完
      if (up.jumped) await step(page, "minus");
      const end = await walk("minus", async (stake) => { back.unshift(stake); });
      if (end.jumped) await step(page, "plus");
      if (back.join() !== list.join()) throw new Error(`往上走與往下走看到的投注額不一樣：${list.join("、")}；${back.join("、")}`);
      job.note = up.jumped ? "到最高再按加，會跳回最低的" : "到最高再按加，會停在最高的";
      job.look = await sheet(page, rows, 60);
      job.done = kit.list = list;
    });
  };

  // 一格一格換到要的投注額。每一格都要是走過的清單上的下一個，不是就停
  const turnTo = async (page, stake) => {
    const now = (await read(page)).stake, from = kit.list.indexOf(now), to = kit.list.indexOf(stake), by = to > from ? 1 : -1;
    if (from < 0) throw new Error(`畫面上的投注額 ${now} 不在走過的清單裡`);
    for (let at = from; at !== to; at += by) {
      const next = await step(page, by > 0 ? "plus" : "minus");
      if (next !== kit.list[at + by]) throw new Error(`投注額沒有照順序換：應該換到 ${kit.list[at + by]}，畫面是 ${next}`);
    }
  };

  kit.set = async (page, stake) => {
    free();
    if (!kit.list || !kit.list.includes(stake)) throw new Error(`走過的投注額沒有這一種：${stake}`);
    await page.bringToFront();
    await turnTo(page, stake);
    return { stake: (await read(page)).stake };
  };

  // ---- 下注 ----

  const differ = (before, now) => [...now.filter((path) => !before.includes(path)).map((path) => "多了 " + path), ...before.filter((path) => !now.includes(path)).map((path) => "少了 " + path)];
  const same = (before, now) => !differ(before.keys, now.keys).length && !differ(before.off, now.off).length;

  // 按一次，然後只看不按，看到結算為止
  const round = async (page, bet, before, watch) => {
    const began = Date.now();
    bet.at = new Date(began).toLocaleString("sv-SE");
    await press(page, before.points.spin);
    return finish(page, bet, before, { began, each: watch && ((still) => watch(Date.now() - began, still)) });
  };

  // 看到結算為止：數字變過、按鈕都回到按以前的樣子、餘額隔 2.5 秒讀兩次一樣。each 是每看一次要做的事（給它停住多久了），說有東西蓋在上面就還沒結束
  const finish = async (page, bet, before, { began, last = before, quiet: QUIET = 45000, each = async () => false }) => {
    const LONGEST = 600000, from = Date.now() - began, ms = () => Date.now() - began, odd = new Set();
    let numberAt = from, winAt = from, restAt = null, changed = bet.line.length > 0, front = false;
    while (true) {
      await page.waitForTimeout(100);
      const covered = await each(restAt === null ? 0 : ms() - restAt), now = await read(page), t = ms(), rest = !covered && same(before, now) && !now.lost.length;
      const money = now.balance !== last.balance, win = now.win !== last.win;
      if (money || win) bet.line.push([t, now.balance, now.win]);
      if (win) winAt = t;
      if (money || win || now.record !== last.record) { numberAt = t; odd.clear(); }
      if (!rest) { bet.busy = true; restAt = null; differ(before.keys, now.keys).forEach((one) => odd.add(one)); }
      else if (restAt === null || money) restAt = t;
      changed = changed || bet.busy || numberAt > from;
      last = now;
      // 看不出來有沒有在轉的遊戲多等一會；贏分一直輪流顯示的，餘額停住 15 秒就算
      const need = bet.busy ? 2500 : 8000, still = restAt === null ? 0 : t - restAt;
      if (changed && still >= need && (t - winAt >= need || still >= 15000)) {
        await hold(page, bet.name, 1);
        const end = await read(page);
        if (end.balance === now.balance && same(before, end)) {
          Object.assign(bet, { after: [[restAt, now.balance], [ms(), end.balance]], win: end.win, record: end.record });
          return end;
        }
      }
      if (!changed && t - from > 5000 && !front) { front = true; await page.bringToFront(); }
      if (t - numberAt > QUIET && !changed) throw new Error(`${QUIET / 1000} 秒畫面都沒有變`);
      if (t - numberAt > QUIET || t - from > LONGEST) throw new Error(`${Math.round(t / 1000)} 秒還等不到結算` + (odd.size ? `，按鈕跟按以前不一樣：${[...odd].join("、")}` : ""));
    }
  };

  const short = (line) => (line.length > 9 ? [...line.slice(0, 4), `省略 ${line.length - 8} 筆`, ...line.slice(-4)] : line);

  kit.bets = async (page, { first = "", stakes = [], film, wait } = {}) => {
    free();
    if (!kit.game) throw new Error("還沒用 check 確認過要按的位置，沒有按任何東西");
    if (!kit.list) throw new Error("還沒用 stakes 把投注額走過一遍，沒有按任何東西");
    const left = stakes === "all" ? [...kit.list] : [...stakes], unknown = left.filter((stake) => !kit.list.includes(stake));
    if (!left.length) throw new Error("stakes 沒有寫要下哪幾種");
    if (unknown.length) throw new Error("走過的投注額沒有這幾種：" + unknown.join("、"));
    const [, head, number] = /^(.+-b)(\d+)$/.exec(first) || [];
    if (!head) throw new Error("first 要寫第一注的檔名開頭，例如 g1-b1");
    if (film !== undefined && !(Array.isArray(film) && film.length === 4 && film.every(Number.isFinite) && film[2] > 0 && film[3] > 0)) throw new Error("film 要寫遊戲在視窗的哪裡：[x, y, 寬, 高]");
    const used = left.map((stake, n) => head + (Number(number) + n)).filter((name) => pressed.has(inRun(name)));
    if (used.length) throw new Error(`${used.join("、")} 已經按過一次，沒有再按；再下別注就換檔名開頭`);
    if (String(await windowOf(page)) !== String(kit.window)) throw new Error("視窗大小跟 check 的時候不同，重新 check，沒有按任何東西");
    const usual = (await read(page)).keys;

    return start(page, "bets", wait, async (job) => {
      const frames = [];
      let next = Number(number), balance = null, problem = null, taken = -250;
      job.left = left;
      // 連拍：從按下去開始，每 0.25 秒一張，停下以後再拍一會就好。拍不到不影響這一注
      const watch = async (at, still) => {
        if (frames.length >= 24 || still > 800 || at - taken < 250) return;
        taken = at;
        const shot = await picture(page).catch(() => null);
        if (shot) frames.push({ text: String(at), zoom: Math.min(0.45, 420 / film[2]), cuts: [{ jpeg: shot.toString("base64"), boxes: [film] }] });
      };
      // 按以前核對：投注額是要下的那一種、沒有多出或少掉按鈕、餘額還是上一注結算的那個數字
      const ready = async (stake) => {
        const now = await read(page), keys = differ(usual, now.keys);
        if (now.stake !== stake) throw new Error(`投注額應該是 ${stake}，畫面是 ${now.stake}`);
        if (balance !== null && now.balance !== balance) throw new Error(`上一注結算以後，餘額又變了：${balance} 變成 ${now.balance}`);
        if (now.lost.length || keys.length) throw new Error("畫面跟開始的時候不一樣：" + [...now.lost, ...keys].join("、"));
        if (!now.ready) throw new Error("下注鍵現在不能按");
        return now;
      };
      try {
        while (left.length) {
          const stake = left[0];
          await page.bringToFront();
          if (num(stake) >= num((await read(page)).balance)) { job.skipped.push(left.shift()); continue; }
          await turnTo(page, stake);
          await ready(stake);
          await page.bringToFront();
          const name = head + next;
          await hold(page, name, 0);
          const before = await ready(stake);
          const bet = { name, stake, at: null, before: before.balance, line: [], after: null, win: null, record: null, busy: false, problem: null };
          pressed.add(inRun(name));
          next += 1;
          left.shift();
          try {
            balance = (await round(page, bet, before, film && !job.done.length ? watch : undefined)).balance;
          } catch (error) {
            bet.problem = `已經按過一次，不要再按，先查這一注有沒有成立：${error.message}`;
            throw new Error(`${name} ${bet.problem}`);
          } finally {
            bet.line = short(bet.line);
            job.done.push(bet);
          }
        }
        // 最後一注也要看結算以後有沒有再變
        await page.waitForTimeout(2000);
        const end = (await read(page)).balance;
        if (balance !== null && end !== balance) throw new Error(`上一注結算以後，餘額又變了：${balance} 變成 ${end}`);
      } catch (error) { problem = error; }
      // 只給 AI 看一次現在的畫面：全部下完的，或停下來那時候的
      await picture(page, "look").then(() => job.look.push("evidence/look.jpg"), () => {});
      await sheet(page, frames, 24, "film").then((files) => job.look.push(...files), () => {});
      if (problem) throw problem;
    });
  };

  // ---- 這款遊戲的其他步驟 ----

  const PARTS = ["if", "press", "bet", "until", "gone", "rest", "wait", "read", "look", "film", "limit"], HIGHEST = /max_?(bet|stake)|(bet|stake)_?max|all_?in/i;
  const tail = (path) => String(path).split("/").pop();

  // 現在看得到的、路徑結尾是這一段的。寫成 [結尾, 字] 的，還要上面的字相同（字可以寫成 /…/）
  const shown = async (run, want) => {
    const [name, text] = [].concat(want), { got, moved } = await ask(run.page, run.url, inGame, { ends: [name] });
    return got.found[name].filter((one) => text === undefined || (text.test ? text.test(one.text || "") : one.text === String(text)))
      .map((one) => ({ ...one, box: one.box && moved(one.box), point: one.box && middle(moved(one.box)) }));
  };

  // 下注鍵只給 bets 按，押到最高的都不按
  const barred = (path) => HIGHEST.test(tail(path)) || (kit.game && typeof kit.game.spin === "string" ? tail(path) === tail(kit.game.spin) : /spin/i.test(tail(path)));
  const allowed = async (run, { path, point }) => {
    if (path || !kit.game) return;
    const spins = Array.isArray(kit.game.spin) ? [[kit.game.spin[0] - 40, kit.game.spin[1] - 40, 80, 80]] : (await shown(run, tail(kit.game.spin)).catch(() => [])).map((one) => one.box);
    if (spins.some((box) => box && point[0] >= box[0] && point[0] <= box[0] + box[2] && point[1] >= box[1] && point[1] <= box[1] + box[3])) throw new Error(`不能按 ${point.join(", ")}：那裡是下注鍵，下注只用 bets`);
  };

  // 要點一下才會關的畫面（例如大獎）：出現滿 6 秒，等它跑完了才點。還在畫面上就回傳 true
  const covers = async (run) => {
    let there = false;
    for (const one of run.tap) {
      const rows = await shown(run, one.want).catch(() => []);
      if (!rows.length) { one.since = null; continue; }
      there = true;
      one.since = one.since || Date.now();
      if (Date.now() - one.since < 6000 || Date.now() - (one.last || 0) < 3000) continue;
      one.last = Date.now();
      await allowed(run, { point: one.at });
      await press(run.page, one.at);
      run.taps += 1;
    }
    return there;
  };

  // 已經買了、還沒轉完的：做別的步驟的時候，餘額或贏分變了也記下來
  const follow = async (run) => {
    for (const one of Object.values(kit.open || {}).filter(({ bet }) => !bet.after)) {
      const now = await read(run.page).catch(() => null);
      if (!now || now.balance === null || (now.balance === one.last.balance && now.win === one.last.win)) continue;
      one.bet.line.push([Date.now() - one.began, now.balance, now.win]);
      one.last = now;
    }
  };

  // 連拍：等的時候拍下來，並記下畫面上每一種字第一次出現的時間。前 12 張每 0.5 秒一張，之後每 2 秒。拍不到不影響這一步
  const filmed = async (run) => {
    const film = run.film, at = film && Date.now() - film.from;
    if (!film || film.frames.length >= 24 || at - film.taken < (film.frames.length < 12 ? 500 : 2000)) return;
    film.taken = at;
    const shot = await picture(run.page).catch(() => null);
    if (shot) film.frames.push({ text: String(at), zoom: Math.min(1, 860 / film.box[2]), cuts: [{ jpeg: shot.toString("base64"), boxes: [film.box] }] });
    const said = await Promise.all(run.page.frames().filter((frame) => frame.url().includes(run.url)).map((frame) => frame.evaluate(() => (document.body ? document.body.innerText : "")).catch(() => "")));
    const drawn = await kit.scan(run.page, run.url).then(({ texts }) => texts.map(([, text]) => text), () => []);
    for (const text of [...said.join("\n").split("\n"), ...drawn].map((one) => one.trim().slice(0, 100))) if (text && !film.words.some(([, old]) => old === text)) film.words.push([at, text]);
  };

  // 每 0.2 秒看一次，等到為止
  const waitFor = async (run, limit, say, test) => {
    const end = Date.now() + limit * 1000;
    let why = "";
    while (true) {
      try {
        const got = await test();
        if (got) return got;
        why = "";
      } catch (error) { why = `（${error.message}）`; }
      if (Date.now() >= end) throw new Error(`等了 ${limit} 秒，${say}${why}`);
      await filmed(run);
      await covers(run);
      await follow(run);
      await run.page.waitForTimeout(200);
    }
  };

  // 等到看得到、能按、位置停住了，才按一次
  const pressIt = async (run, what, limit, first) => {
    let one = Array.isArray(what) ? { path: null, point: what } : null, place = "";
    one = one || await waitFor(run, limit, `還不能按「${what}」`, async () => {
      const rows = await shown(run, what), before = place;
      if (rows.length > 1) throw new Error(`有 ${rows.length} 個，要寫長一點：${rows.map(({ path }) => path).join("、")}`);
      place = rows.length ? String(rows[0].point) : "";
      if (rows.length && !rows[0].on) throw new Error("它是不能按的樣子");
      return rows.length && place === before ? rows[0] : null;
    });
    await allowed(run, one);
    await first();
    await press(run.page, one.point);
    return { path: one.path, point: one.point };
  };

  const cash = async (run) => (kit.game ? num((await read(run.page).catch(() => ({}))).balance) : NaN);

  kit.steps = async (page, steps, { url, dir, area, tap = [], wait } = {}) => {
    free();
    // 全部看過，有一個不能做就都不做
    steps.forEach((step, at) => {
      const n = `第 ${at + 1} 步`;
      if (typeof step === "function") return;
      const odd = Object.keys(step).filter((part) => !PARTS.includes(part));
      if (odd.length) throw new Error(`${n} 看不懂：${odd.join("、")}。可以寫的有 ${PARTS.join("、")}`);
      if (typeof step.press === "string" && barred(step.press)) throw new Error(`${n} 不能按「${step.press}」：下注只用 bets，押到最高的不按`);
      if (step.bet && !step.press) throw new Error(`${n} 寫了 bet，沒有寫 press`);
      if (step.film !== undefined && step.film !== true && typeof step.film !== "string") throw new Error(`${n} 的 film 寫 true，要留下來的才寫檔名，例如 g2-load`);
      if (step.bet && pressed.has(inRun(step.bet, dir))) throw new Error(`${step.bet} 已經按過一次，沒有再按；再買一次就換檔名`);
      if ((step.bet || step.rest) && !kit.main) throw new Error(`${n} 以前，先在主畫面用 check 確認過`);
      if (step.rest && !(kit.open || {})[step.rest] && !steps.slice(0, at).some((one) => one.bet === step.rest)) throw new Error(`${n} 的 ${step.rest} 沒有買過`);
    });
    if (dir) kit.dir = dir;
    if (!url || !kit.dir) throw new Error("要寫 url 與 dir");
    kit.open = kit.open || {};
    const run = { page, url, taps: 0, tap: tap.map(([want, at]) => ({ want, at })) };

    return start(page, "steps", wait, async (job) => {
      const rows = [], films = [], size = await windowOf(page), small = area && area[2] * 2 <= size[0];
      Object.assign(job, { left: steps.length, bets: {}, words: {} });
      const one = async (step, n, mark) => {
        if (typeof step === "function") {
          const got = await step(run.page);
          if (got && typeof got.frames === "function") run.page = got;
          else if (got !== undefined) mark.got = got;
          return;
        }
        const limit = step.limit || 30;
        const film = step.film === true ? `film-${n}` : step.film;
        run.film = film && { name: film, from: Date.now(), taken: -Infinity, box: area || [0, 0, ...size], frames: [], words: job.words[film] = [] };
        if (run.film) films.push(run.film);
        if (step.if && !(await shown(run, step.if).catch(() => [])).length) { mark.skipped = true; return; }
        if (step.press) {
          const had = step.bet ? NaN : await cash(run);
          mark.press = await pressIt(run, step.press, limit, async () => {
            if (!step.bet) return;
            const before = await read(run.page), bet = { name: step.bet, at: null, before: before.balance, line: [], after: null, win: null, record: null, busy: false };
            await hold(run.page, step.bet, 0);
            pressed.add(inRun(step.bet));
            const began = Date.now();
            bet.at = new Date(began).toLocaleString("sv-SE");
            kit.open[step.bet] = { bet, began, before: { ...before, ...kit.main }, last: before };
            job.bets[step.bet] = bet;
          });
          mark.had = had;
        }
        if (step.until) await waitFor(run, limit, `沒有看到「${[].concat(step.until).join("」是「")}」`, async () => (await shown(run, step.until)).length);
        if (step.gone) await waitFor(run, limit, `「${[].concat(step.gone).join("」是「")}」還在`, async () => !(await shown(run, step.gone)).length);
        for (const end = Date.now() + (step.wait || 0); Date.now() < end;) {
          await filmed(run);
          await run.page.waitForTimeout(Math.max(0, Math.min(run.film ? 200 : Infinity, end - Date.now())));
        }
        if (step.rest) {
          const { bet, ...open } = kit.open[step.rest];
          job.bets[step.rest] = bet;
          await finish(run.page, bet, open.before, { began: open.began, last: open.last, quiet: 180000, each: () => covers(run) });
          bet.line = short(bet.line);
        }
        if (mark.had !== undefined) {
          const has = await cash(run), had = mark.had;
          delete mark.had;
          if (has < had) throw new Error(`按了「${step.press}」以後餘額變少：${had} 變成 ${has}。先查注單；這一下本來就會扣錢的，要寫 bet`);
        }
        if (step.read === true) mark.read = Object.fromEntries(Object.entries(await read(run.page)).filter(([name]) => WORDS.includes(name)));
        else if (step.read) {
          mark.read = {};
          for (const want of step.read) { const texts = (await shown(run, want)).map(({ text }) => text); mark.read[want] = texts.length > 1 ? texts : texts.length ? texts[0] : null; }
        }
        if (step.look) {
          const name = step.look === true ? "" : step.look, file = name || (small ? "" : `look-${n}`), shot = await picture(run.page, file);
          if (small) rows.push({ text: `${n} ${name}`.trim(), zoom: 1, cuts: [{ jpeg: shot.toString("base64"), boxes: [area] }] });
          else job.look.push(`evidence/${file}.jpg`);
        }
      };
      let problem = null;
      try {
        for (const [at, step] of steps.entries()) {
          const from = Date.now(), mark = { n: at + 1, at: new Date(from).toLocaleTimeString("sv-SE") }, taps = run.taps;
          try {
            await one(step, at + 1, mark);
          } catch (error) {
            throw new Error(`第 ${at + 1} 步：${error.message}`);
          }
          mark.ms = Date.now() - from;
          if (run.taps > taps) mark.taps = run.taps - taps;
          job.done.push(mark);
          job.left -= 1;
        }
      } catch (error) {
        problem = error;
        await picture(run.page, "look").then(() => job.look.push("evidence/look.jpg"), () => {});
      }
      await sheet(run.page, rows, 6).then((files) => job.look.push(...files), (error) => { problem = problem || error; });
      for (const film of films) await sheet(run.page, film.frames, 8, film.name).then((files) => job.look.push(...files), () => {});
      if (problem) throw problem;
    });
  };

  // ---- 後台的報表 ----

  const CHANGES = /儲存|保存|存檔|送出|提交|確定|確認|刪|移除|恢復|還原|新增|創建|建立|修改|編輯|更新|啟用|停用|開啟|關閉|匯出|導出|下載|匯入|踢|鎖|結算|計算|派發|發放|審核|移至|存入|提取|轉入|轉出|轉回|登出|抽獎|領取|全數/;
  const QUERY = /^(查詢|搜尋|搜索|search|query)$/i, NOISE = /metric|telemetry|analytics|beacon|heartbeat/i;

  // 在後台的頁面裡執行。給 want 就找那一格或那個按鈕：找到剛好一個，回傳它；不是的話，回傳原因。沒給就把看得到的讀出來
  const inOffice = ({ want, only, most }) => {
    const all = [...document.querySelectorAll("*")].filter((e) => e.getClientRects().length && getComputedStyle(e).visibility !== "hidden");
    const tidy = (text) => (text || "").replace(/\s+/g, " ").trim();
    const up = (e, ...tags) => { while (e && !tags.includes(e.tagName)) e = e.parentElement; return e; };
    // 內容在哪裡：不含選單。有的頁面分成好幾塊，取包住每一塊的那一個
    const within = (e, box) => { while (e && e !== box) e = e.parentElement; return Boolean(e); };
    const blocks = all.filter((e) => /(^| )container-view( |$)/.test(e.className));
    let area = blocks[0] || all.find((e) => e.tagName === "MAIN") || document.body;
    while (!blocks.every((e) => within(e, area))) area = area.parentElement;

    // 條件的名稱：寫在 label 裡、寫在格子裡，或寫在旁邊
    const plain = (e) => [...e.childNodes].map((one) => (one.nodeType === 3 ? one.data : one.tagName && one.tagName !== "SELECT" && one.childNodes ? plain(one) : "")).join(" ");
    const called = (e) => {
      const from = up(e, "LABEL");
      return tidy(tidy(from && plain(from)) || e.placeholder || tidy(plain(e.parentElement)) || (e.options && e.options[0] && e.options[0].text)).replace(/^[*＊]\s*/, "").slice(0, 30);
    };
    const TYPED = ["text", "search", "number", "tel", "date", "datetime-local", "time"];
    const fields = all.filter((e) => (e.tagName === "SELECT" || (e.tagName === "INPUT" && TYPED.includes(e.type))) && !up(e, "TABLE"));

    if (want) {
      const name = want.fill || want.choose || want.press;
      let found, others;
      if (want.press) {
        const says = all.filter((e) => e.textContent.length < name.length + 200).map((e) => [e, tidy(e.innerText)]);
        const same = says.filter(([e, text]) => text === name && !says.some(([child, words]) => words === name && child.parentElement === e));
        const found_ = [...new Set(same.map(([e]) => up(e, "BUTTON", "A") || e))];
        found = found_.filter((e) => (want.row ? up(e, "TR") && tidy(up(e, "TR").innerText).includes(want.row) : !up(e, "TABLE")));
        if (!found.length && found_.length) return want.row ? `「${want.row}」那一列沒有「${name}」` : `「${name}」在表格裡，要加 row 寫是哪一列`;
        if (found.some((e) => e.tagName === "BUTTON")) found = found.filter((e) => e.tagName === "BUTTON");
        others = says.filter(([e, text]) => e.tagName === "BUTTON" && text && !up(e, "TABLE")).map(([, text]) => text);
      } else {
        const kind = fields.filter((e) => (e.tagName === "SELECT") === Boolean(want.choose));
        found = kind.filter((e) => called(e) === name);
        if (!found.length) found = kind.filter((e) => called(e).startsWith(name));
        others = kind.map(called);
      }
      if (!found.length) return `畫面上找不到「${name}」。看得到的有：${[...new Set(others)].slice(0, 30).join("、") || "沒有"}`;
      if (found.length > 1 && want.nth === undefined) return `有 ${found.length} 個「${name}」（${found.map((e) => e.getBoundingClientRect()).map((box) => `${Math.round(box.left)}, ${Math.round(box.top)}`).join("；")}），要加 nth`;
      return found.at(want.nth || 0) || `沒有第 ${want.nth} 個「${name}」`;
    }

    const tables = all.filter((e) => e.tagName === "TABLE" && within(e, area) && !up(e.parentElement, "TABLE"));
    let text = area.innerText;
    for (const e of [...tables, ...all.filter((one) => one.tagName === "SELECT")]) if (e.innerText) text = text.replace(e.innerText, " ");
    const TOTAL = /小計|總計|合計|總和/, count = [...new Set(area.innerText.match(/總?共\s*[\d,]+\s*[筆條]/g) || [])].map(tidy);
    const cut = (words, long) => (words.length > long ? `${words.slice(0, long)}……（後面還有 ${words.length - long} 個字）` : words);
    let listed = 0;
    const read = {
      hash: location.hash,
      fields: Object.fromEntries(fields.filter((e) => within(e, area)).map((e) => [called(e), e.options ? tidy((e.options[e.selectedIndex] || {}).text) : e.value])),
      tables: tables.map((table) => {
        const rows = [...table.rows].filter((row) => all.includes(row)).map((row) => [row, [...row.cells].map((cell) => tidy(cell.innerText)).join(" | ")]);
        const head = rows.filter(([row]) => up(row, "THEAD")).map(([, words]) => words), lines = rows.filter(([row]) => !up(row, "THEAD")).map(([, words]) => words);
        const kept = lines.filter((words) => !only || only.some((one) => words.includes(one)) || TOTAL.test(words));
        listed = Math.max(listed, lines.filter((words) => !TOTAL.test(words)).length);
        return { head, rows: kept.slice(0, most), n: lines.length, ...(kept.length > most && { cut: kept.length - most }) };
      }),
      text: cut(tidy(text), 1500), count,
    };
    const box = all.find((e) => /(^| )(dialog-block|el-dialog|modal-content)( |$)/.test(e.className));
    if (box) read.dialog = cut(tidy(box.innerText), 1500);
    if (tables.length && count.some((one) => Number(one.replace(/[^\d]/g, "")) > listed)) read.note = `寫著 ${count.join("、")}，這一頁只有 ${listed} 列，沒有全部讀到`;
    return read;
  };

  // 只看畫面的字，用來知道有沒有還在變
  const glance = () => {
    const blocks = [...document.querySelectorAll(".container-view")].filter((e) => e.getClientRects().length);
    return { hash: location.hash, words: (blocks.length ? blocks : [document.body]).map((e) => e.innerText).join(" ").trim() };
  };

  // 等這一步做完：要求都回來了，畫面的字也停住了。換頁的時候，還要等到畫面跟原本的（old）不一樣
  const settle = async (tab, net, { must, old } = {}) => {
    const LONGEST = 20000, from = Date.now();
    let last = null, since = from;
    while (Date.now() - from < LONGEST) {
      await tab.waitForTimeout(150);
      const { words, hash } = await tab.evaluate(glance);
      // 整段都是 login 才是登入頁；網址裡剛好有 login 的報表（例如登入紀錄）不是
      if (/(^|[#/])login([/?]|$)/i.test(hash)) throw Object.assign(new Error("變成登入頁了：登入失效，請測試人員重新登入"), { stop: true });
      if (words === old && !net.open.size && Date.now() - from > 5000) throw new Error(`換了網址，畫面沒有跟著換，現在是 ${hash}`);
      if (net.open.size || !words || words === old || words !== last) { last = words; since = Date.now(); continue; }
      if (must && !net.asked && Date.now() - from < 2000) continue;
      if (Date.now() - since >= 400) return { words, hash };
    }
    throw new Error(`${LONGEST / 1000} 秒還沒有載入完`);
  };

  // 一步：自己寫的函式，或填一格、選一格、按一下
  const act = async (tab, net, step) => {
    if (typeof step === "function") return step(tab);
    const found = await tab.evaluateHandle(inOffice, { want: step }), one = found.asElement(), must = QUERY.test(step.press || "");
    if (!one) throw new Error(await found.jsonValue());
    net.asked = 0;
    if (step.fill) await one.fill(step.with, { timeout: 5000 });
    else if (step.choose) await one.selectOption({ label: step.with }, { timeout: 5000 });
    else await one.click({ timeout: 5000 });
    await settle(tab, net, { must });
    if (must && !net.asked) throw new Error(`按了「${step.press}」，沒有送出查詢`);
  };

  // 每一頁都重新載入：頁籤不會越開越多，上一次查的條件與數字也不會留著。有的站載入以後會回首頁，再換過去
  const open = async (tab, net, to) => {
    const go = (hash) => { location.hash = hash; };
    net.open.clear();
    await tab.evaluate(go, to);
    await tab.reload();
    const { hash, words } = await settle(tab, net);
    if (hash === to) return;
    await tab.evaluate(go, to);
    await settle(tab, net, { old: words });
  };

  // 填的、選的條件，查完還在不在。例如日期超過可以查的天數，有的頁面會自己改掉：查到的就不是要查的。
  // 寫法不同（2026/01/01 與 2026-01-01 00:00:00）、查完清空的不算。同名的欄位有好幾個時分不出來，不看
  const changed = (steps, fields) => {
    const plain = (text) => String(text).replace(/[\s,]/g, "").replace(/\//g, "-"), last = {};
    for (const step of steps) if (typeof step !== "function" && !step.press && step.nth === undefined) last[step.fill || step.choose] = step.with;
    return Object.entries(last).flatMap(([name, want]) => {
      const names = Object.keys(fields).filter((one) => one === name), found = names.length ? names : Object.keys(fields).filter((one) => one.startsWith(name));
      const now = found.length === 1 ? fields[found[0]] : "";
      return plain(now).startsWith(plain(want)) || plain(want).startsWith(plain(now)) ? [] : [`「${name}」給的是「${want}」，頁面改成「${now}」，查到的不是要查的`];
    }).join("；");
  };

  const wrongStep = (step) => {
    if (typeof step === "function") return "";
    const { fill, choose, press } = step || {};
    if ([fill, choose, press].filter((name) => typeof name === "string" && name).length !== 1) return "一步只寫一件事：fill、choose、press 其中一個，或自己寫的函式";
    if (press) return CHANGES.test(press) ? `「${press}」可能會改到資料，這裡不按` : "";
    return typeof step.with === "string" ? "" : `「${fill || choose}」沒有寫 with`;
  };

  kit.pages = async (page, { site, dir, pages: list = [], wait } = {}) => {
    free();
    const wrong = list.flatMap((item, n) => [...(item.name ? [] : [`第 ${n + 1} 頁沒有寫 name`]), ...(item.do || []).map(wrongStep).filter(Boolean).map((why) => `${item.name}：${why}`)]);
    if (!list.length) wrong.push("pages 沒有寫要看哪幾頁");
    if (!dir) wrong.push("dir 沒有寫這次的 evidence 資料夾");
    const tab = context.pages().find((one) => new URL(one.url()).host === site);
    if (!tab) wrong.push(`沒有開著 ${site} 的分頁`);
    if (wrong.length) throw new Error(wrong.join("；") + "。什麼都沒有做");
    kit.dir = dir;
    return start(page, "pages", wait, async (job) => {
      const net = { open: new Set(), asked: 0, failed: [] };
      const counts = (request) => !NOISE.test(request.url()) && !["image", "font", "media", "websocket", "eventsource", "ping"].includes(request.resourceType());
      const heard = {
        request: (request) => { if (counts(request)) { net.open.add(request); if (["xhr", "fetch"].includes(request.resourceType())) net.asked += 1; } },
        response: (answer) => {
          if (/event-stream/.test(answer.headers()["content-type"])) net.open.delete(answer.request());  // 即時資料會一直開著，不用等
          if (answer.status() >= 400 && counts(answer.request())) net.failed.push(`${new URL(answer.url()).pathname} ${answer.status()}`);
        },
        requestfinished: (request) => net.open.delete(request),
        requestfailed: (request) => net.open.delete(request),
      };
      for (const [what, tell] of Object.entries(heard)) tab.on(what, tell);
      job.left = list.map((item) => item.name);
      try {
        await tab.bringToFront();
        for (const [n, item] of list.entries()) {
          const seen = { name: item.name, at: "", problem: null }, got = [];
          net.failed = [];
          try {
            if (item.open) await open(tab, net, item.open);
            for (const step of item.do || []) got.push(await act(tab, net, step));
            await settle(tab, net);
          } catch (error) {
            if (error.stop) throw error;
            seen.problem = error.message;
          }
          seen.at = new Date().toLocaleString("sv-SE");
          const { hash, ...read } = await tab.evaluate(inOffice, { only: item.only, most: item.rows || 60 });
          if (item.open && hash !== item.open && !seen.problem) seen.problem = `打開的不是這一頁，變成 ${hash}`;
          if (!seen.problem) seen.problem = changed(item.do || [], read.fields) || null;
          if (net.failed.length) seen.problem = [seen.problem, `後台回報錯誤：${[...new Set(net.failed)].join("、")}`].filter(Boolean).join("；");
          Object.assign(seen, read);
          if (got.some((one) => one !== undefined)) seen.got = got.filter((one) => one !== undefined);
          if (item.look || seen.problem) {
            await picture(tab, `look-${n + 1}`);
            seen.look = `evidence/look-${n + 1}.jpg`;
          }
          job.done.push(seen);
          job.left.shift();
        }
      } finally {
        for (const [what, tell] of Object.entries(heard)) tab.off(what, tell);
        await page.bringToFront();
      }
      const bad = job.done.filter((seen) => seen.problem).map((seen) => seen.name);
      if (bad.length) throw new Error(`這幾頁有問題，原因在各頁的 problem：${bad.join("、")}`);
    });
  };

  return { ready: Object.keys(kit) };
}
