from collections import defaultdict

from odoo import _, api, fields, models
from odoo.exceptions import AccessError, UserError

from ..tools.fastening import FASTENINGS
from ..tools.feedback import SALES
from ..tools.rm_preference import preference


class Partner(models.Model):
    _inherit = 'res.partner'

    rm_access_pins = fields.Integer(string='Access safety pins', copy=False, company_dependent=True, groups=SALES)
    rm_access_velcro = fields.Integer(string='Access Velcro', copy=False, company_dependent=True, groups=SALES)
    rm_pin_preference = fields.Selection(FASTENINGS, string='Preferred fastening')
    rm_history_note = fields.Text(compute='_rm_history_summary', string='Fastening history', groups=SALES)
    rm_review_ids = fields.One2many('rm.behaviour.review', 'partner_id', groups=SALES)
    rm_review_badge = fields.Html(compute='_rm_badge', groups=SALES, sanitize=False)
    rm_score = fields.Integer(company_dependent=True, readonly=True, copy=False, groups=SALES)
    rm_latest_comment = fields.Text(compute='_rm_badge', groups=SALES)

    @api.model_create_multi
    def create(self, vals_list):
        if any('rm_score' in v for v in vals_list) or 'default_rm_score' in self.env.context:
            raise AccessError(_('Set ratings using Review Customer.'))
        return super().create(vals_list)

    def write(self, vals):
        if 'rm_score' in vals:
            raise AccessError(_('Set ratings using Review Customer.'))
        return super().write(vals)

    def _rm_save_rating(self, value):
        super(Partner, self).write({'rm_score': value})

    @api.depends_context('company')
    @api.depends('rm_score', 'rm_review_ids')
    def _rm_badge(self):
        palette = self.env['rm.review.settings']._current_palette()
        for p in self:
            reviews = p.rm_review_ids.filtered(lambda r: r.company_id == self.env.company)
            n = int(reviews.filtered('score')[:1].score or 0)
            p.rm_review_badge = (
                '<span class="d-inline-block p-2 rounded fw-bold" style="background-color:%s;color:%s">%d/10</span>'
                % (*palette[str(n)], n)
                if n
                else False
            )
            p.rm_latest_comment = reviews[:1].comment

    def _rm_shareable_review(self):
        self.ensure_one()
        self.check_access('read')
        if not self.env.user.has_group(SALES) or (self.company_id and self.company_id != self.env.company):
            raise AccessError(_('Review sharing requires sales access in the active company.'))
        latest = self.env['rm.behaviour.review'].search([
            ('partner_id', '=', self.id), ('company_id', '=', self.env.company.id)], limit=1)
        if not latest.comment:
            raise UserError(_('No review comment available.'))
        return latest

    def action_rm_share_review(self):
        review = self._rm_shareable_review()
        recipients = self.env['rm.review.recipient'].search([('company_id', '=', self.env.company.id)], limit=2)
        if not recipients:
            raise UserError(_('Ask a manager to add a recipient under Configuration → Customer Review Settings.'))
        wizard = self.env['rm.review.share'].create(dict(
            review_id=review.id, message=review.comment,
            recipient_id=recipients.id if len(recipients) == 1 else False))
        return dict(type='ir.actions.act_window', name=_('Share internal comment'),
                    res_model=wizard._name, res_id=wizard.id, target='new', views=[(False, 'form')])

    def action_rm_review_customer(self):
        self.ensure_one()
        self.check_access('read')
        return dict(
            type='ir.actions.act_window',
            res_model='rm.behaviour.review',
            target='new',
            name=_('Review Customer'),
            views=[(False, 'form')],
            context={'default_partner_id': self.id},
        )

    @api.depends('is_person', 'rm_pin_preference', 'rm_access_pins', 'rm_access_velcro')
    @api.depends_context('company')
    def _rm_history_summary(self):
        for p in self:
            p.rm_history_note = p._rm_pattern()[2] if p.is_person and p._origin else False

    def _rm_pattern(self, company=None):
        self.ensure_one()
        company = company or self.env.company
        rows = self.env['sale.order.line'].search(
            [
                ('person_id', '=', self._origin.id or 0),
                ('company_id', '=', company.id),
                ('state', '=', 'sale'),
                ('rack_type', '=', 'ribbon'),
                ('rm_cancelled', '=', False),
                ('rm_fastening_type', 'in', ['pin', 'velcro']),
            ]
        )
        grouped = defaultdict(lambda: [0, 0])
        for row in rows.sorted(lambda r: (r.order_id.date_order, r.order_id.id), reverse=True):
            grouped[row.order_id.id][int(row.rm_fastening_type == 'velcro')] += int(row.product_uom_qty)
        pairs = [tuple(v) for v in grouped.values() if sum(v)]
        person = self.with_company(company)
        pins, velcro = person.rm_access_pins, person.rm_access_velcro
        fallback = company.rm_default_fastener or 'pin'
        if pins != velcro:
            fallback = 'pin' if pins > velcro else 'velcro'
        regular, last, alert = preference(pairs, self.rm_pin_preference, fallback)
        label = (
            'Safety Pin'
            if not regular[1]
            else 'Velcro'
            if not regular[0]
            else '%s pin / %s Velcro ratio' % regular
        )
        note = (
            ('⚠ Check last order. ' if alert else '')
            + ('Override' if self.rm_pin_preference else 'Suggested')
            + ' · '
            + label
        )
        if pairs:
            note += '\nLast order · %s pin, %s Velcro. ' % last + 'Odoo total · %s pin, %s Velcro.' % tuple(
                map(sum, zip(*pairs))
            )
        else:
            note += ' · No Odoo orders'
        if pins or velcro:
            note += '\nAccess · %s pin, %s Velcro.' % (pins, velcro)
        return regular, last, note
