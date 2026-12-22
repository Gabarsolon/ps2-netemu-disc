"""Round-4 offline RE: sysmgr_ss.elf (4.93) scans for the round-4 candidates.

Maps vaddr (0x8000_0000 base) <-> file offset <-> phys (0xFB000 code base).
"""
import struct, sys, re

ELF = r"C:\Users\remus\ps2-netemu-disc\local_only\analysis\p0i\modules\sysmgr_ss.elf"
BASE = 0x80000000          # vaddr base (text)
PHYS = 0xFB000             # phys base of the code image
d = open(ELF, "rb").read()

# ---- parse ELF64 program headers ----
assert d[:4] == b"\x7fELF"
e_phoff = struct.unpack_from(">Q", d, 0x20)[0]
e_phentsize = struct.unpack_from(">H", d, 0x36)[0]
e_phnum = struct.unpack_from(">H", d, 0x38)[0]
segs = []
for i in range(e_phnum):
    off = e_phoff + i * e_phentsize
    p_type, p_flags = struct.unpack_from(">II", d, off)
    p_offset, p_vaddr, p_paddr, p_filesz, p_memsz = struct.unpack_from(">QQQQQ", d, off + 8)
    if p_type == 1:
        segs.append((p_vaddr, p_offset, p_filesz, p_memsz, p_flags))
        print(f"LOAD vaddr={p_vaddr:#x} off={p_offset:#x} filesz={p_filesz:#x} memsz={p_memsz:#x} flags={p_flags}")

def v2o(v):
    for va, off, fsz, msz, fl in segs:
        if va <= v < va + fsz:
            return off + (v - va)
    return None

def v2p(v):
    """phys address, using the project mapping (code base PHYS)."""
    return (v - BASE) + PHYS

def rd(v, n):
    o = v2o(v)
    return d[o:o + n]

def w32(v):
    return struct.unpack(">I", rd(v, 4))[0]

print("\n--- sanity: gate at 0x8001d994 (SPU_AUTH_WALL test-3 poke target) ---")
print("0x8001d990:", rd(0x8001d990, 0x18).hex())
print("   expect 419c001c (blt cr7,0x8001d9b0) at 0x8001d994, 4bffff.. at 0x8001d998")

print("\n--- TOC entries pointing at c0000578 (mode word) ---")
for toc in (0xc000bcb0, 0xc000bb38, 0xc000b9a0):
    print(f"TOC[{toc:#x}] = {struct.unpack('>Q', rd(toc, 8))[0]:#x}")

print("\n--- string table: PS2 self paths ---")
for m in re.finditer(rb"/local_sys0/ps2emu/[a-z0-9_.]+", d):
    print(f"  file_off={m.start():#x} vaddr={BASE + m.start():#x}... {m.group().decode()}")
for m in re.finditer(rb"ps2_[a-z0-9_]+\.self", d):
    print(f"  file_off={m.start():#x} vaddr={BASE+m.start():#x} {m.group().decode()}")

print("\n--- c0000578 / c0000570 references (raw scan for stw to those addrs) ---")
# TOC address entries hold the absolute address of the global. Find TOC slots whose
# value is c0000578, then find every 'ld rX,off(r2)' whose TOC slot matches.
target_globals = {}
for tocva in range(0xc0000000, 0xc0010000, 8):
    pass
# simpler: scan text for 'ld rD,<d>(r2)' D-form opcode 0xe8... and resolve TOC slot
def toc_slot(off_r2):
    return 0xc0000000 + off_r2 if off_r2 < 0 else 0xc0000000 + off_r2

# collect TOC: entries at 0xc000xxxx are 8-byte absolute addresses
def toc_val(slot):
    o = v2o(slot)
    return struct.unpack(">Q", d[o:o + 8])[0]

# find all TOC slots that point at our globals of interest
want = {0xc0000570, 0xc0000578, 0xc000057c, 0xc0000580, 0xc0000588, 0xc000058c,
        0xc0000590, 0xc0000598, 0xc00006a8, 0xc00006b0}
hits = []
for slot in range(0xc0000000, 0xc0010000, 8):
    try:
        v = toc_val(slot)
    except Exception:
        continue
    if v in want:
        hits.append((slot, v))
for slot, v in hits:
    print(f"TOC[{slot:#x}] -> {v:#x}")
print(f"({len(hits)} TOC slots resolved)")