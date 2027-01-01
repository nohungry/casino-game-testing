#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""runs.py — 一次測試要跑哪幾站：每一站測什麼、把清單與計畫帶到其他站、全部站點做到哪裡。其他程式用 import runs 取得同一次的其他站。

用法：
  python3 scripts/checklist/runs.py roles --session <任一站的測試階段資料夾>
  python3 scripts/checklist/runs.py copy-lists --from <第一站的測試階段資料夾>
  python3 scripts/checklist/runs.py copy-plan --from <第一站的資料夾> --to <那一站的資料夾> --file <JSON 檔>
  python3 scripts/checklist/runs.py list --session <任一站的測試階段資料夾>
  python3 scripts/checklist/runs.py report --session <任一站的測試階段資料夾>

每一站一個測試階段資料夾，放在同一層。session.json 的 run 由 session_init.py 寫：
  {"id": "20261229-1500", "order": "one_by_one"（一站一站跑）｜"together"（同時跑），
   "sessions": [{"site": 站點名稱, "folder": 資料夾名稱, "browser": 用哪一個瀏覽器}, …照順序]}
沒有 run 的資料夾，當成只跑自己這一站。

roles：每一站要測什麼，看那個資料夾的 lists/test-list.json。
  case 的主測試項目、次項目、子項目有一格剛好是站點名稱（不分大小寫）的，是指定在那一站測的：那一站的 only 是這幾個 case 的識別碼，
  只測這幾個。沒有指定的站，only 是 null：清單全部都測。
  named_sites 是清單寫著要抽測、這次沒有選的站名（主測試項目寫著「其他站」的 case，次項目就是站名）：問測試人員要不要加。
copy-lists：清單只從試算表讀一次，其他站用複製的，不用每一站都重新讀。
  - 複製產生清單用到的檔案（lists/tabs.json 與它列出的分頁），在那一站重新產生 lists/test-list.json，核對清單的雜湊相同。
  - 第一站的清單要先用 build_snapshot.py 產生好；之後另外讀的分頁（例如填表單前後的）不複製。
  - 清單已經相同的站不動，copied 是 false。有任何一站已經有不同的清單，或公版跟第一站不同，就全部都不複製。
copy-plan：測法只寫一次。用第一站 plan.json 的每一項，加上 --file 寫的那一站自己的部分，寫成那一站的 plan.json，再檢查一次。
  - --file 是 {"providers": […], "members": […], "settings": […], "entries": […]}，四個鍵都要有，沒有就寫 []。欄位同 plan.json；
    providers 不用寫 type。entries 只寫要跟第一站不同的那幾項，每一筆都要寫完整。
  - only 照 roles。只測指定 case 的那一站，只留那幾項；第一站寫「要在別的站測」的，帶過去改成會測。
    那幾項沒有測開啟遊戲時，providers 的 games 不要列替補。
  - settings 的 target 是那一站的入口編號、會員或代理，要跟著 providers、members 一起換。
  - 第一站的計畫要先沒有問題，兩站的清單要相同。寫出來的計畫有問題時檔案留著：改 --file 再執行一次，或直接改那一站的 plan.json。
    原本已經有 plan.json 的會換掉；確認過的要重新確認。
list：每一站有沒有確認、完成度、還有幾件可以做，同 status.py --list 的一筆。
report：好幾站時，寫一份全部站點的報告 checklist-<run 的 id>-全部站點.md，放在各站資料夾的同一層：每一站做到哪裡（後台還有哪幾筆設定沒改回也寫在這裡），
  以及有任何一站不是通過的項目，一站一欄。結果都是 AI 看畫面寫的，這裡只把各站的放在一起，不另外計算或比對。隨時可以重新產生。
  只有一站時不寫，看那一站的報告就好。

