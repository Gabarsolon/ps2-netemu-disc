import struct
from pathlib import Path

ROOT = Path(r"C:\Users\remus\ps2-netemu-disc")
elf = (ROOT / "local_only/p16_service_context/lv2_kernel.elf").read_bytes()

tables = (("s5", 0x30cc10, 0x80000000002fcc10, 0x6760),
          ("s7", 0x357bb0, 0x8000000000347bb0, 0xa680),
          ("s8", 0x362280, 0x8000000000352280, 0x16ce0))
for name, o, b, sz in tables:
    d = elf[o:o + sz]
    hits = []
    for i in range(0, len(d) - 8, 8):
        v = struct.unpack_from(">Q", d, i)[0]
        if 0x800000000000a800 <= v < 0x800000000000ac00:
            hits.append((b + i, i // 8, v))
    print(name, "entries pointing into 0xa800..0xac00:", hits[:10])
