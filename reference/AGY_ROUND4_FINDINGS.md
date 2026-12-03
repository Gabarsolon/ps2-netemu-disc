# Round-4 findings: the PS2_NE constructor asymmetry — and the one lever to run next

Round-4 analysis deliverable (console-test plan). Analysis source: `local_only/opencode_round4.log`
(the prior report write died on a stream error; the analysis itself is intact and was NOT re-run).
All addresses are **Windows-native `C:` paths**; no WSL, no cross-platform assumptions.

Console: PS3 slim CECH-25xx, Evilnat 4.93 + Cobra, webMAN MOD 1.47.48, at `192.168.0.169`.
Decode base: `local_only/analysis/p0i/modules/sysmgr_ss.elf` (4.93) and the Ghidra text dump
`local_only/normal_exit_analysis/sysmgr_80000000.asm` (same image).
Live-confirmed code geometry: sysmgr_ss text LOAD, **vaddr `0x80000000` ↔ phys `0xFB000`**, so
`phys = vaddr − 0x80000000 + 0xFB000`. (Same mapping that validated the four live stub pokes at
`0x118ad8`/`0x118ae0`/`0x118ae8`/`0x118af0` — those peeked exactly as predicted from the ELF.)

**Marker legend.** `[PROVEN-internal]` decoded from this project's own 4.93 image dumps
(project-internal static analysis, not a public source). `[PROVEN-console]` observed on the owner's
console in earlier runs, treated as input. `[INFERRED]` follows from cited facts but is not literally
stated anywhere. `[UNKNOWN]` no evidence either way.

---

## 1. What round 4 proved

### 1.1 The ability-word asymmetry is a ctor property, not a vtable property

`[PROVEN-internal]` Two of the six sibling 16-entry method tables in `sysmgr_ss` are bound by two
constructors that are **byte-identical for their whole body** and differ only in what they store into
the freshly built System Manager object:

| | shared legacy ctor `0x8001e2a8` (also its twin `0x8001e248`, the GX path) | netemu ctor `0x8001e308` |
|---|---|---|
| prologue call | `bl 0x8001e02c` (`0x8001e2bc`) | `bl 0x8001e2a8` (`0x8001e31c`) — **inherits everything above, then overrides** |
| `obj+0x000` vtable ptr | `0x8003e2b0` (T2, legacy/SW class), `ld r10,-0x6EF8(r2)` @ `0x8001e2c4` | `0x8003e220` (T1, netemu class), `ld r11,-0x6EE8(r2)` @ `0x8001e324` |
| `obj+0x1c8` ability word | `or 0x201 0000 0000 226C` → the legacy class | same, **then** `and r0,r0,r9` (r9 = `0xFFFFFDFF_0000FFF7`) **then** `or 0x0040<<32` |
| `obj+0x008` | `2` | `3` (`li r0,3` @ `0x8001e340`) |
| `obj+0x018` (class byte) | `2` (`stb r9,0x18` @ `0x8001e2dc`) | `4` (`stb r0,0x18` @ `0x8001e34c`) |

`[PROVEN-internal]` The two live ability masks, read straight out of the LV1 SPP record block in
`local_only/lv1_mem_*.bin`, differ in exactly the direction the ctor predicts:

| record | phys | live ability (8 bytes) |
|---|---|---|
| `PS2_SW_LPAR` | `0x12b36c` | `00 00 00 00 02 01 22 6d` → `0x0201226D` |
| `PS2_NE_LPAR` | `0x12b65c` | `00 00 00 00 00 41 22 65` → `0x00412265` |

`0x0201226D` / `0x412265` also match the public psdevwiki `PS2_Emulation` ability-mask table
(reproduced in `reference/AGY_8202_GRANT_FINDINGS.md` §1.3) — so the offline decode and the live
word and the public doc all agree. `[PROVEN-internal]`

Bit-level, verified from those two words:

- **`SW & ~NE = 0x02000008`** — the netemu ctor *clears* two bits, `0x02000000` and `0x00000008`.
- **`NE & ~SW = 0x00400000`** — the netemu ctor *adds* one bit, `0x00400000`.

`[PROVEN-public]` (psdevwiki `PS2_Emulation`, lines 2725–2727, as cited in the 8202 doc):
`0x00400000` = "Reboot into netemu LPAR (using opcode `0x8204`)";
`0x00000008` = "Reboot into PS2/GX/SOFT LPAR (using opcode `0x8202`)".
`[UNKNOWN]` the meaning of bit `0x02000000`.
`[INFERRED, high]` So the netemu System Manager object is not merely *routed differently* — it is
constructed with a **deliberately reduced authority mask**: it keeps (and adds) the netemu selector
authority, and it strips the soft-class (`0x8202`) authority bit plus one more undocumented bit.
That is the same fact Cobra expresses as "no optical disc support in `ps2_netemu`", but at the
authorization layer rather than the dispatch layer.

