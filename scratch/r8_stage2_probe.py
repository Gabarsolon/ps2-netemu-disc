"""R8 step-3 rework: targeted stage2.cex probes.

1. Find the kernel_patches entry whose data word == MR(R6,R31)=0x7FE6F378
   -> pins `shutdown_patch_offset` (the live `mr r6,r31` site in LV2 text).
2. Disassemble the 0x8202 branch tail (live 0x00530C40) -> does it consume r30 / the size?
"""
import struct
import capstone

BIN = r"C:\Users\remus\ps2-netemu-disc\local_only\stage2.cex"
BASE = 0x520000
data = open(BIN, "rb").read()
md = capstone.Cs(capstone.CS_ARCH_PPC, capstone.CS_MODE_64 | capstone.CS_MODE_BIG_ENDIAN)
md.skipdata = True

TARGET = 0x7FE6F378  # mr r6,r31
print("=== scan stage2.cex for MR(R6,R31)=0x%08X (kernel_patches entry data) ===" % TARGET)
off = 0
while True:
    i = data.find(struct.pack(">I", TARGET), off)
    if i < 0:
        break
    addr = struct.unpack_from(">I", data, i - 4)[0] if i >= 4 else None
    print("  file 0x%X (live 0x%08X): preceding u32 = 0x%08X" % (i, BASE + i, addr))
    off = i + 1

print()
print("=== 0x8202 branch tail: live 0x00530C40 (file 0x10C40) ===")
for ins in md.disasm(data[0x10C40:0x10D80], BASE + 0x10C40):
    print("  %08x: %-20s %-10s %s" % (ins.address, ins.bytes.hex(), ins.mnemonic, ins.op_str))

print()
print("=== hook entry: live 0x00530798 head (file 0x10798), first 16 instrs ===")
n = 0
for ins in md.disasm(data[0x10798:0x10798 + 0x60], BASE + 0x10798):
    print("  %08x: %-20s %-10s %s" % (ins.address, ins.bytes.hex(), ins.mnemonic, ins.op_str))
    n += 1
    if n >= 16:
        break