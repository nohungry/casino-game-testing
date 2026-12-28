#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""sheet_parse.py — 把擷取檔的儲存格整理成清單項目。不是命令列程式，由 build_snapshot.py 使用。

  - parse_checklist()：全檢表分頁 → 事前確認、測試項目、各遊戲商的欄位、統計區。
  - parse_cases()：test case 分頁 → 各項 case；裡面的遊戲商名稱換成 {遊戲商}。
  - canonicalise()、near_misses()：換掉遊戲商名稱，以及找出寫法不同、沒有換的。

分頁的樣子跟規定不同時不猜，回傳全部的問題，由呼叫的程式停下。訊息裡的列號是試算表上的列號。
"""
import collections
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
BETWEEN_LETTERS = r"(?:[^\w\0]|_)*"  # 遊戲商名稱的另一種寫法，常常只差中間的空格或符號；\0 見 near_misses()


class Unreadable(Exception):
    """分頁的樣子跟規定不同。參數是給使用者看的說明，一個參數一條。"""


def repeated(texts):
    """出現不只一次的文字，以及各出現幾次。"""
    return [(text, times) for text, times in collections.Counter(texts).items() if times > 1]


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

    def lines(self, i, col):
        """這一格的文字，保留換行；去掉看不見的字元與頭尾空白。"""
        return common.ZERO_WIDTH.sub("", self.raw(i, col)).strip()

    def filled(self, i):
        """這一列有字的欄號。"""
        return [col for col, cell in enumerate(self.rows[i], 1) if norm(cell)]

    def is_blank(self, i):
        return not self.filled(i)

    def find(self, col, text, start=0):
        """從第 start 列起，第一個該欄是 text 的列；沒有是 None。"""
        return next((i for i in range(start, len(self.rows)) if self.text(i, col) == text), None)

    def hidden_note(self):
        """接在說明後面：有隱藏的列時列出列號，方便判斷是不是因為隱藏才缺。"""
        return f"（隱藏的列：第 {'、'.join(map(str, self.hidden_rows))} 列）" if self.hidden_rows else ""


# ---- 全檢表 ----


def _find_sections(sheet):
    """事前確認、測試內容兩個區段標題，以及四列表頭，各在第幾列。

    表頭上面可以有分頁的標題，中間可以有別的表頭（標籤在 B 欄）；但 A 欄有字的列是放錯位置的項目，不能不管。
    """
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
    if not problems:
        header_rows = set(header.values())
        problems = [f"第 {sheet.nums[i]} 列：在「{PRECHECKS}」上面，不屬於任何區段；是項目就移到區段標題下面"
                    for i in range(min(header_rows), prechecks) if i not in header_rows and sheet.text(i, 1)]
    if problems:
        raise Unreadable(*problems)
    return prechecks, tests, header


def _find_stats(sheet):
    """最後的統計區：從第幾列開始、到第幾列結束（不含），以及每個標籤的列號。"""
    end = len(sheet.rows)
    while end and sheet.is_blank(end - 1):
        end -= 1
    labels = [i for i in range(end) if not sheet.text(i, 1) and sheet.text(i, 2) in STAT_LABELS]
    below = [i for i in range(labels[-1] + 1, end) if not sheet.is_blank(i)] if labels else []
    if any(sheet.text(i, 1) or not sheet.text(i, 2) for i in below):  # 都只有 B 欄有字的話，是下面會說明的不認得的標籤
        raise Unreadable(f"統計區下面還有 {len(below)} 列內容，從第 {sheet.nums[below[0]]} 列開始；"
                         "是測試項目就移到統計區上面，不是就刪掉或移到別的分頁")
    start = end
    while start and not sheet.text(start - 1, 1) and sheet.text(start - 1, 2):
        start -= 1
    found = [(sheet.text(i, 2), sheet.nums[i]) for i in range(start, end)]
    rows = dict(found)
    problems = [f"第 {num} 列：統計區沒有「{label}」這個標籤" for label, num in found if label not in STAT_LABELS]
    problems += [f"最後的統計區缺少「{label}」" for label in VERDICT_LABELS.values() if label not in rows]
    problems += [f"統計區有 {times} 個「{label}」" for label, times in repeated(label for label, _ in found)]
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
            if not sheet.is_blank(i):
                problems.append(f"第 {sheet.nums[i]} 列：項目名稱空白")
            continue
        times[name] = nth = times.get(name, 0) + 1
        items.append({
            "id": f"{type_name}/{section}/{name}#{nth}",
            "row": sheet.nums[i],
            "name": name,
            "desc": sheet.lines(i, 2),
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

    全部名稱一次換完，換上去的 {遊戲商} 不會再被比對；同一個位置有兩個名稱符合時取長的，一樣長時取 names 裡前面的。
    """
    names = sorted(dict.fromkeys(name for name in names if name), key=len, reverse=True)
    counts = dict.fromkeys(names, 0)
    if not names:
        return text, counts

    def replace(match):
        counts[names[match.lastindex - 1]] += 1
        return common.PLACEHOLDER

    pattern = "|".join(f"({_name_pattern(name)})" for name in names)
    return re.sub(pattern, replace, text, flags=re.IGNORECASE), counts


