import subprocess
import openpibo_models
# 카메라·얼굴·인식(vision_camera / vision_face / vision_detect)은 무거워서(OpenVINO·MediaPipe)
# 여기서 불러오지 않는다. 로봇 연결(모터·소리)을 먼저 알리고 vision_start 가 이어서 불러온다(260929)
from openpibo.audio import Audio
from openpibo.motion import Motion
import asyncio
import time
import cv2,logging
import json,shutil,os
from threading import Thread, Lock

logging.basicConfig(level=logging.ERROR, format='%(asctime)s [%(levelname)s] %(message)s')

# 카메라 한 장: 320x240 JPEG 를 바이트 그대로 보낸다(socket.io 가 바이너리로 싣는다, 260929).
# 전엔 base64 문자열(+33%)에 품질 80 이었다. 품질 70 은 60장 중앙값 17.8 → 13.9KB, 2 FPS 로 대당 0.39 → 0.23 Mbps.
# 수업에서 30대가 한 공유기를 쓰므로 줄였다. 분류기(학습 입력)는 품질 80 그대로 둔다
STREAM_JPEG_QUALITY = 70

def to_jpeg(im):
  im = cv2.resize(im, (320, 240))
  _, buffer = cv2.imencode('.jpg', im, [int(cv2.IMWRITE_JPEG_QUALITY), STREAM_JPEG_QUALITY])
  return buffer.tobytes()

MYMOTION = '/home/pi/mymotion.json'

def load_motions():
  """내 동작 파일을 읽는다. 깨져 있으면(쓰는 중 전원이 꺼짐 등) 지우지 않고 옆에 이름을 바꿔 두고 빈 것으로 시작한다(261126).
  전엔 빈 것으로 시작한 뒤 다음 저장이 그 파일을 덮어써 저장한 동작이 모두 사라졌다"""
  try:
    with open(MYMOTION, 'rb') as f:
      j = json.load(f)
    if isinstance(j, dict):
      return j
    raise ValueError('not a dict')
  except FileNotFoundError:
    return {}
  except Exception as ex:
    bad = f'{MYMOTION}.bad-{time.strftime("%y%m%d%H%M%S")}'
    logging.error(f'[motion] {MYMOTION} 을 읽지 못해 {bad} 로 옮겨 둡니다: {ex}')
    try:
      os.replace(MYMOTION, bad)
    except OSError:
      pass
    return {}

def save_motions(j):
  """내 동작 파일을 통째로 안전하게 쓴다 — 임시 파일에 다 쓴 뒤 바꿔 끼운다(쓰는 중 꺼져도 예전 파일이 남는다)"""
  tmp = MYMOTION + '.tmp'
  try:
    with open(tmp, 'w') as f:
      json.dump(j, f)
      f.flush()
      os.fsync(f.fileno())
    os.replace(tmp, MYMOTION)
  except OSError:                 # 저장 공간이 꽉 참 등 — 쓰다 만 것만 지우고 알린다(261222)
    try:
      os.remove(tmp)
    except OSError:
      pass
    raise
  try:
    shutil.chown(MYMOTION, 'pi', 'pi')
  except (OSError, LookupError):
    pass

