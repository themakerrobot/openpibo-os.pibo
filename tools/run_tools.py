from fastapi_socketio import SocketManager
from fastapi import FastAPI,Request,UploadFile,File,Body
from fastapi.responses import HTMLResponse,FileResponse,JSONResponse,RedirectResponse,Response
from fastapi.staticfiles import StaticFiles
from fastapi.middleware.cors import CORSMiddleware
from fastapi.middleware.gzip import GZipMiddleware
from contextlib import asynccontextmanager

import os,re,json,shutil,logging,asyncio,math
import argparse
from openpibo.modules.wavebars import wave_bars
from threading import Timer

pibo = None

# 글꼴은 IDE(80) 한 벌을 세 앱이 같이 쓴다(260929). 이 서버의 글꼴 주소는 IDE 주소로 영구 이동시킨다.
# 브라우저 캐시는 호스트가 같으면 포트가 달라도 같이 쓰므로, 한 번 받으면 IDE·도구·분류기가 다시 받지 않는다.
# 전엔 앱마다 사본이라 처음 열 때 앱마다 최대 1.3MB(Pretendard) + 아이콘 글꼴을 따로 받았다.
# IDE 는 CORS 를 모두 허용한다(글꼴은 CORS 로 받는다). PIBO_IDE_PORT 는 시험용(기본 80)
SHARED_FONT = re.compile(r'^/(static/fonts/Pretendard-[\w.-]+\.woff2|static/fonts/gowun/[\w.-]+\.(?:woff2|css)|webfonts/fa-[\w.-]+\.(?:woff2|ttf))$')   # 학습지 제목 글꼴 Gowun Batang 도 IDE 것을 같이 쓴다(261123)

class SharedFonts:
  def __init__(self, app):
    self.app = app

  async def __call__(self, scope, receive, send):
    m = SHARED_FONT.match(scope.get('path', '')) if scope['type'] == 'http' else None
    if m:
      port = int(os.environ.get('PIBO_IDE_PORT', 80))
      host = (dict(scope.get('headers') or []).get(b'host', b'').decode('latin-1').rsplit(':', 1)[0]) or '127.0.0.1'
      url = f"http://{host}{'' if port == 80 else f':{port}'}/{m.group(1)}"
      await RedirectResponse(url, status_code=301, headers={'Cache-Control': 'public, max-age=604800'})(scope, receive, send)
      return
    await self.app(scope, receive, send)

init_error = None   # 로봇 준비(모터·소리)에 실패한 이유 — 화면이 '준비 중' 을 끝없이 보이지 않게 알린다(261126)

def init_pibo():
  global pibo, init_error
  try:
    from lib import Pibo
    pibo = Pibo(emit)
  except Exception as ex:
    init_error = str(ex) or ex.__class__.__name__
    logging.error(f'[init_pibo] {init_error}')
  os.system('/home/pi/.pyenv/bin/python3 /home/pi/openpibo-os/system/network_disp.py')

@asynccontextmanager
async def lifespan(app: FastAPI):
  logging.basicConfig(level=logging.ERROR, format='%(asctime)s [%(levelname)s] %(message)s')
  t = Timer(0, init_pibo)
  t.daemon = True
  t.start()
  yield
  if sensor_sids:                       # [기기] 칸을 연 채 서비스가 꺼지면 인체감지를 끈다
    try:
      await asyncio.to_thread(devpanel.pir, False)
    except Exception:
      pass

try:
  app = FastAPI(lifespan=lifespan)
  app.mount("/static", StaticFiles(directory="static"), name="static")
  # /webfonts 는 마운트하지 않는다 — SharedFonts 가 fa-* 요청을 IDE(80)로 넘긴다(261120, 쓰지 않던 사본 폴더를 지움)
  app.add_middleware(CORSMiddleware, allow_origins=["*"], allow_credentials=True, allow_methods=["*"], allow_headers=["*"])
  # IDE·분류기처럼 gzip 으로 보낸다. 도구 첫 화면 JS·CSS 500KB → 133KB (수업에서 여러 대가 한 공유기로 받는다)
  app.add_middleware(GZipMiddleware, minimum_size=1000)
  app.add_middleware(SharedFonts)
  socketio = SocketManager(app=app, cors_allowed_origins=[], mount_location="/socket.io", socketio_path="")
