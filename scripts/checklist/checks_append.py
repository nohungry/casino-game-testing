#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""checks_append.py — 寫入測試結果與測試人員的決定。checks.jsonl 與 plan-changes.jsonl 只能由這支程式寫，寫過的行不改不刪。

用法：
  python3 scripts/checklist/checks_append.py row        --session <資料夾> --file <一筆結果的 JSON 檔>
  python3 scripts/checklist/checks_append.py ruling     --session <資料夾> --item <識別碼> --provider <遊戲商> [--game <遊戲> | --entrance <入口>]
                                                        (--verdict <結果> | --answer <答案>) [--remember]
  python3 scripts/checklist/checks_append.py skip       --session <資料夾> --item <識別碼> [--provider <遊戲商>]
  python3 scripts/checklist/checks_append.py unskip     --session <資料夾> --item <識別碼> [--provider <遊戲商>]
  python3 scripts/checklist/checks_append.py substitute --session <資料夾> --provider <遊戲商> --from <遊戲> --to <替補遊戲>
  python3 scripts/checklist/checks_append.py void-line  --session <資料夾> [--log <紀錄檔>] --line <行號>

ruling、skip、unskip、void-line 要有測試人員的原話，照抄，由標準輸入送。
每次寫入前都核對計畫的確認紀錄（plan_approve.approved）；確認後改過任何東西就不能寫。別的程式正在寫同一個資料夾時，等它寫完。

各動作：
  - row：一次觀測的結果，每測完一項就寫，不累積。時間與編號由程式給。證據檔要是 evidence/ 裡、這次測試產生的截圖；
    同一張截圖不能當成同一項的第二次觀測。由 case 判定的項目沒有自己的結果列。
  - ruling：測試人員的裁決。沒有任何觀測的不能裁決。不指定遊戲或入口時，裁決的是整項。事前確認裁決的是答案。
    當時依據的結果列、整項包含哪些部分，一起記下來；之後有變化就要重新確認。
    --remember 只用在整項「無此功能」：以後同站同遊戲商不用再問，記在共用資料夾的 decisions.json。之後對這一項有別的裁決，就不再記著。
  - skip：測試人員中途決定這次不測某一項。之後就不能寫它的結果與裁決；unskip 改回要測。
  - substitute：一款遊戲三次都打不開（同一個「開啟遊戲」的項目算數的未通過，打得開以後重新算），換下一款替補；
    最後一次打得開，或測試人員裁決打得開的，不能換。替補要照計畫的順序用。
  - void-line：紀錄檔有一行因為當機寫到一半、讀不出來。測試人員同意後作廢，才不會一直擋著完成。

