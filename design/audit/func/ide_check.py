"""코딩(IDE) 서버 기능 검사(F-IDE): 실제 run_ide.py 를 가짜 /home/pi 위에 띄우고 socket.io·REST 로 하나씩 해 본다.
   $PY design/audit/func/ide_check.py [../openpibo-os.pibrain]
포트 19220(+제품). IDE 가 띄우는 앱(대화 웹·체험 앱·검수·IP 화면)은 그림자 트리의 가짜(dummy/app.py)라 포트를 열지 않는다."""
import os, sys, time, json, io, re, threading, zipfile, shutil, subprocess
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import func_env as F
import requests, socketio

class Cli:
  def __init__(self, url):
    self.ev = []; self.lock = threading.Lock()
    self.s = socketio.Client(reconnection=False)
    for name in ('update', 'update_file_manager', 'init'):
      self.s.on(name, (lambda n: lambda d=None: self._add(n, d))(name))
    self.s.connect(url, socketio_path='/socket.io', transports=['polling'])
  def _add(self, n, d):
    with self.lock: self.ev.append((time.time(), n, d))
  def clear(self):
    with self.lock: self.ev = []
  def emit(self, *a): self.s.emit(*a)
  def wait(self, pred, t=5):
    end = time.time() + t
    while time.time() < end:
      with self.lock:
        for e in self.ev:
          if pred(e[1], e[2]): return e[2]
      time.sleep(0.05)
    return None
  def upd(self, key, t=5, val=None):
    return self.wait(lambda n, d: n == 'update' and isinstance(d, dict) and key in d and (val is None or d[key] == val), t)
  def dialog(self, t=3):
    d = self.upd('dialog', t); return d and d['dialog']
  def fm(self, t=3):
    return self.wait(lambda n, d: n == 'update_file_manager', t)
  def output(self):
    out = ''
    with self.lock:
      for _, n, d in self.ev:
        if n == 'update' and isinstance(d, dict):
          if 'record' in d: out = d['record']
          if 'record_add' in d: out += d['record_add']
    return out
  def close(self): self.s.disconnect()

