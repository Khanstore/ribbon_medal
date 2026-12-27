import ast,csv,importlib.util,unittest
from pathlib import Path
from xml.etree import ElementTree as ET

ROOT=Path(__file__).resolve().parents[1]
spec=importlib.util.spec_from_file_location('pref',ROOT/'tools/rm_preference.py')
pref=importlib.util.module_from_spec(spec)
spec.loader.exec_module(pref)

class TestRelease75(unittest.TestCase):
    def test_last_exception(self):
        self.assertEqual(pref.preference([(1,0)]+[(0,2)]*8),((0,1),(1,0),True))
    def test_mixed_last(self):
        self.assertEqual(pref.preference([(3,2),(0,1),(0,1)]),((0,1),(3,2),True))
    def test_split(self):
        for n in range(1,50):
            for pair in ((3,2),(0,3),(1,0),(1,9),(0,0)):
                p,v=pref.split(n,pair)
                self.assertEqual(p+v,n)
                self.assertGreaterEqual(min(p,v),0)
        self.assertEqual(pref.split(5,(3,2)),(3,2))
    def test_override(self):
        self.assertEqual(pref.preference([(0,1)]*20,'pin')[0],(1,0))
        self.assertEqual(pref.preference([],default='velcro')[0],(0,1))
    def test_rates_wired(self):
        data=ast.literal_eval((ROOT/'__manifest__.py').read_text())['data']
        self.assertGreater(data.index('data/rm_point_rate_data.xml'),data.index('data/rm.prb.csv'))
        fn=ET.parse(ROOT/'data/rm_point_rate_data.xml').find('function')
        self.assertEqual(fn.get('name'),'rm_load_missing_point_rates')
        with open(ROOT/'data/point_rates.csv',encoding='utf-8-sig') as f:
            keys=[r['External ID'] for r in csv.DictReader(f)]
        with open(ROOT/'data/rm.prb.csv') as f:
            self.assertEqual(set(keys),{'ribbon_medal.'+r['id'] for r in csv.DictReader(f)})
        self.assertEqual(len(keys),114)
        self.assertIn('ribbon_medal.ribbon_medal_prb_rab', keys)
    def test_picker(self):
        view=ET.parse(ROOT/'wizard/rm_sale_line_person_wizard_views.xml')
        self.assertFalse(view.findall(".//field[@name='search_term']"))
        for field in ('pin_qty','velcro_qty','person_id'):
            self.assertTrue(view.findall(".//field[@name='%s']"%field))
    def test_receipt_privacy(self):
        receipt=(ROOT/'report/rm_receipt_templates.xml').read_text()
        for field in ('rm_score','rm_review_ids','rm_latest_comment'):
            self.assertNotIn(field,receipt)
