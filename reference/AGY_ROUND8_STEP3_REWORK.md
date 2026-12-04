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

**Chosen mechanism: A (LV2 `op`-flip), with B (PS3MAPI VSH write) as the fallback.** Each is doable
in principle with the tools this project has, and each has exactly **one** bounded derivation left
(named below). The Cobra LV2 hook's own `param` local is *not* a lever — flipping it changes only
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

### 1.2 The one bounded derivation left: the LV2 syscall-379 handler entry

`[UNK]` the exact LV2 address. Derive it (static, off-console) from the already-analyzed project
`local_only/p16_service_context/ghidra/projects/lv2_targeted_d7f9d4de3683` (or re-import
`local_only/p16_service_context/lv2_kernel.elf`, base `0x8000000000000000`), via pyghidra
(`-Xmx3G`, one job):

1. Locate the LV2 syscall dispatch table; read entry **379** → the `sys_sm_shutdown` handler VA.
   (Cross-check: the handler is the function containing the call Cobra patches as
   `shutdown_copy_params_call`, i.e. the caller of the copy-params subroutine that Cobra replaces
   with `shutdown_copy_params_patched` — `local_only/cobra_storage_ext.c:3447`.)
2. In that handler, find the first instruction that uses `op` (syscall arg0, r3). Inject there.
3. Convert the handler VA to its `poke.lv2` address (`live = VA − 0x8000000000000000`); confirm it
   lies in the proven-RW LV2 kernel text window (same class as Cobra's `0x0053xxxx` patches and the
   `ss_server` pokes at `0x714xxx`).

### 1.3 The injection (trampoline, same proven mechanism as round-7 §4)

A `poke.lv2` code injection: replace the handler's first instruction with a branch to a scratch
trampoline in free LV2 text (peek-verify zero first, as `tools/patch_cobra_netemu_disc.py` does),
trampoline logic:

```
; r3 = op (16-bit). Flip only 0x8204 -> 0x8202.
lis   r11,0x8204 ; ori skipped (0x8204 fits) -> use: li r11,0 ; oris/ori as needed
cmplwi r3,0x8204         ; (materialize 0x8204 in a temp if cmplwi imm range insufficient)
bne   <skip>
li    r3,2 ; oris r3,r3,0x8200  -> r3 = 0x8202   ; (or: rlwinm to set low byte = 2)
<skip>:
<displaced original instruction>
b     <handler_entry+4>
```
Finalize with `dcbf 0,rX ; sync ; icbi 0,rX ; isync` over the patched words (cache coherency, as
round-7 §4's trampoline). Exact encodings to be generated and decode-verified (as
`scratch/round7_p3_trampoline.py` did) once the handler entry VA from §1.2 is known. Every store
target is inside LV2 kernel text = RW (§2 audit).

Revert: restore the original first instruction word; zero the trampoline. Or reboot (pokes vanish).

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
| A | LV2 kernel text: handler first word + a free LV2-text trampoline region | **RW** | Cobra itself patches LV2 text live at `0x0053xxxx` (`tools/patch_lv2_cobra.py`) and the project pokes `ss_server` text at `0x714690/0x714710/0x714720` (`tools/patch_all_live.py:38-56`) — same LV2 kernel text surface, proven durable `[P-console]` |
| A | the exact handler/trampoline addresses | audit again once §1.2 pins them — must be inside the proven LV2 text window, never in read-only emulator memory (a store there powers the PS3 off, `docs/NETEMU_KNOWLEDGE.md`) | pending §1.2 |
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
4. **Selector flip (this doc):** Mechanism A pokes (after §1.2 pins the addr) or Mechanism B PS3MAPI
   writes; read-back the flipped word(s).
5. Keep `ss_server1` trio patched, `ss_server3` duo STOCK, bd-setup stubs STOCK (round-7 §3.4, §5.1).
6. Launch via the XMB disc icon (`scratch/launch_disc_xmb.py`), then
   `python -I tools/run_test.py --attach --keep`. Success = region-0 `first8 != 0x058000339b000000`
   or `0x5004/0x46` status `!= 5`, fresh snapshot (round-7 §5.2).
7. **Before any further PS2 launch:** restore stock netemu (installer, round-7 §5.4) and revert the
   flip + the record (an optical-opening probe is not fail-open).

---

## 5. Stop conditions

Unchanged from round-7 §6, plus: if §1.2 cannot pin the LV2 handler entry **and** Mechanism B's
PS3MAPI transport is not exposed on this console, the selector flip is not reachable with current
tooling → report and stop (do not poke a mismatched or unproven site). The premise risk (that a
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
| exact LV2 syscall-379 handler entry; VSH pid + process base; PS3MAPI transport on this console | UNK | §1.2, §2 — bounded next derivations |
