from pathlib import Path
import os, sys, struct
import pyghidra
from pyghidra.launcher import HeadlessPyGhidraLauncher

H = Path(r"C:\Users\remus\ps2-netemu-disc")
WORK = H / "scratch" / "gh_ssinit_proj"
WORK.mkdir(parents=True, exist_ok=True)
BIN = H / "local_only" / "analysis" / "p0i" / "modules" / "ss_init.elf"

L = HeadlessPyGhidraLauncher()
L.java_home = os.environ["JAVA_HOME"]
L.add_vmargs("-Xmx3G", "-Duser.home=" + str(WORK),
             "-Dapplication.settingsdir=" + str(WORK / "settings"),
             "-Djava.io.tmpdir=" + str(WORK / "tmp"))
L.start()

from ghidra.app.decompiler import DecompInterface  # noqa
from ghidra.util.task import ConsoleTaskMonitor  # noqa

# locate the "invalid ch->m_category" string vaddr from the ELF phdrs
elf = BIN.read_bytes()
e_phoff = struct.unpack_from(">Q", elf, 32)[0]; e_phnum = struct.unpack_from(">H", elf, 56)[0]
segs = []
for i in range(e_phnum):
    pt, = struct.unpack_from(">I", elf, e_phoff+56*i)
    po, pv, ppa, pf, pm, pal = struct.unpack_from(">QQQQQQ", elf, e_phoff+56*i+8)
    if pt == 1: segs.append((po, pv, pf))
def off2va(o):
    for po, pv, pf in segs:
        if po <= o < po+pf: return pv+o-po
needle = b"invalid ch->m_category"
soff = elf.find(needle); sva = off2va(soff)
print("category string vaddr:", hex(sva) if sva else None)

ARGS = [int(x, 16) for x in sys.argv[1:]]

with pyghidra.open_program(str(BIN), project_location=str(WORK),
                           project_name="ssinit", analyze=True) as flat:
    p = flat.getCurrentProgram()
    spc = p.getAddressFactory().getDefaultAddressSpace()
    mon = ConsoleTaskMonitor()
    di = DecompInterface(); di.openProgram(p)
    fm = p.getFunctionManager(); rm = p.getReferenceManager()
    def a(x): return spc.getAddress(x)

    targets = set(ARGS)
    if not targets:
        # callers of the header-validator FUN_800000c0 (the dispatch)
        vfn = fm.getFunctionContaining(a(0x800000c0))
        if vfn:
            for r in rm.getReferencesTo(vfn.getEntryPoint()):
                fn = fm.getFunctionContaining(r.getFromAddress())
                print("validator ref from", hex(r.getFromAddress().getOffset()), fn.getName() if fn else "(data)")
                if fn: targets.add(fn.getEntryPoint().getOffset())
        print("dispatch funcs:", [hex(x) for x in sorted(targets)])
    for t in sorted(targets):
        fn = fm.getFunctionContaining(a(t))
        if fn is None:
            flat.disassemble(a(t)); flat.createFunction(a(t), None); fn = fm.getFunctionContaining(a(t))
        print("==== %s @ %x ====" % (fn.getName() if fn else "?", t))
        if fn:
            res = di.decompileFunction(fn, 90, mon)
            if res and res.getDecompiledFunction():
                print(res.getDecompiledFunction().getC())
