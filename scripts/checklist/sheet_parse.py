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
STATS, STAT_LABELS = "統計", ("已測試", *VERDICT_LABELS.values())
FIRST_RESULT_COLUMN = 3  # A 欄是項目名稱，B 欄是說明，C 欄起是各遊戲商的結果
PLATFORMS = ("PC", "MOBILE")  # 結果欄的「測試平台」只會是這兩種

CASE_COLUMNS = {"項次": "no", "主測試項目": "main", "次項目": "sub", "子項目": "detail", "測試內容": "action", "預期結果": "expected",
                "備註": "note", "對應全檢表": "link"}
NEEDED_CASE_COLUMNS = ("項次", "測試內容", "預期結果")
CASE_TEXT_COLUMNS = ("no", "main", "sub", "detail", "action", "expected")
NUMBER = re.compile(r"([0-9]+)(?:\.0*)?")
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
        self.from_csv = capture.get("source") == "csv"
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

    def merged_note(self):
        """接在「空白」後面：由 csv 讀入時，可能是合併的儲存格。瀏覽器讀的，合併的每一格都有字。"""
        return "；csv 裡合併的儲存格只有第一格有字，是合併的就取消合併，每一格都填上" if self.from_csv else ""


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
            problems.append(f"A 欄找不到「{title}」區段{sheet.hidden_note()}")
    header = {}
    for label, key in HEADER_LABELS.items():
        found = sheet.find(2, label)
        if found is None:  # A、B 欄合併、由 csv 讀入時，標籤只在 A 欄
            found = next((i for i in range(len(sheet.rows)) if sheet.text(i, 1) == label and not sheet.text(i, 2)), None)
        if found is None or (prechecks is not None and found > prechecks):
            problems.append(f"「{PRECHECKS}」上面的 B 欄找不到「{label}」{sheet.hidden_note()}")
        header[key] = found
    if not problems:
        header_rows = set(header.values())
        problems = [f"第 {sheet.nums[i]} 列：在「{PRECHECKS}」上面，不屬於任何區段；是項目就移到區段標題下面，是表頭就把文字放在 B 欄、A 欄空白"
                    for i in range(min(header_rows), prechecks) if i not in header_rows and sheet.text(i, 1)]
    if problems:
        raise Unreadable(*problems)
    return prechecks, tests, header


def _stat_label(sheet, i):
    """這一列寫在 B 欄的標籤；A 欄另外有字的列不屬於統計區，是 None。A、B 欄合併時，標籤可能兩欄都有，或只在 A 欄。"""
    name, label = sheet.text(i, 1), sheet.text(i, 2)
    if name in STAT_LABELS and label in ("", name):
        return name
    return label or None if not name else None


def _refuse_text_beside_stats(sheet, end):
    """統計區的 A 欄有字（例如直向合併的「統計」）的列，會被當成測試項目，或當成缺少標籤，所以停下。從最後一個認得的標籤往上看。"""
    is_label = lambda i: sheet.text(i, 2) in STAT_LABELS or _stat_label(sheet, i) in STAT_LABELS
    cells = []
    for i in range(max(filter(is_label, range(end)), default=-1), -1, -1):
        if not sheet.is_blank(i) and not is_label(i):
            break
        if sheet.text(i, 2) in STAT_LABELS and sheet.text(i, 1) not in ("", sheet.text(i, 2)):
            cells.insert(0, common.a1(sheet.nums[i], 1))
    if cells:
        raise Unreadable(f"{'、'.join(cells)} 有字，但同一列的 B 欄是統計區的標籤；統計區的 A 欄要空白，是合併的就先取消合併再清空")


