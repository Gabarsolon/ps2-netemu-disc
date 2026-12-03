#!/usr/bin/env python3
"""Round-7: 4.93 VSH launch-site forensics (offline, read-only).
- dump words around 0xd4e00..0xd4e90 (the li r5,0x4f0 / li r5,0x40 pair)
- find syscall-379 (li r11,0x17b; sc 1) sites
- print strings of interest + TOC
"""
import struct
from pathlib import Path

ROOT = Path(r"C:\Users\remus\ps2-netemu-disc")
vsh = (ROOT / "local_only/vsh_493.elf").read_bytes()
TEXT_V, TEXT_FSZ, TEXT_OFF = 0x10000, 0x6abea8, 0x0
DATA_V, DATA_FSZ, DATA_OFF = 0x6c0000, 0x482b8, 0x6b0000


def off(va):
    if TEXT_V <= va < TEXT_V + TEXT_FSZ:
        return TEXT_OFF + (va - TEXT_V)
    if DATA_V <= va < DATA_V + DATA_FSZ:
        return DATA_OFF + (va - DATA_V)
    return None


def words(va, n):
    o = off(va)
    if o is None:
        return []
    return [struct.unpack_from(">I", vsh, o + 4 * i)[0] for i in range(n)]


print("=== raw words 0xd4e00..0xd4e90 (launch site region) ===")
for va in range(0xd4e00, 0xd4e90, 4):
    w = words(va, 1)[0]
    print("  0x%08x: %08x" % (va, w))

print("\n=== scan for syscall 379 (li r11,0x17b -> sc 1) in text ===")
data = vsh[TEXT_OFF:TEXT_OFF + TEXT_FSZ]
n379 = 0
for i in range(0, len(data) - 8, 4):
    if data[i:i + 4] == b"\x39\x60\x01\x7b":
        nxt = struct.unpack_from(">I", data, i + 4)[0]
        if nxt == 0x44000022:
            n379 += 1
            print("  li r11,379; sc 1 @ vaddr 0x%08x" % (TEXT_V + i))
print("  total li r11,379+sc1 pairs:", n379)

print("\n=== scan for li r11,0x17b alone ===")
c = 0
for i in range(0, len(data) - 4, 4):
    if data[i:i + 4] == b"\x39\x60\x01\x7b":
        c += 1
print("  li r11,0x17b count:", c)

print("\n=== strings ===")
for s in (b"ps2_softemu", b"ps2_netemu", b"ps2_gxemu", b"ps2_emu", b"ps2bootparam", b"--COBRA--",
          b"/dev_hdd0/tmp/game", b"ps2emu"):
    idx = vsh.find(s)
    if idx >= 0:
        va = None
        for v, fsz, o in ((TEXT_V, TEXT_FSZ, TEXT_OFF), (DATA_V, DATA_FSZ, DATA_OFF)):
            if o <= idx < o + fsz:
                va = v + (idx - o)
        end = vsh.find(b"\x00", idx)
        print("  %-22s vaddr %-10s %r" % (s.decode(), hex(va) if va else "?", vsh[idx:end][:70]))
    else:
        print("  %-22s NOT PRESENT" % s.decode())

print("\n=== sysmgr.conf-ish / SELF path strings ===")
for s in (b"sysmgr", b"local_sys0"):
    idx = 0
    n = 0
    while n < 6:
        idx = vsh.find(s, idx)
        if idx < 0:
            break
        va = None
        for v, fsz, o in ((TEXT_V, TEXT_FSZ, TEXT_OFF), (DATA_V, DATA_FSZ, DATA_OFF)):
            if o <= idx < o + fsz:
                va = v + (idx - o)
        end = vsh.find(b"\x00", idx)
        print("  %-10s vaddr %-10s %r" % (s.decode(), hex(va) if va else "?", vsh[idx:end][:50]))
        idx += 1
        n += 1