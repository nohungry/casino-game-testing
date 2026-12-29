#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""plan_approve.py — 記下測試人員對計畫的確認；之後每次寫入前重新核對，確認的範圍跟現在的不同就停下。

用法：
  python3 scripts/checklist/plan_approve.py approve --session <資料夾> --front-host <主機名> --admin-host <主機名> [--replace]   （原話由標準輸入送）
  python3 scripts/checklist/plan_approve.py check --session <資料夾> [--front-host <主機名> --admin-host <主機名>]

approve：計畫沒有問題、確認畫面印的就是現在這份計畫、主機名跟設定檔相同、設定檔裡這一站的資料沒有改過，才寫 plan-approval.json。
  - 原話照抄測試人員的回覆。回覆帶條件時不能當成同意：先改計畫，重新印確認畫面，再問一次。
  - 已經確認過時要加 --replace；舊的紀錄移到 plan-approval-history.jsonl。
  - 整份計畫另存成 plan-approved.json：之後看得出確認時是怎麼寫的。這個檔由程式寫，不要改。
  - 同時寫 supplements.tsv（AI 草擬的補測做法，留著參考；這些項目要不要加進 test case 分頁，測完以後問測試人員，見 fill.py supplements），
    並記下這次確認過的清單。

check：重新算計畫的範圍、清單、設定、分頁、大廳遊戲名稱的雜湊，跟確認時的比。確認只對這個資料夾有效，複製到別處就不算。

確認以後要重新確認的只有範圍：測哪些遊戲商、入口、遊戲、會員，會改哪些後台設定，每一項的範圍、會不會測、需要的能力等等。
每一項的做法、預期、未通過的情況、要找的地方、檢查種類（WORDING 這幾欄）改了不用重新確認：照樣可以寫入，
改了哪幾項由 reworded() 列出，報告會寫出原本與現在的寫法。
  - 大廳的遊戲清單只比遊戲的名稱：重新讀過、遊戲相同就不算改過。
  - 設定檔（.env）只比這一站的前台、後台主機名與 TEST_ACCOUNTS：公版的連結、放 Bug 截圖的資料夾之後改了不算，清單已經讀好了。

