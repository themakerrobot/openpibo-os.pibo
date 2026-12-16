"""실제 openpibo 소스(AST)에서 같은 이름·같은 인자의 가짜 모듈을 만든다.

- 클래스·메서드·모듈 함수의 이름과 인자(기본값 포함)는 리포의 실제 파일에서 읽는다 → 도구가 없는 함수·틀린 인자로 부르면
  'sig' 기록(SIG_MISMATCH)을 남기고 실제처럼 TypeError 를 낸다
- 하는 일은 behave.py 의 함수(이름 '클래스.메서드'). 없으면 None 을 돌려주고 'nobehave' 를 남긴다
- real_methods 에 든 메서드는 실제 소스를 그대로 실행한다(얼굴 정보 파일·Speech.tts 처럼 하드웨어가 없는 부분)
- 실제 클래스에 없는 속성을 도구가 쓰거나 읽으면 'attr' 기록(attr_extra / attr_missing)
"""
import ast, inspect, types, sys
from hwlog import log

PRELUDE = 'import os, sys, json, math, time, threading, subprocess, numbers, importlib\nimport numpy as np\nimport cv2\n'

def _real_globals(tree, modname):
  ns = {'__name__': modname + '__real'}
  exec(PRELUDE, ns)
  for node in tree.body:
    if isinstance(node, (ast.Import, ast.ImportFrom)) and not (isinstance(node, ast.ImportFrom) and node.level):
      try:
        exec(compile(ast.Module([node], []), modname, 'exec'), ns)
      except Exception:
        pass
    elif isinstance(node, (ast.Assign, ast.AnnAssign)):
      try:
        exec(compile(ast.Module([node], []), modname, 'exec'), ns)
      except Exception:
        pass
    elif isinstance(node, ast.FunctionDef) and node.name.startswith('_'):   # 모듈 안쪽 도움 함수(_field 등)
      try:
        exec(compile(ast.Module([node], []), modname, 'exec'), ns)
      except Exception:
        pass
  return ns

def _stub_sig(fn_node, ns):
  n = ast.FunctionDef(name=fn_node.name, args=fn_node.args, body=[ast.Pass()], decorator_list=[], returns=None, type_params=[])
  for a in fn_node.args.args + fn_node.args.kwonlyargs + fn_node.args.posonlyargs:
    a.annotation = None
  for a in (fn_node.args.vararg, fn_node.args.kwarg):
    if a is not None:
      a.annotation = None
  mod = ast.Module([n], [])
  ast.fix_missing_locations(mod)
  loc = dict(ns)
  for d in fn_node.args.defaults + [d for d in fn_node.args.kw_defaults if d is not None]:
    for x in ast.walk(d):
      if isinstance(x, ast.Name) and x.id not in loc:
        loc[x.id] = None
  exec(compile(mod, '<sig>', 'exec'), loc)
  return inspect.signature(loc[fn_node.name])

def _deco(fn_node):
  names = []
  for d in fn_node.decorator_list:
    if isinstance(d, ast.Name):
      names.append(d.id)
    elif isinstance(d, ast.Attribute):
      names.append(d.attr)
  return names

def _real_fn(fn_node, ns, src_lines):
  n = ast.FunctionDef(name=fn_node.name, args=fn_node.args, body=fn_node.body, decorator_list=[], returns=None, type_params=[])
  mod = ast.Module([n], [])
  ast.fix_missing_locations(mod)
  exec(compile(mod, ns['__name__'], 'exec'), ns)
  return ns[fn_node.name]

def build(modname, path, behave, real_methods=(), extra_attrs=None):
  src = open(path, encoding='utf-8').read()
  tree = ast.parse(src)
  ns = _real_globals(tree, modname)
  mod = types.ModuleType(modname)
  mod.__file__ = path
  mod.__fake__ = True
  for k, v in ns.items():                     # 상수(대문자)는 실제 값을 그대로
    if k.isupper() and not k.startswith('_'):
      setattr(mod, k, v)

  def make(qual, node, sig, kind, realfn):
    impl = behave.get(qual)
    if realfn is not None:
      impl = realfn
    def fn(*a, **k):
      try:
        ba = sig.bind(*a, **k)
      except TypeError as e:
        log('sig', fn=qual, err=str(e), args=list(a[1:] if kind == 'method' else a), kwargs=k)
        raise
      ba.apply_defaults()
      shown = {n: v for n, v in ba.arguments.items() if n != 'self'}
      log('call', fn=qual, a=shown)
      if impl is None:
        log('nobehave', fn=qual)
        return None
      if realfn is not None:
        return realfn(*a, **k)
      return impl(**ba.arguments)
    fn.__name__ = node.name
    fn.__qualname__ = qual
    fn.__signature__ = sig
    return fn

  for node in tree.body:
    if isinstance(node, ast.FunctionDef) and not node.name.startswith('_'):
      sig = _stub_sig(node, ns)
      realfn = _real_fn(node, ns, None) if node.name in real_methods else None
      setattr(mod, node.name, make(node.name, node, sig, 'func', realfn))
    elif isinstance(node, ast.ClassDef):
      real_attrs = set()
      body = {}
      for item in node.body:
        if isinstance(item, ast.FunctionDef):
          real_attrs.add(item.name)
        elif isinstance(item, ast.Assign):
          for tg in item.targets:
            if isinstance(tg, ast.Name):
              real_attrs.add(tg.id)
      for x in ast.walk(node):
        if isinstance(x, ast.Attribute) and isinstance(x.value, ast.Name) and x.value.id == 'self' and isinstance(x.ctx, ast.Store):
          real_attrs.add(x.attr)
      real_attrs |= set((extra_attrs or {}).get(node.name, ()))
      for item in node.body:
        if not isinstance(item, ast.FunctionDef):
          continue
        decos = _deco(item)
        qual = f'{node.name}.{item.name}'
        sig = _stub_sig(item, ns)
        realfn = _real_fn(item, ns, None) if qual in real_methods else None
        if 'property' in decos:
          g = make(qual, item, sig, 'method', realfn)
          body[item.name] = property(g)
        elif 'setter' in decos:
          continue
        elif 'staticmethod' in decos:
          body[item.name] = staticmethod(make(qual, item, sig, 'func', realfn))
        elif 'classmethod' in decos:
          body[item.name] = classmethod(make(qual, item, sig, 'method', realfn))
        else:
          body[item.name] = make(qual, item, sig, 'method', realfn)
      cname = node.name
      def __getattr__(self, name, _c=cname, _r=frozenset(real_attrs)):
        if name.startswith('__'):
          raise AttributeError(name)
        log('attr', cls=_c, op='get_missing' if name not in _r else 'get_unset', name=name)
        raise AttributeError(f'{_c} has no attribute {name!r}')
      def __setattr__(self, name, value, _c=cname, _r=frozenset(real_attrs)):
        if name not in _r and not name.startswith('_fk'):
          log('attr', cls=_c, op='set_extra', name=name)
        object.__setattr__(self, name, value)
      body['__getattr__'] = __getattr__
      body['__setattr__'] = __setattr__
      body['__module__'] = modname
      body['_fk_real_attrs'] = frozenset(real_attrs)
      setattr(mod, cname, type(cname, (object,), body))
  return mod
