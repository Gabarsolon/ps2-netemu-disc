import struct
from pathlib import Path
from collections import Counter

ROOT = Path(r"C:\Users\remus\ps2-netemu-disc")
elf = (ROOT / "local_only/p16_service_context/lv2_kernel.elf").read_bytes()
e_phoff = struct.unpack_from(">Q", elf, 0x20)[0]
e_phentsize, e_phnum = struct.unpack_from(">HH", elf, 0x36)
segs = []
for i in range(e_phnum):
    o = e_phoff + i * e_phentsize
    p_type, p_flags = struct.unpack_from(">II", elf, o)
    p_offset, p_vaddr, p_paddr, p_filesz, p_memsz = struct.unpack_from(">QQQQQ", elf, o + 8)
    segs.append((p_type, p_flags, p_offset, p_vaddr, p_filesz, p_memsz))

text = segs[0]
data = elf[text[2]:text[2] + text[4]]
base = text[3]

print("--- any instruction whose 16-bit imm == 0x8202/0x8204 (op counts) ---")
c = Counter()
for i in range(0, len(data) - 4, 4):
    w = struct.unpack_from(">I", data, i)[0]
    if (w & 0xFFFF) in (0x8202, 0x8204):
        c[w >> 26] += 1
print(c)

print("--- raw byte occurrences of 00 00 82 02 / 00 00 82 04 in text ---")
for pat, name in ((b"\x00\x00\x82\x02", "8202"), (b"\x00\x00\x82\x04", "8204")):
    idx = data.find(pat)
    n = 0
    while idx != -1 and n < 12:
        print("  %s @ 0x%08x (file 0x%x)" % (name, base + idx, text[2] + idx))
        idx = data.find(pat, idx + 1)
        n += 1

print("--- imm 0x4f0 / 0x40 compare-ish sites (op 10/11) ---")
n = 0
for i in range(0, len(data) - 4, 4):
    w = struct.unpack_from(">I", data, i)[0]
    op = w >> 26
    if op in (10, 11) and (w & 0xFFFF) in (0x4F0, 0x40):
        print("  cmp? 0x%08x %08x imm=0x%x" % (base + i, w, w & 0xFFFF))
        n += 1
        if n > 20:
            break
