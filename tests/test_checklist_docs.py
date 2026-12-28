# -*- coding: utf-8 -*-
"""流程文件、規則文件與公開 repo 的檢查。

資料全部是編造的；要驗證的那一次用命令列執行，準備樣本的在同一個行程裡執行，純函式直接呼叫。
"""

import os, sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from checklist_samples import *  # noqa: E402,F403


class Docs(unittest.TestCase):
    SKILL = (".claude", "skills", "test-checklist", "SKILL.md")

    def read(self, *p):
        return read_text(os.path.join(ROOT, *p))

    def test_skill_names_every_program_and_every_named_program_exists(self):
        skill = self.read(*self.SKILL)
        have = {f for f in os.listdir(CK) if f.endswith((".py", ".js"))}
        named = set(re.findall(r"scripts/checklist/([a-z_]+\.(?:py|js))", skill))
        self.assertEqual(have - named, {"common.py", "kinds.py", "sheet_parse.py", "shapes.py", "states.py", "targets.py"})  # 不是命令列程式
        self.assertEqual(named - have, set())

    def test_every_command_line_in_the_skill_is_accepted(self):
        """SKILL 裡寫的每一個指令，程式都認得它的動作與每一個參數。"""
        commands = re.findall(r"python3 scripts/checklist/(\w+\.py)((?:[^`\n<]|<[^>\n]*>)*)", self.read(*self.SKILL))
        self.assertGreater(len(commands), 20)
        for script, rest in commands:
            action = re.match(r"\s+([a-z][a-z-]*)", rest)
            help_text = run(script, *([action[1]] if action else []), "--help").stdout
            with self.subTest(script + rest):
                self.assertEqual([option for option in re.findall(r"--[a-z][a-z0-9-]*", rest) if option not in help_text], [])
                self.assertIn(f"{script} {action[1]}" if action else script, help_text)

    def test_values_and_the_testers_words_are_safe_from_the_shell(self):
        """雙引號裡的 $ 與反引號會被 shell 換掉：值都用單引號，測試人員的原話用加引號的 here-document 送。"""
        skill = self.read(*self.SKILL)
        lines = [line.strip() for line in skill.splitlines() if "python3 scripts/checklist/" in line]
        commands = [command for line in lines for command in re.findall(r"python3 scripts/checklist/[^`]*", line)]
        self.assertEqual([command for command in commands if '"' in command], [])
        bare = {value for command in commands for value in re.findall(r"<[^<>\n]+>", re.sub(r"'[^']*'", "", command))}
        self.assertEqual(bare, {"<i>", "<那一段的 sha256>", "<全部內容的 sha256>", "<readerSha256>", "<count>", "<gid>", "<結果>", "<輸出的 package>",
                                "<checks.jsonl|plan-changes.jsonl|audit.jsonl>", "<行號>"})  # 數字、雜湊、固定的字
        needs_words = re.compile(r"plan_approve\.py approve|checks_append\.py (ruling|skip|unskip|void-line)")
        found = [line for line in lines if needs_words.search(line)]
        self.assertEqual({needs_words.search(line)[0].split()[1] for line in found}, {"approve", "ruling", "skip", "unskip", "void-line"})
        self.assertEqual([line for line in found if not line.endswith("<<'QUOTE'")], [])
        self.assertEqual(len(re.findall(r"(?m)^ *QUOTE$", skill)), len(found))

    def test_examples_in_the_skill_are_accepted(self):
        import checks_append
        import plan_validate
        from shapes import has_shape

        lobby, row_example = (json.loads(block) for block in re.findall(r"```json\n(.*?)```", self.read(*self.SKILL), re.DOTALL))
        self.assertEqual((set(lobby), plan_validate.is_games(lobby["games"])), ({"provider", "games", "captured_at"}, True))
        self.assertEqual((set(row_example), has_shape(row_example, checks_append.ROW_SHAPE)), (set(checks_append.ROW_SHAPE), True))

    def test_characters_replaced_in_file_names_are_the_ones_the_programs_replace(self):
        import common

        shown = re.search(r"遊戲商名稱裡有 `([^`]+)` 時，檔名裡的那個字一律換成 `_`", self.read(*self.SKILL))[1].split(" ")
        self.assertEqual(sorted(shown), sorted(chr(code) for code in range(32, 127) if chr(code) != "_" and common.safe_name(chr(code)) == "_"))

    def test_files_the_ai_writes_are_said_in_both_documents(self):
        skill = next(line for line in self.read(*self.SKILL).splitlines() if "由 AI 寫" in line)
        table = [line for line in self.read("docs", "checklist-run.md").splitlines() if line.startswith("|") and "由 AI 寫" in line]
        names = ("plan.json", "row.json", "readings.json", "evidence/")
        self.assertEqual([name for name in names if name not in skill or not any(name in line for line in table)], [])
        self.assertEqual(len(table), len(names) + 1)  # evidence/ 有兩列：截圖、大廳遊戲清單

    def test_skill_says_what_it_does_not_do_yet(self):
        for word in ("不下注", "不改後台", "不寫入表單", "{遊戲商}", "--env", "--list"):
            self.assertIn(word, self.read(*self.SKILL))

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

    def test_claude_md_says_what_is_not_open_yet(self):
        sec = self.read("CLAUDE.md").split("## 按清單測試的額外授權")[1].split("\n## ")[0]
        for word in ("唯讀", "只讀", "host_check.py", "evidence/", "尚未開放", "/test-game-brand"):
            self.assertIn(word, sec)

    def test_env_example_has_every_key_and_no_real_value(self):
        import config

        lines = [l for l in self.read(".env.example").splitlines() if l.strip() and not l.lstrip().startswith("#")]
        self.assertEqual(sorted(l.split("=")[0] for l in lines), sorted(config.REQUIRED_KEYS))
        for l in lines:
            self.assertIn(l.split("=", 1)[1], ("", "電子,小遊戲"))