except Exception as ex:
  logging.error(f'Server Error:{ex}')

# 화면(소켓·올린 파일)에서 오는 값은 그대로 믿지 않는다(261027). 숫자로 바꾸고 범위 안으로 자른다.
# 전엔 그대로 넘겨서 글자 하나로 녹음·모터 명령이 실패하거나 화면 스레드가 죽었다. 숫자가 아니면 None
def to_num(v, lo, hi, cast=int):
  if isinstance(v, bool):
    return None
  try:
    f = float(v)
  except (TypeError, ValueError):
    return None
  if not math.isfinite(f):
    return None
  f = min(max(f, lo), hi)
  return int(round(f)) if cast is int else f

MOTOR_KEEP = 999   # 동작 데이터에서 '이 모터는 그대로' 표시(openpibo motion_db)

def motor_pos(v):
  p = to_num(v, -MOTOR_KEEP, MOTOR_KEEP)
  if p is None or p == MOTOR_KEEP:
    return p
  return min(max(p, -80), 80)

def motor_list(v):
  if not isinstance(v, list) or len(v) != 10:
    return None
  lst = [motor_pos(p) for p in v]
  return None if None in lst else lst

def clean_motion(m):
  """동작 하나(make_raw 형식)를 검사해 숫자만 담은 새 dict 로 돌려준다. 틀리면 ValueError"""
  if not isinstance(m, dict):
    raise ValueError('motion must be an object')
  if not m:
    return {}
  out = {}
  if 'init_def' in m:
    init_def = to_num(m['init_def'], 0, 1)
    if init_def is None:
      raise ValueError('bad init_def')
    out['init_def'] = init_def
  if 'init' in m:
    init = motor_list(m['init'])
    if init is None:
      raise ValueError('bad init')
    out['init'] = init
  pos = m.get('pos', [])
  if not isinstance(pos, list):
    raise ValueError('bad pos')
  out['pos'] = []
  for item in pos:
    d = motor_list(item.get('d')) if isinstance(item, dict) else None
    seq = to_num(item.get('seq'), 0, 3600000) if isinstance(item, dict) else None
    if d is None or seq is None:
      raise ValueError('bad pos item')
    out['pos'].append({'d': d, 'seq': seq})
  return out

def clean_motions(j):
  if not isinstance(j, dict) or not j:
    raise ValueError('file must be an object of motions')
  return {str(name): clean_motion(m) for name, m in j.items()}

# REST API
@app.get('/', response_class=HTMLResponse)
async def f(request:Request):
  await emit('onoff', False if pibo is None else True)
  # 템플릿은 Jinja 문법을 안 쓴다. 파일을 그대로 보낸다(starlette 1.0 에서 옛 TemplateResponse 호출이 500)
  return FileResponse(os.path.join(os.path.dirname(os.path.abspath(__file__)), "templates", "index.html"), media_type="text/html",
                      headers={"Cache-Control": "no-cache"})

