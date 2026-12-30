#!/usr/bin/env bash
# secret-scan.sh — 進版前敏感內容/檔案掃描。命中即 exit 1 擋下 commit（由 hooks/pre-commit 呼叫）。
#   scripts/secret-scan.sh            預設：掃這次要提交的檔案，讀暫存的內容
#   scripts/secret-scan.sh --all      全庫體檢：掃所有追蹤檔，讀工作目錄裡的內容（還沒 add 的改動也會掃到）
# 抓：本機路徑(/home、/mnt/c/Users、C:\Users)、密碼/token/金鑰關鍵字、私鑰、
#     JWT/雲端金鑰格式、URL 內含帳密、Google 試算表與雲端資料夾的連結或編號，
#     以及誤加的敏感檔類型(截圖/reports/.mcp.json/.env/brands 參數…)、填了值的 .env.example、
#     不是 UTF-8 的檔案（看不到內容，等於沒掃）、內容或檔名有本機詞表裡的詞。
# 例外只有一個：scripts/checklist/default-templates.env（公版的預設值）可以進版，路徑要一字不差。
#     裡面 TEMPLATE_BOOK、TEMPLATE_CASES、TEMPLATE_BUGLIST 三個鍵等號後面的試算表連結不擋；
#     這個檔其他的內容照樣掃，別的檔案裡的試算表連結照樣擋。
# 站點/帳號硬編這種「值本身合法、只是不該出現在通用工具」的情況 pattern 難通用偵測，
# 靠 /git-commit skill 提示 + 人工 review 補；本腳本專抓可穩定 pattern 化的類型。
set -u

mode="${1:-staged}"
self="scripts/secret-scan.sh"
defaults="scripts/checklist/default-templates.env"   # 公版的預設值：唯一可以進版的 .env 檔，見 (1) 與 (2)
fail=0
report() { printf '  ✗ [%s] %s\n' "$1" "$2"; fail=1; }
stop() { echo "❌ secret-scan：$1"; exit 1; }
case "$mode" in staged|--all) ;; *) stop "不認得 $mode；用法：bash $self [--all]" ;; esac
# 下面的路徑都從最上層的資料夾算起；在別的資料夾執行時，詞表與檔案都會讀不到
top="$(git rev-parse --show-toplevel)" && cd "$top" || stop "找不到 git 的資料夾，沒有檢查"

# 整個檔案都是 UTF-8 的文字才搜尋得到。UTF-16、Big5 的檔案對不上任何寫法，不能當成沒問題。逐個位元組比，結果跟電腦的語系無關
utf8=$'^([\x01-\x7f]|[\xc2-\xdf][\x80-\xbf]|[\xe0-\xef][\x80-\xbf][\x80-\xbf]|[\xf0-\xf4][\x80-\xbf][\x80-\xbf][\x80-\xbf])*$'
is_text() { LC_ALL=C grep -aqvE -e "$utf8" "$1"; [ $? -eq 1 ]; }

# 本機自訂敏感詞（站點/品牌/帳號等「值合法但不得入 repo」的詞）
#     詞表放 scripts/secret-scan.local-patterns（gitignored，每行一個 ERE pattern，# 開頭為註解）
#     ——詞表本身含敏感詞，絕不 commit；repo 只帶這個讀取機制。
local_patterns="scripts/secret-scan.local-patterns"
# git worktree 開的資料夾沒有自己的詞表，用主資料夾的
[ -f "$local_patterns" ] || local_patterns="$(git rev-parse --git-common-dir)/../$local_patterns"
patterns_marker="$(git rev-parse --git-dir 2>/dev/null)/secret-scan-patterns.sha"
patterns_hash=""
words=""   # 全部的詞合成一個寫法：Git 附的 grep 3.0 用 -i 找好幾個 -e 時會當掉
if [ ! -f "$local_patterns" ]; then
  echo "secret-scan: 沒有本機詞表（scripts/secret-scan.local-patterns），站點與遊戲商名稱沒有檢查"
