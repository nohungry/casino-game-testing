# -*- coding: utf-8 -*-
"""report_common.py — 報告產生器共用：games.jsonl 載入（容錯）+ 欄位正規化 + 格式化。

欄位定義的唯一真源是 docs/games-jsonl-schema.md；歷史 run 用過另一套別名欄位，
normalize_games() 統一補到 canonical 欄（不覆蓋既有值），新舊 jsonl 都吃得下。
"""
import html
import json
import math
import re
import sys
import unicodedata

MINUS = "−"

# canonical 欄 ← 別名（依序取第一個有值的）
ALIAS = {
    "status": ("verdict",),
    "before_bal": ("bal_before",),
    "after_bal": ("bal_after",),
    "name": ("game",),
    "win": ("win_gross",),
    "spin_time": ("bet_time",),
    # betid＝遊戲端注單號（不從 bo_betid 回填：後台注單號是另一個語義；顯示一律走 betid_str，bo 優先）
    "betid": ("ingame_betid", "ingame_bet_id"),
    "round_id": ("ingame_round_id",),   # round_id＝遊戲局號；round 是輪序（小整數），不當別名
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


# ---------- 重測（retest）----------
# 重測類 status：該列是「補測」的結果、必須帶 retest_of（原列 idx）。屬 CONDITIONAL_PASS_STATUSES 的子集。
RETEST_STATUSES = frozenset({"PASS_ON_RETEST", "PASS_MANUAL_RETEST"})


def is_retest_status(s):
    """重測類 status（比對前 strip，與 classify_status 一致）。"""
    return isinstance(s, str) and s.strip() in RETEST_STATUSES


def is_int(v):
    return isinstance(v, int) and not isinstance(v, bool)


def _present(v):
    return v is not None and v != ""


def norm_name(s):
    """遊戲名正規化：NFKC（全半形統一）、casefold、去所有空白。非字串／空 → ""。"""
    if not isinstance(s, str):
        return ""
    return re.sub(r"\s+", "", unicodedata.normalize("NFKC", s)).casefold()


def same_game(a, b):
    """兩列是否同一款。True／False／None（沒有任何共同可比的鍵 → 不可比，呼叫端必須當不相等並回報）。

    規則：兩列都有 code → 比 code（code 是款的權威識別；list_idx 在不同批次／重排後可能不同，不能拆開同 code）；
    否則兩列都有 list_idx → 比 list_idx；否則兩列都有名稱 → 比正規化 name；否則不可比。
    """
    for f, k in ((lambda v: str(v).strip() if _present(v) else None, "code"),
                 (lambda v: v if is_int(v) else None, "list_idx"),
                 (norm_name, "name")):
        x, y = f(a.get(k)), f(b.get(k))
        if x not in (None, "") and y not in (None, ""):
            return x == y
    return None


def _conflicts(u, v, rows):
    """兩批列之間是否有任何一對 same_game 為 False（沒有就代表可以同款）。"""
    return any(same_game(rows[x], rows[y]) is False for x in u for y in v)


def _is_candidate(unit, group, rows):
    """候選＝該群至少一列與 unit 的某列 same_game 為 True，且沒有任何一對為 False。"""
    hit = False
    for x in unit:
        for y in group:
            s = same_game(rows[x], rows[y])
            if s is False:
                return False
            if s is True:
                hit = True
    return hit


def _place(units, groups, rows):
    """把 units 逐個放進既有 groups。唯一的併入條件：候選群恰好一個。

    回傳 (merge, ambiguous, unmatched)：merge＝{unit 序號: 群鍵}；ambiguous＝候選 >=2 個、或與「併入同一群的其他 unit」互相衝突
    （任一對 same_game 為 False）的 unit 序號；unmatched＝沒有任何候選群的 unit 序號。
    只看輸入集合，不看順序（輸入任意排列結果相同）。
    """
    pick, amb, unmatched = {}, set(), []
    for ui, u in enumerate(units):
        cands = [gk for gk, g in groups.items() if _is_candidate(u, g, rows)]
        if len(cands) == 1:
            pick[ui] = cands[0]
        elif len(cands) >= 2:
            amb.add(ui)
        else:
            unmatched.append(ui)
    by_target = {}
    for ui, gk in pick.items():
        by_target.setdefault(gk, []).append(ui)
    merge = {}
    for gk, uis in by_target.items():
        for ui in uis:
            if any(uj != ui and _conflicts(units[ui], units[uj], rows) for uj in uis):
                amb.add(ui)
            else:
                merge[ui] = gk
    return merge, amb, unmatched


def game_groups_ex(rows):
    """把列分成「款」。回傳 (groups, ambiguous)：groups＝[[列位置, ...], ...]（依首次出現順序）；
    ambiguous＝無法決定歸屬而自成一款的列位置。**本演算法是「同款」分組的唯一定義**（schema 文件描述它）。

    第 1 層：有 code（strip）的列依 code 成群。code 不同絕不併。
    第 2 層：無 code、有 list_idx 的列先依 list_idx 彼此成群，再以「整群」去找第 1 層的候選群。
    第 3 層：只有 name 的列各自去找所有既有群的候選；沒有候選者彼此依正規化 name 成群。
    併入條件只有一條：候選群恰好一個（候選＝至少一對 same_game 為 True 且沒有任何一對為 False）；
    候選 >=2 個、或與同時併入同一群的其他單位互相衝突 → 自成一款並列入歧義（不當橋）。
    分組結果與輸入順序無關；同群內任兩列 same_game 都不會是 False。
    """
    n = len(rows)
    groups, amb_rows = {}, []
    for pos, g in enumerate(rows):
        if _present(g.get("code")):
            groups.setdefault(("code", str(g["code"]).strip()), []).append(pos)
    # 第 2 層
    lmap = {}
    for pos, g in enumerate(rows):
        if not _present(g.get("code")) and is_int(g.get("list_idx")):
            lmap.setdefault(g["list_idx"], []).append(pos)
    lkeys = list(lmap)
    units = [lmap[k] for k in lkeys]
    merge, amb, unmatched = _place(units, dict(groups), rows)
    for ui, gk in merge.items():
        groups[gk].extend(units[ui])
    for ui in amb:
        groups[("list_idx", lkeys[ui])] = list(units[ui])
        amb_rows.extend(units[ui])
    for ui in unmatched:
        groups[("list_idx", lkeys[ui])] = list(units[ui])
    # 第 3 層
    npos = [pos for pos in range(n) if not _present(rows[pos].get("code")) and not is_int(rows[pos].get("list_idx"))]
    units = [[p] for p in npos]
    merge, amb, unmatched = _place(units, dict(groups), rows)
    for ui, gk in merge.items():
        groups[gk].append(npos[ui])
    for ui in amb:
        groups[("row", npos[ui])] = [npos[ui]]
        amb_rows.append(npos[ui])
    nm_groups = {}
    for ui in unmatched:
        p = npos[ui]
        nm = norm_name(rows[p].get("name"))
        nm_groups.setdefault(("name", nm) if nm else ("row", p), []).append(p)
    groups.update(nm_groups)
    return sorted((sorted(ps) for ps in groups.values()), key=lambda ps: ps[0]), sorted(amb_rows)


def game_groups(rows):
    return game_groups_ex(rows)[0]


def nonclean_note(summ):
    """全綠逐列判；款以最後一行為準計通過時，要說明為何仍非全綠（無此情況回空字串）。"""
    n = summ.get("nonclean_in_clean_games") or 0
    return (f"{n} 列非乾淨（同款以最後一次計為通過）；全綠判定逐列，任一列非乾淨（含同款較早列）即非全綠" if n else "")


def ambiguity_note(summ):
    """報告可見的警示文字（無歧義回空字串）。"""
    n = len(summ.get("ambiguous_rows") or [])
    return (f"{n} 列沒有 code、卻同時對得上多個不同 code 的款（list_idx／名稱相同），已各自成一款、未併入任何款（不影響全綠，請人工確認）"
            if n else "")


def retest_links(rows):
    """解析 retest_of 鏈。回傳 (links, problems)。

    links：{列位置: 被取代的原列位置}，只收「完全合法」的連結。
    problems：[(列位置, 原因代碼)] —— 斷鏈一律不採用（原列與重測列都照常計入統計），由驗證器報錯。
    合法＝retest_of 是整數、指到唯一存在的 idx、不是自己、原列 idx 較小、同款、本列 status 不是乾淨 PASS，
    一輪一行時原列與重測列 `round` 相同，且沒有另一列也重測同一原列（分叉＝歧義，一律不採用）。
    """
    by_idx = {}
    for pos, g in enumerate(rows):
        if is_int(g.get("idx")):
            by_idx.setdefault(g["idx"], []).append(pos)
    cand, problems = {}, []
    for pos, g in enumerate(rows):
        t = g.get("retest_of")
        if t is None:
            continue
        if not is_int(t):
            problems.append((pos, "retest_of_not_int"))
            continue
        tp = by_idx.get(t)
        if not tp:
            problems.append((pos, "retest_of_missing"))
            continue
        if len(tp) > 1:
            problems.append((pos, "retest_of_ambiguous"))
            continue
        tpos = tp[0]
        if tpos == pos or not (is_int(g.get("idx")) and t < g["idx"]):
            problems.append((pos, "retest_of_not_earlier"))
            continue
        sg = same_game(rows[tpos], g)
        if sg is not True:
            problems.append((pos, "retest_of_other_game" if sg is False else "retest_of_game_unknown"))
            continue
        if classify_status(g.get("status")) == CLEAN_PASS:
            problems.append((pos, "retest_row_is_clean_pass"))
            continue
        ro, rn = rows[tpos].get("round"), g.get("round")
        if (ro is not None or rn is not None) and ro != rn:   # 一輪一行：重測列與原列的輪序必須相同
            problems.append((pos, "retest_of_round_mismatch"))
            continue
        cand[pos] = tpos
    fork = {}
    for pos, tpos in cand.items():
        fork.setdefault(tpos, []).append(pos)
    links = {}
    for tpos, ps in fork.items():
        if len(ps) > 1:
            problems.extend((p, "retest_fork") for p in ps)
        else:
            links[ps[0]] = tpos
    return links, sorted(problems)


def effective_rows(rows):
    """「同款取最後一次」：剔除被合法 retest_of 取代的原列，其餘一律保留（含斷鏈者）。

    只由 retest_of 鏈決定（不用 name／code 去重——逐輪一款多列不是重測）。沒有 retest_of 的資料＝原樣。
    回傳 (kept_rows, info)；info = {"superseded": N, "broken": 斷鏈數}。
    統計／覆蓋率用 kept_rows；餘額鏈請用全部列。
    """
    links, problems = retest_links(rows)
    dead = set(links.values())
    kept = [g for pos, g in enumerate(rows) if pos not in dead]
    return kept, {"superseded": len(dead), "broken": len(problems)}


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


_RANK = {CLEAN_PASS: 0, CONDITIONAL_PASS: 1, FAIL: 2, UNKNOWN: 3}


def _last(eff, ps):
    """一批列中「最後一行」＝idx 最大者（idx 缺／非整數者排在有 idx 者之前；同 idx 取檔內較後者）。"""
    return max(ps, key=lambda p: (is_int(eff[p].get("idx")), eff[p].get("idx") if is_int(eff[p].get("idx")) else 0, p))


def game_grades(eff):
    """每款一個分級（依首次出現順序）。已先套 retest_of 取代；再依「以最後一行為準」：
    - 非逐輪的同款多列（無 retest_of 的重複執行）→ 取 idx 最大的那一行（舊規範「以新行為準」）；
    - 一輪一行（各列有不同 round）→ 同 round 多列先取最後一行，再對各輪取最差。
    未知＞非通過＞附條件通過＞乾淨通過。四支工具的「N 款」都來自這裡；all_green 仍逐列判（見 summarize_games）。
    """
    out = []
    for ps in game_groups(eff):
        plain = [p for p in ps if not is_int(eff[p].get("round"))]
        by_round = {}
        for p in ps:
            if is_int(eff[p].get("round")):
                by_round.setdefault(eff[p]["round"], []).append(p)
        chosen = ([_last(eff, plain)] if plain else []) + [_last(eff, v) for v in by_round.values()]
        out.append(max((classify_status(eff[p].get("status")) for p in chosen), key=lambda c: _RANK[c]))
    return out


def dup_rows(eff):
    """同款重複執行的列數（不含一輪一行的合法多列）：每款 (非逐輪列數−1) ＋ (逐輪列數−不重複輪序數)。"""
    n = 0
    for ps in game_groups(eff):
        plain = [p for p in ps if not is_int(eff[p].get("round"))]
        rr = [eff[p]["round"] for p in ps if is_int(eff[p].get("round"))]
        n += max(len(plain) - 1, 0) + (len(rr) - len(set(rr)))
    return n


def summarize_games(games, bad_lines=0):
    """四支工具共用的統計口徑：先套 retest_of 取代（effective_rows），再逐款「以最後一行為準」分級（見 game_grades）。

    回傳 summarize_statuses 同形的 dict，但 CLEAN_PASS／CONDITIONAL_PASS／FAIL／UNKNOWN 是「款數」，
    另附：row_<級別>（列數，警示文字用）、games（不重複款數）、grades、eff、superseded（被取代列數＝採用的重測連結數）、
    broken（斷鏈數）。all_green 與逐列算法等價（任何一列非乾淨 → 該款非乾淨）。
    """
    eff, info = effective_rows(games)
    summ = summarize_statuses(eff, bad_lines)
    grades = game_grades(eff)
    summ["ambiguous_rows"] = game_groups_ex(eff)[1]
    # 「以最後一次計為通過」的款裡，仍有幾列本身非乾淨（全綠逐列判，這些列會讓報告非全綠，需要明說）
    summ["nonclean_in_clean_games"] = sum(
        1 for ps, gr in zip(game_groups(eff), grades) if gr == CLEAN_PASS
        for p in ps if classify_status(eff[p].get("status")) != CLEAN_PASS)
    for k in (CLEAN_PASS, CONDITIONAL_PASS, FAIL, UNKNOWN):
        summ["row_" + k] = summ[k]
        summ[k] = sum(1 for v in grades if v == k)
    summ.update(games=len(grades), grades=grades, dup_rows=dup_rows(eff), eff=eff, superseded=info["superseded"], broken=info["broken"],
                rows_all=len(games))
    summ["total"] = len(games)
    return summ


def _rc(summ, k):
    """警示文字用的『列數』：summarize_games 的 row_<級別>；舊式 summarize_statuses 結果直接用本身計數。"""
    return summ.get("row_" + k, summ[k])


def status_warnings_html(summ, bad_lines=0):
    """報告本體的警示區塊（無事可警示時回空字串）。內嵌樣式，各版型共用。

    紅：UNKNOWN 狀態（列出原值）、games.jsonl 壞行。琥珀：附條件通過（分開顯示，不算全綠）。
    """
    parts = []
    if _rc(summ, UNKNOWN):
        vals = "、".join(f"{esc(k)} × {v}" for k, v in summ["unknown_values"].items())
        parts.append(
            '<div style="background:#FBE8E5;border:1px solid #EBB3AC;border-left:4px solid #BC392C;'
            'color:#7a1f16;padding:10px 14px;margin:10px 0;border-radius:4px;font-size:13.5px">'
            f'<b>未知狀態 {_rc(summ, UNKNOWN)} 列（不算通過、不算全綠）</b>：{vals}。'
            '請確認是否為新狀態值，並登記於 report_common.py 的狀態分級表。</div>')
    if bad_lines:
        parts.append(
            '<div style="background:#FBE8E5;border:1px solid #EBB3AC;border-left:4px solid #BC392C;'
            'color:#7a1f16;padding:10px 14px;margin:10px 0;border-radius:4px;font-size:13.5px">'
            f'<b>games.jsonl 有 {bad_lines} 行壞資料被跳過</b>：本報告數字僅以可解析的 '
            f'{summ["total"]} 列計算，可能少計。請修復來源檔後重產。</div>')
    if _rc(summ, CONDITIONAL_PASS):
        vals = "、".join(f"{esc(k)} × {v}" for k, v in summ["conditional_values"].items())
        parts.append(
            '<div style="background:#FBF0DC;border:1px solid #EBCF92;border-left:4px solid #A8650A;'
            'color:#6e430a;padding:10px 14px;margin:10px 0;border-radius:4px;font-size:13.5px">'
            f'<b>附條件通過 {_rc(summ, CONDITIONAL_PASS)} 列（有成立下注但帶保留條件，不計入乾淨通過、不算全綠）</b>：{vals}。</div>')
    return "".join(parts)


def status_warnings_md(summ, bad_lines=0):
    """status_warnings_html 的 markdown 版（run-summary.md 用）。"""
    L = []
    if _rc(summ, UNKNOWN):
        vals = "、".join(f"`{k}` × {v}" for k, v in summ["unknown_values"].items())
        L.append(f"- **[警示] 未知狀態 {_rc(summ, UNKNOWN)} 列（不算通過、不算全綠）**：{vals}")
    if bad_lines:
        L.append(f"- **[警示] games.jsonl 有 {bad_lines} 行壞資料被跳過**，數字僅以可解析的 {summ['total']} 列計算")
    if _rc(summ, CONDITIONAL_PASS):
        vals = "、".join(f"`{k}` × {v}" for k, v in summ["conditional_values"].items())
        L.append(f"- **附條件通過 {_rc(summ, CONDITIONAL_PASS)} 列**（不算全綠）：{vals}")
    return L


# ---------- 格式化 ----------
def num(x):
    """數值（有限）。NaN／±Infinity 不算數值（json 會讀進來，不能讓它進加總或當成已量到）。"""
    return isinstance(x, (int, float)) and math.isfinite(x)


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
    # 先看 bo_* 原欄位：舊資料的 `betid` 有時其實是後台單號（來源未確認）；
    # ALIAS 已不再把 bo_betid 回填進 betid，但呼叫端仍須以 bo_* 優先判來源。
    for k in ("bo_betid", "bo_betids"):
        if g.get(k) not in (None, ""):
            return "bo"
    if g.get("betid") not in (None, ""):
        return "ingame"
    return None


def betid_str(g, sep=", "):
    """注單號字串：`bo_betid` 優先，退回 `betid`。

    優先序不可反過來：對帳釘回的後台注單號才是可逐筆對單的鍵，`betid` 只是遊戲端注單號。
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
