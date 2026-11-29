# Firmware probe 7z v6: direct PS2 authentication request

**PROVEN (console):** v5's 64-byte `0x5004` frame still received the same
broker error `0x18004/5`. Stock netemu and A+B were restored. See
[the v5 result](../../docs/PROBE_7Z_V5_CONSOLE_RESULT.md).
**PROVEN (static PC):** the broker applies an operation-specific permission
check before forwarding. **INFERRED:** that check explains this rejection.
The historical P16 probe received a matching `0x5005` response, status `0x16`.
V6 therefore omits `0x5004` and tries the two `0x5005` requests directly.
**UNKNOWN:** their console result in this startup context.

**PROVEN (console):** v4 returned in 76 seconds and received a 56-byte reply
with unexpected operation `0x18004` to the first `0x5004/0x46` request. The
identity guard stopped both later requests. No PVD was observed. Stock netemu
and A+B RAM values were restored and verified. See
[the v4 result](../../docs/PROBE_7Z_V4_CONSOLE_RESULT.md).

The receiver has a per-request 2-second timebase budget and 200,000-read cap.
It keeps one request outstanding and stops on transport error, incomplete
reply, oversized count, or mismatched identity. Port 10 and the proven v3
polled optical path are retained; there is no receive-ring drain or port 2.

**PROVEN (console):** v3 returned cleanly in 73 seconds. DMA mapped and
commands completed without a guest IRQ claim. READ(10)'s first word remained
INQUIRY data. All three VUART writes were accepted; all immediate reads were
empty. Stock netemu and A+B RAM values were restored and verified. See
[the v3 result](../../docs/PROBE_7Z_V3_CONSOLE_RESULT.md).

**PROVEN (console):** v2 returned in 73 seconds. Device-event connection
succeeded, but guest IRQ 9 connection returned raw `0x1fffffff9` (low word
`-7`, duplicate entry). DMA/read/auth were skipped. Stock netemu and A+B RAM
values were verified restored. See
[the v2 result](../../docs/PROBE_7Z_V2_CONSOLE_RESULT.md).

**PROVEN (console):** 7z returned cleanly in 78 seconds with a fresh snapshot,
but an optical prerequisite declined: no DMA-ready flag, no read, no requests.
Stock netemu and A+B RAM values were restored and verified. See
[the 7z result](../../docs/PROBE_7Z_CONSOLE_RESULT.md). Its source follows the
7z brief: port 10 only, one read per request, after the optical device closes.
**PROVEN (console, 2026-11-29):** the preceding combined 7y test did not return
within 245 seconds and produced no snapshot. Stock netemu was restored and
hash-verified after recovery. See
[the result](../../docs/PROBE_7Y_CONSOLE_RESULT.md) for evidence and limitations.

This optical experiment requires the external A+B live RAM patches. Its local
guards preserve stock behavior on failed prerequisites, but optical/service
calls can still hang or power off. Always restore stock netemu through
`tools/install_netemu.ps1` before another PS2 launch.

## Offline snapshot checks

Run `python -I experiments/netemu_firmware_probe1/test_decode_snapshot.py`.
The tests use synthetic metadata and need no console, firmware, or game data.
Unknown extension versions and populated extension sectors with missing magic
are rejected rather than interpreted as legacy open/close evidence. Extended
snapshots keep their captured read word in `read_first8`; their
`probe_open_signed` is null. Declined allocations have null open/close fields.

**PROVEN (PC, 2026-11-29):** five regression tests passed. Eight saved PC and
console snapshots retained all decoded results except those corrected return
fields. The private comparison receipt is
`local_only/owned_control/decoder_regression_20261129.json`.
**UNKNOWN:** physical TDU boot; this decoder change supplies no new console
read evidence.

## Sequence and owned layout

After the existing allocator/epoch/context checks, the probe enumerates/opens
the optical device, connects its device-event port, allocates/maps DMA, issues INQUIRY and
READ(10) LBA 16, checks the ISO9660 PVD prefix, and closes the device. Only if
open, DMA mapping, and close succeeded does it send these requests:

1. Port 10, `0x5005`, disc type `0x13`.
2. Port 10, `0x5005`, disc type `0x00`.

Both frames have a `0x60`-byte body and total size 112 bytes. There is no
`0x5004` request and the third diagnostic record remains zero.

