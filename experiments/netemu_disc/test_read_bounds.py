"""Run the existing C byte reader on the PC with a synthetic sector provider.

Only s1_read and fast_memcpy are extracted and compiled. No drive, firmware,
authentication code, hypercall, or console connection is compiled or executed.
"""
import ctypes
import hashlib
import json
from pathlib import Path
import shutil
import subprocess
import tempfile
import unittest

HERE = Path(__file__).resolve().parent
OUT = HERE.parents[1] / 'local_only/disc_read_validation'
MASK = (1 << 64) - 1


def function(source, signature):
    start = source.index(signature)
    return source[start:source.index('\n}\n', start) + 3]


MOCK = r'''
#include "disc.h"
static volatile struct DiscMailbox mailbox;
static u8 staging[4096 + 32 * 2048];
static u64 facts[9];
static u32 fail_at;
#undef DISC_MAILBOX
#define DISC_MAILBOX (&mailbox)
#define EXPORT __declspec(dllexport)

EXPORT void test_reset(u64 size, u32 flags, u32 failure) {
    mailbox.flags = flags;
    mailbox.disc_size = size;
    mailbox.buf_ea = (u64)staging;
    mailbox.read_calls = 0;
    mailbox.last_lba = 0;
    for (u32 i = 0; i < 9; i++) facts[i] = 0;
    fail_at = failure;
}
EXPORT u64 test_fact(u32 index) { return facts[index]; }
s64 raw_read(s32 fd, u64 off, void *buf, u64 size) {
    facts[1]++;
    facts[5] = (u32)fd; facts[6] = off;
    facts[7] = (u64)buf; facts[8] = size;
    return -19;
}
static int read_atapi_sectors(u32 lba, u32 sectors) {
    facts[0]++;
    facts[3] = lba; facts[4] = sectors;
    if (sectors == 0 || sectors > 32) { facts[2]++; return -1; }
    if (fail_at && facts[0] >= fail_at) return -1;
    for (u32 i = 0; i < sectors * 2048; i++)
        staging[4096 + i] = (u8)(((u64)lba * 2048 + i) % 251);
    return 0;
}
'''


class ReadBoundsTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        OUT.mkdir(parents=True, exist_ok=True)
        cls.scratch = tempfile.TemporaryDirectory(prefix='reader_', dir=OUT)
        cls.addClassCleanup(cls.scratch.cleanup)
        directory = Path(cls.scratch.name)
        source = (HERE / 'src/disc.c').read_text()
        cls.extracted = (function(source, 'static inline void fast_memcpy(') +
                         function(source, 'int s1_read('))
        harness = directory / 'reader.c'
        harness.write_text(MOCK + cls.extracted + '''
EXPORT int test_read(int fd, u64 off, u8 *buf, u64 size) {
    return s1_read(fd, off, buf, size);
}
''')
        compiler = shutil.which('clang') or r'C:\Program Files\LLVM\bin\clang.exe'
        library = directory / 'reader.dll'
        command = [compiler, '--target=x86_64-pc-windows-msvc', '-shared',
                   '-nostdlib', '-fuse-ld=lld', '-Wl,/noentry', '-Oz',
                   '-ffreestanding', '-fno-builtin', '-I', str(HERE / 'src'),
                   str(harness), '-o', str(library)]
        subprocess.run(command, check=True, capture_output=True, text=True)
        cls.dll = ctypes.CDLL(str(library))
        cls.dll.test_reset.argtypes = [ctypes.c_uint64, ctypes.c_uint32, ctypes.c_uint32]
        cls.dll.test_reset.restype = None
        cls.dll.test_read.argtypes = [ctypes.c_int, ctypes.c_uint64,
                                     ctypes.c_void_p, ctypes.c_uint64]
        cls.dll.test_read.restype = ctypes.c_int
        cls.dll.test_fact.argtypes = [ctypes.c_uint32]
        cls.dll.test_fact.restype = ctypes.c_uint64
        # Windows keeps a loaded DLL open until FreeLibrary; release before cleanup.
        cls.addClassCleanup(cls.unload)

    @classmethod
    def unload(cls):
        import _ctypes
        _ctypes.FreeLibrary(cls.dll._handle)
        cls.dll = None

    def read(self, off, count, disc_size, *, fail_at=0, flags=1, fd=0xbd00,
             pointer=None, capacity=None, unaligned=False):
        if capacity is None:
            capacity = max(8192, count if count < (1 << 20) else 8192)
        prefix = 33 if unaligned else 32
        memory = ctypes.create_string_buffer(
            b'\x6d' * prefix + b'\xa5' * capacity + b'\x7e' * 32)
        address = ctypes.addressof(memory) + prefix
        self.dll.test_reset(disc_size, flags, fail_at)
        result = self.dll.test_read(fd, off, address if pointer is None else pointer, count)
        self.assertEqual(memory.raw[:prefix], b'\x6d' * prefix)
        self.assertEqual(memory.raw[prefix + capacity:prefix + capacity + 32], b'\x7e' * 32)
        self.assertEqual(self.dll.test_fact(2), 0, 'Sector count exceeded staging buffer')
        return result, memory.raw[prefix:prefix + capacity], address

    def test_offset_length_overflow_clamps_to_remaining_bytes(self):
        result, data, _ = self.read(1, MASK, 16, fail_at=2)
        self.assertEqual(result, 15)
        self.assertEqual(data, bytes(range(1, 16)) + b'\xa5' * (len(data) - 15))
        self.assertEqual(self.dll.test_fact(0), 1)

    def test_unrepresentable_return_count_is_rejected_before_io(self):
        result, data, _ = self.read(0, 1 << 31, MASK, fail_at=1)
        self.assertEqual(result, -1)
        self.assertEqual(data, b'\xa5' * len(data))
        self.assertEqual(self.dll.test_fact(0), 0)

    def test_destination_wrap_is_rejected_before_io(self):
        result, _, _ = self.read(0, 16, 2048, pointer=MASK - 7, fail_at=1)
        self.assertEqual(result, -1)
        self.assertEqual(self.dll.test_fact(0), 0)

    def test_unrepresentable_sector_address_is_rejected_before_io(self):
        for off, count in ((1 << 43, 1), ((1 << 43) - 1, 2)):
            with self.subTest(off=off, count=count):
                result, data, _ = self.read(off, count, (1 << 43) + 2048, fail_at=1)
                self.assertEqual(result, -1)
                self.assertEqual(data, b'\xa5' * len(data))
                self.assertEqual(self.dll.test_fact(0), 0)

    def test_last_representable_sector_is_readable(self):
        off = ((1 << 32) - 1) * 2048
        result, data, _ = self.read(off, 8, 1 << 43)
        self.assertEqual(result, 8)
        self.assertEqual(data[:8], bytes(i % 251 for i in range(off, off + 8)))
        self.assertEqual(data[8:], b'\xa5' * (len(data) - 8))
        self.assertEqual(self.dll.test_fact(3), (1 << 32) - 1)

    def test_first_sector_failure_is_an_error(self):
        for off in (0, 17):
            with self.subTest(off=off):
                result, data, _ = self.read(off, 100, 4096, fail_at=1)
                self.assertEqual(result, -1)
                self.assertEqual(data, b'\xa5' * len(data))

    def test_later_sector_failure_preserves_partial_count(self):
        result, data, _ = self.read(2047, 5000, 8192, fail_at=2)
        self.assertEqual(result, 1)
        self.assertEqual(data, bytes([2047 % 251]) + b'\xa5' * (len(data) - 1))

    def test_unaligned_read_spans_sectors(self):
        result, data, _ = self.read(2047, 5000, 8192, unaligned=True)
        self.assertEqual(result, 5000)
        expected = bytes(i % 251 for i in range(2047, 7047))
        self.assertEqual(data, expected + b'\xa5' * (len(data) - 5000))

    def test_large_read_uses_bounded_batches(self):
        size = 70 * 2048
        result, data, _ = self.read(0, size, size)
        self.assertEqual(result, size)
        self.assertEqual(data, bytes(i % 251 for i in range(size)))
        self.assertEqual(self.dll.test_fact(0), 3)
        self.assertEqual(self.dll.test_fact(3), 64)
        self.assertEqual(self.dll.test_fact(4), 6)

    def test_zero_length_and_eof_do_no_io(self):
        for off, count in ((0, 0), (4096, MASK), (4097, 1)):
            with self.subTest(off=off, count=count):
                result, data, _ = self.read(off, count, 4096)
                self.assertEqual(result, 0)
                self.assertEqual(data, b'\xa5' * len(data))
                self.assertEqual(self.dll.test_fact(0), 0)

    def test_nonvirtual_read_preserves_native_arguments_and_error(self):
        result, data, address = self.read(123, MASK, 0, fd=7)
        self.assertEqual(result, -19)
        self.assertEqual(data, b'\xa5' * len(data))
        self.assertEqual(self.dll.test_fact(0), 0)
        self.assertEqual(self.dll.test_fact(1), 1)
        self.assertEqual([self.dll.test_fact(i) for i in range(5, 9)],
                         [7, 123, address, MASK])

    def test_unopened_reader_and_invalid_destination_do_no_io(self):
        for flags, pointer in ((0, None), (1, 0), (1, 0x7fffff)):
            with self.subTest(flags=flags, pointer=pointer):
                result, data, _ = self.read(0, 100, 4096, flags=flags, pointer=pointer)
                self.assertEqual(result, -1)
                self.assertEqual(data, b'\xa5' * len(data))
                self.assertEqual(self.dll.test_fact(0), 0)


if __name__ == '__main__':
    suite = unittest.defaultTestLoader.loadTestsFromTestCase(ReadBoundsTests)
    result = unittest.TextTestRunner(verbosity=2).run(suite)
    if result.wasSuccessful():
        receipt = dict(tests=result.testsRun,
                       disc_source_sha256=hashlib.sha256((HERE / 'src/disc.c').read_bytes()).hexdigest(),
                       exercised_functions_sha256=hashlib.sha256(ReadBoundsTests.extracted.encode()).hexdigest(),
                       scope='Host-compiled C byte reader with synthetic sectors; no PPC ABI, optical transfer, authentication, or console boot proof')
        (OUT / 'read_bounds.json').write_text(json.dumps(receipt, indent=2) + '\n')
    raise SystemExit(not result.wasSuccessful())
