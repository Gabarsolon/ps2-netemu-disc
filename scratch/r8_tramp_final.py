#!/usr/bin/env python3
"""Round-8 step-3 rework: FINAL trampoline build + capstone decode-back.

Mechanism A: flip LV2 sys_sm_shutdown's op (r31) 0x8204 -> 0x8202 at poke.lv2 0xA944,
so the native PS2-disc launch (Cobra's boot-time ps2tonet VSH patch) reaches the
System Manager / LPAR construction as selector 2.

Hook site    : poke.lv2 0x0000A944  'mr r31,r3'   (r31 = op = arg1)
Resume       : poke.lv2 0x0000A948  'mr r28,r4'   (r28 = lpar_parameter = arg2)
Trampoline   : poke.lv2 0x0053BD00  (10 words / 40 bytes; must peek-verify zero)
"""
import struct

import capstone

LV2 = r"C:\Users\remus\ps2-netemu-disc\local_only\p16_service_context\lv2_kernel.elf"
STAGE2 = r"C:\Users\remus\ps2-netemu-disc\local_only\stage2.cex"
LV2B = 0x8000000000000000
OFF0 = 0x10000

HOOK = 0xA944
NEXT = 0xA948
TRAMP = 0x53BD00
NWORDS = 10

d = open(LV2, "rb").read()
seg = d[OFF0:OFF0 + 0x352230]
md = capstone.Cs(capstone.CS_ARCH_PPC, capstone.CS_MODE_64 | capstone.CS_MODE_BIG_ENDIAN)
md.skipdata = True
all_i = list(md.disasm(seg, LV2B))
by = {i.address: i for i in all_i}


def W(va):
    return struct.unpack_from(">I", d, va + OFF0)[0]


_cache = {}


def dis(va):
    if va not in _cache:
        _cache[va] = list(md.disasm(d[va + OFF0:va + OFF0 + 4], va))[0]
    return _cache[va]


print("=== pinned live words (before patch) ===")
for va, note in ((HOOK, "r31 <- op"), (NEXT, "r28 <- lpar_parameter"),
                 (0xA94C, "r30 <- parameter_size"),
                 (0xAA5C, "cmpwi cr7,r30,0  (zero test on size)"),
                 (0xAA04, "cmpldi cr4,r30,0x600 (size bound)"),
                 (0xAA68, "rldicl r4,r31,0x38,0x38 (selector byte -> SM obj)"),
                 (0xAA78, "clrldi r4,r31,0x38 (selector byte -> SM obj)"),
                 (0xAAD8, "mr r6,r30 (size into SM send)")):
    i = dis(va)
    print("  poke.lv2?%-6s %08x  %-42s <- %s" % (("%x" % va), W(va), "%s %s" % (i.mnemonic, i.op_str), note))

# ----------------------------------------------------------------- encoders
def b(target, here):
    dd = target - here
    assert dd % 4 == 0 and -0x2000000 <= dd < 0x2000000, (hex(dd),)
    return (18 << 26) | (dd & 0x03FFFFFC)


def bc(bo, bi, target, here):
    dd = target - here
    assert dd % 4 == 0 and -0x8000 <= dd <= 0x7FFC, (hex(dd),)
    return (16 << 26) | (bo << 21) | (bi << 16) | (dd & 0xFFFC)


def li(rt, s):
    assert -0x8000 <= s <= 0x7FFF
    return (14 << 26) | (rt << 16) | (s & 0xFFFF)


def ori(rs, ra, u):
    return (24 << 26) | (rs << 21) | (ra << 16) | (u & 0xFFFF)


def mr(rd, rs):
    return (31 << 26) | (rs << 21) | (rd << 16) | (rs << 11) | (444 << 1)


def cmpw(crd, ra, rb):
    return (31 << 26) | (crd << 23) | (ra << 16) | (rb << 11) | 0


