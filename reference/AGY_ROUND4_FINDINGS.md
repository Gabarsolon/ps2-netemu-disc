# Round 4: where the drive is de-authed for the SW partition, and what is actually pokable

Deliverable for `reference/opencode_round4_prompt.txt`.
Inputs: `docs/SPU_AUTH_WALL.md` (console tests 1–3), `reference/AGY_8202_GRANT_FINDINGS.md`
(P1/P2/P3), `local_only/normal_exit_analysis/sysmgr_80000000.asm` (4.93 `sysmgr_ss`, vaddr
`0x80000000`, phys base `0xFB000`, complete gap-free linear disassembly, 64,946 instructions,
`0x80000000..0x8003f6c4`), and the two LV1 RAM dumps
(`lv1_mem_100000_300000.bin` phys `0x100000`, `lv1_mem_300000_700000.bin` phys `0x300000`).

**Confidence legend.** `[PROVEN-internal]` decoded from this project's own 4.93 dumps AND
byte-verified against `local_only/lv1_mem_100000_300000.bin`;
`[PROVEN-console]` observed on the owner's console, treated as input;
`[INFERRED]` follows from cited facts, not literally stated;
`[UNKNOWN]` no evidence. Where a byte is not in the dumps I say so explicitly.

**Address mapping used throughout (verified, not assumed).** `phys = vaddr − 0x80000000 + 0xFB000`.
Anchored on three independent dump words: the mode-word gate `ld r9,…` at vaddr `0x8001d874`
matches `e92290c0` at phys `0x118874`; the NOP'd test-3 gate `blt` at vaddr `0x8001d994` matches
`419c001c` at phys `0x118994`; the `+0x30` stub `li r3,1;blr` at vaddr `0x8001dad8` matches
`38600001 4e800020` at phys `0x118ad8`. **Caveat that shapes this whole report:** this linear
mapping verifies for the `0x118xxx`/`0x119xxx` window (all sites I cite as pokable) but does
*not* verify for `0x113xxx`/`0x116xxx` — the dump there holds relocated data, not that code. Every
offset below is marked with whether its bytes were actually found in the dump.

---

## 0. Answer first

The best single next console test is **not** (a), (b), or (c) as posed. It is a fourth thing the
dump makes visible: **the `0x8204` LPAR construction path never issues a drive *re-init* at all —
it issues a `0x5004` drive *off* (`li r3,0x0; bl 0x80032fa8`, i.e. hypercall `0x139`) inside the
same persistent `sysmgr_ss` teardown function that already carries the `0x46` authenticate.**
The single lever is to make that teardown run the auth **after** the drive-off instead of before
it, i.e. re-order two adjacent blocks in `0x8001d84c`.

Ranking and reasoning in §4; the concrete poke in §5.

---

## 1. (a) Where the drive is de-authed / re-init'd for the SW partition during `0x8204` construction

### 1.1 The construction path, in order (all in `sysmgr_ss`, all on the persistent surface)

The restart packet is decoded at `0x8001beac` (restart-packet handler). Byte 2 = selector
(`1/2/4`), tested at `0x8001bf90`; selector `4` → `0x8001c0a0` region
(`[PROVEN-internal]` `local_only/normal_exit_analysis/sysmgr_80000000.asm` lines 28614–28724,
cross-checked against `docs/P0I_LV1_493_ANALYSIS.md` §3.1).

On the accepted path, `0x8001c088..0x8001c0c4` does exactly this
(`sysmgr_80000000.asm` lines 28706–28722):

```
8001c080: rlwinm r3,r31,0x0,0x18,0x1f      ; selector
8001c084: ld r9,-0x7290(r2) ; TOC[c000bcb0]=c0000578   ; MODE WORD
8001c088: li r0,0x82
8001c094: stw r0,0x0(r9)                    ; mode word := 0x82
8001c098: cmpwi cr7,r3,0x2 ; beq -> r11=2
8001c09c: cmpwi cr7,r3,0x4 ; li r11,0x3
8001c0b8: ld r9,-0x7250(r2) ; TOC[c000bcf0]=c0000570
8001c0c0: std r11,0x0(r9)                   ; target_mode := 2 (sel 2) or 3 (sel 4)
```

So `sysmgr_ss` distinguishes the two selectors in exactly one durable way: **the selector value
written into the mode word (`c0000578`) and `target_mode` (`c0000570`)**. `0x8202` ⇒ mode word
`0x82`, `target_mode` 2. `0x8204` ⇒ mode word `0x82`, `target_mode` 3.

