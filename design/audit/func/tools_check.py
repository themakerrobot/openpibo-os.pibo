"""도구 기능 전수 검사 — 버튼·탭·동작마다 실제로 돌려 결과가 맞는지 본다(화면이 뜨는지만이 아니라).

  $PY design/audit/func/tools_check.py ../openpibo-os.pibrain      # 파이보 리포에서

파이보 도구(tools/run_tools.py · lib.py)와 PiBrain 도구(tools/run_tools.py)를 가짜 장치(fakehw/)로 띄워
  1) 서버: 소켓·REST 로 모든 기능을 부르고 가짜 장치 기록(서보 명령·소리·녹음·LED·LCD 그림)·돌려받은 값을 맞춰 본다
  2) 화면: tools_ui.js(playwright)가 모든 버튼·타일·탭을 눌러 본다(한/영)
결과는 F-TOOLS-<n>(파이보) · F-BTOOLS-<n>(PiBrain) OK|FAIL. 하나라도 FAIL 이면 끝 코드 1.
FTOOLS_KEEP=1 이면 임시 폴더(서버 기록)를 남긴다. FTOOLS_ONLY=pibo|pibrain|ui 로 일부만.
"""
import os, sys, json, time, glob, subprocess, io, re
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from ftools_lib import Srv, Sock, FakeMCU, ck, finish, lan_ip, PIBO, HERE, PY
import requests
import numpy as np
import cv2

BRAIN = os.path.abspath(sys.argv[1]) if len(sys.argv) > 1 else None
ONLY = os.environ.get('FTOOLS_ONLY', '')
P = 'F-TOOLS'
B = 'F-BTOOLS'


def wave_ok(w):
  """도구 [음성] 파형(openpibo/modules/wavebars.py) — 막대 150개, 가장 큰 칸이 1(소리가 없으면 0)"""
  return isinstance(w, dict) and len(w.get('bars') or []) == 150 and w['sec'] > 0 and 0 <= min(w['bars']) and max(w['bars']) in (0.0, 1.0)

def jpeg(b):
  if isinstance(b, str):
    import base64
    b = base64.b64decode(b)
  return cv2.imdecode(np.frombuffer(b, np.uint8), cv2.IMREAD_COLOR)


def servo_moves(srv, since):
  return [a for a in srv.bins('servo', since) if a and a[0] == 'move']


# ═════════════════════════════════════════════════════════════════════
# 파이보 도구 — 서버
# ═════════════════════════════════════════════════════════════════════
def pibo_server():
  def prep(home):
    with open(os.path.join(home, '.pibo_volume'), 'w') as f:
      f.write('35')
  s = Srv(PIBO, 19310, prepare=prep).start()
  try:
    _pibo_server(s)
  finally:
    probs = s.problems()
    ck(f'{P}-API', not probs, '도구가 실제 openpibo 에 없는 이름·틀린 인자로 부름: ' + json.dumps(probs[:6], ensure_ascii=False) if probs else '서명·속성 불일치 0')
    s.cleanup()


