#!/usr/bin/env python3
"""
已知缺陷防護的可執行檢查 —— 臨時批次腳本（瀏覽器端 .js）每次重寫後、開跑前必須跑過。

由來：「在前一次修好的缺陷，換目標重寫腳本時原樣復活」。散文規則不會自己跟過去，
      清單也有盲區 —— 只有可執行的東西會。

用法：python3 scripts/known_defects_check.py [--profile run|readonly_probe] <script.js> [...]

規則共 14 條（D1–D14），逐條輸出三種判決：
  PASS           本次輸入有符合該規則前提的程式碼形狀，且沒有違規
  FAIL           違規（缺少必須出現的樣式，或出現不得出現的樣式）
  NOT_EVALUATED  本次輸入沒有符合該規則前提的程式碼形狀 —— 這不是通過，是「沒看到可評估的東西」
                 （與「我看過、沒問題」分開，避免空過的 PASS 被讀成已驗證）

退出碼：0 無 FAIL 且每個檔案至少有一條規則被評估到；
        1 任何檔案有 FAIL（不准開跑）；
        2 參數錯誤（未知 profile、缺 --profile 值、沒給檔案、讀不到檔案）；
        3 無 FAIL，但某個檔案的規則「全部」NOT_EVALUATED（等於什麼都沒檢查到，須說明原因，不得當成通過）。

profile 是「宣告這支腳本屬於哪一類」，不是放寬門檻：
  run            （預設）全套 14 條。下注用的腳本一律走這個。
  readonly_probe 只跑不依賴下注路徑的 6 條（D2／D4／D10／D12／D13／D14）。
                 它不檢查其餘 8 條，因此全 PASS 不等於通過全套，不得拿去當下注許可。

🔴 命名限制（務必讀）：每條規則都是「只認特定拼法／碼形」的文字樣式比對，不是語意分析。
   換變數名、換寫法、把物件存進名字不像的變數，規則可能看不見（各規則的已知缺口見 docs/known-defects-check.md）。
   所以：
   - 零違規不等於腳本沒有該缺陷，只代表「沒有出現這支檢查器認得的拼法」。
   - 做紅燈注入驗證時，必須用「該腳本自己的命名與碼形」去注入，用別的拼法注入得到的 FAIL 證明不了它看得見這支腳本。
   - 規則被繞過一次就補樣式並補一組必紅樣本（tests/fixtures/defects/），不要只改文字說明。
"""
import bisect
import re
import sys


# ============================================================
# 掃描前處理
# ============================================================
def strip_js(src):
    """把註解、字串／樣板字面量、regex 字面量換成等長空白 —— 只用於『禁止出現』類掃描。
    理由：散文與狀態常數裡出現某個字面樣式不是缺陷。
    『必須出現』類仍掃原始碼（狀態常數本來就在字串裡）。"""
    out = []; i = 0; n = len(src); mode = None; q = None
    while i < n:
        c = src[i]; nx = src[i + 1] if i + 1 < n else ''
        if mode is None:
            if c == '/' and nx == '/': mode = 'line'; out.append('  '); i += 2; continue
            if c == '/' and nx == '*': mode = 'block'; out.append('  '); i += 2; continue
            if c in '"\'`': mode = 'str'; q = c; out.append(' '); i += 1; continue
            if c == '/':
                j = len(out) - 1
                while j >= 0 and out[j] in ' \n': j -= 1
                prev = out[j] if j >= 0 else ''
                if prev not in ')]}' and not (prev.isalnum() or prev == '_'):
                    mode = 're'; out.append(' '); i += 1; continue
            out.append(c); i += 1; continue
        if mode == 'line':
            out.append('\n' if c == '\n' else ' ')
            if c == '\n': mode = None
            i += 1; continue
        if mode == 'block':
            if c == '*' and nx == '/': mode = None; out.append('  '); i += 2; continue
            out.append('\n' if c == '\n' else ' '); i += 1; continue
        if mode == 'str':
            if c == '\\': out.append('  '); i += 2; continue
            if c == q: mode = None
            out.append('\n' if c == '\n' else ' '); i += 1; continue
        if mode == 're':
            if c == '\\': out.append('  '); i += 2; continue
            if c == '[':
                while i < n and src[i] != ']': out.append(' '); i += 1
                out.append(' '); i += 1; continue
            if c == '/': mode = None
            out.append('\n' if c == '\n' else ' '); i += 1; continue
    return ''.join(out)


