#!/usr/bin/env python3
"""가짜 실행 파일 하나로 여럿을 흉내 낸다(servo · amixer · play · arecord · sox · espeak · sudo · pkill).
argv 를 FAKEHW_LOG 에 남기고, 파일을 만들어야 하는 명령(arecord · sox · espeak)은 작은 wav 를 쓴다."""
import json, os, sys, time, wave, struct
name = os.path.basename(sys.argv[0])
args = sys.argv[1:]
log = os.environ.get('FAKEHW_LOG')
if log:
  with open(log, 'a', encoding='utf-8') as f:
    f.write(json.dumps({'t': round(time.time(), 3), 'k': 'bin', 'bin': name, 'argv': args}, ensure_ascii=False) + '\n')

def ctl(key, default=None):
  try:
    with open(os.environ['FAKEHW_CTL'], encoding='utf-8') as f:
      return json.load(f).get(key, default)
  except Exception:
    return default

def write_wav(path, sec=0.2, level=100):
  with wave.open(path, 'wb') as w:
    w.setnchannels(1); w.setsampwidth(2); w.setframerate(16000)
    w.writeframes(struct.pack('<h', level) * int(16000 * sec))

KILL = os.path.join(os.environ.get('FAKEHW_DIR', '/tmp'), 'play_kill')
if name in ('sudo', 'pkill'):            # sudo pkill play → 가짜 play 들에게 멈추라고 알린다(진짜 pkill 은 안 부른다)
  a = args if name == 'sudo' else ['pkill'] + args
  if a[:1] == ['pkill'] and a[-1:] == ['play']:
    with open(KILL, 'w') as f:
      f.write(str(time.time()))
  sys.exit(0)
if name == 'vcgencmd':
  print('total_mem=2048'); sys.exit(0)
if name == 'arecord':
  if ctl('mic_missing'):
    sys.exit(1)
  d = args[args.index('-d') + 1] if '-d' in args else '1'
  time.sleep(min(float(d), 30) * float(ctl('rec_speed', 0.05)))
  if args[args.index('-t') + 1] == 'raw':        # 마이크가 있나 듣기 — mic_silent 면 마이크 없는 보드처럼 전부 0
    sys.stdout.buffer.write((b'\0' * 8 if ctl('mic_silent') else struct.pack('<ii', 0, -790000000)) * 16000)
    sys.exit(0)
  write_wav(args[-1], level=0 if ctl('mic_silent') else 100)
  sys.exit(0)
if name == 'sox':
  if '-n' in args:                       # 채널 RMS 재기
    sys.stderr.write('RMS     amplitude:     0.050000\n'); sys.exit(0)
  # sox [-q] in -c 1 -b 16 out ...
  rest = [a for a in args if a != '-q']
  write_wav(rest[rest.index('-b') + 2] if '-b' in rest else rest[1])
  sys.exit(0)
if name == 'espeak':
  if ctl('espeak_fail'):
    sys.stderr.write('espeak: fake failure\n'); sys.exit(1)
  if '-w' in args:
    write_wav(args[args.index('-w') + 1])
  sys.exit(0)
if name == 'play':
  t0 = time.time(); dur = float(ctl('play_sec', 0.05)); killed = False
  while time.time() - t0 < dur:
    try:
      if float(open(KILL).read()) >= t0:
        killed = True; break
    except (OSError, ValueError):
      pass
    time.sleep(0.02)
  if killed:
    if log:
      with open(log, 'a', encoding='utf-8') as f:
        f.write(json.dumps({'t': round(time.time(), 3), 'k': 'bin_end', 'bin': name, 'argv': args, 'killed': True}, ensure_ascii=False) + '\n')
    sys.exit(143)
  if log:
    with open(log, 'a', encoding='utf-8') as f:
      f.write(json.dumps({'t': round(time.time(), 3), 'k': 'bin_end', 'bin': name, 'argv': args}, ensure_ascii=False) + '\n')
sys.exit(0)
