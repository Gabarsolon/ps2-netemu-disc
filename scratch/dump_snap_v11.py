"""Raw dump of an OWN7Z v11 (extension 0x4f574e375a00000b) snapshot sector-2.

The probe (owned.c v11) stores, past the lease at alloc+0xc00:
  0xc00 ext magic, 0xc08 requests, 0xc10 boot, 0xc18 path
  0xc20 vuart record (10,0x5004,0x29)   96 bytes
  0xc80 vuart record (10,0x5005,0x13)   96 bytes
  0xce0 vuart record (10,0x5004,0x46)   96 bytes   [v11]
  0xd40 probe_storage (s0, ares, d0)    24 bytes
  0xdc0 probe_storage (of, bus, dev)    24 bytes    [v11]
  0xd80 prerequisites PREQ0001          64 bytes
Sector 1 keeps the stock OWNSEC1 fields; q62/q63 hold probe open/close results.
"""
import struct
import sys

path = sys.argv[1] if len(sys.argv) > 1 else r'local_only/snap_owned_latest.bin'
d = open(path, 'rb').read()
q1 = struct.unpack('>64Q', d[:512])
x = struct.unpack('>64Q', d[512:1024])


def s32(v):
    return struct.unpack('>i', struct.pack('>I', v & 0xffffffff))[0]


def u16(v):
    return v & 0xffff


def flags8(v):
    return (v >> 16) & 0xff


def kind8(v):
    return v >> 56


print("file=%s size=%d nonzero=%d" % (path, len(d), sum(1 for b in d if b != 0)))
print("ext=%016x requests=%d boot=%016x path=%016x" % (x[0], x[1], x[2], x[3]))
print("opened=%d pathbits=%d" % (s32(x[3] >> 32), x[3] & 0xffffffff))
print("sector1: result=%016x alloc_ret=%016x mailbox_a=%016x timebase=%016x" % (
    q1[6], q1[7], q1[16], q1[3]))
for base, nm in ((4, '5004/0x29'), (16, '5005/0x13'), (28, '5004/0x46')):
    r = x[base:base + 12]
    print("-- %s: ident=%016x wr=%016x rd=%016x result=%016x kind=%d flags=%02x status=%d (stored=%d flags8=%02x)"
          % (nm, r[0], r[1], r[2], r[3], kind8(r[3]), flags8(r[3]),
             u16(r[3]), s32(r[2] >> 32), s32(r[3] >> 16 & 0xff)))
    print("   hdr:", " ".join("%016x" % v for v in r[4:12]))
print("-- probe_storage@0xd40 (s0,ares,d0):", ["%016x" % v for v in x[40:43]])
print("-- probe_storage@0xdc0 (of,bus,dev):", ["%016x" % v for v in x[43:46]])
print("-- PREQ@0xd80:", ["%016x" % v for v in x[48:56]])
print("-- sector1 q62/q63 (open/close probe):", "%016x" % q1[62], "%016x" % q1[63])
print("-- sector1 sec56-61 (stat):", ["%016x" % v for v in q1[56:62]])
EOF_MARKER_NOT_USED = None