def strip_comments(src):
    """只把註解換成等長空白，字串／樣板／regex 字面量原樣保留。
    與 strip_js 的差別就是這一點：D13 的關鍵證據（`'#'` 串接、`.join('.')`）在字面量裡。"""
    out = []; i = 0; n = len(src); mode = None; q = None
    while i < n:
        c = src[i]; nx = src[i + 1] if i + 1 < n else ''
        if mode is None:
            if c == '/' and nx == '/': mode = 'line'; out.append('  '); i += 2; continue
            if c == '/' and nx == '*': mode = 'block'; out.append('  '); i += 2; continue
            if c in '"\'`': mode = 'str'; q = c; out.append(c); i += 1; continue
            out.append(c); i += 1; continue
        if mode == 'line':
            out.append('\n' if c == '\n' else ' ')
            if c == '\n': mode = None
            i += 1; continue
        if mode == 'block':
            if c == '*' and nx == '/': mode = None; out.append('  '); i += 2; continue
            out.append('\n' if c == '\n' else ' '); i += 1; continue
        if mode == 'str':
            if c == '\\': out.append(src[i:i + 2]); i += 2; continue
            if c == q: mode = None
            out.append(c); i += 1; continue
    return ''.join(out)


# ============================================================
# D10：控制流感知的「未守衛取屬性」偵測
# 監看對象＝承接「探測結果」的結構持有變數（可能為 null 的那一族）。
# 兩種守衛分開計算，因為效力不同：
#   ① 表達式守衛（同一行 V&& / V? / !V）：只保護這一次取屬性。
#   ② 控制流守衛（if/while 條件內守住 V）：保護其後的取屬性，直到 V 被重新指派。
# 迴圈回捲：body 內有重新指派 ⇒ body 內（或迴圈條件）必須有控制流守衛，
#   否則「下一圈開頭的裸取屬性」就是當機的形狀。
# ============================================================
D10_WATCH = ['st', 'st2', 'st3', 'stA', 'stB', 'stC', 'stF', 'dec', 'inc', 'row', 'panel', 'cand', 'stepper']
_ARRAYISH = re.compile(r"\.filter\(|\.map\(|^\s*\[|^\s*\{")


def _balanced(s, i, op='(', cl=')'):
    d = 0
    for j in range(i, len(s)):
        if s[j] == op: d += 1
        elif s[j] == cl:
            d -= 1
            if d == 0: return s[i + 1:j], j
    return '', len(s) - 1


def d10_hits(src):
    """回傳 (hits, skipped, evaluated)。
    evaluated＝「被指派過、且確實有被取屬性」的監看變數個數；0 代表本檔沒有這規則可看的東西。"""
    s = strip_js(src); starts = []; off = 0
    for ln in s.split('\n'): starts.append(off); off += len(ln) + 1
    lineno = lambda p: bisect.bisect_right(starts, p)
    hits = []; skipped = []; evaluated = 0
    for v in D10_WATCH:
        ex = re.escape(v)
        rhs = re.findall(r"\b(?:const|let|var)\s+" + ex + r"\s*=\s*([^;\n]*)", s)
        if rhs and all(_ARRAYISH.search(r) for r in rhs):
            skipped.append(v + '(array-typed local)'); continue
        A = [m.start() for m in re.finditer(r"(?<![\w$.])" + ex + r"\s*=(?!=)", s)]
        if not A: continue
        EG = [m.start() for m in re.finditer(r"(?<![\w$.])" + ex + r"\s*(?:&&|\?[^.]|!=\s*null|!==\s*null|==\s*null|===\s*null)", s)] \
            + [m.start() for m in re.finditer(r"(?<![\w$.])!\s*\(?\s*" + ex + r"(?![\w$.])", s)]
        CG = []; LOOPS = []
        for m in re.finditer(r"\b(?:if|while|for)\s*\(", s):
            cond, end = _balanced(s, m.end() - 1)
            gd = bool(re.search(r"(?<![\w$.])" + ex + r"\s*(?:&&|!=\s*null|!==\s*null|==\s*null|===\s*null|\))", cond)
                      or re.search(r"(?<![\w$.])!\s*\(?\s*" + ex + r"(?![\w$.])", cond))
            if gd: CG.append(end)
            if not m.group(0).startswith('if'):
                k = end + 1
                while k < len(s) and s[k] in ' \n\t': k += 1
                if k < len(s) and s[k] == '{':
                    _, be = _balanced(s, k, '{', '}'); LOOPS.append((k, be, gd))
        accesses = list(re.finditer(r"(?<![\w$.])" + ex + r"\.[A-Za-z_$][\w$]*", s))
        if accesses: evaluated += 1
        for m in accesses:
            p = m.start(); ls = starts[lineno(p) - 1]
            if any(ls <= g < p for g in EG): continue            # 同一行的表達式守衛
            if not any(g < p for g in EG + CG):
                hits.append((v, lineno(p), 'never_guarded')); continue
            for (b0, b1, gd) in LOOPS:
                if b0 < p < b1 and any(b0 < x < b1 for x in A) and not gd and not any(b0 < x < p for x in CG):
                    hits.append((v, lineno(p), 'loop_rebind_unguarded')); break
    seen = set(); out = []
    for h in sorted(hits, key=lambda x: x[1]):
        k = (h[0], h[1])
        if k in seen: continue
        seen.add(k); out.append(h)
    return out, skipped, evaluated


