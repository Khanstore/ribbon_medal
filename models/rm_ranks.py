# -*- coding: utf-8 -*-
import csv
from pathlib import Path

from odoo import api
from odoo import _, fields, models


class RmRanks(models.Model):
    _name = 'rm.ranks'
    _description = 'Personnel Rank'
    _order = 'force_id, seniority_level desc, name'

    name = fields.Char(required=True)
    code = fields.Char(string='Rank Code')
    force_id = fields.Many2one('rm.forces', string='Force', required=True, ondelete='restrict', index=True)
    seniority_level = fields.Integer(default=0, help='Higher value indicates a more senior rank.')
    active = fields.Boolean(default=True)

    person_ids = fields.One2many(
        'res.partner', 'rank_id', string='Personnel', domain=[('is_person', '=', True)]
    )
    person_count = fields.Integer(compute='_compute_person_count')

    _sql_constraints = [
        ('code_force_uniq', 'unique(code, force_id)', 'Rank code must be unique within a force.'),
    ]

    def _compute_person_count(self):
        counts = dict(
            self.env['res.partner']._read_group(
                [('is_person', '=', True), ('rank_id', 'in', self.ids)], ['rank_id'], ['__count']
            )
        )
        for record in self:
            record.person_count = counts.get(record, 0)

    def _compute_display_name(self):
        for rank in self:
            if rank.force_id:
                rank.display_name = '%s / %s' % (rank.force_id.name, rank.name)
            else:
                rank.display_name = rank.name

    def copy(self, default=None):
        default = dict(default or {})
        default.setdefault('name', _('%s (copy)') % self.name)
        # code is unique per force; clear it so the duplicate doesn't
        # collide with the original and trigger the SQL constraint.
        default.setdefault('code', False)
        return super().copy(default)

    @api.model
    def rm_load_access_ranks(self):
        """Seed only missing ranks. Do not duplicate, rename or reactivate local entries."""
        if not self.env.su:
            from odoo.exceptions import AccessError
            raise AccessError(_('Rank setup requires module installation privileges.'))
        known = {
            (rank.force_id.id, value.strip().casefold())
            for rank in self.with_context(active_test=False).search([])
            for value in (rank.code, rank.name) if value
        }
        additions = []
        path = Path(__file__).resolve().parents[1] / 'data' / 'access_ranks.csv'
        with path.open(encoding='utf-8-sig', newline='') as stream:
            for row in csv.DictReader(stream):
                force = self.env.ref(row['ForceXML'])
                keys = {(force.id, row[key].strip().casefold()) for key in ('Code', 'Name')}
                if not known.isdisjoint(keys):
                    continue
                known.update(keys)
                additions.append(dict(force_id=force.id, code=row['Code'], name=row['Name'],
                                      seniority_level=int(row['Level'])))
        if additions:
            self.create(additions)
        return True
