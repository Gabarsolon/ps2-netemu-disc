# ps2-netemu-disc

Goal: play a PS2 disc straight from the PS3 slim's disc drive through the CFW `ps2_netemu.self`, with no copy to the HDD.

**Status: research and diagnostic builds on the real console.** The patched netemu can already open the optical drive, map DMA and run ATAPI commands (it reads the real disc size) from inside the PS2 partition. It cannot read sector data yet. Nothing playable exists. Every result is written up in `docs/` (labels PROVEN / INFERRED / CLAIMED / UNKNOWN).

Built on what the [Buzz! Bridge](https://github.com/Gabarsolon/buzz-bridge) project learned about patching `ps2_netemu.self`.

<!-- progress:start -->
## Progress

![Project progress 48%](docs/progress.svg)

**Overall: about 48%** (effort-weighted estimate; the real risk is not evenly spread).

| Stage | Weight | Done |
|---|---:|---|
| Patch / install / test pipeline and durable HDD log | 10% | `██████████` 100% |
| Netemu partition talks to the drive (open, DMA map, ATAPI commands) | 20% | `██████████` 100% |
| Level 1: read sector 16 (ISO9660 signature) | 10% | `█████████░` 88.0% |
| Disc authentication (likely required for any data read) | 15% | `██████░░░░` 62.0% |
| Level 2: emulator disc layer reads from the drive (boot) | 25% | `░░░░░░░░░░` 0% |
| Level 3: playable (read-ahead, CD/DVD, dual layer) | 10% | `░░░░░░░░░░` 0% |
| Level 4: usable (app, stub ISO, configs, no-disc messages) | 10% | `░░░░░░░░░░` 0% |

_Last update: 2026-12-02. Lever staged + live-validated: the 4 bd-setup/power stub pokes (0x118ad8/ae0/ae8/af0) read EXACTLY the offline-predicted stock words on the live console; pokes apply+revert cleanly. BLOCKER (not the pokes): the region-0 read probe writes no snapshot to HDD in the current console state - all runs gave an all-zero log. Ruled out by dedicated runs: the pokes (no-poke control fails identically), PS-tap timing (+7/+17/+27s; boot-&gt;offline 18s, 48s PS2 window), A+B/ss_server1 patches (were STOCK after the recovery reboot; re-applied, flush still dead), and the proven run_test.py (same). Last fresh snap was 17:55 today, before the hard-freeze + servo reboot. Untested causes touch owner/agy state: the carrier .CONFIG is disabled (.agy-off) and the inserted physical disc (SCES_549.41) may interfere with carrier boot. Console left clean (stock bad3e45c, all pokes/patches stock, XMB up). Next: restore the flush (re-enable carrier .CONFIG / resolve disc), reproduce the placeholder baseline, then apply the 4 pokes + read region-0._
<!-- progress:end -->

The progress block above is generated: edit `docs/progress.json` (or run `python -I tools/update_progress.py --note "..." --set "Level 1=50"`) after every iteration, then commit and push.

## Read in this order

1. `AGENTS.md`: rules and workflow (also for any AI helper)
2. `docs/NETEMU_KNOWLEDGE.md`: what we know about the emulator file
3. `docs/GOAL_AND_PLAN.md`: phases and fallback routes
4. `docs/OPEN_QUESTIONS.md`: what must be settled first
5. `docs/TOOLING_AND_WORKFLOW.md`: how to analyze, build, validate, test
6. `docs/NEW_CHAT_PROMPT.md`: starter prompt for a fresh chat

## Layout

- `experiments/`: all netemu build variants, keeping their original names
  (`netemu`, `netemu_p16`, `netemu_disc`, and earlier diagnostics).
- `reference/`: working Buzz! netemu build, test and installer sources (templates)
- `tools/`: `install_netemu.ps1`, `restore_netemu.ps1` (any build, hash-verified, backups)
- `local_only/`: stock/modified SELFs, ELFs, logs (gitignored; Sony-derived files never go in git)

On 2026-11-22 the 27 root netemu directories moved under `experiments/`.
Historical commands in older notes need that prefix, for example
`python experiments/netemu_p16/build.py`. Build and validation scripts were
updated for the new location. No experiment contents were discarded.

## Direct-disc reader checks

Run `python -I experiments/netemu_disc/test_read_bounds.py` on Windows with
LLVM installed. This compiles the existing `s1_read` and `fast_memcpy` C
functions with a synthetic sector provider, without compiling the drive
initialization or authentication code.

**PROVEN (PC, 2026-11-29):** 12 tests pass. Oversized requests clamp to the
remaining media without integer overflow. Counts that cannot fit the signed
return value, wrapping destination ranges, and sector addresses beyond
READ(10) are rejected before I/O. A failed first transfer returns an error;
later failures preserve the partial byte count. Unaligned reads, 32-sector
batches, EOF, and delegation to native reads are covered with buffer fences.
The private receipt is `local_only/disc_read_validation/read_bounds.json`.

**PROVEN (console, read-only check at 20:53 UTC):** webMAN returned HTTP 200
and the installed netemu hash matched stock. The private receipt is
`local_only/disc_read_validation/console_readonly_20261129.json`.
**UNKNOWN:** physical sector delivery and TDU boot. This reader change has
not been built into a SELF, validated as PPC code, or installed; earlier
compiled-backend receipts describe earlier builds.

## Current work and console power

Resume the physical-disc investigation with the owner's inserted TDU disc
(`SLES_544.66`, PAL). Boot from the physical drive remains **UNKNOWN**.
The prior Buzz ISO is a diagnostic carrier/control, not evidence of disc boot.
Read the P16/P17 evidence before accepting P18's stronger authentication claims.

The Bluetooth backend, smart-plug tests, PowerOnReset change, hardware wake
options, and research corrections are recorded in
[PS3_BLUETOOTH_WAKE.md](docs/PS3_BLUETOOTH_WAKE.md).
A controller-free Buzz carrier returned cleanly to XMB in one test; see
[AUTOMATIC_RETURN_CONTROL.md](docs/AUTOMATIC_RETURN_CONTROL.md). This
does not establish physical-disc boot or recovery from a hung worker.
A subsequent control retrieved a fresh HDD snapshot and returned cleanly; see
[AUTOMATIC_SNAPSHOT_CONTROL.md](docs/AUTOMATIC_SNAPSHOT_CONTROL.md).
Normal-standby Bluetooth wake works; abrupt-cut wake does not work in the
tested state. The saved PowerOnReset flag remains 1, without demonstrated
automatic startup. A confirmed hard freeze may be recovered by one smart-plug
power cycle; the owner then presses the PS3's physical power button.

Own console, own discs, CFW only. No game data or firmware files are included.
