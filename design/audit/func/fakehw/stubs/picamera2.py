"""가짜 Picamera2 — 실제 openpibo.vision_camera 가 그대로 돈다"""
import numpy as np, cv2
from _hw import log, ctl
from testimg import frame

class Picamera2:
  @staticmethod
  def global_camera_info():
    if ctl('board_cam_missing'):
      return [{'Num': 0, 'Id': '/base/axi/pcie@120000/rp1/i2c@88000/usb', 'Model': 'uvc'}] if ctl('usb') else []
    return [{'Num': 0, 'Id': '/base/soc/i2c0mux/i2c@1/ov5647@36', 'Model': 'ov5647'}]

  def __init__(self, num=0):
    log('picam', op='init', num=num)
    self.started = False
  def create_still_configuration(self, **k): return k
  def configure(self, c): pass
  def set_controls(self, c): pass
  def start(self):
    if ctl('board_cam_fail'):
      raise RuntimeError('Failed to start camera: Input/output error')
    self.started = True; log('picam', op='start')
  def capture_array(self):
    if not self.started:
      raise RuntimeError('capture before start')
    return cv2.cvtColor(frame(1280, 960, 'board'), cv2.COLOR_BGR2RGB)
  def stop(self): self.started = False; log('picam', op='stop')
  def close(self): log('picam', op='close')