def _pibo_server(s):
  c = Sock(s)
  st = c.wait('onoff', lambda d: d is True, timeout=15)
  vs = c.wait('vision_state', lambda d: d.get('key') == 'vs_ready', timeout=20)
  ck(f'{P}-1', st is True and vs and vs.get('face') and vs.get('detect') and vs.get('camera'),
     f'접속하면 onoff=True · vision_state vs_ready {vs}')
  # 새 화면이 붙으면 바로 상태를 받는다
  c2 = Sock(s)
  ok = c2.wait('onoff', lambda d: d is True, timeout=5) and c2.wait('vision_state', timeout=5) and c2.wait('voice_state', timeout=5) is not None
  ck(f'{P}-2', ok, '나중에 붙은 화면도 연결됨·카메라 상태·목소리 상태를 바로 받는다')
  c2.close()

  # ── [동작] 모터 ──────────────────────────────────────────────
  m = s.mark()
  for i in range(10):
    c.emit('set_motor', {'idx': i, 'pos': 30 - i})
  writes = lambda: [a for a in s.bins('servo', m) if a[0] == 'write']
  end = time.time() + 6      # 명령마다 servo 를 세 번 띄운다 — 느린 컴퓨터에서는 1초가 넘는다
  while len(writes()) < 10 and time.time() < end:
    time.sleep(0.1)
  time.sleep(0.3)
  w = [a for a in s.bins('servo', m) if a[0] == 'write']
  sp = [a for a in s.bins('servo', m) if a[0] == 'speed']
  ac = [a for a in s.bins('servo', m) if a[0] == 'accelerate']
  ck(f'{P}-3', [a[1:] for a in w] == [[str(i), str((30 - i) * 10)] for i in range(10)] and len(sp) == 10 and len(ac) == 10,
     f'set_motor 0~9 → servo write n pos*10 (+speed 50, accel 0) {w[:3]}…')

  m = s.mark()
  for d in ({'idx': 2, 'pos': 200}, {'idx': 3, 'pos': -200}, {'idx': 10, 'pos': 5}, {'idx': -1, 'pos': 5},
            {'idx': 4, 'pos': 'abc'}, {'idx': '5', 'pos': '12'}, {'idx': 6, 'pos': 999}, 'x', None):
    c.emit('set_motor', d)
  time.sleep(1.0)
  w = [a[1:] for a in s.bins('servo', m) if a[0] == 'write']
  ck(f'{P}-4', w == [['2', '800'], ['3', '-800'], ['5', '120'], ['6', '800']],
     f'범위 자르기(±80)·없는 모터/글자는 버림·숫자 글자는 받음 → {w}')

  m = s.mark()
  c.emit('set_motors', {'pos_lst': [999, 999, -80, 999, 0, 0, 999, 999, 200, 999]})
  c.emit('set_motors', {'pos_lst': [1, 2, 3]})
  c.emit('set_motors', {'pos_lst': [0] * 9 + ['a']})
  time.sleep(0.8)
  mv = servo_moves(s, m)
  ck(f'{P}-5', len(mv) == 1 and mv[0][1:] == ['9990', '9990', '-800', '9990', '0', '0', '9990', '9990', '800', '9990', '1000'],
     f'set_motors: 999(그대로)는 그대로 넘김·200 은 80 으로·길이 틀림/글자는 버림 → {mv}')

  # ── [동작] 표 ────────────────────────────────────────────────
  def table(timeout=5):
    i = c.n()
    c.emit('disp_motion')
    d = c.wait('disp_motion', lambda d: 'table' in d, since=i, timeout=timeout)
    return d['table'] if d else None
  c.emit('init_frame'); time.sleep(0.3)
  c.emit('set_motors', {'pos_lst': [0, 0, -80, 0, 0, 0, 0, 0, 80, 0]}); time.sleep(0.2)
  c.emit('add_frame', 0)
  c.emit('set_motors', {'pos_lst': [10, 0, -80, 0, 0, 0, 0, 0, 80, 0]}); time.sleep(0.2)
  c.emit('add_frame', 16.1 * 1000)           # 16100.000000000002
  c.emit('set_motors', {'pos_lst': [20, 0, -80, 0, 0, 0, 0, 0, 80, 0]}); time.sleep(0.2)
  c.emit('add_frame', 32.3 * 1000)           # 32299.999999999996
  time.sleep(0.4)
  t = table()
  ck(f'{P}-6', t and [f['seq'] for f in t] == [0, 16100, 32300] and [f['d'][0] for f in t] == [0, 10, 20],
     f'add_frame 시간(초×1000)을 반올림(16.1→16100, 32.3→32300)·정렬 {t and [f["seq"] for f in t]}')
  c.emit('set_motors', {'pos_lst': [15, 0, -80, 0, 0, 0, 0, 0, 80, 0]}); time.sleep(0.2)
  c.emit('add_frame', 16100); time.sleep(0.3)
  t = table()
  ck(f'{P}-7', t and len(t) == 3 and t[1]['d'][0] == 15, '같은 시간이면 그 줄을 바꾼다([추가·수정])')
  c.emit('delete_frame', 16.1 * 1000); time.sleep(0.3)
  t = table()
  ck(f'{P}-8', t and [f['seq'] for f in t] == [0, 32300], f'delete_frame(16.1×1000) 이 그 줄을 지운다 {t and [f["seq"] for f in t]}')
  for bad in (None, 'x', float('nan')):
    try:
      c.emit('delete_frame', bad)
    except Exception:
      pass
  time.sleep(0.3)
  ck(f'{P}-9', table() is not None, '잘못된 시간(None·글자·NaN)으로 delete_frame/add_frame 해도 서버가 산다')

  # 실행(반복 2) — 0초 줄은 처음 자세(1초), 그 뒤 줄마다 시간 간격
  c.emit('init_frame'); time.sleep(0.2)
  c.emit('set_motors', {'pos_lst': [0, 0, -80, 0, 0, 0, 0, 0, 80, 0]}); time.sleep(0.1)
  c.emit('add_frame', 0)
  c.emit('set_motors', {'pos_lst': [30, 0, -80, 0, 0, 0, 0, 0, 80, 0]}); time.sleep(0.1)
  c.emit('add_frame', 300)
  c.emit('set_motors', {'pos_lst': [-30, 0, -80, 0, 0, 0, 0, 0, 80, 0]}); time.sleep(0.1)
  c.emit('add_frame', 600)
  time.sleep(0.3)
  m = s.mark(); t0 = time.time()
  c.emit('play_frame', '2')
  time.sleep(3.2)
  mv = servo_moves(s, m)
  exp = [['0', '0', '-800', '0', '0', '0', '0', '0', '800', '0', '1000'],
         ['300', '0', '-800', '0', '0', '0', '0', '0', '800', '0', '300'], ['-300', '0', '-800', '0', '0', '0', '0', '0', '800', '0', '300'],
         ['300', '0', '-800', '0', '0', '0', '0', '0', '800', '0', '300'], ['-300', '0', '-800', '0', '0', '0', '0', '0', '800', '0', '300']]
  ck(f'{P}-10', [a[1:] for a in mv] == exp, f'[실행] 반복 2: 처음 자세 1초 + (300ms·300ms)×2 → servo move {[a[1:2] + a[-1:] for a in mv]}')
  # 정지: 한 바퀴 도는 중 stop → 남은 줄을 안 보낸다
  c.emit('set_motors', {'pos_lst': [0, 0, -80, 0, 0, 0, 0, 0, 80, 0]}); time.sleep(0.2)
  m = s.mark()
  c.emit('play_frame', 5)
  time.sleep(1.45)
  c.emit('stop_frame')
  time.sleep(1.5)
  mv = servo_moves(s, m)
  ck(f'{P}-11', 2 <= len(mv) <= 3, f'[정지] 가 다음 줄부터 멈춘다(반복 5 = 11번 보낼 것을 {len(mv)}번에서 멈춤)')
  m = s.mark()
  c.emit('play_frame', 'abc'); time.sleep(1.5)
  n_abc = len(servo_moves(s, m))
  m = s.mark(); c.emit('play_frame', 0); time.sleep(2.6)
  n_zero = len(servo_moves(s, m))
  ck(f'{P}-12', n_abc == 0 and n_zero == 3, f'반복 횟수 글자 → 무시({n_abc}) · 0 → 1번으로({n_zero}, 기대 3)')
  # 도는 중에 다시 [실행] · [정지] 직후 [실행] — 앞 동작이 남아 두 동작의 서보 명령이 섞이지 않는다(261221)
  for cid, stop_first, why in (('12b', False, '도는 중에 [실행] 을 또 누름'), ('12c', True, '[정지] 직후 바로 [실행]')):
    c.emit('play_frame', 5); time.sleep(1.4)
    if stop_first:
      c.emit('stop_frame'); time.sleep(0.05)
    m = s.mark(); c.emit('play_frame', 1); time.sleep(3)
    mv = servo_moves(s, m)
    got = [a[1:] for a in mv]
    # 새 동작 3줄. 멈추기 직전에 이미 띄운 앞 동작 한 줄은 허용한다(servo 가 따로 뜨는 프로세스라 새 첫 줄보다 조금 늦게 적힐 수 있다)
    ok = any(g == exp[:3] for g in (got, got[1:], got[:1] + got[2:]))
    ck(f'{P}-{cid}', ok, f'{why} → 새 동작 한 번(3줄)만 나간다 {[a[1:2] + a[-1:] for a in mv]}')
  # 빈 표 실행 → 오류 없이 아무것도 안 함
  c.emit('init_frame'); time.sleep(0.2)
  m = s.mark(); c.emit('play_frame', 1); time.sleep(1.2)
  ck(f'{P}-13', not servo_moves(s, m) and table() == [], '빈 표 [실행] 은 서보 명령 없음')

  # ── [동작] 내 동작 저장·불러오기·지우기 ──────────────────────
  c.emit('set_motors', {'pos_lst': [0, 0, -80, 0, 0, 0, 0, 0, 80, 0]}); time.sleep(0.1)
  c.emit('add_frame', 0)
  c.emit('set_motors', {'pos_lst': [40, 0, -80, 0, 0, 0, 0, 0, 80, 0]}); time.sleep(0.1)
  c.emit('add_frame', 500); time.sleep(0.3)
  i = c.n()
  c.emit('add_motion', '춤 하나')
  rec = c.wait('disp_motion', lambda d: 'record' in d, since=i)
  mm = json.load(open(s.homef('mymotion.json')))
  ck(f'{P}-14', rec and '춤 하나' in rec['record'] and mm.get('춤 하나') == {'init_def': 1, 'init': [0, 0, -80, 0, 0, 0, 0, 0, 80, 0],
     'pos': [{'d': [40, 0, -80, 0, 0, 0, 0, 0, 80, 0], 'seq': 500}]}, f'[저장] → mymotion.json {mm.get("춤 하나")}')
  i = c.n(); c.emit('add_motion', '   '); c.emit('add_motion', None); time.sleep(0.4)
  ck(f'{P}-15', not c.since(i, 'disp_motion') and list(json.load(open(s.homef('mymotion.json')))) == ['춤 하나'], '빈 이름 저장은 무시')
  c.emit('init_frame'); time.sleep(0.2)
  i = c.n(); c.emit('load_motion', '춤 하나')
  t = c.wait('disp_motion', lambda d: 'table' in d, since=i)
  ck(f'{P}-16', t and [f['seq'] for f in t['table']] == [0, 500] and t['table'][1]['d'][0] == 40, '[불러오기] 저장한 동작 → 표')
  i = c.n(); c.emit('load_motion', '없는이름')
  t2 = c.wait('disp_motion', lambda d: 'table' in d, since=i)
  ck(f'{P}-17', t2 and [f['seq'] for f in t2['table']] == [0, 500], '없는 이름 불러오기는 표 그대로')
  # 예제 동작(화면의 sample_motions 29개)이 실제 motion_db 에 다 있는지
  js = open(os.path.join(PIBO, 'tools/static/index.js'), encoding='utf-8').read()
  import re
  samples = re.findall(r"'([a-z0-9_]+)'", js.split('const sample_motions = [')[1].split('];')[0])
  missing, empty = [], []
  for n in samples:
    i = c.n(); c.emit('init_frame'); time.sleep(0.05)
    i = c.n(); c.emit('load_motion', n)
    t = c.wait('disp_motion', lambda d: 'table' in d, since=i, timeout=3)
    if not t:
      missing.append(n)
    elif not t['table']:
      empty.append(n)
  dbsrc = 'motion_db(wheel)' if glob.glob(os.path.join(PIBO, 'openpibo', 'openpibo_models-*.whl')) else 'motion_db(가짜 — 바퀴 파일 없음)'
  ck(f'{P}-18', not missing and not empty, f'예제 동작 {len(samples)}개를 불러오면 표가 찬다({dbsrc}) 빈 것 {empty} 없음 {missing}')
  # 예제 동작을 불러와 [실행] 하면 라이브러리(Motion.set_motion — 블록·체험 앱)와 같은 서보 명령이 나가야 한다.
  # motion_db 에서 init_def 가 0 인데 init 이 적혀 있는 동작(인사 greeting 등)은 처음 자세로 가지 않는다
  import zipfile
  whl = glob.glob(os.path.join(PIBO, 'openpibo', 'openpibo_models-*.whl'))
  if whl:
    db = json.loads(zipfile.ZipFile(whl[0]).read('openpibo_models/models/motion_db.json'))
    diverge = []
    for n in ('greeting', 'yes_h', 'cheer1', 'wave1'):
      c.emit('init_frame'); time.sleep(0.1)
      i = c.n(); c.emit('load_motion', n); t = c.wait('disp_motion', lambda d: 'table' in d, since=i)
      d = db[n]
      lib_first = d['init'] if d.get('init_def') == 1 else None   # set_motion_raw: init_def==1 일 때만 처음 자세
      tool_first = t['table'][0]['d'] if t and t['table'] and t['table'][0]['seq'] == 0 else None
      if (lib_first is None) != (tool_first is None):
        diverge.append(f"{n}(init_def={d.get('init_def')}: 라이브러리 처음 자세 {'있음' if lib_first else '없음'} · 도구 표 0초 줄 {'있음' if tool_first else '없음'})")
    c.emit('init_frame'); time.sleep(0.1)
    ck(f'{P}-18b', not diverge, '예제 동작을 불러온 표가 라이브러리 실행과 같다(처음 자세 유무) ' + (' / '.join(diverge) if diverge else ''))
  # 예제 동작에 0초 줄 없이 999 가 든 첫 줄이 있으면 표 클릭 시 999 를 그대로 보낸다 — 실행은 되는지
  c.emit('init_frame'); time.sleep(0.1)
  i = c.n(); c.emit('delete_motion', '춤 하나')
  r = c.wait('disp_motion', lambda d: 'record' in d, since=i)
  ck(f'{P}-19', r is not None and '춤 하나' not in r['record'] and '춤 하나' not in json.load(open(s.homef('mymotion.json'))), '[지우기] 이름 하나')
  c.emit('add_frame', 0); c.emit('add_motion', 'a'); c.emit('add_motion', 'b'); time.sleep(0.4)
  i = c.n(); c.emit('reset_motion')
  r = c.wait('disp_motion', lambda d: 'record' in d, since=i)
  ck(f'{P}-20', r is not None and r['record'] == {} and json.load(open(s.homef('mymotion.json'))) == {}, '[모두 지우기]')

  # ── 내보내기·가져오기 ────────────────────────────────────────
  c.emit('add_motion', 'x1'); time.sleep(0.4)
  r = requests.get(s.url('/export_motion/all'))
  ok_all = r.status_code == 200 and 'x1' in r.json()
  r1 = requests.get(s.url('/export_motion/x1'))
  r2 = requests.get(s.url('/export_motion/없음'))
  ck(f'{P}-21', ok_all and r1.status_code == 200 and list(r1.json()) == ['x1'] and r2.status_code == 500 and r2.json().get('result') == 'motion_not_found',
     f'내보내기 all {r.status_code} · 하나 {r1.status_code} · 없는 이름 {r2.status_code} {r2.text[:60]}')
  good = {'g1': {'init_def': 1, 'init': [0, 0, -80, 0, 0, 0, 0, 0, 80, 0], 'pos': [{'d': [200, 0, 0, 0, 0, 0, 0, 0, 0, 999], 'seq': 700}]}}
  i = c.n()
  r = requests.post(s.url('/import_motion'), files={'data': ('m.json', json.dumps(good), 'application/json')})
  rec = c.wait('disp_motion', lambda d: 'record' in d and 'g1' in d['record'], since=i)
  saved = json.load(open(s.homef('mymotion.json')))
  ck(f'{P}-22', r.status_code == 200 and rec and saved.get('g1', {}).get('pos', [{}])[0].get('d', [None])[0] == 80 and saved['g1']['pos'][0]['d'][9] == 999 and 'x1' in saved,
     f'가져오기(맞는 파일) → 200·합침·값 자름(200→80, 999 그대로) {r.status_code}')
  bads = [b'not json', json.dumps({'a': {'pos': [{'d': [0] * 9, 'seq': 1}]}}).encode(), json.dumps([1, 2]).encode(), json.dumps({}).encode(),
          json.dumps({'a': {'init_def': 1, 'init': [0] * 10, 'pos': [{'d': [0] * 10, 'seq': 'x'}]}}).encode(), b'{' + b' ' * (2 * 1024 * 1024 + 10) + b'}']
  codes = []
  for b in bads:
    r = requests.post(s.url('/import_motion'), files={'data': ('m.json', b, 'application/json')})
    codes.append((r.status_code, (r.json() if r.headers.get('content-type', '').startswith('application/json') else {}).get('result')))
  ck(f'{P}-23', all(cd == (400, 'motion_file_invalid') for cd in codes) and json.load(open(s.homef('mymotion.json'))) == saved,
     f'틀린 파일 6가지 → 400 motion_file_invalid · 저장 파일 그대로 {codes}')
  os.remove(s.homef('mymotion.json'))
  r = requests.get(s.url('/export_motion/all'))
  ck(f'{P}-24', r.status_code == 500 and r.json().get('result') == 'motion_export_none', f'저장 파일이 없을 때 내보내기 → motion_export_none {r.status_code}')

  # ── [카메라] 기능 타일 ────────────────────────────────────────
  tpl = open(os.path.join(PIBO, 'tools/templates/index.html'), encoding='utf-8').read()
  opts = re.findall(r'<option value="([A-Za-z_]+)" data-key="v_', tpl)
  exp = {'camera': '', 'grayscale': '', 'canny': '', 'cartoon': '', 'sketch_rgb': '', 'detail': '', 'edgePreservingFilter': '',
         'qr': 'hello-qr(QRCODE)', 'face': 'Female, 27, happy', 'face_landmark': '42cm/CC', 'object': 'cup(87%)',
         'hand': 'Victory(0.91)', 'pose': 'left_hand_up', 'marker': 'id:7 20.0cm', 'face_id': '?'}
  c.emit('vision_sleep', 'off')
  c.emit('marker_length', 2)
  base = None
  bad = []
  imgs = {}
  for v in opts:
    c.emit('detect', v)
    time.sleep(0.6)
    i = c.n()
    d = c.wait('stream', since=i, timeout=4)
    d = c.wait('stream', since=i + 1, timeout=4) or d   # 바꾼 뒤 둘째 장
    if not d:
      bad.append((v, 'no stream')); continue
    img = jpeg(d['img'])
    imgs[v] = img
    if img is None or img.shape[:2] != (240, 320):
      bad.append((v, 'img', None if img is None else img.shape)); continue
    if d['data'] != exp.get(v, '<없는 기대값>'):
      bad.append((v, d['data']))
  ck(f'{P}-25', not bad and set(opts) == set(exp), f'타일 {len(opts)}개마다 stream 그림(320x240 JPEG)·결과 글자 {bad or "모두 맞음"}')
  diff = [v for v in ('grayscale', 'canny', 'cartoon', 'sketch_rgb', 'detail', 'edgePreservingFilter', 'qr', 'face', 'object', 'hand', 'pose', 'marker')
          if v in imgs and 'camera' in imgs and int((np.abs(imgs[v].astype(int) - imgs['camera'].astype(int)).max(axis=2) > (8 if v in ('detail', 'edgePreservingFilter') else 40)).sum()) < 100]
  ck(f'{P}-26', not diff, f'필터·인식 타일은 그림이 바뀐다(그대로인 것: {diff})')
  c.emit('detect', 'marker'); c.emit('marker_length', '5'); time.sleep(0.8)
  i = c.n(); d = c.wait('stream', lambda d: d['data'] == 'id:7 50.0cm', since=i, timeout=4)
  c.emit('marker_length', 'abc'); c.emit('marker_length', 1e9); time.sleep(0.8)
  i = c.n(); d2 = c.wait('stream', since=i, timeout=4)
  ck(f'{P}-27', d is not None and d2 and d2['data'] == 'id:7 1000.0cm', f'[마커 길이] 5 → 50.0cm, 글자는 무시, 1e9 → 100 으로 자름 ({d2 and d2["data"]})')
  i = c.n(); c.emit('disp_vision'); dv = c.wait('disp_vision', since=i)
  ck(f'{P}-28', dv == 'marker', f'disp_vision 은 지금 기능 {dv}')
  c.emit('vision_sleep', 'on'); time.sleep(1.2)
  i = c.n(); time.sleep(2.0)
  ck(f'{P}-29', not c.since(i, 'stream'), 'vision_sleep on(탭 가림) → stream 멈춤')
  c.emit('vision_sleep', 'off'); time.sleep(1.5)
  ck(f'{P}-30', bool(c.since(i, 'stream')), 'vision_sleep off → 다시 보냄')
  c.emit('detect', 'face'); time.sleep(1.0)
  r = requests.get(s.url('/download_img'))
  im = jpeg(r.content) if r.status_code == 200 else None
  ck(f'{P}-31', r.status_code == 200 and r.headers.get('content-type') == 'image/jpeg' and im is not None and im.shape[:2] == (480, 640),
     f'[사진 저장] /download_img → 640x480 JPEG(인식 표시 포함) {r.status_code} {None if im is None else im.shape}')

  # ── 얼굴 구분 REST ─────────────────────────────────────────
  c.emit('detect', 'face_id'); time.sleep(1.0)
  j = requests.get(s.url('/face/list')).json()
  ck(f'{P}-32', j.get('ready') and j['names'] == [] and j['threshold'] == 0.4, f'/face/list 처음 {j}')
  j = requests.post(s.url('/face/train'), json={'name': '  '}).json()
  ck(f'{P}-33', j['ok'] is False and j['msg'] == 'face_err_name', f'이름 없이 등록 → face_err_name {j["msg"]}')
  s.set(person='A')
  j1 = requests.post(s.url('/face/train'), json={'name': '민수'}).json()
  j2 = requests.post(s.url('/face/train'), json={'name': '민수'}).json()
  db = json.load(open(s.homef('code/facedb')))
  ck(f'{P}-34', j1['ok'] and j1['msg'] == 'face_trained' and j1['count'] == 1 and j2['count'] == 2 and j2['names'] == [{'name': '민수', 'count': 2}]
     and db.get('format') == 'openpibo-facedb' and db['names'] == ['민수', '민수'] and len(db['vectors'][0]) == 256,
     f'[등록] 두 번 → 2장 · /home/pi/code/facedb(JSON) 저장 {j2["names"]}')
  time.sleep(1.2)
  i = c.n(); d = c.wait('stream', since=i, timeout=4)
  s.set(person='B'); time.sleep(1.2)
  i = c.n(); d2 = c.wait('stream', since=i + 1, timeout=4)
  ck(f'{P}-35', d and re.fullmatch(r'민수 0\.\d\d', d['data']) and d2 and d2['data'].startswith('? '), f'구분 결과: 등록한 사람 {d and d["data"]} · 모르는 사람 {d2 and d2["data"]}')
  s.set(faces=[])
  j = requests.post(s.url('/face/train'), json={'name': '철수'}).json()
  ck(f'{P}-36', j['ok'] is False and j['msg'] == 'face_err_noface', f'얼굴 없을 때 등록 → face_err_noface {j["msg"]}')
  s.set(faces=[[220, 120, 420, 360]])
  ths = [requests.post(s.url('/face/threshold'), json={'value': v}).json() for v in (0.75, 5, 0.01, 'abc')]
  ck(f'{P}-37', [t['threshold'] for t in ths[:3]] == [0.75, 0.8, 0.1] and ths[3]['msg'] == 'face_err_threshold',
     f'[기준] 0.75 · 5→0.8 · 0.01→0.1 · 글자→face_err_threshold {[t["threshold"] for t in ths]}')
  ex = requests.get(s.url('/face/export'))
  ck(f'{P}-38', ex.status_code == 200 and 'facedb.json' in ex.headers.get('content-disposition', '') and json.loads(ex.content)['names'] == ['민수', '민수'],
     '[내보내기] facedb.json')
  requests.post(s.url('/face/delete'), json={'name': '민수'})
  j = requests.get(s.url('/face/list')).json()
  ok_del = j['names'] == [] and json.load(open(s.homef('code/facedb')))['names'] == []
  j = requests.post(s.url('/face/import'), data=ex.content).json()
  ok_imp = j['ok'] and j['msg'] == 'face_imported' and j['names'] == [{'name': '민수', 'count': 2}]
  bad_files = [b'not json', json.dumps({'format': 'openpibo-facedb', 'model': 'dlib', 'names': [], 'vectors': []}).encode(),
               json.dumps({'format': 'openpibo-facedb', 'model': 'face-reidentification-retail-0095', 'names': ['a'], 'vectors': []}).encode()]
  rs = [requests.post(s.url('/face/import'), data=b).json() for b in bad_files]
  j = requests.get(s.url('/face/list')).json()
  ck(f'{P}-39', ok_del and ok_imp and all(r['ok'] is False and r['msg'] == 'face_err_file' for r in rs) and j['names'] == [{'name': '민수', 'count': 2}],
     f'[지우기]·[가져오기]·틀린 파일 3가지 → face_err_file·목록 그대로 {[r["msg"] for r in rs]}')
  requests.post(s.url('/face/delete'), json={'name': '*'})
  ck(f'{P}-40', requests.get(s.url('/face/list')).json()['names'] == [], '[모두 지우기]')

  # ── USB 카메라 ───────────────────────────────────────────────
  c.emit('detect', 'camera')
  s.set(usb=['USB 2.0 PC Cam'])
  i = c.n(); c.emit('cam_list'); L = c.wait('cam_list', since=i)
  ck(f'{P}-41', L == {'list': [{'cam': 0, 'name': ''}, {'cam': 1, 'name': 'USB 2.0 PC Cam'}], 'cur': 0}, f'cam_list {L}')
  m = s.mark(); i = c.n(); c.emit('cam_select', {'cam': 1}); r = c.wait('cam_select', since=i)
  time.sleep(1.2)
  usb_reads = s.calls('UsbCam.read', m)
  ck(f'{P}-42', r == {'ok': True, 'cam': 1} and len(usb_reads) >= 2 and any(x.get('op') == 'stop' for x in s.log(m) if x['k'] == 'picam'),
     f'cam_select 1 → USB 로 바꿈·보드 카메라 놓음 {r} reads={len(usb_reads)}')
  i = c.n(); c.emit('cam_select', {'cam': 2}); r = c.wait('cam_select', since=i)
  ck(f'{P}-43', r and r['ok'] is False and r['cam'] == 1 and 'not found' in r['error'], f'없는 cam2 → 그대로 + 두 말 오류 {r}')
  i = c.n(); c.emit('cam_select', {'cam': 0}); r = c.wait('cam_select', since=i)
  i = c.n(); c.emit('cam_list'); L = c.wait('cam_list', since=i)
  ck(f'{P}-44', r == {'ok': True, 'cam': 0} and L and L['cur'] == 0, f'보드 카메라로 되돌림 {r}')

  # ── [음성] ───────────────────────────────────────────────────
  i = c.n(); c.emit('voice_warm')
  a = c.wait('voice_state', lambda d: d == 'loading', since=i); b = c.wait('voice_state', lambda d: d == 'ready', since=i)
  ck(f'{P}-45', a and b, '[음성] 탭 열기(voice_warm) → loading → ready')
  i = c.n(); c.emit('voice_warm'); time.sleep(0.5)
  ck(f'{P}-46', not c.since(i, 'voice_state'), '이미 올라왔으면 voice_warm 무시')
  bad = []
  for v in ('m1', 'm2', 'm3', 'm4', 'm5', 'f1', 'f2', 'f3', 'f4', 'f5'):
    m = s.mark(); i = c.n()
    c.emit('tts', {'text': f'안녕 {v}', 'voice_type': v})
    r = c.wait('tts_status', since=i)
    calls = s.calls('SpeechOnDevice.tts', m)
    time.sleep(0.4)
    plays = s.bins('play', m); mix = s.bins('amixer', m)
    if not (r and r['ok'] and calls and calls[0]['voice'] == v and calls[0]['lang'] == 'na' and calls[0]['filename'] == '/home/pi/myaudio/tts.wav'
            and plays and plays[0][-1] == '/home/pi/myaudio/tts.wav' and mix and mix[0][-1] == '61%'):
      bad.append((v, r, calls[:1], mix[:1]))
  ck(f'{P}-47', not bad, f'목소리 10가지 말하기 → SpeechOnDevice.tts(voice, lang=na) → play · 소리 크기는 .pibo_volume 35 → amixer 61% {bad[:2]}')
  # '다 말했어요' 는 다 말한 뒤에 · 이어 누르면 앞 말과 겹치지 않아야(같은 tts.wav 를 덮어쓴다)
  s.set(play_sec=1.5)
  m = s.mark(); i = c.n()
  c.emit('tts', {'text': '첫째', 'voice_type': 'f1'}); r1 = c.wait('tts_status', since=i, timeout=8); t_done = time.time()
  c.emit('tts', {'text': '둘째', 'voice_type': 'f1'}); c.wait('tts_status', since=i + 1, timeout=8)
  time.sleep(3.6)
  s.set(play_sec=0.05)
  lg = s.log(m)
  starts = [r['t'] for r in lg if r['k'] == 'bin' and r['bin'] == 'play']
  ends = [r['t'] for r in lg if r['k'] == 'bin_end' and r['bin'] == 'play']
  ck(f'{P}-47b', len(starts) == 2 and len(ends) == 2 and t_done >= ends[0] - 0.1 and starts[1] >= ends[0] - 0.1,
     f"[말하기] 첫 말 재생 {(ends[0] - starts[0]) if ends and starts else -1:.2f}s 인데 '다 말했어요'(tts_done)는 재생 시작 {(t_done - starts[0]) if starts else -1:.2f}s 뒤 · "
     f"둘째 말 재생이 첫 말 끝나기 {(ends[0] - starts[1]) if len(starts) > 1 and ends else 0:.2f}s 전에 시작(같은 tts.wav 를 덮어쓰며 겹침)")
  evil = 'a"; touch /home/pi/pwned; echo "$(id)'
  m = s.mark(); i = c.n()
  c.emit('tts', {'text': evil, 'voice_type': 'espeak'})
  r = c.wait('tts_status', since=i)
  es = s.bins('espeak', m)
  ck(f'{P}-48', r and r['ok'] and es == [['-w', '/home/pi/myaudio/tts.wav', '--', evil]] and not os.path.exists(s.homef('pwned')),
     f'espeak 는 인자 목록으로(따옴표·; 가 명령이 안 됨) {es}')
  i = c.n(); c.emit('tts', {'text': 'x', 'voice_type': 'main'}); r = c.wait('tts_status', since=i)
  ck(f'{P}-49', r and r['ok'] is False and r['error'] == 'tts_err_voice', f'없는 목소리 → tts_err_voice {r}')
  m = s.mark(); i = c.n(); c.emit('tts_stop'); r = c.wait('tts_status', since=i)
  ck(f'{P}-50', r and r.get('stopped') and ['pkill', 'play'] in s.bins('sudo', m), f'[정지] → sudo pkill play · tts_stopped {r}')
  s.set(tts_fail=True)
  i = c.n(); c.emit('tts', {'text': 'x', 'voice_type': 'f1'}); r = c.wait('tts_status', since=i)
  s.set(tts_fail=False)
  ck(f'{P}-51', r and r['ok'] is False and 'fake tts failure' in r['error'], f'합성 실패 → 오류 글 {r}')
  # 녹음
  s.set(rec_speed=0.05)
  m = s.mark(); i = c.n(); c.emit('mic', {'time': 3}); r = c.wait('mic', since=i, timeout=6)
  time.sleep(0.3)
  ar = s.bins('arecord', m); pl = s.bins('play', m)
  ck(f'{P}-52', r == '' and ar and ar[0][ar[0].index('-d') + 1] == '4' and pl and pl[-1][-1] == '/home/pi/myaudio/mic.wav' and os.path.getsize(s.homef('myaudio/mic.wav')) > 44,
     f'[녹음] 3초 → arecord -d 4(앞 0.3초 버림용 +1)·mic.wav·한 번 들려줌 {ar[:1]}')
  m = s.mark(); i = c.n(); c.emit('mic', {'time': 99}); r = c.wait('mic', since=i, timeout=8)
  ar = s.bins('arecord', m)
  m2 = s.mark(); i2 = c.n(); c.emit('mic', {'time': 'abc'}); r2 = c.wait('mic', since=i2, timeout=3)
  ck(f'{P}-53', ar and ar[0][ar[0].index('-d') + 1] == '31' and r2 == '' and not s.bins('arecord', m2),
     f'녹음 시간 99 → 30초로 자름 · 글자 → 녹음 안 함 {ar[:1]}')
  m = s.mark(); c.emit('mic_replay', {}); time.sleep(0.4)
  ck(f'{P}-54', any(a[-1] == '/home/pi/myaudio/mic.wav' for a in s.bins('play', m)), '[다시 듣기] → play mic.wav')
  s.set(mic_missing=True)
  i = c.n(); c.emit('mic', {'time': 1}); r = c.wait('mic', since=i, timeout=5)
  s.set(mic_missing=False)
  ck(f'{P}-55', r == '', f'마이크 없음(arecord 실패) → 화면에 끝 알림 {r!r}')
  # 음성 인식
  s.set(stt_text='안녕하세요 파이보', listen_sec=0.3)
  i = c.n(); c.emit('stt', {'time': 10})
  r = c.wait('stt_result', since=i, timeout=8)
  states = [e[2] for e in c.since(i, 'stt_state')]
  wv = [e[2] for e in c.since(i, 'wave')]
  ck(f'{P}-56W', len(wv) == 1 and wave_ok(wv[0]), f'받아쓰기 뒤 파형 {str(wv)[:120]}')
  ck(f'{P}-56', r == {'ok': True, 'text': '안녕하세요 파이보'} and states == ['loading', 'listening'], f'[말해 보기] 처음 → loading·listening·결과 {states} {r}')
  m = s.mark(); i = c.n(); c.emit('stt', {'time': 10}); r = c.wait('stt_result', since=i, timeout=8)
  ck(f'{P}-57', r and r['ok'] and [e[2] for e in c.since(i, 'stt_state')] == ['listening'] and s.calls('SpeechToText.listen', m) == [{'timeout': 10, 'filename': '/home/pi/.tmp_stt.wav', 'end_silence': 0.8}],
     '두 번째는 모델을 다시 안 올림 · listen(timeout=10)')
  s.set(listen_fail=True)
  i = c.n(); c.emit('stt', {'time': 10}); r = c.wait('stt_result', since=i, timeout=8)
  s.set(listen_fail=False)
  ck(f'{P}-58', r == {'ok': False, 'error': 'stt_error'}, f'듣기 실패 → stt_error {r}')
  # 마이크 잠금: 녹음 중 [말해 보기]·듣는 중 [녹음] 은 무시
  s.set(rec_speed=0.5, listen_sec=1.5)
  m = s.mark(); i = c.n()
  c.emit('mic', {'time': 2}); time.sleep(0.2); c.emit('stt', {'time': 10})
  c.wait('mic', since=i, timeout=8); time.sleep(0.5)
  a1 = len(s.calls('SpeechToText.listen', m)); r1 = c.since(i, 'stt_result')
  m = s.mark(); i = c.n()
  c.emit('stt', {'time': 10}); time.sleep(0.2); c.emit('mic', {'time': 1})
  c.wait('stt_result', since=i, timeout=8); time.sleep(0.5)
  a2 = len(s.bins('arecord', m))
  s.set(rec_speed=0.05, listen_sec=0.3)
  ck(f'{P}-59', a1 == 0 and not r1 and a2 == 0, f'마이크 잠금: 녹음 중 듣기 {a1}번 · 듣는 중 녹음 {a2}번(둘 다 0 이어야)')
  # 소리 크기 파일
  for val, want in (('abc', '88%'), (None, '88%'), ('100', '100%'), ('0', '40%')):
    p = s.homef('.pibo_volume')
    if val is None:
      os.path.exists(p) and os.remove(p)
    else:
      open(p, 'w').write(val)
    m = s.mark(); i = c.n(); c.emit('tts', {'text': 'v', 'voice_type': 'f1'}); c.wait('tts_status', since=i)
    got = s.bins('amixer', m)
    if not got or got[0][-1] != want:
      ck(f'{P}-60', False, f'.pibo_volume={val!r} → amixer {got} (기대 {want})'); break
  else:
    ck(f'{P}-60', True, '.pibo_volume 읽기: 글자·없음 → 80(88%) · 100 → 100% · 0 → 40%')
  c.close()