### 1.2 The ability word is read as *decision state*, by eight sites, before the guest runs

`[PROVEN-internal]` `obj+0x1c8` is read at (each an `ld rX,0x1c8(...)` immediately followed by a bit
extract / mask and a branch):

```
0x80018a1c  0x8001903c  0x800199d4/98e8/9fc  0x8001a140/1a300/1a410/1a5a0
0x8001b3d8 … 0x8001df98 region  0x8001bf20  0x8001bf98  0x8001bfbc  0x8001bfdc  0x8001bff0
0x8001c764  0x8001cb28  0x8001cd34  0x8001d568  0x8001d928
```

Two of these are launch-time deciders, i.e. they execute in the same window as our probe:

- `0x8001bf88` — the restart-packet selector decode: the packet's mode byte is `4` for netemu, then
  ability bits at `0x8001bf98` (`rlwinm r0,r0,0,9,9`), `0x8001bfbc` / `0x8001bfdc`
  (`rlwinm r0,r0,0,0x1d,0x1d`), `0x8001bff0` (`rlwinm r0,r0,0,0x1c,0x1c`) and the **class byte**
  test `lbz r11,0x18(r4)` / `cmpwi cr7,r11,0x4` (`0x8001bfa8`) decide which launch branch is taken,
  and `0x8001bf3c` writes the launch mode word `c0000578 = <mode byte>`.
- `0x8001d928` — in the unload/teardown path, `rlwinm r0,r0,0,6,6` on the same word gates
  `ori r0,r0,0x80` on the teardown flags.

`[INFERRED]` Every lever tested so far changed *method dispatch* (which function a vtable slot
points at). Nobody has touched the ability word, which is what these deciders actually branch on.
It is the one decision surface in the persistent region that has never been poked.

### 1.3 The `c0000578` gate (`0x8001d994`), re-decoded — with a correction

`[PROVEN-internal]` `c0000578` is the PS2-emu mode word. `[PROVEN-internal]` Verified words:

| vaddr | phys | stock word | instruction |
|---|---|---|---|
| `0x80019c60` | `0x114C60` | `90090000` | `stw r0,0x0(r9)` — mode word := `0x82` |
| `0x80019d14` | `0x114D14` | *(same shape)* | second `0x82` writer |
| `0x80018d24` | `0x113D24` | *(same shape)* | mode word := `2` |
| `0x8001bf3c` | `0x118F3C` | *(same shape)* | mode word := packet mode byte |
| `0x80018af0` | `0x113AF0` | *(same shape)* | mode word := `2` |
| `0x8001bf80` / `0x8001c070` | `0x118F80` / `0x119070` | *(same shape)* | mode word := `0x32` |

The gate itself, in the unload-teardown function `0x8001d84c`:

```
0x8001d990  2fbd0000   cmpdi cr7,r29,0
0x8001d994  419c001c   blt   cr7,0x8001d9b0     <-- poke site (phys 0x118994)
0x8001d998  48009519   bl    0x80026eb0        <-- the 0x5004/op-0x46 issuer
```
`[PROVEN-internal]` and `r29` is set negative (`li r29,-1`) **only when the mode word is `1` or
`0x11`** (`0x8001d87c..0x8001d890`). For any other value — including `0x82`, the netemu-launch mode
byte written at `0x80019c60`/`0x80019d14` — `r29 = 0`, `blt` is **not** taken, and the authenticate
call at `0x8001d998` **is already executed**.

**Correction to `docs/SPU_AUTH_WALL.md` (INFERRED, console-negative).** That doc's §"AUTHENTICATE
lever" §3 test-3 conclusion says the netemu path "skips the authenticate" and that NOPing
`0x118994` forces it. My decode says the opposite polarity: for the netemu mode byte the branch is
already falling through, so NOPing it changes nothing on that path. This explains why the round-3
gate NOP produced no content change, and why the doc had to additionally invoke a "59× retry stalled
the exit" story. **`[UNKNOWN]`** which is right: the *value* of `c0000578` at the moment the teardown
runs has never been read off the console, and no writer of `1`/`0x11` has been located in the 4.93
text (writers seen: `0x82`, `2`, `0x32`, packet mode byte). Do not build the next experiment on the
doc's polarity claim.

