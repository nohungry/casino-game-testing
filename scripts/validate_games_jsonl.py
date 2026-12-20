# -*- coding: utf-8 -*-
"""validate_games_jsonl.py — games.jsonl 格式驗證器（規格唯一真源：docs/games-jsonl-schema.md）。

用法：
    uv run scripts/validate_games_jsonl.py <report_dir> [--profile auto|new|legacy] [--json]
（無 uv 時 python3 亦可；純標準庫，import report_common。）

profile：
  new     run-meta.json 有 schema_version（整數 >=2）→ 錯誤計入 rc、報告頂端亮紅且不算全綠。
  legacy  run-meta 不存在或缺 schema_version（或 schema_version=1）→ 同樣的檢查只當「提醒」，rc 恆為 0，
          輸出明示「以舊版規則檢查」。--profile 可強制。
  run-meta.json 存在但壞掉／schema_version 是怪值＝致命（rc 2），不會靜默降成 legacy。
rc：0 無錯（或 legacy）、1 new 有錯、2 致命（讀不到 games.jsonl／run-meta 壞掉／目錄不存在）。

提醒類檢查（arith_settle／immediate_debit／schema_version_hint）只產生 warning：不改 rc、不擋全綠，報告以黃色提醒框列出 idx。
防假通過：每條檢查都輸出 evaluated／skipped／violations 三個數；evaluated==0 標「未評估」而不是通過；
壞行／疑似截斷／無任何有效列都是明確錯誤；範例清單被截斷時標 examples_truncated 並給總數。
"""
import argparse
import datetime
import json
import math
import os
import sys

sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", ".claude", "skills", "qa-report"))
from report_common import (CLEAN_PASS, CONDITIONAL_PASS, FAIL, RETEST_STATUSES, UNKNOWN,  # noqa: E402
                           classify_status, esc, game_groups_ex, is_int, is_retest_status, retest_links, win_is_estimated)

KNOWN_SCHEMA_VERSION = 2
MAX_EXAMPLES = 10           # 每條檢查最多保留幾筆範例（總數另計，截斷會標示）
LEGACY_NOTE = "以舊版規則檢查"

# 量測欄（只有這些欄做 0／空字串／型別檢查；選擇理由見 docs/games-jsonl-schema.md「null 規則」）
NUM_FIELDS = ("bet", "delta", "win", "est_win", "before_bal", "immediate_bal", "after_bal")
# 三態欄（true／false／null）：只放觀測值，字串或數字＝錯誤（會被當成「有值」靜默通過）
TRISTATE_FIELDS = ("bet_debited", "bet_record_seen", "win_equals_bet")
# 這些欄的 0 幾乎不可能是真實量測：下注額 0、餘額 0（餘額 0 根本不能下注）
ZERO_SUSPECT_ALWAYS = ("bet", "before_bal", "after_bal")
# 這些欄的 0 是合法值（輸局 win=0、win==bet 保本 delta=0），只有「根本沒進到量測步驟」的 status 才可疑
ZERO_SUSPECT_UNMEASURED = ("delta", "win")
UNMEASURED_STATUSES = frozenset({"LOAD_FAIL", "BAL_UNREADABLE", "DRY_RUN", "LAUNCH_OK"})

ALIAS_GROUPS = {"betid": ("betid", "ingame_betid", "ingame_bet_id"),
                "round_id": ("round_id", "ingame_round_id")}

CHECK_IDS = ("parse", "status_vocab", "required_fields", "row_shape", "shape_mix", "idx_order",
             "idx_vs_spin_time", "retest_nested", "retest_of", "alias_conflict", "null_vs_zero",
             "pass_needs_measure", "bet_evidence", "win_consistency",
             "arith_settle", "immediate_debit", "schema_version_hint")
# legacy 時不評估的檢查（舊資料沒有這些欄；強行要求只會製造一片噪音）
LEGACY_SKIP = frozenset({"required_fields", "row_shape", "shape_mix"})
# new 時不適用的檢查（schema_version_hint 只在 legacy 判斷「是不是漏標版本」；new 已有版本號，不適用≠未評估）
NEW_SKIP = frozenset({"schema_version_hint"})
# 只產生 warning 的提醒類檢查：永不改 rc、永不擋全綠；報告以黃色提醒框列出 idx
YELLOW_CHECKS = ("arith_settle", "immediate_debit", "schema_version_hint")
ARITH_TOL = 0.01            # arith_settle／immediate_debit 的容差（文件定案：0.01）
YELLOW_MAX_IDX = 30         # 黃色提醒框最多列幾個 idx（其餘標「顯示 N/M」）

