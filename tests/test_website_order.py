from uuid import uuid4

from odoo.exceptions import AccessError, UserError
from odoo.tests import TransactionCase, tagged


@tagged('post_install', '-at_install')
class WebsiteOrderConversion(TransactionCase):
    def make_request(self, kind='individual'):
        website = self.env['website'].search([('company_id', '=', self.env.company.id)], limit=1)
        partner = self.env['res.partner'].create({'name': 'Website Test Customer'})
        return self.env['rm.website.order'].create({
            'reference': 'WEB-TEST', 'submission_token': uuid4().hex,
            'website_id': website.id, 'company_id': website.company_id.id,
            'customer_name': 'Website Test Customer', 'phone': '01711234567',
            'person_name': 'মোঃ কামাল হোসেন', 'bp_number': '0012345678',
            'ribbon_qty': 2, 'tunic_qty': 1, 'meskit_qty': 0,
            'order_kind': kind, 'partner_id': partner.id,
        })

    def test_individual_converts_once(self):
        order = self.make_request()
        order.action_create_bulk_order()
        bulk = order.bulk_order_id
        self.assertEqual(len(bulk.line_ids), 1)
        self.assertEqual(bulk.line_ids.requested_qty, 2)
        self.assertEqual(bulk.line_ids.tunic_qty, 1)
        self.assertEqual(bulk.line_ids.source_bp, '0012345678')
        self.assertEqual(bulk.line_ids.source_name, 'Md. Kamal Hossain')
        order.action_create_bulk_order()
        self.assertEqual(order.bulk_order_id, bulk)
        self.assertFalse(bulk.sale_order_id)

    def test_unit_leaves_list_for_import(self):
        order = self.make_request('unit')
        order.action_create_bulk_order()
        self.assertFalse(order.bulk_order_id.line_ids)
        self.assertFalse(order.bulk_order_id.source_filename)

    def test_customer_required_and_public_access_denied(self):
        order = self.make_request()
        order.partner_id = False
        with self.assertRaises(UserError):
            order.action_create_bulk_order()
        with self.assertRaises(AccessError):
            order.with_user(self.env.ref('base.public_user')).read(['customer_name'])
