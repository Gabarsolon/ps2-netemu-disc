import struct
from pathlib import Path

# Cobra storage_ext.c live-LV1 patch signatures (big-endian 64-bit)
SIGS = {
    0x409E00702FBE0001: "cobra sig A (li r3,0x29 @ +0x10)",
    0x38800002409C0014: "cobra sig B (li r3,0x29 @ +0x10)",
}
# also hunt the two 32-bit halves and li r3 immediates near 0x5004 checks
HALVES = {
    0x409E0070: "bne-cr7 +0x70",
    0x2FBE0001: "cmpi cr7,r30,1",
    0x38800002: "li r4,2",
    0x409C0014: "bne cr7 +0x14",
    0x38600002: "li r3,2",
    0x3860001E: "li r3,0x1e",
    0x38600029: "li r3,0x29",
}

dumps = [
    (0x100000, r'C:\Users\remus\ps2-netemu-disc\local_only\lv1_mem_100000_300000.bin'),
    (0x300000, r'C:\Users\remus\ps2-netemu-disc\local_only\lv1_mem_300000_700000.bin'),
    (0x700000, r'C:\Users\remus\ps2-netemu-disc\local_only\lv1_mem_700000_800000.bin'),
]

for base, path in dumps:
    d = Path(path).read_bytes()
    print(f"\n### {path} base={base:#x} size={len(d):#x}")
    # 64-bit sig scan
    for off in range(0, len(d)-8, 4):
        v = struct.unpack_from('>Q', d, off)[0]
        if v in SIGS:
            print(f"  [SIG64] {base+off:#010x} = {v:#018x}  {SIGS[v]}")
    # 32-bit half scan (count, show first few per half)
    counts = {k:0 for k in HALVES}
    first = {k:[] for k in HALVES}
    for off in range(0, len(d)-4, 4):
        w = struct.unpack_from('>I', d, off)[0]
        if w in HALVES:
            counts[w]+=1
            if len(first[w])<6: first[w].append(base+off)
    for k,name in HALVES.items():
        if counts[k]:
            locs=" ".join(f"{a:#x}" for a in first[k])
            print(f"  [W32] {k:#010x} {name:16} n={counts[k]:4}  {locs}")
