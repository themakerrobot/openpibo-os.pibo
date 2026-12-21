"""기능 전수 조사 — AI 가르치기(classifier/run_classify.py + static/app.js) 와 로봇 쪽 추론(openpibo.vision_classify).

실제 서버를 가짜 카메라로 띄우고, 브라우저(playwright)로 이미지 · 손 · 얼굴 · 포즈를 모아 가르치고 저장한 뒤,
같은 그림을 로봇 코드(CustomClassifier)에 넣어 브라우저의 답과 견준다. 보관함(이어서 배우기·이름 바꾸기·내려받기·지우기),
[시험], 카메라 고르기·카메라 실패 다시 켜기, 떠날 때 묻기, 종류 비우기, cf.draw, check.html + score_check.py 까지.

  $PY design/audit/func/classifier_check.py [../openpibo-os.pibrain]

그림(리포에 넣지 않는다 — 남의 사진):
  이미지  PIL 로 그린 빨간 공 · 파란 상자(직접 만듦)
  손      FUNC_RPS  = rps_data_sample 폴더(rock/ paper/)          — MediaPipe Model Maker 예제 데이터
  얼굴·몸 FUNC_LFW  = LFW 사진 폴더(<이름>_0001.jpg 꼴)        — 없으면 그 소스는 SKIP
MediaPipe 가 있는 파이썬(기기와 같은 mediapipe 0.10.18): CLS_PY(없으면 이 파이썬). 없으면 손·얼굴·포즈의 로봇 쪽 견주기는 SKIP
포트 19430~19439. 모델은 임시 폴더(PIBO_MODEL_ROOT)에 — /home/pi 는 건드리지 않는다
"""
import io
import json
import os
import random
import shutil
import subprocess
import sys
import tempfile
import time
import urllib.parse
import zipfile

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from common import HERE, Report, http, lan_ip, products, start, stop, wait_port  # noqa: E402
import fakehw  # noqa: E402

PY = sys.executable
SCRATCH = os.environ.get('FUNC_SCRATCH', '/tmp/pibo_func')   # 시험 그림·mediapipe 가상환경을 둔 곳(리포 밖)
CLS_PY = os.environ.get('CLS_PY') or (SCRATCH + '/clsvenv/bin/python' if os.path.exists(SCRATCH + '/clsvenv/bin/python') else PY)
RPS = os.environ.get('FUNC_RPS') or SCRATCH + '/rps/rps_data_sample'
LFW = os.environ.get('FUNC_LFW') or SCRATCH + '/lfw/lfw_multifaces-retrieval'
R = Report('F-CLS')


def make_images(root):
  """소스마다 {train: {종류: 폴더}, test: [(파일, 종류)]}"""
  from PIL import Image, ImageDraw
  rnd = random.Random(7)
  out = {}
  # 이미지 — 빨간 공 / 파란 상자
  sets = {'train': {}, 'test': []}
  for cls, color, shape in (('빨간 공', (220, 30, 30), 'ball'), ('파란 상자', (30, 60, 210), 'box')):
    d = os.path.join(root, 'image', 'train', shape)
    os.makedirs(d, exist_ok=True)
    sets['train'][cls] = d
    for i in range(26):
      bg = tuple(rnd.randint(170, 240) for _ in range(3))
      im = Image.new('RGB', (640, 480), bg)
      dr = ImageDraw.Draw(im)
      s = rnd.randint(90, 170)
      x, y = rnd.randint(60, 640 - 60 - s), rnd.randint(40, 480 - 40 - s)
      (dr.ellipse if shape == 'ball' else dr.rectangle)([x, y, x + s, y + s], fill=tuple(max(0, min(255, c + rnd.randint(-25, 25))) for c in color))
      p = os.path.join(d if i < 20 else os.path.join(root, 'image', 'test'), f'{shape}_{i:02d}.jpg')
      os.makedirs(os.path.dirname(p), exist_ok=True)
      im.save(p, quality=92)
      if i >= 20:
        sets['test'].append((p, cls))
  out['image'] = sets
  # 손 — 주먹 / 보
  if os.path.isdir(os.path.join(RPS, 'rock')):
    sets = {'train': {}, 'test': []}
    for cls, sub in (('주먹', 'rock'), ('보', 'paper')):
      files = sorted(f for f in os.listdir(os.path.join(RPS, sub)) if f.endswith('.jpg'))
      rnd.shuffle(files)
      d = os.path.join(root, 'hand', sub)
      os.makedirs(d)
      for f in files[:24]:
        shutil.copy(os.path.join(RPS, sub, f), d)
      sets['train'][cls] = d
      sets['test'] += [(os.path.join(RPS, sub, f), cls) for f in files[24:30]]
    out['hand'] = sets
  # 얼굴·몸 — 두 사람
  if os.path.isdir(LFW):
    for src in ('face', 'pose'):
      sets = {'train': {}, 'test': []}
      for cls, who in (('부시', 'George_W_Bush'), ('파월', 'Colin_Powell')):
        files = sorted(f for f in os.listdir(LFW) if f.startswith(who + '_'))
        d = os.path.join(root, src, who)
        os.makedirs(d)
        for f in files[:24]:
          shutil.copy(os.path.join(LFW, f), d)
        sets['train'][cls] = d
        sets['test'] += [(os.path.join(LFW, f), cls) for f in files[40:46]]
      out[src] = sets
  return out


