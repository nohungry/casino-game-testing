#!/usr/bin/env python3
"""append_batch.py — 把一批 runner 回傳的 JSON 併進 games.jsonl（結果檔）。

用法：
  python3 scripts/batch/append_batch.py --report-dir <dir> [--results <games.jsonl>] [--gid-prefix <p>] \\
      [--game-type <t>] <batch-result.json | ->

輸入是批次腳本回傳的 JSON 陣列（也接受「被再編碼成字串的 JSON」，瀏覽器工具常這樣回傳）；
每個元素要有哪些欄位見 docs/batch-script-skeleton.md。欄位定義見 docs/games-jsonl-schema.md。
重跑由 make_batch 自動排回（符合條件者）或使用者以 --rerun 指定（AI 編排層不得自行帶 --rerun）；本工具只負責把重跑的結果誠實併進結果檔。
列上有沒有下注跡象的標記（_rerun.py）是參考、不是資金閘門；歷史腳本的 bet=0、rounds_attempted=1 等值不帶資訊。

做的事（全部先驗後寫：任何一項驗證失敗就整批不寫、不建 run-meta、不動結果檔）：
  1. run-meta.json：不存在 → 須帶 --flow-kind spin 才建立 {"schema_version": 2, "flow_kind": "spin"}（不給預設；結果檔已有列但沒有 run-meta 時拒絕，
     避免把舊資料悄悄升成新規則）；已存在但 schema_version 不是 2（含缺欄）→ 報錯退出；flow_kind 缺、或不是 spin（live／fishing／other／非枚舉）→ 報錯退出。
     建議由編排層先用 scripts/init_run_meta.py 寫好 run-meta。
  2. idx＝結果檔既有最大 idx ＋ 1（不是行數＋1），本批依序遞增；list_idx（清單序）每款必填，缺則報錯。
  3. 下注成立證據：bet_debited、bet_record_seen 一律寫入（runner 沒回傳 → null）；不由 betid 或其他欄位推證據。
     status 為 PASS 但兩證據都不是 true → 降級為 BET_UNCONFIRMED，並印出款數與清單（降級要大聲）。
     status 為 BET_NOT_PLACED 但沒有「兩欄皆 false」（含 null／缺／有 true）→ 降級為 BET_UNCONFIRMED（大聲）。
     乾淨 PASS 缺 before_bal／after_bal／bet 任一 → 降級為 BAL_UNREADABLE（大聲；不得靠缺值寫成通過）。
     「列上有沒有下注跡象」是鍵白名單的參考標記（scripts/batch/_rerun.py，與 make_batch 共用；不是資金閘門）：
     BET_NOT_PLACED 有任何允許集合外的非空鍵（含注單號別名）→ 降級 BET_UNCONFIRMED（印鍵名，狀態誠實性）；LOAD_FAIL 同樣有跡象 → 警告（印鍵名）。
     乾淨 PASS 的 before_bal／after_bal／bet 必須是正數；bet_debited=true 卻與 immediate_bal／紀錄筆數矛盾（沒看到餘額下降且紀錄證據
     不成立）→ 降級 BET_UNCONFIRMED（大聲）；bet_record_seen=true 但兩個筆數都有值且沒增加、又沒有撐得住的扣款證據，同樣降級；
     扣款延後但 bet_record_seen 成立且筆數增加則維持。
     runner 自帶重測類 status（PASS_ON_RETEST 等）→ 整批拒收；PASS_ON_RETEST 只由本工具依同款前次產生。
     金額字串：逗號只收嚴格千分位；括號負數、Unicode 負號、K／M 尾綴、小數逗號整批拒收（不猜）。
     非通過類卻有 true 證據或注單號 → 大聲警告（可能已下注；重跑前先查遊戲內紀錄，--rerun 只能由使用者指定），不改狀態。
  4. win 只放觀測值：讀不到 → win=null、win_equals_bet=null，est_win＝after − before + bet（通過類才算；報告會標「推估」）。
  5. 不壓狀態：status 原樣寫入；不在分級表內的未知狀態原樣保留並警告。
  6. 晚入帳校正：本批第一款（或本批內相鄰款）的起手餘額與上一款的結算後餘額差 > 0.001，且兩款都是 PASS →
     只改上一款的 after_bal／delta；上一款的 win 是觀測值就不動，win 為 null 時改 est_win；不另存原值。
     順序：降級在前、校正在後（被降級的款不再參與校正）。
     保護：下一款起手餘額 ≤0 或讀不到（常是還沒載入）→ 不校正並警告；差額為負（少錢方向）仍校正，但印 🔴 紅字；
     校正到既有最後一列（跨批界）另列一行標明。
     🔴 已知風險：少錢也會被當成上一款輸局（after_bal 被改低、est_win 被吸收）。win 為觀測值時驗證器 arith_settle 會黃色提醒；
     win 為 null 時差額由 est_win 吸收、arith_settle 恆略過，只能靠後台對帳發現。
  7. 重試列：同款（list_idx）已有列時，本列即重試。上一次是非通過類且本列不是乾淨 PASS → 寫 retest_of（指向該款上一次的 idx），
     status 照觀測寫；觀測為乾淨 PASS 時改寫為 PASS_ON_RETEST（schema 規定帶 retest_of 的列不得是乾淨 PASS）並印出說明。
     證據不足而被降級的列不算乾淨 PASS，照降級後的 status 寫。上一次已是通過類 → 不寫 retest_of、警告。
     PASS_ON_RETEST 與 PASS 一樣參與晚入帳校正。
  8. 防線（整批拒收、退出 2、不寫任何東西）：rounds 或 round 存在且不是 1（本工具不支援同款多輪、一款一輪一列；
     同 list_idx 再出現一列一律視為重試，不是下一輪；見 docs/batch-script-skeleton.md）；新列與既有同款列 spin_time 相同或 betid 有交集（重複 append）；
     既有列 idx 不是整數（含缺）。spin_time 空字串／空白一律視同 null。所有拒收訊息都提醒：本批的款可能已下注，
     修正輸入後重新 append，不要重跑 make_batch。
     已知盲區：spin_time 與 betid 都是空的批次若被重複 append，偵測不到，會多出重試列並吃掉重試額度。
適用範圍：電子、一款一輪、有餘額可驗；真人、捕魚、other 以遊戲內／平台紀錄為閘門，不適用（餘額與 delta 規則不同）：
  run-meta 的 flow_kind 不是 spin，或批次內任一列的 flow_kind 不是 spin（含 spin 批次混入一列 live），一律整批拒收（退出 2、不建 run-meta、不動結果檔）。
  抽測投注額（run-meta 的 stake_mode 是 sample）時一款遊戲下好幾注、一注記一列，也不適用，同樣整批拒收；有寫 stake_mode 就只收 lowest；沒寫照收（自動建 run-meta 時也不代填），寫完在 stderr 提醒補寫。
  runner 有回傳而命令列沒給的 gid、game_type 原樣保留；命令列給了則以命令列為準。
  截圖（只警告、照常寫入、不改退出碼）：寫入當下用與驗證器同一份 resolve_shots 逐列檢查；本批某列的檔名已被檔內同款舊列
     使用也警告（重跑可能覆蓋了上一次的圖）。
  9. 寫檔用暫存檔＋rename（校正會改寫既有最後一列，半途失敗不得留下半份檔）。
退出碼：0 成功；2 輸入或前置條件錯誤（沒寫任何東西）。
"""
import argparse
import json
import os
import re
import shlex
import sys
import tempfile

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(HERE, "..", "..", ".claude", "skills", "qa-report"))
sys.path.insert(0, HERE)
from _rerun import rerun_problem  # noqa: E402
from report_common import (CLEAN_PASS, RETEST_STATUSES, SHOT_EXTS, SHOT_STATE_TEXT, UNKNOWN, classify_status,  # noqa: E402
                           is_passing_family, lkey, load_jsonl_ex, resolve_shots, shot_listing)

