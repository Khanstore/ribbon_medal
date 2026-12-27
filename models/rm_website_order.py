from odoo import _, fields, models
from odoo.exceptions import UserError

from ..tools.personnel_text import has_bangla, transliterate_name


class RibbonWebsiteOrder(models.Model):
    _name = 'rm.website.order'
    _description = 'Website Ribbon and Medal Order'
    _inherit = ['mail.thread', 'mail.activity.mixin']
    _order = 'id desc'
    _check_company_auto = True
    _rec_name = 'reference'

    reference = fields.Char(required=True, readonly=True, copy=False)
    submission_token = fields.Char(required=True, readonly=True, copy=False, index=True)
    website_id = fields.Many2one('website', required=True, readonly=True, ondelete='restrict')
    company_id = fields.Many2one('res.company', required=True, readonly=True, index=True)
    state = fields.Selection(
        [('new', 'New'), ('processed', 'Bulk Order Created'), ('cancel', 'Cancelled')],
        default='new',
        required=True,
        tracking=True,
    )
    customer_name = fields.Char(required=True)
    phone = fields.Char(required=True)
    email = fields.Char()
    person_name = fields.Char()
    bp_number = fields.Char(string='BP / ID Number')
    rank_name = fields.Char(string='Rank')
    unit_name = fields.Char(string='Unit / Organisation')
    order_kind = fields.Selection(
        [('individual', 'Individual'), ('unit', 'Unit / Bulk')], required=True, default='individual'
    )
    ribbon_qty = fields.Integer(string='Ribbon Racks')
    tunic_qty = fields.Integer(string='Tunic Medal Racks')
    meskit_qty = fields.Integer(string='Messkit Medal Racks')
    notes = fields.Text()
    partner_id = fields.Many2one(
        'res.partner',
        string='Responsible Customer',
        check_company=True,
        help='Select or create the customer after checking the submitted details.',
    )
    bulk_order_id = fields.Many2one(
        'rm.bulk.order', readonly=True, copy=False, check_company=True, ondelete='restrict'
    )

    _sql_constraints = [
        (
            'submission_token_unique',
            'unique(submission_token)',
            'This online order has already been received.',
        ),
        (
            'quantities_nonnegative',
            'check(ribbon_qty >= 0 AND tunic_qty >= 0 AND meskit_qty >= 0)',
            'Quantities must be nonnegative.',
        ),
    ]

    def action_create_bulk_order(self):
        self.ensure_one()
        self.check_access('write')
        self.env['sale.order.line']._rm_require_role('sales')
        self.flush_recordset()
        self.env.cr.execute('SELECT id FROM rm_website_order WHERE id = %s FOR UPDATE', [self.id])
        self.invalidate_recordset()
        if self.bulk_order_id:
            return self.bulk_order_id._open()
        if self.state == 'cancel':
            raise UserError(_('Reopen this request before creating a bulk order.'))
        if not self.partner_id:
            raise UserError(
                _('Select or create the Responsible Customer after verifying the contact details.')
            )
        bulk = (
            self.env['rm.bulk.order']
            .with_company(self.company_id)
            .create(
                {
                    'name': self.reference + ' / ' + self.customer_name,
                    'company_id': self.company_id.id,
                    'partner_id': self.partner_id.id,
                }
            )
        )
        if self.order_kind == 'individual':
            name = self.person_name or self.customer_name
            self.env['rm.bulk.order.line'].create(
                {
                    'bulk_id': bulk.id,
                    'serial': '1',
                    'source_name': transliterate_name(name) if has_bangla(name) else name,
                    'source_name_bng': name if has_bangla(name) else False,
                    'source_bp': self.bp_number,
                    'source_rank': self.rank_name,
                    'requested_qty': self.ribbon_qty,
                    'tunic_qty': self.tunic_qty,
                    'meskit_qty': self.meskit_qty,
                    'source_details': self.notes,
                }
            )
        bulk.message_post(
            body=_(
                'Website order %(ref)s. Contact %(name)s, %(phone)s. Requested totals: '
                '%(ribbon)s ribbon racks, %(tunic)s tunic medal racks, %(meskit)s messkit medal racks. '
                'Unit: %(unit)s. Instructions: %(notes)s',
                ref=self.reference,
                name=self.customer_name,
                phone=self.phone,
                ribbon=self.ribbon_qty,
                tunic=self.tunic_qty,
                meskit=self.meskit_qty,
                unit=self.unit_name or '-',
                notes=self.notes or '-',
            )
        )
        self.write({'bulk_order_id': bulk.id, 'state': 'processed'})
        return bulk._open()
