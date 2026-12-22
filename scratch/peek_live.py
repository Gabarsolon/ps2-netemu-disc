import sys
sys.path.insert(0, r'C:\Users\remus\ps2-netemu-disc\tools')
from dump_lv1_window import peek_lv1, parse_view
def rd(addr,n=32):
    base=addr&~0xF; h=peek_lv1(base)
    if not h: return None
    c=parse_view(h,base)
    if not c: return None
    s=addr-base; return c[s:s+n]
for addr,name,exp in [
 (0x146699,'ps2_entry-on string',b'ps2_entry'),
 (0x1462b8,'PS2_NE_LPAR string',b'PS2_NE_LPAR'),
 (0x118ecc,'SW power-on (code_base 0xFB000)','f821ff91'),
 (0x118ad8,'NE +0xc0 stub (code_base 0xFB000)','386000014e800020'),
 (0x791220,'vtable (dump loc)','00000000c0005cd8'),
]:
    d=rd(addr)
    if d is None: print(f"{addr:#x} {name}: FAIL"); continue
    hx=d.hex(); ok=''
    if exp:
        e=exp if isinstance(exp,bytes) else bytes.fromhex(exp)
        ok='  MATCH' if (d.startswith(e)) else '  no-match'
    print(f"{addr:#x} {name}: {hx}{ok}")
