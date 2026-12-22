import sys, time
sys.path.insert(0, r'C:\Users\remus\ps2-netemu-disc\tools')
from dump_lv1_window import peek_lv1, parse_view
def rd(addr,n=32):
    base=addr&~0xF; h=peek_lv1(base)
    if not h: return None
    c=parse_view(h,base)
    if not c: return None
    s=addr-base; return c[s:s+n]
def u32(addr):
    d=rd(addr,4); return int.from_bytes(d,'big') if d else None
def u64(addr):
    d=rd(addr,8); return int.from_bytes(d,'big') if d else None

# PS2_SW record path (round-7 §1a)
d=rd(0x12b238,36)
print('PS2_SW path @0x12b238 =', (d.split(b"\0")[0].decode('latin1') if d else 'FAIL'))
d2=rd(0x12b36c,4); print('PS2_SW ability @0x12b36c =', hex(int.from_bytes(d2,"big")) if d2 else 'FAIL', '(want 0x201226d, bit0x8 set)')
d3=rd(0x12b528,36); print('PS2_NE path @0x12b528 =', (d3.split(b"\0")[0].decode('latin1') if d3 else 'FAIL'))

# SM object gate (round-7 §0.1): index @ c0000590 -> phys 0x798590 ; table c000d1b0 -> 0x7a01b0
idx=u32(0x798590); print('SM obj index @0x798590 =', hex(idx) if idx is not None else 'FAIL')
print('SM obj ptr table @0x7a01b0 (4 x u64):')
ptrs=[]
for i in range(4):
    p=u64(0x7a01b0+i*8); ptrs.append(p)
    print('  [%d] = %s'%(i, hex(p) if p else 'FAIL'))
# inspect each non-null pointer's type (+0x18) and ability (+0x1c8); pointers are LV1 vaddr 0xc0.. -> phys -0xc0000000+0x793000
def v2p(v):
    if v is None: return None
    if 0xc0000000<=v<0xc0800000: return v-0xc0000000+0x793000
    return None
for i,p in enumerate(ptrs):
    ph=v2p(p)
    if not ph: continue
    t=u32(ph+0x18); ab=u32(ph+0x1c8)
    print('  obj[%d] phys %x type@+0x18=%s ability@+0x1c8=%s'%(i,ph, hex(t) if t is not None else '?', hex(ab) if ab is not None else '?'))
    time.sleep(0.1)
