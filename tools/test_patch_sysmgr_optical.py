"""Offline checks: no HTTP, console access, or live RAM writes."""
import contextlib
import importlib.util
import io
from pathlib import Path
import types
import unittest
from unittest.mock import patch

spec = importlib.util.spec_from_file_location(
    'optical_patcher', Path(__file__).with_name('patch_sysmgr_optical.py'))
mod = importlib.util.module_from_spec(spec)
spec.loader.exec_module(mod)


class OpticalPatchTests(unittest.TestCase):
    def setUp(self):
        self.output = contextlib.redirect_stdout(io.StringIO())
        self.output.__enter__()
        self.addCleanup(self.output.__exit__, None, None, None)
        mod.args = types.SimpleNamespace(start=0x1000, end=0x2000)

    def locate(self, states, duplicate=False, missing=False):
        raw = bytearray(512)
        for index, (site, state) in enumerate(zip(mod.SITES, states)):
            sig = bytearray(site['sig'])
            offset = site['patch_off']
            sig[offset:offset+4] = bytes.fromhex(site[state])
            if not (missing and index == 1):
                raw[index*64:index*64+len(sig)] = sig
            if duplicate and index == 0:
                raw[256:256+len(site['sig'])] = site['sig']
        with patch.object(mod, 'scan_runs', return_value=[(0x1000, bytes(raw))]):
            return mod.locate(0x1000, 0x2000)

    def test_locates_all_stock_patched_combinations(self):
        for a in ('stock', 'patch'):
            for b in ('stock', 'patch'):
                found = self.locate((a, b))
                self.assertEqual([found[s['name']][1] for s in mod.SITES],
                                 [0x1004, 0x1048])

    def test_ambiguous_stock_and_patched_sites_are_rejected(self):
        found = self.locate(('patch', 'stock'), duplicate=True)
        self.assertNotIn(mod.SITES[0]['name'], found)
        with patch.object(mod, 'poke_word') as poke:
            self.assertEqual(mod.change(found, 'stock'), 1)
            poke.assert_not_called()

    def test_missing_site_refuses_all_writes(self):
        found = self.locate(('patch', 'stock'), missing=True)
        with patch.object(mod, 'poke_word') as poke:
            self.assertEqual(mod.change(found, 'stock'), 1)
            poke.assert_not_called()

    def test_unknown_second_word_prevents_first_write(self):
        found = self.locate(('stock', 'stock'))
        with patch.object(mod, 'peek_word', side_effect=['7c004838', 'deadbeef']), \
                patch.object(mod, 'poke_word') as poke:
            self.assertEqual(mod.change(found, 'patch'), 1)
            poke.assert_not_called()

    def test_apply_restore_and_idempotence(self):
        found = self.locate(('stock', 'stock'))
        words = {found[s['name']][1]: s['stock'] for s in mod.SITES}
        def poke(address, value):
            words[address] = value
        with patch.object(mod, 'locate', return_value=found), \
                patch.object(mod, 'peek_word', side_effect=words.__getitem__), \
                patch.object(mod, 'poke_word', side_effect=poke) as writes:
            self.assertEqual(mod.apply(), 0)
            self.assertEqual(mod.apply(), 0)
            self.assertEqual(writes.call_count, 2)
            self.assertEqual(mod.restore(), 0)
            self.assertEqual(mod.restore(), 0)
            self.assertEqual(writes.call_count, 4)
            self.assertEqual(list(words.values()), [s['stock'] for s in mod.SITES])

    def test_failed_readback_is_failure(self):
        found = self.locate(('stock', 'stock'))
        words = {found[s['name']][1]: s['stock'] for s in mod.SITES}
        with patch.object(mod, 'peek_word', side_effect=words.__getitem__), \
                patch.object(mod, 'poke_word') as writes:
            self.assertEqual(mod.change(found, 'patch'), 1)
            self.assertEqual(writes.call_count, 1)

    def test_change_between_preflight_and_write_is_rejected(self):
        found = self.locate(('stock', 'stock'))
        with patch.object(mod, 'peek_word',
                          side_effect=['7c004838', '38600001', 'deadbeef']), \
                patch.object(mod, 'poke_word') as writes:
            self.assertEqual(mod.change(found, 'patch'), 1)
            writes.assert_not_called()


if __name__ == '__main__':
    unittest.main()
