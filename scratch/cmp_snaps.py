"""Byte-diff two OWN7Z snapshot files and print differing 8-byte words."""
import struct
import sys


def words(buf):
    return struct.unpack('>%dQ' % (len(buf) // 8), buf[:len(buf) // 8 * 8])


def main():
    a = open(sys.argv[1], 'rb').read()
    b = open(sys.argv[2], 'rb').read()
    print('sizes: %d vs %d' % (len(a), len(b)))
    wa = words(a)
    wb = words(b)
    n = min(len(wa), len(wb))
    bad = [i for i in range(n) if wa[i] != wb[i]]
    if len(a) != len(b):
        print('LENGTH DIFFERS')
    if not bad:
        print('identical in the first %d words' % n)
        return
    print('differing words: %d (of %d)' % (len(bad), n))
    groups = []
    start = prev = bad[0]
    for w in bad[1:]:
        if w != prev + 1:
            groups.append((start, prev))
            start = w
        prev = w
    groups.append((start, prev))
    for s, e in groups:
        base = s * 8
        va = ' '.join('%016x' % v for v in wa[s:e + 1])
        vb = ' '.join('%016x' % v for v in wb[s:e + 1])
        print('  word %d (sector %d +0x%03x):' % (s, base // 512, base % 512))
        print('    A: %s' % va)
        print('    B: %s' % vb)


main()