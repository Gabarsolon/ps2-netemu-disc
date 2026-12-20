"""Round-8 Mechanism A v3 generator.

Finding (pyghidra disasm of live stage2.cex, base 0x520000): Cobra's
shutdown_copy_params_patched inlines build_netemu_params in the 0x8204 branch.
The conversion writes net[8]=3 at 0x530930 (`stb r25,0x8(r30)`, r30=argp=net,
r25=3), strcpy "--COBRA--" to net+9, memcpy(net+0x2A, soft+0x118, 6). r30 stays
= argp until 0x5309d4. param (r31) is DEAD after the 0x8202/0x8204 branches
(overwritten at 0x530c44), so the LPAR profile is NOT chosen by param -- it is
block[2] (P0I 3.1: 2=PS2_SW, 4=PS2_NE), read later by sysmgr from this same block
(r30==r27 == the block handed to the SM request).

v3 = hook 0x530930 (displaced `stb r25,8(r30)`), keep [8]=3, then set net[2]=2
(soft profile) while r30=argp, continue to 0x530934. A normal 0x8204 netemu-ISO
launch therefore gets a fully converted block ([8]=3, [0x2A]) AND block[2]=2 ->
the SOFT LPAR, with the record repointed so selector 2 resolves ps2_netemu.self.
No param flip. Trampoline in the free Cobra stage2 slot 0x53bd00.
"""

HOOK = 0x530930
TRAMP = 0x53bd00
BACK = 0x530934

words = {}
a = TRAMP
def emit(w, c):
    global a
    words[a] = (w & 0xFFFFFFFF, c); a += 4

emit(0x9B3E0008, "stb r25,8(r30)        ; <displaced> net[8]=3")
emit(0x38000002, "li r0,2")
emit(0x981E0002, "stb r0,2(r30)         ; net[2]=2 (PS2_SW profile)")
def bbr(target, frm):
    return (0x48000000 | ((target - frm) & 0x03FFFFFC)) & 0xFFFFFFFF
emit(bbr(BACK, a), "b 0x%05x            ; back after displaced" % BACK)
HOOK_WORD = bbr(TRAMP, HOOK)

def se(x, nb):
    return x - (1 << nb) if x & (1 << (nb-1)) else x

ok = True
def chk(n, g, w):
    global ok
    if g != w: ok = False
    print("  selftest %-24s got %08x want %08x  %s" % (n, g & 0xFFFFFFFF, w & 0xFFFFFFFF, "OK" if g == w else "MISMATCH"))

print("=== Mechanism A v3 (block[2]=2 at conversion, 0x530930) ===")
chk("stb r25,8(r30) displaced", words[TRAMP+0x00][0], 0x9B3E0008)
chk("li r0,2", words[TRAMP+0x04][0], 0x38000002)
chk("stb r0,2(r30)", words[TRAMP+0x08][0], 0x981E0002)
bw = words[TRAMP+0x0C][0]; bo = se(bw & 0x03FFFFFC, 26)
chk("b->0x530934", (TRAMP+0x0C+bo) & 0xFFFFFFFF, BACK)
ho = se(HOOK_WORD & 0x03FFFFFC, 26)
chk("hook->tramp", (HOOK+ho) & 0xFFFFFFFF, TRAMP)
print("ALL SELFTESTS", "PASS" if ok else "FAIL")
print()
print("PREFLIGHT (match or STOP):")
print('  peek.lv2?530930  expect 9b3e0008  (stb r25,8(r30), hook site)')
print('  peek.lv2?530934  expect 387e0009  (addi r3,r30,9, back target)')
for off in range(0, 0x10, 4):
    print('  peek.lv2?%05x expect 00000000  (trampoline slot free)' % (TRAMP+off))
print('  peek.lv1?12b238  expect ...ps2_softemu.self (stock record)')
print()
print("ARM poke.lv2 (trampoline first, then hook):")
for addr in sorted(words):
    w, c = words[addr]
    print("  poke.lv2?%05x=%08x   # %s" % (addr, w, c))
print("  poke.lv2?530930=%08x   # hook b 0x%05x (was 9b3e0008)" % (HOOK_WORD, TRAMP))
print("ARM poke.lv1 record repoint:")
print("  poke.lv1?12b24b=7073325f6e657465")
print("  poke.lv1?12b253=6d752e73656c6600")
print()
print("REVERT:")
print("  poke.lv2?530930=9b3e0008")
for addr in sorted(words):
    print("  poke.lv2?%05x=00000000" % addr)
print("  poke.lv1?12b24b=7073325f736f6674")
print("  poke.lv1?12b253=656d752e73656c66")
