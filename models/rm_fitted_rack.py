"""One variant per actual combination, without a Cartesian attribute matrix."""
import hashlib
import json
import logging

from odoo import _, api, fields, models, Command
from odoo.exceptions import UserError

from ..tools.fastening import FASTENINGS
from ..tools.production_list import _recipe_signature

_logger = logging.getLogger(__name__)


class Product(models.Model):
    _inherit = 'product.product'

    rm_fitted_key = fields.Char(index=True, readonly=True, copy=False)
    rm_fitted_base_id = fields.Many2one('product.product', readonly=True, copy=False, ondelete='restrict')
    rm_fitted_fastening = fields.Selection(FASTENINGS, readonly=True, copy=False)
    rm_fitted_company_id = fields.Many2one('res.company', readonly=True, copy=False)

    _sql_constraints = [
        ('unique_fitted_rack', 'unique(rm_fitted_key)', 'This fitted rack already exists.'),
    ]


class Rack(models.Model):
    _inherit = 'rm.rack.product'

    @api.model
    def _rm_ribbon_template(self):
        return self.env.ref('ribbon_medal.product_ribbon_rack')

    @api.model
    def _rm_attribute_lines(self):
        template = self._rm_ribbon_template()
        fit = self.env.ref('ribbon_medal.attr_rack_fastening')
        lines = template.attribute_line_ids
        fastening = lines.filtered(lambda l: l.attribute_id == fit)
        combination = lines - fastening
        if len(combination) > 1 or len(fastening) > 1:
            raise UserError(_('Review the Ribbon Rack template attributes before continuing.'))
        return combination, fastening

    @api.model
    def _rm_add_value(self, line, attribute, name):
        value = self.env['product.attribute.value'].create({'attribute_id': attribute.id, 'name': name})
        if not line:
            line = self.env['product.template.attribute.line'].create({
                'product_tmpl_id': self._rm_ribbon_template().id,
                'attribute_id': attribute.id, 'value_ids': [Command.link(value.id)]})
        else:
            line.write({'value_ids': [Command.link(value.id)]})
        return line.product_template_value_ids.filtered(lambda v: v.product_attribute_value_id == value)

    @api.model
    def _rm_setup_ribbon_attributes(self):
        template = self._rm_ribbon_template()
        if not template.rm_is_finished_rack:
            template.rm_is_finished_rack = True
        combination, fastening = self._rm_attribute_lines()
        if fastening:
            return
        if combination and combination.attribute_id.name not in ('Ribbon Rack Combination', 'Rack Combination'):
            raise UserError(_('Unexpected attributes on the Ribbon Rack product. Review the catalogue.'))
        # First collect exact legacy recipe matches while the original display names still exist.
        legacy = self._rm_legacy_fits() if combination else []
        if combination and combination.attribute_id.name == 'Ribbon Rack Combination':
            combination.attribute_id.with_context(lang='en_US').name = 'Rack Combination'
        pin = self.env.ref('ribbon_medal.rack_fit_pin')
        velcro = self.env.ref('ribbon_medal.rack_fit_velcro')
        # Odoo attaches a single new value to existing variants without replacing their IDs.
        line = self.env['product.template.attribute.line'].create({
            'product_tmpl_id': template.id, 'attribute_id': pin.attribute_id.id,
            'sequence': 100, 'value_ids': [Command.link(pin.id)]})
        line.write({'value_ids': [Command.link(velcro.id)]})
        if legacy:
            self._rm_adopt_fits(legacy)

    @api.model
    def _rm_fit_value(self, kind):
        value = self.env.ref('ribbon_medal.rack_fit_' + kind)
        return self._rm_attribute_lines()[1].product_template_value_ids.filtered(
            lambda v: v.product_attribute_value_id == value and v.ptav_active)

    @api.model
    def _rm_pair(self, combination, kind, preview=False):
        template = self._rm_ribbon_template()
        attrs = combination | self._rm_fit_value(kind)
        if len(attrs) != 2 or attrs.product_tmpl_id != template:
            raise UserError(_('Check the rack combination and fastening values.'))
        product = template._get_variant_for_combination(attrs)
        if preview:
            return product.filtered('active')
        if not product:
            product = template._create_product_variant(attrs)
        if not product or not product.active:
            raise UserError(_('Check the archived or excluded rack variant.'))
        return product

    def _rm_base_variant(self, label):
        self.ensure_one()
        template = self._rm_ribbon_template()
        self.env.cr.execute('SELECT id FROM product_template WHERE id = %s FOR UPDATE', [template.id])
        self.invalidate_recordset(['product_id'])
        if self.product_id:
            return self.product_id
        combination, fastening = self._rm_attribute_lines()
        if not fastening:
            self._rm_setup_ribbon_attributes()
        attribute = combination.attribute_id or self.env.ref('ribbon_medal.attr_rack_combination')
        ptav = self._rm_add_value(combination, attribute, label)
        return self._rm_pair(ptav, 'pin')

    def _rm_fitted_variant(self, company, tree, kind, caption, preview, *, extra=False):
        self.ensure_one()
        source = self.product_id
        template = self._rm_ribbon_template()
        if source.product_tmpl_id != template:
            raise UserError(_('Review the catalogue link for this ribbon rack.'))
        Product = self.env['product.product']
        identity = [company.id, kind, _recipe_signature(tree)]
        key = hashlib.sha256(json.dumps(identity).encode()).hexdigest()
        if not preview:
            self.env.cr.execute('SELECT id FROM product_template WHERE id = %s FOR UPDATE', [template.id])
        existing = Product.search([('rm_fitted_key', '=', key), ('product_tmpl_id', '=', template.id)], limit=1)
        if existing:
            return existing
        combination, fastening = self._rm_attribute_lines()
        value = source.product_template_attribute_value_ids.filtered(lambda v: v.attribute_line_id == combination)
        if extra:
            # Different attachments, backing or custom material must not share ordinary stock.
            label = '%s · %s' % (self.product_label or self.name, extra[:10])
            value = combination.product_template_value_ids.filtered(lambda v: v.ptav_active and v.name == label)
            if not value and preview:
                return Product
            if not value:
                value = self._rm_add_value(combination, combination.attribute_id, label)
        variant = self._rm_pair(value, kind or 'pin', preview)
        if not variant or variant == source:
            return variant
        if variant.rm_fitted_key and variant.rm_fitted_key != key:
            raise UserError(_('The configured rack materials changed. Review the original stock before reuse.'))
        if not preview and not variant.rm_fitted_key:
            variant.write(dict(rm_fitted_key=key, rm_fitted_base_id=source.id,
                               rm_fitted_fastening=kind, rm_fitted_company_id=company.id,
                               image_variant_1920=source.image_1920))
        return variant

    @api.model
    def _rm_legacy_fits(self):
        """Identify old products by complete recipe, never by a name or a stock figure."""
        result = []
        template = self._rm_ribbon_template()
        Product = self.env['product.product']
        if not Product.search_count(['|', ('rm_configuration_key', '!=', False),
                                     ('rm_fitted_key', '!=', False)], limit=1):
            return result
        for rack in self.search([('product_id.product_tmpl_id', '=', template.id), ('bom_id', '!=', False)]):
            awards = [a for row in rack._get_own_rows() for a in row]
            plan = dict(awards=[a.id for a in awards],
                        items=[[a.id, a.attachment_id.device_product_tmpl_id.id or False, 1] for a in awards])
            for kind, label in FASTENINGS:
                probe = self.env['sale.order.line'].new(dict(
                    company_id=self.env.company.id, product_id=rack.product_id.id, rack_type='ribbon',
                    product_uom_qty=1, rm_bulk_attachment_plan=plan, rm_fastening_type=kind))
                try:
                    tree = probe._rm_design(preview=True, for_stock=True, legacy_lookup=True)
                except UserError as exc:
                    _logger.warning('Skipping old configuration for rack %s (%s): %s', rack.id, label, exc)
                    continue
                product = Product.browse(tree['product'])
                if product and product != rack.product_id and (product.rm_fitted_key or product.rm_configuration_key):
                    result.append((rack, product, kind, tree.get('_fit_extra')))
        return result

    @api.model
    def _rm_adopt_fits(self, matches):
        """Keep product IDs, stock moves and reservations. Skip ambiguous or incompatible records."""
        template = self._rm_ribbon_template()
        combination, fastening = self._rm_attribute_lines()
        obsolete = self.env['product.attribute.value']
        for rack, product, kind, extra in matches:
            old = product.product_tmpl_id
            if old != template and (
                not old.rm_configuration_key or old.attribute_line_ids or old.product_variant_count != 1
                or old.uom_id != template.uom_id or old.tracking != template.tracking
                or old.categ_id != template.categ_id or old.company_id not in (self.env.company, template.company_id)
                or old.is_storable != template.is_storable
            ):
                _logger.warning('Keeping incompatible historical rack product %s unchanged', product.id)
                continue
            value = rack.product_id.product_template_attribute_value_ids.filtered(
                lambda v: v.attribute_line_id == combination)
            if extra:
                label = '%s · %s' % (rack.product_label or rack.name, extra[:10])
                value = combination.product_template_value_ids.filtered(lambda v: v.ptav_active and v.name == label)
                if not value:
                    value = self._rm_add_value(combination, combination.attribute_id, label)
            pair = value | self._rm_fit_value(kind)
            occupied = template._get_variant_for_combination(pair)
            if occupied and occupied != product:
                _logger.warning('Keeping conflicting historical rack product %s unchanged', product.id)
                continue
            if old == template:
                obsolete |= product.product_template_attribute_value_ids.filtered(
                    lambda v: v.attribute_line_id == combination).product_attribute_value_id
            image = product.with_context(bin_size=False).image_1920
            product.write({'product_tmpl_id': template.id,
                           'product_template_attribute_value_ids': [Command.set(pair.ids)],
                           'rm_fitted_base_id': rack.product_id.id,
                           'rm_fitted_fastening': kind, 'rm_fitted_company_id': self.env.company.id,
                           'image_variant_1920': image})
            if old != template:
                self.env['mrp.bom'].with_context(active_test=False).search([
                    ('product_tmpl_id', '=', old.id), ('product_id', '=', product.id)
                ]).write({'product_tmpl_id': template.id})
                if not old.with_context(active_test=False).product_variant_ids:
                    old.active = False
        if obsolete:
            used = template.with_context(active_test=False).product_variant_ids.product_template_attribute_value_ids
            unused = obsolete - used.product_attribute_value_id
            if unused:
                combination.write({'value_ids': [Command.unlink(v.id) for v in unused]})

    @api.model
    def _rm_draft_variant(self, product, kind):
        """Show the requested fastening on the draft. Exact extras freeze at confirmation."""
        if not product or kind not in ('pin', 'velcro') or product.product_tmpl_id != self._rm_ribbon_template():
            return product
        base = product.rm_fitted_base_id or product
        if kind == 'pin':
            return base
        combination, fastening = self._rm_attribute_lines()
        value = base.product_template_attribute_value_ids.filtered(lambda v: v.attribute_line_id == combination)
        if not value:
            return product
        variant = self._rm_pair(value, kind, preview=True)
        if not variant:
            self.env.cr.execute('SELECT id FROM product_template WHERE id = %s FOR UPDATE', [base.product_tmpl_id.id])
            variant = self._rm_pair(value, kind)
        if variant != base and not variant.rm_fitted_base_id:
            variant.write(dict(rm_fitted_base_id=base.id, rm_fitted_fastening=kind,
                               image_variant_1920=base.image_1920))
        return variant
