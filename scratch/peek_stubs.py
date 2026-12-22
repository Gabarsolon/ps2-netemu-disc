"""Read-only: verify the console state and the four sysmgr_ss stub words.

PEEK ONLY -- no pokes. Confirms XMB liveness (webMAN HTTP + Tapo watts) and
that the four disc-setup stubs (phys 0x118ad8/ae0/ae8/af0) read their stock
words before any experiment.
"""
import sys
import urllib.request

sys.path.insert(0, 'tools')
from dump_lv1_window import peek_lv1, parse_view

HOST = '192.168.0.169'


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


STUBS = [
    (0x118ad8, 0x38600001, '+0x30 PCI power-on stub'),
    (0x118ae0, 0x38600001, '+0x38 PCI power-off stub'),
    (0x118ae8, 0x38600000, '+0x40 bd-drive setup A stub'),
    (0x118af0, 0x38600000, '+0x48 bd-drive setup B stub'),
]

print('webMAN HTTP:', http())
allok = True
for a, stock, label in STUBS:
    w = rd4(a)
    ok = w == stock
    allok = allok and ok
    print('0x%08x %-28s = %08x  %s' % (a, label, w, 'STOCK' if ok else 'NOT STOCK (expected %08x)' % stock))
print('ALL STOCK' if allok else 'CONSOLE NOT CLEAN -- do not poke yet')