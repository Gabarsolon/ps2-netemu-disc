#!/usr/bin/env python3
"""Round-7 P3: build + verify (by re-decoding) the optional param fix-up trampoline.

Hook site : live LV2 0x00530830 (Cobra shutdown_copy_params_patched, param compare:
            ori r0,r0,0x8202 ; cmp cr7,r31,r0 ; beq cr7 -> 0x00530c40)
Trampoline: live LV2 0x0053BD00 (must peek-verify zero/free first)
Effect    : when param == 0x8202 (the P3 launch after the VSH revert), fix the kernel
            param block (r30) in place: buf[8]=3, "--COBRA--" at +9 (NUL at +0x12),
            memcpy(buf+0x2A, buf+0x118, 6). Everything else falls through untouched.
"""
import struct

HOOK = 0x00530830
TRAMP = 0x0053BD00
RET = 0x00530834  # resume: the displaced ori has run, continue at the original cmp


def li(rt, simm):
    assert -0x8000 <= simm <= 0x7FFF
    return (14 << 26) | (rt << 16) | (simm & 0xFFFF)


def lis(rt, imm):
    return (15 << 26) | (rt << 21) | (rt << 16) | imm


def ori(ra, rs, imm):
    return (24 << 26) | (rs << 21) | (ra << 16) | imm


def stw(rs, ra, d):
    return (36 << 26) | (rs << 21) | (ra << 16) | (d & 0xFFFF)


def sth(rs, ra, d):
    return (44 << 26) | (rs << 21) | (ra << 16) | (d & 0xFFFF)


def stb(rs, ra, d):
    return (38 << 26) | (rs << 21) | (ra << 16) | (d & 0xFFFF)


def ld(rt, ra, d):
    return (58 << 26) | (rt << 21) | (ra << 16) | (d & 0xFFFF)


def cmpw(crd, ra, rb):
    return (31 << 26) | (crd << 23) | (ra << 16) | (rb << 11)


def bc(bo, bi, target, here):
    d = target - here
    assert d % 4 == 0 and -0x8000 <= d <= 0x7FFC
    return (16 << 26) | (bo << 21) | (bi << 16) | (d & 0xFFFC)


def b(target, here):
    d = target - here
    assert d % 4 == 0 and -0x2000000 <= d < 0x2000000
    return (18 << 26) | (d & 0x03FFFFFC)


def dcbf(ra, rb):
    return (31 << 26) | (ra << 16) | (rb << 11) | (86 << 1)


def icbi(ra, rb):
    return (31 << 26) | (ra << 16) | (rb << 11) | (982 << 1)


SYNC = 0x4C00012C
ISYNC = 0x4C00012C
SYNC = 0x4C00012C
ISYNC = 0x4E00012C

R11, R30, R0, R31 = 11, 30, 0, 31

words = []  # (label, word)


def emit(label, w):
    words.append((label, w))


emit("lis r11,0x8202", lis(R11, 0x8202))
emit("cmpw cr7,r31,r11", cmpw(7, R31, R11))
emit("beq cr7 -> FIXUP", bc(12, 30, TRAMP + 0x18, TRAMP + 0x08))
emit("lis r11,0x8204", lis(R11, 0x8204))
emit("cmpw cr7,r31,r11", cmpw(7, R31, R11))
emit("bne cr7 -> OUT (not the P3 launch)", bc(4, 30, TRAMP + 0x70, TRAMP + 0x14))
# FIXUP @ TRAMP+0x18
emit("li r11,3", li(R11, 3))
emit("stb r11,8(r30)", stb(R11, R30, 8))
emit("lis r11,0x2d2d ('--')", lis(R11, 0x2D2D))
emit("ori r11,r11,0x434f ('CO')", ori(R11, R11, 0x434F))
emit("stw r11,9(r30)", stw(R11, R30, 9))
emit("lis r11,0x4252 ('BR')", lis(R11, 0x4252))
emit("ori r11,r11,0x412d ('A-')", ori(R11, R11, 0x412D))
emit("stw r11,13(r30)", stw(R11, R30, 13))
emit("li r11,0x2d ('-')", li(R11, 0x2D))
emit("stb r11,17(r30)", stb(R11, R30, 17))
emit("li r11,0 (NUL)", li(R11, 0))
emit("stb r11,18(r30)", stb(R11, R30, 18))
emit("ld r11,0x118(r30)", ld(R11, R30, 0x118))
emit("stw r11,0x2a(r30)", stw(R11, R30, 0x2A))
emit("ld r11,0x11c(r30)", ld(R11, R30, 0x11C))
emit("sth r11,0x2e(r30)", sth(R11, R30, 0x2E))
emit("dcbf 0,r30", dcbf(0, R30))
emit("sync", 0x4C00012C)
emit("lis r11,0x5308 (hook addr hi)", lis(R11, 0x5308))
emit("ori r11,r11,0x0830 (hook addr lo)", ori(R11, R11, 0x0830))
emit("icbi 0,r11", icbi(0, R11))
emit("isync", 0x4E00012C)
# OUT @ TRAMP+0x60 : displaced entry instruction, then back
emit("DISPLACED ori r0,r0,0x8202", ori(R0, R0, 0x8202))
emit("b 0x00530834 (resume at cmp)", b(RET, TRAMP + 0x74))

