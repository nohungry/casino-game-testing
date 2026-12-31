# /test-checklist：新電腦的前置作業與對話流程

給第一次在一台新電腦上用 `/test-checklist` 的人：要裝什麼、怎麼下載、怎麼開始、工具會問什麼、哪些步驟要自己做。
Windows 的步驟在一台 Windows 11 上逐步核對過（沒有重裝軟體）；Mac 的步驟是照各工具的文件寫的，還沒有在 Mac 上實際走過。

## 一、前置作業

### 1. 先準備好

**帳號**

| 帳號 | 用在哪裡 | 要求 |
|---|---|---|
| Claude 帳號（新的那一個） | Claude Code、Claude in Chrome 擴充功能 | 要是付費方案，免費方案不能用 Claude Code。兩邊登入同一個帳號；有好幾個組織時選同一個。只用 API key 登入的話，Claude in Chrome 不能用。 |
| Google 帳號 | Chrome | 可以編輯這間遊戲商的 Bug 表單。看得到公版的試算表。要上傳截圖的話，可以上傳檔案到 Bug 圖片資料夾。 |
| 測試站的帳號 | 前台會員、後台、第二個會員 | 你自己登入。密碼不用給工具，工具也不會問。 |

**不用帶的**

- `.env`、`.env.<站點>`：工具問了以後自己寫。
- `brands/*.yaml`：`/test-checklist` 用不到。
- `.mcp.json`：檢查安裝時從範本建立。
- 舊電腦的 `reports/` 與記住的測法：不用。新電腦第一次會重新寫每一項的測法。

**公版的連結不用帶**：放在工具裡（`scripts/checklist/default-templates.env`）。其他要準備的見「二、對話流程」。

---

### 2. Windows（從零開始）

開「Windows PowerShell」：開始功能表輸入 PowerShell。不用系統管理員。

- 每裝完一樣，關掉 PowerShell 再開新的視窗，新的指令才找得到。
- 第一次用 `winget` 會問同不同意來源的條款，看過以後回答。
- 有些安裝會跳出「要允許這個應用程式變更裝置嗎」，按「是」。

**W1　Git**

```powershell
winget install Git.Git
```

確認：

```powershell
git --version
```

印出 `git version 2.…` 就可以。Git 會一起裝 Git Bash。Claude Code 用它執行這個工具的指令與三個 hook，所以一定要裝。

**W2　Python 3.13**

```powershell
winget install Python.Python.3.13
```

確認：

```powershell
python --version
```

要 3.12 以上。這時候 `python3` 還不能用：會說找不到 Python，或跳出 Microsoft Store。W8 會處理。

**W3　Node.js**

```powershell
winget install OpenJS.NodeJS.LTS
```

確認：

```powershell
node -v
```

```powershell
npx.cmd -v
```

在 PowerShell 要打 `npx.cmd`，不是 `npx`。新電腦預設不准執行 `.ps1` 檔，打 `npx` 會出現「running scripts is disabled on this system」。不用改系統設定，打 `npx.cmd` 就可以。

**W4　Chrome**（已經有就跳過）

```powershell
winget install Google.Chrome
```

**W5　Claude Code**

桌面 app（這台 Windows 平常用的就是它）：

```powershell
winget install Anthropic.Claude
```

確認：開始功能表開「Claude」，登入新的 Claude 帳號，左邊有「Code」。

終端機版（備用。桌面 app 第一次沒有問要不要啟用瀏覽器時，用它同意一次，見第 4 節）：

```powershell
winget install Anthropic.ClaudeCode
```

確認：

```powershell
claude --version
```

印出像 `2.1.356 (Claude Code)` 就可以。

**W6　Claude in Chrome 擴充功能**

1. 用 Chrome 開 `https://chromewebstore.google.com/detail/claude/fcoeoabgfenejglbffodgkkbkcdhcgfn`，加到 Chrome。
2. 點擴充功能的圖示，登入 Claude 帳號。要跟 Claude Code 同一個帳號。
3. Chrome 登入 Google 帳號（上面表格說的那一個）。
4. 確認：網址列輸入 `chrome://extensions`，看到 Claude，而且是開著的。再開 Bug 表單，確定可以編輯，不是「僅供檢視」。

