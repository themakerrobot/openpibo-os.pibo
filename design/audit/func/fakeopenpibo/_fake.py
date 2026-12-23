"""가짜 openpibo 의 몸통. build.py 가 만든 모듈들이 부른다.
- 하드웨어 없이 돌릴 수 있는 모듈(audio·motion·oled·utils·vision_camera·device·pibo_graphics)은 **진짜 코드**를 hwstub 위에서 돌리고(_wrapclass),
  부른 것만 기록한다. 그래서 진짜 라이브러리의 인자 검사가 그대로 걸린다
- 모델이 필요한 모듈(speech·vision_detect·vision_face·vision_classify·collect·usb_uart)은 진짜와 같은 인자의 빈 함수(_call)로, 그럴듯한 값을 돌려준다
기록: $FAKE_LOG 에 JSON 한 줄씩 {"f": 이름, "a": 인자}"""
import os, sys, json, types, importlib, functools
import numpy as np

PRODUCT = os.environ.get('FAKE_PRODUCT', 'pibo')
REAL_SRC = os.environ.get('FAKE_REAL_SRC')        # 진짜 openpibo 폴더
LOG = os.environ.get('FAKE_LOG')
REPO = os.path.realpath('/home/pi/openpibo-os') if os.path.exists('/home/pi/openpibo-os') else ''

def _short(v):
  if isinstance(v, np.ndarray): return f'<img {"x".join(map(str, v.shape))}>'
  if isinstance(v, (str, int, float, bool, type(None))): return v
  if isinstance(v, (list, tuple)): return [_short(x) for x in v][:20]
  if isinstance(v, dict): return {str(k): _short(x) for k, x in list(v.items())[:20]}
  return repr(v)[:80]

def _log(name, args):
  if LOG:
    with open(LOG, 'a') as f:
      f.write(json.dumps({'f': name, 'a': {k: _short(v) for k, v in args.items()}}, ensure_ascii=False) + '\n')

class _D:
  """진짜 소스에서 글자 그대로 못 옮긴 기본값 자리"""
  def __init__(self, src): self.src = src
  def __repr__(self): return f'<default {self.src}>'

class _Magic:
  """모르는 값: 무엇을 해도 비어 있는 것처럼"""
  def __getattr__(self, n):
    if n.startswith('__'): raise AttributeError(n)
    return _Magic()
  def __call__(self, *a, **k): return _Magic()
  def __getitem__(self, k): return _Magic()
  def __iter__(self): return iter(())
  def __len__(self): return 0
  def __bool__(self): return False
  def __str__(self): return ''
  def __repr__(self): return '<magic>'
  def __eq__(self, o): return False
  def __hash__(self): return 0
  def __int__(self): return 0
  def __float__(self): return 0.0
  def __index__(self): return 0
  def __add__(self, o): return o
  __radd__ = __add__
  def __lt__(self, o): return False
  __gt__ = __le__ = __ge__ = __lt__
  def __format__(self, spec): return ''

def _init(self, attrs):
  for k, v in attrs.items():
    try:
      object.__setattr__(self, k, eval(v) if v is not None else _Magic())
    except Exception:
      object.__setattr__(self, k, _Magic())

# ── 진짜 모듈 ─────────────────────────────────────────────
class _ReqShim:
  """진짜 모듈의 requests: 장치 API(8080)는 가짜 응답, IDE /show 는 $FAKE_IDE_URL 로 보낸다"""
  def __init__(self):
    import requests as r; self._r = r
  def __getattr__(self, n): return getattr(self._r, n)
  def get(self, url, *a, **k):
    if '/device/' in url:
      import urllib.parse
      raw = urllib.parse.unquote(url.split('/device/')[1])
      code = raw[1:3]
      val = {'40': 'person-touch-on-on', '15': '85%', '14': 'on'}.get(code, 'ok')
      _log('hw.device_api', {'raw': raw})
      return types.SimpleNamespace(json=lambda: f'{code}:{val}', status_code=200)
    return self._r.get(url, *a, **k)
  def post(self, url, *a, **k):
    ide = os.environ.get('FAKE_IDE_URL')
    if url.endswith('/show'):
      data = k.get('files', {}).get('data', (None, b''))[1]
      _log('hw.ide_show', {'bytes': len(data)})
      if ide:
        try: return self._r.post(ide.rstrip('/') + '/show', *a, timeout=5, **k)
        except Exception: return None
      return None
    return self._r.post(url, *a, **k)

_REAL = {}
def _realmod(name):
  if name in _REAL: return _REAL[name]
  if 'openpibo_real' not in sys.modules:
    pkg = types.ModuleType('openpibo_real'); pkg.__path__ = [REAL_SRC]; sys.modules['openpibo_real'] = pkg
  m = importlib.import_module('openpibo_real.' + name)
  if hasattr(m, 'requests'): m.requests = _ReqShim()
  _REAL[name] = m
  return m

def _wrapfn(fn, name):
  @functools.wraps(fn)
  def w(*a, **k):
    _log(name, {**{f'_{i}': x for i, x in enumerate(a)}, **k})
    return fn(*a, **k)
  return w

