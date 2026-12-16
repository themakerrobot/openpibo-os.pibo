#!/usr/bin/env python3
"""전수 조사(기능) — 카드 코딩(cards/). 화면이 뜨는지가 아니라 카드·버튼·API 를 하나씩 실제로 돌려 결과를 본다.

  PY=<파이썬> $PY design/audit/func/cards_check.py ../openpibo-os.pibrain [--no-browser] [--only=pibo@piBo]

  PY: fastapi·uvicorn·pillow·numpy·opencv 가 있는 파이썬(도움말 빌드와 같은 것). node + playwright 는 컨테이너 것을 쓴다.
  가짜 로봇(--fake)으로 서버를 스스로 띄우고 끈다(포트 19000~19099). /home/pi 는 건드리지 않는다(임시 폴더).

  F-CARDS-1  카드 하나씩 실행 — 제품마다 모든 카드(내가 쓴 말·글자·내 동작 포함), 로봇이 한 일(가짜 로그)이 맞는지
  F-CARDS-2  반복·만약(일어남/안 일어남)·기다리기(센서) 안의 카드 횟수, 실행 중 [정지](센서·만약 기다리는 중)
  F-CARDS-3  제품 거르기 — 다른 제품 카드는 400, /api/content·도전·차시 카드가 그 제품 것만
  F-CARDS-4  내 재주 — 저장·실행·겹(3)·돌고 돎·쓰이는 재주 지우기·한도(24개·20장·300번)·이름 겹침·없어진 카드
  F-CARDS-5  도전 — 도전마다 맞는 답(별 3)·덜 줄인 답(별 2)·틀린 답(0), 진도·도달 기록
  F-CARDS-6  [블록으로 보기] — 카드 종류마다 블록 모양, 소리 파일 복사, 재주 → 함수
  F-CARDS-7  내보낸 파일을 실제 IDE(Blockly)에 열기 → 없는 블록·경고 0, 파이썬 코드 → py_compile
  F-CARDS-8  내보낸 파이썬을 가짜 openpibo 로 실행 → 로봇에게 시키는 일이 앱(가짜 로그)과 같은지, 파일 경로가 리포에 있는지
  F-CARDS-9  그 밖의 API(/api/say·voice/prep·screen/home·stop·settings·report·reset·mymotions·photo·content·state)
  F-CARDS-10 잘못된 입력 → 400/404/409/422 (500 아님)
  F-CARDS-11 내용 파일 — 문장 틀(이름 자리)·소리 파일·화면 그림 파일·동작 이름(motion_db, 있으면)
  F-CARDS-12 화면(playwright) — 처음 → 도전/만들기/내 재주, 탭마다 카드 놓기, 실행·정지·재주 저장·블록으로 보기·설정·기록·처음부터, 영어
  F-CARDS-13 화면 문구 키(ko2en.js)가 한/영 다 있는지

끝 코드: FAIL 이 하나라도 있으면 1
"""
import os
import re
import sys
import json
import time
import shutil
import socket
import tempfile
import subprocess
import py_compile
import urllib.request
import urllib.error

HERE = os.path.dirname(os.path.abspath(__file__))
PIBO = os.path.dirname(os.path.dirname(os.path.dirname(HERE)))
ARGS = [a for a in sys.argv[1:] if not a.startswith('--')]
PIBRAIN = os.path.abspath(ARGS[0]) if ARGS else None
NO_BROWSER = '--no-browser' in sys.argv
ONLY = [a[7:] for a in sys.argv if a.startswith('--only=')]      # 예 --only=pibo@piBo (시험 고칠 때)
PY = sys.executable
SPEED = 0.02
PORT0 = 19000
RES = []                       # (번호, OK|FAIL|SKIP, 내용)
TMP = tempfile.mkdtemp(prefix='cards_check_')
PROCS = []


def report(n, ok, detail):
  st = ok if isinstance(ok, str) else ('OK' if ok else 'FAIL')
  RES.append((n, st, detail))
  print(f'F-CARDS-{n} {st} {detail}', flush=True)


# ── HTTP ──────────────────────────────────────────────────────────────────
def http(port, method, path, body=None, raw=False, timeout=30):
  data = None
  headers = {}
  if body is not None:
    data = body if isinstance(body, bytes) else json.dumps(body).encode()
    headers['Content-Type'] = 'application/json'
  req = urllib.request.Request(f'http://127.0.0.1:{port}{path}', data=data, method=method, headers=headers)
  try:
    with urllib.request.urlopen(req, timeout=timeout) as r:
      b = r.read()
      return r.status, (b if raw else _json(b)), dict(r.headers)
  except urllib.error.HTTPError as e:
    b = e.read()
    return e.code, (b if raw else _json(b)), dict(e.headers)


def _json(b):
  try:
    return json.loads(b or b'null')
  except ValueError:
    return {'_text': b[:200].decode('utf-8', 'replace')}


def get(port, path):
  return http(port, 'GET', path)[:2]


def post(port, path, body=None):
  return http(port, 'POST', path, {} if body is None else body)[:2]


# ── 서버 ──────────────────────────────────────────────────────────────────
def free_port():
  global PORT0
  while PORT0 < 19100:
    p = PORT0
    PORT0 += 1
    with socket.socket() as s:
      try:
        s.bind(('0.0.0.0', p))
        return p
      except OSError:
        continue
  raise RuntimeError('19000~19099 에 빈 포트가 없다')


class Server:
  def __init__(self, repo, device, name, ide_port=None, data=None, code=None, mymotion=None):
    self.repo, self.device, self.name = repo, device, name
    self.port = free_port()
    self.data = data or os.path.join(TMP, name, 'kids')
    self.code = code or os.path.join(TMP, name, 'code')
    self.mm = mymotion or os.path.join(TMP, name, 'mymotion.json')
    if not os.path.exists(self.mm):
      os.makedirs(os.path.dirname(self.mm), exist_ok=True)
      with open(self.mm, 'w') as f:
        json.dump({'내춤': {'init': [0] * 10, 'pos': []}, 'wave_me': {'init': [0] * 10, 'pos': []}}, f)
    env = dict(os.environ, PIBO_IDE_PORT=str(ide_port or 80))
    self.logf = open(os.path.join(TMP, f'{name}.log'), 'w')
    self.p = subprocess.Popen([PY, os.path.join(repo, 'cards', 'run_cards.py'), '--fake', '--fake-speed', str(SPEED),
                               '--device', device, '--port', str(self.port), '--data-dir', self.data,
                               '--code-dir', self.code, '--mymotion', self.mm],
                              cwd=os.path.join(repo, 'cards'), env=env, stdout=self.logf, stderr=subprocess.STDOUT)
    PROCS.append(self.p)
    for _ in range(150):
      try:
        if get(self.port, '/api/state')[0] == 200:
          break
      except OSError:
        pass
      time.sleep(0.1)
    else:
      raise RuntimeError(f'{name} 서버가 안 떴다: {self.tail()}')
    self.C = get(self.port, '/api/content')[1]
    self.settle()

  def tail(self):
    self.logf.flush()
    with open(self.logf.name, encoding='utf-8', errors='replace') as f:
      return f.read()[-1500:]

  def stop(self):
    self.p.terminate()
    try:
      self.p.wait(5)
    except subprocess.TimeoutExpired:
      self.p.kill()

  # 가짜 로그
  def log(self):
    return get(self.port, '/api/fake/log')[1]['log']

  def settle(self, quiet=0.3, limit=5):
    """반응(효과음·말)이 다 끝나 로그가 멈출 때까지"""
    n, t, end = -1, time.time(), time.time() + limit
    while time.time() < end:
      k = len(self.log())
      if k != n:
        n, t = k, time.time()
      elif time.time() - t >= quiet:
        return
      time.sleep(0.05)

  def run(self, program, challenge=None, lang='ko', auto=True, timeout=40, on_wait=None):
    """카드 줄 실행 → (상태, 끝난 /api/run, 그동안 로그, 시작 응답). auto 면 센서를 기다릴 때 그 입력을 넣는다"""
    n0 = len(self.log())
    st, r = post(self.port, '/api/run', {'program': program, 'challenge': challenge, 'lang': lang})
    if st != 200:
      return st, r, [], r
    end, armed, waits = time.time() + timeout, True, []
    while True:
      s = get(self.port, '/api/run')[1]
      if not s['running']:
        break
      if s['waiting']:
        if armed:
          waits.append(s['waiting'])
          if on_wait:
            on_wait(s)
          elif auto:
            post(self.port, '/api/fake/input', {'input': s['waiting']})
          armed = False
      else:
        armed = True
      if time.time() > end:
        post(self.port, '/api/stop')
        s = dict(s, error='TIMEOUT')
        break
      time.sleep(0.02)
    lg = self.log()[n0:]
    s['_waits'] = waits
    return 200, s, lg, r

  def save_trick(self, program, name='', icon='fa-star', tid=None, challenge=None, lang='ko'):
    body = {'id': tid, 'name': name, 'icon': icon, 'program': program, 'lang': lang, 'challenge': challenge}
    st, r = post(self.port, '/api/tricks/save', body)
    self.settle()
    return st, r


