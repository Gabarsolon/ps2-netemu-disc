"""Round-4 scan 3: search the live LV1 RAM dumps for sysmgr_ss data structures.

Dumps: local_only/lv1_mem_100000_300000.bin  (phys 0x100000 .. 0x300000)
       local_only/lv1_mem_300000_700000.bin  (phys 0x300000 .. 0x700000)
"""
import struct, re, sys

ROOT = r"C:\Users\remus\ps2-netemu-disc\local_only"
chunks = []
for name, base in (("lv1_mem_100000_300000.bin", 0x100000),
                   ("lv1_mem_300000_700000.bin", 0x300000)):
    b = open(ROOT + "\\" + name, "rb").read()
    chunks.append((base, b))
    print(f"{name}: {len(b):#x} bytes, phys {base:#x}..{base+len(b):#x}")

def find(pattern, limit=40):
    out = []
    for base, b in chunks:
        for m in re.finditer(pattern, b, re.S):
            out.append(base + m.start())
            if len(out) >= limit: return out
    return out

def rd(phys, n):
    for base, b in chunks:
        if base <= phys < base + len(b):
            return b[phys - base: phys - base + n]
    return None

print("\n=== ASCII: ps2emu / softemu / netemu / local_sys0 ===")
for pat in (rb"ps2emu", rb"softemu", rb"netemu", rb"ps2_", rb"/local_sys0", rb"ps2hwemu",
            rb"ps2gxemu", rb"local_sys0/ps2emu"):
    hits = find(pat, 20)
    print(f"{pat}: {len(hits)} hit(s)")
    for h in hits[:20]:
        s = rd(h, 64)
        s = s.split(b"\x00")[0][:56]
        print(f"   phys {h:#x}  {s!r}")

print("\n=== authority id 0x1020000003000001 (BE 8 bytes) ===")
for h in find(rb"\x10\x20\x00\x00\x03\x00\x00\x01", 30):
    ctx = rd(h - 8, 0x30)
    print(f"   phys {h:#x}: {ctx.hex()}")

print("\n=== TOC-shaped regions: runs of BE u64 in 0xc0000000..0xc000e000 ===")
def scan_toc_runs(base, b):
    runs = []
    cur = None
    for off in range(0, len(b) - 8, 8):
        v = struct.unpack_from(">Q", b, off)[0]
        if 0xc0000000 <= v < 0xc000e000:
            if cur is None:
                cur = [base + off, base + off, 1]
            else:
                cur[1] = base + off
                cur[2] += 1
        else:
            if cur and cur[2] >= 8:
                runs.append(tuple(cur))
            cur = None
    if cur and cur[2] >= 8:
        runs.append(tuple(cur))
    return runs
for base, b in chunks:
    for r in scan_toc_runs(base, b):
        print(f"   run phys {r[0]:#x}..{r[1]:#x}  ({r[2]} entries)")

print("\n=== 'lparmgr : unload guestos...' / other sysmgr strings ===")
for pat in (rb"unload guestos", rb"destructing partition", rb"Authenticate", rb"bd-drive"):
    for h in find(pat, 10):
        s = rd(h, 80).split(b"\x00")[0][:70]
        print("   phys %#x: %r" % (h, s))