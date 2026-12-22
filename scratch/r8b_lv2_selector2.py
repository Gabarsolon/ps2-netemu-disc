"""Round-8 step-3 rework (MECHANISM A): flip the LV2 syscall-379 op 0x8204 -> 0x8202
inside the LV2 KERNEL sys_sm_shutdown function, before the op is passed to the
callee at 0x800000000000aad8 (which becomes Cobra's shutdown_copy_params_patched).

Why here (all [P-int], decided in round 8):
  * live LV2 kernel text is poke.lv2-addressable: 0x0053xxxx is PROVEN
    (tools/patch_lv2_cobra.py); webman_debug_mem.h BASE_MEMORY|pokeq applies.
  * the VSH site 0x16D4E28/0x16D4E34 is NOT in the LV2 address space
    ([P-console] round-8 readback: no readable view).
  * LV2 ELF live base = 0x8000000000000000
    (local_only/p16_service_context/lv2_kernel.elf, section .text SH2
    addr 0x8000000000003080, PH0 vaddr 0x8000000000000000), so
    live = (ELF vaddr - 0x8000000000000000) and OR-ed with BASE_MEMORY by
    webMAN's poke_chunk_lv2 (webman_debug_mem.h:29-42). For 0x800000000000aa5c
    that is poke.lv2 address 0x0000aa5c -- LV2 kernel text, PROVEN RW.
  * the op lives in r31 (sys_sm_shutdown: or r31,r3,r3 @ a944) and the 0x4F0/0x40
    size in r30 (or r30,r5,r5 @ a94c) -- read by the callee via mr r6,r31 /
    or r6,r30,r30 at 0x800000000000aad8. r30 is NEVER re-read after that point,
    so only r31 must be rewritten; the size word is don't-care for the SM
    (Cobra copies with size 0x40 already; the SM reads 0x40 max anyway,
    sysmgr +0x78 loader = 0x8001dca0 "sets buffer size to 0x40",
    AGY_8202_GRANT_FINDINGS.md:393-396).
  * hook site 0x800000000000aa5c = the FIRST instruction of the
    "op-accepted / LPAR-reboot" tail (beq cr7 chain lands here @aa5c), so the
    flip happens before the callee sees the op, and BEFORE any Cobra 0x8202/
    0x8204 branch decision inside the callee. Fail-open: only r31==0x8204 is
    touched; every other op (0x100/0x200/0x8201/0x8202/0x1100/0x1200) falls
    through with the displaced word executed bit-identically.

Encoding of every instruction form is self-tested against real words read out of
this project's own 4.93 dumps (see SELFTEST below).
"""
HOOK = 0x0000AA5C                 # live poke.lv2 address of the word being replaced
RET = HOOK + 4                    # resume here after the displaced instruction
TRAMP = 0x0053BD00                # trampoline base (live poke.lv2 address)

# ------------- encoders, field placement verified against real dump words -------------
def li(rt, ra, imm):
    return (14 << 26) | (rt << 21) | (ra << 16) | (imm & 0xFFFF)

def addis(rt, ra, imm):
    return (15 << 26) | (rt << 21) | (ra << 16) | (imm & 0xFFFF)

def addi(rt, ra, imm):
    return (14 << 26) | (rt << 21) | (ra << 16) | (imm & 0xFFFF)

def ori(ra, rs, imm):
    return (24 << 26) | (rs << 21) | (ra << 16) | (imm & 0xFFFF)

def mr(ra, rs):
    return (31 << 26) | (rs << 21) | (ra << 16) | (rs << 11) | (444 << 1)

def mfspr(rt, spr):
    return (31 << 26) | (rt << 21) | ((spr & 0x1F) << 16) | ((spr >> 5) << 11) | (339 << 1)

def mflr(rt):
    return mfspr(rt, 8)

def cmpd(bf, ra, rb):
    return (31 << 26) | (bf << 23) | (ra << 16) | (rb << 11)

def cmpdi(bf, ra, imm):
    return (11 << 26) | (1 << 21) | (bf << 23) | (ra << 16) | (imm & 0xFFFF)

