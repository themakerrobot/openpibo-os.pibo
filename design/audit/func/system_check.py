"""부팅·이미지 스크립트 검사(261222) — AP 자동 전환 · 핫스팟 · 로봇 화면 IP · USB 업데이트 · 이름 짓기 · 국가 설정 · MCU 통신(파이보) · 로봇 말 미리 만들기.

  $PY design/audit/func/system_check.py ../openpibo-os.pibrain

스크립트는 `unshare -m` 안에서만 돌린다: /home · /etc(복사본) · /media · /boot · /proc/cpuinfo 를 임시 것으로 덮고, 시스템 명령은
기록만 하는 가짜로 바꾼다 — 이 컴퓨터는 건드리지 않는다. 결과 F-SYS-<n>(파이보) · F-BSYS-<n>(piBrain)
"""
import os, sys, json, shutil, subprocess, tempfile, zipfile, importlib.util, threading, io, contextlib
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from ftools_lib import ck, finish, PIBO, HERE, PY
BRAIN = os.path.abspath(sys.argv[1]) if len(sys.argv) > 1 else None

FAKE = r'''#!/bin/bash
n=$(basename "$0"); echo "$n $*" >> "$SYS_LOG"
case "$n" in
  sudo) case "$1" in sed|chmod|find) exec "$@";; rm) exec "$@";; bash) exec "$@";; tee) cat >/dev/null; exit 0;; systemctl|iptables|iw|hostnamectl|servo|shutdown|nmcli|timedatectl|raspi-config) exec "$@";; esac; exit 0;;
  hostname) echo "${SYS_HOST:-raspberrypi}";;
  nmcli) case "$*" in *"$SYS_FAIL"*) [ -n "$SYS_FAIL" ] && exit 4;; esac;;
  systemctl) case "$*" in *"$SYS_FAIL"*) [ -n "$SYS_FAIL" ] && exit 5;; esac;;
  ifconfig) [ "$1" = ap0 ] && [ -n "$SYS_AP" ] && echo "        inet $SYS_AP  netmask 255.255.255.0";;
  mv) [ -n "$SYS_RO" ] && exit 1; exec /bin/mv "$@";;
esac
exit 0
'''
NAMES = 'sudo hostname hostnamectl nmcli systemctl ifconfig iw iptables shutdown servo timedatectl raspi-config sync sleep mv'.split()
CPU = 'processor : 0\nSerial\t\t: 10000000cd488e95\nModel : Raspberry Pi 4\n'


class Box:
  """임시 시스템 하나"""
  def __init__(self, repo):
    self.repo, self.d = repo, tempfile.mkdtemp(prefix='fsys_')
    j = self.j = lambda *a: os.path.join(self.d, *a)
    for x in ('home/pi/.pyenv/bin', 'media/usb', 'boot/firmware', 'bin'):
      os.makedirs(j(x))
    subprocess.run(['cp', '-a', '/etc', j('etc')], stderr=subprocess.DEVNULL)
    os.makedirs(j('etc/dnsmasq.d'), exist_ok=True); os.makedirs(j('etc/modprobe.d'), exist_ok=True)
    os.makedirs(j('etc/NetworkManager/system-connections'), exist_ok=True)
    os.makedirs(j('home/pi/openpibo-os'))
    shutil.copytree(os.path.join(repo, 'system'), j('home/pi/openpibo-os/system'))
    open(j('home/pi/.OS_VERSION'), 'w').write('piBo_TEST_v1\n')
    open(j('cpuinfo'), 'w').write(CPU); self.log = j('log'); open(self.log, 'w').close()
    for n in NAMES + ['../home/pi/.pyenv/bin/python3']:
      open(j('bin', n), 'w').write(FAKE); os.chmod(j('bin', n), 0o755)

  def sh(self, cmd, **env):
    binds = ' && '.join(f'mount --rbind {self.d}/{a} {b}' for a, b in (('etc', '/etc'), ('media', '/media'), ('boot', '/boot'), ('cpuinfo', '/proc/cpuinfo'), ('home', '/home')))
    open(self.log, 'w').close()
    # 덮기가 하나라도 안 되면 스크립트를 돌리지 않는다(&&)
    r = subprocess.run(['unshare', '-m', '--propagation', 'private', 'sh', '-c', f'{binds} && test -f /home/pi/.OS_VERSION && {cmd}'], capture_output=True, text=True, timeout=60,
                       env=dict(os.environ, PATH=self.j('bin') + ':' + os.environ['PATH'], SYS_LOG=self.log, **env))
    self.calls = open(self.log).read().splitlines()
    return r

  def close(self):
    shutil.rmtree(self.d, ignore_errors=True)


