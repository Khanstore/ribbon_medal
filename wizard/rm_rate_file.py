import csv
from base64 import b64decode, b64encode

from odoo import _, fields, models
from odoo.exceptions import UserError

from ..tools.point_rates import RATE_FIELDS, check_manager, eligible_values
from ..tools.rate_file import HEADERS, TEMPLATE, parse_rates


class RateFile(models.TransientModel):
    _name = 'rm.rate.file'
    _description = 'Update PRB rates from CSV'

    company_id = fields.Many2one('res.company', default=lambda self: self.env.company, required=True)
    template_name = fields.Char(default='point_rates.csv')
    template = fields.Binary(
        string='CSV template', attachment=False, default=lambda self: b64encode(TEMPLATE.read_bytes())
    )
    filename = fields.Char()
    upload = fields.Binary(string='Edited CSV', attachment=False)
    preview = fields.Text()
    has_changes = fields.Boolean()

    def _changes(self):
        self.ensure_one()
        check_manager(self.env)
        if self.company_id != self.env.company:
            raise UserError(_('The active company changed. Open a new CSV review.'))
        try:
            data = self.with_context(bin_size=False, bin_size_upload=False).upload
            rows = parse_rates(b64decode(data) if data else TEMPLATE.read_bytes())
        except (ValueError, csv.Error, OSError) as error:
            raise UserError(_('Cannot read point rates. %s') % error) from error
        updates, descriptions, skipped = [], [], 0
        labels = dict(zip(RATE_FIELDS, HEADERS[2:]))
        for key, values in rows.items():
            if not values:
                continue
            award = self.env.ref(key, raise_if_not_found=False)
            if not award or award._name != 'rm.prb' or not award.exists():
                raise UserError(_('Unknown award %s. Check the External ID.') % key)
            award.check_access('write')
            active = eligible_values(values, award.rm_ribbon_enabled, award.rm_medal_enabled)
            skipped += len(values) - len(active)
            delta = {k: v for k, v in active.items() if v != award[k]}
            if not delta:
                continue
            for kind in ('tunic', 'mini'):
                price, deduction = 'rm_' + kind + '_rate', 'rm_' + kind + '_deduction'
                if delta.get(deduction, award[deduction]) > delta.get(price, award[price]):
                    raise UserError(_('The %s deduction exceeds the price for %s.') % (kind, award.name))
            changes = ', '.join('%s %s → %s' % (labels[k], award[k], value) for k, value in delta.items())
            descriptions.append('%s [%s] — %s' % (award.name, key, changes))
            updates.append((award, delta))
        summary = _('%s awards to update. %s inactive cells skipped.') % (len(updates), skipped)
        return updates, '\n'.join([summary] + descriptions)

    def action_preview(self):
        updates, preview = self._changes()
        self.write({'preview': preview, 'has_changes': bool(updates)})
        return dict(
            type='ir.actions.act_window',
            name=_('Review Point Rates'),
            res_model=self._name,
            res_id=self.id,
            target='new',
            views=[(False, 'form')],
        )

    def action_apply(self):
        updates, preview = self._changes()
        if not updates or self.preview != preview:
            raise UserError(_('Rates or file contents changed. Close and preview the file again.'))
        for award, delta in updates:
            award.write(delta)
        return {'type': 'ir.actions.client', 'tag': 'soft_reload'}