### 1.4 Full site table for the three parts of the ctor asymmetry

All words below are `[PROVEN-internal]` — verified **twice**: (a) decoded out of
`local_only/analysis/p0i/modules/sysmgr_ss.elf` at vaddr, and (b) read back out of the live LV1 RAM
dump at phys. The `0x1193xx` window words are `[PROVEN-internal]` from the LV1 dump only; the four
`0x118ad8`-family words were additionally **peek-verified live at XMB** `[PROVEN-console]`.
**Re-peek all of these at XMB immediately before any poke, as a pre-flight.**

| vaddr | phys | stock word | meaning |
|---|---|---|---|
| `0x8001e308` | `0x119308` | `f821ff71` | NE ctor entry (`stdu r1,-0x90(r1)`) |
| `0x8001e31c` | `0x11931C` | `4bffff8d` | `bl 0x8001e2a8` — the *only* call site of the NE ctor, from `0x8001d190` |
| `0x8001e320` | `0x119320` | `3d20fdff` | `lis r9,-0x201` (mask high half) |
| **`0x8001e324`** | **`0x119324`** | **`e9629118`** | `ld r11,-0x6EE8(r2)` → `TOC[c000c058]` = `0x8003e220` = the **T1 vtable pointer** |
| `0x8001e328` | `0x119328` | `6129fff7` | `ori r9,r9,0xfff7` (mask low half → r9 = `0xFFFFFDFF_0000FFF7`) |
| `0x8001e32c` | `0x11932C` | `e81d01c8` | `ld r0,0x1c8(r29)` — load the SW-inherited ability word |
| `0x8001e330` | `0x119330` | `f97d0000` | `std r11,0x0(r29)` — install T1 as the object's vtable |
| **`0x8001e334`** | **`0x119334`** | **`7c004838`** | **`and r0,r0,r9` — strips ability bits `0x02000008`** |
| `0x8001e338` | `0x119338` | `64000040` | `oris r0,r0,0x40` — adds `0x00400000` (netemu authority) |
| `0x8001e33c` | `0x11933C` | `f81d01c8` | `std r0,0x1c8(r29)` — store the netemu ability word |
| `0x8001e340` | `0x119340` | `38000003` | `li r0,3` → `std r0,0x8(r29)` (`obj+0x008 = 3`) |
| `0x8001e348` | `0x119348` | `38800004` | `li r0,4` → `stb r0,0x18(r29)` (`obj+0x018 = 4`, the class byte) |

About `0x8001e324` specifically, since it was called out: the live word is **`0xE9629118`**, and it
decodes as **`ld r11,-0x6EE8(r2)`** — a TOC-relative load whose base is `r2` (the TOC anchor), whose
displacement is `-0x6EE8`, and whose resolved value is `0x8003e220`. The shorthand
"`ld r11,0x118(r9)`" that came with that note does **not** match the encoding (wrong register, wrong
displacement); the word `0xE9629118` is the part to rely on, and both the ELF and the live LV1 dump
agree on it. `[PROVEN-internal]`

`[PROVEN-internal]` For completeness, the sibling 16-entry tables, resolved out of the ELF, differ
only at the slots shown (this is what the levers below actually move):

| slot | T1 (netemu) | T2 (legacy/SW) | T3 (real disc-setup) |
|---|---|---|---|
| `+0x10` | `c0005e28` | `c0005db0` | `c0005df8` |
| `+0x18` | `c0005e10` | `c0005d98` | `c0005de0` |
| `+0x30` | `c0005c18` | `c0005c18` | **`c0005f18`** (power-on) |
| `+0x38` | `c0005c30` | `c0005c30` | **`c0005ee8`** (power-off) |
| `+0x40` | `c0005c48` | `c0005c48` | **`c0005eb8`** (bd-setup A) |
| `+0x48` | `c0005c60` | `c0005c60` | **`c0005e88`** (bd-setup B) |
| `+0x78` | `c0005e40` | `c0005ca8` | `c0005ca8` |

T1 vs T2 differ at **3** slots (`+0x10`, `+0x18`, `+0x78`); T1 vs T3 differ at **7**.
T2 and T3 are identical at `+0x30..+0x48`, and both stub those four slots relative to T3.
`[PROVEN-internal]` This matters for ranking: `+0x78` in the netemu table is the netemu
parameter-block loader (`0x8001dca0`, sees the `0x40`-byte block) per
`reference/AGY_8202_GRANT_FINDINGS.md` §4.1 — repointing the whole table away from T1 would drop it.

---

## 2. The single best next lever

