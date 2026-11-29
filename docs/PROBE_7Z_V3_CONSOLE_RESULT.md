# Probe 7z v3: polled commands work, immediate VUART reads are empty

**PROVEN (console, 2026-11-29):** the probe returned to XMB in 73 seconds,
saved a fresh intact snapshot, and restored stock netemu with verified hash.
Both A+B RAM words were verified stock. No power recovery was needed.
Physical TDU boot is **not achieved**.

The probe omitted call 28, leaving existing guest IRQ mappings intact. The
device-event port was `0x26`, connection returned zero, DMA allocation returned
`0xc0000000`, and mapping and close returned zero. Call mask `0x3b` confirms
these operations and the absence of a guest-IRQ claim. **PROVEN:** polled
completion supports this INQUIRY/READ(10) sequence without claiming IRQ 9.

READ(10) reported completion status zero, but its first eight buffer bytes
remained the INQUIRY prefix `0x058000339b000000`. The PVD signature was absent.
**UNKNOWN:** the reason sector data did not arrive. Unchanged first bytes do
not independently measure the total transferred byte count.

After close, all three port-10 writes (`0x5004/0x46`, `0x5005/0x13`,
`0x5005/0x00`) returned status zero and length 112. Each immediate read returned
status zero and length zero. No service status or flags can be inferred from
those empty reads. **INFERRED:** receiving before the asynchronous reply is
ready is a credible explanation. **UNKNOWN:** whether bounded delayed reads
will receive a reply or whether framing/routing still needs correction.

The next discriminator is bounded reply polling after close, with only one
outstanding request. Stop the request sequence on a transport error, incomplete
reply, or mismatched reply identity. Preserve the proven polled optical path and
the prohibition on CPU reads/copies of reply `+0x40..+0x6f`.

**PROVEN (PC):** final suite 208 cases, 645 hook/native calls, 15,859,650
instructions, all 241 compiled store sites exercised; both audits and exact
SELF round trip pass. An earlier 207-case attempt failed the final coverage
check for three stores in the absent-repository branch. An explicit absent
device test was added; the complete suite then passed before installation.
The console binary was unchanged by that test addition. Device, hypervisor,
scheduling and UFS behavior remain modeled in the PC tests.

- ELF SHA-256: `17d1bb048c69e57c980bafa12a4e093c210375512b64f21926778da50dc0c4e6`.
- SELF SHA-256: `00cbe227668a9c667ff9c30df7eb38c66acbf69631127743b311f6102dfef894`.
- Snapshot SHA-256: `c40a745f5df5152b112c7b2d268f0789b83c3151f99eafa64a988f5c67b190d6`.
- Code: `0x4800..0x70e8`, 10,472 bytes, unchanged segment headers.

Private artifacts: `local_only/probe7z_v3_20261129_185311/`,
`local_only/run_7z_v3_console.log`, `local_only/validate_7z_v3_complete.log`,
and `local_only/validate_7z_v3_coverage_gap.json`.
