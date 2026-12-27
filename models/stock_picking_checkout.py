from odoo import _, api, fields, models, Command
from odoo.exceptions import AccessError, UserError

from ..tools.checkout import ACCESS


class Picking(models.Model):
    _inherit = 'stock.picking'
    rm_handover = fields.Json(readonly=True, copy=False, groups=ACCESS)
    rm_received_by = fields.Char(readonly=True, copy=False, groups=ACCESS)
    rm_signature = fields.Binary(readonly=True, copy=False, groups=ACCESS, attachment=False)
    rm_receiver_summary = fields.Text(compute='_receiver_summary', groups=ACCESS)

    @api.depends('rm_handover')
    def _receiver_summary(self):
        for pick in self:
            data = pick.rm_handover or {}
            pick.rm_receiver_summary = '\n'.join(
                '%s · %s' % (key, value) for key, value in data.items() if value
            )

    @api.model_create_multi
    def create(self, vals_list):
        if any(any(v.get(k) for k in ('rm_handover', 'rm_received_by', 'rm_signature')) for v in vals_list):
            raise AccessError(_('Use the rack handover form.'))
        return super().create(vals_list)

    def write(self, vals):
        if {'rm_handover', 'rm_received_by', 'rm_signature'}.intersection(vals):
            raise AccessError(_('Handover details are saved during delivery.'))
        return super().write(vals)

    def button_validate(self):
        racks = self.filtered(lambda p: p.picking_type_code == 'outgoing' and p._rm_control_lines())
        if not racks:
            return super().button_validate()
        if len(racks) != len(self):
            raise UserError(_('Validate other transfers separately from rack deliveries.'))
        return self._rm_handover_prompt()

    def _rm_handover_prompt(self):
        self.check_access('write')
        lines = self.mapped('move_ids').filtered(lambda m: m.state not in ('done', 'cancel')).rm_order_line_id
        lines._rm_require_role('delivery')
        if not self or len(lines.order_id) != 1:
            raise UserError(_('Select started rack deliveries for a single order.'))
        people = lines.person_id
        contact = people if len(people) == 1 else lines.order_id.partner_id
        vals = dict(picking_ids=[(6, 0, self.ids)], kind='self' if len(people) == 1 else 'unit')
        if len(people) == 1:
            vals.update(self.env['rm.handover']._contact_values(contact), contact_id=contact.id)
        self.action_assign()
        active = self.move_ids.filtered(lambda m: m.state not in ('done', 'cancel'))
        if any(not m.rm_order_line_id or m.sale_line_id != m.rm_order_line_id for m in active):
            raise UserError(_('Review mixed deliveries in Inventory.'))
        vals['item_ids'] = [Command.create({'move_id': m.id, 'quantity': m.quantity if m.rm_order_line_id.rm_started else 0}) for m in active]
        row = self.env['rm.handover'].create(vals)
        return dict(
            type='ir.actions.act_window',
            res_model=row._name,
            res_id=row.id,
            target='new',
            name=_('Who received the racks?'),
            views=[(False, 'form')],
        )

    def _rm_sign_delivery(self, wizard):
        self.ensure_one()
        self.check_access('write')
        lines = self._rm_control_lines()
        lines._rm_require_role('delivery')
        if (
            self.state in ('cancel', 'done')
            or self.picking_type_code != 'outgoing'
            or not lines
            or self.rm_handover
        ):
            raise UserError(_('This rack delivery is no longer available.'))
        active = self.move_ids.filtered(lambda move: move.state not in ('done', 'cancel'))
        if any(not move.rm_order_line_id or move.sale_line_id != move.rm_order_line_id for move in active):
            raise UserError(_('Review mixed deliveries in Inventory.'))
        if self._rm_related_productions():
            raise UserError(_('Finish legacy rack manufacturing before delivery.'))
        items = wizard.item_ids.filtered(lambda item: item.move_id.picking_id == self)
        if items and (items.move_id != active or len(items) != len(active)):
            raise UserError(_('Delivery changed. Reopen the handover.'))
        amounts = {i.move_id.id: i.quantity for i in items} if items else {m.id: m.quantity for m in active}
        partial = False
        for move in active:
            qty = amounts[move.id]
            if qty < 0 or qty != int(qty) or qty > min(move.quantity, move.product_uom_qty) or (
                    qty and not move.rm_order_line_id.rm_started):
                raise UserError(_('Deliver only the reserved whole sets on %s.') % move.product_id.display_name)
            partial |= qty < move.product_uom_qty
        if not any(amounts.values()):
            raise UserError(_('Enter at least one available rack quantity.'))
        if partial and self.picking_type_id.create_backorder == 'never':
            raise UserError(_('Enable backorders on this delivery operation type before partial delivery.'))
        for move in active:
            qty = amounts[move.id]
            if move.product_id.tracking != 'none':
                if qty != move.quantity:
                    raise UserError(_('Select the exact lot or serial quantities in Detailed Operations first.'))
            elif qty != move.quantity:
                move._set_quantity_done(qty)
            move.picked = bool(qty)
        result = self._rm_validate_signed_quantities()
        if self.state != 'done':
            raise UserError(_('Complete the transfer checks before signing.'))
        if partial:
            backorders = self.search([('backorder_id', '=', self.id), ('state', 'not in', ('done', 'cancel'))])
            if not backorders or any(not m.rm_order_line_id for m in backorders.move_ids.filtered(
                    lambda m: m.state not in ('done', 'cancel'))):
                raise UserError(_('Odoo did not retain the rack backorder. Review the delivery operation type.'))
            backorders.action_assign()
        details = {
            'Received by': wizard.name.strip(),
            'Capacity': dict(wizard._fields['kind'].selection)[wizard.kind],
            'Mobile': wizard.mobile,
            'Rank': wizard.rank,
            'BP / ID': wizard.bp,
            'Designation': wizard.relationship,
            'Workplace': wizard.workplace,
            'Notes': wizard.notes,
            'Delivered by': self.env.user.name,
            'User ID': self.env.uid,
            'Contact ID': wizard.contact_id.id,
            'Received UTC': fields.Datetime.to_string(self.date_done),
        }
        super().write(
            {
                'rm_received_by': wizard.name.strip(),
                'rm_handover': details,
                'rm_signature': wizard.with_context(bin_size=False).sign,
            }
        )
        return result

    def action_rm_receipt(self):
        self.check_access('read')
        if any(not p.rm_handover for p in self):
            raise UserError(_('No handover has been recorded.'))
        return self.env.ref('ribbon_medal.rm_receipt_action').report_action(self)
