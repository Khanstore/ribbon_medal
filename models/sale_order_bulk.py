from odoo import _, api, fields, models
from odoo.exceptions import AccessError, UserError

from ..tools.bulk_order import RACK_TYPES


class SaleOrder(models.Model):
    _inherit = 'sale.order'

    rm_split_bulk_id = fields.Many2one(
        'rm.bulk.order', copy=False, readonly=True, check_company=True, index=True, ondelete='restrict'
    )
    rm_bulk_rack_type = fields.Selection(RACK_TYPES, copy=False, readonly=True, string='Rack Type')
    rm_bulk_order_ids = fields.One2many('rm.bulk.order', 'sale_order_id', string='Bulk Orders')

    @api.model_create_multi
    def create(self, vals_list):
        if any({'rm_split_bulk_id', 'rm_bulk_rack_type'} & vals.keys() for vals in vals_list):
            raise AccessError(_('Bulk quotation links are assigned when creating quotations.'))
        return super().create(vals_list)

    @api.model
    def _create_split_bulk_quote(self, vals):
        return super().create(vals)

    def write(self, vals):
        if {'rm_split_bulk_id', 'rm_bulk_rack_type'} & vals.keys():
            raise AccessError(_('Bulk quotation links are assigned when creating quotations.'))
        return super().write(vals)

    def action_confirm(self):
        for bulk in self.rm_bulk_order_ids.sorted('id'):
            bulk._lock_draft()
            if bulk.prepare_cursor:
                raise UserError(_('Finish rack preparation before confirming the quotation.'))
            if bulk.line_ids.filtered('pending_quantity_types'):
                raise UserError(
                    _('Run Prepare Rack Lines and resolve any quantity review before confirming.')
                )
            if bulk.line_ids.filtered(lambda row: row.sale_line_ids and (row.issue or row.rack_issues)):
                raise UserError(_('Resolve the acquisition refresh issues before confirming this quotation.'))
            bulk._apply_point_rates()
        for bulk in self.rm_split_bulk_id.sorted('id'):
            bulk._lock_draft()
            lines = self.filtered(lambda order: order.rm_split_bulk_id == bulk).order_line.filtered(
                'rm_bulk_line_id'
            )
            if any(
                line.rack_type in (line.rm_bulk_line_id.rack_issues or {})
                for line in lines
                if not line.rm_cancelled
            ):
                raise UserError(
                    _('Resolve the acquisition refresh issues on this quotation before confirming.')
                )
            bulk._apply_point_rates(lines=lines.filtered(lambda line: not line.rm_cancelled))
        return super().action_confirm()

    def action_rm_open_split_quote(self):
        self.ensure_one()
        self.check_access('read')
        if self.state in ('draft', 'sent') and not self.locked and self.has_access('write'):
            self.rm_split_bulk_id._lock_draft()
            self.rm_split_bulk_id._apply_point_rates(
                strict=False, lines=self.order_line.filtered('rm_bulk_line_id')
            )
        return {
            'type': 'ir.actions.act_window',
            'res_model': self._name,
            'res_id': self.id,
            'view_mode': 'form',
            'target': 'current',
        }

    def action_rm_bulk_order(self):
        self.ensure_one()
        self.check_access('read')
        Bulk = self.env['rm.bulk.order']
        bulk = self.rm_split_bulk_id or Bulk.search([('sale_order_id', '=', self.id)], limit=1)
        if not bulk:
            self.check_access('write')
            bulk = Bulk.create(
                {
                    'name': _('Bulk Order / %s', self.name),
                    'sale_order_id': self.id,
                    'partner_id': self.partner_id.id,
                    'company_id': self.company_id.id,
                }
            )
        return bulk._open()
