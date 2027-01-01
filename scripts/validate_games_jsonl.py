# -*- coding: utf-8 -*-
"""validate_games_jsonl.py — games.jsonl 格式驗證器（規格唯一真源：docs/games-jsonl-schema.md）。

用法：
    uv run scripts/validate_games_jsonl.py <report_dir> [--json]
（無 uv 時 python3 亦可；純標準庫，import report_common。）

只有一種格式：run-meta.json 的 schema_version=2。無 run-meta、缺 schema_version、schema_version=1（或任何非 2 的值）、
run-meta 壞掉＝致命（rc 2），不降級、不提供強制選項；沒有「舊格式」。錯誤計入 rc、報告頂端亮紅且不算全綠。
結果檔已有列的目錄缺版本＝舊資料，不支援（請開新目錄重跑）；結果檔 0 列＝尚未初始化（請先跑 scripts/init_run_meta.py）。
rc：0 無錯、1 有錯、2 致命（讀不到 games.jsonl／run-meta 缺或壞或版本不是 2／目錄不存在）。

提醒類檢查（arith_settle／immediate_debit）只產生 warning：不改 rc、不擋全綠，報告以黃色提醒框列出 idx。
投注額測到哪裡（輸出的 stakes，內容見 stake_result）不改 rc：還有沒下的、只下最低的時候下過較高的、或沒寫／寫錯 stake_mode（抽測上線前的舊 run 除外），不算全綠。
防假通過：每條檢查都輸出 evaluated／skipped／violations 三個數；evaluated==0 標「未評估」而不是通過；
壞行／疑似截斷／無任何有效列都是明確錯誤；範例清單被截斷時標 examples_truncated 並給總數。
"""
import argparse
import datetime
import json
import math
import os
import shlex
import sys

sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", ".claude", "skills", "qa-report"))
from report_common import (CLEAN_PASS, CONDITIONAL_PASS, FAIL, RETEST_STATUSES, UNKNOWN,  # noqa: E402
                           classify_status, esc, game_groups, game_groups_ex, is_int, is_retest_status, lkey, load_game_list_ex,
                           money, resolve_shots, retest_links, shot_listing, shot_pick, SHOT_STATE_TEXT, win_is_estimated)

SCHEMA_VERSION = 2
SAMPLING_SINCE = "2026-12-29"  # 這天開始才有抽測投注額；更早測的 run-meta.json 不會有 stake_mode
MAX_EXAMPLES = 10           # 每條檢查最多保留幾筆範例（總數另計，截斷會標示）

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
             "arith_settle", "immediate_debit",
             "flow_kind", "record_gate", "rec_count", "screenshot_evidence")
# 只產生 warning 的提醒類檢查：永不改 rc、永不擋全綠；報告以黃色提醒框列出 idx
# 型態分流（run-meta 的 flow_kind；列上的 flow_kind 可覆寫，例如捕魚段的 crash 替補款覆寫成 spin）。
# 缺＝錯誤、不給預設、不從 game_type 等自由文字推定（不得有用缺席定義的類別）。
FLOW_KINDS = ("spin", "live", "fishing", "other")
NONSPIN_KINDS = frozenset({"live", "fishing", "other"})
# 只對非 spin 列有意義的檢查：整個 run 都是 spin 時標「不適用」（不等於未評估）
GATE_CHECKS = ("record_gate", "rec_count")
YELLOW_CHECKS = ("arith_settle", "immediate_debit")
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
    "pass_needs_measure": "通過類列應有數值 delta（個別缺＝警告；spin 與型態未定的列全缺＝錯誤；真人／捕魚／other 通過列 delta 全 null＝警告：結算讀值未經機械驗證）",
    "bet_evidence": "通過類列的 bet_debited／bet_record_seen 兩欄必填（可為 null）且至少一個為 true（下注成立證據二擇一；缺欄或無 true＝錯誤）",
    "win_consistency": "win_equals_bet 須與觀測的 win／bet 一致（容差 0.01）；win 為 null 時 win_equals_bet 須為 null；win 與 est_win 不得同時有值",
    "arith_settle": "通過類列 after_bal == before_bal − bet + win（容差 0.01）；推估款、delta 為 null 型態、PASS_WITH_ANOMALY 略過；對不上只提醒（warning）",
    "immediate_debit": "bet_debited 為 true 時 immediate_bal ≈ before_bal − bet（容差 0.01）；對不上只提醒（warning）",
    "flow_kind": "run-meta 必須有 flow_kind（spin／live／fishing／other；缺或非枚舉＝錯誤，不給預設）；列上 flow_kind 覆寫也須在枚舉內",
    "record_gate": "真人／other 通過類列：bet_record_seen 為 true 或 rec_count_after == rec_count_before + 1（bet_debited 單獨不算）；捕魚以場為單位：場列 bet_record_seen 為 true 或筆數增加，否則只能是 PASS_PENDING_BO",
    "screenshot_evidence": "每列 screenshots 為非空陣列（檔名相對 screenshots/），每個檔都存在、非 0 byte、內容是 PNG／JPEG、檔名無路徑；所有 status 與型態都適用，同一檔可被多列共用",
    "rec_count": "紀錄筆數一致性（真人／other／捕魚場列）：筆數須為非負整數；seen=true 但筆數沒增加、seen=false 但筆數增加＝錯誤；真人／other 增量 >=2＝錯誤（疑似重複下注）；捕魚 shots／shot_details 型別",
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
        self.applicable = True   # False＝本 run 沒有這條檢查適用的列（不適用≠未評估）

    def viol(self, line, idx, msg, severity="error", tag=None):
        v = {"line": line, "idx": idx, "severity": severity, "msg": msg}
        if tag:
            v["tag"] = tag     # 結構化標記：消費端不得靠訊息子字串比對
        self.violations.append(v)

    def to_json(self):
        n_err = sum(1 for v in self.violations if v["severity"] == "error")
        n_warn = len(self.violations) - n_err
        if not self.applicable and not self.violations:
            status = "not_applicable"
        elif self.evaluated == 0 and not self.violations:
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
             "tagged": [v for v in self.violations if v.get("tag")],      # 帶結構化標記的違規（不受範例截斷影響）
             "examples_truncated": len(self.violations) > MAX_EXAMPLES, "note": self.note}
        if self.id in YELLOW_CHECKS:    # 黃色提醒框要列「全部」違規列的 idx（examples 只留前 MAX_EXAMPLES 筆）
            j["violation_idxs"] = [v["idx"] for v in self.violations if v["idx"] is not None]
        return j


