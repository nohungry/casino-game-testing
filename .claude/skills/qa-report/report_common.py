# -*- coding: utf-8 -*-
"""report_common.py — 報告產生器共用：games.jsonl 載入（容錯）+ 欄位正規化 + 格式化。

canonical schema（game-batch-runner 寫出）為準；歷史 run 用過另一套別名欄位，
normalize_games() 統一補到 canonical 欄（不覆蓋既有值），兩套 jsonl 都吃得下。
"""
import html
import json
import sys

MINUS = "−"

# canonical 欄 ← 別名（依序取第一個有值的）
ALIAS = {
    "status": ("verdict",),
    "before_bal": ("bal_before",),
    "after_bal": ("bal_after",),
    "name": ("game",),
    "win": ("win_gross",),
    "spin_time": ("bet_time",),
    "betid": ("bo_betid", "bo_betids"),
    "code": ("img",),
}


def load_jsonl_ex(path):
    """逐行讀 jsonl，回傳 (rows, bad_count)。

    壞行（非合法 JSON，或合法 JSON 但不是 object）跳過並在 stderr 警告（容忍半途中斷的 run，
    不整支 crash）；但**計數會回給呼叫端**，產生器要把它寫進報告本體 —— 只印 stderr，
    報告看起來完整、數字卻少了行，讀報告的人看不到。
    """
    rows, bad = [], 0
    with open(path, encoding="utf-8") as f:
        for lineno, line in enumerate(f, 1):
            line = line.strip()
            if not line:
                continue
            try:
                obj = json.loads(line)
                if not isinstance(obj, dict):
                    raise ValueError("不是 JSON object")
                rows.append(obj)
            except Exception as e:
                bad += 1
                print(f"WARN: {path}:{lineno} 非合法 JSON，已跳過（{e}）", file=sys.stderr)
    if bad:
        print(f"WARN: 共跳過 {bad} 行壞資料，報告數字以可解析的 {len(rows)} 行為準", file=sys.stderr)
    return rows, bad


def load_jsonl(path):
    """相容舊介面：只回 rows（壞行計數請改用 load_jsonl_ex）。"""
    return load_jsonl_ex(path)[0]


def normalize_games(rows):
    """套 ALIAS 把別名欄補進 canonical 欄；回傳原 list（就地修改）。"""
    for g in rows:
        for canon, aliases in ALIAS.items():
            if g.get(canon) in (None, ""):
                for al in aliases:
                    if g.get(al) not in (None, ""):
                        g[canon] = g[al]
                        break
    return rows


def load_games(path):
    return normalize_games(load_jsonl(path))


def load_games_ex(path):
    """(rows, bad_count)：產生器用，壞行數要寫進報告本體。"""
    rows, bad = load_jsonl_ex(path)
    return normalize_games(rows), bad


def idx_sort_key(g):
    """排序鍵：idx 為數字者依值排序，None／非數字（含缺欄）一律排最後；穩定、不崩潰。"""
    v = g.get("idx")
    if isinstance(v, bool) or not isinstance(v, (int, float)):
        return (1, 0)
    return (0, v)


# ---------- 狀態分級（唯一定義處；所有「是不是 PASS」都只准問這裡）----------
# 四級：
#   CLEAN_PASS       乾淨通過：只有字串 "PASS"。
#   CONDITIONAL_PASS 附條件通過：有成立下注但帶保留條件（補測才過／部分／異常備註／延遲入帳／待後台）。
#                    不算異常款，但**也不算全綠**，報告分開列數。
#   FAIL             非通過：runner 定義的非 PASS 結局＋歷史 run 出現過的明確非通過值。
#   UNKNOWN          其餘（含整句中文 status、拼錯、大小寫不同、缺欄）：一律不准當通過，報告亮紅並列原值。
# 新增狀態值：只改這裡的集合；未登記者一律落 UNKNOWN（保守失敗且看得見）。
# runner 合法 status 見 .claude/agents/game-batch-runner.md。
CLEAN_PASS = "CLEAN_PASS"
CONDITIONAL_PASS = "CONDITIONAL_PASS"
FAIL = "FAIL"
UNKNOWN = "UNKNOWN"

