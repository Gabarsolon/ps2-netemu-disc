"""Round-8 Mechanism A v2 generator (self-diagnosing).

Strategy (docs/ROUND8_V2_BLOCK_FIXUP.md): do NOT flip r31. Let the normal 0x8204
netemu launch run shutdown_copy_params -> build_netemu_params (block r27 gets
[8]=3, "--COBRA--", +0x2A). Hook ONCE after it returns, at 0xaad8 (displaced word
`mr r6,r30` = 0x7fc6f378). The trampoline:
  1) captures r27[0..7] (block[0..7]; byte 2 = LPAR profile selector, P0I 3.1:
     4=PS2_NE, 2=PS2_SW) and r30 (size) to scratch 0x53be00 -- so we LEARN the live
     selector regardless of outcome;
  2) if block[2]==4, sets it to 2 -> the SOFT LPAR is built from an otherwise
     netemu-valid block. Guarded (only when ==4) so every other caller is stock.

Plus the record repoint (round-7 2): selector 2 resolves the PS2_SW record whose
image path must be ps2_netemu.self (poke.lv1 12b24b/12b253).

poke.lv2 in the free Cobra stage2 slot 0x53bd00+; scratch read-back at 0x53be00.
Reboot-recoverable. Clobbers r0, r12, LR (all dead at 0xaad8..0xaae8).
"""

HOOK = 0xaad8
TRAMP = 0x53bd00
SCRATCH = 0x53be00
BACK = 0xaadc

words = {}
a = TRAMP
def emit(w, c):
    global a
    words[a] = (w & 0xFFFFFFFF, c)
    a += 4

emit(0x48000005, "bl +4                 ; PIC anchor")
emit(0x7D8802A6, "mflr r12              ; r12 = 0x53bd04 (full EA)")
emit(0x398C00FC, "addi r12,r12,0xFC     ; r12 = 0x53be00 (scratch)")
emit(0xE81B0000, "ld r0,0(r27)          ; block[0..7]")
emit(0xF80C0000, "std r0,0(r12)         ; scratch+0 = block[0..7]")
emit(0xFBCC0008, "std r30,8(r12)        ; scratch+8 = size")
emit(0x881B0002, "lbz r0,2(r27)         ; block[2] profile selector")
emit(0x2C000004, "cmpwi r0,4            ; native PS2_NE?")
bne_idx = a
emit(0x40820000, "bne -> displaced      ; (offset filled below)")
emit(0x38000002, "li r0,2               ; PS2_SW selector")
emit(0x981B0002, "stb r0,2(r27)         ; block[2] = 2")
disp_idx = a
emit(0x7FC6F378, "or r6,r30,r30         ; <displaced> mr r6,r30")
def bbr(target, frm):
    return (0x48000000 | ((target - frm) & 0x03FFFFFC)) & 0xFFFFFFFF
emit(bbr(BACK, a), "b 0x%05x            ; back to mr r3,r29" % BACK)

# fill bne offset: jump to the displaced 'or r6' word (disp_idx)
bne_off = (disp_idx - bne_idx) & 0xFFFC
words[bne_idx] = ((0x40820000 | bne_off) & 0xFFFFFFFF,
                  "bne +0x%x -> 0x%05x (skip flip)" % (bne_off, disp_idx))

HOOK_WORD = bbr(TRAMP, HOOK)

# ---- decode self-tests ----
def se(x, nb=32):
    if x & (1 << (nb-1)):
        x -= (1 << nb)
    return x

ok = True
def chk(name, got, want):
    global ok
    if got != want: ok = False
    print("  selftest %-26s got %08x want %08x  %s" % (name, got & 0xFFFFFFFF, want & 0xFFFFFFFF, "OK" if got == want else "MISMATCH"))

print("=== Mechanism A v2 (capture + block[2] 4->2 at 0xaad8) ===")
print("decode self-tests:")
chk("bl +4", words[TRAMP+0x00][0], 0x48000005)
chk("mflr r12", words[TRAMP+0x04][0], 0x7D8802A6)
chk("addi r12,r12,0xFC", words[TRAMP+0x08][0], 0x398C00FC)
chk("ld r0,0(r27)", words[TRAMP+0x0C][0], 0xE81B0000)
chk("std r0,0(r12)", words[TRAMP+0x10][0], 0xF80C0000)
chk("std r30,8(r12)", words[TRAMP+0x14][0], 0xFBCC0008)
chk("lbz r0,2(r27)", words[TRAMP+0x18][0], 0x881B0002)
chk("cmpwi r0,4", words[TRAMP+0x1C][0], 0x2C000004)
chk("li r0,2", words[TRAMP+0x24][0], 0x38000002)
chk("stb r0,2(r27)", words[TRAMP+0x28][0], 0x981B0002)
chk("or r6,r30,r30", words[TRAMP+0x2C][0], 0x7FC6F378)
# scratch EA: mflr gives TRAMP+4; addi 0xFC -> must equal SCRATCH
chk("scratch EA", (TRAMP+0x04+0xFC), SCRATCH)
# bne lands on displaced word
bw = words[TRAMP+0x20][0]; boff = bw & 0xFFFC
chk("bne->displaced", (TRAMP+0x20+boff), TRAMP+0x2C)
# back-branch lands on 0xaadc
back = words[TRAMP+0x30][0]; bo = se(back & 0x03FFFFFC, 26)
chk("b->0xaadc", (TRAMP+0x30+bo) & 0xFFFFFFFF, BACK)
# hook branch lands on trampoline
ho = se(HOOK_WORD & 0x03FFFFFC, 26)
chk("hook->tramp", (HOOK+ho) & 0xFFFFFFFF, TRAMP)
print("ALL SELFTESTS", "PASS" if ok else "FAIL")
print()

print("PREFLIGHT (read-only; match or STOP):")
print('  peek.lv2?aad8  expect 7fc6f378   (hook site, mr r6,r30)')
print('  peek.lv2?aadc  expect 7fa3eb78   (back target, mr r3,r29)')
for off in range(0, 0x34, 4):
    print('  peek.lv2?%05x expect 00000000   (trampoline slot free)' % (TRAMP+off))
print('  peek.lv2?53be00 / 53be08  expect 00000000 (scratch free)')
print('  peek.lv1?12b238  expect ...ps2_softemu.self (stock record)')
print()
print("ARM poke.lv2 (trampoline first, then hook):")
for addr in sorted(words):
    w, c = words[addr]
    print("  poke.lv2?%05x=%08x   # %s" % (addr, w, c))
print("  poke.lv2?aad8=%08x   # hook: b 0x%05x" % (HOOK_WORD, TRAMP))
print("ARM poke.lv1 record repoint:")
print("  poke.lv1?12b24b=7073325f6e657465")
print("  poke.lv1?12b253=6d752e73656c6600")
print()
print("AFTER (read regardless of outcome):")
print("  peek.lv2?53be00  = live block[0..7] (byte 2 = selector)")
print("  peek.lv2?53be08  = size")
print()
print("REVERT:")
print("  poke.lv2?aad8=7fc6f378")
for addr in sorted(words):
    print("  poke.lv2?%05x=00000000" % addr)
print("  poke.lv1?12b24b=7073325f736f6674")
print("  poke.lv1?12b253=656d752e73656c66")
