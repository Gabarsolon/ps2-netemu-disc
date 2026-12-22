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
BASE=0x8000000000000000

with pyghidra.open_program(ELF, project_location=PROJLOC, project_name=PROJNAME, analyze=False, language='PowerPC:BE:64:default') as flat:
    prog=flat.getCurrentProgram(); mem=prog.getMemory()
    af=prog.getAddressFactory(); sp=af.getDefaultAddressSpace()
    A=lambda va: sp.getAddress('%x'%(va & 0xffffffffffffffff))
    def rq(va):
        try: return mem.getLong(A(va)) & 0xffffffffffffffff
        except Exception: return None
    def rw(va):
        try: return mem.getInt(A(va)) & 0xffffffff
        except Exception: return None
    print('PROBE word@3080', hex(rw(0x8000000000003080) or 0), 'long@303370', hex(rq(0x8000000000303370) or 0))
    # text range from blocks
    txt=[]
    for b in mem.getBlocks():
        if b.isInitialized() and b.isExecute():
            txt.append((b.getStart().getOffset()&0xffffffffffffffff, b.getEnd().getOffset()&0xffffffffffffffff))
    tlo=0x3000; thi=max(t[1] for t in txt)
    print('TEXT', hex(tlo), hex(thi))
    print('INIT BLOCKS:')
    for b in mem.getBlocks():
        if b.isInitialized():
            print('  ', b.getName(), hex(b.getStart().getOffset()&0xffffffffffffffff), hex(b.getEnd().getOffset()&0xffffffffffffffff))
    def iscode(v):
        return v is not None and (v&3)==0 and tlo<=v<=thi
    # scan initialized blocks for runs of code pointers; collect all runs >=40
    runs=[]
    for b in mem.getBlocks():
        if not b.isInitialized(): continue
        s=b.getStart().getOffset()&0xffffffffffffffff; e=b.getEnd().getOffset()&0xffffffffffffffff
        va=(s+7)&~7
        run=0; runstart=va
        while va < e-8:
            v=rq(va)
            if iscode(v):
                if run==0: runstart=va
                run+=1
            else:
                if run>=40: runs.append((run,runstart))
                run=0
            va+=8
        if run>=40: runs.append((run,runstart))
    runs.sort(reverse=True)
    print('TOP RUNS (len,start):')
    for rl,rs in runs[:15]: print('   len',rl,'@',hex(rs),'end',hex(rs+rl*8))
    # pick the run that spans index 379 as text VAs (the syscall table): longest run >=600, else longest
    cand=[r for r in runs if r[0]>=600] or runs
    runlen,tbl=cand[0] if cand else (0,0)
    print('TABLE pick', hex(tbl), 'len', runlen)
    # print entries around 377..381
    for n in (375,376,377,378,379,380,381):
        v=rq(tbl+n*8)
        print('sc',n, hex(tbl+n*8), '->', hex(v) if v else v)
    h379=rq(tbl+379*8)
    print('=== sys_sm_shutdown handler @', hex(h379) if h379 else h379)
    # disassemble first 80 instrs raw
    if h379:
        from ghidra.app.util import PseudoDisassembler
        pd=PseudoDisassembler(prog)
        va=h379
        for i in range(90):
            w=rw(va)
            if w is None: break
            try:
                instr=pd.disassemble(A(va))
                txt=str(instr) if instr else '?'
            except Exception as ex:
                txt='?%s'%ex
            print('%08x: %08x  %s'%(va & 0xffffffff, w, txt))
            va+=4
