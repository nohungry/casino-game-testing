#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""sheet_batch.py — 把要寫進表單的格子做成一批，寫完以後整張核對。填表（fill.py）與登記 Bug（bugs.py）都用它。

用法：
  python3 scripts/checklist/sheet_batch.py show       --session <資料夾> --batch <編號>
  python3 scripts/checklist/sheet_batch.py paste-text --session <資料夾> --batch <編號>
  python3 scripts/checklist/sheet_batch.py check      --session <資料夾> --batch <編號> --after <擷取檔名稱> [--accept]
  python3 scripts/checklist/sheet_batch.py drop       --session <資料夾> --batch <編號> --after <擷取檔名稱>

一批是同一個分頁、一次寫完的格子，存在 fill/batch-<編號>.json。順序：
  讀整個分頁 → 做一批（其他程式呼叫 new）→ show，照著在瀏覽器貼上 → 再讀整個分頁 → check。
這支程式不連試算表：寫入用 sheet_writer.js，讀取用 sheet_reader.js 與 sheet_capture.py。

做一批的規則（不合的一次全部列出，什麼都不寫）：
  - 只寫空白的格子。已經有相同內容的不再寫；有不同內容的不會蓋掉，列出原本寫什麼。
    要換掉或清空原本的內容，那一格要寫 was（原本寫什麼）：現在剛好是它才換；換成空白是清空。
  - 值是文字，可以有好幾行，每一行都要有內容、沒有多餘的空白。同一格不能寫兩次，公式格（recomputed）不能寫，隱藏的列不能寫。
  - recomputed 是不用貼上、但是寫完以後會跟著變的格子，核對時不會當成別人改的。三種：
      給了內容的：寫完以後要顯示那個內容，不同就是沒寫好（例如 Bug 的圖片格）。沒有要貼上的格子、只有這一種的，也可以做成一批。
      value 是 null 的：表單的公式，會跟著重算；程式不算它應該顯示什麼，也不比（例如投注紀錄後面三欄）。
      多給 "remind": true 的：照樣比，不同只列在 notes 提醒，這一批照樣算寫好（例如全檢表的統計）。
  - 同一個分頁的上一批要先核對過，或確定不寫了。寫之前的內容要是 30 分鐘內讀的，也不能早於上一批核對時讀的。
  - 試算表會改掉的文字，貼上時前面加單引號，讀回來就是原本的字：開頭是 = + - @ 的會變成公式，開頭的引號會不見，007 會變成 7。
    一般的數字（例如 -5）不加，公式才算得到。
  - 很長的數字（例如注單號）讀回來是記號，不是原本的數字（換法見 common.mark_numbers）。要寫的內容照原本的數字寫；
    比對時兩邊都先換成記號（as_shown），數字不同、記號就不同。要寫的內容裡有記號的不能寫：寫進去，原本的數字就不見了。

各動作：
  - show：印出要寫的分頁、步驟、每一塊的範圍與貼上的呼叫。
  - paste-text：瀏覽器不能用時，印出可以直接貼上的文字與要貼在哪一格，由測試人員貼。
    這兩個動作，批次是 30 分鐘以前做的時候，會提醒先核對有沒有人改過表單。
  - check：寫完以後跟寫之前整張比對。變動的格子要剛好是這一批的；recomputed 的格子照上面三種核對。
    純數字的格子只看數值，不看顯示的格式；只差空白與換行的不算變動。不同的地方全部列出來。相同才在 fill/log.jsonl 記一筆，這一批才算寫好。
    提醒（notes）與沒有比對的公式格（not_compared）另外印出來，不影響這一批有沒有寫好；提醒要告訴測試人員。
    --accept：不同的地方，測試人員說明過了（例如是他自己改的）；原話由標準輸入送，連同不同的地方一起記下。
    有人增加、刪除、移動了列或欄時，寫的位置就不對了：第一條會說哪一列到了哪裡。已經寫到別的項目的，要先復原才能用 --accept 結束。
  - drop：這一批不寫了。分頁的內容要跟寫之前完全相同；已經寫進去的不能不算。
記過一筆的批次就結束了，四個動作都不能再用；還有要寫的，重新讀取分頁，再做一批。

fill/log.jsonl 每一批一筆：batch、gid、after（寫完以後的擷取檔）、read_at（那份是什麼時候讀的）、differences（跟應該的樣子不同的地方）、
not_written（這一批裡，現在不是要寫的內容的格子，包含圖片格）、misplaced（列或欄移動以後，寫到別的項目的格子；記下的一定是空的）、
hidden_rows（隱藏、沒有比對的列）、not_compared（value 是 null 的公式格，沒有比對顯示的內容）、
notes（提醒：這一批的格子都寫好了，但 "remind" 的格子顯示的跟算出來的不同）、quote（測試人員的原話，沒有是 null）。

