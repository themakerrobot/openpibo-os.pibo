"""H/W 검수 기능 검사(261222) — 대문 [설정] → [H/W 검수] 가 여는 test/test.py(50050)와 그 화면.

  $PY design/audit/func/hwtest_check.py ../openpibo-os.pibrain      # 파이보 리포에서

가짜 장치(fakehw/)로 실제 검수 서버를 띄운다. 제품마다 서버 셋을 같이 돌려 약 1분:
  ① 정상 — 화면에서 [Run all tests] 를 눌러 항목마다 장치가 받은 명령까지 맞춰 본다(hwtest_ui.js)
  ② 고장 — 카메라·마이크 없음·소리 파일 없음 → FAIL 과 이유, 안 누른 버튼, 확인창 [취소] → FAIL
  ③ 끝나기 — 신호가 끊기면 스스로 꺼짐 · [Shut down] 이 보내는 명령
결과 F-HW-<n>(파이보) · F-BHW-<n>(piBrain) OK|FAIL. 시리얼 포트 /dev/ttyS0 는 서버 안에서만 빈 파일로 바꿔 보인다.
"""
import os, sys, json, time, stat, subprocess, threading
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from ftools_lib import Srv, FakeMCU, ck, finish, lan_ip, PIBO, HERE
import requests

BRAIN = os.path.abspath(sys.argv[1]) if len(sys.argv) > 1 else None
NET = '/home/pi/openpibo-os/system/network_disp.py'
SOUND = 'openpibo-files/audio/effect/opening.mp3'


def home(sound=True):
  def prep(h):
    open(os.path.join(h, '.OS_VERSION'), 'w').write('piBo_TEST_v1\n')
    if sound:
      os.makedirs(os.path.dirname(os.path.join(h, SOUND)), exist_ok=True)
      open(os.path.join(h, SOUND), 'wb').write(b'mp3')
    # piBrain 은 sudo 없이 가상환경 파이썬으로 IP 화면을 그린다 — 부른 것만 적는다
    d = os.path.join(h, '.pyenv/bin'); os.makedirs(d, exist_ok=True)
    p = os.path.join(d, 'python3')
    open(p, 'w').write('#!/bin/sh\necho "{\\"t\\":0,\\"k\\":\\"bin\\",\\"bin\\":\\"venvpy\\",\\"argv\\":[\\"$1\\"]}" >> "$FAKEHW_LOG"\n')
    os.chmod(p, 0o755)
  return prep


def net_shown(s, since=0):
  return sum(1 for a in s.bins('sudo', since) + s.bins('venvpy', since) if a and a[-1] == NET)


def ui(cfg):
  r = subprocess.run(['node', os.path.join(HERE, 'hwtest_ui.js'), json.dumps(cfg)], capture_output=True, text=True, timeout=240,
                     env=dict(os.environ, NODE_PATH=os.environ.get('NODE_PATH', '/opt/node-tools/node_modules')))
  for line in r.stdout.splitlines():
    p = line.split(' ', 2)
    if len(p) >= 2 and p[1] in ('OK', 'FAIL'):
      ck(p[0], p[1] == 'OK', p[2] if len(p) > 2 else '')
    else:
      print('   ui:', line)
  if r.returncode not in (0, 1):
    ck(cfg['pre'] + '-UI', False, 'hwtest_ui.js 오류: ' + r.stderr[-1200:])


def product(pre, repo, base):
  brain = pre == 'F-BHW'
  tty = f'/tmp/hwtty_{base}'; open(tty, 'w').close()
  mcu, mcu2 = FakeMCU(base + 5), FakeMCU(base + 6)      # 고장·끝나기 서버는 따로(받은 명령이 섞이지 않게)
  mcu.state.update(pir='person', touch='touch', battery='76%')
  env, env2 = [{'FAKEHW_MCU_PORT': str(x.port), 'FAKEHW_MIC': '1'} for x in (mcu, mcu2)]
  binds = {'/dev/ttyS0': tty} if os.path.exists('/dev/ttyS0') else {}
  mk = lambda n, **k: Srv(repo, base + n, app='test', binds=binds, **k)
  good = mk(0, env=env, prepare=home())
  bad = mk(1, env=env2, prepare=home(sound=False), ctl={'mic_missing': True, 'board_cam_fail': True})
  end = mk(2, env=dict(env2, FAKEHW_IDLE='4'), prepare=home())
  try:
    ts = [threading.Thread(target=x.start) for x in (good, bad, end)]
    [t.start() for t in ts]; [t.join() for t in ts]
    ts = [threading.Thread(target=f, args=(pre, brain, x, mcu, tty)) for f, x in ((run_good, good), (run_bad, bad), (run_end, end))]
    [t.start() for t in ts]; [t.join() for t in ts]
    for n, x in (('', good), ('b', bad), ('e', end)):
      pr = x.problems()
      ck(f'{pre}-API{n}', not pr, json.dumps(pr[:4], ensure_ascii=False) if pr else '서명·속성 불일치 0')
  finally:
    [x.cleanup() for x in (good, bad, end)]; mcu.close(); mcu2.close(); os.path.exists(tty) and os.remove(tty)


