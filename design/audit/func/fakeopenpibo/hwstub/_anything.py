# 무엇이든 받아 주는 가짜 하드웨어 객체(board·busio·digitalio·adafruit_*). 진짜 openpibo.oled 를 하드웨어 없이 돌리려고
class Anything:
  def __init__(self, *a, **k): pass
  def __call__(self, *a, **k): return Anything()
  def __getattr__(self, n):
    if n.startswith('__'): raise AttributeError(n)
    return Anything()
  def __setattr__(self, n, v): object.__setattr__(self, n, v)
  def __iter__(self): return iter(())
  def __bool__(self): return True
  def __int__(self): return 0
  def __index__(self): return 0
def module_getattr(n):
  if n.startswith('__'): raise AttributeError(n)
  return Anything()
