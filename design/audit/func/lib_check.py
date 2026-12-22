"""라이브러리 함수 검사(261222) — 앱·블록 어디서도 부르지 않아 다른 묶음이 닿지 않는 학생용 파이썬 함수.

  $PY design/audit/func/lib_check.py ../openpibo-os.pibrain

실제 openpibo 를 가짜 하드웨어(fakehw/stubs · bin) 위에서 그대로 부른다(lib_run.py). F-LIB-<n>(파이보) · F-BLIB-<n>(piBrain)
"""
import os, sys, threading
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from ftools_lib import Srv, FakeMCU, ck, finish, PIBO

BRAIN = os.path.abspath(sys.argv[1]) if len(sys.argv) > 1 else None


def product(pre, repo, port):
  mcu = FakeMCU(port + 1); mcu.state.update(pir='person', touch='touch', battery='76%')
  s = Srv(repo, port, app='lib', env={'LIB_PRE': pre, 'LIB_MCU': str(mcu.port)})
  try:
    s.start(wait=False)
    code = s.proc.wait(100)
    out = open(s.outf, encoding='utf-8').read()
    n = 0
    for line in out.splitlines():
      p = line.split(' ', 2)
      if len(p) >= 2 and p[1] in ('OK', 'FAIL') and p[0].startswith(pre):
        ck(p[0], p[1] == 'OK', p[2] if len(p) > 2 else ''); n += 1
    if code or not n:
      ck(pre + '-RUN', False, f'끝 코드 {code} ' + out[-1500:])
  finally:
    s.cleanup(); mcu.close()


if __name__ == '__main__':
  ts = [threading.Thread(target=product, args=('F-LIB', PIBO, 19360))]
  if BRAIN:
    ts.append(threading.Thread(target=product, args=('F-BLIB', BRAIN, 19370)))
  [t.start() for t in ts]; [t.join() for t in ts]
  finish()