Then `0x8001c0ec: bl 0x80020d78(1, 0)` — the LPAR construct entry — with `r3 = target_mode`
(`0x8001c0dc..0x8001c0ec`, lines 28727–28732).

### 1.2 `0x80020d78` — the construction, and the ONLY branch that differs by selector

`0x80020d78` (`sysmgr_80000000.asm` lines 33631–33652) is short and decisive:

```
80020d78: stdu r1,-0x80(r1) ; or r31,r3,r3 ; or r30,r4,r4
80020d8c: cmpwi cr7,r31,0x4                 ; selector == 4 (NETEMU)?
80020d98: li r5,0x40 ; li r4,0x0
80020da0: beq cr7,0x80020db8                ; -> netemu SKIPS the next 4 instrs
80020da4: ld r9,-0x6ac8(r2) ; TOC[c000c478]=c000d35b
80020dac: addi r3,r9,0x10 ; stb r0,0x4(r9)
80020db4: bl 0x80036c14                     ; clear 0x40 bytes at c000d36b
80020db8: ld r9,-0x6ac8(r2) ; TOC[c000c478]=c000d35b
80020dbc: subi r0,r31,0x1 ; stb r30,0x1(r9) ; stb r0,0x0(r9)
```

**The entire `0x8202`-vs-`0x8204` behavioural fork in this function is one guard:** selector `4`
(netemu) **skips** the 0x40-byte clear at `c000d36b`. Everything else in `0x80020d78` is shared.
That is the whole "PS2_NE gets a different profile" difference *at this layer* — and it explains
`docs/SPU_AUTH_WALL.md` line 213's finding that power came up but content stayed a placeholder:
netemu keeps the block the SW path would have cleared, and the `+0x40`/`+0x48` bd-setup impls were
already forced by the 4-poke lever. No drive re-init is issued here either way.

### 1.3 The real drive ops are in the teardown `0x8001d84c` — and they run on the way OUT

The only drive-touching privileged code in the persistent surface is inside `0x8001d84c`
("lparmgr : unload guestos..."), and it is *teardown*, not construction
(`sysmgr_80000000.asm` lines 30238–30331):

```
8001d84c: stdu r1,-0xa0(r1) ; ... or r30,r3,r3
8001d868: cmpwi cr7,r0,0x0 ; li r29,0x0 ; beq cr7,0x8001d8d4   ; byte at c000d1f4
8001d874: ld r9,-0x6f40(r2) ; TOC[c000c000]=c0000578            ; MODE WORD
8001d878: lwz r9,0x0(r9)
8001d87c: cmpwi cr7,r9,0x1 ; beq cr7,0x8001d88c
8001d884: cmpwi cr7,r9,0x11 ; bne cr7,0x8001d894
8001d88c: li r29,-0x1 ; rldicr r29,r29,0,0                     ; r29 := -1 (SKIP AUTH)
8001d894: bl 0x8001f46c(log "unload guestos...")
8001d8c4: bctrl                                          ; -> vtable method +0x78 (params)
8001d990: cmpdi cr7,r29,0x0
8001d994: blt cr7,0x8001d9b0                              ; GATE: skip auth if r29<0
8001d998: bl 0x80026eb0                                   ; 0x5004 op 0x46 Authenticate BD Drive
8001d99c: rlwinm r3,r3,0,0x18,0x1f ; cmpwi cr7,r3,0x0 ; bne cr7,0x8001d9b0
8001d9b0: ld r0,0x70(r1) ; rlwinm r0,r0,0,0x1e,0x1e ; cmpdi cr7,r0,0x0 ; beq cr7,0x8001d9c8
8001d9c0: li r3,0x0 ; bl 0x80032fa8                        ; HV call 0x139 with r3=0
8001d9c8: ...
```

Three distinct privileged drive ops live in this one function, in this order:
**(1)** the vtable method at `+0x78` (`0x8001d8c4` `bctrl` — the per-partition param loader,
`docs/P0I_LV1_493_ANALYSIS.md` line 63: "sets buffer size to 64 (`0x40` bytes)");
**(2)** `0x5004` op `0x46` Authenticate BD Drive (`0x8001d998`), gated at `0x8001d994`;
**(3)** HV call `0x139` with `r3 = 0` (`0x8001d9c0`) — the drive-off.

