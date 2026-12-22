import struct
from pathlib import Path

elf = (Path(r'C:\Users\remus\ps2-netemu-disc') / 'local_only' / 'analysis' / 'p0i' / 'modules' / 'sysmgr_ss.elf').read_bytes()
assert elf[:4] == b'\x7fELF', elf[:4]
e_phoff = struct.unpack_from('>Q', elf, 0x20)[0]
e_phentsize = struct.unpack_from('>H', elf, 0x36)[0]
e_phnum = struct.unpack_from('>H', elf, 0x38)[0]
segs = []
for i in range(e_phnum):
    base = e_phoff + i * e_phentsize
    if struct.unpack_from('>I', elf, base)[0] != 1:
        continue
    p_off = struct.unpack_from('>Q', elf, base + 0x08)[0]
    p_vaddr = struct.unpack_from('>Q', elf, base + 0x10)[0]
    p_filesz = struct.unpack_from('>Q', elf, base + 0x20)[0]
    p_memsz = struct.unpack_from('>Q', elf, base + 0x28)[0]
    segs.append((p_vaddr, p_off, p_filesz, p_memsz))
    print(f"PT_LOAD vaddr={p_vaddr:#x} off={p_off:#x} filesz={p_filesz:#x} memsz={p_memsz:#x}")

def off_to_vaddr(o):
    for v, of, fs, ms in segs:
        if of <= o < of + fs:
            return v + (o - of)
    return None

def vaddr_to_off(va):
    for v, of, fs, ms in segs:
        if v <= va < v + fs:
            return of + (va - v)
    return None

print("\n=== strings ===")
for s in [b'ps2_entry : * power on pci bus failed', b'ps2_entry : * power off pci bus failed', b'PS2_NE_LPAR', b'SCE_CELLOS_SYSTEM_MGR_PS2_NE']:
    j = elf.find(s)
    print(f"{s[:30]!r:34} off={j if j<0 else hex(j)} vaddr={None if j<0 else hex(off_to_vaddr(j))}")

# bytes at the +0xc0 stub (0x8001dad8) and the SW power-on (0x8001decc)
print("\n=== code at key vaddrs (static) ===")
for va, name in [(0x8001dad8, 'NE +0xc0 stub'), (0x8001decc, 'SW power-on'), (0x8003e220, 'NE vtable')]:
    o = vaddr_to_off(va)
    if o is None:
        print(f"{va:#x} {name}: not in file")
    else:
        print(f"{va:#x} {name}: {elf[o:o+32].hex()}")

# the ps2_entry 'on' string static vaddr -> physical mapping to live 0x146699
onva = off_to_vaddr(elf.find(b'ps2_entry : * power on pci bus failed'))
if onva is not None:
    LIVE_ON = 0x146699
    delta = LIVE_ON - onva
    print(f"\n=== mapping ===")
    print(f"ps2_entry-on static vaddr {onva:#x} -> live phys {LIVE_ON:#x}; delta = {delta:#x} ({'+' if delta>=0 else ''}{delta})")
    for va, name in [(0x8001dad8, 'NE +0xc0 stub'), (0x8001decc, 'SW power-on'), (0x8003e220, 'NE vtable'), (0x8003b2b8, 'PS2_NE_LPAR str')]:
        print(f"  {name:16} static {va:#x} -> live phys {(va+delta)&0xffffffffffff:#x}")
