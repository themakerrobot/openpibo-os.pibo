"""booting.py(8080 — 도움말·WiFi) 기능 검사(F-BOOT). 진짜 booting.py 의 app 을 불러 하드웨어 부분(lifespan·MCU·UART)만 빼고 19240(+제품)에 띄운다.
   $PY design/audit/func/boot_check.py [../openpibo-os.pibrain]"""
import os, sys, time, json, subprocess, threading
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import func_env as F
import requests

RUNNER = r'''
import sys, os, types, contextlib
sys.path.insert(0, os.path.join(sys.argv[1], 'system'))
for m in ('mcu_control', 'uart_ctrl'):
  sys.modules[m] = types.ModuleType(m)
sys.modules['mcu_control'].DeviceControl = object
nd = types.ModuleType('network_disp'); nd.run = lambda: open(os.environ['FUNC_LOG'], 'a').write('network_disp.run\n'); sys.modules['network_disp'] = nd
import booting
@contextlib.asynccontextmanager
async def nolife(app): yield
booting.app.router.lifespan_context = nolife
booting.apmode = os.environ.get('FAKE_APMODE') == '1'
import uvicorn
uvicorn.run(booting.app, host='0.0.0.0', port=int(sys.argv[2]), log_level='warning')
'''

def check(repo, port):
  prod = F.product(repo); P = f'F-BOOT-{prod}'
  ck = lambda n, ok, det='': F.ck(f'{P}-{n}', ok, det)
  fenv = F.fake_env(repo, log='/tmp/func_boot_fake.log')
  F.make_home(repo, fenv)
  scan = '/tmp/func_scan.txt'
  open(scan, 'w').write('pibo:WPA2:90\nGuest WiFi:WPA1 WPA2:70\nSchool\\:Net:WPA2 802.1X:60\n:WPA2:50\nOld:WEP:40\nCafe::30\nKim\\\\s:WPA2:20\n')
  rp = '/tmp/func_boot_runner.py'; open(rp, 'w').write(RUNNER)
  def start(ap=False, rc=0, saved=None):
    log = f'/tmp/func_boot_{port}.calls'; open(log, 'w').close()
    e = F.env(log); e.update({k: v for k, v in fenv.items() if k != 'PATH'}); e['FAKE_NMCLI_SCAN'] = scan
    e['FAKE_APMODE'] = '1' if ap else '0'; e['FAKE_SUDO_RC'] = str(rc)
    if saved: e['FAKE_NMCLI_SSID'] = saved
    pr = subprocess.Popen([F.PY, rp, repo, str(port)], env=e, stdout=open(f'/tmp/func_boot_{port}.log', 'w'), stderr=subprocess.STDOUT, start_new_session=True)
    pr.calls = log
    assert F.wait_port(port), open(f'/tmp/func_boot_{port}.log').read()[-500:]
    return pr
  base = f'http://127.0.0.1:{port}'
  p = start()
  try:
    s = requests.get(base + '/wifi_scan').json()
    names = {n['essid']: n['encryption'] for n in s}
    ck('wifi_scan', names == {'pibo': 'wpa-psk', 'Guest WiFi': 'wpa-psk', 'School:Net': 'wpa-eap', 'Cafe': 'none', 'Kim\\s': 'wpa-psk'}, str(names))
    def post(body):
      open(p.calls, 'a').write('--mark--\n')
      rr = requests.post(base + '/wifi', json=body, timeout=100); time.sleep(0.3)
      try: r = rr.json()
      except ValueError: r = f'HTTP {rr.status_code} {rr.text[:120]!r}'
      return r, open(p.calls).read().split('--mark--')[-1]
    cases = [
      ('empty-ssid', {'ssid': '', 'psk': '12345678'}, 'wifi_err_ssid', None),
      ('ssid-33-bytes', {'ssid': '가' * 11, 'psk': '12345678'}, 'wifi_err_ssid', None),
      ('ssid-32-bytes', {'ssid': 'a' * 32, 'psk': '12345678'}, None, ['wpa-psk', 'a' * 32, '12345678']),
      ('psk-7', {'ssid': 'pibo', 'psk': '1234567'}, 'wifi_err_psk', None),
      ('psk-8', {'ssid': 'pibo', 'psk': '12345678'}, None, ['wpa-psk', 'pibo', '12345678']),
      ('psk-63', {'ssid': 'pibo', 'psk': 'x' * 63}, None, ['wpa-psk', 'pibo', 'x' * 63]),
      ('psk-64-nonhex', {'ssid': 'pibo', 'psk': 'g' * 64}, 'wifi_err_psk', None),
      ('psk-64-hex', {'ssid': 'pibo', 'psk': 'a1' * 32}, None, ['wpa-psk', 'pibo', 'a1' * 32]),
      ('psk-korean-bytes', {'ssid': 'pibo', 'psk': '가나다'}, None, ['wpa-psk', 'pibo', '가나다']),
      ('open', {'ssid': 'Cafe', 'psk': ''}, None, ['open', 'Cafe']),
      ('eap-no-id', {'ssid': 'School', 'psk': 'pw123456', 'key_mgmt': 'wpa-eap'}, 'wifi_err_id', None),
      ('eap', {'ssid': 'School', 'psk': 'pw123456', 'identity': 'kim', 'key_mgmt': 'wpa-eap'}, None, ['wpa-enterprise', 'School', 'kim', 'pw123456']),
      ('eap-empty-password', {'ssid': 'School', 'psk': '', 'identity': 'kim', 'key_mgmt': 'wpa-eap'}, 'wifi_err_psk', None),
      ('eap-short-password-rejected', {'ssid': 'School', 'psk': 'pw1', 'identity': 'kim', 'key_mgmt': 'wpa-eap'}, 'wifi_err_psk', None),   # 지금 규칙(8자 이상) — 학교 계정 비밀번호가 짧으면 못 넣는다(보고서 참고)
      ('shell-meta', {'ssid': "K's;touch /tmp/func_pwned", 'psk': "a'b\"c$(id)`x`"}, None, ['wpa-psk', "K's;touch /tmp/func_pwned", "a'b\"c$(id)`x`"]),
    ]
    for name, body, err, argv in cases:
      r, log = post(body)
      line = next((l for l in log.splitlines() if 'conwifi.sh' in l), '')
      got = line.split(' ARGV ', 1)[1] if ' ARGV ' in line else ''
      want = (' '.join(f'[{a}]' for a in ['/home/pi/openpibo-os/system/conwifi.sh'] + argv)) if argv else ''
      if err:
        ok = isinstance(r, dict) and r.get('reason') == err and not line and 'shutdown' not in log
        det = f'resp={r} conwifi={got or "-"}'
      else:
        ok = r == 'ok' and got == want and 'shutdown -r now' in log
        det = f'resp={r} argv={got} want={want}'
      ck(f'wifi-{name}', ok, det)
    ck('wifi-no-shell-exec', not os.path.exists('/tmp/func_pwned'))
    ck('wifi-psk-not-logged', '12345678' not in open(f'/tmp/func_boot_{port}.log').read())
    F.stop(p)
    p = start(ap=True)
    r, log = post({'ssid': 'pibo', 'psk': '!pibo0314'})
    ck('wifi-apmode-save-only', r == 'ok' and '[--save] [wpa-psk] [pibo] [!pibo0314]' in log and 'shutdown -r now' in log, log.replace('\n', ' | '))
    F.stop(p)
    p = start(rc=1)
    r, log = post({'ssid': 'pibo', 'psk': '!pibo0314'})
    ck('wifi-fail-no-reboot', isinstance(r, dict) and r.get('reason') == 'wifi_err_connect' and 'shutdown' not in log, f'{r} | {log}')
    F.stop(p)
    p = start(rc=1, saved='pibo')
    r, log = post({'ssid': 'pibo', 'psk': '!pibo0314'})
    ck('wifi-fail-but-saved-reboots', r == 'ok' and 'shutdown -r now' in log, f'{r} | {log}')
    F.stop(p)
    p = start()
    # 도움말 첫 화면
    r = requests.get(base + '/'); ck('docs-index', r.status_code == 200 and 'build/en/index.html' in r.text and 'pibo_lang' in r.text)
    for d in ('html', 'en'):
      r = requests.get(base + f'/build/{d}/index.html'); ck(f'docs-build-{d}', r.status_code == 200 and len(r.text) > 1000, str(r.status_code))
      css = requests.get(base + f'/build/{d}/_static/mycss.css'); again = requests.get(base + f'/build/{d}/index.html', headers={'If-None-Match': r.headers.get('etag', '')})
      ck(f'docs-fresh-{d}', r.headers.get('cache-control') == 'no-cache' and css.status_code == 200 and not css.headers.get('cache-control') and again.status_code == 304 and not again.content,
         f"쪽은 {r.headers.get('cache-control')} · 안 바뀌면 {again.status_code} · css {css.headers.get('cache-control')}")
    js = os.path.join(F.HERE, 'boot_docs.js')
    rr = subprocess.run(['node', js, f'http://{F.lan_ip()}:{port}'], capture_output=True, text=True, timeout=120)
    for line in rr.stdout.splitlines():
      n, ok, det = (line.split('\t') + ['', ''])[:3]
      ck(n, ok == 'OK', det)
    if rr.returncode not in (0, 1): ck('docs-browser', False, rr.stderr[-300:])
  finally:
    F.stop(p)

if __name__ == '__main__':
  repos = [F.PIBO] + [os.path.abspath(a) for a in sys.argv[1:]]
  for i, r in enumerate(repos):
    check(r, 19240 + i)
  F.finish()