@app.post('/import_motion')
async def import_motion(data:UploadFile = File(...)):
  if pibo is None:
    return JSONResponse(content={'result':'not_ready'}, status_code=503)
  # 전엔 임시 파일(~/custom_motion.json)에 쓰고 읽었는데, 읽기에 실패해도 그대로 진행해 500 이 났다.
  # 메모리에서 바로 읽고 검사한다. 틀린 파일이면 400 + 문구 키(화면이 t() 로 번역)
  try:
    content = await data.read(2 * 1024 * 1024 + 1)
    if len(content) > 2 * 1024 * 1024:
      raise ValueError('file too large')
    content = clean_motions(json.loads(content))
  except Exception as ex:
    logging.error(f'[import_motion] Error: {ex}')
    return JSONResponse(content={'result':'motion_file_invalid'}, status_code=400)

  from lib import save_motions
  content = dict(pibo.motion_j, **content)
  try:
    save_motions(content)
  except OSError as ex:
    logging.error(f'[import_motion] Error: {ex}')
    return JSONResponse(content={'result':'motion_save_fail'}, status_code=507)
  pibo.motion_j = content

  try:
    await emit('disp_motion', {'record':pibo.motion_j})
    return JSONResponse(content={"filename":"custom_motion.json"}, status_code=200)
  except Exception:
    return JSONResponse(content={'result':'motion_file_invalid'}, status_code=500)

@app.get('/export_motion/{name}', response_class=FileResponse)
async def export_motion(name="all"):
  try:
    with open('/home/pi/mymotion.json', 'rb') as f:
      tmp = json.load(f)
  except Exception as ex:
    logging.error(f'[export_motion] Error: {ex}')
    return JSONResponse(content={'result':'motion_export_none'}, status_code=500)

  if name == "all":
    j = tmp  
  elif name in tmp:
    j = dict()
    j[name] = tmp[name]
  else:
    return JSONResponse(content={'result':'motion_not_found'}, status_code=500)

  with open('/home/pi/.motion.json', 'w') as f:
    json.dump(j, f)
  shutil.chown('/home/pi/.motion.json', 'pi', 'pi')
  return FileResponse(path="/home/pi/.motion.json", media_type="application/json", filename=f"{name}.json")

@app.get('/download_img', response_class=FileResponse)
async def download_img():
  if pibo is None or not pibo.imwrite('/home/pi/capture.jpg'):
    return JSONResponse(content={'result': 'camera_not_ready'}, status_code=503)
  return FileResponse(path="/home/pi/capture.jpg", media_type="image/jpeg", filename="capture.jpg")

## socktio
# 준비 상태(260929): 화면이 붙는 순간 지금 상태를 그 화면에만 알려 준다.
# 전엔 초기화가 끝날 때 한 번 방송하는 게 전부라, 그 뒤에 열거나 새로 고친 화면은 [로봇 연결됨] 이 안 떴다
# (화면이 5초마다 'onoff' 를 묻지만 받는 곳이 없었다 → 아래 onoff 가 답한다)
async def send_state(sid):
  await app.sio.emit('onoff', pibo is not None, to=sid)
  if pibo is None and init_error:
    await app.sio.emit('init_error', init_error, to=sid)
  if pibo is not None:
    await app.sio.emit('vision_state', dict(pibo.vision_state), to=sid)
    await app.sio.emit('voice_state', pibo.voice_state, to=sid)

@app.sio.on('connect')
async def on_connect(sid, *args):
  await send_state(sid)

@app.sio.on('onoff')
async def onoff(sid, d=None):
  await send_state(sid)

# 음성 탭을 열면 목소리 모델을 미리 올린다(처음 한 번 몇 초). 끝나면 모두에게 알린다
@app.sio.on('voice_warm')
async def voice_warm(sid, d=None):
  if pibo is None or pibo.voice_state in ('loading', 'ready'):
    return
  await emit('voice_state', 'loading')
  try:
    await asyncio.to_thread(pibo.voice_warm)
  except Exception as ex:
    logging.error(f'[voice_warm] Error: {ex}')
  await emit('voice_state', pibo.voice_state)

# [카메라] 고르기(261120) — 목록은 고르는 칸을 열 때마다 새로 읽는다(실행 중에 꽂은 카메라도 잡히게)
@app.sio.on('cam_list')
async def cam_list(sid, d=None):
  if pibo is None:
    return
  try:
    lst = await asyncio.to_thread(pibo.cam_list)
  except Exception as ex:
    logging.error(f'[cam_list] {ex}')
    lst = [{'cam': 0, 'name': ''}]
  await app.sio.emit('cam_list', {'list': lst, 'cur': pibo.cam_no}, to=sid)

