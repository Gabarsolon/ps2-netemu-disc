# LV1 LPAR device assignment — public-source findings

Scope: what the **public** record says about (1) how LV1 gives IO devices/buses to
a guest LPAR, (2) what differs between reboot parameters `0x8202` and `0x8204`,
(3) what `ps2_entry` is, (4) whether the grant is live-RAM-patchable or reflash-only,
(5) the inter-lpar parameter channel, (6) any public example of optical-in-netemu.

Confidence tags: **confirmed** = exact quote fetched here, with URL.
**single-claim** = one source only (typically graf_chokolo via psdevwiki).
**speculation** = my reading, no source states it.
Project-internal evidence (4.93 `lv1.elf` / `sysmgr_ss.elf` analysis) is *not*
re-derived here; it lives in `docs/P0I_LV1_493_ANALYSIS.md`, `docs/PHASE1_FINDINGS.md`.

Access note: `psdevwiki.com` blocks direct fetch (Cloudflare). All wiki quotes below
were read from `https://web.archive.org/web/2023id_/<page>` snapshots.

---

## 1. How LV1 assigns IO devices/buses to a guest LPAR

**Answer.** LV1 does not hand the guest a "device list". It (a) publishes a
**per-LPAR key/value repository** describing the buses/devices/regions that exist,
and (b) keeps **in-RAM device objects that record which LPAR opened each device**.
The *list* is built by the guest itself, by reading the repository; access is
granted/refused at `open_device` and again per region at every storage access.

**Per-LPAR repository — confirmed** (psdevwiki *Hypervisor Reverse Engineering*,
§Repository, §RepositoryNode):

- "Each LPAR has it's own node repository"
- "offset 0x40 - 1st field name (8 bytes)" … "offset 0x58 - 4th field name (8 bytes)",
  "offset 0x68 - 1st field value (8 bytes)", "offset 0x70 - 2nd field value (8 bytes)"
  — the exact 4-name / 2-value shape of hypercall 91.

**Buses and device ownership — confirmed** (same page, §Buses, §SB bus device,
§Storage bus subsystem):

- "SB bus — type - 4, index - 1, num_devices - 4"
- "Storage bus — type - 5, index - 4, num_devices - 4"
- "offset 0xEE8 - table of pointers to storage device objects (7 * 8 bytes, max 7 devices)"
- "offset 0x6C - device opened flag (1 byte, 0 - not opened, 1 - already opened)"
- "offset 0x70 - id of LPAR that opened this device"

**The hypercalls — confirmed** (psdevwiki *HV_Syscalls*):

| # | name | in/out |
|---|---|---|
| 90 | `lv1_create_repository_node` | 6 / 0 |
| 91 | `lv1_get_repository_node_value` | 5 / 2 |
| 92 | `lv1_modify_repository_node_value` | 6 / 0 |
| 93 | `lv1_remove_repository_node` | 4 / 0 |
| 170 | `lv1_open_device` | 3 / 0 |
| 245 | `lv1_storage_read` | 6 / 1 |
| 248 | `lv1_storage_send_device_command` | 6 / 1 |
| 250-253 | storage region create / delete / set_acl / get_acl | |

**Open is exclusive and repository-driven — confirmed** (psdevwiki
*HV_Syscall_Reference*, §lv1_open_device):

- `result = lv1_open_device( /*IN*/ bus_id, dev_id, 0 );`
- "Valid values for bus_id and dev_id can be obtained from the repository (see
  lv1_get_repository_node_value)."
- returns "LV1_BUSY (-9) - device already open", "LV1_NO_ENTRY (-6) - invalid dev_id",
  "LV1_ILLEGAL_PARAMETER_VALUE (-17) - invalid bus_id"
- "Once open, functions such as lv1_map_device_mmio_region and
  lv1_allocate_device_dma_region can be used to map the device into memory."

**Where the device list is actually built — confirmed**, FreeBSD's PS3 port (same
shape as the Linux `repository.c`): the guest walks `bus.<i>.{type,id,num_dev}` then
`bus.<i>.dev.<j>.{type,id,blk_size,n_blocks,n_regs}` then
`bus.<i>.dev.<j>.region.<k>.{id,start,size}`, and opens each with
`lv1_open_device(bus, dev, 0)`:

```c
/* sys/powerpc/ps3/ps3bus.c:345-385 */
for (bus_index = 0; bus_index < 5; bus_index++) {
    ... lv1_get_repository_node_value(PS3_LPAR_ID_PME, "bus"|bus_index, "type", ...)
    ... "id" ... "num_dev" ...
    for (dev_index = 0; dev_index < devs; dev_index++) {
        ... "dev"|dev_index, "type" ... "id" ...
            lv1_open_device(bus, dev, 0);
```
```c
/* sys/boot/powerpc/ps3/ps3repo.c:56-116 */
int ps3repo_read_bus_type(unsigned int bus_index, uint64_t *bus_type)
{ err = lv1_get_repository_node_value(PS3_LPAR_ID_PME, make_n1("bus", bus_index),
      make_n("type", 0), 0, 0, &v1, &v2); *bus_type = v1; }
/* ... read_bus_num_dev, read_bus_dev_type, read_bus_dev_id,
      read_bus_dev_blk_size, read_bus_dev_nblocks, read_bus_dev_nregs,
      read_bus_dev_reg_id/start/size */
```
<https://web.mit.edu/freebsd/head/sys/powerpc/ps3/ps3bus.c>
<https://web.mit.edu/freebsd/head/sys/boot/powerpc/ps3/ps3repo.c>

**Storage ACLs are separate and checked per access — confirmed** (psdevwiki
*Hypervisor Reverse Engineering*, §Region ACL, §Region Access Protection):
"Each region has ACL table", "HV checks region ACLs before allowing access to the
region", ACL entry = "offset 0x0 - LPAR AUTH ID (8 bytes)", "offset 0x8 - access
rights (8 bytes)", "offset 0x10 - entry valid flag".

**The optical is a normal storage device in the repository — confirmed**
(psdevwiki *Repository_Nodes*, 3.15 Linux dump): bus 4 dev 0 carries
`blk_size 0x800`, `n_blocks 0x7fffffff`, `region 0 size 0x7fffffff` (2048-byte
sectors = optical), while dev 2 is the HDD. The dump also contains a node
`sys.lv1.iso_enbl` with value `2`.

**Confidence.** Repository mechanics, hypercall numbers, node names, guest-side
enumeration, per-device opener id, region ACLs: **confirmed**. "LV1 also refuses
some devices to non-PME LPARs" (Linux `device-init.c`: "Some devices are not
accessible from the Other OS lpar."): **single-claim** (source comment).

---

## 2. What differs between `0x8202` and `0x8204`

**Answer.** They are **System Manager reboot ops that load a different LPAR**, and
they carry a caller-supplied `lpar_parameter` blob. Nothing in the parameter itself
grants the optical; the difference is *which* system manager/LPAR image runs and
what that LPAR does with the drive.

**Confirmed** (psdevwiki *LV2 Functions and Syscalls*, syscall 379):

```
int sys_sm_shutdown(uint16_t op, const void * lpar_parameter, uint64_t parameter_size )
0x8201 = load lpar id 1
0x8202 = load lpar id 2
0x8204 = load lpar id 3 (PS2_NETEMU)
HV System Manager access - ServiceID 1 (REQUEST)+ 10 (DELIVER INTER LPAR PARAMETER)
```
<https://web.archive.org/web/2023id_/https://www.psdevwiki.com/ps3/LV2_Functions_and_Syscalls>