最後一行輸出 {"ok": true, "batch": …}；check 與 drop 附那一筆紀錄的全部內容。
退出碼：0 成功；1（check）跟應該的樣子不同，沒有記；2 輸入不對，或不能做（沒有寫入任何東西）。
"""
import os
import re
import sys
import time
from decimal import Decimal

import build_snapshot
import common
import config
import money
import plan_approve
import sheet_capture
from common import Refused
from shapes import is_one_line

FOLDER, LOG = "fill", "log.jsonl"
MOST_CELLS = 60  # 一塊最多幾格
FRESH_MINUTES = 30  # 寫之前的內容，最多可以是幾分鐘前讀的
MOST_LISTED = 30  # 不是這一批、但是變了的格子，最多列出幾格
BATCH_FILE = re.compile(r"batch-([0-9]+)\.json")
PLAIN_NUMBER = re.compile(r"-?(?:0|[1-9][0-9]*)(?:\.[0-9]+)?")
EARLY_HOUR = re.compile(r"(\d{4}/\d{1,2}/\d{1,2} )0(\d:\d{2}(?::\d{2})?)")  # 小時是一位數、前面補 0 的日期時間
CHANGED_WHEN_TYPED = re.compile(r"[=+\-@'\"].*|0[0-9]+(?:\.[0-9]+)?", re.DOTALL)  # 直接貼上，試算表會改掉的文字
SOURCES = {"browser": "從瀏覽器讀的", "csv": "下載的 csv"}
WRITER = os.path.join(os.path.dirname(os.path.abspath(__file__)), "sheet_writer.js")
WRITER_FUNCTION = re.compile(r"^// BEGIN writer\n(.*)\n// END writer$", re.MULTILINE | re.DOTALL)

NOTHING_WRITTEN = "一格都沒有寫進去，內容跟寫之前完全相同；剛貼上的話，等試算表顯示已儲存，再重新讀取"
MISPLACED = "{} 寫到別的項目了，要在試算表復原"
STEPS = """\
先在這個分頁執行 sheet_writer.js 兩個標記行之間的全部文字，後面接 await checklistWriter("where")；回傳的 gid 要跟網址的相同。
每一塊照順序做；有一步出現錯誤就停下，照錯誤說的處理，再從這一塊的第 1 步做起：
  1. 執行 await checklistWriter("focus")
  2. 用鍵盤打那一塊的範圍
  3. 執行 await checklistWriter("typed", "<範圍>")
  4. 按 Enter，等 1 秒
  5. 執行那一塊的呼叫，整行照抄；等 2 秒再做下一塊
