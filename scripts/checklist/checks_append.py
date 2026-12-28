#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""checks_append.py — 寫入測試結果與測試人員的決定。checks.jsonl 與 plan-changes.jsonl 只能由這支程式寫，寫過的行不改不刪。

用法：
  python3 scripts/checklist/checks_append.py row        --session <資料夾> --file <一筆結果的 JSON 檔>
  python3 scripts/checklist/checks_append.py ruling     --session <資料夾> --item <識別碼> --provider <遊戲商> [--game <遊戲> | --entrance <入口>]
                                                        (--verdict <結果> | --answer <答案>) --quote <原話> [--remember]
  python3 scripts/checklist/checks_append.py skip       --session <資料夾> --item <識別碼> [--provider <遊戲商>] --quote <原話>
  python3 scripts/checklist/checks_append.py substitute --session <資料夾> --provider <遊戲商> --from <遊戲> --to <替補遊戲>
  python3 scripts/checklist/checks_append.py void-line  --session <資料夾> --line <行號> --quote <原話>

每次寫入前都核對計畫的確認紀錄（plan_approve.approved）；確認後改過任何東西就不能寫。

各動作：
  - row：一次觀測的結果，每測完一項就寫，不累積。時間與編號由程式給。證據檔要在 evidence/ 裡、是這次測試產生的；
    同一張截圖不能當成同一項的第二次觀測。由 case 判定的項目沒有自己的結果列。
  - ruling：測試人員的裁決。沒有任何觀測的不能裁決。不指定遊戲或入口時，裁決的是整項。事前確認裁決的是答案。
    --remember 只用在「無此功能」：以後同站同遊戲商不用再問，記在共用資料夾的 decisions.json。
  - skip：測試人員中途決定這次不測某一項。
  - substitute：一款遊戲三次都打不開，換下一款替補；替補要照計畫的順序用。
  - void-line：checks.jsonl 有一行因為當機寫到一半、讀不出來。測試人員同意後作廢，才不會一直擋著完成。