def netwatch(P, repo):
  spec = importlib.util.spec_from_file_location('nw' + P[2], os.path.join(repo, 'system/netwatch.py'))
  nw = importlib.util.module_from_spec(spec); spec.loader.exec_module(nw)
  def run(steps, ssid='pibo', seen=('pibo',), hidden=False, ap_ok=(True,) * 9):
    calls, oks = [], list(ap_ok)
    w = nw.NetWatch({'saved_ssid': lambda: ssid, 'visible_ssids': lambda f=False: None if seen is None else set(seen), 'saved_hidden': lambda: hidden,
                     'hotspot': lambda c: (calls.append(c), oks.pop(0) if c == 'start' else True)[1]})
    with contextlib.redirect_stdout(io.StringIO()):
      return [w.wifi_failed() if s == 'fail' else w.step(s) for s in steps], calls
  N, Y = False, True
  T = [
    ('공유기가 없으면 바로 AP', run([N], seen=('other',)), (['ap_on_absent'], ['start'])),
    ('보이는데 IP 가 늦으면 90초', run([N] * 9), (['wait'] * 8 + ['ap_on_timeout'], ['start'])),
    ('80초에 IP 를 받으면 AP 안 켬 · 다시 셈', run([N] * 8 + [Y] + [N] * 2), (['wait'] * 8 + ['ok'] + ['wait'] * 2, [])),
    ('AP 는 스스로 안 끔(1시간)', run([N] * 361, seen=()), (['ap_on_absent'] + ['ap'] * 360, ['start'])),
    ('AP 에서 IP 를 받으면 끔', run([N, N, Y, Y], seen=()), (['ap_on_absent', 'ap', 'ap_off', 'ok'], ['start', 'stop'])),
    ('AP 켜기 실패 → 다음 점검에 다시', run([N, N, N, N], seen=(), ap_ok=(False, False, True)), (['ap_fail', 'ap_fail', 'ap_on_retry', 'ap'], ['start'] * 3)),
    ('스캔 실패는 모름 → 90초', run([N] * 9, seen=None), (['wait'] * 8 + ['ap_on_timeout'], ['start'])),
    ('숨긴 SSID 도 90초', run([N] * 2, seen=(), hidden=True), (['wait'] * 2, [])),
    ('저장된 WiFi 가 없으면 바로 AP', run([N], ssid=''), (['ap_on_absent'], ['start'])),
    ('AP 에서 WiFi 저장 실패 → AP 다시', run([N, 'fail', N, N], seen=()), (['ap_on_absent', None, 'ap_on_retry', 'ap'], ['start'] * 2)),
  ]
  for i, (name, got, want) in enumerate(T, 1):
    ck(f'{P}-NW{i}', got == want, name if got == want else f'{name} — 나온 것 {got} · 바란 것 {want}')
  ck(f'{P}-NW11', nw.unescape(r'School\:Net\\1') == r'School:Net\1', 'nmcli 이스케이프 풀기')


def hotspot(P, repo):
  b = Box(repo)
  try:
    sc = b.j('etc/NetworkManager/system-connections')
    for n in ('pibo-wifi.nmconnection', 'old.nmconnection'):
      open(os.path.join(sc, n), 'w').close()
    r = b.sh('/home/pi/openpibo-os/system/hotspot.sh start'); c = '\n'.join(b.calls)
    conf = b.j('etc/dnsmasq.d/pibo-ap.conf')
    ok = r.returncode == 0 and 'ssid pibo-cd488e95' in c and 'ipv4.addresses 192.168.34.1/24' in c and 'nmcli connection up pibo-ap' in c \
      and sorted(x for x in os.listdir(sc) if x in ('pibo-wifi.nmconnection', 'old.nmconnection')) == ['pibo-wifi.nmconnection'] and '192.168.34.10,192.168.34.50' in (open(conf).read() if os.path.exists(conf) else '')
    ch = c.split('802-11-wireless.channel ')[-1].split()[0]
    ck(f'{P}-AP1', ok and ch in ('1', '6', '11'), f'AP 켜기 — pibo-cd488e95 · 192.168.34.1 · 채널 {ch} · 학교 WiFi 정보는 남김' if ok else (r.stderr + r.stdout)[-300:] + c[-400:])
    r = b.sh('/home/pi/openpibo-os/system/hotspot.sh stop')
    ck(f'{P}-AP2', r.returncode == 0 and 'nmcli connection delete pibo-ap' in '\n'.join(b.calls) and not os.path.exists(conf), 'AP 끄기 — 연결·DHCP 설정 지움')
    r = b.sh('/home/pi/openpibo-os/system/hotspot.sh start', SYS_FAIL='connection up pibo-ap')
    r2 = b.sh('/home/pi/openpibo-os/system/hotspot.sh start', SYS_FAIL='restart dnsmasq')
    ck(f'{P}-AP3', r.returncode and r2.returncode, f'AP 연결·DHCP 가 실패하면 실패로 끝남({r.returncode}·{r2.returncode}) → netwatch 가 다시 켬')
  finally:
    b.close()


