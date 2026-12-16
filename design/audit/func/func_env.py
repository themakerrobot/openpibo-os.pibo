"""기능 검사 공용: 가짜 /home/pi 를 만들고 run_ide.py(·booting.py)를 띄운다.
이 컴퓨터의 /home/pi 를 지우고 다시 만든다 — 기기에서 돌리지 말 것(/home/pi/.OS_VERSION 이 piBo_ 로 시작하면 멈춘다)."""
import os, sys, shutil, subprocess, time, socket, signal, json
HERE = os.path.dirname(os.path.abspath(__file__))
PIBO = os.path.abspath(os.path.join(HERE, '..', '..', '..'))
FAKEBIN = os.path.join(HERE, 'fakebin')
PY = sys.executable
RESULTS = []

def lan_ip():
  s = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
  try:
    s.connect(('10.255.255.255', 1)); return s.getsockname()[0]
  except Exception:
    return '127.0.0.1'
  finally:
    s.close()

def product(repo):
  return 'pibrain' if 'pibrain' in os.path.basename(os.path.abspath(repo)).lower() else 'pibo'

def ck(cid, ok, detail=''):
  RESULTS.append((cid, bool(ok), detail))
  print(f"{cid} {'OK' if ok else 'FAIL'} {detail}".rstrip(), flush=True)

def finish():
  bad = [r for r in RESULTS if not r[1]]
  print(f'== {len(RESULTS) - len(bad)}/{len(RESULTS)} OK')
  sys.exit(1 if bad else 0)

def fake_env(repo, log='/tmp/func_fake.log'):
  """학생 프로그램이 가짜 openpibo 를 쓰게 하는 환경 변수(가짜를 만들고 돌려준다)"""
  sys.path.insert(0, os.path.join(HERE, 'fakeopenpibo'))
  import build
  out = f'/tmp/func_fake_{product(repo)}'
  build.build(repo, out)
  models = '/tmp/func_cache/openpibo_models/models'
  if not os.path.exists(os.path.join(models, 'motion_db.json')):
    os.makedirs('/tmp/func_cache/whl', exist_ok=True)
    subprocess.run([PY, '-m', 'pip', 'download', '-q', '--no-deps', 'openpibo-models==0.4.9', '-d', '/tmp/func_cache/whl'], check=True)
    import zipfile, glob
    zipfile.ZipFile(glob.glob('/tmp/func_cache/whl/openpibo_models-*.whl')[0]).extractall('/tmp/func_cache')
  return {'PYTHONPATH': out + ':' + os.path.join(HERE, 'fakeopenpibo', 'hwstub'), 'FAKE_MODELS': models,
          'FAKE_REAL_SRC': os.path.join(os.path.abspath(repo), 'openpibo'), 'FAKE_PRODUCT': product(repo),
          'FAKE_LOG': log, 'PATH': FAKEBIN + ':' + os.environ['PATH']}

def shadow(repo):
  """/home/pi/openpibo-os 가 가리킬 그림자 트리: 리포 그대로(링크)인데, 포트를 여는 앱(chat·cards·play·test)과
  기기 전용 스크립트(system.sh·network_disp.py)만 가짜(dummy/)로. IDE 가 띄우는 것을 기록만 하게"""
  out = f'/tmp/func_shadow_{product(repo)}'
  shutil.rmtree(out, ignore_errors=True); os.makedirs(out)
  fake = {'chat': ['run_chat.py'], 'cards': ['run_cards.py'], 'play': ['run_play.py'], 'test': ['test.py'],
          'system': ['network_disp.py', 'system.sh']}
  for n in os.listdir(repo):
    if n == '.git': continue
    src = os.path.join(os.path.abspath(repo), n)
    if n in fake:
      os.makedirs(os.path.join(out, n))
      for m in os.listdir(src):
        if m not in fake[n]: os.symlink(os.path.join(src, m), os.path.join(out, n, m))
      for m in fake[n]:
        shutil.copy(os.path.join(HERE, 'dummy', 'system.sh' if m == 'system.sh' else 'app.py'), os.path.join(out, n, m))
    else:
      os.symlink(src, os.path.join(out, n))
  os.symlink(os.path.join(os.path.abspath(repo), '.git'), os.path.join(out, '.git'))
  return out

