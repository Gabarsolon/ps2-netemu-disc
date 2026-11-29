# BRIEF 7Z — drive-auth handshake probe for the netemu partition

Compact working brief for the next probe. Everything an agent needs for 7z is
here; the long historical documents are only needed if a specific question below
stays open, and then only that one should be opened (and not quoted at length).

## 1. What we want

The PS3 slim's PS2 emulator (`ps2_netemu.self`) runs as a guest system on the
console's LV1 hypervisor. The modified probe opens the physical Blu-ray drive
and reads metadata, but has not obtained a PS2 sector. The goal is a firmware-route
change so the emulator's guest partition can reach the drive and boot the
owner's own disc (SLES_544.66 "TDU").

This is a device-compatibility change on the owner's own 2009-era console and
their own discs. See `AGENTS.md` §"Scope and authorization".

## 2. Where the work lives

| What | Where |
|---|---|
| Probe source (the code that changes) | `experiments/netemu_firmware_probe1/src/owned.c`, `src/owned.h` |
| Build | `experiments/netemu_firmware_probe1/build.py` |
| Offline validator | `experiments/netemu_firmware_probe1/validate_pc.py` |
| Store-target audit | `experiments/netemu_firmware_probe1/audit.py` |
| Snapshot decoder | `experiments/netemu_firmware_probe1/decode_snapshot.py` |
| Installer (the only way to install) | `tools/install_netemu.ps1` |
| Restore stock | `tools/restore_netemu.ps1` |
| Live LV1 RAM patch tool | `tools/patch_sysmgr_optical.py` |
| Console state / screen / recovery | `tools/ps3_auto.py`, `tools/ps3_power_button.py` |
| Previous console result | `docs/PROBE_7Y_CONSOLE_RESULT.md` |

## 3. Console state right now (re-verified 2026-11-29)

- Console `192.168.0.169`, at the XMB, webMAN HTTP responding.
- Installed `ps2_netemu.self` is **stock** Evilnat 4.93,
  sha256 `bad3e45c9a81f25726e414b146ea5a112f28216ab4bdd2fd9f5c81b33d04c80a`.
- The two live LV1 RAM patch sites are **stock**: A `0x119334` = `7c004838`,
  B `0x118ad8` = `38600001`. (`tools/patch_sysmgr_optical.py --check --start
  0x118000 --end 0x11a000` prints STOCK for both.)
- Nothing is pending. Verify this state before starting; do not reinstall stock
  unnecessarily.

## 4. What is already proven on the box

- The guest partition **can** reach the drive: the optical open succeeds and
  INQUIRY / GET CONFIGURATION / READ CAPACITY all return real device data.
- `READ(10)` completes with a SUCCESS status but **0 bytes of content** — the
  sector buffer keeps its `0xA5` prefill. So the data path exists; the
  content does not arrive.
- The drive's authentication handshake is driven by the console's own service
  layer. The guest sends a VUART request to the sysmgr service; the reply
  carries a status word. With the guest's own request the status comes back
  `0x0016`.
- A GameOS call on the same service with sub-op `0x46` returns `0x5A`, i.e.
  that path does work on this console.
- Service routing (proven statically): `ss_server3` maps function id `0x5005`
  to port `0x51`; `ss_server1` serves it through the op `0x5005` executor
  `0x8001E724` → helper `0x80020638`. Op `0x5004` goes through executor
  `0x8001E760` → helper `0x800207E8`, which switches on the sub-op id
  (`0x1e`, `0x8d`, `0x29`, `4`, `0x46`, `0x52`, `0x2b`, `1..4`); `0x46` is the
  drive-authentication one.

## 5. Message formats

**Request** (0x70 bytes), matching what the console's own software emulator
sends:

| Offset | Size | Value |
|---|---|---|
| +0x00 | u32 | magic `0xFACE` |
| +0x04 | u32 | service `0x5000` |
| +0x08 / +0x0c | u32 | length `0x60` |
| +0x10 | u64 | op (`0x5004` or `0x5005`) |
| +0x18 | u64 | service echo `0x5000` |
| +0x20 / +0x28 | u64 | zero |
| +0x30 | u64 | caller id `0x1020000401000001` |
| +0x38 | u8 | type byte A (0) |
| +0x39 | u8 | disc type (`0x13` = DVD-5, `0x00` = default) |
| +0x40 | u32 | retries `0x4B` |

**Reply**: 0x70 bytes for op `0x5005`, 0x38 bytes for op `0x5004`.

| Offset | Size | Meaning |
|---|---|---|
| +0x22 | u16 | status word |
| +0x38 | u8 | key-valid flags (absent on the 0x38-byte reply) |
| +0x40 / +0x50 / +0x60 | 16 B each | key material |

**The key region (+0x40..+0x6f) must never be read or copied.** Only reply
bytes `0x00..0x3f` may be captured. Success = status 0 and flags != 0.

