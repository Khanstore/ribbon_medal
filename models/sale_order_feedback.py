from odoo import fields, models

from ..tools.feedback import SALES


class Sale(models.Model):
    _inherit = 'sale.order'
    rm_review_badge = fields.Html(related='partner_id.rm_review_badge', groups=SALES, sanitize=False, compute_sudo=False)
    rm_latest_comment = fields.Text(related='partner_id.rm_latest_comment', groups=SALES, compute_sudo=False)

    def action_rm_share_review(self):
        self.ensure_one()
        self.check_access('read')
        if self.company_id != self.env.company:
            from odoo.exceptions import UserError
            raise UserError('Switch to the order company before sharing.')
        return self.partner_id.action_rm_share_review()

    def action_rm_review_customer(self):
        self.ensure_one()
        self.check_access('read')
        action = self.partner_id.action_rm_review_customer()
        action['context']['default_order_id'] = self.id
        return action
