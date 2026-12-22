import struct
from pathlib import Path

ROOT = Path(r"C:\Users\remus\ps2-netemu-disc")
elf = (ROOT / "local_only/p16_service_context/lv2_kernel.elf").read_bytes()
# file offset for va: text seg2 base va 0x8000000000003080 off 0x13080 -> delta 0x10000
def off_of(va):
    return va - 0x8000000000000000 + 0x10000

def q(va):
    return struct.unpack_from(">Q", elf, off_of(va))[0]

ENTRY379 = 0x8000000000303c40
base = ENTRY379 - 379 * 8
print("implied table base (index from 0): 0x%x" % base)
print("entries 0..12:")
for i in range(13):
    print("  [%3d] 0x%08x -> 0x%x" % (i, base + i * 8, q(base + i * 8)))
print("entries 180..188:")
for i in range(180, 189):
    print("  [%3d] -> 0x%x" % (i, q(base + i * 8)))
print("entries 370..392:")
for i in range(370, 393):
    print("  [%3d] 0x%08x -> 0x%x" % (i, base + i * 8, q(base + i * 8)))
print("entries 393..402:")
for i in range(393, 403):
    print("  [%3d] 0x%08x -> 0x%x" % (i, base + i * 8, q(base + i * 8)))
# scan for pointer table start: walk backwards while value looks like a text ptr
i = 379
while i > 0:
    v = q(base + (i - 1) * 8)
    if not (0x8000000000000000 <= v < 0x8000000000352230):
        break
    i -= 1
print("first text-pointer index walking back from 379:", i, "value 0x%x" % q(base + i * 8))