def robot_predict(model_dir, files, size, extra=''):
  """CLS_PY(mediapipe 있음)로 CustomClassifier — 가짜 카메라와 같은 크기로 덮어 자른 그림을 넣는다"""
  code = r'''
import sys, json, os, types
repo, model, size, files, extra = sys.argv[1], sys.argv[2], sys.argv[3], json.loads(sys.argv[4]), sys.argv[5]
pkg = types.ModuleType('openpibo'); pkg.__path__ = [os.path.join(repo, 'openpibo')]; sys.modules['openpibo'] = pkg
import cv2, numpy as np
from openpibo import vision_classify as V
from openpibo.vision_classify import CustomClassifier
def cover(img):
  if not size: return img
  w, h = (int(x) for x in size.split('x'))
  ih, iw = img.shape[:2]; s = max(w / iw, h / ih)
  img = cv2.resize(img, (max(w, int(round(iw * s))), max(h, int(round(ih * s)))))
  ih, iw = img.shape[:2]; y, x = (ih - h) // 2, (iw - w) // 2
  return np.ascontiguousarray(img[y:y + h, x:x + w])
out = {}
cf = CustomClassifier()
V.MODEL_ROOT = os.path.dirname(model)
cf.load(os.path.basename(model))           # 이름만 넘겨도 MODEL_ROOT 에서 찾는다
out['classes'] = cf.classes; out['source'] = cf.source; out['variant'] = cf.variant
res = []
for f in files:
  img = cover(cv2.imread(f))
  name, probs = cf.predict(img)
  res.append({'file': f, 'label': name, 'probs': None if probs is None else [float(p) for p in probs]})
out['res'] = res
if 'draw' in extra:
  pick = next((r['file'] for r in res if r['label'] is not None), files[0])   # 로봇이 찾은 그림으로(세로로 자르면 손이 잘린 그림도 있다)
  img = cover(cv2.imread(pick)); before = img.copy()
  name, probs = cf.predict(img, draw=True)
  out['draw_changed'] = int((img != before).any(axis=2).sum())
  img2 = cover(cv2.imread(pick)); cf.predict(img2); b2 = img2.copy(); r = cf.draw(img2)
  out['draw2_changed'] = int((img2 != b2).any(axis=2).sum()); out['draw_returns_img'] = r is img2
  blank = np.full((480, 640, 3), 30, np.uint8); b3 = blank.copy()
  n3, p3 = cf.predict(blank, draw=True)
  out['blank'] = [n3, None if p3 is None else 'probs']; out['blank_changed'] = int((blank != b3).any(axis=2).sum())
  n4, p4 = cf.predict(cover(cv2.imread(files[0])), threshold=1.01)
  out['thr'] = n4
errs = {}
for bad in ('old.keras', '/nope/none'):
  try: cf.load(bad); errs[bad] = 'no error'
  except Exception as e: errs[bad] = type(e).__name__ + ': ' + str(e)[:80]
out['errs'] = errs
print(json.dumps(out, ensure_ascii=False))
'''
  p = subprocess.run([CLS_PY, '-c', code, REPO_NOW[0], model_dir, size or '', json.dumps(files), extra],
                     capture_output=True, text=True, timeout=300)
  if p.returncode:
    return {'error': p.stderr[-1500:]}
  return json.loads(p.stdout.strip().splitlines()[-1])


