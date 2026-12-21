// 도구 [기기] 칸 — 센서 · LED · 화면 카드 셋(261216 — 파이보만. piBrain 도구의 [버튼]·[LED]·[화면] 칸과 같은 부품, 파이보는 가로를 다 쓰므로 한 칸)
// 서버(run_tools.py)와 주고받는 것:
//   sensor_watch 'on'|'off'  → 서버가 1초마다 sensor {touch, pir, battery, dc} 를 보낸다(값은 부팅 서비스가 읽어 둔 것)
//   led {rgb:[r,g,b]} | {rgb:[r,g,b, r,g,b]}(앞 3칸 = 로봇 오른쪽 눈) · led_off
//   LED 는 색을 고르면 바로 보낸다([켜기] 없음). 칸에 들어오면 로봇 눈을 끄고 화면도 꺼진 상태에서 시작한다(261216 사용자 —
//   로봇의 지금 색은 읽을 수 없어 처음 화면과 로봇이 어긋났다)
//   oled_text {text, size, x, y} · oled_clear · oled_reset  → 결과는 dev_status {kind, key}
(function () {
  'use strict';
  const $id = (i) => document.getElementById(i);
  const T = (k) => (typeof t === 'function' ? t(k) : k);
  // index.js 의 최상위 const socket(창 속성이 아니라 이름으로만 보인다)
  const sock = () => (typeof socket !== 'undefined' ? socket : null);
  const emit = (ev, data) => { const s = sock(); if (s) s.emit(ev, data); };
  const setStatus = (el, key, kind) => { if (!el) return; el.textContent = key ? T(key) : ''; if (kind) el.dataset.kind = kind; else delete el.dataset.kind; };

  /* ── 센서 ─────────────────────────────────────────── */
  const LOG_MAX = 50;
  let last = { touch: 0, pir: 0 };
  function lamp(id, on, onKey) {
    const el = $id(id); if (!el) return;
    el.dataset.on = on ? '1' : '0';
    const st = el.querySelector('.sn-lamp__state');
    st.dataset.key = on ? onKey : 'sn_none'; st.textContent = T(st.dataset.key);
  }
  function logAdd(kind) {
    const ol = $id('sn_log'); if (!ol) return;
    if (ol.hasAttribute('data-empty')) { ol.innerHTML = ''; ol.removeAttribute('data-empty'); }
    const li = document.createElement('li');
    const d = new Date(), p = (n) => String(n).padStart(2, '0');
    li.innerHTML = `<time>${p(d.getHours())}:${p(d.getMinutes())}:${p(d.getSeconds())}</time>`
      + `<i class="fa-solid ${kind === 'touch' ? 'fa-hand-pointer' : 'fa-person-rays'}" aria-hidden="true"></i>`
      + `<span data-key="${kind === 'touch' ? 'sn_log_touch' : 'sn_log_pir'}">${T(kind === 'touch' ? 'sn_log_touch' : 'sn_log_pir')}</span>`;
    ol.prepend(li);
    while (ol.children.length > LOG_MAX) ol.lastChild.remove();
  }
  function logClear() {
    const ol = $id('sn_log'); if (!ol) return;
    ol.innerHTML = `<li class="sn-log__empty" data-key="sn_log_empty">${T('sn_log_empty')}</li>`;
    ol.setAttribute('data-empty', '');
  }
  function onSensor(d) {
    d = d || {};
    const touch = !!d.touch, pir = !!d.pir;
    lamp('sn_touch', touch, 'sn_touched');
    lamp('sn_pir', pir, 'sn_detected');
    if (touch && !last.touch) logAdd('touch');      // 꺼짐 → 켜짐 일 때만 한 줄
    if (pir && !last.pir) logAdd('pir');
    last = { touch, pir };
    const b = Number(d.battery);
    if (isFinite(b) && d.battery !== '' && d.battery !== null && d.battery !== undefined) {
      const v = Math.max(0, Math.min(100, Math.round(b)));
      $id('sn_batt_fill').style.width = v + '%'; $id('sn_batt_val').textContent = v + '%';
    }
    $id('sn_dc').hidden = !d.dc;
  }

  /* ── 불빛 ─────────────────────────────────────────── */
  const OFF = [0, 0, 0];
  const EYE_OFF = '#a3a8b0';   // 꺼진 눈 고리(회색)
  const eyes = { r: OFF.slice(), l: OFF.slice() };   // 로봇 눈 색(보낸 것과 같다)
  let mode = 'both', target = 'r';
  const hex = (c) => '#' + c.map((v) => v.toString(16).padStart(2, '0')).join('');
  function paintEyes() {
    ['r', 'l'].forEach((k) => {
      const b = document.querySelector('.dv-eye--' + k); if (!b) return;   // 왼쪽 사진의 눈
      const c = eyes[k], on = c.some((v) => v > 0);
      b.style.setProperty('--eye', on ? hex(c) : EYE_OFF);   // 꺼지면 회색 고리(사진의 하늘색 고리는 켜진 것처럼 보여서 — 261216 사용자)
      b.style.setProperty('--pupil', '#1d1d1f');            // 가운데 검은 부분은 늘 검게
      b.setAttribute('aria-pressed', mode === 'both' || target === k ? 'true' : 'false');
    });
    const c = eyes[target];
    $id('ld_picker').value = hex(c);
    ['r', 'g', 'b'].forEach((ch, i) => { $id('ld_' + ch).value = c[i]; $id('ld_' + ch + 'n').value = c[i]; });
    document.querySelectorAll('#ld_presets .ld-sw').forEach((s) => {
      s.setAttribute('aria-pressed', s.dataset.rgb === c.join(',') ? 'true' : 'false');
    });
  }
  function setColor(c) {
    c = c.map((v) => Math.max(0, Math.min(255, Math.round(Number(v) || 0))));
    if (mode === 'both') { eyes.r = c.slice(); eyes.l = c.slice(); } else eyes[target] = c.slice();
    paintEyes();
    sendLed();
  }
  // 막대를 끄는 동안 너무 자주 보내지 않게 — 0.12초에 한 번, 마지막 색은 꼭 보낸다
  let sendT = 0, sendWait = false;
  function sendLed() {
    if (sendT) { sendWait = true; return; }
    applyLed();
    sendT = setTimeout(() => { sendT = 0; if (sendWait) { sendWait = false; sendLed(); } }, 120);
  }
  function ledOff(quiet) {
    clearTimeout(sendT); sendT = 0; sendWait = false;
    eyes.r = OFF.slice(); eyes.l = OFF.slice();
    paintEyes();
    emit('led_off');
    if (quiet) setStatus($id('ld_status'), '', '');
  }
  function setMode(m) {
    mode = m;
    document.querySelectorAll('.ld-mode__bt').forEach((b) => b.setAttribute('aria-selected', b.dataset.mode === m ? 'true' : 'false'));
    $id('ld_hint').dataset.key = m === 'both' ? 'ld_hint_both' : 'ld_hint_each';
    $id('ld_hint').textContent = T($id('ld_hint').dataset.key);
    document.querySelector('.dv-fig').dataset.mode = m;
    if (m === 'both' && eyes.l.join() !== eyes.r.join()) { eyes.l = eyes.r.slice(); paintEyes(); sendLed(); return; }
    paintEyes();
  }
  function applyLed() {
    const rgb = mode === 'both' ? eyes.r.slice() : eyes.r.concat(eyes.l);
    emit('led', { rgb });
  }

  /* ── 화면(OLED 128x64 흑백) ───────────────────────── */
  function drawPreview() {
    const cv = $id('ol_canvas'); if (!cv) return;
    const g = cv.getContext('2d');
    g.fillStyle = '#000'; g.fillRect(0, 0, 128, 64);
    const size = Math.max(8, Math.min(48, Number($id('ol_size').value) || 16));
    const x = Number($id('ol_x').value) || 0, y = Number($id('ol_y').value) || 0;
    g.fillStyle = '#fff'; g.textBaseline = 'top';
    g.font = `700 ${size}px Pretendard, "Noto Sans KR", sans-serif`;
    ($id('ol_text').value || '').split('\n').forEach((line, i) => g.fillText(line, x, y + i * Math.round(size * 1.15)));
    // 흑백 화면처럼 — 반쯤 칠해진 픽셀을 흑/백으로 나눈다
    const im = g.getImageData(0, 0, 128, 64), p = im.data;
    for (let i = 0; i < p.length; i += 4) { const v = p[i] > 110 ? 255 : 0; p[i] = p[i + 1] = p[i + 2] = v; p[i + 3] = 255; }
    g.putImageData(im, 0, 0);
    const small = $id('dv_oled'); if (small) small.getContext('2d').drawImage(cv, 0, 0);   // 사진 가슴 화면에도
  }

  function init() {
    // 센서
    const clr = $id('sn_log_clear'); if (clr) clr.addEventListener('click', logClear);
    // 불빛
    document.querySelectorAll('.ld-mode__bt').forEach((b) => b.addEventListener('click', () => setMode(b.dataset.mode)));
    document.querySelectorAll('.dv-eye').forEach((b) => { b.title = T(b.dataset.titleKey); b.setAttribute('aria-label', b.title);
      b.addEventListener('click', () => { if (mode === 'both') setMode('each'); target = b.dataset.eye; paintEyes(); }); });
    $id('ld_picker').addEventListener('input', (e) => { const h = e.target.value; setColor([1, 3, 5].map((i) => parseInt(h.substr(i, 2), 16))); });
    ['r', 'g', 'b'].forEach((ch, i) => {
      const upd = (v) => { const c = eyes[target].slice(); c[i] = v; setColor(c); };
      $id('ld_' + ch).addEventListener('input', (e) => upd(e.target.value));
      $id('ld_' + ch + 'n').addEventListener('change', (e) => upd(e.target.value));
    });
    document.querySelectorAll('#ld_presets .ld-sw').forEach((s) => { s.title = T(s.dataset.titleKey); s.setAttribute('aria-label', s.title); });
    document.querySelectorAll('#ld_presets .ld-sw').forEach((s) => s.addEventListener('click', () => setColor(s.dataset.rgb.split(','))));
    $id('ld_off').addEventListener('click', () => ledOff(false));
    setMode('both');
    // 오른쪽 [LED | 화면 | 센서] 탭 — 한 번에 카드 하나(261216 시안 C)
    document.querySelectorAll('.dv-tabs > button').forEach((b) => b.addEventListener('click', () => {
      document.getElementById('article_device').dataset.panel = b.dataset.panel;
      document.querySelectorAll('.dv-tabs > button').forEach((x) => x.setAttribute('aria-selected', x === b ? 'true' : 'false'));
    }));
    // 화면
    ['ol_text', 'ol_size', 'ol_x', 'ol_y'].forEach((i) => $id(i).addEventListener('input', drawPreview));
    $id('ol_send').addEventListener('click', () => {
      emit('oled_text', { text: $id('ol_text').value, size: Number($id('ol_size').value) || 16, x: Number($id('ol_x').value) || 0, y: Number($id('ol_y').value) || 0 });
      setStatus($id('ol_status'), 'ol_sent', 'ok');
    });
    $id('ol_clear').addEventListener('click', () => { emit('oled_clear'); setStatus($id('ol_status'), 'ol_cleared', 'ok'); });
    $id('ol_reset').addEventListener('click', () => { emit('oled_reset'); setStatus($id('ol_status'), '', ''); });
    drawPreview();
    if (document.fonts && document.fonts.ready) document.fonts.ready.then(drawPreview);
    const s = sock();
    if (s) {
      s.on('sensor', onSensor);
      s.on('connect', () => { if (cur === 'device') { emit('sensor_watch', 'on'); ledOff(true); } });   // 다시 붙으면 다시 부탁하고 눈도 꺼진 상태로 맞춘다
      s.on('dev_status', (d) => {
        if (!d) return;
        // 색을 바꿀 때마다 '켰어요' 가 깜빡이지 않게 — LED 는 실패와 [끄기]만 알린다
        if (d.box === 'led' && d.key === 'ld_on_done') { if ($id('ld_status').dataset.kind === 'err') setStatus($id('ld_status'), '', ''); return; }
        setStatus($id(d.box === 'led' ? 'ld_status' : 'ol_status'), d.key, d.kind);
      });
    }
  }

  // 칸을 들어가고 나갈 때(index.js 의 handleMenu) — [기기] 칸에 있는 동안만 센서를 읽고 인체감지를 켠다
  let cur = '';
  function enter(name) {
    if (cur === 'device' && name !== 'device') emit('sensor_watch', 'off');
    // 사진(278KB)은 [기기] 칸을 처음 열 때 받는다(261221, 네트워크 점검 — 전엔 도구를 열 때마다 받았다)
    if (name === 'device') document.querySelectorAll('.dv-fig img[data-src]').forEach((im) => { im.src = im.getAttribute('data-src'); im.removeAttribute('data-src'); });
    if (name === 'device' && cur !== 'device') { emit('sensor_watch', 'on'); setStatus($id('sn_status'), 'sn_watching', ''); ledOff(true); }
    cur = name;
  }

  window.PiboDev = { panel: (n) => { const b = document.querySelector('.dv-tabs > button[data-panel="' + n + '"]'); if (b) b.click(); }, enter, onSensor, logClear, setColor, setMode, drawPreview };
  if (document.readyState === 'loading') document.addEventListener('DOMContentLoaded', init); else init();
})();
