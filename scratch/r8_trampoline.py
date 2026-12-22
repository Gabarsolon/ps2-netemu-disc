"""Round-8 step-3 rework: build + decode-verify the LV2 sys_sm_shutdown op-flip trampoline.

Hook site : live LV2 VA 0x800000000000a944, stock word `mr r31,r3` (0x7C7F1B78)
            (first instruction after the handler prologue that moves syscall arg0 = op into r31)
Effect    : if (op & 0xFFFF) == 0x8204 -> r3 := 0x8202 (so r31 := 0x8202); everything else
            bit-identical. No r12 clobber (r12 = saved CR, spilled at 0xa950, i.e. AFTER our
            hook). Cache coherency: dcbf/sync/icbi/isync on the hook line (b 0x8000000000000940).
Trampoline: live LV2 0x0053BD80 (Cobra stage2 free region; must peek-verify all-zero first)
"""
import struct

HOOK = 0x0000A944          # poke.lv2 address (VA - 0x8000000000000000)
HOOK_LINE = 0x0000A940     # 128-byte line base, full VA 0x800000000000a940
RET = 0x0000A948           # resume after the displaced instruction
TRAMP = 0x0053BD80


def li(rt, simm):
    assert -0x8000 <= simm <= 0x7FFF
    return (14 << 26) | (rt << 16) | (simm & 0xFFFF)


def lis(rt, imm):
    return (15 << 26) | (rt << 21) | (rt << 16) | imm


def ori(ra, rs, imm):
    return (24 << 26) | (rs << 21) | (ra << 16) | imm


def rlwinm(ra, rs, sh, mb, me):
    return (21 << 26) | (rs << 21) | (ra << 16) | (sh << 11) | (mb << 6) | (me << 1)


def cmplwi(crd, ra, imm):
    assert 0 <= imm <= 0xFFFF
    return (10 << 26) | (1 << 21) | (crd << 23) | (ra << 16) | imm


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
ISYNC = 0x4E00012C

words = []  # (label, word)


def emit(label, w):
    words.append((label, w))


emit("lis   r11,0x8000", lis(11, 0x8000))                      # r11 = 0x8000000000000000
emit("ori   r11,r11,0x0940", ori(11, 11, 0x0940))              # r11 = hook line 0x800000000000a940
emit("rlwinm r0,r3,0,16,31", rlwinm(0, 3, 0, 16, 31))          # r0 = op & 0xFFFF
emit("cmplwi cr7,r0,0x8204", cmplwi(7, 0, 0x8204))
emit("bne   cr7 -> OUT", bc(4, 30, TRAMP + 0x18, TRAMP + 0x10))
emit("ori   r3,r0,0x8202", ori(3, 0, 0x8202))                  # r3 = 0x8202
emit("dcbf  0,r11", dcbf(0, 11))                               # OUT @ TRAMP+0x18
emit("sync", SYNC)
emit("icbi  0,r11", icbi(0, 11))
emit("isync", ISYNC)
emit("DISPLACED mr r31,r3 (0x7C7F1B78, bytes-verified at 0x800000000000a944)", 0x7C7F1B78)
emit("b 0x800000000000a948", b(RET, TRAMP + 4 * len(words)))
hook_word = b(TRAMP, HOOK)

print("hook word @ 0x%08x = %08x   (replaces mr r31,r3 = 7c7f1b78)" % (HOOK, hook_word))
print("trampoline @ 0x%08x:" % TRAMP)
for i, (label, w) in enumerate(words):
    print("  0x%08x: %08x   %s" % (TRAMP + 4 * i, w, label))
print("trampoline ends at 0x%08x (%d bytes)" % (TRAMP + 4 * len(words), 4 * len(words)))

print("\n=== decode-back check ===")
ok = True
for i, (label, w) in enumerate(words):
    va = TRAMP + 4 * i
    op = w >> 26
    d = None
    if op == 15:
        rt = (w >> 16) & 31
        d = "lis r%d,0x%x" % (rt, w & 0xFFFF)
    elif op == 24:
        d = "ori r%d,r%d,0x%x" % ((w >> 16) & 31, (w >> 21) & 31, w & 0xFFFF)
    elif op == 21:
        d = "rlwinm r%d,r%d,%d,%d,%d" % ((w >> 16) & 31, (w >> 21) & 31, (w >> 11) & 31, (w >> 6) & 63, (w >> 1) & 63)
    elif op == 10:
        d = "cmpl%si cr%d,r%d,0x%x" % ("d" if (w >> 21) & 1 else "w", (w >> 23) & 7, (w >> 16) & 31, w & 0xFFFF)
    elif op == 16:
        bo, bi = (w >> 21) & 31, (w >> 16) & 31
        bd = w & 0xFFFC
        sbd = bd - 0x10000 if bd & 0x8000 else bd
        d = "b%s cr%d.%s -> 0x%x" % ("eq" if bo == 12 else ("ne" if bo == 4 else "?"),
                                     bi // 4, ["LT", "GT", "EQ", "SO"][bi % 4], va + sbd)
    elif op == 18 and (w & 3) == 0:
        d = "b 0x%x" % (va + ((w & 0x3FFFFFC) - 0x4000000 if (w & 0x3FFFFFC) & 0x2000000 else (w & 0x3FFFFFC)))
    elif op == 31:
        xo = (w >> 1) & 0x3FF
        if xo == 86:
            d = "dcbf 0,r%d" % ((w >> 11) & 31)
        elif xo == 982:
            d = "icbi 0,r%d" % ((w >> 11) & 31)
        elif xo == 444:
            d = "or r%d,r%d,r%d" % ((w >> 16) & 31, (w >> 21) & 31, (w >> 11) & 31)
    elif w == SYNC:
        d = "sync"
    elif w == ISYNC:
        d = "isync"
    good = d is not None
    ok &= good
    print("  0x%08x: %08x  %-42s %s" % (va, w, d or "??", "OK" if good else "FAIL"))

print("\nbranch targets:")
bne_va = TRAMP + 0x10
bd = words[4][1] & 0xFFFC
sbd = bd - 0x10000 if bd & 0x8000 else bd
print("  bne@0x%08x -> 0x%08x (expect OUT 0x%08x)" % (bne_va, bne_va + sbd, TRAMP + 0x18))
last_va = TRAMP + 4 * (len(words) - 1)
li = words[-1][1] & 0x03FFFFFC
print("  b@0x%08x -> 0x%x (expect resume 0x%x)" % (last_va, (last_va + li) & 0xFFFFFFFFFFFFFFFF, RET))
print("  hook b@0x%08x -> 0x%x (expect TRAMP 0x%x)" % (HOOK, (HOOK + (hook_word & 0x03FFFFFC)) & 0xFFFFFFFF, TRAMP))
print("\nALL ENCODINGS DECODED:", ok)

print("\n# 8-byte poke words (big-endian word order, as webMAN poke.lv2 expects):")
print("  hook (preserves the stock word at +4, mr r28,r4 = 7c9c2378):")
print("    http://192.168.0.169/poke.lv2?%x=%08x%08x" % (HOOK, hook_word, 0x7C9C2378))
for i in range(0, len(words), 2):
    va = TRAMP + 4 * i
    if i + 1 < len(words):
        hx = "%08x%08x" % (words[i][1], words[i + 1][1])
    else:
        hx = "%08x60000000" % words[i][1]  # pad with nop
    print("    http://192.168.0.169/poke.lv2?%x=%s" % (va, hx))
print("  revert: http://192.168.0.169/poke.lv2?%x=7c7f1b787c9c2378" % HOOK)