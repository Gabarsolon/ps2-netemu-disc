import struct, sys
from pathlib import Path
p = sys.argv[1] if len(sys.argv)>1 else r'C:\Users\remus\ps2-netemu-disc\local_only\snap_poke_118ad8.bin'
d = Path(p).read_bytes()
print(f"file={p} size={len(d)}")
def q(o): return struct.unpack_from('>Q', d, o)[0]
# Block 0
print("=== BLOCK 0 (lease + fixed) ===")
print(f"sec0 magic  = {q(0):#018x} (OWNSEC1=0x4f574e5345433100)")
print(f"sec2 marker = {q(16):#018x}")
print(f"sec3 now    = {q(24):#018x}")
print(f"sec6 result = {q(48):#018x}")
print(f"sec7 alloc  = {q(56):#018x}")
print(f"sec62 L_OPEN(data8 248-read) = {q(62*8):#018x}")
print(f"sec63 L_CLOSE(read_status)   = {q(63*8):#018x}")
print(f"sec43 cmd[0]   = {q(43*8):#018x}")
print(f"sec45 cmd[128] = {q(45*8):#018x}")
# Block 1 : lease+0xc00 .. +0xdf8
print("=== BLOCK 1 (0xc00 region: probe results) ===")
B=512
def c(off):  # lease offset within 0xc00..0xdff -> file
    return q(B + (off-0xc00))
print(f"0xc00 OWN7Z marker = {c(0xc00):#018x} (v10=0x4f574e375a00000a)")
print(f"0xc08 requests     = {c(0xc08):#018x}")
print(f"0xc10 boot         = {c(0xc10):#018x}")
print(f"0xc18 path         = {c(0xc18):#018x}")
print(f"0xc20 vuart 5004/29 auth area:")
for o in range(0xc20,0xc60,8): print(f"    +{o:#x} = {c(o):#018x}")
print(f"0xc80 vuart 5005/13 area:")
for o in range(0xc80,0xcc0,8): print(f"    +{o:#x} = {c(o):#018x}")
print("--- probe_storage @0xd40 (region0 245 read) ---")
print(f"0xd40 s0  accept  = {c(0xd40):#018x}")
print(f"0xd48 ares async  = {c(0xd48):#018x}")
print(f"0xd50 d0  first8  = {c(0xd50):#018x}")
print("--- probe_prerequisites @0xd80 ---")
names=['PREQ','called','port','cret(irq)','pret','dma','mret','closed']
for i,n in enumerate(names):
    print(f"0xd80+{i*8:#x} {n:12} = {c(0xd80+i*8):#018x}")