# ============================================================
# 規則表：(id, 說明, 必須出現的樣式, 不得出現的樣式[, scope])
# scope：code＝禁止類只掃可執行碼；d10/d12/d13/d14＝專用偵測；缺省＝掃原始碼
# ============================================================
CHECKS = [
    ("D1-null-equal",
     "空值『相等』錯法：兩邊都必須可讀才比對，任一邊 null 要走 PREMISE_FALSE",
     [r"PREMISE_FALSE"], []),
    ("D2-null-change",
     "空值『變化』錯法：存在性檢查一律用 != null，不得用 !== null（只掃可執行碼，註解／字串不算）",
     [], [r"!==\s*null"], "code"),
    ("D3-empty-vs-unreadable",
     "空表(n=0) 與 契約不存在(n=?) 必須分開，不得共用同一個輸出",
     [r"n=\?|UNREADABLE|CONTRACT_ABSENT|EMPTY_.*LEGAL"], []),
    ("D4-serialize-selfcheck",
     "讀取管線自檢：字串常數 + 物件常數，且早於任何契約判斷",
     [r"probe_str|PIPE_OK|pipeline_verdict"], []),
    ("D5-exit-gate",
     "退出閘門：權威列取得 or HOLD，不得默默關分頁",
     [r"exit_gate|HOLD_NO_AUTH_ROW|auth_row_obtained"], []),
    ("D6-coord-xcheck",
     "落點跨座標系驗算：用引擎自身反向映射，不得用我方公式反推",
     [r"coord_xcheck|activePointer|mapPositionToPoint"], []),
    ("D7-splash-forbidden",
     "過場候選名不得含 SPIN 鈕名家族 (play/start/spin)",
     [r"SPLASH_FORBIDDEN|play\|start\|spin"], []),
    ("D8-no-touch",
     "設定/音效/全螢幕零觸碰，且白名單在點擊函式內、不靠呼叫端自律",
     [r"NOTOUCH|no_touch|noTouch"], []),
    ("D9-floor-by-behaviour",
     "觸底用行為證明(值不再變/可逆反證)，不得照字面信任 disable 名字",
     [r"FLOORPROOF|no_change_after|reversib|可逆"], []),
    ("D10-guarded-property",
     "對可能為 null 的結構持有變數不得未守衛取屬性（控制流感知＋迴圈回捲）",
     [], [], "d10"),
    # D11：收值路徑的兩條硬性規則。擋不下來的版本長得跟擋得下來的一模一樣，所以要機械檢查。
    # ban 樣式的識別字刻意允許：任意成員存取前綴（`O.`）、snake_case 與 camelCase 兩種拼法、識別字後綴。
    ("D11-arith-only-valuation",
     "算術收斂(±0.005)是唯一收值條件，且一律不得由餘額差反推 win",
     [r"0\.005", r"arith_ok|arith_err|converged"],
     [r"\bwin\s*=\s*[^;\n]*(?:delta|(?:[A-Za-z_$][\w$]*\.)*[\w$]*[Bb]al(?:ance)?_?[Aa]fter[\w$]*\s*-\s*(?:[A-Za-z_$][\w$]*\.)*[\w$]*[Bb]al(?:ance)?_?[Bb]efore[\w$]*)",
      r"\bwin_?[Aa]uth\s*=\s*[^;\n]*(?:delta|(?:[A-Za-z_$][\w$]*\.)*[\w$]*[Bb]al(?:ance)?_?[Aa]fter[\w$]*\s*-\s*(?:[A-Za-z_$][\w$]*\.)*[\w$]*[Bb]al(?:ance)?_?[Bb]efore[\w$]*)"], "code"),
]

