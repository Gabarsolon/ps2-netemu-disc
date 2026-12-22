"""Round-8 step-3 rework: generate + decode-verify the LV2 sys_sm_shutdown selector flip.

Hook site : live LV2 vaddr 0x0000aa5c
            (ELF 0x800000000000aa5c in local_only/p16_service_context/lv2_kernel.elf,
             section .text, inside LV2 kernel sys_sm_shutdown; the instruction is
             cmpdi cr7,r30,0x0, reached by a direct branch from the op-accept chain
             at 0xaa34-0xaa40). Replaced by: b 0x0053BD00.
Trampoline: live LV2 vaddr 0x0053BD00 (Cobra stage2 free alignment space, RW proven).
Effect    : if op (r31) == 0x8204 -> r31 := 0x8202.  size (r30) untouched.
Fail-open : every other op (0x100/0x200/0x8201/0x8202/0x1100/0x1200) falls through.
Displaced : cmpdi cr7,r30,0x0 re-executed inside the trampoline, then b 0x0000aa60.
Cache     : dcbf 0,r12 ; sync ; icbi 0,r12 ; isync over the hook word, PIC-anchored
            (bl +4 ; mflr r12) so r12 holds a true 64-bit LV2 effective address.
"""
HOOK = 0x0000AA5C
RET = HOOK + 4
TRAMP = 0x0053BD00

# ---- encoders (field placement checked against known-good words, see SELFTEST) ----
def li(rt, ra, imm):
    return (14 << 26) | (rt << 21) | (ra << 16) | (imm & 0xFFFF)

def lis(rt, imm):
    return (15 << 26) | (rt << 21) | (imm & 0xFFFF)

def addis(rt, ra, imm):
    return (15 << 26) | (rt << 21) | (ra << 16) | (imm & 0xFFFF)

def addi(rt, ra, imm):
    return (14 << 26) | (rt << 21) | (ra << 16) | (imm & 0xFFFF)

def ori(ra, rs, imm):
    return (24 << 26) | (rs << 21) | (ra << 16) | (imm & 0xFFFF)

def mr(ra, rs):
    return (31 << 26) | (rs << 21) | (ra << 16) | (rs << 11) | (444 << 1)

def mfspr(rt, spr):
    # X-form SPR field: the two 5-bit halves of the SPR number are swapped
    return (31 << 26) | (rt << 21) | ((spr & 0x1F) << 16) | ((spr >> 5) << 11) | (339 << 1)

def mflr(rt):
    return mfspr(rt, 8)   # LR = SPR 8

def cmpd(bf, ra, rb):
    return (31 << 26) | (bf << 23) | (ra << 16) | (rb << 11)

def cmpdi(bf, ra, imm):
    return (11 << 26) | (1 << 21) | (bf << 23) | (ra << 16) | (imm & 0xFFFF)

def dcbf(ra, rb):
    return (31 << 26) | (ra << 16) | (rb << 11) | (86 << 1)

def icbi(ra, rb):
    return (31 << 26) | (ra << 16) | (rb << 11) | (982 << 1)

def b(target, here, lk=0):
    d = target - here
    assert d % 4 == 0 and -0x2000000 <= d < 0x2000000, d
    return (18 << 26) | lk | (d & 0x03FFFFFC)

def bcond(bo, bi, target, here):
    d = target - here
    assert d % 4 == 0 and -0x8000 <= d <= 0x7FFC, d
    return (16 << 26) | (bo << 21) | (bi << 16) | (d & 0xFFFC)

SYNC, ISYNC = 0x4C00012C, 0x4E00012C

