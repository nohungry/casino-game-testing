#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""status.py — 從紀錄重新算出每一項的狀態與每間遊戲商的完成度，寫成 status.json。完成度只由這裡算，不手寫。

用法：
  python3 scripts/checklist/status.py --session <測試階段資料夾>
  python3 scripts/checklist/status.py --list [--root reports]        列出每一次測試的資料夾、有沒有確認、完成度、還有幾項可以做，新的在前面

每一筆結果通不通過是 AI 寫的，這裡不另外計算或比對；幾筆合起來一項的狀態怎麼決定見 states.py。這裡處理的是：
  - 要測哪些對象（targets.py）：逐款遊戲的項目看主要遊戲（打不開的換成替補）；「開啟遊戲」的項目另外保留原本打不開的那一款；
    逐個入口的項目只看主要入口，其他入口另外列出、不影響結果。
  - 測試人員指定不測、計畫不測、對整項的裁決。
  - 全檢表的項目由自己的結果與 derive_from 的 case 合起來判定。
  - 事前確認答「是」的功能，相關項目不能整間填無此功能；裁決過無此功能、之後才變成「是」的，要重新確認。
  - 改過的後台設定（settings.py 的紀錄）：改過幾筆、哪幾筆還沒改回。設定不分遊戲商：用的是同一個站點、同一個會員，每一間都列。

每一項除了狀態，還列出還沒有結果的對象（unfinished），其中要去測的（to_test），與複查看到的不同、要重看截圖用 corrects 再寫一筆的（to_correct，不用重測）。

完成度：
  - complete：每一項都有結果，要測的每一款遊戲也都有；後台設定沒有還沒改回的（本來就不用改回的、測試人員決定不改回的不算）。
    要在別的站測的項目另外開一次測，不影響這一次。
  - complete_with_exclusions：同上，但有測試人員指定不測的項目。
  - incomplete：其餘，原因在 reasons。計畫在確認後被改過、紀錄有讀不出來的行、有不算數的結果要重測、有後台設定還沒改回，也是這一種。
    未完成只是顯示出來：這支程式照樣成功（退出碼 0），不擋任何指令。
can_do 是還有幾件事可以做：要測、要重看截圖更正、要複查、要測試人員決定、要重測的項目數；有後台設定還沒改回再加 1。
0 就是已經做完，或只剩計畫寫明不會測的。

