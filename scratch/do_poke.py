import sys, urllib.request
sys.path.insert(0, r'C:\Users\remus\ps2-netemu-disc\tools')
from dump_lv1_window import peek_lv1, parse_view
HOST="192.168.0.169"
ADDR=0x118ad8
def rd(a,n=8):
    base=a&~0xF; c=parse_view(peek_lv1(base),base); s=a-base; return c[s:s+n]
before=rd(ADDR)
print("before:", before.hex())
assert before[:4]==bytes.fromhex("38600001"), f"unexpected stub: {before.hex()}"
url=f"http://{HOST}/poke.lv1?{ADDR:x}=480003f4"
with urllib.request.urlopen(url, timeout=15) as r:
    print("poke status:", r.status)
after=rd(ADDR)
print("after: ", after.hex())
print("VERIFY:", "OK stub->b 0x118ecc" if after[:4]==bytes.fromhex("480003f4") else "FAILED")
