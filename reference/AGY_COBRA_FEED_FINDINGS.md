# Web & Source Research Findings: Cobra / webMAN MOD / `ps2_netemu` Disc Feed

Research notes for Questions 1-6 regarding how Cobra CFW and webMAN MOD feed PS2 ISOs to `ps2_netemu.self` on a non-BC PS3 Slim (CECH-25xx), how physical PS2 discs behave in GameOS vs PS2 mode, how `ps2_softemu` compares, and what survives PS2-mode teardown.

---

## Question 1: How webMAN MOD / Cobra launches a PS2 ISO on a non-BC PS3 Slim and feeds sectors to `ps2_netemu.self`

### Answer
There is **no** runtime LV2 syscall hook, `/dev_bdvd` VFS redirect, or Cobra container proxy feeding sectors to `ps2_netemu.self` while a PS2 game runs, because LV2 and Cobra's LV2 `stage2` payload are unloaded when the PS2 LPAR boots. Instead, the feed works as a **three-stage handoff** using Cobra Syscall 8 setup in GameOS, a one-shot metadata file written at PS2 reboot (`cfg.bin` + `ps2bootparam.dat`), and a **build-time patched `ps2_netemu.self`** in `/dev_flash/ps2emu/` that reads the ISO straight off `/dev_hdd0` via its internal UFS2 driver:

1. **webMAN MOD preparation (`include/mount/mount_cobra.h`, `cobra/cobra.c`, `cobra/syscall8.h`, `cobra/storage_ext.h`, `include/mount/ps2_classic.h`):**
   - **Internal HDD requirement:** If the selected ISO is not already on `/dev_hdd0` (e.g., `/net*` via `mount_net.h`, `.ntfs[PS2ISO]` via `mount_rawiso.h`, or USB), webMAN MOD copies it to `/dev_hdd0/PS2ISO` (`cache_file_to_hdd`) first. Cobra's `SYSCALL8_OPCODE_MOUNT_DISCFILE_PROXY` (`0x6808`) explicitly rejects `EMU_PS2_CD` and `EMU_PS2_DVD` (`return EINVAL`).
   - **PS2 Classics (`.BIN.ENC`) vs raw `.iso`:** For `.BIN.ENC`, webMAN copies the image to `/dev_hdd0/game/PS2U10000/USRDIR/ISO.BIN.ENC` (`PS2_CLASSIC_ISO_PATH`) and `CONFIG` to `.../USRDIR/CONFIG` (`mount_misc.h`), then launches the PS2 Classic placeholder.
   - **Raw `.iso` mount via Syscall 8 (`SC_COBRA_SYSCALL8 = 8`):**
     - Calls `SYSCALL8_OPCODE_USE_PS2NETEMU` (`0x1EE9`, aliased `SYSCALL8_OPCODE_ENABLE_PS2NETEMU` in `ps2_classic.h`). On non-BC slims (`condition_ps2softemu == 1`), `bc_to_net()` returns `-1` because VSH is already permanently patched to `ps2_netemu`.
     - Calls `cobra_mount_ps2_disc_image()` -> `sys_storage_ext_mount_ps2_discfile()` -> **`SYSCALL8_OPCODE_MOUNT_PS2_DISCFILE` (`0x7028`)** with `(filescount = 1, files, trackscount, tracks)`. (Multi-part split PS2 ISOs fail because `mount_ps2_discfile()` requires `filescount == 1`).
     - Calls `cobra_send_fake_disc_insert_event()`: queries **`SYSCALL8_OPCODE_GET_DISC_TYPE` (`0x7020`)** and sends fake storage events (`4, 8, 7, 3`) for `BDVD_DRIVE` (`0x101000000000006ULL`) via **`SYSCALL8_OPCODE_FAKE_STORAGE_EVENT` (`0x7022`)** so XMB sees a virtual `DEVICE_TYPE_PS2_DVD` (`0xFF61`) or `DEVICE_TYPE_PS2_CD` (`0xFF60`) disc.
     - Note: `SYSCALL8_OPCODE_MAP_PATHS` (`0x7964` / `sys_map_path`) is **not** used to feed PS2 ISOs to `ps2_netemu`.

