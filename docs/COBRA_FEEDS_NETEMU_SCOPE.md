# Scope: get PS2 disc sectors into the netemu, 2026-11-27

After probes 7q-7u proved the netemu partition can issue ATAPI commands and read
drive **metadata** (GET CONFIGURATION=DVD-ROM, READ CAPACITY=real capacity) but
**READ(10) returns SUCCESS + 0 bytes** (the PS2-disc content gate,
docs/FIRMWARE_ROUTE_READ_CORRECTION.md), this scopes how to actually get disc
content to the emulator.

## Why READ(10) returns no content (root cause)

P0F_SOFTEMU_AND_COBRAUSB.md + CobraUSB symbols: **every PS2 emulator has a
`ps2_disc_auth` function, EXCEPT the netemu has none of the ATAPI /
device-command / disc-auth symbols.** softemu (3.55) symbols:
- `cdvd_send_device_command` 0x88B9C
- `cdvd_send_atapi_command` 0x88C88
- `ps2_disc_auth` 0x8B2BC
- UFS read/open/close/fstat, TOC

The drive serves metadata but withholds user-sector content until a PS2-specific
**disc authentication** handshake runs. The netemu never performs it (no such
code), so READ(10) silently returns 0 bytes. softemu DOES perform it and reads
physical PS2 discs (owner's video: softemu 4.01 on a slim played physical PAL
discs).

## Two routes to feed sectors

### Route A (RECOMMENDED): port softemu's disc-auth into the netemu probe
The netemu probe (firmware_probe1) already sends ATAPI via
`lv1_send_device_command` and gets metadata back. The ONLY missing piece is the
auth command sequence the drive expects before READ(10). softemu's
`ps2_disc_auth` (0x8B2BC) + `cdvd_send_atapi_command` (0x88C88) contain exactly
that sequence (CDBs / challenge-response). Reverse them from the decrypted ELF
(`local_only/fw355/out/ps2_softemu.elf`), replay the same CDBs from the netemu
probe before READ(10), then re-test whether READ(10) delivers content. This is
the direct "straight from the drive" path and keeps all work inside the netemu
partition (no LV2/Cobra dependency during PS2 mode).

### Route B: external sector source (Cobra / HDD / network)
"Cobra-feeds-netemu" literally (Cobra serving `/dev_bdvd` to netemu during play)
is blocked: at PS2 launch LV2/GameOS is torn down for `PS2_NE_LPAR`, so Cobra is
not running to serve reads; in PS2 mode only HDD and network are reachable
(DISC_READ_WALL.md). The non-firmware fallback is to stage the disc to an
HDD/network ISO and launch that through the netemu's proven UFS file path
(`0x1ed5cc`) / dispatcher `0x1359d4` (context byte +0x32 picks UFS vs Cobra
container) — but that is a copy, against the "straight from drive" goal. Keep as
fallback only.

## Decompile findings (softemu 3.55, local_only/softemu_auth_decomp.txt + _callers.txt)

- `ps2_disc_auth` (0x8B2BC) builds an internal CDVD message (magic `0xface`,
  type `0x5000`/`0x5005`, params at +0x38/+0x39/+0x40) and enqueues it via
  `FUN_00042c74(10, block, 0x70)`. `0x42c74` is a tiny `syscall(1)` enqueue loop,
  NOT the ATAPI itself.
- Caller `FUN_0022130c` is the **PS2 disc auth** logic: `ps2_disc_auth(handle, 0,
  arg, 0x4b)` -> command **0x4b**. It then reads a reply whose status byte (+0x38)
  bits 4/2/1 flag which **16-byte key regions** (+0x40/+0x50/+0x60) the drive
  returned, byte-reverses 8-byte chunks, and **XOR de-transforms 5 bytes of each
  key region with a TBLr (time-base) derived byte**. This is a **cryptographic
  disc-key exchange**, i.e. the PS2 copy-protection auth.
- `cdvd_send_atapi_command` (0x88C88) / `cdvd_send_device_command` (0x88B9C) are
  the transport (LV1 `syscall(1)` send + `syscall(0)` poll, LV1 248 class). The
  auth (0x4b) does NOT go through a raw 248 ATAPI CDB; it is the softemu's
  internal CDVD command processed by a worker that talks to LV1 / **ss_server3
  secure module** (which holds the disc keys; the ss_server3 "PS2 Drive Auth"
  sites 0x165B54/0x165CD0 found in LV1 are this).

## Why the netemu can't just replay it (PROVEN + INFERRED)

- Metadata ATAPI commands via LV1 248 WORK from the netemu partition (INQUIRY,
  GET CONFIGURATION=DVD, READ CAPACITY) — PROVEN (7r-7u).
