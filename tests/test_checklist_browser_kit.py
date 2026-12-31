"""一次做完用的瀏覽器程式 scripts/checklist/browser_kit.js：用 node、假的遊戲與假的報表頁執行。

假的遊戲照真的一局走：按下去先扣款、按鈕變成不能按、過幾秒派彩、按鈕恢復。每一種出狀況的樣子都有一個開關，
確定它真的會停下來、不會多按。時間是假的，不用真的等。
"""
import json
import os
import re
import shutil
import subprocess
import sys
import unittest

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from checklist_samples import ROOT  # noqa: E402  這一行也讓 scripts/checklist 找得到
import mark_image  # noqa: E402

KIT = os.path.join(ROOT, "scripts", "checklist", "browser_kit.js")

# 假的時鐘、假的分頁。evaluate 的函式照瀏覽器的做法：只送文字過去，在另一邊執行，結果只剩 JSON
WORLD = r"""
const vm = require("vm"), code = require("fs").readFileSync(process.argv[1], "utf8");
let clock = Date.UTC(2026, 0, 1), order = 0;
const timers = [], RealDate = Date;
globalThis.Date = class extends RealDate { constructor(...a) { if (a.length) super(...a); else super(clock); } static now() { return clock; } };
const sleep = (ms) => new Promise((resolve) => timers.push({ at: clock + ms, n: order++, resolve }));
const later = (ms, act) => { sleep(ms).then(act); };
const play = async (work) => {
  let done = false;
  work.then(() => { done = true; }, () => { done = true; });
  while (true) {
    await new Promise(setImmediate);
    if (done) return work;
    if (!timers.length) throw new Error("沒有人在等，也沒有做完");
    const next = timers.sort((a, b) => a.at - b.at || a.n - b.n).shift();
    clock = Math.max(clock, next.at);
    next.resolve();
  }
};
const copy = (value) => value === undefined ? undefined : JSON.parse(JSON.stringify(value));
const side = (world) => { const there = vm.createContext(world); return async (fn, arg) => copy(await vm.runInContext("(" + fn + ")", there)(copy(arg))); };
const refused = async (work) => { try { await work(); return ""; } catch (error) { return error.message; } };
const show = (value) => console.log(JSON.stringify(value));
const main = (work) => play(work()).catch((error) => { console.error(error); process.exit(1); });

const shots = [], tabs = [];
const context = { newPage: async () => { const tab = fakeTab(); tabs.push(tab); return tab; } };
const opened = [];  // 從資料夾讀了哪幾張圖
const fakeTab = () => {
  const drawn = [];
  // 沒有帶東西進去的 evaluate 是量畫到哪裡。跟真的一樣：不管有幾列，整頁都撐滿手機的畫面，只有每一列自己的位置才準
  const size = side({ URL: { createObjectURL: () => "blob:x" }, document: { querySelector: (what) => what === "img" ? { decode: async () => {}, naturalWidth: 1960, naturalHeight: 2400 } : { files: ["x"], remove: () => {} },
    documentElement: { scrollWidth: 980, scrollHeight: 2103 }, body: { getBoundingClientRect: () => ({ right: 972, bottom: 2095 }),
    get children() { return drawn.map((_, n) => ({ getBoundingClientRect: () => ({ right: 400.5 - n, bottom: (n + 1) * 30.4 }) })); } } } });
  return { drawn, closed: false, setContent: async () => { drawn.length = 0; }, setInputFiles: async (where, path) => { opened.push(path); }, evaluate: async (fn, arg) => { if (arg === undefined) return size(fn); drawn.push(copy(arg)); },
    screenshot: async ({ path, clip, fullPage }) => { if (globalThis.SET.torn) throw new Error("拍不到"); shots.push(path); tabs.taken = [...(tabs.taken || []), { fullPage, clip }]; tabs.sheets = [...(tabs.sheets || []), copy(drawn)]; }, async close() { this.closed = true; } };
};
const load = async (page) => vm.runInThisContext("(" + code + ")")(page);
"""

GAME = r"""
// 遊戲自己的座標是 1920x1080，左下角是 0。畫布在框架裡是 1800x900，兩邊各留 100 的黑邊；框架在頁面的 (100, 50)
const world = { stakes: ["0.20", "0.40", "0.60", "1.00", "2.00"], wins: [], balance: 1000, at: 0, ...globalThis.SET };
const spins = [], steps = [];
const money = (n) => n.toLocaleString("en-US", { minimumFractionDigits: 2, maximumFractionDigits: 2 });
const V3 = world.engine === 3;
class Item {
  constructor(name, { box = [0, 0, 100, 40], text, button, on = true, act, children = [], opacity } = {}) {
    Object.assign(this, { name, box, active: on, act, children, opacity });
    const parts = [];
    if (text !== undefined) parts.push(this.label = { string: text });
    if (button) parts.push(this.key = { interactable: true });
    const [left, bottom, wide, high] = box, ax = world.anchor === undefined ? 0.5 : world.anchor;
    if (V3) {
      this.components = parts;
      this.worldPosition = { x: left + wide * ax, y: bottom + high / 2 };
      if (world.anchor !== undefined) parts.push({ contentSize: { width: wide, height: high }, anchorPoint: { x: ax, y: 0.5 } });
    } else {
      this._components = parts;
      Object.assign(this, { width: wide, height: high, anchorX: ax, anchorY: 0.5, convertToWorldSpaceAR: (p) => ({ x: left + wide * ax + p.x, y: bottom + high / 2 + p.y }) });
    }
    children.forEach((child) => { child.parent = this; });
  }
  getComponent() { return null; }
}
let busy = false, record = 100;
const events = [];  // 照順序發生的事：切到最前面、存圖、按了哪個按鈕
const press = (item) => { events.push(item.name); if (!item.key || item.key.interactable) item.act(); };
const stake = new Item("Value", { box: [1300, 60, 120, 40], text: world.stakes[world.at] });
const balance = new Item("Value", { box: [300, 60, 200, 40], text: money(world.balance) });
const win = new Item("Value", { box: [800, 60, 200, 40], text: "<color=#fff>0.00</color>" });
const orderNo = new Item("OrderID", { box: [20, 1040, 200, 30], text: "R100" });
const spin = new Item("SpinButton", { box: [1700, 60, 160, 160], button: true, act: () => {
  if (busy || world.deaf) return;
  spins.push(world.stakes[world.at]);
  const n = spins.length, cost = Number(world.stakes[world.at]), prize = world.wins[n - 1] || 0, long = world.long === n ? 60000 : world.slow || 0;
  if (world.long === n) for (let k = 1; k < 12; k++) later(k * 5000, () => { win.label.string = money(k / 10); });  // 免費遊戲：贏分一直在加
  busy = true;
  if (!world.quiet) keys.forEach((item) => { item.key.interactable = false; });
  win.label.string = "0.00";
  if (!world.once) later(120, () => { world.balance -= cost; balance.label.string = money(world.balance); });
  later(2000 + long, () => {
    if (world.once) world.balance -= cost;
    world.balance += prize;
    balance.label.string = money(world.balance);
    win.label.string = money(prize);
    orderNo.label.string = "R" + (++record);
    if (world.copy) { numberBox.active = true; numberBox.children[0].label.string = orderNo.label.string; }
    if (world.counting === n) for (let k = 0; k <= 8; k++) later(k * 700, () => { win.label.string = money(prize * k / 8); });  // 贏分慢慢加上去，按鈕早就可以按
    if (world.cycling === n) for (let k = 0; k <= 60; k++) later(k * 1000, () => { if (spins.length === n) win.label.string = money(k % 2 ? prize : 1); });
  });
  later(2600 + long, () => {
    if (world.stuck === n) return;
    busy = false;
    keys.forEach((item) => { item.key.interactable = true; });
    if (world.popup === n) popup.active = true;
  });
  if (world.late === n) later(5500, () => { world.balance += 5; balance.label.string = money(world.balance); });
} });
const move = (by) => () => {
  if (busy || popup.active) return;
  steps.push(by);
  let next = world.at + by * (world.jumpy === world.at ? 2 : 1);
  if (world.wrap) next = (next + world.stakes.length) % world.stakes.length;
  world.at = Math.max(0, Math.min(world.stakes.length - 1, next));
  stake.label.string = world.stakes[world.at];
};
const plus = new Item("PlusButton", { box: [1440, 60, 40, 40], button: true, act: move(1) });
const minus = new Item("MinusButton", { box: [1240, 60, 40, 40], button: true, act: move(-1) });
const menu = new Item("MenuButton", { box: [20, 20, 60, 60], button: true, act: () => {} });
const keys = [spin, plus, minus, menu];
const gift = new Item("GiftButton", { on: false, button: true, act: () => {} });
if (world.blink) (async () => { while (true) { await sleep(900); if (spins.length) gift.active = !gift.active; } })();
const popup = new Item("Popup", { on: false, children: [new Item("Text", { text: "連線異常" }), new Item("CloseButton", { button: true, act: () => {} })] });
// 有的遊戲第一注結算以後才有單號，旁邊多一個「複製」，之後一直都在
const numberBox = new Item("Order", { on: false, button: world.copy === "self", act: () => {}, children: [new Item("OrderID", { text: "" }), ...(world.copy === "self" ? [] : [new Item("CopyButton", { button: true, act: () => {} })])] });
const scene = new Item("Scene", { children: [new Item("Canvas", { children: [
  new Item("Bet", { children: [stake, plus, minus] }), new Item("Balance", { children: [balance] }), new Item("Win", { children: [win] }),
  orderNo, spin, menu, popup, gift, numberBox, new Item("Tip", { text: "看不見的字", opacity: 0 }), new Item("Off", { on: false, children: [new Item("Text", { text: "關著的字" })] }),
  new Item("Line", { text: "第一行" }), new Item("Line", { text: "第二行" }),
] })] });
const canvas = { width: 3600, height: 1800, getBoundingClientRect: () => ({ left: 0, top: 0, right: 1800, bottom: 900, width: 1800, height: 900 }) };
const camera = { enabled: true, cullingMask: -1, getWorldToScreenPoint: (p) => ({ x: p.x, y: p.y }) };
const cc = { director: { getScene: () => scene }, game: { canvas }, v2: (x, y) => ({ x, y }), ENGINE_VERSION: V3 ? "3.8.8" : "2.4.6",
  view: { getVisibleSize: () => ({ width: 1920, height: 1080 }), getViewportRect: () => ({ x: 200, y: 0, width: 3200, height: 1800 }) }, Camera: V3 ? undefined : { main: camera, cameras: [camera] } };
const inFrame = side({ cc: world.plain ? undefined : cc, document: { querySelector: () => canvas, body: { get innerText() { return world.page || ""; } } }, get window() { return this; }, innerWidth: 1800, innerHeight: 900 });
const marks = [], framed = [], thick = [];  // 現在畫面上的框；拍的時候框在哪裡、線多粗
const top_ = { innerWidth: 2000, innerHeight: 1000, document: {
  createElement: () => ({ style: {}, remove() { marks.splice(marks.indexOf(this), 1); } }), documentElement: { appendChild: (mark) => marks.push(mark) },
  querySelectorAll: () => [...marks] } };
const inPage = side(top_);
let gone = false;
const alive = () => { if (gone) throw new Error("Target page, context or browser has been closed"); };
const main_ = { url: () => "https://dev-demo.example.com/play", evaluate: inPage };
const frame = { url: () => "https://game-a.example.com/slot?login=ONLYINURL", evaluate: async (...a) => { alive(); return inFrame(...a); },
  frameElement: async () => ({ boundingBox: async () => ({ x: 100, y: 50, width: 1800, height: 900 }) }) };
let hand = [0, 0];
const covers = [popup], more = [];  // 蓋在上面的視窗；主畫面上別的按鈕
const hit = () => {  // 滑鼠現在指到哪個按鈕：用頁面的位置倒算回遊戲的座標
  const x = (hand[0] - 100 - 100) / 1600 * 1920, y = (900 - (hand[1] - 50)) / 900 * 1080;
  const cover = covers.find((one) => one.active), buttons = cover ? cover.children.filter((one) => one.active && one.act) : [...keys, ...more];
  return buttons.find(({ box: [left, bottom, wide, high] }) => x >= left && x <= left + wide && y >= bottom && y <= bottom + high);
};
const mouse = { move: async (x, y) => { hand = [x, y]; }, down: async () => {}, up: async () => { alive(); const item = hit(); if (item) press(item); } };
const page = { context: () => context, frames: () => [main_, frame], mainFrame: () => main_, url: main_.url, evaluate: inPage, mouse,
  touchscreen: { tap: async (x, y) => { hand = [x, y]; tapped.push([Math.round(x), Math.round(y)]); press(hit()); } },
  bringToFront: async () => { events.push("front"); }, waitForTimeout: async (ms) => { alive(); await sleep(ms); alive(); },
  screenshot: async ({ path, clip, fullPage, type } = {}) => { alive(); if (clip || fullPage) throw new Error("看畫面只截整個視窗"); if (world.torn) throw new Error("拍不到"); await sleep(80);
    if (type === "png") thick.push(...marks.map((mark) => Number(mark.style.cssText.match(/border:(\d+)px solid #FF0000/)[1])));
    if (type === "png") framed.push(marks.map((mark) => mark.style.cssText.match(/(left|top|width|height):\d+/g).map((each) => Number(each.split(":")[1]))));
    if (path) shots.push(path + (marks.length ? " +" + marks.length : "")); events.push(path ? path.split("/").pop() : "picture"); return Buffer.from(stake.label.string + "|" + balance.label.string); } };
const tapped = [];
const A = { url: "game-a.example.com", stake: "Canvas/Bet/Value", balance: "Canvas/Balance/Value", win: "Canvas/Win/Value", record: "Canvas/OrderID",
  spin: "Canvas/SpinButton", plus: "Canvas/Bet/PlusButton", minus: "Canvas/Bet/MinusButton" };
const DIR = "C:/run/evidence";
const ready = async (game = A) => { await load(page); await context.kit.check(page, game, DIR); await context.kit.stakes(page); shots.length = events.length = 0; tabs.sheets = []; return context.kit; };
const drawn = () => tabs.sheets.flat().map((row) => [row.text, ...row.cuts.map((cut) => Buffer.from(cut.jpeg, "base64").toString())]);
"""


