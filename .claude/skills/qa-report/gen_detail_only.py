#!/usr/bin/env python3
# 產一張「只有逐款明細表」的獨立單檔 HTML：滿版、自動換行、表頭固定，免左右拖動。
# 用法：python3 gen_detail_only.py <report_dir> [--out path.html] [--title 標題]
import argparse, html, json, os, sys

from report_common import (CLEAN_PASS, CONDITIONAL_PASS, FAIL, NO_SHOT, NO_SHOT_MARK, UNKNOWN, betid_str, classify_status, idx_sort_key,
                           load_games_ex, num, status_warnings_html, summarize_games, ambiguity_note, nonclean_note,
                           coverage_check, final_all_green, gate_html, load_game_list_ex, load_run_meta,
                           FATAL_NOTE, ROWSTATE_NOTE, coverage_text, present_level, SHOT_COL_NOTE, shot_links_html, shot_listing)

sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "..", "..", "scripts"))
import validate_games_jsonl as vg

def esc(x):
    return html.escape("" if x is None else str(x))

def money(x):
    return f"{x:,.2f}" if num(x) else esc(x or "")

def signed(x):
    return (f"+{x:,.2f}" if x > 0 else f"{x:,.2f}") if num(x) else ""

def betid(g):
    # 走 betid_str（bo_betid／bo_betids 優先，退回遊戲端 betid）；逐元素 esc 後才用 <br> 接
    s = betid_str(g, sep="\n")
    return "<br>".join(esc(x) for x in s.split("\n") if x != "")

ap = argparse.ArgumentParser()
ap.add_argument("report_dir")
ap.add_argument("--out", default=None)
ap.add_argument("--title", default="逐款明細")
ap.add_argument("--names", default=None, help="代碼→前台遊戲名 JSON（鍵為 code 代碼；舊 jsonl 的 img 欄自動視為 code）")
ap.add_argument("--subtitle", default=None,
                help="標題旁副標（如「品牌（帳號）」）。不給則讀 report_dir/run-meta.json 的 display_name/account；都沒有就不顯示。")
a = ap.parse_args()

rd = a.report_dir.rstrip("/")
# load_games：壞行容錯 + 欄位別名正規化（兩套 jsonl schema 都吃得下）
games, bad_lines = load_games_ex(os.path.join(rd, "games.jsonl"))
games = sorted(games, key=idx_sort_key)   # idx 為 null/缺欄的列排最後
vres = vg.safe_validate(rd)                           # 格式驗證（同 gen_qa_report 規則）
SHOT_LISTING = shot_listing(rd)                       # 只 listdir 一次，分級與連結共用
summ = summarize_games(games, bad_lines, report_dir=rd, listing=SHOT_LISTING)   # 同款取最後一次、逐款取最差分級（狀態分級唯一定義處：report_common）；明細仍列全部列
rt_info = {"superseded": summ["superseded"]}
# 站點/品牌/帳號一律「從資料帶入」，腳本本身不寫死任何具體值（站點無預設、帳號無預設）。
meta = load_run_meta(os.path.join(rd, "run-meta.json"))   # 壞檔／非 object → {}（驗證器已判致命）
try:
    glist_raw, unenum = load_game_list_ex(os.path.join(rd, "full-game-list.json"))
    glist = glist_raw or []
except ValueError as e:
    sys.exit(f"ERROR: {e}")
cov = coverage_check(games, glist_raw, meta, unenumerable=unenum)
all_green = final_all_green(summ, vg.blocks_green(vres), cov)   # 與 gen_qa_report／gen_run_artifacts 同一判定
level = present_level(all_green, vres)       # ok｜notgreen｜fatal（同 gen_qa_report）
_GREY = '<div style="background:#F0F1F3;border:1px solid #D3D6DB;border-left:4px solid #8A919B;color:#4a5058;padding:8px 14px;margin:10px 0;border-radius:4px;font-size:13px">'
amb_html = "".join(_GREY + esc(t) + "</div>" for t in (nonclean_note(summ), ambiguity_note(summ)) if t)
out = a.out or os.path.join(rd, "detail-only.html")

if a.subtitle is not None:
    subtitle = a.subtitle
else:
    _brand = meta.get("display_name") or meta.get("brand") or ""
    _acct = meta.get("account") or ""
    subtitle = _brand + (f"（{_acct}）" if _acct else "")

