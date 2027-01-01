# casino-game-testing

面向第三方電子遊戲平台的**批次測試自動化**。把先前手做的測試流程抽象成可重用的 Skill + Subagent，整組 QA（Win/Mac/Linux/WSL）共用同一份 repo。

兩個核心堅持：

- **品牌無預設** — repo 不存任何品牌參數；每個品牌的 SPIN 座標等由 AI 第一次測時自己校準，寫到本機 `brands/<brand>.yaml`（gitignored；本機快取，座標類只當提示、run 時現場驗證）。
- **站點無預設** — repo 不存帳號/網址；**瀏覽器由 AI 開啟（開場／初次進站只開空白頁、不導航站點）；使用者在該視窗導航到站點、登入、建議停在該品牌遊戲大廳**（並自行開好後台投注報表分頁），Skill 從當前頁接手（`/test-checklist` 另有規定，見 CLAUDE.md）。**Skill 不跨站、不登入**；品牌內選款/進入/退出遊戲由 AI 操作，同站停錯品牌 AI 會宣告後自行切換，做「批次驅動 + 餘額驗證 + 報告產出」。

---

## QA 上手

1. **下載**：先裝好 Git（Windows 用 Git for Windows：專案的 hook 靠它附的 Git Bash 執行）。`git clone https://github.com/nohungry/casino-game-testing.git`，Claude Code 要開在這個最上層的資料夾。之後每次開測，AI 都會先檢查這台電腦的工具是不是最新的版本（跟 GitHub 的 `main` 比），不是就問你要不要先更新；更新以後要關掉 Claude Code 再開一次。自己要檢查：`python3 scripts/check_version.py`。
2. **檢查安裝**：在專案資料夾執行 `python3 scripts/check_setup.py --fix`（沒有 `python3` 這個指令就用 `python`）。它列出還缺什麼、怎麼補，並從範本建立瀏覽器的設定檔（`.mcp.json`）；照著補完再執行一次，直到每一項都是「可以」。站點與公版的設定（`.env`）不用自己填，第一次執行 `/test-checklist` 時 AI 會問。各系統的細節見下方「跨平台安裝」。
3. **啟動**：在專案資料夾啟動 Claude Code，輸入 `/test-game-brand run <brand>`。
   - 這台電腦第一次測這個品牌時，AI 會先自己校準（在大廳第一款遊戲用最低投注額試下一注），再接著測。不用先跑 `calibrate`，也不用從別台電腦複製校準檔（座標只適用那台電腦的畫面）。
   - AI 會呼叫 `browser_tabs list` **帶起（或接上）空白頁（about:blank）瀏覽器視窗**，若只有空白頁就會停下等你；視窗大小由 MCP config 決定，AI 讀 viewport 比對、不一致會停下問你（第一次校準沒有基準，改請你確認視窗為滿版），過程中別改視窗大小。**看不到視窗請回報。**（「AI 以 `browser_tabs list` 開瀏覽器」只在本機 WSL 驗過；macOS、第二台 Windows 未驗，見 `docs/mac-dryrun-checklist.md`。）
4. **你**：在該視窗導航到站點、登入、進到對應品牌的遊戲列表頁（大廳）；**建議同時開好後台投注報表分頁**（run 前會檢查，缺了會提醒）。之後選款/進遊戲都由 AI 操作，你不用自己開遊戲；同站內停錯品牌也沒關係，AI 會宣告後自行切到目標品牌（跨站/登入仍是你的責任）。
5. 回覆 AI 繼續；AI 會重驗登入態後接手。
6. 跑完，後台 bet-report 篩好條件 → `/test-game-brand post <brand>`（對帳；含詳情彈窗遊戲名正面確認）。

**照 Case 與全檢表逐項測，用 `/test-checklist`**：會下注、改後台設定並改回、填表單、登記 Bug，見下方該節。

---

## ⚠️ 跨平台安裝（不同 OS 的 QA 必讀）

