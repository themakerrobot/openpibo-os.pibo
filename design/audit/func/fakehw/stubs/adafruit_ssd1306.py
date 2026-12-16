import os
from _hw import log, outdir
class SSD1306_I2C:
  def __init__(self, w, h, i2c, **k): self.width, self.height = w, h
  def fill(self, c): log('lcd', op='fill', c=c)
  def image(self, img): img.convert('RGB').save(os.path.join(outdir(), 'lcd.png')); log('lcd', op='image', size=list(img.size))
  def show(self): pass
  def invert(self, v): pass
class SSD1306_SPI(SSD1306_I2C):
  """파이보 OLED(oled.Oled)가 쓰는 SPI 판 — I2C 가짜와 같은 동작(그림을 lcd.png 로)"""
  def __init__(self, w, h, spi, dc, reset, cs, **k): self.width, self.height = w, h
