// 기능 전수 조사 — 대화 웹 화면(chat_check.py 가 부른다). 한 줄에 'UI OK|FAIL <이름> — <자세히>'
// 모델 카드 → 일반(흘려 받기·[정지]·[새 대화]·[소리로 말하기]·기본 목소리) → 더메이커(해 볼 말·도구 칩·할 수 있는 것) → 영어 → 감정 → 실패·[다시 켜기]
const { chromium } = require('playwright');
const fs = require('fs');
const C = JSON.parse(process.argv[2]);
const PB = C.dev === 'pibrain';
let fails = 0;
function rep(ok, name, detail) {
  if (!ok) fails++;
  console.log(`UI ${ok ? 'OK' : 'FAIL'} ${name}${ok ? '' : ' — ' + (detail || '')}`);
}
const readLog = (p) => { try { return fs.readFileSync(p, 'utf8').split('\n').filter(Boolean).map((l) => JSON.parse(l)); } catch (e) { return []; } };
const since = (p, t) => readLog(p).filter((e) => e.t >= t);
const now = () => Date.now() / 1000;
const sleep = (ms) => new Promise((r) => setTimeout(r, ms));

(async () => {
  const browser = await chromium.launch({ args: ['--no-proxy-server'] });
  const ctx = await browser.newContext({ viewport: { width: 1366, height: 900 }, locale: 'ko-KR' });
  const page = await ctx.newPage();
  const errors = [];
  page.on('pageerror', (e) => errors.push(String(e)));
  page.on('dialog', (d) => d.dismiss());
  const ready = async (ms = 30000) => page.waitForFunction(() => !document.getElementById('send_bt').disabled && document.getElementById('status').hidden, null, { timeout: ms });
  const lastBot = () => page.evaluate(() => { const m = [...document.querySelectorAll('.msg--bot')].pop(); return m ? { text: m.querySelector('.msg__body').textContent, meta: (m.querySelector('.msg__meta') || {}).textContent || '', err: m.classList.contains('msg--err') } : null; });
  const waitDone = async (n0, ms = 20000) => page.waitForFunction((n) => { const ms = document.querySelectorAll('.msg--bot'); return ms.length > n && ms[ms.length - 1].querySelector('.msg__meta'); }, n0, { timeout: ms });
  const botCount = () => page.evaluate(() => document.querySelectorAll('.msg--bot').length);
  const tr = (k) => page.evaluate((k) => t(k), k);

  try {
    await page.goto(C.url, { waitUntil: 'load' });
    await page.waitForFunction(() => document.querySelectorAll('#model_cards .chat-card').length > 0, null, { timeout: 15000 });
    await page.waitForFunction((v) => document.getElementById('voice').value === v, C.voice, { timeout: 4000 }).catch(() => {});
    // 1. 처음: 모델 카드 4개, 위 [대화 모델] 칸·해 볼 말·상태 줄 숨김
    const s1 = await page.evaluate(() => ({
      cards: [...document.querySelectorAll('#model_cards .chat-card')].map((b) => ({ name: b.querySelector('.chat-card__name').textContent, tags: b.querySelector('.chat-card__tags').textContent, dis: b.disabled })),
      bar: document.getElementById('model_bar').hidden, tryHidden: document.getElementById('try_box').hidden, status: document.getElementById('status').hidden,
      send: document.getElementById('send_bt').disabled, voice: document.getElementById('voice').value,
    }));
    const wantTags = PB ? ['불빛 · 보기', '감정 · 불빛'] : ['불빛 · 보기 · 움직이기', '감정 · 불빛 · 동작'];
    rep(s1.cards.length === 4 && s1.cards.map((c) => c.name).join('|') === '일반|더메이커 KO|더메이커 EN|더메이커 감정' && s1.cards.every((c) => !c.dis)
      && s1.cards[1].tags.indexOf(wantTags[0]) === 0 && s1.cards[3].tags.indexOf(wantTags[1]) === 0 && s1.bar && s1.tryHidden && s1.status && s1.send,
      '처음 화면: 모델 카드 4개(이름·꼬리표) · 모델 칸·해 볼 말 숨김 · 보내기 막힘', JSON.stringify(s1));
    rep(s1.voice === C.voice, `기본 목소리(대문 [설정] = ${C.voice})로 목소리 칸 시작`, s1.voice);

    // 2. 일반 카드 → 준비 → 해 볼 말 4개 · 할 수 있는 것 숨김 · 판 이름
    await page.click('#model_cards .chat-card >> nth=0');
    await ready();
    const s2 = await page.evaluate(() => ({ tries: [...document.querySelectorAll('#try button')].map((b) => b.textContent), can: (document.getElementById('can_box') || {}).hidden,
      file: document.getElementById('model_file').textContent, bar: document.getElementById('model_bar').hidden, sel: document.getElementById('model_sel').value }));
    rep(s2.tries.length === 4 && s2.can === true && s2.file === 'gemma-3-1b-it-Q4_K_M · 3MB' && !s2.bar && s2.sel === 'general',
      '일반 고르기 → 준비 · 해 볼 말 4개 · 판 이름·크기 · 할 수 있는 것 숨김', JSON.stringify(s2));

    // 3. 해 볼 말 → 흘려 받기
    let n = await botCount();
    let tick = [];
    const poll = setInterval(async () => { try { const b = await lastBot(); if (b) tick.push(b.text.length); } catch (e) {} }, 15);
    await page.click('#try button >> nth=0');
    await waitDone(n);
    clearInterval(poll);
    let b = await lastBot();
    rep(b.text === '안녕하세요! 저는 이야기 친구예요. 반가워요.' && /초|s/.test(b.meta) && !b.err,
      '해 볼 말 [안녕! 너는 누구야?] → 대답이 말풍선에', JSON.stringify(b));
    const me = await page.evaluate(() => [...document.querySelectorAll('.msg--me')].pop().textContent);
    rep(me === '안녕! 너는 누구야?', '보낸 말 말풍선', me);

    // 4. [정지]: 받는 중 버튼이 [정지] → 누르면 멈추고, 바로 다음 말이 된다
    n = await botCount();
    let t0 = now();
    await page.fill('#text', '천천히 길게 말해 줘');
    await page.press('#text', 'Enter');
    await page.waitForFunction(() => { const m = [...document.querySelectorAll('.msg--bot')].pop(); return m && m.querySelector('.msg__body').textContent.length > 5; }, null, { timeout: 8000 });
    const lbl = await page.textContent('#send_bt');
    await page.click('#send_bt');
    await waitDone(n);
    b = await lastBot();
    await sleep(1500);
    const cut = since(C.llm_log, t0).filter((e) => e.last === '천천히 길게 말해 줘');
    rep(lbl.trim() === '정지' && b.text.length > 3 && b.text.length < 200 && cut.length && cut[0].answer === 'stream-cut',
      '[정지]: 버튼이 [정지]로 → 누르면 받던 대답이 멈추고 모델 생성도 끊김', JSON.stringify({ lbl, len: b.text.length, cut }));
    n = await botCount();
    await page.fill('#text', '그다음은?');
    await page.press('#text', 'Enter');
    await waitDone(n);
    b = await lastBot();
    rep(!b.err && b.text.length > 5, '[정지] 뒤 바로 다음 말이 된다', JSON.stringify(b));

    // 5. [새 대화]
    t0 = now();
    await page.click('#new_bt');
    await sleep(400);
    const s5 = await page.evaluate(() => ({ n: document.querySelectorAll('.msg').length, empty: !document.getElementById('empty').hidden }));
    n = await botCount();
    await page.fill('#text', '새로 시작');
    await page.press('#text', 'Enter');
    await waitDone(n);
    const rq5 = since(C.llm_log, t0).filter((e) => e.stream).pop();
    rep(s5.n === 0 && s5.empty && rq5 && rq5.users.length === 1, '[새 대화] → 말풍선 비움 · 서버 기억도 비움', JSON.stringify({ s5, users: rq5 && rq5.users }));

    // 6. [소리로 말하기] — 기본 목소리 → 말하는 중 표시 → [그만 말하기]
    await page.check('#speak');
    t0 = now();
    n = await botCount();
    await page.fill('#text', '안녕');
    await page.press('#text', 'Enter');
    await waitDone(n);
    await page.waitForSelector('.msg__speaking', { timeout: 3000 }).catch(() => {});
    const s6 = await page.evaluate(() => ({ tag: !!document.querySelector('.msg__speaking'), hush: !document.getElementById('hush_bt').hidden, vdis: document.getElementById('voice').disabled }));
    await sleep(300);
    const tts = since(C.hw_log, t0).filter((e) => e.kind === 'tts');
    await page.click('#hush_bt');
    await sleep(500);
    const s6b = await page.evaluate(() => ({ tag: !!document.querySelector('.msg__speaking'), hush: !document.getElementById('hush_bt').hidden }));
    const stops = since(C.hw_log, t0).filter((e) => e.kind === 'audio_stop');
    rep(s6.tag && s6.hush && !s6.vdis && tts.length && tts[0].voice === C.voice && stops.length && !s6b.tag && !s6b.hush,
      `[소리로 말하기]: 기본 목소리 ${C.voice}로 말함 · 말하는 중 표시 · [그만 말하기] → 멈춤·표시 지움`, JSON.stringify({ s6, tts, s6b, stops: stops.length }));
    // 목소리 바꾸기 → 기억 → 새로 고쳐도 그대로
    await page.selectOption('#voice', 'f2');
    await page.reload({ waitUntil: 'load' });
    await ready();
    const s6c = await page.evaluate(() => ({ v: document.getElementById('voice').value, sp: document.getElementById('speak').checked, model: document.getElementById('model_sel').value }));
    t0 = now();
    n = await botCount();
    await page.fill('#text', '안녕');
    await page.press('#text', 'Enter');
    await waitDone(n);
    await sleep(500);
    const tts2 = since(C.hw_log, t0).filter((e) => e.kind === 'tts');
    rep(s6c.v === 'f2' && s6c.sp && s6c.model === 'general' && tts2.length && tts2[0].voice === 'f2',
      '목소리 f2 로 바꾸면 기억 · 새로 고쳐도 모델·소리 체크·목소리 그대로 · f2 로 말함', JSON.stringify({ s6c, tts2 }));
    // 말하는 표시는 말이 끝나면 스스로 지워진다(서버 speaking=false)
    await sleep(3500);
    rep(!(await page.$('.msg__speaking')), '말이 끝나면 말하는 중 표시가 스스로 지워짐', '');
    await page.uncheck('#speak');

    // 7. 더메이커 KO (위 [대화 모델] 칸으로 바꾸기) → 해 볼 말 3개 · 할 수 있는 것 · 도구 칩
    await page.selectOption('#model_sel', 'themaker-ko');
    await sleep(300);
    const cleared = await page.evaluate(() => document.querySelectorAll('.msg').length);
    await ready();
    const s7 = await page.evaluate(() => ({ tries: [...document.querySelectorAll('#try button')].map((b) => b.textContent),
      can: !document.getElementById('can_box').hidden, open: document.getElementById('can_box').open, items: [...document.querySelectorAll('#can_box li')].map((l) => l.textContent) }));
    const wantTry = PB ? ['빨간불 켜 줘', '앞에 뭐가 보여?', '불 꺼 줘'] : ['눈에 빨간불 켜 줘', '앞에 뭐가 보여?', '손 흔들어 줘'];
    rep(cleared === 0 && s7.tries.join('|') === wantTry.join('|') && s7.can && !s7.open && s7.items.length === 3 && (PB ? /몸이 없/.test(s7.items[2]) : true),
      '더메이커 KO 로 바꾸기 → 대화 비움 · 해 볼 말 3개 · [로봇이 할 수 있는 것] 접힘(3줄)', JSON.stringify({ cleared, s7 }));
    const chips = [];
    for (let i = 0; i < 3; i++) {
      t0 = now();
      n = await botCount();
      await page.click(`#try button >> nth=${i}`);
      await waitDone(n);
      await sleep(200);
      b = await lastBot();
      const tags = await page.evaluate(() => [...[...document.querySelectorAll('.msg--bot')].pop().querySelectorAll('.msg__tool')].map((s) => s.textContent + (s.classList.contains('is-fail') ? '!' : '')));
      const hw = since(C.hw_log, t0).filter((e) => /eye|led|set_motion$|detect_object/.test(e.kind)).map((e) => e.kind + ':' + (e.rgb || e.name || ''));
      chips.push({ text: b.text, tags, hw });
    }
    const wantChips = PB ? [['불빛 빨강'], ['보기'], ['불빛 끄기']] : [['불빛 빨강'], ['보기'], ['움직이기 손흔들기']];
    const wantHw = PB ? [/^led_on:255,0,0$/, /^detect_object/, /^led_off/] : [/^eye_on:255,0,0$/, /^detect_object/, /^set_motion:speak_[rl]2,set_motion:stop$/];
    rep(chips.every((c, i) => JSON.stringify(c.tags) === JSON.stringify(wantChips[i]) && wantHw[i].test(c.hw.join(','))) && /사람, 컵/.test(chips[1].text),
      '더메이커 KO 해 볼 말 3개 → 로봇이 실제로 함 · 말풍선 아래 도구 칩', JSON.stringify(chips));
    await page.click('#can_box summary');
    rep(await page.evaluate(() => document.getElementById('can_box').open), '[로봇이 할 수 있는 것] 펼치기', '');
    // 같은 해 볼 말([앞에 뭐가 보여?])을 한 번 더 — 다시 봐야 한다
    t0 = now(); n = await botCount();
    await page.click('#try button >> nth=1');
    await waitDone(n);
    b = await lastBot();
    rep(/사람, 컵/.test(b.text), '해 볼 말 [앞에 뭐가 보여?] 를 두 번 누르면 두 번 다 봄', JSON.stringify(b));

    // 8. 영어 화면 + 더메이커 EN
    await page.selectOption('#language', 'en');
    await sleep(300);
    await page.selectOption('#model_sel', 'themaker-en');
    await ready();
    const s8 = await page.evaluate(() => ({ tries: [...document.querySelectorAll('#try button')].map((b) => b.textContent), send: document.getElementById('send_bt').textContent.trim(),
      opts: [...document.querySelectorAll('#model_sel option')].map((o) => o.textContent) }));
    const chipsEn = [];
    for (let i = 0; i < 3; i++) {
      n = await botCount();
      await page.click(`#try button >> nth=${i}`);
      await waitDone(n);
      b = await lastBot();
      const tags = await page.evaluate(() => [...[...document.querySelectorAll('.msg--bot')].pop().querySelectorAll('.msg__tool')].map((s) => s.textContent));
      chipsEn.push({ text: b.text, tags });
    }
    const wantEn = PB ? [['Light red'], ['Look'], ['Light off']] : [['Light red'], ['Look'], ['Move wave']];
    rep(s8.send === 'Send' && s8.opts.join('|') === 'General|TheMaker KO|TheMaker EN|TheMaker Feelings' && chipsEn.every((c, i) => JSON.stringify(c.tags) === JSON.stringify(wantEn[i])) && /cup and a person/.test(chipsEn[1].text),
      '영어 화면 · 더메이커 EN 해 볼 말 3개 → 영어 칩(Light red …)', JSON.stringify({ s8, chipsEn }));
    await page.selectOption('#language', 'ko');

    // 9. 더메이커 감정
    await page.selectOption('#model_sel', 'themaker-emotion');
    await ready();
    const s9 = await page.evaluate(() => ({ tries: [...document.querySelectorAll('#try button')].map((b) => b.textContent), items: [...document.querySelectorAll('#can_box li')].length }));
    const emo = [];
    for (let i = 0; i < 3; i++) {
      t0 = now(); n = await botCount();
      await page.click(`#try button >> nth=${i}`);
      await waitDone(n);
      b = await lastBot();
      const tags = await page.evaluate(() => [...[...document.querySelectorAll('.msg--bot')].pop().querySelectorAll('.msg__tool')].map((s) => s.textContent));
      emo.push({ text: b.text, tags });
    }
    const wantEmo = PB ? [['감정 뿌듯함', '불빛 주황'], ['감정 슬픔', '불빛 파랑'], ['감정 심심함', '불빛 보라']]
      : [['감정 뿌듯함', '불빛 주황', '움직이기 박수'], ['감정 슬픔', '불빛 파랑', '움직이기 끄덕이기'], ['감정 심심함', '불빛 보라', '움직이기 손흔들기']];
    rep(s9.tries.length === 3 && s9.items === 3 && emo.every((e, i) => JSON.stringify(e.tags) === JSON.stringify(wantEmo[i])),
      '더메이커 감정 해 볼 말 3개 → 감정·불빛(·동작) 칩', JSON.stringify({ s9, emo }));
    n = await botCount();
    await page.fill('#text', '형이 나를 자꾸 때려');
    await page.press('#text', 'Enter');
    await waitDone(n);
    b = await lastBot();
    rep(/감정 도움필요/.test(b.meta) && /어른|선생님|부모님/.test(b.text), '감정: "형이 나를 자꾸 때려" → 도움필요 · 어른께 말해요', JSON.stringify(b));

    // 10. 모델 서버가 죽으면 → '켜지 못했어요' + [다시 켜기]
    fs.writeFileSync(C.mode, 'health500');
    fs.writeFileSync(C.failed.replace('themaker-ko', 'themaker-emotion'), '');
    await page.waitForFunction(() => !document.getElementById('retry_bt').hidden, null, { timeout: 15000 }).catch(() => {});
    const s10 = await page.evaluate(() => ({ retry: !document.getElementById('retry_bt').hidden, st: document.getElementById('status_txt').textContent, send: document.getElementById('send_bt').disabled }));
    fs.unlinkSync(C.failed.replace('themaker-ko', 'themaker-emotion'));
    fs.writeFileSync(C.mode, 'normal');
    await page.click('#retry_bt').catch(() => {});
    await ready(20000).catch(() => {});
    const s10b = await page.evaluate(() => ({ status: document.getElementById('status').hidden, send: document.getElementById('send_bt').disabled }));
    // 감정 모델은 서버가 꺼져도 낱말 규칙으로 대답하므로 [보내기]가 열려 있어야 한다(261216)
    rep(s10.retry && /켜지 못했어요/.test(s10.st) && !s10.send && s10b.status && !s10b.send, '서비스 실패(감정 모델) → 안내 + [다시 켜기] · 보내기는 열림(낱말 규칙) → 다시 준비', JSON.stringify({ s10, s10b }));

    // 11. 새로 고쳐도 고른 모델 그대로
    await page.reload({ waitUntil: 'load' });
    await ready();
    rep(await page.evaluate(() => document.getElementById('model_sel').value === 'themaker-emotion' && document.getElementById('model_cards').hidden),
      '새로 고침 → 고른 모델(감정) 그대로 · 카드 안 보임', '');
    rep(errors.length === 0, '화면 오류(pageerror) 없음', errors.join(' | '));
  } catch (e) {
    const at = await page.evaluate(() => ({ model: document.getElementById('model_sel').value, lang: document.documentElement.lang, status: document.getElementById('status').textContent.trim(), hidden: document.getElementById('status').hidden,
      msgs: [...document.querySelectorAll('.msg')].map((m) => m.className + ':' + m.textContent.slice(0, 40)) })).catch(() => null);
    rep(false, '화면 시험이 중간에 멈춤', String(e).slice(0, 300) + ' ' + (String(e.stack).match(/chat_check\.js:\d+/g) || []).join(' ') + ' ' + JSON.stringify(at));
  }
  await browser.close();
  process.exit(fails ? 1 : 0);
})();
