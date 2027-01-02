#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""sites.py — 讀寫這台電腦的設定檔：測過哪幾站、公版是哪幾份。

用法：
  python3 scripts/checklist/sites.py list
  python3 scripts/checklist/sites.py add --label <站點名稱> --front <網址或主機名> --admin <網址或主機名> --accounts <帳號,帳號>|none [--replace]
  python3 scripts/checklist/sites.py templates --book <試算表連結> --cases <分頁連結>|none --cases-types <類型,類型>|none
      --cases-name <名稱>|none --buglist <分頁連結>|none [--replace]
  python3 scripts/checklist/sites.py accounts --session <測試階段資料夾>|--env <設定檔> --add <帳號,帳號>

AI 問了測試人員以後用這支程式寫，不直接開設定檔；測試人員也不用自己編輯。檔案在 repo 根目錄，只留在這台電腦（.gitignore 擋著）。
檔名、格式與每個鍵的規則見 config.py，各參數填什麼見 .env.example。
公版另外有一份預設值 scripts/checklist/default-templates.env，跟著工具進 repo；這支程式只讀它，不寫它。

list：公版填好了沒有（templates）、有哪幾站（sites）。每一站的 env 直接給 session_init.py --env。
  公版的五個鍵一個一個找：.env 有填的用 .env 的，沒填的用預設檔的。五個都找得到、沒有問題，ready 就是 true，
  新電腦沒有 .env 也一樣，不用問測試人員；用預設檔的鍵列在 defaults。
  公版的問題只列在 templates，不在每一站重複；值是預設檔的，說明會寫明，沒有寫的就是 .env 填的。.env 裡只有公版時不算一站。
add：把一站寫進 .env.<站點名稱>；那一站原本寫在別的檔案（例如跟公版一起放在 .env）時，改那個檔案。
  --front、--admin 可以貼網址列上的整個網址，只留下主機名。
  主機名跟別站相同就擋下，加 --replace 也一樣：會在同一個後台改兩次設定。前台與後台都跟同一站相同，就是那一站換了名稱。
templates：把公版寫進這台電腦的 .env，檔案裡其他的行不變；這台電腦之後用這裡寫的，不用預設檔的。預設檔不動。
  要不要加 --replace 只跟 .env 原本填的比，不跟預設檔比。
accounts：測試中才知道的帳號（例如 AI 新建的第二個會員）加進測試帳號，AI 才能自己改它的設定。上層代理不用加：它的設定由測試人員設定，AI 不改。
  給 --session：這一站的設定檔與這次測試的 config.json 一起改。複驗沒有測試階段資料夾，給 --env（list 列的 env）：只改那一站的設定檔。
  只加，不拿掉、不換掉；已經有的就什麼都不改。
  測試帳號是 none（這次不改任何設定）的站不能加。記下開始以後才加的，要從頭記一次（plan_approve.py approve --replace）。

共同的規則：
  - 寫之前照 config.py 的規則檢查，有一個不對就什麼都不寫，一次列出全部問題。
  - 原本填的跟這次給的不同時擋下，測試人員確定要換掉才加 --replace；相同就照樣成功，什麼都不改。
  - 只印站點名稱、主機名、帳號與公版有沒有填好；公版的連結（預設檔的也一樣）、檔案裡其他的內容、填錯的值都不印。

最後一行輸出：
  list       {"ok": true, "templates": {"ready", "problems", "defaults"}, "sites": [{"label", "env", "front_host", "admin_host", "accounts", "problems"}, …]}
             defaults 是用預設檔的值的鍵（例如 ["TEMPLATE_BOOK", …]），都不是就是 []
             填錯或沒有填的是 null，原因在 problems；accounts 是 null、problems 裡沒有寫，就是填 none（不改任何設定）
  add        {"ok": true, "site": {…同上的一站…}}
  templates  {"ok": true, "templates": {…同上…}}
  accounts   {"ok": true, "accounts": [加了以後這一站全部的測試帳號]}
