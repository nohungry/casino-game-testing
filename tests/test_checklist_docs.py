# -*- coding: utf-8 -*-
"""欄位文件、設定檔範本與公開 repo 的檢查。

流程文件（SKILL 與它的說明、代理檔）寫的指令、代碼、範例跟程式一不一致，在 test_checklist_flow.py，這裡不重複。
這裡看的是：
  - 欄位文件（docs/checklist-run.md）與程式實際寫出的檔案、欄位，兩個方向都一致（EveryField）；
  - 欄位文件與 SKILL 對「哪些檔案由 AI 寫」說的相同、.env.example、哪些程式沒有命令列（Docs）；
  - 進版前的掃描、Python 版本、公開的 repo 不能有真的資料。
資料全部是編造的；要驗證的那一次用命令列執行，準備樣本的在同一個行程裡執行，純函式直接呼叫。
"""

import ast
import os, sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from checklist_samples import *  # noqa: E402,F403

DOCUMENT = os.path.join(ROOT, "docs", "checklist-run.md")
WORD = re.compile(r"[a-z][a-z0-9_]*")
# 欄位文件裡的 JSON 範例：（哪一種檔案, 只有它有的鍵）。每一種剛好一個，樣本照抄去寫（WholeSession）
EXAMPLES = (("row.json", "item_id"), ("setting.json", "cells"), ("finding.json", "place"), ("bug.json", "key"), ("records.json", "rows"))
# 改成每一項由 AI 判定時（2026-12-29）拿掉的檔案與欄位：文件不能再寫，而且下面的檢查要真的看得到它們（EveryField.test_what_was_removed_would_be_found）
REMOVED_FILES = ("bets.jsonl", "movements.jsonl", "bills.jsonl", "captures/", "active-sessions.json", "navigation-blocked.jsonl")
REMOVED_WORDS = ("from_logs", "also_look", "params", "waiting", "ai_verdict_differs", "no_reference", "open_bets", "stakes_left", "anomalies", "unknown_bills",
                 "bills_not_read", "settings_changed", "movements", "bills", "captures")


def code_in(document):
    """文件裡寫成程式碼的文字：反引號裡的，與範例區塊裡的。"""
    blocks = re.findall(r"```.*?```", document, re.DOTALL)
    return blocks + re.findall(r"`([^`\n]+)`", re.sub(r"```.*?```", "", document, flags=re.DOTALL))


def examples_in(document):
    """欄位文件裡的 JSON 範例 {哪一種檔案: 內容}。每一種剛好一個；多了、少了、認不出來的都不行。"""
    found = {}
    for block in re.findall(r"```json\n(.*?)```", document, re.DOTALL):
        example = json.loads(block)
        names = [name for name, key in EXAMPLES if isinstance(example, dict) and key in example]
        if len(names) != 1 or names[0] in found:
            raise AssertionError(f"docs/checklist-run.md 的這個範例認不出是哪一種檔案，或同一種有兩個：{block[:80]}")
        found[names[0]] = example
    missing = [name for name, _ in EXAMPLES if name not in found]
    if missing:
        raise AssertionError(f"docs/checklist-run.md 少了這幾種檔案的範例：{'、'.join(missing)}")
    return found


def file_tables(document):
    """欄位文件第 1 節的三張表：測試階段資料夾、共用資料夾、資料夾外面。每一張是 [(檔名, 那一列的文字)]。"""
    section = document.split("\n## 1. ")[1].split("\n## ")[0]
    tables = [block.splitlines()[2:] for block in re.split(r"\n\n+", section) if block.startswith("|")]
    return [[(name, line) for line in table for name in re.findall(r"`([^`]+)`", line.split("|")[1])] for table in tables]


def is_file(pattern, path):
    """文件寫的檔名是不是這個檔案。<…> 是每次不同的部分；以 / 結尾的是資料夾，裡面的檔案都算。"""
    parts = re.split(r"(<[^<>]+>)", pattern)
    expression = "".join("[^/]+" if part.startswith("<") else re.escape(part) for part in parts)
    return re.fullmatch(expression + (".+" if pattern.endswith("/") else ""), path) is not None


def not_matched(table, paths):
    """（表裡沒有的檔案, 表裡有、卻沒有這種檔案的）。table 是 file_tables() 的一張，paths 是實際有的檔案。"""
    names = [name for name, _ in table]
    return (sorted(path for path in paths if not any(is_file(name, path) for name in names)),
            [name for name in names if not any(is_file(name, path) for path in paths)])


def words_the_programs_use():
    """程式裡寫成字串的字、具名參數的名稱，與瀏覽器腳本裡的字：寫進檔案的欄位與代碼都在裡面。變數名稱不算，所以拿掉的欄位不會因為還有同名的變數而漏掉。"""
    found = set()
    for name in sorted(name for name in os.listdir(CK) if name.endswith((".py", ".js"))):
        text = read_text(os.path.join(CK, name))
        if name.endswith(".js"):
            found |= set(WORD.findall(text))
            continue
        for node in ast.walk(ast.parse(text)):
            if isinstance(node, ast.Constant) and isinstance(node.value, str) and WORD.fullmatch(node.value):
                found.add(node.value)
            elif isinstance(node, ast.keyword) and node.arg:
                found.add(node.arg)
    return found


def unknown_words(document, known):
    """文件裡用反引號單獨寫的代碼與欄位名稱（例如 `seq`），程式沒有在用的。"""
    return sorted(set(re.findall(r"`([a-z][a-z0-9_]*)`", document)) - known)


class Docs(unittest.TestCase):
    SKILL = (".claude", "skills", "test-checklist", "SKILL.md")
    # scripts/checklist 裡沒有命令列、只給別的程式 import 的。新的程式不是有命令列（流程文件就要寫到，test_checklist_flow 會查），就是要加進這裡
    NOT_COMMANDS = {"bug_records.py", "bug_rules.py", "codes.py", "common.py", "form_report.py", "kinds.py", "money.py", "shapes.py", "sheet_layout.py",
                    "sheet_parse.py", "sites_report.py", "states.py", "targets.py"}

    def read(self, *p):
        return read_text(os.path.join(ROOT, *p))

    def test_programs_without_a_command_line_are_the_listed_ones(self):
        """沒有命令列的程式剛好是名單上的，而且每一支都還有別的程式在用：搬走不用的程式以後，不能留下沒有人用的。"""
        programs = {name: read_text(os.path.join(CK, name)) for name in os.listdir(CK) if name.endswith(".py")}
        started = {name for name, text in programs.items() if 'if __name__ == "__main__":' in text}
        self.assertEqual(set(programs) - started, self.NOT_COMMANDS)
        self.assertEqual({name for name, text in programs.items() if re.search(r"(?m)^def main\(", text)}, started)  # 有 main 卻不能執行的，是寫到一半
        for name in sorted(self.NOT_COMMANDS):
            users = [other for other, text in programs.items() if other != name and re.search(rf"(?m)^\s*(?:import|from) {name[:-3]}\b", text)]
            with self.subTest(name):
                self.assertTrue(users, f"{name} 沒有任何程式在用")

    def test_every_command_line_in_the_skill_is_accepted(self):
        """SKILL 裡寫的每一個指令，程式都認得它的動作與每一個參數。用命令列真的執行；全部流程文件的在 test_checklist_flow（同一個行程裡）。"""
        commands = re.findall(r"python3 scripts/checklist/(\w+\.py)((?:[^`\n<]|<[^>\n]*>)*)", self.read(*self.SKILL))
        self.assertGreater(len(commands), 20)
        for script, rest in commands:
            action = re.match(r"\s+([a-z][a-z-]*)", rest)
            help_text = run(script, *([action[1]] if action else []), "--help").stdout
            with self.subTest(script + rest):
                self.assertEqual([option for option in re.findall(r"--[a-z][a-z0-9-]*", rest) if option not in help_text], [])
                self.assertIn(f"{script} {action[1]}" if action else script, help_text)

    def test_characters_replaced_in_file_names_are_the_ones_the_programs_replace(self):
        import common

        shown = re.search(r"遊戲商名稱裡有 `([^`]+)` 時，檔名裡的那個字一律換成 `_`", self.read(*self.SKILL))[1].split(" ")
        self.assertEqual(sorted(shown), sorted(chr(code) for code in range(32, 127) if chr(code) != "_" and common.safe_name(chr(code)) == "_"))

    def test_files_the_ai_writes_are_the_same_in_both_documents(self):
        """哪些檔案由 AI 寫，SKILL 的守則與欄位文件的表說的要剛好相同：少列一個，AI 就不知道那個檔要自己寫；多列一個，會去改程式寫的檔。

        SKILL 寫的是檔名（readings.json）或資料夾（evidence/），欄位文件寫的是資料夾裡的位置（audit/package-<編號>/readings.json）。
        """
        rule = next(line for line in self.read(*self.SKILL).splitlines() if "由 AI 寫的檔案只有" in line)
        said = re.findall(r"`([a-z]+(?:\.json|\.md|/))`", rule)
        listed = [name for name, line in file_tables(read_text(DOCUMENT))[0] if "由 AI 寫" in line]
        same = lambda name, path: path.startswith(name) if name.endswith("/") else path.split("/")[-1] == name
        self.assertGreater(len(said), 5)
        self.assertEqual(([name for name in said if not any(same(name, path) for path in listed)],
                          [path for path in listed if not any(same(name, path) for name in said)]), ([], []))

    def test_the_flow_documents_still_say_how_to_start_and_find_a_test(self):
        """舊版對 SKILL 的檢查裡，別的測試沒有在看的三件事：怎麼開始一次測試、中斷以後怎麼找出是哪一次、計畫的文字用 {遊戲商}（現在寫在 plan.md）。"""
        skill = self.read(*self.SKILL)
        self.assertRegex(skill, r"session_init\.py --env ")
        self.assertRegex(skill, r"status\.py --list")
        self.assertIn("{遊戲商}", self.read(".claude", "skills", "test-checklist", "plan.md"))

    def test_authorisation_is_defined_only_in_claude_md_and_pointed_to(self):
        title = "按清單測試的額外授權"
        claude = self.read("CLAUDE.md")
        self.assertEqual(claude.count("## " + title), 1)
        for p in (self.SKILL, ("README.md",), ("docs", "architecture-plan.md"), ("docs", "checklist-run.md")):
            self.assertNotIn("## " + title, self.read(*p))
        for start in ("- **Skill 不跨站、不登入**", "- **卡住換新分頁**", "- 🔴 **測試產物一律歸位到"):
            with self.subTest(start):
                line = next(l for l in claude.splitlines() if l.startswith(start))
                self.assertIn(title, line)

    def test_env_example_has_every_key_and_no_real_value(self):
        import config

        lines = [l for l in self.read(".env.example").splitlines() if l.strip() and not l.lstrip().startswith("#")]
        self.assertEqual(sorted(l.split("=")[0] for l in lines), sorted(config.REQUIRED_KEYS))
        for l in lines:
            self.assertIn(l.split("=", 1)[1], ("", "電子,小遊戲"))


