#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""pick_stakes.py — /test-game-brand run 要下哪幾種投注額：判斷是不是測試環境、替每款遊戲抽、查還有哪些沒下。

用法：
  python3 scripts/pick_stakes.py environment --host <站點主機名>
  python3 scripts/pick_stakes.py pick --report-dir <run 資料夾> --list-idx <清單序> --stakes-file <檔案> --games-left <幾款> [--replace]
  python3 scripts/pick_stakes.py status --report-dir <run 資料夾>

規則：
  - environment：主機名有測試環境標記（判斷方式同 checklist/config.py）→ stake_mode 是 sample，每款遊戲抽幾種；沒有標記 → lowest，只下最低的。
    開跑前把 stake_mode 寫進 run-meta.json。/test-game-brand run 在測試環境每次開跑前問使用者用 sample（建議）或 lowest（已經說了就不問）。
    使用者說這次是模擬正式環境、或這次測捕魚時，不管這裡的結果，都寫 lowest。
  - pick：run-meta.json 的 stake_mode 是 sample、lobby_url 是測試環境，才抽。
      --stakes-file  這款遊戲可以選的每一種投注額，JSON 陣列，由低到高，照畫面上的文字：["0.20", "1", "5", "1,000"]
      --games-left   還沒抽過的遊戲有幾款，包含這一款
    抽法見 stake_sampling.py。每次抽的結果加進 run 資料夾的 stake-plan.json，不改寫之前的；這個檔不要手動改。
    同一款遊戲再執行一次，得到原本抽到的。投注額跟上次列的不同就拒絕；確定是上次讀錯，才加 --replace 照新的重抽，以最後一次為準。
  - status：對照 games.jsonl。一種投注額要有一列是通過類、一列一注（有 round，或 rounds 是 1）、bet 相同，才算下過。
    餘額的變化跟 bet 對不上的（電子才看；真人與其他型態以投注紀錄為準）不算下過：可能投注額沒有調成功。
    餘額不夠＝玩那款遊戲時、還有整個 run 最後一次讀到的 after_bal，都沒有比投注額多。別的遊戲下過的只列出來；沒有一款遊戲下過的，就還沒做完。
    捕魚一列記整場合計，看不出是哪一種，所以不抽。

最後一行輸出 JSON：
  environment  {"ok": true, "test_environment", "stake_mode"}
  pick         {"ok": true, "list_idx", "picked": 抽到的, "to_bet": 其中還沒下的}
  status       {"ok", "offered": 可以選的有幾種, "passed": 下過幾種, 以及下面七類，每一類都是 [{"list_idx", "stakes"}…]}
                 to_bet          抽到了還沒下
                 not_passed      下了但沒有通過
                 amount_unclear  標了通過，但餘額的變化跟寫的投注額對不上
                 never_bet       沒有一款遊戲下過、也沒有抽到；算在可以選它的第一款遊戲
                 undrawn         下過注但沒有抽過的遊戲（沒有通過的列在 not_passed，對不上的列在 amount_unclear）
                 over_balance    餘額不夠，沒有下
                 removed         重列投注額時拿掉，沒有下過
               可以選的每一種都下過（passed 等於 offered），而且前五類都是空的，ok 才是 true。
