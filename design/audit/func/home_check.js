// 대문(/) 화면 기능 검사: node home_check.js <IDE 주소 http://IP:포트> <IDE calls 파일> <가짜 openpibo 기록> <제품>
// 기기에선 IDE 가 80 이라 화면이 'http://IP/…' 로 부르는 것이 있다 → 그 주소는 이 IDE 포트로 넘긴다. 8080(booting.py)은 가짜로 답한다
const { chromium } = require('playwright');
const fs = require('fs');
const [BASE, CALLS, FAKELOG, PROD] = process.argv.slice(2);
const HOST = new URL(BASE).hostname;
const out = [];
const ck = (n, ok, d = '') => { out.push(n); console.log(`F-HOME-${PROD}-${n}\t${ok ? 'OK' : 'FAIL'}\t${String(d).replace(/\s+/g, ' ').slice(0, 400)}`); };
const sleep = (ms) => new Promise((r) => setTimeout(r, ms));
const mark = () => fs.appendFileSync(CALLS, '--mark--\n');
const since = () => fs.readFileSync(CALLS, 'utf8').split('--mark--').pop();
(async () => {
  const b = await chromium.launch({ args: ['--no-proxy-server'] });
  const ctx = await b.newContext({ viewport: { width: 1366, height: 900 }, locale: 'ko-KR' });
  const wifiPosts = []; let wifiReply = 'ok';
  await ctx.route(new RegExp(`^http://${HOST.replace(/\./g, '\\.')}(/|$)`), async (route) => {
    const u = BASE + route.request().url().slice(`http://${HOST}`.length);
    try { const r = await route.fetch({ url: u }); if (process.env.DBG && u.includes('lease')) console.log('LEASE', u.split('?')[1], await r.text()); await route.fulfill({ response: r }); } catch (e) { await route.abort(); }
  });
  await ctx.route(new RegExp(`^http://${HOST.replace(/\./g, '\\.')}:8080/`), async (route) => {
    const u = route.request().url();
    if (u.includes('/wifi_scan')) return route.fulfill({ json: [{ essid: 'pibo', signal_quality: '90', encryption: 'wpa-psk' },
      { essid: 'School', signal_quality: '60', encryption: 'wpa-eap' }, { essid: 'Cafe', signal_quality: '30', encryption: 'none' }] });
    if (u.endsWith('/wifi')) { wifiPosts.push(JSON.parse(route.request().postData() || '{}')); return route.fulfill({ json: wifiReply }); }
    return route.fulfill({ contentType: 'text/html', body: '<html><body>guide</body></html>' });
  });
  const p = await ctx.newPage();
  const errs = []; p.on('pageerror', (e) => errs.push(String(e)));
  const home = async () => { await p.goto(BASE + '/'); await p.waitForSelector('.home-app[data-app="code"]', { timeout: 15000 }); await sleep(400); };
  await home();
  const apps = await p.$$eval('.home-app', (l) => l.map((x) => x.getAttribute('data-app')));
  ck('cards', JSON.stringify(apps) === JSON.stringify(['code', 'tools', 'classifier', 'llm', 'cards', 'play', 'settings', 'guide']), apps.join(','));
  const want = { code: /:\d+\/ide$|\/ide$/, tools: /launch\.html\?svc=tools/, classifier: /launch\.html\?svc=classifier/, llm: /launch\.html\?svc=llm/,
    cards: /launch\.html\?svc=cards/, play: /launch\.html\?svc=play/, guide: /:8080\/\?lang=ko$/ };
  const starts = { tools: 'systemctl start tools.service', classifier: 'systemctl start classify.service', llm: 'chat/run_chat.py', cards: 'cards/run_cards.py', play: 'play/run_play.py' };
  for (const id of Object.keys(want)) {
    await home(); mark();
    await p.click(`.home-app[data-app="${id}"]`);
    await p.waitForURL(want[id], { timeout: 8000 }).catch(() => {});
    const url = p.url();
    let extra = '';
    if (starts[id]) { await sleep(3000); extra = since(); }
    ck(`card-${id}`, want[id].test(url) && (!starts[id] || extra.includes(starts[id])), url + (starts[id] ? ' | ' + extra.replace(/\n/g, ' ; ') : ''));
  }
  // 대기 페이지가 켠 것 끄기
  await p.goto(BASE + '/tools?enable=off');
  // ── 설정 ─────────────────────────────────────────
  await home();
  const openSet = async () => { await p.click('.home-app[data-app="settings"]'); await p.waitForSelector('#set_vol', { timeout: 5000 }); await sleep(300); };
  await openSet();
  // 설정 창은 내리지 않고 [전원 끄기]까지 보여야 한다(261222 — 한 줄로 길어 숨어 있었다)
  const vp0 = p.viewportSize();
  for (const w of [1366, 1024]) {
    await p.setViewportSize({ width: w, height: 768 }); await sleep(200);
    const m = await p.evaluate(() => { const x = document.querySelector('.home-modal__box'); return [x.scrollHeight - x.clientHeight, Math.round(document.getElementById('set_power').getBoundingClientRect().bottom), innerHeight]; });
    ck(`settings-no-scroll-${w}`, m[0] <= 1 && m[1] < m[2], m.join(','));
  }
  if (vp0) await p.setViewportSize(vp0);
  for (const th of ['light', 'dark', 'soft']) {
    await p.click(`[data-theme-pick="${th}"]`); await sleep(200);
    const r = await p.evaluate(() => [document.documentElement.getAttribute('data-theme'), document.cookie]);
    ck(`theme-${th}`, r[0] === th && r[1].includes('pibo_theme=' + th), r.join(' | '));
  }
  await p.click('[data-style-pick="dev"]'); await sleep(600);
  let st = await p.evaluate(() => [document.documentElement.getAttribute('data-style'), document.cookie]);
  ck('style-dev', st[0] === 'dev' && fs.existsSync('/home/pi/.pibo_style'), st.join(' | '));
  ck('style-dev-title', /개발 환경/.test(await p.textContent('#dh_title')) && await p.isVisible('.dh') && !(await p.isVisible('.home-wrap')), await p.textContent('#dh_title'));
  await p.click('[data-style-pick="paper"]'); await sleep(600);
  st = await p.evaluate(() => document.documentElement.getAttribute('data-style'));
  ck('style-paper', st !== 'dev' && !fs.existsSync('/home/pi/.pibo_style'), st);
  await p.$eval('#set_vol', (r) => { r.value = '50'; r.dispatchEvent(new Event('input')); r.dispatchEvent(new Event('change')); }); await sleep(600);
  ck('volume-change', (fs.existsSync('/home/pi/.pibo_volume') ? fs.readFileSync('/home/pi/.pibo_volume', 'utf8').trim() : '') === '50' && (await p.textContent('#set_vol_val')) === '50');
  fs.writeFileSync(FAKELOG, '');
  await p.click('#set_vol_test'); await sleep(4000);
  const fl = fs.readFileSync(FAKELOG, 'utf8');
  ck('volume-test', /audio\.Audio\.play/.test(fl) && /"volume": 50/.test(fl), fl.slice(-200));
  await p.selectOption('#set_voice', 'm2'); await sleep(500);
  ck('voice-change', fs.existsSync('/home/pi/.pibo_voice') && fs.readFileSync('/home/pi/.pibo_voice', 'utf8').trim() === 'm2');
  await p.keyboard.press('Escape'); await sleep(200); await openSet();
  ck('settings-reopen-shows-saved', (await p.$eval('#set_vol', (r) => r.value)) === '50' && (await p.$eval('#set_voice', (s) => s.value)) === 'm2');
  mark(); await p.click('#set_screen'); await sleep(1500);
  ck('screen-reset', since().includes('network_disp.py'), since());
  // 로봇 정보
  await p.click('#set_info'); await p.waitForSelector('#ri_list div dt', { timeout: 5000 }).catch(() => {});
  const ri = await p.textContent('#ri_list');
  ck('robot-info', /piBo_261215v1/.test(ri) && /10000000abcdef12/.test(ri) && /\d{4}-\d\d-\d\d/.test(ri), ri.slice(0, 200));
  await p.click('#ri_copy'); await sleep(500);
  const toast = await p.evaluate(() => [...document.querySelectorAll('.pb-toast')].map((x) => x.textContent).join('|'));
  ck('robot-info-copy', /복사/.test(toast), toast);
  await p.click('#ri_back'); await p.waitForSelector('#set_source');
  const src = await p.getAttribute('#set_source', 'href');
  ck('source-link', src === `https://github.com/themakerrobot/openpibo-os.${PROD}/tree/261215v1`, src);
  // 공장 초기화 · 전원 끄기 — 두 번 누르기(소켓은 가로채 기록만)
  await p.evaluate(() => { window.__emits = []; window.io = () => ({ emit: (e) => window.__emits.push(e), on() {} }); });
  await p.click('#set_restore'); await sleep(200);
  let armed = await p.evaluate(() => [document.getElementById('set_restore').getAttribute('data-armed'), document.querySelector('#set_restore small').textContent, window.__emits.length]);
  ck('restore-first-press-arms', armed[0] === '1' && armed[1].length > 10 && armed[2] === 0, armed.join(' | '));
  await p.click('#set_power'); await sleep(200);
  armed = await p.evaluate(() => [document.getElementById('set_restore').getAttribute('data-armed'), document.getElementById('set_power').getAttribute('data-armed')]);
  ck('arming-moves', armed[0] === null && armed[1] === '1', armed.join(','));
  await p.click('#set_power'); await sleep(300);
  ck('poweroff-second-press', (await p.evaluate(() => window.__emits.join(','))) === 'poweroff');
  await openSet(); await p.click('#set_restore'); await p.click('#set_restore'); await sleep(300);
  ck('restore-second-press', (await p.evaluate(() => window.__emits.join(','))) === 'poweroff,restore');
  // H/W 검수
  await openSet(); mark(); await p.click('#set_hw'); await p.waitForSelector('#home_ok'); await p.click('#home_ok');
  await p.waitForURL(/svc=hwtest/, { timeout: 8000 }).catch(() => {}); await sleep(3500);
  ck('hwtest', /svc=hwtest/.test(p.url()) && since().includes('test/test.py'), p.url() + ' | ' + since().replace(/\n/g, ' ; '));
  await p.goto(BASE + '/hwtest?enable=off');
  // ── WiFi 창 ──────────────────────────────────────
  await home(); await openSet(); await p.click('#set_wifi'); await p.waitForSelector('.home-wifi__net', { timeout: 8000 }).catch(() => {});
  const nets = await p.$$eval('.home-wifi__net b', (l) => l.map((x) => x.textContent));
  ck('wifi-scan-list', nets.join(',') === 'pibo,School,Cafe', nets.join(','));
  const pickNet = async (i) => { await p.click(`.home-wifi__list li:nth-child(${i}) .home-wifi__net`); await sleep(200); };
  const msg = () => p.textContent('#wf_msg');
  await pickNet(1); await p.fill('#wf_psk', 'short'); await p.click('#wf_go'); await sleep(200);
  ck('wifi-short-psk', /8/.test(await msg()) && wifiPosts.length === 0, await msg());
  await p.fill('#wf_psk', '!pibo0314'); await p.click('#wf_go'); await sleep(200);
  const m1 = await msg(); await p.click('#wf_go'); await sleep(800);
  ck('wifi-double-press-psk', wifiPosts.length === 1 && JSON.stringify(wifiPosts[0]) === JSON.stringify({ ssid: 'pibo', psk: '!pibo0314', identity: '', key_mgmt: 'wpa-psk' }) && /pibo/.test(m1),
     JSON.stringify(wifiPosts) + ' | ' + m1 + ' | ' + await msg());
  await pickNet(2);
  ck('wifi-eap-id-row', await p.isVisible('#wf_id'));
  await p.fill('#wf_psk', 'pw123456'); await p.click('#wf_go'); await sleep(200);
  ck('wifi-eap-needs-id', wifiPosts.length === 1 && (await msg()).length > 0, await msg());
  await p.fill('#wf_id', 'kim'); await p.fill('#wf_psk', ''); await p.click('#wf_go'); await sleep(200); await p.click('#wf_go'); await sleep(800);
  const lastEap = wifiPosts[wifiPosts.length - 1];
  ck('wifi-eap-empty-password-blocked', wifiPosts.length === 1, 'client sent ' + JSON.stringify(lastEap) + ' (booting.py treats psk="" as an OPEN network and reboots)');
  wifiPosts.length = 1;
  await pickNet(3);
  ck('wifi-open-no-psk-row', !(await p.isVisible('#wf_psk')));
  wifiReply = { result: 'fail', reason: 'wifi_err_connect' };
  await p.click('#wf_go'); await sleep(200); await p.click('#wf_go'); await sleep(800);
  ck('wifi-fail-message', JSON.stringify(wifiPosts[wifiPosts.length - 1]) === JSON.stringify({ ssid: 'Cafe', psk: '', identity: '', key_mgmt: 'none' }) &&
     (await p.getAttribute('#wf_msg', 'data-err')) !== null, await msg());
  await p.click('#wf_manual'); await p.fill('#wf_ssid', '가'.repeat(11)); await p.fill('#wf_psk', '12345678'); await p.click('#wf_go'); await sleep(200);
  ck('wifi-manual-ssid-bytes', (await p.getAttribute('#wf_msg', 'data-err')) !== null, await msg());
  // ── [기본 | 개발자] 와 개발자 대문(261223) ─────────
  await home();
  const pick = () => p.$$eval('[data-mode-pick]', (l) => l.map((x) => x.getAttribute('data-mode-pick') + x.getAttribute('aria-checked')).join());
  const dhApps = () => p.$$eval('[data-app]', (l) => l.filter((x) => x.offsetParent).map((x) => x.getAttribute('data-app')).join());
  ck('mode-shown', (await pick()) === 'papertrue,devfalse', await pick());
  await p.click('[data-mode-pick="dev"]'); await sleep(900);
  ck('mode-to-dev', (await pick()) === 'paperfalse,devtrue' && fs.existsSync('/home/pi/.pibo_style') && (await dhApps()) === 'settings,guide,code,tools,classifier,llm,cards,play', `${await pick()} ${await dhApps()}`);
  const devHome = async () => { await p.goto(BASE + '/'); await p.waitForSelector('.dh-app[data-app="code"]', { timeout: 15000 }); await sleep(700); };
  await devHome();   // 새로 열어도 그대로
  const dev = await p.evaluate(() => ({ sys: document.getElementById('dh_sys').textContent, bar: document.querySelector('.dh-bar').textContent, ex: [...document.querySelectorAll('[data-example]')].map((x) => x.getAttribute('data-example')), kid: !!document.querySelector('.dh svg'), scroll: document.querySelector('main').scrollHeight - document.querySelector('main').clientHeight }));
  ck('dev-home', /version/.test(dev.sys) && /memory/.test(dev.sys) && /^pi@/.test(dev.bar) && dev.ex.join() === 'dev_speed.py,dev_inspect.py,dev_voice.py,dev_api.py' && !dev.kid && dev.scroll <= 0, JSON.stringify(dev));
  for (const id of Object.keys(want)) {
    await devHome(); mark(); await p.click(`[data-app="${id}"]`);
    await p.waitForURL(want[id], { timeout: 8000 }).catch(() => {});
    if (starts[id]) await sleep(2500);
    ck(`dev-row-${id}`, want[id].test(p.url()) && (!starts[id] || since().includes(starts[id])), p.url());
  }
  await p.goto(BASE + '/tools?enable=off');
  for (const f of ['dev_inspect.py', 'all']) {
    await devHome(); await p.click(f === 'all' ? '#dh_ex_all' : `[data-example="${f}"]`);
    await p.waitForURL(/\/ide/, { timeout: 8000 }).catch(() => {}); await sleep(4200);
    const r = await p.evaluate(() => ({ path: document.getElementById('codepath').textContent, code: codeEditor.getValue(), py: document.querySelector('div[name=codetype] button[name=python]').classList.contains('checked'), cards: [...document.querySelectorAll('[data-file]')].filter((x) => x.offsetParent).length, url: location.search }));
    ck(`dev-example-${f}`, r.py && r.url === '' && (f === 'all' ? r.cards > 4 : r.path.endsWith('/' + f) && r.code === fs.readFileSync('/home/pi/examples/' + f, 'utf8')), JSON.stringify({ ...r, code: r.code.length }));
  }
  await devHome(); await p.click('#dh_btns [data-app="settings"]'); await p.waitForSelector('#set_vol'); await sleep(200);
  ck('dev-settings-synced', (await p.getAttribute('[data-style-pick="dev"]', 'aria-checked')) === 'true');
  await p.keyboard.press('Escape');
  const dr = await p.$$eval('#dh_recent .dh-li', (l) => l.map((x) => x.title));
  if (dr.length) { await p.click('#dh_recent .dh-li'); await p.waitForURL(/\/ide\?open=/, { timeout: 5000 }).catch(() => {}); await sleep(3000); }
  ck('dev-recent-opens', dr.length > 0 && (await p.evaluate(() => (document.getElementById('codepath') || {}).textContent)) === dr[0], dr[0]);
  await devHome(); await p.click('[data-mode-pick="paper"]'); await sleep(900);
  ck('mode-back', !fs.existsSync('/home/pi/.pibo_style') && await p.isVisible('.home-wrap') && !(await p.isVisible('.dh')) && (await dhApps()) === apps.join());
  // ── 언어 ─────────────────────────────────────────
  await home(); await p.keyboard.press('Escape');
  await p.selectOption('#language', 'en'); await sleep(500);
  const ck1 = await p.evaluate(() => document.cookie);
  const t1 = await p.textContent('.home-app[data-app="code"] b');
  ck('lang-en', /pibo_lang=en/.test(ck1) && /Cod/i.test(t1), ck1 + ' | ' + t1);
  await p.goto(BASE + '/ide'); await sleep(2500);
  const ideLang = await p.evaluate(() => [typeof lang !== 'undefined' ? lang : '?', document.getElementById('language').value]);
  ck('lang-carries-to-ide', ideLang[0] === 'en' && ideLang[1] === 'en', ideLang.join(','));
  await p.selectOption('#language', 'ko'); await sleep(500);
  await home();
  ck('lang-back-ko', /코딩/.test(await p.textContent('.home-app[data-app="code"] b')));
  // [이어서 하기]
  const rec = await p.$$eval('#recent .home-li', (l) => l.map((x) => x.title));
  if (rec.length) {
    await p.click('#recent .home-li'); await p.waitForURL(/\/ide\?open=/, { timeout: 5000 }).catch(() => {}); await sleep(3000);
    const cp = await p.evaluate(() => document.getElementById('codepath').textContent);
    ck('recent-opens-file', cp === rec[0], `${rec[0]} -> ${cp}`);
  } else ck('recent-opens-file', false, 'no recent files listed');
  ck('pageerror', errs.length === 0, errs.join(' / '));
  await b.close();
})().catch((e) => { console.log(`F-HOME-${PROD}-crash\tFAIL\t${e}`); process.exit(2); });
