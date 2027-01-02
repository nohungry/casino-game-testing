#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""session_init.py — 開始一次清單測試：檢查設定檔與連結，每一站建立一個資料夾。

用法：
  python3 scripts/checklist/session_init.py --env <設定檔> [--env <設定檔> …] [--order one_by_one|together]
      --mode regression|new_provider [--platform PC|MOBILE] --book <表單連結> --images <雲端資料夾連結>|none [--root reports]
  python3 scripts/checklist/session_init.py --add-to <這次測試任一站的資料夾> --env <設定檔> [--env <設定檔> …]

--env：一站一個，照要跑的順序；sites.py list 的 env 就是。--order：one_by_one 一站一站跑（預設），together 同時跑。
--mode：regression 是回歸測試，new_provider 是新遊戲商。--book：測試人員提供的這間遊戲商的表單（試算表連結）。
--platform：PC 電腦版（預設），MOBILE 手機版。兩種各開一次測試，結果各填全檢表自己的那一欄。手機版的瀏覽器只有一個，只能一站一站跑。
--images：放 Bug 截圖的雲端資料夾；測試人員說沒有就寫 none，Bug 只寫文字。

做的事：
  1. 檢查設定檔（規則見 config.py）與兩個連結；有問題就一次全部列出，不建立任何東西。
     表單不能是全檢表公版那一本：結果會填進表單，公版是大家共用的。同一站不能給兩次，兩站的主機名也不能相同。
  2. 每一站建立 <root>/checklist-<年月日>-<時分>-<站點>。這個時間已經用過時，全部的站都改成 checklist-<年月日>-<時分>-2-<站點>、-3-…，
     不動原本的。
  3. 在每一個裡面寫入 config.json（那一站的有效設定）與 session.json（建立時間、測試種類、平台、表單、設定檔的位置、放截圖的資料夾、
     這次要跑哪幾站），並建立空的 lists/raw、evidence、audit。有一個寫不進去，就把這次建立的全部刪掉。

--add-to：測到一半加站，加在同一次測試的最後面。測試種類、平台、表單、放截圖的資料夾、跑的順序都跟原本的相同，不能另外給；
  公版也要相同，已經在這次測試裡的站、主機名相同的站都不能加。瀏覽器接著往後排。每一站 session.json 的 run 一起更新，
  有一個寫不進去，就刪掉新建的資料夾，原本的都不變。加好以後，新的站用 runs.py copy-lists 複製清單、copy-plan 寫計畫。