class WholeSession:
    """一次測試從頭走到尾：兩站，每一種檔案、每一種紀錄都寫過。

    結果列由 AI 寫（有下注明細、有更正）；改一筆後台設定再改回；記一個清單沒有的問題、登記一個 Bug；補表單的欄位、填結果與投注紀錄；
    把一項全檢表補測的項目加進 Case 分頁。
    AI 寫的檔案照流程放在資料夾裡，內容用欄位文件的範例（examples），那幾次用命令列執行：範例寫錯，這裡就做不下去。
    表單是假的：sheets 是每個分頁現在的儲存格，讀一次存一個擷取檔。

    沒有走到的（這幾種的欄位沒有實際寫出來核對，只靠 test_every_code_in_the_document_is_one_the_programs_use 對字）：
    補分頁與欄位的步驟（表單什麼分頁都有，fill/layout.json 的 steps、columns、accepted 是空的）、Bug 的 same_as 與 not_a_bug 兩種寫法、
    測試人員決定不改回的設定（--left）、不再適用的裁決、不影響結果的其他遊戲與入口、Bug 複驗的資料夾。
    """

    GAMES = ("遊戲一", "遊戲二", "遊戲三", "遊戲四", "遊戲五", "遊戲六", "遊戲七", "遊戲八")
    BOOK = [{"name": "電子", "gid": "11"}, {"name": "測試案例-甲", "gid": "12"}, {"name": "投注紀錄", "gid": "13"}, {"name": "Buglist", "gid": "14"}]
    FOLDER = "https://drive.google.com/drive/folders/FOLDER0001"
    OTHER_ENV = GOOD_ENV.replace("示範站", "乙站").replace("dev-demo", "dev-other")
    LAUNCH, NAME, QUESTION = "電子/測試內容/遊戲入口圖#1", "電子/測試內容/廠商名稱#1", "電子/事前確認/是否有大廳#1"
    MOTION = "電子/測試內容/遊戲動畫#1"  # 補測的項目，每一款遊戲都通過：加進 Case 分頁的是它
    BUG_HEADS = ["編號", "日期", "站點", "裝置", "類型", "遊戲商", "問題說明", "圖片/影片", "處理狀態", "測試站複現", "trello卡片連結", "備註"]
    RECORD_HEADS = ["測試時間", "測試帳號", "遊戲商", "遊戲名稱", "總投注額", "總輸贏", "進入時資產", "離開時資產", "資產正確性", "", ""]

    def __init__(self, tc, examples):
        self.tc, self.examples, self.reads = tc, examples, itertools.count(1)
        self.first, self.home = std_session(tc, book=self.BOOK, games=self.GAMES, images=self.FOLDER)
        self.root, self.raw = os.path.dirname(self.first), os.path.join(self.first, "lists", "raw")
        self.plan_both_sites()
        self.write_results()
        self.change_a_setting()
        self.review()
        self.sheets = {
            "11": [list(row) for row in load(self.raw, "checklist-電子.json")["rows"]],
            "12": [list(row) for row in load(self.raw, "cases-甲.json")["rows"]],
            "13": [self.RECORD_HEADS, *([""] * 8 + ["派彩正確", "0", "0"] for _ in range(3))],  # 後面三欄是表單的公式
            "14": [self.BUG_HEADS, ["1", "2026/12/20", "示範站", "PC", "遊戲", "甲", "甲 遊戲九 說明頁打開是空白的", "", "已修復", "可複現", "", ""], *([""] * 12 for _ in range(4))],
        }
        self.sheets["11"][1][2:] = ["", ""]  # 全檢表的測試時間還沒有寫
        for row in self.sheets["11"][-5:]:
            row[2] = "0"  # 統計是公式
        self.register_a_bug()
        self.fill_the_form()
        self.stop_reviewing()
        self.finish()

    # ---- 小工具 ----

    def ok(self, script, *args, real=False, **kw):
        """執行一支程式，要成功；回傳最後一行。real 是用命令列執行。"""
        r = run(script, *args, env={"CHECKLIST_HOME": self.home}, **kw) if real else call(script, *args, home=self.home, **kw)
        self.tc.assertEqual(r.returncode, 0, f"{script} {' '.join(args)}\n{r.stdout}{r.stderr}")
        return last_json(r)

    def put(self, name, content, folder=None):
        """AI 寫的一個檔案，放在資料夾裡；回傳路徑。"""
        path = os.path.join(folder or self.first, name)
        (write_json if name.endswith(".json") else write_text)(path, content)
        return path

    def shots(self, names):
        """範例裡寫的截圖：做出那幾個檔案。"""
        for name in names:
            write_bytes(os.path.join(self.first, *name.split("/")), b"\xff\xd8\xff" + name.encode("utf-8"))  # JPEG 檔固定的開頭
        return names

    def row(self, suffix, game=None, **over):
        """寫一筆結果列（樣本的內容），回傳編號。"""
        r = add_row(self.tc, self.first, suffix, target={"game": game, "entrance": None}, **over)
        self.tc.assertEqual(r.returncode, 0, r.stdout + r.stderr)
        return last_json(r)["seq"]

    def hosts(self, folder):
        site = load(folder, "config.json")["site"]
        return ("--front-host", site["front_host"], "--admin-host", site["admin_host"])

    def read(self, gid):
        """讀一次分頁，回傳擷取檔的名稱。"""
        name = f"read-{next(self.reads)}"
        put_capture(self.tc, self.raw, name, self.sheets[gid], gid=gid)
        return name

    def paste(self, n):
        """照第 n 批寫進表單（公式格與圖片格變成應該顯示的），重新讀取，核對。"""
        batch = load(self.first, "fill", f"batch-{n}.json")
        rows = self.sheets[batch["gid"]]
        for cell in batch["cells"] + [cell for cell in batch["recomputed"] if cell["value"] is not None]:
            rows += [[] for _ in range(cell["row"] - len(rows))]
            rows[cell["row"] - 1] += [""] * (cell["col"] - len(rows[cell["row"] - 1]))
            rows[cell["row"] - 1][cell["col"] - 1] = cell["value"]
        self.ok("sheet_batch.py", "check", "--session", self.first, "--batch", str(n), "--after", self.read(batch["gid"]))

    # ---- 照流程的順序 ----

    def plan_both_sites(self):
        """加第二站、複製清單、兩站的計畫、確認（第二站只印跟第一站不同的），記下測法。"""
        self.other = self.ok("session_init.py", "--add-to", self.first, "--env", write_env(self.tc, self.OTHER_ENV))["sessions"][1]["session"]
        self.ok("runs.py", "copy-lists", "--from", self.first)
        plan = mk_plan(self.first, settings=[setting()])
        rewrite(self.first, lambda plan: edit("case/3", will_test=True, skip_reason=None)(plan["entries"]), "plan.json")
        shutil.copy(os.path.join(self.first, "evidence", "games-甲.json"), os.path.join(self.other, "evidence"))
        part = {"providers": [{key: value for key, value in provider.items() if key != "type"} for provider in plan["providers"]],
                "members": plan["members"], "settings": plan["settings"], "entries": []}
        self.ok("runs.py", "copy-plan", "--from", self.first, "--to", self.other, "--file", self.put("part.json", part, self.other))
        approve(self.tc, self.first, self.home)
        approve(self.tc, self.first, self.home, replace=True)
        self.ok("plan_render.py", "--session", self.other, "--same-as", self.first)
        self.ok("plan_approve.py", "approve", "--session", self.other, *self.hosts(self.other), stdin="可以")
        self.ok("plan_cache.py", "store", "--session", self.first)
        self.put("notes.md", "## 每一注\n\n- 15:02 member01 遊戲一 投注 1.00，贏分 0.50\n")
        os.makedirs(os.path.join(self.root, "site-notes"))
        write_text(os.path.join(self.root, "site-notes", "示範站.md"), "投注報表在「報表」選單。\n")

    def write_results(self):
        """遊戲二打不開、換替補；範例的那一筆（有下注明細）；一筆寫錯了再更正；遊戲三的下注未通過兩次；一項沒有這個功能；一項指定不測；一行讀不出來、作廢。"""
        for _ in range(3):
            self.row(self.LAUNCH, "遊戲二", verdict="fail")
        self.ok("checks_append.py", "substitute", "--session", self.first, "--provider", "甲", "--from", "遊戲二", "--to", "遊戲六")
        example = self.examples["row.json"]
        self.shots(example["evidence"])
        self.ok("checks_append.py", "row", "--session", self.first, "--file", self.put("row.json", example), real=True)
        fill_all(self.tc, self.first, skip=("case/3", "廠商名稱#1"))
        for game in ("遊戲六", "遊戲五", "遊戲八"):
            self.row("case/3", game)
        wrong = self.row("case/3", "遊戲四", observed={"looked_at": "遊戲四，最低投注額下一注", "seen": "下注前 999.50，投注 1.00，贏分 5.00，結算後 999.00"})
        self.row("case/3", "遊戲四", corrects=[wrong], note="更正：贏分是 0.50，原本抄成 5.00")
        for _ in range(2):
            self.row("case/3", "遊戲三", verdict="fail", observed={"looked_at": "遊戲三，最低投注額下一注", "seen": "下注前 999.50，投注 1.00，贏分 0，結算後 997.50；應該是 998.50"})
        self.row(self.NAME, verdict="no_feature", observed={"searched": [{"place": "遊戲選單", "evidence": 0}]})
        write = lambda action, *args, **kw: self.ok("checks_append.py", action, "--session", self.first, "--provider", "甲", *args, **kw)
        write("ruling", "--item", self.NAME, "--verdict", "no_feature", "--remember", stdin="沒有")
        for action in ("skip", "unskip", "skip"):
            write(action, "--item", self.QUESTION, stdin="照說的")
        checks = os.path.join(self.first, "checks.jsonl")
        append_text(checks, '{"type": "ro\n')
        self.ok("checks_append.py", "void-line", "--session", self.first, "--line", str(len(read_text(checks).splitlines())), stdin="作廢")

    def change_a_setting(self):
        """改以前記下（範例的那一筆），改回以後結案。"""
        example = self.examples["setting.json"]
        opened = self.ok("settings.py", "open", "--session", self.first, *self.hosts(self.first), "--file", self.put("setting.json", example), real=True)
        self.ok("settings.py", "close", "--session", self.first, "--id", opened["id"], "--shot", *self.shots(["evidence/s1-after.jpg"]))

    def review(self):
        """測試人員說這次也要複查。"""
        self.ok("audit.py", "on", "--session", self.first, stdin="這次也要複查")
        self.ok("checks_validate.py", "--session", self.first)
        review_all(self.tc, self.first)

    def stop_reviewing(self):
        """測試人員說這次不用再複查。"""
        self.ok("audit.py", "off", "--session", self.first, stdin="不用再複查了")

    def register_a_bug(self):
        """清單沒有的問題記下來，測試人員說不登記；確定的那一個寫說明、做成一批、寫進 Buglist、核對。他從表單刪掉，後來又復原。"""
        finding, bug = self.examples["finding.json"], self.examples["bug.json"]
        self.shots([*finding["shots"], *bug["shots"]])
        found = self.ok("bugs.py", "finding", "--session", self.first, "--file", self.put("finding.json", finding), real=True)
        before = self.read("14")
        self.ok("bugs.py", "write", "--session", self.first, "--before", before, "--file", self.put("bug.json", bug), real=True)
        self.ok("bugs.py", "ask", "--session", self.first, "--provider", "甲")
        self.ok("bugs.py", "decide", "--session", self.first, "--key", found["key"], "--register", "no", stdin="公告不是這間遊戲商的")
        batch = self.ok("bugs.py", "rows", "--session", self.first, "--before", before)["batch"]
        self.paste(batch)
        self.ok("bugs.py", "done", "--session", self.first, "--batch", str(batch))
        shown = self.sheets["14"]
        for rows, removed in (([row for row in shown if row[0] != "2"], [2]), (shown, [])):
            self.sheets["14"] = rows
            looked = self.ok("bugs.py", "rows", "--session", self.first, "--before", self.read("14"))
            self.tc.assertEqual([bug["no"] for bug in looked["removed"]], removed, looked)

    def fill_the_form(self):
        """補全檢表的表頭、核對，填結果，填投注紀錄（範例的那一份），把一項補測的項目加進 Case 分頁。"""
        for gid in ("11", "12", "13"):
            self.read(gid)
        for _ in range(4):
            out = self.ok("fill.py", "layout", "--session", self.first)
            self.tc.assertEqual((out["steps"], out["to_read"]), ([], []), out)  # 表單什麼分頁都有：只差表頭的格子
            for n in out["batches"]:
                self.paste(n)
            if out["done"]:
                break
        self.ok("fill.py", "layout-check", "--session", self.first)
        self.read("11"), self.read("12")
        for n in self.ok("fill.py", "results", "--session", self.first, "--provider", "甲")["batches"]:
            self.paste(n)
        self.read("13")
        made = self.ok("fill.py", "records", "--session", self.first, "--file", self.put("records.json", self.examples["records.json"]), real=True)
        self.tc.assertEqual(len(made["batches"]), 1, made)
        self.records_batch = made["batches"][0]
        self.paste(self.records_batch)
        self.read("12")
        listed = self.ok("fill.py", "supplements", "--session", self.first, "--provider", "甲", real=True)
        self.tc.assertEqual(([each["id"] for each in listed["items"]], listed["batches"]), ([self.NAME, self.LAUNCH, self.MOTION], []), listed)
        added = self.ok("fill.py", "supplements", "--session", self.first, "--provider", "甲", "--item", self.MOTION, real=True)
        self.tc.assertEqual(([(row["id"], [site["site"] for site in row["sites"]]) for row in added["rows"]], len(added["batches"])), ([(self.MOTION, ["示範站", "乙站"])], 1), added)
        self.supplements_batch = added["batches"][0]
        self.paste(self.supplements_batch)

    def finish(self):
        """最後留一行讀不出來的，再產生每一站的報告與全部站點的報告。"""
        append_text(os.path.join(self.first, "plan-changes.jsonl"), "{\n")
        call("checks_validate.py", "--session", self.first)  # 有讀不出來的行時是 1
        self.ok("summary.py", "--session", self.first)
        self.report = self.ok("runs.py", "report", "--session", self.first)["file"]