最後一行輸出 {"ok", "providers": {遊戲商: {"completion", "counts"}}}，或 {"ok", "sessions": […]}。
退出碼：0 成功；2 檔案讀不到或寫不進去。
"""
import os
import sys

import build_snapshot
import checks_append
import checks_validate
import common
import plan_approve
import settings
from common import Refused
from plan_validate import names_with_role
from states import (  # noqa: F401（其他程式由這裡取用）
    OPEN, REASON_LABELS, RESULTS, STATE_LABELS, STATES, UNTESTABLE, WITHOUT_RESULT, as_ruled, combine, recorded_before, reopened, roll_up, target_state)
from targets import NO_TARGET, ProviderTargets, basis_of, target_name

OUTPUT = "status.json"


class Data:
    """算狀態需要的全部檔案，讀一次；報告（summary.py）與登記 Bug（bug_rules.py）也用同一份。

    plan、entries（識別碼對應計畫的那一項）、snapshot、index（識別碼對應清單的那一項）、site（站名）是計畫、清單與設定檔；
    records 是 checks.jsonl 的結果列（編號對應寫入的那一行），checks 是 checks_validate 算過的，audits 是複查紀錄，changes 是 plan-changes.jsonl；
    no_feature 是測試人員記住過「沒有這個功能」的；approval 是確認紀錄不符的代碼；
    settings 是 settings.py 記下的每一筆後台設定，settings_open 是其中還沒改回的。
    """

    def __init__(self, session):
        self.session = session
        self.plan = common.read_session(session, "plan.json")
        self.entries = {entry["id"]: entry for entry in self.plan["entries"]}
        self.snapshot = common.read_session(session, "lists", "test-list.json")
        self.index = build_snapshot.index_items(self.snapshot)
        self.site = common.read_session(session, "config.json")["site"]["label"]
        self.records = {record["seq"]: record for record in common.read_jsonl(os.path.join(session, checks_validate.CHECKS))[0] if record["type"] == "row"}
        self.checks = checks_validate.validate(session)
        self.audits = common.read_jsonl(os.path.join(session, checks_validate.AUDITS))[0]
        self.changes = common.read_jsonl(os.path.join(session, checks_validate.CHANGES))[0]
        self.no_feature = checks_append.read_decisions()["no_feature"]
        self.approval = approval_problems(session)
        self.settings = settings.read(session)  # 改過的後台設定，每一筆
        self.settings_open = settings.still_open(session)  # 其中還沒改回的


def old_entrance(data, targets, row):
    """這筆結果是從哪一個以前的主要入口測的，才不算數；是別的原因就是 None。targets 是這間遊戲商的 ProviderTargets。"""
    record, entry = data.records[row["seq"]], data.entries.get(row["key"][0])
    if "entry_changed" not in row["problems"] or not entry or row["key"][0] not in data.index:
        return None
    others = [entrance["id"] for entrance in targets.provider["entrances"] if not entrance["main"]]
    return next((name for name in others if basis_of(data.index[row["key"][0]], entry, name) == record["basis_sha256"]), None)


def approval_problems(session):
    """確認紀錄不符的代碼。.env 之後會改來測別間遊戲商，不影響已經測完的這一次；這次用的設定在自己的 config.json。"""
    return [code for code in plan_approve.approved(session) if code != "env_changed"]


class ProviderStatus:
    """一間遊戲商每一項的狀態。"""

    def __init__(self, data, provider):
        self.data, self.provider, self.name = data, provider, provider["name"]
        self.targets = ProviderTargets(data, provider)
        self.items = self.targets.items
        self.rows = [row for row in data.checks["rows"] if row["key"][1] == self.name]
        self.rulings = [ruling for ruling in data.checks["rulings"] if ruling["provider"] == self.name]
        self.states, self.other_games, self.other_entrances = {}, {}, {}
        for item_id in sorted(self.items, key=self.is_checklist_item):  # 先算 case 與事前確認，全檢表的項目要用到
            self.states[item_id] = self.checklist_item(item_id) if self.is_checklist_item(item_id) else self.case_or_precheck(item_id)

    def is_checklist_item(self, item_id):
        return self.data.index[item_id]["section"] == "item"

    # ---- 各個對象 ----

    def no_feature_remembered(self, item_id):
        """測試人員以前決定過沒有這個功能。這一次有算數的通過或未通過，就表示現在有了，不能再照以前的。"""
        seen = any(row["valid"] and row["key"][0] == item_id and row["verdict"] in ("pass", "fail") for row in self.rows)
        return not seen and checks_append.decision_key(self.data.site, self.name, self.data.index[item_id]["hash"]) in self.data.no_feature

    def state_at(self, item_id, game, entrance):
        """一項在一個對象上的狀態。整間測一次的項目，對整項的裁決就是對這個對象的裁決。"""
        target = {"game": game, "entrance": entrance}
        for_whole_item = target == NO_TARGET and self.data.entries[item_id]["scope"] != "provider"
        rows = [row for row in self.rows if row["key"] == [item_id, self.name, game, entrance]]
        rulings = [r for r in self.rulings if r["item_id"] == item_id and r["target"] == target and not for_whole_item]
        found = target_state(rows, rulings, self.data.audits, self.no_feature_remembered(item_id))
        earlier = rows or [row for row in self.rows if row["key"][0] == item_id and entrance]  # 逐個入口的項目，以前的紀錄寫的是舊的入口
        if found["reason"] in ("entry_changed", "no_valid_row") and earlier and old_entrance(self.data, self.targets, earlier[-1]):
            found["reason"] = "entrance_changed"
        return found

    def from_targets(self, item_id):
        """由各個對象的狀態得出一項的（狀態, 原因, 答案, 各對象的狀態）。"""
        entry = self.data.entries[item_id]
        targets = {target_name(*target): self.state_at(item_id, *target) for target in self.targets.of(entry)}
        self.note_others(item_id, targets)
        shown = {name: brief(found) for name, found in targets.items()}
        if len(targets) == 1:
            only, = targets.values()
            if only["state"] == "cannot_test" and only["reason"] != "ruled":
                return "pending_human", "cannot_test_unconfirmed", None, shown
            return only["state"], only["reason"], only["answer"], shown
        ruled = all(found["reason"] == "ruled" for found in targets.values())  # 每一個都由測試人員決定過，不用再問整項
        state = (combine if ruled else roll_up)([found["state"] for found in targets.values()])
        reason = next((found["reason"] for found in targets.values() if found["state"] == state), "all_cannot_test")
        return state, reason, None, shown

    def note_others(self, item_id, targets):
        """不影響結果的遊戲（被換掉的、替補、第二個會員的）與入口：有算數的紀錄就另外列出，不能就這樣不見。"""
        for game, entrance in dict.fromkeys(tuple(row["key"][2:]) for row in self.rows if row["key"][0] == item_id and row["valid"]):
            name, others = (game, self.other_games) if game else (entrance, self.other_entrances)
            if name and name not in targets:
                others.setdefault(name, {})[item_id] = brief(self.state_at(item_id, game, entrance))

    # ---- 一項的狀態 ----

    def excluded(self, item_id):
        """測試人員指定不測：測試中決定的，或計畫確認時就決定的。"""
        entry = self.data.entries[item_id]
        return bool(self.targets.skip_of(item_id)) or (not entry["will_test"] and entry["skip_reason"] == "tester_excluded")

    def ruled_as_a_whole(self, item_id):
        """對整項的裁決；沒有就是 None。之後整項包含的部分變了、它（或它的 case）的結果列變了，或對其中一部分做了不同的裁決，都要重新確認。"""
        items = {item_id, *(self.data.entries[item_id]["derive_from"] if self.is_checklist_item(item_id) else [])}
        rulings = [ruling for ruling in self.rulings if ruling["item_id"] in items]
        whole = [ruling for ruling in rulings if ruling["item_id"] == item_id and ruling["target"] == NO_TARGET]
        if not whole:
            return None
        newest = max(whole, key=lambda ruling: ruling["seq"])
        same_scope = newest["covers"] == self.targets.covers(item_id)
        reason = reopened(newest, [row for row in self.rows if row["key"][0] in items], self.data.audits) if same_scope else "ruled_scope_changed"
        if not reason and any(ruling["seq"] > newest["seq"] and ruling["verdict"] != newest["verdict"] for ruling in rulings):
            reason = "newer_ruling_on_a_part"
        if not reason and newest["verdict"] == "no_feature" and self.says_exists_since(item_id, newest):
            reason = "precheck_says_exists"
        return ("pending_human", reason, None) if reason else (newest["verdict"], "ruled", newest["answer"])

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
        else:
            targets = ask_about_untested(targets, reason)
        with_answer = {"answer": answer} if self.data.index[item_id]["section"] == "precheck" else {}
        return {"state": state, "reason": reason, **with_answer, "targets": targets, **left_to_do(targets, decided)}

    def checklist_item(self, item_id):
        """全檢表的一項：自己的結果加上 derive_from 的 case。"""
        own, own_reason, targets, cases = None, None, {}, []
        if self.is_tested(item_id):
            entry = self.data.entries[item_id]
            cases = [case for case in entry["derive_from"] if case in self.states]
            if entry["own_test"]:
                own, own_reason, _, targets = self.from_targets(item_id)
        decided = self.decided_without_targets(item_id)
        failed = next((self.states[case] for case in cases if self.states[case]["state"] == "fail"), None)
        if decided and decided[0] in WITHOUT_RESULT and failed:  # 確認的是自己的檢查沒有結果；case 的未通過不能跟著不見
            state, reason = "fail", failed["reason"]
        elif decided:
            state, reason, _ = decided
        else:
            targets = ask_about_untested(targets, own_reason)
            parts = [(own, own_reason)] if own else []
            state, reason = self.merge_parts(item_id, parts + [(self.states[case]["state"], self.states[case]["reason"]) for case in cases])
        return {"state": state, "reason": reason, "targets": targets, **left_to_do(targets, decided),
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

    def questions_answered_yes(self, item_id):
        """管這一項的事前確認裡，現在答「是」的。"""
        return [question for question, entry in self.data.entries.items()
                if item_id in entry["governs"] and self.states.get(question, {}).get("answer") == "是"]

    def precheck_says_exists(self, item_id):
        return bool(self.questions_answered_yes(item_id))

    def says_exists_since(self, item_id, ruling):
        """事前確認在這個裁決之後才變成「是」。裁決時就已經是「是」的，測試人員知道，不用再問。

        裁決時的答案，用當時已經有的結果列、裁決與複查重算。當時還算數、之後才被更正的結果列，現在看不出當時的值：
        算不出當時是不是「是」，就當成之後才變的，再問一次。
        """
        audits = [audit for audit in self.data.audits if recorded_before(audit, ruling)]
        for question in self.questions_answered_yes(item_id):
            rows = [row for row in self.rows if row["key"][0] == question and row["seq"] < ruling["seq"]]
            rulings = [each for each in self.rulings if each["item_id"] == question and each["seq"] < ruling["seq"]]
            corrected_since = any(row["corrected_by"] is not None and row["corrected_by"] > ruling["seq"] for row in rows)
            if corrected_since or target_state(rows, rulings, audits, False)["answer"] != "是":
                return True
        return False

    # ---- 整間遊戲商 ----

    def in_section(self, section):
        return {i: self.states[i] for i in self.items if self.data.index[i]["section"] == section}

    def tested_elsewhere(self, item_id):
        """要在別的站測的：另外開一次測，不影響這一次的完成度。"""
        return (self.states[item_id]["state"], self.states[item_id]["reason"]) == ("not_tested", "other_site")

    def summary(self):
        found = [self.states[i]["state"] for i in self.items if not self.tested_elsewhere(i)]
        checks = self.data.checks
        still_open = [record["id"] for record in self.data.settings_open]
        reasons = {
            **{state: found.count(state) for state in OPEN},
            "failed_unfinished": sum(self.states[i]["state"] == "fail" and bool(self.states[i]["unfinished"]) for i in self.items),
            "rejected_rows": sum(not row["valid"] and row["corrected_by"] is None for row in self.rows),  # 被更正的不算被拒絕，報告另外列
            "to_redo": sum(row["seq"] in checks["open"] for row in self.rows),
            "late_writes": sum("late_write" in row["flags"] for row in self.rows),
            "bad_lines": len(checks["bad_lines"]),
            "approval": self.data.approval,
            "settings_open": still_open,
        }
        sections = {"checklist": self.in_section("item"), "cases": self.in_section("case"), "prechecks": self.in_section("precheck")}
        return {
            "type": self.provider["type"],
            "completion": self.completion(found, reasons),
            "can_do": self.can_do() + (1 if still_open else 0),
            "reasons": reasons,
            "counts": {name: count_states(states) for name, states in sections.items()},
            **sections,
            "settings": {"changed": len(self.data.settings), "open": still_open},
            "other_games": self.other_games,
            "other_entrances": self.other_entrances,
            "sampled": {
                "main": names_with_role(self.provider, "main"),
                "substitutes": self.targets.substitutes,
                "total_games": self.provider["total_games"],
            },
        }

    def can_do(self):
        """還有事可以做的項數。計畫寫明不會測的、指定不測的、要在別的站測的不算。"""
        to_redo = {row["key"][0] for row in self.rows if row["seq"] in self.data.checks["open"]}
        open_now = lambda i: self.states[i]["state"] in OPEN and not self.tested_elsewhere(i)
        return sum(self.is_tested(i) and (i in to_redo or open_now(i) or bool(self.states[i]["unfinished"])) for i in self.items)

    @staticmethod
    def completion(found, reasons):
        holding = ("bad_lines", "approval", "failed_unfinished", "to_redo", "settings_open")
        if not found or any(reasons[key] for key in holding) or any(state in OPEN for state in found):
            return "incomplete"  # 一項都沒有，是清單沒有準備好
        return "complete_with_exclusions" if "excluded" in found else "complete"


def brief(found):
    """寫進 status.json 的一個對象的狀態；答案寫在項目那一層。"""
    return {key: found[key] for key in ("state", "reason", "rows")}


def ask_about_untested(targets, reason):
    """自己測的部分全部無法測試時，各個對象也標成待人工確認。整項因為 case 算在未通過時，才不會沒有人問。"""
    if reason not in UNTESTABLE:
        return targets
    return {name: found if found["reason"] == "ruled" else {**found, "state": "pending_human", "reason": reason} for name, found in targets.items()}


def left_to_do(targets, decided):
    """還沒有結果的遊戲或入口（unfinished），其中要去測的（to_test）與要更正的（to_correct）；其他的是等複查、等測試人員決定，不用再測。

    to_correct 是複查看到的不同（auditor_disagrees）：不用重測，AI 重看截圖、用 corrects 再寫一筆，所以不放在 to_test。
    一款未通過，整項就是未通過，但其他遊戲還是要測完；測試人員對整項決定過的就不用。
    """
    left = {} if decided else {name: found for name, found in targets.items() if found["state"] in OPEN}
    to_correct = [name for name, found in left.items() if found["reason"] == "auditor_disagrees"]
    to_test = [name for name, found in left.items() if found["state"] == "not_tested" and name not in to_correct]
    return {"unfinished": list(left), "to_test": to_test, "to_correct": to_correct}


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


UNREADABLE = (OSError, ValueError, KeyError, TypeError, Refused)


def about_session(folder):
    """一個測試階段資料夾的概況；不是測試階段資料夾就是 None。還沒有計畫時，遊戲商與完成度是空的；檔案讀不出來時，error 說是什麼問題。"""
    has = lambda name: os.path.exists(os.path.join(folder, name))
    if not has("session.json"):
        return None
    found = {"session": common.absolute(folder), "created_at": "", "mode": None, "providers": [], "approved": False, "completion": {}, "can_do": {},
             "error": None}
    reading = "session.json"
    try:
        info = common.read_session(folder, reading)
        found.update(created_at=info["created_at"], mode=info["mode"])
        if has("plan.json"):
            reading = "計畫、清單或紀錄"
            providers = build(folder)["providers"]
            found.update(
                providers=[f"{name}（{provider['type']}）" for name, provider in providers.items()],
                approved=not approval_problems(folder),
                completion={name: provider["completion"] for name, provider in providers.items()},
                can_do={name: provider["can_do"] for name, provider in providers.items()})
    except UNREADABLE as e:
        found["error"] = f"{reading}讀不出來（{type(e).__name__}：{e}）"
    return found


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
    except UNREADABLE as e:
        return common.fail([f"--session：讀不到 {a.session} 裡需要的檔案（{type(e).__name__}：{e}）"])
    try:
        common.write_json_atomic(os.path.join(a.session, OUTPUT), status)
    except OSError as e:
        return common.fail([common.cannot_write(e)])
    providers = {name: {"completion": found["completion"], "counts": found["counts"]} for name, found in status["providers"].items()}
    common.emit({"ok": True, "providers": providers})
    return common.EXIT_OK


if __name__ == "__main__":
    sys.exit(main())
