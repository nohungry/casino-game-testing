#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""plan_validate.py — 檢查計畫的格式與範圍：清單的每一項都在、寫得完整，不會測的原因是真的，要改的後台設定都在允許的範圍裡。

用法：
  python3 scripts/checklist/plan_validate.py --session <測試階段資料夾>

檢查的是 AI 寫的 plan.json（欄位見 docs/checklist-run.md 第 4 節）。每一項通不通過由 AI 看畫面判定，所以這裡不管「這樣測夠不夠」，
只擋下格式不對、跟清單或設定檔對不起來的計畫。先看欄位，都對了才檢查內容：
  - 欄位都在、型態都對；entries 與 settings 的每一筆沒有不認得的欄位（舊版的 params、also_look、cells、amount、max_minutes、may_not_restore 都不能寫）。
  - 計畫是照現在這份清單寫的，清單也是照現在讀到的分頁產生的；遊戲商、入口、要測的遊戲都符合規定。
  - 主要會員剛好一個。沒有第二個會員時，不列它要測的遊戲，需要它的項目不能寫會測。
  - 清單的每一項剛好出現一次；只測幾項（only）時，剛好是那幾項加上判定它們的 case。
  - 種類、範圍、需要的能力是認得的字；事前確認的種類跟清單一致。種類只是說明用的標籤，不決定怎麼判定。
  - 會測的項目有做法、預期、什麼情況算未通過、要找過哪些地方；用來判定它的 case 也都會測。
  - 有列替補遊戲時，要有「開啟遊戲」的項目：打不開才換替補，依據是它的結果。
  - 要改的後台設定只能是 codes.SETTINGS 列的，層級要是那一種允許的。會員與代理要在設定檔的 TEST_ACCOUNTS，整站的要是這次的入口。
    TEST_ACCOUNTS 是 none 時一個都不能改，需要改設定的項目也不能寫會測。
  - 不會測的項目，原因在規定的幾種之內，而且是真的（例如有第二個會員時，不能寫缺帳號）。要在別的站測的，程式看不出來，由測試人員在確認畫面上核對。
  - 文字裡不直接寫遊戲商名稱，要寫 {遊戲商}：確認過的測法會沿用到下一間遊戲商。很像名稱的字、case 的編號也要改掉。

不擋下、只請測試人員在確認畫面核對的（TO_CHECK：要下注的項目都不是每款遊戲測、提到維護這類字卻不改設定、設定寫得不尋常），
由 to_check() 回傳，plan_render.py 印出；這支程式的輸出沒有它們。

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
from codes import LEVELS, SETTINGS, TIMINGS
from shapes import has_shape, is_count, is_evidence_path, is_flag, is_list_of, is_one_line, is_text, is_text_or_none, is_texts, one_of, wrong_keys

SCOPES = {"game": "每款遊戲", "entrance": "每個入口", "provider": "整間一次"}  # 範圍，與給人看的說法
ROLES = ("main", "backup", "second_member")
MEMBER_ROLES = {"main": "主要", "second": "第二個"}
SOURCES = ("case", "supplement")
REGRESSION_GAMES = 5  # 回歸測試每間遊戲商測幾款
SETTING_ID = re.compile("S[1-9][0-9]*")
NEED_A_SETTING = ("維護", "關閉遊戲館", "禁玩", "禁止投注", "禁止下注", "峰頂", "餘額上限", "贈禮開關")  # 文字有這些字的項目，多半要改後台設定才看得出結果：不擋，列在確認畫面
FOR_EVERYONE = ("site", "bill")  # 這兩種層級的設定，同站的其他人也看得到；通常測完馬上改回
OTHER_CASE = re.compile(r"(?:(?<![a-z])case|案例|項次) ?[/#]? ?\d|^[同如]上", re.I)  # 測法裡指到別的 case 的寫法

