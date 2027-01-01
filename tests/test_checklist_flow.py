# -*- coding: utf-8 -*-
"""流程文件（SKILL 與它的說明、三個代理）寫的指令、代碼、範例，跟程式是不是一致。只看文件與程式，不執行測試流程。

每一項通不通過由 AI 看畫面判定，這幾份文件就是 AI 的規範：指令照抄會不會被程式拒絕、代碼是不是程式認得的、
範例程式收不收、文件互相指到的章節在不在，都在這裡對。
"""

import os, sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from checklist_samples import *  # noqa: E402,F403

HERE, AGENTS = os.path.join(".claude", "skills", "test-checklist"), os.path.join(".claude", "agents")
SKILL, PLAN, SITE, BET, BACKOFFICE, SHEET = (os.path.join(HERE, name) for name in ("SKILL.md", "plan.md", "site.md", "bet.md", "backoffice.md", "sheet.md"))
TESTER, RUNNER, AUDITOR = (os.path.join(AGENTS, f"checklist-{name}.md") for name in ("site-tester", "game-runner", "auditor"))
NAMED = (SKILL, PLAN, SITE, BET, BACKOFFICE, SHEET, TESTER, RUNNER, AUDITOR)  # 這九份一定要有
# 這條流程的每一份說明：之後放進這兩個資料夾的別份說明，也照同樣的規則檢查
FLOW = NAMED + tuple(sorted(
    path for folder, start in ((HERE, ""), (AGENTS, "checklist-")) for name in os.listdir(os.path.join(ROOT, folder))
    if name.startswith(start) and name.endswith(".md") for path in [os.path.join(folder, name)] if path not in NAMED))
FIELDS = os.path.join("docs", "checklist-run.md")
OTHERS = ("README.md", "CLAUDE.md", FIELDS, os.path.join("docs", "architecture-plan.md"))
VALUE = r"<[^<>\n]+>"


def doc(path):
    return read_text(os.path.join(ROOT, path))


def commands_in(text):
    """文件裡寫的每一個指令 (程式, 後面的字)；前面有沒有 python3 scripts/checklist/ 都算。"""
    return [(name, rest.strip()) for name, rest in re.findall(rf"\b([a-z_]+\.py)((?:[^`\n<&|]|{VALUE})*)", text)]


def action_of(rest):
    found = re.match(r"([a-z][a-z-]*)(?=\s|$)", rest)
    return found[1] if found else None


def help_of(script, action):
    """那支程式（與動作）的說明，跟在命令列加 --help 印的相同。程式名稱要換成它自己的：在測試裡呼叫時，印出來的會是測試程式的名稱。"""
    with mock.patch.object(sys, "argv", [script]):
        return call(script, *([action] if action else []), "--help").stdout


def examples_in(path):
    """一份文件裡的 JSON 範例，照順序。"""
    return re.findall(r"```json\n(.*?)```", doc(path), re.DOTALL)


def programs():
    """scripts/checklist 裡的（全部的 .py 與 .js, 其中可以在命令列執行或貼進瀏覽器的）。"""
    have = {name for name in os.listdir(CK) if name.endswith((".py", ".js"))}
    return have, {name for name in have if name.endswith(".js") or '__name__ == "__main__"' in read_text(os.path.join(CK, name))}


def bare_values(command):
    """一個指令裡沒有放在單引號裡的 <值>。"""
    return set(re.findall(VALUE, re.sub(r"'[^']*'", "", command)))


