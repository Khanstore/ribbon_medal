# -*- coding: utf-8 -*-
import json
from collections import Counter, defaultdict
from types import SimpleNamespace

from markupsafe import Markup
from odoo import _, api, fields, models
from odoo.exceptions import AccessError, UserError, ValidationError
from odoo.osv import expression
from odoo.tools.image import image_data_uri
from odoo.tools.misc import formatLang

from ..tools.bulk_order import _rack_point_price
from ..tools.fastening import FASTENINGS
from ..tools.workflow_presentation import render_rack_stock_summary


class RmSaleLinePersonWizard(models.TransientModel):
    _name = 'rm.sale.line.person.wizard'
    _description = 'Select Person for a Rack Order Line'

    # Either line_id is set (re-price/re-note an existing rack line) or
    # order_id is set (create a brand-new rack line on that order, of
    # the type given by rack_type, fully priced and noted, in one step).
    line_id = fields.Many2one('sale.order.line')
    order_id = fields.Many2one('sale.order')
    rm_fastening_type = fields.Selection(FASTENINGS, string='Fastening')
    rm_fastening_override = fields.Boolean(string='Override Fastening Material')
    rm_fastening_product_id = fields.Many2one(
        'product.product', string='Velcro / Width', domain=[('is_storable', '=', True)]
    )
    rm_fastening_cm = fields.Float(string='Length per Rack (cm)', default=12)
    rm_fastening_extra = fields.Float(string='Extra per Rack (company currency)')
    fastening_summary = fields.Char(compute='_compute_fastening_summary', string='Per Rack')

    @api.depends(
        'rm_fastening_type',
        'rm_fastening_override',
        'rm_fastening_product_id',
        'rm_fastening_cm',
        'person_id',
        'rack_type',
        'preview_revision',
        'line_id.rm_snapshot',
    )
    def _compute_fastening_summary(self):
        for wizard in self:
            wizard.fastening_summary = False
            if wizard.rack_type != 'ribbon':
                continue
            if wizard.line_id.rm_snapshot:
                wizard.fastening_summary = wizard.line_id.rm_snapshot.get('pin_name') or _('Standard')
            elif wizard.rm_fastening_type and wizard.person_id:
                count = len(wizard.person_id._ribbon_acquisition_layout())
                try:
                    label, _node = self.env['rm.fastening.rule']._resolve(wizard, count)
                    wizard.fastening_summary = _('%s rows · %s') % (count, label)
                except UserError as exc:
                    wizard.fastening_summary = str(exc)

    def _fastening_values(self):
        if self.rack_type != 'ribbon':
            return {}
        self.env['rm.fastening.rule']._resolve(self, len(self.person_id._ribbon_acquisition_layout()))
        custom = self.rm_fastening_type == 'velcro' and self.rm_fastening_override
        return dict(
            rm_fastening_type=self.rm_fastening_type,
            rm_pin_id=False,
            rm_fastening_override=custom,
            rm_fastening_product_id=self.rm_fastening_product_id.id if custom else False,
            rm_fastening_cm=self.rm_fastening_cm if custom else 0,
            rm_fastening_extra=self.rm_fastening_extra if custom else 0,
        )

    rack_quantity = fields.Float(
        string='Rack Qty',
        default=1.0,
        required=True,
        help='Number of identical rack units on this Sale Order line. Deposited medal quantities are totals across this entire order line.',
    )
    rack_type = fields.Selection(
        [
            ('ribbon', 'Ribbon Rack'),
            ('tunic_medal', 'Tunic Medal Rack'),
            ('meskit_medal', 'Meskit Medal Rack'),
        ],
        default='ribbon',
        required=True,
        help='Which rack product this wizard is picking a Person for - '
        'set by the button/line that opened it.',
    )
    search_term = fields.Char(string='Search')
    initial_deposit_quantities = fields.Text(
        string='Existing deposit quantities',
        default='{}',
        help='Internal JSON snapshot used to restore quantities when editing an order line.',
    )
    result_line_ids = fields.One2many(
        'rm.sale.line.person.wizard.result',
        'wizard_id',
        string='Matching People',
        compute='_compute_results',
        readonly=True,
    )
    person_id = fields.Many2one(
        'res.partner',
        string='Person',
        domain=[('is_person', '=', True)],
        help='Pick the matching person from the results below, or type '
        'a name/ID/phone/mobile/email directly into this field to '
        'search.',
    )
    preview_revision = fields.Integer(default=0)
    available_award_ids = fields.Many2many(
        'rm.prb',
        string='Medal-Eligible Awards',
        compute='_compute_available_award_ids',
        help='This person\'s medal-eligible awards for this rack type\'s '
        "size - the pool deposited_award_ids can pick from. Empty "
        "for a Ribbon Rack line (no medal in it).",
    )
    deposit_line_ids = fields.One2many(
        'rm.sale.line.person.wizard.deposit', 'wizard_id', string='Customer-Deposited Medals', copy=False
    )
    rack_total_price = fields.Float(
        string='Estimated Price', compute='_compute_rack_total_price', readonly=True
    )
    rack_preview_image = fields.Image(string='Rack Preview', compute='_compute_rack_details')
    rack_preview_html = fields.Html(compute='_compute_rack_details', sanitize=False)
    rack_stock_details = fields.Html(
        string='Warehouse Stock', compute='_compute_rack_details', sanitize=False
    )
    rm_supply_mode = fields.Selection(
        selection=lambda self: (
            self.env['sale.order.line']._fields['rm_supply_mode']._description_selection(self.env)
        ),
        string='Fulfillment Choice',
        default='mixed',
        required=True,
    )
    configuration_locked = fields.Boolean(compute='_compute_editable')
    fulfillment_locked = fields.Boolean(compute='_compute_editable')

    @api.model
    def default_get(self, fields_list):
        values = super().default_get(fields_list)

        # On the edit path, the persisted order line is the source of truth.
        # Do not rely only on context defaults: view/action customizations can
        # omit or override them and silently open a wizard with stale values.
        line_id = values.get('line_id') or self.env.context.get('default_line_id')
        line = (
            self.env['sale.order.line'].browse(line_id).exists() if line_id else self.env['sale.order.line']
        )
        if line:
            if line.rack_type == 'ribbon':
                for key, value in line._rm_fastening_defaults().items():
                    if key in fields_list:
                        values[key] = value
            if 'person_id' in fields_list:
                values['person_id'] = line.person_id.id
            if 'rack_type' in fields_list:
                values['rack_type'] = line.rack_type
            if 'rack_quantity' in fields_list:
                values['rack_quantity'] = line.product_uom_qty or 1.0
            if 'line_id' in fields_list:
                values['line_id'] = line.id
            if 'initial_deposit_quantities' in fields_list:
                values['initial_deposit_quantities'] = line.deposited_award_quantities or '{}'
            if 'rm_supply_mode' in fields_list:
                values['rm_supply_mode'] = line.rm_supply_mode

        person_id = values.get('person_id') or self.env.context.get('default_person_id')
        rack_type = values.get('rack_type') or self.env.context.get('default_rack_type')
        raw = (
            values.get('initial_deposit_quantities')
            or (line.deposited_award_quantities if line else False)
            or self.env.context.get('default_initial_deposit_quantities')
            or '{}'
        )
        try:
            old = {int(key): max(0, int(value)) for key, value in json.loads(raw).items()}
        except (ValueError, TypeError, AttributeError):
            old = {}

        if person_id and rack_type in ('tunic_medal', 'meskit_medal') and 'deposit_line_ids' in fields_list:
            person = self.env['res.partner'].browse(person_id).exists()
            if person:
                size = 'l' if rack_type == 'tunic_medal' else 's'
                values['deposit_line_ids'] = [
                    (
                        0,
                        0,
                        {
                            'award_id': award.id,
                            'quantity': min(
                                old.get(award.id, 0),
                                self._award_count_for_person(person, award.id, size)
                                * (values.get('rack_quantity') or 1.0),
                            ),
                        },
                    )
                    for award in person._get_medal_rack_awards(size)
                ]
        return values

    @api.model
    def _award_count_for_person(self, person, award_id, size):
        return person._rm_medal_award_quantities(size).get(award_id, 0) if person else 0

    def _deposit_row_values(self, old=None):
        self.ensure_one()
        if not self.person_id or self.rack_type == 'ribbon':
            return []
        size = 'l' if self.rack_type == 'tunic_medal' else 's'
        counts = self.person_id._rm_medal_award_quantities(size)
        old = old or {}
        return [
            {
                'award_id': award.id,
                'award_name': award.display_name,
                'acquired_quantity': counts[award.id],
                'quantity': min(old.get(award.id, 0), counts[award.id] * max(0, self.rack_quantity)),
            }
            for award in self.env['rm.prb'].browse(list(counts)).sorted('sequence')
        ]

    def _sync_deposit_rows(self, preserve=True):
        for wizard in self:
            old = {row.award_id.id: row.quantity for row in wizard.deposit_line_ids} if preserve else {}
            if preserve and not old:
                try:
                    old = {
                        int(k): int(v)
                        for k, v in json.loads(wizard.initial_deposit_quantities or '{}').items()
                    }
                except (ValueError, TypeError, AttributeError):
                    old = {}
            wizard.deposit_line_ids = [(5, 0, 0)] + [(0, 0, vals) for vals in wizard._deposit_row_values(old)]

    @api.model_create_multi
    def create(self, vals_list):
        # The existing-line button creates this transient directly without default_line_id.
        for vals in vals_list:
            if vals.get('line_id'):
                line = self.env['sale.order.line'].browse(vals['line_id'])
                if line.rack_type == 'ribbon':
                    for key, value in line._rm_fastening_defaults().items():
                        vals.setdefault(key, value)
        records = super().create(vals_list)
        records._sync_deposit_rows()
        return records

    def write(self, vals):
        changed = any(key in vals for key in ('person_id', 'rack_type'))
        old_people = {wizard.id: wizard.person_id.id for wizard in self}
        result = super().write(vals)
        if changed:
            for wizard in self:
                wizard._sync_deposit_rows(preserve=old_people[wizard.id] == wizard.person_id.id)
        return result

    @api.depends(
        'order_id.state',
        'line_id.state',
        'line_id.rm_snapshot',
        'line_id.rm_started',
        'line_id.rm_cancelled',
        'line_id.rack_unit_id',
        'line_id.tunic_medal_rack_unit_id',
        'line_id.meskit_medal_rack_unit_id',
    )
    def _compute_editable(self):
        for wizard in self:
            line = wizard.line_id
            order = line.order_id or wizard.order_id
            wizard.fulfillment_locked = bool(
                order.state == 'cancel'
                or line.rm_started
                or line.rm_cancelled
                or line.rack_unit_id
                or line.tunic_medal_rack_unit_id
                or line.meskit_medal_rack_unit_id
            )
            wizard.configuration_locked = bool(line.rm_snapshot or wizard.fulfillment_locked)

    def _rack_catalogue_preview(self):
        """Look up the exact catalogue products without creating any variants."""
        self.ensure_one()
        if self.rack_type == 'ribbon':
            layout = self.person_id._ribbon_acquisition_layout()
            rows = [self.env['rm.prb'].browse([entry.award_id.id for entry in group]) for group in layout]
            devices = [
                [entry.attachment_id or entry.award_id.attachment_id for entry in group] for group in layout
            ]
            if not rows:
                return False, []
            Rack = self.env['rm.rack.product']
            Row = self.env['rm.rack.line']
            keys = [Row._key_for_award_ids(row.ids) for row in rows]
            by_key = {row.identity_key: row for row in Row.search([('identity_key', 'in', keys)])}
            rack = Rack
            if all(key in by_key for key in keys):
                rack_key = Rack._key_for_line_ids([by_key[key].id for key in keys])
                rack = Rack.search([('identity_key', '=', rack_key)], limit=1)
            counts = Counter(keys)
            parts = [
                (_('Ribbon row %s', index), by_key.get(key, Row).product_id, counts[key])
                for index, key in enumerate(counts, start=1)
            ]
            image = Rack._rm_render_rack_image(rows, devices)
        else:
            size = 'l' if self.rack_type == 'tunic_medal' else 's'
            awards = self.person_id._get_medal_rack_awards(size)
            if not awards:
                return False, []
            Part = self.env['rm.medal.part']
            key = Part._key_for_award_ids(awards.ids, size)
            part = Part.search([('identity_key', '=', key)], limit=1)
            Rack = self.env['rm.medal.rack']
            rack = Rack.search([('identity_key', '=', key)], limit=1)
            parts = [(_('Medal part'), part.product_id, 1)]
            image = Rack._rm_render_rack_image(awards[::-1])
        product = rack.product_id
        title = _('Complete rack')
        if self.rack_type == 'ribbon' and not self.rm_fastening_type:
            title = _('Complete rack (catalogue only)')
        elif self.rack_type == 'ribbon':
            order = self.line_id.order_id or self.order_id
            try:
                label, node = self.env['rm.fastening.rule']._resolve(self, len(rows))
                material = self.env['product.product'].browse(node['product'])
                parts.append(('%s (%s)' % (label, material.uom_id.name), material, node['qty']))
                title = _('Complete rack · %s', label)
                if product and order.company_id:
                    line = (
                        self.env['sale.order.line']
                        .with_company(order.company_id)
                        .new(
                            {
                                'order_id': order.id,
                                'company_id': order.company_id.id,
                                'person_id': self.person_id.id,
                                'rack_type': self.rack_type,
                                'product_id': product.id,
                                'rm_backing_id': self.line_id.rm_backing_id.id,
                                'rm_bulk_attachment_plan': self.line_id.rm_bulk_attachment_plan,
                                **self._fastening_values(),
                            }
                        )
                    )
                    product = line._rm_design(preview=True)
                    parts.insert(0, self._alternative_stock_row(line))
                elif product:
                    title, product = _('Select an order to check rack stock'), None
            except AccessError:
                title, product = _('Rack stock requires inventory and BOM access'), None
            except UserError as error:
                title, product = _('Complete rack · %s', str(error)), None
        return image, [(title, product, 1), *parts]

    def _rack_saved_preview(self):
        """Use the accepted design and its actual stock identities."""
        self.ensure_one()
        line = self.line_id
        snapshot = line.rm_snapshot or {}
        product = line.product_id
        is_ribbon = line.rack_type == 'ribbon'
        model = 'rm.rack.product' if is_ribbon else 'rm.medal.rack'
        rack = (
            self.env[model].search(
                [
                    ('product_id', '=', snapshot.get('base_product') or product.id),
                ],
                limit=1,
            )
            if product
            else self.env[model]
        )
        image = product.image_1920
        if not image and rack:
            layout = rack._get_own_rows() if is_ribbon else rack._get_own_row()
            image = rack._rm_render_rack_image(layout)

        quantities = Counter()
        if snapshot:
            for child in snapshot['tree']['children']:
                if child['children']:
                    quantities[child['product']] += child['qty']
        elif is_ribbon:
            quantities.update(
                entry.line_id.product_id.id
                for entry in rack.rack_line_ids.sorted('sequence')
                if entry.line_id.product_id
            )
        elif rack.part_id.product_id:
            quantities[rack.part_id.product_id.id] = 1
        products = self.env['product.product'].browse(list(quantities)).exists()
        parts = [
            (_('Ribbon row %s', index) if is_ribbon else _('Medal part'), part, quantities[part.id])
            for index, part in enumerate(products, start=1)
        ]
        if is_ribbon and line.rm_fastening_type:
            parts.insert(0, self._alternative_stock_row(line))
        return image, [(_('Complete rack'), product, 1), *parts]

    def _alternative_stock_row(self, line):
        try:
            if line.rm_snapshot:
                warehouse = line.order_id.warehouse_id
                requested, (alternate, tree) = line._rm_fit_pair(warehouse)
            else:
                alternate = line._rm_fit_probe(True)
                tree = alternate._rm_design(preview=True, for_stock=True)
            label = dict(FASTENINGS)[alternate.rm_fastening_type]
            return _('Alternative · %s', label), self.env['product.product'].browse(tree['product']), 0
        except (AccessError, UserError):
            return _('Alternative unavailable for review'), None, 0

    def _rack_stock_summary(self, warehouse, items):
        """Show free stock, reserved stock and unfilled demand separately."""
        self.ensure_one()
        company = warehouse.company_id
        location = warehouse.lot_stock_id
        products = self.env['product.product'].browse([product.id for _, product, _qty in items if product])
        tracked = products.filtered('is_storable')
        stock_products = tracked.with_context({}, allowed_company_ids=[company.id], location=location.id)
        stock = {product.id: (product.qty_available, product.free_qty) for product in stock_products}
        moves = (
            self.env['stock.move'].search(
                [
                    ('product_id', 'in', tracked.ids),
                    ('company_id', '=', company.id),
                    ('location_id', 'child_of', location.id),
                    ('state', 'in', ('waiting', 'confirmed', 'partially_available', 'assigned')),
                    '|',
                    ('location_dest_id.usage', '=', 'customer'),
                    ('raw_material_production_id', '!=', False),
                ]
            )
            if tracked
            else self.env['stock.move']
        )
        waiting = defaultdict(float)
        own_reserved = defaultdict(float)
        line = self.line_id
        for move in moves:
            product = move.product_id
            if line and (move.rm_order_line_id == line or move.sale_line_id == line):
                own_reserved[product.id] += move.product_uom._compute_quantity(
                    move.quantity, product.uom_id, round=False
                )
            else:
                unfilled = max(0, move.product_uom_qty - move.quantity)
                waiting[product.id] += move.product_uom._compute_quantity(
                    unfilled, product.uom_id, round=False
                )

        def amount(value):
            return formatLang(self.env, value, dp='Product Unit of Measure')

        rows = []
        for label, product, per_rack_qty in items:
            required = amount(per_rack_qty * max(0, self.rack_quantity)) if per_rack_qty else '—'
            own = ''
            if product is None:
                detail = _('Rack stock could not be checked')
                figures = ['—'] * 4
            elif product.id in stock:
                detail = product.display_name
                label = Markup(
                    '<button type="button" class="btn btn-link text-start p-0 rm-moves-link" data-product-id="%s" title="%s">%s</button>'
                ) % (product.id, _('View stock moves'), label)
                on_hand, free = stock[product.id]
                reserved = max(0, on_hand - free)
                figures = [amount(value) for value in (on_hand, max(0, free), reserved, waiting[product.id])]
                if reserved > 0:
                    figures[2] = Markup(
                        '<button type="button" class="btn btn-link p-0 rm-reservation-link" data-product-id="%s" title="View reservations">%s</button>'
                    ) % (product.id, amount(reserved))
                if own_reserved[product.id] > 0:
                    own = _('%s for this line', amount(own_reserved[product.id]))
            elif product:
                detail = _('Inventory tracking is off')
                figures = ['—'] * 4
            else:
                detail = _('No matching stock product')
                figures = [amount(0)] * 4
            rows.append((label, detail, required, figures, own))

        return render_rack_stock_summary(
            warehouse.display_name,
            rows,
            headings=(_('Item'), _('Need'), _('On hand'), _('Free'), _('Reserved'), _('Waiting')),
            note=_(
                'Click an item for stock moves. Waiting shows unreserved demand for other deliveries and production.'
            ),
        )

    @api.depends(
        'preview_revision',
        'person_id',
        'rack_type',
        'rack_quantity',
        'configuration_locked',
        'pin_qty',
        'velcro_qty',
        'rm_fastening_type',
        'rm_fastening_override',
        'rm_fastening_product_id',
        'rm_fastening_cm',
        'line_id.product_id',
        'line_id.rm_snapshot',
        'line_id.rm_backing_id',
        'line_id.rm_pin_id',
        'order_id.warehouse_id',
        'line_id.order_id.warehouse_id',
    )
    def _compute_rack_details(self):
        for wizard in self.with_context(bin_size=False):
            line = wizard.line_id
            order = line.order_id or wizard.order_id
            image, items = False, []
            if wizard.configuration_locked and line.product_id:
                image, items = wizard._rack_saved_preview()
            elif wizard.person_id:
                image, items = wizard._rack_catalogue_preview()
            wizard.rack_preview_image = image
            # The transient ID can stay the same across edits. Send the artwork
            # with the onchange response so a cached /web/image URL cannot mask it.
            wizard.rack_preview_html = (
                Markup('<img alt="%s" src="%s"/>') % (_('Rack image'), image_data_uri(image))
                if image
                else False
            )

            if not wizard.person_id:
                message = _('Choose a person to check rack stock.')
            elif not items:
                message = _('No eligible awards for this rack type.')
            elif not order.warehouse_id.lot_stock_id:
                message = _('Select a warehouse on the order to check stock.')
            elif not line.rm_snapshot and (line.rm_pin_id or (line.rm_backing_id and wizard.rack_type != 'ribbon')):
                message = _('Confirm the design to check exact stock for this backing and fastening.')
            else:
                try:
                    wizard.rack_stock_details = wizard._rack_stock_summary(order.warehouse_id, items)
                except AccessError:
                    message = _('Inventory access is required to view these stock quantities.')
                else:
                    continue
            wizard.rack_stock_details = Markup('<p class="text-muted mb-2">%s</p>') % message

    @api.depends('preview_revision', 'person_id', 'rack_type')
    def _compute_available_award_ids(self):
        for wizard in self:
            if wizard.person_id and wizard.rack_type in ('tunic_medal', 'meskit_medal'):
                size = 'l' if wizard.rack_type == 'tunic_medal' else 's'
                wizard.available_award_ids = wizard.person_id._get_medal_rack_awards(size)
            else:
                wizard.available_award_ids = self.env['rm.prb']

    @api.depends('search_term')
    def _compute_results(self):
        Person = self.env['res.partner']
        for wizard in self:
            term = wizard.search_term
            if not term:
                wizard.result_line_ids = [(5, 0, 0)]
                continue
            or_clauses = [
                [('name', 'ilike', term)],
                [('id_number', 'ilike', term)],
                [('phone', 'ilike', term)],
                [('mobile', 'ilike', term)],
                [('email', 'ilike', term)],
                [('rank_id.name', 'ilike', term)],
                [('current_workplace.name', 'ilike', term)],
            ]
            domain = expression.AND([[('is_person', '=', True)], expression.OR(or_clauses)])
            people = Person.search(domain, limit=20)
            wizard.result_line_ids = [(5, 0, 0)] + [(0, 0, {'person_id': person.id}) for person in people]

    def _deposit_quantities(self):
        self.ensure_one()
        return {
            str(line.award_id.id): int(line.quantity or 0)
            for line in self.deposit_line_ids
            if line.award_id and line.quantity > 0
        }

    @api.onchange('person_id', 'rack_type')
    def _onchange_deposit_award_rows(self):
        self._sync_deposit_rows(preserve=False)

    @api.onchange('preview_revision')
    def _onchange_person_saved(self):
        for wizard in self:
            if wizard.preview_revision and not wizard.configuration_locked:
                wizard._sync_deposit_rows()

    @api.onchange('rack_quantity')
    def _onchange_rack_quantity(self):
        for wizard in self:
            for row in wizard.deposit_line_ids:
                row.quantity = min(row.quantity, row.acquired_quantity * max(0, wizard.rack_quantity))

    def action_refresh_awards(self):
        self.ensure_one()
        if not self.configuration_locked:
            self._sync_deposit_rows()
        return self.action_refresh_stock()

    def action_refresh_stock(self):
        self.ensure_one()
        return {
            'type': 'ir.actions.act_window',
            'name': _('Configure Rack'),
            'res_model': self._name,
            'res_id': self.id,
            'view_mode': 'form',
            'target': 'new',
        }

    def _award_acquisition_count(self, award_id, size):
        self.ensure_one()
        return self._award_count_for_person(self.person_id, award_id, size)

    def _award_max_deposit_quantity(self, award_id, size):
        self.ensure_one()
        # A customer can supply at most the person's acquired quantity for
        # each identical rack unit.  Rack Qty therefore multiplies the pool.
        return self._award_acquisition_count(award_id, size) * (self.rack_quantity or 1.0)

    def _manual_bulk_preview(self, company, currency, order):
        self.ensure_one()
        bulk = self.line_id.rm_bulk_line_id.bulk_id
        kind = self.rack_type
        if not bulk or not kind or bulk[kind + '_rate_mode'] == 'auto':
            return None
        person = self.person_id.with_company(company)
        if kind == 'ribbon':
            ids = [row.award_id.id for group in person._ribbon_acquisition_layout() for row in group]
        else:
            size = 'l' if kind == 'tunic_medal' else 's'
            ids = [row.award_id.id for row in person._rm_medal_source_rows(size)]
        # Use unsaved wizard quantities and the proposed design without writing the sale line.
        proposed = SimpleNamespace(
            env=self.env,
            rm_bulk_line_id=self.line_id.rm_bulk_line_id,
            company_id=company,
            currency_id=currency,
            order_id=order,
            product_uom_qty=self.rack_quantity,
            rm_bulk_attachment_plan=False,
            person_id=person,
            rack_type=kind,
        )
        rates = {rate._rate_key(): rate for rate in bulk.rate_ids}
        amount = _rack_point_price(proposed, ids, rates, False, self._deposit_quantities())
        if amount is not None:
            options = self.line_id.rm_backing_id | self.line_id.rm_pin_id
            return amount + company.currency_id._convert(
                sum(options.mapped('price_extra')),
                currency,
                company,
                fields.Date.to_date(order.date_order),
                round=False,
            )
        return None

    @api.depends(
        'preview_revision',
        'person_id',
        'rack_type',
        'rack_quantity',
        'deposit_line_ids.quantity',
        'velcro_qty',
        'deposit_line_ids.award_id',
        'order_id',
        'line_id',
        'rm_fastening_type',
        'rm_fastening_extra',
        'rm_fastening_override',
        'line_id.rm_backing_id',
        'line_id.rm_pin_id',
        'configuration_locked',
        'line_id.price_unit',
    )
    def _compute_rack_total_price(self):
        for wizard in self:
            if wizard.configuration_locked and wizard.line_id:
                wizard.rack_total_price = wizard.line_id.price_unit
                continue
            order = wizard.line_id.order_id or wizard.order_id
            company = order.company_id or self.env.company
            currency = order.currency_id or company.currency_id
            wizard.rack_total_price = self.env['sale.order.line']._rm_price_values(
                wizard.person_id,
                wizard.rack_type,
                wizard.rack_quantity,
                wizard._deposit_quantities(),
                company,
                currency,
                fields.Date.to_date(order.date_order) or fields.Date.context_today(wizard),
                wizard.line_id.rm_backing_id | wizard.line_id.rm_pin_id,
            )
            if (
                wizard.line_id
                and wizard.line_id.rm_bulk_line_id
                and wizard.person_id
                and wizard.rack_quantity > 0
            ):
                manual = wizard._manual_bulk_preview(company, currency, order)
                if manual is not None:
                    wizard.rack_total_price = manual
            if wizard.rack_type == 'ribbon' and getattr(wizard, 'rm_fastening_type', False):
                extra = (
                    wizard.rm_fastening_extra
                    if wizard.rm_fastening_type == 'velcro' and wizard.rm_fastening_override
                    else 0
                )
                if extra and wizard.rack_quantity:
                    extra *= wizard.velcro_qty / wizard.rack_quantity
                if wizard.line_id.rm_pin_id:
                    extra -= wizard.line_id.rm_pin_id.price_extra
                if extra:
                    wizard.rack_total_price += company.currency_id._convert(
                        extra,
                        currency,
                        company,
                        fields.Date.to_date(order.date_order) or fields.Date.context_today(wizard),
                    )

    def action_confirm(self):
        self.ensure_one()
        line = self.line_id
        if line:
            if not line.exists():
                raise UserError(_('This order line no longer exists. Reopen the order and try again.'))
            line.check_access('write')
            line._rm_lock()
        self._compute_editable()
        if self.fulfillment_locked:
            raise UserError(_('The fulfillment choice is locked for this rack line.'))

        reload_action = {'type': 'ir.actions.client', 'tag': 'soft_reload'}
        if line.rm_snapshot:
            self._check_supply_choice(line._rm_deposit_quantities())
            line.rm_supply_mode = self.rm_supply_mode
            return reload_action

        if not self.person_id:
            raise UserError(_('Select a person before applying this rack.'))
        self.deposit_line_ids._check_quantity()
        quantities = self._deposit_quantities()
        self._check_supply_choice(quantities)
        config = self.env['sale.order']._get_rack_kind_config()
        cfg = config.get(self.rack_type)
        if not cfg:
            raise UserError(_('Unknown rack type.'))

        if self.rack_quantity <= 0 or self.rack_quantity != int(self.rack_quantity):
            raise UserError(_('Rack Qty must be a positive whole number.'))

        fastening = self._fastening_values()
        if line:
            line.write(
                {
                    **fastening,
                    'deposited_award_quantities': json.dumps(quantities),
                    'person_id': self.person_id.id,
                    'product_uom_qty': self.rack_quantity,
                    'rm_supply_mode': self.rm_supply_mode,
                }
            )
            line._apply_rack_person()
        elif self.order_id:
            if not self.order_id.exists():
                raise UserError(_('This order no longer exists - reopen it and try again.'))
            variant = self.person_id._resolve_rack_variant(self.rack_type)
            if not variant:
                raise UserError(
                    _(
                        '%(person)s has no acquisitions on the Acquisition Ledger yet '
                        'to build a %(label)s for.'
                    )
                    % {'person': self.person_id.display_name, 'label': cfg['label']}
                )
            price = self.rack_total_price
            name_lines = [variant.name, _('(For: %s)') % self.person_id.rm_rack_label()]
            deposit_names = self.deposit_line_ids.filtered(lambda row: row.quantity > 0)
            if deposit_names:
                name_lines.append(
                    _('(Deposited: %s)')
                    % ', '.join(
                        '%s × %s' % (row.award_id.display_name, row.quantity) for row in deposit_names
                    )
                )
            line = self.env['sale.order.line'].create(
                {
                    **fastening,
                    'order_id': self.order_id.id,
                    'product_id': variant.id,
                    'rack_type': self.rack_type,
                    'rm_supply_mode': self.rm_supply_mode,
                    'product_uom_qty': self.rack_quantity,
                    'price_unit': price,
                    'person_id': self.person_id.id,
                    'deposited_award_quantities': json.dumps(quantities),
                    'name': '\n'.join(name_lines),
                }
            )
            line._apply_rack_person()
            if line.order_id.state == 'sale':
                line._rm_freeze_design()
            # Adding a brand-new rack line via this wizard also sets the
            # order-level Person to whoever was just picked - only on
            # this add-new-line path, never when this same wizard is
            # instead re-pricing/re-noting an existing line (line_id set
            # above), so editing one line's Person for a multi-person
            # order never clobbers the order's own Person.
            self.order_id.person_id = self.person_id.id
        else:
            raise UserError(_('Nothing to apply this to - reopen the order and try again.'))
        return reload_action

    def _check_supply_choice(self, quantities):
        if self.rm_supply_mode == 'stock' and any(quantities.values()):
            raise UserError(_('Use a manufacturing choice when customer-supplied medals must be installed.'))


