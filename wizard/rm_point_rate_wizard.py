from odoo import _, api, fields, models
from odoo.exceptions import ValidationError

from ..tools.point_rates import RATE_FIELDS, check_manager, eligible_values


class RateWizard(models.TransientModel):
    _name = 'rm.point.rate.wizard'
    _description = 'Set or Copy Award Rates'

    award_ids = fields.Many2many('rm.prb', required=True)
    source_id = fields.Many2one('rm.prb', string='Copy from')
    currency_id = fields.Many2one('res.currency', default=lambda self: self.env.company.currency_id)
    rm_ribbon_rate = fields.Monetary('Ribbon')
    rm_tunic_rate = fields.Monetary('Tunic')
    rm_mini_rate = fields.Monetary('Mini')
    rm_tunic_deduction = fields.Monetary('Tunic deduction')
    rm_mini_deduction = fields.Monetary('Mini deduction')
    use_defaults = fields.Boolean(string='Also use these rates for future awards')

    rm_ribbon_enabled = fields.Boolean(compute='_compute_allowed_rates')
    rm_medal_enabled = fields.Boolean(compute='_compute_allowed_rates')

    @api.depends(
        'award_ids.rm_ribbon_enabled',
        'award_ids.rm_medal_enabled',
        'source_id.rm_ribbon_enabled',
        'source_id.rm_medal_enabled',
    )
    def _compute_allowed_rates(self):
        for wizard in self:
            source = wizard.source_id
            wizard.rm_ribbon_enabled = (not source or source.rm_ribbon_enabled) and any(
                award.rm_ribbon_enabled for award in wizard.award_ids
            )
            wizard.rm_medal_enabled = (not source or source.rm_medal_enabled) and any(
                award.rm_medal_enabled for award in wizard.award_ids
            )

    @api.onchange('source_id')
    def _copy_source(self):
        if self.source_id:
            source = self.source_id
            active = eligible_values(
                {k: source[k] for k in RATE_FIELDS}, source.rm_ribbon_enabled, source.rm_medal_enabled
            )
            self.update({k: active.get(k, 0.0) for k in RATE_FIELDS})

    def action_apply(self):
        self.ensure_one()
        check_manager(self.env)
        vals = eligible_values(
            {key: self[key] for key in RATE_FIELDS}, self.rm_ribbon_enabled, self.rm_medal_enabled
        )
        if not vals:
            raise ValidationError(_('The selected awards and source have no active rates in common.'))
        self.award_ids.write(vals)
        if self.use_defaults:
            company = self.env.company.sudo()
            company.rm_new_award_rates = {**(company.rm_new_award_rates or {}), **vals}
        return {'type': 'ir.actions.client', 'tag': 'soft_reload'}
