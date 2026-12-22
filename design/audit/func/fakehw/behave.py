"""가짜 모듈이 하는 일(behave). 돌려주는 모양은 실제 docstring 그대로. 값은 FAKEHW_CTL 로 바꾼다."""
import os, time, hashlib, wave, struct
import numpy as np, cv2
from hwlog import log, ctl

B = {}
def on(name):
  def d(fn):
    B[name] = fn
    return fn
  return d

def _box(img, box, color=(0, 255, 0)):
  x1, y1, x2, y2 = [int(v) for v in box]
  cv2.rectangle(img, (x1, y1), (x2, y2), color, 3)

# ── vision_detect.Detect ──────────────────────────────────────
@on('Detect.__init__')
def _(self, object_model=None):
  self.object_detector = None
  self.object_model_path = object_model or '/home/pi/.model/object/ed-s-320.onnx'
  self.pose_detector = object()
  self.hand_gesture_recognizer = None

@on('Detect.load_hand_gesture_model')
def _(self, modelpath):
  if ctl('hand_model_fail'):
    raise FileNotFoundError(modelpath)
  self.hand_gesture_recognizer = object()

@on('Detect.recognize_hand_gesture')
def _(self, image):
  if self.hand_gesture_recognizer is None:
    raise Exception('"load_hand_gesture_model" must be called')
  return [{'point': [(100 + i, 100 + i) for i in range(21)], 'name': 'Victory', 'score': 0.91}]

@on('Detect.recognize_hand_gesture_vis')
def _(self, img, items):
  for it in items:
    _box(img, (90, 90, 140, 140), (255, 0, 0))

@on('Detect.detect_object')
def _(self, img):
  if not isinstance(img, np.ndarray):
    raise ValueError('"img" must be a valid OpenCV image (np.ndarray).')
  return [{'name': 'cup', 'score': 87, 'box': (100, 100, 220, 240)}]

@on('Detect.detect_object_vis')
def _(self, img, items):
  for it in items:
    _box(img, it['box'])

@on('Detect.detect_qr')
def _(self, img):
  return [{'data': 'hello-qr', 'type': 'QRCODE', 'box': (10, 10, 60, 60)}]

@on('Detect.detect_qr_vis')
def _(self, img, items):
  for it in items:
    _box(img, it['box'], (0, 0, 255))

class _P:
  def __init__(self, x, y): self.x, self.y = x, y
class _K:
  def __init__(self, x, y): self.coordinate = _P(x, y); self.score = 0.9
class _Person:
  def __init__(self):
    self.keypoints = [_K(300, 200)] * 9 + [_K(250, 100), _K(350, 300)] + [_K(300, 400)] * 6   # 왼손 손목이 팔꿈치보다 위
    self.score = 0.9

@on('Detect.detect_pose')
def _(self, img):
  return [_Person()]

@on('Detect.detect_pose_vis')
def _(self, img, items):
  _box(img, (200, 80, 400, 420), (0, 255, 255))

@on('Detect.analyze_pose')
def _(self, data):
  d = data[0].keypoints
  res = []
  if d[9].coordinate.y < d[7].coordinate.y:
    res.append('left_hand_up')
  return res

@on('Detect.detect_marker')
def _(self, img, marker_length):
  # 거리는 마커 길이에 비례하게 — 화면의 [마커 길이] 값이 서버까지 가는지 본다
  return [{'id': np.int32(7), 'center': (320, 240), 'box': [(300, 220), (340, 220), (340, 260), (300, 260)],
           'distance': round(float(marker_length) * 10, 1)}]

@on('Detect.detect_marker_vis')
def _(self, img, items):
  for it in items:
    _box(img, (300, 220, 340, 260), (255, 0, 255))

# ── vision_face.Face ──────────────────────────────────────────
@on('Face.__init__')
def _(self):
  self.facedb = [[], []]
  self.threshold = 0.4
  self.emotions = ['neutral', 'happy', 'sad', 'surprise', 'anger']
  self.mask_session = None

@on('Face.preload')
def _(self):
  time.sleep(float(ctl('face_load_sec', 0.0)))

