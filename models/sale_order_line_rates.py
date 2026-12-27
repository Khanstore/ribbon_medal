from odoo import models


class RackSalesPrice(models.Model):
    _inherit = 'sale.order.line'

    def _compute_price_unit(self):
        # The wizard or bulk workflow supplies the accepted rate for managed lines.
        ordinary = self.filtered(lambda line: not line.rack_type)
        if ordinary:
            super(RackSalesPrice, ordinary)._compute_price_unit()

    def _compute_discount(self):
        ordinary = self.filtered(lambda line: not line.rack_type)
        if ordinary:
            super(RackSalesPrice, ordinary)._compute_discount()