最後一行輸出 {"ok": true, …}；row 與 ruling 附編號 seq。
退出碼：0 已寫入；2 不能寫（沒有寫入任何東西）。
"""
import os
import sys

import build_snapshot
import common
import kinds
import plan_approve
from plan_validate import SOURCES, names_with_role
from shapes import has_shape, is_count, is_list_of, is_text, is_text_or_none, is_texts, one_of

CHECKS = "checks.jsonl"
CHANGES = "plan-changes.jsonl"
DECISIONS = "decisions.json"
LAUNCH_FAILURES = 3  # 打不開幾次才能換替補

OPTIONAL_OBSERVED = {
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
    "method": one_of(SOURCES),
    "reason_code": is_text_or_none,
    "note": is_text,
}


class Refused(Exception):
    """不能寫入。參數是給使用者看的說明，一個參數一條。"""


def require(condition, message):
    if not condition:
        raise Refused(message)


# ---- 記住的「這間遊戲商沒有這個功能」 ----


def decision_key(site_label, provider, item_hash):
    return f"{site_label}|{provider}|{item_hash}"


def read_decisions():
    path = os.path.join(common.home_dir(), DECISIONS)
    return common.read_json(path) if os.path.exists(path) else {"schema": 1, "no_feature": {}}


def remember_no_feature(key, quote):
    decisions = read_decisions()
    decisions["no_feature"][key] = {"quote": quote, "at": common.now_ts()}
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

    def answered_by_cases(self, entry):
        return self.index[entry["id"]]["section"] == "item" and not entry["own_test"]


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


def same_observation(row, new):
    return (row["item_id"], row["provider"], row["target"]) == (new["item_id"], new["provider"], new["target"])


def about_evidence(session, row):
    """每個證據檔的位置、時間、雜湊。不在這次資料夾、不是這次產生、或已經用過的都擋下。"""
    created = common.epoch_of(common.read_session(session.folder, "session.json")["created_at"])
    used = {used["path"] for earlier in session.rows if same_observation(earlier, row) for used in earlier["evidence"]}
    found = []
    for name in row["evidence"]:
        inside = name.startswith("evidence/") and ".." not in name.split("/") and not set(name) & set("\\:")
        require(inside, f"證據檔要在這次資料夾的 evidence/ 裡，寫成 evidence/<檔名>：{name}")
        path = session.path(name)
        require(os.path.isfile(path), f"沒有這個證據檔：{name}")
        changed_at = os.path.getmtime(path)
        require(changed_at >= created, f"證據檔比這次測試的建立時間還早：{name}")
        require(name not in used, f"這個證據檔已經用在同一項的另一次觀測，要重新操作、重新截圖：{name}")
        found.append({"path": name, "mtime": common.ts_of(changed_at), "mtime_epoch": changed_at, "sha256": common.sha256_file(path)})
    return found


def do_row(session, a):
    row = common.read_json(a.file)
    require(has_shape(row, ROW_SHAPE), f"{a.file} 缺少欄位，或欄位的型態不對（欄位見 docs/checklist-run.md）")
    row = {key: row[key] for key in ROW_SHAPE}
    entry = session.tested_entry(row["item_id"])
    if session.answered_by_cases(entry):
        raise Refused(f"{row['item_id']} 由 case 判定，請把結果記在 {'、'.join(entry['derive_from'])}")
    provider = session.provider_for(row["item_id"], row["provider"])
    require(row["platform"] == "PC", "platform 只能是 PC")
    require(row["kind"] == entry["kind"], f"檢查種類跟計畫不同，計畫是 {entry['kind']}")
    allowed = ("answered",) if entry["kind"] == "precheck" else kinds.VERDICTS
    require(row["verdict"] in allowed, f"verdict 只能是 {'、'.join(allowed)}")
    check_target(entry, provider, row["target"])
    files = len(row["evidence"])
    require(all(0 <= place["evidence"] < files for place in row["observed"].get("searched", [])), "searched 的 evidence 要是證據檔的順序，從 0 起")
    row["evidence"] = about_evidence(session, row)
    common.append_jsonl(session.path(CHECKS), {"type": "row", "seq": session.next_seq, "ts": common.now_ts(), "scope": entry["scope"], **row})
    return {"seq": session.next_seq}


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


def rows_behind(session, entry, a):
    """裁決依據的結果列。不指定對象時是整項：全檢表項目也算它的 case。"""
    if a.game is not None or a.entrance is not None:
        target = {"game": a.game, "entrance": a.entrance}
        return target, [row["seq"] for row in session.rows if (row["item_id"], row["provider"], row["target"]) == (a.item, a.provider, target)]
    items = {a.item, *(entry["derive_from"] if session.index[a.item]["section"] == "item" else [])}
    return {"game": None, "entrance": None}, [row["seq"] for row in session.rows if row["item_id"] in items and row["provider"] == a.provider]


def do_ruling(session, a):
    require(a.quote.strip(), "--quote：要照抄測試人員的原話")
    entry = session.tested_entry(a.item)
    provider = session.provider_for(a.item, a.provider)
    verdict, answer = ruled_value(session, a)
    require(not a.remember or verdict == "no_feature", "--remember 只能用在 no_feature")
    target, based_on = rows_behind(session, entry, a)
    if target != {"game": None, "entrance": None}:
        check_target(entry, provider, target)
    require(based_on, f"{a.item} 還沒有任何觀測，不能裁決；這次不測的話用 skip")
    common.append_jsonl(session.path(CHECKS), {
        "type": "ruling", "seq": session.next_seq, "ts": common.now_ts(), "item_id": a.item, "provider": a.provider, "target": target,
        "scope": entry["scope"], "verdict": verdict, "answer": answer, "quote": a.quote, "based_on_seq": based_on})
    if a.remember:
        site = common.read_session(session.folder, "config.json")["site"]["label"]
        remember_no_feature(decision_key(site, a.provider, session.index[a.item]["hash"]), a.quote)
    return {"seq": session.next_seq}


# ---- 少測、替補、作廢 ----


def do_skip(session, a):
    require(a.quote.strip(), "--quote：要照抄測試人員的原話")
    require(a.item in session.index, f"清單裡沒有 {a.item}")
    if a.provider is not None:
        session.provider_for(a.item, a.provider)
    common.append_jsonl(session.path(CHANGES), {"type": "skip", "ts": common.now_ts(), "item_id": a.item, "provider": a.provider, "quote": a.quote})
    return {}


def launch_failures(session, provider, game):
    """「開啟遊戲」的項目在這款遊戲未通過幾次。"""
    launch = {entry["id"] for entry in session.entries.values() if entry["is_launch"]}
    return sum(row["item_id"] in launch and row["provider"] == provider and row["target"]["game"] == game and row["verdict"] == "fail"
               for row in session.rows)


def do_substitute(session, a):
    provider = session.providers.get(a.provider)
    require(provider, f"計畫沒有遊戲商「{a.provider}」")
    used = [change["to"] for change in common.read_jsonl(session.path(CHANGES))[0]
            if change["type"] == "substitute" and change["provider"] == a.provider]
    require(a.from_game in names_with_role(provider, "main") + used, f"「{a.from_game}」不是這次要測的主要遊戲")
    times = launch_failures(session, a.provider, a.from_game)
    require(times >= LAUNCH_FAILURES, f"「{a.from_game}」開啟遊戲未通過 {times} 次，要 {LAUNCH_FAILURES} 次才能換替補")
    left = [game for game in names_with_role(provider, "backup") if game not in used]
    require(left, "計畫的替補遊戲都用完了，請問測試人員要換哪一款")
    require(a.to_game == left[0], f"替補要照計畫的順序用，下一款是「{left[0]}」")
    change = {"type": "substitute", "ts": common.now_ts(), "provider": a.provider, "from": a.from_game, "to": a.to_game}
    common.append_jsonl(session.path(CHANGES), change)
    return {}


def do_void_line(session, a):
    require(a.quote.strip(), "--quote：要照抄測試人員的原話")
    line = next((line for line in common.jsonl_lines(session.path(CHECKS)) if line[0] == a.line), None)
    require(line, f"{CHECKS} 沒有第 {a.line} 行")
    _, raw, record = line
    require(record is None, f"第 {a.line} 行讀得出來，不能作廢")
    common.append_jsonl(session.path(CHECKS), {
        "type": "void_line", "ts": common.now_ts(), "line": a.line, "line_sha256": common.sha256_bytes(raw), "quote": a.quote})
    return {}


def build_parser():
    ap = common.ArgParser(description=__doc__.split("\n")[0])
    actions = ap.add_subparsers(dest="action", required=True)

    def action(name, do, text):
        p = actions.add_parser(name, help=text)
        p.add_argument("--session", required=True, help="session_init.py 建立的資料夾")
        p.set_defaults(do=do)
        return p

    p = action("row", do_row, "寫入一次觀測的結果")
    p.add_argument("--file", required=True, help="結果的 JSON 檔")
    p = action("ruling", do_ruling, "寫入測試人員的裁決")
    p.add_argument("--item", required=True, help="清單的識別碼")
    p.add_argument("--provider", required=True, help="遊戲商")
    where = p.add_mutually_exclusive_group()
    where.add_argument("--game", help="只裁決這款遊戲；不寫就是整項")
    where.add_argument("--entrance", help="只裁決這個入口；不寫就是整項")
    p.add_argument("--verdict", help="結果")
    p.add_argument("--answer", help="事前確認的答案")
    p.add_argument("--quote", required=True, help="測試人員的原話")
    p.add_argument("--remember", action="store_true", help="無此功能：以後同站同遊戲商不用再問")
    p = action("skip", do_skip, "測試人員決定這次不測某一項")
    p.add_argument("--item", required=True, help="清單的識別碼")
    p.add_argument("--provider", help="只有這間遊戲商不測；不寫就是全部")
    p.add_argument("--quote", required=True, help="測試人員的原話")
    p = action("substitute", do_substitute, "打不開的遊戲換成替補")
    p.add_argument("--provider", required=True, help="遊戲商")
    p.add_argument("--from", dest="from_game", required=True, help="打不開的遊戲")
    p.add_argument("--to", dest="to_game", required=True, help="替補遊戲")
    p = action("void-line", do_void_line, "作廢讀不出來的一行")
    p.add_argument("--line", type=int, required=True, help="行號，從 1 起")
    p.add_argument("--quote", required=True, help="測試人員的原話")
    return ap


def main(argv=None):
    common.setup_io()
    a = build_parser().parse_args(argv)
    try:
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
