import struct
from pathlib import Path

ROOT = Path(r"C:\Users\remus\ps2-netemu-disc")
elf = (ROOT / "local_only/p16_service_context/lv2_kernel.elf").read_bytes()

targets = {
    "sys_sm_shutdown 0x800000000000a928": struct.pack(">Q", 0x800000000000a928),
    "sys_sm_shutdown off 0xa928": struct.pack(">I", 0xa928),
}
for name, pat in targets.items():
    print("==", name)
    i = elf.find(pat)
    n = 0
    while i != -1 and n < 8:
        # map file offset to vaddr
        va = None
        for off, base, sz in ((0x10000, 0x8000000000000000, 0x352230),):
            if off <= i < off + sz:
                va = base + (i - off)
        print("   file 0x%x  va %s" % (i, hex(va) if va else "?"))
        i = elf.find(pat, i + 1)
        n += 1
