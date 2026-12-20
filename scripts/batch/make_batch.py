#!/usr/bin/env python3
"""make_batch.py — 從清單取下一批要跑的款，把代碼清單填進批次腳本樣板，輸出可直接執行的批次腳本。

用法：
  python3 scripts/batch/make_batch.py --list <full-game-list.json> --results <report-dir>/games.jsonl \\
      --template <batch-runner.tpl.js> --out <batch-runner.js> [-n 8] [--rerun 3,7] [--report-dir <dir>]

清單檔（頂層 list 或 {"games":[…]}）每項至少要有整數 `idx`（清單序）、`name`；`code` 可為 null。
樣板裡的佔位字串會被換成 JSON 陣列 `[[code, name, idx], …]`（`idx`＝清單序，回傳給 append_batch 時要寫成 `list_idx`）。

🔴 「待跑」的正面定義＝出批帳本：run 目錄的 make_batch.state.json 記著累計出過批的款（issued_list_idx，只增不減）。
待跑 ⇔ 在清單內且從未出過批（依清單序取 -n 款）。出過批的款，不論結果檔有沒有列、是什麼狀態，**不會自動回到批次**：
  - 結果檔沒有列（批次回傳遺失、append 被拒收、中途失敗只回傳部分）→ 每次執行都 🔴 大聲列出款號；那些款可能已下注。
  - 結果檔有列但不是通過類 → 列在「非通過款」清單，附參考標記與原因。
  - 要重跑只能由使用者以 --rerun <款號,...> 明確指定（AI 編排層不得自行帶 --rerun，款號只能來自使用者）。
    --rerun 拒收清單外款號、已是通過類（乾淨或附條件）的款；指定的款附在本批後面，不佔 -n 名額。
參考標記（scripts/batch/_rerun.py）只說「列上有沒有看到下注跡象」：「列上未見下注跡象（僅供參考）」或
「列上有下注跡象或無法判斷：<鍵>」。它不是資金閘門——歷史腳本的 bet=0、rounds_attempted=1 等值常由 status 推出，不帶資訊。
適用範圍：電子、一款一輪、有餘額可驗；真人、捕魚等以遊戲內／平台紀錄為閘門的型態不適用。

身分錨定在 run 目錄（--report-dir，預設＝--results 所在目錄；--results 必須在其內）：
  狀態檔記結果檔檔名、清單指紋、issued_list_idx。結果檔檔名或清單指紋不符、清單內非 null 的 code 重複、狀態檔壞檔或舊格式
  （無 issued_list_idx）、帳本不在但 run 目錄有 run-meta.json 或結果檔有列 → 退出 2（換清單請開新的 run 目錄）。
  帳本與結果檔一起消失等同新的 run，工具無從得知。先寫狀態檔、後寫 --out；任何退出 2 時若 --out 已存在會刪除並印出。
  --out 不得與 --template／--list／--results／run-meta／狀態檔同一路徑（取 realpath）。
  結果檔有壞行、缺整數 list_idx、有不在清單內的 list_idx、或 code 與清單不符 → 退出 2。
--first-batch：新 run 目錄的第一次出批（run-meta 已寫、無帳本、結果檔不存在或 0 列）才放行；編排層只在那一次帶，之後不得再帶，
  不需使用者指定（與 --rerun 不同）。帳本已存在或結果檔有任何列時帶它一律退出 2。
ALL_DONE ＝所有清單款都已出過批且沒有 --rerun：印出非通過款清單，並刪除既有的舊 --out。
退出碼：0 正常（含 ALL_DONE）；2 參數／輸入錯誤。
"""
import argparse
import hashlib
import json
import os
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(HERE, "..", "..", ".claude", "skills", "qa-report"))
sys.path.insert(0, HERE)
from _rerun import reference_marker  # noqa: E402
from report_common import CLEAN_PASS, CONDITIONAL_PASS, classify_status, lkey, load_game_list, load_jsonl_ex  # noqa: E402

STATE_NAME = "make_batch.state.json"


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
                             f"已跑判定會張冠李戴；請開新的 run 目錄，或確認清單與結果檔是否同一批再執行。")
        for k, rs in out.items():
            lc = by[k].get("code")
            for r in rs:
                rcde = r.get("code")
                if lc is not None and rcde is not None and str(lc) != str(rcde):
                    raise ValueError(f"list_idx={k} 的 code 不符：結果檔 idx={r.get('idx')} 是 {rcde!r}、清單是 {lc!r}；"
                                     f"清單可能換過，請開新的 run 目錄或確認後再執行。")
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


