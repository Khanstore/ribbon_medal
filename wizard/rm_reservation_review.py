from odoo import _, api, fields, models
from odoo.exceptions import UserError

from ..tools.reservation import OPEN_STATES


class ReservationReview(models.TransientModel):
    _name = 'rm.reservation.review'
    _description = 'Rack Stock Reservations'

    product_id = fields.Many2one('product.product', required=True, readonly=True)
    warehouse_id = fields.Many2one('stock.warehouse', required=True, readonly=True)
    company_id = fields.Many2one(related='warehouse_id.company_id')
    target_line_id = fields.Many2one('sale.order.line', readonly=True)
    reservation_ids = fields.One2many('rm.reservation.entry', 'wizard_id', readonly=True)

    def _open(self):
        return {
            'type': 'ir.actions.act_window',
            'name': _('Reservation Details'),
            'res_model': self._name,
            'res_id': self.id,
            'view_mode': 'form',
            'target': 'new',
        }

    def _refresh(self):
        self.ensure_one()
        self.warehouse_id.check_access_rights('read')
        self.warehouse_id.check_access_rule('read')
        if self.company_id not in self.env.companies:
            raise UserError(_('Select the reservation company first.'))
        moves = self.env['stock.move'].search(
            [
                ('company_id', '=', self.company_id.id),
                ('product_id', '=', self.product_id.id),
                ('location_id', 'child_of', self.warehouse_id.lot_stock_id.id),
                ('state', 'in', OPEN_STATES),
                ('quantity', '>', 0),
            ]
        )
        self.reservation_ids.unlink()
        self.env['rm.reservation.entry'].create(
            [{'wizard_id': self.id, 'move_id': move.id} for move in moves]
        )

    def action_refresh(self):
        self._refresh()
        return self._open()


class ReservationEntry(models.TransientModel):
    _name = 'rm.reservation.entry'
    _description = 'Reserved Rack Stock Entry'

    wizard_id = fields.Many2one('rm.reservation.review', required=True, ondelete='cascade')
    move_id = fields.Many2one('stock.move', required=True, readonly=True)
    order_id = fields.Many2one('sale.order', compute='_compute_details')
    person_id = fields.Many2one('res.partner', compute='_compute_details')
    customer_id = fields.Many2one('res.partner', compute='_compute_details')
    production_id = fields.Many2one(related='move_id.raw_material_production_id')
    picking_id = fields.Many2one(related='move_id.picking_id')
    quantity = fields.Float(related='move_id.quantity', string='Reserved Qty')
    uom_id = fields.Many2one(related='move_id.product_uom')
    due_date = fields.Datetime(related='move_id.date_deadline')
    batch_orders = fields.Char(compute='_compute_details', string='Batch Orders')
    picked = fields.Boolean(related='move_id.picked')

    @api.depends('move_id')
    def _compute_details(self):
        for entry in self:
            move = entry.move_id
            line = (
                move.rm_order_line_id or move.sale_line_id or move.raw_material_production_id.rm_order_line_id
            )
            entry.order_id = line.order_id
            entry.person_id = line.person_id
            entry.customer_id = line.order_id.partner_id
            entry.batch_orders = ', '.join(
                move.raw_material_production_id.rm_batch_line_ids.order_id.mapped('name')
            )

    def action_open_order(self):
        self.ensure_one()
        if not self.order_id:
            raise UserError(
                _(
                    'This reservation is not linked to a sale order. Open its stock move or manufacturing order.'
                )
            )
        self.order_id.check_access_rights('read')
        self.order_id.check_access_rule('read')
        return {
            'type': 'ir.actions.act_window',
            'res_model': 'sale.order',
            'res_id': self.order_id.id,
            'view_mode': 'form',
            'target': 'new',
        }

    def action_open_production(self):
        self.ensure_one()
        record = self.production_id
        if not record:
            raise UserError(_('No manufacturing order is linked to this reservation.'))
        record.check_access_rights('read')
        record.check_access_rule('read')
        return {
            'type': 'ir.actions.act_window',
            'res_model': record._name,
            'res_id': record.id,
            'view_mode': 'form',
            'target': 'new',
        }

    def action_open_delivery(self):
        self.ensure_one()
        record = self.picking_id
        if not record:
            raise UserError(_('No transfer is linked to this reservation.'))
        record.check_access_rights('read')
        record.check_access_rule('read')
        return {
            'type': 'ir.actions.act_window',
            'res_model': record._name,
            'res_id': record.id,
            'view_mode': 'form',
            'target': 'new',
        }

    def action_prepare_transfer(self):
        self.ensure_one()
        review = self.wizard_id
        line = review.target_line_id
        if not line or line.order_id.state != 'sale':
            raise UserError(
                _(
                    'Apply the rack and confirm this order first. Then reopen Configure Rack to transfer a reservation.'
                )
            )
        wizard = self.env['rm.reservation.transfer'].create(
            {'source_move_id': self.move_id.id, 'target_line_id': line.id, 'quantity': 1}
        )
        return {
            'type': 'ir.actions.act_window',
            'name': _('Use for This Order and Replace'),
            'res_model': wizard._name,
            'res_id': wizard.id,
            'view_mode': 'form',
            'target': 'new',
        }