def wait_http(url, sec=20):
  end = time.time() + sec
  while time.time() < end:
    try:
      urllib.request.urlopen(url, timeout=1).read()
      return True
    except Exception:  # noqa: BLE001
      time.sleep(0.2)
  return False


# ── 기대값 ────────────────────────────────────────────────────────────────
ROBOTS = {
  'pibo':    {'ko': {'name': '파이보', 'name_ya': '파이보야', 'light': '눈'},
              'en': {'name': 'Pibo', 'name_ya': 'Pibo', 'light': 'eyes'}},
  'pibrain': {'ko': {'name': '파이브레인', 'name_ya': '파이브레인이야', 'light': '불빛'},
              'en': {'name': 'piBrain', 'name_ya': 'piBrain', 'light': 'light'}},
}
FREE_V = {'say': '안녕 친구', 'screen': '하이'}


def expect(srv, cid, v=None, lang='ko', raw=None):
  """카드 하나 → 가짜 로그에 남을 것"""
  c = raw or srv.C['cards'].get(cid)
  k, a = c['kind'], c['arg']
  if k in ('motion', 'move'):
    return [['motion', a]]
  if k == 'mymotion':
    return [['mymotion', a]]
  if k == 'colour':
    return [['colour', list(a)]]
  if k == 'say':
    return [['say', v.strip() if c.get('free') else srv.C['phrases'][a][lang]]]
  if k == 'sound':
    return [['sound', a]]
  if k == 'screen':
    return [['screen_card', a, (v or '').strip()]]
  if k == 'photo':
    return [['photo']]
  if k == 'sense':
    return [['sense', a]]
  if k == 'wait':
    return []
  raise ValueError(k)


def node_for(srv, cid):
  c = srv.C['cards'][cid]
  n = {'c': cid}
  if c.get('free'):
    n['v'] = FREE_V[c['kind']]
  return n


def first(srv, kind, skip=()):
  for k, c in srv.C['cards'].items():
    if c['kind'] == kind and not c.get('free') and k not in skip:
      return k
  return None


# ── F1·F2·F3: 카드 실행 ───────────────────────────────────────────────────
def check_cards(srv):
  bad, n = [], 0
  for cid, c in srv.C['cards'].items():
    if c['kind'] in ('repeat', 'if'):
      continue
    for lang in (('ko', 'en') if c['kind'] == 'say' else ('ko',)):
      node = node_for(srv, cid)
      st, s, lg, r0 = srv.run([node], lang=lang)
      n += 1
      want = expect(srv, cid, node.get('v'), lang) + [['rest']]
      if st != 200:
        bad.append(f'{cid}: /api/run {st} {r0}')
      elif s.get('error'):
        bad.append(f'{cid}: error={s["error"]!r}')
      elif lg != want:
        bad.append(f'{cid}/{lang}: 로그 {lg} ≠ {want}')
      elif c['kind'] == 'photo':
        if not s.get('photo'):
          bad.append(f'{cid}: run.photo 없음 (warn={s.get("warn")})')
        else:
          st2, b, h = http(srv.port, 'GET', '/api/photo/' + s['photo'], raw=True)
          if st2 != 200 or not b.startswith(b'\xff\xd8') or 'image/jpeg' not in h.get('content-type', ''):
            bad.append(f'{cid}: /api/photo {st2} {h.get("content-type")}')
      if c['kind'] == 'say' and lang == 'en' and not c.get('free'):
        if re.search('[가-힣]', lg[0][1] if lg else ''):
          bad.append(f'{cid}/en: 영어 말에 한글 {lg[0][1]!r}')
      if c['kind'] == 'sense' and s.get('_waits') != [c['arg']]:
        bad.append(f'{cid}: waiting 표시 {s.get("_waits")}')
  # 내가 쓴 말: 영어도 그대로
  # 내 동작(파이보만)
  mm = get(srv.port, '/api/mymotions')[1].get('names')
  if srv.device == 'pibo':
    if sorted(mm or []) != sorted(['내춤', 'wave_me']):
      bad.append(f'/api/mymotions {mm}')
    for name in mm or []:
      st, s, lg, r0 = srv.run([{'c': 'mm:' + name}])
      n += 1
      if st != 200 or s.get('error') or lg != [['mymotion', name], ['rest']]:
        bad.append(f'mm:{name}: {st} {s.get("error") if isinstance(s, dict) else s} {lg}')
  else:
    st, r = post(srv.port, '/api/run', {'program': [{'c': 'mm:내춤'}]})
    if mm != [] or st != 400:
      bad.append(f'piBrain 내 동작: names={mm} run={st}')
  report(1, not bad, f'{srv.name}: 카드 {n}번 실행' + (' — ' + ' | '.join(bad[:8]) if bad else ''))


def check_flow(srv):
  bad = []
  sense = first(srv, 'sense')
  ifc = next(k for k, c in srv.C['cards'].items() if c['kind'] == 'if')
  ifarg = srv.C['cards'][ifc]['arg']
  # 반복: 안의 카드 수 × 횟수
  for rc in [k for k, c in srv.C['cards'].items() if c['kind'] == 'repeat']:
    times = srv.C['cards'][rc]['arg']
    st, s, lg, _ = srv.run([{'c': rc, 'body': [{'c': 'a:do'}, {'c': 'c:red'}]}, {'c': 'a:mi'}])
    want = ([['sound', 'do'], ['colour', [255, 0, 0]]] * times) + [['sound', 'mi'], ['rest']]
    if st != 200 or s.get('error') or lg != want:
      bad.append(f'{rc}: {lg[:6]}… ({len(lg)}줄, 기대 {len(want)})')
  # 빈 반복도 돈다(오류 없이)
  st, s, lg, _ = srv.run([{'c': 'r:2', 'body': []}, {'c': 'a:do'}])
  if st != 200 or s.get('error') or lg != [['sound', 'do'], ['rest']]:
    bad.append(f'빈 반복: {st} {lg}')
  # 만약: 일어나면 안의 카드, 안 일어나면 건너뜀(3초 살핌)
  st, s, lg, _ = srv.run([{'c': ifc, 'body': [{'c': 'a:ding'}]}, {'c': 'a:do'}], auto=True)
  if lg != [['sense', ifarg], ['sound', 'ding'], ['sound', 'do'], ['rest']] or s.get('error'):
    bad.append(f'{ifc} 일어남: {lg}')
  t0 = time.time()
  st, s, lg, _ = srv.run([{'c': ifc, 'body': [{'c': 'a:ding'}]}, {'c': 'a:do'}], auto=False)
  dt = time.time() - t0
  if lg != [['sense', ifarg], ['sound', 'do'], ['rest']] or not (2.5 < dt < 8):
    bad.append(f'{ifc} 안 일어남: {lg} {dt:.1f}초')
  # 센서 기다리기: 입력 전엔 다음 카드로 안 감
  def late(s):
    time.sleep(0.4)
    lg = srv.log()
    if lg and lg[-1] != ['sense', s['waiting']]:
      bad.append(f'{sense}: 입력 전에 다음 카드 {lg[-1]}')
    post(srv.port, '/api/fake/input', {'input': s['waiting']})
  st, s, lg, _ = srv.run([{'c': sense}, {'c': 'a:do'}], on_wait=late)
  if lg != [['sense', srv.C['cards'][sense]['arg']], ['sound', 'do'], ['rest']] or s.get('error'):
    bad.append(f'{sense}: {lg} {s.get("error")}')
  # 정지 — 센서·만약 기다리는 중
  for prog, label in (([{'c': sense}, {'c': 'a:do'}], 'sense'), ([{'c': ifc, 'body': [{'c': 'a:do'}]}, {'c': 'a:re'}], 'if')):
    def stopper(s):
      st2, r2 = post(srv.port, '/api/run', {'program': [{'c': 'a:do'}]})
      if st2 != 409:
        bad.append(f'실행 중 다시 실행 → {st2} (409 기대)')
      post(srv.port, '/api/stop')
    t0 = time.time()
    st, s, lg, _ = srv.run(prog, on_wait=stopper, timeout=10)
    dt = time.time() - t0
    if s.get('error') or s.get('running') or ['sound', 'do'] in lg[1:] or ['sound', 're'] in lg or lg[-1:] != [['rest']] or dt > 2.5:
      bad.append(f'정지({label}): {lg} err={s.get("error")!r} {dt:.1f}초')
  # 정지 뒤 바로 다시 실행이 된다
  st, s, lg, _ = srv.run([{'c': 'a:do'}])
  if lg != [['sound', 'do'], ['rest']]:
    bad.append(f'정지 뒤 실행: {lg}')
  report(2, not bad, f'{srv.name}: 반복·만약·센서·정지' + (' — ' + ' | '.join(bad[:6]) if bad else ''))


