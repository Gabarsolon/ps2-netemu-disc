# Round-8 — step-3 rework: reach selector 2 without poking VSH process memory

Supersedes `reference/AGY_ROUND7_P3_PLAN.md` §3 only. Steps §1, §2 (the `PS2_SW` LPAR record
locate + image-path repoint via `poke.lv1`, phys `0x12B24B`) and §5 (launch via
`tools/run_test.py --keep`, the auto-returning v13 probe; recovery/revert) are unchanged — reference
them, do not restate.

Console: PS3 slim CECH-25xx, Evilnat 4.93 + Cobra 8.x, webMAN MOD 1.47.48 at `192.168.0.169`.
All live writes are reboot-recoverable RAM pokes. No `/dev_flash` write. No WSL.

Legend: `[P-console]` observed on this console; `[P-int]` decoded this project from its own 4.93
dumps; `[P-public]` public source; `[INF]` follows from cited facts; `[UNK]` no evidence.

---

## 0. Verdict up front

Round-7 §3 put the selector flip at the **VSH** launch site (claimed live `0x16D4E28`/`0x16D4E34`
via an assumed `VSH-ELF-vaddr + 0x900000` mapping into LV2). **That is unreachable and the mapping
is wrong:** `[P-console]` this round, `peek.lv2?16d4e28` returns no readable view, while
`peek.lv2` at true LV2-kernel addresses (`0x5308B0`, and the raw ELF vaddr `0xD4E28`) parses fine.
VSH is **GameOS process memory**, not in the LV2-kernel (`poke.lv2`) address space. The
`+0x900000` readback proof failed. Do not reopen that theory.

The selector, however, is not only in VSH. It is the `op` argument that travels
**VSH → syscall 379 → LV2 `sys_sm_shutdown` → SM request packet over VUART 2 → `sysmgr_ss`**
(`[P-public/INF]` `reference/AGY_8202_GRANT_FINDINGS.md:142-160` §1.4; the 16-bit `op` = operation
`0x82` + low-byte selector, `reference/AGY_8202_GRANT_FINDINGS.md:66-75` §1.1,
`docs/P0H_LV1_ANALYSIS.md:143`). So the flip can be made **inside LV2**, which *is* `poke.lv2`-
reachable, OR by writing the VSH process directly through PS3MAPI (not `poke.lv2`).

Two size/shape worries from round-7 are **not** obstacles:

- **`0x40` vs `0x4F0` block size:** netemu reads only the first `0x40` bytes of whatever block it is
  given (`[P-int]` `sysmgr_ss` netemu param loader vtable `+0x78 = 0x8001dca0` "sets buffer size to
  0x40", `reference/AGY_8202_GRANT_FINDINGS.md:393-396` §4.1; `[P-public]` obstacle #6 "not a real
  obstacle", `:409-413` §4.2). A larger block is tolerated; a `0x40` block delivered under selector 2
  is read in full.
- **The param-block fix-up (`buf[8]=3`, `--COBRA--`, `+0x2A`):** required only for an *actual-play*
  SM extra-param message, which the soft class never sends anyway (`+0x78` is a `li r3,1; blr` stub,
  `reference/AGY_ROUND6_FINDINGS.md:150-152`). The v13 probe self-writes its snapshot through stock
  UFS helpers (`experiments/netemu_firmware_probe1/src/owned.c:460-469`), so the region-0 read and
  the snapshot flush do not depend on it. **Not needed for this diagnostic.**

**Chosen mechanism: A (LV2 `op`-flip) — now fully PINNED (§1.2: handler `0xa928`, flip site `0xa944`,
exact trampoline §1.3), with B (PS3MAPI VSH write) as the fallback.** The Cobra LV2 hook's own
`param` local is *not* a lever — flipping it changes only
Cobra's branch choice, not the `op` the kernel sends to the SM (`shutdown_copy_params_patched`
copies the param block and branches; it does not build the SM packet —
`local_only/cobra_storage_ext.c:2552-2599`).

---

## 1. Mechanism A — flip `op` low-byte 4→2 in the LV2 `sys_sm_shutdown` path (`poke.lv2`)

### 1.1 What and where

