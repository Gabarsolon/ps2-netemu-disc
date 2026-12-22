import struct
from pathlib import Path

ROOT = Path(r'C:\Users\remus\ps2-netemu-disc')
MODS = ROOT / 'local_only' / 'analysis' / 'p0i' / 'modules'
d37 = (ROOT / 'local_only' / 'lv1_mem_300000_700000.bin').read_bytes()
d13 = (ROOT / 'local_only' / 'lv1_mem_100000_300000.bin').read_bytes()
d78 = (ROOT / 'local_only' / 'lv1_mem_700000_800000.bin').read_bytes()

# Check where strings/OPDs of ss_server1/sysmgr_ss/ss_server3 live across all three dumps (0x100000..0x800000)
def find_all(buf, base, pat, tag):
    i = 0
    out = []
    while True:
        j = buf.find(pat, i)
        if j < 0: break
        out.append(hex(base + j))
        i = j + 1
    if out:
        print(f'{tag}: {out[:12]} (total {len(out)})')

for pat, name in (
    (bytes.fromhex('f821ff517c0802a6fba10098fbc100a0'), 'ss1_op5005_helper_entry'),
    (bytes.fromhex('f821ff717c0802a6fba100787c7d1b78'), 'ss1_op5005_exec_entry'),
    (bytes.fromhex('812100703d29ffff392900a02b890001'), 'ss1_profile_ff60'),
    (bytes.fromhex('f97d00007c004838'), 'sysmgr_A_ability'),
    (bytes.fromhex('f80300604e800020386000014e800020'), 'sysmgr_B_bridge'),
    (b'PS-SYSTEM', 'str_PS_SYSTEM'),
    (b'HW: not ps2 disc', 'str_not_ps2_disc'),
    (b'sv_iso_spu', 'str_sv_iso_spu'),
    (b'ss_server1.fself', 'str_ss_server1_fself'),
):
    for buf, base, dn in ((d13, 0x100000, '100-300'), (d37, 0x300000, '300-700'), (d78, 0x700000, '700-800')):
        find_all(buf, base, pat, f'{dn} {name}')