def check_device(srv):
  bad = []
  allc = json.load(open(os.path.join(srv.repo, 'cards', 'content.json'), encoding='utf-8'))
  for cid, c in allc['cards'].items():
    ok = srv.device in c.get('device', [srv.device])
    if ok != (cid in srv.C['cards']):
      bad.append(f'/api/content {cid} 있음={cid in srv.C["cards"]}')
    if not ok:
      st, r = post(srv.port, '/api/run', {'program': [node_for_raw(cid, c)]})
      if st != 400:
        bad.append(f'남의 카드 {cid} 실행 → {st}')
  ids = [c['id'] for c in srv.C['challenges']]
  if len(ids) != len(set(ids)):
    bad.append(f'도전 id 겹침 {ids}')
  for ch in [c for c in allc['challenges'] if srv.device in c.get('device', [srv.device])]:
    chk = ch['check']
    need = list(chk.get('want') or []) + list(ch.get('start') or []) + [x for x in (chk.get('if_has') or []) if x]
    for x in need:
      if x not in srv.C['cards']:
        bad.append(f'도전 {ch["id"]} 가 이 제품에 없는 카드 {x}')
  for l in allc['lessons']:
    for x in l['cards']:
      if x not in ('tricks', 'mymotions') and x not in allc['cards']:
        bad.append(f'차시 {l["n"]} 의 없는 카드 {x}')
  inl = {x for l in allc['lessons'] for x in l['cards']}
  for cid in allc['cards']:
    if cid not in inl:
      bad.append(f'카드 {cid} 가 어느 차시에도 없음 → [만들기]에 안 보임')
  report(3, not bad, f'{srv.name}: 제품 거르기' + (' — ' + ' | '.join(bad[:6]) if bad else ''))


def node_for_raw(cid, c):
  n = {'c': cid}
  if c.get('free'):
    n['v'] = FREE_V[c['kind']]
  return n


# ── F4: 내 재주 ───────────────────────────────────────────────────────────
def check_tricks(srv):
  bad = []
  hello = 's:hello'
  st, r = srv.save_trick([{'c': hello}, {'c': 'a:do'}], name='인사')
  if st != 200:
    report(4, False, f'{srv.name}: 첫 재주 저장 {st} {r}')
    return
  t1 = r['trick']['id']
  st, s, lg, _ = srv.run([{'c': t1}, {'c': 'r:2', 'body': [{'c': t1}]}])
  w = expect(srv, hello) + [['sound', 'do']]
  if lg != w * 3 + [['rest']] or s.get('error'):
    bad.append(f'재주 실행: {lg}')
  st, r = srv.save_trick([{'c': t1}], name='인사')                  # 이름 겹침 → '인사 2'
  t2 = r.get('trick', {}).get('id')
  if st != 200 or r['trick']['name'] == '인사':
    bad.append(f'이름 겹침: {st} {r.get("trick", {}).get("name")}')
  st, r = srv.save_trick([{'c': t2}], name='가나다라마바사아자차카')  # 8자로
  t3 = r.get('trick', {}).get('id')
  if st != 200 or len(r['trick']['name']) > 8:
    bad.append(f'이름 길이: {r.get("trick", {}).get("name")}')
  st, s, lg, _ = srv.run([{'c': t3}])
  if lg != w + [['rest']]:
    bad.append(f'3겹 실행: {lg}')
  st, r = srv.save_trick([{'c': t3}])
  if st != 400 or r.get('error') != 'too deep':
    bad.append(f'4겹 저장 → {st} {r} (too deep 기대)')
  st, r = srv.save_trick([{'c': t3}], tid=t1)
  if st != 400 or r.get('error') != 'cycle':
    bad.append(f'돌고 돎(t1←t3) → {st} {r}')
  st, r = srv.save_trick([{'c': t1}], tid=t1)
  if st != 400 or r.get('error') != 'cycle':
    bad.append(f'자기 자신 → {st} {r}')
  st, r = srv.save_trick([{'c': 'a:re'}], name='작은')
  t4 = r['trick']['id']
  st, r = srv.save_trick([{'c': t4}], tid=t1)          # t1 이 2겹이 되면 t3 가 4겹 → 막아야
  if st != 400 or r.get('error') != 'too deep':
    bad.append(f'고쳐서 4겹 → {st} {r}')
  st, r = post(srv.port, '/api/tricks/delete', {'id': t1})
  if st != 409 or r.get('error') != 'in use' or not r.get('users'):
    bad.append(f'쓰이는 재주 지우기 → {st} {r}')
  # 고치면 쓰는 재주도 바뀐다
  st, r = srv.save_trick([{'c': 'a:mi'}], name='인사', tid=t1)
  st, s, lg, _ = srv.run([{'c': t3}])
  if lg != [['sound', 'mi'], ['rest']]:
    bad.append(f'작은 재주 고친 뒤 큰 재주: {lg}')
  # 20장
  st, r = post(srv.port, '/api/run', {'program': [{'c': 'a:do'}] * 21})
  if st != 400 or r.get('error') != 'too many':
    bad.append(f'21장 실행 → {st} {r}')
  st, r = post(srv.port, '/api/run', {'program': [{'c': 'r:2', 'body': [{'c': 'a:do'}] * 19}]})
  if st != 200:
    bad.append(f'20장(반복 안 19장) → {st} {r}')
  srv.run([{'c': 'a:do'}])          # 앞 실행이 끝날 때까지
  time.sleep(0.5)
  srv.settle()
  st, r = srv.save_trick([{'c': 'a:do'}] * 21)
  if st != 400 or r.get('error') != 'too many':
    bad.append(f'21장 재주 → {st} {r}')
  # 300번: 반복 5 × 19장 = 95, 그걸 반복 5 → 475
  st, r = srv.save_trick([{'c': 'r:5', 'body': [{'c': 'a:do'}] * 19}], name='긴')
  tl = r.get('trick', {}).get('id')
  st, r = srv.save_trick([{'c': 'r:5', 'body': [{'c': tl}]}])
  if st != 400 or r.get('error') != 'too long':
    bad.append(f'475번 재주 → {st} {r}')
  st, r = post(srv.port, '/api/run', {'program': [{'c': 'r:5', 'body': [{'c': tl}]}]})
  if st != 400 or r.get('error') != 'too long':
    bad.append(f'475번 실행 → {st} {r}')
  # 지우기 → 그 재주를 부르는 줄은 bad card
  st, r = post(srv.port, '/api/tricks/delete', {'id': tl})
  st2, r2 = post(srv.port, '/api/run', {'program': [{'c': tl}]})
  if st != 200 or st2 != 400:
    bad.append(f'지운 재주: delete {st}, 실행 {st2} {r2}')
  # 없어진 카드(지운 내 동작) — 파이보
  if srv.device == 'pibo':
    st, r = srv.save_trick([{'c': 'mm:wave_me'}], name='내춤재주')
    tm = r.get('trick', {}).get('id')
    keep = open(srv.mm).read()
    with open(srv.mm, 'w') as f:
      json.dump({'내춤': {}}, f)
    os.utime(srv.mm, (time.time() + 5, time.time() + 5))
    st, r = post(srv.port, '/api/run', {'program': [{'c': tm}]})
    if st != 400 or r.get('error') != 'missing card':
      bad.append(f'없어진 내 동작 재주 실행 → {st} {r}')
    st, r = post(srv.port, '/api/export', {'program': [{'c': tm}]})
    if st >= 500:
      bad.append(f'없어진 내 동작 재주 [블록으로 보기] → {st} (400 기대) cards/blocks.py to_workspace: card_of(...) 가 None')
    st, r = srv.save_trick([{'c': tm}], name='x')
    if st >= 500:
      bad.append(f'없어진 카드 재주를 넣어 저장 → {st}')
    with open(srv.mm, 'w') as f:
      f.write(keep)
    os.utime(srv.mm, (time.time() + 10, time.time() + 10))
    post(srv.port, '/api/tricks/delete', {'id': tm})
  # 24개 한도
  n = len(get(srv.port, '/api/state')[1]['tricks'])
  for i in range(24 - n):
    st, r = srv.save_trick([{'c': 'a:do'}], name=f'채움{i}', icon='fa-moon')
    if st != 200:
      bad.append(f'{n + i + 1}번째 재주 저장 → {st} {r}')
      break
  st, r = srv.save_trick([{'c': 'a:do'}], name='넘침')
  if st != 400 or r.get('error') != 'too many tricks':
    bad.append(f'25번째 재주 → {st} {r}')
  # 고치기는 한도와 상관없이
  st, r = srv.save_trick([{'c': 'a:re'}], name='인사', tid=t1)
  if st != 200:
    bad.append(f'24개일 때 고치기 → {st} {r}')
  # 저장이 디스크에
  tj = json.load(open(os.path.join(srv.data, 'p', '1', 'tricks.json'), encoding='utf-8'))
  if len(tj['items']) != 24:
    bad.append(f'tricks.json {len(tj["items"])}개')
  bad_icon = srv.save_trick([{'c': 'a:do'}], tid=t1, icon='fa-skull')
  if bad_icon[0] != 400:
    bad.append(f'없는 아이콘 → {bad_icon[0]}')
  report(4, not bad, f'{srv.name}: 내 재주' + (' — ' + ' | '.join(bad[:8]) if bad else ''))


def clear_tricks(srv):
  for _ in range(5):
    ts = get(srv.port, '/api/state')[1]['tricks']
    if not ts:
      return
    for t in ts:
      post(srv.port, '/api/tricks/delete', {'id': t['id']})