最後一行輸出 {"ok": true, "session": "<第一站資料夾的絕對路徑>", "sessions": [{"site", "session", "browser"}, …]}；sessions 是這次的全部站點，browser 是那一站用哪一個瀏覽器。
退出碼：0 成功；2 輸入不對（沒有建立任何東西）。
"""
import itertools
import os
import re
import shutil
import sys

import common
import config
import runs
from common import Refused

MODES = ("regression", "new_provider")
FOLDERS = ("lists/raw", "evidence", "audit")  # 讀到的清單分頁、截圖、複查包


def read_images(text):
    """--images 的值，回傳（資料夾, 問題）；none 是沒有資料夾。"""
    try:
        return (None if text == "none" else config.parse_folder(text.strip())), []
    except ValueError as e:
        return None, [f"--images：{e}"]


def read_sites(paths, images):
    """各站的有效設定，回傳（[有效設定, …], 全部的問題）。"""
    loaded = [config.load(path, images) for path in paths]
    problems = [f"{path}：{problem}" for path, (_, found) in zip(paths, loaded) for problem in found]
    if problems:
        print(config.WRITTEN_BY, file=sys.stderr)
    return [effective for effective, _ in loaded if effective], problems


def same_site_problems(sites):
    """同一站給了兩次，或兩站的主機名相同：會在同一個後台改兩次設定，結果也分不出是哪一站的。sites 是各站有效設定的 site。"""
    for one, other in itertools.combinations(sites, 2):
        hosts = config.shared_hosts(one, other)
        if config.same_label(one["label"], other["label"]):
            yield f"--env：「{one['label']}」給了不只一次，或已經在這次測試裡；一站只能有一次"
        elif hosts:
            yield f"--env：「{one['label']}」與「{other['label']}」的主機名相同（{'、'.join(hosts)}）；是同一站就只給一次，填錯了就用 sites.py add --replace 更正"


def book_problems(link, sites):
    """--book 有什麼不對。sites 是各站的有效設定。"""
    book = config.sheet_link(link)
    if not book:
        return [f"--book：要填試算表的連結，{config.WHICH_LINK}：{config.SHEET_FORM}"]
    if any(book["book_id"] == site["template_book"]["id"] for site in sites):
        return ["--book：這是設定檔裡的全檢表公版，不是這間遊戲商的表單；結果會填進表單，請另外提供一本"]
    return []


def new_id(root, created_at):
    """這次測試的編號，取自建立時間；root 裡已經有同一個編號的資料夾時，後面加 -2、-3…。"""
    digits = re.sub("[^0-9]", "", created_at)
    first, names = f"{digits[:8]}-{digits[8:12]}", os.listdir(root)
    numbers = itertools.chain([first], (f"{first}-{n}" for n in itertools.count(2)))
    return next(number for number in numbers if not any(name.startswith(f"checklist-{number}-") for name in names))


def create(root, order, sites, infos):
    """開始一次測試，回傳 [runs.Site, …]。sites 是各站的有效設定，infos 是各站 session.json 除了 run 以外的內容。"""
    os.makedirs(root, exist_ok=True)
    return make_folders(root, {"id": new_id(root, infos[0]["created_at"]), "order": order, "sessions": []}, sites, infos)


def make_folders(root, run, sites, infos):
    """在 run 的最後面加上 sites 各站、建立它們的資料夾，回傳這次測試的全部站點 [runs.Site, …]。有一個寫不進去，就全部跟原本一樣。"""
    before = {path: common.read_json(path) for path in (os.path.join(root, each["folder"], "session.json") for each in run["sessions"])}
    added = [{"site": site["site"]["label"], "folder": f"checklist-{run['id']}-{site['site']['label']}", "browser": runs.browser_for(run["order"], n, infos[0]["platform"])}
             for n, site in enumerate(sites, len(before))]
    run, made = {**run, "sessions": [*run["sessions"], *added]}, []
    try:
        for each, site, info in zip(added, sites, infos):
            session = os.path.join(root, each["folder"])
            os.mkdir(session)
            made.append(session)
            fill_folder(session, site, {**info, "run": run})
        common.write_texts_atomic({path: common.json_text({**info, "run": run}) for path, info in before.items()})
    except BaseException:
        for session in made:  # 不留下建到一半的資料夾
            shutil.rmtree(session, ignore_errors=True)
        common.write_texts_atomic({path: common.json_text(info) for path, info in before.items() if common.read_json(path) != info})  # 已經加進去的拿掉，不然那一站會找不到資料夾
        raise
    return runs.sites_of(made[0])


def fill_folder(session, effective, info):
    """在新建的資料夾裡建立子資料夾與兩個設定檔。session.json 最後寫：有它的資料夾才算建立完成。"""
    for folder in FOLDERS:
        os.makedirs(os.path.join(session, folder))
    common.write_json_atomic(os.path.join(session, "config.json"), effective)
    common.write_json_atomic(os.path.join(session, "session.json"), info)


def add_sites(session, paths):
    """--add-to：在 session 那一次測試裡再加幾站，回傳全部站點 [runs.Site, …]。paths 是新的站的設定檔。"""
    own, info = runs.site_of(session), common.read_session(session, "session.json")
    if "run" not in info:
        raise Refused(f"--add-to：{session} 是舊版建立的，沒有記這次要跑哪幾站，不能加站；另外開始一次測試")
    first = runs.sites_of(session)[0]
    with common.locked(first.session):  # 兩支程式同時加站，後寫的會蓋掉先寫的
        before = [common.read_session(site.session, "config.json") for site in runs.sites_of(session)]
        sites, problems = read_sites(paths, info["images"])
        problems += same_site_problems([site["site"] for site in (*before, *sites)])
        problems += [f"--env：「{site['site']['label']}」用的公版跟「{first.label}」不同，不能加在同一次測試：公版寫在 .env（用 sites.py templates），它的設定檔裡不要另外寫；"
                     ".env 的公版在這次測試開始以後換過的，另外開始一次測試"
                     for site in sites if any(site[key] != before[0][key] for key in runs.TEMPLATES)]
        if problems:
            raise Refused(*problems)
        about = {"schema": 1, "created_at": common.now_ts(), "mode": info["mode"], "platform": common.platform_of(session), "book": info["book"], "images": info["images"]}
        run = common.read_session(first.session, "session.json")["run"]
        return make_folders(os.path.dirname(own.session), run, sites, [{**about, "env_path": common.absolute(path)} for path in paths])


def do_add(a):
    try:
        return finish(add_sites(a.add_to, a.env))
    except Refused as e:
        return common.fail(list(e.args))
    except FileExistsError as e:
        return common.fail([f"{common.absolute(e.filename)} 已經有了，沒有加站；裡面沒有要留的結果，就刪掉再執行一次"])
    except OSError as e:
        return common.fail([f"--add-to：讀不到或寫不進 {common.absolute(e.filename2 or e.filename or a.add_to)}（{e.strerror}）；沒有加站，排除以後再執行一次"])
    except (ValueError, LookupError, TypeError) as e:
        return common.fail([f"--add-to：{a.add_to} 不是完整的測試階段資料夾（{type(e).__name__}）"])


def finish(sites):
    """印出這次的全部站點 [runs.Site, …]。"""
    common.emit({"ok": True, "session": sites[0].session, "sessions": [{"site": site.label, "session": site.session, "browser": site.browser} for site in sites]})
    return common.EXIT_OK


def main(argv=None):
    common.setup_io()
    ap = common.ArgParser(description=__doc__.split("\n")[0])
    ap.add_argument("--env", required=True, action="append", help="一站的設定檔，檔名是 .env 或 .env.<站點>；可重複，照要跑的順序")
    ap.add_argument("--add-to", help="加在這一次測試裡：它任一站的資料夾。用這個時，下面的都不用給")
    ap.add_argument("--order", choices=runs.ORDERS, help="one_by_one 一站一站跑（預設）；together 同時跑")
    ap.add_argument("--mode", choices=MODES, help="regression 回歸測試；new_provider 新遊戲商")
    ap.add_argument("--platform", choices=common.PLATFORMS, help="PC 電腦版（預設）；MOBILE 手機版，只能一站一站跑")
    ap.add_argument("--book", help="這間遊戲商的表單（試算表連結）")
    ap.add_argument("--images", help="放 Bug 截圖的雲端資料夾連結；沒有就寫 none")
    ap.add_argument("--root", help="資料夾建立在哪裡（預設 reports）")
    a = ap.parse_args(argv)
    given = [option for option in ("--mode", "--platform", "--book", "--images", "--order", "--root") if getattr(a, option[2:]) is not None]
    if a.add_to and given:
        ap.error(f"--add-to 是加在同一次測試裡，這些都跟原本的相同，不用給：{'、'.join(given)}")
    if a.add_to:
        return do_add(a)
    missing = [option for option in ("--mode", "--book", "--images") if option not in given]
    if missing:
        ap.error(f"少了 {'、'.join(missing)}")
    if a.platform == "MOBILE" and a.order == "together":
        ap.error("--order：手機版的瀏覽器只有一個，只能一站一站跑（one_by_one）")

    images, wrong_images = read_images(a.images)
    sites, wrong_settings = read_sites(a.env, images)
    problems = [*wrong_settings, *same_site_problems([site["site"] for site in sites]), *book_problems(a.book, sites), *wrong_images]
    if problems:
        return common.fail(problems)

    about = {"schema": 1, "created_at": common.now_ts(), "mode": a.mode, "platform": a.platform or "PC", "book": {"id": config.sheet_link(a.book)["book_id"]}}
    infos = [{**about, "env_path": common.absolute(path), "images": images} for path in a.env]
    root = a.root or "reports"
    try:
        return finish(create(root, a.order or runs.ORDERS[0], sites, infos))
    except OSError as e:
        return common.fail([f"--root：沒辦法在 {root} 建立資料夾或寫入檔案（{e.strerror}）；什麼都沒有留下，排除以後再執行一次"])


if __name__ == "__main__":
    sys.exit(main())