def init(P, repo):
  def usb(b, data=None, raw=None):
    z = b.j('media/usb/update.zip')
    if raw is not None:
      open(z, 'wb').write(raw)
    else:
      with zipfile.ZipFile(z, 'w') as f:
        for k, v in data.items():
          f.writestr(k, v)
  I = '/bin/sh /home/pi/openpibo-os/system/init'
  for i, (name, data, raw, env, want) in enumerate([
      ('USB 업데이트 성공', {'_update': 'echo hi > /home/pi/marker\n'}, None, {}, dict(marker=1, done=1, exit='== exit 0', msg='done', reboot=1)),
      ('_update 가 실패(3)', {'_update': 'exit 3\n'}, None, {}, dict(marker=0, done=1, exit='== exit 3', msg='failed (3)', reboot=1)),
      ('깨진 zip', None, b'not a zip', {}, dict(marker=0, done=1, exit='== exit 1', msg='failed (1)', reboot=1)),
      ('_update 없는 zip — 예전 것을 다시 돌리지 않음', {'a.txt': 'x'}, None, {}, dict(marker=0, done=1, exit='== exit 1', msg='failed (1)', reboot=1)),
      ('읽기 전용 USB → 재부팅 없이 보통 부팅', {'_update': 'echo hi > /home/pi/marker\n'}, None, {'SYS_RO': '1', 'SYS_HOST': 'cd488e95'}, dict(marker=1, done=0, exit='== exit 0', msg='', reboot=0))], 1):
    b = Box(repo)
    try:
      open(b.j('home/pi/_update'), 'w').write('echo old > /home/pi/marker_old\n')
      usb(b, data, raw)
      r = b.sh(I, **env); c = b.calls
      log = open(b.j('media/usb/update.log')).read()
      got = dict(marker=int(os.path.exists(b.j('home/pi/marker'))), done=int(os.path.exists(b.j('media/usb/update.done'))), exit=want['exit'] if want['exit'] in log else log[-200:],
                 msg=want['msg'] if any('msg_disp.py' in x and want['msg'] in x for x in c) else str(c), reboot=int(any(x.startswith('shutdown -r') for x in c)))
      ok = got == want and not os.path.exists(b.j('home/pi/marker_old')) and r.returncode == 0
      if not want['reboot']:
        ok = ok and 'systemctl start booting.service' in c and 'systemctl start ide.service' in c
      ck(f'{P}-USB{i}', ok, name if ok else f'{name} — {got} · 끝 코드 {r.returncode} {r.stderr[-200:]}')
    finally:
      b.close()
  b = Box(repo)
  try:
    r = b.sh(I, SYS_HOST='raspberrypi'); c = b.calls
    ck(f'{P}-BOOT1', 'hostnamectl set-hostname --static cd488e95' in c and 'shutdown -r now' in c and '127.0.0.1 cd488e95' in open(b.j('etc/hosts')).read(), '처음 부팅 — 이름을 시리얼 끝 8자리로 바꾸고 재부팅')
    r = b.sh(I, SYS_HOST='cd488e95'); c = b.calls
    dirs = [d for d in ('code', 'myimage', 'myaudio', 'mymodel') if os.path.isdir(b.j('home/pi', d))]
    ck(f'{P}-BOOT2', r.returncode == 0 and len(dirs) == 4 and 'shutdown -r now' not in c and [x for x in c if x.startswith(('servo', 'systemctl', 'iw'))] ==
       ['servo init', 'systemctl start booting.service', 'systemctl start ide.service', 'iw wlan0 set power_save off'], f'다음 부팅 — 폴더 4개 · 서비스 둘 · 절전 끔 (재부팅 안 함)')
    open(b.j('bin/servo'), 'w').write('#!/bin/sh\nexit 1\n'); r = b.sh(I, SYS_HOST='cd488e95')
    ck(f'{P}-BOOT3', r.returncode == 0 and [x for x in b.calls if x.startswith('systemctl start')] == ['systemctl start booting.service', 'systemctl start ide.service'], '모터 초기화가 실패해도 서비스 둘은 뜬다')
  finally:
    b.close()


