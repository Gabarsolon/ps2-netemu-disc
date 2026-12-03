# Disc-auth wall: secure SS storage manager (ss_server1), not LV1 LPAR text

Status of each claim: PROVEN (console/decode evidence this session) / INFERRED / UNKNOWN.

## What the +0xc0 PCI-bus-power poke test actually showed (PROVEN)

Decoded `local_only/snap_poke_118ad8.bin` (v10 probe + live poke `0x118ad8`→`b`
into SW power-on). Field map from `experiments/netemu_firmware_probe1/src/owned.c`:

- `probe_storage` (region-0 `lv1_storage_read(dev,0,16,1,4,...)`):
  - `s0` (accept) = **0** → read ACCEPTED.
  - `ares` (async) = **0** → completed, no error.
  - `d0` (first 8 bytes) = **0x058000339b000000** → NOT `CD001`.
- `probe_prerequisites`: `called=0x3b`, `cret(irq)=0`, `dma=0xc0000000`,
  `mret=0`, `closed=0` → open + IRQ connect + DMA alloc + DMA map + close ALL
  returned 0. The full device pipeline works from the `0x8204` partition.
- vuart `0x5004/0x29` auth response: status field (`+0xc38`) = **5** — unchanged
  by the +0xc0 poke.

Conclusion (PROVEN): the optical is fully reachable from the netemu `0x8204`
partition; the read SUCCEEDS and delivers a fixed **placeholder**, not disc
content. This is **drive-level auth gating**, not a device grant (device opens
and reads fine) and not a region-ACL policy denial (a denial returns
`LV1_DENIED_BY_POLICY`, not a success with `s0=0`/`ares=0`). The PS3 BD drive
withholds real PS2 sectors until Sony drive-auth completes for the session.

## Where the authenticate actually lives (PROVEN by decode)

LV1 RAM dump `lv1_mem_100000_300000.bin`, disassembled `0x165a00..0x165d20`:

- `0x165a14` = PS2EMU **load** disc-setup: retry loop `0x165b54 li r3,2; bl 0x167d50`.
- `0x165bfc` = **unload** path: `0x165cd0 li r3,0x1e; bl 0x167d50`.
- `0x167d50` is the ss-storage setup dispatcher; across the whole LV1 text it is
  only ever fed r3 = `0x5a` / `0x02` / `0x1e`.

These are exactly Cobra's two patch sites (sig A `0x165b44 0x409e00702fbe0001`,
sig B `0x165cc0 0x38800002409c0014`, both present in our 4.93 LV1). Cobra rewrites
them to `li r3,0x29` (reset + clean key) to **neutralize** auth for ISO/backups —
the opposite of what a genuine disc needs.

The authenticate params `0x46` (Authenticate BD Drive) and `0x52` (Authenticate
PS2 Disc Insert) are **absent** as `li r3,0x46`/`li r3,0x52` in this LV1 text
(only incidental hits at `0x781eb0` / `0x21ac5c`, outside the setup path). So the
`0x165xxx` layer is only the LPAR-manager **trigger**; the real authenticate runs
in the **secure SS storage manager (ss_server1)**, an isolated module
(`local_only/analysis/p0h/modules/ss_server1.elf`, Ghidra project under
`local_only/analysis/p0h/ghidra/projects/ss_server1_targeted_*`).

## Why the earlier pokes failed (INFERRED, now explained)

- "patch E" (`0x165b54` `li r3,2`→`0x29`): no effect — it changes only the trigger
  param sent to the secure manager, not whether the secure manager authenticates
  the disc for the netemu partition.
- +0xc0 PCI-bus-power stub poke: console survived, read still placeholder, auth
  still status 5 — PCI-bus power is necessary bring-up, not the content gate.

Cobra itself skips the netemu optical-auth patch by **choice**
(`storage_ext.c:3591` "no optical disc support in ps2_netemu"), not inability; but
its mechanism (reset-drive) was never meant to deliver genuine-disc content.

## The real lever (next)

The disc must be authenticated for the netemu partition's AUTH ID
(`0x1020000003000001`) by the secure SS storage manager. Options, cheapest first:

1. **Persist GameOS's authenticated drive session into the netemu partition** —
   at the transition, NOP the load reset (`bl 0x167d50` at `0x165b58`, the r3=2
   trigger) instead of changing its param, so the drive keeps the session GameOS
   established (`/dev_bdvd` + Cobra `is_psx` prove GameOS auth works). Test:
   does region-0 read then return `CD001`? Reboot-recoverable live LV1 poke.
   UNKNOWN whether the drive session survives the LPAR handoff.
