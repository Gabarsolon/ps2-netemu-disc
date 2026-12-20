from pathlib import Path
import os, sys
import pyghidra
from pyghidra.launcher import HeadlessPyGhidraLauncher
H=Path(r"C:\Users\remus\ps2-netemu-disc"); WORK=H/"scratch"/"gh_lv1x_proj"
WORK.mkdir(parents=True,exist_ok=True)
BIN=H/"local_only"/"lv1_full_16m.bin"
L=HeadlessPyGhidraLauncher(); L.java_home=os.environ["JAVA_HOME"]
L.add_vmargs("-Xmx8G","-Duser.home="+str(WORK),"-Dapplication.settingsdir="+str(WORK/"settings"),"-Djava.io.tmpdir="+str(WORK/"tmp"))
L.start()
from ghidra.app.decompiler import DecompInterface
from ghidra.util.task import ConsoleTaskMonitor
XREFS=[int(x,16) for x in sys.argv[1:]] or [0x6706a0]
with pyghidra.open_program(str(BIN),project_location=str(WORK),project_name="lv1x",analyze=True,language="PowerPC:BE:64:default") as flat:
    p=flat.getCurrentProgram(); spc=p.getAddressFactory().getDefaultAddressSpace()
    mon=ConsoleTaskMonitor(); di=DecompInterface(); di.openProgram(p)
    fm=p.getFunctionManager(); rm=p.getReferenceManager()
    def a(x): return spc.getAddress(x)
    funcs=set()
    for xa in XREFS:
        for r in rm.getReferencesTo(a(xa)):
            fn=fm.getFunctionContaining(r.getFromAddress())
            print("xref to %x from %x in %s"%(xa,r.getFromAddress().getOffset(),fn.getName() if fn else "?"))
            if fn: funcs.add(fn.getEntryPoint().getOffset())
    for t in sorted(funcs):
        fn=fm.getFunctionContaining(a(t))
        print("==== %s @ %x ===="%(fn.getName(),t))
        res=di.decompileFunction(fn,120,mon)
        if res and res.getDecompiledFunction(): print(res.getDecompiledFunction().getC())