class Commands(unittest.TestCase):
    # 指令裡沒有加引號的值：編號、雜湊與固定的字，裡面不會有 shell 會換掉的字
    BARE = {"<i>", "<那一段的 check>", "<全部內容的 check>", "<readerCheck>", "<count>", "<gid>", "<編號>", "<行號>", "<結果>", "<檔名>", "<輸出的 package>"}
    # 要附測試人員原話的指令
    NEEDS_WORDS = re.compile(r"plan_approve\.py approve|checks_append\.py (?:ruling|skip|unskip|void-line)|bugs\.py decide"
                             r"|audit\.py (?:on|off)|settings\.py close [^`\n]*--left|(?:fill|sheet_batch)\.py [^`\n]*--accept|retest\.py (?:decide|check [^`\n]*--accept)")

    def test_how_commands_are_read(self):
        """下面幾個檢查都靠這幾個函式取指令：先確定取得對，而且錯的寫法真的看得出來。"""
        self.assertEqual(commands_in("執行 `python3 scripts/checklist/runs.py roles --session '<S>'` 列的 `browser`"), [("runs.py", "roles --session '<S>'")])
        self.assertEqual(commands_in("python3 scripts/checklist/checks_append.py skip --session '<S>' --item '<識別碼>' <<'QUOTE'"),
                         [("checks_append.py", "skip --session '<S>' --item '<識別碼>'")])
        self.assertEqual(commands_in("`fill.py`、`bugs.py` 用剛讀的內容做成批次"), [("fill.py", ""), ("bugs.py", "")])
        self.assertEqual([action_of(rest) for rest in ("copy-lists --from '<第一站>'", "--session '<S>'", "list 的", "")], ["copy-lists", None, "list", None])
        self.assertEqual(bare_values("runs.py copy-plan --from '<第一站>' --to <S> --file '<S>/part.json'"), {"<S>"})
        self.assertNotIn("runs.py no-such-action", help_of("runs.py", "no-such-action"))
        self.assertIn("runs.py roles", help_of("runs.py", "roles"))
        self.assertNotIn("--no-such-option", help_of("runs.py", "roles"))

    def test_every_program_is_used_and_every_named_program_exists(self):
        have, started = programs()
        named = set(re.findall(r"\b([a-z_]+\.(?:py|js))\b", "\n".join(map(doc, FLOW))))
        self.assertEqual(started - named, {"config.py"})  # 設定檔由 sites.py 讀寫
        for path in FLOW + (FIELDS,):  # 欄位文件也只講這條流程：提到的程式都要還在
            with self.subTest(path):
                named = set(re.findall(r"\b([a-z_]+\.(?:py|js))\b", doc(path)))
                self.assertEqual(sorted(name for name in named - have if not os.path.isfile(os.path.join(ROOT, "scripts", name))), [])

    def test_every_path_under_scripts_checklist_exists(self):
        """寫成 scripts/checklist/<檔名> 的，都要是還在的程式：拿掉的程式，文件不能還叫人去執行。"""
        for path in FLOW + OTHERS:
            with self.subTest(path):
                named = set(re.findall(r"scripts/checklist/([a-z_]+\.(?:py|js))\b", doc(path)))
                self.assertEqual(sorted(name for name in named if not os.path.isfile(os.path.join(CK, name))), [])

    def test_every_command_is_accepted(self):
        """每一個指令，程式都認得它的動作與每一個參數。"""
        commands, started = {}, programs()[1]  # 沒有命令列的（codes.py 這類）只是被提到，不是指令
        for path in FLOW + OTHERS:
            for command in commands_in(doc(path)):
                if command[0] in started:
                    commands.setdefault(command, []).append(os.path.basename(path))
        self.assertGreater(len(commands), 60)  # 主流程三份就有 64 個；少於這個數，多半是取指令的寫法壞了，沒有取到
        shown = {}
        for (script, rest), where in sorted(commands.items()):
            action = action_of(rest)
            with self.subTest(f"{script} {rest}（{'、'.join(dict.fromkeys(where))}）"):
                if (script, action) not in shown:
                    shown[script, action] = help_of(script, action)
                text = shown[script, action]
                self.assertIn(f"{script} {action}" if action else script, text)
                self.assertEqual([option for option in re.findall(r"--[a-z][a-z0-9-]*", rest) if option not in text], [])

    def test_values_are_safe_from_the_shell(self):
        """雙引號裡的 $ 與反引號會被 shell 換掉：值都用單引號；沒有引號的只能是編號、雜湊與固定的字。"""
        seen = set()
        for path in FLOW:
            with self.subTest(path):
                commands = [" ".join(command) for command in commands_in(doc(path))]
                self.assertEqual([command for command in commands if '"' in command], [])
                bare = {value for command in commands for value in bare_values(command)}
                self.assertEqual(sorted(bare - self.BARE), [])
                seen |= bare
        self.assertEqual(sorted(self.BARE - seen), [])  # 沒有人用的要從名單拿掉

    def test_the_testers_words_are_sent_unchanged(self):
        """測試人員的原話用加引號的 here-document 送。"""
        for line in ("python3 scripts/checklist/settings.py close --session '<S>' --id <編號> --left <<'QUOTE'",
                     "python3 scripts/checklist/fill.py layout --session '<S>' --accept <<'QUOTE'",
                     "python3 scripts/checklist/bugs.py decide --session '<S>' --key '<key>' --register no <<'QUOTE'"):
            self.assertRegex(line, self.NEEDS_WORDS)
        self.assertNotRegex("`python3 scripts/checklist/fill.py layout --session '<S>'`；測試人員說明過的加 `--accept`", self.NEEDS_WORDS)
        for path in FLOW:
            text = doc(path)
            lines = [line.strip() for line in text.splitlines() if "python3 scripts/checklist/" in line and self.NEEDS_WORDS.search(line)]
            with self.subTest(path):
                self.assertEqual([line for line in lines if not line.endswith("<<'QUOTE'")], [])
                self.assertEqual(len(re.findall(r"(?m)^ *QUOTE$", text)), len(lines))
        shown = {found[0].split()[1] for line in doc(SKILL).splitlines() if "python3 scripts/checklist/" in line for found in [self.NEEDS_WORDS.search(line)] if found}
        self.assertEqual(sorted({"approve", "ruling", "skip", "unskip", "void-line", "decide", "on"} - shown), [])  # 主對話會用到的七種，每一種都有照抄的範例