def country(P, repo):
  for i, (args, tz, reg, cmd) in enumerate([('KR', 'Asia/Seoul', 'KR', 'console=tty1 root=x rootwait'), ('PH --regdom=KR', 'Asia/Manila', 'KR', 'console=tty1 cfg80211.ieee80211_regdom=PHPH rootwait'),
                                            ('my', 'Asia/Kuala_Lumpur', 'MY', 'console=tty1 cfg80211.ieee80211_regdom=GB'),
                                            ('PH --regdom=KR', 'Asia/Manila', 'KR', 'cfg80211.ieee80211_regdom=GB console=tty1 cfg80211.ieee80211_regdom=PH rootwait')], 1):
    b = Box(repo)
    try:
      f = b.j('boot/firmware/cmdline.txt'); open(f, 'w').write(cmd + '\n'); m = b.j('etc/modprobe.d/brcmfmac.conf'); open(m, 'w').write('options brcmfmac country=US\n')
      os.chmod(b.j('home/pi/openpibo-os/system/booting.py'), 0o644)
      r = [b.sh(f'bash /home/pi/openpibo-os/system/setup_country.sh {args}') for _ in range(2)][-1]     # 두 번 돌려도 같아야 한다
      t = open(f).read()
      ok = r.returncode == 0 and t.count('ieee80211_regdom') == 1 and t.count('\n') == 1 and 'console=tty1' in t.split() \
        and [x for x in t.split() if 'regdom' in x] == [f'cfg80211.ieee80211_regdom={reg}'] and f'timedatectl set-timezone {tz}' in b.calls and f'raspi-config nonint do_wifi_country {reg}' in b.calls and not os.path.exists(m) \
        and os.access(b.j('home/pi/openpibo-os/system/booting.py'), os.X_OK)
      ck(f'{P}-CC{i}', ok, f'setup_country.sh {args} → {tz} · regdom {reg} · cmdline 한 줄에 한 번(두 번 돌려도, 처음 줄 {cmd!r})' if ok else f'{args} {t!r} {b.calls} {r.stderr[-200:]}')
    finally:
      b.close()
  b = Box(repo)
  try:
    f = b.j('boot/firmware/cmdline.txt'); open(f, 'w').write('console=tty1\n')
    rc = [b.sh(f'bash /home/pi/openpibo-os/system/setup_country.sh {a}').returncode for a in ('', 'JP', 'KR PH', 'PH --regdom=KOR', 'KR --foo')]
    ck(f'{P}-CC5', all(rc) and open(f).read() == 'console=tty1\n', f'등록 안 된 나라·틀린 인자는 멈추고 아무것도 안 바꿈 {rc}')
  finally:
    b.close()


NETDISP = r'''
import sys, os, json
sys.path[:0] = [os.environ['STUBS'], os.path.dirname(os.environ['STUBS']), os.environ['REPO'], '/home/pi/openpibo-os/system']
import openpibo.oled as O
C = O.OledByPiBrain if os.environ['BR'] == '1' else O.Oled
rows, d0 = [], C.draw_text
def draw(self, p, text, *a, **k):
  f = next((v for v in vars(self).values() if hasattr(v, 'getlength')), None)
  rows.append([text, p[0], f.getlength(text) if f else None]); return d0(self, p, text, *a, **k)
C.draw_text = draw
import network_disp
r = network_disp.run()
print('OUT' + json.dumps([r[0], str(r[1]), rows]))
'''


