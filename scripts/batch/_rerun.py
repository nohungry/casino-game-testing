"""_rerun.py — 「一款可自動重跑嗎」的唯一述詞（make_batch 與 append_batch 共用，兩邊不得各寫一份列舉式判斷）。

定義：一列「可重跑」⇔ status 屬白名單（LOAD_FAIL、BET_NOT_PLACED）且該列所有下注相關欄位都落在「沒下注」的值。
任一欄是已下注值、未知（null／缺／型別錯，除非該 status 明定允許）→ 不可重跑，並回傳是哪一欄、哪個值。
一款可重跑＝它的每一列都可重跑（再加 make_batch 的重試上限，那是次數問題不是證據問題）。

欄位與「沒下注值」：
  bet_debited       BET_NOT_PLACED 必須 False；LOAD_FAIL 允許 False 或 null／缺（未進場量不到）；true、字串等一律不可
  bet_record_seen   同上
  betid             必須空（null／缺、[]、""）
  rec_count_before／after  皆有值時須 after ≤ before；只要有值就必須是數字；缺一邊可接受（bet_record_seen=False 已是正面證據）
  immediate_bal     有值時：比 before_bal 低超過 0.01 即視為已扣款；before_bal 缺而 immediate 有值＝未知，不可重跑
  before_bal／after_bal  有值時須是數字（兩種 status 都查型別）；BET_NOT_PLACED 皆有值時須相等（容差 0.01）；LOAD_FAIL 不看 delta／餘額差
  spin_time         只對 LOAD_FAIL：非空代表到過 SPIN 步驟，不可重跑
BET_NOT_PLACED 另需 run-meta schema_version==2（舊資料語意不保證兩欄皆有觀測）。
"""
RERUN_SAFE_STATUSES = frozenset({"LOAD_FAIL", "BET_NOT_PLACED"})
TOL = 0.01
_MISSING = object()


def _isnum(x):
    return isinstance(x, (int, float)) and not isinstance(x, bool) and x == x and x not in (float("inf"), float("-inf"))


def _empty_betid(b):
    return b is None or b == "" or (isinstance(b, list) and all(x is None or x == "" for x in b))


def rerun_problem(row, status, schema2=True):
    """回傳 None（這一列可重跑）或 (欄位, 值, 說明文字)。status 為白名單以外的值 → ('status', …)。"""
    st = status.strip() if isinstance(status, str) else status
    if st not in RERUN_SAFE_STATUSES:
        return ("status", st, "status 不在白名單")
    bnp = st == "BET_NOT_PLACED"
    if bnp and not schema2:
        return ("run-meta", None, "舊資料（run-meta 的 schema_version 不是 2 或缺）BET_NOT_PLACED 不保證兩欄皆有觀測")

    def bad(f, v, why):
        return (f, v, f"{st} 但 {f}={v!r}（{why}）")

    for f in ("bet_debited", "bet_record_seen"):
        v = row.get(f)
        if v is False:
            continue
        if v is None and not bnp:
            continue
        if v is True:
            return bad(f, v, "已有下注成立證據")
        return bad(f, v, "BET_NOT_PLACED 須皆 false（正面證據沒下注）" if bnp else "只允許 false 或 null")
    if not _empty_betid(row.get("betid")):
        return bad("betid", row.get("betid"), "有注單號")
    rb, ra = row.get("rec_count_before"), row.get("rec_count_after")
    for f, v in (("rec_count_before", rb), ("rec_count_after", ra)):
        if v is not None and not _isnum(v):
            return bad(f, v, "型別錯，不是數字")
    if rb is not None and ra is not None and ra > rb:
        return bad("rec_count_after", ra, f"紀錄筆數增加（{rb:g}→{ra:g}）")
    imm, bef = row.get("immediate_bal"), row.get("before_bal")
    if imm is not None:
        if not _isnum(imm):
            return bad("immediate_bal", imm, "型別錯，不是數字")
        if not _isnum(bef):
            return bad("immediate_bal", imm, "before_bal 缺或型別錯，無法判斷是否已扣款")
        if imm < bef - TOL:
            return bad("immediate_bal", imm, f"比 before_bal={bef:g} 低，結算前已扣款")
    aft = row.get("after_bal")
    for f, v in (("before_bal", bef), ("after_bal", aft)):
        if v is not None and not _isnum(v):
            return bad(f, v, "型別錯，不是數字")
    if bnp:
        if bef is not None and aft is not None and abs(aft - bef) > TOL:
            return bad("after_bal", aft, f"與 before_bal={bef:g} 不同，餘額有變動")
    else:
        sp = row.get("spin_time")
        if sp is not None and not (isinstance(sp, str) and not sp.strip()):
            return bad("spin_time", sp, "有 spin_time，代表到過 SPIN 步驟")
    return None
