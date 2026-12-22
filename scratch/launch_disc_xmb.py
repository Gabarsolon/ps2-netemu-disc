"""Select the PlayStation2 disc item at the top of the Game column and launch it.

usage: python scratch/launch_disc_xmb.py [watch-seconds]
Steps: UP (from Corrupted Data to the disc icon), grab to verify, X to launch,
then watch HTTP liveness for the given window.
"""
import subprocess
import sys
import time
import urllib.request

sys.path.insert(0, 'tools')
from ps3_bt_pad import PS3BtPad

HOST = '192.168.0.169'
WATCH = int(sys.argv[1]) if len(sys.argv) > 1 else 240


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


ctl = PS3BtPad(seconds=300)
try:
    print('UP (disc icon):', ctl.press('up', 150), flush=True)
    time.sleep(1.0)
finally:
    ctl.close()

grab('on-disc')

ctl = PS3BtPad(seconds=300)
try:
    print('X (launch disc):', ctl.press('cross', 200), flush=True)
finally:
    ctl.close()

t0 = time.time()
last = None
while time.time() - t0 < WATCH:
    st = http(4)
    if st != last:
        print('%6.1fs http=%s' % (time.time() - t0, st), flush=True)
        last = st
    if st is None and time.time() - t0 > 40:
        grab('ps2-mode')
        break
    time.sleep(3)