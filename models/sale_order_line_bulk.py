from odoo import _, api, fields, models
from odoo.exceptions import AccessError, ValidationError

from ..tools.bulk_order import (
    QUANTITY_FIELDS,
    _eligible_index,
    _rack_award_index,
    _rack_point_price,
)


class SaleOrderLine(models.Model):
    _inherit = 'sale.order.line'

    rm_bulk_attachment_plan = fields.Json(copy=False, readonly=True)
    rm_bulk_line_id = fields.Many2one(
        'rm.bulk.order.line', copy=False, readonly=True, check_company=True, index=True, ondelete='restrict'
    )

    _sql_constraints = [
        (
            'unique_bulk_row_kind',
            'unique(rm_bulk_line_id, rack_type)',
            'This person already has a line for this rack type.',
        ),
    ]

    @api.constrains('rm_bulk_line_id', 'order_id', 'person_id', 'rack_type')
    def _check_rm_bulk_line(self):
        for line in self:
            row = line.rm_bulk_line_id
            if row and (
                line.rack_type not in QUANTITY_FIELDS
                or (
                    line.order_id != row.bulk_id.sale_order_id
                    and (
                        line.order_id.rm_split_bulk_id != row.bulk_id
                        or line.order_id.rm_bulk_rack_type != line.rack_type
                    )
                )
                or line.person_id != row.person_id
                or row.excluded
            ):
                raise ValidationError(
                    _('A bulk quotation line must use a rack type and the person of its source row.')
                )

    def write(self, vals):
        if 'rm_bulk_line_id' in vals:
            raise AccessError(_('Bulk links are assigned when preparing quotation lines.'))
        return super().write(vals)

    def _bulk_design_key(self):
        self.ensure_one()
        product = self.product_id
        if self.rack_type == 'ribbon' and not self.rm_snapshot:
            product = product.rm_fitted_base_id or product
        return self.rack_type, (self.rm_snapshot or {}).get('base_product', product.id)

    def _bulk_award_index(self):
        return _rack_award_index(self)

    def _bulk_point_price(self, award_ids, rates, strict):
        self.ensure_one()
        deposits = self._rm_deposit_quantities() if self.rack_type != 'ribbon' else {}
        amount = _rack_point_price(self, award_ids, rates, strict, deposits)
        if amount is None:
            return None
        options = self.rm_backing_id | self.rm_pin_id
        return (
            amount
            + self._rm_fastening_charge()
            + self.company_id.currency_id._convert(
                sum(options.mapped('price_extra')),
                self.currency_id,
                self.company_id,
                fields.Date.to_date(self.order_id.date_order),
                round=False,
            )
        )

    def _apply_rack_person(self):
        super()._apply_rack_person()
        bulk = self.rm_bulk_line_id.bulk_id
        if bulk and self.rack_type and bulk[self.rack_type + '_rate_mode'] != 'auto':
            rates = {rate._rate_key(): rate for rate in bulk.rate_ids}
            index = _eligible_index(self.env, self._bulk_award_index())
            price = self._bulk_point_price(index.get(self._bulk_design_key(), ()), rates, False)
            if price is not None:
                self.price_unit = price
