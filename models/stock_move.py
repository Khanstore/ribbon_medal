from odoo import _, fields, models
from odoo.exceptions import UserError


class StockMove(models.Model):
    _inherit = 'stock.move'
    rm_order_line_id = fields.Many2one('sale.order.line', index=True, copy=False, check_company=True)

    def _rm_reserve_on_confirmation(self):
        # Delivery creation is shared with bulk orders. Assign stock-only demand first.
        candidates = self.filtered(
            lambda m: (
                m.state in ('waiting', 'confirmed', 'partially_available', 'assigned')
                and m.rm_order_line_id
                and m.sale_line_id == m.rm_order_line_id
                and not m.rm_order_line_id.rm_started
                and m.rm_order_line_id.rm_supply_mode != 'manufacture'
            )
        )
        for mode in ('stock', 'mixed'):
            moves = candidates.filtered(lambda m: m.rm_order_line_id.rm_supply_mode == mode)
            if not moves:
                continue
            deposits = moves.filtered(lambda m: m.rm_order_line_id._rm_deposit_quantities())
            if deposits and mode == 'stock':
                raise UserError(_('Select a manufacturing option for customer-supplied medals.'))
            moves -= deposits
            if not moves:
                continue
            for move in moves:
                line = move.rm_order_line_id
                if (
                    not move.product_id.is_storable
                    or move.product_id != line.product_id
                    or move.product_id.id != line.rm_snapshot['tree']['product']
                ):
                    raise UserError(_('Check inventory tracking and the confirmed design for %s.', line.name))
            lines = moves.rm_order_line_id
            lines._rm_write_control({'rm_started': True})
            moves._action_assign()
            short = moves.filtered(lambda m: m.state != 'assigned')
            if mode == 'mixed' and short:
                # Retain the reservation but allow Start Production for the remainder.
                short.rm_order_line_id._rm_write_control({'rm_started': False})
            if short:
                reserved = sum(moves.mapped('quantity'))
                missing = sum(moves.mapped('product_uom_qty')) - reserved
                message = _(
                    'Racks reserved: %(qty)g. Still needed: %(missing)g. ', qty=reserved, missing=missing
                )
                message += (
                    _('Check Availability on the delivery after restocking.')
                    if mode == 'stock'
                    else _('Start production for the remaining quantity.')
                )
                lines.order_id.message_post(body=message)
                self.env['bus.bus']._sendone(
                    self.env.user.partner_id,
                    'simple_notification',
                    {'title': lines.order_id.name, 'message': message, 'type': 'warning', 'sticky': True},
                )

    def _action_assign(self, force_qty=False):
        allowed = self.filtered(lambda move: not move.rm_order_line_id or move.rm_order_line_id.rm_started)
        # A pooled manufacture-only delivery must not take unrelated available
        # stock before its own output exists; supporting raw moves are unaffected.
        allowed = allowed.filtered(lambda m: not (
            m.rm_order_line_id.rm_pool_managed and m.sale_line_id == m.rm_order_line_id
            and (m.rm_order_line_id.rm_supply_mode == 'manufacture'
                 or m.rm_order_line_id._rm_deposit_quantities())
            and not m.move_orig_ids.filtered(lambda origin: origin.state == 'done')
        ))
        if allowed:
            return super(StockMove, allowed)._action_assign(force_qty=force_qty)
        return None

    def _adjust_procure_method(self, picking_type_code=False):
        racks = self.filtered('rm_order_line_id')
        racks.write({'procure_method': 'make_to_stock'})
        ordinary = self - racks
        if ordinary:
            return super(StockMove, ordinary)._adjust_procure_method(picking_type_code)

    def _trigger_scheduler(self):
        ordinary = self.filtered(lambda move: not move.rm_order_line_id)
        if ordinary:
            return super(StockMove, ordinary)._trigger_scheduler()

    def _split(self, qty, *args, **kwargs):
        values = super()._split(qty, *args, **kwargs)
        if self.rm_order_line_id:
            for val in values:
                val['rm_order_line_id'] = self.rm_order_line_id.id
        return values
