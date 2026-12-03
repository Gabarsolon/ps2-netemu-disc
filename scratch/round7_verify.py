#!/usr/bin/env python3
"""Round-7 P3 verification (read-only, offline). Confirms:
1. PS2_SW / PS2_NE LPAR record strings in local_only/lv1_mem_100000_300000.bin (base 0x100000)
2. vsh_493.elf segments + 0x8202/0x8204/0x4F0/0x40 selector sites + ps2tonet site shape
"""
import struct
from pathlib import Path

ROOT = Path(r"C:\Users\remus\ps2-netemu-disc")

# ---------- 1. LV1 dump LPAR records ----------
LV1_BASE = 0x100000
blob = (ROOT / "local_only/lv1_mem_100000_300000.bin").read_bytes()
print("LV1 dump size:", len(blob), "covers phys 0x%x..0x%x" % (LV1_BASE, LV1_BASE + len(blob)))


def lv1rd(phys, n):
    off = phys - LV1_BASE
    if off < 0 or off + n > len(blob):
        return None
    return blob[off:off + n]


print("\n--- PS2_SW / PS2_NE record area (phys 0x12b200..0x12b600) ---")
region = lv1rd(0x12b200, 0x400)
for anchor in (b"PS2_SW_LPAR", b"PS2_NE_LPAR", b"ps2_softemu.self", b"ps2_netemu.self",
               b"/local_sys0/ps2emu", b"PS2_LPAR", b"PS2_GX_LPAR"):
    idx = region.find(anchor)
    if idx >= 0:
        phys = 0x12b200 + idx
        end = region.find(b"\x00", idx)
        print("  %-24s @ phys 0x%06x  full=%r" % (anchor.decode(), phys, region[idx:end if end >= 0 else idx + 40]))

print("\n--- authority id 0x1020000003000001 occurrences in 0x12b000..0x12b800 ---")
aid = bytes.fromhex("1020000003000001")
for i in range(0, len(region) - 8):
    if region[i:i + 8] == aid:
        print("  @ phys 0x%06x" % (0x12b200 + i))

print("\n--- ability words (round6 claims: 0x12b36c / 0x12b65c) ---")
for a in (0x12b36c, 0x12b65c):
    w = lv1rd(a, 4)
    print("  0x%06x = %s" % (a, w.hex() if w else "OUT OF DUMP"))

print("\n--- record words around 0x12b238 (SW path ptr area) ---")
for a in range(0x12b210, 0x12b260, 4):
    w = lv1rd(a, 4)
    print("  0x%06x = %s" % (a, w.hex() if w else "??"))

# ---------- 2. vsh_493.elf ----------
print("\n=== vsh_493.elf ===")
vsh = (ROOT / "local_only/vsh_493.elf").read_bytes()
print("size:", len(vsh))
assert vsh[:4] == b"\x7fELF"
e_phoff, = struct.unpack_from(">Q", vsh, 0x20)
e_phentsize, e_phnum = struct.unpack_from(">HH", vsh, 0x36)
segs = []
for i in range(e_phnum):
    off = e_phoff + i * e_phentsize
    p_type, p_flags, p_offset, p_vaddr, p_paddr, p_filesz, p_memsz, p_align = struct.unpack_from(">IIQQQQQQ", vsh, off)
    if p_type == 1:
        segs.append((p_vaddr, p_filesz, p_offset, p_memsz, p_flags))
        print("  PT_LOAD vaddr=0x%08x filesz=0x%06x memsz=0x%06x off=0x%06x flags=%d" % (p_vaddr, p_filesz, p_memsz, p_offset, p_flags))


def vaddr_to_off(va):
    for v, fsz, off, msz, fl in segs:
        if v <= va < v + fsz:
            return off + (va - v)
    return None


print("\n--- selector immediates in vsh text (0x8202 / 0x8204 / 0x4f0 / 0x40) ---")
text = [s for s in segs if s[4] & 1]
pat_counts = {"38608202": 0, "64638204": 0, "38608204": 0, "38a004f0": 0, "38a00040": 0, "38a004f0b": 0}
hits = []
for v, fsz, off, msz, fl in text:
    data = vsh[off:off + fsz]
    for i in range(0, len(data) - 4, 4):
        w = struct.unpack_from(">I", data, i)[0]
        hexi = "%08x" % w
        va = v + i
        if hexi == "38608202":
            hits.append(("li r3,0x8202", va, hexi))
        elif hexi == "64638204":
            hits.append(("ori r3,r3,0x8204", va, hexi))
        elif hexi == "38608204":
            hits.append(("li r3,0x8204", va, hexi))
        elif hexi == "38a004f0":
            hits.append(("li r5,0x4f0", va, hexi))
        elif hexi == "38a00040":
            hits.append(("li r5,0x40", va, hexi))
for kind, va, h in hits:
    print("  %-16s vaddr 0x%08x  word %s" % (kind, va, h))
if not hits:
    print("  (none)")

print("\n--- strings in vsh ---")
for s in (b"ps2_softemu", b"ps2_netemu", b"ps2_gxemu", b"ps2bootparam", b"--COBRA--"):
    idx = vsh.find(s)
    if idx >= 0:
        # map file offset back to vaddr
        va = None
        for v, fsz, off, msz, fl in segs:
            if off <= idx < off + fsz:
                va = v + (idx - off)
        end = vsh.find(b"\x00", idx)
        print("  %-14s file off 0x%06x vaddr %s  %r" % (s.decode(), idx, hex(va) if va else "?", vsh[idx:end][:64]))
    else:
        print("  %-14s NOT PRESENT" % s.decode())