2. Reach ss_server1's authenticate for the netemu AUTH ID (isolated module;
   likely needs the softemu-style secure trigger — larger).
3. Launch via the softemu (`0x8202`) secure profile, which IS granted + authed,
   carrying the netemu guest — large structural change.

Next console experiment = option 1 (NOP the load reset at the transition), since
it is the cheapest and reboot-recoverable. Build a probe variant that applies the
NOP live at the transition, then runs the existing region-0 read, and restore
stock before any further PS2 launch (an optical-opening probe is NOT fail-open).

## v11 result (PROVEN 2026-12-02, snap_v11_046.bin)

Added `0x5004/0x46` (Authenticate BD Drive) before the region-0 read, plus a
device-identity record. Fresh run (marker `...000b`, `now=0x7baaf222`):

- device identity: `of=1, bus=4, dev=2` — the opened (type-5) node is bus 4 dev 2,
  this project's established optical mapping (`disc.c` "optical drive bus 4,dev 2").
- `0x5004/0x46` → status **5** (`+0xcf8=0x05..05`), but a BD-drive-specific reply
  (`+0xd20=0x0000000580008688`) — the secure manager routed it through drive-auth
  logic and rejected the guest caller.
- post-`0x46` region-0 read unchanged: `s0=0, ares=0, d0=0x058000339b000000`.

CONCLUSION (PROVEN): NO guest-issued auth param (`0x29` or `0x46`) is accepted
from the `0x8204` partition — all return status 5. Guest-side authenticate is
dead. The lever must be outside the guest (LV1/GameOS transition, or the secure
SS manager itself). Next: offline RE of `ss_server1.elf` — origin of status 5 and
whether the netemu AUTH ID (`0x1020000003000001`) can be made to pass.

## Mechanism pinned (PROVEN by LV1 decode 2026-12-02) + the exact lever target

- `0x167d50` = the **authorized 0x5004 sender** (`li r4,0x5004; li r5,0x5000`;
  build header via `0x167dcc`, send via `0x16f890`, read reply via `0x168178`).
  It runs in the privileged LPAR-manager (HV proc 9) context, so its 0x5004 is
  accepted — unlike the guest vuart (status 5). It is called ONLY from the
  load/unload workers (sites `0x165a8c`,`0x165b58`,`0x165cd4`), always with the
  param in r3 (`0x5a`/`0x02`/`0x1e`).
- Load worker `0x165a14` (entry `0x1659c0`, reads args from the load object at
  +56/+64/+72) and unload `0x165bfc` (entry `0x165980`) are SS-storage
  method-table handlers = SLL **Load/Unload GOS** (`0x14004`/`0x14005`). Netemu
  load DOES go through `0x165a14`.
- Inside `0x165a14`, the disc-setup retry loop (`0x165b50`..`0x165b90`,
  `li r3,2; bl 0x167d50`, counter 0..59) is a CONDITIONAL sub-path, reached only
  when the branch chain at `0x165a3c`..`0x165b44` holds (results of
  `0x16d378`/`0x166358`/`0x1819c0` on the load-object args r29/r30). The netemu
  launch does NOT satisfy it → the disc-setup call never runs for netemu. This
  is exactly the "no optical disc support in ps2_netemu" behaviour, and why
  "patch E" (`0x165b54`) had no effect: that site was never executed.

### The lever (next console experiment, firmware route, reboot-recoverable)
Force the netemu load through the disc-setup branch so the privileged
`0x167d50` issues the drive op for the netemu partition's drive. Two coordinated
live LV1 pokes, timed at the GameOS→netemu transition:
1. flip the gating branch at `0x165a3c`..`0x165b44` so netemu enters the
   `0x165b50` disc-setup loop (candidate: neutralise the `bc` at `0x165b44`
   and/or `0x165b4c` that skip to `0x165bb4`);
2. if param `0x02` (load) does not itself authenticate, change the loop param
   `0x165b54 li r3,2` → `li r3,0x46` (Authenticate BD Drive), optionally add a
   `0x52` pass.