**W7　下載工具**

放在路徑沒有中文、沒有空白、不在 OneDrive 裡的資料夾。例如：

```powershell
mkdir C:\qa
```

```powershell
cd C:\qa
```

```powershell
git clone https://github.com/nohungry/casino-game-testing.git
```

```powershell
cd casino-game-testing
```

確認：

```powershell
git branch --show-current
```

要印出 `main`。repo 是公開的，下載不用登入 GitHub。以後有新的版本，開測時工具會問你要不要更新，不用重新下載。

**W8　檢查安裝（第一次）**

這時候還沒有 `python3`，先用 `python`：

```powershell
python scripts/check_setup.py --fix
```

`--fix` 在新電腦只做兩件事：從範本建立 `.mcp.json`（AI 用的瀏覽器設定）、啟用進版前的敏感資料掃描。它不安裝任何東西。

預期會看到這樣（照程式的寫法排的，不是在新電腦上截的；Node.js 的版本會不一樣）：

```text
還缺　有 Python，但沒有 python3 這個指令
　　　怎麼做：Copy-Item (Get-Command python).Source (Join-Path (Split-Path (Get-Command python).Source) python3.exe)
可以　Node.js 26.15
還缺　沒有 Playwright 的瀏覽器
　　　怎麼做：npx -y @playwright/mcp@latest install-browser chromium
可以　瀏覽器設定 .mcp.json（剛從範本複製。改過 .mcp.json，要關掉 Claude Code 再開一次才會生效）
可以　設定檔還沒有填好；第一次執行 /test-checklist 時會問，不用自己填
可以　進版前的敏感資料掃描

程式看不到，請自己確認：
  - Chrome 裝了 Claude in Chrome 擴充功能，而且登入的 Google 帳號可以編輯遊戲商的表單（讀表單、填結果、登記 Bug 都用它）。
  - 要上傳 Bug 截圖的話，那個 Google 帳號可以上傳檔案到放截圖的雲端資料夾。

還缺 2 項。照上面做完，再執行一次。
```

照它印的做。第一項是把 `python.exe` 複製一份叫 `python3.exe`：

```powershell
Copy-Item (Get-Command python).Source (Join-Path (Split-Path (Get-Command python).Source) python3.exe)
```

確認（開新的 PowerShell 視窗，再 `cd C:\qa\casino-game-testing`）：

```powershell
python3 --version
```

**W9　裝 AI 用的瀏覽器**

程式印的是 `npx -y …`。在 PowerShell 請打 `npx.cmd`：

```powershell
npx.cmd -y @playwright/mcp@latest install-browser chromium
```

這一步要在開 Claude Code 以前做。

**W10　再檢查一次**

```powershell
python3 scripts/check_setup.py --fix
```

最後一行是「都可以了。下一步：在這個資料夾開啟 Claude Code，輸入 /test-checklist」才算好。

它最後列的兩件事程式看不到，要自己確認：Chrome 的擴充功能與 Google 帳號（W6 做過了）。

**W11　開 Claude Code**

Claude Code 原本開著的話，整個關掉再開。接著看第 4 節。

---

### 3. Mac（從零開始）

這一節沒有在 Mac 上執行過。

開「終端機」（Terminal）。

**M1　Homebrew**

```zsh
/bin/bash -c "$(curl -fsSL https://raw.githubusercontent.com/Homebrew/install/HEAD/install.sh)"
```

裝完它會印幾行要你貼上執行的指令（Next steps）。照它印的做，不做的話 `brew` 不能用。Apple 晶片的 Mac 通常是這兩行：

```zsh
echo 'eval "$(/opt/homebrew/bin/brew shellenv)"' >> ~/.zprofile
```

```zsh
eval "$(/opt/homebrew/bin/brew shellenv)"
```

確認：

```zsh
brew --version
```

**M2　Git**

```zsh
brew install git
```

確認：

```zsh
git --version
```

**M3　Python 3.13**

```zsh
brew install python@3.13
```

