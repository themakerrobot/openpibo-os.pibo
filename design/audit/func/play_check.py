#!/usr/bin/env python3
"""로봇 놀이(play/) 기능 전수 조사 — 버튼·API 를 실제로 눌러 결과가 맞는지 본다(가짜 로봇)

  PY=<파이썬> ; $PY design/audit/func/play_check.py ../openpibo-os.pibrain      # 파이보 리포 맨 위에서

  - 파이보는 이 리포의 play/, piBrain 은 인자로 받은 리포의 play/ 를 --fake 로 띄운다(포트 19100~19199)
  - 키우기(pet.py 규칙 · 성격 · 입력 · LCD 다시 그리기 · 혼잣말), 조종하기(동작 이름 · 처음 자세 · 끊기),
    픽셀 그림(LCD 픽셀·배율 · 재생 · 다시 보기 · 그림첩 30장), 문구(ko/en), 화면(playwright — play_check.js)
  - 줄마다 `F-PLAY-<n> OK|FAIL|SKIP <설명>`. FAIL 이 하나라도 있으면 끝 코드 1. SKIP 은 기기·네트워크가 있어야 보는 것
  - 필요: fastapi · uvicorn · pillow · numpy (파이썬), node + playwright(화면). motion_db 는 openpibo_models 가 없으면
    pip download 로 받아 본다(안 되면 SKIP)
앱 코드는 고치지 않는다. 임시 폴더는 끝날 때 지운다.
"""
import io
import os
import sys
import json
import time
import shutil
import socket
import zipfile
import tempfile
import threading
import subprocess
import http.server
import urllib.error
import urllib.request

HERE = os.path.dirname(os.path.abspath(__file__))
PIBO = os.path.abspath(os.path.join(HERE, '..', '..', '..'))
PY = sys.executable
PORTS = {'look': 19118, 'pibo': 19110, 'pibrain': 19111, 'cancel': 19112, 'restart': 19113, 'ui_pibo': 19114, 'ui_pibrain': 19115,
         'ide_pibo': 19120, 'ide_pibrain': 19121}

RESULTS = []
_n = [0]


def report(ok, detail, n=None, skip=False):
  if n is None:
    _n[0] += 1
    n = _n[0]
  st = 'SKIP' if skip else ('OK' if ok else 'FAIL')
  RESULTS.append((n, st, detail))
  print(f'F-PLAY-{n} {st} {detail}', flush=True)


def check(name, fn):
  """fn() -> (ok, detail) 또는 None(SKIP). 예외는 FAIL"""
  try:
    r = fn()
  except Exception as exc:  # noqa: BLE001
    import traceback
    report(False, f'{name}: 예외 {exc!r} @ {traceback.format_exc().strip().splitlines()[-2].strip()}')
    return
  if r is None:
    report(True, f'{name}: 건너뜀', skip=True)
  elif r[0] == 'skip':
    report(True, f'{name}: {r[1]}', skip=True)
  else:
    report(bool(r[0]), f'{name}: {r[1]}')


def lan_ip():
  s = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
  try:
    s.connect(('10.255.255.255', 1))
    return s.getsockname()[0]
  except OSError:
    return '127.0.0.1'
  finally:
    s.close()


# ── HTTP ───────────────────────────────────────────────────────────────────
class Api:
  def __init__(self, port):
    self.base = f'http://127.0.0.1:{port}'

  def req(self, method, path, body=None, raw=False):
    data = None if body is None else json.dumps(body).encode()
    r = urllib.request.Request(self.base + path, data=data, method=method,
                               headers={'Content-Type': 'application/json'} if data is not None else {})
    try:
      with urllib.request.urlopen(r, timeout=15) as f:
        b = f.read()
        return f.status, (b if raw else json.loads(b or b'null'))
    except urllib.error.HTTPError as e:
      b = e.read()
      try:
        return e.code, (b if raw else json.loads(b or b'null'))
      except ValueError:
        return e.code, b

  def get(self, path, raw=False):
    return self.req('GET', path, raw=raw)

  def post(self, path, body=None):
    return self.req('POST', path, body if body is not None else {})

  def log(self):
    return self.get('/api/fake/log')[1]['log']

  def lcd(self):
    from PIL import Image
    st, b = self.get('/api/fake/lcd.png', raw=True)
    return Image.open(io.BytesIO(b)).convert('RGB') if st == 200 else None

  def wait_log(self, start, pred, timeout=3.0):
    end = time.time() + timeout
    while time.time() < end:
      sl = self.log()[start:]
      if pred(sl):
        return sl
      time.sleep(0.05)
    return self.log()[start:]


class Server:
  def __init__(self, repo, device, port, data_dir, speed=0.02, ide_port=None):
    self.repo, self.device, self.port, self.data_dir, self.speed = repo, device, port, data_dir, speed
    self.ide_port = ide_port
    self.p = None
    self.api = Api(port)

  def start(self):
    env = dict(os.environ)
    if self.ide_port:
      env['PIBO_IDE_PORT'] = str(self.ide_port)
    self.out = open(os.path.join(self.data_dir, '..', f'server_{self.port}.log'), 'w')
    self.p = subprocess.Popen([PY, 'run_play.py', '--fake', '--device', self.device, '--port', str(self.port),
                               '--data-dir', self.data_dir, '--fake-speed', str(self.speed)],
                              cwd=os.path.join(self.repo, 'play'), env=env, stdout=self.out, stderr=subprocess.STDOUT)
    end = time.time() + 20
    while time.time() < end:
      if self.p.poll() is not None:
        raise RuntimeError(f'run_play.py 가 끝남({self.p.returncode}) — {self.out.name}')
      try:
        if self.api.get('/api/content')[0] == 200:
          return self
      except OSError:
        pass
      time.sleep(0.2)
    raise RuntimeError(f'run_play.py 가 {self.port} 에서 답하지 않음')

  def stop(self):
    if self.p and self.p.poll() is None:
      self.p.terminate()
      try:
        self.p.wait(5)
      except subprocess.TimeoutExpired:
        self.p.kill()
    self.p = None


def preset_pet(data_dir, **kw):
  d = {'hunger': 3, 'mood': 5, 'sleepy': 2, 'sleeping': False, 'kind': 'calm'}
  d.update(kw)
  p = os.path.join(data_dir, 'p', '1')
  os.makedirs(p, exist_ok=True)
  with open(os.path.join(p, 'pet.json'), 'w') as f:
    json.dump(d, f)


def load_module(name, path):
  import importlib.util
  spec = importlib.util.spec_from_file_location(name, path)
  m = importlib.util.module_from_spec(spec)
  spec.loader.exec_module(m)
  return m


# ── 키우기 규칙(독립 오라클 — pet.py 를 부르지 않는다. 문서·docstring 의 규칙을 그대로 옮긴 것) ──
FEED = {'foodie': 5, 'sleepyhead': 4, 'playful': 4, 'calm': 4}
PLAY = {'foodie': 3, 'sleepyhead': 3, 'playful': 4, 'calm': 3}
SPEED = {'foodie': {'hunger': 0.6}, 'sleepyhead': {'sleepy': 0.6, 'sleep': 0.6}, 'playful': {'mood': 0.6},
         'calm': {'hunger': 1.3, 'sleepy': 1.3, 'mood': 1.3}}
BASE_RATE = {'hunger': 120, 'sleepy': 180, 'mood': 180, 'mood_bad': 90, 'sleep': 10}
REACT_SOUND = {'eat': 'munch', 'full': 'oops', 'play': 'boing', 'tired': 'oops', 'starving': 'oops',
               'sleep': 'lullaby', 'notsleepy': 'oops', 'wash': 'bubble', 'pet': 'happy', 'woken': 'oops', 'wake': 'happy'}
REACT_POSE = {'eat': 'eat', 'play': 'ball', 'wash': 'wash', 'pet': 'happy', 'wake': 'happy', 'sleep': 'sleep'}


def cl(v):
  return max(0, min(10, int(v)))


def oracle(st, what, kind, pet_ok=True):
  """st = {hunger, mood, sleepy, sleeping} → (반응, 새 st). pet_ok = 쓰다듬기 5초 간격을 지났나"""
  s = dict(st)
  if s['sleeping'] and what != 'sleep':
    s['sleeping'] = False
    s['mood'] = cl(s['mood'] - 1)
    return 'woken', s
  if what == 'feed':
    if s['hunger'] <= 1:
      s['mood'] = cl(s['mood'] - 1)
      return 'full', s
    s['hunger'] = cl(s['hunger'] - FEED[kind])
    s['mood'] = cl(s['mood'] + 1)
    return 'eat', s
  if what == 'play':
    if s['sleepy'] >= 8:
      return 'tired', s
    if s['hunger'] >= 8:
      return 'starving', s
    s['mood'] = cl(s['mood'] + PLAY[kind])
    s['hunger'] = cl(s['hunger'] + 1)
    s['sleepy'] = cl(s['sleepy'] + 1)
    return 'play', s
  if what == 'sleep':
    if s['sleeping']:
      return 'sleep', s
    if s['sleepy'] <= 2:
      return 'notsleepy', s
    s['sleeping'] = True
    return 'sleep', s
  if what == 'wash':
    s['mood'] = cl(s['mood'] + 2)
    return 'wash', s
  if pet_ok:
    s['mood'] = cl(s['mood'] + 1)
  return 'pet', s


def face_of(s):
  if s['sleeping']:
    return 'sleep'
  if s['hunger'] >= 7:
    return 'hungry'
  if s['sleepy'] >= 7:
    return 'sleepy'
  if s['mood'] <= 3:
    return 'sad'
  if s['mood'] >= 7:
    return 'happy'
  return 'normal'


STAT_KEYS = ('hunger', 'mood', 'sleepy', 'sleeping')


def sub(d):
  return {k: d[k] for k in STAT_KEYS}


