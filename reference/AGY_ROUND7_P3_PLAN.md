# Round-7 P3 plan — run `ps2_netemu.self` under the `0x8202` (soft/legacy) LPAR profile

Executable on-console procedure. Console: PS3 slim CECH-25xx, Evilnat 4.93 + Cobra 8.x, webMAN MOD
1.47.48 at `192.168.0.169`. Windows-native; all live writes are webMAN `peek.lv1/poke.lv1` +
`peek.lv2/poke.lv2` RAM pokes (reboot-recoverable). **No `/dev_flash` write. No WSL.**

Inputs built on (not re-derived): `reference/AGY_8202_GRANT_FINDINGS.md` §4.4 (the three coordinated
P3 changes) and §0.3–0.4; `reference/AGY_ROUND6_FINDINGS.md` §7 (P3 ranking), §8.1/8.2 (corrections +
the vaddr→phys WINDOW rule), §10 (the data window and the LPAR record addresses);
`docs/SPU_AUTH_WALL.md` (tests 3–6 all negative; the persist-vs-revert asymmetry);
`local_only/normal_exit_analysis/sysmgr_80000000.asm`; `local_only/lv1_mem_100000_300000.bin`.

Legend: `[P-console]` observed on this console in earlier runs; `[P-int]` decoded this session from
this project's own 4.93 dumps (static, internal); `[INF]` follows from cited facts; `[UNK]` no evidence.

---

## 0. Answer up front — what is reachable with live pokes alone

| Step | What | Reachable with `peek.lv1/poke.lv1` + `peek.lv2/poke.lv2` alone? |
|---|---|---|
| 1 | Live-locate the PS2_SW LPAR record | **YES** — `peek.lv1` only. Correction to the brief: the anchor strings **ARE** in the local dump, byte-verified this session (see §1); the live step is a 1-view readback, and a window-walk hunt is the fallback. |
| 2 | Repoint the record's image path to `ps2_netemu.self\0` | **YES** — two `poke.lv1` words (§2). |
| 3 | Restore selector `0x8202` + size `0x4F0` at the VSH launch site | **YES** — two `poke.lv2` words at the **live** VSH sites `0x16D4E28`/`0x16D4E34`, derived this session from `local_only/vsh_493.elf` + VSH live base `0x910000` (§3). The `0xC4E34/0xC4E28` CEX numbers are **not** the 4.93 sites (confirmed this session, §3.1). Flipping Cobra's condition variable live is **not** the way — the patch is applied at boot. |
| 4 | Param-block fix-up (`buf[8]=3`, `--COBRA--` at +9, `memcpy +0x2A←+0x118,6`) | **Only as a `poke.lv2` code injection** at Cobra's hook (§4) — never as a data poke; and **not required** for this test (see §4.2). |
| — | The one thing that is *not* a poke at all: the SM's acceptance of a selector-2 request | **Read-only pre-flight check (§0.1); if it fails, P3 cannot be completed with live pokes — STOP** (see §6). |

**Everything in steps 1–3 is two-to-four pokes on surfaces this project has already proven durable:
LV1 data (`0x12b2xx`), VSH text (live `0x16D4E28`).** The record overwrite and the VSH revert are the
entire mechanism; step 4 is optional seasoning.

### 0.1 The one real risk — settle it read-only BEFORE any poke (fail-open)

`[P-int]` 4.93 `sysmgr_ss` accepts a selector-2 reboot request **only** if the System-Manager object
the request resolves to has ability bit `0x8` set (software emulation): selector decode at
`sysmgr_80000000.asm:28643-28646` (`lbz r31,0x2(r31)` selector byte @ `0x8001BF88`), selector-2 gate
`asm:28663-28666` (`cmpwi cr7,r31,0x2` @ `0x8001BFE8`; `rlwinm r0,r0,0,0x1c,0x1c` = ability bit
`0x8` @ `0x8001BFF4`), accept → mode `2` stored at `0x8001C090`, LPAR construct `bl 0x80020d78`
with `r3 = selector` at `0x8001C078`. The SM object is picked by the index at `c0000590`
(`asm:30353-30360`, table `c000d1b0`) which the request dispatcher writes per request at
`0x8001CF2C` (`asm:29644`).
`[P-int]` the PS2_SW record's ability `0x0201226d` **has** bit `0x8`; PS2_NE's `0x412265` does **not**
(both verified live-addressable: §1 table).
`[UNK]` which SM object a GameOS-issued `0x8202` request resolves to on this console (the LV2 request
header path into `0x8001CF2C` was not traced offline).

