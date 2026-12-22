import struct
from pathlib import Path

ROOT = Path(r"C:\Users\remus\ps2-netemu-disc")
elf = (ROOT / "local_only/p16_service_context/lv2_kernel.elf").read_bytes()
segs = ((0x10000, 0x8000000000000000, 0x352230), (0x362280, 0x8000000000352280, 0x16ce0))
COMMON = 0x800000000034fbb0

for off, base, size in segs:
    data = elf[off:off + size]
    print("segment base 0x%x size 0x%x" % (base, size))
    # find first offset where 3-word pattern holds for >= 40 consecutive records
    i = 0
    while i + 0x18 * 40 < len(data):
        ok = True
        for k in range(40):
            p = i + k * 0x18
            a = struct.unpack_from(">Q", data, p + 8)[0]
            b = struct.unpack_from(">Q", data, p + 0x10)[0]
            if a != COMMON or b != 0:
                ok = False
                break
        if ok:
            print("  run start va 0x%x" % (base + i))
            # extend forward
            n = 40
            while i + (n + 1) * 0x18 <= len(data):
                p = i + n * 0x18
                a = struct.unpack_from(">Q", data, p + 8)[0]
                b = struct.unpack_from(">Q", data, p + 0x10)[0]
                if a != COMMON or b != 0:
                    break
                n += 1
            print("  run length %d records (0x%x bytes) ending va 0x%x" % (n, n * 0x18, base + i + n * 0x18))
            # walk backwards
            m = 0
            while i - (m + 1) * 0x18 >= 0:
                p = i - (m + 1) * 0x18
                a = struct.unpack_from(">Q", data, p + 8)[0]
                b = struct.unpack_from(">Q", data, p + 0x10)[0]
                if a != COMMON or b != 0:
                    break
                m += 1
            print("  backward extension %d records -> true start va 0x%x" % (m, base + i - m * 0x18))
            i += n * 0x18
        else:
            i += 8
