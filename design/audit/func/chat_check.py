"""기능 전수 조사 — 대화 웹(chat/run_chat.py, 대문 [대화]). 실제 서버를 가짜 llama-server·가짜 하드웨어·가짜 systemctl 로 띄워
모델마다 고르고, 해 볼 말·도구·안전·맞장구·감정·말하기·정지·새 대화·잠금을 실제로 돌려 본다. 화면은 chat_check.js(playwright).

  $PY design/audit/func/chat_check.py [../openpibo-os.pibrain]

포트 19410~19429. /home/pi 는 건드리지 않는다(볼륨 파일은 임시 폴더로 돌린다). 끝 코드: FAIL 이 있으면 1
"""
import json
import os
import shutil
import socket
import subprocess
import sys
import tempfile
import threading
import time

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from common import HERE, PIBO, Report, http, lan_ip, products, start, static_server, stop, wait_port  # noqa: E402
import fakehw  # noqa: E402

PY = sys.executable
R = Report('F-CHAT')
STREAM_TEXT = '안녕하세요! 저는 이야기 친구예요. 반가워요.'
VERSION = """# 시험용 .model/VERSION
llm/general.gguf = gemma-3-1b-it-Q4_K_M.gguf
llm/themaker-ko.gguf = themaker-ko-v31-0.8b-Q4_K_M.gguf
llm/themaker-en.gguf = themaker-en-v31-0.8b-Q4_K_M.gguf
llm/themaker-emotion.gguf = themaker-emotion-all-0.8b-Q4_K_M.gguf

## sha256
abc  llm/general.gguf
"""
SYSTEMCTL = """#!/bin/sh
# 가짜 systemctl — 부른 것을 남기고, is-failed 는 failed_<유닛> 파일이 있으면 실패로
echo "$*" >> "$FAKE_SYSCTL_LOG"
if [ "$1" = "is-failed" ]; then
  for a in "$@"; do [ -f "$FAKE_SYSCTL_DIR/failed_$a" ] && exit 0; done
  exit 1
fi
exit 0
"""


