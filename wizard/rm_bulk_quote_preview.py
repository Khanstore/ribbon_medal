from collections import Counter

from odoo import _, fields, models

from ..tools.bulk_order import RACK_TYPES


class BulkQuotationPreview(models.TransientModel):
    _name = 'rm.bulk.quote.preview'
    _description = 'Review Bulk Quotations'

    bulk_id = fields.Many2one('rm.bulk.order', required=True, readonly=True)
    summary = fields.Text(compute='_compute_preview')
    can_create = fields.Boolean(compute='_compute_preview')

    def _compute_preview(self):
        for wizard in self:
            ready, blocked = wizard.bulk_id._quotation_items()
            counts = Counter(ready.mapped('rack_type'))
            wizard.summary = '\n'.join(
                _(
                    '%(kind)s — %(ready)s ready, %(blocked)s to review',
                    kind=_(label),
                    ready=counts[kind],
                    blocked=blocked[kind],
                )
                for kind, label in RACK_TYPES
            )
            wizard.can_create = bool(ready) and not wizard.bulk_id.prepare_cursor

    def action_create_ready(self):
        self.ensure_one()
        return self.bulk_id._create_ready_quotations()
