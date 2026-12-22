import sys, urllib.request, time
sys.path.insert(0, r'C:\Users\remus\ps2-netemu-disc\tools')
from dump_lv1_window import parse_view
HOST="192.168.0.169"
def peek_lv2(addr32):
    url=f"http://{HOST}/peek.lv2?{addr32:x}"
    for _ in range(3):
        try:
            with urllib.request.urlopen(url, timeout=20) as r:
                return r.read().decode('latin1')
        except Exception as e:
            time.sleep(0.5)
    return None
def rd(addr,n=4):
    base=addr&~0xF
    h=peek_lv2(base)
    if not h: return None
    c=parse_view(h,base)
    if not c: return None
    s=addr-base; return c[s:s+n]
for addr,exp in [(0xa928,'7d800026'),(0xa944,'7c7f1b78'),(0xaa78,'7be40620'),(0x53bd00,'00000000')]:
    d=rd(addr);
    if d is None: print(f"{addr:#x}: FAIL"); continue
    hx=d.hex(); ok='MATCH' if hx==exp else f'NO-MATCH(want {exp})'
    print(f"{addr:#x} = {hx}  {ok}")
    time.sleep(0.15)