@unittest.skipUnless(shutil.which("node"), "node not installed")
class KitCase(unittest.TestCase):
    PAGE = ""

    def run_js(self, code, **settings):
        script = "globalThis.SET = " + json.dumps(settings) + ";" + WORLD + self.PAGE + "main(async () => {" + code + "});"
        r = subprocess.run(["node", "-e", script, KIT], capture_output=True, timeout=60)
        self.assertEqual(r.returncode, 0, r.stderr.decode("utf-8", "replace"))
        return json.loads(r.stdout.decode("utf-8").strip().splitlines()[-1])


class Scan(KitCase):
    PAGE = GAME

    def test_lists_the_words_and_buttons_with_their_place_on_the_page(self):
        got = self.run_js('await load(page); show(await context.kit.scan(page, "game-a.example.com"));')
        self.assertIn(["Canvas/Balance/Value", "1,000.00", 533, 883], got["texts"])
        self.assertIn(["Canvas/Win/Value", "0.00", 950, 883], got["texts"])  # 顏色這類標記不算字
        self.assertIn(["Canvas/SpinButton", True, 1683, 833], got["buttons"])
        self.assertEqual([row[0] for row in got["texts"] if row[0].startswith("Canvas/Line")], ["Canvas/Line", "Canvas/Line#1"])  # 同名的分得出來

    def test_what_is_not_on_the_screen_is_not_listed(self):
        got = self.run_js('await load(page); show(await context.kit.scan(page, "game-a.example.com"));')
        self.assertEqual([row for row in got["texts"] if row[1] in ("看不見的字", "關著的字", "連線異常")], [])

    def test_looks_for_one_word(self):
        got = self.run_js('await load(page); show(await context.kit.scan(page, "game-a.example.com", "Balance"));')
        self.assertEqual([row[0] for row in got["texts"]], ["Canvas/Balance/Value"])
        self.assertEqual(got["buttons"], [])

    def test_the_address_is_never_returned(self):
        self.assertNotIn("ONLYINURL", json.dumps(self.run_js('await load(page); show(await context.kit.scan(page, "game-a.example.com"));')))

    def test_another_page_and_a_game_it_cannot_read_are_said(self):
        self.assertIn("不是這款遊戲", self.run_js('await load(page); show(await refused(() => context.kit.scan(page, "game-b.example.com")));'))
        self.assertIn("讀不到", self.run_js('await load(page); show(await refused(() => context.kit.scan(page, "game-a.example.com")));', plain=True))


class Check(KitCase):
    PAGE = GAME

    def test_reads_the_numbers_and_marks_every_place_in_one_picture(self):
        got = self.run_js('await load(page); const r = await context.kit.check(page, A, DIR); show({ r, shots, left: marks.length, spins, steps });')
        self.assertEqual(got["r"]["read"], {"stake": "0.20", "balance": "1,000.00", "win": "0.00", "record": "R100"})
        self.assertEqual(got["r"]["points"], {"spin": [1683, 833], "plus": [1417, 883], "minus": [1250, 883]})
        self.assertEqual(got["shots"], ["C:/run/evidence/look.jpg +6"])  # 三個圈、三個框，拍完就拿掉
        self.assertEqual([got["left"], got["spins"], got["steps"]], [0, [], []])

    def test_an_engine_that_only_gives_the_middle_point(self):
        got = self.run_js("await load(page); show(await context.kit.check(page, A, DIR));", engine=3)
        self.assertEqual(got["points"], {"spin": [1683, 833], "plus": [1417, 883], "minus": [1250, 883]})
        self.assertEqual(got["read"]["balance"], "1,000.00")

    def test_words_that_start_from_the_left(self):
        for engine in (2, 3):  # 錨點在左邊：位置不是中心點，要用大小算
            with self.subTest(engine=engine):
                got = self.run_js("await load(page); const r = await context.kit.check(page, A, DIR); show({ r, now: await context.kit.scan(page, A.url) });", engine=engine, anchor=0)
                self.assertEqual(got["r"]["points"], {"spin": [1683, 833], "plus": [1417, 883], "minus": [1250, 883]})
                self.assertIn(["Canvas/Balance/Value", "1,000.00", 533, 883], got["now"]["texts"])

    def test_a_place_that_is_not_there_is_named(self):
        got = self.run_js('await load(page); show(await refused(() => context.kit.check(page, { ...A, plus: "Canvas/Bet/AddButton" }, DIR)));')
        self.assertIn("plus（Canvas/Bet/AddButton）", got)
        self.assertIn("balance", self.run_js("await load(page); const { balance: _, ...less } = A; show(await refused(() => context.kit.check(page, less, DIR)));"))

    def test_a_win_that_is_not_shown_yet_is_listed_and_not_refused(self):
        got = self.run_js('await load(page); show(await context.kit.check(page, { ...A, win: "Canvas/Off/Text" }, DIR));')
        self.assertEqual(got["missing"], ["win（Canvas/Off/Text）"])
        self.assertEqual(self.run_js("await load(page); show(await context.kit.check(page, A, DIR));")["missing"], [])

    def test_a_game_with_its_own_way_to_read(self):
        code = """
          const own = { url: A.url, spin: [1683, 833], plus: [1417, 883], minus: [1250, 883], area: [500, 800, 900, 120],
            read: () => { const all = window.cc.director.getScene().children[0].children; return { stake: all[0].children[0]._components[0].string, balance: all[1].children[0]._components[0].string, keys: [] }; } };
          await load(page); const kit = context.kit, first = await kit.check(page, own, DIR);
          await kit.stakes(page); const r = await kit.bets(page, { first: "g1-b1", stakes: "all" });
          show({ first, r, spins, say: await refused(() => kit.check(page, { ...own, area: undefined }, DIR)) });
        """
        got = self.run_js(code, wins=[0.5])
        self.assertEqual(got["first"]["read"], {"stake": "0.20", "balance": "1,000.00"})
        self.assertEqual([len(got["spins"]), got["r"]["problem"], got["r"]["done"][0]["after"][1][1]], [5, None, "1,000.30"])
        self.assertIn("area", got["say"])

    def test_a_place_that_has_no_number_is_named(self):
        self.assertIn("stake", self.run_js('await load(page); show(await refused(() => context.kit.check(page, { ...A, stake: "Canvas/Line" }, DIR)));'))


