#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""checks_append.py — 寫入測試結果與測試人員的決定。checks.jsonl 與 plan-changes.jsonl 只能由這支程式寫，寫過的行不改不刪。

用法：
  python3 scripts/checklist/checks_append.py row        --session <資料夾> --file <一筆或好幾筆結果的 JSON 檔>
  python3 scripts/checklist/checks_append.py ruling     --session <資料夾> --item <識別碼> --provider <遊戲商> [--game <遊戲> | --entrance <入口>]
                                                        (--verdict <結果> | --answer <答案>) [--remember]
  python3 scripts/checklist/checks_append.py skip       --session <資料夾> --item <識別碼> [--provider <遊戲商>]
  python3 scripts/checklist/checks_append.py unskip     --session <資料夾> --item <識別碼> [--provider <遊戲商>]
  python3 scripts/checklist/checks_append.py substitute --session <資料夾> --provider <遊戲商> --from <遊戲> --to <替補遊戲>
  python3 scripts/checklist/checks_append.py void-line  --session <資料夾> [--log <紀錄檔>] --line <行號>

ruling、skip、unskip、void-line 要有測試人員的原話，照抄，由標準輸入送。
每次寫入前都核對計畫的確認紀錄（plan_approve.approved）；還沒確認、或確認後改過就不能寫。別的程式正在寫同一個資料夾時，等它寫完。

各動作：
  - row：AI 看畫面的結果，每測完一款遊戲（或一項）就寫，不累積。通不通過、金額對不對都由 AI 判定；程式不計算、不比對，只看該寫的有沒有寫齊。
    檔案是一筆（物件）或好幾筆（清單）；有任何一筆不行，就一筆都不寫，並說出是哪一筆、要補什麼。時間與編號由程式給。
    每一種檢查要寫的都一樣（欄位見 docs/checklist-run.md 第 7 節）：
      通過、未通過：observed 的 looked_at（看了什麼）與 seen（看到什麼；有金額的寫出讀到的數字與算式）。
      事前確認：observed 的 answer。無此功能：observed 的 searched，計畫列的每一個地方都找過。無法測試：reason_code。
      只有未通過一定要附截圖（evidence 至少一張）；其他的結果把看到什麼寫成文字就好，有附的照樣檢查、照樣存。
    observed 另外可以寫 bets（下注的明細）、values（其他讀到的數字）、shots（每一張截圖是什麼）、a 與 b（兩處的文字）；其他的鍵原樣存。
    a、b 兩處的文字不同、結果卻寫通過時照樣寫入，只在標準錯誤印一行提醒。
    附的截圖要是 evidence/ 裡、這次測試產生的；同一張截圖不能當成同一項同一個對象的第二次觀測。
    look.jpg、look-1.jpg 這種檔名是看畫面用的暫存檔，每次都會蓋掉，不能附。
    「開啟遊戲」與動畫的項目，內容已經是別款遊戲證據的截圖不能再用來證明通過；其他項目可以共用（一張後台注單的截圖可以證明很多項）。
    corrects：之前看錯或寫錯的結果列，用新的一筆更正。寫同一項、同一間遊戲商、同一個對象的編號，並在 note 寫原因；
    被更正的那幾筆不再算數，它們的截圖可以再用。
    一筆只能被更正一次：已經被更正過的不能再寫進 corrects，要更正的是更正它的那一筆（擋下時會說是第幾筆）。
    由 case 判定的項目沒有自己的結果列。
  - ruling：測試人員的裁決。沒有任何觀測的不能裁決。不指定遊戲或入口時，裁決的是整項。事前確認裁決的是答案。
    當時依據的結果列、整項包含哪些部分，一起記下來；之後有變化就要重新確認。
    --remember 只用在整項「無此功能」：以後同站同遊戲商不用再問，記在共用資料夾的 decisions.json。之後對這一項有別的裁決，就不再記著。
  - skip：測試人員中途決定這次不測某一項。之後就不能寫它的結果與裁決；unskip 改回要測。
  - substitute：一款遊戲三次都打不開（同一個「開啟遊戲」的項目算數的未通過，打得開以後重新算），換下一款替補；
    最後一次打得開，或測試人員裁決打得開的，不能換。替補要照計畫的順序用。
  - void-line：紀錄檔有一行因為當機寫到一半、讀不出來。測試人員同意後作廢，才不會一直擋著完成。

