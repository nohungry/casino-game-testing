# -*- coding: utf-8 -*-
"""plan_validate.py：計畫必須逐項齊全，不會測的要有真的原因；只擋格式與範圍，不猜測得夠不夠。

資料全部是編造的；要驗證的那一次用命令列執行，準備樣本的在同一個行程裡執行，純函式直接呼叫。
不合格的樣本很多，只有第一個用命令列執行，其他的在同一個行程裡執行。

每一項通不通過由 AI 看畫面判定以後：
  - 留著擋下的，每一條都有會擋下的樣本（RED、EXACT、SETTINGS_WRONG 與各個測試）。
  - 拿掉的，每一條都有「以前擋下、現在通過」的樣本（NO_LONGER_REFUSED、SETTINGS_NO_LONGER_REFUSED），標著以前的代碼。
  - 改成請測試人員核對的，在 ToCheck：有才列、沒有不列，而且不在 plan_validate.py 的輸出裡。
"""

import os, sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from checklist_samples import *  # noqa: E402,F403

import plan_validate  # noqa: E402

TESTED = dict(will_test=True, skip_reason=None)
AMOUNT, MOVES = "電子/測試內容/金額顯示#1", "電子/測試內容/遊戲動畫#1"


def left_to(*cases, **over):
    """金額顯示只由這幾個 case 判定。"""
    return edit("金額顯示#1", own_test=False, derive_from=list(cases), method={"source": "case", "text": "照 test case"}, **{**TESTED, **over})