class Mark(KitCase):
    """登記 Bug 的圖：加好紅框、存成 png、把框拿掉，一次做完。"""

    PAGE = GAME
    BOXES = "[[120, 340, 400, 90], [5, 6, 70, 80]]"
    MARK = 'await load(page); const file = await refused2(() => context.kit.mark(page, %s, %s, { dir: DIR%s })); show({ file, shots, framed, drawn: tabs.map((tab) => tab.drawn), taken: tabs.taken || [], opened, left: marks.length, open: tabs.filter((tab) => !tab.closed).length, last: events.at(-1) });'
    HELP = "const refused2 = async (work) => { try { return await work(); } catch (error) { return error.message; } }; "

    def mark(self, name='"g1-name"', boxes=BOXES, more="", **settings):
        return self.run_js(self.HELP + self.MARK % (name, boxes, more), **settings)

    def test_on_the_screen(self):
        got = self.mark()
        self.assertEqual([got["file"], got["shots"]], ["evidence/g1-name.png", ["C:/run/evidence/g1-name.png +2"]])
        self.assertEqual(got["framed"], [[[120, 340, 400, 90], [5, 6, 70, 80]]])
        self.assertEqual([got["left"], got["taken"]], [0, []])  # 框拿掉了，沒有另外開分頁

    def test_on_a_picture_taken_before(self):
        """畫面已經過去了，只剩暫存檔：框在那一張上，大小跟那一張一樣。"""
        got = self.mark(more=', from: "look-2.jpg"')
        self.assertEqual([got["file"], got["shots"], got["opened"]], ["evidence/g1-name.png", ["C:/run/evidence/g1-name.png"], ["C:/run/evidence/look-2.jpg"]])
        self.assertEqual(got["drawn"][0][0]["marks"], [[120, 340, 400, 90], [5, 6, 70, 80]])
        self.assertEqual(got["taken"], [{"fullPage": True, "clip": {"x": 0, "y": 0, "width": 1960, "height": 2400}}])
        self.assertEqual([got["open"], got["last"], got["left"]], [0, "front", 0])
        self.assertEqual(self.mark(more=', from: "evidence/look-2.jpg"')["opened"], ["C:/run/evidence/look-2.jpg"])

    def test_the_lines_in_the_document_can_be_copied(self):
        """bugs.md「紅框」寫的兩行照抄就能用；框線的粗細跟 mark_image.py 畫在同樣大小的圖上的相同。"""
        with open(os.path.join(ROOT, ".claude", "skills", "test-checklist", "bugs.md"), encoding="utf-8") as f:
            lines = re.findall(r"```js\n(.*?)```", f.read(), re.DOTALL)
        self.assertEqual(["from:" in line for line in lines], [False, True])
        same = mark_image.Image.__new__(mark_image.Image)
        same.width, same.height = 2000, 1000
        for line in lines:
            with self.subTest(line):
                got = self.run_js("await load(page); const file = await (" + line.replace("<S>", "C:/run").strip() + ")(page); show({ file, shots, framed, thick, opened, left: marks.length });")
                self.assertEqual([got["file"], [name.split(" ")[0] for name in got["shots"]], got["left"]], ["evidence/bug-g1-spin.png", ["C:/run/evidence/bug-g1-spin.png"], 0])
                self.assertEqual([got["framed"], got["thick"]] if got["framed"] else got["opened"], [[[[120, 340, 400, 90]]], [same.line]] if got["framed"] else ["C:/run/evidence/look-1.jpg"])

    def test_nothing_is_left_behind_when_the_picture_fails(self):
        for more in ("", ', from: "look-2.jpg"'):
            with self.subTest(more):
                got = self.mark(more=more, torn=True)
                self.assertEqual([got["file"], got["left"], got["open"], got["shots"]], ["拍不到", 0, 0, []])

    def test_what_cannot_be_framed_is_refused(self):
        for say, given in {
            "暫存檔名": {"name": '"look-3"'},
            "沒有寫要框哪裡": {"boxes": "[]"},
            "左、上、寬、高": {"boxes": "[120, 340, 400, 90]"},
            "超出圖片.*2000×1000": {"boxes": "[[1900, 20, 200, 40]]"},
            "超出圖片.*1960×2400": {"boxes": "[[10, 2390, 20, 40]]", "more": ', from: "look-2.jpg"'},
        }.items():
            with self.subTest(say):
                got = self.mark(**given)
                self.assertRegex(got["file"], say)
                self.assertEqual([got["shots"], got["left"], got["open"]], [[], 0, 0])


class Stakes(KitCase):
    PAGE = GAME
    WALK = "await load(page); await context.kit.check(page, A, DIR); shots.length = 0; const r = await context.kit.stakes(page); show({ r, spins, shots, sheets: tabs.sheets, closed: tabs.every((tab) => tab.closed), at: stake.label.string });"

    def test_the_picture_ends_where_the_rows_end(self):  # 手機畫面的分頁很長，下面全是空白
        got = self.run_js("await load(page); await context.kit.check(page, A, DIR); await context.kit.stakes(page); show(tabs.taken);")
        self.assertEqual(got, [{"fullPage": True, "clip": {"x": 0, "y": 0, "width": 409, "height": 160}}])  # 最寬的到 400.5，5 列到 152，各留 8

    def test_walks_every_stake_and_stops_at_the_highest(self):
        got = self.run_js(self.WALK, at=2)
        self.assertEqual(got["r"]["done"], ["0.20", "0.40", "0.60", "1.00", "2.00"])
        self.assertEqual([got["r"]["finished"], got["r"]["problem"], got["spins"]], [True, None, []])  # 只調投注額，沒有下注
        self.assertIn("停在最高的", got["r"]["note"])

    def test_the_jump_from_the_highest_to_the_lowest_is_not_taken_for_a_new_stake(self):
        got = self.run_js(self.WALK, at=2, wrap=True)
        self.assertEqual(got["r"]["done"], ["0.20", "0.40", "0.60", "1.00", "2.00"])
        self.assertIn("跳回最低的", got["r"]["note"])

    def test_every_notch_is_shown_in_one_picture(self):
        got = self.run_js(self.WALK)
        self.assertEqual(got["r"]["look"], ["evidence/look-1.jpg"])
        rows = got["sheets"][0]
        self.assertEqual([row["text"] for row in rows], ["0.20", "0.40", "0.60", "1.00", "2.00"])
        seen = self.run_js(self.WALK.replace("sheets: tabs.sheets", 'sheets: tabs.sheets[0].map((row) => Buffer.from(row.cuts[0].jpeg, "base64").toString().split("|")[0])'))
        self.assertEqual(seen["sheets"], [row["text"] for row in rows])  # 每一格拍的是那一格的畫面
        self.assertTrue(got["closed"])

    def test_a_list_that_is_too_long_is_said_to_be_cut(self):
        got = self.run_js(self.WALK, stakes=[f"{n}.00" for n in range(1, 201)])
        self.assertIn("沒有走完", got["r"]["problem"])

    def test_buttons_that_do_nothing_are_not_a_list_of_one(self):
        got = self.run_js("plus.act = minus.act = () => {}; " + self.WALK)
        self.assertIn("沒有變", got["r"]["problem"])

    def test_a_notch_that_was_skipped_is_noticed(self):
        got = self.run_js(self.WALK, jumpy=1)  # 往上走少看到一種；往下再走一次就會發現
        self.assertIn("不一樣", got["r"]["problem"])
        self.assertEqual(got["r"]["done"], [])

    def test_the_places_must_be_checked_first(self):
        self.assertIn("check", self.run_js("await load(page); show(await refused(() => context.kit.stakes(page)));"))


# 主畫面以外的樣子：開始的畫面、選單打開的投注紀錄、購買免費遊戲的視窗、轉完以後要點一下才會關的大獎畫面
SCREENS = GAME + r"""
const times = {};
const close = (what) => new Item("CloseButton", { box: [1500, 900, 60, 60], button: true, act: () => { what().active = false; } });
const title = new Item("Title", { on: false, children: [new Item("StartButton", { on: !world.loading, box: [860, 200, 200, 80], button: true, act: () => { title.active = false; } })] });
const history = new Item("History", { on: false, children: [new Item("Row", { text: "R100 0.20" }), close(() => history)] });
const freeLeft = new Item("Left", { text: "" }), free_ = new Item("Free", { on: false, children: [freeLeft] });
const big = new Item("BigWin", { on: false, children: [new Item("Light", { box: [0, 0, 1920, 1080], act: () => { times.tap = clock; big.active = false; world.balance += 30; balance.label.string = money(world.balance); keys.forEach((item) => { item.key.interactable = true; }); buy.active = true; } })] });
const pay = () => {
  shop.active = false; buy.active = false; world.balance -= 20; balance.label.string = money(world.balance); win.label.string = "0.00";
  keys.forEach((item) => { item.key.interactable = false; });
  free_.active = true;
  for (let k = 0; k <= 3; k++) later(k * 3000, () => { freeLeft.label.string = String(3 - k); win.label.string = money(k * 10); });
  later(10000, () => { free_.active = false; big.active = true; times.big = clock; if (world.early) { keys.forEach((item) => { item.key.interactable = true; }); buy.active = true; } });
};
const shop = new Item("Shop", { on: false, children: [new Item("Price", { text: "20.00" }), new Item("BuyNow", { box: [900, 300, 200, 80], button: true, act: pay }), close(() => shop)] });
const buy = new Item("BuyButton", { box: [500, 200, 150, 80], button: true, act: () => later(400, () => { shop.active = true; }) });
const top_bet = new Item("MaxBetButton", { box: [1100, 200, 80, 40], button: true, act: () => {} });
const twins = [0, 1].map((n) => new Item("TwinButton", { box: [200 + n * 200, 400, 80, 40], button: true, act: () => {} }));
const fee = new Item("FeeButton", { box: [700, 400, 80, 40], button: true, act: () => { world.balance -= 1; balance.label.string = money(world.balance); } });
menu.act = () => later(700, () => { history.active = true; });
const debug = new Item("Debug", { on: Boolean(world.debug), children: [new Item("Text", { text: "load asset: a" })] });
if (world.debug) later(world.debug, () => { debug.active = false; world.page = "";});
scene.children[0].children.push(debug, title, history, free_, big, shop, buy, top_bet, ...twins.map((one, n) => new Item("Side" + n, { children: [one] })), fee);
covers.unshift(title, history, shop, big); more.push(buy, top_bet, ...twins, fee);
title.active = Boolean(world.loading); if (world.loading) later(world.loading, () => { title.children[0].active = true; });
const HERE = { url: A.url, dir: DIR, area: [700, 50, 500, 900] };
const did = (r) => r.done.map(({ n, press, read }) => [n, press && press.path, read]);
const real = () => events.filter((name) => /^[A-Z]/.test(name));
"""


