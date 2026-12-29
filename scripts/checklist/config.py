#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""config.py — 讀清單測試的設定檔，檢查後印出有效設定。

用法：
  python3 scripts/checklist/config.py --env <設定檔> [--out <檔案>]

設定檔放在本機，不進 repo：.env 放公版（TEMPLATE_KEYS），每一站一個 .env.<站點>，放站點的資料（SITE_KEYS）。
由 sites.py 寫入，測試人員不用自己編輯；AI 不直接開設定檔，只看程式印出的結果。
公版另外有一份預設值，跟著工具進 repo：scripts/checklist/default-templates.env，格式跟設定檔相同，只用裡面公版的五個鍵。
新電腦沒有 .env 時就用它，不用問測試人員。沒有這個檔也可以，這時跟以前一樣：缺的鍵就是沒有填。

規則：
  - 檔名只能是 .env 或 .env.<名稱>，不接受 .env.example。
  - 公版的鍵一個一個找，照這個順序：.env.<名稱> 自己寫的 → 同一個資料夾的 .env 有填的 → 預設檔有填的。
    .env 與預設檔裡空白的不算有填，往下一個找；.env.<名稱> 自己寫了卻空白的不往下找，是填錯。
    預設檔的值跟設定檔的值用同一套檢查；不對的時候，說明會寫明「用的是預設檔 … 的值」，沒有寫的就是設定檔填的。
    預設檔的位置從設定檔的資料夾算起；設定檔在 repo 根目錄，所以就是 repo 裡的那一個。
  - 站點的資料一定要寫在自己的檔案裡，少寫就停下，不會用到別站的，也不從預設檔拿。
  - 一行一個 KEY=value，值是第一個 = 之後到行尾的全部內容；整行以 # 開頭才是註解，值的後面不能加註解（試算表連結本身有 #）。
  - 每個鍵都要填，而且只寫一次；沒有就填 none。缺鍵與空白都是錯誤，這樣分得出「刻意不填」與「忘了填」。
    公版的鍵是上面三個地方都沒有填才算缺。預設檔有填、這台電腦不要用的 case 或 Buglist 公版，在 .env 填 none。
  - 站點名稱會用在資料夾與檔案的名稱，不能有檔名不能用的字。
  - 前台、後台主機名必須帶測試環境標記，不會把正式站當成測試站。網域的結尾（例如 .dev、.qa）不算標記，
    xn-- 開頭的那一段（中文網域的編碼）裡剛好有的字也不算。
  - 其他內容忽略，不印出。填錯的值也不印在訊息裡（可能誤貼了密碼），只說哪個鍵、要怎麼填。
  - 所有問題一次列出。

放 Bug 截圖的雲端資料夾不在設定檔裡，每次測試用 session_init.py --images 給，所以這裡印的 bug_image_folder 都是 null。