def run_good(pre, brain, s, mcu, tty):
  inf = requests.get(s.url('/api/system-info')).json()
  ck(f'{pre}-1', inf['os_version'] == 'piBo_TEST_v1' and inf['memory'] == '2.0 GB' and inf['library'].startswith('openpibo-python ')
     and (brain or inf['firmware'] == 'ok'), f'기기 정보 {inf}')
  ck(f'{pre}-2', requests.post(s.url('/api/test/nothing')).status_code == 404, '없는 시험 이름은 404')
  m, i = s.mark(), mcu.mark()
  if brain:
    # 버튼 1~4 를 0.3초씩(짧게) 눌러 본다 — 버튼 시험이 시작되면
    def press():
      t0 = time.time()
      while time.time() - t0 < 60 and not os.path.exists(os.path.join(s.w, 'press')):
        time.sleep(0.1)
      for b in (1, 2, 3, 4):
        time.sleep(0.9); s.set(buttons=[b]); time.sleep(0.3); s.set(buttons=[])
    threading.Thread(target=press, daemon=True).start()
  ui({'mode': 'good', 'pre': pre, 'ip': lan_ip(), 'port': s.port, 'brain': brain, 'w': s.w})
  log = s.log(m)
  plays = s.bins('play', m)
  ck(f'{pre}-20', any(SOUND in ' '.join(a) for a in plays) and any(a and 'pkill' in a and 'play' in a for a in s.bins('sudo', m)),
     f'[Speaker] opening.mp3 를 틀고 5초 뒤 멈춤 {plays[:2]}')
  imgs = [r for r in log if r['k'] == 'lcd' and r.get('op') == 'image']
  ck(f'{pre}-21', len(imgs) >= (3 if brain else 2) and net_shown(s, m) >= (2 if brain else 1),
     f'화면 시험 — 그림 {len(imgs)}번(크기 {imgs[0]["size"] if imgs else None}) 뒤 IP 화면으로 {net_shown(s, m)}번')
  if brain:
    leds = [r['rgb'] for r in log if r['k'] == 'led']
    ck(f'{pre}-22', leds[-4:] == [[255, 0, 0], [0, 255, 0], [0, 0, 255], [0, 0, 0]], f'[LED] 빨강 → 초록 → 파랑 → 끔 {leds[-4:]}')
  else:
    pk = mcu.sent(i)
    led = [p for p in pk if p.startswith('#20:')]
    ck(f'{pre}-22', led == ['#20:255,0,0!', '#20:0,255,0!', '#20:0,0,255!', '#20:0,0,0!'], f'[Neopixel] {led}')
    sv = s.bins('servo', m)
    wr = [a for a in sv if a[0] == 'write']
    seq = {n: [int(a[2]) for a in wr if a[1] == str(n)] for n in range(10)}
    ck(f'{pre}-23', all(v == [100, -100, 0] for v in seq.values()), f'[Servo] 모터 10개가 +10° → −10° → 0° {seq}')
    pir = [p for p in pk if p.startswith('#30:')]
    ck(f'{pre}-24', pir == ['#30:on!', '#30:off!'] and pk.count('#40:!') == 20, f'[Sensors] PIR 켬 → 20번 읽기 → PIR 끔 {pir} · 읽기 {pk.count("#40:!")}')
    rec = s.bins('arecord', m)
    ck(f'{pre}-25', len(rec) == 1 and any('stream.wav' in ' '.join(a) for a in plays) and not os.path.exists(os.path.join(s.repo, 'test/stream.wav')),
       '[Microphone] 녹음 → 재생 → 임시 파일 지움')
  # 화면을 닫으면(ui 끝에서 닫음) 서버가 스스로 내려간다
  t0 = time.time()
  while time.time() - t0 < 10 and s.proc.poll() is None:
    time.sleep(0.2)
  ck(f'{pre}-26', s.proc.poll() is not None, f'검수 화면을 닫으면 서버가 꺼짐 ({time.time() - t0:.1f}초)')


def run_bad(pre, brain, s, mcu, tty):
  ui({'mode': 'bad', 'pre': pre, 'ip': lan_ip(), 'port': s.port, 'brain': brain, 'w': s.w})


def run_end(pre, brain, s, mcu, tty):
  # 신호(ping)를 보내는 동안은 살아 있고, 끊기면 스스로 내려간다
  t0 = time.time()
  while time.time() - t0 < 7:
    requests.get(s.url('/api/ping')); time.sleep(1)
  alive = s.proc.poll() is None
  m = s.mark()
  r = requests.post(s.url('/api/halt')).json()
  time.sleep(0.5)
  ck(f'{pre}-31', 'shutting down' in r.get('message', '') and ['shutdown', '-h', 'now'] in s.bins('sudo', m) and '#11:!' in open(tty).read()
     if not brain else ['shutdown', '-h', 'now'] in s.bins('sudo', m) or ['shutdown', '-h', 'now'] in s.bins('shutdown', m),
     f'[Shut down] {r} · {s.bins("sudo", m)} · 시리얼 {open(tty).read().strip()!r}')
  t0 = time.time()
  while time.time() - t0 < 12 and s.proc.poll() is None:
    time.sleep(0.2)
  ck(f'{pre}-30', alive and s.proc.poll() is not None, f'신호가 있는 동안 살아 있고(7초) 끊기면 {time.time() - t0:.1f}초 뒤 꺼짐(기준 4초)')


if __name__ == '__main__':
  ts = [threading.Thread(target=product, args=('F-HW', PIBO, 19340))]
  if BRAIN:
    ts.append(threading.Thread(target=product, args=('F-BHW', BRAIN, 19350)))
  [t.start() for t in ts]; [t.join() for t in ts]
  finish()
