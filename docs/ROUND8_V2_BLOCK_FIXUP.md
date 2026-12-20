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

Fallback if v2 also black-screens: netemu cannot run as a disc-reading guest under
any profile -> the straight-from-drive goal needs a real softemu (absent from 4.93)
or the proven HDD-rip copy.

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

## NEXT STEP: fail-open diagnostic (low brick risk) BEFORE any v2 flip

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