def list_fingerprint(games):
    """清單指紋：idx→(code, name) 的雜湊。換清單、重編號、改 code 都會改變它。"""
    items = sorted((lkey(g.get("idx")), g.get("code"), g.get("name")) for g in games)
    return hashlib.sha256(json.dumps(items, ensure_ascii=False, sort_keys=True).encode("utf-8")).hexdigest()[:32]


def classify_game(rows):
    """該款結果列的分類：'done'（有乾淨通過）｜'conditional'（附條件通過）｜'nonpass'（有列但沒有通過類）｜'norows'。"""
    if not rows:
        return "norows"
    sts = [r.get("status") for r in rows]
    if any(classify_status(x) == CLEAN_PASS for x in sts):
        return "done"
    if any(classify_status(x) == CONDITIONAL_PASS for x in sts):
        return "conditional"
    return "nonpass"


def parse_idx_list(text, what):
    try:
        out = sorted({int(x) for x in text.split(",") if x.strip() != ""})
    except ValueError:
        raise ValueError(f"{what} 必須是逗號分隔的整數款號（收到 {text!r}）")
    if not out:
        raise ValueError(f"{what} 是空的")
    return out


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("--list", required=True, help="清單檔 full-game-list.json")
    ap.add_argument("--results", required=True, help="結果檔 games.jsonl（必須在 --report-dir 內）")
    ap.add_argument("--template", required=True, help="批次腳本樣板")
    ap.add_argument("--out", required=True, help="輸出的批次腳本路徑")
    ap.add_argument("-n", "--count", type=int, default=8, help="本批待跑款數（預設 8；--rerun 指定的款另計）")
    ap.add_argument("--placeholder", default="__CODES__", help="樣板內要被取代的佔位字串")
    ap.add_argument("--report-dir", help="run 目錄（run-meta.json、%s 所在；預設＝--results 所在目錄）" % STATE_NAME)
    ap.add_argument("--rerun", metavar="LIST_IDX,...",
                    help="由使用者指定要重跑的款號（逗號分隔）。🔴 AI 編排層不得自行帶這個旗標，款號只能來自使用者明確指定；"
                         "重跑前先查遊戲內投注紀錄／後台，那些款可能已下注")
    ap.add_argument("--first-batch", action="store_true",
                    help="只用於新 run 目錄的第一次出批（編排層建好 run 目錄、寫完 run-meta 後的第一次 make_batch 帶，之後不得再帶；"
                         "不需使用者指定，與 --rerun 不同）。帳本已存在或結果檔有任何列時帶此旗標一律退出 2")
    a = ap.parse_args(argv)
    if a.count < 1:
        print("-n 必須 >= 1", file=sys.stderr); return 2
    rp = os.path.realpath
    outp = rp(a.out)
    report_dir = rp(a.report_dir or os.path.dirname(os.path.abspath(a.results)))
    guarded = {"--template": rp(a.template), "--list": rp(a.list), "--results": rp(a.results),
               "run-meta.json": os.path.join(report_dir, "run-meta.json"), STATE_NAME: os.path.join(report_dir, STATE_NAME)}
    for nm, pth in guarded.items():
        if os.path.exists(pth) and os.path.realpath(pth) == outp or pth == outp:
            print(f"--out 不得與 {nm} 同一路徑（{a.out}）；會覆蓋輸入或狀態檔。沒有寫出任何檔。", file=sys.stderr); return 2
    if not os.path.isdir(os.path.dirname(outp)):
        print(f"--out 的目錄不存在：{os.path.dirname(outp)}", file=sys.stderr); return 2
    rc = _run(a, report_dir)
    if rc == 2 and os.path.exists(a.out):
        os.unlink(a.out)
        print(f"已刪除既有的批次腳本 {a.out}（本次沒有產生新批次，舊腳本不得被誤執行）")
    return rc


