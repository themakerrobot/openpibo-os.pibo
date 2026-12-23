// 코딩(IDE) 화면 기능 검사: node ide_ui.js <IDE 주소> <제품>  — 실제 run_ide.py(가짜 /home/pi)에 붙어 버튼·단축키를 누른다
const { chromium } = require('playwright');
const fs = require('fs');
const [BASE, PROD] = process.argv.slice(2);
const ck = (n, ok, d = '') => console.log(`F-IDEUI-${PROD}-${n}\t${ok ? 'OK' : 'FAIL'}\t${String(d).replace(/\s+/g, ' ').slice(0, 400)}`);
const sleep = (ms) => new Promise((r) => setTimeout(r, ms));
(async () => {
  const b = await chromium.launch({ args: ['--no-proxy-server'] });
  const ctx = await b.newContext({ viewport: { width: 1366, height: 900 }, locale: 'ko-KR' });
  const p = await ctx.newPage();
  const errs = []; p.on('pageerror', (e) => errs.push(String(e)));
  p.on('dialog', (d) => d.dismiss().catch(() => {}));
  await p.goto(BASE + '/ide'); await p.waitForFunction(() => window.Blockly && typeof socket !== 'undefined' && window.PiboLevel, null, { timeout: 20000 }); await sleep(2500);
  const st = () => p.evaluate(() => ({ path: document.getElementById('codepath').textContent, dirty: document.getElementById('codecheck').innerHTML,
    out: document.getElementById('result').value, ex: document.getElementById('execute').disabled, chip: document.getElementById('run_status').textContent }));
  const alertText = () => p.evaluate(() => { const a = document.getElementById('alertPopup'); return a && getComputedStyle(a).display !== 'none' ? document.getElementById('alertMessageElement').textContent : ''; });
  const closeAlert = () => p.evaluate(() => { const x = document.getElementById('alertOkBtn'); if (x && x.offsetParent) x.click(); });
  const waitExit = async (t = 15000) => { const e = Date.now() + t; while (Date.now() < e) { const s = await st(); if (!s.ex && /\[exit\]|exit \d/.test(s.out)) return s; await sleep(200); } return st(); };
  await p.evaluate(() => socket.emit('stop')); await sleep(1500);
  await p.evaluate(() => { window.__emits = []; const o = socket.emit.bind(socket); socket.emit = (...a) => { window.__emits.push(a[0]); return o(...a); }; });
  // 서랍
  const side0 = await p.evaluate(() => document.body.getAttribute('data-side'));
  await p.click('#v2_side_toggle'); await sleep(300);
  const side1 = await p.evaluate(() => document.body.getAttribute('data-side'));
  ck('drawer-toggle', side0 !== side1, `${side0} -> ${side1}`);
  // 블록/파이썬
  const mode = async (m) => { await p.click(`div[name=codetype] button[name=${m}]`); await sleep(500); await closeAlert(); };
  await mode('python');
  const vis = () => p.evaluate(() => [getComputedStyle(document.getElementById('codeDiv')).display, getComputedStyle(document.getElementById('blocklyDiv')).display]);
  let v = await vis(); ck('mode-python', v[0] !== 'none' && v[1] === 'none', v.join(','));
  await mode('block'); v = await vis(); ck('mode-block', v[1] !== 'none' && v[0] === 'none', v.join(','));
  // 쉬움·전체
  const cats = () => p.evaluate(() => Blockly.getMainWorkspace().getToolbox().getToolboxItems().length);
  // 파일이 없으면 카드 뒤 [클릭했을 때] 블록을 숨기고, 블록을 쌓으면 바로 보인다(261222)
  const canvas = () => p.evaluate(() => [document.getElementById('v2_start').hidden, Blockly.getMainWorkspace().getAllBlocks(false).length, getComputedStyle(document.querySelector('#blocklyDiv .blocklySvg > .blocklyWorkspace > .blocklyBlockCanvas')).visibility]);
  const c0 = await canvas();
  if (!c0[0]) {
    ck('start-hides-flag', c0[1] <= 1 && c0[2] === 'hidden', c0.join(','));
    await p.evaluate(() => { const b = Blockly.getMainWorkspace().newBlock('controls_whileUntil'); b.initSvg(); b.render(); window.__tmpb = b; }); await sleep(300);
    const c1 = await canvas(); ck('start-shows-stacked', c1[2] === 'visible', c1.join(','));
    await p.evaluate(() => window.__tmpb.dispose()); await sleep(300); await closeAlert();
  } else ck('start-hides-flag', false, '파일이 열려 있어 못 봄');
  await p.click('#level_seg [data-level="all"]'); await sleep(600); const nAll = await cats();
  await p.click('#level_seg [data-level="easy"]'); await sleep(600); const nEasy = await cats();
  ck('level-easy-all', nAll > nEasy && (await p.evaluate(() => PiboLevel.get())) === 'easy' && (await p.evaluate(() => localStorage.getItem('pibo_block_level'))) === 'easy', `all=${nAll} easy=${nEasy}`);
  // 쉬움 [불빛] 분류: 끄기 블록·색 블록이 있어야 쓸 수 있다
  const light = await p.evaluate(() => { const t = PiboLevel.toolbox(); const c = t.contents.find((x) => /불빛|Light/.test(x.name || '')); return c ? c.contents.map((x) => x.type) : null; });
  ck('easy-light-category', light && light.length >= 2, 'easy 불빛 contains: ' + JSON.stringify(light) + (PROD === 'pibo' ? ' (levels.js picks device_eye_off, which does not exist in piBo)' : ''));
  const colourInEasy = await p.evaluate(() => JSON.stringify(PiboLevel.toolbox()).includes('colour_picker'));
  ck('easy-has-colour-source', colourInEasy, 'easy toolbox has no colour block; the eye/LED colour block defaults to an empty variable (None) → TypeError when run');
  await p.click('#level_seg [data-level="all"]'); await sleep(500);
  // [⋯] 글자 크기 · 편집기 테마
  await mode('python');
  await p.click('#more_menu summary'); await sleep(200);
  const f0 = +(await p.inputValue('#fontsize'));
  await p.click('#more_menu [data-step="1"]'); await p.click('#more_menu [data-step="1"]'); await sleep(200);
  const f1 = +(await p.inputValue('#fontsize'));
  const fz = await p.evaluate(() => [getComputedStyle(document.querySelector('.CodeMirror')).fontSize, getComputedStyle(document.getElementById('result')).fontSize]);
  ck('fontsize', f1 === f0 + 2 && fz[0] === f1 + 'px' && fz[1] === fz[0], `${f0} -> ${f1}, ${fz.join(',')}`);
  const th0 = await p.evaluate(() => document.querySelector('.CodeMirror').className);
  await p.evaluate(() => { const c = document.getElementById('theme_check'); c.click(); }); await sleep(300);
  const th1 = await p.evaluate(() => document.querySelector('.CodeMirror').className);
  ck('editor-theme', th0 !== th1 && /pibo-(light|dark)/.test(th1), `${th0.match(/cm-s-[\w-]+/)} -> ${th1.match(/cm-s-[\w-]+/)}`);
  await p.keyboard.press('Escape');
  // 파일 열기 · 고치기 · Ctrl+S
  await p.evaluate(() => socket.emit('load', '/home/pi/code/a.py')); await sleep(700);
  await p.evaluate(() => codeEditor.setValue('print("edited")\n')); await sleep(300);
  let s = await st(); ck('dirty-mark', s.path === '/home/pi/code/a.py' && s.dirty !== '', JSON.stringify(s).slice(0, 120));
  await p.evaluate(() => { window.__emits = []; });
  await p.click('.CodeMirror'); await p.keyboard.press('Control+s'); await sleep(800);
  s = await st(); const saves = await p.evaluate(() => window.__emits.filter((e) => e === 'save').length);
  ck('ctrl-s', fs.readFileSync('/home/pi/code/a.py', 'utf8') === 'print("edited")\n' && s.dirty === '', `dirty=${s.dirty}`);
  ck('ctrl-s-once', saves === 1, `Ctrl+S sent ${saves} 'save' events (devmode.js capture handler clicks [저장] and index.js keydown also calls doSave)`);
  // Ctrl+Enter 실행
  await p.keyboard.press('Control+Enter'); s = await waitExit();
  ck('ctrl-enter-run', /edited/.test(s.out) && /\[exit\]/.test(s.out), s.out.slice(-60));
  // Ctrl+. 정지
  await p.evaluate(() => codeEditor.setValue('import time\nwhile True:\n  print("tick", flush=True)\n  time.sleep(0.2)\n'));
  await p.click('#execute'); await sleep(2500);
  const running = (await st()).ex;
  await p.keyboard.press('Control+.'); s = await waitExit(8000);
  ck('ctrl-dot-stop', running && !s.ex, `running=${running} chip=${s.chip}`);
  // [지우기]
  await p.click('#eraser'); await sleep(400); ck('eraser', (await st()).out === '');
  // Ctrl+P
  await p.click('#save'); await sleep(500);
  await p.keyboard.press('Control+p'); await p.waitForSelector('.v2-find:not([hidden]) input', { timeout: 3000 }).catch(() => {});
  await sleep(600); await p.keyboard.type('b.py'); await sleep(300); await p.keyboard.press('Enter'); await sleep(1200);
  ck('ctrl-p-open', (await st()).path === '/home/pi/code/b.py', (await st()).path);
  // 저장 안 한 채 [처음 화면] → 묻기
  await p.evaluate(() => codeEditor.setValue('x = 1\n')); await sleep(300);
  await p.click('#home_bt'); await sleep(600);
  const asked = await p.evaluate(() => { const c = document.getElementById('confirmPopup'); return c && getComputedStyle(c).display !== 'none'; });
  ck('home-unsaved-asks', asked && p.url().endsWith('/ide'), p.url());
  await p.evaluate(() => { const x = document.getElementById('confirmCancelBtn'); if (x) x.click(); }); await sleep(300);
  await p.evaluate(() => codeEditor.setValue('b\n')); await p.click('#save'); await sleep(500);
  // 오류 상자 — 파이썬
  await p.evaluate(() => socket.emit('load', '/home/pi/code/a.py')); await sleep(600);
  await p.evaluate(() => codeEditor.setValue('a = 1\nb = 2\nprint(c)\n')); await p.click('#save'); await sleep(400);
  await p.click('#execute'); s = await waitExit(); await sleep(500);
  const eb = await p.evaluate(() => { const e = document.getElementById('v2_errbox'); return e && !e.hidden && e.offsetParent ? e.textContent : ''; });
  ck('errbox-python', /3/.test(eb) && /c/.test(eb), eb.slice(0, 160));
  const errLine = await p.evaluate(() => [...document.querySelectorAll('.cm-pibo-errline, .CodeMirror .cm-pibo-errline')].length);
  ck('errbox-python-line', errLine > 0, 'marked lines: ' + errLine);
  // 오류 상자 — 블록: 1/0 을 출력하는 블록
  await mode('block');
  await p.evaluate(() => socket.emit('add_file', '/home/pi/code/err_blk.json')); await sleep(800); await closeAlert();
  const ids = await p.evaluate(() => {
    const ws = Blockly.getMainWorkspace(); ws.clear();
    Blockly.serialization.workspaces.load({ blocks: { languageVersion: 0, blocks: [{ type: 'flag_event', x: 20, y: 20, next: { block: { type: 'text_print', id: 'PRINT_OK', inputs: { TEXT: { block: { type: 'text', fields: { TEXT: 'ok' } } } },
      next: { block: { type: 'text_print', id: 'PRINT_BAD', inputs: { TEXT: { block: { type: 'math_arithmetic', id: 'DIV0', fields: { OP: 'DIVIDE' }, inputs: { A: { block: { type: 'math_number', fields: { NUM: 1 } } }, B: { block: { type: 'math_number', fields: { NUM: 0 } } } } } } } } } } } } ] } }, ws);
    return ws.getAllBlocks().length;
  });
  await sleep(400); await p.click('#save'); await sleep(500);
  await p.click('#execute'); s = await waitExit(); await sleep(600);
  const hl = await p.evaluate(() => [...document.querySelectorAll('.pibo-errblock')].map((e) => e.getAttribute('data-id')));
  const eb2 = await p.evaluate(() => document.getElementById('v2_errbox').textContent);
  ck('errbox-block', hl.length && hl.every((x) => ['PRINT_BAD', 'DIV0'].includes(x)), `blocks=${ids} highlighted=${JSON.stringify(hl)} box=${eb2.slice(0, 120)}`);
  ck('block-run-output', /ok/.test(s.out) && /ZeroDivisionError/.test(s.out), s.out.slice(-120));
  // 예제 갤러리
  await p.click('#more_menu summary'); await sleep(200); await p.click('#ex_menu_bt'); await sleep(1500);
  const cards = await p.$$eval('[data-file]', (l) => l.map((x) => x.getAttribute('data-file')));
  const exFiles = fs.readdirSync('/home/pi/examples').filter((n) => /\.(json|py)$/.test(n) && !/^dev_/.test(n)).sort();   // dev_*.py 는 개발자 스타일 + 파이썬에서만
  ck('examples-gallery', JSON.stringify([...cards].sort()) === JSON.stringify(exFiles), `${cards.length} cards vs ${exFiles.length} files`);
  const pickEx = exFiles.find((n) => /^speech_tts/.test(n)) || exFiles[0];
  await p.click(`[data-file="${pickEx}"]`); await sleep(1500);
  await p.evaluate(() => { const c = document.getElementById('confirmOkBtn'); if (c && c.offsetParent) c.click(); }); await sleep(1200);
  s = await st();
  const nb = await p.evaluate(() => Blockly.getMainWorkspace().getAllBlocks().length);
  ck('example-opens-copy', s.path === '/home/pi/code/' + pickEx && nb > 1 && !fs.existsSync(s.path), `${s.path} blocks=${nb}`);
  await p.click('#execute'); s = await waitExit(25000);
  ck('example-runs', /\[exit\]/.test(s.out) && !/Traceback/.test(s.out), s.out.slice(-200));
  if (s.ex) { await p.click('#stop'); await waitExit(8000); }
  // 전체화면 · 언어
  await p.click('#fullscreen_bt').catch(() => {}); await sleep(300);
  await p.selectOption('#language', 'en'); await sleep(800);
  ck('lang-en', (await p.evaluate(() => document.cookie)).includes('pibo_lang=en') && (await p.evaluate(() => Blockly.Msg.FLAG_EVENT)) && !/[가-힣]/.test(await p.evaluate(() => Blockly.Msg.FLAG_EVENT)));
  await p.selectOption('#language', 'ko'); await sleep(500);
  // 파이썬 편집기 들여쓰기(261222) — Tab 이 탭 글자를 넣어 자동 들여쓰기(빈칸)와 섞이면 실행할 때 TabError 가 났다
  await mode('python');
  const typed = async (init, keys) => {
    await p.evaluate((x) => { codeEditor.setValue(x); codeEditor.setCursor(codeEditor.lineCount(), 0); codeEditor.focus(); }, init);
    for (const k of keys) { if (/^(Enter|Tab|Shift\+Tab|Backspace)$/.test(k)) await p.keyboard.press(k); else await p.keyboard.type(k); }
    return p.evaluate(() => codeEditor.getValue());
  };
  const t4 = await typed('', ['if True:', 'Enter', 'print(1)', 'Enter', 'Shift+Tab', 'for i in range(2):', 'Enter', 'if i:', 'Enter', 'print(i)', 'Enter', 'Backspace', 'print(2)']);
  ck('editor-indent-new', t4 === 'if True:\n    print(1)\nfor i in range(2):\n    if i:\n        print(i)\n    print(2)', JSON.stringify(t4));
  const t2 = await typed('for i in range(3):\n  print(i)\n', ['Tab', 'print(i)']);
  ck('editor-indent-follows-file', t2 === 'for i in range(3):\n  print(i)\n  print(i)', JSON.stringify(t2));
  const tp = await p.evaluate(() => { codeEditor.setValue(''); codeEditor.replaceSelection('if True:\n\tprint(1)\n\tif True:\n\t\tprint(2)', 'end', 'paste'); return codeEditor.getValue(); });
  ck('editor-paste-tabs', tp === 'if True:\n    print(1)\n    if True:\n        print(2)', JSON.stringify(tp));
  const nl = await p.evaluate(async () => { codeEditor.setValue(Array.from({ length: 300 }, (_, i) => 'x = ' + i).join('\n')); await new Promise((r) => setTimeout(r, 300)); const n = document.querySelectorAll('.CodeMirror-line').length; codeEditor.setValue(''); return n; });
  ck('editor-find-all-lines', nl >= 300, nl);
  await mode('block');
  // 긴 출력(261222) — 다 끝나면 앞뒤가 모두 남고, 끝없이 찍는 프로그램도 6배 느린 노트북에서 [정지]가 바로 먹는다. 두 스타일
  for (const dev of [0, 1]) {
    const c2 = await b.newContext({ viewport: { width: 1366, height: 900 }, locale: 'ko-KR' });
    const q = await c2.newPage(); q.on('pageerror', (e) => errs.push('긴 출력: ' + e)); q.on('dialog', (d) => d.dismiss().catch(() => {}));
    if (dev) await c2.route('**/ide', async (r) => { const x = await r.fetch(); await r.fulfill({ response: x, headers: { ...x.headers(), 'set-cookie': 'pibo_style=dev; Path=/' }, body: await x.text() }); });
    if (dev) await c2.addCookies([{ name: 'pibo_style', value: 'dev', url: BASE }]);
    await q.goto(BASE + '/ide'); await q.waitForFunction(() => window.Blockly && typeof socket !== 'undefined' && window.PiboLevel, null, { timeout: 20000 }); await sleep(2500);
    const N = dev ? 'dev' : 'paper';
    const run = async (code) => { await q.evaluate((c) => { document.querySelector('div[name=codetype] button[name=python]').click(); document.getElementById('codepath').textContent = '/home/pi/code/a.py'; codeEditor.setValue(c); }, code); await sleep(500);
      await q.evaluate(() => { const x = document.getElementById('alertOkBtn'); if (x && x.offsetParent) x.click(); document.getElementById('execute').click(); }); };
    const done = async (t) => { const e = Date.now() + t; while (Date.now() < e && !(await q.evaluate(() => !document.getElementById('execute').disabled && /\[exit\]$/.test(document.getElementById('result').value)))) await sleep(100); return Date.now() - e + t; };
    await run('import time\nfor i in range(9000):\n  print("값", i)\n  if i % 300 == 0: time.sleep(0.06)\n'); await done(20000); await sleep(300);
    const o = await q.evaluate(() => { const v = document.getElementById('result').value, d = document.getElementById('v2_dterm'); const L = d && [...d.querySelectorAll('.v2-dterm__l')].map((e) => e.textContent.replace(/^\[[^\]]*\] /, '')); return { n: v.split('\n').filter((x) => /^값 \d+$/.test(x)).length, a: v.startsWith('값 0\n'), dn: L && L.filter((x) => /^값 \d+$/.test(x)).length, d0: L && L[0], stamp: d && d.querySelectorAll('.v2-dterm__t').length }; });
    ck('long-output-whole-' + N, o.n === 9000 && o.a && (!dev || (o.dn === 9000 && o.d0 === '값 0' && o.stamp >= 9000)), JSON.stringify(o));
    const cdp = await c2.newCDPSession(q);
    await run('i = 0\nwhile True:\n  print("값", i, "hello hello hello"); i += 1\n'); await sleep(7000);
    await cdp.send('Emulation.setCPUThrottlingRate', { rate: 6 }); await sleep(1500);
    const lag = await q.evaluate(async () => { let m = 0, l = performance.now(), n = 0; const e = l + 4000; while (performance.now() < e) { await new Promise((r) => setTimeout(r, 20)); const x = performance.now(); m = Math.max(m, x - l); l = x; n++; } return [Math.round(m), n, document.getElementById('result').value.length]; });
    const t1 = Date.now(); await q.evaluate(() => document.getElementById('stop').click()); const took = await done(10000);
    ck('endless-print-stop-' + N, lag[0] < 1200 && lag[2] < 200000 && took < 4000, `가장 길게 멈춘 때 ${lag[0]}ms(4초에 ${lag[1]}번 숨 돌림) · 화면에 ${lag[2]}자 · [정지] 뒤 ${took}ms 만에 끝남`);
    await c2.close();
  }
  // 성인용 파이썬 예제(261223) — 개발자 스타일 + 파이썬에서만 맨 앞에, 블록 모드·기본 스타일에는 없다
  {
    const c3 = await b.newContext({ viewport: { width: 1366, height: 768 }, locale: 'ko-KR' }), q = await c3.newPage(); q.on('pageerror', (e) => errs.push('dev 예제: ' + e));
    await c3.route('**/ide', async (r) => { const x = await r.fetch(); await r.fulfill({ response: x, headers: { ...x.headers(), 'set-cookie': 'pibo_style=dev; Path=/' }, body: await x.text() }); });
    await c3.addCookies([{ name: 'pibo_style', value: 'dev', url: BASE }]);
    await q.goto(BASE + '/ide'); await q.waitForFunction(() => window.Blockly && typeof socket !== 'undefined' && window.PiboExamples, null, { timeout: 20000 }); await sleep(2500);
    const setM = (m) => q.evaluate((x) => { const e = document.querySelector('div[name=codetype] button[name=' + x + ']'); if (!e.classList.contains('checked')) e.click(); }, m);
    const list = async () => { await q.evaluate(() => PiboExamples.open()); await sleep(900); return q.$$eval('[data-file]', (l) => l.map((x) => x.getAttribute('data-file'))); };
    const want = ['dev_speed.py', 'dev_inspect.py', 'dev_voice.py', 'dev_api.py'];
    await setM('block'); await sleep(500); const blk = await list(); await q.keyboard.press('Escape');
    await setM('python'); await sleep(500); const py = await list();
    ck('dev-examples-shown', JSON.stringify(py.slice(0, 4)) === JSON.stringify(want) && !blk.some((f) => /^dev_/.test(f)) && blk.length === exFiles.length, `파이썬 ${py.slice(0, 5)} · 블록 ${blk.length}개`);
    const same = [];
    for (const f of want) {
      if (!(await q.$('[data-file="' + f + '"]:visible').catch(() => null))) await list();
      await q.click('[data-file="' + f + '"]'); await sleep(900);
      const r = await q.evaluate(() => ({ path: document.getElementById('codepath').textContent, code: codeEditor.getValue(), py: document.querySelector('div[name=codetype] button[name=python]').classList.contains('checked') }));
      same.push(r.py && r.path === '/home/pi/code/' + f && r.code === fs.readFileSync('/home/pi/examples/' + f, 'utf8'));
    }
    ck('dev-examples-open', same.every(Boolean), JSON.stringify(same));
    await c3.close();
  }
  // [모니터 화면에 보여주기] — /show 그림이 바이트 그대로 와서 실행 화면에 그려지는지(261221, 네트워크 점검)
  const jpgB64 = '/9j/4AAQSkZJRgABAQAAAQABAAD/2wBDAAIBAQEBAQIBAQECAgICAgQDAgICAgUEBAMEBgUGBgYFBgYGBwkIBgcJBwYGCAsICQoKCgoKBggLDAsKDAkKCgr/2wBDAQICAgICAgUDAwUKBwYHCgoKCgoKCgoKCgoKCgoKCgoKCgoKCgoKCgoKCgoKCgoKCgoKCgoKCgoKCgoKCgoKCgr/wAARCAAIAAgDASIAAhEBAxEB/8QAHwAAAQUBAQEBAQEAAAAAAAAAAAECAwQFBgcICQoL/8QAtRAAAgEDAwIEAwUFBAQAAAF9AQIDAAQRBRIhMUEGE1FhByJxFDKBkaEII0KxwRVS0fAkM2JyggkKFhcYGRolJicoKSo0NTY3ODk6Q0RFRkdISUpTVFVWV1hZWmNkZWZnaGlqc3R1dnd4eXqDhIWGh4iJipKTlJWWl5iZmqKjpKWmp6ipqrKztLW2t7i5usLDxMXGx8jJytLT1NXW19jZ2uHi4+Tl5ufo6erx8vP09fb3+Pn6/8QAHwEAAwEBAQEBAQEBAQAAAAAAAAECAwQFBgcICQoL/8QAtREAAgECBAQDBAcFBAQAAQJ3AAECAxEEBSExBhJBUQdhcRMiMoEIFEKRobHBCSMzUvAVYnLRChYkNOEl8RcYGRomJygpKjU2Nzg5OkNERUZHSElKU1RVVldYWVpjZGVmZ2hpanN0dXZ3eHl6goOEhYaHiImKkpOUlZaXmJmaoqOkpaanqKmqsrO0tba3uLm6wsPExcbHyMnK0tPU1dbX2Nna4uPk5ebn6Onq8vP09fb3+Pn6/9oADAMBAAIRAxEAPwDn6KKKAP/Z';
  const live = [];
  for (let i = 0; i < 2; i++) {
    await p.evaluate(async (b) => { const bin = Uint8Array.from(atob(b), (c) => c.charCodeAt(0)); const fd = new FormData(); fd.append('data', new Blob([bin], { type: 'image/jpeg' }), 'f.jpg'); await fetch('/show', { method: 'POST', body: fd }); }, jpgB64);
    await sleep(700);
    live.push(await p.evaluate(() => { const im = document.getElementById('v2_live_img'); return [im.getAttribute('src') || '', im.naturalWidth]; }));
  }
  ck('show-live-binary', live.every(([u, w]) => /^blob:/.test(u) && w > 0) && live[0][0] !== live[1][0], JSON.stringify(live));
  ck('pageerror', errs.length === 0, errs.join(' / '));
  await b.close();
})().catch((e) => { console.log(`F-IDEUI-${PROD}-crash\tFAIL\t${e}`); process.exit(2); });