def check(repo, port):
  prod = F.product(repo); P = f'F-IDE-{prod}'
  ck = lambda n, ok, det='': F.ck(f'{P}-{n}', ok, det)
  fenv = F.fake_env(repo, log='/tmp/func_ide_fake.log')
  F.make_home(repo, fenv, shadow_tree=True)
  os.makedirs('/home/pi/.kids/voice', exist_ok=True); open('/home/pi/.kids/voice/v.wav', 'w').write('x')
  base = f'http://{F.lan_ip()}:{port}'
  p = F.start(repo, port, extra_env={'FAKE_STOP_SEC': '0'})
  calls = lambda: F.calls(p)
  try:
    c = Cli(base)
    c.emit('init'); ck('init', c.wait(lambda n, d: n == 'init', 5) is not None)
    # ── 파일 서랍 ─────────────────────────────────────────
    c.clear(); c.emit('load_directory', '/home/pi/code'); d = c.fm()
    ck('dir-list', d and d.get('path') == '/home/pi/code' and {'a.py', 'b.py'} <= {x['name'] for x in d['data']}, str(d)[:150])
    c.clear(); c.emit('load_directory', '/etc'); d = c.fm()
    ck('dir-escape-blocked', d and d.get('path') == '/home/pi/code', str(d and d.get('path')))
    r = requests.get(base + '/dir', params={'folderName': '/etc'}); lst = r.json()
    ck('rest-dir-escape', not lst, f'GET /dir?folderName=/etc lists {len(lst)} names outside /home/pi (e.g. {lst[:3]})')
    c.clear(); c.emit('add_file', '/home/pi/code/new1.py'); d = c.upd('filepath')
    ck('add-file', os.path.isfile('/home/pi/code/new1.py') and d and d['filepath'] == '/home/pi/code/new1.py')
    for bad in ('/home/pi/code/.hid.py', '/etc/x.py', '/home/pi/code/../../tmp/y.py', '/home/pi/.model/x.py'):
      c.clear(); c.emit('add_file', bad); dg = c.dialog()
      ck(f'add-file-bad[{bad}]', dg in ('err_invalid_path', 'err_create_protected') and not os.path.exists(bad), str(dg))
    c.clear(); c.emit('add_directory', '/home/pi/code/proj'); c.fm(); ck('add-dir', os.path.isdir('/home/pi/code/proj'))
    c.clear(); c.emit('add_directory', '/home/pi/code/.x'); ck('add-dir-dot', c.dialog() == 'err_invalid_path')
    # 이름 바꾸기
    c.clear(); c.emit('rename', {'oldpath': '/home/pi/code/new1.py', 'newpath': '/home/pi/code/new2.py'}); c.fm()
    ck('rename', os.path.exists('/home/pi/code/new2.py') and not os.path.exists('/home/pi/code/new1.py'))
    c.clear(); c.emit('rename', {'oldpath': '/home/pi/code/new2.py', 'newpath': '/home/pi/code/b.py'})
    ck('rename-same-name', c.dialog() == 'err_rename_exists' and open('/home/pi/code/b.py').read() == 'b\n')
    c.clear(); c.emit('rename', {'oldpath': '/home/pi/code/new2.py', 'newpath': '/home/pi/myimage/new2.py'})
    ck('rename-other-dir', c.dialog() == 'err_rename_parse')
    c.clear(); c.emit('rename', {'oldpath': '/home/pi/code/new2.py', 'newpath': '/home/pi/code/New2.py'}); c.fm()
    ck('rename-case', os.path.exists('/home/pi/code/New2.py'))
    # 열린 파일이 든 폴더 이름 바꾸기 → 저장하면 예전 폴더를 다시 만드는가
    os.makedirs('/home/pi/code/fold'); open('/home/pi/code/fold/x.py', 'w').write('x=1\n')
    c.clear(); c.emit('load', '/home/pi/code/fold/x.py'); c.upd('code')
    c.clear(); c.emit('rename', {'oldpath': '/home/pi/code/fold', 'newpath': '/home/pi/code/fold2'}); c.fm()
    c.clear(); c.emit('init'); d = c.wait(lambda n, d: n == 'init', 3)
    ck('rename-folder-open-file', d and d['codepath'] != '/home/pi/code/fold/x.py',
       f"after renaming the folder of the open file, server codePath still {d and d['codepath']!r} (save recreates old folder)")
    # 지우기
    c.clear(); c.emit('delete', '/home/pi/code/New2.py'); c.fm(); ck('delete-file', not os.path.exists('/home/pi/code/New2.py'))
    c.clear(); c.emit('delete', '/home/pi/code/proj'); c.fm(); ck('delete-dir', not os.path.exists('/home/pi/code/proj'))
    for bad, exp in (('/home/pi', 'err_invalid_path'), ('/etc/hosts', 'err_invalid_path'), ('/home/pi/.model', 'err_delete_protected'),
                     ('/home/pi/openpibo-os', ('err_delete_protected', 'err_invalid_path')), ('/home/pi/.OS_VERSION', 'err_delete_protected'), ('/home/pi/code/../..', 'err_invalid_path')):
      c.clear(); c.emit('delete', bad); dg = c.dialog()
      ck(f'delete-bad[{bad}]', (dg in exp if isinstance(exp, tuple) else dg == exp) and os.path.exists(bad if bad != '/home/pi/code/../..' else '/home'), str(dg))
    os.symlink('/etc/hostname', '/home/pi/code/evil_link')
    c.clear(); c.emit('load', '/home/pi/code/evil_link'); ck('load-symlink-escape', c.dialog() == 'err_invalid_path')
    c.clear(); c.emit('view', '/home/pi/code/evil_link'); dg = c.dialog(); ck('view-symlink-escape', dg == 'err_view', str(dg))
    os.remove('/home/pi/code/evil_link')
    # 열린 파일이 든 폴더 지우기
    os.makedirs('/home/pi/code/fold3'); open('/home/pi/code/fold3/y.py', 'w').write('y=1\n')
    c.clear(); c.emit('load', '/home/pi/code/fold3/y.py'); c.upd('code')
    c.clear(); c.emit('delete', '/home/pi/code/fold3'); c.fm()
    c.clear(); c.emit('init'); d = c.wait(lambda n, d: n == 'init', 3)
    ck('delete-folder-open-file', d and d['codepath'] != '/home/pi/code/fold3/y.py', f"server codePath still {d and d['codepath']!r} after deleting its folder")
    # 복사·옮기기
    open('/home/pi/code/c1.py', 'w').write('c1\n')
    c.clear(); c.emit('copy', {'src': '/home/pi/code/c1.py', 'dst': '/home/pi/myimage'}); d = c.dialog()
    ck('copy', d == 'copy_done' and os.path.exists('/home/pi/myimage/c1.py') and os.path.exists('/home/pi/code/c1.py'), str(d))
    c.clear(); c.emit('copy', {'src': '/home/pi/code/c1.py', 'dst': '/home/pi/myimage'}); c.dialog()
    ck('copy-dup-name', os.path.exists('/home/pi/myimage/c1_1.py'))
    c.clear(); c.emit('move', {'src': '/home/pi/code/c1.py', 'dst': '/home/pi/myaudio'}); d = c.dialog()
    ck('move', d == 'move_done' and os.path.exists('/home/pi/myaudio/c1.py') and not os.path.exists('/home/pi/code/c1.py'), str(d))
    for src, dst, exp in (('/home/pi/code/a.py', '/etc', 'err_copy_dest'), ('/home/pi/code', '/home/pi/myimage', 'err_copy_dest_folder'),
                          ('/home/pi/code/a.py', '/home/pi/usb', 'err_copy_no_usb'), ('/home/pi/.model', '/home/pi/code', 'err_copy_protected'),
                          ('/etc/passwd', '/home/pi/code', None)):
      c.clear(); c.emit('copy', {'src': src, 'dst': dst}); dg = c.dialog()
      ok = (dg == exp) if exp else (dg != 'copy_done' and not os.path.exists('/home/pi/code/passwd'))
      ck(f'copy-bad[{src}->{dst}]', ok, f'{dg}' + (' — copied a file from outside /home/pi into code/' if os.path.exists('/home/pi/code/passwd') else ''))
    open('/tmp/func_victim.txt', 'w').write('system file')
    c.clear(); c.emit('move', {'src': '/tmp/func_victim.txt', 'dst': '/home/pi/code'}); dg = c.dialog()
    ck('move-outside-src', os.path.exists('/tmp/func_victim.txt'), f'{dg} — moved /tmp/func_victim.txt (outside /home/pi) into code/; same path works for /etc/* as root')
    for f in ('/home/pi/code/passwd', '/home/pi/code/func_victim.txt'):
      if os.path.exists(f): os.remove(f)
    os.makedirs('/home/pi/code/dd/sub'); c.clear(); c.emit('move', {'src': '/home/pi/code/dd', 'dst': '/home/pi/code'}); ck('move-same', c.dialog() == 'err_move_same')
    # 올리기·내려받기(REST — 지금 폴더 /home/pi/code)
    c.clear(); c.emit('load_directory', '/home/pi/code'); c.fm()
    r = requests.post(base + '/upload', files=[('files', ('up.txt', b'one')), ('files', ('../../evil.txt', b'two'))])
    ck('upload', r.status_code == 200 and open('/home/pi/code/up.txt').read() == 'one' and os.path.exists('/home/pi/code/evil.txt') and not os.path.exists('/home/evil.txt'), r.text)
    r = requests.post(base + '/upload', files=[('files', ('up.txt', b'again'))])
    ck('upload-dup', open('/home/pi/code/up.txt').read() == 'one' and open('/home/pi/code/up_1.txt').read() == 'again')
    r = requests.post(base + '/upload', files=[('files', ('.bashrc', b'x'))]); ck('upload-dotname', r.status_code == 400)
    r = requests.get(base + '/download', params={'filename': 'a.py'}); ck('download-file', r.status_code == 200 and r.content == b'print("hi")\n')
    os.makedirs('/home/pi/code/zipme'); open('/home/pi/code/zipme/z.txt', 'w').write('z')
    r = requests.get(base + '/download', params={'filename': 'zipme'})
    ok = r.status_code == 200 and zipfile.ZipFile(io.BytesIO(r.content)).namelist() == ['z.txt']
    ck('download-folder-zip', ok, str(r.status_code))
    for bad in ('../../etc/passwd', '/etc/passwd', '..'):
      r = requests.get(base + '/download', params={'filename': bad}); ck(f'download-bad[{bad}]', r.status_code in (403, 404) and b'root:' not in r.content, str(r.status_code))
    # ── 저장·열기 ─────────────────────────────────────────
    c.clear(); c.emit('save', {'codepath': '/home/pi/code/s1.py', 'codetext': 'print(1)\n'}); d = c.upd('saved')
    ck('save-py', d and open('/home/pi/code/s1.py').read() == 'print(1)\n')
    ck('save-new-refresh-list', c.fm(2) is not None, 'no update_file_manager after first save of a new file')
    blk = json.dumps({'blocks': {'languageVersion': 0, 'blocks': [{'type': 'flag_event', 'x': 0, 'y': 0}]}})
    c.clear(); c.emit('save', {'codepath': '/home/pi/code/s2.json', 'codetext': blk}); c.upd('saved')
    c.clear(); c.emit('load', '/home/pi/code/s2.json'); d = c.upd('code'); ck('load-json', d and d['code'] == blk)
    open('/home/pi/code/crlf.py', 'wb').write(b'a=1\r\nb=2\r\n')
    c.clear(); c.emit('load', '/home/pi/code/crlf.py'); d = c.upd('code'); ck('load-crlf', d and d['code'] == 'a=1\nb=2\n')
    c.clear(); c.emit('load', '/home/pi/code/model.bin'); ck('load-binary', c.dialog() == 'err_load_binary')
    open('/home/pi/code/big.py', 'w').write('#' * (1024 * 1024 + 10))
    c.clear(); c.emit('load', '/home/pi/code/big.py'); ck('load-1MB', c.dialog() == 'err_file_big')
    for bad in ('/etc/passwd', '/home/pi/../../etc/passwd'):
      c.clear(); c.emit('load', bad); ck(f'load-bad[{bad}]', c.dialog() == 'err_invalid_path')
    c.clear(); c.emit('save', {'codepath': '/tmp/func_x.py', 'codetext': 'x'}); ck('save-outside', c.dialog() == 'err_invalid_path' and not os.path.exists('/tmp/func_x.py'))
    c.clear(); c.emit('save', {'codepath': '/home/pi/.model/x.py', 'codetext': 'x'}); ck('save-protected', c.dialog() == 'err_save_protected')
    open('/home/pi/code/pic.png', 'wb').write(open(os.path.join(repo, 'ide/static/ez/heart_128x64.png'), 'rb').read())
    c.clear(); c.emit('view', '/home/pi/code/pic.png'); d = c.upd('image'); ck('view-image', d and d['filepath'] == '/home/pi/code/pic.png')
    c.clear(); c.emit('play', '/home/pi/myaudio/mine.wav'); d = c.upd('audio'); ck('play-audio', d is not None)
    c.clear(); c.emit('view', '/home/pi/.pibo_volume_nonexist'); ck('view-missing', c.dialog() == 'err_view')
    # ── 실행 ─────────────────────────────────────────────
    def run(code, path='/home/pi/code/r.py', ev='execute', t=10, stdin=None):
      c.clear()
      c.emit(ev, {'codetype': 'python', 'codepath': path, 'codetext': code})
      if stdin:
        time.sleep(1.5); c.emit('prompt', stdin)
      return c.upd('exit', t)
    d = run('import sys\nprint("out1")\nprint("err1", file=sys.stderr)\n')
    o = c.output()
    ck('run-stdout-stderr', d and 'out1' in o and 'err1' in o and '[exit]' in o and d.get('exit_code') == 0, repr(o[-80:]) + f" code={d and d.get('exit_code')}")
    ck('run-preparing', c.upd('preparing', 0.1) is not None)
    d = run('raise ValueError("boom")\n'); o = c.output()
    ck('run-exit-code-1', d and d.get('exit_code') == 1 and 'ValueError: boom' in o, f"{d and d.get('exit_code')}")
    d = run('n = input("name? ")\nprint("hello", n)\n', stdin='kim'); o = c.output()
    ck('run-input', d and 'name? ' in o and 'hello kim' in o, repr(o[-60:]))
    c.clear(); c.emit('execute', {'codetype': 'python', 'codepath': '/home/pi/code/loop.py', 'codetext': 'import time\nwhile True:\n  print("x", flush=True); time.sleep(0.2)\n'})
    time.sleep(2); c.emit('stop'); d = c.upd('exit', 6)
    ck('run-stop', d and d.get('exit_code') is not None and d['exit_code'] < 0, str(d))
    ck('stop-calls', all(x in calls() for x in (('pkill play',) if prod == 'pibrain' else ('pkill play', 'servo init'))), calls()[-200:])
    t0 = time.time(); d = run('import os\nos.system("sleep 30 &")\nprint("bg")\n'); dt = time.time() - t0
    ck('run-bg-child-exit-fast', d and dt < 6, f'{dt:.1f}s')
    c.clear(); c.emit('stop'); ck('stop-idle-exit', c.upd('exit', 3) is not None)
    # 출력이 넘칠 때(261221): 무한 print 는 중간을 줄여 보내고 [정지] 가 바로 먹는다. 200KB 안쪽은 그대로, 넘쳐도 끝(오류)은 온다
    c.clear(); c.emit('execute', {'codetype': 'python', 'codepath': '/home/pi/code/run.py', 'codetext': 'while True: print("hello world")\n'})
    c.upd('record', 6); time.sleep(4); n = len(c.output()); t0 = time.time(); c.emit('stop'); d = c.upd('exit', 8); dt = time.time() - t0
    ck('flood-limited', 100_000 < n < 450_000 and '[skip ' in c.output(), f'무한 print 4초에 {n:,} 글자(예전 약 2,800만)')
    ck('flood-stop', d is not None and dt < 2.5, f'[정지] → exit {dt:.1f}초')
    d = run('for i in range(9000): print("line", i)\n'); o = c.output()
    ck('output-9000-lines', d and o.count('line ') == 9000 and '[skip' not in o, f'{len(o):,} 글자')
    d = run('for i in range(60000): print("line", i)\nprint("가"*20000)\n1/0\n'); o = c.output()
    ck('flood-tail', d and '[skip ' in o and 'Traceback' in o and 'ZeroDivisionError' in o and o.rstrip().endswith('[exit]'), o[-300:])
    d = run('print("가" * 300000)\n'); o = c.output()
    ck('flood-one-long-line', d and '[skip ' in o and '가' * 5000 in o and len(o) < 220_000, f'{len(o):,} 글자')
    d = run('print("blk")\n', path='/home/pi/.tmp.py', ev='executeb'); ck('executeb', d and 'blk' in c.output() and open('/home/pi/.tmp.py').read() == 'print("blk")\n')
    c.clear(); c.emit('executeb', {'codetype': 'python', 'codepath': '/etc/x.py', 'codetext': 'x'}); dg = c.upd('dialog', 4)
    ck('executeb-outside', dg and dg['dialog'] == 'err_run_protected')
    big = 'for i in range(30000): print("line", i)\n'
    d = run(big, t=20); o = c.output(); ck('run-big-output', d and 'line 29999' in o and len(o) < 450 * 1024, f'{len(o)}')
    # 끊긴 사이에 끝난 실행 → run_state
    c.clear(); c.emit('execute', {'codetype': 'python', 'codepath': '/home/pi/code/slow.py', 'codetext': 'import time\ntime.sleep(2)\n'})
    c.close(); time.sleep(4); c = Cli(base); c.emit('run_state'); ck('run-state-after-reconnect', c.upd('exit', 3) is not None)
    from edge_check import fuzz
    keep = [f for f in ('/home/pi/.pibo_style', '/home/pi/.pibo_volume', '/home/pi/.pibo_voice') if not os.path.exists(f)]
    n, bad = fuzz(base, skip=('/tools', '/classifier', '/llm', '/hwtest', '/cards', '/play', '/kids'), okay=())
    ck('fuzz', not bad and requests.get(base + '/', timeout=8).status_code == 200, f'엉뚱한 요청 {n}개 → 서버 오류 {list(bad.items())[:3] or 0}')
    for f in keep:                           # 엉뚱한 값이 설정으로 저장됐을 수 있다(0 은 맞는 소리 크기) — 뒤 검사가 처음 값을 본다
      if os.path.exists(f): os.remove(f)
    # 준비 중 [정지] — FAKE_STOP_SEC 3 으로 다시 띄운다
    F.stop(p); p = F.start(repo, port, extra_env={'FAKE_STOP_SEC': '3'}); c = Cli(base)
    c.clear(); c.emit('execute', {'codetype': 'python', 'codepath': '/home/pi/code/mark.py', 'codetext': 'open("/home/pi/code/ran.txt","w").write("x")\n'})
    ok1 = c.upd('preparing', 2) is not None; time.sleep(0.5); c.emit('stop'); time.sleep(5)
    ck('stop-while-preparing', ok1 and not os.path.exists('/home/pi/code/ran.txt'), f'preparing seen={ok1}')
    c.clear(); c.emit('run_state'); ck('run-state-idle', c.upd('exit', 3) is not None)
    F.stop(p); p = F.start(repo, port); c = Cli(base)
    # ── 사용권 ───────────────────────────────────────────
    L = lambda **k: requests.get(base + '/lease', params=k).json()
    A = dict(cid='browserAAAA1', tab='tabAAAA0001', app='code'); B = dict(cid='browserBBBB1', tab='tabBBBB0001', app='tools')
    ck('lease-claim', L(op='claim', **A).get('ok'))
    r = L(op='claim', **B); ck('lease-busy', r.get('busy') and r['busy'].get('app') == 'code', str(r))
    ck('lease-force', L(op='claim', force=1, **B).get('ok'))
    r = L(op='beat', **A); ck('lease-kicked', r.get('kicked') and r['kicked'].get('app') == 'tools', str(r))
    ck('lease-beat-owner', L(op='beat', **B).get('ok'))
    A2 = dict(cid='browserBBBB1', tab='tabBBBB0002', app='code'); ck('lease-same-browser-takes', L(op='claim', **A2).get('ok'))
    ck('lease-release', L(op='release', **A2).get('ok') and L(op='claim', **A).get('ok'))
    ck('lease-bad-id', requests.get(base + '/lease', params={'op': 'claim', 'cid': 'x', 'tab': 'y'}).status_code == 400)
    L(op='release', **A)
    # ── 설정 ─────────────────────────────────────────────
    j = lambda m, u, **k: getattr(requests, m)(base + u, **k)
    ck('volume-default', j('get', '/ui_volume').json() == {'volume': 80})
    r = j('post', '/ui_volume', json={'volume': 55}); ck('volume-set', r.json().get('volume') == 55 and open('/home/pi/.pibo_volume').read().strip() == '55')
    ck('volume-bad', j('post', '/ui_volume', json={'volume': 'loud'}).status_code == 400)
    ck('volume-clamp', j('post', '/ui_volume', json={'volume': 150}).json().get('volume') == 100)
    j('post', '/ui_volume', json={'volume': 80}); ck('volume-80-removes', not os.path.exists('/home/pi/.pibo_volume'))
    open(fenv['FAKE_LOG'], 'w').close()
    j('post', '/ui_volume', json={'volume': 30, 'test': True}); time.sleep(4)
    fl = open(fenv['FAKE_LOG']).read()
    ck('volume-test-plays', 'audio.Audio.play' in fl and '"volume": 30' in fl and 'ding.wav' in fl, fl[-200:])
    ck('voice-default', j('get', '/ui_voice').json() == {'voice': 'f1'})
    ck('voice-set', j('post', '/ui_voice', json={'voice': 'm3'}).json().get('voice') == 'm3' and open('/home/pi/.pibo_voice').read().strip() == 'm3')
    ck('voice-bad', j('post', '/ui_voice', json={'voice': 'zz'}).status_code == 400)
    j('post', '/ui_voice', json={'voice': 'f1'}); ck('voice-f1-removes', not os.path.exists('/home/pi/.pibo_voice'))
    r = j('post', '/ui_style', json={'style': 'dev'}); ck('style-dev', r.cookies.get('pibo_style') == 'dev' and os.path.exists('/home/pi/.pibo_style'))
    ck('style-cookie-on-pages', j('get', '/').cookies.get('pibo_style') == 'dev' and j('get', '/ide').cookies.get('pibo_style') == 'dev')
    j('post', '/ui_style', json={'style': 'paper'}); ck('style-paper', not os.path.exists('/home/pi/.pibo_style') and j('get', '/').cookies.get('pibo_style') == 'paper')
    # ── 정보 ─────────────────────────────────────────────
    hi = j('get', '/home_info').json()
    ck('home_info', hi.get('serial') == '10000000abcdef12' and hi.get('ssid') == 'pibo' and hi.get('mem') == 18 and isinstance(hi.get('recent'), list), str(hi)[:200])
    ck('home_info-no-psk', '!pibo0314' not in json.dumps(hi))
    open('/tmp/func_sysinfo', 'w').write('10000000abcdef12,piBo_261215v1,3725.5,48.3\'C,1838000,1500000,192.168.0.10,,Kim%2Cs WiFi,pass%2Cword,,wpa-psk\n')   # system.sh 는 SSID·비밀번호의 , 를 %2C 로 보낸다(261216)
    hi2 = j('get', '/home_info').json(); os.remove('/tmp/func_sysinfo')
    ck('home_info-ssid-comma', hi2.get('ssid') == 'Kim,s WiFi', f"SSID 'Kim,s WiFi' (system.sh 가 %2C 로 보냄) → {hi2.get('ssid')!r}")
    ri = j('get', '/robot_info').json()
    ck('robot_info', ri.get('version') == 'piBo_261215v1' and ri.get('serial') == '10000000abcdef12' and ri.get('disk') and re.match(r'\d{4}-\d\d-\d\d ', ri.get('source_date', '')), str(ri)[:200])
    ex = j('get', '/examples_list').json()['files']
    ck('examples_list', ex == sorted(n for n in os.listdir('/home/pi/examples') if n.endswith(('.json', '.py'))) and ex, str(ex))
    open('/home/pi/code/' + ex[0], 'w').write('dup')
    c.clear(); c.emit('load_example', ex[0]); d = c.upd('filepath')
    stem, ext = os.path.splitext(ex[0])
    ck('load_example', d and d['filepath'] == f'/home/pi/code/{stem}_1{ext}' and not os.path.exists(d['filepath']) and d.get('example') == ex[0], str(d and d['filepath']))
    # 파이썬 모드(261222): 화면이 바꾼 코드를 같은 이름의 .py 새 파일로 — 파일은 아직 안 생긴다
    c.clear(); c.emit('load_example', {'name': ex[0], 'code': 'print(1)\n'}); d = c.upd('filepath')
    ck('load_example-py', d and d['filepath'] == f'/home/pi/code/{stem}.py' and d['code'] == 'print(1)\n' and not os.path.exists(d['filepath']), str(d))
    c.clear(); c.emit('load_example', {'name': ex[0], 'code': 5}); ck('load_example-py-bad', c.dialog() == 'err_not_found')
    src = j('get', '/example_src?name=' + ex[0]); bad = [j('get', '/example_src?name=' + n).status_code for n in ('', '../code/a.py', '.x', 'none.json')]
    ck('example_src', src.status_code == 200 and src.content == open('/home/pi/examples/' + ex[0], 'rb').read() and bad == [404] * 4, str(bad))
    c.clear(); c.emit('load_example', '../code/a.py'); ck('load_example-bad', c.dialog() == 'err_not_found')
    fi = j('get', '/file_index').json(); ck('file_index', fi and all(x['path'].endswith(('.py', '.json')) for x in fi) and fi == sorted(fi, key=lambda x: -x['mtime']), str(fi[:2]))
    ez = j('get', '/ez_lists').json()
    ck('ez_lists', ez.get('music') == ['/home/pi/openpibo-files/audio/music/song1.wav'] and '/home/pi/myaudio/mine.wav' in ez.get('mine', []) and ez.get('mymotion') == ['wave_me'], str(ez))
    open(p.calls, 'a').write('--mark--\n'); j('post', '/screen_reset'); time.sleep(1.5)
    ck('screen_reset', 'network_disp.py' in calls().split('--mark--')[-1], calls()[-200:])
    import cv2, numpy as np
    jpg = cv2.imencode('.jpg', np.zeros((10, 10, 3), np.uint8))[1].tobytes()
    c.clear(); j('post', '/show', files={'data': ('f', jpg, 'image/png')}); d = c.upd('image_bin')
    ck('show', d and d['filepath'] == '/home/pi/.tmp.jpg' and len(d['image_bin']) > 10)
    # 그림은 화면이 받았다고 답해야 다음 것을 보내고 그사이 것은 마지막 한 장만(261221). 답할 줄 모르는 화면(외부 도구)은 5초 뒤부터 예전처럼
    import engineio
    raw = []; e0 = engineio.Client(); e0.on('message', lambda m: raw.append(m))
    e0.connect(base, engineio_path='/socket.io', transports=['polling']); e0.send('0'); time.sleep(0.5)
    imgs = lambda: [m for m in raw if isinstance(m, (bytes, bytearray))]
    shot = lambda i: j('post', '/show', files={'data': ('f', jpg + bytes([i]), 'image/jpeg')})
    c.clear()
    for i in range(1, 7): shot(i)
    time.sleep(1); n1 = [m[-1] for m in imgs()]
    ck('show-ack-client', c.upd('image_bin', 2) is not None and [e[2]['image_bin'][-1] for e in c.ev if e[0] and 'image_bin' in (e[2] or {})][-1] == 6, '답하는 화면은 마지막 그림까지')
    time.sleep(5); n2 = [m[-1] for m in imgs()]
    shot(7); time.sleep(0.4); shot(8); time.sleep(0.4); n3 = [m[-1] for m in imgs()]
    ck('show-latest-only', n1 == [1] and n2 == [1, 6] and n3 == [1, 6, 7, 8], f'답 없는 화면: 1초 {n1} · 6초 {n2} · 그 뒤 {n3}')
    e0.disconnect()
    # 블록이 만든 imshow_to_ide 가 이 서버로 오는지(가짜 openpibo 의 진짜 Camera 코드)
    c.clear()
    e = dict(os.environ); e.update(fenv); e['FAKE_IDE_URL'] = base
    subprocess.run([F.PY, '-c', 'from openpibo.vision_camera import Camera\nc=Camera()\nc.imshow_to_ide(c.read(), 0.5)'], env=e, timeout=20, cwd='/tmp')
    ck('imshow_to_ide-reaches-ide', c.upd('image_bin', 3) is not None)
    # ── 저장이 원래 파일을 지키는지(261221): 저장 공간이 꽉 차면 원래 내용 그대로 + 쉬운 안내, 임시 파일이 남지 않는다 ──
    full = '/home/pi/code/full'; os.makedirs(full)
    if subprocess.run(['mount', '-t', 'tmpfs', '-o', 'size=64k', 'tmpfs', full]).returncode == 0:
      try:
        open(f'{full}/hand.json', 'w').write('x' * 20000)
        with open(f'{full}/fill', 'wb', buffering=0) as f:
          try:
            while True: f.write(b'0' * 4096)
          except OSError: pass
        c.clear(); c.emit('save', {'codepath': f'{full}/hand.json', 'codetext': 'y' * 21000}); dg = c.dialog()
        ck('save-disk-full', dg == 'err_save_space' and open(f'{full}/hand.json').read() == 'x' * 20000 and sorted(os.listdir(full)) == ['fill', 'hand.json'], f'{dg} {os.listdir(full)} {os.path.getsize(full + "/hand.json")}')
      finally:
        subprocess.run(['umount', full])
    else:
      ck('save-disk-full', False, 'tmpfs 를 못 붙였다(root 필요)')
    os.rmdir(full)
    c.clear(); c.emit('save', {'codepath': '/home/pi/code/새 파일.py', 'codetext': 'print("가")\n'}); d = c.upd('saved')
    st = os.stat('/home/pi/code/새 파일.py')
    ck('save-mode-owner', d and st.st_mode & 0o777 == 0o644 and st.st_uid == 1000 and open('/home/pi/code/새 파일.py', encoding='utf-8').read() == 'print("가")\n', oct(st.st_mode))
    os.symlink('/home/pi/code/새 파일.py', '/home/pi/code/link.py')
    c.clear(); c.emit('save', {'codepath': '/home/pi/code/link.py', 'codetext': 'z=1\n'}); c.upd('saved')
    ck('save-symlink', os.path.islink('/home/pi/code/link.py') and open('/home/pi/code/새 파일.py').read() == 'z=1\n')
    for n in range(10): c.emit('save', {'codepath': '/home/pi/code/a.py', 'codetext': f'n={n}\n'})
    time.sleep(1.5); ck('save-order', open('/home/pi/code/a.py').read() == 'n=9\n' and not [x for x in os.listdir('/home/pi/code') if x.startswith('.save-')], open('/home/pi/code/a.py').read())
    # ── 앱 켜기·끄기 ─────────────────────────────────────
    def app(u, sleep=1.0):
      open(p.calls, 'a').write('--mark--\n'); requests.get(base + u, timeout=30); time.sleep(sleep)
      return calls().split('--mark--')[-1]
    t = app('/tools?enable=on'); ck('tools-on', 'systemctl start tools.service' in t and 'systemctl stop classify.service' in t and "llama-server@*" in t, t.replace('\n', ' | ')[:300])
    t = app('/tools?enable=off', 2); ck('tools-off', 'systemctl stop tools.service' in t and 'network_disp.py' in t, t.replace('\n', ' | ')[:300])
    t = app('/classifier?enable=on'); ck('classifier-on', 'systemctl start classify.service' in t and 'systemctl stop tools.service' in t)
    t = app('/classifier?enable=off'); ck('classifier-off', 'systemctl stop classify.service' in t)
    t = app('/llm?enable=on', 0.5); ck('llm-on', 'chat/run_chat.py --device ' + ('pibrain' if prod == 'pibrain' else 'pibo') in t and "systemctl stop llama-server@*" in t, t.replace('\n', ' | ')[:300])
    t = app('/cards?enable=on'); ck('cards-on', 'cards/run_cards.py --device ' + ('pibrain' if prod == 'pibrain' else 'pibo') in t, t.replace('\n', ' | ')[:300])
    hi = j('get', '/home_info').json(); ck('home_info-running', hi.get('running') == 'cards', str(hi.get('running')))
    t = app('/play?enable=on'); ck('play-on-stops-cards', 'play/run_play.py' in t and 'pkill -f /home/pi/openpibo-os/cards/run_cards.py' in t, t.replace('\n', ' | ')[:300])
    t = app('/play?enable=off'); ck('play-off', 'pkill -f /home/pi/openpibo-os/play/run_play.py' in t)
    t = app('/hwtest?enable=on', 0.5); ck('hwtest-on', 'test/test.py' in t and 'systemctl stop tools.service' in t)
    hi = j('get', '/home_info').json(); ck('home_info-running-hwtest', hi.get('running') == 'hwtest', str(hi.get('running')))
    t = app('/hwtest?enable=off'); ck('hwtest-off', 'pkill -f /home/pi/openpibo-os/test/test.py' in t)
    t = app('/llm?enable=off', 2.5); ck('llm-off', 'pkill -f /home/pi/openpibo-os/chat/run_chat.py' in t and 'systemctl stop llama-server@*' in t)
    # 코드 실행이 앱을 끄는가
    # 두 기기가 같은 때 서로 다른 앱을 켬(261222) — 끄기를 기다리는 사이에 끼어들어 둘 다 떴다. 이제 하나만 남는다
    def alive_apps():
      out = subprocess.run(['pgrep', '-af', '/home/pi/openpibo-os/(chat|cards|play|test)/'], stdout=subprocess.PIPE, text=True).stdout
      return sorted({m for l in out.split('\n') if 'pkill' not in l and 'pgrep' not in l for m in re.findall(r'(run_\w+|test/test)\.py', l)})
    worst = []
    for pair in (('cards', 'llm'), ('play', 'hwtest'), ('llm', 'play'), ('hwtest', 'cards')):
      ts = [threading.Thread(target=lambda a=a: requests.get(f'{base}/{a}?enable=on', timeout=40)) for a in pair * 2]
      [t.start() for t in ts]; [t.join() for t in ts]; time.sleep(0.8)
      worst.append(alive_apps())
    ck('switch-race', all(len(w) == 1 for w in worst), f'같은 때 두 앱을 켜도 하나만 {worst}')
    app('/cards?enable=on'); open(p.calls, 'a').write('--mark--\n')
    run('print(1)\n'); t = calls().split('--mark--')[-1]
    ck('run-stops-apps', all(x in t for x in ('systemctl stop tools.service classify.service llama-server@*', 'pkill -f /home/pi/openpibo-os/cards/run_cards.py')), t.replace('\n', ' | ')[:300])
    # ── 출력 지우기 ─────────────────────────────────────
    open(p.calls, 'a').write('--mark--\n'); c.emit('reset_log'); time.sleep(1.5); t = calls().split('--mark--')[-1]
    ck('reset_log-idle', ('servo init' in t or prod == 'pibrain') and 'network_disp.py' in t, t)
    # ── 공장 초기화 ─────────────────────────────────────
    for f in ('/home/pi/myimage/i.png', '/home/pi/mymodel/m/project.json', '/home/pi/myaudio/x.wav', '/home/pi/examples/zz_extra.json',
              '/home/pi/.kids/p/1/pet.json', '/home/pi/.kids/settings.json', '/home/pi/mymotion.json.bad-1', '/home/pi/.pibo_style', '/home/pi/.pibo_volume',
              '/home/pi/.pibo_voice', '/home/pi/.tmp.py', '/home/pi/.tmp_stt.wav', '/home/pi/capture.jpg', '/home/pi/code/facedb', '/home/pi/code/sub/deep.py',
              '/home/pi/code/.save-ab.tmp', '/home/pi/mymodel/.half/x', '/home/pi/examples/.old'):
      os.makedirs(os.path.dirname(f), exist_ok=True); open(f, 'w').write('x')
    open('/home/pi/config.json', 'w').write('{}'); os.makedirs('/home/pi/.ssh', exist_ok=True); open('/home/pi/.ssh/keep', 'w').write('k')
    os.symlink('/home/pi/.ssh', '/home/pi/code/lnk')          # 바로가기는 링크만 지우고 가리키는 곳은 그대로
    open(p.calls, 'a').write('--mark--\n'); c.emit('restore'); time.sleep(3); t = calls().split('--mark--')[-1]
    gone = ['/home/pi/code/a.py', '/home/pi/code/facedb', '/home/pi/code/sub', '/home/pi/myimage/i.png', '/home/pi/mymodel/m', '/home/pi/myaudio/x.wav',
            '/home/pi/examples/zz_extra.json', '/home/pi/.kids/p', '/home/pi/.kids/settings.json', '/home/pi/mymotion.json', '/home/pi/mymotion.json.bad-1',
            '/home/pi/.pibo_style', '/home/pi/.pibo_volume', '/home/pi/.pibo_voice', '/home/pi/.tmp.py', '/home/pi/.tmp_stt.wav', '/home/pi/capture.jpg']
    left = [g for g in gone if os.path.lexists(g)]
    ck('restore-deletes', not left, 'still there: ' + ', '.join(left))
    kept = ['/home/pi/.kids/voice/v.wav', '/home/pi/config.json', '/home/pi/.ssh/keep', '/home/pi/.model', '/home/pi/openpibo-os']
    ck('restore-keeps', all(os.path.lexists(k) for k in kept), str([k for k in kept if not os.path.lexists(k)]))
    exs = sorted(os.listdir('/home/pi/examples')); want = sorted(os.listdir(os.path.join(repo, 'examples')))
    ck('restore-examples', exs == want, f'{exs} vs {want}')
    ck('restore-dirs', all(os.path.isdir('/home/pi/' + d) and not os.listdir('/home/pi/' + d) for d in ('code', 'myimage', 'mymodel', 'myaudio')))
    ck('restore-wifi-default', "sudo /home/pi/openpibo-os/system/conwifi.sh wpa-psk pibo !pibo0314" in t, t.replace('\n', ' | ')[:300])
    ck('restore-shutdown', 'shutdown -h now' in t)
    c.close()
  finally:
    F.stop(p)

if __name__ == '__main__':
  repos = [F.PIBO] + [os.path.abspath(a) for a in sys.argv[1:]]
  for i, r in enumerate(repos):
    check(r, 19220 + i)
  F.finish()
