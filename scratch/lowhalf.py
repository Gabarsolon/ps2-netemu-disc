import struct
from pathlib import Path
R=Path(r'C:\Users\remus\ps2-netemu-disc')/'local_only'
DUMPS=[('lv1_mem_100000_300000.bin',0x100000),('lv1_mem_300000_700000.bin',0x300000),('lv1_mem_700000_800000.bin',0x700000)]
targ={0x6669:'OFF-lo',0x6699:'ON-lo'}
for fn,base in DUMPS:
    b=(R/fn).read_bytes()
    for off in range(0,len(b)-4,4):
        w=struct.unpack_from('>I',b,off)[0]
        op=w>>26; imm=w&0xFFFF
        if op in (14,24,25) and imm in targ:   # addi/ori/oris
            rt=(w>>21)&0x1F; ra=(w>>16)&0x1F
            # print preceding instr too
            pw=struct.unpack_from('>I',b,off-4)[0] if off>=4 else 0
            print(f"@{base+off:#x} op{op} r{rt},r{ra},{imm:#x} [{targ[imm]}] prev={pw:#010x}")