**Pre-flight (read-only, ~6 `peek.lv1` views, fail-open):**
1. `curl "http://192.168.0.169/peek.lv1?798590"` → current SM object index (u32, `c0000590`,
   phys `0x798590` — data window `phys = vaddr − 0xc0000000 + 0x793000`, ROUND6 §10.1
   `reference/AGY_ROUND6_FINDINGS.md:361-381`).
2. `curl "http://192.168.0.169/peek.lv1?7a01b0"` → the 4 object pointers (table `c000d1b0`, 32 B).
3. For the live pointer `P`: `peek.lv1?{P+0x18:x}` (type byte) and `peek.lv1?{P+0x1c8:x}` (ability word).
   Expect `0x00412265` (NE class) at XMB today.
**Decision rule:** if an SW-class object (ability bit `0x8` set, e.g. `0x0201226d`) exists in the
table *and* nothing offline contradicts selector-2 routing to it, proceed — this is the same routing
that delivers a `0x8202` request to a soft-class object on BC consoles (`[P-public]` stock softemu
launch requires it). If the gate rejects the request, sysmgr takes the reject path at
`asm:28675-28680`: logs, constructs **selector 1** and returns 5 — i.e. it loads `ps2_emu.self`
(which *is* on this flash, ROUND6/AGY_8202 obstacle 2) → black screen, no snapshot, **not fail-open**.
That outcome is the P3 failure mode of §5.3; recovery there. Do **not** "fix" it by poking bit `0x8`
into the NE object — that only changes the gate, and a netemu-class construction still carries the
stubbed disc-setup vtables (`reference/AGY_8202_GRANT_FINDINGS.md:202-214`).

---

## 1. Step 1 — live-locate the PS2_SW record (peek.lv1)

`[P-int]` The anchor strings **are** in `local_only/lv1_mem_100000_300000.bin` (base phys `0x100000`),
verified byte-exact this session (`scratch/round7_verify.py` output); this also confirms and slightly
corrects ROUND6 §10.2 (`reference/AGY_ROUND6_FINDINGS.md:392-409`):

| field | PS2_SW record | PS2_NE record |
|---|---|---|
| authority id `10 20 00 00 03 00 00 01` | phys `0x12B210` | phys `0x12B500` *(round-6 table said `0x12B510`; the name/path rows there are right)* |
| name | `PS2_SW_LPAR` @ `0x12B218` | `PS2_NE_LPAR` @ `0x12B508` |
| **image path** | **`/local_sys0/ps2emu/ps2_softemu.self` @ `0x12B238`** (NUL at `0x12B25B`) | `/local_sys0/ps2emu/ps2_netemu.self` @ `0x12B528` |
| ability word | `0201226d` @ `0x12B36C` | `00412265` @ `0x12B65C` |

The filename substring `ps2_softemu.self` starts at **phys `0x12B24B`** (`0x12B238 + 19`, the
`/local_sys0/ps2emu/` prefix). The record table sits inside the empirically safe LV1 window
`[0x100000,0x300000)` (`[P-console]` 4229 read-only windows, zero faults — `local_only/agy_p13_task.txt:1`).
The round-6 §8.2 `+0xFB000/+0x10B000` window rule applies to *text*; this is **data** in the same
physical window, and the peek/poke address is the physical address itself (no window math).

