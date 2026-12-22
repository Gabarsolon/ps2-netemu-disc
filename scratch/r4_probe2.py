"""Round-4 scan 2: every writer of c0000578 in sysmgr_ss.elf, from raw bytes."""
import struct

ELF = r"C:\Users\remus\ps2-netemu-disc\local_only\analysis\p0i\modules\sysmgr_ss.elf"
BASE = 0x80000000
PHYS = 0xFB000
d = open(ELF, "rb").read()

TXT_OFF, TXT_FSZ = 0x10000, 0x3f6c8
DATA_OFF, DATA_VADDR, DATA_FSZ = 0x50000, 0xc0000000, 0xce88

def d2o(v):
    if TXT_OFF <= 0: pass
    if BASE <= v < BASE + TXT_FSZ: return TXT_OFF + (v - BASE)
    if DATA_VADDR <= v < DATA_VADDR + DATA_FSZ: return DATA_OFF + (v - DATA_VADDR)
    return None

def word(v):
    o = d2o(v)
    return struct.unpack(">I", d[o:o+4])[0] if o else None

def toc_val(slot):
    o = d2o(slot)
    return struct.unpack(">Q", d[o:o+8])[0]

# every 8-byte TOC slot in .data that points at our globals
want = {0xc0000570, 0xc0000578, 0xc000057c, 0xc0000580, 0xc0000588, 0xc000058c,
        0xc0000590, 0xc0000598, 0xc00006a8, 0xc00006b0, 0xc000d28b}
slotmap = {}
for slot in range(DATA_VADDR, DATA_VADDR + DATA_FSZ, 8):
    v = toc_val(slot)
    if v in want:
        slotmap.setdefault(v, []).append(slot)

def disp26(instr, at):
    x = instr & 0x03FFFFFC
    if x & 0x02000000: x -= 0x04000000
    return at + x

def dform_d(instr):
    # ds-form: opcode(6) rt(5) ra(5) ds(14) xo(2)
    if (instr >> 26) != 58 >> 0:  # ld opcode = 58
        return None
    rt = (instr >> 21) & 31
    ra = (instr >> 16) & 31
    ds = instr & 0xFFFC
    if ds & 0x8000: ds -= 0x10000
    return rt, ra, ds

DPR = {True: 'cr7', False: ''}

def render(instr, at):
    op = instr >> 26
    s = f"{at:#x}: {instr:08x} "
    if (instr & 0xFC000000) == 0x38000000:      # li rD,imm  (addi rD,0,imm)
        s += f"li r{(instr>>21)&31},{(instr>>16)&0x7fff if not (instr&0x8000) else ((instr>>16)&0x7fff)-0x8000}"
    elif (instr & 0xFC000000) == 0x3C000000:    # lis
        s += f"lis r{(instr>>21)&31},{instr&0xffff:#x}"
    elif (instr & 0xFC000001) == 0x38000001:    # addic
        pass
    elif op == 14:                               # addi rD,ra,imm
        s += f"addi r{(instr>>21)&31},r{(instr>>16)&31},{(instr>>16)&0x7fff if not(instr&0x8000) else ((instr>>16)&0x7fff)-0x8000:#x}"
    elif op == 15:                               # addis
        imm = instr & 0xffff
        if imm & 0x8000: imm -= 0x10000
        s += "addis r%d,r%d,%#x" % ((instr>>21)&31, (instr>>16)&31, imm)
    elif op == 58:                               # ld
        r = dform_d(instr)
        s += ("ld r%d,%#x(r%d)" % (r[0], r[2], r[1])) if r else "ld?"
    elif (instr >> 26) == 32:                    # lwz
        s += f"lwz r{(instr>>21)&31},{(instr>>16)&0xffff:#x}(r{(instr>>16)&31})"
    elif (instr >> 26) == 36:                    # stw
        s += f"stw r{(instr>>21)&31},{(instr>>16)&0xffff:#x}(r{(instr>>16)&31})"
    elif (instr >> 26) == 62:                    # std
        s += f"std r{(instr>>21)&31},{(instr>>16)&0xfffc:#x}(r{(instr>>16)&31})"
    elif (instr >> 26) == 21:                    # rlwinm
        sh = (instr >> 11) & 31
        s += f"rlwinm r{(instr>>16)&31},r{(instr>>21)&31},{sh},{(instr>>6)&31},{(instr>>11)&31}"
    elif (instr & 0xFC000000) == 0x40000000:     # bcx
        bo = (instr >> 21) & 31; bi = (instr >> 16) & 31
        tgt = disp26(instr, at)
        cond = {0:'lt',1:'gt',2:'eq',3:'so',4:'un'}[(bo >> 2) & 7] if (bo & 4) else '?'
        neg = 'n' if (bo & 8) else ''
        k = 'b' + (neg if (bo&8) else '') + ('e' if (bo & 2) else '') + ('l' if (bo & 1) else '')
        s += f"bc{'t' if bo&16 else 'f'}{bo&0xf:02x} cr{bi>>2}{bi&3}? -> {tgt:#x}"
    elif (instr & 0xFC000000) == 0x48000000:     # bl
        s += f"bl {disp26(instr, at):#x}"
    elif (instr & 0xFC000000) == 0x4C000000:     # b
        s += f"b {disp26(instr, at):#x}"
    elif instr == 0x4E800020:
        s += "blr"
    else:
        s += f".long"
    return s

print("=== writers of c0000578 (mode word) ===")
toc_slots_578 = set(slotmap.get(0xc0000578, []))
addr = BASE
found = []
while addr < BASE + TXT_FSZ - 4:
    w = word(addr)
    if w is None: break
    r = dform_d(w)
    if r and r[1] == 2:  # ld rD,d(r2)
        slot = 0xc0000000 + r[2] if r[2] >= 0 else 0xc0000000 + r[2]
        if slot in toc_slots_578:
            # scan forward for a stw to that reg
            reg, a = r[0], addr
            for k in range(1, 8):
                a2 = addr + 4 * k
                w2 = word(a2)
                if w2 is None: break
                if (w2 >> 26) == 36 and ((w2 >> 16) & 31) == reg:   # stw rS,off(rD)
                    found.append((addr, reg, a2))
                    break
    addr += 4

for at, reg, st in found:
    print(f"\n-- ld r{reg} at {at:#x} (phys {at-BASE+PHYS:#x}), store at {st:#x}")
    for a in range(st - 24, st + 8, 4):
        print("   ", render(word(a), a))