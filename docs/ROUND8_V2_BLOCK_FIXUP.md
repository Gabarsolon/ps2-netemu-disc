# Round-8 Mechanism A v2 — block fix-up (why v1 black-screened, what v2 must do)

Status: DIAGNOSIS (2026-12-20). v1 (round-8 Mechanism A) was CONSOLE-TESTED NEGATIVE —
black-screen hard freeze, no snapshot. This doc pins the root cause and the v2 plan.

## Root cause of the v1 black screen (PROVEN from source + LV2 disasm)

v1 flipped the selector `r31` 0x8204->0x8202 at the LV2 hook `0xaa5c`, BEFORE
`shutdown_copy_params`. In Cobra's `shutdown_copy_params_patched`
(`local_only/cobra_storage_ext.c:2552`), `param==r31`:

- `param==0x8202` (line 2559) -> `prepare_ps2emu=1`, **no `build_netemu_params`**.
- `param==0x8204` (line 2563) -> for a mounted ISO (`disc_emulation==EMU_PS2_DVD`)
  -> `build_netemu_params(argp_user, argp)` (line 2587).

So v1 made shutdown_copy_params take the 0x8202 branch and **skip the soft->net
block conversion**. netemu then read the first 0x40 bytes of an UN-converted soft
block. Per AGY_8202 §4.4 (`reference/AGY_8202_GRANT_FINDINGS.md:440-444`): netemu
needs `block[8]==3` and a valid 6-byte field at `block[0x2A]`; "Without that, the
expected result is the documented black screen." Exactly what we got.

`build_netemu_params` (storage_ext.c:2521-2531), the conversion netemu needs:
```c
memset(ps2_net, 0, 0x40);
memcpy(ps2_net, ps2_soft, 8);              // [0..7]  kept from soft
ps2_net[8] = 3;
strcpy((char *)ps2_net + 9, "--COBRA--");  // [9..0x12]
memcpy(ps2_net+0x2A, ps2_soft+0x118, 6);   // [0x2A..0x2F] from soft+0x118
```
Note: it does NOT change `[0..7]` (the LPAR-selector header travels in the block,
copied from soft). So conversion changes only byte 8, the "--COBRA--" tag, the
+0x2A field, and zeroes the rest of the first 0x40.

## LV2 control flow for a PS2 launch (r30=size != 0), decoded live 2026-12-20

```
0xaa5c cmpdi cr7,r30,0          (hook site; displaced word)
0xaa60 ld    r29,-0x7d70(r2)    (r29 = SM context)
0xaa64 bne   cr7, 0xaa9c        (r30 != 0 -> here for a real launch)
 ...                            (0xaa68 selector-byte path is r30==0 ONLY)
0xaa9c mr    r3,r30
0xaaa0 li    r4,0x34
0xaaa8 bl    <alloc>            (r27 = argp buffer, r30 bytes)
0xaab8 mr    r6,r31             (param = r31)
0xaac4 mr    r4,r27             (argp)
0xaac8 mr    r5,r30             (args/size)
0xaacc bl    shutdown_copy_params_patched(r28,r27,r30,r31)
0xaad0 cmpdi cr7,r3,0
0xaad4 bne   cr7, 0xab30        (error)
0xaad8 mr    r6,r30             (size)        [anchor E]
0xaadc mr    r3,r29
0xaae0 li    r4,1
0xaae4 mr    r5,r27             (argp block)
0xaae8 bl    <LPAR reboot / SM request>       r3=r29,r4=1,r5=r27,r6=r30
```

The LPAR profile is selected downstream (0xaae8) from `r29` (SM ctx) + the block
`r27` — NOT from `r31` directly. `r31` matters only for (a) the op-accept chain
`0xaa14-0xaa58` and (b) `param` into shutdown_copy_params (block-conversion gate).

## v2 plan

Two hooks instead of one:
1. **0xaa5c** (as v1): flip `r31` 0x8204->0x8202 so the soft LPAR profile is chosen
   and shutdown_copy_params skips Cobra's conversion. (Keep v1 trampoline.)
2. **NEW hook ~0xaad8** (after shutdown_copy_params returns, r27 = full copied soft
   block, r30 = size): replicate `build_netemu_params` on `r27` in place:
   - save q = r27[0..7]; t = r27[0x118..0x11D] (both present in the 0x4F0 copy)
   - memset(r27, 0, 0x40); store q back to r27[0..7]; r27[8]=3;
     "--COBRA--" to r27[9]; store t to r27[0x2A..0x2F].
   Then fall through to 0xaad8's displaced `mr r6,r30` + `b 0xaadc`.

Both trampolines go in the free Cobra-stage2 slot (0x53bd00+, 160 B available;
v1 used 0x53bd00..0x53bd44, room after).

## OPEN QUESTION that gates v2 (do this RE before encoding any trampoline)

