import struct
from pathlib import Path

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
    print("ph%d type=%d flags=%d off=0x%x vaddr=0x%x filesz=0x%x memsz=0x%x" % (i, p_type, p_flags, p_offset, p_vaddr, p_filesz, p_memsz))

hits = []
for p_type, p_flags, p_offset, p_vaddr, p_filesz, p_memsz in segs:
    if p_type != 1:
        continue
    data = elf[p_offset:p_offset + p_filesz]
    for i in range(0, len(data) - 4, 4):
        w = struct.unpack_from(">I", data, i)[0]
        op = w >> 26
        imm = w & 0xFFFF
        if imm in (0x8202, 0x8204, 0x8201) and op in (10, 11):
            ra = (w >> 16) & 31
            crd = (w >> 23) & 7
            hits.append((p_vaddr + i, w, op, crd, ra, imm))

print("\ncandidate compare sites:", len(hits))
for va, w, op, crd, ra, imm in hits:
    print("  0x%08x  %08x  %s cr%d,r%d,0x%x" % (va, w, "cmplwi" if op == 10 else "cmpwi/cmpdi", crd, ra, imm))