**Confirmed** (psdevwiki *PS2 Emulation*, §LPAR / AUTH ID's):

| Name | Auth ID | Self |
|---|---|---|
| PS2_SW_LPAR | 0x1020000003000001 | ps2_softemu.self |
| PS2_NE_LPAR | 0x1020000003000001 | ps2_netemu.self |

with the matching system managers `SCE_CELLOS_SYSTEM_MGR_PS2_SW` / `_PS2_NE` at
`0x107000001D000001`. Same authority id, different SM and different guest image.

**Confirmed** (Cobra, `486/LITE/stage2/storage_ext.c`):

```c
2720: if (param == 0x8202) /* Reboot into PS2 LPAR (ps2_emu, ps2_gxemu or ps2_softemu) */
2722: else if (param == 0x8204) /* Reboot into ps2_netemu LPAR */
```
<https://raw.githubusercontent.com/Joonie86/COBRA-7.3/master/486/LITE/stage2/storage_ext.c>

**Where the drive is actually touched at load time — confirmed** (psdevwiki
*Storage Manager*, §0x5004): 0x5004 is "Used by LPAR Manager in HV Process 9 during
LPAR 2 loading and unloading" and "Used by SLL Load GOS service (0x14004) in HV
Process 3 during PS2EMU loading and by SLL Unload GOS service (0x14005) during
PS2EMU unloading", with the parameter table:

| param | meaning |
|---|---|
| 0x02 | used by SLL 0x14004 during PS2EMU loading |
| 0x1E | used by SLL 0x14005 during PS2EMU unloading |
| 0x29 | Reset BD Drive + cleans key (cellSsGamediscSetupClear) |
| 0x46 | Authenticate BD Drive |
| 0x52 | Authenticate PS2 Disc Insert (policy check) (cellSsDrvPs2DiscInsert) |

and *Secure LPAR Loader*: "0x14004 Load GOS", "0x14005 Unload GOS",
"note: inside ss_server3.fself".

**Confidence.** 0x8201/0x8202/0x8204 = load LPAR 1/2/3, parameter blob forwarded as
an inter-lpar parameter: **confirmed**. That the two ops differ in optical rights
*inside LV1* because the SM/LPAR image differs: **speculation** — no public source
names a per-LPAR optical-grant field, and no public source shows the
`lpar_parameter` of 0x8204 containing anything drive-related (Cobra fills
`ps2bootparam.dat` instead).

---

## 3. What `ps2_entry` is

**Answer.** A routine in the LV1-side PS2 bring-up path that powers the PS2 **PCI
bus** through SYSCON/SC1 and logs failure. Public evidence is limited to the string
table plus the SYSCON packet documentation; no public source disassembles it.

**Confirmed strings** (psdevwiki *Strings:lv1*, 4.46 LV1, via
<https://pastebin.com/raw/raWLft3F>):

```
1933:  ps2_entry : * power off pci bus failed.
1934:  ps2_entry : * power on pci bus failed.
1935:  lpar_entry : * no scheduling table entry in spp file
1936:  lpar_entry : * construct scheduling table failed %d
1944: sysmgr.boot.ps2.1st
1945: sysmgr.boot.ps2netemu.1st
```

**Confirmed** (psdevwiki *Hypervisor Reverse Engineering*, §PCI Bus Power):
"**Used by PS2EMU System Manager in HV process 9 when PS2 EMU is booted**";
PCI Bus Power On = SC1 request `… 0x31 0x01`, Power Off = `… 0x31 0x00`.

**Emulator-type branch for powering/assigning the optical PCI device?** Not
publicly documented. The two `ps2_entry` strings are adjacent to `lparmgr`/`lpar_entry`
strings, and `lparmgr` in the same table has "skip ata_key", "setup bd drive...",
"* setup bd drive failed", "* construct repositories failed", "* extra param setup
failed" — so LPAR construction, drive setup and PCI-bus power are all in this one
LV1/LPAR-manager area, but **which of them is type-conditional is UNKNOWN from
public sources**.

**Confidence.** `ps2_entry` = PS2-LPAR PCI-bus power routine (SYSCON 0x10/0x31):
**confirmed** as strings + packet doc. Any emulator-type branch inside it:
**speculation** (not documented anywhere public).

---

## 4. Live LV1 RAM, or baked into signed LV1 / reflash only?

**Answer.** The pieces that decide drive behaviour are resident LV1 code and RAM
state, and retail CFW already rewrites LV1 instructions at runtime. No public source
says a `/dev_flash` write is required. No public source has done it for `0x8204`
either.

**Confirmed — LV1 text is written live, no reflash** (Cobra `storage_ext.c`):

```c
3612: for (u64 search_addr = 0x160000; search_addr < 0x300000; search_addr += 4)
3614:     if (lv1_peekd(search_addr) == 0x409E00702FBE0001)
3617:         lv1_pokew(search_addr+0x10, LI(R3, 0x29));
3622:     else if (lv1_peekd(search_addr) == 0x38800002409C0014)
3625:         lv1_pokew(search_addr+0x10, LI(R3, 0x29));
```

**Confirmed — and the target is inside lv1's own `ss_server3`**
(psdevwiki *PS2 Emulation*, §Cobra core): "patches ss_storage service 0x5004 disc
checks on ss_server3.self inside lv1 (Change from Parameter li r3, 2 and li r3, 1E
(Drive Authentification) to li r3, 0x29 (Reset Drive))".
<https://web.archive.org/web/2024id_/https://www.psdevwiki.com/ps3/PS2_Emulation>

**Single-claim (graf_chokolo) — the access check itself is bypassable state**, not
signed policy (psdevwiki *Hypervisor Reverse Engineering*, §Region Access Protection):

- "Repository node **ss.laid** (LPAR Authority ID) is evaluated for this purpose."
- "If LPAR has a repository node **ios.ata.region0.access** (value doesn't matter)
  then the access rights check never fails. … If we add this repository node again
  or patch System Manager so it's not removed then we will be able to access all
  storage regions of all storage devices."
- "**If (flags & 0x100000002) != 0 then access rights check is skipped!!!**"
  "I tested on HV 3.41 with flags 0x2 and got access to regions which were denied
  by policy (LV1_DENIED_BY_POLICY result)."

**Confidence.** LV1 instructions are poke-able on retail CFW and 0x5004 logic lives
in lv1-resident `ss_server3`: **confirmed**. Region-ACL bypass via
`ios.ata.region0.access` / flags bit: **single-claim** (tested by its author on
3.41). "The 0x8204 optical decision is reflash-only": **no source supports it** —
treat as unsupported.

---

## 5. The inter-lpar parameter mechanism

**Answer.** A typed, length-checked, privilege-checked blob that a guest hands to
the System Manager (`lpar_event`), which forwards it to the next LPAR. Only one type
is publicly documented: **type 3 = version info + klicensee**, consumed by the
storage manager in SS server #1 to configure ENCDEC keys. No type is documented as
granting a device.

**Confirmed strings** (psdevwiki *Strings:lv1*, 4.46):

```
1844: lpar_event : inter-lpar parameter length = %d, type = %d
1845: lpar_event : * inter lpar parameter size over (%d > %d)
1863: lpar_event : send inter-lpar parameter: bytes=%d
```

**Confirmed — the SID-level mechanism** (psdevwiki *Hypervisor Reverse Engineering*,
§Service ID (SID)): SM supports 62 SIDs; "The value of SM member variable **ability**
controls which SIDs may be used by LPAR"; SID 9 = `GET_INTER_LPAR_PARAM`,
SID 10 = `SET_INTER_LPAR_PARAM`.

**Confirmed — the guest API** (psdevwiki *LV2 Functions and Syscalls*, syscall 381):
`sys_sm_get_inter_lpar_parameter` — "2Params: syscall(381,uint8_t
lpar_parameter[param_size], int param_size (0x600))"; syscall 382 = `sys_sm_initialize`.
The same page ties syscall 379 to "ServiceID 1 (REQUEST)+ 10 (DELIVER INTER LPAR
PARAMETER)" — i.e. the `lpar_parameter` of a `0x820x` reboot goes out on this channel.