else
  is_text "$local_patterns" || stop "$local_patterns 不是 UTF-8 的文字檔，一個詞都讀不到；另存成 UTF-8"
  # 詞表裡的 . 與 [ ] 要能對到一個中文字，搜尋時就要用 UTF-8 的語系。每種電腦有的不同，真的對得到的才用
  words_locale=""
  for _l in C.UTF-8 en_US.UTF-8 "${LC_ALL:-}" "${LANG:-}"; do
    if { printf '甲\n' | LC_ALL="$_l" grep -qE '^.$'; } 2>/dev/null; then words_locale="$_l"; break; fi
  done
  [ -n "$words_locale" ] || stop "這台電腦沒有 UTF-8 的語系，詞表裡的 . 對不到中文字"
  # 記事本存的詞表（開頭有 BOM、換行是 CRLF、最後一行沒有換行）也要讀得到，否則一個詞都對不上、掃描照樣通過
  number=0
  while IFS= read -r pat || [ -n "$pat" ]; do
    number=$((number + 1))
    pat="${pat#$'\xef\xbb\xbf'}"
    pat="${pat#"${pat%%[![:space:]]*}"}"; pat="${pat%"${pat##*[![:space:]]}"}"   # 前後多打的空白不算
    case "$pat" in ''|'#'*) continue ;; esac
    # grep 的 \b 把中文字也當成字母，「前台QX站」對不到 \bQX\b。頭尾的 \b 改成：旁邊不是英文字母、數字、底線
    case "$pat" in '\b'*) pat="(^|[^A-Za-z0-9_])${pat#??}" ;; esac
    case "$pat" in *'\b') pat="${pat%??}([^A-Za-z0-9_]|\$)" ;; esac
    LC_ALL="$words_locale" grep -E -e "$pat" /dev/null >/dev/null 2>&1
    [ $? -eq 1 ] || stop "$local_patterns 第 $number 行的寫法不對，找不到任何東西；. + * ? ( ) [ ] { } | ^ \$ 前面要加反斜線"
    words="$words${words:+|}($pat)"
  done < "$local_patterns"

  # 本機詞表或這支掃描變更 → 自動升級為全庫體檢（新的詞、新的寫法只有掃過存量才算真正生效）
  # hash 記在 .git/ 內（不入版控），全庫掃通過後才更新。
  patterns_hash="$(cat "$local_patterns" "$self" | git hash-object --stdin)"
  if [ "$mode" != "--all" ] && [ "$patterns_hash" != "$(cat "$patterns_marker" 2>/dev/null)" ]; then
    echo "secret-scan: 偵測到本機詞表或掃描方式更新 → 自動升級為全庫體檢（--all）"
    mode="--all"
  fi
fi

copy="$(mktemp)" || stop "建立不了暫存檔"
trap 'rm -f "$copy"' EXIT

# 不用 mapfile：macOS 系統 bash 3.2 沒有，跨平台用 while read 收集
# 檔名用 -z 讀：git 預設把中文檔名印成跳脫碼，檔案類型對不上、內容也讀不到，等於沒掃
if [ "$mode" = "--all" ]; then
  git ls-files -z > "$copy"
else
  # 除了刪除的都掃；改名的當成新檔，否則改名時加進去的內容掃不到
  git diff --cached --name-only --no-renames --diff-filter=d -z > "$copy"
fi || stop "git 列不出要掃的檔案，沒有檢查"
files=()
while IFS= read -r -d '' _f; do files+=("$_f"); done < "$copy"
if [ "${1:-}" = "--all" ]; then
  getcontent() { cat "./$1" 2>/dev/null || git show ":0:$1" 2>/dev/null; }  # 工作目錄裡沒有的改讀暫存的
else
  getcontent() { git show ":0:$1" 2>/dev/null; }  # 提交的是暫存的內容；工作目錄裡改乾淨了、沒有重新 add，提交出去的還是舊的
fi

if [ "${#files[@]}" -eq 0 ]; then
  echo "secret-scan: 無待掃檔案。"
  exit 0
fi

