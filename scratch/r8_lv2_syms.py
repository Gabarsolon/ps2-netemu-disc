import struct
from pathlib import Path

ROOT = Path(r"C:\Users\remus\ps2-netemu-disc")
elf = (ROOT / "local_only/p16_service_context/lv2_kernel.elf").read_bytes()
e_shoff = struct.unpack_from(">Q", elf, 0x28)[0]
e_shentsize, e_shnum, e_shstrndx = struct.unpack_from(">HHH", elf, 0x3a)
print("shoff=0x%x shentsize=%d shnum=%d shstrndx=%d" % (e_shoff, e_shentsize, e_shnum, e_shstrndx))
secs = []
for i in range(e_shnum):
    o = e_shoff + i * e_shentsize
    name, typ, flags, addr, off, size, link, info, align, entsize = struct.unpack_from(">IIQQQQIIQQ", elf, o)
    secs.append((name, typ, flags, addr, off, size, link, info, align, entsize))
strtab_off = secs[e_shstrndx][4]
def sname(n):
    e = elf.index(b"\0", strtab_off + n)
    return elf[strtab_off + n:e].decode(errors="ignore")
for i, s in enumerate(secs):
    print("%2d %-20s type=%d addr=0x%x off=0x%x size=0x%x link=%d entsize=%d" % (i, sname(s[0]), s[1], s[3], s[4], s[5], s[6], s[9]))

# symbol tables?
for i, s in enumerate(secs):
    if s[1] == 2:  # SYMTAB
        strsec = secs[s[6]]
        stroff = strsec[4]
        n = s[5] // s[9]
        print("\nSYMTAB sec %d entries=%d" % (i, n))
        cnt = 0
        for k in range(min(n, 400000)):
            o = s[4] + k * s[9]
            nm, val, sz, info, other, shndx = struct.unpack_from(">IIBBH", elf, o)
            if nm == 0 and val == 0:
                continue
            e = elf.index(b"\0", stroff + nm)
            name = elf[stroff + nm:e].decode(errors="ignore")
            if any(t in name for t in ("sm_shutdown", "sm_", "shutdown", "syscall")):
                print("  %-50s 0x%x" % (name, val))
                cnt += 1
        print("  matched:", cnt)
