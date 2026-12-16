// 기능 전수 조사 — 대기 페이지 ide/static/launch.html (대문 카드 → 서비스 켜기 → 준비되면 이동 / 실패 / 사용권 묻기 / 종료 페이지)
//   node design/audit/func/launch_check.js <ip> <piBo 리포> [<piBrain 리포>]
// launch.html 만 진짜로 띄우고(포트 19440·19441), 로봇 80번(IDE: /lease · /<앱>?enable=on)과 앱 포트(50000…)는
// playwright route 로 흉내 낸다 — 앱 포트가 '열렸는지'·사용권 답을 시험마다 정한다. 한 줄에 'F-LAUNCH-<n> OK|FAIL …'
const { chromium } = require('playwright');
const http = require('http');
const fs = require('fs');
const path = require('path');
const [IP, ...REPOS] = process.argv.slice(2);
let n = 0, fails = 0;
function rep(ok, name, detail) { n++; if (!ok) fails++; console.log(`F-LAUNCH-${n} ${ok ? 'OK' : 'FAIL'} ${name}${ok ? '' : ' — ' + (detail || '')}`); }
const sleep = (ms) => new Promise((r) => setTimeout(r, ms));
const TYPES = { '.html': 'text/html', '.css': 'text/css', '.js': 'text/javascript', '.png': 'image/png', '.woff2': 'font/woff2', '.ttf': 'font/ttf' };

