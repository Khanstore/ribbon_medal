from math import isfinite

from odoo import _, api, fields, models
from odoo.exceptions import UserError
from odoo.tools.float_utils import float_compare, float_is_zero

from ..tools.reservation import OPEN_STATES
from ..tools.reservation_math import recipe_node, replacement_quantity


class ReservationTransfer(models.TransientModel):
    _name = 'rm.reservation.transfer'
    _description = 'Transfer Rack Reservation and Replace'

    source_move_id = fields.Many2one('stock.move', required=True, readonly=True)
    source_order_id = fields.Many2one('sale.order', compute='_compute_source')
    source_person_id = fields.Many2one('res.partner', compute='_compute_source')
    target_line_id = fields.Many2one('sale.order.line', required=True, readonly=True)
    target_order_id = fields.Many2one(related='target_line_id.order_id')
    target_person_id = fields.Many2one(related='target_line_id.person_id')
    product_id = fields.Many2one(related='source_move_id.product_id')
    uom_id = fields.Many2one(related='source_move_id.product_id.uom_id')
    quantity = fields.Float(string='Quantity to Transfer', required=True, default=1)
    target_move_id = fields.Many2one(
        'stock.move', string='Receiving Delivery / Component Move', domain="[('id', 'in', target_move_ids)]"
    )
    target_move_ids = fields.Many2many('stock.move', compute='_compute_target_moves')
    completed = fields.Boolean(readonly=True)

    def write(self, vals):
        if 'completed' in vals:
            raise UserError(_('Completion is managed by Transfer and Replace.'))
        return super().write(vals)

    @api.depends('source_move_id')
    def _compute_source(self):
        for wizard in self:
            line = wizard.source_move_id.rm_order_line_id or wizard.source_move_id.sale_line_id
            wizard.source_order_id = line.order_id
            wizard.source_person_id = line.person_id

    @api.depends('target_line_id', 'source_move_id')
    def _compute_target_moves(self):
        for wizard in self:
            wizard.target_move_ids = wizard._candidate_moves()

    def _candidate_moves(self):
        line = self.target_line_id
        return line.rm_move_ids.filtered(
            lambda m: (
                m.product_id == self.product_id
                and m.state in OPEN_STATES
                and not m.picked
                and (m.sale_line_id == line or m.raw_material_production_id)
            )
        )

    def action_transfer(self):
        self.ensure_one()
        self.check_access_rights('write')
        self.check_access_rule('write')
        source = self.source_move_id
        source.check_access_rights('write')
        source.check_access_rule('write')
        target_line = self.target_line_id
        source_line = source.rm_order_line_id or source.sale_line_id
        lines = source_line | target_line
        lines._rm_require_role('sales')
        lines._rm_require_role('production')
        lines._rm_lock()
        self.env.cr.execute('SELECT id FROM rm_reservation_transfer WHERE id = %s FOR UPDATE', [self.id])
        self.invalidate_recordset()
        if self.completed:
            return {'type': 'ir.actions.act_window_close'}
        if not source_line or source_line == target_line:
            raise UserError(_('Choose a reservation belonging to another rack order line.'))
        if any(line.order_id.state != 'sale' or line.rm_cancelled or not line.rack_type for line in lines):
            raise UserError(_('Both rack lines must belong to active confirmed orders.'))
        if not source_line.rm_started:
            raise UserError(_('Start fulfillment on the original rack line before transferring its stock.'))
        if (
            source.company_id != target_line.company_id
            or source_line.order_id.warehouse_id != target_line.order_id.warehouse_id
        ):
            raise UserError(_('Reservations can only be transferred within the same company and warehouse.'))
        product = self.product_id
        rounding = product.uom_id.rounding
        qty = self.quantity
        if not isfinite(qty) or float_compare(qty, 0, precision_rounding=rounding) <= 0:
            raise UserError(_('Enter a positive finite transfer quantity.'))
        if not product.is_storable:
            raise UserError(_('This product must have inventory tracking enabled.'))
        if source.raw_material_production_id.rm_batch_line_ids:
            raise UserError(
                _(
                    'This component is reserved for a shared production batch. Open the batch MO to review its allocations before transferring.'
                )
            )
        # An unstarted finished rack can receive stock without first creating a redundant MO.
        starting = not target_line.rm_started
        if starting:
            if product != target_line.product_id:
                raise UserError(
                    _('Start production for the receiving order first to create its component demand.')
                )
            if target_line._rm_deposit_quantities():
                raise UserError(_('Customer-supplied medals require the dedicated manufacturing workflow.'))
            target_line._rm_freeze_design()
            if target_line.product_id != product:
                raise UserError(_('The final backing/pin configuration does not match this reserved rack.'))
            target_line._rm_ensure_delivery()
            target_line._rm_write_control({'rm_started': True, 'rm_supply_mode': 'mixed'})
        candidates = self._candidate_moves()
        target = self.target_move_id or (candidates if len(candidates) == 1 else self.env['stock.move'])
        if not target or target not in candidates:
            raise UserError(
                _('Select the receiving component move, or start its production to create the demand.')
            )
        moves = source | target
        moves.check_access_rights('write')
        moves.check_access_rule('write')
        moves.flush_recordset()
        self.env.cr.execute(
            'SELECT id FROM stock_move WHERE id IN %s ORDER BY id FOR UPDATE', [tuple(sorted(moves.ids))]
        )
        moves.invalidate_recordset()
        if any(m.state not in OPEN_STATES or m.picked for m in moves):
            raise UserError(_('Stock was picked, completed or cancelled. Refresh the reservations.'))
        if target.raw_material_production_id.rm_batch_line_ids:
            raise UserError(
                _('Choose an individual receiving component move, not a shared batch allocation.')
            )
        if target.move_orig_ids.filtered(lambda m: m.state not in ('done', 'cancel')):
            raise UserError(
                _(
                    'The receiving move already has incoming production. Review or cancel that production through its rack line before transferring, to avoid producing twice.'
                )
            )
        if source.location_id != target.location_id or source.product_id != target.product_id:
            raise UserError(_('The product and source stock location must match.'))
        need = target.product_uom._compute_quantity(
            target.product_uom_qty - target.quantity, product.uom_id, round=False
        )
        reserved = source.product_uom._compute_quantity(source.quantity, product.uom_id, round=False)
        if float_compare(qty, min(need, reserved), precision_rounding=rounding) > 0:
            raise UserError(
                _(
                    'The transfer exceeds the source reservation or receiving shortage. Refresh and reduce the quantity.'
                )
            )
        node = recipe_node(source_line._rm_tree_for_quantity(), product.id)
        if not node or not node.get('children'):
            raise UserError(
                _(
                    'No frozen manufacturing recipe exists for this reserved product. Review the original rack first.'
                )
            )
        # Do not disturb an already consumed lot/package or customer-owned stock.
        move_lines = source.move_line_ids.sorted('id')
        move_lines.check_access_rights('write')
        move_lines.check_access_rule('write')
        if move_lines:
            move_lines.flush_recordset()
            self.env.cr.execute(
                'SELECT id FROM stock_move_line WHERE id IN %s ORDER BY id FOR UPDATE',
                [tuple(move_lines.ids)],
            )
            move_lines.invalidate_recordset()
        if any(ml.picked or ml.owner_id or ml.package_id or ml.result_package_id for ml in move_lines):
            raise UserError(_('Picked, packaged or customer-owned stock needs manual warehouse review.'))
        old_missing = source.product_uom._compute_quantity(
            max(0, source.product_uom_qty - source.quantity), product.uom_id, round=False
        )
        incoming = source.move_orig_ids.filtered(
            lambda m: m.state not in ('done', 'cancel') and m.product_id == product
        )
        if incoming.filtered(lambda m: not m.production_id):
            raise UserError(
                _('Review the incoming transfer supplying this reservation before reallocating it.')
            )
        supply = sum(
            m.product_uom._compute_quantity(m.product_uom_qty, product.uom_id, round=False) for m in incoming
        )
        # Only exclusively linked supply can cover this source move.
        if any(m.move_dest_ids.filtered(lambda d: d.state != 'cancel') != source for m in incoming):
            raise UserError(
                _(
                    'Incoming production supplies several demands. Review that production batch before transferring.'
                )
            )
        replacement_qty = replacement_quantity(qty, old_missing, supply)
        remaining = qty
        for ml in move_lines:
            available = ml.product_uom_id._compute_quantity(ml.quantity, product.uom_id, round=False)
            take = min(remaining, available)
            if float_is_zero(take, precision_rounding=rounding):
                continue
            line_qty = product.uom_id._compute_quantity(take, ml.product_uom_id, round=False)
            vals = {
                'move_id': target.id,
                'picking_id': target.picking_id.id,
                'product_id': product.id,
                'product_uom_id': ml.product_uom_id.id,
                'location_id': ml.location_id.id,
                'location_dest_id': target.location_dest_id.id,
                'lot_id': ml.lot_id.id,
                'quantity': line_qty,
                'company_id': target.company_id.id,
            }
            ml.write({'quantity': ml.quantity - line_qty})
            self.env['stock.move.line'].create(vals)
            remaining -= take
            if float_is_zero(remaining, precision_rounding=rounding):
                break
        if not float_is_zero(remaining, precision_rounding=rounding):
            raise UserError(_('The reservation changed. No transfer was applied; refresh and retry.'))
        moves._recompute_state()
        replacement = self.env['mrp.production']
        if not float_is_zero(replacement_qty, precision_rounding=rounding):
            replacement = source_line._rm_manufacture_tree(node, replacement_qty, source)
            if not replacement:
                raise UserError(
                    _('Replacement production could not be created. The transfer was rolled back.')
                )
        if source_line.rm_supply_mode == 'stock':
            source_line._rm_write_control({'rm_supply_mode': 'mixed'})
        if starting:
            target._action_assign()
            shortage = max(0, target.product_uom_qty - target.quantity)
            if shortage:
                target_line._rm_manufacture_tree(target_line._rm_tree_for_quantity(), shortage, target)
        body = _(
            'Transferred %(qty)g %(unit)s of %(product)s from %(source)s to %(target)s. Replacement: %(replacement)s.',
            qty=qty,
            unit=product.uom_id.display_name,
            product=product.display_name,
            source=source_line.order_id.name,
            target=target_line.order_id.name,
            replacement=replacement.display_name if replacement else _('Existing incoming production'),
        )
        for order in lines.order_id:
            order.message_post(body=body)
        super(ReservationTransfer, self).write({'completed': True})
        return {'type': 'ir.actions.act_window_close'}
