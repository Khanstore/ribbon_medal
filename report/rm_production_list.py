from odoo import api, models


class ProductionListReport(models.AbstractModel):
    _name = 'report.ribbon_medal.report_rm_production_list'
    _description = 'Rack Production and Materials Report'

    @api.model
    def _get_report_values(self, docids, data=None):
        orders = self.env['sale.order'].browse(docids).exists()
        return {'pages': [order._rm_production_page(order.order_line) for order in orders]}
