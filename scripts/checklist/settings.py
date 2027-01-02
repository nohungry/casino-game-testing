#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""settings.py — 記下改了哪些後台設定，提醒還沒改回的。settings-journal.jsonl 只能由這支程式寫，寫過的行不改不刪。

用法：
  python3 scripts/checklist/settings.py open   --session <資料夾> --front-host <主機名> --admin-host <主機名> --file <JSON 檔>
  python3 scripts/checklist/settings.py close  --session <資料夾> --id <T1> --note <改回以後畫面上的值> [--shot evidence/<檔名> …] [--left]
  python3 scripts/checklist/settings.py status --session <資料夾>
  python3 scripts/checklist/settings.py remind [--root reports]

這支程式只記錄，不讀後台的頁面、不比對內容：有沒有改對、有沒有改回，由 AI 看畫面，把看到的值寫下來。不用附截圖；改不回去這類需要留圖的才附。

open：改一筆設定以前先執行，記下來了才改。檔案的內容（shots、note、restore 可以不寫）：
  {"setting": "S1", "page": "<哪一頁>", "target": "<哪個對象>", "cells": [{"name": "<欄名>", "from": "<原本的值>", "to": "<改成什麼>"}, …],
   "shots": ["evidence/<檔名>", …], "note": "", "restore": true}
  - setting 是計畫 settings 的編號；計畫沒有列的設定不改。
  - 改會員的（計畫那一筆的 level 是 member），target 照抄計畫那一筆的 target（會員帳號），不加別的字。
  - cells 至少一格，照畫面上的文字寫。新增一筆、額度增減、刪除注單也用同一種寫法，例如 {"name": "餘額", "from": "1,000.00", "to": "1,500.00"}。
  - shots 是改以前那一頁的截圖；不用附，cells 的 from 已經寫了原本的值。
  - restore 寫 false 是不用改回的（例如補測試額度）：記下來，但不算還沒改回。
  只在這幾種情況擋下（代碼見 LABELS，計畫的見 plan_approve.LABELS）：檔案的格式不對、截圖不是這次 evidence/ 裡的圖檔、主機名跟設定檔不同、
  計畫沒有確認或確認以後改過範圍、setting 不是計畫的編號、要改的是上層代理的設定（計畫寫改在代理，或對象是計畫裡的上層代理；由測試人員設定）、
  改會員的 target 跟計畫那一筆不同、紀錄寫不進去。
  只提醒、照樣記下的：同一筆設定還有沒改回的、別的資料夾同一個後台有沒改回的、共用日誌少了這個資料夾的紀錄。
close：改回以後執行，--note 寫改回以後在畫面上看到的值（有給 --shot 就可以不寫）。計畫改過也可以執行。記下以後沒有改成的也要 close，--note 寫原因。
  - --left：測試人員決定不改回。原話照抄，由標準輸入送；--note 寫那一頁現在的值。
  - 資料夾已經刪掉的：沒有地方放截圖，只能請測試人員決定，用 --left、不給 --shot。
  擋下的情況：沒有這個編號、已經結案、--note 與 --shot 都沒有給、截圖不是這次 evidence/ 裡的圖檔、紀錄寫不進去。
status：這個資料夾記了幾筆、哪些還沒改回、別的資料夾同一個後台有沒有還沒改回的、紀錄檔有沒有讀不懂的行。
remind：給開始對話的 hook 用。列出每個資料夾還沒改回的設定（共用日誌記的，加上 --root 底下各資料夾記的）；都改回了就什麼都不輸出。

紀錄先寫共用資料夾的 settings-journal.jsonl，讀回來確認，再寫這個資料夾的那一份；清掉 reports/ 以後也還提醒得到。
每一行是 {session, site, admin_host, seq, ts, type, id, shots: [{path, mtime, sha256}], note, …}：
  open  另外有 setting、timing（計畫寫的 prepare 或 test）、page、target、cells、restore
  close 另外有 left（測試人員的原話；改回的是 null）

給別的程式用：
  read(session)        每一筆 {id, setting, page, target, cells, shots, note, restore, opened_at, closed_at, closing_shots, closing_note, left}，照記下的順序。
                       shots、closing_shots 是 ["evidence/<檔名>", …]；還沒 close 的 closed_at、closing_note 是 None，closing_shots 是 []。
                       left 是用 --left 結案時測試人員的原話，其他都是 None。
  still_open(session)  其中 restore 是 true、還沒 close 的。

