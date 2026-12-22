// 기능 전수 조사 — AI 가르치기 화면(classifier_check.py 가 부른다). 한 줄에 'UI OK|FAIL|SKIP <이름> — <자세히>'
// 결과(저장한 모델·[시험] 답·check.html 결과 파일)는 C.out(JSON)에 — 파이썬이 로봇 쪽 추론과 견준다
const { chromium } = require('playwright');
const fs = require('fs');
const path = require('path');
const C = JSON.parse(process.argv[2]);
let fails = 0;
function rep(ok, name, detail) {
  if (ok === null) { console.log(`UI SKIP ${name} — ${detail || ''}`); return; }
  if (!ok) fails++;
  console.log(`UI ${ok ? 'OK' : 'FAIL'} ${name}${ok ? '' : ' — ' + (detail || '')}`);
}
const sleep = (ms) => new Promise((r) => setTimeout(r, ms));
const ctl = (name, v) => fs.writeFileSync(path.join(C.ctl, name), String(v));
const unctl = (name) => { try { fs.unlinkSync(path.join(C.ctl, name)); } catch (e) {} };
const hwLog = () => { try { return fs.readFileSync(C.hw_log, 'utf8').split('\n').filter(Boolean).map((l) => JSON.parse(l)); } catch (e) { return []; } };
const OUT = { saved: {}, check: null };
const SRC_NAME = { image: '이미지', hand: '손', face: '얼굴', pose: '포즈' };

