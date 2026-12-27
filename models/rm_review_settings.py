import re

from odoo import api, fields, models, _
from odoo.exceptions import AccessError, ValidationError

from ..tools.bulk_order import _mobile_key
from ..tools.feedback import COLORS, MANAGER


def default_palette():
    return {str(i): [COLORS[i], '#20273a'] for i in range(1, 11)}


class ReviewSettings(models.Model):
    _name = 'rm.review.settings'
    _description = 'Customer Review Settings'
    _rec_name = 'company_id'
    _sql_constraints = [('company_unique', 'unique(company_id)', 'Review settings already exist.')]

    company_id = fields.Many2one('res.company', required=True, default=lambda self: self.env.company,
                                 ondelete='cascade', readonly=True)
    palette = fields.Json(default=lambda self: default_palette(), required=True)
    recipient_ids = fields.One2many('rm.review.recipient', 'settings_id')

    @api.constrains('palette')
    def _check_palette(self):
        for rec in self:
            colors = rec.palette
            if not isinstance(colors, dict) or set(colors) != set(default_palette()) or not all(
                isinstance(pair, list) and len(pair) == 2 and
                all(isinstance(v, str) and re.fullmatch('#[0-9a-fA-F]{6}', v) for v in pair)
                and pair[0].lower() != pair[1].lower() for pair in colors.values()
            ):
                raise ValidationError(_('Choose distinct background and text colors for each score.'))

    @api.model
    def _current_palette(self):
        return self.search([('company_id', '=', self.env.company.id)], limit=1).palette or default_palette()

    def write(self, vals):
        if 'company_id' in vals:
            raise ValidationError(_('The company cannot be changed.'))
        result = super().write(vals)
        self.env['res.partner'].invalidate_model(['rm_review_badge'])
        return result

    def action_reset_colors(self):
        self.write({'palette': default_palette()})
        return self.action_open_settings()

    @api.model
    def action_open_settings(self):
        if not self.env.user.has_group(MANAGER):
            raise AccessError(_('Ribbon Medal manager required.'))
        rec = self.search([('company_id', '=', self.env.company.id)], limit=1) or self.create(
            {'company_id': self.env.company.id})
        return dict(type='ir.actions.act_window', name=_('Customer Review Settings'),
                    res_model=self._name, res_id=rec.id, views=[(False, 'form')])


class ReviewRecipient(models.Model):
    _name = 'rm.review.recipient'
    _description = 'Internal WhatsApp Recipient'

    settings_id = fields.Many2one('rm.review.settings', required=True, ondelete='cascade')
    company_id = fields.Many2one(related='settings_id.company_id', store=True, index=True)
    name = fields.Char(required=True)
    kind = fields.Selection([('owner', 'Owner'), ('staff', 'Staff'), ('group', 'Internal group')],
                            required=True, default='staff')
    phone = fields.Char(string='WhatsApp number')

    @api.constrains('kind', 'phone')
    def _check_number(self):
        for rec in self:
            if rec.kind != 'group' and not _mobile_key(rec.phone):
                raise ValidationError(_('Enter a Bangladesh mobile number or an international number with +.'))