REPO_NOW = ['']


def has_mediapipe():
  return subprocess.run([CLS_PY, '-c', 'import mediapipe, onnxruntime'], capture_output=True).returncode == 0


def post_form(url, fields=None, files=None, timeout=60):
  """multipart/form-data — files: {이름: (파일 이름, 바이트)}"""
  import uuid
  import urllib.error
  import urllib.request
  bd = uuid.uuid4().hex
  body = b''
  for k, v in (fields or {}).items():
    body += f'--{bd}\r\nContent-Disposition: form-data; name="{k}"\r\n\r\n'.encode() + str(v).encode('utf-8') + b'\r\n'
  for k, (fn, data) in (files or {}).items():
    body += (f'--{bd}\r\nContent-Disposition: form-data; name="{k}"; filename="{fn}"\r\n'
             'Content-Type: application/octet-stream\r\n\r\n').encode('utf-8') + data + b'\r\n'
  body += f'--{bd}--\r\n'.encode()
  req = urllib.request.Request(url, data=body, method='POST', headers={'Content-Type': f'multipart/form-data; boundary={bd}'})
  try:
    with urllib.request.urlopen(req, timeout=timeout) as r:
      return r.status, json.loads(r.read().decode('utf-8'))
  except urllib.error.HTTPError as e:
    try:
      return e.code, json.loads(e.read().decode('utf-8'))
    except ValueError:
      return e.code, {}


def zip_bytes(entries, deflate=False):
  b = io.BytesIO()
  with zipfile.ZipFile(b, 'w', zipfile.ZIP_DEFLATED if deflate else zipfile.ZIP_STORED) as z:
    for n, d in entries:
      z.writestr(n, d)
  return b.getvalue()


def old624_zip():
  """pibo-lab [분류툴]이 내보내던 모양(TF.js) — 지금 로봇은 못 읽는다"""
  return zip_bytes([('model.json', '{}'), ('weightsSpecs.json', '[]'), ('weights.bin', b'\0' * 8), ('labels.txt', 'a\nb\n')])


