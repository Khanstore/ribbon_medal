"""Exercise the cleanup decision without an Odoo installation."""
import ast
from pathlib import Path
from types import SimpleNamespace
import unittest


class Parent:
    def _process_end_unlink_record(self, record):
        self.delegated.append(record.id)
        return True


class Record:
    def __init__(self, name, rid):
        self._name, self.id = name, rid

    def __len__(self):
        return 1


class TestCleanup(unittest.TestCase):
    def setUp(self):
        filename = Path(__file__).parents[1] / 'models/ir_model_data.py'
        tree = ast.parse(filename.read_text())
        tree.body = [n for n in tree.body if not isinstance(n, ast.ImportFrom)]
        scope = dict(api=SimpleNamespace(model=lambda f: f), models=SimpleNamespace(Model=Parent))
        exec(compile(tree, str(filename), 'exec'), scope)
        scope['_reference'] = lambda cr, rid: 'public.rm_rack_line_item.award_id' if rid == 567 else None
        self.data = scope['IrModelData']()
        self.data.env = SimpleNamespace(cr=None)
        self.data.delegated = []

    def test_keeps_referenced_prb(self):
        self.data._process_end_unlink_record(Record('rm.prb', 567))
        self.assertFalse(self.data.delegated)

    def test_unreferenced_uses_parent(self):
        self.assertTrue(self.data._process_end_unlink_record(Record('rm.prb', 568)))
        self.assertEqual(self.data.delegated, [568])

    def test_other_models_unchanged(self):
        self.assertTrue(self.data._process_end_unlink_record(Record('rm.decoration', 567)))
        self.assertEqual(self.data.delegated, [567])
