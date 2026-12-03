# Round-6 findings: the selector-4 fork in the LPAR construct — what the 0x40-byte clear actually is

Deliverable for `reference/opencode_round6_prompt.txt`. Console: PS3 slim CECH-25xx, Evilnat 4.93 +
Cobra, webMAN MOD 1.47.48, at `192.168.0.169`. Windows-native (`C:` paths) analysis only; no WSL, no
console test was run for this deliverable.

Decode base: `local_only/analysis/p0i/modules/sysmgr_ss.elf` (4.93, big-endian PPC64 ELF), cross-read
against the live LV1 dump `local_only/lv1_mem_100000_300000.bin` (base phys `0x100000`, 2 MiB) and
against the project listing `local_only/normal_exit_analysis/sysmgr_80000000.asm`. Every instruction
quoted below was verified against **both** the ELF and the live dump where the mapping permits
(see §2 and §8.2 for the mapping correction).

**Marker legend.** `[PROVEN-internal]` decoded from this project's own 4.93 image dumps
(project-internal static analysis, not a public source). `[PROVEN-console]` observed on the owner's
console in earlier runs, treated as input. `[INFERRED]` follows from cited facts but is not literally
stated anywhere. `[UNKNOWN]` no evidence either way.

---

## 0. Answer up front

1. **The pointer and the block.** `[PROVEN-internal]` `TOC[c000c478]` really does hold `0xc000d35b`
   (read out of the ELF at file offset `0x5c478`, and re-read from the live dump). The 0x40-byte
   "clear" the netemu construct skips is `memset(c000d36b, 0, 0x40)` — i.e. **struct `c000d35b`
   offset `+0x10`, 0x40 bytes**, plus `stb r0,0x4(r9)` which zeroes the **length byte at
   `c000d35f`**.
2. **What the block is.** `[PROVEN-internal]` It is the LPAR **"extra parameter" block** — not a
   grant or ability block. The netemu class reads it *at launch*, through System-Manager vtable slot
   `+0x78` (`0x8001dca0` → getter `0x80020b28` → `0x80026ed8` → message send), immediately after the
   launch log line `lparmgr : setup bd drive... done` and before `lparmgr : load guestos...`
   (strings at `0x8003b050` / `0x8003b0a0` / `0x8003b0c8`). The legacy/soft class never reads it —
   its `+0x78` slot (`0x8001db08`) is a `li r3,0x1; blr` stub.
3. **The lever is mechanically sound but semantically a no-op on the stock flow.** `[INFERRED, high]`
   The block is **already zero** when the netemu construct runs and when the launch reads it:
   the PS2 boot handler memsets the whole 0x100-byte struct at `0x80022100` as its first act, and the
   only internal writer of the `+0x10` payload is gated on ability bit `0x00000008`, which the netemu
   constructor clears. Forcing the construct's clear therefore changes a 0 into a 0.
4. **One recommendation: P3** (netemu image under the SW/soft record), not the clear lever — see §7.

---

## 1. The fork, byte-verified (this is the poke site)

`[PROVEN-internal]` Function `0x80020d78` (phys `0x11bd78`) is the LPAR-construct entry: `r3` =
selector (`or r31,r3,r3` @ `0x80020d84`), `r4` = a mode/profile argument (`or r30,r4,r4` @
`0x80020d90`). `[PROVEN-internal]` It is also an **exported** symbol: the module's OPD table carries
the entry `0xc00067d0 = 0x80020d78` (with the TOC field `0xc0012f40`), so LV2 or another secure
module can call it with **any** selector — this is the path a `0x8204` launch takes, in addition to
the in-module call sites.

`[PROVEN-internal]` Call sites inside sysmgr_ss (`grep -n "0x80020d78"` → 7 `bl` sites):

| site | asm line | selector `r3` | arg2 `r4` |
|---|---|---|---|
| `0x80018c78` | 25375 | `1` (hardcoded) | `0` |
| `0x80018ee8` | 25531 | **live mode byte** `c000d208` (`rldicl r3,r31,0x0,0x38`) | `0` |
| `0x80018f78` | 25567 | `1` | `2` |
| `0x80018fb0` | 25581 | `1` | `0` |
| `0x80019028` | 25611 | `1` | `4`-ish pair via `0x800206dc` | `0` |
| `0x8001c078` | 28703 | `1` | `0` |
| `0x8001c0ec` | 28732 | `1` | `0` |