2. **Cobra LV2 `stage2` setup and shutdown handoff (`stage2/storage_ext.c`, `stage2/modulespatch.c`, `stage2/main.c`):**
   - At boot (`storage_ext_init()`), `get_ps2emu_type()` queries LV1 repository node `sys.hw.config` (`PS3_LPAR_ID_PME`) and returns `PS2EMU_SW` when neither EE (`config[6] & 1`) nor GS (`config[0] & 0x20`) is present. `patch_ps2emu_entry(PS2EMU_SW)` sets `condition_ps2softemu = 1`.
   - With `condition_ps2softemu == 1`, `modulespatch.c` patches:
     - `explore_plugin.sprx` (`ps2_nonbw_offset`), `explore_category_game.sprx` (`ps2_nonbw_offset2`), and `game_ext_plugin.sprx` (`ps2_nonbw_offset3`) with `LI(R0, 1)` to unblock PS2 disc icons/launch on non-BC hardware.
     - `vsh.self` (`cex_ps2tonet_patch` -> `ORI(R3, R3, 0x8204)`, `cex_ps2tonet_size_patch` -> `LI(R5, 0x40)`), redirecting VSH's PS2 LPAR shutdown parameter from `0x8202` (`ps2_emu`/`ps2_gxemu`/`ps2_softemu`, `0x4F0`-byte args) to `0x8204` (`ps2_netemu`, `0x40`-byte args).
   - `mount_ps2_discfile()` peeks offset `0x8000` (sector 16) for `"CD001"` and `rootToc.tocSize == 0x800` (at `+0xAA`), or `trackscount > 1` / non-2048 layout, to set `disc_emulation = EMU_PS2_CD` or `EMU_PS2_DVD`, plus `total_emulation = (!disc_being_mounted && real_disctype == 0)`. While still on XMB, LV2 storage hooks (`emu_read_bdvd*`, `emu_storage_read`, `emu_storage_send_device_command`) serve `/dev_bdvd` from the ISO.
   - At game launch, Cobra hooks `sys_sm_shutdown` (`shutdown_patch_offset` -> `MR(R6, R31)` in `stage2/main.c`; `shutdown_copy_params_patched()` in `storage_ext.c`):
     - Seeing `param == 0x8204`, if `argp[12] == 0` (disc-launch path, not NPDRM PS2 Classic) and `disc_emulation == EMU_PS2_CD || EMU_PS2_DVD`, `build_netemu_params()` converts VSH's `0x40`-byte SM args (`ps2_net[8] = 3`, `ps2_net+9 = "--COBRA--"`) and writes `/dev_hdd0/tmp/game/ps2bootparam.dat` (`0x26F4` bytes, `ps2_soft[11] = 3`, `"--COBRA--"` at `+12`, controller entries at `+0x4F4..`, omitting the `0x4F0..0x773` custom VMC block so netemu uses internal VMCs).
     - Writes `/dev_hdd0/tmp/cfg.bin` (`PS2EMU_CONFIG_FILE`, 4096 bytes):
       - Byte `0`: bit 0 = `(disc_emulation == EMU_PS2_CD)`, bit 1 = `(real_disctype == 0)`
       - Bytes `1..0x7FE`: full `/dev_hdd0/...` ISO path string
       - Bytes `0x702..0x706`: ASCII `"mount"`
       - Byte `0x800`: `numtracks` + `ScsiTrackDescriptor[]` when `discfile_cd` is active.
     - Note: `copy_ps2emu_stage2()` only copies `ps2hwemu_stage2.bin` / `ps2gxemu_stage2.bin` to `/dev_hdd0/vm/pm0` for HW/GX; for `PS2EMU_SW`, the payload is already embedded in `/dev_flash/ps2emu/ps2_netemu.self`.

3. **Inside pre-patched `ps2_netemu.self` (`ps2emu_stage2/netemu/main.c`, `ps2emu_stage2/ps2netemu_gen/main.c`):**
   - At CFW build time, `ps2netemu_gen` patches `ps2_netemu.self` (injecting the Cobra payload at `0x3940`) and hooks `open_iso` (`0x135F70`, `0x136FF4`), `fstat_iso_patched` (`0x135FAC`), `read_iso_size` (`0x1360B8`), `open_config` (`0x12E520`), `read_config_size` (`0x12E544`), `decrypt_config` (`0x12E578`), and `cdvd_read_patched` (`cdvd_read_symbol = 0x1377C4`).
   - When `ps2_netemu.self` boots, `open_iso` opens `/tmp/cfg.bin` via `ps2_netemu`'s internal UFS2 reader (whose root `/` is `/dev_hdd0/`), checks `"mount"` at `0x702` (or `"--COBRA--"` in path), clears byte `0x702` in `/tmp/cfg.bin`, and opens `vars->iso_file + 10` (stripping `"/dev_hdd0/"`) directly via `ufs_open()`.
   - `fstat_iso_patched` / `read_iso_size` supply the file size; `open_config` / `read_config_size` / `decrypt_config` read `<iso>.CONFIG` plaintext via `ufs_read()` instead of `decrypt()`.
   - `cdvd_read_patched` synthesizes a 16-byte `LIMG` header (`0x4C494D47`, media flag `1` DVD / `2` CD, sector count, sector size `0x800` or `0x930`) on its first read (`!vars->limg_read`), then satisfies all subsequent sector reads directly from `/dev_hdd0` via `ufs_read(fd, lba, buf, size)` (with `lba -= 0x18` for 2048-byte CD ISOs), bypassing PS2 Classics encryption.