@app.sio.on('cam_select')
async def cam_select(sid, d=None):
  if pibo is None:
    return
  try:
    n = int((d or {}).get('cam', 0))
  except (TypeError, ValueError, AttributeError):
    n = 0
  r = await asyncio.to_thread(pibo.cam_select, n)
  await emit('cam_select', r)

# vision
@app.sio.on('disp_vision')
async def disp_vision(sid, d=None):
  if pibo is None:
    return
  await emit('disp_vision', pibo.vision_type)

@app.sio.on('detect')
async def detect(sid, d=None):
  if pibo is None:
    return
  pibo.vision_type=str(d)

@app.sio.on('marker_length')
async def marker_length(sid, d=None):
  if pibo is None:
    return
  v = to_num(d, 0.1, 100, float)
  if v is not None:
    pibo.marker_length = v

# ── [얼굴 구분] 타일(261113) ─────────────────────────────────
# PiBrain 도구와 같은 REST 모양이다(몸통은 openpibo/modules/face_tool.py — 두 리포 같은 파일).
# 얼굴 정보는 /home/pi/code/facedb — IDE 블록 [얼굴 사전 불러오기] 의 기본값과 같다
def _face_tool():
  return pibo.face_tool if pibo is not None else None

def _face_list(ft, ok=True, msg='', count=0, name=''):
  return JSONResponse({'ok': ok, 'msg': msg, 'count': count, 'name': name, 'names': ft.names() if ft else [],
                       'threshold': ft.threshold if ft else 0.4, 'ready': ft is not None, 'error': ft.error if ft else ''})

@app.get('/face/list')
async def face_list():
  return _face_list(_face_tool())

@app.post('/face/train')
async def face_train(body: dict = Body(...)):
  ft = _face_tool()
  if ft is None:
    return _face_list(None, False, 'face_err_loading')
  img = None if pibo.frame is None else pibo.frame.copy()
  ok, msg, count = await asyncio.to_thread(ft.train, img, body.get('name', ''))
  if ok:
    return _face_list(ft, True, 'face_trained', count, msg)
  return _face_list(ft, False, msg)

@app.post('/face/delete')
async def face_delete(body: dict = Body(...)):
  ft = _face_tool()
  if ft is None:
    return _face_list(None, False, 'face_err_loading')
  await asyncio.to_thread(ft.delete, str(body.get('name', '')))
  return _face_list(ft)

@app.post('/face/threshold')
async def face_threshold(body: dict = Body(...)):
  ft = _face_tool()
  if ft is None:
    return _face_list(None, False, 'face_err_loading')
  try:
    ft.set_threshold(body.get('value', 0.4))
  except (TypeError, ValueError):
    return _face_list(ft, False, 'face_err_threshold')
  return _face_list(ft)

@app.get('/face/export')
async def face_export():
  ft = _face_tool()
  if ft is None:
    return JSONResponse({'ok': False, 'msg': 'face_err_loading'}, status_code=503)
  data = await asyncio.to_thread(ft.export_bytes)
  return Response(content=data, media_type='application/json',
                  headers={'Content-Disposition': 'attachment; filename="facedb.json"'})

@app.post('/face/import')
async def face_import(request: Request):
  ft = _face_tool()
  if ft is None:
    return _face_list(None, False, 'face_err_loading')
  data = await request.body()
  if len(data) > 5 * 1024 * 1024:
    return _face_list(ft, False, 'face_err_file')
  try:
    await asyncio.to_thread(ft.import_bytes, data)
  except Exception as e:
    logging.error(f'[face_import] {e}')
    return _face_list(ft, False, 'face_err_file')
  return _face_list(ft, True, 'face_imported')

VOLUME_FILE = '/home/pi/.pibo_volume'   # 대문 [설정] 기본 소리 크기(261202) — 없으면 80. 도구는 늘 이 값(261204 — 도구 안 막대는 뺐다)