- READ(10) media content is withheld (SUCCESS + 0 bytes) because no PS2 disc
  auth was performed — PROVEN (7u). ss_server3 being STOCK does not help: the
  netemu never TRIGGERS the auth (7s/7u with A+B stock identical).
- The auth is a secure key exchange done by ss_server3, not a replayable raw
  ATAPI CDB. INFERRED: the netemu cannot perform it without the softemu's CDVD
  auth subsystem and/or the secure module's keys.

## Options (honest)

- **A. Reproduce the LV1 secure disc-auth call from the netemu** — requires
  finding the exact LV1 hypercall the softemu worker issues for command 0x4b and
  whether it needs secure-module keys. Deep; possibly blocked by key access.
- **B. Run ps2_softemu itself** (it already auths + reads physical PS2 discs) —
  hurdle: the obtained softemu is 3.55-signed; the console is 4.93. Version /
  signature acceptance under Cobra is UNKNOWN.
- **C. Stage disc -> HDD ISO, launch via netemu's proven UFS path** — works but
  is a copy, against the "straight from drive" goal. Fallback only.

## Feasibility verdict: Route A is feasible in principle (PROVEN by decompile)

The softemu CDVD handlers (0x88e94..0x89e40, local_only/softemu_cdvd_handlers.txt)
build **standard ATAPI CDBs and send them via LV1 248** (`cdvd_send_atapi_command`
0x88C88 / `cdvd_send_device_command` 0x88B9C) — the SAME channel the netemu probe
already uses (`lv1_send_device_command`). Confirmed CDBs seen: `0x46` GET
CONFIGURATION, `0xBB` SET CD SPEED, `0x1b` START STOP UNIT, READ TOC (0x400 /
0x810-byte replies). So the auth is not locked behind a secure-only channel; it
is ultimately ATAPI-over-248, replayable from the netemu once the exact auth CDB
is known.

## Execution roadmap (Route A)

1. **Find the auth CDB.** Trace the CDVD worker that dequeues the `0xface`
   message and dispatches command code 0x4b (block +0x40); read the CDB bytes it
   builds before `cdvd_send_atapi_command`. Also capture the PS2-DVD **sector
   read** CDB the softemu uses (it may be a vendor read, not plain READ(10) 0x28
   — that alone could explain 7u's READ(10) SUCCESS+0 bytes).
2. **Build probe 7v.** Issue, from the netemu partition via the proven
   `run_atapi` (LV1 248), the softemu's drive-setup sequence (START STOP 0x1b ->
   GET CONFIG 0x46 -> SET CD SPEED 0xBB) then the auth CDB (0x4b-equivalent),
   then the softemu's sector-read CDB. Capture the reply (key regions) and
   whether sector content now returns (byte0=0x01 "CD001" at LBA 16), with the
   LBA-variance + buffer-leftover controls from 7t/7u.
3. **If content returns:** wire this read into the netemu CDVD path
   (dispatcher 0x1359d4 / UFS reader 0x1ed5cc) so the emulator sources sectors
   from the drive. If the auth needs a key fed BACK to the drive or software
   sector-decrypt (the TBLr XOR de-transform in FUN_0022130c), port that too.

Open risk: the auth may still require the secure module's per-disc key that only
ss_server3 holds; 7v will show empirically whether the raw CDB sequence makes the disc readable
content or returns an auth/again status.

## Extracted softemu ATAPI command set (PROVEN by disasm, local_only/softemu_region_asm.txt)

The softemu CDVD handlers (0x88c88..0x8a000) build these CDBs and send via LV1
248 (`cdvd_send_atapi_command` 0x88C88):
- `0x1b` START STOP UNIT (spin up) — 0x88e60, 0x89bbc
- `0x43` READ TOC — 0x8906c (0x400-byte reply, BCD track conversion)
- `0x46` GET CONFIGURATION — 0x893e0, 0x89d18 (device type: 0xff61 PS2 DVD -> 0x14)
- `0x2b` (SEEK/read-position, 32-bit LBA in CDB bytes 2-5) — 0x88f10
- `0xAD` READ DVD STRUCTURE — 0x892d4 (format in byte7 = 0x00/0x04, layer in
  byte6, 0x810-byte reply = DVD physical format / **copyright/disc-key structure**)
- `0xBB` SET CD SPEED — 0x89cb8 (via `cdvd_send_device_command` 0x88B9C)

