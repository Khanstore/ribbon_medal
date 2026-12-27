from odoo import _, models


class Personnel(models.Model):
    _inherit = 'res.partner'

    def _rm_create_rack_quotation(self, rack_type):
        self.ensure_one()
        self.env['sale.order.line']._rm_require_role('sales')
        product = self._resolve_rack_variant(rack_type)
        if not product:
            return self._rm_personnel_awards_action()
        order = self.env['sale.order'].create({'partner_id': self.id, 'person_id': self.id})
        line = self.env['sale.order.line'].create(
            {
                'order_id': order.id,
                'person_id': self.id,
                'rack_type': rack_type,
                'product_id': product.id,
                'product_uom_qty': 1,
                'rm_fastening_type': 'pin' if rack_type == 'ribbon' else False,
            }
        )
        line._apply_rack_person()
        return {
            'type': 'ir.actions.act_window',
            'name': _('Rack Quotation'),
            'res_model': 'sale.order',
            'res_id': order.id,
            'view_mode': 'form',
        }

    def action_issue_ribbon_rack(self):
        return self._rm_create_rack_quotation('ribbon')

    def action_issue_tunic_medal_rack(self):
        return self._rm_create_rack_quotation('tunic_medal')

    def action_issue_meskit_medal_rack(self):
        return self._rm_create_rack_quotation('meskit_medal')