SCHEMA_VERSION = 2
FLOW_KINDS = ("spin", "live", "fishing", "other")
LATE_OK = ("PASS", "PASS_ON_RETEST")   # 晚入帳校正只認這兩種（重測後通過是已結算的乾淨回合）
# 截圖警告的共同結尾：不得引導人拿別的圖頂替
SHOT_FIX_RULE = "只能補列當時已存下的圖；當時沒存就維持不通過，不得拿別款、別列或事後重截的圖頂替"
LATE_TOL = 0.001          # 晚入帳校正的差額門檻（沿用舊工具）
EQ_TOL = 0.01             # win_equals_bet 的容差（與驗證器一致）

# runner 回傳裡「本工具有消費或會改寫」的鍵；其餘鍵原樣帶進該列（不硬編任何站台／供應商欄名）
CONSUMED = {
    "idx", "id", "list_idx", "code", "status", "note", "name", "game_name", "list_name",
    "before_bal", "immediate_bal", "after_bal", "bet", "win", "delta", "est_win", "win_equals_bet",
    "bet_debited", "bet_record_seen", "rec_count_before", "rec_count_after", "betid", "spin_time",
    "nth", "rounds", "round", "gid", "game_type", "retest_of", "rerun_marker",
}


_AMOUNT_RE = re.compile(r"^\s*([+-])?\s*[^\d+\-.]*\s*(\d[\d,]*(?:\.\d+)?|\.\d+)\s*[^\d]*$")


class BatchError(Exception):
    pass


def _empty_betid(b):
    return b is None or b == "" or (isinstance(b, list) and all(x in (None, "") for x in b))


def _debit_refuted(row):
    """bet_debited=true 卻被原始欄位反駁：immediate_bal 與 before_bal 皆有值、immediate 沒比 before 低（容差內）。"""
    imm, bef = row.get("immediate_bal"), row.get("before_bal")
    return row.get("bet_debited") is True and imm is not None and bef is not None and imm >= bef - EQ_TOL


def _record_holds(row):
    """bet_record_seen 成立：true，且若兩個筆數都有值則必須增加（沒有筆數＝無法反駁，維持成立）。"""
    if row.get("bet_record_seen") is not True:
        return False
    rb, ra = row.get("rec_count_before"), row.get("rec_count_after")
    if isinstance(rb, (int, float)) and isinstance(ra, (int, float)) and not isinstance(rb, bool) and not isinstance(ra, bool):
        return ra > rb
    return True


def _betid_set(b):
    if b is None:
        return set()
    xs = b if isinstance(b, list) else [b]
    return {str(x).strip() for x in xs if x not in (None, "") and str(x).strip()}


