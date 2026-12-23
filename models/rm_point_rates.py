"""Sales rates belong to PRB and attachment records. Quantities remain in the BOM."""
from math import isfinite

from odoo import _, api, fields, models
from odoo.exceptions import AccessError, ValidationError

RATE_FIELDS = ('rm_ribbon_rate', 'rm_tunic_rate', 'rm_mini_rate',
               'rm_tunic_deduction', 'rm_mini_deduction')


def eligible_values(values, ribbon, medal):
    """Preserve non-price fields and omit inapplicable rates, including import blanks."""
    return {key: value for key, value in values.items()
            if key not in RATE_FIELDS or (ribbon if key == RATE_FIELDS[0] else medal)}


def check_manager(env):
    if not env.su and not env.user.has_group('ribbon_medal.group_ribbon_medal_manager'):
        raise AccessError(_('Only a Ribbon Medal manager can set point rates.'))


def invalidate_estimates(env):
    env['res.partner'].invalidate_model(['rack_total_price','tunic_medal_rack_price','meskit_medal_rack_price'])
    env['rm.bulk.order.rate'].invalidate_model(['rate', 'points', 'amount', 'deposit_amount'])


class Company(models.Model):
    _inherit = 'res.company'
    rm_new_award_rates = fields.Json(groups='ribbon_medal.group_ribbon_medal_manager')


class PointRates(models.Model):
    _inherit = 'rm.prb'

    @api.model
    def rm_load_missing_point_rates(self):
        if not self.env.su:
            raise AccessError(_('Rate initialization runs during module loading only.'))
        from ..wizard.rm_rate_file import TEMPLATE, parse_rates
        rows = parse_rates(TEMPLATE.read_bytes())
        source = {}
        for key, values in rows.items():
            award = self.env.ref(key, raise_if_not_found=False)
            if award and award._name == self._name and award.exists():
                source[award.id] = values
        if not source:
            return
        self.flush_model(list(RATE_FIELDS))
        # Read the persisted JSON keys. Truthiness would overwrite explicit zeros.
        self.env.cr.execute("""SELECT id, rm_ribbon_rate, rm_tunic_rate, rm_mini_rate,
            rm_tunic_deduction, rm_mini_deduction FROM rm_prb WHERE id IN %s""", [tuple(source)])
        stored = {row[0]: dict(zip(RATE_FIELDS, row[1:])) for row in self.env.cr.fetchall()}
        for company in self.env['res.company'].search([]):
            awards = self.with_company(company).browse(list(source))
            for award in awards:
                active = eligible_values(source[award.id], award.rm_ribbon_enabled, award.rm_medal_enabled)
                marked = set((award.rm_seeded_columns or '').split())
                new = {k:v for k,v in active.items() if k not in marked and str(company.id) not in (stored[award.id][k] or {})
                       and not award[k]}
                for kind in ('tunic', 'mini'):
                    price, discount = 'rm_' + kind + '_rate', 'rm_' + kind + '_deduction'
                    if new.get(discount, award[discount]) > new.get(price, award[price]):
                        new.pop(discount, None)
                        new.pop(price, None)
                if set(active) - marked:
                    new['rm_seeded_columns'] = ' '.join(sorted(marked | set(active)))
                    award.write(new)


    rate_currency_id = fields.Many2one('res.currency', compute='_compute_rate_currency')
    rm_seeded_columns = fields.Char(company_dependent=True,copy=False,readonly=True,
                                    groups='ribbon_medal.group_ribbon_medal_manager')
    rm_ribbon_rate = fields.Float('Ribbon', company_dependent=True)
    rm_tunic_rate = fields.Float('Tunic', company_dependent=True)
    rm_mini_rate = fields.Float('Mini', company_dependent=True)
    rm_tunic_deduction = fields.Float('Tunic deduction', company_dependent=True)
    rm_mini_deduction = fields.Float('Mini deduction', company_dependent=True)

    rm_ribbon_enabled = fields.Boolean('Ribbon rates active', compute='_compute_rate_flags', store=True)
    rm_medal_enabled = fields.Boolean('Medal rates active', compute='_compute_rate_flags', store=True)

    @api.depends('is_ribbon', 'is_medal', 'ribbon_id.is_ribbon', 'medal_id.is_medal')
    def _compute_rate_flags(self):
        for award in self:
            award.rm_ribbon_enabled, award.rm_medal_enabled = award._rate_flags({})

    def _rate_flags(self, vals):
        # Evaluate the resulting state, even when an import changes flags and prices together.
        def enabled(kind):
            flag, link = 'is_' + kind, kind + '_id'
            if not (vals[flag] if flag in vals else self and self[flag]):
                return False
            if link in vals:
                decoration = self.env['rm.decoration'].browse(vals[link])
            else:
                decoration = self and self[link]
            return not decoration or bool(decoration.sudo()[flag])
        return enabled('ribbon'), enabled('medal')

    @api.depends_context('company')
    def _compute_rate_currency(self):
        for rec in self:
            rec.rate_currency_id = self.env.company.currency_id

    @api.constrains(*RATE_FIELDS)
    def _check_point_rates(self):
        for award in self:
            if any(not isfinite(award[k]) or award[k] < 0 for k in RATE_FIELDS):
                raise ValidationError(_('Point rates must be finite and nonnegative.'))
            if award.rm_tunic_deduction > award.rm_tunic_rate or award.rm_mini_deduction > award.rm_mini_rate:
                raise ValidationError(_('The deposit deduction cannot exceed the matching medal rate for %s.') % award.name)

    @api.model_create_multi
    def create(self, vals_list):
        if any(set(RATE_FIELDS).intersection(vals) for vals in vals_list):
            check_manager(self.env)
        defaults = self.env.company.sudo().rm_new_award_rates or {}
        flag_defaults = self.default_get(['is_ribbon', 'is_medal', 'ribbon_id', 'medal_id'])
        prepared = []
        for vals in vals_list:
            merged = {**{k: defaults[k] for k in RATE_FIELDS if k in defaults}, **vals}
            if set(RATE_FIELDS).intersection(merged):
                merged = {**flag_defaults, **merged}
                merged = eligible_values(merged, *self.browse()._rate_flags(merged))
            if set(RATE_FIELDS).intersection(merged):
                merged['rm_seeded_columns'] = ' '.join(sorted(set(RATE_FIELDS).intersection(merged)))
            prepared.append(merged)
        return super().create(prepared)

    def write(self, vals):
        if set(RATE_FIELDS).intersection(vals):
            check_manager(self.env)
            # At most four groups, even for mixed spreadsheet or wizard updates.
            for flags, awards in self.grouped(lambda award: award._rate_flags(vals)).items():
                applicable = eligible_values(vals, *flags)
                if applicable:
                    for keys, rows in awards.grouped(lambda r:r.rm_seeded_columns or '').items():
                        marked = set(keys.split()) | set(RATE_FIELDS).intersection(applicable)
                        marked.update((applicable.get('rm_seeded_columns') or '').split())
                        super(PointRates, rows).write(dict(applicable,rm_seeded_columns=' '.join(sorted(marked))))
        else:
            super().write(vals)
        if set(vals).intersection((*RATE_FIELDS, 'is_ribbon', 'is_medal', 'ribbon_id', 'medal_id')):
            invalidate_estimates(self.env)
        return True

    def action_rm_copy_rates(self):
        check_manager(self.env)
        if not self:
            raise ValidationError(_('Select at least one award.'))
        return dict(type='ir.actions.act_window', name=_('Set Selected Point Rates'),
                    res_model='rm.point.rate.wizard', views=[(False,'form')], target='new',
                    context=dict(default_award_ids=[(6, 0, self.ids)]))


