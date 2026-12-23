// 도구 화면 기능 검사(playwright) — tools_check.py 가 서버를 띄우고 부른다. 단독: node tools_ui.js '<cfg json>'
// 모든 버튼·타일·탭을 실제로 눌러 서버(가짜 장치 기록)·화면 결과가 맞는지 본다. 한 줄에 'F-…-Un OK|FAIL 설명'
const fs = require('fs');
const path = require('path');
const { chromium } = require('playwright');
const cfg = JSON.parse(process.argv[2]);
const IP = cfg.ip;
let fails = 0;
const ck = (id, ok, detail) => { if (!ok) fails++; console.log(`${id} ${ok ? 'OK' : 'FAIL'} ${detail || ''}`); return ok; };
const sleep = (ms) => new Promise((r) => setTimeout(r, ms));
const readLog = (f, since = 0) => fs.readFileSync(f, 'utf8').split('\n').slice(since).filter(Boolean).map((l) => { try { return JSON.parse(l); } catch (e) { return {}; } });
const mark = (f) => fs.readFileSync(f, 'utf8').split('\n').filter(Boolean).length;
const bins = (f, name, since) => readLog(f, since).filter((r) => r.k === 'bin' && r.bin === name).map((r) => r.argv);
const calls = (f, fn, since) => readLog(f, since).filter((r) => r.k === 'call' && r.fn === fn).map((r) => r.a);
const setCtl = (f, kv) => { let j = {}; try { j = JSON.parse(fs.readFileSync(f, 'utf8')); } catch (e) {} Object.assign(j, kv); fs.writeFileSync(f + '.tmp', JSON.stringify(j)); fs.renameSync(f + '.tmp', f); };
const seen = (e) => e.dataset.raw || '';   // 인식 결과 칸(261222) — 화면은 크게 풀어 쓰고 받은 글자는 data-raw 에
async function until(fn, ms = 6000, step = 100) { const t0 = Date.now(); let v; while (Date.now() - t0 < ms) { try { v = await fn(); if (v) return v; } catch (e) {} await sleep(step); } return v; }

// IDE(80) 흉내: /lease · /ui_voice · /tools?enable=off · 글꼴 · 대문 — 서비스 끄기 요청도 기록한다
function ideRoutes(ctx, rec, voice) {
  return ctx.route(new RegExp(`^http://${IP.replace(/\./g, '\\.')}(:80)?/`), async (route) => {
    const u = new URL(route.request().url());
    rec.push(u.pathname + u.search);
    if (u.pathname === '/lease') return route.fulfill({ status: 200, contentType: 'application/json', body: '{"ok":true}' });
    if (u.pathname === '/ui_voice') return route.fulfill({ status: 200, contentType: 'application/json', body: JSON.stringify({ voice }) });
    if (u.pathname === '/') return route.fulfill({ status: 200, contentType: 'text/html', body: '<!doctype html><title>home</title><p id=home>HOME</p>' });
    return route.fulfill({ status: 404, body: '' });
  });
}

async function confirmDlg(page, accept = true) {
  const dlg = await page.waitForSelector('.pb-confirm', { timeout: 3000 }).catch(() => null);
  if (!dlg) return null;
  const text = await dlg.$eval('#pb_confirm_t', (e) => e.textContent);
  await dlg.$eval(accept ? '[data-c=ok]' : '[data-c=no]', (b) => b.click());
  return text;
}

