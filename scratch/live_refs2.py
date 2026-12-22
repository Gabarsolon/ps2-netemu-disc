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

def split_haLo(delta):
    lo = delta & 0xFFFF
    ha = ((delta - (lo - 0x10000 if lo & 0x8000 else lo)) >> 16) & 0xFFFF
    return ha, lo

# scan addis rX,rB,HA ; addi rX,rX,LO  with rB in {2} (TOC-relative direct)
# effective = regbase(rB) + (HA<<16) + sext(LO); for rB=r2 regbase=TOC
print("=== addis rX,r2,HA ; addi rX,rX,LO -> string (TOC-relative direct) ===")
want = {}
for t, name in STRS.items():
    ha, lo = split_haLo(t - TOC)
    want[(ha, lo)] = (name, t)
    print(f"  target {name} {t:#x}: HA={ha:#x} LO={lo:#x}")

for b, base in blobs:
    for off in range(0, len(b) - 4, 4):
        w = struct.unpack_from('>I', b, off)[0]
        if (w >> 26) != 15:            # addis
            continue
        rb = (w >> 16) & 0x1F
        if rb != 2:                    # base r2
            continue
        rt = (w >> 21) & 0x1F
        ha = w & 0xFFFF
        for k in range(1, 7):
            o2 = off + 4 * k
            if o2 + 4 > len(b):
                break
            w2 = struct.unpack_from('>I', b, o2)[0]
            if (w2 >> 26) != 14:       # addi
                continue
            if ((w2 >> 16) & 0x1F) != rt or ((w2 >> 21) & 0x1F) != rt:
                continue
            lo = w2 & 0xFFFF
            if (ha, lo) in want:
                nm, t = want[(ha, lo)]
                print(f"@{base+off:#x} addis r{rt},r2,{ha:#x}; addi r{rt},r{rt},{lo:#x} -> {nm} {t:#x}")

# also: any addis rX,rB,HA ; addi with ANY base, where we then check the base reg value unknown.
# fallback: scan addi rX,rY,LO immediately preceded by addis rX,rY,HA for ANY rY, and
# report pairs whose (HA,LO) combine to a 32-bit delta that, added to a plausible base, hits string.
# Instead, brute: find lis/addi/ori OR addis/addi pairs whose COMBINED immediate (as signed 32) equals
# one of the string addrs exactly (absolute, base 0) -- covers 'lis;addi' already but also 'addis r0'.
print("\n=== any 2-insn pair producing absolute string addr (base-0) ===")
for b, base in blobs:
    for off in range(0, len(b) - 4, 4):
        w = struct.unpack_from('>I', b, off)[0]
        if (w >> 26) != 15 or ((w >> 16) & 0x1F) != 0:
            continue
        rt = (w >> 21) & 0x1F; hi = w & 0xFFFF
        for k in range(1, 7):
            o2 = off + 4 * k
            if o2 + 4 > len(b):
                break
            w2 = struct.unpack_from('>I', b, o2)[0]
            op2 = w2 >> 26
            if ((w2 >> 16) & 0x1F) != rt or ((w2 >> 21) & 0x1F) != rt:
                continue
            lo = w2 & 0xFFFF
            if op2 == 24:        # ori
                val = (hi << 16) | lo
            elif op2 == 14:      # addi
                val = (hi << 16) + (lo - 0x10000 if lo & 0x8000 else lo)
            else:
                continue
            if val in STRS:
                print(f"@{base+off:#x} -> {STRS[val]} {val:#x}")
