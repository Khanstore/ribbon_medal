"""Exercise the duration compute and validate the markup on both personnel forms."""
import ast
from datetime import date
from pathlib import Path
from types import SimpleNamespace
import unittest
from xml.etree import ElementTree

from dateutil.relativedelta import relativedelta

ROOT = Path(__file__).resolve().parents[1]


class PersonnelOverviewTests(unittest.TestCase):
    def test_duration(self):
        tree = ast.parse((ROOT / 'models/res_partner.py').read_text())
        method = next(n for n in ast.walk(tree) if getattr(n, 'name', '') == '_compute_service_duration')
        method.decorator_list = []
        scope = dict(relativedelta=relativedelta,
                     fields=SimpleNamespace(Date=SimpleNamespace(today=lambda: date(2026, 12, 2))),
                     _=lambda text, *args, **kwargs: text % (kwargs or args))
        exec(compile(ast.Module([method], []), '<duration>', 'exec'), scope)
        for start, retirement, expected in [
            (False, False, False),
            (date(1996, 5, 21), date(2026, 12, 2), 'Retired at 30 years, 6 months on 02 Dec 2026'),
            (date(2006, 10, 1), False, '20 years, 2 months, 1 day'),
            (date(2020, 2, 29), date(2021, 2, 28), 'Retired at 1 year, 0 months on 28 Feb 2021'),
            (date(2023, 1, 31), date(2023, 3, 1), 'Retired at 0 years, 1 month on 01 Mar 2023'),
            (date(2026, 12, 1), date(2027, 1, 1), '0 years, 0 months, 1 day'),
        ]:
            with self.subTest(start=start, retirement=retirement):
                person = SimpleNamespace(service_confirmation_date=start, retirement_date=retirement)
                scope[method.name]([person])
                self.assertEqual(person.service_duration, expected)

    def test_both_personnel_forms(self):
        doc = ElementTree.parse(ROOT / 'views/res_partner_views.xml')
        for view_id in ('view_res_person_form', 'view_partner_form_rm_is_person'):
            view = doc.find(f".//record[@id='{view_id}']")
            section = view.find(".//section[@class='o_rm_personnel_overview']")
            self.assertIsNotNone(section.find(".//details[@invisible='service_confirmation_date']/field[@name='service_confirmation_date']"))
            self.assertEqual(len(section.findall('.//button')), 5)
            for name, label in [('personal_award_ledger_ids','Personal Awards'), ('mission_ledger_ids','Missions')]:
                page = view.find(f".//page[@string='{label}']")
                self.assertEqual(page.find('h4').text, label)
                self.assertIsNotNone(page.find(f"field[@name='{name}']/list[@delete='1']"))

