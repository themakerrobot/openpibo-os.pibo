// 논리 검사(F-LOGIC, 261222 사용자 — '이런 논리적인 것도 테스트가 되어야') — logic_check.py 가 서버를 띄우고 부른다.
//   node logic_check.js '<cfg json>'
// 앱마다 화면(탭)에 들어가 값을 기본값이 아닌 것으로 바꿔 두고, 보이는 버튼을 하나씩 눌러 본다.
//   L1 누른 것과 상관없는 선택(모드·수준·목소리·색·칸 값·탭 …)이 바뀌면 FAIL — 바뀌어도 되는 것은 OKAY 표에 이유와 함께
//   L2 묻는 창에서 [취소]를 누르면 아무것도 안 바뀐다
//   L3 새로 고쳐도 남아야 하는 선택은 남고, 언어를 바꿔도 다른 선택은 그대로다
//   L4 코딩: 예제는 지금 모드로 열린다(파이썬이면 파이썬 코드로)
const fs = require('fs');
const { chromium } = require('playwright');
const cfg = JSON.parse(process.argv[2]);
const PB = cfg.dev === 'pibrain';
const LIST = process.env.LOGIC_LIST === '1';        // 눌러 본 것·바뀐 것을 모두 적는다(표를 만들 때)
const ONLY = (process.env.LOGIC_ONLY || '').split(',').filter(Boolean);
const sleep = (ms) => new Promise((r) => setTimeout(r, ms));
const say = (app, ok, what, det) => console.log(`LOGIC ${ok ? 'OK' : 'FAIL'} [${app}] ${what}${ok ? '' : ' — ' + String(det).replace(/\s+/g, ' ').slice(0, 600)}`);

