#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""init_run_meta.py — 每段開跑前由編排層呼叫，寫入 run-meta.json 的 schema_version 與 flow_kind。

用法：
  python3 scripts/init_run_meta.py --report-dir <dir> --flow-kind spin|live|fishing|other [--extra '{"brand":"…",…}'] [--game NAME]…

為什麼要有它：只有一種格式（schema_version=2）；run-meta 缺或沒有版本，驗證器與報告一律致命（紅）。flow_kind 是型態分流鍵
（真人／捕魚／other 走注單紀錄閘門），必填、不給預設、不從遊戲名或 game_type 推定。--game 寫出預定要測的清單
（full-game-list.json）：沒有清單報告不得全綠（no_list），清單內的款／桌沒跑到也不綠。這支腳本讓「版本、型態、預定清單在每段開跑前
一定寫好」變成一個機械步驟，不靠散文記得。每日各段一段只測 1 款或 1 桌，就帶一個 --game；該款所有輪次的列共用同一個 list_idx（=清單序，從 1 起）。

行為：
  - 建立或補寫 <dir>/run-meta.json：schema_version=2、flow_kind；--extra（JSON object）的其餘鍵一併寫入
    （不得含 schema_version／flow_kind；那兩個只由旗標決定）。
    其中 stake_mode 只收 sample（抽測）或 lowest（只下最低注），其他值退出 2、什麼都不寫。
  - 已存在的 run-meta：只補「缺的鍵」，**不覆蓋既有欄**；既有值與要寫的值不同（schema_version、flow_kind 或 --extra 的鍵）→ 報錯退出 2、
    什麼都不寫。相同值＝冪等（可重複呼叫）。
  - 既有 run-meta 壞檔／非 object → 退出 2，不覆蓋。
  - --game 同時在 run-meta 寫錨點鍵 "planned_games":[名稱…]（依序對應 idx 1..N；只補不覆蓋、相同冪等、不同退出 2；
    --extra 不得含此鍵）。報告看到這個鍵就視為「init 曾寫預定清單」：清單缺檔、無標記、不可列舉、空、或名稱／順序與錨點不同
    一律擋綠（plan_shape），所有 partial_confirmed 無效，planned_list_idx 被忽略。
  - --game NAME（可重複，順序＝清單序，list_idx 從 1 起）：寫 <dir>/full-game-list.json ＝
    {"games":[{"idx":1,"name":NAME,"nth":0,"source":"init_run_meta"},…]}。source 是正面標記：報告對帶此標記的項目做名稱比對
    （歸到該 list_idx 的每列 name 去頭尾空白後須與預定名逐字相同，否則擋綠）。名稱去頭尾空白、不得為空、不得重複。
    結果檔已有列且尚無清單時帶 --game → 退出 2（預定清單須開跑前寫入，不可事後補）。
    已存在 full-game-list.json：內容相同＝冪等；不同（含壞檔、不可列舉標記檔）→ 退出 2、什麼都不寫、不覆蓋。
    不帶 --game ＝不寫清單（覆蓋判定會因「無清單」擋全綠，除非另行確認）。
  - 沒有 run-meta 但結果檔（games.jsonl）已有列、或 run-meta 缺 schema_version 但結果檔已有列 → 退出 2：這是舊資料，
    不替它補版本（會讓舊列被悄悄改用新規則）。
  - flow_kind 不在枚舉內 → 退出 2。
  - 寫檔用暫存檔＋rename。