(async () => {
  const browser = await chromium.launch({ args: ['--no-proxy-server', '--use-gl=swiftshader', '--enable-unsafe-swiftshader'] });
  const ctx = await browser.newContext({ viewport: { width: 1366, height: 900 }, locale: 'ko-KR', acceptDownloads: true });
  // 로봇 80번(IDE)은 없다 — 대문·사용권·서비스 끄기 요청은 여기서 받아 기록만
  const hits = [];
  await ctx.route(`http://${C.ip}/**`, (r) => { hits.push(r.request().url()); r.fulfill({ status: 200, contentType: 'text/html', body: '<!doctype html><title>home</title>HOME' }); });
  await ctx.route(`http://${C.ip}:80/**`, (r) => { hits.push(r.request().url()); r.fulfill({ status: 200, body: '{}' }); });
  await ctx.addInitScript(() => {
    window.__toasts = [];
    const watch = () => new MutationObserver((ms) => ms.forEach((m) => m.addedNodes.forEach((n) => {
      if (n.nodeType === 1 && n.classList && n.classList.contains('pb-toast')) window.__toasts.push(n.getAttribute('data-text'));
      if (n.nodeType === 1 && n.querySelectorAll) n.querySelectorAll('.pb-toast').forEach((x) => window.__toasts.push(x.getAttribute('data-text')));
    }))).observe(document.documentElement, { childList: true, subtree: true });
    if (document.documentElement) watch(); else document.addEventListener('DOMContentLoaded', watch);
  });
  const page = await ctx.newPage();
  const errors = [];
  page.on('pageerror', (e) => errors.push(String(e)));
  page.on('console', (m) => { if (m.type() === 'error' && !/favicon|Failed to load resource|net::ERR|WebSocket connection|XNNPACK delegate/.test(m.text())) errors.push('console: ' + m.text().slice(0, 200)); });
  const toasts = () => page.evaluate(() => window.__toasts.slice());
  const clearToasts = () => page.evaluate(() => { window.__toasts = []; });
  const camSrc = () => page.evaluate(() => document.getElementById('cam').src);
  const waitFrames = async (k = 2, ms = 15000) => {
    for (let i = 0; i < k; i++) {
      const s = await camSrc();
      await page.waitForFunction((s) => document.getElementById('cam').src !== s && document.getElementById('cam').complete, s, { timeout: ms });
    }
  };
  const count = (i) => page.evaluate((i) => parseInt((document.querySelector(`[data-count="${i}"]`) || {}).textContent || '0', 10) || 0, i);
  const kitConfirm = async (ms = 5000) => {
    await page.waitForSelector('.pb-confirm', { timeout: ms });
    return page.evaluate(() => ({ text: document.getElementById('pb_confirm_t').textContent, ok: document.querySelector('.pb-confirm [data-c=ok]').textContent,
      danger: document.querySelector('.pb-confirm [data-c=ok]').classList.contains('pb-btn--danger'), focusNo: document.activeElement === document.querySelector('.pb-confirm [data-c=no]') }));
  };
  const answerConfirm = (ok) => page.click(`.pb-confirm [data-c=${ok ? 'ok' : 'no'}]`);
  const hold = async (i, want, ms = 40000) => {
    const box = await page.locator(`.cls-hold[data-i="${i}"]`).boundingBox();
    await page.mouse.move(box.x + box.width / 2, box.y + box.height / 2);
    await page.mouse.down();
    const end = Date.now() + ms;
    while (Date.now() < end && (await count(i)) < want) await sleep(200);
    await page.mouse.up();
    await sleep(300);
    return count(i);
  };
  const extReady = (ms = 90000) => page.waitForFunction(() => document.getElementById('stage_loading').hidden, null, { timeout: ms });
  const bars = (sel) => page.evaluate((sel) => {
    const box = document.querySelector(sel);
    if (!box || box.classList.contains('is-idle') || !box.children.length) return null;
    return [...box.children].map((r) => ({ name: r.querySelector('.bar-name').textContent, p: parseFloat(r.querySelector('.bar-fill').style.width) / 100 }));
  }, sel);

  try {
    await page.goto(C.url, { waitUntil: 'load' });
    await page.waitForFunction(() => document.querySelectorAll('.cls-card').length === 2, null, { timeout: 15000 });
    // 빈 보관함 — [학습하러 가기] 옆에 [가져오기](261221)
    await page.click('#tabs button[data-tab="store"]');
    await page.waitForSelector('.store-empty', { timeout: 8000 }).catch(() => {});
    const emp = await page.evaluate(() => ({ imp: !!document.querySelector('.store-empty [data-import]'), top: !!document.querySelector('#store_import'),
      txt: (document.querySelector('.store-empty [data-import]') || {}).textContent || '' }));
    rep(emp.imp && emp.top && emp.txt === '가져오기', '빈 보관함에도 [가져오기](위 줄·빈 화면 둘 다)', JSON.stringify(emp));
    await page.click('#tabs button[data-tab="learn"]');
    await waitFrames(1, 20000);
    const s0 = await page.evaluate(() => ({ src: document.querySelector('#src_seg [aria-selected=true]').dataset.src, cards: document.querySelectorAll('.cls-card').length,
      ar: document.getElementById('stage').style.getPropertyValue('--ar-w') + 'x' + document.getElementById('stage').style.getPropertyValue('--ar-h'),
      opts: [...document.querySelectorAll('#cam_sel option')].map((o) => o.textContent), w: document.getElementById('cam').naturalWidth, h: document.getElementById('cam').naturalHeight }));
    const wantWH = C.dev === 'pibo' ? '320x240' : '240x320';
    rep(s0.src === 'image' && s0.cards === 2 && `${s0.w}x${s0.h}` === wantWH && s0.ar === wantWH,
      `처음: 이미지 · 종류 2개 · 카메라 그림 ${wantWH}(짧은 변 240) · 칸 비율도 그림대로`, JSON.stringify(s0));
    rep(s0.opts.length === 2 && /카메라$/.test(s0.opts[0]) && s0.opts[1] === 'cam1 · Fake USB Cam', '카메라 고르기 목록: 보드 + cam1 · 이름', JSON.stringify(s0.opts));

    const order = ['image', 'hand', 'face', 'pose'].filter((s) => C.imgs[s]);
    for (const src of order) {
      const I = C.imgs[src];
      const names = Object.keys(I.train);
      if (src !== 'image') {
        await clearToasts();
        await page.click(`#src_seg button[data-src="${src}"]`);
        const cf = await kitConfirm().catch(() => null);
        if (src === order[1]) {
          rep(cf && /예시가 지워져요/.test(cf.text) && !cf.danger, '모은 예시가 있을 때 소스 바꾸기 → 묻는 창', JSON.stringify(cf));
          await answerConfirm(false);
          await sleep(300);
          const still = await page.evaluate(() => document.querySelector('#src_seg [aria-selected=true]').dataset.src);
          rep(still === 'image' && (await count(0)) > 0, '묻는 창 [취소] → 소스·예시 그대로', still);
          await page.click(`#src_seg button[data-src="${src}"]`);
          await kitConfirm();
        }
        if (await page.$('.pb-confirm')) await answerConfirm(true);
        await sleep(300);
      }
      await extReady();
      // 종류 이름
      for (let i = 0; i < 2; i++) {
        await page.fill(`.cls-name[data-i="${i}"]`, names[i]);
        await page.press(`.cls-name[data-i="${i}"]`, 'Tab');
      }
      // 예시 모으기
      const want = src === 'image' ? 15 : 12;
      ctl('cam0', I.train[names[0]]);
      await waitFrames(2);
      const n0 = await hold(0, want);
      let n1;
      if (src === 'image') {
        const files = fs.readdirSync(I.train[names[1]]).map((f) => path.join(I.train[names[1]], f));
        await page.setInputFiles('.cls-photo input[data-i="1"]', files);
        await page.waitForFunction((n) => parseInt(document.querySelector('[data-count="1"]').textContent, 10) >= n, files.length, { timeout: 30000 }).catch(() => {});
        n1 = await count(1);
        rep(n1 === files.length, `이미지: [사진 올리기]로 ${files.length}장 → 예시 ${files.length}개`, String(n1));
      } else {
        ctl('cam0', I.train[names[1]]);
        await waitFrames(2);
        n1 = await hold(1, want);
      }
      rep(n0 >= want && n1 >= (src === 'image' ? 15 : want), `${src}: [꾹 눌러 모으기] 로 예시 모음 (${n0}, ${n1})`, `${n0} ${n1}`);
      if (src === 'hand') {
        // 점 표시 켜기·끄기 — 그림에 점이 그려지는지
        const inked = () => page.evaluate(() => { const c = document.getElementById('overlay'); const d = c.getContext('2d').getImageData(0, 0, c.width, c.height).data; let k = 0; for (let i = 3; i < d.length; i += 4) if (d[i]) k++; return k; });
        let onPx = 0;
        for (const [f] of I.test) {          // 손이 보이는 그림을 찾아서(PiBrain 세로 자르기면 손이 잘리기도 한다)
          ctl('cam0', f);
          await waitFrames(2);
          onPx = await inked();
          if (onPx > 100) break;
        }
        await page.click('#marks_toggle');
        await waitFrames(2);
        const offPx = await inked();
        await page.click('#marks_toggle');
        rep(onPx > 100 && offPx === 0, '손: [점 표시] 켜면 점·뼈대, 끄면 안 그림', `${onPx} ${offPx}`);
      }
      // 할 일 한 문장(261222): 다 모으면 [AI 가르치기]만 진하다
      const now = await page.evaluate(() => ({ say: document.getElementById('step_say').textContent, hot: document.querySelectorAll('.cls-hold.pb-btn--accent').length, train: !document.getElementById('train_btn').hidden }));
      rep(now.say && !now.hot && now.train, `${src}: 다 모으면 안내 한 문장 · [AI 가르치기]만 진하게`, JSON.stringify(now));
      // 가르치기
      await page.click('#train_btn');
      await page.waitForFunction(() => !document.getElementById('result_sec').hidden, null, { timeout: 180000 });
      const tr = await page.evaluate(() => ({ acc: document.getElementById('acc_big').textContent, conf: document.querySelectorAll('#confusion td').length,
        steps: [...document.querySelectorAll('#learn_steps li')].map((l) => l.dataset.state).join(','), bars: document.querySelectorAll('#learn_bars .bar').length }));
      const acc = parseInt(tr.acc, 10);
      rep(acc >= 0 && acc <= 100 && tr.conf === 4 && tr.steps === 'done,done,now', `${src}: [AI 가르치기] → 정확도 ${tr.acc} · 헷갈린 표 2x2 · 단계 ①② 끝 ③ 지금`, JSON.stringify(tr));
      // 저장
      const mname = `${SRC_NAME[src]}-시험`;
      await page.fill('#save_name', mname);
      await clearToasts();
      await page.click('#save_btn');
      await page.waitForFunction(() => !document.getElementById('saved_box').hidden, null, { timeout: 20000 }).catch(() => {});
      const sv = await page.evaluate(() => ({ code: document.getElementById('saved_code').textContent, path: document.getElementById('saved_path').textContent,
        steps: [...document.querySelectorAll('#learn_steps li')].map((l) => l.dataset.state).join(',') }));
      const list = await (await page.request.get(C.url + 'api/models')).json();
      const m = list.models.find((x) => x.name === mname);
      rep(m && m.source === src && JSON.stringify(m.classes) === JSON.stringify(names) && m.hasSamples && sv.code === `cf.load('/home/pi/mymodel/${mname}')` && sv.steps === 'done,done,done'
        && (await toasts()).some((t) => t.indexOf('저장했어요') >= 0),
        `${src}: [저장] → /api/models 에 (종류·소스·예시 있음) · 코드 cf.load(…) · 단계 ③ 끝`, JSON.stringify({ sv, m }));
      // [시험] — 저장한 모델로, 그림마다 답
      await page.click('#tabs button[data-tab="test"]');
      await page.click(`#test_list [data-pick="${mname}"]`);
      await extReady();
      const tests = [];
      for (const [file, cls] of I.test) {
        ctl('cam0', file);
        await waitFrames(8);   // 실제 카메라처럼 같은 장면을 여러 장 — 영상(VIDEO) 모드가 앞 사진에서 넘어온 추적을 털어 내게(261216)
        await sleep(500);
        const b = await bars('#test_bars');
        const ans = await page.textContent('#test_answer');
        let label = null, probs = null;
        if (b) { probs = b.map((x) => x.p); label = b.reduce((a, x) => (x.p > a.p ? x : a)).name; }
        tests.push({ file, cls, label, probs, ans });
      }
      const found = tests.filter((x) => x.label);
      const right = found.filter((x) => x.label === x.cls);
      rep(found.length >= Math.ceil(tests.length / 2), `${src}: [시험] 답이 나옴 (${found.length}/${tests.length} 찾음, 맞음 ${right.length})`, JSON.stringify(tests.map((x) => [path.basename(x.file), x.label, x.ans])));
      OUT.saved[src] = { name: mname, classes: names, tests };
      if (src === 'image') {
        // 사진으로 시험
        await page.setInputFiles('#photo_input', I.test[0][0]);
        await page.waitForFunction(() => document.getElementById('photo_result').textContent.length > 0, null, { timeout: 15000 }).catch(() => {});
        const pr = await page.textContent('#photo_result');
        rep(pr.indexOf(path.basename(I.test[0][0])) === 0 && pr.indexOf(I.test[0][1]) > 0, '이미지 [시험] 사진 올리기 → 답', pr);
      }
      await page.click('#tabs button[data-tab="learn"]');
      await sleep(300);
    }

    // check.html — 같은 점수 점검(브라우저 몫)
    const chkSrc = order.includes('hand') && C.mp ? 'hand' : 'image';
    {
      const I = C.imgs[chkSrc];
      const dir = path.join(C.tmp, 'check_imgs');
      fs.mkdirSync(dir, { recursive: true });
      I.test.forEach(([f]) => fs.copyFileSync(f, path.join(dir, path.basename(f))));
      const p2 = await ctx.newPage();
      p2.on('pageerror', (e) => errors.push('check.html: ' + e));
      await p2.goto(C.url + 'static/check.html', { waitUntil: 'load' });
      await p2.waitForFunction(() => document.querySelectorAll('#model option').length > 0 && document.getElementById('model').value, null, { timeout: 10000 });
      await p2.selectOption('#model', `${SRC_NAME[chkSrc]}-시험`);
      await p2.setInputFiles('#files', fs.readdirSync(dir).map((f) => path.join(dir, f)));
      await p2.click('#run');
      await p2.waitForFunction(() => !document.getElementById('save').disabled || /못했어요/.test(document.getElementById('msg').textContent), null, { timeout: 120000 });
      const msg = await p2.textContent('#msg');
      let browserJson = null;
      if (!(await p2.$eval('#save', (b) => b.disabled))) {
        const [dl] = await Promise.all([p2.waitForEvent('download'), p2.click('#save')]);
        browserJson = JSON.parse(fs.readFileSync(await dl.path(), 'utf8'));
      }
      rep(browserJson && browserJson.items.length === I.test.length && browserJson.where === 'browser', `check.html: ${chkSrc} 모델 · 사진 ${I.test.length}장 → [결과 파일 받기]`, msg);
      // 같은 사진을 거꾸로 된 순서로 한 번 더 — 사진마다 따로 봐야 하므로 결과가 같아야 한다
      await p2.reload({ waitUntil: 'load' });
      await p2.waitForFunction(() => document.querySelectorAll('#model option').length > 0 && document.getElementById('model').value, null, { timeout: 10000 });
      await p2.selectOption('#model', `${SRC_NAME[chkSrc]}-시험`);
      await p2.setInputFiles('#files', fs.readdirSync(dir).map((f) => path.join(dir, f)).reverse());
      await p2.click('#run');
      await p2.waitForFunction(() => !document.getElementById('save').disabled || /못했어요/.test(document.getElementById('msg').textContent), null, { timeout: 120000 });
      let browser2 = null;
      if (!(await p2.$eval('#save', (b) => b.disabled))) {
        const [dl2] = await Promise.all([p2.waitForEvent('download'), p2.click('#save')]);
        browser2 = JSON.parse(fs.readFileSync(await dl2.path(), 'utf8'));
      }
      OUT.check = { source: chkSrc, model_dir: path.join(C.tmp, 'snap', `${SRC_NAME[chkSrc]}-시험`), img_dir: dir, browser: browserJson, browser2 };
      await p2.close();
    }

    // 보관함 시험이 모델을 바꾸기 전에 떠 둔다(파이썬이 로봇 쪽 추론에 쓴다)
    fs.cpSync(C.models, path.join(C.tmp, 'snap'), { recursive: true });
    // 보관함 — 이어서 배우기 · 이름 바꾸기 · 내려받기 · 지우기
    await page.click('#tabs button[data-tab="store"]');
    await page.waitForSelector('.store-card');
    const cards = await page.evaluate(() => [...document.querySelectorAll('.store-card h3')].map((h) => h.textContent));
    rep(order.every((s) => cards.includes(`${SRC_NAME[s]}-시험`)), `보관함: 저장한 모델 ${order.length}개가 카드로`, JSON.stringify(cards));
    const img = '이미지-시험';
    const before = (await (await page.request.get(C.url + 'api/models')).json()).models.find((x) => x.name === img);
    await clearToasts();
    await page.click(`.store-card button[data-act="continue"][data-name="${img}"]`);
    const cfc = await kitConfirm().catch(() => null);   // 학습 탭에 예시가 남아 있으면 묻는다
    if (cfc) await answerConfirm(true);
    await page.waitForFunction(() => document.body.dataset.tab === 'learn', null, { timeout: 8000 });
    await sleep(400);
    const cont = await page.evaluate(() => ({ src: document.querySelector('#src_seg [aria-selected=true]').dataset.src, names: [...document.querySelectorAll('.cls-name')].map((e) => e.value),
      counts: [...document.querySelectorAll('[data-count]')].map((e) => parseInt(e.textContent, 10)), thumbs: document.querySelectorAll('.cls-thumbs img').length }));
    rep(cont.src === 'image' && JSON.stringify(cont.names) === JSON.stringify(before.classes) && JSON.stringify(cont.counts) === JSON.stringify(before.sampleCounts) && cont.thumbs > 0
      && (await toasts()).some((t) => t.indexOf('불러왔어요') >= 0),
      '[이어서 배우기] → 이미지로 · 종류 이름·예시 수·작은 그림 그대로', JSON.stringify({ cont, before: before.sampleCounts }));
    // 이어 온 뒤 그대로면 떠나도 안 묻는다 / 하나 더 모으면 묻는다
    await page.click('#home_bt');
    await sleep(600);
    const leftClean = page.url();
    rep(!(await page.$('.pb-confirm')) && /^http:\/\/[^/:]+\/$/.test(leftClean), '이어 온 뒤 그대로면 [처음 화면] → 묻지 않고 대문으로', leftClean);
    if (/\/$/.test(leftClean) && leftClean !== C.url) await page.goBack({ waitUntil: 'load' }).catch(() => {});
    await page.goto(C.url, { waitUntil: 'load' });
    await page.waitForFunction(() => document.querySelectorAll('.cls-card').length === 2, null, { timeout: 15000 });
    await extReady();
    ctl('cam0', C.imgs.image.train['빨간 공']);
    await waitFrames(2);
    await hold(0, 3);
    await clearToasts();
    await page.click('#home_bt');
    const lv = await kitConfirm().catch(() => null);
    rep(lv && /저장하지 않은 내용/.test(lv.text) && lv.ok === '나가기', '저장 안 한 예시가 있으면 [처음 화면] → 키트 창(나갈까요?)', JSON.stringify(lv));
    if (lv) await answerConfirm(false);
    await sleep(300);
    rep(page.url() === C.url, '[취소] → 그대로', page.url());
    // 종류 비우기 — 빨간 [비우기], 처음 포커스 [취소]
    await page.click('.cls-clear[data-i="0"]');
    const cc = await kitConfirm();
    await answerConfirm(false);
    await sleep(200);
    const afterNo = await count(0);
    await page.click('.cls-clear[data-i="0"]');
    await kitConfirm();
    await answerConfirm(true);
    await sleep(300);
    rep(cc.ok === '비우기' && cc.danger && cc.focusNo && /예시를 모두 지울까요/.test(cc.text) && afterNo > 0 && (await count(0)) === 0,
      '[비우기] → 빨간 [비우기]·포커스 [취소] · 취소면 그대로 · 비우면 0', JSON.stringify({ cc, afterNo }));
    // 종류 지우기(예시 있음)
    await hold(1, 2);
    await page.click('.cls-del[data-i="1"]');
    const cd = await kitConfirm();
    await answerConfirm(true);
    await sleep(300);
    rep(cd.danger && cd.ok === '지우기' && (await page.$$('.cls-card')).length === 1, '종류 지우기(예시 있음) → 빨간 [지우기] → 카드 하나', JSON.stringify(cd));
    // 종류 더하기 · 이름 겹침
    await page.click('#cls_add');
    await page.fill('.cls-name[data-i="1"]', await page.inputValue('.cls-name[data-i="0"]'));
    await clearToasts();
    await page.press('.cls-name[data-i="1"]', 'Tab');
    await sleep(300);
    rep((await toasts()).some((t) => /같은 이름|already|이름/.test(t)) && (await page.inputValue('.cls-name[data-i="1"]')) !== (await page.inputValue('.cls-name[data-i="0"]')),
      '종류 이름을 다른 종류와 같게 → 안내·되돌림', JSON.stringify(await toasts()));
    // 탭 닫기(새로 고침)도 묻는다 — 아직 저장 안 한 예시 없음(지웠다) → 하나 모으고
    await page.click('#cls_add');
    ctl('cam0', C.imgs.image.train['빨간 공']);
    await waitFrames(1);
    await hold(0, 2);
    let bu = null;
    page.once('dialog', async (d) => { bu = d.type(); await d.dismiss(); });
    await page.close({ runBeforeUnload: true });
    await sleep(800);
    await page.close();          // 묻는 창을 [취소]하면 닫히지 않는다 — 이제 그냥 닫는다
    rep(bu === 'beforeunload', '저장 안 한 예시가 있을 때 탭 닫기 → 브라우저가 묻는다(beforeunload)', String(bu));

    // 보관함 — 이름 바꾸기·내려받기·지우기 (새 페이지)
    const pg = await ctx.newPage();
    pg.on('pageerror', (e) => errors.push(String(e)));
    pg.on('dialog', (d) => d.accept());
    await pg.goto(C.url, { waitUntil: 'load' });
    await pg.click('#tabs button[data-tab="store"]');
    await pg.waitForSelector('.store-card');
    const openMenu = async (name) => { await pg.click(`.store-card:has(h3[title="${name}"]) .store-more__bt`); await sleep(200); };
    await openMenu(img);
    const menuOpen = await pg.evaluate(() => !!document.querySelector('.store-menu:not([hidden])'));
    await pg.click(`.store-menu:not([hidden]) [data-act="rename"]`);
    await pg.waitForSelector('#dlg:not([hidden])');
    await pg.fill('#dlg_input', '이미지-새이름');
    await pg.click('#dlg_ok');
    await sleep(800);
    const ls1 = (await (await pg.request.get(C.url + 'api/models')).json()).models.map((x) => x.name);
    const pj = JSON.parse(fs.readFileSync(path.join(C.models, '이미지-새이름', 'project.json'), 'utf8'));
    rep(menuOpen && ls1.includes('이미지-새이름') && !ls1.includes(img) && pj.name === '이미지-새이름' && !fs.existsSync(path.join(C.models, img)),
      '[⋯] → 이름 바꾸기 → 폴더·project.json 이름 바뀜', JSON.stringify({ ls1, pj: pj.name }));
    // 이미 있는 이름으로
    if (order.length > 1) {
      await pg.evaluate(() => { window.__toasts = []; });
      await openMenu('이미지-새이름');
      await pg.click(`.store-menu:not([hidden]) [data-act="rename"]`);
      await pg.waitForSelector('#dlg:not([hidden])');
      await pg.fill('#dlg_input', `${SRC_NAME[order[1]]}-시험`);
      await pg.click('#dlg_ok');
      await sleep(800);
      const t = await pg.evaluate(() => window.__toasts);
      rep(t.some((x) => /같은 이름/.test(x)) && fs.existsSync(path.join(C.models, '이미지-새이름')), '이름 바꾸기를 이미 있는 이름으로 → 안내(409)·그대로', JSON.stringify(t));
      // 나쁜 이름
      await pg.evaluate(() => { window.__toasts = []; });
      await openMenu('이미지-새이름');
      await pg.click(`.store-menu:not([hidden]) [data-act="rename"]`);
      await pg.waitForSelector('#dlg:not([hidden])');
      await pg.fill('#dlg_input', '../밖');
      await pg.click('#dlg_ok');
      await sleep(800);
      const t2 = await pg.evaluate(() => window.__toasts);
      rep(t2.length > 0 && !fs.existsSync(path.join(path.dirname(C.models), '밖')), '이름에 ../ → 막고 안내', JSON.stringify(t2));
    }
    // 내려받기
    await openMenu('이미지-새이름');
    const [dl] = await Promise.all([pg.waitForEvent('download'), pg.click('.store-menu:not([hidden]) a[download]')]);
    const zp = await dl.path();
    const zbuf = fs.readFileSync(zp);
    const names = [];
    for (let i = 0; i < zbuf.length - 4; i++) if (zbuf.readUInt32LE(i) === 0x02014b50) { const n = zbuf.readUInt16LE(i + 28); names.push(zbuf.slice(i + 46, i + 46 + n).toString('utf8')); }
    rep(names.length === 6 && names.every((n) => n.indexOf('이미지-새이름/') === 0) && dl.suggestedFilename() === '이미지-새이름.zip',
      '[⋯] → 내려받기 → 이미지-새이름.zip (폴더 안 파일 6개)', JSON.stringify({ names, fn: dl.suggestedFilename() }));
    // 가져오기(261221) — 방금 받은 zip 을 다시 넣으면 같은 이름이 있어 '이미지-새이름_1'. 예전 판(624) zip 은 안내
    await pg.evaluate(() => { window.__toasts = []; });
    await pg.setInputFiles('#import_input', zp);
    await pg.waitForSelector('.store-card h3[title="이미지-새이름_1"]', { timeout: 15000 }).catch(() => {});
    const ti = await pg.evaluate(() => window.__toasts.slice());
    const imDir = path.join(C.models, '이미지-새이름_1');
    const imFiles = fs.existsSync(imDir) ? fs.readdirSync(imDir).sort() : [];
    const imPj = imFiles.includes('project.json') ? JSON.parse(fs.readFileSync(path.join(imDir, 'project.json'), 'utf8')).name : '';
    rep(imFiles.length === 6 && imPj === '이미지-새이름_1' && ti.some((x) => /"이미지-새이름_1" 이름으로 가져왔어요\./.test(x)) && fs.existsSync(path.join(C.models, '이미지-새이름')),
      '[가져오기] → 받은 zip → 같은 이름이 있어 이미지-새이름_1(파일 6개·원래 것 그대로)·안내', JSON.stringify({ imFiles, imPj, ti }));
    if (C.old_zip) {
      await pg.evaluate(() => { window.__toasts = []; });
      await pg.setInputFiles('#import_input', C.old_zip);
      await sleep(1500);
      const to = await pg.evaluate(() => window.__toasts.slice());
      const dis = await pg.evaluate(() => [...document.querySelectorAll('[data-import]')].some((b) => b.disabled));
      rep(to.some((x) => /예전 판\(624\)/.test(x)) && !dis, '[가져오기] → 예전 판(624) 모델 zip → 안내·버튼 다시 켜짐', JSON.stringify({ to, dis }));
    }
    // 지우기 — 빨간 [지우기]
    await pg.evaluate(() => { window.__toasts = []; });
    await openMenu('이미지-새이름');
    await pg.click('.store-menu:not([hidden]) [data-act="delete"]');
    await pg.waitForSelector('.pb-confirm');
    const dd = await pg.evaluate(() => ({ ok: document.querySelector('.pb-confirm [data-c=ok]').textContent, danger: document.querySelector('.pb-confirm [data-c=ok]').classList.contains('pb-btn--danger') }));
    await pg.click('.pb-confirm [data-c=ok]');
    await sleep(800);
    const cards2 = await pg.evaluate(() => [...document.querySelectorAll('.store-card h3')].map((h) => h.textContent));
    rep(dd.danger && dd.ok === '지우기' && !cards2.includes('이미지-새이름') && !fs.existsSync(path.join(C.models, '이미지-새이름')),
      '[⋯] → 지우기 → 빨간 [지우기] → 카드·폴더 없어짐', JSON.stringify({ dd, cards2 }));
    // 다시 이어서 배우기 → 다시 가르쳐 같은 이름으로 저장 → 덮어쓰기 묻기
    if (order.includes('hand')) {
      const hn = `${SRC_NAME.hand}-시험`;
      await pg.click(`.store-card button[data-act="continue"][data-name="${hn}"]`);
      await pg.waitForFunction(() => document.body.dataset.tab === 'learn', null, { timeout: 8000 });
      await pg.waitForFunction(() => document.getElementById('stage_loading').hidden, null, { timeout: 90000 });
      ctl('cam0', C.imgs.hand.train['주먹']);
      const box = await pg.locator('.cls-hold[data-i="0"]').boundingBox();
      const c0 = await pg.evaluate(() => parseInt(document.querySelector('[data-count="0"]').textContent, 10));
      await pg.mouse.move(box.x + 5, box.y + 5); await pg.mouse.down();
      await pg.waitForFunction((c) => parseInt(document.querySelector('[data-count="0"]').textContent, 10) >= c + 3, c0, { timeout: 30000 }).catch(() => {});
      await pg.mouse.up();
      await pg.click('#train_btn');
      await pg.waitForFunction(() => !document.getElementById('result_sec').hidden, null, { timeout: 180000 });
      const sname = await pg.inputValue('#save_name');
      await pg.click('#save_btn');
      await pg.waitForSelector('.pb-confirm', { timeout: 8000 }).catch(() => {});
      const ow = await pg.evaluate(() => (document.getElementById('pb_confirm_t') || {}).textContent || '');
      if (await pg.$('.pb-confirm')) await pg.click('.pb-confirm [data-c=ok]');
      await pg.waitForFunction(() => !document.getElementById('saved_box').hidden, null, { timeout: 20000 }).catch(() => {});
      const m2 = (await (await pg.request.get(C.url + 'api/models')).json()).models.find((x) => x.name === hn);
      rep(sname === hn && /이미 있어요/.test(ow) && m2 && m2.sampleCounts[0] >= c0 + 3, '[이어서 배우기] → 더 모아 다시 가르치기 → 같은 이름 저장 → 덮어쓸까요? → 예시 수 늘어남',
        JSON.stringify({ sname, ow, counts: m2 && m2.sampleCounts, c0 }));
    }

    // 카메라 고르기 — cam1 로 바꾸기 · 실패하면 그대로 · 빠진 카메라
    await pg.click('#tabs button[data-tab="learn"]');
    ctl('cam1', C.imgs.image.test[C.imgs.image.test.length - 1][0]);
    ctl('cam0', C.imgs.image.test[0][0]);
    await pg.evaluate(() => { window.__toasts = []; });
    const t0 = Date.now() / 1000;
    await pg.selectOption('#cam_sel', '1');
    await sleep(2500);
    const ev = hwLog().filter((e) => e.t >= t0);
    const t1 = await pg.evaluate(() => window.__toasts);
    rep(ev.some((e) => e.kind === 'cam_open' && e.cam === 1) && ev.some((e) => e.kind === 'cam_release' && e.cam === 0) && t1.some((x) => /같은 카메라/.test(x))
      && (await pg.inputValue('#cam_sel')) === '1',
      '카메라 cam1 로 바꾸기 → 새 카메라 열고 옛 카메라 놓음 · 안내 한 번', JSON.stringify({ ev: ev.map((e) => e.kind + e.cam), t1 }));
    ctl('usb.json', JSON.stringify([{ cam: 1, dev: '/dev/video1', name: 'Fake USB Cam' }, { cam: 2, dev: '/dev/video3', name: 'Broken Cam' }]));
    ctl('fail2', 99);
    await pg.click('#cam_sel').catch(() => {});
    await sleep(500);
    await pg.keyboard.press('Escape');
    await pg.evaluate(() => { window.__toasts = []; });
    await pg.selectOption('#cam_sel', '2');
    await sleep(2500);
    const t2 = await pg.evaluate(() => window.__toasts);
    rep(t2.some((x) => /바꾸지 못했어요/.test(x)) && (await pg.inputValue('#cam_sel')) === '1', '고장 난 cam2 고르기 → 안내 · cam1 그대로', JSON.stringify({ t2, v: await pg.inputValue('#cam_sel') }));
    unctl('fail2');
    ctl('usb.json', '[]');
    await pg.dispatchEvent('#cam_sel', 'focus');
    await sleep(800);
    const opts = await pg.evaluate(() => [...document.querySelectorAll('#cam_sel option')].map((o) => o.textContent));
    rep(opts.includes('cam1 · (빠짐)'), '쓰던 USB 카메라가 빠지면 목록에 cam1 · (빠짐)', JSON.stringify(opts));
    unctl('usb.json');
    await pg.selectOption('#cam_sel', '0');
    await sleep(1500);

    // 카메라 실패 → 3초 뒤 두 번까지 스스로 다시 켬
    const toggle = async () => { await pg.click('#cam_toggle'); await sleep(700); };
    await toggle();                         // 끔
    ctl('fail0', 2);
    await pg.evaluate(() => { window.__toasts = []; });
    const s1 = await pg.evaluate(() => document.getElementById('cam').src);
    await toggle();                         // 켬 → 실패 2번 → 3초씩 두 번 다시 → 됨
    const okFrame = await pg.waitForFunction((s) => document.getElementById('cam').src !== s, s1, { timeout: 12000 }).then(() => true, () => false);
    const t3 = await pg.evaluate(() => window.__toasts);
    rep(okFrame && !t3.some((x) => /켜지 못했어요/.test(x)), '카메라가 두 번 실패해도 스스로 다시 켜서 그림이 옴(안내 없음)', JSON.stringify(t3));
    await toggle();
    ctl('fail0', 9);
    await pg.evaluate(() => { window.__toasts = []; });
    await toggle();
    await sleep(8000);
    const t4 = await pg.evaluate(() => window.__toasts);
    rep(t4.some((x) => /켜지 못했어요/.test(x)), '세 번 다 실패하면 [카메라를 켜지 못했어요] 안내', JSON.stringify(t4));
    unctl('fail0');
    await toggle(); await toggle();
    const back = await pg.waitForFunction((s) => document.getElementById('cam').src !== s, await pg.evaluate(() => document.getElementById('cam').src), { timeout: 8000 }).then(() => true, () => false);
    rep(back, '안내 뒤 [카메라 끄기]→[켜기] 로 다시 켜짐', '');

    // 탭이 가려지면 보내지 않음
    await pg.evaluate(() => { window.__n = 0; new MutationObserver(() => window.__n++).observe(document.getElementById('cam'), { attributes: true, attributeFilter: ['src'] }); });
    await pg.evaluate(() => { Object.defineProperty(document, 'hidden', { configurable: true, get: () => true }); document.dispatchEvent(new Event('visibilitychange')); });
    await sleep(1500);
    await pg.evaluate(() => { window.__n = 0; });
    await sleep(3000);
    const hiddenN = await pg.evaluate(() => window.__n);
    await pg.evaluate(() => { Object.defineProperty(document, 'hidden', { configurable: true, get: () => false }); document.dispatchEvent(new Event('visibilitychange')); });
    await sleep(2500);
    const shownN = await pg.evaluate(() => window.__n);
    const sh = hiddenN, sh2 = 0, resumed = shownN > 0;
    rep(sh === sh2 && resumed, '탭이 가려지면 카메라 그림을 안 보내고, 다시 보이면 보냄', `가려진 3초 동안 ${hiddenN}장, 다시 보인 뒤 ${shownN}장`);

    // 저장 안 한 것이 없으면 탭을 닫을 때 서비스 끄기(enable=off, keepalive)
    await pg.click('#tabs button[data-tab="store"]');
    hits.length = 0;
    const pg2 = await ctx.newPage();
    // 닫히는 순간의 요청은 가로채기(route)에서 가끔 사라진다(로봇에는 간다 — 진짜 80 서버로 24/24, 261222). 그래서 화면이 부른 것을 그 자리에서 적어 둔다
    await pg2.addInitScript(() => { const f = window.fetch; window.fetch = function (u, o) { if (/enable=off/.test(String(u))) localStorage.setItem('__audit_off', JSON.stringify({ u: String(u), keepalive: !!(o && o.keepalive) })); return f.apply(this, arguments); }; });
    await pg2.goto(C.url, { waitUntil: 'load' });
    // 고정 0.5초 대신 화면이 다 뜰 때까지(사용권을 쥠 + 앱 모듈이 끝까지 돎) — 느린 때 앱의 beforeunload 가 아직 안 걸려 실패했다(261221)
    await pg2.waitForFunction(() => window.PiboUI && PiboUI.leaseOwn && PiboUI.leaseOwn() && document.querySelector('#tabs button[data-tab="store"]'), null, { timeout: 15000 }).catch(() => {});
    await pg2.waitForFunction(() => (document.getElementById('step_say') || {}).textContent, null, { timeout: 15000 }).catch(() => {});   // 앱 스크립트가 그리는 글 — 여기까지 돌았으면 beforeunload 도 걸려 있다
    await sleep(1500);
    await pg2.close({ runBeforeUnload: true });
    let off = null;
    for (let i = 0; i < 40 && !off; i++) { await sleep(200); off = await pg.evaluate(() => { const v = localStorage.getItem('__audit_off'); localStorage.removeItem('__audit_off'); return v && JSON.parse(v); }); }
    rep(!!off && /\/classifier\?enable=off/.test(off.u) && off.keepalive, '깨끗한 화면 탭 닫기 → /classifier?enable=off 보냄(keepalive)', JSON.stringify(off));
    // 서버가 꺼지면 배너 → [다시 켜기] 는 페이지를 옮기지 않고(모은 예시 그대로) 서비스만 다시 켠다
    if (C.server) {
      await pg.click('#tabs button[data-tab="learn"]');
      await sleep(300);
      const cnt0 = await pg.evaluate(() => [...document.querySelectorAll('[data-count]')].map((e) => e.textContent).join(','));
      const url0 = pg.url();
      try { process.kill(-C.server.pid, 'SIGTERM'); } catch (e) { try { process.kill(C.server.pid, 'SIGTERM'); } catch (e2) {} }
      const ban = await pg.waitForSelector('.pb-banner', { timeout: 15000 }).then(() => pg.evaluate(() => ({ text: document.querySelector('.pb-banner__text').textContent,
        acts: [...document.querySelectorAll('.pb-banner__actions button')].map((b) => b.textContent) })), () => null);
      // 실제처럼: [다시 켜기]를 누르면(IDE 로 enable=on) 그다음에 서버가 켜진다 — 먼저 켜 두면 화면이 스스로 다시 붙어 버튼이 필요 없다
      hits.length = 0;
      await pg.evaluate(() => { window.__toasts = []; });
      await pg.click('.pb-banner__actions button >> nth=0').catch(() => {});
      await sleep(1000);
      const { spawn } = require('child_process');
      const child = spawn(C.server.cmd[0], C.server.cmd.slice(1), { env: Object.assign({}, process.env, C.server.env), detached: true, stdio: 'ignore' });
      fs.writeFileSync(path.join(C.tmp, 'server2.pid'), String(child.pid));
      const gone = await pg.waitForFunction(() => { const b = document.querySelector('.pb-banner'); return !b || b.hidden || !b.offsetParent; }, null, { timeout: 30000 }).then(() => true, () => false);
      const cnt1 = await pg.evaluate(() => [...document.querySelectorAll('[data-count]')].map((e) => e.textContent).join(','));
      rep(ban && /꺼졌어요/.test(ban.text) && ban.acts[0] === '다시 켜기' && hits.some((u) => /\/classifier\?enable=on/.test(u)) && gone && pg.url() === url0 && cnt0 === cnt1,
        '서버가 꺼지면 배너 → [다시 켜기] → 같은 페이지에서 다시 붙음 · 모은 예시 그대로', JSON.stringify({ ban, gone, on: hits.filter((u) => /enable=on/.test(u)).length, hits: hits.filter((u) => !/lease/.test(u)).slice(0, 5), url: pg.url() === url0, cnt0, cnt1 }));
    }
    rep(errors.length === 0, '화면 오류(pageerror) 없음', errors.slice(0, 5).join(' | '));
  } catch (e) {
    rep(false, '화면 시험이 중간에 멈춤', String(e).slice(0, 800));
  }
  fs.writeFileSync(C.out, JSON.stringify(OUT));
  await browser.close();
  process.exit(fails ? 1 : 0);
})();
