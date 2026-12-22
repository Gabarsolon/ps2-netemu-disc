"""Walk UP the Game column to the PlayStation2 Format Disc item (two ups from
Apollo Save Tool: the '/' webMAN item, then the disc item above it)."""
import subprocess
import sys
import time

sys.path.insert(0, 'tools')
from ps3_bt_pad import PS3BtPad


def grab(tag):
    out = subprocess.run([sys.executable, '-I', 'tools/ps3_auto.py', 'grab'],
                         capture_output=True, text=True, timeout=180)
    line = (out.stdout.strip().splitlines() or [out.stderr.strip()])[-1]
    print('  [grab %s] %s' % (tag, line), flush=True)


ctl = PS3BtPad(seconds=300)
try:
    print('UP 1:', ctl.press('up', 150), flush=True)
    time.sleep(1.0)
finally:
    ctl.close()

grab('up1')

ctl = PS3BtPad(seconds=300)
try:
    print('UP 2:', ctl.press('up', 150), flush=True)
    time.sleep(1.0)
finally:
    ctl.close()

grab('up2')