def _empty(v):
    return v is None or v == "" or v == [] or v == {}


def _norm_val(v):
    return json.dumps(v, sort_keys=True, ensure_ascii=False) if isinstance(v, (list, dict)) else str(v).strip()


# ---------- 各項檢查（輸入：items＝[(行號, dict)]，原始列、未正規化）----------
def _is_int_nonneg(v):
    return isinstance(v, int) and not isinstance(v, bool) and v >= 0


def _rec_up(g, k):
    """非 spin 列的「筆數證據」：live／other＝兩筆數皆為非負整數且剛好 +1；fishing（場列）＝增加。"""
    rb, ra = g.get("rec_count_before"), g.get("rec_count_after")
    if not (_is_int_nonneg(rb) and _is_int_nonneg(ra)):
        return False
    return ra > rb if k == "fishing" else ra == rb + 1


NOT_GIVEN = object()        # run_checks 沒傳清單（純記憶體呼叫）；跟「這個 run 沒有清單」（None）不同


def _list_codes(glist):
    """清單序 → 清單項的 code；只收清單序沒有重複、也有 code 的項。"""
    found = {}
    for e in glist or []:
        k = lkey(e.get("idx"))
        if k is not None:
            found.setdefault(k, []).append("" if e.get("code") is None else str(e["code"]).strip())
    return {k: v[0] for k, v in found.items() if len(v) == 1 and v[0]}


