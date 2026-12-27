from odoo import fields, models

# A production is only safe to fold extra quantity into while it's still
# purely "pending" - confirmed but nothing has actually been consumed or
# produced against it yet. Once it's in progress, leave it alone and raise
# a separate MO instead.


class ProductProduct(models.Model):
    _inherit = 'product.product'

    rm_catalog_ribbon_rack_ids = fields.One2many('rm.rack.product', 'product_id')
    rm_catalog_medal_rack_ids = fields.One2many('rm.medal.rack', 'product_id')
    rm_catalog_rack_line_ids = fields.One2many('rm.rack.line', 'product_id')
    rm_catalog_medal_part_ids = fields.One2many('rm.medal.part', 'product_id')
