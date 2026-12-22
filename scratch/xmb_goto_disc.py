"""Close any open XMB keyboard/dialog, then walk to the Game column disc item.

Steps: CIRCLE (dismiss keyboard if open), LEFT x2 (PSN -> Network -> Game),
DOWN (first item in the Game column = the PlayStation2 Format Disc icon).
Grabs a screenshot at the end for verification.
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
    print('CIRCLE (dismiss keyboard):', ctl.press('circle', 150), flush=True)
    time.sleep(1.0)
    print('LEFT (Network):', ctl.press('left', 150), flush=True)
    time.sleep(1.0)
    print('LEFT (Game):', ctl.press('left', 150), flush=True)
    time.sleep(1.0)
    print('DOWN (disc item):', ctl.press('down', 150), flush=True)
    time.sleep(1.0)
finally:
    ctl.close()

grab('on-disc')