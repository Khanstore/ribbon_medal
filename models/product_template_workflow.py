from odoo import _, api, fields, models
from odoo.exceptions import ValidationError


class ProductTemplate(models.Model):
    _inherit = 'product.template'

    rm_low_stock_min = fields.Float(string='Rack Low Stock Minimum', default=0)
    rm_configuration_key = fields.Char(index=True, copy=False, readonly=True)

    _sql_constraints = [
        (
            'rm_configuration_key_unique',
            'unique(rm_configuration_key)',
            'This rack configuration already exists.',
        )
    ]

    @api.constrains('rm_low_stock_min')
    def _check_rm_min(self):
        if any(p.rm_low_stock_min < 0 for p in self):
            raise ValidationError(_('The low stock minimum cannot be negative.'))
