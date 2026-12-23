"""대문·코딩 화면 기능 검사(F-HOME · F-IDEUI · F-NOFILE): 실제 run_ide.py(가짜 /home/pi, 그림자 트리)에 브라우저로 붙는다.
   $PY design/audit/func/ui_check.py [../openpibo-os.pibrain]"""
import os, sys, subprocess
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import func_env as F

def check(repo, port):
  prod = F.product(repo)
  fenv = F.fake_env(repo, log='/tmp/func_ui_fake.log')
  F.make_home(repo, fenv, shadow_tree=True)
  p = F.start(repo, port)
  base = f'http://{F.lan_ip()}:{port}'
  try:
    r = subprocess.run(['node', os.path.join(F.HERE, 'ide_nofile.js'), base, prod], capture_output=True, text=True, timeout=300)   # 파일 없이 쓰는 순서(261223)
    ls = [l for l in r.stdout.splitlines() if l[:4] in ('OK  ', 'FAIL')]
    for l in ls: F.ck('-'.join(l[5:].split()), l[:2] == 'OK')   # 빈칸이 있으면 run_all.sh 가 항목으로 세지 않는다
    if not ls: F.ck(f'F-NOFILE {prod}', False, r.stderr[-300:])
    for js, args in (('home_check.js', [base, p.calls, fenv['FAKE_LOG'], prod]), ('ide_ui.js', [base, prod])):
      r = subprocess.run(['node', os.path.join(F.HERE, js)] + args, capture_output=True, text=True, timeout=900)
      for line in r.stdout.splitlines():
        if '\t' not in line: continue
        n, ok, det = (line.split('\t') + ['', ''])[:3]
        F.ck(n, ok == 'OK', det)
      if r.returncode not in (0, 1) and 'crash' not in r.stdout: F.ck(f'F-UI-{prod}-{js}', False, r.stderr[-400:])
  finally:
    F.stop(p)

if __name__ == '__main__':
  repos = [F.PIBO] + [os.path.abspath(a) for a in sys.argv[1:]]
  for i, r in enumerate(repos):
    check(r, 19230 + i)
  F.finish()
