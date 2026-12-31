"""一次做完用的瀏覽器程式 scripts/checklist/browser_kit.js：用 node、假的遊戲與假的報表頁執行。

假的遊戲照真的一局走：按下去先扣款、按鈕變成不能按、過幾秒派彩、按鈕恢復。每一種出狀況的樣子都有一個開關，
確定它真的會停下來、不會多按。時間是假的，不用真的等。
"""
import json
import os
import shutil
import subprocess
import unittest

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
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
const fakeTab = () => {
  const drawn = [];
  return { drawn, closed: false, setContent: async () => { drawn.length = 0; }, evaluate: async (fn, arg) => { drawn.push(copy(arg)); },
    screenshot: async ({ path }) => { shots.push(path); tabs.sheets = [...(tabs.sheets || []), copy(drawn)]; }, async close() { this.closed = true; } };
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
const press = (item) => { events.push(item.name); if (item.key.interactable) item.act(); };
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
const scene = new Item("Scene", { children: [new Item("Canvas", { children: [
  new Item("Bet", { children: [stake, plus, minus] }), new Item("Balance", { children: [balance] }), new Item("Win", { children: [win] }),
  orderNo, spin, menu, popup, gift, new Item("Tip", { text: "看不見的字", opacity: 0 }), new Item("Off", { on: false, children: [new Item("Text", { text: "關著的字" })] }),
  new Item("Line", { text: "第一行" }), new Item("Line", { text: "第二行" }),
] })] });
const canvas = { width: 3600, height: 1800, getBoundingClientRect: () => ({ left: 0, top: 0, right: 1800, bottom: 900, width: 1800, height: 900 }) };
const camera = { enabled: true, cullingMask: -1, getWorldToScreenPoint: (p) => ({ x: p.x, y: p.y }) };
const cc = { director: { getScene: () => scene }, game: { canvas }, v2: (x, y) => ({ x, y }), ENGINE_VERSION: V3 ? "3.8.8" : "2.4.6",
  view: { getVisibleSize: () => ({ width: 1920, height: 1080 }), getViewportRect: () => ({ x: 200, y: 0, width: 3200, height: 1800 }) }, Camera: V3 ? undefined : { main: camera, cameras: [camera] } };
const inFrame = side({ cc: world.plain ? undefined : cc, document: { querySelector: () => canvas }, get window() { return this; }, innerWidth: 1800, innerHeight: 900 });
const marks = [];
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
const hit = () => {  // 滑鼠現在指到哪個按鈕：用頁面的位置倒算回遊戲的座標
  const x = (hand[0] - 100 - 100) / 1600 * 1920, y = (900 - (hand[1] - 50)) / 900 * 1080;
  const buttons = popup.active ? [popup.children[1]] : keys;
  return buttons.find(({ box: [left, bottom, wide, high] }) => x >= left && x <= left + wide && y >= bottom && y <= bottom + high);
};
const mouse = { move: async (x, y) => { hand = [x, y]; }, down: async () => {}, up: async () => { alive(); const item = hit(); if (item) press(item); } };
const page = { context: () => context, frames: () => [main_, frame], mainFrame: () => main_, url: main_.url, evaluate: inPage, mouse,
  touchscreen: { tap: async (x, y) => { hand = [x, y]; tapped.push([Math.round(x), Math.round(y)]); press(hit()); } },
  bringToFront: async () => { events.push("front"); }, waitForTimeout: async (ms) => { alive(); await sleep(ms); alive(); },
  screenshot: async ({ path, clip, fullPage } = {}) => { alive(); if (clip || fullPage) throw new Error("看畫面只截整個視窗"); await sleep(80);
    if (path) { shots.push(path + (marks.length ? " +" + marks.length : "")); events.push(path.split("/").pop()); } return Buffer.from(stake.label.string + "|" + balance.label.string); } };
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


class Stakes(KitCase):
    PAGE = GAME
    WALK = "await load(page); await context.kit.check(page, A, DIR); shots.length = 0; const r = await context.kit.stakes(page); show({ r, spins, shots, sheets: tabs.sheets, closed: tabs.every((tab) => tab.closed), at: stake.label.string });"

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

    def test_each_bet_keeps_two_pictures_and_all_are_shown_in_one(self):
        got = self.run_all(wins=[0.5])
        names = [f"C:/run/evidence/g1-b{n}-{k}.jpg" for n in range(1, 6) for k in (0, 1)]
        self.assertEqual(got["shots"], names + ["C:/run/evidence/look-1.jpg"])
        self.assertEqual(got["r"]["look"], ["evidence/look-1.jpg"])
        self.assertEqual(got["drawn"][0], ["g1-b1", "0.20|1,000.00", "0.20|1,000.30"])  # 按之前、結算後
        self.assertEqual(got["drawn"][4], ["g1-b5", "2.00|998.30", "2.00|996.30"])

    def test_the_game_comes_to_the_front_and_the_picture_comes_before_the_press(self):
        events = self.run_all()["events"]
        for n in range(1, 6):
            at = events.index(f"g1-b{n}-0.jpg")
            self.assertEqual([events[at - 1], events[at + 1]], ["front", "SpinButton"])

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
          context.checklistPressed = new Set(["g1-b2"]);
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
        self.assertIn("0.60", got["r"]["problem"])
        self.assertEqual(got["r"]["left"], ["0.60", "1.00", "2.00"])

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
        self.assertEqual(got["r"]["look"], ["evidence/look.jpg", "evidence/look-1.jpg"])  # 現在的畫面，與前面下好的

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


if __name__ == "__main__":
    unittest.main()
