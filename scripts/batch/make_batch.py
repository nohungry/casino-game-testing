#!/usr/bin/env python3
"""make_batch.py — 從清單取下一批要跑的款，把代碼清單填進批次腳本樣板，輸出可直接執行的批次腳本。

用法：
  python3 scripts/batch/make_batch.py --list <full-game-list.json> --results <report-dir>/games.jsonl \\
      --template <batch-runner.tpl.js> --out <batch-runner.js> [-n 8] [--rerun 3,7] [--report-dir <dir>]

清單檔（頂層 list 或 {"games":[…]}）每項至少要有整數 `idx`（清單序）、`name`；`code` 可為 null。
樣板裡的佔位字串會被換成 JSON 陣列 `[[code, name, idx], …]`（`idx`＝清單序，回傳給 append_batch 時要寫成 `list_idx`）。

🔴 「待跑」的正面定義＝出批帳本：run 目錄的 make_batch.state.json 記著累計出過批的款（issued_list_idx，只增不減）與每款出批次數
（issued_count，--rerun 指定的出批也計次）。待跑 ⇔ 在清單內且從未出過批（依清單序）。批次組成：
  1. 待跑款（依清單序，優先）；
  2. 自動重跑款：只代表「結果檔那幾列上未見下注跡象」，不代表確定沒下注。與待跑合計佔 -n；
  3. --rerun 指定款（使用者指定，附在本批後面，不佔 -n）。
一款被自動排回批次 ⇔ 同時符合：① 出過批且結果檔有它的列；② 該款所有列的狀態都是 LOAD_FAIL（只限 LOAD_FAIL；BET_NOT_PLACED 是點過下注後才判、扣款可能延後，不自動重跑，列出原因由使用者 --rerun）；
③ 該款每一列的參考標記（scripts/batch/_rerun.py）都是「列上未見下注跡象（僅供參考）」；④ 帳本記的出批次數 < 2（自動重試上限 1，
次數數帳本不數結果列）。其餘出過批的款都不會自動回來：
  - 出過批但結果檔沒有列（批次回傳遺失、append 被拒收、中途失敗只回傳部分）→ 每次執行都 🔴 大聲列出款號；那些款可能已下注，只能 --rerun。
  - 有列但不符自動條件（已達重試上限／列上有下注跡象或無法判斷：<鍵>／狀態不在範圍）→ 列在「不自動重跑的非通過款」並附原因。
  - --rerun <款號,...> 只能由使用者指定（AI 編排層不得自行帶 --rerun）；拒收清單外款號、已是通過類（乾淨或附條件）的款。
參考標記不是資金閘門：歷史腳本在 LOAD_FAIL 列上寫死的 bet、rounds_attempted=1、retries 等可能代表下注回合，舊格式列不會被自動重跑；
新腳本的 LOAD_FAIL 列只回身分、狀態、說明（見 docs/batch-script-skeleton.md）。
適用範圍：電子、一款一輪、有餘額可驗；真人、捕魚等以遊戲內／平台紀錄為閘門的型態不適用——run-meta 的 flow_kind 是 live／fishing／other、
  或 schema_version=2 卻缺 flow_kind、或任何目錄（全新或已有結果列）沒有合格 run-meta（缺檔／壞檔／缺版本／版本不是 2＝舊資料，請開新目錄）、或結果檔有列的 flow_kind 不是 spin → 退出 2（不寫帳本、不寫 --out）。
  抽測投注額（run-meta 的 stake_mode 是 sample）時一款遊戲下好幾注、一注記一列，也不適用，同樣退出 2；有寫 stake_mode 就只收 lowest；沒寫照收，在 stderr 提醒補寫。
🔴 不要手動刪除、還原或編輯 make_batch.state.json；需要重來就開新的 run 目錄。

身分錨定在 run 目錄（--report-dir，預設＝--results 所在目錄；--results 必須在其內）：
  狀態檔記結果檔檔名、清單指紋、issued_list_idx、issued_count。結果檔檔名或清單指紋不符、清單內非 null 的 code 重複、狀態檔讀不出來或缺欄位
  （含舊格式：沒有 issued_list_idx／issued_count）、帳本不在但 run 目錄有 run-meta.json 或結果檔有列 → 退出 2（換清單請開新的 run 目錄）。
  帳本與結果檔一起消失等同新的 run，工具無從得知。先寫狀態檔、後寫 --out；任何退出 2 時若 --out 已存在會刪除並印出。
  --out 不得與 --template／--list／--results／run-meta／狀態檔同一路徑（取 realpath）。
  結果檔有壞行、缺整數 list_idx、有不在清單內的 list_idx、或 code 與清單不符 → 退出 2。
--first-batch：新 run 目錄的第一次出批（run-meta 已寫、無帳本、結果檔不存在或 0 列）才放行；編排層只在那一次帶，之後不得再帶，
  不需使用者指定（與 --rerun 不同）。帳本已存在或結果檔有任何列時帶它一律退出 2。
ALL_DONE ＝本批沒有任何款（待跑用完、沒有符合自動重跑條件的款、沒有 --rerun）：印出不自動重跑的非通過款清單，並刪除既有的舊 --out。
退出碼：0 正常（含 ALL_DONE）；2 參數／輸入錯誤。
"""
import argparse
import hashlib
import json
import os
import shlex
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(HERE, "..", "..", ".claude", "skills", "qa-report"))
sys.path.insert(0, HERE)
from _rerun import reference_marker  # noqa: E402
from report_common import CLEAN_PASS, CONDITIONAL_PASS, classify_status, lkey, load_game_list, load_jsonl_ex  # noqa: E402

