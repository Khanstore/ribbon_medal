# -*- coding: utf-8 -*-
"""Explicit, per-sale-line fulfillment using standard Odoo stock moves and MOs."""
import hashlib
import json
from collections import defaultdict
from copy import deepcopy

from markupsafe import Markup
from odoo import _, api, fields, models
from odoo.exceptions import AccessError, UserError, ValidationError
from odoo.tools.float_utils import float_compare
from .rm_fastening import install_fastener
from .workflow_math import scaled_recipe, deduct_supplied_medals
from .workflow_presentation import render_stock_panels


class RackAccessory(models.Model):
    _name = 'rm.rack.accessory'
    _description = 'Rack Backing or Pin Option'
    _check_company_auto = True
    _order = 'kind, name'

    name = fields.Char(required=True)
    active = fields.Boolean(default=True)
    kind = fields.Selection([('backing', 'Backing'), ('pin', 'Pin')], required=True)
    company_id = fields.Many2one('res.company', default=lambda self: self.env.company, required=True)
    product_id = fields.Many2one('product.product', required=True, check_company=True)
    quantity = fields.Float(default=1, required=True, help='Quantity per rack when no replacement products are specified.')
    replaces_product_ids = fields.Many2many('product.product', string='Replace Standard Materials', check_company=True,
        help='Replace these BOM products in their existing quantities. Their UoM category must match the selected product.')
    price_extra = fields.Float(string='Price Adjustment per Rack', help='Additional selling price relative to the standard rack, in company currency.')

    @api.constrains('quantity', 'product_id', 'replaces_product_ids')
    def _check_option(self):
        for option in self:
            if option.quantity <= 0 or not option.product_id.is_storable:
                raise ValidationError(_('Use a tracked inventory product and a positive quantity.'))
            if any(p.uom_id.category_id != option.product_id.uom_id.category_id for p in option.replaces_product_ids):
                raise ValidationError(_('Replacement materials must have compatible units of measure.'))


class ProductTemplate(models.Model):
    _inherit = 'product.template'

    rm_low_stock_min = fields.Float(string='Rack Low Stock Minimum', default=0)
    rm_configuration_key = fields.Char(index=True, copy=False, readonly=True)

    _sql_constraints = [('rm_configuration_key_unique', 'unique(rm_configuration_key)', 'This rack configuration already exists.')]

    @api.constrains('rm_low_stock_min')
    def _check_rm_min(self):
        if any(p.rm_low_stock_min < 0 for p in self):
            raise ValidationError(_('The low stock minimum cannot be negative.'))