中斷過、不知道貼到哪一塊時，先重新讀取整個分頁，執行 check：只貼還沒寫進去的那幾塊。
按 Enter 以後，名稱框變成比較大的範圍（例如 C2 變成 C2:D2）的，是合併的儲存格，這裡貼不了：執行 paste-text，請測試人員貼那一塊。
核對時，合併在一起的另外幾格也會列成不同；請他確認以後，用 --accept 結束這一批。
全部貼完、試算表顯示已儲存以後，重新讀取整個分頁，再執行 check。"""
NOT_PASTED = """\
這一批沒有要貼上的格子。下面幾格寫完要顯示的內容，照做這一批的程式印的步驟放進去（例如圖片）；
放好、試算表顯示已儲存以後，重新讀取整個分頁，再執行 check。"""
BY_HAND = """\
每一塊：點指定的那一格，用 Ctrl+Shift+V 貼上（只貼文字，不帶格式），開頭的單引號要一起貼。
全部貼完、試算表顯示已儲存以後，重新讀取整個分頁，再執行 check。"""
NOT_PASSED = """\
這一批還沒有寫好。處理完以後，重新讀取整個分頁，再執行 check：
  - 列或欄換了位置的：這一批的位置已經不對，不要再貼。寫到別的項目的，在試算表復原（Ctrl+Z）；重新讀取以後，請動過的人說明，
    用 --accept 結束這一批（做法見最後一項），再做一批。
  - 漏掉的：把那一塊再貼一次。
  - 寫錯、寫到別格的：在試算表復原，再貼一次。
  - 不是用貼上寫的格子（例如圖片）跟應該的不同：照做這一批的程式印的步驟，在那一格再做一次。
  - 測試人員自己改的：請他說明，執行 check 時加 --accept，原話由標準輸入送。這一批就結束了，還沒寫的格子再做一批。"""
REMINDED = "這一批的格子都寫好了。下面的格子是公式，顯示的跟算出來的不同：看公式還在不在、計算的範圍有沒有包含這幾列，並告訴測試人員；不用重做這一批"


# ---- 儲存格 ----


def place(cell):
    return cell["row"], cell["col"]


def title(cell):
    """訊息裡一格的名稱，例如 C8（廠商入口圖）。"""
    return f"{common.a1(*place(cell))}（{cell['about']}）"


def quoted(text):
    return f"「{text}」" if text else "空白"


def as_shown(text):
    """一段文字讀回來以後、比對用的樣子：很長的數字換成記號，去掉多餘的空白與換行。

    讀取腳本是在原文上換的，所以先換再去空白；去掉空白以後才連在一起的數字再換一次。已經是這個樣子的文字，再做一次不會變。None 是空字串。
    """
    return common.mark_numbers(common.norm(common.mark_numbers(text or "")))


def texts(capture):
    """{(列, 欄): 文字}，只有有字的格子。文字是比對用的樣子（as_shown）：更早存的擷取檔裡原本的數字，在這裡也換成記號。"""
    return {(row, col): text for row, line in zip(capture["nums"], capture["rows"]) for col, cell in enumerate(line, 1) if (text := as_shown(cell))}


def is_cell_text(value):
    """一格的文字：一行或好幾行，每一行都有內容、沒有多餘的空白。"""
    return isinstance(value, str) and all(map(is_one_line, value.split("\n")))


def same(value, shown):
    """表單上顯示的文字（shown，已經去掉多餘的空白與換行）是不是 value。純數字只看數值：試算表會照那一格的格式顯示，例如 1234.5 變成 1,234.50。

    很長的數字在 shown 裡是記號，value 是原本的數字：兩邊都換成記號再比（as_shown）。
    日期後面的時間，試算表不顯示小時前面的 0，例如 2026/12/30 00:03 變成 2026/12/30 0:03。
    """
    return (as_shown(shown) == as_shown(value) or (PLAIN_NUMBER.fullmatch(value) is not None and money.amount(shown) == Decimal(value))
            or (EARLY_HOUR.fullmatch(value) is not None and EARLY_HOUR.sub(r"\1\2", value) == shown))


def as_typed(value):
    """貼上時的文字；什麼時候加單引號見檔頭。"""
    return "'" + value if CHANGED_WHEN_TYPED.fullmatch(value) and not PLAIN_NUMBER.fullmatch(value) else value


def as_pasted(values):
    """一塊貼上的文字：欄之間是 tab，列之間是換行。一格有好幾行時，整格用雙引號包起來（裡面的雙引號寫兩次），試算表才會放在同一格；sheet_writer.js 也這樣寫。"""

    def one_cell(text):
        doubled = text.replace('"', '""')
        return f'"{doubled}"' if "\n" in text else text

    return "\n".join("\t".join(map(one_cell, row)) for row in values)


def blocks_of(places):
    """把格子合成矩形，回傳各塊的（上, 左, 下, 右）：先接同一列相鄰的欄，再往下接左右相同的列；一塊最多 MOST_CELLS 格。"""
    spans = []
    for row, col in sorted(places):
        if spans and spans[-1][0] == row and spans[-1][2] == col - 1 and col - spans[-1][1] < MOST_CELLS:
            spans[-1][2] = col
        else:
            spans.append([row, col, col])
    blocks = {}  # {(左, 右): [[上, 下], …]}
    for row, left, right in spans:
        same_width = blocks.setdefault((left, right), [])
        if same_width and same_width[-1][1] == row - 1 and (row - same_width[-1][0] + 1) * (right - left + 1) <= MOST_CELLS:
            same_width[-1][1] = row
        else:
            same_width.append([row, row])
    return sorted((top, left, bottom, right) for (left, right), rows in blocks.items() for top, bottom in rows)


def runs_of(cells):
    """要貼的各塊：範圍、裡面每一格要貼的文字，以及貼之前應該是什麼（was；全部是空白時是 None）。
    要清空的另外成塊：試算表收到整欄空白的內容時，會少清一欄，所以清空是按 Delete，不是貼上。
    """
    typed = {place(cell): as_typed(cell["value"]) for cell in cells}
    was = {place(cell): cell.get("was", "") for cell in cells}

    def one(top, left, bottom, right):
        spots = [[(row, col) for col in range(left, right + 1)] for row in range(top, bottom + 1)]
        before = [[was[spot] for spot in row] for row in spots]
        return {"range": ":".join(dict.fromkeys((common.a1(top, left), common.a1(bottom, right)))),
                "values": [[typed[spot] for spot in row] for row in spots], "was": before if any(map(any, before)) else None}

    return [one(*block) for clearing in (False, True) for block in blocks_of(spot for spot, text in typed.items() if (text == "") == clearing)]


# ---- 批次檔與紀錄 ----


def file_of(session, name):
    return os.path.join(session, FOLDER, name)


def content_hash(batch):
    return common.sha256_text(common.canon({key: value for key, value in batch.items() if key != "sha256"}))


def damaged(n):
    return Refused(f"第 {n} 批的檔案壞了或被改過，沒辦法核對它寫了什麼。請測試人員看過表單，確定沒有寫錯，再刪掉 {FOLDER}/ 裡的 batch-{n}.json 與 before-{n}.json，"
                   "重新讀取分頁，再做一批")


def numbers(session):
    """做過的批次編號，由小到大。"""
    folder = os.path.join(session, FOLDER)
    names = os.listdir(folder) if os.path.isdir(folder) else []
    return sorted(int(found[1]) for found in map(BATCH_FILE.fullmatch, names) if found)


def load(session, n):
    """第 n 批。沒有這一批、或存檔以後被改過，丟 Refused。"""
    if n not in numbers(session):
        raise Refused(f"沒有第 {n} 批")
    try:
        batch = common.read_json(file_of(session, f"batch-{n}.json"))
        unchanged = batch["sha256"] == content_hash(batch)
    except (ValueError, LookupError, TypeError):
        unchanged = False
    if not unchanged:
        raise damaged(n)
    return batch


def checked(session):
    """{編號: 紀錄}：核對過、或說過不寫的批次。寫到一半中斷、讀不出來的那一行不算，那一批要再核對一次。"""
    return {record["batch"]: record for record in common.read_jsonl(file_of(session, LOG))[0]}


def unchecked(session):
    """還沒結束的批次。"""
    done = checked(session)
    return [load(session, n) for n in numbers(session) if n not in done]


def load_unchecked(session, n):
    """還沒結束的第 n 批。結束了就丟 Refused：之後的內容本來就會不同，再核對、再貼都不對。"""
    if n in checked(session):
        raise Refused(f"第 {n} 批已經核對過，或已經說不寫了；還有要寫的，重新讀取分頁，再做一批")
    return load(session, n)


# ---- 做一批 ----


def minutes_since(ts):
    return int((time.time() - common.epoch_of(ts)) // 60)


def read_tab(session, gid, name):
    """表單那個分頁的擷取檔 lists/raw/<name>.json。沒有、被改過、是別的分頁或別本試算表，丟 Refused。"""
    book_id = common.read_session(session, "session.json")["book"]["id"]
    return build_snapshot.read_capture(session, {"key": name, "book_id": book_id, "gid": gid})


def refuse_unless_ready(session, capture, before):
    """同一個分頁的上一批還沒核對，或寫之前的內容不是剛讀的，不能做下一批。"""
    for batch in unchecked(session):
        if batch["gid"] == capture["gid"]:
            n = batch["n"]
            raise Refused(f"「{batch['tab']}」分頁的第 {n} 批（{batch['purpose']}）還沒有核對，不能做下一批。還沒寫：照 sheet_batch.py show --batch {n} 貼上；"
                          f"寫完了：重新讀取分頁，執行 check --batch {n}；不寫了：重新讀取分頁，執行 drop --batch {n}")
    minutes = minutes_since(capture["captured_at"])
    if minutes >= FRESH_MINUTES:
        raise Refused(f"lists/raw/{before}.json 是 {minutes} 分鐘前讀的，之後可能有人改過表單；請重新讀取分頁，再做一批")
    if any(record["gid"] == capture["gid"] and record["read_at"] > capture["captured_at"] for record in checked(session).values()):
        raise Refused(f"lists/raw/{before}.json 是上一批核對之前讀的，可能沒有那一批寫的內容；請重新讀取分頁，再做一批")


def may_replace(cell):
    """沒有 was，或 was 有寫字。"""
    return "was" not in cell or isinstance(cell["was"], str) and common.norm(cell["was"]) != ""


def may_write(cell):
    """值是一格的文字；換成空白（清空）時要有 was。"""
    return is_cell_text(cell["value"]) or cell["value"] == "" and "was" in cell


def is_formula(cell):
    """recomputed 裡沒有給內容的格子：表單的公式，會跟著重算，不比顯示什麼。"""
    return cell["value"] is None


def only_reminds(cell):
    """recomputed 裡顯示的跟 value 不同時只提醒的格子。"""
    return cell.get("remind") is True


def must_show(cell):
    """recomputed 裡給了內容、寫完以後一定要顯示它的格子（例如 Bug 的圖片格）；不同就是沒寫好。"""
    return not (is_formula(cell) or only_reminds(cell))


def cell_problems(capture, cells, recomputed):
    """哪些格子不能寫，各一條說明。recomputed 的格子可以不給內容（value 是 None）；cells 的一定要給。"""
    shown, abouts = texts(capture), {}
    for cell, formula in (*((cell, False) for cell in cells), *((cell, is_formula(cell)) for cell in recomputed)):
        abouts.setdefault(place(cell), []).append(cell["about"])
        if not may_replace(cell):
            yield f"{title(cell)}：was 是原本寫什麼，要是文字，不能是空白：{cell['was']!r}"
        elif not (formula or may_write(cell)):
            yield f"{title(cell)}：要是文字，不能是空白，也不能有空白的行、多的空白：{cell['value']!r}"
        elif cell["row"] in capture["hidden_rows"]:
            yield f"{title(cell)}：第 {cell['row']} 列是隱藏的，看不到內容，不能寫；請測試人員取消隱藏，再重新讀取"
    for cell in cells:
        found = shown.get(place(cell))
        mark = common.NUMBER_MARK.search(cell["value"]) if may_write(cell) else None
        if mark and not same(cell["value"], found or ""):
            yield (f"{title(cell)}：要寫的內容裡有「{mark[0]}」。那是讀取時代替很長數字的記號，寫進去原本的數字就不見了，不能寫。"
                   "自己寫的內容改成原本的數字；程式從表單讀來的，這一格請測試人員直接改，再重新讀取")
            continue
        if not found or not may_replace(cell) or not may_write(cell) or same(cell["value"], found):
            continue
        if "was" not in cell:
            yield f"{title(cell)}：已經寫「{found}」，跟要寫的{quoted(common.norm(cell['value']))}不同，不會蓋掉；要改的話，請測試人員先清空那一格，再重新讀取"
        elif not same(cell["was"], found):
            yield f"{title(cell)}：現在是「{found}」，不是原本的「{common.norm(cell['was'])}」，不會換掉；可能有人改過，請測試人員看過再決定"
    for spot, names in abouts.items():
        if len(names) > 1:
            yield f"{common.a1(*spot)}（{'、'.join(names)}）：同一格列了 {len(names)} 次；一格只能寫一次，公式格不能寫"


def new(session, purpose, gid, tab, before, cells, recomputed=()):
    """把 cells 裡還沒寫的做成一批，存檔並回傳；全部都已經有相同內容時不做，回傳 None（這時公式與只提醒的格子沒有核對）。不能寫時丟 Refused。

    before 是剛讀的擷取檔名稱。每一格是 {"row", "col", "value", "about"}，列與欄從 1 起。
    recomputed 是寫完以後會跟著變的格子：value 是應該顯示的文字；是 None 就不比內容；多給 "remind": True 的，不同只提醒（見檔頭）。
    cells 都寫好了，但有應該顯示的文字還沒顯示（must_show），照樣做一批：圖片放好以後才核對得到。
    要換掉原本內容的多給 "was"；value 是 "" 就是清空。那一格已經是空白的，照空白的寫。
    這個函式不上鎖、不看計畫的確認紀錄，呼叫的程式要先做。
    """
    cells, recomputed = list(cells), list(recomputed)
    capture = read_tab(session, gid, before)
    refuse_unless_ready(session, capture, before)
    problems = list(cell_problems(capture, cells, recomputed))
    if problems:
        raise Refused(*problems)
    shown = texts(capture)
    # was 存表單上現在顯示的，貼上時逐格核對的也是它；現在空白的就沒有 was
    to_write = [{**{key: cell[key] for key in cell if key != "was"}, **({"was": shown[place(cell)]} if place(cell) in shown else {})}
                for cell in cells if not same(cell["value"], shown.get(place(cell), ""))]
    if not to_write and all(same(cell["value"], shown.get(place(cell), "")) for cell in filter(must_show, recomputed)):
        return None
    n = max((*numbers(session), *checked(session)), default=0) + 1  # 結束了的批次，檔案不見了也不重複用它的編號
    batch = {"schema": 1, "n": n, "created_at": common.now_ts(), "purpose": purpose, "book_id": capture["book_id"], "gid": gid, "tab": tab,
             "before_sha256": capture["sha256"], "cells": to_write, "recomputed": recomputed, "runs": runs_of(to_write)}
    batch["sha256"] = content_hash(batch)
    # 寫之前的內容另外存一份：之後用同一個名稱重新讀取時，lists/raw 裡的就換掉了。先存它再存批次：存到一半中斷，才不會留下不能核對的批次
    common.write_texts_atomic({file_of(session, f"before-{n}.json"): common.json_text(capture), file_of(session, f"batch-{n}.json"): common.json_text(batch)})
    return batch


# ---- 核對 ----


def refuse_unless_comparable(batch, was, now, after):
    """兩次讀的內容要能整張比對。"""
    if now["source"] != was["source"]:
        raise Refused(f"寫之前是{SOURCES[was['source']]}，這次是{SOURCES[now['source']]}；合併的儲存格讀起來不同，要用同一種方式重新讀取")
    if now["captured_at"] < batch["created_at"]:
        raise Refused(f"lists/raw/{after}.json 是做這一批之前讀的（{now['captured_at']}）；寫完以後要重新讀取")
    moved = sorted(set(now["hidden_rows"]) ^ set(was["hidden_rows"]))
    if moved:
        raise Refused(f"第 {'、'.join(map(str, moved))} 列，寫之前與現在有一次是隱藏的，不能整張比對；請測試人員改回原本的樣子，再重新讀取")


def others_changed(own, before, now):
    """不是這一批、但是變了的格子，各一條說明；太多時只列前面的（有人增加或刪除一列時，後面的每一格都會不同）。"""
    spots = [spot for spot in sorted(before.keys() | now.keys()) if spot not in own and before.get(spot) != now.get(spot)]
    lines = [f"{common.a1(*spot)}：不是這一批要寫的格子，但是變了：現在是{quoted(now.get(spot))}，原本是{quoted(before.get(spot))}" for spot in spots[:MOST_LISTED]]
    if len(spots) > MOST_LISTED:
        lines.append(f"還有 {len(spots) - MOST_LISTED} 格也變了，沒有列出；可能有人增加或刪除了列或欄")
    return lines


def moved(cells, changing, before, now, axis):
    """cells 在哪幾列（axis 是 0）或哪幾欄（1），那裡的內容換了位置：{原本的位置: (現在在哪裡, 現在這裡的內容原本在哪裡)}，找不到的是 None。

    只比這一批不會寫的欄（列）：那些文字全部相同，才是同一列（欄）。只是改了幾個字的，不算換了位置。
    """
    written = {spot[1 - axis] for spot in changing}

    def lines(shown):
        found = {}
        for spot, text in shown.items():
            if spot[1 - axis] not in written:
                found.setdefault(spot[axis], {})[spot[1 - axis]] = text
        return found

    was, current = lines(before), lines(now)

    def find(line, there, here):
        return next((n for n in sorted(there) if there[n] == line and here.get(n) != line), None)

    places = {n: (find(was.get(n), current, was), find(current.get(n), was, current)) for n in {place(cell)[axis] for cell in cells} if was.get(n) != current.get(n)}
    return {n: places[n] for n in sorted(places) if any(places[n])}


def about_moves(cells, moves, axis):
    """換了位置的列（欄）合成一條說明；沒有是 []。"""
    if not moves:
        return []
    kind = "列欄"[axis]

    def name(n):
        return f"第 {n if axis == 0 else common.a1(1, n)[:-1]} {kind}"

    n, (to, came) = next(iter(moves.items()))
    about = next(cell["about"] for cell in cells if place(cell)[axis] == n)
    where = f"的內容，現在在{name(to)}" if to else f"現在是原本{name(came)}的內容"
    more = f"，另外 {len(moves) - 1} {kind}也換了位置" if len(moves) > 1 else ""
    return [f"{name(n)}（{about}）{where}{more}：有人增加、刪除或移動了{kind}，這一批不要再貼"]


def on_another_item(cells, moves, before, now, axis):
    """換了位置以後，這一批寫到別的項目去的格子：現在是這一批寫的內容，但那裡原本就不是這樣，也不是跟著項目一起移過來的。"""

    def at(spot, n):
        return (n, spot[1]) if axis == 0 else (spot[0], n)

    values = {place(cell): cell["value"] for cell in cells}
    expected = {at(spot, moves[spot[axis]][0]) if spot[axis] in moves else spot: value for spot, value in values.items()}
    found = []
    for spot, value in values.items():
        shown = now.get(spot, "")
        if spot[axis] in moves and same(value, shown) and shown != before.get(at(spot, moves[spot[axis]][1]), "") and not (spot in expected and same(expected[spot], shown)):
            found.append(common.a1(*spot))
    return found


def compare(session, n, after):
    """現在的內容跟第 n 批應該的樣子整張比對，回傳紀錄（還沒存）。不能比對時丟 Refused。"""
    batch = load_unchecked(session, n)
    was, _ = sheet_capture.load_capture(file_of(session, f"before-{n}.json"))
    if was is None or was["sha256"] != batch["before_sha256"]:
        raise damaged(n)
    capture = read_tab(session, batch["gid"], after)
    refuse_unless_comparable(batch, was, capture, after)
    before, now = texts(was), texts(capture)
    own = {place(cell): cell for cell in (*batch["cells"], *batch["recomputed"])}
    formulas = [cell for cell in batch["recomputed"] if is_formula(cell)]  # 不比內容
    reminding = [cell for cell in batch["recomputed"] if only_reminds(cell) and not is_formula(cell)]  # 不同只提醒
    loose = {place(cell) for cell in (*formulas, *reminding)}
    wrong = {spot: cell for spot, cell in own.items() if spot not in loose and not same(cell["value"], now.get(spot, ""))}
    not_written = [common.a1(*spot) for spot in wrong]
    placed = batch["cells"] or list(filter(must_show, batch["recomputed"]))  # 只放圖片的一批，看的是圖片那幾格的列與欄
    moves = [moved(placed, own, before, now, axis) for axis in (0, 1)]
    misplaced = [spot for axis in (0, 1) for spot in on_another_item(placed, moves[axis], before, now, axis)]
    notes = []
    # 更早存的擷取檔裡，很長的數字還沒有換成記號：換過以後每一格都相同，也是完全相同
    if capture["sha256"] == was["sha256"] or (capture["nums"], sheet_capture.marked_rows(capture)) == (was["nums"], sheet_capture.marked_rows(was)):
        differences = [NOTHING_WRITTEN]
    else:
        differences = [line for axis in (0, 1) for line in about_moves(placed, moves[axis], axis)] + ([MISPLACED.format("、".join(misplaced))] if misplaced else [])
        differences += [f"{title(cell)}：應該是{quoted(common.norm(cell['value']))}，現在是{quoted(now.get(spot))}，原本是{quoted(before.get(spot))}" for spot, cell in wrong.items()]
        differences += others_changed(own, before, now)
        if not not_written:  # 還有格子沒寫好時，跟著算的數字本來就不會對，不用提醒
            notes = [f"{title(cell)}：算出來是{quoted(common.norm(cell['value']))}，現在是{quoted(now.get(place(cell)))}，原本是{quoted(before.get(place(cell)))}"
                     for cell in reminding if not same(cell["value"], now.get(place(cell), ""))]
    return {"ts": common.now_ts(), "batch": n, "gid": batch["gid"], "after": after, "read_at": capture["captured_at"], "differences": differences,
            "not_written": not_written, "misplaced": misplaced, "hidden_rows": capture["hidden_rows"],
            "not_compared": [common.a1(*place(cell)) for cell in formulas], "notes": notes, "quote": None}


def check(session, n, after, quote=None):
    """核對第 n 批，回傳紀錄；differences 是 [] 才是完全相同。相同、或有測試人員的原話（quote）才存；有寫到別的項目的（misplaced），有原話也不能存。"""
    record = {**compare(session, n, after), "quote": quote}
    if record["misplaced"] and quote is not None:
        raise Refused(MISPLACED.format("、".join(record["misplaced"])) + "；復原以後重新讀取，才能用 --accept 結束這一批")
    if not record["differences"] or quote is not None:
        common.append_jsonl(file_of(session, LOG), record)
    return record


def drop(session, n, after):
    """第 n 批不寫了，回傳存下的紀錄。"""
    record = compare(session, n, after)
    if record["differences"] != [NOTHING_WRITTEN]:
        raise Refused(f"分頁的內容跟第 {n} 批寫之前不同，可能已經寫了一部分，不能不算；請用 check 核對")
    common.append_jsonl(file_of(session, LOG), record)
    return record


# ---- 命令列 ----


def paste_call(batch, run):
    """在瀏覽器貼上一塊的呼叫。最後一個值是腳本、範圍、內容、試算表、分頁合起來的雜湊，sheet_writer.js 用它核對有沒有抄錯。"""
    with open(WRITER, encoding="utf-8") as f:
        script = WRITER_FUNCTION.search(f.read())[1]
    given = [run["range"], run["values"], run["was"], batch["book_id"], batch["gid"]]
    return f'await checklistWriter("paste", {", ".join(map(common.canon, given))}, "{common.sha256_text(common.canon([script, *given]))}")'


def batch_to_write(a):
    """要寫的那一批，並印出是哪一批、在哪裡。"""
    batch = load_unchecked(a.session, a.batch)
    print(f"第 {a.batch} 批（{batch['purpose']}）：「{batch['tab']}」分頁，{len(batch['runs'])} 塊、{len(batch['cells'])} 格")
    print(f"{config.SHEETS}{batch['book_id']}/edit?gid={batch['gid']}#gid={batch['gid']}\n")
    minutes = minutes_since(batch["created_at"])
    if minutes >= FRESH_MINUTES:
        print(f"這一批是 {minutes} 分鐘前做的，之後可能有人改過表單：先重新讀取分頁，執行 check；沒有別的格子變了，才照下面貼。\n")
    return batch


def done(result):
    common.emit({"ok": True, **result})
    return common.EXIT_OK


def nothing_to_paste(batch):
    """這一批只有不是貼上的格子：印出是哪幾格、寫完要顯示什麼。"""
    print(NOT_PASTED)
    for cell in filter(must_show, batch["recomputed"]):
        print(f"\n{title(cell)}：\n{cell['value']}")
    return done({"batch": batch["n"]})


def do_show(a):
    batch = batch_to_write(a)
    if not batch["runs"]:
        return nothing_to_paste(batch)
    print(STEPS)
    for run in batch["runs"]:
        kind = "" if not run["was"] else "（換掉原本的內容）\n" if any(map(any, run["values"])) else "（清空原本的內容）\n"
        print(f"\n{kind}{run['range']}\n{paste_call(batch, run)}")
    return done({"batch": a.batch})


def do_paste_text(a):
    batch = batch_to_write(a)
    if not batch["runs"]:
        return nothing_to_paste(batch)
    print(BY_HAND)
    for run in batch["runs"]:
        first, now = run["range"].split(":")[0], run["was"] and as_pasted(run["was"])
        if not now:
            print(f"\n點 {first} 貼上（{run['range']} 現在要是空白，已經有內容就不要貼）：\n{as_pasted(run['values'])}")
        elif any(map(any, run["values"])):
            print(f"\n{run['range']} 現在要是下面的內容，不同就不要貼：\n{now}\n相同就點 {first} 貼上：\n{as_pasted(run['values'])}")
        else:
            print(f"\n{run['range']} 現在要是下面的內容，不同就不要清：\n{now}\n相同就選 {run['range']} 按 Delete")
    return done({"batch": a.batch})


def do_check(a):
    record = check(a.session, a.batch, a.after, a.quote)
    if record["hidden_rows"]:
        print(f"第 {'、'.join(map(str, record['hidden_rows']))} 列是隱藏的，沒有比對")
    if record["not_compared"]:
        cells = record["not_compared"]
        print(f"公式格 {'、'.join(cells[:MOST_LISTED])}{f' 等 {len(cells)} 格' if len(cells) > MOST_LISTED else ''}：會跟著重算，沒有比對顯示的內容")
    if record["differences"] and a.quote is None:
        print(NOT_PASSED)
        return common.fail(record["differences"], common.EXIT_FAIL)
    if record["notes"]:
        print(REMINDED)
    for note in record["notes"]:
        print(f"提醒：{note}")
    return done(record)


def do_drop(a):
    return done(drop(a.session, a.batch, a.after))


def build_parser():
    ap = common.ArgParser(description=__doc__.split("\n")[0])
    actions = ap.add_subparsers(dest="action", required=True)

    def action(name, do, text, after=False):
        """after 是要有寫完以後（或現在）的擷取檔。"""
        p = actions.add_parser(name, help=text)
        p.add_argument("--session", required=True, help="session_init.py 建立的資料夾")
        p.add_argument("--batch", required=True, type=int, help="批次的編號")
        if after:
            p.add_argument("--after", required=True, type=sheet_capture.capture_name, help="剛讀的擷取檔名稱（在 lists/raw 裡，不含 .json）")
        p.set_defaults(do=do, accept=False)
        return p

    action("show", do_show, "印出在瀏覽器貼上的步驟與呼叫")
    action("paste-text", do_paste_text, "印出由測試人員貼上的文字")
    p = action("check", do_check, "寫完以後整張核對", after=True)
    p.add_argument("--accept", action="store_true", help="不同的地方，測試人員說明過了；原話由標準輸入送")
    action("drop", do_drop, "這一批不寫了", after=True)
    return ap


def for_layout(session, n):
    """第 n 批是不是補分頁與欄位的（fill.py layout 做的）。讀不到就當成不是。"""
    try:
        return load(session, n)["purpose"].startswith("補分頁與欄位")
    except (Refused, OSError, ValueError, KeyError, TypeError, AttributeError):
        return False


def main(argv=None):
    common.setup_io()
    a = build_parser().parse_args(argv)
    try:
        a.quote = common.read_words() if a.accept else None  # 原話先讀完才開始鎖，等輸入時不擋著別的程式
        with common.locked(a.session):
            codes = plan_approve.approved(a.session)
            if for_layout(a.session, a.batch):  # 補分頁的批次不等計畫：讀完清單就做
                codes = [code for code in codes if code != "not_approved"]
            if codes:
                return common.fail(codes, labels=plan_approve.LABELS)
            return a.do(a)
    except Refused as e:
        return common.fail(list(e.args))
    except (OSError, ValueError, KeyError, TypeError) as e:
        return common.fail([f"讀不到需要的檔案，或內容不對（{type(e).__name__}：{e}）"])


if __name__ == "__main__":
    sys.exit(main())