class Front(unittest.TestCase):
    """遊戲分頁不在最前面時會被瀏覽器放慢：規範要寫自己切回來，下注的片段要先切才按。"""

    def test_the_rule_is_in_the_testers_document(self):
        rules = doc(SITE).split("## 守則")[1].split("\n## ")[0]
        self.assertIn("遊戲分頁不在最前面時，自己切回來", rules)
        self.assertIn("遊戲分頁不在視窗最前面時，AI 自己切回來", doc("CLAUDE.md"))

    def test_the_bet_comes_to_the_front_before_anything_is_looked_at_or_pressed(self):
        code = re.search(r"```js\n(.*?)```", doc(BET).split("## 按一次並截圖")[1], re.S)[1]
        steps = [code.index(step) for step in ("沒有按'", "await page.bringToFront();", "await look(0)", "page.mouse.down()")]
        self.assertEqual(steps, sorted(steps))


class Words(unittest.TestCase):
    # 瀏覽器工具的名稱與參數、JSON 的字：不是清單測試的程式定的
    ELSEWHERE = {"filename", "jpeg", "css", "scale", "clip", "url", "find", "file_upload", "null", "true", "false"}
    # <S> 裡由 AI 寫的檔案，照 SKILL 守則寫的順序
    WRITTEN_BY_AI = ["plan.json", "part.json", "row.json", "notes.md", "setting.json", "records.json", "bug.json", "finding.json", "evidence/", "readings.json"]

    def test_every_code_is_one_the_programs_know(self):
        """文件裡用反引號寫的代碼、欄位名稱，程式裡都要有：改過名稱而文件沒有改，會照著舊的寫。"""
        sources = "\n".join(read_text(os.path.join(CK, name)) for name in os.listdir(CK) if name.endswith((".py", ".js")))
        known = set(re.findall(r"[a-z][a-z0-9_]*", sources)) | self.ELSEWHERE
        for path in FLOW:
            with self.subTest(path):
                found = set(re.findall(r"`([a-z][a-z0-9_]+)`", doc(path)))
                self.assertEqual(sorted(word for word in found - known if not word.startswith("browser_")), [])

    def test_nothing_is_said_to_be_impossible_yet(self):
        old = r"這一版(?:還)?(?:不能|只測|不下注|只列出)|尚未開放|capability_off|第 1a 段|BUG_IMAGE_FOLDER"
        for bad in ("這一版還不能測", "寫入表單尚未開放", "目前是第 1a 段"):
            self.assertRegex(bad, old)
        for path in FLOW + OTHERS:
            with self.subTest(path):
                self.assertEqual(re.findall(old, doc(path)), [])

    def test_characters_replaced_in_file_names_are_the_ones_the_programs_replace(self):
        import common

        replaced = sorted(chr(code) for code in range(32, 127) if chr(code) != "_" and common.safe_name(chr(code)) == "_")
        said = {path: found[1].split(" ") for path in FLOW for found in [re.search(r"遊戲商名稱裡有 `([^`]+)` 時，檔名裡的那個字", doc(path))] if found}
        self.assertIn(SKILL, said)
        for path, shown in said.items():
            with self.subTest(path):
                self.assertEqual(sorted(shown), replaced)

    def test_files_the_ai_writes_are_said_in_both_documents(self):
        rule = next(line for line in doc(SKILL).splitlines() if "由 AI 寫的檔案只有" in line)
        names = re.findall(r"`([a-z]+(?:\.json|\.md|/))`", rule)
        self.assertEqual(names, self.WRITTEN_BY_AI)
        table = [line for line in doc(FIELDS).splitlines() if line.startswith("|") and "由 AI 寫" in line]
        self.assertEqual([name for name in names if not any(name in line for line in table)], [])

    def test_the_list_of_files_the_ai_writes_is_what_the_flow_uses(self):
        """名單不多不少：列的每一個檔案，流程裡真的有地方用到；流程叫 AI 寫在資料夾裡的檔案，都在名單上。"""
        texts = {path: doc(path) for path in FLOW}
        rest = "\n".join(line for text in texts.values() for line in text.splitlines() if "由 AI 寫的檔案只有" not in line)
        self.assertEqual([name for name in self.WRITTEN_BY_AI if name not in rest], [])
        for path, text in texts.items():
            with self.subTest(path):
                told = set(re.findall(r"(?:寫成|寫進|寫|存成|彙總成|記在) `<[^<>`]+>/([a-z_-]+\.(?:json|md))`", text))
                self.assertEqual(sorted(told - set(self.WRITTEN_BY_AI)), [])

    def test_only_what_cannot_be_found_out_is_asked(self):
        """開始前只問表單連結；遊戲商名稱、圖片資料夾、類型、全測或抽測、用 Chrome、一站一站或同時多站、要跑哪幾站都自己決定，寫在「不問、自己決定的」。"""
        section = doc(SKILL).split("## 一、詢問")[1].split("\n## ")[0]
        asked = re.findall(r"(?m)^(\d)\. \*\*([^*]+)\*\*", section.split("**不問、自己決定的**")[0])
        self.assertEqual(asked, [("1", "Bug 表單連結")])
        not_asked = section.split("**不問、自己決定的**")[1]
        for word in ("**遊戲商名稱**", "**Bug 圖片資料夾**", "**類型**", "**全測還是抽測**", "**用 Chrome 讀寫表單**", "一站一站跑，還是同時多站跑", "要跑哪幾站", "從 Case 分頁讀", "主測站", "抽測站"):
            self.assertIn(word, not_asked)
        start = doc(SKILL).split("## 開始：第一則回覆就是問題")[1].split("\n## ")[0]
        for word in ("只執行這一行", "不看 `reports/` 裡以前的資料夾", "不執行 `check_setup.py`", "不檢查環境", "不向測試人員報告"):
            self.assertIn(word, start)
        self.assertNotIn("請測試人員確認", doc(SKILL).split("## 七、")[1].split("\n## ")[0].replace("不是要請測試人員確認", ""))

    def test_main_sites_are_finished_before_sampled_sites(self):
        """主測站全部測完才測抽測站：選站、開頁面、先看一遍、派測試員四個地方都要寫，漏一個就會有抽測站先跑。"""
        def section(title):
            return doc(SKILL).split(f"\n## {title}")[1].split("\n## ")[0]

        for title, word in (("一、", "全部的主測站都測完，才開始測抽測站"), ("三、", "還沒輪到的抽測站不開頁面"),
                            ("五、", "抽測站等主測站都測完"), ("八、", "全部的主測站都測完才派抽測站")):
            with self.subTest(title):
                self.assertIn(word, section(title))

    def test_sections_and_files_referred_to_exist(self):
        """文件指到別份文件的某一節（x.md「某一節」）或連到別的檔案時，那一節、那個檔案要在。"""
        def find(name, folder):
            return next((found for found in (os.path.join(ROOT, folder, name), os.path.join(ROOT, name), os.path.join(ROOT, HERE, name)) if os.path.isfile(found)), None)

        for path in FLOW:
            text, folder = doc(path), os.path.dirname(path)
            with self.subTest(path):
                self.assertEqual([link for link in re.findall(r"\]\(([^)#\s]+)\)", text) if not link.startswith("http") and not find(link, folder)], [])
                missing = []
                for name, title in re.findall(r"(?<![>A-Za-z0-9_/.-])([A-Za-z0-9_/.-]+\.md)`?(?:\]\([^)]*\))?「([^」]+)」", text):  # <S>/notes.md 這種是資料夾裡的檔案，不算
                    there = find(name, folder)
                    headings = [line for line in read_text(there).splitlines() if line.startswith("#")] if there else []
                    if not any(title in line for line in headings):
                        missing.append(f"{name}「{title}」")
                self.assertEqual(missing, [])


