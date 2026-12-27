from collections import Counter
from math import isfinite

from odoo import _, api, fields, models
from odoo.exceptions import AccessError, UserError, ValidationError

from ..tools.bulk_order import RACK_TYPES, _eligible_index, _rack_attachments


class BulkAwardRate(models.Model):
    _name = 'rm.bulk.order.rate'
    _description = 'Bulk Order Award Rate'
    _order = 'rack_type, award_id'

    bulk_id = fields.Many2one('rm.bulk.order', required=True, ondelete='cascade', index=True)
    company_id = fields.Many2one(related='bulk_id.company_id', store=True)
    currency_id = fields.Many2one(related='bulk_id.currency_id')
    rack_type = fields.Selection(RACK_TYPES, required=True)
    award_id = fields.Many2one('rm.prb', ondelete='restrict')
    attachment_product_id = fields.Many2one('product.template', string='Attachment', ondelete='restrict')
    individual_rate_set = fields.Boolean(string='Rate Set')
    individual_rate = fields.Float(string='Individual Rate', digits=(16, 6))
    rate = fields.Float(compute='_compute_rate', string='Rate', digits=(16, 6))
    points = fields.Float(compute='_compute_rate')
    amount = fields.Monetary(compute='_compute_rate')

    _sql_constraints = [
        (
            'unique_award_rate',
            'unique(bulk_id, rack_type, award_id)',
            'This award already has a rate for this rack type.',
        ),
        (
            'unique_attachment_rate',
            'unique(bulk_id, rack_type, attachment_product_id)',
            'This attachment already has a rate for this rack type.',
        ),
        (
            'rate_subject',
            'CHECK ((award_id IS NULL) <> (attachment_product_id IS NULL))',
            'Choose one award or attachment.',
        ),
    ]

    rate_enabled = fields.Boolean(compute='_compute_rate_enabled')

    @api.depends('rack_type', 'award_id.rm_ribbon_enabled', 'award_id.rm_medal_enabled')
    def _compute_rate_enabled(self):
        for entry in self:
            entry.rate_enabled = not entry.award_id or entry.award_id._rm_rate_enabled(entry.rack_type)

    def _rate_key(self):
        self.ensure_one()
        if self.attachment_product_id:
            return self.rack_type, 'attachment', self.attachment_product_id.id
        return self.rack_type, 'award', self.award_id.id

    deposit_amount = fields.Monetary(compute='_compute_rate', string='Deposit deduction')

    @api.depends(
        'rate_enabled',
        'attachment_product_id',
        'award_id.rm_ribbon_rate',
        'award_id.rm_tunic_rate',
        'award_id.rm_mini_rate',
        'award_id.rm_tunic_deduction',
        'award_id.rm_mini_deduction',
        'individual_rate',
        'individual_rate_set',
        'bulk_id.line_ids.sale_line_ids.product_id',
        'bulk_id.line_ids.sale_line_ids.product_uom_qty',
        'bulk_id.line_ids.sale_line_ids.state',
        'bulk_id.line_ids.sale_line_ids.rm_cancelled',
        'bulk_id.line_ids.sale_line_ids.rm_snapshot',
        'bulk_id.ribbon_rate_mode',
        'bulk_id.tunic_medal_rate_mode',
        'bulk_id.meskit_medal_rate_mode',
        'bulk_id.ribbon_average_rate',
        'bulk_id.tunic_medal_average_rate',
        'bulk_id.meskit_medal_average_rate',
        'bulk_id.currency_id',
        'bulk_id.sale_order_id',
        'bulk_id.line_ids.excluded',
        'bulk_id.line_ids.prepared_rack_ids.product_id',
        'bulk_id.line_ids.prepared_rack_ids.product_uom_qty',
        'bulk_id.line_ids.pending_quantity_types',
        'bulk_id.line_ids.sale_line_ids.deposited_award_quantities',
        'bulk_id.ribbon_attachment_average_rate',
        'bulk_id.tunic_medal_attachment_average_rate',
        'bulk_id.meskit_medal_attachment_average_rate',
        'bulk_id.line_ids.prepared_rack_ids.rm_bulk_attachment_plan',
        'bulk_id.line_ids.sale_line_ids.rm_bulk_attachment_plan',
    )
    def _compute_rate(self):
        for bulk, entries in self.grouped('bulk_id').items():
            counts = Counter()
            supplied = Counter()
            devices = (
                self.env['rm.attachment']
                .with_context(active_test=False)
                .with_company(bulk.company_id)
                .search([('device_product_tmpl_id', 'in', entries.attachment_product_id.ids)])
                if entries.attachment_product_id
                else []
            )
            device_rates = {device.device_product_tmpl_id.id: device.rm_device_rate for device in devices}
            include_attachments = bool(entries.attachment_product_id)
            for lines in bulk._pricing_sets():
                index = _eligible_index(self.env, lines._bulk_award_index())
                for line in lines:
                    award_ids = index.get(line._bulk_design_key(), ())
                    for award_id in award_ids:
                        counts[line.rack_type, 'award', award_id] += line.product_uom_qty
                    deposits = line._rm_deposit_quantities() if line._name == 'sale.order.line' else {}
                    for key, qty in deposits.items():
                        supplied[line.rack_type, key] += qty
                    if include_attachments:
                        for product, qty in _rack_attachments(line, award_ids, deposits).items():
                            counts[line.rack_type, 'attachment', product.id] += qty
            for entry in entries:
                kind = entry.rack_type
                mode = bulk[kind + '_rate_mode']
                if not entry.rate_enabled:
                    entry.points = entry.rate = entry.deposit_amount = entry.amount = 0.0
                    continue
                entry.points = counts[entry._rate_key()]
                if mode == 'individual':
                    entry.rate = entry.individual_rate
                elif mode == 'average':
                    entry.rate = bulk[
                        kind
                        + ('_attachment_average_rate' if entry.attachment_product_id else '_average_rate')
                    ]
                else:
                    award = entry.award_id.with_company(bulk.company_id)
                    attachment = entry.attachment_product_id.with_company(bulk.company_id)
                    amount = (
                        device_rates.get(attachment.id, 0.0)
                        if attachment
                        else award._rack_component_price(kind)
                    )
                    entry.rate = bulk.company_id.currency_id._convert(
                        amount,
                        bulk.currency_id,
                        bulk.company_id,
                        fields.Date.to_date(bulk.sale_order_id.date_order) or fields.Date.context_today(bulk),
                        round=False,
                    )
                deposited = supplied[kind, entry.award_id.id]
                entry.deposit_amount = 0
                if deposited and kind != 'ribbon':
                    deduction = entry.award_id.with_company(bulk.company_id)._rm_deposit_rate(kind)
                    deduction = bulk.company_id.currency_id._convert(
                        deduction,
                        bulk.currency_id,
                        bulk.company_id,
                        fields.Date.to_date(bulk.sale_order_id.date_order) or fields.Date.context_today(bulk),
                        round=False,
                    )
                    entry.deposit_amount = min(entry.points, deposited) * min(deduction, entry.rate)
                entry.amount = entry.points * entry.rate - entry.deposit_amount

    @api.model_create_multi
    def create(self, vals_list):
        raise AccessError(_('Award rates are generated from the prepared racks.'))

    @api.model
    def _create_award_rates(self, vals_list):
        return super().create(vals_list)

    def write(self, vals):
        if set(vals) - {'individual_rate', 'individual_rate_set'}:
            raise AccessError(_('Only the individual rate can be edited.'))
        if 'individual_rate' in vals and (
            not isfinite(vals['individual_rate']) or vals['individual_rate'] < 0
        ):
            raise ValidationError(_('Enter a finite, nonnegative individual rate.'))
        bulks = self.bulk_id.sorted('id')
        for bulk in bulks:
            bulk._lock_draft()
        if any(not rate.rate_enabled for rate in self):
            raise UserError(_('This award type is inactive. The previous rate is preserved.'))
        if any(rate.bulk_id[rate.rack_type + '_rate_mode'] != 'individual' for rate in self):
            raise UserError(_('Choose Individual mode before editing award rates.'))
        vals = dict(vals)
        if 'individual_rate' in vals:
            vals.setdefault('individual_rate_set', True)
        result = super().write(vals)
        if {'individual_rate', 'individual_rate_set'} & vals.keys():
            for bulk in bulks:
                bulk._apply_point_rates(strict=False)
        return result