最後一行輸出 {"ok": true, …}；row 與 ruling 附編號 seq（row 的檔案是清單時是 seqs，照順序）。
退出碼：0 已寫入；2 不能寫（沒有寫入任何東西）。
"""
import os
import re
import sys

import build_snapshot
import checks_validate
import common
import kinds
import plan_approve
from checks_validate import AUDITS, CHANGES, CHECKS, LOGS
from common import Refused, is_said
from shapes import has_shape, is_count, is_evidence_path, is_list_of, is_text, is_text_or_none, is_texts, wrong_keys
from states import as_ruled
from targets import NO_TARGET, ProviderTargets, answered_by_cases, target_name

DECISIONS = "decisions.json"
LAUNCH_FAILURES = 3  # 打不開幾次才能換替補
# 截圖檔固定的開頭，依副檔名
IMAGE_STARTS = {".png": b"\x89PNG\r\n\x1a\n", ".jpg": b"\xff\xd8\xff", ".jpeg": b"\xff\xd8\xff", ".webp": b"RIFF"}
LOOK = re.compile(r"(look|film)(-\d+)*\.\w+", re.IGNORECASE)  # 看畫面用的暫存檔（film 是連拍的）：同一個檔名一直蓋掉，過一下就是別的畫面


def is_place(value):
    """兩處文字的其中一處。"""
    return has_shape(value, {"where": is_text, "text": is_text})


def is_bets(value):
    """下注的明細：一注一個物件，值照畫面上的字寫成文字，沒讀到是 null。有哪些鍵不管。"""
    return isinstance(value, list) and all(isinstance(bet, dict) and all(map(is_text_or_none, bet.values())) for bet in value)


def is_values(value):
    """下注以外讀到的數字：{名稱: 文字}。"""
    return isinstance(value, dict) and all(map(is_text, value.values()))


def is_searched(value):
    """找過的地方，一處一個物件；那一處有附截圖時，evidence 是第幾張。"""
    return is_list_of({"place": is_text})(value) and all(place.get("evidence") is None or is_count(place["evidence"]) for place in value)


# observed 裡程式會看的鍵：{鍵: (檢查函式, 要怎麼寫)}。有寫才看型態，其他的鍵原樣存；哪些一定要寫，由 kinds.judge 看
OBSERVED = {
    "looked_at": (is_text_or_none, "文字：看了什麼"),
    "seen": (is_text_or_none, "文字：看到什麼"),
    "answer": (is_text_or_none, "文字：事前確認的答案"),
    "searched": (is_searched, '清單，每一個是 {"place": "<找過哪裡>"}；那一處有附截圖時加上 "evidence": <第幾張，從 0 起>'),
    "a": (is_place, '{"where": "<在哪裡看到>", "text": "<讀到的文字>"}'),
    "b": (is_place, '{"where": "<在哪裡看到>", "text": "<讀到的文字>"}'),
    "bets": (is_bets, "清單，一注一個物件，值都是文字或 null（金額照畫面上的字寫、加引號，沒讀到寫 null）"),
    "values": (is_values, "物件，值都是文字（數字照畫面上的字寫、加引號）"),
    "shots": (is_texts, "文字的清單：每一張截圖是什麼，順序與個數跟 evidence 相同"),
}
ROW_SHAPE = {
    "item_id": is_text,
    "provider": is_text,
    "platform": is_text,
    "target": lambda value: has_shape(value, {"game": is_text_or_none, "entrance": is_text_or_none}),
    "kind": is_text,
    "verdict": is_text,
    "observed": lambda value: isinstance(value, dict),
    "evidence": is_texts,
    "reason_code": is_text_or_none,
    "note": is_text,
}


def require(condition, message):
    if not condition:
        raise Refused(message)


def how_to_complete(code, row, entry, allowed):
    """一筆結果列該寫的沒有寫齊時（kinds.PROBLEM_LABELS 的代碼），要補什麼。"""
    places = "、".join(common.fill_name(place, row["provider"]) for place in entry["search_places"])
    reasons = "、".join(f"{reason}（{text}）" for reason, text in kinds.CANNOT_TEST_REASONS.items())
    return {
        "evidence_missing": "evidence 至少要有一張看得到問題的截圖，寫成 evidence/<檔名>",
        "search_incomplete": f'無此功能要在 observed.searched 寫出計畫列的每一個地方（{places}），每一個是 {{"place": "<哪裡>"}}',
        "reason_missing": f"無法測試要在 reason_code 寫原因，只能是 {reasons}",
        "observed_missing": "通過、未通過都要在 observed 寫 looked_at（看了什麼）與 seen（看到什麼；有金額的寫出讀到的數字與算式），都要有字",
        "answer_not_allowed": f"observed.answer 只能是 {'、'.join(allowed or ())}",
        "verdict_not_allowed": "事前確認的 verdict 是 answered；其他項目是 pass、fail、no_feature、cannot_test",
    }.get(code, "照 docs/checklist-run.md 第 7 節補齊")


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
        self.plan = plan = common.read_session(folder, "plan.json")
        self.entries = {entry["id"]: entry for entry in plan["entries"]}
        self.providers = {provider["name"]: provider for provider in plan["providers"]}
        self.snapshot = common.read_session(folder, "lists", "test-list.json")
        self.index = build_snapshot.index_items(self.snapshot)
        self.questions = checks_validate.precheck_questions(self.snapshot)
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

    def corrected_by(self):
        """已經被更正的結果列：{編號: 更正它的那一筆}。

        已經寫入的照 checks_validate.corrections() 算，跟重算時是同一個算法；這個檔案裡前面幾筆要更正的也算（它們還沒有編號）。
        """
        written = [row for row in self.rows if "seq" in row]
        by_seq = {row["seq"]: row for row in written}
        found = {seq: by_seq[by] for by, seqs in checks_validate.corrections(written).items() for seq in seqs}
        for row in self.rows:
            if "seq" not in row:
                for seq in row["corrects"]:
                    found.setdefault(seq, row)
        return found

    def append(self, kind, entry, content):
        """在 checks.jsonl 加一筆結果或裁決，附上編號、時間、這一項現在的名稱、內容與判斷方式。"""
        seq = self.next_seq
        basis = {"label": self.index[entry["id"]]["label"], "scope": entry["scope"], "basis_sha256": self.targets(content["provider"]).basis(entry["id"])}
        common.append_jsonl(self.path(CHECKS), {"type": kind, "seq": seq, "ts": common.now_ts(), **basis, **content})
        self.next_seq += 1
        return {"seq": seq}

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


def about_file(session, name):
    path = session.path(name)
    changed_at = os.path.getmtime(path)
    return {"path": name, "mtime": common.ts_of(changed_at), "mtime_epoch": changed_at, "sha256": common.sha256_file(path)}


def which(row):
    """說出是哪一筆結果列：已經寫入的用編號，同一個檔案裡還沒寫入的用它在檔案裡的順序。"""
    return f"第 {row['seq']} 筆" if "seq" in row else f"這個檔案的第 {row['number']} 筆"


def check_observed(row):
    """observed 裡程式會看的鍵，有寫的型態要對；其他的鍵不管。"""
    observed, files = row["observed"], len(row["evidence"])
    wrong = [f"observed 的 {key} 要是{text}" for key, (fits, text) in OBSERVED.items() if key in observed and not fits(observed[key])]
    if wrong:
        raise Refused(*wrong)
    numbers = [place["evidence"] for place in observed.get("searched", []) if place.get("evidence") is not None]
    require(all(0 <= number < files for number in numbers), "searched 的 evidence 要是證據檔的順序，從 0 起")
    require(len(observed.get("shots", row["evidence"])) == files, f"observed 的 shots 要跟 evidence 一樣多（{files} 個）：每一張截圖寫一個")


def corrected_already(seq, corrected):
    """第 seq 筆已經被更正過、不能再更正一次時的說明：是哪一筆更正了它、現在要更正的是哪一筆。corrected 是 Session.corrected_by()。

    更正它的那一筆後來又被更正時，要更正的是最後那一筆；那一筆在同一個檔案裡、還沒寫入的話，沒有編號可以寫。
    """
    first = last = corrected[seq]
    while last.get("seq") in corrected:
        last = corrected[last["seq"]]
    later = "" if last is first else f"，{which(first)}後來又被{which(last)}更正"
    how = f"要更正的話，更正{which(last)}：corrects 寫 [{last['seq']}]" if "seq" in last else f"{which(last)}還沒寫入、不能被更正：這個檔案裡，更正它的只留一筆"
    return f"corrects 寫的第 {seq} 筆已經被{which(first)}更正過{later}；一筆結果列只能被更正一次。{how}"


def rows_to_correct(session, row, corrects):
    """這一筆要更正的結果列（corrects），回傳不重複的編號；沒有寫就是 []。

    只能更正已經寫入、同一項、同一間遊戲商、同一個對象的結果列，而且要在 note 寫原因：更正以後那幾筆就不再算數。
    已經被更正過的不能再更正一次，要更正的是更正它的那一筆。不然複查不同意過的那一筆可以一再被引用，
    引用它的每一筆都會被當成複查以後重看截圖寫的，不用複查（states.review_of）。
    """
    require(isinstance(corrects, list) and all(map(is_count, corrects)), "corrects 要是結果列編號的清單，例如 [12]；沒有要更正的就不要寫")
    written, corrected = {earlier["seq"]: earlier for earlier in session.rows if "seq" in earlier}, session.corrected_by()
    for seq in corrects:
        earlier = written.get(seq)
        require(earlier, f"corrects 寫的第 {seq} 筆不是已經寫入的結果列；只能更正 checks.jsonl 裡 type 是 row 的，裁決與同一個檔案裡還沒寫入的不行")
        name = target_name(earlier["target"]["game"], earlier["target"]["entrance"])
        require(about_same(earlier, row), f"corrects 寫的第 {seq} 筆是 {earlier['item_id']}（{earlier['provider']}，{name}），跟這一筆不是同一項、同一間遊戲商、同一個對象，不能更正")
        if seq in corrected:
            raise Refused(corrected_already(seq, corrected))
    require(not corrects or is_said(row["note"]), "有寫 corrects，就要在 note 寫更正的原因：原本那一筆哪裡看錯或寫錯")
    return list(dict.fromkeys(corrects))


def about_evidence(session, row):
    """每個證據檔的位置、時間、雜湊。不在這次資料夾、不是這次產生的截圖、或已經用過的都擋下。

    已經被更正的結果列不再算數，它們用過的截圖不算用過；這一筆要更正的那幾筆也是。更正過的結果再更正一次時，原本那幾張截圖照樣可以用。
    """
    created = common.epoch_of(common.read_session(session.folder, "session.json")["created_at"])
    gone = {*session.corrected_by(), *row["corrects"]}
    used = [(file, earlier) for earlier in session.rows if about_same(earlier, row) and earlier.get("seq") not in gone for file in earlier["evidence"]]
    used_names = {os.path.normcase(file["path"]): earlier for file, earlier in reversed(used)}
    used_shots = {(file["sha256"], file["mtime_epoch"]): earlier for file, earlier in reversed(used)}  # 換檔名、換寫法的同一張截圖
    found = []
    for name in row["evidence"]:
        require(is_evidence_path(name), f"證據檔要在這次資料夾的 evidence/ 裡，寫成 evidence/<檔名>：{name}")
        require(not LOOK.fullmatch(os.path.basename(name)), f"{name} 是看畫面用的暫存檔，會被蓋掉，不能當證據；要留的圖另外取檔名")
        path = session.path(name)
        require(os.path.isfile(path), f"沒有這個證據檔：{name}")
        require(is_image(path), f"證據檔要是截圖（png、jpg、webp）：{name}")
        file = about_file(session, name)
        require(file["mtime_epoch"] >= created, f"證據檔比這次測試的建立時間還早：{name}")
        first = used_names.get(os.path.normcase(name)) or used_shots.get((file["sha256"], file["mtime_epoch"]))
        require(not first, f"這張截圖已經用在同一項的另一次觀測（{first and which(first)}），要重新操作、重新截圖，存成新的檔名；"
                           f"那一筆是看錯或寫錯、要用這一筆更正的話，在 corrects 寫它的編號、在 note 寫原因：{name}")
        found.append(file)
    return found


def refuse_shared(session, row, entry):
    """「開啟遊戲」與動畫的項目，內容已經當成別款遊戲證據的截圖不能再用：同一組截圖不能證明好幾款遊戲都打得開、都在動。

    其他項目不限制：一張後台注單或報表的截圖裡就有好幾款遊戲。未通過與無法測試也不限制（好幾款都打不開時，錯誤畫面本來就一模一樣）。
    無此功能的截圖裡，大廳那一張每款都相同，所以至少有一張是這款遊戲自己的就好。被更正的結果列不算別款遊戲的證據。沒有附截圖的不用看。
    """
    game = row["target"]["game"]
    if game is None or not (entry["is_launch"] or entry["motion"]) or row["verdict"] not in ("pass", "no_feature"):
        return
    corrected = session.corrected_by()
    others = {file["sha256"]: earlier for earlier in session.rows if earlier["target"]["game"] is not None and earlier.get("seq") not in corrected
              and (earlier["provider"], earlier["target"]["game"]) != (row["provider"], game) for file in earlier["evidence"]}
    shared = [file for file in row["evidence"] if file["sha256"] in others]
    if not shared or (row["verdict"] == "no_feature" and len(shared) < len(row["evidence"])):
        return
    first = others[shared[0]["sha256"]]
    raise Refused(f"{'、'.join(file['path'] for file in shared)} 的內容已經當成別款遊戲的證據（{which(first)}：{first['item_id']}，{first['provider']}，{first['target']['game']}）。"
                  "這一項的截圖要是這款遊戲自己的：從 evidence 拿掉，或另外拍")


def refuse_incomplete(session, row, entry):
    """該寫的沒有寫齊就不寫入，並說出要補什麼。用的是 checks_validate.py 重算時的同一個 kinds.judge()：寫得進去的，重算時就算數。"""
    question = session.questions.get(row["item_id"])
    allowed = kinds.allowed_answers(question) if question else None
    problems = kinds.judge(row, {**entry, "allowed": allowed})["problems"]
    if problems:
        raise Refused(*[f"{kinds.PROBLEM_LABELS[code]}：{how_to_complete(code, row, entry, allowed)}" for code in problems])


def checked_row(session, row):
    """核對 AI 寫的一筆結果，回傳（計畫的那一項, 要寫的內容）；不行就丟 Refused。"""
    row = {"evidence": [], **row} if isinstance(row, dict) else row  # 沒有附截圖的可以不寫 evidence
    wrong = wrong_keys(row, ROW_SHAPE)
    require(not wrong, f"缺少欄位，或欄位的型態不對：{'、'.join(wrong)}（欄位見 docs/checklist-run.md 第 7 節）")
    corrects = row.get("corrects", [])
    row = {**{key: row[key] for key in ROW_SHAPE}, "target": {key: row["target"][key] for key in NO_TARGET}}  # 其他的鍵不管
    entry = session.tested_entry(row["item_id"])
    if answered_by_cases(session.index[entry["id"]], entry):
        raise Refused(f"{row['item_id']} 由 case 判定，請把結果記在 {'、'.join(entry['derive_from'])}")
    provider = session.provider_for(row["item_id"], row["provider"])
    session.refuse_skipped(row["item_id"], row["provider"])
    require(row["platform"] == session.plan["platform"], f"platform 要跟計畫相同，計畫是 {session.plan['platform']}")
    require(row["kind"] == entry["kind"], f"檢查種類跟計畫不同，計畫是 {entry['kind']}")
    allowed = ("answered",) if entry["kind"] == "precheck" else kinds.VERDICTS
    require(row["verdict"] in allowed, f"verdict 只能是 {'、'.join(allowed)}")
    check_target(entry, provider, row["target"])
    check_observed(row)
    row["corrects"] = rows_to_correct(session, row, corrects)
    row["evidence"] = about_evidence(session, row)
    refuse_shared(session, row, entry)
    refuse_incomplete(session, row, entry)
    return entry, {**row, "method": entry["method"]["source"]}


def do_row(session, a):
    """一筆或好幾筆；全部檢查過才一起寫，有任何一筆不行就一筆都不寫。"""
    found = common.read_json(a.file)
    rows, ready, problems = found if isinstance(found, list) else [found], [], []
    require(rows, f"{a.file} 是空的清單，沒有東西可以寫")
    for number, row in enumerate(rows, 1):
        try:
            ready.append(checked_row(session, row))
            session.rows.append({**ready[-1][1], "number": number})  # 同一個檔案裡後面的幾筆，也要跟這一筆比
        except Refused as e:
            problems += [f"第 {number} 筆：{text}" if isinstance(found, list) else text for text in e.args]
    if problems:
        raise Refused(*problems)
    seqs = [session.append("row", *one)["seq"] for one in ready]
    for seq, (_, row) in zip(seqs, ready):
        if row["verdict"] == "pass" and kinds.texts_differ(row["observed"]):  # 只提醒，結果照 AI 寫的
            print(f"提醒：第 {seq} 筆的 observed 寫的 a、b 兩處文字不同，結果照寫的算通過，報告會列出來；是寫錯的話，用 corrects 再寫一筆更正", file=sys.stderr)
    return {"seqs": seqs} if isinstance(found, list) else {"seq": seqs[0]}


# ---- 裁決 ----


def ruled_value(session, a):
    """裁決的（結果, 答案）。事前確認用 --answer，其他用 --verdict。"""
    item = session.index[a.item]
    if item["section"] != "precheck":
        require(a.answer is None and a.verdict in kinds.VERDICTS, f"--verdict 只能是 {'、'.join(kinds.VERDICTS)}；--answer 只用在事前確認")
        return a.verdict, None
    answers = kinds.allowed_answers(session.questions[a.item])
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
    observed = any("entry_changed" not in row["problems"] for row in rows)
    require(observed, f"{a.item} 還沒有任何觀測（清單或計畫改過以前的不算），不能裁決；這次不測的話用 skip")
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

    p = action("row", do_row, "寫入觀測的結果", words=False)
    p.add_argument("--file", required=True, help="結果的 JSON 檔：一筆，或好幾筆的清單")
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