def pibo_init_fail():
  s = Srv(PIBO, 19311, env={'FAKEHW_INIT_FAIL': '1'}).start()
  try:
    c = Sock(s)
    st = c.wait('onoff', timeout=6)
    err = c.wait('init_error', timeout=8)
    i = c.n(); c.emit('onoff'); err2 = c.wait('init_error', since=i, timeout=4)
    ck(f'{P}-61', st is False and err and 'motion_db' in err and err2, f'로봇 준비 실패 → onoff False + init_error 이유 {err!r}')
    c.emit('set_motor', {'idx': 1, 'pos': 1}); c.emit('tts', {'text': 'x', 'voice_type': 'f1'}); time.sleep(0.4)
    r = requests.post(s.url('/import_motion'), files={'data': ('m.json', b'{}', 'application/json')})
    ck(f'{P}-62', r.status_code == 503 and requests.get(s.url('/face/list')).json()['ready'] is False and requests.get(s.url('/download_img')).status_code == 503,
       '준비 전·실패 상태에서 각 기능은 오류 없이 무시/503')
    c.close()
  finally:
    s.cleanup()


def pibo_corrupt_and_board_fail():
  def prep(home):
    open(os.path.join(home, 'mymotion.json'), 'w').write('{"a": {"pos": [')   # 쓰다 만 파일
  s = Srv(PIBO, 19312, prepare=prep, ctl={'board_cam_fail': True}).start()
  try:
    c = Sock(s)
    c.wait('onoff', lambda d: d is True, timeout=15)
    vs = c.wait('vision_state', lambda d: d.get('key') == 'vs_ready', timeout=20)
    bad = glob.glob(s.homef('mymotion.json.bad-*'))
    i = c.n(); c.emit('disp_motion'); d = c.wait('disp_motion', since=i)
    c.emit('add_frame', 0); c.emit('add_motion', 'new'); time.sleep(0.5)
    ck(f'{P}-63', len(bad) == 1 and open(bad[0]).read() == '{"a": {"pos": [' and d['record'] == {} and list(json.load(open(s.homef('mymotion.json')))) == ['new'],
       f'깨진 mymotion.json → .bad-날짜로 옮겨 두고 빈 것으로 시작 · 새로 저장해도 옮긴 파일 남음 {bad}')
    ck(f'{P}-64', vs and vs['camera'] is False and vs['error'] and vs['detect'] and vs['face'],
       f'보드 카메라 실패 → 오류 남기고 인식 모델은 올림 {vs}')
    s.set(usb=['USB Camera'])
    c.emit('vision_sleep', 'off')
    i = c.n(); c.emit('cam_select', {'cam': 1}); r = c.wait('cam_select', since=i)
    st = c.wait('vision_state', lambda d: d.get('camera') and not d.get('error'), since=i, timeout=4)
    d = c.wait('stream', since=i, timeout=5)
    ck(f'{P}-65', r == {'ok': True, 'cam': 1} and st and d is not None, f'보드 카메라 없이 USB 고르면 화면 시작 {r}')
    r = requests.get(s.url('/download_img'))
    ck(f'{P}-66', r.status_code == 200, f'USB 카메라로 [사진 저장] {r.status_code}')
    c.close()
  finally:
    s.cleanup()


