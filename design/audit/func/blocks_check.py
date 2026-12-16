"""블록 기능 검사(F-BLK): 툴박스(전체·쉬움 × 한/영)의 모든 블록과 드롭다운 선택지, 예제(main·global)를
기본값으로 파이썬을 만들고, 가짜 openpibo(진짜와 같은 인자 · 하드웨어 없는 모듈은 진짜 코드) 위에서 실제로 돌린다.
   $PY design/audit/func/blocks_check.py [../openpibo-os.pibrain]     (피보 리포에서. 인자를 주면 두 제품 모두)
결과: F-BLK-<제품>-… OK|FAIL. 자세한 기록은 /tmp/func_blocks_<제품>.json(블록마다 코드·부른 함수·오류)"""
import os, sys, json, subprocess, tempfile, shutil, re, concurrent.futures as cf
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import func_env as F

EXPECT = {   # 블록 종류 → 부른 함수 이름(정규식) 가운데 하나는 있어야 한다 — 블록 글자와 하는 일이 맞는지
  'ez_motion': r'motion\.Motion\.set_motion$', 'ez_mymotion': r'motion\.Motion\.set_mymotion$',
  'ez_sound': r'audio\.Audio\.play$', 'ez_note': r'audio\.Audio\.play$', 'ez_music': r'audio\.Audio\.play$',
  'ez_music_stop': r'audio\.Audio\.stop$', 'ez_picture': r'oled\.\w+\.draw_image$|Camera\.imshow_to_ide$',
  'ez_text': r'oled\.\w+\.draw_text$', 'ez_clear': r'oled\.\w+\.clear$', 'ez_photo': r'Camera\.read$',
  'ez_touch': r'Device\.get_touch$', 'ez_pir': r'Device\.get_pir$', 'ez_button': r'get_button$',
  'ez_seen': r'detect_face$|recognize_hand_gesture$|detect_object$', 'ez_gesture': r'recognize_hand_gesture$',
  'ez_emotion': r'analyze_face$',
}

def run_code(code, fenv, timeout=4):
  d = tempfile.mkdtemp(prefix='fblk_')
  py = os.path.join(d, 'prog.py'); open(py, 'w').write(code)
  log = os.path.join(d, 'calls.log'); open(log, 'w').close()
  e = dict(os.environ); e.update(fenv); e['FAKE_LOG'] = log; e['FUNC_LOG'] = os.path.join(d, 'cmds.log')
  try:
    r = subprocess.run([F.PY, '-c', 'import py_compile,sys; py_compile.compile(sys.argv[1], doraise=True)', py], capture_output=True, text=True, timeout=20)
    if r.returncode:
      return {'compile': r.stderr.strip().splitlines()[-1]}
    try:
      r = subprocess.run([F.PY, '-u', py], cwd='/home/pi/code', capture_output=True, text=True, timeout=timeout, env=e, input='42\n42\n42\n')
      res = {'rc': r.returncode, 'out': r.stdout[-400:], 'err': r.stderr[-1500:]}
    except subprocess.TimeoutExpired as t:
      res = {'rc': 'timeout', 'out': (t.stdout or b'')[-400:].decode(errors='replace') if isinstance(t.stdout, bytes) else (t.stdout or '')[-400:]}
    res['calls'] = [json.loads(l) for l in open(log) if l.strip()][:200]
    return res
  finally:
    shutil.rmtree(d, ignore_errors=True)

# 툴박스 기본값은 변수 블록(값 None)인 곳이 많다 — 진짜 수업에선 학생이 값을 넣는다. None 으로 죽으면 그럴듯한 값을 차례로 넣어 다시 돌린다
IMG = "__import__('numpy').full((480, 640, 3), 100, __import__('numpy').uint8)"
CANDS = [IMG, "[1, 2, 3]", "'abc'", "{'name': 'x', 'a': 1}", "'#ff0000'", "(255, 0, 0)", "3"]
NONE_ERR = re.compile(r"NoneType|must be image data|\"None\"|!_img.empty|!ssize.empty|must be tuple")
def run_with_values(code, fenv, timeout=4):
  res = run_code(code, fenv, timeout)
  vars_ = re.findall(r'^(\w+) = None$', code, re.M)
  if not vars_ or res.get('rc') in (0, 'timeout', None) or not NONE_ERR.search(res.get('err', '')):
    return res
  import itertools
  combos = [tuple([v] * len(vars_)) for v in CANDS] + list(itertools.islice(itertools.product(CANDS, repeat=len(vars_)), 60))
  for combo in combos:
    vals = dict(zip(vars_, combo))
    c2 = re.sub(r'^(\w+) = None$', lambda m: f'{m.group(1)} = {vals[m.group(1)]}', code, flags=re.M)
    r2 = run_code(c2, fenv, timeout)
    if r2.get('rc') in (0, 'timeout'):
      r2['filled'] = vals
      return r2
  res['filled'] = 'none worked'
  return res

# 기본값(학생이 채울 자리)만으로는 못 도는 것 — 블록 잘못이 아니다(OK 로 두고 note 로 남김)
VALUE_ERR = re.compile(r"IndexError|KeyError|math domain|NoneType|must be image data|must be tuple|does not exist|!_img.empty|!ssize.empty|empty sequence|iterable argument is empty|Microphone not found|USB camera \d was not found|outside loop|not properly in loop")
API_ERR = re.compile(r"missing \d+ required|unexpected keyword|takes \d+ positional|has no attribute|NameError|ModuleNotFoundError|ImportError|SyntaxError|unknown model")
def last_err(err):
  lines = [l for l in (err or '').strip().splitlines() if l.strip()]
  return lines[-1] if lines else ''