Only `0x80018ee8` can pass selector 4 (it passes the current PS2-backend byte `c000d208`, which the
boot-property writer sets to `2` or `4` — `0x8001ed7c`/`0x8001ed94`, asm lines 31584/31590); the
other six are the ps2_emu/GX-class path (selector 1). `[INFERRED]` So the fork is exercised on every
netemu launch, either through the export or through `0x80018e60`'s mismatch guard.

`[PROVEN-internal]` The fork itself, `asm` lines 33631–33656, **byte-verified against the live LV1
dump** (`phys = vaddr − 0x80000000 + 0xFB000` holds for this whole window — see §8.2):

| vaddr | phys | dump bytes | instruction |
|---|---|---|---|
| `0x80020d78` | `0x11bd78` | `f821ff81` | `stdu r1,-0x80(r1)` |
| `0x80020d7c` | `0x11bd7c` | `7c0802a6` | `mfspr r0,LR` |
| `0x80020d80` | `0x11bd80` | `fbe10078` | `std r31,0x78(r1)` |
| `0x80020d84` | `0x11bd84` | `7c7f1b78` | `or r31,r3,r3` |
| `0x80020d88` | `0x11bd88` | `fbc10070` | `std r30,0x70(r1)` |
| `0x80020d8c` | `0x11bd8c` | `2f9f0004` | `cmpwi cr7,r31,0x4` ← the selector test |
| `0x80020d90` | `0x11bd90` | `7c9e2378` | `or r30,r4,r4` |
| `0x80020d94` | `0x11bd94` | `f8010090` | `std r0,0x90(r1)` |
| `0x80020d98` | `0x11bd98` | `38a00040` | `li r5,0x40` ← set **before** the branch |
| `0x80020d9c` | `0x11bd9c` | `38800000` | `li r4,0x0` ← set **before** the branch |
| **`0x80020da0`** | **`0x11bda0`** | **`419e0018`** | **`beq cr7,0x80020db8`** ← selector 4 skips the clear |
| `0x80020da4` | `0x11bda4` | `e9229538` | `ld r9,-0x6ac8(r2)` → `TOC[c000c478]=c000d35b` |
| `0x80020da8` | `0x11bda8` | `38000000` | `li r0,0x0` |
| `0x80020dac` | `0x11bdac` | `38690010` | `addi r3,r9,0x10` → `r3 = c000d36b` |
| `0x80020db0` | `0x11bdb0` | `98090004` | `stb r0,0x4(r9)` → length byte `c000d35f = 0` |
| `0x80020db4` | `0x11bdb4` | `48015e61` | `bl 0x80036c14` → `memset(c000d36b, 0, 0x40)` |
| `0x80020db8` | `0x11bdb8` | `e9229538` | `ld r9,TOC[c000c478]` ← merge point |
| `0x80020dbc` | `0x11bdbc` | `381fffff` | `subi r0,r31,0x1` |
| `0x80020dc0` | `0x11bdc0` | `9bc90001` | `stb r30,0x1(r9)` → `c000d35c = arg2` |
| `0x80020dc4` | `0x11bdc4` | `98090000` | `stb r0,0x0(r9)` → `c000d35b = selector−1` |
| `0x80020dc8` | `0x11bdc8` | `e8010090` | `ld r0,0x90(r1)` |
| `0x80020ddc` | `0x11bddc` | `7c0803a6` | (epilogue words `0x11bdd4`/`0x11bdd8` verified too) |

Controls (same dump, same window) that match the round-4 record exactly, confirming the mapping:
`0x118ad8 = 38600001`, `0x119324 = e9629118`, `0x119334 = 7c004838`. `[PROVEN-internal]`

Branch-target checks from the raw words: `0x419e0018` → BD field `0x18>>2 = 6`, target
`0x80020da0 + 0x18 = 0x80020db8` ✓ (the merge point). `0x48015e61` → LI `0x15e60>>2 = 0x5790`,
target `0x80020db4 + 0x15e40 = 0x80036c14` ✓ (the memset).

---

## 2. The callee `0x80036c14` is the module's optimized `memset(dst=r3, val=r4, len=r5)`

`[PROVEN-internal]` asm lines 56070–56130: `cmpldi cr7,r5,0x7` → for `len ≤ 7` tail path
(`0x80036d00`), else a byte/halfword/word/64-bit-block replicator that stores the byte pattern
`r0` (built from `r4` at `0x80036c3c..0x80036c80`) in 0x40-byte blocks with a 8-byte remainder
loop. Called as `memset(c000d36b, 0x00, 0x40)` with `r5/r4` already loaded before the branch
(`0x80020d98`/`0x80020d9c`) — so the skipped code needs no register fix-up to run.