### Sources
- `xXEvilnatXx/Cobra-PS3` (`8.5/4.93/EVILNAT/PEX/SRC/stage2/storage_ext.c`, `modulespatch.c`, `main.c`, `syscall8.h`, `ps2emu_stage2/netemu/main.c`, `ps2emu_stage2/ps2netemu_gen/main.c`) — https://github.com/xXEvilnatXx/Cobra-PS3
- `aldostools/webMAN-MOD` (`include/mount/mount_cobra.h`, `include/mount/mount_misc.h`, `include/mount/mount_net.h`, `include/mount/mount_rawiso.h`, `include/mount/ps2_classic.h`, `include/init/paths.h`, `cobra/cobra.c`, `cobra/syscall8.h`, `cobra/storage_ext.h`) — https://github.com/aldostools/webMAN-MOD
- GitHub Issue #1314: `"Multiple ISO support ?"` (`aldostools/webMAN-MOD`) — https://github.com/aldostools/webMAN-MOD/issues/1314
- PSX-Place (`evilnat-4-89-2-why-ps2-emulation-only-from-hdd.38529`, URL slug: Evilnat 4.89.2 - Why PS2 emulation only from HDD) — https://www.psx-place.com/threads/evilnat-4-89-2-why-ps2-emulation-only-from-hdd.38529/
- PSX-Place (`ps2_netemu.39742`, URL slug: `ps2_netemu`) — https://www.psx-place.com/threads/ps2_netemu.39742/

### Confidence
- **Confirmed by multiple sources** (PROVEN in Evilnat Cobra 8.5/4.93 and webMAN MOD source code, plus corroborating PSX-Place threads).

---

## Question 2: Can `ps2_netemu` read directly from the physical disc (`/dev_bdvd`)? Has anyone booted a physical PS2 disc on a non-BC PS3 through `netemu` or Cobra (not `softemu`)?

### Answer
- **No.** Neither stock `ps2_netemu.self` nor Cobra's patched `ps2_netemu.self` can read directly from the physical optical disc or `/dev_bdvd`.
- **Hard-coded rejection in Cobra itself (`stage2/storage_ext.c`):**
  - In `shutdown_copy_params_patched()`, when `param == 0x8204` (`ps2_netemu`), `disc_emulation == EMU_OFF`, and an inserted physical PS2 disc is active (`DEVICE_TYPE_PS2_CD` or `DEVICE_TYPE_PS2_DVD`), Cobra explicitly aborts with:
    `fatal("Sorry, no optical disc support in ps2_netemu\n");`
  - If `cfg.bin` creation runs while a physical PS2 disc is inserted and no ISO is mounted, `storage_ext.c` deletes `PS2EMU_CONFIG_FILE` (`/dev_hdd0/tmp/cfg.bin`).
  - `patch_ps2emu_entry(PS2EMU_SW)` skips LV1 optical auth patching with the comment: `// No need to do the optical disc auth patch for ps2_netemu since there is no optical disc support`.
- **No public success or partial boot reported:** Across PSX-Place, Reddit (`r/ps3homebrew`, `r/ps3hacks`), GBAtemp, and GitHub, **no one** has publicly reported booting a physical PS2 disc directly through `ps2_netemu` or Cobra on a non-BC PS3 without first copying/caching the disc to `/dev_hdd0`.
- The closest public project for non-BC PS3s, `Calyps0man/PS2-on-NON-BC-PS3s` (`PS2 Disc Cache`), runs as a GameOS VSH plugin that reads the physical PS2 disc via LV2 `sys_storage` (`0x101000000000006ULL`) **to copy the entire disc to `/dev_hdd0/PS2ISO/*.iso`**, and then mounts that HDD ISO via webMAN MOD. Its README states that launching without the HDD ISO mounted *"tries to boot the physical disc directly, which ends in a black screen on consoles without PS2 hardware"*.