CHECK_TITLES = {
    "parse": "檔案可解析（無壞行／截斷／空檔）",
    "status_vocab": "status 在 report_common 分級表內",
    "required_fields": "必填欄（idx／name／status）",
    "row_shape": "列形標記（rounds 整數 或 round 輪序，二選一）",
    "shape_mix": "同款不得混用兩種列形／同款同輪不得重複",
    "idx_order": "idx 為整數、唯一、遞增",
    "idx_vs_spin_time": "idx 順序與 spin_time 順序一致",
    "retest_nested": "不得使用巢狀 retest 物件",
    "retest_of": "重測列 retest_of 指向存在且同款的較早列",
    "alias_conflict": "別名與正名同列不得不同值",
    "null_vs_zero": "量測欄型別／空字串／疑似應為 null 的 0；三態欄 bet_debited／bet_record_seen／win_equals_bet 須為布林或 null；est_win 為數字或 null",
    "pass_needs_measure": "通過類列應有數值 delta（個別缺＝警告；全缺＝錯誤）",
    "bet_evidence": "通過類列的 bet_debited／bet_record_seen 兩欄必填（可為 null）且至少一個為 true（下注成立證據二擇一；new 缺欄或無 true＝錯誤；legacy 缺欄不報）",
    "win_consistency": "win_equals_bet 須與觀測的 win／bet 一致（容差 0.01）；win 為 null 時 win_equals_bet 須為 null；win 與 est_win 不得同時有值",
    "arith_settle": "通過類列 after_bal == before_bal − bet + win（容差 0.01）；推估款、delta 為 null 型態、PASS_WITH_ANOMALY 略過；對不上只提醒（warning）",
    "immediate_debit": "bet_debited 為 true 時 immediate_bal ≈ before_bal − bet（容差 0.01）；對不上只提醒（warning）",
    "schema_version_hint": "legacy profile 下任一列含 bet_debited／bet_record_seen 欄＝疑似新資料漏標 schema_version（只提醒；new 不適用）",
}


def _isnum(v):
    """有限數值：bool、字串、NaN、±Infinity 都不算（json.loads 會讀進 NaN／Infinity）。"""
    return isinstance(v, (int, float)) and not isinstance(v, bool) and math.isfinite(v)


class Fatal(Exception):
    pass


# ---------- 讀檔 ----------
def read_rows(path):
    """逐行讀（保留行號）。回傳 (rows, bad, truncated_tail, total_nonblank)。

    rows: [(行號, dict)]；bad: [(行號, 原因)]；truncated_tail：最後一個非空行不是合法 JSON（疑似截斷）。
    """
    try:
        with open(path, encoding="utf-8") as f:
            text = f.read()
    except (OSError, UnicodeDecodeError) as e:
        raise Fatal(f"讀不到 {path}：{e}")
    rows, bad, last_ok, last_no = [], [], True, 0
    nonblank = 0
    for no, line in enumerate(text.splitlines(), 1):
        if not line.strip():
            continue
        nonblank += 1
        last_no = no
        try:
            obj = json.loads(line)
            if not isinstance(obj, dict):
                raise ValueError("不是 JSON object")
            rows.append((no, obj))
            last_ok = True
        except Exception as e:
            bad.append((no, str(e)[:60]))
            last_ok = False
    return rows, bad, (not last_ok and nonblank > 0), nonblank


def parse_ts(v):
    """spin_time → (datetime 去時區, kind)；kind＝"aware"（已換算 UTC）或 "naive"。失敗回 None。

    支援 'YYYY-MM-DD HH:MM:SS'、ISO（T 分隔、小數秒、Z 或 ±hh:mm）。3.10 的 fromisoformat 不吃 Z，這裡先換掉。
    """
    if not isinstance(v, str):
        return None
    s = v.strip()
    if len(s) < 19:
        return None
    if s.endswith(("Z", "z")):
        s = s[:-1] + "+00:00"
    if len(s) > 10 and s[10] == " ":
        s = s[:10] + "T" + s[11:]
    try:
        d = datetime.datetime.fromisoformat(s)
    except ValueError:
        return None
    if d.tzinfo is not None:
        return d.astimezone(datetime.timezone.utc).replace(tzinfo=None), "aware"
    return d, "naive"


class Check:
    def __init__(self, cid):
        self.id = cid
        self.evaluated = 0
        self.skipped = 0
        self.violations = []   # {"line","idx","severity":"error|warn","msg"}
        self.note = None

    def viol(self, line, idx, msg, severity="error"):
        self.violations.append({"line": line, "idx": idx, "severity": severity, "msg": msg})

    def to_json(self):
        n_err = sum(1 for v in self.violations if v["severity"] == "error")
        n_warn = len(self.violations) - n_err
        if self.evaluated == 0 and not self.violations:
            status = "not_evaluated"
        elif n_err:
            status = "violation"
        elif n_warn:
            status = "warning"
        else:
            status = "ok"
        j = {"title": CHECK_TITLES[self.id], "status": status, "evaluated": self.evaluated,
             "skipped": self.skipped, "errors": n_err, "warnings": n_warn,
             "examples": self.violations[:MAX_EXAMPLES],
             "examples_truncated": len(self.violations) > MAX_EXAMPLES, "note": self.note}
        if self.id in YELLOW_CHECKS:    # 黃色提醒框要列「全部」違規列的 idx（examples 只留前 MAX_EXAMPLES 筆）
            j["violation_idxs"] = [v["idx"] for v in self.violations if v["idx"] is not None]
        return j


def _empty(v):
    return v is None or v == "" or v == [] or v == {}


def _norm_val(v):
    return json.dumps(v, sort_keys=True, ensure_ascii=False) if isinstance(v, (list, dict)) else str(v).strip()


