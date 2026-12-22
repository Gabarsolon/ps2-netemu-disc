"""Analyze decrypted stock netemu ELF and save a navigable project.
local_only/stock.elf is a clean PPC64 ELF (44 sections) -> Ghidra auto-detects.
Goal: find netemu's disc-read / CDVD-emulation path and the lv1_storage calls."""
from pathlib import Path
import os
import pyghidra
from pyghidra.launcher import HeadlessPyGhidraLauncher

H = Path(r"C:\Users\remus\ps2-netemu-disc")
WORK = H / "scratch" / "gh_netemu_proj"
WORK.mkdir(parents=True, exist_ok=True)
BIN = H / "local_only" / "stock.elf"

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
                           project_name="netemu", analyze=False) as flat:
    p = flat.getCurrentProgram()
    mon = ConsoleTaskMonitor()
    print("lang", p.getLanguageID(), "base", hex(p.getImageBase().getOffset()))
    tx = p.startTransaction("analyze")
    try:
        FlatProgramAPI(p, mon).analyzeAll(p)
        try:
            GhidraProgramUtilities.markProgramAnalyzed(p)
        except Exception:
            pass
    finally:
        p.endTransaction(tx, True)
    print("DONE funcs=%d" % p.getFunctionManager().getFunctionCount())