退出碼：0 成功；1 還有投注額沒下（status）；2 輸入不對，沒有寫入任何東西。
"""
import argparse
import os
import sys
from collections import defaultdict
from itertools import pairwise
from urllib.parse import urlsplit

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(HERE, "checklist"))
sys.path.insert(0, os.path.join(HERE, "..", ".claude", "skills", "qa-report"))

import common  # noqa: E402
import config  # noqa: E402
import money  # noqa: E402
import report_common  # noqa: E402
from common import Refused  # noqa: E402
from stake_sampling import choose  # noqa: E402

PLAN = "stake-plan.json"
SAMPLE, LOWEST = "sample", "lowest"  # run-meta.json 的 stake_mode
ONLY_LOWEST = "；這種情況只下最低的投注額，請開新的 run 資料夾，stake_mode 寫 lowest"
STAKES_FORM = '--stakes-file：要是 JSON 陣列，由低到高列出每一種投注額，照畫面上的文字並加引號，例如 ["0.20", "1", "1,000"]'
LEFT = {"to_bet": "抽到了還沒有下", "not_passed": "下了但沒有通過",
        "amount_unclear": "餘額的變化對不上寫的投注額，要查投注紀錄是下了多少",
        "never_bet": "沒有一款遊戲下過，可以在這裡補下", "undrawn": "下過注但沒有抽過投注額"}
TOLD = {"over_balance": "餘額不夠，沒有下，儲值以後可以補下", "removed": "重列投注額時拿掉，沒有下過"}  # 別的遊戲下過，就只列出來


# ---------- 讀檔 ----------
def run_problems(report_dir):
    """這個 run 不能抽投注額的原因；可以抽就是空的。"""
    if not os.path.isdir(report_dir):
        return [f"--report-dir：找不到 {common.absolute(report_dir)}"]
    meta = report_common.load_run_meta(os.path.join(report_dir, "run-meta.json"))
    mode = meta.get("stake_mode")
    if mode == LOWEST:
        return [f"這次只下最低的投注額（run-meta.json 的 stake_mode 是 {LOWEST}），不用抽"]
    if mode != SAMPLE:
        return [f"run-meta.json 的 stake_mode {f'是 {mode}' if mode else '沒有寫（沒有這個檔、讀不出來也算）'}，看不出要不要抽投注額。"
                f"不要自己判斷：問使用者用 {SAMPLE} 還是 {LOWEST}（接著跑的舊 run 問上次用哪一種；非測試站、模擬正式環境、捕魚一律 {LOWEST}），"
                "照回答寫進 run-meta.json（沒有這一欄用 scripts/init_run_meta.py 的 --extra 寫，寫錯的直接改檔）再續跑；要換另一種就開新的 run 資料夾"]
    problems = []
    try:
        host = urlsplit(str(meta.get("lobby_url") or "")).hostname or ""
    except ValueError:  # 不是網址
        host = ""
    if not config.has_test_marker(host):
        problems.append("run-meta.json 的 lobby_url 沒有寫，或主機名沒有測試環境標記" + ONLY_LOWEST)
    if meta.get("flow_kind") == "fishing":
        problems.append("捕魚一列記整場合計，看不出下的是哪一種投注額" + ONLY_LOWEST)
    return problems


def amounts(stakes):
    """{金額: 畫面上的文字}；看不懂的文字，金額是 None。"""
    return {money.amount(stake): stake for stake in stakes}


def texts(values):
    """金額變回文字，由低到高。"""
    return [money.text_of(value) for value in sorted(values)]


def read_menu(path):
    """回傳（這款遊戲可以選的投注額 {金額: 畫面上的文字}, 問題）。"""
    try:
        stakes = common.read_json(path)
    except (OSError, ValueError):
        return {}, [f"{STAKES_FORM}；讀不到 {common.absolute(path)}，或內容不是 JSON"]
    if not (isinstance(stakes, list) and stakes and all(isinstance(stake, str) for stake in stakes)):
        return {}, [STAKES_FORM]
    values = [money.amount(stake) for stake in stakes]
    unclear = [f"「{stake}」" for stake, value in zip(stakes, values) if value is None or value <= 0]
    if unclear:
        return {}, [f"--stakes-file：看不懂 {'、'.join(unclear)}；寫成完整的數字，例如畫面上是 1K 就寫 1000"]
    wrong = [f"「{high}」排在「{low}」後面" for (low, less), (high, more) in pairwise(zip(stakes, values)) if more <= less]
    return amounts(stakes), [f"--stakes-file：要由低到高、不重複；{'、'.join(wrong)}"] if wrong else []


def read_draws(report_dir):
    """stake-plan.json 裡每一次抽的結果，照先後；同一款遊戲以最後一次為準。"""
    path = os.path.join(report_dir, PLAN)
    if not os.path.exists(path):
        return []
    try:
        draws = common.read_json(path)["draws"]
        readable = all(report_common.is_int(draw["list_idx"]) and None not in amounts(draw["stakes"] + draw["picked"]) for draw in draws)
    except (OSError, ValueError, KeyError, TypeError):
        readable = False
    if not readable:
        raise Refused(f"{common.absolute(path)} 讀不出來。這個檔由程式寫入，不能手動改；請開新的 run 資料夾重跑")
    return draws


def balance_agrees(row, stake):
    """餘額的變化跟這一注寫的投注額對得上。沒有讀到、看不出來的，不算對不上。"""
    before, placed, after, win = (money.amount(str(row.get(key))) for key in ("before_bal", "immediate_bal", "after_bal", "win"))
    if before is None:
        return True
    rest = before - stake
    if None not in (after, win):
        return abs(after - rest - win) <= money.CENT
    if placed not in (None, before):  # 點下注以後的餘額還沒有動，可能是比較慢才扣
        return abs(placed - rest) <= money.CENT
    return after is None or after >= rest - money.CENT


class Bets:
    """games.jsonl 裡，每款遊戲（清單序）下了哪幾種投注額、哪幾種通過、哪幾種餘額對不上，以及最後一次讀到的餘額。被重測取代的列不算。"""

    def __init__(self, report_dir):
        path = os.path.join(report_dir, "games.jsonl")
        rows, bad = report_common.load_games_ex(path) if os.path.exists(path) else ([], 0)
        if bad:
            raise Refused(f"{common.absolute(path)} 有 {bad} 行讀不出來；先修好再執行")
        kind = report_common.load_run_meta(os.path.join(report_dir, "run-meta.json")).get("flow_kind")
        self.tried, self.passed, self.unclear = defaultdict(set), defaultdict(set), defaultdict(set)
        self.names, self.balance, self.balances = {}, None, {}  # balances：每款遊戲各自最後一次讀到的
        for row in report_common.effective_rows(rows)[0]:
            after = money.amount(str(row.get("after_bal")))
            self.balance = self.balance if after is None else after
            game = report_common.lkey(row.get("list_idx"))
            if game is None:  # 不知道是哪一款遊戲；報告的覆蓋檢查會列出來
                continue
            if after is not None:
                self.balances[game] = after
            one_bet = report_common.is_int(row.get("round")) or row.get("rounds") == 1
            stake = {money.amount(str(row.get("bet")))} - {None, 0} if one_bet else set()  # 空的、0：沒有下注
            self.names[game] = row.get("name")
            self.tried[game] |= stake
            if report_common.is_passing_family(row.get("status")):
                agrees = row.get("flow_kind", kind) != "spin" or all(balance_agrees(row, one) for one in stake)
                (self.passed if agrees else self.unclear)[game] |= stake

    def done(self):
        """任何一款遊戲下過的投注額。"""
        return set().union(*self.passed.values())

    def too_high(self, game, stake):
        """玩這款遊戲時和現在，餘額都不夠下，或下了就用完。只有現在不夠的，是當時漏下。"""
        read = {self.balance, self.balances.get(game)} - {None}
        return bool(read) and stake >= max(read)

    def failed(self, game):
        """下了但不算下過的：{類別: 投注額}。"""
        rest = self.tried[game] - self.passed.get(game, set())
        return {"amount_unclear": rest & self.unclear[game], "not_passed": rest - self.unclear[game]}


# ---------- 抽投注額 ----------
def draw(report_dir, list_idx, menu, games_left, done):
    plain = {money.text_of(value): stake for value, stake in menu.items()}
    covered = texts(done)
    seed = f"{os.path.basename(os.path.abspath(report_dir))}|{list_idx}"
    picked = [plain[stake] for stake in choose(list(plain), covered, games_left, seed)]
    return {"list_idx": list_idx, "at": common.now_ts(), "stakes": list(menu.values()), "covered": covered, "games_left": games_left,
            "seed": seed, "picked": picked}


def difference(before, menu):
    """這次列的投注額跟上次差在哪裡；相同就是空字串。"""
    sides = (("少了", before, menu), ("多了", menu, before))
    return "；".join(f"{label} {'、'.join(one[value] for value in one if value not in other)}" for label, one, other in sides if one.keys() - other.keys())


def pick(a):
    menu, problems = read_menu(a.stakes_file)
    problems = run_problems(a.report_dir) + problems
    if problems:
        raise Refused(*problems)
    with common.locked(a.report_dir):
        draws, bets = read_draws(a.report_dir), Bets(a.report_dir)
        mine = next((d for d in reversed(draws) if d["list_idx"] == a.list_idx), None)
        changed = difference(amounts(mine["stakes"]), menu) if mine else ""
        if changed and not a.replace:
            raise Refused(f"清單第 {a.list_idx} 款遊戲的投注額跟上次列的不同（{changed}）。再看一次畫面：這次讀錯就改檔案，上次讀錯才加 --replace")
        if changed or not mine:
            mine = draw(a.report_dir, a.list_idx, menu, a.games_left, bets.done())
            common.write_json_atomic(os.path.join(a.report_dir, PLAN), {"draws": [*draws, mine]})
    to_bet = [stake for value, stake in amounts(mine["picked"]).items() if value not in bets.tried[a.list_idx]]
    print(f"清單第 {a.list_idx} 款遊戲可以選的有 {len(menu)} 種，抽到 {'、'.join(mine['picked'])}；還沒下的：{'、'.join(to_bet) or '沒有'}")
    common.emit({"ok": True, "list_idx": a.list_idx, "picked": mine["picked"], "to_bet": to_bet})
    return common.EXIT_OK


# ---------- 還有哪些沒下 ----------
def coverage(report_dir):
    """status 的內容（鍵見檔頭），另外有給人看的 lines；沒有抽測、或紀錄讀不出來就丟 Refused。"""
    problems = run_problems(report_dir)
    if problems:
        raise Refused(*problems)
    draws, bets = read_draws(report_dir), Bets(report_dir)
    last = dict(sorted({d["list_idx"]: d for d in draws}.items()))
    offered, seen = set().union(*(amounts(d["stakes"]) for d in last.values())), bets.done()
    found = {"offered": len(offered), "passed": len(offered & seen)}
    kinds = {kind: defaultdict(list) for kind in {**LEFT, **TOLD}}

    def add(kind, game, stakes, skip):
        """還沒下過的投注額（不在 skip 裡的）記成 kind 這一類；下了但不算下過的、餘額不夠的各有自己的一類。"""
        for value, stake in amounts(stakes).items():
            if value not in skip:
                failed = next((name for name, values in bets.failed(game).items() if value in values), None)
                too_high = kind != "removed" and bets.too_high(game, value)
                kinds[failed or ("over_balance" if too_high else kind)][game].append(stake)
                seen.add(value)

    for game, d in last.items():
        add("to_bet", game, d["picked"], bets.passed[game])
    for game, d in last.items():
        add("never_bet", game, d["stakes"], seen)
    for d in draws:
        add("removed", d["list_idx"], d["stakes"], seen)
    for game in sorted(bets.tried.keys() - last.keys()):  # 沒有抽過的遊戲
        if game in bets.passed:
            kinds["undrawn"][game] = texts(bets.passed[game])
        for kind, values in bets.failed(game).items():
            if values:
                kinds[kind][game] = texts(values)
    found |= {kind: [{"list_idx": game, "stakes": stakes} for game, stakes in games.items()] for kind, games in kinds.items()}
    every = found["offered"] == found["passed"] > 0
    return {"ok": every and not any(found[kind] for kind in LEFT), **found, "lines": lines(found, bets.names)}


def lines(found, names):
    """給人看的說明，一類一句。"""
    def entry(one):
        name = names.get(one["list_idx"])
        return f"清單第 {one['list_idx']} 款遊戲{f'「{name}」' if name else ''} {'、'.join(one['stakes'])}"

    first = f"可以選的有 {found['offered']} 種，下過 {found['passed']} 種" if found["offered"] else "還沒有任何一款遊戲抽過投注額"
    return [f"投注額抽測：{first}"] + [f"{label}：{'；'.join(map(entry, found[kind]))}" for kind, label in {**LEFT, **TOLD}.items() if found[kind]]


def status(a):
    found = coverage(a.report_dir)
    told = found.pop("lines")
    print("\n".join(told), file=sys.stdout if found["ok"] else sys.stderr)
    common.emit(found if found["ok"] else {**found, "problems": told})
    return common.EXIT_OK if found["ok"] else common.EXIT_FAIL


def report(report_dir):
    """報告用（validate_games_jsonl.py）：{"ok", "lines"}。對照不出來也不算下完。"""
    try:
        found = coverage(report_dir)
    except Refused as e:
        return {"ok": False, "lines": list(e.args)}
    return {"ok": found["ok"], "lines": found["lines"]}


# ---------- 命令列 ----------
def environment(a):
    host = a.host.strip().lower()
    if not config.HOST.fullmatch(host):
        raise Refused("--host：只填完整的主機名，不含 https://、通訊埠、路徑；在站點分頁讀 location.hostname 就是")
    test = config.has_test_marker(host)
    common.emit({"ok": True, "test_environment": test, "stake_mode": SAMPLE if test else LOWEST})
    return common.EXIT_OK


def count(text):
    if int(text) < 1:
        raise argparse.ArgumentTypeError("至少是 1")
    return int(text)


def build_parser():
    ap = common.ArgParser(description=__doc__.split("\n")[0])
    actions = ap.add_subparsers(dest="action", required=True)
    p = actions.add_parser("environment", help="站點是不是測試環境、stake_mode 要寫哪一種")
    p.add_argument("--host", required=True, help="站點分頁的 location.hostname")
    p.set_defaults(do=environment)
    p = actions.add_parser("pick", help="替一款遊戲抽投注額")
    p.add_argument("--report-dir", required=True, help="run 資料夾")
    p.add_argument("--list-idx", type=count, required=True, help="這款遊戲的清單序")
    p.add_argument("--stakes-file", required=True, help="這款遊戲可以選的每一種投注額（JSON 陣列，由低到高）")
    p.add_argument("--games-left", type=count, required=True, help="還沒抽過的遊戲有幾款，包含這一款")
    p.add_argument("--replace", action="store_true", help="上次列的投注額讀錯了，照這次的重抽")
    p.set_defaults(do=pick)
    p = actions.add_parser("status", help="還有哪些投注額沒下")
    p.add_argument("--report-dir", required=True, help="run 資料夾")
    p.set_defaults(do=status)
    return ap


def main(argv=None):
    common.setup_io()
    a = build_parser().parse_args(argv)
    try:
        return a.do(a)
    except Refused as e:
        return common.fail(list(e.args))
    except OSError as e:
        return common.fail([common.cannot_write(e)])


if __name__ == "__main__":
    sys.exit(main())
