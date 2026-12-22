import struct
from pathlib import Path
elf = (Path(r'C:\Users\remus\ps2-netemu-disc')/'local_only'/'fw493'/'lv1.elf').read_bytes()
e_phoff=struct.unpack_from('>Q',elf,0x20)[0]; e_sz=struct.unpack_from('>H',elf,0x36)[0]; e_n=struct.unpack_from('>H',elf,0x38)[0]
segs=[]
for i in range(e_n):
    b=e_phoff+i*e_sz
    if struct.unpack_from('>I',elf,b)[0]!=1: continue
    segs.append((struct.unpack_from('>Q',elf,b+0x10)[0],struct.unpack_from('>Q',elf,b+8)[0],struct.unpack_from('>Q',elf,b+0x20)[0]))
def v(o):
    for va,of,fs in segs:
        if of<=o<of+fs: return va+(o-of)
    return None
for lo,hi,tag in [(0x146000,0x147000,'rt-146'),(0x140000,0x150000,'rt-14x')]:
    print(f"=== ptrs {tag} ===")
    seen=0
    for off in range(0,len(elf)-8,4):
        w=struct.unpack_from('>Q',elf,off)[0]
        if lo<=w<hi:
            print(f"off={off:#x} slot_vaddr={v(off):#x} -> {w:#x}"); seen+=1
            if seen>40: print("...more"); break
