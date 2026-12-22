import struct
from pathlib import Path
d=Path(r'C:\Users\remus\ps2-netemu-disc\local_only\snap_poke_118ad8.bin').read_bytes()
def q(o): return struct.unpack_from('>Q',d,o)[0]
print(f"size={len(d)}")
print(f"sec[0] magic   = {q(0):#018x}  (OWNSEC1=0x4f574e5345433100)")
print(f"sec[2] marker  = {q(16):#018x}")
print(f"sec[3] now     = {q(24):#018x}")
print(f"sec[6] result  = {q(48):#018x}")
print(f"sec[7] alloc   = {q(56):#018x}")
print(f"sec[45] cmd+128= {q(45*8):#018x}")
print(f"sec[46] +2040  = {q(46*8):#018x}")
print(f"sec[62] L_OPEN = {q(62*8):#018x}")
print(f"sec[63] L_CLOSE= {q(63*8):#018x}")
print("--- second 512B block (lease 0xc00 copy = v10 sr[] read results) ---")
for i in range(0,32):
    v=q(512+i*8)
    if v: print(f"  [0xc00+{i*8:#x}] off{512+i*8} = {v:#018x}")
