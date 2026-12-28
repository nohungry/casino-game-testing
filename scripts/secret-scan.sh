#!/usr/bin/env bash
# secret-scan.sh — 進版前敏感內容/檔案掃描。命中即 exit 1 擋下 commit（由 hooks/pre-commit 呼叫）。
#   scripts/secret-scan.sh            預設：掃這次要提交的檔案，讀暫存的內容
#   scripts/secret-scan.sh --all      全庫體檢：掃所有追蹤檔，讀工作目錄裡的內容（還沒 add 的改動也會掃到）
# 抓：本機路徑(/home、/mnt/c/Users、C:\Users)、密碼/token/金鑰關鍵字、私鑰、
#     JWT/雲端金鑰格式、URL 內含帳密、Google 試算表與雲端資料夾的連結或編號，
#     以及誤加的敏感檔類型(截圖/reports/.mcp.json/.env/brands 參數…)、填了值的 .env.example、
#     不是 UTF-8 的檔案（看不到內容，等於沒掃）。
# 站點/帳號硬編這種「值本身合法、只是不該出現在通用工具」的情況 pattern 難通用偵測，
# 靠 /git-commit skill 提示 + 人工 review 補；本腳本專抓可穩定 pattern 化的類型。
set -u

mode="${1:-staged}"
self="scripts/secret-scan.sh"
fail=0
report() { printf '  ✗ [%s] %s\n' "$1" "$2"; fail=1; }
stop() { echo "❌ secret-scan：$1"; exit 1; }
case "$mode" in staged|--all) ;; *) stop "不認得 $mode；用法：bash $self [--all]" ;; esac

# 整個檔案都是 UTF-8 的文字才搜尋得到。UTF-16、Big5 的檔案對不上任何寫法，不能當成沒問題。逐個位元組比，結果跟電腦的語系無關
utf8=$'^([\x01-\x7f]|[\xc2-\xdf][\x80-\xbf]|[\xe0-\xef][\x80-\xbf][\x80-\xbf]|[\xf0-\xf4][\x80-\xbf][\x80-\xbf][\x80-\xbf])*$'
is_text() { LC_ALL=C grep -aqvE -e "$utf8" "$1"; [ $? -eq 1 ]; }

# 本機自訂敏感詞（站點/品牌/帳號等「值合法但不得入 repo」的詞）
#     詞表放 scripts/secret-scan.local-patterns（gitignored，每行一個 ERE pattern，# 開頭為註解）
#     ——詞表本身含敏感詞，絕不 commit；repo 只帶這個讀取機制。
local_patterns="scripts/secret-scan.local-patterns"
patterns_marker="$(git rev-parse --git-dir 2>/dev/null)/secret-scan-patterns.sha"
patterns_hash=""
words=""   # 全部的詞合成一個寫法：Git 附的 grep 3.0 用 -i 找好幾個 -e 時會當掉
if [ -f "$local_patterns" ]; then
  is_text "$local_patterns" || stop "$local_patterns 不是 UTF-8 的文字檔，一個詞都讀不到；另存成 UTF-8"
  # 記事本存的詞表（開頭有 BOM、換行是 CRLF、最後一行沒有換行）也要讀得到，否則一個詞都對不上、掃描照樣通過
  number=0
  while IFS= read -r pat || [ -n "$pat" ]; do
    number=$((number + 1))
    pat="${pat#$'\xef\xbb\xbf'}"; pat="${pat%$'\r'}"
    case "$pat" in ''|'#'*) continue ;; esac
    grep -E -e "$pat" /dev/null >/dev/null 2>&1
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

# 不用 mapfile：macOS 系統 bash 3.2 沒有，跨平台用 while read 收集
# 檔名用 -z 讀：git 預設把中文檔名印成跳脫碼，檔案類型對不上、內容也讀不到，等於沒掃
files=()
if [ "$mode" = "--all" ]; then
  while IFS= read -r -d '' _f; do files+=("$_f"); done < <(git ls-files -z)
else
  # 除了刪除的都掃；改名的當成新檔，否則改名時加進去的內容掃不到
  while IFS= read -r -d '' _f; do files+=("$_f"); done < <(git diff --cached --name-only --no-renames --diff-filter=d -z)
fi
if [ "${1:-}" = "--all" ]; then
  getcontent() { cat "./$1" 2>/dev/null || git show ":0:$1" 2>/dev/null; }  # 工作目錄裡沒有的改讀暫存的
else
  getcontent() { git show ":0:$1" 2>/dev/null; }  # 提交的是暫存的內容；工作目錄裡改乾淨了、沒有重新 add，提交出去的還是舊的
fi

if [ "${#files[@]}" -eq 0 ]; then
  echo "secret-scan: 無待掃檔案。"
  exit 0
fi

patterns=(
  -e '/home/[A-Za-z0-9_][A-Za-z0-9_.-]*/'
  -e '/Users/[A-Za-z0-9_][A-Za-z0-9_.-]*/'
  -e '/mnt/c/Users/[^/[:space:]]+'
  -e 'C:\\Users\\[^\\[:space:]]+'
  -e '(password|passwd|secret|api[_-]?key|apikey|access[_-]?key|auth[_-]?token|client_secret)[[:space:]]*[:=]'
  -e 'BEGIN [A-Z ]*PRIVATE KEY'
  -e 'sk-[A-Za-z0-9]{20,}'
  -e 'ghp_[A-Za-z0-9]{20,}'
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

copy="$(mktemp)" || stop "建立不了暫存檔"
trap 'rm -f "$copy"' EXIT
# 在 $copy 裡搜尋，找到的放進 hits。grep 自己出錯不等於沒找到，要說出來
search() { hits="$(grep -an "$@" "$copy")"; [ $? -le 1 ] || report "搜尋失敗" "$f（grep 出錯，沒有檢查完）"; }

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
  if [ -n "$kind" ]; then report "$kind" "$f（$why）"; continue; fi

  # (2) 內容 pattern（略過掃描器自身與 hook，其內含 pattern 定義會自我誤判）
  case "$f" in "$self"|hooks/pre-commit) continue ;; esac

  if ! getcontent "$f" > "$copy"; then report "讀不到" "$f（讀不到內容，沒辦法檢查）"; continue; fi
  if ! is_text "$copy"; then report "不是 UTF-8" "$f（看不到內容，沒辦法檢查；文字檔另存成 UTF-8 再加入）"; continue; fi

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
  if [ -n "$hits" ]; then
    while IFS= read -r line; do report "內容" "$f:$line"; done <<< "$hits"
  fi

  # (3) 本機自訂敏感詞
  if [ -n "$words" ]; then
    search -iE -e "$words"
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
# 掃描通過才記下 hash（下次詞表與這支掃描都沒變，就不必重複全庫體檢）
if [ -n "$patterns_hash" ] && [ "$mode" = "--all" ]; then
  printf '%s' "$patterns_hash" > "$patterns_marker" 2>/dev/null || true
fi
exit 0
