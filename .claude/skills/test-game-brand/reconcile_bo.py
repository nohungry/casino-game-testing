# -*- coding: utf-8 -*-
"""reconcile_bo.py — 後台投注報表標準檔 vs games.jsonl 的確定性對帳計算。

reconcile.md 裡的數字一律取自本腳本輸出，不由 LLM 心算。純標準庫。

用法：
    uv run .claude/skills/test-game-brand/reconcile_bo.py <report_dir>
        [--bo PATH] [--meta PATH] [--out DIR] [--tolerance <amount_tolerance>]
（無 uv 時 python3 亦可。）

輸入（預設）：
    <report_dir>/games.jsonl
    <report_dir>/backoffice/bo-rows.jsonl   標準檔，一行一張後台注單（小計列的注單號欄要留空）
    <report_dir>/backoffice/bo-meta.json    {"page_total": <後台分頁顯示的總筆數或 null>}
輸出：
    <out>/reconcile-calc.json（--out 預設 <report_dir>/backoffice），stdout 印 markdown 段落。

標準欄：betid、game、bet_time、round_id（別名 round）、bet_amount、valid_bet、winlose、result、state、bet_type。
通用別名見 ALIASES；必要欄缺、同列兩別名對同一欄且值不同、--tolerance 非有限或為負 → 非零退出。
壞行／數字解析失敗／無單號非小計列 → 計數、列出（含行號）、讓 all_reconciled=false；絕不當 0、絕不當全平。

games 單號來源：`bo_betid`／`bo_betids`（後台來源，聯集去重）優先；只有 `betid` 時視為「來源未確認」。
（report_common.ALIAS 不再把 bo_betid 回填進 betid；本程式直接先讀 bo_* 原欄位。betid＝遊戲端注單號。）

退出碼：0 算完（all_reconciled 不論真假都是 0，結論看 JSON）；2 輸入致命錯誤。
"""
import argparse
import json
import math
import os
import re
import sys

sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "qa-report"))
from report_common import UNKNOWN, classify_status, is_passing_family, load_games_ex  # noqa: E402

EXIT_FATAL = 2

# canonical ← 別名（通用欄位名；不含任何站台／品牌特有字串）
ALIASES = {
    "betid": ("betid", "注單", "注單號", "gameOrderNumber"),
    "valid_bet": ("valid_bet", "有效投注", "valid", "validBetAmount"),
    "winlose": ("winlose", "輸贏", "winLose"),
    "bet_amount": ("bet_amount", "投注額", "betAmount"),
    "game": ("game", "投注遊戲", "遊戲名", "GameName"),
    "round_id": ("round_id", "round", "局號", "roundId"),   # 正名 round_id；round 為向下相容別名
    "bet_time": ("bet_time", "投注時間", "betTime"),
    "result": ("result", "遊戲結果", "gameResult"),
    "state": ("state", "狀態", "注單狀態", "betStatus"),
    "bet_type": ("bet_type", "投注類型", "betType"),
}
MERGE_DISCRIMINATORS = ("state", "result")
REQUIRED = ("betid", "valid_bet", "winlose", "bet_amount")
NUMERIC = ("valid_bet", "winlose", "bet_amount")
SUBTOTAL_WORDS = ("小計", "總計", "合計", "小计", "总计", "合计")
# 「不算數」名單：含字即算（簡繁體、同義詞）。名單外的狀態字會被當一般文字，全 0 單仍可掛回為零贏子單候選（已知風險）。
VOID_CONTAINS = ("取消", "不結算", "不结算", "和局", "作廢", "作废", "撤銷", "撤销", "退款",
                 "無效", "无效", "流局", "平局")
# 英文：先把駝峰拆開（BetCancelled→Bet Cancelled），再以「前邊界＋字首」比對，不分大小寫：
# cancel*／void*／refund*（含 voidable 等變形），tie／ties／tied／draw／push 另加後邊界（避免 tiebreak、pushy）。
# 前邊界讓 uncancelled、avoided 不誤中。
VOID_ENGLISH = re.compile(r"(?<![A-Za-z])(?:cancel[a-z]*|void[a-z]*|refund[a-z]*|(?:tie(?:s|d)?|draw|push)(?![A-Za-z]))",
                          re.I)
_EN_NEG = re.compile(r"(?:\bnot|\bnon)\W*$", re.I)  # 只認 not／non（含 non-）；「Order No: Cancelled」的 No 不是否定
_CAMEL = re.compile(r"(?<=[a-z])(?=[A-Z])")
VOID_EXACT = ("和",)  # 整格（strip 後）相等才算
NEGATORS = "未非不無无沒没"  # 關鍵字前一字是否定詞 → 該次出現不算（「未取消」「非和局」「不取消」）
RETRY_HINT = "建議同款再投注一次"

_PLAIN_NUM = re.compile(r"^[+-]?(\d+(\.\d*)?|\.\d+)$")
_THOUSANDS_NUM = re.compile(r"^[+-]?\d{1,3}(,\d{3})+(\.\d+)?$")


class Fatal(Exception):
    pass


# ---------- 基本解析 ----------
def empty(v):
    if v is None:
        return True
    if isinstance(v, str) and v.strip() == "":
        return True
    if isinstance(v, (list, tuple)) and len(v) == 0:
        return True
    return False


def parse_num(v):
    """數字解析：千分位須格式正確（1,234.5 可；1.234,5／12,34／1,2,3 不可）；接受 +/- 與 Unicode 減號。

    失敗回 None（呼叫端必須計數，不可當 0）。
    """
    if isinstance(v, bool):
        return None
    if isinstance(v, (int, float)):
        return float(v) if math.isfinite(v) else None
    if not isinstance(v, str):
        return None
    s = v.strip().replace("−", "-")
    if _PLAIN_NUM.match(s):
        return float(s)
    if _THOUSANDS_NUM.match(s):
        return float(s.replace(",", ""))
    return None


def norm_id(v):
    """注單號正規化：去所有空白與千分位逗號。"""
    return re.sub(r"[\s,]", "", str(v))


