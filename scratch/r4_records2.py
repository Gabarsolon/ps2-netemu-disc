"""Round-4 scan 5: full dump walk for the SPP record block, ACL rows and ability words."""
import struct, re

ROOT = r"C:\Users\remus\ps2-netemu-disc\local_only"
chunks = []
for name, base in (("lv1_mem_100000_300000.bin", 0x100000),
                   ("lv1_mem_300000_700000.bin", 0x300000)):
    chunks.append((base, open(ROOT + "\\" + name, "rb").read()))

def rd(p, n):
    for b0, b in chunks:
        if b0 <= p < b0 + len(b):
            return b[p - b0: p - b0 + n]
    return b""

def find(pat):
    out = []
    for b0, b in chunks:
        for m in re.finditer(pat, b, re.S):
            out.append(b0 + m.start())
    return out

AUTH = struct.pack(">Q", 0x1020000003000001)
hits = find(re.escape(AUTH))
print(f"authority id 0x1020000003000001 occurrences: {len(hits)}")
for h in hits:
    print(f"  phys {h:#x}")

print("\n--- context blocks ---")
for h in hits:
    print(f"\n@ {h:#x}")
    for off in range(-0x20, 0x60, 8):
        raw = rd(h + off, 8)
        v = struct.unpack(">Q", raw)[0]
        asc = "".join(chr(c) if 32 <= c < 127 else "." for c in raw)
        mark = "  <== AUTH" if h == h + off else ""
        print(f"   {h+off:#x} (+{off:+#05x}) {v:#018x} |{asc}|{mark}")

print("\n--- ability masks 0x412265 (PS2_NE) and 0x201226d (legacy) ---")
for v in (0x412265, 0x0201226D, 0x3bf7ee, 0x1226c):
    pat = struct.pack(">I", v)
    hs = find(re.escape(pat))
    print(f"  {v:#x}: {len(hs)} hit(s): {[hex(x) for x in hs[:12]]}")

print("\n--- region 0x12b000..0x12b800 (SPP record block) hex+ascii ---")
for off in range(0, 0x800, 0x10):
    raw = rd(0x12b000 + off, 0x10)
    asc = "".join(chr(c) if 32 <= c < 127 else "." for c in raw)
    if raw != b"\x00" * 0x10:
        print(f"  {0x12b000+off:#x}: {raw.hex()} |{asc}|")