最後一行輸出 {"ok": true, …}；row 與 ruling 附編號 seq。
退出碼：0 已寫入；2 不能寫（沒有寫入任何東西）。
"""
import os
import sys

import build_snapshot
import checks_validate
import common
import kinds
import plan_approve
from checks_validate import AUDITS, CHANGES, CHECKS, LOGS
from common import Refused
from shapes import has_shape, is_count, is_evidence_path, is_list_of, is_text, is_text_or_none, is_texts
from states import as_ruled
from targets import NO_TARGET, ProviderTargets, answered_by_cases, basis_of

DECISIONS = "decisions.json"
LAUNCH_FAILURES = 3  # 打不開幾次才能換替補
# 截圖檔固定的開頭，依副檔名
IMAGE_STARTS = {".png": b"\x89PNG\r\n\x1a\n", ".jpg": b"\xff\xd8\xff", ".jpeg": b"\xff\xd8\xff", ".webp": b"RIFF"}

OPTIONAL_OBSERVED = {
    "looked_at": is_text_or_none,
    "seen": is_text_or_none,
    "answer": is_text_or_none,
    "searched": is_list_of({"place": is_text, "evidence": is_count}),
    "a": lambda value: has_shape(value, {"where": is_text, "text": is_text}),
    "b": lambda value: has_shape(value, {"where": is_text, "text": is_text}),
}


def is_observed(value):
    return isinstance(value, dict) and all(check(value[key]) for key, check in OPTIONAL_OBSERVED.items() if key in value)


ROW_SHAPE = {
    "item_id": is_text,
    "provider": is_text,
    "platform": is_text,
    "target": lambda value: has_shape(value, {"game": is_text_or_none, "entrance": is_text_or_none}),
    "kind": is_text,
    "verdict": is_text,
    "observed": is_observed,
    "evidence": is_texts,
    "reason_code": is_text_or_none,
    "note": is_text,
}


def require(condition, message):
    if not condition:
        raise Refused(message)


# ---- 記住的「這間遊戲商沒有這個功能」 ----


def decision_key(site_label, provider, item_hash):
    return f"{site_label}|{provider}|{item_hash}"


def read_decisions():
    """記住的決定；還沒有這個檔案時是空的。檔案壞了就丟 Refused，說出是哪一個檔案。"""
    path = os.path.join(common.home_dir(), DECISIONS)
    if not os.path.exists(path):
        return {"schema": 1, "no_feature": {}}
    try:
        decisions = common.read_json(path)
    except ValueError:
        decisions = None
    if not has_shape(decisions, {"no_feature": lambda value: isinstance(value, dict)}):
        raise Refused(f"{path} 壞了，讀不出以前記住的決定；把這個檔案改名後再執行一次，記住的決定會重新問測試人員")
    return decisions


def remember_no_feature(key, quote):
    with common.locked_home():
        decisions = read_decisions()
        decisions["no_feature"][key] = {"quote": quote, "at": common.now_ts()}
        common.write_json_atomic(os.path.join(common.home_dir(), DECISIONS), decisions)


def forget_no_feature(key):
    """測試人員後來說的不是「沒有這個功能」，以前記住的就不再適用。"""
    with common.locked_home():
        decisions = read_decisions()
        if decisions["no_feature"].pop(key, None):
            common.write_json_atomic(os.path.join(common.home_dir(), DECISIONS), decisions)


class Session:
    """寫入前要核對的東西：計畫、清單、已經寫過的紀錄。"""

    def __init__(self, folder):
        self.folder = folder
        plan = common.read_session(folder, "plan.json")
        self.entries = {entry["id"]: entry for entry in plan["entries"]}
        self.providers = {provider["name"]: provider for provider in plan["providers"]}
        self.snapshot = common.read_session(folder, "lists", "test-list.json")
        self.index = build_snapshot.index_items(self.snapshot)
        records = common.read_jsonl(self.path(CHECKS))[0]
        self.rows = [record for record in records if record["type"] == "row"]
        self.next_seq = max((record.get("seq", 0) for record in records), default=0) + 1
        self.changes = common.read_jsonl(self.path(CHANGES))[0]

    def path(self, name):
        return os.path.join(self.folder, name)

    def tested_entry(self, item_id):
        """計畫裡這一項；清單沒有、或計畫沒有要測，都擋下。"""
        require(item_id in self.index, f"清單裡沒有 {item_id}")
        entry = self.entries.get(item_id)
        require(entry and entry["will_test"], f"計畫沒有要測 {item_id}；要測的話先改計畫、重新確認")
        return entry

    def provider_for(self, item_id, name):
        provider = self.providers.get(name)
        require(provider, f"計畫沒有遊戲商「{name}」")
        require(build_snapshot.applies(self.snapshot, item_id, provider), f"{item_id} 不適用「{name}」")
        return provider

    def targets(self, provider):
        """這間遊戲商現在要測的對象（targets.py）。"""
        return ProviderTargets(self, self.providers[provider])

    def refuse_skipped(self, item_id, provider):
        """指定不測的項目，寫了結果或裁決也不會算，所以不收。"""
        skip = self.targets(provider).skip_of(item_id)
        if skip:
            raise Refused(f"測試人員決定過這次不測 {item_id}：「{common.norm(skip['quote'])}」；測試人員說要測的話，先用 unskip")

    def checked_rows(self, provider):
        """這間遊戲商的結果列，算過算不算數、結果是什麼（checks_validate 的格式）。"""
        return [row for row in checks_validate.validate(self.folder)["rows"] if row["key"][1] == provider]

    def append(self, kind, entry, content):
        """在 checks.jsonl 加一筆結果或裁決，附上編號、時間、這一項現在的名稱、內容與判斷方式。"""
        item = self.index[entry["id"]]
        basis = {"label": item["label"], "scope": entry["scope"], "basis_sha256": basis_of(item, entry)}
        common.append_jsonl(self.path(CHECKS), {"type": kind, "seq": self.next_seq, "ts": common.now_ts(), **basis, **content})
        return {"seq": self.next_seq}

    def change(self, kind, **content):
        """在 plan-changes.jsonl 加一筆。"""
        common.append_jsonl(self.path(CHANGES), {"type": kind, "ts": common.now_ts(), **content})
        return {}


def check_target(entry, provider, target):
    """對象要符合這一項的範圍，而且在計畫裡。"""
    games, entrances = [game["name"] for game in provider["games"]], [entrance["id"] for entrance in provider["entrances"]]
    game, entrance = target["game"], target["entrance"]
    if entry["scope"] == "game":
        require(entrance is None and game in games, f"{entry['id']} 是逐款遊戲測的，要指定計畫裡的一款遊戲")
    elif entry["scope"] == "entrance":
        require(game is None and entrance in entrances, f"{entry['id']} 是逐個入口測的，要指定計畫裡的一個入口")
    else:
        require(game is None and entrance is None, f"{entry['id']} 是整間遊戲商測一次，不能指定遊戲或入口")


# ---- 結果列 ----


def about_same(row, new):
    """兩筆是不是同一項、同一個對象的觀測。"""
    return (row["item_id"], row["provider"], row["target"]) == (new["item_id"], new["provider"], new["target"])


def is_image(path):
    """副檔名是截圖的格式，內容的開頭也是那一種。"""
    start = IMAGE_STARTS.get(os.path.splitext(path)[1].lower())
    if not start:
        return False
    with open(path, "rb") as f:
        return f.read(len(start)) == start


def about_evidence(session, row):
    """每個證據檔的位置、時間、雜湊。不在這次資料夾、不是這次產生的截圖、或已經用過的都擋下。"""
    created = common.epoch_of(common.read_session(session.folder, "session.json")["created_at"])
    used = [file for earlier in session.rows if about_same(earlier, row) for file in earlier["evidence"]]
    used_names = {os.path.normcase(file["path"]) for file in used}
    used_shots = {(file["sha256"], file["mtime_epoch"]) for file in used}  # 換檔名、換寫法的同一張截圖
    found = []
    for name in row["evidence"]:
        require(is_evidence_path(name), f"證據檔要在這次資料夾的 evidence/ 裡，寫成 evidence/<檔名>：{name}")
        path = session.path(name)
        require(os.path.isfile(path), f"沒有這個證據檔：{name}")
        require(is_image(path), f"證據檔要是截圖（png、jpg、webp）：{name}")
        changed_at, sha256 = os.path.getmtime(path), common.sha256_file(path)
        require(changed_at >= created, f"證據檔比這次測試的建立時間還早：{name}")
        reused = os.path.normcase(name) in used_names or (sha256, changed_at) in used_shots
        require(not reused, f"這張截圖已經用在同一項的另一次觀測，要重新操作、重新截圖，存成新的檔名：{name}")
        found.append({"path": name, "mtime": common.ts_of(changed_at), "mtime_epoch": changed_at, "sha256": sha256})
    return found


def do_row(session, a):
    row = common.read_json(a.file)
    require(has_shape(row, ROW_SHAPE), f"{a.file} 缺少欄位，或欄位的型態不對（欄位見 docs/checklist-run.md）")
    row = {**{key: row[key] for key in ROW_SHAPE}, "target": {key: row["target"][key] for key in NO_TARGET}}  # 其他的鍵不管
    entry = session.tested_entry(row["item_id"])
    if answered_by_cases(session.index[entry["id"]], entry):
        raise Refused(f"{row['item_id']} 由 case 判定，請把結果記在 {'、'.join(entry['derive_from'])}")
    provider = session.provider_for(row["item_id"], row["provider"])
    session.refuse_skipped(row["item_id"], row["provider"])
    require(row["platform"] == "PC", "platform 只能是 PC")
    require(row["kind"] == entry["kind"], f"檢查種類跟計畫不同，計畫是 {entry['kind']}")
    allowed = ("answered",) if entry["kind"] == "precheck" else kinds.VERDICTS
    require(row["verdict"] in allowed, f"verdict 只能是 {'、'.join(allowed)}")
    check_target(entry, provider, row["target"])
    files = len(row["evidence"])
    require(all(0 <= place["evidence"] < files for place in row["observed"].get("searched", [])), "searched 的 evidence 要是證據檔的順序，從 0 起")
    row["evidence"] = about_evidence(session, row)
    return session.append("row", entry, {**row, "method": entry["method"]["source"]})


# ---- 裁決 ----


def ruled_value(session, a):
    """裁決的（結果, 答案）。事前確認用 --answer，其他用 --verdict。"""
    item = session.index[a.item]
    if item["section"] != "precheck":
        require(a.answer is None and a.verdict in kinds.VERDICTS, f"--verdict 只能是 {'、'.join(kinds.VERDICTS)}；--answer 只用在事前確認")
        return a.verdict, None
    question = next(q for q in session.snapshot["checklists"][item["type"]]["prechecks"] if q["id"] == a.item)
    answers = kinds.allowed_answers(question)
    require(a.verdict is None and a.answer in answers, f"事前確認要用 --answer，只能是 {'、'.join(answers)}")
    return "answered", a.answer


def rows_behind(session, entry, a, target):
    """裁決依據的結果列。裁決整項時，全檢表項目也算它的 case。"""
    rows = session.checked_rows(a.provider)
    if target != NO_TARGET:
        return [row for row in rows if row["key"] == [a.item, a.provider, target["game"], target["entrance"]]]
    items = {a.item, *(entry["derive_from"] if session.index[a.item]["section"] == "item" else [])}
    return [row for row in rows if row["key"][0] in items]


def do_ruling(session, a):
    entry = session.tested_entry(a.item)
    provider = session.provider_for(a.item, a.provider)
    session.refuse_skipped(a.item, a.provider)
    verdict, answer = ruled_value(session, a)
    target = {"game": a.game, "entrance": a.entrance}
    whole = target == NO_TARGET
    require(not a.remember or (whole and verdict == "no_feature"), "--remember 只能用在整項的 no_feature，不能只指定一款遊戲或一個入口")
    if not whole:
        check_target(entry, provider, target)
    rows = rows_behind(session, entry, a, target)
    observed = any(row["evidence"] and "entry_changed" not in row["problems"] for row in rows)
    require(observed, f"{a.item} 還沒有任何附截圖的觀測（清單或計畫改過以前的不算），不能裁決；這次不測的話用 skip")
    key = decision_key(common.read_session(session.folder, "config.json")["site"]["label"], a.provider, session.index[a.item]["hash"])
    if a.remember:  # 先改記住的決定；寫不進去就連裁決都不寫。只改了決定、沒寫裁決時，再執行一次就好
        remember_no_feature(key, a.quote)
    elif verdict != "no_feature":
        forget_no_feature(key)
    audits = common.read_jsonl(session.path(AUDITS))[0]
    return session.append("ruling", entry, {
        "item_id": a.item, "provider": a.provider, "target": target, "verdict": verdict, "answer": answer, "quote": a.quote,
        "covers": session.targets(a.provider).covers(a.item) if whole else None, "based_on": [as_ruled(row, audits) for row in rows]})


# ---- 少測、替補、作廢 ----


def about_item(session, a):
    """不測或要測的紀錄內容。case 只有編號，所以連名稱與內容的雜湊一起記：清單改過，這個決定就不適用。"""
    item = session.index[a.item]
    return {"item_id": a.item, "label": item["label"], "item_hash": item["hash"], "provider": a.provider, "quote": a.quote}


def do_skip(session, a):
    require(a.item in session.index, f"清單裡沒有 {a.item}")
    if a.provider is not None:
        session.provider_for(a.item, a.provider)
    return session.change("skip", **about_item(session, a))


def do_unskip(session, a):
    if a.provider is not None:
        session.provider_for(a.item, a.provider)
    names = session.providers if a.provider is None else [a.provider]
    if not any(session.targets(name).skip_of(a.item) for name in names):
        session.tested_entry(a.item)  # 計畫裡就不測的，要改計畫、重新確認
        raise Refused(f"{a.item} 現在沒有「這次不測」的決定，不用改")
    return session.change("unskip", **about_item(session, a))


def times_not_opened(events):
    """「開啟遊戲」的一項在一款遊戲打不開幾次；最後打得開就是 None。events 依先後是（結果, 是不是測試人員的裁決）。

    打得開以後重新算：未通過三次、又通過一次，不是打不開。測試人員說打不開時，之前的未通過全部算。
    """
    times, since_opened, opened = 0, 0, False
    for verdict, by_tester in events:
        if verdict == "pass":
            since_opened, opened = 0, True
        elif by_tester:
            since_opened, opened = times, False
        elif verdict == "fail":
            times, since_opened, opened = times + 1, since_opened + 1, False
    return None if opened else since_opened


def launch_failures(session, provider, game):
    """「開啟遊戲」的項目在這款遊戲打不開幾次；有好幾個這種項目時取最多的，不加在一起。打得開、或這種項目都指定不測時丟 Refused。

    打得開的那一次，截圖後來被改過或不見了也算：不能因為少了截圖，就變成打不開。
    對整項裁決未通過不算對這款的裁決：說的可能是別款遊戲。
    """
    this_game = {"game": game, "entrance": None}
    launch = [entry["id"] for entry in session.entries.values() if entry["is_launch"]]
    used = [item_id for item_id in launch if not session.targets(provider).skip_of(item_id)]
    if launch and not used:
        session.refuse_skipped(launch[0], provider)
    checked = checks_validate.validate(session.folder)
    times = [0]
    for item_id in used:
        rows = [(row["seq"], row["verdict"], False) for row in checked["rows"]
                if row["key"] == [item_id, provider, game, None] and (row["valid"] or row["verdict"] == "pass")]
        rulings = [(ruling["seq"], ruling["verdict"], True) for ruling in checked["rulings"] if (ruling["item_id"], ruling["provider"]) == (item_id, provider)
                   and (ruling["target"] == this_game or ruling["target"] == NO_TARGET and ruling["verdict"] == "pass")]
        times.append(times_not_opened([event for _, *event in sorted(rows + rulings)]))
    if None in times:
        raise Refused(f"「{game}」打得開（最後一次通過，或測試人員裁決通過），不能換替補。之後又打不開的話，重新開啟、再有 {LAUNCH_FAILURES} 次未通過才能換；"
                      f"已經有 {LAUNCH_FAILURES} 次未通過、測試人員說打不開的，先用 ruling 記下這款未通過")
    return max(times)


def do_substitute(session, a):
    require(a.provider in session.providers, f"計畫沒有遊戲商「{a.provider}」")
    targets = session.targets(a.provider)
    replaced = {change["from"]: change["to"] for change in targets.substitutes}
    require(a.from_game not in replaced, f"「{a.from_game}」已經換成「{replaced.get(a.from_game)}」；替補也打不開的話，--from 寫替補的名稱")
    require(a.from_game in targets.games(), f"「{a.from_game}」不是這次要測的主要遊戲")
    times = launch_failures(session, a.provider, a.from_game)
    require(times >= LAUNCH_FAILURES, f"「{a.from_game}」開啟遊戲未通過 {times} 次（打得開以後重新算），要 {LAUNCH_FAILURES} 次才能換替補")
    left = targets.unused_backups()
    require(left, "計畫的替補遊戲都用完了，請問測試人員要換哪一款")
    require(a.to_game == left[0], f"替補要照計畫的順序用，下一款是「{left[0]}」")
    return session.change("substitute", **{"provider": a.provider, "from": a.from_game, "to": a.to_game})


def do_void_line(session, a):
    line = next((line for line in common.jsonl_lines(session.path(a.log)) if line[0] == a.line), None)
    require(line, f"{a.log} 沒有第 {a.line} 行")
    _, raw, record = line
    require(record is None, f"{a.log} 第 {a.line} 行讀得出來，不能作廢")
    common.append_jsonl(session.path(CHECKS), {
        "type": "void_line", "ts": common.now_ts(), "log": a.log, "line": a.line, "line_sha256": common.sha256_bytes(raw), "quote": a.quote})
    return {}


def build_parser():
    ap = common.ArgParser(description=__doc__.split("\n")[0])
    actions = ap.add_subparsers(dest="action", required=True)

    def action(name, do, text, words=True):
        """words 是要有測試人員的原話。"""
        p = actions.add_parser(name, help=text)
        p.add_argument("--session", required=True, help="session_init.py 建立的資料夾")
        p.set_defaults(do=do, words=words)
        return p

    p = action("row", do_row, "寫入一次觀測的結果", words=False)
    p.add_argument("--file", required=True, help="結果的 JSON 檔")
    p = action("ruling", do_ruling, "寫入測試人員的裁決")
    p.add_argument("--item", required=True, help="清單的識別碼")
    p.add_argument("--provider", required=True, help="遊戲商")
    where = p.add_mutually_exclusive_group()
    where.add_argument("--game", help="只裁決這款遊戲；不寫就是整項")
    where.add_argument("--entrance", help="只裁決這個入口；不寫就是整項")
    p.add_argument("--verdict", help="結果")
    p.add_argument("--answer", help="事前確認的答案")
    p.add_argument("--remember", action="store_true", help="無此功能：以後同站同遊戲商不用再問")
    for name, do, text in (("skip", do_skip, "測試人員決定這次不測某一項"), ("unskip", do_unskip, "測試人員決定改回要測")):
        p = action(name, do, text)
        p.add_argument("--item", required=True, help="清單的識別碼")
        p.add_argument("--provider", help="只有這間遊戲商；不寫就是全部")
    p = action("substitute", do_substitute, "打不開的遊戲換成替補", words=False)
    p.add_argument("--provider", required=True, help="遊戲商")
    p.add_argument("--from", dest="from_game", required=True, help="打不開的遊戲")
    p.add_argument("--to", dest="to_game", required=True, help="替補遊戲")
    p = action("void-line", do_void_line, "作廢讀不出來的一行")
    p.add_argument("--log", choices=LOGS, default=CHECKS, help=f"哪一個紀錄檔（預設 {CHECKS}）")
    p.add_argument("--line", type=int, required=True, help="行號，從 1 起")
    return ap


def main(argv=None):
    common.setup_io()
    a = build_parser().parse_args(argv)
    try:
        a.quote = common.read_words() if a.words else None  # 原話先讀完才開始鎖，等輸入時不擋著別的程式
        with common.locked(a.session):
            codes = plan_approve.approved(a.session)
            if codes:
                return common.fail(codes, labels=plan_approve.LABELS)
            result = a.do(Session(a.session), a)
    except Refused as e:
        return common.fail(list(e.args))
    except (OSError, ValueError, KeyError, TypeError) as e:
        return common.fail([f"讀不到需要的檔案，或內容不對（{type(e).__name__}：{e}）"])
    common.emit({"ok": True, **result})
    return common.EXIT_OK


if __name__ == "__main__":
    sys.exit(main())