class EveryField(unittest.TestCase):
    """欄位文件與程式實際寫出的檔案、欄位，兩個方向都要一致。

    程式寫了、文件沒有的，是文件漏寫；文件寫了、程式已經沒有的，是文件沒有跟著拿掉。兩種都會讓人照著錯的寫。
    """

    FIELD = re.compile(r"[a-z][a-z0-9_]*")  # 遊戲商、遊戲、識別碼、清單名稱也會當鍵，不是欄位
    HASH = re.compile(r"[0-9a-f]{12}|[0-9a-f]{64}")
    SAME_AS_THE_FIRST = re.compile(r"\.(png|jpg)$|(package|key|batch|before)-[2-9]|/read-[0-9]+\.json$")  # 截圖、第二包（批）起、重新讀取的分頁
    LISTS = ["lists/raw/cases-甲.json", "lists/raw/checklist-電子.json", "lists/raw/index-book.json", "lists/raw/index-template.json",
             "lists/raw/template-checklist-電子.json", "lists/tabs.json", "lists/test-list.json"]
    FIRST_SITE = [
        ".lock", "audit.jsonl", "audit/.key-1.json", "audit/package-1/package.json", "audit/package-1/readings.json", "bug.json", "bugs-甲.json", "bugs.jsonl",
        "checks-validated.json", "checks.jsonl", "config.json", "evidence/games-甲.json", "fill/batch-1.json", "fill/before-1.json",
        "fill/layout-before-checklist-電子.json", "fill/layout.json", "fill/log.jsonl", "finding.json", "findings.jsonl", *LISTS, "notes.md",
        "plan-approval-history.jsonl", "plan-approval.json", "plan-approved.json", "plan-changes.jsonl", "plan-screen.json", "plan.json", "records.json", "review.json",
        "row.json", "session.json", "setting.json", "settings-journal.jsonl", "status.json", "summary-甲.md", "supplements.tsv"]
    OTHER_SITE = [".lock", "config.json", "evidence/games-甲.json", *LISTS, "part.json", "plan-approval.json", "plan-approved.json", "plan-screen.json", "plan.json",
                  "session.json", "supplements.tsv"]
    SHARED = [".lock", "decisions.json", "declined-bugs.json", "lists-seen.json", "plan-cache.json", "settings-journal.jsonl"]

    @classmethod
    def setUpClass(cls):
        owner = unittest.TestCase()
        cls.addClassCleanup(owner.doCleanups)
        cls.document = read_text(DOCUMENT)
        cls.made = WholeSession(owner, examples_in(cls.document))
        cls.first, cls.other, cls.shared = (cls.files_in(folder) for folder in (cls.made.first, cls.made.other, cls.made.home))
        sites = [os.path.basename(folder) + "/" for folder in (cls.made.first, cls.made.other)]
        cls.beside = [name for name in cls.files_in(cls.made.root) if not name.startswith(tuple(sites))]

    @classmethod
    def fields(cls, value):
        """一份 JSON 裡的每一個欄位名稱，包含內層的。"""
        inner = value.values() if isinstance(value, dict) else value if isinstance(value, list) else []
        found = {key for key in value if cls.FIELD.fullmatch(key) and not cls.HASH.fullmatch(key)} if isinstance(value, dict) else set()
        return found.union(*map(cls.fields, inner))

    @staticmethod
    def files_in(folder):
        return sorted(os.path.relpath(os.path.join(where, name), folder).replace("\\", "/") for where, _, names in os.walk(folder) for name in names)

    @staticmethod
    def content(folder, name):
        """一個檔案的內容；逐行紀錄檔是清單，讀不出來的行不算。"""
        if name.endswith(".json"):
            return load(folder, name)
        lines = read_text(os.path.join(folder, name)).splitlines() if name.endswith(".jsonl") else []
        return [json.loads(line) for line in lines if line.endswith("}")]

    def listed(self, names):
        return [name for name in names if not self.SAME_AS_THE_FIRST.search(name)]

    def test_these_are_the_files_that_get_written(self):
        """程式多寫了一種檔案，這裡會先知道：加進名單，欄位文件的表也要加。"""
        self.assertEqual(self.listed(self.first), self.FIRST_SITE)
        self.assertEqual(self.listed(self.other), self.OTHER_SITE)
        self.assertEqual(self.shared, self.SHARED)
        self.assertEqual(self.beside, [os.path.basename(self.made.report), "site-notes/示範站.md"])
        run_id = load(self.made.first, "session.json")["run"]["id"]
        self.assertEqual(os.path.basename(self.made.report), f"checklist-{run_id}-全部站點.md")

    def test_every_written_field_is_in_the_document(self):
        known = set(self.FIELD.findall("\n".join(code_in(self.document))))
        for folder, names in ((self.made.first, self.first), (self.made.other, self.other), (self.made.home, self.shared)):
            for name in names:
                with self.subTest(name):
                    self.assertEqual(sorted(self.fields(self.content(folder, name)) - known), [])

    def test_the_tables_list_the_files_that_exist_and_no_others(self):
        """第 1 節的三張表：寫出來的每一個檔案表裡都有；表裡的每一種，樣本也真的寫得出來。"""
        in_folders, shared, outside = file_tables(self.document)
        self.assertEqual(not_matched(in_folders, [*self.first, *self.other]), ([], []))
        self.assertEqual(not_matched(shared, [name for name in self.shared if name != ".lock"]), ([], []))  # .lock 寫在第一張表
        self.assertEqual(not_matched(outside, ["reports/" + name for name in self.beside]), ([], []))

    def test_every_code_in_the_document_is_one_the_programs_use(self):
        """文件裡單獨寫的代碼與欄位名稱，程式都還在用；改名或拿掉以後，文件留著舊的會被指出來。"""
        self.assertEqual(unknown_words(self.document, words_the_programs_use()), [])

    def test_what_was_removed_would_be_found(self):
        """上面兩個檢查看得到已經拿掉的東西：每一個放回文件裡都會被指出來；文件現在一個都沒有。"""
        known = words_the_programs_use()
        for word in REMOVED_WORDS:
            with self.subTest(word):
                self.assertEqual(unknown_words(f"| `{word}` | 舊的欄位 |", known), [word])
                self.assertIsNone(re.search(rf"(?<![a-z_]){word}(?![a-z_])", self.document))
        for name in REMOVED_FILES:
            with self.subTest(name):
                stale = self.document.replace("| `session.json` |", f"| `{name}` | 舊的檔案 |\n| `session.json` |", 1)
                self.assertEqual(not_matched(file_tables(stale)[0], [*self.first, *self.other]), ([], [name]))
                self.assertNotIn(name, self.document)

    def test_examples_in_the_document_are_what_the_programs_wrote(self):
        """文件的每一個範例都照抄去寫過（WholeSession），而且寫進紀錄的就是範例的內容。"""
        examples, first = self.made.examples, self.made.first
        row = next(record for record in self.content(first, "checks.jsonl") if record["type"] == "row" and record["observed"] == examples["row.json"]["observed"])
        self.assertEqual(([file["path"] for file in row["evidence"]], row["verdict"], row["corrects"]), (examples["row.json"]["evidence"], "pass", []))
        opened = self.content(first, "settings-journal.jsonl")[0]
        self.assertEqual({key: opened[key] for key in ("setting", "page", "target", "cells", "note", "restore")},
                         {key: examples["setting.json"][key] for key in ("setting", "page", "target", "cells", "note", "restore")})
        finding, = self.content(first, "findings.jsonl")
        self.assertEqual({key: finding[key] for key in examples["finding.json"]}, examples["finding.json"])
        written = next(record for record in self.content(first, "bugs.jsonl") if record["type"] == "written")
        self.assertEqual((written["key"], written["text"], written["bug_type"]), tuple(examples["bug.json"][key] for key in ("key", "text", "type")))
        self.assertEqual(len(written["lines"]), 3)  # 注單號、局號、帳號與日期各一行
        record, = examples["records.json"]["rows"]
        cells = load(first, "fill", f"batch-{self.made.records_batch}.json")["cells"]
        self.assertEqual([cell["value"] for cell in cells], [value for key, value in record.items() if key != "key"])

    def test_the_sample_went_through_every_kind_of_record(self):
        """樣本真的走到每一種紀錄：少了一種，那一種的欄位就沒有被檢查到。"""
        first = self.made.first
        types = lambda name: sorted({record["type"] for record in self.content(first, name)})
        self.assertEqual(types("checks.jsonl"), ["row", "ruling", "void_line"])
        self.assertEqual(types("plan-changes.jsonl"), ["skip", "substitute", "unskip"])
        self.assertEqual(types("settings-journal.jsonl"), ["close", "open"])
        self.assertEqual(types("bugs.jsonl"), ["batch", "decided", "on_sheet", "written"])
        checked = load(first, "checks-validated.json")
        self.assertEqual((len(checked["bad_lines"]), len(checked["voided_lines"]), len(checked["rulings"])), (1, 1, 1))
        self.assertEqual(sorted({problem for row in checked["rows"] for problem in row["problems"]}), ["corrected"])
        batches = [load(first, "fill", name) for name in os.listdir(os.path.join(first, "fill")) if name.startswith("batch-")]
        formulas = [cell for batch in batches for cell in batch["recomputed"]]
        self.assertEqual({(cell["value"] is None, cell.get("remind", False)) for cell in formulas}, {(True, False), (False, True), (False, False)})  # 公式、只提醒、要顯示的內容
        self.assertEqual(len(self.content(first, "fill/log.jsonl")), len(batches))
        added = load(first, "fill", f"batch-{self.made.supplements_batch}.json")  # 補測的項目加進 Case 分頁的那一批：乙站還沒有結果，它的格子留空
        self.assertEqual((added["purpose"], [cell["value"] for cell in added["cells"]]), ("甲 的補測項目", ["4", "遊戲動畫", "看畫面", "正常顯示", "PASS", "全檢表補測"]))
        self.assertEqual(sorted(os.listdir(os.path.join(first, "bug-images"))), ["甲_02.jpg"])
        self.assertIn("same_as", load(self.made.other, "plan-screen.json"))
        self.assertEqual(len(load(first, "session.json")["run"]["sessions"]), 2)

    def codes_listed(self, before):
        """文件裡 before 這段文字後面第一張表，第一欄列的代碼，照順序。"""
        table = next(block for block in map(str.strip, self.document.split(before)[1].split("\n\n")) if block.startswith("|"))
        return [code for line in table.splitlines()[2:] for code in re.findall(r"`([a-z_]+)`", line.split("|")[1])]

    def test_tables_of_codes_list_what_the_programs_have(self):
        """狀態、原因、確認紀錄不符的代碼、Bug 的狀態：文件的表剛好是程式裡的這些。種類與結果列的代碼在 test_checklist_kinds 核對。"""
        import bug_records, plan_approve, states

        self.assertEqual(self.codes_listed("\n## 11. 狀態\n"), list(states.STATES))
        self.assertEqual(self.codes_listed("\n### 原因\n"), list(states.REASON_LABELS))
        self.assertEqual(sorted(self.codes_listed("說出代碼：")), sorted(plan_approve.LABELS))
        self.assertEqual(self.codes_listed("每一個問題現在的 `state`："), list(bug_records.STATES))
        not_a_bug = next(line for line in self.document.splitlines() if line.startswith("| `not_a_bug` | 不算 Bug："))
        self.assertEqual(re.findall(r"`([a-z_]+)`", not_a_bug.split("|")[2]), list(bug_records.NOT_A_BUG))
        self.assertEqual(self.codes_listed("\n## 12. 完成度（status.json）\n"), ["complete", "complete_with_exclusions", "incomplete"])

    def test_an_unknown_field_is_found_at_any_depth(self):
        self.assertEqual(self.fields({"items": [{"a1": {"遊戲商": {"deep": 1}}}], "f" * 64: {"inner": None}}), {"items", "a1", "deep", "inner"})

    def test_how_the_file_tables_are_read(self):
        """上面幾個檢查靠這幾個函式：先確定讀得對，而且不對的真的看得出來。"""
        tables = file_tables("# 標題\n\n## 1. 資料夾\n\n說明\n\n| 檔案 | 內容 |\n|---|---|\n| `a.json` | 甲。由 AI 寫 |\n| `b/<編號>/` | 乙 |\n\n| 檔案 | 內容 |\n|---|---|\n| `c.md` | 丙 |\n\n## 2. 欄位\n\n| `d` | 丁 |\n")
        self.assertEqual(tables, [[("a.json", "| `a.json` | 甲。由 AI 寫 |"), ("b/<編號>/", "| `b/<編號>/` | 乙 |")], [("c.md", "| `c.md` | 丙 |")]])
        for pattern, path, same in (("a.json", "a.json", True), ("a.json", "x/a.json", False), ("a.json", "a.jsonl", False), ("summary-<遊戲商>.md", "summary-甲.md", True),
                                    ("summary-<遊戲商>.md", "summary-甲/乙.md", False), ("b/<編號>/", "b/1/x.png", True), ("b/<編號>/", "b/1", False), ("evidence/", "evidence/a/b.png", True)):
            with self.subTest(pattern=pattern, path=path):
                self.assertIs(is_file(pattern, path), same)
        self.assertEqual(not_matched(tables[0], ["a.json", "z.json"]), (["z.json"], ["b/<編號>/"]))
        self.assertEqual(unknown_words("`seq` 與 `no_such_field`，`plan.json` 與 `--file` 不算", {"seq"}), ["no_such_field"])
        self.assertEqual(code_in("甲 `a_b` 乙\n```json\n{\"c_d\": 1}\n```\n丙 e_f"), ["```json\n{\"c_d\": 1}\n```", "a_b"])


