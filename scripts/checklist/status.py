#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""status.py — 從紀錄重新算出每一項的狀態與每間遊戲商的完成度，寫成 status.json。完成度只由這裡算，不手寫。

用法：
  python3 scripts/checklist/status.py --session <測試階段資料夾>
  python3 scripts/checklist/status.py --list [--root reports]        列出每一次測試的資料夾、有沒有確認、完成度，新的在前面

一項的狀態怎麼決定見 states.py。這裡處理的是：
  - 要測哪些對象：逐款遊戲的項目看主要遊戲（打不開的換成替補）；「開啟遊戲」的項目另外保留原本打不開的那一款；
    逐個入口的項目只看主要入口，其他入口另外列出、不影響結果。
  - 測試人員指定不測、計畫不測、對整項的裁決。
  - 全檢表的項目由自己的結果與 derive_from 的 case 合起來判定。
  - 事前確認答「是」的功能，相關項目不能整間填無此功能。

完成度：
  - complete：每一項都有結果。
  - complete_with_exclusions：除了測試人員指定不測的，每一項都有結果。
  - incomplete：其餘。計畫在確認後被改過、紀錄有讀不出來的行，也是這一種。

最後一行輸出 {"ok", "providers": {遊戲商: {"completion", "counts"}}}，或 {"ok", "sessions": […]}。
退出碼：0 成功；2 檔案讀不到。
"""
import os
import sys

import build_snapshot
import checks_append
import checks_validate
import common
import plan_approve
from audit import LOG as AUDIT_LOG
from plan_validate import names_with_role
from states import OPEN, REASON_LABELS, RESULTS, STATE_LABELS, STATES, combine, roll_up, target_state  # noqa: F401（其他程式由這裡取用）

OUTPUT = "status.json"
NO_TARGET = {"game": None, "entrance": None}


class Data:
    """算狀態需要的全部檔案。"""

    def __init__(self, session):
        self.session = session
        self.plan = common.read_session(session, "plan.json")
        self.entries = {entry["id"]: entry for entry in self.plan["entries"]}
        self.snapshot = common.read_session(session, "lists", "test-list.json")
        self.index = build_snapshot.index_items(self.snapshot)
        self.site = common.read_session(session, "config.json")["site"]["label"]
        self.checks = checks_validate.validate(session)
        self.audits = common.read_jsonl(os.path.join(session, AUDIT_LOG))[0]
        self.changes = common.read_jsonl(os.path.join(session, checks_append.CHANGES))[0]
        self.no_feature = checks_append.read_decisions()["no_feature"]
        # .env 之後會改來測別間遊戲商，不影響已經測完的這一次；這次用的設定在自己的 config.json
        self.approval = [code for code in plan_approve.approved(session) if code != "env_changed"]


class ProviderStatus:
    """一間遊戲商每一項的狀態。"""

    def __init__(self, data, provider):
        self.data, self.provider, self.name = data, provider, provider["name"]
        self.items = [i for i in data.index if build_snapshot.applies(data.snapshot, i, provider)]
        self.rows = [row for row in data.checks["rows"] if row["key"][1] == self.name]
        self.rulings = [ruling for ruling in data.checks["rulings"] if ruling["provider"] == self.name]
        self.substitutes = [{"from": change["from"], "to": change["to"]} for change in data.changes
                            if change["type"] == "substitute" and change["provider"] == self.name]
        self.main_entrance = next((e["id"] for e in provider["entrances"] if e["main"]), None)
        self.states, self.other_entrances = {}, {}
        for item_id in sorted(self.items, key=self.is_checklist_item):  # 先算 case 與事前確認，全檢表的項目要用到
            self.states[item_id] = self.checklist_item(item_id) if self.is_checklist_item(item_id) else self.case_or_precheck(item_id)

    def is_checklist_item(self, item_id):
        return self.data.index[item_id]["section"] == "item"

    # ---- 要測的對象 ----

    def games_to_test(self, keep_replaced):
        """主要遊戲，打不開的換成替補；keep_replaced 時原本那一款也留著。"""
        games = names_with_role(self.provider, "main")
        for change in self.substitutes:
            position = games.index(change["from"]) if change["from"] in games else len(games)
            games[position:position if keep_replaced else position + 1] = [change["to"]]
        return games

    def targets_of(self, entry):
        if entry["scope"] == "game":
            return [(game, None) for game in self.games_to_test(keep_replaced=entry["is_launch"])]
        return [(None, self.main_entrance)] if entry["scope"] == "entrance" else [(None, None)]

    def state_at(self, item_id, game, entrance):
        """一項在一個對象上的狀態。整間測一次的項目，對整項的裁決就是對這個對象的裁決。"""
        target = {"game": game, "entrance": entrance}
        for_whole_item = target == NO_TARGET and self.data.entries[item_id]["scope"] != "provider"
        rows = [row for row in self.rows if row["key"] == [item_id, self.name, game, entrance]]
        rulings = [r for r in self.rulings if r["item_id"] == item_id and r["target"] == target and not for_whole_item]
        key = checks_append.decision_key(self.data.site, self.name, self.data.index[item_id]["hash"])
        return target_state(rows, rulings, self.data.audits, key in self.data.no_feature)

    def from_targets(self, item_id):
        """由各個對象的狀態得出一項的（狀態, 原因, 答案, 各對象的狀態）。"""
        entry = self.data.entries[item_id]
        targets = {game or entrance or "-": self.state_at(item_id, game, entrance) for game, entrance in self.targets_of(entry)}
        if entry["scope"] == "entrance":
            self.note_other_entrances(item_id)
        shown = {name: {key: found[key] for key in ("state", "reason", "rows")} for name, found in targets.items()}
        if len(targets) == 1:
            only, = targets.values()
            if only["state"] == "cannot_test" and only["reason"] != "ruled":
                return "pending_human", "cannot_test_unconfirmed", None, shown
            return only["state"], only["reason"], only["answer"], shown
        state = roll_up([found["state"] for found in targets.values()])
        reason = next((found["reason"] for found in targets.values() if found["state"] == state), "all_cannot_test")
        return state, reason, None, shown

    def note_other_entrances(self, item_id):
        for entrance in self.provider["entrances"]:
            found = None if entrance["main"] else self.state_at(item_id, None, entrance["id"])
            if found and found["rows"]:
                self.other_entrances.setdefault(entrance["id"], {})[item_id] = {key: found[key] for key in ("state", "reason", "rows")}

    # ---- 一項的狀態 ----

    def excluded(self, item_id):
        """測試人員指定不測：測試中決定的，或計畫確認時就決定的。"""
        entry = self.data.entries[item_id]
        during = any(c["type"] == "skip" and c["item_id"] == item_id and c["provider"] in (None, self.name) for c in self.data.changes)
        return during or (not entry["will_test"] and entry["skip_reason"] == "tester_excluded")

    def ruled_as_a_whole(self, item_id):
        """對整項的裁決；沒有就是 None。之後又有它（或它的 case）的新結果列時，要重新確認。"""
        rulings = [r for r in self.rulings if r["item_id"] == item_id and r["target"] == NO_TARGET]
        if not rulings:
            return None
        newest = max(rulings, key=lambda ruling: ruling["seq"])
        items = {item_id, *(self.data.entries[item_id]["derive_from"] if self.is_checklist_item(item_id) else [])}
        if any(row["key"][0] in items and row["seq"] > newest["seq"] for row in self.rows):
            return "pending_human", "new_rows_after_ruling", None
        return newest["verdict"], "ruled", newest["answer"]

    def decided_without_targets(self, item_id):
        """不用看各個對象就決定的狀態；都不符合就是 None。"""
        entry = self.data.entries.get(item_id)
        if entry is None:  # 確認後把這一項從計畫刪掉：照樣列出來，不能當成沒有這一項
            return "not_tested", "no_plan_entry", None
        if self.excluded(item_id):
            return "excluded", None, None
        if not entry["will_test"]:
            return "not_tested", entry["skip_reason"], None
        return self.ruled_as_a_whole(item_id)

    def is_tested(self, item_id):
        return item_id in self.data.entries and self.data.entries[item_id]["will_test"]

    def case_or_precheck(self, item_id):
        state, reason, answer, targets = self.from_targets(item_id) if self.is_tested(item_id) else (None, None, None, {})
        decided = self.decided_without_targets(item_id)
        if decided:
            state, reason, answer = decided
        with_answer = {"answer": answer} if self.data.index[item_id]["section"] == "precheck" else {}
        return {"state": state, "reason": reason, **with_answer, "targets": targets}

    def checklist_item(self, item_id):
        """全檢表的一項：自己的結果加上 derive_from 的 case。"""
        own, own_reason, targets, cases = None, None, {}, []
        if self.is_tested(item_id):
            entry = self.data.entries[item_id]
            cases = [case for case in entry["derive_from"] if case in self.states]
            if entry["own_test"]:
                own, own_reason, _, targets = self.from_targets(item_id)
        decided = self.decided_without_targets(item_id)
        if decided:
            state, reason, _ = decided
        else:
            parts = [(own, own_reason)] if own else []
            state, reason = self.merge_parts(item_id, parts + [(self.states[case]["state"], self.states[case]["reason"]) for case in cases])
        return {"state": state, "reason": reason, "targets": targets,
                "parts": {"own": own, "cases": {case: self.states[case]["state"] for case in cases}}}

    def merge_parts(self, item_id, parts):
        if not parts:
            return "not_tested", "no_method"
        counted = [part for part in parts if part[0] != "excluded"]
        if not counted:
            return "excluded", None
        state = combine([state for state, _ in counted])
        if state == "no_feature" and self.precheck_says_exists(item_id):
            return "pending_human", "precheck_says_exists"
        return state, next((reason for part, reason in counted if part == state), None)

    def precheck_says_exists(self, item_id):
        return any(item_id in entry["governs"] and self.states.get(question, {}).get("answer") == "是"
                   for question, entry in self.data.entries.items())

    # ---- 整間遊戲商 ----

    def in_section(self, section):
        return {i: self.states[i] for i in self.items if self.data.index[i]["section"] == section}

    def summary(self):
        found = [self.states[i]["state"] for i in self.items]
        checks = self.data.checks
        reasons = {
            **{state: found.count(state) for state in OPEN},
            "rejected_rows": sum(not row["valid"] for row in self.rows),
            "late_writes": sum("late_write" in row["flags"] for row in self.rows),
            "bad_lines": len(checks["bad_lines"]),
            "approval": self.data.approval,
        }
        sections = {"checklist": self.in_section("item"), "cases": self.in_section("case"), "prechecks": self.in_section("precheck")}
        return {
            "type": self.provider["type"],
            "completion": self.completion(found, reasons),
            "reasons": reasons,
            "counts": {name: count_states(states) for name, states in sections.items()},
            **sections,
            "other_entrances": self.other_entrances,
            "sampled": {
                "main": names_with_role(self.provider, "main"),
                "substitutes": self.substitutes,
                "total_games": self.provider["total_games"],
            },
        }

    @staticmethod
    def completion(found, reasons):
        if reasons["bad_lines"] or reasons["approval"] or any(state in OPEN for state in found):
            return "incomplete"
        return "complete_with_exclusions" if "excluded" in found else "complete"


def count_states(states):
    """{狀態: 項數}，只列有出現的。"""
    found = [state["state"] for state in states.values()]
    return {state: found.count(state) for state in STATES if state in found}


def build(session):
    """status.json 的內容。"""
    return build_from(Data(session))


def build_from(data):
    return {
        "schema": 1,
        "generated_at": common.now_ts(),
        "inputs": {
            "checks_sha256": data.checks["checks_sha256"],
            "plan_sha256": common.sha256_text(common.canon_sorted(data.plan)),
            "snapshot_sha256": build_snapshot.content_hash(data.snapshot),
        },
        "providers": {provider["name"]: ProviderStatus(data, provider).summary() for provider in data.plan["providers"]},
    }


UNREADABLE = (OSError, ValueError, KeyError, TypeError)


def about_session(folder):
    """一個測試階段資料夾的概況；不是測試階段資料夾就是 None。還沒有計畫時，遊戲商與完成度是空的。"""
    try:
        info = common.read_session(folder, "session.json")
        found = {"session": common.absolute(folder), "created_at": info["created_at"], "mode": info["mode"]}
    except UNREADABLE:
        return None
    try:
        providers = build(folder)["providers"]
        approved = not plan_approve.approved(folder)
    except UNREADABLE:
        providers, approved = {}, False
    return {
        **found,
        "providers": [f"{name}（{provider['type']}）" for name, provider in providers.items()],
        "approved": approved,
        "completion": {name: provider["completion"] for name, provider in providers.items()},
    }


def list_sessions(root):
    """root 底下每一次測試的概況，新的在前面。"""
    folders = [os.path.join(root, name) for name in os.listdir(root)] if os.path.isdir(root) else []
    found = [about for about in map(about_session, folders) if about]
    return sorted(found, key=lambda about: (about["created_at"], about["session"]), reverse=True)


def main(argv=None):
    common.setup_io()
    ap = common.ArgParser(description=__doc__.split("\n")[0])
    what = ap.add_mutually_exclusive_group(required=True)
    what.add_argument("--session", help="session_init.py 建立的資料夾")
    what.add_argument("--list", action="store_true", help="列出每一次測試的資料夾")
    ap.add_argument("--root", default="reports", help="測試階段資料夾放在哪裡（只用在 --list，預設 reports）")
    a = ap.parse_args(argv)
    if a.list:
        common.emit({"ok": True, "sessions": list_sessions(a.root)})
        return common.EXIT_OK
    try:
        status = build(a.session)
        common.write_json_atomic(os.path.join(a.session, OUTPUT), status)
    except UNREADABLE as e:
        return common.fail([f"--session：讀不到 {a.session} 裡需要的檔案（{type(e).__name__}：{e}）"])
    providers = {name: {"completion": found["completion"], "counts": found["counts"]} for name, found in status["providers"].items()}
    common.emit({"ok": True, "providers": providers})
    return common.EXIT_OK


if __name__ == "__main__":
    sys.exit(main())
