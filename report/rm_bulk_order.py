from collections import Counter, defaultdict

from odoo import _, models
from odoo.exceptions import UserError

from ..tools.bulk_order import RACK_TYPES


class BulkOrderReports(models.Model):
    _inherit = 'rm.bulk.order'

    def _rm_summary_report_data(self):
        self.ensure_one()
        self.check_access_rights('read')
        self.check_access_rule('read')
        groups = defaultdict(Counter)
        for lines in self._pricing_sets():
            awards = lines._bulk_award_index()
            for line in lines:
                groups[line.rack_type][len(awards.get(line._bulk_design_key(), ()))] += line.product_uom_qty
        if not groups:
            raise UserError(_('Prepare Rack Lines before printing bulk summaries.'))
        result = []
        for kind, label in RACK_TYPES:
            rates = self.rate_ids.filtered(lambda rate: rate.rack_type == kind and rate.points)
            awards = rates.filtered('award_id')
            attachments = rates.filtered('attachment_product_id')
            points = sum(awards.mapped('points'))
            amount = sum(awards.mapped('amount'))
            result.append(
                {
                    'label': _(label),
                    'sizes': sorted(groups[kind].items()),
                    'quantity': sum(groups[kind].values()),
                    'points': sum(size * qty for size, qty in groups[kind].items()),
                    'awards': awards,
                    'attachments': attachments,
                    'award_amount': amount,
                    'attachment_amount': sum(attachments.mapped('amount')),
                    'total': amount + sum(attachments.mapped('amount')),
                    'average': amount / points if points else 0,
                    'mode': self[kind + '_rate_mode'],
                }
            )
        return result
