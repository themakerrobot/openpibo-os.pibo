"""가짜 장치로 도구 서버를 띄운다.  python boot.py --repo <리포> --app tools --port <포트>

- 실제: openpibo(__init__) · motion · audio · vision_camera · device · oled · modules.face_tool · modules.buttons
  (그 아래 하드웨어만 가짜: servo·play·arecord·sox·espeak 실행 파일, picamera2, RPi.GPIO, rpi_ws281x, LCD SPI)
- 서명만 실제와 같은 가짜(mirror.py): vision_detect · vision_face(얼굴 정보 파일 함수는 실제 코드) · speech(Speech.tts 는 실제) · modules.usbcam
- /home/pi 는 검사 스크립트가 unshare 로 임시 폴더를 덮어씌운 뒤 띄운다(이 컴퓨터의 /home/pi 를 건드리지 않는다)
"""
import os, sys, argparse, builtins, importlib, types
HERE = os.path.dirname(os.path.abspath(__file__))
ap = argparse.ArgumentParser()
ap.add_argument('--repo', required=True)
ap.add_argument('--app', default='tools')
ap.add_argument('--port', type=int, required=True)
a = ap.parse_args()
repo = os.path.abspath(a.repo)
os.environ['FAKEHW_REPO'] = repo
os.environ['PATH'] = os.path.join(HERE, 'bin') + os.pathsep + os.environ.get('PATH', '')
sys.path[:0] = [os.path.join(HERE, 'stubs'), HERE, repo]

from hwlog import log
import mirror, behave

# 실제 openpibo 패키지(리포)를 쓰되, 무거운 모듈은 서명만 같은 가짜로 먼저 끼운다
import openpibo
def fake(name, path, real_methods=()):
  m = mirror.build('openpibo.' + name, os.path.join(repo, 'openpibo', path), behave.B, real_methods)
  sys.modules['openpibo.' + name] = m
  parent, _, leaf = ('openpibo.' + name).rpartition('.')
  setattr(sys.modules[parent], leaf, m)
  return m
import openpibo.modules
if a.app == 'lib':                       # 라이브러리 함수를 직접 부르는 검사 — 가짜로 바꾸지 않은 실제 openpibo
  import runpy
  sys.exit(runpy.run_path(os.path.join(HERE, '..', 'lib_run.py'), run_name='__main__') and 0)
fake('modules.usbcam', 'modules/usbcam.py')
fake('vision_detect', 'vision_detect.py')
fake('vision_face', 'vision_face.py', real_methods={'Face.init_db', 'Face.train_face', 'Face.delete_face', 'Face.recognize',
                                                   'Face.get_db', 'Face.save_db', 'Face.load_db', 'Face._check'})
fake('speech', 'speech.py', real_methods={'Speech.tts'})

# PiBrain 마이크 있음 흉내(FAKEHW_MIC=1): has_mic 가 읽는 두 파일만 바꿔 읽게 한다
if os.environ.get('FAKEHW_MIC'):
  _open = builtins.open
  FAKEF = {'/proc/asound/cards': ' 0 [sndrpigooglevoi]: snd_rpi_googlevoicehat_soundcard\n', '/etc/asound.conf': 'pcm.dmic_sv {}\n'}
  def open_(f, *x, **k):
    if isinstance(f, str) and f in FAKEF:
      import io
      return io.StringIO(FAKEF[f])
    return _open(f, *x, **k)
  builtins.open = open_

os.chdir(os.path.join(repo, a.app))
sys.path.insert(0, os.path.join(repo, a.app))
sys.argv = ['run_tools.py']
log('boot', repo=repo, app=a.app, port=a.port)
if a.app == 'test':                      # H/W 검수(test/test.py) — 표준 라이브러리에도 test 가 있어 파일로 읽는다
  import importlib.util
  spec = importlib.util.spec_from_file_location('hwtest_server', os.path.join(repo, 'test', 'test.py'))
  mod = importlib.util.module_from_spec(spec); sys.modules['hwtest_server'] = mod
  spec.loader.exec_module(mod)
  if os.environ.get('FAKEHW_MCU_PORT') and hasattr(mod.device_obj, 'port'):
    mod.device_obj.port = int(os.environ['FAKEHW_MCU_PORT'])   # 부팅 서비스(8080) 대신 FakeMCU
  if os.environ.get('FAKEHW_IDLE'):       # 유휴 종료를 2분 기다리지 않게
    mod.IDLE_TIMEOUT, mod.HEARTBEAT_CHECK = float(os.environ['FAKEHW_IDLE']), 0.5
else:
  mod = importlib.import_module('run_tools' if a.app == 'tools' else 'run_' + a.app)
import uvicorn
uvicorn.run(mod.app, host='0.0.0.0', port=a.port, access_log=False, log_level='warning')
