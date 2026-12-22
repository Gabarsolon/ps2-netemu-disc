"""R8: prove p16_service_context/lv2_kernel.elf IS the 4.93 kernel.

1. Decrypt local_only/fw493/lv2_kernel.self (official 4.93) to scratch/gh_tmp493_lv2.elf.
2. Compare PT_LOAD segments and the bytes at the sys_sm_shutdown handler VA.
"""
import struct, sys, importlib.util
from pathlib import Path

ROOT = Path(r"C:\Users\remus\ps2-netemu-disc")
KV = Path(r"C:\Users\remus\ps3buzz-console\raw_capture_debug11\dependencies\dl\key_vault.cpp")
OUT = ROOT / "scratch" / "gh_tmp493_lv2.elf"

# load selfdec as a module
spec = importlib.util.spec_from_file_location("selfdec", str(ROOT / "reference/buzz-netemu-build/selfdec.py"))
mod = importlib.util.module_from_spec(spec)
sys.argv = ["selfdec", str(KV), str(ROOT / "local_only/fw493/lv2_kernel.self"), str(OUT)]
try:
    spec.loader.exec_module(mod)
except SystemExit:
    pass
try:
    mod.main(*sys.argv[1:4])
except Exception as ex:
    print("decrypt raised:", type(ex).__name__, ex)

a = (ROOT / "local_only/p16_service_context/lv2_kernel.elf").read_bytes()
if not OUT.exists():
    print("NO OUTPUT"); sys.exit(1)
b = OUT.read_bytes()
print("sizes: p16=%d fw493=%d" % (len(a), len(b)))


def segs(d):
    e_phoff, e_shoff = struct.unpack_from(">QQ", d, 0x20)
    e_phentsize, e_phnum, e_shentsize, e_shnum = struct.unpack_from(">HHHH", d, 0x36)
    out = []
    for i in range(e_phnum):
        p = struct.unpack_from(">IIQQQQQQ", d, e_phoff + i * e_phentsize)
        out.append((p[0], p[2], p[3], p[5]))  # type, off, vaddr, filesz
    return out


sa, sb = segs(a), segs(b)
print("phdr loads p16:", [(hex(t), hex(v), hex(f)) for (t, o, v, f) in sa if t == 1])
print("phdr loads fw493:", [(hex(t), hex(v), hex(f)) for (t, o, v, f) in sb if t == 1])


def at(d, va, n):
    for (t, o, v, f) in segs(d):
        if t == 1 and v <= va < v + f:
            off = o + (va - v)
            return d[off:off + n]
    return None


for va, n in [(0x800000000000a928, 0x200), (0x80000000000530830, 0x40)]:
    xa, xb = at(a, va, n), at(b, va, n)
    same = xa is not None and xa == xb
    print("VA 0x%x +%d match=%s" % (va, n, same))
    if not same:
        print("  p16 :", xa[:32].hex() if xa else None)
        print("  fw493:", xb[:32].hex() if xb else None)
print("sha256 p16   ", __import__("hashlib").sha256(a).hexdigest())
print("sha256 fw493 ", __import__("hashlib").sha256(b).hexdigest())