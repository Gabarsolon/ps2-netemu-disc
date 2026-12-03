"""Round-6 lever (adds C: ability-strip NOP 0x119334): test-3 setup PLUS P1-B (skip the teardown drive-OFF) so the
un-gated 0x5004/0x46 authenticate is the LAST privileged drive op before the
netemu LPAR is constructed (per reference/AGY_ROUND4_FINDINGS.md section 5).

All pokes are sysmgr_ss text (phys 0x118xxx / vaddr 0x8001dxxx), the surface
PROVEN to PERSIST through the PS2 transition. Live LV1 RAM, reboot-recoverable.
NOT fail-open. Leaves the console clean on revert.

  0x118994  AUTH gate NOP (blt cr7 -> nop)                      419c001c -> 60000000
  0x1189bc  P1-B: drive-off skip (beq -> uncond b 0x8001d9c8)   419e000c -> 4800000c
  0x118ad8  +0x30 PCI power-on  -> real impl                     38600001 -> 480003f4
  0x118ae0  +0x38 PCI power-off -> real impl                     38600001 -> 48000384
  0x118ae8  +0x40 bd-drive setup A -> real impl                  38600000 -> 4800032c
  0x118af0  +0x48 bd-drive setup B -> real impl                  38600000 -> 480002c4

usage: python scratch/apply_round4_lever.py apply|revert
"""
import sys
import urllib.request

sys.path.insert(0, 'tools')
from dump_lv1_window import peek_lv1, parse_view

HOST = '192.168.0.169'

POKES = [
    (0x118994, 0x60000000, 0x419c001c, 'AUTH gate NOP (blt cr7 -> nop)'),
    (0x1189bc, 0x4800000c, 0x419e000c, 'P1-B drive-off skip (beq -> uncond b)'),
    (0x118ad8, 0x480003f4, 0x38600001, '+0x30 PCI power-on -> real impl'),
    (0x118ae0, 0x48000384, 0x38600001, '+0x38 PCI power-off -> real impl'),
    (0x118ae8, 0x4800032c, 0x38600000, '+0x40 bd-drive setup A -> real impl'),
    (0x118af0, 0x480002c4, 0x38600000, '+0x48 bd-drive setup B -> real impl'),
    (0x119334, 0x60000000, 0x7c004838, 'C ability-strip NOP (keep SW-class authority)'),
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
        print('0x%08x %-40s %08x -> %08x (rc=%s, readback %08x) %s'
              % (a, label, before, target, rc, after,
                 'OK' if after == target else '!! MISMATCH'))
        if after != target:
            print('ABORT: readback mismatch; console state uncertain')
            return 2
    print('%s complete, all %d verified' % (mode, len(POKES)))
    return 0


sys.exit(main())