class Steps(KitCase):
    PAGE = SCREENS

    def test_a_list_of_steps_is_done_in_one_call(self):
        got = self.run_js("""await load(page); const r = await context.kit.steps(page, [
          { press: "StartButton", until: "SpinButton", look: "g1-main" }, { press: "MenuButton", until: "History", read: ["History/Row"], look: "g1-history" },
          { press: "History/CloseButton", gone: "History", look: true } ], HERE); show({ r, did: did(r), real: real(), shots, drawn: drawn() });""", loading=5000)
        self.assertEqual([got["r"]["finished"], got["r"]["problem"]], [True, None])
        self.assertEqual(got["real"], ["StartButton", "MenuButton", "CloseButton"])  # 等到看得到才按，每一個只按一次
        self.assertEqual(got["did"], [[1, "Canvas/Title/StartButton", None], [2, "Canvas/MenuButton", {"History/Row": "R100 0.20"}], [3, "Canvas/History/CloseButton", None]])
        self.assertEqual(got["shots"], ["C:/run/evidence/g1-main.jpg", "C:/run/evidence/g1-history.jpg", "C:/run/evidence/look-1.jpg"])
        self.assertEqual([row[0] for row in got["drawn"]], ["1 g1-main", "2 g1-history", "3"])  # 拼在一張，看一次就好
        self.assertEqual(got["r"]["look"], ["evidence/look-1.jpg"])

    def test_pictures_as_wide_as_the_window_are_not_put_together(self):  # 拼在一起字會太小
        got = self.run_js('await load(page); show(await context.kit.steps(page, [{ look: "g1-main" }, { look: true }], { url: A.url, dir: DIR }));')
        self.assertEqual(got["look"], ["evidence/g1-main.jpg", "evidence/look-2.jpg"])

    def test_something_that_never_comes_stops_the_rest(self):
        got = self.run_js("""await load(page); const r = await context.kit.steps(page, [
          { press: "MenuButton", until: "Settings", limit: 5 }, { press: "BuyButton" } ], HERE); show({ r, real: real(), shots });""")
        self.assertIn("第 1 步", got["r"]["problem"])
        self.assertIn("Settings", got["r"]["problem"])
        self.assertEqual([got["real"], got["r"]["left"]], [["MenuButton"], 2])  # 停下來的那一步也還沒做完
        self.assertIn("evidence/look.jpg", got["r"]["look"])  # 停下來那時候的畫面

    def test_the_spin_and_the_highest_stake_are_never_pressed(self):  # 下注只用 bets
        for what in ('"SpinButton"', "[1683, 833]", '"MaxBetButton"'):
            with self.subTest(what=what):
                got = self.run_js("const kit = await ready(); const say = await refused(async () => { const r = await kit.steps(page, [{ press: 'MenuButton' }, { press: " + what + " }], HERE); throw new Error(r.problem); }); show({ say, spins, real: real() });")
                self.assertEqual(got["spins"], [])
                self.assertNotIn("SpinButton", got["real"])
                self.assertNotIn("MaxBetButton", got["real"])
                self.assertIn("不能按", got["say"])
                self.assertEqual(got["real"], ["MenuButton"] if what.startswith("[") else [])  # 看名稱就知道不能按的，前面的也不做

    def test_a_list_that_cannot_be_done_is_refused_before_anything_is_pressed(self):
        for steps, word in (('[{ press: "MenuButton" }, { press: "SpinButton" }]', "不能按"), ('[{ press: "MenuButton" }, { pres: "BuyButton" }]', "pres"), ('[{ press: "BuyButton", bet: "g1-buy1" }]', "check"), ('[{ press: "MenuButton" }, { rest: "g1-buy9" }]', "check")):
            with self.subTest(steps=steps):
                got = self.run_js("await load(page); show({ say: await refused(() => context.kit.steps(page, " + steps + ", HERE)), real: real() });")
                self.assertIn(word, got["say"])
                self.assertEqual(got["real"], [])
        self.assertIn("g1-buy9 沒有買過", self.run_js('const kit = await ready(); show(await refused(() => kit.steps(page, [{ rest: "g1-buy9" }], HERE)));'))

    def test_a_button_that_is_still_moving_or_cannot_be_pressed_yet_is_waited_for(self):
        slide = """const from = clock, shift = () => Math.max(0, 600 - (clock - from) / 5); buy.convertToWorldSpaceAR = (p) => ({ x: 575 + shift() + p.x, y: 240 + p.y }); """
        lock = "buy.key.interactable = false; later(4000, () => { buy.key.interactable = true; }); "
        for before in (slide, lock):
            with self.subTest(before=before):
                got = self.run_js("await load(page); " + before + 'const r = await context.kit.steps(page, [{ press: "BuyButton", until: "Shop" }], HERE); show({ r, real: real() });')
                self.assertEqual([got["r"]["problem"], got["real"]], [None, ["BuyButton"]])
        got = self.run_js("await load(page); buy.key.interactable = false; " + 'const r = await context.kit.steps(page, [{ press: "BuyButton", limit: 3 }], HERE); show({ r, real: real() });')
        self.assertIn("不能按", got["r"]["problem"])
        self.assertEqual(got["real"], [])

    def test_two_with_the_same_name_are_not_guessed(self):
        got = self.run_js('await load(page); const r = await context.kit.steps(page, [{ press: "TwinButton", limit: 2 }], HERE); show({ r, real: real() });')
        self.assertIn("有 2 個", got["r"]["problem"])
        self.assertEqual(got["real"], [])
        self.assertEqual(self.run_js('await load(page); await context.kit.steps(page, [{ press: "Side1/TwinButton" }], HERE); show(real());'), ["TwinButton"])

    def test_money_that_was_taken_without_saying_so_stops_it(self):
        got = self.run_js('const kit = await ready(); const r = await kit.steps(page, [{ press: "FeeButton", wait: 500 }, { press: "MenuButton" }], HERE); show({ r, real: real() });')
        self.assertIn("餘額變少", got["r"]["problem"])
        self.assertEqual(got["real"], ["FeeButton"])

    def test_a_step_that_is_only_sometimes_needed(self):
        got = self.run_js('await load(page); const r = await context.kit.steps(page, [{ if: "StartButton", press: "StartButton" }, { press: "MenuButton", until: "History" }], HERE); show({ r, real: real() });')
        self.assertEqual([got["r"]["problem"], got["real"], got["r"]["done"][0]["skipped"]], [None, ["MenuButton"], True])

    BUY = """const kit = await ready(); const list = [{ press: "BuyButton", until: "Shop", read: ["Price"], look: "g1-shop" },
      { press: "BuyNow", bet: "g1-buy1", until: "Free" }, { until: ["Free/Left", "1"] }, { rest: "g1-buy1", look: true }], more_ = { ...HERE, tap: [["BigWin", [900, 300]]], wait: 400 }; """

    def test_a_purchase_is_pressed_once_and_followed_to_the_end(self):
        got = self.run_js(self.BUY + "const r = await kit.steps(page, list, more_); show({ r, real: real(), shots });")
        self.assertEqual([got["r"]["finished"], got["r"]["problem"]], [True, None])
        self.assertEqual(got["real"], ["BuyButton", "BuyNow", "Light"])  # 大獎畫面等它跑完才點一下
        one = got["r"]["bets"]["g1-buy1"]
        self.assertEqual([one["before"], one["win"], [row[1] for row in one["after"]]], ["1,000.00", "30.00", ["1,010.00", "1,010.00"]])
        self.assertEqual([one["line"][0][1:], one["line"][-1][1:]], [["980.00", "0.00"], ["1,010.00", "30.00"]])  # 先扣價格，最後加總贏分
        self.assertNotIn("C:/run/evidence/g1-buy1-0.jpg", got["shots"])  # 沒有問題的不存圖
        self.assertRegex(one["at"], r"^\d{4}-\d\d-\d\d \d\d:\d\d:\d\d$")

    def test_the_pictures_of_a_purchase_can_be_kept_afterwards(self):
        got = self.run_js(self.BUY + 'await kit.steps(page, list, more_); shots.length = 0; tabs.sheets = []; show({ files: await kit.keep(page, ["g1-buy1"]), shots, drawn: drawn() });')
        self.assertEqual(got["files"], ["evidence/g1-buy1-0.png", "evidence/g1-buy1-1.png"])
        self.assertEqual([row[1].split("|")[1] for row in got["drawn"]], ["1,000.00", "1,010.00"])  # 按以前、結算後

    def test_the_big_picture_is_left_to_finish_and_nothing_is_over_while_it_is_there(self):
        got = self.run_js(self.BUY + "const r = await kit.steps(page, list, more_); show({ r, times });", early=True)
        self.assertGreaterEqual(got["times"]["tap"] - got["times"]["big"], 6000)
        self.assertEqual([row[1] for row in got["r"]["bets"]["g1-buy1"]["after"]], ["1,010.00", "1,010.00"])  # 按鈕早就恢復了，錢是點掉以後才加的

    def test_the_same_purchase_is_never_pressed_twice(self):
        got = self.run_js(self.BUY + "await kit.steps(page, list, more_); const before = real().length; show({ say: await refused(() => kit.steps(page, list, more_)), before, now: real().length });")
        self.assertIn("已經按過一次", got["say"])
        self.assertEqual(got["before"], got["now"])

    def test_a_step_of_its_own_may_go_to_another_tab(self):
        got = self.run_js("""await load(page); const other = { ...page, name: "other", isClosed: () => false }; const seen = [];
          const r = await context.kit.steps(page, [async (tab) => { seen.push(tab === page); return other; }, async (tab) => { seen.push(tab === other); return { wallet: "12.00" }; }, { press: "MenuButton", until: "History" }], HERE);
          show({ seen, r });""")
        self.assertEqual([got["seen"], got["r"]["problem"], got["r"]["done"][1]["got"]], [[True, True], None, {"wallet": "12.00"}])

    def test_the_tab_of_the_game_may_close_on_the_way(self):  # 離開遊戲以後，遊戲的分頁會自己關掉
        got = self.run_js("""await load(page); const lobby = { ...page, isClosed: () => false, waitForTimeout: sleep, screenshot: async () => Buffer.from("lobby") }; context.pages = () => [lobby];
          const r = await context.kit.steps(page, [{ look: true }, async (tab) => { await tab.waitForTimeout(3000); gone = true; page.isClosed = () => true; return lobby; }, async (tab) => { await tab.waitForTimeout(3000); return "站點錢包 12.00"; }], HERE);
          show({ r });""")
        self.assertEqual([got["r"]["finished"], got["r"]["problem"], got["r"]["done"][2]["got"]], [True, None, "站點錢包 12.00"])

    FILM = """await load(page); %s const r = await context.kit.steps(page, [{ %s, film: "g1-load" }, { press: "StartButton", until: "SpinButton" }], { ...HERE, wait: 400 });
      show({ r, real: real(), film: (tabs.sheets || []).map((rows) => rows.map((row) => [Number(row.text), row.zoom, row.cuts[0].boxes[0]])) });"""

    def test_the_loading_screen_is_filmed_from_its_first_moment(self):  # 只出現一兩秒的字，進遊戲以後才拍就看不到
        for wait in ('until: "StartButton"', "wait: 5500"):  # 讀不到畫面的遊戲，寫等多久
            with self.subTest(wait=wait):
                got = self.run_js(self.FILM % ("", wait), loading=5000, debug=1500, page="Loading\n10%")
                self.assertEqual([got["r"]["problem"], got["real"]], [None, ["StartButton"]])
                times = [row[0] for sheet in got["film"] for row in sheet]
                self.assertTrue(times[0] < 300 and times[-1] > 4000 and all(b - a >= 500 for a, b in zip(times, times[1:])), times)
                self.assertEqual([len(sheet) for sheet in got["film"]][0], 8)  # 一張圖最多 8 格，字才看得清楚
                self.assertEqual(got["film"][0][0][1:], [1, [700, 50, 500, 900]])
                self.assertEqual(got["r"]["look"], [f"evidence/g1-load-{n + 1}.jpg" for n in range(len(got["film"]))])
                words = got["r"]["words"]["g1-load"]
                self.assertEqual([[text for at, text in words if at < 300].count(one) for one in ("load asset: a", "Loading", "10%")], [1, 1, 1])
                self.assertEqual(len(words), len({text for _, text in words}))  # 同樣的字只記第一次

    def test_the_whole_window_is_filmed_when_no_place_is_given(self):
        got = self.run_js('await load(page); const r = await context.kit.steps(page, [{ wait: 900, film: "g1-load" }, { wait: 3000 }], { url: A.url, dir: DIR }); show({ ms: r.done.map((one) => one.ms), film: tabs.sheets.map((rows) => rows.map((row) => [row.zoom, row.cuts[0].boxes[0]])) });')
        self.assertEqual(got["film"], [[[860 / 2000, [0, 0, 2000, 1000]]] * 2])  # 兩張並排剛好一個畫面寬
        self.assertTrue(900 <= got["ms"][0] < 1200 and got["ms"][1] == 3000, got["ms"])

    def test_the_film_is_kept_when_the_game_never_opens(self):
        got = self.run_js(self.FILM % ("", 'until: "Never", limit: 90'), debug=1500)
        self.assertIn("第 1 步", got["r"]["problem"])
        times = [row[0] for sheet in got["film"] for row in sheet]
        self.assertEqual([len(times), got["real"]], [24, []])
        self.assertGreater(times[-1], 25000)  # 前面拍得密，後面拍得疏
        self.assertIn("evidence/g1-load-1.jpg", got["r"]["look"])
        self.assertIn("load asset: a", [text for _, text in got["r"]["words"]["g1-load"]])

    def test_a_loading_film_that_fails_does_not_stop_the_steps(self):
        got = self.run_js(self.FILM % ('page.screenshot = async () => { throw new Error("拍不到"); };', 'until: "StartButton"'), loading=3000)
        self.assertEqual([got["r"]["problem"], got["real"], got["film"], got["r"]["look"]], [None, ["StartButton"], [], []])

    def test_a_film_only_to_look_at_needs_no_name(self):
        got = self.run_js('await load(page); const r = await context.kit.steps(page, [{ look: true }, { wait: 900, film: true }, { wait: 900, film: true }], HERE); show({ look: r.look, words: Object.keys(r.words) });')
        self.assertEqual(got, {"look": ["evidence/look-1.jpg", "evidence/film-2-1.jpg", "evidence/film-3-1.jpg"], "words": ["film-2", "film-3"]})  # 第幾步的

    def test_what_a_film_is_called_is_a_name_or_nothing(self):
        for name in ("1", "[0, 0, 9, 9]"):
            got = self.run_js("await load(page); show({ say: await refused(() => context.kit.steps(page, [{ press: 'MenuButton', film: " + name + " }], HERE)), real: real() });")
            self.assertEqual(got["real"], [])
            self.assertIn("film 寫 true", got["say"])

    def test_one_way_to_write_all_the_games_of_a_provider(self):  # 每一款只有前面不同
        code = """const every = { url: A.url, stake: "*/Bet/Value", balance: "*/Balance/Value", win: "*/Win/Value", record: "*/Order/OrderID", spin: "*/SpinButton", plus: "*/PlusButton", minus: "*/MinusButton" };
          const kit = await ready(every), r = await kit.bets(page, { first: "g1-b1", stakes: ["0.20", "2.00"] }); show({ r, spins });"""
        got = self.run_js(code, wins=[0.5], copy=True)
        self.assertEqual([got["spins"], got["r"]["problem"], got["r"]["done"][0]["record"]], [["0.20", "2.00"], None, "R101"])
        self.assertIn("有 2 個", self.run_js('await load(page); show(await refused(() => context.kit.check(page, { ...A, plus: "*/TwinButton" }, DIR)));'))


