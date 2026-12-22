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

from ghidra.app.decompiler import DecompInterface
from ghidra.util.task import ConsoleTaskMonitor

CEX = ROOT / 'local_only' / 'stage2.cex'
BASE = 0x520000

with pyghidra.open_program(str(CEX), project_location=str(GH / 'projects'),
                           project_name='stage2raw', analyze=False,
                           language='PowerPC:BE:64:default') as flat:
    p = flat.getCurrentProgram()
    s = p.getAddressFactory().getDefaultAddressSpace()
    listing = p.getListing()
    print("min addr:", p.getMinAddress(), "image base:", p.getImageBase())
    # determine delta: raw import typically starts at 0
    delta = p.getImageBase().getOffset() - BASE

    def g(va):
        return s.getAddress(va + delta)

    # linear disassemble the region around the hook
    lo, hi = 0x530780, 0x530D40
    a = g(lo)
    while a.getOffset() < (hi + delta):
        flat.disassemble(a)
        ins = listing.getInstructionAt(a)
        if ins is None:
            print("  %08x  <no instr>" % (a.getOffset() - delta))
            a = a.add(4)
            continue
        print("  %08x  %08x  %s" % (a.getOffset() - delta,
                                    int(ins.getScalar(0).getUnsignedValue()) if ins.getScalar(0) is not None else 0,
                                    ins))
        a = a.add(ins.getLength())

    # find functions around the hook so decompiler has a body
    for va in (0x5306C0, 0x530780):
        fa = g(va)
        f = listing.getFunctionAt(fa)
        if f is None:
            flat.createFunction(fa, "fn_%x" % va)
            f = listing.getFunctionAt(fa)
        if f is not None:
            print("\n=== function at 0x%08x: %s ===" % (va, f))
