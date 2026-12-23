"""파이썬 예제 검사(F-PYEX, 261223): examples/dev_*.py(개발자 스타일에서만 보이는 예제)를 가짜 openpibo 위에서 끝까지 돌리고 결과를 본다.
   $PY design/audit/func/examples_check.py [../openpibo-os.pibrain]
가짜 /home/pi 를 만든다 — ide·ui·boot·logic 과 같이 돌리지 말 것"""
import os, sys, re, csv, glob, json, signal, subprocess, tempfile, time
import requests
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import func_env as F

# 가짜 라이브러리가 못 흉내 내는 것만 바꾼다: 확률은 진짜처럼 배열, 온도 파일, 듣기·대화의 여러 경우
PRE = '''
import builtins, io, os, sys, runpy, itertools, numpy as np
_open = builtins.open
def _o(p, *a, **k):
  return io.StringIO("54321") if str(p).startswith("/sys/class/thermal") else _open(p, *a, **k)
builtins.open = _o
import openpibo.vision_classify as vc, openpibo.speech as sp
case = os.environ.get("CASE", "")
_ans = itertools.cycle([("good", np.array([.95, .05], np.float32)), ("bad", np.array([.2, .8], np.float32)), (None, None), ("good", np.array([.55, .45], np.float32))])
class CC(vc.CustomClassifier):
  classes = ["good", "bad"]
  def load(self, model_path):
    if case == "nomodel": raise FileNotFoundError("Model folder not found: " + model_path)
  def predict(self, img, threshold=0.0, draw=False): return next(_ans)
vc.CustomClassifier = CC
_hear = itertools.cycle(["안녕", "", "이름이 뭐야"])
class ST(sp.SpeechToText):
  def listen(self, timeout=5, filename=None, end_silence=0.8): return next(_hear)
sp.SpeechToText = ST
class DL(sp.Dialog):
  def start_llm(self, port=50020, timeout=120): super().start_llm(port, timeout); return case != "noserver"
  def call_llm(self, *a, **k):
    if case == "crash": raise Exception("Could not reach the LLM server")
    return super().call_llm(*a, **k)
sp.Dialog = DL
runpy.run_path(sys.argv[1], run_name="__main__")
'''


def run(repo, fenv, name, case='', sub=(), timeout=60, bg=False):
  src = open(os.path.join(repo, 'examples', name), encoding='utf-8').read()
  for a, b in sub:
    assert a in src, a
    src = src.replace(a, b)
  d = tempfile.mkdtemp(prefix='fpyex_')
  open(d + '/prog.py', 'w').write(src); open(d + '/pre.py', 'w').write(PRE); open(d + '/calls', 'w').close()
  e = dict(os.environ, **fenv); e.update(FAKE_LOG=d + '/calls', FUNC_LOG=d + '/cmds', CASE=case)
  p = subprocess.Popen([F.PY, '-u', d + '/pre.py', d + '/prog.py'], cwd='/home/pi/code', env=e, stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True, start_new_session=True)
  calls = lambda: [json.loads(l) for l in open(d + '/calls') if l.strip()]
  if bg: return p, calls
  try:
    out = p.communicate(timeout=timeout)[0]
  except subprocess.TimeoutExpired:
    os.killpg(p.pid, signal.SIGKILL); out = (p.communicate()[0] or '') + '\n(timeout)'
  return p.returncode, out, [c['f'] for c in calls()], calls()


