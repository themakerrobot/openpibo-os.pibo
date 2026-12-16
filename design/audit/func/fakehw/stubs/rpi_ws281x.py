"""가짜 NeoPixel — show() 때 색을 기록한다"""
from _hw import log
def Color(red, green, blue, white=0):
  return (white << 24) | (red << 16) | (green << 8) | blue
class PixelStrip:
  def __init__(self, num, pin, *a, **k): self.px = [0] * num
  def begin(self): pass
  def setPixelColor(self, n, color): self.px[n] = color
  def show(self):
    c = self.px[0]
    log('led', rgb=[(c >> 16) & 255, (c >> 8) & 255, c & 255])
