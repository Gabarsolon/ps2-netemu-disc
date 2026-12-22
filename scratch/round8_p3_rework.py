#!/usr/bin/env python3
"""Round-8 step-3 rework: build + decode-verify the selector-flip injection.

Hook site : live LV2 0x00530830 (Cobra shutdown_copy_params_patched, op compare)
Trampoline: live LV2 0x0053BE00 (poke-verify zero/free first)

Effect: when the VSH issues the NATIVE 0x8204 launch, rewrite r31 (op) 0x8204 -> 0x8202
        so Cobra takes its own 0x8202 / soft branch. Every other op falls through
        bit-identically (fail-open). r31/r11/r0 are registers only; no memory is written.

Register state at 0x00530830 (decoded from local_only/stage2.cex, LV2 base 0x520000):
    r31 = op, r30 = kernel param block (argp), r29 = user block (argp_user),
    r5  = size (args) -- consumed ONLY by copy_from_user at 0x00530804, dead afterwards.
    r11 is scratch (OPD arg) reloaded by every bctrl, so it is dead at the hook.

No dcbf/icbi in this trampoline: the proven single-word hook pokes
(tools/patch_lv2_cobra.py) execute correctly with no flush, and
docs/P18_SS_SERVER3_HARDWARE_AUTH.md:119 records a console halt from a dcbf on a
badly-derived address.
"""
HOOK = 0x00530830      # stock word 60008202  (ori r0,r0,0x8202)
RET = 0x00530834       # resume: the displaced ori has run, continue at the original cmpd
TRAMP = 0x0053BE00     # must peek-verify zero before use

DISP = TRAMP + 0x18    # the displaced stock instruction (both paths converge here)


# ---- D-form: opcode(6) | rD(21-25) | rA(16-20) | imm(16) ----
def addi(rt, ra, simm):
    assert -0x8000 <= simm <= 0x7FFF
    return (14 << 26) | (rt << 21) | (ra << 16) | (simm & 0xFFFF)


def li(rt, simm):
    return addi(rt, 0, simm)            # li rD,simm == addi rD,r0,simm


def ori(rt, ra, imm):
    return (24 << 26) | (rt << 21) | (ra << 16) | imm


# ---- B-form branch conditional ----
def bc(bo, bi, target, here):
    d = target - here
    assert d % 4 == 0 and -0x8000 <= d <= 0x7FFC
    return (16 << 26) | (bo << 21) | (bi << 16) | (d & 0xFFFC)


def b(target, here):
    d = target - here
    assert d % 4 == 0 and -0x2000000 <= d < 0x2000000
    return (18 << 26) | (d & 0x03FFFFFC)


# ---- X-form ----
def cmpw(crd, ra, rb):
    return (31 << 26) | (crd << 23) | (ra << 16) | (rb << 11)


# ---- X-form ----
def cmpw(crd, ra, rb):
    return (31 << 26) | (crd << 23) | (ra << 16) | (rb << 11)


def cmpd(crd, ra, rb):
    # cmpd crD,RA,RB : opcode 31, L bit (bit 21) = 1. Mirrors the stock
    # `7fbf0000  cmpd cr7, r31, r0` at 0x00530834.
    return (31 << 26) | (crd << 23) | (0x20 << 16) | (ra << 16) | (rb << 11)


R11, R31 = 0, 31

words = []             # (label, word) -- order is the emit order


def emit(label, w):
    words.append((label, w))


emit("li   r11, 0", li(11, 0))                                    # +0x00  idx0
emit("ori  r11, r11, 0x8204      (materialise the native op)", ori(11, 11, 0x8204))  # +0x04 idx1
emit("cmpd cr7, r31, r11         (test op)", cmpd(7, R31, 11))    # +0x08  idx2
emit("bne  cr7 -> DISP           (any other op: bit-identical)", bc(4, 30, DISP, TRAMP + 0x0C))  # +0x0C idx3
emit("li   r31, 0", li(R31, 0))                                    # +0x10  idx4
emit("ori  r31, r31, 0x8202      (r31 <= selector 2)", ori(R31, R31, 0x8202))  # +0x14 idx5
# DISP @ +0x18 : the displaced stock instruction, then resume
emit("DISPLACED ori r0,r0,0x8202", ori(0, 0, 0x8202))              # +0x18  idx6
emit("b 0x00530834               (resume at the original cmpd)", b(RET, TRAMP + 0x1C))  # +0x1C idx7

hook_word = b(TRAMP, HOOK)

print("hook word @ 0x%08x = %08x   (replaces 60008202)" % (HOOK, hook_word))
print("trampoline @ 0x%08x  (%d words / %d bytes):" % (TRAMP, len(words), 4 * len(words)))
for i, (label, w) in enumerate(words):
    print("  0x%08x: %08x   %s" % (TRAMP + 4 * i, w, label))
print("trampoline ends at 0x%08x" % (TRAMP + 4 * len(words)))
print("\nlabel DISP = 0x%08x (idx %d)" % (DISP, [k for k, (_, w) in enumerate(words) if w == words[6][1]][0] if False else 6))

import capstone

md = capstone.Cs(capstone.CS_ARCH_PPC, capstone.CS_MODE_64 | capstone.CS_MODE_BIG_ENDIAN)
md.skipdata = True

print("\n=== decode-back check (capstone) ===")
ok = True
for i, (label, w) in enumerate(words):
    va = TRAMP + 4 * i
    dec = list(md.disasm(w.to_bytes(4, "big"), va))
    good = len(dec) == 1
    ok &= good
    print("  0x%08x: %08x  %-46s %s" % (va, w,
          " ".join(x.mnemonic + " " + x.op_str for x in dec) or "??", "OK" if good else "FAIL"))
md_h = list(md.disasm(hook_word.to_bytes(4, "big"), HOOK))
ok &= len(md_h) == 1
print("  0x%08x: %08x  %-46s %s" % (HOOK, hook_word,
      " ".join(x.mnemonic + " " + x.op_str for x in md_h) or "??", "OK" if len(md_h) == 1 else "FAIL"))

print("\nbranch-target verification:")
checks = [(3, "bne", DISP), (7, "b", RET)]
for idx, name, want in checks:
    va = TRAMP + 4 * idx
    dec = list(md.disasm(words[idx][1].to_bytes(4, "big"), va))
    print("  %-3s @0x%08x -> %-22s  (want 0x%08x)  %s"
          % (name, va, dec[0].op_str, want, "OK" if ("0x%08x" % want)[-8:] in dec[0].op_str else "CHECK"))
dec_h = list(md.disasm(hook_word.to_bytes(4, "big"), HOOK))
print("  %-3s @0x%08x -> %-22s  (want 0x%08x)  %s"
      % ("hook", HOOK, dec_h[0].op_str, TRAMP, "OK" if ("0x%08x" % TRAMP)[-8:] in dec_h[0].op_str else "CHECK"))

print("\nALL ENCODINGS DECODED:", ok)
print("\nbytes for poke.lv2 (8-byte words, trampoline):")
for i in range(0, len(words), 2):
    va = TRAMP + 4 * i
    hx = "%08x%08x" % (words[i][1], words[i + 1][1]) if i + 1 < len(words) else "%08x00000000" % words[i][1]
    print("  http://192.168.0.169/poke.lv2?%x=%s" % (va, hx))
print("\nrevert (zero the trampoline, 8-byte words):")
for i in range(0, len(words) + 2, 2):
    va = TRAMP + 4 * i
    print("  http://192.168.0.169/poke.lv2?%x=0000000000000000" % va)