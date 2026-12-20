# ss_server1 is LV1-resident PPC code, poke.lv1-reachable (BREAKTHROUGH 2026-12-20)

The long-standing assumption that the PS2-disc drive-auth (`ss_server1`) is an
isolated SPU module unreachable from PPC was **WRONG**. ss_server1 runs as resident
PPC code in LV1 RAM and is directly peek.lv1/poke.lv1-addressable.

## Proof

- `ss_server1.elf` (`local_only/analysis/p0i/modules/ss_server1.elf`, PPC64 BE,
  "Cell LV2" ELF) code at vaddr `0x8001e760` (the 0x5004 executor) was found
  **byte-exact** in `local_only/lv1_mem_700000_800000.bin`.
- Verified **LIVE** via `peek.lv1?712760` = `F821FF717C0802A6FBE100887C7F1B78`,
  matching the ELF bytes at `0x8001e760` exactly.
- Module load base (ELF vaddr `0x80000000`) = **LV1 phys `0x6f4000`**.
- **Mapping: `phys = vaddr - 0x80000000 + 0x6f4000`.** Checks:
  `0x8001e760 -> 0x712760` (live-matched), `0x800207e8 -> 0x7147e8` (matched).

## Structure found so far

- `0x8001e760` (phys 0x712760) `.opd FUN_8001e760` = the 0x5004 **executor/router**:
  routes on request `+0x38` (sub-op): `0x5a -> FUN_80020bc8` (status-read), else
  `-> FUN_800207e8` (drive handler). Stores handler result to request `+0x18`.
  **No caller gate here.**
- Dispatch table (opcode/id -> handler OPD pointer, plain 8-byte array, no
  per-entry permission field) at vaddr `0x80058720+`; the `0x5004` slot is
  `0x80058760 = 0xc00074d0` (-> executor OPD).

## The gate (next to pin)

Console fact (v13c + ss_server1 decomp): the SAME `0x5004` request returns `0x5A`
(success) for the **GameOS/main-OS partition** but a reject reply (`+0x10=0x18004`,
status@`+0x22`=`0x0005`) for the **emulator (netemu) partition** — a caller-partition
gate that fires BEFORE the executor (even sub-op `0x5A`, which opens no drive, gets
status 5). The gate is in the dispatcher that indexes the table at `0x80058720`, OR in
an upstream SS-manager router. Pin which:
1. Find the dispatcher (function that reads the SS message, checks the caller
   partition/auth-id, indexes table `0x80058720`, builds the reply + status). Refs to
   the table base are computed (base+index*8), so find it by decompiling the SS
   request loop, not a static xref.
2. If the caller check is in ss_server1 (pokeable), NOP/patch it so the emulator
   partition is accepted (or forced to the GameOS path) -> live poke.lv1 at
   `phys = gate_vaddr - 0x80000000 + 0x6f4000`, then launch the netemu probe and check
   READ(10) for CD001.
3. If the gate is upstream (SS manager / HV), find that module's LV1 residence the
   same way (sig-search the lv1_mem_*.bin dumps) and patch there.

CAVEAT: even if the caller gate is passed, the `0x46` handler then runs the real
drive-interface sequence (`FUN_8001ee28`/`FUN_8001f0e4`); it must also succeed. But
the gate is the first, now-pokeable, blocker — this reopens the auth attack.

## Tools
`scratch/gh_ss1.py` (decompile a function + callers), `scratch/gh_ss1_xref.py`,
`scratch/gh_ss1_disp.py`. Base-search: sig from ELF offset of a vaddr, grep the
`lv1_mem_*.bin` dumps.
