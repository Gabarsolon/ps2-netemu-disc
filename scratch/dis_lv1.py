import struct, sys
from pathlib import Path

base = 0x100000
d = Path(r'C:\Users\remus\ps2-netemu-disc\local_only\lv1_mem_100000_300000.bin').read_bytes()

start = 0x165a00
end   = 0x165d20

def w(addr):
    return struct.unpack_from('>I', d, addr-base)[0]

def dis(i, addr):
    op = i >> 26
    # minimal decode of the instructions we care about
    rt = (i>>21)&31; ra=(i>>16)&31; rb=(i>>11)&31; si=i&0xffff
    sis = si-0x10000 if si&0x8000 else si
    if op==14:  return f"li/addi r{rt},r{ra},{sis}" if ra else f"li r{rt},{sis}"
    if op==15:  return f"addis r{rt},r{ra},{sis}"
    if op==11:  return f"cmpi cr{rt>>2},r{ra},{sis}"
    if op==10:  return f"cmpli cr{rt>>2},r{ra},{si}"
    if op==32:  return f"lwz r{rt},{sis}(r{ra})"
    if op==36:  return f"stw r{rt},{sis}(r{ra})"
    if op==24:  return f"ori r{ra},r{rt},{si}"
    if op==58:  return f"ld r{rt},{sis&~3}(r{ra})"
    if op==62:  return f"std r{rt},{sis&~3}(r{ra})"
    if op==16:  # bc
        bo=(i>>21)&31; bi=(i>>16)&31; bd=i&0xfffc
        if bd&0x8000: bd-=0x10000
        return f"bc {bo},{bi},{addr+bd:#x}  (cr{bi>>2} bit{bi&3})"
    if op==18:  # b
        li=i&0x3fffffc
        if li&0x2000000: li-=0x4000000
        aa=i&2; lk=i&1
        tgt = li if aa else addr+li
        return f"b{'l' if lk else ''}{'a' if aa else ''} {tgt:#x}"
    if op==31:
        xo=(i>>1)&0x3ff
        if xo==444: return f"or r{ra},r{rt},r{rb}" + ("  (mr)" if rt==rb else "")
        if xo==339: return f"mfspr r{rt},..."
        if xo==467: return f"mtspr ...,r{rt}"
        if xo==0:   return f"cmp cr{rt>>2},r{ra},r{rb}"
        if xo==32:  return f"cmpl cr{rt>>2},r{ra},r{rb}"
        return f".long {i:#010x} (op31 xo={xo})"
    return f".long {i:#010x} (op{op})"

for addr in range(start, end, 4):
    i = w(addr)
    mark = ""
    if addr in (0x165b44,0x165b54,0x165cc0,0x165cd0): mark=" <=== SITE"
    print(f"{addr:#08x}: {i:08x}  {dis(i,addr)}{mark}")
