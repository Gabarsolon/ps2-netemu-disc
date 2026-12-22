import sys, urllib.request, time
sys.path.insert(0, r'C:\Users\remus\ps2-netemu-disc\tools')
from dump_lv1_window import parse_view
HOST="192.168.0.169"
def peek_lv2(addr32):
    url=f"http://{HOST}/peek.lv2?{addr32:x}"
    for _ in range(3):
        try:
            with urllib.request.urlopen(url, timeout=20) as r: return r.read().decode('latin1')
        except Exception: time.sleep(0.5)
    return None
def word(addr):
    base=addr&~0xF; h=peek_lv2(base)
    if not h: return None
    c=parse_view(h,base)
    if not c: return None
    s=addr-base; return int.from_bytes(c[s:s+4],'big')

def dec(pc,w):
    op=w>>26
    if op==18:  # b
        li=w&0x03fffffc
        if li&0x02000000: li-=0x04000000
        tgt=(li if (w>>1)&1 else pc+li)&0xffffffff
        return f"b{'l' if w&1 else ''} 0x{tgt:x}"
    if op==16:  # bc
        bd=w&0xfffc
        if bd&0x8000: bd-=0x10000
        tgt=(bd if (w>>1)&1 else pc+bd)&0xffffffff
        return f"bc 0x{tgt:x}"
    if op==15: return f"lis r{(w>>21)&31},{hex(w&0xffff)}"
    if op==14: return f"li/addi r{(w>>21)&31},r{(w>>16)&31},{hex(w&0xffff)}"
    if op==24: return f"ori r{(w>>16)&31},r{(w>>21)&31},{hex(w&0xffff)}"
    if op==31 and ((w>>1)&0x3ff)==0: return f"cmp cr{(w>>23)&7},r{(w>>16)&31},r{(w>>11)&31}"
    if op==31 and ((w>>1)&0x3ff)==32: return f"cmpl cr{(w>>23)&7},r{(w>>16)&31},r{(w>>11)&31}"
    if op==11: return f"cmpi cr{(w>>23)&7},r{(w>>16)&31},{hex(w&0xffff)}"
    if op==10: return f"cmpli cr{(w>>23)&7},r{(w>>16)&31},{hex(w&0xffff)}"
    if w==0x4e800020: return "blr"
    return ""

import sys as _s
start=int(_s.argv[1],16) if len(_s.argv)>1 else 0x5210f8
n=int(_s.argv[2]) if len(_s.argv)>2 else 48
for i in range(n):
    a=start+i*4; w=word(a)
    if w is None: print(f"{a:x}: FAIL"); break
    print(f"{a:x}: {w:08x}  {dec(a,w)}")
    time.sleep(0.12)
