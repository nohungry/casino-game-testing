"""_rerun.py — 「這一列上有沒有下注跡象」的參考標記（make_batch 與 append_batch 共用，兩邊不得各寫一份判斷）。

🔴 這是參考標記，不是資金閘門。自動重跑由 make_batch 依帳本執行（條件見其檔頭），--rerun 只能由使用者指定款號，AI 編排層不得自行帶 --rerun。
標記只回答「列上（結果檔這一列）有沒有看到下注跡象」，回不了「這款到底有沒有下注」：歷史腳本的 bet=0、rounds_attempted=1、
rounds_count 常由 status 推出或寫死，值本身不帶資訊；列上沒有跡象不等於沒下注（runner 實際下了注卻只回一列乾淨的 LOAD_FAIL，
任何工具都看不出來）。輸出用字固定為「列上未見下注跡象（僅供參考）」／「列上有下注跡象或無法判斷：<鍵>」。

標記規則（預設拒絕）：status 屬 LOAD_FAIL、BET_NOT_PLACED，且該列**所有非空（非 null／""／[]／{}）的鍵都在該狀態的允許集合內**，
且每個允許鍵的值符合「沒看到下注」。允許集合外的鍵只要非空就是「有跡象或無法判斷」，並回傳鍵名——沒看過的欄位不放行。
別名與正名同時有值且不一致、verdict 非空且不等於 status，一律不給「未見跡象」。

允許集合（兩種 status 共通：身分、說明、載入失敗描述與診斷，不含任何餘額／下注／注單資訊）：
  idx id run_idx list_idx code(img) name(game) list_name lobby_name gid game_id game_type status(verdict)
  note error error_code error_message error_msg err fail_stage http_status
  vendor brand category tier gamePlatformId nth retest_of rerun_of rerun_note
  started_at ended_at ts ts_utc launch_ms ready_s oops_count
  splash_clicks splash_present splash_evidence engine_gen engine_detail ui_class_system screenshots
  stuck_recovered（須為 false）、rounds／rounds_attempted／rounds_count／win_is_estimate（須為 0／false）
  （before_read_time、after_read_time、retries 不在集合內：它們常是下注之後才寫入的欄位）
LOAD_FAIL 另外：bet_debited／bet_record_seen 只允許 false 或 null；bet 只允許 0 或 null。
  其餘（before／after／immediate_bal 與別名、win、delta、est_win、win_equals_bet、rec_count_*、spin_time(bet_time)、任何注單號）非空 → 有跡象。
BET_NOT_PLACED 另外：bet_debited、bet_record_seen 必須存在且都為 false；before_bal、after_bal、immediate_bal 三個讀值都必須有值
  （缺任何一個＝缺席不是證據，標有跡象或無法判斷，append 會降級 BET_UNCONFIRMED）且 before=after、immediate=before（容差 0.01）；rec_count_before／after
  皆有值時須相等；bet 任意數字；spin_time 允許（BET_NOT_PLACED 本來就是點過下注卻沒扣款）；delta 只允許 0；
  win、est_win、win_equals_bet、任何注單號必須空。
BET_NOT_PLACED 另需 run-meta schema_version==2（舊資料語意不保證兩欄皆有觀測）。
注意：自動重跑只限 LOAD_FAIL；BET_NOT_PLACED 是點過下注後才判、扣款可能延後，標記只用於狀態誠實性與顯示，make_batch 不據以自動重跑。
append 落檔 rerun_marker（no_trace／trace_or_unknown）：本述詞看到 trace_or_unknown 一律回有跡象，落檔標記不得被覆蓋成未見。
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
     "ts_utc", "game_name", "rerun_marker", "launch_ms", "ready_s", "oops_count", "splash_clicks",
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
    """回傳 None（列上未見下注跡象）或 (鍵名, 值, 說明文字)。"""
    st = status.strip() if isinstance(status, str) else status
    if st not in RERUN_SAFE_STATUSES:
        return ("status", st, "status 不在參考範圍")
    bnp = st == "BET_NOT_PLACED"
    if bnp and not schema2:
        return ("run-meta", None, "舊資料（run-meta 的 schema_version 不是 2 或缺），BET_NOT_PLACED 不保證兩欄皆有觀測，無法判斷")

    def bad(k, v, why):
        return (k, v, f"{k}={v!r}（{why}）")

    rm = row.get("rerun_marker")                    # append 落檔的當下標記：只能把結論往「有跡象」推，不能被覆蓋成「未見」
    if rm is not None and rm != "no_trace":
        return bad("rerun_marker", rm, "append 當下已判定列上有下注跡象或無法判斷")
    for canon, aliases in ALIAS.items():            # 別名與正名同時有值且不一致 → 不給「未見跡象」
        for al in aliases:
            cv = st if canon == "status" else row.get(canon)
            av = row.get(al)
            if not _empty(cv) and not _empty(av) and cv != av:
                return bad(al, av, f"與 {canon}={cv!r} 不一致")
    allowed = allowed_keys(st)
    for k, v in row.items():
        if _empty(v):
            continue
        if k in TRACE_KEYS:
            return bad(k, v, "有注單號／局號")
        if k not in allowed:
            return bad(k, v, "不在允許鍵集合內，可能是下注跡象或沒看過的欄位")
    for k in sorted(ZERO_KEYS):
        v = row.get(k)
        if v is None:
            continue
        if k == "stuck_recovered":
            if v is not False:
                return bad(k, v, "卡住重開過，可能已下注")
        elif v is not False and not (_isnum(v) and v == 0):
            return bad(k, v, "應為 0／false")
    if not bnp:
        bv = row.get("bet")
        if bv is not None and not (_isnum(bv) and bv == 0):
            return bad("bet", bv, "LOAD_FAIL 的 bet 只允許 0 或 null")
    for k in sorted(FLAG_KEYS):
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
    for k, v in (("before_bal", bef), ("after_bal", aft), ("immediate_bal", row.get("immediate_bal"))):
        if v is None:
            return bad(k, v, "BET_NOT_PLACED 缺這個餘額讀值：缺席不是證據")
    for k, v in ((kb, bef), (ka, aft)):
        if v is not None and not _isnum(v):
            return bad(k, v, "型別錯，不是數字")
    if bef is not None and aft is not None and abs(aft - bef) > TOL:
        return bad(ka, aft, f"與 before={bef:g} 不同，餘額有變動")
    if bef is None and aft is not None:
        return bad(ka, aft, "before_bal 缺，單看 after 無法判斷餘額有沒有變動")
    imm = row.get("immediate_bal")
    if imm is not None:
        if bef is None:
            return bad("immediate_bal", imm, "before_bal 缺，無法判斷是否已扣款")
        if abs(imm - bef) > TOL:
            return bad("immediate_bal", imm, f"與 before={bef:g} 不同（結算前餘額有變動）")
    rb, ra = row.get("rec_count_before"), row.get("rec_count_after")
    if (rb is None) != (ra is None):
        return bad("rec_count_after" if rb is None else "rec_count_before", ra if rb is None else rb,
                   "紀錄筆數只有單邊，無法判斷有沒有增加")
    if rb is not None and ra is not None and ra != rb:
        return bad("rec_count_after", ra, f"紀錄筆數有變動（{rb:g}→{ra:g}）")
    dl = row.get("delta")
    if dl is not None and abs(dl) > TOL:
        return bad("delta", dl, "餘額差非 0")
    return None


NO_TRACE_TEXT = "列上未見下注跡象（僅供參考）"


def reference_marker(rows, schema2=True):
    """一款所有列的參考標記。回傳 (未見跡象?, 文字, 鍵名或 None)。只要有一列有跡象或無法判斷，整款就是有跡象或無法判斷。"""
    for r in rows:
        pr = rerun_problem(r, r.get("status"), schema2)
        if pr and pr[0] == "status":
            return False, "不在參考範圍（只有 LOAD_FAIL、BET_NOT_PLACED 有標記），無法判斷", "status"
        if pr:
            return False, f"列上有下注跡象或無法判斷：{pr[0]}", pr[0]
    return True, NO_TRACE_TEXT, None
