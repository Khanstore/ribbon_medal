"""Pure helper regression tests plus source contracts for the Odoo integration."""
import ast
from datetime import datetime
from hashlib import sha256
from pathlib import Path
from unittest import TestCase
from xml.etree import ElementTree as ET

ROOT = Path(__file__).resolve().parents[1]
ns = dict(datetime=datetime, sha256=sha256)
for file in ('tools/production_list.py', 'tools/production_pool.py'):
    for node in ast.parse((ROOT / file).read_text()).body:
        if isinstance(node, ast.FunctionDef):
            exec(compile(ast.Module(body=[node], type_ignores=[]), file, 'exec'), ns)


class TestProductionPool(TestCase):
    def test_confirmed_delivery_priority_and_partial(self):
        key = ns['priority_key']
        earliest = datetime(2027, 1, 1)
        later = datetime(2027, 1, 2)
        sequence = [(later, earliest, 1), (earliest, later, 2),
                    (earliest, earliest, 3), (None, earliest, 4)]
        self.assertEqual([row[2] for row in sorted(sequence, key=lambda x: key(*x))], [3,2,1,4])
        self.assertEqual(ns['allocate_run']([(3,4),(2,2),(1,3)],5), {3:4,2:1})
        self.assertEqual(ns['allocate_run']([(2,3)], 0), {})
        with self.assertRaises(ValueError):
            ns['allocate_run']([(2,3)],4)

    def test_only_exact_recipes_group(self):
        key = ns['group_key']
        raw = {'product':2, 'qty':2, 'uom':1,'children':[]}
        tree = {'product':1, 'qty':1, 'uom':1,'children':[raw]}
        base = key('ribbon','mixed','',tree)
        self.assertEqual(base, key('ribbon','mixed','',dict(tree, name='New label')))
        self.assertNotEqual(base, key('ribbon','manufacture','',tree))
        self.assertNotEqual(base, key('ribbon','mixed','special instructions',tree))
        self.assertNotEqual(base, key('ribbon','mixed','',tree, 42))
        self.assertNotEqual(base, key('ribbon','mixed','',dict(tree, children=[dict(raw,qty=3)])))

    def test_stock_and_open_run_quantity(self):
        plan = ns['plan_stock']
        self.assertEqual(plan(10,3,4,True),(3,4))
        self.assertEqual(plan(10,3,4,False),(7,0))
        self.assertEqual(plan(1,1,99,True),(0,0))
        self.assertEqual(plan(4,1,-1,True),(3,0))

    def test_finished_menu_and_package_label(self):
        actions = ET.parse(ROOT/'views/mrp_production_workflow_views.xml')
        self.assertIn("('rm_rack_stage', '=', 'finished')",
            actions.find(".//record[@id='action_rm_production_screen']/field[@name='domain']").text)
        self.assertIn("('rm_rack_stage', '=', 'support')",
            actions.find(".//record[@id='action_rm_component_production']/field[@name='domain']").text)
        labels = ET.parse(ROOT/'report/rm_labels_templates.xml')
        self.assertIsNotNone(labels.find(".//div[@t-foreach='o._rm_package_labels()']"))
        self.assertFalse(labels.findall(".//*[@t-foreach='range(int(l.product_uom_qty))']"))