**PROVEN (static correction, 2026-11-29):** the request table above describes
the structured `0x5005` payload. For `0x5004`, the sub-operation is instead a
big-endian u64 at request `+0x38`, with `+0x40` zero. The inherited 7y/early 7z
code placed it at `+0x40`, so the service consumed zero. This is corrected in
the current source and model; see [PROBE_7Z_WIRE_FORMAT.md](PROBE_7Z_WIRE_FORMAT.md).

## 6. What probe 7y did and what it showed

7y (`src/owned.c`, committed) sends the VUART requests **before** the optical
open, then runs an 8-iteration read loop on port 10, then also writes one
request to port 2. It captures reply bytes `0x00..0x3f` per request into
96-byte records and parses status at +0x22 and flags at +0x38.

Console result: the run **hung** (no return to the XMB within 245 s, no
snapshot written). Three candidate causes, to be separated one at a time:

1. The port-2 request wrote a request frame into the sysmgr port, whose
   protocol differs → service layer wedged.
2. Sending the handshake before the drive was open let the service layer drive
   an unopened device → a wait with no timeout.
3. The 8-iteration read loop consumed the reply belonging to the emulator's own
   request on the same port-10 ring, so the emulator waited forever.

Probes 7w/7x were clean and returned to the XMB: they sent their VUART
requests **after** the optical work, had no read loop, and never used port 2.

## 7. Probe 7z — the change to make

Start from the committed optical sequence (the `native_repo_enum` → open →
event port → DMA map → ATAPI → close block in `owned_startup`) and change only
the ordering and the request set:

1. **No port-2 request.** Keep every request on port 10.
2. **No read loop.** One write, one bounded read per request.
3. **Move the VUART requests after the optical sequence**, in the 7w/7x order.
4. **Add sub-op `0x46`** (the one the GameOS control proved works) to the
   request set: port 10 → `0x5004/0x46`, `0x5005/0x13`, `0x5005/0x00`.
5. Keep the 7y reply capture: reply bytes `0x00..0x3f` only, status at +0x22,
   flags at +0x38, one 96-byte record per request, second 512-byte snapshot
   sector at file offset 512.

Everything else stays: the build stays fail-open, every store stays inside the
audited owned 8192-byte block, the snapshot pipeline is unchanged.

## 8. Loop to run, in this order

1. `python -I experiments/netemu_firmware_probe1/build.py` — rebuild after
   **any** source edit (a stale build produced a false validator FAIL once).
2. `python -I experiments/netemu_firmware_probe1/validate_pc.py --allow-jvm`
   — must be PASS with every compiled store site observed. Case/store counts
   and instruction totals come from the receipt for the current ELF.
3. Confirm both store-audit receipts produced by `build.py` passed. The
   `audit.py` module has no command-line entry point; running it alone does
   not audit a build.
4. Install: `powershell -NoProfile -ExecutionPolicy Bypass -File
   tools/install_netemu.ps1 -File <built>.self` (it backs up to the PC and to
   the console disk, uploads, reads back and hash-compares).
5. Apply the live LV1 RAM patches:
   `python -I tools/patch_sysmgr_optical.py --apply --start 0x118000 --end
   0x11a000` — it peek-verifies stock first and refuses anything unexpected.
6. Launch the diagnostic carrier (the Buzz! ISO) and watch for a clean return
   to the XMB (`tools/ps3_auto.py`). A probe that opens the drive is **not**
   fail-open: if it does not come back, run `tools/ps3_auto.py recover`.
7. Fetch and decode the snapshot:
   `python -I experiments/netemu_firmware_probe1/decode_snapshot.py`.
8. **Restore the stock netemu and verify the hash** before any further PS2
   launch (`tools/restore_netemu.ps1`). The live LV1 patches disappear on
   reboot; the netemu file does not.
9. Update `docs/progress.json` and the README progress block
   (`python -I tools/update_progress.py --note "..."`), then commit locally.
   Do not push.

If 7z is clean, vary one thing at a time (handshake before open only; port 2
only; `0x5004/0x46` only) and keep the console healthy between runs.

## 9. Environment

- Python 3.12; LLVM at `C:\Program Files\LLVM\bin`; Ghidra 12.1.3 at
  `C:\ghidra_12.1.3_PUBLIC`; pyghidra (`HeadlessPyGhidraLauncher`), JVM
  `-Xmx3G`, one job at a time.
- `codex exec` on this machine needs
  `--dangerously-bypass-approvals-and-sandbox` (the `workspace-write` sandbox
  fails with `CreateProcessAsUserW failed: 5`).
- Console liveness: webMAN **HTTP** plus the Tapo plug wattage. HTTP down
  while a PS2 title runs is normal; FTP gives false negatives.
- Many source files are CRLF: read bytes, preserve the line endings when
  editing.
