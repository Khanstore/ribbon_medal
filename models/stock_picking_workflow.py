from odoo import _, models
from odoo.exceptions import UserError
from odoo.tools.float_utils import float_compare


class StockPicking(models.Model):
    _inherit = 'stock.picking'

    def action_cancel(self):
        if self.move_ids.filtered(
            lambda m: (
                m.state not in ('done', 'cancel')
                and m.rm_order_line_id
                and not m.rm_order_line_id.rm_cancelled
            )
        ):
            raise UserError(_('Cancel or revise the originating rack line to release this delivery.'))
        return super().action_cancel()

    def button_validate(self):
        if len(self) == 1 and self.env.user.has_group("ribbon_medal.group_rm_production"):
            prompt = self._rm_completion_prompt()
            if prompt:
                return prompt
        for picking in self:
            legacy = picking._rm_related_productions()
            if legacy:
                raise UserError(
                    _('Complete the existing rack manufacturing orders before validating delivery.')
                )
            active_moves = picking.move_ids.filtered(lambda move: move.state not in ('done', 'cancel'))
            racks = active_moves.filtered(lambda move: move.rm_order_line_id and move.sale_line_id)
            lines = racks.rm_order_line_id
            if lines:
                lines._rm_require_role('delivery')
                if lines.filtered(lambda line: not line.rm_started):
                    raise UserError(
                        _('Apply the rack fulfillment choice before validating its waiting delivery.')
                    )
                picking.action_assign()
                has_picked_moves = any(active_moves.mapped('picked'))
                for move in racks:
                    quantity = move.quantity
                    if has_picked_moves:
                        quantity = sum(
                            item.product_uom_id._compute_quantity(
                                item.quantity, move.product_uom, round=False
                            )
                            for item in move.move_line_ids.filtered('picked')
                        )
                    if (
                        float_compare(
                            quantity, move.product_uom_qty, precision_rounding=move.product_uom.rounding
                        )
                        != 0
                    ):
                        raise UserError(
                            _('Deliver whole rack lines only. Reserve and pick their full quantities first.')
                        )
                if lines.rm_production_ids.filtered(lambda mo: mo.state not in ('done', 'cancel')):
                    raise UserError(_('Staff must complete manufacturing before delivery.'))
        return super().button_validate()

    def _rm_validate_signed_quantities(self):
        """Native Odoo backorder flow after the handover wizard checks every move."""
        return super(StockPicking, self.with_context(skip_backorder=True,
            picking_ids_not_to_backorder=[])).button_validate()
