from odoo import api, models


class BulkProductionListReport(models.AbstractModel):
    _name = 'report.ribbon_medal.report_rm_bulk_production_list'
    _description = 'Bulk Rack Production and Materials Report'

    @api.model
    def _get_report_values(self, docids, data=None):
        bulks = self.env['rm.bulk.order'].browse(docids).exists()
        bulks.check_access('read')
        return {
            'pages': [
                order._rm_production_page(
                    bulk.line_ids.sale_line_ids.filtered(lambda line: line.order_id == order), bulk
                )
                for bulk in bulks
                for order in bulk._rm_confirmed_report_orders()
            ]
        }
