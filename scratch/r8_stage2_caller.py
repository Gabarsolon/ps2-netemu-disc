import os
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
GH = ROOT / 'scratch' / 'gh_r8'
GH.mkdir(parents=True, exist_ok=True)
os.environ['JAVA_HOME'] = r'C:\Program Files\Microsoft\jdk-21.0.12.101-hotspot'
os.environ['GHIDRA_INSTALL_DIR'] = r'C:\ghidra_12.1.3_PUBLIC'

import pyghidra
from pyghidra.launcher import HeadlessPyGhidraLauncher

launcher = HeadlessPyGhidraLauncher()
launcher.java_home = os.environ['JAVA_HOME']
launcher.add_vmargs('-Xmx3G', f'-Duser.home={GH / "settings"}',
                    f'-Dapplication.settingsdir={GH / "settings"}',
                    f'-Djava.io.tmpdir={GH / "tmp"}')
launcher.start()

CEX = ROOT / 'local_only' / 'stage2.cex'
BASE = 0x520000
raw = CEX.read_bytes()

with pyghidra.open_program(str(CEX), project_location=str(GH / 'projects'),
                           project_name='stage2raw2', analyze=False,
                           language='PowerPC:BE:64:default') as flat:
    p = flat.getCurrentProgram()
    s = p.getAddressFactory().getDefaultAddressSpace()
    listing = p.getListing()
    delta = p.getImageBase().getOffset() - BASE

    def g(va):
        return s.getAddress(va + delta)

    def dump(lo, hi):
        a = g(lo)
        while a.getOffset() < (hi + delta):
            flat.disassemble(a)
            ins = listing.getInstructionAt(a)
            if ins is None:
                print("%08x  <undecoded>" % (a.getOffset() - delta))
                a = a.add(4)
                continue
            print("%08x  %s" % (a.getOffset() - delta, ins))
            a = a.add(ins.getLength())

    import struct
    def word(va):
        return struct.unpack_from(">I", raw, va - BASE)[0]

    # find bl targets == 0x530794
    print("### call sites of 0x530794 (bl only) ###")
    n = len(raw) - 4
    for off in range(0, n, 4):
        w = word(BASE + off)
        if (w >> 26) == 18 and (w & 1) == 1:
            li = w & 0x3FFFFFC
            sli = li - 0x4000000 if li & 0x2000000 else li
            tgt = BASE + off + sli
            if tgt == 0x530794:
                print("  bl @ 0x%08x" % (BASE + off))
    print("### 'or r6,r31,r31' (7fe63b78) and 'mr r6,r31' variants ###")
    for off in range(0, n, 4):
        w = word(BASE + off)
        if w in (0x7FE63B78, 0x7FE33B78):
            print("  0x%08x : %08x" % (BASE + off, w))

    print("\n### disasm 0x530780..0x530950 (hook fn) ###")
    dump(0x530780, 0x530950)

    print("\n### disasm 0x530BC0..0x530DC0 (0x8202/0x8204 branch bodies) ###")
    dump(0x530BC0, 0x530DC0)