# ---------- 各項檢查（輸入：items＝[(行號, dict)]，原始列、未正規化）----------
def run_checks(items, bad, truncated_tail, nonblank, profile="new"):
    C = {c: Check(c) for c in CHECK_IDS}
    rows = [g for _, g in items]
    lines = [n for n, _ in items]

    def idx_of(i):
        v = rows[i].get("idx")
        return v if is_int(v) else None

    # parse
    c = C["parse"]
    c.evaluated = nonblank
    for no, why in bad:
        c.viol(no, None, f"非合法 JSON 列：{why}")
    if truncated_tail:   # 不另計一筆（該行已在上面算過壞行），只把訊息改成指出疑似截斷
        for v_ in c.violations:
            if v_["line"] == bad[-1][0]:
                v_["msg"] += "；且這是最後一個非空行，疑似檔案被截斷／寫到一半"
    if not rows:
        c.viol(None, None, "games.jsonl 沒有任何有效列（空檔或全部壞行）：沒有資料可驗，不得當作通過")

    # status_vocab / required_fields / row_shape
    for i, g in enumerate(rows):
        C["status_vocab"].evaluated += 1
        st = g.get("status")
        if classify_status(st) == UNKNOWN:
            C["status_vocab"].viol(lines[i], idx_of(i), f"status {st!r} 不在分級表（缺欄／拼錯／整句文字都算）")
        c = C["required_fields"]
        c.evaluated += 1
        if not is_int(g.get("idx")):
            c.viol(lines[i], idx_of(i), f"idx 必須是整數（實際 {g.get('idx')!r}）")
        if not (isinstance(g.get("name"), str) and g["name"].strip()):
            c.viol(lines[i], idx_of(i), "name 必填且須為非空字串")
        if "list_idx" in g and g["list_idx"] is not None and not is_int(g["list_idx"]):
            c.viol(lines[i], idx_of(i), f"list_idx 必須是整數或省略（實際 {g['list_idx']!r}）")
        elif g.get("list_idx") is None:
            c.viol(lines[i], idx_of(i), "缺 list_idx（無法對應清單；code 查表會退回 idx）", "warn")
        c = C["row_shape"]
        c.evaluated += 1
        passing = classify_status(st) in (CLEAN_PASS, CONDITIONAL_PASS)
        has_rs, has_r = "rounds" in g, g.get("round") is not None
        rs_null = has_rs and g["rounds"] is None
        if has_rs and not rs_null and has_r:
            c.viol(lines[i], idx_of(i), "同一列不得同時有 rounds 與 round")
        elif not has_rs and not has_r:
            c.viol(lines[i], idx_of(i), "缺列形標記：一款一行要 rounds（整數），一輪一行要 round（輪序整數）")
        elif has_r and not (is_int(g["round"]) and g["round"] >= 1):
            c.viol(lines[i], idx_of(i), f"round（輪序）必須是 >=1 的整數（實際 {g['round']!r}）；局號請用 round_id")
        elif has_r and g["round"] > 1000:
            c.viol(lines[i], idx_of(i), f"round={g['round']} 過大，疑似把局號寫進 round（局號用 round_id）", "warn")
        elif has_rs and rs_null:
            if passing:
                c.viol(lines[i], idx_of(i), "通過類列的 rounds 不得為 null（須為 >=1 的整數）")
            elif not has_r:
                pass            # 非通過列沒量到實際輪數：rounds=null 合法
        elif has_rs and not (is_int(g["rounds"]) and g["rounds"] >= 0):
            c.viol(lines[i], idx_of(i), f"rounds 必須是非負整數（舊版 list 不再接受；實際 {g['rounds']!r}）")
        elif has_rs and passing and g["rounds"] < 1:
            c.viol(lines[i], idx_of(i), f"通過類列的 rounds 必須 >=1（實際 {g['rounds']}）；0 輪不可能是通過")

    # shape_mix：同款（report_common.game_groups）混用 rounds 列與 round 列；同款同輪重複且後者沒有 retest_of
    c = C["shape_mix"]
    groups, ambiguous = game_groups_ex(rows)
    for pos in ambiguous:
        c.viol(lines[pos], idx_of(pos), "沒有 code、卻同時對得上多個不同 code 的款（list_idx／名稱相同）：已自成一款、未併入任何款", "warn")
    for ps in groups:
        if len(ps) < 2:
            continue
        label = f"{rows[ps[0]].get('name') or rows[ps[0]].get('code') or rows[ps[0]].get('list_idx')!s}"
        c.evaluated += 1
        kinds = {("rounds" if rows[p].get("rounds") is not None else "round" if rows[p].get("round") is not None else None)
                 for p in ps} - {None}
        if kinds == {"rounds", "round"}:
            c.viol(lines[ps[0]], idx_of(ps[0]), f"同款 {label!r} 同時有 rounds 列與 round 列（列形混用）")
        seen = {}
        for p in ps:
            r = rows[p].get("round")
            if is_int(r):
                if r in seen and rows[p].get("retest_of") is None:
                    c.viol(lines[p], idx_of(p), f"同款 {label!r} 的 round={r} 重複出現（重測須用 retest_of 明確標記）")
                seen.setdefault(r, p)

    # idx_order（依檔案順序）
    c = C["idx_order"]
    prev, seen_idx = None, {}
    for i, g in enumerate(rows):
        v = idx_of(i)
        if v is None:
            c.skipped += 1
            continue
        c.evaluated += 1
        if v in seen_idx:
            c.viol(lines[i], v, f"idx={v} 重複（首次出現在第 {seen_idx[v]} 行）")
        elif prev is not None and v < prev:
            c.viol(lines[i], v, f"idx={v} 小於前面已出現的最大值 {prev}（須遞增＝執行序）")
        seen_idx.setdefault(v, lines[i])
        prev = v if prev is None else max(prev, v)

    # idx_vs_spin_time：依 idx 排序後，可解析的 spin_time 不得倒退
    c = C["idx_vs_spin_time"]
    stamped = []
    for i, g in enumerate(rows):
        v = g.get("spin_time")
        if _empty(v):
            c.skipped += 1
            continue
        t = parse_ts(v)
        if t is None:
            c.viol(lines[i], idx_of(i), f"spin_time {v!r} 無法解析（需 'YYYY-MM-DD HH:MM:SS' 或 ISO-8601）")
            continue
        if idx_of(i) is None:
            c.skipped += 1
            continue
        stamped.append((idx_of(i), i, t))
    kinds = {t[1] for _, _, t in stamped}
    if len(kinds) > 1:
        c.viol(None, None, "spin_time 同檔混用有時區與無時區格式，無法比較順序")
        c.note = "未比較順序"
    elif len(stamped) >= 2:
        stamped.sort(key=lambda x: (x[0], x[1]))
        for (ia, pa, ta), (ib, pb, tb) in zip(stamped, stamped[1:]):
            c.evaluated += 1
            if tb[0] < ta[0]:
                c.viol(lines[pb], ib, f"idx={ib} 的 spin_time 早於 idx={ia}（idx 順序與時間順序不一致）")
    else:
        c.note = f"可比的 spin_time 不足 2 列（{len(stamped)}），順序未驗"

    # retest_nested / retest_of / retest-class 必帶 retest_of
    c = C["retest_nested"]
    for i, g in enumerate(rows):
        c.evaluated += 1
        if g.get("retest") is not None:
            c.viol(lines[i], idx_of(i), "使用了巢狀 retest 物件（不合法）：改為另補一行，status 用重測類＋retest_of")
    c = C["retest_of"]
    links, problems = retest_links(rows)
    msgs = {"retest_of_not_int": "retest_of 必須是整數（原列 idx）",
            "retest_of_missing": "retest_of 指到不存在的 idx",
            "retest_of_ambiguous": "retest_of 指到的 idx 在檔內重複，無法確定原列",
            "retest_of_not_earlier": "retest_of 必須指向 idx 較小的另一列",
            "retest_of_other_game": "retest_of 指到的是另一款",
            "retest_of_game_unknown": "retest_of 指到的列與本列沒有可比的 list_idx／code／name，無法確認同款",
            "retest_of_round_mismatch": "一輪一行：重測列的 round 必須與原列相同",
            "retest_row_is_clean_pass": "帶 retest_of 的列 status 不得是乾淨 PASS（須為重測類，或重測仍失敗的 status）",
            "retest_fork": "多列重測同一原列（分叉），無法決定哪一列算最後一次"}
    for pos, why in problems:
        c.viol(lines[pos], idx_of(pos), msgs[why])
    for i, g in enumerate(rows):
        has = g.get("retest_of") is not None
        if has or is_retest_status(g.get("status")):
            c.evaluated += 1
        if is_retest_status(g.get("status")) and not has:
            c.viol(lines[i], idx_of(i), f"status={g['status']} 是重測類，必須帶 retest_of（原列 idx）")

    # alias_conflict
    c = C["alias_conflict"]
    for i, g in enumerate(rows):
        for canon, names in ALIAS_GROUPS.items():
            present = [(n, g[n]) for n in names if not _empty(g.get(n))]
            if len(present) >= 2:
                c.evaluated += 1
                if len({_norm_val(v) for _, v in present}) > 1:
                    c.viol(lines[i], idx_of(i), f"{canon} 與別名同列但值不同：" + "、".join(n for n, _ in present))
            elif present:
                c.evaluated += 1

    # null_vs_zero
    c = C["null_vs_zero"]
    for i, g in enumerate(rows):
        for f in NUM_FIELDS:
            if f not in g:
                continue
            v, c.evaluated = g[f], c.evaluated + 1
            if v is None:
                continue
            if v == "":
                c.viol(lines[i], idx_of(i), f"{f} 是空字串：沒量到請填 null")
            elif not _isnum(v):
                c.viol(lines[i], idx_of(i), f"{f} 必須是有限數字或 null（實際 {type(v).__name__} {v!r}；NaN／Infinity 不合法）")
            elif v == 0:
                if f in ZERO_SUSPECT_ALWAYS:
                    c.viol(lines[i], idx_of(i), f"{f}=0 疑似應為 null（沒量到不要填 0）", "warn")
                elif g.get("status") in UNMEASURED_STATUSES:
                    c.viol(lines[i], idx_of(i), f"status={g['status']} 但 {f}=0：沒進到量測步驟應填 null", "warn")

    for i, g in enumerate(rows):
        for f in TRISTATE_FIELDS:
            if f not in g:
                continue
            c.evaluated += 1
            if g[f] is not None and not isinstance(g[f], bool):
                c.viol(lines[i], idx_of(i), f"{f} 必須是 true／false／null（實際 {type(g[f]).__name__} {g[f]!r}）：只放觀測值，沒觀測填 null")

    # pass_needs_measure：通過類列沒有數值 delta → 警告（部分型態如真人／捕魚以遊戲內紀錄為閘門、delta 可為 null，
    # 不可一律判錯）；但「所有通過類列都沒有數值 delta」＝整檔沒有任何餘額變化證據 → 錯誤（防全 null 假通過）。
    c = C["pass_needs_measure"]
    n_pass_rows = n_pass_with_delta = 0
    for i, g in enumerate(rows):
        if classify_status(g.get("status")) in (CLEAN_PASS, CONDITIONAL_PASS):
            c.evaluated += 1
            n_pass_rows += 1
            d = g.get("delta")
            if not _isnum(d):
                c.viol(lines[i], idx_of(i), f"status={g['status']} 但 delta 不是數字（{d!r}）：該列沒有餘額變化證據", "warn")
            else:
                n_pass_with_delta += 1
    if n_pass_rows and not n_pass_with_delta:
        c.viol(None, None, f"全部 {n_pass_rows} 個通過類列都沒有數值 delta：整檔沒有任何餘額變化證據，不得當作通過")

    # bet_evidence：通過類列必須帶 bet_debited／bet_record_seen 兩欄（值可為 null），且至少一個為 true。
    # new profile：缺欄、或兩欄都沒有 true（含兩欄皆 null＝沒觀測）＝沒有下注成立證據卻標通過 → 錯誤。
    # legacy profile（舊資料沒有這些欄）：缺欄不評估、記 skipped；兩欄都在且無 true 仍只當提醒。
    c = C["bet_evidence"]
    for i, g in enumerate(rows):
        if classify_status(g.get("status")) not in (CLEAN_PASS, CONDITIONAL_PASS):
            continue
        missing = [f for f in ("bet_debited", "bet_record_seen") if f not in g]
        if missing:
            if profile == "new":
                c.evaluated += 1
                c.viol(lines[i], idx_of(i), f"status={g['status']} 但缺欄位 {'、'.join(missing)}：通過類列兩個下注成立證據欄"
                       "都必填（沒觀測填 null），且至少一個為 true")
            else:
                c.skipped += 1
            continue
        c.evaluated += 1
        if g["bet_debited"] is not True and g["bet_record_seen"] is not True:
            c.viol(lines[i], idx_of(i), f"status={g['status']} 但 bet_debited／bet_record_seen 都不是 true"
                   f"（{g['bet_debited']!r}／{g['bet_record_seen']!r}）：沒有下注成立證據，不得通過"
                   "（應標 BET_UNCONFIRMED／BET_NOT_PLACED）")

    # win_consistency：win_equals_bet／est_win 與 win 的互相一致性（只看值真的有填、型別合法的列）
    c = C["win_consistency"]
    for i, g in enumerate(rows):
        weq = g.get("win_equals_bet")
        if "win_equals_bet" in g and isinstance(weq, bool):
            w, b = g.get("win"), g.get("bet")
            if w is None:
                c.evaluated += 1
                c.viol(lines[i], idx_of(i), f"win 沒觀測（null）但 win_equals_bet={weq}：win 讀不到時 win_equals_bet 須為 null")
            elif _isnum(w) and _isnum(b):
                c.evaluated += 1
                if weq != (abs(w - b) <= 0.01):
                    c.viol(lines[i], idx_of(i), f"win_equals_bet={weq} 與觀測值矛盾（win={w}、bet={b}）")
            else:
                c.skipped += 1
        if g.get("est_win") is not None:
            c.evaluated += 1
            if g.get("win") is not None:
                c.viol(lines[i], idx_of(i), "win 與 est_win 同時有值：est_win 只在 win 讀不到時填，不得與觀測值並存（也不得回填 win）")

    # arith_settle：通過類列的核心算式 after == before − bet + win（容差 0.01）。對不上只提醒，不改狀態、不擋全綠。
    # 略過（記 skipped，不算通過）：推估款（win 為 null、est_win 有值、或自標 win_is_estimate＝win 本身就是由這條算式反推，
    # 恆成立＝零鑑別力）、delta 為 null 的型態（真人／捕魚以紀錄為閘門）、PASS_WITH_ANOMALY（已知對不上）、缺任一數值。
    c = C["arith_settle"]
    for i, g in enumerate(rows):
        if classify_status(g.get("status")) not in (CLEAN_PASS, CONDITIONAL_PASS):
            continue
        b, a, bet, w = g.get("before_bal"), g.get("after_bal"), g.get("bet"), g.get("win")
        if (str(g.get("status")).strip() == "PASS_WITH_ANOMALY" or not _isnum(g.get("delta"))
                or isinstance(g.get("rounds"), list)         # 舊多輪寫法：一列是多輪合併，單輪算式不適用
                or win_is_estimated(g)
                or not (_isnum(b) and _isnum(a) and _isnum(bet) and _isnum(w))):
            c.skipped += 1
            continue
        c.evaluated += 1
        diff = a - (b - bet + w)
        if round(abs(diff), 6) > ARITH_TOL:
            c.viol(lines[i], idx_of(i), f"結算後 {a:g} ≠ 下注前 {b:g} − 注 {bet:g} + 中獎 {w:g}（差 {diff:+.2f}，容差 {ARITH_TOL}）："
                   "對照畫面截圖確認 win 或餘額是否讀錯／派彩晚入帳（只提醒，不改狀態）", "warn")

    # immediate_debit：觀測到先扣款（bet_debited 為 true）時，immediate_bal 應約等於 before_bal − bet（容差 0.01）
    c = C["immediate_debit"]
    for i, g in enumerate(rows):
        if g.get("bet_debited") is not True:
            continue
        rs = g.get("rounds")
        if isinstance(rs, list) or (_isnum(rs) and rs > 1):     # 多輪合併列：immediate_bal 只對應其中一輪
            c.skipped += 1
            continue
        im, b, bet = g.get("immediate_bal"), g.get("before_bal"), g.get("bet")
        if not (_isnum(im) and _isnum(b) and _isnum(bet)):
            c.skipped += 1
            continue
        c.evaluated += 1
        diff = im - (b - bet)
        if round(abs(diff), 6) > ARITH_TOL:
            c.viol(lines[i], idx_of(i), f"bet_debited=true 但 immediate_bal {im:g} ≠ 下注前 {b:g} − 注 {bet:g}（差 {diff:+.2f}，容差 {ARITH_TOL}）："
                   "可能是晚入帳／預扣／分次扣款，請對照畫面（只提醒，不改狀態）", "warn")

    # schema_version_hint：legacy 下若有列已帶新規格才有的證據欄＝新 run 忘了寫 schema_version，會被當舊格式而繞過證據檢查
    c = C["schema_version_hint"]
    if profile == "legacy":
        hit = [i for i, g in enumerate(rows) if "bet_debited" in g or "bet_record_seen" in g]
        c.evaluated += len(rows)               # 全掃：每一列都檢查過
        if hit:
            i = hit[0]       # 一份資料只報一筆提醒（列出第一個含該欄的列），總數寫進訊息
            c.viol(lines[i], idx_of(i), f"疑似新資料漏標 schema_version：run-meta.json 缺 schema_version（或為 1）卻已有 "
                   f"bet_debited／bet_record_seen 欄（共 {len(hit)} 列）；新產出必標版本，否則下注證據檢查被當舊格式靜默繞過", "warn")
    return C