**Step 1a — readback (must match before any poke):**
```
curl "http://192.168.0.169/peek.lv1?12b238"
```
Expected 34 bytes: `2f 6c 6f 63 61 6c 5f 73 79 73 30 2f 70 73 32 65 6d 75 2f 70 73 32 5f 73 6f 66 74
65 6d 75 2e 73 65 6c 66 00` and then zeros (`elf\0` ends at `0x12B25B`).
If it does **not** match, the table moved this boot → run the hunt (1b), then re-verify.

**Step 1b — the live hunt (fallback; read-only).** Walk `peek.lv1` in 512-byte views (step `0x1F0`,
overlapping, exactly the proven P12 pattern — `local_only/agy_p12_scan_task.txt:4`) over
`0x12B000..0x12C000` first (cheapest), then the whole `0x100000..0x300000` if needed, searching for
`2f 6c 6f 63 61 6c 5f 73 79 73 30 2f 70 73 32 65 6d 75 2f` (`/local_sys0/ps2emu/`) and for the 8-byte
authority id. Parameters proven safe there: one request at a time, ≥0.15 s apart, 10 s timeout,
abort on the first HTTP error after one retry, abort after 3 parse errors, dry-run first.

**How to compute the path-string phys address:** dump file offset + `0x100000` (the dump's base);
the live `peek.lv1` URL takes that same physical address (`0x12B238` ↔ offset `0x2B238`).

---

## 2. Step 2 — repoint the image path (poke.lv1)

`[P-int]` `ps2_softemu.self` is absent from this console's flash, `ps2_netemu.self` is present
(`reference/AGY_8202_GRANT_FINDINGS.md:401-404`, citing `docs/P0F_SOFTEMU_AND_COBRAUSB.md`), so the
SW record is a dead pointer today. Overwrite **only the filename**, in place:

```
http://192.168.0.169/poke.lv1?12b24b=7073325f6e657465     # 0x12B24B: "ps2_net"
http://192.168.0.169/poke.lv1?12b253=6d752e73656c6600     # 0x12B253: "mu.self\0"
```

- Bytes: `70 73 32 5f 6e 65 74 65 6d 75 2e 73 65 6c 66 00` = `"ps2_netemu.self\0"` (16 B at
  `0x12B24B..0x12B25A`).
- Length rule: NUL-terminate. The 16 bytes exactly cover the old 16-char filename **and** its
  terminator, so the stale trailing `f` (old byte at `0x12B25A`) is consumed by the new NUL at
  `0x12B25B`; bytes `0x12B25C+` are already zero — leave them. The allocation has slack (the SW record
  spans `0x12B210..0x12B500`, ability word at `0x12B36C`), so nothing else is touched.
- Readback: `peek.lv1?12b238` must now end `…70 73 32 5f 6e 65 74 65 6d 75 2e 73 65 6c 66 00`
  (`ps2_netemu.self\0`) followed by zeros; also `peek.lv1?12b528` unchanged (the NE record is not touched).
- Revert (after the run): `poke.lv1?12b24b=7073325f736f6674` (`"ps2_soft"`),
  `poke.lv1?12b253=656d752e73656c66` (`"emu.self"`) — i.e. restore `"ps2_softemu.self"` with its NUL
  at `0x12B25B` (the original byte at `0x12B25A` is `f`; the original NUL position is unchanged).

---

## 3. Step 3 — restore selector `0x8202` + size `0x4F0` at the VSH launch site (poke.lv2)

### 3.1 The sites (4.93-derived, this session — the CEX numbers in the brief are stale)

`[P-int]` `local_only/vsh_493.elf` (pulled from `/dev_flash/vsh/module/vsh.self`, mtime 2026-12-03;
`scratch/round7_vsh.py`) text segment `vaddr 0x10000`. The PS2 launch site — the exact pair Cobra's
`ps2tonet` modulespatch entry rewrites (`reference/AGY_8202_GRANT_FINDINGS.md:378-385`:
`ORI(R3,R3,0x8204)` at the op site + `LI(R5,0x40)` at the size site):

| site | 4.93 ELF vaddr | stock word | meaning |
|---|---|---|---|
| size | `0xD4E28` | `38a004f0` | `li r5,0x4f0` (soft block) |
| op | `0xD4E34` | `60638202` | `ori r3,r3,0x8202` (selector 2) |
| (native net pair, for reference) | `0xD4E40`/`0xD4E4C` | `38a00040`/`60638204` | `li r5,0x40` / `ori r3,r3,0x8204` |

The `0xC4E28/0xC4E34` numbers in the brief are the 3.55-era CEX numbering: at ELF `0xC4E28` the 4.93
VSH holds `4bffe011` (an ordinary `bl`) — confirming ROUND6 §10.3
(`reference/AGY_ROUND6_FINDINGS.md:412-420`); the 4.93 sites are the `+0x10000` siblings.
`[P-int]` VSH live base in LV2 = `0x910000` (webMAN's own dump page:
`local_only/webman_debug_mem.h:177` `if(param[10]=='v'){start=0x910000;}`), so
**live = ELF vaddr + `0x900000`**:

**live addresses: size `0x16D4E28`, op `0x16D4E34`** (`[INF]` the +0x900000 mapping; the readback in
3.2 is the proof — if it mismatches, run the hunt in 3.3.)

`[P-public]` On this slim `ps2emu_type == PS2EMU_SW` → `condition_ps2softemu = 1`
(`local_only/cobra_storage_ext.c:3379-3385`, `get_ps2emu_type` `cobra_storage_ext.c:2414-2427`), so
Cobra's ps2tonet pair is applied at boot: today `0x16D4E28` should read `38a00040` and `0x16D4E34`
`60638204`.

### 3.2 The pokes (revert — restore the soft pair)

```
http://192.168.0.169/peek.lv2?16d4e28     # expect 38a00040 (li r5,0x40)  [Cobra applied]
http://192.168.0.169/peek.lv2?16d4e34     # expect 60638204 (ori r3,r3,0x8204)
http://192.168.0.169/poke.lv2?16d4e28=38a004f0    # li r5,0x4f0
http://192.168.0.169/poke.lv2?16d4e34=60638202    # ori r3,r3,0x8202
```
Readback both again (must be `38a004f0` / `60638202`). **Answer to "revert or condition-false":
revert the two words** — flipping `condition_ps2softemu` live does not unpatch anything, the modules
patch is applied at boot (`[INF]` from `cobra_storage_ext.c:3447` + boot-time application).
With the soft pair restored, a launch through this site issues `sys_sm_shutdown(0x8202, buf, 0x4F0)`;
Cobra's hook then takes its `param == 0x8202` branch (`cobra_storage_ext.c:2559-2562`:
`prepare_ps2emu = 1`, **no** fatal, **no** `build_netemu_params`), and the request reaches the SM as
selector 2 with the full `0x4F0` soft block.

