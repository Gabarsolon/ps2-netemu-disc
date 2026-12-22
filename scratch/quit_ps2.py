"""Try to quit the hung PS2 disc session with the pad: PS (in-game menu), then
CROSS (Quit Game), LEFT, CROSS (confirm YES). Watches HTTP for the return to XMB.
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
    print('PS:', ctl.press('ps', 200), flush=True)
    time.sleep(3.0)
    print('CROSS:', ctl.press('cross', 150), flush=True)
    time.sleep(1.5)
    print('LEFT:', ctl.press('left', 150), flush=True)
    time.sleep(1.5)
    print('CROSS:', ctl.press('cross', 150), flush=True)
finally:
    ctl.close()

for i in range(20):
    st = http(4)
    print('%2ds http=%s' % (i * 3, st), flush=True)
    if st == 200:
        print('BACK TO XMB')
        break
    time.sleep(3)