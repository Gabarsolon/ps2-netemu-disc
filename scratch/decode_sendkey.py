"""Decode FUN_8001f0e4 (ss_server1) store-immediate sequence to recover the exact
SEND KEY (0xA3) command block + payload bytes. va 0x8001f0e4 -> elf off 0x2f0e4."""
import struct
elf = open(r'C:\Users\remus\ps2-netemu-disc\local_only\analysis\p0i\modules\ss_server1.elf', 'rb').read()
VA = 0x8001f0e4
OFF = VA - 0x80000000 + 0x10000
regs = {}          # last immediate loaded per register
stores = []        # (r1_offset, size, value)
# decode up to ~0x300 bytes of the function
for i in range(OFF, OFF + 0x320, 4):
    w = struct.unpack_from('>I', elf, i)[0]
    op = w >> 26
    rD = (w >> 21) & 0x1f
    rA = (w >> 16) & 0x1f
    simm = w & 0xffff
    s = simm - 0x10000 if simm >= 0x8000 else simm
    va = 0x80000000 + (i - 0x10000)
    if op == 14:            # addi/li
        regs[rD] = (regs.get(rA, 0) + s) if rA != 0 else s
    elif op == 15:          # addis/lis
        regs[rD] = ((regs.get(rA, 0) if rA != 0 else 0) + (s << 16)) & 0xffffffffffffffff
    elif op == 24:          # ori
        regs[rA] = regs.get(rD, 0) | simm
    elif op in (38, 44, 36):  # stb/sth/stw
        size = {38: 1, 44: 2, 36: 4}[op]
        if rA == 1:         # store to stack frame
            stores.append((s, size, regs.get(rD, '??'), hex(va)))
    elif op == 62:          # std (DS-form)
        if rA == 1:
            stores.append((s & ~3, 8, regs.get(rD, '??'), hex(va)))
    # mark a store of a register whose value we don't track
# print stores sorted by frame offset
print("stores to stack frame (offset, size, value, @va):")
for off, size, val, va in sorted(stores, key=lambda x: x[0]):
    vs = hex(val) if isinstance(val, int) else val
    print("  r1+%#06x  size %d  = %s   @%s" % (off & 0xffff, size, vs, va))
