from odoo import api, SUPERUSER_ID


def migrate(cr, version):
    env = api.Environment(cr, SUPERUSER_ID, {})
    # Update only inventory tracking; preserve user prices, units and other settings.
    for xmlid in ['product_ribbon_kathi', 'product_tunic_medal_rack', 'product_meskit_medal_rack', 'product_medal_set_backing', 'product_ribbon_rack', 'product_set_gum', 'product_rexcin_for_ribbon', 'product_set_packaging_box']:
        product = env.ref('ribbon_medal.' + xmlid, raise_if_not_found=False)
        if product and not product.is_storable:
            product.write({'type': 'consu', 'is_storable': True})
