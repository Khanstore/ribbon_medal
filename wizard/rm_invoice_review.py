from odoo import _, api, fields, models
from odoo.exceptions import AccessError

from ..tools.checkout import signature


class InvoiceReview(models.TransientModel):
    _name = 'rm.invoice.review'
    _description = 'Review invoice before posting'
    order_id = fields.Many2one('sale.order', required=True)
    bill_id = fields.Many2one('account.move', required=True)
    fingerprint = fields.Char(required=True)
    customer_id = fields.Many2one(related='bill_id.partner_id')
    currency_id = fields.Many2one(related='bill_id.currency_id')
    lines = fields.One2many(related='bill_id.invoice_line_ids', compute_sudo=False)
    total = fields.Monetary(related='bill_id.amount_total')
    taxes = fields.Monetary(related='bill_id.amount_tax')

    @api.model
    def _open(self, order, bill):
        row = self.create({'order_id': order.id, 'bill_id': bill.id, 'fingerprint': signature(bill)})
        return dict(
            type='ir.actions.act_window',
            name=_('Review invoice'),
            res_model=self._name,
            views=[(False, 'form')],
            target='new',
            res_id=row.id,
        )

    def action_continue(self):
        self.ensure_one()
        self.check_access('read')
        order = self.order_id
        if not order._rm_checked()['accounts']:
            raise AccessError(_('Billing access is required.'))
        return order.with_company(order.company_id)._rm_collect_payment(approval=self)