def _wrapclass(cls, name):
  ns = {}
  for k, v in cls.__dict__.items():
    if k.startswith('_') and k != '__init__': continue
    if isinstance(v, staticmethod): ns[k] = staticmethod(_wrapfn(v.__func__, f'{name}.{k}'))
    elif isinstance(v, classmethod): ns[k] = classmethod(_wrapfn(v.__func__, f'{name}.{k}'))
    elif callable(v):
      def mk(fn, nm):
        @functools.wraps(fn)
        def m(self, *a, **kw):
          _log(nm, {**{f'_{i}': x for i, x in enumerate(a)}, **kw})
          return fn(self, *a, **kw)
        return m
      ns[k] = mk(v, f'{name}.{k}')
  return type(cls.__name__, (cls,), ns)

# ── 가짜 모듈의 몸통 ─────────────────────────────────────
H, W = (640, 480) if PRODUCT == 'pibrain' else (480, 640)
def _img(): return np.full((H, W, 3), 100, np.uint8)
BOX = (100, 100, 200, 200)
# 진짜 라이브러리가 돌려주는 모양 그대로 — 정적 검사 S14(fake_shape.py)가 견준다
RET = {
  'detect_face': [BOX], 'landmark_face': [[120 + i, 150] for i in range(68)],
  'analyze_face': {'age': 10, 'gender': 'Male', 'emotion': 'happy', 'box': BOX},
  'mask_face': {'mask': False, 'score': 90, 'box': BOX}, 'recognize': {'name': 'Guest', 'score': 0.5, 'max': 'Guest'},
  'get_db': [[], []], 'train_face': None, 'delete_face': True, 'init_db': None, 'save_db': None, 'load_db': None,
  'detect_mesh': [{'distance': 40, 'direction': 'CC', 'landmark': []}],
  'calculate_head_orientation': 'CC', 'get_angle_between_lines': 0.0, 'preload': None,
  'detect_object': [{'name': 'person', 'score': 90, 'box': BOX}],
  'recognize_hand_gesture': [{'point': [(100 + i, 100 + i) for i in range(21)], 'name': 'Victory', 'score': 0.9}],
  'detect_qr': [{'data': 'hello', 'type': 'QRCODE', 'box': BOX}], 'detect_pose': [{'keypoints': []}],
  'analyze_pose': ['clap'], 'detect_marker': [{'id': 1, 'center': (150, 150), 'box': [(100, 100), (200, 100), (200, 200), (100, 200)], 'distance': 10.0}],
  'load_hand_gesture_model': None, 'load_object_model': None,
  'predict': ('apple', [0.9, 0.1]), 'load': None, 'close': None,
  'tts': '/home/pi/tts.wav', 'stt': '안녕', 'listen': '안녕', 'transcribe': '안녕', 'transcribe_file': '안녕',
  'call_llm': '안녕하세요', 'start_llm': None, 'stop_llm': None, 'set_llm_model': None,
  'search': '검색 결과', 'search_s': '검색 결과', 'connect': None, 'write': None, 'read': 'uart', 
}
READS = {'vision_detect.Detect.load_object_model': 'modelpath', 'vision_detect.Detect.load_hand_gesture_model': 'modelpath',
         'vision_classify.CustomClassifier.load': 'model_path', 'vision_face.Face.load_db': 'filename',
         'speech.SpeechToText.transcribe_file': 'filename'}
MISSING = []
def _call(name, args, self=None):
  _log(name, args)
  short = name.rsplit('.', 1)[-1]
  for k in ('img', 'image'):
    if k in args and not isinstance(args[k], np.ndarray):
      raise Exception(f'"{k}" must be image data from opencv')
  if name in READS:
    p = args.get(READS[name])
    if isinstance(p, str) and p.startswith('/home/pi/openpibo-os/') and not os.path.exists(p):
      raise FileNotFoundError(p)
  if name == 'speech.SpeechOnDevice.tts' or name == 'speech.Speech.tts':
    if not isinstance(args.get('text'), str): raise Exception('"text" must be str')
    fn = args.get('filename') or 'tts.wav'
    try:
      import shutil; shutil.copy(os.path.join(REPO, 'kids/sounds/ding.wav'), fn)   # 진짜 Audio.play 가 파일을 찾는다
    except Exception: pass
    return fn
  if name.endswith('.Dialog.set_llm_model'):
    if args.get('model') not in ('general', 'themaker-ko', 'themaker-en', 'themaker-emotion', 'gemma3'):
      raise ValueError(f'unknown model {args.get("model")}')
  if short.endswith('_vis') or short in ('draw',):
    return np.array(args.get('img', args.get('image')) if isinstance(args.get('img', args.get('image')), np.ndarray) else _img())
  if short in RET:
    v = RET[short]
    return json.loads(json.dumps(v)) if isinstance(v, (list, dict)) else (tuple(v) if isinstance(v, tuple) else v)
  return _Magic()
