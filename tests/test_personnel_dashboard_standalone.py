"""Dashboard tests that run without an Odoo database."""
from types import SimpleNamespace as NS
from unittest import TestCase
from unittest.mock import Mock
from xml.etree import ElementTree as ET

from test_tuning_standalone import ROOT, method

MODEL = 'models/res_partner_dashboard.py'


class ProfileOffline(TestCase):
    def test_personnel_action_scope(self):
        doc = ET.parse(ROOT / 'views/res_partner_dashboard_views.xml')
        links = doc.findall(".//record[@model='ir.actions.act_window.view']")
        self.assertEqual(len(links), 3)
        for rec in links:
            self.assertEqual(rec.find("field[@name='act_window_id']").get('ref'), 'action_res_person')
        self.assertEqual(links[-1].find("field[@name='view_id']").get('ref'), 'view_rm_profile')
        self.assertEqual(len(doc.findall('.//notebook')), 1)
        self.assertEqual(len(doc.findall('.//notebook/page')), 9)
        self.assertEqual(doc.find('.//notebook/page').get('name'), 'rack_display')
        self.assertIsNotNone(doc.find(".//field[@name='rm_review_ids']/..[@groups='ribbon_medal.group_rm_sales']"))

    def test_estimates_are_the_first_tab_and_warehouse_stays_in_header(self):
        form = ET.parse(ROOT / 'views/res_partner_dashboard_views.xml')
        first = form.find('.//notebook/page')
        self.assertEqual(first.get('string'), 'Rack estimates')
        self.assertIsNotNone(first.find("field[@widget='rm_person_profile']"))
        header = form.find(".//sheet/field[@widget='rm_person_profile']")
        self.assertIn("'header': True", header.get('options'))
        widget = ET.parse(ROOT / 'static/src/components/rm_person_profile/profile.xml')
        self.assertIsNotNone(widget.find(".//t[@t-if='props.header']//div[@class='rmp_warehouse']"))
        self.assertFalse(any((node.text or '').strip() == 'Rack estimates' for node in widget.iter()))
        body = widget.find(".//t[@t-if='!props.header && d']")
        self.assertEqual(body[0].get('class'), 'rmp_cards')
        self.assertIsNotNone(body.find(".//button[@class='rmp_compare']"))
        self.assertIsNotNone(body.find(".//button[@class='rmp_art']"))

    def test_personal_details_and_notes_reuse_existing_fields(self):
        doc = ET.parse(ROOT / 'views/res_partner_dashboard_views.xml')
        overview = doc.find(".//page[@name='overview']")
        details = overview.find(".//group[@string='Personal details']")
        self.assertEqual(details.find("field[@name='name_eng']").get('string'), 'Nameplate (English)')
        self.assertEqual(details.find("field[@name='name_bng']").get('string'), 'Nameplate (Bengali)')
        for name in ('rm_cap_size', 'rm_belt_size'):
            self.assertEqual(details.find(f"field[@name='{name}']").get('groups'), 'ribbon_medal.group_rm_sales')
            self.assertEqual(len(overview.findall(f".//field[@name='{name}']")), 1)
        for name in ('birth_date', 'rm_blood_group', 'phone', 'email'):
            self.assertIsNotNone(details.find(f"field[@name='{name}']"))
        notes = doc.find(".//page[@name='notes']")
        for name in ('rm_note', 'comment'):
            self.assertIsNotNone(overview.find(f".//field[@name='{name}']"))
            self.assertIsNotNone(notes.find(f".//field[@name='{name}']"))

    def test_combined_draft_only(self):
        quote = method(MODEL, 'action_rm_profile_quote')
        sale = Mock()
        sale._get_rack_kind_config.return_value = {'ribbon': {}, 'meskit_medal': {}, 'tunic_medal': {}}
        sale.create.return_value.id = 12
        lines = Mock()
        p = NS(id=8, env={'sale.order.line': lines, 'sale.order': sale},
               _rm_profile_check=Mock(), _resolve_rack_variant=lambda k: NS(id=9))
        for kinds in [[], ['ribbon', 'ribbon'], ['unknown'], 'ribbon']:
            with self.assertRaises(ValueError):
                quote(p, kinds)
        sale.create.assert_not_called()
        action = quote(p, ['ribbon', 'meskit_medal'])
        p._rm_profile_check.assert_called_with(sales=True)
        sale.create.assert_called_once_with({'person_id': 8, 'partner_id': 8})
        sale.create.return_value.action_confirm.assert_not_called()
        self.assertEqual(action['res_id'], 12)
        self.assertEqual(lines.create.call_count, 2)
        self.assertEqual(lines.create.return_value._apply_rack_person.call_count, 2)
        self.assertEqual([c.args[0]['rm_fastening_type'] for c in lines.create.call_args_list], ['pin', False])

    def test_no_sales_access(self):
        check = method(MODEL, '_rm_profile_check')
        check.__globals__.update(SALES='sales', AccessError=PermissionError)
        p = NS(ensure_one=Mock(), check_access=Mock(), is_person=True, company_id=False,
               env=NS(company=3, user=NS(has_group=lambda g: False)))
        check(p)
        with self.assertRaises(PermissionError):
            check(p, sales=True)
        p.company_id = 4
        with self.assertRaises(ValueError):
            check(p)

    def test_order_metrics(self):
        action = method(MODEL, 'action_rm_profile_history')
        p = NS(id=9, _rm_profile_check=Mock(), env=NS(company=NS(id=1)),
               _rm_profile_orders=lambda confirmed: [1] if confirmed else [1, 2])
        self.assertEqual(action(p, 'confirmed')['domain'], [('id', 'in', [1])])
        self.assertEqual(action(p)['domain'], [('id', 'in', [1, 2])])
        for status in ('pending', 'delivered'):
            domain = action(p, status)['domain']
            self.assertIn(('company_id', '=', 1), domain)
            self.assertIn(('sale_line_id.person_id', '=', 9), domain[-1][2])
            self.assertEqual(('state', '=', 'done') in domain, status == 'delivered')

    def test_preview_does_not_create_products(self):
        card = method(MODEL, '_rm_profile_card')
        card.__globals__.update(format_amount=lambda *a: '0.00')
        class EmptyAwards(list):
            ids = []
        rack, part = Mock(), Mock()
        class Env(dict):
            company = NS(currency_id=1)
        p = NS(env=Env({'rm.medal.part': part, 'rm.medal.rack': rack}),
               _get_medal_rack_awards=lambda *args, **kw: EmptyAwards(), _rack_price=lambda k: 0)
        result = card(p, 'meskit_medal', 'Meskit', False, False, True, {})
        self.assertEqual(result['points'], 0)
        rack.create.assert_not_called()
        part.create.assert_not_called()