def id_list(v):
    """games 的注單號欄 → 正規化 list（保留重複，由呼叫端決定去重／回報）。空陣列／空字串／None＝無單號。"""
    if empty(v):
        return []
    items = v if isinstance(v, (list, tuple)) else [v]
    out = []
    for x in items:
        if not empty(x):
            n = norm_id(x)
            if n:
                out.append(n)
    return out


def dedupe(xs):
    seen, out = set(), []
    for x in xs:
        if x not in seen:
            seen.add(x)
            out.append(x)
    return out


def _same(canon, a, b):
    if canon in NUMERIC:
        pa, pb = parse_num(a), parse_num(b)
        if pa is not None and pb is not None:
            return pa == pb
    if canon == "betid":
        return norm_id(a) == norm_id(b)
    return str(a).strip() == str(b).strip()


# ---------- 讀檔 ----------
def read_jsonl_numbered(path):
    """(rows[(lineno, obj)], bad_linenos)；壞行＝非合法 JSON 或不是 object。"""
    rows, bad = [], []
    with open(path, encoding="utf-8") as f:
        for n, line in enumerate(f, 1):
            line = line.strip()
            if not line:
                continue
            try:
                obj = json.loads(line)
                if not isinstance(obj, dict):
                    raise ValueError("not an object")
                rows.append((n, obj))
            except Exception:
                bad.append(n)
    if bad:
        print(f"WARN: {path} 第 {bad[:20]} 行非合法 JSON object，已跳過", file=sys.stderr)
    return rows, bad


def canonicalize(raw, lineno):
    """套別名；回傳 canonical dict。同欄兩別名值不同 → Fatal。"""
    out = {"_line": lineno, "_text": [v for v in raw.values() if isinstance(v, str)]}
    for canon, als in ALIASES.items():
        found = [(a, raw[a]) for a in als if a in raw and not empty(raw[a])]
        if not found:
            out[canon] = None
            continue
        first = found[0][1]
        if canon in MERGE_DISCRIMINATORS:
            # 判別欄（state／result）多個別名都有值：不同值以「 | 」合併後一起判（任一含不結算類字樣即算）
            vals = []
            for _, v in found:
                t = str(v).strip()
                if t not in vals:
                    vals.append(t)
            out[canon] = " | ".join(vals)
            continue
        for a, v in found[1:]:
            if not _same(canon, first, v):
                raise Fatal(f"別名歧義：第 {lineno} 列 `{found[0][0]}`={first!r} 與 `{a}`={v!r} "
                            f"對到同一標準欄 `{canon}` 但值不同；請先清理標準檔")
        out[canon] = first
    return out


def load_bo(path):
    if not os.path.isfile(path):
        raise Fatal(f"找不到後台標準檔：{path}")
    rows, bad = read_jsonl_numbered(path)
    if not rows:
        raise Fatal(f"後台標準檔沒有任何可解析的資料列：{path}（壞行 {len(bad)}）；"
                    "後台真的查無任何單時不要跑本程式，改在 reconcile.md 寫明「後台查無」")
    keys = set()
    for _, r in rows:
        keys.update(r.keys())
    missing = [c for c in REQUIRED if not any(a in keys for a in ALIASES[c])]
    if missing:
        raise Fatal("必要欄缺：" + "、".join(f"`{c}`（接受：{'/'.join(ALIASES[c])}）" for c in missing))
    return [canonicalize(r, n) for n, r in rows], bad


def load_meta(path):
    """回傳 (page_total or None, note)。"""
    if not path or not os.path.isfile(path):
        return None, "bo-meta.json 不存在，視為 page_total=null（未互驗）"
    try:
        with open(path, encoding="utf-8") as f:
            m = json.load(f)
    except Exception as e:
        raise Fatal(f"bo-meta.json 不是合法 JSON：{e}")
    if not isinstance(m, dict):
        raise Fatal("bo-meta.json 必須是 JSON object")
    pt = m.get("page_total")
    if pt is None:
        return None, "page_total=null（未互驗）"
    n = parse_num(pt)
    if n is None or n != int(n) or n < 0:
        return None, f"page_total={pt!r} 不是非負整數，視為未互驗"
    return int(n), ""


# ---------- 分類輔助 ----------
def is_subtotal(r):
    return empty(r["betid"]) and any(w in t for t in r["_text"] for w in SUBTOTAL_WORDS)


def has_english_keyword(text):
    """英文不算數字樣（cancel*／void*／refund*／tie／draw／push），前面緊接 not／non 時該次不算。"""
    text = _CAMEL.sub(" ", text)
    for m in VOID_ENGLISH.finditer(text):
        if not _EN_NEG.search(text[:m.start()]):
            return True
    return False


def has_keyword(text, words):
    """text 含任一關鍵字且該次出現前一字不是否定詞（未／非／不／無／沒）。「不結算」本身是關鍵字。"""
    for w in words:
        start = 0
        while True:
            i = text.find(w, start)
            if i < 0:
                break
            if i == 0 or text[i - 1] not in NEGATORS:
                return True
            start = i + 1
    return False


def void_hint(r):
    bt = r.get("bet_type")
    if bt is not None and str(bt).strip() in ("2", "2.0"):
        return True
    for k in ("state", "result"):
        v = r.get(k)
        if isinstance(v, str):
            # 合併值以「 | 」切段，逐段各自判（整格等於、否定詞規則都不跨段）
            for seg in v.split(" | "):
                if has_keyword(seg, VOID_CONTAINS) or has_english_keyword(seg) or seg.strip() in VOID_EXACT:
                    return True
    return False


def has_discriminator(r):
    """bet_type 非空，或 state／result 含非純數字文字才算（純數字代碼無從判斷，不算有判別欄）。"""
    if not empty(r.get("bet_type")):
        return True
    for k in ("state", "result"):
        v = r.get(k)
        if isinstance(v, str):
            for seg in v.split(" | "):
                if seg.strip() and not re.fullmatch(r"[\d.,\s+-]+", seg):
                    return True
    return False


