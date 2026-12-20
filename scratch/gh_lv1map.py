from pathlib import Path
import os, sys
import pyghidra
from pyghidra.launcher import HeadlessPyGhidraLauncher
H=Path(r"C:\Users\remus\ps2-netemu-disc"); WORK=H/"scratch"/"gh_lv1map_proj"
WORK.mkdir(parents=True,exist_ok=True)
DUMP=(H/"local_only"/"lv1_full_16m.bin").read_bytes()
L=HeadlessPyGhidraLauncher(); L.java_home=os.environ["JAVA_HOME"]
L.add_vmargs("-Xmx8G","-Duser.home="+str(WORK),"-Dapplication.settingsdir="+str(WORK/"settings"),"-Djava.io.tmpdir="+str(WORK/"tmp"))
L.start()
from ghidra.program.database import ProgramDB
from ghidra.program.util import DefaultLanguageService
from ghidra.program.model.lang import LanguageID
from ghidra.util.task import ConsoleTaskMonitor
from java.lang import Object as JObject
from ghidra.app.decompiler import DecompInterface
from java.io import ByteArrayInputStream

mon=ConsoleTaskMonitor()
ls=DefaultLanguageService.getLanguageService()
lang=ls.getLanguage(LanguageID("PowerPC:BE:64:default"))
cspec=lang.getDefaultCompilerSpec()
prog=ProgramDB("lv1map",lang,cspec,JObject())
spc=prog.getAddressFactory().getDefaultAddressSpace()
def a(x): return spc.getAddress(x)
tid=prog.startTransaction("build")
mem=prog.getMemory()
# data block: vaddr 0x670000 <- phys 0x80000, len 0xB0000
dv=0x670000; dp=0x80000; dl=0xB0000
mem.createInitializedBlock("data",a(dv),ByteArrayInputStream(DUMP[dp:dp+dl]),dl,mon,False)
# code block: vaddr 0xcf0000 <- phys 0xcf0000, len 0x2b0000 (to 0xf80000)
cv=0xcf0000; cl=0xf80000-0xcf0000
mem.createInitializedBlock("code",a(cv),ByteArrayInputStream(DUMP[cv:cv+cl]),cl,mon,False)
prog.endTransaction(tid,True)

# analyze
from ghidra.app.script import GhidraScriptUtil
from ghidra.program.flatapi import FlatProgramAPI
flat=FlatProgramAPI(prog)
tid=prog.startTransaction("analyze")
from ghidra.app.plugin.core.analysis import AutoAnalysisManager
mgr=AutoAnalysisManager.getAnalysisManager(prog)
mgr.initializeOptions(); mgr.reAnalyzeAll(None); mgr.startAnalysis(mon)
prog.endTransaction(tid,True)
print("functions:",prog.getFunctionManager().getFunctionCount())

di=DecompInterface(); di.openProgram(prog)
fm=prog.getFunctionManager(); rm=prog.getReferenceManager()
funcs=set()
for xa in [0x6706a0,0x670688]:
    for r in rm.getReferencesTo(a(xa)):
        fn=fm.getFunctionContaining(r.getFromAddress())
        print("xref %x from %x in %s"%(xa,r.getFromAddress().getOffset(),fn.getName() if fn else "?"))
        if fn: funcs.add(fn.getEntryPoint().getOffset())
for t in sorted(funcs):
    fn=fm.getFunctionContaining(a(t))
    print("==== %s @ %x ===="%(fn.getName(),t))
    res=di.decompileFunction(fn,120,mon)
    if res and res.getDecompiledFunction(): print(res.getDecompiledFunction().getC())
