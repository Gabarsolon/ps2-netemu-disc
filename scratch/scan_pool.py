import struct
from pathlib import Path
elf=(Path(r'C:\Users\remus\ps2-netemu-disc')/'local_only'/'fw493'/'lv1.elf').read_bytes()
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
targets={}
for off in range(0,len(elf)-8,4):
    w=struct.unpack_from('>Q',elf,off)[0]
    if 0x400000<=w<0x480000:
        targets.setdefault(w,[]).append(off)
print(f"distinct targets in 0x400000..0x480000: {len(targets)}")
ks=sorted(targets)
# show those near the pci-bus strings 0x46d3a9/0x46d3d9
for t in ks:
    if 0x46c000<=t<0x46e000:
        print(f"target {t:#x}  slots={[hex(v(o)) for o in targets[t][:4]]}")
# nearest pool base <= 0x46d3a9
below=[t for t in ks if t<=0x46d3a9]
print("nearest<=0x46d3a9:", hex(below[-1]) if below else None, "delta", hex(0x46d3a9-below[-1]) if below else None)