`sys_sm_shutdown` is LV2 syscall **379** (`[P-int]` VSH wrapper `0x192da4` issues syscall 379 at
`0x192db0`, `docs/P0G_SOFTEMU_ANALYSIS.md:184`). Its first argument is the 16-bit `op`
(`0x8204` on this SW console after Cobra's boot-time `ps2tonet` VSH patch; stock VSH is `0x8202`).
The flip: at the LV2 syscall-379 handler, before `op` is serialized into the SM request, rewrite
`op == 0x8204 → 0x8202` (leave any other value bit-identical = fail-open). Size (`0x40`) is left
as-is — a `0x40` block under selector 2 is fine (§0).

Combined with §2's record repoint (`PS2_SW` image path → `ps2_netemu.self`), selector 2 then
resolves to the `PS2_SW` record, loads `ps2_netemu.self` under the **soft/legacy LPAR profile**, and
the SLL load worker's branch chain runs the privileged `0x5004/0x02` disc authenticate that the
`0x8204` path skips (`reference/AGY_8202_GRANT_FINDINGS.md:288-303` §3.4) — the whole P3 premise.

### 1.2 The LV2 syscall-379 handler — PINNED (this session, pyghidra on the 4.93 kernel)

`[P-int]` From `local_only/p16_service_context/lv2_kernel.elf` (4.93, base `0x8000000000000000`,
project `lv2_targeted_d7f9d4de3683`; `scratch/lv2_sc379.py`, `scratch/lv2_tbl.py`,
`scratch/lv2_dis_smshutdown.py`):

- Syscall dispatch table (descriptor-pointer array, 1024 entries, stride 8) at VA `0x8000000000363be0`.
- Entry **379** (`0x363be0 + 379*8 = 0x363f58`) → descriptor `0x8000000000303c40` → function entry
  **`0x800000000000a928`** = `sys_sm_shutdown`. Live `peek.lv2`/`poke.lv2` address = **`0xa928`**
  (`live = VA − 0x8000000000000000`). Cross-check vs 3.55 (`sc 379 = 0x0097ac`,
  `local_only/agy/bt_hardcut_wake_analysis.md:103`): same low-text cluster, with `sc 377 = 0x0b6dc`,
  `sc 378 = 0xab48`, `sc 380 = 0xa798` adjacent — consistent.

`[P-int]` Decoded body (`scratch/lv2_dis_smshutdown.py` output):

- `0xa944: or r31,r3,r3` → **`op` is held in r31** for the whole function; `r30 = size` (arg2),
  `r28 = buf` (arg1).
- Root/permission gate at `0xa9a4-0xa9b4`; size bound `cmpldi r30,0x600; bgt → err` at `0xaa04-0xaa10`.
- Op dispatch `0xaa14-0xab14`: the valid ops `0x100, 0x200, 0x8202, 0x8204, 0x8201, 0x1100, 0x1200`
  (note `0x8204` matched at `0xaa34-0xaa40`: `li r0,0; ori r0,r0,0x8204; cmpd cr7,r31,r0; beq 0xaa5c`)
  all converge at **`0xaa5c`**; anything else → error return.
- **The selector is the op low byte, emitted at `0xaa78: rldicl r4,r31,0x0,0x38`** (`r4 = r31 & 0xFF`)
  → `bl 0x8000000000261640` (r3 = the SM/VUART context `r29`); the op high byte `0x82` is emitted at
  `0xaa68: rldicl r4,r31,0x38,0x38` → `bl 0x8000000000261648`. (The size!=0 path at `0xaa9c` copies
  the param block in, then falls into this same `0xaa68` selector emit.)

So r31 is the only carrier of the selector, used only by the dispatch compares and the `0xaa68/0xaa78`
emit. **Rewriting r31 `0x8204 → 0x8202` any time after `0xa944` and before `0xaa68`** makes the
request reach the SM as selector 2 with op high byte `0x82` unchanged, and the dispatch still matches
(`0x8202` is itself a valid op → `beq 0xaa5c`). Size (r30) is left untouched (`0x40` is ≤ `0x600` and
tolerated, §0).

### 1.3 The injection (trampoline, same proven mechanism as round-7 §4)

Hook the single instruction at **`0xa944`** (`or r31,r3,r3`, word `0x7c7f1b78`): replace it with a
branch to a scratch trampoline in free LV2 text (peek-verify the region is zero first, as
`tools/patch_cobra_netemu_disc.py` does), trampoline at address `T`:

```
T+0x00:  7c7f1b78   or    r31,r3,r3      ; displaced original (0xa944)
T+0x04:  38000000   li    r0,0
T+0x08:  60008204   ori   r0,r0,0x8204   ; r0 = 0x8204
T+0x0C:  7fbf0000   cmpd  cr7,r31,r0
T+0x10:  409e0008   bne   cr7,T+0x18     ; not 0x8204 -> no change (fail-open)
T+0x14:  3be0fffe   addi  r31,r0,-2      ; r31 = 0x8204 - 2 = 0x8202
T+0x18:  48......   b     0x8000000000a948   ; back to handler+0x20 (the instr after 0xa944)
```
Hook word at `0xa944`: `b T` = `0x48000000 | ((T-0xa944) & 0x03fffffc)`. The back-branch at `T+0x18`:
`0x48000000 | ((0xa948-(T+0x18)) & 0x03fffffc)` (both within ±32 MiB of a Cobra-region `T`). Every op
other than `0x8204` falls through bit-identically = fail-open. Finalize with
`dcbf 0,rX; sync; icbi 0,rX; isync` over the two patched locations (as round-7 §4). `[INF]` pick `T`
in the proven-RW Cobra stage2 scratch — default `T = 0x0053BD00` (the block round-7 §4 reserved),
**peek-verify zero first**.

Concrete pokes for `T = 0x0053BD00` (`[P-int]` branch words computed + offsets checked this session):
```
# trampoline (verify 0x53BD00..0x53BD1B reads zero first):
poke.lv2?53bd00=7c7f1b7838000000     # or r31,r3,r3 ; li r0,0
poke.lv2?53bd08=600082047fbf0000     # ori r0,r0,0x8204 ; cmpd cr7,r31,r0
poke.lv2?53bd10=409e00083be0fffe     # bne cr7,+8 ; addi r31,r0,-2  (r31=0x8202)
poke.lv2?53bd18=4bacec30             # b 0x0000a948  (back to handler+0x20)
# then the hook word LAST:
poke.lv2?a944=485313bc               # b 0x0053BD00   (was 7c7f1b78)
```
`0x485313bc`: `0xa944 + 0x5313BC = 0x53BD00`. `0x4bacec30`: `0x53BD18 − 0x5313D0 = 0xa948`.

**Pre-poke verify (console, read-only):** `peek.lv2?a944` must read `7c7f1b78`.
`[P-console]` **LIVE-VALIDATED 2026-12-04** (`scratch/peek_lv2_validate.py`, `scratch/peek_lv2_dump.py`):
- `peek.lv2?a944 = 7c7f1b78` ✓ (hook site, stock, not itself hooked); `peek.lv2?aa78 = 7be40620` ✓
  (the `rldicl r4,r31,0,0x38` selector emit); `peek.lv2?53bd00 = 00000000` ✓ (trampoline scratch free).
- **`peek.lv2?a928 = 485167d0`**, NOT the stock `7d800026`: Cobra has hooked the function entry live
  (`b 0x5210f8`). Cobra's hook at `0x5210f8` saves r3/r4/r5, calls `0x5323ec`, then at `0x52115c`
  executes the **displaced original `mfcr r12`** (`7d800026`) and `0x521160: bl 0xa92c` — it
  **resumes the original body** with r3/r4/r5 (op/buf/size) restored (`0x521150-0x521158`). So the
  stock body — including the `0xa944` hook site and the `0xaa78` selector emit — **does execute** in
  normal flow. Injecting at `0xa944` is therefore valid alongside Cobra's entry hook.
- **`0xa944` is live-RW:** an identical-value poke (`poke.lv2?a944=7c7f1b78`) returned HTTP 200, read
  back `7c7f1b78`, console stayed up (XMB, 69 W). RW CONFIRMED `[P-console]`.
So the `peek.lv2?a928` check is NOT a stop (it reflects Cobra's live hook, expected); gate only on
`peek.lv2?a944 == 7c7f1b78`. If that mismatches, the kernel moved this boot → re-derive before poking.

Revert: restore `0xa944 = 7c7f1b78`; zero the trampoline. Or reboot (pokes vanish).

---

## 2. Mechanism B (fallback) — write the VSH launch site via PS3MAPI process memory

The exact VSH launch site is **PROVEN static** (round-7 §3.1, byte-verified from
`local_only/vsh_493.elf`): size word `li r5,0x4f0` at ELF vaddr **`0xD4E28`** (stock `38a004f0`;
Cobra-applied `38a00040`), op word `ori r3,r3,0x8202` at ELF vaddr **`0xD4E34`** (stock `60638202`;
Cobra-applied `60638204`). The flip = write stock `38a004f0` / `60638202` back at the live VSH
process addresses.

PS3MAPI *can* write VSH (GameOS) process memory: `ps3mapi_set_process_mem(pid, address, buf, size)`
exists (`local_only/mamba_main.c:439-440`, opcode `PS3MAPI_OPCODE_SET_PROC_MEM`; read side
`PS3MAPI_OPCODE_GET_PROC_MEM 0x0031`, `local_only/webman_debug_mem.h:84-116`). This is the correct
space for VSH, unlike `poke.lv2`.

`[UNK]`/bounded derivations for B:
1. **Transport.** webMAN's HTTP `:80` exposes only `peek/poke.lv1|lv2`
   (`local_only/webman_debug_mem.h:201-320`); it does **not** expose a per-pid process poke over
   HTTP. `set_process_mem` is reached via the **PS3MAPI TCP API (port 7887)** or a `syscall8`
   (`SYSCALL8_OPCODE_PS3MAPI` → `SET_PROC_MEM`). Confirm which the console exposes and script the
   client (Windows-native python socket to 7887, or webMAN's `/syscall.ps3` if it can pass the 6
   args).
2. **VSH pid.** Obtain the vsh process id (PS3MAPI `get_all_pid` / by-name), do not assume.
3. **VSH process base.** Compute live address = vsh-process load base + ELF vaddr `0xD4E28`/`0xD4E34`.
   The ELF text segment vaddr is `0x10000` (round-7 §3.1); derive the actual process base from
   PS3MAPI (do not reuse the discredited `0x900000` LV2 figure).
4. **Timing.** Cobra's `ps2tonet` patch is applied to VSH at module load (boot). Writing stock bytes
   back at XMB un-applies it for the next launch (`[INF]`; confirm by read-back of the two words
   before launch).

Read-back proof before launch: the two VSH words must read `38a004f0` / `60638202`. Revert:
re-write Cobra's `38a00040` / `60638204`, or reboot.

---

## 3. Store-target RW audit

| mechanism | store targets | RW? | basis |
|---|---|---|---|
| A | hook word at LV2 kernel text `0xa928+0x1c = 0xa944` | **RW — CONFIRMED** `[P-console]` 2026-12-04 | identical-value `poke.lv2?a944=7c7f1b78` → HTTP 200, read-back match, console stayed up (§1.3) |
| A | trampoline region `T` (e.g. `0x0053BD00`) | **RW** | Cobra stage2 scratch — Cobra patches `0x0053xxxx` live (`tools/patch_lv2_cobra.py`); peek-verify zero before use |
| B | VSH process text (2 words at `0xD4E28`/`0xD4E34`) | **RW** (GameOS process code pages, writable via PS3MAPI set_proc_mem) | `local_only/mamba_main.c:439` |
| — | `poke.lv1` record bytes (§2, phys `0x12B24B`) | **RW** | round-7 §2, `[P-console]` LV1 data window `[0x100000,0x300000)` |

Neither mechanism writes `/dev_flash`. Both are reboot-recoverable.

---

## 4. Procedure (replaces round-7 §3 in the full P3 run)

1. Pre-flight read-only SM-gate check — unchanged, round-7 §0.1 (confirm a selector-2 request can
   resolve to an ability-bit-`0x8` SM object; if the gate rejects selector 2, STOP — no live lever
   left, round-7 §6).
2. §1 (round-7) — `poke.lv1` locate the `PS2_SW` record; read-back `/local_sys0/ps2emu/ps2_softemu.self` @ `0x12B238`.
3. §2 (round-7) — `poke.lv1?12b24b=…` repoint image path to `ps2_netemu.self\0`; read-back.
4. **Selector flip (this doc):** Mechanism A — verify `peek.lv2?a944 == 7c7f1b78` and
   `peek.lv2?a928 == 7d800026`; peek-verify the trampoline region zero; poke the trampoline words
   then the `0xa944` hook word; read-back all. (Fallback Mechanism B if the verify mismatches.)
5. Keep `ss_server1` trio patched, `ss_server3` duo STOCK, bd-setup stubs STOCK (round-7 §3.4, §5.1).
6. Launch via the XMB disc icon (`scratch/launch_disc_xmb.py`), then
   `python -I tools/run_test.py --attach --keep`. Success = region-0 `first8 != 0x058000339b000000`
   or `0x5004/0x46` status `!= 5`, fresh snapshot (round-7 §5.2).
7. **Before any further PS2 launch:** restore stock netemu (installer, round-7 §5.4) and revert the
   flip + the record (an optical-opening probe is not fail-open).

---

## 5. Stop conditions

Unchanged from round-7 §6, plus: Mechanism A is pinned (§1.2), so the only remaining blocker is if
the §1.3 read-back verify (`peek.lv2?a944`/`?a928`) mismatches on this boot **and** `0xa944` proves
not live-writable — then fall back to Mechanism B, or if its PS3MAPI transport is also not exposed,
report and stop (do not poke a mismatched or unproven site). The premise risk (that a
soft-class construction makes the LV1 load worker run the privileged `0x5004/0x02`) remains the P3
hypothesis under test.

---

## 6. Claim register (delta from round-7)

| claim | class | citation |
|---|---|---|
| VSH site `0x16D4E28` is not LV2-mapped; `+0x900000` mapping wrong | P-console (this round) | round-7 §3.2 readback failure |
| selector = `op` low byte, travels VSH→syscall379→LV2 sys_sm_shutdown→VUART2 packet→sysmgr | P-public/INF | `reference/AGY_8202_GRANT_FINDINGS.md:66-75,142-160` |
| `sys_sm_shutdown` = syscall 379 | P-int | `docs/P0G_SOFTEMU_ANALYSIS.md:184` |
| netemu reads only `0x40` of the block → size `0x40` under selector 2 tolerated | P-int/P-public | `reference/AGY_8202_GRANT_FINDINGS.md:393-396,409-413` |
| param-block fix-up not needed for the v13 probe | INF | `experiments/netemu_firmware_probe1/src/owned.c:460-469`; `reference/AGY_ROUND6_FINDINGS.md:150-152` |
| Cobra hook `param` local is not the SM-packet selector | P-public | `local_only/cobra_storage_ext.c:2552-2599,3447` |
| VSH launch words PROVEN at ELF `0xD4E28`/`0xD4E34` | P-int | round-7 §3.1 (`scratch/round7_vsh.py`) |
| PS3MAPI can write VSH process memory (`set_process_mem`) | P-public | `local_only/mamba_main.c:439-440`; `local_only/webman_debug_mem.h:84-116` |
| webMAN HTTP exposes only peek/poke.lv1|lv2 (no per-pid process poke) | P-int | `local_only/webman_debug_mem.h:201-320` |
| LV2 kernel text is live-RW-pokable | P-console | `tools/patch_lv2_cobra.py`; `tools/patch_all_live.py:38-56` |
| LV2 4.93 syscall table @ `0x363be0` (descriptor-ptr, 1024 entries); sc379 `sys_sm_shutdown` = `0xa928` | P-int (this session) | `scratch/lv2_tbl.py`, `scratch/lv2_sc379.py` |
| `op` held in r31; selector = op low byte emitted at `0xaa78`→`bl 0x261640`; valid ops converge at `0xaa5c`; flip site `0xa944` | P-int (this session) | `scratch/lv2_dis_smshutdown.py` |
| `0xa944` is live-RW via poke.lv2 | **P-console 2026-12-04** | identical-write + readback, console stayed up |
| live: `0xa928` Cobra-hooked (`b 0x5210f8`) but resumes body via `bl 0xa92c` → `0xa944`/`0xaa78` still run | **P-console 2026-12-04** | `scratch/peek_lv2_dump.py` |
| live: PS2_SW record `/local_sys0/ps2emu/ps2_softemu.self` @0x12b238, ability `0x201226d` (bit0x8); TDU `SLES_544.66` inserted (PS2) | **P-console 2026-12-04** | `scratch/smgate_preflight.py`; webMAN disc info |
| SM object gate address (round-7 `0x7a01b0`) is wrong for 4.93; selector-2 resolution still UNKNOWN | UNK | `scratch/smgate_preflight.py` (non-pointer data); round-7 §0.1 |
| VSH pid + process base; PS3MAPI transport on this console (Mech B only) | UNK | §2 — needed only if A's read-back verify fails |
