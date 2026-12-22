"""Build a correctly-based, fully-analyzed, SAVED Ghidra project for the LV1 HV
dump. Image base 0x5F0000 (proven by lis/addi ground truth: data offset 0x806a0
-> vaddr 0x6706a0). This resolves absolute data refs AND gives valid xrefs.
Run once; afterwards gh_lv1_q.py opens the saved 'lv1base' project read-only."""
from pathlib import Path
import os
import pyghidra
from pyghidra.launcher import HeadlessPyGhidraLauncher

H = Path(r"C:\Users\remus\ps2-netemu-disc")
WORK = H / "scratch" / "gh_lv1base_proj"
WORK.mkdir(parents=True, exist_ok=True)
BIN = H / "local_only" / "lv1_full_16m.bin"
BASE = 0x5F0000

L = HeadlessPyGhidraLauncher()
L.java_home = os.environ["JAVA_HOME"]
L.add_vmargs("-Xmx8G", "-Duser.home=" + str(WORK),
             "-Dapplication.settingsdir=" + str(WORK / "settings"),
             "-Djava.io.tmpdir=" + str(WORK / "tmp"))
L.start()

from ghidra.program.flatapi import FlatProgramAPI  # noqa
from ghidra.util.task import ConsoleTaskMonitor  # noqa
from ghidra.program.util import GhidraProgramUtilities  # noqa

with pyghidra.open_program(str(BIN), project_location=str(WORK),
                           project_name="lv1base", analyze=False,
                           language="PowerPC:BE:64:default") as flat:
    p = flat.getCurrentProgram()
    mon = ConsoleTaskMonitor()
    spc = p.getAddressFactory().getDefaultAddressSpace()
    # rebase so offset O -> vaddr O + 0x5F0000
    newbase = spc.getAddress(BASE)
    tx = p.startTransaction("rebase")
    try:
        p.setImageBase(newbase, True)
    finally:
        p.endTransaction(tx, True)
    print("image base now %x" % p.getImageBase().getOffset())
    # full auto-analysis
    tx = p.startTransaction("analyze")
    try:
        fapi = FlatProgramAPI(p, mon)
        fapi.analyzeAll(p)
        try:
            GhidraProgramUtilities.markProgramAnalyzed(p)
        except Exception:
            pass
    finally:
        p.endTransaction(tx, True)
    fm = p.getFunctionManager()
    print("functions after analysis:", fm.getFunctionCount())
    # saved automatically on context exit (open_program saves to the project)
    print("DONE base=%x funcs=%d" % (p.getImageBase().getOffset(), fm.getFunctionCount()))
