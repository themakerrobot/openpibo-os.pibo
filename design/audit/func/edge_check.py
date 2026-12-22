"""고장·이상한 상황 검사(F-EDGE, 261222) — '열리고 눌린다' 가 아니라 '망가진 뒤에도 쓸 수 있는가' 를 본다.
   $PY design/audit/func/edge_check.py [../openpibo-os.pibrain]
① 시계가 몇 주 건너뜀(이미지를 뜬 날의 시계로 켜졌다가 인터넷에 붙음) ② 저장 파일이 깨짐(쓰는 중 전원 꺼짐)
③ 저장 공간이 꽉 참 ④ 모든 HTTP 경로에 엉뚱한 값 — 500 0, 서버가 계속 살아 있음 ⑤ 예전 판·다른 제품의 블록 프로그램(edge_ui.js)
포트 19350~19398. /home/pi 는 안 건드린다(도구는 unshare 안에서만)
"""
import os, sys, time, json, signal, random, shutil, tempfile, threading, subprocess, http.server
from concurrent.futures import ThreadPoolExecutor
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import requests
from ftools_lib import Srv, FakeMCU, PIBO, HERE, PY, ck, finish, lan_ip

REPO = {'pibo': PIBO}
TMP = tempfile.gettempdir()                # main() 이 따로 만든다(ide_check 가 fuzz 만 불러 쓴다)
_port, _lock = [19350], threading.Lock()


def port():
  with _lock:
    _port[0] += 1
    return _port[0]


# ── 체험 앱 하나(카드 코딩·로봇 놀이) ──
CLOCK = '''import sys, time, runpy, os
_t = time.time
def off():
  try:
    return float(open(os.environ['CLOCK_FILE']).read() or 0)
  except Exception:
    return 0.0
time.time = lambda: _t() + off()
sys.argv = sys.argv[1:]
sys.path.insert(0, os.path.dirname(os.path.abspath(sys.argv[0])))
runpy.run_path(sys.argv[0], run_name='__main__')
'''


class Kids:
  def __init__(self, app, dev, d=None, clock=False):
    self.app, self.dev, self.port, self.d = app, dev, port(), d or tempfile.mkdtemp(dir=TMP)
    self.log = os.path.join(TMP, f'{app}_{dev}_{self.port}.log')
    self.u = f'http://127.0.0.1:{self.port}'
    self.clock = os.path.join(TMP, f'clock_{self.port}')
    open(self.clock, 'w').write('0')
    pre = []
    if clock:
      pre = [os.path.join(TMP, 'clock.py')]
      open(pre[0], 'w').write(CLOCK)
    self.p = subprocess.Popen([PY] + pre + [f'{REPO[dev]}/{app}/run_{app}.py', '--fake', '--fake-speed', '0.05', '--device', dev,
                              '--port', str(self.port), '--data-dir', self.d], env=dict(os.environ, CLOCK_FILE=self.clock, PYTHONDONTWRITEBYTECODE='1'),
                              stdout=open(self.log, 'w'), stderr=subprocess.STDOUT)
    self.up = False
    for _ in range(100):
      try:
        self.up = requests.get(self.u + '/api/alive', timeout=1).ok
        break
      except requests.RequestException:
        if self.p.poll() is not None:
          break
        time.sleep(0.2)

  def get(self, path):
    return requests.get(self.u + path, timeout=8)

  def post(self, path, body=None):
    return requests.post(self.u + path, json=body or {}, timeout=8)

  def trace(self):
    t = open(self.log).read()
    return t[t.index('Traceback'):][-300:] if 'Traceback' in t else ''

  def close(self, sig=signal.SIGTERM):
    self.p.send_signal(sig)
    try:
      self.p.wait(6)
    except subprocess.TimeoutExpired:
      self.p.kill(); self.p.wait()

  def icon(self):
    return self.get('/api/content').json()['trick_icons'][0]


ART = {'w': 24, 'h': 32, 'fps': 4, 'frames': [[3] * 768] * 4, 'steps': [[]] * 4}