STATE_NAME = "make_batch.state.json"
AUTO_STATUSES = ("LOAD_FAIL",)      # BET_NOT_PLACED 是點過下注後才判，扣款可能延後入帳：不自動重跑
MAX_ISSUES = 2          # 自動重試上限 1：出批次數達 2 次就不再自動排回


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


def flow_kind_problem(report_dir, results, first_batch=False):
    """本工具只服務 spin 型態（電子、一款一輪、有餘額可驗）。回傳 None（可以出批）或拒收原因。
    只有一種格式：run-meta.json 必須存在、可解析、是 JSON object、schema_version 為整數 2（非 bool／2.0）、flow_kind=="spin"，
    任何其他內容一律拒收（含非全新目錄：沒有 run-meta／壞檔／缺版本＝舊資料，請開新目錄；不再放行）。結果檔任何一列的 flow_kind 不是 spin（含非枚舉）也拒收。"""
    mp = os.path.join(report_dir, "run-meta.json")
    fresh = first_batch or (not any(results.values()) and not os.path.exists(os.path.join(report_dir, STATE_NAME)))
    if fresh:
        hint = ("；請由編排層先用 scripts/init_run_meta.py --report-dir <dir> --flow-kind spin 寫好 run-meta 再出批")
    else:
        hint = "；這是舊資料（已有結果列或帳本但沒有合格 run-meta），不支援續跑，請開新的 run 目錄重跑"
    where = "全新的 run 目錄" if fresh else "既有的 run 目錄"
    try:
        with open(mp, encoding="utf-8") as f:
            m0 = json.load(f)
    except FileNotFoundError:
        return f"{where}沒有 run-meta.json：型態（flow_kind）必填、不給預設" + hint
    except Exception as e:  # noqa: BLE001
        return f"{where}的 run-meta.json 無法解析（{type(e).__name__}）；init 不會覆蓋壞檔，請修復或開新的 run 目錄"
    if not isinstance(m0, dict):
        return f"{where}的 run-meta.json 頂層不是 JSON object；init 不會覆蓋，請修復或開新的 run 目錄"
    sv = m0.get("schema_version")
    if type(sv) is not int or sv != 2:
        # 缺版本（沒有這個鍵）時 init 會補、是通路；版本值存在但不是 2 時 init 會因值衝突 exit 2＝死路，不得叫人跑 init
        if "schema_version" in m0:
            return f"{where}的 run-meta.json schema_version={sv!r}，須為整數 2；init 不會改既有版本值，請開新的 run 目錄重跑"
        return f"{where}的 run-meta.json 缺 schema_version，須為整數 2" + hint
    if m0.get("flow_kind") != "spin":
        return (f"{where}的 run-meta.json flow_kind={m0.get('flow_kind')!r}，本工具只出 spin 批（缺欄也不放行）；"
                "真人／捕魚／other 不適用（一輪一列、整款完成判定與重跑規則都不同）" + (hint if (fresh and "flow_kind" not in m0) else "；init 不會改既有的 flow_kind，請開新的 run 目錄"))
    if m0.get("stake_mode", "lowest") != "lowest":
        return (f"{where}的 run-meta.json stake_mode={m0['stake_mode']!r}，本工具只收 lowest（一款遊戲下一注、記一列）；"
                "抽測投注額時由 game-batch-runner 逐注下、一注記一列")
    bad = sorted({repr(r.get("flow_kind")) for rs in results.values() for r in rs
                  if "flow_kind" in r and r.get("flow_kind") != "spin"})
    if bad:
        return f"結果檔有列的 flow_kind 不是 spin（{', '.join(bad)}）：本工具不處理真人／捕魚／other 列"
    return None


