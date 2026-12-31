# PS2 disc-auth traced to the isolated SM, 2026-12-31

Session result: the physical-disc read wall is reached **inside the storage
manager (SM) — the isolated SPU security module** — not at an HV authority
check and not at the drive open. Evidence below, labelled PROVEN / INFERENCE.

## Past the 2026-11-22 power-off wall (PROVEN, console)

The old wall (`docs/DISC_READ_WALL.md`): `lv1_open_device` from the netemu
partition instantly powered the console off. This session's probe build (gate
NOP at netemu TEXT `0xC84`) gets **past** it with no power-off:

- `lv1_open_device` on the storage bus/dev → **success** (`open_device 0 0`).
- `lv1_storage_send_device_command` (248) GET CONFIGURATION (CDB `46 00...`) →
  **success**, status 0, data `0x011c00030010` → current profile `0x0010`
  (plain DVD-ROM, not `0xff61` PS2 DVD).
- So netemu's LPAR **can** reach the drive and run ATAPI inquiry commands.

## Reads are refused; auth calls fail *after* authority (PROVEN, console)

- `lv1_storage_read` (245) sector 16 → status `0x02097200` (check condition,
  sense 9, ASC/ASCQ 72/00), genuine and burned disc alike.
- Raw ATAPI READ(10) (CDB `28 00 ...`) via send_device_command (248), PIO and
  DMA → same `0x02097200`. Switching the read path does not bypass it.
- SM drive auth `0x5004` → retval `0x80008688`.
- SM disc auth `0x5005` → retval `0x16`. Response packet id echoes clean
  `0x5005` (NOT error-tagged), so it was processed, not rejected at the gate.

## The HV ACL authorises netemu (PROVEN, lv1 dump)

The SS/SM authority is a **software ACL in writable HV RAM** at `0x87540+`.
Per-entry layout (`0x30` bytes): `index, count, callerPAID, targetPAID, term,
mask`. The dispatch table at `0x86640` maps service id -> ACL index:

- `0x5004 -> 0x50`, `0x5005 -> 0x51`, `0x5009 -> 0x70`
  (note: `0x15004 -> 0x24` is a different, privileged-class service.)

netemu's program authority id `0x1020000401000001` is listed for exactly
`0x50`, `0x51`, `0x70`. So netemu **is** authorised for `0x5004`/`0x5005`/
`0x5009`. The "authority wall" chased earlier this session was a false alarm
from a mis-aligned read of this table. `0x5004`/`0x5005` therefore fail
**downstream of the ACL**, not at it.

## The reject originates in the isolated SM (PROVEN as far as HV allows)

- `0x80008688` is **never constructed by any instruction** in the whole 16 MB
  lv1 dump: zero `lis`/`ori`/`addi` with immediate `0x8688`.
- It exists only as a **data constant** in the SM dispatcher's status table,
  in the same region as the strings `/proc/partitions/2/vuart/10` (the SS
  channel, port 10) and `laid`.
- Therefore HV **relays** this status; it does not **generate** it. The value
  is produced inside the SM (the isolated SPU crypto/security module) and
  copied into the vuart response.

**Conclusion (PROVEN):** the physical-disc auth is refused inside the isolated
SM/SPU module. HV holds the status code only as a recognised table entry; it
cannot read or patch the logic that emits it. This is the hard boundary.

**Why it fails (INFERENCE, not provable past the SPU):** best explanation is
no PS2 backward-compat hardware on this slim (CECH-25xx has no PS2 EE/GS
silicon) plus Cobra's own flat refusal (`no optical disc support in
ps2_netemu`). The exact reason-text behind `0x80008688` lives in the SPU and
cannot be extracted.

## Live confirmation (PROVEN, console + capture)

Launched the inserted "PlayStation(R)2 Format Disc" via webMAN virtual pad
(`/pad.ps3?cross`). netemu took over (webMAN HTTP `000`), screen went **black**
and stayed black 4+ min with no auto-return; force-recovered (smart-plug AC cut
+ Pico servo). netemu cannot boot the physical disc.

## What this does NOT close

The disc content is still reachable from GameOS (`/dev_bdvd`), so the
extract-to-HDD-ISO route and the "run netemu without the LPAR kexec" idea
(see the plan discussed 2026-12-31) remain open and do not depend on the SM.
