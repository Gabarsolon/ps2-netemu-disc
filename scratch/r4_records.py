"""Round-4 scan 4: decode the PS2_SW_LPAR / PS2_NE_LPAR SPP records in the LV1 dump."""
import struct, re

ROOT = r"C:\Users\remus\ps2-netemu-disc\local_only"
chunks = []
for name, base in (("lv1_mem_100000_300000.bin", 0x100000),
                   ("lv1_mem_300000_700000.bin", 0x300000)):
    chunks.append((base, open(ROOT + "\\" + name, "rb").read()))

def rd(phys, n):
    for base, b in chunks:
        if base <= phys < base + len(b):
            return b[phys - base: phys - base + n]
    return None

SW = 0x12b210
NE = 0x12b500
SZ = 0x2f0      # distance between the two records

def desc(name, rec):
    print("=" * 78)
    print(f"{name}  record base phys {rec:#x}   (record stride observed = {SZ:#x})")
    print("=" * 78)
    for off in range(0, 0x120, 8):
        raw = rd(rec + off, 8)
        v = struct.unpack(">Q", raw)[0]
        v32 = struct.unpack(">I", raw)[0]
        asc = "".join(chr(c) if 32 <= c < 127 else "." for c in raw)
        note = ""
        if v == 0x1020000003000001: note = " <== PS2 authority id"
        if v == 0x3700000000000000: note = " <== flags/type 0x37"
        print(f"  +{off:#05x}  {v:#018x}  u32={v32:#010x}  |{asc}|{note}")
    print()
    # strings inside / after the record
    for off in range(0x60, SZ, 8):
        raw = rd(rec + off, 0x18)
        asc = "".join(chr(c) if 32 <= c < 127 else "." for c in raw)
        if "ps2_" in asc or "self" in asc or "/" in asc:
            print("  str +%#05x: %r" % (off, raw.split(b"\x00")[0][:40]))

desc("PS2_SW_LPAR", SW)
desc("PS2_NE_LPAR", NE)

print("=" * 78)
print("Word-by-word diff  (SW record - NE record)")
print("=" * 78)
for off in range(0, SZ, 4):
    a = struct.unpack(">I", rd(SW + off, 4))[0]
    b = struct.unpack(">I", rd(NE + off, 4))[0]
    if a != b:
        print(f"  +{off:#05x}  SW={a:#010x}  NE={b:#010x}")

print("=" * 78)
print("Tail bytes after each path string (NUL padding check)")
print("=" * 78)
for rec, lbl in ((SW, "SW"), (NE, "NE")):
    for off in range(0, SZ, 1):
        b = rd(rec + off, 32)
        i = b.find(b"ps2_")
        if i >= 0:
            j = b.find(b"\x00", i)
            print(f"{lbl} path at +{off:#x} phys {rec+off:#x}: {b[i:j].decode()}  "
                  f"(len {j-i}), following bytes: {b[j:j+8].hex()}")