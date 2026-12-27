import hashlib
import json
from collections import defaultdict
from copy import deepcopy

from markupsafe import Markup
from odoo import _, api, fields, models
from odoo.exceptions import AccessError, UserError, ValidationError
from odoo.tools.float_utils import float_compare

from ..tools.fastening import install_fastener
from ..tools.production_list import _recipe_signature
from ..tools.workflow_math import deduct_supplied_medals, scaled_recipe
from ..tools.workflow_presentation import render_stock_panels


class SaleOrderLine(models.Model):
    _inherit = 'sale.order.line'

    rm_backing_id = fields.Many2one(
        'rm.rack.accessory', domain=[('kind', '=', 'backing')], check_company=True
    )
    rm_pin_id = fields.Many2one('rm.rack.accessory', domain=[('kind', '=', 'pin')], check_company=True)
    rm_instructions = fields.Text(string='Special Instructions')
    rm_supply_mode = fields.Selection(
        [
            ('stock', 'Reserve Stock Only'),
            ('mixed', 'Reserve Stock + Manufacture Rest'),
            ('manufacture', 'Manufacture Everything'),
        ],
        default='mixed',
        string='Fulfillment Choice',
        required=True,
    )
    rm_status = fields.Selection(
        [
            ('pending', 'Not Started'),
            ('partial', 'Partially Reserved'),
            ('waiting_stock', 'Waiting for Stock'),
            ('reserved', 'Stock Reserved'),
            ('production', 'In Production'),
            ('ready', 'Ready'),
            ('delivered', 'Delivered'),
            ('cancel', 'Cancelled'),
        ],
        compute='_compute_rm_status',
        store=True,
    )
    rm_snapshot = fields.Json(copy=False, readonly=True, string='Confirmed Design')
    rm_move_ids = fields.One2many('stock.move', 'rm_order_line_id', string='Rack Stock Moves')
    rm_production_ids = fields.Many2many(
        'mrp.production', compute='_compute_rm_productions', string='Rack Manufacturing Orders'
    )
    rm_owned_production_ids = fields.One2many('mrp.production', 'rm_order_line_id')
    rm_shared_production_ids = fields.Many2many(
        'mrp.production', 'rm_bulk_mo_sale_line_rel', 'line_id', 'mo_id', copy=False
    )
    rm_usage_recorded = fields.Boolean(copy=False, readonly=True)
    rm_extra_produced_qty = fields.Integer(string='Extra for Stock', copy=False, readonly=True)
    rm_batch_make_qty = fields.Float(copy=False, readonly=True)
    rm_pool_managed = fields.Boolean(copy=False, readonly=True, index=True)

    @api.depends('rm_owned_production_ids', 'rm_shared_production_ids')
    def _compute_rm_productions(self):
        for line in self:
            line.rm_production_ids = line.rm_owned_production_ids | line.rm_shared_production_ids

    rm_stock_details = fields.Html(
        compute='_compute_rm_stock_details', string='Availability and Commitments', sanitize=False
    )
    rm_cancel_reason = fields.Text(string='Cancellation / Recovery Decision', copy=False)
    rm_cancelled = fields.Boolean(copy=False, readonly=True)
    rm_started = fields.Boolean(copy=False, readonly=True)

    @api.constrains(
        'deposited_award_quantities', 'rm_backing_id', 'rm_pin_id', 'product_uom_qty', 'rack_type'
    )
    def _rm_check_configuration(self):
        for line in self.filtered('rack_type'):
            if not line.rm_cancelled and (
                line.product_uom_qty <= 0 or line.product_uom_qty != int(line.product_uom_qty)
            ):
                raise ValidationError(_('Rack quantity must be a positive whole number.'))
            try:
                data = json.loads(line.deposited_award_quantities or '{}')
                if not isinstance(data, dict) or any(
                    int(k) <= 0 or not isinstance(v, int) or v < 0 for k, v in data.items()
                ):
                    raise ValueError()
            except (ValueError, TypeError):
                raise ValidationError(
                    _(
                        'Supplied medal quantities must be a JSON map of award IDs to nonnegative whole quantities.'
                    )
                )
            if (line.rm_backing_id and line.rm_backing_id.kind != 'backing') or (
                line.rm_pin_id and line.rm_pin_id.kind != 'pin'
            ):
                raise ValidationError(_('Choose the correct Backing and Pin option types.'))
            if line.rm_backing_id.replaces_product_ids & line.rm_pin_id.replaces_product_ids:
                raise ValidationError(_('Backing and Pin cannot both replace the same standard material.'))

    def _rm_require_role(self, role):
        if not self.env.su and not (
            self.env.user.has_group('ribbon_medal.group_rm_' + role)
            or self.env.user.has_group('ribbon_medal.group_ribbon_medal_manager')
        ):
            raise AccessError(_('You do not have permission for this rack operation.'))
        operation = 'write' if role == 'sales' else 'read'
        self.check_access_rights(operation)
        self.check_access_rule(operation)

    @api.depends(
        'rm_started',
        'rm_pool_managed',
        'rm_cancelled',
        'rm_supply_mode',
        'rm_move_ids.quantity',
        'rm_move_ids.state',
        'rm_move_ids.picking_id.state',
        'rm_owned_production_ids.state',
        'rm_shared_production_ids.state',
    )
    def _compute_rm_status(self):
        for line in self:
            deliveries = line.rm_move_ids.filtered(
                lambda m: m.sale_line_id == line and not m.raw_material_production_id and m.state != 'cancel'
            )
            if line.rm_cancelled:
                line.rm_status = 'cancel'
            elif (
                deliveries
                and any(m.state not in ('assigned', 'done') for m in deliveries)
                and any(m.quantity > 0 for m in deliveries)
            ):
                line.rm_status = 'partial'
            elif not line.rm_started:
                line.rm_status = 'pending'
            elif deliveries and all(m.state == 'done' for m in deliveries):
                line.rm_status = 'delivered'
            elif line.rm_production_ids.filtered(lambda mo: mo.state not in ('done', 'cancel')):
                line.rm_status = 'production'
            elif deliveries and all(m.state in ('assigned', 'done') for m in deliveries):
                line.rm_status = 'ready' if line.rm_production_ids else 'reserved'
            elif line.rm_pool_managed:
                line.rm_status = 'pending'
            elif line.rm_supply_mode == 'stock' and not line.rm_production_ids:
                line.rm_status = 'waiting_stock'
            else:
                line.rm_status = 'production'

    def _action_launch_stock_rule(self, previous_product_uom_qty=False):
        # Rack fulfillment is deliberately initiated by staff, never sale confirmation.
        ordinary = self.filtered(lambda line: not line.rack_type)
        if ordinary:
            return super(SaleOrderLine, ordinary)._action_launch_stock_rule(previous_product_uom_qty)
        return True

    def _rm_catalog_bom(self, product, preview=False):
        # A stale generated BOM may still contain old, incompatible rule units.
        # Rebuild only such BOMs using current rules; retain the old record for history.
        for model in ('rm.rack.product', 'rm.medal.rack', 'rm.rack.line', 'rm.medal.part'):
            record = self.env[model].search([('product_id', '=', product.id)], limit=1)
            if record:
                old = record.bom_id
                invalid = old and (
                    old.product_uom_id.category_id != product.uom_id.category_id
                    or any(
                        row.product_uom_id.category_id != row.product_id.uom_id.category_id
                        for row in old.bom_line_ids
                    )
                )
                if not old or invalid:
                    if preview:
                        raise UserError(_('Review the bill of materials for %s.', product.display_name))
                    record._build_bom()
                    if old and old != record.bom_id:
                        old.active = False
                return record.bom_id
        return self.env['mrp.bom']._bom_find(product, company_id=self.company_id.id).get(product)

    def action_rm_review_units(self):
        if not (self.env.su or self.env.user.has_group('ribbon_medal.group_ribbon_medal_manager')):
            raise AccessError(_('A Ribbon Medal Manager must review material units.'))
        wizard = self.env['rm.material.uom.wizard'].create({})
        wizard._load_issues()
        return {
            'type': 'ir.actions.act_window',
            'res_model': wizard._name,
            'res_id': wizard.id,
            'name': _('Material Unit Review'),
            'view_mode': 'form',
            'target': 'new',
        }

    def _rm_bom_tree(self, product, path=(), preview=False):
        if product.id in path:
            raise UserError(_('A circular rack bill of materials was found.'))
        bom = self._rm_catalog_bom(product, preview=preview)
        node = {
            'product': product.id,
            'name': product.display_name,
            'qty': 1.0,
            'uom': product.uom_id.id,
            'children': [],
        }
        if bom:
            # Rack-generated BOMs use explicit variants and no operation/variant exclusions.
            for component in bom.bom_line_ids:
                if component._skip_bom_line(product):
                    continue
                child = self._rm_bom_tree(component.product_id, path + (product.id,), preview=preview)
                converter = self.env['rm.product.sync.mixin']
                try:
                    output_qty = converter._rm_inventory_quantity(
                        product, bom.product_qty, bom.product_uom_id
                    )
                    child['qty'] = (
                        converter._rm_inventory_quantity(
                            component.product_id, component.product_qty, component.product_uom_id
                        )
                        / output_qty
                    )
                except UserError as error:
                    raise UserError(
                        _('BOM "%(bom)s": %(issue)s') % {'bom': bom.display_name, 'issue': str(error)}
                    ) from error
                node['children'].append(child)
        return node

    def _rm_design(self, preserve_legacy=False, preview=False, catalogue_cache=None, for_stock=False, legacy_lookup=False):
        self.ensure_one()
        person = self.person_id or self.order_id.person_id
        if not person and not for_stock:
            raise UserError(_('Select a person first.'))
        # Existing line product is deliberate: confirmation must not silently pick newer awards.
        product = self.product_id
        if self.rack_type == 'ribbon':
            product = product.rm_fitted_base_id or product
        rack_model = 'rm.rack.product' if self.rack_type == 'ribbon' else 'rm.medal.rack'
        # Never share a mutable recipient recipe, even between identical products.
        cache = catalogue_cache if catalogue_cache is not None and not preview else {}
        key = (self.company_id.id, rack_model, product.id)
        if key not in cache:
            rack = self.env[rack_model].search([('product_id', '=', product.id)], limit=1)
            if not rack:
                raise UserError(_('Re-select the person to resolve a specific rack design.'))
            if not preview and not rack.bom_id:
                rack._build_bom()
            cache[key] = (rack, self._rm_bom_tree(product, preview=preview))
        rack, catalogue = cache[key]
        root = deepcopy(catalogue)
        options = self.rm_backing_id | self.rm_pin_id
        for option in options:
            replaced = [False]

            def replace(node):
                for child in node['children']:
                    if child['product'] in option.replaces_product_ids.ids:
                        old = self.env['product.product'].browse(child['product'])
                        child.update(
                            product=option.product_id.id,
                            name=option.product_id.display_name,
                            qty=old.uom_id._compute_quantity(child['qty'], option.product_id.uom_id),
                            uom=option.product_id.uom_id.id,
                            children=[],
                        )
                        replaced[0] = True
                    else:
                        replace(child)

            replace(root)
            if option.replaces_product_ids and not replaced[0]:
                raise UserError(
                    _('Option %s does not match any standard material in this rack.') % option.display_name
                )
            if not option.replaces_product_ids:
                root['children'].append(
                    {
                        'product': option.product_id.id,
                        'name': option.product_id.display_name,
                        'qty': option.quantity,
                        'uom': option.product_id.uom_id.id,
                        'children': [],
                    }
                )
        fastening = ''
        fit_extra = False
        if (
            self.rack_type == 'ribbon'
            and rack.rack_line_ids
            and not (preserve_legacy or self.rm_fastening_type or self.rm_pin_id)
        ):
            raise UserError(_('Open Configure Rack and select Safety Pin or Velcro before confirming.'))
        if self.rack_type == 'ribbon' and self.rm_fastening_type:
            rule_key = (key, 'fastener', self.rm_fastening_type, len(rack.rack_line_ids))
            if self.rm_fastening_override:
                fastening, material = self.env['rm.fastening.rule']._resolve(self, len(rack.rack_line_ids))
            else:
                if rule_key not in cache:
                    cache[rule_key] = self.env['rm.fastening.rule']._resolve(self, len(rack.rack_line_ids))
                fastening, material = cache[rule_key]
            if (key, 'standard') not in cache:
                template = self.env['rm.set.template'].search([('category', '=', 'ribbon_rack')], limit=1)
                standard = template.component_rule_ids.filtered(
                    lambda r: r.scope == 'per_rack' and r.category_id.code == 'FASTENER'
                )
                cache[key, 'standard'] = standard.mapped('default_product_id.product_variant_id').ids
            standard = cache[key, 'standard']
            install_fastener(root, standard, deepcopy(material))
        # Different recipes need distinct identities at EVERY assembly level.
        # A backing change inside a row must not reuse a standard row from stock.
        original = {}

        def remember(node):
            original[node['product']] = json.dumps(node, sort_keys=True)
            for child in node['children']:
                remember(child)

        if (key, 'original') not in cache:
            remember(catalogue)
            cache[key, 'original'] = original
        original = cache[key, 'original']
        self._rm_add_missing_attachments(root, rack, person=person, repair_variant=not preview)

        if self.rack_type == 'ribbon' and (options or self.rm_fastening_override or
                len(root['children']) != len(catalogue['children'])):
            # Configuration suffix is independent of standard fastening, so a pin
            # and Velcro share the same value when all other materials match.
            parts = [child for child in root['children'] if not fastening or
                     child['product'] != material['product'] or self.rm_fastening_override]
            def fingerprint(part):
                return (part['product'], part['qty'], part['uom'], sorted(map(fingerprint, part['children'])))
            fit_extra = hashlib.sha256(json.dumps(sorted(map(fingerprint, parts))).encode()).hexdigest()

        def identify(node):
            for child in node['children']:
                identify(child)
                if preview and not child['product']:
                    node['product'] = False
                    return
            if not node['children'] or json.dumps(node, sort_keys=True) == original.get(node['product']):
                return
            key = hashlib.sha256(json.dumps([self.company_id.id, node], sort_keys=True).encode()).hexdigest()
            fitted_key = ('fitted-rack', key, self.rm_fastening_type)
            if node is root and self.rack_type == 'ribbon' and fitted_key in cache:
                node['product'], node['name'] = cache[fitted_key]
                return
            if node is root and self.rack_type == 'ribbon':
                if legacy_lookup:
                    if not preview:
                        raise UserError(_('Historical rack lookup is read only.'))
                    old = self.env['product.template'].search([('rm_configuration_key', '=', key)], limit=1)
                    identity = [self.company_id.id, self.rm_fastening_type, _recipe_signature(node)]
                    earlier = hashlib.sha256(json.dumps(identity).encode()).hexdigest()
                    fitted = old.product_variant_id or self.env['product.product'].search(
                        [('rm_fitted_key', '=', earlier)], limit=1)
                    node['_fit_extra'] = fit_extra
                else:
                    fitted = rack._rm_fitted_variant(self.company_id, node, self.rm_fastening_type,
                                                     fastening, preview, extra=fit_extra)
                node.update(product=fitted.id, name=fitted.display_name if fitted else node['name'])
                if not preview:
                    cache[fitted_key] = node['product'], node['name']
                return
            if not preview:
                self.env.cr.execute('SELECT pg_advisory_xact_lock(hashtext(%s))', [key])
            template = self.env['product.template'].search([('rm_configuration_key', '=', key)], limit=1)
            if preview and not template:
                node['product'] = False
                return
            if not template:
                source = self.env['product.product'].browse(node['product'])
                template = self.env['product.template'].create(
                    {
                        'name': node['name']
                        + ' / '
                        + ', '.join(
                            options.mapped('name') + ([fastening] if fastening and node is root else [])
                        ),
                        'company_id': self.company_id.id,
                        'rm_configuration_key': key,
                        'type': 'consu',
                        'is_storable': True,
                        'sale_ok': True,
                        'purchase_ok': False,
                        'uom_id': source.uom_id.id,
                        'uom_po_id': source.uom_id.id,
                        'rm_is_finished_rack': source.rm_is_finished_rack,
                        'image_1920': source.image_1920,
                    }
                )
            node['product'] = template.product_variant_id.id
            node['name'] = template.display_name

        identify(root)
        if for_stock:
            return root
        if preview:
            return self.env['product.product'].browse(root['product'])
        if (key, 'details') not in cache:
            cache[key, 'details'] = self._rm_report_rack_details()
        return {
            'tree': root,
            'base_product': product.id,
            'person': person.id,
            'person_name': person.display_name,
            'person_rank': person.rank_id.name or '',
            'person_bp': person.id_number or '',
            'description': self.name,
            'instructions': self.rm_instructions or '',
            'rack_details': deepcopy(cache[key, 'details']),
            'attachments_in_recipe': True,
            'backing_name': self.rm_backing_id.display_name or '',
            'pin_name': fastening or self.rm_pin_id.display_name or '',
            'ribbons': [
                award.ribbon_id.display_name or award.display_name
                for row in rack._get_own_rows()
                for award in row
            ]
            if self.rack_type == 'ribbon'
            else [],
            'medals': ' + '.join(
                entry.award_id.medal_id.display_name
                for entry in rack.part_id.award_ids.sorted('sequence', reverse=True)
                if entry.award_id.medal_id
            )
            if self.rack_type != 'ribbon'
            else '',
            'deposits': self._rm_deposit_quantities(),
            'quantity': self.product_uom_qty,
            'price': self.price_unit,
        }

    def _rm_add_missing_attachments(self, root, rack, person, repair_variant=True):
        from ..tools.bulk_order import _rack_attachment_plan

        if self.rack_type == 'ribbon':
            awards = [award.id for row in rack._get_own_rows() for award in row]
        else:
            awards = [row.award_id.id for row in rack.part_id.award_ids]
        saved = self.rm_bulk_attachment_plan or {}
        plan = (
            saved['items']
            if saved.get('awards') == awards
            else _rack_attachment_plan(self, awards, person=person)
        )
        required = defaultdict(float)
        products = {}
        for _award, template_id, occurrences in plan:
            if not template_id:
                continue
            template = (
                self.env['product.template'].with_context(active_test=False).browse(template_id).exists()
            )
            size = 'S' if self.rack_type == 'meskit_medal' else 'L'
            variant = template.product_variant_ids.filtered(
                lambda product: any(
                    value.attribute_id.name == 'Size' and value.product_attribute_value_id.name == size
                    for value in product.product_template_attribute_value_ids
                )
            )[:1]
            if not variant and template and repair_variant:
                variant = rack._get_size_variant(template, size)
            if not variant:
                raise UserError(
                    _('Configure the attachment product size for %s.')
                    % (template.display_name if template else template_id)
                )
            products[variant.id] = variant
            required[variant.id] += occurrences

        def subtract_existing(node, factor):
            for child in node['children']:
                qty = factor * child['qty']
                if child['product'] in required:
                    required[child['product']] -= qty
                subtract_existing(child, qty)

        subtract_existing(root, 1)
        for product_id, qty in sorted(required.items()):
            if qty > 0:
                product = products[product_id]
                root['children'].append(
                    {
                        'product': product_id,
                        'name': product.display_name,
                        'qty': qty,
                        'uom': product.uom_id.id,
                        'children': [],
                    }
                )

    def _rm_freeze_design(self, preserve_legacy=False, catalogue_cache=None):
        self.ensure_one()
        if self.rm_snapshot:
            return
        if self.product_uom_qty <= 0 or self.product_uom_qty != int(self.product_uom_qty):
            raise UserError(_('Rack quantities must be positive whole numbers.'))
        design = self._rm_design(preserve_legacy=preserve_legacy, catalogue_cache=catalogue_cache)
        self._rm_tree_for_quantity(design)
        self._rm_write_control(
            {
                'rm_snapshot': design,
                'product_id': design['tree']['product'],
                'price_unit': self.price_unit,
                'name': self.name,
                'person_id': design['person'],
            }
        )

    def _rm_lock(self):
        if not self:
            return
        self.flush_recordset()
        self.env.cr.execute(
            'SELECT id FROM sale_order_line WHERE id IN %s ORDER BY id FOR UPDATE', [tuple(self.ids)]
        )
        self.invalidate_recordset()

    def _rm_preview_manufacturing_tree(self):
        self.ensure_one()
        snapshot = self.rm_snapshot
        if not snapshot or snapshot.get('attachments_in_recipe'):
            return self._rm_tree_for_quantity(snapshot)
        design = deepcopy(snapshot)
        catalogue = self.env['rm.rack.product' if self.rack_type == 'ribbon' else 'rm.medal.rack']
        rack = catalogue.search([('product_id', '=', snapshot.get('base_product'))], limit=1)
        if rack:
            self._rm_add_missing_attachments(
                design['tree'], rack, person=self.person_id or self.order_id.person_id, repair_variant=False
            )
        return self._rm_tree_for_quantity(design)

    def _rm_tree_for_quantity(self, design=None, production_qty=None):
        self.ensure_one()
        design = design or self.rm_snapshot or self._rm_design()
        try:
            root = scaled_recipe(design['tree'], self.product_uom_qty if production_qty is None else production_qty)
        except ValueError as error:
            raise UserError(str(error)) from error
        # Deposits are TOTAL quantities for this sale line, never per-rack deductions.
        remaining = defaultdict(float)
        if self.rack_type != 'ribbon':
            size = 'L' if self.rack_type == 'tunic_medal' else 'S'
            for award_id, qty in design['deposits'].items():
                award = self.env['rm.prb'].browse(int(award_id))
                variant = self.env['rm.medal.rack']._get_size_variant(
                    award.medal_id.medal_product_tmpl_id, size
                )
                if variant:
                    remaining[variant.id] += qty
        try:
            return deduct_supplied_medals(root, remaining)
        except ValueError as error:
            raise UserError(str(error)) from error

    def _rm_stock_product(self, product):
        return product.with_company(self.company_id).with_context(warehouse=self.order_id.warehouse_id.id)

    @api.depends(
        'product_id',
        'product_uom_qty',
        'rm_backing_id',
        'rm_pin_id',
        'deposited_award_quantities',
        'rm_supply_mode',
        'rm_fastening_type',
        'rm_fastening_override',
        'rm_fastening_product_id',
        'rm_fastening_cm',
    )
    def _compute_rm_stock_details(self):
        panels = []
        company_products = defaultdict(set)
        for line in self:
            if not line.rack_type:
                line.rm_stock_details = False
                continue
            try:
                tree = line._rm_tree_for_quantity()
            except UserError as error:
                line.rm_stock_details = Markup('<p>%s</p>') % str(error)
                continue
            requirements = defaultdict(float)
            names = {}
            assembly_products = {tree['product']}

            def collect(node):
                if node['children']:
                    assembly_products.add(node['product'])
                requirements[node['product']] += node['qty']
                names[node['product']] = node['name']
                for child in node['children']:
                    collect(child)

            collect(tree)
            panels.append((line, requirements, names, assembly_products))
            company_products[line.company_id.id].update(requirements)

        # Commitments include all warehouses in the line's company, as before.
        # Keep search order even for panels containing several different products.
        indexed = defaultdict(list)
        for company, product_ids in company_products.items():
            moves = self.env['stock.move'].search(
                [
                    ('company_id', '=', company),
                    ('product_id', 'in', sorted(product_ids)),
                    ('state', 'not in', ['done', 'cancel']),
                    '|',
                    ('sale_line_id', '!=', False),
                    ('rm_order_line_id', '!=', False),
                ]
            )
            labels = dict(moves._fields['state']._description_selection(self.env)) if moves else {}
            seen = set()
            for position, move in enumerate(moves):
                other = move.rm_order_line_id or move.sale_line_id
                product_id = move.product_id.id
                key = (other.id, product_id)
                if key in seen:
                    continue
                seen.add(key)
                entry = (
                    other.order_id.name,
                    (other.person_id or other.order_id.person_id).display_name or '',
                    move.product_id.display_name,
                    labels.get(move.state, move.state),
                )
                indexed[company, product_id].append((position, entry))

        commitments_by_design = {}
        for line, requirements, names, assembly_products in panels:
            items = []
            # One recordset keeps quantity prefetch scoped to this warehouse and company.
            products = line._rm_stock_product(self.env['product.product'].browse(list(requirements)))
            for product in products:
                product_id = product.id
                needed = requirements[product_id]
                available = product.free_qty
                status = (
                    _('Untracked inventory')
                    if not product.is_storable
                    else (
                        _('Out of Stock')
                        if available <= 0
                        else _('Low Stock')
                        if available < product.rm_low_stock_min
                        else _('Available')
                    )
                )
                items.append(
                    {
                        'name': names[product_id],
                        'unit': product.uom_id.name,
                        'required': needed,
                        'on_hand': product.qty_available,
                        'reserved': max(0, product.qty_available - available),
                        'available': available,
                        'shortage': max(0, needed - available),
                        'status': status,
                        'assembly': product_id in assembly_products,
                    }
                )
            company = line.company_id.id
            key = (company, frozenset(requirements))
            if key not in commitments_by_design:
                matches = [item for pid in requirements for item in indexed[company, pid]]
                commitments_by_design[key] = [entry for _, entry in sorted(matches)]
            commitments = commitments_by_design[key]
            line.rm_stock_details = render_stock_panels(items, commitments)

    def action_rm_refresh_stock(self):
        return {'type': 'ir.actions.client', 'tag': 'soft_reload'}

    def action_rm_open(self):
        self.ensure_one()
        return {
            'type': 'ir.actions.act_window',
            'name': _('Rack Workbench'),
            'res_model': self._name,
            'res_id': self.id,
            'view_mode': 'form',
            'views': [(self.env.ref('ribbon_medal.view_rm_workbench_form').id, 'form')],
        }

    def _rm_allocated_racks(self):
        self.ensure_one()
        moves = self.rm_move_ids.filtered(
            lambda m: (
                m.state != 'cancel'
                and m.sale_line_id == self
                and m.product_id == self.product_id
                and m.picking_id.picking_type_code == 'outgoing'
            )
        )
        return min(
            self.product_uom_qty,
            sum(
                m.product_uom._compute_quantity(m.quantity, self.product_id.uom_id, round=False)
                for m in moves
            ),
        )

    def _rm_ensure_delivery(self):
        """Ensure delivery moves for rack lines from a single sale order."""
        Move = self.env['stock.move']
        if not self:
            return Move
        order = self.order_id
        order.ensure_one()
        self._rm_lock()
        order.invalidate_recordset(['state'])
        if order.state != 'sale':
            return Move
        lines = self.filtered(lambda line: line.rack_type and not line.rm_cancelled)
        existing = lines.rm_move_ids.filtered(
            lambda move: (
                move.sale_line_id == move.rm_order_line_id
                and move.picking_id.picking_type_code == 'outgoing'
                and move.state != 'cancel'
            )
        )
        missing = lines - existing.rm_order_line_id
        if not missing:
            return existing

        picking = order._rm_get_delivery_picking(missing[:1])
        moves = Move.create(
            [
                {
                    'name': line.name,
                    'product_id': line.product_id.id,
                    'product_uom_qty': line.product_uom_qty,
                    'product_uom': line.product_id.uom_id.id,
                    'location_id': picking.location_id.id,
                    'location_dest_id': picking.location_dest_id.id,
                    'picking_id': picking.id,
                    'company_id': picking.company_id.id,
                    'sale_line_id': line.id,
                    'group_id': picking.group_id.id,
                    'rm_order_line_id': line.id,
                    'procure_method': 'make_to_stock',
                }
                for line in missing
            ]
        )
        # Keep separate stock moves even when recipients have identical rack designs.
        moves._action_confirm(merge=False)
        return existing | moves

    def action_rm_confirm_order(self):
        self._rm_require_role('sales')
        orders = self.order_id
        if not orders or any(order.state not in ('draft', 'sent') for order in orders):
            raise UserError(_('Only draft or sent quotations can be confirmed here.'))
        orders.action_confirm()
        return {'type': 'ir.actions.client', 'tag': 'soft_reload'}

    def action_rm_start_with_extra(self):
        self.ensure_one()
        self._rm_require_role('sales')
        self._rm_require_role('production')
        return self.order_id._rm_open_production_preview(self)

    def action_rm_start(self):
        self._rm_require_role('sales')
        self._rm_lock()
        for line in self:
            tree, missing, move = line._rm_start_allocation()
            order = line.order_id
            if missing > 0:
                line._rm_manufacture_tree(tree, missing, move, force=line.rm_supply_mode == 'manufacture')
            order.message_post(
                body=_('Rack line %s: fulfillment started using %s.') % (line.id, line.rm_supply_mode)
            )
        return {'type': 'ir.actions.client', 'tag': 'soft_reload'}

    def _rm_start_allocation(self, delivery_moves=None):
        self.ensure_one()
        if self.rack_unit_id or self.tunic_medal_rack_unit_id or self.meskit_medal_rack_unit_id:
            raise UserError(
                _(
                    'This is a legacy issued line. Finish or cancel its existing work before creating replacement work.'
                )
            )
        if not self.rack_type or self.order_id.state != 'sale' or self.rm_cancelled or self.rm_started:
            raise UserError(_('Select confirmed rack lines which have not already started.'))
        if self.rm_supply_mode != 'stock':
            self._rm_require_role('production')
        if not self.rm_snapshot or not self.rm_snapshot.get('attachments_in_recipe'):
            # A legacy upgrade may cancel the original move and replace the product.
            delivery_moves = None
            if self.rm_snapshot:
                self._rm_upgrade_unstarted_recipe()
        self._rm_freeze_design()
        deposits = self._rm_deposit_quantities()
        if deposits and self.rm_supply_mode == 'stock':
            raise UserError(_('Use a manufacturing choice when customer-supplied medals must be installed.'))
        tree = self._rm_tree_for_quantity()
        product = self.env['product.product'].browse(tree['product'])
        if not product.is_storable:
            raise UserError(_('Enable Track Inventory on the finished rack product.'))
        move = delivery_moves
        if not move or any(
            m.state == 'cancel' or m.sale_line_id != self or m.rm_order_line_id != self
            or m.product_id != product or m.picking_id.picking_type_code != 'outgoing'
            for m in move
        ):
            move = self._rm_ensure_delivery()
        if not move or any(item.state == 'done' for item in move):
            raise UserError(_('This rack line needs an active delivery move before production can start.'))
        self._rm_write_control({'rm_started': True})
        if self.rm_supply_mode != 'manufacture' and not deposits:
            move._action_assign()
        else:
            move._do_unreserve()
        reserved = sum(move.mapped('quantity'))
        missing = max(0, self.product_uom_qty - reserved)
        if (
            self.rm_supply_mode == 'stock'
            and float_compare(missing, 0, precision_rounding=product.uom_id.rounding) > 0
        ):
            raise UserError(
                _(
                    'Not enough exact matching stock. Choose Reserve Stock + Manufacture Rest or Manufacture Everything.'
                )
            )
        return tree, missing, move

    def _rm_upgrade_unstarted_recipe(self):
        snapshot = self.rm_snapshot
        if not snapshot.get('base_product'):
            return
        existing = self.rm_move_ids.filtered(
            lambda move: move.sale_line_id == self and move.state != 'cancel'
        )
        if any(move.state == 'done' or move.quantity or move.picked for move in existing):
            return
        base = self.env['product.product'].browse(snapshot['base_product'])
        catalogue = self.env['rm.rack.product' if self.rack_type == 'ribbon' else 'rm.medal.rack']
        rack = catalogue.search([('product_id', '=', base.id)], limit=1)
        if not rack:
            return
        tree = deepcopy(snapshot['tree'])
        self._rm_add_missing_attachments(tree, rack, person=self.person_id or self.order_id.person_id)
        if tree == snapshot['tree']:
            return
        existing._action_cancel()
        self._rm_write_control({'rm_snapshot': False, 'product_id': base.id})
        self._rm_freeze_design(preserve_legacy=True)

    def _rm_manufacture_tree(self, node, quantity, destination, force=False, batch_lines=None,
                             stock_warehouse=None, pool_allocations=None, pool_origin=None, supporting=False):
        """Create isolated MOs for a fixed recipe; standard moves own reservations."""
        product = self.env['product.product'].browse(node['product'])
        if not node['children']:
            return False  # Purchased materials remain shortages until received.
        factor = quantity / node['qty']
        children = [child for child in node['children'] if child['qty'] > 0]
        if not children:
            raise UserError(_('The manufacturing recipe has no stock components.'))
        products = self.env['product.product'].browse([child['product'] for child in children])
        untracked = products.filtered(lambda material: not material.is_storable)
        if untracked:
            raise UserError(
                _('Enable Track Inventory for materials actually used by this MO: %s')
                % ', '.join(untracked.mapped('display_name'))
            )
        warehouse = stock_warehouse or self.order_id.warehouse_id
        origin = _('Ready Stock') if stock_warehouse else (pool_origin or self.order_id.name)
        owner_id = False if stock_warehouse else self.id
        bom = self.env['mrp.bom'].create(
            {
                'product_tmpl_id': product.product_tmpl_id.id,
                'product_id': product.id,
                'product_qty': quantity,
                'product_uom_id': product.uom_id.id,
                'company_id': self.company_id.id,
                'type': 'normal',
                'active': False,
                'code': '%s / frozen' % origin if stock_warehouse else '%s / line %s / frozen' % (origin, self.id),
                'bom_line_ids': [
                    (
                        0,
                        0,
                        {
                            'product_id': child['product'],
                            'product_qty': child['qty'] * factor,
                            'product_uom_id': child['uom'],
                        },
                    )
                    for child in children
                ],
            }
        )
        mo = self.env['mrp.production'].create(
            {
                'product_id': product.id,
                'product_qty': quantity,
                'product_uom_id': product.uom_id.id,
                'bom_id': bom.id,
                'company_id': self.company_id.id,
                'picking_type_id': warehouse.manu_type_id.id,
                'origin': origin,
                'rm_order_line_id': owner_id,
                'rm_recipe_level': 'support' if supporting else 'finished',
                'rm_pool_allocations': {str(k): v for k, v in pool_allocations.items()} if pool_allocations else False,
                'rm_batch_line_ids': [(6, 0, batch_lines.ids)] if batch_lines else False,
                'location_src_id': warehouse.lot_stock_id.id,
                'location_dest_id': warehouse.lot_stock_id.id,
            }
        )
        # Explicit stock links without MTO procurement, which would create duplicate MOs.
        mo.move_raw_ids.write({'procure_method': 'make_to_stock', 'rm_order_line_id': owner_id})
        mo.move_finished_ids.write(
            {'move_dest_ids': [(4, move.id) for move in destination], 'rm_order_line_id': owner_id}
        )
        mo.action_confirm()
        child_by_product = {child['product']: child for child in children}
        for raw in mo.move_raw_ids:
            child = child_by_product.get(raw.product_id.id)
            if not child or not child['children']:
                continue
            if force:
                raw._do_unreserve()
            else:
                raw._action_assign()
            missing = raw.product_uom_qty - (0 if force else raw.quantity)
            if missing > 0:
                self._rm_manufacture_tree(child, missing, raw, force=force, batch_lines=batch_lines,
                                          stock_warehouse=stock_warehouse, pool_origin=pool_origin, supporting=True)
        mo.message_post(
            body=origin if stock_warehouse else _('Frozen rack design. Special instructions: %s') % (self.rm_instructions or '-')
        )
        return mo

    def action_rm_revise(self):
        self._rm_require_role('sales')
        self._rm_lock()
        for line in self:
            if (
                line.rm_production_ids
                or line.rm_cancelled
                or line.rm_move_ids.filtered(lambda m: m.state == 'done')
            ):
                raise UserError(
                    _(
                        'This line can only be cancelled because manufacturing or delivery has already occurred.'
                    )
                )
            line.rm_move_ids.filtered(lambda m: m.state not in ('done', 'cancel'))._action_cancel()
            if line.order_id.state != 'sale' or not line.rm_snapshot:
                raise UserError(_('Only a confirmed frozen line can be revised.'))
            line.order_id.message_post(
                body=Markup('<p>Previous rack design for line %s:</p><pre>%s</pre>')
                % (line.id, json.dumps(line.rm_snapshot, ensure_ascii=False, indent=2))
            )
            base_product = line.rm_snapshot.get('base_product', line.product_id.id)
            line._rm_write_control({'rm_snapshot': False, 'rm_started': False, 'rm_pool_managed': False, 'product_id': base_product})
            line.order_id.message_post(
                body=_('Explicit revision opened for rack line %s. Previous reservations released.') % line.id
            )
        return {'type': 'ir.actions.client', 'tag': 'soft_reload'}

    def action_rm_cancel(self):
        self._rm_require_role('sales')
        (self | self.rm_shared_production_ids.rm_batch_line_ids)._rm_lock()
        batch_lines = self.rm_shared_production_ids.filtered(
            lambda mo: mo.state not in ('done', 'cancel')
        ).rm_batch_line_ids
        if batch_lines.filtered(lambda line: not line.rm_cancelled) - self:
            raise UserError(
                _(
                    'Cancel the sales order or all active rack lines sharing the open manufacturing batch together.'
                )
            )
        for line in self:
            if line.rm_move_ids.filtered(lambda m: m.sale_line_id == line and m.state == 'done'):
                raise UserError(_('Use the standard return and credit-note process for delivered racks.'))
            consumed = line.rm_production_ids.filtered(
                lambda mo: (
                    mo.state in ('progress', 'to_close', 'done')
                    or any(m.picked or m.state == 'done' for m in mo.move_raw_ids)
                )
            )
            if consumed:
                if not self.env.su and not self.env.user.has_group('ribbon_medal.group_ribbon_medal_manager'):
                    raise AccessError(_('A manager must review cancellation after materials have been used.'))
                if not line.rm_cancel_reason:
                    raise UserError(
                        _(
                            'Record the material recovery decision before cancelling. Completed stock is kept; recover or scrap materials through standard inventory operations.'
                        )
                    )
            line.rm_production_ids.filtered(
                lambda mo: mo.state not in ('done', 'cancel')
            )._rm_cancel_for_line()
            line.rm_move_ids.filtered(lambda m: m.state not in ('done', 'cancel'))._action_cancel()
            line._rm_write_control({'rm_cancelled': True, 'product_uom_qty': 0})
            line.order_id.message_post(
                body=_('Rack line %(line)s cancelled. Material review: %(reason)s')
                % {'line': line.id, 'reason': line.rm_cancel_reason or '-'}
            )
        return {'type': 'ir.actions.client', 'tag': 'soft_reload'}

    def _rm_write_control(self, vals):
        # Private method: unavailable over RPC. No client-controlled context bypass.
        return super(SaleOrderLine, self).write(vals)

    @api.model_create_multi
    def create(self, vals_list):
        rows = self.env['rm.bulk.order.line'].browse(
            [
                v['rm_bulk_line_id']
                for v in vals_list
                if v.get('rm_bulk_line_id') and v.get('rack_type') == 'ribbon'
            ]
        )
        fits = {}
        choices = {row.id: row.fastening_type or row.bulk_id.default_fastening_type for row in rows}
        for vals in vals_list:
            if (
                vals.get('rack_type') == 'ribbon'
                and vals.get('rm_bulk_line_id')
                and not vals.get('rm_pin_id')
            ):
                vals['rm_fastening_type'] = vals.get('rm_fastening_type') or choices[vals['rm_bulk_line_id']]
            if any(
                vals.get(key)
                for key in (
                    'rm_snapshot',
                    'rm_started',
                    'rm_cancelled',
                    'rm_production_ids',
                    'rm_owned_production_ids',
                    'rm_shared_production_ids',
                    'rm_usage_recorded',
                    'rm_extra_produced_qty',
                    'rm_batch_make_qty',
                    'rm_pool_managed',
                    'rm_move_ids',
                )
            ):
                raise AccessError(_('Rack control fields are managed by workflow actions.'))
            if vals.get('rack_type') == 'ribbon' and vals.get('product_id') and vals.get('rm_fastening_type'):
                key = vals['product_id'], vals['rm_fastening_type']
                if key not in fits:
                    fits[key] = self.env['rm.rack.product']._rm_draft_variant(
                        self.env['product.product'].browse(key[0]), key[1]).id
                vals['product_id'] = fits[key]
        return super().create(vals_list)

    def write(self, vals):
        technical = {
            'rm_snapshot',
            'rm_started',
            'rm_cancelled',
            'rm_production_ids',
            'rm_owned_production_ids',
            'rm_shared_production_ids',
            'rm_usage_recorded',
            'rm_extra_produced_qty',
            'rm_batch_make_qty',
            'rm_pool_managed',
            'rm_move_ids',
        }
        if technical.intersection(vals):
            raise AccessError(_('Rack control fields are managed by workflow actions.'))
        protected = {
            'product_id',
            'person_id',
            'rack_type',
            'product_uom_qty',
            'product_uom',
            'price_unit',
            'discount',
            'tax_id',
            'deposited_award_quantities',
            'rm_backing_id',
            'rm_pin_id',
            'rm_instructions',
            'name',
            'order_id',
        }
        protected.update(
            {
                'rm_fastening_type',
                'rm_fastening_override',
                'rm_fastening_product_id',
                'rm_fastening_cm',
                'rm_fastening_extra',
            }
        )
        for line in self:
            if line.rack_type and (line.rm_snapshot or line.rm_cancelled) and protected.intersection(vals):
                raise UserError(
                    _('Use Revise Before MO to change a confirmed rack line, or cancel it after MO creation.')
                )
            if 'rm_supply_mode' in vals and (
                line.rm_started or (line.rack_type and line.rm_snapshot and line._rm_allocated_racks())
            ):
                raise UserError(
                    _('Release reservations through revision before changing fulfillment choice.')
                )
        if {'product_id', 'rm_fastening_type'} & vals.keys() and self:
            if len(self) > 1:
                return all(line.write(vals) for line in self)
            if vals.get('rack_type', self.rack_type) == 'ribbon' and not self.rm_snapshot:
                product = self.env['product.product'].browse(vals.get('product_id', self.product_id.id))
                fit = self.env['rm.rack.product']._rm_draft_variant(
                    product, vals.get('rm_fastening_type', self.rm_fastening_type))
                if fit != product:
                    vals = dict(vals, product_id=fit.id)
                    for name in ('name', 'price_unit', 'discount'):
                        vals.setdefault(name, self[name])
        return super().write(vals)

    def unlink(self):
        if self.filtered(lambda line: line.rack_type and (line.rm_snapshot or line.rm_production_ids)):
            raise UserError(_('Cancel confirmed rack lines instead of deleting their history.'))
        return super().unlink()

    def _rm_option_label(self, kind):
        self.ensure_one()
        if kind not in ('backing', 'pin'):
            return ''
        if self.rm_snapshot:
            return self.rm_snapshot.get(kind + '_name', '')
        if kind == 'pin' and self.rack_type == 'ribbon' and self.rm_fastening_type:
            rack = self.env['rm.rack.product'].search([('product_id', '=', self._bulk_design_key()[1])], limit=1)
            return self.env['rm.fastening.rule']._resolve(self, len(rack.rack_line_ids))[0]
        return self['rm_' + kind + '_id'].display_name or ''

    def _rm_report_rack_details(self):
        self.ensure_one()
        snapshot = self.rm_snapshot or {}
        if 'rack_details' in snapshot:
            return snapshot['rack_details']
        base_product = self._bulk_design_key()[1]
        if self.rack_type == 'ribbon':
            rack = self.env['rm.rack.product'].search([('product_id', '=', base_product)], limit=1)
            return [
                (_('Rack line %s', component.line_id.id), self._rm_report_award_names(awards, True))
                for component, awards in zip(
                    rack.rack_line_ids.sorted('sequence'), rack._get_own_rows() if rack else []
                )
            ]
        if self.rack_type in ('tunic_medal', 'meskit_medal'):
            rack = self.env['rm.medal.rack'].search([('product_id', '=', base_product)], limit=1)
            if rack.part_id:
                awards = self.env['rm.prb'].browse(
                    [item.award_id.id for item in rack.part_id.award_ids.sorted('sequence')]
                )
                return [(_('Medal part %s', rack.part_id.id), self._rm_report_award_names(awards, False))]
        return []

    @api.model
    def _rm_report_award_names(self, awards, ribbon):
        names = []
        for award in awards:
            decoration = award.ribbon_id if ribbon else award.medal_id
            name = decoration.display_name or award.display_name
            if award.attachment_id:
                name = '%s (%s)' % (name, award.attachment_id.display_name)
            names.append(name)
        return names

    def _rm_print_rack_details(self):
        """Both printouts use the same order without changing manufacturing snapshots."""
        self.ensure_one()
        details = self._rm_report_rack_details()
        if self.rack_type in ('tunic_medal', 'meskit_medal'):
            return [(label, names[::-1]) for label, names in details]
        return details

    def _rm_print_rows(self):
        # Each print request has its own cache. Never substitute a current design
        # for the snapshot saved at confirmation, even for the same product.
        designs, pins = {}, {}
        details, extras = [], []
        for line in self:
            if line.rm_snapshot:
                details.append(line._rm_print_rack_details())
                pin = line._rm_option_label('pin')
            else:
                key = (line.company_id.id, line.rack_type, line.product_id.id)
                if key not in designs:
                    designs[key] = line._rm_print_rack_details()
                details.append(designs[key])
                if line.rack_type == 'ribbon' and line.rm_fastening_type and not line.rm_fastening_override:
                    pin_key = (key, line.rm_fastening_type)
                    if pin_key not in pins:
                        pins[pin_key] = line._rm_option_label('pin')
                    pin = pins[pin_key]
                else:
                    pin = line._rm_option_label('pin')
            extras.append((line._rm_option_label('backing'), pin, line._rm_deposited_awards_display()))
        return details, extras

    def _rm_rack_report_split_copies(self, details, extras=None):
        # Conservative A4 estimate. Count each copy separately, including wrapped text.
        def wraps(text, width):
            return sum(max(1, (len(chunk) + width - 1) // width) for chunk in (text or '').split('\n'))

        if not self:
            return False
        if len(self) > 3:
            return True
        order = self[0].order_id
        extra = wraps(order.partner_id.name, 24) - 1 + wraps(order.name, 16) - 1
        customer = production = extra
        if extras is None:
            extras = [
                (
                    line._rm_option_label('backing'),
                    line._rm_option_label('pin'),
                    line._rm_deposited_awards_display(),
                )
                for line in self
            ]
        for line, components, (backing, pin, deposited) in zip(self, details, extras):
            options = sum(wraps(value, 42) for value in (backing, pin, line.rm_instructions) if value)
            deposits = wraps(deposited, 39)
            customer += wraps(line.name, 54) + options + deposits + 1
            production += wraps(' '.join((line.name or '').splitlines()), 48) + options + deposits + 1
            production += sum(wraps(' · '.join(names), 39) for label, names in components)
            if line.rack_type in ('tunic_medal', 'meskit_medal'):
                production += 1
            if customer > 12 or production > 11:
                return True
        return False

    def _rm_medal_rack_stock_info(self):
        """Reporting is read-only: no BOM generation or dimensional conversions."""
        self.ensure_one()
        if self.rack_type not in ('tunic_medal', 'meskit_medal'):
            return False
        snapshot = self.rm_snapshot or {}
        tree = snapshot.get('tree', {})
        part = next((child for child in tree.get('children', []) if child.get('children')), None)
        if part:
            product = self.env['product.product'].browse(part['product']).exists()
            part_name = part['name']
        else:
            base = snapshot.get('base_product') or self.product_id.id
            rack = self.env['rm.medal.rack'].search([('product_id', '=', base)], limit=1)
            product = rack.part_id.product_id
            part_name = rack.part_id.display_identity or '-'
        return {
            'part_name': part_name,
            'part_stock': self._rm_stock_product(product).qty_available if product else 0,
            'rack_stock': self._rm_stock_product(self.product_id).qty_available if self.product_id else 0,
        }

    def _rm_ribbon_list_display(self):
        self.ensure_one()
        if self.rm_snapshot:
            return self.rm_snapshot.get('ribbons', [])
        return super()._rm_ribbon_list_display()

    def _rm_medal_list_display(self):
        self.ensure_one()
        if self.rm_snapshot:
            return self.rm_snapshot.get('medals', '')
        return super()._rm_medal_list_display()

    @api.model
    def _rm_price_values(self, person, rack_type, quantity, deposits, company, currency, date, options):
        if not person or not rack_type or quantity <= 0:
            return 0.0
        price = person.with_company(company)._rack_price(rack_type)
        deduction = 0.0
        if rack_type != 'ribbon' and deposits:
            awards = self.env['rm.prb'].with_company(company).browse([int(key) for key in deposits])
            deduction = sum(
                award._rm_deposit_rate(rack_type) * deposits.get(award.id, deposits.get(str(award.id), 0))
                for award in awards
            )
        amount = price - deduction / quantity + sum(options.mapped('price_extra'))
        return company.currency_id._convert(amount, currency, company, date, round=False)

    def _apply_rack_person(self):
        if self.rm_snapshot:
            raise UserError(_('Open an explicit revision before changing this rack.'))
        super()._apply_rack_person()
        if self.person_id and self.rack_type:
            company = self.company_id or self.env.company
            self.price_unit = (
                self._rm_price_values(
                    self.person_id,
                    self.rack_type,
                    self.product_uom_qty or 1,
                    self._rm_deposit_quantities(),
                    company,
                    self.currency_id or company.currency_id,
                    fields.Date.to_date(self.order_id.date_order) or fields.Date.context_today(self),
                    self.rm_backing_id | self.rm_pin_id,
                )
                + self._rm_fastening_charge()
            )

    @api.onchange('rm_backing_id', 'rm_pin_id', 'product_uom_qty')
    def _onchange_rm_options(self):
        for line in self.filtered(lambda l: l.rack_type and not l.rm_snapshot):
            line._apply_rack_person()
