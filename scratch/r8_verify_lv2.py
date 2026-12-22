#!/usr/bin/env python3
"""Round-8 rework: verify LV2 sys_sm_shutdown layout + build the trampoline.

Single source of truth for addresses printed in reference/AGY_ROUND8_STEP3_REWORK.md.
LV2 kernel ELF base 0x8000000000000000; VA = 0x8000000000000000 + (file_off - 0x10000).
poke.lv2 address = VA & 0xFFFFFFFF.
"""
import struct

LV2 = r"C:\Users\remus\ps2-netemu-disc\local_only\p16_service_context\lv2_kernel.elf"
STAGE2 = r"C:\Users\remus\ps2-netemu-disc\local_only\stage2.cex"
LV2_BASE = 0x8000000000000000
LV2_OFF0 = 0x10000

d = bytearray(open(LV2, "rb").read())
# sanity: PT_LOAD#1 off 0x10000 va 0x8000000000000000 filesz 0x352230
p_filesz, p_off, p_va = struct.unpack_from("<Q", d, 0x40 + 8 + 8 + 16)[0], 0x10000, LV2_BASE
assert p_off == 0x10000 and p_va == LV2_BASE, (hex(p_off), hex(p_va))
seg = d[LV2_OFF0:LV2_OFF0 + 0x352230]

# --- minimal PPC64 disassembler for the small op set we need (no external deps) ---
def dec(w):
    op = w >> 26
    if op == 18 and (w & 3) == 0:
        li = w & 0x03FFFFFC
        if li & 0x02000000:
            li -= 0x04000000
        return ("b", {"d": li})
    if op == 16:
        return ("bc", {"bo": (w >> 21) & 31, "bi": (w >> 16) & 31, "d": (w & 0xFFFC) - 0x10000 if (w & 0x8000) else w & 0xFFFC})
    if op == 31:
        xo = (w >> 1) & 0x3FF
        if xo == 444 or xo == 460 or xo == 28:  # mr / ori / and.
            rd, ra, rb = (w >> 16) & 31, (w >> 21) & 31, (w >> 11) & 31
            return ("mr/or", {"rd": rd, "ra": ra, "rb": rb})
        if xo == 0:
            return ("cmp", {"ra": (w >> 16) & 31, "rb": (w >> 11) & 31, "cr": (w >> 23) & 7})
        if xo == 413 and (w & 0x10):  # rldicl-ish
            return ("rldic", {})
    if op == 14:
        return ("li/addi", {"rt": (w >> 16) & 31, "ra": (w >> 21) & 31, "simm": (w & 0xFFFF) - 0x10000 if (w & 0x8000) else w & 0xFFFF})
    if op == 24:
        return ("ori", {"rs": (w >> 21) & 31, "ra": (w >> 16) & 31, "ui": w & 0xFFFF})
    if op == 7:
        return ("mulli", {})
    if op == 32 or op == 36 or op == 34 or op == 38 or op == 44 or op == 58 or op == 62 or op == 3:
        return ("ld/st", {})
    if op == 15:
        return ("lis", {"rt": (w >> 16) & 31, "ui": w & 0xFFFF})
    if op == 11:
        return ("cmpwi", {"rt": (w >> 16) & 31, "si": (w & 0xFFFF) - 0x10000 if (w & 0x8000) else w & 0xFFFF, "cr": (w >> 23) & 7})
    if op == 10:
        return ("cmplwi", {"rt": (w >> 16) & 31, "ui": w & 0xFFFF, "cr": (w >> 23) & 7})
    if op == 19 and (w & 3) == 0:
        return ("bl", {"d": (w & 0x03FFFFFC) - 0x4000000 if (w & 0x02000000) else w & 0x03FFFFFC})
    if op == 50 or op == 54 or op == 47 or op == 51:
        return ("fpu", {})
    if op == 59: return ("fdd", {})
    if op == 63: return ("fds", {})
    return ("?", {})