只裝這一行還不夠：它只給 `python3.13`，`python3` 還是系統的舊版（3.9）。再加一行，讓 `python3` 指到 3.13：

```zsh
echo "export PATH=\"$(brew --prefix python@3.13)/libexec/bin:\$PATH\"" >> ~/.zprofile
```

```zsh
source ~/.zprofile
```

確認：

```zsh
python3 --version
```

要印出 `Python 3.13.…`。還是 3.9 的話，開新的終端機視窗再試一次。

**M4　Node.js**

```zsh
brew install node
```

確認：

```zsh
node -v
```

```zsh
npx -v
```

**M5　Chrome**（已經有就跳過）

```zsh
brew install --cask google-chrome
```

**M6　Claude Code**

桌面 app：

```zsh
brew install --cask claude
```

確認：開「Claude」，登入新的 Claude 帳號，左邊有「Code」。

終端機版（備用，理由同 Windows 的 W5）：

```zsh
brew install --cask claude-code
```

確認：

```zsh
claude --version
```

**M7　Claude in Chrome 擴充功能**

跟 Windows 的 W6 相同。

**M8　下載工具**

```zsh
mkdir -p ~/qa
```

```zsh
cd ~/qa
```

```zsh
git clone https://github.com/nohungry/casino-game-testing.git
```

```zsh
cd casino-game-testing
```

確認：

```zsh
git branch --show-current
```

**M9　檢查安裝**

```zsh
python3 scripts/check_setup.py --fix
```

預期只剩一項還缺：「沒有 Playwright 的瀏覽器」。

如果它說「python3 是 3.9，要 3.12 以上」，而且叫你 `brew install python@3.13`：不是沒裝，是 M3 加的那一行沒有生效。回 M3 確認 `python3 --version`。

**M10　裝 AI 用的瀏覽器**

```zsh
npx -y @playwright/mcp@latest install-browser chromium
```

這一步要在開 Claude Code 以前做。

**M11　再檢查一次**

```zsh
python3 scripts/check_setup.py --fix
```

最後一行是「都可以了。…」才算好。

**M12　開 Claude Code**

桌面 app 原本開著的話，用 Cmd+Q 整個結束再開。它要重新開才讀得到剛裝的 `npx` 與 `python3`。接著看第 4 節。

---

### 4. 第一次開啟這個資料夾

一定要開工具的最上層資料夾（`casino-game-testing`）。瀏覽器的設定用相對路徑，開錯層會找不到。

**用桌面 app**

1. 開 Claude，點「Code」。
2. 輸入框下面那一列：環境選 Local，資料夾選 `casino-game-testing`（Open folder…）。
3. 在輸入框輸入 `/mcp`，會列出 MCP 伺服器。`playwright` 要是 connected。
4. 沒問題就輸入 `/test-checklist`。

桌面 app 第一次會不會問「信任資料夾」「啟用 MCP 伺服器」、畫面長什麼樣，沒有實機確認。`playwright` 不是 connected、或工具說沒有瀏覽器工具時：用終端機版在這個資料夾開一次，照下面選完，再回桌面 app 重開。

**用終端機版**

Windows：

```powershell
cd C:\qa\casino-game-testing
```

```powershell
claude --chrome
```

Mac：

```zsh
cd ~/qa/casino-game-testing
```

```zsh
claude --chrome
```

`--chrome` 是讓這次對話可以用 Chrome 的擴充功能。

**會依序問這些（畫面是英文）**

| 會看到 | 這個工具需要什麼 | 不選會怎樣 |
|---|---|---|
| 登入 | 用新的 Claude 帳號登入。 | 不能用。 |
| 信不信任這個資料夾（有 trust 這個字） | 要信任。這個資料夾是團隊自己的工具。信任以後，專案的三個 hook 才會執行：擋改視窗大小、擋沒給路徑的截圖、啟用進版前掃描。 | hook 不會執行，也不能啟用下面的瀏覽器。終端機版通常會直接結束。 |
| 要不要用 `.mcp.json` 裡的 MCP 伺服器（會列出名稱） | 見下面的表。只啟用列出來的這幾個就夠，不需要選「以後新增的也自動啟用」。 | 沒有瀏覽器工具，工具開不了前台與後台。 |
| Chrome 擴充功能（Claude in Chrome） | 要用。讀表單、填結果、登記 Bug、上傳截圖都靠它。 | 改成你把分頁下載成 csv 給它，結果由你貼回表單。 |
| 可不可以執行某個指令、用某個工具 | 見下面「工具權限」。 | 工具停在那一步，告訴你它要做什麼。 |