CHECKS.append((
    "D12-pages-iteration",
    "ctx.pages() 迭代內只准 url()/close()，禁止任何『進入頁面』的呼叫",
    [], [], "d12"))


# ============================================================
# D13：位置序號／走訪序號／index path 不得當身分
#   同一缺陷會在重寫時復活：用「第幾個」當身分，樹多一個節點整組位移，要嘛自己誤報，
#   要嘛把控制項誤判成消失（零下注、覆蓋率被吃掉）。
# ban-only（不要求任何字串必須出現）。掃「去註解、保留字串」的原始碼。
# 殘留缺口：(a) 身分變數取名完全不像身分（`q`、`tmp2`）R1 看不到；
#   (b) 位址先寫進物件欄位、隔遠再取用，R2 的 400 字元視窗跨不到；
#   (c) 「拿第 N 個 live 元素」這種隱性序號不在定義域內（由「唯一性要求 n===1」負責）。
# ============================================================
D13_IDENT_LHS = re.compile(
    r"(?:^|[^\w$.])(?:const|let|var)\s+([A-Za-z_$][\w$]*)\s*=\s*([^;\n]+)"
    r"|(?:^|[^\w$.])([A-Za-z_$][\w$]*(?:\.[A-Za-z_$][\w$]*)+)\s*=(?!=)\s*([^;\n]+)", re.I)
# camelCase 尾綴（decIdentity）另有一個分支：前後都是字母時，`[._]` 邊界的分支看不到。
D13_IDENT_NAME = re.compile(
    r"(?:^|[._])(?:identity|ident|idkey|nodeid|objid|key|sig|signature|fingerprint|"
    r"handle|anchor|locator|selector|addr|address|targetkey|target_key|node_key|nodekey)(?:$|[._])"
    r"|^(?:id|path|cpath|ipath)$|(?:_id|_path|_key|_sig)$|(?:Id|Path|Key|Sig)$"
    r"|[a-z0-9](?:Identity|Ident|Handle|Anchor|Locator|Selector|Addr|Address|"
    r"Fingerprint|Signature|NodeId|ObjId|IdKey)$", re.I)
D13_INDEXISH = re.compile(
    r"\bindexOf\s*\(|\bidx\b|\bindex\b|\bordinal\b|\bord\b|\bnth\b|childIndex|"
    r"\bposition\b|"
    # 只有「把序號陣列黏成字串」才算；把欄位值黏成內容簽章不算 —— join 前 40 字內必須出現序號字義。
    r"(?:idx|index|ord|child|path)[^;\n]{0,40}?\.join\s*\(\s*['\"][.>|/#-]['\"]\s*\)|"
    r"['\"]#['\"]\s*\+|\+\s*['\"]#['\"]", re.I)
# 明示排除：含副檔名字面量的 RHS 是檔名，不是節點身分。
D13_FILEISH = re.compile(r"\.(?:png|jpe?g|json|txt|csv|tsv|html?)\b", re.I)


def _rhs_head(rhs):
    """只取第一個宣告子句的右手邊（深度 0 的逗號為界）—— 否則 `A='x', B=idx` 會被當成 A 來自 idx。"""
    d = 0; q = None
    for i, c in enumerate(rhs):
        if q is not None:
            if c == '\\': continue
            if c == q: q = None
            continue
        if c in '"\'`': q = c; continue
        if c in '([{': d += 1
        elif c in ')]}': d -= 1
        elif c == ',' and d <= 0: return rhs[:i]
    return rhs


# R3：名字本身就把「身分」與「序號」黏在一起（含底線寫法）
D13_FUSED_NAME = re.compile(
    r"\b(?:idxpath|indexpath|pathidx|pathindex|ordkey|keyord|nameord|name_ord|"
    r"poskey|idpath|id_path|idx_key|index_key|ord_id|seqkey|seq_key|"
    r"idx_path|index_path|path_idx|path_index|ord_key|key_ord|pos_key|"
    r"node_path|child_path|node_index|node_idx|child_ord|child_index)\b", re.I)


