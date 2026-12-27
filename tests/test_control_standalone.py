"""Scanner, workflow and report contracts without an Odoo registry."""
import ast
from pathlib import Path
import re
import unittest
from urllib.parse import urlsplit, parse_qs
from xml.etree import ElementTree as ET

ROOT = Path(__file__).resolve().parents[1]
source = ast.parse((ROOT / 'models/sale_order_control.py').read_text())
helpers = dict(re=re, urlsplit=urlsplit, parse_qs=parse_qs)
for f in ast.parse((ROOT / 'tools/order_control.py').read_text()).body:
    if isinstance(f, ast.FunctionDef):
        exec(compile(ast.Module(body=[f], type_ignores=[]), f.name, 'exec'), helpers)
stage = helpers['order_stage']
scan = helpers['scanned_id']


class TestOrderControl(unittest.TestCase):
    def test_scanner(self):
        self.assertEqual(scan('RM-6126'),6126)
        self.assertEqual(scan('https://shop.example/odoo/action-77?rm_scan=RM-6126'),6126)
        self.assertEqual(scan('rm-6126'),6126)

    def test_invalid(self):
        for value in ['RM-0','RM-1 extra','RM--5','RM-2147483648','S06028','https://[','https://shop/']:
            self.assertIsNone(scan(value))

    def test_only_racks(self):
        self.assertFalse(stage('sale',[]))
        self.assertEqual(stage('draft',['pending']),'quote')
        self.assertEqual(stage('sent',['pending']),'quote')
        self.assertEqual(stage('sale',['pending']),'confirmed')
        self.assertEqual(stage('sale',['production','pending']),'production')

    def test_mixed(self):
        self.assertEqual(stage('sale', ['partial']), 'partial')
        self.assertEqual(stage('sale', ['waiting_stock']), 'confirmed')
        self.assertEqual(stage('sale', ['waiting_stock', 'reserved']), 'partial')
        self.assertEqual(stage('sale',['production','ready']),'partial')
        self.assertEqual(stage('sale',['delivered','pending']),'partial')
        self.assertEqual(stage('sale',['ready','reserved','cancel']),'ready')
        self.assertEqual(stage('sale',['delivered','cancel']),'done')
        self.assertEqual(stage('sale',['cancel']),'cancel')
        self.assertEqual(stage('cancel',['production']),'cancel')

    def test_labels(self):
        for file, count in [('report/rack_order_templates.xml',2),('report/rm_production_list_templates.xml',1),('report/rm_labels_templates.xml',1)]:
            self.assertEqual(len(ET.parse(ROOT/file).findall(".//t[@t-call='ribbon_medal.rm_scan_block']")),count)
        options = [x.get('t-options') for x in ET.parse(ROOT/'report/rm_labels_templates.xml').iter() if x.get('t-options')]
        self.assertEqual({ast.literal_eval(o)['symbology'] for o in options},{'QR','Code128'})

    def test_read_only_lookup(self):
        for fn in ast.walk(source):
            if getattr(fn,'name','') in ('rm_control_list','rm_control_detail','_rm_card'):
                calls = {x.attr for x in ast.walk(fn) if isinstance(x,ast.Attribute)}
                self.assertFalse(calls & {'sudo','create','write','unlink','action_confirm','button_validate','_rm_force_complete'})