def near_misses(canonical_text, name):
    """名稱的其他寫法（中間多了或少了空格、換行、任何符號，全形字，後面直接接別的字）還留在文字裡的有哪些。只列出，不換。"""
    marked = canonical_text.replace(common.PLACEHOLDER, "\0")  # 換過的地方用不會出現的字元隔開，兩邊的字不會接成名稱
    text, name = (unicodedata.normalize("NFKC", common.ZERO_WIDTH.sub("", t)) for t in (marked, name))
    letters = re.sub(BETWEEN_LETTERS, "", name) or name
    pattern = BETWEEN_LETTERS.join(re.escape(char) for char in letters)
    if len(letters) < 4 and _is_ascii_word(letters[0]):  # 名稱很短時，前面緊接英數字的多半是別的字
        pattern = "(?<![A-Za-z0-9])" + pattern
    return re.findall(pattern, text, flags=re.IGNORECASE)


# ---- test case ----


def _case_header(sheet):
    """第一列表頭：每一種欄位在第幾欄，以及其他欄（各站的結果欄）。

    結果欄都在「預期結果」右邊。左邊不認得的欄位要停下：當成結果欄的話，裡面寫的字就不見了。
    """
    if not sheet.rows:
        raise Unreadable("分頁是空的")
    labels = [sheet.text(0, col) for col in range(1, sheet.width + 1)]
    cells = {label: [common.a1(sheet.nums[0], col) for col, text in enumerate(labels, 1) if text == label] for label in CASE_COLUMNS}
    problems = [f"第一列表頭沒有「{label}」" for label in NEEDED_CASE_COLUMNS if not cells[label]]
    problems += [f"第一列表頭 {'、'.join(found)} 都是「{label}」；是合併的儲存格就取消合併，不是就改掉其中一個"
                 for label, found in cells.items() if len(found) > 1 and label != "備註"]  # 備註的內容用不到，重複也沒關係
    known = "「預期結果」左邊只能是：" + "、".join(label for label in CASE_COLUMNS if label != "預期結果")
    for col, label in enumerate(labels[:labels.index("預期結果")] if cells["預期結果"] else [], 1):
        what = f"「{label}」不是認得的欄位" if label else " 空白，但這一欄有字"
        if label not in CASE_COLUMNS and (label or any(sheet.text(i, col) for i in range(1, len(sheet.rows)))):
            problems.append(f"第一列表頭 {common.a1(sheet.nums[0], col)}{what}；{known}")
    if problems:
        raise Unreadable(*problems)
    columns = {key: labels.index(label) + 1 if label in labels else None for label, key in CASE_COLUMNS.items()}
    return columns, [{"col": col, "label": label} for col, label in enumerate(labels, 1) if label and label not in CASE_COLUMNS]


def _group_title(sheet, i, columns):
    """整列只是一個群組標題（只寫在一格，或橫跨相連的幾格）時，回傳標題；不是就回傳 None。

    讀取腳本會把合併的儲存格每一格都填同樣的字，csv 則只有第一格有字；兩種都要認得。
    同樣的字分在不相連的幾格，不是合併的標題，是沒有編號的 case。
    """
    title = sheet.text(i, columns["no"]) or sheet.text(i, columns["main"])
    if not title or DIGITS.fullmatch(title):
        return None
    filled = sheet.filled(i)
    connected = filled[-1] - filled[0] + 1 == len(filled)
    return title if connected and all(sheet.text(i, col) == title for col in filled) else None


def _numbered_rows(sheet, columns):
    """每一項 case 的（第幾列, 項次, 主測試項目, 次項目）。空白的主測試項目與次項目沿用上面那一列。

    除了空白列與群組標題，每一列都要有項次：不管是哪一欄有字，都不能當成沒有這一列。
    """
    found, problems, main, sub = [], [], "", ""
    for i in range(1, len(sheet.rows)):
        cells = {key: sheet.text(i, columns[key]) for key in CASE_TEXT_COLUMNS}
        title = _group_title(sheet, i, columns)
        if title:
            main, sub = title, ""
            continue
        same_group = not cells["main"] or cells["main"] == main
        main, sub = cells["main"] or main, cells["sub"] or (sub if same_group else "")
        if DIGITS.fullmatch(cells["no"]):
            found.append((i, int(cells["no"]), main, sub))
            if not cells["action"]:
                problems.append(f"第 {sheet.nums[i]} 列：測試內容空白")
        elif cells["no"]:
            problems.append(f"第 {sheet.nums[i]} 列：項次不是數字：{cells['no']}")
        elif not sheet.is_blank(i):
            where = "".join(f"「{sheet.text(0, col) or common.a1(sheet.nums[i], col)}」" for col in sheet.filled(i))
            problems.append(f"第 {sheet.nums[i]} 列：項次空白，但{where}有字；是一項 case 就補上項次；是標題就只留標題，其他格清空")
    wrong = next(((i, number, nth) for nth, (i, number, _, _) in enumerate(found, 1) if number != nth), None)
    if wrong:
        problems.append(f"第 {sheet.nums[wrong[0]]} 列：項次是 {wrong[1]}，應該是 {wrong[2]}{sheet.hidden_note()}")
    elif not found and not problems:
        problems.append("沒有任何一項 case" + sheet.hidden_note())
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
        action, expected = (without_name(sheet.lines(i, columns[key])) for key in ("action", "expected"))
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
