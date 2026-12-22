"""기능 전수 조사 공통 — 결과 줄(F-xxx-n OK|FAIL), 서버 띄우기, HTTP 도우미"""
import http.server as hs
import json
import os
import socket
import subprocess
import sys
import threading
import time
import urllib.error
import urllib.request

HERE = os.path.dirname(os.path.abspath(__file__))
PIBO = os.path.abspath(os.path.join(HERE, '..', '..', '..'))


class Report:
  def __init__(self, prefix):
    self.prefix = prefix
    self.n = 0
    self.fails = []
    self.skips = []

  def check(self, cond, label, detail=''):
    self.n += 1
    cid = f'{self.prefix}-{self.n}'
    if cond is None:
      print(f'{cid} SKIP {label} {detail}'.rstrip(), flush=True)
      self.skips.append(cid)
    elif cond:
      print(f'{cid} OK {label}', flush=True)
    else:
      print(f'{cid} FAIL {label} — {detail}'.rstrip(), flush=True)
      self.fails.append(cid)
    return bool(cond)

  def done(self):
    print(f'== {self.prefix}: {self.n} 항목, FAIL {len(self.fails)}' + (f' ({", ".join(self.fails)})' if self.fails else '')
          + (f', SKIP {len(self.skips)}' if self.skips else ''), flush=True)
    return 1 if self.fails else 0


def lan_ip():
  sys.path.insert(0, os.path.join(PIBO, 'design'))
  import preview
  return preview.lan_ip()


def wait_port(port, host='127.0.0.1', timeout=40):
  end = time.time() + timeout
  while time.time() < end:
    try:
      with socket.create_connection((host, port), timeout=1):
        return True
    except OSError:
      time.sleep(0.2)
  return False


def http(method, url, body=None, timeout=30, raw=False):
  data = json.dumps(body).encode() if body is not None and not isinstance(body, bytes) else body
  req = urllib.request.Request(url, data=data, method=method, headers={'Content-Type': 'application/json'} if data else {})
  try:
    with urllib.request.urlopen(req, timeout=timeout) as r:
      b = r.read()
      code = r.status
  except urllib.error.HTTPError as e:
    b = e.read()
    code = e.code
  if raw:
    return code, b
  try:
    return code, json.loads(b.decode('utf-8'))
  except ValueError:
    return code, b.decode('utf-8', 'ignore')


def start(cmd, log_path, env=None, cwd=None):
  f = open(log_path, 'w')
  return subprocess.Popen(cmd, stdout=f, stderr=subprocess.STDOUT, env=env, cwd=cwd, start_new_session=True)


def stop(p):
  if p and p.poll() is None:
    p.terminate()
    try:
      p.wait(timeout=8)
    except subprocess.TimeoutExpired:
      p.kill()


def static_server(port, root, json_routes=None):
  """root 폴더를 그대로(가짜 IDE 등). json_routes = {경로: 함수()}"""
  class H(hs.SimpleHTTPRequestHandler):
    def __init__(self, *a, **k):
      super().__init__(*a, directory=root, **k)

    def end_headers(self):
      self.send_header('Access-Control-Allow-Origin', '*')
      self.send_header('Cache-Control', 'no-store')
      super().end_headers()

    def do_GET(self):
      p = self.path.split('?')[0]
      if json_routes and p in json_routes:
        d = json.dumps(json_routes[p]()).encode()
        self.send_response(200)
        self.send_header('Content-Type', 'application/json')
        self.send_header('Content-Length', str(len(d)))
        self.end_headers()
        self.wfile.write(d)
        return
      return super().do_GET()

    def log_message(self, *a):
      pass
  srv = hs.ThreadingHTTPServer(('0.0.0.0', port), H)
  threading.Thread(target=srv.serve_forever, daemon=True).start()
  return srv


def products(argv):
  """[(이름, 리포)] — 인자로 PiBrain 리포를 주면 둘 다"""
  out = [('pibo', PIBO)]
  for a in argv:
    if a.startswith('-'):
      continue
    if not os.path.exists(os.path.join(a, '.git')):      # git worktree 는 .git 이 파일이다 — 말없이 건너뛰면 파이보만 돌고 통과로 보였다(261222)
      sys.exit(f'PiBrain 리포가 아니에요: {a}')
    out.append(('pibrain', os.path.abspath(a)))
  return out
