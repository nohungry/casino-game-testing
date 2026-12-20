"""_rerun.py — 「一款可自動重跑嗎」的唯一述詞（make_batch 與 append_batch 共用，兩邊不得各寫一份判斷）。

原則：預設拒絕。可重跑 ⇔ status 屬白名單（LOAD_FAIL、BET_NOT_PLACED）且該列**所有非空（非 null／""／[]／{}）的鍵都在該狀態的
允許集合內**，且每個允許鍵的值符合「沒下注值」。允許集合外的鍵只要非空就不重跑，並回傳鍵名——沒看過的欄位不放行。
一款可重跑＝它的每一列都可重跑（再加 make_batch 的重試上限，那是次數問題不是證據問題）。

允許集合（兩種 status 共通：身分、說明、載入失敗描述與診斷，不含任何餘額／下注／注單資訊）：
  idx id run_idx list_idx code(img) name(game) list_name lobby_name gid game_id game_type status(verdict)
  note error error_code error_message error_msg err fail_stage http_status
  vendor brand category tier gamePlatformId nth retest_of rerun_of rerun_note
  started_at ended_at ts ts_utc before_read_time after_read_time launch_ms ready_s retries oops_count
  splash_clicks splash_present splash_evidence engine_gen engine_detail ui_class_system screenshots
  stuck_recovered（須為 false）、rounds／rounds_count／win_is_estimate（須為 0／false）；
  rounds_attempted 須為 0，或在 rounds_count 明確為 0 時可為任意非負整數（只是嘗試次數，實際輪數是 0）
LOAD_FAIL 另外：bet_debited／bet_record_seen 只允許 false 或 null；bet 只允許 0 或 null（沒進下注步驟時的預設值）。
  其餘（before／after／immediate_bal 與別名、win、delta、
  est_win、win_equals_bet、rec_count_*、spin_time(bet_time)、任何注單號）非空 → 不重跑。
BET_NOT_PLACED 另外：bet_debited、bet_record_seen 必須存在且都為 false；before_bal／after_bal 皆有值時須相等（容差 0.01）；
  immediate_bal 有值時須與 before_bal 相等（兩方向，容差 0.01；before 缺而 immediate 有值＝未知）；rec_count_before／after
  皆有值時須相等；bet 任意數字；spin_time 允許（BET_NOT_PLACED 本來就是點過下注卻沒扣款）；delta 只允許 0；
  win、est_win、win_equals_bet、任何注單號必須空。
BET_NOT_PLACED 另需 run-meta schema_version==2（舊資料語意不保證兩欄皆有觀測）。
注單號鍵＝report_common.ALIAS 的 betid 別名＋bo_betid／bo_betids／round_id／ingame_round_id（TRACE_KEYS）；不自己另列分歧清單。
"""
import os
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(HERE, "..", "..", ".claude", "skills", "qa-report"))
from report_common import ALIAS  # noqa: E402

RERUN_SAFE_STATUSES = frozenset({"LOAD_FAIL", "BET_NOT_PLACED"})
TOL = 0.01

TRACE_KEYS = frozenset(ALIAS["betid"] + ALIAS["round_id"] + ("betid", "round_id", "bo_betid", "bo_betids"))
IDENT_KEYS = frozenset(
    {"idx", "id", "run_idx", "list_idx", "code", "name", "list_name", "lobby_name", "gid", "game_id", "game_type", "status",
     "note", "error", "error_code", "error_message", "error_msg", "err", "fail_stage", "http_status", "vendor", "brand",
     "category", "tier", "gamePlatformId", "nth", "retest_of", "rerun_of", "rerun_note", "started_at", "ended_at", "ts",
     "ts_utc", "before_read_time", "after_read_time", "launch_ms", "ready_s", "retries", "oops_count", "splash_clicks",
     "splash_present", "splash_evidence", "engine_gen", "engine_detail", "ui_class_system", "screenshots"}
    | set(ALIAS["status"]) | set(ALIAS["name"]) | set(ALIAS["code"]))
ZERO_KEYS = frozenset({"rounds", "rounds_attempted", "rounds_count", "win_is_estimate", "stuck_recovered"})
NUM_BNP = frozenset({"before_bal", "after_bal", "immediate_bal", "bet", "delta", "rec_count_before", "rec_count_after"}
                    | set(ALIAS["before_bal"]) | set(ALIAS["after_bal"]) | set(ALIAS["spin_time"]) | {"spin_time"})
FLAG_KEYS = frozenset({"bet_debited", "bet_record_seen"})