function serve(root, port) {
  return new Promise((res) => {
    const s = http.createServer((q, r) => {
      const p = path.join(root, decodeURIComponent(q.url.split('?')[0]).replace(/^\/static\//, '/'));
      fs.readFile(p, (e, d) => { if (e) { r.writeHead(404); r.end(); return; } r.writeHead(200, { 'Content-Type': TYPES[path.extname(p)] || 'application/octet-stream' }); r.end(d); });
    });
    s.listen(port, '0.0.0.0', () => res(s));
  });
}

const PORTS = { tools: 50000, classifier: 50010, llm: 50030, cards: 50060, play: 50070, kids: 50070, hwtest: 50050 };
const NAMES = { tools: '도구', classifier: 'AI 가르치기', llm: '대화', cards: '카드 코딩', play: '로봇 놀이', kids: '로봇 놀이', hwtest: 'H/W 검수' };
const ICONS = { tools: 'fa-screwdriver-wrench', classifier: 'fa-graduation-cap', llm: 'fa-comments', cards: 'fa-shapes', play: 'fa-gamepad', kids: 'fa-gamepad', hwtest: 'fa-stethoscope' };

(async () => {
  const browser = await chromium.launch({ args: ['--no-proxy-server'] });
  for (let ri = 0; ri < REPOS.length; ri++) {
    const repo = REPOS[ri];
    const dev = ri ? 'piBrain' : 'piBo';
    const port = 19440 + ri;
    const srv = await serve(path.join(repo, 'ide', 'static'), port);
    const base = `http://${IP}:${port}/static/launch.html`;
    const T = `[${dev}]`;

    // 시험 하나 = 새 브라우저 창. sim: { up(port, t) → 앱 포트가 열렸나, claim(q) → 사용권 답, beat(q) }
    async function open(qs, sim = {}, opts = {}) {
      const ctx = await browser.newContext({ locale: 'ko-KR' });
      const log = [];
      const t0 = Date.now();
      await ctx.route(/^http:\/\/[^/]+\/.*/, async (route) => {
        const u = new URL(route.request().url());
        if (u.port === String(port)) return route.continue();
        const p = Number(u.port || 80);
        log.push({ t: Date.now() - t0, url: u.href, port: p, path: u.pathname, q: Object.fromEntries(u.searchParams) });
        if (p === 80) {
          if (u.pathname === '/lease') {
            const op = u.searchParams.get('op');
            const a = (sim[op] && sim[op](Object.fromEntries(u.searchParams), Date.now() - t0)) || { ok: true };
            return route.fulfill({ status: 200, contentType: 'application/json', body: JSON.stringify(a) });
          }
          if (/enable=on/.test(u.search)) return route.fulfill({ status: 200, contentType: 'application/json', body: '{"ok":true}' });
          return route.fulfill({ status: 200, contentType: 'text/html', body: `<!doctype html><title>ROBOT ${u.pathname}</title>ROBOT` });
        }
        const up = sim.up ? sim.up(p, Date.now() - t0) : true;
        if (!up) return route.abort('connectionrefused');
        return route.fulfill({ status: 200, contentType: 'text/html', body: `<!doctype html><title>APP ${p}</title>APP` });
      });
      const page = await ctx.newPage();
      const errors = [];
      page.on('pageerror', (e) => errors.push(String(e)));
      if (opts.clock) await page.clock.install();
      await page.goto(base + qs, { waitUntil: 'load' });
      return { ctx, page, log, errors };
    }
    const info = (page) => page.evaluate(() => ({ state: document.body.dataset.state || '', title: document.getElementById('title').textContent, doc: document.title,
      app: document.getElementById('app_name').textContent, icon: document.getElementById('icon').className, msg: document.getElementById('msg').textContent,
      retry: !document.getElementById('retry').hidden ? document.getElementById('retry').textContent.trim() : null,
      steps: ['s1', 's2', 's3'].map((s) => document.getElementById(s).dataset.s || ''), tip: document.getElementById('tip').textContent })).catch(() => null);
    const waitApp = (page, ms = 10000) => page.waitForFunction(() => /^APP /.test(document.title), null, { timeout: ms }).then(() => true, () => false);

    // 1. 앱마다: 사용권 → 켜기 요청 → 포트 열리면 이동
    for (const svc of ['tools', 'classifier', 'llm', 'cards', 'play', 'kids', 'hwtest']) {
      const o = await open(`?svc=${svc}&lang=ko`, { up: (p, t) => t > 1500 });
      await sleep(600);
      const mid = await info(o.page);
      const went = await waitApp(o.page);
      const url = o.page.url();
      const enables = o.log.filter((l) => l.port === 80 && /enable=on/.test(l.url)).map((l) => l.path);
      const claim = o.log.find((l) => l.path === '/lease' && l.q.op === 'claim');
      const want = '/' + (svc === 'kids' ? 'play' : svc);
      rep(mid && mid.state === 'busy' && mid.title === `${NAMES[svc]} 켜는 중…` && mid.app === NAMES[svc] && mid.icon.indexOf(ICONS[svc]) >= 0
        && mid.doc === `${dev} .${IP.split('.').pop()} · ${NAMES[svc]} 켜는 중…` && mid.tip.length > 5,
        `${T} ${svc}: 기다리는 화면(제목·앱 이름·아이콘·탭 제목·팁)`, JSON.stringify(mid));
      rep(went && url === `http://${IP}:${PORTS[svc]}/` && enables[0] === want && claim && claim.q.app === (svc === 'kids' ? 'play' : svc) && claim.q.cid,
        `${T} ${svc}: 사용권(claim app=${svc === 'kids' ? 'play' : svc}) → ${want}?enable=on → 포트 ${PORTS[svc]} 열리면 그 주소로`, JSON.stringify({ went, url, enables, claim: claim && claim.q }));
      rep(!o.log.some((l) => l.path === '/lease' && l.q.op === 'release'), `${T} ${svc}: 앱으로 넘어갈 때 사용권을 놓지 않음`, JSON.stringify(o.log.filter((l) => l.path === '/lease')));
      if (o.errors.length) rep(false, `${T} ${svc}: pageerror`, o.errors.join(' | '));
      await o.ctx.close();
    }
    // 2. ?go= — 체험 앱 안 화면으로
    for (const [svc, go, nm] of [['cards', 'make', '카드 코딩'], ['play', 'pet', '키우기'], ['play', 'drive', '조종하기'], ['play', 'art', '픽셀 그림']]) {
      const o = await open(`?svc=${svc}&go=${go}&lang=ko`);
      const went = await waitApp(o.page);
      const url = o.page.url();
      rep(went && url === `http://${IP}:${PORTS[svc]}/?go=${go}`, `${T} ${svc}&go=${go} → ${nm} 화면으로(?go=${go})`, url);
      await o.ctx.close();
    }
    // 3. 늦게 열림: 켜기 요청을 5초마다 다시 보내고, 열리면 이동
    {
      const o = await open('?svc=tools&lang=ko', { up: (p, t) => t > 7000 });
      const went = await waitApp(o.page, 15000);
      const ens = o.log.filter((l) => /enable=on/.test(l.url)).length;
      rep(went && ens >= 2, `${T} 늦게 뜨는 앱: 켜기 요청을 5초마다 다시(${ens}번) → 열리면 이동`, JSON.stringify({ went, ens }));
      await o.ctx.close();
    }
    // 4. 끝내 안 열림(시계 빨리 감기): 8초 안내 → 60초 실패 → [다시 시도] → 열리면 이동
    for (const svc of ['tools', 'llm']) {
      let up = false;
      const o = await open(`?svc=${svc}&lang=ko`, { up: () => up }, { clock: true });
      await o.page.waitForFunction(() => document.getElementById('s2').dataset.s === 'now', null, { timeout: 5000 }).catch(() => {});
      await o.page.clock.runFor(9000);
      const at9 = await info(o.page);
      await o.page.clock.runFor(53000);
      await sleep(300);
      const at62 = await info(o.page);
      rep(at9 && /처음 켤 때|대화 모델은 크기가 커서/.test(at9.msg) && (svc === 'llm' ? /대화 모델은/.test(at9.msg) : /처음 켤 때/.test(at9.msg)),
        `${T} ${svc}: 8초가 지나면 '조금 더 걸려요' 안내`, JSON.stringify(at9));
      rep(at62 && at62.state === 'fail' && at62.title === `${NAMES[svc]}를 켜지 못했어요` && at62.steps[1] === 'fail' && at62.retry === '다시 시도'
        && /같은 WiFi/.test(at62.msg) && at62.doc.indexOf('켜지 못했어요') > 0,
        `${T} ${svc}: 60초 동안 안 열리면 실패 화면(빨간 단계·안내·[다시 시도])`, JSON.stringify(at62));
      up = true;
      await o.page.clock.resume();
      await o.page.click('#retry');
      const went = await waitApp(o.page, 10000);
      rep(went, `${T} ${svc}: [다시 시도] → 다시 켜서 이동`, o.page.url());
      await o.ctx.close();
    }
    // 5. 모르는 앱
    {
      const o = await open('?svc=nope&lang=ko');
      await sleep(500);
      const i = await info(o.page);
      rep(i.state === 'fail' && i.title === '알 수 없는 도구예요.' && !o.log.some((l) => /enable=on|\/lease/.test(l.url)), `${T} 모르는 svc → '알 수 없는 도구예요' · 아무것도 안 켬`, JSON.stringify(i));
      await o.ctx.close();
    }
    // 6. 다른 곳이 쓰는 중(held) → 켜기 전에 묻기 → [끊고 여기서 쓰기]
    {
      const o = await open('?svc=classifier&lang=ko', { claim: (q) => (q.force ? { ok: true } : { ok: false, busy: { ip: '35', app: 'tools' } }) });
      await sleep(800);
      const i = await info(o.page);
      const enBefore = o.log.filter((l) => /enable=on/.test(l.url)).length;
      rep(i.state === 'held' && i.title === '다른 곳에서 쓰고 있어요' && /다른 기기\(\.35\)에서 ‘도구’ 사용 중이에요/.test(i.msg) && /끊고 여기서 쓰면/.test(i.msg)
        && i.retry === '끊고 여기서 쓰기' && enBefore === 0,
        `${T} 사용권: 다른 기기가 쓰는 중 → 켜기 전에 묻는다(서비스 안 켬)`, JSON.stringify({ i, enBefore }));
      const focus = await o.page.evaluate(() => document.activeElement && document.activeElement.id);
      rep(focus === 'close', `${T} 사용권 묻기: 처음 포커스는 [처음 화면](안전한 쪽)`, String(focus));
      await o.page.click('#retry');
      const went = await waitApp(o.page);
      const force = o.log.find((l) => l.path === '/lease' && l.q.force === '1');
      rep(went && force && o.page.url() === `http://${IP}:50010/`, `${T} [끊고 여기서 쓰기] → claim force=1 → 켜서 이동`, JSON.stringify({ went, force: force && force.q }));
      await o.ctx.close();
    }
    {
      const o = await open('?svc=tools&lang=ko', { claim: () => ({ ok: false, busy: { same: true, app: 'code' } }) });
      await sleep(800);
      const i = await info(o.page);
      await o.page.click('#close');
      await o.page.waitForFunction(() => /ROBOT \/$/.test(document.title), null, { timeout: 5000 }).catch(() => {});
      const rel = o.log.find((l) => l.path === '/lease' && l.q.op === 'release');
      rep(/이 기기의 다른 창에서 ‘코딩’ 사용 중/.test(i.msg) && rel && o.page.url() === `http://${IP}/` && !o.log.some((l) => /enable=on/.test(l.url)),
        `${T} 사용권 묻기 → [처음 화면] → 사용권 놓고 대문으로(아무것도 안 켬)`, JSON.stringify({ msg: i.msg, rel: !!rel, url: o.page.url() }));
      await o.ctx.close();
    }
    // 7. 기다리는 중에 다른 곳이 가져감(beat → kicked) → 종료 화면
    {
      const o = await open('?svc=tools&lang=ko', { up: () => false, beat: (q, t) => (t > 3500 ? { ok: false, kicked: { ip: '40' } } : { ok: true }) });
      await o.page.waitForFunction(() => document.body.dataset.state === 'ended', null, { timeout: 10000 }).catch(() => {});
      const i = await info(o.page);
      const nBefore = o.log.filter((l) => l.port !== 80).length;
      await sleep(2500);
      const nAfter = o.log.filter((l) => l.port !== 80).length;
      rep(i.state === 'ended' && i.title === '도구 종료됨' && /다른 기기\(\.40\)에서 이 로봇을 쓰기 시작해서/.test(i.msg) && i.retry === '다시 연결' && nAfter === nBefore,
        `${T} 기다리는 중 다른 곳이 가져감 → 종료 화면 · 기다리기 멈춤`, JSON.stringify({ i, nBefore, nAfter }));
      await o.ctx.close();
    }
    // 8. 종료 페이지(?ended=) — 앱 화면이 끊겼을 때 키트가 보냄
    {
      const o = await open('?ended=classifier&by=35&lang=ko');
      await sleep(300);
      const i = await info(o.page);
      rep(i.state === 'ended' && i.title === 'AI 가르치기 종료됨' && i.app === 'AI 가르치기' && /다른 기기\(\.35\)/.test(i.msg) && /모은 예시 사진은 저장하지 않았다면 사라졌어요/.test(i.msg)
        && i.retry === '다시 연결' && !o.log.some((l) => /enable=on|\/lease/.test(l.url)),
        `${T} 종료 페이지(분류기) — 글·[다시 연결]·사용권·켜기 요청 없음`, JSON.stringify(i));
      await o.page.click('#retry');
      await o.page.waitForURL(/svc=classifier/, { timeout: 5000 }).catch(() => {});
      rep(/launch\.html\?svc=classifier&lang=ko$/.test(o.page.url()), `${T} 종료 페이지 [다시 연결] → 대기 페이지(svc=classifier)로 다시`, o.page.url());
      await o.ctx.close();
    }
    {
      const o = await open('?ended=code&by=35&same=1&draft=1&lang=ko');
      await sleep(300);
      const i = await info(o.page);
      rep(/이 기기의 다른 창에서/.test(i.msg) && /저장하지 않은 코드는 이 브라우저에 남겨 뒀어요/.test(i.msg) && i.title === '코딩 종료됨',
        `${T} 종료 페이지(코딩, 같은 기기·작업 남김) 글`, JSON.stringify(i));
      await o.page.click('#retry');
      await o.page.waitForFunction(() => /ROBOT \/ide/.test(document.title), null, { timeout: 5000 }).catch(() => {});
      rep(o.page.url() === `http://${IP}/ide`, `${T} 코딩 종료 페이지 [다시 연결] → /ide`, o.page.url());
      await o.ctx.close();
      const o2 = await open('?ended=tools&lang=ko');
      await o2.page.click('#close');
      await o2.page.waitForFunction(() => /ROBOT \/$/.test(document.title), null, { timeout: 5000 }).catch(() => {});
      rep(o2.page.url() === `http://${IP}/` && !o2.log.some((l) => /\/lease/.test(l.url)), `${T} 종료 페이지 [처음 화면] → 대문(사용권 요청 없음)`, o2.page.url());
      await o2.ctx.close();
    }
    // 9. 영어
    {
      const o = await open('?svc=classifier&lang=en', { up: (p, t) => t > 1500 });
      await sleep(500);
      const i = await info(o.page);
      await waitApp(o.page);
      const o2 = await open('?ended=llm&by=9&lang=en');
      await sleep(300);
      const i2 = await info(o2.page);
      rep(i.title === 'Starting Teach AI…' && i.app === 'Teach AI' && /[A-Za-z]/.test(i.tip) && !/[가-힣]/.test(i.tip + i.title)
        && i2.title === 'Chat closed' && /another device \(\.9\)/.test(i2.msg) && i2.retry === 'Reconnect',
        `${T} 영어(lang=en): 기다리기·종료 페이지 글`, JSON.stringify({ i, i2 }));
      await o.ctx.close(); await o2.ctx.close();
    }
    // 10. 언어 쿠키(pibo_lang)
    {
      const ctx = await browser.newContext({ locale: 'ko-KR' });
      await ctx.addCookies([{ name: 'pibo_lang', value: 'en', url: `http://${IP}:${port}/` }]);
      await ctx.route(/^http:\/\/[^/]+\/.*/, (r) => (new URL(r.request().url()).port === String(port) ? r.continue() : r.abort('connectionrefused')));
      const p = await ctx.newPage();
      await p.goto(base + '?svc=tools', { waitUntil: 'load' });
      await sleep(400);
      const t = await p.textContent('#title');
      rep(t === 'Starting Tools…', `${T} lang 없이 쿠키 pibo_lang=en → 영어`, t);
      await ctx.close();
    }
    srv.close();
  }
  await browser.close();
  console.log(`== F-LAUNCH: ${n} 항목, FAIL ${fails}`);
  process.exit(fails ? 1 : 0);
})();
