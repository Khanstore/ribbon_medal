# -*- coding: utf-8 -*-
from odoo import fields, models


class RmUnit(models.Model):
    _name = 'rm.unit'
    _description = 'Unit'
    _order = 'name'

    name = fields.Char(required=True)
    parent_id = fields.Many2one('rm.unit', string='Parent')
    force_id = fields.Many2one('rm.forces', string='Force', ondelete='restrict', index=True)
    # level_id = fields.Many2one(
    #     'rm.unit.category', string='Level', ondelete='restrict',
    #     help='Category/level of this unit, which determines the rank '
    #          'required of its chief.')
    level = fields.Integer(string='Level', related='chief_id.seniority_level')
    chief_id = fields.Many2one('rm.ranks', string='Chief Rank')
    active = fields.Boolean(default=True)

    person_ids = fields.One2many(
        'res.partner', 'current_workplace', string='Personnel', domain=[('is_person', '=', True)]
    )
    person_count = fields.Integer(compute='_compute_person_count')

    def _compute_person_count(self):
        counts = dict(
            self.env['res.partner']._read_group(
                [('is_person', '=', True), ('current_workplace', 'in', self.ids)],
                ['current_workplace'],
                ['__count'],
            )
        )
        for record in self:
            record.person_count = counts.get(record, 0)

    def action_view_personnel(self):
        self.ensure_one()
        return {
            'type': 'ir.actions.act_window',
            'name': 'Personnel',
            'res_model': 'res.partner',
            'view_mode': 'list,kanban,form',
            'domain': [('current_workplace', '=', self.id), ('is_person', '=', True)],
            'context': {'default_current_workplace': self.id, 'default_is_person': True},
        }