def run_checks(items, bad, truncated_tail, nonblank, meta=None, report_dir=None, glist=NOT_GIVEN):
    C = {c: Check(c) for c in CHECK_IDS}
    rows = [g for _, g in items]
    lines = [n for n, _ in items]
    meta = meta if isinstance(meta, dict) else {}
    run_kind = meta.get("flow_kind") if (isinstance(meta.get("flow_kind"), str) and meta.get("flow_kind") in FLOW_KINDS) else None

    def kind_of(g):
        """列的有效型態：列上有 flow_kind 就只認它（非枚舉＝None，不退回 run 層級）；否則取 run-meta。None＝無法判定。"""
        if "flow_kind" in g:
            v = g["flow_kind"]
            return v if (isinstance(v, str) and v in FLOW_KINDS) else None
        return run_kind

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

    # shape_mix：同款（report_common.game_groups）混用 rounds 列與 round 列；同款同輪重複且後者沒有 retest_of。
    # 大廳把同一款遊戲列兩次時，清單序不同的各自從第 1 輪起算；要清單兩項的 code 相同、也等於列的 code 才算，
    # 否則（清單序填錯、沒有清單或 code）與沒有清單序一樣當成重複。沒傳清單時不比清單
    c = C["shape_mix"]
    groups, ambiguous = game_groups_ex(rows)
    listed = None if glist is NOT_GIVEN else _list_codes(glist)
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
            r, place = rows[p].get("round"), rows[p].get("list_idx")
            if is_int(r):
                place, places = place if is_int(place) else None, seen.setdefault(r, {})     # 清單序 → 那一列的 code
                code = "" if rows[p].get("code") is None else str(rows[p]["code"]).strip()
                if places and rows[p].get("retest_of") is None:
                    if place in places or None in {place, *places}:
                        c.viol(lines[p], idx_of(p), f"同款 {label!r} 的 round={r} 重複出現（重測須用 retest_of 明確標記）")
                    elif listed is not None and not (code and listed.get(place) == code
                                                     and all(listed.get(q) == code == other for q, other in places.items())):
                        c.viol(lines[p], idx_of(p), f"同款 {label!r} 的 round={r} 記在不同的清單編號（list_idx），清單證明不了大廳把這款列了兩次"
                               "（清單兩項的 code 要相同、也等於列的 code）：list_idx 填錯就改正；大廳真的列了兩次就在清單那兩項補上相同的 code；"
                               "真的重測就帶 retest_of")
                places[place] = code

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
    n_ns_pass = n_ns_with_delta = 0     # 非 spin（真人／捕魚／other）通過列：以紀錄為閘門，delta 可為 null
    for i, g in enumerate(rows):
        if classify_status(g.get("status")) in (CLEAN_PASS, CONDITIONAL_PASS):
            c.evaluated += 1
            if kind_of(g) in NONSPIN_KINDS:       # 無法判定型態的列（None）仍照 spin 算：不得因型態不明而放寬既有錯誤
                n_ns_pass += 1
                if _isnum(g.get("delta")):
                    n_ns_with_delta += 1
                continue
            n_pass_rows += 1
            d = g.get("delta")
            if not _isnum(d):
                c.viol(lines[i], idx_of(i), f"status={g['status']} 但 delta 不是數字（{d!r}）：該列沒有餘額變化證據", "warn")
            else:
                n_pass_with_delta += 1
    if n_pass_rows and not n_pass_with_delta:
        c.viol(None, None, f"全部 {n_pass_rows} 個通過類列都沒有數值 delta：整檔沒有任何餘額變化證據，不得當作通過")
    if n_ns_pass and not n_ns_with_delta:
        c.viol(None, None, f"{n_ns_pass} 個真人／捕魚／other 通過類列都沒有數值 delta：結算讀值未經機械驗證（閘門只認注單紀錄，"
               "輸贏金額請以後台為準；只提醒，不擋全綠）", "warn", tag="unverified_settlement")

    # bet_evidence：通過類列必須帶 bet_debited／bet_record_seen 兩欄（值可為 null），且至少一個為 true。
    # 缺欄、或兩欄都沒有 true（含兩欄皆 null＝沒觀測）＝沒有下注成立證據卻標通過 → 錯誤。
    c = C["bet_evidence"]
    for i, g in enumerate(rows):
        if classify_status(g.get("status")) not in (CLEAN_PASS, CONDITIONAL_PASS):
            continue
        if kind_of(g) in NONSPIN_KINDS and _rec_up(g, kind_of(g)):
            c.evaluated += 1         # 非 spin：注單筆數（live／other 剛好 +1；捕魚場列增加）就是紀錄證據，bet_debited 可為 null、bet_record_seen 欄可缺
            continue
        missing = [f for f in ("bet_debited", "bet_record_seen") if f not in g]
        if missing:
            c.evaluated += 1
            c.viol(lines[i], idx_of(i), f"status={g['status']} 但缺欄位 {'、'.join(missing)}：通過類列兩個下注成立證據欄"
                   "都必填（沒觀測填 null），且至少一個為 true")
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

    # flow_kind：型態分流鍵。run-meta 必填；列上覆寫只驗枚舉。缺＝錯誤、不給預設。
    c = C["flow_kind"]
    c.evaluated += 1
    if "flow_kind" not in meta:
        c.viol(None, None, "run-meta.json 缺 flow_kind（spin／live／fishing／other）：型態分流鍵必填、不給預設、不從 game_type 推定；"
               "由編排層開跑前用 scripts/init_run_meta.py 寫入")
    elif run_kind is None:
        c.viol(None, None, f"run-meta.json 的 flow_kind {meta['flow_kind']!r} 不在枚舉內（{'／'.join(FLOW_KINDS)}）；"
               "真人桌別、遊戲名等不是型態，替補款請在該列覆寫 flow_kind")
    for i, g in enumerate(rows):
        if "flow_kind" in g:
            c.evaluated += 1
            if kind_of(g) is None:
                c.viol(lines[i], idx_of(i), f"列上 flow_kind {g['flow_kind']!r} 不在枚舉內（{'／'.join(FLOW_KINDS)}）；"
                       "沒要覆寫就不要寫這個欄位（null 也算寫了）")
            elif g["flow_kind"] == "spin" and run_kind in NONSPIN_KINDS:
                # 非 spin run 的列覆寫成 spin＝繞過注單紀錄閘門的唯一入口：一律提醒；沒有 note 說明（替補款）＝錯誤
                note = g.get("note")
                if not (isinstance(note, str) and note.strip()):
                    c.viol(lines[i], idx_of(i), f"{run_kind} run 的列覆寫 flow_kind=spin 但 note 為空：覆寫等於不走注單紀錄閘門，"
                           "必須在 note 註明替補原因（例：捕魚進不去改用電子）")
                else:
                    c.viol(lines[i], idx_of(i), f"{run_kind} run 的列覆寫 flow_kind=spin（替補款）：此列不走注單紀錄閘門，請人工確認確實是電子款",
                           "warn", tag="spin_override")

    # record_gate／rec_count：只對非 spin 列。有任何列型態無法判定（None）時不得標「不適用」（那是未評估，要大聲）。
    kinds = [kind_of(g) for g in rows]
    gates_applicable = (run_kind in NONSPIN_KINDS or any(k in NONSPIN_KINDS for k in kinds) or any(k is None for k in kinds))
    for cid in GATE_CHECKS:
        C[cid].applicable = gates_applicable
    cg, cr = C["record_gate"], C["rec_count"]
    for i, g in enumerate(rows):
        k = kinds[i]
        passing = classify_status(g.get("status")) in (CLEAN_PASS, CONDITIONAL_PASS)
        seen, rb, ra = g.get("bet_record_seen"), g.get("rec_count_before"), g.get("rec_count_after")
        if passing and k is None:
            cg.skipped += 1          # 型態未知：不默認成 spin，也不默認成真人；flow_kind 檢查已報錯
        if k not in NONSPIN_KINDS:
            continue
        counts_ok = _is_int_nonneg(rb) and _is_int_nonneg(ra)
        # --- record_gate：通過類列要有「注單紀錄」證據
        if passing:
            cg.evaluated += 1
            rec_up = counts_ok and (ra == rb + 1 if k != "fishing" else ra > rb)
            if seen is True or rec_up:
                pass
            elif (k == "fishing" and str(g.get("status")).strip() == "PASS_PENDING_BO"
                  and seen is None and not counts_ok and (rb is None or ra is None)):
                pass                 # 捕魚拿不到注單紀錄：依 12-20 裁示標 PENDING_BO；只在「紀錄沒觀測」時成立（seen=false 或兩筆數都有值卻沒增加＝負證據，不得吃下）
            else:
                what = ("整場（場列）" if k == "fishing" else f"{k} 列")
                need = ("bet_record_seen 為 true 或 rec_count_after > rec_count_before；未觀測到紀錄（bet_record_seen 與筆數至少一邊為 null）才可標 PASS_PENDING_BO"
                        if k == "fishing" else
                        "bet_record_seen 為 true（布林）或 rec_count_after == rec_count_before + 1（bet_debited 單獨不算）")
                cg.viol(lines[i], idx_of(i), f"status={g['status']} 但 {what} 沒有注單紀錄證據：{need}"
                        f"（bet_record_seen={seen!r}、rec_count_before={rb!r}、rec_count_after={ra!r}）")
        # --- rec_count：筆數型別與一致性（任何 status 都看；筆數是觀測值）
        has_any = seen is not None or rb is not None or ra is not None
        if not has_any:
            cr.skipped += 1
        else:
            cr.evaluated += 1
        for f_, v_ in (("rec_count_before", rb), ("rec_count_after", ra)):
            if v_ is not None and not _is_int_nonneg(v_):
                cr.viol(lines[i], idx_of(i), f"{f_} 必須是非負整數或 null（實際 {type(v_).__name__} {v_!r}）")
        if counts_ok:
            if seen is True and ra <= rb:
                cr.viol(lines[i], idx_of(i), f"bet_record_seen=true 但紀錄筆數沒有增加（{rb}→{ra}）：兩個證據互相矛盾")
            if seen is False and ra > rb:
                cr.viol(lines[i], idx_of(i), f"bet_record_seen=false 但紀錄筆數增加（{rb}→{ra}）：兩個證據互相矛盾")
            if k != "fishing" and ra - rb >= 2:
                cr.viol(lines[i], idx_of(i), f"紀錄筆數一次增加 {ra - rb}（{rb}→{ra}）：疑似重複下注，不得放行；請查遊戲內／後台紀錄")
        if has_any:
            if (rb is None) != (ra is None):
                cr.viol(lines[i], idx_of(i), f"紀錄筆數只觀測到一邊（before={rb!r}、after={ra!r}）：無法驗增量，只能靠 bet_record_seen", "warn")
            elif counts_ok and ra < rb:
                cr.viol(lines[i], idx_of(i), f"紀錄筆數減少（{rb}→{ra}）：請確認讀的是總數而不是可見列數", "warn")
        if k == "fishing":
            sh_, sd_ = g.get("shots"), g.get("shot_details")
            if "shots" in g and sh_ is not None and not _is_int_nonneg(sh_):
                cr.viol(lines[i], idx_of(i), f"shots（本場發數）必須是非負整數或 null（實際 {type(sh_).__name__} {sh_!r}）；"
                        "逐發明細請改放 shot_details")
            if "shot_details" in g and not (sd_ is None or (isinstance(sd_, list) and all(isinstance(x, dict) for x in sd_))):
                cr.viol(lines[i], idx_of(i), "shot_details（逐發明細）必須是 object 的 list 或 null；逐發明細放在場列裡，不另開 games.jsonl 列")
            if passing and (g.get("rounds") != 1 or g.get("round") is not None):
                cr.viol(lines[i], idx_of(i), f"捕魚一場一列：通過列應 rounds=1 且不用 round 形狀（實際 rounds={g.get('rounds')!r}、round={g.get('round')!r}）", "warn")
    # --- screenshot_evidence：需要 report_dir 才能驗檔案；沒給（純記憶體呼叫）＝不評估，不假裝通過
    cs = C["screenshot_evidence"]
    if report_dir is None:
        cs.note = "未提供 report_dir，無法驗截圖檔案"
    else:
        listing = shot_listing(report_dir)       # 整個檢查只 listdir 一次
        for i, g in enumerate(rows):
            cs.evaluated += 1
            field, shots = resolve_shots(report_dir, g, listing)
            if field != "ok":
                why = {"missing": "沒有 screenshots 欄（或為 null）", "not_list": "screenshots 不是陣列",
                       "empty": "screenshots 是空陣列"}[field]
                cs.viol(lines[i], idx_of(i), f"{why}：每列至少要列 1 張截圖（含失敗列），檔名相對 screenshots/", tag=field)
                continue
            for name, st in shots:
                if st != "ok":
                    why = SHOT_STATE_TEXT[st]
                    if st == "bad_name" and isinstance(name, str) and shot_pick(listing, name)[1]:
                        why += "（NFC 同名多檔，無法決定指哪個）"
                    cs.viol(lines[i], idx_of(i), f"截圖 {name}：{why}", tag=st)
    return C