# ═════════════════════════════════════════════════════════════════════
# PiBrain 도구 — 서버(REST)
# ═════════════════════════════════════════════════════════════════════
def lcd(s):
  p = os.path.join(s.w, 'lcd.png')
  return cv2.imread(p) if os.path.exists(p) else None


def pibrain_server():
  def prep(home):
    open(os.path.join(home, '.pibo_volume'), 'w').write('35')
  s = Srv(BRAIN, 19320, prepare=prep).start()
  try:
    _pibrain_server(s)
  finally:
    probs = s.problems()
    ck(f'{B}-API', not probs, '도구가 실제 openpibo 에 없는 이름·틀린 인자로 부름: ' + json.dumps(probs[:6], ensure_ascii=False) if probs else '서명·속성 불일치 0')
    s.cleanup()


def get(s, path, **k):
  r = requests.get(s.url(path), timeout=k.pop('timeout', 15), **k)
  try:
    return r.json()
  except ValueError:
    return r


def _pibrain_server(s):
  ck(f'{B}-1', requests.get(s.url('/')).status_code == 200 and get(s, '/health') == {'ok': True}, '첫 화면 200 · /health')
  t0 = time.time()
  while time.time() - t0 < 10 and not any(r['k'] == 'lcd' and r.get('op') == 'init' for r in s.log()):
    time.sleep(0.2)
  # LED
  m = s.mark()
  rs = [get(s, f'/led?r={r}&g={g}&b={b}') for r, g, b in ((255, 0, 0), (0, 255, 0), (12, 34, 56))]
  rbad = [get(s, '/led?r=300&g=0&b=0'), get(s, '/led?r=-1&g=0&b=0')]
  roff = get(s, '/led_off')
  leds = [r['rgb'] for r in s.log(m) if r['k'] == 'led']
  ck(f'{B}-2', all(r == {'ok': True} for r in rs) and roff == {'ok': True} and leds == [[255, 0, 0], [0, 255, 0], [12, 34, 56], [0, 0, 0]]
     and all(r['ok'] is False and '0~255' in r['error'] for r in rbad), f'LED 켜기·끄기·범위 밖 오류 {leds} {rbad}')
  # 버튼(SSE)
  import threading
  evs = []
  def sse():
    try:
      with requests.get(s.url('/button_stream'), stream=True, timeout=12) as r:
        for line in r.iter_lines():
          if line.startswith(b'data: '):
            evs.append(json.loads(line[6:]))
            if len(evs) >= 4:
              return
    except Exception as e:
      evs.append({'err': str(e)})
  th = threading.Thread(target=sse, daemon=True); th.start()
  time.sleep(0.8)
  s.set(buttons=[2]); time.sleep(0.4); s.set(buttons=[]); time.sleep(0.4)
  s.set(buttons=[4]); time.sleep(0.03); s.set(buttons=[]); time.sleep(0.4)   # 30ms 짧은 눌림
  th.join(6)
  presses = [p for e in evs for p in e.get('press', [])]
  ck(f'{B}-3', evs and evs[0].get('state') == {'1': 'off', '2': 'off', '3': 'off', '4': 'off'} and presses == [2, 4]
     and any(e.get('state', {}).get('2') == 'on' for e in evs), f'버튼 SSE: 처음 상태·눌림 2·짧은 눌림 4 {presses} ({len(evs)} 이벤트)')
  # 카메라
  r = get(s, '/camera?d=on')
  time.sleep(1.2)
  cap = requests.get(s.url('/capture.jpg'))
  im = jpeg(cap.content) if cap.status_code == 200 else None
  L = lcd(s)
  ck(f'{B}-4', r == {'ok': True} and im is not None and im.shape[:2] == (320, 240) and L is not None and L.shape[:2] == (320, 240),
     f'카메라 켜기 → LCD 에 카메라 그림 · [모니터 화면에 보기] JPEG {None if im is None else im.shape}')
  exp = {'camera': '', 'grayscale': '', 'canny': '', 'edgePreservingFilter': '', 'cartoon': '', 'sketch_rgb': '', 'detail': '',
         'qr': 'hello-qr(QRCODE)', 'face': 'Female, 27, happy', 'face_landmark': '42cm/CC', 'object': 'cup(87%)',
         'hand': 'Victory(0.91)', 'pose': 'left_hand_up', 'marker': 'id:7 50.0cm', 'face_id': '?'}
  tpl = open(os.path.join(BRAIN, 'tools/templates/index.html'), encoding='utf-8').read()
  import re
  types_ = re.findall(r"setVision\('([A-Za-z_]+)'", tpl)
  bad = []
  for v in types_:
    get(s, f'/vision_type?t={v}&ml=5')
    t0 = time.time(); res = None
    while time.time() - t0 < 6:
      res = get(s, '/vision_result')['result']
      if res == exp.get(v):
        break
      time.sleep(0.3)
    if res != exp.get(v):
      bad.append((v, res))
  ck(f'{B}-5', not bad and set(types_) == set(exp), f'기능 {len(types_)}개 /vision_type → /vision_result {bad or "모두 맞음"}')
  get(s, '/vision_type?t=marker&ml=2.5'); time.sleep(1.0)
  ck(f'{B}-6', get(s, '/vision_result')['result'] == 'id:7 25.0cm', '[마커 길이] 적용 2.5 → 25.0cm')
  # 얼굴 구분
  get(s, '/vision_type?t=face_id'); time.sleep(0.8)
  s.set(person='A')
  j = requests.post(s.url('/face/train'), json={'name': '영희'}).json()
  time.sleep(1.0)
  res = get(s, '/vision_result')['result']
  ck(f'{B}-7', j['ok'] and j['count'] == 1 and res == '영희 0.00' and json.load(open(s.homef('code/facedb')))['names'] == ['영희'],
     f'얼굴 등록 → 구분 결과 {res}')
  ex = requests.get(s.url('/face/export')).content
  rs = [requests.post(s.url('/face/threshold'), json={'value': 0.3}).json()['threshold'], requests.post(s.url('/face/import'), data=b'xx').json()['msg']]
  requests.post(s.url('/face/delete'), json={'name': '*'})
  j = requests.post(s.url('/face/import'), data=ex).json()
  ck(f'{B}-8', rs == [0.3, 'face_err_file'] and j['msg'] == 'face_imported' and j['names'] == [{'name': '영희', 'count': 1}], f'기준·가져오기·틀린 파일 {rs} {j["msg"]}')
  # 카메라 고르기
  s.set(usb=['USB 2.0 PC Cam'])
  L = get(s, '/cam_list')
  r1 = get(s, '/cam_select?n=1'); time.sleep(0.8)
  r2 = get(s, '/cam_select?n=2'); r3 = get(s, '/cam_select?n=0'); r4 = get(s, '/cam_select?n=10')
  ck(f'{B}-9', L == {'list': [{'cam': 0, 'name': ''}, {'cam': 1, 'name': 'USB 2.0 PC Cam'}], 'cur': 0} and r1 == {'ok': True, 'cam': 1}
     and r2['ok'] is False and r3 == {'ok': True, 'cam': 0} and r4['ok'] is False, f'cam_list·select {r1} {r2.get("error", "")[:40]} {r3}')
  # 카메라 켜진 채 LCD 글자·처음으로 → 카메라가 LCD 를 쓰고 있다
  rr = get(s, '/oled_reset')
  ck(f'{B}-10', rr == {'ok': False, 'error': 'err_camera_on'}, f'카메라 켜진 채 [로봇 화면 처음으로] → err_camera_on {rr}')
  r = get(s, '/camera?d=off')
  cap = requests.get(s.url('/capture.jpg'))
  ck(f'{B}-11', r == {'ok': True}, f'카메라 끄기 {r}')
  # 얼굴 등록 — 카메라 꺼짐
  j = requests.post(s.url('/face/train'), json={'name': 'x'}).json()
  ck(f'{B}-12', j['msg'] == 'face_err_camera', f'카메라 꺼진 채 얼굴 등록 → face_err_camera {j["msg"]}')
  s.set(board_cam_fail=True)
  r = get(s, '/camera?d=on')
  s.set(board_cam_fail=False)
  ck(f'{B}-13', r['ok'] is False and 'Input/output' in r['error'] and get(s, '/camera?d=on')['ok'] and get(s, '/camera?d=off')['ok'],
     f'보드 카메라 실패 → ok False 이유 · 다시 켜면 됨 {r}')
  # LCD
  m = s.mark()
  r = get(s, '/oled_text?text=' + requests.utils.quote('가나다\n둘째 줄') + '&x=10&y=10&size=30&r=255&g=0&b=0&bg_r=0&bg_g=0&bg_b=255')
  time.sleep(0.3)
  L = lcd(s)
  red = (L[:, :, 2] > 200) & (L[:, :, 0] < 80) if L is not None else None
  rows = np.where(red.any(axis=1))[0] if red is not None else []
  ck(f'{B}-14', r == {'ok': True} and L is not None and tuple(L[300, 200]) == (255, 0, 0) and red.sum() > 50 and len(rows) and rows.max() - rows.min() > 45,
     f'[화면에 보내기] 파랑 바탕·빨강 글자 두 줄 → LCD 그림 {r} 빨강 {0 if red is None else int(red.sum())}px 줄높이 {len(rows) and int(rows.max() - rows.min())}')
  r = get(s, '/oled_clear?bg_r=0&bg_g=255&bg_b=0'); time.sleep(0.2)
  L = lcd(s)
  ck(f'{B}-15', r == {'ok': True} and L is not None and (L == (0, 255, 0)).all(), '[화면 지우기] 초록 바탕 전체')
  r = get(s, '/oled_text?text=' + requests.utils.quote('한 줄\\n두 줄') + '&size=20')
  ck(f'{B}-16', r == {'ok': True}, f'글자에 \\n 두 글자도 줄바꿈으로 {r}')
  r = get(s, '/oled_reset')
  ck(f'{B}-17', r == {'ok': True}, f'카메라 꺼진 채 [로봇 화면 처음으로] {r}')
  r = requests.get(s.url('/oled_text?text=a&size=abc'))
  ck(f'{B}-18', r.status_code == 422, f'글자 크기 글자 → 422(화면은 숫자칸) {r.status_code}')
  # TTS
  bad = []
  for v in ('m1', 'm2', 'm3', 'm4', 'm5', 'f1', 'f2', 'f3', 'f4', 'f5'):
    m = s.mark()
    r = get(s, f'/tts?text=' + requests.utils.quote(f'안녕 {v}') + f'&voice={v}')
    c = s.calls('SpeechOnDevice.tts', m); mix = s.bins('amixer', m); pl = s.bins('play', m)
    if not (r == {'ok': True} and c and c[0]['voice'] == v and mix and mix[0][-1] == '61%' and pl and pl[0][-1] == '/home/pi/.tmp_tools.wav'):
      bad.append((v, r, c[:1], mix[:1]))
  ck(f'{B}-19', not bad, f'목소리 10가지 → 합성·play·소리 크기 35 → 61% {bad[:2]}')
  evil = 'a"; touch /home/pi/pwned; echo "$(id)'
  m = s.mark(); r = get(s, '/tts?text=' + requests.utils.quote(evil) + '&voice=espeak')
  ck(f'{B}-20', r == {'ok': True} and s.bins('espeak', m) == [['-w', '/home/pi/.tmp_tools.wav', '--', evil]] and not os.path.exists(s.homef('pwned')),
     f'espeak 인자 목록 {s.bins("espeak", m)}')
  s.set(espeak_fail=True); r = get(s, '/tts?text=a&voice=espeak'); s.set(espeak_fail=False)
  ck(f'{B}-21', r['ok'] is False and 'espeak failed' in r['error'], f'espeak 실패 → 오류 {r}')
  ck(f'{B}-22', get(s, '/tts?text=a&voice=main') == {'ok': False, 'error': 'tts_err_voice'}, '없는 목소리 → tts_err_voice')
  m = s.mark(); r = get(s, '/tts_stop')
  ck(f'{B}-23', r == {'ok': True} and ['pkill', 'play'] in s.bins('sudo', m), '[정지] → pkill play')
  # 마이크
  ck(f'{B}-24', get(s, '/mic_info') == {'mic': False, 'stt_ready': False}, '마이크 없는 보드 → mic False')
  r = [get(s, '/stt?sec=5'), get(s, '/record?sec=1')]
  ck(f'{B}-24B', r == [{'ok': False, 'error': 'mic_none'}] * 2, f'마이크 없는 보드 → 듣기·녹음 거절 {r}')


