# -*- coding: utf-8 -*-
"""gen_run_artifacts.py — 從 games.jsonl 確定性產出 run-summary.md + games.csv。

run mode §7 的彙整產物由本腳本產生（取代編排層手刻），數字可被人工逐筆核對。
post 對帳釘回 bo_betid/bo_gamename 後重跑本腳本即可帶入注單號欄。

用法：
    uv run .claude/skills/test-game-brand/gen_run_artifacts.py <report_dir>
（無 uv 時 python3 亦可；純標準庫。）
"""
import argparse
import json
import os
import sys

# 復用 qa-report 的共用模組（容錯載入 + 欄位正規化 + 格式化）
sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "qa-report"))
from report_common import (CLEAN_PASS, CONDITIONAL_PASS, FAIL, NO_SHOT, NO_SHOT_MARK, UNKNOWN, betid_str,  # noqa: E402
                           classify_status, summarize_games, ambiguity_note, nonclean_note,
                           idx_sort_key, load_games_ex, num, status_warnings_md,
                           summarize_statuses, coverage_check, final_all_green, gate_md,
                           load_game_list_ex, load_run_meta,
                           FATAL_NOTE, ROWSTATE_NOTE, coverage_text, present_level)

sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "..", "..", "scripts"))
import validate_games_jsonl as vg  # noqa: E402

CSV_COLS = ["idx", "code", "name", "before_bal", "after_bal", "delta", "bet", "win",
            "before_read_time", "spin_time", "after_read_time", "betid", "bo_gamename", "status", "screenshots"]

NON_PASS_HINT = ("> 非乾淨通過款是最該人工跟進的：區分「下注不成立/載入失敗（環境問題）」與"
                 "「讀不到餘額/卡住（測試面問題）」；附條件通過款有成立下注、後台應有落單；"
                 "非通過款後台查無注單屬預期；未知狀態須先登記分級再判讀。")


