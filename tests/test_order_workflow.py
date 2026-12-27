from base64 import b64encode
from io import BytesIO

from lxml import html
from PIL import Image

from odoo import Command
from odoo.exceptions import AccessError, UserError
from odoo.tests import TransactionCase, tagged


@tagged('post_install', '-at_install')
class TestRackOrderWorkflow(TransactionCase):
    """Database-backed regression suite; run with an Odoo 18 test database."""

    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls.person = cls.env['res.partner'].create({
            'name': 'Rack regression person', 'is_person': True, 'id_number': 'RM-TEST-2729'})
        cls.warehouse = cls.env['stock.warehouse'].search([('company_id', '=', cls.env.company.id)], limit=1)
        cls.raw, cls.row, cls.finished = cls.env['product.product'].create([
            {'name': name, 'type': 'consu', 'is_storable': True, 'list_price': 100}
            for name in ('Regression ribbon', 'Regression row', 'Regression finished rack')])
        for product, component, qty in ((cls.row, cls.raw, 3), (cls.finished, cls.row, 1)):
            bom = cls.env['mrp.bom'].create({
                'product_tmpl_id': product.product_tmpl_id.id, 'product_id': product.id,
                'product_qty': 1, 'type': 'normal', 'bom_line_ids': [Command.create({
                    'product_id': component.id, 'product_qty': qty, 'product_uom_id': component.uom_id.id})]})
        cls.env['rm.rack.product'].create({'name': 'Regression rack', 'identity_key': 'regression-2729',
            'product_id': cls.finished.id, 'bom_id': bom.id})

    def make_order(self, quantity=2, mode='manufacture'):
        order = self.env['sale.order'].create({'partner_id': self.person.id, 'warehouse_id': self.warehouse.id})
        line = self.env['sale.order.line'].create({'order_id': order.id, 'product_id': self.finished.id,
            'person_id': self.person.id, 'rack_type': 'ribbon', 'product_uom_qty': quantity,
            'price_unit': 500, 'rm_supply_mode': mode})
        order.action_confirm()
        return order, line

    def handover(self, action):
        self.assertEqual(action['res_model'], 'rm.handover')
        wizard = self.env['rm.handover'].browse(action['res_id'])
        wizard.write({'kind':'rep','name':'Test representative','mobile':'01700000001'})
        wizard.action_deliver()
        self.assertEqual(wizard.picking_ids.rm_received_by, 'Test representative')

    def stock(self, product, qty):
        self.env['stock.quant']._update_available_quantity(product, self.warehouse.lot_stock_id, qty)

    def test_mixed_fastener_balance_both_directions(self):
        wizard = self.env['rm.sale.line.person.wizard'].new({
            'rack_type': 'ribbon', 'rack_quantity': 5, 'pin_qty': 3})
        wizard._pins()
        self.assertEqual((wizard.pin_qty, wizard.velcro_qty), (3, 2))
        wizard.velcro_qty = 4
        wizard._velcro()
        self.assertEqual((wizard.pin_qty, wizard.velcro_qty), (1, 4))

    def test_representative_requires_mobile_before_transfer(self):
        self.stock(self.finished, 2)
        order, line = self.make_order(mode='stock')
        picking = order.picking_ids
        wizard = self.env['rm.handover'].create({
            'kind': 'rep', 'name': 'QA recipient', 'mobile': False,
            'picking_ids': [Command.set(picking.ids)]})
        with self.assertRaisesRegex(UserError, 'representative mobile'):
            wizard.action_deliver()
        self.assertFalse(picking.rm_handover)
        self.assertEqual(line.qty_delivered, 0)

    def test_checkout_reuses_invoice_on_repeat_review(self):
        self.finished.invoice_policy = 'order'
        order, _line = self.make_order()
        if not self.env['account.journal'].search_count([
            ('company_id', '=', order.company_id.id), ('type', '=', 'sale')]):
            self.skipTest('Requires a configured sales journal')
        for attempt in range(2):
            review = order._rm_collect_payment()
            self.assertEqual(review['res_model'], 'rm.invoice.review')
            self.assertEqual(len(order.invoice_ids), 1)
            self.assertEqual(order.invoice_ids.state, 'draft')

    def test_gum_stock_purchase_and_recipes(self):
        gum = self.env.ref('ribbon_medal.product_set_gum')
        gram = self.env.ref('uom.product_uom_gram')
        self.assertEqual(gum.uom_id, gram)
        self.assertEqual(gum.uom_po_id, gram)
        for key in ('template_component_gum', 'template_component_medal_gum'):
            rule = self.env.ref('ribbon_medal.' + key)
            self.assertEqual(rule.default_product_id, gum)
            self.assertEqual(rule.uom_id, gram)

    def test_confirmation_freezes_and_creates_unreserved_waiting_delivery(self):
        order, line = self.make_order()
        self.assertTrue(line.rm_snapshot)
        self.assertEqual(line.price_unit, 500)
        self.assertFalse(line.rm_production_ids)
        self.assertTrue(order.picking_ids)
        self.assertEqual(sum(line.rm_move_ids.mapped('quantity')), 0)
        self.assertFalse(line.rm_started)

    def test_later_personnel_change_does_not_change_design(self):
        order, line = self.make_order()
        snapshot = dict(line.rm_snapshot)
        self.person.name = 'Changed later'
        self.assertEqual(line.rm_snapshot, snapshot)
        self.assertEqual(line.price_unit, 500)

    def test_frozen_price_cannot_be_edited(self):
        order, line = self.make_order()
        with self.assertRaises(UserError):
            line.write({'price_unit': 1})

    def test_client_cannot_clear_snapshot(self):
        order, line = self.make_order()
        with self.assertRaises(AccessError):
            line.write({'rm_snapshot': False})

    def test_revision_before_mo(self):
        order, line = self.make_order()
        line.action_rm_revise()
        line.price_unit = 600
        self.assertFalse(line.rm_snapshot)
        self.assertEqual(line.price_unit, 600)

    def test_extra_stock_is_not_customer_demand(self):
        self.stock(self.raw, 9)
        order, line = self.make_order(quantity=1)
        original = (order.amount_total, line.price_unit, line.product_uom_qty)
        wizard = self.env['rm.bulk.production.preview'].browse(line.action_rm_start_with_extra()['res_id'])
        wizard.extra_ids.quantity = 2
        self.assertTrue(wizard.can_start)
        wizard.action_start()
        root = line.rm_production_ids.filtered(lambda mo: mo.product_id == self.finished)
        child = line.rm_production_ids.filtered(lambda mo: mo.product_id == self.row)
        self.assertEqual(root.product_qty, 3)
        self.assertEqual(child.move_raw_ids.product_uom_qty, 9)
        self.assertEqual(line.rm_extra_produced_qty, 2)
        self.assertEqual(order.picking_ids.move_ids.product_uom_qty, 1)
        self.assertEqual((order.amount_total, line.price_unit, line.product_uom_qty), original)
        page = order._rm_production_page(line)['finished'][0]
        self.assertEqual((page['required'], page['make'], page['extra']), (1, 3, 2))
        (root | child)._rm_force_complete()
        order.picking_ids.action_assign()
        self.assertEqual(order.picking_ids.move_ids.quantity, 1)
        self.assertEqual(self.env['stock.quant']._get_available_quantity(
            self.finished, self.warehouse.lot_stock_id), 2)
        with self.assertRaises(UserError):
            wizard.action_start()

    def test_standalone_stock_has_no_sale_delivery(self):
        prb = self.env.ref('ribbon_medal.ribbon_medal_prb_jesthata_1')
        row = self.env['rm.rack.line'].get_or_create([prb.id])
        rack = self.env['rm.rack.product'].get_or_create([row.id])
        action = rack.action_manufacture_stock()
        wizard = self.env[action['res_model']].browse(action['res_id'])
        wizard.write({'warehouse_id': self.warehouse.id, 'quantity': 3, 'fastening': 'pin'})
        self.assertTrue(wizard.materials)
        before = self.env['sale.order'].search_count([])
        result = wizard.action_produce()
        model = self.env['mrp.production']
        orders = model.search(result['domain']) if 'domain' in result else model.browse(result['res_id'])
        root = orders.filtered(lambda mo: not mo.move_finished_ids.move_dest_ids)
        self.assertEqual(root.product_qty, 3)
        self.assertFalse(orders.rm_order_line_id)
        self.assertEqual(root.location_dest_id, self.warehouse.lot_stock_id)
        self.assertEqual(self.env['sale.order'].search_count([]), before)
        self.assertFalse(wizard.exists())

    def test_usage_is_per_confirmed_line(self):
        rack = self.env['rm.rack.product'].search([('product_id', '=', self.finished.id)])
        before = rack.use_count
        order, line = self.make_order(quantity=3)
        order._rm_record_confirmed_usage()
        self.assertTrue(line.rm_usage_recorded)
        self.assertEqual(rack.use_count, before + 1)
        self.assertTrue(rack.last_used_date)

    def test_manufacture_full_quantity_even_with_stock(self):
        order, line = self.make_order()
        self.stock(self.finished, 2)
        self.stock(self.row, 2)
        line.action_rm_start()
        root = line.rm_production_ids.filtered(lambda p: p.product_id == self.finished)
        child = line.rm_production_ids.filtered(lambda p: p.product_id == self.row)
        self.assertEqual(root.product_qty, 2)
        self.assertEqual(child.product_qty, 2)
        self.assertEqual(child.move_raw_ids.product_uom_qty, 6)
        self.assertEqual(order.picking_ids.sale_id, order)

    def test_force_completion_produces_supporting_row_and_consumes_shortage(self):
        order, line = self.make_order()
        self.stock(self.raw, 2)
        line.action_rm_start()
        root = line.rm_production_ids.filtered(lambda p: p.product_id == self.finished)
        child = line.rm_production_ids.filtered(lambda p: p.product_id == self.row)
        reserved_before = child.move_raw_ids.quantity
        action = (root | child).button_mark_done()
        self.assertEqual(action['res_model'], 'rm.mo.completion.wizard')
        self.assertNotIn('done', (root | child).mapped('state'))
        self.assertEqual(child.move_raw_ids.quantity, reserved_before)
        wizard = self.env[action['res_model']].browse(action['res_id'])
        self.assertIn(child.display_name, wizard.supporting_orders)
        self.assertIn(self.raw.display_name, wizard.shortage_details)
        wizard.action_complete()
        self.assertEqual((root | child).mapped('state'), ['done', 'done'])
        self.assertEqual(child.move_raw_ids.quantity, 6)
        self.assertEqual(self.env['stock.quant']._get_available_quantity(
            self.raw, self.warehouse.lot_stock_id, allow_negative=True), -4)
        self.assertNotEqual(order.picking_ids.state, 'done')
        wizard.action_complete()
        self.assertEqual(child.move_raw_ids.quantity, 6)

    def test_mixed_reserves_one_and_manufactures_shortage(self):
        order, line = self.make_order(mode='mixed')
        self.stock(self.finished, 1)
        line.action_rm_start()
        root = line.rm_production_ids.filtered(lambda p: p.product_id == self.finished)
        self.assertEqual(root.product_qty, 1)
        self.assertTrue(order.picking_ids)

    def test_stock_only_no_mo_no_automatic_delivery(self):
        self.stock(self.finished, 2)
        order, line = self.make_order(mode='stock')
        self.assertEqual(order.rm_control_stage, 'ready')
        self.assertEqual(line._rm_allocated_racks(), 2)
        self.assertFalse(line.rm_production_ids)
        self.assertEqual(line.qty_delivered, 0)
        self.assertNotEqual(order.picking_ids.state, 'done')

    def test_stock_shortage_retains_available_without_mo(self):
        self.stock(self.finished, 1)
        order, line = self.make_order(mode='stock')
        self.assertTrue(line.rm_started)
        self.assertEqual(order.rm_control_stage, 'partial')
        self.assertEqual(line._rm_allocated_racks(), 1)
        self.stock(self.finished, 1)
        order.picking_ids.action_assign()
        self.assertEqual(order.rm_control_stage, 'ready')
        self.assertFalse(line.rm_production_ids)

    def test_auto_mixed_only_makes_shortage(self):
        self.stock(self.finished, 1)
        order, line = self.make_order(mode='mixed')
        self.assertEqual(order.rm_control_stage, 'partial')
        self.assertFalse(line.rm_started)
        line.action_rm_start()
        root = line.rm_production_ids.filtered(lambda mo: mo.product_id == self.finished)
        self.assertEqual(root.product_qty, 1)

    def test_revision_and_repeat_start_blocked_after_mo(self):
        order, line = self.make_order()
        line.action_rm_start()
        with self.assertRaises(UserError):
            line.action_rm_revise()
        with self.assertRaises(UserError):
            line.action_rm_start()

    def test_cancel_one_line_preserves_other_line(self):
        order, line = self.make_order()
        other = self.env['sale.order.line'].create({'order_id': order.id, 'product_id': self.raw.id,
            'product_uom_qty': 1, 'price_unit': 10})
        line.action_rm_start()
        line.action_rm_cancel()
        self.assertTrue(line.rm_cancelled)
        self.assertEqual(line.product_uom_qty, 0)
        self.assertEqual(other.product_uom_qty, 1)
        self.assertEqual(order.state, 'sale')
        self.assertTrue(all(mo.state == 'cancel' for mo in line.rm_production_ids))

    def test_delivery_does_not_complete_manufacturing(self):
        order, line = self.make_order()
        line.action_rm_start()
        action = order.picking_ids.button_validate()
        self.assertEqual(action['res_model'], 'rm.dispatch.confirm')
        self.assertFalse(line.rm_production_ids.filtered(lambda mo: mo.state == 'done'))
        wizard = self.env[action['res_model']].browse(action['res_id'])
        action = wizard.action_both()
        self.assertEqual(action['res_model'], 'rm.control.shortage')
        review = self.env[action['res_model']].browse(action['res_id'])
        self.assertEqual(review.dispatch_picking_id, order.picking_ids)
        self.assertEqual(review.transfer_ids, order.picking_ids)
        self.assertNotIn('done', line.rm_production_ids.mapped('state'))
        self.assertNotEqual(order.picking_ids.state, 'done')
        handover = review.action_force()
        self.assertEqual(set(line.rm_production_ids.mapped('state')), {'done'})
        self.assertNotEqual(order.picking_ids.state, 'done')
        self.handover(handover)
        self.assertEqual(order.picking_ids.state, 'done')

    def test_dispatch_retry_only(self):
        order, line = self.make_order()
        line.action_rm_start()
        action = order.picking_ids.button_validate()
        wizard = self.env[action['res_model']].browse(action['res_id'])
        action = wizard.action_finish()
        self.assertEqual(action['res_model'], 'rm.control.shortage')
        review = self.env[action['res_model']].browse(action['res_id'])
        self.stock(self.raw, 6)
        review.action_retry()
        self.assertEqual(set(line.rm_production_ids.mapped('state')), {'done'})
        self.assertNotEqual(order.picking_ids.state, 'done')

    def test_control_shortage_review_and_force_production_only(self):
        order, line = self.make_order()
        self.stock(self.raw, 2)
        order.rm_control_run('start')
        child = line.rm_production_ids.filtered(lambda mo: mo.product_id == self.row)
        before = child.move_raw_ids.quantity
        action = order.rm_control_run('finish')
        self.assertEqual(action['res_model'], 'rm.control.shortage')
        review = self.env[action['res_model']].browse(action['res_id'])
        self.assertEqual(review.operation, 'finish')
        self.assertTrue(review.can_force)
        self.assertIn(self.raw.display_name, review.details)
        self.assertEqual(child.move_raw_ids.quantity, before)
        self.assertNotIn('done', line.rm_production_ids.mapped('state'))
        review.action_force()
        self.assertEqual(set(line.rm_production_ids.mapped('state')), {'done'})
        self.assertEqual(child.move_raw_ids.quantity, 6)
        self.assertNotEqual(order.picking_ids.state, 'done')
        with self.assertRaises(UserError), self.cr.savepoint():
            review.action_force()

    def test_control_shortage_replenish_and_retry_delivery(self):
        order, line = self.make_order()
        order.rm_control_run('start')
        action = order.rm_control_run('both')
        review = self.env[action['res_model']].browse(action['res_id'])
        self.assertEqual(review.transfer_ids, order.picking_ids)
        self.stock(self.raw, 6)
        self.handover(review.action_retry())
        self.assertEqual(set(line.rm_production_ids.mapped('state')), {'done'})
        self.assertEqual(order.picking_ids.state, 'done')

    def test_rate_csv_preview_apply_and_stale(self):
        award = self.env.ref('ribbon_medal.ribbon_medal_prb_ppm')
        csv = ('External ID,Award,Ribbon,Tunic,Mini,Tunic deduction,Mini deduction\n'
               'ribbon_medal.ribbon_medal_prb_ppm,PPM,0,800,,,\n')
        wizard = self.env['rm.rate.file'].create({'upload': b64encode(csv.encode())})
        award.rm_ribbon_rate = 39
        mini = award.rm_mini_rate
        wizard.action_preview()
        self.assertEqual(award.rm_ribbon_rate, 39)
        award.rm_ribbon_rate = 40
        with self.assertRaises(UserError), self.cr.savepoint():
            wizard.action_apply()
        wizard.action_preview()
        wizard.action_apply()
        self.assertEqual(award.rm_ribbon_rate, 0)
        self.assertEqual(award.rm_tunic_rate, 800)
        self.assertEqual(award.rm_mini_rate, mini)

    def test_control_scan_and_finish(self):
        order, line = self.make_order()
        for query in (order._rm_code(), order._rm_scan_url(), order._rm_code()):
            result = order.rm_control_list(query)
            self.assertEqual([o['id'] for o in result['orders']], order.ids)
        self.assertFalse(line.rm_production_ids)
        self.stock(self.raw, 6)
        order.rm_control_run('start')
        mos = line.rm_production_ids
        self.assertEqual(len(mos), 2)
        with self.assertRaises(UserError), self.cr.savepoint():
            order.rm_control_run('start')
        self.assertEqual(line.rm_production_ids, mos)
        self.handover(order.rm_control_run('both'))
        self.assertEqual(set(mos.mapped('state')), {'done'})
        self.assertEqual(order.picking_ids.state, 'done')
        self.assertEqual(order.rm_control_stage, 'done')
        with self.assertRaises(UserError), self.cr.savepoint():
            order.rm_control_run('both')
        self.assertEqual(line.qty_delivered, 2)

    def test_mo_recipe_edit_and_direct_cancellation_blocked(self):
        order, line = self.make_order()
        line.action_rm_start()
        mo = line.rm_production_ids[:1]
        with self.assertRaises(UserError):
            mo.product_qty = 20
        with self.assertRaises(UserError):
            mo.action_cancel()

    def test_confirmation_with_book_and_rack_has_all_delivery_products(self):
        order = self.env['sale.order'].create({'partner_id': self.person.id, 'warehouse_id': self.warehouse.id})
        self.env['sale.order.line'].create([
            {'order_id': order.id, 'product_id': self.finished.id, 'person_id': self.person.id,
             'rack_type': 'ribbon', 'product_uom_qty': 1, 'price_unit': 500},
            {'order_id': order.id, 'product_id': self.raw.id, 'product_uom_qty': 1}])
        order.action_confirm()
        self.assertEqual(len(order.picking_ids), 1)
        self.assertIn(self.finished, order.picking_ids.move_ids.product_id)
        self.assertIn(self.raw, order.picking_ids.move_ids.product_id)

    def test_shared_delivery_keeps_identical_racks_and_cancels_only_one(self):
        recipient = self.env['res.partner'].create({'name': 'Second rack recipient', 'is_person': True})
        order = self.env['sale.order'].create({'partner_id': self.person.id, 'warehouse_id': self.warehouse.id})
        lines = self.env['sale.order.line'].create([
            {'order_id': order.id, 'product_id': self.finished.id, 'person_id': person.id,
             'rack_type': 'ribbon', 'product_uom_qty': 1, 'price_unit': 500, 'rm_supply_mode': 'stock'}
            for person in self.person | recipient
        ])
        order.action_confirm()
        picking = order.picking_ids
        self.assertEqual(len(picking), 1)
        self.assertEqual(len(picking.move_ids), 2)
        self.assertEqual(picking.move_ids.sale_line_id, lines)
        self.assertEqual(lines._rm_ensure_delivery(), picking.move_ids)
        self.assertIn('Ribbons', picking.rm_packing_summary)
        self.assertIn(recipient.name, picking.rm_packing_summary)

        self.stock(self.finished, 1)
        picking.action_assign()
        with self.assertRaises(UserError), self.cr.savepoint():
            self.handover(picking.button_validate())
        lines[1].action_rm_cancel()
        self.assertEqual(lines[1].rm_move_ids.state, 'cancel')
        self.assertNotIn(recipient.name, picking.rm_packing_summary)
        self.assertEqual(lines[0].rm_move_ids.picking_id, picking)
        self.handover(picking.button_validate())
        self.assertEqual(picking.state, 'done')
        self.assertEqual(lines[0].qty_delivered, 1)

    def test_stock_confirmation_reservation_is_idempotent(self):
        self.stock(self.finished, 2)
        order, line = self.make_order(mode='stock')
        order.picking_ids.action_assign()
        self.assertEqual(sum(line.rm_move_ids.mapped('quantity')), 2)
        self.assertFalse(line.rm_production_ids)

    def test_start_reuses_confirmation_delivery(self):
        order, line = self.make_order()
        picking = order.picking_ids
        self.assertEqual(order.action_rm_open_or_create_delivery()['res_id'], picking.id)
        self.assertEqual(order.picking_ids, picking)
        line.action_rm_start()
        self.assertEqual(order.picking_ids, picking)

    def test_stock_only_ignores_unused_untracked_components(self):
        self.raw.is_storable = False
        self.stock(self.finished, 2)
        order, line = self.make_order(mode='stock')
        self.assertFalse(line.rm_production_ids)
        self.assertEqual(line.rm_move_ids.quantity, 2)

    def test_preview_without_order_has_no_singleton_error(self):
        wizard = self.env['rm.sale.line.person.wizard'].new({
            'person_id': self.person.id, 'rack_type': 'ribbon', 'rack_quantity': 1})
        self.assertIsInstance(wizard.rack_total_price, float)

    def test_bulk_production_groups_shortages_and_preserves_delivery_lines(self):
        order, first = self.make_order(quantity=2, mode='mixed')
        other = self.env['res.partner'].create({'name': 'Second bulk recipient', 'is_person': True})
        second = self.env['sale.order.line'].create({
            'order_id': order.id, 'product_id': self.finished.id, 'person_id': other.id,
            'rack_type': 'ribbon', 'product_uom_qty': 3, 'rm_supply_mode': 'mixed',
        })
        self.stock(self.finished, 1)
        order._rm_start_bulk_production()
        lines = first | second
        root = lines.rm_production_ids.filtered(lambda mo: mo.product_id == self.finished)
        self.assertEqual(len(root), 1)
        self.assertEqual(root.product_qty, 4)
        self.assertEqual(root.rm_batch_line_ids, lines)
        self.assertEqual(root.move_finished_ids.move_dest_ids.sale_line_id, lines)
        self.assertEqual(len(order.picking_ids), 1)
        self.assertEqual(sum(lines.mapped('rm_batch_make_qty')), 4)
        page = order._rm_production_page(lines)
        self.assertEqual(page['finished'][0]['make'], 4)
        self.assertEqual(page['finished'][0]['stock'], 1)
        with self.assertRaises(UserError):
            first.action_rm_cancel()
        with self.assertRaises(UserError):
            order._rm_start_bulk_production()

    def test_first_rack_image_and_choice_are_available_before_confirmation(self):
        art = BytesIO()
        Image.new('RGB', (32, 12), '#7b293f').save(art, format='PNG')
        device = self.env['rm.attachment'].create({'name': 'Preview artwork', 'image': b64encode(art.getvalue())})
        award = self.env['rm.prb'].create({'rule_category_id': self.env.ref('ribbon_medal.rule_category_award').id, 'name': 'Preview ribbon', 'is_ribbon': True, 'attachment_id': device.id})
        self.env['rm.personal.acquisition'].create({'person_id': self.person.id, 'prb_id': award.id})
        order = self.env['sale.order'].create({
            'partner_id': self.person.id, 'person_id': self.person.id, 'warehouse_id': self.warehouse.id})
        racks = self.env['rm.rack.product']
        count = racks.search_count([])

        action = order.action_add_ribbon_rack_line()
        wizard = self.env['rm.sale.line.person.wizard'].browse(action['res_id'])
        self.assertTrue(wizard.rack_preview_image)
        self.assertIn('Ribbon row 1', wizard.rack_stock_details)
        self.assertEqual(racks.search_count([]), count)
        self.assertFalse(order.order_line)

        wizard.rm_supply_mode = 'manufacture'
        self.assertEqual(wizard.pin_qty, 1)
        wizard.write({'pin_qty': 0, 'velcro_qty': 1, 'rm_fastening_type': 'velcro'})
        wizard.action_confirm()
        line = order.order_line
        reopened = self.env['rm.sale.line.person.wizard'].browse(line.action_open_person_wizard()['res_id'])
        self.assertEqual(reopened.rm_fastening_type, 'velcro')
        material = self.env.ref('ribbon_medal.fastening_075').product_id
        recipe = line._rm_design()['tree']
        self.assertEqual([c['qty'] for c in recipe['children'] if c['product'] == material.id], [0.12])
        self.assertNotIn(self.env.ref('ribbon_medal.fastening_pin').product_id.id,
                         [c['product'] for c in recipe['children']])
        self.assertEqual(order.order_line.rm_supply_mode, 'manufacture')
        self.assertFalse(order.order_line.rm_move_ids)
        self.assertFalse(order.order_line.rm_production_ids)

    def test_configurator_separates_free_reserved_and_waiting_by_warehouse(self):
        self.stock(self.finished, 3)
        other_warehouse = self.env['stock.warehouse'].create({'name': 'Other rack warehouse', 'code': 'RM33'})
        self.env['stock.quant']._update_available_quantity(self.finished, other_warehouse.lot_stock_id, 9)
        _order, reserved_line = self.make_order(quantity=2, mode='stock')
        self.make_order(quantity=4, mode='mixed')
        action = reserved_line.action_open_person_wizard()
        wizard = self.env['rm.sale.line.person.wizard'].browse(action['res_id']).with_context(lang='en_US')
        table = html.fromstring(wizard.rack_stock_details)
        rack_row = table.xpath('.//tbody/tr')[0]

        self.assertEqual([float(cell.xpath('string(./button)') or cell.text) for cell in rack_row.xpath('td')], [2, 3, 0, 3, 3])
        self.assertIn('for this line', rack_row.xpath('td[4]/small/text()')[0])
        self.assertTrue(wizard.fulfillment_locked)
        with self.assertRaises(UserError):
            wizard.action_confirm()

    def test_configurator_can_change_pending_choice_on_frozen_line(self):
        _order, line = self.make_order(mode='mixed')
        original_design = line.rm_snapshot
        action = line.action_open_person_wizard()
        wizard = self.env['rm.sale.line.person.wizard'].browse(action['res_id'])
        self.assertTrue(wizard.configuration_locked)
        self.assertEqual(wizard.rm_supply_mode, 'mixed')
        wizard.write({'rm_supply_mode': 'stock', 'rack_quantity': 99})
        wizard.action_confirm()

        self.assertEqual(line.rm_supply_mode, 'stock')
        self.assertEqual(line.rm_snapshot, original_design)
        self.assertEqual(line.product_uom_qty, 2)
        self.assertFalse(line.rm_started)
        self.assertFalse(line.rm_production_ids)

    def test_confirm_action_available_from_draft_workbench(self):
        order = self.env['sale.order'].create({'partner_id': self.person.id, 'warehouse_id': self.warehouse.id})
        line = self.env['sale.order.line'].create({'order_id': order.id, 'product_id': self.finished.id,
            'person_id': self.person.id, 'rack_type': 'ribbon', 'product_uom_qty': 1})
        line.action_rm_confirm_order()
        self.assertEqual(order.state, 'sale')
        self.assertTrue(order.picking_ids)

    def test_pending_order_cancellation_releases_waiting_delivery(self):
        order, line = self.make_order()
        order.action_cancel()
        self.assertTrue(line.rm_cancelled)
        self.assertTrue(all(move.state == 'cancel' for move in line.rm_move_ids))

    def test_sample_artwork_and_variant_override(self):
        decoration = self.env['rm.decoration'].with_context(install_mode=False).create({
            'decoration_name': 'Artwork check', 'is_medal': True, 'is_ribbon': True})
        tmpl = decoration.ribbon_product_tmpl_id
        self.assertTrue(tmpl.image_1920)
        self.assertTrue(decoration.medal_product_tmpl_id.image_1920)
        self.assertEqual(tmpl._rm_load_artwork('defaults/ribbon.png'), 'unchanged')
        self.assertTrue(all(v.image_1920 == tmpl.image_1920 for v in tmpl.product_variant_ids))
        custom = BytesIO()
        Image.new('RGB', (90, 40), 'orange').save(custom, format='PNG')
        variant = tmpl.product_variant_ids[:1]
        variant.image_variant_1920 = b64encode(custom.getvalue())
        saved = variant.image_variant_1920
        self.assertEqual(tmpl._rm_load_artwork('ribbons/ppm.png'), 'loaded')
        self.assertEqual(variant.image_variant_1920, saved)
        tmpl.image_1920 = b64encode(custom.getvalue())
        self.assertEqual(tmpl._rm_load_artwork('ribbons/rajat_jayanti.png'), 'protected')

    def test_toggle_decoration_and_copy_only_active_rates(self):
        decoration = self.env['rm.decoration'].create({
            'decoration_name': 'Eligibility test', 'is_ribbon': True, 'is_medal': True})
        award, other = self.env['rm.prb'].create([
            {'name': 'Both', 'is_ribbon': True, 'is_medal': True,
             'medal_id': decoration.id, 'ribbon_id': decoration.id,
             'rm_ribbon_rate': 15, 'rm_tunic_rate': 150, 'rm_mini_rate': 125,
             'rm_tunic_deduction': 100, 'rm_mini_deduction': 75},
            {'name': 'Medals only', 'is_ribbon': False, 'is_medal': True}])
        decoration.is_medal = False
        self.assertFalse(award.rm_medal_enabled)
        self.assertEqual(award._rack_component_price('tunic_medal'), 0)
        self.assertEqual(award._rm_deposit_rate('meskit_medal'), 0)
        (award | other).write({'rm_tunic_rate': 600, 'rm_ribbon_rate': 30})
        self.assertEqual(award.rm_tunic_rate, 150)
        self.assertEqual(other.rm_tunic_rate, 600)
        self.assertEqual(other.rm_ribbon_rate, 0)
        self.assertEqual(award.rm_ribbon_rate, 30)
        decoration.is_medal = True
        self.assertTrue(award.rm_medal_enabled)
        self.assertEqual(award._rack_component_price('tunic_medal'), 150)
        self.assertEqual(award._rm_deposit_rate('meskit_medal'), 75)
        award.write({'is_medal': False, 'rm_mini_rate': 0, 'rm_mini_deduction': 0})
        self.assertEqual(award.rm_mini_rate, 125)
        self.assertEqual(award.rm_mini_deduction, 75)

    def test_manual_point_rates_and_device_on_deposit(self):
        award = self.env['rm.prb'].create({
            'rule_category_id': self.env.ref('ribbon_medal.rule_category_award').id, 'name': 'Rate regression', 'is_ribbon': True, 'is_medal': True,
            'rm_ribbon_rate': 15, 'rm_tunic_rate': 150, 'rm_mini_rate': 125,
            'rm_tunic_deduction': 100, 'rm_mini_deduction': 75})
        device = self.env['rm.attachment'].create({'name': 'Test device', 'rm_device_rate': 8})
        self.env['rm.personal.acquisition'].create({
            'person_id': self.person.id, 'prb_id': award.id, 'attachment_id': device.id})
        self.env.flush_all()
        self.assertEqual(self.person._rack_price('ribbon'), 23)
        self.assertEqual(self.person._rack_price('tunic_medal'), 158)
        self.assertEqual(self.person._rack_price('meskit_medal'), 133)
        for kind in ('tunic_medal', 'meskit_medal'):
            self.assertEqual(self.person._rack_price(kind, deposited_award_quantities={award.id: 1}), 58)
        device.rm_device_rate = 10
        self.assertEqual(self.person._rack_price('ribbon'), 25)

    def test_first_medal_wizard_has_named_eligibility_without_existing_racks(self):
        award = self.env['rm.prb'].create({'rule_category_id': self.env.ref('ribbon_medal.rule_category_award').id, 'name': 'First rack award', 'is_medal': True})
        self.env['rm.personal.acquisition'].create({'person_id': self.person.id, 'prb_id': award.id})
        wizard = self.env['rm.sale.line.person.wizard'].create({'person_id': self.person.id, 'rack_type': 'tunic_medal', 'rack_quantity': 2})
        row = wizard.deposit_line_ids.filtered(lambda item: item.award_id == award)
        self.assertEqual(row.acquired_quantity, 1)
        self.assertEqual(row.max_quantity, 2)
        self.assertEqual(row.award_name, award.display_name)

    def test_person_selection_write_rebuilds_persisted_medal_rows(self):
        award = self.env['rm.prb'].create({'rule_category_id': self.env.ref('ribbon_medal.rule_category_award').id, 'name': 'Selected person award', 'is_medal': True})
        self.env['rm.personal.acquisition'].create({'person_id': self.person.id, 'prb_id': award.id})
        wizard = self.env['rm.sale.line.person.wizard'].create({'rack_type': 'tunic_medal'})
        self.assertFalse(wizard.deposit_line_ids)
        wizard.write({'person_id': self.person.id})
        self.assertEqual(wizard.deposit_line_ids.acquired_quantity, 1)

    def test_compatible_length_rule_is_converted_to_inventory_unit(self):
        product = self.env['product.product'].create({'name': 'Length material', 'uom_id': self.env.ref('uom.product_uom_meter').id, 'uom_po_id': self.env.ref('uom.product_uom_meter').id})
        value = self.env['rm.product.sync.mixin']._rm_inventory_quantity(product, 4, self.env.ref('uom.product_uom_cm'))
        self.assertAlmostEqual(value, .04)

    def test_incompatible_mass_and_count_has_product_specific_error(self):
        with self.assertRaisesRegex(UserError, 'Regression ribbon'):
            self.env['rm.product.sync.mixin']._rm_inventory_quantity(self.raw, 1, self.env.ref('uom.product_uom_gram'))

    def test_report_can_read_stock_without_design_or_bom(self):
        order = self.env['sale.order'].create({'partner_id': self.person.id})
        line = self.env['sale.order.line'].create({'order_id': order.id, 'person_id': self.person.id,
            'product_id': self.finished.id, 'rack_type': 'tunic_medal', 'product_uom_qty': 1})
        result = line._rm_medal_rack_stock_info()
        self.assertEqual(result['part_name'], '-')
        self.assertEqual(result['part_stock'], 0)

    def test_unit_review_never_guesses_a_quantity(self):
        wizard = self.env['rm.material.uom.wizard'].create({})
        wizard._load_issues()
        with self.assertRaises(UserError):
            wizard.action_apply()

    def test_transfer_reserved_finished_rack_and_replace_once(self):
        self.stock(self.finished, 2)
        donor_order, donor = self.make_order(quantity=2, mode='stock')
        target_order, target = self.make_order(quantity=1, mode='mixed')
        source = donor.rm_move_ids.filtered(lambda m: m.sale_line_id == donor)
        wizard = self.env['rm.reservation.transfer'].create({
            'source_move_id': source.id, 'target_line_id': target.id, 'quantity': 1})
        wizard.action_transfer()
        receiving = target.rm_move_ids.filtered(lambda m: m.sale_line_id == target)
        self.assertEqual(source.quantity, 1)
        self.assertEqual(receiving.quantity, 1)
        self.assertTrue(wizard.completed)
        replacement = donor.rm_production_ids.filtered(lambda m: m.product_id == self.finished)
        self.assertEqual(replacement.product_qty, 1)
        self.assertIn(source, replacement.move_finished_ids.move_dest_ids)
        self.assertFalse(target.rm_production_ids)
        wizard.action_transfer()
        self.assertEqual(donor.rm_production_ids.filtered(lambda m: m.product_id == self.finished), replacement)
        self.assertEqual(source.quantity, 1)

    def test_reservation_popup_does_not_change_stock(self):
        self.stock(self.finished, 2)
        order, line = self.make_order(quantity=2, mode='stock')
        review = self.env['rm.reservation.review'].create({
            'product_id': self.finished.id, 'warehouse_id': self.warehouse.id})
        review._refresh()
        self.assertEqual(sum(review.reservation_ids.mapped('quantity')), 2)
        self.assertEqual(review.reservation_ids.order_id, order)
        self.assertFalse(line.rm_production_ids)
        action = review.reservation_ids.action_open_order()
        self.assertEqual(action['res_id'], order.id)

    def test_transfer_overquantity_rolls_back_start(self):
        self.stock(self.finished, 1)
        _, donor = self.make_order(quantity=1, mode='stock')
        _, target = self.make_order(quantity=1, mode='mixed')
        source = donor.rm_move_ids.filtered(lambda m: m.sale_line_id == donor)
        wizard = self.env['rm.reservation.transfer'].create({
            'source_move_id': source.id, 'target_line_id': target.id, 'quantity': 2})
        with self.assertRaises(UserError), self.env.cr.savepoint():
            wizard.action_transfer()
        self.assertFalse(target.rm_started)
        self.assertEqual(source.quantity, 1)
        self.assertFalse(donor.rm_production_ids)

    def test_transfer_rejects_picked_stock(self):
        self.stock(self.finished, 1)
        _, donor = self.make_order(quantity=1, mode='stock')
        _, target = self.make_order(quantity=1, mode='mixed')
        source = donor.rm_move_ids.filtered(lambda m: m.sale_line_id == donor)
        source.picked = True
        wizard = self.env['rm.reservation.transfer'].create({
            'source_move_id': source.id, 'target_line_id': target.id, 'quantity': 1})
        with self.assertRaises(UserError), self.env.cr.savepoint():
            wizard.action_transfer()
        self.assertEqual(source.quantity, 1)

    def test_both_rack_copy_headers_render(self):
        order, line = self.make_order()
        body, _ = self.env['ir.actions.report']._render_qweb_html(
            'ribbon_medal.report_rack_order_document', order.ids)
        doc = html.fromstring(body)
        headers = doc.xpath("//table[contains(@class, 'rm-production-header')]")
        self.assertEqual(len(headers), 2)
        for header, title in zip(headers, ('CUSTOMER COPY', 'PRODUCTION COPY')):
            cells = header.xpath('./tbody/tr/td')
            self.assertEqual(len(cells), 3)
            self.assertTrue(cells[0].xpath('.//img'))
            self.assertIn(title, cells[1].text_content())
            self.assertIn(order.name, cells[1].text_content())
            self.assertIn(order._rm_code(), cells[2].text_content())
            self.assertTrue(cells[2].xpath('.//img'))

    def test_shared_catalogue_keeps_independent_recipients(self):
        other = self.env['res.partner'].create({
            'name': 'Second QA recipient', 'is_person': True, 'id_number': 'RM-TEST-2792'})
        order = self.env['sale.order'].create({
            'partner_id': self.person.id, 'warehouse_id': self.warehouse.id})
        lines = self.env['sale.order.line'].create([
            dict(order_id=order.id, product_id=self.finished.id, person_id=person.id,
                 rack_type='ribbon', product_uom_qty=qty, price_unit=price,
                 rm_supply_mode='manufacture', rm_instructions=person.name)
            for person, qty, price in [(self.person, 1, 350), (other, 2, 500)]
        ])
        order.action_confirm()
        self.assertEqual(len(order.picking_ids), 1)
        for line in lines:
            self.assertEqual(line.rm_snapshot['person'], line.person_id.id)
            self.assertEqual(line.rm_snapshot['price'], line.price_unit)
            self.assertEqual(line.rm_snapshot['quantity'], line.product_uom_qty)
            self.assertEqual(line.rm_snapshot['instructions'], line.person_id.name)
            self.assertEqual(line.rm_move_ids.sale_line_id, line)
        self.assertEqual(lines[0].rm_snapshot['tree'], lines[1].rm_snapshot['tree'])

    def test_combined_production_priority_partial_run(self):
        late, late_line = self.make_order(quantity=2)
        early, early_line = self.make_order(quantity=2)
        late.commitment_date = '2027-02-01 12:00:00'
        early.commitment_date = '2027-01-01 12:00:00'
        self.stock(self.raw, 12)
        planner = self.env['rm.production.pool'].create({'warehouse_id': self.warehouse.id})
        planner.action_load()
        row = planner.group_ids.filtered(lambda g: g.product_id == early_line.product_id)
        self.assertEqual(len(row), 1)
        self.assertEqual(row.demand, 4)
        row.quantity = 3
        planner.action_create()
        root = early_line.rm_production_ids.filtered(lambda m: m.rm_rack_stage == 'finished')
        self.assertEqual(root.product_qty, 3)
        self.assertEqual(root.rm_pool_allocations, {str(early_line.id): 2, str(late_line.id): 1})
        self.assertEqual(root.rm_source_order_ids, early | late)
        root.button_mark_done()
        self.assertEqual(root.state, 'done')
        self.assertEqual(early_line._rm_allocated_racks(), 2)
        self.assertEqual(late_line._rm_allocated_racks(), 1)
        self.assertEqual(late.rm_control_stage, 'partial')
        next_plan = self.env['rm.production.pool'].create({'warehouse_id': self.warehouse.id})
        next_plan.action_load()
        self.assertEqual(next_plan.group_ids.filtered(lambda g: g.product_id == late_line.product_id).demand, 1)

    def test_partial_handover_keeps_rack_link_and_receipt(self):
        self.stock(self.finished, 2)
        order, line = self.make_order(quantity=2, mode='stock')
        picking = order.picking_ids
        picking.picking_type_id.create_backorder = 'ask'
        action = picking._rm_handover_prompt()
        wizard = self.env['rm.handover'].browse(action['res_id'])
        wizard.item_ids.quantity = 1
        wizard.write({'kind': 'rep', 'name': 'Partial recipient', 'mobile': '01700000001'})
        wizard.action_deliver()
        self.assertEqual(picking.state, 'done')
        self.assertEqual(picking.rm_received_by, 'Partial recipient')
        self.assertEqual(line.qty_delivered, 1)
        pending = order.picking_ids.filtered(lambda p: p.state not in ('done', 'cancel'))
        self.assertEqual(pending.move_ids.rm_order_line_id, line)
        self.assertEqual(pending.move_ids.product_uom_qty, 1)
        self.assertFalse(pending.rm_received_by)
