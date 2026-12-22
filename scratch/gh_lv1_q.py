"""Query the saved, rebased (base 0x5F0000) LV1 project. Args are DUMP OFFSETS
(same numbers used all session); the script adds 0x5F0000 to get vaddrs. For
each: decompile containing function, list callers (xrefs) and callees as offsets.
Usage: python -I scratch/gh_lv1_q.py 0xf132f4 [more offsets...]"""
from pathlib import Path
import os, sys
import pyghidra
from pyghidra.launcher import HeadlessPyGhidraLauncher

H = Path(r"C:\Users\remus\ps2-netemu-disc")
WORK = H / "scratch" / "gh_lv1base_proj"
BASE = 0x5F0000

L = HeadlessPyGhidraLauncher()
L.java_home = os.environ["JAVA_HOME"]
L.add_vmargs("-Xmx8G", "-Duser.home=" + str(WORK),
             "-Dapplication.settingsdir=" + str(WORK / "settings"),
             "-Djava.io.tmpdir=" + str(WORK / "tmp"))
L.start()

from ghidra.app.decompiler import DecompInterface  # noqa
from ghidra.util.task import ConsoleTaskMonitor  # noqa

TARGETS = [int(x, 16) for x in sys.argv[1:]] or [0xf132f4]

with pyghidra.open_program(str(H / "local_only" / "lv1_full_16m.bin"),
                           project_location=str(WORK), project_name="lv1base",
                           analyze=False, language="PowerPC:BE:64:default") as flat:
    p = flat.getCurrentProgram()
    spc = p.getAddressFactory().getDefaultAddressSpace()
    def a(off): return spc.getAddress(off + BASE)
    def off(addr): return addr.getOffset() - BASE
    mon = ConsoleTaskMonitor()
    di = DecompInterface(); di.openProgram(p)
    fm = p.getFunctionManager()
    refmgr = p.getReferenceManager()
    for t in TARGETS:
        fn = fm.getFunctionContaining(a(t))
        if fn is None:
            flat.createFunction(a(t), None); fn = fm.getFunctionContaining(a(t))
        hdr = "==== %s @ off %x (va %x) ====" % (fn.getName() if fn else "?", t, t + BASE)
        print(hdr)
        if not fn:
            print("no function"); continue
        ent = fn.getEntryPoint()
        callers = set()
        for r in refmgr.getReferencesTo(ent):
            if r.getReferenceType().isCall() or r.getReferenceType().isJump():
                callers.add(off(r.getFromAddress()))
        print("callers(off):", [hex(x) for x in sorted(callers)][:20])
        res = di.decompileFunction(fn, 60, mon)
        if res and res.getDecompiledFunction():
            print(res.getDecompiledFunction().getC())
        else:
            print("decompile failed")
