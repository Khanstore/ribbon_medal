"""Focused regression checks without a database. Run this file directly."""
import ast
import importlib.util
from pathlib import Path
from types import SimpleNamespace as NS
import unittest

ROOT = Path(__file__).parents[1]
spec = importlib.util.spec_from_file_location('units', ROOT/'tools/workflow_units.py')
units = importlib.util.module_from_spec(spec);spec.loader.exec_module(units)


def method(path, name):
    node = next(n for n in ast.walk(ast.parse(path.read_text())) if isinstance(n, ast.FunctionDef) and n.name == name)
    node.decorator_list = []
    scope = {}
    exec(compile(ast.Module(body=[node], type_ignores=[]), str(path), 'exec'), scope)
    return scope[name]


counts = method(ROOT/'models/res_partner.py', '_rm_medal_award_quantities')
rows = method(ROOT/'wizard/rm_sale_line_person_wizard.py', '_deposit_row_values')
report = method(ROOT/'models/sale_order_line_workflow.py', '_rm_medal_rack_stock_info')


class Uom:
    def __init__(self, name, category, factor):
        self.display_name, self.category_id, self.factor = name, category, factor
    def _compute_quantity(self, quantity, target, round=False):
        assert round is False
        return quantity * self.factor / target.factor


class Products(list):
    def browse(self, ids): return self
    def sorted(self, key): return self


class FakePerson:
    def __init__(self, sources): self.sources = sources
    def ensure_one(self): pass
    def _rm_medal_source_rows(self, size): return self.sources.get(size, [])
    def _rm_medal_award_quantities(self, size): return counts(self, size)


class FakeWizard:
    def __init__(self, person, quantity=1):
        self.person_id, self.rack_quantity, self.rack_type = person, quantity, 'tunic_medal'
        self.env = {'rm.prb': Products([NS(id=7, display_name='Shadhinata', sequence=1)])}
    def ensure_one(self): pass


class Patch31Tests(unittest.TestCase):
    def setUp(self):
        self.length = NS(display_name='Length')
        self.weight = NS(display_name='Weight')
        self.count = NS(display_name='Count')
        self.m = Uom('m', self.length, 1)
        self.cm = Uom('cm', self.length, .01)
        self.g = Uom('g', self.weight, .001)
        self.kg = Uom('kg', self.weight, 1)
        self.unit = Uom('Units', self.count, 1)

    def test_first_rack_counts_come_from_entitlements(self):
        person = FakePerson({'l': [NS(award_id=NS(id=7))]})
        self.assertEqual(counts(person, 'l'), {7: 1})

    def test_repeat_award_quantities_preserved(self):
        person = FakePerson({'l': [NS(award_id=NS(id=7)), NS(award_id=NS(id=7))]})
        self.assertEqual(counts(person, 'l'), {7: 2})

    def test_medal_sizes_have_independent_eligibility(self):
        person = FakePerson({'l': [NS(award_id=NS(id=7))], 's': []})
        self.assertEqual(counts(person, 's'), {})
        self.assertEqual(counts(person, 'l'), {7: 1})

    def test_rows_have_explicit_names_and_acquired_quantity(self):
        person = FakePerson({'l': [NS(award_id=NS(id=7))]})
        data = rows(FakeWizard(person, 3), {7: 1})
        self.assertEqual(data, [dict(award_id=7, award_name='Shadhinata', acquired_quantity=1, quantity=1)])

    def test_supplied_values_are_clamped_to_current_entitlements(self):
        person = FakePerson({'l': [NS(award_id=NS(id=7))]})
        self.assertEqual(rows(FakeWizard(person, 2), {7: 5})[0]['quantity'], 2)

    def test_empty_person_generates_no_blank_medal_rows(self):
        wizard = FakeWizard(None)
        self.assertEqual(rows(wizard), [])

    def test_centimetres_convert_without_rounding_away_material(self):
        product = NS(display_name='Ribbon', uom_id=self.m)
        self.assertAlmostEqual(units.inventory_quantity(product, 4, self.cm), .04)

    def test_grams_to_kilograms_is_a_valid_conversion(self):
        product = NS(display_name='Adhesive', uom_id=self.kg)
        self.assertAlmostEqual(units.inventory_quantity(product, 1, self.g), .001)

    def test_grams_to_units_requires_explicit_review(self):
        product = NS(display_name='Gum Portion', uom_id=self.unit)
        with self.assertRaisesRegex(ValueError, 'Gum Portion.*g.*Units'):
            units.inventory_quantity(product, 1, self.g)

    def test_missing_rule_unit_uses_product_unit(self):
        product = NS(display_name='Pin', uom_id=self.unit)
        self.assertEqual(units.inventory_quantity(product, 2, None), 2)

    def test_rack_report_never_constructs_or_validates_a_bom(self):
        product = NS(id=8, qty_available=4)
        part = NS(product_id=product, display_identity='Tunic medal part')
        class Catalog:
            def search(self, domain, limit): return NS(part_id=part)
        class Line:
            rack_type = 'tunic_medal'
            rm_snapshot = False
            product_id = product
            env = {'rm.medal.rack': Catalog()}
            def ensure_one(self): pass
            def _rm_design(self): raise AssertionError('Reports must not build a BOM')
            def _rm_stock_product(self, value): return value
        result = report(Line())
        self.assertEqual(result['part_stock'], 4)
        self.assertEqual(result['part_name'], 'Tunic medal part')

    def test_nonmedal_report_returns_no_medal_part(self):
        line = NS(rack_type='ribbon', ensure_one=lambda: None)
        self.assertFalse(report(line))


if __name__ == '__main__':
    unittest.main(verbosity=2)
