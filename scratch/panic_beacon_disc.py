"""Panic-beacon disc test: clean reboot (restores the disc item), navigate to the
Game column disc item by item count, verify, launch, and watch for the panic
signal (console power-off) vs the black hang.

The installed netemu is the panic-beacon build: any ps2_netemu execution traps
at the SELF entry -> guest panic -> console power-off within seconds.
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
    return line


print('[0] clean reboot to restore the disc item ...', flush=True)
import urllib.request as u
try:
    u.urlopen('http://%s/restart.ps3' % HOST, timeout=30).read()
except Exception:
    pass
time.sleep(100)
print('    http=%s' % http(), flush=True)

print('[1] Game column, five items down (disc icon) ...', flush=True)
ctl = PS3BtPad(seconds=300)
try:
    for b, pause in (('left', 0.8), ('left', 0.8), ('down', 0.5), ('down', 0.5), ('down', 0.5), ('down', 0.5), ('down', 0.5)):
        print('    %s: %s' % (b, ctl.press(b, 150)), flush=True)
        time.sleep(pause)
finally:
    ctl.close()
grab('item5')

print('[2] launch ...', flush=True)
ctl = PS3BtPad(seconds=300)
try:
    print('    X:', ctl.press('cross', 200), flush=True)
finally:
    ctl.close()

t0 = time.time()
last = None
while time.time() - t0 < 120:
    st = http(4)
    if st != last:
        print('%6.1fs http=%s' % (time.time() - t0, st), flush=True)
        last = st
    time.sleep(2)
grab('watch-end')