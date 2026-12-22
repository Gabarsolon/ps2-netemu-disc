"""Query the saved LV2 analysis (base 0). Args are DUMP OFFSETS (= live addr -
0x8000000000000000). Decompile containing function; manual bl-scan gives callers.
Usage: python -I scratch/gh_lv2_q.py 0x<off> [more...]"""
from pathlib import Path
import os, sys, struct
import pyghidra
from pyghidra.launcher import HeadlessPyGhidraLauncher

H = Path(r"C:\Users\remus\ps2-netemu-disc")
WORK = H / "scratch" / "gh_lv2_proj"
L = HeadlessPyGhidraLauncher()
L.java_home = os.environ["JAVA_HOME"]
L.add_vmargs("-Xmx8G", "-Duser.home=" + str(WORK),
             "-Dapplication.settingsdir=" + str(WORK / "settings"),
             "-Djava.io.tmpdir=" + str(WORK / "tmp"))
L.start()
from ghidra.app.decompiler import DecompInterface  # noqa
from ghidra.util.task import ConsoleTaskMonitor  # noqa

TARGETS = [int(x, 16) for x in sys.argv[1:]] or [0x0]
with pyghidra.open_program(str(H / "local_only" / "lv2_real.bin"),
                           project_location=str(WORK), project_name="lv2base",
                           analyze=False, language="PowerPC:BE:64:default") as flat:
    p = flat.getCurrentProgram()
    spc = p.getAddressFactory().getDefaultAddressSpace()
    def a(off): return spc.getAddress(off)
    mon = ConsoleTaskMonitor()
    di = DecompInterface(); di.openProgram(p)
    fm = p.getFunctionManager()
    for t in TARGETS:
        fn = fm.getFunctionContaining(a(t))
        if fn is None:
            flat.createFunction(a(t), None); fn = fm.getFunctionContaining(a(t))
        print("==== off %x (live %x) %s ====" % (t, t + 0x8000000000000000,
              fn.getName() if fn else "?"))
        if fn:
            r = di.decompileFunction(fn, 60, mon)
            if r and r.getDecompiledFunction():
                print(r.getDecompiledFunction().getC())
            else:
                print("decompile failed")
