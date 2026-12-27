from odoo import models

from ..tools.point_rates import invalidate_estimates


class DecorationRates(models.Model):
    _inherit = 'rm.decoration'

    def write(self, vals):
        result = super().write(vals)
        if 'is_ribbon' in vals or 'is_medal' in vals:
            invalidate_estimates(self.env)
        return result