# ---------- 判定 profile ----------
def decide_profile(report_dir, forced):
    """回傳 (profile, source_text, warnings)。run-meta 存在但壞／schema_version 怪值 → Fatal。"""
    warns = []
    if forced in ("new", "legacy"):
        return forced, f"以 --profile {forced} 強制", warns
    mp = os.path.join(report_dir, "run-meta.json")
    if not os.path.exists(mp):
        return "legacy", "run-meta.json 不存在", warns
    try:
        with open(mp, encoding="utf-8") as f:
            meta = json.load(f)
    except Exception as e:
        raise Fatal(f"run-meta.json 存在但無法解析（{e}）：無法決定 profile，不降級為 legacy；請修復或用 --profile 強制")
    if not isinstance(meta, dict):
        raise Fatal("run-meta.json 頂層不是 JSON object：無法決定 profile")
    if "schema_version" not in meta:
        return "legacy", "run-meta.json 無 schema_version", warns
    v = meta["schema_version"]
    if not is_int(v) or v < 1:
        raise Fatal(f"run-meta.json 的 schema_version 無效（{v!r}）：須為 >=1 的整數")
    if v == 1:
        return "legacy", "schema_version=1", warns
    if v > KNOWN_SCHEMA_VERSION:
        warns.append(f"schema_version={v} 高於本驗證器已知的 {KNOWN_SCHEMA_VERSION}，仍以 new 規則檢查")
    return "new", f"schema_version={v}", warns