TEXTS = {
    "bad_shape": "缺少欄位，或欄位的型態不對",
    "unknown_field": "有不認得的欄位，拿掉（舊版的 params、also_look、cells、amount、max_minutes、may_not_restore 都不用寫了，寫了也沒有程式會讀）",
    "snapshot_mismatch": "計畫不是照現在這份清單寫的（清單改過，或 snapshot_sha256 抄錯）",
    "lists_outdated": "清單不是照現在讀到的分頁產生的：重新執行 build_snapshot.py，再照新的清單改計畫",
    "platform_mismatch": "平台（platform）要跟開始這次測試時選的相同：電腦版寫 PC，手機版寫 MOBILE",
    "member_main": "主要會員（role 是 main）要剛好一個",
    "member_second": "第二個會員（role 是 second）最多一個",
    "member_name": "會員或上層代理的帳號是空的、有多餘的空白，或兩個會員寫了同一個帳號",
    "only_wrong": "只測幾項時，only 要列出清單裡的識別碼，至少一個、不重複；測全部是 null",
    "provider_mismatch": "遊戲商跟這次要測的不同",
    "entrance_main": "主要入口要剛好一個",
    "entrance_id": "入口的編號是空的、有多餘的空白，或寫了不只一次",
    "games_evidence": "大廳的遊戲清單不在 evidence/ 裡、不是這間遊戲商的、名稱有重複或多餘的空白，或總數跟它不同",
    "games_duplicate": "同一款遊戲寫了不只一次",
    "games_not_in_lobby": "大廳的遊戲清單裡沒有這款遊戲",
    "games_count": "要測的遊戲數不對：回歸測試是 5 款（大廳不到 5 款就全部），新遊戲商是全部、沒有替補",
    "second_member_missing": "沒有列第二個會員要測的遊戲",
    "second_member_unused": "沒有第二個會員，不要列它要測的遊戲；有帳號就加進 members",
    "second_member_same": "第二個會員要測一款不同的遊戲",
    "item_missing": "計畫少了這一項",
    "item_unknown": "清單裡沒有這一項",
    "item_duplicate": "這一項寫了不只一次",
    "item_not_in_only": "only 沒有這一項，也不是用來判定它們的 case：從 entries 拿掉，或加進 only",
    "kind_unknown": f"沒有這種檢查種類，只能是 {'、'.join(kinds.KINDS)}",
    "scope_unknown": "範圍只能是 game、entrance、provider",
    "needs_unknown": f"needs 只能寫 {'、'.join(kinds.NEEDS)}",
    "precheck_kind": "事前確認的種類要是 precheck、範圍要是 provider；其他項目不能用 precheck",
    "launch_scope": "只有範圍是 game 的項目可以標成開啟遊戲",
    "launch_not_recorded": "由 case 判定的項目沒有自己的結果，不能標成開啟遊戲；標在判定它的那個 case",
    "launch_missing": "有列替補，但是沒有一個會測的項目標成開啟遊戲（is_launch），遊戲打不開時沒辦法換替補：標上那一項，或不列替補",
    "derive_unknown": "只有測試項目可以用 derive_from，而且只能寫清單裡的 case",
    "derive_not_tested": "用來判定它的 case 這次不會測：拿掉那個 case 改成自己測，或這一項也寫不會測",
    "no_method": "沒有辦法得到結果：不自己測，也沒有適用這間遊戲商的 case",
    "source_wrong": "測法的來源不對：只由 case 判定的項目寫 case；自己測的項目與事前確認，測法是 AI 寫的，要寫 supplement",
    "governs_unknown": "governs 只能由事前確認使用，而且要是同一個類型的測試項目",
    "provider_name_in_text": "文字裡不要直接寫遊戲商名稱，改寫 {遊戲商}",
    "provider_name_alike": "文字裡有很像遊戲商名稱的字；是名稱就改寫 {遊戲商}，不是就換個說法",
    "other_case_in_text": "文字裡不要寫 case 的編號或「同上」：表單增刪以後會變，記住的測法就指到別的 case；直接寫出做法",
    "skip_not_used": "這一項會測，不測的原因與原話（skip_reason、skip_quote）要是 null",
    "skip_reason_bad": f"不會測的原因只能是 {'、'.join(kinds.SKIP_REASONS)}",
    "skip_quote_missing": "測試人員指定不測的，要附原話",
    "skip_reason_untrue": "不會測的原因跟計畫寫的不符",
    "method_missing": "沒有寫怎麼測",
    "fail_when_missing": "沒有寫預期，或沒有寫什麼情況算未通過",
    "fail_when_same": "未通過的情況跟預期寫的一樣，永遠分不出有沒有通過",
    "search_places_missing": "沒有寫要找過哪些地方才能說沒有這個功能，或其中有空白的",
    "no_second_member": "要用第二個會員測，但是計畫沒有第二個會員：有帳號就加進 members，沒有就寫不會測（no_account）",
    "settings_not_allowed": "設定檔的 TEST_ACCOUNTS 是 none，不能改任何後台設定：settings 要是 []，需要改設定的項目寫不會測（settings_off）",
    "setting_unknown": "setting 不對",
    "setting_id": "id 不對",
    "setting_timing": "timing 不對",
    "setting_level": "level 不對",
    "setting_target": "target 不對",
    "setting_providers": "providers 不對",
    "setting_page": "page 不對",
    "setting_to": "to 不對",
    "setting_items": "items 不對",
    "setting_affects": "affects 不對",
}