def check(repo, port):
  prod = F.product(repo); fenv = F.fake_env(repo); F.make_home(repo, fenv)
  ck = lambda n, ok, d='': F.ck(f'F-PYEX-{prod}-{n}', ok, str(d).replace('\n', ' ⏎ ')[-260:])
  names = sorted(os.path.basename(p) for p in glob.glob(os.path.join(repo, 'examples', '*.py')))
  ck('files', names == ['dev_api.py', 'dev_inspect.py', 'dev_speed.py', 'dev_voice.py'], names)

  rc, out, f, _ = run(repo, fenv, 'dev_speed.py')
  rows = re.findall(r'^(\w+)((?:\s+[\d.]+){5})$', out, re.M)
  ck('speed', rc == 0 and [r[0] for r in rows] == ['object', 'face', 'pose', 'hand'] and f.count('vision_detect.Detect.detect_object') == 11
     and f.count('vision_detect.Detect.load_hand_gesture_model') >= 1, out)

  fast = [('WAIT = 1.0', 'WAIT = 0')]
  for x in glob.glob('/home/pi/code/inspect_*.csv'): os.remove(x)
  rc, out, f, _ = run(repo, fenv, 'dev_inspect.py', sub=fast)
  fs = glob.glob('/home/pi/code/inspect_*.csv'); raw = open(fs[0], 'rb').read() if fs else b''
  t = list(csv.reader(raw.decode('utf-8-sig').splitlines()))
  ck('inspect', rc == 0 and raw[:3] == b'\xef\xbb\xbf' and len(t) == 21 and [r[2] for r in t[1:5]] == ['good', 'bad', 'unsure', 'unsure']
     and 'unsure: 10 (50%)' in out and 'good: 5 (25%)' in out and f.count('hw.ide_show') == 20, out)
  rc, out, f, _ = run(repo, fenv, 'dev_inspect.py', 'nomodel')
  ck('inspect-no-model', rc == 1 and 'not found: parts' in out and 'Traceback' not in out, out)

  rc, out, f, c = run(repo, fenv, 'dev_voice.py')
  ck('voice', rc == 0 and out.count('robot:') == 2 and '(no voice)' in out and f.count('audio.Audio.play') == 2 and f[-1].endswith('stop_llm'), out)
  for case, code in (('noserver', 1), ('crash', 1)):
    rc, out, f, _ = run(repo, fenv, 'dev_voice.py', case)
    ck('voice-' + case, rc == code and f[-1].endswith('stop_llm'), out)   # 무슨 일이 있어도 대화 모델을 끈다
  rc, out, f, c = run(repo, fenv, 'dev_voice.py', sub=[("LANG = 'ko'", "LANG = 'en'")])
  ck('voice-en', rc == 0 and any(x['a'].get('model') == 'themaker-en' for x in c), out)

  p, calls = run(repo, fenv, 'dev_api.py', sub=[('PORT = 8000', f'PORT = {port}')], bg=True)
  try:
    url = p.stdout.readline().split()[-1]; base = f'http://127.0.0.1:{port}'; key = {'key': url.split('key=')[1]}
    if not F.wait_port(port): raise RuntimeError('안 떴다')
    get = lambda u, **k: requests.get(base + u, timeout=10, **k); post = lambda u, **k: requests.post(base + u, timeout=10, **k)
    st = [get('/').status_code, get('/see', params={'key': 'x'}).status_code, post('/say', json={'text': 'a'}).status_code, get('/photo', params={'key': '한글'}).status_code]
    ck('api-key', st == [401] * 4, st)
    pg = get('/', params=key); ph = get('/photo', params=key); se = get('/see', params=key).json()
    ck('api-get', pg.status_code == 200 and 'Robot API' in pg.text and ph.content[:2] == b'\xff\xd8' and se['objects'][0]['name'] == 'person', se)
    ok = [post('/say', params=key, json={'text': '안녕'}).status_code, post('/light', params=key, json={'r': 255, 'g': 0, 'b': 7}).status_code]
    bad = [post('/say', params=key, json={'text': ''}).status_code, post('/say', params=key, json={'text': 'a' * 101}).status_code,
           post('/light', params=key, json={'r': 256, 'g': 0, 'b': 0}).status_code, post('/light', params=key, json={'r': 1}).status_code]
    c = calls(); led = [list(x['a'].values()) for x in c if re.search(r'eye_on$|led_on$', x['f'])]
    ck('api-post', ok == [200, 200] and bad == [422] * 4 and led == [[255, 0, 7]], f'{ok} {bad} {led}')
    ck('api-say-plays', any(x['f'] == 'audio.Audio.play' for x in c), [x['f'] for x in c][-4:])
  except Exception as e:
    ck('api', False, repr(e))
  finally:
    os.killpg(p.pid, signal.SIGKILL); p.wait()


if __name__ == '__main__':
  for i, r in enumerate([F.PIBO] + [os.path.abspath(a) for a in sys.argv[1:]]):
    check(r, 19420 + i)
  F.finish()
