"""가짜 카메라 그림 — 색 칸·글자가 있는 640x480(BGR). 보드 카메라는 1280x960 RGB 로 준다(Picamera2 처럼)"""
import numpy as np, cv2
from _hw import ctl

def frame(w=640, h=480, tag=''):
  img = np.zeros((h, w, 3), np.uint8)
  img[:] = (40, 90, 160)
  cv2.rectangle(img, (w // 3, h // 4), (2 * w // 3, 3 * h // 4), (180, 200, 230), -1)
  cv2.circle(img, (w // 2, h // 2), min(w, h) // 8, (30, 30, 200), -1)
  cv2.putText(img, f'FAKE {tag}', (10, h - 20), cv2.FONT_HERSHEY_SIMPLEX, 1.2, (255, 255, 255), 2)
  return img