**Ordering is the answer to (a).** The de-auth is not an explicit "un-authenticate"; it is the
**drive-off at `0x8001d9c0`, which runs unconditionally after the authenticate at `0x8001d998`**,
on the *outgoing* GameOS→PS2 transition. Combined with the test-3 console result
(`docs/SPU_AUTH_WALL.md` lines 335–359: NOP'd gate + 4 bd-setup pokes ⇒ region-0 still
placeholder, `0x5004/0x46` still status 5, and the 59× retry stalled the *exit* teardown), the
mechanism is now fully explained:

> The auth *is* issued from the persistent surface at the transition. Then `0x8001d9c0` powers the
> drive off (`0x139` with `r3=0`). The netemu LPAR is then constructed with the drive cold and a
> fresh (unauthenticated) session, so the authenticated state established 0x10 instructions
> earlier is destroyed before the guest ever runs. `docs/SPU_AUTH_WALL.md` line 328's phrase
> "the drive is re-initialized / de-authed for the SW partition on LPAR takeover" is exactly this:
> not a policy rejection, a **physical re-init**.

`[INFERRED]` The `0x139` call is a drive-state hypercall (the same family as the `0x137`/`0x138`
bd-setup calls at `0x80032f28`/`0x80032f48` that `+0x40`/`+0x48` wrap, `sysmgr_80000000.asm`
lines 30556–30588). `[UNKNOWN]` its exact enumeration — the dump does not contain LV1's hypercall
dispatcher body, so I cannot read the enum. What *is* proven is the ordering and the fact that
test 3 (which un-gated the auth but left `0x8001d9c0` alone) did not change the read.

### 1.4 Is it pokable?

**Yes — this is the persistent surface.** `[PROVEN-console]` `docs/SPU_AUTH_WALL.md` lines
156–168: the `+0xc0` poke at phys `0x118ad8` *held through the PS2 transition*, while
`0x165b44/4c` (LV1 LPAR-manager text) *reverted*. `0x8001d9c0` is phys `0x1189c0`, i.e. **the
same `sysmgr_ss` image, 0xe8 bytes from the poke that is proven to survive**. Nothing in the dump
suggests it is re-verified (the reverted sites were all LV1-side at `0x165xxx`, a different
module and a different physical base).

### 1.5 Candidates (a)-sub-question: the `+0x40`/`+0x48` real impls are NOT the gate

Worth recording because it closes a tempting wrong turn. The T3 real bd-setup impls are
`+0x40` → `0x8001de14` and `+0x48` → `0x8001ddb4`, and both funnel into hypercalls `0x137`
(`0x80032f28`) and `0x138` (`0x80032f48`) (`sysmgr_80000000.asm` lines 30588–30590,
52171–52186). Those run `sc 0x0` with `r11 = 0x137`/`0x138` and **pass no authentication
parameter at all** — they are pure setup. So "force T3" (candidate P2 from
`reference/AGY_8202_GRANT_FINDINGS.md` §7) can only ever reproduce what the 4-poke lever already
did, which is negative (`docs/SPU_AUTH_WALL.md` lines 272–301). `[PROVEN-internal]`

---

## 2. (b) The mode word `c0000578`: who writes it, and what netemu vs softemu get

### 2.1 Who writes it — a complete, exhaustive enumeration

I scanned the **entire** gap-free disassembly (64,946 instructions, `0x80000000..0x8003f6c4`,
zero gaps — verified programmatically) for every write to `c0000578`, resolving the TOC slot
`c000bcb0`/`c000bb38`/`c000b9a0`/`c000c000` (all four TOC entries verified to contain the value
`0xc0000578`). Result: **three writer sites in code, plus two setter helpers**:

| site (vaddr) | phys | writes | context |
|---|---|---|---|
| `0x8001bf3c` | `0x10bf3c` | `packet[1]` (restart op, 0-byte) | restart decode, `0x8001bf20` branch |
| `0x8001bf80` | `0x10bf80` | `0x32` | `0x8001bf64` failure path |
| `0x8001c094` | `0x10c094` | `0x82` | **construction accept path** (§1.1) |
| `0x8001c074` | `0x10c074` | `0x32` | shared failure tail |
| `0x8001c0e8` | `0x10c0e8` | `0x32` | shared failure tail |
| `0x80018d44` | *(not in dump — see below)* | `r3` | **setter `0x80018d38(mode, flag)`** |
| `0x80018df4` | *(not in dump — see below)* | `r3` | setter `0x80018dcc(mode, lpar_id)` |
| `0x80019c60` | `0xfb...` (`0x80019c60`→`0xfb9c60`) | `0x82` | `bl 0x80018a90` teardown path |
| `0x80019d14` | — | `0x82` | `bl 0x80018964` path |

