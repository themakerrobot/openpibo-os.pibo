"""도구 기능 검사 공용 — 가짜 장치(fakehw/)로 실제 도구 서버를 띄우고, 소켓·REST 로 부르고, 가짜 장치 기록을 읽는다.

서버는 `unshare -m` 으로 띄우고 그 안에서만 /home/pi 를 임시 폴더로 덮어씌운다 — 이 컴퓨터의 /home/pi 는 건드리지 않는다.
포트는 19300~19399 만 쓴다.
"""
import os, sys, json, time, socket, signal, shutil, tempfile, subprocess, threading

HERE = os.path.dirname(os.path.abspath(__file__))
FAKE = os.path.join(HERE, 'fakehw')
PIBO = os.path.abspath(os.path.join(HERE, '..', '..', '..'))
PY = sys.executable
RESULTS = []


def lan_ip():
  s = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
  try:
    s.connect(('10.255.255.255', 1))
    return s.getsockname()[0]
  except Exception:
    return '127.0.0.1'
  finally:
    s.close()


def ck(cid, ok, detail=''):
  RESULTS.append((cid, bool(ok), detail))
  print(f"{cid} {'OK' if ok else 'FAIL'} {detail}".rstrip(), flush=True)
  return ok


def finish():
  bad = [r for r in RESULTS if not r[1]]
  print(f'== {len(RESULTS) - len(bad)}/{len(RESULTS)} OK')
  sys.exit(1 if bad else 0)


class Srv:
  """가짜 장치로 띄운 도구 서버 하나"""

  def __init__(self, repo, port, env=None, prepare=None, ctl=None, app='tools', binds=None):
    self.repo, self.port, self.app = os.path.abspath(repo), port, app
    self.w = tempfile.mkdtemp(prefix=f'ftools_{port}_')
    self.root = os.path.join(self.w, 'homeroot')          # 서버 안에서 /home 이 되는 폴더(pi = 가짜 홈, user = 리포가 있는 진짜 /home/user)
    self.home = os.path.join(self.root, 'pi')
    for d in ('code', 'myaudio', 'myimage', 'mymodel', '.model'):
      os.makedirs(os.path.join(self.home, d), exist_ok=True)
    self.logf = os.path.join(self.w, 'log.jsonl')
    self.ctlf = os.path.join(self.w, 'ctl.json')
    self.outf = os.path.join(self.w, 'out.txt')
    open(self.logf, 'w').close()
    self._ctl = dict(ctl or {})
    self._write_ctl()
    if prepare:
      prepare(self.home)
    self.env = dict(os.environ, FAKEHW_LOG=self.logf, FAKEHW_CTL=self.ctlf, FAKEHW_DIR=self.w, FAKEHW_PIBO=PIBO,
                    PIBO_IDE_PORT='19399', PYTHONDONTWRITEBYTECODE='1', PYTHONUNBUFFERED='1')
    self.env.update(env or {})
    self.binds = dict(binds or {})      # {진짜 경로: 대신 보일 파일} — 서버 안에서만(예: /dev/ttyS0)
    self.proc = None

  def _write_ctl(self):
    tmp = self.ctlf + '.tmp'
    with open(tmp, 'w') as f:
      json.dump(self._ctl, f)
    os.replace(tmp, self.ctlf)

  def set(self, **kv):
    self._ctl.update(kv)
    self._write_ctl()

  def start(self, wait=True):
    boot = os.path.join(FAKE, 'boot.py')
    # /home/pi 가 아니라 /home 을 통째로 덮는다 — 다른 검사가 진짜 /home/pi 를 지우고 다시 만들면(rmdir) 그 위에 걸어 둔
    # 마운트가 다른 이름공간에서도 풀려, 서버가 진짜 /home/pi 에 쓰게 된다(261216 실제로 겪음). /home 은 아무도 지우지 않는다
    homes = ' && '.join(f'mkdir -p {self.root}/{d} && mount --rbind /home/{d} {self.root}/{d}'
                        for d in sorted(os.listdir('/home')) if d != 'pi' and os.path.isdir(f'/home/{d}') and not os.path.islink(f'/home/{d}'))
    cmd = (f'{homes + " && " if homes else ""}mount --rbind {self.root} /home && '
           + ''.join(f'mount --bind {v} {k} && ' for k, v in self.binds.items()) +
           f'exec {PY} {boot} --repo {self.repo} --app {self.app} --port {self.port}')
    self.proc = subprocess.Popen(['unshare', '-m', '--propagation', 'private', 'sh', '-c', cmd], env=self.env,
                                 stdout=open(self.outf, 'w'), stderr=subprocess.STDOUT, start_new_session=True)
    if wait:
      import requests
      t0 = time.time()
      while time.time() - t0 < 40:
        try:
          if requests.get(self.url('/'), timeout=2).status_code == 200:
            return self
        except Exception:
          pass
        if self.proc.poll() is not None:
          raise RuntimeError(f'server {self.port} died:\n' + open(self.outf).read()[-3000:])
        time.sleep(0.3)
      raise RuntimeError(f'server {self.port} did not start:\n' + open(self.outf).read()[-3000:])
    return self

  def stop(self):
    if self.proc and self.proc.poll() is None:
      try:
        os.killpg(self.proc.pid, signal.SIGTERM)
        self.proc.wait(8)
      except Exception:
        try:
          os.killpg(self.proc.pid, signal.SIGKILL)
        except Exception:
          pass

  def cleanup(self):
    self.stop()
    if not os.environ.get('FTOOLS_KEEP'):
      shutil.rmtree(self.w, ignore_errors=True)

  def url(self, path, host='127.0.0.1'):
    return f'http://{host}:{self.port}{path}'

  # ── 가짜 장치 기록 ───────────────────────────────────────────
  def log(self, since=0):
    out = []
    with open(self.logf, encoding='utf-8') as f:
      for i, line in enumerate(f):
        if i < since:
          continue
        try:
          out.append(json.loads(line))
        except ValueError:
          pass
    return out

  def mark(self):
    with open(self.logf, encoding='utf-8') as f:
      return sum(1 for _ in f)

  def bins(self, name, since=0):
    return [r['argv'] for r in self.log(since) if r['k'] == 'bin' and r['bin'] == name]

  def calls(self, fn, since=0):
    return [r.get('a') for r in self.log(since) if r['k'] == 'call' and r['fn'] == fn]

  def problems(self):
    """도구가 실제 라이브러리에 없는 이름·틀린 인자로 부른 것"""
    return [r for r in self.log() if r['k'] in ('sig',) or (r['k'] == 'attr' and r.get('op') in ('get_missing', 'set_extra'))]

  def out(self):
    return open(self.outf, encoding='utf-8', errors='replace').read()

  def homef(self, rel):
    return os.path.join(self.home, rel)


