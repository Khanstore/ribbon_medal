import csv
import importlib.util
from base64 import b64encode
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch
from xml.etree import ElementTree as ET

ROOT = Path(__file__).resolve().parents[1]
spec = importlib.util.spec_from_file_location('image_library', ROOT / 'tools/image_library.py')
lib = importlib.util.module_from_spec(spec)
spec.loader.exec_module(lib)


class TestImageLibrary(unittest.TestCase):
    def test_index_matches_seed_files(self):
        with open(ROOT / 'data/rm.decoration.csv', encoding='utf-8-sig') as f:
            expected = {row['id']: [lib.source_path(field, row['id']) if row['is_medal' if field == 'medal_product_tmpl_id' else 'is_ribbon'] == '1' else '' for field in
                        ('ribbon_product_tmpl_id', 'medal_product_tmpl_id')] for row in csv.DictReader(f)}
        for data in (ROOT / 'data').glob('*.xml'):
            for rec in ET.parse(data).iter('record'):
                key = rec.get('id')
                if rec.get('model') == 'rm.attachment':
                    expected[key] = [lib.source_path('device_product_tmpl_id', key), '']
                elif rec.get('model') == 'product.template':
                    expected[key] = ['accessories/' + key.removeprefix('product_') + '.png', '']
        with open(lib.ROOT / 'index.csv', encoding='utf-8-sig') as f:
            rows = list(csv.DictReader(f))
        self.assertEqual(len(rows), len(expected))
        self.assertEqual(expected, {r['External ID']: [r['Ribbon or product'], r['Medal']] for r in rows})
        names = [n for pair in expected.values() for n in pair if n]
        names.extend(lib.source_path(field, '') for field in lib.SLOTS)
        self.assertEqual(len(names), len(set(names)))
        for name in names:
            with self.subTest(name=name):
                self.assertTrue(lib.read_png(name))

    def test_manual_image_wins_and_empty_is_repaired(self):
        self.assertEqual(lib.decision(None, None, 'new'), 'load')
        self.assertEqual(lib.decision(b64encode(b'manual'), None, 'new'), 'protected')
        stamp = 'old:' + lib.digest(b'converted')
        self.assertEqual(lib.decision(b64encode(b'manual'), stamp, 'new'), 'protected')
        self.assertEqual(lib.decision(False, stamp, 'old'), 'load')

    def test_changed_source_after_odoo_resize(self):
        stamp = 'old:' + lib.digest(b'converted')
        self.assertEqual(lib.decision(b64encode(b'converted'), stamp, 'old'), 'unchanged')
        self.assertEqual(lib.decision(b64encode(b'converted'), stamp, 'new'), 'load')

    def test_invalid_input(self):
        with tempfile.TemporaryDirectory() as folder, patch.object(lib, 'ROOT', Path(folder).resolve()):
            (lib.ROOT / 'bad.png').write_bytes(b'not a PNG')
            for name in ('bad.png', 'missing.png', '../escape.png', 'wrong.gif'):
                with self.assertRaises((OSError, ValueError)):
                    lib.read_png(name)

    def test_reload_skips_only_verified_unchanged_png(self):
        path = 'ribbons/untaes.png'
        data = lib.read_png(path)
        digest = lib.digest(data)
        stamp = digest + ':' + lib.digest(b'saved')
        with patch.object(lib, '_validate_png', wraps=lib._validate_png) as validate:
            self.assertEqual(lib.prepare_artwork(path, b64encode(b'saved'), stamp)[0], 'unchanged')
            validate.assert_not_called()
            self.assertEqual(lib.prepare_artwork(path, b64encode(b'custom'), stamp)[0], 'protected')
            self.assertEqual(lib.prepare_artwork(path, b64encode(b'saved'), 'old:' + lib.digest(b'saved'))[0], 'load')
            self.assertEqual(lib.prepare_artwork(path, False, stamp)[0], 'load')
            self.assertEqual(validate.call_count, 3)