def to_num(x, field, where):
    """數字或帶幣別／千分位的字串 → float；None 與空字串 → None（不填 0）；其他 → BatchError。"""
    if x is None:
        return None
    if isinstance(x, bool):
        raise BatchError(f"{where}：{field} 是布林 {x!r}，不是金額")
    if isinstance(x, (int, float)):
        if x != x or x in (float("inf"), float("-inf")):
            raise BatchError(f"{where}：{field} 不是有限數字（{x!r}）")
        return float(x)
    if isinstance(x, str):
        s = x.strip()
        if s == "":
            return None
        # 容許前後的幣別符號／文字與千分位逗號（如 "$1,234.50"、"-2.50"、"1,000 USD"）；符號可在幣別前
        # 不猜的格式：括號負數、Unicode 負號／破折號、K／M／B 尾綴一律拒收
        if re.search(r"[()（）−–—﹣－]", s) or re.search(r"\d\s*[kKmMbB]\b", s):
            raise BatchError(f"{where}：{field} 的金額格式不收（括號負數、Unicode 負號、K／M 尾綴等，不猜）：{x!r}")
        m = _AMOUNT_RE.match(s)
        if m:
            digits = m.group(2)
            if "," in digits and not re.fullmatch(r"\d{1,3}(,\d{3})+(\.\d+)?", digits):
                raise BatchError(f"{where}：{field} 的逗號只接受嚴格千分位（如 1,234.50）；小數逗號等不猜：{x!r}")
            return float(((m.group(1) or "") + digits).replace(",", ""))
    raise BatchError(f"{where}：{field} 無法解析成數字（{x!r}）")


def tri(x, field, where):
    if x is None or isinstance(x, bool):
        return x
    raise BatchError(f"{where}：{field} 必須是 true／false／null（收到 {x!r}）；字串或數字會被當成「有值」")


def read_batch(path):
    raw = sys.stdin.read() if path == "-" else open(path, encoding="utf-8").read()
    raw = raw.strip()
    if not raw:
        raise BatchError("批次結果是空的")
    try:
        data = json.loads(raw)
        if isinstance(data, str):
            data = json.loads(data)
    except json.JSONDecodeError as e:
        raise BatchError(f"批次結果不是合法 JSON：{e}")
    if isinstance(data, dict):
        raise BatchError(f"批次回傳不是陣列（可能是 runner 整批失敗的錯誤物件）：{str(data)[:200]}")
    if not isinstance(data, list) or not data:
        raise BatchError("批次回傳必須是非空 JSON 陣列")
    for i, r in enumerate(data):
        if not isinstance(r, dict):
            raise BatchError(f"第 {i + 1} 項不是 JSON object")
    return data


def check_meta(report_dir, existing_rows, flow_kind_arg=None):
    """回傳要不要建立 run-meta。已存在但版本不符、flow_kind 缺／不是 spin → BatchError。
    本工具只服務 spin：flow_kind 是 live／fishing／other（或非枚舉）一律拒收；要自動建 run-meta 時必須由 --flow-kind 明確給（不給預設）。"""
    if flow_kind_arg is not None and flow_kind_arg not in FLOW_KINDS:
        raise BatchError(f"--flow-kind {flow_kind_arg!r} 不在枚舉內（{'／'.join(FLOW_KINDS)}）")
    if flow_kind_arg is not None and flow_kind_arg != "spin":
        raise BatchError(f"--flow-kind={flow_kind_arg}：本工具只處理 spin（電子、一款一輪、有餘額可驗）；真人／捕魚／other 以注單紀錄為閘門，"
                         f"不適用本工具的 round=1／est_win／晚入帳校正規則；整批不寫入。")
    mp = os.path.join(report_dir, "run-meta.json")
    if not os.path.exists(mp):
        if existing_rows:
            raise BatchError(f"{report_dir} 沒有 run-meta.json，但結果檔已有 {len(existing_rows)} 列：這是舊資料（不支援），"
                             f"本工具不會替它補 schema_version（會讓舊列被改用新規則檢查）。"
                             f"請開新的 run 目錄重跑。")
        if flow_kind_arg is None:
            raise BatchError("要自動建立 run-meta.json 但沒有 --flow-kind：型態必填、不給預設（本工具只接受 --flow-kind spin）；"
                             "建議由編排層先用 scripts/init_run_meta.py 寫好 run-meta。")
        return True
    try:
        with open(mp, encoding="utf-8") as f:
            meta = json.load(f)
    except Exception as e:  # noqa: BLE001
        raise BatchError(f"run-meta.json 存在但無法解析（{e}）；不覆蓋，請先修復")
    if not isinstance(meta, dict):
        raise BatchError("run-meta.json 頂層不是 JSON object")
    v = meta.get("schema_version")
    if type(v) is not int or v != SCHEMA_VERSION:       # 2.0／True 不是整數 2：放行會寫進必定致命的目錄
        raise BatchError(f"run-meta.json 的 schema_version 是 {v!r}（缺欄視同不符），本工具只寫 schema_version={SCHEMA_VERSION} 的格式；"
                         f"不覆蓋、不寫入。")
    if "flow_kind" not in meta:
        raise BatchError("run-meta.json 缺 flow_kind：新 run 的型態必填、不給預設、不推定；請由編排層用 scripts/init_run_meta.py 寫入後再 append；不覆蓋、不寫入。")
    if meta["flow_kind"] != "spin":
        raise BatchError(f"run-meta.json 的 flow_kind={meta['flow_kind']!r}：本工具只處理 spin（電子、一款一輪、有餘額可驗）；"
                         f"真人／捕魚／other 以注單紀錄為閘門，不適用本工具的 round=1／est_win／晚入帳校正規則；整批不寫入。")
    if meta.get("stake_mode", "lowest") != "lowest":
        raise BatchError(f"run-meta.json 的 stake_mode={meta['stake_mode']!r}，本工具只收 lowest（一款遊戲下一注、記一列）；"
                         "抽測投注額時由 game-batch-runner 逐注下、一注記一列；整批不寫入。")
    if flow_kind_arg is not None and flow_kind_arg != meta["flow_kind"]:
        raise BatchError(f"--flow-kind={flow_kind_arg} 與 run-meta.json 的 flow_kind={meta['flow_kind']!r} 不同；不覆蓋、不寫入。")
    return False


