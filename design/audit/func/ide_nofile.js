// F3 — 파일을 안 열고 바로 쓰기 시작한 뒤의 순서(261223). 하나씩은 다 되는데 이 순서로 쓰면 안내와 겹치고, 다른 파일을 열면 쓴 것이 사라졌다
//   node ide_nofile.js <기준 주소> <제품>       진짜 run_ide.py 에 붙는다
const { chromium } = require('playwright'); const fs = require('fs');
const [BASE, PROD] = process.argv.slice(2); const sleep = (ms) => new Promise((r) => setTimeout(r, ms));
let bad = 0; const ck = (n, ok, d = '') => { if (!ok) bad++; console.log(`${ok ? 'OK  ' : 'FAIL'} F-NOFILE ${PROD} ${n} ${ok ? '' : String(d).slice(0, 300)}`); };
const C = '/home/pi/code/', rd = (f) => { try { return fs.readFileSync(C + f, 'utf8'); } catch (e) { return null; } };
(async () => {
  const b = await chromium.launch({ args: ['--no-proxy-server'] }), errs = [];
  const fresh = async () => {   // 열린 파일이 없는 처음 화면
    const c = await b.newContext({ viewport: { width: 1366, height: 800 }, locale: 'ko-KR' }), p = await c.newPage(); p.setDefaultTimeout(5000);
    await c.addCookies([{ name: 'pibo_cid', value: 'nofiletest000001', url: BASE }]);   // 창마다 새 기기로 보이지 않게
    const host = new URL(BASE).hostname;   // 사용권은 80 번으로 묻는다 — 시험 서버로 돌린다
    await c.route(new RegExp(`^http://${host.replace(/\./g, '\\.')}(/|$)`), async (r) => { try { await r.fulfill({ response: await r.fetch({ url: BASE + r.request().url().slice(('http://' + host).length) }) }); } catch (e) { await r.abort().catch(() => {}); } });
    p.on('pageerror', (e) => errs.push(String(e))); p.on('dialog', (d) => d.accept().catch(() => {}));
    fs.writeFileSync(C + 'zz_gone.py', 'x=1'); await p.goto(BASE + '/ide'); await sleep(1300);
    await p.evaluate(async () => { socket.emit('load', '/home/pi/code/zz_gone.py'); await new Promise((r) => setTimeout(r, 300)); socket.emit('delete', '/home/pi/code/zz_gone.py'); await new Promise((r) => setTimeout(r, 300)); });
    await p.evaluate(() => { saveCode = ''; codeEditor.setValue(''); }); await p.reload(); await sleep(1400); return [c, p];
  };
  const mode = (p, m) => p.evaluate((x) => document.querySelector(`div[name=codetype] button[name=${x}]`).click(), m);
  const st = (p) => p.evaluate(() => { const v = (id) => { const e = document.getElementById(id); return !!e && getComputedStyle(e).display !== 'none'; }; return { path: document.getElementById('codepath').textContent, start: !document.getElementById('v2_start').hidden, code: codeEditor.getValue(), blocks: workspace.getAllBlocks(false).length, dirty: !!document.getElementById('codecheck').innerHTML, save: getComputedStyle(document.getElementById('save')).pointerEvents !== 'none', ask: v('confirmPopup') ? document.getElementById('confirmMessageElement').textContent : '', name: v('promptPopup'), alert: v('alertPopup') ? document.getElementById('alertPopup').innerText : '' }; });
  const type = async (p, s) => { await mode(p, 'python'); await sleep(250); await p.evaluate(() => codeEditor.focus()); await p.keyboard.type(s); await sleep(150); };
  const name = async (p, n) => { await p.fill('#promptInputElement', n); await p.click('#promptOkBtn'); await sleep(700); };
  let c, p, s;

  [c, p] = await fresh(); await mode(p, 'python'); await sleep(300); s = await st(p);
  ck('처음엔 안내가 보이고 [저장]은 꺼짐', s.path === '' && s.start && !s.save, JSON.stringify(s));
  await type(p, 'print("A")'); s = await st(p); ck('치기 시작하면 안내가 비키고 [저장]이 켜짐', !s.start && s.save && s.dirty, JSON.stringify(s));
  await p.keyboard.press('Control+s'); await sleep(300); s = await st(p); ck('Ctrl+S 는 이름을 묻는다', s.name && !s.alert, JSON.stringify(s));
  await name(p, 'nf_a'); s = await st(p); ck('적은 이름으로 저장', rd('nf_a.py') === 'print("A")' && s.path === C + 'nf_a.py' && !s.dirty && !s.name, JSON.stringify(s)); await c.close();

  [c, p] = await fresh(); await type(p, 'print("B")'); await p.click('#save'); await sleep(300); await name(p, 'nf_a.py'); s = await st(p);
  ck('같은 이름이면 덮어쓰지 않는다', rd('nf_a.py') === 'print("A")' && rd('nf_a_1.py') === 'print("B")' && s.path === C + 'nf_a_1.py', JSON.stringify(s)); await c.close();

  [c, p] = await fresh(); await type(p, 'print("RUN" + "OK")'); await p.evaluate(() => document.getElementById('execute').click()); await sleep(300); await name(p, 'nf_run'); let out = '';
  for (let i = 0; i < 30 && !/RUNOK[\s\S]*\[exit\]/.test(out); i++) { await sleep(300); out = await p.evaluate(() => document.getElementById('result').value); }
  ck('[실행]은 이름을 묻고 저장한 뒤 바로 실행', /RUNOK/.test(out) && !!rd('nf_run.py'), out); await c.close();

  [c, p] = await fresh(); await type(p, 'keep = 1'); await p.evaluate(() => document.getElementById('execute').click()); await sleep(300); await p.click('#promptCancelBtn'); await sleep(300); s = await st(p);
  ck('이름 묻기 [취소]면 쓴 것 그대로', s.code === 'keep = 1' && s.path === '' && !s.alert, JSON.stringify(s));
  // 다른 파일을 여는 길마다 — 묻고, [취소]한 이름이면 열지 않는다
  await p.evaluate(() => { PiboExamples.open(); }); await sleep(900);
  const ex = await p.evaluate(() => { const e = [...document.querySelectorAll('.pb-ex button, .v2-ex button, [data-file], [data-ex]')].find((x) => x.getClientRects().length && /기본|basic/i.test(x.textContent + (x.dataset.file || ''))); if (e) e.click(); return !!e; }); await sleep(500); s = await st(p);
  ck('예제를 열면 먼저 묻는다', ex && /저장하지 않은/.test(s.ask), ex + JSON.stringify(s));
  if (s.ask) { await p.click('#confirmOkBtn'); await sleep(300); await p.click('#promptCancelBtn'); await sleep(600); } s = await st(p); ck('이름 [취소]면 예제를 열지 않는다', s.code === 'keep = 1' && s.path === '', JSON.stringify(s));
  await p.evaluate(() => { const e = document.getElementById('v2_side_toggle'); if (document.body.dataset.side === 'closed') e.click(); }); await sleep(500);
  const row = () => p.evaluate(() => { const e = [...document.querySelectorAll('#fm_table td')].find((x) => x.textContent.trim() === 'nf_a.py'); if (e) e.click(); return !!e; });
  let hit = await row(); await sleep(400); await p.click('#confirmOkBtn').catch(() => {}); await sleep(400); s = await st(p);   // 첫 창은 '이 파일을 열까요?'
  ck('서랍에서 열면 먼저 묻는다(이름 없는 "" 아님)', hit && /저장하지 않은/.test(s.ask) && !/""/.test(s.ask) && await p.evaluate(() => document.getElementById('confirmPopup').innerText.replace(/\s+/g, ' ')).then((x) => /저장 안 함 저장/.test(x)), hit + JSON.stringify(s));
  if (s.ask) { await p.click('#confirmOkBtn'); await sleep(300); await name(p, 'nf_keep'); await sleep(700); } s = await st(p);
  ck('저장하고 나서 고른 파일이 열린다', rd('nf_keep.py') === 'keep = 1' && s.path === C + 'nf_a.py' && s.code === 'print("A")', JSON.stringify(s) + rd('nf_keep.py')); await c.close();

  [c, p] = await fresh(); await type(p, 'new = 1'); await p.evaluate(() => document.getElementById('add_file').click()); await sleep(300); await name(p, 'nf_a'); s = await st(p);
  ck('[새 파일]에 있는 이름을 적어도 쓴 것이 안 사라진다', s.code === 'new = 1' && rd('nf_a.py') === 'print("A")' && s.path !== '' && rd(s.path.slice(C.length)) === 'new = 1', JSON.stringify(s)); await c.close();

  // 블록
  [c, p] = await fresh(); await mode(p, 'block'); await sleep(400);
  await p.evaluate(() => { const q = workspace.newBlock('text_print'); q.initSvg(); q.render(); }); await sleep(800); await p.evaluate(() => { const o = document.querySelector('#alertPopup button'); if (o) o.click(); }); await sleep(200);
  s = await st(p); ck('블록을 쌓으면 안내가 비킨다', !s.start && s.save, JSON.stringify(s)); await p.click('#save'); await sleep(300); await name(p, 'nf_b'); s = await st(p);
  ck('블록도 이름을 물어 .json 으로', /text_print/.test(rd('nf_b.json') || '') && s.path === C + 'nf_b.json' && !s.dirty, JSON.stringify(s)); await c.close();

  // 다른 곳이 로봇을 가져가도 남는다
  [c, p] = await fresh(); await type(p, 'draft = 1'); await sleep(200);
  await fetch(BASE + '/lease?op=claim&cid=zzothers1&tab=zztab0001&app=tools&force=1'); await sleep(4500);
  await fetch(BASE + '/lease?op=release&cid=zzothers1&tab=zztab0001&app=tools'); await p.goto(BASE + '/ide'); await sleep(3300); s = await st(p); ck('끊겨도 남고 다시 열면 묻는다', !!s.ask && !/\(\)/.test(s.ask), JSON.stringify(s));
  if (s.ask) { await p.click('#confirmOkBtn'); await sleep(500); } s = await st(p); ck('불러오면 쓴 것 그대로', s.code === 'draft = 1' && !s.start, JSON.stringify(s)); await c.close();
  ck('화면 오류 0', !errs.length, errs.join());
  for (const f of fs.readdirSync(C)) if (/^nf_/.test(f)) fs.unlinkSync(C + f);
  await b.close();
  // 사용권을 놓고 끝낸다 — 쥔 채 끝나면 뒤에 도는 대문 시험이 '다른 기기에서 쓰는 중' 창에 막힌다(261223)
  await fetch(BASE + '/lease?op=claim&cid=zzothers1&tab=zztab0001&app=code&force=1'); await fetch(BASE + '/lease?op=release&cid=zzothers1&tab=zztab0001');
  process.exit(bad ? 1 : 0);
})().catch((e) => { console.log('FAIL F-NOFILE', PROD, String(e).slice(0, 300)); process.exit(1); });