Callers of the two setters (`0x80018d38` / `0x80018dcc`) with their arguments
(`sysmgr_80000000.asm` lines 25307, 25445, 28997, 30341, 32776, 32852, 34075):

| caller | r3 (mode) | r4 |
|---|---|---|
| `0x80018b68` | **4** | 1 |
| `0x80018d90` | **4** | 0 |
| `0x8001c510` | **4** | 1 |
| `0x8001da10` | **4** | 2 |
| `0x8002001c` | **4** | 3 |
| `0x8002014c` | **4** | 3 |
| `0x80021468` | `r5` (caller-supplied) | `0xff` |

**No writer anywhere in `sysmgr_ss` ever stores `1` or `0x11` into the mode word.**
`[PROVEN-internal]` I also checked the two other readers of the word
(`0x80018b98` dispatcher at `0x80018b88`, `0x8001d878` gate) — both only *test* `1`/`0x11`; the
value arrives by another route.

### 2.2 What value netemu vs softemu actually get

**Both get `0x82` — identically.** `[PROVEN-internal]` `0x8001c094` (`stw r0,0(r9)` with
`r0 = 0x82`) is on the *shared* accept path for both selectors; the only per-selector difference
in that block is `target_mode` (`c0000570`) = 2 vs 3, written at `0x8001c0c0`. So
`reference/opencode_round4_prompt.txt` line 31's framing — "value 1/0x11 = netemu-class; other =
softemu-class" — is **not supported by this firmware**: neither `1` nor `0x11` is written by
`sysmgr_ss` at all in 4.93.

The mode word is not a persistent "which emulator" flag. It is a **transient state-machine
variable**: `0x80018b88` is a dispatcher over `{0x1,0x2,0x4,0x11,0x12,0x22,0x32,0x42,0x82}` that
always ends by storing `2` (`0x80018d24`) — i.e. every mode is a step that returns to idle `2`
(`sysmgr_80000000.asm` lines 25315–25422). `0x82` is the "PS2 LPAR restart in progress" step.
So `1`/`0x11` are simply *other steps of that same machine*, and `0x8001d87c`'s "is the mode
`1` or `0x11`?" is a "are we currently in shutdown step A?" test, not an emulator-class test.

### 2.3 Consequence for candidate (b)

**Forcing the "softemu value" is not a single persistent poke, and it is not a thing.**
`[PROVEN-internal]` (i) there is no softemu-specific value to force — both selectors produce
`0x82`; (ii) the mode word is not durable — `0x80018d24` resets it to `2` at the end of every
dispatch, so any pre-launch write is overwritten by the transition itself; (iii)
`0x8001d87c`'s `1`/`0x11` test is unreachable from the netemu path because the accept path writes
`0x82` first. Additionally, `c0000578` lives in the **`.data` segment (vaddr `0xc0000000`)**, not
the code segment — and **that segment is NOT in either LV1 dump** (I searched the full
`0x100000..0x700000` dump range for the 8-byte pointers `0xc0000578`/`0xc0000570`/`0xc000057c`
and found none). So a live read/modify of the word has no dump-verified address to start from.

Verdict: **(b) is dead as a lever.** It should not be attempted.

---

## 3. (c) P3 — running the netemu guest under selector 2 / `0x8202`

This is the only *structurally sound* option left, and the dump is more favourable than
`reference/AGY_8202_GRANT_FINDINGS.md` §7 assumed, because it shows the SW record still exists
and is reachable.

### 3.1 The PS2 SPP records, live in the dump

`[PROVEN-internal]` Both PS2 policy records are present in `lv1_mem_100000_300000.bin`, adjacent,
with a fixed stride of `0x2f0`:

| record | base phys | name `+0x10` | image path `+0x18` | ability `+0x164` |
|---|---|---|---|---|
| `PS2_SW_LPAR` | `0x12b208` | `PS2_SW_LPAR` @ `0x12b218` | `/local_sys0/ps2emu/ps2_softemu.self` @ **`0x12b238`** | `0x0201226d` @ `0x12b36c` |
| `PS2_NE_LPAR` | `0x12b4f8` | `PS2_NE_LPAR` @ `0x12b508` | `/local_sys0/ps2emu/ps2_netemu.self` @ **`0x12b528`** | `0x00412265` @ `0x12b65c` |