CLEAN_PASS_STATUSES = frozenset({"PASS"})
CONDITIONAL_PASS_STATUSES = frozenset({
    "PASS_PARTIAL", "PASS_WITH_ANOMALY", "PASS_ON_RETEST", "PASS_LATE_SETTLED", "PASS_PENDING_BO",
    "PASS_BET_NOT_MINIMUM", "PASS_MANUAL_RETEST", "PASS_UNSETTLED",
})
FAIL_STATUSES = frozenset({
    # runner 定義（game-batch-runner.md「status 合法值」）
    "SPIN_NO_DELTA", "BET_NOT_PLACED", "BAL_UNREADABLE", "OOPS_UNRECOVERED", "LOAD_FAIL",
    "STUCK_RECOVERED", "DRY_RUN", "LAUNCH_OK",
    # 歷史 run 實際出現的明確非通過值
    "FAIL", "BLOCKED", "BLOCKED_VENDOR", "LAUNCH_BLOCKED", "SPIN_ENGINE_ERROR",
    "ABORT_NO_SAFE_CLICK_IDENTITY", "ABORT_INTRO_UNSAFE_ZONE", "ABORT_NO_AUTHORITY_RECORD",
    "ABORT_SHELL_NOT_COVERED", "ABORT_READOUT_UNRESOLVED",
    "CLIENT_DEBIT_NO_PLATFORM_DELTA", "UNVERIFIED_DELTA_ZERO", "PLATFORM_LAUNCHER_TERMINAL",
    "OOPS_SKIPPED", "INVALID_UNCONTROLLED_BET", "ROUND_OPEN_NO_AUTHORITY_ROW",
    "SETTLED_NO_AUTHORITY_ROW", "SKIPPED_BET_LIMIT",
})


def classify_status(s):
    """status 字串 → CLEAN_PASS / CONDITIONAL_PASS / FAIL / UNKNOWN。

    只做精確比對（前後空白除外）：不用 startswith，因為 `PASS_` 開頭不保證是通過
    （整句中文「PASS（…）；後台未結算」就是反例）。非字串（None／數字）→ UNKNOWN。
    """
    if not isinstance(s, str):
        return UNKNOWN
    s = s.strip()
    if s in CLEAN_PASS_STATUSES:
        return CLEAN_PASS
    if s in CONDITIONAL_PASS_STATUSES:
        return CONDITIONAL_PASS
    if s in FAIL_STATUSES:
        return FAIL
    return UNKNOWN


def is_passing_family(s):
    """乾淨通過或附條件通過（有成立下注）。僅用於「覆蓋款數」「對帳來源」這類要吃兩者的地方。"""
    return classify_status(s) in (CLEAN_PASS, CONDITIONAL_PASS)


def summarize_statuses(games, bad_lines=0):
    """彙總各級列數。all_green＝有資料且 附條件通過／FAIL／UNKNOWN／壞行 全為 0。

    unknown_values / conditional_values：{原始 status 值: 列數}（原值照列，不改寫）。
    """
    out = {"total": len(games), "bad_lines": bad_lines, CLEAN_PASS: 0, CONDITIONAL_PASS: 0, FAIL: 0, UNKNOWN: 0,
           "unknown_values": {}, "conditional_values": {}}
    for g in games:
        raw = g.get("status")
        k = classify_status(raw)
        out[k] += 1
        label = "（缺 status）" if raw in (None, "") else str(raw)
        if k == UNKNOWN:
            out["unknown_values"][label] = out["unknown_values"].get(label, 0) + 1
        elif k == CONDITIONAL_PASS:
            out["conditional_values"][label] = out["conditional_values"].get(label, 0) + 1
    out["all_green"] = (out["total"] > 0 and bad_lines == 0 and out[CONDITIONAL_PASS] == 0
                        and out[FAIL] == 0 and out[UNKNOWN] == 0)
    return out