class DecorationRates(models.Model):
    _inherit = 'rm.decoration'

    def write(self, vals):
        result = super().write(vals)
        if 'is_ribbon' in vals or 'is_medal' in vals:
            invalidate_estimates(self.env)
        return result


class AttachmentRate(models.Model):
    _inherit = 'rm.attachment'

    rm_device_rate = fields.Float('Attachment rate', company_dependent=True)
    rate_currency_id = fields.Many2one('res.currency', compute='_compute_rate_currency')

    @api.depends_context('company')
    def _compute_rate_currency(self):
        for rec in self:
            rec.rate_currency_id = self.env.company.currency_id

    @api.constrains('rm_device_rate')
    def _check_device_rate(self):
        for rec in self:
            if not isfinite(rec.rm_device_rate) or rec.rm_device_rate < 0:
                raise ValidationError(_('Attachment rates must be finite and nonnegative.'))

    def write(self, vals):
        result = super().write(vals)
        if 'rm_device_rate' in vals:
            invalidate_estimates(self.env)
        return result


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

    @api.depends('award_ids.rm_ribbon_enabled', 'award_ids.rm_medal_enabled',
                 'source_id.rm_ribbon_enabled', 'source_id.rm_medal_enabled')
    def _compute_allowed_rates(self):
        for wizard in self:
            source = wizard.source_id
            wizard.rm_ribbon_enabled = (not source or source.rm_ribbon_enabled) and any(
                award.rm_ribbon_enabled for award in wizard.award_ids)
            wizard.rm_medal_enabled = (not source or source.rm_medal_enabled) and any(
                award.rm_medal_enabled for award in wizard.award_ids)

    @api.onchange('source_id')
    def _copy_source(self):
        if self.source_id:
            source = self.source_id
            active = eligible_values({k: source[k] for k in RATE_FIELDS},
                                     source.rm_ribbon_enabled, source.rm_medal_enabled)
            self.update({k: active.get(k, 0.0) for k in RATE_FIELDS})

    def action_apply(self):
        self.ensure_one()
        check_manager(self.env)
        vals = eligible_values({key: self[key] for key in RATE_FIELDS},
                               self.rm_ribbon_enabled, self.rm_medal_enabled)
        if not vals:
            raise ValidationError(_('The selected awards and source have no active rates in common.'))
        self.award_ids.write(vals)
        if self.use_defaults:
            company = self.env.company.sudo()
            company.rm_new_award_rates = {**(company.rm_new_award_rates or {}), **vals}
        return {'type':'ir.actions.client','tag':'soft_reload'}


class RackSalesOrder(models.Model):
    _inherit = 'sale.order'

    def _get_update_prices_lines(self):
        return super()._get_update_prices_lines().filtered(lambda line: not line.rack_type)


class RackSalesPrice(models.Model):
    _inherit = 'sale.order.line'

    def _compute_price_unit(self):
        # The wizard or bulk workflow supplies the accepted rate for managed lines.
        ordinary = self.filtered(lambda line: not line.rack_type)
        if ordinary:
            super(RackSalesPrice, ordinary)._compute_price_unit()

    def _compute_discount(self):
        ordinary = self.filtered(lambda line: not line.rack_type)
        if ordinary:
            super(RackSalesPrice, ordinary)._compute_discount()
