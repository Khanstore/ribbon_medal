"""Run directly without an Odoo database; executes actual price/preview methods."""
import ast
import datetime
import importlib.util
from pathlib import Path
from types import SimpleNamespace as NS
import unittest
from lxml import html

ROOT = Path(__file__).parents[1]
spec = importlib.util.spec_from_file_location('presentation', ROOT / 'tools/workflow_presentation.py')
presentation = importlib.util.module_from_spec(spec)
spec.loader.exec_module(presentation)


def method(path, name):
    tree = ast.parse(path.read_text())
    node = next(n for n in ast.walk(tree) if isinstance(n, ast.FunctionDef) and n.name == name)
    node.decorator_list = []
    scope = {'fields': NS(Date=NS(to_date=lambda value: value,
        context_today=lambda record: datetime.date(2026, 11, 4)))}
    exec(compile(ast.Module(body=[node], type_ignores=[]), str(path), 'exec'), scope)
    return scope[name]


price = method(ROOT / 'models/sale_order_line_workflow.py', '_rm_price_values')
preview = method(ROOT / 'wizard/rm_sale_line_person_wizard.py', '_compute_rack_total_price')


class Empty:
    def __bool__(self): return False
    def __getattr__(self, name): return self
    def __or__(self, other): return other
    def mapped(self, name): return []


class Options:
    def mapped(self, name): return [15]


class PriceModel:
    def __init__(self): self.env = self
    def __getitem__(self, name): return self
    def with_company(self, company): return self
    def browse(self, ids): return [NS(id=k, _rm_deposit_rate=lambda kind: 60) for k in ids]
    def _rm_price_values(self, *args): return price(self, *args)
    def new(self, *args, **kwargs): raise AssertionError('Preview must never instantiate a sale line')


class Patch30Tests(unittest.TestCase):
    def setUp(self):
        self.company = NS(currency_id=NS(_convert=lambda amount, currency, company, date, **kwargs: amount * currency.factor))
        self.currency = NS(factor=1)
        self.person = NS(with_company=lambda company: self.person, _rack_price=lambda kind: 300)
        self.model = PriceModel()
        self.company.currency_id.factor = 1

    def item(self, name, assembly):
        return dict(name=name, unit='Units', required=1, on_hand=2, reserved=0,
                    available=2, shortage=0, status='Available', assembly=assembly)

    def test_marked_materials_are_inside_closed_disclosure(self):
        doc = html.fromstring(str(presentation.render_stock_panels([
            self.item('Complete rack', True), self.item('Medal part', True),
            self.item('Ribbon', False), self.item('Medal', False)], [])))
        details = doc.xpath('.//details')[0]
        self.assertNotIn('open', details.attrib)
        self.assertEqual(len(details.xpath('.//tbody/tr')), 2)
        self.assertEqual(len(doc.xpath('./div/table/tbody/tr')), 2)
        self.assertIn('Medal part', doc.xpath('./div/table')[0].text_content())

    def test_record_names_and_commitments_are_escaped(self):
        attack = '<script>alert(1)</script>'
        doc = html.fromstring(str(presentation.render_stock_panels([
            self.item(attack, False)], [(attack, attack, attack, attack)])))
        self.assertFalse(doc.xpath('.//script'))
        self.assertIn(attack, doc.text_content())

    def test_no_empty_material_disclosure(self):
        doc = html.fromstring(str(presentation.render_stock_panels([self.item('Rack', True)], [])))
        self.assertFalse(doc.xpath('.//details'))

    def test_total_deposit_price_not_multiplied_by_rack_quantity(self):
        value = price(self.model, self.person, 'tunic_medal', 3, {1: 1},
            self.company, self.currency, datetime.date.today(), Empty())
        self.assertEqual(value, 280)
        self.assertEqual(value * 3, 840)

    def test_options_and_currency_apply_to_same_price_formula(self):
        value = price(self.model, self.person, 'ribbon', 1, {},
            self.company, NS(factor=2), datetime.date.today(), Options())
        self.assertEqual(value, 630)

    def test_incomplete_preview_is_zero(self):
        self.assertEqual(price(self.model, Empty(), 'ribbon', 1, {}, self.company, self.currency, None, Empty()), 0)
        self.assertEqual(price(self.model, self.person, 'ribbon', 0, {}, self.company, self.currency, None, Empty()), 0)

    def run_preview(self, order):
        class Env:
            company = self.company
            def __getitem__(env, name): return self.model
        wizard = NS(order_id=order, line_id=Empty(), env=Env(),
            person_id=self.person, rack_type='ribbon', rack_quantity=1, configuration_locked=False,
            _deposit_quantities=lambda: {})
        class Wizards(list):
            env = wizard.env
        preview(Wizards([wizard]))
        return wizard.rack_total_price

    def test_no_order_preview_never_reads_line_name(self):
        self.assertEqual(self.run_preview(Empty()), 300)

    def test_virtual_unsaved_order_preview_uses_record_directly(self):
        class Unsaved:
            company_id = self.company
            currency_id = NS(factor=2)
            date_order = None
            @property
            def id(self): raise AssertionError('Do not flatten an unsaved order to an ID')
        self.assertEqual(self.run_preview(Unsaved()), 600)


if __name__ == '__main__':
    unittest.main(verbosity=2)
