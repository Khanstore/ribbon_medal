from odoo import _, api, fields, models
from odoo.exceptions import AccessError

from ..tools.bulk_order import RACK_TYPES, _rack_award_index, _rack_point_price


class BulkPreparedRack(models.Model):
    _name = 'rm.bulk.order.rack'
    _description = 'Prepared Bulk Order Rack'
    _check_company_auto = True

    rm_bulk_line_id = fields.Many2one('rm.bulk.order.line', required=True, ondelete='cascade', index=True)
    company_id = fields.Many2one(related='rm_bulk_line_id.company_id', store=True, index=True)
    person_id = fields.Many2one(related='rm_bulk_line_id.person_id')
    currency_id = fields.Many2one('res.currency', required=True)
    rack_type = fields.Selection(RACK_TYPES, required=True)
    product_id = fields.Many2one('product.product', required=True, check_company=True, ondelete='restrict')
    name = fields.Text(required=True)
    product_uom_qty = fields.Float(required=True, string='Quantity')
    rm_bulk_attachment_plan = fields.Json(copy=False, readonly=True)
    auto_price_unit = fields.Float(digits='Product Price')
    price_unit = fields.Float(digits='Product Price', string='Unit Price')
    price_ready = fields.Boolean(string='Priced')
    price_subtotal = fields.Monetary(compute='_compute_price_subtotal', string='Subtotal')

    _sql_constraints = [
        (
            'unique_type_per_row',
            'unique(rm_bulk_line_id, rack_type)',
            'This rack type is already prepared for the person.',
        ),
        ('positive_quantity', 'check(product_uom_qty > 0)', 'Prepared rack quantities must be positive.'),
    ]

    @api.depends('price_unit', 'product_uom_qty', 'currency_id')
    def _compute_price_subtotal(self):
        for rack in self:
            rack.price_subtotal = rack.currency_id.round(rack.price_unit * rack.product_uom_qty)

    def _bulk_design_key(self):
        self.ensure_one()
        return self.rack_type, self.product_id.id

    def _bulk_award_index(self):
        return _rack_award_index(self)

    def _bulk_point_price(self, award_ids, rates, strict):
        self.ensure_one()
        return _rack_point_price(self, award_ids, rates, strict, {})

    @api.model_create_multi
    def create(self, vals_list):
        raise AccessError(_('Prepare racks from the bulk order.'))

    def write(self, vals):
        raise AccessError(_('Edit quantities and rates on the bulk order.'))

    def unlink(self):
        raise AccessError(_('Remove prepared racks from the bulk order.'))

    @api.model
    def _create_prepared(self, vals):
        return super().create(vals)

    def _store(self, vals):
        return super().write(vals)

    def _discard(self):
        return super().unlink()