def make_home(repo, fenv=None, shadow_tree=False):
  v = '/home/pi/.OS_VERSION'
  if os.path.exists(v) and open(v).read().startswith('piBo_') and os.path.exists('/proc/device-tree/model'):
    sys.exit('!! 기기처럼 보인다 — 멈춘다')
  shutil.rmtree('/home/pi', ignore_errors=True)
  for d in ['code', 'examples', 'myimage', 'myaudio', 'mymodel', '.pyenv/bin', '.model', 'media_usb',
            'openpibo-files/audio/music', '.kids/p/1']:
    os.makedirs('/home/pi/' + d, exist_ok=True)
  os.symlink(shadow(repo) if shadow_tree else os.path.abspath(repo), '/home/pi/openpibo-os')
  os.symlink('/home/pi/media_usb', '/home/pi/usb')
  if fenv:   # 학생 프로그램·IDE 가 띄우는 파이썬은 가짜 openpibo 로
    w = '/home/pi/.pyenv/bin/python3'
    open(w, 'w').write('#!/bin/sh\n' + ''.join(f"export {k}='{v}'\n" for k, v in fenv.items() if k != 'FAKE_LOG') +
                       'export FAKE_LOG="${FAKE_LOG:-%s}"\n' % fenv['FAKE_LOG'] + f'exec {PY} "$@"\n')
    os.chmod(w, 0o755)
  else:
    os.symlink(PY, '/home/pi/.pyenv/bin/python3')
  for f in os.listdir(os.path.join(repo, 'examples')):
    shutil.copy(os.path.join(repo, 'examples', f), '/home/pi/examples/')
  open('/home/pi/code/a.py', 'w').write('print("hi")\n')
  open('/home/pi/code/b.py', 'w').write('b\n')
  open('/home/pi/code/model.bin', 'wb').write(os.urandom(3000))
  open('/home/pi/.OS_VERSION', 'w').write('piBo_261215v1\n')
  shutil.copy(os.path.join(repo, 'kids/sounds/ding.wav'), '/home/pi/openpibo-files/audio/music/song1.wav')
  shutil.copy(os.path.join(repo, 'kids/sounds/ding.wav'), '/home/pi/myaudio/mine.wav')
  json.dump({'wave_me': {'init_def': 0, 'pos': [{'d': [0] * 10, 'seq': 0}]}}, open('/home/pi/mymotion.json', 'w'))

def env(log):
  e = dict(os.environ)
  e['PATH'] = FAKEBIN + ':' + e['PATH']
  e['FUNC_LOG'] = log
  e.setdefault('FAKE_STOP_SEC', '0')
  e['PYTHONDONTWRITEBYTECODE'] = '1'
  return e

def wait_port(port, t=30):
  for _ in range(t * 10):
    try:
      socket.create_connection(('127.0.0.1', port), 0.2).close(); return True
    except OSError:
      time.sleep(0.1)
  return False

def start(repo, port, script='ide/run_ide.py', log=None, extra_env=None, args=None):
  log = log or f'/tmp/func_{os.path.basename(script)}_{port}.calls'
  open(log, 'w').close()
  e = env(log)
  if extra_env: e.update(extra_env)
  cwd = os.path.join(repo, os.path.dirname(script))
  out = open(f'/tmp/func_{os.path.basename(script)}_{port}.log', 'w')
  p = subprocess.Popen([PY, os.path.basename(script)] + (args or ['--port', str(port)]), cwd=cwd, env=e,
                       stdout=out, stderr=subprocess.STDOUT, start_new_session=True)
  p.calls = log
  if not wait_port(port):
    stop(p); raise RuntimeError(f'{script} 가 {port} 에서 안 떴다 — /tmp/func_{os.path.basename(script)}_{port}.log')
  time.sleep(0.5)
  return p

def stop(p):
  try:
    os.killpg(p.pid, signal.SIGTERM); p.wait(5)
  except Exception:
    try: os.killpg(p.pid, signal.SIGKILL)
    except Exception: pass

def calls(p):
  return open(p.calls).read()