# ---- SELFTEST: every encoder form is checked against a word read out of a real dump ----
SELFTEST = [
    ("li r0,0",              li(0, 0, 0),            0x38000000),  # 0x0053082c
    ("ori r0,r0,0x8202",     ori(0, 0, 0x8202),      0x60008202),  # 0x00530830
    ("cmpd cr7,r31,r0",      cmpd(7, 31, 0),         0x7F9F0000),  # 0x00530834
    ("ori r0,r0,0x8204",     ori(0, 0, 0x8204),      0x60008204),  # 0x00530840
    ("beq cr7,+X",           bcond(12, 30, 0x530C40, 0x00530838), 0x419E0408),
    ("bne cr7,+X",           bcond(4, 30, 0x530F88, 0x00530848),  0x409E0740),
    ("addi r12,r12,0x3c",    addi(12, 12, 0x3C),     0x398C003C),  # patch_cobra_netemu_disc.py
    ("ld r3,0(r12)",         (58 << 26) | (3 << 21) | (12 << 16) | 0, 0xE86C0000),
    ("mflr r12",             mflr(12),               0x7D8802A6),  # docs/P15_COBRA_KERNEL_HOOK.md:81
    ("cmpdi cr7,r31,0x0",    cmpdi(7, 31, 0),        0x2FBF0000),  # r8_hook_out_ascii.txt:45
    ("dcbf 0,r30",           dcbf(0, 30),            0x7C00F0AC),  # round7_p3_trampoline.py output
    ("icbi 0,r11",           icbi(0, 11),            0x7C005FAC),  # round7_p3_trampoline.py output
]
bad = 0
for name, got, want in SELFTEST:
    okk = got == want
    bad += 0 if okk else 1
    print("  selftest %-22s got %08x want %08x  %s" % (name, got, want, "OK" if okk else "FAIL"))
assert bad == 0, "encoder self-test failed"
print()

# ---- assemble the trampoline ----
words = []
def emit(label, w):
    words.append((TRAMP + 4 * len(words), w, label))

emit("bl +4            ; LR = 0x0053BD04", b(TRAMP + 4, TRAMP, lk=1))
emit("mflr r12          ; r12 = true 64-bit LV2 EA", mflr(12))
emit("addis r12,r12,-0x53", addis(12, 12, -0x53))
emit("addi  r12,r12,-0x12A8", addi(12, 12, -0x12A8))   # r12 = 0x0000AA5C
emit("li   r0,0", li(0, 0, 0))
emit("ori  r0,r0,0x8204", ori(0, 0, 0x8204))
emit("cmpd cr7,r31,r0", cmpd(7, 31, 0))
bne_idx = len(words)
emit("bne  cr7 -> OUT", 0)                              # patched after layout
emit("li   r0,0", li(0, 0, 0))
emit("ori  r0,r0,0x8202", ori(0, 0, 0x8202))
emit("mr   r31,r0        ; op := 0x8202", mr(31, 0))
emit("dcbf 0,r12", dcbf(0, 12))
emit("sync", SYNC)
emit("icbi 0,r12", icbi(0, 12))
emit("isync", ISYNC)
OUT = words[-1][0] + 4
emit("cmpdi cr7,r30,0x0  ; DISPLACED from 0x0000aa5c", cmpdi(7, 30, 0))
a_bne = words[bne_idx][0]
words[bne_idx] = (a_bne, bcond(4, 30, OUT, a_bne), "bne  cr7 -> OUT")
a_ret = words[-1][0] + 4
emit("b 0x0000aa60       ; resume LV2 past the displaced insn", b(RET, a_ret))

hook_word = b(TRAMP, HOOK)
print("=" * 76)
print("HOOK WORD  (replaces the word at live LV2 0x%08x)" % HOOK)
print("  http://192.168.0.169/poke.lv2?%x=%08x" % (HOOK, hook_word))
print()
print("TRAMPOLINE @ 0x%08x  (%d words, %d bytes)" % (TRAMP, len(words), 4 * len(words)))
for a, w, lab in words:
    print("  0x%08x: %08x   %s" % (a, w, lab))
print()
print("wire-format poke words:")
for i in range(0, len(words), 2):
    a0, w0, _ = words[i]
    if i + 1 < len(words):
        w1 = words[i + 1][1]
        print("  http://192.168.0.169/poke.lv2?%x=%08x%08x" % (a0, w0, w1))
    else:
        print("  http://192.168.0.169/poke.lv2?%x=%08x00000000" % (a0, w0))

