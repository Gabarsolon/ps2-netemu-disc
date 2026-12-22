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
with pyghidra.open_program(ELF, project_location=PROJLOC, project_name='lv2_targeted_d7f9d4de3683', analyze=False, language='PowerPC:BE:64:default') as flat:
    prog=flat.getCurrentProgram(); mem=prog.getMemory(); af=prog.getAddressFactory(); sp=af.getDefaultAddressSpace()
    A=lambda va: sp.getAddress('%x'%(va & 0xffffffffffffffff))
    def rq(va):
        try: return mem.getLong(A(va)) & 0xffffffffffffffff
        except Exception: return None
    TLO,THI=0x8000000000003080,0x80000000002d60b3
    def txtva(v): return v is not None and (v&3)==0 and TLO<=v<=THI
    OLO,OHI=0x8000000000303370,0x8000000000347ba7
    def opdva(v): return v is not None and (v&7)==0 and OLO<=v<=OHI
    for stride in (8,16):
        best=(0,0)
        for b in mem.getBlocks():
            if not b.isInitialized(): continue
            s=b.getStart().getOffset()&0xffffffffffffffff; e=b.getEnd().getOffset()&0xffffffffffffffff
            va=(s+7)&~7; run=0; rs=va
            while va<e-stride:
                if opdva(rq(va)):
                    if run==0: rs=va
                    run+=1
                    if run>best[0]: best=(run,rs)
                else: run=0
                va+=stride
        print('OPD-ptr stride',stride,'best run',best[0],'@',hex(best[1]))
        if best[0]>=300:
            tbl=best[1]
            for n in (0,1,377,378,379,380):
                d=rq(tbl+n*stride)
                ent=rq(d) if d else None
                print('  sc',n,'desc',hex(d or 0),'-> entry',hex(ent or 0))
    # Find the syscall table: look for a region where entries are text VAs at stride 8 or 16,
    # with >=400 valid entries. Scan whole image.
    for stride in (8,16):
        best=(0,0)
        for b in mem.getBlocks():
            if not b.isInitialized(): continue
            s=b.getStart().getOffset()&0xffffffffffffffff; e=b.getEnd().getOffset()&0xffffffffffffffff
            va=(s+7)&~7
            run=0; rs=va
            while va<e-stride:
                if txtva(rq(va)):
                    if run==0: rs=va
                    run+=1
                    if run>best[0]: best=(run,rs)
                else:
                    run=0
                va+=stride
        print('stride',stride,'best run len',best[0],'@',hex(best[1]))
    # Also: dump longs 0x345000..0x349000 to eyeball the table near 3.55's 0x347138
    print('--- dump 0x345800..0x347900 (look for VA cluster) ---')
    va=0x8000000000345800
    while va<0x8000000000347900:
        vals=[rq(va+i*8) for i in range(4)]
        line='%012x:'%(va&0xffffffffffff)+' '.join('%016x'%(v or 0) for v in vals)
        va+=32
        # only print lines containing a text VA
        if any(txtva(v) for v in vals): print(line)