def validate(report_dir, profile="auto"):
    """主入口。回傳 dict（見模組 docstring）；致命錯誤不拋，回 rc=2 的結果。"""
    report_dir = report_dir.rstrip("/") or "/"
    res = {"report_dir": report_dir, "profile": None, "profile_source": None, "profile_note": None,
           "rc": 0, "fatal": None, "rows": 0, "bad_lines": 0, "error_count": 0, "reminder_count": 0,
           "warning_count": 0, "checks": {}, "profile_warnings": []}
    try:
        if not os.path.isdir(report_dir):
            raise Fatal(f"report_dir 不存在：{report_dir}")
        prof, src, pw = decide_profile(report_dir, profile)
        res.update(profile=prof, profile_source=src, profile_warnings=pw)
        if prof == "legacy":
            res["profile_note"] = f"{LEGACY_NOTE}（{src}）：問題只列為提醒，不影響結果碼與全綠判定"
        items, bad, trunc, nonblank = read_rows(os.path.join(report_dir, "games.jsonl"))
    except Fatal as e:
        res.update(rc=2, fatal=str(e))
        return res
    res["rows"], res["bad_lines"] = len(items), len(bad)
    C = run_checks(items, bad, trunc, nonblank, res["profile"])
    legacy = res["profile"] == "legacy"
    for cid in CHECK_IDS:
        j = C[cid].to_json()
        if legacy and cid in LEGACY_SKIP:
            j = {**j, "status": "skipped_legacy", "errors": 0, "warnings": 0, "examples": [],
                 "examples_truncated": False}
        elif not legacy and cid in NEW_SKIP:
            j = {**j, "status": "skipped_new", "errors": 0, "warnings": 0, "examples": [],
                 "examples_truncated": False, "violation_idxs": []}
        res["checks"][cid] = j
        if j["status"] in ("skipped_legacy", "skipped_new"):
            continue
        if legacy:
            res["reminder_count"] += j["errors"] + j["warnings"]
        else:
            res["error_count"] += j["errors"]
            res["warning_count"] += j["warnings"]
    if not legacy and res["error_count"]:
        res["rc"] = 1
    return res