def netdisp(P, repo, br):
  W = 240 if br else 128
  sid = 'cd488e95'; font = '/tmp/func_cache/openpibo_models/models'
  for i, (name, wlan, eth, ssid, ap, want) in enumerate([
      ('WiFi', '192.168.100.200', '', 'pibo', '', ['192.168.100.200', 'pibo']), ('유선이 먼저', '192.168.0.9', '10.0.0.7', 'pibo', '', ['10.0.0.7']),
      ('AP 모드 — 붙을 이름·주소', '', '', 'pibo', '192.168.34.1', ['192.168.34.1', 'pibo-' + sid]), ('쉼표·% 든 SSID', '10.0.0.8', '', 'Kim%2Cs 5%25', '', ['Kim,s 5%']), ('아무 연결도 없음', '', '', '', '', [])], 1):
    b = Box(repo)
    try:
      p = b.j('home/pi/openpibo-os/system/system.sh')
      open(p, 'w').write(f"#!/bin/sh\necho '10000000{sid},piBo_T,1,40,1,1,{wlan},{eth},{ssid},x,,wpa-psk'\n"); os.chmod(p, 0o755)
      open(b.j('home/pi/t.py'), 'w').write(NETDISP)
      # /home 을 덮으므로 리포는 임시 폴더로 옮겨 둔 사본(openpibo)을 쓴다
      shutil.copytree(os.path.join(repo, 'openpibo'), b.j('home/pi/repo/openpibo')); shutil.copytree(os.path.join(HERE, 'fakehw'), b.j('home/pi/fakehw'))
      py = shutil.which(PY) or PY
      r = b.sh(f'{py} /home/pi/t.py', STUBS='/home/pi/fakehw/stubs', REPO='/home/pi/repo', BR='1' if br else '0', SYS_AP=ap, FAKEHW_DIR=b.d, FAKEHW_LOG=b.j('hw.log'), PYTHONDONTWRITEBYTECODE='1',
               **({'FAKEHW_MODELS': font} if os.path.isdir(font) else {}))
      line = [x for x in r.stdout.splitlines() if x.startswith('OUT')]
      if not line:
        ck(f'{P}-DISP{i}', False, name + ' ' + (r.stderr + r.stdout)[-500:]); continue
      done, err, rows = json.loads(line[0][3:])
      txt = ' / '.join(x[0] for x in rows)
      over = [f'{t}({x + w:.0f}px)' for t, x, w in rows if w and x + w > W and '---' not in t]
      ck(f'{P}-DISP{i}', done and all(w in txt for w in want) and sid in txt and not over, f'{name} — {txt}' + (f' · 화면 {W}px 를 넘음 {over}' if over else '') + ('' if os.path.isdir(font) else ' (글자 폭은 못 잼)') + (f' {err}' if err else ''))
    finally:
      b.close()


MCU = r"""
import sys, types, time, json, threading
class Ser:
  log = []; mute = False; dead = 0
  def __init__(self, **k):
    if Ser.dead: Ser.dead -= 1; raise SerialException('no port')
    self.is_open, self.buf = True, b''
  def reset_input_buffer(self): self.buf = b''
  def write(self, b):
    p = b.decode(); Ser.log.append((round(time.time(), 2), p))
    if Ser.mute == 'drop': Ser.mute = False; raise SerialException('gone')
    a = {'#15:!': '#15:76%!', '#14:!': '#14:on!', '#40:!': '#40:person--on-!'}.get(p, '#%s:ok!' % p[1:3])
    self.buf = b'' if Ser.mute else b'\xff' + a.encode()
  def read(self):
    if not self.buf: time.sleep(.05); return b''
    c, self.buf = self.buf[:1], self.buf[1:]; return c
  def close(self): self.is_open = False
class SerialException(Exception): pass
m = types.ModuleType('serial'); m.Serial, m.SerialException = Ser, SerialException; sys.modules['serial'] = m
sys.path.insert(0, sys.argv[1] + '/system')
from mcu_control import DeviceControl
d = DeviceControl(); time.sleep(1.2)
o = {'cache': dict(d.system_data)}
out = []; ts = [threading.Thread(target=lambda i=i: out.append(d.send_raw('#%d:1!' % (20 + i)))) for i in range(6)]
[t.start() for t in ts]; [t.join() for t in ts]; o['six'] = sorted(out)
Ser.mute = True; o['mute'] = d.send_raw('#22:1!'); Ser.mute = 'drop'; time.sleep(1.5); o['back'] = d.send_raw('#22:1!')
o['sys'] = sum(1 for _, p in Ser.log if p == '#40:!'); o['bat'] = sum(1 for _, p in Ser.log if p == '#15:!')
print('OUT' + json.dumps(o)); d.close()
"""


