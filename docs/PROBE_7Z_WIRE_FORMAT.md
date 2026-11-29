# Probe 7z request-field correction (2026-11-29)

**PROVEN (static PC analysis):** the `0x5004` sub-operation is a big-endian
u64 at wire offset `0x38`. The preceding 7y source and inherited 7z changes put
it at `0x40`, leaving the field consumed by the service zero. **UNKNOWN:** the
effect of this correction on physical TDU reads; no console result follows
from the PC models.

The reviewed firmware is the existing 4.93 `ss_server1.elf` under
`local_only/analysis/p0i/modules/`. Ghidra review output is private at
`local_only/7z_wire_format_review.txt`; one exclusive JVM used `-Xmx3G`.

The `0x5004` vtable at `0x80058718`, method `+0x10`, selects parser
`0x8001cd54`. That parser calls common-header parser `0x8003d4fc`, then
`0x8003d144`, which returns `0x28`. It loads a u64 from the message-body
pointer plus `0x28` into object `+0x38`. The FACE envelope occupies the first
`0x10` wire bytes, so this is wire `0x38`. Executor `0x8001e760` passes that
object field to `0x800207e8` (or handles the special value `0x5a`). Serializer
`0x8001cdb8` uses the same body offset, independently confirming the layout.

The `0x5005` parser `0x8001cc18` instead retains a pointer to the structured
payload at the same body offset. Its byte parameters at wire `0x38/0x39`
and u32 retries at `0x40` retain their existing layout.

`vuart_auth` now sends `0x5004/0x46` with u64 `0x46` at `0x38` and zero at
`0x40`. The `0x5005` frames are unchanged. The compiled-PPC transport model
reads the corrected field and also checks the exact request sequence. The
earlier PC pass used a model with the same incorrect offset as the payload;
it proved local memory/ABI behavior, not a correct service request.

**PROVEN:** no probe SELF was installed during this parser review. A+B live
RAM values were restored and read-back verified stock; the installed netemu
hash was stock. **UNKNOWN:** whether `0x5004/0x46` will complete in this guest
partition or enable any later READ(10). The diagnostic still reads the sector
before sending these requests, so it cannot establish the latter.
