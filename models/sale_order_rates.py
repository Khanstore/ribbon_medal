from odoo import models


class RackSalesOrder(models.Model):
    _inherit = 'sale.order'

    def _get_update_prices_lines(self):
        return super()._get_update_prices_lines().filtered(lambda line: not line.rack_type)