def _faces():
  f = ctl('faces', [[220, 120, 420, 360]])
  return [tuple(int(v) for v in b) for b in f]

@on('Face.detect_face')
def _(self, img):
  return _faces()

@on('Face.detect_face_vis')
def _(self, img, items):
  for b in items:
    _box(img, b, (0, 200, 0))

@on('Face.analyze_face')
def _(self, img, item):
  return {'age': 27, 'gender': 'Female', 'emotion': 'happy', 'box': tuple(item)}

@on('Face.detect_mesh')
def _(self, image):
  return [{'distance': 42, 'direction': 'center', 'landmark': []} for _ in _faces()]

@on('Face.detect_mesh_vis')
def _(self, image, items):
  for _ in items:
    cv2.circle(image, (320, 240), 30, (0, 255, 255), 3)

@on('Face._embed')
def _(self, img, item):
  # 얼굴(사람)은 FAKEHW_CTL 의 person 으로 정한다 — 같은 사람이면 같은 256개 숫자
  seed = int(hashlib.md5(str(ctl('person', 'A')).encode()).hexdigest()[:8], 16)
  v = np.random.default_rng(seed).standard_normal(256).astype(np.float32)
  v = v + np.random.default_rng().standard_normal(256).astype(np.float32) * 0.02   # 같은 사람도 장마다 조금 다르게(실제처럼)
  return v / float(np.linalg.norm(v))

# ── speech ────────────────────────────────────────────────────
def _wav(path, sec=0.3):
  d = os.path.dirname(path)
  if d:
    os.makedirs(d, exist_ok=True)
  with wave.open(path, 'wb') as w:
    w.setnchannels(1); w.setsampwidth(2); w.setframerate(16000)
    w.writeframes(struct.pack('<h', 200) * int(16000 * sec))

@on('SpeechOnDevice.__init__')
def _(self, **kw):
  if ctl('voice_load_fail'):
    raise RuntimeError('fake voice model missing')
  time.sleep(float(ctl('voice_load_sec', 0.2)))

@on('SpeechOnDevice.tts')
def _(self, text, filename, voice, lang, **kw):
  if voice not in ('m1', 'm2', 'm3', 'm4', 'm5', 'f1', 'f2', 'f3', 'f4', 'f5'):
    raise ValueError(f'voice {voice}')
  if ctl('tts_fail'):
    raise RuntimeError('fake tts failure')
  _wav(filename)
  return filename

@on('SpeechToText.__init__')
def _(self, model_dir, num_threads):
  if ctl('stt_load_fail'):
    raise RuntimeError('fake stt model missing')
  time.sleep(float(ctl('stt_load_sec', 0.2)))

@on('SpeechToText.listen')
def _(self, timeout, filename, end_silence):
  time.sleep(float(ctl('listen_sec', 0.3)))
  if ctl('listen_fail'):
    raise RuntimeError('fake mic failure')
  if filename:   # 들은 소리를 남긴다(도구 [음성] 파형, 261222)
    _wav(filename)
  return ctl('stt_text', '안녕하세요 파이보')

# ── modules.usbcam ────────────────────────────────────────────
@on('list_usb')
def _(sys_root):
  return [{'dev': f'/dev/video{2 * i + 1}', 'name': n, 'port': f'/sys/devices/usb1/1-1.{i + 1}'} for i, n in enumerate(ctl('usb', []) or [])]

@on('UsbCam.__init__')
def _(self, n, width, height, sys_root):
  cams = ctl('usb', []) or []
  if n >= len(cams):
    raise RuntimeError(f'USB 카메라 {n + 1}번을 찾지 못했어요(꽂힌 USB 카메라 {len(cams)}대) / '
                       f'USB camera {n + 1} was not found ({len(cams)} USB camera(s) connected)')
  self.n, self.width, self.height, self.sys_root = n, width, height, sys_root
  self.dev, self.name, self.cap, self.first = f'/dev/video{2 * n + 1}', cams[n], True, None

@on('UsbCam.read')
def _(self):
  if self.cap is None:
    raise RuntimeError('read after close')
  from testimg import frame
  return frame(self.width, self.height, f'usb{self.n + 1}')

@on('UsbCam.close')
def _(self):
  self.cap = None
