# -*- coding: utf-8 -*-
from odoo import _, fields, models
from odoo.exceptions import UserError


class RmSetOrderMoWizard(models.TransientModel):
    _name = 'rm.set.order.mo.wizard'
    _description = 'Generate Manufacturing Order for a Ribbon Rack Set Order'

    order_id = fields.Many2one('rm.set.order', required=True, ondelete='cascade')
    quantity = fields.Float(string='Quantity', default=1.0, required=True)

    def action_confirm(self):
        self.ensure_one()
        if self.quantity <= 0:
            raise UserError(_('Quantity must be greater than zero.'))
        return self.order_id.action_create_mo(quantity=self.quantity)