# 前台遊戲名對照（鍵 = img 代碼）；有給就以前台名為主顯示，原記錄名列為次要。
fe_names = {}
if a.names and os.path.exists(a.names):
    with open(a.names, encoding="utf-8") as f:
        fe_names = {str(k): v for k, v in json.load(f).items() if not str(k).startswith("_")}

def disp_name(g):
    code = str(g.get("code") or "")
    fe = fe_names.get(code)
    orig = g.get("name") or ""
    if fe:
        sub = f'<span class="orig">原記錄：{esc(orig)}</span>' if orig else ""
        return f'{esc(fe)}{sub}'
    return esc(orig)

rows = []
for g in games:
    st = g.get("status") or "?"
    st_cls = {CLEAN_PASS: "pass", CONDITIONAL_PASS: "cond", FAIL: "fail", UNKNOWN: "unk"}[classify_status(st)]
    if level == "fatal" and st_cls == "pass":      # 致命：PASS 的綠色降級為中性並明寫未驗證
        st_cls, st = "skip", f"{st}（未驗證）"
    elif id(g) in summ["noshot_ids"]:      # 缺截圖的通過列不用綠色
        st_cls = "cond"
    noshot_div = (f'<div class="noshot" style="color:#A8650A;font-size:12px">{NO_SHOT_MARK}</div>'
                  if id(g) in summ["noshot_ids"] else "")
    d = g.get("delta")
    d_cls = "pos" if (num(d) and d > 0) else ("neg" if (num(d) and d < 0) else "")
    wl = g.get("bo_winlose")
    wl_cls = "pos" if (num(wl) and wl > 0) else ("neg" if (num(wl) and wl < 0) else "")
    rows.append(
        "<tr>"
        f'<td class="n">{esc(g.get("idx"))}</td>'
        f'<td class="n">{esc(g.get("code") or "")}</td>'
        f'<td class="game">{disp_name(g)}</td>'
        f'<td class="n">{esc(g.get("bet")) if num(g.get("bet")) else ""}</td>'
        f'<td class="n">{money(g.get("before_bal"))}</td>'
        f'<td class="n">{money(g.get("after_bal"))}</td>'
        f'<td class="n {d_cls}">{signed(d)}</td>'
        f'<td class="n {wl_cls}">{signed(wl) if num(wl) else ""}</td>'
        f'<td class="t">{esc(g.get("spin_time") or "")}</td>'
        f'<td class="bid">{betid(g)}</td>'
        f'<td><span class="st {st_cls}">{esc(st)}</span>{noshot_div}</td>'
        f'<td class="shots">{shot_links_html(rd, g, SHOT_LISTING)}</td>'
        f'<td class="note">{esc(g.get("note") or "")}</td>'
        "</tr>")

n_pass = summ[CLEAN_PASS]
n_bet = sum(g["bet"] for g in games if num(g.get("bet")))
n_wl = sum(g["bo_winlose"] for g in games if num(g.get("bo_winlose")))

if level == "fatal":
    pass_kpis = f'<span><b class="neg">{FATAL_NOTE}</b>（通過統計不顯示）</span>'
else:
    _sfx = ROWSTATE_NOTE if level == "notgreen" else ""
    pass_kpis = (f"<span>乾淨通過{_sfx} <b>{n_pass}</b></span>\n  <span>附條件通過 <b>{summ[CONDITIONAL_PASS]}</b></span>\n"
                 f"  <span>非通過 <b>{summ[FAIL]}</b></span>\n"
                 f"  <span>未知狀態 <b class=\"{'neg' if summ[UNKNOWN] else ''}\">{summ[UNKNOWN]}</b></span>")
    if summ["row_" + NO_SHOT]:
        pass_kpis += f"\n  <span>缺截圖（不計入通過） <b class=\"neg\">{summ[NO_SHOT]}</b></span>"
