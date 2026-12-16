"""리포의 진짜 openpibo 소스(AST)에서 같은 이름·같은 인자의 가짜 openpibo 를 만든다.
   python build.py <리포> <out 폴더>   → <out>/openpibo/... (+ _fake.py 의 기록·검사·돌려줄 값)
가짜는 하드웨어를 건드리지 않고 부른 것을 $FAKE_LOG(JSON 줄)에 남긴다. 인자 모양이 다르면 파이썬이 TypeError 를 낸다(= 진짜와 어긋남)."""
import ast, os, sys, shutil

HERE = os.path.dirname(os.path.abspath(__file__))

def lit(node):
  try:
    ast.literal_eval(node); return True
  except Exception:
    return False

def stub_args(args):
  a = ast.parse('def f(' + ast.unparse(args) + '): pass').body[0].args
  for lst in (a.defaults, a.kw_defaults):
    for i, d in enumerate(lst):
      if d is not None and not lit(d):
        lst[i] = ast.Call(ast.Name('_D', ast.Load()), [ast.Constant(ast.unparse(d))], [])
  for x in a.args + a.kwonlyargs + a.posonlyargs:
    x.annotation = None
  if a.vararg: a.vararg.annotation = None
  if a.kwarg: a.kwarg.annotation = None
  return ast.unparse(a)

def init_attrs(fn, consts={}):
  out = {}
  for n in ast.walk(fn):
    if isinstance(n, ast.Assign):
      for t in n.targets:
        if isinstance(t, ast.Attribute) and isinstance(t.value, ast.Name) and t.value.id == 'self':
          v = n.value
          if isinstance(v, ast.Name) and v.id in consts: out[t.attr] = consts[v.id]
          elif isinstance(v, ast.Attribute) and isinstance(v.value, ast.Name) and v.attr in consts: out[t.attr] = consts[v.attr]
          else: out[t.attr] = ast.unparse(v) if lit(v) else None
  return out

def build_module(src, modname):
  tree = ast.parse(open(src).read())
  consts = {}
  for n in ast.walk(tree):
    if isinstance(n, ast.Assign) and len(n.targets) == 1 and isinstance(n.targets[0], ast.Name) and lit(n.value):
      consts[n.targets[0].id] = ast.unparse(n.value)
  L = ['# 자동 생성 — 진짜 소스: ' + src, 'from openpibo._fake import _call, _D, _Magic, _init', '']
  for n in tree.body:
    if isinstance(n, (ast.Assign,)) and all(isinstance(t, ast.Name) for t in n.targets) and lit(n.value):
      L.append(ast.unparse(n))
    elif isinstance(n, ast.FunctionDef) and not n.name.startswith('__'):
      L.append(f'def {n.name}({stub_args(n.args)}):\n  return _call({modname + "." + n.name!r}, locals())')
    elif isinstance(n, ast.ClassDef):
      L.append(f'class {n.name}:')
      body = []
      for m in n.body:
        if isinstance(m, ast.Assign) and all(isinstance(t, ast.Name) for t in m.targets):
          v = ast.unparse(m.value) if lit(m.value) else '_Magic()'
          body.append(f'  {" = ".join(t.id for t in m.targets)} = {v}')
        elif isinstance(m, ast.FunctionDef):
          decs = [ast.unparse(d) for d in m.decorator_list]
          name = f'{modname}.{n.name}.{m.name}'
          for d in decs:
            if d in ('property', 'staticmethod', 'classmethod'):
              body.append(f'  @{d}')
          if m.name == '__init__':
            attrs = init_attrs(m, consts)
            body.append(f'  def __init__({stub_args(m.args)}):')
            body.append(f'    _a = dict(locals()); _a.pop("self", None)')
            body.append(f'    _init(self, {attrs!r}); _call({name!r}, _a)')
          else:
            body.append(f'  def {m.name}({stub_args(m.args)}):')
            body.append(f'    _a = dict(locals()); _a.pop("self", None)')
            body.append(f'    return _call({name!r}, _a, self if "self" in locals() else None)')
      if not body: body.append('  pass')
      L += body
    L.append('')
  return '\n'.join(L) + '\n'

REAL = ('audio', 'motion', 'oled', 'utils', 'vision_camera', 'device', 'pibo_graphics')
REAL_TPL = '''# 자동 생성 — 진짜 openpibo.{m} 를 hwstub 위에서 돌리고 부른 것만 기록한다
import inspect as _i
from openpibo._fake import _realmod, _wrapclass, _wrapfn
_R = _realmod({m!r})
for _n, _v in list(vars(_R).items()):
  if _n.startswith('__'): continue
  if _i.isclass(_v) and _v.__module__ == _R.__name__: globals()[_n] = _wrapclass(_v, {m!r} + '.' + _n)
  elif _i.isfunction(_v) and _v.__module__ == _R.__name__: globals()[_n] = _wrapfn(_v, {m!r} + '.' + _n)
  else: globals()[_n] = _v
'''

def build(repo, out):
  src = os.path.join(repo, 'openpibo')
  dst = os.path.join(out, 'openpibo')
  shutil.rmtree(dst, ignore_errors=True); os.makedirs(dst)
  shutil.copy(os.path.join(HERE, '_fake.py'), os.path.join(dst, '_fake.py'))
  open(os.path.join(dst, '__init__.py'), 'w').write("datapath = '/home/pi/openpibo-files'\nrobotId = ''\neye = '0,0,0,0,0,0'\n__version__ = 'fake'\n")
  for f in sorted(os.listdir(src)):
    if f.endswith('.py') and f != '__init__.py':
      m = f[:-3]
      open(os.path.join(dst, f), 'w').write(REAL_TPL.format(m=m) if m in REAL else build_module(os.path.join(src, f), m))
  os.makedirs(os.path.join(dst, 'modules'), exist_ok=True)
  open(os.path.join(dst, 'modules', '__init__.py'), 'w').write('')
  return dst

if __name__ == '__main__':
  print(build(sys.argv[1], sys.argv[2]))