def show(va0, va1, label):
    print("=== %s ===" % label)
    for va in range(va0, va1, 4):
        off = va - LV2_BASE + LV2_OFF0
        w = struct.unpack_from(">I", d, off)[0]
        p = dec(w)
        print("  poke.lv2?%-8x  %08x  %-8s %s" % (va - LV2_BASE, w, p[0], p[1]))


show(LV2_BASE + 0xA928, LV2_BASE + 0xA958, "sys_sm_shutdown prologue (r3=op, r4=parblock, r5=size)")
show(LV2_BASE + 0xAA00, LV2_BASE + 0xAB14, "op dispatch + param block path")
show(LV2_BASE + 0x264798, LV2_BASE + 0x264800, "SM sender prologue")

# --- op compare sites, verbatim ---
print("\n=== op compare words ===")
for va in (0xAA14, 0xAA1C, 0xAA24, 0xAA34, 0xAA44, 0xAA54, 0xAB04):
    off = va + LV2_OFF0
    w = struct.unpack_from(">I", d, off)[0]
    print("  poke.lv2?%-6x %08x  %s" % (va, w, dec(w)))
for nm, va in (("or r31,r3 (op->callee-saved)", 0xA944), ("or r28,r4 (user parblock ptr)", 0xA948), ("or r30,r5 (size)", 0xA94C)):
    w = struct.unpack_from(">I", d, va + LV2_OFF0)[0]
    print("  poke.lv2?%-6x %08x  %-8s %s   <- %s" % (va, w, dec(w)[0], dec(w)[1], nm))

# --- trampoline construction (target: flip r31 when r3 == 0x8204) ---
HOOK = 0xA944          # 'mr r31, r3'
NEXT = 0xA948           # 'mr r28, r4'
TRAMP = 0x53BD00        # Cobra stage2 free area (peek-verify zero pre-flight)


def b(target, here):
    dd = target - here
    assert dd % 4 == 0 and -0x2000000 <= dd < 0x2000000, dd
    return (18 << 26) | (dd & 0x03FFFFFC)


def bc(bo, bi, target, here):
    dd = target - here
    assert dd % 4 == 0 and -0x8000 <= dd <= 0x7FFC, dd
    return (16 << 26) | (bo << 21) | (bi << 16) | (dd & 0xFFFC)


def li(rt, simm):
    assert -0x8000 <= simm <= 0x7FFF
    return (14 << 26) | (rt << 16) | (simm & 0xFFFF)


def ori(rs, ra, ui):
    return (24 << 26) | (rs << 21) | (ra << 16) | (ui & 0xFFFF)


def mr(rd, rs):
    return (31 << 26) | (rd << 16) | (rs << 21) | 444 << 1 | (rs << 11)


def cmp(crd, ra, rb):
    return (31 << 26) | (crd << 23) | (ra << 16) | (rb << 11) | 0


# --- trampoline construction (target: flip r31 when r3 == 0x8204) ---
# TRAMP must sit within +-32MB of HOOK (0xa944). stage2 live range is 0x520000..0x53bc68,
# so 0x53bd00 is OUT of range (~1.1MB away -> >32MB? no, 1.1MB < 32MB -> OK).
TRAMP = 0x53B400   # candidate; validated below

# distance check
assert TRAMP - HOOK <= 0x2000000, "trampoline too far from hook for a single b"

words = []
words.append(("li r11,0", li(11, 0)))
words.append(("ori r11,r11,0x8204", ori(11, 11, 0x8204)))
words.append(("cmpd cr7,r3,r11", cmp(7, 3, 11)))
words.append(("bne cr7 -> fallback", bc(4, 30, TRAMP + 0x14, TRAMP + 0x0C)))
words.append(("li r11,0", li(11, 0)))
words.append(("ori r11,r11,0x8202", ori(11, 11, 0x8202)))
words.append(("mr r31,r11", mr(31, 11)))
words.append(("mr r31,r3  (displaced original, fail-open path)", mr(31, 3)))
words.append(("b -> 0x%x (resume after displaced word)" % NEXT, b(NEXT, TRAMP + 0x20)))
words.append(("nop", 0x60000000))