def d13_hits(src):
    """回傳 [(rule, lineno, evidence)]。ban-only。"""
    s = strip_comments(src)
    lineno = lambda p: s[:p].count("\n") + 1
    hits = []
    # R1：身分字義的左手邊 ← 序號字義的右手邊
    for m in D13_IDENT_LHS.finditer(s):
        lhs = m.group(1) or m.group(3)
        rhs = m.group(2) or m.group(4)
        if lhs is None or rhs is None: continue
        tail = lhs.split('.')[-1]
        if not (D13_IDENT_NAME.search(tail) or D13_FUSED_NAME.search(tail)): continue
        rhs = _rhs_head(rhs)
        if D13_FILEISH.search(rhs): continue          # 檔名，不是節點身分
        mi = D13_INDEXISH.search(rhs)
        if mi is None: continue
        hits.append(("R1_identity_from_ordinal", lineno(m.start()),
                     (lhs + " = " + rhs.strip())[:70]))
    # R2：用「切開來的位址字串」逐段索引 children ⇒ 位址當身分
    for m in re.finditer(r"\.children\s*\[\s*\+?\s*([A-Za-z_$][\w$]*)\s*\]", s):
        v = m.group(1)
        win = s[max(0, m.start() - 400): m.start()]
        # 迴圈變數與 .split( 之間不限制括號（`String(a.want).split('.')` 中間就有一個 ')'）。
        if re.search(r"for\s*\([^{;]{0,200}\b" + re.escape(v)
                     + r"\b[^{;]{0,200}\.split\s*\(", win) \
           or re.search(r"(?:const|let|var)\s+" + re.escape(v)
                        + r"\s*=\s*[^;\n]*\.split\s*\(", win):
            hits.append(("R2_children_indexed_by_split_path", lineno(m.start()),
                         s[m.start():m.start() + 48].replace("\n", " ")))
    # R4：`<something> + '#' + <序號>` —— 計算成員當鍵，R1 看不到
    for m in re.finditer(r"\+\s*['\"]#['\"]\s*\+\s*([A-Za-z_$][\w$]*(?:\.[A-Za-z_$][\w$]*)*)", s):
        tail = m.group(1).split('.')[-1]
        if re.fullmatch(r"(?:ord|ordinal|idx|index|i|j|k|n|seq|pos|nth|childIndex)", tail, re.I):
            hits.append(("R4_name_hash_ordinal_key", lineno(m.start()), m.group(0)[:48]))
    # R5：同一個集合的「位置來回」—— `C.indexOf(x)` 的結果之後被拿來對同一個 C 取下標。
    #   刻意收窄成同一集合：寬版（任何 indexOf 結果被當下標）會誤擋「用名字字串存在性判斷」與
    #   「序號由同一次快照內容述詞決定」兩類合法寫法。
    #   殘留缺口：跨集合的位址轉手（`A.indexOf(x)` → `B[v]`）、位址跨過 500 字視窗再使用，仍看不到。
    for m in re.finditer(r"(?:const|let|var)\s+([A-Za-z_$][\w$]*)\s*=\s*"
                         r"([A-Za-z_$][\w$]*(?:\.[A-Za-z_$][\w$]*)*)\.indexOf\s*\(\s*([A-Za-z_$][\w$]*)\s*\)", s):
        v, coll = m.group(1), m.group(2)
        win = s[m.end(): m.end() + 500]
        if re.search(re.escape(coll) + r"\s*\[\s*\+?\s*" + re.escape(v) + r"\s*\]", win):
            hits.append(("R5_indexOf_roundtrip_same_collection", lineno(m.start()),
                         s[m.start():m.start() + 56].replace("\n", " ")))
    # R3
    for m in D13_FUSED_NAME.finditer(s):
        hits.append(("R3_fused_identity_ordinal_name", lineno(m.start()), m.group(0)))
    seen = set(); out = []
    for h in sorted(hits, key=lambda x: x[1]):
        k = (h[0], h[1])
        if k in seen: continue
        seen.add(k); out.append(h)
    return out


def d13_evaluated(src):
    """本檔是否有 D13 看得懂的構造：身分樣名字被指派、children 下標、indexOf、'#' 串接、融合名。"""
    s = strip_comments(src)
    for m in D13_IDENT_LHS.finditer(s):
        lhs = m.group(1) or m.group(3)
        if lhs is None: continue
        tail = lhs.split('.')[-1]
        if D13_IDENT_NAME.search(tail) or D13_FUSED_NAME.search(tail):
            return True
    return bool(re.search(r"\.children\s*\[|\.indexOf\s*\(|['\"]#['\"]", s) or D13_FUSED_NAME.search(s))


