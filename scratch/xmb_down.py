"""Move the XMB cursor down one item (toward the PS2 disc icon in the Game column)."""
import sys
import time

sys.path.insert(0, 'tools')
from ps3_bt_pad import PS3BtPad

ctl = PS3BtPad(seconds=120)
try:
    print("DOWN:", ctl.press("down", 150))
    time.sleep(1.5)
    print("done")
finally:
    ctl.close()