class Pibo:
  def __init__(self, emit_func=None, logger=None):
    logging.info('Class INIT')
    self.emit = emit_func
    self.mymodel_path = "/home/pi/mymodel"
    self.marker_length = 2
    self.motion_d = [0, 0, -80, 0, 0, 0, 0, 0, 80, 0] # current d value
    self.motion_p = [] # current pos list value
    self.motion_j = {} # current json value
    self.motion_j = load_motions()
    self.vision_type = "camera"
    self.vision_sleep = True

    # 준비 순서(260929): 모터·소리 → [로봇 연결됨] → 카메라 → 사물·손 인식 → 얼굴 인식.
    # 전엔 얼굴(당시 dlib 모델 약 120MB·OpenVINO 3개 컴파일·MediaPipe)까지 다 올린 뒤에야 연결됨이 떠서,
    # 동작 탭만 쓸 사람도 한참 기다렸다. 카메라 쪽은 vision_state 로 단계를 알린다(도구 [카메라] 탭에 표시)
    self.cam = None
    self.cam_no = 0          # 0 = 보드 카메라, 1~ = USB 카메라(261120, [카메라] 고르기)
    self._cam_lock = Lock()  # 카메라를 바꾸는 동안 vision_loop 가 옛 카메라를 읽지 않게
    self._cam_tried = False  # vision_start 가 보드 카메라를 열어 봤는지(성공·실패 상관없이)
    self._loop_started = False
    self.fac = None
    self.face_tool = None   # [얼굴 구분] 타일(261113) — 얼굴 인식이 올라오면 만든다
    self.det = None
    self.frame = None
    self.res_img = None
    self.vision_state = {'step': 0, 'total': 3, 'key': 'vs_camera', 'camera': False, 'detect': False, 'face': False, 'error': ''}
    self.speech_od = None   # 온디바이스 TTS. 모델이 무거워 음성 탭을 열 때(voice_warm) 또는 처음 말할 때 올린다
    self.voice_state = 'idle'   # idle / loading / ready / error
    self._voice_lock = Lock()
    self.stt_obj = None     # 기기 안 음성 인식(SenseVoice, 약 240MB). [음성] 의 [말해 보기] 를 처음 누를 때 올린다
    self.stt_state = 'idle'   # idle / loading / ready / error
    self._stt_lock = Lock()

    self.mot = Motion()
    self.aud = Audio()
    self.mot.set_motors(self.motion_d, movetime=1000)
    asyncio.run(self.emit('onoff', True, callback=None))
    Thread(name='vision_start', target=self.vision_start, args=(), daemon=True).start()

  def _vision_step(self, step, key, **done):
    self.vision_state.update(step=step, key=key, **done)
    asyncio.run(self.emit('vision_state', dict(self.vision_state), callback=None))

  def vision_start(self):
    """카메라 → 사물·손 인식 → 얼굴 인식 순으로 올린다. 카메라가 켜지면 바로 화면을 보내기 시작한다"""
    try:
      self._vision_step(1, 'vs_camera')
      from openpibo.vision_camera import Camera
      cam = Camera()
      try:
        cam.read()   # 보드 카메라는 처음 read 때 연다(261120) — 여기서 열어 실패를 이 단계 오류로 남긴다
      except Exception as ex:
        # 보드 카메라를 못 열어도(빠짐·고장) 인식 모델은 올린다 — [카메라 고르기]로 USB 카메라를 고르면 그때 화면이 나온다(261120)
        logging.error(f'[vision_start] board camera: {ex}')
        self.vision_state['error'] = str(ex)
        try:
          cam.release()
        except Exception:
          pass
        cam = None
      if cam is not None:
        self.cam = cam
        self._start_vision_loop()
      self._cam_tried = True
      self._vision_step(2, 'vs_detect', camera=self.cam is not None)
      from openpibo.vision_detect import Detect
      det = Detect()
      det.load_hand_gesture_model()
      self.det = det
      self._vision_step(3, 'vs_face', detect=True)
      from openpibo.vision_face import Face
      self.fac = Face()
      self.fac.preload()   # 라이브러리는 처음 쓸 때 올리지만(261126) 도구는 타일을 처음 누를 때 멈칫하지 않게 미리
      try:
        from openpibo.modules.face_tool import FaceTool
        self.face_tool = FaceTool(self.fac, font_path=openpibo_models.filepath("KDL.ttf"))
      except Exception as ex:
        logging.error(f'[face_tool] {ex}')
      self._vision_step(3, 'vs_ready', face=True)
    except Exception as ex:
      logging.error(f'[vision_start] Error: {ex}')
      self.vision_state['error'] = str(ex)
      asyncio.run(self.emit('vision_state', dict(self.vision_state), callback=None))

  # [카메라] 고르기(261120) — 보드 카메라(0) + 꽂혀 있는 USB 카메라. 이름은 카메라가 알려 준 값(보드는 화면이 번역)
  def cam_list(self):
    from openpibo.vision_camera import Camera
    return [{'cam': 0, 'name': ''}] + [{'cam': c['cam'], 'name': c['name']} for c in Camera.usb_cameras()]

  def _start_vision_loop(self):
    with self._cam_lock:
      if self._loop_started:
        return
      self._loop_started = True
    Thread(name='vision_loop', target=self.vision_loop, args=(), daemon=True).start()

  def cam_select(self, n):
    """카메라를 바꾼다. 새 카메라를 먼저 열어 한 장 읽어 보고, 되면 바꾸고 옛 카메라를 놓는다(안 되면 그대로).
    보드 카메라를 못 열었던 경우(self.cam 이 None)에도 USB 카메라를 고르면 그때부터 화면을 보낸다"""
    n = int(n)
    if not self._cam_tried:   # 켜는 중(vision_start 가 아직 보드 카메라를 여는 중)
      return {'ok': False, 'cam': self.cam_no, 'error': '카메라를 아직 준비하는 중이에요 / The camera is still starting'}
    if n == self.cam_no and self.cam is not None:
      return {'ok': True, 'cam': n}
    from openpibo.vision_camera import Camera
    new = None
    try:
      new = Camera(n)
      new.read()
    except Exception as ex:
      logging.error(f'[cam_select] {n}: {ex}')
      try:
        if new is not None:
          new.release()
      except Exception:
        pass
      return {'ok': False, 'cam': self.cam_no, 'error': str(ex)}
    with self._cam_lock:
      old, self.cam, self.cam_no = self.cam, new, n
    if old is not None:
      try:
        old.release()
      except Exception as ex:
        logging.error(f'[cam_select] release: {ex}')
    if not self.vision_state.get('camera') or self.vision_state.get('error'):
      # 보드 카메라를 못 열었던 경우 — 이제 카메라가 있으니 상태를 고치고 화면 보내기를 시작한다
      self.vision_state.update(camera=True, error='')
      asyncio.run(self.emit('vision_state', dict(self.vision_state), callback=None))
    self._start_vision_loop()
    return {'ok': True, 'cam': n}

  # 기능마다 필요한 모델. 아직 안 올라왔으면 카메라 화면만 보낸다
  NEEDS_FACE = ('face', 'face_landmark', 'face_id')
  NEEDS_DET = ('qr', 'object', 'hand', 'pose', 'marker')

  def vision_loop(self):
    while True:
      if self.vision_sleep == True:
        time.sleep(1)
        continue

      try:
        with self._cam_lock:
          self.frame = self.cam.read()  # read the camera frame
        if (self.vision_type in self.NEEDS_FACE and self.fac is None) or (self.vision_type in self.NEEDS_DET and self.det is None):
          img, res = self.frame, ''
        elif self.vision_type == 'grayscale':
          img, res = cv2.cvtColor(self.frame.copy(), cv2.COLOR_BGR2GRAY), ''
        elif self.vision_type == 'canny':
          img, res = cv2.Canny(cv2.cvtColor(self.frame.copy(), cv2.COLOR_BGR2GRAY), 200, 200), ''
        elif self.vision_type == 'edgePreservingFilter':
          img, res = cv2.edgePreservingFilter(self.frame.copy()), ''
        elif self.vision_type == "cartoon":
          img, res = self.cam.stylization(self.frame.copy()), ''
        elif self.vision_type == "sketch_rgb":
          img, res = self.cam.pencilSketch(self.frame.copy())[1], ''
        elif self.vision_type == "detail":
          img, res = self.cam.detailEnhance(self.frame.copy()), ''
        elif self.vision_type == "qr":
          img, res = self.qr_detect()
        elif self.vision_type == "face":
          img, res = self.face_detect()
        elif self.vision_type == "face_landmark":
          img, res = self.face_landmark()
        elif self.vision_type == "face_id":
          img = self.frame.copy()
          res = self.face_tool.process(img) if self.face_tool else ''
        elif self.vision_type == "object":
          img, res = self.object_detect()
        elif self.vision_type == "hand":
          img, res = self.hand_detect()
        elif self.vision_type == "pose":
          img, res = self.pose_detect()
        elif self.vision_type == "marker":
          img, res = self.detect_marker()
        else:
          img, res = self.frame, ""
      except Exception as ex:
        logging.error(f'[vision_loop] Error: {ex}')
        img, res = self.frame, str(ex)

      if img is None:   # 카메라가 첫 장을 못 읽었다. 스레드가 죽지 않게 다음 장을 기다린다
        time.sleep(0.5)
        continue
      # 보내기에서 예외가 나도 스레드가 죽지 않게 한다
      try:
        self.res_img = img.copy()
        asyncio.run(self.emit('stream', {'img':to_jpeg(img), 'data':res}, callback=None))
      except Exception as ex:
        logging.error(f'[vision_loop] send Error: {ex}')
      time.sleep(0.5)

  # 인식 결과 그리기는 라이브러리 함수(…_vis)를 그대로 쓴다 — PiBrain 도구·IDE 블록과 같은 모양·색(261113).
  # 전엔 사물(빨강 상자·파랑 이름표)·얼굴(첫 얼굴만, 영문 putText)·QR 을 여기서 따로 그렸고 자세는 결과 글자가 없었다.
  # 결과 글자 모양도 PiBrain 도구(run_tools.process_frame)와 같다
  def face_detect(self):
    im = self.frame.copy()
    items = self.fac.detect_face(im)
    self.fac.detect_face_vis(im, items)
    res = ''
    if items:
      info = self.fac.analyze_face(im, max(items, key=lambda x: (x[2]-x[0])*(x[3]-x[1])))
      res = f"{info['gender']}, {info['age']}, {info['emotion']}"
    return im, res

  def face_landmark(self):
    im = self.frame.copy()
    mesh = self.fac.detect_mesh(im)
    self.fac.detect_mesh_vis(im, mesh)
    return im, ' | '.join([f"{d['distance']}cm/{d['direction']}" for d in mesh])

  def object_detect(self):
    im = self.frame.copy()
    items = self.det.detect_object(im)
    self.det.detect_object_vis(im, items)
    return im, ' | '.join([f"{i['name']}({i['score']}%)" for i in items])

  def hand_detect(self):
    im = self.frame.copy()
    items = self.det.recognize_hand_gesture(im)
    self.det.recognize_hand_gesture_vis(im, items)
    return im, ' | '.join([f"{i['name']}({i['score']})" for i in items])

  def qr_detect(self):
    im = self.frame.copy()
    items = self.det.detect_qr(im)
    self.det.detect_qr_vis(im, items)
    return im, ' | '.join([f"{i['data']}({i['type']})" for i in items if i['type']])

  def pose_detect(self):
    im = self.frame.copy()
    result = self.det.detect_pose(im)
    self.det.detect_pose_vis(im, result)
    poses = self.det.analyze_pose(result)
    return im, ' | '.join(poses) if poses else ''

  def detect_marker(self):
    im = self.frame.copy()
    items = self.det.detect_marker(im, self.marker_length)
    self.det.detect_marker_vis(im, items)
    return im, ' | '.join([f"id:{i['id']} {i['distance']}cm" for i in items])

  def imwrite(self, name):
    if self.cam is None or self.res_img is None:
      return False
    self.cam.imwrite(name, self.res_img.copy())
    return True

  def mic(self, d):
    record_time = d['time']
    filename = "/home/pi/myaudio/mic.wav"
    self.aud.record(filename=filename, timeout=record_time)

  # 온디바이스 TTS(SpeechOnDevice) 목소리. PiBrain 도구와 같은 10가지(m1~m5 남성, f1~f5 여성)
  OD_VOICES = ("m1", "m2", "m3", "m4", "m5", "f1", "f2", "f3", "f4", "f5")

  _tts_lock = Lock()
  _tts_stopped = False

  def tts(self, d):
    """말하기. 성공하면 None, [정지]로 끊겼으면 'stopped', 실패하면 문구 키 또는 오류 글(도구 화면이 t() 로 번역해 보인다).
    다 말한 뒤에 돌아온다. 말하는 중에 또 부르면 앞의 말을 끊고 차례로(261216 — 같은 파일을 덮어쓰며 두 소리가 겹쳤다)"""
    self.aud.stop()
    with self._tts_lock:
      self._tts_stopped = False
      err = self._tts(d)
      return 'stopped' if err is None and self._tts_stopped else err

  def _tts(self, d):
    voice_type = d['voice_type']
    volume = d['volume']
    filename = "/home/pi/myaudio/tts.wav"

    try:
      if voice_type == "espeak":
        # 인자 목록으로 넘긴다. 전엔 os.system(f'espeak "{text}"') 이라 글자에 " 나 ; 가 들어가면
        # 셸 명령으로 실행됐다(서비스가 root 라 그대로 root 권한)
        # '--' 뒤는 글자로만 읽는다('-' 로 시작하는 글이 옵션으로 읽히지 않게)
        subprocess.run(['espeak', '-w', filename, '--', str(d['text'])], check=True, timeout=30)
      elif voice_type in self.OD_VOICES:
        # ONNX 모델 로딩이 무거워 처음 호출될 때만 올린다.
        # lang='na' 는 자동 판별이라 한국어·영어 양쪽 배포판에서 그대로 쓸 수 있다.
        self.voice_warm()
        self.speech_od.tts(text=d['text'], filename=filename, voice=voice_type, lang='na')
      else:
        # 서버 TTS(oe-sapi)는 제거됐다
        logging.error(f'[tts] unsupported voice_type: {voice_type}')
        return 'tts_err_voice'   # 문구 키 — 화면(tools/static/ko2en.js)이 번역한다
      self.aud.play(filename=filename, volume=volume, background=False)   # 다 말한 뒤에 돌아온다(261216 — 전엔 바로 '다 말했어요'가 뜨고 두 번 누르면 같은 파일을 덮어써 겹쳤다)
    except Exception as ex:
      logging.error(f'[tts] Error: {ex}')
      return str(ex)
    return None

  def voice_warm(self):
    """온디바이스 목소리 모델을 올린다. 음성 탭을 열 때 미리 부르고, 말하기 전에도 부른다(한 번만 올라간다)"""
    with self._voice_lock:
      if self.speech_od is not None:
        return self.voice_state
      self.voice_state = 'loading'
      try:
        from openpibo.speech import SpeechOnDevice
        self.speech_od = SpeechOnDevice()
        self.voice_state = 'ready'
      except Exception as ex:
        logging.error(f'[voice_warm] Error: {ex}')
        self.voice_state = 'error'
        raise
      return self.voice_state

  def tts_stop(self):
    self._tts_stopped = True
    self.aud.stop()

  def stt_warm(self):
    """음성 인식 모델을 올린다(한 번만, 파이보에서 약 5초). 두 번 불러도 한 번만 올라간다"""
    with self._stt_lock:
      if self.stt_obj is not None:
        return self.stt_state
      self.stt_state = 'loading'
      try:
        from openpibo.speech import SpeechToText
        self.stt_obj = SpeechToText()
        self.stt_state = 'ready'
      except Exception as ex:
        logging.error(f'[stt_warm] Error: {ex}')
        self.stt_state = 'error'
        raise
      return self.stt_state

  def stt(self, timeout, filename=None):
    """마이크로 듣고 글자로 바꾼다. 말이 끝나면(0.8초 조용) 멈추고, 최대 timeout 초. 말이 없으면 빈 글자"""
    self.stt_warm()
    return self.stt_obj.listen(timeout=timeout, filename=filename)

  ## motion
  def make_raw(self):
    if len(self.motion_p) == 0:
      return {}
    return {'init_def':1, 'init':self.motion_p[0]['d'], 'pos':self.motion_p[1:]} if self.motion_p[0]['seq'] == 0 else {'init_def':0, 'pos':self.motion_p[:]}

  def get_motor_info(self):
    return self.motion_d, self.motion_p, self.motion_j

  def set_motor(self, idx, pos):
    self.motion_d[idx] = pos
    self.mot.set_speed(idx, 50)
    self.mot.set_acceleration(idx, 0)
    self.mot.set_motor(idx, pos)

  def set_motors(self, pos_lst, movetime=1000):
    self.motion_d = pos_lst
    self.mot.set_motors(pos_lst, movetime)

  def add_frame(self, seq):
    seq = int(round(float(seq)))   # 초×1000 이 16100.000000000002 처럼 올 수 있다(int 만 하면 32.3초가 32299 가 된다)
    _check = False
    for idx, pos in enumerate(self.motion_p):
      if pos['seq'] == seq:
        self.motion_p[idx] = {'d': self.motion_d[:], 'seq': int(seq)}
        _check = True
        break

    if _check == False:
      self.motion_p.append({'d': self.motion_d[:], 'seq': int(seq)})
      self.motion_p.sort(key=lambda x: x['seq'])
    return self.motion_p

  def delete_frame(self, seq):
    seq = int(round(float(seq)))
    for idx, pos in enumerate(self.motion_p):
      if pos['seq'] == seq:
        del self.motion_p[idx]
        break
    return self.motion_p

  def init_frame(self):
    self.motion_p = []
    return self.motion_p

  def play_frame(self, cycle):
    self.mot.stop()   # 돌던 동작이 있으면 끝낸다(261221) — [실행]을 두 번 누르면 두 동작의 서보 명령이 섞여 나갔다
    raw = self.make_raw()
    Thread(name='play_frame', target=self.mot.set_motion_raw, args=(raw, int(cycle)), daemon=True).start()

  def stop_frame(self):
    self.mot.stop()

  def add_motion(self, name):
    # 파일에 쓴 뒤에 목록을 바꾼다(261222) — 못 썼는데 목록에만 보이면 껐다 켤 때 말없이 사라진다
    j = dict(self.motion_j)
    j[name] = self.make_raw()
    save_motions(j)
    self.motion_j = j
    return self.motion_j

  def load_motion(self, name):
    if name in self.motion_j:
      a = self.motion_j[name]
    elif name in self.mot.get_motion():
      a = self.mot.get_motion(name)
    else:
      return self.motion_p

    self.motion_p = []
    if a.get('init_def') == 1 and 'init' in a:   # 라이브러리 set_motion 과 같게 — init_def 0 이면 처음 자세 줄을 넣지 않는다(261216)
      self.motion_p.append({'d':a['init'], 'seq':0})
    if 'pos' in a:
      for item in a['pos']:
        self.motion_p.append(item)

    return self.motion_p

  def delete_motion(self, name):
    j = {k: v for k, v in self.motion_j.items() if k != name}
    save_motions(j)
    self.motion_j = j
    return self.motion_j

  def reset_motion(self):
    save_motions({})
    self.motion_j = {}
    return self.motion_j