Then run the existing region-0 read probe; SUCCESS = `CD001`. Restore stock
before any further PS2 launch (optical-opening probe is not fail-open).
UNKNOWN: whether `0x02` already authenticates, and whether the branch flip is
safe mid-launch — verify the branch condition offline before poking.

## OBSTACLE: LPAR-manager text pokes revert at the PS2-mode transition (PROVEN 2026-12-02)

Poked `0x165b44`/`0x165b4c` to NOP (verified applied), launched the carrier,
and after the run both are back to their ORIGINAL words (not NOP). The PS2-mode
transition reloads/reverifies the LV1 LPAR-manager text, wiping the poke before
`0x165a14` executes (the "owned-block integrity machinery"). Snapshot
(`snap_v11_branchforce.bin`) unchanged: region-0 placeholder, auth status 5 — so
the branch was never actually forced; the run is a null.

Contrast: the sysmgr_ss `+0xc0` PCI-bus-power stub poke (`0x118ad8`) DID persist
at XMB. So the static lever must live where sysmgr_ss builds the PS2_NE LPAR
(persistent), not in the reloaded `0x165xxx` LPAR-manager text.

### Revised lever: the sysmgr_ss PS2_NE vtable
`+0xc0` was a stubbed PCI-bus-power method in the PS2_NE_LPAR vtable (vs PS2_SW's
real impl). The disc-auth/disc-setup difference is likely ANOTHER stubbed vtable
entry for PS2_NE vs PS2_SW. Next: dump the PS2_NE and PS2_SW vtables in
sysmgr_ss, diff them, find the stubbed disc-setup slot, and point PS2_NE's at the
real impl (persistent poke, same class as `+0xc0`, reboot-recoverable). Then
re-run the region-0 read probe. See [[firmware-route-state]].

## KEY ASYMMETRY (PROVEN 2026-12-02): sysmgr_ss pokes persist, LPAR-mgr pokes revert

Clean test with the AUTO-RETURNING probe (stock netemu can't be pad-exited in
PS2 mode — see memory): poked `+0xc0` (`0x118ad8` stub -> `480003f4` branch to SW
power-on), launched carrier, probe auto-returned to XMB. After the transition,
`0x118ad8` still read `480003f4` -> **the sysmgr_ss poke HELD through the PS2
transition.** Contrast: the LPAR-manager text pokes (`0x165b44/4c`) reverted.

Implication: the durable live-poke surface is **sysmgr_ss** (code base phys
`0xFB000`, vaddr `0x80000000`), not the hypervisor LPAR-manager text (`0x165xxx`).
And sysmgr_ss runs in **HV process 9**, which the public record names as an
AUTHORIZED caller of the SS `0x5004` storage service. So the auth lever belongs
in sysmgr_ss.

Caveat: with `+0xc0` live the probe did NOT write a fresh snapshot (stale `now`),
so no region-0 read under live `+0xc0` yet — the SW-power-on path changed the
launch enough that the probe's ownership/shutdown-snapshot gate (needs
`count==100`) did not fire. A fresh read under live `+0xc0` is still needed.

### Revised persistent lever
Patch the sysmgr_ss drive-setup method `+0x68` (`0x8001dd00`, byte-identical
across PS2_NE/PS2_SW, polls `/dev/rbd0` 60x) to ALSO issue `0x5004/0x46`
(Authenticate BD Drive) — it runs in HV-proc-9 (authorized), persists through the
transition, and runs during every netemu launch. If softemu's authenticated
drive comes from this same `+0x68` (identical code) plus `+0xc0` power, then
`+0xc0` + `+0x68`-already-auth may be all netemu needs; verify by getting a fresh
region-0 read under live `+0xc0`. Analyse `0x8001dd00` offline next.

## OFFLINE RESULT 2026-12-02: the disc-setup vtable, and a table-agnostic 4-poke lever (PROVEN by ELF decode)

Full offline RE of the sysmgr_ss storage vtables (`local_only/analysis/p0i/modules/sysmgr_ss.elf`,
pyghidra disasm, `scratch/decomp_sysmgr_slots.py`). Two corrections to the earlier `+0xc0` framing,
then the real lever.

**Geometry.** The sysmgr_ss vtables are 16 entries (`+0x00..+0x78`), not larger. The
old `dump_vtables.py` iterated to `0x100` with `vt_ne`/`vt_sw` only `0x90` apart, so every
slot `>= 0x90` (the reported `+0xc0..+0xd8` "block") was reading PAST the 16-entry table into
the next sibling table = artifacts. The real per-partition differences are only at slots
`+0x10`, `+0x18`, `+0x30..+0x48`, `+0x78`.

