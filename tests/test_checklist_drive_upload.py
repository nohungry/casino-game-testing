"""上傳截圖的頁面腳本 scripts/checklist/drive_upload.js：用 node 與假的頁面執行。"""
import json
import os
import shutil
import subprocess
import unittest

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
SCRIPT = os.path.join(ROOT, "scripts", "checklist", "drive_upload.js")

# 假的雲端硬碟頁面：按「檔案上傳」時，由頁面自己建立 file input 並打開它。
PAGE = r"""
const { checklistUpload } = require(process.argv[1]);
const opened = [], uploaded = [], body = [];
globalThis.EventTarget = class { dispatchEvent(event) { opened.push("dispatch:" + event.type); if (this.onchange && event.type === "change") this.onchange(); return true; } };
globalThis.HTMLInputElement = class extends EventTarget {
  constructor() { super(); this.style = {}; this.files = []; this.type = "text"; }
  setAttribute(name, value) { this[name] = value; }
  click() { opened.push("picker"); }
  showPicker() { opened.push("picker"); }
  remove() { body.splice(body.indexOf(this), 1); }
};
globalThis.Event = class { constructor(type) { this.type = type; } };
const rows = [];
globalThis.document = {
  createElement: () => new HTMLInputElement(),
  getElementById: (id) => body.find((e) => e.id === id) || null,
  querySelectorAll: () => rows,
  body: { appendChild: (e) => body.push(e) },
};
globalThis.location = { pathname: "/drive/folders/FOLDER1" };
const row = (id, text) => rows.push({ innerText: text, getAttribute: () => id });
const drive = new HTMLInputElement();
drive.type = "file";
drive.onchange = () => uploaded.push(...drive.files.map((f) => f.name));
const refused = (...args) => { try { checklistUpload(...args); return ""; } catch (e) { return e.message; } };
const put = (...names) => { document.getElementById("checklist-upload").files = names.map((name) => ({ name })); };
const show = (value) => console.log(JSON.stringify(value));
"""


@unittest.skipUnless(shutil.which("node"), "node not installed")
class DriveUpload(unittest.TestCase):
    def run_js(self, code):
        r = subprocess.run(["node", "-e", PAGE + code, SCRIPT], capture_output=True)
        self.assertEqual(r.returncode, 0, r.stderr.decode("utf-8", "replace"))
        return json.loads(r.stdout.decode("utf-8").strip().splitlines()[-1])

    def test_hands_the_files_to_the_page_without_opening_a_picker(self):
        got = self.run_js("""
          checklistUpload("prepare", "FOLDER1");
          put("甲站_1.png", "甲站_2.png");
          const ready = checklistUpload("intercept", "FOLDER1").ready;
          drive.click();
          const sent = checklistUpload("send", "FOLDER1").sent;
          show({ ready, sent, uploaded, picker: opened.includes("picker"), left: body.length });
        """)
        names = ["甲站_1.png", "甲站_2.png"]
        self.assertEqual(got, {"ready": names, "sent": names, "uploaded": names, "picker": False, "left": 0})

    def test_pasted_once_it_stays_on_the_page(self):
        got = self.run_js("""
          const before = typeof globalThis.checklistUpload;
          checklistUpload("restore");
          show([before, globalThis.checklistUpload === checklistUpload]);
        """)
        self.assertEqual(got, ["undefined", True])

    def test_catches_every_way_a_page_opens_its_input(self):
        for how in ("drive.click()", "drive.showPicker()", 'drive.dispatchEvent(new Event("click"))'):
            with self.subTest(how):
                got = self.run_js("""
                  checklistUpload("prepare", "FOLDER1");
                  put("甲站_1.png");
                  checklistUpload("intercept", "FOLDER1");
                  %s;
                  checklistUpload("send", "FOLDER1");
                  show({ uploaded, opened: opened.filter((x) => x === "picker" || x === "dispatch:click") });
                """ % how)
                self.assertEqual(got, {"uploaded": ["甲站_1.png"], "opened": []})

    def test_other_folder_is_refused(self):
        got = self.run_js("""
          const first = refused("prepare", "FOLDER2");
          const none = refused("prepare", "");
          checklistUpload("prepare", "FOLDER1");
          put("甲站_1.png");
          checklistUpload("intercept", "FOLDER1");
          drive.click();
          location.pathname = "/drive/folders/FOLDER2";
          show({ first, none, send: refused("send", "FOLDER1"), uploaded });
        """)
        for key in ("first", "none", "send"):
            self.assertIn("不是指定的資料夾", got[key])
        self.assertEqual(got["uploaded"], [])

    def test_nothing_caught_is_not_reported_as_sent(self):
        got = self.run_js("""
          checklistUpload("prepare", "FOLDER1");
          const empty = refused("intercept", "FOLDER1");
          put("甲站_1.png");
          const early = refused("send", "FOLDER1");
          checklistUpload("intercept", "FOLDER1");
          show({ empty, early, late: refused("send", "FOLDER1"), uploaded });
        """)
        self.assertIn("還沒有放進任何截圖", got["empty"])
        self.assertIn("還沒有上傳", got["early"])
        self.assertIn("還沒有上傳", got["late"])
        self.assertEqual(got["uploaded"], [])

    def test_restore_gives_the_page_its_picker_back(self):
        got = self.run_js("""
          checklistUpload("prepare", "FOLDER1");
          put("甲站_1.png");
          checklistUpload("intercept", "FOLDER1");
          checklistUpload("restore");
          drive.click();
          show({ opened, left: body.length });
        """)
        self.assertEqual(got, {"opened": ["picker"], "left": 0})

    def test_list_needs_exactly_one_file_per_name(self):
        got = self.run_js("""
          row("a", "甲站_1.png\\n我\\n今天");
          row("a", "甲站_1.png");
          row("b", "甲站_2.png");
          row("c", "甲站_2.png");
          row("d", "甲站_10.png");
          show(checklistUpload("list", ["甲站_1.png", "甲站_2.png", "甲站_3.png"]));
        """)
        self.assertEqual(got, {"found": ["甲站_1.png"], "missing": ["甲站_3.png"], "repeated": ["甲站_2.png"]})


if __name__ == "__main__":
    unittest.main()
