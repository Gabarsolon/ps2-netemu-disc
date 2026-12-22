#!/usr/bin/env python3
"""Round-8 step-3 rework: final trampoline build + decode verification (capstone).

Mechanism A: flip LV2 sys_sm_shutdown's op (r31) from 0x8204 to 0x8202 for the native
PS2-disc launch, so the request reaches the SM/LPAR construction as selector 2.

Sources of truth (project-internal):
  local_only/p16_service_context/lv2_kernel.elf  (base 0x8000000000000000)
  local_only/stage2.cex                         (live base 0x520000; file off = live - 0x520000)
"""
import struct

import capstone

LV2 = r"C:\Users\remus\ps2-netemu-disc\local_only\p16_service_context\lv2_kernel.elf"
STAGE2 = r"C:\Users\remus\ps2-netemu-disc\local_only\stage2.cex"
LV2B = 0x8000000000000000
OFF0 = 0x10000
S2BASE = 0x520000

HOOK = 0xA944   # 'mr r31,r3'  -> replaced by 'b TRAMP'
NEXT = 0xA948   # 'mr r28,r4'  -> resume
SEL = 0xAA68    # selector transmitted (r31 & 0xFF) on BOTH size paths
CONV = 0xAAB00  # size!=0 path rejoins the selector send

d = open(LV2, "rb").read()
seg = d[OFF0:OFF0 + 0x352230]
md = capstone.Cs(capstone.CS_ARCH_PPC, capstone.CS_MODE_64 | capstone.CS_MODE_BIG_ENDIAN)
md.skipdata = True
insns = list(md.disasm(seg, LV2B))
by = {i.address: i for i in insns}


def W(va):
    return struct.unpack_from(">I", d, va - LV2B + OFF0)[0]


def at(va):
    i = by[va]
    return "%s %s %s" % (i.mnemonic, i.op_str, "")


print("=== pinned sites (poke.lv2 addresses) ===")
for nm, va in (("r31 <- op", HOOK), ("r28 <- lpar_parameter", NEXT), ("sector send: selector", SEL)):
    i = by[LV2B + va]
    print("  %-24s 0x%08x  %08x  %s %s" % ("poke.lv2?%x" % va, va, W(LV2B + va), i.mnemonic, i.op_str))
i = by[LV2B + CONV]
print("  %-24s 0x%08x  %08x  %s %s" % ("poke.lv2?%x" % CONV, CONV, W(LV2B + CONV), i.mnemonic, i.op_str))

# ---------------------------------------------------------------- encoders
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
    return (31 << 26) | (rd << 16) | (rs << 21) | (31 << 11) | (444 << 1)


def cmp(crd, ra, rb):
    return (31 << 26) | (crd << 23) | (ra << 16) | (rb << 11) | 0


def mr6_r31():
    """Cobra's kernel_patches entry { shutdown_patch_offset, MR(R6, R31) }."""
    return mr(6, 31)


# ---------------------------------------------------------------- trampoline
TRAMP = 0x537770   # 0x1c90-byte zero run inside stage2's mapped image (file 0x17770)
NEED = 36
s2 = open(STAGE2, "rb").read()
o = TRAMP - S2BASE
assert s2[o:o + NEED] == b"\x00" * NEED, "landing zone not zero in the stage2 image"
# extent of the zero run
j = o
while j < len(s2) and s2[j] == 0:
    j += 1
print("\n=== landing zone ===")
print("  live 0x%08x (stage2 file 0x%x): %d bytes zero required, zero-run extent 0x%x..0x%x (0x%x B)"
      % (TRAMP, o, NEED, TRAMP, S2BASE + j, j - o))

# 9 instructions / 36 bytes
prog = [
    (li(31, 0) | ori(31, 31, 0) if False else mr(31, 3), "mr r31,r3                (DISPLACED original)"),
    (li(11, 0), "li r11,0"),
    (ori(11, 11, 0x8204), "ori r11,r11,0x8204"),
    (cmp(7, 3, 11), "cmpd cr7,r3,r11"),
    (bc(4, 30, TRAMP + 32, TRAMP + 16), "bne cr7.EQ -> 0x%x (leave r31 as stock)" % (TRAMP + 32)),
    (li(11, 0), "li r11,0"),
    (ori(11, 11, 0x8202), "ori r11,r11,0x8202"),
    (mr(31, 11), "mr r31,r11               (FLIP r31 = 0x8202)"),
    (b(NEXT, TRAMP + 32), "b 0x%x (resume after displaced word)" % NEXT),
]
assert len(prog) == 9
hook_word = b(TRAMP, HOOK)
print("\n=== hook word ===")
print("  poke.lv2?%x=%08x      (was %08x  'mr r31,r3')" % (HOOK, hook_word, mr(31, 3)))
print("\n=== trampoline body (poke.lv2, 8-byte words) ===")
for i in range(0, len(prog), 2):
    va = TRAMP + 4 * i
    a = prog[i][0]
    c = prog[i + 1][0] if i + 1 < len(prog) else 0x60000000
    print("  poke.lv2?%x=%08x%08x   # [%d] %s | [%d] %s" % (va, a, c, i, prog[i][1], i + 1, prog[i + 1][1] if i + 1 < len(prog) else "nop"))

# ---------------------------------------------------------------- decode-back
print("\n=== decode-back verification (capstone, live VAs) ===")
raw = bytearray()
for w, _ in prog:
    raw += struct.pack(">I", w)
ok = True
for i in md.disasm(bytes(raw), LV2B + TRAMP):
    exp = prog[(i.address - LV2B - TRAMP) // 4][1]
    good = exp.split()[0].split(",")[0].strip() in (i.mnemonic + " " + i.op_str) or exp.split(" ")[0] == i.mnemonic
    print("  0x%08x: %08x  %-34s %s" % (i.address - LV2B, int.from_bytes(i.bytes, "big"), 
                                        "%s %s" % (i.mnemonic, i.op_str), "OK" if good else "CHECK: " + exp))
    ok &= good
for i in md.disasm(struct.pack(">I", hook_word), LV2B + HOOK):
    print("  0x%08x: %08x  %s %s" % (i.address - LV2B, hook_word, i.mnemonic, i.op_str))
tgt = HOOK + ((hook_word & 0x03FFFFFC) - 0x4000000 if hook_word & 0x02000000 else hook_word & 0x03FFFFFC)
print("  hook target = 0x%x  (expect tramp 0x%x)  %s" % (tgt, TRAMP, "OK" if tgt == TRAMP else "FAIL"))

# ---------------------------------------------------------------- Cobra's own patch
print("\n=== Cobra kernel_patches entry for this function ===")
pat = mr6_r31()
print("  MR(R6,R31) = %08x (%s)" % (pat, "mr r6,r31"))
pp = struct.pack(">I", pat)
pos = [k for k in range(0, len(s2) - 8, 4) if s2[k:k + 4] == pp]
print("  occurrences in stage2.cex image: %d  (file offsets %s)" % (len(pos), [hex(p) for p in pos[:6]]))
for p in pos[:4]:
    off = struct.unpack_from("<I", s2, p - 4)[0] if p >= 4 else None
    print("    entry candidate: live 0x%x -> patched word %08x ; preceding word %s"
          % (off or 0, pat, hex(off) if off else "?"))