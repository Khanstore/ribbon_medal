from odoo.tests import TransactionCase, tagged


@tagged('post_install', '-at_install')
class TestRibbonVariant(TransactionCase):

    def test_fits_are_reused_without_extra_templates(self):
        template = self.env.ref('ribbon_medal.product_ribbon_rack')
        warehouse = self.env['stock.warehouse'].search([('company_id', '=', self.env.company.id)], limit=1)
        awards = self.env['rm.prb'].search([
            ('is_ribbon', '=', True), ('ribbon_id', '!=', False), ('attachment_id', '=', False)], limit=4)
        for i in range(2):
            row = self.env['rm.rack.line'].get_or_create(awards[i:i + 2].ids)
            row._ensure_product()
            rack = self.env['rm.rack.product'].get_or_create([row.id])
            if not rack.bom_id:
                rack._build_bom()
            count = self.env['product.template'].search_count([])
            wizard = self.env['rm.ready.stock'].create(dict(
                ribbon_id=rack.id, warehouse_id=warehouse.id, quantity=1))
            fits = {}
            for kind in ('pin', 'velcro', 'pin', 'velcro'):
                wizard.fastening = kind
                tree = wizard._recipe(False)[1]
                product = self.env['product.product'].browse(tree['product'])
                self.assertEqual(template, product.product_tmpl_id)
                self.assertEqual(product, fits.setdefault(kind, product))
                self.assertEqual(wizard._recipe(True)[1]['product'], product.id)
                attrs = product.product_template_attribute_value_ids
                self.assertEqual(set(attrs.attribute_id.mapped('name')), {'Rack Combination', 'Fastening'})
                self.assertIn('Safety Pin' if kind == 'pin' else 'Velcro', attrs.mapped('name'))
            self.assertNotEqual(fits['pin'], fits['velcro'])
            self.assertEqual(count, self.env['product.template'].search_count([]))
            self.env['stock.quant']._update_available_quantity(fits['velcro'], warehouse.lot_stock_id, 3.)
            wizard.fastening = 'pin'
            self.assertIn('Alternative', wizard.fit_table)
            self.assertIn('<b>3</b>', wizard.fit_table)
