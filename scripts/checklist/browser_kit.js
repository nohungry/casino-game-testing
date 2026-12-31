// browser_kit.js — 一次做完用的瀏覽器程式：這款遊戲要下的投注額，一次下完。
//
// 怎麼用寫在 .claude/skills/test-checklist/bet.md「一次下完全部投注額」。每個瀏覽器載入一次：
// browser_run_code_unsafe 的 filename 填這個檔案的絕對路徑。之後在 code 裡用 page.context().kit 的：
//   scan(page, 網址的字, 要找的字)   列出遊戲畫面上的字與按鈕，和它們在頁面的位置
//   check(page, GAME, 資料夾)        讀一次投注額與餘額，並在要按的地方畫圈、拍一張 look.jpg
//   stakes(page)                     把可選的投注額一格一格走一遍，拼成一張圖
//   bets(page, { first, stakes })    一注一注下完：每一注先核對、只按一次、看到結算才換下一注；有不對就停
//   set(page, 投注額)                把投注額換回某一種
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
  const inGame = ({ paths, all }) => {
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
    const seen = {};
    for (const [name, path] of Object.entries(paths || {})) {
      const node = nodes.get(path);
      seen[name] = node ? { text: said(node), box: box(node), on: on(node) } : null;
    }
    return { seen, keys: keys.map(([path]) => path), off: keys.filter(([, node]) => !on(node)).map(([path]) => path),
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

  // 讀一次這款遊戲：投注額、餘額、贏分、單號，與現在有哪些按鈕、哪些不能按
  const read = async (page, game = kit.game) => {
    const paths = Object.fromEntries([...WORDS, ...PLACES].filter((name) => typeof game[name] === "string").map((name) => [name, game[name]]));
    const { got, moved } = await ask(page, game.url, game.read || inGame, { paths });
    const kept = (list) => (list || []).filter((path) => !(game.ignore || []).some((part) => path.includes(part)));
    const now = { keys: kept(got.keys), off: kept(got.off), ready: true, boxes: {}, points: {}, lost: [], missing: [] };
    for (const name of [...WORDS, ...PLACES]) {
      if (Array.isArray(game[name])) { now.points[name] = game[name]; continue; }
      const own = game.read && got[name] !== undefined && got[name] !== null ? { text: String(got[name]), box: null } : null;
      const one = (got.seen && got.seen[name]) || own, place = PLACES.includes(name);
      if (!place) now[name] = one ? one.text : null;
      if (!one || (place && !one.box) || (NUMBERS.includes(name) && Number.isNaN(num(one.text)))) {
        if (place || NUMBERS.includes(name)) now.lost.push(`${name}（${game[name] || "沒有寫"}）`);
        else if (game[name]) now.missing.push(`${name}（${game[name]}）`);
        continue;
      }
      if (name === "spin") now.ready = one.on;
      if (place) now.points[name] = middle(moved(one.box));
      else if (one.box) now.boxes[name] = moved(one.box).map(Math.round);
    }
    return now;
  };

  const picture = (page, name) => page.screenshot({ path: name && `${kit.dir}/${name}.jpg`, type: "jpeg", quality: 60, scale: "css" });
  const windowOf = (page) => page.evaluate(() => [innerWidth, innerHeight]);
  const free = () => { if (kit.job && !kit.job.finished) throw new Error(`上一件事（${kit.job.doing}）還沒做完，先用 more 拿完`); };

  kit.check = async (page, game, dir) => {
    free();
    const now = await read(page, game);
    if (now.lost.length) throw new Error("畫面上找不到，或沒有數字：" + now.lost.join("、"));
    if (!game.area && NUMBERS.some((name) => !now.boxes[name])) throw new Error("不知道數字在畫面的哪裡，GAME 要加 area: [x, y, 寬, 高]");
    const rounds = Object.values(now.points).map(([x, y]) => [x - 14, y - 14, 28, 28, "50%"]);
    const frames = game.area ? [game.area] : ["stake", "balance", "win"].map((name) => now.boxes[name]).filter(Boolean);
    await page.bringToFront();
    await page.evaluate((marks) => {
      for (const [x, y, wide, high, round] of marks) {
        const mark = document.createElement("div");
        mark.className = "checklist-kit-mark";
        mark.style.cssText = `position:fixed;left:${x}px;top:${y}px;width:${wide}px;height:${high}px;box-sizing:border-box;border:3px solid #FF0000;border-radius:${round};pointer-events:none;z-index:2147483647`;
        document.documentElement.appendChild(mark);
      }
    }, [...rounds, ...frames.map((box) => [...box, "0"])]);
    kit.dir = dir;
    try {
      await picture(page, "look");
    } finally {
      await page.evaluate(() => { document.querySelectorAll(".checklist-kit-mark").forEach((mark) => mark.remove()); });
    }
    Object.assign(kit, { game, window: await windowOf(page), list: null });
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
    while (!job.finished && Date.now() < until) await page.waitForTimeout(250);
    const { sent, ...shown } = job;
    job.sent = job.done.length;
    return { ...shown, done: job.done.slice(again ? 0 : sent) };
  };

  // 拼圖 look-1.jpg、look-2.jpg……：把每一注（或每一格）畫面上有數字的地方剪下來排在一起，AI 看一兩張就看完
  const sheet = async (page, rows, most) => {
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
              for (const [x, y, wide, high] of boxes) {
                const cut = line.appendChild(document.createElement("canvas"));
                Object.assign(cut, { width: wide * zoom, height: high * zoom });
                cut.getContext("2d").drawImage(image, x, y, wide, high, 0, 0, wide * zoom, high * zoom);
              }
            }
          }, { ...row, zoom: kit.game.touch ? 2 : 1 });
        }
        const name = `look-${from / most + 1}`;
        await tab.screenshot({ path: `${kit.dir}/${name}.jpg`, type: "jpeg", quality: 85, scale: "css", fullPage: true });
        files.push(`evidence/${name}.jpg`);
      }
    } finally {
      await tab.close();
      await page.bringToFront();
    }
    return files;
  };
  const cut = (jpeg, now, names) => ({
    jpeg: jpeg.toString("base64"),
    boxes: kit.game.area ? [kit.game.area] : names.map((name) => now.boxes[name]).filter(Boolean).map(([x, y, wide, high]) => [Math.max(0, x - 8), Math.max(0, y - 8), wide + 16, high + 16]),
  });

  // ---- 投注額 ----

  const press = async (page, [x, y]) => {
    if (kit.game.touch) return page.touchscreen.tap(x, y);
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

  // 按一次，然後只看不按，看到結算為止：數字變過、按鈕都回到按以前的樣子、餘額隔 2.5 秒讀兩次一樣
  const round = async (page, bet, before) => {
    const QUIET = 45000, LONGEST = 600000;
    const began = Date.now(), ms = () => Date.now() - began, odd = new Set();
    bet.at = new Date(began).toLocaleString("sv-SE");
    await press(page, before.points.spin);
    let last = before, numberAt = 0, winAt = 0, restAt = null, changed = false, front = false;
    while (true) {
      await page.waitForTimeout(100);
      const now = await read(page), t = ms(), rest = same(before, now) && !now.lost.length;
      const money = now.balance !== last.balance, win = now.win !== last.win;
      if (money || win) bet.line.push([t, now.balance, now.win]);
      if (win) winAt = t;
      if (money || win || now.record !== last.record) { numberAt = t; odd.clear(); }
      if (!rest) { bet.busy = true; restAt = null; differ(before.keys, now.keys).forEach((one) => odd.add(one)); }
      else if (restAt === null || money) restAt = t;
      changed = changed || bet.busy || numberAt > 0;
      last = now;
      // 看不出來有沒有在轉的遊戲多等一會；贏分一直輪流顯示的，餘額停住 15 秒就算
      const need = bet.busy ? 2500 : 8000, still = restAt === null ? 0 : t - restAt;
      if (changed && still >= need && (t - winAt >= need || still >= 15000)) {
        const shot = await picture(page, bet.name + "-1"), end = await read(page);
        if (end.balance === now.balance && same(before, end)) {
          Object.assign(bet, { after: [[restAt, now.balance], [ms(), end.balance]], win: end.win, record: end.record });
          return { shot, now: end };
        }
      }
      if (!changed && t > 5000 && !front) { front = true; await page.bringToFront(); }
      if (t - numberAt > QUIET && !changed) throw new Error(`${QUIET / 1000} 秒畫面都沒有變`);
      if (t - numberAt > QUIET || t > LONGEST) throw new Error(`${Math.round(t / 1000)} 秒還等不到結算` + (odd.size ? `，按鈕跟按以前不一樣：${[...odd].join("、")}` : ""));
    }
  };

  const short = (line) => (line.length > 9 ? [...line.slice(0, 4), `省略 ${line.length - 8} 筆`, ...line.slice(-4)] : line);

  kit.bets = async (page, { first = "", stakes = [], wait } = {}) => {
    free();
    if (!kit.game) throw new Error("還沒用 check 確認過要按的位置，沒有按任何東西");
    if (!kit.list) throw new Error("還沒用 stakes 把投注額走過一遍，沒有按任何東西");
    const left = stakes === "all" ? [...kit.list] : [...stakes], unknown = left.filter((stake) => !kit.list.includes(stake));
    if (!left.length) throw new Error("stakes 沒有寫要下哪幾種");
    if (unknown.length) throw new Error("走過的投注額沒有這幾種：" + unknown.join("、"));
    const [, head, number] = /^(.+-b)(\d+)$/.exec(first) || [];
    if (!head) throw new Error("first 要寫第一注的檔名開頭，例如 g1-b1");
    const pressed = context.checklistPressed = context.checklistPressed || new Set();
    const used = left.map((stake, n) => head + (Number(number) + n)).filter((name) => pressed.has(name));
    if (used.length) throw new Error(`${used.join("、")} 已經按過一次，沒有再按；再下別注就換檔名開頭`);
    if (String(await windowOf(page)) !== String(kit.window)) throw new Error("視窗大小跟 check 的時候不同，重新 check，沒有按任何東西");
    const usual = (await read(page)).keys;

    return start(page, "bets", wait, async (job) => {
      const rows = [];
      let next = Number(number), balance = null, problem = null;
      job.left = left;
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
          const name = head + next, shot = await picture(page, name + "-0"), before = await ready(stake);
          const bet = { name, stake, at: null, before: before.balance, line: [], after: null, win: null, record: null, busy: false, problem: null };
          pressed.add(name);
          next += 1;
          left.shift();
          try {
            const end = await round(page, bet, before);
            balance = end.now.balance;
            rows.push({ text: name, cuts: [cut(shot, before, ["stake", "balance"]), cut(end.shot, end.now, ["stake", "balance", "win"])] });
          } catch (error) {
            bet.problem = `已經按過一次，不要再按，先查這一注有沒有成立：${error.message}`;
            throw new Error(`${name} ${bet.problem}`);
          } finally {
            bet.line = short(bet.line);
            job.done.push(bet);
          }
        }
      } catch (error) {
        problem = error;
        await picture(page, "look").then(() => job.look.push("evidence/look.jpg"), () => {});
      }
      await sheet(page, rows, 20).then((files) => job.look.push(...files), (error) => { problem = problem || error; });
      if (problem) throw problem;
      // 最後一注也要看結算以後有沒有再變
      await page.waitForTimeout(2000);
      const end = (await read(page)).balance;
      if (balance !== null && end !== balance) throw new Error(`上一注結算以後，餘額又變了：${balance} 變成 ${end}`);
    });
  };

  return { ready: Object.keys(kit) };
}