`0xAD` READ DVD STRUCTURE with a key/copyright format code is the most likely
disc-key read (returns the 16-byte key regions the auth caller FUN_0022130c
de-transforms). The sector **data** read CDB and the exact command-0x4b mapping are
still behind the softemu's computed-jump dispatch table (Ghidra did not resolve
it; refs to the handlers are neither CALL nor DATA).

## Probe 7v result (PROVEN console, local_only/snap_7v.bin): simple replay does NOT make the media readable

7v added READ DVD STRUCTURE (0xAD fmt 0x01, copyright/key) before READ(10).
Result `w1=0x10000d`: READ(10) STILL delivered 0 bytes (leftover=1), `copyright=0`
(CPM=0 -> no CSS, consistent with PS2 media), `prof16=0x10` DVD, `cap_lba!=0`,
`st_dma=0`, sense=0. So **reading the disc-key / copyright structure does not
read media content.** The content gate is NOT CSS and NOT a readable-key thing;
it needs the actual secure PS2 disc-auth handshake (cmd 0x4b -> ss_server3 secure
module + disc keys), which is NOT a replayable ATAPI CDB from the netemu
partition.

**Route A as plain ATAPI is blocked, BUT the auth is a VUART message — Route A'
revives.** Disasm of the softemu send/reply primitives (local_only/
softemu_send_asm.txt):
- `0x42c74` send: `li r11,0xa3; sc 1` = **lv1_write_virtual_uart (163)**, args
  (port=10, block, 0x70).
- `0x42d14` reply: `li r11,0xa2; sc 1` = **lv1_read_virtual_uart (162)**.

So `ps2_disc_auth` does NOT do the crypto itself and does NOT use raw 248 ATAPI.
It **sends a VUART message (magic 0xface, cmd 0x4b, 0x70 bytes) to the system
manager**, which performs the drive auth with the disc keys and replies. The keys
live in sysmgr/ss_server3, not in the emulator. The emulator only asks.

**Why porting is feasible:** the netemu already uses VUART (guest wires VUART 2
for its own sysmgr comms, DISC_READ_WALL.md). So the netemu CAN issue
lv1_write/read_virtual_uart. Porting the auth ~= make the netemu send the same
0xface/0x4b auth message over VUART to the sysmgr port; sysmgr (present on 4.93)
does the auth and the drive becomes readable. My earlier "needs keys the netemu can't
access" was WRONG — the keys are in sysmgr, reachable by VUART.

Remaining unknowns (testable): the exact VUART port/channel of the auth service
(softemu used port 10 for the send arg; the netemu's sysmgr VUART is 2), the
3.55->4.93 message-format compatibility, and whether sysmgr auths the drive for
the netemu partition's session.

## Probe 7w (next build): replay the auth VUART message from the netemu

Add `lv1_write_virtual_uart` (163) and `lv1_read_virtual_uart` (162) stubs to the
probe. Build the softemu's 0x70-byte auth block (0xface, 0x5000/0x5005, cmd 0x4b),
write it over VUART to the sysmgr port, read the reply, then READ(10) LBA 16 and
check for content. This is the concrete test of Route A' (VUART auth).

Superseded note: paths B (run softemu) and C (HDD ISO) remain as fallbacks, but
Route A' (VUART auth replay) is now the recommended direct path.

## Precise remaining RE target (superseded by 7v for Route A; kept for reference)

Work out the softemu CDVD command dispatch: the command code (block +0x40, e.g.
0x4b) selects a handler via a computed branch near the worker that reads globals
-0x5858/-0x5848/-0x5830. Either (a) force-disassemble + define the worker and
read its jump/switch, or (b) empirically in probe 7v send the extracted setup
sequence (0x1b -> 0x43 -> 0x46 -> 0xAD key-format) then READ(10) / a candidate
PS2 read, and observe whether the content becomes readable. 7v is the next build.


## Probe 7y update (2026-11-29)

**PROVEN (PC):** auth-before-open probe, full status/flags parsing, short replies,
safe header capture and owned device-output bounds passed 206 PPC cases.
**PROVEN (console):** the combined port-10/port-2 run did not return in 245 s;
no fresh snapshot was written. Stock netemu and A+B were restored and verified.
**UNKNOWN:** the failing operation, auth status, and whether READ(10) ran.
See [PROBE_7Y_CONSOLE_RESULT.md](PROBE_7Y_CONSOLE_RESULT.md).

The earlier claims that missing auth definitively causes empty READ(10), or
that this route requires inaccessible keys, remain **INFERRED / UNKNOWN**.
Metadata success and absent content are measurements; their exact cause is
not settled by them or by 7y's missing telemetry. Keep the secure-service
identity/routing caveats from P16/P17 when selecting the next discriminator.
