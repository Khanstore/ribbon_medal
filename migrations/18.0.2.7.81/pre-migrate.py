"""Keep the original item if its stock, cost or commercial history uses pieces."""
from odoo import SUPERUSER_ID, api


def migrate(cr, version):
    if not version:
        return
    env = api.Environment(cr, SUPERUSER_ID, {'active_test': False})
    gum = env.ref('ribbon_medal.product_set_gum', raise_if_not_found=False)
    if not gum or gum.uom_id == env.ref('uom.product_uom_gram'):
        return
    variants = gum.product_variant_ids
    used = any(env[model].search_count([('product_id', 'in', variants.ids)], limit=1)
               for model in ('stock.move', 'stock.quant', 'sale.order.line',
                             'account.move.line', 'purchase.order.line')
               if model in env)
    if used or any(variants.mapped('standard_price')) or len(variants) != 1:
        # The XML loader can now create a fresh gram product under the original ID.
        ref = env['ir.model.data'].search([
            ('module', '=', 'ribbon_medal'), ('name', '=', 'product_set_gum')])
        ref.write({'name': 'product_set_gum_legacy_81', 'noupdate': True})
        env.registry.clear_cache()