def safe_validate(report_dir, profile="auto"):
    """產生器用：驗證器自己出例外＝紅燈（致命），絕不吞掉。"""
    try:
        return validate(report_dir, profile)
    except Exception as e:  # noqa: BLE001
        return {"report_dir": report_dir, "profile": None, "rc": 2, "fatal": f"驗證器例外：{type(e).__name__}: {e}",
                "rows": 0, "bad_lines": 0, "error_count": 0, "reminder_count": 0, "warning_count": 0,
                "checks": {}, "profile_warnings": [], "profile_source": None, "profile_note": None}


def blocks_green(v):
    """new 有錯、或致命 → 不得算全綠。legacy 只提醒、不擋。"""
    return v["rc"] in (1, 2)


def _flat_problems(v):
    out = []
    for cid, j in v["checks"].items():
        for ex in j["examples"]:
            out.append((cid, ex))
    return out


# ---------- 輸出 ----------
def render_text(v):
    L = []
    if v["fatal"]:
        L.append(f"[致命] {v['fatal']}")
        return "\n".join(L)
    legacy = v["profile"] == "legacy"
    L.append(f"profile：{v['profile']}（{v['profile_source']}）" + (f"　**{LEGACY_NOTE}**" if legacy else ""))
    for w in v["profile_warnings"]:
        L.append(f"[注意] {w}")
    L.append(f"列數 {v['rows']}　壞行 {v['bad_lines']}　"
             + (f"提醒 {v['reminder_count']}（legacy：不計錯誤）" if legacy
                else f"錯誤 {v['error_count']}　警告 {v['warning_count']}"))
    for cid, j in v["checks"].items():
        tag = {"ok": "OK", "violation": "錯誤", "warning": "警告", "not_evaluated": "未評估（0 筆可驗，不算通過）",
               "skipped_legacy": "legacy 不檢查", "skipped_new": "new 不適用"}[j["status"]]
        extra = f"　{j['note']}" if j.get("note") else ""
        L.append(f"- {cid}：{tag}（驗 {j['evaluated']}／略過 {j['skipped']}／錯 {j['errors']}／警 {j['warnings']}）"
                 f"{extra}　{j['title']}")
        for ex in j["examples"]:
            L.append(f"    · 行 {ex['line']} idx={ex['idx']} [{ex['severity']}] {ex['msg']}")
        if j["examples_truncated"]:
            L.append(f"    · …範例只顯示前 {MAX_EXAMPLES} 筆，實際 {j['errors'] + j['warnings']} 筆")
    return "\n".join(L)