def repository_bash():
    """能執行 repo 裡 .sh 的 bash；Windows 用 Git 附的那一個（PATH 上的可能是 WSL 的）。沒有就是 None。"""
    if os.name != "nt":
        return shutil.which("bash")
    programs = subprocess.run(["git", "--exec-path"], capture_output=True, text=True).stdout.strip()  # …/mingw64/libexec/git-core
    path = os.path.normpath(os.path.join(programs, "..", "..", "..", "bin", "bash.exe"))
    return path if os.path.isfile(path) else None


@unittest.skipUnless(repository_bash(), "這台電腦沒有 bash")
class SecretScanWordList(unittest.TestCase):
    """scripts/secret-scan.local-patterns 用記事本存檔時（BOM、CRLF、最後一行沒有換行），每一個詞一樣擋得下來。"""

    LISTS = {
        "notepad": "\ufeffQX\r\n# 說明\r\n\r\nZed9".encode("utf-8"),
        "plain": b"QX\n# note\n\nZed9\n",
        "blanks_around_the_words": b"  QX \r\n\t \n\tZed9\t\r\n",
    }

    @staticmethod
    def git(repo, *args):
        subprocess.run(["git", "-c", "user.name=t", "-c", "user.email=t@example.com", *args], cwd=repo, check=True, capture_output=True)

    @staticmethod
    def run_scan(repo):
        """（退出碼, 這一次有沒有掃全部追蹤的檔案）"""
        r = subprocess.run([repository_bash(), "scripts/secret-scan.sh"], cwd=repo, capture_output=True)
        return r.returncode, "全庫體檢" in r.stdout.decode("utf-8")

    def repo(self, words, text):
        """一個新的 repo，暫存了一個檔案。"""
        repo = temp_dir(self)
        os.makedirs(os.path.join(repo, "scripts"))
        shutil.copy(os.path.join(ROOT, "scripts", "secret-scan.sh"), os.path.join(repo, "scripts"))
        write_bytes(os.path.join(repo, "scripts", "secret-scan.local-patterns"), words)
        write_text(os.path.join(repo, "note.md"), text)
        self.git(repo, "init", "-q")
        self.git(repo, "add", "note.md")
        return repo

    def scan(self, words, text):
        return self.run_scan(self.repo(words, text))[0]

    def output(self, repo, *args, folder="", script="scripts/secret-scan.sh", language=None):
        """（退出碼, 印出的內容）；folder 是在哪個資料夾執行，language 是電腦的語系，空白是沒有設定。"""
        env = {key: value for key, value in os.environ.items() if key not in ("LANG", "LC_ALL", "LC_CTYPE")} if language is not None else dict(os.environ)
        r = subprocess.run([repository_bash(), script, *args], cwd=os.path.join(repo, folder), capture_output=True, env={**env, **({"LC_ALL": language} if language else {})})
        return r.returncode, r.stdout.decode("utf-8")

    def test_a_dot_in_a_word_stands_for_one_chinese_character(self):
        """電腦的語系不是 UTF-8 時，一個中文字是三個位元組，詞表裡的 . 會對不到。"""
        for language in ("", "C", "C.UTF-8"):
            for text, code in (("去 甲乙站 測\n", 1), ("去 甲乙丙站 測\n", 0)):
                with self.subTest(language=language, text=text):
                    self.assertEqual(self.output(self.repo("甲.站\n".encode("utf-8"), text), language=language)[0], code)

    def test_a_word_with_borders_is_found_beside_chinese_text(self):
        """grep 的 \\b 把中文字也當成字母。名稱緊貼中文字時要找得到；是別的英文字的一部分時不算。"""
        for text, code in (("前台QX站\n", 1), ("QX\n", 1), ("看 qx。\n", 1), ("aqxb、QX9 與 9QX\n", 0)):
            with self.subTest(text):
                self.assertEqual(self.scan(rb"\bQX\b", text), code)
        for words, text in ((rb"\bQX", "前台QX9\n"), (rb"QX\b", "9QX站\n"), (rb"\bZed\b|\bQX\b", "看 QX站\n")):
            with self.subTest(words):
                self.assertEqual(self.scan(words, text), 1)

    def test_a_list_of_files_that_git_cannot_give_is_refused(self):
        """git 出錯時沒有檔案可掃，不能說通過。"""
        repo = self.repo(self.LISTS["plain"], "沒有名稱\n")
        write_bytes(os.path.join(repo, ".git", "index"), b"broken")
        for args in ((), ("--all",)):
            with self.subTest(args):
                code, text = self.output(repo, *args)
                self.assertEqual((code, "git 列不出要掃的檔案" in text), (1, True), text)

    def test_a_word_in_a_file_name_is_refused(self):
        repo = self.repo(self.LISTS["plain"], "沒有名稱\n")
        write_text(os.path.join(repo, "summary-電子 qx.md"), "ok\n")
        self.git(repo, "add", "summary-電子 qx.md")
        code, text = self.output(repo)
        self.assertEqual((code, [line.split("] ")[1] for line in text.splitlines() if "✗" in line]), (1, ["summary-電子 qx.md（檔名）"]))

    def test_the_list_of_the_main_folder_is_used_in_a_worktree(self):
        repo = self.repo(self.LISTS["plain"], "沒有名稱\n")
        self.git(repo, "add", "scripts/secret-scan.sh")
        self.git(repo, "commit", "-q", "--no-verify", "-m", "a")
        other = os.path.join(temp_dir(self), "w")
        self.git(repo, "worktree", "add", "-q", other)
        write_text(os.path.join(other, "leak.md"), "前台 QX 的入口\n")
        self.git(other, "add", "leak.md")
        self.assertEqual(self.run_scan(other)[0], 1)

    def test_a_missing_list_is_said(self):
        repo, says = self.repo(self.LISTS["plain"], "前台 QX 的入口\n"), "沒有本機詞表"
        self.assertNotIn(says, self.output(repo)[1])
        os.remove(os.path.join(repo, "scripts", "secret-scan.local-patterns"))
        code, text = self.output(repo)
        self.assertEqual((code, says in text), (0, True))

    def test_the_scan_can_be_started_in_any_folder(self):
        repo = self.repo(self.LISTS["plain"], "前台 QX 的入口\n")
        for args in ((), ("--all",)):
            with self.subTest(args):
                self.assertEqual(self.output(repo, *args, folder="scripts", script="secret-scan.sh")[0], 1)
        outside = temp_dir(self)
        shutil.copy(os.path.join(ROOT, "scripts", "secret-scan.sh"), outside)
        code, text = self.output(outside, script="secret-scan.sh")
        self.assertEqual((code, "找不到 git 的資料夾" in text), (1, True))

    def test_a_scan_started_by_hand_does_not_replace_the_automatic_one(self):
        """--all 讀的是工作目錄。那裡改乾淨了，要提交的內容還是舊的，所以自動的那一次照樣要做。"""
        repo = self.repo(self.LISTS["plain"], "前台 QX 的入口\n")
        write_text(os.path.join(repo, "note.md"), "沒有名稱\n")
        self.assertEqual(self.output(repo, "--all")[0], 0)
        self.assertEqual(self.run_scan(repo), (1, True))

    def test_a_changed_rule_checks_every_tracked_file_again(self):
        """掃描的寫法改過，以前掃過的檔案要用新的寫法再掃一次；沒改就只掃這次要提交的。"""
        repo = self.repo(self.LISTS["plain"], "沒有名稱\n")
        self.assertEqual(self.run_scan(repo), (0, True))
        self.assertEqual(self.run_scan(repo), (0, False))
        write_text(os.path.join(repo, "old.md"), "前台 QX 的入口\n")
        self.git(repo, "add", "old.md")
        self.git(repo, "commit", "-q", "--no-verify", "-m", "舊的寫法沒有掃到")
        write_text(os.path.join(repo, "note.md"), "還是沒有名稱\n")
        self.git(repo, "add", "note.md")
        self.assertEqual(self.run_scan(repo), (0, False))
        append_text(os.path.join(repo, "scripts", "secret-scan.sh"), "\n# 寫法改過\n")
        self.assertEqual(self.run_scan(repo), (1, True))

    def test_the_automatic_check_reads_what_will_be_committed(self):
        """自動掃全部檔案的那一次也讀暫存的內容：工作目錄裡改乾淨了、沒有重新暫存，提交出去的還是舊的。"""
        repo = self.repo(self.LISTS["plain"], "前台 QX 的入口\n")
        write_text(os.path.join(repo, "note.md"), "沒有名稱\n")
        self.assertEqual(self.run_scan(repo), (1, True))

    def test_a_list_that_finds_nothing_is_refused(self):
        """寫錯的詞、存成別的編碼的詞表什麼都找不到：要說出來，不能通過。印出第幾行，不印那個詞。"""
        for name, words, needle in (("bracket", "# 說明\nZed9\nQX(\n".encode("utf-8"), "第 3 行"), ("utf16", "QX\r\n".encode("utf-16"), "UTF-8")):
            with self.subTest(name):
                r = subprocess.run([repository_bash(), "scripts/secret-scan.sh"], cwd=self.repo(words, "沒有名稱\n"), capture_output=True)
                text = r.stdout.decode("utf-8")
                self.assertEqual(r.returncode, 1, text)
                self.assertIn(needle, text)
                self.assertNotIn("QX", text)

    def test_every_word_is_found_however_the_list_was_saved(self):
        for name, words in self.LISTS.items():
            for text, code in (("前台 QX 的入口\n", 1), ("Zed9 的遊戲\n", 1), ("沒有名稱\n", 0)):
                with self.subTest(name, text=text):
                    self.assertEqual(self.scan(words, text), code)