# ── F5: 도전 ──────────────────────────────────────────────────────────────
def compress(want):
  """want 를 [반복 k {무늬}] 로 줄일 수 있으면 그 줄(카드 수가 가장 적게)"""
  best = [{'c': x} for x in want]
  for k in (2, 3, 5):
    if len(want) % k == 0:
      p = want[:len(want) // k]
      if p * k == want and 1 + len(p) < len(best):
        best = [{'c': f'r:{k}', 'body': [{'c': x} for x in p]}]
  return best


def build_open(srv, chk, tricks):
  """열린 도전의 조건(content.json check)을 채우는 줄"""
  prog = []
  ntr = max(chk.get('tricks_min', 0), 1 if chk.get('trick_in_repeat') else 0)
  ts = tricks[:ntr]
  if chk.get('trick_in_repeat'):
    prog.append({'c': 'r:2', 'body': [{'c': ts[0]}]})
    ts = ts[1:]
  prog += [{'c': t} for t in ts]
  if chk.get('if_has'):
    a, b = chk['if_has']
    prog.append({'c': a, 'body': [{'c': b or 'a:do'}]})
  for k, n in (chk.get('kinds') or {}).items():
    cs = [x for x, c in srv.C['cards'].items() if c['kind'] == k and not c.get('free')]
    prog += [{'c': cs[i % len(cs)]} for i in range(n)]
  for u in chk.get('uses') or []:
    if u == 'repeat' and not any(srv.C['cards'].get(n['c'], {}).get('kind') == 'repeat' for n in prog):
      prog.append({'c': 'r:5', 'body': [{'c': 'c:red'}, {'c': 'c:blue'}]})
  if chk.get('others_min'):
    prog.append({'c': 's:hello'})
  acts = sum(len(n.get('body') or []) * (srv.C['cards'][n['c']]['arg'] if n['c'].startswith('r:') else 1) or 1 for n in prog)
  if acts < chk.get('min_actions', 0):
    prog.append({'c': 'r:5', 'body': [{'c': 'c:red'}, {'c': 'c:blue'}]})
  if chk.get('distinct_kinds', 0) >= 2:
    prog.append({'c': 's:hello'})
  return prog


def check_challenges(srv):
  bad, n = [], 0
  clear_tricks(srv)
  tricks = []
  for i in range(3):
    st, r = srv.save_trick([{'c': 'a:do'}, {'c': 'c:red'}], name=f'도전재주{i}')
    tricks.append(r['trick']['id'])
  for ch in srv.C['challenges']:
    chk, cid = ch['check'], ch['id']
    n += 1
    if 'want' in chk:
      good = compress(chk['want'])
      worse = [{'c': x} for x in chk['want']]          # 덜 줄인 답
      wrong = [{'c': x} for x in reversed(chk['want'])] if chk['want'] != chk['want'][::-1] else [{'c': x} for x in chk['want'][:-1]]
    else:
      good, worse = build_open(srv, chk, tricks), None
      wrong = [{'c': 'a:do'}]
    res = {}
    for label, prog in (('good', good), ('worse', worse), ('wrong', wrong)):
      if prog is None:
        continue
      if ch['on'] == 'run':
        st, s, lg, r0 = srv.run(prog, challenge=cid)
        if st != 200 or s.get('error'):
          bad.append(f'{cid}/{label}: 실행 {st} {s.get("error") if isinstance(s, dict) else s}')
          continue
        res[label] = s.get('result')
        srv.settle()
      else:
        st, r = srv.save_trick(prog, name=f'{cid}{label}'[:8], challenge=cid)
        if st != 200:
          bad.append(f'{cid}/{label}: 저장 {st} {r}')
          continue
        res[label] = r.get('result')
        post(srv.port, '/api/tricks/delete', {'id': r['trick']['id']})
    g = res.get('good')
    if not g or not g.get('ok') or g.get('stars') != 3:
      bad.append(f'{cid}: 맞는 답 {json.dumps(good, ensure_ascii=False)} → {g}')
    if 'worse' in res:
      w = res['worse']
      par = chk.get('par', len(chk['want']))
      exp = 3 if len(chk['want']) <= par else 2 if len(chk['want']) <= par + 2 else 1
      if not w or not w.get('ok') or w.get('stars') != exp:
        bad.append(f'{cid}: 덜 줄인 답 → {w} (별 {exp} 기대)')
    x = res.get('wrong')
    if not x or x.get('ok') or x.get('stars') != 0 or not x.get('miss'):
      bad.append(f'{cid}: 틀린 답 → {x}')
    elif x.get('best') != 3:
      bad.append(f'{cid}: 틀린 뒤 best {x.get("best")} (3 남아야)')
    if ch['on'] == 'run' and 'want' in chk and x and x.get('trace') is None:
      bad.append(f'{cid}: 틀린 답에 trace 없음')
  st = get(srv.port, '/api/state')[1]
  stars = st['progress']['stars']
  for ch in srv.C['challenges']:
    if stars.get(ch['id']) != 3:
      bad.append(f'진도 별 {ch["id"]}={stars.get(ch["id"])}')
  pj = json.load(open(os.path.join(srv.data, 'p', '1', 'progress.json'), encoding='utf-8'))
  if pj['stars'] != stars:
    bad.append('progress.json ≠ state')
  rp = post(srv.port, '/api/report', {})[1]
  row = (rp.get('rows') or [{}])[0]
  for k in ('order', 'debug', 'repeat', 'reuse', 'event', 'condition'):
    if row.get('concepts', {}).get(k) != 'own':
      bad.append(f'도달 기록 {k}={row.get("concepts", {}).get(k)!r}')
  if sum(row.get('stars', {}).values()) != 3 * len(srv.C['challenges']):
    bad.append(f'기록 별 합 {sum(row.get("stars", {}).values())}')
  report(5, not bad, f'{srv.name}: 도전 {n}개 × 맞음/덜 줄임/틀림' + (' — ' + ' | '.join(bad[:8]) if bad else ''))
  return res


# ── F6: 블록으로 보기 ─────────────────────────────────────────────────────
def export_programs(srv):
  """카드 종류를 다 쓰는 줄 몇 개(한 줄 20장 이하) + 재주(재주 안의 재주)"""
  clear_tricks(srv)
  C = srv.C['cards']
  st, r = srv.save_trick([{'c': 'c:green'}, {'c': 'a:re'}], name='작은재주', icon='fa-heart')
  ta = r['trick']['id']
  st, r = srv.save_trick([{'c': ta}, {'c': 's:yay'}, {'c': 'r:2', 'body': [{'c': 'a:ding'}]}], name='큰재주', icon='fa-star')
  tb = r['trick']['id']
  plain = [k for k, c in C.items() if c['kind'] not in ('repeat', 'if', 'sense')]
  sense = [k for k, c in C.items() if c['kind'] == 'sense']
  ifs = [k for k, c in C.items() if c['kind'] == 'if']
  rep = [k for k, c in C.items() if c['kind'] == 'repeat']
  progs, cur = [], []
  for k in plain:
    cur.append(node_for(srv, k))
    if len(cur) == 18:
      progs.append(cur)
      cur = []
  if srv.device == 'pibo':
    cur += [{'c': 'mm:내춤'}]
  cur += [{'c': x} for x in sense]
  progs.append(cur)
  p = [{'c': x, 'body': [{'c': 'a:do'}] + ([node_for(srv, 's:mine')] if i == 0 else [])} for i, x in enumerate(ifs)]
  p += [{'c': x, 'body': [{'c': 'c:red'}, {'c': tb}]} for x in rep]
  p += [{'c': tb}, {'c': ta}]
  progs.append(p)
  progs.append([{'c': 'r:2', 'body': []}, {'c': ifs[0], 'body': []}])      # 빈 반복·만약
  return progs, {ta: '작은재주', tb: '큰재주'}


def walk_blocks(b, out):
  if isinstance(b, dict):
    if isinstance(b.get('type'), str) and 'id' in b:
      out.append(b)
    for v in b.values():
      walk_blocks(v, out)
  elif isinstance(b, list):
    for v in b:
      walk_blocks(v, out)


def chain(b):
  out = []
  while b:
    out.append(b)
    b = (b.get('next') or {}).get('block')
  return out


def expected_blocks(srv, node, voice, lang='ko'):
  """카드 한 장 → 기대하는 블록(type, 확인 함수) 목록"""
  C = srv.C['cards']
  cid = node['c']
  if cid.startswith('mm:'):
    return [('motion_set_mymotion', lambda b: b['inputs']['name']['shadow']['fields']['TEXT'] == cid[3:])]
  if cid.startswith('t:'):
    return [('procedures_callnoreturn', None)]
  c = C[cid]
  k, a = c['kind'], c['arg']
  pics = ('smile', 'heart', 'star', 'surprise', 'sad', 'sleep')
  if k in ('motion', 'move'):
    return [('motion_set_motion', lambda b: b['inputs']['name']['shadow']['fields']['TEXT'] == a)]
  if k == 'colour':
    hx = '#%02x%02x%02x' % tuple(a)
    if srv.device == 'pibrain':
      return [('device_pibrain_led_colour_on', lambda b: b['inputs']['color']['shadow']['fields']['COLOUR'] == hx)]
    return [('device_eye_colour_on', lambda b: b['inputs']['left']['shadow']['fields']['COLOUR'] == hx == b['inputs']['right']['shadow']['fields']['COLOUR'])]
  if k == 'say':
    text = node['v'] if c.get('free') else srv.C['phrases'][a][lang]
    return [('speech_tts_play', lambda b: b['fields']['voice'] == voice and b['inputs']['text']['shadow']['fields']['TEXT'] == text)]
  if k == 'sound':
    return [('audio_play', lambda b: b['inputs']['filename']['shadow']['fields']['TEXT'] == f'kids_{a}' and b['fields']['dir'] == '/home/pi/code/'),
            ('utils_sleep', None)]
  if k == 'wait':
    return [('utils_sleep', lambda b: b['inputs']['time']['shadow']['fields']['NUM'] == a)]
  if k == 'screen':
    if a in pics:
      return [('ez_picture', lambda b: b['fields'] == {'TO': 'robot', 'P': a})]
    if a == 'text':
      return [('ez_text', lambda b: b['inputs']['TEXT']['shadow']['fields']['TEXT'] == node['v'])]
    return [('ez_clear', None)]
  if k == 'photo':
    return [('vision_imshow_to_ide', lambda b: b['inputs']['img']['block']['type'] == 'vision_read')]
  if k == 'sense':
    ty = {'touch': 'device_get_touch', 'pir': 'device_get_pir'}.get(a, 'device_pibrain_button')
    return [('controls_whileUntil', lambda b: b['fields']['MODE'] == 'UNTIL' and b['inputs']['BOOL']['block']['inputs']['A']['block']['type'] == ty)]
  if k == 'repeat':
    return [('controls_repeat_ext', lambda b: b['inputs']['TIMES']['shadow']['fields']['NUM'] == a)]
  if k == 'if':
    ty = {'touch': 'device_get_touch', 'pir': 'device_get_pir'}.get(a, 'device_pibrain_button')
    return [('controls_if', lambda b: b['inputs']['IF0']['block']['inputs']['A']['block']['type'] == ty)]
  return [('?', None)]


def check_export(srv):
  bad, files = [], []
  voice = get(srv.port, '/api/state')[1]['settings']['voice']
  progs, names = export_programs(srv)
  tricks = {t['id']: t for t in get(srv.port, '/api/state')[1]['tricks']}
  for pi, prog in enumerate(progs):
    time.sleep(1.05)                  # 파일 이름이 초 단위라(아래 F6 확인) — 앞 파일이 덮어써지지 않게
    st, r = post(srv.port, '/api/export', {'program': prog, 'lang': 'ko'})
    if st != 200:
      bad.append(f'줄{pi}: export {st} {r}')
      continue
    ws = json.load(open(r['path'], encoding='utf-8'))
    files.append((r['path'], prog))
    voice = get(srv.port, '/api/state')[1]['settings']['voice']   # 기본 목소리 파일(/home/pi/.pibo_voice)이 바뀌면 따라간다 — 내보낸 그때 것과 견준다
    top = ws['blocks']['blocks']
    if top[0]['type'] != 'flag_event':
      bad.append(f'줄{pi}: 첫 블록 {top[0]["type"]}')
    defs = {b['fields']['NAME']: b for b in top[1:] if b['type'] == 'procedures_defnoreturn'}

    def cmp(nodes, blks, where):
      exp = []
      for nd in nodes:
        for e in expected_blocks(srv, nd, voice):
          exp.append((nd, e))
      if [e[1][0] for e in exp] != [b['type'] for b in blks]:
        bad.append(f'{where}: 블록 {[b["type"] for b in blks]} ≠ {[e[1][0] for e in exp]}')
        return
      for (nd, (ty, fn)), b in zip(exp, blks):
        try:
          if fn and not fn(b):
            bad.append(f'{where}: {nd["c"]} → {json.dumps(b, ensure_ascii=False)[:200]}')
        except (KeyError, TypeError) as ex:
          bad.append(f'{where}: {nd["c"]} 모양 {ex!r}')
        if ty in ('controls_repeat_ext', 'controls_if'):
          inner = (b['inputs'].get('DO' if ty == 'controls_repeat_ext' else 'DO0') or {}).get('block')
          cmp(nd.get('body') or [], chain(inner), where + '/' + nd['c'])
        if ty == 'procedures_callnoreturn':
          nm = tricks[nd['c']]['name']
          if b['extraState']['name'] != nm:
            bad.append(f'{where}: 함수 부르기 이름 {b["extraState"]}')
          if nm not in defs:
            bad.append(f'{where}: 함수 정의 없음 {nm}')
    first_blk = (top[0].get('next') or {}).get('block')
    cmp(prog, chain(first_blk), f'줄{pi}')
    for nm, d in defs.items():
      tid = next(k for k, t in tricks.items() if t['name'] == nm)
      cmp(tricks[tid]['program'], chain((d.get('inputs', {}).get('STACK') or {}).get('block')), f'줄{pi}/함수 {nm}')
    used = set()

    def uses(nodes):
      for nd in nodes:
        if nd['c'].startswith('t:') and nd['c'] not in used:
          used.add(nd['c'])
          uses(tricks[nd['c']]['program'])
        uses(nd.get('body') or [])
    uses(prog)
    if set(defs) != {tricks[t]['name'] for t in used}:
      bad.append(f'줄{pi}: 함수 정의 {sorted(defs)} ≠ 쓰인 재주 {sorted(tricks[t]["name"] for t in used)}')
    # 소리 파일 복사
    snd = set()

    def sounds(nodes):
      for nd in nodes:
        c = srv.C['cards'].get(nd['c'])
        if c and c['kind'] == 'sound':
          snd.add(c['arg'])
        if nd['c'].startswith('t:'):
          sounds(tricks[nd['c']]['program'])
        sounds(nd.get('body') or [])
    sounds(prog)
    for a in snd:
      f = os.path.join(srv.code, f'kids_{a}.wav')
      src = os.path.join(srv.repo, 'kids', 'sounds', a + '.wav')
      if not os.path.isfile(f) or open(f, 'rb').read() != open(src, 'rb').read():
        bad.append(f'줄{pi}: 소리 파일 {f} 없음/다름')
  # 같은 초에 두 번 내보내면?
  time.sleep(1.05)
  st1, r1 = post(srv.port, '/api/export', {'program': [{'c': 'a:do'}]})
  st2, r2 = post(srv.port, '/api/export', {'program': [{'c': 'a:re'}]})
  if st1 == st2 == 200 and r1['name'] == r2['name']:
    bad.append(f'1초 안에 두 번 내보내면 같은 파일 이름 {r1["name"]} — 앞 것이 덮어써진다 (cards/run_cards.py api_export: time.strftime 초 단위)')
  report(6, not bad, f'{srv.name}: [블록으로 보기] {len(files)}개 파일' + (' — ' + ' | '.join(bad[:8]) if bad else ''))
  return files


# ── F8: 내보낸 파이썬을 가짜 openpibo 로 ─────────────────────────────────
FAKE_OPENPIBO = r'''
import os, json
LOG = []
def _log(*a):
  LOG.append(list(a))
class Motion:
  def set_motion(self, name, cycle=1, path=None): _log('motion', name)
  def set_mymotion(self, name, cycle=1): _log('mymotion', name)
class Device:
  def eye_on_s(self, colors, intv=0): _log('colour', [int(colors[0][i:i+2], 16) for i in (1, 3, 5)], colors[1])
  def led_on_s(self, c): _log('colour', [int(c[i:i+2], 16) for i in (1, 3, 5)])
  def get_touch(self): _log('sense', 'touch'); return 'touch'
  def get_pir(self): _log('sense', 'pir'); return 'person'
  def get_button(self, n=None): _log('sense', 'b%s' % n); return 'on'
  def send_cmd(self, *a): pass
DeviceByPiBrain = Device
class Audio:
  def play(self, filename, volume=80, background=True):
    if not os.path.isfile(filename): raise FileNotFoundError(filename)
    if filename.endswith('tmp.mp3'): return
    _log('sound', os.path.basename(filename)[5:-4])
  def stop(self): pass
class SpeechOnDevice:
  def tts(self, text, filename, voice='f1', lang='na'):
    open(filename, 'w').close(); _log('say', text, voice)
class Oled:
  width, height = 128, 64
  def __init__(self, *a, **k): pass
  def draw_image(self, f):
    if not os.path.isfile(f): raise FileNotFoundError(f)
    from PIL import Image
    im = Image.open(f)
    _log('screen_card', os.path.basename(f).split('_')[0], '', list(im.size))
  def show(self): pass
  def clear(self, *a, **k): _log('screen_card', 'clear', '')
  def set_font(self, *a, **k): pass
  def draw_text(self, pos, text): _log('screen_card', 'text', text)
OledByPiBrain = Oled
class Camera:
  def read(self): _log('photo'); return 'IMG'
  def imshow_to_ide(self, img, scale=1.0): pass
'''


def make_fake_lib(root):
  pkg = os.path.join(root, 'openpibo')
  os.makedirs(pkg, exist_ok=True)
  with open(os.path.join(pkg, '_fake.py'), 'w') as f:
    f.write(FAKE_OPENPIBO)
  open(os.path.join(pkg, '__init__.py'), 'w').close()
  for mod, names in (('motion', 'Motion'), ('device', 'Device, DeviceByPiBrain'), ('audio', 'Audio'),
                     ('speech', 'SpeechOnDevice'), ('oled', 'Oled, OledByPiBrain'), ('vision_camera', 'Camera')):
    with open(os.path.join(pkg, mod + '.py'), 'w') as f:
      f.write(f'from openpibo._fake import {names}\n')


def run_python(srv, code, py_file, home):
  """생성된 파이썬의 /home/pi 경로를 리포·임시 폴더로 바꿔 가짜 openpibo 로 실행 → 로그"""
  code = code.replace('/home/pi/openpibo-os', srv.repo).replace("'/home/pi/code/'", repr(srv.code + '/'))
  code = code.replace('/home/pi/tmp.mp3', os.path.join(home, 'tmp.mp3'))
  runner = ('import sys, json, time\ntime.sleep = lambda *a: None\nsys.path.insert(0, %r)\n' % home +
            'from openpibo import _fake\n' + 'exec(compile(open(%r, encoding="utf-8").read(), "gen", "exec"), {"__name__": "__main__"})\n' % py_file +
            'print("@@LOG" + json.dumps(_fake.LOG, ensure_ascii=False))\n')
  with open(py_file, 'w', encoding='utf-8') as f:
    f.write(code)
  r = subprocess.run([PY, '-c', runner], capture_output=True, text=True, timeout=60)
  m = re.search(r'@@LOG(.*)', r.stdout)
  return (json.loads(m.group(1)) if m else None), r.stderr[-600:]


# ── 브라우저 ──────────────────────────────────────────────────────────────
def node_helper(*args, timeout=600):
  r = subprocess.run(['node', os.path.join(HERE, 'cards_check.js')] + list(args), capture_output=True, text=True, timeout=timeout,
                     cwd=PIBO)
  m = re.search(r'@@RESULT(.*)', r.stdout)
  if not m:
    return None, (r.stdout[-800:] + r.stderr[-800:])
  return json.loads(m.group(1)), r.stderr[-400:]


def lan_ip():
  sys.path.insert(0, os.path.join(PIBO, 'design'))
  import preview
  return preview.lan_ip()


def ide_server(repo):
  """IDE 정적 파일(코딩 /ide · ko2en.js · 글꼴) — 미리보기와 같은 방식, 포트만 19000 대"""
  sys.path.insert(0, os.path.join(PIBO, 'design'))
  import preview
  port = free_port()
  srv = preview.static_server(os.path.join(repo, 'ide'), None, port, port,
                              routes={'/ide': 'templates/index.html', '/index.html': 'templates/index.html'},
                              json_routes={'/ez_lists': lambda: {'music': [], 'mymotion': []}, '/examples_list': lambda: {'files': []},
                                           '/ui_voice': lambda: {'voice': 'f1'}, '/ui_volume': lambda: {'volume': 80}})
  return port, srv


def check_blockly(srv, ide_port, files, host):
  """F7·F8 — 내보낸 파일을 IDE 에 열어 파이썬을 만들고, 컴파일·가짜 실행"""
  bad7, bad8 = [], []
  out, err = node_helper('blockly', f'http://{host}:{ide_port}/ide', json.dumps([f for f, _ in files]))
  if out is None:
    report(7, False, f'{srv.name}: 브라우저 도우미 실패 {err}')
    report(8, 'SKIP', f'{srv.name}: F7 실패')
    return
  home = os.path.join(TMP, srv.name, 'pyhome')
  make_fake_lib(home)
  tricks = {t['id']: t for t in get(srv.port, '/api/state')[1]['tricks']}
  voice = get(srv.port, '/api/state')[1]['settings']['voice']
  for (path, prog), r in zip(files, out['files']):
    nm = os.path.basename(path)
    if r.get('pageerror'):
      bad7.append(f'{nm}: pageerror {r["pageerror"]}')
    if r['unknown'] or r['err'] or r['warn'] or not r['code'] or r['k'] == 0:
      bad7.append(f'{nm}: 없는 블록 {r["unknown"]} 오류 {r["err"]!r} 경고 {r["warn"]} 블록 {r["k"]}')
      continue
    if r.get('disabled'):
      bad7.append(f'{nm}: 꺼진(disabled) 블록 {r["disabled"]}')
    pyf = path[:-5] + '.py'
    with open(pyf, 'w', encoding='utf-8') as f:
      f.write(r['code'])
    try:
      py_compile.compile(pyf, doraise=True)
    except py_compile.PyCompileError as ex:
      bad7.append(f'{nm}: py_compile {str(ex)[:200]}')
      continue
    # 쓰는 파일이 리포·코드 폴더에 있는지
    for m in re.finditer(r"'(/home/pi/[^']+)'", r['code']):
      p = m.group(1)
      real = p.replace('/home/pi/openpibo-os', srv.repo).replace('/home/pi/code', srv.code)
      if p.startswith('/home/pi/openpibo-os') or p.startswith('/home/pi/code/') and not p.endswith('/'):
        if not os.path.exists(real):
          bad8.append(f'{nm}: 코드가 쓰는 파일 없음 {p}')
    # 가짜 실행 — 앱의 로그와 견준다
    log, e = run_python(srv, r['code'], os.path.join(home, nm[:-5] + '_run.py'), home)
    if log is None:
      bad8.append(f'{nm}: 실행 오류 {e}')
      continue
    want = flatten(srv, prog, tricks, voice)
    got = norm_py_log(log)
    if got != want:
      bad8.append(f'{nm}: 파이썬이 시키는 일 ≠ 앱 — 파이썬 {got[:12]} … / 앱 {want[:12]} …')
    # 그림 크기
    for x in log:
      if x[0] == 'screen_card' and len(x) == 4:
        exp = [240, 320] if srv.device == 'pibrain' else [128, 64]
        if x[3] != exp:
          bad8.append(f'{nm}: 그림 {x[1]} 크기 {x[3]} ≠ {exp}')
  report(7, not bad7, f'{srv.name}: IDE 에 {len(files)}개 열기·코드·컴파일' + (' — ' + ' | '.join(bad7[:6]) if bad7 else ''))
  report(8, not bad8, f'{srv.name}: 내보낸 파이썬 가짜 실행 = 앱' + (' — ' + ' | '.join(bad8[:6]) if bad8 else ''))


def norm_py_log(log):
  out = []
  for i, x in enumerate(log):
    if x[:2] == ['screen_card', 'clear'] and i + 1 < len(log) and log[i + 1][:2] == ['screen_card', 'text']:
      continue                                  # [글자 보여주기] 는 지우고 쓴다 — 앱은 한 번
    if x[0] == 'colour':
      out.append(['colour', x[1]])
    elif x[0] == 'screen_card' and len(x) == 4:
      out.append(x[:3])
    elif x[0] == 'say':
      out.append(['say', x[1], x[2]])
    else:
      out.append(x)
  return out


def flatten(srv, prog, tricks, voice):
  """앱이 하는 일을 펼친 순서(만약은 '일어남' — 가짜 센서가 늘 참이라). 말은 목소리까지"""
  out = []
  for nd in prog:
    cid = nd['c']
    if cid.startswith('t:'):
      out += flatten(srv, tricks[cid]['program'], tricks, voice)
      continue
    if cid.startswith('mm:'):
      out.append(['mymotion', cid[3:]])
      continue
    c = srv.C['cards'][cid]
    if c['kind'] == 'repeat':
      for _ in range(c['arg']):
        out += flatten(srv, nd.get('body') or [], tricks, voice)
    elif c['kind'] == 'if':
      out.append(['sense', c['arg']])
      out += flatten(srv, nd.get('body') or [], tricks, voice)
    else:
      e = expect(srv, cid, nd.get('v'))
      if c['kind'] == 'say':
        e = [['say', e[0][1], voice]]
      out += e
  return out


def check_ui(srv, ide_port, host):
  out, err = node_helper('ui', f'http://{host}:{srv.port}/?ide={ide_port}', f'http://127.0.0.1:{srv.port}', srv.device)
  if out is None:
    report(12, False, f'{srv.name}: 화면 도우미 실패 {err}')
    report(13, 'SKIP', f'{srv.name}')
    return
  report(12, not out['bad'], f'{srv.name}: 화면 {out["steps"]}단계' + (' — ' + ' | '.join(out['bad'][:8]) if out['bad'] else ''))
  report(13, not out['keys_bad'], f'{srv.name}: 문구 키 {out["keys_n"]}개' + (' — ' + ', '.join(out['keys_bad'][:10]) if out['keys_bad'] else ''))
  if out.get('info'):
    print('   (정보) ' + ' | '.join(out['info'][:6]))


# ── F9·F10 ────────────────────────────────────────────────────────────────
def check_other(srv):
  bad = []
  # /api/say — guide·도전, 문장에 { } 가 남지 않음
  for g in ('welcome', 'great', 'again', 'learned'):
    for lang in ('ko', 'en'):
      n0 = len(srv.log())
      st, r = post(srv.port, '/api/say', {'guide': g, 'lang': lang})
      srv.settle(0.2)
      lg = srv.log()[n0:]
      if st != 200 or not lg or lg[-1][0] != 'say' or '{' in lg[-1][1] or (lang == 'en' and re.search('[가-힣]', lg[-1][1])):
        bad.append(f'/api/say {g}/{lang}: {st} {lg}')
  ch = srv.C['challenges'][0]
  n0 = len(srv.log())
  st, r = post(srv.port, '/api/say', {'challenge': ch['id'], 'lang': 'en'})
  srv.settle(0.2)
  lg = srv.log()[n0:]
  if st != 200 or lg != [['say', ch['en']]]:
    bad.append(f'/api/say 도전: {st} {lg} (기대 {ch["en"]!r})')
  # voice/prep
  st, r = post(srv.port, '/api/voice/prep', {'text': ' 안녕 '})
  if st != 200 or not r.get('ok'):
    bad.append(f'/api/voice/prep {st} {r}')
  # screen/home
  n0 = len(srv.log())
  st, r = post(srv.port, '/api/screen/home')
  if st != 200 or not r.get('ok') or srv.log()[n0:] != [['network']]:
    bad.append(f'/api/screen/home {st} {r} {srv.log()[n0:]}')
  sense = first(srv, 'sense')
  hit = {}

  def during(s):
    hit['home'] = post(srv.port, '/api/screen/home')
    hit['reset'] = post(srv.port, '/api/reset', {'what': 'all'})
    post(srv.port, '/api/stop')
  srv.run([{'c': sense}], on_wait=during)
  if hit.get('home', (0, {}))[1].get('ok') is not False:
    bad.append(f'실행 중 /api/screen/home → {hit.get("home")} (ok:false 기대)')
  if hit.get('reset', (0,))[0] != 409:
    bad.append(f'실행 중 /api/reset → {hit.get("reset")} (409 기대)')
  # settings — 목소리 저장·되읽기, 모르는 칸은 버림
  st, r = post(srv.port, '/api/settings', {'settings': {'voice': 'm3', 'pin': '1234', 'volume': 5, 'lesson': 9}})
  sj = json.load(open(os.path.join(srv.data, 'settings.json')))
  if st != 200 or r['settings'] != {'voice': 'm3'} or sj != {'voice': 'm3', 'voice_set': True}:
    bad.append(f'/api/settings: {st} {r} settings.json={sj}')
  st, r = post(srv.port, '/api/settings', {'settings': {'voice': 'zz'}})
  if st != 200 or r['settings']['voice'] != 'm3':
    bad.append(f'/api/settings 없는 목소리: {r}')
  if get(srv.port, '/api/state')[1]['settings'] != {'voice': 'm3'}:
    bad.append('state.settings ≠ m3')
  # 내보낸 말하기 블록의 목소리
  st, r = post(srv.port, '/api/export', {'program': [{'c': 's:hello'}]})
  if st == 200:
    ws = json.load(open(r['path'], encoding='utf-8'))
    bl = []
    walk_blocks(ws, bl)
    v = [b['fields']['voice'] for b in bl if b['type'] == 'speech_tts_play']
    if v != ['m3']:
      bad.append(f'설정 목소리 m3 인데 내보낸 블록 목소리 {v}')
  # report
  st, r = post(srv.port, '/api/report', {})
  if st != 200 or len(r.get('rows', [])) != 1 or r['rows'][0]['id'] != '1':
    bad.append(f'/api/report {st} {r}')
  # photo
  st, s, lg, _ = srv.run([{'c': 'p:photo'}])
  name1 = s.get('photo')
  st, s, lg, _ = srv.run([{'c': 'p:photo'}])
  name2 = s.get('photo')
  if not name1 or name1 == name2 or get(srv.port, '/api/photo/' + name1)[0] != 404 or \
     http(srv.port, 'GET', '/api/photo/' + (name2 or 'x'), raw=True)[0] != 200:
    bad.append(f'/api/photo: {name1} {name2}')
  # content · state
  st, c = get(srv.port, '/api/content')
  for k in ('device', 'robot', 'cards', 'phrases', 'guides', 'concepts', 'lessons', 'challenges', 'trick_icons', 'max_cards', 'max_tricks', 'mymotions'):
    if k not in c:
      bad.append(f'/api/content 에 {k} 없음')
  if c.get('device') != srv.device:
    bad.append(f'/api/content device {c.get("device")}')
  st, s = get(srv.port, '/api/state')
  for k in ('device', 'settings', 'profile', 'progress', 'tricks', 'running', 'tts'):
    if k not in s:
      bad.append(f'/api/state 에 {k} 없음')
  st, b, h = http(srv.port, 'GET', '/', raw=True)
  if st != 200 or b'cards.js' not in b:
    bad.append(f'GET / {st}')
  # 다시 띄워도 설정·재주·진도가 남는다
  ntr = len(s['tricks'])
  stars = s['progress']['stars']
  srv.stop()
  srv2 = Server(srv.repo, srv.device, srv.name + '_re', data=srv.data, code=srv.code, mymotion=srv.mm)
  s2 = get(srv2.port, '/api/state')[1]
  if s2['settings'] != {'voice': 'm3'} or len(s2['tricks']) != ntr or s2['progress']['stars'] != stars:
    bad.append(f'다시 띄운 뒤: voice={s2["settings"]} 재주 {len(s2["tricks"])}/{ntr} 별 같음={s2["progress"]["stars"] == stars}')
  # reset — p/1 을 지우고 새로
  st, r = post(srv2.port, '/api/reset', {'what': 'all'})
  s3 = get(srv2.port, '/api/state')[1]
  if st != 200 or s3['tricks'] or s3['progress']['stars'] or s3['profile']['id'] != '1':
    bad.append(f'/api/reset: {st} {r} 재주 {len(s3["tricks"])} 별 {s3["progress"]["stars"]}')
  if os.path.exists(os.path.join(srv.data, 'p', '1', 'tricks.json')):
    bad.append('reset 뒤 p/1/tricks.json 남음')
  if s3['settings'] != {'voice': 'm3'}:
    bad.append(f'reset 이 목소리 설정까지 지움? {s3["settings"]}')
  st, r = post(srv2.port, '/api/reset', {'what': 'profile', 'id': '1'})
  if st != 200 or get(srv2.port, '/api/state')[1]['profile']['id'] != '1':
    bad.append(f'/api/reset profile 1 → {st} {r}')
  report(9, not bad, f'{srv.name}: 그 밖의 API' + (' — ' + ' | '.join(bad[:8]) if bad else ''))
  return srv2


def check_bad_input(srv):
  bad = []
  cases = [
    ('POST', '/api/run', {'program': 'x'}),
    ('POST', '/api/run', {'program': [{'c': ['a']}]}),
    ('POST', '/api/run', {'program': [{'c': {'x': 1}}]}),
    ('POST', '/api/run', {'program': [{'c': 5}]}),
    ('POST', '/api/run', {'program': ['a:do']}),
    ('POST', '/api/run', {'program': [{'c': 'r:2', 'body': 'x'}]}),
    ('POST', '/api/run', {'program': [{'c': 'r:2', 'body': ['x']}]}),
    ('POST', '/api/run', {'program': [{'c': 'r:2', 'body': [{'c': 'r:2'}]}]}),
    ('POST', '/api/run', {'program': [{'c': 'a:do', 'body': [{'c': 'a:do'}]}]}),
    ('POST', '/api/run', {'program': [{'c': 's:mine'}]}),
    ('POST', '/api/run', {'program': [{'c': 's:mine', 'v': 'x' * 21}]}),
    ('POST', '/api/run', {'program': [{'c': 's:mine', 'v': 'a\nb'}]}),
    ('POST', '/api/run', {'program': [{'c': 's:mine', 'v': 5}]}),
    ('POST', '/api/run', {'program': [{'c': 'd:text', 'v': '   '}]}),
    ('POST', '/api/run', {'program': [{'c': 'a:do'}], 'challenge': 'nope'}),
    ('POST', '/api/run', {'program': [{'c': 'a:do'}], 'challenge': ['x']}),
    ('POST', '/api/run', {'program': [{'c': 't:999'}]}),
    ('POST', '/api/run', {'program': [{'c': 'mm:없음'}]}),
    ('POST', '/api/run', []),
    ('POST', '/api/run', b'not json'),
    ('POST', '/api/tricks/save', {'program': [], 'icon': 'fa-star'}),
    ('POST', '/api/tricks/save', {'program': [{'c': 'a:do'}], 'icon': 'nope'}),
    ('POST', '/api/tricks/save', {'program': [{'c': 'a:do'}], 'icon': ['fa-star']}),
    ('POST', '/api/tricks/save', {'program': [{'c': 'a:do'}], 'icon': 'fa-star', 'id': 't:999'}),
    ('POST', '/api/tricks/save', {'program': [{'c': 'a:do'}], 'icon': 'fa-star', 'id': ['t:1']}),
    ('POST', '/api/tricks/save', {'program': [{'c': ['x']}], 'icon': 'fa-star'}),
    ('POST', '/api/tricks/save', {'program': [{'c': 'a:do'}], 'icon': 'fa-star', 'challenge': 'nope'}),
    ('POST', '/api/tricks/delete', {'id': 't:999'}),
    ('POST', '/api/tricks/delete', {'id': ['t:1']}),
    ('POST', '/api/tricks/delete', {}),
    ('POST', '/api/say', {}),
    ('POST', '/api/say', {'guide': 'nope'}),
    ('POST', '/api/say', {'guide': ['welcome']}),
    ('POST', '/api/say', {'challenge': 'nope'}),
    ('POST', '/api/say', {'challenge': ['x']}),
    ('POST', '/api/voice/prep', {'text': 5}),
    ('POST', '/api/voice/prep', {'text': 'x' * 21}),
    ('POST', '/api/voice/prep', {}),
    ('POST', '/api/settings', {'settings': 'x'}),
    ('POST', '/api/settings', {'settings': ['m1']}),
    ('POST', '/api/settings', {'settings': {'voice': ['m1']}}),
    ('POST', '/api/reset', {'what': 'profile', 'id': '9'}),
    ('POST', '/api/reset', {'what': 'profile', 'id': ['1']}),
    ('POST', '/api/reset', {'what': 'nope'}),
    ('POST', '/api/export', {'program': 'x'}),
    ('POST', '/api/export', {'program': []}),
    ('POST', '/api/export', {'program': [{'c': ['x']}]}),
    ('GET', '/api/photo/nope', None),
    ('GET', '/api/photo/..%2F..%2Fetc%2Fpasswd', None),
    ('POST', '/api/fake/input', {}),
  ]
  for method, path, body in cases:
    try:
      st, r, _ = http(srv.port, method, path, body)
    except Exception as ex:  # noqa: BLE001
      bad.append(f'{method} {path} {json.dumps(body, ensure_ascii=False) if not isinstance(body, bytes) else body} → 예외 {ex!r}')
      continue
    ok200 = path in ('/api/settings', '/api/fake/input') or (path == '/api/tricks/save' and isinstance(body, dict) and body.get('challenge') == 'nope')
    if st >= 500 or (st == 200 and not ok200):   # 저장은 모르는 도전이면 도전만 건너뛰고 저장한다(실행은 400) — 허용
      bad.append(f'{path} {json.dumps(body, ensure_ascii=False) if not isinstance(body, bytes) else body} → {st}')
  st, s = get(srv.port, '/api/state')
  if st != 200:
    bad.append('잘못된 입력 뒤 서버가 죽음')
  report(10, not bad, f'{srv.name}: 잘못된 입력 {len(cases)}가지' + (' — ' + ' | '.join(bad[:12]) if bad else ''))


# ── F11: 내용 파일 ────────────────────────────────────────────────────────
def check_content(repo, label):
  bad = []
  c = json.load(open(os.path.join(repo, 'cards', 'content.json'), encoding='utf-8'))
  sys.path.insert(0, os.path.join(repo, 'kids'))
  import importlib
  try:
    sys.modules.pop('screen', None)
    screen = importlib.import_module('screen')     # kids/ 밖의 것(play/face.py 등)을 불러오면 카드 코딩에선 실패한다(261215 버그)
  except Exception as ex:  # noqa: BLE001
    sys.path.remove(os.path.join(repo, 'kids'))
    report(11, False, f'{label}: kids/screen.py 를 kids/ 만으로 못 불러옴 — {ex!r}')
    return
  for dev, names in ROBOTS.items():
    for lang in ('ko', 'en'):
      for sect in ('phrases', 'guides'):
        for k, v in c[sect].items():
          try:
            t = v[lang].format(**names[lang])
          except (KeyError, IndexError, ValueError) as ex:
            bad.append(f'{sect}.{k}.{lang}: {ex!r}')
            continue
          if '{' in t or '}' in t:
            bad.append(f'{sect}.{k}.{lang}: 괄호 남음')
      for ch in c['challenges']:
        try:
          ch[lang].format(**names[lang])
        except (KeyError, IndexError, ValueError) as ex:
          bad.append(f'도전 {ch["id"]}.{lang}: {ex!r}')
  for k, v in c['cards'].items():
    if not v.get('ko') or not v.get('en'):
      if not (k.startswith('t:') or k.startswith('mm:')):
        bad.append(f'카드 {k} 이름 ko/en 빠짐')
    if v['kind'] == 'sound' and not os.path.isfile(os.path.join(repo, 'kids', 'sounds', v['arg'] + '.wav')):
      bad.append(f'{k}: 소리 파일 kids/sounds/{v["arg"]}.wav 없음')
    if v['kind'] == 'say' and not v.get('free') and v['arg'] not in c['phrases']:
      bad.append(f'{k}: 말 {v["arg"]} 없음')
    if v['kind'] == 'screen':
      if v['arg'] not in screen.KINDS:
        bad.append(f'{k}: screen.KINDS 에 {v["arg"]} 없음')
      if v['arg'] not in ('text', 'clear'):
        for sz in ('128x64', '240x320'):
          if not os.path.isfile(os.path.join(repo, 'ide', 'static', 'ez', f'{v["arg"]}_{sz}.png')):
            bad.append(f'{k}: ide/static/ez/{v["arg"]}_{sz}.png 없음')
      for w, h, col in ((128, 64, False), (240, 320, True)):
        try:
          im = screen.draw(v['arg'], w, h, col, '안녕하세요 반가워요 친구')
          if im.size != (w, h):
            bad.append(f'{k}: 그림 크기 {im.size}')
        except Exception as ex:  # noqa: BLE001
          bad.append(f'{k}: screen.draw {ex!r}')
    if v['kind'] == 'colour' and not (isinstance(v['arg'], list) and len(v['arg']) == 3 and v.get('hex')):
      bad.append(f'{k}: 색 값')
  for sname in ('shutter', 'tada', 'oops'):
    if not os.path.isfile(os.path.join(repo, 'kids', 'sounds', sname + '.wav')):
      bad.append(f'kids/sounds/{sname}.wav 없음(사진·도전 결과가 쓴다)')
  # 동작 이름(motion_db) — 있으면
  db = None
  for cand in [os.environ.get('MOTION_DB', '')] + [os.path.join(p, 'openpibo_models', 'models', 'motion_db.json') for p in sys.path] + \
              [os.path.join(os.path.dirname(PY), '..', '..', 'om', 'openpibo_models', 'models', 'motion_db.json')]:
    if cand and os.path.isfile(cand):
      db = json.load(open(cand))
      break
  if db is not None:
    for k, v in c['cards'].items():
      if v['kind'] in ('motion', 'move') and v['arg'] not in db:
        bad.append(f'{k}: 동작 {v["arg"]} 이 motion_db 에 없음')
    if 'stop' not in db:
      bad.append('motion_db 에 stop 없음(rest)')
  sys.path.remove(os.path.join(repo, 'kids'))
  report(11, not bad, f'{label}: 내용 파일' + ('' if db is not None else ' (motion_db 없음 — 동작 이름은 못 봄, MOTION_DB=<경로>)') +
         (' — ' + ' | '.join(bad[:8]) if bad else ''))


# ── 본문 ──────────────────────────────────────────────────────────────────
def main():
  repos = [('piBo', PIBO)] + ([('piBrain', PIBRAIN)] if PIBRAIN else [])
  combos = [('piBo', PIBO, 'pibo')]
  if PIBRAIN:
    combos += [('piBrain', PIBRAIN, 'pibrain'), ('piBo', PIBO, 'pibrain'), ('piBrain', PIBRAIN, 'pibo')]
  for label, repo in repos:
    check_content(repo, label)
  host = lan_ip()
  ide = {}
  if not NO_BROWSER:
    for label, repo in repos:
      ide[repo] = ide_server(repo)[0]
  for label, repo, dev in combos:
    name = f'{dev}@{label}'
    if ONLY and name not in ONLY:
      continue
    full = (label == 'piBo' and dev == 'pibo') or (label == 'piBrain' and dev == 'pibrain')
    srv = Server(repo, dev, name.replace('@', '_'), ide_port=ide.get(repo))
    srv.name = name
    try:
      check_cards(srv)
      check_flow(srv)
      check_device(srv)
      check_tricks(srv)
      check_challenges(srv)
      files = check_export(srv)
      if full and not NO_BROWSER:
        check_blockly(srv, ide[repo], files, host)
      check_bad_input(srv)
      srv2 = check_other(srv)
      srv2.name = name
      if full and not NO_BROWSER:
        check_ui(srv2, ide[repo], host)
      srv2.stop()
    finally:
      srv.stop()
  fails = [r for r in RES if r[1] == 'FAIL']
  print(f'\n== 카드 코딩 기능 전수 조사: OK {sum(r[1] == "OK" for r in RES)} · FAIL {len(fails)} · SKIP {sum(r[1] == "SKIP" for r in RES)}')
  return 1 if fails else 0


if __name__ == '__main__':
  code = 1
  try:
    code = main()
  finally:
    for p in PROCS:
      if p.poll() is None:
        p.terminate()
    shutil.rmtree(TMP, ignore_errors=True)
  sys.exit(code)
