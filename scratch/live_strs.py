import struct
from pathlib import Path
R = Path(r'C:\Users\remus\ps2-netemu-disc') / 'local_only'
d1 = (R / 'lv1_mem_100000_300000.bin').read_bytes()
B1 = 0x100000
NUL = b'\x00'
for s in [b'ps2_entry : * power off pci bus', b'ps2_entry : * power on pci bus', b'ps2_entry']:
    i = 0
    while True:
        j = d1.find(s, i)
        if j < 0:
            break
        e = d1.find(NUL, j)
        if e < 0:
            e = j + 48
        txt = d1[j:e].decode('latin1', 'replace')
        print(f"{B1 + j:#x}  {txt!r}")
        i = j + 1
