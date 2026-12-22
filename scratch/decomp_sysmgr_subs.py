import os
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
GH = ROOT / 'scratch' / 'gh_sysmgr'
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

ELF = ROOT / 'local_only' / 'analysis' / 'p0i' / 'modules' / 'sysmgr_ss.elf'

# NE stubs, SW real impls, and the differing +0xa0/+0xa8 funcs
TARGETS = [0x8001dd50, 0x8001dddc, 0x80020454, 0x8001dea4, 0x8001de3c]
           0x8001decc, 0x8001de64, 0x8001de14, 0x8001ddb4,
           0x8001dc50, 0x8001dc18, 0x8001dc00, 0x8001dbc8,
           0x8001dc94, 0x8001dc5c, 0x8001db08, 0x8001dca0,

with pyghidra.open_program(str(ELF), project_location=str(GH / 'projects'),
                           project_name='sysmgr_slots', analyze=False,
                           language='PowerPC:BE:64:default') as flat:
    p = flat.getCurrentProgram()
    s = p.getAddressFactory().getDefaultAddressSpace()
    listing = p.getListing()
    decomp = DecompInterface()
    decomp.openProgram(p)
    monitor = ConsoleTaskMonitor()

    for va in TARGETS:
        addr = s.getAddress(va)
        func = listing.getFunctionAt(addr)
        if func is None:
            flat.createFunction(addr, f"fn_{va:08x}")
            func = listing.getFunctionAt(addr)
        print(f"\n===== 0x{va:08x} =====")
        # linear disassembly until blr/return boundary (cap 48 instrs)
        a = addr
        n = 0
        while n < 48:
            instr = listing.getInstructionAt(a)
            if instr is None:
                flat.disassemble(a)
                instr = listing.getInstructionAt(a)
            if instr is None:
                print(f"  {a}  <no instr>")
                break
            print(f"  {a}: {instr}")
            mn = str(instr.getMnemonicString())
            a = a.add(instr.getLength())
            n += 1
            if mn in ('blr', 'bctr', 'rfi'):
                break
        # decompile
        try:
            res = decomp.decompileFunction(func, 60, monitor)
            if res and res.decompileCompleted():
                print("  --- C ---")
                print("  " + res.getDecompiledFunction().getC().replace("\n", "\n  "))
        except Exception as e:
            print(f"  decomp err: {e}")