### Sources
- `xXEvilnatXx/Cobra-PS3` (`8.5/4.93/EVILNAT/PEX/SRC/stage2/storage_ext.c`) — https://github.com/xXEvilnatXx/Cobra-PS3
- `Calyps0man/PS2-on-NON-BC-PS3s` (`README.md`, `src/plugin.c`, `"PS2 Disc Cache"`) — https://github.com/Calyps0man/PS2-on-NON-BC-PS3s
- PSX-Place (`evilnat-4-89-2-why-ps2-emulation-only-from-hdd.38529`) — https://www.psx-place.com/threads/evilnat-4-89-2-why-ps2-emulation-only-from-hdd.38529/
- PSX-Place (`original-ps2-disc-non-bc-ps3.22935`) — https://www.psx-place.com/threads/original-ps2-disc-non-bc-ps3.22935/
- PSX-Place (`starting-ps2-games-from-disk.43858`) — https://www.psx-place.com/threads/starting-ps2-games-from-disk.43858/
- PSX-Place (`"Suggestions for Enhancing PS2 Emulation on PS3: New Features and Improvements for ps2_netemu.self"`) — https://www.psx-place.com/threads/suggestions-for-enhancing-ps2-emulation-on-ps3-new-features-and-improvements-for-ps2_netemu-self.44272/
- GBAtemp (`differences-between-ps1-and-ps2-emus-and-ps2-config-files-question.549542`) — https://gbatemp.net/threads/differences-between-ps1-and-ps2-emus-and-ps2-config-files-question.549542/
- Reddit `r/ps3homebrew` (`does_anyone_know_what_the_ps2_softemu_ps2`) — https://www.reddit.com/r/ps3homebrew/comments/16954rz/does_anyone_know_what_the_ps2_softemu_ps2/

### Confidence
- **Confirmed by multiple sources** (explicitly corroborated by Cobra source code, `Calyps0man/PS2-on-NON-BC-PS3s`, PSX-Place, GBAtemp, and Reddit).

---

## Question 3: How Cobra makes a PS2 disc readable (`/dev_bdvd`) on a non-BC PS3 in GameOS, and whether the mount persists into PS2 mode