# ══════════════════════════════════════════════════════════════════════════
def main():
  if len(sys.argv) < 2:
    print(__doc__)
    sys.exit(2)
  PIBRAIN = os.path.abspath(sys.argv[1])
  REPOS = {'pibo': PIBO, 'pibrain': PIBRAIN}
  tmp = tempfile.mkdtemp(prefix='play_check_')
  servers = []
  ide_srv = []
  content = json.load(open(os.path.join(PIBO, 'play', 'content.json'), encoding='utf-8'))
  guides = content['guides']
  NAMES = {'pibo': {'ko': {'name': '파이보', 'name_ya': '파이보야'}, 'en': {'name': 'Pibo', 'name_ya': 'Pibo'}},
           'pibrain': {'ko': {'name': '파이브레인', 'name_ya': '파이브레인이야'}, 'en': {'name': 'piBrain', 'name_ya': 'piBrain'}}}

  def gtext(dev, key, lang='ko'):
    return guides[key][lang].format(**NAMES[dev][lang], light='')

  def new_server(dev, key, speed=0.02, preset=None, ide=None):
    dd = os.path.join(tmp, key, 'kids')
    os.makedirs(dd, exist_ok=True)
    if preset is not None:
      preset_pet(dd, **preset)
    s = Server(REPOS[dev], dev, PORTS[key], dd, speed, ide).start()
    servers.append(s)
    return s

  try:
    # ── 1. 두 리포 같은 파일 ──────────────────────────────────────────────
    def c_same():
      diff = []
      for rel in ['play/run_play.py', 'play/pet.py', 'play/pixel.py', 'play/face.py', 'play/content.json',
                  'play/static/play.js', 'play/static/pet.js', 'play/static/play.css', 'play/templates/index.html',
                  'kids/robot.py', 'kids/screen.py']:
        a, b = os.path.join(PIBO, rel), os.path.join(PIBRAIN, rel)
        if not os.path.isfile(b) or open(a, 'rb').read() != open(b, 'rb').read():
          diff.append(rel)
      pngs = sorted(os.listdir(os.path.join(PIBRAIN, 'play/static/pet/lcd')))
      return not diff, f'다른 파일 {diff or "없음"} · piBrain LCD PNG {len(pngs)}개'
    check('두 리포 로봇 놀이 파일이 같다', c_same)

    # ── 2~6. pet.py 단위(시간·저장) ─────────────────────────────────────
    pet_mod = load_module('pet_under_test', os.path.join(PIBO, 'play', 'pet.py'))
    Pet = pet_mod.Pet

    def c_act_rules():
      bad, n = [], 0
      import itertools
      for kind in FEED:
        for h, m, s, sl in itertools.product((0, 1, 2, 5, 7, 8, 10), (0, 3, 9, 10), (0, 2, 3, 7, 8, 10), (False, True)):
          for what in ('feed', 'play', 'sleep', 'wash', 'pet'):
            p = Pet(h, m, s, sl, kind)
            st = sub(p.to_dict())
            r = p.act(what, now=1000.0)
            er, es = oracle(st, what, kind, pet_ok=True)
            n += 1
            if r != er or sub(p.to_dict()) != es:
              bad.append((kind, st, what, r, sub(p.to_dict()), er, es))
            if what == 'pet' and r == 'pet':           # 5초 안에 다시 쓰다듬으면 기분 그대로, 5초 뒤면 +1
              before = p.mood
              p.act('pet', now=1004.9)
              p2 = p.mood
              p.act('pet', now=1005.0)
              if p2 != before or p.mood != cl(before + 1):
                bad.append((kind, 'pet gap', before, p2, p.mood))
      return not bad, f'{n}경우 · 틀림 {len(bad)} {bad[:2]}'
    check('pet.act 규칙(밥·놀기·재우기·씻기·쓰다듬기 × 성격 4 × 상태) 독립 오라클과 같음', c_act_rules)

    def c_act_bad():
      try:
        Pet().act('dance')
        return False, 'ValueError 없음'
      except ValueError:
        return True, '모르는 돌보기 → ValueError'
    check('pet.act 모르는 이름', c_act_bad)

    def c_tick_awake():
      bad = []
      for kind in FEED:
        for key in ('hunger', 'sleepy', 'mood'):
          r = BASE_RATE[key] * SPEED[kind].get(key, 1.0)
          p = Pet(5, 5, 5, False, kind)
          v0 = getattr(p, key)
          p.tick(r - 0.01)
          if getattr(p, key) != v0:
            bad.append((kind, key, 'early'))
          p.tick(0.02)
          exp = v0 - 1 if key == 'mood' else v0 + 1
          if getattr(p, key) != exp:
            bad.append((kind, key, getattr(p, key), exp))
          if round(p.rate(key)) != round(r):
            bad.append((kind, key, 'rate', p.rate(key), r))
        # pet_loop 처럼 1초씩 준 것과 0.2초씩 준 것이 같다(한 번에 600초를 주면 mood_bad 가 배고픔 8 이 되기 전 시간까지 세지만
        # 앱은 늘 약 1초씩 부르므로 문제 아님)
        a, b = Pet(3, 7, 2, False, kind), Pet(3, 7, 2, False, kind)
        for _ in range(600):
          a.tick(1.0)
        for _ in range(3000):
          b.tick(0.2)
        if a.to_dict() != b.to_dict():
          bad.append((kind, 'chunk', a.to_dict(), b.to_dict()))
      if Pet().tick(0) is not None or Pet().tick(-5) is not None:
        bad.append('tick(0/-) not None')
      return not bad, f'성격 4 × 수치 3 빠르기·잘게 나눔 · 틀림 {bad[:3]}'
    check('tick 깨어 있을 때 — 배고픔+1·졸림+1·기분-1 빠르기(성격 배수)', c_tick_awake)

    def c_tick_sleep():
      bad = []
      for kind in FEED:
        p = Pet(2, 5, 5, False, kind)
        if p.act('sleep') != 'sleep' or not p.sleeping:
          bad.append((kind, 'sleep'))
        rs = BASE_RATE['sleep'] * SPEED[kind].get('sleep', 1.0)
        rh = BASE_RATE['hunger'] * SPEED[kind].get('hunger', 1.0)
        ev = p.tick(rs + 0.01)
        if p.sleepy != 4 or ev != 'changed':
          bad.append((kind, 'sleepy-1', p.sleepy, ev))
        m0 = p.mood
        p2 = Pet(2, 5, 9, True, kind)   # 자는 동안 배고픔은 절반 속도, 기분은 (8 이상이 아니면) 그대로
        p2.tick(rh * 2 - 0.5)
        if p2.hunger != 2:
          bad.append((kind, 'hunger half early', p2.hunger))
        p2.tick(1.0)
        if p2.hunger != 3:
          bad.append((kind, 'hunger half', p2.hunger))
        if p.mood != m0:
          bad.append((kind, 'mood while sleeping'))
        # 깨기: sleepy 0 이 되면 'wake' 한 번
        p3 = Pet(2, 5, 3, True, kind)
        evs = [p3.tick(rs) for _ in range(5)]
        if 'wake' not in evs or p3.sleeping or p3.sleepy != 0:
          bad.append((kind, 'wake', evs, p3.to_dict()))
        if evs.count('wake') != 1:
          bad.append((kind, 'wake twice', evs))
      # mood_bad: 배고픔 8 이상이면 90초마다 기분 -1 더(calm 은 기분 빠르기 234초)
      p = Pet(8, 9, 2, False, 'playful')
      p.tick(90.01)
      if p.mood != 8:
        bad.append(('mood_bad', p.mood))
      p = Pet(5, 9, 2, False, 'playful')
      p.tick(90.01)
      if p.mood != 9:
        bad.append(('mood_bad not', p.mood))
      return not bad, f'졸림 -1·배고픔 절반·깨기 한 번·기분 나빠짐 · 틀림 {bad[:3]}'
    check('tick 자는 동안·깨기·mood_bad', c_tick_sleep)

    def c_save_load():
      d = os.path.join(tmp, 'petfile')
      os.makedirs(d)
      f = os.path.join(d, 'pet.json')
      bad = []
      p = Pet(4, 6, 8, True, 'foodie')
      p.save(f)
      q = Pet.load(f)
      if q.to_dict() != p.to_dict():
        bad.append(('roundtrip', q.to_dict()))
      if [x for x in os.listdir(d) if x != 'pet.json']:
        bad.append(('tmp left', os.listdir(d)))
      cases = {'garbage': '{not json', 'list': '[1,2]', 'empty': '', 'str': '"x"',
               'types': '{"hunger":"abc"}', 'bigneg': '{"hunger":99,"mood":-5,"sleepy":3.7,"kind":"dragon"}',
               'null': '{"hunger":null}'}
      for k, txt in cases.items():
        open(f, 'w').write(txt)
        try:
          q = Pet.load(f)
        except Exception as exc:  # noqa: BLE001
          bad.append((k, repr(exc)))
          continue
        if k == 'bigneg' and (q.hunger, q.mood, q.sleepy, q.kind) != (10, 0, 3, 'calm'):
          bad.append((k, q.to_dict()))
      if Pet.load(os.path.join(d, 'none.json')).to_dict() != Pet().to_dict():
        bad.append('missing')
      return not bad, f'왕복·깨진 파일 {len(cases)}가지 · 틀림 {bad}'
    check('Pet 저장·불러오기(깨진 파일 포함)', c_save_load)

    def c_face():
      import itertools
      bad = []
      for h, m, s, sl in itertools.product(range(11), range(11), range(11), (False, True)):
        p = Pet(h, m, s, sl)
        st = {'hunger': h, 'mood': m, 'sleepy': s, 'sleeping': sl}
        if p.face() != face_of(st):
          bad.append(st)
        need = p.need()
        if need != (face_of(st) if face_of(st) in ('hungry', 'sleepy', 'sad') else None):
          bad.append(('need', st))
      return not bad, f'2662경우 · 틀림 {len(bad)}'
    check('얼굴·혼잣말 필요(face·need) 우선순위', c_face)

    # ── 7~8. face.py (PiBrain LCD) ──────────────────────────────────────
    def c_png():
      from PIL import Image
      miss, badsz = [], []
      for repo in (PIBO, PIBRAIN):
        d = os.path.join(repo, 'play', 'static', 'pet', 'lcd')
        for st in ('normal', 'happy', 'hungry', 'sleepy', 'sleep', 'sad', 'eat', 'ball', 'wash'):
          for hat in ('antenna', 'cap'):
            for g in ('', '_g'):
              fp = os.path.join(d, f'{st}_{hat}{g}.png')
              if not os.path.isfile(fp):
                miss.append(fp)
                continue
              im = Image.open(fp)
              if im.size != (240, 240):
                badsz.append((fp, im.size))
      return not miss and not badsz, f'9 상태 × 2 소품 × 안경 2 × 2 리포 · 없음 {miss[:3]} · 크기 틀림 {badsz[:3]}'
    check('LCD 친구 PNG 가 face.py 가 부를 모든 조합에 있다', c_png)

    def c_draw():
      code = r'''
import sys, json
sys.path.insert(0, sys.argv[1] + '/play'); sys.path.insert(1, sys.argv[1] + '/kids')
import numpy as np, face
from PIL import Image
c = json.load(open(sys.argv[1] + '/play/content.json', encoding='utf-8'))
bad = []; n = 0
long_ko = '아주 아주 긴 말풍선 글자가 여러 줄로 나뉘는지 봅니다 배고파 밥 줘 그리고 같이 놀자 응?'
long_en = 'A very very long bubble text that should wrap over several lines without crashing at all.'
for st in face.STATES + ('cheer', 'oops', 'bogus'):
  for hat in ('antenna', 'cap', 'crown'):
    for g in (False, True):
      for col in c['pet']['colors'] + [None]:
        for stats, bub in ((None, None), ([('배고픔', 10, 'hunger'), ('기분', 0, 'mood'), ('졸림', 5, 'sleepy')], long_ko),
                           ([('Hunger', 3, 'hunger'), ('Mood', 8, 'mood'), ('Sleepy', 2, 'sleepy')], long_en)):
          img = face.draw_face(st, 240, 320, {'color': col, 'hat': hat, 'glasses': g}, stats, bub)
          n += 1
          if img.size != (240, 320) or img.mode != 'RGB':
            bad.append((st, hat, g, col, img.size, img.mode))
# 색 바꾸기: 친구 색으로 바꾸면 바뀐 칸 비율(얼굴 전체가 바뀌면 안 된다)
a = np.array(face.draw_face('normal', 240, 320, {'color': face.KEY, 'hat': 'cap'}, None, None)).astype(int)
b = np.array(face.draw_face('normal', 240, 320, {'color': '#ff6b9a', 'hat': 'cap'}, None, None)).astype(int)
frac = float((np.abs(a - b).sum(-1) > 30).mean())
print(json.dumps({'n': n, 'bad': bad[:5], 'frac': frac}))
'''
      out = {}
      for dev, repo in REPOS.items():
        r = subprocess.run([PY, '-c', code, repo], capture_output=True, text=True, timeout=600)
        if r.returncode:
          return False, f'{dev}: {r.stderr.strip().splitlines()[-1:]}'
        out[dev] = json.loads(r.stdout.strip().splitlines()[-1])
      ok = all(not v['bad'] and 0 < v['frac'] < 0.15 for v in out.values())
      return ok, ' · '.join(f"{d} {v['n']}장 틀림 {v['bad']} 색 바뀐 칸 {v['frac']:.3f}" for d, v in out.items())
    check('face.draw_face 모든 상태·소품·안경·색·점수·말풍선(ko/en 긴 글) 240x320', c_draw)

    # ── 9~10. 문구 ────────────────────────────────────────────────────
    def c_content():
      bad = []
      need = set(REACT_SOUND) | {'hungry', 'sleepy', 'sad', 'idle_play', 'idle_pat', 'art_done'}
      for k in need:
        g = guides.get(k)
        if not g or not g.get('ko') or not g.get('en'):
          bad.append(('guide', k))
      for sect in ('kinds', 'acts', 'stats'):
        for k, v in content['pet'][sect].items():
          if not v.get('ko') or not v.get('en') or not v.get('icon'):
            bad.append((sect, k))
      for k, v in content['pet']['kinds'].items():
        if not v.get('about_ko') or not v.get('about_en'):
          bad.append(('about', k))
      for it in content['drive']['move'] + content['drive']['motion']:
        if not it.get('ko') or not it.get('en') or not it.get('icon'):
          bad.append(('drive', it['id']))
      ids = [x['id'] for x in content['drive']['move'] + content['drive']['motion']]
      if len(ids) != len(set(ids)):
        bad.append(('dup drive id',))
      if len(content['pet']['names_ko']) != len(content['pet']['names_en']):
        bad.append('names')
      if set(content['pet']['kinds']) != set(FEED):
        bad.append(('kinds != PERSONALITY', sorted(content['pet']['kinds'])))
      if list(content['pet']['acts']) != ['feed', 'play', 'sleep', 'wash']:
        bad.append(('acts order (PiBrain 버튼 1~4)', list(content['pet']['acts'])))
      for k, g in guides.items():
        for lang in ('ko', 'en'):
          try:
            g[lang].format(name='x', name_ya='x', light='x')
          except (KeyError, IndexError, ValueError) as exc:
            bad.append(('format', k, lang, repr(exc)))
      return not bad, f'말 {len(guides)} · 꾸미기·돌보기·조종 문구 ko/en · 틀림 {bad}'
    check('content.json 문구가 ko·en 둘 다 있고 반응·혼잣말 키를 다 덮음', c_content)

    def c_keys():
      js = r'''
const fs = require('fs'), vm = require('vm');
const [ko2en, playjs, tpl, kit] = process.argv.slice(1)  /* node -e: argv[1] 부터 인자 */.map(f => fs.readFileSync(f, 'utf8'));
const ctx = { navigator: { language: 'ko' }, localStorage: { getItem: () => null, setItem() {} }, document: { cookie: '' }, console };
vm.createContext(ctx);
vm.runInContext(ko2en + '\n;this.__T = translations;', ctx);
const T = ctx.__T;
const keys = new Set();
for (const m of playjs.matchAll(/\btr\('([a-z0-9_]+)'(?!\s*\+)/g)) keys.add(m[1]);   /* 'kids_face_' + 얼굴 은 아래에서 */
for (const m of playjs.matchAll(/tr\([^)]*\?\s*'([a-z0-9_]+)'\s*:\s*'([a-z0-9_]+)'/g)) { keys.add(m[1]); keys.add(m[2]); }
for (const m of playjs.matchAll(/\[\s*'[a-z]+'\s*,\s*'fa-[a-z-]+'\s*,\s*'([a-z0-9_]+)'\s*\]/g)) keys.add(m[1]);
for (const m of playjs.matchAll(/\[\s*\d+\s*,\s*'([a-z0-9_]+)'\s*\]/g)) keys.add(m[1]);
for (const m of playjs.matchAll(/\[\s*(?:'[a-z]+'|true|false)\s*,\s*'(kids_[a-z0-9_]+)'\s*\]/g)) keys.add(m[1]);
for (const m of playjs.matchAll(/arConfirm\('([a-z0-9_]+)'/g)) keys.add(m[1]);
for (const m of tpl.matchAll(/data-(?:title-)?key="([a-z0-9_]+)"/g)) keys.add(m[1]);
for (const f of ['normal', 'happy', 'hungry', 'sleepy', 'sleep', 'sad']) keys.add('kids_face_' + f);
['kids_title', 'kids_home', 'home_play', 'home_start'].forEach(k => keys.add(k));
const miss = [];
for (const k of [...keys].sort()) {
  const v = T[k];
  if (!v) { miss.push(k + ':없음'); continue; }
  for (const l of ['ko', 'en']) if (v[l] === undefined || v[l] === '') miss.push(k + ':' + l);
}
const kitKeys = [...playjs.matchAll(/PiboUI\.text\('([a-z_]+)'\)/g)].map(m => m[1]);
const kitMiss = kitKeys.filter(k => !new RegExp('\\b' + k + ':\\s*\\{\\s*ko:').test(kit));
console.log(JSON.stringify({ n: keys.size, miss, kit: kitKeys.length, kitMiss }));
'''
      out = []
      ok = True
      for dev, repo in REPOS.items():
        r = subprocess.run(['node', '-e', js, os.path.join(repo, 'ide/static/ko2en.js'), os.path.join(repo, 'play/static/play.js'),
                            os.path.join(repo, 'play/templates/index.html'), os.path.join(repo, 'play/static/pibo-ui.js')],
                           capture_output=True, text=True, timeout=60)
        if r.returncode:
          return False, f'{dev}: node {r.stderr.strip()[-300:]}'
        j = json.loads(r.stdout)
        ok = ok and not j['miss'] and not j['kitMiss']
        out.append(f"{dev} 키 {j['n']} 빠짐 {j['miss']} · 키트 {j['kit']} 빠짐 {j['kitMiss']}")
      return ok, ' · '.join(out)
    check('화면이 쓰는 문구 키(kids_*·play_*·data-key·키트)가 두 리포 ko2en.js 에 ko·en 둘 다', c_keys)

    # ── 서버 ───────────────────────────────────────────────────────────
    SP = new_server('pibo', 'pibo', preset={'hunger': 3, 'mood': 5, 'sleepy': 2})
    SB = new_server('pibrain', 'pibrain', preset={'hunger': 3, 'mood': 5, 'sleepy': 2})
    P, B = SP.api, SB.api

    def c_content_api():
      bad = []
      for dev, a in (('pibo', P), ('pibrain', B)):
        st, c = a.get('/api/content')
        if st != 200:
          bad.append((dev, st))
          continue
        if c['device'] != dev:
          bad.append((dev, 'device'))
        if dev == 'pibo' and (len(c['drive']['move']) != 4 or len(c['drive']['motion']) != 19 or c['art']):
          bad.append((dev, 'drive/art', len(c['drive']['move']), len(c['drive']['motion']), c['art']))
        if dev == 'pibrain' and (c['drive']['move'] or c['drive']['motion'] or not c['art']):
          bad.append((dev, 'drive/art'))
        for kind, rates in c['kind_rates'].items():
          for k, v in rates.items():
            if v != round(BASE_RATE[k] * SPEED[kind].get(k, 1.0)):
              bad.append((dev, kind, k, v))
        if c['art_sizes'] != [[12, 16], [24, 32]] or len(c['art_palette']) != 12 or c['art_max'] != 30 or c['art_fps'] != [2, 4, 8]:
          bad.append((dev, 'art consts'))
        if c['guides']['hungry']['ko'] != gtext(dev, 'hungry'):
          bad.append((dev, 'guide fmt'))
      return not bad, f'제품별 칸(파이보 조종 4+19 · piBrain 그림)·성격 빠르기·그림 값 · 틀림 {bad}'
    check('/api/content', c_content_api)

    def c_head():
      """화면이 5초마다 서버가 살아 있는지 묻는 곳(play.js beat → GET /api/alive, 261216) — 200 이어야 한다. 화면 코드가 실제로 그 주소를 쓰는지도 본다"""
      st, _ = P.req('GET', '/api/alive', raw=True)
      js = open(os.path.join(PIBO, 'play', 'static', 'play.js'), encoding='utf-8').read()
      uses = "fetch('/api/alive'" in js and "method: 'HEAD'" not in js
      return st == 200 and uses, f'GET /api/alive → {st}, play.js 가 /api/alive 를 씀: {uses}'
    check('살아 있나 묻기(/api/alive)', c_head)

    def c_mode():
      bad = []
      for dev, a in (('pibo', P), ('pibrain', B)):
        n0 = len(a.log())
        if a.post('/api/pet/mode', {'on': True})[0] != 200 or not a.get('/api/pet')[1]['mode']:
          bad.append((dev, 'on'))
        sl = a.wait_log(n0, lambda s: any(e[0] == 'face' for e in s))
        if not any(e[0] == 'face' for e in sl):
          bad.append((dev, 'no face on enter', sl))
        if dev == 'pibrain' and not any(e[0] == 'screen' for e in sl):
          bad.append((dev, 'no LCD on enter'))
        n1 = len(a.log())
        a.post('/api/pet/mode', {'on': False})
        sl = a.wait_log(n1, lambda s: ('network',) in [tuple(e) for e in s])
        if ['network'] not in sl or a.get('/api/pet')[1]['mode']:
          bad.append((dev, 'off → IP 화면', sl))
        n2 = len(a.log())
        a.post('/api/pet/mode', {'on': False})            # 두 번 꺼도 IP 화면을 또 그리지 않는다
        time.sleep(0.3)
        if ['network'] in a.log()[n2:]:
          bad.append((dev, 'off twice redraws'))
      return not bad, f'켜기 → 얼굴(piBrain LCD) · 끄기 → IP 화면 · 틀림 {bad}'
    check('키우기 /api/pet/mode 켜기·끄기', c_mode)

    def run_acts(dev, a, seq, lang='ko', check_log=True):
      """seq 차례로 돌보기 — 서버가 돌려준 before/after 를 오라클과 견준다. 로그(효과음·말·얼굴·LCD)도 본다"""
      bad = []
      last_pet_t = -1e9
      for what in seq:
        n0 = len(a.log())
        t0 = time.time()
        st, r = a.post('/api/pet/act', {'act': what, 'lang': lang})
        if st != 200:
          bad.append((what, st, r))
          continue
        kind = r['stats']['kind']
        ok_gap = (t0 - last_pet_t) >= 5.0
        er, es = oracle(sub(r['before']), what, kind, pet_ok=ok_gap)
        if what == 'pet' and r['reaction'] == 'pet' and r['after']['mood'] > r['before']['mood']:
          last_pet_t = t0
        if r['reaction'] != er or sub(r['after']) != es:
          bad.append((what, kind, sub(r['before']), r['reaction'], sub(r['after']), 'expected', er, es))
        if r['face'] != face_of(sub(r['after'])) and r['stats']['sleeping'] == r['after']['sleeping']:
          bad.append((what, 'face', r['face']))
        if check_log:
          text = gtext(dev, r['reaction'], lang)
          sl = a.wait_log(n0, lambda s: ['say', text] in s and sum(1 for e in s if e[0] == 'face') >= 2)
          if ['sound', REACT_SOUND[r['reaction']]] not in sl:
            bad.append((what, 'sound', r['reaction'], sl))
          if ['say', text] not in sl:
            bad.append((what, 'say', text, sl))
          faces = [e[1] for e in sl if e[0] == 'face']
          # piBrain LCD 는 점수가 바뀌면 다시 그린다 — 누르기 직전에 그린 '누르기 전 얼굴' 한 번은 반응이 아니다(261222)
          if dev == 'pibrain' and len(faces) > 1 and faces[0] == face_of(sub(r['before'])) != face_of(sub(r['after'])):
            faces = faces[1:]
          if not faces or faces[0] != face_of(sub(r['after'])):
            bad.append((what, 'face log', faces))
          if dev == 'pibrain':
            scr = [e for e in sl if e[0] == 'screen']
            want_pose = REACT_POSE.get(r['reaction']) or face_of(sub(r['after']))
            want = ['screen', want_pose, text, [r['after'][k] for k in ('hunger', 'mood', 'sleepy')]]
            if want not in scr:
              bad.append((what, 'LCD', scr[:2], want_pose))
        else:
          time.sleep(0.05)
      return bad

    SEQ = ['pet', 'pet', 'sleep', 'feed', 'feed', 'wash', 'play', 'play', 'play', 'play', 'play', 'play', 'play', 'sleep', 'sleep', 'feed', 'wash']

    def c_acts(dev, a):
      def f():
        a.post('/api/pet/mode', {'on': True})
        bad = run_acts(dev, a, SEQ)
        reacts = set()
        return not bad, f'{len(SEQ)}번(쓰다듬기 간격·notsleepy·eat·full·wash·play·tired·sleep·woken) 수치·반응·효과음·말' + \
          ('·LCD(포즈·말풍선·점수)' if dev == 'pibrain' else '') + f' · 틀림 {bad[:2]}' + ('' if not reacts else '')
      return f
    check('키우기 돌보기 수치·반응·로봇 반응 (파이보)', c_acts('pibo', P))
    check('키우기 돌보기 수치·반응·로봇 반응 (piBrain)', c_acts('pibrain', B))

    def c_acts_en():
      bad = run_acts('pibrain', B, ['wash', 'pet'], lang='en')
      return not bad, f'영문 말·말풍선 · 틀림 {bad[:2]}'
    check('돌보기 반응 말이 영문(lang=en)', c_acts_en)

    def c_race():
      """돌보기로 얼굴이 바뀔 때 pet_loop 가 '얼굴 바뀜' 을 따로 알리면(pet_act 가 pet_state['face'] 를 늦게 맞춤) 반응 앞에 얼굴만 한 번 더 그리거나
      반응 자체(효과음·말·말풍선)를 덮어쓴다(_react['next'] 는 하나뿐). 재우기 ↔ 깨우기 40번으로 센다"""
      out, bad = [], False
      for dev in ('pibo', 'pibrain'):
        s = new_server(dev, 'restart', preset={'hunger': 3, 'mood': 9, 'sleepy': 9})
        a = s.api
        a.post('/api/pet/mode', {'on': True})
        time.sleep(0.5)
        dropped, extra, n = 0, 0, 0
        for i in range(40):
          what = 'sleep' if i % 2 == 0 else 'feed'
          n0 = len(a.log())
          r = a.post('/api/pet/act', {'act': what})[1]
          text = gtext(dev, r['reaction'])
          sl = a.wait_log(n0, lambda x: ['say', text] in x, 1.5)
          time.sleep(0.15)
          sl = a.log()[n0:]
          n += 1
          if ['say', text] not in sl:
            dropped += 1
          idx = next((k for k, e in enumerate(sl) if e[0] == 'sound'), len(sl))
          tag = 'screen' if dev == 'pibrain' else 'face'
          pre = [e for e in sl[:idx] if e[0] == tag and (dev == 'pibo' or e[2] is None)]
          if len(pre) > (0 if dev == 'pibrain' else 1):     # 파이보는 반응 첫 face 가 sound 앞에 1개 있다
            extra += 1
        s.stop()
        servers.remove(s)
        out.append(f'{dev}: 반응 {n}번 중 말 빠짐 {dropped} · 반응 전 얼굴만 다시 그림 {extra}')
        bad = bad or dropped > 0            # 말이 빠지면 FAIL. 얼굴만 한 번 더 그리는 것은 타이밍에 따라 가끔(정보)
      return not bad, ' · '.join(out) + ' (말 빠짐 0 이어야 함. 얼굴만 다시 그림은 정보 — run_play.py pet_act 가 pet_lock 을 놓은 뒤에야 ' \
        "pet_state['face'] 를 맞춰서 pet_loop 가 가끔 '얼굴 바뀜' 을 따로 알린다. 파이보는 그만큼 FACE_MOTION 이 한 번 더)"

    check('돌보기로 얼굴이 바뀔 때 반응이 겹치거나 빠지지 않는다(pet_act ↔ pet_loop)', c_race)

    def c_act_bad_api():
      bad = []
      for body in ({'act': 'dance'}, {'act': None}, {}, {'act': ['feed']}):
        st, _ = P.post('/api/pet/act', body)
        if st != 400:
          bad.append((body, st))
      return not bad, f'모르는 돌보기 400 · 틀림 {bad}'
    check('/api/pet/act 잘못된 값', c_act_bad_api)

    # 성격 — 서버를 상태를 정해 다시 띄우며(파일에서 이어지는지도 같이)
    def c_kinds():
      bad = []
      for kind in FEED:
        s = new_server('pibo', 'restart', preset={'hunger': 6, 'mood': 4, 'sleepy': 3, 'kind': kind})
        st, v = s.api.get('/api/pet')
        if v['stats']['kind'] != kind or v['stats']['hunger'] != 6:
          bad.append((kind, 'load', v['stats']))
        b2 = run_acts('pibo', s.api, ['feed', 'play'], check_log=False)
        r1 = s.api.post('/api/pet/act', {'act': 'feed'})[1]
        bad += [(kind,) + tuple(x) for x in b2]
        s.stop()
        servers.remove(s)
      # 배고파서 못 놀기(starving)
      s = new_server('pibrain', 'restart', preset={'hunger': 9, 'mood': 4, 'sleepy': 3, 'kind': 'calm'})
      r = s.api.post('/api/pet/act', {'act': 'play'})[1]
      if r['reaction'] != 'starving' or sub(r['after']) != sub(r['before']):
        bad.append(('starving', r['reaction']))
      s.stop()
      servers.remove(s)
      return not bad, f'먹보 밥 -5 · 장난꾸러기 놀기 +4 · 나머지 -4/+3 · starving · 틀림 {bad[:2]}'
    check('성격별 돌보기 효과 · 저장한 상태로 다시 켜짐', c_kinds)

    def c_profile():
      bad = []
      a = P
      ok_body = {'name': '가나다라마바사아자차', 'color': content['pet']['colors'][2], 'hat': 'cap', 'glasses': True, 'kind': 'playful'}
      st, v = a.post('/api/pet/profile', ok_body)
      if st != 200 or v['profile'] != {'name': '가나다라마바사아', 'color': ok_body['color'], 'hat': 'cap', 'glasses': True} or v['stats']['kind'] != 'playful':
        bad.append(('ok', st, v.get('profile'), v.get('stats', {}).get('kind')))
      for b in ({'color': 'red'}, {'color': '#2B7DE9'}, {'kind': 'dragon'}, {'hat': 'crown'}, {'glasses': 'yes'}, {'glasses': 1},
                {'kind': None}, {'hat': None}):
        st, _ = a.post('/api/pet/profile', b)
        if st != 400:
          bad.append((b, st))
      st, v = a.post('/api/pet/profile', {'name': '  콩이  '})
      if v['profile']['name'] != '콩이' or v['profile']['hat'] != 'cap':
        bad.append(('partial', v['profile']))
      # 저장 파일
      d = json.load(open(os.path.join(SP.data_dir, 'p', '1', 'pet.json')))
      if d.get('name') != '콩이' or d.get('kind') != 'playful' or d.get('hat') != 'cap' or d.get('glasses') is not True:
        bad.append(('file', d))
      # 꾸미기를 바꾸면(키우기 중) 얼굴을 다시 그린다 — piBrain LCD
      B.post('/api/pet/mode', {'on': True})
      time.sleep(0.4)
      n0 = len(B.log())
      B.post('/api/pet/profile', {'color': content['pet']['colors'][3]})
      sl = B.wait_log(n0, lambda s: any(e[0] == 'screen' for e in s))
      if not any(e[0] == 'screen' for e in sl):
        bad.append(('pibrain redraw on profile', sl))
      return not bad, f'이름 8자·공백 자르기·색·소품·안경·성격, 틀린 값 8가지 400, 파일 저장, LCD 다시 그림 · 틀림 {bad}'
    check('꾸미기 /api/pet/profile', c_profile)

    def c_profile_persist():
      s = new_server('pibo', 'restart')
      shutil.rmtree(s.data_dir)
      shutil.copytree(SP.data_dir, s.data_dir)
      s.stop()
      s.start()
      v = s.api.get('/api/pet')[1]
      s.stop()
      servers.remove(s)
      ok = v['profile']['name'] == '콩이' and v['profile']['hat'] == 'cap' and v['profile']['glasses'] is True and v['stats']['kind'] == 'playful'
      return ok, f"다시 켠 뒤 {v['profile']} kind {v['stats']['kind']}"
    check('꾸미기가 다시 켜도 남는다', c_profile_persist)

    def c_profile_null():
      st, v = P.post('/api/pet/profile', {'name': None})
      name = v.get('profile', {}).get('name') if isinstance(v, dict) else None
      P.post('/api/pet/profile', {'name': '콩이'})
      return name in ('', '콩이') or st == 400, f'name:null → {st} 이름 {name!r} (기대: 400 이거나 이름 그대로/빈칸)'
    check('꾸미기 이름 null', c_profile_null)


    def c_touch():
      bad = []
      P.post('/api/pet/mode', {'on': False})
      t0 = P.get('/api/pet')[1]['last_input']['t']
      P.post('/api/fake/input', {'input': 'touch'})
      time.sleep(0.8)
      if P.get('/api/pet')[1]['last_input']['t'] != t0:
        bad.append('touch while off acted')
      P.post('/api/fake/input', {'input': 'b1'})           # 파이보에 없는 버튼은 무시
      n0 = len(P.log())
      P.post('/api/pet/mode', {'on': True})
      time.sleep(0.2)
      P.post('/api/fake/input', {'input': 'touch'})
      end = time.time() + 3
      li = {}
      while time.time() < end:
        li = P.get('/api/pet')[1]['last_input']
        if li['t'] != t0 and li['act'] == 'pet':
          break
        time.sleep(0.1)
      if li.get('act') != 'pet' or li.get('reaction') != 'pet':
        bad.append(('touch', li))
      sl = P.wait_log(n0, lambda s: ['say', gtext('pibo', 'pet')] in s)
      if ['say', gtext('pibo', 'pet')] not in sl:
        bad.append(('touch say', sl))
      return not bad, f'키우기 켠 동안 머리 터치 → 쓰다듬기 · 꺼져 있을 때 터치 무시 · 틀림 {bad}'
    check('파이보 머리 터치 → 쓰다듬기', c_touch)

    def c_buttons():
      bad = []
      B.post('/api/pet/mode', {'on': True})
      for b, what in (('b1', 'feed'), ('b2', 'play'), ('b3', 'sleep'), ('b4', 'wash')):
        t0 = B.get('/api/pet')[1]['last_input']['t']
        B.post('/api/fake/input', {'input': b})
        end = time.time() + 3
        li = {}
        while time.time() < end:
          li = B.get('/api/pet')[1]['last_input']
          if li['t'] != t0:
            break
          time.sleep(0.05)
        if li.get('act') != what:
          bad.append((b, li))
        time.sleep(0.3)
      return not bad, f'b1 밥 · b2 놀기 · b3 재우기 · b4 씻기 · 틀림 {bad}'
    check('piBrain 버튼 1~4 → 돌보기(키우기 켠 동안)', c_buttons)

    def c_buttons_stale():
      B.post('/api/pet/mode', {'on': False})
      time.sleep(0.3)
      t0 = B.get('/api/pet')[1]['last_input']['t']
      for b in ('b1', 'b4'):                               # 키우기 밖(처음 화면·픽셀 그림)에서 누른 버튼
        B.post('/api/fake/input', {'input': b})
      time.sleep(0.8)
      off_acted = B.get('/api/pet')[1]['last_input']['t'] != t0
      B.post('/api/pet/mode', {'on': True})
      time.sleep(1.0)
      li = B.get('/api/pet')[1]['last_input']
      fired = li['t'] != t0
      B.post('/api/pet/mode', {'on': False})
      return not off_acted and not fired, \
        f'꺼져 있을 때 누른 b1·b4 → 키우기에 들어가자마자 {"돌보기가 실행됨 (" + str(li) + ")" if fired else "무시"}' + \
        ' — 기기: ButtonWatcher.pop_presses 가 그동안 쌓인 눌림을 돌려준다(키우기 밖에서는 poll_inputs 를 안 불러 버리지 않음)'
    check('piBrain 키우기 밖에서 누른 버튼이 나중에 돌보기로 실행되지 않는다', c_buttons_stale)

    def c_lcd_redraw():
      bad = []
      B.post('/api/pet/mode', {'on': False})
      time.sleep(0.5)
      n0 = len(B.log())
      B.post('/api/pet/act', {'act': 'wash'})                # 키우기 밖에서 수치가 바뀌어도
      time.sleep(1.5)
      sl = B.log()[n0:]
      # 돌보기 API 자체의 반응 그림은 react_worker 가 그린다 — pet_loop 의 '수치 바뀜 다시 그리기' 만 본다(반응 뒤 추가 screen 없어야)
      loop_draws = [e for e in sl if e[0] == 'screen' and e[2] is None and e[1] not in ('happy', 'normal', 'sad', 'hungry', 'sleepy', 'sleep')]
      n1 = len(B.log())
      time.sleep(1.5)
      idle_off = [e for e in B.log()[n1:] if e[0] == 'screen']
      if idle_off:
        bad.append(('off redraw', idle_off))
      B.post('/api/pet/mode', {'on': True})
      time.sleep(1.0)
      n2 = len(B.log())
      time.sleep(2.0)
      idle_on = [e for e in B.log()[n2:] if e[0] == 'screen']
      if idle_on:
        bad.append(('on, nothing changed, redraw anyway', len(idle_on)))
      B.post('/api/pet/mode', {'on': False})
      return not bad, f'키우기 밖 1.5초 다시 그림 0 · 키우기 중 바뀐 것 없으면 2초 동안 0 · 틀림 {bad} {loop_draws[:0]}'
    check('piBrain LCD 는 키우기 화면일 때만, 바뀔 때만 다시 그린다', c_lcd_redraw)

    def c_lcd_pet_act_offmode():
      """키우기 밖(예: 픽셀 그림 중)에 /api/pet/act 가 오면 LCD 에 얼굴을 그리는지 — 화면은 키우기에서만 부른다(정보)"""
      B.post('/api/art/mode', {'on': True})
      n0 = len(B.log())
      B.post('/api/pet/act', {'act': 'wash'})
      sl = B.wait_log(n0, lambda s: any(e[0] == 'screen' for e in s), 1.0)
      B.post('/api/art/mode', {'on': False})
      drew = any(e[0] == 'screen' for e in sl)
      return True, f'정보: 픽셀 그림 중 /api/pet/act → LCD 얼굴 {"그림(키우기 밖 API 를 막지 않음 — 화면은 키우기에서만 부르므로 실사용 영향 없음)" if drew else "안 그림"}'
    check('(정보) 키우기 밖 돌보기 API 와 LCD', c_lcd_pet_act_offmode)

    # 혼잣말 — 같은 코드를 프로세스 안에서(IDLE_GAP·NEED_GAP 만 줄여) 돌린다
    def c_talk(dev):
      code = r'''
import sys, os, time, json, threading
repo, dev, tmp = sys.argv[1:4]
sys.argv = ['run_play.py']
sys.path.insert(0, repo + '/play')
import run_play as rp
from robot import FakeRobot
rp.DEVICE, rp.DATA_DIR = dev, tmp
rp.robot = FakeRobot(os.path.join(tmp, 'voice'), device=dev, speed=0.02)
rp.pet = rp.Pet(3, 5, 2, False, 'calm')
rp.IDLE_GAP, rp.NEED_GAP = 1.0, 1.5
threading.Thread(target=rp.react_worker, daemon=True).start()
threading.Thread(target=rp.pet_loop, daemon=True).start()
L = rp.robot.log
out = {}
def says(a, b): return [e[1] for e in L[a:b] if e[0] == 'say']
def moves(a, b): return [e[1] for e in L[a:b] if e[0] == 'motion']
time.sleep(1.5); out['off'] = says(0, len(L))          # 키우기 꺼져 있으면 혼잣말 없음
rp.pet_state.update(mode=True, face=rp.pet.face(), last_talk=time.monotonic())
a = len(L); time.sleep(0.6); out['early'] = says(a, len(L))   # IDLE_GAP 전에는 없음
time.sleep(2.0); out['idle'] = says(a, len(L)); out['idle_mv'] = moves(a, len(L)); out['say_state'] = rp.pet_state['say']['key']
with rp.pet_lock: rp.pet.hunger = 8
a = len(L); time.sleep(2.2); out['need'] = says(a, len(L)); out['need_mv'] = moves(a, len(L))
with rp.pet_lock: rp.pet.hunger = 3; rp.pet.sleepy = 5; rp.pet.sleeping = True
time.sleep(0.5); a = len(L); time.sleep(2.0); out['sleeping'] = says(a, len(L))
# 돌보기 직후 IDLE_GAP 동안은 혼잣말 없음
with rp.pet_lock: rp.pet.sleeping = False
r = rp.pet_act('wash'); a = len(L); time.sleep(0.7); out['after_act'] = [s for s in says(a, len(L))]
print(json.dumps(out, ensure_ascii=False))
'''
      def f():
        d = os.path.join(tmp, 'talk_' + dev)
        os.makedirs(d, exist_ok=True)
        r = subprocess.run([PY, '-c', code, REPOS[dev], dev, d], capture_output=True, text=True, timeout=60)
        if r.returncode:
          return False, r.stderr.strip()[-400:]
        o = json.loads(r.stdout.strip().splitlines()[-1])
        bad = []
        ip, ipat, hung = gtext(dev, 'idle_play'), gtext(dev, 'idle_pat'), gtext(dev, 'hungry')
        if o['off']:
          bad.append(('off', o['off']))
        if o['early']:
          bad.append(('early', o['early']))
        if o['idle'][:2] != [ip, ipat]:
          bad.append(('idle order', o['idle']))
        if o['say_state'] not in ('idle_play', 'idle_pat'):
          bad.append(('say state', o['say_state']))
        if dev == 'pibo' and not {'happy2', 'yes_h'} <= set(o['idle_mv']):
          bad.append(('idle motion', o['idle_mv']))
        if dev == 'pibrain' and o['idle_mv']:
          bad.append(('pibrain moved', o['idle_mv']))
        if hung not in o['need'] or o['need'].count(hung) > 2 or any(s in (ip, ipat) for s in o['need']):
          bad.append(('need', o['need']))
        if dev == 'pibo' and 'hey1' not in o['need_mv']:
          bad.append(('need motion', o['need_mv']))
        if o['sleeping']:
          bad.append(('talk while sleeping', o['sleeping']))
        if [s for s in o['after_act'] if s in (ip, ipat)]:
          bad.append(('idle right after act', o['after_act']))
        return not bad, f"혼잣말 {o['idle'][:2]} 동작 {o['idle_mv'][:3]} · 배고파 {o['need'][:2]} 동작 {o['need_mv'][:2]} · 자는 중 0 · 꺼짐 0 · 틀림 {bad}"
      return f
    check('키우기 혼잣말(IDLE_GAP)·필요 알림(NEED_GAP) — 파이보 말+동작', c_talk('pibo'))
    check('키우기 혼잣말·필요 알림 — piBrain 말만', c_talk('pibrain'))

    # ── 조종하기 ───────────────────────────────────────────────────────
    move_ids = [x['id'] for x in content['drive']['move']]
    holds = {x['id'] for x in content['drive']['motion'] if x.get('hold')}

    def wait_idle(a, timeout=5.0):
      end = time.time() + timeout
      while time.time() < end:
        s = a.get('/api/drive')[1]
        if not s['running']:
          return s
        time.sleep(0.03)
      return a.get('/api/drive')[1]

    def c_drive_each():
      bad = []
      for it in content['drive']['move'] + content['drive']['motion'] + [{'id': 'home'}]:
        wait_idle(P)
        n0 = len(P.log())
        st, r = P.post('/api/drive', {'id': it['id']})
        if st != 200 or not r.get('ok'):
          bad.append((it['id'], st, r))
          continue
        s = wait_idle(P)
        if s['running'] or s['error']:
          bad.append((it['id'], 'state', s))
        mv = [e[1] for e in P.log()[n0:] if e[0] == 'motion']
        if it['id'] == 'home':
          want = ['stop']
        elif it['id'] in move_ids or it['id'] in holds:
          want = [it['id']]
        else:
          want = [it['id'], 'stop']
        if mv != want:
          bad.append((it['id'], mv, 'want', want))
      return not bad, f'버튼 {len(move_ids)}+{len(content["drive"]["motion"])}+멈춤 — 동작 이름·끝나면 처음 자세(방향·hold 는 그대로) · 틀림 {bad[:3]}'
    check('조종하기 버튼마다 동작 · 처음 자세 규칙', c_drive_each)

    def c_drive_cancel():
      s = new_server('pibo', 'cancel', speed=1.0)
      a = s.api
      bad = []
      n0 = len(a.log())
      a.post('/api/drive', {'id': 'greeting'})
      time.sleep(0.3)
      st = a.get('/api/drive')[1]
      if not (st['running'] and st['id'] == 'greeting'):
        bad.append(('state while running', st))
      t1 = time.time()
      a.post('/api/drive', {'id': 'bow'})
      time.sleep(0.2)
      st2 = a.get('/api/drive')[1]
      if st2['id'] != 'bow':
        bad.append(('state after switch', st2))
      s2 = wait_idle(a, 6)
      took = time.time() - t1
      mv = [e[1] for e in a.log()[n0:] if e[0] == 'motion']
      if mv != ['greeting', 'bow', 'stop'] or s2['running']:
        bad.append(('switch', mv, s2))
      if took > 3.5:
        bad.append(('switch slow', round(took, 2)))
      # 걷다가 [멈춤]
      n1 = len(a.log())
      a.post('/api/drive', {'id': 'forward1'})
      time.sleep(0.3)
      a.post('/api/drive', {'id': 'home'})
      s3 = wait_idle(a, 4)
      mv = [e[1] for e in a.log()[n1:] if e[0] == 'motion']
      if mv != ['forward1', 'stop'] or s3['running'] or s3['id'] is not None:
        bad.append(('home', mv, s3))
      # 빨리 여러 번
      n2 = len(a.log())
      for i in ('hey1', 'no_h', 'bow', 'cheer1', 'look_l'):
        a.post('/api/drive', {'id': i})
        time.sleep(0.05)
      s4 = wait_idle(a, 6)
      mv = [e[1] for e in a.log()[n2:] if e[0] == 'motion']
      if s4['running'] or mv[-1:] != ['look_l'] or 'stop' in mv:
        bad.append(('spam', mv, s4))
      s.stop()
      servers.remove(s)
      return not bad, f'인사 중 꾸벅 → 끊고 꾸벅+처음 자세 · 걷다 멈춤 · 빨리 5번(마지막 hold) · 틀림 {bad}'
    check('조종하기 하던 동작 끊기 · /api/drive 상태', c_drive_cancel)

    def c_drive_pet():
      s = new_server('pibo', 'cancel', speed=1.0)
      a = s.api
      bad = []
      a.post('/api/pet/mode', {'on': True})
      a.post('/api/drive', {'id': 'handshaking'})
      time.sleep(0.2)
      if a.get('/api/pet')[1]['mode']:
        bad.append('pet mode not off')
      st1, _ = a.post('/api/pet/mode', {'on': True})
      st2, _ = a.post('/api/pet/act', {'act': 'wash'})
      if (st1, st2) != (409, 409):
        bad.append(('busy', st1, st2))
      a.post('/api/drive', {'id': 'home'})
      wait_idle(a)
      st3, _ = a.post('/api/pet/act', {'act': 'wash'})
      if st3 != 200:
        bad.append(('after', st3))
      s.stop()
      servers.remove(s)
      return not bad, f'조종 중 키우기 꺼짐 · 키우기 켜기·돌보기 409 · 끝나면 200 · 틀림 {bad}'
    check('조종하기와 키우기가 겹치지 않는다', c_drive_pet)

    def c_drive_look():
      """조종하기 눈 색 · 가슴 화면 표정(261222) — 동작을 끊지 않고, 나갈 때 끈다"""
      bad = []
      s = new_server('pibo', 'look', speed=1.0)
      a = s.api
      try:
        import re
        import numpy as np
        from PIL import Image
        d = json.load(open(os.path.join(PIBO, 'play', 'content.json'), encoding='utf-8'))['drive']
        src = open(os.path.join(PIBO, 'chat', 'tools.py'), encoding='utf-8').read()   # 색 값의 기준(대화 모델의 불빛 색)
        tools = [tuple(int(v) for v in re.search(f'"{k}": \\((\\d+), (\\d+), (\\d+)\\)', src).groups()) for k in ('빨강', '주황', '노랑', '초록', '파랑', '보라', '하양')]
        if [tuple(x['rgb']) for x in d['eye']] != tools:
          bad.append(('색 순서', [x['rgb'] for x in d['eye']]))
        n0 = len(a.log())
        for x in d['eye']:
          if a.post('/api/drive/look', {'what': 'eye', 'id': x['id']})[0] != 200:
            bad.append(x['id'])
        for x in d['face']:
          if a.post('/api/drive/look', {'what': 'face', 'id': x['id']})[0] != 200:
            bad.append(x['id'])
          st, png = a.get('/api/drive/face.png?id=' + x['id'], raw=True)
          im = np.array(Image.open(io.BytesIO(png)).convert('L'))
          if im.shape != (64, 128) or not 50 < (im > 128).sum() < 6000:
            bad.append(('그림', x['id'], im.shape))
        lg = a.log()[n0:]
        if [tuple(e[1]) for e in lg if e[0] == 'colour'] != tools:
          bad.append(('눈', lg))
        if [e[1] for e in lg if e[0] == 'screen_card'] != [x['id'] for x in d['face']]:
          bad.append(('화면', lg))
        a.post('/api/drive', {'id': 'greeting'})
        time.sleep(0.2)
        a.post('/api/drive/look', {'what': 'eye', 'id': 'red'})
        st = a.get('/api/drive')[1]
        if not st['running'] or st['eye'] != 'red' or st['face'] != d['face'][-1]['id']:
          bad.append(('동작 중', st))
        wait_idle(a, 6)
        n1 = len(a.log())
        a.post('/api/drive/look', {'what': 'face', 'id': 'off'})
        a.post('/api/drive/look', {'what': 'face', 'id': 'smile'})
        a.post('/api/drive/leave')
        lg = [tuple(tuple(v) if isinstance(v, list) else v for v in e[:2]) for e in a.log()[n1:]]
        if ('screen_card', 'clear') not in lg or ('colour', (0, 0, 0)) not in lg or not any(e[0] == 'network' for e in lg):
          bad.append(('나가기', lg))
        st = a.get('/api/drive')[1]
        if st['eye'] or st['face']:
          bad.append(('나간 뒤', st))
        for body in ({}, {'what': 'led', 'id': 'red'}, {'what': 'eye', 'id': 'pink'}, {'what': 'face'}):
          if a.post('/api/drive/look', body)[0] != 400:
            bad.append(('400', body))
        if B.post('/api/drive/look', {'what': 'eye', 'id': 'red'})[0] != 400:
          bad.append('pibrain')
      finally:
        s.stop()
        servers.remove(s)
      return not bad, f'눈 7색(다른 앱과 같은 색·순서) · 표정 4개 그림 · 동작 안 끊김 · 나가면 끔 · 잘못된 값 400 · 틀림 {bad}'
    check('조종하기 눈·화면', c_drive_look)

    def c_drive_bad():
      bad = []
      for body in ({'id': 'dance1'}, {'id': ''}, {}, {'id': 'stop'}):
        st, _ = P.post('/api/drive', body)
        if st != 400:
          bad.append(('pibo', body, st))
      for body in ({'id': 'forward1'}, {'id': 'greeting'}, {'id': 'home'}):
        st, _ = B.post('/api/drive', body)
        if st != 400:
          bad.append(('pibrain', body, st))
      if B.get('/api/drive')[1]['running']:
        bad.append('pibrain running')
      return not bad, f'파이보 없는 동작 400 · piBrain 모든 조종 400 · 틀림 {bad}'
    check('조종하기 잘못된 값 · piBrain 거절', c_drive_bad)

    def c_stop_state():
      """화면이 부르지 않는 시험용 경로(CLAUDE.md '남긴 것') — 돌기는 하는지만"""
      s = new_server('pibo', 'cancel', speed=1.0)
      a = s.api
      a.post('/api/drive', {'id': 'greeting'})
      time.sleep(0.3)
      st = a.get('/api/state')[1]
      t0 = time.time()
      r = a.post('/api/stop')
      wait_idle(a, 4)
      dt = time.time() - t0
      s.stop()
      servers.remove(s)
      return st.get('driving') is True and r[0] == 200 and dt < 1.0, f"/api/state {st} · /api/stop {r[0]} → 동작 끊김 {dt:.2f}초"
    check('/api/state · /api/stop (시험용)', c_stop_state)

    def c_motion_db():
      db = None
      try:
        import openpibo_models  # noqa: F401
        p = os.path.join(os.path.dirname(openpibo_models.__file__), 'models', 'motion_db.json')
        db = json.load(open(p))
        src = p
      except Exception:  # noqa: BLE001
        d = os.path.join(tmp, 'om')
        r = subprocess.run([PY, '-m', 'pip', 'download', '-q', 'openpibo-models==0.4.9', '--no-deps', '-d', d],
                           capture_output=True, text=True, timeout=180)
        whl = [f for f in (os.listdir(d) if os.path.isdir(d) else []) if f.endswith('.whl')]
        if r.returncode or not whl:
          return 'skip', 'openpibo_models 를 받지 못함 — 기기에서 동작 이름 확인 필요'
        z = zipfile.ZipFile(os.path.join(d, whl[0]))
        db = json.loads(z.read('openpibo_models/models/motion_db.json'))
        src = whl[0]
      stop = db['stop']['init']
      bad, legs = [], []
      import ast
      rp_src = open(os.path.join(PIBO, 'play', 'run_play.py'), encoding='utf-8').read()
      talk = ast.literal_eval(rp_src.split('TALK_MOTION = ', 1)[1].split('\n', 1)[0])
      rb_src = open(os.path.join(PIBO, 'kids', 'robot.py'), encoding='utf-8').read()
      face_mv = ast.literal_eval(rb_src.split("FACE_MOTION = ", 1)[1].split('\n', 1)[0])
      names = [x['id'] for x in content['drive']['move'] + content['drive']['motion']] + ['stop'] + list(talk.values())
      for nm in names + list(face_mv.values()):
        if nm not in db:
          bad.append(nm)
      for it in content['drive']['motion'] + [{'id': v} for v in talk.values()]:
        m = db.get(it['id'])
        if not m:
          continue
        fr = [m['init']] + [p['d'] for p in m.get('pos', [])]
        if any(f[k] != 999 and f[k] != stop[k] for f in fr for k in (0, 1, 6, 7)):
          legs.append(it['id'])
      face_legs = []
      for nm in face_mv.values():
        m = db.get(nm)
        if m:
          fr = [m['init']] + [p['d'] for p in m.get('pos', [])]
          if any(f[k] != 999 and f[k] != stop[k] for f in fr for k in (0, 1, 6, 7)):
            face_legs.append(nm)
      return not bad and not legs, f'{src}: 조종·혼잣말·얼굴 동작 {len(set(names) | set(face_mv.values()))}개 없음 {bad} · ' \
        f'다리·발 쓰는 조종/혼잣말 동작 {legs} · (정보) 키우기 얼굴 동작(PiboRobot.FACE_MOTION) 중 다리 쓰는 것 {face_legs}'
    check('조종·혼잣말 동작 이름이 motion_db 에 있고 다리·발을 안 쓴다', c_motion_db)

    # ── 픽셀 그림 ──────────────────────────────────────────────────────
    import numpy as np
    # 색표는 서버가 화면에 보내는 것(pixel.PALETTE)을 쓴다 — 태블릿이 칠한 색 번호와 LCD 색이 같은지 본다
    pal = [tuple(int(c.lstrip('#')[i:i + 2], 16) for i in (0, 2, 4)) for c in B.get('/api/content')[1]['art_palette']]

    def expect_img(w, h, cells):
      a = np.array([pal[c] for c in cells], np.uint8).reshape(h, w, 3)
      return np.kron(a, np.ones((320 // h, 240 // w, 1), np.uint8))

    def wait_lcd(a, want, timeout=2.0):
      end = time.time() + timeout
      img = None
      while time.time() < end:
        img = a.lcd()
        if img is not None and np.array_equal(np.array(img), want):
          return True, img
        time.sleep(0.05)
      return False, img

    def c_art_pibo():
      bad = []
      body = {'w': 12, 'h': 16, 'cells': [1] * 192, 'frames': [[1] * 192], 'steps': [], 'fps': 4}
      for path in ('/api/art/mode', '/api/art/show', '/api/art/play', '/api/art/replay', '/api/art/save'):
        st, r = P.post(path, dict(body, on=True))
        if st != 400:
          bad.append((path, st))
      info = []
      for m, path, b in (('POST', '/api/art/stop', {}), ('GET', '/api/art', None), ('POST', '/api/art/delete', {'id': '1'})):
        st, _ = P.req(m, path, b)
        info.append(f'{path}={st}')
      return not bad, f'그리기 API 5개 400 · 틀림 {bad} · (정보) 거절 안 하는 읽기·정리 API {info}'
    check('픽셀 그림 — 파이보는 거절', c_art_pibo)

    def c_art_show(w, h):
      def f():
        B.post('/api/art/mode', {'on': True})
        cells = [((i % w) + 2 * (i // w)) % 12 for i in range(w * h)]
        st, r = B.post('/api/art/show', {'w': w, 'h': h, 'cells': cells})
        if st != 200:
          return False, f'{st} {r}'
        ok, img = wait_lcd(B, expect_img(w, h, cells))
        if not ok:
          got = np.array(img) if img is not None else None
          return False, f'LCD 가 기대와 다름 size={None if img is None else img.size}' + \
            ('' if got is None else f' (0,0)={got[0, 0].tolist()} 기대 {pal[cells[0]]}')
        # 칸 경계(배율) — 마지막 픽셀과 다음 칸 첫 픽셀
        s = 240 // w
        g = np.array(img)
        edge_ok = tuple(g[0, s - 1]) == pal[cells[0]] and tuple(g[0, s]) == pal[cells[1]] and tuple(g[320 // h, 0]) == pal[cells[w]]
        return edge_ok, f'{w}x{h} → LCD 240x320 모든 픽셀이 PALETTE·한 칸 {s}px 와 같음'
      return f
    check('픽셀 그림 /api/art/show 12x16 → LCD', c_art_show(12, 16))
    check('픽셀 그림 /api/art/show 24x32 → LCD', c_art_show(24, 32))

    def c_art_show_bad():
      bad = []
      cases = [{'w': 12, 'h': 16, 'cells': [12] * 192}, {'w': 12, 'h': 16, 'cells': [-1] + [0] * 191},
               {'w': 12, 'h': 16, 'cells': [0] * 191}, {'w': 10, 'h': 10, 'cells': [0] * 100}, {'w': 12, 'h': 16, 'cells': ['a'] * 192},
               {'w': 12, 'h': 16}, {'w': 'x', 'h': 16, 'cells': [0] * 192}, {'h': 16, 'cells': [0] * 192},
               {'w': 16, 'h': 12, 'cells': [0] * 192}, {'w': 24, 'h': 32, 'cells': [0] * 192}, {'w': 12, 'h': 16, 'cells': [None] * 192}]
      for c in cases:
        st, _ = B.post('/api/art/show', c)
        if st != 400:
          bad.append((list(c), st))
      okc = B.post('/api/art/show', {'w': 12, 'h': 16, 'cells': ['3'] * 192})[0]
      return not bad, f'{len(cases)}가지 잘못된 값 400 · 틀림 {bad} · (정보) 문자열 숫자 "3" → {okc}'
    check('픽셀 그림 /api/art/show 잘못된 값', c_art_show_bad)

    def c_art_play():
      bad = []
      fa, fb = [3] * 192, [6] * 192
      for fps in (2, 4, 8):
        for k in (2, 3, 4):
          st, _ = B.post('/api/art/play', {'w': 12, 'h': 16, 'frames': ([fa, fb] * 2)[:k], 'fps': fps})
          if st != 200:
            bad.append((fps, k, st))
      for body in ({'frames': [fa] * 5, 'fps': 4}, {'frames': [fa, fb], 'fps': 3}, {'frames': [fa, fb], 'fps': '4'},
                   {'frames': [], 'fps': 4}, {'frames': [fa, [1] * 10], 'fps': 4}):
        st, _ = B.post('/api/art/play', dict(body, w=12, h=16))
        if st != 400:
          bad.append(('bad', body.get('fps'), len(body['frames']), st))
      B.post('/api/art/play', {'w': 12, 'h': 16, 'frames': [fa, fb], 'fps': 8})
      seen = set()
      end = time.time() + 1.5
      while time.time() < end:
        img = B.lcd()
        seen.add(img.getpixel((5, 5)))
        time.sleep(0.04)
      if not ({pal[3], pal[6]} <= seen):
        bad.append(('alternate', seen))
      if B.get('/api/art')[1]['playing'] != 'play':
        bad.append(('state', B.get('/api/art')[1]['playing']))
      B.post('/api/art/stop')
      time.sleep(0.3)
      a1 = B.lcd().getpixel((5, 5))
      same = True
      for _ in range(8):
        time.sleep(0.06)
        same = same and B.lcd().getpixel((5, 5)) == a1
      if not same or B.get('/api/art')[1]['playing'] is not None:
        bad.append(('stop', same, B.get('/api/art')[1]['playing']))
      # 재생 중 칠하면(show) 재생이 멈춘다
      B.post('/api/art/play', {'w': 12, 'h': 16, 'frames': [fa, fb], 'fps': 8})
      time.sleep(0.3)
      B.post('/api/art/show', {'w': 12, 'h': 16, 'cells': [9] * 192})
      ok, _ = wait_lcd(B, expect_img(12, 16, [9] * 192))
      time.sleep(0.4)
      if not ok or B.lcd().getpixel((5, 5)) != pal[9] or B.get('/api/art')[1]['playing'] is not None:
        bad.append('show during play')
      return not bad, f'2~4장 × 빠르기 2·4·8 200 · 잘못된 값 5가지 400 · 두 장이 번갈아 · 멈춤 · 칠하면 재생 멈춤 · 틀림 {bad}'
    check('픽셀 그림 움직이는 그림 /api/art/play · stop', c_art_play)

    def c_art_replay():
      bad = []
      steps = [[i, (i % 11) + 1] for i in range(0, 192, 3)]
      final = [0] * 192
      for i, c in steps:
        final[i] = c
      st, _ = B.post('/api/art/replay', {'w': 12, 'h': 16, 'steps': steps})
      if st != 200:
        bad.append(('st', st))
      time.sleep(0.4)
      p1 = B.get('/api/art')[1]['playing']
      mid = np.array(B.lcd())
      if p1 != 'replay':
        bad.append(('playing', p1))
      end = time.time() + 7
      while time.time() < end and B.get('/api/art')[1]['playing']:
        time.sleep(0.1)
      took_ok = B.get('/api/art')[1]['playing'] is None
      ok, _ = wait_lcd(B, expect_img(12, 16, final), 1.0)
      if not ok or not took_ok:
        bad.append(('final', ok, took_ok))
      if np.array_equal(mid, expect_img(12, 16, final)):
        bad.append('no intermediate')
      for body in ({'steps': [['a', 1]]}, {'steps': [[1]]}, {'steps': [None]}):
        st, _ = B.post('/api/art/replay', dict(body, w=12, h=16))
        if st != 400:
          bad.append(('bad', body, st))
      st, _ = B.post('/api/art/replay', {'w': 12, 'h': 16, 'steps': [[99999, 3], [0, 99]]})
      st2, _ = B.post('/api/art/replay', {'w': 12, 'h': 16, 'steps': []})
      if (st, st2) != (200, 200):
        bad.append(('range/empty', st, st2))
      B.post('/api/art/stop')
      return not bad, f'순서대로 약 4초 → 다 그린 그림 · 중간 장면 · 잘못된 step 400 · 범위 밖은 건너뜀 · 틀림 {bad}'
    check('픽셀 그림 다시 보기 /api/art/replay', c_art_replay)

    def c_art_replay_interrupt():
      """다시 보기 중 새 요청이 오면 바로 끊는다(run_play.py 주석 '새 요청이 오면 재생·다시 보기를 끊는다')"""
      out, bad = [], []
      for steps in ([], [[0, 3]], [[0, 3], [1, 4], [2, 5]]):
        B.post('/api/art/mode', {'on': True})
        B.post('/api/art/stop')
        time.sleep(0.2)
        B.post('/api/art/replay', {'w': 12, 'h': 16, 'steps': steps})
        time.sleep(0.15)
        t0 = time.time()
        B.post('/api/art/show', {'w': 12, 'h': 16, 'cells': [8] * 192})
        ok, _ = wait_lcd(B, expect_img(12, 16, [8] * 192), 6.0)
        dt = time.time() - t0
        out.append(f'step {len(steps)}개 → 칠한 그림이 LCD 에 {dt:.1f}초 뒤')
        if not ok or dt > 0.6:
          bad.append(len(steps))
      end = time.time() + 6
      while time.time() < end and B.get('/api/art')[1]['playing']:
        time.sleep(0.1)
      return not bad, ' · '.join(out) + ' (기대 0.6초 안)'
    check('픽셀 그림 다시 보기 중 칠하면 바로 끊긴다', c_art_replay_interrupt)

    def c_art_gallery():
      bad = []
      shutil.rmtree(os.path.join(SB.data_dir, 'p', '1', 'art'), ignore_errors=True)
      n0 = len(B.log())
      st, r = B.post('/api/art/save', {'w': 12, 'h': 16, 'fps': 8, 'frames': [[1] * 192, [2] * 192], 'steps': [[[0, 1]], []], 'lang': 'ko'})
      if st != 200 or r['id'] != '1' or len(r['items']) != 1:
        bad.append(('first', st, r.get('id')))
      sl = B.wait_log(n0, lambda s: ['say', gtext('pibrain', 'art_done')] in s)
      if ['sound', 'tada'] not in sl or ['say', gtext('pibrain', 'art_done')] not in sl:
        bad.append(('praise', sl))
      g = B.get('/api/art/get?id=1')[1]
      if g.get('frames') != [[1] * 192, [2] * 192] or g.get('steps') != [[[0, 1]], []] or g.get('fps') != 8 or g.get('w') != 12:
        bad.append(('get', {k: g.get(k) for k in ('w', 'fps', 'steps')}))
      for i in range(2, 31):
        st, r = B.post('/api/art/save', {'w': 24, 'h': 32, 'frames': [[i % 12] * 768]})
        if st != 200 or r['id'] != str(i):
          bad.append(('save', i, st, r.get('id')))
          break
      st, r = B.post('/api/art/save', {'w': 12, 'h': 16, 'frames': [[5] * 192]})
      if st != 409:
        bad.append(('31st', st))
      st, r = B.post('/api/art/save', {'id': '7', 'w': 12, 'h': 16, 'frames': [[5] * 192]})
      if st != 200 or r['id'] != '7' or B.get('/api/art/get?id=7')[1].get('frames') != [[5] * 192]:
        bad.append(('overwrite full', st))
      items = B.get('/api/art')[1]['items']
      ids = [x['id'] for x in items]
      if len(items) != 30 or ids != [str(i) for i in range(30, 0, -1)] or any('steps' in x for x in items):
        bad.append(('list', len(items), ids[:3]))
      if B.req('GET', '/api/art/get?id=abc')[0] != 400 or B.req('GET', '/api/art/get?id=99')[0] != 404 or B.req('GET', '/api/art/get')[0] not in (400, 422):
        bad.append('get bad')
      st, r = B.post('/api/art/delete', {'id': '30'})
      if st != 200 or len(r['items']) != 29:
        bad.append(('delete', st))
      if B.post('/api/art/delete', {'id': '30'})[0] != 404 or B.post('/api/art/delete', {'id': '../x'})[0] != 400:
        bad.append('delete bad')
      st, r = B.post('/api/art/save', {'w': 12, 'h': 16, 'frames': [[5] * 192]})
      if st != 200 or len(r['items']) != 30:
        bad.append(('save after delete', st, r.get('id')))
      st, r = B.post('/api/art/save', {'id': '999', 'w': 12, 'h': 16, 'frames': [[5] * 192]})   # 없는 id = 새것 → 가득 → 409
      if st != 409:
        bad.append(('unknown id when full', st))
      for body in ({'w': 12, 'h': 16, 'frames': [[12] * 192]}, {'w': 12, 'h': 16, 'frames': [[0] * 192] * 5},
                   {'w': 12, 'h': 16, 'frames': [[0] * 192], 'steps': [[['x', 1]]]}):
        if B.post('/api/art/save', dict(body, id='1'))[0] != 400:
          bad.append(('save bad', list(body)))
      return not bad, f'저장·칭찬(tada+말)·불러오기·30장·31번째 409·가득할 때 덮어쓰기·목록 순서·지우기·잘못된 값 · 틀림 {bad}'
    check('픽셀 그림 그림첩 저장·목록·불러오기·지우기·30장 한도', c_art_gallery)

    def c_art_mode():
      bad = []
      end = time.time() + 6
      while time.time() < end and B.get('/api/art')[1]['playing']:
        time.sleep(0.1)
      B.post('/api/pet/mode', {'on': True})
      B.post('/api/art/mode', {'on': True})
      if B.get('/api/pet')[1]['mode']:
        bad.append('pet still on')
      B.post('/api/art/play', {'w': 12, 'h': 16, 'frames': [[3] * 192, [6] * 192], 'fps': 8})
      time.sleep(0.3)
      n0 = len(B.log())
      B.post('/api/art/mode', {'on': False})
      time.sleep(0.4)
      if ['network'] not in B.log()[n0:]:
        bad.append('no IP screen')
      if B.get('/api/art')[1]['playing'] is not None:
        bad.append(('still playing', B.get('/api/art')[1]['playing']))
      a1 = B.lcd().getpixel((5, 5))
      time.sleep(0.4)
      if B.lcd().getpixel((5, 5)) != a1:
        bad.append('LCD still changing after off')
      return not bad, f'들어가면 키우기 끔 · 나가면 재생 멈춤 + IP 화면 · 틀림 {bad}'
    check('픽셀 그림 /api/art/mode', c_art_mode)

    for s in list(servers):
      s.stop()
      servers.remove(s)

    # ── 화면(playwright) ─────────────────────────────────────────────
    def static_ide(repo, port):
      h = lambda *a, **k: QuietHandler(*a, directory=os.path.join(repo, 'ide'), **k)  # noqa: E731
      srv = http.server.ThreadingHTTPServer(('0.0.0.0', port), h)
      threading.Thread(target=srv.serve_forever, daemon=True).start()
      ide_srv.append(srv)

    if not shutil.which('node'):
      report(True, '화면: node 없음 — 건너뜀', skip=True)
    else:
      host = lan_ip()
      for dev, repo in REPOS.items():
        static_ide(repo, PORTS['ide_' + dev])
        s = new_server(dev, 'ui_' + dev, preset={'hunger': 3, 'mood': 5, 'sleepy': 3}, ide=PORTS['ide_' + dev])
        url = f'http://{host}:{s.port}/?ide={PORTS["ide_" + dev]}'
        start_n = _n[0] + 1
        env = dict(os.environ)
        r = subprocess.run(['node', os.path.join(HERE, 'play_check.js'), dev, url, str(start_n)],
                           capture_output=True, text=True, timeout=600, env=env)
        for line in r.stdout.splitlines():
          print(line, flush=True)
          parts = line.split(' ', 2)
          if len(parts) >= 2 and parts[0].startswith('F-PLAY-'):
            num = int(parts[0][7:])
            RESULTS.append((num, parts[1], parts[2] if len(parts) > 2 else ''))
            _n[0] = max(_n[0], num)
        if r.returncode not in (0, 1) or 'F-PLAY-' not in r.stdout:
          report(False, f'화면 {dev}: node 실패 {r.returncode} {r.stderr.strip()[-600:]}')
        s.stop()
        servers.remove(s)
  finally:
    for s in servers:
      s.stop()
    for srv in ide_srv:
      srv.shutdown()
    shutil.rmtree(tmp, ignore_errors=True)

  fails = [x for x in RESULTS if x[1] == 'FAIL']
  print(f'\n로봇 놀이 기능 조사: {len(RESULTS)}개 — OK {sum(1 for x in RESULTS if x[1] == "OK")} · FAIL {len(fails)} · SKIP {sum(1 for x in RESULTS if x[1] == "SKIP")}')
  sys.exit(1 if fails else 0)


class QuietHandler(http.server.SimpleHTTPRequestHandler):
  """IDE(80) 대신 — ko2en.js·pibo-art.js·글꼴. 기기 IDE 처럼 CORS 를 모두 허용한다(글꼴은 다른 포트에서 받는다)"""
  def end_headers(self):
    self.send_header('Access-Control-Allow-Origin', '*')
    super().end_headers()

  def log_message(self, *a):
    pass

  def handle(self):
    try:
      super().handle()
    except (BrokenPipeError, ConnectionResetError):
      pass


if __name__ == '__main__':
  main()