def brief(r):
    return {"betid": r["betid"] and norm_id(r["betid"]), "game": r.get("game"),
            "round_id": r.get("round_id"), "bet_time": r.get("bet_time"),
            "bet_amount": r.get("_bet_amount"), "valid_bet": r.get("_valid_bet"),
            "winlose": r.get("_winlose")}


def round_key(v):
    """局號鍵：strip 後必須含至少一個數字，否則視為無局號（佔位字「遊戲商未提供」「-」不參與掛回與計數池）。"""
    if empty(v):
        return None
    k = str(v).strip()
    return k if re.search(r"\d", k) else None


def name_key(v):
    return None if empty(v) else str(v).strip()


def expected_rounds(g):
    """(輪數, 狀態, 欄名)。狀態 ok／unknown（沒有任何輪數欄）／bad（欄位存在但解析不了，不 fallthrough）。"""
    for k in ("rounds_count", "rounds_attempted"):
        v = g.get(k)
        if empty(v):
            continue
        n = parse_num(v)
        if n is None or n != int(n) or n < 0:
            return None, "bad", k
        return int(n), "ok", k
    rs = g.get("rounds")
    if isinstance(rs, (list, tuple)):
        return len(rs), "ok", "rounds"
    if rs is not None and rs != "":           # 新 schema：整數 rounds＝該列輪數
        if isinstance(rs, bool) or not isinstance(rs, int) or rs < 0:
            return None, "bad", "rounds"
        return rs, "ok", "rounds"
    r = g.get("round")                        # 一輪一行：每列預期 1 張（不檢查同款逐輪列數）
    if isinstance(r, int) and not isinstance(r, bool) and 1 <= r <= 1000:   # 舊資料 round 可能是局號／字串→照舊視為未知
        return 1, "ok", "round"
    return None, "unknown", None


def gname(g):
    return g.get("name") or g.get("bo_gamename")


