import struct
from pathlib import Path

ROOT = Path(r'C:\Users\remus\ps2-netemu-disc')
elf = (ROOT / 'local_only' / 'fw493' / 'lv1.elf').read_bytes()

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
    segs.append((p_vaddr, p_off, p_filesz))

def off_to_vaddr(off):
    for v, o, fsz in segs:
        if o <= off < o + fsz:
            return v + (off - o)
    return None

STR_A = 0x46d3a9  # power off pci bus failed
STR_B = 0x46d3d9  # power on  pci bus failed

# (A) windowed 8-byte BE pointer scan: any pointer landing in [0x46d000,0x46e000]
print("=== pointers into 0x46d000..0x46e000 ===")
for off in range(0, len(elf) - 8, 4):
    w = struct.unpack_from('>Q', elf, off)[0]
    if 0x46d000 <= w < 0x46e000:
        print(f"ptr@off={off:#x} vaddr={off_to_vaddr(off)} -> {w:#x}")

# (B) absolute lis rX,HI ; (ori|addi) rX,rX,LO forming 0x46d3a9 / 0x46d3d9
def forms(target):
    out = []
    # lis sets hi16; addi sign-extends lo16; ori zero-extends lo16
    lo = target & 0xFFFF
    hi = (target >> 16) & 0xFFFF
    # ori form: lis hi, ori lo
    out.append(('ori', hi, lo))
    # addi form: if lo has bit15 set, hi must be hi+1 and lo signed-neg
    if lo & 0x8000:
        out.append(('addi', (hi + 1) & 0xFFFF, lo - 0x10000))
    else:
        out.append(('addi', hi, lo))
    return out

print("\n=== absolute lis/ori|addi pairs ===")
# index all lis rX,imm : opcode addis(15) with RA=0  -> 0x3C000000 | rt<<21 | imm
for off in range(0, len(elf) - 4, 4):
    w = struct.unpack_from('>I', elf, off)[0]
    if (w >> 26) != 15:            # addis
        continue
    if ((w >> 16) & 0x1F) != 0:    # RA=0 -> lis
        continue
    rt = (w >> 21) & 0x1F
    imm = w & 0xFFFF
    for target, name in ((STR_A, 'OFF'), (STR_B, 'ON')):
        for kind, hiv, lov in forms(target):
            if imm != hiv:
                continue
            # look ahead up to 4 instrs for addi/ori rt,rt,lov
            for k in range(1, 6):
                o2 = off + 4 * k
                if o2 + 4 > len(elf):
                    break
                w2 = struct.unpack_from('>I', elf, o2)[0]
                op2 = w2 >> 26
                rt2 = (w2 >> 21) & 0x1F
                ra2 = (w2 >> 16) & 0x1F
                lo2 = w2 & 0xFFFF
                if kind == 'ori' and op2 == 24 and rt2 == rt and ra2 == rt and lo2 == (lov & 0xFFFF):
                    print(f"@{off_to_vaddr(off):#x} lis r{rt},{imm:#x}; ori -> str {name} {target:#x}")
                if kind == 'addi' and op2 == 14 and rt2 == rt and ra2 == rt and lo2 == (lov & 0xFFFF):
                    print(f"@{off_to_vaddr(off):#x} lis r{rt},{imm:#x}; addi -> str {name} {target:#x}")
