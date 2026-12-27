from odoo import _, api, fields, models
from odoo.exceptions import ValidationError


class RackAccessory(models.Model):
    _name = 'rm.rack.accessory'
    _description = 'Rack Backing or Pin Option'
    _check_company_auto = True
    _order = 'kind, name'

    name = fields.Char(required=True)
    active = fields.Boolean(default=True)
    kind = fields.Selection([('backing', 'Backing'), ('pin', 'Pin')], required=True)
    company_id = fields.Many2one('res.company', default=lambda self: self.env.company, required=True)
    product_id = fields.Many2one('product.product', required=True, check_company=True)
    quantity = fields.Float(
        default=1, required=True, help='Quantity per rack when no replacement products are specified.'
    )
    replaces_product_ids = fields.Many2many(
        'product.product',
        string='Replace Standard Materials',
        check_company=True,
        help='Replace these BOM products in their existing quantities. Their UoM category must match the selected product.',
    )
    price_extra = fields.Float(
        string='Price Adjustment per Rack',
        help='Additional selling price relative to the standard rack, in company currency.',
    )

    @api.constrains('quantity', 'product_id', 'replaces_product_ids')
    def _check_option(self):
        for option in self:
            if option.quantity <= 0 or not option.product_id.is_storable:
                raise ValidationError(_('Use a tracked inventory product and a positive quantity.'))
            if any(
                p.uom_id.category_id != option.product_id.uom_id.category_id
                for p in option.replaces_product_ids
            ):
                raise ValidationError(_('Replacement materials must have compatible units of measure.'))