doc = f"""<!doctype html><html lang="zh-Hant"><head><meta charset="utf-8">
<meta name="viewport" content="width=device-width,initial-scale=1">
<title>{esc(a.title)}{(' — ' + esc(subtitle)) if subtitle else ''}</title>
<style>
:root{{--bd:#d8dde3;--mut:#6b7785;--pos:#0E7A57;--neg:#c0392b;--head:#1f2d3a}}
*{{box-sizing:border-box}}
body{{margin:0;padding:18px 20px;font:14px/1.5 -apple-system,"Segoe UI","Noto Sans CJK TC",sans-serif;color:#1f2d3a;background:#f4f6f8}}
h1{{font-size:18px;margin:0 0 4px}}
.sub{{color:var(--mut);font-size:13px;margin-bottom:12px}}
.kpi{{display:flex;gap:18px;flex-wrap:wrap;margin-bottom:12px;font-size:13px}}
.kpi b{{font-size:15px}}
table{{width:100%;border-collapse:collapse;background:#fff;table-layout:auto}}
thead th{{position:sticky;top:0;background:var(--head);color:#fff;padding:8px 9px;text-align:left;font-weight:600;white-space:nowrap;z-index:2}}
td{{padding:7px 9px;border-bottom:1px solid var(--bd);vertical-align:top}}
tbody tr:nth-child(even){{background:#f7f9fb}}
.n{{text-align:right;white-space:nowrap;font-variant-numeric:tabular-nums}}
.t{{white-space:nowrap;color:#333}}
.game{{font-weight:600;min-width:150px}}
.game .orig{{display:block;font-weight:400;font-size:11px;color:var(--mut);margin-top:1px}}
.bid{{font-family:ui-monospace,Menlo,Consolas,monospace;font-size:11px;color:#475}}
.note{{color:var(--mut);font-size:12px;min-width:180px}}
.pos{{color:var(--pos);font-weight:600}}
.neg{{color:var(--neg);font-weight:600}}
.st{{display:inline-block;padding:1px 8px;border-radius:10px;font-size:12px;font-weight:600;white-space:nowrap}}
.st.pass{{background:#e2f5ec;color:var(--pos)}}
.st.fail{{background:#fbe5e2;color:var(--neg)}}
.st.skip{{background:#eef0f2;color:var(--mut)}}
.st.cond{{background:#FBF0DC;color:#A8650A}}
.st.unk{{background:#BC392C;color:#fff}}
</style></head><body>
<h1>{esc(a.title)}{('　·　' + esc(subtitle)) if subtitle else ''}</h1>
<div class="sub">逐款下注前後餘額、後台輸贏、SPIN 時間與後台注單號，順序同 idx；可對照後台投注報表逐筆核對。多注單以換行分隔。</div>
<div class="kpi">
  <span>覆蓋率 <b>{esc(coverage_text(cov, level))}</b></span>
  <span>總款數 <b>{summ['games']}</b> · 總列數 <b>{len(games)}</b>{(' · ' + str(rt_info['superseded']) + ' 列被重測取代，統計同款取最後一次') if rt_info['superseded'] else ''}</span>
  {pass_kpis}
  <span>投注額合計 <b>{n_bet:,.2f}</b></span>
  <span>後台輸贏合計 <b class="{ ('pos' if level == 'ok' else '') if n_wl>0 else 'neg' }">{signed(round(n_wl,2))}</b></span>
</div>
{vg.banner_html(vres)}{gate_html(cov)}{amb_html}{status_warnings_html(summ, bad_lines)}
<div class="sub">「截圖」欄為各列原始截圖連結；{esc(SHOT_COL_NOTE)}。</div>
<table><thead><tr>
<th class="n">編號</th><th class="n">代碼</th><th>遊戲名</th><th class="n">投注</th>
<th class="n">進入前</th><th class="n">進入後</th><th class="n">delta</th><th class="n">後台輸贏</th>
<th>投注時間</th><th>注單號</th><th>{'狀態（未驗證，不可採信）' if level == 'fatal' else '狀態'}</th><th>截圖</th><th>備註</th>
</tr></thead><tbody>
{''.join(rows)}
</tbody></table>
</body></html>"""

with open(out, "w", encoding="utf-8") as f:
    f.write(doc)
print(json.dumps({"out": out, "rows": len(games), "games": summ["games"], "pass": n_pass,
                  "conditional_pass": summ[CONDITIONAL_PASS], "fail": summ[FAIL],
                  "unknown": summ[UNKNOWN], "all_green": all_green,
                  "missing_shot": summ[NO_SHOT], "missing_shot_rows": summ["row_" + NO_SHOT], "coverage": coverage_text(cov, level), "present_level": level, "coverage_blocks": cov["blocks"], "coverage_reasons": cov["reasons"], "coverage_reason_codes": cov["reason_codes"],
                  "bad_idx_rows": cov["bad_idx_rows"], "schema_profile": vres["profile"], "schema_rc": vres["rc"],
                  "schema_errors": vres["error_count"], "superseded_rows": rt_info["superseded"], "bad_lines": bad_lines,
                  "bet_total": round(n_bet, 2), "wl_total": round(n_wl, 2)}, ensure_ascii=False))
