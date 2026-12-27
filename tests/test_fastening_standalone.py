"""Run recipe helpers and rule boundaries without an Odoo registry."""
import ast
import unittest
from math import isfinite
from pathlib import Path
from types import SimpleNamespace as Obj
from xml.etree import ElementTree

ROOT = Path(__file__).resolve().parents[1]
scope = dict(UserError=ValueError, _=lambda text: text, isfinite=isfinite,
             float_compare=lambda a, b, precision_digits: round(a-b, precision_digits),
             float_round=lambda q, precision_rounding: round(q / precision_rounding) * precision_rounding)
for filename in ('../tools/fastening', 'rm_fastening_rule', '../tools/workflow_math'):
    source = ast.parse((ROOT / 'models' / (filename + '.py')).read_text())
    for fn in ast.walk(source):
        if isinstance(fn, ast.FunctionDef) and fn.name in ('matches', 'install_fastener', 'scaled_recipe', '_material', '_resolve'):
            fn.decorator_list = []
            exec(compile(ast.Module([fn], type_ignores=[]), filename, 'exec'), scope)
from copy import deepcopy
scope['deepcopy'] = deepcopy


class FasteningTests(unittest.TestCase):
    def setUp(self):
        self.rules = []
        for record in ElementTree.parse(ROOT / 'data/rm_fastening_rule_data.xml').findall(".//record[@model='rm.fastening.rule']"):
            fields = {f.get('name'): f.text for f in record}
            self.rules.append((record.get('id'), fields['kind'], int(fields['min_rows']),
                               int(fields['max_rows']), float(fields['length_cm'])))
        self.env = Obj(ref=lambda key: Obj(category_id=key,
            _compute_quantity=lambda q, uom, **kw: q * uom.factor))
        self.velcro = Obj(id=45, active=True, is_storable=True, display_name='Velcro',
            uom_id=Obj(category_id='uom.product_uom_cm', factor=.01, rounding=.01, id=3))
        self.pin = Obj(id=32, active=True, is_storable=True, display_name='Pin',
            uom_id=Obj(category_id='uom.product_uom_unit', factor=1, rounding=1, id=1))

    def test_seed_limits(self):
        for n, key in zip((1, 2, 3, 4, 5, 20), ('075','075','150','150','400','400')):
            self.assertEqual([(i, length) for i, k, low, high, length in self.rules
                if k == 'velcro' and scope['matches'](n, low, high)], [('fastening_'+key, 12)])
            self.assertEqual([i for i,k,low,high,_ in self.rules if k == 'pin' and scope['matches'](n, low, high)],
                             ['fastening_pin'])

    def test_replacement_and_scaling(self):
        pin = scope['_material'](self, 'pin', self.pin, 12)[1]
        root = dict(product=1, qty=1, children=[dict(product=2, qty=3, children=[]), pin])
        self.assertEqual(scope['scaled_recipe'](root, 7)['children'][1]['qty'], 7)
        velcro = scope['_material'](self, 'velcro', self.velcro, 12)[1]
        scope['install_fastener'](root, [32], velcro)
        scaled = scope['scaled_recipe'](root, 7)
        self.assertEqual([c['product'] for c in scaled['children']], [2,45])
        self.assertAlmostEqual(scaled['children'][1]['qty'], .84)
        self.assertEqual(root['children'][1]['qty'], .12)

    def test_manual(self):
        self._material = lambda *args: scope['_material'](self, *args)
        source = Obj(rm_fastening_type='velcro', rm_fastening_override=True,
                     rm_fastening_product_id=self.velcro, rm_fastening_cm=17)
        self.assertAlmostEqual(scope['_resolve'](self, source, 4)[1]['qty'], .17)
        source.rm_fastening_type = False
        with self.assertRaises(ValueError):
            scope['_resolve'](self, source, 4)

    def test_invalid_material(self):
        for product, quantity in [(self.pin,12), (self.velcro,0), (self.velcro,-12),
                                  (self.velcro,float('nan')), (self.velcro,12.5)]:
            with self.assertRaises(ValueError):
                scope['_material'](self,'velcro',product,quantity)

    def test_ambiguous_bom(self):
        for count in (0,2):
            with self.assertRaises(ValueError):
                scope['install_fastener']({'children':[{'product':1}] * count},[1],{})