class SaleOrderLine(models.Model):
    _inherit = 'sale.order.line'

    rm_backing_id = fields.Many2one('rm.rack.accessory', domain=[('kind', '=', 'backing')], check_company=True)
    rm_pin_id = fields.Many2one('rm.rack.accessory', domain=[('kind', '=', 'pin')], check_company=True)
    rm_instructions = fields.Text(string='Special Instructions')
    rm_supply_mode = fields.Selection([
        ('stock', 'Reserve Stock Only'), ('mixed', 'Reserve Stock + Manufacture Rest'),
        ('manufacture', 'Manufacture Everything')], default='mixed', string='Fulfillment Choice', required=True)
    rm_status = fields.Selection([('pending', 'Not Started'), ('partial', 'Partially Reserved'), ('waiting_stock', 'Waiting for Stock'), ('reserved', 'Stock Reserved'),
        ('production', 'In Production'), ('ready', 'Ready'), ('delivered', 'Delivered'),
        ('cancel', 'Cancelled')], compute='_compute_rm_status', store=True)
    rm_snapshot = fields.Json(copy=False, readonly=True, string='Confirmed Design')
    rm_move_ids = fields.One2many('stock.move', 'rm_order_line_id', string='Rack Stock Moves')
    rm_production_ids = fields.Many2many('mrp.production', compute='_compute_rm_productions', string='Rack Manufacturing Orders')
    rm_owned_production_ids = fields.One2many('mrp.production', 'rm_order_line_id')
    rm_shared_production_ids = fields.Many2many('mrp.production', 'rm_bulk_mo_sale_line_rel', 'line_id', 'mo_id', copy=False)
    rm_batch_make_qty = fields.Float(copy=False, readonly=True)

    @api.depends('rm_owned_production_ids', 'rm_shared_production_ids')
    def _compute_rm_productions(self):
        for line in self:
            line.rm_production_ids = line.rm_owned_production_ids | line.rm_shared_production_ids
    rm_stock_details = fields.Html(compute='_compute_rm_stock_details', string='Availability and Commitments', sanitize=False)
    rm_cancel_reason = fields.Text(string='Cancellation / Recovery Decision', copy=False)
    rm_cancelled = fields.Boolean(copy=False, readonly=True)
    rm_started = fields.Boolean(copy=False, readonly=True)

    @api.constrains('deposited_award_quantities', 'rm_backing_id', 'rm_pin_id', 'product_uom_qty', 'rack_type')
    def _rm_check_configuration(self):
        for line in self.filtered('rack_type'):
            if not line.rm_cancelled and (line.product_uom_qty <= 0 or line.product_uom_qty != int(line.product_uom_qty)):
                raise ValidationError(_('Rack quantity must be a positive whole number.'))
            try:
                data = json.loads(line.deposited_award_quantities or '{}')
                if not isinstance(data, dict) or any(int(k) <= 0 or not isinstance(v, int) or v < 0 for k, v in data.items()):
                    raise ValueError()
            except (ValueError, TypeError):
                raise ValidationError(_('Supplied medal quantities must be a JSON map of award IDs to nonnegative whole quantities.'))
            if (line.rm_backing_id and line.rm_backing_id.kind != 'backing') or (line.rm_pin_id and line.rm_pin_id.kind != 'pin'):
                raise ValidationError(_('Choose the correct Backing and Pin option types.'))
            if line.rm_backing_id.replaces_product_ids & line.rm_pin_id.replaces_product_ids:
                raise ValidationError(_('Backing and Pin cannot both replace the same standard material.'))

    def _rm_require_role(self, role):
        if not self.env.su and not (self.env.user.has_group('ribbon_medal.group_rm_' + role) or
                self.env.user.has_group('ribbon_medal.group_ribbon_medal_manager')):
            raise AccessError(_('You do not have permission for this rack operation.'))
        operation = 'write' if role == 'sales' else 'read'
        self.check_access_rights(operation)
        self.check_access_rule(operation)

    @api.depends('rm_started', 'rm_cancelled', 'rm_supply_mode', 'rm_move_ids.quantity', 'rm_move_ids.state', 'rm_move_ids.picking_id.state', 'rm_owned_production_ids.state', 'rm_shared_production_ids.state')
    def _compute_rm_status(self):
        for line in self:
            deliveries = line.rm_move_ids.filtered(lambda m: m.sale_line_id == line and not m.raw_material_production_id and m.state != 'cancel')
            if line.rm_cancelled:
                line.rm_status = 'cancel'
            elif (not line.rm_production_ids and deliveries
                  and any(m.state not in ('assigned', 'done') for m in deliveries)
                  and any(m.quantity > 0 for m in deliveries)):
                line.rm_status = 'partial'
            elif not line.rm_started:
                line.rm_status = 'pending'
            elif deliveries and all(m.state == 'done' for m in deliveries):
                line.rm_status = 'delivered'
            elif line.rm_production_ids.filtered(lambda mo: mo.state not in ('done', 'cancel')):
                line.rm_status = 'production'
            elif deliveries and all(m.state in ('assigned', 'done') for m in deliveries):
                line.rm_status = 'ready' if line.rm_production_ids else 'reserved'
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
                invalid = old and (old.product_uom_id.category_id != product.uom_id.category_id or any(
                    row.product_uom_id.category_id != row.product_id.uom_id.category_id for row in old.bom_line_ids))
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
        return {'type': 'ir.actions.act_window', 'res_model': wizard._name,
                'res_id': wizard.id, 'name': _('Material Unit Review'), 'view_mode': 'form', 'target': 'new'}

    def _rm_bom_tree(self, product, path=(), preview=False):
        if product.id in path:
            raise UserError(_('A circular rack bill of materials was found.'))
        bom = self._rm_catalog_bom(product, preview=preview)
        node = {'product': product.id, 'name': product.display_name, 'qty': 1.0,
                'uom': product.uom_id.id, 'children': []}
        if bom:
            # Rack-generated BOMs use explicit variants and no operation/variant exclusions.
            for component in bom.bom_line_ids:
                if component._skip_bom_line(product):
                    continue
                child = self._rm_bom_tree(component.product_id, path + (product.id,), preview=preview)
                converter = self.env['rm.product.sync.mixin']
                try:
                    output_qty = converter._rm_inventory_quantity(product, bom.product_qty, bom.product_uom_id)
                    child['qty'] = converter._rm_inventory_quantity(
                        component.product_id, component.product_qty, component.product_uom_id) / output_qty
                except UserError as error:
                    raise UserError(_('BOM "%(bom)s": %(issue)s') % {
                        'bom': bom.display_name, 'issue': str(error)}) from error
                node['children'].append(child)
        return node

    def _rm_design(self, preserve_legacy=False, preview=False):
        self.ensure_one()
        person = self.person_id or self.order_id.person_id
        if not person:
            raise UserError(_('Select a person first.'))
        # Existing line product is deliberate: confirmation must not silently pick newer awards.
        product = self.product_id
        rack_model = 'rm.rack.product' if self.rack_type == 'ribbon' else 'rm.medal.rack'
        rack = self.env[rack_model].search([('product_id', '=', product.id)], limit=1)
        if not rack:
            raise UserError(_('Re-select the person to resolve a specific rack design.'))
        if not preview and not rack.bom_id:
            rack._build_bom()
        catalogue = self._rm_bom_tree(product, preview=preview)
        root = deepcopy(catalogue)
        options = self.rm_backing_id | self.rm_pin_id
        for option in options:
            replaced = [False]
            def replace(node):
                for child in node['children']:
                    if child['product'] in option.replaces_product_ids.ids:
                        old = self.env['product.product'].browse(child['product'])
                        child.update(product=option.product_id.id, name=option.product_id.display_name,
                            qty=old.uom_id._compute_quantity(child['qty'], option.product_id.uom_id),
                            uom=option.product_id.uom_id.id, children=[])
                        replaced[0] = True
                    else:
                        replace(child)
            replace(root)
            if option.replaces_product_ids and not replaced[0]:
                raise UserError(_('Option %s does not match any standard material in this rack.') % option.display_name)
            if not option.replaces_product_ids:
                root['children'].append({'product': option.product_id.id, 'name': option.product_id.display_name,
                    'qty': option.quantity, 'uom': option.product_id.uom_id.id, 'children': []})
        fastening = ''
        if self.rack_type == 'ribbon' and rack.rack_line_ids and not (preserve_legacy or self.rm_fastening_type or self.rm_pin_id):
            raise UserError(_('Open Configure Rack and select Safety Pin or Velcro before confirming.'))
        if self.rack_type == 'ribbon' and self.rm_fastening_type:
            fastening, material = self.env['rm.fastening.rule']._resolve(self, len(rack.rack_line_ids))
            template = self.env['rm.set.template'].search([('category', '=', 'ribbon_rack')], limit=1)
            standard = template.component_rule_ids.filtered(
                lambda r: r.scope == 'per_rack' and r.category_id.code == 'FASTENER')
            install_fastener(root, standard.mapped('default_product_id.product_variant_id').ids, material)
        # Different recipes need distinct identities at EVERY assembly level.
        # A backing change inside a row must not reuse a standard row from stock.
        original = {}
        def remember(node):
            original[node['product']] = json.dumps(node, sort_keys=True)
            for child in node['children']:
                remember(child)
        remember(catalogue)
        self._rm_add_missing_attachments(root, rack, person=person, repair_variant=not preview)
        def identify(node):
            for child in node['children']:
                identify(child)
                if preview and not child['product']:
                    node['product'] = False
                    return
            if not node['children'] or json.dumps(node, sort_keys=True) == original.get(node['product']):
                return
            key = hashlib.sha256(json.dumps([self.company_id.id, node], sort_keys=True).encode()).hexdigest()
            if not preview:
                self.env.cr.execute('SELECT pg_advisory_xact_lock(hashtext(%s))', [key])
            template = self.env['product.template'].search([('rm_configuration_key', '=', key)], limit=1)
            if preview and not template:
                node['product'] = False
                return
            if not template:
                source = self.env['product.product'].browse(node['product'])
                template = self.env['product.template'].create({
                    'name': node['name'] + ' / ' + ', '.join(options.mapped('name') + ([fastening] if fastening and node is root else [])),
                    'company_id': self.company_id.id, 'rm_configuration_key': key,
                    'type': 'consu', 'is_storable': True, 'sale_ok': True, 'purchase_ok': False,
                    'uom_id': source.uom_id.id, 'uom_po_id': source.uom_id.id,
                    'rm_is_finished_rack': source.rm_is_finished_rack, 'image_1920': source.image_1920})
            node['product'] = template.product_variant_id.id
            node['name'] = template.display_name
        identify(root)
        if preview:
            return self.env['product.product'].browse(root['product'])
        return {'tree': root, 'base_product': product.id, 'person': person.id, 'person_name': person.display_name,
                'person_rank': person.rank_id.name or '', 'person_bp': person.id_number or '',
                'description': self.name, 'instructions': self.rm_instructions or '',
                'rack_details': self._rm_report_rack_details(), 'attachments_in_recipe': True,
                'backing_name': self.rm_backing_id.display_name or '', 'pin_name': fastening or self.rm_pin_id.display_name or '',
                'ribbons': [award.ribbon_id.display_name or award.display_name for row in rack._get_own_rows() for award in row] if self.rack_type == 'ribbon' else [],
                'medals': ' + '.join(entry.award_id.medal_id.display_name for entry in rack.part_id.award_ids.sorted('sequence', reverse=True) if entry.award_id.medal_id) if self.rack_type != 'ribbon' else '',
                'deposits': self._rm_deposit_quantities(), 'quantity': self.product_uom_qty,
                'price': self.price_unit}

    def _rm_add_missing_attachments(self, root, rack, person, repair_variant=True):
        from .rm_bulk_order import _rack_attachment_plan

        if self.rack_type == 'ribbon':
            awards = [award.id for row in rack._get_own_rows() for award in row]
        else:
            awards = [row.award_id.id for row in rack.part_id.award_ids]
        saved = self.rm_bulk_attachment_plan or {}
        plan = saved['items'] if saved.get('awards') == awards else _rack_attachment_plan(self, awards, person=person)
        required = defaultdict(float)
        products = {}
        for _award, template_id, occurrences in plan:
            if not template_id:
                continue
            template = self.env['product.template'].with_context(active_test=False).browse(template_id).exists()
            size = 'S' if self.rack_type == 'meskit_medal' else 'L'
            variant = template.product_variant_ids.filtered(lambda product: any(
                value.attribute_id.name == 'Size' and value.product_attribute_value_id.name == size
                for value in product.product_template_attribute_value_ids))[:1]
            if not variant and template and repair_variant:
                variant = rack._get_size_variant(template, size)
            if not variant:
                raise UserError(_('Configure the attachment product size for %s.') % (template.display_name if template else template_id))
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
                root['children'].append({'product': product_id, 'name': product.display_name,
                                         'qty': qty, 'uom': product.uom_id.id, 'children': []})

    def _rm_freeze_design(self, preserve_legacy=False):
        self.ensure_one()
        if self.rm_snapshot:
            return
        if self.product_uom_qty <= 0 or self.product_uom_qty != int(self.product_uom_qty):
            raise UserError(_('Rack quantities must be positive whole numbers.'))
        design = self._rm_design(preserve_legacy=preserve_legacy)
        self._rm_tree_for_quantity(design)
        self._rm_write_control({'rm_snapshot': design, 'product_id': design['tree']['product'], 'price_unit': self.price_unit, 'name': self.name, 'person_id': design['person']})

    def _rm_lock(self):
        if not self:
            return
        self.flush_recordset()
        self.env.cr.execute('SELECT id FROM sale_order_line WHERE id IN %s ORDER BY id FOR UPDATE', [tuple(self.ids)])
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
            self._rm_add_missing_attachments(design['tree'], rack, person=self.person_id or self.order_id.person_id,
                                             repair_variant=False)
        return self._rm_tree_for_quantity(design)

    def _rm_tree_for_quantity(self, design=None):
        self.ensure_one()
        design = design or self.rm_snapshot or self._rm_design()
        try:
            root = scaled_recipe(design['tree'], self.product_uom_qty)
        except ValueError as error:
            raise UserError(str(error)) from error
        # Deposits are TOTAL quantities for this sale line, never per-rack deductions.
        remaining = defaultdict(float)
        if self.rack_type != 'ribbon':
            size = 'L' if self.rack_type == 'tunic_medal' else 'S'
            for award_id, qty in design['deposits'].items():
                award = self.env['rm.prb'].browse(int(award_id))
                variant = self.env['rm.medal.rack']._get_size_variant(award.medal_id.medal_product_tmpl_id, size)
                if variant:
                    remaining[variant.id] += qty
        try:
            return deduct_supplied_medals(root, remaining)
        except ValueError as error:
            raise UserError(str(error)) from error

    def _rm_stock_product(self, product):
        return product.with_company(self.company_id).with_context(warehouse=self.order_id.warehouse_id.id)

    @api.depends('product_id', 'product_uom_qty', 'rm_backing_id', 'rm_pin_id', 'deposited_award_quantities', 'rm_supply_mode',
                 'rm_fastening_type', 'rm_fastening_override', 'rm_fastening_product_id', 'rm_fastening_cm')
    def _compute_rm_stock_details(self):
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
            items = []
            for product_id, needed in requirements.items():
                product = line._rm_stock_product(self.env['product.product'].browse(product_id))
                available = product.free_qty
                status = _('Untracked inventory') if not product.is_storable else (
                    _('Out of Stock') if available <= 0 else _('Low Stock') if available < product.rm_low_stock_min else _('Available'))
                items.append({'name': names[product_id], 'unit': product.uom_id.name,
                    'required': needed, 'on_hand': product.qty_available,
                    'reserved': max(0, product.qty_available - available), 'available': available,
                    'shortage': max(0, needed - available), 'status': status,
                    'assembly': product_id in assembly_products})
            moves = self.env['stock.move'].search([('company_id', '=', line.company_id.id),
                ('product_id', 'in', list(requirements)), ('state', 'not in', ['done', 'cancel']),
                '|', ('sale_line_id', '!=', False), ('rm_order_line_id', '!=', False)])
            commitments = []
            seen = set()
            for move in moves:
                other = move.rm_order_line_id or move.sale_line_id
                key = (other.id, move.product_id.id)
                if key in seen:
                    continue
                seen.add(key)
                commitments.append((other.order_id.name,
                    (other.person_id or other.order_id.person_id).display_name or '',
                    move.product_id.display_name,
                    dict(move._fields['state']._description_selection(line.env)).get(move.state, move.state)))
            line.rm_stock_details = render_stock_panels(items, commitments)

    def action_rm_refresh_stock(self):
        return {'type': 'ir.actions.client', 'tag': 'soft_reload'}

    def action_rm_open(self):
        self.ensure_one()
        return {'type': 'ir.actions.act_window', 'name': _('Rack Workbench'), 'res_model': self._name,
                'res_id': self.id, 'view_mode': 'form', 'views': [(self.env.ref('ribbon_medal.view_rm_workbench_form').id, 'form')]}

    def _rm_allocated_racks(self):
        self.ensure_one()
        moves = self.rm_move_ids.filtered(lambda m: m.state != 'cancel' and m.sale_line_id == self
            and m.product_id == self.product_id and m.picking_id.picking_type_code == 'outgoing')
        return min(self.product_uom_qty, sum(m.product_uom._compute_quantity(
            m.quantity, self.product_id.uom_id, round=False) for m in moves))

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
        existing = lines.rm_move_ids.filtered(lambda move: move.sale_line_id == move.rm_order_line_id
            and move.picking_id.picking_type_code == 'outgoing' and move.state != 'cancel')
        missing = lines - existing.rm_order_line_id
        if not missing:
            return existing

        picking = order._rm_get_delivery_picking(missing[:1])
        moves = Move.create([{
            'name': line.name, 'product_id': line.product_id.id,
            'product_uom_qty': line.product_uom_qty, 'product_uom': line.product_id.uom_id.id,
            'location_id': picking.location_id.id, 'location_dest_id': picking.location_dest_id.id,
            'picking_id': picking.id, 'company_id': picking.company_id.id,
            'sale_line_id': line.id, 'group_id': picking.group_id.id,
            'rm_order_line_id': line.id, 'procure_method': 'make_to_stock',
        } for line in missing])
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

    def action_rm_start(self):
        self._rm_require_role('sales')
        self._rm_lock()
        for line in self:
            tree, missing, move = line._rm_start_allocation()
            order = line.order_id
            if missing > 0:
                line._rm_manufacture_tree(tree, missing, move, force=line.rm_supply_mode == 'manufacture')
            order.message_post(body=_('Rack line %s: fulfillment started using %s.') % (line.id, line.rm_supply_mode))
        return {'type': 'ir.actions.client', 'tag': 'soft_reload'}

    def _rm_start_allocation(self):
        self.ensure_one()
        if self.rack_unit_id or self.tunic_medal_rack_unit_id or self.meskit_medal_rack_unit_id:
            raise UserError(_('This is a legacy issued line. Finish or cancel its existing work before creating replacement work.'))
        if not self.rack_type or self.order_id.state != 'sale' or self.rm_cancelled or self.rm_started:
            raise UserError(_('Select confirmed rack lines which have not already started.'))
        if self.rm_supply_mode != 'stock':
            self._rm_require_role('production')
        if self.rm_snapshot and not self.rm_snapshot.get('attachments_in_recipe'):
            self._rm_upgrade_unstarted_recipe()
        self._rm_freeze_design()
        if self._rm_deposit_quantities() and self.rm_supply_mode == 'stock':
            raise UserError(_('Use a manufacturing choice when customer-supplied medals must be installed.'))
        tree = self._rm_tree_for_quantity()
        product = self.env['product.product'].browse(tree['product'])
        if not product.is_storable:
            raise UserError(_('Enable Track Inventory on the finished rack product.'))
        move = self._rm_ensure_delivery()
        if not move or any(item.state == 'done' for item in move):
            raise UserError(_('This rack line needs an active delivery move before production can start.'))
        self._rm_write_control({'rm_started': True})
        if self.rm_supply_mode != 'manufacture' and not self._rm_deposit_quantities():
            move._action_assign()
        else:
            move._do_unreserve()
        reserved = sum(move.mapped('quantity'))
        missing = max(0, self.product_uom_qty - reserved)
        if self.rm_supply_mode == 'stock' and float_compare(missing, 0, precision_rounding=product.uom_id.rounding) > 0:
            raise UserError(_('Not enough exact matching stock. Choose Reserve Stock + Manufacture Rest or Manufacture Everything.'))
        return tree, missing, move

    def _rm_upgrade_unstarted_recipe(self):
        snapshot = self.rm_snapshot
        if not snapshot.get('base_product'):
            return
        existing = self.rm_move_ids.filtered(lambda move: move.sale_line_id == self and move.state != 'cancel')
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

    def _rm_manufacture_tree(self, node, quantity, destination, force=False, batch_lines=None):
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
            raise UserError(_('Enable Track Inventory for materials actually used by this MO: %s') % ', '.join(untracked.mapped('display_name')))
        bom = self.env['mrp.bom'].create({'product_tmpl_id': product.product_tmpl_id.id,
            'product_id': product.id, 'product_qty': quantity, 'product_uom_id': product.uom_id.id,
            'company_id': self.company_id.id, 'type': 'normal', 'active': False,
            'code': '%s / line %s / frozen' % (self.order_id.name, self.id),
            'bom_line_ids': [(0, 0, {'product_id': child['product'], 'product_qty': child['qty'] * factor,
                'product_uom_id': child['uom']}) for child in children]})
        mo = self.env['mrp.production'].create({'product_id': product.id, 'product_qty': quantity,
            'product_uom_id': product.uom_id.id, 'bom_id': bom.id, 'company_id': self.company_id.id,
            'picking_type_id': self.order_id.warehouse_id.manu_type_id.id,
            'origin': self.order_id.name, 'rm_order_line_id': self.id,
            'rm_batch_line_ids': [(6, 0, batch_lines.ids)] if batch_lines else False,
            'location_src_id': self.order_id.warehouse_id.lot_stock_id.id,
            'location_dest_id': self.order_id.warehouse_id.lot_stock_id.id})
        # Explicit stock links without MTO procurement, which would create duplicate MOs.
        mo.move_raw_ids.write({'procure_method': 'make_to_stock', 'rm_order_line_id': self.id})
        mo.move_finished_ids.write({'move_dest_ids': [(4, move.id) for move in destination], 'rm_order_line_id': self.id})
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
                self._rm_manufacture_tree(child, missing, raw, force=force, batch_lines=batch_lines)
        mo.message_post(body=_('Frozen rack design. Special instructions: %s') % (self.rm_instructions or '-'))
        return mo

    def action_rm_revise(self):
        self._rm_require_role('sales')
        self._rm_lock()
        for line in self:
            if line.rm_production_ids or line.rm_cancelled or line.rm_move_ids.filtered(lambda m: m.state == 'done'):
                raise UserError(_('This line can only be cancelled because manufacturing or delivery has already occurred.'))
            line.rm_move_ids.filtered(lambda m: m.state not in ('done', 'cancel'))._action_cancel()
            if line.order_id.state != 'sale' or not line.rm_snapshot:
                raise UserError(_('Only a confirmed frozen line can be revised.'))
            line.order_id.message_post(body=Markup('<p>Previous rack design for line %s:</p><pre>%s</pre>') % (line.id, json.dumps(line.rm_snapshot, ensure_ascii=False, indent=2)))
            base_product = line.rm_snapshot.get('base_product', line.product_id.id)
            line._rm_write_control({'rm_snapshot': False, 'rm_started': False, 'product_id': base_product})
            line.order_id.message_post(body=_('Explicit revision opened for rack line %s. Previous reservations released.') % line.id)
        return {'type': 'ir.actions.client', 'tag': 'soft_reload'}

    def action_rm_cancel(self):
        self._rm_require_role('sales')
        (self | self.rm_shared_production_ids.rm_batch_line_ids)._rm_lock()
        batch_lines = self.rm_shared_production_ids.filtered(lambda mo: mo.state not in ('done', 'cancel')).rm_batch_line_ids
        if batch_lines.filtered(lambda line: not line.rm_cancelled) - self:
            raise UserError(_('Cancel the sales order or all active rack lines sharing the open manufacturing batch together.'))
        for line in self:
            if line.rm_move_ids.filtered(lambda m: m.sale_line_id == line and m.state == 'done'):
                raise UserError(_('Use the standard return and credit-note process for delivered racks.'))
            consumed = line.rm_production_ids.filtered(lambda mo: mo.state in ('progress', 'to_close', 'done') or any(m.picked or m.state == 'done' for m in mo.move_raw_ids))
            if consumed:
                if not self.env.su and not self.env.user.has_group('ribbon_medal.group_ribbon_medal_manager'):
                    raise AccessError(_('A manager must review cancellation after materials have been used.'))
                if not line.rm_cancel_reason:
                    raise UserError(_('Record the material recovery decision before cancelling. Completed stock is kept; recover or scrap materials through standard inventory operations.'))
            line.rm_production_ids.filtered(lambda mo: mo.state not in ('done', 'cancel'))._rm_cancel_for_line()
            line.rm_move_ids.filtered(lambda m: m.state not in ('done', 'cancel'))._action_cancel()
            line._rm_write_control({'rm_cancelled': True, 'product_uom_qty': 0})
            line.order_id.message_post(body=_('Rack line %(line)s cancelled. Material review: %(reason)s') % {'line': line.id, 'reason': line.rm_cancel_reason or '-'})
        return {'type': 'ir.actions.client', 'tag': 'soft_reload'}

    def _rm_write_control(self, vals):
        # Private method: unavailable over RPC. No client-controlled context bypass.
        return super(SaleOrderLine, self).write(vals)

    @api.model_create_multi
    def create(self, vals_list):
        rows = self.env['rm.bulk.order.line'].browse([
            v['rm_bulk_line_id'] for v in vals_list if v.get('rm_bulk_line_id') and v.get('rack_type') == 'ribbon'])
        choices = {row.id: row.fastening_type or row.bulk_id.default_fastening_type for row in rows}
        for vals in vals_list:
            if vals.get('rack_type') == 'ribbon' and vals.get('rm_bulk_line_id') and not vals.get('rm_pin_id'):
                vals['rm_fastening_type'] = vals.get('rm_fastening_type') or choices[vals['rm_bulk_line_id']]
            if any(vals.get(key) for key in ('rm_snapshot', 'rm_started', 'rm_cancelled', 'rm_production_ids', 'rm_owned_production_ids', 'rm_shared_production_ids', 'rm_batch_make_qty', 'rm_move_ids')):
                raise AccessError(_('Rack control fields are managed by workflow actions.'))
        return super().create(vals_list)

    def write(self, vals):
        technical = {'rm_snapshot', 'rm_started', 'rm_cancelled', 'rm_production_ids', 'rm_owned_production_ids', 'rm_shared_production_ids', 'rm_batch_make_qty', 'rm_move_ids'}
        if technical.intersection(vals):
            raise AccessError(_('Rack control fields are managed by workflow actions.'))
        protected = {'product_id', 'person_id', 'rack_type', 'product_uom_qty', 'product_uom', 'price_unit',
                     'discount', 'tax_id', 'deposited_award_quantities', 'rm_backing_id', 'rm_pin_id', 'rm_instructions', 'name', 'order_id'}
        protected.update({'rm_fastening_type', 'rm_fastening_override', 'rm_fastening_product_id',
                          'rm_fastening_cm', 'rm_fastening_extra'})
        for line in self:
            if line.rack_type and (line.rm_snapshot or line.rm_cancelled) and protected.intersection(vals):
                raise UserError(_('Use Revise Before MO to change a confirmed rack line, or cancel it after MO creation.'))
            if 'rm_supply_mode' in vals and (line.rm_started or (
                    line.rack_type and line.rm_snapshot and line._rm_allocated_racks())):
                raise UserError(_('Release reservations through revision before changing fulfillment choice.'))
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
            rack = self.env['rm.rack.product'].search([('product_id', '=', self.product_id.id)], limit=1)
            return self.env['rm.fastening.rule']._resolve(self, len(rack.rack_line_ids))[0]
        return self['rm_' + kind + '_id'].display_name or ''

    def _rm_report_rack_details(self):
        self.ensure_one()
        snapshot = self.rm_snapshot or {}
        if 'rack_details' in snapshot:
            return snapshot['rack_details']
        base_product = snapshot.get('base_product') or self.product_id.id
        if self.rack_type == 'ribbon':
            rack = self.env['rm.rack.product'].search([('product_id', '=', base_product)], limit=1)
            return [
                (_('Rack line %s', component.line_id.id), self._rm_report_award_names(awards, True))
                for component, awards in zip(rack.rack_line_ids.sorted('sequence'), rack._get_own_rows() if rack else [])
            ]
        if self.rack_type in ('tunic_medal', 'meskit_medal'):
            rack = self.env['rm.medal.rack'].search([('product_id', '=', base_product)], limit=1)
            if rack.part_id:
                awards = self.env['rm.prb'].browse([item.award_id.id for item in rack.part_id.award_ids.sorted('sequence')])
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

    def _rm_rack_report_split_copies(self, details, extras=None):
        # Conservative A4 estimate. Count each copy separately, including wrapped text.
        def wraps(text, width):
            return sum(max(1, (len(chunk) + width - 1) // width)
                       for chunk in (text or '').split('\n'))

        if not self:
            return False
        if len(self) > 3:
            return True
        order = self[0].order_id
        extra = wraps(order.partner_id.name, 24) - 1 + wraps(order.name, 16) - 1
        customer = production = extra
        if extras is None:
            extras = [(line._rm_option_label('backing'), line._rm_option_label('pin'),
                       line._rm_deposited_awards_display()) for line in self]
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
        return {'part_name': part_name,
                'part_stock': self._rm_stock_product(product).qty_available if product else 0,
                'rack_stock': self._rm_stock_product(self.product_id).qty_available if self.product_id else 0}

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
            deduction = sum(award._rm_deposit_rate(rack_type) * deposits.get(award.id, deposits.get(str(award.id), 0))
                            for award in awards)
        amount = price - deduction / quantity + sum(options.mapped('price_extra'))
        return company.currency_id._convert(amount, currency, company, date, round=False)

    def _apply_rack_person(self):
        if self.rm_snapshot:
            raise UserError(_('Open an explicit revision before changing this rack.'))
        super()._apply_rack_person()
        if self.person_id and self.rack_type:
            company = self.company_id or self.env.company
            self.price_unit = self._rm_price_values(
                self.person_id, self.rack_type, self.product_uom_qty or 1,
                self._rm_deposit_quantities(), company, self.currency_id or company.currency_id,
                fields.Date.to_date(self.order_id.date_order) or fields.Date.context_today(self),
                self.rm_backing_id | self.rm_pin_id) + self._rm_fastening_charge()

    @api.onchange('rm_backing_id', 'rm_pin_id', 'product_uom_qty')
    def _onchange_rm_options(self):
        for line in self.filtered(lambda l: l.rack_type and not l.rm_snapshot):
            line._apply_rack_person()


class StockMove(models.Model):
    _inherit = 'stock.move'
    rm_order_line_id = fields.Many2one('sale.order.line', index=True, copy=False, check_company=True)

    def _rm_reserve_on_confirmation(self):
        # Delivery creation is shared with bulk orders. Assign stock-only demand first.
        candidates = self.filtered(lambda m: m.state in ('waiting','confirmed','partially_available','assigned')
            and m.rm_order_line_id and m.sale_line_id == m.rm_order_line_id
            and not m.rm_order_line_id.rm_started and m.rm_order_line_id.rm_supply_mode != 'manufacture')
        for mode in ('stock', 'mixed'):
            moves = candidates.filtered(lambda m: m.rm_order_line_id.rm_supply_mode == mode)
            if not moves:
                continue
            deposits = moves.filtered(lambda m: m.rm_order_line_id._rm_deposit_quantities())
            if deposits and mode == 'stock':
                raise UserError(_('Select a manufacturing option for customer-supplied medals.'))
            moves -= deposits
            if not moves:
                continue
            for move in moves:
                line = move.rm_order_line_id
                if (not move.product_id.is_storable or move.product_id != line.product_id
                        or move.product_id.id != line.rm_snapshot['tree']['product']):
                    raise UserError(_('Check inventory tracking and the confirmed design for %s.', line.name))
            lines = moves.rm_order_line_id
            lines._rm_write_control({'rm_started': True})
            moves._action_assign()
            short = moves.filtered(lambda m: m.state != 'assigned')
            if mode == 'mixed' and short:
                # Retain the reservation but allow Start Production for the remainder.
                short.rm_order_line_id._rm_write_control({'rm_started': False})
            if short:
                reserved = sum(moves.mapped('quantity'))
                missing = sum(moves.mapped('product_uom_qty')) - reserved
                message = _('Racks reserved: %(qty)g. Still needed: %(missing)g. ', qty=reserved, missing=missing)
                message += (_('Check Availability on the delivery after restocking.') if mode == 'stock'
                            else _('Start production for the remaining quantity.'))
                lines.order_id.message_post(body=message)
                self.env['bus.bus']._sendone(self.env.user.partner_id, 'simple_notification', {
                    'title': lines.order_id.name, 'message': message, 'type': 'warning', 'sticky': True})

    def _action_assign(self, force_qty=False):
        allowed = self.filtered(lambda move: not move.rm_order_line_id or move.rm_order_line_id.rm_started)
        if allowed:
            return super(StockMove, allowed)._action_assign(force_qty=force_qty)
        return None

    def _adjust_procure_method(self, picking_type_code=False):
        racks = self.filtered('rm_order_line_id')
        racks.write({'procure_method': 'make_to_stock'})
        ordinary = self - racks
        if ordinary:
            return super(StockMove, ordinary)._adjust_procure_method(picking_type_code)

    def _trigger_scheduler(self):
        ordinary = self.filtered(lambda move: not move.rm_order_line_id)
        if ordinary:
            return super(StockMove, ordinary)._trigger_scheduler()


class RackMaterialShortage(UserError):
    """Only this exception opens the Control Centre shortage review."""


def approved_shortage(move, approved):
    item = (approved or {}).get(str(move.id))
    return bool(item and item['product'] == move.product_id.id
                and item['unit'] == move.product_uom.id
                and item['mo'] == move.raw_material_production_id.id
                and item['location'] == move.location_id.id
                and float_compare(move.product_uom_qty - move.quantity, item['missing'],
                                  precision_rounding=move.product_uom.rounding) <= 0)


class _CompletionPreviewRollback(Exception):
    """Roll back temporary reservations made to calculate the preview."""


class MrpProduction(models.Model):
    _inherit = 'mrp.production'
    rm_order_line_id = fields.Many2one('sale.order.line', index=True, copy=False, check_company=True)

    rm_batch_line_ids = fields.Many2many('sale.order.line', 'rm_bulk_mo_sale_line_rel', 'mo_id', 'line_id',
                                       string='Batch Sale Lines', copy=False, readonly=True)
    rm_special_instructions = fields.Text(related='rm_order_line_id.rm_instructions', readonly=True)

    def action_cancel(self):
        if self.filtered('rm_order_line_id'):
            raise UserError(_('Cancel through the rack line so material recovery can be reviewed.'))
        return super().action_cancel()

    def _rm_cancel_for_line(self):
        return super().action_cancel()

    def write(self, vals):
        if 'rm_batch_line_ids' in vals:
            raise AccessError(_('Manufacturing batch allocations are managed by Start Bulk Production.'))
        for mo in self.filtered('rm_order_line_id'):
            if 'rm_order_line_id' in vals and vals['rm_order_line_id'] != mo.rm_order_line_id.id:
                raise UserError(_('The originating rack line cannot be changed.'))
            if mo.state != 'draft':
                for key in ('product_id', 'product_qty', 'product_uom_id', 'bom_id'):
                    if key in vals:
                        current = mo[key].id if mo._fields[key].type == 'many2one' else mo[key]
                        if vals[key] != current:
                            raise UserError(_('Cancel this rack line and create a replacement instead of changing its manufacturing recipe.'))
        return super().write(vals)

    def unlink(self):
        if self.filtered('rm_order_line_id'):
            raise UserError(_('Keep rack manufacturing history; cancel instead of deleting.'))
        return super().unlink()

    def _rm_check_completion(self):
        self.check_access('write')
        (self.rm_order_line_id | self.rm_batch_line_ids)._rm_require_role('production')
        self._check_company()
        for mo in self:
            if mo.qty_producing and float_compare(
                mo.qty_producing + mo.qty_produced, mo.product_qty,
                precision_rounding=mo.product_uom_id.rounding,
            ) != 0:
                raise UserError(_('Produce the full remaining MO quantity before completing %(mo)s.', mo=mo.display_name))

    def _rm_completion_order(self):
        """Return supporting MOs before their parents, once per selection."""
        ordered = []
        visiting = set()
        visited = set()

        def visit(mo):
            if mo.id in visited:
                return
            if mo.id in visiting:
                raise UserError(_('A circular manufacturing dependency includes %(mo)s.', mo=mo.display_name))
            visiting.add(mo.id)
            for child in mo._rm_pending_child_productions():
                visit(child)
            visiting.remove(mo.id)
            visited.add(mo.id)
            ordered.append(mo.id)

        for mo in self:
            visit(mo)
        return self.browse(ordered)

    def _rm_completion_shortages(self):
        return self.move_raw_ids.filtered(lambda move:
            move.state not in ('done', 'cancel') and move.product_id.is_storable
            and not move.picked
            and float_compare(move.quantity, move.product_uom_qty,
                              precision_rounding=move.product_uom.rounding) < 0)

    def _rm_lock_completion(self):
        (self.rm_order_line_id | self.rm_batch_line_ids)._rm_lock()
        self.invalidate_recordset(['state', 'qty_producing', 'move_raw_ids', 'qty_produced'])

    def button_mark_done(self):
        rack_orders = self.filtered('rm_order_line_id')
        if not rack_orders:
            return super().button_mark_done()
        managed = rack_orders.filtered(lambda mo: mo.state not in ('done', 'cancel'))
        managed._rm_check_completion()
        managed._rm_lock_completion()
        managed = managed.filtered(lambda mo: mo.state not in ('done', 'cancel'))
        ordinary = self - rack_orders
        if not managed:
            return super(MrpProduction, ordinary).button_mark_done() if ordinary else True
        ordered = managed._rm_completion_order()
        ordered._rm_check_completion()

        supporting = ordered & ordered.mapped(lambda mo: mo._rm_pending_child_productions())
        # Keep the reservations for direct completion and roll them back when opening the dialog.
        try:
            with self.env.cr.savepoint():
                ordered.action_assign()
                preview = [(move.raw_material_production_id.display_name, move.product_id.display_name,
                            move.product_uom_qty - move.quantity, move.product_uom.display_name)
                           for move in ordered._rm_completion_shortages()]
                if supporting or preview:
                    raise _CompletionPreviewRollback()
        except _CompletionPreviewRollback:
            return self.env['rm.mo.completion.wizard']._open(managed | ordinary, supporting, preview)
        return super(MrpProduction, managed | ordinary).button_mark_done()

    def _rm_force_complete(self, strict=False, approved=None):
        managed = self.filtered(lambda mo: mo.rm_order_line_id and mo.state not in ('done', 'cancel'))
        managed._rm_check_completion()
        managed._rm_lock_completion()
        managed = managed.filtered(lambda mo: mo.state not in ('done', 'cancel'))
        ordered = managed._rm_completion_order()
        ordered._rm_check_completion()
        for mo in ordered:
            if mo.state == 'draft':
                mo.action_confirm()
            mo.action_assign()
            shortages = mo._rm_completion_shortages()
            if strict:
                partial = mo.move_raw_ids.filtered(lambda m: m.picked and m.product_id.is_storable
                    and m.state not in ('done', 'cancel') and float_compare(
                        m.quantity, m.product_uom_qty, precision_rounding=m.product_uom.rounding) < 0)
                if partial:
                    raise UserError(_('Review partially picked components on %s before completing production.') % mo.display_name)
                if any(not approved_shortage(move, approved) for move in shortages
                       if not approved or move.product_id.tracking == 'none'):
                    raise RackMaterialShortage(_("%s has missing materials. Check availability before completion.") % mo.display_name)
            tracked = shortages.filtered(lambda move: move.product_id.tracking != 'none')
            if tracked:
                raise UserError(_('Enter the lot or serial numbers on %(mo)s for: %(materials)s.',
                                  mo=mo.display_name, materials=', '.join(tracked.product_id.mapped('display_name'))))
            forced = [(move.product_id.display_name, move.product_uom_qty - move.quantity,
                       move.product_uom.display_name) for move in shortages]
            if (strict or shortages) and not mo.qty_producing and mo._auto_production_checks():
                mo._set_quantities()
            for move in shortages.filtered(lambda move: not move.picked):
                move._set_quantity_done(move.product_uom_qty)
                move.picked = True
            super(MrpProduction, mo.with_context(skip_redirection=True)).button_mark_done()
            if mo.state != 'done':
                raise UserError(_('Open %(mo)s and complete its Odoo production checks before retrying this selection.',
                                  mo=mo.display_name))
            if forced:
                mo.message_post(body=_('Material consumption approved with a stock shortage: %(materials)s.',
                    materials=', '.join('%s: %g %s' % item for item in forced)))

        ordinary = self.filtered(lambda mo: not mo.rm_order_line_id and mo not in ordered
                                 and mo.state not in ('done', 'cancel'))
        return super(MrpProduction, ordinary).button_mark_done() if ordinary else True


class StockPicking(models.Model):
    _inherit = 'stock.picking'

    def action_cancel(self):
        if self.move_ids.filtered(lambda m: m.state not in ('done', 'cancel') and m.rm_order_line_id and not m.rm_order_line_id.rm_cancelled):
            raise UserError(_('Cancel or revise the originating rack line to release this delivery.'))
        return super().action_cancel()

    def button_validate(self):
        if len(self) == 1 and self.env.user.has_group("ribbon_medal.group_rm_production"):
            prompt = self._rm_completion_prompt()
            if prompt:
                return prompt
        for picking in self:
            legacy = picking._rm_related_productions()
            if legacy:
                raise UserError(_('Complete the existing rack manufacturing orders before validating delivery.'))
            active_moves = picking.move_ids.filtered(lambda move: move.state not in ('done', 'cancel'))
            racks = active_moves.filtered(lambda move: move.rm_order_line_id and move.sale_line_id)
            lines = racks.rm_order_line_id
            if lines:
                lines._rm_require_role('delivery')
                if lines.filtered(lambda line: not line.rm_started):
                    raise UserError(_('Apply the rack fulfillment choice before validating its waiting delivery.'))
                picking.action_assign()
                has_picked_moves = any(active_moves.mapped('picked'))
                for move in racks:
                    quantity = move.quantity
                    if has_picked_moves:
                        quantity = sum(item.product_uom_id._compute_quantity(item.quantity, move.product_uom, round=False)
                                       for item in move.move_line_ids.filtered('picked'))
                    if float_compare(quantity, move.product_uom_qty, precision_rounding=move.product_uom.rounding) != 0:
                        raise UserError(_('Deliver whole rack lines only. Reserve and pick their full quantities first.'))
                if lines.rm_production_ids.filtered(lambda mo: mo.state not in ('done', 'cancel')):
                    raise UserError(_('Staff must complete manufacturing before delivery.'))
        return super().button_validate()


class SaleOrder(models.Model):
    _inherit = 'sale.order'

    rm_delivery_picking_id = fields.Many2one('stock.picking', copy=False, readonly=True, check_company=True)

    def _rm_bulk_start_lines(self):
        self.ensure_one()
        return self.order_line.filtered(lambda line: line.rack_type and not line.rm_started and not line.rm_cancelled
            and not (line.rack_unit_id or line.tunic_medal_rack_unit_id or line.meskit_medal_rack_unit_id))

    def action_rm_preview_bulk_production(self):
        self.ensure_one()
        self.check_access('write')
        self.order_line._rm_require_role('sales')
        if self.state != 'sale':
            raise UserError(_('Confirm the sales order first.'))
        wizard = self.env['rm.bulk.production.preview'].create({'order_id': self.id})
        return {'type': 'ir.actions.act_window', 'res_model': wizard._name, 'res_id': wizard.id,
                'view_mode': 'form', 'target': 'new', 'name': _('Start Bulk Production')}

    def _rm_start_bulk_production(self):
        self.ensure_one()
        self.check_access('write')
        lines = self._rm_bulk_start_lines()
        lines._rm_require_role('sales')
        lines._rm_lock()
        lines = self._rm_bulk_start_lines() & lines
        if self.state != 'sale' or not lines:
            raise UserError(_('There are no confirmed rack lines waiting to start.'))
        lines._rm_ensure_delivery()
        batches = defaultdict(list)
        for line in lines.sorted(lambda item: (item.rm_supply_mode != 'stock', item.id)):
            tree, missing, moves = line._rm_start_allocation()
            if not missing:
                continue
            if line._rm_deposit_quantities():
                # Customer-supplied materials belong to one recipient.
                line._rm_manufacture_tree(tree, missing, moves, force=line.rm_supply_mode == 'manufacture')
                continue
            key = (line.rack_type, line.rm_supply_mode, line.rm_instructions or '',
                   json.dumps(line.rm_snapshot['tree'], sort_keys=True))
            batches[key].append((line, tree, missing, moves))
        for batch in batches.values():
            owner, tree, _qty, _moves = batch[0]
            recipients = lines.browse([line.id for line, _tree, _qty, _moves in batch])
            destinations = self.env['stock.move']
            quantity = 0
            for line, _tree, missing, moves in batch:
                destinations |= moves
                quantity += missing
                if len(batch) > 1:
                    line._rm_write_control({'rm_batch_make_qty': missing})
            owner._rm_manufacture_tree(tree, quantity, destinations, force=owner.rm_supply_mode == 'manufacture',
                                       batch_lines=recipients if len(batch) > 1 else None)
        self.message_post(body=_('Started fulfillment for %s rack lines.') % len(lines))
        if self.order_line.rm_production_ids:
            action = self.action_view_manufacturing_orders()
            action['name'] = _('Production for %s') % self.name
            return action
        return self.action_rm_open_or_create_delivery()

    def _rm_get_delivery_picking(self, line):
        self.ensure_one()
        order = self.with_company(self.company_id)
        warehouse = order.warehouse_id
        if warehouse.delivery_steps != 'ship_only':
            raise UserError(_('Use a warehouse configured for one-step delivery for rack fulfillment.'))

        order.flush_recordset(['procurement_group_id', 'rm_delivery_picking_id'])
        self.env.cr.execute('SELECT id FROM sale_order WHERE id = %s FOR UPDATE', [order.id])
        order.invalidate_recordset(['procurement_group_id', 'rm_delivery_picking_id'])
        if not order.procurement_group_id:
            values = dict(line._prepare_procurement_group_vals(), sale_id=order.id)
            order.procurement_group_id = order.env['procurement.group'].create(values)
        elif not order.procurement_group_id.sale_id:
            order.procurement_group_id.sale_id = order
        elif order.procurement_group_id.sale_id != order:
            raise UserError(_('The delivery procurement group is linked to a different sale order.'))

        values = {
            'company_id': order.company_id.id, 'group_id': order.procurement_group_id.id,
            'picking_type_id': warehouse.out_type_id.id, 'partner_id': order.partner_shipping_id.id,
            'location_id': warehouse.lot_stock_id.id,
            'location_dest_id': order.partner_shipping_id.property_stock_customer.id,
        }
        Picking = order.env['stock.picking']
        domain = [(field, '=', value) for field, value in values.items()]
        domain += [('state', 'not in', ('done', 'cancel')), ('return_id', '=', False)]
        picking = order.rm_delivery_picking_id.filtered_domain(domain) or Picking.search(domain, order='id', limit=1)
        if not picking:
            picking = Picking.create(dict(values, origin=order.name))
        if picking != order.rm_delivery_picking_id:
            # Persist the choice on the locked order so concurrent retries see the same transfer.
            order.rm_delivery_picking_id = picking
        return picking

    def action_cancel(self):
        self.order_line.filtered(lambda l: l.rack_type and not l.rm_cancelled and (l.rm_snapshot or l.rm_move_ids)).action_rm_cancel()
        return super().action_cancel()


class Personnel(models.Model):
    _inherit = 'res.partner'

    def _rm_create_rack_quotation(self, rack_type):
        self.ensure_one()
        self.env['sale.order.line']._rm_require_role('sales')
        product = self._resolve_rack_variant(rack_type)
        if not product:
            return self._rm_personnel_awards_action()
        order = self.env['sale.order'].create({'partner_id': self.id, 'person_id': self.id})
        line = self.env['sale.order.line'].create({'order_id': order.id, 'person_id': self.id,
            'rack_type': rack_type, 'product_id': product.id, 'product_uom_qty': 1,
            'rm_fastening_type': 'pin' if rack_type == 'ribbon' else False})
        line._apply_rack_person()
        return {'type': 'ir.actions.act_window', 'name': _('Rack Quotation'),
            'res_model': 'sale.order', 'res_id': order.id, 'view_mode': 'form'}

    def action_issue_ribbon_rack(self):
        return self._rm_create_rack_quotation('ribbon')

    def action_issue_tunic_medal_rack(self):
        return self._rm_create_rack_quotation('tunic_medal')

    def action_issue_meskit_medal_rack(self):
        return self._rm_create_rack_quotation('meskit_medal')