def warn_no_stake_mode(report_dir):
    """run-meta 沒寫 stake_mode 照收，只在 stderr 提醒（不代填）：沒寫的 run 報告不算全綠。"""
    with open(os.path.join(report_dir, "run-meta.json"), encoding="utf-8") as f:
        if "stake_mode" in json.load(f):
            return
    print(f"⚠ run-meta.json 沒有寫 stake_mode：本工具照收（只下最低注），但沒補寫的話報告不算全綠（抽測上線前的舊測試除外）。補寫："
          f"python3 scripts/init_run_meta.py --report-dir {shlex.quote(report_dir)} --flow-kind spin "
          "--extra '{\"stake_mode\": \"lowest\"}'", file=sys.stderr)


def build_row(r, i, idx, gid_prefix, game_type, warnings):
    where = f"第 {i + 1} 項"
    k = lkey(r.get("list_idx"))
    if k is None:
        raise BatchError(f"{where}：缺整數 list_idx（清單序，必填；runner 要把清單項的 idx 回傳成 list_idx）")
    where = f"第 {i + 1} 項(list_idx={k})"
    for rk in ("rounds", "round"):
        v = r.get(rk)
        if v is not None and (isinstance(v, bool) or not isinstance(v, (int, float)) or v != 1):
            raise BatchError(f"{where}：{rk}={v!r}。本工具一輪一列（一款一輪、一輪回傳一列），不支援同款多輪、也不收多輪合併列；"
                             f"同 list_idx 再出現一列一律視為重試（不是下一輪）；整批不寫入。")
    if r.get("retest_of") is not None:
        warnings.append(f"{where}：runner 回傳了 retest_of，已忽略（由本工具依同款上一次的 idx 決定）")
    if "flow_kind" in r and r["flow_kind"] != "spin":
        raise BatchError(f"{where}：列上 flow_kind={r['flow_kind']!r}：本工具只處理 spin；真人／捕魚／other（或非枚舉值）整批拒收、不寫入。"
                         f"替補款若實為電子，請回傳 flow_kind=spin。")
    status = r.get("status")
    if not isinstance(status, str) or not status.strip():
        raise BatchError(f"{where}：缺 status")
    status = status.strip()
    if status in RETEST_STATUSES:
        raise BatchError(f"{where}：runner 回傳了重測類 status {status}；重測類只由 append 依同款前次產生（PASS_ON_RETEST），"
                         f"runner 不得自帶。請回傳觀測到的狀態（乾淨通過就回 PASS）；整批不寫入。")
    before = to_num(r.get("before_bal"), "before_bal", where)
    imm = to_num(r.get("immediate_bal"), "immediate_bal", where)
    after = to_num(r.get("after_bal"), "after_bal", where)
    bet = to_num(r.get("bet"), "bet", where)
    win = to_num(r.get("win"), "win", where)
    if r.get("est_win") is not None:
        warnings.append(f"{where}：runner 回傳了 est_win，已忽略（est_win 由本工具依 after−before+bet 算，且只在 win 為 null 時填）")
    deb = tri(r.get("bet_debited"), "bet_debited", where)
    rec = tri(r.get("bet_record_seen"), "bet_record_seen", where)
    delta = to_num(r.get("delta"), "delta", where)
    if delta is None and before is not None and after is not None:
        delta = round(after - before, 2)
    betid = r.get("betid")
    if betid is not None and not isinstance(betid, list):
        betid = [betid]
    row = {
        "idx": idx, "list_idx": k, "id": f"g{idx:03d}",
        "code": r.get("code"),
        "name": r.get("game_name") or r.get("name") or r.get("list_name"),
        "nth": r.get("nth", 0),
        "status": status,
    }
    if gid_prefix and r.get("code") is not None:
        row["gid"] = f"{gid_prefix}{r['code']}"
    elif r.get("gid") is not None:
        row["gid"] = r["gid"]
    if game_type:
        row["game_type"] = game_type
    elif r.get("game_type") is not None:
        row["game_type"] = r["game_type"]
    if r.get("list_name") and r.get("list_name") != row["name"]:
        row["lobby_name"] = r["list_name"]
    row.update({"before_bal": before, "immediate_bal": imm, "after_bal": after, "delta": delta,
                "bet": bet, "win": win})
    row["bet_debited"] = deb
    row["bet_record_seen"] = rec
    if r.get("rec_count_before") is not None: row["rec_count_before"] = r["rec_count_before"]
    if r.get("rec_count_after") is not None: row["rec_count_after"] = r["rec_count_after"]
    row["betid"] = betid
    stv = r.get("spin_time")
    row["spin_time"] = None if (isinstance(stv, str) and not stv.strip()) else stv
    for key, val in r.items():
        if key not in CONSUMED and key not in row:
            row[key] = val
    row["_runner_note"] = (r.get("note") or "").strip()
    row["_raw"] = {k: v for k, v in r.items() if k != "rerun_marker"}      # runner 自帶的 rerun_marker 一律丟棄，不參與判斷
    if r.get("rerun_marker") is not None:
        warnings.append(f"{where}：runner 回傳了 rerun_marker，已忽略（落檔標記只由本工具對 LOAD_FAIL／BET_NOT_PLACED 列寫入）")
    return row


