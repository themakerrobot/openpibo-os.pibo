# 기능 검사용 가짜 앱(대화 웹·체험 앱·H/W 검수·IP 화면). 포트를 열지 않고, 띄워진 것만 $FUNC_LOG 에 남긴 뒤 기다린다(SIGTERM 이면 끝)
import os, sys, time, signal
log = os.environ.get('FUNC_LOG')
if log:
  open(log, 'a').write('app ' + ' '.join([os.path.abspath(sys.argv[0])] + sys.argv[1:]) + '\n')
signal.signal(signal.SIGTERM, lambda *a: sys.exit(0))
if os.path.basename(sys.argv[0]) == 'network_disp.py':
  sys.exit(0)
time.sleep(600)