def pibrain_mic():
  s = Srv(BRAIN, 19321, env={'FAKEHW_MIC': '1'}).start()
  try:
    ck(f'{B}-29', get(s, '/mic_info') == {'mic': True, 'stt_ready': False}, '마이크 있는 보드(소리 카드·dmic_sv·소리 들어옴) → mic True')
    m = s.mark(); get(s, '/mic_info')
    ck(f'{B}-29B', not s.bins('arecord', m), '한 번 잰 뒤에는 다시 듣지 않는다')
    s.set(rec_speed=0.05)
    r0 = get(s, '/record_replay')
    m = s.mark(); r = get(s, '/record?sec=3'); time.sleep(0.3)
    ar = s.bins('arecord', m); pl = s.bins('play', m)
    wv = r.pop('wave', None) if isinstance(r, dict) else None
    ck(f'{B}-25W', wave_ok(wv), f'녹음 뒤 파형 {str(wv)[:120]}')
    r2 = get(s, '/record_replay')
    rb = [get(s, '/record?sec=0'), get(s, '/record?sec=31')]
    ck(f'{B}-25', r0 == {'ok': False, 'error': 'record_none'} and r == {'ok': True} and ar and ar[0][ar[0].index('-d') + 1] == '4'
       and pl and pl[-1][-1] == '/home/pi/myaudio/mic.wav' and r2 == {'ok': True} and all(x == {'ok': False, 'error': 'audio_input_error'} for x in rb),
       f'녹음 3초·다시 듣기·0/31초 거절 {r0} {ar[:1]}')
    s.set(stt_text='hello pibrain')
    r1 = get(s, '/stt_warm'); r2 = get(s, '/stt?sec=10'); r3 = get(s, '/mic_info')
    wv = r2.pop('wave', None) if isinstance(r2, dict) else None
    ck(f'{B}-26W', wave_ok(wv), f'받아쓰기 뒤 파형 {str(wv)[:120]}')
    m = s.mark(); get(s, '/stt?sec=99')
    ck(f'{B}-26', r1 == {'ok': True} and r2 == {'ok': True, 'text': 'hello pibrain'} and r3['stt_ready'] is True
       and s.calls('SpeechToText.listen', m) == [{'timeout': 30, 'filename': '/home/pi/.tmp_stt.wav', 'end_silence': 0.8}], f'받아쓰기 {r2} · 99초 → 30')
    s.set(listen_sec=1.2, rec_speed=0.4)
    import concurrent.futures as cf
    with cf.ThreadPoolExecutor(2) as ex:
      f1 = ex.submit(get, s, '/stt?sec=5'); time.sleep(0.3); f2 = ex.submit(get, s, '/record?sec=1')
      a, b = f1.result(), f2.result()
    s.set(listen_sec=0.3, rec_speed=0.05)
    ck(f'{B}-27', a['ok'] and b == {'ok': False, 'error': 'mic_busy'}, f'듣는 중 녹음 → mic_busy {b}')
    s.set(mic_missing=True); r = get(s, '/record?sec=1'); s.set(mic_missing=False)
    ck(f'{B}-28', r == {'ok': False, 'error': 'record_error'}, f'마이크 없음(arecord 실패) → record_error {r}')
  finally:
    s.cleanup()
  # 마이크 없는 보드 + 새 소리 설정: 장치는 보이지만 0 만 들어온다(261224)
  s = Srv(BRAIN, 19322, env={'FAKEHW_MIC': '1'}).start()
  try:
    s.set(mic_missing=True); r = get(s, '/mic_info'); s.set(mic_missing=False, mic_silent=True)
    ck(f'{B}-29C', r['mic'] is True, '녹음 장치를 다른 프로그램이 쓰는 중이면 없다고 단정하지 않는다')
    r = get(s, '/record?sec=1')
    ck(f'{B}-29D', r == {'ok': False, 'error': 'record_error'}, f'재기 전에 눌러도 전부 0 인 녹음은 오류 {r}')
    m = s.mark(); r = [get(s, '/mic_info')['mic'], get(s, '/stt?sec=5'), get(s, '/record?sec=1')]
    ck(f'{B}-29E', r == [False] + [{'ok': False, 'error': 'mic_none'}] * 2 and len(s.bins('arecord', m)) == 1, f'소리가 전부 0 → 마이크 없음·듣기·녹음 거절 {r}')
  finally:
    s.cleanup()


