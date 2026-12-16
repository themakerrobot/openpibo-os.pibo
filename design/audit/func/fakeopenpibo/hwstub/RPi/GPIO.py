# 가짜 RPi.GPIO — 버튼은 늘 눌린 것(LOW)으로 읽힌다
BCM = 11; BOARD = 10; IN = 1; OUT = 0; LOW = 0; HIGH = 1; PUD_UP = 22; PUD_DOWN = 21
def setmode(*a): pass
def setwarnings(*a): pass
def setup(*a, **k): pass
def input(pin): return LOW
def output(*a): pass
def cleanup(*a): pass