### 3.3 The live-locate hunt (only if 3.2's readback mismatches)

Read-only `peek.lv2` window walk over the VSH text (`0x910000..0xF60000`, 512-byte views, step
`0x1F0`) searching for the 16-byte pattern `38a004f0 78640020 38600000 60638202` (stock) or
`38a00040 78640020 38600000 60638204` (Cobra-applied). First match = the site; derive live op/size
addresses from it. Same request discipline as §1b.

### 3.4 What this changes downstream (`[INF]`, one citation each)

- Cobra's optical-fatal bypass (`tools/patch_lv2_cobra.py`) is **not** needed for this launch: the
  fatal lives only in Cobra's `param == 0x8204` branch (`cobra_storage_ext.c:2563-2599`; compiled at
  live `0x005308C4`, `tools/patch_lv2_cobra.py:19-25`).
- `tools/patch_cobra_netemu_disc.py` (the common-hook trampoline) hooks a site that only runs on the
  `0x8204` branch — it will **not** fire. Do not apply it for this run.
- **Keep the two `ss_server3` auth pokes STOCK.** `tools/patch_all_live.py:57-68` rewrites
  `0x165B54 li r3,2` → `li r3,0x29` and `0x165CD0 li r3,0x1E` → `li r3,0x29` — that is exactly Cobra's
  auth *neutralisation* (reset + clean key), "the opposite of what a genuine disc needs"
  (`docs/SPU_AUTH_WALL.md:36-39`). The P3 run needs the **stock** `li r3,2` so the load worker issues
  the privileged `0x5004/0x02` (`reference/AGY_8202_GRANT_FINDINGS.md:288-303`). Apply only the three
  `ss_server1` pokes (`tools/patch_all_live.py:38-56`, addresses `0x714690/0x714710/0x714720`) for the
  diagnostic flush; leave `0x165B54 = 38600002` and `0x165CD0 = 3860001e`.
  `[UNK]` whether the flush strictly needs the `ss_server3` duo — `docs/SPU_AUTH_WALL.md:276-281`
  only proves the full set of five worked. If no fresh snapshot results, that is a flush problem
  (not a P3 verdict) — see §5.3.

