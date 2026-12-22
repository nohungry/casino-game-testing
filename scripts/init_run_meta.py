#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""init_run_meta.py — 每段開跑前由編排層呼叫，寫入 run-meta.json 的 schema_version 與 flow_kind。

用法：
  python3 scripts/init_run_meta.py --report-dir <dir> --flow-kind spin|live|fishing|other [--extra '{"brand":"…",…}']

為什麼要有它：run-meta 沒有 schema_version 驗證器就當舊資料（只提醒、永遠全綠），新規則不會觸發；flow_kind 是型態分流鍵
（真人／捕魚／other 走注單紀錄閘門），必填、不給預設、不從遊戲名或 game_type 推定。這支腳本讓「版本與型態在每段開跑前一定寫好」
變成一個機械步驟，不靠散文記得。

行為：
  - 建立或補寫 <dir>/run-meta.json：schema_version=2、flow_kind；--extra（JSON object）的其餘鍵一併寫入
    （不得含 schema_version／flow_kind；那兩個只由旗標決定）。
  - 已存在的 run-meta：只補「缺的鍵」，**不覆蓋既有欄**；既有值與要寫的值不同（schema_version、flow_kind 或 --extra 的鍵）→ 報錯退出 2、
    什麼都不寫。相同值＝冪等（可重複呼叫）。
  - 既有 run-meta 壞檔／非 object → 退出 2，不覆蓋。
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
        bad = sorted(k for k in extra if k in ("schema_version", "flow_kind"))
        if bad:
            return die(f"--extra 不得含 {bad}（只由旗標決定）")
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
    want = {"schema_version": SCHEMA_VERSION, "flow_kind": a.flow_kind, **extra}
    sv = meta.get("schema_version", SCHEMA_VERSION)
    if isinstance(sv, bool) or not isinstance(sv, int):
        return die(f"既有 run-meta.json 的 schema_version 型別不對（{sv!r}）：須為整數；不覆蓋，請先修復")
    conflicts = [f"{k}：既有 {meta[k]!r}、要寫 {v!r}" for k, v in want.items() if k in meta and meta[k] != v]
    if conflicts:
        return die("既有 run-meta.json 與要寫的值衝突（不覆蓋既有欄）：" + "；".join(conflicts))
    added = [k for k in want if k not in meta]
    meta = {**meta, **{k: want[k] for k in added}}
    if added or not existed:
        fd, tmp = tempfile.mkstemp(prefix=".run-meta.", suffix=".tmp", dir=os.path.abspath(a.report_dir))
        try:
            with os.fdopen(fd, "w", encoding="utf-8") as f:
                json.dump(meta, f, ensure_ascii=False)
                f.write("\n")
            os.replace(tmp, mp)
        except BaseException:
            if os.path.exists(tmp):
                os.unlink(tmp)
            raise
    if has_rows and "flow_kind" in added:
        print("⚠ 結果檔已有列但 run-meta 原本沒有 flow_kind：本次補寫 flow_kind；請確認既有列確實是這個型態", file=sys.stderr)
    print(f"run-meta.json：schema_version={meta['schema_version']}、flow_kind={meta['flow_kind']}"
          + (f"（新增欄位：{'、'.join(added)}）" if added else "（已是這些值，未改動）"))
    return 0


if __name__ == "__main__":
    sys.exit(main())