最後一行輸出有效設定（JSON，含 "ok": true）；--out 把同一份內容另外寫成檔案，檔名不能是 .env 開頭，以免蓋掉設定檔。
退出碼：0 成功；2 設定檔有問題（沒有寫入任何東西）。
"""
import os
import re
import sys

import common
from common import Refused

SITE_KEYS = ("SITE_LABEL", "SITE_FRONT_HOST", "SITE_ADMIN_HOST", "TEST_ACCOUNTS")
TEMPLATE_KEYS = ("TEMPLATE_BOOK", "TEMPLATE_CASES", "TEMPLATE_CASES_TYPES", "TEMPLATE_CASES_NAME", "TEMPLATE_BUGLIST")
REQUIRED_KEYS = SITE_KEYS + TEMPLATE_KEYS
# 可以填 none 的鍵；TEMPLATE_CASES_TYPES 只有在 TEMPLATE_CASES 也是 none 時才可以，見 check_none
NONE_ALLOWED = ("TEMPLATE_CASES", "TEMPLATE_CASES_TYPES", "TEMPLATE_CASES_NAME", "TEMPLATE_BUGLIST", "TEST_ACCOUNTS")
SHARED = ".env"  # 放公版的設定檔
DEFAULTS = "scripts/checklist/default-templates.env"  # 公版的預設值，進 repo；位置從設定檔的資料夾（repo 根目錄）算起

ENV_NAME = re.compile(r"\.env(\..+)?")
HOST = re.compile(r"[a-z0-9]([a-z0-9-]*[a-z0-9])?(\.[a-z0-9]([a-z0-9-]*[a-z0-9])?)+")
TEST_MARKER = re.compile(r"(dev|stage|stg|test|uat|qa)\d*")
SHEETS = "https://docs.google.com/spreadsheets/d/"
# u/<數字>/ 是同時登入幾個 Google 帳號時的寫法。d/e/… 是「發布到網路」的連結，裡面不是試算表編號
SHEET_LINK = re.compile(r"https://docs\.google\.com/spreadsheets/(?:u/[0-9]+/)?d/(?!e/)([A-Za-z0-9_-]+)/(\S*)")
GID = re.compile(r"(?<=[?&#])gid=([0-9]+)(?=[&#]|$)")
DRIVE = "https://drive.google.com/drive/"
FOLDER_LINK = re.compile(re.escape(DRIVE) + r"(?:u/[0-9]+/)?folders/([A-Za-z0-9_-]+)(?:\?\S*)?")
ACCOUNT = re.compile(r"[A-Za-z0-9_.-]+")

SHEET_FORM = SHEETS + "<編號>/edit"  # 印在說明裡的連結樣子
WHICH_LINK = "用編輯頁面網址列上的，不是「發布到網路」的"
OTHER_COMMAND = "模擬正式環境請用 /test-game-brand run"
WRITTEN_BY = "設定檔用 sites.py 寫：站點用 add，公版用 templates；要換掉原本填的，加 --replace"
FROM_DEFAULTS = f"用的是預設檔 {DEFAULTS} 的值；"  # 加在說明的前面：不對的值不在設定檔裡


def sheet_link(text, need_gid=False):
    """試算表連結裡的 {"book_id", "gid"}；網址沒有 gid 時 gid 是 None。不是試算表連結，或需要 gid 卻沒有，回傳 None。"""
    m = SHEET_LINK.fullmatch(text.strip())
    gids = GID.findall(m[2]) if m else []
    if not m or (need_gid and not gids):
        return None
    return {"book_id": m[1], "gid": gids[-1] if gids else None}  # 同時有 ?gid= 與 #gid= 時取 # 後面的


# 以下每個 parse_ 函式把一個鍵填的文字變成有效值；不合規定就丟 ValueError，內容是給使用者看的說明，不含原本填的值。

def parse_text(text):
    return text


def parse_label(text):
    if common.safe_name(text) != text or common.norm(text) != text or text.endswith(".") or not is_settings_file(f".env.{text}"):
        raise ValueError('會用在資料夾與檔案的名稱：不能有 / \\ : * ? " < > |、看不見的字元、連續的空白，最後一個字不能是點，也不能叫 example')
    return text


def has_test_marker(host):
    """最後一段不看：.dev、.qa 這些網域結尾任何網站都能申請，不代表是測試站。"""
    labels = [label for label in host.split(".")[:-1] if not label.startswith("xn--")]
    return any(TEST_MARKER.fullmatch(part) for label in labels for part in label.split("-"))


def parse_host(text):
    host = text.lower()
    if not HOST.fullmatch(host):
        raise ValueError(f"只填完整的主機名，不含 https://、通訊埠、路徑、萬用字元；{OTHER_COMMAND}")
    if not has_test_marker(host):
        raise ValueError("主機名以「.」或「-」分開後，除了最後的網域結尾，要有一段是測試環境標記（dev、stage、stg、test、uat、qa，後面可接數字）；"
                         + OTHER_COMMAND)
    return host


def parse_book(text):
    link = sheet_link(text)
    if not link:
        raise ValueError(f"要填整本試算表的連結，{WHICH_LINK}：{SHEET_FORM}")
    return {"id": link["book_id"]}


def parse_tab(text):
    link = sheet_link(text, need_gid=True)
    if not link:
        raise ValueError(f"要填那一個分頁的連結，網址裡要有 gid，{WHICH_LINK}：{SHEET_FORM}#gid=<數字>；沒有就填 none")
    return link


def parse_folder(text):
    m = FOLDER_LINK.fullmatch(text)
    if not m:
        raise ValueError(f"要填雲端資料夾的連結：{DRIVE}folders/<編號>；沒有就填 none")
    return {"id": m[1]}


def split_items(text):
    return [item.strip() for item in text.split(",")]


def parse_types(text):
    types = split_items(text)
    if any(t not in common.TYPES for t in types):
        raise ValueError(f"只能填這些類型，用半形逗號分開：{'、'.join(common.TYPES)}")
    return types


def parse_accounts(text):
    accounts = split_items(text)
    if not all(ACCOUNT.fullmatch(name) and name.lower() != "none" for name in accounts):
        raise ValueError("帳號用半形逗號分開，每個帳號只能有英文字母、數字、底線、點、連字號；不改任何設定就填 none")
    return accounts


PARSERS = {
    "SITE_LABEL": parse_label,
    "SITE_FRONT_HOST": parse_host,
    "SITE_ADMIN_HOST": parse_host,
    "TEMPLATE_BOOK": parse_book,
    "TEMPLATE_CASES": parse_tab,
    "TEMPLATE_CASES_TYPES": parse_types,
    "TEMPLATE_CASES_NAME": parse_text,
    "TEMPLATE_BUGLIST": parse_tab,
    "TEST_ACCOUNTS": parse_accounts,
}


def is_settings_file(name):
    return ENV_NAME.fullmatch(name) is not None and name.lower() != ".env.example"  # Windows 的檔名不分大小寫


def read_lines(path):
    """設定檔的每一行，不含換行。讀不到就丟 Refused。"""
    try:
        with open(path, encoding="utf-8-sig") as f:
            return f.read().split("\n")
    except FileNotFoundError:
        raise Refused(f"找不到設定檔 {path}；用 sites.py list 看有哪些站點，沒有的用 sites.py add 寫進去") from None
    except UnicodeDecodeError:
        raise Refused(f"設定檔 {path} 不是 UTF-8 編碼，請另存成 UTF-8") from None
    except OSError as e:
        raise Refused(f"讀不到設定檔 {path}：{e.strerror}") from None


def key_of(line):
    """這一行填的是哪一個鍵；註解、空白行、別的鍵都是 None。"""
    key = line.partition("=")[0].strip()
    return key if key in REQUIRED_KEYS else None


def pairs_in(lines):
    """每一行填的（鍵, 文字），依出現的順序。"""
    return [(key_of(line), line.partition("=")[2].strip()) for line in lines if key_of(line)]


def written_in(path):
    """一個檔案自己寫的（鍵, 文字）；檔案不存在是空的，讀不到就丟 Refused。"""
    return pairs_in(read_lines(path)) if os.path.exists(path) else []


def defaults_in(folder):
    """預設檔寫的（鍵, 文字）；沒有預設檔是空的。folder 是設定檔的資料夾。"""
    return written_in(os.path.join(folder, *DEFAULTS.split("/")))


def shared_templates(folder, keys=TEMPLATE_KEYS, shared=None):
    """keys 這幾個公版的鍵用的（鍵, 文字），以及其中哪幾個用的是預設檔的。folder 是設定檔的資料夾。

    一個鍵一個鍵找：.env 有填就用 .env 的，沒填才用預設檔的；有一行不是空白才算有填。
    兩邊都沒填的，留著寫了卻空白的那幾行（先看 .env），檢查時才說得出是空白的。
    預設檔在 .env 沒有填齊時才讀：用不到的時候，它讀不出來也沒關係。shared 是已經讀好的 .env，沒給就在這裡讀。
    """
    if shared is None:
        shared = written_in(os.path.join(folder, SHARED))
    texts = lambda pairs, key: [text for each, text in pairs if each == key]
    defaults = [] if all(any(texts(shared, key)) for key in keys) else defaults_in(folder)
    pairs, defaulted = [], []
    for key in keys:
        mine, theirs = texts(shared, key), texts(defaults, key)
        if any(mine) or not theirs or (mine and not any(theirs)):  # .env 有填；預設檔沒有寫；兩邊都只有空白
            pairs += [(key, text) for text in mine]
        else:
            pairs += [(key, text) for text in theirs]
            defaulted.append(key)
    return pairs, defaulted


def read_sources(path):
    """一個設定檔用到的（鍵, 文字），以及其中哪幾個公版的鍵用的是預設檔的值。

    .env.<名稱> 自己寫的公版就用自己的，空白也算有寫；沒有寫的，還有 .env 自己的公版，照 shared_templates() 找。
    站點的鍵只用自己寫的，不從別的檔案拿，見檔頭。
    """
    own = pairs_in(read_lines(path))
    is_shared = os.path.basename(path).lower() == SHARED
    missing = [key for key in TEMPLATE_KEYS if is_shared or key not in dict(own)]
    if not missing:
        return own, []
    found, defaulted = shared_templates(os.path.dirname(path), missing, own if is_shared else None)
    return [pair for pair in own if pair[0] not in missing] + found, defaulted


def read_pairs(path):
    """一個設定檔用到的（鍵, 文字），見 read_sources()。"""
    return read_sources(path)[0]


def filled_text(key, pairs):
    """一個鍵填的文字；缺鍵、空白、寫了不只一次、none 的大小寫不對，都丟 ValueError。"""
    found = [value for k, value in pairs if k == key]
    needs_types = key == "TEMPLATE_CASES_TYPES" and dict(pairs).get("TEMPLATE_CASES") != "none"
    hint = "；沒有就填 none" if key in NONE_ALLOWED and not needs_types else ""
    if not found:
        raise ValueError("檔案裡沒有這個鍵" + hint)
    if len(found) > 1:
        raise ValueError("寫了不只一次，看不出要用哪一個；一個檔只放一個站點")
    if not found[0]:
        raise ValueError("是空白的" + hint)
    if found[0] != "none" and found[0].lower() == "none":
        raise ValueError("none 要全部小寫")
    return found[0]


def check_none(key, text, cases):
    """none 能不能填在這個鍵，不能就丟 ValueError。cases 是 TEMPLATE_CASES 填的文字。主機名填 none 由 parse_host 擋下。"""
    if text == "none" and key not in NONE_ALLOWED and PARSERS[key] is not parse_host:
        raise ValueError("不能填 none")
    if cases == "none" and key in ("TEMPLATE_CASES_TYPES", "TEMPLATE_CASES_NAME") and text != "none":
        raise ValueError("TEMPLATE_CASES 填 none 時，這裡也要填 none")
    if cases not in (None, "", "none") and key == "TEMPLATE_CASES_TYPES" and text == "none":
        raise ValueError("TEMPLATE_CASES 有填連結時，要填它適用的類型，不能填 none")


def effective_value(key, pairs):
    """一個鍵的有效值；none 是 None。不合規定就丟 ValueError。"""
    text = filled_text(key, pairs)
    check_none(key, text, dict(pairs).get("TEMPLATE_CASES"))
    return None if text == "none" and key in NONE_ALLOWED else PARSERS[key](text)


def check(keys, pairs, defaulted=()):
    """keys 各鍵的有效值，回傳（{鍵: 值}, 全部的問題）；有問題的鍵不在裡面。

    defaulted 是用預設檔的值的鍵（read_sources() 的第二項）：這幾個鍵有問題時，說明寫明值是預設檔的。
    """
    values, problems = {}, []
    for key in keys:
        try:
            values[key] = effective_value(key, pairs)
        except ValueError as e:
            problems.append(f"{key}：{FROM_DEFAULTS if key in defaulted else ''}{e}")
    return values, problems


def content_hash(config):
    """有效設定的雜湊，不含 ok 與 sha256 兩個鍵。之後的程式重算它，就知道設定檔有沒有被改過。"""
    return common.sha256_text(common.canon_sorted({k: v for k, v in config.items() if k not in ("ok", "sha256")}))


def build_config(env_file, values, images):
    """由各個鍵的有效值組成有效設定。images 是放 Bug 截圖的雲端資料夾。"""
    cases = values["TEMPLATE_CASES"]
    if cases:
        cases = {**cases, "types": values["TEMPLATE_CASES_TYPES"], "name": values["TEMPLATE_CASES_NAME"]}
    config = {
        "ok": True,
        "env_file": env_file,
        "site": {"label": values["SITE_LABEL"], "front_host": values["SITE_FRONT_HOST"], "admin_host": values["SITE_ADMIN_HOST"]},
        "template_book": values["TEMPLATE_BOOK"],
        "template_cases": cases,
        "template_buglist": values["TEMPLATE_BUGLIST"],
        "bug_image_folder": images,
        "test_accounts": values["TEST_ACCOUNTS"],
    }
    config["sha256"] = content_hash(config)
    return config


def same_label(one, other):
    """兩個站點名稱是不是同一站；只差大小寫的，Windows 上是同一個檔案與資料夾。"""
    return one.lower() == other.lower()


def shared_hosts(one, other):
    """兩站相同的主機名，不分前台後台。one、other 是有 front_host 與 admin_host 的物件。"""
    return sorted({one["front_host"], one["admin_host"]} & {other["front_host"], other["admin_host"]})


def load(env_path, images=None):
    """讀設定檔並檢查，回傳（有效設定, []）；有問題時回傳（None, 全部的問題）。檔案讀不到也算問題，不丟例外。

    images 是這次放 Bug 截圖的雲端資料夾：parse_folder() 的結果，沒有是 None。
    """
    name = os.path.basename(env_path)
    if not is_settings_file(name):
        return None, ["設定檔的檔名只能是 .env 或 .env.<名稱>，不能用 .env.example"]
    try:
        values, problems = check(REQUIRED_KEYS, *read_sources(env_path))
    except Refused as e:
        return None, list(e.args)
    return (None, problems) if problems else (build_config(name, values, images), [])


def main(argv=None):
    common.setup_io()
    ap = common.ArgParser(description=__doc__.split("\n")[0])
    ap.add_argument("--env", required=True, help="設定檔的位置，檔名是 .env 或 .env.<名稱>")
    ap.add_argument("--out", default=None, help="把有效設定另外寫成這個 JSON 檔")
    a = ap.parse_args(argv)
    if a.out and os.path.basename(a.out).lower().startswith(".env"):
        return common.fail([f"--out：{a.out} 是設定檔用的檔名，請換一個，以免蓋掉設定檔"])
    config, problems = load(a.env)
    if problems:
        print(WRITTEN_BY, file=sys.stderr)
        return common.fail(problems)
    if a.out:
        try:
            common.write_json_atomic(a.out, config)
        except OSError as e:
            return common.fail([f"--out：寫不進 {a.out}（{e.strerror}）"])
    common.emit(config)
    return common.EXIT_OK


if __name__ == "__main__":
    sys.exit(main())