class Plan(unittest.TestCase):
    def codes(self, session_kw=None, execute=run, **over):
        return self.codes_in(std_session(self, **(session_kw or {}))[0], execute, **over)

    def codes_in(self, session, execute=call, **over):
        """同一個資料夾換一份計畫再檢查一次。"""
        mk_plan(session, **over)
        r = execute("plan_validate.py", "--session", session)
        return r.returncode, [p["code"] for p in last_json(r)["problems"]]

    def test_standard_plans_are_valid(self):
        for name, kw in (
            ("one", {}),
            ("same_type", dict(providers=[("甲", "電子"), ("乙", "電子")])),
            ("two_types", dict(providers=[("甲", "電子"), ("乙", "捕魚")])),
            ("look_only", LOOK_ONLY),
        ):
            with self.subTest(name):
                self.assertEqual(self.codes(kw), (0, []))

    def test_the_mobile_version_has_a_plan_of_its_own(self):
        """測手機版的資料夾，計畫的平台寫 MOBILE；寫 PC 就不是這一次的計畫。"""
        s, _ = std_session(self)
        rewrite(s, lambda info: info.update(platform="MOBILE"), "session.json")
        self.assertEqual(self.codes_in(s, platform="MOBILE"), (0, []))
        self.assertEqual(self.codes_in(s), (1, ["platform_mismatch"]))
        rewrite(s, lambda info: info.pop("platform"), "session.json")  # 舊的資料夾沒有寫平台：是電腦版
        self.assertEqual(self.codes_in(s), (0, []))

    game1 = lambda role: (lambda ps: [{**ps[0], "games": ps[0]["games"][:-1] + [{"name": role, "role": "second_member"}]}])
    RED = [
        ("snapshot_mismatch", dict(snapshot_sha256="0" * 64)),
        ("platform_mismatch", dict(platform="MOBILE")),
        ("provider_mismatch", dict(providers=lambda ps: [{**ps[0], "name": "乙"}])),
        ("provider_mismatch", dict(providers=lambda ps: [{**ps[0], "type": "真人"}])),
        ("item_missing", dict(entries=lambda es: es[1:])),
        ("item_missing", dict(entries=lambda es: [e for e in es if e["id"] != "case/2"])),
        ("item_duplicate", dict(entries=lambda es: es + [dict(es[0])])),
        ("item_unknown", dict(entries=lambda es: es + [{**es[0], "id": "電子/測試內容/不存在#1"}])),
        ("kind_unknown", dict(entries=edit("廠商名稱#1", kind="guess"))),
        ("scope_unknown", dict(entries=edit("廠商名稱#1", scope="site"))),
        ("needs_unknown", dict(entries=edit("廠商名稱#1", needs=["look", "luck"]))),
        ("fail_when_missing", dict(entries=edit("廠商名稱#1", fail_when=""))),
        ("search_places_missing", dict(entries=edit("廠商名稱#1", search_places=[]))),
        ("skip_reason_bad", dict(entries=edit("金額顯示#1", skip_reason="later"))),
        ("skip_reason_untrue", dict(entries=edit("遊戲入口圖#1", will_test=False, skip_reason="settings_off"))),
        ("skip_quote_missing", dict(entries=edit("遊戲動畫#1", will_test=False, skip_reason="tester_excluded"))),
        ("skip_quote_missing", dict(entries=edit("遊戲動畫#1", will_test=False, skip_reason="tester_excluded", skip_quote="…"))),
        ("precheck_kind", dict(entries=edit("是否有大廳#1", kind="visual"))),
        ("precheck_kind", dict(entries=edit("廠商名稱#1", kind="precheck"))),
        ("derive_unknown", dict(entries=edit("廠商入口圖#1", derive_from=["case/9"]))),
        ("no_method", dict(entries=edit("廠商入口圖#1", derive_from=[]))),
        ("no_method", dict(entries=edit("金額顯示#1", own_test=False))),
        ("launch_scope", dict(entries=edit("廠商名稱#1", is_launch=True))),
        ("launch_not_recorded", dict(entries=edit("廠商入口圖#1", is_launch=True, scope="game"))),
        ("launch_missing", dict(entries=edit("遊戲入口圖#1", is_launch=False))),
        ("launch_missing", dict(entries=edit("遊戲入口圖#1", will_test=False, skip_reason="tester_excluded", skip_quote="不用"))),
        ("governs_unknown", dict(entries=edit("是否有大廳#1", governs=["電子/測試內容/不存在#1"]))),
        ("governs_unknown", dict(entries=edit("廠商名稱#1", governs=["電子/測試內容/遊戲動畫#1"]))),
        ("provider_name_in_text", dict(entries=edit("廠商名稱#1", method={"source": "supplement", "text": "比對前台顯示的甲名稱"}))),
        ("provider_name_in_text", dict(entries=edit("遊戲動畫#1", search_places=["樣板商大廳"]))),
        ("provider_name_in_text", dict(entries=edit("廠商名稱#1", method={"source": "supplement", "text": "比對前台的樣\u200b板商名稱"}))),
        ("provider_name_alike", dict(entries=edit("廠商名稱#1", method={"source": "supplement", "text": "比對前台的樣板\n商名稱"}))),
        ("provider_name_alike", dict(entries=edit("廠商名稱#1", expect="看到樣板・商"))),
        ("entrance_main", dict(providers=lambda ps: [{**ps[0], "entrances": [{**e, "main": True} for e in ps[0]["entrances"]]}])),
        ("games_count", dict(providers=lambda ps: [{**ps[0], "games": ps[0]["games"][1:]}])),
        ("games_duplicate", dict(providers=lambda ps: [{**ps[0], "games": ps[0]["games"] + [{"name": "G1", "role": "backup"}]}])),
        ("games_duplicate", dict(providers=lambda ps: [{**ps[0], "games": ps[0]["games"] + [{"name": "G8", "role": "second_member"}]}])),
        ("games_not_in_lobby", dict(providers=game1("G99"))),
        ("second_member_same", dict(providers=game1("G1"))),
        ("second_member_missing", dict(providers=lambda ps: [{**ps[0], "games": [g for g in ps[0]["games"] if g["role"] != "second_member"]}])),
        ("games_evidence", dict(providers=lambda ps: [{**ps[0], "total_games": 9}])),
        ("games_evidence", dict(providers=lambda ps: [{**ps[0], "games_evidence": "evidence/nope.json"}])),
        ("bad_shape", dict(entries=lambda es: [{k: v for k, v in e.items() if k != "motion"} for e in es])),
        ("bad_shape", dict(entries=edit("遊戲動畫#1", will_test="false"))),
        ("bad_shape", dict(entries=edit("遊戲動畫#1", search_places="遊戲選單"))),
        (
            "bad_shape",
            dict(providers=lambda ps: [{**ps[0], "games": [{**g, "role": "spare"} if g["role"] == "backup" else g for g in ps[0]["games"]]}]),
        ),
        ("skip_reason_untrue", dict(entries=edit("遊戲入口圖#1", will_test=False, skip_reason="no_account"))),
        ("skip_reason_untrue", dict(entries=edit("遊戲入口圖#1", will_test=False, skip_reason="no_method"))),
        ("entrance_main", dict(providers=lambda ps: [{**ps[0], "entrances": [{**e, "main": False} for e in ps[0]["entrances"]]}])),
        ("fail_when_missing", dict(entries=edit("廠商名稱#1", expect=""))),
        ("precheck_kind", dict(entries=edit("是否有大廳#1", scope="game"))),
        ("governs_unknown", dict(entries=edit("是否有大廳#1", governs=["電子/事前確認/是否有大廳#1"]))),
        ("provider_name_in_text", dict(entries=edit("廠商名稱#1", expect="看到甲"))),
        ("other_case_in_text", dict(entries=edit("遊戲動畫#1", expect="跟 Case/12 一樣"))),
        ("other_case_in_text", dict(entries=edit("遊戲動畫#1", fail_when="跟 test case３不同"))),
        ("other_case_in_text", dict(entries=edit("遊戲動畫#1", search_places=["case 2 的畫面"]))),
        ("provider_name_in_text", dict(entries=edit("廠商名稱#1", fail_when="不是甲"))),
        ("derive_not_tested", dict(entries=edit("case/1", will_test=False, skip_reason="tester_excluded", skip_quote="不用"))),  # the only case of 廠商入口圖
        ("derive_not_tested", dict(entries=edit("case/2", will_test=False, skip_reason="tester_excluded", skip_quote="不用"))),  # 遊戲入口圖 has its own test too
        ("derive_unknown", dict(entries=edit("是否有大廳#1", derive_from=["case/1"]))),
        ("skip_reason_untrue", dict(entries=edit("case/1", will_test=False, skip_reason="no_method", method={"source": "case", "text": ""}))),
        ("skip_reason_untrue", dict(entries=edit("廠商入口圖#1", will_test=False, skip_reason="no_method", method={"source": "case", "text": ""}))),
        ("method_missing", dict(entries=edit("廠商名稱#1", method={"source": "supplement", "text": "\u200b \n"}))),
        ("search_places_missing", dict(entries=edit("廠商名稱#1", search_places=["遊戲選單", " "]))),
        ("fail_when_missing", dict(entries=edit("廠商名稱#1", fail_when="\u200b"))),
        ("fail_when_missing", dict(entries=edit("廠商名稱#1", fail_when="。"))),
        ("fail_when_missing", dict(entries=edit("廠商名稱#1", expect="…"))),
        ("fail_when_missing", dict(entries=edit("廠商名稱#1", fail_when="\u3164"))),  # 看不見的字元，但算是文字
        ("fail_when_same", dict(entries=edit("廠商名稱#1", expect="兩邊相同", fail_when=" 兩邊相同\n"))),
        ("method_missing", dict(entries=edit("廠商名稱#1", method={"source": "supplement", "text": "-"}))),
        ("search_places_missing", dict(entries=edit("廠商名稱#1", search_places=["遊戲選單", "-"]))),
        ("source_wrong", dict(entries=edit("廠商名稱#1", method={"source": "case", "text": "看名稱"}))),
        ("source_wrong", dict(entries=edit("是否有大廳#1", method={"source": "case", "text": "看大廳"}))),
        ("source_wrong", dict(entries=edit("遊戲入口圖#1", method={"source": "case", "text": "只看第一款，其他當成一樣"}))),  # 自己測又有 case：畫面不會列出這個測法
        ("source_wrong", dict(entries=edit("廠商入口圖#1", method={"source": "supplement", "text": "逐款打開核對"}))),  # 只由 case 判定：這個測法不會有人做
        ("skip_not_used", dict(entries=edit("廠商名稱#1", skip_reason="other_site"))),
        ("skip_not_used", dict(entries=edit("廠商名稱#1", skip_quote="不用"))),
        ("entrance_id", dict(providers=lambda ps: [{**ps[0], "entrances": [{**ps[0]["entrances"][0], "id": " "}]}])),
        ("entrance_id", dict(providers=lambda ps: [{**ps[0], "entrances": [{**ps[0]["entrances"][0], "id": "9001/1\n不會測 0 項"}]}])),
        ("entrance_id", dict(providers=lambda ps: [{**ps[0], "entrances": [{**e, "id": "9001/1"} for e in ps[0]["entrances"]]}])),
    ]

    def test_red_samples(self):
        s, _ = std_session(self)
        for n, (code, over) in enumerate(self.RED):
            with self.subTest(code, n=n):
                rc, codes = self.codes_in(s, call if n else run, **over)
                self.assertEqual(rc, 1)
                self.assertIn(code, codes)

    # ---- 會員、只測幾項、不認得的欄位 ----

    member = staticmethod(lambda name, role="main", agent=None: {"name": name, "role": role, "agent": agent})
    just = staticmethod(lambda *ids: lambda entries: [entry for entry in entries if entry["id"] in ids])
    LAUNCH, NAME = (f"電子/測試內容/{name}#1" for name in ("遊戲入口圖", "廠商名稱"))
    EXACT = [  # 只有這一個問題：把那條檢查拿掉，這份計畫就會通過
        ("member_main", dict(members=[member("member02", "second")])),
        ("member_main", dict(members=[])),
        ("member_main", dict(members=[member("member01"), member("member03"), member("member02", "second")])),
        ("member_second", dict(members=[member("member01"), member("member02", "second"), member("member03", "second")])),
        ("member_name", dict(members=[member(" member01"), member("member02", "second")])),
        ("member_name", dict(members=[member(""), member("member02", "second")])),
        ("member_name", dict(members=[member("member01"), member("MEMBER01", "second")])),
        ("member_name", dict(members=[member("member01", agent=""), member("member02", "second")])),
        ("member_name", dict(members=[member("member01", agent="agent01\n不會測 0 項"), member("member02", "second")])),
        ("second_member_unused", dict(members=[member("member01")], providers=lambda ps: ps)),
        ("no_second_member", dict(members=[member("member01")], entries=edit("廠商名稱#1", needs=["look", "second_account"]))),
        ("skip_reason_untrue", dict(entries=edit("遊戲動畫#1", needs=["look", "second_account"], will_test=False, skip_reason="no_account"))),
        ("skip_reason_untrue", dict(members=[member("member01")], entries=edit("遊戲動畫#1", will_test=False, skip_reason="no_account"))),  # 這一項不用第二個會員
        ("only_wrong", dict(only=[LAUNCH, "case/9"])),
        ("only_wrong", dict(only=[LAUNCH, LAUNCH])),
        ("only_wrong", dict(only=[], providers=lambda ps: [{**ps[0], "games": [g for g in ps[0]["games"] if g["role"] != "backup"]}])),
        ("item_missing", dict(only=[LAUNCH, NAME], entries=just(LAUNCH, "case/2"))),
        ("item_not_in_only", dict(only=[LAUNCH], entries=just(LAUNCH, NAME, "case/2"))),
        ("unknown_field", dict(entries=edit("金額顯示#1", params={"about": "all"}))),  # 舊版的欄位：寫了沒有程式會讀
        ("unknown_field", dict(entries=edit("遊戲動畫#1", params=None))),
        ("unknown_field", dict(entries=edit("遊戲動畫#1", also_look=False))),
        ("unknown_field", dict(entries=edit("遊戲動畫#1", stake="最低"))),
    ]
    ALLOWED = [
        ("no_second_member", dict(members=[member("member01")])),
        ("no_account_for_an_item", dict(members=[member("member01")], entries=edit("遊戲動畫#1", needs=["look", "second_account"], will_test=False, skip_reason="no_account"))),
        ("second_member_is_used", dict(entries=edit("遊戲動畫#1", needs=["look", "second_account"]))),
        ("agent_not_known", dict(members=[member("member01"), member("member02", "second")])),
        ("only_some", dict(only=[LAUNCH, NAME])),
        ("only_an_item_left_to_its_case", dict(only=[LAUNCH, "電子/測試內容/廠商入口圖#1"])),
        ("other_site", dict(entries=edit("遊戲動畫#1", will_test=False, skip_reason="other_site"))),
        ("money_is_tested", dict(entries=edit("金額顯示#1", **TESTED))),
        ("every_need", dict(entries=edit("金額顯示#1", needs=["look", "mobile", "bet", "reports", "activity"]))),
        ("other_keys_of_members_and_providers", dict(members=lambda ms: [{**m, "note": "x"} for m in ms], providers=lambda ps: [{**p, "lobby_url": None} for p in ps])),
    ]
    # 以前會擋下、現在通過：只為了讓程式判定而寫的，或是在猜測得夠不夠。第一欄是以前的代碼
    NO_LONGER_REFUSED = [
        ("money_visual", "amount_by_looking", dict(entries=edit("金額顯示#1", kind="visual", needs=["look"], **TESTED))),
        ("money_visual", "amount_by_comparing_texts", dict(entries=edit("金額顯示#1", kind="text_match", needs=["look"], **TESTED))),
        ("money_visual", "amount_as_a_flow_without_bets", dict(entries=edit("金額顯示#1", kind="flow", needs=["look"], **TESTED))),
        ("money_by_case", "amount_left_to_a_case_that_only_looks", dict(entries=left_to("case/1"))),
        ("needs_missing", "money_without_bet", dict(entries=edit("金額顯示#1", needs=["look"], **TESTED))),
        ("needs_missing", "records_without_reports", dict(entries=edit("金額顯示#1", kind="record_match", **TESTED))),
        ("needs_missing", "report_field_without_any", dict(entries=edit("廠商名稱#1", kind="report_field"))),
        ("params_wrong", "report_total_without_params", dict(entries=edit("廠商名稱#1", kind="report_total", needs=["look", "reports"]))),
        ("also_look_wrong", "flow_without_also_look", dict(entries=edit("廠商名稱#1", kind="flow"))),
        ("setting_missing", "needs_a_setting_that_nothing_is_for", dict(entries=edit("遊戲動畫#1", needs=["look", "settings"]))),
    ]

    def test_a_plan_with_one_thing_wrong(self):
        s, _ = std_session(self)
        for n, (code, over) in enumerate(self.EXACT):
            with self.subTest(code, n=n):
                self.assertEqual(self.codes_in(s, **over), (1, [code]))

    def test_other_plans_that_are_valid(self):
        s, _ = std_session(self)
        for name, over in self.ALLOWED:
            with self.subTest(name):
                self.assertEqual(self.codes_in(s, **over), (0, []))

    def test_what_only_served_the_program_is_no_longer_refused(self):
        s, _ = std_session(self)
        for n, (was, name, over) in enumerate(self.NO_LONGER_REFUSED):
            with self.subTest(name, was=was):
                self.assertEqual(self.codes_in(s, call if n else run, **over), (0, []))
        self.assertEqual(sorted({was for was, _, _ in self.NO_LONGER_REFUSED} & set(plan_validate.TEXTS)), [])  # 這些代碼不再有

    def test_fields_of_the_earlier_version_are_named(self):
        """寫了舊版的欄位：說出是哪一筆的哪幾個。欄位都在，所以筆數照算。"""
        s, _ = std_session(self)
        for name, over, want in (
            ("entry", dict(entries=edit("遊戲動畫#1", params={"about": "all"}, also_look=True)), (MOVES, "params、also_look")),
            ("setting", dict(settings=[setting(cells=[], amount=None, max_minutes=15, may_not_restore=[])]), ("S1", "cells、amount、max_minutes、may_not_restore")),
            ("key_of_two_lines", dict(entries=edit("遊戲動畫#1", **{"備註\n第二行": 1})), (MOVES, "備註 第二行")),  # 印出來還是一行
        ):
            with self.subTest(name):
                mk_plan(s, **over)
                r = run("plan_validate.py", "--session", s)
                found, = last_json(r)["problems"]
                self.assertEqual((r.returncode, found["code"], found["id"], found["text"].rpartition("：")[2]), (1, "unknown_field", *want))
                self.assertEqual(last_json(r)["counts"]["entries"], 9)
                self.assertEqual(len(r.stderr.strip().splitlines()), 1)

    # ---- 要改的後台設定 ----

    prepare = dict(timing="prepare", items=[])
    ban = dict(setting="bet_ban", level="member", target="member01", page="會員管理的會員設定", to="禁止下注改成開，測完改回關")
    switch = dict(setting="provider_switch", level="agent", target="agent01", page="代理管理的遊戲商開關", to="{遊戲商}改成關，測完改回開", affects=["member02"])
    credit = dict(setting="credit", level="member", target="member01", page="額度增減", to="扣除 950，測完加回")
    delete = dict(setting="bill_delete", level="bill", target=None, page="投注報表", to="刪除這次自己下的一張注單，看過報表再恢復")
    SETTINGS_WRONG = [
        ("setting_unknown", dict(setting="password")),  # 不在 codes.SETTINGS 的十種裡：不改密碼、權限、金流
        ("setting_unknown", dict(setting="")),
        ("setting_id", dict(id="1")),
        ("setting_id", dict(id="S0")),
        ("setting_timing", dict(timing="later")),
        ("setting_level", dict(level="member", target="member01")),  # 緊急維護只能改在整站
        ("setting_level", {**ban, "level": "agent", "target": "agent01"}),
        ("setting_level", dict(level="everyone")),
        ("setting_target", dict(target="9003/1")),
        ("setting_target", dict(target=None)),
        ("setting_target", {**ban, "target": "member02"}),  # 這次的會員，但是不在 TEST_ACCOUNTS
        ("setting_target", {**ban, "target": "agent01"}),  # 在 TEST_ACCOUNTS，但不是這次的會員
        ("setting_target", {**ban, "target": None}),
        ("setting_target", {**switch, "target": "agent02"}),
        ("setting_target", {**switch, "target": "member01"}),
        ("setting_target", {**switch, "target": None}),
        ("setting_providers", dict(providers=["甲", "甲"])),
        ("setting_providers", {**ban, **prepare, "providers": []}),
        ("setting_providers", {**ban, **prepare, "providers": ["甲", "丁"]}),
        ("setting_page", dict(page="")),
        ("setting_page", dict(page=" \n")),
        ("setting_page", dict(page="…")),
        ("setting_to", dict(to="")),
        ("setting_to", dict(to="。")),
        ("setting_items", dict(items=[MOVES, "電子/測試內容/不存在#1"])),
        ("setting_affects", {**switch, "affects": ["member02", "member02"]}),
        ("setting_affects", {**switch, "affects": ["member02", " "]}),
        ("setting_affects", {**switch, "affects": ["member02\n不會測 0 項"]}),
        ("unknown_field", dict(cells=[{"field": "狀態", "row": None, "column": None, "to": "on"}])),  # 舊版的欄位
        ("unknown_field", dict(amount=None)),
        ("unknown_field", dict(max_minutes=15)),
        ("unknown_field", dict(may_not_restore=[])),
        ("bad_shape", dict(affects="member02")),
        ("bad_shape", dict(page=None)),
        ("bad_shape", dict(to=["關"])),
    ]
    SETTINGS_ALLOWED = [
        ("site_record", {}),
        ("other_entrance", dict(target="8002/1")),
        ("member_test", ban),
        ("member_prepare", {**ban, **prepare}),
        ("agent", switch),
        ("agent_with_more_accounts", {**switch, "affects": ["member02", "member09"]}),
        ("credit_taken_out", credit),
        ("credit_added_first", {**credit, **prepare, "to": "增加 1,000，不收回"}),
        ("bill", delete),
        ("affects_written_as_nothing", dict(affects=[])),
        ("several_lines_of_text", dict(page="遊戲維護設定\n（平台管理底下）", to="新增一筆：\n狀態開；測完刪掉")),
    ]
    # 以前會擋下、現在通過：不是格式，改成列在確認畫面請測試人員核對（ToCheck），或程式已經不比對。第一欄是以前的代碼
    SETTINGS_NO_LONGER_REFUSED = [
        ("setting_timing", "site_changed_for_the_whole_run", dict(timing="prepare")),
        ("setting_timing", "bill_deleted_for_the_whole_run", {**delete, **prepare}),
        ("setting_target", "bill_with_a_target", {**delete, "target": "這次下的第一張"}),
        ("setting_items", "test_for_no_item", dict(items=[])),
        ("setting_affects", "agent_without_the_member_under_it", {**switch, "affects": []}),
        ("setting_affects", "agent_without_affects", {key: value for key, value in switch.items() if key != "affects"}),
        ("setting_affects", "affects_of_a_test_account", {**switch, "affects": ["member02", "member01"]}),
        ("setting_affects", "affects_outside_an_agent", dict(affects=["member02"])),
    ]

    def with_settings(self, session, *settings, **over):
        return self.codes_in(session, settings=[setting(**each) for each in settings], **over)

    def test_settings_with_one_thing_wrong(self):
        s, _ = std_session(self)
        for n, (code, over) in enumerate(self.SETTINGS_WRONG):
            with self.subTest(code, n=n):
                self.assertEqual(self.with_settings(s, over), (1, [code]))

    def test_settings_that_are_allowed(self):
        s, _ = std_session(self)
        for name, over in self.SETTINGS_ALLOWED:
            with self.subTest(name):
                self.assertEqual(self.with_settings(s, over), (0, []))

    def test_settings_written_in_an_unusual_way_are_no_longer_refused(self):
        s, _ = std_session(self)
        for was, name, over in self.SETTINGS_NO_LONGER_REFUSED:
            with self.subTest(name, was=was):
                self.assertEqual(self.with_settings(s, over), (0, []))

    def test_every_setting_that_may_change_and_no_other(self):
        """可以改的就是 codes.SETTINGS 的十種，各自只能改在允許的層級；樣本每一種、每一層都有。"""
        import codes

        s, _ = std_session(self)
        targets = {"member": "member01", "agent": "agent01", "site": "9001/1", "bill": None}
        self.assertEqual((len(codes.SETTINGS), set(codes.LEVELS)), (10, set(targets)))
        self.assertEqual({name for name in vars(codes) if name.isupper()}, {"SETTINGS", "LEVELS", "TIMINGS"})  # 給程式判定用的代碼都拿掉了
        self.assertEqual({key for known in codes.SETTINGS.values() for key in known}, {"label", "levels"})
        for code, known in codes.SETTINGS.items():
            for level, target in targets.items():
                with self.subTest(code, level=level):
                    rc, found = self.with_settings(s, dict(setting=code, level=level, target=target))
                    self.assertEqual((rc, found), (0, []) if level in known["levels"] else (1, ["setting_level"]))

    def test_the_level_message_says_which_levels_may_be_written(self):
        s, _ = std_session(self)
        mk_plan(s, settings=[setting(setting="provider_switch", level="site")])
        found, = last_json(call("plan_validate.py", "--session", s))["problems"]
        self.assertTrue(found["text"].endswith("這種設定只能是 member（會員）、agent（代理）"), found["text"])

    def test_two_settings_need_two_ids(self):
        s, _ = std_session(self)
        self.assertEqual(self.with_settings(s, {}, dict(target="8002/1")), (1, ["setting_id"] * 2))
        self.assertEqual(self.with_settings(s, {}, dict(id="S2", target="8002/1")), (0, []))

    def test_settings_may_only_name_items_of_the_plan(self):
        """items 只擋指到計畫裡沒有的項目。列的項目不會測、沒有寫需要改設定，或需要改設定的沒有人列，都不擋，列在確認畫面（ToCheck）。"""
        s, _ = std_session(self)
        needs = lambda **kw: edit("遊戲動畫#1", needs=["look", "settings"], **kw)
        self.assertEqual(self.with_settings(s, dict(items=[MOVES, "電子/測試內容/不存在#1"])), (1, ["setting_items"]))
        self.assertEqual(self.with_settings(s, dict(items=[MOVES]), only=[self.LAUNCH, self.NAME]), (1, ["setting_items"]))  # 這次只測別的項目
        self.assertEqual(self.with_settings(s, {}, entries=lambda es: es), (0, []))  # needs 沒有寫 settings：以前是 setting_items
        self.assertEqual(self.with_settings(s, {}, entries=needs(will_test=False, skip_reason="other_site")), (0, []))  # 以前是 setting_items
        self.assertEqual(self.with_settings(s, {**self.ban, **self.prepare}, entries=needs()), (0, []))  # 以前是 setting_missing

    def test_settings_for_one_item_may_be_of_any_kind_and_anywhere(self):
        """以前為了讓程式把結果歸到對的設定，限定是哪一種、改在哪個入口與會員（setting_differs、setting_elsewhere、setting_missing）；現在由測試人員在確認畫面核對。"""
        two = std_session(self, providers=[("甲", "電子"), ("乙", "電子")])[0]
        self.assertEqual(self.with_settings(two, {}), (0, []))  # 乙沒有為了它而改的：以前是 setting_missing
        s, _ = std_session(self, env_text=GOOD_ENV.replace("TEST_ACCOUNTS=member01,agent01", "TEST_ACCOUNTS=member01,member02,agent01"))
        tested = edit("遊戲動畫#1", kind="blocked", needs=["look", "bet", "reports", "settings"])
        self.assertEqual(self.with_settings(s, {}, {**self.ban, "id": "S2", "items": [MOVES]}, entries=tested), (0, []))  # 兩種設定：以前是 setting_differs
        self.assertEqual(self.with_settings(s, dict(target="8002/1"), entries=tested), (0, []))  # 不是主要入口：以前是 setting_elsewhere
        self.assertEqual(self.with_settings(s, {**self.ban, "target": "member02"}, entries=tested), (0, []))  # 改在第二個會員：以前是 setting_elsewhere

    def test_one_entrance_for_every_provider_of_the_setting(self):
        """一筆只改一個入口：為了兩間遊戲商而改的，要是兩間都有的那一個。"""
        s, _ = std_session(self, providers=[("甲", "電子"), ("乙", "電子")])
        both = dict(providers=["甲", "乙"])
        self.assertEqual(self.with_settings(s, both), (0, []))
        apart = lambda ps: [ps[0], {**ps[1], "entrances": [{"id": "7001/1", "state": "開啟", "main": True}]}]
        self.assertEqual(self.with_settings(s, both, providers=apart), (1, ["setting_target"]))

    def test_no_setting_may_change_without_test_accounts(self):
        none, _ = std_session(self, env_text=GOOD_ENV.replace("TEST_ACCOUNTS=member01,agent01", "TEST_ACCOUNTS=none"))
        off = dict(needs=["look", "settings"], will_test=False, skip_reason="settings_off")
        self.assertEqual(self.codes_in(none, entries=edit("遊戲動畫#1", **off)), (0, []))
        self.assertEqual(self.codes_in(none, settings=[setting()], entries=lambda es: es), (1, ["settings_not_allowed"]))
        self.assertEqual(self.codes_in(none, settings=[setting(**self.ban)], entries=lambda es: es), (1, ["settings_not_allowed"]))
        self.assertEqual(self.codes_in(none, entries=edit("遊戲動畫#1", needs=["look", "settings"])), (1, ["settings_not_allowed"]))
        self.assertEqual(self.codes_in(none, entries=edit("遊戲動畫#1", **{**off, "needs": ["look"]})), (1, ["skip_reason_untrue"]))
        self.assertEqual(self.codes(entries=edit("遊戲動畫#1", **off)), (1, ["skip_reason_untrue"]))  # 設定檔有開放

    def test_settings_are_checked_again_by_other_programs_the_same_way(self):
        """setting_problems(plan, accounts) 給別的程式用：名稱、參數與回傳的寫法不變。"""
        s, _ = std_session(self)
        plan = mk_plan(s, settings=[setting(), setting(id="S2", **{**self.ban, "target": "member02"})])
        self.assertEqual([(each["code"], each["id"]) for each in plan_validate.setting_problems(plan, ["member01", "agent01"])], [("setting_target", "S2")])
        self.assertEqual(plan_validate.setting_problems(plan, ["member01", "member02"]), [])
        self.assertEqual([each["code"] for each in plan_validate.setting_problems(plan, None)], ["settings_not_allowed"])
        self.assertEqual(plan_validate.setting_problems({**plan, "settings": []}, None), [])

    def test_other_spellings_of_a_name_with_a_space(self):
        spelled = lambda text: self.codes(dict(provider="Zed 9"), entries=edit("廠商名稱#1", method={"source": "supplement", "text": f"看 {text} 大廳"}))
        for text, code in (("Zed  9", "provider_name_in_text"), ("Zed\n9", "provider_name_in_text"), ("Zed9", "provider_name_alike"), ("Ｚed 9", "provider_name_alike")):
            with self.subTest(text):
                self.assertEqual(spelled(text), (1, [code]))
        self.assertEqual(spelled("{遊戲商}"), (0, []))

    def test_methods_that_point_to_another_case_are_refused(self):
        """測法會記住、下次照用，case 的編號與順序卻會變。"""
        codes = lambda text: self.codes(entries=edit("遊戲動畫#1", method={"source": "supplement", "text": text}))
        for text in ("照case 3 進入遊戲，再看動畫", "照案例3進入遊戲", "跟項次 12 一樣", "同上，再切換聲音開關", "如上，換一款遊戲"):
            with self.subTest(text):
                self.assertEqual(codes(text), (1, ["other_case_in_text"]))
        for text in ("照 test case，3 張截圖都要看得出在動", "看不同上架時間的 3 款遊戲", "看 showcase 3 的動畫"):
            with self.subTest(text):
                self.assertEqual(codes(text), (0, []))

    def test_the_text_of_a_setting_may_name_what_it_changes(self):
        """設定的 page、to 不會沿用到別間遊戲商，寫名稱、帳號都可以。"""
        s, _ = std_session(self)
        self.assertEqual(self.with_settings(s, dict(page="甲的遊戲維護設定", to="把 9001/1 的狀態改成關，case 3 測完改回開")), (0, []))

    def test_wrong_fields_are_named(self):
        s, _ = std_session(self)
        without = lambda *names: lambda es: [{k: v for k, v in e.items() if k not in names} if e["id"].endswith("遊戲動畫#1") else e for e in es]
        nth = [e["id"] for e in mk_plan(s)["entries"]].index("電子/測試內容/遊戲動畫#1")
        less = lambda *names: {key: value for key, value in setting(items=[]).items() if key not in names}
        for name, over, want in (
            ("two_missing", dict(entries=without("motion", "needs")), ("電子/測試內容/遊戲動畫#1", "needs、motion")),
            ("wrong_type", dict(entries=edit("遊戲動畫#1", will_test="false")), ("電子/測試內容/遊戲動畫#1", "will_test")),
            ("no_name", dict(entries=without("id")), (f"entries[{nth}]", "id")),
            ("provider", dict(providers=lambda ps: [{**ps[0], "total_games": "8"}]), ("甲", "total_games")),
            ("no_role", dict(members=lambda ms: [{**ms[0], "role": "third"}, ms[1]]), ("member01", "role")),
            ("only_is_text", dict(only="遊戲動畫"), (None, "only")),
            ("setting_without_text", dict(settings=[less("page", "to")]), ("S1", "page、to")),
            ("setting_without_an_id", dict(settings=[less("id")]), ("settings[0]", "id")),
            ("setting_that_is_not_an_object", dict(settings=["S1"], entries=lambda es: es), ("settings[0]", "id、setting、timing、level、target、providers、page、to、items")),
            ("affects_is_text", dict(settings=[setting(affects="member02", items=[])]), ("S1", "affects")),
            ("target_is_a_number", dict(settings=[setting(target=9001, items=[])]), ("S1", "target")),
            ("no_schema", dict(schema=None), (None, "schema")),
            ("another_schema", dict(schema=2), (None, "schema")),
        ):
            with self.subTest(name):
                mk_plan(s, **over)
                r = run("plan_validate.py", "--session", s)
                found, = last_json(r)["problems"]
                self.assertEqual((found["code"], found["id"], found["text"].rpartition("：")[2]), ("bad_shape", *want))
                self.assertEqual((r.returncode, last_json(r)["counts"]), (1, None))

    def test_launch_item_may_be_a_case_and_is_not_needed_without_backups(self):
        plain = edit("遊戲入口圖#1", is_launch=False)
        self.assertEqual(self.codes(entries=lambda es: edit("case/2", is_launch=True)(plain(es))), (0, []))
        self.assertEqual(self.codes(dict(games=("G1", "G2", "G3")), entries=plain), (0, []))

    def test_launch_item_is_needed_for_each_provider(self):
        two = dict(providers=[("甲", "電子"), ("乙", "捕魚")])
        rc, codes = self.codes(two, entries=edit("捕魚/測試內容/遊戲入口圖#1", is_launch=False))
        self.assertEqual((rc, codes), (1, ["launch_missing"]))

    def test_lists_must_come_from_the_tabs_read_now(self):
        """重做 book_tabs.py 或重讀分頁之後沒有重新整理清單：少掉的項目在畫面與報告上都看不出來。"""
        def providers_are(*names):
            def change(s):
                self.assertEqual(call("book_tabs.py", "--session", s, *(arg for name in names for arg in ("--provider", name))).returncode, 0)
                write_json(os.path.join(s, "evidence", "games-乙.json"), {**load(s, "evidence", "games-甲.json"), "provider": "乙"})
            return change

        def more_cases(s):
            entry = next(e for e in load(s, "lists", "tabs.json")["to_capture"] if e["key"] == "cases-甲")
            put_capture(self, os.path.join(s, "lists", "raw"), "cases-甲", cases_rows([*CASES, CASES[0]]), book_id=entry["book_id"], gid=entry["gid"])

        def a_case_tab_was_added(s):
            """只重新讀了表單的分頁清單，沒有重做 book_tabs.py。"""
            tabs = [{"name": "Buglist", "gid": "14"}, {"name": "測試案例-甲", "gid": "15"}]
            put_index(self, os.path.join(s, "lists", "raw"), "index-book", "BOOKPROV0001", "表單", tabs)
            self.assertIn("book_tabs.py", last_json(call("build_snapshot.py", "--session", s))["problems"][0])

        def a_tab_is_gone(s):
            os.remove(os.path.join(s, "lists", "raw", "checklist-電子.json"))

        for name, change in (("added_provider_of_another_type", providers_are("甲:電子", "乙:捕魚")), ("renamed_provider", providers_are("乙:電子")),
                             ("added_provider_of_the_same_type", providers_are("甲:電子", "乙:電子")), ("tab_read_again", more_cases), ("tab_gone", a_tab_is_gone),
                             ("tab_added_to_the_workbook", a_case_tab_was_added)):
            with self.subTest(name):
                s, _ = std_session(self)
                change(s)
                mk_plan(s)
                r = run("plan_validate.py", "--session", s)
                self.assertEqual(r.returncode, 1)
                self.assertIn("lists_outdated", [p["code"] for p in last_json(r)["problems"]])

    def test_item_of_a_skipped_case_is_decided_in_the_plan_too(self):
        skip = dict(will_test=False, skip_reason="tester_excluded", skip_quote="不用")
        for name, item in (("skipped_as_well", skip), ("tested_by_itself", dict(own_test=True, derive_from=[], method={"source": "supplement", "text": "看圖"}))):
            with self.subTest(name):
                self.assertEqual(self.codes(entries=lambda es: edit("廠商入口圖#1", **item)(edit("case/1", **skip)(es))), (0, []))

    def test_item_without_any_method_may_be_skipped(self):
        self.assertEqual(self.codes(entries=edit("遊戲動畫#1", will_test=False, skip_reason="no_method", method={"source": "supplement", "text": " "})), (0, []))

    def test_methods_are_never_from_a_case_without_test_cases(self):
        self.assertIn("source_wrong", self.codes(dict(env_text=NO_CASES_ENV), entries=edit("廠商名稱#1", method={"source": "case", "text": "看名稱"}))[1])

    # ---- 以前只為了讓程式核對而擋下的：金額的字眼、每款遊戲都要下注、提到設定的字眼 ----

    def test_amounts_may_be_judged_by_looking(self):
        """金額由 AI 看畫面自己算：清單的文字有金額、餘額、注單，種類寫成看畫面也不擋（以前是 money_visual）。"""
        case = lambda *path: dict(case_rows=cases_rows([*CASES, (*path, "開啟遊戲看畫面", "顯示正確")]))
        for path in (("遊戲畫面", "大小", "顯示"), ("餘額與派彩", "大小", "顯示"), ("遊戲畫面", "額度", "顯示"), ("遊戲畫面", "大小", "注單")):
            with self.subTest(path):
                self.assertEqual(self.codes(case(*path)), (0, []))

    def test_amounts_left_to_cases_are_not_looked_into(self):
        """只由 case 判定的金額項目，判定它的 case 是哪一種都可以（以前是 money_by_case）。"""
        s, _ = std_session(self)
        bets = edit("case/3", **TESTED)
        codes = lambda *cases, **over: self.codes_in(s, entries=lambda es: left_to(*cases, **over)(bets(es)))
        for cases, over in ((("case/1",), {}), (("case/1",), dict(kind="visual", needs=["look"])), (("case/1", "case/3"), {}), (("case/3",), {})):
            with self.subTest(cases=cases, **over):
                self.assertEqual(codes(*cases, **over), (0, []))

    def test_items_about_a_setting_may_be_tested_without_changing_it(self):
        """提到維護、禁玩的項目沒有要改設定：不擋（以前是 setting_not_planned、setting_by_case），列在確認畫面，見 ToCheck。"""
        s, _ = std_session(self, items=[*ITEMS, ("維護中開啟遊戲", "正確提示"), ("禁玩", "正確提示")], case_rows=cases_rows([*CASES, ("維護", "緊急", "", "開啟遊戲", "進不去")]))
        self.assertEqual(self.codes_in(s, run), (0, []))
        by_case = edit("維護中開啟遊戲#1", own_test=False, derive_from=["case/1"], method={"source": "case", "text": "照 test case"})
        self.assertEqual(self.codes_in(s, entries=by_case), (0, []))

    def test_a_new_provider_may_check_bets_once(self):
        """新遊戲商要下注的項目都寫成整間一次：不擋（以前是 money_not_per_game），列在確認畫面，見 ToCheck。"""
        s, _ = std_session(self, mode="new_provider")
        every = lambda ps: [{**ps[0], "games": [{"name": f"G{n}", "role": "main"} for n in range(1, 9)] + [{"name": "G8", "role": "second_member"}]}]
        self.assertEqual(self.codes_in(s, run, providers=every, entries=edit("金額顯示#1", scope="provider", **TESTED)), (0, []))

    def test_the_list_of_games_must_be_the_lobby_of_this_provider(self):
        for name, path, wrong in (
            ("of_another_provider", "evidence/games-乙.json", {"provider": "乙"}),
            ("outside_the_evidence_folder", "lobby.json", {}),
            ("outside_by_another_spelling", "evidence/../lobby.json", {}),
            ("blank_name", "evidence/lobby.json", {"games": ["G1", "G2", "G3", "G4", "G5", "G6", "G8", " "]}),
            ("name_of_two_lines", "evidence/lobby.json", {"games": ["G1", "G2", "G3", "G4", "G5", "G6", "G8", "G7\nG9"]}),
            ("two_games_of_one_name", "evidence/lobby.json", {"games": ["G1", "G2", "G3", "G4", "G5", "G6", "G8", "G8"]}),
            ("not_names", "evidence/lobby.json", {"games": 8}),
        ):
            with self.subTest(name):
                s, _ = std_session(self)
                mk_plan(s, providers=lambda ps: [{**ps[0], "games_evidence": path}])
                write_json(os.path.join(s, path), {**load(s, "evidence", "games-甲.json"), **wrong})
                self.assertIn("games_evidence", [p["code"] for p in last_json(run("plan_validate.py", "--session", s))["problems"]])

    def test_edited_snapshot_is_noticed(self):
        s, _ = std_session(self)
        mk_plan(s)
        f = os.path.join(s, "lists", "test-list.json")
        j = load(f)
        j["cases"]["items"][0]["expected"] = "改了"
        write_json(f, j)
        self.assertIn("snapshot_mismatch", [p["code"] for p in last_json(run("plan_validate.py", "--session", s))["problems"]])

    def test_skipped_entries_need_no_method_details(self):
        self.assertEqual(self.codes(entries=edit("金額顯示#1", fail_when="", search_places=[])), (0, []))

    def test_new_provider_needs_every_lobby_game(self):
        self.assertIn("games_count", self.codes(dict(mode="new_provider"))[1])  # the default plan has 5 main games of 8
        allg = lambda ps: [{**ps[0], "games": [{"name": f"G{i}", "role": "main"} for i in range(1, 9)] + [{"name": "G8", "role": "second_member"}]}]
        self.assertEqual(self.codes(dict(mode="new_provider"), providers=allg), (0, []))
        self.assertIn(
            "games_count",
            self.codes(
                dict(mode="new_provider"), providers=lambda ps: [{**allg(ps)[0], "games": allg(ps)[0]["games"] + [{"name": "G8", "role": "backup"}]}]
            )[1],
        )

    def test_governs_stays_inside_its_type(self):
        self.assertIn(
            "governs_unknown",
            self.codes(
                dict(providers=[("甲", "電子"), ("乙", "捕魚")]), entries=edit("電子/事前確認/是否有大廳#1", governs=["捕魚/測試內容/遊戲動畫#1"])
            )[1],
        )

    def test_fewer_than_five_games_in_the_lobby(self):
        few = dict(games=("G1", "G2", "G3"))
        self.assertEqual(self.codes(few), (0, []))  # all three are main; the second member reuses one
        self.assertIn("games_count", self.codes(few, providers=lambda ps: [{**ps[0], "games": ps[0]["games"][1:]}])[1])

    def test_item_left_to_a_case_needs_that_case_at_every_provider(self):
        two = dict(providers=[("丙", "捕魚"), ("丁", "捕魚")], book=({"name": "測試案例-丙", "gid": "15"},))
        self.assertIn("no_method", self.codes(two)[1])  # 丁 has no test cases
        self.assertEqual(self.codes(two, entries=edit("廠商入口圖#1", own_test=True)), (1, ["source_wrong"]))
        self.assertEqual(self.codes(two, entries=edit("廠商入口圖#1", own_test=True, method={"source": "supplement", "text": "看圖"})), (0, []))