最後一行輸出（remind 只印文字）：
  open    {"ok": true, "id": "T1", "open": [還沒改回的編號], "reminders": [提醒的文字]}
  close   {"ok": true, "id": "T1", "open": [還沒改回的編號]}
  status  {"ok": true, "records": 幾筆, "open": [{id, setting, page, target, cells, opened_at}], "others": [{session, id, setting, page, target, cells, opened_at}],
           "bad_lines": [{"log": "共用日誌"｜"資料夾裡的", "line": 行號}]}
  不能做  {"ok": false, "problems": [代碼或說明]}
退出碼：0 成功；2 不能做，或輸入不對（沒有寫入任何東西）。
"""
import json
import os
import re
import sys

import common
from common import Refused, is_said
from shapes import has_shape, is_count, is_evidence_path, is_flag, is_list_of, is_text, is_text_or_none, is_texts, wrong_keys

JOURNAL = "settings-journal.jsonl"
REPORTS = os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "..", "reports")
SHARED, OWN = "共用日誌", "資料夾裡的"  # bad_lines 的 log
PUBLIC = ("id", "setting", "page", "target", "cells", "shots", "note", "restore", "opened_at", "closed_at", "closing_shots", "closing_note", "left")  # read() 給的鍵
BRIEF = ("id", "setting", "page", "target", "cells", "opened_at")  # status 給的鍵

LABELS = {
    # open
    "bad_shape": "檔案的欄位沒有寫齊、型態不對，或不認得；該寫什麼見 settings.py 的檔頭",
    "host_changed": "瀏覽器的前台或後台主機名跟設定檔不同",
    "setting_unknown": "計畫的 settings 沒有這個編號；計畫沒有列的設定不改",
    "target_differs": "改會員的設定，target 要照抄計畫那一筆的 target（會員帳號），不加別的字；要改別的會員，先在計畫另加一筆",
    "agent_setting": "上層代理的設定由測試人員事先設定好，AI 只查看、不改；缺什麼告訴測試人員是哪一個代理",
    # open、close
    "shot_bad": "截圖要是這次 evidence/ 裡的圖檔（png、jpg、webp），寫成 evidence/<檔名>",
    "journal_not_writable": "共用日誌寫不進去，沒有記下來；記不下來就不要改設定",
    # close
    "id_unknown": "沒有這個編號",
    "already_closed": "這一筆已經結案",
    "nothing_seen": "沒有寫改回以後看到什麼：--note 寫畫面上現在的值",
    "folder_gone": "這個資料夾已經不在，沒有地方放截圖：請測試人員決定怎麼結案，加 --left、不給 --shot，原話由標準輸入送",
}

# open 的檔案；CELL 與 REQUEST 列的鍵以外都不認得
CELL = {"name": is_said, "from": is_text, "to": is_text}
REQUEST = {
    "setting": is_text,
    "page": is_said,
    "target": is_said,
    "cells": lambda value: bool(value) and is_list_of()(value) and all(has_shape(cell, CELL) and set(cell) == set(CELL) for cell in value),
    "shots": is_texts,
    "note": is_text,
    "restore": is_flag,
}
# 紀錄檔的一行
is_filled = lambda value: isinstance(value, str) and value != "" and "\0" not in value
is_id = lambda value: isinstance(value, str) and re.fullmatch(r"T[1-9][0-9]*", value) is not None
BASE = {"session": is_filled, "site": is_text, "admin_host": is_text, "seq": is_count, "ts": is_filled, "id": is_id,
        "shots": is_list_of({"path": is_text, "mtime": is_text, "sha256": is_text}), "note": is_text}
LINES = {
    "open": {**BASE, "setting": is_text, "timing": is_text_or_none, "page": is_text, "target": is_text, "cells": is_list_of(dict.fromkeys(CELL, is_text)), "restore": is_flag},
    "close": {**BASE, "left": is_text_or_none},
}


class Rejected(Refused):
    """不能寫。texts 是 {代碼: 給使用者看的說明}。"""

    def __init__(self, texts):
        super().__init__(*texts.values())
        self.texts = texts


def stop(problems):
    """problems 是 {代碼: [在哪裡不對]}；有任何一個就丟出來，一次全部列出。"""
    if problems:
        raise Rejected({code: LABELS[code] + (f"（{'、'.join(map(str, details))}）" if details else "") for code, details in problems.items()})


# ---- 紀錄檔 ----


def shared_path():
    return os.path.join(common.home_dir(), JOURNAL)


def key_of(folder):
    return os.path.normcase(common.absolute(folder))


def is_line(line):
    kind = line.get("type")
    return isinstance(kind, str) and kind in LINES and has_shape(line, LINES[kind])


def lines_of(path):
    """一個紀錄檔：（這支程式寫的行 [(行號, 內容)], 讀不懂的行號）。寫到一半的、不是這支程式寫的樣子，都算讀不懂。檔案不存在是 ([], [])。"""
    good, bad = [], []
    for number, _, line in common.jsonl_lines(path):
        if line is not None and is_line(line):
            good.append((number, line))
        else:
            bad.append(number)
    return good, bad


def records_of(lines):
    """照紀錄算出每一筆現在的樣子，照記下的順序：（各筆, 接不上的行）。接不上的是編號重複的 open、沒有 open 或已經結案的 close。

    一筆的鍵是 PUBLIC，加上 session（記下時資料夾的位置）與 timing。
    """
    found, loose = {}, []
    for line in lines:
        record, shots = found.get(line["id"]), [shot["path"] for shot in line["shots"]]
        if line["type"] == "open" and record is None:
            found[line["id"]] = {**{key: line[key] for key in ("id", "session", "setting", "timing", "page", "target", "cells", "note", "restore")}, "shots": shots,
                                 "opened_at": line["ts"], "closed_at": None, "closing_shots": [], "closing_note": None, "left": None}
        elif line["type"] == "close" and record is not None and record["closed_at"] is None:
            record.update(closed_at=line["ts"], closing_shots=shots, closing_note=line["note"], left=line["left"])
        else:
            loose.append(line)
    return list(found.values()), loose


def is_open(record):
    """要改回而還沒結案。"""
    return record["restore"] and record["closed_at"] is None


class Journal:
    """一個測試階段的設定紀錄：資料夾裡那一份的每一行，加上共用日誌裡這個資料夾的行。建立時讀一次；寫入以後要看新的樣子，就重新建一個。

    資料夾搬過或複製過的，它那一份記的是原本的位置：共用日誌裡那個位置的行也算它的，結案的行也照原本的位置寫，兩邊看到的才會一樣。
    lines 是合起來的行，records 是各筆（鍵見 records_of），lost 是共用日誌沒有的行，bad 是讀不懂或接不上的 [{"log", "line"}]。
    """

    def __init__(self, session, shared=None):
        self.session = common.absolute(session)
        self.gone = not os.path.isdir(self.session)  # 資料夾已經刪掉，只剩共用日誌
        (shared, shared_bad), (own, own_bad) = lines_of(shared_path()) if shared is None else shared, lines_of(os.path.join(self.session, JOURNAL))
        self.keys = {key_of(self.session), *(key_of(line["session"]) for _, line in own)}
        mine = [(number, line) for number, line in shared if key_of(line["session"]) in self.keys]
        known = {(key_of(line["session"]), line["seq"]) for _, line in mine}
        lost = [(number, line) for number, line in own if (key_of(line["session"]), line["seq"]) not in known]
        self.lost = [line for _, line in lost]
        self.lines = sorted([*(line for _, line in mine), *self.lost], key=lambda line: line["seq"])
        self.records, loose = records_of(self.lines)
        at = {id(line): {"log": log, "line": number} for log, some in ((SHARED, mine), (OWN, lost)) for number, line in some}
        self.bad = [*({"log": SHARED, "line": number} for number in shared_bad), *({"log": OWN, "line": number} for number in own_bad), *(at[id(line)] for line in loose)]

    def open(self):
        """要改回而還沒結案的。"""
        return list(filter(is_open, self.records))

    def about(self):
        """站點名稱與後台主機名；資料夾刪掉了就用最後一行記的。"""
        if self.gone:
            return {key: self.lines[-1][key] for key in ("site", "admin_host")}
        site = common.read_session(self.session, "config.json")["site"]
        return {"site": site["label"], "admin_host": site["admin_host"]}

    def write(self, kind, session=None, **content):
        """加一行：先寫共用日誌、讀回來確認，再寫這個資料夾的。共用日誌少了的行先補回去。要先鎖住資料夾。回傳寫入以後的樣子。

        session 是這一行記的資料夾位置；沒有給就是現在的位置。
        """
        seq = 1 + max((line["seq"] for line in self.lines), default=0)
        line = json.loads(common.canon({"session": session or self.session, **self.about(), "seq": seq, "ts": common.now_ts(), "type": kind, **content}))
        if not is_line(line):  # 程式自己的錯：寧可不寫，也不留下一行之後讀不懂的
            raise ValueError(f"要寫的這一行不是 {kind} 的格式")
        try:
            with common.locked_home():
                for each in [*self.lost, line]:
                    common.append_jsonl(shared_path(), each)
                if common.read_jsonl(shared_path())[0][-1:] != [line]:
                    raise OSError(0, "寫進去的讀不回來", shared_path())
        except OSError as e:
            stop({"journal_not_writable": [f"{common.absolute(shared_path())}：{e.strerror}"]})
        if not self.gone:
            try:
                common.append_jsonl(os.path.join(self.session, JOURNAL), line)
            except OSError as e:  # 共用日誌已經記下，這一筆算數；不能回報成沒有寫入
                print(f"注意：這一筆已經記在共用日誌，但資料夾裡的那一份寫不進去（{e.strerror}）；不用重做", file=sys.stderr)
        return Journal(self.session)


def journals(*roots):
    """{測試階段資料夾: Journal}：共用日誌有的，加上 roots 底下有紀錄的資料夾；共用日誌不見了也找得到。"""
    shared, folders = lines_of(shared_path()), {}
    for _, line in shared[0]:
        folders[key_of(line["session"])] = line["session"]
    for path in [os.path.join(root, name) for root in roots if os.path.isdir(root) for name in sorted(os.listdir(root))]:
        if os.path.isfile(os.path.join(path, JOURNAL)):
            folders.setdefault(key_of(path), common.absolute(path))
    return {folder: Journal(folder, shared) for folder in folders.values()}


def open_elsewhere(now):
    """別的資料夾裡，同一個後台還沒改回的：[(資料夾, 那一筆)]。"""
    host = now.about()["admin_host"]
    others = {folder: other for folder, other in journals(REPORTS, os.path.dirname(now.session)).items() if key_of(folder) not in now.keys}
    return [(folder, record) for folder, other in others.items() if other.lines and other.lines[-1]["admin_host"] == host for record in other.open()]


def what(record):
    """一筆改的是什麼，給人看的。"""
    cells = "、".join(f"{common.norm(cell['name'])}「{common.norm(cell['from'])}」→「{common.norm(cell['to'])}」" for cell in record["cells"])
    return f"{record['id']} {record['setting']} {common.norm(record['page'])}（{common.norm(record['target'])}）：{cells}"


def told(record):
    """一筆給人看的一行：改的是什麼、什麼時候記下、改回了沒有。"""
    if record["closed_at"] is None:
        state = ("還沒改回" + "（準備用的，全部測完才改回）" * (record["timing"] == "prepare")) if record["restore"] else "不用改回"
    else:
        state = f"{record['closed_at']} " + ("改回" if record["left"] is None else f"由測試人員決定結案「{common.norm(record['left'])}」")
    return f"{what(record)}，{record['opened_at']} 記下，{state}"


# ---- 給別的程式用 ----


def read(session):
    """這個測試階段記下的每一筆設定（鍵是 PUBLIC），照記下的順序；沒有是 []。"""
    return [{key: record[key] for key in PUBLIC} for record in Journal(session).records]


def still_open(session):
    """read() 裡 restore 是 true、還沒 close 的。"""
    return list(filter(is_open, read(session)))


# ---- 記下、結案 ----


def request_of(path):
    """open 的檔案，shots、note、restore 沒寫的補上；格式不對就擋下。"""
    try:
        given = common.read_json(path)
    except (OSError, ValueError) as e:
        raise Refused(f"--file：讀不到 {path}，或不是 JSON（{type(e).__name__}）") from None
    request = {"shots": [], "note": "", "restore": True, **given} if isinstance(given, dict) else {}
    wrong = [*wrong_keys(request, REQUEST), *(key for key in request if key not in REQUEST)]
    stop({"bad_shape": wrong} if wrong else {})
    return request


def not_approved(session):
    """計畫沒有確認、或確認以後改過範圍：{代碼: 說明}；可以改設定是 {}。"""
    import plan_approve  # 不放在檔頭：status、remind、close 用不到，別的程式有問題時它們也要能用

    return {code: plan_approve.LABELS.get(code, code) for code in plan_approve.approved(session)}


def shots_of(session, names, problems):
    """每一張截圖的位置、時間、雜湊。不在這次的 evidence/、沒有這個檔、不是圖檔、比這次測試還早的，記在 problems。"""
    from checks_append import is_image  # 不放在檔頭，理由同上；跟結果列的證據用同一個檢查

    created = common.epoch_of(common.read_session(session, "session.json")["created_at"])
    found, wrong = [], []
    for name in names:
        path = os.path.join(session, name)
        if not is_evidence_path(name):
            wrong.append(f"{name} 不在 evidence/ 裡")
        elif not os.path.isfile(path):
            wrong.append(f"沒有 {name} 這個檔")
        elif not is_image(path):
            wrong.append(f"{name} 不是圖檔")
        elif os.path.getmtime(path) < created:
            wrong.append(f"{name} 比這次測試的建立時間還早")
        else:
            found.append({"path": name, "mtime": common.ts_of(os.path.getmtime(path)), "sha256": common.sha256_file(path)})
    if wrong:
        problems["shot_bad"] = wrong
    return found


def do_open(a, request):
    import host_check  # 不放在檔頭，理由同 not_approved

    wrong = not_approved(a.session)
    if wrong:  # 計畫還不能用，後面的不用看
        raise Rejected(wrong)
    now, problems = Journal(a.session), {}
    if host_check.host_problems(a.session, a.front_host, a.admin_host):
        problems["host_changed"] = []
    planned = next((each for each in common.read_session(a.session, "plan.json")["settings"] if each["id"] == request["setting"]), None)
    if planned is None:
        problems["setting_unknown"] = [request["setting"]]
    # 上層代理的設定由測試人員設定：計畫寫改在代理的（以前確認過的計畫），或要改的對象是計畫裡的上層代理，都擋下
    agents = {common.norm(member.get("agent") or "").casefold() for member in common.read_session(a.session, "plan.json").get("members", [])} - {""}
    said = common.norm(request["target"]).casefold()
    if (planned or {}).get("level") == "agent" or said in agents:
        problems["agent_setting"] = [request["target"]]
    elif (planned or {}).get("level") == "member" and said != common.norm(planned.get("target") or "").casefold():
        problems["target_differs"] = [request["target"]]  # 改會員的只認計畫那一筆寫的帳號：寫成別的字，可能其實是在改代理
    shots = shots_of(a.session, request["shots"], problems)
    stop(problems)
    same = [each["id"] for each in now.open() if each["setting"] == request["setting"]]
    reminders = [f"計畫的 {request['setting']} 還有沒改回的紀錄（{'、'.join(same)}）；這一筆照樣記下，改回以後每一筆都要 close"] * bool(same)
    reminders += [f"別的資料夾同一個後台有還沒改回的：{folder} 的 {told(record)}" for folder, record in open_elsewhere(now)]
    reminders += [f"共用日誌少了這個資料夾的 {len(now.lost)} 筆紀錄，這次補回去"] * bool(now.lost)
    new = f"T{1 + max((int(each['id'][1:]) for each in now.records), default=0)}"
    timing = planned.get("timing")
    now = now.write("open", id=new, setting=request["setting"], timing=timing if isinstance(timing, str) else None, page=request["page"], target=request["target"],
                    cells=request["cells"], shots=shots, note=request["note"], restore=request["restore"])
    print(f"記下了：{what(now.records[-1])}。" + (f"可以改了；改回以後執行 settings.py close --id {new}。" if request["restore"] else "這一筆不用改回。"))
    for text in reminders:
        print(f"提醒：{text}")
    return {"id": new, "open": [each["id"] for each in now.open()], "reminders": reminders}


def do_close(a, quote):
    now, problems, shots = Journal(a.session), {}, []
    record = next((each for each in now.records if each["id"] == a.id), None)
    if record is None:
        stop({"id_unknown": [a.id]})
    if record["closed_at"] is not None:
        stop({"already_closed": [f"{a.id} 在 {record['closed_at']}"]})
    if now.gone:
        if quote is None or a.shot:
            problems["folder_gone"] = []
    elif not a.shot and not is_said(a.note):
        problems["nothing_seen"] = []
    else:
        shots = shots_of(a.session, a.shot, problems)
    stop(problems)
    now = now.write("close", session=record["session"], id=a.id, shots=shots, note=a.note, left=quote)
    return {"id": a.id, "open": [each["id"] for each in now.open()]}


# ---- 進度與提醒 ----


def do_status(a):
    now = Journal(a.session)
    if now.gone and not now.lines:
        raise Refused(f"--session：沒有 {a.session} 這個資料夾，共用日誌裡也沒有它的紀錄")
    others = open_elsewhere(now)
    for record in now.records:
        print(told(record))
    for folder, record in others:
        print(f"別的資料夾同一個後台有還沒改回的：{folder} 的 {told(record)}")
    if now.lost:
        print(f"共用日誌 {common.absolute(shared_path())} 少了這個資料夾的 {len(now.lost)} 筆紀錄；下次寫入時會補回去")
    for each in now.bad:
        print(f"{each['log']}第 {each['line']} 行讀不懂，沒有算進去")
    return {"records": len(now.records), "open": [{key: record[key] for key in BRIEF} for record in now.open()],
            "others": [{"session": folder, **{key: record[key] for key in BRIEF}} for folder, record in others], "bad_lines": now.bad}


def remind(root):
    """每個資料夾還沒改回的設定；都沒有是空字串。"""
    lines = []
    for folder, journal in journals(root).items():
        if not journal.open():
            continue
        lines.append(f"  {journal.lines[-1]['site']}（{folder}）")
        lines += [f"    {told(record)}" for record in journal.open()]
        lines.append(f"    這個資料夾已經不在：改回以後請測試人員決定，執行 python3 scripts/checklist/settings.py close --session '{folder}' --id <編號> --left，原話由標準輸入送" if journal.gone
                     else f"    改回以後：python3 scripts/checklist/settings.py close --session '{folder}' --id <編號> --note '<改回以後畫面上的值>'")
    return "\n".join(["按清單測試改過、還沒改回的後台設定：", *lines]) if lines else ""


# ---- 命令列 ----


def build_parser():
    ap = common.ArgParser(description=__doc__.split("\n")[0])
    actions = ap.add_subparsers(dest="action", required=True)
    texts = {"open": "改以前記下一筆", "close": "改回以後結案", "status": "記了幾筆、哪些還沒改回", "remind": "列出每個資料夾還沒改回的設定"}
    p = {name: actions.add_parser(name, help=text) for name, text in texts.items()}
    for name in ("open", "close", "status"):
        p[name].add_argument("--session", required=True, help="session_init.py 建立的資料夾")
    p["open"].add_argument("--front-host", required=True, help="前台分頁網址裡的主機名")
    p["open"].add_argument("--admin-host", required=True, help="後台分頁網址裡的主機名")
    p["open"].add_argument("--file", required=True, help="內容的 JSON 檔（欄位見檔頭）")
    p["close"].add_argument("--id", required=True, help="open 給的編號，例如 T1")
    p["close"].add_argument("--shot", action="append", default=[], help="需要留圖時，改回以後的截圖 evidence/<檔名>；好幾張就給好幾次")
    p["close"].add_argument("--note", default="", help="改回以後在畫面上看到的值")
    p["close"].add_argument("--left", action="store_true", help="測試人員決定不改回；原話由標準輸入送")
    p["remind"].add_argument("--root", default=REPORTS, help="測試階段資料夾放在哪裡（預設是 repo 的 reports）")
    return ap


def run(a):
    """執行一個動作，回傳最後一行的內容。"""
    if a.action == "status":
        return do_status(a)
    if a.action == "open":
        if not os.path.isdir(a.session):
            raise Refused(f"--session：沒有 {a.session} 這個資料夾")
        request = request_of(a.file)  # 檔案先看完才開始鎖
        with common.locked(a.session):
            return do_open(a, request)
    quote = common.read_words() if a.left else None  # 原話先讀完才開始鎖
    if not os.path.isdir(a.session):  # 資料夾刪掉了也要能結案
        return do_close(a, quote)
    with common.locked(a.session):
        return do_close(a, quote)


def main(argv=None):
    common.setup_io()
    a = build_parser().parse_args(argv)
    try:
        if a.action == "remind":
            text = remind(a.root)
            if text:
                print(text)
            return common.EXIT_OK
        found = {"ok": True, **run(a)}
    except Rejected as e:
        return common.fail(list(e.texts), labels=e.texts)
    except Refused as e:
        return common.fail(list(e.args))
    except (OSError, ValueError, KeyError, TypeError) as e:
        return common.fail([f"讀不到需要的檔案，或內容不對（{type(e).__name__}：{e}）"])
    common.emit(found)
    return common.EXIT_OK


if __name__ == "__main__":
    sys.exit(main())
