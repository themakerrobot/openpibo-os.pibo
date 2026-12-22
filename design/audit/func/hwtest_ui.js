// H/W 검수 화면 — hwtest_check.py 가 부른다. good: [Run all tests] 전부 통과 · bad: 고장·[취소]
const { chromium } = require('playwright');
const fs = require('fs'), path = require('path');
const C = JSON.parse(process.argv[2]);
let bad = 0;
const ck = (id, ok, d) => { if (!ok) bad++; console.log(`${C.pre}-${id} ${ok ? 'OK' : 'FAIL'} ${String(d || '').replace(/\n/g, ' ')}`); };
(async () => {
  const b = await chromium.launch({ args: ['--no-proxy-server'] });
  const p = await b.newPage({ viewport: { width: 1366, height: 768 } });
  const errs = [], ide = [], dlg = [];
  let answer = () => true;
  p.on('pageerror', e => errs.push(e.message));
  p.on('dialog', async d => { const m = d.message(); dlg.push(m); if (/Press each of the four/.test(m)) fs.writeFileSync(path.join(C.w, 'press'), '1'); answer(m) ? await d.accept() : await d.dismiss(); });
  await p.route(u => u.port === '' && u.hostname === C.ip, r => { ide.push(new URL(r.request().url()).pathname + new URL(r.request().url()).search); r.fulfill({ status: 200, body: '' }); });
  await p.goto(`http://${C.ip}:${C.port}/`);
  const st = async () => Object.fromEntries(await p.$$eval('#test-table-body .status', l => l.map(e => [e.id.slice(7), e.className.split(' ')[1]])));
  const sum = () => p.textContent('#summary');
  const n = C.brain ? 5 : 8;
  await p.waitForFunction(() => document.getElementById('info-os').textContent !== 'Loading...');
  if (C.mode === 'good') {
    ck('10', (await p.textContent('#info-os')) === 'piBo_TEST_v1' && (await p.$$('#test-table-body tr')).length === n, `기기 정보 · 시험 ${n}줄`);
    ck('11', (await p.getAttribute('#hw_home', 'href')) === `http://${C.ip}/`, '[Home] 은 대문으로');
    // 시험하는 동안 다른 버튼이 잠기는지
    await p.click('#btn-run-all');
    await p.waitForTimeout(600);
    ck('12', await p.$$eval('.toolbar button, #test-table-body button', l => l.every(x => x.disabled)), '시험하는 동안 버튼이 모두 잠김');
    await p.waitForFunction(() => /OVERALL/.test(document.getElementById('summary').textContent), null, { timeout: 150000 });
    await p.waitForFunction(() => !document.getElementById('btn-run-all').disabled);
    const s = await st();
    ck('13', Object.values(s).every(x => x === 'success') && /OVERALL: PASS/.test(await sum()), `[Run all tests] ${await sum()} ${JSON.stringify(s)}`);
    ck('14', await p.$eval('#camera-box img', i => i.naturalWidth > 0), '카메라 그림이 보고서에 들어감');
    const log = (await p.textContent(C.brain ? '#button-log' : '#sensor-log')).split('\n');
    ck('15', C.brain ? /All four buttons registered/.test(log.join(' ')) : log.length === 20 && log.every(x => /PIR person \| TCH touch/.test(x)), `기록 ${log.length}줄 — ${log[log.length - 1]}`);
    if (!C.brain) ck('16', (await p.inputValue('#note-battery')) === 'Battery: 76%', '배터리 값이 비고 칸에');
    await p.pdf({ path: path.join(C.w, 'r.pdf'), preferCSSPageSize: true });
    const pages = (fs.readFileSync(path.join(C.w, 'r.pdf'), 'latin1').match(/\/Type\s*\/Page[^s]/g) || []).length;
    ck('17', pages === 1, `인쇄하면 A4 ${pages}장`);
    const run = p.click('#btn-reset'); await run;
    ck('18', Object.values(await st()).every(x => x === 'ready') && !(await p.$('#camera-box img')), '[Reset results] → 모두 Not tested · 그림 지움');
    for (const w of [1366, 1024, 820, 390]) { await p.setViewportSize({ width: w, height: 768 }); const o = await p.evaluate(() => document.documentElement.scrollWidth - innerWidth); if (w >= 820 && o > 0) ck('19w' + w, false, `가로 넘침 ${o}px`); }
    ck('19', !errs.length, `pageerror ${errs.length} ${errs[0] || ''}`);
    // 떠날 때 보내는 요청 — 가로채기가 켜져 있으면 페이지와 같이 사라지므로 먼저 푼다
    await p.unrouteAll();
    const off = await p.evaluate(() => [...document.scripts].map(x => x.textContent).join('\n').match(/addEventListener\('beforeunload'[\s\S]*?\n\}\);/)[0]);
    ck('19b', (off.match(/keepalive: true/g) || []).length === 2 && /\/hwtest\?enable=off/.test(off) && /\/api\/shutdown/.test(off), '떠날 때 두 곳에 끄기 요청(keepalive) — 실제로 꺼지는지는 26');
    await p.goto('about:blank'); await p.waitForTimeout(800);
  } else {
    const cam = 'camera';
    answer = () => true;
    await p.click('#btn-camera');
    await p.waitForFunction(() => !document.getElementById('btn-camera').disabled && !/testing|ready/.test(document.getElementById('status-camera').className), null, { timeout: 40000 });
    ck('40', (await st())[cam] === 'fail' && /Error/.test(await p.inputValue('#note-camera')), `카메라를 못 열면 FAIL · ${await p.inputValue('#note-camera')}`);
    const one = async id => { await p.click('#btn-' + id); await p.waitForFunction(i => !document.getElementById('btn-' + i).disabled && !/testing|ready/.test(document.getElementById('status-' + i).className), id, { timeout: 45000 }); };
    await one('audio');
    ck('41', (await st()).audio === 'fail' && /not found/.test(await p.inputValue('#note-audio')), `소리 파일이 없으면 FAIL · ${await p.inputValue('#note-audio')}`);
    if (!C.brain) { await one('mic'); ck('42', (await st()).mic === 'fail' && /Microphone not found/.test(await p.inputValue('#note-mic')), `마이크가 없으면 FAIL · ${await p.inputValue('#note-mic')}`); }
    else { await one('button'); ck('42', (await st()).button === 'fail' && /Never pressed: B1, B2, B3, B4/.test(await p.inputValue('#note-button')), `안 누르면 FAIL · ${await p.inputValue('#note-button')}`); }
    answer = m => !/Press OK if this passed/.test(m);
    const id = C.brain ? 'lcd' : 'neopixel';
    await one(id);
    ck('43', (await st())[id] === 'fail', '하드웨어가 살아 있어도(나머지가 고장이어도 시험은 됨) 확인창 [취소] → FAIL');
    ck('44', new RegExp(`Fail 4`).test(await sum()) && !/OVERALL/.test(await sum()), await sum());
    answer = () => false;
    await p.click('#btn-halt'); await p.click('#btn-reset'); await p.click('#btn-run-all');
    ck('45', /Fail 4/.test(await sum()), '[Shut down]·[Reset]·[Run all] 에서 [취소]면 그대로');
    ck('46', !errs.length, `pageerror ${errs.length} ${errs[0] || ''}`);
  }
  await b.close();
  process.exit(bad ? 1 : 0);
})().catch(e => { console.error(e); process.exit(2); });