def mcu(P, repo):
  r = subprocess.run([PY, '-c', MCU, repo], capture_output=True, text=True, timeout=40)
  o = json.loads(([x for x in r.stdout.splitlines() if x.startswith('OUT')] or ['OUT{}'])[0][3:])
  ck(f'{P}-MCU1', o.get('cache') == {'battery': '15:76%', 'dc': '14:on', 'system': '40:person--on-'} and o.get('bat') == 1 and o.get('sys', 0) >= 3, f'배터리 10초·센서 1초마다 읽어 둠(깨진 바이트는 건너뜀) {o.get("cache")} ' + r.stderr[-300:] * (not o))
  ck(f'{P}-MCU2', o.get('six') == [f'{20 + i}:ok' for i in range(6)], f'명령 여섯을 한꺼번에 보내도 각자 제 응답 {o.get("six")}')
  ck(f'{P}-MCU3', o.get('mute') == '' and o.get('back') == '22:ok', '응답이 없으면 빈 글자 · 시리얼이 끊기면 다시 열어 이어 감')


VOICE = r"""
import sys, os, types
n = [0]
class TTS:
  def __init__(self, *a, **k): pass
  def tts(self, text, filename='tts.wav', voice='f1', lang='na', *a, **k): n[0] += 1; open(filename, 'wb').write(b'RIFF')
m = types.ModuleType('openpibo.speech'); m.SpeechOnDevice = TTS; p = types.ModuleType('openpibo'); p.speech = m; sys.modules['openpibo'] = p; sys.modules['openpibo.speech'] = m
sys.argv = ['make_voice.py'] + sys.argv[2:]; root = os.environ['REPO']; sys.path.insert(0, root + '/kids')
import make_voice, runpy
make_voice.main(); print('MADE', n[0])
r = make_voice.BaseRobot(make_voice.run_kids.path('voice'), voice='f1')
import json
C, G = make_voice.run_kids.CONTENT, make_voice.PLAY
miss = [t for l in ('ko', 'en') for t in make_voice.texts(l) if not r.has_voice(t)]
print('MISS', len(miss)); print('IDLE', all(k in G['guides'] for k in ('idle_play', 'idle_pat')))
"""


def foot(P, repo):
  """발 서보 과열 방지(파이보 booting.py foot_watchdog) — 시계를 앞뒤로 돌려 가며 서보로 간 명령과 때를 본다"""
  import ast
  src = open(os.path.join(repo, 'system/booting.py')).read()
  body = [n for n in ast.parse(src).body if (isinstance(n, ast.FunctionDef) and n.name.startswith('foot_')) or (isinstance(n, ast.Assign) and getattr(n.targets[0], 'id', '').startswith('FOOT_'))]
  class End(Exception): pass
  def run(events, until, jump=None):
    """events {초: [모터 10개]} — 그때 서보 프로그램이 .motor_pos 를 쓴 것. jump (초, 시계를 옮길 만큼). 돌려줌 [(초, 명령)]"""
    now, wall, st, log, todo = [0.0], [1e9], {'pos': [0] * 10, 'm': 1e9 - 500}, [], sorted(events.items())
    class T:
      monotonic = staticmethod(lambda: now[0]); time = staticmethod(lambda: wall[0])
      @staticmethod
      def sleep(s):
        nonlocal jump
        now[0] += s; wall[0] += s
        if jump and now[0] >= jump[0]: wall[0] += jump[1]; jump = None
        while todo and now[0] >= todo[0][0]: st['pos'], st['m'] = list(todo.pop(0)[1]), wall[0]
        if now[0] > until: raise End
    def system(c):
      _, _, n, p = c.split(); log.append((round(now[0], 1), int(n), int(p))); st['pos'][int(n)], st['m'] = int(p), wall[0]
    g = {'time': T, 'os': type('O', (), {'system': staticmethod(system), 'stat': staticmethod(lambda p: type('S', (), {'st_mtime': st['m']}))}), 'print': lambda *a: None}
    exec(compile(ast.Module(body, []), 'foot', 'exec'), g); g['foot_read_pos'] = lambda: list(st['pos'])
    try: g['foot_watchdog']()
    except End: pass
    return log
  P1 = [200, 0, 0, 0, 0, 0, -120, 0, 0, 0]
  for i, (name, log, ok) in enumerate([
      ('10초 가만히 있으면 두 발을 50씩 0 으로', run({2: P1}, 30), lambda l: 12 <= l[0][0] <= 13.1 and [x[2] for x in l if x[1] == 0] == [150, 100, 50, 0] and [x[2] for x in l if x[1] == 6] == [-70, -20, 0]),
      ('시계가 한 시간 뒤로 가도 제때', run({2: P1}, 30, (4, -3600)), lambda l: bool(l) and 12 <= l[0][0] <= 13.1),
      ('시계가 3주 앞으로 가도 10초를 기다림', run({2: P1}, 30, (4, 21 * 86400)), lambda l: bool(l) and 12 <= l[0][0] <= 13.1),
      ('계속 움직이는 동안은 건드리지 않음', run({t: P1 for t in range(1, 60, 5)}, 60), lambda l: not l),
      ('발이 0 이면 아무것도 안 함', run({2: [0, 300, 0, 0, 0, 0, 0, 0, 0, 0]}, 40), lambda l: not l)], 1):
    good = ok(log)
    ck(f'{P}-FOOT{i}', good, f'{name} — 처음 {log[0][0] if log else "없음"}초' if good else f'{name} — {log[:8]}')


