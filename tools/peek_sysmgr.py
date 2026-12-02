#!/usr/bin/env python3
"""Read-only peek test: can webMAN /peek.lv1 reach the 0x80000000-based
sysmgr_ss module window, and do the live bytes match the decrypted 4.93
static analysis (docs/P0I)?

Targets (sysmgr_ss.elf vaddrs, P0I 3.1-3.2):
  0x8001dad8  PS2_NE_LPAR vtable +0xc0 stub   expect: 38 60 00 01 4e 80 00 20  (li r3,1; blr)
  0x8001decc  PS2_SW_LPAR +0xc0 power-on impl  expect: valid code (prologue)
  0x8003e220  PS2_NE_LPAR vtable base          expect: 8 pointers 0x8001xxxx
  0x8003b2b8  profile string                   expect: "PS2_NE_LPAR"

Read-only. Uses /peek.lv1 only.
"""
import sys
sys.path.insert(0, r'C:\Users\remus\ps2-netemu-disc\tools')
from dump_lv1_window import peek_lv1, parse_view

TARGETS = [
    (0x8001dad8, 'NE +0xc0 stub', bytes.fromhex('386000014e800020')),
    (0x8001decc, 'SW +0xc0 power-on', None),
    (0x8003e220, 'NE vtable base', None),
    (0x8003b2b8, 'PS2_NE_LPAR string', b'PS2_NE_LPAR'),
]

# also a known-good low addr to prove peek.lv1 itself works this boot
CONTROL = (0x165a14, 'disc-auth FUN_00165a14 (known-good low)', None)

def read_at(addr, nbytes=32):
    base = addr & ~0xF
    html = peek_lv1(base)
    if html is None:
        return None, base
    chunk = parse_view(html, base)
    if not chunk:
        return None, base
    start = addr - base
    return chunk[start:start + nbytes], base

for addr, label, expect in [CONTROL] + TARGETS:
    data, base = read_at(addr)
    if data is None:
        print(f"{addr:#010x} {label}: PEEK FAILED / unparseable (view base {base:#x})")
        continue
    hexs = data.hex()
    allzero = all(b == 0 for b in data)
    allff = all(b == 0xFF for b in data)
    note = ''
    if expect is not None:
        if isinstance(expect, bytes) and expect[:1].isalpha():
            ok = data.startswith(expect)
            note = f"  [{'MATCH' if ok else 'NO-MATCH'} expect ascii {expect!r}; got {data[:16]!r}]"
        else:
            ok = data.startswith(expect)
            note = f"  [{'MATCH' if ok else 'NO-MATCH'} expect {expect.hex()}]"
    flag = ' <ALL-ZERO>' if allzero else (' <ALL-FF>' if allff else '')
    print(f"{addr:#010x} {label}: {hexs}{flag}{note}")
