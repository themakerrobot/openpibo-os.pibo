"""가짜 openpibo_models — 리포 openpibo/ 의 openpibo_models-*.whl(있으면)이나 FAKEHW_MODELS 폴더에서 파일을 꺼내 준다"""
import os, glob, zipfile, json, tempfile
from _hw import log

CACHE = os.path.join(tempfile.gettempdir(), 'fakehw_models')

def _src():
  d = os.environ.get('FAKEHW_MODELS')
  if d and os.path.isdir(d):
    return ('dir', d)
  for r in (os.environ.get('FAKEHW_REPO', ''), os.environ.get('FAKEHW_PIBO', '')):
    for w in sorted(glob.glob(os.path.join(r, 'openpibo', 'openpibo_models-*.whl'))):
      return ('whl', w)
  return (None, None)

def filepath(name):
  if os.environ.get('FAKEHW_INIT_FAIL') and name == 'motion_db.json':
    return '/nonexistent/motion_db.json'      # 로봇 준비 실패 흉내(Motion() 이 FileNotFoundError)
  out = os.path.join(CACHE, name)
  if os.path.exists(out):
    return out
  os.makedirs(CACHE, exist_ok=True)
  kind, src = _src()
  try:
    if kind == 'dir' and os.path.exists(os.path.join(src, name)):
      return os.path.join(src, name)
    if kind == 'whl':
      with zipfile.ZipFile(src) as z:
        data = z.read('openpibo_models/models/' + name)
      tmp = out + '.tmp%d' % os.getpid()
      with open(tmp, 'wb') as f:
        f.write(data)
      os.replace(tmp, out)
      return out
  except KeyError:
    pass
  # 모델 파일이 없을 때: 글꼴은 아무 TTF, 동작 DB 는 작은 가짜
  if name.endswith(('.ttf', '.otf')):
    for f in glob.glob('/usr/share/fonts/**/*.ttf', recursive=True):
      return f
  if name == 'motion_db.json':
    db = {n: {'init_def': 1, 'init': [0, 0, -70, -25, 0, 0, 0, 0, 70, 25], 'pos': [{'d': [999] * 10, 'seq': 500}]} for n in
          ['stop', 'left', 'left_half', 'right', 'right_half', 'forward1', 'backward1', 'step1', 'cheer1', 'cheer2', 'wave1', 'think1',
           'wake_up3', 'yes_h', 'no_h', 'head_h', 'spin_h', 'clapping1', 'handshaking', 'greeting', 'hand1', 'foot1', 'speak1',
           'speak2', 'welcome', 'dance1', 'dance2', 'dance3', 'dance4', 'dance5']}
    with open(out, 'w') as f:
      json.dump(db, f)
    log('models', note='synthetic motion_db (no wheel found)')
    return out
  return out