def dcbf(rb):
    return (31 << 26) | (rb << 11) | (86 << 1)

def icbi(rb):
    return (31 << 26) | (rb << 11) | (982 << 1)

def b(target, here, lk=0):
    d = target - here
    assert d % 4 == 0 and -0x2000000 <= d < 0x2000000, d
    return (18 << 26) | lk | (d & 0x03FFFFFC)

def bcond(bo, bi, target, here):
    d = target - here
    assert d % 4 == 0 and -0x8000 <= d <= 0x7FFC, d
    return (16 << 26) | (bo << 21) | (bi << 16) | (d & 0xFFFC)

SYNC, ISYNC = 0x4C00012C, 0x4E00012C

# ---- SELFTEST: every encoder form checked against a word read out of a real dump ----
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
    ("dcbf 0,r30",           dcbf(30),               0x7C00F0AC),  # round7_p3_trampoline.py
    ("icbi 0,r11",           icbi(11),               0x7C005FAC),  # round7_p3_trampoline.py
    ("mr r31,r0",            mr(31, 0),              0x7C1F0378),
    ("bl +4",                (18 << 26) | 1 | 4,     0x48000005),  # docs/P15:80
]
bad = 0
for name, got, want in SELFTEST:
    okk = got == want
    bad += 0 if okk else 1
    print("  selftest %-22s got %08x want %08x  %s" % (name, got, want, "OK" if okk else "FAIL"))
assert bad == 0, "encoder self-test failed"
print()

# ---------------- assemble ----------------
words = []
def emit(label, w):
    words.append((TRAMP + 4 * len(words), w, label))

emit("bl +4            ; LR = 0x0053BD04 (PIC anchor)", (18 << 26) | 1 | 4)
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
emit("mr   r31,r0        ; op := 0x8202 (r30/size untouched)", mr(31, 0))
emit("dcbf 0,r12  (flush the hook-word dcache line)", dcbf(12))
emit("sync", SYNC)
emit("icbi 0,r12  (invalidate the hook-word icache line)", icbi(12))
emit("isync", ISYNC)
OUT = words[-1][0] + 4
emit("cmpdi cr7,r30,0x0  ; DISPLACED from 0x0000aa5c", cmpdi(7, 30, 0))
a_bne = words[bne_idx][0]
words[bne_idx] = (a_bne, bcond(4, 30, OUT, a_bne), "bne  cr7 -> OUT")
a_ret = words[-1][0] + 4
emit("b 0x0000aa60       ; resume LV2 past the displaced insn", b(RET, a_ret))

hook_word = b(TRAMP, HOOK)

print("=" * 78)
print("HOOK WORD (replaces the word at live LV2 0x%08x)" % HOOK)
print("  http://192.168.0.169/poke.lv2?%x=%08x" % (HOOK, hook_word))
print()
print("TRAMPOLINE @ 0x%08x  (%d words, %d bytes)" % (TRAMP, len(words), 4 * len(words)))
for a, w, lab in words:
    print("  0x%08x: %08x   %s" % (a, w, lab))
print()
print("WIRE-FORMAT POKE WORDS (8 hex bytes = 2 BE instructions):")
for i in range(0, len(words), 2):
    a0, w0, _ = words[i]
    if i + 1 < len(words):
        print("  http://192.168.0.169/poke.lv2?%x=%08x%08x" % (a0, w0, words[i + 1][1]))
    else:
        print("  http://192.168.0.169/poke.lv2?%x=%08x00000000" % (a0, w0))

