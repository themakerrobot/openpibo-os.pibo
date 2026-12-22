"""lib_check.py 가 가짜 장치 안에서 돌리는 몸통 — 실제 openpibo 함수를 부르고 결과를 본다"""
import os, json, inspect, traceback
import sys, types
import numpy as np, cv2
for _m in ('pyzbar',):                       # 이 컴퓨터에 없는 패키지는 이름만
  try:
    __import__(_m)
  except ImportError:
    sys.modules[_m] = types.ModuleType(_m); sys.modules[_m].pyzbar = types.ModuleType('pyzbar.pyzbar'); sys.modules[_m + '.pyzbar'] = sys.modules[_m].pyzbar
PRE = os.environ['LIB_PRE']; BR = PRE == 'F-BLIB'


def ck(n, ok, d=''):
  print(f'{PRE}-{n} {"OK" if ok else "FAIL"} {d}', flush=True)


def part(n, fn):
  try:
    ck(n, *fn())
  except Exception:
    ck(n, False, traceback.format_exc().replace('\n', ' ⏎ ')[-600:])


def raises(fn, *a, **k):
  try:
    fn(*a, **k)
  except Exception as e:
    return str(e) or type(e).__name__
  return ''


def servo(n0=0):
  rows = [json.loads(l) for l in open(os.environ['FAKEHW_LOG'], encoding='utf-8')]
  return [r['argv'] for r in rows if r['k'] == 'bin' and r['bin'] == 'servo'][n0:]


class View:                                  # 그림을 받아 두는 화면
  def __init__(self): self.n, self.last = 0, None
  def imshow(self, f): self.n += 1; self.last = f.copy()


def graphics():
  from openpibo.pibo_graphics import PiboGraphics
  v = View(); g = PiboGraphics(v, width=200, height=200, animation_delay=0)
  g.reset(); g.bgcolor(10, 20, 30); g.pencolor(0, 0, 255); g.pensize(3)
  for _ in range(4):
    g.forward(60); g.left(90)                # 정사각형 → 제자리
  home = abs(g.x - 100) < .01 and abs(g.y - 100) < .01 and g.angle_deg == 0
  g.penup(); n = len(g.history); g.backward(40); g.right(90); g.goto(20, 20); up = len(g.history) == n
  g.pendown(); g.setheading(45); g.circle(10); g.dot(8, (0, 255, 0)); g.goto(180, 180)
  f = v.last
  px = lambda x, y: tuple(int(c) for c in f[y, x])
  return (home and up and g.angle_deg == 45 and px(130, 100) == (0, 0, 255) and px(5, 190) == (10, 20, 30) and v.n > 100,
          f'거북이 — 정사각형을 돌아 제자리 · 펜 올리면 안 그림 · 선 {px(130, 100)} · 바탕 {px(5, 190)} · 화면 {v.n}번')


def camera():
  from openpibo.vision_camera import Camera
  c = Camera(); a = np.zeros((100, 200, 3), np.uint8); a[:50] = 255
  r = c.rotate(a, 180); t = c.putText(np.zeros((100, 300, 3), np.uint8), 'Hi', (10, 60), size=2, colors=(0, 255, 0), tickness=3)
  e = [raises(c.rotate, a, 360), raises(c.putText, a, 'x', (1,)), raises(c.rotate, None)]
  return (r.shape == a.shape and r[80, 100, 0] == 255 and r[20, 100, 0] == 0 and (t[:, :, 1] > 200).sum() > 50 and all(e),
          f'rotate 180° 뒤집힘 · putText 글자 {(t[:, :, 1] > 200).sum()}점 · 틀린 값은 오류 {e}')


def motion():
  from openpibo.motion import Motion
  m = Motion(); n = len(servo())
  m.set_speeds([10] * 10); m.set_accelerations([5] * 10)
  s = servo(n)
  e = [raises(m.set_speeds, [1, 2]), raises(m.set_accelerations, 'abc'), raises(m.set_motor, -1, 0), raises(m.set_speed, 0, 256),
       raises(m.set_speeds, [0] * 9 + [256]), raises(m.set_accelerations, [-1] + [0] * 9)]
  db = m.get_motion()
  return (s == [['speed', 'all'] + ['10'] * 10, ['accelerate', 'all'] + ['5'] * 10] and all(e) and servo(n) == s and len(db) >= 20 and bool(m.get_motion('greeting')),
          f'set_speeds·set_accelerations {s} · 틀린 값은 서보로 안 감 {e} · 동작 {len(db)}개')