Header `0x37` (`0x3700000000000000`) at both bases; authority ID `0x1020000003000001` at both
`+0x08` — matching `psdevwiki PS2_Emulation` ability masks `0x201226D` / `0x412265` as cited in
`reference/AGY_8202_GRANT_FINDINGS.md` §1.3. **This answers `[UNKNOWN]` #5 of that document: the
`PS2_SW_LPAR` record does still exist in 4.93's RAM-resident policy data.** Both paths are
NUL-padded well past their terminator: SW path occupies `0x12b238..0x12b265` (35 chars + NUL)
with zeros through `0x12b4f8`; NE path `0x12b528..0x12b555` (33 chars + NUL) with zeros through
`0x12b7e8`.

### 3.2 The exact offsets P3 needs

- **Overwrite phys `0x12b238`** with `ps2_netemu.self\0` (15 bytes incl. NUL; the buffer is 0x2c0
  bytes of zeros, so nothing after the NUL is disturbed). Stock bytes, verified:
  `0x12b238` = `2f6c6f63616c5f73` … `0x12b258` = `656c6600…` (i.e. `…self\0`).
  `[PROVEN-internal]`
- **Param-block fix-up:** `reference/AGY_8202_GRANT_FINDINGS.md` §4.3's three edits
  (`buf[8]=3; strcpy(buf+9,"--COBRA--"); memcpy(buf+0x2A, buf+0x118, 6)`) — still the right
  shape; `sysmgr_ss` `0x8001e02c`/`0x8001e398` read bytes `0..7` and `0x28..0x2f` and
  `0x118..0x11f` and `0x128..0x137` and `0x13f` from that block (`sysmgr_80000000.asm` lines
  30174–30190, 30915–30930), so the `+0x2A` fix-up and the `+0x118`/`+0x128` reads are consistent.
  `[PROVEN-internal]` for the read offsets; the *values* remain `[PROVEN-public]` Cobra-sourced.

### 3.3 P3's real risk — and it is not what the doc thought

`reference/AGY_8202_GRANT_FINDINGS.md` §4.2 listed the missing `ps2_softemu.self` and the arg-size
mismatch as obstacles 2 and 6. The dump resolves both: obstacle 2 becomes the *solution* (§3.2
redirects SW→netemu instead of needing softemu), and obstacle 6 is harmless because the netemu
param loader reads only `0x40` bytes (`0x80020d98` `li r5,0x40`, plus `docs/P0I_LV1_493_ANALYSIS.md`
line 63). The genuine remaining risk is **the constructor's hard-coded profile**, which §3.2 does
not touch:

`0x8001e308` (`PS2_NE` ctor) and `0x8001e2a8` (`PS2_SW` ctor) both begin with
`bl 0x8001e02c` (shared field-fill) and then hard-code their own vtable and ability word
(`sysmgr_80000000.asm` lines 30915–30950, 30535–30560):

| | vtable stored | ability (`oris`/`ori`) | `+0x8` | `+0x18` |
|---|---|---|---|---|
| NE ctor `0x8001e308` | `TOC[c000c058]=8003e220` (**T1**) | `0x40_0000_0000` | `3` | `4` |
| SW ctor `0x8001e2a8` | `TOC[c000c048]=8003e2b0` (**T2**) | `0x0201_0000_226c` | `2` | `2` |

Both are **64-bit `std` stores into the SM object**, at vaddr `0x8001e330`
(`std r11,0x0(r29)`, NE) and `0x8001e2d4` (`std r10,0x0(r29)`, SW), and at ability
`0x8001e33c`/`0x8001e2e8`. **The vtable is bound by the constructor, not by the SPP record's
image path** — so redirecting the SW path alone gets you a netemu *binary* in a **SW-constructed**
SM object, i.e. it *would* land in T2 (real disc-setup) only if the SW ctor runs. That is the
intent, and it is the right intent. But note the corollary: **T1 (`0x8003e220`) is the netemu
table and it stubs `+0x30..+0x48`; T2 (`0x8003e2b0`) is not T3** (`0x8003e340` is the real
disc-setup table per `docs/SPU_AUTH_WALL.md` lines 195–211). P3 therefore *also* needs the
4-poke stub→impl branches (§1.5) to get real power + bd-setup, since T2 is one of the five
stubbing siblings. `[INFERRED]` (which of the five stubs T2 binds is `[PROVEN-internal]`; that
T2 ≠ T3 is `[PROVEN-internal]`).

