# Probe 7z v5: class-sized request reaches the same rejection

**PROVEN (console, 2026-11-29):** clean XMB return in 76 seconds, fresh intact
snapshot, and stock netemu/A+B restoration verified. No power recovery was
needed. Physical TDU boot is **not achieved**.

The first `0x5004/0x46` request now uses the native class's `0x30`-byte body
and 64-byte frame; the two later `0x5005` requests retain their `0x60`-byte
bodies and 112-byte frames. **PROVEN:** the first write accepted 64 bytes,
but its 56-byte reply has the same unexpected `0x18004` operation,
`0x18000` echo and status-position value 5 as v4. The identity guard stopped
both later requests. Correcting this length did not resolve the rejection.
Only safe reply bytes `0x00..0x3f` were captured.

Polled device setup, DMA mapping and close succeeded again. READ(10)'s first
word remained the prior INQUIRY prefix despite completion status zero; no
ISO9660 PVD was observed. **UNKNOWN:** how many data bytes transferred.

**PROVEN (static PC review):** ss_server3 constructs operation `0x18004` in
`0x80005248` and sends it through `0x80006740`. Its VUART dispatcher
`0x80006878` substitutes the actual endpoint caller identity into the request
metadata before checking the operation's admission through `0x8000cb6c`.
That helper constructs internal operation `0x11001` / service `0x11000`.
The dispatcher produces error 5 when that check returns status zero but its
permission result is false, with the default debug-level setting.
**INFERRED:** this admission result explains the observed reply; trace the
internal check before changing any live code. **UNKNOWN:** its exact rejected
predicate. This remains a broker error, not a validated drive-authentication
status. Private exports: `local_only/ss3_dispatch_review/`.

**PROVEN (PC):** 214 cases, 669 hook/native calls, 16,497,925 instructions,
all 255 compiled store sites exercised, exact SELF round trip and decoder
checks passed. Hypervisor/device/scheduler/UFS behavior remains modeled.

- ELF SHA-256: `5af0700dda85a337092a4ff1c0c7339054e20ae89040df5bda77c16f63775039`.
- SELF SHA-256: `a3099d7d5fd5d12b24a6718847e9397b05ca08f633ad438d965c57af78e01ba9`.
- Snapshot SHA-256: `ae8d675cde98f5300d4909ded18f0f8ad6c08aec6bb82fba90954d2bf409ea21`.
- Code: `0x4800..0x7208`, 10,760 bytes; segment headers unchanged.

Private artifacts: `local_only/probe7z_v5_20261129_193040/`,
`local_only/run_7z_v5_console.log`, and `local_only/validate_7z_v5.log`.