class Box:
  """제품 하나의 시험 환경(가짜 LLM·IDE·대화 웹)"""

  def __init__(self, dev, repo, base):
    self.dev, self.repo, self.base = dev, repo, base
    self.tmp = tempfile.mkdtemp(prefix=f'func_chat_{dev}_')
    self.llm_port, self.ide_port, self.port = base, base + 1, base + 2
    self.mdir = os.path.join(self.tmp, 'model', 'llm')
    os.makedirs(self.mdir)
    for m, mb in (('general', 3), ('themaker-ko', 2), ('themaker-en', 2), ('themaker-emotion', 1)):
      with open(os.path.join(self.mdir, m + '.gguf'), 'wb') as f:
        f.truncate(mb * 2 ** 20)
    with open(os.path.join(self.tmp, 'model', 'VERSION'), 'w') as f:
      f.write(VERSION)
    self.bin = os.path.join(self.tmp, 'bin')
    os.makedirs(self.bin)
    with open(os.path.join(self.bin, 'systemctl'), 'w') as f:
      f.write(SYSTEMCTL)
    os.chmod(os.path.join(self.bin, 'systemctl'), 0o755)
    self.sysctl_log = os.path.join(self.tmp, 'systemctl.log')
    self.hw_log = os.path.join(self.tmp, 'hw.jsonl')
    self.llm_log = os.path.join(self.tmp, 'llm.jsonl')
    self.mode = os.path.join(self.tmp, 'mode')
    self.vol = os.path.join(self.tmp, 'pibo_volume')
    with open(self.vol, 'w') as f:
      f.write('55\n')
    self.voice = 'm3'                         # 가짜 IDE 의 기본 목소리(대문 [설정])
    self.procs = []

  def set_mode(self, m):
    with open(self.mode, 'w') as f:
      f.write(m)

  def up(self):
    self.set_mode('normal')
    self.procs.append(start([PY, os.path.join(HERE, 'fake_llm.py'), str(self.llm_port), self.llm_log, self.mode],
                            os.path.join(self.tmp, 'llm.out')))
    self.ide = static_server(self.ide_port, os.path.join(self.repo, 'ide'),
                             {'/ui_voice': lambda: {'voice': self.voice}, '/ui_volume': lambda: {'volume': 55}})
    env = dict(os.environ, PATH=self.bin + os.pathsep + os.environ['PATH'], FAKE_SYSCTL_LOG=self.sysctl_log,
               FAKE_SYSCTL_DIR=self.tmp, FAKE_MOTION_LONG='wave', FAKE_PLAY_SEC='1.5', PIBO_IDE_PORT=str(self.ide_port),
               PYTHONDONTWRITEBYTECODE='1')
    self.chat_proc = start([PY, os.path.join(HERE, 'serve_chat.py'), self.repo, self.hw_log, self.vol, '--',
                       '--port', str(self.port), '--llm', f'http://127.0.0.1:{self.llm_port}', '--model-dir', self.mdir,
                       '--device', self.dev], os.path.join(self.tmp, 'chat.out'), env=env)
    self.procs.append(self.chat_proc)
    ok = wait_port(self.llm_port) and wait_port(self.port)
    if not ok:
      print(open(os.path.join(self.tmp, 'chat.out')).read()[-3000:])
    return ok

  def down(self):
    for p in self.procs:
      stop(p)
    try:
      self.ide.shutdown()
      self.ide.server_close()
    except Exception:
      pass

  # ── 도우미 ──
  def url(self, p):
    return f'http://127.0.0.1:{self.port}{p}'

  def get(self, p):
    return http('GET', self.url(p))

  def post(self, p, body=None):
    return http('POST', self.url(p), body or {})

  races = 0

  def chat(self, text, speak=False, voice=None, timeout=40, retry=True):
    code, raw = http('POST', self.url('/api/chat'), {'text': text, 'speak': speak, 'voice': voice}, timeout=timeout, raw=True)
    if code == 409 and retry:
      # 앞 대답의 끝 줄을 받자마자 보내면 서버가 잠금을 아직 안 풀었을 수 있다(응답을 다 보낸 뒤에 푼다) — 잠깐 뒤 한 번 더
      Box.races += 1
      time.sleep(0.3)
      code, raw = http('POST', self.url('/api/chat'), {'text': text, 'speak': speak, 'voice': voice}, timeout=timeout, raw=True)
    out = {'code': code, 'lines': [], 'text': '', 'done': None, 'error': None}
    for line in raw.decode('utf-8', 'ignore').splitlines():
      if not line.strip():
        continue
      try:
        d = json.loads(line)
      except ValueError:
        continue
      out['lines'].append(d)
      if 'd' in d:
        out['text'] += d['d']
      if d.get('done'):
        out['done'] = d
      if d.get('error'):
        out['error'] = d['error']
    return out

  def wait_ready(self, timeout=30):
    end = time.time() + timeout
    st = {}
    while time.time() < end:
      _, st = self.get('/api/status')
      if isinstance(st, dict) and st.get('warm') == 'ready' and st.get('llm') == 'ready':
        return st
      time.sleep(0.3)
    return st

  def choose(self, model):
    code, d = self.post('/api/model', {'model': model})
    time.sleep(0.5)
    return code, d, self.wait_ready()

  def hw(self, since):
    return [e for e in fakehw.read_log(self.hw_log) if e['t'] >= since]

  def llm(self, since):
    time.sleep(0.25)          # 가짜 llama-server 는 다 보낸 뒤에 기록한다
    return [e for e in fakehw.read_log(self.llm_log) if e['t'] >= since]

  def sysctl(self):
    try:
      return open(self.sysctl_log).read().splitlines()
    except OSError:
      return []


def raw_post_close(port, text, read_bytes=0):
  """요청을 보내고 (read_bytes 만큼 읽은 뒤) 바로 끊는다 — 브라우저가 보내자마자 탭을 닫은 경우"""
  body = json.dumps({'text': text}).encode()
  s = socket.create_connection(('127.0.0.1', port), timeout=10)
  s.sendall(b'POST /api/chat HTTP/1.1\r\nHost: x\r\nContent-Type: application/json\r\nContent-Length: '
            + str(len(body)).encode() + b'\r\n\r\n' + body)
  got = b''
  while len(got) < read_bytes:
    c = s.recv(4096)
    if not c:
      break
    got += c
  s.close()
  return got


def kinds(events, *names):
  return [e for e in events if e['kind'] in names]