**`.mcp.json` 的六個伺服器**

| 名稱 | 做什麼 | 要不要 |
|---|---|---|
| `playwright` | AI 的瀏覽器。開前台與後台、下注、截圖。會記住登入。 | 一定要 |
| `playwright-2`、`playwright-3`、`playwright-4` | 同時多站跑時，第二到第四站各用一個。不記住登入，每次都要重新登入。 | 同時多站才用到 |
| `playwright-mobile` | 手機大小的瀏覽器。Case 指定看手機版，或要抽測手機版時用。 | 有手機版項目才用到 |
| `chrome-devtools` | `/test-game-brand` 用的。 | `/test-checklist` 用不到 |

終端機版沒有看到這個詢問，或之前按了不要（Windows 與 Mac 相同，在工具的資料夾執行）：

```text
claude mcp reset-project-choices
```

然後再開一次 `claude --chrome`。在對話裡輸入 `/mcp` 可以看每一個是不是 connected。

**工具權限**

測試時會一直用到這幾種。每一種第一次用會問你：

| 會問的 | 工具用它做什麼 |
|---|---|
| 執行指令：`python3 scripts/…` 開頭的 | 寫設定、建立這次的資料夾、記結果、算完成度、產報告。都在工具的資料夾裡。 |
| 寫檔案：`reports/` 底下 | 計畫、筆記、要記下的結果。 |
| `playwright` 開頭的瀏覽器工具 | 開分頁、點、輸入、截圖（截圖存在 `reports/` 底下）。 |
| Claude in Chrome，網站是 `docs.google.com` 與 `drive.google.com` | 讀寫 Bug 表單、讀公版、上傳截圖。 |

- 每次詢問通常有三種選擇：只允許這一次、之後同樣的都允許、拒絕。選哪一個由你決定，工具不會替你選。
- 只選「這一次」也能用，但一次測試會用到很多次，會一直被問。
- 選「之後都允許」的指令，記在工具資料夾的 `.claude/settings.local.json`。這個檔只留在這台電腦，不會上傳。
- 測試員是在背景做的代理。它需要允許時，詢問會出現在主對話，上面寫是哪個代理在問。所以剛開始測的那幾分鐘，人要在電腦前。
- 不需要把權限模式改成略過檢查。這個工具不需要。
- 登入頁由你自己輸入。工具不會要你的密碼。

### 5. 裝好以後出問題

| 情況 | 怎麼做 |
|---|---|
| 工具說看不到瀏覽器視窗、沒有瀏覽器工具 | 執行 `python3 scripts/check_setup.py --fix`，關掉 Claude Code 再開。 |
| 說找不到瀏覽器 | 再執行一次 W9／M10 那一行。工具更新以後偶爾要重裝。 |
| 輸入 `/test-checklist` 沒有這個指令 | 確認開的是最上層資料夾，而且工具是最新的：執行 `python3 scripts/check_version.py`。 |
| 工具說派不出測試員（沒有 `checklist-site-tester`） | 關掉 Claude Code 再開。 |
| 工具說有新的版本 | 回答「先更新」，它更新好會請你關掉 Claude Code 再開一次，再輸入同一個指令。回答「用現在的版本」就直接開始測。 |
| 工具說有新的版本，但不能直接更新 | 這台電腦的工具被改過。請維護工具的人處理，或先用現在的版本測。 |
| 工具說查不到是不是最新的版本 | 多半是連不上 GitHub。它會照樣開始測。 |
| Chrome 連不上 | 確認擴充功能登入的 Claude 帳號跟 Claude Code 是同一個。Chrome 整個關掉再開。終端機版輸入 `/chrome`，選 Reconnect extension。 |

