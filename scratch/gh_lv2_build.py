"""Analyze the live LV2 dump (Cobra storage_ext instrumentation foundation).
base 0x8000000000000000 (LV2 live). 8 MiB."""
from pathlib import Path
import os
import pyghidra
from pyghidra.launcher import HeadlessPyGhidraLauncher

H = Path(r"C:\Users\remus\ps2-netemu-disc")
WORK = H / "scratch" / "gh_lv2_proj"
WORK.mkdir(parents=True, exist_ok=True)
BIN = H / "local_only" / "lv2_real.bin"
BASE = 0x8000000000000000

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
                           project_name="lv2base", analyze=False,
                           language="PowerPC:BE:64:default") as flat:
    p = flat.getCurrentProgram()
    mon = ConsoleTaskMonitor()
    spc = p.getAddressFactory().getDefaultAddressSpace()
    # base 0x8000000000000000 overflows jpype; analyze at base 0, map TOC ptrs manually
    # (live addr = dump offset + 0x8000000000000000).
    print("image base", hex(p.getImageBase().getOffset()))
    tx = p.startTransaction("analyze")
    try:
        FlatProgramAPI(p, mon).analyzeAll(p)
        try: GhidraProgramUtilities.markProgramAnalyzed(p)
        except Exception: pass
    finally:
        p.endTransaction(tx, True)
    print("DONE funcs=%d" % p.getFunctionManager().getFunctionCount())
