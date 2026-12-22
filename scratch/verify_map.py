import struct
from pathlib import Path
d=(Path(r'C:\Users\remus\ps2-netemu-disc')/'local_only'/'lv1_mem_100000_300000.bin').read_bytes();B=0x100000
for pa,name,exp in [(0x128ad8,'NE +0xc0 stub','386000014e800020'),(0x128ecc,'SW power-on','f821ff91'),(0x1462b8,'PS2_NE_LPAR str',None),(0x149220,'NE vtable',None)]:
    o=pa-B; chunk=d[o:o+32]
    note=''
    if exp:
        note='  MATCH' if chunk.hex().startswith(exp) else f'  NO-MATCH(exp {exp})'
    txt=chunk[:16]
    print(f"phys {pa:#x} {name}: {chunk.hex()}{note}  ascii={txt!r}")
