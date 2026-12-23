"""Ribbon fastening is a finished-rack component, independent of award devices."""
from math import isfinite

from odoo import api, fields, models, _
from odoo.exceptions import UserError, ValidationError
from odoo.tools.float_utils import float_compare, float_round

FASTENINGS = [('pin', 'Safety Pin'), ('velcro', 'Velcro')]


def matches(rows, low, high):
    return low <= rows and (not high or rows <= high)


def install_fastener(root, standard_ids, material):
    # Preserve component order and the stock key for an unchanged standard pin.
    children = root['children']
    positions = [i for i, child in enumerate(children) if child['product'] in standard_ids]
    if len(positions) != 1:
        raise UserError(_('Review the FASTENER component on the ribbon rack BOM before confirming.'))
    children[positions[0]] = material


class FasteningRule(models.Model):
    _name = 'rm.fastening.rule'
    _description = 'Ribbon Rack Fastening Rule'
    _order = 'kind, min_rows, id'
    _rec_name = 'product_id'

    active = fields.Boolean(default=True)
    kind = fields.Selection(FASTENINGS, required=True, default='velcro')
    min_rows = fields.Integer(required=True, default=1)
    max_rows = fields.Integer(string='Max Rows (0 = unlimited)', default=0)
    product_id = fields.Many2one('product.product', required=True, ondelete='restrict',
        string='Material / Width', domain=[('is_storable', '=', True), ('company_id', '=', False)])
    length_cm = fields.Float(string='Velcro cm per Rack', default=12)

    @api.constrains('kind', 'active', 'min_rows', 'max_rows', 'product_id', 'length_cm')
    def _check_rules(self):
        for rule in self.filtered('active'):
            if rule.min_rows < 1 or (rule.max_rows and rule.max_rows < rule.min_rows):
                raise ValidationError(_('Enter a valid range starting at one or more rows.'))
            if rule.product_id.company_id:
                raise ValidationError(_('Use a shared stock product for a global fastening rule.'))
            rule._material(rule.kind, rule.product_id, rule.length_cm)
            for other in self.search([('kind', '=', rule.kind), ('id', '!=', rule.id)]):
                if matches(other.min_rows, rule.min_rows, rule.max_rows) or matches(
                        rule.min_rows, other.min_rows, other.max_rows):
                    raise ValidationError(_('Active rules for the same fastening cannot overlap.'))

    @api.model
    def _material(self, kind, product, length):
        if not product or not product.active or not product.is_storable:
            raise UserError(_('Choose an active inventory product for the rack fastening.'))
        pin = kind == 'pin'
        unit = self.env.ref('uom.product_uom_unit' if pin else 'uom.product_uom_cm')
        amount = 1 if pin else length
        if not isfinite(amount) or amount <= 0 or product.uom_id.category_id != unit.category_id:
            raise UserError(_('Use Units for pins and a positive length in centimetres for Velcro.'))
        qty = unit._compute_quantity(amount, product.uom_id, round=False)
        rounded = float_round(qty, precision_rounding=product.uom_id.rounding)
        if rounded <= 0 or float_compare(rounded, qty, precision_digits=8):
            raise UserError(_('The stock unit rounding cannot represent this length or pin quantity.'))
        label = _('Safety Pin × 1') if pin else '%s · %g cm' % (product.display_name, amount)
        return label, dict(product=product.id, name=product.display_name, qty=rounded,
                           uom=product.uom_id.id, children=[])

    @api.model
    def _resolve(self, source, rows):
        kind = source.rm_fastening_type
        if not kind or rows < 1:
            raise UserError(_('Choose Safety Pin or Velcro for a rack with at least one row.'))
        if kind == 'velcro' and source.rm_fastening_override:
            return self._material(kind, source.rm_fastening_product_id, source.rm_fastening_cm)
        rules = self.search([('kind', '=', kind)]).filtered(lambda r: matches(rows, r.min_rows, r.max_rows))
        if len(rules) != 1:
            raise UserError(_('Configure exactly one %s rule for %s ribbon rows.') % (kind, rows))
        return self._material(kind, rules.product_id, rules.length_cm)


class SaleLine(models.Model):
    _inherit = 'sale.order.line'

    rm_fastening_type = fields.Selection(FASTENINGS, string='Fastening')
    rm_fastening_override = fields.Boolean()
    rm_fastening_product_id = fields.Many2one('product.product', check_company=True, ondelete='restrict')
    rm_fastening_cm = fields.Float()
    rm_fastening_extra = fields.Float()

    @api.constrains('rm_fastening_type', 'rm_fastening_override', 'rm_fastening_extra',
                    'rm_fastening_product_id', 'rm_fastening_cm', 'rm_pin_id', 'rack_type')
    def _check_fastening(self):
        for line in self.filtered('rm_fastening_type'):
            if line.rack_type != 'ribbon' or line.rm_pin_id:
                raise ValidationError(_('Choose one fastening for a ribbon rack only.'))
            if line.rm_fastening_override:
                if line.rm_fastening_type != 'velcro' or not isfinite(line.rm_fastening_extra) or line.rm_fastening_extra < 0:
                    raise ValidationError(_('Use a nonnegative surcharge for custom Velcro.'))
                self.env['rm.fastening.rule']._material('velcro', line.rm_fastening_product_id, line.rm_fastening_cm)

    def _rm_fastening_defaults(self):
        self.ensure_one()
        return dict(rm_fastening_type=self.rm_fastening_type,
                    rm_fastening_override=self.rm_fastening_override,
                    rm_fastening_product_id=self.rm_fastening_product_id.id,
                    rm_fastening_cm=self.rm_fastening_cm or 12,
                    rm_fastening_extra=self.rm_fastening_extra)

    def _rm_fastening_charge(self):
        if not (self.rm_fastening_type == 'velcro' and self.rm_fastening_override and self.rm_fastening_extra):
            return 0.0
        return self.company_id.currency_id._convert(self.rm_fastening_extra, self.currency_id,
            self.company_id, fields.Date.to_date(self.order_id.date_order) or fields.Date.context_today(self))