def pibo_device():
  """파이보 도구 [기기] 칸(261216) — 센서 · 눈 LED · 가슴 화면. 부팅 서비스(MCU)는 FakeMCU 가 흉내"""
  mcu = FakeMCU(19314)
  s = Srv(PIBO, 19313, env={'PIBO_DEVICE_URL': mcu.url}).start()
  try:
    c = Sock(s)
    c.wait('onoff', lambda d: d is True, timeout=15)
    D = f'{P}-D'
    # 센서 — 칸을 열면 인체감지 켜고 1초마다 보낸다
    m = mcu.mark(); i = c.n()
    c.emit('sensor_watch', 'on')
    d1 = c.wait('sensor', since=i, timeout=5)
    time.sleep(2.3)
    n1 = len(c.since(i, 'sensor'))
    ck(f'{D}1', '#30:on!' in mcu.sent(m) and d1 == {'touch': False, 'pir': False, 'battery': 76, 'dc': True} and n1 >= 2,
       f"[기기] 칸 열기 → #30:on(인체감지 켜기) · sensor {d1} · 약 1초마다({n1}번/2.3초)")
    i = c.n(); mcu.state.update(touch='touch')
    d2 = c.wait('sensor', lambda d: d.get('touch'), since=i, timeout=4)
    mcu.state.update(touch='', pir='person')
    d3 = c.wait('sensor', lambda d: d.get('pir') and not d.get('touch'), since=i, timeout=4)
    mcu.state.update(pir='', battery='', dc='off')
    d4 = c.wait('sensor', lambda d: not d.get('pir') and not d.get('dc'), since=i, timeout=4)
    ck(f'{D}2', bool(d2) and bool(d3) and d4 and d4.get('battery') is None,
       f'MCU #40 touch → touch True · person → pir True · 배터리 응답 없음 → None · 어댑터 off {d2} {d3} {d4}')
    # 두 번째 화면이 같이 보다 하나가 끄면 계속, 다 끄면 멈추고 인체감지 끔
    c2 = Sock(s); c2.wait('onoff', timeout=5)
    c2.emit('sensor_watch', 'on'); time.sleep(1.5)
    m = mcu.mark(); c.emit('sensor_watch', 'off'); time.sleep(1.5)
    still = '#30:off!' not in mcu.sent(m) and any(p == '#40:!' for p in mcu.sent(m))
    m = mcu.mark(); c2.close(); time.sleep(2.0)
    off = mcu.sent(m)
    i = c.n(); time.sleep(1.5)
    ck(f'{D}3', still and '#30:off!' in off and not c.since(i, 'sensor'),
       f'한 화면이 끄면 다른 화면 것은 계속 · 마지막 화면이 끊기면 멈추고 #30:off {off[-3:]}')
    # 눈 LED
    def st(i, box):
      return c.wait('dev_status', lambda d: d.get('box') == box, since=i, timeout=4)
    m = mcu.mark(); i = c.n()
    c.emit('led', {'rgb': [255, 140, 0]}); a = st(i, 'led')
    i = c.n(); c.emit('led', {'rgb': [0, 120, 255, 255, 140, 0]}); b = st(i, 'led')
    i = c.n(); c.emit('led', {'rgb': [300, -5, 'x']}); cc = st(i, 'led')
    i = c.n(); c.emit('led', {'rgb': [1, 2]}); e = st(i, 'led')
    i = c.n(); c.emit('led', 'x'); e2 = st(i, 'led')
    i = c.n(); c.emit('led_off'); f_ = st(i, 'led')
    sent = mcu.sent(m)
    ck(f'{D}4', sent == ['#20:255,140,0!', '#23:0,120,255,255,140,0!', '#20:255,0,0!', '#20:0,0,0!']
       and a.get('kind') == b.get('kind') == cc.get('kind') == 'ok' and e.get('key') == e2.get('key') == 'dev_fail' and f_.get('key') == 'ld_off_done',
       f'LED 두 눈 같이 #20 · 따로 #23(앞 3칸 오른쪽 눈) · 범위 밖 0~255 로 · 개수 틀림·글자 → dev_fail(안 보냄) · 끄기 #20:0,0,0 {sent}')
    # 부팅 서비스가 켜지는 중(업데이트 직후 — /device 가 답하지 않음)이면 LED 는 dev_wait 로 알리고, 뜨면 다시 된다(261216 기기)
    mcu.down = True
    i = c.n(); c.emit('led', {'rgb': [255, 0, 0]}); w1 = st(i, 'led')
    i = c.n(); c.emit('led_off'); w2 = st(i, 'led')
    mcu.down = False
    m = mcu.mark(); i = c.n(); c.emit('led', {'rgb': [0, 255, 0]}); w3 = st(i, 'led')
    ck(f'{D}6', w1.get('key') == w2.get('key') == 'dev_wait' and w1.get('kind') == 'err' and w3.get('key') == 'ld_on_done' and mcu.sent(m) == ['#20:0,255,0!'],
       f'부팅 서비스가 답하지 않으면 LED·끄기 → dev_wait(알림) · 뜬 뒤엔 바로 됨 {w1} {w2} {w3}')
    # 가슴 화면
    png = os.path.join(s.w, 'lcd.png')
    i = c.n(); c.emit('oled_text', {'text': '안녕\nHello', 'size': 16, 'x': 4, 'y': 10}); a = st(i, 'oled')
    lit = 0
    if os.path.exists(png):
      im = cv2.imread(png, cv2.IMREAD_GRAYSCALE); lit = int((im > 128).sum()) if im is not None else 0
      shape = im.shape if im is not None else None
    i = c.n(); c.emit('oled_text', {'text': 'x' * 500, 'size': 'big', 'x': -9, 'y': 999}); b = st(i, 'oled')
    i = c.n(); c.emit('oled_clear'); cc = st(i, 'oled')
    dark = cv2.imread(png, cv2.IMREAD_GRAYSCALE) if os.path.exists(png) else None
    i = c.n(); c.emit('oled_reset'); r = st(i, 'oled')
    ck(f'{D}5', a.get('key') == 'ol_sent' and lit > 50 and shape == (64, 128) and b.get('key') == 'ol_sent' and cc.get('key') == 'ol_cleared'
       and dark is not None and int((dark > 128).sum()) == 0 and r.get('key') == 'ol_reset_done',
       f'화면에 보내기 → OLED 128x64 에 글자(밝은 점 {lit}) · 이상한 값도 범위 안으로 · 지우기 → 까맣게 · 처음으로 {a} {r}')
    probs = s.problems()
    ck(f'{D}API', not probs, '서명·속성 불일치 ' + json.dumps(probs[:4], ensure_ascii=False) if probs else '서명·속성 불일치 0')
    c.close()
  finally:
    s.cleanup(); mcu.close()