def default_volume():
  try:
    with open(VOLUME_FILE) as f:
      return max(0, min(100, int(f.read().strip())))
  except (OSError, ValueError):
    return 80

def volume_of(d=None):
  return default_volume()

mic_lock = asyncio.Lock()

@app.sio.on('mic')
async def mic(sid, d=None):
  if pibo is None:
    return
  # 녹음 시간은 화면 입력칸과 같은 1~30초. 녹음은 스레드에서 — 전엔 녹음하는 동안 도구 서버 전체가 멈췄다
  if mic_lock.locked():   # 녹음 중에 또 누름
    return
  sec = to_num(d.get('time'), 1, 30) if isinstance(d, dict) else None
  if sec is None:
    await emit('mic', '')
    return
  async with mic_lock:
    try:
      await asyncio.to_thread(pibo.mic, {'time': sec})
    except Exception as ex:
      logging.error(f'[mic] Error: {ex}')
      await emit('mic', '')
      return
  await emit('mic', '')
  await emit('wave', await asyncio.to_thread(wave_bars, '/home/pi/myaudio/mic.wav'))
  pibo.aud.play("/home/pi/myaudio/mic.wav", volume_of(d))

# 음성 인식 — [음성] 의 [말해 보기]. 마이크를 녹음과 같이 쓰므로 같은 잠금(동시에 못 쓴다).
# 모델을 처음 올릴 때 stt_state loading → 듣기 시작하면 listening → 결과 stt_result {ok, text | error}
STT_WAV = '/home/pi/.tmp_stt.wav'   # 방금 들은 소리 — 개발자 스타일 [음성] 의 파형(261222)

@app.sio.on('stt')
async def stt(sid, d=None):
  if pibo is None:
    return
  if mic_lock.locked():   # 녹음·듣기 중에 또 누름
    return
  sec = to_num(d.get('time'), 1, 30) if isinstance(d, dict) else None
  async with mic_lock:
    try:
      if pibo.stt_state != 'ready':
        await emit('stt_state', 'loading')
        await asyncio.to_thread(pibo.stt_warm)
      await emit('stt_state', 'listening')
      text = await asyncio.to_thread(pibo.stt, sec or 10, STT_WAV)
      await emit('wave', await asyncio.to_thread(wave_bars, STT_WAV))
      await emit('stt_result', {'ok': True, 'text': str(text or '').strip()})
    except Exception as ex:
      logging.error(f'[stt] Error: {ex}')
      await emit('stt_result', {'ok': False, 'error': 'stt_error'})

@app.sio.on('mic_replay')
async def mic_replay(sid, d=None):
  if pibo is None:
    return
  pibo.aud.play("/home/pi/myaudio/mic.wav", volume_of(d))

@app.sio.on('tts')
async def tts(sid, d=None):
  if pibo is None:
    return
  if not isinstance(d, dict):
    return
  d = {'voice_type': str(d.get('voice_type', '')), 'text': str(d.get('text', '')), 'volume': volume_of(d)}
  # 온디바이스 합성이 1~2초 걸린다. 스레드로 돌려야 그동안 다른 화면(카메라 스트림 등)이 안 멈춘다
  cold = pibo.voice_state != 'ready' and d and d.get('voice_type') in pibo.OD_VOICES
  if cold:
    await emit('voice_state', 'loading')
  err = await asyncio.to_thread(pibo.tts, d)
  if cold:
    await emit('voice_state', pibo.voice_state)
  if err == 'stopped':      # [정지]로 끊김 — '다 말했어요' 로 덮지 않는다(261216)
    await emit('tts_status', {'ok': True, 'stopped': True, 'error': ''})
  else:
    await emit('tts_status', {'ok': err is None, 'error': err or ''})

@app.sio.on('tts_stop')
async def tts_stop(sid, d=None):
  if pibo is None:
    return
  await asyncio.to_thread(pibo.tts_stop)
  await emit('tts_status', {'ok': True, 'stopped': True, 'error': ''})

