#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""plan_validate.py — 檢查計畫：清單的每一項都在、寫得完整，不會測的原因是真的。

用法：
  python3 scripts/checklist/plan_validate.py --session <測試階段資料夾>

檢查的是 AI 寫的 plan.json（欄位見 docs/checklist-run.md）。先看欄位的型態，都對了才檢查內容：
  - 計畫是照現在這份清單寫的，清單也是照現在讀到的分頁產生的；遊戲商、入口、要測的遊戲都符合規定。
  - 清單的每一項剛好出現一次。
  - 會測的項目有測法、預期、什麼情況算未通過；需要的能力這一版已經有；用來判定它的 case 也都會測。
  - 金額類的項目不能只靠看畫面或比對文字判定。
  - 有列替補遊戲時，要有「開啟遊戲」的項目：打不開才換替補，依據是它的結果。
  - 不會測的項目，原因在規定的幾種之內，而且是真的（例如這一版做得到的，不能寫這一版還不能測）。
  - 文字裡不直接寫遊戲商名稱，要寫 {遊戲商}：確認過的測法會沿用到下一間遊戲商。很像名稱的字也要改掉。

最後一行輸出 {"ok", "problems": [{"code", "id", "text"}], "counts"}；欄位型態不對時 counts 是 null。
退出碼：0 沒有問題；1 計畫有問題；2 檔案讀不到。
"""
import collections
import os
import re
import sys

import build_snapshot
import common
import kinds
from shapes import has_shape, is_count, is_evidence_path, is_flag, is_list_of, is_one_line, is_text, is_text_or_none, is_texts, one_of, wrong_keys

SCOPES = {"game": "每款遊戲", "entrance": "每個入口", "provider": "整間一次"}  # 範圍，與給人看的說法
ROLES = ("main", "backup", "second_member")
SOURCES = ("case", "supplement")
REGRESSION_GAMES = 5  # 回歸測試每間遊戲商測幾款
OTHER_CASE = re.compile(r"(?:(?<![a-z])case|案例|項次) ?[/#]? ?\d|^[同如]上", re.I)  # 測法裡指到別的 case 的寫法

TEXTS = {
    "bad_shape": "缺少欄位，或欄位的型態不對",
    "snapshot_mismatch": "計畫不是照現在這份清單寫的（清單改過，或 snapshot_sha256 抄錯）",
    "lists_outdated": "清單不是照現在讀到的分頁產生的：重新執行 build_snapshot.py，再照新的清單改計畫",
    "platform_not_pc": "平台只能是 PC",
    "provider_mismatch": "遊戲商跟這次要測的不同",
    "entrance_main": "主要入口要剛好一個",
    "entrance_id": "入口的編號是空的、有多餘的空白，或寫了不只一次",
    "games_evidence": "大廳的遊戲清單不在 evidence/ 裡、不是這間遊戲商的、名稱有重複或多餘的空白，或總數跟它不同",
    "games_duplicate": "同一款遊戲寫了不只一次",
    "games_not_in_lobby": "大廳的遊戲清單裡沒有這款遊戲",
    "games_count": "要測的遊戲數不對：回歸測試是 5 款（大廳不到 5 款就全部），新遊戲商是全部、沒有替補",
    "second_member_missing": "沒有列第二個會員要測的遊戲",
    "second_member_same": "第二個會員要測一款不同的遊戲",
    "item_missing": "計畫少了這一項",
    "item_unknown": "清單裡沒有這一項",
    "item_duplicate": "這一項寫了不只一次",
    "kind_unknown": "沒有這種檢查種類",
    "scope_unknown": "範圍只能是 game、entrance、provider",
    "needs_unknown": "沒有這種能力",
    "precheck_kind": "事前確認的種類要是 precheck、範圍要是 provider；其他項目不能用 precheck",
    "launch_scope": "只有範圍是 game 的項目可以標成開啟遊戲",
    "launch_not_recorded": "由 case 判定的項目沒有自己的結果，不能標成開啟遊戲；標在判定它的那個 case",
    "launch_missing": "有列替補，但是沒有一個會測的項目標成開啟遊戲（is_launch），遊戲打不開時沒辦法換替補",
    "derive_unknown": "只有測試項目可以用 derive_from，而且只能寫清單裡的 case",
    "derive_not_tested": "用來判定它的 case 這次不會測：拿掉那個 case 改成自己測，或這一項也寫不會測",
    "no_method": "沒有辦法得到結果：不自己測，也沒有適用這間遊戲商的 case",
    "source_wrong": "測法的來源不對：只由 case 判定的項目寫 case；自己測的項目與事前確認，測法是 AI 寫的，要寫 supplement",
    "governs_unknown": "governs 只能由事前確認使用，而且要是同一個類型的測試項目",
    "provider_name_in_text": "文字裡不要直接寫遊戲商名稱，改寫 {遊戲商}",
    "provider_name_alike": "文字裡有很像遊戲商名稱的字；是名稱就改寫 {遊戲商}，不是就換個說法",
    "other_case_in_text": "文字裡不要寫 case 的編號或「同上」：表單增刪以後會變，記住的測法就指到別的 case；直接寫出做法",
    "skip_not_used": "這一項會測，不測的原因與原話（skip_reason、skip_quote）要是 null",
    "skip_reason_bad": "不會測的原因不在規定的幾種之內",
    "skip_quote_missing": "測試人員指定不測的，要附原話",
    "skip_reason_untrue": "不會測的原因跟計畫寫的不符",
    "method_missing": "沒有寫怎麼測",
    "fail_when_missing": "沒有寫預期，或沒有寫什麼情況算未通過",
    "fail_when_same": "未通過的情況跟預期寫的一樣，永遠分不出有沒有通過",
    "search_places_missing": "沒有寫要找過哪些地方才能說沒有這個功能，或其中有空白的",
    "kind_not_available": "這種檢查這一版還不能做",
    "capability_off": "需要的能力這一版還沒有",
    "money_visual": "金額類的項目不能只靠看畫面或比對文字判定",
}


def problem(code, item_id=None, detail=None):
    return {"code": code, "id": item_id, "text": f"{TEXTS[code]}：{detail}" if detail else TEXTS[code]}


# ---- 欄位的型態 ----


PLAN_SHAPE = {"schema": lambda value: is_count(value) and value == 1, "snapshot_sha256": is_text, "platform": is_text,
              "providers": is_list_of(), "entries": is_list_of()}
PROVIDER_SHAPE = {
    "name": is_text,
    "type": is_text,
    "entrances": is_list_of({"id": is_text, "state": is_text, "main": is_flag}),
    "total_games": is_count,
    "games_evidence": is_text,
    "games": is_list_of({"name": is_text, "role": one_of(ROLES)}),
}
ENTRY_SHAPE = {
    "id": is_text,
    "scope": is_text,
    "kind": is_text,
    "method": lambda value: has_shape(value, {"source": one_of(SOURCES), "text": is_text}),
    "derive_from": is_texts,
    "own_test": is_flag,
    "expect": is_text,
    "fail_when": is_text,
    "search_places": is_texts,
    "needs": is_texts,
    "will_test": is_flag,
    "skip_reason": is_text_or_none,
    "skip_quote": is_text_or_none,
    "motion": is_flag,
    "is_launch": is_flag,
    "governs": is_texts,
}


def shape_problems(plan):
    """哪裡的哪幾個欄位不對。名稱或識別碼本身不對時，用第幾個（從 0 起）指出來。"""
    wrong = wrong_keys(plan, PLAN_SHAPE)
    if wrong:
        return [problem("bad_shape", detail="、".join(wrong))]
    found = []
    for key, shape, name in (("providers", PROVIDER_SHAPE, "name"), ("entries", ENTRY_SHAPE, "id")):
        for nth, part in enumerate(plan[key]):
            wrong = wrong_keys(part, shape)
            if wrong:
                found.append(problem("bad_shape", f"{key}[{nth}]" if name in wrong else part[name], "、".join(wrong)))
    return found


# ---- 計畫整體與各遊戲商 ----


def is_games(value):
    """遊戲的名稱：每一個都有內容，而且不重複（遊戲只用名稱辨認）。"""
    return isinstance(value, list) and all(map(is_one_line, value)) and len(set(value)) == len(value)


def lobby_games(session, provider):
    """大廳的遊戲清單（計畫階段讀好的證據檔）；讀不到、不是這間遊戲商的、或名稱不對，都是 None。"""
    if not is_evidence_path(provider["games_evidence"]):
        return None
    try:
        lobby = common.read_session(session, provider["games_evidence"])
    except (OSError, ValueError):
        return None
    return lobby["games"] if has_shape(lobby, {"provider": one_of([provider["name"]]), "games": is_games}) else None


def names_with_role(provider, role):
    return [game["name"] for game in provider["games"] if game["role"] == role]


def provider_problems(session, provider, mode):
    """一間遊戲商的入口與要測的遊戲。"""
    codes = []
    main, backups, second = (names_with_role(provider, role) for role in ROLES)
    if sum(entrance["main"] for entrance in provider["entrances"]) != 1:
        codes.append("entrance_main")
    entrances = [entrance["id"] for entrance in provider["entrances"]]
    if not all(map(is_one_line, entrances)) or len(set(entrances)) != len(entrances):
        codes.append("entrance_id")
    lobby = lobby_games(session, provider)
    if lobby is None or provider["total_games"] != len(lobby):
        codes.append("games_evidence")
    lobby = lobby or []
    if any(len(set(games)) != len(games) for games in (main + backups, second)):
        codes.append("games_duplicate")
    if not {game["name"] for game in provider["games"]} <= set(lobby):
        codes.append("games_not_in_lobby")
    if mode == "new_provider":
        if sorted(main) != sorted(lobby) or backups:
            codes.append("games_count")
    elif len(main) != min(REGRESSION_GAMES, provider["total_games"]):
        codes.append("games_count")
    if not second:
        codes.append("second_member_missing")
    elif set(second) & set(main) and set(lobby) - set(main):
        codes.append("second_member_same")
    return [problem(code, provider["name"]) for code in codes]


def plan_problems(session, plan, snapshot, tabs):
    codes = []
    if plan["snapshot_sha256"] != build_snapshot.content_hash(snapshot):
        codes.append("snapshot_mismatch")
    if not build_snapshot.is_current(session, snapshot):
        codes.append("lists_outdated")
    if plan["platform"] != "PC":
        codes.append("platform_not_pc")
    planned, wanted = (sorted((p["name"], p["type"]) for p in source["providers"]) for source in (plan, tabs))
    if planned != wanted:
        codes.append("provider_mismatch")
    mode = common.read_session(session, "session.json")["mode"]
    return [problem(code) for code in codes] + [found for p in plan["providers"] for found in provider_problems(session, p, mode)]


# ---- 各個項目 ----


def missing_or_repeated(plan, index):
    """清單的每一項要剛好出現一次。"""
    times = collections.Counter(entry["id"] for entry in plan["entries"])
    found = [problem("item_missing", item_id) for item_id in index if item_id not in times]
    found += [problem("item_unknown", item_id) for item_id in times if item_id not in index]
    return found + [problem("item_duplicate", item_id) for item_id, count in times.items() if count > 1]


class EntryChecks:
    """檢查計畫裡的一項。各個方法回傳問題代碼的清單。"""

    def __init__(self, plan, snapshot, tabs, config):
        self.snapshot, self.providers = snapshot, tabs["providers"]
        self.not_tested = {entry["id"] for entry in plan["entries"] if not entry["will_test"]}
        self.index = build_snapshot.index_items(snapshot)
        self.names = [p["name"] for p in self.providers] + [(config["template_cases"] or {}).get("name")]

    def problems(self, entry):
        codes = self.words(entry) + self.relations(entry) + self.texts(entry)
        codes += self.tested(entry) if entry["will_test"] else self.skipped(entry)
        return [problem(code, entry["id"]) for code in codes]

    def section(self, item_id):
        return self.index[item_id]["section"] if item_id in self.index else None

    def judged_by_cases(self, entry):
        """只由 case 判定的全檢表項目：沒有自己的結果。"""
        return self.section(entry["id"]) == "item" and not entry["own_test"]

    def launch_problems(self, plan):
        """有列替補的遊戲商，要有一個會測的「開啟遊戲」項目。"""
        launch = [e["id"] for e in plan["entries"] if e["is_launch"] and e["will_test"] and not self.judged_by_cases(e)]
        return [problem("launch_missing", provider["name"]) for provider in plan["providers"]
                if names_with_role(provider, "backup") and not any(build_snapshot.applies(self.snapshot, i, provider) for i in launch)]

    def words(self, entry):
        """種類、範圍、能力要是認得的字，而且互相搭配。"""
        codes = []
        if entry["kind"] not in kinds.KINDS:
            codes.append("kind_unknown")
        if entry["scope"] not in SCOPES:
            codes.append("scope_unknown")
        if not set(entry["needs"]) <= set(kinds.CAPABILITIES):
            codes.append("needs_unknown")
        is_precheck = self.section(entry["id"]) == "precheck"
        if is_precheck != (entry["kind"] == "precheck") or (is_precheck and entry["scope"] != "provider"):
            codes.append("precheck_kind")
        if entry["is_launch"] and entry["scope"] != "game":
            codes.append("launch_scope")
        if entry["is_launch"] and self.judged_by_cases(entry):
            codes.append("launch_not_recorded")
        return codes

    def relations(self, entry):
        """由哪些 case 判定、事前確認管哪些項目。"""
        codes = []
        section = self.section(entry["id"])
        if any(self.section(case) != "case" for case in entry["derive_from"]) or (entry["derive_from"] and section != "item"):
            codes.append("derive_unknown")
        if self.judged_by_cases(entry) and self.left_without_a_case(entry):
            codes.append("no_method")
        source = "case" if self.judged_by_cases(entry) else "supplement"
        if section in ("item", "precheck") and entry["method"]["source"] != source:  # 確認畫面與補測檔只列 supplement 的測法
            codes.append("source_wrong")
        if entry["governs"] and not (section == "precheck" and all(self.same_type_item(entry["id"], i) for i in entry["governs"])):
            codes.append("governs_unknown")
        return codes

    def left_without_a_case(self, entry):
        """有沒有哪一間適用這一項的遊戲商，一個可以判定它的 case 都沒有。"""
        cases = [case for case in entry["derive_from"] if self.section(case) == "case"]
        using = [p for p in self.providers if build_snapshot.applies(self.snapshot, entry["id"], p)]
        return any(not any(build_snapshot.applies(self.snapshot, case, p) for case in cases) for p in using)

    def same_type_item(self, precheck_id, item_id):
        return self.section(item_id) == "item" and self.index[item_id]["type"] == self.index[precheck_id]["type"]

    def texts(self, entry):
        """AI 寫的文字不能直接寫遊戲商名稱，也不能有很像名稱的字，或指到別的 case。看的是整理過空白的文字，跟印出來的一樣。"""
        texts = [common.norm(text) for text in (entry["method"]["text"], entry["expect"], entry["fail_when"], *entry["search_places"])]
        replaced = [build_snapshot.canonicalise(text, self.names) for text in texts]
        codes = ["provider_name_in_text"] if any(sum(times.values()) for _, times in replaced) else []
        if any(build_snapshot.near_misses(text, name) for text, _ in replaced for name in self.names if name):
            codes.append("provider_name_alike")
        if any(OTHER_CASE.search(text) for text in texts):
            codes.append("other_case_in_text")
        return codes

    @staticmethod
    def needs_later_stage(entry):
        """需要的能力裡，有沒有這一版還沒有的。"""
        return any(kinds.CAPABILITIES.get(need, 0) > kinds.STAGE_AVAILABLE for need in entry["needs"])

    @staticmethod
    def kind_of_later_stage(entry):
        return entry["kind"] in kinds.KINDS and kinds.KINDS[entry["kind"]]["stage"] > kinds.STAGE_AVAILABLE

    def skipped(self, entry):
        """不會測的項目：原因要在規定之內，而且是真的。"""
        reason = entry["skip_reason"]
        if reason not in kinds.SKIP_REASONS:
            return ["skip_reason_bad"]
        if reason == "tester_excluded":
            return [] if common.is_said(entry["skip_quote"]) else ["skip_quote_missing"]
        has_case = self.section(entry["id"]) == "case" or bool(entry["derive_from"])
        true = {
            "capability_off": self.kind_of_later_stage(entry) or self.needs_later_stage(entry),
            "no_account": "second_account" in entry["needs"],
            "no_method": not has_case and not common.is_said(entry["method"]["text"]),
        }[reason]
        return [] if true else ["skip_reason_untrue"]

    def tested(self, entry):
        """會測的項目：寫得完整，而且這一版做得到。"""
        codes = []
        if not common.is_said(entry["method"]["text"]):
            codes.append("method_missing")
        if not common.is_said(entry["expect"]) or not common.is_said(entry["fail_when"]):
            codes.append("fail_when_missing")
        elif common.norm(entry["expect"]) == common.norm(entry["fail_when"]):
            codes.append("fail_when_same")
        if entry["kind"] != "precheck" and not (entry["search_places"] and all(map(common.is_said, entry["search_places"]))):
            codes.append("search_places_missing")
        if self.not_tested & set(entry["derive_from"]):
            codes.append("derive_not_tested")
        if self.kind_of_later_stage(entry):
            codes.append("kind_not_available")
        if self.needs_later_stage(entry):
            codes.append("capability_off")
        item = self.index.get(entry["id"])
        about_money = item and any(term in item["name"] + item["text"] for term in kinds.MONEY_TERMS)
        if about_money and entry["kind"] in ("visual", "text_match"):
            codes.append("money_visual")
        if entry["skip_reason"] is not None or entry["skip_quote"] is not None:
            codes.append("skip_not_used")
        return codes


def validate(session):
    """計畫的全部問題；沒有問題是空清單。"""
    plan = common.read_session(session, "plan.json")
    wrong_shape = shape_problems(plan)
    if wrong_shape:
        return wrong_shape
    snapshot = common.read_session(session, "lists", "test-list.json")
    tabs = common.read_session(session, "lists", "tabs.json")
    checks = EntryChecks(plan, snapshot, tabs, common.read_session(session, "config.json"))
    found = plan_problems(session, plan, snapshot, tabs) + checks.launch_problems(plan) + missing_or_repeated(plan, checks.index)
    return found + [each for entry in plan["entries"] for each in checks.problems(entry)]


def counts(plan):
    skipped = collections.Counter(str(entry["skip_reason"]) for entry in plan["entries"] if not entry["will_test"])
    return {"entries": len(plan["entries"]), "will_test": len(plan["entries"]) - sum(skipped.values()), "skipped": dict(skipped)}


def describe(problems):
    """給人看的說明，一條一行。"""
    return [f"{each['id']}：{each['text']}" if each["id"] else each["text"] for each in problems]


def main(argv=None):
    common.setup_io()
    ap = common.ArgParser(description=__doc__.split("\n")[0])
    ap.add_argument("--session", required=True, help="session_init.py 建立的資料夾")
    a = ap.parse_args(argv)
    try:
        problems = validate(a.session)
        plan = common.read_session(a.session, "plan.json")
    except (OSError, ValueError, KeyError, TypeError) as e:
        return common.fail([f"--session：讀不到 {os.path.join(a.session, 'plan.json')} 或清單存檔（{type(e).__name__}）"])
    for line in describe(problems):
        print(f"錯誤：{line}", file=sys.stderr)
    wrong_shape = any(each["code"] == "bad_shape" for each in problems)
    common.emit({"ok": not problems, "problems": problems, "counts": None if wrong_shape else counts(plan)})
    return common.EXIT_FAIL if problems else common.EXIT_OK


if __name__ == "__main__":
    sys.exit(main())