class Examples(unittest.TestCase):
    """文件裡每一個 JSON 範例，都交給程式自己的檢查看一次：範例寫錯，AI 照著寫就會被擋下。"""

    def write(self, example):
        path = os.path.join(temp_dir(self), "example.json")
        write_json(path, example)
        return path

    def check(self, example):
        """檢查一個範例，回傳它是哪一種；不合就讓測試失敗。"""
        import bugs, checks_append, fill, plan_validate, runs, settings
        from shapes import wrong_keys

        def exactly(value, shape, optional=()):
            self.assertEqual((wrong_keys(value, shape), [key for key in value if key not in shape and key not in optional]), ([], []))

        if isinstance(example, list) and example and all(isinstance(reading, dict) and "audit_id" in reading for reading in example):
            for reading in example:
                self.assertEqual((sorted(reading), all(isinstance(value, str) for value in reading.values())), (["audit_id", "reading", "reason", "seen"], True))
            return "複查的判讀"
        if isinstance(example, list) or "item_id" in example:
            rows = example if isinstance(example, list) else [example]
            self.assertTrue(rows)
            for row in rows:
                row = {"evidence": [], **row}  # 沒有附截圖的可以不寫，跟 checks_append 一樣
                self.assertEqual(wrong_keys(row, checks_append.ROW_SHAPE), [])
                checks_append.check_observed(row)
                if row["verdict"] in ("pass", "fail"):
                    self.assertTrue(row["observed"].get("looked_at") and row["observed"].get("seen"))
                self.assertTrue(row["verdict"] != "fail" or row["evidence"])  # 未通過一定要附
                self.assertEqual([name for name in row["evidence"] if not re.fullmatch(r"evidence/[^/]+", name)], [])
            return "結果列"
        if "captured_at" in example:
            self.assertEqual((set(example), plan_validate.is_games(example["games"])), ({"provider", "games", "captured_at"}, True))
            return "大廳遊戲清單"
        if "rows" in example:
            self.assertTrue(fill.read_rows(self.write(example)))
            return "投注紀錄"
        if "cells" in example:
            settings.request_of(self.write(example))
            return "改設定前記的一筆"
        if "place" in example:
            bugs.read_request(self.write(example), bugs.FINDING)
            return "清單沒有的問題"
        if "key" in example:
            request = bugs.read_request(self.write(example), bugs.WRITE, bugs.WRITE_OPTIONAL)
            if request["text"] is not None:
                self.assertEqual(list(bugs.text_problems("甲", request["text"])), [])
                self.assertEqual(bugs.lines_for_bets({"counted": []}, request)[1], [])  # 寫了注單號或局號，就要有下注帳號與日期
            return "Bug"
        if "entries" in example:
            exactly(example, runs.OWN_PARTS)
            for key, shape, optional in (("members", plan_validate.MEMBER_SHAPE, ()), ("settings", plan_validate.SETTING_SHAPE, ("affects",)),
                                         ("providers", {name: check for name, check in plan_validate.PROVIDER_SHAPE.items() if name != "type"}, ())):
                for part in example[key]:
                    exactly(part, shape, optional)
            return "另一站自己的部分"
        if "method" in example:
            exactly(example, plan_validate.ENTRY_SHAPE)
            return "計畫的一項"
        if "timing" in example:
            exactly(example, plan_validate.SETTING_SHAPE, ("affects",))
            return "計畫的一筆設定"
        if "verdict" in example and "site" in example:
            import retest
            retest.read_result(self.write(example))
            return "複驗一站的結果"
        self.fail(f"不知道這是哪一種檔案的範例：{sorted(example)}")

    def test_examples_are_accepted(self):
        seen = set()
        for path in FLOW:
            for nth, block in enumerate(examples_in(path), 1):
                with self.subTest(f"{path} 第 {nth} 個範例"):
                    seen.add(self.check(json.loads(block)))
        # 這幾種檔案 AI 每次都要寫，至少各有一個照抄就能用的範例
        self.assertEqual(sorted({"結果列", "大廳遊戲清單", "投注紀錄", "改設定前記的一筆", "Bug", "另一站自己的部分", "計畫的一項", "計畫的一筆設定", "複查的判讀"} - seen), [])

    def test_a_wrong_example_is_refused(self):
        """上面的檢查真的會擋：每一種各改壞一處，都要不通過。"""
        from common import Refused

        entry = {"id": "x", "scope": "game", "kind": "money", "method": {"source": "supplement", "text": "下一注"}, "derive_from": [], "own_test": True,
                 "expect": "餘額相符", "fail_when": "餘額不符", "search_places": ["遊戲內"], "needs": ["bet"], "will_test": True, "skip_reason": None,
                 "skip_quote": None, "motion": False, "is_launch": False, "governs": []}
        self.assertEqual(self.check(entry), "計畫的一項")
        bad = (
            {"rows": [{"key": "member01 遊戲一", "測試時間": "2026/12/29 14:01", "測試帳號": "member01", "遊戲商": "甲", "遊戲名稱": "遊戲一",
                       "總投注額": "1,000", "總輸贏": "15", "進入時資產": "1000", "離開時資產": "985"}]},  # 金額有千分位
            {"key": "甲:項目", "type": "功能", "text": "餘額沒有扣款。", "shots": ["evidence/a.jpg"], "bill_nos": ["N1"]},  # 有注單號，沒有下注帳號與日期
            {"key": "甲:項目", "type": "功能", "text": "餘額沒有扣款。", "shots": ["evidence/a.jpg"], "bets": ["B1"]},  # 舊的欄位
            {"setting": "S1", "page": "會員資料", "target": "member01", "cells": [], "shots": ["evidence/a.jpg"]},  # 沒有寫改哪一格
            {"providers": [], "members": [], "entries": []},  # 少了 settings
            {**entry, "params": {"about": "all"}},  # 舊的欄位
            [{"audit_id": "a1", "reading": "pass", "seen": "看到入口圖"}],  # 少了 reason
            {"provider": "甲", "game": None, "place": "大廳", "seen": "圖破了", "shots": ["evidence/a.jpg"], "bets": []},  # 舊的欄位
            {"hello": 1},
        )
        for example in bad:
            with self.subTest(json.dumps(example, ensure_ascii=False)[:60]):
                with self.assertRaises((AssertionError, Refused)):
                    self.check(example)

    def test_settings_table_in_plan_md_is_the_programs(self):
        """plan.md 列的十種設定與各自可以用的層級，要跟程式的相同。"""
        import codes

        rows = re.findall(r"(?m)^\| `([a-z_]+)` \| ([^|]+) \| ([^|]+) \|$", doc(PLAN))
        shown = {code: (label.strip(), tuple(re.findall(r"`([a-z]+)`", levels))) for code, label, levels in rows}
        self.assertEqual(shown, {code: (about["label"], tuple(about["levels"])) for code, about in codes.SETTINGS.items()})


