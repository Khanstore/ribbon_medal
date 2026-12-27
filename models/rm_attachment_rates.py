from math import isfinite

from odoo import _, api, fields, models
from odoo.exceptions import ValidationError

from ..tools.point_rates import (
    invalidate_estimates,
)


class AttachmentRate(models.Model):
    _inherit = 'rm.attachment'

    rm_device_rate = fields.Float('Attachment rate', company_dependent=True)
    rate_currency_id = fields.Many2one('res.currency', compute='_compute_rate_currency')

    @api.depends_context('company')
    def _compute_rate_currency(self):
        for rec in self:
            rec.rate_currency_id = self.env.company.currency_id

    @api.constrains('rm_device_rate')
    def _check_device_rate(self):
        for rec in self:
            if not isfinite(rec.rm_device_rate) or rec.rm_device_rate < 0:
                raise ValidationError(_('Attachment rates must be finite and nonnegative.'))

    def write(self, vals):
        result = super().write(vals)
        if 'rm_device_rate' in vals:
            invalidate_estimates(self.env)
        return result