def _view(row):
    """給共用述詞看的列：去掉本工具的暫存鍵。"""
    own = {k: v for k, v in row.items() if k not in ("_runner_note", "_raw")}
    return {**row.get("_raw", {}), **own}      # runner 原始鍵（含本工具會丟掉的 rounds／est_win 等）也要被述詞看到


def _shot_reason(name, state):
    """截圖不合格的原因文字（判定是 resolve_shots 的 state，這裡只把 bad_name 說細一點）。"""
    if state == "bad_name":
        if "/" in name or "\\" in name:
            return "檔名不合規則：帶路徑（只收 screenshots/ 下的純檔名）"
        if name == name.strip() and ".." not in name and os.path.splitext(name)[1].lower() not in SHOT_EXTS:
            return "檔名不合規則：副檔名須為 png／jpg／jpeg"
    return SHOT_STATE_TEXT[state]


def check_shots(row, report_dir, listing, warnings):
    """寫入當下逐列檢查截圖（與驗證器同一份 resolve_shots）。只警告：款已下注，拒收會讓下注失去紀錄。"""
    where = f"list_idx={row['list_idx']}"
    shots = row.get("screenshots")
    if not (isinstance(shots, list) and shots and all(isinstance(x, str) and x.strip() for x in shots)):
        if isinstance(shots, list) and any(not isinstance(x, str) for x in shots):
            problem = "screenshots 陣列含非字串元素（每個元素都要是檔名字串）"
        else:
            problem = "runner 沒有回傳 screenshots（缺欄位、非陣列、空陣列，或含空字串元素）"
        warnings.append(f"{where}：{problem}；每列至少要列 1 張實際存下的截圖，"
                        f"否則驗證器的截圖證據檢查會擋全綠（已照常寫入；{SHOT_FIX_RULE}）")
    for raw, (name, state) in zip(shots if isinstance(shots, list) else [], resolve_shots(report_dir, row, listing)[1]):
        if state != "ok" and isinstance(raw, str) and raw.strip():      # 非字串／空白元素已由上面那一條講過
            warnings.append(f"{where}：截圖 {name!r} 不合格（{_shot_reason(name, state)}），驗證器會擋全綠、報告不計入通過"
                            f"（已照常寫入；{SHOT_FIX_RULE}）")


def check_reused_shots(existing, new, warnings):
    """本批某列的截圖檔名已被檔內同款舊列使用＝多半是重跑覆蓋了上一次的圖（本工具只服務 spin：一款一輪一列，沒有合法共用）。
    只比同一個 list_idx；不同款共用一張（例如紀錄頁）不在此列。"""
    def names(r):
        v = r.get("screenshots")
        return {x for x in v if isinstance(x, str) and x} if isinstance(v, list) else set()

    used = {}
    for r in existing:
        for n in names(r):
            used.setdefault((lkey(r.get("list_idx")), n), r.get("idx"))
    for row in new:
        for n in sorted(names(row)):
            prev = used.get((row["list_idx"], n))
            if prev is not None:
                warnings.append(f"list_idx={row['list_idx']}：截圖檔名 {n!r} 已被同款舊列 idx={prev} 使用；重跑可能已覆蓋上一次的圖，或同一批被重複併入；"
                                f"批次腳本的截圖檔名每次嘗試都要唯一（見 docs/batch-script-skeleton.md）")


