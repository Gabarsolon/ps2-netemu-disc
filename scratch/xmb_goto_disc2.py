"""Navigate to the Game column disc item from an arbitrary column: RIGHT x3
(reaches the Game column from the left half), then DOWN/UP to the disc icon.

Grabs a screenshot for verification before any launch.
"""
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
    for b, pause in (('circle', 1.0), ('right', 0.8), ('right', 0.8), ('right', 0.8), ('down', 0.8), ('up', 0.8)):
        print('%s: %s' % (b, ctl.press(b, 150)), flush=True)
        time.sleep(pause)
finally:
    ctl.close()

grab('on-disc')