def image(P, repo, br):
  """system/image_check.py — 청소가 끝난 기기는 FAIL 0, 하나씩 망가뜨리면 그 줄이 FAIL"""
  prod = 'piBrain' if br else 'piBo'
  b = Box(repo)
  try:
    H = lambda *a: b.j('home/pi', *a); w = lambda p, t='x': (os.makedirs(os.path.dirname(p), exist_ok=True), open(p, 'w').write(t))
    shutil.rmtree(H('openpibo-os'))
    subprocess.run(['git', 'clone', '-q', '--depth', '1', 'file://' + repo, H('openpibo-os')], check=True)
    shutil.copy(os.path.join(repo, 'system/image_check.py'), H('openpibo-os/system/image_check.py'))
    g = lambda *a: subprocess.run(['git', '-C', H('openpibo-os'), '-c', 'user.name=t', '-c', 'user.email=t@t', *a], check=True, capture_output=True)
    g('add', '-A'); g('commit', '-q', '--allow-empty', '-m', 't'); g('tag', '261222v9'); w(H('.OS_VERSION'), f'{prod}_261222v9\n')
    for d in ('code', 'myimage', 'myaudio', 'mymodel'): os.makedirs(H(d))
    shutil.copytree(H('openpibo-os/examples'), H('examples'))
    for i in range(60): w(H('.kids/voice', f'{i}.wav'))
    import hashlib, re
    M = re.findall(r"'([a-z][\w/.-]+\.(?:gguf|onnx|xml|bin|task))'", open(H('openpibo-os/system/image_check.py')).read()) + [f'tts/assets/voice_styles/{k}{i}.json' for k in 'MF' for i in range(1, 6)]
    for m in M: w(H('.model', m), m)
    w(H('.model/VERSION'), 'llm/general.gguf = g\n## sha256\n' + ''.join(f'{hashlib.sha256(m.encode()).hexdigest()}  ./{m}\n' for m in M))
    w(b.j('etc/systemd/system/llama-server@.service'), 'ExecStart=x -m /home/pi/.model/llm/%i.gguf')
    con = b.j('etc/NetworkManager/system-connections'); shutil.rmtree(con); w(con + '/pibo-wifi.nmconnection', 'ssid=pibo\n'); w(b.j('boot/firmware/cmdline.txt'), 'a cfg80211.ieee80211_regdom=KR b\n')
    w(b.j('bin/systemctl'), '#!/bin/bash\ncase "$*" in "is-active ide.service"|"is-active booting.service") echo active;; is-active*) echo inactive;; is-enabled*) echo ${SYS_EN:-disabled};; esac\n')
    w(b.j('bin/pgrep'), '#!/bin/bash\nexit 1\n'); w(b.j('bin/timedatectl'), '#!/bin/bash\necho Asia/Seoul\n')
    for n in ('systemctl', 'pgrep', 'timedatectl'): os.chmod(b.j('bin', n), 0o755)
    os.makedirs(H('pth'), exist_ok=True)
    def run(**env):
      r = b.sh(f'{shutil.which(PY) or PY} /home/pi/openpibo-os/system/image_check.py --models', PYTHONPATH='/home/pi/openpibo-os', PYTHONDONTWRITEBYTECODE='1', **{'SYS_HOST': 'cd488e95', **env})
      return [x[6:].split(' — ')[0] for x in r.stdout.splitlines() if x.startswith('FAIL')], r
    shutil.rmtree(H('pth'))
    f, r = run()
    f = [x for x in f if x != 'openpibo 를 리포에서 읽음'] if 'No module named' in r.stdout else f
    ck(f'{P}-IMG1', f == [] and r.stdout.count('OK  ') >= 28, f'깨끗한 기기 OK {r.stdout.count("OK  ")} · FAIL 0' if not f else str(f) + r.stdout[-500:] + r.stderr[-300:])
    def breaks(name, do, undo, want, **env):
      do(); f, _ = run(**env); undo(); return None if f == [want] else f'{name}: {f}'
    rm = lambda *p: (lambda: [shutil.rmtree(x) if os.path.isdir(x) else os.remove(x) for x in p])
    put = lambda p, t='x': (lambda: w(p, t))
    ex = sorted(os.listdir(H('examples')))[0]; exp = os.path.join(repo, 'examples', ex)
    bad = [x for x in (
      breaks('숨은 파일', put(H('code/.save-1.tmp')), rm(H('code/.save-1.tmp')), 'code 폴더가 비어 있음'),
      breaks('버전 글자', put(H('.OS_VERSION'), f'{prod}_261222v8'), put(H('.OS_VERSION'), f'{prod}_261222v9'), '버전 = 받은 태그'),
      breaks('예전 예제', put(H('examples', ex)), lambda: shutil.copy(exp, H('examples', ex)), '예제가 지금 판'),
      breaks('받아쓴 목소리', put(H('.tmp_stt.wav')), rm(H('.tmp_stt.wav')), '시험하다 남은 파일'),
      breaks('다른 WiFi', put(con + '/home.nmconnection', 'ssid=Home\n'), rm(con + '/home.nmconnection'), '저장된 WiFi 는 기본(pibo) 하나'),
      breaks('무선 국가 둘', put(b.j('boot/firmware/cmdline.txt'), 'ieee80211_regdom=KR ieee80211_regdom=PH'), put(b.j('boot/firmware/cmdline.txt'), 'ieee80211_regdom=KR'), '무선 국가 값이 하나'),
      breaks('깨진 모델', put(H('.model/mask/mask.onnx'), 'half'), put(H('.model/mask/mask.onnx'), 'mask/mask.onnx'), '모델 내용(sha256)'),
      breaks('리포를 고침', put(H('openpibo-os/README.md'), 'x'), lambda: g('checkout', '-q', '--', 'README.md'), '리포 파일을 고친 것 없음'),
      breaks('이름', lambda: 0, lambda: 0, '이름 = 시리얼 끝 8자리', SYS_HOST='raspberrypi')) if x]
    snap = lambda: sorted((p, os.path.getsize(os.path.join(d, p))) for d, _, fs in os.walk(b.j('home')) if '.git' not in d for p in fs)
    s0 = snap(); run(); same = snap() == s0
    ck(f'{P}-IMG2', not bad and same, '아홉 가지를 하나씩 망가뜨리면 그 줄만 FAIL · 점검은 아무것도 안 바꿈' if not bad and same else f'{bad} 바꾼 것 {not same}')
  finally:
    b.close()