**Single-claim (flatz, 2013) — the only documented type 3 use:**
"When the PS3 gets the final decryption key it send a packet to the system manager
inside LV1 which sets the inter-lpar parameter of type 3. This parameter contains a
version information and the klicensee. A system manager catches this packet and
sends a request to the storage manager inside SS server #1 which then configures
ENCDEC keys used for later decryption."
<https://elotrolado.net/hilo_informacion-sobre-ps2-classics-en-ps3_1862516>
(original ps3hax post, 15 Mar 2013; psx-place repost is 403 to fetch)

**Confidence.** Channel exists, is typed/length-capped/privilege-checked, and carries
the reboot `lpar_parameter`: **confirmed**. Type 3 = klicensee → ENCDEC: **single-claim**
(flatz). "It can grant a device or a secure drive session": **no public evidence**;
speculation only.

---

## 6. Public example of optical for `0x8204`, or a physical PS2 disc in netemu

**Answer: none found.** The public record has explicit statements that netemu cannot
do physical media, an explicit refusal in Cobra rather than an attempt, and one
public failed experiment (renaming netemu to ps2_emu → black screen, no disc activity).
No public source states that it needs a reflash, and none states it is impossible.

**Confirmed** (psdevwiki *PS2 Emulation*, intro):
"Only emulator not able to run physical discs is ps2_netemu."
(2024 snapshot also: "The only emulator not able to run physical media in any
capacity is ps2_netemu.")

**Confirmed** (Cobra `storage_ext.c`):
```c
2747: fatal("Sorry, no optical disc support in ps2_netemu\n");
...
3587: if (ps2emu_type == PS2EMU_SW) {
3591:     // No need to do the optical disc auth patch for ps2_netemu since there is no optical disc support
3592:     return;
```

**Confirmed** (psdevwiki *Talk:PS2 Emulation*): "Tested renaming ps2_netemu.self to
ps2_emu.self on CECHB01/rogero 4.21 with dev_blind mounting via multiMAN but boots to
black screen, no disc activity, but controller shuts off and is synced."

**Single-claim** (community summary, r/ConsoleHacks): "ps2_netemu is a *100% software*
emulator written for the "PS2 Classics" series. In its official, unmodified form, it
cannot read from the BD drive; it can only read and boot encrypted images downloaded
from PSN."

**Confidence.** "No public success, and the scene treats it as unsupported":
**confirmed** across Cobra 7.3 source, psdevwiki PS2 Emulation / Storage Manager /
HV RE / Talk, and the flatz PS2 Classics writeup. "Requires reflash" or "infeasible":
**no source supports either** — both are unsupported, not findings.

---

## Corrections to the earlier draft of this file

1. psdevwiki **is** readable (archive snapshots); the earlier "Cloudflare-blocked,
   quotes come from the search index" caveat is obsolete — the quotes above were
   fetched.
2. The device list is built **by the guest** from repository nodes (FreeBSD/Linux
   code above), not by LV1 handing over a list; LV1 only publishes the nodes and
   enforces open/region ownership. The earlier "LV1 System Manager builds the
   partition's device list" phrasing was wrong.
3. `0x8202` / `0x8204` are publicly documented as `sys_sm_shutdown` ops loading
   LPAR 2 / LPAR 3 (PS2_NETEMU) with an `lpar_parameter` blob — the earlier draft
   had no public citation for this and treated it as project-only.