def status_warnings_html(summ, bad_lines=0):
    """報告本體的警示區塊（無事可警示時回空字串）。內嵌樣式，各版型共用。

    紅：UNKNOWN 狀態（列出原值）、games.jsonl 壞行。琥珀：附條件通過（分開顯示，不算全綠）。
    """
    parts = []
    if summ[UNKNOWN]:
        vals = "、".join(f"{esc(k)} × {v}" for k, v in summ["unknown_values"].items())
        parts.append(
            '<div style="background:#FBE8E5;border:1px solid #EBB3AC;border-left:4px solid #BC392C;'
            'color:#7a1f16;padding:10px 14px;margin:10px 0;border-radius:4px;font-size:13.5px">'
            f'<b>未知狀態 {summ[UNKNOWN]} 列（不算通過、不算全綠）</b>：{vals}。'
            '請確認是否為新狀態值，並登記於 report_common.py 的狀態分級表。</div>')
    if bad_lines:
        parts.append(
            '<div style="background:#FBE8E5;border:1px solid #EBB3AC;border-left:4px solid #BC392C;'
            'color:#7a1f16;padding:10px 14px;margin:10px 0;border-radius:4px;font-size:13.5px">'
            f'<b>games.jsonl 有 {bad_lines} 行壞資料被跳過</b>：本報告數字僅以可解析的 '
            f'{summ["total"]} 列計算，可能少計。請修復來源檔後重產。</div>')
    if summ[CONDITIONAL_PASS]:
        vals = "、".join(f"{esc(k)} × {v}" for k, v in summ["conditional_values"].items())
        parts.append(
            '<div style="background:#FBF0DC;border:1px solid #EBCF92;border-left:4px solid #A8650A;'
            'color:#6e430a;padding:10px 14px;margin:10px 0;border-radius:4px;font-size:13.5px">'
            f'<b>附條件通過 {summ[CONDITIONAL_PASS]} 列（有成立下注但帶保留條件，不計入乾淨通過、不算全綠）</b>：{vals}。</div>')
    return "".join(parts)


def status_warnings_md(summ, bad_lines=0):
    """status_warnings_html 的 markdown 版（run-summary.md 用）。"""
    L = []
    if summ[UNKNOWN]:
        vals = "、".join(f"`{k}` × {v}" for k, v in summ["unknown_values"].items())
        L.append(f"- **[警示] 未知狀態 {summ[UNKNOWN]} 列（不算通過、不算全綠）**：{vals}")
    if bad_lines:
        L.append(f"- **[警示] games.jsonl 有 {bad_lines} 行壞資料被跳過**，數字僅以可解析的 {summ['total']} 列計算")
    if summ[CONDITIONAL_PASS]:
        vals = "、".join(f"`{k}` × {v}" for k, v in summ["conditional_values"].items())
        L.append(f"- **附條件通過 {summ[CONDITIONAL_PASS]} 列**（不算全綠）：{vals}")
    return L


# ---------- 格式化 ----------
def num(x):
    return isinstance(x, (int, float))


def money(x):
    return f"{x:,.2f}" if num(x) else ""


def signed(x, minus=MINUS):
    if not num(x):
        return ""
    s = f"{abs(x):,.2f}"
    return f"+{s}" if x >= 0 else f"{minus}{s}"


def esc(s):
    return html.escape(str(s if s is not None else ""))


def _join_ids(b, sep):
    if isinstance(b, (list, tuple)):
        return sep.join(str(x) for x in b if x not in (None, ""))
    return str(b)


def betid_origin(g):
    """這一列的注單號來自哪裡 —— 回傳 "bo" / "ingame" / None。

    X-131：`bo_betid` 是後台投注報表的注單號（對帳釘回）；`betid` 是**遊戲端**的
    round id／bet-history id，兩者語義不同。報告模板過去逐字寫著「注單號＝後台
    「注單」欄」，套在只有 `betid` 的 run 上就是一句假陳述 —— 所以呼叫端必須能
    分辨來源，才能決定要不要下那句斷言。
    """
    # 🔴 `ALIAS` 已把 ("bo_betid", "bo_betids") 併進 `betid`（僅在 betid 為空時），
    #    所以「`betid` 有值」不代表它是遊戲端 id —— 必須先看 bo_* 原欄位，
    #    否則會把真正的後台注單號誤標成遊戲端局號（正是這個函式要防的那種假陳述）。
    for k in ("bo_betid", "bo_betids"):
        if g.get(k) not in (None, ""):
            return "bo"
    if g.get("betid") not in (None, ""):
        return "ingame"
    return None


def betid_str(g, sep=", "):
    """注單號字串：`bo_betid` 優先，退回 `betid`。

    優先序不可反過來：對帳釘回的後台注單號才是可逐筆對單的鍵，`betid` 只是遊戲端局號。
    """
    b = None
    for k in ("bo_betid", "bo_betids", "betid"):
        if g.get(k) not in (None, ""):
            b = g[k]
            break
    if b in (None, ""):
        return ""
    return _join_ids(b, sep)


def bo_wl_of(g):
    """後台輸贏：相容兩種欄位名（`bo_winlose` 舊名／`bo_wl` 對帳新名）。

    只讀不寫；兩者皆缺回 None（呼叫端據此隱藏 KPI，而不是顯示 0）。
    """
    for k in ("bo_winlose", "bo_wl"):
        v = g.get(k)
        if num(v):
            return v
    return None
