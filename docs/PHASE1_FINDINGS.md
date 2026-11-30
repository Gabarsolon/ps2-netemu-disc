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
