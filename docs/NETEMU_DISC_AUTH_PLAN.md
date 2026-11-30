# Plan: physical-disc auth inside ps2_netemu (0x8204 LPAR)

Goal: make the ps2_netemu guest partition (reboot param `0x8204`) authenticate
and read a genuine PS2 disc straight from the Blu-ray drive, by giving that
partition — the way GameOS/Cobra arrange it — the three things it is built
without: (1) the optical device, (2) the disc-auth through the storage manager,
(3) the resulting drive unlock. No softemu. No GameOS runtime component during
PS2 mode (LV2 is torn down then).

## What we already proved (evidence, PROVEN on console unless noted)

- From `0x8204`: `open_device(4,2,0)=0`, DMA alloc/map work; after softemu's init
  order, `storage_read(245)` **region 0 is accepted and completes** (v9/v10) —
  but the delivered buffer is `0x058000339b000000`, **not** `CD001`, identical
  to the `248` READ(10). So the command path is open; content is withheld.
- The disc-auth request `0x5004/0x29` with the exact Cobra ps3dm layout and LAID
  (`0x1070000002000001`) returns **status 5** (v8). Correct format did not help.
- No single live LV1 poke granted it: patch E (`0x165b54` `li r3,0x29`) had no
  effect; that site is not in the SW launch path.
- In GameOS the same `lv1_storage_read(245)` of LBA 16 returns real `CD001`
  (Cobra `is_psx`), and `/dev_bdvd` serves the whole disc. So the drive, the
  keys, and Sony's syscall-864 auth all work there.

## Root cause (the thing to fix)

Both status 5 and the garbage read come from one fact: the optical is **not
granted to the `0x8204` partition** for commands/auth. The `0x8202` partition
(emu/gxemu/softemu) is granted it; `0x8204` is not. This grant is set when LV1 /
the system manager **builds the LPAR**, before any netemu code runs. Therefore:

- netemu code CANNOT self-grant a device its partition was built without.
- The grant must be changed in **LV1 during the GameOS→netemu transition**, as a
  live LV1 RAM patch applied from GameOS before launch — exactly the class of
  thing Cobra does (Cobra = GameOS-side LV1/stage2 patches). This is the
  "imitate Cobra on GameOS" step, with the read happening in netemu.

## Phases (front-loaded by cheapest highest-information)

### Phase 1 — RE: find the LPAR device-grant site (offline, no console)
Find in LV1 (`local_only/fw493/lv1.elf` + `lv1_mem_*.bin`) where the PS2
emulator LPAR's device repository / bus-device grant list is built, and what
differs between the `0x8202` and `0x8204` launch profiles for the optical
(storage bus 4, dev 2). Anchor points we already have: `lv1_get_repository_node_value`
(hvcall 91), the storage-bus node, the `patch_ps2emu_entry` region near LV1
`0x165b44` (PS2 drive-auth area), and the system-manager LPAR-build path.
Deliverable: the exact LV1 structure/field/instruction that grants or withholds
the optical to a partition, and whether it is reachable in live LV1 RAM.
GATE: if the grant lives in live LV1 RAM → Phase 2. If it is baked into secure
LPAR construction reachable only via `/dev_flash` / `sysmgr_ss` image → STOP,
report (permanent-brick boundary, needs the owner's explicit decision).

### Phase 2 — RE: the status-5 origin (offline)
Trace in `ss_server1.elf` (we have `0x8001e760`/`0x800207e8`/`0x80020638`
decoded) exactly what yields status 5 for the `0x8204` caller: a partition/LAID
ACL check, or the internal drive-interface op (`f0e4`/`ee28`) failing because the
drive is unassigned. Decide whether status 5 is independent of Phase 1 (a
patchable ACL) or a downstream symptom of the missing device grant.

### Phase 3 — console probe: apply the grant, retry auth + read
Apply the Phase-1 grant as a live LV1 patch (timed at the transition, A/B/E
tooling, reboot-recoverable), plus any Phase-2 ACL patch, then run the existing
probe: `open` → DMA → `0x5004/0x29` auth → `storage_read(245)` region 0 → poll
`249` → read the buffer. SUCCESS = auth status 0 AND `CD001` in the buffer.
Fail-open, proven installer, stock restored after, standard power-off recovery.

### Phase 4 — if the read delivers content: wire it into netemu's disc path
Route netemu's `cdvd_read` to the authed `storage_read` so the emulator sources
sectors from the drive instead of an HDD ISO (netemu's `open_iso`/`ufs` reader →
optical). Then boot TDU from the drive.

## Honest risks / unknowns
- The device grant may be in secure LPAR construction we can only change via
  `/dev_flash` (brick risk) → hard stop at Phase 1 gate.
- The auth may additionally need a secure per-disc session that only GameOS
  establishes; if so a small GameOS pre-step (Cobra-style, still LV1-patch, run
  before launch) may be unavoidable — we reconsider at Phase 2/3.
- No public project has done this; total size is UNKNOWN. Each phase has a gate
  so we stop if a phase proves a hard wall.

## Delegation
- Heavy LV1/secure RE: Codex is blocked (OpenAI content filter trips on LV1
  code), so this runs inline here or via the owner's agy terminal for
  web/structure research (LV1 LPAR device assignment, sysmgr build path,
  psdevwiki/forum). Build+validate of probe SELFs runs inline (Codex also
  blocked on the probe source).
- Console install/test/recovery: inline, proven tooling.
