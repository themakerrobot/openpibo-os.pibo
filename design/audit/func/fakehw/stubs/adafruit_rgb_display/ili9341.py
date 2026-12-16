"""가짜 ILI9341 — image() 가 오면 FAKEHW_DIR/lcd.png 로 저장하고 기록한다(검사가 픽셀을 본다)"""
import os
from _hw import log, outdir
class ILI9341:
  def __init__(self, spi, **k): self.k = k; log('lcd', op='init')
  def write(self, cmd, data=None): log('lcd', op='cmd', cmd=cmd)
  def fill(self, c): log('lcd', op='fill', c=c)
  def image(self, img):
    p = os.path.join(outdir(), 'lcd.png')
    img.convert('RGB').save(p + '.tmp.png'); os.replace(p + '.tmp.png', p)
    log('lcd', op='image', size=list(img.size))
