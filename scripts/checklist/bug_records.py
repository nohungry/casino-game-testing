#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""bug_records.py — 一次測試看到的每一個問題，現在各是什麼狀態。不是命令列程式，由 bugs.py 使用。

紀錄（只增加，不改寫）：
  findings.jsonl      每一站各自的：不屬於任何項目的問題。
  bugs.jsonl          放在第一站的資料夾：written 寫好的說明、decided 測試人員的決定、batch 哪幾筆做成了一批。
                      那一批核對過（sheet_batch.py check），寫成的就是已經登記，不另外記。
  declined-bugs.json  放在共用資料夾：測試人員決定過不登記的，以後的測試也算。

測試人員的決定只算他當時看到的那幾款遊戲、那幾站（covers），之後多看到的要再問。以前決定過不登記的，同一項而且看到的很像才照舊；
同一項但看到的不同，可能是另一個問題，也要再問。

不用再複查（audit.py off）以後，一個問題可能一部分確定、一部分沒有複查過：確定的照舊登記，沒複查過的那幾款、那幾站要另外問（undecided）。
這時的決定（decided 有 part）只管沒複查的那一部分：說要，算進來；說不要，不動已經確定的，之後又多看到的再問。
"""
import os

import common
import runs
import sheet_batch
from bug_rules import TO_DO, UNREVIEWED, WHOLE_PROVIDER, WHY, SiteResults, alike, problem_only
from checks_validate import CHECKS, unreadable_lines
from common import Refused

FINDINGS, BUGS = "findings.jsonl", "bugs.jsonl"
DECLINED = "declined-bugs.json"

STATES = {
    "to_write": "確定的，還沒寫說明",
    "written": "寫好了，還沒登記",
    "in_batch": "已經做成一批",
    "registered": "已經登記",
    "add_site": "已經登記，另一站也看到",
    "to_do": "還沒測完",
    "ask": "要請測試人員決定",
    "declined": "測試人員決定過不登記",
    "not_a_bug": "不算 Bug",
    "same_as": "跟另一筆相同",
}
REGISTERING = ("written", "in_batch", "registered", "add_site")  # 登記了，或寫好要登記的
NOT_A_BUG = {"game_art_english": "遊戲美術裡的英文", "vague_message": "中文但說得模糊的提示", "not_provided": "「遊戲商未提供」的欄位",
             "reel_click_spins": "點轉輪區會直接轉一局"}


def read_log(session, name):
    """一個紀錄檔的每一筆。有讀不出來的行就丟 Refused：少看一行，可能把登記過的當成沒有。測試人員同意作廢的行不算。"""
    voids = [record for record in common.read_jsonl(os.path.join(session, CHECKS))[0] if record["type"] == "void_line"]
    broken = [str(line["line"]) for line in unreadable_lines(session, voids)[0] if line["log"] == name]
    if broken:
        raise Refused(f"{name} 第 {'、'.join(broken)} 行讀不出來；測試人員同意後，用 checks_append.py void-line --session '{session}' --log {name} 作廢，再執行一次")
    return common.read_jsonl(os.path.join(session, name))[0]


def read_declined():
    """測試人員決定過不登記的。"""
    path = os.path.join(common.home_dir(), DECLINED)
    try:
        return common.read_json(path)["bugs"]
    except FileNotFoundError:
        return []
    except (ValueError, KeyError, TypeError):
        raise Refused(f"{common.absolute(path)} 壞了，讀不出以前決定過不登記的 Bug；把這個檔案改名後再執行一次，那些問題會重新問測試人員") from None


def save_declined(entries):
    common.write_json_atomic(os.path.join(common.home_dir(), DECLINED), {"schema": 1, "bugs": entries})


class Log:
    """bugs.jsonl 記到現在的樣子。"""

    def __init__(self, session):
        self.session = session
        self.read()

    def read(self):
        """每個問題最新的說明（written）、另一站的截圖（added）與決定（decided）；已經登記的（registered），還沒核對的批次（pending）。"""
        self.written, self.added, self.decided, self.batches = {}, {}, {}, {}
        self.parts = {}  # {問題: 只管沒複查那一部分的決定}，依先後
        for record in read_log(self.session, BUGS):
            key = record.get("key")
            if record["type"] == "batch":
                self.batches[record["batch"]] = record["bugs"]
            elif record["type"] == "written":
                (self.added if record["way"] == "shots" else self.written)[key] = record
            elif record.get("part"):
                self.parts.setdefault(key, []).append(record)
                if record["register"] and self.written.get(key, {}).get("way") == "not_a_bug":  # 原本寫不算 Bug 的，要重新寫說明
                    self.written.pop(key)
            else:
                self.parts.pop(key, None)  # 對整個問題的決定，蓋掉之前只管一部分的
                self.decided[key] = record
                if record["register"] and self.written.get(key, {}).get("way") != "text":  # 原本寫不登記的，要重新寫說明
                    self.written.pop(key, None)
        self.checked, numbers = sheet_batch.checked(self.session), sheet_batch.numbers(self.session)
        self.registered = {bug["key"]: bug for n in sorted(self.batches) for bug in self.registered_in(n)}
        self.pending = {n: bugs for n, bugs in self.batches.items() if n in numbers and n not in self.checked}  # 批次檔壞了而刪掉的，要再做一批

    def registered_in(self, n):
        """第 n 批裡登記了的；還沒核對的是空的。"""
        lost = self.checked[n]["not_written"] if n in self.checked else None
        return [] if lost is None else [bug for bug in self.batches[n] if not set(bug["cells"]) & set(lost)]

    def places_decided(self, key):
        """（測試人員說要登記的地方, 沒複查的那一部分裡說不要的地方）；同一個地方照最後一次說的。"""
        decided = self.decided.get(key)
        approved, refused = set(decided["covers"]) if decided and decided["register"] else set(), set()
        for record in self.parts.get(key, []):
            mine, other = (approved, refused) if record["register"] else (refused, approved)
            mine.update(record["covers"])
            other.difference_update(record["covers"])
        return approved, refused

    def add(self, kind, **content):
        common.append_jsonl(os.path.join(self.session, BUGS), {"type": kind, "ts": common.now_ts(), **content})
        self.read()


def finding_key(record, label):
    return f"{record['provider']}:{record['id']}@{label}"


def said_before(entry):
    """以前決定不登記的一筆，給人看的說明。"""
    return f"在 {entry['at']} 決定過不登記「{entry['quote']}」（{entry['texts'][0]}）"


def place_of(entry):
    """在哪裡看到的，例如「甲站 G1」。"""
    return entry["site"] if entry["target"] == WHOLE_PROVIDER else f"{entry['site']} {entry['target']}"


class Run:
    """一次測試的全部站點、看到的問題與登記的紀錄。"""

    def __init__(self, session):
        self.sites = [SiteResults(site) for site in runs.sites_of(session)]
        self.session = self.sites[0].session
        self.log, self.declined = Log(self.session), read_declined()
        self.providers = [provider["name"] for provider in common.read_session(self.session, "lists", "tabs.json")["providers"]]

    def names(self, provider):
        """遊戲商與它的遊戲的名稱；比對兩段說明像不像時不看它們。"""
        plans = [site.data.plan["providers"] for site in self.sites if site.data]
        return [provider, *(game["name"] for plan in plans for each in plan if each["name"] == provider for game in each["games"])]

    def in_order(self, labels):
        return [site.label for site in self.sites if site.label in labels]

    def candidates(self, provider):
        """這間遊戲商看到的每一個問題 {key: 內容}。"""
        if provider not in self.providers:
            raise Refused(f"這次測試沒有遊戲商「{provider}」，有的是：{'、'.join(self.providers)}")
        seen = {}
        for site in self.sites:
            for item_id, entries in site.failures(provider).items():
                seen.setdefault(f"{provider}:{item_id}", []).extend(entries)
            for record in read_log(site.session, FINDINGS):
                if record["provider"] == provider:
                    seen[finding_key(record, site.label)] = [site.finding(record)]
        for key, bug in self.log.registered.items():
            if bug["provider"] == provider:
                seen.setdefault(key, [])  # 登記以後不再是未通過的，也要列出來
        found = {key: self.candidate(provider, key, entries) for key, entries in seen.items()}
        for one in found.values():
            self.merge(one, found)
        for one in found.values():
            one["state"], one["why"] = self.state_of(one, found)
            if one["state"] in ("ask", "declined"):  # 整個問題還要決定（或決定過不登記）：決定是對整個問題的，不分部分
                one["undecided"] = []
        return found

    def find(self, key):
        """（key 是這個的問題, 同一間遊戲商的全部問題）。"""
        for provider in self.providers:
            found = self.candidates(provider) if key.startswith(provider + ":") else {}
            if key in found:
                return found[key], found
        raise Refused(f"沒有「{key}」這個問題；key 要照抄 propose 印的")

    def candidate(self, provider, key, seen):
        """一個問題。counted 是確定的，加上測試人員看過、同意登記的。games、sites、shots 是登記時要寫的。"""
        decided = self.log.decided.get(key)
        approved, refused = self.log.places_decided(key)
        counted = [entry for entry in seen if entry["why"] is None or place_of(entry) in approved]
        bug, written, added = self.log.registered.get(key), self.log.written.get(key), self.log.added.get(key)
        shots = bug["shots"] if bug else written["shots"] if written else []
        is_item, item_id = all(entry["item_hash"] for entry in seen), key.removeprefix(provider + ":")
        # 有確定的部分（或已經登記、測試人員說過要登記），其他沒複查過的才要另外問；整個都沒確定的照原本的 ask
        partly = bool(bug or (decided and decided["register"]) or approved or any(entry["why"] is None for entry in seen))
        unreviewed = list(dict.fromkeys(place_of(entry) for entry in seen if entry["why"] == UNREVIEWED and place_of(entry) not in approved))
        declined_whole = decided and not decided["register"]
        return {
            "key": key,
            "provider": provider,
            "label": seen[0]["label"] if seen else bug["label"],
            "seen": seen,
            "counted": counted,
            "undecided": [place for place in unreviewed if place not in refused] if partly and not declined_whole else [],
            "refused": [place for place in unreviewed if place in refused],
            "on_phone": {entry["on_phone"] for entry in counted if entry["item_hash"]},  # 算數的項目要不要用手機版看；不屬於任何項目的看不出來
            "games": list(dict.fromkeys(entry["game"] for entry in counted if entry["game"])),
            "every_game": self.names(provider)[1:],
            "sites": self.in_order({entry["site"] for entry in counted}),
            "shots": [*shots, *(shot for shot in (added["shots"] if added else []) if shot not in shots)],
            "other_sites": {site.label: self.about_other_site(site, provider, item_id, seen) for site in self.sites} if is_item else {},
        }

    @staticmethod
    def about_other_site(site, provider, item_id, seen):
        """還沒算在這個問題裡的一站，現在是什麼情況。"""
        reasons = [f"{entry['target']}：{WHY[entry['why']]}" for entry in seen if entry["site"] == site.label and entry["why"]]
        return "；".join(reasons) or site.state_text(provider, item_id)

    def merge(self, one, found):
        """寫明跟這次另一筆相同的，站點、遊戲、截圖都算到那一筆。"""
        written = self.log.written.get(one["key"])
        target = found.get(written["same_as"]) if written and written["way"] == "same_as" else None
        if target and one["counted"] and not self.state_of_declined(one):
            target["sites"] = self.in_order({*target["sites"], *one["sites"]})
            target["on_phone"] = target["on_phone"] | one["on_phone"]
            target["games"] = list(dict.fromkeys([*target["games"], *one["games"]]))
            target["shots"] = [*target["shots"], *(shot for shot in one["shots"] if shot not in target["shots"])]

    # ---- 狀態 ----

    def state_of(self, one, found):
        """（狀態, 說明）；先符合的決定。"""
        written, bug, declined = self.log.written.get(one["key"]), self.log.registered.get(one["key"]), self.state_of_declined(one)
        batch = next((n for n, bugs in self.log.pending.items() if one["key"] in [each["key"] for each in bugs]), None)
        if batch:
            return "in_batch", f"在第 {batch} 批，還沒核對完"
        if declined:
            return declined[0], declined[1] + (f"；已經登記成第 {bug['no']} 號，要拿掉的話由測試人員刪除" if bug else "")
        if bug:
            return self.state_of_registered(one, bug)
        if not one["counted"]:
            if one["seen"] and all(place_of(entry) in one["refused"] for entry in one["seen"]):
                return "declined", "沒有複查過，測試人員決定不登記"
            why = [f"{place_of(entry)}：{WHY[entry['why']]}" for entry in one["seen"]]
            return "to_do" if {entry["why"] for entry in one["seen"]} <= set(TO_DO) else "ask", "；".join(why)
        if not written:
            return "to_write", ""
        if written["way"] == "same_as":
            return self.state_of_same(written, found)
        return ("not_a_bug", NOT_A_BUG[written["not_a_bug"]]) if written["way"] == "not_a_bug" else ("written", "")

    def state_of_same(self, written, found):
        same_as = written["same_as"]
        if isinstance(same_as, int):
            return "same_as", f"表單第 {same_as} 列：{written['text']}"
        if same_as not in found or self.state_of(found[same_as], found)[0] not in REGISTERING:
            return "to_write", f"原本併到 {same_as}，那一筆現在不登記，要重新寫"
        return "same_as", f"併到 {same_as}"

    def state_of_registered(self, one, bug):
        more = [label for label in one["sites"] if label not in bug["sites"]]
        lacking = "、".join(label for label in more if label not in {shot["site"] for shot in self.new_shots(one)})
        if lacking:
            return "add_site", f"已經登記成第 {bug['no']} 號，{lacking}後來也看到，還沒有{lacking}的截圖"
        return ("written", f"第 {bug['no']} 號要加上{'、'.join(more)}") if more else ("registered", f"第 {bug['no']} 號")

    def new_shots(self, one):
        """還沒放進表單的截圖。"""
        bug = self.log.registered.get(one["key"])
        return [shot for shot in one["shots"] if not bug or shot not in bug["shots"]]

    def state_of_declined(self, one):
        """測試人員決定過不登記的（狀態, 說明）；沒有就是 None。這次說要登記的、已經登記的，以前的決定不算。"""
        decided = self.log.decided.get(one["key"])
        if decided and not decided["register"]:
            seen = [entry for entry in one["seen"] if entry in one["counted"] or entry["why"] == UNREVIEWED]  # 沒複查過的新地方也要問
            more, quote = list(dict.fromkeys(place_of(entry) for entry in seen if place_of(entry) not in decided["covers"])), f"測試人員決定不登記「{decided['quote']}」"
            return ("ask", f"{quote}，之後 {'、'.join(more)} 也看到") if more else ("declined", quote)
        if decided or one["key"] in self.log.registered:
            return None
        known = [(entry, self.declined_as(one["provider"], entry)) for entry in one["seen"]]
        earlier = [before for _, before in known if before]
        different = [place_of(entry) for entry, before in known if not before and (entry in one["counted"] or entry["why"] == UNREVIEWED)]
        same_item = [*earlier, *self.declined_item(one)]
        if same_item and different:
            return "ask", f"這一項{said_before(same_item[0])}，這次 {'、'.join(different)} 看到的不同"
        return ("declined", said_before(earlier[0])) if earlier else None

    def declined_like(self, provider, texts):
        """這間遊戲商以前決定過不登記、說明跟 texts 其中一段很像的。"""
        names = self.names(provider)
        return [entry for entry in self.declined if entry["provider"] == provider
                and any(alike(problem_only(before, names), problem_only(text, names)) for before in entry["texts"] for text in texts)]

    def declined_as(self, provider, entry):
        """以前決定過不登記、跟現在看到的是同一個問題的那一筆：說明很像，而且是同一項（不屬於任何項目的只看說明）；沒有是 None。"""
        return next((before for before in self.declined_like(provider, [entry["text"]]) if entry["item_hash"] in (None, before["item_hash"])), None)

    def declined_item(self, one):
        """這間遊戲商以前決定過不登記、是同一項的。"""
        hashes = {entry["item_hash"] for entry in one["seen"]} - {None}
        return [entry for entry in self.declined if entry["provider"] == one["provider"] and entry["item_hash"] in hashes]

    def changes(self, one):
        """登記以後變了的地方。"""
        bug = self.log.registered.get(one["key"])
        if not bug:
            return []
        gone = [f"{label}現在不算未通過（{one['other_sites'].get(label, '測試人員決定不登記')}）" for label in bug["sites"] if label not in one["sites"]]
        games = [game for game in one["games"] if game not in bug["games"]]
        return gone + ([f"登記以後在 {'、'.join(games)} 也看到；要寫進第 {bug['no']} 號的話，請測試人員補上"] if games else [])

    def shown(self, one):
        """propose 與 ask 列出的欄位。"""
        seen = [{**{key: entry[key] for key in ("site", "target", "text", "shots")}, "why": WHY[entry["why"]] if entry["why"] else None} for entry in one["seen"]]
        others = {label: text for label, text in one["other_sites"].items() if label not in one["sites"]}
        return {**{key: one[key] for key in ("key", "label", "state", "why", "games", "sites")}, "other_sites": others, "seen": seen, "changed": self.changes(one),
                **{key: one[key] for key in ("undecided", "refused") if one[key]}}
