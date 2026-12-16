import os, json
def Color(r, g, b, w=0): return (r << 16) | (g << 8) | b
class PixelStrip:
  def __init__(self, num, *a, **k): self.n = num; self.px = [0] * num
  def begin(self): pass
  def numPixels(self): return self.n
  def setPixelColor(self, i, c): self.px[i] = c
  def setBrightness(self, b): pass
  def show(self):
    f = os.environ.get('FAKE_LOG')
    if f: open(f, 'a').write(json.dumps({'f': 'hw.neopixel.show', 'a': {'px': self.px}}) + '\n')