# ---------- 主計算 ----------
def reconcile(games, games_bad, bo_all, bo_bad, page_total, meta_note, tol):
    R = {}
    blockers = []
    eps = tol + 1e-9

    # 1. 小計列
    subtotal = [r for r in bo_all if is_subtotal(r)]
    rows = [r for r in bo_all if not is_subtotal(r)]
    n_after = len(rows)
    if page_total is None:
        count_check = "unverified"
    else:
        count_check = "match" if page_total == n_after else "mismatch"
    R["bo"] = {"bad_lines": len(bo_bad), "bad_line_numbers": bo_bad,
               "subtotal_excluded": len(subtotal), "rows_after_filter": n_after,
               "page_total": page_total, "count_check": count_check, "meta_note": meta_note}

    # 無單號非小計列：亮紅、不進分類
    no_betid = [r for r in rows if empty(r["betid"]) or not norm_id(r["betid"])]
    rows = [r for r in rows if not (empty(r["betid"]) or not norm_id(r["betid"]))]
    R["no_betid_rows"] = [{"line": r["_line"], "game": r.get("game"), "round_id": r.get("round_id")}
                          for r in no_betid]

    # 數字解析（缺值也算失敗）
    parse_fail, ok_rows = [], []
    for r in rows:
        bad = []
        for f in NUMERIC:
            p = parse_num(r[f]) if r[f] is not None else None
            if p is None:
                bad.append({"line": r["_line"], "betid": norm_id(r["betid"]), "field": f,
                            "value": r[f]})
            else:
                r["_" + f] = p
        if bad:
            parse_fail.extend(bad)
        else:
            ok_rows.append(r)
    R["number_parse_failures"] = parse_fail
    rows = ok_rows

    # 重複注單號（分頁重疊）：保留第一張，其餘列出
    seen, dups, uniq = set(), [], []
    for r in rows:
        k = norm_id(r["betid"])
        if k in seen:
            dups.append({"line": r["_line"], "betid": k})
        else:
            seen.add(k)
            uniq.append(r)
    rows = uniq
    R["duplicate_betids"] = dups

    # 2. 分類
    # 整份後台檔沒有任何判別欄（bet_type／state／result 皆空）→ 不結算判別整體未生效；只警示不擋全平
    R["void_discriminator_missing"] = not any(has_discriminator(r) for r in rows)
    main, void, zero_all, sub, unknown = [], [], [], [], []
    for r in rows:
        v, b, w = r["_valid_bet"], r["_bet_amount"], r["_winlose"]
        r["_bo_key"] = norm_id(r["betid"])
        if v > 0:
            main.append(r)
        elif v == 0 and w == 0:
            if void_hint(r):
                void.append(r)
            else:
                r["_why"] = "有判別欄但無取消/不結算/和局/bet_type=2" if has_discriminator(r) else "無判別欄"
                zero_all.append(r)
        elif v == 0 and b == 0 and w > 0:
            sub.append(r)
        else:
            unknown.append(r)
    # zero_all 已排除不結算判別（bet_type==2、取消／不結算／和局、整格「和」）；其中 bet_amount 也是 0 的＝零贏子單候選
    # （免費遊戲沒中）；bet_amount 非 0 的零額單維持「類型未判定」
    zw_cand = [r for r in zero_all if r["_bet_amount"] == 0]
    zw_ids = {id(r) for r in zw_cand}
    zero_other = [r for r in zero_all if id(r) not in zw_ids]
    platform_bug = [brief(r) for r in main if r["_bet_amount"] == 0]
    R["platform_bug_zero_bet_amount"] = platform_bug

    # 3. 注單號 join
    A, nonA = [], []
    for g in games:
        (A if is_passing_family(g.get("status")) else nonA).append(g)
    dup_in_row = []
    for g in games:
        lists = [id_list(g.get("bo_betid")), id_list(g.get("bo_betids"))]
        if not any(lists):
            lists = [id_list(g.get("betid"))]
        conf_raw = lists[0] + lists[1] if len(lists) == 2 else []
        ids = dedupe([i for lst in lists for i in lst])  # 兩欄取聯集並去重（跨欄重疊不算異常）
        dups_here = dedupe([i for lst in lists for i in lst if lst.count(i) > 1])  # 同一欄內重複才算異常
        if dups_here:
            dup_in_row.append({"idx": g.get("idx"), "name": gname(g), "dup_ids": dups_here})
        g["_ids"] = ids
        g["_origin"] = "confirmed" if conf_raw else ("unconfirmed" if ids else "none")
    id2games = {}
    for g in games:
        for i in g["_ids"]:
            id2games.setdefault(i, []).append(g)
    shared_ids = [{"betid": i, "games": [{"idx": g.get("idx"), "name": gname(g)} for g in gs]}
                  for i, gs in id2games.items() if len(gs) > 1]

    bo_by_key = {r["_bo_key"]: r for r in rows}
    all_nonsub = main + void + zero_other  # 局號唯一性的計數池（零贏子單候選不計，否則自己會擋自己）
    other_class = {}
    for lst, label in ((sub, "子注單"), (zero_all, "零額單"), (unknown, "未知類別")):
        for r in lst:
            other_class[r["_bo_key"]] = label

    def gview(g):
        return {"idx": g.get("idx"), "name": gname(g), "status": g.get("status"),
                "betid_origin": g["_origin"]}

    matched_main, matched_void, extra = [], [], []
    np_rows = {}  # id(games 非 A 列) → {"g", "orders", "subs"}
    order_game = {}  # bo_key → 來源 A games 列（matched 的主單／不結算單）
    order_np = {}  # bo_key → (np_rows 項, 是否主單)：被非通過款認走的單
    for r, is_main in [(x, True) for x in main] + [(x, False) for x in void]:
        gs = id2games.get(r["_bo_key"], [])
        gA = [g for g in gs if is_passing_family(g.get("status"))]
        if gA:
            (matched_main if is_main else matched_void).append((r, gA[0]))
            order_game[r["_bo_key"]] = gA[0]
        elif gs:
            e = np_rows.setdefault(id(gs[0]), {"g": gs[0], "orders": [], "subs": []})
            e["orders"].append(r)
            order_np[r["_bo_key"]] = (e, is_main)
        else:
            extra.append(r)
    for r in zero_all:
        r["_matched_games"] = bool(id2games.get(r["_bo_key"]))

    found_keys = {r["_bo_key"] for r in main + void}  # 輪數核對只計主單＋不結算單
    missing, unconfirmed_list, partial_missing = [], [], []
    rounds_mismatch, rounds_unknown, rounds_bad = [], [], []
    for g in A:
        ids = g["_ids"]
        found = [i for i in ids if i in found_keys]
        not_found = [i for i in ids if i not in found_keys]
        if g["_origin"] == "none":
            missing.append({**gview(g), "reason": "games 無注單號，無法 join",
                            "spin_time": g.get("spin_time"), "delta": g.get("delta")})
            continue
        in_other = {i: other_class[i] for i in not_found if i in other_class}
        absent = [i for i in not_found if i not in other_class]
        if g["_origin"] == "unconfirmed" and not found:
            unconfirmed_list.append({**gview(g), "ids_not_found": not_found, "ids_in_other_class": in_other})
            continue
        if g["_origin"] == "confirmed" and not found:
            if absent and in_other:
                reason = "部分單號後台查無、其餘在後台但為子注單／零額單（不應釘回）"
            elif in_other:
                reason = "單號在後台但為子注單／零額單（不應釘回）"
            else:
                reason = "bo_betid 於後台查無"
            missing.append({**gview(g), "reason": reason, "ids_not_found": not_found,
                            "ids_in_other_class": in_other,
                            "spin_time": g.get("spin_time"), "delta": g.get("delta")})
            continue
        if g["_origin"] == "confirmed" and not_found:
            partial_missing.append({**gview(g), "ids_found": len(found), "ids_not_found": not_found,
                                    "ids_in_other_class": in_other})
        exp, rstat, rfield = expected_rounds(g)
        if rstat == "bad":
            rounds_bad.append({**gview(g), "field": rfield, "value": g.get(rfield)})
        elif rstat == "unknown":
            rounds_unknown.append(gview(g))
        elif len(ids) != exp or len(found) != exp:
            rounds_mismatch.append({**gview(g), "expected_rounds": exp, "ids_in_games": len(ids),
                                    "found_in_bo": len(found), "ids_not_found": not_found})
        if g["_origin"] == "unconfirmed" and not_found:
            unconfirmed_list.append({**gview(g), "ids_not_found": not_found, "ids_in_other_class": in_other})

    # 4. 子注單／零贏子單掛回：局號（須含數字）在計數池（主單＋不結算單＋非候選零額單）中唯一，
    #    且對到的是已配對主單（來源 A，或非通過款認走的主單）。
    #    唯一性單位：兩邊都有遊戲名時是「遊戲名＋局號」，任一邊無遊戲名時退回只看局號。
    pool_by_round = {}
    for r in all_nonsub:
        k = round_key(r.get("round_id"))
        if k:
            pool_by_round.setdefault(k, []).append(r)
    main_keys = {r["_bo_key"] for r in main}

    def try_hang(r):
        """回傳 (主單, 'A'|'np', None) 或 (None, None, 原因)。"""
        k = round_key(r.get("round_id"))
        if not k:
            return None, None, ("局號不含數字（視為佔位）" if not empty(r.get("round_id")) else "無局號")
        same_round = pool_by_round.get(k, [])
        if not same_round:
            return None, None, "局號無對應主單"
        sn = name_key(r.get("game"))
        cands = [o for o in same_round if not (sn and name_key(o.get("game")) and name_key(o.get("game")) != sn)]
        if not cands:
            return None, None, "遊戲名與主單不同"
        if len(cands) > 1:
            return None, None, "局號不唯一"
        m = cands[0]
        if m["_bo_key"] in main_keys and m["_bo_key"] in order_game:
            return m, "A", None
        if m["_bo_key"] in main_keys and m["_bo_key"] in order_np:
            return m, "np", None
        return None, None, "局號對到的主單未配對"

    sub_restored, sub_unrestored = [], []
    sub_restored_np, zw_restored, zw_restored_np = [], [], []
    restored_to = {}  # 子單 _bo_key → 主單 _bo_key
    for s_ in sub:
        m, kind, why = try_hang(s_)
        if why:
            s_["_why"] = why
            sub_unrestored.append(s_)
        elif kind == "A":
            sub_restored.append(s_)
            restored_to[s_["_bo_key"]] = m["_bo_key"]
        else:
            s_["_why"] = "掛回非通過款主單"
            sub_restored_np.append(s_)
            order_np[m["_bo_key"]][0]["subs"].append(s_)
    zero_unknown = list(zero_other)
    for z in zw_cand:
        m, kind, why = try_hang(z)
        if why:
            z["_why"] = "全 0 零額單，" + why
            zero_unknown.append(z)
        elif kind == "A":
            zw_restored.append(z)
        else:
            z["_why"] = "掛回非通過款主單"
            zw_restored_np.append(z)

    # 5. N1：extra 同名 STUCK_RECOVERED 款
    stuck_names = set()
    for g in games:
        if isinstance(g.get("status"), str) and g["status"].strip() == "STUCK_RECOVERED":
            for n in (g.get("name"), g.get("bo_gamename")):
                if not empty(n):
                    stuck_names.add(str(n).strip())
    suspected = [r for r in extra if not empty(r.get("game")) and str(r["game"]).strip() in stuck_names]

    # 6. 金額
    def ssum(xs, key):
        return sum(x[key] for x in xs)

    g_bet = g_delta = 0.0
    g_num_missing = []
    for g in A:
        b, d = parse_num(g.get("bet")), parse_num(g.get("delta"))
        if b is None or d is None:
            g_num_missing.append(gview(g))
        g_bet += b or 0.0
        g_delta += d or 0.0
    mm = [r for r, _ in matched_main]
    mv = [r for r, _ in matched_void]
    bo_valid = ssum(mm + mv, "_valid_bet")
    bo_wl = ssum(mm + sub_restored + mv, "_winlose")
    bo_ba = ssum(mm + mv, "_bet_amount")
    a1d, a2d = g_bet - bo_valid, g_delta - bo_wl
    a1_ok, a2_ok = abs(a1d) <= eps, abs(a2d) <= eps
    unrest_sum = ssum(sub_unrestored, "_winlose") if sub_unrestored else 0.0
    notes = []
    if not a2_ok and sub_unrestored and abs(a2d - unrest_sum) <= eps:
        notes.append(f"A2 差額 {a2d:+.2f} 等於未還原子注單輸贏合計 {unrest_sum:+.2f}（容差內）：差額來自子注單未掛回")
    if platform_bug:
        notes.append(f"A1 已用有效投注；{len(platform_bug)} 張主單投注額欄為 0（平台 bug，不影響判定）")

    # 逐筆差異：每張來源 A games 列（至少對到一張主單／不結算單）的 bet vs 有效投注、delta vs 輸贏（含已掛回子單）
    per_bo_valid, per_bo_wl, per_bo_n = {}, {}, {}
    for r in mm + mv:
        g = order_game[r["_bo_key"]]
        gi = id(g)
        per_bo_valid[gi] = per_bo_valid.get(gi, 0.0) + r["_valid_bet"]
        per_bo_wl[gi] = per_bo_wl.get(gi, 0.0) + r["_winlose"]
        per_bo_n[gi] = per_bo_n.get(gi, 0) + 1
    for s in sub_restored:
        g = order_game[restored_to[s["_bo_key"]]]
        per_bo_wl[id(g)] = per_bo_wl.get(id(g), 0.0) + s["_winlose"]
    per_game, per_game_bad = [], []
    for g in A:
        gi = id(g)
        if gi not in per_bo_n:
            continue
        b, d = parse_num(g.get("bet")), parse_num(g.get("delta"))
        if b is None or d is None:
            continue
        item = {"idx": g.get("idx"), "name": gname(g), "games_bet": b, "bo_valid_bet": per_bo_valid[gi],
                "bet_diff": b - per_bo_valid[gi], "games_delta": d, "bo_winlose": per_bo_wl[gi],
                "delta_diff": d - per_bo_wl[gi]}
        item["ok"] = abs(item["bet_diff"]) <= eps and abs(item["delta_diff"]) <= eps
        per_game.append(item)
        if not item["ok"]:
            per_game_bad.append(item)

    # 非通過／未知狀態款（資訊用，不擋全平）：後台有單者逐款附金額差；後台無單者另列
    def np_item(e):
        g = e["g"]
        cls = classify_status(g.get("status"))
        valid = sum(x["_valid_bet"] for x in e["orders"])
        wl = sum(x["_winlose"] for x in e["orders"]) + sum(x["_winlose"] for x in e["subs"])
        b, d = parse_num(g.get("bet")), parse_num(g.get("delta"))
        it = {**gview(g), "games_idx": g.get("idx"), "games_status": g.get("status"), "status_class": cls,
              "betids": [x["_bo_key"] for x in e["orders"]], "games_bet": b, "games_delta": d,
              "bo_valid_bet": valid, "bo_winlose": wl,
              "ids_not_found": [i for i in g["_ids"] if i not in bo_by_key],
              "bet_diff": None if b is None else b - valid,
              "delta_diff": None if d is None else d - wl}
        if cls == UNKNOWN:
            it["suggestion"] = RETRY_HINT
        return it
    class_label = {}
    for lst, label in ((main, "主注單"), (void, "不結算單"), (sub, "子注單"), (zero_all, "零額單"),
                       (unknown, "未知類別")):
        for r in lst:
            class_label[r["_bo_key"]] = label
    nonpass_booked, nonpass_unbooked = [], []
    for g in nonA:
        hit = {i: class_label[i] for i in g["_ids"] if i in bo_by_key}
        if hit:  # 任一單號在後台存在（任何類別）→ 後台有單，並標明對到的類別
            e = np_rows.get(id(g)) or {"g": g, "orders": [], "subs": []}
            it = np_item(e)
            it["booked_classes"] = hit
            nonpass_booked.append(it)
            continue
        cls = classify_status(g.get("status"))
        it = {**gview(g), "games_idx": g.get("idx"), "games_status": g.get("status"), "status_class": cls}
        if cls == UNKNOWN:
            it["suggestion"] = RETRY_HINT
        nonpass_unbooked.append(it)

    R["amounts"] = {
        "tolerance": tol,
        "A1": {"games_bet_sum": g_bet, "bo_valid_bet_sum": bo_valid, "diff": a1d, "ok": a1_ok},
        "A2": {"games_delta_sum": g_delta, "bo_winlose_sum": bo_wl, "diff": a2d, "ok": a2_ok,
               "unrestored_sub_sum": unrest_sum},
        "bet_amount_column": {"games_bet_sum": g_bet, "bo_bet_amount_sum": bo_ba, "diff": g_bet - bo_ba,
                              "affects_verdict": False},
        "games_rows_missing_numbers": g_num_missing,
        "notes": notes,
    }
    R["per_game_diffs"] = {"count": len(per_game), "out_of_tolerance": len(per_game_bad),
                           "items": per_game}

    def pack(xs):
        return {"count": len(xs), "sum_winlose": sum(x["_winlose"] for x in xs) if xs else 0.0,
                "sum_valid_bet": sum(x["_valid_bet"] for x in xs) if xs else 0.0,
                "items": [brief(x) for x in xs]}

    games_bad_n = len(games_bad)
    R["games"] = {"rows": len(games), "bad_lines": games_bad_n, "bad_line_numbers": games_bad,
                  "source_a": len(A), "non_a": len(nonA)}
    R["classes"] = {
        "main": pack(main), "void": pack(void),
        "zero_unknown": {**pack(zero_unknown),
                         "items": [{**brief(r), "reason": r["_why"], "matched_games": r["_matched_games"]}
                                   for r in zero_unknown]},
        "sub": pack(sub), "unknown": pack(unknown),
        "zero_win_sub": {"count": len(zw_restored) + len(zw_restored_np)},
    }
    R["zero_win_sub_restored"] = {"count": len(zw_restored), "to_nonpass": len(zw_restored_np),
                                  "items": [brief(z) for z in zw_restored],
                                  "items_nonpass": [{**brief(z), "reason": z["_why"]} for z in zw_restored_np],
                                  "note": "全 0 零額單（不構成不結算判別）、局號唯一對到已配對主單：當零贏子單，金額為 0 不影響 A1/A2"}
    R["sub_restored_nonpass"] = {**pack(sub_restored_np),
                                 "items": [{**brief(x), "reason": x["_why"]} for x in sub_restored_np]}
    unconf_matched = [r for r, g in matched_main + matched_void if g["_origin"] == "unconfirmed"]
    R["matched"] = {"count": len(matched_main) + len(matched_void), "main": len(matched_main),
                    "void": len(matched_void), "via_unconfirmed_origin": len(unconf_matched),
                    "items": [{**brief(r), "games_idx": g.get("idx"), "games_name": gname(g),
                               "betid_origin": g["_origin"]} for r, g in matched_main + matched_void]}
    R["sub_restored"] = pack(sub_restored)
    R["sub_unrestored"] = {**pack(sub_unrestored),
                           "items": [{**brief(s), "reason": s["_why"]} for s in sub_unrestored]}
    R["missing_in_bo"] = {"count": len(missing), "items": missing,
                          "note": "定性不變：可能是假 PASS、後台延遲或篩選未涵蓋，需人工判斷"}
    R["partial_missing_ids"] = {"count": len(partial_missing), "items": partial_missing,
                                "note": "已確認來源（bo_betid／bo_betids）部分單號後台查無；獨立於 missing_in_bo"}
    R["extra_in_bo"] = {**pack(extra)}
    R["suspected_stuck_debited"] = {**pack(suspected),
                                    "note": "疑似卡住款已扣款（仍計入 extra_in_bo，金額另列）"}
    R["not_passing_booked"] = {"count": len(nonpass_booked), "items": nonpass_booked,
                               "note": "後台有單即算成立，不擋全平；仍列出供人工知悉（未知狀態款加建議）"}
    R["not_passing_unbooked"] = {"count": len(nonpass_unbooked), "items": nonpass_unbooked,
                                 "note": "非來源 A 款後台查無單，不擋全平；未知狀態款加建議，FAIL 類只列不加建議"}
    R["unconfirmed_origin"] = {"count": len(unconfirmed_list), "items": unconfirmed_list,
                               "note": "只有 betid（來源未確認），對不上不算 missing"}
    R["rounds_mismatch"] = {"count": len(rounds_mismatch), "items": rounds_mismatch}
    R["rounds_unknown"] = {"count": len(rounds_unknown), "items": rounds_unknown}
    R["rounds_parse_failures"] = {"count": len(rounds_bad), "items": rounds_bad}
    R["duplicate_ids_in_games_row"] = {"count": len(dup_in_row), "items": dup_in_row}
    R["shared_ids_across_games"] = {"count": len(shared_ids), "items": shared_ids}

    # 7. all_reconciled
    def add(cond, msg):
        if cond:
            blockers.append(msg)
    add(not A, "games 無來源 A 款，無可對帳")
    add(games_bad_n, f"games.jsonl 壞行 {games_bad_n}")
    add(bo_bad, f"後台標準檔壞行 {len(bo_bad)}")
    add(parse_fail, f"數字解析失敗 {len(parse_fail)} 處")
    add(no_betid, f"無單號非小計列 {len(no_betid)}")
    add(dups, f"重複注單號 {len(dups)}")
    add(unknown, f"未知類別注單 {len(unknown)}")
    add(zero_unknown, f"零額單類型未判定 {len(zero_unknown)}")
    add(missing, f"missing_in_bo {len(missing)}")
    add(partial_missing, f"已確認來源部分單號查無或指到非主單 {len(partial_missing)}")
    add(extra, f"extra_in_bo {len(extra)}")
    add(sub_unrestored, f"子注單所屬局未還原 {len(sub_unrestored)}")
    add(unconfirmed_list, f"注單號來源未確認 {len(unconfirmed_list)}")
    add(rounds_bad, f"輪數欄位存在但解析不了 {len(rounds_bad)}")
    add(rounds_mismatch, f"輪數核對不符 {len(rounds_mismatch)}")
    add(dup_in_row, f"同列重複注單號 {len(dup_in_row)}")
    add(shared_ids, f"同一注單號出現在多個 games 列 {len(shared_ids)}")
    add(g_num_missing, f"games 來源 A 款缺 bet/delta 數字 {len(g_num_missing)}")
    add(per_game_bad, f"逐筆金額差異超過容差 {len(per_game_bad)}")
    add(count_check != "match", {"unverified": "筆數未互驗（page_total 為 null）",
                                 "mismatch": f"筆數不符（page_total={page_total}，濾後 {n_after}）"}.get(count_check, ""))
    add(not a1_ok, f"A1 不平（差 {a1d:+.2f}）")
    add(not a2_ok, f"A2 不平（差 {a2d:+.2f}）")
    R["blockers"] = blockers
    R["all_reconciled"] = not blockers
    return R


