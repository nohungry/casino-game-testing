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
  rerun       所有列都是白名單 status「且證據欄相符」、且白名單列少於 2 筆   → 排進待跑（會重跑）
  excluded    其餘（含下注未確認、卡住重開、讀不到餘額、未知狀態、證據不符、已達重試上限…）
                                                                    → 不自動重跑，逐 status 與原因印出清單與排除數
  pending     完全沒有該款的列                                      → 排進待跑（排在 rerun 前面）
重跑會再下一次注，所以白名單只放「有明確定義、確定沒下注」的 status（見 RERUN_SAFE_STATUSES），且每一列都要有證據：
  判準只有一個述詞：scripts/batch/_rerun.py 的 rerun_problem（append_batch 共用同一個）。欄位與「沒下注值」見該檔檔頭：
  bet_debited／bet_record_seen（BET_NOT_PLACED 須皆 false，LOAD_FAIL 允許 false／null）、betid 須空、rec_count 不得增加、
  immediate_bal 不得比 before_bal 低、BET_NOT_PLACED 的 before／after 須相等、LOAD_FAIL 有 spin_time 不重跑（都不看 delta）。
  run-meta schema_version 不是 2（舊資料）→ BET_NOT_PLACED 一律不自動重跑。
適用範圍：電子、一款一輪、有餘額可驗；真人、捕魚等以遊戲內／平台紀錄為閘門的型態不適用。
重試上限：同一款白名單列達 2 筆（原跑＋1 次重試）就不再自動重跑，歸「不自動重跑」並列清單，由人決定。
任何一列落在白名單之外，整款就不自動重跑——可能已扣錢，重跑＝重複下注，要由人看過再決定。
run-meta.json 預設讀 --results 所在目錄，可用 --report-dir 指定；找不到會印出找的是哪個路徑，並視同舊資料。
上一批的保護：每次寫出批次腳本時，另寫 sidecar（<results>.make_batch.json，綁結果檔；記本批 list_idx 與當時結果檔最大 idx）。
下次執行若 sidecar 裡有款在結果檔沒有 idx 更大的新列（批次回傳遺失、或 append 被拒收——那些款可能已下注；含重試批），停下（退出 2）並列出款號；要先 append 或查遊戲內紀錄補列，
確認後才能用 --ack-missing-batch 放行（會印出放行的款號）。--out 不得與 --template／--list／--results 同一路徑。

