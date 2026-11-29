# Probe 7y: auth before optical open (2026-11-29)

**PROVEN (PC):** build and compiled PPC validation passed. **PROVEN (console):**
the installed build did not auto-return within 245 seconds and saved no fresh
snapshot. **INFERRED:** the run hung. **UNKNOWN:** which operation stalled,
whether any auth reply arrived, and whether READ(10) was reached.
Physical TDU boot remains **UNKNOWN / not achieved**.

## Implementation

After the existing cold-start ownership checks obtain the 8192-byte block,
7y sends these requests, in order, before `lv1_open_device`:

| VUART port | Opcode | Parameter |
|---|---|---|
| 10 | `0x5004` | `2` |
| 10 | `0x5004` | `0x29` |
| 10 | `0x5005` | disc type `0x13` |
| 10 | `0x5005` | disc type `0x00` |
| 2 | `0x5005` | disc type `0x13` |

The auth request has byte A zero, caller LAID `0x1020000401000001`, and
retries `0x4b` at request `+0x40`. Reply status is the full u16 at `+0x22`;
flags are the full byte at `+0x38` when present. A `0x38`-byte `0x5004` reply
is complete and has no flags byte. Each safe header is cleared before receiving
the next reply, so an absent suffix is zero. Reply `+0x40..+0x6f` is never
loaded/copied by the CPU or persisted.

The existing first snapshot sector remains OWNSEC1. Its final two words now
hold the READ(10) first eight bytes and full packed command/completion status.
A second sector at file offset 512 carries five 96-byte request records, safe
reply headers only, plus the matching boot identifier and drive-path flags.
The decoder accepts 512-byte historical samples, 1024-byte extended samples,
and the precreated 65536-byte console file.

**PROVEN (PC):** command, request, reply, diagnostic, and device-output targets
are inside the fresh allocation. Device output uses `alloc+[0x400,0xc00)`;
two pages are mapped around that buffer. This replaces 7x's output into
unowned free pool RAM. Lease fields and integrity patterns remain disjoint.
Ownership/IRQ/DMA failures skip dependent commands and retain native returns.
Poll loops are bounded. **UNKNOWN:** liveness inside an individual hypercall
or native UFS operation; these guards cannot make the optical build safe to
launch without A+B or guarantee recovery from a blocked service.

## Offline evidence

- ELF SHA-256: `8843884f7e2f8e31225c2da9f17e992eb1d0d71dd93a386b295edb2783c504a4`.
- SELF SHA-256: `ed5c86a3bba3fb09267e46dbfc978e6777cf1ad7c93d8fa6450596879482bd86`.
- Code occupies `[0x4800,0x7058)`, 10328 bytes; segment headers are unchanged.
- IR bounds and linked assembly store audits passed; SELF decrypt/HMAC
  round trip is exact.
- Final pyghidra run: 206 cases, 637 hook/native calls, 15779409 instructions,
  all 217 compiled store sites observed; JVM closed.
- Modeled cases include short/fragmented replies, full-width status and flags,
  write/read errors, timeout, wrong magic, open/IRQ/DMA failures, and a positive
  PVD read. These are transport models, not console auth/read evidence.
- The decoder passed owned/declined samples and six malformed-field checks.

Earlier validation attempts required harness corrections: modeled time needed
to advance slowly enough for fragmented replies, and shutdown-age tests needed
to set time relative to the mailbox's last timestamp. Rebuilds ensured the final
source fingerprint matched. The final build above matches the validated ELF.

## Console evidence and restoration

Artifacts remain private in `local_only/probe7y_20261129_123324/`,
`local_only/run_7y_console.log`, `local_only/validate_7y_frag4.log`,
`local_only/recover_7y.log`, and `local_only/power_on_7y.log`.

Both PC and console-HDD stock backups were verified before installation.
`tools/install_netemu.ps1` installed only `ps2_netemu.self` and verified its
read-back hash. A+B were signature-checked, patched in live RAM, and read back.
The carrier was the existing Buzz! Schools Quiz ISO, with physical TDU supplied
as the intended optical source. Launching that carrier is not physical TDU boot.

HTTP went offline by 18 seconds. The auto-return run still had HTTP down at
245 seconds, with approximately 68 W draw. Two capture-card frames were dark
and unchanged; there was no clean return. The runner's `finally` attempted
restoration but refused recovery while the console was still drawing power.
Its original receipt correctly records `restored: false`.

Subsequent recovery logs record a 30-second AC cut and servo attempts. The
first recovery exited 3; a later power-button attempt booted the console.
Stock netemu was installed with the proven installer at approximately 12:51.
This was a separate recovery/restoration, not a successful `finally` restore.

**PROVEN (independently rechecked at 12:54 local):**

- HTTP up, XMB present, plug on, approximately 72 W.
- Installed netemu SHA-256:
  `bad3e45c9a81f25726e414b146ea5a112f28216ab4bdd2fd9f5c81b33d04c80a` (stock).
- Both original stock backups still hash correctly, locally and on console HDD.
- A at `0x119334` is stock `7c004838`; B at `0x118ad8` is stock `38600001`.
- The 65536-byte snapshot file is entirely zero, SHA-256
  `de2f256064a0af797747c2b97505dc0b9f3df0de4f489eac731c23ae9ca9cc31`.
  No 7y reply status or sector data can be recovered from it.

The independent receipt is
`local_only/probe7y_20261129_123324/post_recovery_verification.json`.
No additional 7y launch was performed after that verification.

## What this settles

**PROVEN:** the combined 7y experiment failed to deliver a durable result.
It supplies no evidence that pre-open auth succeeds, fails with `0x16`, or
makes sectors readable. Earlier 7w/7x and P16 measurements remain the console evidence
for those status values.

**UNKNOWN:** whether the port-2 control, auth timing, VUART draining, another
service interaction, or the changed DMA mapping caused the failure. The snapshot
is written only on shutdown, so it cannot identify the last completed operation.
The next discriminator should reduce to one port-10 request and preserve a
known-working optical path before varying timing. Do not infer an exact secure
service or key-access limitation from this hung combined run.
