"""가짜 soundfile — wav(16비트)는 실제로 읽는다(도구 [음성] 파형 확인, 261222). 쓰기는 예전처럼 오류"""


def read(path, dtype='float32', always_2d=False, **k):
  import wave
  import numpy as np
  try:
    with open(path, 'rb') as f, wave.open(f, 'rb') as w:
      ch, sr = w.getnchannels(), w.getframerate()
      x = np.frombuffer(w.readframes(w.getnframes()), dtype='<i2').astype(dtype) / 32768
  except Exception as ex:
    raise RuntimeError(f'fake soundfile: {ex}')
  return (x.reshape(-1, ch) if always_2d or ch > 1 else x), sr


def write(*a, **k):
  raise RuntimeError('fake soundfile')
