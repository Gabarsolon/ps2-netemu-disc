import sys, urllib.request
sys.path.insert(0, r'C:\Users\remus\ps2-netemu-disc\tools')
from dump_lv1_window import peek_lv1, parse_view
HOST="192.168.0.169"
def rd(a,n=4):
    base=a&~0xF; c=parse_view(peek_lv1(base),base); s=a-base; return c[s:s+n]
def poke(a,word_hex):
    url=f"http://{HOST}/poke.lv1?{a:x}={word_hex}"
    with urllib.request.urlopen(url,timeout=15) as r: return r.status
SITES=[(0x165b44,'409e0070'),(0x165b4c,'409e0068')]
NOP='60000000'
mode=sys.argv[1] if len(sys.argv)>1 else 'apply'
if mode=='apply':
    for a,exp in SITES:
        b=rd(a).hex()
        assert b==exp, f"{a:#x} expected {exp} got {b}"
    for a,exp in SITES:
        st=poke(a,NOP); af=rd(a).hex()
        print(f"{a:#x}: {exp} -> {af}  poke={st}  {'OK' if af==NOP else 'FAIL'}")
elif mode=='restore':
    for a,exp in SITES:
        st=poke(a,exp); af=rd(a).hex()
        print(f"{a:#x}: -> {af}  restore={st}  {'OK' if af==exp else 'FAIL'}")
elif mode=='check':
    for a,exp in SITES:
        print(f"{a:#x}: live={rd(a).hex()} (orig {exp}, nop {NOP})")
