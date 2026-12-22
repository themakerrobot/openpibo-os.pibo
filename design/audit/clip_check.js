// B6 — 칸 안에서 잘리는 글자·버튼(261222). 페이지가 안 넘쳐도 overflow:hidden 칸 밖으로 나간 것은 안 보인다(코딩 '실행 중 00:12' 칩이 그랬다).
//   node design/audit/clip_check.js <미리보기 IP>     두 제품 × 앱 × 탭 × 폭 × 한/영 × 두 스타일 + 코딩은 실행 상태(준비·실행 중·끝·오류)마다
const { chromium } = require('playwright');
const H = process.argv[2];
const NAMES = { pibo: 0, pibrain: 100 };
const TABS = { tools: ['[data-menu]', '.pb-tab', 'nav button', '.menu li', '.tab-btn'], classifier: ['.pb-tab', '[data-tab]'] };
const FIND = () => {
  const out = [];
  const tag = (e) => e.tagName.toLowerCase() + (e.id ? '#' + e.id : '') + (typeof e.className === 'string' && e.className ? '.' + e.className.trim().split(/\s+/)[0] : '');
  for (const e of document.querySelectorAll('button, a, select, input, label, h1, h2, h3, b, span, p, li, td, th')) {
    if (e.closest('svg, .blocklyDiv, #blocklyDiv, .CodeMirror, .fa-solid, [aria-hidden="true"], [hidden]') || (e.closest('details:not([open])') && !e.closest('summary')) || !e.getClientRects().length) continue;
    const own = [...e.childNodes].some((n) => n.nodeType === 3 && n.textContent.trim()) || /^(BUTTON|SELECT|INPUT)$/.test(e.tagName);
    if (!own) continue;
    const s = getComputedStyle(e); if (s.visibility === 'hidden' || s.opacity === '0' || s.textOverflow === 'ellipsis') continue;
    let r = e.getBoundingClientRect(); if (r.width < 2 || r.height < 2) continue;
    if (!/^(BUTTON|SELECT|INPUT)$/.test(e.tagName)) { const g = document.createRange(); g.selectNodeContents(e); const q = g.getBoundingClientRect(); if (q.width) r = q; }
    for (let a = e.parentElement; a && a !== document.documentElement; a = a.parentElement) {
      const c = getComputedStyle(a); if (c.position === 'fixed') break;
      if (c.textOverflow === 'ellipsis') break;
      if (/auto|scroll/.test(c.overflowX)) break;
      if (c.overflowX === 'hidden') { const b = a.getBoundingClientRect(); const over = Math.round(Math.max(r.right - b.right, b.left - r.left)); if (over > 2) { out.push(`${tag(e)} '${(e.textContent || e.value || '').trim().slice(0, 24)}' ${over}px (${tag(a)})`); } break; }
    }
  }
  return [...new Set(out)];
};
(async () => {
  const b = await chromium.launch({ args: ['--no-proxy-server'] });
  const jobs = [];
  for (const prod of ['pibo', 'pibrain']) for (const lang of ['ko', 'en']) for (const w of [1366, 1024, 820, 390]) for (const dev of [0, 1]) {
    if (dev && w < 820) continue;
    for (const app of dev ? ['home', 'ide', 'tools', 'classifier', 'chat'] : ['home', 'ide', 'tools', 'classifier', 'chat', 'cards', 'play']) jobs.push({ prod, lang, w, dev, app });
  }
  const PORT = { home: [18080, '/'], ide: [18080, '/ide'], tools: [18000, '/'], classifier: [18010, '/'], chat: [18030, '/'], cards: [18060, '/'], play: [18070, '/'] };
  let bad = 0, n = 0;
  const one = async (j) => {
    const [port, path] = PORT[j.app], P = port + NAMES[j.prod];
    const ctx = await b.newContext({ viewport: { width: j.w, height: 768 } });
    await ctx.addCookies([{ name: 'pibo_lang', value: j.lang, url: 'http://' + H }, ...(j.dev ? [{ name: 'pibo_style', value: 'dev', url: 'http://' + H }] : [])]);
    if (j.app === 'ide') await ctx.addInitScript(() => { const S = { on(e, f) { (S.h[e] = S.h[e] || []).push(f); return S; }, emit() {}, off() {}, h: {}, connected: true, io: { on() {} } }; window.__S = S; Object.defineProperty(window, 'io', { get: () => () => S, set() {} }); });
    const p = await ctx.newPage();
    await p.goto(`http://${H}:${P}${path}${path === '/' && j.app !== 'home' ? '?ide=' + (18080 + NAMES[j.prod]) : ''}`); await p.waitForTimeout(1500);
    const see = async (what) => { n++; let l = await p.evaluate(FIND); if (l.length) { await p.waitForTimeout(1200); l = await p.evaluate(FIND); }   /* 탭이 미끄러져 들어오는 중이면 다 온 뒤에 다시 잰다 */ for (const x of l) { bad++; console.log(`B6 FAIL ${j.prod} ${j.app} ${what} ${j.lang} ${j.w}${j.dev ? ' 개발자' : ''}: ${x}`); } };
    await see('처음');
    if (j.app === 'ide') {
      const up = (d) => p.evaluate(async (x) => { __S.h.update.forEach((f) => f(x, () => {})); await new Promise((r) => setTimeout(r, 200)); }, d);
      if (await p.evaluate(() => document.body.dataset.stage === 'closed')) { await p.click('#v2_stage_toggle').catch(() => {}); await p.waitForTimeout(300); }
      await up({ preparing: true }); await see('준비');
      await up({ record: 'a\n'.repeat(80) }); await see('실행 중');
      await up({ record_add: '\n[exit]', exit: true, exit_code: 0 }); await see('끝');
      await up({ record: 'a\n'.repeat(80) + 'Traceback (most recent call last):\n  File "/home/pi/.tmp.py", line 3, in <module>\nNameError: name \'x\' is not defined\n' }); await up({ record_add: '\n[exit]', exit: true, exit_code: 1 }); await see('오류');
      const low = await p.evaluate(() => { const e = document.getElementById('v2_dterm') || document.getElementById('result'); return e.clientHeight ? Math.round(e.scrollHeight - e.scrollTop - e.clientHeight) : 0; });
      if (low > 2) { bad++; console.log(`B6 FAIL ${j.prod} ide 오류 ${j.lang} ${j.w}${j.dev ? ' 개발자' : ''}: 마지막 줄이 ${low}px 가려짐`); }
    } else {
      const btn = await p.evaluate(() => { const l = [...document.querySelectorAll('[role="tab"], nav button, nav li, .pb-nav a, .pb-seg button, .kids-home button, .kids-pick')].filter((e) => e.getClientRects().length && !e.closest('header .pb-header__actions')); l.forEach((e, i) => e.setAttribute('data-b6', i)); return l.length; });
      for (let i = 0; i < Math.min(btn, 10); i++) { const h = await p.$(`[data-b6="${i}"]`); if (!h || !(await h.isVisible())) continue; await h.click({ timeout: 1500 }).catch(() => {}); await p.waitForTimeout(400); await see('탭' + (i + 1)); }
    }
    await ctx.close();
  };
  const SEL = process.argv[3]; const list = SEL ? jobs.filter((j) => SEL.split(',').includes(j.app)) : jobs;
  for (let i = 0; i < list.length; i += 4) await Promise.all(list.slice(i, i + 4).map((j) => one(j).catch((e) => { bad++; console.log('B6 FAIL', JSON.stringify(j), String(e).slice(0, 200)); })));
  await b.close();
  console.log(`B6 칸 안 잘림: 화면 ${n}개 · FAIL ${bad}`); process.exit(bad ? 1 : 0);
})();