### Answer
1. **Drive-level & LV2 GameOS behavior (original vs burned discs):**
   - **Original pressed PS2 discs:** On PS3 slim optical drives, LV1/drive firmware natively reports an inserted original PS2 disc as `DEVICE_TYPE_PS2_DVD` (`0xFF61`) or `DEVICE_TYPE_PS2_CD` (`0xFF60`) and permits sector reads via LV2 `sys_storage_open(0x101000000000006ULL, ...)` (`syscall 600`) and `sys_storage_read` (`syscall 602`, flag `2`), as directly implemented in `Calyps0man/PS2-on-NON-BC-PS3s/src/plugin.c` with **no LV1 writes**. When `disc_emulation == EMU_OFF`, Cobra's `process_disc_insert()` preserves `effective_disctype = real_disctype` (`0xFF61` / `0xFF60`).
   - **Burned PS2 backups (`CD-R` / `DVD-R`) — deank's Cobra extension (`storage_ext.c`):** If `real_disctype` is `DEVICE_TYPE_CD` (`0x08`) or `DEVICE_TYPE_DVD` (`0x10`), Cobra's `is_psx()` reads sector `0x10` directly via LV1 storage (`lv1_stor_wrapper_open(LV1_BDVD_DEV_ID, ...)` / `lv1_stor_wrapper_read`), checks `"CD001"` + `"PLAYSTATION "` and `SYSTEM.CNF` `"BOOT2"`, and overrides `STORAGE_COMMAND_GET_DEVICE_TYPE` (`0x11`) / storage event insert notifications with `fake_disctype = effective_disctype = DEVICE_TYPE_PS2_CD` or `DEVICE_TYPE_PS2_DVD`.
   - **SCSI region bypass (`process_cmd()` in `storage_ext.c`):** Hooks `storage_send_device_command` and `SYS_STORAGE_ASYNC_SEND_DEVICE_COMMAND`. When `effective_disctype` is `DEVICE_TYPE_PSX_CD`, `DEVICE_TYPE_PS2_CD`, or `DEVICE_TYPE_PS2_DVD`, Cobra intercepts `STORAGE_COMMAND_NATIVE` (`0x01`) + `SCSI_CMD_GET_CONFIGURATION` (`0x46`), zeroes `outdata`, and returns `1` (`// Region bypass on original psx/ps2 disc`).
   - **Secure-module disc auth (`emu_disc_auth` on syscall `864` `SYS_SS_SEC_HW_FRAMEWORK`):** `cobra.c` invokes `sys_ss_disc_auth(0x5004, 0x29)` for non-PS3 disc types (vs `0x5007` for PS3 discs). In `storage_ext.c`, `emu_disc_auth` intercepts `0x5004, 0x29` to retry auth and call `fake_reinsert()` if `could_not_read_disc` was flagged. (By contrast, Cobra's LV1 auth patch in `patch_ps2emu_entry()` — scanning `0x160000..0x300000` for `0x409E00702FBE0001` / `0x38800002409C0014` and poking `LI(R3, 0x29)` — is **only** executed on `PS2EMU_HW` and `PS2EMU_GX`, never `PS2EMU_SW`).
   - **XMB/VSH policy bypass (`modulespatch.c`):** On non-BC slims (`condition_ps2softemu == 1`), Cobra patches `explore_plugin.sprx` (`ps2_nonbw_offset`), `explore_category_game.sprx` (`ps2_nonbw_offset2`), and `game_ext_plugin.sprx` (`ps2_nonbw_offset3`) with `LI(R0, 1)` to stop VSH/XMB from blocking PS2 disc recognition/launch on non-BC models.
2. **Does `/dev_bdvd` persist into PS2 emulator mode?**
   - **No — GameOS only.** `/dev_bdvd` is an LV2 VFS mount (`CELL_FS_IOS:BDVD_DRIVE` / LV2 ISO9660/UDF driver) and Cobra's `storage_ext` hooks live inside LV2. When `ps2_netemu.self` boots, LV2, GameOS, Cobra `stage2`, and `/dev_bdvd` are all torn down before the PS2 LPAR starts.

### Sources
- `xXEvilnatXx/Cobra-PS3` (`8.5/4.93/EVILNAT/PEX/SRC/stage2/storage_ext.c`, `modulespatch.c`, `lv2/include/lv2/storage.h`) — https://github.com/xXEvilnatXx/Cobra-PS3
- `aldostools/webMAN-MOD` (`cobra/cobra.c`, `cobra/storage_ext.h`) — https://github.com/aldostools/webMAN-MOD
- `Calyps0man/PS2-on-NON-BC-PS3s` (`src/plugin.c`) — https://github.com/Calyps0man/PS2-on-NON-BC-PS3s
- Linux `ps3rom` driver (`drivers/scsi/ps3rom.c` — LV1 ATAPI command block interface `lv1_atapi_cmnd_block`) — https://android.googlesource.com/kernel/common/+/refs/tags/android-15-qpr1-beta-3_r0.7/drivers/scsi/ps3rom.c
- PSX-Place (`new-cobra-feature-stage2-bin-by-deank-play-games-media-from-burned-optical-media.12522`) — https://www.psx-place.com/threads/new-cobra-feature-stage2-bin-by-deank-play-games-media-from-burned-optical-media.12522/
- PSX-Place (`cobra-changes-to-add-full-burned-optical-media-support.12494`) — https://www.psx-place.com/threads/cobra-changes-to-add-full-burned-optical-media-support.12494/

### Confidence
- **Confirmed by multiple sources** for Cobra's LV2/VSH hooks, `0xFF61` native GameOS `sys_storage` readability, and non-persistence into PS2 mode (verified in Cobra, webMAN MOD, and `Calyps0man` source code). **Single-source / code-observed** for the specific `sys_ss_disc_auth(0x5004, 0x29)` vs `SCSI_CMD_GET_CONFIGURATION` details.

---

## Question 4: Is there any known way to point `ps2_netemu` at `/dev_bdvd` as its sector source instead of an HDD ISO?

### Answer
**No.** There is no webMAN MOD option, Cobra container/mount mode, `.CONFIG` option, or plugin that points `ps2_netemu` at `/dev_bdvd`:
- **webMAN MOD (`include/mount/mount.h`, `mount_cobra.h`, `ps2_disc.h`, `flags.h`):**
  - `mount.h` explicitly treats `/dev_bdvd` as an unmount trigger rather than a mount source: `if(islike(_path0, "/dev_bdvd")) {do_umount(false); goto finish;}`.
  - `/mount.ps2` and `/mount_ps2` (`#ifdef PS2_DISC`, `/dev_ps2disc`, `[PS2]` tag) are solely for mounting extracted PS2 folder layouts to `/dev_ps2disc` via `sys_map_path` for **PS3 SingStar** disc-swap functionality (requires a physical PS2 disc swap inside GameOS PS3 SingStar, not `ps2_netemu`).
  - All non-HDD PS2 ISOs (`net*`, NTFS `rawseciso`, USB) must be copied to `/dev_hdd0/PS2ISO` (`cache_file_to_hdd`) before `ps2_netemu` can boot them.
- **Cobra (`ps2emu_stage2/netemu/main.c`, `stage2/storage_ext.c`):**
  - `open_iso` in `ps2emu_stage2/netemu/main.c` passes `vars->iso_file + 10` (stripping `"/dev_hdd0/"`) directly to `ufs_open()`. `ps2_netemu`'s internal UFS2 layer only addresses the internal HDD (`dev_hdd0`) and has no `/dev_bdvd` filesystem node or LV2 driver.
  - `SYSCALL8_OPCODE_MOUNT_DISCFILE_PROXY` (`0x6808`) explicitly rejects `EMU_PS2_CD` and `EMU_PS2_DVD`.
- **`.CONFIG` files:** Only configure EE/GS/IOP emulation workarounds and guest memory patches; they have no storage-device redirection capability.
- **VSH plugins:** `Calyps0man/PS2-on-NON-BC-PS3s` automates copying an inserted physical PS2 disc to `/dev_hdd0/PS2ISO/*.iso` and mounting that HDD copy via webMAN MOD; it does not feed `/dev_bdvd` directly to `ps2_netemu`.

### Sources
- `aldostools/webMAN-MOD` (`include/mount/mount.h`, `include/mount/mount_cobra.h`, `include/mount/ps2_disc.h`, `flags.h`) — https://github.com/aldostools/webMAN-MOD
- GitHub Issue #26: `"Singstar load another title (error!)"` (`aldostools/webMAN-MOD`) — https://github.com/aldostools/webMAN-MOD/issues/26
- `xXEvilnatXx/Cobra-PS3` (`8.5/4.93/EVILNAT/PEX/SRC/ps2emu_stage2/netemu/main.c`, `stage2/storage_ext.c`) — https://github.com/xXEvilnatXx/Cobra-PS3
- `Calyps0man/PS2-on-NON-BC-PS3s` — https://github.com/Calyps0man/PS2-on-NON-BC-PS3s
- PSX-Place (`extracted-ps2-discs-singstar-the-easiest-way-to-load-with-webman-mod.12337`) — https://www.psx-place.com/threads/extracted-ps2-discs-singstar-the-easiest-way-to-load-with-webman-mod.12337/
- PSX-Place (`mount-ps2.12124`) — https://www.psx-place.com/threads/mount-ps2.12124/
- PSX-Place (`tut-mounting-ps2-singstar-on-ps3-using-webman-mod-mount_ps2-feature.12368`) — https://www.psx-place.com/threads/tut-mounting-ps2-singstar-on-ps3-using-webman-mod-mount_ps2-feature.12368/page-3

### Confidence
- **Confirmed by multiple sources** (directly verified in webMAN MOD and Cobra source code plus PSX-Place documentation).

---

## Question 5: `ps2_softemu.self` vs `ps2_netemu.self` — what `softemu` does that `netemu` does not, Slim applicability, and any discussion of adding physical-disc reading to `netemu`

### Answer
1. **Correction / nuance on "`ps2_softemu.self` plays physical PS2 discs on slims":**
   - `ps2_softemu.self` was **not** shipped on retail PS3 Slims. It was Sony's early 100% software prototype emulator introduced around FW 1.90 (associated with late non-BC FATs such as CECHG and internal/FSM testing, removed/phased out by ~FW 4.10).
   - Community developers (notably `kozarovv` backporting/modding 4.01 -> 3.55 files, removing blacklists, and testing via custom boot setups in threads with `DeadEnd`) experimented with running `ps2_softemu.self` on non-BC consoles (including CFW tests on Slims per some PSX-Place summaries, though other forum posts state Slims lack native `softemu` support and suffer broken sync/black screens). Across all reports, `ps2_softemu` is considered unviable (~10% compatibility, severe lag from offloading GS work to RSX, controller desync, no proper virtual memory card / `ps2bootparam` integration in modded boots).
   - *(Terminology caveat from Cobra source)*: Cobra's `modulespatch.c` / `storage_ext.c` names its non-BC flag `condition_ps2softemu`, which actually **replaces** `0x8202` (`ps2_softemu` boot path) with `0x8204` (`ps2_netemu`).
2. **What `ps2_softemu` does that `ps2_netemu` does not:**
   - `ps2_softemu.self` was derived from the `ps2_gxemu` codebase and **retained physical CDVD / optical disc-drive I/O and PS2 disc authentication paths** (in `gxemu`/`hwemu` architectures, optical disc reads go through `cdvd_send_atapi_command` / ATAPI SCSI commands via LV1 storage + `ps2_disc_auth`).
   - `ps2_netemu.self` was a clean software rewrite by Sony (distributing work efficiently across Cell SPUs) built strictly for digital PSN **"PS2 Classics"** (`ISO.BIN.ENC` on `/dev_hdd0`). Sony **omitted all physical optical drive (`CDVD` / ATAPI / `/dev_bdvd`) disc-reading and PS2 disc-auth code** from `ps2_netemu.self`, leaving only UFS2 file I/O against `/dev_hdd0`.
3. **Projects or discussions about giving `ps2_netemu` a physical-disc path:**
   - Community wishlist/discussion threads on PSX-Place (such as `"Suggestions for Enhancing PS2 Emulation on PS3: New Features and Improvements for ps2_netemu.self"`, `"Original PS2 Disc on Non BC PS3"`, `"Evilnat 4.89.2 - Why PS2 emulation only from HDD"`) discuss adding physical disc, USB, or virtual DEV9 support to `ps2_netemu`.
   - **No public project or patch has added physical-disc reading to `ps2_netemu.self`.** Forum developers consistently state that patching closed-source `ps2_netemu.self` to add optical disc-drive drivers/authentication is unimplemented and practically unfeasible without extensive reverse engineering of `ps2_netemu` and LV1 storage access. (`kozarovv`'s public `ps2_netemu` work focused instead on multi-disc `DISC.IDX` PKG support, `CONFIG` fixes, fan/temp readouts, and FPS indicators).

### Sources
- PSX-Place (`"Testing old ps2 software emulator"` — thread `.44680`) — https://www.psx-place.com/threads/testing-old-ps2-software-emulator.44680/
- PSX-Place (`ps2_softemu-viability.38388`) — https://www.psx-place.com/threads/ps2_softemu-viability.38388/
- PSX-Place (`how-to-use-ps2_softemu-on-a-jailbroken-ps3.28267`) — https://www.psx-place.com/threads/how-to-use-ps2_softemu-on-a-jailbroken-ps3.28267/
- PSX-Place (`"Suggestions for Enhancing PS2 Emulation on PS3: New Features and Improvements for ps2_netemu.self"`) — https://www.psx-place.com/threads/suggestions-for-enhancing-ps2-emulation-on-ps3-new-features-and-improvements-for-ps2_netemu-self.44272/
- PSX-Place (`"PS3 ps2classic.exe for PS2 multidisc PKGs"`, URL `.47554`) — https://www.psx-place.com/threads/ps2classic-exe-for-ps2-multidisc-pkgs.47554/
- PSX-Place (`"PS1 and PS2 Emulator Mods"`, URL `.45083`) — https://www.psx-place.com/threads/release-ps1-and-ps2-emulator-mods.45083/
- `xXEvilnatXx/Cobra-PS3` (`ps2emu_stage2/gxemu/main.c`, `hwemu/main.c`, `netemu/main.c`) — https://github.com/xXEvilnatXx/Cobra-PS3
- Reddit `r/ps3homebrew` (`does_anyone_know_what_the_ps2_softemu_ps2`) — https://www.reddit.com/r/ps3homebrew/comments/16954rz/does_anyone_know_what_the_ps2_softemu_ps2/

### Confidence
- **Confirmed by multiple sources** regarding `ps2_softemu` lineage from `gxemu`, retention of CDVD optical routines, poor (~10%) compatibility/abandonment, and absence of any public disc-path mod for `ps2_netemu`. **Conflicting / mixed community claims** on whether modded `ps2_softemu` actually runs acceptably or at all on Slim models (`kozarovv`'s test mods vs threads saying Slims cannot run `ps2_softemu`).

---

## Question 6: PS3 PS2-mode teardown — what is torn down, and what stays reachable to the `ps2_netemu` partition

### Answer
1. **What is torn down when `ps2_netemu.self` launches:**
   - Unlike PS1 (`ps1_emu` / `ps1_netemu`) or PSP launchers, PS2 emulators run as **standalone guest OS environments in their own Logical Partition (LPAR)** directly on the **LV1 hypervisor** (`sys_sm_shutdown` reboot parameter `0x8204` for `ps2_netemu`, `0x8202` for `ps2_emu`/`ps2_gxemu`/`ps2_softemu`).
   - **LV2 (`lv2_kernel.self`), GameOS (`vsh.self` / XMB), all VSH plugins (webMAN MOD, FTP/HTTP servers, custom PRX plugins), HEN resident hooks, and Cobra's LV2 `stage2` payload (Syscall 8, `sys_map_path`, `/dev_bdvd` / `storage_ext` hooks) are completely unloaded.**
   - Because LV2 is gone, Cobra has to apply Syscon fan speed policy *before* teardown (`sm_set_fan_policy()` in `storage_ext.c`) or rely on patches compiled inside `ps2_netemu.self` itself (`3141card`'s `hvcall` temperature patch).

2. **What stays reachable / available to the `ps2_netemu` partition:**
   - **LV1 Hypervisor (`hvcall` / `sysmgr`):** Reachable. `ps2_netemu` runs as an LV1 guest LPAR and receives launch handoff via LV1 `sysmgr` (e.g., `flatz` showed LV2/VSH sends an inter-LPAR parameter type 3 with `klicensee` to `sysmgr` in LV1, which configures SS Server #1 / ENCDEC keys). `3141card` also demonstrated patching `ps2_netemu.self` to unlock full `hvcall` support to query CELL/RSX temperatures and dump the top 256 MB of LV1 memory.
   - **Internal HDD (`/dev_hdd0`):** **Reachable.** `ps2_netemu.self` includes its own minimal **UFS2 filesystem driver** (`ufs_open`, `ufs_close`, `ufs_read`, `ufs_write`, `ufs_fstat`) over LV1 storage to read game images, `CONFIG`, `.VME` virtual memory cards, and virtual PS2 HDD `IMAGE.DAT`. (`3141card` LV1 dumper docs note this minimal UFS2 implementation lacks dynamic file allocation/inode creation/resizing, requiring pre-allocated files such as `Others.dxt`).
   - **Network / Ethernet (DEV9):** **Not reachable / not emulated.** The `"net"` in `ps2_netemu` refers to PSN **"PS2 Classics"** (PlayStation Network store), not network play or `ps3netsrv`. `ps2_netemu` has no virtual DEV9 adapter, no Ethernet/Wi-Fi stack for PS2 online games, and cannot stream ISOs over `netiso` / `ps3netsrv`.
   - **Optical Drive (BDVD / ODD):** **Not used / unreachable in stock or Cobra `ps2_netemu`.** Stock `ps2_netemu.self` contains zero optical disc / CDVD / ATAPI driver code. *(Note: Whether LV1's LPAR device resource table grants or blocks `BDVD_DRIVE` `0x101000000000006` access from inside the `0x8204` `ps2_netemu` partition is **not documented** in the public forum/wiki sources found in this search — marked UNKNOWN from public web sources.)*
   - **USB / Peripherals:** USB mass storage (`dev_usb*`) cannot be used for ISOs in `ps2_netemu`, and official PS2 USB peripheral support is stripped down (DualShock 3 controller emulation + limited titles like GunCon 3; general PS2 USB accessories/steering wheels/multitaps are unsupported in stock `ps2_netemu`).

### Sources
- PSX-Place (`ps2_netemu-now-with-full-hvcall-support-lv1-dumper-by-3141card.13912`) — https://www.psx-place.com/threads/ps2_netemu-now-with-full-hvcall-support-lv1-dumper-by-3141card.13912/
- PSX-Place (`tut-dumping-lv1-memory-while-running-ps2-game.16104`) — https://www.psx-place.com/threads/tut-dumping-lv1-memory-while-running-ps2-game.16104/
- PSX-Place (`old-repost-ps2-classics-algorithm-published-by-flatz.37344`) — https://www.psx-place.com/threads/old-repost-ps2-classics-algorithm-published-by-flatz.37344/
- PSX-Place (`is-implementing-virtual-dev9-support-in-ps2-netemu-technically-possible.50738`) — https://www.psx-place.com/threads/is-implementing-virtual-dev9-support-in-ps2-netemu-technically-possible.50738/
- PSX-Place (`evilnat-4-89-2-why-ps2-emulation-only-from-hdd.38529`) — https://www.psx-place.com/threads/evilnat-4-89-2-why-ps2-emulation-only-from-hdd.38529/
- PSX-Place (`ps2_netemu.39742`) — https://www.psx-place.com/threads/ps2_netemu.39742/
- PSX-Place (`ps3-installation-files.23328`) — https://www.psx-place.com/threads/ps3-installation-files.23328/
- `xXEvilnatXx/Cobra-PS3` (`stage2/storage_ext.c`, `ps2emu_stage2/netemu/main.c`) — https://github.com/xXEvilnatXx/Cobra-PS3
- PSDevWiki (`PS2_Emulation` referenced in search results; direct HTTP fetch blocked by Cloudflare 403) — https://www.psdevwiki.com/ps3/PS2_Emulation

### Confidence
- **Confirmed by multiple sources** that LV2/GameOS/Cobra are unloaded, `ps2_netemu` runs in an LV1 LPAR using an internal UFS2 HDD driver, network/DEV9 and USB mass storage are unavailable, and optical drive drivers are absent from `ps2_netemu.self`. **Unknown from public sources** whether LV1's device permissions permit or deny `BDVD_DRIVE` access from within the `0x8204` partition once custom LV1 calls are added.