hook_word = b(TRAMP, HOOK)

print("hook word @ 0x%08x = %08x   (replaces 60008202)" % (HOOK, hook_word))
print("trampoline @ 0x%08x:" % TRAMP)
for i, (label, w) in enumerate(words):
    print("  0x%08x: %08x   %s" % (TRAMP + 4 * i, w, label))
print("trampoline ends at 0x%08x (%d bytes)" % (TRAMP + 4 * len(words), 4 * len(words)))

# ---- verify by re-decoding ----
print("\n=== decode-back check ===")
ok = True
for i, (label, w) in enumerate(words):
    va = TRAMP + 4 * i
    op = w >> 26
    d = None
    if op == 15:
        rt = (w >> 16) & 31
        d = "lis r%d,0x%x" % (rt, w & 0xFFFF)
    elif op == 14:
        rt = (w >> 16) & 31
        d = "li r%d,%d" % (rt, w & 0xFFFF if (w & 0xFFFF) < 0x8000 else (w & 0xFFFF) - 0x10000)
    elif op == 24:
        d = "ori r%d,r%d,0x%x" % ((w >> 16) & 31, (w >> 21) & 31, w & 0xFFFF)
    elif op == 36:
        d = "stw r%d,%d(r%d)" % ((w >> 21) & 31, w & 0xFFFF, (w >> 16) & 31)
    elif op == 44:
        d = "sth r%d,%d(r%d)" % ((w >> 21) & 31, w & 0xFFFF, (w >> 16) & 31)
    elif op == 38:
        d = "stb r%d,%d(r%d)" % ((w >> 21) & 31, w & 0xFFFF, (w >> 16) & 31)
    elif op == 58:
        d = "ld r%d,0x%x(r%d)" % ((w >> 21) & 31, w & 0xFFFF, (w >> 16) & 31)
    elif op == 31:
        xo = (w >> 1) & 0x3FF
        if xo == 0:
            d = "cmpw cr%d,r%d,r%d" % ((w >> 23) & 7, (w >> 16) & 31, (w >> 11) & 31)
        elif xo == 86:
            d = "dcbf 0,r%d" % ((w >> 11) & 31)
        elif xo == 982:
            d = "icbi 0,r%d" % ((w >> 11) & 31)
    elif op == 16:
        bo, bi = (w >> 21) & 31, (w >> 16) & 31
        bd = w & 0xFFFC
        sbd = bd - 0x10000 if bd & 0x8000 else bd
        d = "b%s cr%d.%s -> 0x%x" % ("eq" if bo == 12 else ("ne" if bo == 4 else "?"),
                                     bi // 4, ["LT", "GT", "EQ", "SO"][bi % 4], va + sbd)
    elif op == 18 and (w & 3) == 0:
        d = "b 0x%x" % (va + ((w & 0x3FFFFFC) - 0x4000000 if (w & 0x3FFFFFC) & 0x2000000 else (w & 0x3FFFFFC)))
    elif w in (0x4C00012C,):
        d = "sync"
    elif w in (0x4E00012C,):
        d = "isync"
    good = d is not None
    ok &= good
    print("  0x%08x: %08x  %-42s %s" % (va, w, d or "??", "OK" if good else "FAIL"))

print("\nbranch targets:")
beq1 = TRAMP + 0x08
d = words[2][1] & 0xFFFC
print("  beq@0x%08x -> 0x%08x (expect FIXUP 0x%08x)" % (beq1, beq1 + d, TRAMP + 0x18))
bne1 = TRAMP + 0x14
d = words[5][1] & 0xFFFC
print("  bne@0x%08x -> 0x%08x (expect OUT 0x%08x)" % (bne1, bne1 + d, TRAMP + 0x60))
bb = TRAMP + 0x64
li = words[-1][1] & 0x3FFFFFC
print("  b@0x%08x -> 0x%08x (expect 0x%08x)" % (bb, bb + li, RET))
print("  hook b@0x%08x -> 0x%08x (expect 0x%08x)" % (HOOK, HOOK + (hook_word & 0x3FFFFFC), TRAMP))
print("\nALL ENCODINGS DECODED:", ok)
print("bytes for poke.lv2 (8-byte words, trampoline):")
for i in range(0, len(words), 2):
    va = TRAMP + 4 * i
    if i + 1 < len(words):
        hx = "%08x%08x" % (words[i][1], words[i + 1][1])
    else:
        hx = "%08x00000000" % words[i][1]
    print("  http://192.168.0.169/poke.lv2?%x=%s" % (va, hx))