class RmSaleLinePersonWizardDeposit(models.TransientModel):
    _name = 'rm.sale.line.person.wizard.deposit'
    _description = 'Customer-Deposited Medal Quantity (Wizard)'
    _order = 'id'

    wizard_id = fields.Many2one('rm.sale.line.person.wizard', required=True, ondelete='cascade')
    award_id = fields.Many2one('rm.prb', string='Medal / Award', required=True, readonly=True)
    award_name = fields.Char(string='Medal / Award', readonly=True)
    acquired_quantity = fields.Integer(string='Acquired per Rack', readonly=True)
    quantity = fields.Integer(string='Qty Deposited', default=0)
    max_quantity = fields.Float(compute='_compute_max_quantity', string='Max Depositable Qty')

    @api.depends('acquired_quantity', 'wizard_id.rack_quantity')
    def _compute_max_quantity(self):
        for line in self:
            wizard = line.wizard_id
            line.max_quantity = line.acquired_quantity * max(0, wizard.rack_quantity)

    @api.constrains('quantity', 'max_quantity')
    def _check_quantity(self):
        counts = {}
        for line in self:
            wizard = line.wizard_id
            size = 'l' if wizard.rack_type == 'tunic_medal' else 's'
            key = (wizard.id, wizard.person_id.id, size)
            if key not in counts:
                counts[key] = wizard.person_id._rm_medal_award_quantities(size) if wizard.person_id else {}
            limit = counts[key].get(line.award_id.id, 0) * (wizard.rack_quantity or 1.0)
            if line.quantity < 0 or line.quantity > limit:
                raise ValidationError(
                    _(
                        'Deposited quantity must be between 0 and the '
                        'number of acquired medals multiplied by Rack Qty (%s).'
                    )
                    % limit
                )


