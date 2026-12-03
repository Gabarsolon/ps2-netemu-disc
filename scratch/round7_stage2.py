#!/usr/bin/env python3
"""Round-7: verify local stage2.cex matches the live LV2 Cobra region and
map the shutdown_copy_params_patched hook entry (LV2 0x5308B0 -> file 0x108B0).
Read-only, offline."""
import struct
from pathlib import Path

ROOT = Path(r"C:\Users\remus\ps2-netemu-disc")
cex = (ROOT / "local_only/stage2.cex").read_bytes()
print("stage2.cex size:", hex(len(cex)))
BASE = 0x520000
OFF = 0x108B0  # 0x5308B0 - 0x520000
sig = cex[OFF:OFF + 16]
print("bytes @file 0x108B0 (live 0x5308B0):", sig.hex(" "))
print("expected signature             : 81 29 00 00 3d 29 ff ff 39 29 00 a0 2b 89 00 01")


def W(i):
    return struct.unpack_from(">I", cex, i)[0]


print("\n--- words 0x108B0..0x109C0 (live 0x5308B0..0x5309C0) ---")
for i in range(OFF, OFF + 0x110, 4):
    va = BASE + i
    print("  0x%08x (file 0x%05x): %08x" % (va, i, W(i)))

# minimal decoder for the forms we care about
print("\n--- decoded (li/cmpdi/cmpwi/branch hints) ---")
for i in range(OFF, OFF + 0x110, 4):
    va = BASE + i
    w = W(i)
    op = w >> 26
    d = None
    if op == 14:  # addi rD,rA,SIMM
        rt, ra = (w >> 16) & 31, (w >> 21) & 31
        imm = w & 0xFFFF
        simm = imm - 0x10000 if imm & 0x8000 else imm
        if ra == 0:
            d = "li r%d,%d (0x%x)" % (rt, simm, simm & 0xFFFF)
        else:
            d = "addi r%d,r%d,%d" % (rt, ra, simm)
    elif op == 15:  # addis
        rt, ra = (w >> 16) & 31, (w >> 21) & 31
        imm = w & 0xFFFF
        if ra == 0:
            d = "lis r%d,0x%x" % (rt, imm)
    elif op == 24:  # ori
        rs, ra = (w >> 21) & 31, (w >> 16) & 31
        d = "ori r%d,r%d,0x%x" % (ra, rs, w & 0xFFFF)
    elif op == 7:  # mulli
        pass
    elif op == 11:  # cmpwi
        rt = (w >> 16) & 31
        crd = (w >> 23) & 7
        simm = (w & 0xFFFF) - 0x10000 if (w & 0xFFFF) & 0x8000 else (w & 0xFFFF)
        d = "cmpwi cr%d,r%d,%d (0x%x)" % (crd, rt, simm, w & 0xFFFF)
    elif op == 10:  # cmplwi
        rt = (w >> 16) & 31
        crd = (w >> 23) & 7
        d = "cmplwi cr%d,r%d,0x%x" % (crd, rt, w & 0xFFFF)
    elif op == 16:  # bc
        bo = (w >> 21) & 31
        bi = (w >> 16) & 31
        bd = w & 0xFFFC
        sbd = bd - 0x10000 if bd & 0x8000 else bd
        d = "bc %d,%d,0x%x (->0x%x)" % (bo, bi, bd, va + sbd)
    elif op == 18:  # b
        li = w & 0x3FFFFFC
        sli = li - 0x4000000 if li & 0x2000000 else li
        d = "b 0x%x" % (va + sli)
    elif op == 19:  # bl
        li = w & 0x3FFFFFC
        sli = li - 0x4000000 if li & 0x2000000 else li
        d = "bl 0x%x" % (va + sli)
    elif op == 31 and ((w >> 1) & 0x3FF) == 0:  # cmpw
        d = "cmpw cr%d,r%d,r%d" % ((w >> 23) & 7, (w >> 16) & 31, (w >> 21) & 31)
    elif op == 31 and ((w >> 1) & 0x1F) == 0 and (w & 1) == 0 and ((w >> 6) & 0x1FF) == 0x188:  # stb approx
        pass
    if d:
        print("  0x%08x: %08x  %s" % (va, w, d))