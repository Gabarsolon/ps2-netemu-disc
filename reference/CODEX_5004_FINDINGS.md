# 0x5004 drive media-identification handler — decode findings

Source: `local_only/analysis/p0i/modules/ss_server1.elf` (firmware 4.93, PPC64
BE). Decompiled via pyghidra (Codex run 2026-11-29, raw decomp in
`local_only/codex_5004_*.jsonl`; Codex's own writeup was blocked by its content
filter, so this is harvested by hand from the raw decompilation). All findings
are INFERRED from decompilation unless marked PROVEN by the console probe.

## Routing

`FUN_8001e760` (op 0x5004 executor) branches on the request sub-operation u64
at object `+0x38` (= wire `+0x38`):

```c
if (request[+0x38] == 0x5a)  result = FUN_80020bc8(ctx);        // status-read path
else                         result = FUN_800207e8(ctx, subop); // drive-work path
result -> request[+0x18];
```

- **Sub-op 0x5A** → `FUN_80020bc8`: lightweight. Calls `FUN_80020b70`, then
  `func_322f4(global, &status)` with a 0xffff-initialised status word, logs,
  returns 0. It READS a cached drive/auth status; it does not drive the
  interface. The "GameOS returns 0x5A" observation is consistent with this
  being a status-query sub-op, not the auth itself.
- **All other sub-ops** (0x1e, 0x8d, 0x29, 0x04, 0x46, 0x52, 0x2b, 1..4) →
  `FUN_800207e8`, the heavy handler that opens and commands the physical drive
  interface.

## FUN_800207e8 (sub-op 0x46 = media identification / auth)

Structure:

1. `FUN_80037b68()` — queries the "sys"/"boot"/"gos" identity string (side
   effect only; return discarded).
2. Guard: `FUN_8001eb68` and `FUN_8001eb0c`. These read lazily-cached globals
   (c000e310/e318 and c000e300/e308, filled by `func_370f8`/`func_36f74`).
   They are **drive/media-state caches (disc-type flags), not a caller-identity
   or partition check.** If either is already set, the handler short-circuits
   (for 0x46 it returns 0).
3. Otherwise it runs the real sequence against the drive interface:
   - `FUN_8001ee28` — drive media-status poll. Interprets drive codes 0x23a00
     (ready), 0x62900/0x62800 (media changed), 0x23000 (→0x17), 0x20401.
     Returns 0 / 0xd / 0x10 / 0x17.
   - `FUN_8001f0e4(param, retry)` — builds a 0x3c-byte drive command block
     (type 0x12, …) and issues it to the drive interface. For 0x46 the retry
     budget is 0x14 (others 0x4b). If this fails and sub-op == 0x46, the
     handler returns **0x19 (25)**.
   - On drive-open/busy failure the loop logs **"HW: drive interface is busy"**
     and **"drive interface open() failed"** (string table slots c000e4c8 /
     c000e4d0) and returns a small status (3 / 10).

Return values seen for 0x46: 0 (cached/short-circuit), 0x19 (command failed),
10 (open failed / loop exhausted), or the result of `FUN_8001ea40(param,0x46)`
on success.

## Why the guest fails and GameOS succeeds — PROVEN by probe 7z (2026-11-29)

Guest console result: sub-op 0x46 → 0x38-byte reply, status word 0x0005,
`+0x10`=0x00018004, `+0x20`=0x0000000580008688. Sub-op 0x5005/0x13 and
0x5005/0x00 → status 0x0016, flags 0 (no disc key).

The handler has **no request field, caller-id, or partition gate** that a
different caller could satisfy. Every branch that can withhold the result keys
off **drive-interface operations** (open / status poll / command), driven by
`ee28` / `f0e4` against the physical drive. The guest's 0x46 fails because its
drive-interface open/command fails — the interface is owned by the main OS
(GameOS) session that mounts `dev_bdvd`. This matches, and is caused by, the
same device-assignment reality as the storage_read / ATAPI `-6` wall.

## Consequence for the project

- **Self-auth from the netemu guest via these 0x5004/0x5005 VUART ops is a dead
  end.** No reachable request shape makes the guest's 0x46 complete, because the
  blocker is drive-interface ownership, not a permission bit in the message.
- **Pursue the GameOS→netemu bridge.** The main OS owns the drive interface and
  can run the 0x5004 handshake and read sectors. Open question to test next:
  does drive authentication persist as a drive-side latch, so that after the
  main OS authenticates the disc, the netemu guest's own READ(10) (which already
  completes, only returning empty today) then returns real sector content? If
  yes, the bridge is: main OS authenticates + optionally pre-reads, netemu
  reads. If no, the main OS must hand sectors to netemu through a shared buffer
  / HDD.

## Addresses to re-check

executor `0x8001e760`; drive handler `0x800207e8`; status-read `0x80020bc8`
(→`0x80020b70`, `0x800322f4`); guards `0x8001eb68`/`0x8001eb0c`
(→`0x800370f8`/`0x80036f74`); drive poll `0x8001ee28` (→`0x8001ed4c`); drive
command `0x8001f0e4`; success `0x8001ea40`; identity `0x80037b68`.