def _run(a, report_dir):
    rp = os.path.realpath
    state_path = os.path.join(report_dir, STATE_NAME)
    results_real = rp(a.results)
    if os.path.dirname(results_real) != report_dir:
        print(f"--results（realpath {results_real}）不在 --report-dir（{report_dir}）內；結果檔、run-meta、狀態檔必須同一個 run 目錄。", file=sys.stderr)
        return 2
    try:
        rerun_req = parse_idx_list(a.rerun, "--rerun") if a.rerun is not None else []
        games = load_game_list(a.list)
        if games is None:
            print(f"找不到清單檔 {a.list}", file=sys.stderr); return 2
        bad = [g for g in games if lkey(g.get("idx")) is None]
        if bad:
            print(f"清單有 {len(bad)} 項缺整數 idx，無法判定已跑與否；先修清單。", file=sys.stderr); return 2
        idxs = [lkey(g.get("idx")) for g in games]
        if len(set(idxs)) != len(idxs):
            print("清單 idx 有重複，無法判定已跑與否；先修清單。", file=sys.stderr); return 2
        codes_nn = [str(g.get("code")) for g in games if g.get("code") is not None]
        dup_codes = sorted({c for c in codes_nn if codes_nn.count(c) > 1})
        if dup_codes:
            print(f"清單內 code 重複（非 null）：{dup_codes[:10]}；code 是款的身分之一，重複會讓已跑判定張冠李戴；先修清單。", file=sys.stderr); return 2
        results = read_results(a.results, games)
        with open(a.template, encoding="utf-8") as f:
            tpl = f.read()
    except (ValueError, OSError) as e:
        print(f"輸入錯誤：{e}", file=sys.stderr); return 2
    if a.placeholder not in tpl:
        print(f"樣板裡找不到佔位字串 {a.placeholder!r}；沒寫出任何檔。", file=sys.stderr); return 2

    fp = list_fingerprint(games)
    state = None
    if a.first_batch and (os.path.exists(state_path) or any(results.values())):
        print(f"--first-batch 只用於新 run 目錄的第一次出批；這個 run 目錄已有"
              f"{'出批帳本' if os.path.exists(state_path) else '結果檔列'}，不是第一批。後續出批不要帶這個旗標。沒有寫出任何檔。",
              file=sys.stderr)
        return 2
    if os.path.exists(state_path):
        try:
            with open(state_path, encoding="utf-8") as f:
                state = json.load(f)
            if "issued_list_idx" not in state:
                print(f"狀態檔 {state_path} 是舊格式（沒有 issued_list_idx 帳本）；本分支未發布、不做遷移。"
                      f"帳本不完整就無法判定哪些款出過批，請開新的 run 目錄。", file=sys.stderr)
                return 2
            issued = {lkey(x) for x in state["issued_list_idx"]}
            assert None not in issued
            assert isinstance(state["results"], str) and isinstance(state["list_fingerprint"], str)
        except Exception as e:  # noqa: BLE001
            print(f"狀態檔 {state_path} 無法解析（{type(e).__name__}）；帳本壞了就無法判定哪些款出過批。"
                  f"請人工確認後修復，或開新的 run 目錄。", file=sys.stderr)
            return 2
        if state["results"] != os.path.basename(results_real):
            print(f"這個 run 目錄的狀態檔記的結果檔是 {state['results']!r}，現在給的是 {os.path.basename(results_real)!r}；"
                  f"換結果檔會讓已跑判定失效。請用原結果檔，或開新的 run 目錄。", file=sys.stderr)
            return 2
        if state["list_fingerprint"] != fp:
            print("清單與出上一批時不同（款數、idx、code 或名稱有變）：換清單或重編號會讓結果檔的 list_idx 張冠李戴，"
                  "已跑判定不可信。請開新的 run 目錄再執行。", file=sys.stderr)
            return 2
    else:
        has_rows = any(results.values())
        if not a.first_batch and (has_rows or os.path.exists(os.path.join(report_dir, "run-meta.json"))):
            print(f"run 目錄 {report_dir} 沒有出批帳本（{STATE_NAME}），但已有 "
                  f"{'結果檔列' if has_rows else 'run-meta.json'}：不是第一批。沒有帳本就無法判定哪些款出過批，"
                  f"自動往下做會把已下注的款當成待跑。請人工確認後處理，或開新的 run 目錄。"
                  + ("" if has_rows else "若這是新 run 目錄的第一次出批，加 --first-batch。") + "沒有寫出任何檔。", file=sys.stderr)
            return 2
        issued = set()
        if not os.path.exists(a.results):
            print(f"結果檔不存在（{a.results}），視為第一批")
    if state is not None and not os.path.exists(a.results) and not any(results.values()):
        print(f"🔴 結果檔不存在（{a.results}）但帳本記有出過批的款：視為空結果檔，這些款會列為「出過批但結果檔沒有列」")

    by_idx = {lkey(g["idx"]): g for g in games}
    unknown = sorted(k for k in rerun_req if k not in by_idx)
    if unknown:
        print(f"--rerun 的款號不在清單內：{unknown}。沒有寫出任何檔。", file=sys.stderr); return 2
    schema2, meta_why = read_schema2(report_dir)
    # 有結果列但帳本沒記的款（人工補列／舊資料）一律視為出過批：不得再被當成待跑
    issued_eff = issued | {k for k, rs in results.items() if rs}
    cls = {k: classify_game(results.get(k, [])) for k in by_idx}
    passed = sorted(k for k in rerun_req if cls[k] in ("done", "conditional"))
    if passed:
        print(f"--rerun 拒收已是通過類（乾淨或附條件）的款：{passed}。沒有寫出任何檔。", file=sys.stderr); return 2

    pending = sorted(k for k in by_idx if k not in issued_eff)
    todo_pending = pending[:a.count]
    batch = todo_pending + [k for k in rerun_req if k not in todo_pending]

    done = sorted(k for k in by_idx if cls[k] == "done")
    cond = sorted(k for k in by_idx if cls[k] == "conditional")
    norows = sorted(k for k in by_idx if k in issued_eff and cls[k] == "norows")
    nonpass = sorted(k for k in by_idx if cls[k] == "nonpass")
    print(f"清單 {len(games)} 款：乾淨通過 {len(done)}、附條件通過 {len(cond)}、非通過 {len(nonpass)}、"
          f"出過批但結果檔沒有列 {len(norows)}、待跑（從未出過批）{len(pending)}")
    if cond:
        by = {}
        for k in cond:
            by.setdefault("/".join(sorted({str(r.get("status")) for r in results[k]})), []).append(k)
        print(f"附條件通過（下注已成立；需另行處理保留條件）共 {len(cond)} 款：")
        for sts, ids in sorted(by.items()):
            print(f"   [{sts}] {len(ids)} 款：list_idx {sorted(ids)}")
    if norows:
        print(f"🔴 出過批但結果檔沒有列（批次回傳遺失、append 被拒收或中途失敗；這些款可能已下注）共 {len(norows)} 款：list_idx {norows}。"
              f"先查遊戲內投注紀錄／後台並用 append_batch 補列；不會自動回到批次。")
    if nonpass:
        by = {}
        for k in nonpass:
            ok, text, _key = reference_marker(results[k], schema2)
            sts = "/".join(sorted({str(r.get("status")).strip() if isinstance(r.get("status"), str) else repr(r.get("status"))
                                   for r in results[k]}))
            by.setdefault(f"{sts}｜{text}", []).append(k)
        print(f"🔴 非通過款（參考標記僅供參考，不是資金閘門；如需重跑請由使用者以 --rerun 指定）共 {len(nonpass)} 款：")
        for lab, ids in sorted(by.items()):
            print(f"   [{lab}] {len(ids)} 款：list_idx {sorted(ids)}")
    if not schema2 and any(r.get("status") == "BET_NOT_PLACED" for rs in results.values() for r in rs):
        print(f"⚠ run-meta 不是 schema_version=2（{meta_why}）視同舊資料：BET_NOT_PLACED 的參考標記一律是「無法判斷」")
    if rerun_req:
        print(f"🔴 使用者以 --rerun 指定重跑：list_idx {rerun_req}（這些款可能已下注；請確認已查過遊戲內投注紀錄／後台）")

    if not batch:
        if os.path.exists(a.out):
            os.unlink(a.out)
            print(f"已刪除舊的批次腳本 {a.out}（避免誤重跑上一批）")
        print("ALL_DONE（所有清單款都已出過批）" + ("；仍有非通過款或沒有列的款，見上" if (nonpass or norows) else ""))
        return 0

    new_issued = sorted(issued | set(batch))
    codes = json.dumps([[by_idx[k].get("code"), by_idx[k].get("name"), k] for k in batch], ensure_ascii=False)
    with open(state_path, "w", encoding="utf-8") as f:           # 先帳本、後 --out：帳本寫不出來就不留下可執行的批次腳本
        json.dump({"results": os.path.basename(results_real), "list_fingerprint": fp, "issued_list_idx": new_issued}, f)
    with open(a.out, "w", encoding="utf-8") as f:
        f.write(tpl.replace(a.placeholder, codes))
    print(f"本批 {len(batch)} 款：list_idx {batch}" + (f"（其中使用者指定重跑 {len(rerun_req)} 款：{rerun_req}）" if rerun_req else ""))
    print(f"本批後待跑（從未出過批）剩餘 {len(pending) - len(todo_pending)} 款")
    return 0


if __name__ == "__main__":
    sys.exit(main())