@unittest.skipUnless(repository_bash(), "這台電腦沒有 bash")
class SecretScanFiles(unittest.TestCase):
    """進版前的掃描：這個流程會產生的檔案，填了真的資料就擋下，不管檔名有沒有中文。樣本分段寫，這個測試檔自己才不會被擋。"""

    LINK = "https://docs.google.com/spreadsheets/" + "d/"
    REFUSED = {
        ".env.example": "SITE_LABEL=\nSITE_FRONT_HOST=front.example.com\n",
        ".env.staging": "SITE_LABEL=\n",
        ".env-staging": "SITE_LABEL=\n",
        ".envrc": "SITE_LABEL=\n",
        ".ENV": "SITE_LABEL=\n",
        "冒號/.env.example": "SITE_LABEL: QX\n",
        "空格/.env.example": "SITE_FRONT_HOST front.example.com\n",
        "註解/.env.example": "# SITE_ADMIN_HOST=admin.example.com\nSITE_LABEL=\n",
        "記事本/.env.example": "\ufeffSITE_LABEL=QX\r\n",
        "其他/.env": "SITE_LABEL=\n",
        "docs/sheet.md": LINK + "A" * 44 + "/edit\n",
        "docs/folder.md": "https://drive.google.com/drive/" + "folders/" + "B" * 33 + "\n",
        "docs/encoded.md": "https://example.com/open?u=https%3A%2F%2Fdocs.google" + ".com%2Fspreadsheets%2Fd%2F" + "A" * 44 + "\n",
        "docs/encoded-id.md": "d%2F" + "1" + "Ab-_" * 10 + "Abc" + "%2Fedit\n",
        "docs/id.md": "表單 " + "1" + "Ab-_" * 10 + "Abc" + " 的分頁\n",
        "docs/summary-甲.md": "pass" + "word: hunter2\n",
        "docs/大寫的密碼.md": "ADMIN_PASS" + "WORD=hunter2\n",
        "docs/JSON 的密碼.md": '{"pass' + 'word": "hunter2"}\n',
        "docs/單引號的密碼.md": "{'pass" + "word': 'hunter2'}\n",
        "docs/全形冒號的密碼.md": "pass" + "word：hunter2\n",
        "docs/全形等號的密碼.md": "pass" + "wd＝hunter2\n",
        "docs/中文的密碼.md": "後台密" + "碼：hunter2\n",
        "docs/中文的帳密.md": "帳" + "密: bob/hunter2\n",
        "docs/中文的口令.md": "口" + "令=\"hunter2\"\n",
        "docs/中文的金鑰.md": "**金" + "鑰**： `abcdef123456`\n",
        "docs/中文的權杖.md": "權" + "杖＝abcdef123456\n",
        "docs/Markdown 的密碼.md": "`pass" + "word`: hunter2\n",
        "docs/Markdown 的密鑰.md": "**sec" + "ret**: abc\n",
        "docs/存取金鑰.md": "ACCESS_" + "KEY=abc\n",
        "docs/網址裡的帳密.md": "https:" + "//bob:" + "hunter2@example.com\n",
        "docs/私鑰.md": "-----BEGIN RSA PRIV" + "ATE KEY-----\n",
        "docs/雲端金鑰.md": "AK" + "IA" + "AB12" * 4 + "\n",
        "docs/JWT.md": "ey" + "J" + "Ab1_" * 5 + "." + "Ab1_" * 4 + "\n",
        "docs/Linux 的路徑.md": "/home" + "/bob/chrome\n",
        "docs/Mac 的路徑.md": "/Users" + "/bob/chrome\n",
        "docs/WSL 的路徑.md": "/mnt/c/Users" + "/李四\n",
        "docs/憑證.pem": "x\n",
        "docs/__pycache__/x.md": "x\n",
        "reports/x.md": "x\n",
        ".mcp.json": "{}\n",
        ".claude/settings.local.json": "{}\n",
        "docs/程式裡的密碼.md": 'os.environ["ADMIN_PASS' + 'WORD"] = "hunter2"\n',
        "docs/字串裡的 JSON.md": '"{\\"tok' + 'en\\":\\"abcdef123456\\"}"\n',
        "docs/有空格的金鑰.md": "API " + "key: abcdef123456\n",
        "docs/token.md": "Tok" + "en: abcdef\n",
        "docs/金鑰.md": '{"api_' + 'key" : "abcdef123456"}\n',
        "docs/路徑.md": "C:" + "\\Users\\bob\\chrome.exe\n",
        "docs/JSON 的路徑.md": '{"p": "C:' + '\\\\Users\\\\bob\\\\chrome.exe"}\n',
        "docs/小寫的路徑.md": "c:" + "\\users\\bob\\x\n",
        "docs/中文的路徑.md": "D:" + "/Users/小明\n",
        "docs/金鑰1.md": "key sk" + "-ant-api03-" + "Ab1_" * 6 + "\n",
        "docs/金鑰2.md": "sk" + "-" + "Ab1" * 8 + "\n",
        "docs/金鑰3.md": "github" + "_pat_" + "Ab1_" * 6 + "\n",
        "docs/金鑰4.md": "gho" + "_" + "Ab1" * 8 + "\n",
        "docs/金鑰5.md": "AI" + "za" + "Ab1_-" * 7 + "\n",
        "docs/截圖.png": "x\n",
        "docs/大寫.PNG": "x\n",
        "docs/utf16.md": ("pass" + "word: hunter2 前台\n").encode("utf-16"),
        "docs/utf16-沒有BOM.md": ("pass" + "word: hunter2 前台\n").encode("utf-16-le"),
        "docs/big5.csv": "前台,後台\r\n".encode("big5"),
        "docs/名稱 有空格.md": "pass" + "word: hunter2\n",
        "brands/甲.yaml": "x: 1\n",
    }
    ALLOWED = {
        "範本/.env.example": "# 說明，例如 電子=1\nSITE_LABEL=\nSITE_FRONT_HOST=  \r\n",
        "BOM/.env.example": "\ufeff# 說明\r\n\r\nSITE_LABEL=\r\n",
        "docs/空的.md": "",
        "docs/BOM.md": "\ufeff前台 😀\n",
        "docs/說明.md": LINK + "BOOKTMPL0001/edit\n" + "sha256 " + "1a" * 32 + "\n",
        "docs/看起來像的.md": "tokens: 1200\nsecret-scan: 通過\nC:\\Program Files\\Git\\bin\ntask" + "-reviewer-prompt-for-every-task.md\nAPI users: 甲\n",
        "brands/_schema.yaml": "x: 1\n",
        "docs/說到密碼.md": "密碼：由測試人員輸入\n金鑰： **不**進版\n密碼：____\n密碼：<密碼>\n密碼：(人工輸入)\n帳號與密碼 bob 自己保管\n",
    }
    # 公版的預設檔：唯一可以放試算表連結的檔案。連結的編號跟真的一樣長，放在別的檔案會被擋下
    DEFAULTS = "scripts/checklist/default-templates.env"
    LINKS = [LINK + "1" + "Ab-_" * 10 + "Abc" + "/edit?gid=1#gid=1", LINK + "A" * 44 + "/edit#gid=42", LINK + "B" * 44 + "/edit?gid=7"]
    TEMPLATES = f"# 公版的預設值\nTEMPLATE_BOOK={LINKS[0]}\nTEMPLATE_CASES={LINKS[1]}\nTEMPLATE_CASES_TYPES=電子,小遊戲\nTEMPLATE_CASES_NAME=樣板商\nTEMPLATE_BUGLIST={LINKS[2]}\n"

    def repo(self, files):
        """一個新的 repo，files 都已經暫存。"""
        repo = temp_dir(self)
        for path, text in {**files, "scripts/secret-scan.sh": read_text(os.path.join(ROOT, "scripts", "secret-scan.sh"))}.items():
            os.makedirs(os.path.dirname(os.path.join(repo, path)), exist_ok=True)
            write_bytes(os.path.join(repo, path), text if isinstance(text, bytes) else text.encode("utf-8"))
        SecretScanWordList.git(repo, "init", "-q")
        SecretScanWordList.git(repo, "add", "-f", "--", *files)
        return repo

    def refused(self, repo, files, *args, language=None):
        """（退出碼, files 裡被指出來的）。language 是電腦的語系。"""
        env = {**os.environ, "LC_ALL": language} if language else None
        r = subprocess.run([repository_bash(), "scripts/secret-scan.sh", *args], cwd=repo, capture_output=True, env=env)
        lines = [line for line in r.stdout.decode("utf-8").splitlines() if "✗" in line]
        return r.returncode, {path for path in files if any(f"] {path}" in line for line in lines)}

    def test_files_with_real_data_are_refused_and_named(self):
        files = {**self.REFUSED, **self.ALLOWED}
        repo = self.repo(files)
        for language in ("C", "C.UTF-8"):
            with self.subTest(language):
                self.assertEqual(self.refused(repo, files, language=language), (1, set(self.REFUSED)))
        self.assertEqual(self.refused(repo, files, "--all"), (1, set(self.REFUSED)))

    def test_files_without_real_data_pass(self):
        own = {path: read_text(os.path.join(ROOT, path)) for path in (".env.example", "scripts/secret-scan.sh", "hooks/pre-commit")}  # 掃描自己寫著要找的樣子，不會擋下自己
        if os.path.exists(os.path.join(ROOT, self.DEFAULTS)):  # repo 裡真的公版預設檔：要過得了掃描，才進得了版
            own[self.DEFAULTS] = read_text(os.path.join(ROOT, self.DEFAULTS))
        files = {**self.ALLOWED, **own}
        self.assertEqual(self.refused(self.repo(files), files), (0, set()))

    def test_the_defaults_file_is_the_one_the_programs_read(self):
        """掃描放行的路徑與鍵，就是 config.py 讀的預設檔與裡面填試算表連結的鍵；兩邊各寫一次，改了一邊這裡會變紅。"""
        import config

        script = read_text(os.path.join(ROOT, "scripts", "secret-scan.sh"))
        self.assertEqual(self.DEFAULTS, config.DEFAULTS)
        self.assertIn(f'\ndefaults="{config.DEFAULTS}"', script)
        self.assertEqual(re.search(r"\((TEMPLATE_[A-Z_|]+)\)=https", script)[1].split("|"),
                         [key for key in config.TEMPLATE_KEYS if config.PARSERS[key] in (config.parse_book, config.parse_tab)])

    def test_template_links_pass_only_in_the_defaults_file(self):
        """公版的預設檔可以進版，三個公版的鍵那幾行的試算表連結不擋。同樣的內容放在別的檔案照樣擋；

        別的資料夾裡同名的、只差大小寫的，就算沒有連結，也跟其他 .env 檔一樣不能進版。
        """
        allowed = self.repo({self.DEFAULTS: self.TEMPLATES})
        no_links = "TEMPLATE_CASES_TYPES=電子,小遊戲\nTEMPLATE_CASES_NAME=樣板商\n"
        elsewhere = {"docs/公版.md": self.TEMPLATES, self.DEFAULTS + ".bak": self.TEMPLATES, "docs/default-templates.env": self.TEMPLATES,
                     "docs/" + self.DEFAULTS: no_links, "scripts/checklist/Default-Templates.env": no_links}
        refused = self.repo(elsewhere)
        for args in ((), ("--all",)):
            with self.subTest(args):
                self.assertEqual(self.refused(allowed, [self.DEFAULTS], *args), (0, set()))
                self.assertEqual(self.refused(refused, elsewhere, *args), (1, set(elsewhere)))

    def test_the_rest_of_the_defaults_file_is_still_scanned(self):
        """預設檔裡只放行那三個鍵的試算表連結：別的鍵或註解裡的連結、同一行多出來的字、像密碼或本機路徑的字，照樣擋，行號也對。"""
        book = "TEMPLATE_BOOK=" + self.LINKS[0]
        changed = {
            "a_login_word": (self.TEMPLATES + "ADMIN_PASS" + "WORD=hunter2\n", 7),
            "a_path_of_this_computer": (self.TEMPLATES + "# 檔案在 C:" + "\\Users\\bob\\x\n", 7),
            "a_link_in_another_key": (self.TEMPLATES.replace("TEMPLATE_CASES_NAME=樣板商", "TEMPLATE_CASES_NAME=" + self.LINKS[1]), 5),
            "a_link_in_a_key_that_is_not_a_template": (self.TEMPLATES + "OTHER_BOOK=" + self.LINKS[1] + "\n", 7),
            "a_link_in_a_comment": (self.TEMPLATES.replace("# 公版的預設值", "# 舊的 " + self.LINKS[0]), 1),
            "a_commented_key": (self.TEMPLATES.replace(book, "# " + book), 2),
            "a_second_link_in_the_line": (self.TEMPLATES.replace(book, book + " " + self.LINKS[1]), 2),
            "a_token_after_the_link": (self.TEMPLATES.replace(book, book + "&tok" + "en=abcdef"), 2),
            "a_key_not_at_the_start_of_the_line": (self.TEMPLATES.replace(book, " " + book), 2),
            "a_published_link": (self.TEMPLATES.replace(self.LINKS[2], self.LINK + "e/2PACX-" + "B" * 44 + "/pubhtml?gid=7"), 6),
            "a_bare_id": (self.TEMPLATES.replace("樣板商", "1" + "Ab-_" * 10 + "Abc"), 5),
        }
        repo = self.repo({self.DEFAULTS: self.TEMPLATES})
        for name, (text, line) in changed.items():
            with self.subTest(name):
                write_bytes(os.path.join(repo, *self.DEFAULTS.split("/")), text.encode("utf-8"))
                SecretScanWordList.git(repo, "add", "-f", "--", self.DEFAULTS)
                r = subprocess.run([repository_bash(), "scripts/secret-scan.sh"], cwd=repo, capture_output=True)
                found = [said.split("] ")[1] for said in r.stdout.decode("utf-8").splitlines() if "✗" in said]
                self.assertEqual((r.returncode, [said.split(":")[:2] for said in found]), (1, [[self.DEFAULTS, str(line)]]), found)
        notepad = "\ufeff" + self.TEMPLATES.split("\n", 1)[1].replace("\n", "\r\n")  # 記事本存的（BOM 緊接第一個鍵、CRLF）也可以
        write_bytes(os.path.join(repo, *self.DEFAULTS.split("/")), notepad.encode("utf-8"))
        SecretScanWordList.git(repo, "add", "-f", "--", self.DEFAULTS)
        self.assertEqual((notepad.startswith("\ufeffTEMPLATE_BOOK="), self.refused(repo, [self.DEFAULTS])), (True, (0, set())))

    def test_value_in_the_example_file_is_not_printed(self):
        example = "SITE_LABEL=QX站\n# SITE_ADMIN_HOST: QX.example.com\nSITE_FRONT_HOST QX.example.com\nQX\n"
        r = subprocess.run([repository_bash(), "scripts/secret-scan.sh"], cwd=self.repo({".env.example": example}), capture_output=True)
        text = r.stdout.decode("utf-8")
        for line in (":1 SITE_LABEL", ":2 SITE_ADMIN_HOST", ":3 ", ":4 "):
            self.assertIn(".env.example" + line, text)
        self.assertNotIn("QX", text)

    def test_renamed_file_is_read_again(self):
        repo = self.repo({"docs/a.md": "沒有名稱\n" * 40})
        SecretScanWordList.git(repo, "commit", "-q", "--no-verify", "-m", "a")
        SecretScanWordList.git(repo, "mv", "docs/a.md", "docs/乙.md")
        append_text(os.path.join(repo, "docs", "乙.md"), "pass" + "word: hunter2\n")
        SecretScanWordList.git(repo, "add", "docs")
        self.assertEqual(self.refused(repo, ["docs/乙.md"]), (1, {"docs/乙.md"}))

    def test_deleted_file_is_not_scanned(self):
        repo = self.repo({"docs/a.md": "pass" + "word: hunter2\n", "docs/b.md": "x\n"})
        SecretScanWordList.git(repo, "commit", "-q", "--no-verify", "-m", "a")
        SecretScanWordList.git(repo, "rm", "-q", "docs/a.md")
        append_text(os.path.join(repo, "docs", "b.md"), "y\n")
        SecretScanWordList.git(repo, "add", "docs/b.md")
        self.assertEqual(self.refused(repo, ["docs/a.md", "docs/b.md"]), (0, set()))

    def test_file_that_cannot_be_read_is_refused(self):
        repo = self.repo({"docs/a.md": "沒有名稱\n"})
        blob = subprocess.run(["git", "rev-parse", ":docs/a.md"], cwd=repo, capture_output=True, text=True).stdout.strip()
        stored = os.path.join(repo, ".git", "objects", blob[:2], blob[2:])
        os.chmod(stored, 0o600)
        os.remove(stored)
        self.assertEqual(self.refused(repo, ["docs/a.md"]), (1, {"docs/a.md"}))

    def test_all_reads_the_stored_copy_of_a_file_missing_from_the_folder(self):
        for text, code in (("pass" + "word: hunter2\n", 1), ("沒有名稱\n", 0)):
            with self.subTest(code):
                repo = self.repo({"docs/a.md": text, "docs/b.md": "x\n"})
                os.remove(os.path.join(repo, "docs", "a.md"))
                self.assertEqual(self.refused(repo, ["docs/a.md"], "--all"), (code, {"docs/a.md"} if code else set()))
        repo = self.repo({"docs/a.md": "沒有名稱\n"})
        append_text(os.path.join(repo, "docs", "a.md"), "pass" + "word: hunter2\n")
        self.assertEqual(self.refused(repo, ["docs/a.md"], "--all"), (1, {"docs/a.md"}))  # 還沒 add 的改動也掃得到
        self.assertEqual(self.refused(repo, ["docs/a.md"]), (0, set()))

    def test_a_search_that_breaks_down_is_refused(self):
        """grep 自己當掉不等於沒有找到：Git 附的舊版用 -i 找好幾個詞時真的會當掉。"""
        broken = os.path.join(temp_dir(self), "broken.sh")
        write_text(broken, 'grep() { if [ "$1" = -an ]; then return 134; fi; command grep "$@"; }\n')
        for path in ("docs/a.md", ".env.example"):
            with self.subTest(path):
                r = subprocess.run([repository_bash(), "scripts/secret-scan.sh"], cwd=self.repo({path: "# x\n"}), capture_output=True,
                                   env={**os.environ, "BASH_ENV": broken.replace("\\", "/")})
                self.assertEqual(r.returncode, 1)
                self.assertIn(f"{path}（grep 出錯，沒有檢查完）", r.stdout.decode("utf-8"))

    def test_an_option_that_is_not_known_is_refused(self):
        self.assertEqual(self.refused(self.repo({"docs/a.md": "x\n"}), [], "--al")[0], 1)


