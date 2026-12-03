# How the `0x8202` PS2 profile gets an authenticated BDVD drive, and why `0x8204` does not

Research deliverable for `reference/agy_prompt_8202_grant.txt`.
Owner hardware: PS3 slim CECH-25xx (non-BC), Evilnat 4.93 + Cobra, webMAN MOD 1.47.48.

**Confidence legend** — every non-trivial claim below is tagged:
`[PROVEN-public]` a public source states it and the source is cited by line;
`[PROVEN-internal]` decoded from this project's own 4.93 image dumps (LV1 / `sysmgr_ss`), i.e.
*project-internal static analysis, not a public source*;
`[PROVEN-console]` observed on the owner's console this project's runs (treated as input, not re-derived);
`[INFERRED]` follows from cited facts but is not literally stated anywhere;
`[CLAIMED]` a forum/search snippet claims it and the body could not be read;
`[UNKNOWN]` no evidence.

**Method / source access caveat.** `psdevwiki.com` serves Cloudflare interstitials to plain fetchers, so
its pages were read from `web.archive.org` captures (`curl --compressed`) and are cited as
`psdevwiki <Page> (wayback <YYYYMMDDhhmmss>)` plus a line number into this session's plain-text
extraction. `psx-place.com` thread bodies are **not** readable: direct HTTP is 403 and the Wayback
captures of the relevant threads store empty bodies (crawler used `br` encoding, `Content-Length: 0`).
Everything from PSX-Place is therefore `[CLAIMED]` from search-index snippets only, and is marked so.
Cobra sources are cited by file and line from the public `ps3cobra`/Evilnat tree as downloaded.

---

## 0. Executive answer

1. `0x8202` / `0x8204` are not "options" of one launch. They are the **LPAR target selector** in an
   LV2→SM shutdown/restart packet: selector `2` = the legacy PS2 LPAR (`ps2_emu` /
   `ps2_gxemu` / `ps2_softemu`, depending on model), selector `4` = the netemu LPAR. The *binary that
   gets loaded* is not chosen by the selector, it is the **`image path` field of the SPP policy record**
   that the System Manager instantiates for that selector.
2. The optical drive is **not withheld by one grant word**. Access = repository nodes per LPAR +
   per-region ACL checked against the LPAR's authority ID + the SM's construction steps + opener slots.
   All three legacy PS2 profiles and the netemu profile share the *same* authority ID
   (`0x1020000003000001`), so an ACL cannot distinguish `0x8202` from `0x8204`; and on this console
   `lv1_open_device(4,2)` already returns `0` and DMA maps, so the grant part is **already satisfied**
   in `0x8204`. The real difference is the drive-side authentication session.
3. That authentication is issued **outside the guest**, by the privileged LPAR-manager / System Manager
   context (HV process 3 / 9) as service `0x5004` to the storage manager, which talks to the drive
   through `/dev/rbd0` in LPAR 1 using the isolated module `sv_iso_spu_module.self`. The guest's own
   `0x5004` is rewritten by Dispatcher Manager to the guest LAID and is rejected (status 5). The
   privileged caller exists for the legacy launch path (`li r3,2; bl <0x5004 sender>` inside the SLL
   *Load GOS* worker) and is **never executed for a netemu launch** because the load worker's branch
   chain routes netemu around the disc-setup block.
4. `0x8204` can be made to use the `0x8202` profile in principle, but three things must be changed
   together: the selector+size VSH patch (`0x8204`/`0x40` → `0x8202`/`0x4F0`), the SPP record the SM
   resolves for selector 2 (its image path points at `ps2_softemu.self`, a file that is **not on this
   console's flash**), and the parameter-block fix-up (`0x4F0` soft block → netemu's `0x40`-byte view).
   Only the first is in VSH; the other two are in RAM-resident data/code — no `/dev_flash` write needed.
5. No public case exists of `ps2_netemu` reading a **physical** PS2 disc, of a `0x8204` LPAR being
   granted BDVD, or of a PS2 SELF launched under a non-default selector. Cobra refuses it explicitly
   (`fatal("Sorry, no optical disc support in ps2_netemu\n")`); psdevwiki states it flatly; the one
   public "netemu under another profile" experiment (file rename) produced a black screen with **no
   disc activity**.

---

## 1. Q1 — What exactly does `0x8202` vs `0x8204` select?

### 1.1 The packet and the selector

`[PROVEN-public]` `psdevwiki LV2_Functions_and_Syscalls` (wayback 20260818233001), syscall 379 entry
(lines 3934–3940 of the extraction):

```
int sys_sm_shutdown(uint16_t op, const void * lpar_parameter, uint64_t parameter_size)
0x1100/0x100 = turn off,
0x1200 = Lv2 Hard Reboot,
0x200  = Lv2 Soft Reboot,
0x8201 = load lpar id 1
0x8202 = load lpar id 2
0x8204 = load lpar id 3 (PS2_NETEMU)
```

So the 16-bit op is `0x82` (restart LPAR) with a low byte selector `1/2/4`. The wiki's "lpar id 2/3"
numbering does not match the record numbering used elsewhere on the same wiki (`[PROVEN-public]`
`PS2_Emulation` lists `PS2_LPAR`, `PS2_GX_LPAR`, `PS2_SW_LPAR`, `PS2_NE_LPAR` as four records sharing
authority ID `0x1020000003000001`), and `[PROVEN-internal]` the project's 3.55 decode shows the legacy
profiles all instantiating **LPAR ID 2** (`docs/P0H_LV1_ANALYSIS.md` §4.3). `[UNKNOWN]` whether the
selector's low byte is a runtime LPAR index or a record index; nothing in the mechanism below depends on
that choice, since the binary is resolved through the SPP record either way.
`[PROVEN-public]` `psdevwiki PS2_Emulation`
(wayback 20260706002933) lists the netemu ability mask bit `0x00400000` as
"Reboot into netemu LPAR (using opcode 0x8204)" and the missing bit `0x00000008` as
"Reboot into PS2/GX/SOFT LPAR (using opcode 0x8202)" (lines 2725–2727) — i.e. the authorisation to
*issue* the selector is itself an SM ability bit, not a parameter of the request.

