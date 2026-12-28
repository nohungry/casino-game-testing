#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""config.py — 讀清單測試的設定檔（.env），檢查後印出有效設定。

用法：
  python3 scripts/checklist/config.py --env .env [--out <檔案>]

設定檔放在本機，不進 repo；範本是 .env.example。AI 不直接開設定檔，只看這支程式印出的結果。

規則：
  - 檔名只能是 .env 或 .env.<名稱>，不接受 .env.example。
  - 一行一個 KEY=value，值是第一個 = 之後到行尾的全部內容；整行以 # 開頭才是註解，值的後面不能加註解（試算表連結本身有 #）。
  - REQUIRED_KEYS 的每個鍵都要填，而且只寫一次；沒有就填 none。缺鍵與空白都是錯誤，這樣分得出「刻意不填」與「忘了填」。
  - 前台、後台主機名必須帶測試環境標記，不會把正式站當成測試站。網域的結尾（例如 .dev、.qa）不算標記，
    xn-- 開頭的那一段（中文網域的編碼）裡剛好有的字也不算。
  - 其他內容忽略，不印出。填錯的值也不印在訊息裡（可能誤貼了密碼），只說哪個鍵、要怎麼填。
  - 所有問題一次列出。

最後一行輸出有效設定（JSON，含 "ok": true）；--out 把同一份內容另外寫成檔案，檔名不能是 .env 開頭，以免蓋掉設定檔。
退出碼：0 成功；2 設定檔有問題（沒有寫入任何東西）。
"""
import os
import re
import sys

import common

REQUIRED_KEYS = ("SITE_LABEL", "SITE_FRONT_HOST", "SITE_ADMIN_HOST", "TEMPLATE_BOOK", "TEMPLATE_CASES", "TEMPLATE_CASES_TYPES",
                 "TEMPLATE_CASES_NAME", "TEMPLATE_BUGLIST", "BUG_IMAGE_FOLDER", "TEST_ACCOUNTS")
# 可以填 none 的鍵；TEMPLATE_CASES_TYPES 只有在 TEMPLATE_CASES 也是 none 時才可以，見 check_none
NONE_ALLOWED = ("TEMPLATE_CASES", "TEMPLATE_CASES_TYPES", "TEMPLATE_CASES_NAME", "TEMPLATE_BUGLIST", "BUG_IMAGE_FOLDER", "TEST_ACCOUNTS")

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
    "SITE_LABEL": parse_text,
    "SITE_FRONT_HOST": parse_host,
    "SITE_ADMIN_HOST": parse_host,
    "TEMPLATE_BOOK": parse_book,
    "TEMPLATE_CASES": parse_tab,
    "TEMPLATE_CASES_TYPES": parse_types,
    "TEMPLATE_CASES_NAME": parse_text,
    "TEMPLATE_BUGLIST": parse_tab,
    "BUG_IMAGE_FOLDER": parse_folder,
    "TEST_ACCOUNTS": parse_accounts,
}


def read_pairs(path):
    """設定檔裡 REQUIRED_KEYS 的每個（鍵, 填的文字），依出現的順序。註解、空白行、別的鍵都不收進來。"""
    with open(path, encoding="utf-8-sig") as f:
        lines = [line.partition("=") for line in f]
    return [(key.strip(), value.strip()) for key, _, value in lines if key.strip() in REQUIRED_KEYS]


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


def content_hash(config):
    """有效設定的雜湊，不含 ok 與 sha256 兩個鍵。之後的程式重算它，就知道設定檔有沒有被改過。"""
    return common.sha256_text(common.canon_sorted({k: v for k, v in config.items() if k not in ("ok", "sha256")}))


def build_config(env_file, values):
    """由各個鍵的有效值組成有效設定。"""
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
        "bug_image_folder": values["BUG_IMAGE_FOLDER"],
        "test_accounts": values["TEST_ACCOUNTS"],
    }
    config["sha256"] = content_hash(config)
    return config


def load(env_path):
    """讀設定檔並檢查，回傳（有效設定, []）；有問題時回傳（None, 全部的問題）。檔案讀不到也算問題，不丟例外。"""
    name = os.path.basename(env_path)
    if not ENV_NAME.fullmatch(name) or name.lower() == ".env.example":  # Windows 的檔名不分大小寫
        return None, ["設定檔的檔名只能是 .env 或 .env.<名稱>，不能用 .env.example"]
    try:
        pairs = read_pairs(env_path)
    except FileNotFoundError:
        return None, [f"找不到設定檔 {env_path}；第一次使用時把 .env.example 複製成 .env 再填"]
    except UnicodeDecodeError:
        return None, [f"設定檔 {env_path} 不是 UTF-8 編碼，請另存成 UTF-8"]
    except OSError as e:
        return None, [f"讀不到設定檔 {env_path}：{e.strerror}"]
    values, problems = {}, []
    for key in REQUIRED_KEYS:
        try:
            values[key] = effective_value(key, pairs)
        except ValueError as e:
            problems.append(f"{key}：{e}")
    return (None, problems) if problems else (build_config(name, values), [])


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