CHECKS.append((
    "D13-index-path-identity",
    "位置序號／走訪序號／index path 不得當身分",
    [], [], "d13"))


# ============================================================
# D14：`const f = (…) => …` 在宣告之前被呼叫 ⇒ TDZ ReferenceError。
#   同一形狀（輔助函式定義在早退路徑／下注前快照之後）一次工作階段內犯過兩次。
#   定義域：只看 `const NAME =` 形式的函式綁定（arrow／async arrow／function expression）。
#   `function NAME(){}` 宣告會 hoist，不在範圍內。
#   殘留缺口：字串或樣板字面量裡出現 `NAME(` 會被算成呼叫（保守誤報方向）。
# ============================================================
CONST_FN = re.compile(r"\bconst\s+([A-Za-z_$][\w$]*)\s*=\s*(?:async\s*)?(?:\([^)]*\)\s*=>|[A-Za-z_$][\w$]*\s*=>|function\b)")


def d14_hits(src):
    """回 (hits, skipped_names, evaluated)。
    檔案層的字面順序比對、不解析作用域：同一名字在多個回呼裡各自宣告時，檔案層先後沒有意義
    ⇒ 多次綁定的名字一律跳過並具名列出（不算 evaluated）。
    殘留缺口：名字被綁定多次、其中一處確為 TDZ 的情形，本規則看不到。"""
    code = strip_js(src)
    counts = {}
    for m in CONST_FN.finditer(code):
        counts[m.group(1)] = counts.get(m.group(1), 0) + 1
    hits, skipped = [], sorted([n for n, c in counts.items() if c > 1])
    evaluated = sum(1 for c in counts.values() if c == 1)
    for m in CONST_FN.finditer(code):
        name, decl_at = m.group(1), m.start()
        if counts[name] > 1:
            continue
        for c in re.finditer(r"(?<![.\w$])" + re.escape(name) + r"\s*\(", code):
            if c.start() < decl_at:
                hits.append((name, code[:c.start()].count("\n") + 1,
                             code[:decl_at].count("\n") + 1))
                break
    return hits, skipped, evaluated


CHECKS.append((
    "D14-tdz-call-before-const",
    "const 函式綁定不得在宣告前被呼叫（TDZ）",
    [], [], "d14"))


# ============================================================
# D12：迴圈內不得對 page 類物件呼叫「進入頁面」的方法
# ============================================================
ENTER_CALLS_SRC = r"\.(?:evaluate|evaluateHandle|goto|click|screenshot|waitForSelector|waitForFunction|type|fill|hover|press)\s*\("
ENTER_CALLS = ENTER_CALLS_SRC

# 規則 B：任何 for...of / forEach 的 body 內，對「接收者名字像 page」的東西呼叫進入頁面的方法。
#   （規則 A 只看迴圈頭字面含 pages；實際迭代的是自己取名的集合時，規則 A 結構上看不到。）
#   殘留缺口：把 page 物件存進名字完全不像 page 的變數再進入，兩條規則都看不到。
PAGE_RECV = r"(?:\bpages?\b|\.page\b)\s*(?:\[[^\]]*\]\s*)?" + ENTER_CALLS_SRC


def _loop_bodies(src):
    """回傳所有 for...of / forEach 的 body 片段與起始行號。"""
    out = []
    for m in re.finditer(r"for\s*\([^)]*\bof\b[^)]*\)|\.forEach\s*\(", src):
        body = src[m.end(): m.end() + 800]
        depth, end = 0, len(body)
        for i, ch in enumerate(body):
            if ch == "{": depth += 1
            elif ch == "}":
                depth -= 1
                if depth == 0:
                    end = i; break
        out.append((src[:m.start()].count("\n") + 1, body[:end]))
    return out


def d12_evaluated(src):
    """本檔是否有迴圈（for...of／forEach）或 pages() 呼叫可看。"""
    return bool(_loop_bodies(src) or re.search(r"\bpages\s*\(\s*\)", src))


