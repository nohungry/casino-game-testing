#!/usr/bin/env python3
"""append_batch.py — 把一批 runner 回傳的 JSON 併進 games.jsonl（結果檔）。

用法：
  python3 scripts/batch/append_batch.py --report-dir <dir> [--results <games.jsonl>] [--gid-prefix <p>] \\
      [--game-type <t>] <batch-result.json | ->

輸入是批次腳本回傳的 JSON 陣列（也接受「被再編碼成字串的 JSON」，瀏覽器工具常這樣回傳）；
每個元素要有哪些欄位見 docs/batch-script-skeleton.md。欄位定義見 docs/games-jsonl-schema.md。

做的事（全部先驗後寫：任何一項驗證失敗就整批不寫、不建 run-meta、不動結果檔）：
  1. run-meta.json：不存在 → 建立 {"schema_version": 2}（結果檔已有列但沒有 run-meta 時拒絕，避免把舊資料悄悄升成新規則）；
     已存在但 schema_version 不是 2（含缺欄）→ 報錯退出。
  2. idx＝結果檔既有最大 idx ＋ 1（不是行數＋1），本批依序遞增；list_idx（清單序）每款必填，缺則報錯。
  3. 下注成立證據：bet_debited、bet_record_seen 一律寫入（runner 沒回傳 → null）；不由 betid 或其他欄位推證據。
     status 為 PASS 但兩證據都不是 true → 降級為 BET_UNCONFIRMED，並印出款數與清單（降級要大聲）。
  4. win 只放觀測值：讀不到 → win=null、win_equals_bet=null，est_win＝after − before + bet（通過類才算；報告會標「推估」）。
  5. 不壓狀態：status 原樣寫入；不在分級表內的未知狀態原樣保留並警告。
  6. 晚入帳校正：本批第一款（或本批內相鄰款）的起手餘額與上一款的結算後餘額差 > 0.001，且兩款都是 PASS →
     只改上一款的 after_bal／delta；上一款的 win 是觀測值就不動，win 為 null 時改 est_win；不另存原值。
     順序：降級在前、校正在後（被降級的款不再參與校正）。
  7. 寫檔用暫存檔＋rename（校正會改寫既有最後一列，半途失敗不得留下半份檔）。
退出碼：0 成功；2 輸入或前置條件錯誤（沒寫任何東西）。
"""
import argparse
import json
import os
import re
import sys
import tempfile

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(HERE, "..", "..", ".claude", "skills", "qa-report"))
from report_common import UNKNOWN, classify_status, is_passing_family, lkey, load_jsonl_ex  # noqa: E402

SCHEMA_VERSION = 2
LATE_TOL = 0.001          # 晚入帳校正的差額門檻（沿用舊工具）
EQ_TOL = 0.01             # win_equals_bet 的容差（與驗證器一致）

# runner 回傳裡「本工具有消費或會改寫」的鍵；其餘鍵原樣帶進該列（不硬編任何站台／供應商欄名）
CONSUMED = {
    "idx", "id", "list_idx", "code", "status", "note", "name", "game_name", "list_name",
    "before_bal", "immediate_bal", "after_bal", "bet", "win", "delta", "est_win", "win_equals_bet",
    "bet_debited", "bet_record_seen", "rec_count_before", "rec_count_after", "betid", "spin_time",
    "nth", "rounds", "round", "gid", "game_type",
}


_AMOUNT_RE = re.compile(r"^\s*([+-])?\s*[^\d+\-.]*\s*(\d[\d,]*(?:\.\d+)?|\.\d+)\s*[^\d]*$")


class BatchError(Exception):
    pass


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
        m = _AMOUNT_RE.match(s)
        if m:
            return float(((m.group(1) or "") + m.group(2)).replace(",", ""))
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