---

## 4. Step 4 — the param-block fix-up (optional; code injection only)

### 4.1 What it is and that it is real

The transform is Cobra's `build_netemu_params` forward conversion
(`reference/AGY_8202_GRANT_FINDINGS.md:369-376`): `buf[8]=3`; `"--COBRA--"` at `buf+9`;
`memcpy(buf+0x2A, buf+0x118, 6)`. `[P-int]` Verified in the compiled Cobra binary that this console
runs: `local_only/stage2.cex` (LV2 base `0x520000`), file offset `0x108B0` = live `0x005308B0` —
byte-identical to the live signature `81 29 00 00 3d 29 ff ff 39 29 00 a0 2b 89 00 01`
(`tools/patch_lv2_cobra.py:38-39`); the inlined conversion is at live `0x005308DC..0x0053097C`
(`li r25,3` @ `0x005308EC` → `stb r25,8(r30)` @ `0x00530930`; `memcpy(net,soft,8)`;
`strcpy(net+9,"--COBRA--")`; `memcpy(net+0x2A, soft+0x118, 6)` @ `0x00530968-0x0053096C`).

### 4.2 Where it must run — and why it is NOT required for this test

`[P-int]` The param compare of Cobra's `shutdown_copy_params_patched` is at live **`0x00530830`**
(`ori r0,r0,0x8202` @ `0x00530830`; `cmp cr7,r31,r0` @ `0x00530834`; `beq cr7 → 0x00530C40`
@ `0x00530838`; the `0x8204` compare @ `0x0053083C-0x00530848`; function prologue before
`0x00530830`, `copy_from_user` at `0x005307F4-0x00530824`, so **`r31 = op` and `r30 = the kernel
param block, already populated**, at the compare).
`[P-int]` The fix-up **cannot** be a data poke: the block is a per-launch copy (`copy_from_user`
refills it every call). It is reachable **only** as a `poke.lv2` code injection at `0x00530830` —
the same proven mechanism class as `tools/patch_cobra_netemu_disc.py` (hook word + PIC trampoline +
`dcbf/sync/icbi/isync`), with the exact words generated and decode-verified by
`scratch/round7_p3_trampoline.py`:

```
hook word:  http://192.168.0.169/poke.lv2?530830=4800b4d0      # b 0x0053BD00 (was 60008202)
trampoline @ 0x0053BD00 (30 words / 120 B, peek-verify zero first):
  53bd00=3d6b82027f9f5800   lis r11,0x8202 ; cmpw cr7,r31,r11
  53bd08=419e00103d6b8204   beq cr7 -> 53bd18 ; lis r11,0x8204
  53bd10=7f9f5800409e005c   cmpw cr7,r31,r11 ; bne cr7 -> 53bd70
  53bd18=380b0003997e0008   li r11,3 ; stb r11,8(r30)
  53bd20=3d6b2d2d616b434f   lis r11,'--' ; ori r11,'CO'
  53bd28=917e00093d6b4252   stw r11,9(r30) ; lis r11,'BR'
  53bd30=616b412d917e000d   ori r11,'A-' ; stw r11,13(r30)
  53bd38=380b002d997e0011   li r11,'-' ; stb r11,17(r30)
  53bd40=380b0000997e0012   li r11,0 ; stb r11,18(r30)         (NUL at +0x12)
  53bd48=e97e0118917e002a   ld r11,0x118(r30) ; stw r11,0x2a(r30)
  53bd50=e97e011cb17e002e   ld r11,0x11c(r30) ; sth r11,0x2e(r30)
  53bd58=7c00f0ac4c00012c   dcbf 0,r30 ; sync
  53bd60=3d6b5308616b0830   lis r11,0x5308 ; ori r11,0x0830
  53bd68=7c005fac4e00012c   icbi 0,r11 ; isync
  53bd70=600082024bff4ac0   <displaced> ori r0,r0,0x8202 ; b 0x00530834
```
Semantics: only a `0x8202` launch (our P3 launch) is touched; the `0x8204` ISO/optical launch and
every other op (`0x8201`, `0x1100`, `0x200`…) fall through bit-identically (fail-open). The
`+0x118` source is valid because with the §3 revert the kernel block is the full `0x4F0`.
Revert: `poke.lv2?530830=60008202` and zero `0x0053BD00..0x0053BD77`.

**But under selector 2 the fixed-up 0x40-byte view is never delivered to the guest:** the
soft/legacy class's vtable slot `+0x78` is a `li r3,0x1; blr` stub
(`reference/AGY_ROUND6_FINDINGS.md:150-152`), so no SM extra-param message is sent — only the netemu
class reads it (`+0x78 = 0x8001DCA0`, same lines). The guest-visible carrier of the marker is
`/dev_hdd0/tmp/game/ps2bootparam.dat` (written by `build_netemu_params` on the `0x8204` path only —
`local_only/cobra_storage_ext.c:2534-2549`), a plain HDD file, FTP-writable with no poke at all.
**And the v13 probe does not need any of it** — it self-writes its snapshot through the stock UFS
helpers (`experiments/netemu_firmware_probe1/src/owned.c:460-469`), so the region-0 read and the
snapshot flush are unaffected by the missing marker. `[INF]` Conclusion: run P3 **without** the
trampoline first; it is needed only for a future actual-play attempt (and even then via
ps2bootparam.dat, not the SM message). Leave the console's existing `ps2bootparam.dat` untouched —
`[UNK]` whether netemu requires it at boot; the probe's drive reads are independent of it.

---

## 5. Step 5 — launch, read, recover, revert

### 5.1 Pre-launch state checklist (peek-verify each)

| # | item | expected |
|---|---|---|
| 1 | stock netemu on flash | `bad3e45c…` (`docs/SPU_AUTH_WALL.md:453`) — **restore first if the v13 probe is installed**; see 5.4 |
| 2 | §1 readback | `/local_sys0/ps2emu/ps2_softemu.self` @ `0x12B238` |
| 3 | §2 readback | `ps2_netemu.self\0` @ `0x12B24B` |
| 4 | §3.2 readback | `38a004f0` @ `0x16D4E28`, `60638202` @ `0x16D4E34` |
| 5 | `ss_server1` trio | patched (`tools/patch_all_live.py --check`) |
| 6 | `ss_server3` duo | **STOCK** `38600002` @ `0x165B54`, `3860001e` @ `0x165CD0` |
| 7 | bd-setup stubs (`0x118AD8/0x118AE0/0x118AE8/0x118AF0`) | **STOCK** (`38600001`/`38600000`) — the 4-poke lever is proven negative (`docs/SPU_AUTH_WALL.md:283-301`) and is orthogonal to the auth gate |
| 8 | `tools/patch_lv2_cobra.py --check` | STOCK is fine (not needed); if PATCHED, `--restore` |
| 9 | console state | XMB up (HTTP 200, ~73 W on the Tapo P115), TDU disc (SLES_544.66) inserted |

### 5.2 Launch + read

1. Launch the disc through the **XMB disc icon** (the VSH path, i.e. the site poked in §3): BT pad
   `UP` to the disc icon, `X` to launch — `scratch/launch_disc_xmb.py` does exactly this
   (read it, run it, or have the owner press the buttons). **Not** `webMAN /play.ps3` — that route
   issues `0x8204` directly and bypasses the VSH site.
2. `python -I tools/run_test.py --attach --keep` — skips launch, waits ≤3 min for webMAN to return,
   FTPs `/dev_hdd0/tmp/netemu_owned_snapshot.bin`, runs `decode_snapshot.py`
   (`tools/run_test.py:44-99`). The PS2 window is ~18 s boot → 66 s
   (`docs/SPU_AUTH_WALL.md:250`); if it does not return in 3 min → §5.3.
3. **Success** (`experiments/netemu_firmware_probe1/decode_snapshot.py:106-108`):
   `region0_read.first8 != 0x058000339b000000` — ideally
   `delivered: cd001` (sector 16 ISO9660) — **or** the `0x5004/0x46` status field `!= 5`
   (5 = the guest-caller rejection, `docs/SPU_AUTH_WALL.md:88-91`). The snapshot must be *fresh*
   (run_test prints `NO NEW RUN` otherwise; v13 marker `0x4f574e375a00000d`,
   `docs/SPU_AUTH_WALL.md:388-393`).

### 5.3 Failure modes and exact recovery

- **Black screen / no fresh snapshot** = the guest never started: the SM gate rejected selector 2
  (§0.1 — constructs selector 1 → `ps2_emu.self`), the record did not resolve, the image was
  rejected, or the soft memory map rejected netemu (the documented rename outcome:
  `reference/AGY_8202_GRANT_FINDINGS.md:409-415`). `[UNK]` which of these — the snapshot is the only
  witness and it is absent.
- **Freeze / power-off** (HTTP down *and* low wattage, or owner says so — confirm both, never the
  HTTP alone): `python tools/ps3_auto.py recover` (30 s AC cut; `/dev_hdd0/autoexec.bat` re-arms
  syscall 377 every boot so the console auto-boots — `docs/AUTOMATION.md`, PROVEN 3/3). Notify the
  owner only on exit 2/3.
- **Revert before any further PS2 launch** — an optical-opening probe is **not** fail-open
  (`AGENTS.md`): restore the stock netemu (§5.4), then
  `poke.lv2?16d4e28=38a00040`, `poke.lv2?16d4e34=60638204` (re-apply Cobra's pair — or reboot, which
  re-applies it), then `poke.lv1?12b24b=7073325f736f6674` + `poke.lv1?12b253=656d752e73656c66`,
  and `tools/patch_all_live.py` back to whatever state it was (verify each with a peek).

### 5.4 Restoring the stock netemu (mandatory after any optical-opening run)

Install the stock file through the proven installer only:
`powershell -NoProfile -ExecutionPolicy Bypass -File tools/install_netemu.ps1 -File local_only/stock_ps2_netemu.self -Force`
(`dev_blind?1` → FTP `/dev_blind/ps2emu/ps2_netemu.self` → read back + hash → `dev_blind?0` in a
`finally`; expected sha256 `bad3e45c9a81f25726e414b146ea5a112f28216ab4bdd2fd9f5c81b33d04c80a`).
Backup of the current (probe) file to `local_only/backups/` + `/dev_hdd0/ps2netemudisc/netemu_backup/`
first, as always.

---

## 6. Stop conditions — say it plainly

P3 **is** doable with live pokes alone for steps 1–3 (the record path + the VSH selector/size
revert), and step 4 is reachable as a `poke.lv2` code injection but is **not required** for the
diagnostic. The procedure stops, unpoked, if either pre-flight fails:

1. **§0.1**: no SW-class SM object is reachable for a selector-2 request, or the ability gate
   demonstrably rejects it → the selector-2 request never reaches LPAR construction; with live pokes
   alone there is no legitimate lever left (poking bit `0x8` into the NE object changes the gate, not
   the construction profile — a false trail).
2. **§1a/§3.2 readbacks do not match** after the hunts → the addresses are boot-dependent; re-derive
   from a fresh dump before poking (never poke a mismatched site).

And the remaining hypothesis risk, stated honestly: `[INF]` that a soft-class construction makes the
LV1 load worker's branch chain hold so the privileged `0x5004/0x02` executes
(`reference/AGY_8202_GRANT_FINDINGS.md:288-303`, §3.4) is the whole premise of P3; if the chain does
not hold, the run is negative with a clean revert and P3 closes.

---

## 7. Claim register

| claim | class | citation |
|---|---|---|
| SW/NE record strings + abilities at phys `0x12B210/0x12B238/0x12B36C`, `0x12B500/0x12B528/0x12B65C` | P-int (this session, byte-verified) | `scratch/round7_verify.py`; ROUND6 §10.2 `reference/AGY_ROUND6_FINDINGS.md:392-409` |
| NE authority is at `0x12B500` (round-6 table's `0x12B510` row spacing is off; name/path rows right) | P-int | `scratch/round7_verify.py` |
| `ps2_softemu.self` absent / `ps2_netemu.self` present on this flash | P-int | `reference/AGY_8202_GRANT_FINDINGS.md:401-404` |
| 4.93 VSH launch pair `0xD4E28`/`0xD4E34`; CEX `0xC4E28/0xC4E34` are stale | P-int (this session) | `scratch/round7_vsh.py`; ROUND6 §10.3 `reference/AGY_ROUND6_FINDINGS.md:412-420` |
| VSH live base `0x910000` → live sites `0x16D4E28/0x16D4E34` | P-int (base) + INF (mapping) | `local_only/webman_debug_mem.h:177` |
| ps2tonet applied on this console (condition true for SW) | P-public | `local_only/cobra_storage_ext.c:3379-3385`, `2414-2427`, `3447`; `reference/AGY_8202_GRANT_FINDINGS.md:378-385` |
| `0x8202` branch of the hook: no fatal, no `build_netemu_params` | P-public | `local_only/cobra_storage_ext.c:2559-2562` |
| compiled hook: signature `0x005308B0`, param compare `0x00530830` (`r31`=op, `r30`=block), inlined `build_netemu_params` `0x005308DC..0x0053097C` | P-int (this session) | `scratch/round7_stage2.py` vs `tools/patch_lv2_cobra.py:38-39` |
| selector-2 gate = ability bit `0x8`; mode 2; construct with `r3 = selector` | P-int | `local_only/normal_exit_analysis/sysmgr_80000000.asm:28643-28680`, `30353-30360`, `29644` |
| soft class never delivers the extra-param block (`+0x78` stub) | P-int | `reference/AGY_ROUND6_FINDINGS.md:150-152` |
| probe self-writes its snapshot (no Cobra marker needed) | P-int | `experiments/netemu_firmware_probe1/src/owned.c:460-469` |
| `ss_server3` `0x29` pokes neutralise the disc-setup `0x02` | P-console/P-public | `tools/patch_all_live.py:57-68`; `docs/SPU_AUTH_WALL.md:36-39` |
| flush worked with the 5 A+B patches live (subset unproven) | P-console | `docs/SPU_AUTH_WALL.md:276-281` |
| success/failure readback fields | P-int | `experiments/netemu_firmware_probe1/decode_snapshot.py:106-108` |
| LV1 record table is boot-static (poke survives the transition) | INF | `[P-console]` sysmgr_ss-surface pokes persist, LPAR-manager text reverts (`docs/SPU_AUTH_WALL.md:135-168`) |
| which SM object a `0x8202` request resolves to | **UNK** | §0.1 pre-flight; `asm:29644` (index set per request) |