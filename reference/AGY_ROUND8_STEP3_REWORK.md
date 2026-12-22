# Round-8 step-3 rework — reach selector 2 without touching VSH process memory

**Supersedes `reference/AGY_ROUND7_P3_PLAN.md` §3 only.** §1 (live-locate the `PS2_SW` record),
§2 (`poke.lv1` image-path repoint, phys `0x12B24B`), §5 (launch via `tools/run_test.py --keep`,
the auto-returning v13 probe) and §5.3–§5.4 (recovery / revert) are **unchanged** — reference them,
do not restate. Console: PS3 slim CECH-25xx, Evilnat 4.93 + Cobra 8.x, webMAN MOD 1.47.48 at
`192.168.0.169`. Windows-native. All live writes are `peek.lv1/poke.lv1` + `peek.lv2/poke.lv2`
RAM pokes, reboot-recoverable. **No `/dev_flash` write. No WSL.**

Generator: `scratch/r8b_lv2_selector2.py` (run `python -I scratch/r8b_lv2_selector2.py`; it prints
every URL below and re-decodes every word it emits — 14/14 encoder self-tests pass against real
words read out of this project's own dumps).

Legend: `[P-console]` observed on this console; `[P-int]` decoded this session from this project's
own 4.93 dumps (static, internal); `[P-public]` public source; `[INF]` follows from cited facts;
`[UNK]` no evidence.

---

## 0. Verdict

**Mechanism A is doable with the tools we have, and it is the one to run. Mechanism B is not
available and is documented as a dead end with evidence.**

Round-7 §3 put the flip at the VSH site (`live = VSH-ELF-vaddr + 0x900000`). `[P-console]` that
mapping is wrong: `peek.lv2?16d4e28` returns no readable view, while `peek.lv2` at genuine LV2-kernel
addresses parses fine. VSH is GameOS *process* memory and is not in the `poke.lv2` space. The
`+0x900000` theory is closed.

But the selector is **not only in VSH**. It is the 16-bit `op` that travels
`VSH → syscall 379 → LV2 sys_sm_shutdown → SM request → sysmgr_ss`
(`[P-public/INF]` `reference/AGY_8202_GRANT_FINDINGS.md:66-75,142-160`), and `sys_sm_shutdown` lives
in **LV2 kernel text**, which *is* `poke.lv2`-addressable and *is* a proven RW surface. `[P-int]`
decoded this session from `local_only/p16_service_context/lv2_kernel.elf` (project's own 4.93 LV2
kernel, PH0 `vaddr 0x8000000000000000 filesz 0x352230`, so `live = ELF vaddr − 0x8000000000000000`
and webMAN ORs in `BASE_MEMORY`, `local_only/webman_debug_mem.h:29-42`):

* `sys_sm_shutdown` op/param block entry at ELF `0x800000000000aa5c` → **live `0x0000aa5c`**;
* inside it, `or r31,r3,r3` (`0x800000000000a944`) keeps the **op in r31**, and
  `or r30,r5,r5` (`0x800000000000a94c`) keeps the **size in r30**;
* `0x800000000000aa04 cmpldi cr4,r30,0x600` is the size ceiling (`0x40` and `0x4F0` both pass);
* at `0x800000000000aad8` LV2 does `or r6,r30,r30` (size into r6) before calling the callee, which
  on this Cobra build is `shutdown_copy_params_patched`. `[P-int]` Cobra's own
  `local_only/main_cobra7.c:96` `{ shutdown_patch_offset, MR(R6, R31) }` is a *parallel* kernel
  patch on the same path (it hands `op` to the callee's `param` slot rather than the size); since
  the stock ELF contains **0** occurrences of that word, the live console's installed value is
  Cobra's runtime patch. Preflight anchor E pins the site either way — see §3.1.

**The flip therefore belongs in LV2 kernel text, before the op is handed to Cobra's callee.** That is
strictly better than the VSH site (which Cobra rewrote back to `0x8204` at boot anyway):
LV2 kernel text is not re-patched at boot, so the single poke survives until reboot.

### 0.1 Why the size word needs no change — this settles question (a)

`[P-int]` the block length is **never** carried in the block and is **never** re-read from r30 after
`0x800000000000aa5c`. The two and only two consumers of the length are:

1. `0x800000000000aa04 cmpldi cr4,r30,0x600` + `bgt cr4` — a ceiling check (`0x600`), not an
   equality check. `0x40` passes; so would `0x4F0`.
2. `0x800000000000aadd8 or r6,r30,r30` — r6 = length handed to the callee's `copy_from_user`
   (`0x8000000000264798` region: `cmpldi cr7,r6,0x600` then `bl 0x8000000000064824` alloc +
   `bl 0x800000000000fa88` copy).

Downstream the selector is used as the **LPAR id**, not as a length:
`0x800000000000aa68 rldicl r3,r31,0x38,0x38` (r3 = op & 0xFF = selector byte) →
`bl 0x261648` / `bl 0x261640` / `bl 0x263e98` set target mode 1/2/3/5
(`[P-int]` `0x800000000000aa68-0x800000000000ab14`). `sysmgr_ss` then does the same:
`0x8001bf88 lbz r31,0x2(r31)` selector byte, `0x8001c080-0x800000000000ab14`-equivalent
`li r11,2` for selector 2 (`local_only/normal_exit_analysis/sysmgr_80000000.asm:28643-28646`,
`28705-28711`).

So under selector 2 the delivered block may be **either** `0x40` or `0x4F0` bytes — the length is
decoupled from the selector. `[P-public]` AGY_8202 §4.2 obstacle #6 already reached the same
conclusion: "arg-size `0x4F0` vs `0x40` — **not a real obstacle**: netemu reads `0x40` bytes, so a
larger block is tolerated" (`reference/AGY_8202_GRANT_FINDINGS.md:407`), and the netemu loader
`+0x78 = 0x8001dca0` sets buffer size to `0x40` (`:393-396`). `[INF]` a `0x40`-byte native block
under selector 2 is read in full, so the extra `0x4B0` bytes are **don't-care** for this diagnostic
(question (b)): the soft class never delivers the extra-param message anyway — vtable slot `+0x78`
is a `li r3,1;blr` stub (`reference/AGY_ROUND6_FINDINGS.md:150-152`) — and the v13 probe self-writes
its snapshot through stock UFS helpers (`experiments/netemu_firmware_probe1/src/owned.c:460-469`).
**Conclusion: rewrite r31 only; leave r30 (size) alone.** That is what the trampoline does.

---

## 1. Chosen mechanism — numbered, copy-pasteable procedure (replaces round-7 §3)

> Slot into `reference/AGY_ROUND7_P3_PLAN.md` between §2 and §5. Everything in §1, §2, §5, §5.3,
> §5.4 stays as written. §3.4's *warnings still apply*: keep the `ss_server1` trio patched, keep the
> `ss_server3` duo **STOCK**, keep the bd-setup stubs **STOCK**, do **not** apply
> `tools/patch_lv2_cobra.py` and do **not** apply `tools/patch_cobra_netemu_disc.py` for this run
> (both hook the `0x8204` branch, which will no longer be taken — and `tools/patch_lv2_cobra.py`
> would also collide with this plan's trampoline slot).

### Step 3.0 — pre-flight, read-only (fail-open)

Run each; **every one must match exactly or STOP** (`[P-int]` every expected value is a byte-exact
word read out of `local_only/p16_service_context/lv2_kernel.elf`, the stock 4.93 LV2 kernel):

```
curl "http://192.168.0.169/peek.lv2?aa5c"   # 2fbe0000   cmpdi cr7,r30,0        <- hook site
curl "http://192.168.0.169/peek.lv2?aa28"   # 60008202   ori  r0,r0,0x8202       <- site id A
curl "http://192.168.0.169/peek.lv2?aa38"   # 60008204   ori  r0,r0,0x8204       <- site id B
curl "http://192.168.0.169/peek.lv2?aa60"   # eba28290   ld   r29,-0x7d70(r2)   <- site id C
curl "http://192.168.0.169/peek.lv2?aa6c"   # 7fa3eb78   or   r3,r29,r29        <- site id D
curl "http://192.168.0.169/peek.lv2?aad8"   # 7fc6f378   or   r6,r30,r30        <- site id E
```

Anchors A–E pin the function: A and B are the only `li r0,0 / ori r0,r0,0x8202 / cmpd` and
`…0x8204 / cmpd` pairs in the op-accept chain, C is the `ld r29` that opens the tail, D sits on the
selector path at `0xaa68`, E is the length hand-off immediately before the callee.

Also confirm the trampoline slot is free (each must read `00000000`; these are Cobra stage2
alignment-padding words — the same 160-byte provenance as `tools/patch_cobra_netemu_disc.py` and
`docs/P15_COBRA_KERNEL_HOOK.md:68`):

```
for a in 53bd00 53bd08 53bd10 53bd18 53bd20 53bd28 53bd30 53bd38 53bd40; do
  curl "http://192.168.0.169/peek.lv2?$a"    # expect 00000000
done
```

Finally confirm Cobra's own stage2 is still intact (its signature is what we rely on for the
`0x00530830` compare that the flipped `param` reaches):

```
python -I tools/patch_lv2_cobra.py --check   # expect STOCK: 41 9d 06 c8 48 00 00 00
```

> If `tools/patch_lv2_cobra.py --check` reports `PATCHED`, `--restore` first — the earlier
> `0x8204` optical-bypass trampoline occupied part of this plan's slot.

### Step 3.1 — write the trampoline (9 pokes, 68 bytes)

Order matters: trampoline **before** hook word, so the hook never branches into half-written code.

```
http://192.168.0.169/poke.lv2?53bd00=480000057d8802a6   # bl +4 ; mflr r12        (PIC anchor)
http://192.168.0.169/poke.lv2?53bd08=3d8cffad398ced58   # addis r12,r12,-0x53 ; addi r12,r12,-0x12A8
                                                         #   -> r12 = 0x0000aa5c (true 64-bit EA)
http://192.168.0.169/poke.lv2?53bd10=3800000060008204   # li r0,0 ; ori r0,r0,0x8204
http://192.168.0.169/poke.lv2?53bd18=7f9f0000409e0020   # cmpd cr7,r31,r0 ; bne cr7 -> 0x53bd3c
http://192.168.0.169/poke.lv2?53bd20=3800000060008202   # li r0,0 ; ori r0,r0,0x8202
http://192.168.0.169/poke.lv2?53bd28=7c1f03787c0060ac   # mr r31,r0 ; dcbf 0,r12
http://192.168.0.169/poke.lv2?53bd30=4c00012c7c0067ac   # sync ; icbi 0,r12
http://192.168.0.169/poke.lv2?53bd38=4e00012c2fbe0000   # isync ; <displaced> cmpdi cr7,r30,0x0
http://192.168.0.169/poke.lv2?53bd40=4baced2000000000    # b 0x0000aa60 ; nop pad
```

### Step 3.2 — install the hook word (1 poke)

```
http://192.168.0.169/poke.lv2?aa5c=485312a4      # b 0x0053bd00   (was 2fbe0000 cmpdi cr7,r30,0)
```

### Step 3.3 — read back (all must match; if any mismatches, revert §4 and STOP)

```
curl "http://192.168.0.169/peek.lv2?aa5c"    # expect 485312a4
curl "http://192.168.0.169/peek.lv2?53bd00"  # expect 480000057d8802a6
curl "http://192.168.0.169/peek.lv2?53bd08"  # expect 3d8cffad398ced58
curl "http://192.168.0.169/peek.lv2?53bd10"  # expect 3800000060008204
curl "http://192.168.0.169/peek.lv2?53bd18"  # expect 7f9f0000409e0020
curl "http://192.168.0.169/peek.lv2?53bd20"  # expect 3800000060008202
curl "http://192.168.0.169/peek.lv2?53bd28"  # expect 7c1f03787c0060ac
curl "http://192.168.0.169/peek.lv2?53bd30"  # expect 4c00012c7c0067ac
curl "http://192.168.0.169/peek.lv2?53bd38"  # expect 4e00012c2fbe0000
curl "http://192.168.0.169/peek.lv2?53bd40"  # expect 4baced2000000000
```

### Step 3.4 — what now reaches the System Manager, and why it is selector 2

* The VSH disc-icon launch still issues the **native** `0x8204` with the native `0x40` block
  (`[P-public]` `local_only/cobra_storage_ext.c:378-385` applied at boot, `:2563` branch).
* LV2 `sys_sm_shutdown` validates it (`0xaa04` size ceiling, `0xaa34-0xaa40` op compare) and lands
  on the hooked word.
* The trampoline sees `r31 == 0x8204` and sets `r31 := 0x8202`. `r30` (size) is untouched.
* The displaced `cmpdi cr7,r30,0x0` runs, then LV2 continues at `0x0000aa60` with `r31 = 0x8202`.
* At `0x800000000000aad8` LV2 does `or r6,r30,r30` (still the `0x40` length) and calls
  `shutdown_copy_params_patched`; inside it, `r30 = argp` = the kernel block and `r31 = op`
  (`[P-int]` `0x005307dc or r30,r4,r4`, `0x005307d8 or r31,r6,r6`). The `param == 0x8202` branch at
  `0x00530830/0x00530834` fires: `beq cr7 → 0x00530C40` → `prepare_ps2emu = 1`, **no fatal, no
  `build_netemu_params`** (`local_only/cobra_storage_ext.c:2559-2562`; `0x00530834`'s displaced
  compare and `0x00530838`'s `beq cr7,0x00530C40` verified in `local_only/stage2.cex`).
* LV2 then sets target mode **2** from the selector byte (`0x800000000000aa68`-tail), and
  `sysmgr_ss` resolves the `PS2_SW` record — whose image path §2 already repointed to
  `ps2_netemu.self` (`[P-int]` `local_only/normal_exit_analysis/sysmgr_80000000.asm:28643-28646`,
  `28705-28711`; `reference/AGY_ROUND7_P3_PLAN.md` §1–§2).

Net effect: **selector 2 (soft/legacy LPAR profile) with `ps2_netemu.self` as the image**
— the P3 premise, reached entirely inside poke.lv2-addressable LV2.

### Step 3.5 — fail-open proof (question (c))

The trampoline's only conditional is `bne cr7 -> OUT` on `r31 == 0x8204`.

* `r31 == 0x100` (power off), `0x200` (soft reboot), `0x1200` (hard reboot): not equal → straight
  to OUT, which is the displaced `cmpdi cr7,r30,0x0` + `b 0x0000aa60`. **Bit-identical** to stock,
  including CR state (`cmpd cr7` then `cmpdi cr7` both write cr7, and the displaced word is the last
  writer before `0xaa64`'s `bne cr7`).
* `r31 == 0x8201` (LPAR 1) and `r31 == 0x1100`: same, fall through untouched.
* `r31 == 0x8202` (a genuine soft launch, e.g. stock BC): falls through untouched — the flip is
  idempotent and never double-applied.
* `r31 == 0x8204` — the native netemu launch: the only rewritten path, and only `r31` changes.
  Every register the trampoline touches (`r0`, `r12`) is caller-saved / scratch and dead at the
  branch-back point; `r1` is never modified. CR7 is written by the displaced word, exactly as stock.
* Non-PS2 `sys_sm_shutdown` callers never reach `0x0000aa5c` at all — the op-accept chain at
  `0xaa14-0xaa58` exits to `0xab04` first.

The one behaviour change that is real and intended: **on a selector-2 request the `0x40`-byte native
block is what arrives, not a `0x4F0` soft block.** Per §0.1 that is sufficient for the diagnostic.

---

## 2. Store-target audit — every poke address, and why it is RW

| # | store target | value | in proven-RW LV2 range? | basis |
|---|---|---|---|---|
| 1 | `0x0000aa5c` (hook word) | `485312a4` | **YES** | LV2 kernel text. `[P-int]` `local_only/p16_service_context/lv2_kernel.elf` PH0 `flags=5` (R-X) covers `0x0..0x352230`; LV2's own text is RW at runtime — `[P-public]` `local_only/main_cobra7.c:527-534` `apply_kernel_patches()` does plain `*addr = data` stores into LV2 kernel text (incl. `shutdown_patch_offset`, `mem_base2`, `patch_func8`), i.e. the same class of addresses. |
| 2–9 | `0x0053bd00` … `0x0053bd44` (trampoline, 9 words) | see §3.1 | **YES** | Cobra stage2 text at LV2 base `0x00520000`. `[P-int]` `tools/patch_lv2_cobra.py:110` pokes `0x005308C0` and `tools/patch_cobra_netemu_disc.py:61-95` writes the same `0x0053BD00` region — `[P-console]` those tools are the project's proven durable poke surface. Address sits inside the documented 160-byte trampoline provenance `0x0053bd00..0x0053bd9f` (`docs/P15_RESUME_AUDIT.md:41`, `docs/P18_SS_SERVER3_HARDWARE_AUTH.md:121-124` shows it zeroed to stock state). |
| 10 | `0x12b24b` (record filename, §2) | `7073325f6e657465` | **YES** | LV1 data window `[0x100000,0x300000)`, `[P-console]` 4229 read-only windows with zero faults (`local_only/agy_p13_task.txt:1`); round-7 §2. |
| 11 | `0x12b253` (record filename, §2) | `6d752e73656c6600` | **YES** | same. |

**Not touched by this plan:** `/dev_flash` (nothing), LV2 kernel text below `0x0000aa5c` (nothing),
`0x00530830` / `0x005308C0` Cobra stage2 body (nothing — the hook is in LV2, not Cobra), and the VSH
process (nothing — that is the whole point). The plan's stores are 2 in LV2 kernel text + 9 in Cobra
stage2 alignment padding + the 2 §2 LV1 data pokes = 13 stores, all in proven-RW surfaces.

---

## 3. Claim register (updated for the reworked step)

| claim | class | citation |
|---|---|---|
| `peek.lv2` at `0x16D4E28`/`0x16D4E34` (VSH `+0x900000` sites) returns no readable view | P-console | this round's read-only verification (`reference/opencode_round8_prompt.txt:20-22`) |
| VSH lives in GameOS process memory, not in the `poke.lv2` address space | P-int/P-console | as above; `peek.lv2` at `0x5308B0` parses fine by contrast |
| LV2 kernel ELF `local_only/p16_service_context/lv2_kernel.elf` is the stock 4.93 kernel, base `0x8000000000000000`, PH0 covers `0x0..0x352230` | P-int | `scratch/r8b_lv2_check.py` (PH/SH dump); `scratch/r8b_lv2_dis.py` disasm |
| **0 occurrences** of Cobra's `MR(R6,R31)` (`0x7fe6fb78`) in that LV2 image → the image is stock, and the live console's installed word is Cobra's runtime patch, not the ELF's | P-int | byte scan of `0x0..0x352230`; `local_only/main_cobra7.c:96` |
| `sys_sm_shutdown` keeps op in r31 and block length in r30; length never re-read after `0xaa5c` | P-int | `0x800000000000a944`/`0xa94c`; sole readers `0xaa04` (`cmpldi …,0x600` ceiling) and `0xaad8` (`or r6,r30,r30`) |
| selector byte → LPAR target mode 1/2/3/5 in LV2 and in `sysmgr_ss` | P-int | `0x800000000000aa68`-tail; `local_only/normal_exit_analysis/sysmgr_80000000.asm:28643-28646,28705-28711` |
| hook site `0x0000aa5c` is the head of the op-accepted / LPAR-reboot tail (reached by `beq cr7` from the op compares) | P-int | `0xaa14-0xaa58` chain landing on `0xaa5c`; preflight anchors A–E |
| a `0x40`-byte block under selector 2 is sufficient; extra `0x4B0` bytes are don't-care for the diagnostic | P-public + P-int | `reference/AGY_8202_GRANT_FINDINGS.md:393-396,407`; soft-class `+0x78` stub `reference/AGY_ROUND6_FINDINGS.md:150-152`; probe self-writes snapshot `experiments/netemu_firmware_probe1/src/owned.c:460-469` |
| trampoline is fail-open for every op except `0x8204`; CR7 restored by the displaced word; no RWX store outside audit | P-int | decode-back of all 17 emitted words (`scratch/r8b_lv2_selector2.py`, 14/14 encoder self-tests vs real dump words) |
| LV2 kernel text is RW at runtime | P-public | `local_only/main_cobra7.c:527-534` `apply_kernel_patches()`, plain stores into LV2 text |
| `0x0053BD00..0x0053BD9F` is a proven-used, revertible trampoline slot | P-console/P-int | `tools/patch_cobra_netemu_disc.py:61-95`; `docs/P15_COBRA_KERNEL_HOOK.md:68`; `docs/P18:121-124` (restored to stock) |
| the flip survives boot-time re-patching (unlike the VSH site, which Cobra rewrites to `0x8204`) | INF | LV2 kernel text is not re-patched at boot by Cobra's `modulespatch` (which targets VSH); `local_only/cobra_storage_ext.c:3379-3385` |
| **webMAN MOD 1.47.48 exposes no HTTP endpoint that writes GameOS/VSH process memory** | P-public | §4 below |

---

## 4. Mechanism B — evaluated and rejected (evidence, not assertion)

Question: does webMAN MOD 1.47.48 expose an HTTP endpoint that *writes* VSH (`vsh.self`) process
memory? **No.**

`[P-int]` The webMAN source tree already mirrored in this repo
(`local_only/webman_source_tree.json`, 15 891 paths, `aldostools/webMAN-MOD`) contains **no**
`process`/`vsh`/`setmem` write endpoint. The complete HTTP surface for memory is
`local_only/webman_debug_mem.h:201-489`, and it is *kernel/LV1/LV2 only*:

* `poke.lv1` / `poke.lv2` → `poke_chunk_lv1/lv2` → `poke_lv1/pokeq`, i.e. `BASE_MEMORY | addr`
  (`local_only/webman_debug_mem.h:14-42`, `358-380`). No `pid` parameter, no process selector.
* `peek.lv2?…` reads the same kernel space (`:436`, `:451`).
* `find.lv*` and `hexview.ps3` operate on the same LV1/LV2 space or on a **file** (`:213-280`,
  `:382-411`) — `patch_file`/`dump.ps3?mem|lv1|lv2|vsh|flash` are all LV1/LV2/flash/file views;
  `dump.ps3?vsh` is hard-coded to `start = 0x910000` (`:177`) — a *read* view, and the `0x910000`
  value is precisely the discredited `+0x900000` mapping.

`[P-public]` The public webMAN MOD source (fetched during this evaluation from
`raw.githubusercontent.com/aldostools/webMAN-MOD/master/include/cmd/ps3mapi.h`) confirms the
whole process-memory capability is `#ifdef PS3MAPI`:

```
else if(islike(param, "/setmem.ps3mapi")) { ps3mapi_setmem(pbuffer, html, param); }
else if(islike(param, "/getmem.ps3mapi")) { ps3mapi_getmem(pbuffer, html, param); }
```

`ps3mapi_setmem` → `ps3mapi_patch_process(pid, address, buf, len, 0)` → PS3MAPI opcode `0x0032`
via `system_call_6(SC_COBRA_SYSCALL8, SYSCALL8_OPCODE_PS3MAPI, PS3MAPI_OPCODE_SET_PROC_MEM, …)`
(`local_only/webman_debug_mem.h:104-112` for the GET form, `0x0031`; the SET form is `0x0032`).
That path needs (i) PS3MAPI compiled in, (ii) the PS3MAPI TCP API on port 7887, and (iii) a
Cobra/PS3MAPI-enabled payload — `flags/other/flags_ps3mapi.h` in the webMAN tree is a separate
build flag from the `DEBUG_MEM` surface this console demonstrably exposes. `[UNK]` whether this
console's build enables it; `local_only/webman_cmds.txt` returned HTTP 404 when probed, and
`local_only/webman_debug_mem.h` — the header matching this build's feature set — has no
`PROCESS`/`MEMORY SET` handler at all.

`[UNK]` Even if PS3MAPI were enabled, the VSH process base would still need deriving: the
`+0x900000` figure is disproven, and no project dump or tool gives the live GameOS process base for
`vsh.self`. So Mechanism B has **two** independent unknowns stacked on one another.

**Decision: Mechanism B is not available with the tools we have. Mechanism A is the mechanism.**
(If a future console probe shows `/setmem.ps3mapi` live, the fallback would be
`/setmem.ps3mapi?pid=<vsh>&addr=<base+0xD4E28>&val=38a004f0` + `/…D4E34… 60638202`; do not assume
it works.)

---

## 5. Stop conditions

Same as round-7 §6, with §3 replaced by this plan:

1. **Step 3.0 pre-flight must match byte-for-byte** (anchors A–E, the 9 trampoline slots, and
   `tools/patch_lv2_cobra.py --check` = STOCK). Any mismatch → the addresses are boot-dependent or
   a previous trampoline is armed → **do not poke**; clear/restore first or reboot.
2. **Step 3.3 readback mismatch** → revert §4 immediately and STOP; do not launch.
3. Round-7 §0.1 (SM ability-bit `0x8` gate) still governs whether selector 2 can be accepted — that
   pre-flight is read-only and unchanged.
4. Round-7 §5.2's success criteria are unchanged: `region0_read.first8 != 0x058000339b000000`
   (ideally `delivered: cd001`), or the `0x5004/0x46` status field `!= 5`; fresh v13 snapshot
   (`0x4f574e375a00000d`).
5. **Revert before any further PS2 launch** — an optical-opening probe is not fail-open
   (`AGENTS.md`): restore the stock netemu via the installer (round-7 §5.4), then §4 below, then
   §2's record revert, and verify each with a peek.

---

## 6. Revert (round-7 §5.3 adds this alongside its own reverts)

```
http://192.168.0.169/poke.lv2?aa5c=2fbe0000          # restore stock cmpdi cr7,r30,0x0
for a in 53bd00 53bd08 53bd10 53bd18 53bd20 53bd28 53bd30 53bd38 53bd40; do
  http://192.168.0.169/poke.lv2?$a=0000000000000000  # zero the trampoline
done
```

Or, simplest and safest: **reboot** — all live LV1/LV2 pokes vanish with it
(`docs/AUTOMATION.md`, `AGENTS.md`). If XMB is in a confusing/stuck state mid-session, use
`python -I tools/ps3_auto.py restart` (webMAN `/restart.ps3`) rather than BT-pad navigation; a
reboot clears the hook too, so re-apply §1, §2, §3 in order afterwards.