### Lever 1 (recommended) — restore the SW-class authority mask on the PS2_NE SM object

**Poke one instruction to a NOP, in the netemu constructor.**

| | |
|---|---|
| vaddr | `0x8001e334` |
| phys | `0x119334` |
| verified stock bytes | `7C004838` = `and r0,r0,r9` |
| **poke word** | `60000000` (PPC `nop`) |
| size | 4 bytes, one word, one site |

**What it does, mechanically.** `0x11931c` calls the *legacy* ctor `0x8001e2a8`, which builds the
object with the SW-class ability word and the SW-class table, and stores it at `obj+0x1c8`. Then
`0x11932c` reloads it, `0x119334` masks off bits `0x02000000` and `0x00000008`, `0x119338` adds
`0x00400000`, and `0x11933c` stores it. NOPing only `0x119334` leaves the netemu object with the
**full SW-class ability word, unmodified**, while `0x119338` still adds the `0x8204` authority the
launch needs. Nothing else in the constructor changes: the vtable stays T1, `obj+0x008` stays 3,
`obj+0x018` stays 4. This is the surgical minimum that expresses "PS2_NE is authorized like PS2_SW"
without disturbing any dispatch target or the parameter loader.

**Why it survives the GameOS → PS2-mode transition.** `[PROVEN-console]` sysmgr_ss text pokes are
the one durable live-poke surface: the `+0xc0` poke at phys `0x118ad8` (vaddr `0x8001dad8`) was
verified to *still hold* after the transition, while LV1 LPAR-manager text pokes (`0x165xxx`) revert.
`0x8001e334` is `0x55C` bytes past `0x8001dad8` in the *same* LOAD, in the same HV-process-9 image,
and `[PROVEN-internal]` `0x8001e31c`/`0x8001d190` is the single call path for every PS2_NE SM
construction — the constructor runs before the LPAR/guest is up and before any drive method fires, so
no timing is needed. Apply at XMB once; it is live for every subsequent PS2 launch, and it is
cleared by a reboot.

**Expected success signature** (the standing one, unchanged):

1. `region0_read.first8 != 0x058000339b000000` in the fresh probe snapshot — real disc sector data
   (sector 16 / ISO9660 PVD `CD001` is the goal, `docs/GOAL_AND_PLAN.md` success level 1), **or**
2. `0x5004/0x46` (or any `0x5004`/`0x5005` guest op) `status != 5`.

Secondary observables worth adding to the probe dump if it does not already: the live ability word
(`obj+0x1c8`, i.e. the two SPP-record words at phys `0x12b36c` / `0x12b65c`), the mode word
`c0000578`, and `SM+0x18`. A **null change in first8 *plus* a changed ability word on the console
side** is a positive result for the poke's delivery and a negative result for the hypothesis — keep
those two distinguishable in the snapshot.

**Ranked above the alternatives because:** `[PROVEN-console, negative]` real PCI power + real
bd-drive setup + a forced authenticate (round 3, test 3) and `[PROVEN-console, negative]` the four
disc-setup stub pokes (round 2, the 4-poke lever, 2026-12-03) both delivered *zero sector bytes*
with `s0=0`/`ares=0`. Dispatch is therefore not the blocker. The ability word is what the
*launch-time deciders at §1.2 branch on*, and it has never been poked — it is the only decision
surface left in the persistent region.

**Risk.** `[INFERRED]` The ability word governs which SIDs/paths the LPAR may use (psdevwiki
`Hypervisor_RE` line 4443), so this can make the SM take a path it has never taken in this profile —
worst case is a PS2-mode hang or a launch that does not complete, recoverable with
`python tools/ps3_auto.py recover`. It is **not fail-open**: it changes LPAR construction, so restore
the stock word (`0x119334` back to `7C004838`, peek-verified both directions) **before any further
ordinary PS2 launch**. No `ps2_netemu.self` reinstall is needed and no `/dev_flash` write is involved.

**Pre-flight, in order (all reads first):**

1. `dev_blind?1` is NOT needed — this is live LV1/sysmgr_ss RAM via `peek.lv1`, not flash.
2. Peek phys `0x119324`, `0x119334`, `0x119338` and require exactly `E9629118`, `7C004838`,
   `64000040`. Any mismatch → abort, do not poke. (`0x119324`'s word was the one specifically called
   out, and it is the cheapest single-word check that we are in the right image at the right offset.)
3. Peek the two live ability words at phys `0x12b36c` and `0x12b65c` and record them (baseline).
4. Poke `0x119334 = 60000000`, re-peek and confirm.
5. Run the existing region-0 read probe with the established 60 s window, carrier ISO + the inserted
   physical disc.