def d12_pages_iteration(src):
    """ctx.pages() 迭代內只准 url() 選頁與 close()。回 (ok, detail)。"""
    hits = []
    for ln, seg in _loop_bodies(src):
        for _c in re.finditer(PAGE_RECV, seg):
            hits.append(ln)
    # 規則 A：迴圈頭字面含 pages
    for m in re.finditer(r"for\s*\([^)]*\bof\b[^)]*pages[^)]*\)|pages\s*\(\s*\)\s*\.forEach\s*\(", src):
        body = src[m.end(): m.end() + 800]
        depth, end = 0, len(body)
        for i, ch in enumerate(body):
            if ch == "{": depth += 1
            elif ch == "}":
                depth -= 1
                if depth == 0:
                    end = i; break
        seg = body[:end]
        for c in re.finditer(ENTER_CALLS, seg):
            hits.append(src[:m.start()].count("\n") + 1)
    return (not hits), ("行 " + ",".join(map(str, sorted(set(hits)))) if hits else "")


# ============================================================
# profile：宣告腳本類別。run 的 14 條一條都不准少。
# readonly_probe 只含「不依賴下注／落點／觸底／收值／退出路徑」的檢查。
# ============================================================
READONLY_PROBE_IDS = ["D2-null-change", "D4-serialize-selfcheck",
                      "D10-guarded-property", "D12-pages-iteration",
                      "D13-index-path-identity", "D14-tdz-call-before-const"]
PROFILES = {
    "run": None,   # None = 全套，不得改成子集
    "readonly_probe": READONLY_PROBE_IDS,
}


def _short(cid):
    return cid.split("-")[0]


def profile_note(profile):
    total = len(CHECKS)
    if PROFILES[profile] is None:
        return f"全套 {total} 條（下注許可用的就是這個）"
    sel = PROFILES[profile]
    skipped = [_short(c[0]) for c in CHECKS if c[0] not in sel]
    return (f"只跑不依賴下注路徑的 {len(sel)} 條；🔴 不檢查其餘 {len(skipped)} 條："
            + "/".join(skipped))


# 判決
PASS, FAIL, NOT_EVALUATED = "PASS", "FAIL", "NOT_EVALUATED"


def check(path, profile="run"):
    """回傳 [(rule_id, verdict, desc, detail)]，verdict ∈ PASS／FAIL／NOT_EVALUATED。"""
    with open(path, encoding="utf-8") as f:
        raw = f.read()
    return check_source(raw, profile)


def check_source(raw, profile="run"):
    sel = PROFILES[profile]
    code = strip_js(raw)          # 只含可執行碼
    has_code = bool(code.strip())
    rows = []
    for item in CHECKS:
        cid, desc, need, ban = item[0], item[1], item[2], item[3]
        if sel is not None and cid not in sel:
            continue
        scope = item[4] if len(item) > 4 else "raw"
        detail = ""
        evaluated = True
        ok = True
        if not has_code:
            # 沒有任何可執行碼：每條規則都沒有東西可看（註解／字串不算），不可當通過
            rows.append((cid, NOT_EVALUATED, desc, "無可執行碼"))
            continue
        if scope == "d13":
            hits13 = d13_hits(raw)
            ok = not hits13
            evaluated = bool(hits13) or d13_evaluated(raw)
            detail = "；".join("L%d:%s[%s]" % (ln, r, ev) for r, ln, ev in hits13[:6])
            if not evaluated: detail = "沒有身分／序號樣的構造"
        elif scope == "d12":
            ok12, det12 = d12_pages_iteration(code)
            ok, detail = ok12, det12
            evaluated = (not ok12) or d12_evaluated(code)
            if not evaluated: detail = "沒有 for...of／forEach 迴圈或 pages() 呼叫"
        elif scope == "d14":
            hits14, skip14, ev14 = d14_hits(raw)
            ok = not hits14
            evaluated = bool(hits14) or ev14 > 0
            detail = ("；".join("L%d 呼叫 %s()，但它在 L%d 才宣告" % (cl, n, dl) for n, cl, dl in hits14[:6])
                      if hits14 else ("未監看(多處綁定，檔案層順序無意義)：" + ",".join(skip14) if skip14 else ""))
            if not evaluated and not skip14: detail = "沒有 const 函式綁定"
        elif scope == "d10":
            hits, skipped, ev10 = d10_hits(raw)
            ok = not hits
            evaluated = bool(hits) or ev10 > 0
            detail = ("；".join(f"L{ln}:{v}({k})" for v, ln, k in hits[:6]) if hits
                      else ("未監看(恆非 null)：" + ",".join(skipped) if skipped else ""))
            if not evaluated and not skipped: detail = "沒有被指派且被取屬性的監看變數"
        else:
            target = code if scope == "code" else raw
            missing = [p for p in need if not re.search(p, raw)]      # 必須出現：掃原始碼
            hit_ban = [p for p in ban if re.search(p, target)]        # 禁止出現：依 scope
            ok = not missing and not hit_ban
            if missing: detail += "缺少:" + ",".join(missing)
            if hit_ban:
                for p in hit_ban:
                    for m in list(re.finditer(p, target))[:3]:
                        detail += " L%d:%s" % (target[:m.start()].count("\n") + 1, m.group(0)[:40])
            if cid == "D2-null-change":
                # ban-only：沒有任何 null 比較時，沒有東西可以違規，也沒有東西被驗證
                evaluated = (not ok) or bool(re.search(r"(?:!==?|===?)\s*null", code))
                if not evaluated: detail = "沒有任何 null 比較"
            elif cid == "D11-arith-only-valuation" and ok and not re.search(r"\bwin\w*\s*=", code):
                detail = "必須出現的兩項已找到；不得出現那半沒看到 win 的指派（該半未實際評估）"
        if not evaluated:
            rows.append((cid, NOT_EVALUATED, desc, detail))
        else:
            rows.append((cid, PASS if ok else FAIL, desc, detail))
    return rows