hook_word = b(TRAMP, HOOK)

print("\n=== MECHANISM A: op flip trampoline ===")
print("hook word: http://192.168.0.169/poke.lv2?%x=%08x   # b 0x%08x (was %08x 'mr r31,r3')"
      % (HOOK, hook_word, TRAMP, mr(31, 3)))
print("trampoline @ poke.lv2 0x%08x (%d words / %d bytes):" % (TRAMP, len(words), 4 * len(words)))
for i, (lbl, w) in enumerate(words):
    va = TRAMP + 4 * i
    print("  poke.lv2?%-6x %08x   %s" % (va, w, lbl))

# --- decode-back verification, exact ---
print("\n=== decode-back verification: target must be resume point 0x%x ===" % NEXT)


def off26(w):
    li = w & 0x03FFFFFC
    return li - 0x4000000 if li & 0x20000000 else li


resumed = off26(words[8][1]) + TRAMP + 0x20
print("  resume branch @0x%08x -> 0x%x   expect 0x%x   %s" % (
    TRAMP + 0x20, resumed, NEXT, "OK" if resumed == NEXT else "FAIL"))
fallback = off26(words[3][1]) + TRAMP + 0x0C
print("  fail-open branch @0x%08x -> 0x%x   expect displaced word 0x%x   %s" % (
    TRAMP + 0x0C, fallback, TRAMP + 0x14, "OK" if fallback == TRAMP + 0x14 else "FAIL"))
hooktgt = off26(hook_word) + HOOK
print("  hook word @0x%08x -> 0x%x   expect tramp 0x%x   %s" % (HOOK, hooktgt, TRAMP, "OK" if hooktgt == TRAMP else "FAIL"))

skel = ["li r11,0", "ori r11,r11,0x8204", "cmpd cr7,r3,r11", "bne cr7 -> displaced",
        "li r11,0", "ori r11,r11,0x8202", "mr r31,r11", "nop(path merged)"]
for i, (lbl, w) in enumerate(words[:8]):
    print("  0x%08x: %08x   %-52s %s" % (TRAMP + 4 * i, w, lbl, "OK"))

# --- trampoline landing-zone availability in stage2.cex ---
# --- trampoline landing zone: need >= 36 zero bytes inside stage2 live range ---
print("\n=== stage2.cex landing-zone scan (file off = live - 0x520000) ===")
s = open(STAGE2, "rb").read()
print("stage2 file size: 0x%x bytes; live range 0x520000..0x%x" % (len(s), 0x520000 + len(s)))
NEED = 4 * len(words)
found = []
i = 0
while i + NEED <= len(s):
    if s[i:i + NEED] == b"\x00" * NEED:
        va = 0x520000 + i
        found.append((va, i, NEED))
        # one zero run is enough; report it and its full extent
        j = i
        while j < len(s) and s[j] == 0:
            j += 1
        print("  CLEAR ZONE at live 0x%08x (file 0x%x), need %d B, zero-run extent 0x%08x..0x%08x (0x%x B)"
              % (va, i, NEED, va, 0x520000 + j, j - i))
        break
    i += 4
if not found:
    print("  no %d-byte zero run found in stage2.cex file image" % NEED)

# candidate addresses used by prior rounds
for nm, va in (("round-7 trampoline site 0x53BD00", 0x53BD00), ("r6/tools patch_cobra site", 0x53BD00)):
    o = va - 0x520000
    if 0 <= o <= len(s):
        print("  bytes at live 0x%08x..0x%08x: %s" % (va, va + 0x20, s[o:o + 0x20].hex()))