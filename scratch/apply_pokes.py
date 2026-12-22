"""Apply the four sysmgr_ss disc-setup stub pokes (live LV1 RAM, reboot-recoverable)
with peek-verify after each, or revert them to stock.

Not fail-open: this enables optical bring-up in the netemu PS2 profile.
Console is left clean either way (revert = write the stock words back).

usage: python scratch/apply_pokes.py apply|revert
"""
import sys
import urllib.request

sys.path.insert(0, 'tools')
from dump_lv1_window import peek_lv1, parse_view

HOST = '192.168.0.169'

POKES = [
    (0x118ad8, 0x480003f4, 0x38600001, '+0x30 PCI power-on -> real impl'),
    (0x118ae0, 0x48000384, 0x38600001, '+0x38 PCI power-off -> real impl'),
    (0x118ae8, 0x4800032c, 0x38600000, '+0x40 bd-drive setup A -> real impl'),
    (0x118af0, 0x480002c4, 0x38600000, '+0x48 bd-drive setup B -> real impl'),
]


def http(t=6):
    try:
        with urllib.request.urlopen('http://%s/' % HOST, timeout=t) as r:
            return r.status
    except Exception:
        return None


def rd4(a):
    base = a & ~0xF
    c = parse_view(peek_lv1(base), base)
    s = a - base
    return int.from_bytes(c[s:s + 4], 'big')


def poke(a, w):
    with urllib.request.urlopen('http://%s/poke.lv1?%x=%08x' % (HOST, a, w), timeout=15) as r:
        return r.status


def main():
    mode = sys.argv[1] if len(sys.argv) > 1 else 'apply'
    if http() != 200:
        print('console not at XMB; abort')
        return 1
    for a, new, stock, label in POKES:
        target = new if mode == 'apply' else stock
        before = rd4(a)
        rc = poke(a, target)
        after = rd4(a)
        print('0x%08x %-38s %08x -> %08x (poke rc=%s, readback %08x) %s'
              % (a, label, before, target, rc, after,
                 'OK' if after == target else '!! MISMATCH'))
        if after != target:
            print('ABORT: readback mismatch; the console state is uncertain')
            return 2
    print('%s complete, all four verified' % mode)
    return 0


sys.exit(main())