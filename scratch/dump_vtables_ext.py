import struct
from pathlib import Path

ROOT = Path('.')
data = (ROOT / 'local_only/analysis/p0i/modules/sysmgr_ss.elf').read_bytes()
off, = struct.unpack_from('>Q', data, 0x20)
n, = struct.unpack_from('>H', data, 0x38)
phdrs = [struct.unpack_from('>IIQQQQQQ', data, off + i*0x38) for i in range(n)]

def va_to_off(va):
    for p in phdrs:
        if p[0] == 1 and p[3] <= va < p[3] + p[5]:
            return p[2] + va - p[3]
    return None

vt_sw = 0x8003e2b0
vt_ne = 0x8003e220

print(f"{'Slot':6s} {'PS2_SW_LPAR':24s} {'PS2_NE_LPAR':24s}")
for slot in range(0, 0x100, 8):
    sw_desc, = struct.unpack_from('>Q', data, va_to_off(vt_sw + slot))
    ne_desc, = struct.unpack_from('>Q', data, va_to_off(vt_ne + slot))
    sw_fn, sw_toc = (0, 0)
    ne_fn, ne_toc = (0, 0)
    if sw_desc:
        sw_fn, sw_toc, _ = struct.unpack_from('>QQQ', data, va_to_off(sw_desc))
    if ne_desc:
        ne_fn, ne_toc, _ = struct.unpack_from('>QQQ', data, va_to_off(ne_desc))
    same = "==" if sw_fn == ne_fn else "!="
    print(f"+0x{slot:02x}:  0x{sw_fn:08x} (desc 0x{sw_desc:08x})  {same}  0x{ne_fn:08x} (desc 0x{ne_desc:08x})")
