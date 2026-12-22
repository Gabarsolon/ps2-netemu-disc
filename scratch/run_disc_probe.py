"""Disc-mode probe run: install the validated v13 probe SELF, launch the physical
PlayStation2 disc from the XMB, and give the probe time to self-deliver.

v13 writes its snapshot either at the TERMINAL tick (about DELAY=20s of timebase
after the probe's startup) or at a clean fast auto-return (the shutdown hook
flushes the honest partial-timer facts), so neither a hung disc launch nor a
clean return leaves the records unread. The console is then powered off (AC cut)
for the HDD read at the next boot; stock netemu is restored afterwards.

usage: python -I scratch/run_disc_probe.py
"""
import subprocess
import sys
import time
import urllib.request

sys.path.insert(0, 'tools')
from ps3_bt_pad import PS3BtPad

HOST = '192.168.0.169'
ROOT = r'C:\Users\remus\ps2-netemu-disc'
PROBE = ROOT + r'\local_only\firmware_probe1\ps2_netemu_firmware_probe1.self'
WATCH = 100


def http(t=4):
    try:
        with urllib.request.urlopen('http://%s/' % HOST, timeout=t) as r:
            return r.status
    except Exception:
        return None


def grab(tag):
    out = subprocess.run([sys.executable, '-I', 'tools/ps3_auto.py', 'grab'],
                         capture_output=True, text=True, timeout=180)
    line = (out.stdout.strip().splitlines() or [out.stderr.strip()])[-1]
    print('  [grab %s] %s' % (tag, line), flush=True)
    return line


print('[1] install probe SELF ...', flush=True)
rc = subprocess.call(['powershell', '-NoProfile', '-ExecutionPolicy', 'Bypass', '-File',
                      ROOT + r'\tools\install_netemu.ps1', '-File', PROBE, '-Force'], cwd=ROOT)
print('    installer rc=%d' % rc, flush=True)
if rc != 0 or http() != 200:
    print('install failed or console not at XMB; abort', flush=True)
    sys.exit(1)

print('[2] XMB: circle, left x2, down, up (disc item) ...', flush=True)
ctl = PS3BtPad(seconds=300)
try:
    for b, pause in (('circle', 1.0), ('left', 0.8), ('left', 0.8), ('down', 0.8), ('up', 0.8)):
        print('    %s: %s' % (b, ctl.press(b, 150)), flush=True)
        time.sleep(pause)
finally:
    ctl.close()

grab('on-disc')

print('[3] launch disc ...', flush=True)
ctl = PS3BtPad(seconds=300)
try:
    print('    X:', ctl.press('cross', 200), flush=True)
finally:
    ctl.close()

t0 = time.time()
last = None
while time.time() - t0 < WATCH:
    st = http(4)
    if st != last:
        print('%6.1fs http=%s' % (time.time() - t0, st), flush=True)
        last = st
    time.sleep(3)
grab('watch-end')
print('[4] watch complete; the probe should have self-delivered by now.', flush=True)