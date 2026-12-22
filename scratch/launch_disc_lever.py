"""XMB: select the Game column, move to the PlayStation2 Format Disc item, launch it,
and watch the transition (HTTP liveness) for up to N seconds.

Assumes the four sysmgr_ss disc-setup pokes are live (verified before launch).
Stock netemu is installed: the only variable is the lever.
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


WATCH = int(sys.argv[1]) if len(sys.argv) > 1 else 240

ctl = PS3BtPad(seconds=600)
try:
    print('LEFT (to Game column):', ctl.press('left', 150), flush=True)
    time.sleep(1.0)
    print('DOWN (to disc item):', ctl.press('down', 150), flush=True)
    time.sleep(1.0)
finally:
    ctl.close()

grab('before-launch')

ctl = PS3BtPad(seconds=600)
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
    time.sleep(3)
grab('watch-end')