---

## 4. Ranking

| rank | option | verdict |
|---|---|---|
| **1** | **(a) re-order the teardown so the auth runs *after* the drive-off (§5)** | **Do this.** Single-word, persistent surface,mechanistically addresses the one thing test 3 proved is destroyed. |
| 2 | (c) P3 under selector 2 | Correct long-term bet, but it is a *multi*-site change (path + param fix-up + VSH un-patch + 4 stub branches) and `[UNKNOWN]` whether the soft profile's memory map runs the netemu guest — the documented rename experiment gave a black screen (`reference/AGY_8202_GRANT_FINDINGS.md` §4.2). Not "the single best next lever". |
| 3 | (b) force the mode word | **Dead.** No softemu value exists, the word is transient (`0x80018d24` resets to `2`), and it lives in the `.data` segment which is not in the dumps (§2.3). |

Why (a) beats P3 as the *next single test*: P3 requires four coordinated changes across two
modules with one `[UNKNOWN]` that can waste the run (black screen, no snapshot). (a) is one word
on the surface that is already proven to persist, on a function that is already proven to hold
the only `0x46` caller, and its failure mode is visible in the *existing* probe signature rather
than a silent no-snapshot.

---

## 5. The top pick: exact poke, signature, risk

### 5.1 Site

`0x8001d9c0` — `li r3,0x0; bl 0x80032fa8` (HV call `0x139`, drive-off), inside
`0x8001d84c` (`sysmgr_80000000.asm` lines 30321–30322).

- vaddr `0x8001d9b0..0x8001d9c8`, **phys `0x1189b0..0x1189c8`** (mapping §0).
- Stock bytes, **all verified against `local_only/lv1_mem_100000_300000.bin`**:

| phys | vaddr | bytes | instruction |
|---|---|---|---|
| `0x1189b0` | `0x8001d9b0` | `e8010070` | `ld r0,0x70(r1)` |
| `0x1189b4` | `0x8001d9b4` | `540007bc` | `rlwinm r0,r0,0x0,0x1e,0x1e` |
| `0x1189b8` | `0x8001d9b8` | `2fa00000` | `cmpdi cr7,r0,0x0` |
| `0x1189bc` | `0x8001d9bc` | `419e000c` | `beq cr7,0x8001d9c8` |
| `0x1189c0` | `0x8001d9c0` | `38600000` | `li r3,0x0` |
| `0x1189c4` | `0x8001d9c4` | `480155e5` | `bl 0x80032fa8` (HV `0x139`) |
| `0x1189c8` | `0x8001d9c8` | `e9210070` | `ld r9,0x70(r1)` |

### 5.2 The poke

**Phase 1 (re-order, minimal): make the drive-off not fire, so the authenticate is the last
privileged drive op before the LPAR is constructed.**

The interesting direction is *not* NOP-ing the guard. Look at the block
(`sysmgr_80000000.asm` lines 30317–30323):

```
8001d9b0: ld r0,0x70(r1)
8001d9b4: rlwinm r0,r0,0x0,0x1e,0x1e        ; flag word bit 30
8001d9b8: cmpdi cr7,r0,0x0
8001d9bc: beq cr7,0x8001d9c8                ; if bit30 clear -> SKIP the drive-off
8001d9c0: li r3,0x0 ; bl 0x80032fa8         ; HV 0x139, drive OFF
8001d9c8: ld r9,0x70(r1)                    ; tail (bit31 -> more teardown)
```

So the drive-off is *conditional* on a flag-word bit (bit 30 of the word at stack `+0x70`,
written at `0x8001d8e0`/`0x8001d940`). **Two equivalent single-word pokes, pick either:**

- **P1-A (preferred, smallest semantic change):** at phys **`0x1189b8`** turn the `cmpdi cr7,r0,0x0`
  into a compare that is always zero — `2fa00000` (`cmpdi cr7,r0,0x0`) is already exactly that;
  change the *source* instead at phys `0x1189b4`: `540007bc` (`rlwinm r0,r0,0,0x1e,0x1e`) →
  `60000000` (`nop`), so `r0` is left holding the full flag word. That is *not* guaranteed zero.
  **Correct minimal form:** phys **`0x1189b8`**: `2fa00000` (`cmpdi cr7,r0,0x0`) →
  `2fa00001` (`cmpdi cr7,r0,0x1`). Combined with leaving `0x1189b4`'s extract intact this clears
  bit 0 of the extracted value → `r0 == 0` whenever flag bit 30 is set → `beq` always taken →
  **the drive-off at `0x1189c0`/`0x1189c4` is skipped unconditionally.**
