import struct
from pathlib import Path

ROOT = Path(r'C:\Users\remus\ps2-netemu-disc')
elf = (ROOT / 'local_only' / 'fw493' / 'lv1.elf').read_bytes()
TOC = 0x35a038

# --- parse ELF64 BE program headers: map file offset <-> native vaddr ---
assert elf[:4] == b'\x7fELF'
is64 = elf[4] == 2
be = elf[5] == 2
e_phoff = struct.unpack_from('>Q', elf, 0x20)[0]
e_phentsize = struct.unpack_from('>H', elf, 0x36)[0]
e_phnum = struct.unpack_from('>H', elf, 0x38)[0]
segs = []  # (vaddr, off, filesz, memsz)
for i in range(e_phnum):
    base = e_phoff + i * e_phentsize
    p_type = struct.unpack_from('>I', elf, base)[0]
    p_off = struct.unpack_from('>Q', elf, base + 0x08)[0]
    p_vaddr = struct.unpack_from('>Q', elf, base + 0x10)[0]
    p_filesz = struct.unpack_from('>Q', elf, base + 0x20)[0]
    p_memsz = struct.unpack_from('>Q', elf, base + 0x28)[0]
    if p_type == 1:  # PT_LOAD
        segs.append((p_vaddr, p_off, p_filesz, p_memsz))
        print(f"PT_LOAD vaddr={p_vaddr:#x} off={p_off:#x} filesz={p_filesz:#x} memsz={p_memsz:#x}")

def off_to_vaddr(off):
    for v, o, fsz, msz in segs:
        if o <= off < o + fsz:
            return v + (off - o)
    return None

def vaddr_to_off(va):
    for v, o, fsz, msz in segs:
        if v <= va < v + fsz:
            return o + (va - v)
    return None

# --- find all "ps2_entry" strings and their native vaddrs ---
needle = b'ps2_entry'
print("\n=== ps2_entry strings ===")
targets = {}
i = 0
while True:
    j = elf.find(needle, i)
    if j < 0:
        break
    end = elf.find(b'\x00', j)
    s = elf[j:end].decode('latin1', 'replace')
    va = off_to_vaddr(j)
    print(f"off={j:#x} vaddr={va if va is None else hex(va)}  {s!r}")
    if va is not None and 'pci bus' in s:
        targets[va] = s
    i = j + 1

# --- scan all loadable data for 8-byte BE pointers equal to a target vaddr (TOC entries) ---
print("\n=== TOC/data pointers to pci-bus string(s) ===")
toc_slots = []
for tva, s in targets.items():
    needle_ptr = struct.pack('>Q', tva)
    k = 0
    data = elf
    while True:
        p = data.find(needle_ptr, k)
        if p < 0:
            break
        if p % 4 == 0:
            slot_va = off_to_vaddr(p)
            if slot_va is not None:
                disp = slot_va - TOC
                toc_slots.append((slot_va, disp, tva))
                print(f"ptr@off={p:#x} slot_vaddr={slot_va:#x} TOCdisp={disp:#x} -> str {tva:#x} {s!r}")
        k = p + 1

# --- scan .text for  ld rX, disp(r2)  (opcode 58, DS-form, RA=2) matching each TOC disp ---
# PPC64: ld = 0x3A << 26 ; encoded word top6 bits = 0b111010 = 0xE8000000 mask
print("\n=== ld rX, disp(r2) references ===")
want = {disp for (_, disp, _) in toc_slots}
for v, o, fsz, msz in segs:
    # only scan executable-ish: heuristic, scan all PT_LOAD text regions
    for off in range(o, o + (fsz & ~3), 4):
        w = struct.unpack_from('>I', elf, off)[0]
        if (w >> 26) != 0x3A:      # primary opcode 58
            continue
        if (w & 0x3) != 0:          # DS-form xo=0 -> ld
            continue
        ra = (w >> 16) & 0x1F
        if ra != 2:                 # base must be r2 (TOC)
            continue
        rt = (w >> 21) & 0x1F
        ds = w & 0xFFFC
        if ds & 0x8000:
            ds -= 0x10000
        if ds in want:
            va = off_to_vaddr(off)
            print(f"@vaddr={va:#x} off={off:#x}  ld r{rt},{ds:#x}(r2)   word={w:#010x}")