# ---------- 讀 run-meta（唯一格式：schema_version=2）----------
def _has_result_rows(report_dir):
    try:
        with open(os.path.join(report_dir, "games.jsonl"), encoding="utf-8", errors="replace") as f:
            return any(ln.strip() for ln in f)
    except OSError:
        return False


def load_required_meta(report_dir):
    """讀 run-meta.json 並確認 schema_version==2（整數）；回傳 (meta, warnings)。
    無 run-meta、壞檔、非 object、缺 schema_version、schema_version 不是整數 2（含 1、3）＝一律 Fatal：沒有「舊格式」，也不默默當新格式。
    訊息依結果檔有無列分流：0 列＝尚未初始化（叫人跑 init）；已有列＝舊資料（init 對已有列的目錄會拒絕，所以不得叫人跑 init，改叫開新目錄）。"""
    warns = []
    mp = os.path.join(report_dir, "run-meta.json")
    has_rows = _has_result_rows(report_dir)
    if has_rows:
        tail = "這是舊資料（結果檔已有列但沒有合格的 run-meta），不支援；請開新的 run 目錄重跑"
    else:
        tail = ("尚未初始化；請先由編排層對這個 run 目錄執行 init_run_meta（--report-dir <run 目錄> --flow-kind spin|live|fishing|other "
                "[--game <預定要測的款或桌名>（可重複）]）")
    if not os.path.exists(mp):
        raise Fatal(f"缺 run-meta.json：只有一種格式（schema_version={SCHEMA_VERSION}），沒有 run-meta 不得驗證／出報告。{tail}")
    try:
        with open(mp, encoding="utf-8") as f:
            meta = json.load(f)
    except Exception as e:
        raise Fatal(f"run-meta.json 存在但無法解析（{e}）；請修復。{tail if has_rows else ''}")
    if not isinstance(meta, dict):
        raise Fatal("run-meta.json 頂層不是 JSON object")
    if "schema_version" not in meta:
        raise Fatal(f"run-meta.json 缺 schema_version：只有一種格式（schema_version={SCHEMA_VERSION}），缺版本即致命、不默默當新格式。{tail}")
    v = meta["schema_version"]
    if not is_int(v) or v != SCHEMA_VERSION:
        # 版本值不對（含 1、3、2.0、"2"）：init 對這種既有 run-meta 一律因值衝突拒絕，所以不論結果檔有沒有列都不能叫人跑 init
        raise Fatal(f"run-meta.json 的 schema_version={v!r}：不支援（只認整數 {SCHEMA_VERSION}）。"
                    "請開新的 run 目錄重跑（init 不會改既有的版本值）")
    return meta, warns