6. Compare the fresh snapshot against the known-good placeholder baseline; then revert
   `0x119334 = 7C004838`, peek-verify, and leave the console clean (stock netemu hash).

---

## 3. Ranked alternatives (all one-word, same surface, different words in the same constructor)

| # | lever | vaddr / phys | stock → poke | why lower than Lever 1 |
|---|---|---|---|---|
| 2 | Flip the SM class byte to the SW value: the launch decode tests `obj+0x18 == 4` at `0x8001bfb0` | `0x8001e348` / `0x119348` | `38800004` → `38800002` | Same decision-surface class as Lever 1 but the tested value at `0x8001bfa8` is a *dispatch* condition, not an authority bit; weaker prior. |
| 3 | Flip `obj+0x008` to the SW value (`3` → `2`) | `0x8001e340` / `0x119340` | `38000003` → `38000002` | Field semantics `[UNKNOWN]`; no verified consumer that would change a launch decision. |
| 4 | Repoint the netemu vtable T1 → **T2** (the legacy/SW-class table) | `0x8001e324` / `0x119324` | `E9629118` → `E9629108` (`ld r11,-0x6EF8(r2)` → `TOC[c000c048]` = `0x8003e2b0`) | Narrow (only `+0x10`/`+0x18`/`+0x78` change), but `+0x78` is the netemu parameter loader — dropping it risks the `0x40`-byte block path, i.e. a likely launch failure. |
| 5 | Repoint the netemu vtable T1 → **T3** (the real disc-setup table) | `0x8001e324` / `0x119324` | `E9629118` → `E9629110` (`ld r11,-0x6EF0(r2)` → `TOC[c000c050]` = `0x8003e340`) | Strictly a superset of the round-2 4-poke lever, which is `[PROVEN-console, negative]`; also loses `+0x78`. Low expected information. |

**Run Lever 1 first.** If you want to run one of 2–5 in the *same* session, keep them in separate
boot/power cycles and re-peek between them — the four words `0x119324`, `0x119334`, `0x119338`,
`0x119348` are all independent, but overlapping effects in the same run would make the snapshot
unattributable.

---

## 4. Closed — do not re-run

`[PROVEN-console, negative]` each, all listed for the record:

| lever | where | result |
|---|---|---|
| Guest `0x5004`/`0x29`, `/0x13`, `0x5004`/`0x46`, `0x5005` | guest VUART 10 | every one `status 5` (DM rewrites the guest LAID) |
| Four disc-setup stub pokes → T3 real impls | phys `0x118ad8`/`ae0`/`ae8`/`af0` | placeholder `0x058000339b000000`, `inq_stale` |
| `c0000578` gate NOP (`blt` → `nop`) | phys `0x118994` | placeholder; and the *polarity* claim behind it is now suspect (§1.3) |
| GameOS `dev_bdvd` software release (`eject.ps3`) before launch | webMAN SVG | byte-identical snapshot |
| LPAR-manager text pokes (`0x165b44`/`0x165b4c`) | LV1 `0x165xxx` | revert at the PS2-mode transition; the surface is dead |

Structural alternatives (out of scope for this round): `0x8202`/softemu launch of the netemu guest
(`reference/AGY_8202_GRANT_FINDINGS.md` P3), the SV ISO SPU module path, and ripping `dev_bdvd` to
an HDD ISO (the proven fallback, which is a copy and not the goal).

## 5. What would falsify this ranking

- `[UNKNOWN]` If the live ability word at the PS2-launch construction is not in fact what
  `0x8001e334` writes (e.g. LV1 rewrites `obj+0x1c8` after `sysmgr_ss` constructs the object), Lever 1
  cannot change launch behaviour at all. One peek after a *non-poked* launch, of the SM object's
  `+0x1c8`, settles it.
- `[UNKNOWN]` If `0x02000000` (the undocumented cleared bit) is the bit the deciders actually use,
  NOPing the `and` restores something with unknown consequences; the snapshot's secondary
  observables will show that as a behaviour change rather than a content change.
- `[UNKNOWN]` If the real blocker is inside the isolated secure module `ss_server1.elf` keyed on the
  LPAR authority ID (`0x1020000003000001`, shared by all four PS2 profiles and therefore not
  expressible as a mask difference), no `sysmgr_ss` mask will help and the route closes.

Either way, Lever 1 is one word, is reversible in one word, and produces a snapshot that
distinguishes "poke landed" from "hypothesis dead".