// 코딩 화면에서 예전 판·다른 제품의 블록 프로그램을 열어 본다(261222) — edge_check.py 가 부른다: node edge_ui.js <주소> <제품>
// 서버 없이 화면만 띄우고 socket.io 로 오는 'update' 를 그대로 넣는다
const { chromium } = require('playwright');
const [,, BASE, DEV] = process.argv;
let n = 0;
const ck = (ok, d) => console.log(`F-EDGE-UI-${DEV}-${++n} ${ok ? 'OK' : 'FAIL'} ${String(d).replace(/\n/g, ' ')}`);
const say = (v, next) => ({ type: 'speech_tts_play', fields: { voice: v }, inputs: { text: { shadow: { type: 'text', fields: { TEXT: 'a' } } } }, ...(next ? { next: { block: next } } : {}) });
const file = (b) => JSON.stringify({ blocks: { languageVersion: 0, blocks: Array.isArray(b) ? b : [b] } });
(async () => {
  const b = await chromium.launch(); const p = await b.newPage(); const errs = [];
  p.on('pageerror', (e) => errs.push(String(e).slice(0, 120)));
  await p.goto(BASE + '/ide');
  await p.waitForFunction(() => window.Blockly && typeof socket !== 'undefined' && typeof workspace !== 'undefined' && Blockly.Msg.CONTROLS_IF_MSG_IF, null, { timeout: 20000 });
  await p.waitForTimeout(1200);
  const open = async (code, path) => {
    await p.evaluate(([code, filepath]) => { for (const f of (socket._callbacks['$update'] || [])) f({ code, filepath }); }, [code, path]);
    await p.waitForTimeout(500);
    const r = await p.evaluate(() => ({ path: $('#codepath').text(), dot: $('#codecheck').html().length > 0, types: workspace.getAllBlocks(false).map((x) => x.type),
      pop: getComputedStyle(document.getElementById('alertPopup')).display !== 'none' ? document.getElementById('alertPopup').innerText.replace(/\s+/g, ' ').trim() : '' }));
    if (r.pop) { await p.click('#alertOkBtn'); await p.waitForTimeout(150); }
    return r;
  };
  const A = file({ type: 'flag_event', x: 40, y: 40, next: { block: { type: 'controls_repeat_ext' } } });
  let r = await open(A, '/home/pi/code/a.json');
  ck(r.types.length >= 2 && !r.pop && !r.dot, `지금 블록만 있으면 말없이 열린다 ${r.types}`);
  // 지운 문장 블록이 가운데·맨 끝에, 지운 값 블록이 칸 안에
  r = await open(file({ type: 'flag_event', x: 40, y: 40, next: { block: { type: 'speech_gtts_play', next: { block: say('f1', { type: 'text_print', inputs: { TEXT: { block: { type: 'speech_translate', inputs: {} } } }, next: { block: { type: 'speech_gtts_play' } } }) } } } }), '/home/pi/code/b.json');
  ck(JSON.stringify(r.types.filter((t) => t !== 'text')) === '["flag_event","speech_tts_play","text_print"]' && /3/.test(r.pop) && r.path === '/home/pi/code/b.json', `없어진 블록 3개만 빼고 열고 알린다: ${r.types} — ${r.pop}`);
  ck(!r.dot, "열기만 했으면 '고침'(●)이 아니다");
  r = await open(file([{ type: 'no_such_block', x: 40, y: 40, next: { block: { type: 'text_print' } } }, { type: 'no_such_value', x: 300, y: 40 }]), '/home/pi/code/c.json');
  ck(r.types.filter((t) => t !== 'text').join() === 'text_print' && /2/.test(r.pop), `맨 위 블록이 없어졌어도 아래는 남는다: ${r.types} — ${r.pop}`);
  // 못 여는 파일 — 원래 파일의 이름과 블록이 그대로여야 한다(전엔 읽다 만 블록이 원래 이름 아래에 남아 저장하면 덮어썼다)
  await open(A, '/home/pi/code/a.json');
  r = await open('{"blocks":{"languageVersion":0,"blocks":[{"type":"flag_event","next":{"block":{"type":"text_print","inputs":{"NOPE":{"block":{"type":"text"}}}}}}]}}', '/home/pi/code/d.json');
  ck(r.path === '/home/pi/code/a.json' && r.types.includes('controls_repeat_ext') && !r.dot && !!r.pop, `못 여는 파일이면 원래 작업 그대로: ${r.path} ${r.types} 고침표시 ${r.dot} — ${r.pop}`);
  r = await open('이건 블록 파일이 아님', '/home/pi/code/e.json');
  ck(r.path === '/home/pi/code/a.json' && r.types.includes('controls_repeat_ext') && !!r.pop, `글자 파일이어도 원래 작업 그대로 — ${r.pop}`);
  // 지난번에 열어 둔 파일이 깨졌을 때(다시 접속) — 알리고 [클릭했을 때] 하나로 시작한다. 이름은 비운다(저장이 그 파일을 덮지 않게)
  await p.evaluate((bad) => { workspace.clear(); for (const f of (socket._callbacks['$init'] || [])) f({ codepath: '/home/pi/code/z.json', codetext: bad, path: '/home/pi/code' }); },
    '{"blocks":{"languageVersion":0,"blocks":[{"type":"flag_event","next":{"block":{"type":"text_print","inputs":{"NOPE":{"block":{"type":"text"}}}}}}]}}');
  await p.waitForTimeout(700);
  r = await p.evaluate(() => ({ path: $('#codepath').text(), types: workspace.getAllBlocks(false).map((x) => x.type), pop: document.getElementById('alertPopup').innerText.replace(/\s+/g, ' ').trim(), on: getComputedStyle(document.getElementById('alertPopup')).display !== 'none' }));
  ck(r.path === '' && r.types.join() === 'flag_event' && r.on, `지난번 파일이 깨졌으면 알리고 처음 모양으로: '${r.path}' ${r.types} — ${r.pop}`);
  ck(errs.length === 0, `페이지 오류 ${errs.length} ${errs[0] || ''}`);
  await b.close();
})().catch((e) => { console.log('멈춤', e); process.exit(1); });
