from copy import deepcopy
from types import SimpleNamespace as NS
from unittest import TestCase
from unittest.mock import MagicMock

from test_tuning_standalone import method

WIZARD = 'wizard/rm_fastening_stock.py'
signature = method('tools/production_list.py', '_recipe_signature')
signature.__globals__['_recipe_signature'] = signature
convert = method(WIZARD, '_conversion_tree')
convert.__globals__['_recipe_signature'] = signature
opposite = method(WIZARD, '_opposite')


def part(product, qty=1, children=()):
    return dict(product=product, uom=1, name='Stock', qty=qty, children=list(children))


class FitTests(TestCase):
    def setUp(self):
        self.old, self.new = part(15, 12), part(16)
        row = part(10, 1, [part(8)])
        self.source = part(22, 1, [row, self.old, part(50)])
        self.target = part(23, 1, [deepcopy(row), self.new, part(50)])

    def test_both_directions_consume_only_source_and_new_material(self):
        for a, b, old, new in [(self.source, self.target, self.old, self.new),
                                (self.target, self.source, self.new, self.old)]:
            before = deepcopy((a, b))
            tree = convert(a, b, old, new)
            self.assertEqual(tree['children'], [part(a['product']), new])
            self.assertEqual(tree['product'], b['product'])
            self.assertEqual((a, b), before)

    def test_mismatches_blocked(self):
        for alter in [lambda t: t.update(product=False), lambda t: t.update(product=22),
                      lambda t: t['children'][0]['children'][0].update(product=44),
                      lambda t: t['children'].pop(), lambda t: t['children'].append(self.new),
                      lambda t: t['children'][1].update(qty=3), lambda t: t.update(uom=3)]:
            tree = deepcopy(self.target)
            alter(tree)
            with self.assertRaises(ValueError):
                convert(self.source, tree, self.old, self.new)

    def test_alternative_keeps_design_and_drops_override(self):
        probe = method(WIZARD, '_rm_fit_probe')
        probe.__globals__.update(_opposite=opposite)
        line = MagicMock(rack_type='ribbon', rm_pin_id=False, rm_fastening_type='velcro')
        line.env.company = line.company_id
        line._bulk_design_key.return_value = ('ribbon', 5)
        line._rm_fastening_defaults.return_value = dict(rm_fastening_override=True)
        line.env['sale.order.line'].new.side_effect = lambda vals: vals
        vals = probe(line, True)
        self.assertEqual(vals['product_id'], 5)
        self.assertEqual(vals['rm_fastening_type'], 'pin')
        self.assertNotIn('rm_fastening_override', vals)
        self.assertEqual(vals['rm_bulk_attachment_plan'], line.rm_bulk_attachment_plan)
        self.assertEqual(vals['rm_backing_id'], line.rm_backing_id.id)
        self.assertEqual(opposite('pin'), 'velcro')
        with self.assertRaises(ValueError):
            opposite(False)

    def test_stock_display_separates_reserved_and_alternative(self):
        from markupsafe import Markup
        table = method(WIZARD, '_rm_fit_table_html')
        table.__globals__.update(Markup=Markup, FASTENINGS=[('pin','Safety Pin'), ('velcro','Velcro')])
        line = MagicMock()
        line._rm_fit_pair.return_value = [(NS(rm_fastening_type=k, rm_fastening_override=False), t)
                                          for k,t in [('pin',self.target),('velcro',self.source)]]
        products = line.env['product.product'].with_context.return_value.browse.return_value
        products.filtered.side_effect = [NS(qty_available=2, free_qty=1), NS(qty_available=3, free_qty=3)]
        html = str(table(line, MagicMock(display_name='WH')))
        self.assertIn('Safety Pin</td><td>Requested</td><td>2</td><td>1</td><td><b>1', html)
        self.assertIn('Velcro</td><td>Alternative</td><td>3</td><td>0</td><td><b>3', html)
        line.write.assert_not_called()

    def test_variant_identity_ignores_display_name(self):
        variant = method('models/rm_fitted_rack.py', '_rm_fitted_variant')
        variant.__globals__.update(_recipe_signature=signature)
        rack = MagicMock()
        rack._rm_ribbon_template.return_value = rack.product_id.product_tmpl_id
        product = rack.env['product.product']
        def key(tree, kind='pin'):
            variant(rack, NS(id=2), tree, kind, 'Fastener', True)
            return product.search.call_args.args[0][0][2]
        self.assertEqual(key(self.target), key(dict(self.target, name='Translated')))
        self.assertNotEqual(key(self.target), key(self.target, 'velcro'))
        self.assertNotEqual(key(self.target), key(dict(self.target, product=42)))
        rack._get_or_create_rm_variant.assert_not_called()
        rack.env.cr.execute.assert_not_called()

    def test_conversion_requires_reservation_before_returning_mo(self):
        action = method(WIZARD, 'action_convert')
        action.__globals__['_conversion_tree'] = convert
        wizard = MagicMock(quantity=1, catalogue_id=False)
        line = MagicMock(rm_started=False)
        wizard._locked_source.return_value = line, MagicMock()
        target = MagicMock()
        line._rm_fit_pair.return_value = ((target, self.target), (MagicMock(), self.source))
        mo = target._rm_manufacture_tree.return_value
        mo.id = 37
        for state in ('assigned', 'partially_available'):
            wizard.env['rm.fastening.rule']._resolve.side_effect = [('Velcro', self.old), ('Pin', self.new)]
            mo.move_raw_ids = [NS(state='assigned'), NS(state=state)]
            if state == 'assigned':
                self.assertEqual(action(wizard)['res_id'], 37)
                wizard.unlink.assert_called_once()
                wizard.unlink.reset_mock()
            else:
                with self.assertRaises(ValueError):
                    action(wizard)
                wizard.unlink.assert_not_called()
        mo.button_mark_done.assert_not_called()
        line.write.assert_not_called()

    def test_standard_preview_ignores_custom_layout(self):
        layout = method('models/res_partner.py','_ribbon_acquisition_layout')
        person = MagicMock(RACK_COLUMNS=3)
        person._custom_ribbon_rows.return_value = [9]
        person._rm_layout_entries.return_value.sorted.return_value = [4, 3, 2, 1]
        self.assertEqual(layout(person), [[9]])
        self.assertEqual(layout(person, standard=True), [[1], [2, 3, 4]])
        person._custom_ribbon_rows.assert_called_once()
