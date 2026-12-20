from pathlib import Path
import os, sys
import pyghidra
from pyghidra.launcher import HeadlessPyGhidraLauncher

H = Path(r"C:\Users\remus\ps2-netemu-disc")
WORK = H / "scratch" / "gh_ss1_proj"
WORK.mkdir(parents=True, exist_ok=True)
BIN = H / "local_only" / "analysis" / "p0i" / "modules" / "ss_server1.elf"

L = HeadlessPyGhidraLauncher()
L.java_home = os.environ["JAVA_HOME"]
L.add_vmargs("-Xmx3G", "-Duser.home=" + str(WORK),
             "-Dapplication.settingsdir=" + str(WORK / "settings"),
             "-Djava.io.tmpdir=" + str(WORK / "tmp"))
L.start()

from ghidra.app.decompiler import DecompInterface  # noqa
from ghidra.util.task import ConsoleTaskMonitor  # noqa

TARGETS = [int(x, 16) for x in sys.argv[1:]] or [0x8001e760]

with pyghidra.open_program(str(BIN), project_location=str(WORK),
                           project_name="ss1", analyze=True) as flat:
    p = flat.getCurrentProgram()
    spc = p.getAddressFactory().getDefaultAddressSpace()
    mon = ConsoleTaskMonitor()
    di = DecompInterface(); di.openProgram(p)

    def a(x): return spc.getAddress(x)

    fm = p.getFunctionManager()
    for t in TARGETS:
        fn = fm.getFunctionContaining(a(t))
        if fn is None:
            # force create
            flat.disassemble(a(t)); flat.createFunction(a(t), None)
            fn = fm.getFunctionContaining(a(t))
        print("==== %s @ %s ====" % (fn.getName() if fn else "?", hex(t)))
        if fn:
            # callers
            refs = [r.getFromAddress().getOffset() for r in p.getReferenceManager().getReferencesTo(fn.getEntryPoint())]
            print("callers:", [hex(x) for x in refs][:12])
            res = di.decompileFunction(fn, 60, mon)
            if res and res.getDecompiledFunction():
                print(res.getDecompiledFunction().getC())
            else:
                print("decompile failed")
