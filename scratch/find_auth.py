import struct
from pathlib import Path

base = 0x100000
d = Path(r'C:\Users\remus\ps2-netemu-disc\local_only\lv1_mem_100000_300000.bin').read_bytes()
N = len(d)

def w(off): return struct.unpack_from('>I', d, off)[0]

# li r3, imm  = 0x38600000 | imm   ; find auth params 0x46, 0x52, 0x29, 0x02, 0x1e, 0x5a
params = {0x02:'load',0x1e:'unload',0x29:'reset+cleankey',0x46:'auth BD drive',
          0x52:'auth PS2 disc insert',0x5a:'(90)',0x13:'0x13',0x04:'0x04'}
print("=== li r3,<param> sites ===")
for off in range(0, N-4, 4):
    v = w(off)
    if (v & 0xffff0000)==0x38600000:
        imm = v & 0xffff
        if imm in params:
            # show the next instr (often bl to the sender)
            nxt = w(off+4)
            tgt=''
            if (nxt>>26)==18:
                li = nxt & 0x3fffffc
                if li&0x2000000: li-=0x4000000
                tgt = f" -> bl {(base+off+4+li)&0xffffffff:#x}" if not (nxt&2) else f" -> bla {li:#x}"
            print(f"  {base+off:#08x}: li r3,{imm:#x} ({params[imm]}){tgt}")

# callers of 0x167d50 and what 0x167d50 is (first 12 instrs)
print("\n=== 0x167d50 prologue ===")
for off in range(0x167d50-base, 0x167d50-base+0x60, 4):
    print(f"  {base+off:#08x}: {w(off):08x}")

print("\n=== callers of 0x167d50 (bl within dump) ===")
tgt=0x167d50
for off in range(0,N-4,4):
    v=w(off)
    if (v>>26)==18 and not (v&2):
        li=v&0x3fffffc
        if li&0x2000000: li-=0x4000000
        if ((base+off+li)&0xffffffff)==tgt and (v&1):
            print(f"  bl@ {base+off:#08x}")
