"""가짜 ST7735 — oled.py 가 맨 위에서 불러오기만 한다(파이보 OLED 는 SSD1306). ILI9341 가짜와 같은 동작"""
from adafruit_rgb_display.ili9341 import ILI9341 as _Base
class ST7735R(_Base):
  pass
class ST7735S(_Base):
  pass
class ST7735(_Base):
  pass
