"""From the Network column: LEFT to Game, DOWN then UP onto the disc icon,
with a verification grab at each step."""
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
    print('LEFT (to Game):', ctl.press('left', 150), flush=True)
    time.sleep(1.0)
finally:
    ctl.close()
grab('game-column')

ctl = PS3BtPad(seconds=300)
try:
    print('DOWN:', ctl.press('down', 150), flush=True)
    time.sleep(1.0)
    print('UP:', ctl.press('up', 150), flush=True)
    time.sleep(1.0)
finally:
    ctl.close()
grab('on-disc')