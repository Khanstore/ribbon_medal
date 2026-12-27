"""Exercise the actual production paths without requiring an Odoo registry."""
import base64
from collections import Counter
from io import BytesIO
import unittest
from unittest.mock import Mock

from PIL import Image

from test_tuning_standalone import FLOW, ROOT, Fixture, Line, NS, Records, method


class ReadyStockTests(unittest.TestCase):
    def test_one_order_two_stock_and_no_duplicate_delivery(self):
        self.run_order(1, 2, False)

    def test_partial_reservation_and_extra(self):
        self.run_order(2, 2, False, ordered=4)

    def test_deposit_stays_on_one_recipient(self):
        self.run_order(1, 2, True)

    def run_order(self, missing, extra, deposited, ordered=1):
        start = method('models/sale_order_workflow.py', '_rm_start_bulk_production')
        made = []
        deliveries = NS(ids=[7])
        values = {}
        line = NS(id=11, product_uom_qty=ordered, price_unit=90,
                  rack_type='tunic_medal', rm_supply_mode='mixed',
                  rm_snapshot={'tree': {'product': 18}}, rm_instructions='',
                  _rm_start_allocation=lambda delivery_moves: ({}, missing, delivery_moves),
                  _rm_deposit_quantities=lambda: {1: 1} if deposited else {},
                  _rm_tree_for_quantity=lambda production_qty: {'qty': production_qty},
                  _rm_write_control=values.update,
                  _rm_manufacture_tree=lambda tree, qty, moves, **kw: made.append((tree, qty, moves.ids)))
        class Lines(Records):
            ids = [11]
            rm_production_ids = True
            def __and__(self, other):
                return self
            def _rm_lock(self):
                pass
            def _rm_require_role(self, role):
                pass
            def _rm_ensure_delivery(self):
                return NS(grouped=lambda fn: {11: deliveries})
            def browse(self, ids):
                return self
            def sorted(self, key):
                return self
        lines = Lines([line])
        order = NS(ensure_one=lambda: None, check_access=lambda role: None, state='sale',
                   _rm_bulk_start_lines=lambda: lines, env={'stock.move': NS(browse=lambda ids: NS(ids=ids))},
                   message_post=lambda **kw: None, name='Test', order_line=lines,
                   action_view_manufacturing_orders=lambda: {})
        start(order, {11: extra})
        self.assertEqual(made, [({'qty': missing + extra}, missing + extra, [7])])
        self.assertEqual(values, {'rm_extra_produced_qty': extra})
        self.assertEqual((line.product_uom_qty, line.price_unit), (ordered, 90))
        for invalid in ({12: 1}, {11: -1}, {11: 1.5}, {11: True}):
            with self.assertRaises(ValueError):
                start(order, invalid)
        line.rm_supply_mode = 'stock'
        with self.assertRaises(ValueError):
            start(order, {11: 2})
        self.assertEqual(len(made), 1)

    def test_deposit_after_scaling_both_medal_sizes(self):
        tree = method(FLOW, '_rm_tree_for_quantity')
        tree.__globals__.update(
            scaled_recipe=method('tools/workflow_math.py', 'scaled_recipe'),
            deduct_supplied_medals=method('tools/workflow_math.py', 'deduct_supplied_medals'))
        raw = {'product': 1, 'qty': 1, 'children': [
            {'product': i, 'qty': 1, 'children': []} for i in (2, 3, 4)]}
        for kind, size in [('tunic_medal', 'L'), ('meskit_medal', 'S')]:
            variant = Mock(return_value=NS(id=2))
            award = NS(medal_id=NS(medal_product_tmpl_id=5))
            line = NS(ensure_one=lambda: None, product_uom_qty=1, rack_type=kind,
                      rm_snapshot={'tree': raw, 'deposits': {'8': 1}},
                      env={'rm.prb': NS(browse=lambda i: award),
                           'rm.medal.rack': NS(_get_size_variant=variant)})
            result = tree(line, production_qty=3)
            self.assertEqual([c['qty'] for c in result['children']], [2, 3, 3])
            variant.assert_called_once_with(5, size)
            self.assertEqual(raw['children'][0]['qty'], 1)

    def test_no_customer_same_fastening_variant(self):
        design = method(FLOW, '_rm_design')
        for i in (1, 2):
            line = Line(Fixture(), i)
            expected = design(line)['tree']
            line.person_id = False
            line.order_id = NS(person_id=False)
            line._rm_add_missing_attachments = lambda *a, **kw: None
            self.assertEqual(design(line, for_stock=True), expected)
            with self.assertRaises(ValueError):
                design(line)

    def test_ready_mo_without_sale_or_delivery(self):
        manufacture = method(FLOW, '_rm_manufacture_tree')
        raw = Records()
        raw.write = Mock()
        mo = NS(move_raw_ids=raw, move_finished_ids=Mock(), action_confirm=Mock(), message_post=Mock())
        product = NS(id=1, product_tmpl_id=NS(id=3), uom_id=NS(id=5), is_storable=True)
        create_bom = Mock(return_value=NS(id=10))
        create_mo = Mock(return_value=mo)
        env = {'mrp.bom': NS(create=create_bom), 'mrp.production': NS(create=create_mo),
               'product.product': NS(browse=lambda ids: Records([product]) if isinstance(ids, list) else product)}
        line = NS(env=env, company_id=NS(id=9))
        node = {'product': 1, 'qty': 3, 'children': [{'product': 2, 'qty': 6, 'uom': 5, 'children': []}]}
        manufacture(line, node, 3, [], force=True,
                    stock_warehouse=NS(lot_stock_id=NS(id=18), manu_type_id=NS(id=7)))
        vals = create_mo.call_args.args[0]
        self.assertFalse(vals['rm_order_line_id'])
        self.assertEqual((vals['product_qty'], vals['location_dest_id']), (3, 18))
        self.assertEqual(create_bom.call_args.args[0]['bom_line_ids'][0][2]['product_qty'], 6)
        self.assertEqual(mo.move_finished_ids.write.call_args.args[0]['move_dest_ids'], [])
        mo.action_confirm.assert_called_once()

    def test_prb_card_art(self):
        compute = method('models/rm_prb.py', '_compute_card_image')
        rows = [NS(is_medal=flag, medal_id=NS(medal_product_tmpl_id=NS(image_128=b'm')),
                   ribbon_id=NS(ribbon_product_tmpl_id=NS(image_128=b'r'))) for flag in (True, False)]
        compute(rows)
        self.assertEqual([r.card_image for r in rows], [b'm', b'r'])

    def test_repeated_images_one_decode_each(self):
        paste = method('models/rm_rack_image_mixin.py', '_rm_paste_cell')
        decode = Mock(wraps=Image.open)
        paste.__globals__.update(Image=NS(open=decode), BytesIO=BytesIO, base64=base64)
        folder = ROOT/'static/src/images'
        data = [base64.b64encode((folder/path).read_bytes()) for path in ('ribbons/bpm.png','attachments/2.png')]
        canvas = Image.new('RGBA', (324, 39))
        for x in (0, 108, 216):
            self.assertTrue(paste(None, canvas, *data, (x, 0, 108, 39)))
        self.assertEqual(decode.call_count, 2)
        self.assertEqual(canvas.crop((0, 0, 108, 39)).tobytes(), canvas.crop((108, 0, 216, 39)).tobytes())


if __name__ == '__main__':
    unittest.main()
