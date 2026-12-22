/* cards_check.py 의 브라우저 도우미 — 결과는 한 줄 '@@RESULT<json>' 으로 낸다
  node cards_check.js blockly <IDE /ide 주소> '<["파일.json", ...]>'
  node cards_check.js ui <카드 코딩 주소(?ide=)> <서버 주소(127.0.0.1)> <pibo|pibrain> */
const { chromium } = require('playwright');   // 'want' 은 화면이 비교 줄로 보여 주므로 문구 키가 없다(cards.js showResult)
const fs = require('fs');
const [mode, url, arg2, device] = process.argv.slice(2);

async function ctxFor(br, lang) {
  const ctx = await br.newContext({ viewport: { width: 1366, height: 900 } });
  await ctx.addInitScript(l => { try { localStorage.setItem('language', l); } catch (e) { /* */ } }, lang || 'ko');
  await ctx.route('**/socket.io.min.js*', r => r.fulfill({ status: 200, contentType: 'application/javascript', body: 'window.io=function(){return {on(){},emit(){},connected:false}}' }));
  // 로봇 주소 80(사용권·enable=off)은 없다 — 막아서 IDE 가 답하지 않는 경우로
  await ctx.route(u => { try { const x = new URL(u); return x.port === '' && x.protocol === 'http:'; } catch (e) { return false; } }, r => r.abort());
  return ctx;
}

async function blockly(br) {
  const files = JSON.parse(arg2);
  const ctx = await ctxFor(br, 'ko');
  const pg = await ctx.newPage(); const errs = [];
  pg.on('pageerror', e => errs.push(e.message));
  await pg.goto(url);
  await pg.waitForFunction("typeof Blockly!=='undefined' && typeof toolbox_dict!=='undefined' && Blockly.Msg && Object.keys(Blockly.Msg).length>500 && Blockly.Blocks.ez_picture", null, { timeout: 30000 });
  await pg.waitForTimeout(800);
  const out = [];
  for (const f of files) {
    const j = JSON.parse(fs.readFileSync(f, 'utf8'));
    const r = await pg.evaluate((j) => {
      const types = new Set(); (function walk(o) { if (o && typeof o === 'object') { if (typeof o.type === 'string' && o.type && o.id) types.add(o.type); for (const k in o) walk(o[k]); } })(j);
      const unknown = [...types].filter(t => !Blockly.Blocks[t]);
      const ws = new Blockly.Workspace(); let err = '', code = ''; const warn = [];
      const ow = console.warn; console.warn = (...a) => warn.push(a.join(' '));
      try { Blockly.serialization.workspaces.load(j, ws); code = Blockly.Python.workspaceToCode(ws); } catch (e) { err = e.message; }
      console.warn = ow;
      const all = ws.getAllBlocks(false);
      const disabled = all.filter(b => (b.isEnabled ? !b.isEnabled() : b.disabled)).map(b => b.type);
      const k = all.length; ws.dispose();
      return { unknown, err, k, code, warn: warn.slice(0, 3), disabled };
    }, j);
    out.push(r);
  }
  out.forEach(r => { if (errs.length) r.pageerror = errs[0]; });
  await ctx.close();
  return { files: out };
}