class Agents(unittest.TestCase):
    @staticmethod
    def tools(path):
        return set(re.search(r"(?m)^tools: (.+)$", doc(path))[1].split(", "))

    def test_each_agent_has_what_it_needs_and_no_more(self):
        import runs

        browsers = {f"mcp__{name}__*" for name in runs.BROWSERS}
        self.assertEqual(self.tools(TESTER), browsers | {"mcp__playwright-mobile__*", "Agent", "Read", "Write", "Bash"})
        self.assertEqual(self.tools(RUNNER), browsers | {"mcp__playwright-mobile__*", "Read", "Write", "Bash"})  # 手機版抽測也派它
        self.assertEqual(self.tools(AUDITOR), {"Read", "Write"})  # 沒有瀏覽器，也不能執行程式去看原本的結果

    def test_every_agent_named_in_the_flow_exists(self):
        named = set(re.findall(r"`(checklist-[a-z-]+)`", "\n".join(map(doc, FLOW + OTHERS))))
        files = {name.removesuffix(".md") for name in os.listdir(os.path.join(ROOT, ".claude", "agents")) if name.startswith("checklist-")}
        self.assertEqual(named & files, files)
        self.assertEqual({name for name in named - files if not name.startswith("checklist-run")}, set())


class Permission(unittest.TestCase):
    TITLE = "按清單測試的額外授權"

    def test_it_is_defined_only_in_claude_md_and_pointed_to(self):
        claude = doc("CLAUDE.md")
        self.assertEqual(claude.count("## " + self.TITLE), 1)
        self.assertEqual([path for path in FLOW + OTHERS if path != "CLAUDE.md" and "## " + self.TITLE in doc(path)], [])
        for start in ("- **Skill 不跨站、不登入**", "- **注額規則**", "- **卡住換新分頁**", "- **後台**", "- 🔴 **測試產物一律歸位到"):
            with self.subTest(start):
                self.assertIn(self.TITLE, next(line for line in claude.splitlines() if line.startswith(start)))

    def test_every_opened_action_names_its_check(self):
        section = doc("CLAUDE.md").split("## " + self.TITLE)[1].split("\n## ")[0]
        for word in ("host_check.py", "plan_approve.py", "settings.py", "只寫程式列出的格子", "改回", "/test-game-brand", "evidence/"):
            with self.subTest(word):
                self.assertIn(word, section)


if __name__ == "__main__":
    unittest.main()
