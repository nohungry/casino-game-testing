#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""sheet_parse.py — 把擷取檔的儲存格整理成清單項目。不是命令列程式，由 build_snapshot.py 使用。

  - parse_checklist()：全檢表分頁 → 事前確認、測試項目、各遊戲商的欄位、統計區。
  - parse_cases()：test case 分頁 → 各項 case；裡面的遊戲商名稱換成 {遊戲商}。
  - canonicalise()、near_misses()：換掉遊戲商名稱，以及找出寫法不同、沒有換的。

分頁的樣子跟規定不同時不猜，回傳全部的問題，由呼叫的程式停下。訊息裡的列號是試算表上的列號。
"""
import re
import unicodedata

import common
from common import norm

PRECHECKS, TESTS = "事前確認", "測試內容"
HEADER_LABELS = {"測試站點": "site", "測試時間": "date", "測試遊戲商": "provider", "測試平台": "platform"}
VERDICT_LABELS = {"pass": "通過", "fail": "未通過", "no_feature": "無此功能", "cannot_test": "無法測試"}
STAT_LABELS = ("已測試", *VERDICT_LABELS.values())
FIRST_RESULT_COLUMN = 3  # A 欄是項目名稱，B 欄是說明，C 欄起是各遊戲商的結果

CASE_COLUMNS = {"項次": "no", "主測試項目": "main", "次項目": "sub", "子項目": "detail", "測試內容": "action", "預期結果": "expected",
                "備註": "note", "對應全檢表": "link"}
NEEDED_CASE_COLUMNS = ("項次", "測試內容", "預期結果")
CASE_TEXT_COLUMNS = ("no", "main", "sub", "detail", "action", "expected")
DIGITS = re.compile("[0-9]+")


class Unreadable(Exception):
    """分頁的樣子跟規定不同。參數是給使用者看的說明，一個參數一條。"""


class Sheet:
    """擷取檔的儲存格。i 是第幾列（從 0 起），col 是欄號（從 1 起）；沒有這一格是空字串。"""

    def __init__(self, capture):
        self.rows, self.nums, self.hidden_rows = capture["rows"], capture["nums"], capture["hidden_rows"]
        self.width = max(map(len, self.rows), default=0)

    def raw(self, i, col):
        row = self.rows[i]
        return row[col - 1] if col and col <= len(row) else ""

    def text(self, i, col):
        return norm(self.raw(i, col))

    def is_blank(self, i):
        return not any(norm(cell) for cell in self.rows[i])

    def find(self, col, text, start=0):
        """從第 start 列起，第一個該欄是 text 的列；沒有是 None。"""
        return next((i for i in range(start, len(self.rows)) if self.text(i, col) == text), None)

    def hidden_note(self):
        """接在說明後面：有隱藏的列時列出列號，方便判斷是不是因為隱藏才缺。"""
        return f"（隱藏的列：第 {'、'.join(map(str, self.hidden_rows))} 列）" if self.hidden_rows else ""


# ---- 全檢表 ----


def _find_sections(sheet):
    """事前確認、測試內容兩個區段標題，以及四列表頭，各在第幾列。"""
    problems = []
    prechecks = sheet.find(1, PRECHECKS)
    tests = sheet.find(1, TESTS, prechecks or 0)
    for title, found in ((PRECHECKS, prechecks), (TESTS, tests)):
        if found is None:
            problems.append(f"A 欄找不到「{title}」區段")
    header = {}
    for label, key in HEADER_LABELS.items():
        found = sheet.find(2, label)
        if found is None or (prechecks is not None and found > prechecks):
            problems.append(f"「{PRECHECKS}」上面的 B 欄找不到「{label}」")
        header[key] = found
    if problems:
        raise Unreadable(*problems)
    return prechecks, tests, header


def _find_stats(sheet):
    """最後的統計區：從第幾列開始、到第幾列結束（不含），以及每個標籤的列號。"""
    end = len(sheet.rows)
    while end and sheet.is_blank(end - 1):
        end -= 1
    start = end
    while start and not sheet.text(start - 1, 1) and sheet.text(start - 1, 2):
        start -= 1
    rows = {sheet.text(i, 2): sheet.nums[i] for i in range(start, end)}
    problems = [f"第 {num} 列：統計區沒有「{label}」這個標籤" for label, num in rows.items() if label not in STAT_LABELS]
    problems += [f"最後的統計區缺少「{label}」" for label in VERDICT_LABELS.values() if label not in rows]
    if problems:
        raise Unreadable(*problems)
    return start, rows


def _result_columns(sheet, header):
    """每一個結果欄是哪個站點、遊戲商、平台。

    合併的表頭在 csv 裡只有第一格有字，所以空白的站點、時間、遊戲商沿用左邊那一欄；
    但遊戲商與平台原本都空白的，不是結果欄。
    """
    columns, left = [], {"site": "", "date": "", "provider": ""}
    for col in range(FIRST_RESULT_COLUMN, sheet.width + 1):
        own = {key: sheet.text(i, col) for key, i in header.items()}
        left = {key: own[key] or value for key, value in left.items()}
        if own["provider"] or own["platform"]:
            columns.append({"col": col, **left, "platform": own["platform"]})
    return columns


def _section_items(sheet, start, end, type_name, section):
    """一個區段的項目，以及名稱重複的有哪些。同名的項目用第幾次出現區分識別碼。"""
    items, times, problems = [], {}, []
    for i in range(start, end):
        name, desc = sheet.text(i, 1), sheet.text(i, 2)
        if not name:
            if desc:
                problems.append(f"第 {sheet.nums[i]} 列：項目名稱空白")
            continue
        times[name] = nth = times.get(name, 0) + 1
        items.append({
            "id": f"{type_name}/{section}/{name}#{nth}",
            "row": sheet.nums[i],
            "name": name,
            "desc": sheet.raw(i, 2).strip(),
            "hash": common.sha256_text(common.canon([type_name, section, name, nth, desc])),
        })
        if section == PRECHECKS:
            seen = (sheet.text(i, col) for col in range(FIRST_RESULT_COLUMN, sheet.width + 1))
            items[-1]["values_seen"] = list(dict.fromkeys(value for value in seen if value))
    if problems:
        raise Unreadable(*problems)
    return items, [name for name, count in times.items() if count > 1]


def _read_checklist(sheet, type_name):
    prechecks_at, tests_at, header = _find_sections(sheet)
    stats_at, stat_rows = _find_stats(sheet)
    prechecks, repeated_prechecks = _section_items(sheet, prechecks_at + 1, tests_at, type_name, PRECHECKS)
    items, repeated_items = _section_items(sheet, tests_at + 1, stats_at, type_name, TESTS)
    if not items:  # 空的清單會被算成全部測完，所以一定要停下
        raise Unreadable("沒有任何項目" + sheet.hidden_note())
    return {
        "header_rows": {key: sheet.nums[i] for key, i in header.items()},
        "columns": _result_columns(sheet, header),
        "prechecks": prechecks,
        "items": items,
        "stats": {"rows": stat_rows},
        "duplicate_names": list(dict.fromkeys(repeated_prechecks + repeated_items)),
    }


def parse_checklist(capture, type_name):
    """全檢表分頁，回傳（內容, []）；跟規定的樣子不同時回傳（None, 全部的問題）。"""
    try:
        return _read_checklist(Sheet(capture), type_name), []
    except Unreadable as e:
        return None, list(e.args)


# ---- 遊戲商名稱 ----


def _is_ascii_word(char):
    return char.isascii() and char.isalnum()


def _name_pattern(name):
    """照字面比對名稱。頭尾是英數字時，旁邊不能緊接英數字：QX 不會換到 aqxb 中間的 qx。"""
    before = "(?<![A-Za-z0-9])" if _is_ascii_word(name[0]) else ""
    after = "(?![A-Za-z0-9])" if _is_ascii_word(name[-1]) else ""
    return before + re.escape(name) + after


def canonicalise(text, names):
    """把文字裡的遊戲商名稱換成 {遊戲商}，不分大小寫，回傳（換好的文字, {名稱: 換了幾處}）。

    全部名稱一次換完，換上去的 {遊戲商} 不會再被比對；同一個位置有兩個名稱符合時取長的。
    """
    names = sorted({name for name in names if name}, key=len, reverse=True)
    counts = dict.fromkeys(names, 0)
    if not names:
        return text, counts

    def replace(match):
        counts[names[match.lastindex - 1]] += 1
        return common.PLACEHOLDER

    pattern = "|".join(f"({_name_pattern(name)})" for name in names)
    return re.sub(pattern, replace, text, flags=re.IGNORECASE), counts


def near_misses(canonical_text, name):
    """名稱的其他寫法（中間有空格或符號、全形字、後面直接接別的字）還留在文字裡的有哪些。只列出，不換。"""
    name = unicodedata.normalize("NFKC", name)
    text = unicodedata.normalize("NFKC", canonical_text.replace(common.PLACEHOLDER, "\n"))
    pattern = r"[ \-_.]*".join(re.escape(char) for char in name)
    if len(name) < 4 and _is_ascii_word(name[0]):  # 名稱很短時，前面緊接英數字的多半是別的字
        pattern = "(?<![A-Za-z0-9])" + pattern
    return re.findall(pattern, text, flags=re.IGNORECASE)


# ---- test case ----


def _case_header(sheet):
    """第一列表頭：每一種欄位在第幾欄，以及其他欄（各站的結果欄）。"""
    if not sheet.rows:
        raise Unreadable("分頁是空的")
    columns, site_columns = dict.fromkeys(CASE_COLUMNS.values()), []
    for col in range(1, sheet.width + 1):
        label = sheet.text(0, col)
        key = CASE_COLUMNS.get(label)
        if key and columns[key] is None:
            columns[key] = col
        elif label and not key:
            site_columns.append({"col": col, "label": label})
    missing = [f"第一列表頭沒有「{label}」" for label in NEEDED_CASE_COLUMNS if columns[CASE_COLUMNS[label]] is None]
    if missing:
        raise Unreadable(*missing)
    return columns, site_columns


def _group_title(cells):
    """整列只是一個橫跨表格的群組標題時，回傳標題；不是就回傳 None。

    讀取腳本會把合併的儲存格每一格都填同樣的字，csv 則只有第一格有字；兩種都要認得。
    """
    filled = {text for text in cells.values() if text}
    title = cells["no"] or cells["main"]
    return title if title and len(filled) == 1 and not DIGITS.fullmatch(title) else None


def _numbered_rows(sheet, columns):
    """每一項 case 的（第幾列, 項次, 主測試項目, 次項目）。空白的主測試項目與次項目沿用上面那一列。"""
    found, problems, main, sub = [], [], "", ""
    for i in range(1, len(sheet.rows)):
        cells = {key: sheet.text(i, columns[key]) for key in CASE_TEXT_COLUMNS}
        title = _group_title(cells)
        if title:
            main, sub = title, ""
            continue
        same_group = not cells["main"] or cells["main"] == main
        main, sub = cells["main"] or main, cells["sub"] or (sub if same_group else "")
        if DIGITS.fullmatch(cells["no"]):
            found.append((i, int(cells["no"]), main, sub))
            if not cells["action"]:
                problems.append(f"第 {sheet.nums[i]} 列：測試內容空白")
        elif cells["action"] or cells["expected"]:
            problems.append(f"第 {sheet.nums[i]} 列：項次空白，但有測試內容或預期結果")
    numbers = [number for _, number, _, _ in found]
    if not numbers or numbers != list(range(1, len(numbers) + 1)):
        problems.append("項次要從 1 開始連續、不重複" + sheet.hidden_note())
    if problems:
        raise Unreadable(*problems)
    return found


def _read_cases(sheet, names):
    columns, site_columns = _case_header(sheet)
    replaced = {name: 0 for name in names if name}

    def without_name(text):
        text, counts = canonicalise(text, names)
        for name, count in counts.items():
            replaced[name] += count
        return text

    items, rows, values_seen = [], {}, []
    for i, number, main, sub in _numbered_rows(sheet, columns):
        path = [without_name(text) for text in (main, sub, sheet.text(i, columns["detail"]))]
        action, expected = (without_name(sheet.raw(i, columns[key]).strip()) for key in ("action", "expected"))
        links = (norm(link) for link in re.split(r"[、\n]", sheet.raw(i, columns["link"])))
        items.append({
            "id": f"case/{number}",
            "no": number,
            "path": path,
            "action": action,
            "expected": expected,
            "hash": common.sha256_text(common.canon(["case", number, [norm(text) for text in path], norm(action), norm(expected)])),
            "links": [link for link in links if link],
        })
        rows[f"case/{number}"] = sheet.nums[i]
        values_seen += [sheet.text(i, site["col"]) for site in site_columns]
    return {
        "columns": columns,
        "site_columns": site_columns,
        "values_seen": list(dict.fromkeys(value for value in values_seen if value)),
        "replaced": replaced,
        "rows": rows,
        "items": items,
    }


def parse_cases(capture, names):
    """test case 分頁，回傳（內容, []）；跟規定的樣子不同時回傳（None, 全部的問題）。names 是要換成 {遊戲商} 的名稱。"""
    try:
        return _read_cases(Sheet(capture), names), []
    except Unreadable as e:
        return None, list(e.args)