def import_api(dev, repo, url, models):
  """[가져오기] 서버(POST /api/models/import, 261221) — 덮어쓰지 않음·특징 모델·labels.txt 는 로봇 것·나쁜 zip 막기.
  끝나면 만든 모델을 지운다(화면 시험은 빈 보관함에서 시작한다)"""
  ex = os.path.join(repo, 'classifier', 'static', 'models', 'mobilenet_v3_small_embedder.tflite')
  proj = {'source': 'image', 'classes': ['빨간 공', '파란 상자'], 'sampleCounts': [3, 3], 'trainedAt': '2026-12-21'}
  clf = {'format': 'teachlab-classifier', 'classes': ['빨간 공', '파란 상자'], 'totalCount': 10}
  good = [('project.json', json.dumps(proj)), ('classifier.json', json.dumps(clf)), ('classifier.bin', b'\0' * 40)]
  made = []
  try:
    c, j = post_form(url + 'api/models', {'name': '가져오기'}, {'project': ('p', json.dumps(proj).encode()),
         'classifier_json': ('c', json.dumps(clf).encode()), 'classifier_bin': ('b', b'\0' * 40), 'samples': ('s', b'{"x":1}')})
    made.append('가져오기')
    c, z = http('GET', url + 'api/models/' + urllib.parse.quote('가져오기') + '/zip', raw=True)
    c1, j1 = post_form(url + 'api/models/import', files={'file': ('가져오기.zip', z)})
    c2, j2 = post_form(url + 'api/models/import', files={'file': ('가져오기.zip', z)})
    n1, n2 = (j1.get('model') or {}).get('name'), (j2.get('model') or {}).get('name')
    made += [x for x in (n1, n2) if x]
    d = os.path.join(models, n1 or '-')
    files = sorted(os.listdir(d)) if os.path.isdir(d) else []
    R.check(c1 == 200 and n1 == '가져오기_1' and j1.get('renamed') is True and n2 == '가져오기_2'
            and files == sorted(['classifier.bin', 'classifier.json', 'labels.txt', 'mobilenet_v3_small_embedder.tflite', 'project.json', 'samples.json'])
            and json.load(open(os.path.join(d, 'project.json'), encoding='utf-8'))['name'] == n1,
            f'[{dev}] 가져오기: [내려받기] zip → 같은 이름이 있으면 _1·_2(덮어쓰지 않음), 파일 6개', json.dumps([c1, j1, j2, files], ensure_ascii=False)[:600])
    flat = zip_bytes(good + [('labels.txt', 'evil'), ('mobilenet_v3_small_embedder.tflite', b'evil'), ('__MACOSX/._project.json', b'x')])
    c3, j3 = post_form(url + 'api/models/import', {'name': '준이름'}, {'file': ('zzz.zip', flat)})
    n3 = (j3.get('model') or {}).get('name')
    made += [n3] if n3 else []
    d3 = os.path.join(models, n3 or '-')
    lab = open(os.path.join(d3, 'labels.txt'), encoding='utf-8').read() if os.path.isdir(d3) else ''
    same_ex = os.path.isdir(d3) and open(os.path.join(d3, 'mobilenet_v3_small_embedder.tflite'), 'rb').read() == open(ex, 'rb').read()
    R.check(c3 == 200 and n3 == '준이름' and lab == '빨간 공\n파란 상자\n' and same_ex,
            f'[{dev}] 가져오기: 파일만 압축한 zip·준 이름 → 그 이름, labels.txt·특징 모델은 로봇 것으로 새로', json.dumps([c3, j3, lab], ensure_ascii=False)[:400])
    bad = {
      'err_import_old': old624_zip(),
      'err_import_zip': b'not a zip',
      'err_import_zip ..': zip_bytes([('../project.json', '{}')]),
      'err_import_many': zip_bytes([('a/project.json', '{}'), ('b/project.json', '{}')]),
      'err_import_none': zip_bytes([('readme.txt', 'x')]),
      'err_model_bad': zip_bytes([('project.json', json.dumps(dict(proj, source='voice')))] + good[1:]),
      'err_import_big': zip_bytes(good + [('samples.json', b'\0' * (65 * 1024 * 1024))], deflate=True),
    }
    got = {}
    for k, data in bad.items():
      c, j = post_form(url + 'api/models/import', files={'file': ('a.zip', data)})
      got[k] = (c, j.get('error'))
    left = sorted(x for x in os.listdir(models) if x.startswith('.'))
    R.check(all(c == 400 and e == k.split()[0] for k, (c, e) in got.items()) and not left,
            f'[{dev}] 가져오기: 예전 판(624)·zip 아님·../·두 모델·모델 없음·잘못된 종류·풀면 64MB 넘음 → 각 안내(400)·임시 폴더 없음', json.dumps([got, left], ensure_ascii=False))
  finally:
    for n in made:
      shutil.rmtree(os.path.join(models, n), ignore_errors=True)


