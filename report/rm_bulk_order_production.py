from odoo import _, models
from odoo.exceptions import UserError


class RibbonBulkOrder(models.Model):
    _inherit = 'rm.bulk.order'

    def action_print_rm_production_list(self):
        self.ensure_one()
        self.check_access('read')
        if not self._rm_confirmed_report_orders():
            raise UserError(_('Confirm a rack quotation before printing the production list.'))
        return self.env.ref('ribbon_medal.action_report_rm_bulk_production_list').report_action(self)

    def _rm_confirmed_report_orders(self):
        self.ensure_one()
        return (self.sale_order_id | self.quotation_ids).filtered(
            lambda order: (
                order.state == 'sale'
                and order.order_line.filtered(
                    lambda line: (
                        line.rm_bulk_line_id.bulk_id == self
                        and line.rack_type
                        and not line.rm_cancelled
                        and line.rm_snapshot
                    )
                )
            )
        )