def check_meta(report_dir, existing_rows):
    """回傳要不要建立 run-meta。已存在但版本不符 → BatchError。"""
    mp = os.path.join(report_dir, "run-meta.json")
    if not os.path.exists(mp):
        if existing_rows:
            raise BatchError(f"{report_dir} 沒有 run-meta.json，但結果檔已有 {len(existing_rows)} 列：這是舊格式資料，"
                             f"本工具不會替它補 schema_version（會讓舊列被改用新規則檢查）。"
                             f"請自行確認後建立 run-meta.json 再執行。")
        return True
    try:
        with open(mp, encoding="utf-8") as f:
            meta = json.load(f)
    except Exception as e:  # noqa: BLE001
        raise BatchError(f"run-meta.json 存在但無法解析（{e}）；不覆蓋，請先修復")
    if not isinstance(meta, dict):
        raise BatchError("run-meta.json 頂層不是 JSON object")
    v = meta.get("schema_version")
    if v != SCHEMA_VERSION or isinstance(v, bool):
        raise BatchError(f"run-meta.json 的 schema_version 是 {v!r}（缺欄視同不符），本工具只寫 schema_version={SCHEMA_VERSION} 的格式；"
                         f"不覆蓋、不寫入。")
    return False


def build_row(r, i, idx, gid_prefix, game_type, warnings):
    where = f"第 {i + 1} 項"
    k = lkey(r.get("list_idx"))
    if k is None:
        raise BatchError(f"{where}：缺整數 list_idx（清單序，必填；runner 要把清單項的 idx 回傳成 list_idx）")
    where = f"第 {i + 1} 項(list_idx={k})"
    status = r.get("status")
    if not isinstance(status, str) or not status.strip():
        raise BatchError(f"{where}：缺 status")
    status = status.strip()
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
    if game_type:
        row["game_type"] = game_type
    if r.get("list_name") and r.get("list_name") != row["name"]:
        row["lobby_name"] = r["list_name"]
    row.update({"before_bal": before, "immediate_bal": imm, "after_bal": after, "delta": delta,
                "bet": bet, "win": win})
    row["bet_debited"] = deb
    row["bet_record_seen"] = rec
    if r.get("rec_count_before") is not None: row["rec_count_before"] = r["rec_count_before"]
    if r.get("rec_count_after") is not None: row["rec_count_after"] = r["rec_count_after"]
    row["betid"] = betid
    row["spin_time"] = r.get("spin_time")
    for key, val in r.items():
        if key not in CONSUMED and key not in row:
            row[key] = val
    row["_runner_note"] = (r.get("note") or "").strip()
    return row


def finalize(row, warnings, downgraded):
    """降級、win／est_win／win_equals_bet、rounds、note。"""
    where = f"list_idx={row['list_idx']}"
    st = row["status"]
    if classify_status(st) == UNKNOWN:
        warnings.append(f"{where}：未知 status {st!r}（不在分級表內），原樣保留；報告會亮紅")
    ev = (row["bet_debited"] is True) or (row["bet_record_seen"] is True)
    extra = ""
    if st == "PASS" and not ev:
        extra = (f"append 降級：runner 回報 PASS，但 bet_debited={row['bet_debited']!r}、"
                 f"bet_record_seen={row['bet_record_seen']!r}，兩項下注成立證據都沒有觀測到 true，"
                 f"依判準不得 PASS，改標 BET_UNCONFIRMED（下注未確認，不等於未下注）。")
        row["status"] = st = "BET_UNCONFIRMED"
        downgraded.append(row["list_idx"])
    elif is_passing_family(st) and not ev:
        warnings.append(f"{where}：通過類 status {st} 兩項下注成立證據都不是 true（本工具只降級 PASS，不改其他狀態；"
                        f"驗證器在 new profile 會報錯）")
    passing = is_passing_family(st)
    win = row["win"]
    if win is not None and row["bet"] is not None:
        row["win_equals_bet"] = abs(win - row["bet"]) <= EQ_TOL
    else:
        row["win_equals_bet"] = None
    row["est_win"] = None
    if win is None and passing and None not in (row["before_bal"], row["after_bal"], row["bet"]):
        row["est_win"] = round(row["after_bal"] - row["before_bal"] + row["bet"], 2)
    row["rounds"] = 1 if passing else None      # 非通過列：實際嘗試輪數不確定（可能已下注），填 null 不填 0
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
    parts.append("win 為觀測值" if row["win"] is not None else "win 讀不到，est_win 為推估值")
    return "；".join(parts) + "。"


