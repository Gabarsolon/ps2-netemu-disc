#!/usr/bin/env python3
"""Round-6 follow-up (read-only, fail-open): locate the sysmgr_ss DATA segment
in LV1 physical memory.

sysmgr_ss.elf LOADs: text vaddr 0x80000000 (phys window +0xFB000 /
+0x10B000 per reference/AGY_ROUND6_FINDINGS.md 8.2) and data vaddr 0xc0000000
(filesz 0xce88 / memsz 0xdd58). The data segment is NOT in the local dump
lv1_mem_100000_300000.bin (verified: TOC[c000c478] and the OPD slots absent),
so its phys must be found live to make these peekable:
  - TOC[c000c478] slot (holds 0xc000d35b, the LPAR extra-param struct base)
  - the struct itself (length byte c000d35f, block c000d36b)
  - the PS2_SW record image-path string anchor P3 needs

Signature searched: the OPD entry for the LPAR construct 0x80020d78, i.e.
16 bytes  00 00 00 00 00 00 00 00  00 00 00 00 80 02 0d 78
(vaddr c00067d0), plus the 8-byte TOC base 0xc0012f40 as a fallback.

Usage: python r6_find_data_seg.py [hex_start hex_end]
Read-only: /peek.lv1 only, 512-byte views.
"""
import sys
sys.path.insert(0, r'C:\Users\remus\ps2-netemu-disc\tools')
from dump_lv1_window import peek_lv1, parse_view

HOST_OK = True
SIG_OPD = bytes.fromhex('0000000000000000' + '0000000080020d78')
SIG_TOC = bytes.fromhex('00000000c0012f40')

start = int(sys.argv[1], 16) if len(sys.argv) > 1 else 0x130000
end = int(sys.argv[2], 16) if len(sys.argv) > 2 else 0x180000
VIEW = 512

print(f'scanning phys {start:#x}..{end:#x} for the sysmgr_ss data segment')
print(f'  OPD signature (16B): {SIG_OPD.hex()}')
print(f'  TOC-base signature (8B): {SIG_TOC.hex()}')

found = []
toc_hits = []
addr = start & ~(VIEW - 1)
n_views = 0
fails = 0
while addr < end:
    try:
        html = peek_lv1(addr)
    except Exception as e:
        fails += 1
        print(f'  view {addr:#x}: peek error {type(e).__name__} (fail #{fails}), retrying once')
        try:
            html = peek_lv1(addr)
        except Exception as e2:
            print(f'  view {addr:#x}: retry failed too ({type(e2).__name__}), skipping')
            addr += VIEW
            continue
    chunk = parse_view(html, addr) if html else None
    n_views += 1
    if n_views % 64 == 0:
        print(f'  ... {n_views} views, at phys {addr:#x}', flush=True)
    if chunk:
        i = chunk.find(SIG_OPD)
        if i >= 0:
            found.append(addr + i)
            print(f'  OPD hit at phys {addr + i:#x}  (view {addr:#x} + {i})')
        j = chunk.find(SIG_TOC)
        if j >= 0 and len(toc_hits) < 6:
            toc_hits.append(addr + j)
            print(f'  TOC-base value at phys {addr + j:#x} (view {addr:#x} + {j})')
        # also catch the view-sized straddle
        if SIG_OPD[:8] in chunk[-8:] or SIG_TOC[:4] in chunk[-4:]:
            try:
                html2 = peek_lv1(addr + VIEW)
            except Exception:
                html2 = None
            if html2:
                c2 = parse_view(html2, addr + VIEW)
                if c2:
                    tail = chunk[-16:] + c2[:16]
                    k = tail.find(SIG_OPD)
                    if k >= 0:
                        found.append(addr + VIEW - 16 + k)
                        print(f'  OPD hit (straddle) at phys {addr + VIEW - 16 + k:#x}')
    addr += VIEW

print(f'done: {n_views} views read')
if found:
    base = found[0] - 0x67d0
    print(f'data segment base (if OPD at vaddr c00067d0): phys {base:#x}')
    print(f'  -> TOC[c000c478] slot at phys {base + 0xc478:#x} (holds c000d35b)')
    print(f'  -> extra-param struct at phys {base + 0xd35b:#x}')
    print(f'  -> length byte c000d35f at phys {base + 0xd35f:#x}')
    print(f'  -> block c000d36b at phys {base + 0xd36b:#x}')
else:
    print('OPD signature NOT found in this range; TOC-base hits:', [hex(x) for x in toc_hits])