_RED = ('background:#FBE8E5;border:1px solid #EBB3AC;border-left:4px solid #BC392C;color:#7a1f16;'
        'padding:10px 14px;margin:10px 0;border-radius:4px;font-size:13.5px')
_GREY = ('background:#F0F1F3;border:1px solid #D3D6DB;border-left:4px solid #8A919B;color:#4a5058;'
         'padding:8px 14px;margin:10px 0;border-radius:4px;font-size:13px')


_YELLOW = ('background:#FBF0DC;border:1px solid #EBCF92;border-left:4px solid #A8650A;color:#6e430a;'
           'padding:10px 14px;margin:10px 0;border-radius:4px;font-size:13.5px')
_YELLOW_TITLES = {
    "arith_settle": "結算算式對不上（結算後 ≠ 下注前 − 注額 + 中獎，容差 0.01）",
    "immediate_debit": "點下注後餘額與「下注前 − 注額」不符（bet_debited=true 但 immediate_bal 差 > 0.01）",
    "schema_version_hint": "疑似新資料漏標 schema_version（run-meta.json 缺版本號，卻已有下注證據欄）",
}


def yellow_items(v):
    """黃色提醒（arith_settle／immediate_debit／schema_version_hint 的 warning）：[(check_id, 標題, 總數, [idx…顯示用], 是否截斷)]。
    idx 取自完整違規清單（不是前 MAX_EXAMPLES 筆範例）；沒有違規的檢查不出現。只提醒，不影響 rc／全綠。"""
    if v.get("fatal"):
        return []
    out = []
    for cid in YELLOW_CHECKS:
        j = v["checks"].get(cid) or {}
        n = j.get("warnings", 0)
        if not n:
            continue
        idxs = j.get("violation_idxs") or []
        out.append((cid, _YELLOW_TITLES[cid], n, idxs[:YELLOW_MAX_IDX], len(idxs) > YELLOW_MAX_IDX))
    return out


def yellow_html(v):
    parts = []
    for cid, title, n, idxs, trunc in yellow_items(v):
        ids = "、".join(f"idx {esc(i)}" for i in idxs)
        shown = f"（顯示 {len(idxs)}/{len(v['checks'][cid]['violation_idxs'])}）" if trunc else ""
        parts.append(f'<div style="{_YELLOW}"><b>{esc(title)}</b>：{n} 項{shown}'
                     + (f"；{ids}" if ids else "") + "。只提醒，不改狀態、不影響全綠判定，請對照畫面截圖與後台。</div>")
    return "".join(parts)


def yellow_md(v):
    L = []
    for cid, title, n, idxs, trunc in yellow_items(v):
        shown = f"（顯示 {len(idxs)}/{len(v['checks'][cid]['violation_idxs'])}）" if trunc else ""
        L.append(f"- [提醒] {title}：{n} 項{shown}" + (f"；{'、'.join('idx ' + str(i) for i in idxs)}" if idxs else "")
                 + "（只提醒，不影響全綠）")
    return L


