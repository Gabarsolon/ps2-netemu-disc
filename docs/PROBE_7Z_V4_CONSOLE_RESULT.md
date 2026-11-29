# Probe 7z v4: bounded receive obtains an unexpected reply

**PROVEN (console, 2026-11-29):** clean XMB return in 76 seconds, fresh intact
snapshot, and stock netemu/A+B restoration verified. No power recovery was
needed. Physical TDU boot is **not achieved**.

The proven polled optical path remained unchanged: private event port `0x26`,
successful device-event connection, DMA address `0xc0000000`, successful mapping
and close, and call mask `0x3b`. READ(10)'s first word remained the INQUIRY
prefix despite completion status zero; no PVD was observed.

After close, the `0x5004/0x46` write returned status zero and count 112. The
bounded receiver accumulated 56 bytes. Unlike the expected `0x5004` response,
the reply header contained operation `0x18004`, echo `0x18000`, a value of 5
at the recorded status position, and word `0x80008688` at header `+0x24`.
**UNKNOWN:** the meaning of that value in this unexpected reply. It is not a
validated drive-authentication status. **INFERRED:** this is an error envelope
that warrants tracing the request framing and dispatcher.

**PROVEN:** the identity guard stopped the sequence after this first request;
neither `0x5005` request was sent. Only safe reply bytes `0x00..0x3f` were
captured. The snapshot does not retain how many read attempts were needed or
the exact receive latency.

**PROVEN (static PC review):** the `0x5004` request-size method `0x8001c66c`
returns common size `0x28` plus 8 (`0x30` body bytes). The `0x5005` size method
`0x8001e4bc` returns common size plus `0x38` (`0x60` body bytes). The current
probe sends the `0x60` body/112-byte frame for both. **UNKNOWN:** whether that
size mismatch explains this error; trace the envelope length fields before
correcting the sender. Private review: `local_only/review_7z_error_reply.log`.

**PROVEN (PC):** 213 cases, 665 hook/native calls, 16,393,683 instructions,
all 255 store sites exercised. Delayed/fragmented replies, partial timeout,
oversized counts, prefix failures, bounded stores, ABI, and exact SELF round
trip passed. Hypervisor/device/scheduler/UFS behavior remains modeled.

- ELF SHA-256: `0e641801dc0bea97cfd5deb4916ffdae8ccb17e80c76afcd42bcd369a0585e51`.
- SELF SHA-256: `d125efa1f7ee882984e8dc2f2e56f1a7f1dae5c893f87755e8ab2bf1ef2cab11`.
- Snapshot SHA-256: `4dcef9622ea3ef6de24d06018e384515f77f56fb858ebcee543d6e207e525615`.
- Code: `0x4800..0x71e8`, 10,728 bytes; segment headers unchanged.

Private artifacts: `local_only/probe7z_v4_20261129_191056/`,
`local_only/run_7z_v4_console.log`, and `local_only/validate_7z_v4.log`.