---

## 二、對話流程

### 怎麼開始

在工具的資料夾開 Claude Code，輸入：

```text
/test-checklist
```

### 開始前準備好

- 這間遊戲商的 Bug 表單連結。只要這一樣。
- 每一站前台會員、後台、第二個會員的密碼：你自己登入用。
- 測試帳號的餘額要夠下注。不夠的投注額它不會下，會列出來。

兩個限制：

- 前台、後台的主機名要有測試環境的標記：`dev`、`stage`、`stg`、`test`、`uat`、`qa`（後面可以接數字），用「.」或「-」跟其他字分開。例如 `dev-demo.example.com` 可以，`demo.example.com` 會被擋下。這個工具只用在測試環境。
- 兩站的主機名不能相同。

### 工具只問一樣

輸入 `/test-checklist` 以後，它只問：**這間遊戲商的 Bug 表單連結**。指令後面直接貼連結也可以，就不會問。這台電腦的工具不是最新的版本時，它會多問一句：要先更新，還是用現在的版本測。它不會先檢查安裝、不會翻以前的測試，也不會報告這台電腦缺什麼。

其他的它自己查、自己決定，開始時用一則訊息告訴你：

- 遊戲商名稱：看表單的檔名（檔名「甲電子 串接」，名稱就是「甲電子」）。檔名看不出來才問。
- 類型：看名稱最後的字（電子、捕魚、真人、體育、小遊戲、彩票）。
- 全測或抽測：空白表單就是新遊戲商全測；表單已經有全檢表與 Case 分頁才問。
- 要跑哪幾站：讀 Case 分頁。結果欄的站點是主測站，全部都測；「其他站抽測」那幾條 Case 寫的站點是抽測站，只測那一條。一律先測主測站，主測站都測完才測抽測站，所以會請你登入兩次：先登入主測站，之後再登入抽測站。
- 一站一站或同時多站：這台電腦有幾個測試用的瀏覽器就同時跑幾站，只有一個就一站一站跑。
- Bug 圖片資料夾：用這台電腦上次用的。這台電腦從來沒用過，才會跟表單連結一起問。
- 用你的 Chrome 讀寫表單：給了表單連結就是同意，不另外問。擴充功能跳出來問網站權限時，按允許。

你想指定哪一樣（例如「這次只跑甲站」「這次是回歸抽測」），開頭直接說。

**這台電腦不記得的站**：有別站的設定時，它照別站的網址推出這一站的，開起來請你登入，並註明網址是推測的；推不出來、開不對才問。新電腦一站都不記得，會問一次：

1. 前台網址。
2. 後台網址。
3. 測試帳號：主要會員、第二個會員、它們的上層代理。只要帳號，不要密碼。

只有這些帳號的後台設定可以改。沒有測試帳號就回答 `none`：這次不改任何設定，要改設定才測得到的項目列為不測。

**公版不問**：連結放在工具裡。你說這次要用別的公版，它才會問連結。

問完以後就記住了。下次同一台電腦不會再問站點。

### 接下來每一步誰做

