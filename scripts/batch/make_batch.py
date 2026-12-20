#!/usr/bin/env python3
"""make_batch.py — 從清單取下一批要跑的款，把代碼清單填進批次腳本樣板，輸出可直接執行的批次腳本。

用法：
  python3 scripts/batch/make_batch.py --list <full-game-list.json> --results <games.jsonl> \\
      --template <batch-runner.tpl.js> --out <batch-runner.js> [-n 8] [--placeholder __CODES__]

清單檔（頂層 list 或 {"games":[…]}）每項至少要有整數 `idx`（清單序）、`name`；`code` 可為 null。
樣板裡的佔位字串會被換成 JSON 陣列 `[[code, name, idx], …]`（`idx`＝清單序，回傳給 append_batch 時要寫成 `list_idx`）。

「已跑」不看有沒有這列，看 status（有紀錄不等於有覆蓋，見 CLAUDE.md 判準設計原則 7）。逐款（同一 list_idx 的所有列）判定：
  done        任何一列是乾淨通過（PASS）                            → 不再跑
  conditional 沒有乾淨通過，但有附條件通過（未結算、等後台確認、異常備註、補測後才過…）
                                                                    → 不重跑（下注已成立），逐 status 印出清單與款數
  rerun       所有列的 status 都在「確定沒下注」白名單內            → 排進待跑（會重跑）
  excluded    其餘（含下注未確認、卡住重開、讀不到餘額、未知狀態…）→ 不自動重跑，逐 status 印出清單與排除數
  pending     完全沒有該款的列                                      → 排進待跑
重跑會再下一次注，所以白名單只放「有明確定義、確定沒下注」的 status（見 RERUN_SAFE_STATUSES）。
任何一列落在白名單之外，整款就不自動重跑——可能已扣錢，重跑＝重複下注，要由人看過再決定。

資料不完整時一律拒絕（不猜）：結果檔有壞行、或有列缺整數 list_idx（無法歸屬，可能讓已下注的款被當成沒跑）→ 退出碼 2。
退出碼：0 正常（含 ALL_DONE）；2 參數／輸入錯誤。
"""
import argparse
import json
import os
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(HERE, "..", "..", ".claude", "skills", "qa-report"))
from report_common import CLEAN_PASS, CONDITIONAL_PASS, classify_status, lkey, load_game_list, load_jsonl_ex  # noqa: E402

# 「確定沒下注」的 status 白名單（正面列舉；不在此表的一律不自動重跑）。
#   LOAD_FAIL      遊戲載入逾時、沒進到下注步驟（game-batch-runner.md「進入」步驟定義）
#   BET_NOT_PLACED 有正面證據沒下注（立即扣款與投注紀錄兩欄皆 false）
# 刻意不放：
#   BET_UNCONFIRMED／PASS_UNSETTLED／PASS_PENDING_BO／STUCK_RECOVERED／BAL_UNREADABLE／OOPS_UNRECOVERED
#       可能已扣錢或狀態不明；
#   BLOCKED／LAUNCH_BLOCKED／BLOCKED_VENDOR／FAIL 等      文件沒有「確定未進場」的定義，歷史上有被拿來裝多種情況；
#   DRY_RUN／LAUNCH_OK／SKIPPED_BET_LIMIT／ABORT_*        不是失敗重試的對象（本來就沒打算下注或已判定不可跑）。
RERUN_SAFE_STATUSES = frozenset({"LOAD_FAIL", "BET_NOT_PLACED"})


def read_results(path):
    """回傳 {list_idx: [status, …]}。壞行或缺 list_idx 的列＝無法保證覆蓋判定，拒絕。"""
    if not os.path.exists(path):
        return {}
    rows, bad = load_jsonl_ex(path)
    if bad:
        raise ValueError(f"結果檔有 {bad} 行壞資料（已在上方列出），無法判定哪些款跑過；先修復再執行（不猜）。")
    out = {}
    orphan = []
    for n, r in enumerate(rows, 1):
        k = lkey(r.get("list_idx"))
        if k is None:
            orphan.append((r.get("idx"), r.get("status")))
            continue
        out.setdefault(k, []).append(r.get("status"))
    if orphan:
        raise ValueError(f"結果檔有 {len(orphan)} 列缺整數 list_idx（無法歸屬到清單，例：idx/status={orphan[:3]}）；"
                         f"這些款可能已下注，先補 list_idx 再執行，否則會被當成沒跑而重複下注。")
    return out


def classify_game(statuses):
    """statuses＝該款所有列的 status。回傳 'pending'｜'done'｜'conditional'｜'rerun'｜'excluded'。"""
    if not statuses:
        return "pending"
    if any(classify_status(s) == CLEAN_PASS for s in statuses):
        return "done"
    if any(classify_status(s) == CONDITIONAL_PASS for s in statuses):
        return "conditional"
    if all(isinstance(s, str) and s.strip() in RERUN_SAFE_STATUSES for s in statuses):
        return "rerun"
    return "excluded"


