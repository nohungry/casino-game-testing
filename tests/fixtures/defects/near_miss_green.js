// 合成樣本：通用批次腳本骨架（無任何站台／供應商細節）。14 條規則全部 PASS 且全部被評估到。
const PREMISE_FALSE = 'PREMISE_FALSE';          // D1：任一邊讀不到就走這個狀態，不比對
const CONTRACT_ABSENT = 'CONTRACT_ABSENT';      // D3：契約不存在與空表分開輸出
const probe_str = 'probe-ok';                   // D4：讀取管線自檢常數
const exit_gate = 'exit_gate';                  // D5：退出閘門
const coord_xcheck = 'coord_xcheck';            // D6：落點跨座標系驗算
const SPLASH_FORBIDDEN = /play|start|spin/i;    // D7
const NOTOUCH = ['settings', 'sound', 'fullscreen'];  // D8
const FLOORPROOF = 'no_change_after';           // D9
const ARITH_TOL = 0.005;                        // D11
let arith_ok = false;

const helper = (x) => x + 1;                    // D14：先宣告、後呼叫
const num = (s) => (s == null ? null : Number(String(s).replace(/[^0-9.\-]/g, '')));

async function runOne(page, item) {
  let st = await page.evaluate(() => ({ ready: true }));   // D10：指派後有取屬性
  if (st && st.ready) {
    const before = num(item.before);
    const after = num(item.after);
    if (before == null || after == null) return { status: PREMISE_FALSE };
    const winRead = num(item.win);
    arith_ok = Math.abs(after - (before - item.bet + winRead)) <= ARITH_TOL;
  }
  const nodeKey = item.el.getAttribute('data-key');         // D13：身分取自屬性，不取自序號
  return { status: arith_ok ? 'PASS' : 'FAIL', nodeKey, v: helper(1) };
}

async function closeExtras(ctx, keep) {
  for (const g of ctx.games) {                               // D12：迴圈內只准 close()
    if (g.url() !== keep) await g.close();
  }
}

// 說明文字裡提到 !== null 不算（註解與字串不掃）
const note = 'compare with !== null is banned';
function okNull(v) { return v != null; }
async function okGuarded(page) {
  let panel = await page.evaluate(() => null);
  if (!panel) return null;
  return panel.value;
}
const shotKey = 'g' + 7 + '-before.png';              // 檔名，不是節點身分
const label = 'tag' + '#' + el.id;                      // '#' 右邊是 id，不是序號
const sig = [date, time, bet, win].join('|');           // 內容簽章，不是位址
function pickByName(cand) { const nm = cand.indexOf('x') >= 0 ? 'x' : cand[0]; return nm; }
function derive(O) { O.estWin = O.afterBal - O.beforeBal + O.bet; }   // 推估欄，不是 win
