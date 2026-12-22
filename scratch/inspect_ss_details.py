import struct
from pathlib import Path

ROOT = Path(r'C:\Users\remus\ps2-netemu-disc')
MODS = ROOT / 'local_only' / 'analysis' / 'p0i' / 'modules'

def load_elf_mem(path):
    d = path.read_bytes()
    e_phoff = struct.unpack_from('>Q', d, 32)[0]
    phnum = struct.unpack_from('>H', d, 56)[0]
    phes = struct.unpack_from('>H', d, 54)[0]
    segs = []
    for i in range(phnum):
        t, fl, po, pv, pp, fs, ms, _a = struct.unpack_from('>IIQQQQQQ', d, e_phoff + i * phes)
        if t == 1:
            segs.append((pv, po, fs, ms))
    def read_bytes(va, n):
        for pv, po, fs, ms in segs:
            if pv <= va < pv + fs:
                off = va - pv
                return d[po + off:po + off + n]
        return b''
    def read_q(va):
        b = read_bytes(va, 8)
        return struct.unpack('>Q', b)[0] if len(b) == 8 else None
    def read_cstr(va, limit=64):
        b = read_bytes(va, limit)
        if b'\x00' in b:
            b = b[:b.index(b'\x00')]
        return b
    return segs, read_bytes, read_q, read_cstr

segs1, rb1, rq1, rcs1 = load_elf_mem(MODS / 'ss_server1.elf')
print('ss_server1 segs:', [(hex(a), hex(b), hex(c)) for a, b, c, _ in segs1])
for va in (0xc000e378, 0xc000e380, 0xc000e458, 0xc000e330, 0xc000e340):
    val = rq1(va)
    print(f'ss1[0x{va:x}] = {hex(val) if val is not None else None}', end='')
    if val and val >= 0x80000000:
        p2 = rq1(val)
        s = rcs1(val)
        print(f' str={s!r} q={hex(p2) if p2 is not None else None}')
    else:
        print()

# Also inspect 0x33ebe0 and 0x36fe80 in lv1_mem_300000_700000.bin
dump37 = (ROOT / 'local_only' / 'lv1_mem_300000_700000.bin').read_bytes()
for phys in (0x33ebe0, 0x36fe80):
    off = phys - 0x300000
    print(f'dump37[0x{phys:x}]: {dump37[off:off+32].hex()}')

# Search for ss_server1's INQUIRY string table near 0x80054000..0x80060000 or PS-SYSTEM
d1 = (MODS / 'ss_server1.elf').read_bytes()
for needle in (b'PS-SYSTEM', b'PS-SPECIAL', b'SCEI', b'SONY', b'ss_server1', b'rbd0'):
    i = 0
    hits = []
    while True:
        j = d1.find(needle, i)
        if j < 0:
            break
        hits.append(hex(j))
        i = j + 1
    print(f'ss_server1 {needle!r}: {hits}')
