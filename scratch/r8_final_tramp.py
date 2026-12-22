#!/usr/bin/env python3
"""Round-8 step-3 rework: FINAL trampoline build + capstone decode-back.

Mechanism A -- flip the op for the native PS2-disc launch, 0x8204 -> 0x8202, inside LV2
sys_sm_shutdown (poke.lv2).  Hooked at poke.lv2 0x0000A944, which is BEFORE the 'bl 0xFA88'
call site that Cobra redirected (patch_call shutdown_copy_params_call), so Cobra's own
'param == 0x8202' branch is taken instead of the 0x8204 fatal path.

Hook   : poke.lv2 0x0000A944  'mr r31,r3'  ->  'b TRAMP'
Resume : poke.lv2 0x0000A948  'mr r28,r4'
Tramp  : poke.lv2 0x00537770 (primary: 0x1c90 B proven zero inside stage2.cex image)
         poke.lv2 0x0053BD80 (fallback: past patch_cobra_netemu_disc.py's 0x53BD00-0x53BD60)
"""
import struct

import capstone

LV2 = r"C:\Users\remus\ps2-netemu-disc\local_only\p16_service_context\lv2_kernel.elf"
STAGE2 = r"C:\Users\remus\ps2-netemu-disc\local_only\stage2.cex"
LV2B = 0x8000000000000000
OFF0 = 0x10000
HOOK, NEXT = 0xA944, 0xA948

md = capstone.Cs(capstone.CS_ARCH_PPC, capstone.CS_MODE_64 | capstone.CS_MODE_BIG_ENDIAN)
md.skipdata = True
d = open(LV2, "rb").read()
_all = list(md.disasm(d[OFF0:OFF0 + 0x352230], LV2B))


def word(va):
    return struct.unpack_from(">I", d, va + OFF0)[0]


def dec(words, base):
    return list(md.disasm(b"".join(struct.pack(">I", w) for w in words), base))


# ------------------------------------------------------------------ encoders
def b(target, here):
    dd = target - here
    assert dd % 4 == 0 and -0x2000000 <= dd < 0x2000000, (hex(dd),)
    return (18 << 26) | (dd & 0x03FFFFFC)


def bc(bo, bi, target, here):
    dd = target - here
    assert dd % 4 == 0 and -0x8000 <= dd <= 0x7FFC, (hex(dd),)
    return (16 << 26) | (bo << 21) | (bi << 16) | (dd & 0xFFFC)


def li(rt, s):
    assert -0x8000 <= s <= 0x7FFF, s
    return (14 << 26) | (rt << 21) | (0 << 16) | (s & 0xFFFF)


def ori(rs, ra, u):
    return (24 << 26) | (rs << 21) | (ra << 16) | (u & 0xFFFF)


def lis(rt, u):
    return (15 << 26) | (rt << 21) | (0 << 16) | (u & 0xFFFF)


def mr(rd, rs):
    return (31 << 26) | (rs << 21) | (rd << 16) | (rs << 11) | (444 << 1)


def cmpw(crd, ra, rb):
    return (31 << 26) | (crd << 23) | (ra << 16) | (rb << 11) | 0


def xform(xo, rs=0, ra=0, rb=0):
    return (31 << 26) | (rs << 21) | (ra << 16) | (rb << 11) | (xo << 1) | 0


DCBF = lambda ra, rb: xform(86, 0, ra, rb)
ICBI = lambda ra, rb: xform(982, 0, ra, rb)
SYNC, ISYNC, NOP = 0x4C00012C, 0x4E00012C, 0x60000000
EALINE = 0x0940   # EA of the 128-byte line containing poke.lv2 0x0000A944


def build(tramp):
    p, L = [], []

    def emit(ins, cmt):
        L.append((tramp + 4 * len(p), ins, cmt))
        p.append(ins)

    emit(lis(11, 0x8000), "lis r11,0x8000")
    emit(ori(11, 11, EALINE), "ori r11,r11,0x0940      ; r11 = EA(0x0000A940)")
    emit(DCBF(0, 11), "dcbf 0,r11")
    emit(SYNC, "sync")
    emit(ICBI(0, 11), "icbi 0,r11")
    emit(ISYNC, "isync")
    emit(li(11, 0), "li r11,0")
    emit(ori(11, 11, 0x8204), "ori r11,r11,0x8204")
    emit(cmpw(7, 3, 11), "cmpw cr7,r3,r11")
    emit(bc(4, 30, tramp + 4 * 13, tramp + 4 * 9), "bne cr7.EQ -> DISPLACED")
    emit(li(11, 0), "li r11,0")
    emit(ori(11, 11, 0x8202), "ori r11,r11,0x8202")
    emit(mr(3, 11), "mr r3,r11                 ; op := 0x8202")
    emit(mr(31, 3), "mr r31,r3                 [DISPLACED original]")
    emit(b(NEXT, tramp + 4 * 14), "b 0x%x  (resume)" % NEXT)
    emit(NOP, "nop")
    assert len(p) == 16, len(p)
    return p, L


