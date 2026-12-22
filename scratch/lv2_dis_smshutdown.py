import os
os.environ['JAVA_HOME']=r'C:\Program Files\Microsoft\jdk-21.0.12.101-hotspot'
os.environ['GHIDRA_INSTALL_DIR']=r'C:\ghidra_12.1.3_PUBLIC'
from pathlib import Path
H=Path(r'C:\Users\remus\ps2-netemu-disc\scratch\ghtmp')
import pyghidra
from pyghidra.launcher import HeadlessPyGhidraLauncher
L=HeadlessPyGhidraLauncher(); L.java_home=os.environ['JAVA_HOME']
L.add_vmargs('-Xmx3G','-Duser.home='+str(H/'settings'),'-Dapplication.settingsdir='+str(H/'settings'),'-Djava.io.tmpdir='+str(H/'tmp')); L.start()
ELF=r'C:\Users\remus\ps2-netemu-disc\local_only\p16_service_context\lv2_kernel.elf'
PROJLOC=r'C:\Users\remus\ps2-netemu-disc\local_only\p16_service_context\ghidra\projects'
import sys
START=int(sys.argv[1],16) if len(sys.argv)>1 else 0x800000000000a928
N=int(sys.argv[2]) if len(sys.argv)>2 else 170
with pyghidra.open_program(ELF, project_location=PROJLOC, project_name='lv2_targeted_d7f9d4de3683', analyze=False, language='PowerPC:BE:64:default') as flat:
    prog=flat.getCurrentProgram(); mem=prog.getMemory(); af=prog.getAddressFactory(); sp=af.getDefaultAddressSpace()
    A=lambda va: sp.getAddress('%x'%(va & 0xffffffffffffffff))
    def rw(va):
        try: return mem.getInt(A(va))&0xffffffff
        except Exception: return None
    from ghidra.app.util import PseudoDisassembler
    pd=PseudoDisassembler(prog)
    va=START
    for i in range(N):
        w=rw(va)
        if w is None: break
        try:
            ins=pd.disassemble(A(va)); t=str(ins) if ins else '?'
        except Exception as ex: t='?'
        print('%06x: %08x  %s'%(va&0xffffff, w, t))
        va+=4