**The disc-setup slots (`+0x30..+0x48`).** Four sibling 16-entry tables exist
(`0x8003e220` T1, `0x8003e2b0` T2, `0x8003e340` T3, `0x8003e3d0` T4; also T5 `0x8003e460`,
T6 `0x8003e4f0`). Only **T3 (`0x8003e340`) carries the REAL disc-setup impls** at
`+0x30..+0x48`; the five other tables stub those four slots:

| slot | T3 real impl | stub (all 5 other tables) | what it does |
|---|---|---|---|
| +0x30 | `0x8001decc` | `0x8001dad8` (`li r3,1;blr`) | PCI-bus **power on** (`0x8002345c(1)`; logs "power on pci bus failed") |
| +0x38 | `0x8001de64` | `0x8001dae0` (`li r3,1;blr`) | PCI-bus **power off** ("power off pci bus failed") |
| +0x40 | `0x8001de14` | `0x8001dae8` (`li r3,0;blr`) | **bd-drive setup A** → `0x8001dddc(·,2)` → `0x80032f28(2)` |
| +0x48 | `0x8001ddb4` | `0x8001daf0` (`li r3,0;blr`) | **bd-drive setup B** → `0x8001dd50(·,2)` → `0x80032f48(2,·)` |

`+0x68` (`0x8001dd00`) is shared by ALL tables and is only a `/dev/rbd0` readiness poll
(`0x80020454`, 60x, 5 s waits) — NOT auth. So "+0x68 already authenticates" is FALSE, and the
earlier `+0xc0`-only console poke actually poked `0x8001dad8` = the **+0x30 power-on stub** alone
(its branch word `0x480003f4` = `b 0x8001decc`); it never touched the real bd-drive-setup at
`+0x40/+0x48`. That is exactly why power came up but content stayed a placeholder.

The `param = 2` fed to `0x80032f28`/`0x80032f48` is the same load/setup trigger the LV1
LPAR-manager sends as `li r3,2; bl 0x167d50` (`0x165b54`). So the sysmgr_ss `+0x40/+0x48`
methods ARE the persistent, HV-proc-9 (authorized) origin of the drive op the guest cannot issue.

