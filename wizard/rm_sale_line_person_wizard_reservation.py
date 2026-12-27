from odoo import _, models
from odoo.exceptions import UserError


class RackReservationLauncher(models.TransientModel):
    _inherit = 'rm.sale.line.person.wizard'

    def _checked_stock_order(self, product_id):
        self.ensure_one()
        self.check_access_rights('read')
        self.check_access_rule('read')
        order = self.line_id.order_id or self.order_id
        order.check_access_rights('read')
        order.check_access_rule('read')
        _, items = (
            self._rack_saved_preview()
            if self.configuration_locked and self.line_id.product_id
            else self._rack_catalogue_preview()
        )
        if product_id not in [product.id for _, product, _ in items if product]:
            raise UserError(_('Refresh the rack preview before checking reservations.'))
        return order

    def action_view_stock_moves(self, product_id):
        order = self._checked_stock_order(product_id)
        location = order.warehouse_id.lot_stock_id
        self.env['stock.move'].check_access_rights('read')
        if not location:
            raise UserError(_('Select a warehouse first.'))
        return {
            'type': 'ir.actions.act_window',
            'res_model': 'stock.move',
            'name': _('Stock moves · %s', order.warehouse_id.display_name),
            'target': 'new',
            'view_mode': 'list',
            'views': [(False, 'list')],
            'context': {'create': False, 'edit': False, 'delete': False},
            'domain': [
                ('company_id', '=', order.company_id.id),
                ('product_id', '=', product_id),
                '|',
                ('location_id', 'child_of', location.id),
                ('location_dest_id', 'child_of', location.id),
            ],
        }

    def action_view_reservations(self, product_id):
        order = self._checked_stock_order(product_id)
        wizard = self.env['rm.reservation.review'].create(
            {
                'product_id': product_id,
                'warehouse_id': order.warehouse_id.id,
                'target_line_id': self.line_id.id,
            }
        )
        wizard._refresh()
        return wizard._open()
