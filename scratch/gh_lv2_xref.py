from pathlib import Path
import os, sys
import pyghidra
from pyghidra.launcher import HeadlessPyGhidraLauncher
H = Path(r"C:\Users\remus\ps2-netemu-disc")
WORK = H / "scratch" / "gh_lv2_proj"
L = HeadlessPyGhidraLauncher(); L.java_home = os.environ["JAVA_HOME"]
L.add_vmargs("-Xmx8G", "-Duser.home=" + str(WORK),
             "-Dapplication.settingsdir=" + str(WORK / "settings"),
             "-Djava.io.tmpdir=" + str(WORK / "tmp"))
L.start()
from ghidra.app.decompiler import DecompInterface  # noqa
from ghidra.util.task import ConsoleTaskMonitor  # noqa
TARGS = [int(x, 16) for x in sys.argv[1:]] or [0x536370, 0x539e60]
with pyghidra.open_program(str(H / "local_only" / "lv2_real.bin"),
                           project_location=str(WORK), project_name="lv2base",
                           analyze=False, language="PowerPC:BE:64:default") as flat:
    p = flat.getCurrentProgram()
    spc = p.getAddressFactory().getDefaultAddressSpace()
    rm = p.getReferenceManager(); fm = p.getFunctionManager()
    di = DecompInterface(); di.openProgram(p); mon = ConsoleTaskMonitor()
    seen = set()
    for t in TARGS:
        print("=== xrefs to %x ===" % t)
        for r in rm.getReferencesTo(spc.getAddress(t)):
            fa = r.getFromAddress(); fn = fm.getFunctionContaining(fa)
            fo = fn.getEntryPoint().getOffset() if fn else None
            print("  from %x  fn=%s" % (fa.getOffset(), hex(fo) if fo is not None else "?"))
            if fo is not None: seen.add(fo)
    for fo in list(seen)[:3]:
        fn = fm.getFunctionContaining(spc.getAddress(fo))
        print("==== decompile fn @ %x ====" % fo)
        res = di.decompileFunction(fn, 60, mon)
        print(res.getDecompiledFunction().getC() if res and res.getDecompiledFunction() else "fail")
