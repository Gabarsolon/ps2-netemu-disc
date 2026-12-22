"""R8: definitive syscall-379 (sys_sm_shutdown) handler derivation, stock 4.93 LV2 kernel.

Uses webMAN MOD 1.47.48's public syscall-table constant (common.h: SYSCALL_TABLE_482 =
0x8000000000363BE0, "4.82 - 4.92"), reads entry 379's OPD from the decrypted kernel and decodes
the handler head + the hook site words.
"""
import struct
from pathlib import Path

import capstone

ROOT = Path(r"C:\Users\remus\ps2-netemu-disc")
ELF = ROOT / "scratch/gh_tmp493_lv2.elf"          # = decrypted local_only/fw493/lv2_kernel.self
BASE = 0x8000000000000000
TBL = BASE + 0x363BE0                             # webMAN 1.47.48 common.h SYSCALL_TABLE_482

d = ELF.read_bytes()
e_phoff, = struct.unpack_from(">Q", d, 0x20)
e_phentsize, e_phnum = struct.unpack_from(">HH", d, 0x36)
segs = []
for i in range(e_phnum):
    p = struct.unpack_from(">IIQQQQQQ", d, e_phoff + i * e_phentsize)
    segs.append((p[2], p[3], p[5]))               # (file_off, vaddr, filesz)


def q(va):
    for (o, v, f) in segs:
        if v <= va < v + f:
            return struct.unpack_from(">Q", d, o + (va - v))[0]
    return None


def at(va, n):
    for (o, v, f) in segs:
        if v <= va < v + f:
            return d[o + (va - v):o + (va - v) + n]
    return None


print("syscall table @ 0x%x  (webMAN 1.47.48 SYSCALL_TABLE_482)" % TBL)
nn = sum(1 for n in range(1024) if q(TBL + n * 8))
print("non-null entries 0..1023: %d" % nn)
for n in (377, 378, 379, 380, 381):
    print("  sc %d (tbl+0x%x) -> OPD 0x%x" % (n, n * 8, q(TBL + n * 8)))

opd = q(TBL + 379 * 8)                            # table entry = &opd (PPC64 ELF ABI)
entry, toc, env = q(opd), q(opd + 8), q(opd + 16)
print("sc 379 OPD @ 0x%x: entry=0x%x toc=0x%x env=0x%x" % (opd, entry, toc, env))
print("=> sys_sm_shutdown handler @ 0x%x" % entry)

md = capstone.Cs(capstone.CS_ARCH_PPC, capstone.CS_MODE_64 | capstone.CS_MODE_BIG_ENDIAN)
print("\nhandler head:")
for ins in md.disasm(at(entry, 0x28), entry):
    print("  %016x  %-20s %-8s %s" % (ins.address, ins.bytes.hex(), ins.mnemonic, ins.op_str))
print("\nkey words (poke.lv2 numbers = VA low 32 bits):")
for va, lbl in ((0x800000000000a944, "hook site (mr r31,r3)"),
                (0x800000000000a948, "next word (mr r28,r4)"),
                (0x800000000000aab8, "Cobra mr r6,r31 patch site (stock ori r0,r0,4)")):
    w = struct.unpack_from(">I", at(va, 4))[0]
    print("  0x%08x  %08x  %s" % (va & 0xFFFFFFFF, w, lbl))