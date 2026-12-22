"""Launch the selected PlayStation2 disc and watch for the probe's PS2-mode entry.
The v13 probe self-delivers its snapshot about DELAY=20s of timebase after
startup, and also flushes it on a clean fast auto-return, so the run does not
need a clean exit and does not need to hang 20s.
"""
import subprocess
import sys
import time
import urllib.request

sys.path.insert(0, 'tools')
from ps3_bt_pad import PS3BtPad

HOST = '192.168.0.169'
WATCH = 120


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
    print('X:', ctl.press('cross', 200), flush=True)
finally:
    ctl.close()

t0 = time.time()
last = None
while time.time() - t0 < WATCH:
    st = http(4)
    if st != last:
        print('%6.1fs http=%s' % (time.time() - t0, st), flush=True)
        last = st
    if st is None and time.time() - t0 > 45:
        grab('ps2+45s')
        break
    time.sleep(3)