"""기능 전수 조사 — 대기 페이지(ide/static/launch.html). 실제 시험은 launch_check.js(playwright)
  $PY design/audit/func/launch_check.py [../openpibo-os.pibrain]     (포트 19440·19441)"""
import os
import subprocess
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from common import HERE, lan_ip, products  # noqa: E402

repos = [r for _, r in products(sys.argv[1:])]
sys.exit(subprocess.call(['node', os.path.join(HERE, 'launch_check.js'), lan_ip(), *repos]))