def late_credit_fix(prev, cur, fixes, warnings):
    """prev／cur 都是 PASS 時，用 cur 的起手餘額校正 prev 的結算後餘額。回傳是否有改。"""
    if prev.get("status") != "PASS" or cur.get("status") != "PASS":
        return False
    a, b = prev.get("after_bal"), cur.get("before_bal")
    if a is None or b is None or abs(a - b) <= LATE_TOL:
        return False
    old = a
    prev["after_bal"] = b
    if prev.get("before_bal") is not None:
        prev["delta"] = round(b - prev["before_bal"], 2)
    if prev.get("win") is None and prev.get("bet") is not None and prev.get("delta") is not None:
        prev["est_win"] = round(prev["delta"] + prev["bet"], 2)
    elif prev.get("win") is not None:
        warnings.append(f"idx={prev['idx']}：win 是觀測值、校正時不動，校正後 after_bal 與 before−bet+win 可能對不上（算術檢查要等報告／驗證器的算術提醒上線，在那之前只能靠後台對帳發現）")
    prev["note"] = ((prev.get("note") or "") + " 晚入帳校正：結算後餘額依下一款起手餘額更正（只改 after_bal／delta"
                    + ("／est_win" if prev.get("win") is None else "") + "，不動觀測的 win）。").strip()
    fixes.append((prev["idx"], old, b))
    return True


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("--report-dir", required=True, help="run 目錄（run-meta.json 所在）")
    ap.add_argument("--results", help="結果檔路徑（預設 <report-dir>/games.jsonl）")
    ap.add_argument("--gid-prefix", default="", help="gid ＝ 前綴＋code；不給就不寫 gid")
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
        create_meta = check_meta(a.report_dir, existing)
        ints = [r["idx"] for r in existing if isinstance(r.get("idx"), int) and not isinstance(r.get("idx"), bool)]
        base = max(ints) if ints else 0
        warnings, downgraded, fixes = [], [], []
        new = []
        for i, r in enumerate(data):
            row = build_row(r, i, base + i + 1, a.gid_prefix, a.game_type, warnings)
            finalize(row, warnings, downgraded)
            new.append(row)
        seen = {}
        for row in new:
            seen[row["list_idx"]] = seen.get(row["list_idx"], 0) + 1
        dup = sorted(k for k, c in seen.items() if c > 1)
        if dup:
            warnings.append(f"本批內 list_idx 重複：{dup}（同款多列；統計以最後一列為準，若是重測請用 retest_of 另行標記）")
        # 晚入帳校正（降級已完成）：既有最後一列與本批第一款、本批內相鄰款
        seq = ([existing[-1]] if existing else []) + new
        for p, c in zip(seq, seq[1:]):
            late_credit_fix(p, c, fixes, warnings)
        all_rows = existing + new
    except BatchError as e:
        print(f"錯誤（沒有寫入任何東西）：{e}", file=sys.stderr)
        return 2
    except OSError as e:
        print(f"錯誤（沒有寫入任何東西）：{e}", file=sys.stderr)
        return 2

    if create_meta:
        with open(os.path.join(a.report_dir, "run-meta.json"), "w", encoding="utf-8") as f:
            json.dump({"schema_version": SCHEMA_VERSION}, f, ensure_ascii=False)
            f.write("\n")
        print(f"已建立 run-meta.json（schema_version={SCHEMA_VERSION}）")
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
    if fixes:
        print(f"晚入帳校正 {len(fixes)} 款（idx, 原 after_bal → 新）：{fixes}")
    for w in warnings:
        print(f"⚠ {w}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
