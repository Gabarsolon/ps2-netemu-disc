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


def fast_snapshot(tick_count=37, seconds=8):
    """Sector 1 carrying the honest partial timer of a clean auto-return.

    The publication seal covers neither start/last/count nor the sector
    timestamp, so only those words need patching.
    """
    q = list(struct.unpack('>64Q', snapshot()))
    boot = q[13]
    q[15] = boot + 1 + seconds * 79800000  # mailbox last
    q[16] = tick_count                     # mailbox count
    q[3] = q[15] + 1000                    # sector now
    return struct.pack('>64Q', *q)


def extension_sector(magic, boot, requests=2, path=7):
    """A valid v11/v13 second sector: two accepted VUART requests, one of
    each kind, identities in request order, plus the prerequisite and
    device-identity records."""
    x = [0] * 64
    x[0], x[1], x[2], x[3] = magic, requests, boot, path
    for slot, (op, param, length, status, flags) in zip(
            (4, 16, 28),
            ((0x5004, 0x29, 0x38, 0x1234, None),
             (0x5005, 0x13, 0x70, 0x16, 0xa7),
             (0x5004, 0x46, 0x38, 0x1234, None))):
        r = [0] * 12
        r[0] = (10 << 48) | (op << 32) | param
        r[1] = length                      # write status 0, bytes written
        r[2] = length                      # read status 0, total received
        r[3] = (6 << 56) | ((flags or 0) << 16) | status
        header = [0] * 8
        header[0] = 0x0000face00000000
        header[2] = op
        header[4] = status << 32            # status word at header+0x22
        if flags is not None:
            header[7] = flags << 56         # flags byte at header+0x38
        r[4:12] = header
        x[slot:slot + 12] = r
    x[40:43] = (0, 0, 0)                   # region-0 read: no content
    x[48:56] = [0x5052455130303031, 59, 0x55, 0, decoder.MASK, 0x5000000, 0, 0]
    x[56:59] = (1, 4, 2)                   # repo enum/bus/dev of the optical
    return struct.pack('>64Q', *x)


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

    def test_v13_clean_fast_return_decodes(self):
        # v13 records the clean auto-return flush: the honest partial timer
        # (>=1 tick, window not yet closed) with every other field intact.
        for tick_count, seconds in ((37, 8), (100, 8), (1, 0)):
            with self.subTest(tick_count=tick_count, seconds=seconds):
                base = fast_snapshot(tick_count, seconds)
                boot = struct.unpack('>64Q', base)[13]
                data = base + extension_sector(0x4f574e375a00000d, boot)
                result = decoder.decode(data)
                self.assertEqual(result['delivery'], 'clean_fast_return')
                self.assertEqual(result['status'], 'owned')
                self.assertEqual(result['probe_v11']['requests'], 2)
                auth = result['probe_v11']['auth']
                self.assertEqual([r['param'] for r in auth], ['0x29', '0x13', '0x46'])

    def test_v12_marker_rejects_partial_timer(self):
        # The v12 marker must keep the full 20s/count==100 requirement; only
        # the v13 marker may carry the clean auto-return facts.
        base = fast_snapshot()
        boot = struct.unpack('>64Q', base)[13]
        with self.assertRaisesRegex(ValueError, 'Invalid boot/timer facts'):
            decoder.decode(base + extension_sector(0x4f574e375a00000c, boot))

    def test_v13_marker_still_accepts_stalled_facts(self):
        # The TERMINAL self-delivery (stalled exit) is unchanged under v13.
        base = snapshot()
        boot = struct.unpack('>64Q', base)[13]
        result = decoder.decode(base + extension_sector(0x4f574e375a00000d, boot))
        self.assertEqual(result['delivery'], 'stalled_terminal')
        self.assertTrue(result['pattern_pass'])


if __name__ == '__main__':
    unittest.main()
