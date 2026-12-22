import sys, urllib.request, time
sys.path.insert(0, r'C:\Users\remus\ps2-netemu-disc\tools')
from dump_lv1_window import parse_view
HOST="192.168.0.169"
def http(url):
    for _ in range(3):
        try:
            with urllib.request.urlopen(url, timeout=20) as r: return r.read().decode('latin1')
        except Exception: time.sleep(0.5)
    return None
def rd(addr, n):
    base=addr&~0xF; h=http(f"http://{HOST}/peek.lv2?{base:x}")
    if not h: return None
    c=parse_view(h,base)
    return c[addr-base:addr-base+n] if c else None

tramp=[
 (0x53bd80,"3d6b8000616b0940"),
 (0x53bd88,"5460043e2ba08204"),
 (0x53bd90,"409e000860038202"),
 (0x53bd98,"7c0058ac4c00012c"),
 (0x53bda0,"7c005fac4e00012c"),
 (0x53bda8,"7c7f1b784baceb9c"),
]
# trampoline FIRST
for a,w in tramp:
    http(f"http://{HOST}/poke.lv2?{a:x}={w}"); time.sleep(0.15)
# then hook word
http(f"http://{HOST}/poke.lv2?a944=4853143c7c9c2378"); time.sleep(0.3)

# readback
fail=0
h=rd(0xa944,8)
ok = h and h.hex()=='4853143c7c9c2378'
print(f"hook a944 = {h.hex() if h else 'FAIL'}  {'OK' if ok else 'MISMATCH want 4853143c7c9c2378'}"); fail+=0 if ok else 1
for a,w in tramp:
    d=rd(a,8); ok = d and d.hex()==w
    print(f"tramp {a:x} = {d.hex() if d else 'FAIL'}  {'OK' if ok else 'MISMATCH want '+w}"); fail+=0 if ok else 1
print(f"\n=== {'ARMED OK' if fail==0 else 'FAIL='+str(fail)+' -> REVERT'} ===")
