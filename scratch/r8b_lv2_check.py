import struct
from pathlib import Path
ROOT = Path(r"C:\Users\remus\ps2-netemu-disc")
for rel in ["local_only/p16_service_context/lv2_kernel.elf",
            "local_only/fw355/out/lv2_kernel.elf"]:
    elf = (ROOT / rel).read_bytes()
    print("=" * 70)
    print(rel, len(elf))
    e_entry = struct.unpack_from(">Q", elf, 0x18)[0]
    e_phoff = struct.unpack_from(">Q", elf, 0x20)[0]
    e_shoff = struct.unpack_from(">Q", elf, 0x28)[0]
    e_phentsize, e_phnum = struct.unpack_from(">HH", elf, 0x36)
    e_shentsize, e_shnum, e_shstrndx = struct.unpack_from(">HHH", elf, 0x3a)
    print("entry=0x%x phoff=0x%x shoff=0x%x phnum=%d shnum=%d" % (e_entry, e_phoff, e_shoff, e_phnum, e_shnum))
    for i in range(e_phnum):
        o = e_phoff + i * e_phentsize
        p_type, p_flags, p_off, p_vaddr, p_paddr, p_filesz, p_memsz, p_align = struct.unpack_from(">IIQQQQQQ", elf, o)
        print("  PH%d type=%d flags=%d off=0x%x vaddr=0x%x filesz=0x%x memsz=0x%x" % (i, p_type, p_flags, p_off, p_vaddr, p_filesz, p_memsz))
    # sections
    secs = []
    for i in range(e_shnum):
        o = e_shoff + i * e_shentsize
        name, typ, flags, addr, off, size, link, info, align, entsize = struct.unpack_from(">IIQQQQIIQQ", elf, o)
        secs.append((name, typ, flags, addr, off, size, link, info, align, entsize))
    stroff = secs[e_shstrndx][4]
    def sname(n):
        e = elf.index(b"\0", stroff + n)
        return elf[stroff + n:e].decode(errors="ignore")
    for i, s in enumerate(secs):
        if s[5] == 0:
            continue
        print("  SH%-2d %-22s type=%d flags=0x%x addr=0x%x off=0x%x size=0x%x" % (i, sname(s[0]), s[1], s[2], s[3], s[4], s[5]))
    # version strings
    for pat in (b"4.93", b"4.89", b"3.55", b"4.82"):
        idx = elf.find(pat)
        if idx > 0:
            print("  found %r at file offset 0x%x" % (pat, idx))