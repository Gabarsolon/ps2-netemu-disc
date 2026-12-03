"""Apply the AUTHENTICATE lever: un-gate the sysmgr_ss 0x5004/0x46 (Authenticate
BD Drive) call that the GameOS->PS2 teardown skips for netemu, PLUS the four
bd-setup stub pokes (PCI power + bd-drive setup) so the incoming PS2 partition
has power+setup+auth = the full softemu-equivalent sequence.

All pokes are into sysmgr_ss text (phys 0x118xxx / vaddr 0x8001dxxx), the surface
PROVEN 2026-12-02 to PERSIST through the PS2-mode transition (unlike the LPAR-mgr
0x165xxx text, which reverts). Live LV1 RAM, reboot-recoverable.

Lever = the authenticate gate NOP:
  0x8001d994 (phys 0x118994): blt cr7,0x8001d9b0 (419c001c) -> nop (60000000)
  falls through to 0x8001d998 (bl 0x80026eb0 = li r3,0x46; 0x5004 send, 59x retry),
  which is otherwise skipped when the PS2-emu mode word [c0000578] is 1 or 0x11.

NOT fail-open. Leaves the console clean on revert (stock words back).
usage: python scratch/apply_auth_lever.py apply|revert
"""
import sys
import urllib.request

sys.path.insert(0, 'tools')
from dump_lv1_window import peek_lv1, parse_view

HOST = '192.168.0.169'

POKES = [
    (0x118994, 0x60000000, 0x419c001c, 'AUTH gate NOP (blt cr7 -> nop; always authenticate)'),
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
        print('0x%08x %-48s %08x -> %08x (rc=%s, readback %08x) %s'
              % (a, label, before, target, rc, after,
                 'OK' if after == target else '!! MISMATCH'))
        if after != target:
            print('ABORT: readback mismatch; console state uncertain')
            return 2
    print('%s complete, all %d verified' % (mode, len(POKES)))
    return 0


sys.exit(main())