def voice(P, repo, br):
  d = tempfile.mkdtemp(prefix='fsysv_')
  try:
    run = lambda: subprocess.run([PY, '-c', VOICE, repo, '--device', 'pibrain' if br else 'pibo', '--data-dir', d], capture_output=True, text=True, timeout=60, env=dict(os.environ, REPO=repo, PYTHONDONTWRITEBYTECODE='1'))
    a, b = run(), run()
    g = lambda r, k: ([x.split()[1] for x in r.stdout.splitlines() if x.startswith(k + ' ')] or ['?'])[0]
    ck(f'{P}-VOICE', g(a, 'MADE').isdigit() and int(g(a, 'MADE')) > 50 and g(b, 'MADE') == '0' and g(a, 'MISS') == '0' and g(a, 'IDLE') == 'True',
       f'make_voice.py — 새 말 {g(a, "MADE")}개, 다시 돌리면 {g(b, "MADE")}개, 빠진 말 {g(a, "MISS")}개' + (a.stderr[-900:].replace(chr(10), ' ⏎ ') if g(a, 'MADE') == '?' else ''))
  finally:
    shutil.rmtree(d, ignore_errors=True)


def product(P, repo, br):
  for f in (lambda: netwatch(P, repo), lambda: hotspot(P, repo), lambda: init(P, repo), lambda: country(P, repo), lambda: netdisp(P, repo, br), lambda: voice(P, repo, br), lambda: image(P, repo, br)) + (() if br else (lambda: mcu(P, repo), lambda: foot(P, repo))):
    try:
      f()
    except Exception as e:
      import traceback; ck(f'{P}-ERR', False, traceback.format_exc()[-600:].replace('\n', ' ⏎ '))


if __name__ == '__main__':
  product('F-SYS', PIBO, False)
  if BRAIN:
    product('F-BSYS', BRAIN, True)
  finish()
