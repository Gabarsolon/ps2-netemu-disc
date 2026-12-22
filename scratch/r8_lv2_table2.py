import struct
from pathlib import Path

ROOT = Path(r"C:\Users\remus\ps2-netemu-disc")
elf = (ROOT / "local_only/p16_service_context/lv2_kernel.elf").read_bytes()
def off_of(va):
    return va - 0x8000000000000000 + 0x10000
def q(va):
    return struct.unpack_from(">Q", elf, off_of(va))[0]
def w(va):
    return struct.unpack_from(">I", elf, off_of(va))[0]

base = 0x8000000000303c40 - 379 * 0x18
print("base(stride 0x18) = 0x%x" % base)
for i in range(0, 12):
    va = base + i * 0x18
    print("  [%3d] 0x%08x : %016x %016x %016x" % (i, va, q(va), q(va + 8), q(va + 0x10)))
print("around 379:")
for i in range(376, 384):
    va = base + i * 0x18
    print("  [%3d] 0x%08x : %016x %016x %016x" % (i, va, q(va), q(va + 8), q(va + 0x10)))
print("\nmaybe table actually 8-byte with different base; check words near 0x301880..0x3018e0")
for va in range(0x8000000000301880, 0x80000000003018e0, 8):
    print("  0x%08x : %016x" % (va, q(va)))
