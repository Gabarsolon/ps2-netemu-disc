import struct
from pathlib import Path

R = Path(r'C:\Users\remus\ps2-netemu-disc') / 'local_only'
DUMPS = [
    (R / 'lv1_mem_100000_300000.bin', 0x100000),
    (R / 'lv1_mem_300000_700000.bin', 0x300000),
    (R / 'lv1_mem_700000_800000.bin', 0x700000),
]
blobs = [(p.read_bytes(), base) for p, base in DUMPS]
TOC = 0x351198
STRS = {0x146669: 'OFF', 0x146699: 'ON'}

def read_q(va):
    for b, base in blobs:
        if base <= va < base + len(b):
            return struct.unpack_from('>Q', b, va - base)[0]
    return None

# --- 1. absolute lis rX,HI ; (addi|ori) rX,rX,LO -> string ---
def forms(t):
    lo = t & 0xFFFF; hi = (t >> 16) & 0xFFFF
    r = [('ori', hi, lo)]
    r.append(('addi', (hi + 1) & 0xFFFF, (lo - 0x10000) & 0xFFFF) if (lo & 0x8000) else ('addi', hi, lo)[1:] and ('addi', hi, lo))
    return [('ori', hi, lo), ('addi', ((hi + 1) & 0xFFFF) if lo & 0x8000 else hi, lo)]

print("=== absolute lis/addi|ori ===")
for b, base in blobs:
    for off in range(0, len(b) - 4, 4):
        w = struct.unpack_from('>I', b, off)[0]
        if (w >> 26) != 15 or ((w >> 16) & 0x1F) != 0:  # addis, RA=0 => lis
            continue
        rt = (w >> 21) & 0x1F; imm = w & 0xFFFF
        for t, name in STRS.items():
            for kind, hiv, lov in forms(t):
                if imm != hiv:
                    continue
                for k in range(1, 7):
                    o2 = off + 4 * k
                    if o2 + 4 > len(b):
                        break
                    w2 = struct.unpack_from('>I', b, o2)[0]
                    op2 = w2 >> 26; rt2 = (w2 >> 21) & 0x1F; ra2 = (w2 >> 16) & 0x1F; lo2 = w2 & 0xFFFF
                    if ra2 == rt and rt2 == rt and lo2 == (lov & 0xFFFF) and ((kind == 'ori' and op2 == 24) or (kind == 'addi' and op2 == 14)):
                        print(f"@{base+off:#x} lis r{rt},{imm:#x}; {kind} -> {name} {t:#x}")

# --- 2. TOC pointer slots holding the string addr, then ld rX,disp(r2) ---
print("\n=== TOC pointer slots ===")
slots = {}
for b, base in blobs:
    for off in range(0, len(b) - 8, 4):
        w = struct.unpack_from('>Q', b, off)[0]
        if w in STRS:
            va = base + off
            slots[va] = (STRS[w], w)
            print(f"slot@{va:#x} disp_from_TOC={va-TOC:#x} -> {STRS[w]} {w:#x}")

print("\n=== ld rX,disp(r2) to those slots ===")
want = {va - TOC: STRS[va] if False else slots[va][0] for va in slots}
for b, base in blobs:
    for off in range(0, len(b) - 4, 4):
        w = struct.unpack_from('>I', b, off)[0]
        if (w >> 26) != 0x3A or (w & 3) != 0:  # ld (opcode 58, DS xo=0)
            continue
        if ((w >> 16) & 0x1F) != 2:            # RA=r2
            continue
        ds = w & 0xFFFC
        if ds & 0x8000:
            ds -= 0x10000
        if ds in want:
            rt = (w >> 21) & 0x1F
            print(f"@{base+off:#x} ld r{rt},{ds:#x}(r2) -> {want[ds]}")