# 大小寫都算；前面可以接別的字（ADMIN_PASSWORD），名稱後面可以有引號、括號、Markdown 的記號，冒號與等號可以是全形
sign="[]\"'\`*\\\\]*[[:space:]]*(:|=|：|＝)"
keywords="(password|passwd|secret|api[ _-]?key|access[ _-]?key|token)$sign"
# 中文的名稱後面常常是說明或要填的空格，值像密碼的才算
chinese_keywords="(密碼|帳密|口令|金鑰|權杖)$sign[[:space:]\"'\`*]*[A-Za-z0-9!@#%^&]"
patterns=(
  -e '/home/[A-Za-z0-9_][A-Za-z0-9_.-]*/'
  -e '/Users/[A-Za-z0-9_][A-Za-z0-9_.-]*/'
  -e '/mnt/c/Users/[^/[:space:]]+'
  -e '[A-Za-z]:[\\/]+[Uu]sers[\\/]+[^\\/[:space:]]+'
  -e 'BEGIN [A-Z ]*PRIVATE KEY'
  -e '(^|[^A-Za-z0-9])sk-[A-Za-z0-9_-]{20,}'
  -e '(github_pat_|gh[opsur]_)[A-Za-z0-9_]{20,}'
  -e 'AIza[A-Za-z0-9_-]{35}'
  -e 'AKIA[0-9A-Z]{16}'
  -e 'eyJ[A-Za-z0-9_-]{15,}\.[A-Za-z0-9_-]{10,}'
  -e '://[^/[:space:]]+:[^/@[:space:]]+@'
  -e '(docs|drive|script)\.google\.com(/|%2[Ff])[^[:space:]]*[A-Za-z0-9_-]{25,}'
  -e '(^|[^A-Za-z0-9_-]|%2[Ff])1[A-Za-z0-9_-]{43}([^A-Za-z0-9_-]|$)'
)

# .env.example 只能有空白行、說明、沒有值的鍵。註解掉的鍵也不能有值
bom=$'(\xef\xbb\xbf)?'
allowed_in_example="^$bom[[:space:]]*(#.*|[A-Z][A-Z0-9_]*=[[:space:]]*)?\$"
commented_value="^$bom[[:space:]]*#[#[:space:]]*[A-Z][A-Z0-9_]*[[:space:]]*[:=][[:space:]]*[^[:space:]]"

# 公版的預設值裡可以進版的只有這一種：三個公版的鍵寫在行首，等號後面緊接試算表連結。掃描前把連結拿掉（到編號為止），
# 那一行剩下的字照樣掃。連結的寫法跟 scripts/checklist/config.py 收的相同；「發布到網路」的連結（d/e/…）不算
template_links="s#^$bom(TEMPLATE_BOOK|TEMPLATE_CASES|TEMPLATE_BUGLIST)=https://docs\\.google\\.com/spreadsheets/(u/[0-9]+/)?d/[A-Za-z0-9_-]{20,}#\\1\\2=#"

# 在 $copy 裡搜尋，找到的放進 hits。grep 自己出錯不等於沒找到，要說出來
search() { hits="$(grep -an "$@" "$copy")"; [ $? -le 1 ] || report "搜尋失敗" "$f（grep 出錯，沒有檢查完）"; }

# 檔名也不能有詞表裡的詞；一次找完全部的檔名
if [ -n "$words" ]; then
  f="全部的檔名"
  printf '%s\n' "${files[@]}" > "$copy"
  LC_ALL="$words_locale" search -iE -e "$words"
  if [ -n "$hits" ]; then
    while IFS= read -r line; do report "本機敏感詞" "${line#*:}（檔名）"; done <<< "$hits"
  fi
fi

