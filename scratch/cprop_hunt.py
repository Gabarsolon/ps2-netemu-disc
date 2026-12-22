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
TARGETS = {0x146669: 'OFF', 0x146699: 'ON'}

def read_q(va):
    for b, base in blobs:
        if base <= va < base + len(b) - 8:
            return struct.unpack_from('>Q', b, va - base)[0]
    return None

def sext16(x):
    return x - 0x10000 if x & 0x8000 else x

hits = []
for b, base in blobs:
    n = len(b)
    regs = {}          # gpr -> known 64-bit value
    for off in range(0, n - 4, 4):
        va = base + off
        w = struct.unpack_from('>I', b, off)[0]
        op = w >> 26
        rt = (w >> 21) & 0x1F
        ra = (w >> 16) & 0x1F
        simm = sext16(w & 0xFFFF)
        uimm = w & 0xFFFF

        # control-flow boundary -> clear state (conservative)
        if op in (18, 16) or (op == 19):          # b/bl, bc, bclr/bcctr group
            regs = {}
            continue

        newval = None
        tgtreg = rt
        if op == 15:        # addis rT,rA,SIMM  (lis if rA==0)
            basev = 0 if ra == 0 else regs.get(ra)
            if basev is not None:
                newval = (basev + (simm << 16)) & 0xFFFFFFFFFFFFFFFF
        elif op == 14:      # addi rT,rA,SIMM  (li if rA==0)
            basev = 0 if ra == 0 else regs.get(ra)
            if basev is not None:
                newval = (basev + simm) & 0xFFFFFFFFFFFFFFFF
        elif op == 24:      # ori rA,rS,UIMM  (note: rS=rt field, dst=ra)
            srcv = regs.get(rt)
            if srcv is not None:
                newval = srcv | uimm
            tgtreg = ra
        elif op == 25:      # oris rA,rS,UIMM
            srcv = regs.get(rt)
            if srcv is not None:
                newval = srcv | (uimm << 16)
            tgtreg = ra
        elif op == 31 and ((w >> 1) & 0x3FF) == 444:   # or rA,rS,rB (mr if rS==rB)
            rs = rt; rb = (w >> 11) & 0x1F
            tgtreg = ra
            if rs == rb:
                newval = regs.get(rs)
            else:
                v1 = regs.get(rs); v2 = regs.get(rb)
                newval = (v1 | v2) if (v1 is not None and v2 is not None) else None
        elif op == 58 and (w & 3) == 0:   # ld rT,DS(rA)
            disp = sext16(w & 0xFFFC)
            if ra == 2:
                slot = (TOC + disp) & 0xFFFFFFFFFFFFFFFF
                newval = read_q(slot)
            elif ra in regs:
                newval = read_q((regs[ra] + disp) & 0xFFFFFFFFFFFFFFFF)
            else:
                newval = None
        else:
            # unknown/other op: if it has a dest GPR we can't track, invalidate rt
            # (coarse: many op31 forms write rA or rT). Invalidate both candidates.
            regs.pop(rt, None)
            continue

        if newval is None:
            regs.pop(tgtreg, None)
            continue
        regs[tgtreg] = newval & 0xFFFFFFFFFFFFFFFF
        v = regs[tgtreg]
        if v in TARGETS:
            hits.append((va, TARGETS[v], v, f"op{op} r{tgtreg}"))

print(f"hits: {len(hits)}")
for va, nm, v, desc in hits:
    print(f"@{va:#x} reg={desc} == {nm} {v:#x}")