def cell(v):
    if isinstance(v, list):      # screenshots：檔名陣列 → 分號相連（原樣輸出，不驗證；驗證在 screenshot_evidence）
        j = ";".join(str(x) for x in v)
        return "'" + j if j[:1] in ("=", "+", "-", "@") else j      # 防 Excel 把以公式字元開頭的格子當公式執行
    return "" if v in (None, "") else v


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("report_dir")
    a = ap.parse_args()
    rd = a.report_dir.rstrip("/")

    games_path = os.path.join(rd, "games.jsonl")
    if not os.path.exists(games_path):
        sys.exit(f"ERROR: 找不到 {games_path}，請先跑 run。")
    vres = vg.safe_validate(rd)          # 格式驗證（只認 schema_version=2，缺／錯＝致命）；例外＝紅燈
    games, bad_lines = load_games_ex(games_path)
    games = sorted(games, key=idx_sort_key)
    summ = summarize_games(games, bad_lines, report_dir=rd)   # 統計／覆蓋率：同款取最後一次（retest_of 鏈），再逐款取最差分級；餘額鏈用全部列
    eff = summ["eff"]
    rt_info = {"superseded": summ["superseded"]}
    meta = load_run_meta(os.path.join(rd, "run-meta.json"))   # 壞檔／非 object → {}；驗證器已判致命，照其結果走
    try:
        glist_raw, unenum = load_game_list_ex(os.path.join(rd, "full-game-list.json"))
        glist = glist_raw or []
    except ValueError as e:
        sys.exit(f"ERROR: {e}")
    cov = coverage_check(games, glist_raw, meta, unenumerable=unenum)

    # ---- 統計（全由資料算，不心算）----
    by_status = {}
    for g in eff:
        by_status[g.get("status") or "?"] = by_status.get(g.get("status") or "?", 0) + 1
    # 狀態分級唯一定義處：report_common（乾淨通過／附條件通過／非通過／未知）
    all_green = final_all_green(summ, vg.blocks_green(vres), cov)   # 狀態全綠 ∧ 驗證器不擋 ∧ 覆蓋不擋 ∧ 無非整數 idx
    noshot_ids, noshot_rows = summ["noshot_ids"], summ["row_" + NO_SHOT]
    mark = lambda g: f"（{NO_SHOT_MARK}）" if id(g) in noshot_ids else ""   # noqa: E731
    # 缺截圖的列、以及缺截圖款的其他列，都不算乾淨通過（不進 pass_delta）
    passed = [g for g in eff if classify_status(g.get("status")) == CLEAN_PASS
              and id(g) not in noshot_ids and id(g) not in summ["noshot_game_ids"]]
    non_pass = [g for g in eff if classify_status(g.get("status")) != CLEAN_PASS or id(g) in noshot_ids]
    pass_delta = round(sum(g["delta"] for g in passed if num(g.get("delta"))), 2)
    n_betid = sum(1 for g in games if betid_str(g))
    has_bo_gn = any(g.get("bo_gamename") for g in games)

    # ---- games.csv ----
    import csv
    csv_path = os.path.join(rd, "games.csv")
    with open(csv_path, "w", newline="", encoding="utf-8-sig") as f:
        w = csv.writer(f)
        w.writerow(CSV_COLS)
        for g in games:
            w.writerow([betid_str(g) if c == "betid" else cell(g.get(c)) for c in CSV_COLS])

    # ---- run-summary.md ----
    L = []
    brand = meta.get("display_name") or meta.get("brand") or ""
    L.append(f"# {brand} 批次測試 run-summary\n")
    if meta.get("lobby_url"):
        L.append(f"- lobby：{meta['lobby_url']}")
    bits = [b for b in (meta.get("account"), meta.get("started_at"),
                        f"→ {meta['ended_at']}" if meta.get("ended_at") else None) if b]
    if bits:
        L.append(f"- 帳號/時間：{'　'.join(str(b) for b in bits)}")
    level = present_level(all_green, vres)       # ok｜notgreen｜fatal（同 gen_qa_report）
    total_txt = str(cov["listed"]) if cov["listed"] is not None else cov["text"].split("；指定範圍")[0]   # 後綴只放覆蓋率那一行
    _codes = {x["code"] for x in cov["reason_codes"]}
    if cov["listed"] is not None and cov["blocks"] and not _codes <= {"missing", "zero_ran"}:
        total_txt += "（清單項數；覆蓋不完整，不作可信分母）"      # 同 gen_qa_report 的分母白名單
    L.append(f"- 總款數：**{total_txt}**　跑完：{summ['games']} 款（{len(games)} 列）　覆蓋率：{coverage_text(cov, level)}\n")
    L.append("## 裁決摘要")
    if level == "fatal":
        L.append(f"- **{FATAL_NOTE}**：不顯示通過統計（驗證器致命）")
        L.append("- 全綠：否（格式驗證致命）")
    else:
        L.append(f"- **乾淨通過（PASS）：{summ[CLEAN_PASS]} 款**{ROWSTATE_NOTE if level == 'notgreen' else ' ← 驗收看這個，不是只 click 成功的款數'}")
        L.append(f"- 附條件通過：{summ[CONDITIONAL_PASS]}　非通過：{summ[FAIL]}　未知狀態：{summ[UNKNOWN]}"
             f"　全綠：{'是' if all_green else '否'}（附條件通過／非通過／未知／壞行／格式驗證錯誤／覆蓋不足／投注額還沒下完／idx 非整數任一成立，或任一列非乾淨（含同款較早列），即非全綠）")
        if summ[NO_SHOT]:
            L.append(f"- 缺截圖（下注成立但沒有有效截圖，不計入通過）：{summ[NO_SHOT]} 款（{noshot_rows} 列）")
    L.extend(vg.banner_md(vres))
    L.extend(gate_md(cov))
    if nonclean_note(summ):
        L.append(f"- [提醒] {nonclean_note(summ)}")
    if summ["dup_rows"]:
        L.append(f"- [提醒] 同款重複執行 {summ['dup_rows']} 列，以最後一次為準")
    if ambiguity_note(summ):
        L.append(f"- [提醒] {ambiguity_note(summ)}")
    if rt_info["superseded"]:
        L.append(f"- [提醒] {rt_info['superseded']} 列被重測列取代（統計同款取最後一次；明細表與餘額鏈仍列全部列）")
    L.extend(status_warnings_md(summ, bad_lines))
    if level != "fatal":      # 致命：不列任何通過類數字（各狀態計數、乾淨通過款 delta）
        L.append("- 各狀態：" + "、".join(f"{k} {v}" for k, v in sorted(by_status.items(), key=lambda kv: -kv[1])))
        L.append(f"- **乾淨通過款總 delta：{pass_delta}**")
    L.append(f"- 注單號（bo_betid，無則遊戲端 betid）：{n_betid} 款" + ("" if n_betid else "（run 完為 0 屬正常，post 對帳後重跑本腳本帶入）"))
    L.append("")
    if non_pass:
        L.append("## 非乾淨通過款（附條件通過／非通過／未知" + ("／缺截圖" if noshot_rows else "") + "）")
        L.append("| idx | 代碼 | 遊戲名 | 狀態 | note |")
        L.append("|---|---|---|---|---|")
        for g in non_pass:
            L.append(f"| {cell(g.get('idx'))} | {cell(g.get('code'))} | {cell(g.get('name'))} "
                     f"| {cell(g.get('status'))}{mark(g)} | {str(g.get('note') or '')[:80]} |")
        L.append("")
        L.append(NON_PASS_HINT + "\n")
    L.append("## 逐款明細表")
    gn_col = " 後台遊戲名 |" if has_bo_gn else ""
    L.append(f"| 編號 | 代碼 | 遊戲名 |{gn_col} 進入前 | 進入後 | delta | 注額 | 中獎 | spin 時間 | 注單號 | {'狀態（未驗證，不可採信）' if level == 'fatal' else '狀態'} |")
    L.append("|---|---|---|" + ("---|" if has_bo_gn else "") + "---|---|---|---|---|---|---|---|")
    for g in games:
        gn = f" {cell(g.get('bo_gamename')) or '—'} |" if has_bo_gn else ""
        L.append(f"| {cell(g.get('idx'))} | {cell(g.get('code'))} | {cell(g.get('name'))} |{gn} "
                 f"{cell(g.get('before_bal'))} | {cell(g.get('after_bal'))} | {cell(g.get('delta'))} | "
                 f"{cell(g.get('bet'))} | {cell(g.get('win'))} | {cell(g.get('spin_time'))} | "
                 f"{betid_str(g) or '—'} | {cell(g.get('status')) + '（未驗證）' if level == 'fatal' and classify_status(g.get('status')) == CLEAN_PASS else cell(g.get('status'))}{mark(g)} |")
    md_path = os.path.join(rd, "run-summary.md")
    with open(md_path, "w", encoding="utf-8") as f:
        f.write("\n".join(L) + "\n")

    print(json.dumps({"out_md": md_path, "out_csv": csv_path, "rows": len(games),
                      "by_status": by_status, "pass_delta": pass_delta,
                      "clean_pass": summ[CLEAN_PASS], "conditional_pass": summ[CONDITIONAL_PASS],
                      "fail": summ[FAIL], "unknown": summ[UNKNOWN], "all_green": all_green, "games": summ["games"],
                      "missing_shot": summ[NO_SHOT], "missing_shot_rows": noshot_rows,
                      "coverage": coverage_text(cov, level), "present_level": level, "coverage_blocks": cov["blocks"], "coverage_reasons": cov["reasons"], "coverage_reason_codes": cov["reason_codes"],
                      "bad_idx_rows": cov["bad_idx_rows"],
                      "bad_lines": bad_lines, "schema_profile": vres["profile"], "schema_rc": vres["rc"],
                      "schema_errors": vres["error_count"],
                      "superseded_rows": rt_info["superseded"],
                      "betid_rows": n_betid, "bo_gamename": has_bo_gn}, ensure_ascii=False))


if __name__ == "__main__":
    main()