def t_clock(dev):
  k = Kids('play', dev, clock=True)
  st = lambda: {n: k.get('/api/pet').json()['stats'][n] for n in ('hunger', 'mood', 'sleepy')}
  try:
    k.post('/api/pet/mode', {'on': True})
    a = st(); time.sleep(1.3)
    open(k.clock, 'w').write(str(21 * 86400)); time.sleep(2.3); b = st()
    open(k.clock, 'w').write('-3600'); time.sleep(1.3)
    c = k.post('/api/pet/act', {'act': 'feed'}).json().get('reaction')
    ck(f'F-EDGE-CLOCK-{dev}', a == b and c == 'eat', f'시계가 3주 앞으로 가도 키우기 점수 그대로 {a} → {b}, 뒤로 가도 밥 주기 {c}')
  finally:
    k.close()


BAD = {'빈': b'', '반쪽': None, 'null': b'null', '목록': b'[1,2]', '이진': bytes(range(256)) * 4,
       '엉뚱한값': b'{"items":"x","hunger":"many","name":5,"voice":9,"done":3,"frames":7,"color":[],"w":"a"}'}


def t_corrupt(app, dev, kind):
  k = Kids(app, dev)
  if app == 'play':
    k.post('/api/pet/mode', {'on': True}); k.post('/api/pet/profile', {'name': '하늘'})
    if dev == 'pibrain':
      k.post('/api/art/mode', {'on': True}); k.post('/api/art/save', ART)
  else:
    k.post('/api/settings', {'settings': {'voice': 'm2'}})
    k.post('/api/tricks/save', {'name': '인사', 'icon': k.icon(), 'program': [{'c': 'a:do'}]})
  time.sleep(0.4); k.close(signal.SIGKILL)
  files = [os.path.join(r, f) for r, _, x in os.walk(k.d) for f in x if f.endswith('.json')]
  for f in files:
    b = open(f, 'rb').read()
    open(f, 'wb').write(b[:len(b) // 2] if BAD[kind] is None else BAD[kind])
  k2 = Kids(app, dev, d=k.d)
  bad = [] if k2.up else ['안 뜸']
  try:
    if k2.up:
      gets = ['/', '/api/content', '/api/state'] + (['/api/pet', '/api/art'] if app == 'play' else ['/api/run'])
      bad += [(g, r.status_code) for g in gets for r in [k2.get(g)] if r.status_code != 200]
      if app == 'play':
        posts = [('/api/pet/mode', {'on': True}), ('/api/pet/profile', {'name': '바다'}), ('/api/pet/act', {'act': 'feed'})]
        posts += [('/api/art/mode', {'on': True}), ('/api/art/save', ART)] if dev == 'pibrain' else []
      else:
        posts = [('/api/settings', {'settings': {'voice': 'm1'}}), ('/api/tricks/save', {'name': '둘', 'icon': k2.icon(), 'program': [{'c': 'a:do'}]}),
                 ('/api/run', {'program': [{'c': 'a:do'}]})]
      bad += [(p, r.status_code, r.text[:60]) for p, b in posts for r in [k2.post(p, b)] if r.status_code != 200]
      if k2.trace():
        bad.append(k2.trace())
  finally:
    k2.close()
  ck(f'F-EDGE-FILE-{app}-{dev}-{kind}', files and not bad, f'깨진 파일 {len(files)}개로 켜기 → 화면·저장·실행 {bad or "됨"}')


def fill(d):
  fd = os.open(d + '/fill', os.O_CREAT | os.O_WRONLY)
  for n in (4096, 1):
    try:
      while True:
        os.write(fd, b'0' * n)
    except OSError:
      pass
  os.close(fd)


def t_full(app, dev):
  d = os.path.join(TMP, f'full_{app}_{dev}'); os.makedirs(d)
  if subprocess.run(['mount', '-t', 'tmpfs', '-o', 'size=200k', 'tmpfs', d]).returncode:
    ck(f'F-EDGE-FULL-{app}-{dev}', False, 'tmpfs 를 못 걸었다(root 로 돌릴 것)'); return
  k = Kids(app, dev, d=d)
  tmps = lambda: [f for r, _, x in os.walk(d) for f in x if f.endswith('.tmp')]
  try:
    if app == 'play':
      k.post('/api/pet/mode', {'on': True}); k.post('/api/pet/profile', {'name': '하늘'}); k.post('/api/art/mode', {'on': True})
      fill(d)
      if dev == 'pibrain':
        r = k.post('/api/art/save', ART)
        ck(f'F-EDGE-FULL-{app}-{dev}-art', r.status_code == 507 and r.json()['error'] == 'disk full', f'꽉 찼을 때 그림 저장 → 알림 {r.status_code}')
      a, b = k.post('/api/pet/profile', {'name': '바다'}).status_code, k.post('/api/pet/act', {'act': 'feed'}).status_code
      time.sleep(1.5)
      old = json.load(open(d + '/p/1/pet.json')).get('name')
      ck(f'F-EDGE-FULL-{app}-{dev}', (a, b) == (200, 200) and old == '하늘' and not tmps() and not k.trace(),
         f'꽉 차도 키우기는 계속({a}·{b}), 예전 파일 그대로({old}), 남은 임시 파일 {tmps()}')
      os.remove(d + '/fill'); k.post('/api/pet/profile', {'name': '바다'})
      ck(f'F-EDGE-FULL-{app}-{dev}-again', json.load(open(d + '/p/1/pet.json')).get('name') == '바다', '비운 뒤 다시 저장됨')
    else:
      ic = k.icon()
      save = lambda n, **kw: k.post('/api/tricks/save', dict({'name': n, 'icon': ic, 'program': [{'c': 'a:do'}]}, **kw))
      tid = save('인사').json()['trick']['id']
      fill(d); r = save('둘'); names = [t['name'] for t in k.get('/api/state').json()['tricks']]
      ck(f'F-EDGE-FULL-{app}-{dev}', r.status_code == 507 and names == ['인사'] and not tmps(), f'꽉 찼을 때 재주 저장 → 알림 {r.status_code}, 목록에도 안 생김 {names}')
      k.post('/api/run', {'program': [{'c': 'a:do'}]}); time.sleep(1.5); run = k.get('/api/run').json()
      ck(f'F-EDGE-FULL-{app}-{dev}-run', not run['running'], f"꽉 차도 실행은 끝난다(running {run['running']}) — 전엔 '실행 중' 에 멈췄다")
      r = k.post('/api/tricks/delete', {'id': tid}); names = [t['name'] for t in k.get('/api/state').json()['tricks']]
      ck(f'F-EDGE-FULL-{app}-{dev}-del', (r.status_code == 507) == (names == ['인사']), f'지우기 {r.status_code} · 목록 {names} — 파일과 어긋나지 않음')
      os.remove(d + '/fill')
      ck(f'F-EDGE-FULL-{app}-{dev}-again', save('셋').status_code == 200 and not k.trace(), '비운 뒤 다시 저장됨')
  finally:
    k.close(); subprocess.run(['umount', d])


def t_motion_save():
  """도구 [동작] — 내 동작 파일을 못 쓰면 알리고 목록은 그대로(임시 파일 자리에 폴더를 두어 쓰기를 막는다)"""
  import socketio
  m = FakeMCU(port())
  s = Srv(PIBO, port(), env={'PIBO_DEVICE_URL': m.url}, prepare=lambda h: os.makedirs(os.path.join(h, 'mymotion.json.tmp'))).start()
  try:
    for _ in range(60):                      # 로봇 준비가 끝날 때까지
      if requests.get(s.url('/export_motion/all'), timeout=5).status_code != 503:
        break
      time.sleep(0.3)
    got = []; c = socketio.Client(reconnection=False)
    c.on('disp_motion', lambda d=None: got.append(d)); c.connect(s.url(''), transports=['polling'])
    time.sleep(2)
    c.emit('add_frame', 0); c.emit('add_motion', '새동작'); time.sleep(1)
    e = [d for d in got if (d or {}).get('error')]
    ck('F-EDGE-MOTION-1', e and e[-1]['error'] == 'motion_save_fail' and '새동작' not in e[-1]['record'], f'못 쓰면 알리고 목록에 안 넣음 {e[-1:]}')
    r = requests.post(s.url('/import_motion'), files={'data': ('a.json', json.dumps({'가져온': {'init_def': 0, 'pos': [{'d': [0] * 10, 'seq': 0}]}}))}, timeout=8)
    ck('F-EDGE-MOTION-2', r.status_code == 507 and r.json()['result'] == 'motion_save_fail', f'가져오기도 알림 {r.status_code} {r.text[:60]}')
    os.rmdir(os.path.join(s.home, 'mymotion.json.tmp')); got.clear(); c.emit('add_motion', '새동작'); time.sleep(1)
    ck('F-EDGE-MOTION-3', any('새동작' in (d or {}).get('record', {}) for d in got) and '새동작' in open(os.path.join(s.home, 'mymotion.json'), encoding='utf-8').read().encode().decode('unicode_escape', 'ignore')
       or '\\uc0c8' in open(os.path.join(s.home, 'mymotion.json')).read(), '쓸 수 있게 되면 저장됨')
    c.disconnect()
  finally:
    s.cleanup(); m.close()


# ── 엉뚱한 값 ──
VALS = [None, '', 'x' * 20000, -1, 0, 1e308, True, [], {}, [[]], {'a': [None]}, '../../etc/passwd', '<img src=x onerror=alert(1)>', '가\x00나', '🤖' * 50, ['a:do'], 2 ** 70, 'NaN']
KEYS = ['id', 'name', 'program', 'icon', 'settings', 'what', 'text', 'model', 'cells', 'frames', 'steps', 'w', 'h', 'fps', 'on', 'act', 'lang', 'value', 'voice', 'volume',
        'style', 'color', 'kind', 'hat', 'glasses', 'challenge', 'guide', 'test', 'message', 'speak', 'ssid', 'psk', 'items', 'face', 'run', 'card']


def fuzz(u, skip=(), okay=()):
  """openapi 에 적힌 모든 경로에 엉뚱한 값을 넣는다. (보낸 수, 500·멈춤·끊김 목록). okay = 일부러 5xx 로 알리는 응답(글자)"""
  spec = requests.get(u + '/openapi.json', timeout=8).json()
  rnd, s, bad, n = random.Random(1), requests.Session(), {}, 0

  def call(m, p, **kw):
    try:
      # 카메라처럼 끝없이 보내는 경로가 있어 본문은 오류일 때만 읽는다
      with s.request(m, u + p, timeout=10, allow_redirects=False, stream=True, **kw) as r:
        if r.status_code >= 500 and not any(o in r.text for o in okay):
          bad.setdefault((m, p.split('?')[0][:50], r.status_code), str(kw)[:150])
    except requests.RequestException as e:
      bad.setdefault((m, p[:50], type(e).__name__), str(kw)[:150])
  for p, ms in spec['paths'].items():
    if any(p.startswith(x) for x in skip):
      continue
    for m, d in ms.items():
      names, m = [x['name'] for x in d.get('parameters', [])], m.upper()
      for v in VALS:
        q = {x: (v if isinstance(v, (str, int, float)) else json.dumps(v)) for x in names if '{' + x + '}' not in p}
        pp = p
        for x in names:
          pp = pp.replace('{' + x + '}', requests.utils.quote(str(v)[:300] or '-', safe=''))
        n += 1
        if 'requestBody' not in d:
          call(m, pp, params=q); continue
        call(m, pp, params=q, json=v if not isinstance(v, float) else 'inf')
        call(m, pp, json={k: (v if not isinstance(v, float) else 'inf') for k in KEYS})
        call(m, pp, json={k: rnd.choice([x for x in VALS if not isinstance(x, float)]) for k in rnd.sample(KEYS, 14)})
        n += 2
      if 'requestBody' in d:
        call(m, p, data=b'{bad', headers={'Content-Type': 'application/json'})
        call(m, p, files={'files': ('../../x', 'a'), 'data': ('x\n.zip', b'zz'), 'file': ('a', b'PK')}); n += 2
  return n, bad


def fuzz_ck(cid, u, **kw):
  n, bad = fuzz(u, **kw)
  alive = requests.get(u + '/', timeout=8).status_code
  ck(cid, not bad and alive == 200, f'엉뚱한 요청 {n}개 → 살아 있음 {alive}, 서버 오류 {list(bad.items())[:3] or 0}')


def t_fuzz_kids(app, dev):
  k = Kids(app, dev)
  try:
    fuzz_ck(f'F-EDGE-FUZZ-{app}-{dev}', k.u)
  finally:
    k.close()


def t_fuzz_tools(dev):
  m = FakeMCU(port())
  s = Srv(REPO[dev], port(), env={'PIBO_DEVICE_URL': m.url}).start()
  try:
    fuzz_ck(f'F-EDGE-FUZZ-tools-{dev}', s.url('').rstrip('/'), okay=('motion_export_none', 'camera_not_ready', 'not_ready', 'face_err_loading', 'motion_not_found'))
  finally:
    s.cleanup(); m.close()


def t_fuzz_cls(dev):
  d = tempfile.mkdtemp(dir=TMP); os.makedirs(d + '/ctl'); os.makedirs(d + '/m'); pt = port(); u = f'http://127.0.0.1:{pt}'
  p = subprocess.Popen([PY, os.path.join(HERE, 'serve_classify.py'), REPO[dev], d + '/hw', str(pt)],
                       env=dict(os.environ, FAKECAM_CTL=d + '/ctl', PIBO_MODEL_ROOT=d + '/m', PYTHONDONTWRITEBYTECODE='1'), stdout=open(d + '/out', 'w'), stderr=subprocess.STDOUT)
  try:
    for _ in range(80):
      try:
        requests.get(u, timeout=1); break
      except requests.RequestException:
        time.sleep(0.3)
    fuzz_ck(f'F-EDGE-FUZZ-classifier-{dev}', u)
    ck(f'F-EDGE-FUZZ-classifier-{dev}-left', not os.listdir(d + '/m'), f"모델 폴더에 찌꺼기 없음 {os.listdir(d + '/m')[:5]}")
  finally:
    p.terminate(); p.wait(8)


# ── 코딩 화면: 예전 판·다른 제품의 블록 ──
def t_blocks(dev):
  root, pt = REPO[dev], port()

  class H(http.server.SimpleHTTPRequestHandler):
    def translate_path(self, path):
      path = path.split('?')[0]
      return root + ('/ide/templates/index.html' if path == '/ide' else '/ide' + path)

    def log_message(self, *a):
      pass
  srv = http.server.ThreadingHTTPServer(('0.0.0.0', pt), H)
  threading.Thread(target=srv.serve_forever, daemon=True).start()
  r = subprocess.run(['node', os.path.join(HERE, 'edge_ui.js'), f'http://{lan_ip()}:{pt}', dev], stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True, timeout=90)
  srv.shutdown()
  n = 0
  for line in r.stdout.split('\n'):
    a = line.split(' ', 2)
    if len(a) == 3 and a[0].startswith('F-EDGE'):
      n += 1; ck(a[0], a[1] == 'OK', a[2])
  if n < 8:
    ck(f'F-EDGE-UI-{dev}', False, f'화면 검사가 끝까지 안 돌았다({n}) {r.stdout[-300:]}')


def main():
  global TMP
  for a in sys.argv[1:]:
    REPO['pibrain'] = os.path.abspath(a)
  TMP = tempfile.mkdtemp(prefix='edge_')
  devs = list(REPO)
  jobs = [(t_blocks, (d,)) for d in devs] + [(t_fuzz_cls, (d,)) for d in devs] + [(t_fuzz_tools, (d,)) for d in devs]
  jobs += [(t_fuzz_kids, ('play', d)) for d in devs] + [(t_fuzz_kids, ('cards', devs[0])), (t_motion_save, ())]
  jobs += [(t_clock, (d,)) for d in devs] + [(t_full, ('play', d)) for d in devs] + [(t_full, ('cards', devs[0]))]
  jobs += [(t_corrupt, (a, d, k)) for a in ('play', 'cards') for d in devs for k in BAD if a == 'play' or d == devs[0]]

  def one(j):
    try:
      j[0](*j[1])
    except Exception as e:
      import traceback
      traceback.print_exc()
      ck(f"F-EDGE-{j[0].__name__[2:].upper()}-{'-'.join(map(str, j[1]))}", False, f'검사가 멈춤: {e!r}')
  try:
    with ThreadPoolExecutor(4) as ex:
      list(ex.map(one, jobs))
  finally:
    shutil.rmtree(TMP, ignore_errors=True)
  finish()


if __name__ == '__main__':
  if os.environ.get('EDGE_NS') != '1':      # 작은 tmpfs 를 걸려고 따로 된 마운트 공간에서 다시 돈다
    os.execvpe('unshare', ['unshare', '-m', '--propagation', 'private', PY, os.path.abspath(__file__)] + sys.argv[1:], dict(os.environ, EDGE_NS='1'))
  main()