**Table-agnostic lever (the four stubs are slot-exclusive).** `0x8001dad8/dae0/dae8/daf0`
each appear 5x and ONLY at their one slot (`+0x30/+0x38/+0x40/+0x48`). So four live code pokes
that branch each stub into T3's matching real impl enable real power + bd-drive setup in EVERY
non-T3 PS2 profile at once — no need to resolve which table PS2_NE binds. Each is a self-contained
tail-branch (the real impl builds its own frame, uses global state not object state, returns to the
vtable's caller). Reboot-recoverable live RAM pokes in sysmgr_ss text (code base phys `0xFB000`):

| poke phys | stub -> impl | poke word |
|---|---|---|
| `0x118ad8` | `0x8001dad8` -> `0x8001decc` (+0x30 power-on) | `0x480003f4` |
| `0x118ae0` | `0x8001dae0` -> `0x8001de64` (+0x38 power-off) | `0x48000384` |
| `0x118ae8` | `0x8001dae8` -> `0x8001de14` (+0x40 bd-setup A) | `0x4800032c` |
| `0x118af0` | `0x8001daf0` -> `0x8001ddb4` (+0x48 bd-setup B) | `0x480002c4` |

Stock live bytes expected: `0x118ad8`/`ae0` = `386000014e800020` (`li r3,1;blr`),
`0x118ae8`/`af0` = `386000004e800020` (`li r3,0;blr`).

NOT fail-open (enables optical bring-up in netemu). Reboot (or re-poke back to the stub words)
clears all four before any ordinary PS2 launch. Next console experiment: apply the 4 pokes live
at XMB, launch the carrier under the region-0 read probe, and check whether region-0 now returns
`CD001` instead of the `0x058000339b...` placeholder. See [[firmware-route-state]].

## CONSOLE ATTEMPT 2026-12-02 (evening): lever ready, but the diagnostic flush pipeline is broken

Validated the whole lever against the live console and attempted the region-0 read, but the
probe's snapshot never reached HDD. Findings:

- **Live addresses validated (PROVEN):** peeked all four stubs at XMB; they read EXACTLY the
  offline-predicted stock words (`0x118ad8`/`ae0` = `386000014e800020`, `0x118ae8`/`af0` =
  `386000004e800020`). The offline->live mapping (code base phys `0xFB000`) is confirmed. The
  pokes apply and revert cleanly (poke + peek-verify both directions), reboot-recoverable.
- **BLOCKER (not caused by the pokes): the region-0 read probe writes no snapshot to
  `/dev_hdd0/tmp/netemu_log.bin` in the current console state.** All runs returned an all-zero
  64 KiB log. Ruled out, each by a dedicated run: (a) the bd-setup pokes (the no-poke control
  fails identically); (b) PS-tap timing (tried the tap at +7 s, +17 s, +27 s into the PS2 window;
  measured boot->offline = 18 s and a 48 s PS2 window, 18 s..66 s); (c) the A+B / ss_server1
  bypass patches (`tools/patch_all_live.py`) were STOCK (the recovery reboot cleared them, since
  they are reboot-recoverable); re-applied all five and the flush STILL did not fire; (d) the
  maintained runner `tools/run_test.py` fails the same way.
- The last fresh snapshot was `snap_v11_046.bin` at 17:55 today, BEFORE the hard-freeze +
  servo-recovery reboot. The flush broke somewhere across the `+0xc0`/branch-force experiments
  and that power-cycle. Candidate causes not yet tested: the carrier ISO's per-game webMAN
  `.CONFIG` is disabled (`Buzz! The Schools Quiz (Europe).iso.CONFIG.agy-off`, and
  `SCES_549.41.CONFIG.agy-off`) — an 80-byte netemu patch blob agy turned off; and the inserted
  physical disc (SCES_549.41) may be interfering with the carrier boot (the `/dev_bdvd` listing
  was unstable across runs). Both touch owner/agy-managed console state.
- Console left CLEAN after every run: stock netemu `bad3e45c`, all four stubs stock, all five
  `patch_all_live` patches reverted to stock, XMB online.

**Next:** restore the diagnostic flush before re-testing the lever — re-enable the carrier's
`.CONFIG` (rename `.agy-off` back) and/or resolve the physical-disc interference, then reproduce
a fresh placeholder snapshot (the known-good baseline) and only then apply the 4 bd-setup pokes
and read region-0. The lever itself is fully analysed and staged. See [[firmware-route-state]].

## CONSOLE ATTEMPT 2026-12-03: flush restored, 4-poke lever applied live -> NO effect (negative result)

The diagnostic flush is fixed and the staged lever was finally tested on hardware. Result: the
four bd-setup pokes change nothing in the guest-optical read path.

**Flush restored.** A plain CONFIG-only run (carrier `.CONFIG` renamed back from `.agy-off`,
v12 installed, no A+B patches, 40 s window) STILL wrote no snapshot ("NO NEW RUN"). After also
applying the five `tools/patch_all_live.py` LV1 patches (ss_server1 x3 + ss_server3 x2) and
widening the window to 60 s, the probe delivered a fresh snapshot (sha `87ede5ef`, a new boot TB) --
the known-good placeholder baseline. So the flush needs the A+B patches live, not just the CONFIG.

**Lever test (PROVEN negative).** With the baseline reproduced, applied the four bd-setup stub
pokes live at XMB (`scratch/apply_pokes.py apply`; all four peek-verified
`386000xx -> 4800xxxx`), then ran the probe again (fresh snapshot sha `aa90a19d`). The optical
read path was byte-identical to the no-poke baseline:

- `region0_read`: storage_read status 0, async 0, `first8 = 0x058000339b000000`, `delivered: placeholder`
- `atapi_read10` (READ(10)): ret 0, `data8 = 0x058000339b000000`, `signature: inq_stale`
  (the READ left the buffer at the earlier INQUIRY bytes -- zero sector bytes delivered)
- VUART auth `0x5004/0x29`, `0x5005/0x13`, `0x5004/0x46` (AUTHENTICATE BD drive): all still `status 0x5`
- device unchanged: opened 0, bus 4 / dev 2, IRQ connect 0, DMA map 0, close 0

**Conclusion.** Enabling real PCI power + real bd-drive setup (the sysmgr_ss T3 impls) in the PS2_NE
partition does NOT make the drive deliver PS2 sectors to the guest. The reads "succeed" (status 0)
but transfer zero bytes -- classic unauthenticated-media behavior. Authentication, not power/setup,
is the wall, and it is enforced by the secure SS manager (ss_server1) on the isolated SPU: every
guest-reachable auth op returns status 5, and no LV1-pokable lever (bd-setup, ss_server1/ss_server3
dispatch bypasses) changes that. The guest-optical (firmware) route for live PS2-disc sector
delivery is now comprehensively walled and the 4-poke lever hypothesis is closed. Console left clean
(stock netemu `bad3e45c`, all pokes/patches stock, XMB online). See [[firmware-route-state]].

## CONSOLE ATTEMPT 2026-12-03 (test 2): dev_bdvd release -> NO effect (negative)

Tested whether releasing Cobra's GameOS hold on the drive interface (the ss_server1 decode's
"drive interface open() failed / owned by the GameOS session that mounts dev_bdvd") lets the
PS2_NE LPAR authenticate + read. NOTE: webMAN `eject.ps3`/`insert.ps3` on this box are SOFTWARE
fake-events (do_umount / events 4,8 / 7,3), NOT physical motor commands -- the disc never moves;
`eject.ps3` unmounts dev_bdvd, `insert.ps3`+`refresh.ps3` remount it (verified: dev_bdvd gone then
back, disc SCES_549.41 still physically present throughout).