def why_not_compared(g, meta):
    """這一列的投注額不能拿來比的原因；可以比就是 None。
    捕魚一列是整場合計，其他型態（體育、彩票）每種玩法的最低注不同，都不比。"""
    if g.get("status") == "BET_NOT_PLACED":
        return "沒有下成"
    if not (_isnum(g.get("bet")) and g["bet"] > 0):
        return "沒有記下注金額"
    kind = g.get("flow_kind", meta.get("flow_kind"))
    if kind == "fishing":
        return "捕魚一列是整場合計"
    if kind not in ("spin", "live"):
        return "其他型態每種玩法的最低注不同"
    rounds = g.get("rounds")
    if is_int(g.get("round")) or rounds == 1:
        return None
    if isinstance(rounds, list) or (_isnum(rounds) and rounds > 1):
        return "一列合併多輪"
    return "記的是 0 輪" if rounds == 0 else "沒有記是幾輪"


def not_only_lowest(rows, meta):
    """只下最低的時候，下過不只一種投注額、或標了不是最低的遊戲，一款一句。"""
    found = []
    for group in game_groups(rows):
        bets = [g for g in (rows[p] for p in group) if why_not_compared(g, meta) is None]
        stakes = sorted({round(g["bet"], 4) for g in bets})
        if len(stakes) > 1 or any(g.get("status") == "PASS_BET_NOT_MINIMUM" for g in bets):
            found.append(f"清單第 {bets[0].get('list_idx')} 款遊戲「{bets[0].get('name')}」 {'、'.join(map(money, stakes))}")
    return found


