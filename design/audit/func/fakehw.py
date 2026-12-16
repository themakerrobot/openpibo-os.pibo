"""기능 전수 조사용 가짜 하드웨어(로봇 없이 서버를 실제로 돌린다).

install(log_path) 를 부르면 openpibo 패키지를 __init__ 없이(기기 /home/pi/config.json 을 건드리지 않게) 리포 폴더로 잡고,
하드웨어 모듈만 가짜로 바꾼다. 부른 함수는 log_path 에 한 줄씩(JSON) 남긴다 — 시험이 '로봇에 무엇을 시켰는지' 를 본다.

  openpibo.motion.Motion          set_motion(name) · stop() · stopped
  openpibo.device.Device          eye_on(r,g,b) · eye_off()         DeviceByPiBrain led_on · led_off
  openpibo.vision_camera.Camera   read() → FAKECAM_CTL 폴더가 정한 그림(아래), usb_cameras()
  openpibo.vision_detect.Detect   detect_object(img) → cup · person
  openpibo.speech.SpeechOnDevice  tts(text, filename, voice, lang)
  openpibo.audio.Audio            play(filename, volume, background) · stop()

가짜 카메라(FAKECAM_CTL 폴더):
  cam<n>        그림 파일이나 폴더 경로 한 줄. 폴더면 read() 마다 다음 그림(이름 순, 돌아감). 없으면 default
  fail<n>       숫자 N — 그 카메라의 처음 N 번 read() 가 RuntimeError(카메라 시작 실패 흉내). 쓸 때마다 하나씩 줄인다
  usb.json      usb_cameras() 결과(없으면 cam1 'Fake USB Cam' 하나)
  size          'WxH' — 그림을 이 크기로 덮어 자른다(파이보 640x480, PiBrain 480x640). 없으면 그대로
"""
import json
import os
import sys
import threading
import time
import types

HERE = os.path.dirname(os.path.abspath(__file__))
_lock = threading.Lock()
LOG = [None]


def log(kind, **kw):
  if not LOG[0]:
    return
  with _lock:
    with open(LOG[0], 'a', encoding='utf-8') as f:
      f.write(json.dumps(dict(kw, kind=kind, t=round(time.time(), 3)), ensure_ascii=False) + '\n')


def read_log(path):
  out = []
  try:
    with open(path, encoding='utf-8') as f:
      for line in f:
        line = line.strip()
        if line:
          out.append(json.loads(line))
  except OSError:
    pass
  return out


# ── 카메라 ─────────────────────────────────────────────────────────────────
def _ctl(name):
  d = os.environ.get('FAKECAM_CTL', '')
  try:
    with open(os.path.join(d, name), encoding='utf-8') as f:
      return f.read().strip()
  except OSError:
    return None


def _set_ctl(name, value):
  d = os.environ.get('FAKECAM_CTL', '')
  with open(os.path.join(d, name), 'w', encoding='utf-8') as f:
    f.write(str(value))


_seq = {}


def _frame(n):
  import cv2
  import numpy as np
  src = _ctl(f'cam{n}') or _ctl('default')
  img = None
  if src and os.path.isdir(src):
    files = sorted(f for f in os.listdir(src) if f.lower().endswith(('.jpg', '.jpeg', '.png')))
    if files:
      i = _seq.get((n, src), 0)
      _seq[(n, src)] = i + 1
      img = cv2.imread(os.path.join(src, files[i % len(files)]))
  elif src and os.path.isfile(src):
    img = cv2.imread(src)
  if img is None:
    img = np.full((480, 640, 3), 40, np.uint8)
  size = _ctl('size')
  if size:
    w, h = (int(x) for x in size.lower().split('x'))
    ih, iw = img.shape[:2]
    s = max(w / iw, h / ih)
    img = cv2.resize(img, (max(w, int(round(iw * s))), max(h, int(round(ih * s)))))
    ih, iw = img.shape[:2]
    y, x = (ih - h) // 2, (iw - w) // 2
    img = np.ascontiguousarray(img[y:y + h, x:x + w])
  return img


