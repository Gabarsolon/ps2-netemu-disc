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
def rd(space, addr, n):
    base=addr&~0xF; h=http(f"http://{HOST}/peek.{space}?{base:x}")
    if not h: return None
    c=parse_view(h,base)
    return c[addr-base:addr-base+n] if c else None

# §1.7 step 3: repoint record to ps2_netemu.self
print("POKE 12b24b=7073325f6e657465"); print(" ->", http(f"http://{HOST}/poke.lv1?12b24b=7073325f6e657465"))
print("POKE 12b253=6d752e73656c6600"); print(" ->", http(f"http://{HOST}/poke.lv1?12b253=6d752e73656c6600"))
time.sleep(0.3)
d=rd('lv1',0x12b238,40)
path=d.split(b'\0')[0].decode('latin1') if d else 'FAIL'
want='/local_sys0/ps2emu/ps2_netemu.self'
print(f"READBACK 12b238 = {path!r}  {'OK' if path==want else 'MISMATCH want '+want}")