Setup: v12 installed, 5 `patch_all_live` LV1 patches + 4 bd-setup pokes live, then `eject.ps3`
(dev_bdvd software-unmounted, disc in), launch Buzz carrier + probe (fresh snap sha `9b6a63ab`).
Result BYTE-IDENTICAL to the mounted-dev_bdvd baseline:

- VUART auth `0x5004/0x29`, `0x5005/0x13`, `0x5004/0x46`: all `status 0x5`
- `region0_read`: `first8 = 0x058000339b000000`, placeholder
- `atapi_read10`: `inq_stale` (zero sector bytes)

**Conclusion.** The drive's de-auth in the PS2_NE LPAR is INDEPENDENT of GameOS/Cobra mount state:
releasing the dev_bdvd hold changes nothing. The drive is re-initialized / de-authed for the SW
partition on LPAR takeover regardless of what GameOS did -- the non-persistence wall
(AGY_COBRA_FEED_FINDINGS, Calyps0man) is confirmed from the console side. Combined with the
2026-12-03 lever negative, every grounded firmware-route variable is now exhausted:
device-assignment (softemu init: region 0 accepts), power/setup (4-poke lever: no effect), auth
format (correct ps3dm: status 5), auth-site poke (patch E: no effect), GameOS hold release
(dev_bdvd eject: no effect). All end at: reads complete with 0 bytes, auth status 5, SPU-enforced
(ss_server1), unreachable from PS2_NE. The guest-optical (firmware) route is closed.

Remaining straight-from-drive path = 0x8202/softemu (ps2_softemu retains CDVD/ATAPI + ps2_disc_auth
under the drive-owning 0x8202 profile; large new effort, no public netemu precedent). Proven
fallback (a copy) = rip dev_bdvd -> HDD PS2 ISO. Console left clean (stock netemu bad3e45c, all
pokes/patches stock, dev_bdvd remounted, XMB online). See [[firmware-route-state]].

## CONSOLE ATTEMPT 2026-12-03 (test 3): AUTHENTICATE lever (un-gate sysmgr_ss 0x5004/0x46) -> NEGATIVE

Offline RE (our own sysmgr_ss.elf disasm) found the ONLY 0x5004/op-0x46 (Authenticate
BD Drive) caller in sysmgr_ss: `0x8001d998 bl 0x80026eb0` (0x80026eb0 = `li r3,0x46; bl
0x80026e08`; 0x80026e08 = generic 0x5004 issuer via sender 0x8002be44/0x8002bf50, retry
up to 59x). It sits in the "unload guestos" / partition-teardown function `0x8001d84c`,
GATED at `0x8001d994` by `blt cr7,0x8001d9b0` (skip authenticate when r29<0). r29 is
forced negative when PS2-emu mode word [c0000578] == 1 or 0x11 -> netemu path skips the
authenticate; softemu-class modes fall through and authenticate. This is on the
sysmgr_ss text surface PROVEN to PERSIST through the PS2 transition.