def exit_code(results):
    """results＝{path: rows}。任何 FAIL→1；否則任一檔案全部 NOT_EVALUATED→3；其餘 0。"""
    if any(v == FAIL for rows in results.values() for _c, v, _d, _t in rows):
        return 1
    if any(rows and all(v == NOT_EVALUATED for _c, v, _d, _t in rows) for rows in results.values()):
        return 3
    return 0


def main(argv):
    profile = "run"
    rest = []
    i = 0
    while i < len(argv):
        a = argv[i]
        if a.startswith("--profile="):
            profile = a.split("=", 1)[1]; i += 1; continue
        if a == "--profile":
            if i + 1 >= len(argv):
                print("--profile 需要值"); return 2
            profile = argv[i + 1]; i += 2; continue
        rest.append(a); i += 1
    if profile not in PROFILES:
        print("未知 profile:%s（可用：%s）" % (profile, "/".join(PROFILES))); return 2
    if not rest:
        print(__doc__); return 2

    total = len(CHECKS)
    n_in = total if PROFILES[profile] is None else len(PROFILES[profile])
    print("#" * 62)
    print(f"# profile = {profile}   （{n_in}/{total} 條在本 profile 的定義域內）")
    print(f"# {profile_note(profile)}")
    if profile != "run":
        print(f"# 🔴 本 profile 的全 PASS 不是下注許可。下注腳本必須用 --profile run。")
    print("# 🔴 規則只認特定拼法／碼形；PASS 不等於沒有該缺陷（見檔頭命名限制）。")
    print("#" * 62)

    results = {}
    for path in rest:
        print(f"\n=== {path} ===  [profile={profile}]")
        try:
            rows = check(path, profile)
        except (OSError, UnicodeDecodeError) as e:
            print(f"讀不到檔案：{e}"); return 2
        results[path] = rows
        for cid, st, desc, detail in rows:
            print(f"[{st}] {cid:26} {desc}")
            if detail: print(f"        └ {detail}")

    n_pass = sum(1 for r in results.values() for x in r if x[1] == PASS)
    n_fail = sum(1 for r in results.values() for x in r if x[1] == FAIL)
    n_ne = sum(1 for r in results.values() for x in r if x[1] == NOT_EVALUATED)
    rc = exit_code(results)
    verdict = f"profile={profile}  PASS {n_pass}／FAIL {n_fail}／NOT_EVALUATED {n_ne}"
    if rc == 1:
        print(f"\n{verdict} —— {n_fail} 項未過，不准開跑")
    elif rc == 3:
        print(f"\n{verdict} —— 🔴 某個檔案的規則全部 NOT_EVALUATED：什麼都沒檢查到，不是通過；"
              f"不准開跑，請說明為何沒有可評估的程式碼形狀")
    else:
        extra = f"（🔴 其中 {n_ne} 條未評估到，不等於通過）" if n_ne else ""
        if profile == "run":
            print(f"\n{verdict}{extra} —— 開跑許可：OK")
        else:
            print(f"\n{verdict}{extra}（僅 {profile} 定義域）—— 🔴 不是開跑許可；下注腳本請改用 --profile run")
    return rc


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