def run(dev, repo, base, ip, imgs):
  REPO_NOW[0] = repo
  tmp = tempfile.mkdtemp(prefix=f'func_cls_{dev}_')
  ctl, models, hw_log = os.path.join(tmp, 'ctl'), os.path.join(tmp, 'mymodel'), os.path.join(tmp, 'hw.jsonl')
  os.makedirs(ctl)
  size = '640x480' if dev == 'pibo' else '480x640'
  with open(os.path.join(ctl, 'size'), 'w') as f:
    f.write(size)
  with open(os.path.join(ctl, 'default'), 'w') as f:
    f.write(imgs['image']['train']['빨간 공'])
  env = dict(os.environ, FAKECAM_CTL=ctl, PIBO_MODEL_ROOT=models, PYTHONDONTWRITEBYTECODE='1')
  port = base
  p = start([PY, os.path.join(HERE, 'serve_classify.py'), repo, hw_log, str(port)], os.path.join(tmp, 'server.out'), env=env)
  try:
    if not R.check(wait_port(port), f'[{dev}] 분류기 서버 띄우기', open(os.path.join(tmp, 'server.out')).read()[-800:]):
      return
    cfg = {'dev': dev, 'url': f'http://{ip}:{port}/', 'ip': ip, 'port': port, 'ctl': ctl, 'models': models, 'hw_log': hw_log, 'tmp': tmp,
           'imgs': imgs, 'size': size, 'mp': has_mediapipe()}
    import_api(dev, repo, cfg['url'], models)
    old_zip = os.path.join(tmp, 'old624.zip')
    with open(old_zip, 'wb') as f:
      f.write(old624_zip())
    cfg['old_zip'] = old_zip
    out_json = os.path.join(tmp, 'browser_result.json')
    cfg['out'] = out_json
    cfg['server'] = {'pid': p.pid, 'cmd': [PY, os.path.join(HERE, 'serve_classify.py'), repo, hw_log, str(port)],
                     'env': {'FAKECAM_CTL': ctl, 'PIBO_MODEL_ROOT': models, 'PYTHONDONTWRITEBYTECODE': '1'}}
    pr = subprocess.run(['node', os.path.join(HERE, 'classifier_check.js'), json.dumps(cfg, ensure_ascii=False)],
                        capture_output=True, text=True, timeout=1800)
    for line in pr.stdout.splitlines():
      if line.startswith('UI '):
        _, st, rest = line.split(' ', 2)
        R.check(True if st == 'OK' else (None if st == 'SKIP' else False), f'[{dev}] ' + rest.split(' — ')[0],
                rest.split(' — ', 1)[1] if ' — ' in rest else '')
      elif line.strip():
        print('   ', line)
    if pr.returncode not in (0, 1):
      R.check(False, f'[{dev}] 화면 시험 스크립트', pr.stderr[-2000:])
    try:
      res = json.load(open(out_json, encoding='utf-8'))
    except OSError:
      res = {}
    # 로봇 쪽: 저장한 모델을 CustomClassifier 로 — 브라우저 [시험] 답과 견준다
    for src, info in (res.get('saved') or {}).items():
      if src != 'image' and not cfg['mp']:
        R.check(None, f'[{dev}] {src}: 로봇 CustomClassifier 로 같은 답', '(mediapipe 있는 CLS_PY 없음)')
        continue
      folder = os.path.join(tmp, 'snap', info['name'])
      files = sorted(os.listdir(folder)) if os.path.isdir(folder) else []
      want = ['classifier.bin', 'classifier.json', 'labels.txt', 'project.json', 'samples.json',
              {'image': 'mobilenet_v3_small_embedder.tflite', 'hand': 'hand_landmarker.task', 'face': 'face_landmarker.task',
               'pose': 'pose_landmarker_lite.task'}[src]]
      R.check(sorted(want) == files, f'[{dev}] {src}: 모델 폴더 파일 6개(특징 모델 포함)', f'{files}')
      tests = [t['file'] for t in info['tests']]
      first = next((i for i, t in enumerate(info['tests']) if t.get('label')), 0)     # 그림 시험은 브라우저가 찾은 그림으로
      tests = tests[first:] + tests[:first]
      info['tests'] = info['tests'][first:] + info['tests'][:first]
      rp = robot_predict(folder, tests, size, 'draw' if src in ('image', 'hand') else '')
      if 'error' in rp:
        R.check(False, f'[{dev}] {src}: CustomClassifier 불러오기·추론', rp['error'])
        continue
      same, n, one, diffs, rows, hard = 0, 0, 0, [], [], 0
      for t, r in zip(info['tests'], rp['res']):
        b, rl = t.get('label'), r['label']
        rows.append(f"{os.path.basename(t['file'])}:{b}/{rl}")
        if b is None and rl is None:
          continue
        if (b is None) != (rl is None):
          one += 1                   # 한쪽만 찾음(브라우저는 영상 모드라 앞 장면을 따라간다 — 정지 사진 한 장만 보는 로봇과 다를 수 있다)
          continue
        n += 1
        same += int(b == rl)
        if b != rl and r['probs'] and max(r['probs']) >= 0.75 and t.get('probs') and max(t['probs']) >= 0.75:
          hard += 1                  # 둘 다 확신(75% 이상)하는데 답이 다름 — 경계 사진이 아닌 진짜 어긋남
        if r['probs'] and t.get('probs'):
          diffs.append(max(abs(x - y) for x, y in zip(r['probs'], t['probs'])))
      # 같은 그림이면 답이 모두 같아야 한다(사용자 261216 — 기준을 느슨하게 하지 말 것). 다르면 FAIL 로 남기고 까닭을 보고한다
      ok_eq = same == n
      R.check(rp['classes'] == info['classes'] and rp['source'] == src and n > 0 and ok_eq,
              f'[{dev}] {src}: 같은 카메라 그림 — 브라우저 [시험] 답 = 로봇 CustomClassifier 답 (둘 다 찾은 {n}장 중 {same}, 확신하고 다름 {hard}, 한쪽만 찾음 {one})',
              f"classes={rp['classes']} {rows} 확률 최대 차 {max(diffs) if diffs else '-'}")
      R.check(one <= max(1, len(rows) // 6), f'[{dev}] {src}: 한쪽만 찾은 그림 {one}/{len(rows)} (1/6 이하)', str(rows))
      if diffs:
        R.check(max(diffs) < 0.3, f'[{dev}] {src}: 확률 차이 0.3 아래(최대 {max(diffs):.3f})', f'{[round(d, 3) for d in diffs]}')
      if 'draw_changed' in rp:
        R.check(rp['draw_changed'] > 50 and rp['draw2_changed'] > 50 and rp['draw_returns_img'],
                f'[{dev}] {src}: predict(draw=True)·draw() 가 그림에 그린다', json.dumps({k: rp[k] for k in ('draw_changed', 'draw2_changed', 'draw_returns_img')}))
        if src == 'hand':
          R.check(rp['blank'] == [None, None] and rp['blank_changed'] == 0, f'[{dev}] hand: 손이 없으면 (None, None)·아무것도 안 그림', str(rp['blank']) + ' ' + str(rp['blank_changed']))
        R.check(rp['thr'] is None, f'[{dev}] {src}: threshold 보다 낮으면 이름 대신 None', str(rp['thr']))
        R.check('keras' in rp['errs'].get('old.keras', '') and rp['errs'].get('/nope/none', '').startswith('FileNotFoundError'),
                f'[{dev}] load: 예전 keras·없는 폴더 → 알아듣는 오류', json.dumps(rp['errs'], ensure_ascii=False))
    # check.html 결과 + score_check.py run/compare
    chk = res.get('check')
    if chk and chk.get('browser') and (chk['source'] == 'image' or cfg['mp']):
      robot_json = os.path.join(tmp, 'robot.json')
      runner = ('import sys, os, types, runpy; repo=sys.argv[1]; pkg=types.ModuleType("openpibo"); pkg.__path__=[os.path.join(repo,"openpibo")]; '
                'sys.modules["openpibo"]=pkg; sys.argv=sys.argv[2:]; runpy.run_path(sys.argv[0], run_name="__main__")')
      sc = os.path.join(repo, 'system', 'score_check.py')
      p1 = subprocess.run([CLS_PY, '-c', runner, repo, sc, 'run', chk['model_dir'], chk['img_dir'], '--out', robot_json],
                          capture_output=True, text=True, timeout=300)
      R.check(p1.returncode == 0 and os.path.isfile(robot_json) and '[robot]' in p1.stdout,
              f'[{dev}] score_check.py run (로봇) → 결과 파일', (p1.stdout + p1.stderr)[-600:])
      bj = os.path.join(tmp, 'browser.json')
      with open(bj, 'w', encoding='utf-8') as f:
        json.dump(chk['browser'], f, ensure_ascii=False)
      p2 = subprocess.run([PY, sc, 'compare', robot_json, bj], capture_output=True, text=True, timeout=120)
      summ = [l for l in p2.stdout.splitlines() if 'vs' in l]
      import re as _re
      bang = [l for l in p2.stdout.splitlines() if '!!' in l]
      rpct = [float(m.group(1)) for l in bang for m in [_re.search(r'robot:\s*\S+\s+([0-9.]+)%', l)] if m]
      cosm = _re.search(r'최저 코사인\s*([0-9.]+)', summ[-1] if summ else '')
      # 같은 그림·같은 계산이면 답이 같아야 한다. 다만 로봇이 60% 아래로 망설인 경계 사진 1장은 판 차이(wasm·파이썬)로 갈릴 수 있다 — 특징 코사인은 0.95 이상
      cmp_ok = p2.returncode == 0   # 모두 같아야(사용자 261216). 다르면 FAIL 로 남긴다
      R.check(cmp_ok, f'[{dev}] score_check.py compare robot.json browser.json(check.html) → 답 모두 같음(끝 코드 0)',
              (summ[-1] if summ else '') + ' ' + p2.stderr[-300:] + ' | ' + ' / '.join(l.strip() for l in p2.stdout.splitlines() if '!!' in l)[:600])
      if chk.get('browser2'):
        import base64
        import numpy as np
        a = {i['file']: i for i in chk['browser']['items']}
        worst, diff_lab, onlyone = 1.0, [], []
        for it in chk['browser2']['items']:
          x = a.get(it['file'])
          if not x:
            continue
          if bool(x.get('found')) != bool(it.get('found')):
            onlyone.append(it['file'])
            continue
          if not it.get('found'):
            continue
          fa = np.frombuffer(base64.b64decode(x['feature']), '<f4')
          fb = np.frombuffer(base64.b64decode(it['feature']), '<f4')
          worst = min(worst, float(fa @ fb / ((np.linalg.norm(fa) * np.linalg.norm(fb)) or 1)))
          if x['label'] != it['label']:
            diff_lab.append(it['file'])
        R.check(worst > 0.99 and not diff_lab and not onlyone,
                f"[{dev}] check.html: 같은 사진은 넣는 순서와 상관없이 같은 결과({chk['source']})",
                f'순서를 거꾸로 하면 최저 코사인 {worst:.3f} · 답이 바뀐 사진 {diff_lab} · 한쪽만 찾음 {onlyone}')
      p3 = subprocess.run([PY, sc, 'compare', robot_json], capture_output=True, text=True)
      R.check(p3.returncode == 2, f'[{dev}] score_check.py compare 파일 하나 → 사용법 오류', str(p3.returncode))
  finally:
    stop(p)
    try:                                          # 화면 시험이 다시 띄운 서버
      os.killpg(int(open(os.path.join(tmp, 'server2.pid')).read()), 15)
    except (OSError, ValueError):
      pass
    if '--keep' in sys.argv:
      print('   (임시 폴더', tmp, ')')
    else:
      shutil.rmtree(tmp, ignore_errors=True)


def main():
  ip = lan_ip()
  root = tempfile.mkdtemp(prefix='func_cls_img_')
  try:
    imgs = make_images(root)
    for s in ('hand', 'face', 'pose'):
      if s not in imgs:
        R.check(None, f'{s}: 시험 그림', '(FUNC_RPS / FUNC_LFW 가 없음)')
    only = [a.split('=', 1)[1].split(',') for a in sys.argv if a.startswith('--only=')]
    if only:
      imgs = {k: v for k, v in imgs.items() if k in only[0]}
    for i, (dev, repo) in enumerate(products(sys.argv[1:])):
      print(f'== {dev} ({repo})', flush=True)
      run(dev, repo, 19430 + i * 2, ip, imgs)
  finally:
    shutil.rmtree(root, ignore_errors=True)
  sys.exit(R.done())


if __name__ == '__main__':
  main()