退出碼：0 成功；2 輸入不對（沒有寫入任何東西）。
"""
import os
import re
import sys
from urllib.parse import urlsplit

import common
import config
from common import Refused

REPO = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
# 設定檔的鍵 → 命令列的參數
SITE_OPTIONS = {"SITE_LABEL": "--label", "SITE_FRONT_HOST": "--front", "SITE_ADMIN_HOST": "--admin", "TEST_ACCOUNTS": "--accounts"}
TEMPLATE_OPTIONS = {"TEMPLATE_BOOK": "--book", "TEMPLATE_CASES": "--cases", "TEMPLATE_CASES_TYPES": "--cases-types", "TEMPLATE_CASES_NAME": "--cases-name",
                    "TEMPLATE_BUGLIST": "--buglist"}
OPTIONS = {**SITE_OPTIONS, **TEMPLATE_OPTIONS}
KEY = re.compile("|".join(sorted(OPTIONS, key=len, reverse=True)))  # 長的在前面：TEMPLATE_CASES 是 TEMPLATE_CASES_TYPES 的開頭
SCHEME = re.compile(r"^([a-z][a-z0-9+.-]*:)?//", re.I)


# ---- 命令列給的值 ----


def host_in(text):
    """網址裡的主機名。看不出來的照原樣回傳，由 config.py 說明要怎麼填。"""
    try:
        return urlsplit("//" + SCHEME.sub("", text)).hostname or text
    except ValueError:  # 例如方括號沒有成對
        return text


def items_in(text):
    return ",".join(config.split_items(text))


CLEAN = {"SITE_FRONT_HOST": host_in, "SITE_ADMIN_HOST": host_in, "TEST_ACCOUNTS": items_in, "TEMPLATE_CASES_TYPES": items_in}


def given_in(arguments, options):
    """{鍵: 要寫進設定檔的文字}。有不對的就丟 Refused，一次列出全部，說的是命令列的參數。"""
    given = {key: CLEAN.get(key, str)(common.norm(getattr(arguments, key))) for key in options}  # norm 去掉換行，寫進去才會是一行
    _, problems = config.check(given, list(given.items()))
    if problems:
        raise Refused(*(KEY.sub(lambda found: OPTIONS[found[0]], problem) for problem in problems))
    return given


# ---- 讀設定檔 ----


def own_pairs(path):
    """這個檔案自己寫的（鍵, 文字）；檔案不存在是空的，讀不到就丟 Refused。"""
    return config.pairs_in(config.read_lines(path)) if os.path.exists(path) else []


def templates_in(folder):
    """公版填好了沒有，還缺什麼，哪幾個鍵用的是預設檔的值。"""
    try:
        pairs, defaults = config.shared_templates(folder)
        _, problems = config.check(config.TEMPLATE_KEYS, pairs, defaults)
    except Refused as e:
        problems, defaults = list(e.args), []
    return {"ready": not problems, "problems": problems, "defaults": defaults}


def do_case_template(a):
    """Case 公版在哪一本、哪個分頁：開始時要先看它，才知道這次跑哪幾站。沒有填或填 none 是 None；公版有填錯的就丟 Refused。"""
    pairs, defaults = config.shared_templates(a.dir)
    values, problems = config.check(config.TEMPLATE_KEYS, pairs, defaults)
    if problems:
        raise Refused(*problems)
    cases = values.get("TEMPLATE_CASES")
    return {"cases": {key: cases[key] for key in ("book_id", "gid")} if isinstance(cases, dict) else None}


def site_from(pairs):
    """填的（鍵, 文字）是哪一站；沒有填、填錯的是 None。"""
    values, _ = config.check(config.SITE_KEYS, pairs)
    return {"label": values.get("SITE_LABEL"), "front_host": values.get("SITE_FRONT_HOST"), "admin_host": values.get("SITE_ADMIN_HOST"), "accounts": values.get("TEST_ACCOUNTS")}


def has_site(path):
    """.env 可以只放公版，這時不算一站；讀不到的原因列在 templates。"""
    if os.path.basename(path).lower() != config.SHARED:
        return True
    try:
        return any(text for key, text in own_pairs(path) if key in config.SITE_KEYS)
    except Refused:
        return False


def site_files(folder):
    """每一站的設定檔，照檔名。"""
    paths = [os.path.join(folder, name) for name in sorted(os.listdir(folder)) if config.is_settings_file(name)]
    return [path for path in paths if os.path.isfile(path) and has_site(path)]


def shown(path):
    """一站可以印出來的內容。"""
    try:
        site = site_from(own_pairs(path))
    except Refused:
        site = site_from([])
    listed = templates_in(os.path.dirname(path))["problems"]  # 公版的問題已經列在 templates
    problems = [problem for problem in config.load(path)[1] if problem not in listed]
    return {"label": site["label"], "env": common.absolute(path), **site, "problems": problems}


# ---- 寫設定檔 ----


def composed(lines, given):
    """設定檔的新內容：given 的鍵寫在原本的那一行，原本沒有的加在最後；其他的行不變。"""
    left, kept = dict(given), []
    for line in lines:
        key = config.key_of(line)
        if key not in given:
            kept.append(line)
        elif key in left:  # 寫了不只一次的，只留第一行
            kept.append(f"{key}={left.pop(key)}")
    if kept and not kept[-1]:
        kept.pop()  # 檔案最後的換行
    return "\n".join([*kept, *(f"{key}={text}" for key, text in left.items()), ""])


def write(path, given, replace):
    """把 given 的各鍵寫進設定檔。原本填的跟 given 不同時，要有 replace 才寫；意思相同（只是寫法不同）就不改檔案。"""
    old, new = own_pairs(path), list(given.items())
    changed = [key for key in given if config.check([key], old) != config.check([key], new)]
    different = [OPTIONS[key] for key in changed if any(text for each, text in old if each == key)]
    if different and not replace:
        label = site_from(old)["label"]
        whose = f"「{label}」" if label and "SITE_LABEL" in given else "這幾項"
        raise Refused(f"{whose}已經填過，跟這次給的不同：{'、'.join(different)}；測試人員確定要換掉原本填的，才加 --replace")
    if changed:
        common.write_text_atomic(path, composed(config.read_lines(path) if os.path.exists(path) else [], given))


def file_for(folder, new):
    """這一站要寫進哪一個檔案。new 是 site_from() 的結果；跟別站的主機名相同，或檔名是別站的，就丟 Refused。"""
    known = {path: site_from(own_pairs(path)) for path in site_files(folder)}
    same_name = [path for path, site in known.items() if site["label"] and config.same_label(site["label"], new["label"])]
    same_hosts = [path for path, site in known.items() if (site["front_host"], site["admin_host"]) == (new["front_host"], new["admin_host"])]  # 換了名稱
    own = os.path.join(folder, f".env.{new['label']}")
    at_own = [path for path in known if path.lower() == own.lower()]  # Windows 的檔名不分大小寫
    target = (same_name or same_hosts or at_own or [own])[0]

    problems = [f"跟「{site['label'] or '沒有名稱的站'}」（{os.path.basename(path)}）的主機名相同：{'、'.join(hosts)}。是同一站就用原本的站點名稱，填錯了就更正"
                for path, site in known.items() if path != target and (hosts := config.shared_hosts(site, new))]
    if target in at_own and target not in same_name + same_hosts and (label := known[target]["label"]):
        problems.append(f"{os.path.basename(target)} 裡寫的是「{label}」，不是「{new['label']}」；先把那個檔案改名成 .env.{label}，再執行一次")
    if problems:
        raise Refused(*problems)
    return target


# ---- 命令列 ----


def do_list(a):
    return {"templates": templates_in(a.dir), "sites": [shown(path) for path in site_files(a.dir)]}


def do_add(a):
    given = given_in(a, SITE_OPTIONS)
    with common.locked_home():
        path = file_for(a.dir, site_from(list(given.items())))
        write(path, given, a.replace)
        return {"site": shown(path)}


def do_templates(a):
    given = given_in(a, TEMPLATE_OPTIONS)
    with common.locked_home():
        write(os.path.join(a.dir, config.SHARED), given, a.replace)
        return {"templates": templates_in(a.dir)}


def with_more(names, more):
    """names 加上 more 裡還沒有的，順序不變。"""
    return list(dict.fromkeys([*names, *more]))


def session_files(session):
    """測試階段資料夾用的（設定檔, config.json 的內容）。"""
    try:
        info, effective = (common.read_session(session, name) for name in ("session.json", "config.json"))
    except (OSError, ValueError):
        raise Refused(f"--session：讀不到 {session} 裡的 session.json 與 config.json") from None
    return info["env_path"], effective


def settings_file(path):
    """--env 給的要是一站的設定檔；別的檔案不寫。"""
    if not (config.is_settings_file(os.path.basename(path)) and os.path.isfile(path) and has_site(path)):
        raise Refused("--env：不是一站的設定檔；填 sites.py list 列的 env")
    return path


def do_accounts(a):
    """把帳號加進一站的測試帳號。有測試階段資料夾時，設定檔與資料夾裡的 config.json 一起寫，兩邊才會相同。"""
    values, problems = config.check(("TEST_ACCOUNTS",), [("TEST_ACCOUNTS", items_in(common.norm(a.add)))])
    if problems or values["TEST_ACCOUNTS"] is None:
        raise Refused("--add：填要加的帳號，用半形逗號分開；每個帳號只能有英文字母、數字、底線、點、連字號，不能填 none")
    with common.locked_home():
        path, effective = (settings_file(a.env), None) if a.env else session_files(a.session)
        lines = config.read_lines(path)
        listed = site_from(config.pairs_in(lines))["accounts"]
        if listed is None or (effective and effective["test_accounts"] is None):
            raise Refused("這一站的測試帳號是 none（這次不改任何設定），或設定檔裡沒有填好，不能加帳號；測試人員說可以改設定，才用 add --replace 填測試帳號，再重新開始一次測試")
        now, own = (with_more(names, values["TEST_ACCOUNTS"]) for names in (effective["test_accounts"] if effective else listed, listed))
        texts = {} if own == listed else {path: composed(lines, {"TEST_ACCOUNTS": ",".join(own)})}
        if effective and now != effective["test_accounts"]:
            effective["test_accounts"] = now
            effective["sha256"] = config.content_hash(effective)
            texts[os.path.join(a.session, "config.json")] = common.json_text(effective)
        common.write_texts_atomic(texts)
        return {"accounts": now}


def main(argv=None):
    common.setup_io()
    ap = common.ArgParser(description=__doc__.split("\n")[0])
    actions = ap.add_subparsers(dest="action", required=True)
    for action, about, do, options in (("list", "列出公版與每一站", do_list, {}), ("add", "寫一站", do_add, SITE_OPTIONS), ("templates", "寫公版", do_templates, TEMPLATE_OPTIONS),
                                       ("case-template", "Case 公版在哪一本、哪個分頁", do_case_template, {})):
        p = actions.add_parser(action, help=about)
        for key, option in options.items():
            p.add_argument(option, dest=key, required=True, help=f"設定檔的 {key}")
        if options:
            p.add_argument("--replace", action="store_true", help="換掉原本填的")
        p.add_argument("--dir", default=REPO, help="設定檔在哪一個資料夾（預設 repo 根目錄）；公版的預設檔也從這個資料夾算起")
        p.set_defaults(do=do)
    p = actions.add_parser("accounts", help="把帳號加進一站的測試帳號")
    where = p.add_mutually_exclusive_group(required=True)
    where.add_argument("--session", help="測試階段資料夾")
    where.add_argument("--env", help="那一站的設定檔（複驗用，沒有測試階段資料夾）")
    p.add_argument("--add", required=True, help="要加的帳號，用半形逗號分開")
    p.set_defaults(do=do_accounts)
    a = ap.parse_args(argv)
    try:
        common.emit({"ok": True, **a.do(a)})
    except Refused as e:
        return common.fail(list(e.args))
    except OSError as e:
        return common.fail([common.cannot_write(e)])
    return common.EXIT_OK


if __name__ == "__main__":
    sys.exit(main())