// 바뀌어도 되는 것: [앱, 누른 것(정규식), 바뀐 것(정규식), 이유]
const OKAY = [
  ['code', /./, /blocklyTreeRowContentContainer/, '블록 찾기 칸은 툴박스를 그릴 때마다 새로 생긴다'],
  ['code', /./, /val:result|data-running|val:fontsize.*undefined/, '프로그램이 끝나며 바뀜'],
  ['code', /쉬움|전체/, /pibo_block_level/, '고른 수준을 기억'],
  ['code', /#v2_side_toggle/, /data-side/, '서랍 열기'],
  ['code', /#v2_stage_toggle|#v2_rail_out|#execute|파이썬 코드/, /stage|data-side/, '실행 화면 접기·펴기, 편집기를 누르면 서랍이 닫힘'],
  ['code', /^ [-+]$/, /fontsize/, '글자 크기'],
  ['tools', /성 \d|기계 목소리/, /s_voice_type/, '목소리 단추가 곧 그 칸이다'],
  ['tools', /^ [−+]$/, /mic_time_val|m_time_val|play_cycle_val|ol_|rec-sec|lcd-/, '[−][+] 옆 숫자 칸'],
  ['tools', /#init_bt|#init_frame_bt/, /val:m\d_|mdot__in|mp_range|m_time_val/, '처음 자세 · 표 비우기'],
  ['tools', /#add_frame_bt/, /m_time_val/, '누를 때마다 다음 시간으로'],
  ['tools', /./, /motion-record>div/, '예제 동작 목록은 바깥을 누르면 닫힌다'],
  ['tools', /흑백|윤곽선|만화|스케치|선명|부드럽게|카메라|인식|얼굴|손|QR|포즈|마커|원본|사물/, /v_func_type|v_tiles/, '기능 단추가 곧 그 칸이다'],
  ['tools', /눈|한쪽/, /ld-mode|dv-fig/, '눈을 누르면 그 눈만, 두 눈 같이면 둘 다'],
  ['tools', /빨강|주황|노랑|초록|파랑|보라|하양|끄기|ld_off/, /ld_|led-picker|[rgb]-(range|num)|swatch|ld-/, '색 단추가 곧 색 칸이다'],
  ['tools', /갔다 오기/, /val:ld_|val:article_motion|dv-|ld-/, '[기기]에 들어오면 눈을 끄고 꺼진 상태로 시작(261216, 사용자) · 고개 막대는 [동작]과 같은 모터'],
  ['tools', /언어 바꾸기/, /tts-text|lcd-text/, '손대지 않은 보기 글은 언어를 따른다'],
  ['tools', /#btn-cam/, /cam/, '카메라 켜고 끄기'],
  ['chat', /#speak/, /store:chat_speak/, '고른 것을 기억'],
  ['classifier', /#cls_add/, /cls-name/, '새 종류의 이름 칸이 생김'],
  ['classifier', /손|얼굴|포즈|사진|이미지/, /var_seg/, '종류마다 고르는 칸이 다르다(손: 한 손·두 손)'],
  ['classifier', /학습하러 가기/, /data-tab|sel:tabs/, '학습 칸으로'],
  ['classifier', /#marks_toggle/, /pibo_cls_marks/, '고른 것을 기억'],
  ['play', /./, /pet_stats/, '돌보면 점수 막대가 바뀐다'],
  ['play', /#custom_bt/, /sel:cu_|val:cu_/, '꾸미기 창이 지금 모습을 보여 줌'],
  ['play', /#ar_save|#ar_new|×/, /ar_gallery/, '저장하면 그 그림이, 새로 시작하면 아무것도 안 골라짐'],
  ['play', /장 더하기|장 지우기|느리게|보통|빠르게|재생/, /ar_/, '움직이는 그림의 장'],
  ['cards', /#set_bt/, /t_voice/, '설정 창이 지금 목소리를 보여 줌'],
  ['cards', /./, /pal_tabs/, '도전을 열면 그 도전의 카드 묶음부터'],
  ['cards', /./, /sel:row/, '카드를 놓으면 다음 자리로(만들던 카드가 남는지는 아래에서 따로 본다)'],
  ['cards', /#save_bt/, /sel:sv_|val:sv_/, '저장 창의 이름·그림'],
  ['classifier', /지우기/, /cls-name/, '그 종류의 이름 칸이 없어짐'],
  ['classifier', /가져오기/, /data-tab|sel:tabs/, '앞 단추로 학습 칸에 갔다가 돌아온 것'],
  ['code', /#execute/, /v2-editor__bar/, '실행하면 실행 화면이 펴진다'],
  ['play', /지우개|채우기|연필/, /ar_palette/, '지우개일 땐 색이 없다'],
  ['play', /#ar_new/, /ar_/, '새 그림'],
];

const inPage = () => {
  const SEL = '.checked,.active,.is-on,.is-selected,.is-sel,.on,.sel,.selected,[aria-pressed="true"],[aria-selected="true"],[aria-checked="true"],[aria-current]';
  const cid = (e) => { let p = e, s = ''; while (p && p !== document.body) { if (p.id) return p.id + s; const n = p.getAttribute('name') || p.classList[0] || p.tagName.toLowerCase(); s = '>' + n + s; p = p.parentElement; } return s.slice(0, 80); };
  window.__lg = {
    snap() {
      const o = {};
      const h = document.documentElement;
      ['data-theme', 'data-style', 'lang'].forEach((k) => { o['html:' + k] = h.getAttribute(k); });
      for (const a of document.body.attributes) if (a.name.startsWith('data-')) o['body:' + a.name] = a.value;
      document.querySelectorAll('select, input, textarea').forEach((e) => {
        if (e.type === 'file' || e.closest('.CodeMirror') || e.closest('.blocklyWidgetDiv')) return;
        const k = 'val:' + (e.id || e.name && e.tagName + '.' + e.name || cid(e));
        o[k] = (e.type === 'checkbox' || e.type === 'radio') ? String(e.checked) : e.value;
      });
      const g = {};
      document.querySelectorAll(SEL).forEach((e) => {
        if (e.closest('.CodeMirror') || e.closest('svg') || e.closest('.blocklyToolboxDiv') || e.closest('.pb-apps')) return;
        const p = e.parentElement; const k = 'sel:' + cid(p);
        (g[k] = g[k] || []).push([...p.children].indexOf(e));
      });
      for (const k in g) o[k] = g[k].join(',');
      ['codepath', 'model_file'].forEach((id) => { const e = document.getElementById(id); if (e) o['txt:' + id] = e.textContent; });
      try { for (let i = 0; i < localStorage.length; i++) { const k = localStorage.key(i); o['store:' + k] = localStorage.getItem(k); } } catch (e) { /* */ }
      document.cookie.split('; ').forEach((c) => { const [k, v] = c.split('='); if (/^pibo_/.test(k) && k !== 'pibo_cid') o['cookie:' + k] = v; });
      return o;
    },
    vis(e) { if (!e || e.disabled) return false; const r = e.getBoundingClientRect(); const s = getComputedStyle(e); return r.width > 1 && r.height > 1 && s.visibility !== 'hidden' && s.display !== 'none' && +s.opacity > 0.05 && s.pointerEvents !== 'none'; },
    label(e) { return (e.id ? '#' + e.id : '') + (e.getAttribute('name') ? '[name=' + e.getAttribute('name') + ']' : '') + ' ' + (e.textContent.trim() || e.title || e.getAttribute('aria-label') || e.getAttribute('data-title-key') || e.className).replace(/\s+/g, ' ').slice(0, 40); },
    list(skip) {
      const n = new Map(); const out = [];
      document.querySelectorAll('button, [role=button], [role=tab], summary, input[type=checkbox]').forEach((e) => {
        if (!this.vis(e) || e.closest('.pb-apps') || e.closest('.CodeMirror') || e.closest('.blocklyToolboxDiv')) return;
        if (e.matches('#home_bt,#pb_apps_bt,#fullscreen_bt,#theme_bt,[data-pb-theme],.pb-help,#pb_help_bt,#pb_theme_bt,[data-pb-fs]')) return;
        if (skip && e.matches(skip)) return;
        const p = e.parentElement; const c = (n.get(p) || 0) + 1; n.set(p, c);
        if (c > 5 && !e.id) return;                    // 같은 모양이 늘어선 줄은 다섯 개까지
        e.setAttribute('data-lgi', out.length); out.push(this.label(e));
      });
      window.__lgNm = out.slice(); window.__lgEls = [...document.querySelectorAll('[data-lgi]')].sort((a, b) => a.dataset.lgi - b.dataset.lgi);
      document.querySelectorAll('[data-lgi]').forEach((e) => e.removeAttribute('data-lgi'));
      return out;
    },
    own(e) { const k = ['sel:' + cid(e.parentElement)]; if (e.type === 'checkbox') k.push('val:' + (e.id || cid(e))); return k; },
    press(i) {
      let e = window.__lgEls[i];
      if (!e || !e.isConnected || !this.vis(e)) {      // 다시 그려진 단추는 같은 이름으로 찾는다(같은 이름이 여럿이면 몇 번째인지까지)
        const nm = window.__lgNm[i], nth = window.__lgNm.slice(0, i).filter((x) => x === nm).length;
        e = [...document.querySelectorAll('button, [role=button], [role=tab], summary, input[type=checkbox]')].filter((x) => this.vis(x) && this.label(x) === nm)[nth];
      }
      if (!e) return null; const k = this.own(e); e.click(); return k;
    },
    dialog() {
      const box = [...document.querySelectorAll('.pb-confirm, .pb-modal, .pb-dialog, [role=dialog], [role=alertdialog], #confirmPopup, #promptPopup, #alertPopup, #copyPopup, .kids-dlg, .kids-modal, #dlg')].filter((e) => this.vis(e) && getComputedStyle(e).position === 'fixed');
      if (!box.length) return null;
      const b = box[box.length - 1];
      const bt = [...b.querySelectorAll('button')].filter((x) => this.vis(x));
      const no = bt.find((x) => /^(취소|닫기|그만|Cancel|Close|확인|OK)$/.test(x.textContent.trim())) || bt.find((x) => x.matches('[data-close],[data-c=no]'));
      const t = b.textContent.trim().replace(/\s+/g, ' ').slice(0, 60);
      if (no) no.click(); else document.dispatchEvent(new KeyboardEvent('keydown', { key: 'Escape', bubbles: true }));
      return t + (no ? ' → [' + no.textContent.trim() + ']' : ' → Esc');
    },
    // 기본값이 아닌 값으로: 숫자·막대는 한 칸 위, 고르기는 다음 것(언어·카메라·모델은 앱 차례에서)
    shift() {
      document.querySelectorAll('input[type=number], input[type=range], select').forEach((e) => {
        if (!this.vis(e) || /language|lang_sel|model_sel|cam/i.test(e.id) || e.closest('.CodeMirror')) return;
        if (e.tagName === 'SELECT') { const n = [...e.options].findIndex((o, i) => i > e.selectedIndex && !o.disabled); if (n < 0) return; e.selectedIndex = n; }
        else { const v = +e.value, st = +e.step || 1, mx = e.max === '' ? 1e9 : +e.max; e.value = String(+(v + st <= mx ? v + st : v - st).toFixed(3)); }
        e.dispatchEvent(new Event('input', { bubbles: true })); e.dispatchEvent(new Event('change', { bubbles: true }));
      });
    },
  };
};
const diff = (a, b, skip = []) => { const out = []; new Set([...Object.keys(a), ...Object.keys(b)]).forEach((k) => { if (a[k] !== b[k] && !skip.includes(k)) out.push(`${k}: ${a[k]} → ${b[k]}`); }); return out; };

async function open(browser, url, wait) {
  const ctx = await browser.newContext({ viewport: { width: 1366, height: 900 }, locale: 'ko-KR', acceptDownloads: true });
  // 시험 환경에 없는 IDE(80)·부팅(8080) 요청은 바로 끊는다(사용권 등 — 앱은 없으면 막지 않게 되어 있다)
  await ctx.route(new RegExp(`^http://${cfg.ip.replace(/\./g, '\\.')}(:80|:8080)?/`), (r) => r.abort());
  const page = await ctx.newPage();
  page.errs = []; page.on('pageerror', (e) => page.errs.push(e.message));
  page.on('dialog', (d) => { page.native = d.message(); d.dismiss().catch(() => {}); });
  await page.addInitScript(inPage);
  await page.goto(url);
  await page.waitForFunction(wait, null, { timeout: 25000 });
  await sleep(1200);
  return page;
}

async function crawl(page, app, screen, enter, prep, skip) {
  await enter(); await sleep(400);
  await page.evaluate(() => __lg.shift()); if (prep) await prep(); await sleep(500);
  const names = await page.evaluate((s) => __lg.list(s), skip || '');
  const bad = [], badNo = [], gone = []; let n = 0, dl = 0;
  for (let i = 0; i < names.length; i++) {
    const a = await page.evaluate(() => __lg.snap());
    let own = await page.evaluate((i) => __lg.press(i), i);
    if (!own) { await enter(); await sleep(350); own = await page.evaluate((i) => __lg.press(i), i); }   // 앞 단추로 다른 화면에 갔으면 돌아와서
    if (!own) { gone.push(names[i]); continue; }
    n++; await sleep(350);
    const d = await page.evaluate(() => __lg.dialog());
    if (d) { dl++; await sleep(300); await page.evaluate(() => __lg.dialog()); await sleep(200); }
    const df = diff(a, await page.evaluate(() => __lg.snap()), d ? [] : own);
    const left = df.filter((x) => !OKAY.some(([ap, b, c]) => (ap === '*' || ap === app) && b.test(names[i]) && c.test(x)));
    if (LIST && df.length) console.log(`   · [${app}/${screen}] ${names[i]}${d ? ' {' + d + '}' : ''}\n        ${df.join('\n        ')}`);
    left.forEach((x) => (d ? badNo : bad).push(`${names[i]} 누름 → ${x}`));
  }
  say(app, !bad.length, `${screen}: 버튼 ${n}개 — 상관없는 선택은 그대로`, bad.join(' | '));
  if (LIST && gone.length) console.log(`   · [${app}/${screen}] 다시 안 보여 못 누름: ${gone.join(' | ')}`);
  say(app, !badNo.length, `${screen}: 묻는 창 ${dl}번 — [취소]면 아무것도 안 바뀜`, badNo.join(' | '));
}


// 다른 칸에 갔다 오거나 언어를 바꾸거나 새로 고쳤을 때 — 고른 것이 그대로인지
const NAV = /^body:data-tab|^sel:(.*nav|.*tl-tabs|.*tab-bar|.*tabs)/;
const TEXTS = /^html:lang|pibo_lang|language|lang_sel|^val:lang/;       // 언어 자체
async function roundtrip(page, app, tabs, go) {
  const bad = [];
  for (const x of tabs) {
    await go(x); await sleep(500); await page.evaluate(() => __lg.shift()); await sleep(400);
    const a = await page.evaluate(() => __lg.snap());
    for (const y of tabs) if (y !== x) { await go(y); await sleep(350); }
    await go(x); await sleep(700);
    diff(a, await page.evaluate(() => __lg.snap())).filter((d) => !NAV.test(d) && !OKAY.some(([ap, b, c]) => ap === app && b.test('갔다 오기') && c.test(d))).forEach((d) => bad.push(`${x}: ${d}`));
  }
  say(app, !bad.length, `칸 ${tabs.length}개를 갔다 와도 고른 값 그대로`, bad.join(' | '));
}
async function langs(page, app, sel) {
  const a = await page.evaluate(() => __lg.snap());
  await page.selectOption(sel, 'en'); await sleep(900);
  const b = await page.evaluate(() => __lg.snap());
  const bad = diff(a, b).filter((d) => !TEXTS.test(d) && !OKAY.some(([ap, x, c]) => ap === app && x.test('언어 바꾸기') && c.test(d)));
  await page.selectOption(sel, 'ko'); await sleep(900);
  const back = diff(a, await page.evaluate(() => __lg.snap())).filter((d) => !TEXTS.test(d) && !OKAY.some(([ap, x, c]) => ap === app && x.test('언어 바꾸기') && c.test(d)));
  say(app, !bad.length && !back.length, '언어를 바꿨다 돌아와도 고른 것 그대로', bad.concat(back.map((x) => '돌아온 뒤 ' + x)).join(' | '));
}
async function reload(page, app, want, wait) {
  const pick = (o) => Object.fromEntries(Object.entries(o).filter(([k]) => want.test(k)));
  const a = pick(await page.evaluate(() => __lg.snap()));
  page.once('dialog', (d) => d.accept().catch(() => {}));
  await page.reload(); await page.waitForFunction(wait, null, { timeout: 25000 }); await sleep(3500);
  const bad = diff(a, pick(await page.evaluate(() => __lg.snap())));
  say(app, Object.keys(a).length && !bad.length, `새로 고쳐도 기억하는 것 ${Object.keys(a).length}개 그대로`, bad.join(' | ') || '볼 값이 없다');
}

const APPS = {
  async code(b) {
    const p = await open(b, cfg.ide + '/ide', () => window.Blockly && typeof socket !== 'undefined' && window.PiboLevel && document.querySelector('.CodeMirror'));
    await sleep(1500);
    const mode = (m) => p.evaluate((m) => { const e = document.querySelector(`div[name=codetype] button[name=${m}]`); if (!e.classList.contains('checked')) e.click(); }, m);
    const cur = () => p.evaluate(() => document.querySelector('div[name=codetype] button.checked').name);
    const info = () => p.evaluate(() => ({ mode: document.querySelector('div[name=codetype] button.checked').name, path: document.getElementById('codepath').textContent,
      code: codeEditor.getValue(), blocks: workspace.getAllBlocks(false).length, vis: getComputedStyle(document.getElementById('codeDiv')).display !== 'none', dirty: !!document.getElementById('codecheck').innerHTML }));
    const CT = 'div[name=codetype] button';
    // L4 예제
    const ex = await p.evaluate(() => fetch('/examples_list').then((r) => r.json()).then((j) => j.files.filter((f) => !/^dev_/.test(f))));   // dev_*.py 는 개발자 스타일 + 파이썬에서만 나온다 — 여는 것은 F3(ide_ui.js)이 본다
    const wrong = [];
    for (const m of ['python', 'block']) {
      await mode(m); await sleep(300);
      for (const f of ex) {
        const nb = (await info()).blocks;
        await p.evaluate(() => PiboExamples.open()); await p.waitForSelector(`[data-file="${f}"]`); await p.click(`[data-file="${f}"]`); await sleep(700);
        const s = await info(), stem = f.replace(/\.json$/, '');
        const ok = m === 'python'
          ? s.mode === 'python' && s.vis && s.path.startsWith('/home/pi/code/' + stem) && s.path.endsWith('.py') && s.code.length > 20 && !/^\s*\{/.test(s.code) && s.blocks === nb && !s.dirty
          : s.mode === 'block' && !s.vis && s.path.endsWith('.json') && s.blocks > 1 && !s.dirty;
        if (!ok) wrong.push(`${m} ${f}: ${s.mode} ${s.path} 글자 ${s.code.length} 블록 ${nb}→${s.blocks} 고침표시 ${s.dirty}`);
      }
    }
    say('code', !wrong.length, `예제 ${ex.length}개 — 고른 모드(블록·파이썬) 그대로 열림`, wrong.join(' | '));
    // 파이썬 예제를 실제로 실행
    await mode('python'); await p.evaluate(() => { PiboExamples.open(); }); await p.waitForSelector('[data-file="gugudan.json"]'); await p.click('[data-file="gugudan.json"]'); await sleep(800);
    await p.click('#execute'); await p.waitForFunction(() => /\[exit\]|exit \d/.test(document.getElementById('result').value), null, { timeout: 20000 }).catch(() => {});
    const out = await p.evaluate(() => document.getElementById('result').value);
    say('code', /9x9=81/.test(out) && !/Traceback/.test(out) && (await cur()) === 'python', '파이썬으로 연 구구단이 실행됨', out.slice(-200));
    const load = async (f) => { await p.evaluate((f) => socket.emit('load', f), f); await sleep(700); };
    await crawl(p, 'code', '블록', async () => { await mode('block'); await p.keyboard.press('Escape'); }, async () => { await load('/home/pi/examples/speech_tts.json'); }, CT);
    await crawl(p, 'code', '파이썬', async () => { await mode('python'); await p.keyboard.press('Escape'); }, async () => { await load('/home/pi/code/a.py'); }, CT);
    // 새로 고쳐도 열려 있던 파일·모드·블록 수준
    for (const [m, f, lv] of [['block', '/home/pi/examples/motion.json', 'all'], ['block', '/home/pi/examples/basic.json', 'easy'], ['python', '/home/pi/code/a.py', 'easy']]) {
      if (!fs.existsSync(f)) continue;
      await mode(m); await load(f);
      if (m === 'block') await p.click(`#level_seg [data-level="${lv}"]`);
      await sleep(400);
      await reload(p, 'code', /^sel:.*(codetype|level_seg)|txt:codepath|store:pibo_(block_level|v2_stage)/, () => window.Blockly && window.PiboLevel && document.querySelector('.CodeMirror'));
    }
    // 블록 모드에서 서랍의 .py 를 누르면 파이썬으로 열린다(블록으로는 못 연다)
    await mode('block'); await p.evaluate(() => { document.getElementById('codecheck').innerHTML = ''; socket.emit('load_directory', '/home/pi/code'); document.body.setAttribute('data-side', 'open'); }); await sleep(900);
    await p.evaluate(() => { const c = [...document.querySelectorAll('#fm_table tr')].find((r) => r.textContent.trim().startsWith('a.py')); (c.querySelector('td:nth-child(2)') || c).click(); }); await sleep(500);
    for (let i = 0; i < 2; i++) { await p.evaluate(() => { const b = document.getElementById('confirmOkBtn'); if (b && b.offsetParent) b.click(); }); await sleep(600); }
    const d = await info(); say('code', d.mode === 'python' && d.path === '/home/pi/code/a.py' && /print/.test(d.code), '블록 모드에서 서랍의 .py 를 누르면 파이썬으로 열림', JSON.stringify({ m: d.mode, p: d.path, c: d.code.slice(0, 60) }));
    await langs(p, 'code', '#language');
    return p;
  },
  async tools(b) {
    const W = () => document.readyState === 'complete' && typeof t === 'function';
    const p = await open(b, cfg.tools, W);
    await sleep(2500);
    const tabs = PB ? ['buttons', 'led', 'camera', 'tts', 'lcd'] : ['motion', 'vision', 'speech', 'device'];
    const nav = PB ? 'button[onclick*="switchTab"]' : 'nav button';
    const go = (x) => p.evaluate(([x, pb]) => (pb ? [...document.querySelectorAll('button')].find((e) => (e.getAttribute('onclick') || '').includes(`switchTab('${x}'`)) : document.querySelector(`nav button[name=${x}]`)).click(), [x, PB]);
    await roundtrip(p, 'tools', tabs, go);
    await langs(p, 'tools', PB ? '#lang_sel' : '#language');
    for (const x of tabs) {
      if (x !== 'device') { await crawl(p, 'tools', x, async () => { await go(x); await sleep(500); }, null, nav); continue; }
      for (const pn of ['led', 'oled', 'log']) await crawl(p, 'tools', '기기 ' + pn, async () => { await go(x); await p.evaluate((n) => document.querySelector(`[role=tab][data-panel=${n}]`).click(), pn); await sleep(300); }, null, nav + ',[data-panel]');
    }
    return p;
  },
  async classifier(b) {
    const p = await open(b, cfg.classifier, () => document.querySelector('[data-tab=learn]'));
    await sleep(2000);
    const go = (x) => p.evaluate((x) => document.querySelector(`button[data-tab=${x}]`).click(), x);
    const tabs = ['learn', 'test', 'store'];
    await roundtrip(p, 'classifier', tabs, go);
    await langs(p, 'classifier', '#language');
    for (const x of tabs) await crawl(p, 'classifier', x, () => go(x), null, '[data-tab]');
    return p;
  },
  async chat(b) {
    const W = () => document.querySelectorAll('#model_cards .chat-card').length > 0;
    const p = await open(b, cfg.chat, W);
    await p.evaluate(() => { const s = document.getElementById('model_sel'); s.value = 'themaker-ko'; s.dispatchEvent(new Event('change', { bubbles: true })); });
    const ready = () => p.waitForFunction(() => document.getElementById('model_sel').value === 'themaker-ko' && document.getElementById('status').hidden && !document.getElementById('send_bt').disabled, null, { timeout: 30000 }).catch(() => {});
    await ready();
    await p.evaluate(() => { const s = document.getElementById('speak'); if (!s.checked) s.click(); __lg.shift(); });
    await langs(p, 'chat', '#language');
    await p.reload(); await ready(); await sleep(1500);
    const s = await p.evaluate(() => [document.getElementById('model_sel').value, document.getElementById('speak').checked, document.getElementById('voice').value, localStorage.getItem('chat_voice')]);
    say('chat', s[0] === 'themaker-ko' && s[1] && s[2] === s[3], '새로 고쳐도 대화 모델·[소리로 말하기]·목소리 그대로', JSON.stringify(s));
    await crawl(p, 'chat', '대화', async () => {}, null);
    return p;
  },
  async cards(b) {
    const p = await open(b, cfg.cards, () => document.querySelector('#v_home') && !document.querySelector('#v_home').hidden);
    const go = (i) => async () => { await p.evaluate(() => { const s = document.getElementById('start_bt'); if (!s.hidden) s.click(); }); await sleep(250); if (i >= 0) { await p.evaluate((i) => document.querySelectorAll('#v_home .kids-scene button, #v_home button')[i].click(), i); await sleep(300); } };
    for (const [name, i] of [['처음', -1], ['만들기', 1], ['도전', 0], ['내 재주', 2]]) await crawl(p, 'cards', name, go(i), null, '#start_bt,.kids-back' + (i < 0 ? ',#v_home button' : ''));
    // 만들던 카드는 나갔다 와도, 도전을 하나 열어 봐도 그대로. [모두 비우기]는 묻는다
    const row = () => p.evaluate(() => [...document.querySelectorAll('#row .kcard')].map((e) => e.textContent.trim()).join('·'));
    const put = async (n) => { for (let i = 0; i < n; i++) await p.evaluate((i) => document.querySelectorAll('#palette .kcard')[i].click(), i); await sleep(200); };
    await go(1)(); await p.evaluate(() => document.querySelector('#clear_bt').click()); await sleep(200); await p.evaluate(() => { const b = document.querySelector('.pb-confirm [data-c=ok]'); if (b) b.click(); }); await sleep(200);
    await put(3); const r0 = await row(); const seen = {};
    await go(1)(); seen['[카드 처음] 갔다 오기'] = await row();
    await p.evaluate(() => document.querySelector('#v_make .kids-back').click()); await go(1)(); seen['[뒤로] 갔다 오기'] = await row();
    await go(0)(); await p.evaluate(() => document.querySelector('#ch_list .kids-cgrid button').click()); await sleep(300); await go(1)(); seen['도전을 열어 봄'] = await row();
    await p.evaluate(() => document.querySelector('#clear_bt').click()); await sleep(200); const ask = await p.evaluate(() => { const b = document.querySelector('.pb-confirm [data-c=no]'); if (b) b.click(); return !!b; }); await sleep(200);
    seen['[모두 비우기] → [취소]'] = ask ? await row() : '묻지 않음';
    const lost = Object.entries(seen).filter(([, v]) => v !== r0).map(([k, v]) => `${k}: ${v || '비었다'}`);
    say('cards', r0.split('·').length === 3 && !lost.length, '만들던 카드 3장이 갔다 와도 그대로 · [모두 비우기]는 묻는다', `처음 ${r0} | ${lost.join(' | ')}`);
    await langs(p, 'cards', '#language');
    return p;
  },
  async play(b) {
    const p = await open(b, cfg.play, () => document.querySelector('#v_home') && !document.querySelector('#v_home').hidden);
    const go = (i) => async () => { await p.evaluate(() => { const s = document.getElementById('start_bt'); if (!s.hidden) s.click(); }); await sleep(250); if (i >= 0) { await p.evaluate((i) => document.querySelectorAll('#v_home button')[i].click(), i); await sleep(500); } };
    for (const [name, i] of [['키우기', 0], [PB ? '픽셀 그림' : '조종하기', 1]]) await crawl(p, 'play', name, go(i), null, '#start_bt,.kids-back');
    await langs(p, 'play', '#language');
    return p;
  },
};

(async () => {
  const browser = await chromium.launch({ args: ['--no-proxy-server'] });
  let fails = 0;
  const log = console.log; console.log = (...a) => { if (/^LOGIC FAIL/.test(a[0])) fails++; log(...a); };
  await Promise.all(Object.keys(APPS).filter((a) => !ONLY.length || ONLY.includes(a)).map(async (a) => {
    try {
      const p = await APPS[a](browser);
      say(a, !p.errs.length, '눌러 보는 동안 화면 오류 0', p.errs.join(' | '));
    } catch (e) { say(a, false, '검사 도중 예외', e.stack || e); }
  }));
  await browser.close();
  process.exit(fails ? 1 : 0);
})();
