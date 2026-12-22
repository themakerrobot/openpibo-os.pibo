"""논리 검사(F-LOGIC) — 두 제품의 앱 여섯(코딩·도구·AI 가르치기·대화·카드 코딩·로봇 놀이)을 실제 서버(가짜 로봇)로 띄우고
버튼을 하나씩 눌러 '고른 것이 멋대로 안 바뀌는지 · [취소]면 그대로인지 · 이름대로 하는지' 를 본다(261222, 사용자).
   $PY design/audit/func/logic_check.py [../openpibo-os.pibrain]
   LOGIC_LIST=1 눌러 본 것·바뀐 것을 모두 적는다 · LOGIC_ONLY=code,tools 앱만 · LOGIC_DEV=pibo 제품만
※ 가짜 /home/pi 를 만든다 — ide·ui·boot 묶음과 같이 돌리지 말 것"""
import json
import os
import shutil
import subprocess
import sys
import tempfile
import traceback

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import func_env as F
import ftools_lib as T
import chat_check
import classifier_check
import cards_check
import play_check
from common import Report, lan_ip, products, start, stop, wait_port

R = Report('F-LOGIC')
ONLY = [x for x in os.environ.get('LOGIC_ONLY', '').split(',') if x]


def run(dev, repo, base, ip):
  use = lambda a: not ONLY or a in ONLY
  tmp = tempfile.mkdtemp(prefix=f'func_logic_{dev}_')
  off = []                                            # 끌 때 부를 것
  cfg = {'dev': dev, 'ip': ip}
  try:
    # 코딩(IDE) — 글꼴·문구(ko2en.js)를 다른 앱도 여기서 받는다
    fenv = F.fake_env(repo, log=os.path.join(tmp, 'ide_fake.log'))
    F.make_home(repo, fenv, shadow_tree=True)
    ide = F.start(repo, base)
    off.append(lambda: F.stop(ide))
    cfg['ide'] = f'http://{ip}:{base}'
    if use('tools'):
      env = {'PIBO_IDE_PORT': str(base)}
      if dev == 'pibo':
        mcu = T.FakeMCU(base + 5)
        off.append(mcu.close)
        env['PIBO_DEVICE_URL'] = mcu.url
      else:
        env['FAKEHW_MIC'] = '1'
      s = T.Srv(repo, base + 1, env=env).start()
      off.append(s.cleanup)
      cfg['tools'] = f'http://{ip}:{base + 1}/'
    if use('classifier'):
      ctl = os.path.join(tmp, 'ctl')
      os.makedirs(ctl)
      img = classifier_check.make_images(os.path.join(tmp, 'img'))
      open(os.path.join(ctl, 'size'), 'w').write('640x480' if dev == 'pibo' else '480x640')
      open(os.path.join(ctl, 'default'), 'w').write(img['image']['train']['빨간 공'])
      p = start([F.PY, os.path.join(HERE, 'serve_classify.py'), repo, os.path.join(tmp, 'cls.jsonl'), str(base + 2)], os.path.join(tmp, 'cls.out'),
                env=dict(os.environ, FAKECAM_CTL=ctl, PIBO_MODEL_ROOT=os.path.join(tmp, 'mymodel'), PYTHONDONTWRITEBYTECODE='1', PIBO_IDE_PORT=str(base)))
      off.append(lambda: stop(p))
      wait_port(base + 2)
      cfg['classifier'] = f'http://{ip}:{base + 2}/'
    if use('chat'):
      b = chat_check.Box(dev, repo, base + 10)
      off.append(lambda: (b.down(), shutil.rmtree(b.tmp, ignore_errors=True)))
      b.up()
      cfg['chat'] = f'http://{ip}:{b.port}/?ide={base}'
    if use('cards'):
      c = cards_check.Server(repo, dev, f'logic_{dev}', ide_port=base)
      off.append(c.stop)
      cfg['cards'] = f'http://{ip}:{c.port}/?ide={base}'
    if use('play'):
      d = os.path.join(tmp, 'play', 'kids')
      os.makedirs(d)
      play_check.preset_pet(d)
      y = play_check.Server(repo, dev, base + 4, d, ide_port=base).start()
      off.append(y.stop)
      cfg['play'] = f'http://{ip}:{base + 4}/?ide={base}'
    r = subprocess.Popen(['node', os.path.join(HERE, 'logic_check.js'), json.dumps(cfg)], stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True)
    for line in r.stdout:
      if line.startswith('LOGIC '):
        _, st, rest = line.rstrip('\n').split(' ', 2)
        name, _, det = rest.partition(' — ') if st == 'OK' else rest.rpartition(' — ') if rest.count(' — ') == 1 else _split(rest)
        R.check(st == 'OK', f'[{dev}] {rest if st == "OK" else name}', det)
      else:
        print(line.rstrip('\n'), flush=True)
    r.wait()
    if r.returncode not in (0, 1):
      R.check(False, f'[{dev}] 화면 시험 스크립트', r.stderr.read()[-1500:])
  except Exception:
    R.check(False, f'[{dev}] 검사 도중 예외', traceback.format_exc()[-1500:])
  finally:
    for f in reversed(off):
      try:
        f()
      except Exception:
        pass
    shutil.rmtree(tmp, ignore_errors=True)


def _split(rest):
  # 'N개 — 상관없는 선택은 그대로 — 자세히' 처럼 이름에도 — 가 있다: 두 번째부터가 자세히
  a, b, c = rest.split(' — ', 2)
  return f'{a} — {b}', '', c


if __name__ == '__main__':
  host = lan_ip()
  want = os.environ.get('LOGIC_DEV')
  for i, (name, path) in enumerate(products(sys.argv[1:])):
    if not want or want == name:
      print(f'== {name} ({path})', flush=True)
      run(name, path, 19240 + i * 30, host)
  sys.exit(R.done())
