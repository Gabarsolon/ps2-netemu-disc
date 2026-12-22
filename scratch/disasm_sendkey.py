"""Raw-disassemble the SEND KEY region of FUN_8001f0e4 (ss_server1) to read the
exact CDB stores. va 0x8001f200..0x8001f360 -> elf off 0x2f200..0x2f360."""
import struct
elf = open(r'C:\Users\remus\ps2-netemu-disc\local_only\analysis\p0i\modules\ss_server1.elf', 'rb').read()
LO, HI = 0x8001f200, 0x8001f360
def off(va): return va - 0x80000000 + 0x10000
STOPS = {38: 'stb', 44: 'sth', 36: 'stw', 62: 'std', 14: 'addi/li', 15: 'addis/lis', 24: 'ori', 32: 'lwz', 34: 'lbz'}
for va in range(LO, HI, 4):
    w = struct.unpack_from('>I', elf, off(va))[0]
    op = w >> 26
    rD = (w >> 21) & 0x1f
    rA = (w >> 16) & 0x1f
    simm = w & 0xffff
    s = simm - 0x10000 if simm >= 0x8000 else simm
    name = STOPS.get(op, 'op%d' % op)
    if op in (38, 44, 36, 62):      # stores
        print('%08x  %-8s r%d, %#x(r%d)' % (va, name, rD, s & 0xffff, rA))
    elif op in (14, 15, 24):        # imm loads
        print('%08x  %-8s r%d, r%d, %#x' % (va, name, rD, rA, simm))
    elif op == 31 and ((w >> 1) & 0x3ff) == 444:  # or (mr)
        print('%08x  mr       r%d, r%d' % (va, rA, rD))
    else:
        print('%08x  .long %08x  (op %d)' % (va, w, op))
