from pathlib import Path
import os, sys
import pyghidra
from pyghidra.launcher import HeadlessPyGhidraLauncher

H = Path(r"C:\Users\remus\ps2-netemu-disc")
WORK = H / "scratch" / "gh_stage2_proj"
WORK.mkdir(parents=True, exist_ok=True)
BIN = H / "local_only" / "stage2.cex"
BASE = 0x520000

L = HeadlessPyGhidraLauncher()
L.java_home = os.environ["JAVA_HOME"]
L.add_vmargs("-Xmx3G", "-Duser.home=" + str(WORK),
             "-Dapplication.settingsdir=" + str(WORK / "settings"),
             "-Djava.io.tmpdir=" + str(WORK / "tmp"))
L.start()

from ghidra.program.model.address import AddressSet  # noqa
from ghidra.util.task import ConsoleTaskMonitor  # noqa

LO = int(sys.argv[1], 16) if len(sys.argv) > 1 else 0x530600
HI = int(sys.argv[2], 16) if len(sys.argv) > 2 else 0x530f80

with pyghidra.open_program(str(BIN), project_location=str(WORK),
                           project_name="stage2", analyze=False,
                           language="PowerPC:BE:64:default") as flat:
    p = flat.getCurrentProgram()
    af = p.getAddressFactory()
    spc = af.getDefaultAddressSpace()
    # set image base
    base_addr = spc.getAddress(BASE)
    try:
        p.setImageBase(base_addr, True)
    except Exception as e:
        print("setImageBase:", e)
    listing = p.getListing()
    mon = ConsoleTaskMonitor()

    def a(x):
        return spc.getAddress(x)

    # disassemble the range
    dis = flat.getCurrentProgram().getListing()
    from ghidra.app.cmd.disassemble import DisassembleCommand
    aset = AddressSet(a(LO), a(HI))
    DisassembleCommand(aset, None, True).applyTo(p, mon)

    ins = listing.getInstructions(a(LO), True)
    out = []
    cur = LO
    while True:
        it = listing.getInstructionAt(a(cur))
        if it is None:
            cur += 4
            if cur > HI:
                break
            continue
        addr = it.getAddress().getOffset()
        if addr > HI:
            break
        txt = it.toString()
        extra = ""
        # flag immediates / refs of interest
        for ref in it.getReferencesFrom():
            t = ref.getToAddress()
            if t is not None:
                extra += " ->%x" % t.getOffset()
        if "8202" in txt or "8204" in txt or "536560" in txt or "36560" in txt:
            extra += "  <<<"
        out.append("%06x: %-34s%s" % (addr, txt, extra))
        cur = addr + it.getLength()
    print("\n".join(out))
