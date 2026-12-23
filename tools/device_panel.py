# 도구 [기기] 칸(261216, 파이보) — 센서 읽기 · 눈 LED · 가슴 화면(OLED 128x64)
# MCU 는 부팅 서비스(booting.py, 8080)가 혼자 맡는다. 여기서는 그 /device/<패킷> 에 묻기만 한다(Device 의 api 모드와 같은 길).
# 센서·배터리·어댑터는 부팅 서비스가 1초·10초마다 읽어 둔 값(#40 · #15 · #14)이라 MCU 를 더 바쁘게 하지 않는다.
# 화면(sensor) 쪽 코드: tools/static/devpanel.js
import os
import re
import subprocess
import threading
import urllib.parse

import requests

DEVICE_URL = os.environ.get('PIBO_DEVICE_URL', 'http://127.0.0.1:8080/device/')
NETWORK_DISP = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), 'system', 'network_disp.py')
PY = '/home/pi/.pyenv/bin/python3' if os.path.exists('/home/pi/.pyenv/bin/python3') else 'python3'


def _ask(pkt, timeout=2):
  """부팅 서비스에 MCU 패킷을 보내고 응답의 ':' 뒤를 돌려준다. 실패하면 ''"""
  try:
    r = requests.get(DEVICE_URL + urllib.parse.quote(pkt), timeout=timeout).json()
  except Exception:
    return ''
  parts = str(r).split(':', 1)
  return parts[1].strip() if len(parts) > 1 else ''


def _send(pkt, timeout=3):
  """LED·인체감지처럼 꼭 가야 하는 명령 — 부팅 서비스가 답하지 않으면 RuntimeError.
  부팅 서비스는 켜질 때 IP 를 기다리는 동안(최대 약 30초) /device 를 받지 않는다(261216 기기 — 업데이트 직후 LED 가 안 켜짐)"""
  try:
    r = requests.get(DEVICE_URL + urllib.parse.quote(pkt), timeout=timeout)
    body = r.json() if r.status_code == 200 else ''
  except Exception as ex:
    raise RuntimeError(f'mcu not ready: {ex}')
  if ':' not in str(body):
    raise RuntimeError(f'mcu no answer: {body!r}')
  return str(body).split(':', 1)[1].strip()


def _clamp(v, lo, hi, default):
  try:
    v = int(round(float(v)))
  except (TypeError, ValueError):
    return default
  return max(lo, min(hi, v))


class DevicePanel:
  def __init__(self):
    self._oled = None
    self._lock = threading.Lock()

  # ── 센서 ──────────────────────────────────────────
  def read(self):
    """{'touch': bool, 'pir': bool, 'battery': 0~100|None, 'dc': bool}"""
    items = (_ask('#40:!').split('-') + ['', '', '', ''])[:4]      # pir-touch-dc-button
    b = _ask('#15:!')
    m = re.match(r'\s*(\d+(?:\.\d+)?)', b)      # 기기는 '76%' 처럼 % 를 붙여 답한다(261223 — 전엔 숫자로 못 바꿔 늘 비어 있었다)
    battery = max(0, min(100, int(float(m.group(1))))) if m else None
    return {'touch': items[1] == 'touch', 'pir': items[0] == 'person', 'battery': battery,
            'dc': _ask('#14:!').upper() == 'ON'}

  def pir(self, on):
    """인체감지 센서 켜기·끄기(블록 [사람이 보이면]이 켜는 것과 같은 명령 #30). 보냈으면 True"""
    try:
      _send('#30:on!' if on else '#30:off!')
      return True
    except RuntimeError:
      return False

  # ── 눈 LED ────────────────────────────────────────
  def led(self, rgb):
    """rgb 3개(두 눈 같이) 또는 6개(앞 3칸 = 로봇 오른쪽 눈). 0~255 로 맞춘다"""
    if not isinstance(rgb, (list, tuple)) or len(rgb) not in (3, 6):
      raise ValueError('rgb must be 3 or 6 numbers')
    vals = [_clamp(v, 0, 255, 0) for v in rgb]
    code = '20' if len(vals) == 3 else '23'
    return _send(f'#{code}:{",".join(str(v) for v in vals)}!')

  def led_off(self):
    return _send('#20:0,0,0!')

  # ── 가슴 화면(OLED) ───────────────────────────────
  def _get_oled(self):
    if self._oled is None:
      from openpibo.oled import Oled       # 화면 잠금(flock)은 Oled 가 한다 — 다른 프로세스와 겹쳐 그리지 않게
      self._oled = Oled()
    return self._oled

  def oled_text(self, text, size=16, x=0, y=0):
    text = str(text or '')[:60]
    size = _clamp(size, 8, 48, 16)
    x = _clamp(x, 0, 127, 0)
    y = _clamp(y, 0, 63, 0)
    with self._lock:
      o = self._get_oled()
      o.clear(show=False)
      o.set_font(size=size)
      for i, line in enumerate(text.split('\n')):
        o.draw_text((x, y + i * int(round(size * 1.15))), line)
      o.show()

  def oled_clear(self):
    with self._lock:
      o = self._get_oled()
      o.clear()

  def oled_reset(self):
    """IP 화면으로 되돌린다(IDE 의 [로봇 화면 처음으로] 와 같은 일)"""
    p = subprocess.Popen([PY, NETWORK_DISP])
    threading.Thread(target=p.wait, daemon=True).start()   # 끝나면 거둔다(좀비 방지)