### 1.2 Where the selector is decoded

`[PROVEN-internal]` In the owner's 4.93 `sysmgr_ss.elf` the restart packet is decoded at `0x8001bf14`;
byte 2 (the selector) is compared at `0x8001bf88`; selector `4` is tested at `0x8001bf90`
(`cmpwi cr7, r9, 4`) and jumps to `0x8001c0a0` (`li r11, 3`), i.e. `target_mode = 3`
(`docs/P0I_LV1_493_ANALYSIS.md` §3.1, lines 50–60). That document also proves the file contains a
complete `PS2_NE_LPAR` profile object: authority ID `SCE_CELLOS_SYSTEM_MGR_PS2_NE`, constructor
`0x8001e308`, vtable `0x8003e220` (§3.2, lines 58–64).

`[PROVEN-internal]` In 3.55 (the older, publicly-consistent decode in `docs/P0H_LV1_ANALYSIS.md` §4.2,
lines 136–144) the same decoder checks *capability* bits before accepting a selector: selector `1`
requires capability bit `0x4` (EE+GS hardware), selector `2` requires bit `0x8` (software emulation),
and anything above 2 falls through with no action. That is why `0x8204` cannot exist before 3.56 —
there was no netemu profile — and why the ability masks in §1.3 matter.

### 1.3 What the selector resolves to: an SPP policy record, not a table entry

`[PROVEN-public]` `psdevwiki Hypervisor_Reverse_Engineering` (wayback 20260512043631):

* lines 4279–4287 — System Manager member variables (`+0x10` LPAR state, `+0x68` LPAR auth id,
  `+0x70` LPAR name, `+0x90` **LPAR image path**, `+0x1C0` LPAR ability), then "There are 6 different
  SM types … When Process 9 starts it reads profile file, by default `DEFAULT.SPP`, by sending requests
  to SPL (Secure Profile Loader) and constructs System Managers listed in this profile file. So, the
  profile file controls which System Manager types are available later."

`[PROVEN-public]` `psdevwiki Secure_Profile_Loader` (wayback 20260706002839), lines 59–112 — SPP
segments are `(name, authority id)` pairs, and the PS2 family is:

| segment | authority ID |
|---|---|
| `PS2_LPAR` | `0x1020000003000001` |
| `PS2_GX_LPAR` | `0x1020000003000001` |
| `PS2_SW_LPAR` | `0x1020000003000001` |
| `SCE_CELLOS_SYSTEM_MGR_PS2_SW` | `0x107000001D000001` |
| `SCE_CELLOS_SYSTEM_MGR_PS2_GX` | `0x107000001D000001` |

`[PROVEN-public]` `psdevwiki PS2_Emulation` (lines 2688–2730) completes the mapping with the image
path and the ability mask per profile:

| LPAR | auth ID | self | ability mask |
|---|---|---|---|
| `PS2_LPAR` | `0x1020000003000001` | `ps2_emu.self` | `0x201226D` |
| `PS2_GX_LPAR` | `0x1020000003000001` | `ps2_gxemu.self` | `0x201226D` |
| `PS2_SW_LPAR` | `0x1020000003000001` | `ps2_softemu.self` | `0x201226D` |
| `PS2_NE_LPAR` | `0x1020000003000001` | `ps2_netemu.self` | `0x412265` |

