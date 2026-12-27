"""Exercise the actual recipe lookup without a database."""
import ast
import hashlib
import json
import unittest
from copy import deepcopy
from pathlib import Path
from types import SimpleNamespace as NS
from unittest.mock import MagicMock

ROOT = Path(__file__).resolve().parents[1]

def load_function(file, name):
    tree = ast.parse((ROOT / 'models' / file).read_text())
    node = next(n for n in ast.walk(tree) if isinstance(n, ast.FunctionDef) and n.name == name)
    exec(compile(ast.Module([node], type_ignores=[]), file, 'exec'), globals())

load_function('../tools/fastening.py', 'install_fastener')
load_function('sale_order_line_workflow.py', '_rm_design')


class StockLookup(unittest.TestCase):
    def lookup(self, material_id, match, fitted=False):
        line = MagicMock()
        line.rack_type = 'ribbon'
        line.product_id.id = 7
        line.product_id.rm_fitted_base_id = False
        line.company_id.id = 2
        line.rm_fastening_type = 'pin' if material_id == 4 else 'velcro'
        line.rm_pin_id = line.rm_fastening_override = False
        line.rm_backing_id.__or__.return_value = []
        line._rm_bom_tree.return_value = {'product': 7, 'name': 'Rack', 'children': [{'product': 4, 'children': []}]}
        env = {name: MagicMock() for name in ('rm.rack.product', 'rm.fastening.rule', 'rm.set.template',
                                              'product.template', 'product.product')}
        line.env.__getitem__.side_effect = env.__getitem__
        env['rm.fastening.rule']._resolve.return_value = ('material', {'product': material_id, 'children': []})
        rules = env['rm.set.template'].search.return_value.component_rule_ids
        rules.filtered.return_value.mapped.return_value.ids = [4]
        rack = env['rm.rack.product'].search.return_value
        rack._rm_fitted_variant.return_value = NS(id=fitted, display_name='Fitted')
        templates = env['product.template']
        templates.search.return_value = NS(product_variant_id=NS(id=23), display_name='Custom') if match else False
        env['product.product'].browse.side_effect = lambda pid: pid
        result = _rm_design(line, preview=True)
        templates.create.assert_not_called()
        line.env.cr.execute.assert_not_called()
        self.assertFalse(line._rm_add_missing_attachments.call_args.kwargs['repair_variant'])
        templates.search.assert_not_called()
        return result

    def test_pin_uses_catalogue(self):
        self.assertEqual(self.lookup(4, False), 7)

    def test_velcro_uses_configuration(self):
        self.assertEqual(self.lookup(5, True, 23), 23)

    def test_missing_velcro_never_uses_pin_stock(self):
        self.assertFalse(self.lookup(5, False))

    def test_only_shared_template_variant_is_selected(self):
        self.assertEqual(self.lookup(5, False, 36), 36)
        self.assertEqual(self.lookup(5, True, 36), 36)
