# Phase 1 findings — LV1 disc-auth vs device-assignment (2026-11-30)

Decode of live LV1 4.93 RAM dumps (`local_only/lv1_mem_*.bin`, runtime vaddrs)
via pyghidra. Raw decompilation in `local_only/phase1_lv1_out.txt` (Sony-derived,
stays in local_only). This note keeps structure only.

## What was found

**`FUN_00165a14` (LV1, runtime 0x165a14) = the disc-auth + key-copy function.**
It is the function Cobra's `patch_ps2emu_entry` patches: the `li r3,2` at
`0x165b54` (our patch E site) is the auth-profile argument to
`func_0x00167d50(2)` in its retry loop; Cobra changes `2`→`0x29` for HW/GX, skips
it for netemu. Structure (mirrors ss_server1's `0x5004` helper):

- `lVar2 = func_0x0016d378()` — disc state/mode (values 1, 3, …).
- guards on `param_2`/`param_4` (the request buffer/length).
- `if ((lVar2==3||lVar2==1) && func_0x00167d50(0x5a)) return` — a bypass path.
- `func_0x001819c0(param_2,param_3,param_4)` — the main drive-auth op.
- on success: `func_0x00165e34`, `func_0x00166358`, and (when `param_3>>0x18==3`
  and `lVar2==1`) a retry loop calling `func_0x00167d50(2)` [the patch-E arg].
- `func_0x0016d378` copies **seven 8-byte key regions** (dst `+0x38..+0x68`) —
  the disc-auth keys (same key regions softemu reads at reply `+0x40/+0x50/+0x60`).

So `FUN_00165a14` is where LV1 performs the disc-auth key exchange and hands back
the keys. `0x165cd0` (`li r3,0x1e`) is a sibling sub-op in the same area.

## Why this matters for the plan

- **patch E confirmed moot by design:** `FUN_00165a14` commands the drive and
  copies keys *assuming the partition already has drive access*. The netemu
  `0x8204` partition never reaches it (status 5 upstream), so forcing
  `0x165b54`→`0x29` changes nothing for netemu.
- **The real Phase-1 target is upstream: device assignment** — `ps2_entry`, the
  LV1 function that powers the PS2 LPAR's PCI bus and grants its devices
  (strings `ps2_entry : * power on/off pci bus failed` at LV1 `0x146699`). Its
  string is loaded TOC-relative, so a plain xref scan did not locate the code.

## Next Phase-1 step

Locate `ps2_entry` / the device-grant: resolve the LV1 TOC (r2 base) so
TOC-relative string loads resolve, then find the function that references
`0x146699` and the `0x8202`-vs-`0x8204` (HW/GX vs netemu) branch that powers the
optical PCI bus / adds the optical to the partition's device list. Candidate
approaches: (a) full Ghidra auto-analysis with the correct TOC set so xrefs
resolve; (b) scan the code for `lis/addi` or `ld rX,off(r2)` sequences whose
effective address is `0x146699`; (c) web/structure research (how LV1 assigns
IO/devices per LPAR on PS3, psdevwiki `PS2_Emulation` / `LPAR` / system-manager
build path) to name the device-grant mechanism, then find it in the dump.

GATE unchanged: if the device grant is baked into secure LPAR construction
reachable only via `/dev_flash` / `sysmgr_ss`, STOP (permanent-brick boundary).

## Update 2026-12-02 — ps2_entry code is NOT in the captured LV1 RAM

Ran approach (b) exhaustively against the three live LV1 dumps
(`lv1_mem_100000_300000.bin`, `..300000_700000..`, `..700000_800000..`,
runtime vaddrs; scripts in `scratch/find_ps2_entry*.py`, `live_refs*.py`,
`cprop_hunt.py`). The two format strings are at runtime:

- `0x146669` `"ps2_entry : * power off pci bus failed.\n"`
- `0x146699` `"ps2_entry : * power on pci bus failed.\n"`

**No instruction anywhere in `0x100000–0x800000` materializes either address.**
Checked every addressing mode: absolute `lis/ori|addi`, 8-byte TOC pointer slot
+ `ld rX,disp(r2)` (live `r2`/TOC = `0x351198`), TOC-relative direct
`addis r2/addi`, and a constant-propagation sweep that tracks a base held in any
GPR (`lis/addis/addi/ori/oris/mr/ld(r2)`) across local sequences. Zero hits.
(The native `lv1.elf` is no help here: its layout is relocated at boot — the
same strings sit at native `0x46d3a9`/`0x46d3d9`, a non-uniform shift, and have
no static pointer/ref either.)

INFERRED: the `ps2_entry` function that logs the PCI-bus power on/off result is
not resident in the dumped LV1 window. Its rodata lives at `0x146669`/`0x146699`
(inside the first dump, the same region where the disc-auth fn `FUN_00165a14`
WAS found), but the code referencing it is elsewhere — most likely LV1 RAM
outside `0x100000–0x800000`, or a secure/system-manager module mapped only
transiently during LPAR construction.

Bearing on the GATE: if `ps2_entry` is only mapped during secure LPAR build and
not in persistent, peek/poke-reachable LV1 RAM, the device grant is **not**
live-patchable (reboot-recoverable) and would require `/dev_flash` — the STOP
boundary. Not yet proven; the live-vs-flash question is exactly research item 4.

### Next
1. Map the full LV1 RAM layout: dump below `0x100000` and `0x800000+` and
   re-run `cprop_hunt.py` over the new ranges to see if `ps2_entry` is resident
   anywhere in persistent LV1 RAM (if yes → candidate for a live poke; if no →
   GATE likely hit).
2. Cross-check with public sources (deepseek/opencode research →
   `reference/AGY_LPAR_DEVICE_FINDINGS.md`): how LV1 builds a partition's device
   list, whether the PS2-LPAR optical grant is in persistent LV1 or a secure
   module, and whether an inter-lpar parameter can grant the drive post-build.

## RESOLVED 2026-12-02 — ps2_entry/device-grant located, GATE open

The research (`reference/AGY_LPAR_DEVICE_FINDINGS.md`) + the project's own PROVEN
`sysmgr_ss.elf` analysis (`docs/P0I_LV1_493_ANALYSIS.md` §3.2) localized the
LPAR-construction difference to a single instruction, and a live peek confirmed
it is reachable:

- `ps2_entry` is the System Manager (HV process 9) routine that powers the PS2
  PCI bus via an SC1 service-0x10 packet and logs the two strings. The code
  forms the module's **static** vaddr `0x8003b669`/`0x8003b699` for those
  strings, not the physical `0x146669`/`0x146699` — which is why the earlier
  xref/cprop sweep (searching for the physical address) found nothing.
- The real emulator-type branch is the profile vtable method **`+0xc0`** (PS2 PCI
  bus power-on): `PS2_SW_LPAR` → `0x8001decc` (real impl); `PS2_NE_LPAR` →
  `0x8001dad8` = `38600001 4e800020` (`li r3,1; blr`, no-op stub). Netemu's drive
  bus is never powered — the root of the de-authed drive, status-5 auth, `0x16`
  disc-type and empty reads seen in every prior probe.
- webMAN `peek.lv1` reads LV1 **physical** RAM. The module's `0x8000_0000`-based
  vaddrs are not directly peekable; mapped via the live load base. **Confirmed
  live at XMB 2026-12-02** (all anchors match): code base `0xFB000`, so the NE
  `+0xc0` stub is at **phys `0x118ad8`** and the SW power-on at phys `0x118ecc`;
  `PS2_NE_LPAR` string at phys `0x1462b8`, vtable ptrs at phys `0x791220`.
  (`tools/peek_sysmgr.py`, `scratch/map_sysmgr.py`, `find_code.py`, `peek_live.py`.)

**GATE verdict: OPEN.** The grant is resident `sysmgr_ss` code in LV1 RAM,
live-pokable via `poke.lv1` and reboot-recoverable — not a `/dev_flash` write.
sysmgr_ss is process 9 (resident, not reloaded per launch), so the poke persists
across launches until reboot. Next step is the (non-read-only) experiment: poke
phys `0x118ad8` `38600001` → `480003f4` (`b +0x3f4` tail-jump into the SW
power-on at `0x118ecc`) so `PS2_NE_LPAR +0xc0` powers the bus like `PS2_SW_LPAR`;
verify readback; launch TDU via netemu + the v10 read probe; check region-0 /
READ(10) for `CD001`. RISK (P0I §131): powering the bus with no guest optical IRQ
handler may trip a Southbridge bus error / Syscon power-off — recovery loop ready.
