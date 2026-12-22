import struct, sys
from pathlib import Path
base=0x100000
d=Path(r'C:\Users\remus\ps2-netemu-disc\local_only\lv1_mem_100000_300000.bin').read_bytes()
def w(a): return struct.unpack_from('>I',d,a-base)[0]
def dis(i,addr):
    op=i>>26; rt=(i>>21)&31; ra=(i>>16)&31; rb=(i>>11)&31; si=i&0xffff
    sis=si-0x10000 if si&0x8000 else si
    if op==14: return (f"li r{rt},{sis}" if ra==0 else f"addi r{rt},r{ra},{sis}")
    if op==15: return f"addis r{rt},r{ra},{sis}"
    if op==11: return f"cmpi cr{rt>>2},r{ra},{sis}"
    if op==10: return f"cmpli cr{rt>>2},r{ra},{si}"
    if op==32: return f"lwz r{rt},{sis}(r{ra})"
    if op==36: return f"stw r{rt},{sis}(r{ra})"
    if op==24: return f"ori r{ra},r{rt},{si}"
    if op==7:  return f"mulli r{rt},r{ra},{sis}"
    if op==58: return f"ld r{rt},{sis&~3}(r{ra})"
    if op==62: return f"std r{rt},{sis&~3}(r{ra})"
    if op==18:
        li=i&0x3fffffc
        if li&0x2000000: li-=0x4000000
        tgt=li if (i&2) else addr+li
        return f"b{'l' if i&1 else ''}{'a' if i&2 else ''} {tgt&0xffffffff:#x}"
    if op==16:
        bo=(i>>21)&31; bi=(i>>16)&31; bd=i&0xfffc
        if bd&0x8000: bd-=0x10000
        return f"bc {bo},{bi},{addr+bd:#x}"
    if op==19: return "blr/bctr" if i==0x4e800020 else f".op19 {i:#010x}"
    if op==31:
        xo=(i>>1)&0x3ff
        if xo==444: return f"mr r{ra},r{rt}" if rt==rb else f"or r{ra},r{rt},r{rb}"
        if xo==339: return f"mfspr r{rt}"
        if xo==467: return f"mtspr r{rt}"
        if xo==0:  return f"cmp cr{rt>>2},r{ra},r{rb}"
        return f".op31 xo={xo}"
    return f".long {i:#010x} (op{op})"
start=int(sys.argv[1],16) if len(sys.argv)>1 else 0x167d50
end=int(sys.argv[2],16) if len(sys.argv)>2 else 0x167e60
for a in range(start,end,4):
    print(f"{a:#08x}: {w(a):08x}  {dis(w(a),a)}")
