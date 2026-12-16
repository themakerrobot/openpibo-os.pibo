# 기능 검사용 가짜 picamera2 — 진짜 openpibo.vision_camera 가 그대로 돌게. 그림은 $FAKE_FRAME(없으면 회색 바탕 + 색 네모)
import os
import numpy as np
class Picamera2:
  def __init__(self, n=0):
    self.n = n
  @staticmethod
  def global_camera_info():
    return [{'Num': 0, 'Id': '/base/soc/i2c0mux/i2c@1/ov5647@36', 'Model': 'ov5647'}]
  def create_still_configuration(self, **k): return k
  def configure(self, c): pass
  def set_controls(self, c): pass
  def start(self): pass
  def stop(self): pass
  def close(self): pass
  def capture_array(self):
    f = os.environ.get('FAKE_FRAME')
    if f and os.path.exists(f):
      import cv2
      return cv2.resize(cv2.imread(f), (1280, 960))
    a = np.full((960, 1280, 3), 120, np.uint8); a[300:600, 400:800] = (0, 0, 255)
    return a