for f in "${files[@]}"; do
  [ -z "$f" ] && continue

  # (1) 敏感「檔案類型/路徑」被納入版本控制；大小寫不同也一樣（.PNG、.ENV）
  kind=""; why="不入 repo"; example=""
  shopt -s nocasematch
  case "$f" in
    *.png|*.jpg|*.jpeg|*.gif|*.webp|*.bmp)     kind="影像/截圖" ;;
    reports/*)                                 kind="報告目錄" ;;
    .mcp.json)                                 kind="MCP設定"; why="含本機路徑；範本用 .mcp.json.example" ;;
    *settings.local.json)                      kind="本機設定" ;;
    .env.example|*/.env.example)               example=1 ;;   # 範本可以進版，但不能有值，見 (2)
    .env*|*/.env*)                             kind="設定檔"; why="站點設定不入 repo；範本用 .env.example" ;;
    *.env|*.pem|*.key|*.p12|*id_rsa*)          kind="憑證/金鑰檔" ;;
    brands/_schema.yaml|brands/_template.yaml) ;;
    brands/*.yaml|brands/*.yml)                kind="品牌參數"; why="brands/<brand>.yaml 不入 repo" ;;
    .venv/*|*/__pycache__/*|*.pyc)             kind="Python工件" ;;
  esac
  shopt -u nocasematch
  [ "$f" = "$defaults" ] && kind=""   # 公版的預設值可以進版；大小寫不同、放在別的資料夾的都不算
  if [ -n "$kind" ]; then report "$kind" "$f（$why）"; continue; fi

  # (2) 內容 pattern（略過掃描器自身與 hook，其內含 pattern 定義會自我誤判）
  case "$f" in "$self"|hooks/pre-commit) continue ;; esac

  if ! getcontent "$f" > "$copy"; then report "讀不到" "$f（讀不到內容，沒辦法檢查）"; continue; fi
  if ! is_text "$copy"; then report "不是 UTF-8" "$f（看不到內容，沒辦法檢查；文字檔另存成 UTF-8 再加入）"; continue; fi

  if [ "$f" = "$defaults" ]; then  # 拿掉可以進版的連結，剩下的照樣掃；行數不變
    if ! kept="$(LC_ALL=C sed -E -e "$template_links" "$copy")" || ! printf '%s\n' "$kept" > "$copy"; then
      report "搜尋失敗" "$f（sed 出錯，沒有檢查完）"; continue
    fi
  fi

  if [ -n "$example" ]; then
    LC_ALL=C search -vE -e "$allowed_in_example"
    filled="$hits"
    LC_ALL=C search -E -e "$commented_value"
    filled="$filled${filled:+${hits:+$'\n'}}$hits"
    if [ -n "$filled" ]; then
      while IFS= read -r line; do  # 只印第幾行與鍵，不印值
        key="$(printf '%s\n' "$line" | LC_ALL=C sed -nE 's/^[0-9]+:[^A-Z]*([A-Z][A-Z0-9_]*)[[:space:]]*[:=].*$/\1/p')"
        report "範本填了值" "$f:${line%%:*} $key（範本只放說明與沒有值的鍵；值填在 .env）"
      done <<< "$filled"
      continue
    fi
  fi

  LC_ALL=C search -E "${patterns[@]}"
  found="$hits"
  LC_ALL=C search -iE -e "$keywords|$chinese_keywords"
  found="$found${found:+${hits:+$'\n'}}$hits"
  if [ -n "$found" ]; then
    while IFS= read -r line; do report "內容" "$f:$line"; done <<< "$found"
  fi

  # (3) 本機自訂敏感詞
  if [ -n "$words" ]; then
    LC_ALL="$words_locale" search -iE -e "$words"
    if [ -n "$hits" ]; then
      while IFS= read -r line; do report "本機敏感詞" "$f:$line"; done <<< "$hits"
    fi
  fi
done

echo
if [ "$fail" -ne 0 ]; then
  echo "❌ secret-scan 擋下 commit：上列疑似敏感內容/檔案不應進版。"
  echo "   修正後重 commit；確認為誤判可 'git commit --no-verify' 略過（不建議）。"
  exit 1
fi
echo "✅ secret-scan 通過：沒有明顯的敏感內容。"
# 自動做的全庫體檢通過才記下 hash（下次詞表與這支掃描都沒變，就不必重複）。自己用 --all 掃的不記：讀的是工作目錄，不是要提交的內容
if [ -n "$patterns_hash" ] && [ "$mode" = "--all" ] && [ "${1:-}" != "--all" ]; then
  printf '%s' "$patterns_hash" > "$patterns_marker" 2>/dev/null || true
fi
exit 0