class Sock:
  """socket.io 손님(polling). 받은 이벤트를 차례대로 모은다"""

  def __init__(self, srv):
    import socketio
    self.ev = []
    self.lock = threading.Lock()
    self.c = socketio.Client(reconnection=False)

    @self.c.on('*')
    def _any(event, data=None):
      with self.lock:
        self.ev.append((time.time(), event, data))
    self.c.connect(srv.url('/'), transports=['polling'], socketio_path='/socket.io', wait_timeout=10)

  def emit(self, ev, data=None):
    if data is None:
      self.c.emit(ev)
    else:
      self.c.emit(ev, data)

  def n(self):
    with self.lock:
      return len(self.ev)

  def since(self, i, name=None):
    with self.lock:
      return [e for e in self.ev[i:] if name is None or e[1] == name]

  def wait(self, name, pred=None, since=0, timeout=8.0):
    t0 = time.time()
    while time.time() - t0 < timeout:
      for e in self.since(since, name):
        if pred is None or pred(e[2]):
          return e[2]
      time.sleep(0.05)
    return None

  def close(self):
    try:
      self.c.disconnect()
    except Exception:
      pass


class FakeMCU:
  """부팅 서비스(booting.py, 8080)의 /device/<패킷> 흉내 — 도구 [기기] 칸(261216)이 묻는 곳.
  state 를 바꾸면 #40(pir-touch-dc-button)·#15(배터리)·#14(어댑터) 응답이 바뀌고, 받은 패킷은 logf 에 한 줄씩 남는다"""

  def __init__(self, port):
    from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
    import urllib.parse
    self.port = port
    self.state = {'pir': '', 'touch': '', 'battery': '76%', 'dc': 'on'}   # 기기 응답 모양 그대로('15:76%' — openpibo/device.py 설명). % 를 빼고 흉내 내서 배터리가 안 나오는 걸 못 잡았다(261223)
    self.down = False   # True 면 부팅 서비스가 켜지는 중처럼 답하지 않는다(503)
    fd, self.logf = tempfile.mkstemp(prefix=f'fakemcu_{port}_', suffix='.jsonl')
    os.close(fd)
    me = self

    class H(BaseHTTPRequestHandler):
      def do_GET(self):
        pkt = urllib.parse.unquote(self.path.split('/device/', 1)[-1])
        if me.down:
          self.send_response(503); self.send_header('Content-Length', '0'); self.end_headers(); return
        with open(me.logf, 'a') as f:
          f.write(json.dumps({'t': time.time(), 'pkt': pkt}) + '\n')
        code = pkt.strip('#!').split(':')[0]
        st = me.state
        body = {'40': f"40:{st['pir']}-{st['touch']}-{st['dc']}-", '15': f"15:{st['battery']}", '14': f"14:{st['dc']}"}.get(code, f'{code}:ok')
        data = json.dumps(body).encode()
        self.send_response(200); self.send_header('Content-Type', 'application/json'); self.send_header('Content-Length', str(len(data)))
        self.end_headers(); self.wfile.write(data)

      def log_message(self, *a):
        pass

    self.httpd = ThreadingHTTPServer(('127.0.0.1', port), H)
    threading.Thread(target=self.httpd.serve_forever, daemon=True).start()

  @property
  def url(self):
    return f'http://127.0.0.1:{self.port}/device/'

  def mark(self):
    with open(self.logf) as f:
      return sum(1 for _ in f)

  def sent(self, since=0):
    with open(self.logf) as f:
      return [json.loads(l)['pkt'] for l in f.read().splitlines()[since:] if l]

  def close(self):
    try:
      self.httpd.shutdown()
      os.unlink(self.logf)
    except Exception:
      pass
