"""Check rate file parsing, menu wiring and shortage approval limits offline."""
import ast
import csv
from io import StringIO
from math import isfinite
from pathlib import Path
from types import SimpleNamespace as NS
import unittest
from xml.etree import ElementTree as ET

ROOT = Path(__file__).resolve().parents[1]
scope = dict(csv=csv, StringIO=StringIO, isfinite=isfinite,
             float_compare=lambda a,b,precision_rounding: round((a-b)/precision_rounding))
for name in ('models/rm_point_rates.py','wizard/rm_rate_file.py','models/rm_order_workflow.py'):
    for node in ast.parse((ROOT/name).read_text()).body:
        if isinstance(node,ast.Assign) and getattr(node.targets[0],'id',None) in ('RATE_FIELDS','HEADERS'):
            scope[node.targets[0].id] = ast.literal_eval(node.value)
        if isinstance(node,ast.FunctionDef) and node.name in ('approved_shortage','parse_rates'):
            exec(compile(ast.Module([node],type_ignores=[]),name,'exec'),scope)
parse=scope['parse_rates']
approve=scope['approved_shortage']
HEADER=','.join(scope['HEADERS'])+'\n'
ID='ribbon_medal.ribbon_medal_prb_ppm'


class Release68(unittest.TestCase):
    def test_all_awards_matched_and_rates_valid(self):
        rows=parse((ROOT/'data/point_rates.csv').read_bytes())
        with open(ROOT/'data/rm.prb.csv',encoding='utf-8-sig') as f:
            self.assertEqual(set(rows), {'ribbon_medal.'+r['id'] for r in csv.DictReader(f)})
        for key, values in rows.items():
            with self.subTest(award=key):
                self.assertEqual(set(values), set(scope['RATE_FIELDS']))
                for kind in ('tunic', 'mini'):
                    self.assertLessEqual(values['rm_'+kind+'_deduction'], values['rm_'+kind+'_rate'])

    def test_zero_and_partial_file(self):
        text=HEADER+ID+',PPM,0,600.25,,550,\n'
        for sep in (',',';'):
            self.assertEqual(parse(text.replace(',',sep).encode('utf-8-sig'))[ID],
                {'rm_ribbon_rate':0,'rm_tunic_rate':600.25,'rm_tunic_deduction':550})

    def test_bad_rows(self):
        for amount in ('-1','nan','inf','free'):
            with self.assertRaises(ValueError):
                parse((HEADER+ID+',PPM,'+amount+',,,,').encode())
        row=ID+',PPM,15,,,,\n'
        for text in (HEADER+row+row,HEADER+'bad,PPM,15,,,,',HEADER+ID+',PPM','bad headings'):
            with self.assertRaises(ValueError):
                parse(text.encode())

    def test_approval_bound_to_move_and_product(self):
        move=NS(id=1,product_id=NS(id=2),raw_material_production_id=NS(id=3),
                product_uom=NS(id=4,rounding=.01),location_id=NS(id=5),product_uom_qty=6,quantity=2)
        item=dict(product=2,mo=3,unit=4,location=5,missing=4)
        self.assertFalse(approve(move,None))
        self.assertTrue(approve(move,{'1':item}))
        for key in item:
            bad=dict(item)
            bad[key]=0
            self.assertFalse(approve(move,{'1':bad}))
        move.quantity=4
        self.assertTrue(approve(move,{'1':item}))
        move.quantity=1
        self.assertFalse(approve(move,{'1':item}))

    def test_menu_and_dialog(self):
        menu=ET.parse(ROOT/'views/rm_order_workflow_views.xml').find(".//menuitem[@id='menu_rm_operations_root']")
        self.assertEqual(menu.get('parent'),'menu_ribbon_medal_root')
        form=ET.parse(ROOT/'views/rm_control.xml').find(".//record[@id='view_rm_control_shortage']//form")
        self.assertTrue(form.findall(".//button[@name='action_retry']"))
        buttons=form.findall(".//button[@name='action_force']")
        self.assertEqual(len(buttons),2)
        self.assertTrue(all(button.get('confirm') for button in buttons))