// ═══════════════════ 파이보 도구 ═══════════════════
async function pibo(browser, lang) {
  const C = cfg.pibo, base = `http://${IP}:${C.port}/`, L = C.log, P = `F-TOOLS-U${lang === 'en' ? 'E' : ''}`;
  const ctx = await browser.newContext({ viewport: { width: 1366, height: 900 }, acceptDownloads: true, locale: lang === 'en' ? 'en-US' : 'ko-KR' });
  const ide = []; await ideRoutes(ctx, ide, 'm3');
  await ctx.addInitScript((lang) => {
    try { localStorage.setItem('language', lang); } catch (e) {}
    document.cookie = 'pibo_lang=' + lang + '; path=/';
    let v; Object.defineProperty(window, 'PiboMotion3D', { configurable: true, get() { return v; },
      set(x) { const m = x.mount; x.mount = function () { const r = m.apply(this, arguments); window.__v3 = r; return r; }; v = x; } });
  }, lang);
  const page = await ctx.newPage();
  const errs = []; page.on('pageerror', (e) => errs.push(String(e)));
  const dialogs = []; page.on('dialog', (d) => { dialogs.push(d.message()); d.dismiss().catch(() => {}); });
  await page.goto(base);
  const on = await until(() => page.$eval('#onoff_val', (e) => e.dataset.state === 'on'), 20000);
  ck(`${P}1`, on && (await page.evaluate(() => lang)) === lang, `[${lang}] 첫 화면 · 상태 칩 '로봇 연결됨'`);
  const T = (k, ...a) => page.evaluate(([k, a]) => t(k, ...a), [k, a]);
  const serverTable = () => page.evaluate(() => new Promise((res) => { const h = (d) => { if ('table' in d) { socket.off('disp_motion', h); res(d.table.map((f) => f.seq)); } }; socket.on('disp_motion', h); socket.emit('disp_motion'); setTimeout(() => res(null), 3000); }));

  // ── [동작] 키보드 입력 흐름 ─────────────────────────────
  await page.click('nav button[name=motion]'); await sleep(600);
  const is3d = await page.evaluate(() => !!document.querySelector('.m3card'));
  const inp = (m) => (is3d ? `.m3card[data-m="${m}"] input` : `.mdot[data-m="${m}"] input`);
  const ORDER = [5, 4, 2, 8, 3, 9, 1, 7, 0, 6];
  const lim = await page.evaluate(() => Array.from({ length: 10 }, (_, m) => [Number($(`#m${m}_range`).attr('min')), Number($(`#m${m}_range`).attr('max'))]));
  let m0 = mark(L);
  await page.click(inp(5));
  const seq = [];
  for (let i = 0; i < ORDER.length; i++) {
    const m = ORDER[i], v = Math.max(lim[m][0], Math.min(lim[m][1], 5 + i));
    await page.keyboard.type(String(v)); await page.keyboard.press('Enter');
    seq.push(await page.evaluate(() => document.activeElement.closest('[data-m]') ? Number(document.activeElement.closest('[data-m]').dataset.m) : document.activeElement.id));
  }
  const wr = () => bins(L, 'servo', m0).filter((a) => a[0] === 'write').map((a) => `${a[1]}:${a[2]}`);
  await until(() => wr().length >= ORDER.length, 6000); await sleep(200);   // servo 는 프로세스라 바쁘면 늦게 적힌다
  const w = wr();
  const wantW = ORDER.map((m, i) => `${m}:${Math.max(lim[m][0], Math.min(lim[m][1], 5 + i)) * 10}`);
  ck(`${P}2`, JSON.stringify(seq) === JSON.stringify([...ORDER.slice(1), 'add_frame_bt']) && JSON.stringify(w) === JSON.stringify(wantW),
     `Enter 마다 다음 모터(5,4,2,8,3,9,1,7,0,6 → [추가·수정]) · 서보 ${w.length}번 ${JSON.stringify(seq)}`);
  await page.keyboard.press('Enter'); await sleep(600);
  let rows = await page.$$eval('#motor_table > tbody > tr', (t) => t.length);
  const tval = await page.$eval('#m_time_val', (e) => e.value);
  ck(`${P}3`, rows === 1 && tval === '0.5', `마지막 Enter 다음 Enter = [추가·수정] → 표 1줄 · 시간 칸 0.5 로 ${rows} ${tval}`);
  await page.click(inp(4)); await page.keyboard.press('Shift+Enter');
  const back = await page.evaluate(() => Number(document.activeElement.closest('[data-m]').dataset.m));
  m0 = mark(L);
  await page.click(inp(2)); const v2 = Number(await page.$eval(inp(2), (e) => e.value));
  await page.keyboard.press('ArrowUp'); await page.keyboard.press('Shift+ArrowUp'); await sleep(500);
  const v2b = Number(await page.$eval(inp(2), (e) => e.value));
  const w2 = bins(L, 'servo', m0).filter((a) => a[0] === 'write' && a[1] === '2').map((a) => Number(a[2]) / 10);
  await page.keyboard.type('33'); await page.keyboard.press('Escape'); await sleep(200);
  const v2c = Number(await page.$eval(inp(2), (e) => e.value));
  ck(`${P}4`, back === 5 && v2b === v2 + 6 && w2.length && w2[w2.length - 1] === v2 + 6 && v2c === v2 + 6,
     `Shift+Enter 앞 모터(${back}) · ↑+1 Shift↑+5(${v2}→${v2b}, 보냄 ${w2}) · Esc 되돌림(${v2c})`);
  m0 = mark(L);
  await page.click(inp(5)); await page.keyboard.type('999'); await page.keyboard.press('Enter'); await sleep(400);
  const v5 = Number(await page.$eval(inp(5), (e) => e.value));
  const flash = await page.evaluate(() => !!document.querySelector('[data-m="5"].is-clamped'));
  const w5 = bins(L, 'servo', m0).filter((a) => a[0] === 'write' && a[1] === '5').map((a) => Number(a[2]) / 10);
  ck(`${P}5`, v5 === lim[5][1] && flash && w5[w5.length - 1] === lim[5][1], `범위 밖 999 → 끝값 ${lim[5][1]}·빨간 표시 · 서보 ${w5}`);

  m0 = mark(L);
  await page.click('#init_bt'); await sleep(500);
  const ib = bins(L, 'servo', m0).filter((a) => a[0] === 'move').map((a) => a.slice(1).join(','));
  const iv = await page.evaluate(() => [0, 1, 2, 3, 4, 5, 6, 7, 8, 9].map((m) => $(`#m${m}_value`).val()).join(','));
  ck(`${P}5b`, ib.length === 1 && ib[0] === '0,0,-800,0,0,0,0,0,800,0,1000' && iv === '0,0,-80,0,0,0,0,0,80,0', `[처음 자세] → 서보 ${ib} · 모터 칸 ${iv}`);
  // ── [동작] 표: 시간 16.1·줄 누르기·[이 줄 지우기]·두 번 눌러 지우기 ─────
  await page.fill('#m_time_val', '16.1'); await page.click('#add_frame_bt'); await sleep(600);
  await page.fill('#m_time_val', '2'); await page.click('#add_frame_bt'); await sleep(600);
  let st = await serverTable();
  const rowTexts = await page.$$eval('#motor_table > tbody > tr > td:first-child', (t) => t.map((e) => e.textContent));
  ck(`${P}6`, JSON.stringify(st) === '[0,2000,16100]' && rowTexts.length === 3, `시간 16.1 [추가·수정] → 서버 16100ms · 표 ${JSON.stringify(rowTexts)}`);
  await page.click('#motor_table > tbody > tr:nth-child(3)'); await sleep(300);
  const delVis = await page.$eval('#ms_delete', (e) => !e.hidden);
  const tv = await page.$eval('#m_time_val', (e) => e.value);
  await page.click('#ms_delete'); const dtext = await confirmDlg(page, true); await sleep(500);
  st = await serverTable();
  ck(`${P}7`, delVis && tv === '16.1' && dtext && JSON.stringify(st) === '[0,2000]', `줄 누름 → 시간 ${tv}·[이 줄 지우기] → 확인창 '${dtext}' → 서버 ${JSON.stringify(st)}`);
  await page.dblclick('#motor_table > tbody > tr:nth-child(2)'); const dt2 = await confirmDlg(page, true); await sleep(600);
  st = await serverTable();
  const uiRows = await page.$$eval('#motor_table > tbody > tr', (t) => t.length);
  ck(`${P}8`, dt2 && JSON.stringify(st) === '[0]', `줄 두 번 눌러 지우기: 확인창 '${dt2}' → 서버 표 ${JSON.stringify(st)}(기대 [0]) · 화면 표 ${uiRows}줄`);
  // 화면과 서버 표 맞추기(다음 검사를 위해)
  await page.evaluate(() => socket.emit('disp_motion')); await sleep(300);

  // ── 3D [화면에서 재생] · [실행] ───────────────────────
  if (is3d) {
    await page.evaluate(() => socket.emit('init_frame')); await sleep(200);
    for (const [t, v] of [[0, 0], [1.5, 60], [3, -60]]) {
      await page.click(inp(2)); await page.keyboard.type(String(v)); await page.keyboard.press('Enter');
      await page.fill('#m_time_val', String(t)); await page.click('#add_frame_bt'); await sleep(250);
    }
    await sleep(400);
    const ready = await until(() => page.evaluate(() => window.__v3 && window.__v3.ready()), 15000);
    const cb = await page.locator('.m3stage canvas').first().boundingBox();
    const shot = async () => (await page.screenshot({ clip: cb })).toString('base64');
    m0 = mark(L);
    await page.click('#m3_play_bt'); await sleep(250);
    const playing = await page.evaluate(() => window.__v3.playing());
    const pressed = await page.$eval('#m3_play_bt', (e) => e.getAttribute('aria-pressed'));
    const a1 = await shot(); await sleep(900); const a2 = await shot();
    const doneP = await until(() => page.evaluate(() => window.__v3.playing() === ''), 8000);
    const pressed2 = await page.$eval('#m3_play_bt', (e) => e.getAttribute('aria-pressed'));
    const noRobot = bins(L, 'servo', m0).filter((a) => a[0] === 'move').length === 0;
    ck(`${P}9`, ready && playing === 'screen' && pressed === 'true' && a1 !== a2 && doneP && pressed2 === 'false' && noRobot,
       `[화면에서 재생] 3D 움직임(그림 바뀜 ${a1 !== a2})·끝나면 단추 되돌림·로봇 명령 없음(${noRobot})`);
    await page.click('#m3_play_bt'); await sleep(200); await page.click('#m3_play_bt'); await sleep(200);
    ck(`${P}10`, (await page.evaluate(() => window.__v3.playing())) === '', '[화면에서 재생] 다시 누르면 멈춤');
    m0 = mark(L);
    await page.click('#play_frame_bt'); await sleep(300);
    const rp = await page.evaluate(() => window.__v3.playing());
    await sleep(5000);
    const mv = bins(L, 'servo', m0).filter((a) => a[0] === 'move').length;
    ck(`${P}11`, rp === 'robot' && mv === 3, `[실행] → 로봇 서보 move ${mv}번(기대 3) · 3D 도 같이 '${rp}'`);
  } else ck(`${P}9`, false, '3D 화면이 안 떴다(WebGL 없음?) — 사진 화면으로 대체됨');

  // ── 떠나기 전에 묻기 · 저장 · 예제 · 가져오기 ─────────────
  const dirty = await page.evaluate(() => window.motionDirty && window.motionFrameCount > 0);
  await page.click('[data-pb-home]'); const lt = await confirmDlg(page, false); await sleep(300);
  const stay = page.url().startsWith(base);
  await page.fill('#motion_name_val', 'ui동작'); await page.click('#add_motion_bt'); const ct = await confirmDlg(page, true); await sleep(600);
  const saved = JSON.parse(fs.readFileSync(path.join(C.home, 'mymotion.json'), 'utf8'));
  const chip = await page.$$eval('.mchip', (c) => c.map((e) => e.dataset.name));
  ck(`${P}12`, dirty && lt && stay && ct && saved['ui동작'] && chip.includes('ui동작'),
     `저장 안 한 표로 [처음 화면] → '${lt}' [취소]면 그대로(${stay}) · [저장] 확인창 '${ct}' → mymotion.json(${!!saved['ui동작']})·칩 ${JSON.stringify(chip)} · dirty=${dirty}`);
  await page.evaluate(() => socket.emit('init_frame')); await page.evaluate(() => $('#motor_table > tbody').empty());
  await page.click('.mchip[data-name="ui동작"]'); await page.click('#load_motion_bt'); await confirmDlg(page, true); await sleep(500);
  rows = await page.$$eval('#motor_table > tbody > tr', (t) => t.length);
  await page.click('#motion_samples_toggle'); await sleep(200);
  await page.click('#motion_samples a[data-motion="greeting"]'); await sleep(600);
  const grows = await page.$$eval('#motor_table > tbody > tr', (t) => t.length);
  const sampleLabel = await page.$eval('#motion_samples a[data-motion="greeting"]', (e) => e.textContent);
  ck(`${P}13`, rows === 3 && grows > 1 && sampleLabel === (lang === 'en' ? 'Hello' : '인사'), `칩 누르고 [불러오기] → 표 ${rows}줄 · 예제 '${sampleLabel}' → ${grows}줄`);
  // 예제를 불러온 뒤엔 묻지 않고 대문으로
  const okNoAsk = !(await page.evaluate(() => window.motionDirty));
  // 틀린 파일 가져오기 → 알림
  const tmpf = path.join(C.w, 'bad.json'); fs.writeFileSync(tmpf, '{"x": 1}');
  await page.setInputFiles('#v_import_motion', tmpf); await sleep(800);
  const amsg = await page.$eval('#alertMessageElement', (e) => e.textContent).catch(() => '');
  const wantMsg = (await T('file_error')) + '\n' + (await T('motion_file_invalid'));
  await page.click('#alertOkBtn').catch(() => {});
  const goodf = path.join(C.w, 'good.json'); fs.writeFileSync(goodf, JSON.stringify({ imp1: { init_def: 1, init: [0, 0, -80, 0, 0, 0, 0, 0, 80, 0], pos: [] } }));
  await page.setInputFiles('#v_import_motion', goodf); await sleep(800);
  const amsg2 = await page.$eval('#alertMessageElement', (e) => e.textContent).catch(() => '');
  await page.click('#alertOkBtn').catch(() => {});
  const chip2 = await page.$$eval('.mchip', (c) => c.map((e) => e.dataset.name));
  ck(`${P}14`, amsg === wantMsg && amsg2 === (await T('file_ok')) && chip2.includes('imp1'), `가져오기: 틀린 파일 알림 '${amsg.replace('\n', ' / ')}' · 맞는 파일 '${amsg2}' · 칩 imp1`);
  const [dl] = await Promise.all([page.waitForEvent('download', { timeout: 5000 }).catch(() => null), page.click('#export_motion_bt')]);
  ck(`${P}15`, dl && dl.suggestedFilename() === 'all.json', `[내보내기] 내려받기 ${dl && dl.suggestedFilename()}`);
  await page.fill('#motion_name_val', 'imp1'); await page.click('#delete_motion_bt'); const dd = await confirmDlg(page, true); await sleep(400);
  await page.click('#reset_motion_bt'); const dr = await confirmDlg(page, true); await sleep(400);
  const chip3 = await page.$$eval('.mchip', (c) => c.length);
  ck(`${P}16`, dd && dr && chip3 === 0 && JSON.stringify(JSON.parse(fs.readFileSync(path.join(C.home, 'mymotion.json'), 'utf8'))) === '{}', `[지우기]·[모두 지우기] 확인창 → 파일 비움`);
  await page.click('#init_frame_bt'); const dc = await confirmDlg(page, true); await sleep(300);
  ck(`${P}17`, dc && JSON.stringify(await serverTable()) === '[]' && okNoAsk, `[표 비우기] → 서버 표 []`);

  // ── [카메라] ───────────────────────────────────────
  await page.click('nav button[name=vision]'); await sleep(1500);
  const has = await until(() => page.$eval('.v-stage', (e) => e.hasAttribute('data-has')), 6000);
  const tiles = await page.$$eval('#v_tiles button.v-tile', (b) => b.map((e) => e.dataset.v));
  const exp = { camera: '', grayscale: '', canny: '', cartoon: '', sketch_rgb: '', detail: '', edgePreservingFilter: '', qr: 'hello-qr(QRCODE)',
    face: 'Female, 27, happy', face_landmark: '42cm/CC', object: 'cup(87%)', hand: 'Victory(0.91)', pose: 'left_hand_up', marker: 'id:7 20.0cm', face_id: '?' };
  await page.evaluate(() => { $('#marker_length').val(2); socket.emit('marker_length', 2); });
  const bad = [];
  for (const v of tiles) {
    await page.click(`#v_tiles button[data-v="${v}"]`);
    const got = await until(async () => { const r = await page.$eval('#v_result', seen); return r === exp[v] ? 'ok' : null; }, 4000);
    const pressedT = await page.$eval(`#v_tiles button[data-v="${v}"]`, (e) => e.getAttribute('aria-pressed'));
    if (!got || pressedT !== 'true') bad.push([v, await page.$eval('#v_result', seen)]);
    if (v === 'camera') await sleep(900);
  }
  ck(`${P}18`, has && tiles.length === 15 && !bad.length, `타일 ${tiles.length}개 눌러 결과 글자 ${bad.length ? JSON.stringify(bad) : '모두 맞음'}`);
  const lk = await page.evaluate(() => {   // 얼굴 방향 3×3 칸(261223) — 아홉 방향 모두 그 자리 칸 하나만, 두 얼굴이면 두 줄, 0cm 는 거리 없음
    const box = document.createElement('div'); document.body.appendChild(box); const bad = [];
    const go = (text) => { PiboUI.seeResult(box, { title: 'x', text, rows: false, look: (k) => t('look_' + k), far: (n) => t('look_far', n) }); return box; };
    ['TL', 'TC', 'TR', 'CL', 'CC', 'CR', 'BL', 'BC', 'BR'].forEach((k, n) => { const on = [...go('42cm/' + k).querySelectorAll('.pb-look__map i')].map((e, i) => e.className ? i : -1).filter((i) => i >= 0); if (on.join() !== String(n) || !box.textContent.includes(t('look_' + k)) || t('look_' + k) === 'look_' + k) bad.push(k); });
    const two = go('42cm/CC | 0cm/BL'), r = { bad, one: two.querySelectorAll('.pb-look__one').length, far: two.querySelectorAll('.pb-look__say span').length, odd: go('42cm/XX').querySelectorAll('.pb-look').length }; box.remove(); return r; });
  await page.click('#v_tiles button[data-v="face_landmark"]'); await until(() => page.$('#v_result .pb-look__map i.is-on'), 4000);
  const lk2 = await page.$$eval('#v_result .pb-look__map i', (e) => e.map((x) => +!!x.className).join(''));
  ck(`${P}18b`, !lk.bad.length && lk.one === 2 && lk.far === 1 && lk.odd === 0 && lk2 === '000010000', `얼굴 방향 3×3 칸 — 아홉 방향·두 얼굴·거리 0 · 실제 화면 ${lk2} ${JSON.stringify(lk)}`);
  await page.click('#v_tiles button[data-v="marker"]');
  const mlVis = await page.$eval('#marker_length', (e) => e.offsetParent !== null);
  await page.fill('#marker_length', '5'); await page.press('#marker_length', 'Enter');
  const mres = await until(async () => (await page.$eval('#v_result', seen)) === 'id:7 50.0cm', 4000);
  ck(`${P}19`, mlVis && mres, `마커일 때만 [마커 길이] 칸 · 5 Enter → 50.0cm`);
  // 탭 가림 → 보내기 멈춤
  const src0 = async () => page.$eval('#v_img', (e) => e.src);
  await page.evaluate(() => { Object.defineProperty(document, 'hidden', { configurable: true, get: () => true }); document.dispatchEvent(new Event('visibilitychange')); });
  await sleep(1500); const sA = await src0(); await sleep(2000); const sB = await src0();
  await page.evaluate(() => { Object.defineProperty(document, 'hidden', { configurable: true, get: () => false }); document.dispatchEvent(new Event('visibilitychange')); });
  await sleep(2000); const sC = await src0();
  ck(`${P}20`, sA === sB && sB !== sC, `탭이 가려지면 카메라 그림이 멈추고(${sA === sB}) 돌아오면 다시(${sB !== sC})`);
  // 얼굴 구분 패널
  setCtl(C.ctl, { person: 'A' });
  await page.click('#v_tiles button[data-v="face_id"]'); await sleep(500);
  await page.fill('#face_name', '미나'); await page.click('#face_train_bt'); await sleep(800);
  const fmsg = await page.$eval('#face_msg', (e) => e.textContent);
  const wantF = await T('face_trained', 1, '미나');
  const nres = await until(async () => (await page.$eval('#v_result', seen)) === '미나 0.00', 4000);
  await page.$eval('#face_th', (e) => { e.value = '0.6'; e.dispatchEvent(new Event('input')); e.dispatchEvent(new Event('change')); }); await sleep(500);
  const th = await page.evaluate(async () => (await (await fetch('/face/list')).json()).threshold);
  ck(`${P}21`, fmsg === wantF && nres && th === 0.6, `얼굴 [등록] '${fmsg}' · 구분 결과 미나 0.00 · [기준] 0.6 → 서버 ${th}`);
  await page.click('#face_fold'); await page.click('#face_list .v-faceid__del'); const fd = await confirmDlg(page, true); await sleep(500);
  const fn = await page.$eval('#face_n', (e) => e.textContent);
  ck(`${P}22`, fd && (await page.evaluate(async () => (await (await fetch('/face/list')).json()).names.length)) === 0, `목록 × → 확인 → 지움 (${fn})`);
  await page.fill('#face_name', ''); await page.click('#face_train_bt'); await sleep(300);
  ck(`${P}23`, (await page.$eval('#face_msg', (e) => e.textContent)) === (await T('face_err_name')), '이름 없이 [등록] → 안내');
  // USB 카메라 고르기
  setCtl(C.ctl, { usb: ['USB 2.0 PC Cam'] });
  await page.focus('#v_cam_sel'); await sleep(600);
  const opts = await page.$$eval('#v_cam_sel option', (o) => o.map((e) => [e.value, e.textContent]));
  await page.selectOption('#v_cam_sel', '1'); await sleep(1500);
  const cur = await page.$eval('#v_cam_sel', (e) => [e.value, e.disabled]);
  const wantLbl = await T('cam_usb', 1, 'USB 2.0 PC Cam');
  ck(`${P}24`, opts.length === 2 && opts[1][1] === wantLbl && cur[0] === '1' && !cur[1], `카메라 고르기: ${JSON.stringify(opts)} → cam1 ${JSON.stringify(cur)}`);
  await page.selectOption('#v_cam_sel', '0'); await sleep(1200);
  const [dl2] = await Promise.all([page.waitForEvent('download', { timeout: 5000 }).catch(() => null), page.click('#v_capture')]);
  ck(`${P}25`, dl2 && dl2.suggestedFilename() === 'capture.jpg', `[사진 저장] ${dl2 && dl2.suggestedFilename()}`);
  // 카메라 위치(고개) 슬라이더
  m0 = mark(L);
  await page.$eval('#v_pan_range', (e) => { e.value = '20'; e.dispatchEvent(new Event('change')); });
  await page.click('#v_tilt_reset'); await sleep(400);
  const wpan = bins(L, 'servo', m0).filter((a) => a[0] === 'write').map((a) => a[1] + ':' + a[2]);
  ck(`${P}26`, wpan.includes('4:200') && wpan.includes('5:0'), `[카메라 위치] 좌우 20 · 위아래 처음 → 서보 ${wpan}`);

  // ── [음성] ─────────────────────────────────────────
  await page.click('nav button[name=speech]'); await sleep(800);
  const dv = await page.$eval('select[name=s_voice_type]', (e) => e.value);
  const pressedV = await page.$$eval('#s_voice_tiles button[aria-pressed=true]', (b) => b.map((e) => e.dataset.v));
  ck(`${P}27`, dv === 'm3' && JSON.stringify(pressedV) === '["m3"]', `처음 목소리 = 대문 기본 목소리(/ui_voice m3) ${dv}`);
  const vbad = [];
  for (const v of ['m1', 'm2', 'm3', 'm4', 'm5', 'f1', 'f2', 'f3', 'f4', 'f5', 'espeak']) {
    m0 = mark(L);
    await page.click(`#s_voice_tiles button[data-v="${v}"]`);
    await page.fill('#s_tts_val', `말 ${v}`); await page.click('#s_tts_bt');
    const done = await until(async () => (await page.$eval('#s_tts_status', (e) => e.textContent)) === (await T('tts_done')), 6000);
    const sv = v === 'espeak' ? bins(L, 'espeak', m0).length === 1 : (calls(L, 'SpeechOnDevice.tts', m0)[0] || {}).voice === v;
    if (!done || !sv) vbad.push(v);
  }
  ck(`${P}28`, !vbad.length, `목소리 타일 11개 → [말하기] → '다 말했어요' · 서버가 그 목소리로 ${vbad}`);
  await page.fill('#s_tts_val', ''); await page.click('#s_tts_bt'); await sleep(300);
  const emp = await page.$eval('#alertMessageElement', (e) => e.textContent); await page.click('#alertOkBtn').catch(() => {});
  await page.fill('#s_tts_val', 'x'.repeat(200)); const cnt = await page.$eval('#s_tts_count', (e) => e.textContent);
  setCtl(C.ctl, { play_sec: 3 });
  await page.click('#s_voice_tiles button[data-v="f1"]'); await page.fill('#s_tts_val', '길게 말하기'); await page.click('#s_tts_bt');
  await sleep(700); const midTxt = await page.$eval('#s_tts_status', (e) => e.textContent);
  await page.click('#s_tts_stop_bt'); await sleep(1500);
  const afterStop = await page.$eval('#s_tts_status', (e) => e.textContent);
  setCtl(C.ctl, { play_sec: 0.05 });
  ck(`${P}29b`, midTxt !== (await T('tts_done')) && afterStop === (await T('tts_stopped')),
     `3초 말하는 중(0.7초)의 상태 글 '${midTxt}'(기대: 말하는 중 — '다 말했어요' 가 아니어야) · [정지] 뒤 '${afterStop}'`);
  await page.fill('#s_tts_val', 'x'.repeat(200));
  m0 = mark(L); await page.click('#s_tts_stop_bt'); await sleep(400);
  const stopTxt = await page.$eval('#s_tts_status', (e) => e.textContent);
  ck(`${P}29`, emp === (await T('text_empty')) && cnt === '200 / 200' && stopTxt === (await T('tts_stopped')) && bins(L, 'sudo', m0).length === 1,
     `빈 글 안내 · 글자 수 ${cnt} · [정지] '${stopTxt}'`);
  setCtl(C.ctl, { stt_text: '들은 말' });
  await page.click('#stt_bt');
  const sd = await until(async () => (await page.$eval('#stt_status', (e) => e.textContent)) === (await T('stt_done')), 8000);
  const sres = await page.$eval('#stt_result', (e) => e.textContent);
  await page.click('#stt_to_tts_bt'); const ta = await page.$eval('#s_tts_val', (e) => e.value);
  ck(`${P}30`, sd && sres === '들은 말' && ta === '들은 말', `[말해 보기] → 결과 '${sres}' · [말할 글자로 넣기] → '${ta}'`);
  setCtl(C.ctl, { stt_text: '' });
  await page.click('#stt_bt');
  const none = await until(async () => (await page.$eval('#stt_status', (e) => e.textContent)) === (await T('stt_none')), 8000);
  ck(`${P}31`, none, '말이 없으면 안내(stt_none)');
  m0 = mark(L);
  await page.fill('#mic_time_val', '2'); await page.click('#mic_bt');
  const busy = await page.$eval('#stt_bt', (e) => e.disabled);
  const recDone = await until(async () => page.$eval('#mic_wave', (e) => e.hidden), 8000);
  await sleep(300);
  const ar = bins(L, 'arecord', m0);
  const sttBack = await page.$eval('#stt_bt', (e) => e.disabled);
  await page.fill('#mic_time_val', '99'); await page.click('#mic_bt'); await sleep(300);
  const am = await page.$eval('#alertMessageElement', (e) => e.textContent); await page.click('#alertOkBtn').catch(() => {});
  m0 = mark(L); await page.click('#mic_replay_bt'); await sleep(400);
  ck(`${P}32`, busy && recDone && ar.length === 1 && !sttBack && am === (await T('audio_input_error')) && bins(L, 'play', m0).length === 1,
     `[녹음] 2초 → arecord·녹음 중 [말해 보기] 잠금 · 99초 안내 · [다시 듣기]`);
  // ── [기기] 칸(261216) — 센서 배지·기록 · LED(두 눈 같이/한쪽씩) · 가슴 화면. MCU 는 FakeMCU(머리를 만진 채로 시작) ──
  const mcuSent = (since) => fs.readFileSync(C.mcu, 'utf8').split('\n').filter(Boolean).slice(since).map((l) => JSON.parse(l).pkt);
  const mcuMark = () => fs.readFileSync(C.mcu, 'utf8').split('\n').filter(Boolean).length;
  let mm = mcuMark();
  await page.click('nav button[name=device]'); await sleep(2500);
  const dvs = await page.evaluate(() => ({ touch: document.getElementById('sn_touch').dataset.on, pir: document.getElementById('sn_pir').dataset.on,
    batt: document.getElementById('sn_batt_val').textContent, dc: !document.getElementById('sn_dc').hidden, log: document.querySelectorAll('#sn_log > li time').length,
    tabs: [...document.querySelectorAll('.dv-tabs > button')].map((b) => b.textContent.trim()), panel: document.getElementById('article_device').dataset.panel }));
  const eyes0 = await page.evaluate(() => [...document.querySelectorAll('.dv-eye')].map((b) => b.style.getPropertyValue('--eye')));
  ck(`${P}D0`, mcuSent(mm).includes('#20:0,0,0!') && eyes0.join() === '#a3a8b0,#a3a8b0' && !(await page.$('#ld_apply')),
     `[기기] 칸에 들어오면 로봇 눈을 끄고(#20:0,0,0) 사진 눈도 꺼진 상태 · [켜기] 없음 ${eyes0} ${JSON.stringify(mcuSent(mm))}`);
  ck(`${P}D1`, mcuSent(mm).includes('#30:on!') && dvs.touch === '1' && dvs.pir === '0' && dvs.batt === '76%' && dvs.dc && dvs.log === 1 && dvs.tabs.length === 3 && dvs.panel === 'led',
     `[기기] 칸 → 인체감지 켜기 · 머리 터치 배지 켜짐 · 배터리 76% · 충전 중 · 감지 기록 1줄 · 오른쪽 탭 ${dvs.tabs} ${JSON.stringify(dvs)}`);
  mm = mcuMark();
  await page.click('#ld_presets .ld-sw[data-rgb="255,0,0"]'); await sleep(400);
  await page.click('.ld-mode__bt[data-mode=each]'); await page.$eval('.dv-eye--l', (b) => b.click());
  await page.click('#ld_presets .ld-sw[data-rgb="0,0,255"]'); await sleep(400);
  await page.$eval('#ld_g', (e) => { e.value = '255'; e.dispatchEvent(new Event('input', { bubbles: true })); }); await sleep(400);
  const eyes = await page.evaluate(() => [...document.querySelectorAll('.dv-eye')].map((b) => b.style.getPropertyValue('--eye')));
  await page.click('#ld_off'); await sleep(400);
  const eyesOff = await page.evaluate(() => [...document.querySelectorAll('.dv-eye')].map((b) => b.style.getPropertyValue('--eye')));
  const ledSent = mcuSent(mm).filter((p) => /^#2[03]:/.test(p));
  ck(`${P}D2`, JSON.stringify(ledSent) === JSON.stringify(['#20:255,0,0!', '#23:255,0,0,0,0,255!', '#23:255,0,0,0,255,255!', '#20:0,0,0!']) && eyes[0] === '#ff0000' && eyes[1] === '#00ffff'
       && eyesOff.join() === '#a3a8b0,#a3a8b0',
     `LED 색을 고르면 바로 보냄 — 빠른 색 두 눈 빨강 #20 · 한쪽씩 왼쪽 눈 파랑 #23(앞 3칸 오른쪽 눈) · G 막대 → 하늘색 · [끄기] → 사진 눈도 꺼짐 ${eyes} ${eyesOff} ${JSON.stringify(ledSent)}`);
  await page.click('.dv-tabs > button[data-panel=oled]'); await sleep(300);
  await page.fill('#ol_text', lang === 'ko' ? '안녕 파이보' : 'Hello piBo'); await sleep(200);
  await page.click('#ol_send'); await sleep(900);
  const png = path.join(C.w, 'lcd.png');
  const chest = await page.evaluate(() => { const c = document.getElementById('dv_oled').getContext('2d').getImageData(0, 0, 128, 64).data; let n = 0; for (let i = 0; i < c.length; i += 4) if (c[i] > 128) n++; return n; });
  const olSt = await page.$eval('#ol_status', (e) => e.textContent);
  const vis = await page.evaluate(() => ['dv-led', 'dv-oled', 'dv-log'].map((c) => !!document.querySelector('.' + c).offsetParent));
  ck(`${P}D3`, fs.existsSync(png) && chest > 30 && olSt === (await T('ol_sent')) && JSON.stringify(vis) === '[false,true,false]',
     `[화면] 탭만 보임 ${vis} · 글자 → 가슴 화면 미리보기(밝은 점 ${chest}) · 로봇 화면에 보냄(lcd.png) · '${olSt}'`);
  await page.click('.dv-tabs > button[data-panel=log]'); await sleep(300);
  await page.click('#sn_log_clear'); await sleep(200);
  const empty = await page.$eval('#sn_log', (e) => e.hasAttribute('data-empty'));
  mm = mcuMark();
  await page.click('nav button[name=speech]'); await sleep(1500);
  ck(`${P}D4`, empty && mcuSent(mm).includes('#30:off!'), `감지 기록 비우기 · 다른 칸으로 가면 인체감지 끄기(#30:off) ${JSON.stringify(mcuSent(mm).slice(-2))}`);
  // 언어 바꾸기 → 글자 바뀜
  const other = lang === 'ko' ? 'en' : 'ko';
  await page.selectOption('#language', other); await sleep(400);
  const nav = await page.$eval('nav button[name=speech] .pb-navlabel', (e) => e.textContent);
  const wantNav = await page.evaluate((o) => translations.nav_speech[o], other);
  ck(`${P}33`, nav === wantNav, `언어 select ${lang}→${other}: 메뉴 '${nav}'`);
  await page.selectOption('#language', lang); await sleep(200);
  // [처음 화면] — 묻지 않고 대문으로 · 서비스 끄기 요청
  ide.length = 0;
  await page.click('[data-pb-home]'); await page.waitForURL(/\/$/, { timeout: 5000 }).catch(() => {});
  await sleep(500);
  ck(`${P}34`, (await page.$('#home')) !== null && ide.some((u) => u.startsWith('/tools?enable=off')), `[처음 화면] → 대문 · /tools?enable=off ${JSON.stringify(ide.filter((u) => u.startsWith('/tools')))}`);
  ck(`${P}35`, !errs.length && !dialogs.length, `pageerror ${errs.length} ${errs.slice(0, 2)} · 브라우저 기본 창 ${dialogs.length} ${dialogs.slice(0, 2)}`);
  await ctx.close();
}

// ═══════════════════ PiBrain 도구 ═══════════════════
async function pibrain(browser, lang) {
  const C = cfg.pibrain, base = `http://${IP}:${C.port}/`, L = C.log, P = `F-BTOOLS-U${lang === 'en' ? 'E' : ''}`;
  const ctx = await browser.newContext({ viewport: { width: 1366, height: 900 }, locale: lang === 'en' ? 'en-US' : 'ko-KR' });
  const ide = []; await ideRoutes(ctx, ide, 'f4');
  await ctx.addInitScript((lang) => { try { localStorage.setItem('tools_language', lang); } catch (e) {} document.cookie = 'pibo_lang=' + lang + '; path=/'; }, lang);
  const page = await ctx.newPage();
  const errs = []; page.on('pageerror', (e) => errs.push(String(e)));
  const dialogs = []; page.on('dialog', (d) => { dialogs.push(d.message()); d.dismiss().catch(() => {}); });
  await page.goto(base);
  const conn = await until(() => page.$eval('#conn_chip', (e) => e.dataset.state === 'on'), 12000);
  ck(`${P}1`, conn && (await page.evaluate(() => lang)) === lang, `[${lang}] 첫 화면 · 연결 칩`);
  const T = (k, ...a) => page.evaluate(([k, a]) => t(k, ...a), [k, a]);
  const tab = (n) => page.click(`nav.tl-tabs button[onclick*="'${n}'"]`);
  await page.evaluate(() => fetch('/face/delete', { method: 'POST', headers: { 'Content-Type': 'application/json' }, body: '{"name":"*"}' }));
  // 버튼
  await sleep(800);
  setCtl(C.ctl, { buttons: [3] }); await sleep(500);
  const on3 = await page.$eval('#dev-btn-3', (e) => e.classList.contains('on'));
  setCtl(C.ctl, { buttons: [] }); await sleep(500);
  const logTxt = await page.$eval('#btn-log', (e) => e.textContent);
  const off3 = await page.$eval('#dev-btn-3', (e) => !e.classList.contains('on'));
  ck(`${P}2`, on3 && off3 && logTxt.includes(await T('btn_pressed', '3')), `버튼 3 눌림 → 그림 켜짐·꺼짐 · 기록 '${logTxt.slice(0, 40)}'`);
  // LED
  await tab('led'); await sleep(300);
  let m0 = mark(L);
  const sw = await page.$$eval('.swatch[data-rgb]', (b) => b.map((e) => e.dataset.rgb));
  for (const rgb of sw) { await page.click(`.swatch[data-rgb="${rgb}"]`); await sleep(150); }
  await page.fill('#r-num', '10'); await page.dispatchEvent('#r-num', 'input');
  await page.fill('#g-num', '300'); await page.dispatchEvent('#g-num', 'input');
  await sleep(300);
  await page.click('.swatch--off'); await sleep(300);
  const leds = readLog(L, m0).filter((r) => r.k === 'led').map((r) => r.rgb.join(','));
  // 고르면 바로 보낸다(0.12초에 한 번까지, 마지막 색은 꼭) — 하양(255,255,255)에서 R 10 · G 300(→255). 중간 값은 묶여도 된다
  const uniq = leds.filter((x, i) => x !== leds[i - 1]);
  ck(`${P}3`, sw.length === 7 && JSON.stringify(uniq) === JSON.stringify([...sw, '10,255,255', '0,0,0']), `누르면 바로 켜짐: 빠른 색 ${sw.length}개·숫자칸(300→255)·[끄기] → LED ${JSON.stringify(leds)}`);
  // 카메라
  await tab('camera'); await sleep(400);
  await page.evaluate(() => fetch('/cam_select?n=0'));   // 앞 언어 차례에서 cam1 로 바꿔 둔 것을 보드 카메라로 되돌린다
  m0 = mark(L);
  await page.click('#btn-cam'); await sleep(1500);
  const camOnSrv = readLog(L, m0).some((r) => r.k === 'picam' && r.op === 'start');
  await page.click('#btn-capture'); await sleep(800);
  const photo = await page.evaluate(() => devScreen);
  const vb = await page.$$eval('.vbtn', (b) => b.map((e) => (e.getAttribute('onclick').match(/'([^']+)'/) || [])[1]));
  const exp = { camera: '', grayscale: '', canny: '', edgePreservingFilter: '', cartoon: '', sketch_rgb: '', detail: '', qr: 'hello-qr(QRCODE)',
    face: 'Female, 27, happy', face_landmark: '42cm/CC', object: 'cup(87%)', hand: 'Victory(0.91)', pose: 'left_hand_up', marker: 'id:7 50.0cm', face_id: '?' };
  const bad = [];
  for (const v of vb) {
    await page.click(`.vbtn[onclick*="'${v}'"]`);
    const want = exp[v];
    const ok = await until(async () => (await page.$eval('#vision-result', seen)) === want, 4000);
    const hid = await page.$eval('#vision-result', (e) => e.hidden);   // [시각] 은 결과가 없어 칸을 숨긴다
    if (!ok || hid !== !want) bad.push([v, await page.$eval('#vision-result', seen), hid]);
  }
  ck(`${P}4`, camOnSrv && photo === 'photo' && !bad.length, `[카메라 켜기](${camOnSrv})·[모니터 화면에 보기](${photo}) · 기능 ${vb.length}개 결과 ${bad.length ? JSON.stringify(bad) : '모두 맞음'}`);
  const lk = await page.evaluate(() => {   // 얼굴 방향 3×3 칸(261223) — 아홉 방향 모두 그 자리 칸 하나만, 두 얼굴이면 두 줄, 0cm 는 거리 없음
    const box = document.createElement('div'); document.body.appendChild(box); const bad = [];
    const go = (text) => { PiboUI.seeResult(box, { title: 'x', text, rows: false, look: (k) => t('look_' + k), far: (n) => t('look_far', n) }); return box; };
    ['TL', 'TC', 'TR', 'CL', 'CC', 'CR', 'BL', 'BC', 'BR'].forEach((k, n) => { const on = [...go('42cm/' + k).querySelectorAll('.pb-look__map i')].map((e, i) => e.className ? i : -1).filter((i) => i >= 0); if (on.join() !== String(n) || !box.textContent.includes(t('look_' + k)) || t('look_' + k) === 'look_' + k) bad.push(k); });
    const two = go('42cm/CC | 0cm/BL'), r = { bad, one: two.querySelectorAll('.pb-look__one').length, far: two.querySelectorAll('.pb-look__say span').length, odd: go('42cm/XX').querySelectorAll('.pb-look').length }; box.remove(); return r; });
  await page.click(`.vbtn[onclick*="'face_landmark'"]`); await until(() => page.$('#vision-result .pb-look__map i.is-on'), 4000);
  const lk2 = await page.$$eval('#vision-result .pb-look__map i', (e) => e.map((x) => +!!x.className).join(''));
  ck(`${P}4b`, !lk.bad.length && lk.one === 2 && lk.far === 1 && lk.odd === 0 && lk2 === '000010000', `얼굴 방향 3×3 칸 — 아홉 방향·두 얼굴·거리 0 · 실제 화면 ${lk2} ${JSON.stringify(lk)}`);
  await page.click(`.vbtn[onclick*="'marker'"]`); await page.fill('#marker-len', '3'); await page.click('button[onclick="updateMarkerLen()"]');
  const mk = await until(async () => (await page.$eval('#vision-result', seen)) === 'id:7 30.0cm', 4000);
  ck(`${P}5`, mk, '[마커 길이] 3 [적용] → 30.0cm');
  setCtl(C.ctl, { person: 'Z' });
  await page.click(`.vbtn[onclick*="'face_id'"]`); await sleep(400);
  await page.fill('#face_name', '지호'); await page.click('#face_train_bt'); await sleep(800);
  const fm = await page.$eval('#face_msg', (e) => e.textContent);
  const fr = await until(async () => (await page.$eval('#vision-result', seen)) === '지호 0.00', 4000);
  ck(`${P}6`, fm === (await T('face_trained', 1, '지호')) && fr, `얼굴 등록 '${fm}' · 구분 결과`);
  setCtl(C.ctl, { usb: ['USB Camera'] });
  await page.focus('#cam-sel'); await sleep(500);
  await page.selectOption('#cam-sel', '1'); await sleep(1200);
  const cs = await page.$eval('#cam-sel', (e) => [e.value, e.disabled, e.options.length]);
  ck(`${P}7`, cs[0] === '1' && !cs[1] && cs[2] === 2, `카메라 고르기 → cam1 ${JSON.stringify(cs)}`);
  m0 = mark(L);
  await tab('tts'); await sleep(800);
  const camOff = readLog(L, m0).some((r) => (r.k === 'picam' && r.op === 'stop') || (r.k === 'call' && r.fn === 'UsbCam.close'));
  ck(`${P}8`, camOff, '카메라 탭을 떠나면 카메라 끔');
  // 음성
  const sel = await page.evaluate(() => selectedVoice);
  ck(`${P}9`, sel === 'f4', `처음 목소리 = 대문 기본 목소리(f4) ${sel}`);
  const vbad = [];
  const voices = await page.$$eval('.voice-btn', (b) => b.map((e) => (e.getAttribute('onclick').match(/'([^']+)'/) || [])[1]));
  for (const v of voices) {
    m0 = mark(L);
    await page.click(`.voice-btn[onclick*="'${v}'"]`); await page.fill('#tts-text', `말 ${v}`); await page.click('#tts-btn');
    const ok = await until(async () => (await page.$eval('#tts-status', (e) => e.textContent)) === (await T('tts_done')), 6000);
    const sv = v === 'espeak' ? bins(L, 'espeak', m0).length === 1 : (calls(L, 'SpeechOnDevice.tts', m0)[0] || {}).voice === v;
    if (!ok || !sv) vbad.push(v);
  }
  setCtl(C.ctl, { play_sec: 3 });
  await page.click('.voice-btn[onclick*="\'f1\'"]'); await page.fill('#tts-text', '길게 말하기'); await page.click('#tts-btn'); await sleep(900);
  await page.click('button[onclick="stopTTS()"]'); await sleep(1500);
  const afterStop = await page.$eval('#tts-status', (e) => e.textContent);
  setCtl(C.ctl, { play_sec: 0.05 });
  ck(`${P}10b`, afterStop === (await T('tts_stopped')), `말하는 중 [정지] 뒤 상태 글 '${afterStop}' (기대 '${await T('tts_stopped')}')`);
  m0 = mark(L); await page.click('button[onclick="stopTTS()"]'); await sleep(400);
  ck(`${P}10`, voices.length === 11 && !vbad.length && bins(L, 'sudo', m0).length === 1, `목소리 ${voices.length}개 말하기·[정지] ${vbad}`);
  const card = await page.$eval('#listen-card', (e) => !e.hidden);
  setCtl(C.ctl, { stt_text: 'hello' });
  await page.click('#stt-btn');
  const sd = await until(async () => (await page.$eval('#stt-status', (e) => e.textContent)) === (await T('stt_done')), 8000);
  await page.click('#stt-to-tts'); const ta = await page.$eval('#tts-text', (e) => e.value);
  m0 = mark(L);
  await page.fill('#rec-sec', '2'); await page.click('#rec-btn');
  const rd = await until(async () => (await page.$eval('#rec-status', (e) => e.textContent)) === (await T('record_done')), 8000);
  await page.click('#rec-replay'); await sleep(300);
  await page.fill('#rec-sec', '40'); await page.click('#rec-btn'); await sleep(200);
  const re = await page.$eval('#rec-status', (e) => e.textContent);
  ck(`${P}11`, card && sd && ta === 'hello' && rd && bins(L, 'arecord', m0).length === 1 && re.includes(await T('audio_input_error')),
     `마이크 카드 · [말해 보기] → '${ta}' · [녹음]·[다시 듣기] · 40초 거절 '${re}'`);
  // 화면(LCD)
  await tab('lcd'); await sleep(300);
  await page.fill('#lcd-text', 'AB\\n둘'); await page.fill('#lcd-size', '30');
  await page.$eval('#lcd-fg', (e) => { e.value = '#ff0000'; e.dispatchEvent(new Event('input')); });
  await page.$eval('#lcd-bg', (e) => { e.value = '#0000ff'; e.dispatchEvent(new Event('input')); });
  await page.click('button[onclick="sendLcdText()"]');
  const ls = await until(async () => (await page.$eval('#lcd-status', (e) => e.textContent)) === (await T('lcd_done')), 5000);
  const lcdCall = readLog(L).filter((r) => r.k === 'lcd' && r.op === 'image').length;
  const box = await page.$eval('#dev-screen', (e) => { const r = e.getBoundingClientRect(); return [r.left, r.top, r.width, r.height]; });
  await page.mouse.click(box[0] + box[2] * 0.5, box[1] + box[3] * 0.25); await sleep(200);
  const xy = [await page.$eval('#lcd-x', (e) => e.value), await page.$eval('#lcd-y', (e) => e.value)];
  await page.click('button[onclick="clearLcd()"]');
  const lc = await until(async () => (await page.$eval('#lcd-status', (e) => e.textContent)) === (await T('lcd_cleared')), 5000);
  await page.click('button[onclick="resetOled()"]');
  const lr = await until(async () => (await page.$eval('#oled-reset-status', (e) => e.textContent)) === (await T('lcd_reset_done')), 5000);
  ck(`${P}12`, ls && lcdCall > 0 && Math.abs(xy[0] - 120) <= 1 && Math.abs(xy[1] - 80) <= 1 && lc && lr, `[화면에 보내기]·좌표 누르기 ${JSON.stringify(xy)}·[화면 지우기]·[처음으로]`);
  // 언어
  await page.selectOption('#lang_sel', lang === 'ko' ? 'en' : 'ko'); await sleep(300);
  const nt = await page.$eval('[data-key=tab_lcd]', (e) => e.textContent);
  ck(`${P}13`, nt === (lang === 'ko' ? 'Screen' : '화면') || nt !== (await page.evaluate(() => T.tab_lcd[lang === 'ko' ? 'en' : 'ko'])), `언어 바꾸기 → 탭 이름 '${nt}'`);
  await page.selectOption('#lang_sel', lang); await sleep(200);
  ide.length = 0;
  await page.click('[data-pb-home]'); await page.waitForURL(/\/$/, { timeout: 5000 }).catch(() => {}); await sleep(500);
  ck(`${P}14`, (await page.$('#home')) !== null && ide.some((u) => u.startsWith('/tools?enable=off')), '[처음 화면] → 대문 · 서비스 끄기');
  ck(`${P}15`, !errs.length && !dialogs.length, `pageerror ${errs.length} ${errs.slice(0, 2)} · 기본 창 ${dialogs.length}`);
  await ctx.close();
}


// ═══════════════════ 파이보 도구 — 로봇 준비 실패 화면 ═══════════════════
async function piboInitFail(browser) {
  const C = cfg.pibo_fail; if (!C) return;
  const ctx = await browser.newContext({ viewport: { width: 1366, height: 900 } });
  const ide = []; await ideRoutes(ctx, ide, 'f1');
  const page = await ctx.newPage(); const errs = []; page.on('pageerror', (e) => errs.push(String(e)));
  await page.goto(`http://${IP}:${C.port}/`);
  const ok = await until(() => page.$eval('#onoff_val', (e) => e.dataset.state === 'error'), 12000);
  const txt = await page.$eval('.pb-banner--error .pb-banner__text', (e) => e.textContent).catch(() => '');
  const want = await page.evaluate(() => t('robot_init_fail'));
  ck('F-TOOLS-U36', ok && txt.startsWith(want) && txt.includes('motion_db') && !errs.length, `로봇 준비 실패 → 상태 칩 빨강·배너 '${txt.slice(0, 80)}'`);
  await ctx.close();
}

(async () => {
  const browser = await chromium.launch({ args: ['--no-proxy-server', '--use-gl=swiftshader', '--enable-unsafe-swiftshader'] });
  try {
    for (const lang of ['ko', 'en']) {
      try { await pibo(browser, lang); } catch (e) { ck(`F-TOOLS-U${lang === 'en' ? 'E' : ''}X`, false, 'exception ' + String(e).slice(0, 400)); }
      if (cfg.pibrain) { try { await pibrain(browser, lang); } catch (e) { ck(`F-BTOOLS-U${lang === 'en' ? 'E' : ''}X`, false, 'exception ' + String(e).slice(0, 400)); } }
    }
    try { await piboInitFail(browser); } catch (e) { ck('F-TOOLS-U36', false, 'exception ' + String(e).slice(0, 300)); }
  } finally { await browser.close(); }
  process.exit(fails ? 1 : 0);
})();