def _find_stats(sheet):
    """最後的統計區：從第幾列開始，以及每個標籤的列號。中間可以有空白列，不能有別的內容。"""
    end = len(sheet.rows)
    while end and sheet.is_blank(end - 1):
        end -= 1
    _refuse_text_beside_stats(sheet, end)
    labels = [i for i in range(end) if _stat_label(sheet, i) in STAT_LABELS]
    below = [i for i in range(labels[-1] + 1, end) if not sheet.is_blank(i)] if labels else []
    if any(_stat_label(sheet, i) is None for i in below):  # 都只有 B 欄有字的話，是下面會說明的不認得的標籤
        raise Unreadable(f"統計區下面還有 {len(below)} 列內容，從第 {sheet.nums[below[0]]} 列開始；"
                         "是測試項目就移到統計區上面，不是就刪掉或移到別的分頁")
    start = end
    while start and (sheet.is_blank(start - 1) or _stat_label(sheet, start - 1)):
        start -= 1
    cut_off = max((i for i in labels if i < start), default=None)
    if cut_off is not None:  # A、B 欄合併時，不認得的標籤跟測試項目看起來一樣，上面的標籤也會變成項目
        other = next(i for i in range(cut_off + 1, start) if not sheet.is_blank(i))
        raise Unreadable(f"第 {sheet.nums[cut_off]} 列的「{_stat_label(sheet, cut_off)}」是統計區的標籤，下面第 {sheet.nums[other]} 列的「{sheet.text(other, 1)}」不是；"
                         "統計區要在最後，中間不能有別的內容：是測試項目就移到統計區上面，不是就刪掉那一列")
    found = [(_stat_label(sheet, i), sheet.nums[i]) for i in range(start, end) if not sheet.is_blank(i)]
    rows = dict(found)
    problems = [f"第 {num} 列：A 欄空白，B 欄的「{label}」也不是統計區的標籤；是測試項目就在 A 欄補上名稱，不是就刪掉這一列{sheet.merged_note()}"
                for label, num in found if label not in STAT_LABELS]
    problems += [f"最後的統計區缺少「{label}」{sheet.hidden_note()}" for label in VERDICT_LABELS.values() if label not in rows]
    problems += [f"統計區有 {times} 個「{label}」" for label, times in repeated(label for label, _ in found)]
    if {sheet.text(start - 1, col) for col in sheet.filled(start - 1)} == {STATS}:
        problems.append(f"第 {sheet.nums[start - 1]} 列：只有「{STATS}」，會被當成測試項目；是統計區的標題就刪掉這一列，是測試項目就在 B 欄寫說明")
    if problems:
        raise Unreadable(*problems)
    return start, rows


def _result_columns(sheet, header):
    """每一個結果欄是哪個站點、遊戲商、平台。

    合併的表頭在 csv 裡只有第一格有字，所以空白的站點、時間、遊戲商沿用左邊那一欄。
    平台不認得的不是結果欄：整欄寫備註、標題合併在四列表頭上的，每一格表頭都有字。
    """
    columns, left = [], {"site": "", "date": "", "provider": ""}
    for col in range(FIRST_RESULT_COLUMN, sheet.width + 1):
        own = {key: sheet.text(i, col) for key, i in header.items()}
        left = {key: own[key] or value for key, value in left.items()}
        if own["platform"].upper() in PLATFORMS:
            columns.append({"col": col, **left, "platform": own["platform"]})
    return columns


def _refuse_columns_without_header(sheet, columns, item_rows):
    """不是結果欄、但項目那幾列有字的欄：裡面的字不會進清單，所以停下。整列合併的標題每一格都是同樣的字，不算。"""
    problems = []
    for col in sorted(set(range(FIRST_RESULT_COLUMN, sheet.width + 1)) - {column["col"] for column in columns}):
        cell = next((common.a1(sheet.nums[i], col) for i in item_rows if sheet.text(i, col) not in ("", sheet.text(i, 1))), None)
        if cell:
            problems.append(f"{cell} 有字，但這一欄的「測試平台」不是 {' 或 '.join(PLATFORMS)}；是說明就移到 B 欄，是測試結果就補上遊戲商與平台，都不是就刪掉這一欄")
    if problems:
        raise Unreadable(*problems)