def lowest_lines(rows, meta):
    """只下最低的、又沒看到下過較高的：紀錄裡沒有能證明那是最低注的資料，只說比得了幾款、幾列不比。"""
    games = sum(any(why_not_compared(rows[p], meta) is None for p in group) for group in game_groups(rows))
    first = (f"看不出是不是最低注，請看調注截圖（{games} 款遊戲）" if games
             else "沒有可以比投注額的列，看不出是不是最低注，請看調注截圖")
    skipped = {}
    for g in rows:
        if why := why_not_compared(g, meta):
            skipped[why] = skipped.get(why, 0) + 1
    left = [f"另有 {sum(skipped.values())} 列不比投注額：" + "、".join(f"{why} {n} 列" for why, n in skipped.items())] if skipped else []
    return [first + "；這次用只下最低注模式，較高的投注額沒有抽測", *left]


def _from_before_sampling(rows):
    """看得出整個 run 是抽測上線前測的（那時都只下最低的）：有下注金額的列，spin_time 全部讀得出來且早於上線日；
    一列下注金額都沒有的，看其他列讀得出來的時間。任何一列（不論有沒有金額）讀得出來的時間不早於上線日，就不是。
    日期照寫的值比，不換時區。"""
    def day(g):
        return g["spin_time"].strip()[:10] if parse_ts(g.get("spin_time")) else None

    if any(d and d >= SAMPLING_SINCE for d in map(day, rows)):
        return False
    bets = [day(g) for g in rows if _isnum(g.get("bet")) and g["bet"] > 0]
    days = bets or [d for d in map(day, rows) if d]
    return bool(days) and all(days)


def stake_result(report_dir, meta, rows=()):
    """投注額測到哪裡：{"ok", "lines"}，ok 是 False 就不算全綠。
    沒寫 stake_mode、但看得出是抽測上線前測的，就是 None（不顯示）。"""
    mode = meta.get("stake_mode")
    if mode == "sample":
        import pick_stakes  # 要 Python 3.12 以上，所以只在抽測的 run 載入
        return pick_stakes.report(report_dir)
    if mode == "lowest":
        if higher := not_only_lowest(rows, meta):
            return {"ok": False, "lines": ["應該只下最低的投注額，但有遊戲下過較高的",
                                           "下過的投注額（寫錯的，改正那一列的 bet 再重新產生報告）：" + "；".join(higher)]}
        return {"ok": True, "lines": lowest_lines(rows, meta)}
    if mode is None and _from_before_sampling(rows):
        return None
    if "stake_mode" not in meta:      # 缺這個鍵 init 會補；鍵在但值不對的它不覆蓋，只能直接改檔
        missing = "run-meta.json 沒有寫 stake_mode，看不出投注額是抽測還是只下最低的"
        kind = meta.get("flow_kind")
        if kind not in FLOW_KINDS:      # init 要帶跟檔內相同的 --flow-kind，這裡沒有可以照抄的值
            return {"ok": False, "lines": [missing, f"先修好 run-meta.json 的 flow_kind（{'／'.join(FLOW_KINDS)}），"
                                           "再重新產生報告，照那時的指示補 stake_mode"]}
        command = (f"python3 scripts/init_run_meta.py --report-dir {shlex.quote(report_dir)} --flow-kind {kind} "
                   "--extra '{\"stake_mode\": \"sample或lowest擇一\"}'")
        return {"ok": False, "lines": [missing, "照實際的做法選一個（抽測填 sample，只下最低注填 lowest），補寫後重新產生報告。"
                                       f"在 repo 根執行：{command}；或直接在 run-meta.json 加上 \"stake_mode\""]}
    return {"ok": False, "lines": ["看不出投注額是抽測還是只下最低的：run-meta.json 的 stake_mode 沒有寫或寫錯。"
                                   "照實際的做法寫成 sample（抽測）或 lowest（只下最低），再重新產生報告"]}


