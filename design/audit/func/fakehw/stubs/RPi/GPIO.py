"""가짜 GPIO — PiBrain 버튼(BCM 4,17,27,26 = 버튼 1~4). 눌림은 FAKEHW_CTL 의 buttons: [눌린 번호...]"""
from _hw import ctl
BCM = 11; BOARD = 10; IN = 1; OUT = 0; PUD_UP = 22; PUD_DOWN = 21; LOW = 0; HIGH = 1
PINS = [4, 17, 27, 26]
def setwarnings(v): pass
def setmode(m): pass
def setup(*a, **k): pass
def cleanup(*a): pass
def output(*a): pass
def input(pin):
  pressed = ctl('buttons', []) or []
  return LOW if pin in PINS and (PINS.index(pin) + 1) in pressed else HIGH