def plan(games, results, n):
    """回傳 dict：todo（本批）、counts、excluded（{status: [idx…]}）、remaining（尚未做完且可自動做的款數）。"""
    buckets = {"pending": [], "done": [], "conditional": [], "rerun": [], "excluded": []}
    for g in games:
        k = lkey(g.get("idx"))
        buckets[classify_game(results.get(k, []))].append(g)
    queue = buckets["pending"] + buckets["rerun"]
    queue.sort(key=lambda g: lkey(g.get("idx")))     # 依清單序，重跑不插隊也不被遺忘
    todo = queue[:n]
    def by_status(bucket):
        out = {}
        for g in buckets[bucket]:
            k = lkey(g.get("idx"))
            sts = sorted({str(s).strip() if isinstance(s, str) else repr(s) for s in results.get(k, [])})
            out.setdefault("/".join(sts), []).append(k)
        return out
    return {"todo": todo, "buckets": buckets, "excluded": by_status("excluded"),
            "conditional": by_status("conditional"), "queue_len": len(queue)}


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("--list", required=True, help="清單檔 full-game-list.json")
    ap.add_argument("--results", required=True, help="結果檔 games.jsonl（不存在視為尚未跑過）")
    ap.add_argument("--template", required=True, help="批次腳本樣板")
    ap.add_argument("--out", required=True, help="輸出的批次腳本路徑")
    ap.add_argument("-n", "--count", type=int, default=8, help="本批款數（預設 8）")
    ap.add_argument("--placeholder", default="__CODES__", help="樣板內要被取代的佔位字串")
    a = ap.parse_args(argv)
    if a.count < 1:
        print("-n 必須 >= 1", file=sys.stderr); return 2
    try:
        games = load_game_list(a.list)
        if games is None:
            print(f"找不到清單檔 {a.list}", file=sys.stderr); return 2
        bad = [g for g in games if lkey(g.get("idx")) is None]
        if bad:
            print(f"清單有 {len(bad)} 項缺整數 idx，無法判定已跑與否；先修清單。", file=sys.stderr); return 2
        idxs = [lkey(g.get("idx")) for g in games]
        if len(set(idxs)) != len(idxs):
            print("清單 idx 有重複，無法判定已跑與否；先修清單。", file=sys.stderr); return 2
        results = read_results(a.results)
        with open(a.template, encoding="utf-8") as f:
            tpl = f.read()
    except (ValueError, OSError) as e:
        print(f"輸入錯誤：{e}", file=sys.stderr); return 2
    if a.placeholder not in tpl:
        print(f"樣板裡找不到佔位字串 {a.placeholder!r}；沒寫出任何檔。", file=sys.stderr); return 2

    p = plan(games, results, a.count)
    stray = sorted(set(results) - set(idxs))
    todo = p["todo"]
    nb = {k: len(v) for k, v in p["buckets"].items()}
    ex_total = sum(len(v) for v in p["excluded"].values())
    cond_total = sum(len(v) for v in p["conditional"].values())
    print(f"清單 {len(games)} 款：乾淨通過 {nb['done']}、附條件通過（不重跑）{cond_total}、待跑 {nb['pending']}、"
          f"可重跑（確定沒下注）{nb['rerun']}、不自動重跑 {ex_total}")
    if p["conditional"]:
        print(f"附條件通過（下注已成立，不重跑；需另行處理保留條件）共 {cond_total} 款：")
        for sts, ids in sorted(p["conditional"].items()):
            print(f"   [{sts}] {len(ids)} 款：list_idx {sorted(ids)}")
    if p["excluded"]:
        print(f"🔴 不自動重跑（可能已扣錢，重跑＝重複下注，需人判斷）共 {ex_total} 款：")
        for sts, ids in sorted(p["excluded"].items()):
            print(f"   [{sts}] {len(ids)} 款：list_idx {sorted(ids)}")
    if stray:
        print(f"⚠ 結果檔有 {len(stray)} 個 list_idx 不在清單內：{stray[:10]}（不影響本批，請確認清單是否換過）")
    if not todo:
        print("ALL_DONE" + ("（但仍有不自動重跑的款，見上）" if ex_total else ""))
        return 0
    rr = [lkey(g["idx"]) for g in todo if results.get(lkey(g["idx"]))]
    codes = json.dumps([[g.get("code"), g.get("name"), lkey(g["idx"])] for g in todo], ensure_ascii=False)
    with open(a.out, "w", encoding="utf-8") as f:
        f.write(tpl.replace(a.placeholder, codes))
    print(f"本批 {len(todo)} 款：list_idx {[lkey(g['idx']) for g in todo]}"
          + (f"（其中重跑 {len(rr)} 款：{rr}）" if rr else ""))
    print(f"本批後剩餘可自動執行 {p['queue_len'] - len(todo)} 款")
    return 0


if __name__ == "__main__":
    sys.exit(main())