def warn_no_stake_mode(report_dir):
    """run-meta 沒寫 stake_mode 照收，只在 stderr 提醒（不代填）：沒寫的 run 報告不算全綠。"""
    with open(os.path.join(report_dir, "run-meta.json"), encoding="utf-8") as f:
        if "stake_mode" in json.load(f):
            return
    print(f"⚠ run-meta.json 沒有寫 stake_mode：本工具照收（只下最低注），但沒補寫的話報告不算全綠（抽測上線前的舊測試除外）。補寫："
          f"python3 scripts/init_run_meta.py --report-dir {shlex.quote(report_dir)} --flow-kind spin "
          "--extra '{\"stake_mode\": \"lowest\"}'", file=sys.stderr)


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


def setup_io():
    """輸出改用 UTF-8：繁中 Windows 預設的 cp950 印不出警告符號，會在資料寫入後以退出碼 1 收場。被測試換掉、沒有 reconfigure 的串流略過。"""
    for stream, kw in ((sys.stdout, {}), (sys.stderr, {"errors": "backslashreplace"})):
        reconfigure = getattr(stream, "reconfigure", None)
        if reconfigure:
            reconfigure(encoding="utf-8", **kw)


def main(argv=None):
    setup_io()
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
            if "issued_list_idx" not in state or "issued_count" not in state:
                print(f"狀態檔 {state_path} 是舊格式（沒有 issued_list_idx／issued_count 帳本）；本分支未發布、不做遷移。"
                      f"帳本不完整就無法判定哪些款出過批，請開新的 run 目錄。", file=sys.stderr)
                return 2
            issued = {lkey(x) for x in state["issued_list_idx"]}
            assert None not in issued
            counts = {lkey(k): v for k, v in state["issued_count"].items()}
            assert None not in counts and all(isinstance(v, int) and not isinstance(v, bool) and v >= 1 for v in counts.values())
            assert issued == set(counts)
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
        issued, counts = set(), {}
        if not os.path.exists(a.results):
            print(f"結果檔不存在（{a.results}），視為第一批")
    if state is not None and not os.path.exists(a.results) and not any(results.values()):
        print(f"🔴 結果檔不存在（{a.results}）但帳本記有出過批的款：視為空結果檔，這些款會列為「出過批但結果檔沒有列」")

    by_idx = {lkey(g["idx"]): g for g in games}
    unknown = sorted(k for k in rerun_req if k not in by_idx)
    if unknown:
        print(f"--rerun 的款號不在清單內：{unknown}。沒有寫出任何檔。", file=sys.stderr); return 2
    fk_problem = flow_kind_problem(report_dir, results, a.first_batch)
    if fk_problem:
        print(f"拒收（沒有寫出任何檔，帳本未動）：{fk_problem}", file=sys.stderr); return 2
    warn_no_stake_mode(report_dir)
    # 有結果列但帳本沒記的款（人工補列／舊資料）一律視為出過批：不得再被當成待跑
    issued_eff = issued | {k for k, rs in results.items() if rs}
    cls = {k: classify_game(results.get(k, [])) for k in by_idx}
    passed = sorted(k for k in rerun_req if cls[k] in ("done", "conditional"))
    if passed:
        print(f"--rerun 拒收已是通過類（乾淨或附條件）的款：{passed}。沒有寫出任何檔。", file=sys.stderr); return 2

    for k in issued_eff:
        counts.setdefault(k, 1)                  # 有結果列但帳本沒記：至少出過一次
    pending = sorted(k for k in by_idx if k not in issued_eff)
    todo_pending = pending[:a.count]
    auto_ok, auto_no = [], {}                     # auto_no：款 → 不自動重跑的原因
    for k in sorted(by_idx):
        if k not in issued_eff or cls[k] != "nonpass":
            continue
        rows = results[k]
        last = max(rows, key=lambda r: (lkey(r.get("idx")) if lkey(r.get("idx")) is not None else -1))
        lst = last.get("status")
        if lst == "BET_NOT_PLACED":
            auto_no[k] = "BET_NOT_PLACED 點過下注，扣款可能延後；如需重跑由使用者 --rerun 指定"
            continue
        if lst not in AUTO_STATUSES:
            auto_no[k] = f"最後狀態 {lst} 不在自動重跑範圍（只有 LOAD_FAIL）"
            continue
        if any(r.get("status") != "LOAD_FAIL" for r in rows):
            auto_no[k] = "曾有 LOAD_FAIL 以外的列（例如點過下注的狀態），不自動重跑"
            continue
        ok, text, _key = reference_marker(rows)
        if not ok:
            auto_no[k] = text
        elif counts[k] >= MAX_ISSUES:
            auto_no[k] = f"已達重試上限（出批 {counts[k]} 次）"
        else:
            auto_ok.append(k)
    todo_auto = [k for k in auto_ok if k not in todo_pending][:max(0, a.count - len(todo_pending))]
    batch = todo_pending + todo_auto + [k for k in rerun_req if k not in todo_pending and k not in todo_auto]

    done = sorted(k for k in by_idx if cls[k] == "done")
    cond = sorted(k for k in by_idx if cls[k] == "conditional")
    norows = sorted(k for k in by_idx if k in issued_eff and cls[k] == "norows")
    nonpass = sorted(k for k in by_idx if cls[k] == "nonpass")
    held = sorted(k for k in nonpass if k not in auto_ok)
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
    if auto_ok:
        print(f"自動重跑候選（只代表結果檔的列上未見下注跡象，不代表確定沒下注）共 {len(auto_ok)} 款：list_idx {auto_ok}"
              + (f"；本批排入 {len(todo_auto)} 款，其餘留待下一批" if len(todo_auto) < len(auto_ok) else ""))
    if held:
        by = {}
        for k in held:
            sts = "/".join(sorted({str(r.get("status")).strip() if isinstance(r.get("status"), str) else repr(r.get("status"))
                                   for r in results[k]}))
            by.setdefault(f"{sts}｜{auto_no.get(k, '')}", []).append(k)
        print(f"🔴 不自動重跑的非通過款（參考標記僅供參考，不是資金閘門；如需重跑請由使用者以 --rerun 指定）共 {len(held)} 款：")
        for lab, ids in sorted(by.items()):
            print(f"   [{lab}] {len(ids)} 款：list_idx {sorted(ids)}")
    if rerun_req:
        print(f"🔴 使用者以 --rerun 指定重跑：list_idx {rerun_req}（這些款可能已下注；請確認已查過遊戲內投注紀錄／後台）")

    if not batch:
        if os.path.exists(a.out):
            os.unlink(a.out)
            print(f"已刪除舊的批次腳本 {a.out}（避免誤重跑上一批）")
        print("ALL_DONE（沒有待跑款、沒有符合自動重跑條件的款）" + ("；仍有不自動重跑的非通過款或沒有列的款，見上" if (held or norows) else ""))
        return 0

    new_issued = sorted(issued | set(batch))
    new_counts = {k: counts.get(k, 0) + (1 if k in batch else 0) for k in new_issued}
    codes = json.dumps([[by_idx[k].get("code"), by_idx[k].get("name"), k] for k in batch], ensure_ascii=False)
    with open(state_path, "w", encoding="utf-8") as f:           # 先帳本、後 --out：帳本寫不出來就不留下可執行的批次腳本
        json.dump({"results": os.path.basename(results_real), "list_fingerprint": fp, "issued_list_idx": new_issued,
                   "issued_count": {str(k): v for k, v in new_counts.items()}}, f)
    with open(a.out, "w", encoding="utf-8") as f:
        f.write(tpl.replace(a.placeholder, codes))
    print(f"本批 {len(batch)} 款：待跑 {todo_pending}｜自動重跑 {todo_auto}｜使用者指定重跑 {[k for k in rerun_req if k not in todo_pending and k not in todo_auto]}")
    print(f"本批後待跑（從未出過批）剩餘 {len(pending) - len(todo_pending)} 款")
    return 0


if __name__ == "__main__":
    sys.exit(main())