def finalize(row, warnings, downgraded, other_downgrades):
    """降級、win／est_win／win_equals_bet、rounds、note。"""
    where = f"list_idx={row['list_idx']}"
    st = row["status"]
    if classify_status(st) == UNKNOWN:
        warnings.append(f"{where}：未知 status {st!r}（不在分級表內），原樣保留；報告會亮紅")
    ev = (row["bet_debited"] is True) or (row["bet_record_seen"] is True)
    extra = ""
    bnp_problem = None
    if st == "BET_NOT_PLACED":
        pr = rerun_problem(_view(row), st)       # 與 make_batch 共用的唯一述詞：列上有下注跡象或無法判斷就不得標 BET_NOT_PLACED
        if pr:
            bnp_problem = f"列上有下注跡象或無法判斷：{pr[2]}"
    if bnp_problem:
        extra = f"append 降級：runner 回報 BET_NOT_PLACED，但{bnp_problem}，改標 BET_UNCONFIRMED（下注未確認，不等於未下注）。"
        row["status"] = st = "BET_UNCONFIRMED"
        other_downgrades.append(f"list_idx {row['list_idx']}：BET_NOT_PLACED → BET_UNCONFIRMED（{bnp_problem}）")
    elif st == "PASS" and not ev:
        extra = (f"append 降級：runner 回報 PASS，但 bet_debited={row['bet_debited']!r}、"
                 f"bet_record_seen={row['bet_record_seen']!r}，兩項下注成立證據都沒有觀測到 true，"
                 f"依判準不得 PASS，改標 BET_UNCONFIRMED（下注未確認，不等於未下注）。")
        row["status"] = st = "BET_UNCONFIRMED"
        downgraded.append(row["list_idx"])
    elif st == "PASS" and not ((row["bet_debited"] is True and not _debit_refuted(row)) or _record_holds(row)):
        # 有旗標為 true，但被原始欄位反駁：扣款被 immediate_bal 反駁，紀錄被筆數沒增加反駁，且沒有另一項撐得住
        why = []
        if row["bet_debited"] is True:
            why.append(f"bet_debited=true 但 immediate_bal={row['immediate_bal']:g} 沒有比 before_bal={row['before_bal']:g} 低（沒看到扣款）")
        if row["bet_record_seen"] is True:
            why.append("bet_record_seen=true 但紀錄筆數沒有增加")
        extra = (f"append 降級：runner 回報 PASS，但{'；'.join(why)}，沒有任何一項下注成立證據撐得住，改標 BET_UNCONFIRMED。")
        row["status"] = st = "BET_UNCONFIRMED"
        other_downgrades.append(f"list_idx {row['list_idx']}：PASS → BET_UNCONFIRMED（{'；'.join(why)}）")
    elif st == "PASS":
        miss = [f for f in ("before_bal", "after_bal", "bet") if row[f] is None]
        if row["before_bal"] is not None and row["before_bal"] <= 0:
            miss.append(f"before_bal={row['before_bal']:g}（≤0，多半是餘額還沒載入）")
        if row["after_bal"] is not None and row["after_bal"] <= 0:
            miss.append(f"after_bal={row['after_bal']:g}（≤0）")
        if row["bet"] is not None and row["bet"] <= 0:
            miss.append(f"bet={row['bet']:g}（≤0）")
        if miss:
            extra = (f"append 降級：runner 回報 PASS，但 {'、'.join(miss)} 沒有可用的觀測值，無法驗算 after = before − bet + win，"
                     f"依判準不得 PASS，改標 BAL_UNREADABLE。")
            row["status"] = st = "BAL_UNREADABLE"
            other_downgrades.append(f"list_idx {row['list_idx']}：PASS → BAL_UNREADABLE（{'、'.join(miss)}）")
    if is_passing_family(st) and not ev:
        warnings.append(f"{where}：通過類 status {st} 兩項下注成立證據都不是 true（本工具只降級 PASS，不改其他狀態；"
                        f"驗證器會報錯）")
    passing = is_passing_family(st)
    if not passing and (ev or not _empty_betid(row.get("betid"))):
        warnings.append(f"{where}：非通過類 status {st} 卻有下注成立證據或注單號（bet_debited={row['bet_debited']!r}、"
                        f"bet_record_seen={row['bet_record_seen']!r}、betid={row.get('betid')!r}），可能已下注；"
                        f"重跑前先查遊戲內投注紀錄／後台，不要直接重跑")
    if st in ("LOAD_FAIL", "BET_NOT_PLACED"):
        pr = rerun_problem(_view(row), st)
        # 落檔標記：append 當下看到的是 runner 原始回傳，落檔的列已丟掉 rounds／est_win 等鍵；make_batch 只看得到落檔的列，
        # 所以把這一刻的結論寫進去，make_batch 不得把「有跡象」覆蓋成「未見」。
        row["rerun_marker"] = "trace_or_unknown" if pr else "no_trace"
    if st == "LOAD_FAIL":
        if pr:
            warnings.append(f"{where}：LOAD_FAIL 列上有下注跡象或無法判斷：{pr[2]}，可能已下注；"
                            f"make_batch 不會自動重跑它；要重跑由使用者以 --rerun 指定，且重跑前先查遊戲內投注紀錄／後台")
    win = row["win"]
    if win is not None and row["bet"] is not None:
        row["win_equals_bet"] = abs(win - row["bet"]) <= EQ_TOL
    else:
        row["win_equals_bet"] = None
    row["est_win"] = None
    if win is None and passing and None not in (row["before_bal"], row["after_bal"], row["bet"]):
        row["est_win"] = round(row["after_bal"] - row["before_bal"] + row["bet"], 2)
    row["rounds"] = 1 if passing else None      # 非通過列：實際嘗試輪數不確定（可能已下注），填 null 不填 0
    row.pop("_raw", None)
    row["note"] = " ".join(x for x in (row.pop("_runner_note"), extra) if x) or build_note(row)


def build_note(row):
    """runner 沒附說明時的通用說明。只陳述觀測到的事實，不假設任何欄位一定存在。
    刻意不寫任何餘額／金額數字：晚入帳校正會改 after_bal／delta，說明裡留著校正前的數字等於另存原值。"""
    st = row["status"]
    if st != "PASS":
        return f"{st}（runner 未附說明）"
    parts = [f"下注成立證據：立即扣款={row['bet_debited']}、紀錄多一筆={row['bet_record_seen']}"]
    if row.get("betid"):
        parts.append("注單 " + "、".join(str(b) for b in row["betid"]))
    if row["win"] is not None:
        parts.append("win 為觀測值")
    elif row.get("est_win") is not None:
        parts.append("win 讀不到，est_win 為推估值")
    else:
        parts.append("win 讀不到，也無法推估")
    return "；".join(parts) + "。"


