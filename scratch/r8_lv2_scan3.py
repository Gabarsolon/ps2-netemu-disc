import struct
from pathlib import Path

ROOT = Path(r"C:\Users\remus\ps2-netemu-disc")
elf = (ROOT / "local_only/p16_service_context/lv2_kernel.elf").read_bytes()
p = (0x10000, 0x8000000000000000, 0x352230)
off, base, size = p
data = elf[off:off + size]

print("--- words with low16 in {8202,8204} ---")
for i in range(0, len(data) - 4, 4):
    w = struct.unpack_from(">I", data, i)[0]
    imm = w & 0xFFFF
    if imm in (0x8202, 0x8204):
        print("  0x%08x  %08x  op=%d" % (base + i, w, w >> 26))

# how many 8-byte pointers into text inside data sections (syscall table candidates)
print("\n--- pointer table candidates (>=64 consecutive text pointers) ---")
for name, o, b, sz in (("s3", 0x2e60c0, 0x80000000002d60c0, 0x26ac4),
                       ("s5", 0x30cc10, 0x80000000002fcc10, 0x6760),
                       ("s6", 0x313370, 0x8000000000303370, 0x44838),
                       ("s7", 0x357bb0, 0x8000000000347bb0, 0xa680),
                       ("s8", 0x362280, 0x8000000000352280, 0x16ce0)):
    d = elf[o:o + sz]
    run = 0
    start = None
    best = (0, None)
    for i in range(0, len(d) - 8, 8):
        v = struct.unpack_from(">Q", d, i)[0]
        if 0x8000000000000000 <= v < 0x8000000000352230:
            if run == 0:
                start = i
            run += 1
            if run > best[0]:
                best = (run, start)
        else:
            run = 0
    print("  %s: longest run=%d at vaddr 0x%x" % (name, best[0], (b + best[1]) if best[1] is not None else 0))