最後一行輸出：
  roles       {"ok": true, "sites": [{"site", "session", "browser", "only": null 或 [識別碼]}, …], "named_sites": [站名, …]}
  copy-lists  {"ok": true, "sites": [{"site", "session", "copied"}, …]}；不含第一站，只有一站時是 []
  copy-plan   同 plan_validate.py：{"ok", "problems": [{"code", "id", "text"}, …], "counts"}
  list        {"ok": true, "sites": [{"site", "browser", "session", "approved", "completion": {遊戲商: 完成度}, "can_do": {遊戲商: 幾件}, "error", …}, …]}
  report      {"ok": true, "file": 報告的位置，只有一站時是 null}
退出碼：0 成功；1（copy-plan）已經寫好，但計畫有問題；2 不能做、什麼都沒有寫，說明列在 problems。
"""
import os
import sys
from typing import NamedTuple

import build_snapshot
import common
from common import Refused
from shapes import is_list_of, is_text, wrong_keys

ORDERS = ("one_by_one", "together")
# .mcp.json 裡測試用的瀏覽器。同時跑幾站就用幾個，一站一個；手機版畫面用的 playwright-mobile 是另外一個，各站輪流用
BROWSERS = ("playwright", "playwright-2", "playwright-3", "playwright-4")
PHONE = "playwright-mobile"
LIST = "lists/test-list.json"
TEMPLATES = ("template_book", "template_cases", "template_buglist")  # config.json 裡的公版
OWN_PARTS = {"providers": is_list_of({"name": is_text}), "members": is_list_of(), "settings": is_list_of(), "entries": is_list_of({"id": is_text})}  # copy-plan 的 --file


class Site(NamedTuple):
    label: str  # 站點名稱（設定檔的 SITE_LABEL）
    session: str  # 那一站資料夾的絕對路徑
    browser: str


def browser_for(order, position, platform="PC"):
    """第幾站（從 0 起）用哪一個瀏覽器。一站一站跑的都用第一個；同時跑的輪流用，第五站接第一站做完的那一個。測手機版的都用手機大小的那一個。"""
    if platform == "MOBILE":
        return PHONE
    return BROWSERS[position % len(BROWSERS)] if order == "together" else BROWSERS[0]


def sites_of(session):
    """這次要跑的全部站點 [Site, …]，照順序，包含自己。有一站的資料夾不見了就丟 Refused：少看一站，會以為那一站沒有問題。"""
    session = common.absolute(session)
    run = common.read_session(session, "session.json").get("run")
    if run is None:
        return [Site(common.read_session(session, "config.json")["site"]["label"], session, BROWSERS[0])]
    root = os.path.dirname(session)
    sites = [Site(each["site"], common.absolute(os.path.join(root, each["folder"])), each["browser"]) for each in run["sessions"]]
    gone = [site for site in sites if not os.path.isfile(os.path.join(site.session, "session.json"))]
    if gone:
        raise Refused(*(f"找不到 {site.label} 的測試階段資料夾 {site.session}：這次測試的每一站要放在同一層，不要改名、搬走或刪掉" for site in gone))
    return sites


def site_of(session):
    """自己這一站。資料夾是複製來的，就丟 Refused：在這裡做的，不算在這次測試裡。"""
    found = next((site for site in sites_of(session) if common.same_path(site.session, session)), None)
    if not found:
        raise Refused(f"{common.absolute(session)} 是複製來的，不是這次測試的任何一站：改用原本的資料夾")
    return found


def is_multi(session):
    """這次是不是不只一站。"""
    return len(sites_of(session)) > 1


# ---- 每一站測什麼 ----


def list_of(site):
    """那一站的清單存檔；還沒有就丟 Refused。"""
    try:
        return common.read_session(site.session, LIST)
    except FileNotFoundError:
        raise Refused(f"「{site.label}」還沒有清單：第一站先執行 build_snapshot.py，其他站再用 runs.py copy-lists 複製") from None


def cases_for(label, snapshot):
    """清單裡指定在這一站測的 case（識別碼）。路徑的最後三格是主測試項目、次項目、子項目。"""
    cases = snapshot["cases"]["items"] if snapshot["cases"] else []
    return [case["id"] for case in cases if any(common.norm(cell).lower() == label.lower() for cell in case["path"][-3:])]


def named_sites(session):
    """清單寫著要抽測、這次沒有選的站名：主測試項目寫著「其他站」的 case，次項目就是站名。"""
    snapshot = list_of(site_of(session))
    chosen, names = {case for site in sites_of(session) for case in cases_for(site.label, snapshot)}, {}
    for case in snapshot["cases"]["items"] if snapshot["cases"] else []:
        heading, name = map(common.norm, case["path"][-3:-1])
        if "其他站" in heading and name and case["id"] not in chosen:
            names.setdefault(name.lower(), name)
    return list(names.values())


def roles(session):
    """每一站要測什麼：[{"site", "session", "browser", "only"}, …]，照順序。"""
    sites, snapshot = sites_of(session), list_of(site_of(session))
    return [{"site": site.label, "session": site.session, "browser": site.browser, "only": cases_for(site.label, snapshot) or None} for site in sites]


# ---- 把清單複製到其他站 ----


def list_files(session):
    """產生清單用到的檔案 {位置: 內容}。"""
    tabs = common.read_session(session, "lists", "tabs.json")
    keys = ("index-book", "index-template", *(entry["key"] for entry in tabs["to_capture"] + tabs["to_compare"]))
    files = {}
    for name in ("lists/tabs.json", *(f"lists/raw/{key}.json" for key in keys)):
        with open(os.path.join(session, name), encoding="utf-8") as f:
            files[name] = f.read()
    return files


def why_not_copy(first, site, sha256):
    """這一站不能用第一站的清單的原因。sha256 是第一站清單的雜湊。"""
    configs = [common.read_session(each.session, "config.json") for each in (first, site)]
    if any(configs[0][key] != configs[1][key] for key in TEMPLATES):
        yield (f"「{site.label}」用的公版跟「{first.label}」不同，不能用同一份清單：公版用 sites.py templates 寫在 .env，"
               "各站的設定檔裡不要另外寫，再重新開始")
    path = os.path.join(site.session, LIST)
    if os.path.exists(path) and build_snapshot.content_hash(common.read_json(path)) != sha256:
        yield (f"「{site.label}」已經有不同的清單；確定要換成「{first.label}」的，就刪掉 {common.absolute(path)} 再執行一次，"
               "那一站的計畫要重新確認")


def copy_to(site, files, sha256):
    """把清單寫進這一站，回傳有沒有寫；本來就有相同的清單時不動。清單存檔最後才寫：中途停下的，再執行一次會重新複製。"""
    path = os.path.join(site.session, LIST)
    with common.locked(site.session):
        if os.path.exists(path) and build_snapshot.is_current(site.session, common.read_json(path)):
            return False
        common.write_texts_atomic({os.path.join(site.session, name): text for name, text in files.items()})
        snapshot = build_snapshot.build(site.session)
        if snapshot["sha256"] != sha256:
            raise Refused(f"「{site.label}」用同樣的分頁產生的清單不同，沒有寫入清單；重新開始這次測試，再複製一次")
        common.write_json_atomic(path, snapshot)
    return True


def copy_lists(session):
    """把這一站的清單複製到同一次的其他站，回傳 [{"site", "session", "copied"}, …]。"""
    first = site_of(session)
    others = [site for site in sites_of(session) if site != first]
    snapshot = list_of(first)
    if not build_snapshot.is_current(first.session, snapshot):
        raise Refused(f"「{first.label}」的分頁重新讀過，清單還沒有重新產生：先執行 build_snapshot.py --session {first.session}，再複製")
    sha256, files = build_snapshot.content_hash(snapshot), list_files(first.session)
    problems = [problem for site in others for problem in why_not_copy(first, site, sha256)]
    if problems:
        raise Refused(*problems)
    try:
        return [{"site": site.label, "session": site.session, "copied": copy_to(site, files, sha256)} for site in others]
    except OSError as e:
        raise Refused(common.cannot_write(e)) from e


# ---- 把計畫帶到其他站 ----
# 檢查計畫的程式只有這裡用到，用到時才匯入：開始測試、看各站測什麼、複製清單都用不到它，它有問題時那幾件事照樣能做


def other_site(session, other, option):
    """同一次測試的另一站，資料夾是 other；option 是哪一個參數給的。"""
    found = next((site for site in sites_of(session) if common.same_path(site.session, other) and not common.same_path(other, session)), None)
    if not found:
        raise Refused(f"{option}：{other} 不是這次測試的其他站；各站的資料夾用 runs.py list --session {session} 看")
    return found


def plan_of(site):
    """那一站的計畫，要沒有問題：拿它當其他站的依據，它有問題的話，每一站都要再改一次。"""
    import plan_validate
    if not os.path.exists(os.path.join(site.session, "plan.json")):
        raise Refused(f"「{site.label}」還沒有計畫：先寫好它的 plan.json")
    problems = plan_validate.describe(plan_validate.validate(site.session))
    if problems:
        raise Refused(f"「{site.label}」的計畫還有問題，先改好", *problems)
    return common.read_session(site.session, "plan.json")


def own_parts(path):
    """--file 的內容。這裡只看組得起來的部分，其他寫得對不對由 plan_validate.py 檢查。"""
    try:
        parts = common.read_json(path)
    except (OSError, ValueError) as e:
        raise Refused(f"--file：讀不到 {path}，或不是 JSON（{type(e).__name__}）") from None
    wrong = wrong_keys(parts, OWN_PARTS) + ([key for key in parts if key not in OWN_PARTS] if isinstance(parts, dict) else [])
    if wrong:
        raise Refused(f"--file：{'、'.join(wrong)} 不對；要剛好有 {'、'.join(OWN_PARTS)} 這四個鍵，都是清單，沒有就寫 []；"
                      "providers 的每一筆要有 name，entries 的每一筆要有 id")
    ids = [entry["id"] for entry in parts["entries"]]
    repeated = [item_id for item_id in dict.fromkeys(ids) if ids.count(item_id) > 1]
    if repeated:
        raise Refused(f"--file：entries 裡 {'、'.join(repeated)} 寫了不只一次，看不出要用哪一筆")
    return parts


def plan_for(site, first, plan, parts):
    """site 這一站的計畫：測法用 first 這一站的 plan，其他用 parts。"""
    import plan_validate
    snapshot, given = list_of(site), {entry["id"]: entry for entry in parts["entries"]}
    named, types = cases_for(site.label, snapshot), {provider["name"]: provider["type"] for provider in plan["providers"]}
    chosen = plan["only"] if set(plan["only"] or ()) != set(cases_for(first.label, snapshot)) else None  # 測試人員這次只選幾項的，每一站都一樣
    # 指定在這一站測的，第一站寫的是要在別的站測；照抄的話，這一站等於什麼都沒測
    here = lambda entry: {**entry, "will_test": True, "skip_reason": None} if entry["id"] in named and entry.get("skip_reason") == "other_site" else entry
    made = {
        **plan,
        "members": parts["members"],
        "only": named or chosen,
        "providers": [{**provider, "type": types.get(provider["name"], "")} for provider in parts["providers"]],
        "settings": parts["settings"],
        "entries": list(map(here, {**{entry["id"]: entry for entry in plan["entries"]}, **given}.values())),
    }
    needed = plan_validate.in_scope(made, build_snapshot.index_items(snapshot))
    return {**made, "entries": [entry for entry in made["entries"] if entry["id"] in needed or entry["id"] in given]}


def copy_plan(a):
    """寫好那一站的 plan.json，再檢查一次；輸出與退出碼跟 plan_validate.py 相同。有問題的留著，讓 AI 改。"""
    import plan_validate
    first, site, parts = site_of(a.session), other_site(a.session, a.to, "--to"), own_parts(a.file)
    plan = plan_of(first)
    if build_snapshot.content_hash(list_of(site)) != build_snapshot.content_hash(list_of(first)):
        raise Refused(f"「{site.label}」的清單跟「{first.label}」不同，測法不能照用：先執行 runs.py copy-lists --from {first.session}")
    made = plan_for(site, first, plan, parts)
    with common.locked(site.session):
        try:
            common.write_json_atomic(os.path.join(site.session, "plan.json"), made)
        except OSError as e:
            raise Refused(common.cannot_write(e)) from e
    return plan_validate.main(["--session", site.session])


# ---- 全部站點做到哪裡 ----
# status、sites_report 都會用到這支程式，互相匯入會失敗，所以用到時才匯入


def progress(session):
    """每一站做到哪裡：站名、瀏覽器，加上 status.about_session() 的內容。"""
    import status
    return [{"site": site.label, "browser": site.browser, **status.about_session(site.session)} for site in sites_of(session)]


def write_report(session):
    """全部站點的報告，放在各站資料夾的同一層；回傳它的位置，只有一站時不寫，是 None。"""
    sites = sites_of(session)
    if len(sites) == 1:
        return None
    from sites_report import SitesReport
    run_id = common.read_session(session, "session.json")["run"]["id"]
    path = os.path.join(os.path.dirname(sites[0].session), f"checklist-{run_id}-全部站點.md")
    text = SitesReport(sites).text()
    try:
        common.write_text_atomic(path, text)
    except OSError as e:
        raise Refused(common.cannot_write(e)) from e
    return common.absolute(path)


def show(**result):
    common.emit({"ok": True, **result})
    return common.EXIT_OK


def main(argv=None):
    common.setup_io()
    ap = common.ArgParser(description=__doc__.split("\n")[0])
    actions = ap.add_subparsers(dest="action", required=True)
    p = actions.add_parser("roles", help="每一站要測什麼")
    p.add_argument("--session", required=True, help="這次測試任一站的資料夾")
    p.set_defaults(do=lambda a: show(sites=roles(a.session), named_sites=named_sites(a.session)))
    p = actions.add_parser("copy-lists", help="把第一站的清單複製到其他站")
    p.add_argument("--from", dest="session", required=True, help="第一站的資料夾，清單已經產生好")
    p.set_defaults(do=lambda a: show(sites=copy_lists(a.session)))
    p = actions.add_parser("copy-plan", help="用第一站的測法寫另一站的計畫")
    p.add_argument("--from", dest="session", required=True, help="計畫已經寫好的那一站的資料夾")
    p.add_argument("--to", required=True, help="要寫計畫的那一站的資料夾")
    p.add_argument("--file", required=True, help="那一站自己的部分，JSON 檔（欄位見 runs.py 的檔頭）")
    p.set_defaults(do=copy_plan)
    p = actions.add_parser("list", help="每一站有沒有確認、完成度、還有幾件可以做")
    p.add_argument("--session", required=True, help="這次測試任一站的資料夾")
    p.set_defaults(do=lambda a: show(sites=progress(a.session)))
    p = actions.add_parser("report", help="寫全部站點的報告")
    p.add_argument("--session", required=True, help="這次測試任一站的資料夾")
    p.set_defaults(do=lambda a: show(file=write_report(a.session)))
    a = ap.parse_args(argv)
    try:
        return a.do(a)
    except Refused as e:
        return common.fail(list(e.args))
    except (OSError, ValueError, LookupError, TypeError) as e:
        option = "--from" if a.action.startswith("copy") else "--session"
        return common.fail([f"{option}：{a.session} 不是完整的測試階段資料夾（{type(e).__name__}）"])


if __name__ == "__main__":
    sys.exit(main())