最後一行輸出 {"ok": true}，或 {"ok": false, "problems": [代碼]}；代碼的意思見 LABELS。
退出碼：0 成功；1（check）跟確認時不同；2（approve）不能確認，確認紀錄沒有變。
"""
import os
import re
import sys

import build_snapshot
import common
import config
import host_check
import plan_render
import plan_validate
import runs
from common import Refused

RECORD = "plan-approval.json"
APPROVED = "plan-approved.json"  # 確認時的整份計畫
HISTORY = "plan-approval-history.jsonl"
SUPPLEMENTS = "supplements.tsv"
LABELS = {
    "not_approved": "還沒有記下開始測試（先執行 plan_approve.py approve；不用請測試人員確認計畫）",
    "plan_changed": "計畫的範圍在確認後改過，要重新確認（只改做法、預期、未通過的情況、要找的地方、檢查種類不算）",
    "approved_plan_changed": "確認時另存的那一份計畫（plan-approved.json）不見了或被改過，要重新確認",
    "snapshot_changed": "清單存檔在確認後被改過，要重新確認",
    "config_changed": "資料夾裡的 config.json 在確認後被改過",
    "tabs_changed": "lists/tabs.json 在確認後被改過",
    "games_changed": "大廳遊戲清單裡的遊戲跟確認時不同，或那個檔案不見了、讀不出來",
    "mode_changed": "測試種類跟確認時不同",
    "book_changed": "表單跟確認時不同",
    "env_changed": "設定檔（.env）裡這一站的前台、後台主機名或 TEST_ACCOUNTS 跟這次開始時不同，或設定檔讀不到",
    "moved": "這個資料夾是搬動或複製來的，確認紀錄不適用",
    "host_changed": "瀏覽器的前台或後台主機名跟設定檔不同",
}
# 確認紀錄的鍵 → 現在重算的值不同時的代碼。計畫比的是範圍（scope_sha256）；plan_sha256 是確認時的整份計畫，用來核對 plan-approved.json
COMPARED = {"scope_sha256": "plan_changed", "snapshot_sha256": "snapshot_changed", "config_sha256": "config_changed", "tabs_sha256": "tabs_changed",
            "games_sha256": "games_changed", "mode": "mode_changed"}
WORDING = ("method", "expect", "fail_when", "search_places", "kind")  # 計畫每一項裡，確認以後可以再改、不用重新確認的欄位
SUPPLEMENT_HEADER = ("類型", "全檢表項目", "測試內容", "預期結果", "未通過條件")


def sha256_of(value):
    """一份 JSON 內容的雜湊；鍵的順序不影響。"""
    return common.sha256_text(common.canon_sorted(value))


def scope_of(plan):
    """計畫的範圍：整份計畫去掉每一項的 WORDING。測試人員確認的是這些，改了就要重新確認。"""
    return {**plan, "entries": [{key: value for key, value in entry.items() if key not in WORDING} for entry in plan["entries"]]}


def games_sha256(session, provider):
    """一間遊戲商大廳遊戲清單裡遊戲名稱的雜湊，不管順序與讀取的時間；檔案不見了、讀不出來、不是這間遊戲商的，是 None。"""
    games = plan_validate.lobby_games(session, provider)
    return None if games is None else sha256_of(sorted(games))


def state_of(session, plan):
    """確認時要記下、之後要比對的值，全部由檔案的內容重算。plan 是 plan.json 的內容。"""
    tabs, info = common.read_session(session, "lists", "tabs.json"), common.read_session(session, "session.json")
    return {
        "plan_sha256": sha256_of(plan),
        "scope_sha256": sha256_of(scope_of(plan)),
        "snapshot_sha256": build_snapshot.content_hash(common.read_session(session, "lists", "test-list.json")),
        "config_sha256": config.content_hash(common.read_session(session, "config.json")),
        "tabs_sha256": sha256_of(tabs),
        "games_sha256": {provider["name"]: games_sha256(session, provider) for provider in plan["providers"]},
        "mode": info["mode"],
        "book": {"id": info["book"]["id"], "title": tabs["book_title"]},
        "session_dir": common.absolute(session),
    }


def current_state(session):
    return state_of(session, common.read_session(session, "plan.json"))


def env_still_gives(session):
    """設定檔（.env）現在寫的這一站前台、後台主機名與 TEST_ACCOUNTS，跟資料夾裡的 config.json（這次開始時的有效設定）是不是相同。

    只比這三樣：公版的連結、放 Bug 截圖的資料夾之後改了不算。設定檔讀不到，或這三個鍵填得不對，都算不同。
    """
    info, effective = (common.read_session(session, name) for name in ("session.json", "config.json"))
    site = effective["site"]
    wanted = {"SITE_FRONT_HOST": site["front_host"], "SITE_ADMIN_HOST": site["admin_host"], "TEST_ACCOUNTS": effective["test_accounts"]}
    try:
        values, problems = config.check(tuple(wanted), config.read_pairs(info["env_path"]))
    except Refused:
        return False
    same = lambda now, then: sorted(now) == sorted(then) if isinstance(now, list) and isinstance(then, list) else now == then  # 帳號的順序不算
    return not problems and all(same(values[key], value) for key, value in wanted.items())


def approved_plan(session):
    """確認時的整份計畫（approve 另存的 plan-approved.json）。沒有確認過，或那一份不見了、讀不出來、跟確認紀錄記的雜湊不同，都是 None。"""
    try:
        record, kept = (common.read_session(session, name) for name in (RECORD, APPROVED))
    except (OSError, ValueError):
        return None
    return kept if isinstance(record, dict) and record.get("plan_sha256") == sha256_of(kept) else None


def approved(session):
    """現在的狀態跟確認時的差別，回傳代碼；[] 是可以繼續。寫入結果的程式每次都先呼叫。

    計畫只比範圍（scope_of）：確認以後只改 WORDING 那幾欄的不算，改了哪幾項由 reworded() 列出。
    回傳 [] 時，plan-approved.json 一定是確認時的那一份（跟確認紀錄的 plan_sha256 相同）。
    """
    path = os.path.join(session, RECORD)
    if not os.path.exists(path):
        return ["not_approved"]
    record, now = common.read_json(path), current_state(session)
    codes = [code for key, code in COMPARED.items() if key not in record or record[key] != now[key]]  # 舊版的紀錄沒有 scope_sha256：要重新確認
    if approved_plan(session) is None:
        codes.append("approved_plan_changed")
    if not common.same_path(record["session_dir"], now["session_dir"]):
        codes.append("moved")
    if record["book"]["id"] != now["book"]["id"]:
        codes.append("book_changed")
    if "config_changed" not in codes and not env_still_gives(session):  # config.json 被改過時，沒有可以拿來比的；那一項已經會擋下
        codes.append("env_changed")
    return codes


def reworded(session):
    """確認以後改過文字的項目：[{"id", "field", "was", "now"}]，照計畫的順序，一項的一個欄位一筆；沒有是 []。

    field 是 WORDING 的欄名；was 是確認時的值、now 是現在的值，都是計畫裡那一欄原本的樣子
    （method 是 {"source", "text"}，search_places 是文字的清單，其他是文字；現在的計畫沒有那一欄時是 None）。
    這幾欄改了不用重新確認，所以報告要列出來給測試人員看。確認後才加進計畫的項目不在這裡：那是改了範圍，approved() 會擋下。
    沒有確認過，或確認時另存的那一份不能用（approved() 會回報 approved_plan_changed），也是 []。
    """
    kept = approved_plan(session)
    if kept is None:
        return []
    before = {entry["id"]: entry for entry in kept["entries"]}
    return [{"id": entry["id"], "field": field, "was": before[entry["id"]].get(field), "now": entry.get(field)}
            for entry in common.read_session(session, "plan.json")["entries"] if entry.get("id") in before
            for field in WORDING if before[entry["id"]].get(field) != entry.get(field)]


def cell(text):
    """放進 tsv 的一格：不能有定位與換行；開頭是 = + - @ 的加上單引號，貼進試算表才不會變成公式。"""
    text = re.sub(r"[\t\r\n]+", " ", text)
    return "'" + text if text.startswith(("=", "+", "-", "@")) else text


def supplements(plan, snapshot, providers):
    """AI 草擬測法的全檢表項目，一項一行。"""
    texts = plan_render.Texts(snapshot, providers)
    rows = [SUPPLEMENT_HEADER]
    for entry in plan["entries"]:
        item = texts.index[entry["id"]]
        if entry["will_test"] and item["section"] == "item" and entry["method"]["source"] == "supplement":
            written = (texts.fill(text, entry["id"]) for text in (entry["method"]["text"], entry["expect"], entry["fail_when"]))
            rows.append((item["type"], item["name"], *written))
    return "".join("\t".join(cell(text) for text in row) + "\n" for row in rows)


def was_shown(session):
    """最後印出的確認畫面，是不是現在這份計畫的；用 --same-as 印的，那一站的計畫也沒有改過。"""
    path = os.path.join(session, plan_render.SCREEN)
    if not os.path.exists(path):
        return False
    stored, first = common.read_json(path), None
    if "same_as" in stored:
        first = runs.other_site(session, os.path.join(os.path.dirname(common.absolute(session)), stored["same_as"]["folder"]), "--same-as")
        if plan_render.plan_sha256(first.session) != stored["same_as"]["plan_sha256"]:
            return False
    return all(stored.get(key) == value for key, value in plan_render.screen_of(session, first).items() if key != "lines")


def reasons_not_to_approve(a):
    """不能確認的原因。確認的當下不放寬：畫面要是現在這份計畫的，連文字都不能改過。"""
    problems = plan_validate.describe(plan_validate.validate(a.session))
    if not problems and not was_shown(a.session):
        problems.append("確認畫面還沒印過，或印出之後計畫、清單改過（用 --same-as 印的，那一站的計畫改過也算）：重新執行 plan_render.py，請測試人員看過再確認")
    problems += [LABELS[code] for code in host_check.host_problems(a.session, a.front_host, a.admin_host)]
    if not env_still_gives(a.session):
        problems.append(LABELS["env_changed"])
    if os.path.exists(os.path.join(a.session, RECORD)) and not a.replace:
        problems.append("這個資料夾已經有確認紀錄；計畫改過、測試人員重新確認後，要加 --replace")
    return problems


def do_approve(a):
    quote = common.read_words()
    with common.locked(a.session):
        return approve(a, quote)


def approve(a, quote):
    problems = reasons_not_to_approve(a)
    if problems:
        return common.fail(problems)
    path = os.path.join(a.session, RECORD)
    earlier = common.read_json(path) if os.path.exists(path) else None
    site = common.read_session(a.session, "config.json")["site"]
    snapshot = common.read_session(a.session, "lists", "test-list.json")
    providers = common.read_session(a.session, "lists", "tabs.json")["providers"]
    plan = common.read_session(a.session, "plan.json")  # 只讀一次：記下的雜湊與另存的那一份是同一個內容
    text = supplements(plan, snapshot, providers)
    record = {
        "schema": 1,
        **state_of(a.session, plan),
        "screen_sha256": common.sha256_file(os.path.join(a.session, plan_render.SCREEN)),
        "hosts": {"front": site["front_host"], "admin": site["admin_host"]},
        "quote": quote,
        "approved_at": common.now_ts(),
    }
    # 到這裡都只有讀。確認紀錄在其他檔案之後才寫：前面任何一個寫不進去，原本有沒有確認都不變，排除後再執行一次就好。
    # 確認紀錄與另存的計畫一起換：只換了其中一個的話，原本的確認就會變成不能用
    common.write_text_atomic(os.path.join(a.session, SUPPLEMENTS), text)
    if earlier:
        common.append_jsonl(os.path.join(a.session, HISTORY), earlier)
    common.write_texts_atomic({os.path.join(a.session, APPROVED): common.json_text(plan), path: common.json_text(record)})
    try:  # 確認成立以後才算「上次確認過的清單」；先記的話，確認沒寫成時，重印的畫面就看不到這次的增減
        build_snapshot.remember_lists(snapshot)
    except (OSError, Refused) as e:
        print(f"注意：計畫已確認，但沒有記下這次確認過的清單，下次會再列一次這次的增減（{e}）", file=sys.stderr)
    common.emit({"ok": True})
    return common.EXIT_OK


def do_check(a):
    codes = approved(a.session)
    if a.front_host is not None or a.admin_host is not None:
        codes += host_check.host_problems(a.session, a.front_host or "", a.admin_host or "")
    if codes:
        return common.fail(codes, common.EXIT_FAIL, LABELS)
    changed = list(dict.fromkeys(each["id"] for each in reworded(a.session)))
    if changed:
        print(f"注意：確認後改過文字的有 {len(changed)} 項（{'、'.join(changed)}）；不用重新確認，報告會列出原本與現在的寫法", file=sys.stderr)
    common.emit({"ok": True})
    return common.EXIT_OK


def main(argv=None):
    common.setup_io()
    ap = common.ArgParser(description=__doc__.split("\n")[0])
    actions = ap.add_subparsers(dest="action", required=True)
    p = actions.add_parser("approve", help="記下測試人員的確認")
    p.add_argument("--session", required=True, help="session_init.py 建立的資料夾")
    p.add_argument("--front-host", required=True, help="前台分頁網址裡的主機名")
    p.add_argument("--admin-host", required=True, help="後台分頁網址裡的主機名")
    p.add_argument("--replace", action="store_true", help="取代先前的確認紀錄")
    p.set_defaults(do=do_approve)
    p = actions.add_parser("check", help="核對現在的狀態跟確認時相同")
    p.add_argument("--session", required=True, help="session_init.py 建立的資料夾")
    p.add_argument("--front-host", help="前台分頁網址裡的主機名")
    p.add_argument("--admin-host", help="後台分頁網址裡的主機名")
    p.set_defaults(do=do_check)
    a = ap.parse_args(argv)
    try:
        return a.do(a)
    except Refused as e:
        return common.fail(list(e.args))
    except OSError as e:
        file = common.absolute(e.filename2 or e.filename or a.session)
        return common.fail([f"讀不到或寫不進 {file}（{e.strerror}）；被別的程式開著的話，關掉後再執行一次"])
    except (ValueError, KeyError, TypeError) as e:
        return common.fail([f"--session：{a.session} 裡的檔案內容不完整（{type(e).__name__}）"])


if __name__ == "__main__":
    sys.exit(main())