def validate(report_dir):
    """主入口。回傳 dict（見模組 docstring）；致命錯誤不拋，回 rc=2 的結果。
    結果的 "profile" 欄僅為報告 JSON 相容而保留：只會是 "new"（有合格 run-meta，進入檢查）或 None（致命）；已沒有 legacy。"""
    report_dir = report_dir.rstrip("/") or "/"
    res = {"report_dir": report_dir, "profile": None, "profile_source": None,
           "rc": 0, "fatal": None, "rows": 0, "bad_lines": 0, "error_count": 0,
           "warning_count": 0, "checks": {}, "profile_warnings": [], "stakes": None}
    try:
        if not os.path.isdir(report_dir):
            raise Fatal(f"report_dir 不存在：{report_dir}")
        meta, pw = load_required_meta(report_dir)
        res.update(profile="new", profile_source=f"schema_version={meta['schema_version']}", profile_warnings=pw)
        items, bad, trunc, nonblank = read_rows(os.path.join(report_dir, "games.jsonl"))
    except Fatal as e:
        res.update(rc=2, fatal=str(e), profile=None, profile_source=None)
        return res
    res["rows"], res["bad_lines"] = len(items), len(bad)
    try:
        glist = load_game_list_ex(os.path.join(report_dir, "full-game-list.json"))[0]   # 不可列舉的標記檔回空清單
        _list_codes(glist)
    except Exception:  # noqa: BLE001  壞清單由產生器報錯；這裡當成沒有清單（證明不了）
        glist = None
    C = run_checks(items, bad, trunc, nonblank, meta, report_dir=report_dir, glist=glist)
    for cid in CHECK_IDS:
        j = C[cid].to_json()
        res["checks"][cid] = j
        if j["status"] == "not_applicable":
            continue
        res["error_count"] += j["errors"]
        res["warning_count"] += j["warnings"]
    if res["error_count"]:
        res["rc"] = 1
    res["stakes"] = stake_result(report_dir, meta, [g for _, g in items])
    return res


def safe_validate(report_dir):
    """產生器用：驗證器自己出例外＝紅燈（致命），絕不吞掉。"""
    try:
        return validate(report_dir)
    except Exception as e:  # noqa: BLE001
        return {"report_dir": report_dir, "profile": None, "rc": 2, "fatal": f"驗證器例外：{type(e).__name__}: {e}",
                "rows": 0, "bad_lines": 0, "error_count": 0, "warning_count": 0,
                "checks": {}, "profile_warnings": [], "profile_source": None, "stakes": None}


def blocks_green(v):
    """有錯、致命、或投注額還沒下完 → 不得算全綠。"""
    return v["rc"] in (1, 2) or bool(v["stakes"] and not v["stakes"]["ok"])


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
    L.append(f"格式：schema_version（{v['profile_source']}）")
    for w in v["profile_warnings"]:
        L.append(f"[注意] {w}")
    L.append(f"列數 {v['rows']}　壞行 {v['bad_lines']}　"
             + f"錯誤 {v['error_count']}　警告 {v['warning_count']}")
    L += stake_lines(v)
    for cid, j in v["checks"].items():
        tag = {"ok": "OK", "violation": "錯誤", "warning": "警告", "not_evaluated": "未評估（0 筆可驗，不算通過）",
               "not_applicable": "不適用（本 run 無真人／捕魚／other 列；不等於未評估）"}[j["status"]]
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
}


