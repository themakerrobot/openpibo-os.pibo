"""가짜 장치 기록 — 모든 가짜(파이썬 모듈·가짜 실행 파일)가 FAKEHW_LOG(JSON 한 줄씩)에 남긴다. 검사 스크립트가 읽는다."""
import json, os, threading, time
_lock = threading.Lock()

def summ(v, depth=0):
  try:
    import numpy as np
    if isinstance(v, np.ndarray):
      return {'ndarray': list(v.shape), 'dtype': str(v.dtype)}
    if isinstance(v, np.generic):
      return v.item()
  except Exception:
    pass
  if isinstance(v, (str, int, float, bool)) or v is None:
    return v if not isinstance(v, str) or len(v) < 400 else v[:400] + '…'
  if isinstance(v, (list, tuple)) and depth < 3:
    return [summ(x, depth + 1) for x in list(v)[:40]]
  if isinstance(v, dict) and depth < 3:
    return {str(k): summ(x, depth + 1) for k, x in list(v.items())[:40]}
  return f'<{type(v).__name__}>'

def log(kind, **kw):
  path = os.environ.get('FAKEHW_LOG')
  if not path:
    return
  rec = {'t': round(time.time(), 3), 'k': kind}
  rec.update({k: summ(v) for k, v in kw.items()})
  with _lock:
    with open(path, 'a', encoding='utf-8') as f:
      f.write(json.dumps(rec, ensure_ascii=False) + '\n')

def ctl(key, default=None):
  """검사 스크립트가 바꾸는 값(FAKEHW_CTL, JSON). 읽을 때마다 다시 본다"""
  path = os.environ.get('FAKEHW_CTL')
  if not path:
    return default
  try:
    with open(path, encoding='utf-8') as f:
      return json.load(f).get(key, default)
  except (OSError, ValueError):
    return default

def outdir():
  return os.environ.get('FAKEHW_DIR', '/tmp')