`[PROVEN-internal]` Live placement: the callee's word-for-word match in the dump is at
**phys `0x141c14`** (`vaddr 0x80036c20..0x80036d10` = 60/60 words identical), i.e. this part of the
image maps at `+0x10B000`, **not** `+0xFB000` — see §8.2. The poke site is unaffected.

Minor image-vintage note: the listing prints `cmpldi` at `0x80036c14`; the actual word in both the
ELF and the dump is `2ba50007` (one bit different from the listing's implied `2fa50007`), which
decodes as the 32-bit form of the same `len ≤ 7` check. Semantics identical. `[PROVEN-internal]`

---

## 3. What `c000d35b` / `c000d36b` actually hold

`[PROVEN-internal]` `c000d35b` is a 0x100-byte, byte-field struct in sysmgr_ss's **BSS**
(data LOAD `vaddr 0xc0000000`, `filesz 0xce88`, `memsz 0xdd58` — `0xc000d35b` lies past `filesz`,
so it is zero at module load; nothing here is in `local_only/lv1_mem_100000_300000.bin`). Full
accessor map (all loads go through `TOC[c000c478] = c000d35b`):

| offset | addr | meaning | writer | reader |
|---|---|---|---|---|
| `+0x00` | `c000d35b` | `selector − 1` | construct tail `0x80020dc4` | boot handler `0x8002219c`..`0x800221d4` (derives `c0000580`) |
| `+0x01` | `c000d35c` | construct arg2 (profile/mode hint) | construct tail `0x80020dc0` | getter `0x800206b0` / setter `0x800206bc`; consumed at `0x8001927c`..`0x800192b0` → picks `0x8001eca4` (`c000d250 = 1`) vs `0x8001ec5c` (`c000d250 = 2`) |
| `+0x02/+0x03` | `c000d35d/e` | pending byte pair | setter `0x800206dc` | copier `0x800206ec` (asm line 33212; called from `0x8001c19c`) |
| `+0x04` | `c000d35f` | **extra-param block length** | construct clear `0x80020db0`, `0x8002069c`, setter `0x80020b88` | getter `0x80020b28` (`lbz r11,0x4(r5)`) |
| `+0x05` | `c000d360` | +0x80-block length | `0x8002069c`, `0x80020adc` | `0x80020a70`, `0x80020b00` |
| `+0x10..+0x50` | **`c000d36b`** | **0x40-byte extra-param payload** | setter `0x80020b88` (`memcpy` ≤ 0x40, stores length at +0x4) | getter `0x80020b28` |
| `+0x80..+0x100` | `c000d3db` | 0x80-byte SPP-derived payload | setter `0x80020adc` (called from `0x8001b750`, fed from the request packet's ≤0x600 staging at `c000d1a0/c000d1a8`) | getter `0x80020a70` (tail-called at `0x8001b2c0`, in the boot sequence) |

`[PROVEN-internal]` The **whole 0x100 bytes are zeroed at `0x80022100`** (`ld r31,TOC[c000c478];
li r4,0; li r5,0x100; bl 0x80036c14` — asm line 34881) at the very start of the PS2 boot-config
handler `0x80021e84`, and that handler runs **before** the construct in the boot flow (§4).

`[PROVEN-internal]` **Consumers — this is what answers "profile/ability/grant block?".** The launch
function `0x8001ccf8` (asm line 29503) logs `lparmgr : setup bd drive... done`, then dispatches the
System-Manager object's vtable slot `+0x78` (`ld r9,0x0(r30); ld r9,0x78(r9); ld r11,0x10(r9);
bctrl` — asm line 29587) and on failure logs `* extra param setup failed` (string `0x8003b0a0`).
- netemu class (T1, vtable `0x8003e220`): slot `+0x78` = `c0005e40` = **`0x8001dca0`**, which
  declares a 0x40-capacity buffer, calls the **getter `0x80020b28`** (asm line 30514) and hands the
  block to `0x80026ed8` → `0x80031bf8`, which builds a `{ptr, len}` message and dispatches it.
- legacy/soft class (T2, vtable `0x8003e2b0`): slot `+0x78` = `c0005ca8` = **`0x8001db08`** =
  `li r3,0x1; blr` — a stub; the soft path never reads the block.

`[PROVEN-internal]` **The only internal writer of the `+0x10` payload is ability-gated.** In the
request handler `0x8001b2c4`: `0x8001b758 bl 0x8001da40` (find the SM object) → `0x8001b764 ld
r0,0x1c8(r3)` → `0x8001b76c rlwinm r0,r0,0x0,0x7,0x7` (extract bit 3 = `0x00000008`) → if clear,
**skip** `0x8001b77c bl 0x80020b88` (asm lines 28119–28128). The netemu constructor clears exactly
that bit (`and r0,r0,r9` @ `0x8001e334`, mask `0xFFFFFDFF_0000FFF7` — round-4 §1.1
`[PROVEN-internal]`). So a netemu-class session cannot receive the packet's extra params.
The setter is also an exported OPD entry (`c0006740 = 0x80020b88`), so an **external** caller could
populate the block; `[UNKNOWN]` no stock caller is identified in this project's images.

---

## 4. The stock boot flow order (why the clear is a no-op)

`[PROVEN-internal]` The PS2-boot entry chain is:

```
0x80036e08 (exported service; asm line 56195)
  └─ 0x80026adc (sysmgr.conf → 0x8000dfd8; asm line 39608)
       └─ 0x800193e4  "PS2 boot sequence" (asm line 25850)
            ├─ 0x80021e84  boot-config handler  → 0x80022100 memset(struct, 0, 0x100)   ← BLOCK ZEROED
            ├─ 0x8001d290  read "DEFAULT.SPP" (string 0x8003a128)
            ├─ 0x8001b280  +0x80-block getter (SPP params)
            ├─ 0x80019a34  construct the SM object (NE ctor 0x8001e308 / legacy 0x8001e2a8)
            ├─ 0x8001925c  set c000d208 (2 or 4) from struct+0x01, then tail-call 0x80018e60
            │     └─ 0x80018e60  0x80018ee8 bl 0x80020d78 ← THE CONSTRUCT (selector 4 fork)
            └─ 0x80018d4c
```

and the launch (with the extra-param read at slot `+0x78`) runs afterwards, reached from the same
transition (e.g. `0x8001d9dc bl 0x8001ccf8` inside the unload/teardown function `0x8001d84c` that
also issues the gated `0x5004/0x46` at `0x8001d998`, asm line 30328).

`[INFERRED, high]` Therefore, in every flow reachable on this console:
the struct is zeroed at the start of the boot sequence → the construct (whatever its selector)
sees a zero block → the netemu class's internal writer is switched off → the launch reads a
**zero-length, zero-content block**. That is also the state of a fresh boot with no prior soft-class
launch, so the firmware exercises it routinely. Forcing the construct's clear maps that state onto
itself.

---

## 5. The lever: exact poke and control flow

| | |
|---|---|
| vaddr | `0x80020da0` |
| phys | `0x11bda0` |
| stock bytes (dump-verified) | `419e0018` = `beq cr7,0x80020db8` |
| **poke word** | **`60000000`** (PPC `nop`) — NOT an inverted `bne` |
| size | 4 bytes, one word, one site; revert = `419e0018` |

Resulting control flow with the NOP in place:
- selector `1/2/3` (ps2_emu/GX, softemu): stock behavior, unchanged — the branch was already not
  taken, so the clear runs exactly as before.
- selector `4` (netemu): now falls through `0x80020da4..0x80020db4`:
  `r9 = c000d35b` (TOC already valid), `r3 = c000d36b`, `r4 = 0`, `r5 = 0x40` (both pre-loaded),
  `stb r0,0x4(r9)` → length byte := 0, `bl 0x80036c14` → `memset(c000d36b,0,0x40)`; then merges at
  `0x80020db8` and runs the unchanged tail (`stb r30,0x1(r9)`, `stb r0,0x0(r9)`).
- `[PROVEN-internal]` The target of the call is the module's own memset — proven, re-entrant-ish,
  bounded (0x40 bytes entirely inside the 0x100-byte struct).

**Correction to the prompt's option list:** inverting to `bne` is **not** equivalent and must not
be used — it would make selectors 1/2/3 **skip** their clear and only selector 4 run nothing,
i.e. it inverts the intended asymmetry. `beq → nop` is the only encoding that adds the clear to
selector 4 and leaves every other selector bit-identical.

**Soundness verdict.** `[INFERRED, high]` The poke is mechanically clean (one word, revertible,
target state = the stock fresh-boot state) but it is a **semantic no-op in the probe scenario**:
by §4 the block is 0 at construct time either way, so the launch's extra-param message carries
`len = 0` with or without the poke. Expected probe outcome: byte-identical snapshot to the
tests-3/4/5 baseline (`first8 = 0x058000339b000000`, `0x5004/0x46` status 5).

---

## 6. Risk and probe signature

**Risk.** `[INFERRED]` Low, and lower than any other lever tested so far, *because* the state it
produces (empty block) is a state the firmware already reaches on every fresh boot:
- corruption risk: the only stores are 0x40 zero bytes at `c000d36b` and one zero byte at
  `c000d35f`, both inside the same 0x100-byte struct the boot handler already zeroed; all inside
  sysmgr_ss's own BSS (RW), no guest/LV1 memory involved.
- behavioral risk: if some *external* exported-setter caller populates the block for a netemu
  launch (no such caller is identified — `[UNKNOWN]`), the read would go from "that content" to
  "empty"; an empty extra-param message is the stock fresh-boot outcome, so no new hang class is
  introduced. Worst case remains the known PS2-mode freeze, recovered by
  `python tools/ps3_auto.py recover`.
- `[INFERRED]` It is **not fail-open**: it changes construction behavior, so restore
  `0x11bda0 = 419e0018` (peek-verified both directions) before any further PS2 launch, and never
  leave it in place across an optical-opening probe run.

**Expected probe success signature** (the standing one, unchanged):
1. `region0_read.first8 != 0x058000339b000000` in the fresh probe snapshot (goal: sector 16
   ISO9660 `CD001`), **or**
2. `0x5004/0x46` (or any `0x5004`/`0x5005` guest op) `status != 5`.

**Failure/recovery mode.** `[INFERRED]` Expected failure = null change (byte-identical snapshot),
which is also the *prediction* of §4. Recovery: revert the one word, peek-verify, leave the console
clean (stock netemu `bad3e45c`, no patches live). No `ps2_netemu.self` reinstall, no `/dev_flash`
write, no smart-plug cycle needed.

**Observable that would actually make this testable.** `[UNKNOWN]` The struct lives in sysmgr_ss's
BSS, whose physical address is not established — that data LOAD is **not** present in
`local_only/lv1_mem_100000_300000.bin` (the TOC entry `c000c478`, the OPD slots, and the SPP-adjacent
struct are all absent from the dump; the only `0xc0012f40` hit is a single word at phys `0x137db8`,
not the table). Establishing the struct's phys mapping is a **fail-open, no-PS2-launch** task: hunt
for the 8-byte value `00 00 00 00 c0 00 d3 5b` (the TOC slot contents) with `peek.lv1` over the
candidate data window; a live peek of the length byte `c000d35f` before/after a netemu launch would
settle §4's "already zero" claim directly. Do that **instead of** spending a probe run on the NOP.

---

## 7. Ranking against P3 — and the one recommendation

| # | lever | what it changes | cost | expected information |
|---|---|---|---|---|
| A | **selector-4 clear NOP** (`0x11bda0 → 60000000`) | the netemu construct's extra-param block reset (already zero) | 1 word | ~zero (§4) |
| B | **P3: netemu image under the SW/soft record** | the **profile the LPAR is constructed under** — the whole soft-class launch path, including the privileged `0x5004` authenticate that the netemu branch chain routes around | RAM data/params + a VSH revert for one run | high: it targets the mechanism the negative results actually implicate |
| (C) | round-4 Lever 1: ability-word NOP `0x119334 → 60000000` (never console-tested) | the netemu SM object keeps the SW-class authority (incl. bit `0x8`), which per §3 would let the opcode-3 packet populate the netemu extra-param block | 1 word | medium-high, and it is the cheapest way to test the *opposite* hypothesis (that the netemu object's reduced authority is the blocker) |

**Recommendation: B (P3).** Rationale:
- `[PROVEN-console]` Tests 3/4/5 closed every "replicate the softemu sequence on the persistent
  `sysmgr_ss` surface" variant: power + bd-setup + un-gated authenticate + P1-B (authenticate as the
  last privileged drive op before the construct) still delivered 0 sector bytes and status 5, and
  the recorded conclusion is that **the `0x8204` construction undoes/ignores any pre-construct
  authenticate** (`docs/SPU_AUTH_WALL.md` lines 413–417). Lever A attacks the same construction
  with a change that §4 shows is a no-op — it cannot move that needle.
- `[PROVEN-internal]` P3 changes the construction *profile* itself (the `0x8202` record, its image
  path, the selector/size VSH patch reverted for that run), which is the only remaining lever whose
  mechanism reaches the privileged auth path (`0x8202`'s load-worker branch chain does run the
  disc-setup block; `0x8204` routes around it — `reference/AGY_8202_GRANT_FINDINGS.md` §0.3/§4.4).
- This round adds two concrete facts to P3's plan: (i) the netemu class is the **only** class that
  reads the extra-param block at launch (`+0x78` = `0x8001dca0`); the soft class's `+0x78` is a
  stub, so under selector 2 the guest receives **no** extra-param message — the parameter
  fix-up step matters for the payload path, not for auth; (ii) P3's string anchors and the
  `c000d35b` struct are **not** in the current LV1 dump, so the live-locate step (§6) must be done
  from fresh `peek.lv1` reads at XMB, fail-open.

If the owner prefers to spend one word before P3, spend it on **(C)**, not (A): (C) is the only
untested member of the ability-word family and it directly tests the §3 gate that keeps the
netemu extra-param block empty. Keep (A)/(B)/(C) in separate boot/power cycles with re-peeks
between them.

---

## 8. Corrections and open items for the record

### 8.1 Corrections to earlier notes

- The prompt's "skips the next 4 instrs" is **5** instructions (`0x80020da4`, `0x80020da8`,
  `0x80020dac`, `0x80020db0`, `0x80020db4`); the merge point is `0x80020db8`.
- `beq → bne` is **not** a valid substitute for `beq → nop` (§5).
- `c000d36b` is **not** a grant/ability block: grants/abilities live in the SM object's `+0x1c8`
  word (`0x8001e32c..0x8001e33c`) and in the LV1 SPP records (phys `0x12b36c`/`0x12b65c`).

### 8.2 The vaddr→phys mapping has a second window (important for future pokes)

`[PROVEN-internal]` Verified against the dump, word-for-word:
- `vaddr 0x80000000..0x80024fff` → `phys +0xFB000` (5120/5120 words match the ELF) — this window
  contains the construct, the four round-4 poke sites, and `0x119334`.
- `vaddr 0x80025000..` → `phys +0x10B000` (e.g. the memset callee `0x80036c14` → `0x141c14`,
  60/60 words match `0x80036c20..0x80036d10`). The `.rodata` tail (`0x8003e2xx..`) matches at
  `+0xFB000` again with interleaving. So the single `+0xFB000` rule from the round-4 doc is a
  **window** rule, not a whole-module rule. Any poke above `0x80025000` must first re-derive its
  window from the dump (or from a live peek), or it will land in unrelated memory.

### 8.3 Open unknowns

1. `[UNKNOWN]` The phys mapping of the `c000d35b` struct (and of the SPP path strings P3 needs) —
   not in the local dump; get it from a fail-open `peek.lv1` hunt at XMB.
2. `[UNKNOWN]` Whether any external (LV2-side) exported caller ever calls the `+0x10` setter
   `0x80020b88` (OPD `c0006740`) before a netemu launch. If yes, §4's no-op conclusion narrows to
   "no-op unless that caller ran in the same boot".
3. `[UNKNOWN]` What the netemu guest does with a non-empty extra-param message
   (`0x80026ed8` → `0x80031bf8` → `0x8002f1e4`) — never observed with content.
4. `[UNKNOWN]` The exact selector the exported `0x80020d78` is invoked with at the real
   GameOS→PS2 transition (in-module evidence shows 1 at six sites, the mode byte at one; the
   selector-4 case is inferred from the console evidence that a construct runs and from the
   `0x8204` opcode's documented meaning).

---

## 9. Verification trail (all Windows-native, `C:` paths)

- `local_only/lv1_mem_100000_300000.bin` (base phys `0x100000`, 0x200000 bytes) — dump bytes for
  the fork block quoted in §1; window checks in §8.2.
- `local_only/analysis/p0i/modules/sysmgr_ss.elf` — big-endian PPC64, LOADs
  `vaddr 0x80000000/off 0x10000/filesz 0x3f6c8` and `vaddr 0xc0000000/off 0x50000/filesz 0xce88/
  memsz 0xdd58`; `TOC[c000c478]` read at file offset `0x5c478` = `0xc000d35b`.
- `local_only/normal_exit_analysis/sysmgr_80000000.asm` — lines 25370/25375, 25497–25531,
  25752, 25850–25866, 27825, 28117–28128, 28867, 29503–29587, 29861, 30328, 30505–30514,
  30915–30926, 31512–31590, 33192–33212, 33437–33516, 33631–33656, 34722, 34881–34933,
  39608–39623, 56070–56130, 56195.
- Strings read from the ELF at `0x8003b008/0x8003b050/0x8003b070/0x8003b098/0x8003b0a0/
  0x8003b0c8` (launch log lines), `0x8003a128` (`DEFAULT.SPP`), `0x8003b818`
  (`sysmgr.boot.ps2.1st`).
- OPD/export table scan of the ELF data segment: `c00067d0 = 0x80020d78`, `c0006740 = 0x80020b88`,
  `c0006728 = 0x80020b28`, `c0006710 = 0x80020adc`, `c00066f8 = 0x80020a70`, `c0005e40 =
  0x8001dca0`, `c0005ca8 = 0x8001db08`, `c00051f8 = 0x80018e60`, `c0007628 = 0x80026adc`.

---

## 10. Addendum (same round, console read-only follow-up): the sysmgr data segment, the LPAR records, and the P3 anchors

Console at `192.168.0.169` was up (webMAN 200, XMB 73 W) for this part. Everything below is
`/peek.lv1`-class **read-only** work or local dump analysis — no pokes, no PS2 launch, no
`ps2_netemu.self` change. One transient `RemoteDisconnected` storm mid-scan recovered on its own;
no power cycle was needed (the console stayed at 73 W throughout).

### 10.1 The data segment maps at `phys = vaddr − 0xc0000000 + 0x793000` — now byte-verified

`[PROVEN-internal]` The §3 statement "the struct is not in the local dump" was true only of
`lv1_mem_100000_300000.bin`. The wider local dumps carry it: the OPD entry `[0, 0x80020d78]` sits
at **phys `0x7997c8`** and `[0, 0x800206dc]` at **phys `0x799600`** in
`local_only/lv1_mem_700000_800000.bin` (base `0x700000`), matching the ELF's vaddrs `c00067c8` /
`c0006600` exactly; the value `0xc000d35b` sits at **phys `0x79f478`** = `c000c478 + K`. And the
whole file-backed data LOAD `vaddr 0xc0000000..0xc000ce88` matches the ELF **52857/52872 bytes =
100 %** at that K (the single divergence is one live-updated word at `c0000588`, i.e. the `c0000580`
config dword). So:

| item | vaddr | phys (peekable) |
|---|---|---|
| extra-param struct base | `c000d35b` | **`0x7a035b`** |
| extra-param length byte | `c000d35f` | **`0x7a035f`** |
| extra-param payload | `c000d36b` | **`0x7a036b`** |
| PS2 backend byte | `c000d208` | `0x7a0208` |
| config dword | `c0000580` | `0x798580` |
| ps2-type dword | `c000d250` | `0x7a0250` |
| `TOC[c000c478]` slot | `c000c478` | `0x79f478` |

`[PROVEN-internal]` Note for the record: the *sysmgr text* windows from §8.2 hold only for the
`+0xFB000`/`+0x10B000` text windows; the **data** window is this third, independent mapping. A live
`peek.lv1` sweep of `0x100000..0x300000` (3840 × 512-byte views, read-only) confirms the OPD/TOC
signatures are absent there.

`[INFERRED]` In the Nov-8 snapshot the region `0xc000d030..0xc000dd58` — which contains the struct —
holds LV1 allocator chunks (0x55 fill between 40-byte allocations), i.e. the struct was not
populated at that moment. Consistent with the §4 no-op inference, but not proof of it (the dump
predates the current test builds).

### 10.2 The LPAR SPP records — P3's step-1 anchor, in the dump and in place-replaceable

`[PROVEN-internal]` `local_only/lv1_mem_100000_300000.bin` carries the LV1 LPAR record table
(`PS2_SW_LPAR` / `PS2_NE_LPAR`), with the image paths this project needs:

| field | PS2_SW record | PS2_NE record |
|---|---|---|
| authority ID | `10 20 00 00 03 00 00 01` @ `0x12b210` | same @ `0x12b510` |
| name | `PS2_SW_LPAR` @ `0x12b218` | `PS2_NE_LPAR` @ `0x12b518` |
| **image path** | **`/local_sys0/ps2emu/ps2_softemu.self` @ `0x12b238`** | `/local_sys0/ps2emu/ps2_netemu.self` @ `0x12b528` |
| live ability word | `0201226d` @ `0x12b36c` | `00412265` @ `0x12b65c` |

`[PROVEN-internal]` P3 step (1) is therefore a single in-place string overwrite at phys `0x12b238`:
`ps2_softemu.self` (16 chars) → `ps2_netemu.self` (15 chars + NUL) fits entirely inside the
existing allocation, leaving the stale trailing `f` after the NUL — exactly the fix
`reference/AGY_8202_GRANT_FINDINGS.md` §P3 describes, now with a verified address, and it is a live
LV1 RAM write (reboot-recoverable, no `/dev_flash`).

### 10.3 The VSH selector sites from the 4.93 dump are NOT the patch sites — needs a fresh derivation

`[PROVEN-internal]` The two addresses quoted for P3 step (2) (`0xC4E34`/`0xC4E28` CEX) hold
ordinary VSH-looking code in the current dump (`0xc4e28: e8690630 4bffdef9`, `0xc4e34: 3bde0001
7f9df800`), not the `0x8204`/`0x40` constants. `[UNKNOWN]` Those numbers are from a different
firmware/surface; the 4.93 selector sites must be re-derived. `[PROVEN-internal]` There is no 4.93
`vsh.elf` in this project (`local_only/fw493/` holds lv0/lv1/lv2 and the SPU modules only; the
`vsh.elf` present is from `local_only/fw355/`), so the next step for P3 is to pull
`/dev_flash/vsh/module/vsh.self` off the console (read-only, via the proven `dev_blind?1` + FTP
route) and derive the real `li r3,0x8204` / size sites there.

### 10.4 P3 step (2) is now byte-exact: the stock 4.93 VSH selector sites

`[PROVEN-internal]` `local_only/fw493/` has no `vsh.self`, so the console copy was pulled
**read-only** over FTP (`ftp://192.168.0.169/dev_flash/vsh/module/vsh.self`, 3,136,560 bytes,
sha256 `4135c4a5…e471d6`, kept at `local_only/vsh_493.self`) and decrypted with the project's APP-key
decoder (`tools/p0g_vsh_decrypt.py` + `reference/buzz-netemu-build/selfdec.py`, key vault
`…\ps3buzz-plugin\research\load10\key_vault.cpp`) to `local_only/vsh_493.elf`
(`keyrev=0x1c self_type=4 version=0x0004009300000000`, text `vaddr 0x10000`, `filesz 0x6abea8`,
data `vaddr 0x6c0000`). Both stay under `local_only/` (gitignored).

`[PROVEN-internal]` The stock 4.93 VSH PS2-restart dispatcher (VSH **virtual** addresses; the round-4
doc's `0xC4E28/0xC4E34` are these minus VSH's `0x10000` base):

| VSH vaddr | word | instruction | meaning |
|---|---|---|---|
| `0xd4e28` | `38a004f0` | `li r5,0x4F0` | **selector-2 (softemu) parameter size** |
| `0xd4e34` | `60638202` | `ori r3,r3,0x8202` | **selector-2 opcode** (`0x82`\|`0x02`) |
| `0xd4e40` | `38a00040` | `li r5,0x40` | **selector-4 (netemu) parameter size** |
| `0xd4e4c` | `60638204` | `ori r3,r3,0x8204` | **selector-4 opcode** (`0x82`\|`0x04`) |
| `0xd4e7c` | `38c00000` | `li r6,0x0` | common tail |
| `0xd4e80` | `4bfe6219` | `bl 0x2b099` | the shutdown-packet sender both paths share |

`[INFERRED]` So P3's step (2) is a **VSH/LV2-surface** change (force the branch at `0xd4e3c`'s caller
to take the `0xd4e28` path instead of the `0xd4e40` path). That is outside this session's stated
constraint of live **LV1** RAM pokes, and the LV1 text window in `lv1_mem_100000_300000.bin` contains
**no** `0x8204`/`0x8202` immediate compares (verified: 0 hits for nine encodings), so the selector
dispatch in LV1 works on the extracted low byte — the exact LV1 branch is still to be derived. P3
therefore needs either (a) an LV2/VSH live poke decision from the owner, or (b) an LV1-surface
re-derivation of the LPAR-manager selector-4 branch. Flagged, not assumed.