def late_credit_fix(prev, cur, fixes, warnings):
    """prev／cur 都是 PASS 時，用 cur 的起手餘額校正 prev 的結算後餘額。回傳是否有改。
    保護：cur 起手餘額讀不到或 ≤0（常是遊戲還沒載入）不校正，否則上一款會被改成 0、推估中獎虛增。"""
    if prev.get("status") not in LATE_OK or cur.get("status") not in LATE_OK:
        return False
    a, b = prev.get("after_bal"), cur.get("before_bal")
    if a is None:
        return False
    if b is None or b <= 0:
        if b is None or abs(a - b) > LATE_TOL:
            warnings.append(f"idx={prev['idx']}：下一款（idx={cur.get('idx')}）起手餘額讀不到或 ≤0"
                            f"（常是遊戲還沒載入），不校正上一款的結算後餘額；若上一款有晚入帳，請以後台對帳確認")
        return False
    if abs(a - b) <= LATE_TOL:
        return False
    old = a
    prev["after_bal"] = b
    if prev.get("before_bal") is not None:
        prev["delta"] = round(b - prev["before_bal"], 2)
    if prev.get("win") is None and prev.get("bet") is not None and prev.get("delta") is not None:
        prev["est_win"] = round(prev["delta"] + prev["bet"], 2)
        warnings.append(f"idx={prev['idx']}：win 為 null，校正差額已由 est_win 吸收；驗證器 arith_settle 對 win 為 null／推估列恆略過，"
                        f"這類校正只能靠後台對帳發現")
    elif prev.get("win") is not None:
        warnings.append(f"idx={prev['idx']}：win 是觀測值、校正時不動，校正後 after_bal 與 before−bet+win 可能對不上；"
                        f"驗證器 arith_settle 會黃色提醒（報告黃色提醒框列 idx），請核對")
    prev["note"] = ((prev.get("note") or "") + " 晚入帳校正：結算後餘額依下一款起手餘額更正（只改 after_bal／delta"
                    + ("／est_win" if prev.get("win") is None else "") + "，不動觀測的 win）。").strip()
    fixes.append((prev["idx"], old, b))
    return True


def check_duplicates(existing, new):
    """新列與既有同款列 spin_time 相同（非 null）或 betid 有交集 → 視為重複 append，拒收。"""
    by = {}
    for r in existing:
        by.setdefault(lkey(r.get("list_idx")), []).append(r)
    hits = []
    for row in new:
        for e in by.get(row["list_idx"], []):
            st_new, st_old = row.get("spin_time"), e.get("spin_time")
            same_time = st_new is not None and st_new == st_old
            shared = _betid_set(row.get("betid")) & _betid_set(e.get("betid"))
            if same_time or shared:
                why = "spin_time 相同" if same_time else f"betid 重疊 {sorted(shared)}"
                hits.append(f"list_idx={row['list_idx']} 與既有 idx={e.get('idx')}（{why}）")
                break
    if hits:
        raise BatchError("疑似重複 append（同一批回傳被併了兩次）：" + "；".join(hits)
                         + "。重複併入會讓同款多出一列、後台對帳多算；確認是同一批就不要再併，確認不是請檢查 spin_time／betid。")


def assign_retest_of(existing, new, warnings, pass_retries):
    """同款已有列＝重試。上一次非通過類：本列非乾淨 PASS → retest_of；乾淨 PASS → 改標 PASS_ON_RETEST＋retest_of。
    runner 自帶重測類 status 已在 build_row 整批拒收；PASS_ON_RETEST 只由這裡產生。"""
    last = {}
    is_new = {id(r) for r in new}
    for r in existing + new:
        k = lkey(r.get("list_idx"))
        if id(r) in is_new and k in last:
            prev = last[k]
            if is_passing_family(prev.get("status")):
                warnings.append(f"list_idx={k}：同款已有通過類列（idx={prev.get('idx')}）卻又新增一列，不寫 retest_of；請確認是不是重複執行")
            elif classify_status(r.get("status")) == CLEAN_PASS:
                # 驗證器規定帶 retest_of 的列不得是乾淨 PASS → 重試成功改標 PASS_ON_RETEST（使用者裁示）
                r["status"] = "PASS_ON_RETEST"
                r["retest_of"] = prev.get("idx")
                r["note"] = ((r.get("note") or "") + f" 重試後成功：append 將 PASS 改標 PASS_ON_RETEST，retest_of 指向 idx={prev.get('idx')}。").strip()
                pass_retries.append((k, prev.get("idx")))
            else:
                r["retest_of"] = prev.get("idx")
        last[k] = r


def setup_io():
    """輸出改用 UTF-8：繁中 Windows 預設的 cp950 印不出警告符號，會在資料寫入後以退出碼 1 收場。被測試換掉、沒有 reconfigure 的串流略過。"""
    for stream, kw in ((sys.stdout, {}), (sys.stderr, {"errors": "backslashreplace"})):
        reconfigure = getattr(stream, "reconfigure", None)
        if reconfigure:
            reconfigure(encoding="utf-8", **kw)