def problem(code, item_id=None, detail=None):
    return {"code": code, "id": item_id, "text": f"{TEXTS[code]}：{detail}" if detail else TEXTS[code]}


# ---- 欄位的型態 ----


PLAN_SHAPE = {"schema": lambda value: is_count(value) and value == 1, "snapshot_sha256": is_text, "platform": is_text,
              "members": is_list_of(), "only": lambda value: value is None or is_texts(value),
              "providers": is_list_of(), "settings": is_list_of(), "entries": is_list_of()}
MEMBER_SHAPE = {"name": is_text, "role": one_of(MEMBER_ROLES), "agent": is_text_or_none}
PROVIDER_SHAPE = {
    "name": is_text,
    "type": is_text,
    "entrances": is_list_of({"id": is_text, "state": is_text, "main": is_flag}),
    "total_games": is_count,
    "games_evidence": is_text,
    "games": is_list_of({"name": is_text, "role": one_of(ROLES)}),
}
SETTING_SHAPE = {
    "id": is_text,
    "setting": is_text,
    "timing": is_text,
    "level": is_text,
    "target": is_text_or_none,
    "providers": is_texts,
    "page": is_text,
    "to": is_text,
    "items": is_texts,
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
# 計畫裡成串的四種：（鍵, 每一筆一定要有的欄位, 可以不寫的欄位, 用哪一欄指出是哪一筆, 能不能有別的欄位）。
# entries 與 settings 不能有別的：舊版的欄位寫了也沒有程式會讀，留著只會讓人以為程式會照著核對
PARTS = (
    ("members", MEMBER_SHAPE, {}, "name", True),
    ("providers", PROVIDER_SHAPE, {}, "name", True),
    ("settings", SETTING_SHAPE, {"affects": is_texts}, "id", False),
    ("entries", ENTRY_SHAPE, {}, "id", False),
)


def shape_problems(plan):
    """哪裡的哪幾個欄位不對、哪幾個不認得。名稱或識別碼本身不對時，用第幾個（從 0 起）指出來。"""
    wrong = wrong_keys(plan, PLAN_SHAPE)
    if wrong:
        return [problem("bad_shape", detail="、".join(wrong))]
    found = []
    for key, shape, optional, name, open_ended in PARTS:
        for nth, part in enumerate(plan[key]):
            written = part if isinstance(part, dict) else {}
            wrong = wrong_keys(part, shape) + [field for field, check in optional.items() if field in written and not check(written[field])]
            who = f"{key}[{nth}]" if name in wrong else part[name]
            unknown = [] if open_ended else [common.norm(field) for field in written if field not in shape and field not in optional]
            found += [problem("bad_shape", who, "、".join(wrong))] if wrong else []
            found += [problem("unknown_field", who, "、".join(unknown))] if unknown else []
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


def member_with_role(plan, role):
    """這個角色的會員帳號；計畫沒有就是 None。"""
    return next((member["name"] for member in plan["members"] if member["role"] == role), None)


def member_problems(plan):
    """這次用的會員。"""
    codes, members = [], plan["members"]
    roles, names = ([member[key] for member in members] for key in ("role", "name"))
    if roles.count("main") != 1:
        codes.append("member_main")
    if roles.count("second") > 1:
        codes.append("member_second")
    agents = [member["agent"] for member in members if member["agent"] is not None]
    if not all(map(is_one_line, names + agents)) or len({name.lower() for name in names}) != len(names):
        codes.append("member_name")
    return [problem(code) for code in codes]


def provider_problems(session, provider, mode, has_second):
    """一間遊戲商的入口與要測的遊戲。has_second：這次有沒有第二個會員。"""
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
    if has_second and not second:
        codes.append("second_member_missing")
    elif second and not has_second:
        codes.append("second_member_unused")
    elif set(second) & set(main) and set(lobby) - set(main):
        codes.append("second_member_same")
    return [problem(code, provider["name"]) for code in codes]


def plan_problems(session, plan, snapshot, tabs):
    codes = []
    if plan["snapshot_sha256"] != build_snapshot.content_hash(snapshot):
        codes.append("snapshot_mismatch")
    if not build_snapshot.is_current(session, snapshot):
        codes.append("lists_outdated")
    if plan["platform"] != common.platform_of(session):
        codes.append("platform_mismatch")
    planned, wanted = (sorted((p["name"], p["type"]) for p in source["providers"]) for source in (plan, tabs))
    if planned != wanted:
        codes.append("provider_mismatch")
    mode, has_second = common.read_session(session, "session.json")["mode"], member_with_role(plan, "second") is not None
    found = [problem(code) for code in codes] + member_problems(plan)
    return found + [each for p in plan["providers"] for each in provider_problems(session, p, mode, has_second)]


# ---- 要改的後台設定 ----


def affected(setting):
    """一筆設定寫的、也會受影響的帳號（affects）；可以不寫，沒寫就是沒有。"""
    return setting.get("affects", [])


class SettingChecks:
    """檢查計畫裡一筆要改的後台設定。每個方法檢查一個欄位，回傳應該怎麼寫；沒有問題是 None。

    只看格式、是不是允許改的設定、改的是不是這次的測試帳號與入口。改成什麼、怎麼改回是 AI 寫的文字（page、to），印在確認畫面給測試人員看，程式不比對。
    """

    def __init__(self, plan, accounts):
        self.accounts, self.members = accounts, [member["name"] for member in plan["members"]]
        self.providers = {provider["name"]: provider for provider in plan["providers"]}
        self.ids = [setting["id"] for setting in plan["settings"]]
        self.entries = {entry["id"] for entry in plan["entries"]}

    def problems(self, setting):
        if setting["setting"] not in SETTINGS:
            return [problem("setting_unknown", setting["id"], f"可以改的只有 {'、'.join(SETTINGS)}")]
        checks = {"setting_id": self.number, "setting_timing": self.timing, "setting_level": self.level, "setting_target": self.target,
                  "setting_providers": self.provider_names, "setting_page": self.page, "setting_to": self.to, "setting_items": self.items,
                  "setting_affects": self.affects}
        found = {code: check(setting) for code, check in checks.items()}
        return [problem(code, setting["id"], wrong) for code, wrong in found.items() if wrong]

    def number(self, setting):
        fine = SETTING_ID.fullmatch(setting["id"]) and self.ids.count(setting["id"]) == 1
        return None if fine else "要是 S 加數字（例如 S1），而且不重複"

    def timing(self, setting):
        return None if setting["timing"] in TIMINGS else f"只能是 {'、'.join(TIMINGS)}"

    def level(self, setting):
        levels = SETTINGS[setting["setting"]]["levels"]
        return None if setting["level"] in levels else f"這種設定只能是 {'、'.join(f'{level}（{LEVELS[level]}）' for level in levels)}"

    def target(self, setting):
        level, target, is_member = setting["level"], setting["target"], setting["target"] in self.members
        if level == "member" and not (is_member and target in self.accounts):
            return "要是這次的會員，而且在設定檔的 TEST_ACCOUNTS 裡"
        if level == "agent" and (is_member or target not in self.accounts):
            return "要是設定檔的 TEST_ACCOUNTS 裡的代理"
        entrances = [[entrance["id"] for entrance in self.providers[name]["entrances"]] for name in setting["providers"] if name in self.providers]
        if level == "site" and not all(target in ids for ids in entrances):
            return "要是 providers 那間遊戲商的入口編號；一筆只改一個入口"
        return None

    def provider_names(self, setting):
        names = setting["providers"]
        fine = names and set(names) <= set(self.providers) and len(set(names)) == len(names)
        return None if fine else "要是這次測的遊戲商，至少一間、不重複"

    def page(self, setting):
        return None if common.is_said(setting["page"]) else "要寫在後台的哪一頁改"

    def to(self, setting):
        return None if common.is_said(setting["to"]) else "要寫改成什麼、測完怎麼改回"

    def items(self, setting):
        others = [item_id for item_id in setting["items"] if item_id not in self.entries]
        return f"計畫裡沒有這幾項：{'、'.join(others)}" if others else None

    def affects(self, setting):
        named = affected(setting)
        return None if all(map(is_one_line, named)) and len(set(named)) == len(named) else "每一個都要是帳號，不重複；沒有就寫 []，或不寫這一欄"


def setting_problems(plan, accounts):
    """要改的後台設定。accounts 是設定檔的 TEST_ACCOUNTS，none 是 None。"""
    if plan["settings"] and accounts is None:
        return [problem("settings_not_allowed")]
    checks = SettingChecks(plan, accounts)
    return [found for setting in plan["settings"] for found in checks.problems(setting)]


# ---- 各個項目 ----


def in_scope(plan, index):
    """這次要有結果的識別碼：清單的每一項；只測幾項（only）時，是那幾項加上判定它們的 case。"""
    if plan["only"] is None:
        return list(index)
    cases = [case for entry in plan["entries"] if entry["id"] in plan["only"] for case in entry["derive_from"]]
    return [item_id for item_id in index if item_id in plan["only"] or item_id in cases]


def missing_or_repeated(plan, index):
    """這次要有結果的每一項要剛好出現一次。"""
    only, wanted = plan["only"], in_scope(plan, index)
    times = collections.Counter(entry["id"] for entry in plan["entries"])
    found = [problem("only_wrong")] if only is not None and not (only and set(only) <= set(index) and len(set(only)) == len(only)) else []
    found += [problem("item_missing", item_id) for item_id in wanted if item_id not in times]
    found += [problem("item_not_in_only" if item_id in index else "item_unknown", item_id) for item_id in times if item_id not in wanted]
    return found + [problem("item_duplicate", item_id) for item_id, count in times.items() if count > 1]


def texts_written(entry):
    """一項裡由 AI 寫的文字（整理過空白）：做法、預期、未通過、找過的地方。"""
    return [common.norm(text) for text in (entry["method"]["text"], entry["expect"], entry["fail_when"], *entry["search_places"])]


def left_to_cases(entry):
    """只由 test case 判定的全檢表項目：沒有自己的結果，它自己寫的範圍與能力沒有人照著做。"""
    return bool(entry["derive_from"]) and not entry["own_test"]


class EntryChecks:
    """檢查計畫裡的一項。各個方法回傳問題代碼的清單。"""

    def __init__(self, plan, snapshot, tabs, config):
        self.snapshot, self.providers = snapshot, tabs["providers"]
        self.has_second, self.can_set = member_with_role(plan, "second") is not None, config["test_accounts"] is not None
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

    def using(self, entry):
        """適用這一項的遊戲商。"""
        return [p for p in self.providers if build_snapshot.applies(self.snapshot, entry["id"], p)]

    def launch_problems(self, plan):
        """有列替補的遊戲商，要有一個會測的「開啟遊戲」項目。"""
        launch = [e["id"] for e in plan["entries"] if e["is_launch"] and e["will_test"] and not self.judged_by_cases(e)]
        return [problem("launch_missing", provider["name"]) for provider in plan["providers"]
                if names_with_role(provider, "backup") and not any(build_snapshot.applies(self.snapshot, i, provider) for i in launch)]

    def words(self, entry):
        """種類、範圍、能力要是認得的字。種類只是標籤；只有事前確認要跟清單一致：它的結果是答案，不是通過或未通過。"""
        codes = []
        if entry["kind"] not in kinds.KINDS:
            codes.append("kind_unknown")
        if entry["scope"] not in SCOPES:
            codes.append("scope_unknown")
        if not set(entry["needs"]) <= set(kinds.NEEDS):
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
        return any(not any(build_snapshot.applies(self.snapshot, case, p) for case in cases) for p in self.using(entry))

    def same_type_item(self, precheck_id, item_id):
        return self.section(item_id) == "item" and self.index[item_id]["type"] == self.index[precheck_id]["type"]

    def texts(self, entry):
        """AI 寫的文字不能直接寫遊戲商名稱，也不能有很像名稱的字，或指到別的 case。看的是整理過空白的文字，跟印出來的一樣。"""
        texts = texts_written(entry)
        replaced = [build_snapshot.canonicalise(text, self.names) for text in texts]
        codes = ["provider_name_in_text"] if any(sum(times.values()) for _, times in replaced) else []
        if any(build_snapshot.near_misses(text, name) for text, _ in replaced for name in self.names if name):
            codes.append("provider_name_alike")
        if any(OTHER_CASE.search(text) for text in texts):
            codes.append("other_case_in_text")
        return codes

    def skipped(self, entry):
        """不會測的項目：原因要在規定之內，而且是真的。"""
        reason = entry["skip_reason"]
        if reason not in kinds.SKIP_REASONS:
            return ["skip_reason_bad"]
        if reason == "tester_excluded":
            return [] if common.is_said(entry["skip_quote"]) else ["skip_quote_missing"]
        has_case = self.section(entry["id"]) == "case" or bool(entry["derive_from"])
        true = {
            "settings_off": "settings" in entry["needs"] and not self.can_set,
            "no_account": "second_account" in entry["needs"] and not self.has_second,
            "other_site": True,  # 程式看不出來，列在確認畫面給測試人員核對
            "no_method": not has_case and not common.is_said(entry["method"]["text"]),
        }[reason]
        return [] if true else ["skip_reason_untrue"]

    def tested(self, entry):
        """會測的項目：寫得完整，需要的帳號也有。"""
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
        if "second_account" in entry["needs"] and not self.has_second:
            codes.append("no_second_member")
        if "settings" in entry["needs"] and not self.can_set:
            codes.append("settings_not_allowed")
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
    config = common.read_session(session, "config.json")
    checks = EntryChecks(plan, snapshot, tabs, config)
    found = plan_problems(session, plan, snapshot, tabs) + checks.launch_problems(plan)
    found += missing_or_repeated(plan, checks.index)
    found += setting_problems(plan, config["test_accounts"])
    return found + [each for entry in plan["entries"] for each in checks.problems(entry)]


# ---- 不擋下、請測試人員在確認畫面核對的 ----
# 這幾種是在猜「這樣測夠不夠」，程式猜的可能不對，所以不擋；有才列，沒有不列。印在哪裡由 plan_render.py 決定。
# 說法會原樣印給測試人員看：用平常的話寫，不寫欄位名稱，也不寫「請核對」（由印的地方加）。

TO_CHECK = {
    "bets_once": "要下注的項目沒有一項是每款遊戲都測的：只下過一款遊戲，就會算測完",
    "setting_not_planned": "文字提到要改後台設定才看得出結果的字，計畫卻沒有要改設定",
    "setting_missing": "要改後台設定才能測，會改的設定裡卻沒有一筆是為了測它",
    "setting_prepare_site": "整站的設定與刪除注單通常測完馬上改回，這一筆卻寫整個測試期間都改著：同站的其他人整段時間都會受影響",
    "setting_no_items": "測完馬上改回的設定，沒有寫是為了測哪一項",
    "setting_items_not_tested": "為了測這幾項而改，它們卻不會測，或沒有寫要改後台設定",
    "setting_affects_missing": "這個代理底下還有不在 TEST_ACCOUNTS 的會員，計畫沒有列出他也會受影響",
}


def reminder(code, about, item_id, names=()):
    """要核對的一件事。about 說 id 是什麼：provider 遊戲商名稱、setting 設定的編號、entry 項目的識別碼；names 是 text 冒號後面列的那幾樣。"""
    names = list(names)
    return {"code": code, "about": about, "id": item_id, "names": names, "text": TO_CHECK[code] + (f"：{'、'.join(names)}" if names else "")}


def bets_once(plan, snapshot):
    """哪幾間遊戲商要下注的項目（needs 有 bet、有自己的結果）沒有一項是每款遊戲都測的。沒有要下注的項目的不算。"""
    betting = [entry for entry in plan["entries"] if entry["will_test"] and "bet" in entry["needs"] and not left_to_cases(entry)]
    scopes = {provider["name"]: {entry["scope"] for entry in betting if build_snapshot.applies(snapshot, entry["id"], provider)} for provider in plan["providers"]}
    return [name for name, found in scopes.items() if found and "game" not in found]


def settings_to_check(plan, accounts):
    """要改的後台設定裡要核對的：整站的整段時間都改著、沒寫為了測哪一項、列的項目不會測、代理底下還有別的會員。accounts 同 setting_problems()。"""
    with_setting = {entry["id"] for entry in plan["entries"] if entry["will_test"] and "settings" in entry["needs"]}
    found = []
    for setting in plan["settings"]:
        if setting["timing"] == "prepare" and setting["level"] in FOR_EVERYONE:
            found.append(reminder("setting_prepare_site", "setting", setting["id"]))
        if setting["timing"] == "test" and not setting["items"]:
            found.append(reminder("setting_no_items", "setting", setting["id"]))
        idle = [item_id for item_id in setting["items"] if item_id not in with_setting]
        if idle:
            found.append(reminder("setting_items_not_tested", "setting", setting["id"], idle))
        under = [member["name"] for member in plan["members"] if setting["level"] == "agent" and member["agent"] == setting["target"]]
        missing = [name for name in under if name not in (*(accounts or ()), *affected(setting))]
        if missing:
            found.append(reminder("setting_affects_missing", "setting", setting["id"], missing))
    return found


def entries_to_check(plan, snapshot):
    """會測的項目裡要核對的：文字提到 NEED_A_SETTING 的字卻沒有要改設定；需要改設定，卻有適用的遊戲商沒有一筆設定列到它。

    只由 case 判定的項目，看的是那些 case 有沒有要改設定。事前確認問的是有沒有這個功能，不算。
    """
    index, entries = build_snapshot.index_items(snapshot), {entry["id"]: entry for entry in plan["entries"]}
    found = []
    for entry in (entry for entry in plan["entries"] if entry["will_test"] and entry["kind"] != "precheck"):
        item = index.get(entry["id"]) or {"name": "", "text": ""}
        words = [term for term in NEED_A_SETTING if term in item["name"] + item["text"]]
        judged_by = [entries[case] for case in entry["derive_from"] if case in entries] if left_to_cases(entry) else [entry]
        if words and not any("settings" in each["needs"] for each in judged_by):
            found.append(reminder("setting_not_planned", "entry", entry["id"], words))
        if "settings" in entry["needs"] and not left_to_cases(entry):
            listed = {name for setting in plan["settings"] if entry["id"] in setting["items"] for name in setting["providers"]}
            without = [p["name"] for p in plan["providers"] if build_snapshot.applies(snapshot, entry["id"], p) and p["name"] not in listed]
            if without:
                found.append(reminder("setting_missing", "entry", entry["id"], without))
    return found


def to_check(session):
    """不擋下、要請測試人員在確認畫面核對的地方：[{"code", "about", "id", "names", "text"}]，沒有是 []。計畫要先通過 validate()。

    code 是 TO_CHECK 的代碼；about 與 id 說是哪一間遊戲商、哪一筆設定或哪一項（見 reminder()）；text 是給人看的一句，沒有「請核對」這幾個字。
    順序：遊戲商、設定、項目，各照計畫裡的順序。describe() 可以把它們變成一條一行。
    """
    plan, snapshot = common.read_session(session, "plan.json"), common.read_session(session, "lists", "test-list.json")
    accounts = common.read_session(session, "config.json")["test_accounts"]
    found = [reminder("bets_once", "provider", name) for name in bets_once(plan, snapshot)]
    return found + settings_to_check(plan, accounts) + entries_to_check(plan, snapshot)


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
