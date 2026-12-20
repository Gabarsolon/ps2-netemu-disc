from pathlib import Path
import os, sys
import pyghidra
from pyghidra.launcher import HeadlessPyGhidraLauncher

H = Path(r"C:\Users\remus\ps2-netemu-disc")
WORK = H / "scratch" / "gh_ss1_proj"
BIN = H / "local_only" / "analysis" / "p0i" / "modules" / "ss_server1.elf"

L = HeadlessPyGhidraLauncher()
L.java_home = os.environ["JAVA_HOME"]
L.add_vmargs("-Xmx3G", "-Duser.home=" + str(WORK),
             "-Dapplication.settingsdir=" + str(WORK / "settings"),
             "-Djava.io.tmpdir=" + str(WORK / "tmp"))
L.start()

from ghidra.app.decompiler import DecompInterface  # noqa
from ghidra.util.task import ConsoleTaskMonitor  # noqa

with pyghidra.open_program(str(BIN), project_location=str(WORK),
                           project_name="ss1", analyze=True) as flat:
    p = flat.getCurrentProgram()
    spc = p.getAddressFactory().getDefaultAddressSpace()
    mon = ConsoleTaskMonitor()
    di = DecompInterface(); di.openProgram(p)
    fm = p.getFunctionManager()
    rm = p.getReferenceManager()

    def a(x): return spc.getAddress(x)

    # find code refs into the reject-template data region 0x80045500..0x80045d00
    funcs = set()
    lo, hi = 0x80045400, 0x80045d00
    cur = a(lo)
    end = a(hi)
    while cur.compareTo(end) < 0:
        for r in rm.getReferencesTo(cur):
            fa = r.getFromAddress()
            fn = fm.getFunctionContaining(fa)
            if fn:
                funcs.add(fn.getEntryPoint().getOffset())
        cur = cur.add(4)
    print("funcs referencing reject-template region:", [hex(x) for x in sorted(funcs)])

    # also: who calls the executor's descriptor region 0xc0007400..0xc0007500
    callers = set()
    cur = a(0xc0007480); end = a(0xc0007500)
    while cur.compareTo(end) < 0:
        for r in rm.getReferencesTo(cur):
            fn = fm.getFunctionContaining(r.getFromAddress())
            if fn: callers.add(fn.getEntryPoint().getOffset())
        cur = cur.add(4)
    print("funcs referencing executor OPD table:", [hex(x) for x in sorted(callers)])

    for t in sorted(funcs)[:3]:
        fn = fm.getFunctionContaining(a(t))
        print("==== %s @ %s ====" % (fn.getName(), hex(t)))
        res = di.decompileFunction(fn, 60, mon)
        if res and res.getDecompiledFunction():
            print(res.getDecompiledFunction().getC())
