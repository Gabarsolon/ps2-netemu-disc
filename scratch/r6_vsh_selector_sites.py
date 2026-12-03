import struct

ELF = r"C:\Users\remus\ps2-netemu-disc\local_only\vsh_493.elf"
d = open(ELF, "rb").read()
e_phoff = struct.unpack_from(">Q", d, 0x20)[0]
e_phentsize = struct.unpack_from(">H", d, 0x36)[0]
e_phnum = struct.unpack_from(">H", d, 0x38)[0]
segs = []
for i in range(e_phnum):
    off = e_phoff + i * e_phentsize
    p_type, p_flags = struct.unpack_from(">II", d, off)
    p_offset, p_vaddr, p_paddr, p_filesz, p_memsz = struct.unpack_from(">QQQQQ", d, off + 8)
    if p_type == 1:
        segs.append((p_offset, p_vaddr, p_filesz, p_memsz))
        print(f"LOAD off={p_offset:#x} vaddr={p_vaddr:#x} filesz={p_filesz:#x} memsz={p_memsz:#x}")

def o2v(o):
    for p_offset, p_vaddr, p_filesz, p_memsz in segs:
        if p_offset <= o < p_offset + p_filesz:
            return p_vaddr + (o - p_offset)
    return None

pats = {
    'li r3,0x8201': '38608201',
    'li r3,0x8202': '38608202',
    'li r3,0x8203': '38608203',
    'li r3,0x8204': '38608204',
    'li r4,0x8201': '38808201',
    'li r4,0x8202': '38808202',
    'li r4,0x8204': '38808204',
    'li r5,0x8201': '38a08201',
    'li r5,0x8202': '38a08202',
    'li r5,0x8204': '38a08204',
    'li r3,0x4F0': '386004f0',
    'li r4,0x4F0': '388004f0',
    'li r5,0x4F0': '38a004f0',
    'li r3,0x40': '38600040',
    'li r4,0x40': '38800040',
    'li r5,0x40': '38a00040',
    'li r3,0x1100': '38601100',
    'lis r3,0x82': '3c608200',
    'lis r4,0x82': '3c808200',
    'ori r3,r3,0x04': '60638204',
    'ori r4,r4,0x04': '60848204',
}
for name, hexs in pats.items():
    pat = bytes.fromhex(hexs)
    hits = []
    s = 0
    while True:
        i = d.find(pat, s)
        if i < 0:
            break
        v = o2v(i)
        if v is not None:
            hits.append(v)
        s = i + 1
    print(f"{name}: {len(hits)} in-seg hit(s)" + ("" if not hits else " @ " + ", ".join(hex(h) for h in hits[:10])))