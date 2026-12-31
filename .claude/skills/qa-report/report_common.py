# -*- coding: utf-8 -*-
"""report_common.py — 報告產生器共用：games.jsonl 載入（容錯）+ 欄位正規化 + 格式化。

欄位定義的唯一真源是 docs/games-jsonl-schema.md；歷史 run 用過另一套別名欄位，
normalize_games() 統一補到 canonical 欄（不覆蓋既有值），新舊 jsonl 都吃得下。
"""
import html
import json
import math
import os
import re
import sys
import unicodedata
import urllib.parse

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
# 第五種「款分級」（不是 status，不寫回 games.jsonl）：下注成立但沒有有效截圖的通過類列，不計入通過。
NO_SHOT = "NO_SHOT"
NO_SHOT_MARK = "缺截圖，不計入通過"

CLEAN_PASS_STATUSES = frozenset({"PASS"})
CONDITIONAL_PASS_STATUSES = frozenset({
    "PASS_PARTIAL", "PASS_WITH_ANOMALY", "PASS_ON_RETEST", "PASS_LATE_SETTLED", "PASS_PENDING_BO",
    "PASS_BET_NOT_MINIMUM", "PASS_MANUAL_RETEST", "PASS_UNSETTLED",
})
FAIL_STATUSES = frozenset({
    # runner 定義（game-batch-runner.md「status 合法值」）
    "SPIN_NO_DELTA", "BET_NOT_PLACED", "BET_UNCONFIRMED", "BAL_UNREADABLE", "OOPS_UNRECOVERED", "LOAD_FAIL",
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


_RANK = {CLEAN_PASS: 0, CONDITIONAL_PASS: 1, NO_SHOT: 2, FAIL: 3, UNKNOWN: 4}


def _last(eff, ps):
    """一批列中「最後一行」＝idx 最大者（idx 缺／非整數者排在有 idx 者之前；同 idx 取檔內較後者）。"""
    return max(ps, key=lambda p: (is_int(eff[p].get("idx")), eff[p].get("idx") if is_int(eff[p].get("idx")) else 0, p))


def lacks_shot(report_dir, row, listing=None):
    """通過類列且沒有有效截圖（欄位不是 ok，或任一張不是 ok）。判定與驗證器同一份（resolve_shots）。
    非通過類列一律 False：它們維持原分類，不重複計數。"""
    if not is_passing_family(row.get("status")):
        return False
    field, items = resolve_shots(report_dir, row, listing)
    return field != "ok" or any(st != "ok" for _, st in items)


def game_grades(eff, noshot=frozenset()):
    """每款一個分級（依首次出現順序）。已先套 retest_of 取代；再依「以最後一行為準」：
    - 非逐輪的同款多列（無 retest_of 的重複執行）→ 取 idx 最大的那一行（舊規範「以新行為準」）；
    - 一輪一行（各列有不同 round）→ 同 round 多列先取最後一行，再對各輪取最差。
    未知＞非通過＞缺截圖＞附條件通過＞乾淨通過。noshot＝缺截圖的列位置（見 lacks_shot）。四支工具的「N 款」都來自這裡；all_green 仍逐列判（見 summarize_games）。
    """
    out = []
    for ps in game_groups(eff):
        plain = [p for p in ps if not is_int(eff[p].get("round"))]
        by_round = {}
        for p in ps:
            if is_int(eff[p].get("round")):
                by_round.setdefault(eff[p]["round"], []).append(p)
        chosen = ([_last(eff, plain)] if plain else []) + [_last(eff, v) for v in by_round.values()]
        out.append(max((NO_SHOT if p in noshot else classify_status(eff[p].get("status")) for p in chosen),
                       key=lambda c: _RANK[c]))
    return out


def dup_rows(eff):
    """同款重複執行的列數（不含一輪一行的合法多列）：每款 (非逐輪列數−1) ＋ (逐輪列數−不重複輪序數)。"""
    n = 0
    for ps in game_groups(eff):
        plain = [p for p in ps if not is_int(eff[p].get("round"))]
        rr = [eff[p]["round"] for p in ps if is_int(eff[p].get("round"))]
        n += max(len(plain) - 1, 0) + (len(rr) - len(set(rr)))
    return n


def summarize_games(games, bad_lines=0, report_dir=None, listing=None):
    """四支工具共用的統計口徑：先套 retest_of 取代（effective_rows），再逐款「以最後一行為準」分級（見 game_grades）。

    回傳 summarize_statuses 同形的 dict，但 CLEAN_PASS／CONDITIONAL_PASS／FAIL／UNKNOWN 是「款數」，
    另附：row_<級別>（列數，警示文字用）、games（不重複款數）、grades、eff、superseded（被取代列數＝採用的重測連結數）、
    broken（斷鏈數）。all_green 與逐列算法等價（任何一列非乾淨 → 該款非乾淨）。

    給了 report_dir 才評估截圖：NO_SHOT＝缺截圖的款數（不計入乾淨／附條件通過），row_NO_SHOT＝缺截圖列數
    （不含被重測取代的列），noshot_idx＝那些列的 idx，noshot_ids＝全部列（含被取代）中缺截圖者的 id()，
    noshot_game_ids＝分級為缺截圖的款其所有列的 id()。沒給 report_dir＝沒評估，NO_SHOT／row_NO_SHOT 為 None（不是 0）。
    all_green 不含缺截圖（擋全綠由驗證器的 screenshot_evidence 負責）。
    """
    eff, info = effective_rows(games)
    summ = summarize_statuses(eff, bad_lines)
    noshot, noshot_ids = frozenset(), set()
    if report_dir is not None:
        if listing is None:
            listing = shot_listing(report_dir)
        noshot = frozenset(p for p, g in enumerate(eff) if lacks_shot(report_dir, g, listing))
        noshot_ids = {id(g) for g in games if lacks_shot(report_dir, g, listing)}
    grades = game_grades(eff, noshot)
    summ["ambiguous_rows"] = game_groups_ex(eff)[1]
    # 「以最後一次計為通過」的款裡，仍有幾列本身非乾淨（全綠逐列判，這些列會讓報告非全綠，需要明說）
    summ["nonclean_in_clean_games"] = sum(
        1 for ps, gr in zip(game_groups(eff), grades) if gr == CLEAN_PASS
        for p in ps if classify_status(eff[p].get("status")) != CLEAN_PASS)
    for k in (CLEAN_PASS, CONDITIONAL_PASS, FAIL, UNKNOWN):
        summ["row_" + k] = summ[k]
        summ[k] = sum(1 for v in grades if v == k)
    evaluated = report_dir is not None
    summ[NO_SHOT] = sum(1 for v in grades if v == NO_SHOT) if evaluated else None
    summ["row_" + NO_SHOT] = len(noshot) if evaluated else None
    summ["noshot_idx"] = [eff[p].get("idx") for p in sorted(noshot)]
    summ["noshot_ids"] = noshot_ids
    summ["noshot_game_ids"] = {id(eff[p]) for ps, gr in zip(game_groups(eff), grades) if gr == NO_SHOT for p in ps}
    summ.update(games=len(grades), grades=grades, dup_rows=dup_rows(eff), eff=eff, superseded=info["superseded"], broken=info["broken"],
                rows_all=len(games))
    summ["total"] = len(games)
    return summ


def _rc(summ, k):
    """警示文字用的『列數』：summarize_games 的 row_<級別>；舊式 summarize_statuses 結果直接用本身計數。"""
    return summ.get("row_" + k, summ[k])


def _noshot_text(summ):
    """缺截圖警示內文（沒有缺截圖列、或沒評估 → 空字串）。"""
    n = summ.get("row_" + NO_SHOT)
    if not n:
        return ""
    # 列數與款數分開講：缺圖列不一定落在被計入的列（同款重複執行較早的列、非通過款的其他輪），兩個數字不是同一批
    return (f"缺截圖列 {n} 列（下注成立但沒有有效截圖，status 照實保留）：{_fmt_rows(summ['noshot_idx'])}；"
            f"因此不計入通過 {summ[NO_SHOT]} 款")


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
            '請確認是否為新狀態值，並補進狀態分級表。</div>')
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
    if _noshot_text(summ):
        parts.append(
            '<div style="background:#FBF0DC;border:1px solid #EBCF92;border-left:4px solid #A8650A;'
            'color:#6e430a;padding:10px 14px;margin:10px 0;border-radius:4px;font-size:13.5px">'
            f'<b>{esc(_noshot_text(summ))}</b></div>')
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
    if _noshot_text(summ):
        L.append(f"- **[警示] {_noshot_text(summ)}**")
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


# ---------- 清單／run-meta 載入（N2）----------
def lkey(v):
    """清單 idx／list_idx 的查表鍵：整數或純數字字串 → int；其餘 None（bool 不算）。"""
    if is_int(v):
        return v
    if isinstance(v, str) and v.strip().isdigit():
        return int(v.strip())
    return None


def load_game_list_ex(path):
    """同 load_game_list，但回傳 (list, unenumerable)。

    頂層是 object、"games" 缺或為空 list、且帶任一標記（source=="unenumerable"、enumerable 為 false、unenumerable 為 true）＝「不可列舉」標記檔
    （例如真人類供應商無法列出遊戲）→ ([], True)，不報錯。games 非空時照一般清單。沒有標記的空清單／沒有 games 的 object＝形狀錯（空清單由 coverage_check 判，object 由 ValueError）。
    """
    if not os.path.exists(path):
        return None, False
    try:
        with open(path, encoding="utf-8") as f:
            peek = json.load(f)
    except Exception:  # noqa: BLE001
        return load_game_list(path), False      # 由 load_game_list 丟出統一的錯誤訊息
    if isinstance(peek, dict) and not peek.get("games") and (
            peek.get("source") == "unenumerable" or peek.get("enumerable") is False
            or peek.get("unenumerable") is True):
        # games 缺或為空、且帶任一標記（source=="unenumerable"／enumerable:false／unenumerable:true）＝不可列舉
        if "games" not in peek or isinstance(peek["games"], list):
            return [], True
    return load_game_list(path), False


def load_game_list(path):
    """讀 full-game-list.json。檔案不存在 → None（＝無清單）。
    檔案存在但 JSON 壞、頂層不是 list／{"games":[…]}、或元素不是 object → 丟 ValueError（呼叫端必須非零退出，
    不可假裝沒清單）。接受頂層 list 或 {"games": [...]}；回傳 list[dict]。
    """
    if not os.path.exists(path):
        return None
    try:
        with open(path, encoding="utf-8") as f:
            data = json.load(f)
    except Exception as e:  # noqa: BLE001
        raise ValueError(f"{path} 存在但無法解析（{type(e).__name__}: {e}）；請修復或移除後重產")
    if isinstance(data, dict):
        if "games" not in data:
            raise ValueError(f"{path} 頂層是 object 但沒有 \"games\" 鍵（須為頂層 list 或 {{\"games\":[…]}}）")
        data = data["games"]
    if not isinstance(data, list):
        raise ValueError(f"{path} 的清單不是 list（實際 {type(data).__name__}）")
    bad = [i for i, e in enumerate(data) if not isinstance(e, dict)]
    if bad:
        raise ValueError(f"{path} 有 {len(bad)} 個元素不是 JSON object（第 {bad[0]} 項起）")
    return data


def load_run_meta(path):
    """讀 run-meta.json：不存在／壞／頂層非 object 一律回 {}（不崩潰；壞檔由驗證器判致命，產生器照驗證器結果走）。"""
    try:
        with open(path, encoding="utf-8") as f:
            m = json.load(f)
    except Exception:  # noqa: BLE001
        return {}
    return m if isinstance(m, dict) else {}


# ---------- 覆蓋判定（PR-C2）----------
def _int_list(v):
    return isinstance(v, list) and all(is_int(x) for x in v)


PLAN_SOURCE = "init_run_meta"      # 清單項的正面標記：由 init_run_meta --game 寫出的預定項目（才做名稱比對；不用「沒有別的標記」來定義）


def _plan_name(v):
    return v.strip() if isinstance(v, str) else None


def _fmt_ids(ids, limit=20):
    ids = sorted(ids)
    s = "、".join(str(i) for i in ids[:limit])
    return s + (f"…（共 {len(ids)} 款）" if len(ids) > limit else "")


def coverage_check(rows, glist, meta, *, unenumerable=False):   # unenumerable 為 keyword-only：舊呼叫多傳一個 profile 字串時會直接報錯，不會被靜默吃成 unenumerable
    """覆蓋判定＋N4：核心判定之後，idx 非整數列（含不可列舉）一律加一條 data_fix 原因；blocks＝reasons 非空。"""
    out = _coverage_core(rows, glist, meta, unenumerable=unenumerable)
    n = out["bad_idx_rows"]
    if n:
        text = f"{n} 列無有效 idx，未納入餘額鏈（idx 須為整數）"
        out["reasons"].append(text)
        out["reason_codes"].append({"code": "bad_idx_rows", "kind": "data_fix", "text": text})
    out["blocks"] = bool(out["reasons"])
    out["display_text"] = _coverage_display(out)
    if not unenumerable:
        out["notes"].extend(_code_notes(rows, glist))
    return out


def _code_notes(rows, glist, limit=10):
    """每列的 code 對 list_idx 那一項清單的 code。只提醒：不進 reasons，不影響全綠與覆蓋數字。
    沒有清單＝沒有可比的對象（覆蓋判定另報）；全部可比且一致時不出聲。"""
    def norm(v):
        return "" if v is None else str(v).strip()

    entries = {}
    for e in glist or []:
        if isinstance(e, dict) and lkey(e.get("idx")) is not None:
            entries.setdefault(lkey(e.get("idx")), []).append(norm(e.get("code")))
    if not glist or not rows:
        return []
    compared, wrong = 0, {}
    for g in rows:
        found = entries.get(g.get("list_idx")) if is_int(g.get("list_idx")) else None
        want = found[0] if found and len(found) == 1 else ""      # 清單 idx 重複＝不知道是哪一項，不比
        got = norm(g.get("code"))
        if want and got:
            compared += 1
        if want and got != want:
            wrong.setdefault((g["list_idx"], want, got), []).append(g.get("idx"))
    count = f"{compared}／{len(rows)} 列可比"
    if wrong:
        shown = [f"list_idx {k} 清單「{want}」" + (f"≠紀錄「{got}」" if got else "、紀錄沒寫") + f"（{_fmt_rows(ids)}）"
                 for (k, want, got), ids in list(wrong.items())[:limit]]
        more = f"…（共 {len(wrong)} 組）" if len(wrong) > limit else ""
        return [f"遊戲代碼與清單不一致（只提醒，不影響全綠與覆蓋數字；{count}）：{'；'.join(shown)}{more}"]
    if not compared:
        return [f"遊戲代碼比對：{count}（清單或紀錄沒有代碼、或對不到清單項），沒有比"]
    if compared < len(rows):
        return [f"遊戲代碼比對：{count}，沒有不一致；其餘清單或紀錄沒有代碼、或對不到清單項，沒有比"]
    return []


def _coverage_display(cov):
    """報告顯示用的覆蓋率文字。預定清單有名稱不符／列未歸入／形狀錯時，不得單獨顯示成「1/1」這種看似完整覆蓋的數字。
    不改 cov["text"]（機器欄位照舊）。"""
    codes = {x["code"] for x in cov["reason_codes"]}
    labels = []
    if "name_mismatch" in codes:
        labels.append("名稱不符")
    if "plan_unbound_rows" in codes:
        labels.append("有列未歸入預定項目")
    if "plan_shape" in codes:
        labels.append("預定清單形狀錯")
    other = []
    if "bad_idx_rows" in codes:
        other.append("有列 idx 非整數")
    if "planned_not_subset" in codes:
        other.append("指定範圍含清單外項目")
    if codes & {"planned_shape", "partial_confirmed_shape"}:
        other.append("範圍／確認欄位形狀錯")
    if not labels and other:
        return f"覆蓋不可信（{'、'.join(other)}）"
    if not labels:
        return cov["text"]
    if cov.get("plan_total") is not None and "plan_shape" not in codes:
        return f"預定項目已測 {cov.get('plan_tested') or 0}/{cov['plan_total']}（{'、'.join(labels)}）"
    return f"預定項目覆蓋不可信（{'、'.join(labels)}）"


# ---- 報告呈現分級：全綠＝ok、不綠＝notgreen、致命（驗證器 rc=2）＝fatal ----
FATAL_CHIP = "致命：資料無法驗證"
FATAL_NOTE = "致命：資料無法驗證，下列逐列狀態不可採信"
ROWSTATE_NOTE = "（列狀態，不含格式／覆蓋判定）"


def coverage_text(cov, level):
    """報告顯示用覆蓋文字（四個輸出共用）：致命時資料無法驗證，不得顯示 N/N 這種看似完整的覆蓋。"""
    t = cov["display_text"]
    if level == "fatal" and re.search(r"\d+\s*/\s*\d+", t):      # 致命＋看似完整的 N/N → 改為不可驗證；「未知（…）」本來就不是完整覆蓋，維持
        return "覆蓋不可驗證（資料致命）"
    return t


# ---------- 截圖證據（驗證器與三支產生器共用的唯一解析器）----------
SHOT_EXTS = (".png", ".jpg", ".jpeg")
_PNG_MAGIC = b"\x89PNG\r\n\x1a\n"
_JPEG_MAGIC = b"\xff\xd8\xff"
SHOT_STATE_TEXT = {"ok": "有效", "missing": "檔案不存在", "empty": "檔案為 0 byte",
                   "not_image": "內容不是圖檔（magic bytes 不符）", "bad_name": "檔名不合規則"}


def shot_listing(report_dir):
    """screenshots/ 目錄清單 {NFC 正規化名: [實際檔名…]}（同一 NFC 鍵可有多個實體檔，不互相覆蓋）；
    一次 listdir，呼叫端存起來共用（驗證器、產生器各一次）。screenshots 不存在或讀不到＝空 dict。
    NFC 對照是為了 macOS（檔名常為 NFD）上中文檔名不誤判 missing；大小寫不做任何折疊。"""
    out = {}
    try:
        for n in sorted(os.listdir(os.path.join(report_dir, "screenshots"))):
            out.setdefault(unicodedata.normalize("NFC", n), []).append(n)
    except OSError:
        return {}
    return out


def shot_pick(listing, name):
    """列上檔名 → (實體檔名或 None, 是否 NFC 撞名無法決定)。精確名優先；沒有精確名才走 NFC 對照；
    NFC 對到多個實體檔而沒有精確名＝撞名（不任選，呼叫端判 bad_name）。"""
    cands = listing.get(unicodedata.normalize("NFC", name), [])
    if name in cands:
        return name, False
    if len(cands) == 1:
        return cands[0], False
    return None, len(cands) > 1


def shot_state(report_dir, name, listing=None):
    """單一截圖檔名的狀態：ok／missing／empty／not_image／bad_name。
    name 只做字串規則（非字串、空、含斜線或反斜線、含 ..、絕對路徑、副檔名非 png/jpg/jpeg ＝ bad_name）；
    之後所有安全與內容檢查（非 symlink、realpath 為 screenshots 內的直接子檔、isfile、大小、magic bytes）
    一律以「最終要開的實體檔名 actual」為對象，不信 name。
    listing＝shot_listing() 的結果（不給就現列一次）；檔名須在清單內且大小寫完全一致（精確優先，其次 NFC 對照；
    NFC 撞名多檔且無精確名＝bad_name）。"""
    if not isinstance(name, str) or not name or name != name.strip():
        return "bad_name"
    if "/" in name or "\\" in name or ".." in name or "\x00" in name or os.path.isabs(name) or os.path.basename(name) != name:
        return "bad_name"
    if os.path.splitext(name)[1].lower() not in SHOT_EXTS:
        return "bad_name"
    sdir = os.path.join(report_dir, "screenshots")
    if os.path.islink(sdir):          # screenshots 目錄本身是 symlink：可借別場目錄的證據，一律不認
        return "bad_name"
    base = os.path.realpath(sdir)
    try:
        # 大小寫完全一致才算存在：不分大小寫的檔案系統（Windows／macOS）上 G1.PNG 也開得到 g1.png，但換到別台就斷
        if listing is None:
            listing = shot_listing(report_dir)
        actual, ambiguous = shot_pick(listing, name)
        if ambiguous:
            return "bad_name"
        if actual is None:
            return "missing"
        path = os.path.join(base, actual)
        if os.path.islink(path) or os.path.dirname(os.path.realpath(path)) != base:
            return "bad_name"
        if not os.path.isfile(path):
            return "missing"
        if os.path.getsize(path) <= 0:
            return "empty"
        with open(path, "rb") as f:
            head = f.read(8)
    except OSError:
        return "missing"
    if head.startswith(_PNG_MAGIC) or head.startswith(_JPEG_MAGIC):
        return "ok"
    return "not_image"


def resolve_shots(report_dir, row, listing=None):
    """列的截圖解析：回 (field, [(name, state)…])。field＝"missing"（無此欄／null）｜"not_list"｜"empty"｜"ok"（非空陣列）。
    非字串元素以 repr 當名、state=bad_name。絕不從 idx 推檔名、不掃目錄。"""
    if not isinstance(row, dict) or "screenshots" not in row or row.get("screenshots") is None:
        return "missing", []
    v = row["screenshots"]
    if not isinstance(v, list):
        return "not_list", []
    if not v:
        return "empty", []
    if listing is None:
        listing = shot_listing(report_dir)
    return "ok", [((n if isinstance(n, str) else repr(n)), shot_state(report_dir, n, listing)) for n in v]


def shot_links_html(report_dir, row, listing=None):
    """明細表「截圖」欄：每檔相對連結 screenshots/<quote(name)>；缺檔標「缺」、無欄位標「無截圖」。
    只有檔名規則合格（state 非 bad_name）的才給連結，bad_name 轉義後純文字。"""
    field, items = resolve_shots(report_dir, row, listing)
    if field != "ok":
        return '<span style="color:#BC392C">無截圖</span>'
    if listing is None:
        listing = shot_listing(report_dir)
    parts = []
    for name, st in items:
        if st == "bad_name":
            parts.append(f'<span style="color:#BC392C">{esc(name)}（檔名不合規則）</span>')
            continue
        actual = shot_pick(listing, name)[0] or name       # href 指向實際被驗證的實體檔名（NFD 實體檔＋NFC 列名時才不會斷）；顯示文字仍是列上的 name
        a = f'<a href="screenshots/{urllib.parse.quote(actual)}" target="_blank" rel="noopener">{esc(name)}</a>'
        parts.append(a if st == "ok" else a + f'<span style="color:#BC392C">（缺：{esc(SHOT_STATE_TEXT[st])}）</span>')
    return "<br>".join(parts)


SHOT_COL_NOTE = "連結需與 screenshots 資料夾放在一起才能開啟"


def shot_counts(report_dir, games):
    """KPI：(列上引用且有效的不重複實體檔數, 目錄內未被引用的圖檔數)。未引用只數 screenshots/ 內副檔名為 png/jpg/jpeg 的一般檔。
    NFC 撞名而無法決定指哪個檔時，兩個實體檔都不算被引用（都算未引用）。"""
    listing = shot_listing(report_dir)
    ref_ok, ref_files = set(), set()
    for g in games:
        _, items = resolve_shots(report_dir, g, listing)
        for n, st in items:
            actual, _amb = shot_pick(listing, n) if isinstance(n, str) else (None, False)
            if actual is not None:
                ref_files.add(actual)
                if st == "ok":
                    ref_ok.add(actual)
    d = os.path.join(report_dir, "screenshots")
    # 只數圖檔（png/jpg/jpeg 一般檔）：.DS_Store／Thumbs.db／txt 等雜檔不算「未被引用的截圖」
    present = [f for fs in listing.values() for f in fs
               if os.path.splitext(f)[1].lower() in SHOT_EXTS and os.path.isfile(os.path.join(d, f))]
    return len(ref_ok), len([f for f in present if f not in ref_files])


def present_level(all_green, vres):
    if all_green:
        return "ok"
    return "fatal" if vres.get("rc") == 2 else "notgreen"


def not_green_reason(vres, cov, limit=110):
    """頂端「不算全綠：<主要原因>」的原因文字（取最主要的一條，截斷）。"""
    if vres.get("fatal"):
        t = str(vres["fatal"])
    elif cov.get("reasons"):
        t = str(cov["reasons"][0])
    elif vres.get("error_count"):
        n_shot = ((vres.get("checks") or {}).get("screenshot_evidence") or {}).get("errors", 0)
        if n_shot and n_shot == vres["error_count"]:
            t = f"截圖證據不合格 {n_shot} 項（列上 screenshots 缺欄位、空陣列、檔案不存在、0 byte、非圖檔或檔名不合規則）"
        elif n_shot:
            t = f"格式驗證 {vres['error_count']} 項錯誤（含截圖證據不合格 {n_shot} 項）"
        else:
            t = f"格式驗證 {vres['error_count']} 項錯誤"
    elif vres.get("stakes") and not vres["stakes"]["ok"]:
        t = vres["stakes"]["lines"][0]
    else:
        t = "有非乾淨通過的列或檢查未通過"
    return t if len(t) <= limit else t[:limit] + "…"


def _fmt_rows(idxs, limit=10):
    """列 idx 清單的截斷顯示（超過 limit 列總數，不靜默截斷）。"""
    idxs = list(idxs)
    return "、".join(f"idx {i}" for i in idxs[:limit]) + (f"…（共 {len(idxs)} 列）" if len(idxs) > limit else "")


def _coverage_core(rows, glist, meta, *, unenumerable=False):
    """覆蓋判定（三支產生器共用的唯一實作）。

    rows＝games 列（全部列、已正規化）；glist＝load_game_list 的結果（None 或空＝無清單）；
    meta＝run-meta dict；unenumerable＝清單為不可列舉標記檔。
    回傳 dict：blocks（bool）、reasons（擋綠原因）、notes（提示，不擋）、ran／listed／text（run-summary 覆蓋率）、
    missing（缺的 list_idx）、unplaced（缺 list_idx 的列數）、bad_idx_rows（idx 非整數列數，N4）。
    """
    meta = meta if isinstance(meta, dict) else {}
    reasons, notes, reason_codes = [], [], []
    out = {"blocks": False, "reasons": reasons, "notes": notes, "reason_codes": reason_codes, "ran": None, "listed": None, "text": "",
           "missing": [], "unplaced": 0, "outside": [], "planned": None,
           "bad_idx_rows": sum(1 for g in rows if not is_int(g.get("idx"))),
           "name_mismatches": [], "plan_strict": False, "plan_total": None, "plan_tested": None, "display_text": "",
           "list_idx_bad": False}      # 清單項 idx 缺／壞／重複（不看是否已確認）：報告不顯示「款數/清單款數」分母

    def add(code, kind, text):   # 擋綠原因：reasons 與 reason_codes 一一對應；kind＝confirmable（可請測試人員確認）｜data_fix（需修正資料）
        reasons.append(text)
        reason_codes.append({"code": code, "kind": kind, "text": text})

    def stop(code, msg):    # 資料／欄位問題（data_fix）
        add(code, "data_fix", msg)

    keys = [lkey(e.get("idx")) for e in (glist or []) if isinstance(e, dict)]
    list_set = {k for k in keys if k is not None}
    bad_entries = [i for i, k in enumerate(keys) if k is None]                       # idx 缺／壞（小數、bool、非數字）
    dup_keys = sorted({k for k in keys if k is not None and keys.count(k) > 1})       # idx 重複
    ran_all = {g["list_idx"] for g in rows if is_int(g.get("list_idx"))}
    # 預定清單（封閉規則）：清單只要有任一項帶 "source" 鍵（任何值）就視為 init_run_meta 寫出的預定清單，套用嚴格規則：
    #   每列必須歸到某個預定項且名稱相符；不接受任何確認放行（partial_confirmed 一律無效）；標記形狀不對就擋。
    # 沒有任何項帶 source 的清單（SKILL run mode 抓的清單、手寫清單）完全不套用——站點顯示名與清單名可能不同源（全庫實測 5 個 run 清單名與列名不同語言）。
    # 第二錨點：run-meta 的 planned_games（init --game 寫入）。有此鍵＝init 曾寫預定清單，即使清單檔之後被洗掉標記、
    # 換成不可列舉檔、刪除或清空，仍套用封閉規則（清單與錨點對不上＝plan_shape）。
    anchored = "planned_games" in meta
    anchor_raw = meta.get("planned_games")
    anchor_valid = (isinstance(anchor_raw, list) and bool(anchor_raw)
                    and all(isinstance(n, str) and n.strip() for n in anchor_raw))
    anchor_names = [_plan_name(n) for n in anchor_raw] if anchor_valid else []
    marked = any(isinstance(e, dict) and "source" in e for e in (glist or []))
    strict = marked or anchored
    out["plan_strict"] = strict
    plan_entries = {}
    if anchored and anchor_valid:
        plan_entries = {i: {"name": n} for i, n in enumerate(anchor_names, 1)}      # 錨點是權威名稱來源
    elif marked:
        for e in glist:
            if isinstance(e, dict) and e.get("source") == PLAN_SOURCE and lkey(e.get("idx")) is not None:
                plan_entries[lkey(e.get("idx"))] = e
    unplaced = sum(1 for g in rows if not is_int(g.get("list_idx")))
    out["unplaced"] = unplaced

    # ---- 欄位形狀 ----
    shape_bad = False
    planned_raw = meta.get("planned_list_idx")
    pc = meta.get("partial_confirmed")
    planned = None
    if planned_raw is not None and strict:
        notes.append("預定清單不接受 planned_list_idx 縮小預期範圍：已忽略，預期集合＝整份預定清單（沒測到的預定項一律不綠）")
    elif planned_raw is not None:
        if not _int_list(planned_raw) or not planned_raw:
            stop("planned_shape", f"run-meta 的 planned_list_idx 形狀錯（須為非空整數 list，實際 {planned_raw!r:.80}）")
            shape_bad = True
        else:
            planned = set(planned_raw)
    pc_missing, pc_no_list, pc_note, pc_unusable = None, False, "", None
    if pc is not None:
        if not isinstance(pc, dict):
            stop("partial_confirmed_shape", f"run-meta 的 partial_confirmed 形狀錯（須為 object，實際 {type(pc).__name__}）")
            shape_bad = True
        else:
            if pc.get("missing_list_idx") is not None:
                if not _int_list(pc["missing_list_idx"]):
                    stop("partial_confirmed_shape", "run-meta 的 partial_confirmed.missing_list_idx 形狀錯（須為整數 list）")
                    shape_bad = True
                else:
                    pc_missing = set(pc["missing_list_idx"])
            if pc.get("no_list") is not None:
                if not isinstance(pc["no_list"], bool):
                    stop("partial_confirmed_shape", "run-meta 的 partial_confirmed.no_list 形狀錯（須為布林）")
                    shape_bad = True
                else:
                    pc_no_list = pc["no_list"]
            if pc.get("list_unusable") is not None:
                if not isinstance(pc["list_unusable"], str):
                    stop("partial_confirmed_shape", "run-meta 的 partial_confirmed.list_unusable 形狀錯（須為字串，值＝當前原因碼）")
                    shape_bad = True
                else:
                    pc_unusable = pc["list_unusable"]
            pc_note = str(pc.get("note") or "").strip()
    if strict and (pc_missing is not None or pc_no_list or pc_unusable is not None):
        pc_missing, pc_no_list, pc_unusable = None, False, None
        notes.append("預定清單（init_run_meta 寫出）不接受確認放行：partial_confirmed 的 missing_list_idx／no_list／list_unusable 已忽略")
    src = str(meta.get("planned_source") or "").strip()
    if planned is not None and not src:
        notes.append("run-meta 有 planned_list_idx 但缺 planned_source（指令原文），請補上以便追溯")
    note_sfx = f"（{pc_note}）" if pc_note else ""
    src_sfx = f"（指定來源：{src}）" if src else ""

    def unusable(code, msg):
        """清單不可用（空清單／清單 idx 有誤）：要 partial_confirmed.list_unusable＝當前原因碼才放行，否則是 confirmable 原因。"""
        if pc_unusable == code:
            notes.append(f"測試人員確認清單不可用：{msg}{note_sfx}")
        else:
            add(code, "data_fix" if strict else "confirmable", msg)

    def handle_missing(scope, ran, K, missing):
        """缺款判定（有清單的主路徑與「只有 planned」的路徑共用）：確認吻合→放行提示；否則加一條 confirmable 原因。"""
        if pc_missing is not None and pc_missing == missing:
            notes.append(f"測試人員確認本次只跑 {ran}/{K} 款{note_sfx}{src_sfx}")
            return
        msg = f"{scope}只跑 {ran} 款，缺 list_idx {_fmt_ids(missing)}"
        named = [f"{k}＝「{_plan_name(plan_entries[k].get('name'))}」" for k in sorted(missing) if k in plan_entries]
        if named:
            msg += f"（預定項目未測到：{'、'.join(named)}）"
        if ran == 0:
            msg += "；預期範圍內實跑 0 款"
        if unplaced:
            msg += f"；另有 {unplaced} 列缺 list_idx、無法歸位"
        if pc_missing is not None:
            msg += f"；partial_confirmed.missing_list_idx 與實際缺款不符（確認 {len(pc_missing)} 款、實際缺 {len(missing)} 款）"
        add("zero_ran" if ran == 0 else ("unplaced_rows" if unplaced else "missing"), "data_fix" if strict else "confirmable", msg)

    def planned_only():
        """沒有可用清單（無清單／空清單／清單 idx 有誤）時，planned 本身是整數集合，仍須比對：missing＝planned−已跑。
        不檢查 planned 是否為清單子集（清單不能用，無從判斷）。回傳覆蓋文字後綴。"""
        if planned is None:
            return ""
        miss = planned - ran_all
        ran_p, K_p = len(planned & ran_all), len(planned)
        out["missing"], out["planned"] = sorted(miss), sorted(planned)
        if miss:
            handle_missing(f"指定範圍 {K_p} 款（清單不可用）", ran_p, K_p, miss)
        return f"；指定範圍 {ran_p}/{K_p}"

    # ---- 空清單檔（存在但 0 項）＝形狀錯，不是「無清單」；比照無清單，須測試人員確認 ----
    if glist is not None and len(glist) == 0 and not unenumerable:
        unusable("empty_list", "full-game-list.json 存在但清單是空的（形狀錯；不能當作無清單，no_list 不適用，須 list_unusable 確認）")

    alt_fields = sorted({k for i in bad_entries for k in ("run_idx", "lobby_idx")
                         if isinstance((glist or [])[i], dict) and k in glist[i]})
    hint_fields = (f"（偵測到欄位 {'、'.join(alt_fields)}；清單項請以 idx 欄存清單序）" if alt_fields else "")
    n_valid, n_valid_ran = len(list_set), len(ran_all & list_set)
    valid_sfx = f"（清單有效 idx {n_valid} 項、其中已跑 {n_valid_ran} 項；確認清單不可用＝連同未跑的有效款一併放行）"
    idx_msgs = []
    if bad_entries:
        idx_msgs.append(f"清單有 {len(bad_entries)} 項 idx 缺／壞（須為整數；第 {_fmt_ids([i + 1 for i in bad_entries])} 項），無法比對覆蓋" + hint_fields + valid_sfx)
    if dup_keys:
        idx_msgs.append(f"清單 idx 重複：{_fmt_ids(dup_keys)}，無法比對覆蓋" + valid_sfx)
    IDX_BAD_TEXT = "未知（清單 idx 有誤）"
    out["list_idx_bad"] = bool(idx_msgs)

    def plan_check():
        """預定清單的封閉規則（只在 strict 時呼叫）：標記形狀、每列歸屬、名稱逐字比對。全部是 data_fix，沒有確認放行的路。"""
        ents = [e for e in (glist or []) if isinstance(e, dict)]
        shape = []
        if anchored:
            if not anchor_valid:
                shape.append(f"run-meta 的 planned_games 形狀錯（須為非空字串 list，實際 {anchor_raw!r:.80}）")
            elif unenumerable:
                shape.append("init 曾寫預定清單（run-meta 有 planned_games），但 full-game-list.json 現在是不可列舉標記檔")
            elif glist is None:
                shape.append("init 曾寫預定清單（run-meta 有 planned_games），但 full-game-list.json 缺檔或無法讀取")
            elif len(glist) == 0:
                shape.append("init 曾寫預定清單（run-meta 有 planned_games），但 full-game-list.json 現在是空的")
            else:
                names = [_plan_name(e.get("name")) if isinstance(e, dict) else None for e in glist]
                idxs = [lkey(e.get("idx")) if isinstance(e, dict) else None for e in glist]
                if names != anchor_names or idxs != list(range(1, len(glist) + 1)):
                    shape.append("full-game-list.json 的名稱／順序與 run-meta 的 planned_games 不同（清單只能由 init 寫入，不可手改）")
        wrong_val = [i + 1 for i, e in enumerate(ents) if "source" in e and e["source"] != PLAN_SOURCE]
        no_mark = [i + 1 for i, e in enumerate(ents) if "source" not in e]
        bad_name = [i + 1 for i, e in enumerate(ents) if e.get("source") == PLAN_SOURCE and not _plan_name(e.get("name"))]
        if wrong_val:
            shape.append(f"清單項 source 值不是 \"{PLAN_SOURCE}\"（第 {_fmt_ids(wrong_val)} 項；拼錯不會被當成沒標記）")
        if no_mark:
            shape.append(f"清單部分項有 source 標記、部分沒有（第 {_fmt_ids(no_mark)} 項沒有）：預定清單必須整份由 init_run_meta 寫出，不可手改混寫")
        if bad_name:
            shape.append(f"帶標記的預定項 name 不是非空字串（第 {_fmt_ids(bad_name)} 項）：空名稱會讓名稱比對恆通過")
        for m in shape:
            add("plan_shape", "data_fix", "預定清單形狀錯：" + m)
        checked = [k for k, e in plan_entries.items() if _plan_name(e.get("name")) and k in list_set]
        if not idx_msgs and list_set:
            unbound = [g for g in rows if not is_int(g.get("list_idx")) or g.get("list_idx") not in list_set]
            if unbound:
                names = sorted({_plan_name(g.get("name")) or "（無名稱）" for g in unbound})
                ids = _fmt_rows(g.get("idx") for g in unbound)
                add("plan_unbound_rows", "data_fix",
                    f"{len(unbound)} 列沒有歸到任何預定項目（缺 list_idx 或 list_idx 不在預定清單內；列名「{'」「'.join(names)}」，{ids}）："
                    "預定清單內的每一列都必須帶預定項目的 list_idx，替補款不得混進預定項目，也沒有確認放行的路")
            for k in sorted(checked):
                want = _plan_name(plan_entries[k].get("name"))
                bad_rows = [g for g in rows if g.get("list_idx") == k and _plan_name(g.get("name")) != want]
                if bad_rows:
                    out["name_mismatches"].append({"list_idx": k, "planned": want,
                                                   "actual": sorted({_plan_name(g.get("name")) or "（無名稱）" for g in bad_rows}),
                                                   "idxs": [g.get("idx") for g in bad_rows]})
            for m in out["name_mismatches"]:
                ids = _fmt_rows(m["idxs"])
                add("name_mismatch", "data_fix",
                    f"預定項目名稱與實跑不符（預定項目未測到）：list_idx {m['list_idx']} 預定「{m['planned']}」，實際列名「{'」「'.join(m['actual'])}」（{ids}）；"
                    "替補款或名稱寫法不同都照實不算全綠，沒有確認放行的路；被重測取代的錯名列仍計入（保守、可見）")
        out["plan_total"] = len(plan_entries) if plan_entries else None
        bad_keys = {m["list_idx"] for m in out["name_mismatches"]}
        out["plan_tested"] = len((set(plan_entries) & ran_all) - bad_keys)
        if shape or idx_msgs:
            notes.append("預定名稱比對：預定清單形狀有誤，名稱比對未能完整進行")
        else:
            bad_n = len(out["name_mismatches"])
            notes.append(f"預定名稱比對：{len(checked)} 項已比對" + (f"，其中 {bad_n} 項不符" if bad_n else ""))

    if strict:
        plan_check()
        if unenumerable or not glist:      # 預定清單被換成不可列舉檔／刪除／清空：已報 plan_shape，不再往下走一般路徑
            out["text"] = "未知（預定清單不可用）"
            out["ran"] = len(ran_all)
            out["blocks"] = bool(reasons)
            return out
    elif glist and not unenumerable:
        notes.append("預定名稱比對：未套用（清單非 init 寫入）")

    # ---- 不可列舉清單（標記檔）：不擋、不需確認；但完全沒有測試紀錄＝非全綠 ----
    if unenumerable and not strict:
        out["text"] = "不可列舉（以對帳為準）"
        out["ran"] = len(ran_all)
        notes.extend(reasons)      # 不可列舉：run-meta 形狀錯只提示（不出現「不算全綠」紅框）
        del reasons[:], reason_codes[:]
        notes.append("清單不可列舉，覆蓋以 post 對帳為準")
        if not rows:
            add("unenumerable_no_rows", "data_fix", "不可列舉清單且無任何測試紀錄")
            out["blocks"] = True
        return out


    if glist is not None and len(glist) == 0:      # 空清單檔：已在上面 unusable() 處理
        out["text"] = "未知（空清單）" + planned_only()
        out["ran"] = len(ran_all)
        out["blocks"] = bool(reasons)
        return out
    if not glist:
        if pc_no_list:
            notes.append(f"測試人員確認本次無清單檔，覆蓋率未知{note_sfx}")
        else:
            add("no_list", "confirmable", "覆蓋率未知（無清單）")
        out["text"] = "未知（無清單）" + planned_only()
        out["ran"] = len(ran_all)
        out["blocks"] = bool(reasons)
        if unplaced:
            notes.append(f"{unplaced} 列缺 list_idx，無法歸位")
        return out
    if not list_set:
        unusable("list_idx_bad", f"清單 {len(glist)} 項但沒有任何可用的 idx，無法比對覆蓋" + hint_fields + valid_sfx)
        out["text"] = IDX_BAD_TEXT + planned_only()
        out["blocks"] = bool(reasons)
        return out
    if idx_msgs:
        for m in idx_msgs:
            unusable("list_idx_bad", m)
        out["text"], out["ran"] = IDX_BAD_TEXT + planned_only(), len(ran_all)      # 不顯示看起來已跑滿的 N/N；清單不可用就不比對成員
        out["blocks"] = bool(reasons)
        return out
    N = len(list_set)
    expected = set(list_set)
    if planned is not None:
        extra = planned - list_set
        if extra:
            add("planned_not_subset", "data_fix", f"planned_list_idx 含清單外的 list_idx {_fmt_ids(extra)}（須為清單 idx 子集）")
            shape_bad = True
        else:
            expected = planned
    K = len(expected)
    outside = ran_all - list_set
    out["outside"] = sorted(outside)
    if outside:
        notes.append(f"{len(outside)} 款的 list_idx 不在清單內（{_fmt_ids(outside)}），不算覆蓋")
    if unplaced:
        notes.append(f"{unplaced} 列缺 list_idx，無法歸位、不算覆蓋")
    missing = expected - ran_all
    ran = len(expected & ran_all)            # 預期範圍內跑過的款數（M；K＝len(expected)）
    ran_in_list = len(ran_all & list_set)    # 清單內跑過的款數（X；N＝清單款數）
    text = (f"指定範圍 {ran}/{K}；清單內跑過 {ran_in_list}/{N}" if planned is not None else f"{ran_in_list}/{N}")
    out.update(ran=ran_in_list, listed=N, missing=sorted(missing), text=text, planned=sorted(planned) if planned else None)
    if planned is not None and ran_in_list > ran:
        notes.append(f"另跑了指定範圍外的 {ran_in_list - ran} 款（清單內，不計入指定範圍）")
    if shape_bad:
        out["blocks"] = True
        return out
    if not missing:
        if planned is not None and K < N:
            notes.append(f"依指定範圍只跑 {ran}/{N} 款{src_sfx}")
    else:
        scope = (f"指定範圍 {K} 款（清單 {N} 款）" if planned is not None and K != N else f"清單 {N} 款")
        handle_missing(scope, ran, K, missing)
    out["blocks"] = bool(reasons)
    return out


def final_all_green(summ, vres_blocks, cov):
    """三支產生器共用的全綠判定：狀態全綠 ∧ 驗證器不擋 ∧ 覆蓋不擋 ∧ 沒有 idx 非整數的列（N4）。

    注意 `not cov["bad_idx_rows"]` 目前是冗餘：coverage_check 已把 bad_idx_rows>0 轉成一條 data_fix 擋綠原因，
    cov["blocks"] 因此已為真。刻意保留這一項當第二道防線——日後若有人改動 coverage_check 而漏掉該原因，
    idx 非整數的列仍不會被放行（不要因為「冗餘」而刪掉）。
    驗證器的 warning（arith_settle／immediate_debit）不進 vres_blocks：呼叫端傳的是
    vg.blocks_green(vres)，看 rc（1／2）與投注額有沒有下完，warning 不影響 rc。"""
    return bool(summ["all_green"] and not vres_blocks and not cov["blocks"] and not cov["bad_idx_rows"])


_COVERAGE_CODES = frozenset({"missing", "no_list", "zero_ran", "unplaced_rows", "name_mismatch", "plan_unbound_rows"})


def gate_title(cov):
    """紅框／警示行標題：原因全是覆蓋類才寫「覆蓋不足」；含資料檢查類（清單 idx、欄位形狀、idx 非整數…）改中性寫法。"""
    codes = {x["code"] for x in cov.get("reason_codes", [])}
    return "覆蓋不足，不算全綠" if codes <= _COVERAGE_CODES else "覆蓋／資料檢查未通過，不算全綠"


def gate_html(cov):
    """覆蓋／idx 的報告區塊：擋綠原因紅框、提示灰框。"""
    parts = []
    red = ('<div style="background:#FBE8E5;border:1px solid #EBB3AC;border-left:4px solid #BC392C;'
           'color:#7a1f16;padding:10px 14px;margin:10px 0;border-radius:4px;font-size:13.5px">')
    grey = ('<div style="background:#F0F1F3;border:1px solid #D3D6DB;border-left:4px solid #8A919B;'
            'color:#4a5058;padding:8px 14px;margin:10px 0;border-radius:4px;font-size:13px">')
    for r in cov["reasons"]:
        parts.append(f"{red}<b>{gate_title(cov)}</b>：{esc(r)}</div>")
    for n in cov["notes"]:
        parts.append(f"{grey}{esc(n)}</div>")
    return "".join(parts)


def gate_md(cov):
    L = [f"- **[警示] {gate_title(cov)}**：{r}" for r in cov["reasons"]]
    L.extend(f"- [提醒] {n}" for n in cov["notes"])
    return L


# ---------- 報告內嵌的判準摘要（N5，D2a）----------
# 報告讀者打不開 repo 內的 runner 定義檔，所以判準摘要直接寫進報告。權威定義仍是專案 CLAUDE.md（本摘要只限電子型態）。
PASS_CRITERIA_SUMMARY = ("電子遊戲的通過判準：下注成立證據二擇一（結算前先扣一注，或投注紀錄多一筆）；結算讀兩次一致；"
                         "after == before − bet + win（推估款金額待後台對帳）。"
                         "真人／捕魚以遊戲內或平台紀錄為閘門。")


# ---------- 推估與中獎呈現（D2a）----------
def win_is_estimated(g):
    """這列的中獎值是推估或來源不明：est_win 有值（含與 win 並存），或自標 win_is_estimate=true。
    報告的推估款數、中獎分類、驗證器 arith_settle 的略過都用這一個述詞，三個數字才對得上。"""
    return g.get("est_win") is not None or g.get("win_is_estimate") is True


def win_kind(g):
    """中獎分類 → (kind, 依據句)。kind：
      "observed"：win 是觀測值（非推估）且 > 0（只看 win，不看餘額）；
      "inferred"：win 讀不到（null）或來源不明（win 與 est_win 並存／win_is_estimate）時，依餘額推定：
                  結算後 > 下注前 − 注額（依據句附上三個數字；缺餘額時退回淨變動 delta > −注額，與舊版口徑一致）；
      None：沒有中獎（含「win 觀測為 0」——即使餘額看似增加，也可能是前一款派彩晚入帳；以及非通過類列的推定——
            下注沒成立的列沒有「中獎」可言）。"""
    w = g.get("win")
    if num(w) and not win_is_estimated(g):
        return ("observed", None) if w > 0 else (None, None)
    if classify_status(g.get("status")) not in (CLEAN_PASS, CONDITIONAL_PASS):
        return None, None       # 沒有成立下注的列（BET_NOT_PLACED、LOAD_FAIL…）不推定中獎：餘額沒動時「結算後 > 下注前 − 注」恆成立，會把沒下注誤報成中獎
    a, b, bet = g.get("after_bal"), g.get("before_bal"), g.get("bet")
    if num(a) and num(b) and num(bet):
        if a > b - bet + 1e-6:
            return "inferred", f"結算後 {money(a)} > 下注前 {money(b)} − 注 {money(bet)}"
        return None, None
    d = g.get("delta")
    if num(d) and num(bet) and d > -bet + 1e-6:
        return "inferred", f"淨變動 {signed(d)} > −注 {money(bet)}（餘額缺值，改用 delta）"
    return None, None


# ---------- writer 敘述欄位的 HTML 白名單（D2a）----------
# writer 十個欄位在產生器裡是「原樣插入 HTML」（刻意允許 <b>、<code>）。輸入邊界統一處理：
# 先整段 html.escape，再只還原無屬性的 <b></b>、<code></code>、<i></i>、<br>。其餘標籤與屬性（<script>、
# <img onerror=…>、<b onclick=…>、<a href=…>）一律變成可見文字。套在「載入 qa-report-input.json」之後、
# 不套在插入點：產生器自己組的 HTML（<b>、<small>…）不會被跳脫。其他欄位（title、sub、defects 的 id／title…）
# 在插入點已各自 esc，不在此處理（否則雙重跳脫）。
_SAFE_TAG_RE = re.compile(r"&lt;(/?)(b|code|i)&gt;|&lt;(br)&gt;", re.I)


def sanitize_html_fragment(s, field=None):
    """字串 → 只保留無屬性 b／code／i／br 標籤的安全片段。None 原樣回傳；
    其他非字串（數字、list、dict…）先 str() 再跳脫（不讓 repr 帶活標籤進 HTML），並在 stderr 警告欄位名。
    quote=False：只跳脫 & < >，引號不改（文字節點內不需要）；既有 entity（如 &nbsp;）會被跳脫成字面顯示。"""
    if s is None:
        return None
    if not isinstance(s, str):
        import sys
        print(f"警告：writer 欄位 {field or '?'} 預期為字串，收到 {type(s).__name__}，已轉成文字並跳脫。", file=sys.stderr)
        s = str(s)
    return _SAFE_TAG_RE.sub(lambda m: f"<{m.group(1) or ''}{m.group(2) or m.group(3)}>", html.escape(s, quote=False))


_DEFECT_HTML_KEYS = ("observed", "repro", "evidence", "control", "excluded", "note")


def sanitize_narrative(nar):
    """回傳 nar 的深拷貝，其中 writer 十個 HTML 欄位已過白名單；其餘欄位與非預期型別原樣保留。
    欄位：alerts、defects_note、defects[].observed/repro/evidence/control/excluded/note、verdict.paragraphs、
    method.pass_def、method.flow[].d、summary.manual_confirms[].text、summary.win_note、evidence_note、recommendations[].body。
    這十欄的值凡非字串（含 list 內元素、dict 值）一律 str() 後跳脫；應為 list 的欄位若給了單一值，包成單元素 list；None、假值、空白字串（含 list 內元素）一律視為缺席，濾完為空則移除該欄位讓下游走預設。"""
    import copy
    out = copy.deepcopy(nar)
    if not isinstance(out, dict):
        return out

    def fix_key(d, k, label=None):
        if isinstance(d, dict) and k in d:
            d[k] = sanitize_html_fragment(d[k], label or k)

    def fix_list(d, k, label=None):
        """單一正規化規則：非 list 先包成單元素 list（None＝缺席）→ 逐元素 sanitize（非字串 str() 並警告）→
        濾掉 None／假值（""、False、0、空容器）與 strip 後為空的元素 → 濾完為空則移除欄位，讓下游預設生效。"""
        if not (isinstance(d, dict) and k in d):
            return
        v = d[k]
        if v is None:
            d.pop(k, None)
            return
        items = v if isinstance(v, list) else [v]
        kept = []
        for x in items:
            if x is None:
                continue
            t = sanitize_html_fragment(x, label or k)
            if (not isinstance(x, str) and not x) or not t.strip():
                continue
            kept.append(t)
        if kept:
            d[k] = kept
        else:
            d.pop(k, None)

    def fix_items(d, k, sub_keys):
        if isinstance(d, dict) and isinstance(d.get(k), list):
            for it in d[k]:
                for sk in sub_keys:
                    fix_key(it, sk, f"{k}[].{sk}")

    fix_list(out, "alerts")
    fix_key(out, "defects_note")
    fix_items(out, "defects", _DEFECT_HTML_KEYS)
    fix_list(out.get("verdict"), "paragraphs", "verdict.paragraphs")
    fix_key(out.get("method"), "pass_def", "method.pass_def")
    fix_items((out.get("method") if isinstance(out.get("method"), dict) else {}), "flow", ("d",))
    fix_items(out.get("summary"), "manual_confirms", ("text",))
    fix_key(out.get("summary"), "win_note", "summary.win_note")
    fix_key(out, "evidence_note")
    fix_items(out, "recommendations", ("body",))
    return out


# ---------- 敘述自相矛盾偵測（N3）----------
_NEG_PREFIX = ("並非", "不是", "不算", "未達", "未能", "尚未", "無法", "不可", "不得", "不能", "沒有", "是否", "非", "未", "不", "否", "無", "沒")
_ASK_ANSWER = re.compile(r"^\s*[？?:：]?\s*是(?!否)")   # 「是否全綠？是」＝肯定，不是否定
_NEG_SUFFIX = re.compile(r"^[\s\"'」』”）)]*[:：=＝]\s*(否|no|false|✗|×)", re.I)
_QUOTES = " \t\r\n「」『』“”\"'（）()*_`"
_FALSE_PASS = re.compile(r"(?:無|沒有|零)\s*假\s*PASS", re.I)
_TAG = re.compile(r"</?[A-Za-z][^>]*>")


def _walk_strings(o):
    if isinstance(o, str):
        yield o
    elif isinstance(o, dict):
        for v in o.values():
            yield from _walk_strings(v)
    elif isinstance(o, (list, tuple)):
        for v in o:
            yield from _walk_strings(v)


_PASS_CLAIM = re.compile(r"通過率|全數通過|全部通過|100\s*%")


def narrative_conflicts(nar, all_green):
    """掃 writer 輸入的所有字串（遞迴、去 HTML 標籤）。回傳警示文字 list（空＝無事）。
    all_green 為 False 卻有未被否定的「全綠」、或出現「無假 PASS」→ 警示（不改 all_green）。
    否定＝「全綠」前面緊接 非／未／不／並非／無法／是否… 或後面接「：否」。
    """
    out = []
    claimed = False
    said_green = False       # 同一份敘述多個「全綠」字串只出一條警示
    for s in _walk_strings(nar):
        t = unicodedata.normalize("NFKC", _TAG.sub("", html.unescape(s)))      # 偵測前 NFKC（全形數字／百分號等）
        if not all_green and not said_green:
            for m in re.finditer("全綠", t):
                pre = t[:m.start()].rstrip(_QUOTES)
                after = t[m.end():]
                asked_and_answered = pre.endswith("是否") and _ASK_ANSWER.match(after)
                if not asked_and_answered and (pre.endswith(_NEG_PREFIX) or _NEG_SUFFIX.match(after)):
                    continue
                out.append("報告判定為非全綠，但敘述寫了「全綠」（警示不回貼原句，請改寫該段敘述）")
                said_green = True
                break
        if not all_green and not claimed and _PASS_CLAIM.search(t):
            # 不綠（含致命）：敘述不得宣稱通過率／全數通過／100%。警示文字不回貼原句，避免把敘述者的通過數字再印一次
            claimed = True
            out.append("報告判定為非全綠，但敘述宣稱了通過率／全數通過（致命時整份敘述不採用；不綠時敘述 paragraphs／alerts 只放「敘述者補充」區塊，頂端不採用；請改寫該段。本偵測只是輔助、非完整，頂端內容不靠它把關）")
        m = _FALSE_PASS.search(t)
        if m:
            out.append(f"敘述出現「無假 PASS」（本工具不做此保證）")
    return out


def narrative_conflicts_html(items):
    return "".join(
        '<div style="background:#FBE8E5;border:1px solid #EBB3AC;border-left:4px solid #BC392C;color:#7a1f16;'
        f'padding:10px 14px;margin:10px 0;border-radius:4px;font-size:13.5px"><b>敘述與判定矛盾</b>：{esc(i)}</div>'
        for i in items)
