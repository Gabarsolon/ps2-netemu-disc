"""Round-8 step-3 rework: pin the exact call site where LV2's sys_sm_shutdown
invokes the function Cobra replaces with shutdown_copy_params_patched, and the
register state at that call. Also decode the callee entry.

Targets (64-bit PPC BE, LV2 kernel image base 0x8000000000000000):
  0x800000000000a928  sys_sm_shutdown body
  0x8000000000264798  callee  (the function Cobra patches to shutdown_copy_params_patched)
  0x800000000000fa88  copy_from_user candidate
  0x8000000000064824  alloc candidate
"""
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

TARGETS = [
    ("0x800000000000a928", "sys_sm_shutdown body", 320),
    ("0x8000000000264798", "callee 0x264798 (hook target)", 60),
    ("0x800000000000fa88", "0xfa88 (copy_from_user?)", 40),
    ("0x8000000000064824", "0x64824 (alloc?)", 40),
]

with pyghidra.open_program(str(ELF), project_location=str(GH / 'projects'),
                           project_name='lv2sm2', analyze=False,
                           language='PowerPC:BE:64:default') as flat:
    p = flat.getCurrentProgram()
    af = p.getAddressFactory()
    listing = p.getListing()
    for start_s, label, n in TARGETS:
        print("=" * 78)
        print("### %s -- %s" % (start_s, label))
        a = af.getAddress(start_s)
        for _ in range(n):
            flat.disassemble(a)
            ins = listing.getInstructionAt(a)
            if ins is None:
                print("%s  <undecoded>" % a)
                a = a.add(4)
                continue
            print("%s  %s" % (a, ins))
            a = a.add(ins.getLength())