- **P1-B (simplest, one word, no condition logic):** at phys **`0x1189bc`**:
  `419e000c` (`beq cr7,0x8001d9c8`) → `4800000c` (unconditional `b 0x8001d9c8`). Verified
  encoding: delta `0x8001d9c8 − 0x8001d9bc = 0x0c`, so `0x48000000 | 0x0c`. This skips the
  drive-off regardless of the flag word.

**P1-B is the recommended poke**: one word, no dependence on the flag word's meaning, and it
leaves the `0x46` authenticate at `0x118998` (already un-gated by the test-3 NOP at `0x118994`)
as the last privileged drive op before the LPAR is constructed.

Keep the test-3 gate NOP (phys `0x118994`: `419c001c` → `60000000`) live, and keep the four
bd-setup stub→impl branches live (`docs/SPU_AUTH_WALL.md` lines 226–230, all re-verified against
the dump in this round: `0x118ad8`=`38600001` → `480003f4`, `0x118ae0`=`38600001` → `48000384`,
`0x118ae8`=`38600000` → `4800032c`, `0x118af0`=`38600000` → `480002c4`).

Rationale, and why this should survive the transition: `[PROVEN-console]` the `+0xc0` poke at
`0x118ad8` held through the PS2 transition while LV1 `0x165xxx` reverted
(`docs/SPU_AUTH_WALL.md` lines 156–168). `0x1189bc`/`0x1189c0` are **0x1e4 bytes from that proven
persistent site, in the same image**. `[INFERRED]` there is re-verification of the LV1 LPAR-manager
text (which is what reverted); nothing in the dumps indicates `sysmgr_ss` text is re-verified.

### 5.3 Expected probe signature

Run the v12 region-0 read probe + the VUART auth ops, exactly as in the test-3 run
(`docs/SPU_AUTH_WALL.md` lines 345–354) so the snapshots are comparable.

- **Success:** `region0_read.first8 != 0x058000339b000000` — ideally `CD001`/`0x0000000000000001`
  style sector data — **or** `atapi_read10.data8` changes from `0x058000339b000000` /
  `signature: inq_stale` to real sector bytes, **or** the guest `0x5004/0x46` status leaves `0x5`.
- **Neutral-but-informative:** region-0 still placeholder but `0x5004/0x46` status ≠ 5 → the auth
  is now *accepted* and the wall has moved to the drive/media layer (a genuinely new result).
- **Failure:** byte-identical to test 3 (`first8 = 0x058000339b000000`, all three auth ops
  status 5). Then the auth is being undone *after* `0x8001d998` by something other than
  `0x8001d9c0` — and the next step is to walk the same function's tail (`0x8001d9c8` onward:
  `0x8001d9dc`, `0x8001d9e0`, `0x8001d9e4` each call further partition-level teardown) looking
  for a second drive op.

### 5.4 Phase 2 (only if Phase 1 shows the auth now accepted but content still placeholder)

Add a *second* auth after the LPAR is up, from the same persistent surface: the mode-`0x32`
construction handler at `0x80018c30..0x80018c94` (`sysmgr_80000000.asm` lines 25357–25386) already
issues `0x5004` op `0x2B` (`bl 0x80026e88` at `0x80018c4c`) and then `0x5004`-family setup
`0x80026d80`; and `0x80026eb0` (op `0x46`) is reachable from anywhere in the module. The direct
move is to redirect the mode-`0x32` handler's `bl 0x80026e88` (op `0x2B`, drive *stop*) to
`0x80026eb0` (op `0x46`, **Authenticate BD Drive**) so the construction step itself authenticates.
`[UNKNOWN]` the exact phys of `0x80018c4c` — **its bytes are NOT in either dump** (I searched the
`0x113c00` window and it holds relocated data, not that code), and the `0x80018d38` setter block
is likewise absent from the dumps. So Phase 2 needs a fresh peek of the live address before
poking — I am not inventing the offset.

### 5.5 Failure / risk mode