def banner_html(v, max_items=8):
    """報告頂端區塊。new 有錯／致命＝紅；legacy＝灰色提醒（含「以舊版規則檢查」）；new 全過且無警告＝空字串。
    另附黃色提醒框（算術／即時扣款／漏標版本；兩種 profile 都顯示，永不擋全綠）。"""
    return _banner_core(v, max_items) + yellow_html(v)


def _banner_core(v, max_items):
    if v["fatal"]:
        return f'<div style="{_RED}"><b>games.jsonl 格式驗證失敗（致命，不算全綠）</b>：{esc(v["fatal"])}</div>'
    if v["profile"] == "legacy":
        n = v["reminder_count"]
        items = _flat_problems(v)
        txt = (f'<b>{LEGACY_NOTE}</b>（{esc(v["profile_source"])}）：'
               + (f'發現 {n} 項格式提醒（不影響全綠判定）' if n else '未發現格式提醒')
               + '。run 的 run-meta.json 寫入 schema_version 即改用新規則。')
        if items:
            shown = items[:max_items]
            txt += "<ul style=\"margin:6px 0 0 18px\">" + "".join(
                f"<li>[{esc(c)}] 行 {esc(e['line'])} idx={esc(e['idx'])}：{esc(e['msg'])}</li>" for c, e in shown) + "</ul>"
            if n > len(shown):
                txt += f"<div>顯示 {len(shown)}/{n} 項</div>"
        return f'<div style="{_GREY}">{txt}</div>'
    out = ""
    if v["error_count"]:
        items = [(c, e) for c, e in _flat_problems(v) if e["severity"] == "error"]
        shown = items[:max_items]
        li = "".join(f"<li>[{esc(c)}] 行 {esc(e['line'])} idx={esc(e['idx'])}：{esc(e['msg'])}</li>" for c, e in shown)
        more = f"（顯示 {len(shown)}/{v['error_count']} 項）" if v["error_count"] > len(shown) else ""
        out += (f'<div style="{_RED}"><b>games.jsonl 格式驗證：{v["error_count"]} 項錯誤（不算全綠）</b>{more}'
                f'<ul style="margin:6px 0 0 18px">{li}</ul></div>')
    elif v["warning_count"]:
        out += f'<div style="{_GREY}">格式驗證（新規則）通過，但有 {v["warning_count"]} 項警告（逐項見驗證器的文字輸出）。</div>'
    ne = not_evaluated(v)
    if ne:
        out += (f'<div style="{_GREY}">以下檢查本次沒有可驗的資料（<b>未評估，不等於通過</b>，不影響全綠）：'
                f'{esc("、".join(ne))}。</div>')
    return out


def not_evaluated(v):
    """new profile 下 evaluated==0 的檢查 id（沒有資料可驗＝未評估，不得被讀成通過）。"""
    if v.get("fatal") or v.get("profile") != "new":
        return []
    return [cid for cid, j in v["checks"].items() if j["status"] == "not_evaluated"]


def banner_md(v, max_items=8):
    """banner_html 的 markdown 版（run-summary.md 用）。"""
    return _banner_md_core(v, max_items) + yellow_md(v)


def _banner_md_core(v, max_items):
    if v["fatal"]:
        return [f"- **[警示] games.jsonl 格式驗證失敗（致命，不算全綠）**：{v['fatal']}"]
    if v["profile"] == "legacy":
        n = v["reminder_count"]
        L = [f"- [提醒] **{LEGACY_NOTE}**（{v['profile_source']}）：" + (f"{n} 項格式提醒（不影響全綠判定）" if n else "未發現格式提醒")]
        items = _flat_problems(v)[:max_items]
        L += [f"  - [{c}] 行 {e['line']} idx={e['idx']}：{e['msg']}" for c, e in items]
        if n > len(items):
            L.append(f"  - 顯示 {len(items)}/{n} 項")
        return L
    L = []
    if v["error_count"]:
        items = [(c, e) for c, e in _flat_problems(v) if e["severity"] == "error"][:max_items]
        L.append(f"- **[警示] games.jsonl 格式驗證：{v['error_count']} 項錯誤（不算全綠）**")
        L += [f"  - [{c}] 行 {e['line']} idx={e['idx']}：{e['msg']}" for c, e in items]
        if v["error_count"] > len(items):
            L.append(f"  - 顯示 {len(items)}/{v['error_count']} 項")
    elif v["warning_count"]:
        L.append(f"- [提醒] 格式驗證（新規則）通過，但有 {v['warning_count']} 項警告")
    ne = not_evaluated(v)
    if ne:
        L.append(f"- [提醒] 未評估的檢查（沒有可驗資料，不等於通過、不影響全綠）：{'、'.join(ne)}")
    return L


def main():
    ap = argparse.ArgumentParser(description="games.jsonl 格式驗證器")
    ap.add_argument("report_dir")
    ap.add_argument("--profile", choices=("auto", "new", "legacy"), default="auto")
    ap.add_argument("--json", action="store_true", help="只輸出 JSON（預設：JSON 後接人讀摘要）")
    a = ap.parse_args()
    v = validate(a.report_dir, a.profile)
    print(json.dumps(v, ensure_ascii=False))
    if not a.json:
        print(render_text(v))
    sys.exit(v["rc"])


if __name__ == "__main__":
    main()