| 步驟 | 工具做 | 你做 |
|---|---|---|
| 1 開頁面 | 在它自己的瀏覽器視窗（不是你平常的 Chrome）開好每一站的前台與後台。有第二個會員就再開一個前台分頁。然後列一張表：哪個視窗、哪個分頁、要登入什麼。你登入好以後，它在每一站先試一注最低的，到後台確認注單是這個會員的。 | 照那張表登入。帳號、密碼、驗證碼都你自己輸入。登入好了回覆它。先試的那一注下不成時，少了後台設定（例如上層代理沒有開放這間遊戲商、額度不夠）它自己改好再試，並告訴你改了什麼，不用你去改。 |
| 2 讀表單、放分頁 | 用你的 Chrome 讀這本表單與公版的清單，馬上把缺的分頁放進表單：全檢表、Case、Buglist、投注紀錄。Case 的結果是空的，遊戲商名稱換成這一間。 | 表單有隱藏的欄時，它會請你先取消隱藏。 |
| 3 先看一遍 | 每一站派一個測試員看大廳的遊戲清單、入口與會員的上層代理，十分鐘內。 | 某一站的前台少了這間遊戲商該有的類別，它會馬上告訴你。 |
| 4 排工作清單 | 自己排好每一項怎麼測，不貼給你，也不等你回覆。用一則訊息告訴你：這次跑哪幾站、各測幾款遊戲、哪些項目不測、會改哪些後台設定。 | 不用回覆。要改就直接說。 |
| 5 測試 | 每一站一個測試員：下注、讀前後台的注單與報表、改計畫列出的後台設定並改回。 | 留意它的詢問。登入失效時，它會把要重新登入的分頁列在一起請你登入。 |
| 6 複查 | 平常不做，結果寫好就算。你說「這次也要複查」，才由另一個 AI 只看截圖再判讀一次；看法不同的，測試員重看截圖更正。 | 想要就說一聲。 |
| 7 回報 | 一站回來就說：完成度、未通過幾項、沒下到的投注額、還缺什麼。 | 看一下。 |
| 8 填表 | 填全檢表與 Case 每一站的欄、投注紀錄。表單沒有的分頁從公版複製進去。 | 表單上已經有內容的格子它不蓋，會告訴你是哪幾格。 |
| 9 登記 Bug | 確定的 Bug 直接登記並附截圖。同一個問題好幾站都有，只登記一筆。 | 不用做。 |
| 10 要你決定的 | 整理成一份清單，一次問完：待人工確認的項目、不確定的 Bug、其他問題、補測的項目哪幾條要加進 Case 分頁（見下面）。每一項附哪一站、看到什麼；有截圖的附位置。 | 逐項回答。 |
| 11 收尾 | 再填一次剛確定的結果，產生報告，把檔案給你。你說要加的補測項目，加進 Case 分頁。 | 抽看報告與截圖。 |

補充：

- **你開始這次測試，就包含**：下注、改計畫列出的設定並改回、填這本表單、登記確定的 Bug。不會逐項再問，也不用再下指令。
- **整站的設定**（維護、遊戲館開關）：開始測的時候它會告訴你這次會改哪個入口的什麼，還有萬一工具停了要怎麼手動改回。不用回覆。
- **手機版的項目**：電腦版都做完以後才做。它在手機大小的瀏覽器開好前台，請你在那個視窗再登入一次。
- **手機版抽測**：手機版也要測的話，跟它說一聲。電腦版都做完以後，它每一站再抽 5 款遊戲，每一項都測，結果填全檢表的 MOBILE 欄。
- **登記的 Bug 你覺得不對**：直接從 Buglist 刪掉那一列，不用說原因。它下次讀表單時會看到，標成「測試人員刪除」，之後不再登記，報告也會列出來。那一項的結果不會跟著改，要改成通過就跟它說。
- **補測的項目**：全檢表有、Case 沒寫到的項目，它自己寫了測法去測，結果填在全檢表。
  - 它不會自己把這些項目加進 Case 分頁。測完以後它會列出來：項目名稱、測試內容、預期結果、每一站的結果，問你哪幾條要加。
  - 你說要的，它在 Case 分頁最後一條 Case 的下面各加一列：項次接著編、項目名稱、測試內容、預期結果、每一站的結果，備註寫「全檢表補測」。
  - 沒說要的不動，之後也不會再問。
  - 新增的列沒有下拉選單與格式，要的話你自己設定。加過的列它不會再改：之後結果變了，你直接改那一格。
  - 它寫的測法另外存在 `supplements.tsv`，留著參考，不用貼。

### 會被問到的地方，可以怎麼回答

