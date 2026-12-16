# 기능 검사용 openpibo_models — 받아 둔 openpibo-models 0.4.9 휠의 models 폴더($FAKE_MODELS)를 가리킨다
import os
MODELS = os.environ.get('FAKE_MODELS', '/tmp/func_cache/openpibo_models/models')
def filepath(name):
  return os.path.join(MODELS, name)