def check(repo, port):
  prod = F.product(repo)
  fenv = F.fake_env(repo)
  F.make_home(repo, fenv)
  exdir = tempfile.mkdtemp(prefix='fex_')
  for f in os.listdir(os.path.join(repo, 'examples')):
    if f.endswith('.json'): shutil.copy(os.path.join(repo, 'examples', f), os.path.join(exdir, 'main__' + f))
  ls = subprocess.run(['git', '-C', repo, 'ls-tree', '--name-only', 'origin/global', 'examples/'], capture_output=True, text=True).stdout.split()
  for f in ls:
    if f.endswith('.json'):
      open(os.path.join(exdir, 'global__' + os.path.basename(f)), 'w').write(
        subprocess.run(['git', '-C', repo, 'show', 'origin/global:' + f], capture_output=True, text=True).stdout)
  p = F.start(repo, port)
  dump = f'/tmp/func_dump_{prod}.json'
  try:
    r = subprocess.run(['node', os.path.join(F.HERE, 'blocks_dump.js'), f'http://{F.lan_ip()}:{port}/ide', dump, exdir], capture_output=True, text=True, timeout=600)
    F.ck(f'F-BLK-{prod}-dump', r.returncode == 0, (r.stderr or '')[-300:])
    if r.returncode: return
  finally:
    F.stop(p)
  d = json.load(open(dump))
  F.ck(f'F-BLK-{prod}-pageerror', not d['errors'], ' / '.join(d['errors'])[:300])
  jobs = []
  for b in d['blocks']:
    jobs.append((b, None))
    for v in b.get('variants', []): jobs.append((b, v))
  report = []
  def one(job):
    b, v = job
    src = v or b
    if 'gen_error' in src: return (b, v, {'gen_error': src['gen_error']})
    return (b, v, run_with_values(src['code'], fenv))
  with cf.ThreadPoolExecutor(8) as ex:
    results = list(ex.map(one, jobs))
  fails = {}; notes = {}
  for b, v, res in results:
    key = f"{b['type']}" + (f" [{v['field']}={v['value']}]" if v else '') + f" ({b['level']}/{b['lang']})"
    code = (v or b).get('code', '')
    prob = None; note = None
    if 'gen_error' in res: prob = 'gen: ' + res['gen_error'][:200]
    elif 'compile' in res:
      if VALUE_ERR.search(res['compile']): note = 'compile: ' + res['compile']
      else: prob = 'compile: ' + res['compile']
    elif res['rc'] not in (0, 'timeout'):
      e = last_err(res['err'])
      repo_missing = re.search(r'"(/home/pi/openpibo-os/[^"]+)" does not exist', res['err'] or '')
      if API_ERR.search(e) or repo_missing: prob = 'run: ' + e
      elif VALUE_ERR.search(e): note = 'value-dependent: ' + e
      else: prob = 'run: ' + e
    elif res['rc'] == 'timeout' and 'while' not in code and 'input(' not in code and not (res['calls'] and 'motion.' in res['calls'][-1]['f']):
      prob = 'timeout (no loop)'
    else:
      exp = EXPECT.get(b['type'])
      if exp and code.strip() and not any(re.search(exp, c['f']) for c in res['calls']):
        prob = f'expected call /{exp}/ not made; calls=' + ','.join(c['f'] for c in res['calls'][:8])
    if note: notes.setdefault(b['type'], []).append(f'{key}: {note}')
    report.append({'key': key, 'label': (v or b).get('label'), 'code': code, 'empty_inputs': b.get('empty_inputs'), 'res': res, 'problem': prob, 'note': note})
    if prob: fails.setdefault(b['type'], []).append(f'{key}: {prob}')
  ex_rep = []
  for e in d['examples']:
    key = f"example {e['file']} ({e['lang']})"
    if 'gen_error' in e:
      F.ck(f'F-BLK-{prod}-ex-{e["file"]}-{e["lang"]}', False, e['gen_error'][:200]); continue
    res = run_code(e['code'], fenv, timeout=5)
    prob = None
    if 'compile' in res: prob = 'compile: ' + res['compile']
    elif res['rc'] not in (0, 'timeout'): prob = 'run: ' + last_err(res['err'])
    ex_rep.append({'key': key, 'code': e['code'], 'n': e.get('n'), 'res': res, 'problem': prob, 'note': note})
    F.ck(f'F-BLK-{prod}-ex-{e["file"]}-{e["lang"]}', not prob, prob or f"{e.get('n')} blocks, {len(res['calls'])} calls")
  json.dump({'blocks': report, 'examples': ex_rep}, open(f'/tmp/func_blocks_{prod}.json', 'w'), ensure_ascii=False, indent=1)
  types = sorted({b['type'] for b in d['blocks']})
  for t in types:
    F.ck(f'F-BLK-{prod}-{t}', t not in fails, ' | '.join(fails.get(t, []))[:700] or ('note: ' + ' | '.join(notes[t])[:300] if t in notes else ''))
  shutil.rmtree(exdir, ignore_errors=True)

if __name__ == '__main__':
  repos = [F.PIBO] + [os.path.abspath(a) for a in sys.argv[1:]]
  for i, r in enumerate(repos):
    check(r, 19210 + i)
  F.finish()
