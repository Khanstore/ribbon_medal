from odoo import _, api, fields, models

from ..tools.bulk_order import _identifier, _mobile_key


class BulkMatchContact(models.Model):
    _inherit = 'res.partner'

    rm_bulk_bp_key = fields.Char(compute='_compute_rm_bulk_match_keys', store=True, index=True)
    rm_bulk_mobile_key = fields.Char(compute='_compute_rm_bulk_match_keys', store=True, index=True)

    rm_bulk_phone_key = fields.Char(compute='_compute_rm_bulk_match_keys', store=True, index=True)
    rm_phone_mobile_search = fields.Char(string='Phone / Mobile', compute='_compute_phone_search',
                                         search='_search_phone_mobile')

    @api.depends('phone', 'mobile')
    def _compute_phone_search(self):
        for contact in self:
            contact.rm_phone_mobile_search = contact.phone or contact.mobile

    @api.model
    def _search_phone_mobile(self, operator, value):
        key = _mobile_key(value) if isinstance(value, str) else ''
        negative = operator in ('!=', 'not like', 'not ilike', 'not in')
        names = ('phone', 'mobile')
        if key and operator in ('=', 'like', 'ilike', '!=', 'not like', 'not ilike'):
            names = ('rm_bulk_phone_key', 'rm_bulk_mobile_key')
            operator, value = ('!=' if negative else '='), key
        return ['&' if negative else '|', (names[0], operator, value), (names[1], operator, value)]

    @api.depends('id_number', 'mobile', 'phone')
    def _compute_rm_bulk_match_keys(self):
        for contact in self:
            contact.rm_bulk_bp_key = _identifier(contact.id_number) or False
            contact.rm_bulk_phone_key = _mobile_key(contact.phone) or False
            contact.rm_bulk_mobile_key = _mobile_key(contact.mobile) or False

    def action_rm_open_match_contact(self):
        self.ensure_one()
        self.check_access('read')
        return {
            'type': 'ir.actions.act_window',
            'name': _('Contact'),
            'res_model': 'res.partner',
            'res_id': self.id,
            'view_mode': 'form',
            'target': 'new',
        }
