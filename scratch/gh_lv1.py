from pathlib import Path
import os, sys
import pyghidra
from pyghidra.launcher import HeadlessPyGhidraLauncher

H = Path(r"C:\Users\remus\ps2-netemu-disc")
WORK = H / "scratch" / "gh_lv1_proj"
WORK.mkdir(parents=True, exist_ok=True)
BIN = H / "local_only" / "lv1_full_16m.bin"

L = HeadlessPyGhidraLauncher()
L.java_home = os.environ["JAVA_HOME"]
L.add_vmargs("-Xmx3G", "-Duser.home=" + str(WORK),
             "-Dapplication.settingsdir=" + str(WORK / "settings"),
             "-Djava.io.tmpdir=" + str(WORK / "tmp"))
L.start()

from ghidra.app.cmd.disassemble import DisassembleCommand  # noqa
from ghidra.app.decompiler import DecompInterface  # noqa
from ghidra.program.model.address import AddressSet  # noqa
from ghidra.util.task import ConsoleTaskMonitor  # noqa

TARGETS = [int(x, 16) for x in sys.argv[1:]] or [0x167d50]

with pyghidra.open_program(str(BIN), project_location=str(WORK),
                           project_name="lv1", analyze=False,
                           language="PowerPC:BE:64:default") as flat:
    p = flat.getCurrentProgram()
    spc = p.getAddressFactory().getDefaultAddressSpace()
    mon = ConsoleTaskMonitor()

    def a(x): return spc.getAddress(x)

    # disassemble a window around each target, then decompile the containing function
    di = DecompInterface(); di.openProgram(p)
    fm = p.getFunctionManager()
    for t in TARGETS:
        lo = (t - 0x600) & ~0xf
        hi = t + 0x600
        DisassembleCommand(AddressSet(a(lo), a(hi)), None, True).applyTo(p, mon)
        fn = fm.getFunctionContaining(a(t))
        if fn is None:
            flat.createFunction(a(t), None)
            fn = fm.getFunctionContaining(a(t))
        print("==== %s @ %x ====" % (fn.getName() if fn else "?", t))
        if fn:
            res = di.decompileFunction(fn, 60, mon)
            if res and res.getDecompiledFunction():
                print(res.getDecompiledFunction().getC())
            else:
                print("decompile failed; raw disasm:")
                it = p.getListing().getInstructions(a(t), True)
                for _ in range(40):
                    if not it.hasNext(): break
                    ins = it.next()
                    print("%x: %s" % (ins.getAddress().getOffset(), ins))