Requests use softemu FACE framing, SELF authority value `0x1020000401000001` at wire `+0x30`, byte A zero,
and auth retries `0x4b`. For `0x5004`, the sub-operation is a big-endian u64 at
wire offset `0x38`; offset `0x40` is zero. For `0x5005`, its structured payload
starts at `0x38` and retries are a u32 at `0x40`. The service parser review in
[the wire-format note](../../docs/PROBE_7Z_WIRE_FORMAT.md) establishes this
distinction. There is no receive-ring drain or port-2 request.
Each full write permits bounded reads into the remaining receive scratch.
The next request is sent only after the entire correctly identified reply.
An error or timeout preserves the received prefix and stops further requests.
Failed prerequisites skip dependent commands. ATAPI polls have iteration limits.
An individual hypercall can still block. READ(10) precedes these requests, so
this probe cannot establish whether a successful handshake enables later reads.

All dynamic output is in the fresh 8192-byte owned block:

| Offset from allocation | Purpose |
|---|---|
| `0x000..0x0c7` | Existing lease and probe result slots |
| `0x100..0x13f` | ATAPI command |
| `0x140..0x1af` | VUART request |
| `0x200..0x26f` | VUART receive scratch |
| `0x400..0xbff` | Device output (2048 bytes) |
| `0xc00..0xdff` | Second snapshot sector |
| `0x1000` onward | Existing aligned integrity command/data patterns |

Two 4096-byte pages around the device-output buffer are mapped. Every requested
device write targets only that owned buffer. Reply bytes `0x40..0x6f` may arrive
in receive scratch but are never loaded/copied by the CPU or persisted.
Each safe 64-byte reply header is cleared before receiving the next reply.

## Snapshot and decoder

The first sector remains OWNSEC1. Words 62/63 now contain the READ(10) first
eight bytes and full packed transport/completion status. The precreated file
must remain exactly 65536 bytes. Only after a successful 512-byte first-sector
write is the extension written at file offset 512.

The extension is 64 big-endian u64 words:

- Words 0..3: magic/version `0x4f574e375a000005`, actual request count 0..3
  (zero when optical prerequisites failed), matching
  startup boot TB, and `(u32)open_status << 32 | path_flags`.
- Path flags: bit 0 DMA mapped, bit 1 first word changed from INQUIRY,
  bit 2 PVD prefix matched with successful READ(10).
- Three 12-word records follow in request order. Each contains identity
  `(port << 48) | (opcode << 32) | parameter`, packed write status/length,
  packed read status/total length, result, and eight safe header words.
- Result: kind in bits 56..63, flags byte in bits 16..23, status u16 in 0..15.
  Kinds: 1 write error, 2 short write, 3 read error, 4 timeout, 5 wrong reply,
  6 complete reply, 7 oversized read count.
- Words 48..55: `PREQ0001`, call mask, event port, IRQ-event result, IRQ-plug
  result, DMA address, mapping result, close result. Mask bits 0..5 identify
  which calls ran, in that order. Uncalled results are displayed as null;
  zero is retained as a real returned value. The record occupies owned
  `alloc+[0xd80,0xdc0)`, clear of the three request records and integrity data.
  In v3 bit 2 is always clear: the IRQ-plug call is omitted. Normal full
  completion has mask `0x3b`; an uncalled IRQ-plug result is null.

The event-port and DMA wrappers currently retain only the output value, so
their raw hypercall status remains unavailable. IRQ, mapping and close results
retain both the raw value and signed low 32-bit status, matching native word
comparisons. The v2 duplicate result remains readable as raw `0x1fffffff9`
and status `-7`. Earlier snapshot formats remain supported.

Status is read at reply `+0x22`, flags at `+0x38` only when present. Complete
`0x38`-byte `0x5004` replies are accepted. The decoder displays absent flags as
null and preserves the actual length. A missing extension cannot establish
anything about auth or reads.

## Offline commands

```powershell
python -I experiments/netemu_firmware_probe1/build.py
python -I -u experiments/netemu_firmware_probe1/validate_pc.py --allow-jvm
python -I experiments/netemu_firmware_probe1/decode_snapshot.py local_only/firmware_probe1/pc_success_snapshot.bin
```

Generated SELFs, ELFs, audits, PC receipts and snapshots stay in gitignored
`local_only/firmware_probe1/`. Use one pyghidra JVM, with `-Xmx3G`. The model
verifies optical-close-before-VUART order, CPU stores, DMA destination bounds, absence of
key-region CPU loads, snapshot/error behavior and native ABI preservation.
Hypervisor, device, scheduler and UFS behavior remain modeled.

The private console runner is `local_only/run_7z_v6.py`. It uses the proven
installer, backups on both machines, HTTP/wattage liveness, and a stock restore
attempt in `finally`. The observed hang required subsequent recovery and
restoration; `finally` cannot restore flash while webMAN is unreachable.