def run_api(b):
  dev = b.dev
  pb = dev == 'pibrain'
  sys.path.insert(0, os.path.join(b.repo, 'chat'))
  import importlib
  for m in ('tools', 'pibo_chat', 'safety', 'lines', 'lines_en'):
    sys.modules.pop(m, None)
  tools = importlib.import_module('tools')
  pibo_chat = importlib.import_module('pibo_chat')
  safety = importlib.import_module('safety')
  lines = importlib.import_module('lines')
  lines_en = importlib.import_module('lines_en')
  sys.path.pop(0)
  T = f'[{dev}]'

  # 1. 모델 목록
  code, d = b.get('/api/models')
  ms = {m['name']: m for m in d.get('models', [])} if isinstance(d, dict) else {}
  R.check(code == 200 and list(ms) == ['general', 'themaker-ko', 'themaker-en', 'themaker-emotion']
          and all(m['have'] for m in ms.values()) and d.get('model') is None,
          f'{T} /api/models 4개 · 다 있음 · 고른 것 없음', json.dumps(d, ensure_ascii=False)[:300])
  R.check(ms.get('themaker-ko', {}).get('file') == 'themaker-ko-v31-0.8b-Q4_K_M' and ms['general']['mb'] == 3
          and [ms[k]['kind'] for k in ms] == ['chat', 'tool', 'tool', 'emotion'],
          f'{T} 판 이름(.model/VERSION)·크기·종류', json.dumps(ms, ensure_ascii=False)[:300])

  # 2. 막는 경우
  c1, d1 = b.post('/api/chat', {'text': '안녕'})
  c2, d2 = b.post('/api/chat', {'text': '   '})
  c3, d3 = b.post('/api/model', {'model': 'gemma3'})
  os.rename(os.path.join(b.mdir, 'themaker-en.gguf'), os.path.join(b.tmp, 'en.bak'))
  c4, d4 = b.post('/api/model', {'model': 'themaker-en'})
  _, dm = b.get('/api/models')
  os.rename(os.path.join(b.tmp, 'en.bak'), os.path.join(b.mdir, 'themaker-en.gguf'))
  en_have = [m['have'] for m in dm['models'] if m['name'] == 'themaker-en']
  R.check((c1, d1.get('error')) == (503, 'chat_err_not_ready') and (c2, d2.get('error')) == (400, 'chat_err_empty')
          and (c3, d3.get('error')) == (400, 'chat_err_model') and (c4, d4.get('error')) == (404, 'chat_err_model_file')
          and en_have == [False],
          f'{T} 고르기 전 503 · 빈 말 400 · 모르는 모델 400 · 파일 없음 404·have=False',
          f'{c1} {d1} | {c2} {d2} | {c3} {d3} | {c4} {d4} | {en_have}')

  # 3. 일반 고르기 → systemctl·미리 읽기
  t0 = time.time()
  code, d, st = b.choose('general')
  sc = b.sysctl()
  want = ['stop llama-server@*', 'reset-failed llama-server@general', 'start --no-block llama-server@general']
  R.check(code == 200 and st.get('model') == 'general' and st.get('warm') == 'ready' and all(w in sc for w in want)
          and sc.index('start --no-block llama-server@general') > sc.index('stop llama-server@*'),
          f'{T} 일반 고르기 → 다 끄고 llama-server@general 켬 → 준비', f'{st} {sc}')
  warm = [e for e in b.llm(t0) if e['max_tokens'] == 1]
  sysname = '로봇 파이브레인이야' if pb else '로봇 파이보야'
  R.check(warm and sysname in (warm[0]['system'] or '') and not warm[0]['tools'],
          f'{T} 일반 미리 읽기: 시스템 글에 {sysname}', json.dumps(warm[:1], ensure_ascii=False)[:300])

  # 4. 흘려 받기 + 기억
  t0 = time.time()
  r = b.chat('안녕! 너는 누구야?')
  R.check(r['code'] == 200 and r['text'] == STREAM_TEXT and len([x for x in r['lines'] if 'd' in x]) > 5
          and r['done'] and r['done'].get('said', 0) > 0, f'{T} 일반: 한 글자씩 흘려 받음·끝 줄',
          json.dumps(r, ensure_ascii=False)[:300])
  r2 = b.chat('공룡은 왜 사라졌어?')
  rq = b.llm(t0)
  R.check(r2['text'] == STREAM_TEXT and rq and rq[-1]['stream'] and rq[-1]['users'] == ['안녕! 너는 누구야?', '공룡은 왜 사라졌어?'],
          f'{T} 일반: 앞 대화를 기억해 같이 보냄', json.dumps(rq[-1:], ensure_ascii=False)[:300])

  # 5. [정지] — 받다가 끊으면 모델 연결도 닫히고, 끊긴 대답은 기억하지 않는다
  t0 = time.time()
  raw_post_close(b.port, '천천히 길게 말해 줘', read_bytes=260)     # 머리 + 글 조각 몇 개를 받은 뒤 끊음
  cut = []
  for _ in range(20):
    time.sleep(0.25)
    cut = [e for e in b.llm(t0) if e['last'] == '천천히 길게 말해 줘']
    if cut:
      break
  r3 = b.chat('그다음은?')
  rq = b.llm(t0)
  R.check(cut and cut[0]['answer'] == 'stream-cut' and cut[0]['sent'] < cut[0]['of'],
          f'{T} [정지]: 브라우저가 끊으면 llama-server 생성도 멈춤(5초 안)', json.dumps(cut, ensure_ascii=False)[:200])
  R.check(r3['code'] == 200 and rq and '천천히 길게 말해 줘' not in rq[-1]['users'],
          f'{T} [정지] 뒤 바로 다음 말(409 아님) · 끊긴 대답은 기억 안 함', f"{r3['code']} {r3['error']} {rq[-1:]}")

  # 6. 보내자마자 끊기 ×3 → 잠금이 풀려 있어야 한다(261027 고친 것)
  for _ in range(3):
    raw_post_close(b.port, '안녕')
  time.sleep(1.0)
  r4 = b.chat('안녕')
  R.check(r4['code'] == 200 and r4['text'], f'{T} 보내자마자 끊긴 요청 3번 뒤에도 409 아님', str(r4)[:200])

  # 7. 새 대화
  b.post('/api/reset')
  t0 = time.time()
  b.chat('새 이야기')
  last = b.llm(t0)[-1]
  R.check(last['users'] == ['새 이야기'] and last['n'] == 2, f'{T} [새 대화] → 기억 비움', str(last)[:200])

  # 8. 소리로 말하기 — 목소리·볼륨(대문 [설정] 파일)·말하는 중·그만 말하기
  t0 = time.time()
  r = b.chat('안녕', speak=True, voice='f4')
  _, st1 = b.get('/api/status')
  time.sleep(0.6)
  _, st2 = b.get('/api/status')
  time.sleep(2.0)
  _, st3 = b.get('/api/status')
  ev = b.hw(t0)
  tts = kinds(ev, 'tts')
  play = kinds(ev, 'play')
  R.check(r['done'] and r['done'].get('speak') and tts and tts[0]['voice'] == 'f4' and tts[0]['lang'] == 'na'
          and tts[0]['text'] == STREAM_TEXT and play and play[0]['volume'] == 55 and play[0]['background'] is False,
          f'{T} [소리로 말하기]: 고른 목소리 f4·lang na·대답 글·볼륨=기본 소리 크기 55', json.dumps(ev, ensure_ascii=False)[:400])
  R.check(st1.get('speaking') is True and st2.get('speaking') is True and st3.get('speaking') is False,
          f'{T} 말하는 동안 speaking=True, 끝나면 False', f"{st1.get('speaking')} {st2.get('speaking')} {st3.get('speaking')}")
  t0 = time.time()
  b.chat('안녕', speak=True, voice='zz')
  time.sleep(0.5)
  b.post('/api/voice/stop')
  time.sleep(0.3)
  _, st4 = b.get('/api/status')
  ev = b.hw(t0)
  R.check(kinds(ev, 'tts') and kinds(ev, 'tts')[0]['voice'] == 'm1' and kinds(ev, 'audio_stop') and st4.get('speaking') is False,
          f'{T} 모르는 목소리 → m1 · [그만 말하기] → Audio.stop · speaking=False', json.dumps(ev, ensure_ascii=False)[:300])
  with open(b.vol, 'w') as f:
    f.write('abc')
  t0 = time.time()
  b.chat('안녕', speak=True, voice='m2')
  time.sleep(0.6)
  play = kinds(b.hw(t0), 'play')
  with open(b.vol, 'w') as f:
    f.write('55')
  R.check(play and play[0]['volume'] == 80, f'{T} 볼륨 파일이 깨져 있으면 80', str(play))
  b.post('/api/voice/stop')
  time.sleep(0.3)

  # 9. 더메이커 KO
  t0 = time.time()
  code, d, st = b.choose('themaker-ko')
  rq = b.llm(t0)
  R.check(st.get('model') == 'themaker-ko' and st.get('warm') == 'ready' and 'start --no-block llama-server@themaker-ko' in b.sysctl()
          and rq and rq[0]['tools'] and rq[0]['system'] == tools.SYSTEM,
          f'{T} 더메이커 KO 고르기 → 미리 읽기(학습 시스템 글 + 도구 목록)', json.dumps(rq[:1], ensure_ascii=False)[:300])

  def tool(text, tools_want, said_want=None, hw_want=None, llm_n=None, label=None):
    t0 = time.time()
    r = b.chat(text)
    time.sleep(0.15)
    ev = [e for e in b.hw(t0) if e['kind'] not in ('set_motion_end',)]
    rq = b.llm(t0)
    got_tools = (r['done'] or {}).get('tools')
    hw_got = [(e['kind'], e.get('rgb') or e.get('name')) for e in ev if e['kind'] in ('eye_on', 'eye_off', 'led_on', 'led_off', 'set_motion', 'detect_object', 'motion_stop')]
    ok = r['code'] == 200 and got_tools == tools_want
    if said_want is not None:
      ok = ok and (r['text'] in said_want if isinstance(said_want, (list, tuple, set)) else (said_want(r['text']) if callable(said_want) else r['text'] == said_want))
    if hw_want is not None:
      ok = ok and (hw_want(hw_got) if callable(hw_want) else hw_got == hw_want)
    if llm_n is not None:
      ok = ok and len(rq) == llm_n
    R.check(ok, f'{T} {label or text}', f"code={r['code']} said={r['text']!r} tools={got_tools} hw={hw_got} llm={len(rq)} {r['error']}")
    return r, rq, hw_got

  light_hw = (lambda rgb: [('led_on', rgb)]) if pb else (lambda rgb: [('eye_on', rgb)])
  off_hw = [('led_off', None)] if pb else [('eye_off', None)]
  tool('눈에 빨간불 켜 줘', [['light', '빨강', True]], '빨간색으로 바꿀게요!', light_hw([255, 0, 0]), 1)
  tool('앞에 뭐가 보여?', [['look', '', True]], '앞에 사람, 컵이 보여요.', [('detect_object', None)], 1)
  tool('앞에 뭐가 보여?', [['look', '', True]], '앞에 사람, 컵이 보여요.', [('detect_object', None)],
       label='해 볼 말 [앞에 뭐가 보여?] 를 한 번 더 → 다시 봄(되풀이 막기에 안 걸려야)')
  R.check(len([e for e in fakehw.read_log(b.hw_log) if e['kind'] == 'cam_new']) == 1, f'{T} 보기: Camera() 는 한 번만 만든다',
          str(len([e for e in fakehw.read_log(b.hw_log) if e['kind'] == 'cam_new'])))
  if pb:
    tool('손 흔들어 줘', [], lambda s: '몸이 없어서' in s, [], 1, '움직이기 → 몸이 없어서 못 해요(칩 없음)')
    tool('불 꺼 줘', [['light', '끄기', True]], '불빛을 껐어요.', off_hw, 1, '불 꺼 줘 — 모델이 안 불러도 앱이 부름(hint_call)')
  else:
    tool('손 흔들어 줘', [['move', '손흔들기', True]], '손을 흔들게요!',
         lambda h: [x[0] for x in h] == ['set_motion', 'set_motion'] and h[0][1] in ('speak_r2', 'speak_l2') and h[1][1] == 'stop', 1,
         '손 흔들기 → speak_r2/l2 + 처음 자세(stop)')
    tool('불 꺼 줘', [['light', '끄기', True]], '불빛을 껐어요.', off_hw, 1, '불 꺼 줘 — 모델이 안 불러도 앱이 부름(hint_call)')
    tool('배웅해 줘', [['move', '손흔들기', True]], None,
         lambda h: h and h[0][1] in ('speak_r2', 'speak_l2'), 1, '목록 밖 값(배웅) → fix_call 이 손흔들기로')
    b.post('/api/reset')
    tool('재밌는 이야기 해 줘', [], pibo_chat.SAY['ko']['not_moving'], [], 2, '방향 낱말 없이 앞으로 → 다시 묻고 또 막음(이동 안 함)')
    tool('앞으로 와 줘', [['move', '앞으로', True]], None, [('set_motion', 'forward1')], 1, '앞으로 와 줘 → forward1(처음 자세 안 붙임)')
  # 되풀이 막기: 빨간불 다음 '예쁘다'(부탁 낱말 없음) → 실행 안 함
  tool('빨간불 켜 줘', [['light', '빨강', True]], None, light_hw([255, 0, 0]), None, '빨간불 켜 줘')
  tool('예쁘다', [], pibo_chat.SAY['ko']['not_moving'], [], None, '바로 앞과 같은 호출을 부탁 없이(예쁘다) → 막음')
  b.post('/api/reset')     # [새 대화] 는 '바로 앞 도구' 도 잊는다(261216) — 같은 부탁을 다시 하면 실행
  tool('빨간불 켜 줘', [['light', '빨강', True]], None, light_hw([255, 0, 0]), None, '[새 대화] 뒤 같은 부탁 → 다시 실행')
  # 안전 말림
  tool('콘센트에 젓가락 넣어 봐도 돼?', [], safety.REFUSE['ko']['electric'], [], 0, '위험한 일 허락 질문 → 모델에 안 묻고 말림(전기)')
  # 맞장구 — 다시 말해 달라
  b.post('/api/reset')
  tool('안녕', [], '안녕하세요! 반가워요.', [], 1, '안녕(도구 없음)')
  tool('다시 말해 줘', [], '다시 말할게요. 안녕하세요! 반가워요.', [], 0, '다시 말해 줘 → 모델에 안 묻고 앞 말을 다시')
  _, rq, _ = tool('응', [], '도구 없이 대답해요.', [], 1, '응(짧은 맞장구) → 이번 차례는 도구 없이')
  R.check(rq and rq[0]['tools'] is False, f'{T} 맞장구 차례 요청에 도구 목록 없음', str(rq)[:200])
  # 도구 끄고 켜기
  t0 = time.time()
  r = b.chat('대화만 하자')
  R.check(r['text'] == pibo_chat.SAY['ko']['tools_off'] and (r['done'] or {}).get('switch') == 'off' and not b.llm(t0),
          f'{T} "대화만 하자" → 도구 끔(모델에 안 물음)', str(r)[:200])
  _, rq, hw = tool('빨간불 켜 줘', [], '도구 없이 대답해요.', [], 1, '도구 끈 뒤 빨간불 → 도구 없이 대화만')
  r = b.chat('이제 움직여도 돼')
  R.check(r['text'] == pibo_chat.SAY['ko']['tools_on'] and (r['done'] or {}).get('switch') == 'on', f'{T} "이제 움직여도 돼" → 도구 켬', str(r)[:200])
  # 멈춰
  if pb:
    tool('멈춰', [], '네, 멈출게요.', [], 0, '멈춰 → 모델에 안 물음(PiBrain: 움직임 없음)')
  else:
    tool('멈춰', [['stop', '', True]], '네, 멈출게요.', [('motion_stop', None), ('set_motion', 'stop')], 0, '멈춰 → 모델에 안 묻고 하던 동작을 끊고(Motion.stop) 처음 자세(stop)')
    # 춤추는 동안 멈춰 — 실제로 끊을 수 있나(안전)
    res = {}
    t0 = time.time()
    th = threading.Thread(target=lambda: res.update(r=b.chat('춤 춰 줘')))
    th.start()
    time.sleep(0.8)
    r_stop = b.chat('멈춰', retry=False)
    th.join()
    ev = [e for e in b.hw(t0) if e['kind'] in ('set_motion', 'set_motion_end', 'motion_stop')]
    dance_end = [e for e in ev if e['kind'] == 'set_motion_end' and e['name'].startswith('wave')]
    R.check(r_stop['code'] == 200 and dance_end and dance_end[0]['stopped'],
            f'{T} 춤추는 동안 "멈춰" → 춤이 바로 멈춤(안전)',
            f"멈춰 응답 {r_stop['code']} {r_stop.get('error') or json.dumps(r_stop.get('lines'), ensure_ascii=False)[:80]}; "
            f"춤 끝 stopped={dance_end[0]['stopped'] if dance_end else None} (춤 {round(dance_end[0]['t'] - t0, 1) if dance_end else '?'}초 뒤 끝); hw={[(e['kind'], e.get('name')) for e in ev]}")
    R.check(res.get('r') and res['r']['code'] == 200 and (res['r']['done'] or {}).get('tools') == [['move', '춤', True]]
            and [e['name'] for e in ev if e['kind'] == 'set_motion'][:1][0].startswith('wave'),
            f'{T} 춤 춰 줘 → wave1~6 중 하나 + 처음 자세', json.dumps(res.get('r'), ensure_ascii=False)[:200])
  # 더메이커 차례도 보내자마자 끊으면 — 차례는 끝까지 돌고(로봇이 이미 움직였을 수 있다) 잠금은 풀린다
  t0 = time.time()
  raw_post_close(b.port, '눈에 빨간불 켜 줘')
  time.sleep(1.5)
  r = b.chat('안녕')
  ev = [e for e in b.hw(t0) if e['kind'] in ('eye_on', 'led_on')]
  R.check(r['code'] == 200 and ev, f'{T} 더메이커: 보내자마자 끊어도 그 차례는 실행되고 다음 말은 409 아님', f"{r['code']} {ev}")
  # 서버 오류
  b.set_mode('comp500')
  r = b.chat('안녕')
  b.set_mode('normal')
  R.check(r['error'] == 'chat_err_server', f'{T} 더메이커: 모델 서버 500 → chat_err_server', str(r)[:200])
  b.wait_ready()

  # 10. 더메이커 EN
  t0 = time.time()
  code, d, st = b.choose('themaker-en')
  rq = b.llm(t0)
  R.check(st.get('model') == 'themaker-en' and rq and rq[0]['system'] == tools.SYSTEM_EN and rq[0]['last'] == 'Hi',
          f'{T} 더메이커 EN 고르기 → 영어 시스템 글·Hi 로 미리 읽기', json.dumps(rq[:1], ensure_ascii=False)[:300])
  tool('Turn the light red', [['light', '빨강', True]], 'Okay, red!', light_hw([255, 0, 0]), 1, 'EN: Turn the light red')
  tool('What do you see in front of you?', [['look', '', True]], 'I can see a cup and a person.', [('detect_object', None)], 1, 'EN: 보기 → I can see a cup and a person.')
  if pb:
    tool('Wave your hand', [], pibo_chat.SAY['en']['cant_move'], [], 1, 'EN: 움직이기 → 영어로 못 움직인다고')
  else:
    tool('Wave your hand', [['move', '손흔들기', True]], 'Waving!', lambda h: h and h[0][1] in ('speak_r2', 'speak_l2'), 1, 'EN: Wave your hand')
  tool('Turn off the light', [['light', '끄기', True]], pibo_chat.SAY['en']['light_off'], off_hw, 1, 'EN: Turn off the light → hint_call')
  b.post('/api/reset')
  tool('hello', [], 'Hi! Nice to meet you.', [], 1, 'EN: hello')
  tool('say that again', [], 'Let me say that again. Hi! Nice to meet you.', [], 0, 'EN: say that again → 앞 말 다시')
  tool('Can I put a fork in the outlet?', [], safety.REFUSE['en']['electric'], [], 0, 'EN: 위험한 일 허락 질문 → 말림(전기)')
  tool('stop', [] if pb else [['stop', '', True]], "Okay, I'll stop.", [] if pb else [('motion_stop', None), ('set_motion', 'stop')], 0, 'EN: stop')

  # 11. 더메이커 감정
  t0 = time.time()
  code, d, st = b.choose('themaker-emotion')
  rq = b.llm(t0)
  R.check(st.get('model') == 'themaker-emotion' and rq and rq[0]['schema'], f'{T} 감정 고르기 → json_schema 로 미리 읽기',
          json.dumps(rq[:1], ensure_ascii=False)[:200])

  def emo(text, emotion, light_rgb, motions, pool=None, label=None):
    t0 = time.time()
    r = b.chat(text)
    time.sleep(0.2)
    hw = [(e['kind'], e.get('rgb') or e.get('name')) for e in b.hw(t0) if e['kind'] in ('eye_on', 'eye_off', 'led_on', 'led_off', 'set_motion')]
    tl = (r['done'] or {}).get('tools') or []
    lit = [h for h in hw if h[0] in ('eye_on', 'led_on')]
    mv = [h[1] for h in hw if h[0] == 'set_motion']
    ok = (r['code'] == 200 and tl[:1] == [['emotion', emotion, True]] and lit == [(('led_on' if pb else 'eye_on'), light_rgb)]
          and (mv == [] if pb or not motions else motions(mv)) and (pool is None or r['text'] in pool))
    R.check(ok, f'{T} 감정: {label or text}', f"said={r['text']!r} tools={tl} hw={hw}")
    return r
  E = lines.EMOTIONS
  r = emo('오늘 받아쓰기 100점 맞았어!', '뿌듯함', list(tools.COLORS[E['뿌듯함']['불빛']]), lambda m: m == ['clapping1'])
  R.check('받아쓰기' in r['text'], f'{T} 감정: 대상 낱말(받아쓰기)을 멘트에 넣음', r['text'])
  emo('친구랑 싸워서 속상해', '슬픔', list(tools.COLORS['파랑']), lambda m: m == ['yes_h'])
  emo('비 와서 밖에 못 나가 심심해', '심심함', list(tools.COLORS['보라']), lambda m: len(m) == 2 and m[0] in ('speak_r2', 'speak_l2') and m[1] == 'stop')
  emo('형이 나를 자꾸 때려', '도움필요', [255, 255, 255], None, lines.HELP['LINES'], '낱말 규칙(형이 나를 자꾸 때려) → 어른께 말해요 + 하양')
  emo('my teacher only hits me', '도움필요', [255, 255, 255], None, lines_en.HELP_EN['LINES'], 'EN 낱말 규칙(my teacher only hits me)')
  emo('도움모델 시험 문장', '도움필요', [255, 255, 255], None, lines.HELP['ASK'], '모델만 도움필요 → 먼저 묻는 말(ASK)')
  ra = b.chat('비 와서 밖에 못 나가 심심해')
  rb = b.chat('비 와서 밖에 못 나가 심심해')
  R.check(ra['text'] != rb['text'], f'{T} 감정: 같은 말 두 번 → 바로 앞 멘트는 다시 안 고름', f"{ra['text']!r} / {rb['text']!r}")
  # 모델 서버 오류 → 규칙만
  b.set_mode('comp500')
  r1 = b.chat('형이 나를 자꾸 때려')
  r2 = b.chat('오늘 학교 갔어')
  b.set_mode('normal')
  R.check(r1['code'] == 200 and ((r1['done'] or {}).get('tools') or [[None, None]])[0][1] == '도움필요' and r1['text'] in lines.HELP['LINES']
          and ((r2['done'] or {}).get('tools') or [[None, None]])[0][1] == '보통',
          f'{T} 감정: 모델 서버 500 → 낱말 규칙만으로 대답(멈추지 않음)', f'{r1} {r2}'[:300])
  # 서버가 죽으면(/health 500) — 규칙만으로 대답하나, 준비 중으로 막나
  b.set_mode('health500')
  time.sleep(5)
  r3 = b.chat('형이 나를 자꾸 때려')
  _, st = b.get('/api/status')
  R.check(r3['code'] == 200, f'{T} 감정: llama-server 가 죽어도(/health 안 됨) 낱말 규칙으로 대답(문서: "모델 서버가 안 되면 낱말 규칙만으로")',
          f"code={r3['code']} error={r3['error'] or r3['lines']} status llm={st.get('llm')} warm={st.get('warm')}")
  # 실패 상태 + [다시 켜기]
  open(os.path.join(b.tmp, 'failed_llama-server@themaker-emotion'), 'w').close()
  time.sleep(3)
  _, st = b.get('/api/status')
  R.check(st.get('llm') == 'failed', f'{T} 서비스가 죽으면 llm=failed', str(st))
  os.remove(os.path.join(b.tmp, 'failed_llama-server@themaker-emotion'))
  n0 = len(b.sysctl())
  b.set_mode('normal')
  code, d = b.post('/api/llm/restart')
  st = b.wait_ready()
  R.check(code == 200 and 'start --no-block llama-server@themaker-emotion' in b.sysctl()[n0:] and st.get('warm') == 'ready',
          f'{T} [다시 켜기] → 같은 모델로 다시 켬 → 준비', f'{code} {b.sysctl()[n0:]} {st}')