class RmSaleLinePersonWizardResult(models.TransientModel):
    _name = 'rm.sale.line.person.wizard.result'
    _description = 'Person Search Result for Rack Wizard'
    _order = 'id'

    wizard_id = fields.Many2one('rm.sale.line.person.wizard', required=True, ondelete='cascade')
    person_id = fields.Many2one('res.partner', required=True, readonly=True)
    name = fields.Char(related='person_id.name', readonly=True)
    id_number = fields.Char(related='person_id.id_number', readonly=True)
    rank_id = fields.Many2one(related='person_id.rank_id', readonly=True)
    current_workplace = fields.Many2one(related='person_id.current_workplace', readonly=True)
    phone = fields.Char(related='person_id.phone', readonly=True)

    def action_select(self):
        """Write the chosen partner directly to the owning rack wizard."""
        self.ensure_one()
        wizard = self.wizard_id.exists()
        person = self.person_id.exists()
        if not wizard or not person:
            raise UserError(_('This search result has expired. Search again and select a person.'))
        wizard.write({'person_id': person.id})
        # Return the same wizard record as a modal so the form is re-read with
        # the selected Many2one value and its dependent fields recomputed.
        view = self.env.ref('ribbon_medal.view_rm_sale_line_person_wizard_form')
        return {
            'type': 'ir.actions.act_window',
            'name': _('Configure Rack'),
            'res_model': 'rm.sale.line.person.wizard',
            'res_id': wizard.id,
            'views': [(view.id, 'form')],
            'view_mode': 'form',
            'target': 'new',
            'context': dict(
                self.env.context,
                default_person_id=person.id,
                active_model='rm.sale.line.person.wizard',
                active_id=wizard.id,
                active_ids=[wizard.id],
            ),
        }
