import sys, urllib.request, time
sys.path.insert(0, r'C:\Users\remus\ps2-netemu-disc\tools')
from dump_lv1_window import parse_view
HOST="192.168.0.169"
def peek(space, addr32):
    url=f"http://{HOST}/peek.{space}?{addr32:x}"
    for _ in range(3):
        try:
            with urllib.request.urlopen(url, timeout=20) as r: return r.read().decode('latin1')
        except Exception: time.sleep(0.5)
    return None
def rd(space, addr, n):
    base=addr&~0xF; h=peek(space, base)
    if not h: return None
    c=parse_view(h,base)
    if not c: return None
    s=addr-base; return c[s:s+n]

fail=0
# record path (lv1)
d=rd('lv1',0x12b238,40)
path=d.split(b'\0')[0].decode('latin1') if d else 'FAIL'
want='/local_sys0/ps2emu/ps2_softemu.self'
ok = path==want
print(f"[rec ] 12b238 = {path!r}  {'OK' if ok else 'MISMATCH want '+want}")
fail += 0 if ok else 1
ab=rd('lv1',0x12b36c,4)
abx=int.from_bytes(ab,'big') if ab else None
print(f"[rec ] ability 12b36c = {hex(abx) if abx is not None else 'FAIL'}  (want 0x201226d, bit0x8)")

# §1.6 table
# 1: 5308b0 signature
sig=rd('lv2',0x5308b0,16)
sigexp=bytes.fromhex('8129000 0 3d29ffff 3929 00a0 2b89 0001'.replace(' ',''))
ok = sig==sigexp
print(f"[1.6-1] 5308b0 = {sig.hex() if sig else 'FAIL'}  {'OK' if ok else 'MISMATCH want '+sigexp.hex()}")
fail += 0 if ok else 1
# 2: 530798 prologue
p=rd('lv2',0x530798,8)
ok = p and p.hex()=='7c0802a6fba1ffe8'
print(f"[1.6-2] 530798 = {p.hex() if p else 'FAIL'}  {'OK' if ok else 'MISMATCH want 7c0802a6fba1ffe8'}")
fail += 0 if ok else 1
# 3: aab8 CRITICAL
c=rd('lv2',0xaab8,4)
cx=c.hex() if c else 'FAIL'
if cx=='7fe6fb78':
    print(f"[1.6-3] aab8 = {cx}  OK (Cobra kernel patch LIVE)")
elif cx=='60000004':
    print(f"[1.6-3] aab8 = {cx}  **STOP** (Cobra hook ABSENT - optical-fatal path)"); fail+=100
else:
    print(f"[1.6-3] aab8 = {cx}  UNEXPECTED - investigate"); fail+=100
# 4: a940 row
row=rd('lv2',0xa940,16)
h944=row[4:8].hex() if row else ''
h948=row[8:12].hex() if row else ''
ok = h944=='7c7f1b78' and h948=='7c9c2378'
print(f"[1.6-4] a944={h944} a948={h948}  {'OK' if ok else 'MISMATCH want 7c7f1b78 / 7c9c2378'}")
fail += 0 if ok else 1
# 5: trampoline region all-zero (0x53bd80..+48)
z=rd('lv2',0x53bd80,48)
ok = z==b'\0'*48
print(f"[1.6-5] 53bd80..+48 all-zero = {'OK' if ok else 'NOT FREE: '+ (z.hex() if z else 'FAIL')}")
fail += 0 if ok else 1
# 6: 5308d4 informational
i=rd('lv2',0x5308d4,8)
print(f"[1.6-6] 5308d4 = {i.hex() if i else 'FAIL'}  (informational; round-7 trampoline must NOT be armed)")

print(f"\n=== {'ALL PRE-FLIGHT PASS' if fail==0 else 'FAIL count='+str(fail)+' -> DO NOT ARM'} ===")
