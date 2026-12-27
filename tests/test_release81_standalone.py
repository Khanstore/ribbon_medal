import ast
import csv
from datetime import date, timedelta
from pathlib import Path
import runpy
from types import SimpleNamespace as Obj
import unittest
from xml.etree import ElementTree as ET

ROOT = Path(__file__).resolve().parents[1]
plan = runpy.run_path(str(ROOT / 'wizard/planning.py'))


def records(name):
    return ET.parse(ROOT / 'data' / name).findall('.//record')


class Release81(unittest.TestCase):
    def test_police_directory(self):
        units = records('force_unit_data.xml')
        ranks = {r.get('id') for r in records('ribbon_medal_ranks.xml')}
        seen = set()
        self.assertEqual(len(units), 749)
        for r in units:
            self.assertEqual(r.get('model'), 'rm.unit')
            self.assertNotIn(r.get('id'), seen)
            self.assertTrue(r.findtext("field[@name='name']").strip())
            refs = {f.get('name'):f.get('ref').split('.')[-1] for f in r.findall('field[@ref]')}
            self.assertEqual(refs['force_id'], 'force_police')
            if 'parent_id' in refs:
                self.assertIn(refs['parent_id'], seen)
            if 'chief_id' in refs:
                self.assertIn(refs['chief_id'], ranks)
            seen.add(r.get('id'))
        self.assertIn('unit_police_phq', seen)

    def test_data_order(self):
        data = ast.literal_eval((ROOT/'__manifest__.py').read_text())['data']
        self.assertEqual(data.count('data/force_unit_data.xml'), 1)
        for dep in ['rm.forces.csv','ribbon_medal_ranks.xml']:
            self.assertLess(data.index('data/'+dep),data.index('data/force_unit_data.xml'))
        self.assertEqual(len(records('rm_bcs_batch_data.xml')),41)

    def test_domains(self):
        view = ET.parse(ROOT/'views/res_partner_views.xml')
        with (ROOT/'data/rm.prb.csv').open() as f:
            refs = {r['rule_category_id/id'] for r in csv.DictReader(f)}
        for field,key in [('personal_award_ledger_ids','award'),('mission_ledger_ids','missions')]:
            self.assertIn('rule_category_'+key, refs)
            nodes = view.findall(".//field[@name='%s']/list/field[@name='prb_id'][@domain]" % field)
            self.assertEqual(len(nodes),3)
            for node in nodes:
                self.assertEqual(ast.literal_eval(node.get('domain')), [('rule_category_id.name','=',key)])

    def test_adhesive(self):
        found = set()
        for filename in ['rm_set_template_data.xml','rm_medal_set_data.xml']:
            for r in records(filename):
                if r.get('id') == 'product_set_gum':
                    self.assertEqual(r.find("field[@name='uom_po_id']").get('ref'),'uom.product_uom_gram')
                elif r.find("field[@ref='product_set_gum']") is None:
                    continue
                self.assertEqual(r.find("field[@name='uom_id']").get('ref'),'uom.product_uom_gram')
                found.add(r.get('id'))
        self.assertEqual(found,{'product_set_gum','template_component_gum','template_component_medal_gum'})

    def test_workdays(self):
        for code,closed in [('daily',()),('fri',(4,)),('fri_sat',(4,5)),('sun',(6,))]:
            for shift in range(7):
                start = date(2026,12,20)+timedelta(days=shift)
                days = [start+timedelta(days=i) for i in range(60) if (start.weekday()+i)%7 not in closed]
                for i,day in enumerate(days):
                    self.assertEqual(plan['work_date'](start,i,code),day)

    def test_margin_with_labour(self):
        node = next(n for n in ast.walk(ast.parse((ROOT/'wizard/rm_insights.py').read_text()))
                    if isinstance(n,ast.FunctionDef) and n.name=='_margin')
        ns = dict(plan,UserError=ValueError,Counter=__import__('collections').Counter)
        exec(compile(ast.Module(body=[node],type_ignores=[]),'margin','exec'),ns)
        products = Obj(browse=lambda ids:Obj(exists=lambda:[Obj(id=2,standard_price=4)]))
        report = Obj(labour=5,env={'product.product':Obj(with_company=lambda c:products)})
        line = Obj(product_uom_qty=3, price_subtotal=60, rack_type='ribbon',
                   rm_snapshot={'tree':{'children':[{'product':2,'qty':2}]}},
                   currency_id=Obj(_convert=lambda amount,*args:amount),
                   order_id=Obj(name='QA',date_order=Obj(date=date.today)))
        company = Obj(currency_id=Obj(name='BDT'))
        self.assertIn('margin 21.00',ns['_margin'](report,[line],company)[1][0])
        report.labour=-1
        with self.assertRaises(ValueError):
            ns['_margin'](report,[line],company)

    def test_unit_upgrade_mapping_and_gram_math(self):
        src = ast.parse((ROOT/'migrations/18.0.2.7.81/post-migrate.py').read_text())
        src.body = [n for n in src.body if not isinstance(n,ast.ImportFrom)]
        ns = {}
        exec(compile(src,'migration','exec'), ns)
        units = {r.get('id'):r for r in records('force_unit_data.xml')}
        self.assertEqual(len({k for k,*rest in ns['_UNIT_EDITS']}),8)
        for key,field,old,value in ns['_UNIT_EDITS']:
            f = units[key].find("field[@name='%s']" % field)
            self.assertEqual(f.get('ref',f.text),value)
        gram = Obj(category_id=1)
        kg = Obj(category_id=1,_compute_quantity=lambda qty,to,round:qty*1000)
        self.assertEqual(ns['_quantity'](0.25,kg,gram),250)
        self.assertEqual(ns['_quantity'](5,Obj(category_id=2),gram),5)
