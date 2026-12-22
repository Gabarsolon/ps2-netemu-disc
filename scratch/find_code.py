import struct
from pathlib import Path
R=Path(r'C:\Users\remus\ps2-netemu-disc')/'local_only'
DUMPS=[('lv1_mem_100000_300000.bin',0x100000),('lv1_mem_300000_700000.bin',0x300000),('lv1_mem_700000_800000.bin',0x700000)]
# SW power-on 0x8001decc first bytes (from sysmgr_ss.elf)
sig=bytes.fromhex('f821ff917c0802a6f80100804bffffcd')
# stub body 'li r3,1; blr' *as a unique-ish triplet* won't help. use vtable ptr table fragment:
vt=bytes.fromhex('00000000c0005cd800000000c0005cf0')
for fn,base in DUMPS:
    b=(R/fn).read_bytes()
    for name,s in [('SW-poweron',sig),('vtable-ptrs',vt)]:
        i=0
        while True:
            j=b.find(s,i)
            if j<0: break
            print(f"{name} @ phys {base+j:#x}")
            i=j+1
# also: code forming static string vaddr 0x8003b669/0x8003b699 (lis rX,0x8003 ; addi rX,rX,0xb669/0xb699) absolute
for fn,base in DUMPS:
    b=(R/fn).read_bytes()
    for off in range(0,len(b)-4,4):
        w=struct.unpack_from('>I',b,off)[0]
        if (w>>26)==15 and ((w>>16)&0x1f)==0 and (w&0xffff)==0x8003:  # lis rX,0x8003
            rt=(w>>21)&0x1f
            for k in range(1,6):
                o2=off+4*k
                if o2+4>len(b): break
                w2=struct.unpack_from('>I',b,o2)[0]
                if (w2>>26)==14 and ((w2>>16)&0x1f)==rt and ((w2>>21)&0x1f)==rt:
                    lo=w2&0xffff
                    if lo in (0xb669,0xb699,0xb2b8):
                        print(f"ps2_entry/str ref @ phys {base+off:#x}: lis r{rt},0x8003; addi r{rt},r{rt},{lo:#x}")
