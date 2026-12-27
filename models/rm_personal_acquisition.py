from datetime import date

from odoo import _, api, fields, models
from odoo.exceptions import ValidationError


class PersonalAcquisition(models.Model):
    _name = 'rm.personal.acquisition'
    _description = 'Personal Acquisition'
    _rec_name = 'prb_id'
    _order = 'award_year desc, id desc'

    # Nullable at SQL level for incomplete historical rows. ORM creation and
    # changes to either link require both links. The migration reports gaps.
    person_id = fields.Many2one(
        'res.partner', string='Person', index=True, domain=[('is_person', '=', True)], ondelete='cascade'
    )
    prb_id = fields.Many2one(
        'rm.prb',
        string='Award or Mission',
        index=True,
        domain=[('rule_category_id.name', 'in', ['award', 'missions'])],
        ondelete='restrict',
    )
    acquisition_type = fields.Selection(
        [('award', 'Award'), ('mission', 'Mission')],
        compute='_compute_type',
        store=True,
        precompute=True,
        index=True,
        readonly=True,
    )
    legacy_type = fields.Selection(
        [('award', 'Award'), ('mission', 'Mission')], readonly=True, copy=False, string='Original Source'
    )
    award_year = fields.Integer(string='Award Year')
    attachment_id = fields.Many2one('rm.attachment', string='Attachment')
    note = fields.Char()
    active = fields.Boolean(default=True)
    add_to_ribbon = fields.Boolean(string='Tunic Ribbon', default=True)
    add_to_big_medal = fields.Boolean(string='Tunic Medal', default=True)
    add_to_mini_medal = fields.Boolean(string='Mini Medal', default=True)

    @api.depends('prb_id.rule_category_id.name')
    def _compute_type(self):
        for row in self:
            category = row.prb_id.rule_category_id.name
            kind = {'award': 'award', 'missions': 'mission'}.get(category)
            if not kind and row.prb_id and not row.legacy_type and row._origin.id:
                raise ValidationError(
                    _('A PRB in use by a personal acquisition must remain an award or mission.')
                )
            row.acquisition_type = kind or row.legacy_type or False

    @api.constrains('prb_id', 'person_id')
    def _check_links(self):
        for row in self:
            if not row.person_id or row.prb_id.rule_category_id.name not in ('award', 'missions'):
                raise ValidationError(_('Select a person and a personal award or mission PRB.'))

    @api.constrains('award_year')
    def _check_year(self):
        for row in self:
            if row.award_year and not 1900 <= row.award_year <= date.today().year:
                raise ValidationError(_('Enter a year between 1900 and %s.') % date.today().year)

    @api.model_create_multi
    def create(self, vals_list):
        rows = super().create(
            [
                {k: v for k, v in vals.items() if k not in ('acquisition_type', 'legacy_type')}
                for vals in vals_list
            ]
        )
        # Also validate imports that omitted both links (no constraint trigger).
        if any(not vals.get('person_id') and not vals.get('prb_id') for vals in vals_list):
            rows._check_links()
        rows.person_id.check_access('write')
        rows._refresh_people(rows.person_id)
        return rows

    def write(self, vals):
        people = self.person_id
        people.check_access('write')
        result = super().write(
            {k: v for k, v in vals.items() if k not in ('acquisition_type', 'legacy_type')}
        )
        self.person_id.check_access('write')
        self._refresh_people(people | self.person_id)
        return result

    @api.ondelete(at_uninstall=False)
    def _check_person_access(self):
        self.person_id.check_access('write')

    def unlink(self):
        people = self.person_id
        result = super().unlink()
        self._refresh_people(people)
        return result

    def _refresh_people(self, people):
        if people:
            self.env['rm.acquisition'].invalidate_model(flush=False)
            people.invalidate_recordset(
                ['personal_acquisition_ids', 'personal_award_ledger_ids', 'mission_ledger_ids'], flush=False
            )
