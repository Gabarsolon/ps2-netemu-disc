"""Offline evidence checks using synthetic metadata, with no console access."""
import importlib.util
from pathlib import Path
import struct
import unittest

SPEC = importlib.util.spec_from_file_location(
    'decode_snapshot', Path(__file__).with_name('decode_snapshot.py'))
decoder = importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(decoder)


def snapshot(owned=True):
    """Construct a valid base sector without firmware, game data, or replies."""
    q = [0] * 64
    status = 1 if owned else 2
    a, p, e, boot = 0x80022440, 0x3b00000, 0x80000000, 0x100
    diagnostic = (1 << 56) | (3 << 32) | 0x80000000 if owned else 0
    m = [0, (status << 32) | 4, a if owned else 0, p, e, boot,
         boot + 1, boot + 1 + 20 * 79800000, 100, diagnostic, 0, 0]
    checksum = m[2] ^ m[3] ^ m[4] ^ m[5] ^ diagnostic ^ status
    checksum ^= checksum >> 33
    checksum = checksum * 0xff51afd7ed558ccd & decoder.MASK
    checksum ^= checksum >> 33
    m[0] = decoder.MAGIC | ((checksum ^ (checksum >> 32)) & 0xffffffff)
    q[:8] = [0x4f574e5345433100, 0x1000000000200, (status << 32) | 3,
             m[7] + 1, 0xb46100, 2, 1, m[2]]
    q[8:20] = m
    if owned:
        c = (a + 0x107f) & ~127
        d = c + 128
        def pattern(i, salt):
            return salt ^ (0x0101010101010101 * i & decoder.MASK)
        cs = sum(pattern(i, 0x434d445041543031) for i in range(8)) & decoder.MASK
        ds = sum(pattern(i, 0x4441544150415431) for i in range(256)) & decoder.MASK
        q[20:42] = [decoder.LEASE, a ^ p ^ e ^ boot ^ decoder.SALT,
                    a, 8192, p, e, p + a - e, c, p + c - e,
                    d, p + d - e, boot, a, diagnostic, 0, 0,
                    diagnostic & 0xffffffff, 0, 3, 4089, cs, ds]
        q[42:47] = [1, pattern(0, 0x434d445041543031),
                    pattern(7, 0x434d445041543031),
                    pattern(0, 0x4441544150415431),
                    pattern(255, 0x4441544150415431)]
        q[62] = (1 << 64) - 7
    q[47:53] = [0x30700d0, 0x949cb8, 3, 0, 0, 0]
    q[54], q[55], q[61] = 0x10200, 2, 65536
    return struct.pack('>64Q', *q)


class DecodeSnapshotTests(unittest.TestCase):
    def test_legacy_lengths_preserve_open_return(self):
        for size in (512, 1024, 65536):
            with self.subTest(size=size):
                result = decoder.decode(snapshot().ljust(size, b'\0'))
                self.assertEqual(result['probe_open_signed'], -7)
                self.assertEqual(result['probe_close_ret'], '0x0')
                self.assertIsNone(result['probe7z'])

    def test_unknown_extension_cannot_become_legacy_evidence(self):
        for size in (1024, 65536):
            with self.subTest(size=size):
                extension = struct.pack('>Q', 0x4f574e375a000099)
                data = (snapshot() + extension).ljust(size, b'\0')
                with self.assertRaisesRegex(ValueError, 'Unsupported snapshot extension'):
                    decoder.decode(data)

    def test_missing_extension_magic_with_populated_sector_is_rejected(self):
        data = bytearray(snapshot().ljust(1024, b'\0'))
        data[528] = 1
        with self.assertRaisesRegex(ValueError, 'Missing snapshot extension magic'):
            decoder.decode(bytes(data))

    def test_extended_read_word_is_not_an_open_return(self):
        base = bytearray(snapshot())
        base[496:504] = struct.pack('>Q', 0x058000339b000000)
        extension = [0] * 64
        extension[0], extension[2] = 0x4f574e375a000001, 0x100
        result = decoder.decode(bytes(base) + struct.pack('>64Q', *extension))
        self.assertEqual(result['probe7z']['read_first8'], '0x58000339b000000')
        self.assertFalse(result['probe7z']['content_proven'])
        for field in ('probe_open_signed', 'probe_open_ret', 'probe_close_ret'):
            self.assertIsNone(result[field])

    def test_declined_allocation_has_no_open_return(self):
        result = decoder.decode(snapshot(owned=False))
        self.assertEqual(result['status'], 'context declined')
        for field in ('probe_open_signed', 'probe_open_ret', 'probe_close_ret'):
            self.assertIsNone(result[field])


if __name__ == '__main__':
    unittest.main()