repo 只 track 一份通用範本 `.mcp.json.example`（不寫死任何路徑）。實際用的 `.mcp.json` 是**本機檔、已 gitignore**，所以每個人的本機路徑（含使用者名稱）都不會被 commit。clone 後（`check_setup.py --fix` 會幫你做）：

```bash
cp .mcp.json.example .mcp.json   # 之後只改這份本機檔
```

### 前置：Node.js（必裝）
整套 MCP 是用 `npx` 啟動的（見 `.mcp.json`），所以**一定要有 Node.js**。沒有就先裝（建議用 nvm，或各 OS 官方安裝包）。裝完確認：
```bash
node -v && npx -v      # 兩個都印得出版本才算 OK
```

> 🔴 **千萬別 `sudo npx ...`**：若 Node 是用 **nvm** 裝的，它在你家目錄、只在「你自己的 shell」進 PATH。一加 `sudo`，PATH 被重設、nvm 不見 → 報 `npx: command not found`。
> 正解：**npx 用你自己的身分跑**，需要動 apt 時讓工具**自己跳 sudo 密碼**。真的非 sudo 跑 npx 不可，用 `sudo env "PATH=$PATH" npx ...` 把 PATH 帶進去。

### 裝 Chromium（瀏覽器本體，免 sudo）
```bash
npx -y @playwright/mcp@latest install-browser chromium      # 不要加 sudo
```
Windows 的 PowerShell 把 `npx` 換成 `npx.cmd`（預設不准執行 `npx` 的 .ps1，會說 running scripts is disabled）。
要用這一行，裝的才是 MCP 用的那個版本；`playwright` 套件自己的安裝指令裝的可能是別的版本。MCP 更新以後說找不到瀏覽器，再執行一次就好。

### 裝系統依賴（只有 Linux / WSL 需要）
macOS、原生 Windows **跳過這步**。Linux/WSL 上 Chromium 缺 shared library 會「視窗跳不出來」：

| 發行版 | 指令 |
|--------|------|
| **Debian / Ubuntu / WSL** | `npx -y @playwright/mcp@latest install-browser --with-deps chromium`（不加 sudo 前綴，工具會自己跳 sudo 裝 apt）<br>或手動：`sudo apt-get install -y libpango-1.0-0 libpangocairo-1.0-0 libgbm1 libasound2 libxkbcommon0 libatk-bridge2.0-0 libatspi2.0-0 libcups2 libnss3 libnspr4` |
| **Fedora / RHEL** | `--with-deps` 不支援；用 `sudo dnf install` 對應 lib（`nss atk at-spi2-atk cups-libs libdrm libxkbcommon mesa-libgbm pango alsa-lib`） |
| **Arch** | `sudo pacman -S nss atk at-spi2-atk libcups libdrm libxkbcommon mesa pango alsa-lib` |

> 套件**版本號不重要**，有裝就好；名稱會隨發行版不同。

### 中文站點字型（繁中/簡中站必裝，否則文字變方塊 □）
| 發行版 | 指令 |
|--------|------|
| **Debian / Ubuntu / WSL** | `sudo apt-get install -y fonts-noto-cjk fonts-noto-cjk-extra && fc-cache -f` |
| **Fedora** | `sudo dnf install google-noto-sans-cjk-fonts google-noto-serif-cjk-fonts` |
| **Arch** | `sudo pacman -S noto-fonts-cjk` |
| **macOS / Windows** | 系統內建中文字型，通常免裝 |

### WSL 補一步：在 `.mcp.json` 指定 Chromium 路徑
WSL 上 playwright MCP 預設會去找系統 chrome（沒裝），要明確指向剛剛下載的 binary：

```jsonc
"args": ["-y", "@playwright/mcp@latest", "--browser", "chromium",
         "--config", "./playwright-mcp.config.json",
         "--executable-path", "<你的本機 chromium 路徑>"]
//                              ↑ 範例：$HOME/.cache/ms-playwright/chromium-<版本>/chrome-linux64/chrome
//                                版本號用  ls ~/.cache/ms-playwright/  查自己機器的
```
`playwright-mobile`（手機版畫面用）也要加同一個路徑。
macOS / Windows / 一般 Linux 桌面通常**不用加** `--executable-path`，範本原樣即可。