Does the 0x8202 **soft LPAR** actually grant the optical drive to the partition
when the image is `ps2_netemu.self`, and how does sysmgr_ss map `block[0..7]` to a
profile? If the soft LPAR has hardware assumptions netemu can't meet
(AGY_8202 §4.2 line 413: "netemu gets a profile whose hardware assumptions and
parameter block it does not match"), v2 may still fail past the block gate.
Need: sysmgr_ss LPAR-profile selection from the block (P0I / sysmgr asm) +
confirmation the soft profile owns the drive. Only then is a v2 console shot worth
the brick-cycle.

If v2 also black-screens: find the next netemu/firmware lever. softemu and any
HDD/USB copy are PROHIBITED (AGENTS.md, owner 2026-12-20) — never a fallback.

## CRITICAL REFINEMENT (P0I §3.1, PROVEN 4.93): profile = block byte 2, not r31

`docs/P0I_LV1_493_ANALYSIS.md:52-56`: sysmgr op 0x82 reads the target selector at
**`block[2]`** (`lbz r0,0x2(...)` @ `0x8001bf88`): selector 1->mode 1 (PS2_LPAR/GX),
selector **2->mode 2 (PS2_SW_LPAR)**, selector **4->mode 3 (PS2_NE_LPAR)**.

So the LPAR profile is chosen by `block[2]`, independent of `r31`. v1 flipped ONLY
`r31` 0x8204->0x8202; if `block[2]` was still 4, v1 launched the **native**
PS2_NE_LPAR with an un-converted soft block -> byte8 wrong -> black screen, and
NEVER reached the soft LPAR. (If `block[2]` was 2, it did reach the soft LPAR with a
broken block. We don't yet know which.)

`build_netemu_params` keeps `block[0..7]` (so `block[2]` survives conversion). The
correct recipe to run netemu under the SOFT profile with a netemu-readable block:
make `block[2]==2` AND run the conversion (byte8=3, +0x2A). r31 only needs to be
0x8204 at shutdown_copy_params so `build_netemu_params` runs.

## v2 CONSOLE-TESTED 2026-12-20 — 0xaad8 hook is DEAD for launches

Built v2 (capture r27[0..7]+size to LV2 scratch 0x53be00, then guarded block[2]
4->2) with 15/15 decode self-tests (`scratch/r8v2_gen.py`, `scratch/r8v2_arm.py`).
Armed (all readback OK), launched carrier + v13 probe. Two runs:

1. **v2 full (hook + record repoint):** booted normally, auto-returned, snapshot =
   placeholder (0x058000339b..., same as v10 baseline). Capture scratch 0x53be00
   read back ZERO.
2. **v2 detector (hook armed, record left STOCK = absent ps2_softemu.self):** also
   booted normally, placeholder. If the 0xaad8 guarded flip had fired with
   block[2]==4, selector 2 would resolve the PS2_SW record -> absent softemu ->
   black screen. It did not.

**Findings:**
- **LV2 scratch does NOT survive a PS2 launch.** The launch reboots/reconstructs
  (LV2 reloaded, all LV2+LV1 pokes reverted to stock afterward — confirmed by
  peek), so capturing launch-time values in LV2 RAM is useless; they are wiped
  before read-back. (Snapshot survives only because owned.c writes /dev_hdd0.)
- **0xaad8 is not on the live launch path** (or block[2] is never 4 there). Cobra's
  `shutdown_copy_params_patched` ends with `load_ps2emu_stage2(ps2emu_type)` then
  `return 0` (storage_ext.c:2645-2648); the reboot into the PS2 LPAR happens inside
  that call chain, so the stock `sys_sm_shutdown` body past the `bl shutdown_copy_params`
  at 0xaacc (i.e. 0xaad8/0xaae8) is **never reached** for a launch. v1 proved 0xaa5c
  DOES fire (it black-screened); 0xaad8 does not.
- Therefore the **only viable live hook is 0xaa5c** (before the kernel block exists,
  so in-hook block conversion is not possible there), and the v2 "convert-then-flip-
  block[2]" mechanism is dead.

## v3 DIRECTION: patch Cobra stage2 shutdown_copy_params, not the LV2 body

The real lever is Cobra's `shutdown_copy_params_patched` itself (LV2 stage2 at
~0x52xxxx, poke.lv2-addressable, proven RW). Make the **0x8202 branch also run
`build_netemu_params`** (currently only 0x8204 does, storage_ext.c:2559-2563), OR
equivalently keep param=0x8204 (block converted) while forcing the downstream LPAR
profile to soft. Then v1's 0xaa5c r31->0x8202 flip would deliver a *converted* block
to the soft profile. Needs: locate shutdown_copy_params_patched + build_netemu_params
in the live stage2, byte-level, and the exact 0x8202-branch site. CAVEAT still open
(AGY_8202 line 413): netemu may not survive the soft LPAR's hardware assumptions
even with a perfect block.

## (superseded) fail-open diagnostic

We don't know the live `(r31, block[2], size)` at the hook for a webMAN-ISO launch
(Cobra's VSH ps2tonet patch may change r31, block[2], or both). Design a fail-open
LV2 trampoline at `0xaa5c` (or after shutdown_copy_params at 0xaad8, where r27=block
is populated) that:
- runs the displaced instruction and continues normally (native launch still boots),
- stores `r31`, `r30`, and `r27[0..7]`/`r27[8]`/`r27[0x118]` into free scratch
  (e.g. 0x53be00+),
Then launch the carrier normally, quit to XMB (pokes persist until reboot),
`peek.lv2?53be00` to read the captured values. From those, design v2 exactly
(which of block[2]/r31 to flip, and the block fix-up), then one console shot.


## v3 CONSOLE-TESTED 2026-12-20 — block[2] is NOT the live selector

pyghidra disasm of live stage2.cex (base 0x520000) pinned the inlined conversion
in Cobra's shutdown_copy_params 0x8204 branch: net[8]=3 at 0x530930
(`stb r25,0x8(r30)`, r30=argp), "--COBRA--" to net+9, memcpy(net+0x2A, soft+0x118,6);
r30=argp until 0x5309d4. param(r31) is dead after the 0x8202/0x8204 branches
(overwritten at 0x530c44); both branches converge at 0x530c40.

v3 = hook 0x530930 (keep displaced `stb r25,8(r30)`), then `li r0,2; stb r0,2(r30)`
(block[2]=2), b 0x530934. Self-tests 15/15; live 0x530930/0x530934 matched.
Launched twice (with record repoint; and detector with record left STOCK=absent
softemu). BOTH booted normally + placeholder. The detector did NOT black-screen,
so forcing block[2]=2 did NOT redirect to selector 2 / PS2_SW -> **block[2] of the
shutdown_copy_params argp block (r30/r27) is NOT the LPAR-profile selector sysmgr
reads.**

Combined map after 5 launches this session:
- v1 (0xaa5c flip r31 0x8204->0x8202): BLACK SCREEN = native profile + UN-converted
  block (0x8202 branch skips conversion). So param only gates conversion.
- v2 (0xaad8 block[2] flip) + v3 (0x530930 block[2]=2): inert -> block[2] not the
  selector. (v2's earlier "0xaad8 unreachable" is NOT proven -- the detector would
  stay quiet anyway since block[2] is inert.)

## v4 DIRECTION: find the TRUE profile selector source

The LPAR profile (PS2_NE vs PS2_SW) is not param and not block[2](argp). It is read
by sysmgr op 0x82 at 0x8001bf88 (`lbz r0,0x2(rX)`; P0I 3.1) from SOME block -- but
that block is not r27/argp[2]. Trace: LV2 0xaae8 SM-request (r3=r29 SM ctx, r5=r27
block, r6=r30 size) -> sysmgr op 0x82 -> what memory does 0x8001bf88's rX point at,
and where does its byte 2 come from relative to the launch. Then poke THAT.
Possible the selector lives in r29's SM context or a sysmgr-internal copy, or is a
different offset than argp+2. Needs sysmgr_80000000.asm + LV1 trace.
Caveat unchanged (AGY_8202 line 413): netemu may not survive the soft LPAR anyway.

## v4/v5 + STRUCTURAL CONCLUSION 2026-12-20 — Mechanism A is a dead end

Corrected after the 0x530930 marker test (net[8]=0 -> still booted = hook never
ran): the carrier launches NPDRM-style (argp[12]!=0 -> stage2 0x53089c bne 0x530b74),
so the 0x8204 conversion (and v2/v3 hooks) never execute. v5 moved the block[2]=2
poke to the live NPDRM path at 0x530b74 (r30=argp, confirmed via 0x530890 lbz
argp[12]). Self-tests OK, armed+readback OK. Two launches (repoint; detector with
stock record=absent softemu) BOTH booted normally + placeholder; detector did NOT
black-screen -> editing argp[2] does NOT change the profile (the SM packet sysmgr
reads at 0x8001bf88 is not argp+2).

STRUCTURAL ROOT (cobra_storage_ext.c:2414-2492):
- get_ps2emu_type(): EE bit (config[6]&1) -> PS2EMU_HW; GS bit (config[0]&0x20) ->
  PS2EMU_GX; else PS2EMU_SW. A non-BC slim has neither -> ALWAYS PS2EMU_SW.
- load_ps2emu_stage2(emu_type): `if (emu_type > PS2EMU_GX) return;` -> PS2EMU_SW
  loads NO stage2. netemu is the only emulator this hardware runs.

So the LPAR profile cannot change which emulator loads (always netemu), every
selector/block edit is inert, and forcing the soft branch only yields v1's black
screen (unconverted block) or placeholder. **Round-8 Mechanism A (run netemu under
a different/soft LPAR profile to inherit the drive) is CLOSED on this hardware.**

## Redirected direction (netemu-only, no copy — per owner)

The remaining netemu lever is NOT the LPAR profile. netemu's OWN read path (open/
DMA/ATAPI) is PROVEN working; it returns the 0x058000339b placeholder because the
BD drive withholds authed PS2 sectors until Sony drive-auth completes for the
session (ss_server1 SPU wall, 0x5004/0x29 -> status 5). The only way to make the
inserted disc play straight from the drive via netemu is to make the drive present
TDU as an AUTHENTICATED PS2 disc to the netemu partition. That is the SPU auth wall
([[disc-auth-is-secure-spu-wall]]); next work = attack drive-auth presentation, not
the LPAR profile.
