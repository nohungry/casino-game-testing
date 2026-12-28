#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""targets.py — 每間遊戲商的每一項要測哪些對象（遊戲、入口），以及測試中途的改變：換替補、指定不測。只有規則，不讀檔。

寫入（checks_append.py）、驗證（checks_validate.py）、狀態（status.py）、報告（summary.py）都用這裡的規則，才不會各算各的。
"""
import build_snapshot
import common
from plan_validate import names_with_role

NO_TARGET = {"game": None, "entrance": None}  # 整間遊戲商測一次的對象；裁決整項時也是
WHOLE_PROVIDER = "-"  # 上面那種對象的名稱
JUDGED_BY = ("kind", "scope", "expect", "fail_when", "motion")  # 計畫裡決定怎麼判斷的欄位；做法另外取 method 的文字


def answered_by_cases(item, entry):
    """只由 case 判定的全檢表項目：沒有自己的結果。"""
    return item["section"] == "item" and not entry["own_test"]


def basis_of(item, entry):
    """這一項測什麼、怎麼判斷，算成一個雜湊。寫進每一筆結果與裁決；之後清單或計畫改過就會不同，那一筆不再算數。

    改成只由 case 判定也算改過：它自己的結果列就會列在不算數的紀錄裡，不會沒有人看到。
    """
    basis = {key: entry[key] for key in JUDGED_BY}
    how = {"method": entry["method"]["text"], "by_cases": answered_by_cases(item, entry)}
    return common.sha256_text(common.canon_sorted({**basis, **how, "item": item["hash"]}))


def target_name(game, entrance):
    return game or entrance or WHOLE_PROVIDER


class ProviderTargets:
    """一間遊戲商現在要測的對象。

    data 要有 entries（識別碼對應計畫的那一項）、snapshot（清單）、index（識別碼對應清單的那一項）、changes（plan-changes.jsonl 的紀錄）。
    """

    def __init__(self, data, provider):
        self.provider, self.name, self.entries, self.index = provider, provider["name"], data.entries, data.index
        self.items = [item_id for item_id in data.index if build_snapshot.applies(data.snapshot, item_id, provider)]
        self.main_entrance = next((entrance["id"] for entrance in provider["entrances"] if entrance["main"]), None)
        # 對這間遊戲商說過不測、又要測的項目；別種類型的項目不算，清單裡已經沒有的留著（報告要列出來）
        self.skips = [change for change in data.changes if change["type"] in ("skip", "unskip") and change["provider"] in (None, self.name)
                      and (change["item_id"] in self.items or change["item_id"] not in data.index)]
        self.substitutes, self.outdated_substitutes = [], []  # 計畫改過以後對不上的，另外列
        for change in data.changes:
            if change["type"] == "substitute" and change["provider"] == self.name:
                fits = change["from"] in self.games() and change["to"] in self.unused_backups()
                (self.substitutes if fits else self.outdated_substitutes).append({"from": change["from"], "to": change["to"]})

    def games(self, keep_replaced=False):
        """要測的遊戲：主要遊戲，打不開的換成替補；keep_replaced 時原本那一款也留著。"""
        games = names_with_role(self.provider, "main")
        for change in self.substitutes:
            position = games.index(change["from"])
            games[position:position if keep_replaced else position + 1] = [change["to"]]
        return games

    def unused_backups(self):
        """還沒用到的替補，照計畫的順序。"""
        used = [change["to"] for change in self.substitutes]
        return [game for game in names_with_role(self.provider, "backup") if game not in used]

    def of(self, entry):
        """這一項要測的對象，每一個是（遊戲, 入口）。"""
        if entry["scope"] == "game":
            return [(game, None) for game in self.games(keep_replaced=entry["is_launch"])]
        return [(None, self.main_entrance)] if entry["scope"] == "entrance" else [(None, None)]

    def skip_of(self, item_id):
        """測試中決定這一項不測的那一筆；沒有、後來又說要測、或清單改過（同一個識別碼已經是別的測試）就是 None。"""
        now = self.index.get(item_id, {}).get("hash")
        said = [change for change in self.skips if change["item_id"] == item_id and change["item_hash"] == now]
        return said[-1] if said and said[-1]["type"] == "skip" else None

    def covers(self, item_id):
        """裁決整項時決定的是哪些部分：它自己（要自己測的）與判定它的 case，各自怎麼判斷、測哪些對象。"""
        entry, is_item = self.entries[item_id], self.index[item_id]["section"] == "item"
        parts = [] if answered_by_cases(self.index[item_id], entry) else [item_id]
        parts += [case for case in entry["derive_from"] if case in self.items and case in self.entries] if is_item else []
        return {part: {"basis_sha256": basis_of(self.index[part], self.entries[part]),
                       "targets": sorted(target_name(*target) for target in self.of(self.entries[part]))} for part in parts}

    def needs(self, item_id, game, entrance):
        """這一項在這個對象上，現在是不是還要有結果。"""
        entry = self.entries.get(item_id)
        if item_id not in self.items or not entry or not entry["will_test"] or self.skip_of(item_id):
            return False
        return not answered_by_cases(self.index[item_id], entry) and (game, entrance) in self.of(entry)
