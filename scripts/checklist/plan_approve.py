#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""plan_approve.py — 記下測試人員對計畫的確認；之後每次寫入前重新核對，確認的跟現在的不同就停下。

用法：
  python3 scripts/checklist/plan_approve.py approve --session <資料夾> --front-host <主機名> --admin-host <主機名> --quote <測試人員的原話> [--replace]
  python3 scripts/checklist/plan_approve.py check --session <資料夾> [--front-host <主機名> --admin-host <主機名>]

approve：計畫沒有問題、確認畫面印的就是現在這份計畫、主機名跟設定檔相同、設定檔沒有改過，才寫 plan-approval.json。
  - --quote 照抄測試人員的回覆。回覆帶條件時不能當成同意：先改計畫，重新印確認畫面，再問一次。
  - 已經確認過時要加 --replace；舊的紀錄移到 plan-approval-history.jsonl。
  - 同時寫 supplements.tsv（AI 草擬的補測做法，方便貼回 test case 分頁），並記下這次確認過的清單。

check：重新算計畫、清單、設定、分頁、大廳遊戲清單的雜湊，跟確認時的比。確認只對這個資料夾有效，複製到別處就不算。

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
from common import Refused

RECORD = "plan-approval.json"
HISTORY = "plan-approval-history.jsonl"
SUPPLEMENTS = "supplements.tsv"
LABELS = {
    "not_approved": "計畫還沒有經過測試人員確認",
    "plan_changed": "計畫在確認後被改過，要重新確認",
    "snapshot_changed": "清單存檔在確認後被改過，要重新確認",
    "config_changed": "資料夾裡的 config.json 在確認後被改過",
    "tabs_changed": "lists/tabs.json 在確認後被改過",
    "games_changed": "大廳的遊戲清單在確認後被改過或不見了",
    "mode_changed": "測試種類跟確認時不同",
    "book_changed": "表單跟確認時不同",
    "env_changed": "設定檔（.env）跟這次開始時不同，或讀不到",
    "moved": "這個資料夾是搬動或複製來的，確認紀錄不適用",
    "host_changed": "瀏覽器的前台或後台主機名跟設定檔不同",
}
# 確認紀錄的鍵 → 現在重算的值不同時的代碼
COMPARED = {"plan_sha256": "plan_changed", "snapshot_sha256": "snapshot_changed", "config_sha256": "config_changed", "tabs_sha256": "tabs_changed",
            "games_sha256": "games_changed", "mode": "mode_changed"}
SUPPLEMENT_HEADER = ("類型", "全檢表項目", "測試內容", "預期結果", "未通過條件")


def sha256_if_there(path):
    return common.sha256_file(path) if os.path.isfile(path) else None


def current_state(session):
    """確認時要記下、之後要比對的值，全部由檔案的內容重算。"""
    plan, tabs = common.read_session(session, "plan.json"), common.read_session(session, "lists", "tabs.json")
    info = common.read_session(session, "session.json")
    return {
        "plan_sha256": common.sha256_text(common.canon_sorted(plan)),
        "snapshot_sha256": build_snapshot.content_hash(common.read_session(session, "lists", "test-list.json")),
        "config_sha256": config.content_hash(common.read_session(session, "config.json")),
        "tabs_sha256": common.sha256_text(common.canon_sorted(tabs)),
        "games_sha256": {provider["name"]: sha256_if_there(os.path.join(session, provider["games_evidence"])) for provider in plan["providers"]},
        "mode": info["mode"],
        "book": {"id": info["book"]["id"], "title": tabs["book_title"]},
        "session_dir": common.absolute(session),
    }


def env_still_gives(session, config_sha256):
    """設定檔（.env）現在的內容，跟 config_sha256 那一份有效設定是不是相同。"""
    effective, problems = config.load(common.read_session(session, "session.json")["env_path"])
    return not problems and config.content_hash(effective) == config_sha256


def approved(session):
    """現在的狀態跟確認時的差別，回傳代碼；[] 是可以繼續。寫入結果的程式每次都先呼叫。"""
    path = os.path.join(session, RECORD)
    if not os.path.exists(path):
        return ["not_approved"]
    record, now = common.read_json(path), current_state(session)
    codes = [code for key, code in COMPARED.items() if record[key] != now[key]]
    if not common.same_path(record["session_dir"], now["session_dir"]):
        codes.append("moved")
    if record["book"]["id"] != now["book"]["id"]:
        codes.append("book_changed")
    if not env_still_gives(session, record["config_sha256"]):
        codes.append("env_changed")
    return codes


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
    """最後印出的確認畫面，是不是現在這份計畫的。"""
    path = os.path.join(session, plan_render.SCREEN)
    return os.path.exists(path) and common.read_json(path) == plan_render.screen_of(session)


def reasons_not_to_approve(a):
    problems = plan_validate.describe(plan_validate.validate(a.session))
    if not problems and not was_shown(a.session):
        problems.append("確認畫面還沒印過，或印出之後計畫、清單改過：重新執行 plan_render.py，請測試人員看過再確認")
    problems += [LABELS[code] for code in host_check.host_problems(a.session, a.front_host, a.admin_host)]
    if not common.norm(a.quote):
        problems.append("--quote：要照抄測試人員的回覆，不能是空白")
    if not env_still_gives(a.session, config.content_hash(common.read_session(a.session, "config.json"))):
        problems.append(LABELS["env_changed"])
    if os.path.exists(os.path.join(a.session, RECORD)) and not a.replace:
        problems.append("這個資料夾已經有確認紀錄；計畫改過、測試人員重新確認後，要加 --replace")
    return problems


def do_approve(a):
    problems = reasons_not_to_approve(a)
    if problems:
        return common.fail(problems)
    path = os.path.join(a.session, RECORD)
    earlier = common.read_json(path) if os.path.exists(path) else None
    site = common.read_session(a.session, "config.json")["site"]
    snapshot = common.read_session(a.session, "lists", "test-list.json")
    providers = common.read_session(a.session, "lists", "tabs.json")["providers"]
    text = supplements(common.read_session(a.session, "plan.json"), snapshot, providers)
    record = {
        "schema": 1,
        **current_state(a.session),
        "screen_sha256": common.sha256_file(os.path.join(a.session, plan_render.SCREEN)),
        "hosts": {"front": site["front_host"], "admin": site["admin_host"]},
        "quote": a.quote,
        "approved_at": common.now_ts(),
    }
    # 到這裡都只有讀。確認紀錄在其他檔案之後才寫：前面任何一個寫不進去，原本有沒有確認都不變，排除後再執行一次就好
    common.write_text_atomic(os.path.join(a.session, SUPPLEMENTS), text)
    if earlier:
        common.append_jsonl(os.path.join(a.session, HISTORY), earlier)
    common.write_json_atomic(path, record)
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
    p.add_argument("--quote", required=True, help="測試人員的回覆，照抄")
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