def _refuse_text_beside_titles(sheet, title_rows):
    """區段標題旁邊的字（例如整區都用直版測）不屬於任何一項，不會進清單，所以停下。"""
    problems = [f"{common.a1(sheet.nums[i], col)} 有字，但這一列是「{sheet.text(i, 1)}」的標題，不會讀進清單；寫到各項目的說明，用不到就刪掉"
                for i in title_rows for col in sheet.filled(i) if sheet.text(i, col) != sheet.text(i, 1)]
    if problems:
        raise Unreadable(*problems)


def _section_items(sheet, start, end, type_name, section):
    """一個區段的項目，以及名稱重複的有哪些。同名的項目用第幾次出現區分識別碼。"""
    items, times, problems = [], {}, []
    for i in range(start, end):
        name, desc = sheet.text(i, 1), sheet.text(i, 2)
        if not name:
            if not sheet.is_blank(i):
                problems.append(f"第 {sheet.nums[i]} 列：項目名稱空白{sheet.merged_note()}")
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
    _refuse_text_beside_titles(sheet, (prechecks_at, tests_at))
    columns = _result_columns(sheet, header)
    _refuse_columns_without_header(sheet, columns, [*range(prechecks_at + 1, tests_at), *range(tests_at + 1, stats_at)])
    return {
        "header_rows": {key: sheet.nums[i] for key, i in header.items()},
        "columns": columns,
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


def _number(text):
    """項次的數字；不是數字時是 None。全形數字、1. 與 1.0 都算。"""
    found = NUMBER.fullmatch(unicodedata.normalize("NFKC", text))
    return int(found[1]) if found else None


def _number_column(sheet, labels):
    """表頭沒有寫「項次」時，哪一欄是項次：最左邊認得的欄位再左邊，表頭空白、下面有編號的那一欄。沒有或不只一欄時是 None。"""
    known = next((col for col, label in enumerate(labels, 1) if label in CASE_COLUMNS), 1)
    found = [col for col in range(1, known) if not labels[col - 1]
             and any(_number(sheet.text(i, col)) is not None for i in range(1, len(sheet.rows)))]
    return found[0] if len(found) == 1 else None


def _case_header(sheet):
    """第一列表頭：每一種欄位在第幾欄，以及其他欄（各站的結果欄）。

    結果欄都在「預期結果」右邊，而且要有表頭。左邊不認得的欄位、沒有表頭卻有字的欄要停下：不然裡面寫的字就不見了。
    """
    if not sheet.rows:
        raise Unreadable("分頁是空的")
    labels = [sheet.text(0, col) for col in range(1, sheet.width + 1)]
    if "項次" not in labels and _number_column(sheet, labels):
        labels[_number_column(sheet, labels) - 1] = "項次"
    columns = {key: labels.index(label) + 1 if label in labels else None for label, key in CASE_COLUMNS.items()}
    cells = {label: [common.a1(sheet.nums[0], col) for col, text in enumerate(labels, 1) if text == label] for label in CASE_COLUMNS}
    problems = [f"第一列表頭沒有「{label}」" for label in NEEDED_CASE_COLUMNS if not cells[label]]
    problems += [f"第一列表頭 {'、'.join(found)} 都是「{label}」；是合併的儲存格就取消合併，不是就改掉其中一個"
                 for label, found in cells.items() if len(found) > 1 and label != "備註"]  # 備註的內容用不到，重複也沒關係
    known = "「預期結果」左邊只能是：" + "、".join(label for label in CASE_COLUMNS if label != "預期結果")
    for col, label in enumerate(labels, 1):
        what_to_do = known if columns["expected"] and col < columns["expected"] else "補上表頭，是合併的儲存格就取消合併"
        if label and label not in CASE_COLUMNS and what_to_do == known:
            problems.append(f"第一列表頭 {common.a1(sheet.nums[0], col)}「{label}」不是認得的欄位；{known}")
        written = next((i for i in range(1, len(sheet.rows)) if sheet.text(i, col) and not _group_title(sheet, i, columns)), None)
        if not label and written is not None:
            problems.append(f"第一列表頭 {common.a1(sheet.nums[0], col)} 空白，但 {common.a1(sheet.nums[written], col)} 有字；{what_to_do}")
    if problems:
        raise Unreadable(*problems)
    return columns, [{"col": col, "label": label} for col, label in enumerate(labels, 1) if label and label not in CASE_COLUMNS]


def _group_title(sheet, i, columns):
    """整列只是一個群組標題（只寫在一格，或橫跨相連的幾格）時，回傳標題；不是就回傳 None。

    讀取腳本會把合併的儲存格每一格都填同樣的字，csv 則只有第一格有字；兩種都要認得。
    同樣的字分在不相連的幾格，不是合併的標題，是沒有編號的 case。
    """
    title = sheet.text(i, columns["no"]) or sheet.text(i, columns["main"])
    if not title or _number(title) is not None:
        return None
    filled = sheet.filled(i)
    connected = filled[-1] - filled[0] + 1 == len(filled)
    return title if connected and all(sheet.text(i, col) == title for col in filled) else None


def _is_covered_by_merges(sheet, i, columns):
    """這一列是不是上面的合併儲存格多蓋住的空白列：有字的每一格都跟上一列相同，而且只有主測試項目、次項目、子項目有字，或整列只是一個標題。

    只有瀏覽器讀的才會這樣；csv 裡合併的只有第一格有字，蓋住的列是空白的。
    別欄有字的不算：最後一項的文字被清掉、只剩結果時，看起來也是這樣。
    """
    filled = sheet.filled(i)
    if sheet.from_csv or not filled or any(sheet.text(i, col) != sheet.text(i - 1, col) for col in filled):
        return False
    groups = {columns[key] for key in ("main", "sub", "detail")}
    return groups.issuperset(filled) or _group_title(sheet, i, columns) is not None


def _numbered_rows(sheet, columns):
    """（每一項 case 的 [第幾列, 項次, 路徑], 群組標題）。路徑是主測試項目、次項目、子項目，前面兩個空白時沿用上面那一列。

    群組標題常常是整組的條件（例如維護中），所以加在下面每一項的路徑前面，到下一個標題為止；
    沒有寫主測試項目的，標題就是它的主測試項目。
    除了空白列與群組標題，每一列都要有項次：不管是哪一欄有字，都不能當成沒有這一列。
    寫在一格裡的 case 看起來跟標題一樣，所以下面沒有 case 的標題、數字開頭的標題都停下，
    其他的標題連同下面的項次（cases）都回傳，列在確認畫面。合併的儲存格多蓋住的空白列也列出來（cases 是空的）。
    """
    found, titles, problems = [], [], []
    group = {"title": "", "cases": []}  # 現在的群組標題；第一個標題之前是空的
    main = sub = ""
    unused = False  # 現在的標題下面還沒有任何一列
    inherits = False  # 現在的標題下面，已經有哪一項寫了主測試項目、次項目或子項目

    def refuse_unused():
        if unused:
            problems.append(f"第 {group['row']} 列：只有「{group['title']}」，下面沒有 case；是一項 case 就補上項次與其他欄，不是就刪掉這一列")

    for i in range(1, len(sheet.rows)):
        cells = {key: sheet.text(i, columns[key]) for key in CASE_TEXT_COLUMNS}
        if _is_covered_by_merges(sheet, i, columns):
            titles.append({"row": sheet.nums[i], "title": "／".join(dict.fromkeys(sheet.text(i, col) for col in sheet.filled(i))), "cases": []})
            continue
        title = _group_title(sheet, i, columns)
        if title and title[0].isdigit():
            problems.append(f"第 {sheet.nums[i]} 列：「{title}」開頭是數字；是一項 case 就把項次與內容分開填，是標題就去掉前面的數字")
            unused = False
            continue
        if title:
            titles.append({"row": sheet.nums[i], "title": title, "cases": []})
            refuse_unused()
            group, main, sub, unused, inherits = titles[-1], title, "", True, False
            continue
        if not sheet.is_blank(i):
            unused = False
        same_group = not cells["main"] or cells["main"] == main
        main, sub = cells["main"] or main, cells["sub"] or (sub if same_group else "")
        number = _number(cells["no"])
        if number is not None:
            found.append((i, number, [*([group["title"]] if group["title"] not in ("", main) else []), main, sub, cells["detail"]]))
            group["cases"].append(number)
            blank = [words for key, words in (("action", "測試內容"), ("expected", "預期結果")) if not cells[key]]
            named = bool(cells["main"] or cells["sub"] or cells["detail"])
            if sheet.from_csv and inherits and not named:
                blank.append("主測試項目、次項目、子項目都")
            inherits = inherits or named
            problems += [f"第 {sheet.nums[i]} 列：{words}空白{sheet.merged_note()}" for words in blank]
        elif cells["no"]:
            problems.append(f"第 {sheet.nums[i]} 列：項次不是數字：{cells['no']}")
        elif not sheet.is_blank(i):
            where = "".join(f"「{sheet.text(0, col) or common.a1(sheet.nums[i], col)}」" for col in sheet.filled(i))
            merged = "" if sheet.from_csv else "；在表單上是空白列的話，是合併的儲存格蓋到，刪掉這一列"
            problems.append(f"第 {sheet.nums[i]} 列：項次空白，但{where}有字；是一項 case 就補上項次；是標題就只留標題，其他格清空{merged}")
    refuse_unused()
    wrong = next(((i, number, nth) for nth, (i, number, _) in enumerate(found, 1) if number != nth), None)
    if wrong:
        problems.append(f"第 {sheet.nums[wrong[0]]} 列：項次是 {wrong[1]}，應該是 {wrong[2]}{sheet.hidden_note()}")
    elif not found and not problems:
        problems.append("沒有任何一項 case" + sheet.hidden_note())
    if problems:
        raise Unreadable(*problems)
    return found, titles


def _read_cases(sheet, names):
    columns, site_columns = _case_header(sheet)
    replaced = {name: 0 for name in names if name}

    def without_name(text):
        text, counts = canonicalise(text, names)
        for name, count in counts.items():
            replaced[name] += count
        return text

    items, rows, values_seen, times = [], {}, [], collections.Counter()
    numbered, titles = _numbered_rows(sheet, columns)
    for i, number, path in numbered:
        path = [without_name(text) for text in path]
        action, expected = (without_name(sheet.lines(i, columns[key])) for key in ("action", "expected"))
        links = (norm(link) for link in re.split(r"[、\n]", sheet.raw(i, columns["link"])))
        content = common.canon([[norm(text) for text in path], norm(action), norm(expected)])
        times[content] += 1
        items.append({
            "id": f"case/{number}",
            "no": number,
            "path": path,
            "action": action,
            "expected": expected,
            # 不含項次：中間刪掉一項、後面的往前遞補時，內容沒變的就還是同一項，確認過的測法與決定可以沿用。內容完全相同的用第幾次出現區分
            "hash": common.sha256_text(common.canon(["case", times[content], content])),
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
        "group_titles": [{**title, "title": canonicalise(title["title"], names)[0]} for title in titles],
        "items": items,
    }


def parse_cases(capture, names):
    """test case 分頁，回傳（內容, []）；跟規定的樣子不同時回傳（None, 全部的問題）。names 是要換成 {遊戲商} 的名稱。"""
    try:
        return _read_cases(Sheet(capture), names), []
    except Unreadable as e:
        return None, list(e.args)
