"""대화 웹(chat/run_chat.py)을 가짜 하드웨어로 띄운다 — chat_check.py 가 부른다.

  python serve_chat.py <repo> <hw_log> <volume_file> -- <run_chat.py 인자...>

run_chat.py 를 __main__ 그대로 돌린다(인자 처리·기기 이름 바꾸기·warm_loop 까지 실제 코드). 바꾸는 것은 둘뿐:
  - openpibo 하드웨어 모듈 → fakehw(부른 것을 hw_log 에)
  - /home/pi/.pibo_volume 읽기 → volume_file (기기 폴더를 건드리지 않게)
"""
import builtins
import os
import runpy
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import fakehw  # noqa: E402

repo, hw_log, vol_file = sys.argv[1], sys.argv[2], sys.argv[3]
rest = sys.argv[sys.argv.index('--') + 1:]
fakehw.install(hw_log, repo)
chat_dir = os.path.join(repo, 'chat')
sys.path.insert(0, chat_dir)
_open = builtins.open


def redirect_open(f, *a, **k):
  if f == '/home/pi/.pibo_volume':
    f = vol_file
  return _open(f, *a, **k)


sys.argv = [os.path.join(chat_dir, 'run_chat.py')] + rest
runpy.run_path(os.path.join(chat_dir, 'run_chat.py'), init_globals={'open': redirect_open}, run_name='__main__')
