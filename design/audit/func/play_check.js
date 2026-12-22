/* 로봇 놀이 화면 기능 조사(play_check.py 가 부른다) — 버튼을 실제로 눌러 API 요청·화면 변화를 본다
   node play_check.js <pibo|pibrain> <url> <첫 번호>
   줄마다 `F-PLAY-<n> OK|FAIL [ui 제품] 설명`. FAIL 이 있으면 끝 코드 1 */
const { chromium } = require('playwright');

(async () => {
  const [dev, url, n0] = process.argv.slice(2);
  let n = parseInt(n0, 10);
  let failed = 0;
  const out = (ok, d) => { if (!ok) failed++; console.log(`F-PLAY-${n++} ${ok ? 'OK' : 'FAIL'} [화면 ${dev}] ${d}`); };
  const api = (p) => new URL(p, url).toString();
  const browser = await chromium.launch({ args: ['--no-proxy-server'] });
  const ctx = await browser.newContext({ viewport: { width: 1366, height: 900 }, locale: 'ko-KR' });
  await ctx.addInitScript(() => { try { localStorage.setItem('language', 'ko'); } catch (e) { /* */ } });
  const page = await ctx.newPage();
  const errors = [];
  const port = new URL(url).port;
  page.on('pageerror', (e) => errors.push('pageerror: ' + e.message));
  page.on('console', (m) => {
    if (m.type() !== 'error') return;
    const loc = (m.location() && m.location().url) || '';
    // 기기의 IDE(80)·도움말(8080) 은 시험 환경에 없다 — 사용권·enable=off 요청 실패는 빼고 센다
    if (/^http:\/\/[^/:]+(\/|:8080\/)/.test(loc)) return;
    if (/ERR_CONNECTION_REFUSED/.test(m.text()) && !loc.includes(':' + port)) return;
    errors.push('console: ' + m.text() + ' @ ' + loc);
  });
  const reqs = [];
  page.on('request', (r) => { if (r.url().includes('/api/')) reqs.push({ url: r.url(), method: r.method(), body: r.postData() }); });
  const posts = (path) => reqs.filter((r) => r.method === 'POST' && new URL(r.url).pathname === path).map((r) => { try { return JSON.parse(r.body || '{}'); } catch (e) { return {}; } });
  const sleep = (ms) => new Promise((r) => setTimeout(r, ms));
  const fetchJson = async (p, body) => {
    const r = await fetch(api(p), body ? { method: 'POST', headers: { 'Content-Type': 'application/json' }, body: JSON.stringify(body) } : {});
    return r.json();
  };
  const visible = (sel) => page.locator(sel).first().isVisible().catch(() => false);
  async function step(name, fn) {
    try { const r = await fn(); out(r[0], name + ': ' + r[1]); } catch (e) { out(false, name + ': 예외 ' + String(e.message || e).split('\n')[0]); }
  }
  async function clickWait(sel, path, method = 'POST') {
    const [resp] = await Promise.all([
      page.waitForResponse((r) => new URL(r.url()).pathname === path && r.request().method() === method, { timeout: 5000 }),
      page.click(sel),
    ]);
    let j = null; try { j = await resp.json(); } catch (e) { /* */ }
    return { status: resp.status(), json: j, body: (() => { try { return JSON.parse(resp.request().postData() || '{}'); } catch (e) { return {}; } })() };
  }
  async function kitConfirm(ok) {
    await page.waitForSelector('.pb-confirm [data-c=ok]', { timeout: 3000 });
    const t = await page.textContent('#pb_confirm_t');
    await page.click('.pb-confirm [data-c=' + (ok ? 'ok' : 'no') + ']');
    return t;
  }

  await page.goto(url, { waitUntil: 'load' });
  await page.waitForSelector('#home_grid .kids-big', { timeout: 10000 });
  const C = await fetchJson('/api/content');
  const guide = (k, l = 'ko') => C.guides[k][l];

  // ── 처음 화면
  await step('처음 화면 카드', async () => {
    const cls = await page.$$eval('#home_grid .kids-big', (bs) => bs.map((b) => b.className.match(/kids-big--(\w+)/)[1]));
    const want = dev === 'pibo' ? ['pet', 'drive'] : ['pet', 'art'];
    await sleep(500);
    const sum = await page.$$eval('#home_sum .kids-sumi b', (bs) => bs.map((b) => b.textContent));
    const title = await page.textContent('#home_t');
    return [JSON.stringify(cls) === JSON.stringify(want) && sum.length === (dev === 'pibo' ? 1 : 2) && !sum.includes('…') && !!title, `카드 ${cls} 요약 ${JSON.stringify(sum)} 제목 '${title}'`];
  });

  // ── 키우기
  await step('[키우기] 들어가기', async () => {
    const r = await clickWait('.kids-big--pet', '/api/pet/mode');
    await page.waitForSelector('#v_pet:not([hidden]) .kids-act', { timeout: 3000 });
    const acts = await page.$$eval('#pet_acts .kids-act', (bs) => bs.map((b) => b.getAttribute('data-act') + (b.querySelector('.kids-act__hw') ? b.querySelector('.kids-act__hw').textContent : '')));
    const want = dev === 'pibrain' ? ['feed1', 'play2', 'sleep3', 'wash4'] : ['feed', 'play', 'sleep', 'wash'];
    const stats = await page.$$eval('#pet_stats .kids-stat', (rs) => rs.length);
    const svg = await page.$eval('#pet_art', (e) => !!e.querySelector('svg'));
    return [r.body.on === true && JSON.stringify(acts) === JSON.stringify(want) && stats === 3 && svg, `mode on · 버튼 ${acts} · 수치 ${stats}줄 · 친구 그림 ${svg}`];
  });

  for (const act of ['feed', 'play', 'sleep', 'wash', 'feed']) {
    await step(`돌보기 버튼 [${act}]`, async () => {
      await sleep(400);
      const r = await clickWait(`#pet_acts [data-act=${act}]`, '/api/pet/act');
      await sleep(150);
      const bub = await page.textContent('#pet_bubble');
      const bubVis = await visible('#pet_bubble');
      const vals = await page.$$eval('#pet_stats .kids-stat__v', (vs) => vs.map((v) => +v.textContent));
      const want = [r.json.after.hunger, r.json.after.mood, r.json.after.sleepy];
      const onBars = await page.$$eval('#pet_stats .kids-stat', (rs) => rs.map((r) => r.querySelectorAll('.kids-stat__bar i.on').length));
      return [r.status === 200 && r.body.act === act && bubVis && bub === guide(r.json.reaction) && JSON.stringify(vals) === JSON.stringify(want) && JSON.stringify(onBars) === JSON.stringify(want),
        `반응 ${r.json.reaction} 말풍선 '${bub}' 수치 ${vals} 막대 ${onBars} (서버 ${want})`];
    });
  }

  await step('친구 그림 누르기 → 쓰다듬기', async () => {
    const before = posts('/api/pet/act').length;
    const r = await clickWait('#pet_art', '/api/pet/act');
    const hearts = await page.$$eval('.kids-heart', (h) => h.length);
    return [r.body.act === 'pet' && r.status === 200 && hearts >= 1 && posts('/api/pet/act').length === before + 1, `act ${r.body.act} 하트 ${hearts}`];
  });

  await step('친구 그림 문질러 쓰다듬기(한 번만)', async () => {
    await sleep(2700);
    const before = posts('/api/pet/act').length;
    const box = await page.locator('#pet_art').boundingBox();
    const cx = box.x + box.width / 2, cy = box.y + box.height / 2;
    await page.mouse.move(cx, cy); await page.mouse.down();
    for (let i = 0; i < 8; i++) { await page.mouse.move(cx + (i % 2 ? -70 : 70), cy, { steps: 4 }); await sleep(40); }
    await page.mouse.up();
    await sleep(600);
    const acts = posts('/api/pet/act').slice(before);
    const hearts = await page.$$eval('.kids-heart', (h) => h.length);
    return [acts.length === 1 && acts[0].act === 'pet' && hearts >= 1, `요청 ${JSON.stringify(acts.map((a) => a.act))} 하트 ${hearts}`];
  });

  // 기기 입력(파이보 머리 터치 / piBrain 버튼) — 화면에 '눌림' 표시와 말풍선. 들어온 뒤 첫 입력부터 보여야 한다
  for (const k of [1, 2]) {
    await step(`로봇 ${dev === 'pibo' ? '머리 터치' : '버튼 1(밥)'} ${k}번째 → 화면 표시`, async () => {
      await sleep(2700);
      await fetchJson('/api/fake/input', { input: dev === 'pibo' ? 'touch' : 'b1' });
      let shown = false;
      for (let i = 0; i < 30 && !shown; i++) { await sleep(100); shown = await visible('#pet_input'); }
      const t = shown ? await page.textContent('#pet_input') : '';
      const p = await fetchJson('/api/pet');
      return [shown, `#pet_input ${shown ? "'" + t + "'" : '안 보임'} (서버 last_input ${p.last_input.act}/${p.last_input.reaction})` +
        (shown ? '' : ' — play.js petPoll: S.lastInputT 가 0 이면(들어온 뒤 첫 입력) showInput 을 건너뛴다')];
    });
    await page.waitForSelector('#pet_input', { state: 'hidden', timeout: 5000 }).catch(() => {});
  }

  await step('꾸미기 — 이름·색·모자·안경·성격 고르고 [완료]', async () => {
    await page.click('#custom_bt');
    await page.waitForSelector('#dlg_custom:not([hidden])', { timeout: 2000 });
    const pv0 = await page.innerHTML('#cu_preview');
    await page.click('#cu_names .kids-chip >> nth=1');
    const nm = await page.inputValue('#cu_name');
    await page.click('#cu_colors .kids-swatch >> nth=2');
    await page.click('#cu_hats .kids-chip >> nth=1');
    await page.click('#cu_glasses .kids-chip >> nth=1');
    await page.click('#cu_kinds .kids-kind >> nth=1');
    const pv1 = await page.innerHTML('#cu_preview');
    const kindKey = Object.keys(C.pet.kinds)[1];
    const r = await clickWait('#cu_save', '/api/pet/profile');
    await sleep(200);
    const hidden = !(await visible('#dlg_custom'));
    const p = await fetchJson('/api/pet');
    const nameShown = await page.textContent('#pet_name');
    const kindShown = await page.textContent('#pet_kind');
    const ok = r.status === 200 && r.body.name === C.pet.names_ko[1] && nm === C.pet.names_ko[1] && r.body.color === C.pet.colors[2] && r.body.hat === 'cap' &&
      r.body.glasses === true && r.body.kind === kindKey && hidden && p.profile.hat === 'cap' && p.stats.kind === kindKey && pv0 !== pv1 &&
      nameShown === C.pet.names_ko[1] && kindShown.includes(C.pet.kinds[kindKey].ko);
    return [ok, `보냄 ${JSON.stringify(r.body)} · 창 닫힘 ${hidden} · 미리보기 바뀜 ${pv0 !== pv1} · 이름 '${nameShown}' 성격 '${kindShown}'`];
  });

  await step('꾸미기 창 [취소]로 닫기', async () => {
    await page.click('#custom_bt');
    await page.waitForSelector('#dlg_custom:not([hidden])', { timeout: 2000 });
    await page.click('#dlg_custom [data-close]');
    await sleep(400);
    const still = await visible('#dlg_custom');
    if (still) await page.evaluate(() => { document.getElementById('dlg_custom').hidden = true; });
    const profiles = posts('/api/pet/profile').length;
    return [!still, still ? '[취소]를 눌러도 창이 그대로(play.js 에 [data-close] 처리가 없다 — cards.js 551행에만 있음)' : '닫힘'];
  });

  await step('관찰 일기 열기·[닫기]', async () => {
    await page.click('#graph_bt');
    await page.waitForSelector('#dlg_graph:not([hidden])', { timeout: 2000 });
    const svg = await page.$eval('#gr_chart', (e) => !!e.querySelector('svg'));
    const leg = await page.$$eval('#gr_legend span', (s) => s.length);
    const rates = await page.textContent('#gr_rates');
    await page.click('#dlg_graph [data-close]');
    await sleep(400);
    const still = await visible('#dlg_graph');
    if (still) await page.evaluate(() => { document.getElementById('dlg_graph').hidden = true; });
    return [svg && leg === 3 && !!rates && !still, `그래프 ${svg} 범례 ${leg} 빠르기 '${rates.slice(0, 40)}…' · [닫기] ${still ? '눌러도 창이 그대로(닫을 방법 없음 — 새로 고침뿐)' : '닫힘'}`];
  });

  await step('[←] 처음 화면으로 — 키우기 끄기', async () => {
    const r = await clickWait('#v_pet [data-go=home]', '/api/pet/mode');
    await sleep(200);
    return [r.body.on === false && (await visible('#v_home')), `mode on=${r.body.on} 처음 화면 ${await visible('#v_home')}`];
  });

  // ── 조종하기 (파이보)
  if (dev === 'pibo') {
    await step('[조종하기] 들어가기', async () => {
      await page.click('.kids-big--drive');
      await page.waitForSelector('#v_drive:not([hidden]) .kids-dbtn', { timeout: 3000 });
      const pad = await page.$$eval('#dpad [data-drive]', (bs) => bs.map((b) => b.getAttribute('data-drive')));
      const mv = await page.$$eval('#dmotions [data-drive]', (bs) => bs.length);
      return [JSON.stringify(pad) === JSON.stringify(['forward1', 'left', 'home', 'right', 'backward1']) && mv === C.drive.motion.length, `방향 ${pad} 동작 ${mv}`];
    });
    await step('조종 버튼 모두 누르기 → /api/drive · 로봇 동작', async () => {
      const ids = C.drive.move.map((x) => x.id).concat(C.drive.motion.map((x) => x.id), ['home']);
      const log0 = (await fetchJson('/api/fake/log')).log.length;
      const badc = [];
      for (const id of ids) {
        const r = await clickWait(`[data-drive="${id}"]`, '/api/drive');
        if (r.status !== 200 || r.body.id !== id) badc.push(id + ':' + r.status);
        for (let i = 0; i < 40; i++) { await sleep(60); const s = await fetchJson('/api/drive'); if (!s.running) break; }
        await sleep(350);
      }
      const mv = (await fetchJson('/api/fake/log')).log.slice(log0).filter((e) => e[0] === 'motion').map((e) => e[1]);
      const miss = ids.filter((id) => id !== 'home' && !mv.includes(id));
      const on = await page.$$eval('[data-drive].is-on', (b) => b.length);
      return [!badc.length && !miss.length && on === 0, `${ids.length}개 · 실패 ${badc} · 로그에 없는 동작 ${miss} · 끝난 뒤 켜진 표시 ${on}`];
    });
    await step('눈 7색 · 표정 4개 누르기 → /api/drive/look, 끄기 · 지우기', async () => {
      const ids = await page.$$eval('#v_drive [data-look]', (b) => b.map((e) => e.dataset.look));
      const want = C.drive.eye.map((x) => 'eye:' + x.id).concat('eye:off', C.drive.face.map((x) => 'face:' + x.id), 'face:off');
      const badc = [];
      for (const id of ids) {
        const r = await clickWait(`[data-look="${id}"]`, '/api/drive/look');
        await sleep(120);
        const on = await page.$$eval(`[data-look^="${id.split(':')[0]}:"].is-on`, (b) => b.map((e) => e.dataset.look).join());
        if (r.status !== 200 || on !== (id.endsWith(':off') ? '' : id)) badc.push(`${id}:${r.status}:${on}`);
      }
      const imgs = await page.$$eval('#v_drive [data-look] img', (i) => i.filter((e) => e.naturalWidth === 128).length);
      return [JSON.stringify(ids) === JSON.stringify(want) && !badc.length && imgs === C.drive.face.length, `${ids.length}개 · 그림 ${imgs} · 틀림 ${badc}`];
    });
    await step('동작 중 [←] → 멈춤(home) 보냄', async () => {
      const before = posts('/api/drive').length;
      await page.click('[data-drive="handshaking"]');
      await page.click('#v_drive [data-go=home]');
      await sleep(500);
      const sent = posts('/api/drive').slice(before).map((b) => b.id);
      return [sent.includes('home') && (await visible('#v_home')), `보낸 것 ${sent}`];
    });
  }

  // ── 픽셀 그림 (piBrain)
  if (dev === 'pibrain') {
    const shows = () => posts('/api/art/show');
    const lastShow = async () => { await sleep(250); const s = shows(); return s[s.length - 1]; };
    const cellPt = async (x, y) => {
      const b = await page.locator('#ar_canvas').boundingBox();
      const st = await page.evaluate(() => ({ w: +document.getElementById('ar_canvas').style.width.replace('px', '') }));
      const w = await page.evaluate(() => document.querySelectorAll('#ar_size .kids-seg__b.is-on span')[0].textContent);
      const cols = +w.split('×')[0];
      const s = st.w / cols;
      return [b.x + (x + 0.5) * s, b.y + (y + 0.5) * s];
    };
    const tapCell = async (x, y) => { const [px, py] = await cellPt(x, y); await page.mouse.click(px, py); };
    const tool = (i) => page.click(`#ar_tools .kids-seg__b >> nth=${i}`);
    const lcdAt = async (x, y) => page.evaluate(async ([u, x, y]) => {
      const img = new Image(); img.src = u + '?t=' + Date.now(); await img.decode();
      const c = document.createElement('canvas'); c.width = 240; c.height = 320; const g = c.getContext('2d'); g.drawImage(img, 0, 0);
      return Array.from(g.getImageData(x, y, 1, 1).data.slice(0, 3));
    }, [api('/api/fake/lcd.png'), x, y]);
    const hex = (c) => C.art_palette[c].replace('#', '').match(/../g).map((h) => parseInt(h, 16));

    await step('[픽셀 그림] 들어가기', async () => {
      const r = await clickWait('.kids-big--art', '/api/art/mode');
      await page.waitForSelector('#v_art:not([hidden]) #ar_canvas', { timeout: 3000 });
      await sleep(300);
      const pal = await page.$$eval('#ar_palette .kids-art__sw', (b) => b.length);
      const sizes = await page.$$eval('#ar_size .kids-seg__b', (b) => b.map((x) => x.textContent));
      const s = await lastShow();
      return [r.body.on === true && pal === 12 && sizes.length === 2 && s && s.w === 12 && s.cells.length === 192, `mode on · 색 ${pal} · 크기 ${sizes} · 첫 show ${s && s.w}x${s && s.h}`];
    });
    await step('연필로 칠하기 → LCD 같은 색', async () => {
      await page.click('#ar_palette .kids-art__sw >> nth=3');
      await tool(0);
      await tapCell(0, 0); await tapCell(5, 7);
      const s = await lastShow();
      await sleep(200);
      const px = await lcdAt(5 * 20 + 10, 7 * 20 + 10);
      return [s.cells[0] === 3 && s.cells[7 * 12 + 5] === 3 && JSON.stringify(px) === JSON.stringify(hex(3)), `칸 0=${s.cells[0]} 칸(5,7)=${s.cells[89]} LCD ${px}`];
    });
    await step('끌어서 칠하기(한 줄)', async () => {
      await page.click('#ar_palette .kids-art__sw >> nth=6');
      const [x0, y0] = await cellPt(0, 10); const [x1] = await cellPt(11, 10);
      await page.mouse.move(x0, y0); await page.mouse.down(); await page.mouse.move(x1, y0, { steps: 24 }); await page.mouse.up();
      const s = await lastShow();
      const row = s.cells.slice(120, 132);
      return [row.every((c) => c === 6), `10번째 줄 ${row}`];
    });
    await step('지우개', async () => {
      await tool(1); await tapCell(0, 0);
      const s = await lastShow();
      const on = await page.$$eval('#ar_palette .kids-art__sw.is-on', (b) => b.length);
      return [s.cells[0] === 0 && on === 0, `칸 0=${s.cells[0]} 색 선택 표시 ${on}`];
    });
    await step('지우개 중 색 고르면 연필로', async () => {
      await page.click('#ar_palette .kids-art__sw >> nth=9');
      const t = await page.$$eval('#ar_tools .kids-seg__b', (b) => b.findIndex((x) => x.classList.contains('is-on')));
      return [t === 0, `도구 ${t}`];
    });
    await step('채우기', async () => {
      await tool(2); await tapCell(11, 0);
      const s = await lastShow();
      // 10번째 줄(초록)이 막아 위쪽 빈 칸만 칠해지고 아래 5줄(60칸)은 그대로여야 한다
      const zeros = s.cells.filter((c) => c === 0).length;
      const upper = s.cells.slice(0, 120).filter((c, i) => i !== 89).every((c) => c === 9);
      return [upper && s.cells[89] === 3 && s.cells.slice(120, 132).every((c) => c === 6) && zeros === 60 && s.cells.slice(132).every((c) => c === 0),
        `위쪽 다 칠함 ${upper} · 아래 빈 칸 ${zeros}(기대 60) · 다른 색 칸 그대로 ${s.cells[89]},${s.cells[120]}`];
    });
    await step('되돌리기', async () => {
      await page.click('#ar_undo');
      const s = await lastShow();
      return [s.cells[11] === 0 && s.cells[0] === 0 && s.cells[89] === 3, `(11,0)=${s.cells[11]} (5,7)=${s.cells[89]}`];
    });
    await step('모두 지우기(확인창) → 되돌리기 → 저장', async () => {
      await page.click('#ar_clear');
      const q = await kitConfirm(true);
      const s1 = await lastShow();
      await page.click('#ar_undo');
      const s2 = await lastShow();
      const r = await clickWait('#ar_save', '/api/art/save');
      const stepsNull = (r.body.steps[0] || []).filter((x) => x === null).length;
      return [s1.cells.every((c) => c === 0) && s2.cells[89] === 3 && r.status === 200,
        `확인창 '${q}' · 지움 ${s1.cells.every((c) => c === 0)} · 되돌림 ${s2.cells[89] === 3} · 저장 ${r.status} ${JSON.stringify(r.json && r.json.error)} · 보낸 steps 의 null ${stepsNull}개` +
        (r.status !== 200 ? ' — play.js ar_undo: 지운 뒤 새 배열에 steps.length = u.n 을 넣어 빈 칸(null)이 생기고, 서버 pixel.check 가 bad step 400' : '')];
    });
    await step('[다시 보기](모두 지우기 → 되돌리기 뒤)', async () => {
      const r = await clickWait('#ar_replay', '/api/art/replay');
      return [r.status === 200, `${r.status} ${JSON.stringify(r.json)}`];
    });
    // 저장이 실패했으면 그림첩이 비어 있으니 깨끗하게 하나 그려 저장해 둔다
    await page.evaluate(() => {});
    await step('새 그림 → 그려서 [저장] → 그림첩·칭찬', async () => {
      await page.click('#ar_new');
      if (await page.$('.pb-confirm')) await kitConfirm(true);
      await sleep(200);
      await page.click('#ar_palette .kids-art__sw >> nth=4'); await tool(0);
      await tapCell(1, 1); await tapCell(2, 2);
      const log0 = (await fetchJson('/api/fake/log')).log.length;
      const r = await clickWait('#ar_save', '/api/art/save');
      await sleep(400);
      const pics = await page.$$eval('#ar_gallery .kids-art__pic', (b) => b.length);
      const cnt = await page.textContent('#ar_count');
      const lg = (await fetchJson('/api/fake/log')).log.slice(log0);
      const praised = lg.some((e) => e[0] === 'say' && e[1] === guide('art_done'));
      return [r.status === 200 && pics === r.json.items.length && cnt.startsWith(String(r.json.items.length) + ' /') && praised,
        `저장 ${r.status} id ${r.json && r.json.id} · 그림첩 ${pics} · '${cnt}' · 칭찬 ${praised}`];
    });
    await step('[장 더하기] → 2장, 앞 장 비침', async () => {
      await page.click('.kids-art__frame--add');
      const fr = await page.$$eval('#ar_frames .kids-art__frame:not(.kids-art__frame--add)', (b) => b.length);
      const dis = await page.$eval('#ar_play', (b) => b.disabled);
      const s = await lastShow();
      return [fr === 2 && !dis && s.cells[13] === 4, `장 ${fr} · 재생 버튼 ${dis ? '꺼짐' : '켜짐'} · 새 장이 앞 장 복사 ${s.cells[13] === 4}`];
    });
    await step('[다시 보기] 복사한 장 → LCD 가 그 장 그림으로 끝남', async () => {
      await tapCell(3, 3);
      await sleep(300);
      const r = await clickWait('#ar_replay', '/api/art/replay');
      let playing = 'replay';
      for (let i = 0; i < 70 && playing; i++) { await sleep(100); playing = (await fetchJson('/api/art')).playing; }
      const px = await lcdAt(1 * 20 + 10, 1 * 20 + 10);
      const ok = JSON.stringify(px) === JSON.stringify(hex(4));
      return [r.status === 200 && ok, `보낸 steps ${r.body.steps.length}개 · 끝난 LCD (1,1)=${px} 기대 ${hex(4)}` +
        (ok ? '' : ' — [장 더하기]가 칸은 복사하고 steps 는 [] 로 두어(play.js arFrames add) 다시 보기가 빈 바탕에서 새로 칠한 칸만 그리고 끝난다 → LCD 에 그림이 사라진 채로 남음')];
    });
    await step('[재생] → 움직이는 그림, 빠르기 바꾸면 다시, [멈춤]', async () => {
      const r = await clickWait('#ar_play', '/api/art/play');
      const lbl1 = await page.textContent('#ar_play span');
      const r2 = await clickWait('#ar_fps .kids-seg__b >> nth=2', '/api/art/play');
      const st = await fetchJson('/api/art');
      const r3 = await clickWait('#ar_play', '/api/art/stop');
      await sleep(300);
      const lbl2 = await page.textContent('#ar_play span');
      const st2 = await fetchJson('/api/art');
      return [r.body.frames.length === 2 && r.body.fps === 4 && r2.body.fps === 8 && st.playing === 'play' && r3.status === 200 && st2.playing === null && lbl1 !== lbl2,
        `play ${r.body.frames.length}장 fps ${r.body.fps}→${r2.body.fps} 상태 ${st.playing}→${st2.playing} 버튼 '${lbl1}'→'${lbl2}'`];
    });
    await step('재생 중 칠하면 재생 멈춤', async () => {
      await clickWait('#ar_play', '/api/art/play');
      await tapCell(6, 6);
      await sleep(400);
      const st = await fetchJson('/api/art');
      const lbl = await page.textContent('#ar_play span');
      return [st.playing === null && lbl === (await page.evaluate(() => t('play_art_play'))), `상태 ${st.playing} 버튼 '${lbl}'`];
    });
    await step('장 지우기(×)', async () => {
      await page.click('#ar_frames .kids-art__frame >> nth=1 >> .kids-art__x');
      const fr = await page.$$eval('#ar_frames .kids-art__frame:not(.kids-art__frame--add)', (b) => b.length);
      return [fr === 1, `장 ${fr}`];
    });
    await step('저장 후 그림첩에서 열기', async () => {
      const r = await clickWait('#ar_save', '/api/art/save');
      await page.click('#ar_new');
      await sleep(200);
      const blank = (await lastShow()).cells.every((c) => c === 0);
      await page.click('#ar_gallery .kids-art__pic >> nth=0');
      await sleep(500);
      const s = await lastShow();
      const fr = await page.$$eval('#ar_frames .kids-art__frame:not(.kids-art__frame--add)', (b) => b.length);
      return [r.status === 200 && blank && s.cells[13] === 4 && fr === 1, `새 그림 빈칸 ${blank} · 열기 (1,1)=${s.cells[13]} 장 ${fr}`];
    });
    await step('그림첩 지우기(×, 확인창)', async () => {
      const n1 = await page.$$eval('#ar_gallery .kids-art__pic', (b) => b.length);
      await page.click('#ar_gallery .kids-art__pic >> nth=0 >> .kids-art__x');
      const q = await kitConfirm(true);
      await sleep(400);
      const n2 = await page.$$eval('#ar_gallery .kids-art__pic', (b) => b.length);
      return [n2 === n1 - 1, `${n1} → ${n2} · '${q}'`];
    });
    await step('크기 24×32 바꾸기(그린 것 있으면 묻기)', async () => {
      await tapCell(0, 0);
      await page.click('#ar_size .kids-seg__b >> nth=1');
      const q = await kitConfirm(true);
      const s = await lastShow();
      return [s.w === 24 && s.h === 32 && s.cells.length === 768, `'${q}' → show ${s.w}x${s.h}`];
    });
    await step('그린 것 있을 때 [처음 화면] → 묻고 [취소]면 그대로', async () => {
      await page.click('#ar_palette .kids-art__sw >> nth=2'); await tool(0); await tapCell(4, 4);
      const href = page.url();
      await page.click('#home_bt');
      const q = await kitConfirm(false);
      await sleep(300);
      return [page.url() === href && (await visible('#v_art')), `'${q}' · 그대로 ${page.url() === href}`];
    });
    await step('[←] 나가기 → art mode off', async () => {
      const r = await clickWait('#v_art [data-go=home]', '/api/art/mode');
      return [r.body.on === false, `on=${r.body.on}`];
    });
  }

  // ── 언어
  await step('언어 English → 문구 키가 그대로 보이지 않음', async () => {
    await page.selectOption('#language', 'en');
    await sleep(300);
    const views = dev === 'pibo' ? ['home', 'pet', 'drive'] : ['home', 'pet', 'art'];
    const raw = [];
    for (const v of views) {
      if (v !== 'home') { await page.click('.kids-big--' + v); await sleep(400); }
      const txt = await page.evaluate(() => document.body.innerText);
      const m = txt.match(/\b(kids|play|home)_[a-z0-9_]+\b/g);
      if (m) raw.push(v + ':' + m.join(','));
      const hangul = (await page.evaluate(() => {
        const out = []; const w = document.createTreeWalker(document.body, NodeFilter.SHOW_TEXT);
        while (w.nextNode()) { const n = w.currentNode; const e = n.parentElement; if (!e || e.closest('[hidden]') || e.closest('select') || e.closest('#pet_name, .kids-sumi, #pet_bubble, .kids-names')) continue;
          if (/[가-힣]/.test(n.textContent) && e.offsetParent !== null) out.push(n.textContent.trim().slice(0, 20)); }
        return out;
      }));
      if (hangul.length) raw.push(v + ' 한글:' + hangul.slice(0, 4).join('|'));
      if (v !== 'home') { await page.click(`#v_${v} [data-go=home]`); await sleep(300); }
    }
    return [!raw.length, raw.length ? raw.join(' / ') : '세 화면 영문'];
  });

  await step('pageerror · console 오류 없음', async () => [!errors.length, errors.length ? errors.slice(0, 5).join(' | ') : '0']);
  await browser.close();
  process.exit(failed ? 1 : 0);
})().catch((e) => { console.error(e); process.exit(2); });