# ---------- markdown ----------
def render_md(R):
    a = R["amounts"]
    L = ["## 對帳計算（reconcile_bo.py 確定性輸出）", ""]
    L.append(f"- **all_reconciled：{'是' if R['all_reconciled'] else '否'}**")
    for b in R["blockers"]:
        L.append(f"  - 🔴 {b}")
    if R.get("void_discriminator_missing"):
        L.append("  - ⚠️ 不結算判別未生效：後台檔完全沒有可用的判別欄（bet_type／state／result 或其別名），"
                 "不結算／和局單無法辨識（只警示，不擋全平）")
    bo = R["bo"]
    cc = {"match": "相符", "mismatch": "不符", "unverified": "未互驗"}[bo["count_check"]]
    L += ["", "### 筆數",
          f"- 後台濾後 {bo['rows_after_filter']} 筆（排除小計／總計列 {bo['subtotal_excluded']}），"
          f"page_total={bo['page_total'] if bo['page_total'] is not None else 'null'} → **{cc}**",
          f"- games：{R['games']['rows']} 列，來源 A {R['games']['source_a']}、非來源 A {R['games']['non_a']}",
          f"- 壞行：games {R['games']['bad_lines']}（行 {R['games']['bad_line_numbers']}）／後台 "
          f"{bo['bad_lines']}（行 {bo['bad_line_numbers']}）；數字解析失敗 "
          f"{len(R['number_parse_failures'])}；無單號非小計列 {len(R['no_betid_rows'])}；重複注單號 {len(R['duplicate_betids'])}"]
    c = R["classes"]
    L += ["", "### 分類",
          f"- 主注單 {c['main']['count']}（matched {R['matched']['main']}）；不結算／取消／和局 {c['void']['count']}"
          f"（matched {R['matched']['void']}）；零額單類型未判定 {c['zero_unknown']['count']}；"
          f"子注單 {c['sub']['count']}（掛回 {R['sub_restored']['count']}、所屬局未還原 {R['sub_unrestored']['count']}）；"
          f"未知 {c['unknown']['count']}",
          f"- matched 合計 {R['matched']['count']}（其中以「來源未確認」單號對上 {R['matched']['via_unconfirmed_origin']}）；"
          f"missing_in_bo {R['missing_in_bo']['count']}；已確認來源部分查無 {R['partial_missing_ids']['count']}；"
          f"extra_in_bo {R['extra_in_bo']['count']}（其中疑似卡住款已扣款 {R['suspected_stuck_debited']['count']}）",
          f"- 零贏子單（全 0 零額單）掛回 {R['zero_win_sub_restored']['count']}（掛回非通過款主單 "
          f"{R['zero_win_sub_restored']['to_nonpass']}）；子注單掛回非通過款主單 {R['sub_restored_nonpass']['count']}",
          f"- 非通過款已落單 {R['not_passing_booked']['count']}／後台無單 {R['not_passing_unbooked']['count']}（皆不擋全平）；注單號來源未確認未對上 "
          f"{R['unconfirmed_origin']['count']}；輪數核對不符 {R['rounds_mismatch']['count']}；"
          f"投注額 0 平台 bug {len(R['platform_bug_zero_bet_amount'])}"]
    if R["rounds_unknown"]["count"]:
        L.append(f"- 🔴 **輪數未知 {R['rounds_unknown']['count']} 列**（games 無 rounds_count／rounds_attempted／rounds，"
                 "輪數核對對這些列無效）")
    if R["rounds_parse_failures"]["count"]:
        L.append(f"- 🔴 輪數欄位存在但解析不了 {R['rounds_parse_failures']['count']} 列（與「輪數未知」不同）")
    L += ["", "### 非通過／未知狀態款（資訊用，不擋全平）",
          f"- 後台有單 {R['not_passing_booked']['count']} 款："]
    for it in R["not_passing_booked"]["items"]:
        tag = "未知狀態" if it["status_class"] == UNKNOWN else "非通過"
        bd = "?" if it["bet_diff"] is None else f"{it['bet_diff']:+.2f}"
        dd = "?" if it["delta_diff"] is None else f"{it['delta_diff']:+.2f}"
        other = {k: v for k, v in it.get("booked_classes", {}).items() if v not in ("主注單", "不結算單")}
        L.append(f"  - idx={it['games_idx']} status={it['games_status']!r}（{tag}）bet 差 {bd}、delta 差 {dd}"
                 + (f"；單號對到非主單類別：{other}" if other else "")
                 + (f"；後台查無單號 {it['ids_not_found']}" if it.get("ids_not_found") else "")
                 + (f"；{it['suggestion']}" if it.get("suggestion") else ""))
    L.append(f"- 後台無單 {R['not_passing_unbooked']['count']} 款：")
    for it in R["not_passing_unbooked"]["items"]:
        tag = "未知狀態" if it["status_class"] == UNKNOWN else "非通過"
        L.append(f"  - idx={it['games_idx']} status={it['games_status']!r}（{tag}）"
                 + (f"；{it['suggestion']}" if it.get("suggestion") else ""))
    detail = []
    for tag, key in (("missing_in_bo", "missing_in_bo"), ("已確認來源部分查無或指到非主單", "partial_missing_ids"),
                     ("注單號來源未確認", "unconfirmed_origin")):
        for it in R[key]["items"]:
            detail.append(f"  - {tag} idx={it.get('idx')} {('原因：' + it['reason'] + '；') if it.get('reason') else ''}"
                          f"查無 {it.get('ids_not_found', [])}；在後台但為其他類別 {it.get('ids_in_other_class', {})}")
    for it in R["sub_unrestored"]["items"]:
        detail.append(f"  - 子注單所屬局未還原 betid={it['betid']} round_id={it['round_id']} 原因：{it['reason']}")
    for it in R["classes"]["zero_unknown"]["items"]:
        detail.append(f"  - 零額單類型未判定 betid={it['betid']} round_id={it['round_id']} 原因：{it['reason']}")
    for it in R["extra_in_bo"]["items"]:
        detail.append(f"  - extra_in_bo betid={it['betid']} game={it['game']} round_id={it['round_id']} "
                      f"有效投注 {it['valid_bet']} 輸贏 {it['winlose']}")
    for it in R["rounds_mismatch"]["items"]:
        detail.append(f"  - 輪數核對不符 idx={it['idx']} 預期 {it['expected_rounds']}、games 單號 {it['ids_in_games']}、"
                      f"後台找到 {it['found_in_bo']}、查無 {it['ids_not_found']}")
    for it in R["classes"]["unknown"]["items"]:
        detail.append(f"  - 未知類別注單 betid={it['betid']} round_id={it['round_id']} 有效投注 {it['valid_bet']} "
                      f"投注額 {it['bet_amount']} 輸贏 {it['winlose']}")
    for it in R["duplicate_betids"]:
        detail.append(f"  - 重複注單號 betid={it['betid']}（第 {it['line']} 行）")
    for it in R["number_parse_failures"]:
        detail.append(f"  - 數字解析失敗 第 {it['line']} 行 betid={it['betid']} 欄 {it['field']} 值 {it['value']!r}")
    for it in R["no_betid_rows"]:
        detail.append(f"  - 無單號非小計列 第 {it['line']} 行 game={it['game']} round_id={it['round_id']}")
    if detail:
        L += ["", "### 明細與原因"] + detail
    L += ["", "### 金額（容差 ±%s）" % a["tolerance"],
          f"- A1 games bet {a['A1']['games_bet_sum']:.2f} vs 後台有效投注 {a['A1']['bo_valid_bet_sum']:.2f}，"
          f"差 {a['A1']['diff']:+.2f} → {'平' if a['A1']['ok'] else '不平'}",
          f"- A2 games delta {a['A2']['games_delta_sum']:+.2f} vs 後台輸贏 {a['A2']['bo_winlose_sum']:+.2f}，"
          f"差 {a['A2']['diff']:+.2f} → {'平' if a['A2']['ok'] else '不平'}",
          f"- 投注額欄（不影響判定）games {a['bet_amount_column']['games_bet_sum']:.2f} vs 後台 "
          f"{a['bet_amount_column']['bo_bet_amount_sum']:.2f}，差 {a['bet_amount_column']['diff']:+.2f}",
          f"- 逐筆差異：檢查 {R['per_game_diffs']['count']} 款，超過容差 {R['per_game_diffs']['out_of_tolerance']} 款"]
    for it in R["per_game_diffs"]["items"]:
        if not it["ok"]:
            L.append(f"  - idx={it['idx']} bet 差 {it['bet_diff']:+.2f}、delta 差 {it['delta_diff']:+.2f}")
    for n in a["notes"]:
        L.append(f"- 註：{n}")
    if R["suspected_stuck_debited"]["count"]:
        s = R["suspected_stuck_debited"]
        L.append(f"- 疑似卡住款已扣款 {s['count']} 張，有效投注 {s['sum_valid_bet']:.2f}、輸贏 {s['sum_winlose']:+.2f}")
    return "\n".join(L) + "\n"


