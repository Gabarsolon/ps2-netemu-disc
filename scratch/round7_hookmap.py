#!/usr/bin/env python3
"""Round-7: map shutdown_copy_params_patched in stage2.cex.
Find the function prologue (entry) and the param==0x8202/0x8204 compares.
Decoded range: LV2 0x530700..0x530D00 (file 0x108700-0x520000+... i.e. file off 0x108700-0x520000 = 0xE8700? no).
file off = lv2 - 0x520000.
"""
import struct
from pathlib import Path

ROOT = Path(r"C:\Users\remus\ps2-netemu-disc")
cex = (ROOT / "local_only/stage2.cex").read_bytes()
BASE = 0x520000
LO, HI = 0x530700, 0x530D00


def W(va):
    off = va - BASE
    return struct.unpack_from(">I", cex, off)[0]


CR = "cr%d" 


def dec(va):
    w = W(va)
    op = w >> 26
    s = ""
    if op == 18:
        li = w & 0x3FFFFFC
        sli = li - 0x4000000 if li & 0x2000000 else li
        s = "b 0x%x" % (va + sli)
    elif op == 16:
        bo, bi = (w >> 21) & 31, (w >> 16) & 31
        bd = w & 0xFFFC
        sbd = bd - 0x10000 if bd & 0x8000 else bd
        cond = {12: "beq", 4: "bne", 8: "blt", 12: "beq", 0: "bf"}.get(bo, "bc%d" % bo)
        crf = bi // 4
        bit = "LT GT EQ SO".split()[bi % 4]
        s = "%s %s.%s -> 0x%x" % (cond, "cr%d" % crf, bit, va + sbd)
    elif op == 19:
        li = w & 0x3FFFFFC
        sli = li - 0x4000000 if li & 0x2000000 else li
        s = "bl 0x%x" % (va + sli)
    elif op == 14:
        rt, ra = (w >> 16) & 31, (w >> 21) & 31
        imm = w & 0xFFFF
        simm = imm - 0x10000 if imm & 0x8000 else imm
        s = ("li r%d,%d" % (rt, simm)) if ra == 0 else ("addi r%d,r%d,%d" % (rt, ra, simm))
    elif op == 15:
        rt = (w >> 16) & 31
        imm = w & 0xFFFF
        s = "lis r%d,0x%x" % (rt, imm)
    elif op == 24:
        rs, ra = (w >> 21) & 31, (w >> 16) & 31
        s = "ori r%d,r%d,0x%x" % (ra, rs, w & 0xFFFF)
    elif op == 11:
        rt = (w >> 16) & 31
        crd = (w >> 23) & 7
        imm = w & 0xFFFF
        simm = imm - 0x10000 if imm & 0x8000 else imm
        if imm in (0x8201, 0x8202, 0x8203, 0x8204):
            s = "*** cmpwi cr%d,r%d,0x%x ***" % (crd, rt, imm)
        else:
            s = "cmpwi cr%d,r%d,%d" % (crd, rt, simm)
    elif op == 10:
        rt = (w >> 16) & 31
        crd = (w >> 23) & 7
        s = "cmplwi cr%d,r%d,0x%x" % (crd, rt, w & 0xFFFF)
    elif op == 7:
        rt, ra = (w >> 16) & 31, (w >> 21) & 31
        s = "mulli r%d,r%d,0x%x" % (rt, ra, w & 0xFFFF)
    elif op == 31:
        xo = (w >> 1) & 0x3FF
        rt, ra, rb = (w >> 21) & 31, (w >> 16) & 31, (w >> 11) & 31
        crd = (w >> 23) & 7
        names = {0: ("cmp", "cr%d,r%d,r%d"), 32: ("cmpl", "cr%d,r%d,r%d"), 413: ("srdi", "r%d,r%d,%d")}
        if xo in (0, 32):
            s = "%s %s" % (names[xo][0], names[xo][1] % (crd, ra, rb))
        elif xo == 413 and (w & 1) == 0:
            s = "srdi r%d,r%d,%d" % (ra, rb, (w >> 11) & 63)
    elif op == 37:  # stwu
        s = "stwu r%d,%d(r%d)" % ((w >> 21) & 31, (w & 0xFFFF) - 0x10000 if (w & 0xFFFF) & 0x8000 else w & 0xFFFF, (w >> 16) & 31)
    elif op == 54:  # stfd
        pass
    elif op == 62:  # std
        rs, ra = (w >> 21) & 31, (w >> 16) & 31
        d = w & 0xFFFF
        ds = d - 0x10000 if d & 0x8000 else d
        s = "std r%d,%d(r%d)" % (rs, ds, ra)
    elif op == 58:  # ld
        rt, ra = (w >> 21) & 31, (w >> 16) & 31
        d = w & 0xFFFF
        ds = d - 0x10000 if d & 0x8000 else d
        s = "ld r%d,%d(r%d)" % (rt, ds, ra)
    elif op == 32:  # lwz
        rt, ra = (w >> 21) & 31, (w >> 16) & 31
        d = w & 0xFFFF
        ds = d - 0x10000 if d & 0x8000 else d
        s = "lwz r%d,%d(r%d)" % (rt, ds, ra)
    elif op == 34:  # lbz
        rt, ra = (w >> 21) & 31, (w >> 16) & 31
        d = w & 0xFFFF
        ds = d - 0x10000 if d & 0x8000 else d
        s = "lbz r%d,%d(r%d)" % (rt, ds, ra)
    elif op == 38:  # stb
        rs, ra = (w >> 21) & 31, (w >> 16) & 31
        s = "stb r%d,%d(r%d)" % (rs, w & 0xFFFF, ra)
    elif op == 36:  # stw
        rs, ra = (w >> 21) & 31, (w >> 16) & 31
        s = "stw r%d,%d(r%d)" % (rs, w & 0xFFFF, ra)
    elif op == 44:  # sth
        rs, ra = (w >> 21) & 31, (w >> 16) & 31
        s = "sth r%d,%d(r%d)" % (rs, w & 0xFFFF, ra)
    return w, s


print("=== annotated 0x530700..0x530900 (find entry + param compares) ===")
for va in range(LO, 0x530900, 4):
    w, s = dec(va)
    if s or va in (0x5308b0,):
        print("  0x%08x: %08x  %s" % (va, w, s))