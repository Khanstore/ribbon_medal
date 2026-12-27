from odoo import _, api, fields, models
from odoo.exceptions import AccessError, UserError

from ..tools.production import _CompletionPreviewRollback


class ControlShortage(models.TransientModel):
    _name = 'rm.control.shortage'
    _description = 'Review Rack Material Availability'

    order_id = fields.Many2one('sale.order', required=True, readonly=True)
    operation = fields.Selection(
        [('finish', 'Complete Production'), ('both', 'Complete & Deliver')], required=True, readonly=True
    )
    production_ids = fields.Many2many('mrp.production', readonly=True)
    transfer_ids = fields.Many2many('stock.picking', readonly=True)
    details = fields.Text(readonly=True)
    dispatch_picking_id = fields.Many2one('stock.picking', readonly=True, ondelete='cascade')
    approval = fields.Json(readonly=True)
    can_force = fields.Boolean(readonly=True)

    @api.model_create_multi
    def create(self, vals_list):
        raise AccessError(_('Use Complete Production to review missing materials.'))

    @api.model
    def _open(self, order, mos, operation, picking=None):
        ordered = mos._rm_completion_order()
        ordered._rm_check_completion()
        info, limits = [], {}
        blocked = False
        try:
            with self.env.cr.savepoint():
                for mo in ordered:
                    if mo.state == 'draft':
                        mo.action_confirm()
                    mo.action_assign()
                for move in ordered._rm_completion_shortages():
                    mo = move.raw_material_production_id
                    qty = move.product_uom_qty - move.quantity
                    tracked = move.product_id.tracking != 'none'
                    if tracked and not (move.move_orig_ids.production_id & ordered):
                        blocked = True
                    info.append(
                        _(
                            '%(mo)s · %(product)s · Required %(need)g · Reserved %(reserved)g · Short %(short)g %(unit)s',
                            mo=mo.display_name,
                            product=move.product_id.display_name,
                            need=move.product_uom_qty,
                            reserved=move.quantity,
                            short=qty,
                            unit=move.product_uom.display_name,
                        )
                        + (_(' — lot or serial required') if tracked else '')
                    )
                    if not tracked:
                        limits[str(move.id)] = dict(
                            mo=mo.id,
                            product=move.product_id.id,
                            unit=move.product_uom.id,
                            location=move.location_id.id,
                            missing=qty,
                        )
                raise _CompletionPreviewRollback()
        except _CompletionPreviewRollback:
            pass
        if not info:
            raise UserError(
                _('Availability changed during completion. Review the manufacturing orders and retry.')
            )
        wizard = super().create(
            dict(
                order_id=order.id,
                operation=operation,
                production_ids=[(6, 0, ordered.ids)],
                dispatch_picking_id=picking.id if picking else False,
                transfer_ids=[(6, 0, (picking or order._rm_dispatches()).ids if operation == 'both' else [])],
                details='\n'.join(info),
                approval=limits,
                can_force=bool(limits) and not blocked,
            )
        )
        return dict(
            type='ir.actions.act_window',
            name=_('Review Material Availability'),
            res_model=self._name,
            res_id=wizard.id,
            target='new',
            views=[(False, 'form')],
        )

    def _check_selection(self, order, mos, operation, picking=None):
        self.ensure_one()
        if (
            self.order_id != order
            or self.operation != operation
            or set(self.production_ids.ids) != set(mos._rm_completion_order().ids)
            or self.dispatch_picking_id.id != (picking.id if picking else False)
            or (
                operation == 'both'
                and set(self.transfer_ids.ids) != set((picking or order._rm_dispatches()).ids)
            )
        ):
            raise UserError(
                _('The manufacturing or delivery orders changed. Reopen the order and review again.')
            )

    def _resume(self, force):
        self.ensure_one()
        self.check_access('read')
        if force and not self.can_force:
            raise UserError(_('Enter required lots or serial numbers on the manufacturing orders first.'))
        if self.dispatch_picking_id:
            dispatch = self.env['rm.dispatch.confirm'].create({'picking_id': self.dispatch_picking_id.id})
            return dispatch._complete(self.operation == 'both', review=self, force=force)
        action = self.order_id._rm_run_control(self.operation, review=self, force=force)
        return action or {'type': 'ir.actions.act_window_close'}

    def action_retry(self):
        return self._resume(False)

    def action_force(self):
        return self._resume(True)