# ----------------------------------------------------------------- trampoline
# 0: displaced original  (always executes -> stock path preserved)
# 1: li r11,0            2: ori r11,r11,0x8204
# 3: cmpw cr7,r3,r11     4: bne cr7 -> word 8 (not the native op: leave stock)
# 5: li r11,0            6: ori r11,r11,0x8202
# 7: mr r31,r11          (FLIP)
# 8: b NEXT              9: nop
prog = [
    mr(31, 3),                          # 0  mr r31,r3                (DISPLACED)
    li(11, 0),                          # 1  li r11,0
    ori(11, 11, 0x8204),                # 2  ori r11,r11,0x8204
    cmpw(7, 3, 11),                     # 3  cmpw cr7,r3,r11
    bc(4, 30, TRAMP + 32, TRAMP + 16),   # 4  bne cr7 -> 0x53BD20 (stock path)
    li(11, 0),                          # 5
    ori(11, 11, 0x8202),                # 6
    mr(31, 11),                         # 7  mr r31,r11   (FLIP r31 = 0x8202)
    b(NEXT, TRAMP + 32),                # 8  b 0x0000A948 (resume after displaced word)
    0x60000000,                         # 9  nop
]
assert len(prog) == NWORDS
hook_word = b(TRAMP, HOOK)

print("\n=== MECHANISM A: op flip ===")
print("hook   : http://192.168.0.169/poke.lv2?%x=%08x      (was %08x  'mr r31,r3')"
      % (HOOK, hook_word, mr(31, 3)))
print("tramp : %d words / %d bytes at poke.lv2 0x%08x" % (NWORDS, 4 * NWORDS, TRAMP))
print("poke.lv2 writes (8-byte words):")
for i in range(0, NWORDS, 2):
    va = TRAMP + 4 * i
    hx = "%08x%08x" % (prog[i], prog[i + 1] if i + 1 < NWORDS else 0x60000000)
    print("  http://192.168.0.169/poke.lv2?%x=%s" % (va, hx))

# ----------------------------------------------------------------- decode-back
print("\n=== capstone decode-back of the trampoline ===")
ok = True
for i in range(NWORDS):
    va = TRAMP + 4 * i
    w = prog[i]
    got = list(md.disasm(struct.pack(">I", w), va))[0]
    print("  0x%08x: %08x   %s %s" % (va, w, got.mnemonic, got.op_str))
for w, va in ((hook_word, HOOK),):
    got = list(md.disasm(struct.pack(">I", w), va))[0]
    print("  hook 0x%08x: %08x   %s %s" % (va, w, got.mnemonic, got.op_str))
    tgt = va + ((w & 0x03FFFFFC) - 0x4000000 if w & 0x02000000 else w & 0x03FFFFFC)
    print("     -> 0x%x  (expect tramp 0x%x)  %s" % (tgt, TRAMP, "OK" if tgt == TRAMP else "FAIL"))

w = prog[4]
dd = (w & 0xFFFC) - 0x10000 if (w & 0x8000) else w & 0xFFFC
print("  bne@0x%08x -> 0x%x  (expect stock-path word 0x%08x)  %s"
      % (TRAMP + 16, TRAMP + 16 + dd, TRAMP + 32, "OK" if TRAMP + 16 + dd == TRAMP + 32 else "FAIL"))
w = prog[8]
li = (w & 0x03FFFFFC) - 0x4000000 if w & 0x02000000 else (w & 0x03FFFFFC)
print("  b@0x%08x     -> 0x%x  (expect resume 0x%x)  %s"
      % (TRAMP + 32, TRAMP + 32 + li, NEXT, "OK" if TRAMP + 32 + li == NEXT else "FAIL"))

# ----------------------------------------------------------------- landing zone
print("\n=== landing-zone / segment sanity ===")
s2 = open(STAGE2, "rb").read()
live_end = 0x520000 + (len(s2) - (len(s2) - next((k for k in range(len(s2) - 1, -1, -1) if s2[k] != 0), -1) - 1) if True else 0)
lastnz = next(k for k in range(len(s2) - 1, -1, -1) if s2[k] != 0)
print("  stage2 image: %d bytes; last non-zero file 0x%x -> live 0x%x" % (len(s2), lastnz, 0x520000 + lastnz))
print("  trampoline 0x%08x is %s the stage2 file image" %
      (TRAMP, "INSIDE" if TRAMP < 0x520000 + lastnz else "PAST (bss/alignment beyond file image - requires zero preflight)"))
print("  fallback in-image zero run: live 0x00537770..0x00539400 (0x1c90 B, file 0x17770..0x19400)")