import struct
from pathlib import Path

ROOT = Path(r'C:\Users\remus\ps2-netemu-disc')
MODS = ROOT / 'local_only' / 'analysis' / 'p0i' / 'modules'
FW = ROOT / 'local_only' / 'fw493'

for p in sorted(list(MODS.glob('*.elf')) + [FW / 'lv1.elf']):
    d = p.read_bytes()
    for pat in (b'ss_server1', b'ss_server2', b'ss_server3', b'sv_iso', b'sc_iso', b'0x5005', b'PS2_NE', b'rbd0'):
        i = 0
        hits = []
        while True:
            j = d.find(pat, i)
            if j < 0: break
            hits.append(hex(j))
            i = j + 1
            if len(hits) >= 8: break
        if hits:
            print(f'{p.name}: {pat!r} -> {hits}')

# Also inspect ss_server1 op 0x5005 vtable[9] executor 0x8001e724 -> 0x712724 vs 0x713724 in lv1_mem_700000_800000.bin!
d78 = (ROOT / 'local_only' / 'lv1_mem_700000_800000.bin').read_bytes()
d1 = (MODS / 'ss_server1.elf').read_bytes()
# ss_server1 seg0 starts at ELF offset 0x10000 (va 0x80000000), seg1 data at 0x70000 (va 0xc0000000)
for label, va in (('exec_5005_8001e724', 0x8001e724), ('helper_5005_80020638', 0x80020638), ('exec_5004_8001e760', 0x8001e760), ('helper_5004_800207e8', 0x800207e8), ('vtable_5005_800586a8', 0x800586a8)):
    off_elf = 0x10000 + (va - 0x80000000)
    phys = 0x6f4000 + (va - 0x80000000)
    b_elf = d1[off_elf:off_elf+16].hex()
    b_ram = d78[phys - 0x700000 : phys - 0x700000 + 16].hex()
    print(f'{label}: phys=0x{phys:x} match={b_elf==b_ram} elf={b_elf} ram={b_ram}')
