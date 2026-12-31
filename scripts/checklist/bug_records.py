#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""bug_records.py — 一次測試看到的每一個問題，現在各是什麼狀態。不是命令列程式，由 bugs.py 使用。

紀錄（只增加，不改寫）：
  findings.jsonl      每一站各自的：不屬於任何項目的問題。
  bugs.jsonl          放在第一站的資料夾：written 寫好的說明（或替登記過的補的截圖）、decided 測試人員的決定、batch 哪幾筆做成了一批、
                      on_sheet 登記的那一列不見了，或又回來了。那一批核對過（sheet_batch.py check），寫成的就是已經登記，不另外記。
  declined-bugs.json  放在共用資料夾：測試人員決定過不登記的，與他直接從表單刪掉的，以後的測試也算。

測試人員的決定只算他當時看到的那幾款遊戲、那幾站（covers），之後多看到的要再問。以前決定過不登記的，同一項而且看到的很像才照舊；
同一項但看到的不同，可能是另一個問題，也要再問。
"""
import os

import common
import runs
import sheet_batch
from bug_rules import TO_DO, WHOLE_PROVIDER, WHY, SiteResults, alike, full_text, problem_only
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
    "removed": "測試人員刪除",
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
        """每個問題最新的說明（written）、替登記過的補的截圖（added）、決定（decided），與登記的那一列還在不在表單上（rows）；
        已經登記的（registered）與用過的編號（numbers），還沒核對的批次（pending），上次看表單是哪時候讀的（last_read）。"""
        self.written, self.added, self.decided, self.rows, self.batches, again = {}, {}, {}, {}, {}, set()
        for record in read_log(self.session, BUGS):
            key = record.get("key")
            if record["type"] == "batch":
                self.batches[record["batch"]] = record["bugs"]
            elif record["type"] == "written":
                (self.added if record["way"] == "shots" else self.written)[key] = record
            elif record["type"] == "on_sheet":
                self.rows[key] = record
            else:
                self.decided[key] = record
                gone = record["register"] and not self.rows.get(key, {"there": True})["there"]
                if gone:  # 從表單刪掉以後，他說還是要登記：從寫說明開始，用新的編號
                    again.add((key, self.rows.pop(key)["no"]))
                    self.added.pop(key, None)
                if gone or record["register"] and self.written.get(key, {}).get("way") != "text":  # 原本寫不登記的，也要重新寫說明
                    self.written.pop(key, None)
        self.checked, numbers = sheet_batch.checked(self.session), sheet_batch.numbers(self.session)
        done = [bug for n in sorted(self.batches) for bug in self.registered_in(n)]
        self.registered, self.numbers = {bug["key"]: bug for bug in done if (bug["key"], bug["no"]) not in again}, {bug["no"] for bug in done}
        self.pending = {n: bugs for n, bugs in self.batches.items() if n in numbers and n not in self.checked}  # 批次檔壞了而刪掉的，要再做一批
        self.last_read = max([*(self.checked[n]["read_at"] for n in self.batches if n in self.checked), *(row["read_at"] for row in self.rows.values())], default="")

    def registered_in(self, n):
        """第 n 批裡登記了的；還沒核對的是空的。補上去的圖片（images）沒有放好時，那幾張不算，之後還要補。"""
        if n not in self.checked:
            return []
        lost, found = set(self.checked[n]["not_written"]), []
        for bug in self.batches[n]:
            if "images" in bug and bug["images"]["cell"] in lost:
                bug = {**bug, "shots": [shot for shot in bug["shots"] if shot not in bug["images"]["shots"]]}
            found += [] if set(bug["cells"]) & lost else [bug]
        return found

    def registered_as(self, text):
        """表單上說明是 text 的那一列，是這次登記的哪一筆：後來換過說明的，以前的那幾版也算。不是這次登記的是 None。"""
        return next((self.registered[bug["key"]] for bugs in self.batches.values() for bug in bugs
                     if bug["key"] in self.registered and sheet_batch.same(bug["text"], text)), None)

    def is_removed(self, key):
        """登記的那一列，上次看的時候已經不在表單上。"""
        bug, row = self.registered.get(key), self.rows.get(key)
        return bool(bug and row) and row["no"] == bug["no"] and not row["there"]

    def add(self, kind, **content):
        common.append_jsonl(os.path.join(self.session, BUGS), {"type": kind, "ts": common.now_ts(), **content})
        self.read()


def finding_key(record, label):
    return f"{record['provider']}:{record['id']}@{label}"


def said_before(entry):
    """以前決定不登記的一筆，給人看的說明。quote 是 None 的，是測試人員直接從表單刪掉的。"""
    how = "從表單刪掉過" if entry["quote"] is None else f"決定過不登記「{entry['quote']}」"
    return f"在 {entry['at']} {how}（{entry['texts'][0]}）"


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
        """照這次測試的順序；這次沒有的站（補了另一次測試的截圖才會有）排在後面。"""
        known = [site.label for site in self.sites if site.label in labels]
        return [*known, *sorted(set(labels) - set(known))]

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
        return found

    def find(self, key):
        """（key 是這個的問題, 同一間遊戲商的全部問題）。"""
        for provider in self.providers:
            found = self.candidates(provider) if key.startswith(provider + ":") else {}
            if key in found:
                return found[key], found
        raise Refused(f"沒有「{key}」這個問題；key 要照抄 propose 印的")

    def candidate(self, provider, key, seen):
        """一個問題。counted 是確定的，加上測試人員看過、同意登記的。games、sites、shots 是登記時要寫的；補了另一次測試的截圖（有 device），那一站也算。"""
        decided = self.log.decided.get(key)
        approved = decided["covers"] if decided and decided["register"] else []
        counted = [entry for entry in seen if entry["why"] is None or place_of(entry) in approved]
        bug, written, added = self.log.registered.get(key), self.log.written.get(key), self.log.added.get(key)
        shots = bug["shots"] if bug else written["shots"] if written else []
        shots = [*shots, *(shot for shot in (added["shots"] if added else []) if shot not in shots)]
        is_item, item_id = all(entry["item_hash"] for entry in seen), key.removeprefix(provider + ":")
        return {
            "key": key,
            "provider": provider,
            "label": seen[0]["label"] if seen else bug["label"],
            "seen": seen,
            "counted": counted,
            "games": list(dict.fromkeys(entry["game"] for entry in counted if entry["game"])),
            "every_game": self.names(provider)[1:],
            "sites": self.in_order({*(entry["site"] for entry in counted), *(shot["site"] for shot in shots if "device" in shot)}),
            "shots": shots,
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
            target["games"] = list(dict.fromkeys([*target["games"], *one["games"]]))
            target["shots"] = [*target["shots"], *(shot for shot in one["shots"] if shot not in target["shots"])]

    # ---- 狀態 ----

    def state_of(self, one, found):
        """（狀態, 說明）；先符合的決定。"""
        written, bug, declined = self.log.written.get(one["key"]), self.log.registered.get(one["key"]), self.state_of_declined(one)
        batch = next((n for n, bugs in self.log.pending.items() if one["key"] in [each["key"] for each in bugs]), None)
        if batch:
            return "in_batch", f"在第 {batch} 批，還沒核對完"
        if self.log.is_removed(one["key"]):  # 他說過什麼、後來又在哪裡看到，都一樣
            return "removed", f"第 {bug['no']} 號，{self.log.rows[one['key']]['read_at']} 讀的表單上已經沒有"
        if declined:
            return declined[0], declined[1] + (f"；已經登記成第 {bug['no']} 號，要拿掉的話由測試人員刪除" if bug else "")
        if bug:
            return self.state_of_registered(one, bug)
        if not one["counted"]:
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
        state, why = self.state_of(found[same_as], found) if same_as in found else (None, "")
        if state == "removed":  # 表單上那一列刪掉的，算在它併過去的那一筆；這一筆跟著不登記
            return "declined", f"併到 {same_as}，{why}"
        if state not in REGISTERING:
            return "to_write", f"原本併到 {same_as}，那一筆現在不登記，要重新寫"
        return "same_as", f"併到 {same_as}"

    def state_of_registered(self, one, bug):
        more, new = [label for label in one["sites"] if label not in bug["sites"]], self.new_shots(one)
        lacking = "、".join(label for label in more if label not in {shot["site"] for shot in new})
        if lacking:
            return "add_site", f"已經登記成第 {bug['no']} 號，{lacking}後來也看到，還沒有{lacking}的截圖"
        waiting, devices = self.waiting(one["key"]) or {"shots": []}, {shot.get("device") for shot in new}
        given = {shot["site"] for shot in waiting["shots"] if shot in new and "device" not in shot}
        sites = [label for label in one["sites"] if label in given and label not in more]  # 站點加好了，只剩圖片還沒放好的
        shots_of = [*sites, *(name for device, name in common.PLATFORMS.items() if device in devices)]
        adding = [*([f"加上{'、'.join(more)}"] if more else []), *(f"補上{name}的截圖" for name in shots_of)]
        adding += ["換掉說明"] if adding and self.new_text(one) else []
        return ("written", f"第 {bug['no']} 號要{'、'.join(adding)}") if adding else ("registered", f"第 {bug['no']} 號")

    def waiting(self, key):
        """寫好了、還沒寫進表單的那一筆紀錄：還沒登記的是它的說明；登記過的是要補的截圖，可能有新的說明（text）。沒有是 None。"""
        bug, added = self.log.registered.get(key), self.log.added.get(key)
        if not bug:
            return self.log.written.get(key)
        return added if added and any(shot not in bug["shots"] for shot in added["shots"]) else None

    def new_text(self, one):
        """要寫進表單的整段說明：寫好還沒登記的，或登記過、要換掉說明的。不用寫的是 None。"""
        waiting, bug = self.waiting(one["key"]), self.log.registered.get(one["key"])
        if not waiting or "lines" not in waiting:  # 沒有寫說明，或寫的是跟另一筆相同
            return None
        text = full_text(one["provider"], one["games"], waiting["text"], waiting["lines"], one["every_game"])
        return None if bug and text == bug["text"] else text

    def new_shots(self, one):
        """還沒放進表單的截圖。"""
        bug = self.log.registered.get(one["key"])
        return [shot for shot in one["shots"] if not bug or shot not in bug["shots"]]

    def item_hash(self, one):
        """這一項內容的雜湊，現在不算未通過的也查得到；不屬於任何項目的是 None。"""
        item_id = one["key"].removeprefix(one["provider"] + ":")
        return next((site.data.index[item_id]["hash"] for site in self.sites if site.data and item_id in site.data.index), None)

    def texts_of(self, one):
        """這個問題寫過、看到過的說明。"""
        written, added = self.log.written.get(one["key"]), self.log.added.get(one["key"], {})
        said = [*([written["text"]] if written and written["way"] == "text" else []), *([added["text"]] if "text" in added else [])]
        return list(dict.fromkeys([*said, *(entry["text"] for entry in one["seen"])]))

    def declined_entry(self, one, quote, at):
        """記進共用紀錄的一筆，以後的測試也不再登記；測試人員直接從表單刪掉、沒有說話的，quote 是 None。"""
        return {"provider": one["provider"], "item_hash": self.item_hash(one), "texts": self.texts_of(one) or [one["label"]], "quote": quote, "at": at}

    def state_of_declined(self, one):
        """測試人員決定過不登記的（狀態, 說明）；沒有就是 None。這次說要登記的、已經登記的，以前的決定不算。"""
        decided = self.log.decided.get(one["key"])
        if decided and not decided["register"]:
            more, quote = [place_of(entry) for entry in one["counted"] if place_of(entry) not in decided["covers"]], f"測試人員決定不登記「{decided['quote']}」"
            return ("ask", f"{quote}，之後 {'、'.join(more)} 也看到") if more else ("declined", quote)
        if decided or one["key"] in self.log.registered:
            return None
        known = [(entry, self.declined_as(one["provider"], entry)) for entry in one["seen"]]
        earlier = [before for _, before in known if before]
        different = [place_of(entry) for entry, before in known if not before and entry in one["counted"]]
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
        """登記以後變了的地方；從表單刪掉的不用看。"""
        bug = self.log.registered.get(one["key"])
        if not bug or self.log.is_removed(one["key"]):
            return []
        gone = [f"{label}現在不算未通過（{one['other_sites'].get(label, '測試人員決定不登記')}）" for label in bug["sites"] if label not in one["sites"]]
        games = [game for game in one["games"] if game not in bug["games"]]
        return gone + ([f"登記以後在 {'、'.join(games)} 也看到；要寫進第 {bug['no']} 號的話，請測試人員補上"] if games else [])

    def shown(self, one):
        """propose 與 ask 列出的欄位。"""
        seen = [{**{key: entry[key] for key in ("site", "target", "text", "shots")}, "why": WHY[entry["why"]] if entry["why"] else None} for entry in one["seen"]]
        others = {label: text for label, text in one["other_sites"].items() if label not in one["sites"]}
        return {**{key: one[key] for key in ("key", "label", "state", "why", "games", "sites")}, "other_sites": others, "seen": seen, "changed": self.changes(one)}
