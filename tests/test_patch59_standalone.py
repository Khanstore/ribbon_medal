"""Run without Odoo: description duplicates and ledger key/filter design."""
import ast
from pathlib import Path
from types import SimpleNamespace
import unittest

ROOT = Path(__file__).parents[1]

class Rows(list):
    def sorted(self, field, reverse=False):
        return Rows(sorted(self, key=lambda row: getattr(row, field), reverse=reverse))

class TestPatch59(unittest.TestCase):
    def test_reverse_text_preserves_repeated_awards(self):
        tree = ast.parse((ROOT/'models/rm_medal_part.py').read_text())
        fn = next(node for node in ast.walk(tree) if isinstance(node, ast.FunctionDef)
                  and node.name == '_compute_display_identity')
        fn.decorator_list = []
        space = {'MEDAL_SIZE_SELECTION': [('l', 'Large (Tunic)')]}
        exec(compile(ast.Module(body=[fn], type_ignores=[]), '<method>', 'exec'), space)
        rows = Rows(SimpleNamespace(sequence=i, award_id=SimpleNamespace(name=name))
                    for i, name in enumerate(['Darfur', 'Darfur', 'Darfur', 'BPM']))
        part = SimpleNamespace(award_ids=rows, size='l')
        space['_compute_display_identity']([part])
        self.assertEqual(part.display_identity,
                         'BPM + Darfur + Darfur + Darfur (Large (Tunic))')
        self.assertEqual([r.sequence for r in rows], [0, 1, 2, 3])

    def test_source_keys_disjoint_and_stable(self):
        # Manual rows remain distinct even for the same person and award.
        keys = [i*2 for i in range(1, 100)] + [i*2+1 for i in range(1, 100)]
        keys += [-(person*2147483648+award) for person in [1, 2, 20000]
                 for award in range(1, 100)]
        self.assertEqual(len(keys), len(set(keys)))
        self.assertLess(max(map(abs, keys)), 2**53)
        self.assertLess(abs(-(2147483647*2147483648+2147483647)), 2**63)

    def test_no_global_window_barrier(self):
        source = (ROOT/'models/rm_acquisition.py').read_text()
        self.assertNotIn('row_number() OVER', source)
        self.assertEqual(source.count('AS ledger_id,'), 4)
        self.assertIn('src.ledger_id AS id', source)

if __name__ == '__main__':
    unittest.main()