Console test: installed v12 probe, applied 5 A+B patches, poked the gate NOP
(0x118994: 419c001c->60000000) PLUS the 4 bd-setup pokes (power + bd-drive setup),
launched carrier (60s). Fresh snapshot (sha 9cedffc0):
- region0_read.first8 = 0x058000339b000000 (placeholder), delivered=placeholder
- atapi_read10 = inq_stale, 0 sector bytes
- guest 0x5004/0x46 = status 0x5 (guest LAID rewrite, expected)

Forcing the sysmgr_ss authenticate at the transition did NOT deliver real sectors to
the netemu guest. The un-gated authenticate 59x-retry stalled the PS2->XMB EXIT
teardown (webMAN did not return in 3 min; recovered via AC cycle + servo power-on).
NOT fail-open. Consistent with the proven de-auth on 0x8204 LPAR takeover: any auth
established at teardown is undone when the netemu LPAR is constructed. Power + bd-setup
+ authenticate (full softemu-equivalent sequence) from the persistent sysmgr_ss surface
is still insufficient. Console left clean (stock bad3e45c, patches stock, pokes cleared).

## CONSOLE ATTEMPT 2026-12-03 (test 4): P1-B drive-off skip + auth lever -> NO FREEZE, but no fresh snapshot (INCONCLUSIVE on read)

Round-4 lever (opencode step-5-preview analysis, every offset byte-verified vs
local_only/lv1_mem_100000_300000.bin; reference/AGY_ROUND4_FINDINGS.md section 5):
keep the test-3 AUTH gate NOP (0x118994: 419c001c->60000000) + the 4 bd-setup pokes,
PLUS P1-B: skip the teardown drive-OFF so the un-gated 0x5004/0x46 authenticate is the
LAST privileged drive op before the netemu LPAR is constructed.
  0x1189bc: beq cr7,0x8001d9c8 (419e000c) -> uncond b 0x8001d9c8 (4800000c)
  skips 0x8001d9c0/c4: li r3,0; bl 0x80032fa8 (HV 0x139 drive-OFF)
All on the persistent sysmgr_ss text surface. Applied + readback-verified (6/6).

RESULT:
- NO FREEZE. webMAN returned cleanly, console stayed at XMB (contrast test 3, which
  hung the PS2->XMB exit on the auth 59x retry). P1-B removing the drive-off let the
  auth path complete without stalling the exit. That is a real behavioural change.
- BUT no fresh snapshot: /dev_hdd0/tmp/netemu_owned_snapshot.bin still held test-3's
  file (sha 9cedffc0, byte-identical). The probe's TERMINAL snapshot gate (count==100
  over the 20s window) did not fire on the clean/fast return -- same "stale now" class
  as the +0xc0 note (lines ~170). So region-0/auth status for THIS run is UNKNOWN.

Net: the drive-off-skip hypothesis could not be read out because the probe does not
snapshot on a clean fast auto-return. NEXT = probe build change (flush on clean return,
not only on a stalled TERMINAL tick), then re-run the same lever. Console left clean
(stock bad3e45c, all 6 pokes reverted, all 5 A+B patches STOCK, XMB up).

UPDATE 2026-12-03: that probe build change is DONE offline (v13, see
reference/AGY_ROUND5_PROBE_FIX.md): the disc-init shutdown hook now promotes
through the same guarded TERMINAL ladder and flushes the honest partial-timer
snapshot on a clean return; marker 0x4f574e375a00000d. Offline gates all pass
(decoder 8/8, build store audits PASS, PC emulation PASS 220/220 cases, store-site
coverage 249/249). SELF sha 646823b52da449d34733754069a5d2a37f92b6473bbd7776fae4bda5f6b9969d,
NOT installed yet. The console test-5 run (same test-4 lever + v13 SELF through the
owner-run installer) is the next action.

## CONSOLE ATTEMPT 2026-12-03 (test 5): v13 probe + P1-B lever -> conclusive read, NEGATIVE

Round-5 built a v13 probe (flush on clean auto-return; marker 0x4f574e375a00000d;
build reproduced on my own build.py: sha 646823b5, ir_audit PASS_BOUNDED_STORE_POINTERS,
assembly_audit PASS_ALL_STORE_WORDS_MATCH, decrypt_roundtrip_exact). Re-ran the exact
test-4 lever (gate NOP 0x118994 + P1-B drive-off skip 0x1189bc + 4 bd-setup pokes).

