from odoo import _, api, fields, models
from odoo.exceptions import AccessError, UserError

from ..tools.feedback import LABELS, MANAGER


class Review(models.Model):
    _name = 'rm.behaviour.review'
    _description = 'Internal customer feedback'
    _order = 'id desc'
    _rec_name = 'partner_id'
    partner_id = fields.Many2one('res.partner', required=True, index=True, ondelete='cascade')
    company_id = fields.Many2one('res.company', required=True, default=lambda self: self.env.company)
    order_id = fields.Many2one('sale.order', ondelete='set null')
    score = fields.Selection([(str(i), label) for i, label in enumerate(LABELS)], string='Rating')
    comment = fields.Text(required=True)

    @api.model_create_multi
    def create(self, vals_list):
        for vals in vals_list:
            if (vals.get('score') or self.env.context.get('default_score')) and not self.env.user.has_group(
                MANAGER
            ):
                raise AccessError(_('Only managers can change a rating.'))
            if not (vals.get('comment') or '').strip():
                raise UserError(_('Describe the interaction.'))
            partner = self.env['res.partner'].browse(vals.get('partner_id'))
            partner.check_access('read')
            if vals.get('order_id'):
                order = self.env['sale.order'].browse(vals['order_id'])
                order.check_access('read')
                if order.partner_id != partner or order.company_id != self.env.company:
                    raise UserError(_('Select an order for this customer in the active company.'))
            vals['company_id'] = self.env.company.id
        reviews = super().create(vals_list)
        for review in reviews:
            review.partner_id.check_access('read')
            if review.company_id != self.env.company or (
                review.partner_id.company_id and review.partner_id.company_id != review.company_id
            ):
                raise UserError(_('Review a customer in the active company.'))
            if review.order_id:
                review.order_id.check_access('read')
                if (
                    review.order_id.company_id != review.company_id
                    or review.order_id.partner_id != review.partner_id
                ):
                    raise UserError(_('Check review customer and order.'))
        for review in reviews.filtered('score'):
            if not self.env.user.has_group(MANAGER):
                raise AccessError(_('Only managers can change a rating.'))
            review.partner_id.with_company(review.company_id)._rm_save_rating(int(review.score))
        return reviews
