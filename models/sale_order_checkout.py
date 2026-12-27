from odoo import api, fields, models

from ..tools.checkout import ACCESS


class Sale(models.Model):
    _inherit = 'sale.order'
    rm_handover_ids = fields.Many2many('stock.picking', compute='_rm_handover_history', groups=ACCESS)

    @api.depends('picking_ids.rm_received_by')
    def _rm_handover_history(self):
        for order in self:
            order.rm_handover_ids = order.picking_ids.filtered('rm_received_by')

    def action_rm_receipts(self):
        self.ensure_one()
        self.check_access('read')
        return self.rm_handover_ids.action_rm_receipt()