def main(argv=None):
    setup_io()
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("--report-dir", required=True, help="run 目錄（run-meta.json 所在）")
    ap.add_argument("--results", help="結果檔路徑（預設 <report-dir>/games.jsonl）")
    ap.add_argument("--gid-prefix", default="", help="gid ＝ 前綴＋code；不給就不寫 gid")
    ap.add_argument("--flow-kind", default=None, help="僅在要自動建立 run-meta.json 時必填（只接受 spin）；已有 run-meta 時須與其一致")
    ap.add_argument("--game-type", default="", help="寫入每列的 game_type；不給就不寫")
    ap.add_argument("batch", help="批次結果 JSON 檔，或 - 讀 stdin")
    a = ap.parse_args(argv)
    results = a.results or os.path.join(a.report_dir, "games.jsonl")
    try:
        if not os.path.isdir(a.report_dir):
            raise BatchError(f"report-dir 不存在：{a.report_dir}")
        data = read_batch(a.batch)
        existing = []
        if os.path.exists(results):
            existing, bad = load_jsonl_ex(results)
            if bad:
                raise BatchError(f"結果檔有 {bad} 行壞資料；不在壞檔上追加（會讓 idx 與校正都不可靠），先修復")
        create_meta = check_meta(a.report_dir, existing, a.flow_kind)
        badidx = [(n, r.get("idx")) for n, r in enumerate(existing, 1)
                  if not isinstance(r.get("idx"), int) or isinstance(r.get("idx"), bool)]
        if badidx:
            raise BatchError(f"結果檔有 {len(badidx)} 列的 idx 不是整數（含缺欄；第幾列, 值：{badidx[:5]}）；"
                             f"idx＝最大值＋1 與晚入帳校正都靠它，先修復再追加")
        base = max((r["idx"] for r in existing), default=0)
        warnings, downgraded, other_dg, fixes, pass_retries = [], [], [], [], []
        new = []
        listing = shot_listing(a.report_dir)      # 本次執行只 listdir 一次
        for i, r in enumerate(data):
            row = build_row(r, i, base + i + 1, a.gid_prefix, a.game_type, warnings)
            finalize(row, warnings, downgraded, other_dg)
            check_shots(row, a.report_dir, listing, warnings)
            new.append(row)
        check_duplicates(existing, new)
        check_reused_shots(existing, new, warnings)
        assign_retest_of(existing, new, warnings, pass_retries)
        seen = {}
        for row in new:
            seen[row["list_idx"]] = seen.get(row["list_idx"], 0) + 1
        dup = sorted(k for k, c in seen.items() if c > 1)
        if dup:
            warnings.append(f"本批內 list_idx 重複：{dup}（同款多列；後列為前列的重試時 retest_of 由本工具依上一列寫入，"
                            f"否則統計以 idx 最大一列為準）")
        # 晚入帳校正（降級已完成）：既有最後一列與本批第一款、本批內相鄰款
        seq = ([existing[-1]] if existing else []) + new
        for p, c in zip(seq, seq[1:]):
            late_credit_fix(p, c, fixes, warnings)
        all_rows = existing + new
    except BatchError as e:
        print(f"錯誤（沒有寫入任何東西）：{e}\n🔴 本批的款可能已下注：修正輸入後重新 append 這一批，不要重跑 make_batch"
              f"（會把它們當待跑而重複下注）。", file=sys.stderr)
        return 2
    except OSError as e:
        print(f"錯誤（沒有寫入任何東西）：{e}", file=sys.stderr)
        return 2

    if create_meta:
        with open(os.path.join(a.report_dir, "run-meta.json"), "w", encoding="utf-8") as f:
            json.dump({"schema_version": SCHEMA_VERSION, "flow_kind": a.flow_kind}, f, ensure_ascii=False)
            f.write("\n")
        print(f"已建立 run-meta.json（schema_version={SCHEMA_VERSION}、flow_kind={a.flow_kind}）")
    fd, tmp = tempfile.mkstemp(prefix=".games.", suffix=".tmp", dir=os.path.dirname(os.path.abspath(results)))
    try:
        with os.fdopen(fd, "w", encoding="utf-8") as f:
            for row in all_rows:
                f.write(json.dumps(row, ensure_ascii=False) + "\n")
        os.replace(tmp, results)
    except BaseException:
        if os.path.exists(tmp):
            os.unlink(tmp)
        raise

    counts = {}
    for row in new:
        counts[row["status"]] = counts.get(row["status"], 0) + 1
    print(f"已寫入 {len(new)} 款（idx {new[0]['idx']}–{new[-1]['idx']}），結果檔共 {len(all_rows)} 列：" +
          "、".join(f"{k} {v}" for k, v in sorted(counts.items())))
    if downgraded:
        print(f"🔴 降級 {len(downgraded)} 款：runner 回報 PASS 但兩項下注成立證據都不是 true → 已改標 BET_UNCONFIRMED；"
              f"list_idx {downgraded}。請檢查批次腳本是否真的有回傳 bet_debited／bet_record_seen。")
    for line in other_dg:
        print(f"🔴 降級：{line}")
    if pass_retries:
        print(f"重試成功 {len(pass_retries)} 款（list_idx, 上一次 idx：{pass_retries}）：status 由 PASS 改標 PASS_ON_RETEST、"
              f"retest_of 指向上一次（驗證器規定帶 retest_of 的列不得是乾淨 PASS）；上一次的失敗列仍保留在檔內")
    if fixes:
        last_idx = existing[-1]["idx"] if existing else None
        cross = [f for f in fixes if f[0] == last_idx]
        inside = [f for f in fixes if f[0] != last_idx]
        if inside:
            print(f"晚入帳校正 {len(inside)} 款（idx, 原 after_bal → 新）：{inside}")
        if cross:
            print(f"晚入帳校正（跨批界：改寫上一批最後一列）{len(cross)} 款（idx, 原 after_bal → 新）：{cross}")
        less = [f for f in fixes if f[2] < f[1]]
        if less:
            print(f"🔴 少錢方向的校正 {len(less)} 款（idx, 原 → 新）：{less}。少錢也被當成上一款輸局（after_bal 被改低），"
                  f"可能是真的少錢而非晚入帳；驗證器看不出來，請以後台對帳確認。")
    for w in warnings:
        print(f"⚠ {w}")
    warn_no_stake_mode(a.report_dir)
    return 0


if __name__ == "__main__":
    sys.exit(main())