class PythonVersion(unittest.TestCase):
    """Python 太舊時一開始就說清楚，不是做到一半才停。"""

    PROGRAM = (
        "import os, runpy, sys; sys.version_info = eval(sys.argv[1]); sys.argv = sys.argv[2:]; "
        "sys.path.insert(0, os.path.dirname(sys.argv[0])); runpy.run_path(sys.argv[0], run_name='__main__')"
    )

    def test_old_python_is_refused_at_once(self):
        for version, says in (((3, 11, 9), "3.12"), ((3, 12, 0), "找不到設定檔")):
            with self.subTest(version):
                r = subprocess.run(
                    [sys.executable, "-c", self.PROGRAM, repr(version), os.path.join(CK, "config.py"), "--env", os.path.join(temp_dir(self), ".env.none")],
                    capture_output=True, text=True, encoding="utf-8")
                self.assertEqual(r.returncode, 2, r.stderr)
                self.assertIn(says, " ".join(last_json(r)["problems"]))


class NothingRealInTheRepository(unittest.TestCase):
    """Every file this feature adds: no spreadsheet or folder id, no real test host, none of the local forbidden words."""

    @staticmethod
    def files():
        """這條流程的每一個檔案：程式、測試、給 AI 的規範（SKILL 與它的說明、代理檔）、開始對話時的提醒、欄位與設計文件、設定檔範本。"""

        def listed(*folder, start="", has="", ends):
            where = os.path.join(ROOT, *folder)
            return [os.path.join(where, name) for name in sorted(os.listdir(where)) if name.startswith(start) and has in name and name.endswith(ends)]

        return [
            *listed("scripts", "checklist", ends=(".py", ".js")),
            *listed("tests", has="checklist", ends=".py"),
            *listed(".claude", "skills", "test-checklist", ends=".md"),
            *listed(".claude", "agents", start="checklist-", ends=".md"),
            *listed("scripts", "claude-hooks", start="checklist-", ends=(".py", ".sh")),
            *(os.path.join(ROOT, *p) for p in ((".env.example",), ("docs", "checklist-run.md"), ("docs", "checklist-run-design.md"))),
        ]

    @staticmethod
    def problems(text):
        text = text.replace("\\.", ".")  # a pattern such as docs\.google\.com names the same host
        out = re.findall(r"spreadsheets/d/[A-Za-z0-9_-]{20,}", text) + re.findall(r"folders/[A-Za-z0-9_-]{20,}", text)
        for host in re.findall(r"https?://([A-Za-z0-9.-]+)", text) + re.findall(
            r"\b((?:[a-z0-9]+-)*(?:dev|stage|stg|test|uat|qa)\d*(?:-[a-z0-9]+)*\.[a-z0-9.-]+\.[a-z]{2,})\b", text
        ):
            if host not in ("docs.google.com", "drive.google.com") and not host.endswith("example.com"):
                out.append(host)
        return out

    def test_every_pattern_can_turn_red(self):
        for bad in (
            "docs.google.com/spreadsheets/" + "d/" + "A" * 44,
            "drive.google.com/drive/" + "folders/" + "B" * 33,
            "https://" + "real-site.net/x",
            "https://" + "real-site\\.net/x",
            "stage-" + "abc.realsite.net",
            "test-" + "abc.realsite.net",
            "dev2." + "realsite.net",
        ):
            with self.subTest(bad[:20]):
                self.assertTrue(self.problems(bad))
        self.assertEqual(
            self.problems(
                "https://docs.google.com/spreadsheets/d/BOOKTMPL0001/edit dev-demo.example.com config.py SKILL.md tests.test_checklist_config "
                + r"https://docs\.google\.com/spreadsheets/d/([A-Za-z0-9_-]+)"
            ),
            [],
        )

    def test_the_files_of_this_flow_are_all_looked_at(self):
        """名單是照資料夾列出來的：資料夾搬了、檔名的寫法改了，會少看一批而沒有人知道，所以每一種各點名幾個。"""
        looked_at = {os.path.relpath(path, ROOT).replace("\\", "/") for path in self.files()}
        for path in ("scripts/checklist/settings.py", "scripts/checklist/sheet_writer.js", "tests/test_checklist_docs.py", "tests/checklist_samples.py",
                     ".claude/skills/test-checklist/SKILL.md", ".claude/skills/test-checklist/site.md", ".claude/skills/test-checklist/bet.md",
                     ".claude/skills/test-checklist/backoffice.md", ".claude/skills/test-checklist/plan.md", ".claude/skills/test-checklist/sheet.md",
                     ".claude/agents/checklist-auditor.md", ".claude/agents/checklist-site-tester.md", ".claude/agents/checklist-game-runner.md",
                     "scripts/claude-hooks/checklist-remind.py", ".env.example", "docs/checklist-run.md", "docs/checklist-run-design.md"):
            with self.subTest(path):
                self.assertIn(path, looked_at)

    def test_no_real_link_or_host(self):
        for f in self.files():
            with self.subTest(os.path.relpath(f, ROOT)):
                self.assertEqual(self.problems(read_text(f)), [])

    @staticmethod
    def words(path):
        with open(path, encoding="utf-8-sig") as f:
            return [w for w in (l.strip() for l in f) if w and not w.startswith("#")]

    @staticmethod
    def has_word(word, text):
        """\\b 只看英文字母、數字與底線：名稱緊貼中文字時也找得到，跟 secret-scan.sh 一樣。"""
        return re.search(word, text, re.I | re.A) is not None

    def test_word_list_saved_by_notepad_finds_its_words(self):
        d = tempfile.mkdtemp()
        self.addCleanup(shutil.rmtree, d, True)
        f = os.path.join(d, "words")
        write_text(f, "# 說明\r\n\\bQX\\b\r\nA\\+ \\(電子\\)", encoding="utf-8-sig")
        self.assertEqual(
            [[self.has_word(w, text) for w in self.words(f)] for text in ("前台QX站與 A+ (電子)", "沒有名稱")], [[True, True], [False, False]]
        )

    def test_no_local_forbidden_word(self):
        p = os.path.join(ROOT, "scripts", "secret-scan.local-patterns")
        if not os.path.exists(p):
            self.skipTest("scripts/secret-scan.local-patterns 不存在：這台電腦沒有本機禁用字清單")
        words = self.words(p)
        for f in self.files():
            text = read_text(f)
            with self.subTest(os.path.relpath(f, ROOT)):
                self.assertEqual([n for n, w in enumerate(words) if self.has_word(w, text)], [])


if __name__ == "__main__":
    unittest.main()
