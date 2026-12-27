"""Test model decisions without starting Odoo or contacting WhatsApp."""
import ast
import re
import unicodedata
import unittest
from pathlib import Path
from types import SimpleNamespace as Obj
from urllib.parse import quote, unquote

ROOT = Path(__file__).resolve().parents[1]


def functions():
    env = dict(re=re, unicodedata=unicodedata, quote=quote, UserError=ValueError,
               ValidationError=ValueError, _=str, COLORS=[''] + ['#efefef'] * 10)
    for path in ('tools/bulk_order.py', 'models/res_partner_bulk.py',
                 'wizard/rm_review_share.py', 'models/rm_review_settings.py'):
        for fn in ast.walk(ast.parse((ROOT / path).read_text())):
            if isinstance(fn, ast.FunctionDef) and fn.name in (
                '_identifier', '_mobile_key', '_search_phone_mobile', 'digits',
                'action_open_whatsapp', '_check_palette', 'default_palette',
            ):
                fn.decorator_list = []
                exec(ast.unparse(fn), env)
    return Obj(**env)


class ReviewTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.fn = functions()

    def test_format(self):
        for value in ('০১৭১১১১১১১১', '+880 1711-111111', '8801711111111', '01711111111'):
            self.assertEqual(self.fn._search_phone_mobile(None, 'ilike', value),
                             ['|', ('rm_bulk_phone_key', '=', '+8801711111111'),
                              ('rm_bulk_mobile_key', '=', '+8801711111111')])
        self.assertEqual(self.fn._search_phone_mobile(None, 'ilike', '111'),
                         ['|', ('phone', 'ilike', '111'), ('mobile', 'ilike', '111')])

    def test_colors(self):
        palette = self.fn.default_palette()
        self.fn._check_palette([Obj(palette=palette)])
        for invalid in ('#000;background:red', '#fff', '#20273a'):
            palette['2'][0] = invalid
            with self.assertRaises(ValueError):
                self.fn._check_palette([Obj(palette=palette)])

    def test_share(self):
        recipient = Obj(company_id=1, check_access=lambda mode: None, kind='staff', phone='01711111111')
        review = Obj(comment='নোট & ? #')
        partner = Obj(phone=False, mobile='+880 1711-111111', _rm_shareable_review=lambda: review)
        w = Obj(ensure_one=lambda: None, check_access=lambda mode: None, env=Obj(company=1),
                recipient_id=recipient, company_id=1, review_id=review, partner_id=partner,
                message=review.comment)
        with self.assertRaises(ValueError):
            self.fn.action_open_whatsapp(w)
        recipient.phone = '01811111111'
        url = self.fn.action_open_whatsapp(w)['url']
        self.assertEqual(unquote(url), 'https://wa.me/8801811111111?text=' + review.comment)
        recipient.kind = 'group'
        self.assertTrue(self.fn.action_open_whatsapp(w)['url'].startswith('https://wa.me/?text='))
        recipient.company_id = 2
        with self.assertRaises(ValueError):
            self.fn.action_open_whatsapp(w)
        recipient.company_id = 1
        review.comment = 'changed'
        with self.assertRaises(ValueError):
            self.fn.action_open_whatsapp(w)

    def test_fastening_priority(self):
        from collections import defaultdict
        from fractions import Fraction
        from statistics import median

        scope = dict(defaultdict=defaultdict, Fraction=Fraction, median=median)
        for file in ('tools/rm_preference.py', 'models/res_partner_feedback.py'):
            for fn in ast.walk(ast.parse((ROOT / file).read_text())):
                if isinstance(fn, ast.FunctionDef) and fn.name in ('preference', '_rm_pattern'):
                    exec(ast.unparse(fn), scope)
        orders = []
        company = Obj(id=1, rm_default_fastener='pin')
        lines = Obj(search=lambda domain: Obj(sorted=lambda *args, **kwargs: orders))
        person = Obj(ensure_one=lambda: None, env={'sale.order.line': lines}, _origin=Obj(id=45),
                     rm_pin_preference=False, rm_access_pins=2, rm_access_velcro=2,
                     with_company=lambda company: person)

        def suggestion():
            return scope['_rm_pattern'](person, company)[0]

        self.assertEqual(suggestion(), (1, 0))
        person.rm_access_velcro = 4
        self.assertEqual(suggestion(), (0, 1))
        orders.append(Obj(order_id=Obj(id=1), rm_fastening_type='pin', product_uom_qty=1))
        self.assertEqual(suggestion(), (1, 0))
        person.rm_pin_preference = 'velcro'
        self.assertEqual(suggestion(), (0, 1))
