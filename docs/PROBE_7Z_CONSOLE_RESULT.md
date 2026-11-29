# Probe 7z: clean return, optical prerequisite declined (2026-11-29)

**PROVEN (console):** the diagnostic carrier returned to XMB in 78 seconds,
saved a fresh two-sector diagnostic, and kept its owned-block patterns intact.
The stored low 32 bits of optical open were zero; the full 64-bit return was
not retained. The DMA-ready flag was clear, READ(10) retained
the not-run status `0xffffffffffffffff`, and the request count was zero.
**UNKNOWN:** whether the full-width open comparison, event-port construction,
IRQ connection, DMA allocation, or DMA mapping prevented admission. No handshake request or sector read was
issued, so this run does not settle their behavior or explain the 7y hang.
Physical TDU boot is **not achieved**.

The source uses port 10 only, one read per request, after optical close. It
also corrects the `0x5004` sub-operation field to wire `+0x38`; see
[the parser evidence](PROBE_7Z_WIRE_FORMAT.md). Those requests are gated on
successful open, nonzero event port, successful IRQ connections, nonzero DMA
address, and successful mapping. The original snapshot does not retain the
individual prerequisite results. The next probe must record them while keeping
this control flow unchanged. Its call mask also distinguishes failure of the
full-width open guard (no prerequisite calls) from later declines. Do not infer
successful entry into that block from the truncated open field alone.

**PROVEN (PC):** 206 compiled-PPC cases, 637 hook/native calls, 15,651,005
modeled instructions, all 213 compiled store sites exercised. Store bounds,
ABI/ownership checks, exact SELF decrypt/HMAC round trip, complete and short
reply parsing, and six malformed diagnostic checks passed. Hypervisor, device,
UFS and scheduling behavior remain modeled. Code occupies `0x4800..0x6f78`
(10,104 bytes); segment headers are unchanged.

- ELF SHA-256: `63823c98ae7ceedf667969b8509dd5c5f9e690fe9ecf9886c92dd6eddc3d9875`.
- SELF SHA-256: `d163a67cec5e95b6e80d8a2336a2a59fdb57618f1ead4736419ae942bde986ea`.
- Snapshot SHA-256: `920dad2dd5569d12320ca4df6b801dfb5a06a1b8100a95b1d91a7f58378d0eb2`.

Private evidence: `local_only/probe7z_takeover_20261129_180446/`,
`local_only/run_7z_takeover_console.log`, and `local_only/validate_7z_wirefix.log`.
The carrier was the existing Buzz ISO; its launch is not a physical TDU boot.
HTTP went down during PS2 mode and returned normally. No power recovery was used.

**PROVEN after the run:** the proven installer restored stock netemu and
verified its read-back SHA-256 `bad3e45c9a81f25726e414b146ea5a112f28216ab4bdd2fd9f5c81b33d04c80a`.
Both A+B live RAM sites were found and verified stock. Backups exist on the PC
and console HDD; `receipt.json` records `restored: true`.
