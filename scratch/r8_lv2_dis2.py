import os
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
GH = ROOT / 'scratch' / 'gh_lv2'
GH.mkdir(parents=True, exist_ok=True)
os.environ['JAVA_HOME'] = r'C:\Program Files\Microsoft\jdk-21.0.12.101-hotspot'
os.environ['GHIDRA_INSTALL_DIR'] = r'C:\ghidra_12.1.3_PUBLIC'

import pyghidra
from pyghidra.launcher import HeadlessPyGhidraLauncher

launcher = HeadlessPyGhidraLauncher()
launcher.java_home = os.environ['JAVA_HOME']
launcher.add_vmargs('-Xmx8G', f'-Duser.home={GH / "settings"}',
                    f'-Dapplication.settingsdir={GH / "settings"}',
                    f'-Djava.io.tmpdir={GH / "tmp"}')
launcher.start()

ELF = ROOT / 'local_only' / 'p16_service_context' / 'lv2_kernel.elf'
TARGETS = [("send@0x264798", "8000000000264798", 60),
           ("copy@0xfa88", "800000000000fa88", 40)]

with pyghidra.open_program(str(ELF), project_location=str(GH / 'projects'),
                           project_name='lv2sm3', analyze=False,
                           language='PowerPC:BE:64:default') as flat:
    p = flat.getCurrentProgram()
    af = p.getAddressFactory()
    listing = p.getListing()
    for name, start, n in TARGETS:
        print("=== %s ===" % name)
        a = af.getAddress(start)
        for k in range(n):
            flat.disassemble(a)
            ins = listing.getInstructionAt(a)
            if ins is None:
                print("%s  <undecoded>" % a)
                a = a.add(4)
                continue
            print("%s  %s" % (a, ins))
            a = a.add(ins.getLength())
        print()