def allowed_keys(status):
    """該 status 下「可以非空」的鍵集合（其餘非空即不重跑）。"""
    st = status.strip() if isinstance(status, str) else status
    base = IDENT_KEYS | ZERO_KEYS | FLAG_KEYS
    if st == "LOAD_FAIL":
        return frozenset(base | {"bet"})          # bet 只允許 0／null（沒進到下注步驟時腳本常填的預設值）
    if st == "BET_NOT_PLACED":
        return frozenset(base | NUM_BNP)
    return frozenset(base)


def _isnum(x):
    return isinstance(x, (int, float)) and not isinstance(x, bool) and x == x and x not in (float("inf"), float("-inf"))


def _empty(v):
    return v is None or v == "" or v == [] or v == {} or (isinstance(v, list) and all(_empty(x) for x in v))


def _pick(row, canon):
    """canonical 鍵有值取它，否則取別名鍵的值（回傳 (鍵名, 值)）。"""
    for k in (canon,) + tuple(ALIAS.get(canon, ())):
        if not _empty(row.get(k)):
            return k, row[k]
    return canon, None


def rerun_problem(row, status, schema2=True):
    """回傳 None（這一列可重跑）或 (鍵名, 值, 說明文字)。"""
    st = status.strip() if isinstance(status, str) else status
    if st not in RERUN_SAFE_STATUSES:
        return ("status", st, "status 不在白名單")
    bnp = st == "BET_NOT_PLACED"
    if bnp and not schema2:
        return ("run-meta", None, "舊資料（run-meta 的 schema_version 不是 2 或缺）BET_NOT_PLACED 不保證兩欄皆有觀測")

    def bad(k, v, why):
        return (k, v, f"{st} 但鍵 {k}={v!r}（{why}）")

    allowed = allowed_keys(st)
    for k, v in row.items():
        if _empty(v):
            continue
        if k in TRACE_KEYS:
            return bad(k, v, "有注單號／局號")
        if k not in allowed:
            return bad(k, v, "不在允許鍵集合內，可能是下注跡象或沒看過的欄位")
    for k in ZERO_KEYS:
        v = row.get(k)
        if v is None:
            continue
        if k == "rounds_attempted" and _isnum(v) and v >= 0 and row.get("rounds_count") is not None \
                and _isnum(row["rounds_count"]) and row["rounds_count"] == 0:
            continue          # 「嘗試次數」：實際輪數（rounds_count）有明確記錄為 0 時，attempted 只是嘗試載入的計數
        if k == "stuck_recovered":
            if v is not False:
                return bad(k, v, "卡住重開過，可能已下注")
        elif v is not False and not (_isnum(v) and v == 0):
            return bad(k, v, "應為 0／false")
    if not bnp:
        bv = row.get("bet")
        if bv is not None and not (_isnum(bv) and bv == 0):
            return bad("bet", bv, "LOAD_FAIL 的 bet 只允許 0 或 null")
    for k in FLAG_KEYS:
        v = row.get(k)
        if v is False:
            continue
        if v is None and not bnp:
            continue
        return bad(k, v, "BET_NOT_PLACED 須為 false（正面證據沒下注）" if bnp else "LOAD_FAIL 只允許 false 或 null")
    if not bnp:
        return None
    # --- BET_NOT_PLACED 的數值一致性 ---
    for k in ("before_bal", "after_bal", "immediate_bal", "bet", "delta", "rec_count_before", "rec_count_after"):
        v = row.get(k)
        if v is not None and not _isnum(v):
            return bad(k, v, "型別錯，不是數字")
    kb, bef = _pick(row, "before_bal")
    ka, aft = _pick(row, "after_bal")
    for k, v in ((kb, bef), (ka, aft)):
        if v is not None and not _isnum(v):
            return bad(k, v, "型別錯，不是數字")
    if bef is not None and aft is not None and abs(aft - bef) > TOL:
        return bad(ka, aft, f"與 before={bef:g} 不同，餘額有變動")
    imm = row.get("immediate_bal")
    if imm is not None:
        if bef is None:
            return bad("immediate_bal", imm, "before_bal 缺，無法判斷是否已扣款")
        if abs(imm - bef) > TOL:
            return bad("immediate_bal", imm, f"與 before={bef:g} 不同（結算前餘額有變動）")
    rb, ra = row.get("rec_count_before"), row.get("rec_count_after")
    if rb is not None and ra is not None and ra != rb:
        return bad("rec_count_after", ra, f"紀錄筆數有變動（{rb:g}→{ra:g}）")
    dl = row.get("delta")
    if dl is not None and abs(dl) > TOL:
        return bad("delta", dl, "餘額差非 0")
    return None
