"""Run the actual sales and bulk pricing functions against isolated, product-free data."""
import ast
from collections import Counter
from math import isfinite
from pathlib import Path
from types import SimpleNamespace as NS
import unittest
from xml.etree import ElementTree as ET

ROOT = Path(__file__).resolve().parents[1]
scope = dict(Counter=Counter, fields=NS(Date=NS(to_date=lambda d:d)), isfinite=isfinite,
             UserError=ValueError, ValidationError=ValueError, _=lambda t:t)
for filename in ['../tools/point_rates','rm_prb_rates','../wizard/rm_point_rate_wizard','rm_prb','res_partner','sale_order_line_workflow','../tools/bulk_order']:
    tree = ast.parse((ROOT/'models'/(filename+'.py')).read_text())
    for fn in ast.walk(tree):
        if isinstance(fn,ast.Assign) and getattr(fn.targets[0],'id','') == 'RATE_FIELDS':
            scope['RATE_FIELDS'] = ast.literal_eval(fn.value)
        if isinstance(fn,ast.FunctionDef) and fn.name in {
            'eligible_values','_rate_flags','_rm_rate_enabled','_eligible_index','_compute_allowed_rates',
            'seed_rates','_rack_component_price','_rm_deposit_rate','_custom_row_price','_medal_rack_price',
            '_rm_price_values','_check_point_rates','_rack_point_price','_manual_rate','_rack_attachments'}:
            fn.decorator_list=[]
            exec(compile(ast.Module([fn],type_ignores=[]),filename,'exec'),scope)


class Award:
    def __init__(self,key):
        self.id=key
        self.name=str(key)
        self.rm_ribbon_enabled=self.rm_medal_enabled=True
        self.is_ribbon=self.is_medal=True
        self.ribbon_id=self.medal_id=False
    def ensure_one(self): pass
    def __getitem__(self,key): return getattr(self,key)
    def write(self,vals): self.__dict__.update(vals)
    _rm_rate_enabled=scope['_rm_rate_enabled']
    _rate_flags=scope['_rate_flags']
    _rack_component_price=scope['_rack_component_price']
    _rm_deposit_rate=scope['_rm_deposit_rate']


