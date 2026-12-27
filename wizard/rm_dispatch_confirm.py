from odoo import _, api, fields, models
from odoo.exceptions import UserError

from ..tools.production import RackMaterialShortage


class ControlDispatch(models.TransientModel):
    _name = 'rm.dispatch.confirm'
    _description = 'Confirm manufacturing and delivery'

    picking_id = fields.Many2one('stock.picking', required=True, readonly=True)
    production_ids = fields.Many2many('mrp.production', compute='_compute_orders')

    @api.depends('picking_id')
    def _compute_orders(self):
        for w in self:
            w.production_ids = w.picking_id._rm_control_lines().rm_production_ids.filtered(
                lambda m: m.state not in ('cancel', 'done')
            )

    def _complete(self, deliver, review=None, force=False):
        self.ensure_one()
        self.check_access('read')
        picking = self.picking_id
        picking.check_access('write')
        lines = picking._rm_control_lines()
        order = lines.order_id
        if len(order) != 1:
            raise UserError(_('Delivery has changed. Refresh and try again.'))
        order._rm_checked()
        order._rm_control_lock()
        lines._rm_require_role('production')
        lines._rm_require_role('delivery')
        if picking not in order._rm_dispatches() or not self.production_ids or order.state != 'sale':
            raise UserError(_('Delivery has changed. Refresh and try again.'))
        active = picking.move_ids.filtered(lambda move: move.state not in ('cancel', 'done'))
        if any(not move.rm_order_line_id or move.sale_line_id != move.rm_order_line_id for move in active):
            raise UserError(_('Review mixed deliveries in Inventory.'))
        operation = 'both' if deliver else 'finish'
        mos = self.production_ids
        if review:
            review._check_selection(order, mos, operation, picking=picking)
        try:
            # Roll back supporting MOs as well as the parent on a shortage.
            with self.env.cr.savepoint():
                order._rm_complete_checked(mos, review.approval if review and force else None)
        except RackMaterialShortage:
            return self.env['rm.control.shortage']._open(order, mos, operation, picking=picking)
        if deliver:
            return picking._rm_handover_prompt()
        picking.message_post(body=_('Manufacturing completed.'))
        return {'type': 'ir.actions.client', 'tag': 'soft_reload'}

    def action_finish(self):
        return self._complete(False)

    def action_both(self):
        return self._complete(True)