def device():
  from openpibo.device import Device
  d = Device(port=int(os.environ['LIB_MCU']))
  r = {k: getattr(d, k)() for k in ('get_battery', 'get_dc', 'get_pir', 'get_touch', 'get_button', 'get_system')}
  d.eye_on_s(['#ff0000', '#00ff00']); d.send_raw('#22:64!')
  e = raises(d.send_cmd, 99)
  return (r['get_battery'] == '15:76%' and d.get_battery(True) == '76%' and d.get_dc(True) == 'on' and d.get_system(v=True) == 'person-touch-on-' and r['get_pir'] == 'person' and r['get_touch'] == 'touch' and bool(e), f'{r} · 없는 코드는 {e!r}')


def face():
  import re, openpibo.vision_face as vf
  for p in set(re.findall(r'/home/pi/\.model/face/[^\'" ]+\.(?:xml|bin|task)', open(vf.__file__, encoding='utf-8').read())) | {
      str(v) for v in vars(vf).values() if isinstance(v, str) and v.startswith('/home/pi/.model/face/')}:
    os.makedirs(os.path.dirname(p), exist_ok=True); open(p, 'a').close()      # Face() 는 파일이 있는지만 본다(모델은 쓸 때 올림)
  f = vf.Face(); f.init_db(); db = f.get_db()
  a = f.get_angle_between_lines(*[dict(x=x, y=y, z=0) for x, y in ((0, 0), (1, 0), (0, 1))])
  e = raises(f.mask_face, np.zeros((50, 50, 3), np.uint8), (0, 0, 50, 50))
  return (db == [[], []] and abs(abs(a) - 90) < .01 and 'mask.onnx' in e, f'얼굴 정보 처음 {db} · 직각 {a} · 마스크 모델이 없으면 {e!r}')


def examples():
  # 설명(docstring)의 example 이 실제 함수의 인자와 맞는지
  import re, importlib, textwrap, ast
  bad, n, skip = [], 0, 0
  for mod in ('audio', 'collect', 'device', 'edu_v1', 'motion', 'oled', 'speech', 'vision_camera', 'vision_classify', 'vision_detect', 'vision_face'):
    try:
      m = importlib.import_module('openpibo.' + mod)
    except ModuleNotFoundError as ex:
      if ex.name == 'openpibo.' + mod: continue
      raise
    for cn, c in inspect.getmembers(m, inspect.isclass):
      if c.__module__ != m.__name__: continue
      for fn, f in inspect.getmembers(c, callable):
        for code in re.findall(r'example::\n\n((?:[ \t]+.*\n|\n)+)', inspect.getdoc(f) or ''):
          code = textwrap.dedent(code); n += 1
          try:
            t = ast.parse(code)
          except SyntaxError:                  # 결과 글까지 이어 적은 예시(collect 등) — 코드로 못 읽으면 건너뛴다
            skip += 1; continue
          for x in ast.walk(t):
            if isinstance(x, ast.Call) and isinstance(x.func, ast.Attribute) and x.func.attr == fn and not fn.startswith('_'):
              try:
                inspect.signature(f).bind(*([] if isinstance(inspect.getattr_static(c, fn), staticmethod) else [None]), *x.args, **{k.arg: 1 for k in x.keywords if k.arg})
              except TypeError as ex:
                if not any(isinstance(z, ast.Starred) for z in x.args): bad.append(f'{cn}.{fn}: {ex}')
  return not bad and n > 40, f'설명 속 예시 {n}개 인자 확인(코드로 못 읽는 글 {skip}개 제외) — 틀린 것 {bad[:6]}'


for i, fn in enumerate((graphics, camera, motion, device, face, examples), 1):
  part(i, fn)