# speech
# motion
@app.sio.on('disp_motion')
async def disp_motion(sid, d=None):
  if pibo is None:
    return
  res = pibo.get_motor_info()
  await emit('disp_motion', {'pos':res[0], 'table':res[1], 'record':res[2]})

@app.sio.on('set_motor')
async def set_motor(sid, d=None):
  if pibo is None:
    return
  if not isinstance(d, dict):
    return
  idx, pos = to_num(d.get('idx'), -1, 10), to_num(d.get('pos'), -80, 80)
  if idx is None or not 0 <= idx <= 9 or pos is None:
    return
  pibo.set_motor(idx, pos)

@app.sio.on('set_motors')
async def set_motors(sid, d=None):
  if pibo is None:
    return
  lst = motor_list(d.get('pos_lst')) if isinstance(d, dict) else None
  if lst is None:
    return
  pibo.set_motors(lst)

@app.sio.on('add_frame')
async def add_frame(sid, d=None):
  if pibo is None:
    return
  seq = to_num(d, 0, 3600000)
  if seq is None:
    return
  res = pibo.add_frame(seq)
  await emit('disp_motion', {'table':res})

@app.sio.on('delete_frame')
async def delete_frame(sid, d=None):
  if pibo is None:
    return
  seq = to_num(d, 0, 3600000)
  if seq is None:
    return
  res = pibo.delete_frame(seq)
  await emit('disp_motion', {'table':res})

@app.sio.on('init_frame')
async def init_frame(sid, d=None):
  if pibo is None:
    return
  res = pibo.init_frame()
  await emit('disp_motion',{'table':res})

@app.sio.on('play_frame')
async def play_frame(sid, d=None):
  if pibo is None:
    return
  cycle = to_num(d, 1, 100)
  if cycle is None:
    return
  pibo.play_frame(cycle)

@app.sio.on('stop_frame')
async def stop_frame(sid, d=None):
  if pibo is None:
    return
  pibo.stop_frame()

# 내 동작을 파일에 못 썼을 때(저장 공간이 꽉 참, 261222) — 목록은 예전 그대로이고 누른 화면에만 알린다
async def motion_save_fail(sid, ex):
  logging.error(f'[save_motions] Error: {ex}')
  await app.sio.emit('disp_motion', {'record': pibo.motion_j, 'error': 'motion_save_fail'}, to=sid)

@app.sio.on('add_motion')
async def add_motion(sid, d=None):
  if pibo is None:
    return
  if not isinstance(d, str) or d.strip() == '':
    return
  try:
    res = pibo.add_motion(d)
  except OSError as ex:
    await motion_save_fail(sid, ex)
    return
  await emit('disp_motion', {'record':res})

@app.sio.on('load_motion')
async def load_motion(sid, d=None):
  if pibo is None:
    return
  res = pibo.load_motion(str(d))
  await emit('disp_motion', {'table':res})

@app.sio.on('delete_motion')
async def delete_motion(sid, d=None):
  if pibo is None:
    return
  try:
    res = pibo.delete_motion(str(d))
  except OSError as ex:
    await motion_save_fail(sid, ex)
    return
  await emit('disp_motion', {'record':res})

@app.sio.on('reset_motion')
async def reset_motion(sid, d=None):
  if pibo is None:
    return
  try:
    res = pibo.reset_motion()
  except OSError as ex:
    await motion_save_fail(sid, ex)
    return
  await emit('disp_motion', {'record':res})

@app.sio.on('vision_sleep')
async def vision_sleep(sid, d='off'):
  if pibo is None:
    return
  pibo.vision_sleep = True if d == 'on' else False
  return await emit('vision_sleep', 'on' if pibo.vision_sleep else 'off')

# ── [기기] 칸(261216) — 센서 · 눈 LED · 가슴 화면. 몸통은 device_panel.py ──────────────
from device_panel import DevicePanel
devpanel = DevicePanel()
sensor_sids = set()          # [기기] 칸을 보고 있는 화면 — 하나라도 있으면 1초마다 센서를 보내고 인체감지를 켜 둔다
sensor_task = None