退出碼：0 成功（含冪等）；2 輸入或前置條件錯誤（沒寫任何東西）。
"""
import argparse
import json
import os
import sys
import tempfile

SCHEMA_VERSION = 2
FLOW_KINDS = ("spin", "live", "fishing", "other")
STAKE_MODES = ("sample", "lowest")


def _has_rows(path):
    try:
        with open(path, encoding="utf-8") as f:
            return any(ln.strip() for ln in f)
    except FileNotFoundError:
        return False


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("--report-dir", required=True, help="run 目錄（須已存在）")
    ap.add_argument("--flow-kind", required=True, help="型態：" + "／".join(FLOW_KINDS) + "（必填，無預設）")
    ap.add_argument("--extra", default=None, help="額外的 run-meta 欄位（JSON object 字串），不得含 schema_version／flow_kind")
    ap.add_argument("--game", action="append", default=None, metavar="NAME",
                    help="預定要測的款或桌名（可重複；順序＝清單序，list_idx 從 1 起）；寫入 full-game-list.json")
    a = ap.parse_args(argv)

    def die(msg):
        print(f"錯誤（沒有寫入任何東西）：{msg}", file=sys.stderr)
        return 2

    if a.flow_kind not in FLOW_KINDS:
        return die(f"--flow-kind {a.flow_kind!r} 不在枚舉內（{'／'.join(FLOW_KINDS)}）；真人桌別、遊戲名不是型態，"
                   f"需要新型態請先改規格，不要自創值")
    if not os.path.isdir(a.report_dir):
        return die(f"report-dir 不存在：{a.report_dir}")
    extra = {}
    if a.extra is not None:
        try:
            extra = json.loads(a.extra)
        except ValueError as e:
            return die(f"--extra 不是合法 JSON（{e}）")
        if not isinstance(extra, dict):
            return die("--extra 必須是 JSON object")
        bad = sorted(k for k in extra if k in ("schema_version", "flow_kind", "planned_games"))
        if bad:
            return die(f"--extra 不得含 {bad}（只由旗標決定）")
        if "stake_mode" in extra and extra["stake_mode"] not in STAKE_MODES:
            return die(f"--extra 的 stake_mode {extra['stake_mode']!r} 只能是 {'／'.join(STAKE_MODES)}（抽測／只下最低注）；"
                       "寫進去以後本工具不會覆蓋")
    games = None
    if a.game is not None:
        names = [n.strip() for n in a.game]
        if any(not n for n in names):
            return die("--game 的名稱不得為空")
        dup = sorted({n for n in names if names.count(n) > 1})
        if dup:
            return die(f"--game 名稱重複：{dup}（同一款多輪是同一個清單項、同一個 list_idx，不要重複列）")
        games = [{"idx": i, "name": n, "nth": 0, "source": "init_run_meta"} for i, n in enumerate(names, 1)]
    lp = os.path.join(a.report_dir, "full-game-list.json")
    write_list = False
    if games is not None and not os.path.exists(lp) and _has_rows(os.path.join(a.report_dir, "games.jsonl")):
        try:
            with open(os.path.join(a.report_dir, "run-meta.json"), encoding="utf-8") as f:
                _m = json.load(f)
            anchored = isinstance(_m, dict) and "planned_games" in _m
        except Exception:  # noqa: BLE001
            anchored = False
        if anchored:
            return die("清單檔遺失，與 run-meta 錨點對不上，不重建（請保留原清單或開新目錄）")
        return die("預定清單須在開跑前寫入，不可事後補：結果檔已有列且尚無 full-game-list.json；新 run 請用新的 run 目錄")
    if games is not None:
        if os.path.exists(lp):
            try:
                with open(lp, encoding="utf-8") as f:
                    old = json.load(f)
            except Exception as e:  # noqa: BLE001
                return die(f"既有 full-game-list.json 無法解析（{e}）；不覆蓋，請先修復")
            old_games = old.get("games") if isinstance(old, dict) else old
            if old_games != games:
                if isinstance(old, dict) and not old.get("games"):
                    shown = "不可列舉標記檔或空清單（games 缺或為空）：" + json.dumps(old, ensure_ascii=False)[:150]
                else:
                    shown = json.dumps(old_games, ensure_ascii=False)[:200]
                return die("既有 full-game-list.json 與 --game 要寫的清單不同（不覆蓋）；"
                           f"既有：{shown}；要寫：{json.dumps(games, ensure_ascii=False)}")
        else:
            write_list = True
    mp = os.path.join(a.report_dir, "run-meta.json")
    has_rows = _has_rows(os.path.join(a.report_dir, "games.jsonl"))
    meta = {}
    existed = os.path.exists(mp)
    if existed:
        try:
            with open(mp, encoding="utf-8") as f:
                meta = json.load(f)
        except Exception as e:  # noqa: BLE001
            return die(f"既有 run-meta.json 無法解析（{e}）；不覆蓋，請先修復")
        if not isinstance(meta, dict):
            return die("既有 run-meta.json 頂層不是 JSON object；不覆蓋")
    if has_rows and (not existed or "schema_version" not in meta):
        return die(f"{a.report_dir} 的結果檔已有列但沒有 schema_version：這是舊資料，本工具不替它補版本（會讓舊列被改用新規則）；"
                   f"新 run 請用新的 run 目錄")
    if games is not None and has_rows and "planned_games" not in meta:
        return die("預定清單須在開跑前寫入，不可事後補：結果檔已有列、run-meta 沒有 planned_games（不論清單檔在不在）；"
                   "事後補錨點會讓事後清單看起來像預定的；新 run 請用新的 run 目錄")
    want = {"schema_version": SCHEMA_VERSION, "flow_kind": a.flow_kind, **extra}
    if games is not None:
        want["planned_games"] = [g["name"] for g in games]
    sv = meta.get("schema_version", SCHEMA_VERSION)
    if isinstance(sv, bool) or not isinstance(sv, int):
        return die(f"既有 run-meta.json 的 schema_version 型別不對（{sv!r}）：須為整數；不覆蓋，請先修復")
    conflicts = [f"{k}：既有 {meta[k]!r}、要寫 {v!r}" for k, v in want.items() if k in meta and meta[k] != v]
    if conflicts:
        return die("既有 run-meta.json 與要寫的值衝突（不覆蓋既有欄）：" + "；".join(conflicts))
    added = [k for k in want if k not in meta]
    meta = {**meta, **{k: want[k] for k in added}}
    def atomic_write(path, obj):
        fd, tmp = tempfile.mkstemp(prefix=".init-meta.", suffix=".tmp", dir=os.path.abspath(a.report_dir))
        try:
            with os.fdopen(fd, "w", encoding="utf-8") as f:
                json.dump(obj, f, ensure_ascii=False)
                f.write("\n")
            os.replace(tmp, path)
        except BaseException:
            if os.path.exists(tmp):
                os.unlink(tmp)
            raise

    if write_list:
        atomic_write(lp, {"games": games})
    if added or not existed:
        atomic_write(mp, meta)
    if has_rows and "flow_kind" in added:
        print("⚠ 結果檔已有列但 run-meta 原本沒有 flow_kind：本次補寫 flow_kind；請確認既有列確實是這個型態", file=sys.stderr)
    print(f"run-meta.json：schema_version={meta['schema_version']}、flow_kind={meta['flow_kind']}"
          + (f"（新增欄位：{'、'.join(added)}）" if added else "（已是這些值，未改動）"))
    if games is not None:
        print(f"full-game-list.json：{len(games)} 項（{'、'.join(g['name'] for g in games)}）" + ("" if write_list else "（已是相同內容，未改動）"))
    elif "planned_games" in meta:
        print(f"已有預定清單（planned_games={meta['planned_games']}）；本次未帶 --game，未改動清單")
    else:
        print("提醒：未帶 --game，沒有預定清單；報告會因「無清單」不算全綠。每日單款／單桌段請帶 --game")
    return 0


if __name__ == "__main__":
    sys.exit(main())