class EveryField(unittest.TestCase):
    """程式寫出的每一個檔案、每一個欄位，欄位文件裡都要有。"""

    FIELD = re.compile(r"[a-z][a-z0-9_]*")  # 遊戲商、遊戲、識別碼、清單名稱也會當鍵，不是欄位
    HASH = re.compile(r"[0-9a-f]{12}|[0-9a-f]{64}")
    LAUNCH, PRECHECK = "電子/測試內容/遊戲入口圖#1", "電子/事前確認/"

    def ok(self, *args, **kw):
        r = call(*args, **kw)
        self.assertEqual(r.returncode, 0, r.stdout + r.stderr)

    def add(self, session, *args, **over):
        self.assertEqual(add_row(self, session, *args, **over).returncode, 0)

    def whole_session(self):
        """一次測試從頭走到尾，每一種檔案、每一種紀錄都寫過。"""
        session, home = std_session(self, book=[{"name": "電子", "gid": "11"}, {"name": "Buglist", "gid": "14"}])
        mk_plan(session)
        approve(self, session, home)
        approve(self, session, home, replace=True)
        self.ok("plan_cache.py", "store", "--session", session, home=home)

        def write(action, *args, **kw):
            self.ok("checks_append.py", action, "--session", session, "--provider", "甲", *args, home=home, **kw)

        for _ in range(3):
            self.add(session, self.LAUNCH, verdict="fail")
        write("substitute", "--from", "G1", "--to", "G6")
        for action in ("skip", "unskip"):
            write(action, "--item", "電子/測試內容/遊戲動畫#1", stdin="照說的")
        fill_all(self, session, skip=("廠商名稱#1",))
        searched = {"searched": [{"place": "遊戲選單", "evidence": 0}]}
        self.add(session, "廠商名稱#1", verdict="no_feature", observed=searched)
        write("ruling", "--item", "電子/測試內容/廠商名稱#1", "--verdict", "no_feature", "--remember", stdin="沒有")
        write("skip", "--item", "電子/測試內容/遊戲動畫#1", stdin="照說的")
        checks = os.path.join(session, "checks.jsonl")
        append_text(checks, '{"type": "ro\n')  # 讀不出來的行：一行作廢，另一行留著
        last = str(len(read_text(checks).splitlines()))
        self.ok("checks_append.py", "void-line", "--session", session, "--line", last, stdin="作廢")
        append_text(os.path.join(session, "plan-changes.jsonl"), "{\n")
        call("checks_validate.py", "--session", session)  # 有讀不出來的行時是 1
        review_all(self, session)
        self.ok("summary.py", "--session", session, home=home)
        return session, home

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

    def test_every_written_file_and_field_is_in_the_document(self):
        document = read_text(os.path.join(ROOT, "docs", "checklist-run.md"))
        known = set(re.findall(r"[a-z][a-z0-9_]*", document))
        session, home = self.whole_session()
        written = [name for name in self.files_in(session) if not re.search(r"\.png$|(package|key)-[2-9]", name)]  # 第二包起跟第一包一樣
        self.assertEqual(written, [
            ".lock", "audit.jsonl", "audit/.key-1.json", "audit/package-1/package.json", "audit/package-1/readings.json", "checks-validated.json",
            "checks.jsonl", "config.json", "evidence/games-甲.json", "lists/raw/cases-甲.json", "lists/raw/checklist-電子.json",
            "lists/raw/index-book.json", "lists/raw/index-template.json", "lists/raw/template-checklist-電子.json", "lists/tabs.json",
            "lists/test-list.json", "plan-approval-history.jsonl", "plan-approval.json", "plan-changes.jsonl", "plan-screen.json", "plan.json",
            "session.json", "status.json", "summary-甲.md", "supplements.tsv"])
        self.assertEqual(self.files_in(home), [".lock", "decisions.json", "lists-seen.json", "plan-cache.json"])
        for folder, names in ((session, written), (home, self.files_in(home))):
            for name in names:
                with self.subTest(name):
                    self.assertEqual(sorted(self.fields(self.content(folder, name)) - known), [])

    def test_an_unknown_field_is_found_at_any_depth(self):
        self.assertEqual(self.fields({"items": [{"a1": {"遊戲商": {"deep": 1}}}], "f" * 64: {"inner": None}}), {"items", "a1", "deep", "inner"})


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
        files = {**self.ALLOWED, **own}
        self.assertEqual(self.refused(self.repo(files), files), (0, set()))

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
        out = [os.path.join(CK, f) for f in os.listdir(CK) if f.endswith((".py", ".js"))] + [
            os.path.join(ROOT, "tests", f) for f in os.listdir(os.path.join(ROOT, "tests")) if "checklist" in f and f.endswith(".py")
        ]
        return out + [
            os.path.join(ROOT, *p)
            for p in (
                (".env.example",),
                ("docs", "checklist-run.md"),
                ("docs", "checklist-run-design.md"),
                (".claude", "skills", "test-checklist", "SKILL.md"),
                (".claude", "agents", "checklist-auditor.md"),
            )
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

    def test_no_real_link_or_host(self):
        for f in self.files():
            with self.subTest(os.path.basename(f)):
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
            with self.subTest(os.path.basename(f)):
                self.assertEqual([n for n, w in enumerate(words) if self.has_word(w, text)], [])


if __name__ == "__main__":
    unittest.main()