class Bets(KitCase):
    PAGE = GAME
    ALL = 'const kit = await ready(); const r = await kit.bets(page, { first: "g1-b1", stakes: "all" }); show({ r, spins, shots, events, drawn: drawn(), at: stake.label.string });'

    def run_all(self, before="", **settings):
        """一次下完全部的投注額。before 是走完清單以後、下注以前先做的事。"""
        return self.run_js(self.ALL.replace("ready();", "ready();" + before, 1), **settings)

    def pressed(self, got):
        return got["events"].count("SpinButton")

    def test_every_stake_is_placed_in_one_call(self):
        got = self.run_all(wins=[0.5, 0, 0.6])
        self.assertEqual(got["spins"], ["0.20", "0.40", "0.60", "1.00", "2.00"])
        self.assertEqual([got["r"]["finished"], got["r"]["problem"], got["r"]["left"], got["r"]["skipped"]], [True, None, [], []])
        one = got["r"]["done"][0]
        self.assertEqual([one["name"], one["stake"], one["before"], one["win"], one["record"]], ["g1-b1", "0.20", "1,000.00", "0.50", "R101"])
        self.assertEqual([row[1:] for row in one["line"]], [["999.80", "0.00"], ["1,000.30", "0.50"]])  # 先扣款，再派彩
        self.assertLess(one["line"][0][0], 500)
        self.assertEqual([row[1] for row in one["after"]], ["1,000.30", "1,000.30"])  # 結算後讀兩次
        self.assertGreaterEqual(one["after"][1][0] - one["after"][0][0], 2000)
        self.assertRegex(one["at"], r"^\d{4}-\d\d-\d\d \d\d:\d\d:\d\d$")
        self.assertEqual([one["before"] for one in got["r"]["done"]], ["1,000.00", "1,000.30", "999.90", "999.90", "998.90"])

    def test_bets_leave_no_pictures_only_one_look_at_the_end(self):  # 數字讀畫面上的字，不用一注一注存圖
        got = self.run_all(wins=[0.5])
        self.assertEqual([got["shots"], got["r"]["look"], got["drawn"]], [["C:/run/evidence/look.jpg"], ["evidence/look.jpg"], []])

    KEEP = 'const kit = await ready(); %s await kit.bets(page, { first: "g1-b1", stakes: "all" }); shots.length = 0; const files = await kit.keep(page, %s); show({ files, shots, drawn: drawn(), open: tabs.filter((tab) => !tab.closed).length });'

    def test_the_pictures_of_a_bet_with_a_problem_can_be_kept(self):
        got = self.run_js(self.KEEP % ("", '["g1-b2", "g1-b5"]'), wins=[0.5])
        self.assertEqual(got["files"], [f"evidence/g1-b{n}-{k}.png" for n in (2, 5) for k in (0, 1)])  # 紅框工具只收 png
        self.assertEqual(got["shots"], ["C:/run/" + file for file in got["files"]])
        self.assertEqual([row[1] for row in got["drawn"]], ["0.40|1,000.30", "0.40|999.90", "2.00|998.30", "2.00|996.30"])  # 按之前、結算後
        self.assertEqual(got["open"], 0)

    def test_a_picture_that_is_not_there_is_said_and_nothing_is_kept(self):
        say = lambda names, before="": self.run_js(self.KEEP.replace("const files = await kit.keep(page, %s);", "const files = await refused(() => kit.keep(page, %s));") % (before, names))
        for names, word in (('["g1-b1", "g1-b9"]', "g1-b9 沒有圖"), ("[]", "沒有寫"), ('["../g1-b1"]', "沒有圖")):
            with self.subTest(names):
                got = say(names)
                self.assertIn(word, got["files"])
                self.assertEqual(got["shots"], [])
        got = say('["g1-b1"]', 'page.screenshot = async (a) => { if (!a.path) throw new Error("拍不到"); };')  # 拍不到不影響下注
        self.assertIn("g1-b1 沒有圖", got["files"])

    def test_only_the_newest_pictures_are_held(self):  # 不要把每一款遊戲的圖都留在記憶體
        got = self.run_js("""const kit = await ready(); for (let n = 1; n <= 61; n++) await kit.bets(page, { first: "g1-b" + n, stakes: ["0.20"] });
          show({ held: kit.shots.size, first: await refused(() => kit.keep(page, ["g1-b1"])), next: await kit.keep(page, ["g1-b2"]) });""")
        self.assertEqual([got["held"], got["next"]], [60, ["evidence/g1-b2-0.png", "evidence/g1-b2-1.png"]])
        self.assertIn("只留最近 60 注", got["first"])

    def test_the_game_comes_to_the_front_and_the_picture_comes_before_the_press(self):
        events = self.run_all()["events"]
        presses = [at for at, name in enumerate(events) if name == "SpinButton"]
        self.assertEqual(len(presses), 5)
        for at in presses:
            self.assertEqual([events[at - 2], events[at - 1], events[at + 1]], ["front", "picture", "picture"])

    def test_the_names_of_another_run_are_not_in_the_way(self):  # 同一個瀏覽器接著測別間：檔名在另一個資料夾，可以再從頭編
        got = self.run_js("""const kit = await ready(), one = { first: "g1-b1", stakes: ["0.20"] }, r = [await kit.bets(page, one)];
          await kit.check(page, A, "C:/run-2/evidence"); await kit.stakes(page); r.push(await kit.bets(page, one));
          await kit.check(page, A, DIR); await kit.stakes(page); show({ problems: r.map((one) => one.problem), say: await refused(() => kit.bets(page, one)), spins });""")
        self.assertEqual([got["problems"], got["spins"]], [[None, None], ["0.20", "0.20"]])
        self.assertIn("g1-b1 已經按過一次", got["say"])  # 回到原本的資料夾，一樣不能再按

    def test_the_same_stake_again_and_any_order(self):
        got = self.run_js('const kit = await ready(); const r = await kit.bets(page, { first: "g1-b7", stakes: ["2.00", "0.20", "0.20"] }); show({ r, spins });')
        self.assertEqual(got["spins"], ["2.00", "0.20", "0.20"])
        self.assertEqual([one["name"] for one in got["r"]["done"]], ["g1-b7", "g1-b8", "g1-b9"])

    def test_nothing_is_pressed_when_something_is_not_ready(self):
        refuse = lambda code: self.run_js("const say = []; const no = async (work) => say.push(await refused(work)); " + code + " show({ say, spins });")
        got = refuse("""
          await load(page); const kit = context.kit;
          await no(() => kit.bets(page, { first: "g1-b1", stakes: "all" }));
          await kit.check(page, A, DIR);
          await no(() => kit.bets(page, { first: "g1-b1", stakes: "all" }));
          await kit.stakes(page);
          await no(() => kit.bets(page, { first: "g1-b1", stakes: ["0.20", "5.00"] }));
          await no(() => kit.bets(page, { first: "g1", stakes: [] }));
          await no(() => kit.bets(page, { first: "g1-b", stakes: ["0.20"] }));
          context.checklistPressed.add(DIR + "/g1-b2");
          await no(() => kit.bets(page, { first: "g1-b1", stakes: "all" }));
          kit.game.url = "game-b.example.com";
          await no(() => kit.bets(page, { first: "g2-b1", stakes: "all" }));
        """)
        self.assertEqual(got["spins"], [])
        for said, words in zip(got["say"], ("check", "stakes", "5.00", "沒有寫", "first", "g1-b2", "不是這款遊戲"), strict=True):
            self.assertIn(words, said)

    def test_a_window_that_changed_size_must_be_checked_again(self):
        got = self.run_js('const kit = await ready(); top_.innerWidth = 1200; show({ say: await refused(() => kit.bets(page, { first: "g1-b1", stakes: "all" })), spins });')
        self.assertIn("check", got["say"])
        self.assertEqual(got["spins"], [])

    def test_a_stake_the_screen_does_not_show_is_not_placed(self):
        got = self.run_all("world.jumpy = 1;")
        self.assertEqual(got["spins"], ["0.20", "0.40"])
        self.assertIn("沒有照順序換：應該換到 0.60", got["r"]["problem"])
        self.assertEqual(got["r"]["left"], ["0.60", "1.00", "2.00"])

    # 拍第幾張圖的時候，畫面剛好變了。每一注按以前一張、結算後一張
    WHILE = 'const shoot = page.screenshot; let taken = 0; page.screenshot = async (a) => { const got = await shoot(a); if (++taken === %d) { %s } return got; };'

    def test_what_changes_just_before_the_press_stops_it(self):
        for change, why in (('stake.label.string = "2.00";', "投注額應該是 0.40，畫面是 2.00"), ("spin.key.interactable = false;", "下注鍵現在不能按")):
            with self.subTest(why):
                got = self.run_all(self.WHILE % (3, change))
                self.assertEqual([got["spins"], self.pressed(got)], [["0.20"], 1])
                self.assertIn(why, got["r"]["problem"])
                self.assertEqual(got["r"]["left"], ["0.40", "0.60", "1.00", "2.00"])

    def test_money_that_comes_while_the_picture_is_taken_is_read_again(self):
        change = self.WHILE % (2, "world.balance += 5; balance.label.string = money(world.balance);")
        got = self.run_all(change)
        self.assertIsNone(got["r"]["problem"])
        self.assertEqual([row[1] for row in got["r"]["done"][0]["after"]], ["1,004.80", "1,004.80"])
        self.assertEqual(self.run_js(self.KEEP % (change, '["g1-b1"]'))["drawn"][1][1], "0.20|1,004.80")  # 留下的是後來那一張

    def test_a_stake_not_below_the_balance_is_left_out_and_listed(self):
        got = self.run_all(balance=1)
        self.assertEqual(got["spins"], ["0.20", "0.40"])
        self.assertEqual([got["r"]["skipped"], got["r"]["problem"]], [["0.60", "1.00", "2.00"], None])

    def test_a_press_that_does_nothing_is_not_repeated(self):
        got = self.run_all("world.deaf = true;")
        self.assertEqual([got["spins"], self.pressed(got)], [[], 1])
        self.assertIn("沒有變", got["r"]["problem"])
        self.assertEqual([one["name"] for one in got["r"]["done"]], ["g1-b1"])  # 可能已經按了：要列出來去查
        self.assertTrue(got["r"]["done"][0]["problem"])
        self.assertEqual(got["r"]["left"], ["0.40", "0.60", "1.00", "2.00"])

    def test_a_window_that_pops_up_stops_the_rest(self):
        got = self.run_all(popup=2)
        self.assertEqual(got["spins"], ["0.20", "0.40"])
        self.assertIn("Canvas/Popup/CloseButton", got["r"]["problem"])
        self.assertEqual(got["r"]["look"], ["evidence/look.jpg"])  # 停下來那時候的畫面

    def test_a_round_that_never_ends_stops_the_rest(self):
        got = self.run_all(stuck=2)
        self.assertEqual([got["spins"], self.pressed(got)], [["0.20", "0.40"], 2])
        self.assertTrue(got["r"]["done"][1]["problem"])
        self.assertIsNone(got["r"]["done"][1]["after"])
        self.assertEqual(got["r"]["left"], ["0.60", "1.00", "2.00"])

    def test_money_that_comes_after_settling_stops_the_next_bet(self):
        got = self.run_all(late=2)
        self.assertEqual(got["spins"], ["0.20", "0.40"])
        self.assertIn("又變了", got["r"]["problem"])

    def test_money_that_comes_after_the_last_bet_is_said(self):
        self.assertIn("又變了", self.run_all(late=5)["r"]["problem"])

    def test_a_long_free_game_is_waited_for(self):
        got = self.run_all(long=2, wins=[0, 30])
        self.assertEqual([len(got["spins"]), got["r"]["done"][1]["after"][1][1], got["r"]["done"][1]["win"]], [5, "1,029.40", "30.00"])
        self.assertLessEqual(len(got["r"]["done"][1]["line"]), 9)  # 贏分一直跳：只留頭尾，寫明省略幾筆
        self.assertIn("省略", json.dumps(got["r"]["done"][1]["line"], ensure_ascii=False))

    FILM = 'const kit = await ready(); %s const r = await kit.bets(page, { first: "g1-b1", stakes: ["0.20", "0.40"], film: [100, 50, 1800, 900] }); show({ r, spins, shots, sheets: tabs.sheets.map((rows) => rows.map((row) => [row.text, row.zoom, row.cuts[0].boxes[0], Buffer.from(row.cuts[0].jpeg, "base64").toString()])) });'

    def test_the_first_spin_can_be_filmed(self):  # 看動畫：轉動中、停下時、停下以後各要一張
        got = self.run_js(self.FILM % "", wins=[0.5], long=2)  # 第二注很久，也不拍
        self.assertEqual([got["spins"], got["r"]["problem"], got["r"]["look"]], [["0.20", "0.40"], None, ["evidence/look.jpg", "evidence/film-1.jpg"]])
        self.assertEqual(got["shots"][-1], "C:/run/evidence/film-1.jpg")
        film = got["sheets"][-1]
        times = [int(row[0]) for row in film]
        self.assertEqual(times, sorted(set(times)))
        self.assertTrue(all(b - a >= 250 for a, b in zip(times, times[1:])) and times[0] < 500, times)
        self.assertEqual([film[0][1], film[0][2]], [420 / 1800, [100, 50, 1800, 900]])
        self.assertEqual({row[3].split("|")[0] for row in film}, {"0.20"})  # 只拍第一注
        seen = [row[3].split("|")[1] for row in film]
        self.assertEqual([seen[-1], "999.80" in seen], ["1,000.30", True])  # 轉動中與派彩以後都有
        self.assertLessEqual(sum(time > 2600 for time in times), 5)  # 停下以後不用再一直拍

    def test_a_film_of_a_long_round_is_only_its_beginning(self):
        got = self.run_js(self.FILM % "", long=1)
        self.assertEqual([got["r"]["problem"], len(got["sheets"][-1])], [None, 24])

    def test_a_film_that_fails_does_not_stop_the_bet(self):
        got = self.run_js(self.FILM % 'const shoot = page.screenshot; page.screenshot = async (a) => { if (!a.path) throw new Error("拍不到"); return shoot(a); };', wins=[0.5])
        self.assertEqual([got["spins"], got["r"]["problem"], got["r"]["look"]], [["0.20", "0.40"], None, ["evidence/look.jpg"]])

    def test_where_to_film_must_be_said_before_anything_is_pressed(self):
        got = self.run_js('const kit = await ready(), say = []; for (const film of [true, [1, 2, 3], [0, 0, 0, 9], ["a", 0, 9, 9]]) say.push(await refused(() => kit.bets(page, { first: "g1-b1", stakes: ["0.20"], film }))); show({ say, spins, shots });')
        self.assertEqual([got["spins"], got["shots"]], [[], []])
        for say in got["say"]:
            self.assertIn("film 要寫遊戲在視窗的哪裡", say)

    def test_a_game_that_does_not_show_it_is_spinning_gets_more_time(self):
        got = self.run_all(quiet=True, slow=3000, wins=[0.5])
        self.assertEqual([one["busy"] for one in got["r"]["done"]], [False] * 5)
        self.assertEqual(got["r"]["done"][0]["after"][1][1], "1,000.30")  # 扣款以後停了 5 秒才派彩，沒有太早當成結算
        self.assertEqual([len(got["spins"]), self.run_all()["r"]["done"][0]["busy"]], [5, True])

    def test_a_win_that_is_still_counting_up_is_waited_for(self):
        got = self.run_all(wins=[8], counting=1)
        self.assertEqual([got["r"]["done"][0]["win"], got["r"]["done"][0]["after"][1][1]], ["8.00", "1,007.80"])

    def test_a_win_that_never_stops_changing_does_not_block(self):
        got = self.run_all(wins=[8], cycling=1)
        self.assertEqual([len(got["spins"]), got["r"]["problem"]], [5, None])

    def test_only_the_net_result_is_shown_is_written_as_it_is(self):
        got = self.run_all(once=True, wins=[0.5])
        self.assertEqual([row[1:] for row in got["r"]["done"][0]["line"]], [["1,000.30", "0.50"]])  # 沒有看到先扣款：AI 要改看遊戲內的紀錄

    def test_a_button_that_blinks_can_be_left_out(self):
        got = self.run_all(blink=True)
        self.assertEqual(got["spins"], ["0.20"])
        self.assertIn("Canvas/GiftButton", got["r"]["problem"])  # 停下來，並說是哪一個
        got = self.run_js('const kit = await ready({ ...A, ignore: ["GiftButton"] }); const r = await kit.bets(page, { first: "g1-b1", stakes: "all" }); show({ r, spins });', blink=True)
        self.assertEqual([len(got["spins"]), got["r"]["problem"]], [5, None])

    def test_a_button_beside_the_number_of_the_bet_is_left_out(self):
        code = 'const kit = await ready({ ...A, record: "Canvas/Order/OrderID" }); const r = await kit.bets(page, { first: "g1-b1", stakes: "all" }); show({ r, spins });'
        got = self.run_js(code, copy=True)
        self.assertEqual([len(got["spins"]), got["r"]["problem"], got["r"]["done"][0]["record"]], [5, None, "R101"])
        for record in ("Canvas/Order/OrderID", "*/Order/OrderID"):  # 沒有另外的「複製」，單號那一塊自己就是按鈕
            got = self.run_js(code.replace("Canvas/Order/OrderID", record), copy="self")
            self.assertEqual([len(got["spins"]), got["r"]["problem"], got["r"]["done"][0]["record"]], [5, None, "R101"])
        got = self.run_js(code, copy=True, popup=2)  # 別的地方多出按鈕，一樣停下來
        self.assertEqual(got["spins"], ["0.20", "0.40"])
        self.assertIn("Canvas/Popup/CloseButton", got["r"]["problem"])
        got = self.run_all(copy=True)  # 單號跟下注鍵寫在同一層：分不出哪些是單號旁邊的，全部都看
        self.assertEqual(got["spins"], ["0.20"])
        self.assertIn("Canvas/Order/CopyButton", got["r"]["problem"])

    def test_a_new_button_between_two_bets_stops_before_pressing(self):
        got = self.run_all("later(5600, () => { gift.active = true; });")
        self.assertEqual(got["spins"], ["0.20"])
        self.assertIn("多了 Canvas/GiftButton", got["r"]["problem"])
        self.assertEqual(got["r"]["left"], ["0.40", "0.60", "1.00", "2.00"])

    def test_nothing_else_may_start_while_it_works(self):
        got = self.run_js("""
          const kit = await ready(); await kit.bets(page, { first: "g1-b1", stakes: "all", wait: 3 });
          const say = [];
          for (const work of [() => kit.check(page, A, DIR), () => kit.stakes(page), () => kit.set(page, "0.20")]) say.push(await refused(work));
          while (!kit.job.finished) await sleep(100);
          show({ say, spins, problem: kit.job.problem });
        """)
        for said in got["say"]:
            self.assertIn("還沒做完", said)
        self.assertEqual([len(got["spins"]), got["problem"]], [5, None])

    def test_long_work_is_handed_over_in_parts(self):
        got = self.run_js("""
          const kit = await ready();
          const parts = [await kit.bets(page, { first: "g1-b1", stakes: "all", wait: 8 })];
          const busy = await refused(() => kit.bets(page, { first: "g2-b1", stakes: "all" }));
          while (!parts.at(-1).finished) parts.push(await kit.more(page, { wait: 8 }));
          show({ parts: parts.map((part) => part.done.map((one) => one.name)), busy, spins, again: (await kit.more(page, { again: true })).done.length });
        """)
        self.assertGreater(len(got["parts"]), 2)
        self.assertEqual([name for part in got["parts"] for name in part], [f"g1-b{n}" for n in range(1, 6)])
        self.assertIn("還沒做完", got["busy"])
        self.assertEqual([len(got["spins"]), got["again"]], [5, 5])

    def test_a_tab_that_is_closed_leaves_a_record_of_what_was_pressed(self):
        got = self.run_js("""
          const kit = await ready(); later(9000, () => { gone = true; });
          const say = await refused(() => kit.bets(page, { first: "g1-b1", stakes: "all" }));
          while (!kit.job.finished) await sleep(100);
          show({ say, r: await kit.more(page, { again: true }), spins });
        """)
        self.assertIn("closed", got["say"])
        self.assertEqual([one["name"] for one in got["r"]["done"]], [f"g1-b{n}" for n in range(1, len(got["spins"]) + 1)])
        self.assertTrue(got["r"]["done"][-1]["problem"])

    def test_a_touch_screen_is_tapped(self):
        got = self.run_js('const kit = await ready({ ...A, touch: true }); await kit.bets(page, { first: "g1-b1", stakes: ["0.20"] }); show({ spins, last: tapped.at(-1) });')
        self.assertEqual(got, {"spins": ["0.20"], "last": [1683, 833]})

    def test_the_stake_can_be_put_back(self):
        got = self.run_js('const kit = await ready(); await kit.bets(page, { first: "g1-b1", stakes: ["2.00"] }); const r = await kit.set(page, "0.20"); show({ r, spins, at: stake.label.string });')
        self.assertEqual([got["r"]["stake"], got["at"], got["spins"]], ["0.20", "0.20", ["2.00"]])



