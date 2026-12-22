import os
os.environ['JAVA_HOME']=r'C:\Program Files\Microsoft\jdk-21.0.12.101-hotspot'
os.environ['GHIDRA_INSTALL_DIR']=r'C:\ghidra_12.1.3_PUBLIC'
from pathlib import Path
H=Path(r'C:\Users\remus\ps2-netemu-disc\scratch\ghtmp'); (H/'settings').mkdir(parents=True,exist_ok=True); (H/'tmp').mkdir(parents=True,exist_ok=True)
import pyghidra
from pyghidra.launcher import HeadlessPyGhidraLauncher
L=HeadlessPyGhidraLauncher(); L.java_home=os.environ['JAVA_HOME']
L.add_vmargs('-Xmx3G','-Duser.home='+str(H/'settings'),'-Dapplication.settingsdir='+str(H/'settings'),'-Djava.io.tmpdir='+str(H/'tmp')); L.start()

ELF=r'C:\Users\remus\ps2-netemu-disc\local_only\p16_service_context\lv2_kernel.elf'
PROJLOC=r'C:\Users\remus\ps2-netemu-disc\local_only\p16_service_context\ghidra\projects'
PROJNAME='lv2_targeted_d7f9d4de3683'

with pyghidra.open_program(ELF, project_location=PROJLOC, project_name=PROJNAME, analyze=False, language='PowerPC:BE:64:default') as flat:
    prog=flat.getCurrentProgram()
    mem=prog.getMemory()
    base=prog.getImageBase()
    print('PROG', prog.getName(), 'imagebase', base)
    fm=prog.getFunctionManager()
    print('num functions', fm.getFunctionCount())
    st=prog.getSymbolTable()
    # look for named symbols hinting syscall table / sm_shutdown
    for name in ['sys_sm_shutdown','sm_shutdown','syscall_table','sc_table']:
        it=st.getSymbols(name)
        for s in it:
            print('SYM', name, s.getAddress())
    # scan memory for a syscall-table: array of 8-byte pointers into 0x8000000000xxxxxx code
    from ghidra.program.model.address import AddressSet
    af=prog.getAddressFactory(); sp=af.getDefaultAddressSpace()
    def rq(va):
        try: return mem.getLong(sp.getAddress(va)) & 0xffffffffffffffff
        except: return None
    # heuristic: find long runs of valid code pointers
    blocks=[b for b in mem.getBlocks() if b.isInitialized()]
    for b in blocks:
        print('BLOCK', b.getName(), hex(b.getStart().getOffset()), hex(b.getEnd().getOffset()), 'x' if b.isExecute() else '-')