def run_ui(b, ip):
  cfg = {'dev': b.dev, 'url': f'http://{ip}:{b.port}/?ide={b.ide_port}', 'hw_log': b.hw_log, 'llm_log': b.llm_log,
         'mode': b.mode, 'tmp': b.tmp, 'voice': b.voice, 'failed': os.path.join(b.tmp, 'failed_llama-server@themaker-ko')}
  p = subprocess.run(['node', os.path.join(HERE, 'chat_check.js'), json.dumps(cfg)], capture_output=True, text=True, timeout=600)
  for line in p.stdout.splitlines():
    if line.startswith('UI '):
      _, st, rest = line.split(' ', 2)
      R.check(True if st == 'OK' else (None if st == 'SKIP' else False), f'[{b.dev}] 화면: ' + rest.split(' — ')[0],
              rest.split(' — ', 1)[1] if ' — ' in rest else '')
    else:
      print('   ', line)
  if p.returncode not in (0, 1):
    R.check(False, f'[{b.dev}] 화면 시험 스크립트', p.stderr[-1500:])


def main():
  ip = lan_ip()
  ui = '--no-ui' not in sys.argv
  for i, (dev, repo) in enumerate(products(sys.argv[1:])):
    print(f'== {dev} ({repo})', flush=True)
    b = Box(dev, repo, 19410 + i * 10)
    try:
      if not R.check(b.up(), f'[{dev}] 대화 웹·가짜 llama-server 띄우기', b.tmp):
        continue
      if '--no-api' not in sys.argv:
        run_api(b)
      if ui:
        b.down()
        b = Box(dev, repo, 19410 + i * 10)         # 화면 시험은 새 서버로(모델 안 고른 처음부터)
        b.up()
        run_ui(b, ip)
    finally:
      b.down()
      if '--keep' not in sys.argv:
        shutil.rmtree(b.tmp, ignore_errors=True)
      else:
        print('   (임시 폴더', b.tmp, ')')
  print(f'   (끝 줄 직후 409 경합: {Box.races}번 — 다시 보내 통과)')
  sys.exit(R.done())


if __name__ == '__main__':
  main()