async function ui(br) {
  const bad = [], info = []; let steps = 0;
  const api = arg2;
  const ctx = await ctxFor(br, 'ko');
  const pg = await ctx.newPage(); const errs = [];
  pg.on('pageerror', e => errs.push('pageerror ' + e.message));
  pg.on('console', m => { if (m.type() === 'error') { const t = m.text(); if (/Failed to load resource|net::ERR_/.test(t)) info.push(t.slice(0, 100)); else errs.push('console ' + t.slice(0, 160)); } });
  pg.on('dialog', d => { bad.push('브라우저 기본 창 ' + d.type() + ': ' + d.message().slice(0, 60)); d.dismiss(); });
  const state = () => pg.evaluate(() => fetch('/api/state').then(r => r.json()));
  const step = async (name, fn) => { steps++; try { await fn(); } catch (e) { bad.push(name + ': ' + e.message.split('\n')[0].slice(0, 160)); } };
  const vis = s => pg.locator(s).first().isVisible();
  const toastText = async () => (await pg.locator('.pb-toast').allInnerTexts().catch(() => [])).join(' | ');
  const waitIdle = async (ms = 15000) => {   // 실행을 누른 뒤: 먼저 '실행 중' 이 붙기를(빠르면 놓칠 수 있어 짧게) 기다린 다음 끝나기를
    await pg.waitForFunction(() => document.body.classList.contains('is-running'), null, { timeout: 2000 }).catch(() => {});
    await pg.waitForFunction(() => !document.body.classList.contains('is-running'), null, { timeout: ms });
  };
  const C = await (await fetch(api + '/api/content')).json();
  // [처음 화면](카드 코딩 안) — 만들기에 카드가 있으면 키트 창이 묻는다([나가기])
  const leaveOk = async () => {
    for (let i = 0; i < 20; i++) {
      if (await pg.locator('.pb-confirm [data-c=ok]').count()) { await pg.click('.pb-confirm [data-c=ok]'); }
      if (await pg.locator('#v_home:not([hidden])').count()) return;
      await pg.waitForTimeout(100);
    }
    throw new Error('처음 화면으로 못 감');
  };

  await step('처음 화면', async () => {
    await pg.goto(url);
    await pg.waitForSelector('#home_grid .kids-big', { timeout: 20000 });
    const n = await pg.locator('#home_grid .kids-big').count();
    if (n !== 3) throw new Error('처음 카드 ' + n);
  });
  await step('도전 목록', async () => {
    await pg.click('#home_grid .kids-big--challenges');
    await pg.waitForSelector('#v_challenges:not([hidden])');
    const n = await pg.locator('#ch_list .kids-ctile').count();
    if (n !== C.challenges.length) throw new Error(`도전 칸 ${n} ≠ ${C.challenges.length}`);
  });
  await step('첫 도전 풀기(카드 놓기 → 실행 → 결과 별 3 → 다음)', async () => {
    await pg.locator('#ch_list .kids-ctile').first().click();
    await pg.waitForSelector('#v_make:not([hidden])');
    const ch = C.challenges[0];
    for (const cid of ch.check.want) {
      const tab = C.cards[cid].kind === 'move' ? 'motion' : C.cards[cid].kind === 'photo' ? 'screen' : C.cards[cid].kind;
      const t = pg.locator('#pal_tabs .kids-ptab.k-' + tab);
      if (await t.count()) await t.first().click();
      await pg.locator(`#palette [data-card="${cid}"]`).first().click();
    }
    const row = await pg.locator('#row > .kcard').count();
    if (row !== ch.check.want.length) throw new Error('줄 카드 ' + row);
    await pg.click('#run_bt');
    await pg.waitForSelector('#dlg_result:not([hidden])', { timeout: 20000 });
    const st = await pg.locator('#res_stars .fa-star.on').count();
    if (st !== 3) throw new Error('결과 별 ' + st);
    if (await vis('#res_next')) { await pg.click('#res_next'); await pg.waitForTimeout(300); const tx = await pg.textContent('#task_text'); if (!tx || tx === (await pg.evaluate(() => 0))) throw new Error('다음 도전 글 없음'); }
    else await pg.click('#res_again');
  });
  await step('틀린 답 → 비교 줄', async () => {
    await pg.click('#start_bt'); await pg.waitForSelector('#v_home:not([hidden])');
    await pg.click('#home_grid .kids-big--challenges');
    // 정답이 있고 시작 줄이 있는 도전(고치기) — 시작 그대로 실행하면 틀린다
    const i = C.challenges.findIndex(c => c.start && c.check.want && c.on === 'run');
    await pg.locator('#ch_list .kids-ctile').nth(i).click();
    await pg.waitForSelector('#v_make:not([hidden])');
    const n = await pg.locator('#row .kcard').count();
    if (n !== C.challenges[i].start.length) throw new Error('시작 카드 ' + n);
    await pg.click('#run_bt');
    await pg.waitForSelector('#dlg_result:not([hidden])', { timeout: 20000 });
    if (!(await vis('#res_compare'))) throw new Error('비교 줄 안 보임');
    await pg.click('#res_again');
  });
  // 만들기 — 탭마다 카드 하나씩(내가 쓴 말·글자는 입력 창)
  const tabsSeen = [];
  await step('만들기 탭마다 카드 놓기', async () => {
    await pg.click('#start_bt'); await pg.waitForSelector('#v_home:not([hidden])');
    await pg.click('#home_grid .kids-big--make'); await pg.waitForSelector('#v_make:not([hidden])');
    const tabs = await pg.locator('#pal_tabs .kids-ptab').count();
    for (let i = 0; i < tabs; i++) {
      await pg.locator('#pal_tabs .kids-ptab').nth(i).click();
      const cls = await pg.locator('#pal_tabs .kids-ptab').nth(i).getAttribute('class');
      const k = (cls.match(/k-(\w+)/) || [])[1]; tabsSeen.push(k);
      // 카드 이름이 잘리지 않고, 자리가 남으면 크게(261222)
      const fit = await pg.evaluate(() => { const q = document.getElementById('palette'); const cut = [...q.querySelectorAll('.kcard__t')].filter((t) => t.scrollHeight > t.clientHeight + 2 || t.scrollWidth > t.clientWidth + 1).map((t) => t.textContent);
        return { cut, n: q.querySelectorAll('.kcard').length, big: /is-(lg|md)/.test(q.className), wide: innerWidth >= 901 && innerHeight >= 740 }; });
      if (fit.cut.length) throw new Error('카드 이름 잘림 ' + k + ': ' + fit.cut.join(', '));
      if (fit.wide && fit.n && fit.n <= 10 && !fit.big) throw new Error('자리가 남는데 카드가 작음 ' + k);
      if (k === 'sense' || k === 'if' || k === 'trick' || k === 'mymotion' && device !== 'pibo') continue;
      const cards = pg.locator('#palette .kcard:not([disabled])');
      if (!(await cards.count())) { if (k !== 'mymotion' && k !== 'trick') throw new Error('빈 탭 ' + k); continue; }
      await pg.locator('#row .kids-slot').last().click().catch(() => {});
      await cards.first().click();
      if (await vis('.kids-textbox')) { await pg.fill('.kids-textin', '안녕'); await pg.click('.kids-textbox [data-ok]'); }
      if (k === 'screen') {   // 글자 카드도
        const tx = pg.locator('#palette [data-card="d:text"]');
        if (await tx.count()) { await tx.click(); await pg.fill('.kids-textin', '하이'); await pg.press('.kids-textin', 'Enter'); }
      }
    }
    const want = ['colour', 'say', 'sound', 'screen', 'wait', 'repeat', 'if', 'sense'].concat(device === 'pibo' ? ['motion', 'mymotion'] : []);
    const miss = want.filter(k => !tabsSeen.includes(k));
    if (miss.length) throw new Error('없는 탭 ' + miss.join(','));
    if (device !== 'pibo' && tabsSeen.includes('motion')) throw new Error('piBrain 에 동작 탭');
  });
  await step('만들기 실행 → 끝', async () => {
    const n = await pg.locator('#row .kcard').count();
    if (n < 5) throw new Error('줄 카드 ' + n);
    await pg.click('#run_bt');
    await pg.waitForFunction(() => document.body.classList.contains('is-running'), null, { timeout: 5000 }).catch(() => {});
    await waitIdle(30000);
    const t = await toastText(); if (/멈췄|stopped/.test(t)) throw new Error('실행 오류 알림: ' + t);
  });
  await step('반복 카드 안에 넣기', async () => {
    await pg.locator('#pal_tabs .kids-ptab.k-repeat').click();
    await pg.locator('#palette .kcard').first().click();
    await pg.locator('#pal_tabs .kids-ptab.k-sound').click();
    await pg.locator('#palette .kcard').first().click();
    const inner = await pg.locator('#row .kids-loop .kids-loop__body .kcard').count();
    if (inner !== 1) throw new Error('반복 안 카드 ' + inner);
  });
  await step('재주로 저장', async () => {
    await pg.click('#save_bt'); await pg.waitForSelector('#dlg_save:not([hidden])');
    await pg.fill('#sv_name', '내재주');
    await pg.locator('#sv_icons .kids-pick').nth(2).click();
    await pg.click('#sv_ok');
    await pg.waitForSelector('#dlg_save[hidden]', { state: 'attached', timeout: 5000 });
    const s = await state();
    if (s.tricks.length !== 1 || s.tricks[0].name !== '내재주') throw new Error('저장된 재주 ' + JSON.stringify(s.tricks.map(t => t.name)));
  });
  await step('블록으로 보기', async () => {
    await pg.click('#export_bt');
    await pg.waitForTimeout(600);
    const t = await toastText();
    if (!/kids\d|\.json/.test(t)) throw new Error('알림 ' + t);
  });
  await step('정지(센서 기다리는 중)', async () => {
    await pg.click('#clear_bt'); await pg.click('.pb-confirm [data-c=ok]', { timeout: 1500 }).catch(() => {});
    await pg.locator('#pal_tabs .kids-ptab.k-sense').click();
    await pg.locator('#palette .kcard').first().click();
    await pg.click('#run_bt');
    await pg.waitForFunction(() => document.body.classList.contains('is-waiting'), null, { timeout: 5000 });
    await pg.click('#stop_bt');
    await waitIdle(5000);
    if (!(await vis('#run_bt'))) throw new Error('[실행] 이 다시 안 보임');
  });
  await step('재주 탭에 저장한 재주 → 놓고 실행', async () => {
    await pg.click('#clear_bt'); await pg.click('.pb-confirm [data-c=ok]', { timeout: 1500 }).catch(() => {});
    await pg.locator('#pal_tabs .kids-ptab.k-trick').click();
    const n = await pg.locator('#palette .kcard').count();
    if (n !== 1) throw new Error('재주 탭 카드 ' + n);
    await pg.locator('#palette .kcard').first().click();
    await pg.click('#run_bt');
    await waitIdle(20000);
  });
  await step('내 재주 → 실행·고치기·지우기', async () => {
    await pg.click('#start_bt');   // 만들기에 카드가 있으면 떠날 때 묻는다 — 키트 창이 뜨면 [나가기]
    await leaveOk();
    await pg.click('#home_grid .kids-big--tricks');
    await pg.waitForSelector('#v_tricks:not([hidden])');
    await pg.locator('#tricks_grid .kids-ttile').first().click();
    await pg.waitForSelector('#dlg_trick:not([hidden])');
    await pg.click('#tk_run'); await waitIdle(20000);
    await pg.locator('#tricks_grid .kids-ttile').first().click();
    await pg.click('#tk_edit'); await pg.waitForSelector('#v_make:not([hidden])');
    const tx = await pg.textContent('#task_text'); if (!/내재주/.test(tx)) throw new Error('고치기 제목 ' + tx);
    await pg.click('#start_bt');
    await leaveOk();
    await pg.click('#home_grid .kids-big--tricks');
    await pg.locator('#tricks_grid .kids-ttile').first().click();
    await pg.click('#tk_del');
    await pg.waitForSelector('.pb-confirm [data-c=ok]', { timeout: 3000 });
    await pg.click('.pb-confirm [data-c=ok]');
    await pg.waitForTimeout(500);
    const s = await state(); if (s.tricks.length) throw new Error('지운 뒤 재주 ' + s.tricks.length);
    if (await pg.locator('#tricks_grid .kids-ttile').count()) throw new Error('목록에 남음');
  });
  await step('설정 — 목소리 저장·기록·처음부터 하기', async () => {
    await pg.click('#set_bt'); await pg.waitForSelector('#dlg_teacher:not([hidden])');
    const opts = await pg.locator('#t_voice option').count(); if (opts !== 10) throw new Error('목소리 ' + opts);
    await pg.selectOption('#t_voice', 'm2'); await pg.click('#t_save');
    await pg.waitForTimeout(400);
    const s = await state(); if (s.settings.voice !== 'm2') throw new Error('목소리 저장 ' + s.settings.voice);
    await pg.click('#set_bt'); await pg.waitForSelector('#dlg_teacher:not([hidden])');
    if ((await pg.inputValue('#t_voice')) !== 'm2') throw new Error('다시 열 때 목소리');
    await pg.click('#t_report'); await pg.waitForSelector('#dlg_report:not([hidden])');
    const rows = await pg.locator('#rp_table tbody tr').count(); if (rows !== 1) throw new Error('기록 줄 ' + rows);
    await pg.locator('#dlg_report [data-close]').first().click();
    await pg.click('#t_reset_all');
    if (!(await vis('#t_reset_note'))) throw new Error('첫 번째 누름에 안내 없음');
    let s2 = await state(); if (!Object.keys(s2.progress.stars).length) throw new Error('첫 번째 누름에 이미 지움');
    await pg.click('#t_reset_all'); await pg.waitForTimeout(600);
    s2 = await state(); if (Object.keys(s2.progress.stars).length) throw new Error('처음부터 하기 뒤 별 남음');
    if (!(await vis('#v_home'))) throw new Error('처음부터 뒤 처음 화면 아님');
  });
  await step('영어', async () => {
    await pg.selectOption('#language', 'en');
    await pg.waitForTimeout(300);
    for (const go of ['challenges', 'make', 'tricks']) {
      if (!(await pg.locator('#v_home:not([hidden])').count())) { await pg.click('#start_bt'); await leaveOk(); }
      await pg.click('#home_grid .kids-big--' + go);
      await pg.waitForTimeout(300);
      const t = await pg.evaluate(() => { const v = [...document.querySelectorAll('.kids-view, main > section, [id^=v_]')].filter(e => !e.hidden); const h = document.querySelector('header').cloneNode(true); h.querySelectorAll('select').forEach(x => x.remove()); return v.map(e => e.innerText).join(' ') + ' ' + h.innerText; });
      const ko = (t.match(/[가-힣]+/g) || []).filter(w => !['안녕', '하이'].includes(w));
      if (ko.length) bad.push(`영어 ${go}: 한글 ${ko.slice(0, 5).join(',')}`);
      const raw = t.match(/\bkids_\w+/g); if (raw) bad.push(`영어 ${go}: 키 그대로 ${raw.slice(0, 3)}`);
    }
  });
  // 문구 키(한/영)
  const keys = await pg.evaluate(async (dev) => {
    const src = await fetch('/static/cards.js').then(r => r.text());
    const lit = new Set((src.match(/tr\(\s*'([a-z0-9_]+)'/g) || []).map(s => s.replace(/tr\(\s*'/, '').replace(/'$/, '')));
    (src.match(/'(kids_[a-z0-9_]+)'/g) || []).forEach(s => lit.add(s.slice(1, -1)));
    document.querySelectorAll('[data-key],[data-title-key]').forEach(e => lit.add(e.getAttribute('data-key') || e.getAttribute('data-title-key')));
    ['kids_kind_', 'kids_miss_', 'kids_warn_'].forEach(p => lit.delete(p));
    ['motion', 'mymotion', 'colour', 'say', 'sound', 'screen', 'wait', 'sense', 'repeat', 'if', 'trick'].forEach(k => lit.add('kids_kind_' + k));
    ['min_actions', 'distinct_kinds', 'kind_sound', 'kind_sense', 'uses_repeat', 'max_cards', 'tricks_min', 'others_min', 'if_has', 'trick_in_repeat'].forEach(k => lit.add('kids_miss_' + k));
    lit.add('kids_warn_photo');
    const bad = [];
    lit.forEach(k => { const v = translations[k]; if (!v || v.ko == null || v.en == null) bad.push(k); });
    return { n: lit.size, bad };
  }, device);
  if (errs.length) bad.push(...errs.slice(0, 5));
  await ctx.close();
  return { bad, steps, info: [...new Set(info)].slice(0, 5), keys_n: keys.n, keys_bad: keys.bad };
}

(async () => {
  const br = await chromium.launch({ args: ['--no-proxy-server'] });
  let r;
  try { r = mode === 'blockly' ? await blockly(br) : await ui(br); } finally { await br.close(); }
  console.log('@@RESULT' + JSON.stringify(r));
})().catch(e => { console.error(e); process.exit(2); });