def report(tramp, p, L):
    print("\n" + "=" * 78)
    print("=== Mechanism A trampoline @ poke.lv2 0x%08x (%d words / %d B) ===" % (tramp, len(p), 4 * len(p)))
    hw = b(tramp, HOOK)
    print("hook: http://192.168.0.169/poke.lv2?a944=%08x   # b 0x%08x (was %08x 'mr r31,r3')"
          % (hw, tramp, mr(31, 3)))
    print("poke.lv2 writes:")
    for i in range(0, len(p), 2):
        va = tramp + 4 * i
        hx2 = "%08x%08x" % (p[i], p[i + 1] if i + 1 < len(p) else NOP)
        print("  http://192.168.0.169/poke.lv2?%x=%s" % (va, hx2))
    print("decode-back (capstone, every word):")
    for g, (_, ins, cmt) in zip(dec(p, tramp), L):
        print("  0x%08x: %08x   %-36s %s" % (g.address, ins, "%s %s" % (g.mnemonic, g.op_str), cmt))
    ok = True
    g = dec([hw], HOOK)[0]
    t = HOOK + ((hw & 0x03FFFFFC) - 0x4000000 if hw & 0x20000000 else hw & 0x03FFFFFC)
    ok &= t == tramp
    print("  hook 0x%08x: %08x   %s %s  -> 0x%x   %s" % (HOOK, hw, g.mnemonic, g.op_str, t, "OK" if ok else "FAIL"))
    w9 = p[9]
    dd = s16of(w9)
    tgt = tramp + 36 + dd
    ok &= tgt == tramp + 4 * 13
    print("  bne@0x%08x -> 0x%x  (expect DISPLACED 0x%x)   %s" % (tramp + 36, tgt, tramp + 4 * 13,
                                                                  "OK" if tgt == tramp + 4 * 13 else "FAIL"))
    w14 = p[14]
    li_ = (w14 & 0x03FFFFFC)
    if li_ & 0x02000000:
        li_ -= 0x04000000
    tgt2 = tramp + 56 + li_
    ok &= tgt2 == NEXT
    print("  b@0x%08x     -> 0x%x  (expect resume 0x%x)   %s" % (tramp + 56, tgt2, NEXT,
                                                                 "OK" if tgt2 == NEXT else "FAIL"))
    print("  ALL BRANCHES: %s" % ("OK" if ok else "FAIL"))
    return ok


def s16of(w):
    return (w & 0xFFFC) - 0x10000 if (w & 0x8000) else w & 0xFFFC


print("=== live words at the hook site (offline 4.93 LV2 image, poke.lv2 addresses) ===")
for va in (HOOK, NEXT, 0xA94C, 0xA950, 0xA954, 0xA95C, 0xAA5C, 0xAA04, 0xAAD8, 0xAAE8, 0xAA68, 0xAA78, 0xAACC):
    g = dec([word(va)], va)[0]
    print("  peek.lv2?%-6s %08x   %s" % ("%x" % va, word(va), "%s %s" % (g.mnemonic, g.op_str)))

s2 = open(STAGE2, "rb").read()
lastnz = next(k for k in range(len(s2) - 1, -1, -1) if s2[k] != 0)
allok = True
for tramp, note in ((0x377770, "INSIDE stage2.cex image: file 0x17770..0x19400 is 0x1c90 B of zero"),
                    (0x53BD80, "PAST image end 0x53BC5E (BSS/alignment); clear of patch_cobra 0x53BD00-0x53BD60")):
    print("\n" + "=" * 78 + "\ncandidate 0x%08x  [%s]" % (tramp, note))
    p, L = build(tramp)
    allok &= report(tramp, p, L)
print("\nOVERALL: %s" % ("ALL VERIFIED" if allok else "FAILURES -- see above"))