class PriceTests(unittest.TestCase):
    def setUp(self):
        self.a,self.b=Award(1),Award(2)
        self.awards={1:self.a,2:self.b}
        # Explicit asymmetric fixture to exercise distinct tunic/mini prices.
        self.a.write(dict(zip(scope['RATE_FIELDS'], (15,150,125,100,75))))
        self.b.write(dict(zip(scope['RATE_FIELDS'], (30,600,550,550,450))))
        self.company=NS(currency_id=NS(_convert=lambda amount,*a,**kw: amount))
        self.env={'rm.prb':NS(with_company=lambda c:NS(browse=lambda ids:[self.awards[k] for k in ids])),
                  'product.template':NS(browse=lambda k:Award(k))}
        self.env['rm.prb'].browse=lambda ids:[self.awards[k] for k in ids]
        self.person=NS(with_company=lambda c:self.person, _rack_price=lambda k:
            sum(a._rack_component_price(k) for a in self.awards.values()))
        self.options=NS(mapped=lambda k:[])

    def unit(self,kind,qty=1,deposits=None):
        return scope['_rm_price_values'](self,self.person,kind,qty,deposits or {},self.company,None,None,self.options)

    def test_two_awards(self):
        self.assertEqual(self.unit('ribbon'),45)
        self.assertEqual(self.unit('tunic_medal'),750)
        self.assertEqual(self.unit('meskit_medal'),675)
        self.assertEqual(self.unit('tunic_medal',1,{1:1,2:1}),100)
        self.assertEqual(self.unit('meskit_medal',1,{1:1,2:1}),150)

    def test_deposits_are_totals(self):
        self.assertEqual(self.unit('tunic_medal',2,{'2':1})*2,950)
        self.assertEqual(self.unit('meskit_medal',3,{1:2,2:1})*3,1425)

    def test_repeated_award_and_device(self):
        self.a.attachment_id=NS(rm_device_rate=11)
        rows=[NS(award_id=self.a,attachment_id=NS(rm_device_rate=19)),NS(award_id=self.a,attachment_id=False)]
        person=NS(ensure_one=lambda:None,_rm_medal_source_rows=lambda size:rows,
                  _custom_row_price=lambda r,k:scope['_custom_row_price'](None,r,k))
        self.assertEqual(scope['_medal_rack_price'](person,'l',None,{1:1}),230)

    def test_bulk_modes(self):
        bulk={'tunic_medal_rate_mode':'average','tunic_medal_average_rate':200,
              'tunic_medal_attachment_average_rate':8}
        line=NS(rm_bulk_line_id=NS(bulk_id=bulk),rack_type='tunic_medal',product_uom_qty=2,
                currency_id=None, company_id=self.company, order_id=NS(date_order=None),env=self.env,
                _bulk_design_key=lambda:('tunic_medal',1),rm_bulk_attachment_plan={
                'design':['tunic_medal',1],'awards':[1,2],'items':[[1,5,1],[2,False,1]]})
        calc=scope['_rack_point_price']
        self.assertEqual(calc(line,[1,2],{},True,{1:1,2:1}),258)
        bulk['tunic_medal_rate_mode']='individual'
        rates={('tunic_medal',key,i):NS(individual_rate=v,individual_rate_set=True)
               for key,i,v in [('award',1,160),('award',2,700),('attachment',5,10)]}
        self.assertEqual(calc(line,[1,2],rates,True,{1:2}),770)

    def test_inactive_prices_and_reactivation(self):
        self.a.rm_medal_enabled=False
        for kind in ('tunic_medal','meskit_medal'):
            self.assertEqual(self.a._rack_component_price(kind),0)
            self.assertEqual(self.a._rm_deposit_rate(kind),0)
            self.assertEqual(scope['_custom_row_price'](None,NS(award_id=self.a),kind),0)
        self.assertEqual(self.unit('tunic_medal',1,{1:1}),600)
        self.assertEqual(self.unit('ribbon'),45)
        self.a.rm_medal_enabled=True
        self.a.rm_ribbon_enabled=False
        self.assertEqual(self.unit('ribbon'),30)
        self.assertEqual(self.unit('tunic_medal',1,{1:1}),650)
        self.assertEqual(self.unit('meskit_medal',1,{1:1}),600)

    def test_linked_decoration_and_local_flags(self):
        self.assertEqual(self.a._rate_flags({}),(True,True))
        self.a.medal_id=NS(sudo=lambda:{'is_medal':False})
        self.assertEqual(self.a._rate_flags({}),(True,False))
        self.assertEqual(self.a._rate_flags({'is_ribbon':False}),(False,False))
        self.a.medal_id=NS(sudo=lambda:{'is_medal':True})
        self.assertEqual(self.a._rate_flags({'is_medal':False}),(True,False))
        self.assertEqual(self.a._rate_flags({}),(True,True))

    def test_import_and_mixed_targets(self):
        incoming=dict.fromkeys(scope['RATE_FIELDS'],0)
        incoming['name']='Edited'
        filter_rates=scope['eligible_values']
        self.assertEqual(filter_rates(incoming,True,False),{'rm_ribbon_rate':0,'name':'Edited'})
        self.assertEqual(filter_rates(incoming,False,False),{'name':'Edited'})
        self.assertEqual(len(filter_rates(incoming,False,True)),5)
        self.assertEqual(filter_rates(incoming,True,True),incoming)
        self.a.rm_medal_enabled=self.b.rm_ribbon_enabled=False
        wizard=NS(award_ids=[self.a,self.b],source_id=False)
        scope['_compute_allowed_rates']([wizard])
        self.assertTrue(wizard.rm_ribbon_enabled and wizard.rm_medal_enabled)
        wizard.source_id=self.a
        scope['_compute_allowed_rates']([wizard])
        self.assertTrue(wizard.rm_ribbon_enabled)
        self.assertFalse(wizard.rm_medal_enabled)

    def test_bulk_index_filters_only_inactive_occurrences(self):
        self.a.rm_medal_enabled=False
        index={('ribbon',9):[1,2],('tunic_medal',4):[1,2,2]}
        self.assertEqual(scope['_eligible_index'](self.env,index),
                         {('ribbon',9):[1,2],('tunic_medal',4):[2,2]})
        with self.assertRaisesRegex(ValueError,'Refresh from Acquisitions'):
            scope['_eligible_index'](self.env,index,True)

    def test_active_rate_controls(self):
        rates=ET.parse(ROOT/'views/rm_prb_rates_views.xml')
        form=ET.parse(ROOT/'views/rm_prb_views.xml')
        table=rates.find('.//list')
        wizard=ET.parse(ROOT/'wizard/rm_point_rate_wizard_views.xml').find(".//record[@id='view_rm_rate_wizard']//form")
        for name in scope['RATE_FIELDS']:
            flag='rm_ribbon_enabled' if name=='rm_ribbon_rate' else 'rm_medal_enabled'
            path=f".//field[@name='{name}']"
            for view in [form,wizard]:
                self.assertEqual(view.find(path).get('invisible'),'not '+flag)
            self.assertEqual(table.find(path).get('readonly'),'not '+flag)
            self.assertEqual(table.find(path).get('decoration-muted'),'not '+flag)
        warnings=table.get('decoration-warning')
        for flag in ('rm_ribbon_enabled','rm_medal_enabled'):
            self.assertIn(flag,warnings)

    def test_validation(self):
        self.a.rm_ribbon_rate=0
        scope['_check_point_rates']([self.a])
        for value in (-1,151,float('inf'),float('nan')):
            self.a.rm_tunic_deduction=value
            with self.assertRaises(ValueError):
                scope['_check_point_rates']([self.a])
