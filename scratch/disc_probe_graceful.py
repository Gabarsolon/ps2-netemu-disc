"""Disc-mode probe run with a GRACEFUL exit attempt: launch the physical disc
under the v13 probe SELF, let it hang, then try a short (graceful) power-button
press -- if the guest's shutdown flow runs, owned_shutdown fires and the probe
delivers its snapshot even from the disc-mode run. A clean fast auto-return
already flushes by itself in v13, so this path only matters when the return
stalls.

usage: python -I scratch/disc_probe_graceful.py
"""
import subprocess
import sys
import time
import urllib.request

sys.path.insert(0, 'tools')
from ps3_bt_pad import PS3BtPad

HOST = '192.168.0.169'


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


print('[1] navigate to the Game column disc item ...', flush=True)
ctl = PS3BtPad(seconds=300)
try:
    for b, pause in (('circle', 1.0), ('left', 0.8), ('left', 0.8), ('down', 0.8), ('up', 0.8)):
        print('    %s: %s' % (b, ctl.press(b, 150)), flush=True)
        time.sleep(pause)
finally:
    ctl.close()
grab('before-launch')

print('[2] launch the disc ...', flush=True)
ctl = PS3BtPad(seconds=300)
try:
    print('    X:', ctl.press('cross', 200), flush=True)
finally:
    ctl.close()

t0 = time.time()
last = None
while time.time() - t0 < 90:
    st = http(4)
    if st != last:
        print('%6.1fs http=%s' % (time.time() - t0, st), flush=True)
        last = st
    if st is None and time.time() - t0 > 40:
        grab('hung-ps2')
        break
    time.sleep(3)

print('[3] waiting 45s more in the hung state (probe startup + ticks) ...', flush=True)
time.sleep(45)

print('[4] graceful power press (300 ms) ...', flush=True)
out = subprocess.run([sys.executable, '-I', 'tools/ps3_power_button.py', 'press', '300'],
                     capture_output=True, text=True, timeout=300)
print(out.stdout.strip()[-400:], flush=True)

for i in range(30):
    st = http(5)
    print('%3ds http=%s' % (i * 3, st), flush=True)
    if st == 200:
        break
    time.sleep(3)
grab('after-press')