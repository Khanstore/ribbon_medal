from urllib.parse import quote

from odoo import fields, models, _
from odoo.exceptions import UserError

from ..tools.bulk_order import _identifier, _mobile_key


def digits(value):
    raw = ''.join(c for c in _identifier(value) if c.isdigit())
    if len(raw) == 10 and raw.startswith('1'):
        raw = '0' + raw
    return (_mobile_key(raw) or raw).lstrip('+').removeprefix('00')


class ReviewShare(models.TransientModel):
    _name = 'rm.review.share'
    _description = 'Share Internal Review'

    review_id = fields.Many2one('rm.behaviour.review', required=True, readonly=True, ondelete='cascade')
    partner_id = fields.Many2one(related='review_id.partner_id')
    company_id = fields.Many2one(related='review_id.company_id')
    message = fields.Text(required=True, readonly=True)
    recipient_id = fields.Many2one('rm.review.recipient', string='Internal recipient')
    kind = fields.Selection(related='recipient_id.kind')
    phone = fields.Char(related='recipient_id.phone')

    def action_open_whatsapp(self):
        self.ensure_one()
        self.check_access('read')
        target = self.recipient_id
        if not target or target.company_id != self.env.company or self.company_id != self.env.company:
            raise UserError(_('Select an internal recipient in the active company.'))
        target.check_access('read')
        latest = self.partner_id._rm_shareable_review()
        if latest != self.review_id or latest.comment != self.message:
            raise UserError(_('The review changed. Open the score again.'))
        number = ''
        if target.kind != 'group':
            number = digits(target.phone)
            if not number or number in {digits(self.partner_id.phone), digits(self.partner_id.mobile)}:
                raise UserError(_('Choose an internal number different from the customer number.'))
        return dict(type='ir.actions.act_url', target='new',
                    url='https://wa.me/' + number + '?text=' + quote(latest.comment, safe=''))