> 改完 `.mcp.json` 要**重啟 Claude Code** 才生效。`.mcp.json` 已 gitignore，是各人本機檔，改它不會影響別人。

### Python 環境（uv）— 報告產生器用
QA 報告產生器（`.claude/skills/qa-report/gen_qa_report.py`、`gen_detail_only.py`）跑在**專案獨立的 `.venv`（Python 3.13）**，用 [uv](https://docs.astral.sh/uv/) 管理（新世代工具，pip/venv/pyenv 合一、免 sudo 就能裝任意 Python 版本）。

```bash
# 1) 裝 uv（user 層、免 sudo；裝到 ~/.local/bin）
curl -LsSf https://astral.sh/uv/install.sh | sh
export PATH="$HOME/.local/bin:$PATH"          # 這行可加進 ~/.bashrc

# 2) clone 後建環境（讀 .python-version + pyproject.toml，需要時自動下載 Python 3.13）
uv sync

# 3) 跑產生器
uv run .claude/skills/qa-report/gen_qa_report.py <report_dir> --input <…>/qa-report-input.json
uv run .claude/skills/qa-report/gen_detail_only.py <report_dir> --names <對照>.json --out <out>.html
```

- **版本管理**：`pyproject.toml`（`requires-python`）、`uv.lock`、`.python-version` 都已 commit，團隊環境一致可重現；`.venv/` 不入 repo。
- **目前零第三方依賴**（純標準庫）；未來要寫 `.xlsx` / 接 Google Sheets API 時 `uv add openpyxl` / `uv add gspread` 即可。
- 無 uv 時可退回 `python3 <script>`（純標準庫，不用另外裝套件），Python 要 3.12 以上：`/test-checklist` 的程式、測試環境抽投注額與它的報告都用到。

### 安全防線：進版前敏感掃描
避免把本機路徑、密碼/token/金鑰、Google 試算表與雲端資料夾的連結、或誤加的敏感檔（截圖 / `reports/` / `.mcp.json` / `.env` / `brands/<brand>.yaml`）commit 進 repo。

```bash
git config core.hooksPath hooks        # 啟用 pre-commit 掃描（在 Claude Code 內開過 session 會自動設好）
bash scripts/secret-scan.sh --all      # 想手動全庫體檢時
```

- 啟用後每次 `git commit` 會自動跑 `scripts/secret-scan.sh` 掃暫存區，命中就擋下。在哪個資料夾執行都可以。
- 在 Claude Code 內開 session 時，SessionStart hook（`scripts/claude-hooks/ensure-git-hookspath.sh`）會自動檢查並補設 `core.hooksPath`，新 clone 忘了設也不會漏防。
- `/git-commit` skill 也會在提交前先掃一次。
- 確認為誤判可 `git commit --no-verify` 略過（請先人工確認）。
- 不是 UTF-8 的檔案看不到內容，也會擋下；文字檔另存成 UTF-8 再加入。
- **本機敏感詞表**：`scripts/secret-scan.local-patterns`（gitignored、每行一個 ERE、`#` 註解）——放站點/品牌/帳號這類「值合法但不得入 repo」的詞，內容或檔名命中即擋；沒有這個檔會說一聲。英文名稱前後加 `\b`（例如 `\bQX\b`）就不會對到別的英文字，緊貼中文字也找得到。`git worktree` 開的資料夾用主資料夾的詞表。詞表含敏感詞所以**絕不 commit**、換機器要重建。**詞表一有變更，掃描器會自動升級為全庫體檢（`--all`）**：新詞掃過存量才算生效，通過後記 hash（`.git/` 內）、之後回到輕量暫存區模式。

### 鐵則機器強制（Claude Code hooks，隨 repo 生效）
`.claude/settings.json`（團隊共用、已 commit）掛了三個 hook，把 CLAUDE.md 幾條鐵則從「自律」升級成「機器擋下」：

| Hook | 觸發 | 行為 |
|------|------|------|
| deny-resize | `browser_resize` / `resize_page` | 一律 deny（鐵則：滿版不 resize） |
| check-screenshot-path | `browser_take_screenshot` 等截圖工具 | 檔名缺省或裸檔名（不含路徑）→ deny，要求給 `report_dir/screenshots/…` 完整路徑；chrome-devtools 不落地的 inline 截圖放行 |
| ensure-git-hookspath | SessionStart | 自動補設 `core.hooksPath=hooks`（見上節） |

前兩個 hook 掛在 `playwright` 與 `chrome-devtools` 這兩組瀏覽器工具上。`/test-checklist` 同時多站用的 `playwright-2`、`playwright-3`、`playwright-4` 與看手機版用的 `playwright-mobile` 不在裡面：這幾個瀏覽器的「不改視窗大小」「截圖要給完整路徑」由流程規範要求，沒有機器擋下。

腳本在 `scripts/claude-hooks/`，用 bash + python3 標準庫。已在 WSL(Linux) 驗證；**Windows 原生（非 WSL）環境未驗證**，若 hook 報錯請回報。

#### macOS 試跑檢查表（未在 macOS 實測，請照此驗一輪）
1. `bash scripts/secret-scan.sh --all` — 系統 bash 3.2 能跑完（已移除 `mapfile` 依賴，但未實機驗證）。
2. 建一個含 `/Users/<你的帳號>/` 路徑的暫存檔 `git add` 後 `bash scripts/secret-scan.sh` — 應被擋下（macOS home 路徑 pattern）。
3. 在 Claude Code 內叫一次裸檔名截圖 — 應被 deny 並收到歸位提示。

---

## Skill `/test-game-brand` 三個 mode

唯一必填參數是**品牌名**（站點隱含於你準備好的當前頁面）。平常只要用 `run`，沒有校準檔時它會先校準。

| Mode | 你要先停在哪 | Skill 做什麼 |
|------|-------------|-------------|
| `calibrate <brand>` | 停在該品牌遊戲大廳 | 只校準、或重新校準：AI 自挑大廳第一款進入當 sample → 探出 SPIN 座標 / 介紹頁 / bet / OOPS pattern → 用最低投注額試下一注驗證 → 寫本機快取 `brands/<brand>.yaml`（座標等只當提示，run 時現場驗證） |
| `run <brand>` | 停在該品牌的遊戲列表頁 | 讀當前 URL（記為 lobby）→ 沒有校準檔就先校準 → 抓遊戲清單 → 切批 → 逐款遊戲下注、驗餘額 → 出報告 |
| `post <brand>` | 開後台 bet-report、篩好條件 | 讀當前頁 → 對帳 `games.jsonl` → 寫 `reconcile.md` → 釘回注單號並自動重產報告 |

**投注額**：測試環境（主機名有 dev、stg、test 等標記）`run` 每次開跑前問你用抽測（建議：每款遊戲隨機抽幾種，全部遊戲合起來每一種都下過，包含最高的）還是只下最低注，你已經說了就不問；其他站點、你說這次是模擬正式環境、或測捕魚，每款遊戲只下最低的，不問。規則見 [`CLAUDE.md`](CLAUDE.md)「注額規則」。

擴充 flag：`--range a-b`（指清單序 `list_idx`）、`--resume-from g042`（NNN 指 `list_idx`）、`--dry-run`。games.jsonl 欄位規格見 [`docs/games-jsonl-schema.md`](docs/games-jsonl-schema.md)。

---

## Skill `/test-checklist`：按 Case 與全檢表逐項測試

清單放在團隊的試算表，每次開跑重新讀，增刪項目不用改工具。只用在測試環境。電子、捕魚、真人、體育、小遊戲、彩票都能測，可以好幾站同時測。

**AI 會做**：

- 開始時逐題詢問，再開好每一站的前台與後台。
- 照 Case 與全檢表一項一項測：看畫面、下注、讀前後台的注單與報表。
- 改計畫列出的後台設定，測完改回。
- 把結果填回表單，登記確定的 Bug 並附截圖。

**你要做**：

- 回答開始前的問題。
- 在 AI 開好的視窗登入。帳號、密碼、驗證碼都由你輸入，AI 不輸入。
- 看過計畫，回覆同不同意。
- 回答 AI 判斷不了的問題。
- 抽看報告與截圖。

**誰判定**：每一項通不通過、金額對不對，由 AI 看畫面判定、自己計算，看到什麼寫成文字。截圖只留有問題的畫面，結果寫好就算，不另外複查；想要另一個 AI 只看截圖再判讀一次，說一聲「這次也要複查」。程式只做這些：讀清單、記結果、算完成度、產報告、填表、登記 Bug、記下後台設定改了什麼。

> 通過與金額由 AI 看畫面判定，程式沒有另外核對。只有未通過的附截圖，請抽看；通過的看報告寫的數字。

### 開始測試

在 Claude Code 輸入：

```
/test-checklist
```

AI 會照順序問：

1. Bug 表單連結（這間遊戲商的那一本，結果與 Bug 都填在這一本）
2. Bug 圖片資料夾連結（沒有就說沒有）
3. 遊戲商名稱
4. 遊戲商有什麼類型的遊戲
5. 新遊戲商全測，還是回歸測試抽測（每間遊戲商 5 款遊戲，第二個會員再測至少 1 款不同的遊戲）
6. 一站一站跑，還是同時多站跑（每一站一個測試員、一個瀏覽器視窗，最多同時四站）
7. 要跑哪幾站（第一次用的站會再問站點名稱、前台網址、後台網址、測試帳號，之後就記住了）

然後：

1. AI 只問一樣：這間遊戲商的 Bug 表單連結。遊戲商名稱、類型、全測或抽測、要跑哪幾站、圖片資料夾都自己查（要跑哪幾站從 Case 分頁讀），不檢查安裝、不翻以前的測試。然後開好每一站的前台與後台，你只要登入。一律先測主測站，全部測完才開抽測站、請你登入。登入好以後，AI 在每一站先試一注最低的；下不成就自己到後台看原因，是設定的問題就自己改好再試。
2. AI 讀你給的表單，馬上把缺的分頁放進去：全檢表、Case（遊戲商名稱換成這一間，結果是空的）、Buglist、投注紀錄。
3. AI 每一站很快看一下大廳的遊戲清單與入口（十分鐘內），自己排好工作清單。不把計畫貼給你，也不等你回覆。
4. 接著就開始測，不用再下指令。你開始這次測試，就包含：下注、改計畫列出的設定並改回、填這本表單、登記確定的 Bug。開始時它會用一則訊息說這次跑哪幾站、哪些項目不測、會改哪些設定。
5. 每測完一項就寫結果。只有未通過的附截圖。
6. 測完把結果填進表單、登記確定的 Bug；不確定的一次問完。

之後改了要測的範圍（項目、遊戲、設定、帳號），AI 會重新記一次，並告訴你改了什麼，不用你確認。只改測法的文字，報告會列出改過哪幾項。

中途停下，輸入 `/test-checklist run` 接著測；還沒改回的後台設定會先改回。看進度輸入 `/test-checklist status`。

### 下注與後台設定

- 只在測試環境下注。登入以後 AI 在每一站先試一注最低的，到後台確認注單是這個會員的，再開始跑流程。
- 每款遊戲先下最低的投注額，再下幾種這間遊戲商別款遊戲還沒下過的。這間遊戲商的遊戲合起來，每一種可以選的投注額都會下過，包含最高的。等於或超過餘額的不下，AI 會告訴你是哪幾種。
- 絕不按「全押／all-in」。
- 注單要 20 秒到幾分鐘才出現在後台；體育與彩票要等開賽或開獎。AI 會記下來，晚一點回來看。
- 你手動做的只有輸入帳號、密碼、驗證碼。測試需要的後台調整都由 AI 自己做，例如替上層代理與會員勾這間遊戲商、補測試額度。
- 對象只限測試帳號與它們的上層代理、這次遊戲商的入口、這次自己下的注單。測試要用而沒有的帳號（例如第二個會員）可以由 AI 建立，密碼由你輸入；不碰既有帳號的密碼、角色、權限。刪除、恢復注單只對這次自己下的。改了什麼，AI 會告訴你。
- 一次只改一種設定，測完馬上改回。改之前與改回後的值各記一筆。
- 改不回去時，AI 馬上停下，告訴你是哪一個設定、現在是什麼值。

### 第一次在這台電腦用

1. 照上面「QA 上手」的第 1、2 步下載與檢查安裝（`python3 scripts/check_setup.py --fix`），直到每一項都是「可以」。各系統的細節見「跨平台安裝」。
2. 在 Chrome 裝 Claude in Chrome 擴充功能，登入可以編輯這本表單的 Google 帳號。讀表單、填結果、登記 Bug 都用它；要上傳 Bug 截圖的話，這個帳號也要能上傳檔案到放截圖的資料夾。沒有這個擴充功能時，每個分頁下載成 csv 給 AI，結果由你貼回表單。
3. 公版的連結（全檢表、Case、Buglist）放在工具裡的 `scripts/checklist/default-templates.env`，不用給。要換別的公版時跟 AI 說，它會寫進這台電腦的設定。
4. Claude Code 會問可不可以使用瀏覽器工具、執行程式。要允許哪些、要不要選「之後都允許」，由你自己選；AI 不會替你選。

站點的設定存在這台電腦的 `.env.<站點>`，不會上傳到 GitHub，換電腦要再回答一次（網址與測試帳號）。這台電腦另外指定的公版存在 `.env`。

### 結果在哪裡

- **表單**：全檢表與 Case 每一站自己的欄、投注紀錄、Buglist。同一個問題好幾站都有，只登記一筆，站點寫在一起。
- **報告**：`reports/checklist-<年月日>-<時分>-<站點>/summary-<遊戲商>.md`。列出完成度、未通過、沒測與原因、要你決定的、還沒改回的設定、AI 更正過的結果、判定沒有這個功能的項目；最後是每一項的結果、看到什麼、附了哪幾張截圖。好幾站時另有一份 `reports/checklist-<年月日>-<時分>-全部站點.md`。
- **截圖**：報告同一個資料夾的 `evidence/`。只有有問題的畫面。
- **補測做法**：報告同一個資料夾的 `supplements.tsv`，留著參考。全檢表有、Case 沒寫到的項目，AI 自己寫了測法去測，結果填在全檢表。AI 不會自己把它們加進 Case 分頁：測完以後列出來，問你哪幾條要加；你說要的才加，沒說要的不動。
- **站點筆記**：`reports/site-notes/<站點>.md`，記這一站前後台的樣子（報表在哪個選單、欄名、注單多久出現、設定多久生效）。下次測同一站時 AI 會先讀。裡面不寫密碼。

`reports/` 只留在這台電腦，不會上傳到 GitHub。

### 注意

- 維護、關閉遊戲館會影響同站的其他人，測完就改回。測試期間，其他人不要改同一間遊戲商的設定。
- 測試期間，不要用同一個測試帳號另外開遊戲：同一個帳號開第二個分頁，會把測試中的那一個踢掉。
- 測試期間，要看後台請用你自己的瀏覽器開。測試視窗切到別的分頁時，遊戲會變慢；AI 會自己切回遊戲分頁。
- 表單上已經有內容的格子不會蓋掉，AI 會告訴你是哪幾格。
- 手機版要測的話，說一聲：電腦版都測完以後，每一站再抽 5 款遊戲在手機大小的瀏覽器測，每一項都測，結果填 MOBILE 欄（Case 分頁一站只有一欄，是電腦版的，不填）。沒有說的話 MOBILE 欄留空，只有 Case 指定看手機版的項目會用手機大小的瀏覽器看。
- 只想確認遊戲能不能下注、不照清單測，用 `/test-game-brand run <brand>`。

流程與給 AI 的規範在 [`.claude/skills/test-checklist/`](.claude/skills/test-checklist/SKILL.md) 與 `.claude/agents/` 的三個代理檔（`checklist-site-tester`、`checklist-game-runner`、`checklist-auditor`）。AI 多開放可以做的事，見 [`CLAUDE.md`](CLAUDE.md)「按清單測試的額外授權」。欄位見 [`docs/checklist-run.md`](docs/checklist-run.md)，設計與理由見 [`docs/checklist-run-design.md`](docs/checklist-run-design.md)。

---

## 流程總覽（Workflow）

整條測試流水線：**AI 開空白瀏覽器 → 你導航/登入/準備頁面 → run（第一次先自動校準）→ qa-report →（可選）post 對帳**。Skill 只從你導航好的當前頁接手。

```mermaid
flowchart TD
    U["🤖 AI 開空白瀏覽器 → 👤 你：導航站點 · 登入 · 停在品牌大廳（AI 讀 viewport 比對；第一次校準請你確認滿版）<br/>(+後台投注報表分頁；Skill 不跨站、不登入)<br/>/test-game-brand run &lt;brand&gt;"] --> Q{"這台電腦有這個品牌的校準檔?"}
    Q -- "沒有" --> CAL["先自動校準<br/>AI 自挑大廳第一款當 sample 探 SPIN座標 · 餘額讀法 · intro · 退出 · 最低投注額試下一注"]
    CAL --> CY[("brands/&lt;brand&gt;.yaml<br/>+ calib-meta.json 校準耗時")]
    Q -- "有" --> RUN["讀+比對 viewport · 抓清單 · 分批 · 逐款遊戲下注、驗餘額<br/>（測試環境先問抽測投注額或只下最低的，其他站點只下最低的）"]
    CY --> RUN
    RUN --> RY[("games.jsonl · games.csv<br/>run-summary.md · run-meta.json")]
    RY --> QA["/qa-report（run 結束兩版都產）<br/>gen_qa_report.py 確定性產單檔 HTML"]
    QA --> QY[("qa-report.html<br/>裁決 · 指標 · 時間投入 · 餘額鏈 · 逐款明細")]
    RY --> POST["👤 開後台 bet-report 篩好條件<br/>→ /test-game-brand post &lt;brand&gt;"]
    POST --> PY[("reconcile.md<br/>對帳 missing / extra<br/>bo_betid 釘回 games.jsonl")]
    PY --> RE["自動重產 run-summary / CSV / qa-report<br/>（帶入注單號）"]
```

> 🔴 **貫穿全流程的鐵則**以 [`CLAUDE.md`](CLAUDE.md)「核心不變量」為唯一真源（下注成立後派彩才能 PASS、滿版不 resize、卡住換新分頁、品牌與站點無預設）；詳細流程圖見 [`docs/architecture-plan.md`](docs/architecture-plan.md)。

---

## 鐵則

**單一真源見 [`CLAUDE.md`](CLAUDE.md)**（核心不變量、注額規則、判準設計原則）；此處不重複。其中「不 resize」與「截圖歸位」已由 `.claude/settings.json` PreToolUse hook 機器強制。

---

## 現況

全 mode（calibrate / run / post + qa-report）已上線，多品牌實測驗收通過（多個第三方品牌，歷史期望值見 [`docs/acceptance-fixtures.md`](docs/acceptance-fixtures.md)）；`browser_resize`／裸檔名截圖已由 hooks 硬防線擋下。架構詳見 [`docs/architecture-plan.md`](docs/architecture-plan.md)。

`/test-checklist`：每一項由 AI 看畫面判定（2026-12-29 改成這個做法），還沒有在測試站與團隊的表單上從頭到尾跑過一次。第一次用時，請對照截圖與後台，抽看它寫的結果。