資料不完整時一律拒絕（不猜）：結果檔有壞行、或有列缺整數 list_idx（無法歸屬，可能讓已下注的款被當成沒跑）、
結果檔有不在清單內的 list_idx、或同 list_idx 的 code 與清單不符（清單換過）→ 退出碼 2。
ALL_DONE 時若 --out 檔已存在（上一批腳本），會刪除並印出，避免誤重跑。
退出碼：0 正常（含 ALL_DONE）；2 參數／輸入錯誤。
"""
import argparse
import json
import os
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(HERE, "..", "..", ".claude", "skills", "qa-report"))
sys.path.insert(0, HERE)
from _rerun import RERUN_SAFE_STATUSES, rerun_problem  # noqa: E402
from report_common import CLEAN_PASS, CONDITIONAL_PASS, classify_status, lkey, load_game_list, load_jsonl_ex  # noqa: E402

# 「確定沒下注」的 status 白名單（正面列舉；不在此表的一律不自動重跑）。
#   LOAD_FAIL      遊戲載入逾時、沒進到下注步驟（game-batch-runner.md「進入」步驟定義）
#   BET_NOT_PLACED 有正面證據沒下注（立即扣款與投注紀錄兩欄皆 false）
# 刻意不放：
#   BET_UNCONFIRMED／PASS_UNSETTLED／PASS_PENDING_BO／STUCK_RECOVERED／BAL_UNREADABLE／OOPS_UNRECOVERED
#       可能已扣錢或狀態不明；
#   BLOCKED／LAUNCH_BLOCKED／BLOCKED_VENDOR／FAIL 等      文件沒有「確定未進場」的定義，歷史上有被拿來裝多種情況；
#   DRY_RUN／LAUNCH_OK／SKIPPED_BET_LIMIT／ABORT_*        不是失敗重試的對象（本來就沒打算下注或已判定不可跑）。


REPEAT_CAP = 2     # 同款白名單列達此數（原跑＋1 次重試）就不再自動重跑


def rerun_evidence_problem(row, schema2):
    """白名單 status 的這一列證據是否相符（唯一述詞在 _rerun.py）。回傳 None＝可重跑；否則回傳給人看的原因。"""
    pr = rerun_problem(row, row.get("status"), schema2)
    return None if pr is None else f"證據不符：{pr[2]}" if pr[0] not in ("status", "run-meta") else pr[2]


def read_results(path, games=None):
    """回傳 {list_idx: [整列, …]}。壞行、缺 list_idx、不在清單內、code 與清單不符＝無法保證覆蓋判定，拒絕。"""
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
        out.setdefault(k, []).append(r)
    if orphan:
        raise ValueError(f"結果檔有 {len(orphan)} 列缺整數 list_idx（無法歸屬到清單，例：idx/status={orphan[:3]}）；"
                         f"這些款可能已下注，先補 list_idx 再執行，否則會被當成沒跑而重複下注。")
    if games is not None:
        by = {lkey(g.get("idx")): g for g in games}
        stray = sorted(set(out) - set(by))
        if stray:
            raise ValueError(f"結果檔有 {len(stray)} 個 list_idx 不在清單內：{stray[:10]}；清單可能換過，"
                             f"已跑判定會張冠李戴，先確認清單與結果檔是否同一批再執行。")
        for k, rs in out.items():
            lc = by[k].get("code")
            for r in rs:
                rcde = r.get("code")
                if lc is not None and rcde is not None and str(lc) != str(rcde):
                    raise ValueError(f"list_idx={k} 的 code 不符：結果檔 idx={r.get('idx')} 是 {rcde!r}、清單是 {lc!r}；"
                                     f"清單可能換過，先確認再執行。")
    return out


def read_schema2(report_dir):
    """回傳 (是否 schema_version==2, 說明)。run-meta.json 在 report_dir；不存在、壞檔、版本不符＝舊資料，說明裡寫出路徑與原因。"""
    mp = os.path.join(report_dir, "run-meta.json")
    if not os.path.exists(mp):
        return False, f"找不到 {mp}"
    try:
        with open(mp, encoding="utf-8") as f:
            v = json.load(f).get("schema_version")
    except Exception as e:  # noqa: BLE001
        return False, f"{mp} 無法解析（{e}）"
    if v == 2 and not isinstance(v, bool):
        return True, ""
    return False, f"{mp} 的 schema_version 是 {v!r}，不是 2"


def classify_game(rows, schema2):
    """rows＝該款所有列（dict）。回傳 (bucket, reason)；bucket：'pending'｜'done'｜'conditional'｜'rerun'｜'excluded'。
    reason 只在 excluded 且屬「白名單 status 但被擋下」時有值。"""
    if not rows:
        return "pending", None
    sts = [r.get("status") for r in rows]
    if any(classify_status(s) == CLEAN_PASS for s in sts):
        return "done", None
    if any(classify_status(s) == CONDITIONAL_PASS for s in sts):
        return "conditional", None
    if not all(isinstance(s, str) and s.strip() in RERUN_SAFE_STATUSES for s in sts):
        return "excluded", None
    problems = [p for p in (rerun_evidence_problem(r, schema2) for r in rows) if p]
    if problems:
        return "excluded", problems[0]
    if len(rows) >= REPEAT_CAP:
        return "excluded", f"已達重試上限（白名單列 {len(rows)} 筆，原跑＋1 次重試）"
    return "rerun", None


def plan(games, results, n, schema2=True):
    """回傳 dict：todo（本批）、buckets、excluded／conditional（{標籤: [idx…]}）、queue_len。待跑排在重跑前面。"""
    buckets = {"pending": [], "done": [], "conditional": [], "rerun": [], "excluded": []}
    reasons = {}
    for g in games:
        k = lkey(g.get("idx"))
        b, why = classify_game(results.get(k, []), schema2)
        buckets[b].append(g)
        if why:
            reasons[k] = why
    key = lambda g: lkey(g.get("idx"))
    queue = sorted(buckets["pending"], key=key) + sorted(buckets["rerun"], key=key)   # 沒跑過的先，重跑殿後
    todo = queue[:n]
    def by_status(bucket):
        out = {}
        for g in buckets[bucket]:
            k = lkey(g.get("idx"))
            sts = sorted({str(r.get("status")).strip() if isinstance(r.get("status"), str) else repr(r.get("status"))
                          for r in results.get(k, [])})
            label = "/".join(sts) + (f"｜{reasons[k].split('：')[0]}" if k in reasons else "")
            out.setdefault(label, []).append(k)
        return out
    return {"todo": todo, "buckets": buckets, "excluded": by_status("excluded"),
            "conditional": by_status("conditional"), "queue_len": len(queue), "reasons": reasons}


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("--list", required=True, help="清單檔 full-game-list.json")
    ap.add_argument("--results", required=True, help="結果檔 games.jsonl（不存在視為尚未跑過）")
    ap.add_argument("--template", required=True, help="批次腳本樣板")
    ap.add_argument("--out", required=True, help="輸出的批次腳本路徑")
    ap.add_argument("-n", "--count", type=int, default=8, help="本批款數（預設 8）")
    ap.add_argument("--placeholder", default="__CODES__", help="樣板內要被取代的佔位字串")
    ap.add_argument("--report-dir", help="run-meta.json 所在目錄（預設＝--results 所在目錄）")
    ap.add_argument("--ack-missing-batch", action="store_true",
                    help="放行「上一批腳本的款在結果檔完全沒有列」（要先確認那些款沒下注或已人工補列）")
    a = ap.parse_args(argv)
    if a.count < 1:
        print("-n 必須 >= 1", file=sys.stderr); return 2
    outp = os.path.realpath(a.out)
    for nm, pth in (("--template", a.template), ("--list", a.list), ("--results", a.results)):
        if os.path.realpath(pth) == outp:
            print(f"--out 不得與 {nm} 同一路徑（{a.out}）；會覆蓋輸入。", file=sys.stderr); return 2
    if not os.path.isdir(os.path.dirname(outp)):
        print(f"--out 的目錄不存在：{os.path.dirname(outp)}", file=sys.stderr); return 2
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
        results = read_results(a.results, games)
        with open(a.template, encoding="utf-8") as f:
            tpl = f.read()
    except (ValueError, OSError) as e:
        print(f"輸入錯誤：{e}", file=sys.stderr); return 2
    if a.placeholder not in tpl:
        print(f"樣板裡找不到佔位字串 {a.placeholder!r}；沒寫出任何檔。", file=sys.stderr); return 2

    if not os.path.exists(a.results):
        print(f"結果檔不存在（{a.results}），視為第一批")
    report_dir = a.report_dir or os.path.dirname(os.path.abspath(a.results))
    schema2, meta_why = read_schema2(report_dir)
    sidecar = a.results + ".make_batch.json"      # 綁結果檔（同一份結果檔不論 --out 換不換名都會觸發）
    if os.path.exists(sidecar):
        try:
            with open(sidecar, encoding="utf-8") as f:
                sc = json.load(f)
            prev_batch = [lkey(x) for x in sc["list_idx"]]
            max_idx = sc["max_idx"]
            assert isinstance(max_idx, int) and not isinstance(max_idx, bool)
        except Exception as e:  # noqa: BLE001
            print(f"上一批的 sidecar {sidecar} 無法解析（{type(e).__name__}）；無法確認上一批款是否已併入結果檔，先修復或刪除它（確認過再刪）。", file=sys.stderr)
            return 2
        def has_new_row(k):
            return any(isinstance(r.get("idx"), int) and not isinstance(r.get("idx"), bool) and r["idx"] > max_idx
                       for r in results.get(k, []))
        missing = sorted(k for k in prev_batch if k is not None and not has_new_row(k))
        if missing:
            if not a.ack_missing_batch:
                print(f"上一批腳本的款在結果檔沒有新列（idx > {max_idx}）：list_idx {missing}。批次回傳可能遺失，或 append 被拒收——"
                      f"這些款可能已下注，直接往下做會把它們當成待跑而重複下注。先到遊戲內投注紀錄（或後台）確認並用 append_batch 補列；"
                      f"確認都沒下注後，加 --ack-missing-batch 放行。沒有寫出任何檔。", file=sys.stderr)
                return 2
            print(f"🔴 已用 --ack-missing-batch 放行：上一批的 list_idx {missing} 結果檔仍沒有新列（請確認過它們沒下注）")
    p = plan(games, results, a.count, schema2)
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
    if p["reasons"]:
        print("🔴 這些款有白名單 status、卻因下列原因不自動重跑（不是「可能已扣錢」，是證據不符／舊資料／已達上限）：")
        for k, why in sorted(p["reasons"].items()):
            print(f"   list_idx {k}：{why}")
    if not schema2 and any(r.get("status") == "BET_NOT_PLACED" for rs in results.values() for r in rs):
        print(f"⚠ run-meta 不是 schema_version=2（{meta_why}）視同舊資料：BET_NOT_PLACED 一律不自動重跑（舊語意，需人看過）；"
              f"run-meta 在別處可用 --report-dir 指定")
    if not todo:
        if os.path.exists(a.out):
            os.unlink(a.out)
            print(f"已刪除舊的批次腳本 {a.out}（避免誤重跑上一批）")
        if os.path.exists(sidecar):
            os.unlink(sidecar)
        print("ALL_DONE" + ("（但仍有不自動重跑的款，見上）" if ex_total else ""))
        return 0
    rr = [lkey(g["idx"]) for g in todo if results.get(lkey(g["idx"]))]
    codes = json.dumps([[g.get("code"), g.get("name"), lkey(g["idx"])] for g in todo], ensure_ascii=False)
    with open(a.out, "w", encoding="utf-8") as f:
        f.write(tpl.replace(a.placeholder, codes))
    with open(sidecar, "w", encoding="utf-8") as f:
        json.dump({"max_idx": max([r["idx"] for rs in results.values() for r in rs
                                   if isinstance(r.get("idx"), int) and not isinstance(r.get("idx"), bool)], default=0),
                   "list_idx": [lkey(g["idx"]) for g in todo]}, f)
    print(f"本批 {len(todo)} 款：list_idx {[lkey(g['idx']) for g in todo]}"
          + (f"（其中重跑 {len(rr)} 款：{rr}）" if rr else ""))
    print(f"本批後剩餘可自動執行 {p['queue_len'] - len(todo)} 款")
    return 0


if __name__ == "__main__":
    sys.exit(main())
