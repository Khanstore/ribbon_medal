from math import isfinite

from odoo import _, api, fields, models
from odoo.exceptions import ValidationError

from ..tools.fastening import FASTENINGS


class SaleLine(models.Model):
    _inherit = 'sale.order.line'

    rm_fastening_type = fields.Selection(FASTENINGS, string='Fastening')
    rm_fastening_override = fields.Boolean()
    rm_fastening_product_id = fields.Many2one('product.product', check_company=True, ondelete='restrict')
    rm_fastening_cm = fields.Float()
    rm_fastening_extra = fields.Float()

    @api.constrains(
        'rm_fastening_type',
        'rm_fastening_override',
        'rm_fastening_extra',
        'rm_fastening_product_id',
        'rm_fastening_cm',
        'rm_pin_id',
        'rack_type',
    )
    def _check_fastening(self):
        for line in self.filtered('rm_fastening_type'):
            if line.rack_type != 'ribbon' or line.rm_pin_id:
                raise ValidationError(_('Choose one fastening for a ribbon rack only.'))
            if line.rm_fastening_override:
                if (
                    line.rm_fastening_type != 'velcro'
                    or not isfinite(line.rm_fastening_extra)
                    or line.rm_fastening_extra < 0
                ):
                    raise ValidationError(_('Use a nonnegative surcharge for custom Velcro.'))
                self.env['rm.fastening.rule']._material(
                    'velcro', line.rm_fastening_product_id, line.rm_fastening_cm
                )

    def _rm_fastening_defaults(self):
        self.ensure_one()
        return dict(
            rm_fastening_type=self.rm_fastening_type,
            rm_fastening_override=self.rm_fastening_override,
            rm_fastening_product_id=self.rm_fastening_product_id.id,
            rm_fastening_cm=self.rm_fastening_cm or 12,
            rm_fastening_extra=self.rm_fastening_extra,
        )

    def _rm_fastening_charge(self):
        if not (
            self.rm_fastening_type == 'velcro' and self.rm_fastening_override and self.rm_fastening_extra
        ):
            return 0.0
        return self.company_id.currency_id._convert(
            self.rm_fastening_extra,
            self.currency_id,
            self.company_id,
            fields.Date.to_date(self.order_id.date_order) or fields.Date.context_today(self),
        )
