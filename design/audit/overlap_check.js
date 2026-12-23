// B8 — 글자끼리 겹침(261223). 파일을 안 열고 코드를 치니 시작 화면 글자와 겹쳐 보였는데, 넘침·잘림 검사로는 안 잡혔다.
//   node design/audit/overlap_check.js <미리보기 IP> [앱,앱] [pibo|pibrain]
//   새로 연 화면에서 (1) 그대로 (2) 글자 칸·편집기에 바로 입력 (3) 보이는 단추를 하나씩 눌러 본 뒤, 같은 자리에 두 글자가 같이 보이면 FAIL.
//   앞에 불투명한 판이 있으면(대화상자 등) 겹침이 아니다. 화면 오류(pageerror)도 같이 센다
const { chromium } = require('playwright');
const [H, SEL, ONLY] = process.argv.slice(2);
const PORT = { home: [18080, '/'], ide: [18080, '/ide'], tools: [18000, '/'], classifier: [18010, '/'], chat: [18030, '/'], cards: [18060, '/'], play: [18070, '/'] };
const FIND = () => {
  const st = document.createElement('style'); st.textContent = '*{pointer-events:auto!important}'; document.head.appendChild(st);   // 눌러도 지나가는 층(시작 화면)도 보이는 것으로 센다
  const T = [], vis = (e) => { for (let a = e; a; a = a.parentElement) { const s = getComputedStyle(a); if (+s.opacity < 0.15) return false; } return getComputedStyle(e).visibility !== 'hidden'; };
  const w = document.createTreeWalker(document.body, NodeFilter.SHOW_TEXT); const g = document.createRange();
  while (w.nextNode()) {
    const n = w.currentNode, e = n.parentElement; if (!n.textContent.trim() || !e || e.closest('script,style,noscript,option,.blocklyWidgetDiv,.CodeMirror-measure') || !e.getClientRects().length) continue;
    g.selectNodeContents(n);
    for (const r of g.getClientRects()) if (r.width > 5 && r.height > 5 && r.right > 0 && r.bottom > 0 && r.left < innerWidth && r.top < innerHeight) T.push({ e, r, t: n.textContent.trim().slice(0, 22) });
  }
  for (const e of document.querySelectorAll('input:not([type=range]):not([type=checkbox]):not([type=radio]):not([type=color]):not([type=file]), textarea')) if (e.getClientRects().length && (e.value || e.placeholder)) { const r = e.getBoundingClientRect(); if (r.width > 12 && r.height > 12 && r.top < innerHeight && r.bottom > 0) T.push({ e, r: { left: r.left + 6, right: r.left + Math.min(r.width - 6, 60), top: r.top + 4, bottom: Math.min(r.bottom, r.top + 26) }, t: (e.value || e.placeholder).trim().slice(0, 22) }); }
  T.sort((a, b) => a.r.top - b.r.top);
  const solid = (e) => { if (/^(IMG|VIDEO|CANVAS)$/.test(e.tagName)) return true; const s = getComputedStyle(e), m = s.backgroundColor.match(/[\d.]+/g) || [0, 0, 0, 0]; return (m.length < 4 || +m[3] > 0.6) || /url|gradient/.test(s.backgroundImage); };
  const out = new Set();
  for (let i = 0; i < T.length; i++) for (let j = i + 1; j < T.length && T[j].r.top < T[i].r.bottom - 3; j++) {
    const A = T[i], B = T[j]; if (A.e === B.e || A.e.contains(B.e) && A.t === B.t) continue;
    const l = Math.max(A.r.left, B.r.left), r = Math.min(A.r.right, B.r.right), t = Math.max(A.r.top, B.r.top), b = Math.min(A.r.bottom, B.r.bottom); if (r - l < 4 || b - t < 5) continue;
    const S = document.elementsFromPoint((l + r) / 2, (t + b) / 2), a = S.indexOf(A.e), c = S.indexOf(B.e); if (a < 0 || c < 0) continue;
    if (S.slice(0, Math.max(a, c)).some(solid) || !vis(A.e) || !vis(B.e)) continue;
    out.add(`'${A.t}' ↔ '${B.t}'`);
  }
  st.remove(); return [...out];
};
const BTN = () => { const l = [...document.querySelectorAll('button, [role="button"], [role="tab"], a[href^="#"], summary, select')].filter((e) => { const r = e.getBoundingClientRect(); return r.width > 4 && r.height > 4 && !e.disabled && r.top < innerHeight && !e.closest('[hidden]') && !/home_bt|fullscreen_bt/.test(e.id); }); l.forEach((e, i) => e.setAttribute('data-b8', i)); return l.map((e) => e.tagName === 'SELECT' ? null : (e.id || e.textContent.trim() || e.title || e.className).toString().slice(0, 24)); };
(async () => {
  const b = await chromium.launch({ args: ['--no-proxy-server'] }); let bad = 0, n = 0; const seen = new Set();
  const open = async (j) => {
    const off = j.prod === 'pibo' ? 0 : 100, [port, path] = PORT[j.app];
    const ctx = await b.newContext({ viewport: { width: j.w, height: 768 } });
    await ctx.addCookies([{ name: 'pibo_lang', value: j.lang, url: 'http://' + H }, ...(j.dev ? [{ name: 'pibo_style', value: 'dev', url: 'http://' + H }] : [])]);
    if (j.app === 'ide') await ctx.addInitScript(() => { const S = { on(e, f) { (S.h[e] = S.h[e] || []).push(f); return S; }, emit() {}, off() {}, h: {}, connected: true, io: { on() {} } }; window.__S = S; Object.defineProperty(window, 'io', { get: () => () => S, set() {} }); });
    const p = await ctx.newPage(); p.errs = []; p.on('pageerror', (e) => p.errs.push(String(e).slice(0, 160))); p.on('dialog', (d) => d.dismiss().catch(() => {}));
    await p.goto(`http://${H}:${port + off}${path}${path === '/' && j.app !== 'home' ? '?ide=' + (18080 + off) : ''}`); await p.waitForTimeout(1100);
    return [ctx, p];
  };
  const see = async (j, p, what) => {
    n++; let l = await p.evaluate(FIND).catch(() => []); if (l.length) { await p.waitForTimeout(900); l = await p.evaluate(FIND).catch(() => []); }   // 움직이는 중이면 멈춘 뒤에 다시
    for (const x of [...l, ...p.errs.splice(0).map((e) => '화면 오류 ' + e)]) { bad++; const k = [j.prod, j.app, j.dev, x].join(); if (!seen.has(k)) { seen.add(k); console.log(`B8 FAIL ${j.prod} ${j.app} [${what}] ${j.lang} ${j.w}${j.dev ? ' 개발자' : ''}: ${x}`); } }
  };
  const run = async (j) => {
    if (j.do === 'type') {
      const [c, p] = await open(j); await see(j, p, '처음');
      const k = await p.evaluate(() => { const l = [...document.querySelectorAll('input:not([type]), input[type=text], input[type=search], input[type=number], textarea')].filter((e) => { const r = e.getBoundingClientRect(); return r.width > 12 && r.height > 8 && !e.readOnly && !e.disabled; }); l.forEach((e, i) => e.setAttribute('data-b8i', i)); return l.length; });
      for (let i = 0; i < Math.min(k, 12); i++) { const h = await p.$(`[data-b8i="${i}"]`); if (!h || !(await h.isVisible())) continue; await h.click({ timeout: 800 }).catch(() => {}); await p.keyboard.type('12 가나다 abc'); await p.waitForTimeout(150); await see(j, p, '입력' + (i + 1)); }
      if (j.app === 'ide') {
        for (const m of ['python', 'block']) {
          await p.evaluate((x) => document.querySelector('div[name=codetype] button[name=' + x + ']').click(), m); await p.waitForTimeout(400); await see(j, p, m + ' 처음');
          if (m === 'python') { await p.evaluate(() => codeEditor.focus()); await p.keyboard.type('from openpibo.oled import Oled\nprint("A")\n' + 'x = 1\n'.repeat(12)); }
          else await p.evaluate(() => { for (let i = 0; i < 4; i++) { const q = workspace.newBlock('text_print'); q.initSvg(); q.render(); q.moveBy(40, 40 + i * 70); } });
          await p.waitForTimeout(500); await p.evaluate(() => { const o = [...document.querySelectorAll('.alert-popup button')].find((e) => e.getClientRects().length); if (o) o.click(); }); await p.waitForTimeout(200); await see(j, p, m + ' 파일 없이 쓰기');
        }
      }
      await c.close(); return;
    }
    let [c, p] = await open(j); const names = await p.evaluate(BTN); await c.close();
    const todo = names.map((x, i) => [x, i]).filter((x) => x[0]).slice(0, 40).filter((_, i) => i % j.of === j.part);
    for (const [name, i] of todo) {
      [c, p] = await open(j); await p.evaluate(BTN); const u = p.url();
      await p.evaluate((x) => { const e = document.querySelector(`[data-b8="${x}"]`); if (e) e.click(); }, i).catch(() => {}); await p.waitForTimeout(450);
      if (p.url() === u) await see(j, p, '누름 ' + name.replace(/\s+/g, ' ')); await c.close();
    }
  };
  const jobs = [];
  for (const prod of ['pibo', 'pibrain']) { if (ONLY && ONLY !== prod) continue; for (const app of Object.keys(PORT)) { if (SEL && !SEL.split(',').includes(app)) continue; for (const dev of [0, 1]) { if (dev && /cards|play/.test(app)) continue;
    for (const [w, lang] of [[1366, 'ko'], [1024, 'en'], [820, 'en']]) jobs.push({ prod, app, dev, w, lang, do: 'type' });
    for (let part = 0; part < 3; part++) jobs.push({ prod, app, dev, w: dev ? 1366 : 1024, lang: 'ko', do: 'click', part, of: 3 }); } } }
  const lane = async () => { for (let j; (j = jobs.shift());) await run(j).catch((e) => { bad++; console.log('B8 FAIL', JSON.stringify(j), String(e).slice(0, 160)); }); };
  await Promise.all([lane(), lane(), lane(), lane()]);
  await b.close(); console.log(`B8 글자 겹침: 화면 ${n}개 · FAIL ${bad}`); process.exit(bad ? 1 : 0);
})();