def run_ui():
  """화면 검사(playwright) — tools_ui.js 가 F-TOOLS-U* · F-BTOOLS-U* 를 찍는다"""
  servers = []
  try:
    mcu = FakeMCU(19334); mcu.state.update(touch='touch')     # [기기] 칸 화면 검사 — 머리를 만진 채로 시작
    sp = Srv(PIBO, 19330, prepare=lambda h: open(os.path.join(h, '.pibo_volume'), 'w').write('80'), env={'PIBO_DEVICE_URL': mcu.url}).start()
    servers.append(sp)
    sf = Srv(PIBO, 19332, env={'FAKEHW_INIT_FAIL': '1'}).start()
    servers.append(sf)
    sb = Srv(BRAIN, 19331, env={'FAKEHW_MIC': '1'}).start() if BRAIN else None
    if sb:
      servers.append(sb)
    cfg = {'ip': lan_ip(), 'pibo': {'port': sp.port, 'log': sp.logf, 'ctl': sp.ctlf, 'home': sp.home, 'w': sp.w, 'mcu': mcu.logf}, 'pibo_fail': {'port': sf.port},
           'pibrain': sb and {'port': sb.port, 'log': sb.logf, 'ctl': sb.ctlf, 'home': sb.home, 'w': sb.w}}
    r = subprocess.run(['node', os.path.join(HERE, 'tools_ui.js'), json.dumps(cfg)], capture_output=True, text=True, timeout=900,
                       env=dict(os.environ, NODE_PATH=os.environ.get('NODE_PATH', '/opt/node-tools/node_modules')))
    for line in r.stdout.splitlines():
      parts = line.split(' ', 2)
      if len(parts) >= 2 and parts[1] in ('OK', 'FAIL') and parts[0].startswith('F-'):
        ck(parts[0], parts[1] == 'OK', parts[2] if len(parts) > 2 else '')
      else:
        print('   ui:', line)
    if r.returncode not in (0, 1):
      ck('F-TOOLS-UI', False, 'tools_ui.js 오류: ' + r.stderr[-1500:])
    for srv, pre in ((sp, P), (sb, B)):
      if srv:
        probs = srv.problems()
        ck(f'{pre}-UAPI', not probs, '화면 검사 중 서명·속성 불일치: ' + json.dumps(probs[:4], ensure_ascii=False) if probs else '화면 검사 중 서명·속성 불일치 0')
  finally:
    for s in servers:
      s.cleanup()
    try:
      mcu.close()
    except Exception:
      pass


def section(name, fn):
  import traceback
  try:
    fn()
  except Exception:
    ck(f'{name}-X', False, '검사 도중 예외: ' + traceback.format_exc()[-1500:])


if __name__ == '__main__':
  if ONLY in ('', 'pibo'):
    section(P, pibo_server); section(P, pibo_init_fail); section(P, pibo_corrupt_and_board_fail); section(P, pibo_device)
  if BRAIN and ONLY in ('', 'pibrain'):
    section(B, pibrain_server); section(B, pibrain_mic)
  if ONLY in ('', 'ui'):
    section('F-TOOLS-UI', run_ui)
  finish()