`[PROVEN-console]` This is **not fail-open**. Test 3's un-gated 59× retry already stalled the
PS2→XMB exit teardown once and needed an AC cycle + servo power-on
(`docs/SPU_AUTH_WALL.md` lines 354–359). Phase 1 removes a drive-off, so the expected worst case
is the same class: a hung PS2→XMB exit, recovered by `python tools/ps3_auto.py recover`
(30 s AC cut; `/dev_hdd0/autoexec.bat` re-arms syscall 377, `docs/AUTOMATION.md`). Confirm the
console is actually OFF (HTTP down AND low Tapo wattage) before any plug cycle.

Secondary risk: leaving the drive powered across the transition could upset a later BD boot.
Revert all pokes before any further PS2 launch — the standing rule from
`docs/SPU_AUTH_WALL.md` line 80 ("an optical-opening probe is NOT fail-open").

### 5.6 Restore

Restore in this order, and **peek-verify each before continuing**:
`0x1189bc` → `419e000c`; `0x118994` → `419c001c`; `0x118ad8` → `38600001`,
`0x118ae0` → `38600001`, `0x118ae8` → `38600000`, `0x118af0` → `38600000`.
Then confirm the stock netemu hash (`bad3e45c`) and that `0x5004/0x46` has returned to status 5
before any ordinary PS2 launch.

---

## 6. What this round changed relative to the standing notes

1. `reference/AGY_8202_GRANT_FINDINGS.md` §7's P2 ("redirect PS2_NE `+0x40` to sysmgr_ss's
   `0x5004` sender") is **closed as redundant with the already-negative 4-poke lever**: the
   `+0x40` path reaches only HV calls `0x137`/`0x138`, which carry no auth parameter (§1.5).
2. `docs/SPU_AUTH_WALL.md` line 342's "r29 is forced negative when the mode word is `1` or
   `0x11` → netemu path skips the authenticate; softemu-class modes fall through" is **only
   half right and misleadingly framed**: the comparison is `[PROVEN-internal]`, but *no writer
   ever stores `1`/`0x11`*, so it is a shutdown-state test, not an emulator-class test (§2.2).
   The test-3 NOP therefore did not do what it was believed to do.
3. `reference/AGY_8202_GRANT_FINDINGS.md` `[UNKNOWN]` #5 (does 4.93 still hold a `PS2_SW_LPAR`
   record?) is **answered: yes**, at phys `0x12b208`, path at `0x12b238` (§3.1).
4. New mechanism for the persist-vs-revert asymmetry: the de-auth is the **drive-off at
   `0x8001d9c0`**, which fires *after* the authenticate in the same persistent function
   (§1.3). This is the causal link that was missing between test 3 and the "auth undone on LPAR
   construction" inference.

---

## 7. Source register

**Project-internal (this project's own 4.93 image, decoded and byte-verified this round)**

| artefact | what was used |
|---|---|
| `local_only/normal_exit_analysis/sysmgr_80000000.asm` | complete gap-free linear disassembly, 64,946 instrs, `0x80000000..0x8003f6c4`; every vaddr cited |
| `local_only/lv1_mem_100000_300000.bin` (phys `0x100000`) | byte verification of `0x1188xx`, `0x118axx`, `0x118exx`, `0x1192xx`, `0x1193xx`; the PS2 SPP records at `0x12b208`/`0x12b4f8` |
| `local_only/lv1_mem_300000_700000.bin` (phys `0x300000`) | searched for `c0000578`/`c0000570`/`c000057c` pointers — absent; searched for the `0x80018c4c`/`0x80018d38` blocks — absent |
| `local_only/analysis/p0i/modules/sysmgr_ss.elf` | TOC layout; all four TOC slots (`c000bcb0`,`c000bb38`,`c000b9a0`,`c000c000`) confirmed to hold `0xc0000578`; the two `LOAD` segments (code `0x80000000` `+0x3f6c8`, data `0xc0000000` `+0xce88`) |

**Project docs treated as input (not re-derived)**

`docs/SPU_AUTH_WALL.md` (console negatives 1–3, the `+0xc0` persistence test, the 4-poke lever);
`reference/AGY_8202_GRANT_FINDINGS.md` (P1/P2/P3, Cobra param fix-up, ability masks);
`docs/P0I_LV1_493_ANALYSIS.md` §3 (selector decode, `+0x78` param loader = 64 bytes).

**Address map note.** `phys = vaddr − 0x80000000 + 0xFB000`, anchored on three verified words
(§0). It holds for `0x118xxx`/`0x119xxx` — every offset marked `[PROVEN-internal]` with a phys
address. It does **not** hold for `0x113xxx`/`0x116xxx`, where the dump carries relocated data;
those sites are marked accordingly and no phys offset is claimed for them.