def yellow_items(v):
    """黃色提醒（arith_settle／immediate_debit 的 warning）：[(check_id, 標題, 總數, [idx…顯示用], 是否截斷)]。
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


def stake_lines(v):
    """投注額測到哪裡，一類一句；擋全綠時第一句會寫明。沒有這項資料就是空的。"""
    if not v["stakes"]:
        return []
    first, *rest = v["stakes"]["lines"]
    return [first + ("" if v["stakes"]["ok"] else "（不算全綠）"), *rest]


def stakes_html(v):
    """擋全綠＝紅；只是有沒下的要讓人知道（餘額不夠等）＝黃；其餘灰。"""
    lines = stake_lines(v)
    style = _RED if lines and not v["stakes"]["ok"] else _YELLOW if len(lines) > 1 else _GREY
    return f'<div style="{style}">{"<br>".join(map(esc, lines))}</div>' if lines else ""


def stakes_md(v):
    lines = stake_lines(v)
    return [f"- [{'提醒' if v['stakes']['ok'] else '警示'}] {lines[0]}", *(f"  - {line}" for line in lines[1:])] if lines else []


def banner_html(v, max_items=8):
    """報告頂端區塊。有錯／致命＝紅；全過且無警告＝空字串。另附投注額測到哪裡，與黃色提醒框（算術／即時扣款；永不擋全綠）。"""
    return _banner_core(v, max_items) + stakes_html(v) + yellow_html(v)


def _banner_core(v, max_items):
    if v["fatal"]:
        return f'<div style="{_RED}"><b>games.jsonl 格式驗證失敗（致命，不算全綠）</b>：{esc(v["fatal"])}</div>'
    out = ""
    if v["error_count"]:
        items = [(c, e) for c, e in _flat_problems(v) if e["severity"] == "error"]
        shown = items[:max_items]
        li = "".join(f"<li>[{esc(c)}] 行 {esc(e['line'])} idx={esc(e['idx'])}：{esc(e['msg'])}</li>" for c, e in shown)
        more = f"（顯示 {len(shown)}/{v['error_count']} 項）" if v["error_count"] > len(shown) else ""
        out += (f'<div style="{_RED}"><b>games.jsonl 格式驗證：{v["error_count"]} 項錯誤（不算全綠）</b>{more}'
                f'<ul style="margin:6px 0 0 18px">{li}</ul></div>')
    elif v["warning_count"]:
        out += f'<div style="{_GREY}">格式驗證通過，但有 {v["warning_count"]} 項警告（逐項見驗證器的文字輸出）。</div>'
    for m in unverified_notes(v):
        out += f'<div style="{_GREY}">{esc(m)}</div>'
    oi = override_idxs(v)
    if oi:
        out += f'<div style="{_YELLOW}">{_OVERRIDE_TXT}：{esc("、".join("idx " + str(i) for i in oi))}。請人工確認確實是電子款。</div>'
    na = not_applicable(v)
    if na:
        out += f'<div style="{_GREY}">本 run 無真人／捕魚／other 列：{esc("、".join(na))} 不適用（不等於未評估，不影響全綠）。</div>'
    ne = not_evaluated(v)
    if ne:
        out += (f'<div style="{_GREY}">以下檢查本次沒有可驗的資料（<b>未評估，不等於通過</b>，不影響全綠）：'
                f'{esc("、".join(ne))}。</div>')
    return out


def unverified_notes(v):
    """真人／捕魚／other 通過列 delta 全 null 的警告（整檔層級，idx 為 None）：報告要直接說出「結算讀值未經機械驗證」，不只印警告數。"""
    if v.get("fatal"):
        return []
    j = v["checks"].get("pass_needs_measure") or {}
    return [e["msg"] for e in j.get("tagged", []) if e.get("tag") == "unverified_settlement"]


def override_idxs(v):
    """非 spin run 中覆寫成 spin 的列 idx（結構化標記 spin_override）：這些列沒有套注單紀錄閘門，報告要直接列出。"""
    if v.get("fatal"):
        return []
    j = v["checks"].get("flow_kind") or {}
    return [e["idx"] for e in j.get("tagged", []) if e.get("tag") == "spin_override"]


_OVERRIDE_TXT = "此列未套注單紀錄閘門（替補覆寫）"


def not_applicable(v):
    """整個 run 都是 spin 列時不適用的檢查 id（record_gate／rec_count）。"""
    if v.get("fatal") or v.get("profile") != "new":
        return []
    return [cid for cid, j in v["checks"].items() if j["status"] == "not_applicable"]


def not_evaluated(v):
    """evaluated==0 的檢查 id（沒有資料可驗＝未評估，不得被讀成通過）。"""
    if v.get("fatal") or v.get("profile") != "new":
        return []
    return [cid for cid, j in v["checks"].items() if j["status"] == "not_evaluated"]


def banner_md(v, max_items=8):
    """banner_html 的 markdown 版（run-summary.md 用）。"""
    return _banner_md_core(v, max_items) + stakes_md(v) + yellow_md(v)


def _banner_md_core(v, max_items):
    if v["fatal"]:
        return [f"- **[警示] games.jsonl 格式驗證失敗（致命，不算全綠）**：{v['fatal']}"]
    L = []
    if v["error_count"]:
        items = [(c, e) for c, e in _flat_problems(v) if e["severity"] == "error"][:max_items]
        L.append(f"- **[警示] games.jsonl 格式驗證：{v['error_count']} 項錯誤（不算全綠）**")
        L += [f"  - [{c}] 行 {e['line']} idx={e['idx']}：{e['msg']}" for c, e in items]
        if v["error_count"] > len(items):
            L.append(f"  - 顯示 {len(items)}/{v['error_count']} 項")
    elif v["warning_count"]:
        L.append(f"- [提醒] 格式驗證通過，但有 {v['warning_count']} 項警告")
    L += [f"- [提醒] {m}" for m in unverified_notes(v)]
    oi = override_idxs(v)
    if oi:
        L.append(f"- [提醒] {_OVERRIDE_TXT}：{'、'.join('idx ' + str(i) for i in oi)}（請人工確認確實是電子款）")
    na = not_applicable(v)
    if na:
        L.append(f"- [提醒] 本 run 無真人／捕魚／other 列：{'、'.join(na)} 不適用（不等於未評估，不影響全綠）")
    ne = not_evaluated(v)
    if ne:
        L.append(f"- [提醒] 未評估的檢查（沒有可驗資料，不等於通過、不影響全綠）：{'、'.join(ne)}")
    return L


def main():
    ap = argparse.ArgumentParser(description="games.jsonl 格式驗證器")
    ap.add_argument("report_dir")
    ap.add_argument("--json", action="store_true", help="只輸出 JSON（預設：JSON 後接人讀摘要）")
    a = ap.parse_args()
    v = validate(a.report_dir)
    print(json.dumps(v, ensure_ascii=False))
    if not a.json:
        print(render_text(v))
    sys.exit(v["rc"])


if __name__ == "__main__":
    main()
