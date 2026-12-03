# Round-5 probe fix: v13 netemu flushes its snapshot on a clean auto-return too

Round-5 build deliverable (no console action). Fixes the gap found in console
test 4 (docs/SPU_AUTH_WALL.md, "test 4"): with the P1-B drive-off skip the
disc launch returned cleanly to the XMB, and the probe wrote NO fresh snapshot
(`/dev_hdd0/tmp/netemu_owned_snapshot.bin` stayed byte-identical, sha 9cedffc0),
so the region-0/auth read for that run is UNKNOWN.

All addresses/paths are Windows-native `C:`. No WSL. No console install: the
audited SELF stays in `local_only/firmware_probe1/` for the owner to install.

---

## 1. Why v12 wrote nothing on a clean return (PROVEN-internal, from owned.c)

The v12 `write_snapshot()` had exactly two callers, and both require the run to
have reached the 20 s TERMINAL window:

1. `tick()` at phase TERMINAL — reached only after `now-start >= DELAY`
   (`DELAY = 20*79800000` TB ticks, owned.h) **and** `count==100` (one count per
   `owned_refresh` tick). A clean fast return exits long before that.
2. `owned_shutdown()` retry — gated on `Y(0x934161)==2`, which only the TERMINAL
   tick ever writes. On a fast return the reason byte is still 0, so this never
   ran either.

So on a clean auto-return (phase stays TIMER, reason stays 0) neither trigger
fired and the HDD kept the previous file. That matches the test-4 observation
and the earlier `+0xc0` note ("stale now", docs/SPU_AUTH_WALL.md line ~170).

## 2. The minimal change (v13)

`src/owned.c` only (owned.h untouched: no new phases, `DELAY` unchanged):

- **Second delivery trigger in `owned_shutdown()`** (`0x11243c` hook, after
  `native_shutdown`): `if (a==0xb46100 && b==2)` — the same proven disc-init
  shutdown signature — then `reason==2` keeps the v12 stalled-exit retry
  (`write_snapshot(result,0)`), else `write_snapshot_fast(result)`.
- **New `write_snapshot_fast()`**: `valid()` (unchanged full lease/pool/layout/
  cookie/seal check) → phase must be `TIMER` → partial-timer facts
  (`count>=1`, `count<=100`, `last-start < DELAY`) → `ui(0)` + `hdd()` +
  `patterns(lease)` → then the **same guarded ladder the tick uses**
  (`PUBLISHING` → re-validate → `TERMINAL` → re-validate, reset to `TIMER` if a
  transient gate fails) → `*(u8*)0x934161 = 2` (the one reason-byte store the
  TERMINAL tick already makes) → `write_snapshot(result, 1)`.
- **`write_snapshot()` gained a `fast` parameter.** Shared entry gates are
  unchanged (`valid()`, phase==TERMINAL, `ui(2)`, `hdd()`, `patterns`, the
  pre-write re-validation, `phase(CONSUMED)` ordering, one-shot CONSUMED).
  Only the timer-facts line is now two-valued:

  ```c
  if (fast ? (count<1 || count>100 || last-M->start>=DELAY)
          : (last-M->start<DELAY || count!=100)) return;
  ```

  So the stalled path is byte-for-byte the old behaviour, and the fast path
  records the **honest partial run** (`count>=1`, window not closed) — nothing
  is faked, the snapshot's own mailbox words show what happened.

- **Marker bumped v12 → v13**: `probe_store` now writes
  `0x4f574e375a00000d` (was `...00c`). The 2-sector layout is unchanged
  (same OWNSEC1 header, same field positions, same TERMINAL marker
  `(status<<32)|3`, mailbox CONSUMED, reason byte 2, same extension record
  slots); only the *accepted range of the timer facts* differs, so the low
  nibble moved per the layout rule.

- **`decode_snapshot.py`** learned the v13 marker: added
  `0x4f574e375a00000d` to `supported_extensions` and to the v11-layout branch;
  the timer-facts check now accepts, for the v13 marker only, the clean
  auto-return facts (`1<=count<=100`, `elapsed<20s`); output gained
  `delivery: "clean_fast_return" | "stalled_terminal"`. Files with partial
  facts under the v12 marker are still REJECTED ("Invalid boot/timer facts").

## 3. Offline results (this machine)

- `test_decode_snapshot.py`: **8/8 OK** — 5 existing + 3 new
  (v13 fast facts decode and report `clean_fast_return`; v12 marker rejects
  partial facts; v13 marker still accepts the stalled full-window facts).
- `build.py`: **BUILT_OFFLINE_PARENT_VALIDATION_REQUIRED**
  - `ir_audit = PASS_BOUNDED_STORE_POINTERS`
  - `assembly_audit = PASS_ALL_STORE_WORDS_MATCH_BOUNDED_IR_TRANSLATION`
  - `only_slot_and_three_hooks_changed = true`,
    `segment_headers_unchanged = true`, `decrypt_roundtrip_exact = true`
  - code `0x4800..0x73e8` (11240 bytes, fits the slot with headroom), no
    `.data`/`.bss`/`.sdata` in the payload
