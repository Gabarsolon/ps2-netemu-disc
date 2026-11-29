# Probe 7z v2: IRQ connection declines with duplicate entry (2026-11-29)

**PROVEN (console):** clean XMB return in 73 seconds, a fresh snapshot with
intact owned-block patterns, and these prerequisite results:

| Step | Measured result |
|---|---|
| Full-width optical-open guard | Entered successfully |
| Construct event port | `0x26` |
| Connect device event to port | `0` |
| Connect guest IRQ 9 to port | Raw `0x1fffffff9`; signed low word `-7` |
| DMA allocation / mapping | Not called |
| Optical close | `0` |
| READ(10) / VUART requests | Not called |

The call mask is `0x27`: event construction, device-event connection,
IRQ-plug connection, and close ran. The nonzero IRQ result is the exact guard
that stopped this run. This is not evidence of a DMA failure or an auth result.

**PROVEN (primary-source interpretation):** Linux's PS3 LV1 declarations name
status `-7` `LV1_DUPLICATE_ENTRY`. Hypercall 28 is the two-input
`connect_irq_plug`; the separate five-input `connect_irq_plug_ext` is call 12.
See [Linux PS3 result codes](https://raw.githubusercontent.com/torvalds/linux/master/arch/powerpc/include/asm/ps3.h)
and [LV1 call declarations](https://raw.githubusercontent.com/torvalds/linux/master/arch/powerpc/include/asm/lv1call.h).
**INFERRED:** this is a conflicting existing IRQ mapping. Its exact owner and
whether the duplicate check concerns plug or outlet remain to be established;
do not disconnect or replace an existing mapping.

The probe itself already polls command completion with call 254. The next
candidate is to retain the successfully constructed device-event port and
polling, while omitting the attempted claim of guest IRQ 9. **UNKNOWN:** whether
that route completes optical commands and authentication on the console.
Review the native IRQ allocation and LV1 status-query paths before changing it.

**PROVEN (PC):** 207 cases, 641 hook/native calls, 15,758,091 instructions,
all 232 compiled store sites exercised, both store audits and exact SELF
round trip passed. Device, hypervisor and UFS behavior remain modeled.
Code occupies `0x4800..0x70a8` (10,408 bytes), without a segment extension.

- ELF SHA-256: `96063f898b1ade1f6394001ba4b0c0da65ec63ac4d19358671457783576fd3a9`.
- SELF SHA-256: `62aedc5d74ec2b16063fdb07389b037c190ab1cfb029ee2c508ee2f3a1464f4d`.
- Snapshot SHA-256: `e28f836b9cddc90db7e42c67c9a53e9b5f53539305854d8a96242840856ed5cd`.

Private evidence: `local_only/probe7z_v2_20261129_182122/`,
`local_only/run_7z_v2_console.log`, and `local_only/validate_7z_v2.log`.

**PROVEN after the run:** stock netemu was restored through the installer and
read-back hash verified `bad3e45c9a81f25726e414b146ea5a112f28216ab4bdd2fd9f5c81b33d04c80a`.
Both A+B RAM words were verified stock. No power recovery was needed.
Physical TDU boot is **not achieved**.