async def sensor_loop():
  global sensor_task
  try:
    pir_on = False
    while sensor_sids:
      if not pir_on:   # 부팅 서비스가 아직 안 떴으면 다음 바퀴에 다시(261216)
        pir_on = await asyncio.to_thread(devpanel.pir, True)
      try:
        d = await asyncio.to_thread(devpanel.read)
      except Exception as ex:
        logging.error(f'[sensor] {ex}')
        d = {}
      for sid in list(sensor_sids):
        await app.sio.emit('sensor', d, to=sid)
      await asyncio.sleep(1)
  finally:
    sensor_task = None
    try:
      await asyncio.shield(asyncio.to_thread(devpanel.pir, False))
    except Exception:
      pass

@app.sio.on('sensor_watch')
async def sensor_watch(sid, d='off'):
  global sensor_task
  if d == 'on':
    sensor_sids.add(sid)
    if sensor_task is None:
      sensor_task = asyncio.create_task(sensor_loop())
  else:
    sensor_sids.discard(sid)

@app.sio.on('disconnect')
async def on_disconnect(sid, *args):
  sensor_sids.discard(sid)

async def dev_status(sid, box, key, kind):
  await app.sio.emit('dev_status', {'box': box, 'key': key, 'kind': kind}, to=sid)

@app.sio.on('led')
async def led(sid, d=None):
  try:
    await asyncio.to_thread(devpanel.led, (d or {}).get('rgb'))
    await dev_status(sid, 'led', 'ld_on_done', 'ok')
  except RuntimeError as ex:   # 부팅 서비스가 답하지 않음(켜지는 중 등)
    logging.error(f'[led] {ex}')
    await dev_status(sid, 'led', 'dev_wait', 'err')
  except Exception as ex:
    logging.error(f'[led] {ex}')
    await dev_status(sid, 'led', 'dev_fail', 'err')

@app.sio.on('led_off')
async def led_off(sid, d=None):
  try:
    await asyncio.to_thread(devpanel.led_off)
    await dev_status(sid, 'led', 'ld_off_done', 'ok')
  except Exception as ex:
    logging.error(f'[led_off] {ex}')
    await dev_status(sid, 'led', 'dev_wait', 'err')

@app.sio.on('oled_text')
async def oled_text(sid, d=None):
  d = d if isinstance(d, dict) else {}
  try:
    await asyncio.to_thread(devpanel.oled_text, d.get('text', ''), d.get('size', 16), d.get('x', 0), d.get('y', 0))
    await dev_status(sid, 'oled', 'ol_sent', 'ok')
  except Exception as ex:
    logging.error(f'[oled_text] {ex}')
    await dev_status(sid, 'oled', 'dev_fail', 'err')

@app.sio.on('oled_clear')
async def oled_clear(sid, d=None):
  try:
    await asyncio.to_thread(devpanel.oled_clear)
    await dev_status(sid, 'oled', 'ol_cleared', 'ok')
  except Exception as ex:
    logging.error(f'[oled_clear] {ex}')
    await dev_status(sid, 'oled', 'dev_fail', 'err')

@app.sio.on('oled_reset')
async def oled_reset(sid, d=None):
  await asyncio.to_thread(devpanel.oled_reset)
  await dev_status(sid, 'oled', 'ol_reset_done', 'ok')

async def emit(key, data, callback=None):
  try:
    logging.debug(f'{key}')
    await app.sio.emit(key, data, callback=callback)
  except Exception as ex:
    logging.error(f'[emit] Error: {ex}')

if __name__ == '__main__':
  parser = argparse.ArgumentParser()
  parser.add_argument('--port', help='set port number', type=int, default=50000)
  args = parser.parse_args()

  import uvicorn
  uvicorn.run('run_tools:app', host='0.0.0.0', port=args.port, access_log=False)
