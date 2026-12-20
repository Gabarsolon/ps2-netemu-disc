from pathlib import Path
import os
import pyghidra
from pyghidra.launcher import HeadlessPyGhidraLauncher
H=Path(r"C:\Users\remus\ps2-netemu-disc"); WORK=H/"scratch"/"gh_ss1_proj"
BIN=H/"local_only"/"analysis"/"p0i"/"modules"/"ss_server1.elf"
L=HeadlessPyGhidraLauncher(); L.java_home=os.environ["JAVA_HOME"]
L.add_vmargs("-Xmx3G","-Duser.home="+str(WORK),"-Dapplication.settingsdir="+str(WORK/"settings"),"-Djava.io.tmpdir="+str(WORK/"tmp"))
L.start()
from ghidra.app.decompiler import DecompInterface
from ghidra.util.task import ConsoleTaskMonitor
with pyghidra.open_program(str(BIN),project_location=str(WORK),project_name="ss1",analyze=True) as flat:
    p=flat.getCurrentProgram(); spc=p.getAddressFactory().getDefaultAddressSpace()
    mon=ConsoleTaskMonitor(); di=DecompInterface(); di.openProgram(p)
    fm=p.getFunctionManager(); rm=p.getReferenceManager()
    def a(x): return spc.getAddress(x)
    disp=set()
    for t in (0xc00074d0,0x8001e760):
        for r in rm.getReferencesTo(a(t)):
            fn=fm.getFunctionContaining(r.getFromAddress())
            if fn and fn.getEntryPoint().getOffset() not in (0x8001e760,):
                disp.add(fn.getEntryPoint().getOffset())
            print("ref to",hex(t),"from",hex(r.getFromAddress().getOffset()),"in",fn.getName() if fn else "?")
    for d in sorted(disp):
        fn=fm.getFunctionContaining(a(d))
        print("==== DISPATCHER %s @ %s ===="%(fn.getName(),hex(d)))
        res=di.decompileFunction(fn,90,mon)
        if res and res.getDecompiledFunction(): print(res.getDecompiledFunction().getC())
