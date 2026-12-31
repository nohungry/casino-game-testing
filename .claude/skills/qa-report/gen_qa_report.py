#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
gen_qa_report.py — QA Manager HTML 報告產生器（確定性、site-agnostic）

用法：
  python3 gen_qa_report.py <report_dir> [--input narrative.json] [--out path.html] [--template path.html] [--reviewer 名]

讀 <report_dir>/games.jsonl（必要）、run-meta.json / full-game-list.json（有則用），
把所有「數字、餘額鏈 SVG 曲線、逐款明細表」算出來（不靠人/LLM 心算），
敘述文字（裁決 / 建議 / 案例）由 --input 的 narrative JSON 提供；缺則用資料驅動的預設。
輸出單檔 HTML（CSS inline，可離線開），供 QA Manager 檢視與人工逐筆核對。
"""
import argparse, json, os, re, sys

from report_common import (CLEAN_PASS, CONDITIONAL_PASS, CONDITIONAL_PASS_STATUSES, FAIL, MINUS, NO_SHOT, NO_SHOT_MARK, UNKNOWN, betid_origin,
                           betid_str, bo_wl_of, classify_status, esc, idx_sort_key,
                           is_int, is_passing_family, load_games_ex, money, norm_name, num, signed,
                           status_warnings_html, summarize_games, ambiguity_note, nonclean_note,
                           coverage_check, final_all_green, gate_html, load_game_list_ex, load_run_meta, lkey,
                           narrative_conflicts, narrative_conflicts_html, sanitize_narrative,
                           PASS_CRITERIA_SUMMARY, win_is_estimated, win_kind, game_groups, game_groups_ex,
                           SHOT_COL_NOTE, shot_counts, shot_links_html, shot_listing,
                           FATAL_CHIP, FATAL_NOTE, ROWSTATE_NOTE, coverage_text, not_green_reason, present_level)

sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "..", "..", "scripts"))
import validate_games_jsonl as vg  # noqa: E402


# ---------- 工具 ----------
def load_json(path, default=None, strict=False):
    """讀 JSON。strict=False（內部可選檔：run-meta 等）：失敗回 default。
    strict=True（使用者明確給的 --input）：失敗＝非零碼退出並印錯誤，不退回空 narrative
    （否則會產出「看起來正常、其實沒套到使用者敘述」的報告）。"""
    try:
        with open(path, encoding="utf-8") as f:
            return json.load(f)
    except Exception as e:
        if strict:
            sys.exit(f"ERROR: 無法讀取/解析 {path}：{e}")
        return default


def parse_dt(s):
    """容錯兩種格式：完整 'YYYY-MM-DD HH:MM:SS' 與純 'HH:MM:SS'（time-only 掛在 1900-01-01）。"""
    import datetime
    for fmt in ("%Y-%m-%d %H:%M:%S", "%H:%M:%S"):
        try:
            return datetime.datetime.strptime(str(s).strip(), fmt)
        except Exception:
            continue
    return None


def dur_seconds(start, end):
    """兩個時間字串相差秒數；time-only 且 end<start 視為跨午夜（+24h）；無法解析 → None。"""
    import datetime
    a, b = parse_dt(start), parse_dt(end)
    if a and b:
        d = (b - a).total_seconds()
        if d < 0 and a.year == 1900 and b.year == 1900:  # time-only 跨午夜
            d += 86400
        return d if d >= 0 else None
    return None


def fmt_dur(sec):
    """秒 → 人類可讀時長：Xh Ym / Xm Ys / Xs；None → —。"""
    if sec is None or not num(sec):
        return "—"
    sec = int(round(sec))
    h, rem = divmod(sec, 3600)
    m, s = divmod(rem, 60)
    if h:
        return f"{h}h {m}m"
    if m:
        return f"{m}m {s}s"
    return f"{s}s"


def code_of(g, glist_by_idx, rejects=None):
    """代碼欄：該列自己的 code 優先；否則查 full-game-list（list_idx 優先，無 list_idx 才用 idx）。

    名稱守門：查到的清單名與該列 name 經正規化（NFKC 全半形、去空白、不分大小寫）後不符 →
    **不採用**（代碼留空，不退回 id）並記進 rejects（{idx: (清單名, 列名)}），報告頂端會標出。
    任一邊沒有名稱＝無從比對 → 照用（沒有矛盾證據；與「名稱不符」不同）。
    lobby_idx 不當別名（舊資料有重複）。
    """
    if g.get("code") not in (None, ""):
        return str(g["code"])
    key = lkey(g["list_idx"]) if g.get("list_idx") is not None else lkey(g.get("idx"))
    e = glist_by_idx.get(key) if key is not None else None
    if e and e.get("code"):
        ln, gn = norm_name(e.get("name")), norm_name(g.get("name"))
        if ln and gn and ln != gn:
            if rejects is not None:
                rejects[g.get("idx")] = (e.get("name"), g.get("name"))
        else:
            return str(e["code"])
    return ""     # 不從 id 推：id 是執行序識別，不是代碼來源（被拒或查無一律留空）


def _st_cls(st, fail_cls):
    """明細表狀態 chip 樣式：由唯一分級表決定（乾淨→pass；附條件→cond；非通過→fail_cls；未知→unk）。"""
    k = classify_status(st)
    return {CLEAN_PASS: "pass", CONDITIONAL_PASS: "cond", FAIL: fail_cls, UNKNOWN: "unk"}[k]


# ---------- 餘額鏈 SVG ----------
def build_curve_svg(games):
    pts = [g["after_bal"] for g in games if num(g.get("after_bal"))]
    if len(pts) < 2:
        return None
    X0, X1, YT, YB = 8.0, 1032.0, 24.0, 216.0
    lo, hi = min(pts), max(pts)
    span = (hi - lo) or 1.0
    n = len(pts)

    def X(i):
        return X0 + (X1 - X0) * (i / (n - 1))

    def Y(v):
        return YT + (hi - v) / span * (YB - YT)

    coords = [(round(X(i), 1), round(Y(v), 1)) for i, v in enumerate(pts)]
    stroke = "M " + " L ".join(f"{x},{y}" for x, y in coords)
    fill = (f"M {coords[0][0]},{YB} L " +
            " L ".join(f"{x},{y}" for x, y in coords) +
            f" L {coords[-1][0]},{YB} Z")

    # 大獎標記：delta 最大的正中獎，最多 3 個，且 delta>=5
    win_idx = sorted(
        [i for i, g in enumerate(games) if num(g.get("delta")) and g["delta"] >= 5.0],
        key=lambda i: games[i]["delta"], reverse=True)[:3]
    markers = "".join(
        f'<circle cx="{coords[i][0]}" cy="{coords[i][1]}" r="4" fill="#fff" stroke="#A8650A" stroke-width="2"/>'
        for i in win_idx if i < len(coords))
    big = [(f"g{games[i].get('idx')}", games[i].get("name", ""), games[i]["delta"]) for i in win_idx]

    svg = f'''<svg viewBox="0 0 1040 240" preserveAspectRatio="none" role="img" aria-label="{n} 筆餘額鏈曲線">
  <defs><linearGradient id="fill" x1="0" y1="0" x2="0" y2="1">
    <stop offset="0%" stop-color="#0E7A57" stop-opacity="0.16"/><stop offset="100%" stop-color="#0E7A57" stop-opacity="0.01"/>
  </linearGradient></defs>
  <line x1="8" y1="24" x2="1032" y2="24" stroke="#DCE3E9" stroke-width="1"/>
  <line x1="8" y1="120" x2="1032" y2="120" stroke="#ECF0F3" stroke-width="1"/>
  <line x1="8" y1="216" x2="1032" y2="216" stroke="#DCE3E9" stroke-width="1"/>
  <path d="{fill}" fill="url(#fill)" stroke="none"/>
  <path d="{stroke}" fill="none" stroke="#0E7A57" stroke-width="1.6" stroke-linejoin="round" stroke-linecap="round"/>
  {markers}
  <circle cx="{coords[0][0]}" cy="{coords[0][1]}" r="3.5" fill="#13212B"/>
  <circle cx="{coords[-1][0]}" cy="{coords[-1][1]}" r="3.5" fill="#BC392C"/>
</svg>'''
    return {"svg": svg, "start": pts[0], "end": pts[-1], "n": n, "big": big}


# ---------- 缺陷登記表 ----------
# 🔴 這一節的存在理由：報告原本只有「建議與後續」，那是**行動建議**不是**缺陷清單**。
#    QA 要拿去回報的東西需要：編號／嚴重度／歸屬側／重現／證據指標／狀態。
#    narrative["defects"] 缺席時整節不輸出（舊 run 不受影響），章節編號由 renumber_sections 動態補。
_SEV_ORDER = {"P1": 0, "P2": 1, "P3": 2}


def _sev_valid(v):
    return str(v or "").strip().upper() in _SEV_ORDER


def _sev_cls(v):
    """有效嚴重度 → 大寫 P1/P2/P3；無效（含缺填）**原值回傳**，不再靜默改成 P3。"""
    if _sev_valid(v):
        return str(v).strip().upper()
    return str(v).strip() if str(v or "").strip() else "（未填）"


def _sev_chip(v):
    """嚴重度 chip：有效 → 既有 p1/p2/p3 樣式；無效 → 顯示原值並加紅標。"""
    c = _sev_cls(v)
    if _sev_valid(v):
        return f'<span class="chip {c.lower()}">{esc(c)}</span>'
    return ('<span class="chip sev-bad" style="background:#BC392C;color:#fff">'
            f'⚠ 無效嚴重度：{esc(c)}</span>')


_UNVERIFIED_TAG = "敘述者填寫，未經機械驗證"


def build_defects(nar, unverified=False):
    """回傳 (full 版整節 HTML, simple 版彙總表 HTML)；無 defects 時兩者皆為空字串。
    unverified=True（notgreen）：缺陷清單是敘述者填寫的，加註「未經機械驗證」。"""
    ds = nar.get("defects") or []
    if not ds:
        return "", ""
    # 無效嚴重度排最前（rank -1），讓它先被看到而不是沉在 P3 裡
    ds = sorted(ds, key=lambda d: (_SEV_ORDER.get(_sev_cls(d.get("sev")), -1), str(d.get("id", ""))))

    # --- 彙總表（兩個版本共用）---
    sum_rows = "".join(
        "<tr>"
        f'<td><span class="chip id">{esc(d.get("id", ""))}</span></td>'
        f'<td>{_sev_chip(d.get("sev"))}</td>'
        f'<td>{esc(d.get("side", ""))}</td>'
        f'<td>{esc(d.get("title", ""))}</td>'
        f'<td class="n">{esc(d.get("scope", ""))}</td>'
        f'<td>{esc(d.get("status", ""))}</td>'
        "</tr>" for d in ds)
    sum_tbl = ('<table class="dfx-sum"><thead><tr>'
               "<th>編號</th><th>嚴重度</th><th>歸屬側</th><th>缺陷</th>"
               '<th class="n">範圍</th><th>狀態</th>'
               f"</tr></thead><tbody>{sum_rows}</tbody></table>")

    # --- 逐項卡片（只有 full 版）---
    fields = (("observed", "現象"), ("repro", "重現"), ("evidence", "證據"),
              ("control", "決定性對照組"), ("excluded", "我方已排除"), ("note", "備註"))
    cards = []
    for d in ds:
        sev = _sev_cls(d.get("sev"))
        dl = "".join(f"<dt>{lab}</dt><dd>{d[k]}</dd>" for k, lab in fields if d.get(k))
        cards.append(
            f'<div class="dfx s-{sev.lower() if _sev_valid(sev) else "bad"}"><div class="dfx-h">'
            f'<span class="chip id">{esc(d.get("id", ""))}</span>'
            f'<h4>{esc(d.get("title", ""))}</h4>'
            f'{_sev_chip(d.get("sev"))}'
            f'<span class="chip side">{esc(d.get("side", "未分類"))}</span>'
            + (f'<span class="chip st">{esc(d["status"])}</span>' if d.get("status") else "")
            + f"</div><dl>{dl}</dl></div>")

    intro = nar.get("defects_note") or ""
    if unverified:
        intro = f"<b>{_UNVERIFIED_TAG}</b>" + (f"　{intro}" if intro else "")
        sum_tbl = f'<p class="n" style="font-size:12px;color:#4a5058"><b>{_UNVERIFIED_TAG}</b></p>' + sum_tbl
    sec = ('  <section>\n'
           '    <div class="sec-head"><span class="sec-no">00</span><h2>缺陷清單 — 可直接回報</h2>'
           '<span class="en">Defect Register</span></div>\n'
           + (f'    <div class="callout">{intro}</div>\n' if intro else "")
           + f"    {sum_tbl}\n    " + "".join(cards) + "\n  </section>\n")
    return sec, sum_tbl


def renumber_sections(html):
    """章節編號在模板裡是寫死的；缺陷節是條件輸出，所以組版後依文件順序重編。"""
    n = [0]

    def rep(_m):
        n[0] += 1
        return f'<span class="sec-no">{n[0]:02d}</span>'
    return re.sub(r'<span class="sec-no">\d+</span>', rep, html)


# ---------- 主流程 ----------
def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("report_dir")
    ap.add_argument("--input", default=None)
    ap.add_argument("--out", default=None)
    ap.add_argument("--template", default=None)
    ap.add_argument("--reviewer", default=None)
    ap.add_argument("--variant", choices=("full", "simple"), default="full",
                    help="full＝官方完整版（裁決/指標/餘額鏈/明細/建議）；simple＝精簡核對版（摘要卡+結論+含注單號明細表）")
    a = ap.parse_args()

    rd = a.report_dir.rstrip("/")
    games_path = os.path.join(rd, "games.jsonl")
    if not os.path.exists(games_path):
        sys.exit(f"ERROR: 找不到 {games_path}（請先跑 run）")
    # 載入 + 欄位正規化（report_common：壞行容錯、別名補 canonical 欄）
    vres = vg.safe_validate(rd)               # 格式驗證（只認 schema_version=2，缺／錯＝致命）；例外＝紅燈
    games, bad_lines = load_games_ex(games_path)
    games = sorted(games, key=idx_sort_key)   # idx 為 null/缺欄的列排最後，不崩潰
    SHOT_LISTING = shot_listing(rd)       # 每份報告只 listdir 一次，分級、連結與計數共用
    summ = summarize_games(games, bad_lines, report_dir=rd, listing=SHOT_LISTING)  # 統計／覆蓋率：同款取最後一次（retest_of 鏈）、逐款取最差分級；餘額鏈與明細用全部列
    eff = summ["eff"]
    rt_info = {"superseded": summ["superseded"]}
    meta = load_run_meta(os.path.join(rd, "run-meta.json"))   # 壞檔／非 object → {}（驗證器已判致命）
    try:
        glist_raw, unenum = load_game_list_ex(os.path.join(rd, "full-game-list.json"))
        glist = glist_raw or []
    except ValueError as e:
        sys.exit(f"ERROR: {e}")
    glist_by_idx = {lkey(g.get("idx")): g for g in glist if lkey(g.get("idx")) is not None}
    covg = coverage_check(games, glist_raw, meta, unenumerable=unenum)
    if a.input is None:
        nar = {}
    else:
        # 有給 --input（含空字串）就必須讀到 JSON object；null／[]／0／"" 都不准靜默當成 {}
        nar = load_json(a.input, strict=True)
        if not isinstance(nar, dict):
            sys.exit(f"ERROR: --input {a.input!r} 頂層必須是 JSON object，實際是 {type(nar).__name__}")
        nar = sanitize_narrative(nar)    # 輸入邊界：writer 十個 HTML 欄位只留無屬性 b／code／i／br（見 report_common）
    tpl_path = a.template or os.path.join(os.path.dirname(os.path.abspath(__file__)), "qa-report-template.html")
    template = open(tpl_path, encoding="utf-8").read()
    reviewer = a.reviewer or nar.get("reviewer") or "QA"

    # X-131 (4)：ok 級 `alerts` 兩版**無條件**渲染（發現若只寫在 verdict.paragraphs[1:]，簡版只取 [0] 會靜默吃掉它）。
    # 非 ok 級：notgreen 搬到「敘述者補充」區塊（不得靜默消失）、fatal 整份敘述不採用（見下方白名單區塊）。
    alerts = [x for x in (nar.get("alerts") or []) if str(x).strip()]
    alerts_html = ("".join(f"<li>{x}</li>" for x in alerts)) if alerts else ""
    defects_sec, defects_tbl = build_defects(nar)

    # X-131 (1)：注單號那句斷言只有在真的有後台注單號時才成立。
    _orig = [betid_origin(g) for g in games]
    n_bo_id = sum(1 for o in _orig if o == "bo")
    n_ingame_id = sum(1 for o in _orig if o == "ingame")
    if n_bo_id and not n_ingame_id:
        betid_caption = "注單號＝後台「注單」欄，多注單以逗號分隔"
    elif n_bo_id and n_ingame_id:
        betid_caption = (f"注單號：{n_bo_id} 筆為後台「注單」欄（多注單以逗號分隔）；"
                         f"另 {n_ingame_id} 筆為遊戲端注單號，非後台注單欄")
    elif n_ingame_id:
        betid_caption = "此欄為遊戲端注單號，非後台「注單」欄（本 run 未做後台對帳釘回）"
    else:
        # 一列 id 都沒有 ⇒ 該欄全空，原句只是空話而非假陳述。
        # 保留原文，讓「沒有 id 的 run」在回歸中維持逐位元相同（不為了整齊去動無關的 run）。
        betid_caption = "注單號＝後台「注單」欄，多注單以逗號分隔"
    # 只有「純遊戲端 id」的 run 才改導言措辭；其餘一律保留原文，避免波及無關的 run。
    betid_ingame_only = bool(n_ingame_id and not n_bo_id)

    # ---- 指標 ----
    # 🔴 X-134：`total` 是**執行列數**不是款數。兩者過去被混用（全檔多處把 total 標成「款」），
    #   在重試少的 run 上剛好相等所以看不出來；qt-20260915-1825 有 56 列重試、全庫 1,572 款，
    #   而報告顯示「1,307」⇒ 讀者會以為那就是遊戲總數。三個分母必須分開命名。
    total = len(games)
    lib_total = len(glist)                                   # 全庫款數（full-game-list.json）；缺則 0
    list_idx_bad = bool(covg.get("list_idx_bad"))            # 清單項 idx 缺／壞／重複：分母不可信，報告不顯示「/清單款數」
    lib_show = 0 if list_idx_bad else lib_total             # 顯示用：不可信時當作沒有清單（JSON 的 library_total 仍給原值）
    n_eff = summ["games"]                                    # 統計比率的分子分母同一集合：不重複款數（重測取代後、逐款取最差）
    sup_note = f"（{rt_info['superseded']} 列被重測取代）" if rt_info["superseded"] else ""
    # 🔴 X-134：`total` 是**執行列數**不是款數；款數一律是 summ["games"]（game_key 去重，四支工具同口徑）。
    games_distinct = summ["games"]
    games_covered = sum(1 for v in summ["grades"] if v in (CLEAN_PASS, CONDITIONAL_PASS))
    n_retry_rows = rt_info["superseded"]                     # 重試列數＝實際被採用的 retest 連結數
    npass = summ[CLEAN_PASS]
    ncond = summ[CONDITIONAL_PASS]
    nfail = summ[FAIL]
    nunk = summ[UNKNOWN]
    nnoshot = summ[NO_SHOT]            # 下注成立但缺截圖的款：不計入通過、不算異常
    nnoshot_rows = summ["row_" + NO_SHOT]
    noshot_ids = summ["noshot_ids"]

    def noshot_div(g):
        return f'<div class="noshot" style="color:#A8650A;font-size:12px">{NO_SHOT_MARK}</div>' if id(g) in noshot_ids else ""

    abnormal = nfail + nunk            # 異常＝非通過＋未知；附條件通過另列、不算異常
    all_green = final_all_green(summ, vg.blocks_green(vres), covg)   # 狀態全綠 ∧ 驗證器不擋 ∧ 覆蓋不擋 ∧ 無非整數 idx
    level = present_level(all_green, vres)          # ok｜notgreen｜fatal：頂端呈現分級（全綠不變；不綠不得維持綠色／通過字樣）
    ng_reason = not_green_reason(vres, covg)
    cov_txt = coverage_text(covg, level)
    narr_conflicts = narrative_conflicts(nar, all_green)             # N3：敘述與判定矛盾→頂端紅警示（不影響 all_green）
    # ---- 敘述輸入的白名單（非 ok 級別）：頂端只放產生器內容，不靠「過濾敘述者字樣」----
    #   notgreen：title／title_simple／sub／verdict（chips、paragraphs）／alerts 一律不採用；paragraphs 下移到「敘述者補充」區塊；
    #             method／summary／evidence／recommendations／defects 照原位置。
    #   fatal：整份敘述輸入都不採用（只印一行說明）。ok：全部照舊。
    nar_given = bool(nar)
    supp_paras, supp_alerts, narr_dropped = [], [], False
    _NG_ALLOW = ("paragraphs", "alerts", "method", "summary", "evidence_note", "recommendations",
                 "defects", "defects_note", "evidence_shots")
    if level == "fatal":
        narr_dropped, narr_conflicts, nar = nar_given, [], {}
        reviewer = a.reviewer or "QA"
        defects_sec, defects_tbl = build_defects(nar)
    elif level == "notgreen":
        _v = nar.get("verdict") if isinstance(nar.get("verdict"), dict) else {}
        supp_paras = [p for p in (_v.get("paragraphs") or []) if str(p).strip()]
        supp_alerts = list(alerts)
        # 白名單（不是剔除清單）：只採用這些鍵；標頭欄位（brand／date／time_range／reviewer／site／account／viewport）、
        # title／title_simple／sub／chips／verdict 與所有未知鍵一律忽略，標頭值只用 run-meta／資料／CLI。
        nar = {k: v for k, v in nar.items() if k in _NG_ALLOW}
        reviewer = a.reviewer or "QA"
        defects_sec, defects_tbl = build_defects(nar, unverified=True)
    if level != "ok":
        alerts = []
        alerts_html = ""
    _GREY_BOX = ('background:#F0F1F3;border:1px solid #D3D6DB;border-left:4px solid #8A919B;color:#4a5058;'
                 'padding:8px 14px;margin:10px 0;border-radius:4px;font-size:13px')
    supp_html = ("" if not (supp_paras or supp_alerts) else
                 f'<div class="nar-supp" style="{_GREY_BOX}"><b>敘述者補充（未經機械驗證，以上方判定為準）</b>'
                 + "".join(f"<p>{p}</p>" for p in supp_paras)
                 + (("<ul>" + "".join(f"<li>{x}</li>" for x in supp_alerts) + "</ul>") if supp_alerts else "")
                 + "</div>")
    # 「通過類款數·全庫」分母白名單：覆蓋不擋、或覆蓋原因碼僅 missing／zero_ran 時才顯示 N/M；其餘只顯示分子並註明無分母
    _cov_codes = {x["code"] for x in covg["reason_codes"]}
    den_ok = bool(lib_show) and (not covg["blocks"] or _cov_codes <= {"missing", "zero_ran"})
    _lset = {lkey(e.get("idx")) for e in (glist or []) if isinstance(e, dict)} - {None}
    if den_ok:       # 有分母時分子一律只算清單內的款（替補／清單外款不得進分子；ok 級也一樣，免得 2/1、3/2）
        _eff = summ["eff"]
        covered_show = sum(1 for ps, gr in zip(game_groups(_eff), summ["grades"])
                           if gr in (CLEAN_PASS, CONDITIONAL_PASS)
                           and any(is_int(_eff[i].get("list_idx")) and _eff[i].get("list_idx") in _lset for i in ps))
    else:
        covered_show = games_covered
    if lib_show and not den_ok:
        covered_txt, covered_lab_sfx = f"{covered_show}（覆蓋不完整，無分母）", ""
    else:
        covered_txt = f"{covered_show}/{lib_show}" if lib_show else str(covered_show)
        covered_lab_sfx = ""
    covered_label = "通過類款數（含附條件）" + ("·全庫" if den_ok else "")
    code_rejects = {}
    for g in games:
        code_of(g, glist_by_idx, code_rejects)
    extra_html = ""
    if code_rejects:
        sample = "、".join(f"idx {esc(k)}（清單「{esc(a)}」≠ 紀錄「{esc(b)}」）" for k, (a, b) in list(code_rejects.items())[:5])
        extra_html += ('<div style="background:#FBF0DC;border:1px solid #EBCF92;border-left:4px solid #A8650A;color:#6e430a;'
                       'padding:10px 14px;margin:10px 0;border-radius:4px;font-size:13.5px">'
                       f'<b>{len(code_rejects)} 列的清單代碼因遊戲名稱不符未採用（代碼欄留空）</b>：{sample}'
                       f'{"…" if len(code_rejects) > 5 else ""}。清單與本次紀錄的編號可能不是同一套。</div>')
    if list_idx_bad:
        extra_html += ('<div style="background:#F0F1F3;border:1px solid #D3D6DB;border-left:4px solid #8A919B;color:#4a5058;'
                       'padding:8px 14px;margin:10px 0;border-radius:4px;font-size:13px">'
                       '<b>清單編號有誤，分母不可信</b>：全庫清單的 idx 有缺／壞／重複，本報告不顯示「款數/清單款數」分母，'
                       '覆蓋率亦不可信（見上方覆蓋提示）。</div>')
    if rt_info["superseded"]:
        extra_html += ('<div style="background:#F0F1F3;border:1px solid #D3D6DB;border-left:4px solid #8A919B;color:#4a5058;'
                       'padding:8px 14px;margin:10px 0;border-radius:4px;font-size:13px">'
                       f'{rt_info["superseded"]} 列被重測列取代：統計與覆蓋率同款取最後一次；明細表與餘額鏈仍列全部列。</div>')
    if nonclean_note(summ):
        extra_html += ('<div style="background:#F0F1F3;border:1px solid #D3D6DB;border-left:4px solid #8A919B;color:#4a5058;padding:8px 14px;margin:10px 0;border-radius:4px;font-size:13px">' + esc(nonclean_note(summ)) + '</div>')
    if ambiguity_note(summ):
        extra_html += ('<div style="background:#F0F1F3;border:1px solid #D3D6DB;border-left:4px solid #8A919B;color:#4a5058;padding:8px 14px;margin:10px 0;border-radius:4px;font-size:13px">' + esc(ambiguity_note(summ)) + '</div>')
    warn_html = (narrative_conflicts_html(narr_conflicts) + vg.banner_html(vres) + gate_html(covg)
                 + extra_html + status_warnings_html(summ, bad_lines)
                 + (f'<div style="{_GREY_BOX}">敘述輸入因資料致命未採用</div>' if narr_dropped else ""))
    deltas = [g["delta"] for g in games if num(g.get("delta"))]
    net = round(sum(deltas), 2) if deltas else None

    # 中獎分兩類（不得把推定寫成「觀察到」）：畫面讀到（win 為觀測值且 >0）／依餘額推定（win 讀不到或來源不明，
    # 結算後 > 下注前 − 注額）。分類規則與依據句見 report_common.win_kind。
    kinds = [win_kind(g) for g in games]
    wins_observed = sum(1 for k, _ in kinds if k == "observed")
    wins_inferred = sum(1 for k, _ in kinds if k == "inferred")
    wins = wins_observed + wins_inferred           # JSON 舊鍵 wins 保留（兩類合計）；新鍵分開給
    basis_of = {id(g): b for g, (k, b) in zip(games, kinds) if k == "inferred"}
    # 中獎值為推估的款數（est_win 有值／win 與 est_win 並存／自標 win_is_estimate）：以「款」計（同款多列只算一次），不影響全綠
    _grp, _amb = game_groups_ex(games)
    est_win_games = sum(1 for ps in _grp if any(win_is_estimated(games[p]) for p in ps))
    est_win_text = f"{est_win_games} 款中獎值為推估（待後台對帳）"

    # ---- 餘額鏈斷點（X-141：往前帶錨點，不再對 null 列靜默跳過）----
    # 🔴 舊版比對「嚴格相鄰兩列」，任一列的 after_bal/before_bal 非數就跳過。
    #    本檔實測 33 列非數 ⇒ 48 對比對被跳過。真實斷點若緊接在 null 列之後會被**無聲遮蔽**。
    # 🔴 方向澄清（我原本想反了）：跳過才是「靜默假設 null 列沒動錢」；
    #    往前帶不會製造假陰性 —— null 列若動了錢，段後第一列就會對不上錨點而**冒出**斷點。
    #    代價只是斷點的**歸屬位置**變模糊（可能落在 anchor_idx+1 .. 本列之間）,
    #    故一併輸出 anchor_idx 與跨越列數，讓讀者知道範圍。
    # 🔴 錨點**只用 after_bal**：不退用同列的 before_bal —— 那等於斷言該列自身零資金移動，
    #    對 BET_NOT_PLACED 成立、對一般列不成立（audit.x1.py 的舊寫法有此問題）。
    breaks, break_rows = [], []
    anchor = None          # 最後一個可用的 after_bal
    anchor_idx = None
    spanned = 0            # 自錨點以來跨過幾列（沒有可用 after_bal 的列）
    # N4：idx 非整數（null／float／bool／字串／缺）的列不進餘額鏈（已排序，整數 idx 列保持 idx 序）
    chain_games = [g for g in games if is_int(g.get("idx"))]
    for g in chain_games:
        b1 = g.get("before_bal")
        if anchor is not None and num(b1) and abs(b1 - anchor) > 0.001:
            breaks.append(g.get("idx"))
            break_rows.append({"idx": g.get("idx"), "anchor_idx": anchor_idx,
                               "spanned_rows": spanned,
                               "anchor_after_bal": anchor, "before_bal": b1,
                               "diff": round(b1 - anchor, 4)})
        a1 = g.get("after_bal")
        if num(a1):
            anchor, anchor_idx, spanned = a1, g.get("idx"), 0
        else:
            spanned += 1
    nbreak = len(breaks)
    n_break_spanning = sum(1 for r in break_rows if r["spanned_rows"] > 0)

    # 截圖張數只認「列上引用且檔案有效」的不重複檔；目錄內未被引用的另計（不再數目錄裡全部檔案）
    nshots, nshots_unref = shot_counts(rd, games)

    start_bal = next((g["before_bal"] for g in chain_games if num(g.get("before_bal"))), None)
    end_bal = next((g["after_bal"] for g in reversed(chain_games) if num(g.get("after_bal"))), None)
    total_bet = round(sum(g["bet"] for g in games if num(g.get("bet"))), 2)

    spins = sorted(g["spin_time"] for g in games if g.get("spin_time"))
    has_time = bool(spins)

    # ---- meta ----
    lobby_url = meta.get("lobby_url", "")
    host = re.sub(r"^https?://", "", lobby_url).split("/")[0] if lobby_url else nar.get("site", "")
    plat = ""
    m = re.search(r"gamePlatformId=(\d+)", lobby_url)
    if m:
        plat = f"gamePlatformId={m.group(1)}"
    brand_disp = meta.get("display_name") or meta.get("brand") or nar.get("brand", "")
    account = meta.get("account", nar.get("account", ""))
    viewport = meta.get("viewport")
    if isinstance(viewport, list) and len(viewport) == 2:
        vp = f"{viewport[0]}×{viewport[1]}"
    elif isinstance(viewport, str) and viewport.strip():
        vp = viewport.strip().replace("x", "×")   # run-meta 也可能寫成字串 "1908x912"
    else:
        vp = nar.get("viewport", "")
    date_s = nar.get("date", "")
    if not date_s and has_time and re.match(r"^\d{4}-\d{2}-\d{2}", spins[0]):
        date_s = spins[0][:10]
    meta_start = meta.get("started_at") or meta.get("start_time")  # run-meta 實際鍵為 started_at
    if not date_s and meta_start:
        m2 = re.match(r"^(\d{4})-?(\d{2})-?(\d{2})", str(meta_start))
        if m2:
            date_s = "-".join(m2.groups())

    def _hhmm(ts):
        """取 HH:MM：完整 datetime 切 [11:16]；純 HH:MM:SS 取前 5 碼。

        日期與時間的分隔可為空格或 ISO 的 'T'（runner 寫的是 ISO，舊版只認空格，
        會讓時段顯示成 '2026- – 2026-'）。
        """
        ts = str(ts).strip()
        return ts[11:16] if re.match(r"^\d{4}-\d{2}-\d{2}[ T]", ts) else ts[:5]

    time_range = nar.get("time_range", "")
    if not time_range and has_time:
        time_range = f"{_hhmm(spins[0])} – {_hhmm(spins[-1])}"

    title = nar.get("title") or f"{brand_disp} 功能測試報告 — QA Manager Review"

    # ---- 精簡核對版（--variant simple）：摘要卡 + 核對結論 + 含注單號明細表 ----
    if a.variant == "simple":
        stitle = nar.get("title_simple") or f"{brand_disp} 功能測試 — 精簡核對版"
        sok = all_green
        n_betid = sum(1 for g in games if betid_str(g))
        has_bo_gn = any(g.get("bo_gamename") for g in games)  # 對帳釘回的後台遊戲名（舊 run 無此欄→整欄隱藏）
        wls = [v for v in (bo_wl_of(g) for g in games) if num(v)]
        wl_total = round(sum(wls), 2) if wls else None
        concl = (nar.get("verdict", {}).get("paragraphs") or [
            f"共 <b>{total} 列</b>"
            + (f"（{games_distinct} 款）" if games_distinct is not None else "")
            + f"，<b>{npass} 款乾淨通過</b>" + (ROWSTATE_NOTE if level == "notgreen" else "")
            + (f"、附條件通過 {ncond} 款" if ncond else "")
            + (f"、缺截圖 {nnoshot} 款（不計入通過）" if nnoshot else "")
            + f"、異常 {abnormal} 款；"
            "逐列見下方明細表"
            + (f"，其中 {n_betid} 列已記後台注單號可逐筆對單" if n_betid else "") + "。"])[0]
        if level == "fatal":      # 致命：不得出現任何通過數字；逐列仍列出但不可採信
            concl = f"<b>{FATAL_NOTE}</b>：{esc(ng_reason)}。共 {total} 列。"
        elif level == "notgreen":
            concl = f"<b>不算全綠：{esc(ng_reason)}</b>。" + concl
        srows = []

        def infer_div(g):
            b_ = basis_of.get(id(g))
            return f'<div class="est">推定中獎：{esc(b_)}</div>' if b_ else ""
        for g in games:
            st = g.get("status", "?")
            st_cls = _st_cls(st, fail_cls="fail")
            if level == "fatal" and st_cls == "pass":      # 致命：PASS 的綠色降級為中性，並明寫未驗證
                st_cls, st = "skip", f"{st}（未驗證）"
            elif id(g) in noshot_ids:      # 缺截圖的通過列不用綠色
                st_cls = "cond"
            d = g.get("delta")
            d_cls = "pos" if (num(d) and d > 0) else ("neg" if (num(d) and d < 0) else "")
            wl = bo_wl_of(g)
            wl_cls = "pos" if (num(wl) and wl > 0) else ("neg" if (num(wl) and wl < 0) else "")
            srows.append(
                "<tr>"
                f'<td class="n">{esc(g.get("idx"))}</td>'
                f'<td class="n">{esc(code_of(g, glist_by_idx))}</td>'
                f'<td class="game">{esc(g.get("name"))}</td>'
                + (f'<td class="game">{esc(g.get("bo_gamename") or MINUS)}</td>' if has_bo_gn else "")
                + f'<td class="n">{esc(g.get("bet")) if num(g.get("bet")) else ""}</td>'
                f'<td class="n">{money(g.get("before_bal"))}</td>'
                f'<td class="n">{money(g.get("after_bal"))}</td>'
                f'<td class="n {d_cls}">{signed(d)}</td>'
                f'<td class="n {wl_cls}">{signed(wl) if num(wl) else ""}</td>'
                f'<td class="t">{esc(g.get("spin_time") or "")}</td>'
                f'<td class="bid">{esc(betid_str(g))}</td>'
                f'<td><span class="st {st_cls}">{esc(st)}</span>{noshot_div(g)}</td>'
                f'<td class="shots">{shot_links_html(rd, g, SHOT_LISTING)}</td>'
                f'<td class="note">{esc(g.get("note") or "")}{infer_div(g)}</td>'
                "</tr>")
        sub_bits = " · ".join(esc(b) for b in (host, account, date_s, time_range, reviewer) if b)
        kpis = [("覆蓋率（跑過款/清單款）", esc(cov_txt), "neg" if covg["blocks"] else "")] + ([(covered_label + (ROWSTATE_NOTE if level == "notgreen" else ""),
                   covered_txt, "")]
                if (games_covered is not None and level != "fatal") else []) + [
            ("執行列", (f"{total}（含 {n_retry_rows} 列重試）" if n_retry_rows
                      else f"{total}（同款重複執行 {summ['dup_rows']} 列，以最後一次為準）" if summ["dup_rows"] else str(total)), ""),
        ] + ([("通過統計", "致命：不顯示（資料無法驗證）", "neg")] if level == "fatal" else [
            ("乾淨通過" + sup_note + (ROWSTATE_NOTE if level == "notgreen" else ""), f"{npass}/{n_eff}", "pos" if sok else ""),
            ("附條件通過", str(ncond), "neg" if ncond else ("pos" if sok else "")),
            ("異常（非通過＋未知）", str(abnormal), "neg" if abnormal else ("pos" if sok else "")),
        ] + ([("缺截圖（不計入通過）", str(nnoshot), "neg")] if nnoshot else [])) + [
            ("投注合計", money(total_bet), ""),
            ("淨輸贏 delta", signed(net) if num(net) else "—",
             "neg" if (num(net) and net < 0) else ("pos" if sok else "")),
            ("已記注單號", f"{n_betid} 列", ""),
        ]
        if wl_total is not None:
            kpis.append(("後台輸贏合計", signed(wl_total), "neg" if wl_total < 0 else ("pos" if sok else "")))
        kpi_html = "".join(f'<span>{esc(k)} <b class="{c}">{v}</b></span>' for k, v, c in kpis)
        css = (
            ":root{--bd:#d8dde3;--mut:#6b7785;--pos:#0E7A57;--neg:#c0392b;--head:#1f2d3a}"
            "*{box-sizing:border-box}"
            'body{margin:0;padding:18px 20px;font:14px/1.5 -apple-system,"Segoe UI","Noto Sans CJK TC",sans-serif;color:#1f2d3a;background:#f4f6f8}'
            "h1{font-size:18px;margin:0 0 4px}"
            ".sub{color:var(--mut);font-size:13px;margin-bottom:10px}"
            ".est{color:#6b7785;font-style:italic}"
            ".kpi{display:flex;gap:18px;flex-wrap:wrap;margin-bottom:10px;font-size:13px}.kpi b{font-size:15px}"
            + (".alerts{background:#fff8e6;border:1px solid #e3c766;border-left:4px solid #c8860a;"
               "padding:8px 14px 8px 30px;margin:-6px 0 14px;font-size:13.5px}"
               ".alerts ul{margin:0;padding-left:4px}.alerts li{margin:2px 0}" if alerts_html else "")
            + ".concl{background:#fff;border:1px solid var(--bd);border-left:4px solid var(--pos);"
            "padding:10px 14px;margin-bottom:14px;font-size:13.5px}"
            ".concl.notgreen{border-left-color:#c8860a}.concl.fatal{border-left-color:var(--neg)}"
            "table{width:100%;border-collapse:collapse;background:#fff;table-layout:auto}"
            "thead th{position:sticky;top:0;background:var(--head);color:#fff;padding:8px 9px;"
            "text-align:left;font-weight:600;white-space:nowrap;z-index:2}"
            "td{padding:7px 9px;border-bottom:1px solid var(--bd);vertical-align:top}"
            "tbody tr:nth-child(even){background:#f7f9fb}"
            ".n{text-align:right;white-space:nowrap;font-variant-numeric:tabular-nums}"
            ".t{white-space:nowrap;color:#333}.game{font-weight:600;min-width:150px}"
            ".bid{font-family:ui-monospace,Menlo,Consolas,monospace;font-size:11px;color:#475}"
            ".note{color:var(--mut);font-size:12px;min-width:160px}"
            ".pos{color:var(--pos);font-weight:600}.neg{color:var(--neg);font-weight:600}"
            ".st{display:inline-block;padding:1px 8px;border-radius:10px;font-size:12px;font-weight:600;white-space:nowrap}"
            ".st.pass{background:#e2f5ec;color:var(--pos)}.st.fail{background:#fbe5e2;color:var(--neg)}"
            ".st.skip{background:#eef0f2;color:var(--mut)}"
            ".st.cond{background:#FBF0DC;color:#A8650A}.st.unk{background:#BC392C;color:#fff}"
            "footer{margin-top:12px;color:var(--mut);font-size:12px}"
            # 缺陷彙總表（精簡版自帶樣式，與 full 版模板 CSS 各自獨立）
            "h2.dfx-t{font-size:15px;margin:18px 0 8px}"
            ".dfx-sum{width:100%;border-collapse:collapse;font-size:13px;margin-bottom:8px}"
            ".dfx-sum th,.dfx-sum td{border-bottom:1px solid #e3e6e8;padding:6px 10px;text-align:left}"
            ".dfx-sum th{color:var(--mut);font-weight:600;font-size:12px}"
            ".dfx-sum td.n{text-align:right;white-space:nowrap}"
            ".chip{display:inline-block;padding:1px 8px;border-radius:10px;font-size:11px;font-weight:600;white-space:nowrap}"
            ".chip.id{background:#13212B;color:#fff}.chip.p1{background:#fbe5e2;color:var(--neg)}"
            ".chip.p2{background:#fdf0dc;color:#A8650A}.chip.p3{background:#eef0f2;color:var(--mut)}")
        doc = (
            '<!doctype html><html lang="zh-Hant"><head><meta charset="utf-8">'
            '<meta name="viewport" content="width=device-width,initial-scale=1">'
            f"<title>{esc(stitle)}</title><style>{css}</style></head><body>"
            f"<h1>{esc(stitle)}</h1>"
            f'<div class="sub">{sub_bits}</div>'
            f'<div class="kpi">{kpi_html}</div>'
            f'<div class="sub">中獎：畫面讀到 {wins_observed} 列／依餘額推定 {wins_inferred} 列（推定列於備註附依據）；{esc(est_win_text)}</div>'
            f'<div class="concl {level}">{concl}</div>'
            f'<div class="sub" data-fixed="criteria">判定依據：{esc(PASS_CRITERIA_SUMMARY)}</div>'
            + warn_html
            + f'<div class="sub">「截圖」欄為各列原始截圖連結；{esc(SHOT_COL_NOTE)}。</div>'
            + (f'<div class="alerts"><ul>{alerts_html}</ul></div>' if alerts_html else "")
            + (f'<h2 class="dfx-t">缺陷清單 — 可直接回報</h2>{defects_tbl}' if defects_tbl else "")
            + "<table><thead><tr>"
            '<th class="n">編號</th><th class="n">代碼</th><th>遊戲名</th>'
            + ("<th>後台遊戲名</th>" if has_bo_gn else "")
            + '<th class="n">投注</th>'
            '<th class="n">進入前</th><th class="n">進入後</th><th class="n">delta</th>'
            '<th class="n">後台輸贏</th><th>SPIN 時間</th><th>注單號</th>'
            + ("<th>狀態（未驗證，不可採信）</th>" if level == "fatal" else "<th>狀態</th>") + '<th>截圖</th><th>備註</th>'
            "</tr></thead><tbody>" + "".join(srows) + "</tbody></table>" + supp_html
            + f"<footer>report_dir：{esc(rd)}/ · 來源 games.jsonl {total} 行"+ (f" · {esc(betid_caption)}" if betid_caption else "") + "</footer>"
            "</body></html>")
        out_path = a.out or os.path.join(rd, "qa-report-simple.html")
        with open(out_path, "w", encoding="utf-8") as f:
            f.write(doc)
        print(json.dumps({
            "out": out_path, "variant": "simple", "total": total, "effective_total": n_eff, "pass": npass,
            "conditional_pass": ncond, "fail": nfail, "unknown": nunk, "all_green": all_green,
            "missing_shot": nnoshot, "missing_shot_rows": nnoshot_rows,
            "coverage": coverage_text(covg, level), "present_level": level, "coverage_blocks": covg["blocks"], "coverage_reasons": covg["reasons"], "coverage_reason_codes": covg["reason_codes"],
            "bad_idx_rows": covg["bad_idx_rows"], "narrative_conflicts": len(narr_conflicts),
            "bad_lines": bad_lines, "schema_profile": vres["profile"], "schema_rc": vres["rc"],
            "schema_errors": vres["error_count"],
            "code_rejected": len(code_rejects), "superseded_rows": rt_info["superseded"], "abnormal": abnormal, "net_delta": net, "total_bet": total_bet,
            "library_total": lib_total, "games_distinct": games_distinct,
            "games_covered": games_covered, "retry_rows": n_retry_rows, "dup_rows": summ["dup_rows"],
            "wins": wins, "wins_observed": wins_observed, "wins_inferred": wins_inferred, "est_win_games": est_win_games,
            "list_idx_bad": list_idx_bad,
            "betid_rows": n_betid, "bo_id_rows": n_bo_id, "ingame_id_rows": n_ingame_id,
            "bo_winlose_total": wl_total, "alerts": len(alerts),
        }, ensure_ascii=False))
        return

    # ---- 區塊：meta-grid ----
    meta_pairs = [
        ("品牌 / Brand", brand_disp), ("測試帳號", account),
        ("站點 / Site", host), ("測試日期", date_s or "—"),
        ("測試時段", time_range or "—"), ("遊戲大廳", plat or "—"),
        ("viewport", (vp + " 滿版") if vp else "—"), ("產出 / Reviewer", reviewer),
    ]
    meta_rows = "".join(f'<div><div class="l">{esc(k)}</div><div class="v">{esc(v)}</div></div>' for k, v in meta_pairs)

    # ---- 區塊：verdict ----
    all_pass = all_green
    # 主 chip 任何級別都由產生器產生；敘述者 chips 只在 ok 級別接在後面（不取代主 chip、不套主樣式），其餘級別整批不採用
    if level == "fatal":
        chips = [FATAL_CHIP, f"執行 {total} 列 · 逐列狀態不可採信"]
    else:
        chips = [f"乾淨通過 {npass}/{n_eff}" + (f"（{npass/n_eff*100:.0f}%）" if n_eff else "") + sup_note
                 + (ROWSTATE_NOTE if level == "notgreen" else ""),
                 f"附條件通過 {ncond} · 異常款 {abnormal} · 餘額鏈斷點 {nbreak}"
                 + (f" · 缺截圖 {nnoshot} 款（不計入通過）" if nnoshot else "")]
        if level == "ok":
            chips += [c for c in (nar.get("verdict", {}).get("chips") or []) if isinstance(c, str) and c.strip()]
    chip_cls = "pass" if all_pass else ("fail" if level == "fatal" else "warn")
    chips_html = (f'<span class="chip {chip_cls}">{esc(chips[0])}</span>' +
                  "".join(f'<span class="chip clean">{esc(c)}</span>' for c in chips[1:]))
    paras = nar.get("verdict", {}).get("paragraphs")
    if not paras:
        paras = [
            f"本次測試對 <b>{esc(brand_disp)}</b> 執行 <b>{total} 列</b>"
            + (f"（涵蓋 {games_distinct} 款"
               + (f"，全庫 {lib_show} 款" if (lib_show and den_ok) else "") + "）"
               if games_distinct is not None and games_distinct != total else "")
            + "，結果 "
            f"<b>{npass} 款乾淨通過</b>" + (f"（{npass/n_eff*100:.0f}%）" if n_eff else "") + sup_note
            + (ROWSTATE_NOTE if level == "notgreen" else "") +
            (f"、<b>{ncond} 款附條件通過</b>" if ncond else "") +
            (f"、<b>{nnoshot} 款缺截圖（不計入通過）</b>" if nnoshot else "") +
            "。逐列見下方明細表。",
            f"餘額鏈<b>斷點 {nbreak}</b>" + ("（相鄰兩列的下注前／後餘額金額相接）。"
             if nbreak == 0 else "（有斷點，需人工查驗下列明細表）。"),
        ]
    if level == "fatal":
        paras = [f"<b>{FATAL_NOTE}</b>：{esc(ng_reason)}。本次共 {total} 列；逐列見下方明細表（僅供查看原始紀錄）。"]
    elif level == "notgreen":
        paras = [f"<b>不算全綠：{esc(ng_reason)}</b>。" + paras[0]] + list(paras[1:])
    verdict_inner = (f'<div class="verdict-head"><h2>測試結論 — Test Verdict</h2>{chips_html}</div>' +
                     f'<p class="lead">{paras[0]}</p>' +
                     "".join(f"<p>{p}</p>" for p in paras[1:]) + warn_html +
                     (f'<ul style="background:#fff8e6;border:1px solid #e3c766;border-left:4px solid #c8860a;'
                      f'padding:10px 14px 10px 32px;margin:14px 0 0;border-radius:4px">{alerts_html}</ul>'
                      if alerts_html else ""))

    # ---- 區塊：metrics ----
    pct = f"<small>/{n_eff}</small>"
    _ok = (lambda c: c) if all_pass else (lambda c: "" if c == "ok" else c)      # 不綠時沒有任何指標用綠色數字
    metrics = [
        ("ok" if all_pass else "warn", f"{npass}{pct}", f"乾淨通過款 · 共 {n_eff} 款{sup_note}" + ("" if all_pass else ROWSTATE_NOTE)),
        ("ok" if ncond == 0 else "warn", str(ncond), "附條件通過列（不算全綠）"),
        ("ok" if nbreak == 0 else "neg", str(nbreak), "餘額鏈斷點 · 相鄰列金額相接"),
        ("", str(nshots), "列上引用且有效的截圖張數（不重複檔）"),
        ("", str(nshots_unref), "截圖目錄內未被任何列引用的張數"),
        ("", str(wins_observed), "畫面讀到中獎的執行列（讀到的中獎值 > 0）"),
        ("", str(wins_inferred), "依餘額推定中獎的執行列（讀不到中獎值或來源不明；待後台對帳）"),
        ("", str(est_win_games), "款中獎值為推估（待後台對帳）"),
        ("neg" if num(net) and net < 0 else "ok", (signed(net) if num(net) else "—"), f"全部 {total} 列淨 delta"),
        ("ok" if abnormal == 0 else "neg", str(abnormal), "異常款（非通過＋未知狀態）"),
        ("ok" if not covg["blocks"] else "neg", esc(cov_txt), "覆蓋率 · 跑過款（任何狀態）/ 清單款"),
    ] + ([("", (f"{covered_show}<small>/{lib_show}</small>" if (lib_show and den_ok) else covered_txt),
           (("通過類款數（含附條件）· 全庫" if den_ok else "通過類款數（含附條件）") + ("" if all_pass else ROWSTATE_NOTE)))]
         if games_covered is not None else []) + (
        [("warn", str(nnoshot), "缺截圖款（下注成立但沒有有效截圖，不計入通過）")] if nnoshot else [])
    if level == "fatal":      # 致命：通過類指標一律改為「不顯示」，不留任何通過數字
        metrics = [("neg", "—", "通過統計：致命，資料無法驗證，不顯示"),
                   ("neg", "—", "附條件／異常統計：致命，不顯示")] + [
                   m for m in metrics if not any(k in m[2] for k in ("乾淨通過款", "附條件通過", "異常款", "通過類款數", "缺截圖款"))]
    metrics = [(_ok(c), v, l) for c, v, l in metrics]
    metrics_inner = "".join(
        f'<div class="metric {c}"><div class="num">{v}</div><div class="lab">{esc(l)}</div></div>'
        for c, v, l in metrics)

    # ---- 區塊：時間投入（座標校準 vs 測試執行）----
    # X-122 健壯性修正：`calibration` 的意圖 schema 是「dict 或缺席」。
    #   全庫 168 個 run 實查：NoneType 166 / dict 1 / str 1 —— 偏離只有一個（值為校準目錄的路徑字串）。
    #   🔴 問題不在誰不合規，而在**共用工具對非預期輸入直接 AttributeError 崩潰**：
    #      失敗方式是崩潰而不是降級，代價與偏離程度不成比例。
    #   界線（刻意窄）：
    #     · dict        → 照舊使用（合規路徑**行為完全不變**）
    #     · None        → 照舊視同缺席，**不做任何回退**
    #                     （None 是合規的「缺席」；對它加回退會改動合規輸入的行為）
    #     · 其他型別    → 視同缺席，並回退讀同 run 的 calib-meta.json（若存在），
    #                     且把來源記進 calib_origin，報告需標明不是從 run-meta 讀到的。
    calib_raw = meta.get("calibration")
    calib_origin = "run-meta.json"
    if isinstance(calib_raw, dict):
        calib = calib_raw
    else:
        calib = {}
        if calib_raw is not None:
            _cm = load_json(os.path.join(rd, "calib-meta.json"))
            if isinstance(_cm, dict):
                calib = _cm
                calib_origin = "calib-meta.json"
    calib_seconds = calib.get("seconds")
    if calib_seconds is None:
        calib_seconds = dur_seconds(calib.get("started_at"), calib.get("ended_at"))
    calib_src = calib.get("source", "")
    calib_vp = calib.get("viewport")
    calib_vp_s = f"{calib_vp[0]}×{calib_vp[1]}" if isinstance(calib_vp, list) and len(calib_vp) == 2 else (vp or "")

    bts = [g["before_read_time"] for g in games if g.get("before_read_time")]
    ats = [g["after_read_time"] for g in games if g.get("after_read_time")]
    exec_started = min(bts) if bts else (spins[0] if spins else None)
    exec_ended = max(ats) if ats else (spins[-1] if spins else None)
    exec_seconds = dur_seconds(exec_started, exec_ended)
    if exec_seconds is None:  # fallback：run-meta 的 started_at/ended_at（run mode 收尾會寫）
        exec_seconds = dur_seconds(meta.get("started_at"), meta.get("ended_at"))
    per_game_seconds = (exec_seconds / total) if (exec_seconds is not None and total) else None
    amort = (calib_seconds / total) if (calib_seconds is not None and total) else None

    NUMCSS = "font-family:var(--display);font-weight:700;font-size:30px;line-height:1;letter-spacing:-.02em"
    if calib_seconds is not None:
        calib_sub = (f"viewport {calib_vp_s}　·　首次校準（SPIN／餘額／退出座標與判定）"
                     + ("　·　<i>由產物時間回推、為近似值</i>" if calib_src == "reconstructed" else "")
                     + (f"　·　<i>校準數據來源：{esc(calib_origin)}</i>" if calib_origin != "run-meta.json" else ""))
    else:
        calib_sub = "本次 run 未記錄校準時間（calibrate／run 升級後會自動帶入）"
    exec_sub = (f"每款平均 ~{fmt_dur(per_game_seconds)}　·　首款 before → 末款 after"
                if exec_seconds is not None else "games.jsonl 無逐款讀取時間，無法計時")
    if calib_seconds is not None and exec_seconds is not None:
        callout_time = (f"<b>校準是一次性成本：</b>本次「座標校準·判定」約 <b>{fmt_dur(calib_seconds)}</b>，"
                        f"換來 {total} 列共 <b>{fmt_dur(exec_seconds)}</b> 的逐列驗餘額執行（每列 ~{fmt_dur(per_game_seconds)}）。"
                        f"同站、同 viewport 下校準參數可重複沿用，攤提到每款約 <b>{fmt_dur(amort)}</b>；"
                        f"款數越多、單位校準成本越低。本次合計投入約 {fmt_dur(calib_seconds + exec_seconds)}。")
    else:
        callout_time = "校準或執行時間其一缺漏，僅顯示可得部分；資料補齊後本區塊會自動完整。"
    time_inner = (
        '<div class="grid2">'
        '<div class="panel"><h3>座標校準 · 判定 <span class="tag">一次性</span></h3>'
        f'<div style="{NUMCSS};color:var(--amber)">{fmt_dur(calib_seconds)}</div>'
        f'<p style="margin-top:8px">{calib_sub}</p></div>'
        f'<div class="panel"><h3>測試執行 <span class="tag">{total} 列</span></h3>'
        f'<div style="{NUMCSS};color:var(--green)">{fmt_dur(exec_seconds)}</div>'
        f'<p style="margin-top:8px">{exec_sub}</p></div></div>'
        f'<div class="callout">{callout_time}</div>')

    # ---- 區塊：curve ----
    curve = build_curve_svg(chain_games)
    if curve:
        legend = (f'<span><i class="swatch" style="background:#0E7A57"></i>餘額（after_bal）</span>'
                  f'<span><i class="swatch" style="background:#13212B;width:9px;height:9px;border-radius:50%"></i>首點 {money(curve["start"])}</span>'
                  f'<span><i class="swatch" style="background:#BC392C;width:9px;height:9px;border-radius:50%"></i>末點 {money(curve["end"])}</span>')
        if curve["big"]:
            bigtxt = "、".join(f'{esc(i)} 「{esc(nm)}」{signed(d)}' for i, nm, d in curve["big"])
            legend = (f'<span><i class="swatch" style="background:#0E7A57"></i>餘額（after_bal）</span>'
                      f'<span><i class="swatch" style="background:#A8650A;border-radius:50%;width:9px;height:9px"></i>大獎跳升：{bigtxt}</span>'
                      f'<span><i class="swatch" style="background:#13212B;width:9px;height:9px;border-radius:50%"></i>首點 {money(curve["start"])}</span>'
                      f'<span><i class="swatch" style="background:#BC392C;width:9px;height:9px;border-radius:50%"></i>末點 {money(curve["end"])}</span>')
        co = (f'<div class="curve-card"><div class="ctitle">'
              f'<h3>{money(curve["start"])} → {money(curve["end"])}　·　{curve["n"]} 筆連續餘額（idx 序）</h3>'
              '<span class="note">曲線點為每列 after_bal，故首點是第一列<b>下注後</b>的餘額，不是帳戶起始餘額</span>'
              f'<span class="note">斷點定義：before≠前款 after；' + ("0 處" if nbreak == 0 else f"{nbreak} 處") + '</span></div>'
              f'{curve["svg"]}<div class="curve-legend">{legend}</div></div>'
              f'<div class="callout"><b>餘額鏈說明：</b>'
              + ("零斷點：相鄰兩列的下注前／後餘額金額相接。餘額鏈只能佐證金額相接，不能證明筆數（同一淨額可對應多種局數）；"
                 "截圖與餘額鏈只是佐證，不能單獨證明下注筆數。"
                 if nbreak == 0 else "目前有斷點，請對照下方逐款明細表查驗。") + "</div>")
    else:
        co = '<div class="callout warn">資料不足以繪製餘額鏈曲線（after_bal 點數不足）。</div>'

    # ---- 區塊：method ----
    cov = nar.get("method", {}).get("coverage") or {
        "測試列數": f"{total} 列", "餘額判讀": "截圖目視·讀兩次一致"}
    cov_html = "".join(f'<div class="kv"><span class="k">{esc(k)}</span><span class="vv">{esc(v)}</span></div>'
                       for k, v in cov.items())
    pass_def = nar.get("method", {}).get("pass_def") or (
        "狀態分級：乾淨通過（PASS）／附條件通過（" + "、".join(sorted(CONDITIONAL_PASS_STATUSES)) +
        "）／非通過／未知。"
        + ("另列「缺截圖」：下注成立但沒有有效截圖的款，不計入通過。" if nnoshot else ""))
    flow = nar.get("method", {}).get("flow") or [
        {"t": "開遊戲", "d": "於 lobby 以遊戲名定位 tile 啟動該款，依站點型態（新分頁／iframe）切入。"},
        {"t": "過 intro", "d": "進可玩畫面；若仍在介紹頁則補點，截圖確認已進場。"},
        {"t": "截 bal-before", "d": "SPIN 前餘額區截圖，目視判讀讀兩次一致，記 before_read_time。"},
        {"t": "SPIN", "d": "點 SPIN 並記 spin_time（貼近點擊瞬間）。"},
        {"t": "截 bal-after & 驗下注成立", "d": "再截餘額，驗證下注成立與先扣款後派彩（扣款、結算讀值穩定、餘額算式），並依本節「狀態判定」的判準判定狀態。"},
        {"t": "退出", "d": "回 lobby 開下一款，全程 viewport 未 resize。"},
    ]
    steps = "".join(f'<div class="step"><div><div class="s-t">{esc(s["t"])}</div><div class="s-d">{s["d"]}</div></div></div>' for s in flow)
    method_inner = (
        '<div class="grid2" style="margin-bottom:16px">'
        f'<div class="panel"><h3>覆蓋範圍 <span class="tag">{"全品項" if (not covg["blocks"] and level != "fatal") else "部分／未知"}</span></h3>{cov_html}</div>'
        f'<div class="panel"><h3>狀態判定 <span class="tag">分級表</span></h3><p>{pass_def}</p>'
        f'<p data-fixed="criteria"><b>判定依據（固定）</b>：{esc(PASS_CRITERIA_SUMMARY)}</p></div></div>'
        f'<div class="panel"><h3>每款執行流程</h3><div class="flow">{steps}</div></div>')

    # ---- 區塊：summary ----
    top = sorted([g for g in games if num(g.get("delta")) and g["delta"] > 0],
                 key=lambda g: g["delta"], reverse=True)[:5]
    top_rows = "".join(
        f'<tr><td>g{esc(g.get("idx"))}</td><td>{esc(g.get("name"))}</td>'
        f'<td class="num delta-pos">{signed(g["delta"])}</td></tr>' for g in top) or \
        '<tr><td colspan="3" style="color:var(--muted)">本批無淨中獎款</td></tr>'
    mc = nar.get("summary", {}).get("manual_confirms") or [
        {"id": f"g{g.get('idx')}", "name": g.get("name", ""), "text": esc(g.get("note", ""))}
        for g in games if (g.get("retries") or 0) > 0][:6]
    mc_html = "".join(f'<li><b>{esc(x.get("id",""))} {esc(x.get("name",""))}</b>：{x.get("text","")}</li>' for x in mc) or \
        '<li style="color:var(--muted)">本批無加轉／重試案例</li>'
    # 分類句固定顯示（觀測／推定兩類＋推估款數），writer 的 win_note 只能接在後面、不得取代
    win_fixed = (
        f"{total} 列中 <b>{wins_observed} 列畫面讀到中獎</b>（讀到的中獎值 > 0）、<b>{wins_inferred} 列依餘額推定中獎</b>"
        "（讀不到中獎值或來源不明，由「結算後餘額 > 下注前餘額 − 注額」推定，可能受前一款派彩晚入帳影響，明細表附依據句）；"
        f"其餘列未見中獎。<b>{est_win_text}</b>。")
    win_note = f'<span data-fixed="win-class">{win_fixed}</span>' + (nar.get("summary", {}).get("win_note") or "最大幾筆：")
    summary_inner = (
        '<div class="grid2" style="margin-bottom:16px">'
        '<div class="panel"><h3>帳戶層級</h3><table style="border:none"><tbody>'
        f'<tr><td>起始餘額</td><td class="num">{money(start_bal)}</td></tr>'
        f'<tr><td>結束餘額</td><td class="num">{money(end_bal)}</td></tr>'
        f'<tr><td>{total} 列投注額合計</td><td class="num">{money(total_bet)}</td></tr>'
        f'<tr class="total"><td>淨輸贏 delta</td><td class="num">{signed(net) if num(net) else "—"}</td></tr>'
        '</tbody></table></div>'
        f'<div class="panel"><h3>中獎觀察</h3><p style="margin-bottom:10px">{win_note}</p>'
        '<table style="border:none"><thead><tr><th>款</th><th>遊戲名</th><th class="num">淨 delta</th></tr></thead>'
        f'<tbody>{top_rows}</tbody></table></div></div>'
        f'<div class="panel"><h3>加轉／重試確認</h3><ul>{mc_html}</ul></div>')

    # ---- 區塊：逐款明細表 ----
    full_has_bo_gn = any(g.get("bo_gamename") for g in games)  # 對帳釘回的後台遊戲名（舊 run 無此欄→整欄隱藏）
    def win_cell(g):
        # win 有觀測值就顯示；沒有時若有推估值（est_win）就顯示並明標「推估」（不冒充觀測值）
        # 依餘額推定中獎的列另附可見的依據句（推定≠畫面讀到）
        b_ = basis_of.get(id(g))
        sfx = f'<div class="est">推定中獎：{esc(b_)}</div>' if b_ else ""
        if num(g.get("win")):
            return money(g.get("win")) + sfx
        if num(g.get("est_win")):
            return f'{money(g.get("est_win"))}<span class="est" title="win 讀不到，由前後餘額推算"> 推估</span>' + sfx
        return sfx

    drows = []
    for g in games:
        st = g.get("status", "?")
        st_cls = _st_cls(st, fail_cls="other")
        if level == "fatal" and st_cls == "pass":      # 致命：PASS 降級為中性並明寫未驗證（同 simple／detail）
            st_cls, st = "skip", f"{st}（未驗證）"
        elif id(g) in noshot_ids:
            st_cls = "cond"
        d = g.get("delta")
        d_cls = "delta-pos" if (num(d) and d > 0) else "delta-neg"
        drows.append(
            "<tr>"
            f'<td class="num">{esc(g.get("idx"))}</td>'
            f'<td class="num">{esc(code_of(g, glist_by_idx))}</td>'
            f'<td>{esc(g.get("name"))}</td>'
            + (f'<td>{esc(g.get("bo_gamename") or MINUS)}</td>' if full_has_bo_gn else "")
            + f'<td class="num">{money(g.get("before_bal"))}</td>'
            f'<td class="num">{money(g.get("after_bal"))}</td>'
            f'<td class="num {d_cls}">{signed(d) if num(d) else ""}</td>'
            f'<td class="num">{win_cell(g)}</td>'
            f'<td class="num">{esc(g.get("spin_time") or "")}</td>'
            f'<td class="betid">{esc(betid_str(g))}</td>'
            f'<td><span class="st {st_cls}">{esc(st)}</span>{noshot_div(g)}</td>'
            f'<td class="shots">{shot_links_html(rd, g, SHOT_LISTING)}</td>'
            "</tr>")
    detail_inner = (
        '<style>.est{color:#6b7785;font-style:italic}.detail-scroll td.betid{font-family:ui-monospace,Menlo,Consolas,monospace;'
        'font-size:11px;color:var(--muted);white-space:nowrap;word-break:keep-all}</style>'
        '<div class="detail-tools">逐款下注前後餘額、SPIN 時間與'
        + ('注單號' if betid_ingame_only else '後台注單號')
        + '，順序同遊戲序列表（idx）；「截圖」欄為該列原始截圖連結，' + esc(SHOT_COL_NOTE) + '；'
        + ('可對照後台投注報表逐筆核對（' + esc(betid_caption) + '）。' if betid_caption else '')
        + '共 ' + str(total) + ' 列。</div>'
        '<div class="detail-scroll"><table><thead><tr>'
        '<th class="num">編號</th><th class="num">代碼</th><th>遊戲名</th>'
        + ("<th>後台遊戲名</th>" if full_has_bo_gn else "")
        + '<th class="num">進入前</th><th class="num">進入後</th><th class="num">delta</th>'
        '<th class="num">中獎</th><th class="num">SPIN 時間</th><th>注單號</th>'
        + ("<th>狀態（未驗證，不可採信）</th>" if level == "fatal" else "<th>狀態</th>") +
        '<th>截圖</th></tr></thead><tbody>' + "".join(drows) + '</tbody></table></div>')

    # ---- 區塊：evidence ----
    # 截圖慣例逐 run 不同（有的每款 4 張、有的每款 1 張），寫死會讓報告高估證據強度。
    # narrative 可用 evidence_shots: [[檔名樣式, 說明], ...] 指定實際慣例；未給才用舊預設。
    shot_types = [tuple(x) for x in nar.get("evidence_shots", [])] or [
        ("g{idx}-loaded", "進場過 intro 後的可玩畫面（整頁）"),
        ("g{idx}-bal-before", "SPIN 前餘額區特寫，讀兩次一致"),
        ("g{idx}-spin", "SPIN 後整頁，確認盤面符號重排"),
        ("g{idx}-bal-after", "SPIN 後餘額區特寫，供核對 delta"),
    ]
    shots_html = "".join(f'<div class="shot"><div class="n">{esc(n)}</div><div class="d">{esc(d)}</div></div>' for n, d in shot_types)
    ev_note = nar.get("evidence_note") or (
        f"餘額鏈 {total} 筆" + ("連續、零斷點" if nbreak == 0 else f"，{nbreak} 處斷點") +
        "。截圖與餘額鏈只是佐證，不能單獨證明下注筆數。")
    evidence_inner = (f'<div class="evid">{shots_html}</div>'
                      f'<div class="callout"><b>完整性檢核：</b>{ev_note}</div>'
                      f'<div class="callout"><b>截圖統計（由資料機械計算）：</b>列上引用且有效 <b>{nshots} 張</b>；'
                      f'截圖目錄內未被任何列引用 <b>{nshots_unref} 張</b>。明細表「截圖」欄為各列的原始截圖連結，{esc(SHOT_COL_NOTE)}。</div>')

    # ---- 區塊：recommendations ----
    recs = nar.get("recommendations") or [
        {"title": "全量測試流程腳本化、納入 CI 回歸", "pri": "P2", "owner": "QA",
         "body": "將開遊戲→截圖→驗下注成立與先扣款後派彩流程腳本化，排程定期回歸並自動產出報表。"},
        {"title": "證據鏈歸檔保存", "pri": "P3", "owner": "QA",
         "body": "截圖、餘額鏈與 games.jsonl 逐款結果整體歸檔，作為基準回歸的可追溯佐證。"},
    ]
    def pri_cls(p):
        p = str(p).lower()
        return "p1" if p in ("p1", "高") else "p2" if p in ("p2", "中") else "p3"
    recs_inner = "".join(
        f'<div class="rec"><div><h4>{esc(r.get("title",""))}</h4><p>{r.get("body","")}</p>'
        f'<div class="tags"><span class="pri {pri_cls(r.get("pri","P3"))}">{esc(r.get("pri","改善"))}</span>'
        f'<span class="pri who">{esc(r.get("owner","QA"))}</span></div></div></div>' for r in recs) + supp_html

    # ---- footer ----
    src_files = [f for f in ["games.jsonl", "games.csv", "full-game-list.json", "run-meta.json",
                             "run-summary.md", "reconcile.md", "RUNNER-NOTES.md"]
                 if os.path.exists(os.path.join(rd, f))]
    footer_inner = (
        f'<div><b>範圍與來源</b>　·　QA Manager 角度之功能測試裁決彙整，逐款明細見本報告第 05 節與 <code>games.jsonl</code>（{total} 行）。</div>'
        f'<div class="files">report_dir：{esc(rd)}/<br>來源檔：{esc(" · ".join(src_files))}<br>'
        f'{esc(vp)}{"（全程未 resize）" if vp else ""}　|　{esc(plat)}　|　Reviewer：{esc(reviewer)}</div>')

    # ---- 套版 ----
    repl = {
        "{{TITLE}}": esc(title),
        "{{KICKER}}": '<span class="dot"></span>QA MANAGER REVIEW · 功能測試 <span class="dot"></span> REGRESSION REPORT',
        "{{H1}}": esc(title),
        "{{SUB}}": esc(nar.get("sub") or f"針對 {brand_disp} 共 {total} 列逐列功能驗證，每列保留證據截圖，逐列記錄遊戲內餘額 before/after 與狀態。"),
        "{{META_ROWS}}": meta_rows,
        "{{VERDICT_INNER}}": verdict_inner,
        "{{VERDICT_CLASS}}": level,
        "{{METRICS_INNER}}": metrics_inner,
        "{{TIME_INNER}}": time_inner,
        "{{CURVE_INNER}}": co,
        "{{METHOD_INNER}}": method_inner,
        "{{SUMMARY_INNER}}": summary_inner,
        "{{DETAIL_INNER}}": detail_inner,
        "{{EVIDENCE_INNER}}": evidence_inner,
        "{{DEFECTS_SECTION}}": defects_sec,
        "{{RECS_INNER}}": recs_inner,
        "{{FOOTER_INNER}}": footer_inner,
    }
    if level == "fatal":      # 致命：綠底的 .callout（零斷點／完整性檢核等）改中性，不留綠色背書
        for k in ("{{TIME_INNER}}", "{{CURVE_INNER}}", "{{EVIDENCE_INNER}}"):
            repl[k] = repl[k].replace('class="callout"', 'class="callout neutral"')
    out_html = template
    for k, v in repl.items():
        out_html = out_html.replace(k, v)
    out_html = renumber_sections(out_html)

    out_path = a.out or os.path.join(rd, "qa-report.html")
    with open(out_path, "w", encoding="utf-8") as f:
        f.write(out_html)

    print(json.dumps({
        "out": out_path, "total": total, "effective_total": n_eff, "pass": npass, "conditional_pass": ncond,
        "fail": nfail, "unknown": nunk, "all_green": all_green, "bad_lines": bad_lines,
        "missing_shot": nnoshot, "missing_shot_rows": nnoshot_rows,
        "coverage": coverage_text(covg, level), "present_level": level, "coverage_blocks": covg["blocks"], "coverage_reasons": covg["reasons"], "coverage_reason_codes": covg["reason_codes"],
        "bad_idx_rows": covg["bad_idx_rows"], "narrative_conflicts": len(narr_conflicts),
        "schema_profile": vres["profile"], "schema_rc": vres["rc"], "schema_errors": vres["error_count"],
        "code_rejected": len(code_rejects),
        "superseded_rows": rt_info["superseded"],
        "abnormal": abnormal,
        "chain_breaks": nbreak, "screenshots": nshots, "screenshots_unreferenced": nshots_unref, "wins": wins,
        "wins_observed": wins_observed, "wins_inferred": wins_inferred, "est_win_games": est_win_games,
        "list_idx_bad": list_idx_bad,
        "net_delta": net, "start_bal": start_bal, "end_bal": end_bal,
        "library_total": lib_total, "games_distinct": games_distinct,
        "games_covered": games_covered, "retry_rows": n_retry_rows, "dup_rows": summ["dup_rows"],
        "has_spin_time": has_time, "time_range": time_range,
        "calib_seconds": calib_seconds, "calib_source": calib_src or None,
        "calib_origin": calib_origin,
        "exec_seconds": exec_seconds,
        "per_game_seconds": round(per_game_seconds, 1) if per_game_seconds is not None else None,
    }, ensure_ascii=False))


if __name__ == "__main__":
    main()
