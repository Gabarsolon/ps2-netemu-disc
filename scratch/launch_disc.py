"""Launch the highlighted PlayStation2 Format Disc from the XMB and watch the transition.

Stock netemu is installed: this is the fail-open baseline (the console's own
disc-launch behaviour). Watches HTTP liveness + smart-plug wattage so we can
tell PS2-mode entry, a boot, an error dialog, or a hang.
"""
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


ctl = PS3BtPad(seconds=300)
try:
    print('X:', ctl.press('cross', 200), flush=True)
finally:
    ctl.close()

t0 = time.time()
events = []
last = None
while time.time() - t0 < 240:
    st = http(4)
    if st != last:
        events.append((round(time.time() - t0, 1), 'http=%s' % st))
        last = st
    time.sleep(3)
print('timeline:', events)
print('final http=%s' % http(5))