OFFICE = r"""
// 假的後台：一個網址一頁，按查詢才有資料。只做程式用得到的那幾樣
const site = { bets: 3, ...globalThis.SET };
const did = [], watchers = {};
const emit = (what, thing) => [...(watchers[what] || [])].forEach((tell) => tell(thing));
const el = (tag, more = {}, ...inside) => {
  const one = { tagName: tag.toUpperCase(), className: "", hidden: false, parentElement: null, options: undefined, placeholder: "", ...more };
  one.childNodes = inside.map((child) => (typeof child === "string" ? { nodeType: 3, data: child } : Object.assign(child, { parentElement: one })));
  Object.defineProperties(one, {
    children: { get: () => one.childNodes.filter((child) => child.tagName) },
    textContent: { get: () => one.childNodes.map((child) => child.data || child.textContent || "").join("") },
    innerText: { get: () => (one.hidden ? "" : one.options ? one.options.map((o) => o.text).join("\n") : one.childNodes.map((child) => (child.tagName ? (["SPAN", "A"].includes(child.tagName) ? "" : "\n") + child.innerText : child.data)).join("").trim()) },
    rows: { get: () => every(one).filter((child) => child.tagName === "TR") }, cells: { get: () => one.children },
  });
  one.getClientRects = () => { for (let up = one; up; up = up.parentElement) if (up.hidden) return []; return [1]; };
  one.getBoundingClientRect = () => ({ left: 10, top: 20, width: 40, height: 20 });
  return one;
};
const every = (one) => one.children.flatMap((child) => [child, ...every(child)]);
const input = (name, more = {}, ...extra) => el("label", {}, name, el("input", { type: "text", value: "", ...more }), ...extra);
const select = (name, ...texts) => el("label", {}, name, el("select", { options: texts.map((text) => ({ text })), selectedIndex: 0 }));
const button = (text, act = () => {}, more = {}) => el("button", { act, ...more }, el("span", {}, text));
const row = (...cells) => el("tr", {}, ...cells.map((cell) => (typeof cell === "string" ? el("td", {}, ...cell.split("~").map((part, n) => (n ? el("span", {}, part) : part))) : el("td", {}, cell))));
const request = (path, ms, status = 200, then = () => {}, type = "application/json") => {
  const one = { url: () => "https://admin.example.com" + path + "?key=ONLYINURL", resourceType: () => "xhr", method: () => "POST" };
  const answer = { status: () => status, request: () => one, url: one.url, headers: () => ({ "content-type": type }) };
  emit("request", one);
  if (type === "text/event-stream") later(100, () => emit("response", answer));
  if (ms === Infinity) return;
  later(ms, () => { emit("response", answer); then(); emit("requestfinished", one); });
};
const body = el("body");
const put = (...inside) => { body.childNodes = inside.map((child) => Object.assign(child, { parentElement: body })); };
const place = { hash: "#/dashboard" };
const menu = () => el("div", { className: "side-menu" }, el("div", {}, "報表"), el("div", {}, "今日"));
const PAGES = {
  "#/report/bets": () => {
    const member = input("會員", {}, el("label", {}, "模糊搜尋", el("input", { type: "checkbox", value: "on" })));
    const time = select("*搜尋時間", "結算時間", "投注時間"), day = el("p", {}, "本月");
    const lines = el("tbody", {}, row("無資料")), count = el("div", {}, "共 0 筆");
    const ask = () => {
      did.push("查詢");
      if (site.silent) { later(1200, () => request("/api/client/metrics", 50)); return; }
      request("/api/bets", site.slow || 400, site.status || 200, () => {
        const who = member.children[0].value, rows = Array.from({ length: site.bets }, (_, n) => row(`bill-${n + 1}`, who, n % 2 ? "乙電子" : "甲電子", `1,00${n}~.5`, button("詳情", () => { did.push(`詳情 ${n + 1}`); box.hidden = false; })));
        lines.childNodes = [...rows, row("小計", `${site.bets} 筆`), row("總計", "9,999.5")].map((child) => Object.assign(child, { parentElement: lines }));
        count.childNodes = [{ nodeType: 3, data: `共 ${site.total || site.bets} 筆` }];
      });
    };
    const box = el("div", { className: "dialog-block", hidden: true }, "注單內容 遊戲一");
    return [member, input("注單號"), time, input("密碼", { type: "password" }), button("今日", () => { did.push("今日"); day.childNodes[0].data = "2026-01-01"; }), day, button("查詢", ask), ...(site.twice ? [button("查詢", ask)] : []), button("導出報表"),
      button("看不見的", () => {}, { hidden: true }), el("table", {}, el("thead", {}, row("注單", "會員", "遊戲平台", "投注額", "")), lines), count, box];
  },
  "#/report/split": () => { const card = el("div", {}, "載入中"); request("/api/split", 700, 200, () => { card.childNodes[0].data = "投注金額 27,146.1"; }); return [card, el("table", {}, el("tr", {}, el("td", {}, input("排序")), el("td", {}, "member01")))]; },
  "#/login": () => [input("帳號"), button("登入")],
  "#/user/login?from=bets": () => [input("帳號"), button("登入")],
  "#/report/member-login-record": () => ["會員登入紀錄", input("會員"), button("查詢", () => request("/api/record", 200))],
  "#/report/days": () => {  // 按查詢以後，日期可能變成別的樣子：after 是變成什麼
    const day = input("日期(從)", { value: "2026-12-31" }), kind = select("遊戲平台", "全部", "甲電子");
    return [day, kind, button("查詢", () => { if (site.after !== undefined) day.children[0].value = site.after; if (site.reset) kind.children[0].selectedIndex = 0; request("/api/days", 200); })];
  },
  "#/dashboard": () => ["儀表板"],
  "#/list": () => [el("div", {}, "甲代理"), el("div", {}, "總共 8 條")],
};
const render = () => {
  if (site.login) place.hash = site.login === true ? "#/login" : site.login;
  if (site.moved && place.hash === "#/report/split") place.hash = "#/dashboard";
  if (site.stuck && place.hash === "#/report/bets") request("/api/forever", Infinity);
  if (site.live) request("/api/live", Infinity, 200, undefined, "text/event-stream");
  const inside = (PAGES[place.hash] || (() => ["首頁"]))(), half = site.halves ? inside.findIndex((one) => one.tagName === "TABLE") : inside.length;
  put(menu(), el("div", {}, ...[inside.slice(0, half), inside.slice(half)].filter((part) => part.length).map((part) => el("div", { className: "container-view open" }, ...part))));
};
render();
let turn = 0;
const draw = (ms) => { const mine = ++turn; later(ms, () => { if (mine === turn) render(); }); };  // 換網址或重新載入以後，過一會才畫出來
const address = { get hash() { return place.hash; }, set hash(to) { if (to !== place.hash) { place.hash = to; draw(300); } } };
const there = { document: { querySelectorAll: (what) => every(body).filter((one) => what === "*" || one.className.split(" ").includes(what.slice(1))), body }, location: address, getComputedStyle: () => ({ visibility: "visible" }), get window() { return this; } };
const inOffice = side(there);
const handle = (one) => ({
  click: async () => { await sleep(30); did.push("按 " + one.innerText); if (one.act) one.act(); },
  fill: async (text) => { await sleep(10); did.push(`填 ${text}`); one.value = text; },
  selectOption: async ({ label }) => { await sleep(10); did.push(`選 ${label}`); const n = one.options.findIndex((o) => o.text === label); if (n < 0) throw new Error("沒有這個選項"); one.selectedIndex = n; },
});
const office = { context: () => context, url: () => "https://admin.example.com/" + place.hash, evaluate: inOffice,
  evaluateHandle: async (fn, arg) => { const got = vm.runInContext("(" + fn + ")", vm.isContext(there) ? there : vm.createContext(there))(copy(arg)); return { asElement: () => (got && got.tagName ? handle(got) : null), jsonValue: async () => copy(got) }; },
  reload: async () => { did.push("開 " + place.hash); body.childNodes = []; if (site.home) place.hash = "#/home"; turn += 1; await sleep(200); draw(150); }, waitForTimeout: sleep, bringToFront: async () => { did.push("後台在前"); },
  on: (what, tell) => { (watchers[what] = watchers[what] || []).push(tell); }, off: (what, tell) => { watchers[what] = watchers[what].filter((one) => one !== tell); },
  screenshot: async ({ path }) => { shots.push(path); return Buffer.from(""); } };
const front = { ...office, url: () => "https://game-a.example.com/slot", bringToFront: async () => { did.push("遊戲在前"); }, evaluate: async () => { throw new Error("不該碰遊戲分頁"); } };
context.pages = () => [front, office];
const BETS = { name: "投注報表", open: "#/report/bets", do: [{ fill: "會員", with: "member01" }, { choose: "搜尋時間", with: "投注時間" }, { press: "今日" }, { press: "查詢" }] };
const SPLIT = { name: "拆帳報表", open: "#/report/split" };
const look = async (pages, more = {}) => { await load(front); return context.kit.pages(front, { site: "admin.example.com", dir: "C:/run/evidence", pages, ...more }); };
"""