class ToCheck(unittest.TestCase):
    """不擋下、列在確認畫面請測試人員核對的（plan_validate.to_check）：有才列，沒有不列；plan_validate.py 的輸出沒有它們。"""

    def found(self, session, **over):
        """這份計畫沒有問題；回傳要核對的 [(代碼, 是什麼, 哪一個, 列出的幾樣)]。"""
        mk_plan(session, **over)
        r = call("plan_validate.py", "--session", session)
        self.assertEqual((r.returncode, last_json(r)["problems"], r.stderr), (0, [], ""))
        return [(each["code"], each["about"], each["id"], each["names"]) for each in plan_validate.to_check(session)]

    def test_standard_plans_have_nothing_to_check(self):
        for name, kw in (("one", {}), ("same_type", dict(providers=[("甲", "電子"), ("乙", "電子")])), ("two_types", dict(providers=[("甲", "電子"), ("乙", "捕魚")])),
                         ("look_only", LOOK_ONLY), ("new_provider", dict(mode="new_provider"))):
            with self.subTest(name):
                s, _ = std_session(self, **kw)
                every = lambda ps: [{**p, "games": [{"name": f"G{n}", "role": "main"} for n in range(1, 9)] + [{"name": "G8", "role": "second_member"}]} for p in ps]
                self.assertEqual(self.found(s, **(dict(providers=every) if name == "new_provider" else {})), [])

    def test_the_output_of_the_program_does_not_have_them(self):
        """輸出的寫法不變：別的程式逐字比對。要核對的只由 to_check() 給。"""
        s, _ = std_session(self)
        mk_plan(s, settings=[setting(timing="prepare", items=[])], entries=edit("金額顯示#1", scope="provider", **TESTED))
        r = run("plan_validate.py", "--session", s)
        self.assertEqual((r.returncode, r.stderr), (0, ""))
        self.assertEqual(last_json(r), {"ok": True, "problems": [], "counts": {"entries": 9, "will_test": 8, "skipped": {"other_site": 1}}})
        self.assertEqual(r.stdout.count("\n"), 1)
        found = plan_validate.to_check(s)
        self.assertEqual([each["code"] for each in found], ["bets_once", "setting_prepare_site"])
        self.assertEqual({key for each in found for key in each}, {"code", "about", "id", "names", "text"})
        self.assertEqual(plan_validate.describe(found), ["甲：" + plan_validate.TO_CHECK["bets_once"], "S1：" + plan_validate.TO_CHECK["setting_prepare_site"]])
        self.assertEqual([text for text in plan_validate.TO_CHECK.values() if "核對" in text or "\n" in text], [])  # 「請核對」由確認畫面加

    def test_bets_that_no_item_places_on_every_game(self):
        """要下注的項目都不是每款遊戲測的：看過一款就算測完。看的是 needs 有沒有 bet，不看種類。"""
        s, _ = std_session(self)
        once, listed = edit("金額顯示#1", scope="provider", **TESTED), [("bets_once", "provider", "甲", [])]
        self.assertEqual(self.found(s, entries=once), listed)
        self.assertEqual(self.found(s, entries=edit("金額顯示#1", scope="entrance", **TESTED)), listed)
        self.assertEqual(self.found(s, entries=edit("金額顯示#1", **TESTED)), [])  # 每款遊戲都測
        self.assertEqual(self.found(s, entries=lambda es: once(edit("case/3", **TESTED)(es))), [])  # 另外有一項是每一款都下的
        case_once = edit("case/3", scope="provider", **TESTED)
        self.assertEqual(self.found(s, entries=lambda es: case_once(left_to("case/3")(es))), listed)  # 只由 case 判定的，自己寫的範圍沒有人照著做
        self.assertEqual(self.found(s, entries=lambda es: edit("case/3", **TESTED)(left_to("case/3", scope="provider")(es))), [])
        self.assertEqual(self.found(s, entries=edit("金額顯示#1", scope="provider")), [])  # 不會測的不算
        self.assertEqual(self.found(s, entries=edit("金額顯示#1", scope="provider", needs=["look"], **TESTED)), [])  # 沒有要下注
        self.assertEqual(self.found(s, entries=edit("廠商名稱#1", needs=["look", "bet"])), listed)  # 種類是文字比對，也算
        self.assertEqual(self.found(s), [])

    def test_bets_are_looked_at_for_each_provider(self):
        s, _ = std_session(self, providers=[("甲", "電子"), ("乙", "捕魚")])
        once = edit("電子/測試內容/金額顯示#1", scope="provider", **TESTED)
        self.assertEqual(self.found(s, entries=once), [("bets_once", "provider", "甲", [])])  # 乙沒有要下注的項目
        both = lambda es: edit("金額顯示#1", scope="provider", **TESTED)(es)
        self.assertEqual(self.found(s, entries=both), [("bets_once", "provider", "甲", []), ("bets_once", "provider", "乙", [])])
        self.assertEqual(self.found(s, entries=lambda es: edit("case/3", **TESTED)(both(es))), [("bets_once", "provider", "乙", [])])  # 只有甲有 test case

    def test_a_new_provider_is_looked_at_the_same_way(self):
        s, _ = std_session(self, mode="new_provider")
        every = lambda ps: [{**ps[0], "games": [{"name": f"G{n}", "role": "main"} for n in range(1, 9)] + [{"name": "G8", "role": "second_member"}]}]
        self.assertEqual(self.found(s, providers=every, entries=edit("金額顯示#1", scope="provider", **TESTED)), [("bets_once", "provider", "甲", [])])
        self.assertEqual(self.found(s, providers=every, entries=edit("金額顯示#1", **TESTED)), [])

    def test_items_about_a_setting_that_no_setting_is_changed_for(self):
        """維護、禁玩這類項目，不改設定多半看不出結果：寫成只看畫面的，列出來連同提到的字。"""
        words = {"維護中開啟遊戲": "維護", "關閉遊戲館": "關閉遊戲館", "禁玩": "禁玩", "禁止投注": "禁止投注", "不能玩": "禁止下注", "峰頂值": "峰頂", "上限": "餘額上限", "贈禮開關": "贈禮開關"}
        items = [*((name, "正確提示" if word in name else f"設定{word}以後進不去") for name, word in words.items()), ("年齡提示", "看得到未成年禁止進入的圖示")]
        s, _ = std_session(self, items=[*ITEMS, *items], prechecks=[("是否有維護公告", "說明")], case_rows=cases_rows([*CASES, ("維護", "緊急", "", "開啟遊戲", "進不去")]))
        ids = ["case/4", *(f"電子/測試內容/{name}#1" for name in words)]

        def listed(change=lambda es: es, items=None):
            found = self.found(s, entries=change, settings=[setting(items=items)] if items else [])
            self.assertEqual({(code, about) for code, about, _, _ in found} - {("setting_not_planned", "entry")}, set())
            return {item_id: names for _, _, item_id, names in found}

        self.assertEqual(listed(), {item: [word] for item, word in zip(ids, ("維護", *words.values()))})  # 年齡提示與事前確認不在裡面
        planned = lambda es: [{**e, "needs": ["look", "settings"]} if e["id"] in ids else e for e in es]
        self.assertEqual(listed(planned, ids), {})
        by_case = lambda case: lambda es: edit("維護中開啟遊戲#1", own_test=False, derive_from=[case], needs=["look"], method={"source": "case", "text": "照 test case"})(planned(es))
        rest = [item for item in ids if item != ids[1]]
        self.assertEqual(listed(by_case("case/1"), rest), {ids[1]: ["維護"]})  # 判定它的 case 沒有要改設定
        self.assertEqual(listed(by_case("case/4"), rest), {})
        skipped = lambda es: [{**e, "will_test": False, "skip_reason": "other_site"} if e["id"] in ids else e for e in es]
        self.assertEqual(listed(skipped), {})  # 不會測的不算

    def test_several_words_in_one_item_are_all_listed(self):
        s, _ = std_session(self, items=[*ITEMS, ("維護與禁玩", "維護中、禁玩時都進不去")])
        self.assertEqual(self.found(s), [("setting_not_planned", "entry", "電子/測試內容/維護與禁玩#1", ["維護", "禁玩"])])

    def test_items_that_need_a_setting_nothing_is_changed_for(self):
        """needs 有 settings，卻有適用的遊戲商沒有一筆設定的 items 列到它：列出是哪幾間。"""
        two = std_session(self, providers=[("甲", "電子"), ("乙", "電子")])[0]
        needs = edit("遊戲動畫#1", needs=["look", "settings"])
        self.assertEqual(self.found(two, entries=needs), [("setting_missing", "entry", MOVES, ["甲", "乙"])])
        self.assertEqual(self.found(two, settings=[setting()]), [("setting_missing", "entry", MOVES, ["乙"])])
        self.assertEqual(self.found(two, settings=[setting(), setting(id="S2", providers=["乙"])]), [])
        self.assertEqual(self.found(two, settings=[setting(providers=["甲", "乙"])]), [])
        s, _ = std_session(self)
        self.assertEqual(self.found(s, entries=needs), [("setting_missing", "entry", MOVES, ["甲"])])
        self.assertEqual(self.found(s, entries=edit("遊戲動畫#1", needs=["look", "settings"], will_test=False, skip_reason="other_site")), [])  # 不會測的不算
        by_case = edit("廠商入口圖#1", needs=["look", "settings"])  # 只由 case 判定：它自己寫的能力沒有人照著做
        self.assertEqual(self.found(s, entries=by_case), [])

    switch = Plan.switch

    def test_settings_written_in_an_unusual_way(self):
        s, _ = std_session(self)
        one = lambda **over: self.found(s, settings=[setting(**over)])
        whole_run = dict(timing="prepare", items=[])
        self.assertEqual(one(), [])
        self.assertEqual(one(**whole_run), [("setting_prepare_site", "setting", "S1", [])])
        self.assertEqual(one(**Plan.delete, **whole_run), [("setting_prepare_site", "setting", "S1", [])])
        self.assertEqual(one(**Plan.ban, **whole_run), [])  # 會員的設定整段時間改著是平常的事
        self.assertEqual(one(items=[]), [("setting_no_items", "setting", "S1", [])])
        self.assertEqual(one(**Plan.ban, items=[]), [("setting_no_items", "setting", "S1", [])])

    def test_settings_for_items_that_are_not_tested_with_them(self):
        s, _ = std_session(self)
        idle = [("setting_items_not_tested", "setting", "S1", [MOVES])]
        self.assertEqual(self.found(s, settings=[setting()], entries=lambda es: es), idle)  # needs 沒有寫 settings
        skipped = edit("遊戲動畫#1", needs=["look", "settings"], will_test=False, skip_reason="other_site")
        self.assertEqual(self.found(s, settings=[setting()], entries=skipped), idle)
        both = [MOVES, "電子/測試內容/廠商名稱#1"]
        self.assertEqual(self.found(s, settings=[setting(items=both)], entries=edit("遊戲動畫#1", needs=["look", "settings"])),
                         [("setting_items_not_tested", "setting", "S1", both[1:])])
        self.assertEqual(self.found(s, settings=[setting(items=both)]), [])

    def test_accounts_under_an_agent_that_the_plan_does_not_name(self):
        s, _ = std_session(self)
        one = lambda **over: self.found(s, settings=[setting(**{**self.switch, **over})])
        self.assertEqual(one(), [])  # member02 在 agent01 底下、不在 TEST_ACCOUNTS，affects 有列
        self.assertEqual(one(affects=[]), [("setting_affects_missing", "setting", "S1", ["member02"])])
        without = {key: value for key, value in self.switch.items() if key != "affects"}
        self.assertEqual(self.found(s, settings=[setting(**without)]), [("setting_affects_missing", "setting", "S1", ["member02"])])
        self.assertEqual(one(affects=["member09"]), [("setting_affects_missing", "setting", "S1", ["member02"])])
        apart = [{"name": "member01", "role": "main", "agent": "agent01"}, {"name": "member02", "role": "second", "agent": "agent02"}]
        self.assertEqual(self.found(s, settings=[setting(**{**self.switch, "affects": []})], members=apart), [])  # 底下只有 TEST_ACCOUNTS 的會員
        self.assertEqual(self.found(s, settings=[setting(affects=[])]), [])  # 不是改在代理

    def test_what_is_said_names_what_to_look_at(self):
        s, _ = std_session(self)
        mk_plan(s, settings=[setting(**{**self.switch, "affects": []})], entries=lambda es: es)
        texts = {each["code"]: each["text"] for each in plan_validate.to_check(s)}
        self.assertTrue(texts["setting_affects_missing"].endswith("：member02"), texts)
        self.assertTrue(texts["setting_items_not_tested"].endswith("：" + MOVES), texts)

    def test_everything_at_once_comes_in_the_order_of_the_plan(self):
        s, _ = std_session(self, items=[*ITEMS, ("禁玩", "正確提示")])
        found = self.found(s, settings=[setting(timing="prepare", items=[]), setting(id="S2", target="8002/1", items=[])],
                           entries=lambda es: edit("金額顯示#1", scope="provider", **TESTED)(edit("遊戲動畫#1", needs=["look", "settings"])(es)))
        self.assertEqual([(code, item_id) for code, _, item_id, _ in found],
                         [("bets_once", "甲"), ("setting_prepare_site", "S1"), ("setting_no_items", "S2"), ("setting_missing", MOVES), ("setting_not_planned", "電子/測試內容/禁玩#1")])


if __name__ == "__main__":
    unittest.main()