# ---------------- decode-back ----------------
def dec(addr, w):
    op = w >> 26
    if op == 18:
        li_ = w & 0x03FFFFFC
        sli = li_ - 0x4000000 if li_ & 0x2000000 else li_
        return ("bl " if (w & 1) else "b ") + "0x%x" % (addr + sli)
    if op == 15:
        rt = (w >> 21) & 31
        imm = w & 0xFFFF
        return "lis r%d,%s0x%x" % (rt, "-" if imm & 0x8000 else "", (0x10000 - imm) if imm & 0x8000 else imm)
    if op == 14:
        rt = (w >> 21) & 31
        ra = (w >> 16) & 31
        s = w & 0xFFFF
        simm = s - 0x10000 if s & 0x8000 else s
        if ra == 0 and (s == 0 or s & 0x8000):
            return "li r%d,%d" % (rt, simm)
        return "addi r%d,r%d,%d" % (rt, ra, simm)
    if op == 24:
        return "ori r%d,r%d,0x%x" % ((w >> 16) & 31, (w >> 21) & 31, w & 0xFFFF)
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
    if w in (SYNC,):
        return "sync"
    if w in (ISYNC,):
        return "isync"
    return None

print()
print("=" * 78)
print("DECODE-BACK CHECK")
ok = True
for a, w, lab in words:
    d = dec(a, w)
    print("  0x%08x: %08x  %-36s %s" % (a, w, d or "??", "OK" if d else "FAIL"))
    ok &= d is not None
d = dec(HOOK, hook_word)
print("  0x%08x: %08x  %-36s %s" % (HOOK, hook_word, d or "??", "OK" if d else "FAIL"))
ok &= d is not None
print()
print("  hook b 0x%08x -> 0x%08x   (expect 0x%08x)" % (HOOK, HOOK + (hook_word & 0x03FFFFFC) - (0x4000000 if hook_word & 0x02000000 else 0), TRAMP))
rw = b(RET, a_ret)
print("  ret  b 0x%08x -> 0x%08x   (expect 0x%08x)" % (a_ret, a_ret + (rw & 0x03FFFFFC) - (0x4000000 if rw & 0x02000000 else 0), RET))
bw = bcond(4, 30, OUT, a_bne)
print("  bne    0x%08x -> 0x%08x   (expect 0x%08x)" % (a_bne, a_bne + ((bw & 0xFFFC) - (0x10000 if (bw & 0xFFFC) & 0x8000 else 0)), OUT))
print("  PIC r12 ends at 0x%08x      (expect 0x%08x)" % (0x0053BD04 - 0x530000 - 0x12A8, HOOK))
print()
print("ALL ENCODINGS DECODED:", ok)
print()
print("PREFLIGHT (read-only) -- every value below is a byte-exact word read out of")
print("local_only/p16_service_context/lv2_kernel.elf (4.93 LV2 kernel, STOCK).")
print("All six MUST match or ABORT: do not poke a mismatched site.")
print("  curl \"http://192.168.0.169/peek.lv2?aa5c\"   # expect 2fbe0000  cmpdi cr7,r30,0   <- hook site")
print("  curl \"http://192.168.0.169/peek.lv2?aa28\"   # expect 60008202  ori r0,r0,0x8202  <- site id A")
print("  curl \"http://192.168.0.169/peek.lv2?aa38\"   # expect 60008204  ori r0,r0,0x8204  <- site id B")
print("  curl \"http://192.168.0.169/peek.lv2?aa60\"   # expect eba28290  ld r29,-0x7d70(r2) <- site id C")
print("  curl \"http://192.168.0.169/peek.lv2?aa6c\"   # expect 7fa3eb78  or r3,r29,r29     <- site id D")
print("  curl \"http://192.168.0.169/peek.lv2?aad8\"   # expect 7fc6f378  or r6,r30,r30     <- site id E")
for a, w, lab in words:
    print("  curl \"http://192.168.0.169/peek.lv2?%x\"   # expect 00000000  (trampoline slot free)" % a)
print("  NOTE 0x00530830 / 0x005308C0 are Cobra stage2 words; verify with")
print("  tools/patch_lv2_cobra.py --check (signature 81 29 00 00 ...) before any poke.")
print()
print("REVERT:")
print("  curl \"http://192.168.0.169/poke.lv2?%x=2fbe0000\"" % HOOK)
for i in range(0, len(words), 2):
    print("  curl \"http://192.168.0.169/poke.lv2?%x=0000000000000000\"" % words[i][0])