class Pages(KitCase):
    PAGE = OFFICE

    def look(self, pages="[BETS]", more="{}", **settings):
        return self.run_js(f'const got = await look({pages}, {more}); show({{ ...got, did, shots, watching: Object.values(watchers).flat().length }});', **settings)

    def test_fills_the_conditions_asks_and_reads_the_answer(self):
        got = self.look()
        self.assertEqual(got["did"], ["後台在前", "開 #/report/bets", "填 member01", "選 投注時間", "按 今日", "今日", "按 查詢", "查詢", "遊戲在前"])
        page = got["done"][0]
        self.assertEqual((page["name"], page["problem"]), ("投注報表", None))
        self.assertEqual(page["fields"], {"會員 模糊搜尋": "member01", "注單號": "", "搜尋時間": "投注時間"})
        self.assertEqual(page["tables"][0]["head"], ["注單 | 會員 | 遊戲平台 | 投注額 | "])
        self.assertEqual(page["tables"][0]["rows"][0], "bill-1 | member01 | 甲電子 | 1,000.5 | 詳情")  # 整數與小數分成兩段的，接起來讀
        self.assertEqual(page["tables"][0]["rows"][-1], "總計 | 9,999.5")
        self.assertEqual(page["count"], ["共 3 筆"])
        self.assertEqual((got["finished"], got["problem"], got["left"], got["watching"]), (True, None, [], 0))

    def test_reads_what_the_page_says_outside_the_table(self):
        page = self.look("[SPLIT]")["done"][0]
        self.assertIn("投注金額 27,146.1", page["text"])  # 等資料回來才讀
        self.assertNotIn("member01", page["text"])
        self.assertEqual(page["tables"][0]["rows"], ["排序 | member01"])

    def test_a_slow_answer_is_waited_for(self):
        self.assertEqual(self.look(slow=6000)["done"][0]["count"], ["共 3 筆"])

    def test_conditions_and_the_table_in_two_boxes(self):
        page = self.look(halves=True)["done"][0]
        self.assertEqual((page["fields"]["會員 模糊搜尋"], page["count"], page["tables"][0]["n"]), ("member01", ["共 3 筆"], 5))

    def test_live_data_that_stays_open_is_not_waited_for(self):
        got = self.look("[BETS, SPLIT]", live=True)
        self.assertEqual([page["problem"] for page in got["done"]], [None, None])

    def test_a_site_that_goes_back_to_its_first_page_when_loaded(self):
        got = self.look("[BETS, SPLIT]", home=True)
        self.assertEqual([page["problem"] for page in got["done"]], [None, None])
        self.assertEqual(got["done"][0]["count"], ["共 3 筆"])
        self.assertIn("27,146.1", got["done"][1]["text"])

    def test_pages_are_read_one_after_another(self):
        got = self.look("[BETS, SPLIT, BETS]")
        self.assertEqual([page["name"] for page in got["done"]], ["投注報表", "拆帳報表", "投注報表"])
        self.assertEqual([page["problem"] for page in got["done"]], [None] * 3)

    def test_an_item_without_an_address_goes_on_with_the_same_page(self):
        got = self.look('[BETS, { name: "再查一次", do: [{ fill: "會員", with: "member02" }, { press: "查詢" }] }]')
        self.assertEqual(sum(one.startswith("開 ") for one in got["did"]), 1)
        self.assertIn("member02", got["done"][1]["tables"][0]["rows"][0])

    def test_a_query_that_was_not_sent_is_a_problem(self):
        got = self.look("[BETS, SPLIT]", silent=True)  # 只有統計用的要求，不算查詢
        self.assertIn("沒有送出查詢", got["done"][0]["problem"])
        self.assertIsNone(got["done"][1]["problem"])
        self.assertIn("投注報表", got["problem"])

    def test_a_failed_answer_is_a_problem(self):
        page = self.look(status=500)["done"][0]
        self.assertIn("/api/bets 500", page["problem"])
        self.assertNotIn("ONLYINURL", json.dumps(page))

    def test_a_page_that_never_finishes_is_said_and_the_next_one_still_read(self):
        got = self.look("[BETS, SPLIT]", stuck=True)
        self.assertIn("20 秒", got["done"][0]["problem"])
        self.assertEqual(got["shots"], ["C:/run/evidence/look-1.jpg"])  # 有問題的留一張畫面
        self.assertEqual(got["done"][0]["look"], "evidence/look-1.jpg")

    def test_the_login_page_stops_everything(self):
        got = self.look("[BETS, SPLIT]", login=True)
        self.assertIn("登入", got["problem"])
        self.assertEqual(got["left"], ["投注報表", "拆帳報表"])
        self.assertEqual([one for one in got["did"] if one.startswith(("填", "按"))], [])

    def test_the_login_page_under_another_address(self):
        self.assertIn("登入", self.look("[BETS]", login="#/user/login?from=bets")["problem"])

    def test_a_report_with_login_in_its_address_is_read(self):
        got = self.look('[{ name: "登入紀錄", open: "#/report/member-login-record", do: [{ fill: "會員", with: "member01" }, { press: "查詢" }] }]')
        self.assertEqual((got["problem"], got["done"][0]["problem"], got["done"][0]["fields"]), (None, None, {"會員": "member01"}))

    def test_a_condition_the_page_changed_is_a_problem(self):  # 例如超過可以查的天數，日期自己變回今天：查到的不是要查的
        pages = '[{ name: "甲", open: "#/report/days", do: [{ fill: "日期", with: "2026/01/01" }, { choose: "遊戲平台", with: "甲電子" }, { press: "查詢" }] }]'
        for after in ("2026-01-01", "2026-01-01 00:00:00", ""):  # 寫法不同、查完清空，都不是被改掉
            with self.subTest(after):
                self.assertIsNone(self.look(pages, after=after)["problem"])
        got = self.look(pages, after="2026-12-31 00:00:00")["done"][0]
        for part in ("日期", "2026/01/01", "2026-12-31 00:00:00"):
            self.assertIn(part, got["problem"])
        got = self.look(pages, reset=True)["done"][0]
        for part in ("遊戲平台", "甲電子", "全部"):
            self.assertIn(part, got["problem"])

    def test_another_address_is_a_problem(self):
        for settings in ({"moved": True}, {"moved": True, "home": True}):
            with self.subTest(settings):
                self.assertIn("#/dashboard", self.look("[SPLIT]", **settings)["done"][0]["problem"])

    def test_words_that_change_things_are_refused_before_anything_is_done(self):
        for word in ("刪除注單", "全數恢復", "儲存", "送出", "確定", "修改", "導出報表", "關閉", "存入", "踢出", "開始計算"):
            with self.subTest(word):
                got = self.run_js(f'const why = await refused(() => look([SPLIT, {{ name: "甲", do: [{{ press: "{word}" }}] }}])); show([why, did]);')
                self.assertIn(word, got[0])
                self.assertEqual(got[1], [])

    def test_a_list_that_is_not_right_is_refused_before_anything_is_done(self):
        for pages, why in (("[]", "沒有寫"), ("[{ open: '#/report/split' }]", "name"), ('[{ name: "甲", do: [{ fill: "會員" }] }]', "with"),
                           ('[{ name: "甲", do: [{ click: "查詢" }] }]', "fill"), ('[{ name: "甲", do: [{ fill: "會員", with: "a", press: "查詢" }] }]', "一件事")):
            with self.subTest(pages):
                got = self.run_js(f"const why = await refused(() => look({pages})); show([why, did]);")
                self.assertIn(why, got[0])
                self.assertEqual(got[1], [])
        self.assertIn("other.example.com", self.run_js('show(await refused(() => look([SPLIT], { site: "other.example.com" })));'))
        self.assertIn("dir", self.run_js("show(await refused(() => look([SPLIT], { dir: undefined })));"))

    def test_passwords_and_fields_in_a_table_are_not_filled(self):
        for name, page in (("密碼", "BETS.open"), ("排序", "SPLIT.open"), ("沒有的", "BETS.open")):
            with self.subTest(name):
                got = self.look(f'[{{ name: "甲", open: {page}, do: [{{ fill: "{name}", with: "abc" }}] }}]')
                self.assertIn("找不到「" + name, got["done"][0]["problem"])
                self.assertEqual([one for one in got["did"] if one.startswith("填")], [])

    def test_several_with_the_same_name_need_a_number(self):
        got = self.look(twice=True)
        self.assertIn("有 2 個「查詢」", got["done"][0]["problem"])
        self.assertNotIn("查詢", got["did"])
        got = self.look('[{ ...BETS, do: [{ press: "查詢", nth: -1 }] }]', twice=True)
        self.assertIsNone(got["done"][0]["problem"])
        self.assertEqual(got["did"].count("查詢"), 1)

    def test_a_button_in_a_table_needs_the_row(self):
        got = self.look('[BETS, { name: "詳情", do: [{ press: "詳情" }] }]')
        self.assertIn("row", got["done"][1]["problem"])
        got = self.look('[BETS, { name: "詳情", do: [{ press: "詳情", row: "bill-2" }] }]')
        self.assertIn("詳情 2", got["did"])
        self.assertEqual(got["done"][1]["dialog"], "注單內容 遊戲一")

    def test_only_the_wanted_rows_and_the_totals(self):
        table = self.look('[{ ...BETS, only: ["乙電子"] }]', bets=6)["done"][0]["tables"][0]
        self.assertEqual([row.split(" | ")[0] for row in table["rows"]], ["bill-2", "bill-4", "bill-6", "小計", "總計"])
        self.assertEqual(table["n"], 8)  # 原本有幾列

    def test_what_was_left_out_is_said(self):
        page = self.look("[{ ...BETS, rows: 4 }]", bets=30)["done"][0]
        self.assertEqual((len(page["tables"][0]["rows"]), page["tables"][0]["n"], page["tables"][0]["cut"]), (4, 32, 28))
        for bets, total in ((5, 298), (5, 6)):  # 小計與總計那兩列不算一筆
            with self.subTest(total=total):
                self.assertIn(f"共 {total} 筆", self.look(bets=bets, total=total)["done"][0]["note"])
        self.assertNotIn("note", self.look()["done"][0])

    def test_a_list_that_is_not_a_table_has_no_note(self):
        self.assertNotIn("note", self.look('[{ ...SPLIT, open: "#/list" }]')["done"][0])

    def test_own_steps_get_the_page_and_what_they_return_is_kept(self):
        got = self.look('[{ ...SPLIT, do: [async (tab) => tab.url().split("/").pop()] }]')
        self.assertEqual(got["done"][0]["got"], ["split"])
        got = self.look('[{ ...SPLIT, do: [async () => { throw new Error("打不開選單"); }] }, BETS]')
        self.assertIn("打不開選單", got["done"][0]["problem"])
        self.assertIsNone(got["done"][1]["problem"])

    def test_pictures_only_when_asked(self):
        self.assertEqual(self.look()["shots"], [])
        self.assertEqual(self.look("[SPLIT, { ...BETS, look: true }]")["shots"], ["C:/run/evidence/look-2.jpg"])

    def test_the_rest_is_handed_over_later(self):
        got = self.run_js("const a = await look([BETS, SPLIT], { wait: 1 }), b = await context.kit.more(front); show([a.finished, a.done.length, b.finished, b.done.map((page) => page.name)]);")
        self.assertEqual(got, [False, 0, True, ["投注報表", "拆帳報表"]])

    def test_nothing_else_starts_while_it_is_working(self):
        self.assertIn("還沒做完", self.run_js("await look([BETS, SPLIT], { wait: 1 }); const why = await refused(() => look([SPLIT])); await context.kit.more(front); show(why);"))


if __name__ == "__main__":
    unittest.main()