| 它問 | 可以回答 |
|---|---|
| 可不可以用你的 Chrome | 「可以」。或「不可以」：它改請你把每個分頁下載成 csv，結果由你貼回表單。 |
| 有好幾次沒做完的測試，要接哪一次 | 說是哪一次。它會先說出遊戲商、站點、建立時間。 |
| 設定檔原本填的跟這次給的不同，要不要換掉 | 「換」或「不換」。 |
| 某個設定改不回去 | 它會說是哪一個設定、原本的值、現在的值。你到後台自己改回，或說不改回。說不改回的話，它會記下你的原話。 |
| 這幾項要你確認 | 每一項回答：通過、未通過、沒有這個功能、無法測試。也可以說「重測」。還沒看過的項目不能直接裁決：只能請它測，或說這次不測。 |
| 這幾個 Bug 不確定 | 每一個回答：登記、不登記。說過不登記的，它之後不會再登記。 |
| 這幾條補測的項目，哪幾條要加進 Case 分頁 | 「全部」「都不要」，或說是哪幾條。你說要的它才加；沒說要的不加，之後也不會再問。 |
| 紀錄有一行讀不出來，可以作廢嗎 | 「可以」。那一行原本記的事它會重做。 |

測試中你也可以主動說：

- 「第幾項這次不測，因為…」：它會記下你的原話，那一項列為不測。
- 「再多跑一站」：它會問那一站的資料（這台電腦記得就不問），開頁面請你登入，接著就測那一站。
- 要改測的範圍（項目、遊戲、設定、帳號）：它改完會告訴你改了什麼，不用再確認。報告會列出改過哪幾項。

### 中斷以後

接著做：

```text
/test-checklist run
```

它會先找出是哪一次測試，核對登入還在不在，把還沒改回的後台設定先改回，再接著測。做過的不會再做。

看進度：

```text
/test-checklist status
```

複驗 Bug：

```text
/test-checklist retest
```

技術說修好的 Bug，一條一條到站點上重新驗，結果寫回 Buglist。它會問：Bug 表單連結、要複驗哪些（哪幾種處理狀態，或哪幾列）、Bug 圖片資料夾。

### 結果在哪裡

- **表單**：全檢表與 Case 每一站的欄、投注紀錄、Buglist。
- **報告**：`reports/checklist-<年月日>-<時分>-<站點>/summary-<遊戲商>.md`。好幾站時另有一份 `reports/checklist-<年月日>-<時分>-全部站點.md`。
- **截圖**：報告同一個資料夾的 `evidence/`。只有有問題的畫面。
- `reports/` 只留在這台電腦，不會上傳到 GitHub。

### 注意事項

- **只用在測試環境。** 主機名沒有測試標記的站會被擋下。
- **下注由 AI 自己做。** 你開始這次測試以後直接下，不逐注請示。
- **投注額**：每款遊戲先下最低的，再下幾種這間遊戲商別款遊戲還沒下過的。合起來每一種都會下過，包含最高的。等於或超過餘額的不下，它會告訴你是哪幾種。絕不按「全押／all-in」。
- **後台設定只改計畫列出的。** 測完會改回，改之前與改回後的值都會記下。報告會列出還沒改回的。
- **工具中途停掉時**，後台可能留著沒改回的設定。再開 Claude Code 輸入 `/test-checklist run` 或 `status`，它會列出來並先改回。
- **每一項通不通過、金額對不對，都是 AI 看畫面判定、自己算的。** 程式沒有另外核對。只有未通過的附截圖，請抽看；通過的看報告寫的數字。報告裡「判定沒有這個功能的」那一段請看一次。
- 維護、關閉遊戲館會影響同站的其他人。測試期間，其他人不要改同一間遊戲商的設定。
- 測試期間，不要用同一個測試帳號另外開遊戲：會把測試中的那一個踢掉。
- 工具的瀏覽器視窗在測的時候不要去動它，也不要關。要看後台，用你自己的瀏覽器開：測試視窗切到別的分頁時，遊戲會變慢。工具會自己切回遊戲分頁。
- 同一次測試，同一時間只在一個對話裡做。

---

## 三、還沒實機確認的

- Mac：整節都沒有在 Mac 上執行過。走不通的地方請回報。
- 第一次開啟時的詢問畫面（信任資料夾、MCP 伺服器、工具權限）：照官方文件寫，實際的字可能不同。
- 照「AI 看畫面判定」的做法，還沒有在測試站與表單上從頭到尾跑過一次。
