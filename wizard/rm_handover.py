from odoo import _, api, fields, models
from odoo.exceptions import UserError


class Handover(models.TransientModel):
    _name = 'rm.handover'
    _description = 'Record rack recipient'
    picking_ids = fields.Many2many('stock.picking', required=True)
    kind = fields.Selection(
        [
            ('self', 'Personnel'),
            ('rep', 'Representative'),
            ('unit', 'Unit representative'),
            ('courier', 'Courier'),
        ],
        required=True,
    )
    contact_id = fields.Many2one('res.partner')
    name = fields.Char()
    mobile = fields.Char()
    rank = fields.Char()
    bp = fields.Char(string='BP / ID')
    relationship = fields.Char(string='Relationship or designation')
    workplace = fields.Char()
    notes = fields.Text()
    sign = fields.Binary(string='Recipient signature')
    item_ids = fields.One2many('rm.handover.item', 'wizard_id', string='Quantities to Deliver')

    def _contact_values(self, p):
        return dict(
            name=p.name,
            mobile=p.mobile or p.phone,
            rank=p.rank_id.name,
            bp=p.id_number,
            workplace=p.current_workplace.name,
        )

    @api.onchange('contact_id')
    def _contact(self):
        self.update(self._contact_values(self.contact_id))

    @api.onchange('kind')
    def _reset(self):
        people = self.picking_ids.move_ids.rm_order_line_id.person_id
        self.contact_id = people if self.kind == 'self' and len(people) == 1 else False
        self.sign = False
        self.relationship = False
        self._contact()

    def action_deliver(self):
        self.ensure_one()
        self.check_access('read')
        picks = self.picking_ids
        if self.item_ids:
            if any(item.move_id.picking_id not in picks for item in self.item_ids):
                raise UserError(_('Review the selected delivery quantities.'))
            picks = self.item_ids.filtered(lambda item: item.quantity > 0).move_id.picking_id
            if not picks:
                raise UserError(_('Enter at least one quantity to deliver.'))
        picks.check_access('write')
        orders = picks.move_ids.rm_order_line_id.order_id
        if len(orders) != 1 or orders.company_id not in self.env.companies:
            raise UserError(_('Review the delivery order and company.'))
        orders.check_access('read')
        orders._rm_control_lock()
        picks.invalidate_recordset()
        if (
            orders.state != 'sale'
            or not (self.name or '').strip()
            or (self.kind != 'self' and not (self.mobile or '').strip())
        ):
            raise UserError(_('Check the order and enter a recipient name and representative mobile number.'))
        if self.kind == 'self' and (
            not self.contact_id or picks.move_ids.rm_order_line_id.person_id != self.contact_id
        ):
            raise UserError(_('Select Representative when collecting for other personnel.'))
        for pick in picks:
            pick._rm_sign_delivery(self)
        return {'type': 'ir.actions.act_window_close'}


class HandoverItem(models.TransientModel):
    _name = 'rm.handover.item'
    _description = 'Rack handover quantity'
    wizard_id = fields.Many2one('rm.handover', required=True, ondelete='cascade')
    move_id = fields.Many2one('stock.move', required=True, readonly=True, ondelete='cascade')
    person_id = fields.Many2one(related='move_id.rm_order_line_id.person_id', readonly=True)
    product_id = fields.Many2one(related='move_id.product_id', readonly=True)
    ordered = fields.Float(related='move_id.product_uom_qty', readonly=True)
    reserved = fields.Float(related='move_id.quantity', readonly=True)
    quantity = fields.Integer(string='Deliver Now')