- **New SELF sha256: `646823b52da449d34733754069a5d2a37f92b6473bbd7776fae4bda5f6b9969d`**
  (ELF sha256 `54199cc74eb7c29e53db57144a6870692c6123ac4c4175c8e3ccb5da1fdae643`)
  at `local_only/firmware_probe1/ps2_netemu_firmware_probe1.self`.
  **Not installed** — the owner runs `tools/install_netemu.ps1` themselves.
- PC emulation (`validate_pc.py --allow-jvm`, one Ghidra JVM): see section 5.

## 4. What did NOT change (fail-open boundary)

- Ownership/epoch gate: still `caller==0x18cb8` in `owned_startup`, unchanged.
- RW-store safety: every store is still only the mailbox (`0x930f20..0x930f80`),
  the reason byte (`0x934161`, 1 byte, written only after the full terminal
  ladder re-validation), or offsets inside the fresh admitted 8192-byte owned
  block. `write_snapshot_fast` adds **no new store target** — it only reads and
  calls `phase()`/`write_snapshot()`. Any unexpected state (no lease, wrong
  phase, count==0, broken `ui`/`hdd`/patterns) returns without touching the
  mailbox, so stock behavior runs.
- The stalled-exit path (`test 3` class): TERMINAL tick self-delivery +
  shutdown retry, identical gates, one-shot via CONSUMED.
- Snapshot layout, hooks (`0xbc168`, `0x11243c`, `0x18cb4`), and the probe's
  optical/VUART sequence are untouched.

## 5. PC emulation status (PROVEN, one exclusive Ghidra JVM)

`python -I -u experiments/netemu_firmware_probe1/validate_pc.py --allow-jvm`:

- **status = PASS**, `jvm_done = True`, **220 cases**, 0 non-PASS,
  17,196,626 instructions, 676 hooked native calls, 162 fresh allocator calls,
  726 trap interceptions, `real_sc_executed = 0` (all HV calls modeled).
- **compiled_store_site_coverage: 249/249 store sites exercised, missing []**
  (includes every store of the new `write_snapshot_fast`, including its
  `phase(ABORTED)` / `phase(TIMER)` reset site — covered by the two
  mid-ladder race cases).
- Stock ELF before == after (hash unchanged); no `/dev_flash`, console, or
  network action anywhere in the flow.
- The 7 new cases all PASS:
  `clean_fast_return_flush_partial_timer` (writes both sectors with the partial
  timer and the native shutdown result), `clean_fast_return_full_count_window_open`
  (count==100 with elapsed<20s is a legal fast case),
  `clean_fast_return_flush_oneshot` (a second shutdown/refresh writes nothing),
  `clean_return_without_tick_no_write` (count==0 → fail-open),
  `clean_return_hdd_gate_fails_no_write` (entry gate → fail-open),
  `clean_return_publication_race_aborts` (mid-ladder UI change → ABORTED, no
  write, no reason store), `clean_return_hdd_race_after_publishing_resets_timer`
  (mid-ladder HDD change → phase reset to TIMER, no write, no reason store).
- The real compiled-PPC snapshot produced by the unchanged stalled path decodes
  with the updated decoder: `delivery=stalled_terminal`, all records parsed
  (`local_only/firmware_probe1/pc_success_snapshot.bin`, file sha
  `74bb687e9298613a3d81a9acb1e707dccee4228d671890c84f192742c23ec06f`).

## 6. Evidence marks

- **PROVEN (PC, this repo):** both v12 triggers required the 20 s/count==100
  window; the v13 flush writes the same-layout snapshot with honest partial
  facts; both store audits pass; offline decoder tests pass; the SELF differs
  from stock only inside the `[0x4800,0x73e8)` slot plus the three hook words.
- **INFERRED:** the clean auto-return reaches the hooked disc-init shutdown at
  `0x11243c` with `(a,b)=(0xb46100,2)` — the same signature the earlier
  stalled-exit shutdown deliveries used (test 3's snapshot was produced by the
  TERMINAL tick; no v11/v12 console run has yet delivered through the shutdown
  hook with a fresh, complete sector). If the console's clean return instead
  tears down through a different path, the hook never fires and the run stays
  INCONCLUSIVE (same class as before, not worse).
- **INFERRED:** at the shutdown hook the anchors `ui()`/`hdd()` still hold
  (they held during the run at every tick; the emulator is exiting, not
  unmapped). If they do not, `write_snapshot_fast` returns fail-open.
- **UNKNOWN:** the actual console behaviour of a v13 run — whether the fast
  flush lands, its `count`/elapsed values, the reason byte's value at the
  hook, and whether the lever run's optical prerequisites populate the
  extension records (a zero-request sector-2 is rejected by the existing v11
  decoder branch — pre-existing behavior, not changed here).
- **UNKNOWN (pre-existing):** whether the clean return even happens with the
  lever live, how long the disc-init screen stays up, and what the region-0/
  auth results are — that is exactly what this snapshot is for.

## 7. Next console test (owner)

Same lever as test 4 (AUTH gate NOP `0x118994` + 4 bd-setup pokes + P1-B
`0x1189bc` drive-off skip), with the v13 SELF installed through the proven
installer. A clean return should now leave a fresh snapshot
(`delivery=clean_fast_return`, `count`/elapsed showing the partial run) that
decodes the region-0 read + the three VUART auth records for THAT run.