class Camera:
  def __init__(self, cam=0, width=None, height=None):
    self.cam = int(cam)
    self.opened = False
    log('cam_new', cam=self.cam)

  def read(self):
    left = _ctl(f'fail{self.cam}')
    if left and int(left) > 0:
      _set_ctl(f'fail{self.cam}', int(left) - 1)
      log('cam_fail', cam=self.cam)
      raise RuntimeError('Failed to start camera: Input/output error')
    if _ctl(f'missing{self.cam}'):
      raise IndexError(f'카메라 cam{self.cam} 을 찾지 못했어요 / Camera cam{self.cam} not found')
    if not self.opened:
      self.opened = True
      log('cam_open', cam=self.cam)
    return _frame(self.cam)

  def release(self):
    log('cam_release', cam=self.cam)
    self.opened = False

  @staticmethod
  def usb_cameras():
    s = _ctl('usb.json')
    if s:
      return json.loads(s)
    return [{'cam': 1, 'dev': '/dev/video1', 'name': 'Fake USB Cam'}]


# ── 로봇 ──────────────────────────────────────────────────────────────────
class Motion:
  def __init__(self):
    self.stopped = False
    log('motion_new')

  def set_motion(self, name, cycle=1, path=None):
    self.stopped = False          # 실제 Motion.set_motion_raw 처럼 시작할 때 stopped 를 내린다
    log('set_motion', name=name)
    long_prefix = os.environ.get('FAKE_MOTION_LONG', '')          # 이 이름으로 시작하는 동작은 오래(춤 흉내)
    end = time.time() + (2.5 if long_prefix and name.startswith(long_prefix) else float(os.environ.get('FAKE_MOTION_SEC', '0.05')))
    while time.time() < end and not self.stopped:
      time.sleep(0.02)
    log('set_motion_end', name=name, stopped=self.stopped)

  def stop(self):
    self.stopped = True
    log('motion_stop')


class Device:
  def __init__(self):
    log('device_new')

  def eye_on(self, *color, intv=0):
    log('eye_on', rgb=list(color))

  def eye_off(self):
    log('eye_off')


class DeviceByPiBrain:
  def __init__(self):
    log('device_new', pibrain=True)

  def led_on(self, *color):
    log('led_on', rgb=list(color))

  def led_off(self):
    log('led_off')


class Detect:
  def __init__(self, *a, **k):
    log('detect_new')

  def detect_object(self, img):
    log('detect_object', shape=list(getattr(img, 'shape', [])))
    return [{'name': 'cup', 'score': 90, 'box': (0, 0, 10, 10)}, {'name': 'person', 'score': 80, 'box': (0, 0, 9, 9)}]


class SpeechOnDevice:
  def __init__(self, *a, **k):
    log('tts_new')

  def tts(self, text, filename='tts.wav', voice='m1', lang='na'):
    log('tts', text=text, voice=voice, lang=lang)
    time.sleep(0.2)
    return filename


class Audio:
  def __init__(self):
    self._stop = threading.Event()

  def play(self, filename, volume=80, background=True, volume2=1.0):
    log('play', volume=volume, background=background)
    self._stop.clear()
    self._stop.wait(float(os.environ.get('FAKE_PLAY_SEC', '1.5')))

  def stop(self):
    log('audio_stop')
    self._stop.set()


def install(log_path, repo, camera=True, robot=True):
  """openpibo 를 __init__ 없이 잡고(설정 파일을 안 씀) 하드웨어 모듈만 가짜로"""
  LOG[0] = log_path
  pkg = types.ModuleType('openpibo')
  pkg.__path__ = [os.path.join(repo, 'openpibo')]
  pkg.__version__ = 'fake'
  sys.modules['openpibo'] = pkg

  def mod(name, **attrs):
    m = types.ModuleType('openpibo.' + name)
    for k, v in attrs.items():
      setattr(m, k, v)
    sys.modules['openpibo.' + name] = m
    setattr(pkg, name, m)
  if camera:
    mod('vision_camera', Camera=Camera)
  if robot:
    mod('motion', Motion=Motion)
    mod('device', Device=Device, DeviceByPiBrain=DeviceByPiBrain)
    mod('vision_detect', Detect=Detect)
    mod('speech', SpeechOnDevice=SpeechOnDevice)
    mod('audio', Audio=Audio)
