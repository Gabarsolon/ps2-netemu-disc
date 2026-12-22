"""Dismiss post-AC-cut boot dialogs (RTC set-time, then fsck restart prompt).

Waits, presses PS then CROSS, grabs the screen after each step so the next
dialog can be identified. Prints the HTTP state throughout.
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
                         capture_output=True, text=True, timeout=120)
    print('  [%s] %s' % (tag, out.stdout.strip().splitlines()[-1] if out.stdout.strip() else out.stderr.strip()[-120:]), flush=True)


ctl = PS3BtPad(seconds=300)
try:
    for step in range(6):
        print('step %d: http=%s' % (step, http()), flush=True)
        print('  PS:', ctl.press('ps', 200), flush=True)
        time.sleep(1.0)
        print('  CROSS:', ctl.press('cross', 150), flush=True)
        time.sleep(2.0)
        grab('step%d' % step)
        time.sleep(2.0)
        if http() == 200:
            print('webMAN HTTP is up again', flush=True)
            break
finally:
    ctl.close()
print('final http=%s' % http())