Fresh snapshot sha 597ace8b, delivery=stalled_terminal (the probe got its full 20s/
count==100 window during the 60s run; webMAN returned clean, no freeze):
- region0_read.first8 = 0x058000339b000000 (placeholder), delivered=placeholder
- atapi_read10 = inq_stale, 0 sector bytes
- 0x5004/0x46 status = 0x5

CORRECTION to test 4: test 4 was NOT a stale/missing snapshot. v12 produced byte-identical
output (9cedffc0) because the READ RESULT was identical placeholder; v13's different hash
(597ace8b) is only the marker bump, not a changed read. The region-0 read is UNCHANGED across
tests 3/4/5.

CONCLUSION: the full softemu-equivalent sequence on the persistent sysmgr_ss surface --
PCI power + bd-drive setup + un-gated 0x5004/0x46 authenticate + P1-B (authenticate is the
LAST privileged drive op before LPAR construct) -- still delivers 0 sector bytes and auth
status 5. P1-B removed test-3's exit-freeze but changed nothing about the read. The 0x8204
netemu LPAR construction undoes/ignores any pre-construct authenticate. Conclusively negative.

NEXT (per reference/AGY_ROUND4_FINDINGS.md section 1.2): the selector-4 fork in 0x80020d78 --
netemu SKIPS the 0x40-byte clear at c000d36b (0x80020da0 beq cr7,0x80020db8). Force netemu to
RUN that clear (make it build the SW profile block), or P3 (run netemu under selector 2).
Console left clean (stock bad3e45c, 6 pokes reverted, 5 A+B patches STOCK, XMB up).

## CONSOLE ATTEMPT 2026-12-03 (test 6): (C) ability-strip NOP -> NEGATIVE; then webMAN instability

Round-6 opencode analysis (reference/AGY_ROUND6_FINDINGS.md): the selector-4 0x40-byte-clear
skip at 0x80020d78 is a semantic NO-OP (the c000d36b extra-param block is already zero), so
rejected. Only remaining structural lever = P3 (netemu image under the SW/soft record). One
cheap pre-P3 single-word test was endorsed: (C) = round-4 Lever 1, the ability-strip NOP.

(C) = NOP the NE-ctor ability strip at 0x8001e334 / phys 0x119334 (7c004838 and r0,r0,r9
-> 60000000), so the netemu SM object keeps the full SW-class ability word at obj+0x1c8
(incl. bits 0x02000008). Applied atop the full lever (gate NOP + P1-B + 4 bd-setup), 7 pokes,
all readback-verified. Launched with run_test.py --keep (probe auto-returns; no ps3_bt_pad,
so NO WSL this run).

RESULT (fresh snapshot 8fe61a68, probe auto-returned clean):
- region0_read.first8 = 0x058000339b000000 (placeholder), delivered=placeholder
- atapi_read10 = inq_stale, 0 sector bytes; 0x5004/0x46 status = 0x5
NEGATIVE. The netemu object's reduced authority word is NOT the blocker either. Ability-word
hypothesis eliminated. (A) no-op + (C) negative => P3 is the only remaining lever.

POST-TEST: webMAN went into a severe flapping/unstable state during cleanup (up ~16s / down
~36s cycles). All 7 pokes WERE reverted to stock (readback-verified, with retries) and the 5
A+B patches verified STOCK. UNRESOLVED: the netemu FILE on flash could not be re-verified /
stock-restored because the dev_blind install cycle could not complete through the flapping, and
the AC-cycle recover was blocked by the auto-mode classifier. The probe netemu (v13) may still
be installed -- inert at XMB, but NOT fail-open on a PS2 launch. Needs: stabilize webMAN (AC
cycle / power button) then restore stock ps2_netemu.self before any PS2 game is started.

RESOLVED 2026-12-03 23:53 (round-6 opencode): the "netemu FILE restore pending" note above is
cleared. webMAN is stable again (HTTP 200, XMB 72 W) and the flash file was re-read over FTP and
hash-verified: `/dev_flash/ps2emu/ps2_netemu.self` = **bad3e45c9a81f25726e414b146ea5a112f28216ab4bdd2fd9f5c81b33d04c80a**
(the stock Evilnat 4.93 netemu) — the flapping install cycle did complete the restore before it
lost the connection. Console is clean and fail-open: all 7 pokes reverted (readback-verified),
5 A+B patches STOCK, stock netemu on flash, XMB up. No PS2 launch is needed or planned from here.