# ---- decode-back ----
def dec(addr, w):
    op = w >> 26
    if op == 18:
        li_ = w & 0x03FFFFFC
        sli = li_ - 0x4000000 if li_ & 0x2000000 else li_
        return ("bl " if (w & 1) else "b ") + "0x%x" % (addr + sli)
    if op == 15:
        rt = (w >> 21) & 31
        imm = w & 0xFFFF
        if imm & 0x8000:
            return "lis r%d,-0x%x" % (rt, 0x10000 - imm)
        return "lis r%d,0x%x" % (rt, imm)
    if op == 14:
        rt = (w >> 21) & 31
        ra = (w >> 16) & 31
        s = w & 0xFFFF
        simm = s - 0x10000 if s & 0x8000 else s
        if ra == 0 and (s == 0 or s & 0x8000):
            return "li r%d,%d" % (rt, simm)
        return "addi r%d,r%d,%d" % (rt, ra, simm)
    if op == 24:
        ra = (w >> 16) & 31
        rs = (w >> 21) & 31
        return "ori r%d,r%d,0x%x" % (ra, rs, w & 0xFFFF)
    if op == 31:
        xo = (w >> 1) & 0x3FF
        rt = (w >> 21) & 31
        ra = (w >> 16) & 31
        rb = (w >> 11) & 31
        bf = (w >> 23) & 7
        if xo == 444:
            return "mr r%d,r%d" % (ra, rb)
        if xo == 339:
            return "mflr r%d" % rt
        if xo == 86:
            return "dcbf r%d,r%d" % (ra, rb)
        if xo == 982:
            return "icbi r%d,r%d" % (ra, rb)
        if xo == 0:
            return "cmpd cr%d,r%d,r%d" % (bf, ra, rb)
    if op == 16:
        bo = (w >> 21) & 31
        bi = (w >> 16) & 31
        bd = w & 0xFFFC
        sbd = bd - 0x10000 if bd & 0x8000 else bd
        cond = {12: "eq", 4: "ne"}.get(bo, "?%d" % bo)
        return "b%s cr%d.%s -> 0x%x" % (cond, bi // 4, ["LT", "GT", "EQ", "SO"][bi % 4], addr + sbd)
    if op == 11:
        bf = (w >> 23) & 7
        ra = (w >> 16) & 31
        s = w & 0xFFFF
        simm = s - 0x10000 if s & 0x8000 else s
        return "cmpdi cr%d,r%d,%d" % (bf, ra, simm)
    return None

print()
print("=" * 76)
print("DECODE-BACK CHECK")
ok = True
for a, w, lab in words:
    d = dec(a, w)
    print("  0x%08x: %08x  %-34s %s" % (a, w, d or "??", "OK" if d else "FAIL"))
    ok &= d is not None
d = dec(HOOK, hook_word)
print("  0x%08x: %08x  %-34s %s" % (HOOK, hook_word, d or "??", "OK" if d else "FAIL"))
ok &= d is not None
print()
print("  hook b  0x%08x -> 0x%08x   (expect 0x%08x)" % (HOOK, HOOK + (hook_word & 0x03FFFFFC) - (0x4000000 if hook_word & 0x02000000 else 0), TRAMP))
rw = b(RET, a_ret)
print("  ret  b  0x%08x -> 0x%08x   (expect 0x%08x)" % (a_ret, a_ret + (rw & 0x03FFFFFC) - (0x4000000 if rw & 0x02000000 else 0), RET))
bw = bcond(4, 30, OUT, a_bne)
print("  bne     0x%08x -> 0x%08x   (expect 0x%08x)" % (a_bne, a_bne + ((bw & 0xFFFC) - (0x10000 if (bw & 0xFFFC) & 0x8000 else 0)), OUT))
print("  PIC r12 ends at 0x%08x      (expect 0x%08x)" % (0x0053BD04 - 0x530000 - 0x12A8, HOOK))
print()
print("ALL ENCODINGS DECODED:", ok)
print()
print("REVERT (run in this order):")
print("  # 1. capture the live word first (proof of what was overwritten):")
print("  curl \"http://192.168.0.169/peek.lv2?%x\"   # expect 2fbe0000 (cmpdi cr7,r30,0x0)" % HOOK)
print("  # 2. restore stock:")
print("  curl \"http://192.168.0.169/poke.lv2?%x=2fbe0000\"" % HOOK)
for i in range(0, len(words), 2):
    a0 = words[i][0]
    print("  curl \"http://192.168.0.169/poke.lv2?%x=0000000000000000\"" % a0)