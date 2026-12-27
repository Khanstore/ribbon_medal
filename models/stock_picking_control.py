from odoo import _, models
from odoo.exceptions import UserError


class ControlPicking(models.Model):
    _inherit = 'stock.picking'

    def _rm_control_lines(self):
        return self.move_ids.filtered(
            lambda m: (
                m.state not in ('cancel', 'done') and m.sale_line_id and m.sale_line_id == m.rm_order_line_id
            )
        ).rm_order_line_id

    def _rm_validate_control(self, order):
        self.ensure_one()
        self.check_access('write')
        lines = self._rm_control_lines()
        active = self.move_ids.filtered(lambda m: m.state not in ('cancel', 'done'))
        if (
            self.picking_type_code != 'outgoing'
            or not lines
            or lines.order_id != order
            or any(not m.rm_order_line_id or m.sale_line_id != m.rm_order_line_id for m in active)
        ):
            raise UserError(_('Review mixed or unrelated items on the delivery order before validating.'))
        self.action_assign()
        self.button_validate()
        if self.state != 'done':
            raise UserError(_('Complete the remaining Odoo checks on delivery %s.') % self.name)

    def _rm_completion_prompt(self):
        self.ensure_one()
        lines = self._rm_control_lines()
        if self.picking_type_code != 'outgoing' or not lines or any(not l.rm_started for l in lines):
            return False
        pending = lines.rm_production_ids.filtered(lambda mo: mo.state not in ('cancel', 'done'))
        if not pending:
            return False
        lines._rm_require_role('delivery')
        lines._rm_require_role('production')
        wizard = self.env['rm.dispatch.confirm'].create({'picking_id': self.id})
        return dict(
            type='ir.actions.act_window',
            name=_('Complete manufacturing?'),
            res_model=wizard._name,
            res_id=wizard.id,
            target='new',
            views=[(False, 'form')],
        )