`[PROVEN-internal]` 3.55 `default.spp` (decrypted, `docs/P0H_LV1_ANALYSIS.md` §4.1, lines 127–134)
contains exactly these records with paths `/local_sys0/ps2emu/ps2_softemu.self`,
`…/ps2_gxemu.self`, `…/ps2_emu.self`, all LAID `0x1020000003000001`, and **no** `PS2_NE` record and no
`ps2_netemu.self` string anywhere. The netemu record therefore had to be added to the SPP (or to
`sysmgr_ss`'s built-in defaults) from 3.56 onward; the 4.93 `sysmgr_ss` demonstrably instantiates it
(§1.2). `[UNKNOWN]` whether the 4.93 `PS2_NE` record is a real `DEFAULT.SPP` segment or is synthesised
inside `sysmgr_ss`; the public wiki only lists three PS2 SPP segments in its 3.41 dump.

### 1.4 Answer to Q1

`[INFERRED, high]` **There is no "param → profile table" in LV1.** The chain is:

```
VSH  --syscall 379(op, buf, size)-->  LV2 sys_sm_shutdown
     --> SM REQUEST packet over VUART 2  -->  sysmgr_ss (HV proc 9)
     --> selector decode + capability/ability gate + target_mode
     --> SPP record for that SM type (authority id, image path, ability, grant flags)
     --> LPAR object construction (repository nodes, device/region setup, bd-drive methods)
     --> SLL loads <image path> into LPAR <lpar id>
```

The selector picks **which SM/record**, and the record picks **which binary**. That is the decisive
structural fact for Q4: to run `ps2_netemu.self` under the `0x8202` profile you do not need to change
LV1's decoder — you need selector 2's record to name `ps2_netemu.self`.

---

## 2. Q2 — The grant: how the optical device reaches the `0x8202` profile, and what is pokable

### 2.1 The four mechanisms that together constitute "the grant"

`[PROVEN-public]` `psdevwiki Hypervisor_Reverse_Engineering`:

* **Repository nodes are per LPAR.** line 1230: "Each LPAR has it's own node repository"; lines
  973–976 list hypercalls `0x100C0 create_repository_node(LPAR id)`,
  `0x100C1 get_…`, `0x100C2 modify_…`, `0x100C3 remove_…` — every one takes an LPAR id.
* **Region ACLs are checked by LV1.** lines 2106–2107: "Each region has ACL table. HV checks region
  ACLs before allowing access to the region." lines 2110–2119: the ACL entry is
  `{LPAR AUTH ID, access rights, entry-valid flag}` and the check evaluates repository node `ss.laid`
  (LPAR Authority ID); if the LPAR holds node `ios.ata.region0.access` the check never fails; and
  `if (flags & 0x100000002) != 0` the check is skipped entirely.
* **The ACL is written through documented hypercalls.** lines 2129–2135:
  `lv1_storage_create_region` (250), `lv1_storage_delete_region` (251),
  `lv1_storage_set_region_acl` (252), `lv1_storage_get_region_acl` (253), plus the internal
  `storage_device_region_set_acl 0x00252C80`.
* **Bus/device topology.** lines 1274–1280: bus type 4 = SB bus (index 1), bus type 5 = storage bus
  (index 4, 4 devices). lines 2088–2096: the storage bus holds a 7-entry table of storage-device
  objects at `+0xEE8`, each with device id at `+0x8`. lines 2142–2180: `RBD` device — "On GameOS,
  ENCDEC device has device id 0 and RBD device has device id 2", block size 2048, region 0 =
  `0x7FFFFFFF` sectors starting at sector 0.
* **Open is per-LPAR opener slots.** `[PROVEN-internal]` `docs/P0H_LV1_ANALYSIS.md` §3.3–3.4
  (lines 100–110): `lv1_open_device` claims one of two opener slots (`+0x9f0`, `+0xa30`), returns `0`
  on success, `-4 LV1_DENIED_BY_POLICY` when the LAID's repository policy forbids it.

### 2.2 The ACL cannot be the `0x8202` vs `0x8204` discriminator

`[PROVEN-public]` All four PS2 profiles — `PS2_LPAR`, `PS2_GX_LPAR`, `PS2_SW_LPAR`, `PS2_NE_LPAR` —
carry the **same** authority ID `0x1020000003000001` (§1.3). A region ACL row matching that ID matches
all of them equally.

`[PROVEN-console]` And in practice the `0x8204` partition already passes the ACL check: on this console
`lv1_open_device(4,2) = 0`, `lv1_allocate/map_device_dma_region = 0`, and the failure value is never
`-4 LV1_DENIED_BY_POLICY`. `docs/SPU_AUTH_WALL.md` lines 20–25 states the same conclusion explicitly:
the netemu partition is "fully reachable … the read SUCCEEDS and delivers a fixed placeholder", so this
is "drive-level auth gating, not a device grant … and not a region-ACL policy denial".

### 2.3 What *is* different between the two profiles' construction

`[PROVEN-internal]` (`docs/SPU_AUTH_WALL.md` lines 184–233, `docs/P0I_LV1_493_ANALYSIS.md` §3.2):
`sysmgr_ss` holds six sibling 16-entry method tables (`0x8003e220`, `0x8003e2b0`, `0x8003e340`,
`0x8003e3d0`, `0x8003e460`, `0x8003e4f0`). Only table **T3 `0x8003e340`** carries the real disc-setup
implementations at slots `+0x30..+0x48`; the other five tables stub those four slots:

| slot | T3 real | stub in non-T3 tables | function |
|---|---|---|---|
| `+0x30` | `0x8001decc` | `0x8001dad8` (`li r3,1; blr`) | PCI bus power on |
| `+0x38` | `0x8001de64` | `0x8001dae0` (`li r3,1; blr`) | PCI bus power off |
| `+0x40` | `0x8001de14` | `0x8001dae8` (`li r3,0; blr`) | bd-drive setup A → `0x80032f28(2)` |
| `+0x48` | `0x8001ddb4` | `0x8001daf0` (`li r3,0; blr`) | bd-drive setup B → `0x80032f48(2,·)` |
| `+0x68` | `0x8001dd00` | *(shared by all)* | `/dev/rbd0` readiness poll, 60× 5 s |

> Correction of record: `docs/P0I_LV1_493_ANALYSIS.md` lines 61–64 describe a PS2_NE stub at
> "`+0xc0` (`0x8001dad8`)". That slot is a dump artifact — iterating past the 16-entry table walks into
> the next sibling table. The real stub is `+0x30` (`docs/SPU_AUTH_WALL.md` lines 190–212). Cite
> `+0x30/+0x38/+0x40/+0x48` from here on.

### 2.4 Answer to Q2

`[INFERRED, high]` The grant is a **construction sequence, not a word**:

1. the SM instantiates the LPAR with the record's authority ID and ability mask;
2. it creates the LPAR's repository (`ss.laid`, `ios.*`, `sys.hw.config`, VUART nodes) — per-LPAR;
3. it creates/populates the storage region manager and the region ACL rows for the devices that LPAR
   is meant to see (`lv1_storage_create_region` / `…set_region_acl`);
4. the drive is brought up (`+0x30` power, `+0x40/+0x48` bd-setup) and the guest then claims it with
   `lv1_open_device` (opener slot).

Since (1)–(3) all use the same authority ID for both profiles, and since on this console the netemu
LPAR already opens the device and reads region 0 (returning a placeholder), **the grant is not the
blocker and there is no single "grant word" left to poke.** Two single-word candidates were checked and
are closed:

* the PS2_NE *ability* word `0x412265` (`+0x1C0` of the SM object) — it only governs which SIDs the
  LPAR may use (§1.3 / `Hypervisor_RE` line 4443 "The value of SM member variable ability controls
  which SIDs may be used by LPAR"); it does not grant a device;
* the `+0x30..+0x48` vtable stubs — all four were live-poked into T3's real implementations and the
  drive read did not change (`docs/SPU_AUTH_WALL.md` lines 283–301, `[PROVEN-console] NEGATIVE`).

The one *unexplored* single word is the **resource-grant flags field of the PS2_NE policy record**.
`[PROVEN-internal]` `docs/P0H_LV1_ANALYSIS.md` §4.3 (line 152): "All three PS2 profiles instantiate
LPAR ID 2 … with resource grant flags `0x1226c` (compared to GameOS LPAR ID 1 with flags `0x3bf7ee`)".
That word is exactly the "device-resource table" the question asks for, it lives in RAM-resident SM
data, and its 4.93 `PS2_NE` value has never been read. See experiment **P1**.

---

## 3. Q3 — The full authentication sequence, and who issues it

### 3.1 The service

`[PROVEN-public]` `psdevwiki Storage_Manager` (wayback 20260630195623), lines 196–242:

> `0x5004 - Authenticate BD Drive`
> "Used by LPAR Manager in HV Process 9 during LPAR 2 loading and unloading. Used by SLL Load GOS
> service (0x14004) in HV Process 3 during PS2EMU loading and by SLL Unload GOS service (0x14005)
> during PS2EMU unloading. … The service uses isolated SPU module `sv_iso_spu_module.self` for BD drive
> authentication. The service communicates with LPAR 1 device `/dev/rbd0` through ATAPI interface."

Parameter table (same page, lines 202–238):

| param | meaning |
|---|---|
| `0x00`/`0x01` | unknown, ignored |
| **`0x02`** | "Used by SLL service `0x14004` during PS2EMU loading" |
| `0x04` | cleans key |
| `0x0D` | used by `cellSsGamediscSetup` |
| **`0x1E`** | "Used by SLL service `0x14005` during PS2EMU unloading" |
| `0x29` | Reset BD Drive + cleans key (`cellSsGamediscSetupClear`) |
| `0x2B` | Stop BD Drive |
| **`0x46`** | "Authenticate BD Drive" |
| **`0x52`** | "Authenticate PS2 Disc Insert (policy check)" (`cellSsDrvPs2DiscInsert`) |
| `0x5A` | only returns PSCode |
| `0x8D` | Check Device File |

`[PROVEN-public]` `psdevwiki Dispatcher_Manager` (wayback 20260722060053), lines 2–16: Dispatcher
Manager runs in **Process 3**; the VUART 10 link is created by SLL when it creates/loads the guest LPAR;
"DM overwrites the LAID sent in SS packet header with the LAID of the LPAR that sent the request", and
before routing it asks the Security Policy Manager (service `0x11001`) whether the subject may use the
service. **This is the mechanism that makes a guest-issued `0x5004` structurally unable to succeed**: the
request arrives at `ss_server1` stamped with the *patient's* LAID (`0x1020000003000001`), not with the
privileged caller the drive expects.

### 3.2 The privileged caller in the LPAR loader

`[PROVEN-internal]` (`docs/SPU_AUTH_WALL.md` lines 100–118) the 4.93 LV1 LPAR-manager code contains a
single authorised `0x5004` sender at `0x167d50` (`li r4,0x5004; li r5,0x5000`, header build `0x167dcc`,
send `0x16f890`, reply `0x168178`). It is called **only** from the load/unload workers:

* load worker `0x165a14` — the SS-storage method behind SLL **Load GOS `0x14004`** — calls it at
  `0x165b58` with `r3 = 2` … but only inside a conditional block `0x165b50..0x165b90`
  (`li r3,2; bl 0x167d50`, retry counter 0..59) that is reached **only** if the branch chain at
  `0x165a3c..0x165b44` holds;
* unload worker `0x165bfc` calls it at `0x165cd4` with `r3 = 0x1E`;
* `0x165a8c` with `r3 = 0x5A`.

`[PROVEN-internal]` Netemu's launch does enter `0x165a14` (so the load worker *is* the netemu loader),
but **does not satisfy the branch chain**, so the disc-setup block is skipped. That is precisely the
observable "no optical disc support in ps2_netemu", and it is why changing the trigger's parameter
(Cobra's "patch E", poke at `0x165b54`) had **no** effect: the site is never executed
(`docs/SPU_AUTH_WALL.md` lines 51–53, 118).

`[PROVEN-public]` Cobra does the same thing from the other side: its `patch_ps2emu_entry` rewrites the
load/unload trigger to `li r3,0x29` ("reset + clean key") for `PS2EMU_HW`/`PS2EMU_GX` and skips
`PS2EMU_SW` entirely, with the comment *"No need to do the optical disc auth patch for ps2_netemu since
there is no optical disc support"* (`storage_ext.c:3753–3762`; scan `0x160000..0x300000` for words
`0x409E00702FBE0001` / `0x38800002409C0014`, poke `+0x10` with `LI(R3,0x29)`, lines 3782–3801).
`[INFERRED]` Cobra's `0x29` is a *de-authentication* (reset + clean key) that lets burned media pass;
the genuine-disc path needs `0x02`/`0x46`/`0x52` from a privileged caller, which is why Cobra's patch is
"the opposite of what a genuine disc needs" (`docs/SPU_AUTH_WALL.md` lines 36–39).

### 3.3 The guest-side call

`[PROVEN-public]` `psdevwiki Storage_Manager` §`0x5005 - PS2 Disc Authenticate` immediately follows
`0x5004`; `[PROVEN-internal]` softemu reaches `0x5000/0x5005` over VUART 10
(`docs/P8_BUILD_NOTES.md` lines 86, `docs/P10_BUILD_NOTES.md` line 9), and Mamba stubs the in-guest
policy call outright:

```c
/* mamba/ps2emu_stage2/gxemu/main.c:25-31 */
static Patch patches[] = {
    { ps2_disc_auth_caller_symbol,   LI(3, 0), &condition_true },
    { ps2_disc_auth_caller_symbol+4, BLR,      &condition_true },
};
```

`[PROVEN-public]` i.e. the `0x8202` guest does **not** authenticate the drive; it *disables* the guest
policy check and relies on the drive already being authenticated and in PS2 mode when the guest starts.
`[PROVEN-internal]` The project's own analysis of `ps2_softemu.elf` reaches the same conclusion:
softemu "does NOT put the drive into PS2 mode from inside the guest partition. The drive is already in
PS2 mode when ps2_softemu starts", and it never issues `0x46`/`0xAD`
(`docs/P11_BUILD_NOTES.md` lines 553–565).

### 3.4 Answer to Q3

`[INFERRED, high]` The full sequence for a `0x8202` launch is:

1. **LV1 / SM, before the guest starts** — LPAR 2 is constructed; the drive is powered and set up
   (`sysmgr_ss` `+0x30`, `+0x40`, `+0x48`), and the drive readiness poll `+0x68` opens `/dev/rbd0`
   up to 60 times.
2. **The SLL Load GOS worker is entered** (`0x165a14`), and because the load object describes a
   legacy PS2 LPAR the branch chain at `0x165a3c..0x165b44` holds, so the disc-setup block runs and the
   **privileged** `0x5004` sender `0x167d50` executes with `r3 = 2` (retry up to 59 times).
3. **`Storage Manager`, running in HV process 3/9, drives `sv_iso_spu_module.self`**, which talks ATAPI
   to `/dev/rbd0` in LPAR 1 and completes the drive authentication/key exchange. Because the caller is
   the privileged manager (not a guest), the SPM/DM policy check passes.
4. **The guest starts with the drive already authenticated and in PS2 mode**, opens the optical node,
   configures DMA, and issues ATAPI directly (`ps2_disc_auth` stubbed out; §3.3).

It is **both** `0x5004/0x02` over the SS path *and* an LV1-side session: the `0x5004` is the request,
the secure module + drive is the session. It runs **per LPAR construction**, therefore it must be
replicated for `0x8204` — or `0x8204` must be made to run the `0x8202` construction.

`[UNKNOWN]` Whether `0x02` itself performs the full authenticate (psdevwiki labels `0x46` as the
"Authenticate BD Drive" op and only says `0x02` is "used during PS2EMU loading"); whether the drive
session survives an LPAR handoff; and the exact meaning of SS status `5` (observed on console; the
public wiki documents service IDs, not the status enum).

---

## 4. Q4 — Can `ps2_netemu.self` be launched into the `0x8202` profile?

### 4.1 What actually differs in the argument block

`[PROVEN-public]` Cobra's own code documents the conversion, and therefore the shapes:

```c
/* storage_ext.c:2761-2771 — build_netemu_params(soft, net) */
memset(ps2_net, 0, 0x40);
memcpy(ps2_net, ps2_soft, 8);          /* same 8-byte header as the soft block   */
ps2_net[8] = 3;                        /* net-specific mode byte                 */
strcpy((char *)ps2_net + 9, "--COBRA--");
memcpy(ps2_net + 0x2A, ps2_soft + 0x118, 6);   /* 6 bytes lifted from soft +0x118 */
```

`[PROVEN-public]` The VSH side is patched as a *pair* — operation and size always travel together
(`modulespatch.c:142-145`, `modulespatch.h:49-50`):

```c
{ cex_ps2tonet_patch,      ORI(R3, R3, 0x8204), &condition_ps2softemu },  /* 0xC4E34 (CEX) */
{ cex_ps2tonet_size_patch, LI(R5, 0x40),        &condition_ps2softemu },  /* 0xC4E28 (CEX) */
{ cex_ps2tonet_patch,      ORI(R3, R3, 0x8202), &condition_false },
{ cex_ps2tonet_size_patch, LI(R5, 0x4f0),       &condition_false },
```

`[PROVEN-public]` DEX equivalents are `0xCA380` / `0xCA374` (`modulespatch.h:30-31`).
`[PROVEN-internal]` Independently, VSH's own launch branch was found at `0x1abc30`: parameter pointer
from `0x19d448`, **length `0x4f0` at `0x1abc38`**, **selector `0x8202` at `0x1abc44`**, call through
wrapper `0x192da4` → LV2 syscall 379 (`docs/P0G_SOFTEMU_ANALYSIS.md` line 184). So the stock VSH call
site *is* the soft one, and Cobra's two patches turn it into the net one.

`[PROVEN-internal]` `sysmgr_ss`'s netemu parameter loader is vtable `+0x78` = `0x8001dca0`, and it
"sets buffer size to 64 (`0x40` bytes)" (`docs/P0I_LV1_493_ANALYSIS.md` line 63) — consistent with
Cobra, and it means **netemu reads only the first `0x40` bytes of whatever block it is given**.

### 4.2 What breaks, in order of importance

| # | obstacle | status |
|---|---|---|
| 1 | selector 2 resolves to the `PS2_SW_LPAR` record, whose image path is `/local_sys0/ps2emu/ps2_softemu.self` | `[PROVEN-internal]` P0H §4.1 |
| 2 | that file **does not exist** on this console: `/dev_flash/ps2emu/` holds only `ps2_emu.self`, `ps2_gxemu.self`, `ps2_netemu.self`, `ps2hwemu_stage2.bin`, `ps2gxemu_stage2.bin` | `[PROVEN-internal]` P0F line 6 |
| 3 | the `0x4F0` block VSH builds is a *soft* block; netemu expects byte 8 = 3 and a valid 6-byte field at `+0x2A` | `[PROVEN-public]` storage_ext.c:2761-2771 |
| 4 | PS2_NE's ability mask lacks `0x00000008`, i.e. the LPAR is not *authorised* to issue `0x8202` itself — irrelevant when the request comes from GameOS (mask gates SIDs of the LPAR, not VSH) | `[PROVEN-public]` PS2_Emulation:2727 |
| 5 | no softemu stage2 (`copy_ps2emu_stage2` writes only `ps2hwemu_stage2.bin`/`ps2gxemu_stage2.bin`, `storage_ext.c:2727-2758`, returns for `emu_type > PS2EMU_GX`) | `[PROVEN-public]` |
| 6 | arg-size `0x4F0` vs `0x40` | **not a real obstacle**: `[PROVEN-internal]` netemu reads `0x40` bytes, so a larger block is tolerated |

`[PROVEN-public]` Precedent on obstacle 1/2 from the other direction: the psdevwiki Talk page records
renaming `ps2_netemu.self` to `ps2_emu.self` on a **BC** CECHB01 (so under the `PS2_LPAR` record) —
"boots to black screen, **no disc activity**, but controller shuts off and is synced. No PS button menu
or anything" (`psdevwiki Talk:PS2_Emulation`, wayback 20260705053850, lines 180–182). `[INFERRED]` That
shows the rename alone is insufficient (netemu gets a profile whose hardware assumptions and parameter
block it does not match), but it is *not* a test of selector 2 / `PS2_SW_LPAR`, and it is not a test on a
slim.

### 4.3 Is there a documented way to relaunch a chosen PS2 SELF under a chosen selector?

`[UNKNOWN]` No public project or document does this. The closest documented mechanisms are:

* Cobra's `bc_to_net`: runtime `0x8202` → `0x8204` rewriting for BC/semi-BC consoles
  (`[PROVEN-public]` `modulespatch.c:142-145` + `storage_ext.c:2817-2860`, `bc_to_net_status`);
* Cobra's `build_netemu_params` (soft block → net block), the exact conversion whose inverse is needed;
* the `PS3HEN`/`webMAN` route of mounting an ISO, which never leaves `0x8204`.

`[INFERRED, high]` The selector is chosen by VSH and the *binary* by the SPP record, so a "chosen SELF
under a chosen selector" is achievable by patching **two** RAM-resident things (VSH code + the record's
image path), never by a flash write:

* VSH: the existing `cex_ps2tonet_patch`/`…_size_patch` pair, but applied the other way (leave
  `0x8202` + `0x4f0`, i.e. simply *do not* apply the Cobra patch — condition false) — or, for a
  netema-launch, revert them to stock at runtime;
* `sysmgr_ss` RAM: the `PS2_SW_LPAR` record's image-path string
  `"/local_sys0/ps2emu/ps2_softemu.self"` → `"ps2_netemu.self"` (same buffer, NUL-padded; the stale
  trailing byte after the NUL is inert).

### 4.4 Answer to Q4

`[INFERRED, high]` **Yes in mechanism, no as a drop-in.** Nothing in LV1 hard-codes "selector 2 ⇒
softemu"; the binding is the record's image path. But a bare `0x8202` launch of `ps2_netemu.self` gives
the guest a soft-shaped `0x4F0` block; netemu will read 64 bytes of it as a net block, so byte 8 must be
`3` and `+0x2A` must hold the 6 bytes netemu expects — i.e. the *forward* direction of
`build_netemu_params` must be run in place (Cobra's soft→net fix-up, applied to the same buffer).
Without that, the expected result is the documented black screen. Also required: the `PS2_SW` record
must exist in 4.93's SPP (it does in 3.55; `[UNKNOWN]` for 4.93) — and it must be redirected, because
`ps2_softemu.self` is absent from this console.

---

## 5. Q5 — Precedent

| claim | evidence | class |
|---|---|---|
| netemu cannot run physical discs | `psdevwiki PS2_Emulation` (wayback 20260706002933) line 58: "…ps2_softemu, and had support for original PS2 CDVD. **Only emulator not able to run physical discs is ps2_netemu.**" | `[PROVEN-public]` |
| Cobra refuses it by design | `storage_ext.c:2842-2848`: `fatal("Sorry, no optical disc support in ps2_netemu\n")` when `disc_emulation == EMU_OFF` and the disc is PS2 CD/DVD; `storage_ext.c:3757-3762` skips the auth patch for `PS2EMU_SW` with the same comment | `[PROVEN-public]` |
| netemu under another profile = black screen, no disc activity | `psdevwiki Talk:PS2_Emulation` (wayback 20260705053850) lines 180–182 (rename to `ps2_emu.self`, CECHB01 / rogero 4.21) | `[PROVEN-public]` (wiki records it; single reporter) |
| 0x8204 LPAR granted BDVD | no source found. The only public artefact that *grants netemu HV access* is 3141card's 4.81 `ps2_netemu` with "full hvcall support" + LV1 dumper — that is hypercall access, not optical | `[CLAIMED]` (search snippet only) / `[UNKNOWN]` for optical |
| netemu reads a physical disc via a workaround | Calyps0man's "PS2 Disc Cache": rips the disc to an ISO on HDD and runs it in netemu — a **copy**, the opposite of direct read | `[CLAIMED]` (search snippet only) |
| PS2 SELF launched under a non-default selector | none. Only the reverse (`0x8202`→`0x8204`) exists, in Cobra's `bc_to_net` | `[PROVEN-public]` for the reverse; `[UNKNOWN]` for forward |
| netemu + optical discussed on PSX-Place | threads exist in the search index, but bodies are unreadable (403 / empty Wayback captures) | `[CLAIMED]` / unverifiable |
| softemu reads physical discs on a slim | `docs/P0F_SOFTEMU_AND_COBRAUSB.md` line 9: a patched 4.01 softemu was run on a slim on 3.55 with Cobra; PAL discs played | `[CLAIMED]` forum-sourced, recorded in-project |

**Net:** there is no public existence proof for the goal, and exactly one public data point for the
structural alternative (`0x8202` profile with a netemu image) — and it is negative, from a file rename
that also skipped the parameter fix-up.

---

## 6. Consolidated answers

| Q | Answer | Confidence |
|---|---|---|
| 1 | `0x82` = restart LPAR; selector `2` = LPAR 2 (legacy PS2 SM), `4` = LPAR 3 (netemu SM). Decoded in `sysmgr_ss` (`0x8001bf90`, selector 4 → mode 3). The *binary* is the SPP record's image-path field, not the selector. | PROVEN (pieces), INFERRED (whole chain) |
| 2 | Grant = per-LPAR repository + region ACL rows + SM construction + opener slots. Same authority ID `0x1020000003000001` for all PS2 profiles, so ACL is not the discriminator; on this console the netemu LPAR already opens the device and reads region 0. **Not a single pokable word** — except the record's resource-grant flags word, which is unread. | PROVEN-public + PROVEN-console |
| 3 | Privileged `0x5004` from the LPAR loader in HV proc 3/9 (`0x167d50`, param `0x02` on load, `0x1E` on unload), executed by `Storage Manager` + `sv_iso_spu_module.self` against `/dev/rbd0` in LPAR 1. Runs per LPAR construction. Guest-side call is rewritten to the guest LAID by DM and rejected (status 5). | PROVEN-public + PROVEN-internal |
| 4 | Yes in mechanism, no drop-in: selector+size (VSH), record image path (`sysmgr_ss` RAM), and an in-place soft→net param fix-up. `ps2_softemu.self` absent on this console; arg-size mismatch itself is harmless. | INFERRED-high |
| 5 | No precedent. Cobra fatals; wiki says netemu is the only one without physical discs; the one rename experiment gave black screen + no disc activity; "Disc Cache" is a copy workaround. | PROVEN-public for the negatives |

---

## 7. Prioritized, console-testable next experiments

All three below are **live RAM pokes at XMB, reboot-recoverable**, and none writes `/dev_flash`.
`[PROVEN-console]` sysmgr_ss pokes persist through the PS2 transition, while LPAR-manager text pokes
(`0x165xxx`) revert (`docs/SPU_AUTH_WALL.md` lines 135–168), so every lever is placed in `sysmgr_ss`.
Remember the standing rule: an optical-opening probe is **not** fail-open — restore the stock
`ps2_netemu.self` and revert every poke before any further ordinary PS2 launch.

### P1 — Read the PS2_NE vs PS2_SW resource-grant flags word; poke if it differs  *(first, cheapest)*

*Rationale.* Q2's "device-resource table" reduces, in this firmware, to the per-record resource-grant
flags word: `[PROVEN-internal]` 3.55 gives all three legacy PS2 profiles `0x1226c` and GameOS
`0x3bf7ee` (`docs/P0H_LV1_ANALYSIS.md` line 152). The 4.93 `PS2_NE` value has never been read. If
netemu's word is a strict subset (missing the ATA/optical bit), that single word is the grant lever, and
it lives in RAM-resident SM data (durable surface).
*Steps.* (1) At XMB, dump the `sysmgr_ss` data region and locate the four LPAR record blocks — anchor on
the known path strings (`/local_sys0/ps2emu/ps2_softemu.self`) and on the 8-byte authority ID
`0x1020000003000001` in either endianness; the grant word sits at a fixed offset from the record base,
the same one that yields `0x1226c` for the SW record. (2) Diff
`PS2_SW` vs `PS2_NE` vs `PS3`. (3) If `PS2_NE` is a subset, poke it to the `PS2_SW` value.
(4) Run the existing region-0 read probe and compare `first8` with the known placeholder
`0x058000339b000000`.
*Success.* `first8 == "CD001"`/`0x0000000000000001` style sector data, or `0x5004/0x46` status ≠ 5.
*Failure mode.* No behavioural change (then the grant is confirmed to be purely construction-order,
and P2/P3 carry the goal). Poking a flags word can enable unrelated devices in that LPAR — keep the
value equal to `PS2_SW`'s, no wider.
*Risk.* Low. Data-only, reboot-recoverable, no drive activity until the probe runs.

### P2 — Reuse `sysmgr_ss`'s own privileged `0x5004` sender for the PS2_NE bd-setup slot  *(answers Q3 on hardware)*

*Rationale.* Q3 says the auth must come from a privileged caller; `[PROVEN-internal]` `sysmgr_ss`'s
teardown path already issues a drive reset through `0x80025a40` → `0x800182f0(4,2)`
(`docs/P0H_LV1_ANALYSIS.md` line 157) and the SM is named by psdevwiki as a `0x5004` user ("LPAR Manager
in HV Process 9 during LPAR 2 loading"). If `sysmgr_ss` contains a `li r4,0x5004` sender, then
redirecting the PS2_NE bd-setup stub `+0x40` to that sender with `r3 = 0x46` is exactly "replicate the
`0x8202` auth for `0x8204`" — inside the authorised process, on the durable surface.
*Steps.* (1) Offline: scan `sysmgr_ss.elf` for `li r4,0x5004` / `li r5,0x5000` pairs and for the
`0x5004` request builder; record the sender VA. (2) Decide the call convention (does it take the op in
`r3`?). (3) If it matches, patch the PS2_NE `+0x40` slot (the stub word at phys `0x118ae8`, currently
`386000004e800020`) into a branch to a small trampoline that sets `r3=0x46` and branches to the sender.
(4) Launch the probe, read `0x5004/0x46` status and region 0.
*Success.* `0x5004/0x46` status leaves 5, or region 0 returns real sectors.
*Failure mode.* Status still 5 → the SPM also gates by LPAR, and the auth can only come from the SLL
load worker (which is exactly what P3 attacks).
*Risk.* Medium: this is the first lever that actively authenticates the drive for the netemu LPAR. Worst
case is the known one — PS2-mode power-off/freeze, recovered by
`python tools/ps3_auto.py recover`. Not fail-open.

### P3 — Run the netemu guest under selector 2 (`0x8202`), with the record image path redirected  *(answers Q4; structural)*

*Rationale.* §4.4: only two RAM-resident things stand between "selector 2" and "netemu runs under the
authenticated profile" — the record's image path and the parameter fix-up. No flash write needed.
*Steps.* (1) At XMB, locate the `PS2_SW` record's path string in `sysmgr_ss` data and overwrite
`ps2_softemu.self` with `ps2_netemu.self\0` (leaving the trailing `f` after the NUL, harmless).
(2) Revert Cobra's VSH patch: restore `0x8202` + `0x4f0` at the two VSH sites (`0xC4E34`/`0xC4E28` CEX,
`0xCA380`/`0xCA374` DEX) — or set Cobra's `condition` for those two entries to false for the run.
(3) In the LV2 hook, before `sys_sm_shutdown`, run Cobra's forward conversion in place on the `0x4F0`
buffer: `buf[8]=3; strcpy(buf+9,"--COBRA--"); memcpy(buf+0x2A, buf+0x118, 6);`
(4) Launch; the probe should auto-return.
*Success.* The netemu probe writes a fresh snapshot from inside a `PS2_SW`-constructed LPAR **and**
`0x5004/0x46` status ≠ 5, or region 0 returns real sectors.
*Failure mode.* Black screen with no snapshot = the guest never started (record not resolved, image
rejected, or the soft profile's memory map is incompatible) — matches the documented rename experiment.
*Risk.* Medium-low: no flash write, but a wrong profile/block can hang PS2 mode; recover with
`ps3_auto.py recover`.

### Deliberately not recommended

* Writing `default.spp` / any `/dev_flash` file — the one hard stop; P3 achieves the same by RAM patch.
* Further pokes of the `0x165xxx` LPAR-manager text — `[PROVEN-console]` they revert at the transition.
* Further pokes of the `+0x30..+0x48` bd-setup stubs, or of `ss_server1`/`ss_server3` dispatch —
  `[PROVEN-console]` all negative; power and setup are necessary, not sufficient.
* Releasing the GameOS `dev_bdvd` hold — `[PROVEN-console]` negative; the de-auth is intrinsic to the
  LPAR takeover.

---

## 8. What remains genuinely unknown

1. The 4.93 `PS2_NE` resource-grant flags word (P1 reads it).
2. Whether SS status `5` means "policy denied" or "drive interface open failed"; the wiki documents
   service IDs, not the status enum.
3. Whether `0x5004/0x02` performs the full authenticate, or only prepares the drive for it (`0x46`
   being the actual authenticate op).
4. Whether a drive session established before the LPAR handoff can survive into LPAR 3 (console says no
   for the GameOS-mount variant; untested for a privileged pre-auth issued immediately before
   `sys_sm_shutdown`).
5. Whether 4.93's SPP still contains a `PS2_SW_LPAR` record (present in 3.55, absent from the wiki's
   3.41 segment list as `PS2_NE`, unreachable from the console without a RAM dump).
6. Whether the `PS2_NE` record is a real `DEFAULT.SPP` segment or hard-coded in `sysmgr_ss`.
7. Whether netemu's guest can run at all in the `PS2_SW` memory map (the documented rename produced a
   black screen, but under `PS2_LPAR`, without the parameter fix-up).

---

## 9. Source register

**Public — psdevwiki (Wayback), with the line numbers used above**

| page | wayback stamp | lines cited |
|---|---|---|
| `PS2_Emulation` | 20260706002933 | 58 (only netemu can't run physical discs), 2688–2730 (LPAR/AUTH table, ability masks), 2725–2727 (bit meanings) |
| `Storage_Manager` | 20260630195623 | 7, 196–242 (`0x5004` semantics + parameter table), 246+ (`0x5005`) |
| `Hypervisor_Reverse_Engineering` | 20260512043631 | 973–976 (per-LPAR repo hv Calls), 1230 (per-LPAR repository), 1274–1280 (buses), 2088–2096 (storage devices), 2106–2119 (region ACL + `ss.laid` + `ios.ata.region0.access` + `0x100000002`), 2129–2135 (region ACL hv calls), 2142–2180 (RBD device), 4283–4287 (SPP → SMs), 4316–4360 (ability bitmask table), 4443 (ability gates SIDs) |
| `Secure_Profile_Loader` | 20260706002839 | 59–112 (segment names + authority IDs) |
| `LV2_Functions_and_Syscalls` | 20260818233001 | 3934–3940 (syscall 379 op table) |
| `Dispatcher_Manager` | 20260722060053 | 2–16 (proc 3, VUART 10 by SLL, DM overwrites LAID, SPM check `0x11001`) |
| `Talk:PS2_Emulation` | 20260705053850 | 180–182 (rename `ps2_netemu`→`ps2_emu`: black screen, no disc activity) |
| `Repository_Nodes` | 20251220062231 | used for repository layout cross-check |

`psdevwiki /ps3/Sysmgr` and `/ps3/Syscall` have **no** Wayback captures (empty CDX response); the
System Manager material was taken from `Hypervisor_Reverse_Engineering` §System Manager instead.

**Public — Cobra / Mamba source**

| file | lines |
|---|---|
| `storage_ext.c` | 2727–2758 (`copy_ps2emu_stage2`), 2761–2771 (`build_netemu_params`), 2817 (`shutdown_copy_params_patched`), 2824 (`0x8202` → `prepare_ps2emu=1`), 2826 (`0x8204` branch), 2842–2848 (optical refusal), 3753–3762 (SW skip, "no optical disc support"), 3782–3801 (scan + `LI(R3,0x29)` pokes) |
| `modulespatch.c` / `.h` | 142–145 / 153–155 (VSH `0x8204`+`0x40` ↔ `0x8202`+`0x4f0`), 30–31 (DEX `0xCA380`/`0xCA374`), 49–50 (CEX `0xC4E34`/`0xC4E28`) |
| `mamba/ps2emu_stage2/gxemu/main.c` | 25–31 (`ps2_disc_auth` → `li r3,0; blr`) |
| `mamba/ps2emu_stage2/netemu/main.c` | 115–184 (`open_iso`/`fstat`/`read` on UFS), 230–266 (`cdvd_read_patched`) |
| `mamba/ps2emu_stage2/common/common.c` | 357–375 (`setup_iso`), 739–790 (`post_process_scsi_cmd_optical`) |

**Project-internal (4.93 dumps decoded by this project — not public sources)**

| doc | content used |
|---|---|
| `docs/P0I_LV1_493_ANALYSIS.md` | selector 4 decode `0x8001bf90` → `0x8001c0a0`; `PS2_NE_LPAR` ctor `0x8001e308`, vtable `0x8003e220`; `+0x78` loader `0x8001dca0` (0x40 bytes); **note the `+0xc0` framing is superseded** |
| `docs/P0H_LV1_ANALYSIS.md` | 3.55 `default.spp` records and paths; selector capability checks; grant flags `0x1226c` / `0x3bf7ee`; `+0x68` poll; teardown reset `0x800182f0(4,2)` |
| `docs/SPU_AUTH_WALL.md` | 0x5004 gateway `0x167d50`; load worker `0x165a14` and branch chain; poke-revert asymmetry; 16-entry vtable geometry and the four bd-setup stubs; all console-negative levers |
| `docs/P0F_SOFTEMU_AND_COBRAUSB.md` | `/dev_flash/ps2emu` listing (no `ps2_softemu.self`) |
| `docs/P0G_SOFTEMU_ANALYSIS.md` | VSH launch branch `0x1abc30` / `0x1abc44` (`0x8202`, `0x4f0`) |
| `docs/P11_BUILD_NOTES.md` | softemu does not switch the drive to PS2 mode from inside the guest |