def _tolerance(s):
    try:
        v = float(s)
    except ValueError:
        raise argparse.ArgumentTypeError(f"--tolerance 不是數字：{s!r}")
    if not math.isfinite(v) or v < 0:
        raise argparse.ArgumentTypeError(f"--tolerance 必須是有限且 >= 0：{s!r}")
    return v


class _Parser(argparse.ArgumentParser):
    def error(self, message):
        print(f"FATAL: {message}", file=sys.stderr)
        sys.exit(EXIT_FATAL)


def main(argv=None):
    ap = _Parser(description="後台標準檔 vs games.jsonl 對帳計算")
    ap.add_argument("report_dir")
    ap.add_argument("--bo")
    ap.add_argument("--meta")
    ap.add_argument("--out")
    ap.add_argument("--tolerance", type=_tolerance, default=0.01)
    args = ap.parse_args(argv)
    rd = args.report_dir
    bo_path = args.bo or os.path.join(rd, "backoffice", "bo-rows.jsonl")
    meta_path = args.meta or os.path.join(rd, "backoffice", "bo-meta.json")
    out_dir = args.out or os.path.join(rd, "backoffice")
    try:
        gpath = os.path.join(rd, "games.jsonl")
        if not os.path.isfile(gpath):
            raise Fatal(f"找不到 {gpath}")
        games, _gbad_n = load_games_ex(gpath)
        gbad = read_jsonl_numbered(gpath)[1]
        bo_all, bbad = load_bo(bo_path)
        page_total, note = load_meta(meta_path)
        R = reconcile(games, gbad, bo_all, bbad, page_total, note, args.tolerance)
    except Fatal as e:
        print(f"FATAL: {e}", file=sys.stderr)
        return EXIT_FATAL
    os.makedirs(out_dir, exist_ok=True)
    with open(os.path.join(out_dir, "reconcile-calc.json"), "w", encoding="utf-8") as f:
        json.dump(R, f, ensure_ascii=False, indent=2)
    sys.stdout.write(render_md(R))
    return 0


if __name__ == "__main__":
    sys.exit(main())
