from collections import Counter, defaultdict
from math import isfinite
from time import monotonic

from markupsafe import Markup
from odoo import _, api, fields, models
from odoo.exceptions import AccessError, UserError, ValidationError
from odoo.tools import format_amount
from psycopg2 import IntegrityError

from ..tools.bulk_order import (
    _PREPARE_BATCH_SECONDS,
    _pack_duplicate_messages,
    _batch_messages,
    _PREPARE_BATCH_SIZE,
    _PREPARE_FIELDS,
    QUANTITY_FIELDS,
    RACK_TYPES,
    RATE_MODES,
    _eligible_index,
    _identifier,
    _mobile_key,
    _preparation_window,
    _rack_attachment_plan,
    _rack_attachments,
)


class RibbonBulkOrder(models.Model):
    _name = 'rm.bulk.order'
    _description = 'Ribbon Rack Bulk Order'
    _order = 'id desc'
    _check_company_auto = True

    name = fields.Char(required=True, default='Bulk Order')
    partner_id = fields.Many2one(
        'res.partner', string='Responsible Partner', required=True, check_company=True
    )
    company_id = fields.Many2one('res.company', required=True, default=lambda self: self.env.company)
    sale_order_id = fields.Many2one(
        'sale.order',
        string='Quotation / Sale Order',
        readonly=True,
        copy=False,
        check_company=True,
        ondelete='restrict',
        index=True,
    )
    quotation_ids = fields.One2many('sale.order', 'rm_split_bulk_id', string='Quotations')
    quotations_reviewed = fields.Boolean(readonly=True, copy=False)
    backorder_row_ids = fields.Many2many('rm.bulk.order.line', compute='_compute_backorder_rows')
    has_confirmed_quotation = fields.Boolean(compute='_compute_confirmed_quotation')
    sale_state = fields.Selection(related='sale_order_id.state')
    locked = fields.Boolean(compute='_compute_locked')
    source_filename = fields.Char(readonly=True, copy=False)
    line_ids = fields.One2many('rm.bulk.order.line', 'bulk_id', string='Personnel', copy=False)
    currency_id = fields.Many2one('res.currency', compute='_compute_currency')
    has_prepared_racks = fields.Boolean(compute='_compute_totals')
    prepared_amount = fields.Monetary(compute='_compute_totals', string='Prepared Subtotal')
    prepare_cursor = fields.Integer(readonly=True, copy=False)
    prepare_attempted = fields.Integer(string='Rows Processed', readonly=True, copy=False)
    prepare_total = fields.Integer(string='Rows in Preparation', readonly=True, copy=False)
    default_fastening_type = fields.Selection(
        [('pin', 'Safety Pin'), ('velcro', 'Velcro')],
        string='Default Ribbon Fastening',
        required=True,
        default='pin',
    )
    default_ribbon_qty = fields.Integer(default=1, required=True, string='Default Ribbon Quantity')
    default_tunic_qty = fields.Integer(default=0, required=True, string='Default Tunic Medal Quantity')
    default_meskit_qty = fields.Integer(default=0, required=True, string='Default Meskit Medal Quantity')
    prepare_duplicate_cache = fields.Json(copy=False, readonly=True)
    rate_ids = fields.One2many('rm.bulk.order.rate', 'bulk_id')
    ribbon_rate_ids = fields.One2many(
        'rm.bulk.order.rate', 'bulk_id', domain=[('rack_type', '=', 'ribbon'), ('award_id', '!=', False)]
    )
    ribbon_attachment_rate_ids = fields.One2many(
        'rm.bulk.order.rate',
        'bulk_id',
        domain=[('rack_type', '=', 'ribbon'), ('attachment_product_id', '!=', False)],
    )
    tunic_medal_rate_ids = fields.One2many(
        'rm.bulk.order.rate', 'bulk_id', domain=[('rack_type', '=', 'tunic_medal'), ('award_id', '!=', False)]
    )
    tunic_medal_attachment_rate_ids = fields.One2many(
        'rm.bulk.order.rate',
        'bulk_id',
        domain=[('rack_type', '=', 'tunic_medal'), ('attachment_product_id', '!=', False)],
    )
    meskit_medal_rate_ids = fields.One2many(
        'rm.bulk.order.rate',
        'bulk_id',
        domain=[('rack_type', '=', 'meskit_medal'), ('award_id', '!=', False)],
    )
    meskit_medal_attachment_rate_ids = fields.One2many(
        'rm.bulk.order.rate',
        'bulk_id',
        domain=[('rack_type', '=', 'meskit_medal'), ('attachment_product_id', '!=', False)],
    )
    ribbon_rate_mode = fields.Selection(RATE_MODES, default='auto', required=True, string='Ribbon Rate Mode')
    tunic_medal_rate_mode = fields.Selection(
        RATE_MODES, default='auto', required=True, string='Tunic Rate Mode'
    )
    meskit_medal_rate_mode = fields.Selection(
        RATE_MODES, default='auto', required=True, string='Meskit Rate Mode'
    )
    ribbon_average_rate = fields.Float(string='Rate per Point', digits=(16, 6))
    ribbon_average_rate_set = fields.Boolean(string='Award Rate Set')
    ribbon_attachment_average_rate = fields.Float(string='Rate per Attachment Unit', digits=(16, 6))
    ribbon_attachment_average_rate_set = fields.Boolean(string='Attachment Rate Set')
    tunic_medal_average_rate = fields.Float(string='Rate per Point', digits=(16, 6))
    tunic_medal_average_rate_set = fields.Boolean(string='Award Rate Set')
    tunic_medal_attachment_average_rate = fields.Float(string='Rate per Attachment Unit', digits=(16, 6))
    tunic_medal_attachment_average_rate_set = fields.Boolean(string='Attachment Rate Set')
    meskit_medal_average_rate = fields.Float(string='Rate per Point', digits=(16, 6))
    meskit_medal_average_rate_set = fields.Boolean(string='Award Rate Set')
    meskit_medal_attachment_average_rate = fields.Float(string='Rate per Attachment Unit', digits=(16, 6))
    meskit_medal_attachment_average_rate_set = fields.Boolean(string='Attachment Rate Set')
    ribbon_rate_summary = fields.Html(compute='_compute_rate_summaries', sanitize=False)
    tunic_medal_rate_summary = fields.Html(compute='_compute_rate_summaries', sanitize=False)
    meskit_medal_rate_summary = fields.Html(compute='_compute_rate_summaries', sanitize=False)

    acquisition_changes = fields.Html(compute='_compute_acquisition_changes', sanitize=False)
    requested_summary = fields.Char(compute='_compute_requested_summary')

    rate_per_rack = fields.Monetary(string='Special Unit Rate')
    rate_point_count = fields.Integer(
        string='Apply to Point Count', help='Use zero to apply the rate to every prepared rack line.'
    )
    rack_count = fields.Float(compute='_compute_totals', string='Rack Quantity')
    point_total = fields.Float(compute='_compute_totals', string='Total Points')
    extension_total = fields.Float(compute='_compute_totals', string='Total Extensions')
    average_points = fields.Float(compute='_compute_totals', string='Average Points per Rack', digits=(16, 2))
    review_count = fields.Integer(compute='_compute_review_counts', string='Rows to Review')
    pending_count = fields.Integer(compute='_compute_pending_count', string='Pending Preparation')
    point_summary = fields.Html(compute='_compute_totals', string='Point Count Breakdown', sanitize=False)

    _sql_constraints = [
        ('unique_quotation', 'unique(sale_order_id)', 'This sale order already has a bulk order.'),
    ]

    @api.depends('sale_state')
    def _compute_locked(self):
        for bulk in self:
            bulk.locked = bool(bulk.sale_state and bulk.sale_state not in ('draft', 'sent'))

    @api.depends('sale_state', 'quotation_ids.state')
    def _compute_confirmed_quotation(self):
        for bulk in self:
            bulk.has_confirmed_quotation = bulk.sale_state == 'sale' or 'sale' in bulk.quotation_ids.mapped(
                'state'
            )

    @api.depends('quotations_reviewed', 'line_ids.backorder_reason')
    def _compute_backorder_rows(self):
        for bulk in self:
            rows = bulk.line_ids.filtered(lambda row: not row.excluded)
            duplicates = bulk._duplicate_messages(rows)
            visible = []
            for row in rows:
                ready, blocked = row._quotation_items(duplicate_issue='\n'.join(duplicates[row.id]))
                if blocked or (bulk.quotations_reviewed and ready):
                    visible.append(row.id)
            bulk.backorder_row_ids = self.env['rm.bulk.order.line'].browse(visible)

    def _pricing_sets(self):
        staged = self.line_ids.filtered(lambda row: not row.excluded).prepared_rack_ids
        return self._active_rack_lines(), staged.filtered(
            lambda rack: rack.rack_type not in (rack.rm_bulk_line_id.pending_quantity_types or ())
        )

    @api.depends('sale_order_id.currency_id', 'partner_id', 'company_id')
    def _compute_currency(self):
        for bulk in self:
            pricelist = bulk.partner_id.with_company(bulk.company_id).property_product_pricelist
            bulk.currency_id = (
                bulk.sale_order_id.currency_id or pricelist.currency_id or bulk.company_id.currency_id
            )

    def _active_rack_lines(self):
        return self.line_ids.sale_line_ids.filtered(
            lambda line: not line.rm_cancelled and line.state != 'cancel'
        )

    @api.depends(
        'line_ids.status',
        'line_ids.extensions_per_rack',
        'line_ids.sale_line_ids.product_id',
        'line_ids.sale_line_ids.product_uom_qty',
        'line_ids.sale_line_ids.rm_snapshot',
        'line_ids.sale_line_ids.price_subtotal',
        'line_ids.excluded',
        'line_ids.prepared_rack_ids.product_id',
        'line_ids.prepared_rack_ids.product_uom_qty',
        'line_ids.prepared_rack_ids.price_subtotal',
        'line_ids.pending_quantity_types',
        'sale_order_id',
    )
    def _compute_totals(self):
        for bulk in self:
            groups = defaultdict(Counter)
            lines = []
            for records in bulk._pricing_sets():
                awards = records._bulk_award_index()
                for line in records:
                    groups[line.rack_type][len(awards.get(line._bulk_design_key(), ()))] += (
                        line.product_uom_qty
                    )
                lines.extend(records)
            bulk.has_prepared_racks = bool(lines)
            bulk.prepared_amount = sum(line.price_subtotal for line in lines)
            bulk.rack_count = sum(line.product_uom_qty for line in lines)
            bulk.point_total = sum(size * qty for sizes in groups.values() for size, qty in sizes.items())
            bulk.extension_total = sum(
                line.product_uom_qty * line.rm_bulk_line_id.extensions_per_rack
                for line in lines
                if line.rack_type == 'ribbon'
            )
            bulk.average_points = bulk.point_total / bulk.rack_count if bulk.rack_count else 0
            tables = []
            for kind, label in RACK_TYPES:
                sizes = groups[kind]
                rows = Markup('').join(
                    Markup('<tr><td>%s</td><td>%s</td><td>%s</td></tr>')
                    % (size, '%g' % qty, '%g' % (size * qty))
                    for size, qty in sorted(sizes.items())
                )
                tables.append(
                    Markup(
                        '<div class="col"><h5>%s</h5><table class="table table-sm"><thead>'
                        '<tr><th>%s</th><th>%s</th><th>%s</th></tr></thead><tbody>%s</tbody>'
                        '<tfoot><tr><th>%s</th><th>%s</th><th>%s</th></tr></tfoot></table></div>'
                    )
                    % (
                        _(label),
                        _('Size'),
                        _('Quantity'),
                        _('Total Points'),
                        rows,
                        _('Total'),
                        '%g' % sum(sizes.values()),
                        '%g' % sum(size * qty for size, qty in sizes.items()),
                    )
                )
            bulk.point_summary = Markup('<div class="row row-cols-1 row-cols-lg-3 g-3">%s</div>') % Markup(
                ''
            ).join(tables)

    ribbon_attachment_summary = fields.Html(compute='_compute_rate_summaries', sanitize=False)

    @api.depends(
        'rate_ids.points',
        'rate_ids.amount',
        'ribbon_rate_mode',
        'tunic_medal_rate_mode',
        'meskit_medal_rate_mode',
        'currency_id',
    )
    def _compute_rate_summaries(self):
        for bulk in self:
            for kind, _label in RACK_TYPES:
                entries = bulk[kind + '_attachment_rate_ids']
                attachment_amount = sum(entries.mapped('amount'))
                rows = []
                if kind == 'ribbon':
                    for entry in entries.filtered('points').sorted(
                        lambda rate: rate.attachment_product_id.display_name
                    ):
                        rows.append(
                            Markup('<tr><td>%s</td><td>%g</td><td>%s</td><td>%s</td></tr>')
                            % (
                                entry.attachment_product_id.display_name,
                                entry.points,
                                format_amount(self.env, entry.rate, bulk.currency_id),
                                format_amount(self.env, entry.amount, bulk.currency_id),
                            )
                        )
                table = Markup('')
                if rows:
                    table = Markup(
                        '<h6>%s</h6><table class="table table-sm"><thead><tr><th>%s</th><th>%s</th>'
                        '<th>%s</th><th>%s</th></tr></thead><tbody>%s</tbody></table>'
                    ) % (
                        _('Required Attachments'),
                        _('Product'),
                        _('Quantity'),
                        _('Rate'),
                        _('Amount'),
                        Markup('').join(rows),
                    )
                if kind == 'ribbon':
                    bulk.ribbon_attachment_summary = table or False
                rates = bulk.rate_ids.filtered(lambda rate: rate.rack_type == kind and rate.award_id)
                points, amount = sum(rates.mapped('points')), sum(rates.mapped('amount'))
                footer = _(
                    'Total points %(points)g · Award amount %(awards)s · Attachment amount %(attachments)s · Total amount %(total)s',
                    points=points,
                    awards=format_amount(self.env, amount, bulk.currency_id),
                    attachments=format_amount(self.env, attachment_amount, bulk.currency_id),
                    total=format_amount(self.env, amount + attachment_amount, bulk.currency_id),
                )
                if bulk[kind + '_rate_mode'] != 'average':
                    footer += ' · ' + _(
                        'Average rate per point %s',
                        format_amount(self.env, amount / points if points else 0, bulk.currency_id),
                    )
                bulk[kind + '_rate_summary'] = Markup('<strong>%s</strong>') % footer

    @api.constrains(
        'default_ribbon_qty',
        'default_tunic_qty',
        'default_meskit_qty',
        'ribbon_average_rate',
        'tunic_medal_average_rate',
        'meskit_medal_average_rate',
    )
    def _check_rate_inputs(self):
        for bulk in self:
            if any(quantity < 0 for quantity in bulk._default_quantities().values()):
                raise ValidationError(_('Default quantities must be nonnegative.'))
            if any(
                not isfinite(bulk[kind + '_average_rate']) or bulk[kind + '_average_rate'] < 0
                for kind, _label in RACK_TYPES
            ):
                raise ValidationError(_('Average rates must be finite and nonnegative.'))

    def _sync_award_rates(self, awards, attachments):
        self.ensure_one()
        existing = {rate._rate_key() for rate in self.rate_ids}
        required = {(kind, 'award', award_id) for (kind, _product), ids in awards.items() for award_id in ids}
        required.update(
            (kind, 'attachment', product.id) for kind, products in attachments.items() for product in products
        )
        missing = required - existing
        if missing:
            self.env['rm.bulk.order.rate']._create_award_rates(
                [
                    {
                        'bulk_id': self.id,
                        'rack_type': kind,
                        'award_id' if source == 'award' else 'attachment_product_id': record_id,
                    }
                    for kind, source, record_id in sorted(missing)
                ]
            )

    def _store_missing_plans(self, missing, awards):
        people = missing.person_id.with_company(self.company_id)
        people.flush_recordset(
            ['force_id', 'service_confirmation_date', 'retirement_date', 'is_person']
        )
        ledger = people._rm_acquisitions_by_person()
        groups = defaultdict(list)
        for line in missing:
            design = line._bulk_design_key()
            ids = awards.get(design, ())
            # Resolve each person's overrides before grouping identical JSON writes.
            items = _rack_attachment_plan(line, ids, ledger=ledger)
            groups[design, tuple(ids), tuple(map(tuple, items))].append(line.id)
        for (design, ids, items), rack_ids in groups.items():
            plan = {'design': list(design), 'awards': list(ids), 'items': list(map(list, items))}
            missing.browse(rack_ids)._store({'rm_bulk_attachment_plan': plan})

    def _apply_point_rates(self, strict=True, lines=None):
        self.ensure_one()
        if lines is None:
            sold, staged = self._pricing_sets()
            self._apply_point_rates(
                strict=strict,
                lines=sold.filtered(
                    lambda line: line.state in ('draft', 'sent') and not line.order_id.locked
                ),
            )
            self._apply_point_rates(strict=strict, lines=staged)
            return
        if not lines:
            return
        awards = _eligible_index(self.env, lines._bulk_award_index(), strict)
        attachments = defaultdict(Counter)
        staged = lines._name == 'rm.bulk.order.rack'
        if staged:
            missing = lines.filtered(lambda r: not r.rm_bulk_attachment_plan)
            if missing:
                self._store_missing_plans(missing, awards)

        # Reuse only the current order's validated snapshots within this call.
        # Live quotations may have customer deposits and per-line overrides.
        keys = {}
        products = {}
        for line in lines:
            design = line._bulk_design_key()
            award_ids = awards.get(design, ())
            if staged:
                plan = line.rm_bulk_attachment_plan
                if (isinstance(plan, dict) and plan.get('design') == list(design)
                        and plan.get('awards') == list(award_ids)):
                    key = (design, line.product_uom_qty, tuple(map(tuple, plan['items'])))
                    keys[line.id] = key
                    if key not in products:
                        products[key] = _rack_attachments(line, award_ids, {})
                    attachments[line.rack_type].update(products[key])
                    continue
            deposits = line._rm_deposit_quantities() if not staged else {}
            attachments[line.rack_type].update(_rack_attachments(line, award_ids, deposits))
        self._sync_award_rates(awards, attachments)
        rates = {rate._rate_key(): rate for rate in self.rate_ids}
        staged_prices = defaultdict(list)
        prices = {}
        for line in lines:
            mode = self[line.rack_type + '_rate_mode']
            if staged:
                key = keys.get(line.id)
                if mode == 'auto':
                    price = line.auto_price_unit
                elif key in prices:
                    price = prices[key]
                else:
                    price = line._bulk_point_price(awards.get(line._bulk_design_key(), ()), rates, strict)
                    if key is not None:
                        prices[key] = price
                ready = price is not None
                if line.price_ready != ready or line.price_unit != (price or 0):
                    staged_prices[price or 0, ready].append(line.id)
            elif mode != 'auto':
                price = line._bulk_point_price(awards.get(line._bulk_design_key(), ()), rates, strict)
                if price is not None:
                    line.price_unit = price
        # Only prepared racks share writes. Sale lines retain their workflow hooks.
        for (price, ready), ids in staged_prices.items():
            lines.browse(ids)._store({'price_unit': price, 'price_ready': ready})

    def action_apply_point_rates(self):
        self._lock_draft()
        self._apply_point_rates()
        return self._open()

    @api.depends('line_ids.excluded', 'line_ids.requested_qty', 'line_ids.tunic_qty', 'line_ids.meskit_qty')
    def _compute_requested_summary(self):
        for bulk in self:
            rows = bulk.line_ids.filtered(lambda row: not row.excluded)
            bulk.requested_summary = ' · '.join(
                '%s %g' % (_(label), sum(rows.mapped(QUANTITY_FIELDS[kind]))) for kind, label in RACK_TYPES
            )

    def _acquisition_changes(self, lines, index=None):
        before = index if index is not None else lines._bulk_award_index()
        changes = []
        for line in lines:
            kind = line.rack_type
            person = line.person_id.with_company(line.company_id)
            if kind == 'ribbon':
                current = [award.id for row in person._get_rack_rows() for award in row]
            else:
                current = person._get_medal_rack_awards('l' if kind == 'tunic_medal' else 's').ids
            previous = before.get(line._bulk_design_key(), ())
            if Counter(previous) == Counter(current):
                continue
            Award = self.env['rm.prb']
            removed = Counter(previous) - Counter(current)
            added = Counter(current) - Counter(previous)

            def describe(counts):
                return ', '.join(
                    '%s × %s' % (qty, Award.browse(award_id).display_name)
                    for award_id, qty in sorted(counts.items())
                ) or _('None')

            changes.append(
                Markup('<li><strong>%s</strong> · %s · %s<br/>%s %s<br/>%s %s</li>')
                % (
                    line.rm_bulk_line_id.serial,
                    person.display_name,
                    _(dict(RACK_TYPES)[kind]),
                    _('Added'),
                    describe(added),
                    _('Removed'),
                    describe(removed),
                )
            )
        if not changes:
            return Markup('<p>%s</p>') % _('Award compositions match the prepared racks.')
        return Markup('<ul>%s</ul>') % Markup('').join(changes)

    def _compute_acquisition_changes(self):
        for bulk in self:
            sold, staged = bulk._pricing_sets()
            draft = sold.filtered(lambda line: line.state in ('draft', 'sent') and not line.order_id.locked)
            bulk.acquisition_changes = bulk._acquisition_changes(
                list(draft) + list(staged), index={**draft._bulk_award_index(), **staged._bulk_award_index()}
            )

    def action_preview_acquisitions(self):
        self._lock_draft()
        return {
            'type': 'ir.actions.act_window',
            'name': _('Refresh from Acquisitions'),
            'res_model': self._name,
            'res_id': self.id,
            'views': [(self.env.ref('ribbon_medal.view_rm_bulk_refresh_preview').id, 'form')],
            'target': 'new',
        }

    def action_refresh_acquisitions(self):
        self._lock_draft()
        self._refresh_acquisitions(self.line_ids)
        return self._open()

    def _refresh_acquisitions(self, rows):
        sold, staged = self._pricing_sets()
        draft = sold.filtered(lambda line: line.state in ('draft', 'sent') and not line.order_id.locked)
        for records in (draft, staged):
            for line in records.filtered(lambda item: item.rm_bulk_line_id in rows):
                row = line.rm_bulk_line_id
                issues = dict(row.rack_issues or {})
                try:
                    with self.env.cr.savepoint():
                        row._prepare_rack_sale_line(line.rack_type, line.product_uom_qty, existing=line)
                except (UserError, ValidationError, IntegrityError) as error:
                    issues[line.rack_type] = row._issue_message(error)
                else:
                    issues.pop(line.rack_type, None)
                row._processing_write({'rack_issues': issues})
        self._apply_point_rates(strict=False)

    @api.constrains('sale_order_id', 'company_id')
    def _check_quotation(self):
        for bulk in self.filtered('sale_order_id'):
            if bulk.sale_order_id.company_id != bulk.company_id:
                raise ValidationError(_('The bulk order and quotation must use the same company.'))

    @api.model_create_multi
    def create(self, vals_list):
        for vals in vals_list:
            if vals.get('source_filename') or _PREPARE_FIELDS & vals.keys():
                raise AccessError(_('Import source fields are managed by the upload wizard.'))
            order = self.env['sale.order'].browse(vals.get('sale_order_id')).exists()
            if order:
                order.check_access('write')
                if order.state not in ('draft', 'sent'):
                    raise UserError(_('Start a bulk order from a quotation.'))
        return super().create(vals_list)

    def write(self, vals):
        if (
            {'sale_order_id', 'source_filename', 'quotations_reviewed', 'quotation_ids'} | _PREPARE_FIELDS
        ) & vals.keys():
            raise AccessError(_('The quotation and source are managed by bulk order actions.'))
        if self.filtered('locked'):
            raise UserError(_('The bulk order is locked with its sale order.'))
        if 'company_id' in vals and self.filtered(lambda bulk: bulk.sale_order_id or bulk.line_ids):
            raise UserError(_('Choose the company before adding personnel or a quotation.'))
        for bulk in self.sorted('id'):
            bulk._lock_draft()
        defaults = {
            'default_ribbon_qty': 'requested_qty',
            'default_tunic_qty': 'tunic_qty',
            'default_meskit_qty': 'meskit_qty',
        }
        quantity_updates = (
            {
                bulk: {
                    field: vals[key]
                    for key, field in defaults.items()
                    if key in vals and vals[key] != bulk[key]
                }
                for bulk in self
            }
            if defaults.keys() & vals.keys()
            else {}
        )
        vals = dict(vals)
        for kind, _label in RACK_TYPES:
            for suffix in ('_average_rate', '_attachment_average_rate'):
                field = kind + suffix
                if field in vals:
                    if not isfinite(vals[field]) or vals[field] < 0:
                        raise ValidationError(_('Average rates must be finite and nonnegative.'))
                    vals.setdefault(field + '_set', True)
        result = super().write(vals)
        for bulk, quantities in quantity_updates.items():
            if quantities:
                if not bulk.quotation_ids:
                    bulk.line_ids.write(quantities)
                else:
                    for field, value in quantities.items():
                        kind = next(kind for kind, target in QUANTITY_FIELDS.items() if target == field)
                        bulk.line_ids.filtered(
                            lambda row: kind not in row.sale_line_ids.mapped('rack_type')
                        ).write({field: value})
                if not bulk.prepare_cursor:
                    pending = bulk.line_ids.filtered(
                        lambda row: not row.excluded and row.pending_quantity_types
                    )
                    rack_cache = {}
                    duplicates = (
                        bulk._duplicate_messages(bulk.line_ids.filtered(lambda row: not row.excluded))
                        if pending
                        else {}
                    )
                    completed = bulk._update_staged_quantities(pending, duplicates)
                    for row in pending:
                        if row.id in completed:
                            continue
                        bulk._prepare_batch_row(row, duplicates, None, None, None, None, rack_cache)
                    changed = pending.prepared_rack_ids
                    if bulk.sale_order_id:
                        changed = pending.sale_line_ids.filtered(lambda line: not line.rm_cancelled)
                    bulk._apply_point_rates(strict=False, lines=changed)
        if any(key.endswith(('_rate_mode', '_average_rate', '_average_rate_set')) for key in vals):
            for bulk in self:
                for line in bulk._active_rack_lines().filtered(
                    lambda line: line.state in ('draft', 'sent') and not line.order_id.locked
                ):
                    mode_field = line.rack_type + '_rate_mode'
                    if vals.get(mode_field) == 'auto':
                        line.price_unit = (
                            line._rm_price_values(
                                line.person_id,
                                line.rack_type,
                                line.product_uom_qty,
                                line._rm_deposit_quantities(),
                                line.company_id,
                                line.currency_id,
                                fields.Date.to_date(line.order_id.date_order),
                                line.rm_backing_id | line.rm_pin_id,
                            )
                            + line._rm_fastening_charge()
                        )
                bulk._apply_point_rates(strict=False)
        return result

    def unlink(self):
        if self.filtered(lambda bulk: bulk.locked or bulk.quotation_ids or bulk.line_ids.sale_line_ids):
            raise UserError(_('Remove prepared quotation lines before deleting a bulk order.'))
        return super().unlink()

    def _lock_draft(self):
        self.ensure_one()
        self.check_access('write')
        self.flush_recordset(['sale_order_id'])
        self.env.cr.execute('SELECT id FROM rm_bulk_order WHERE id = %s FOR UPDATE', [self.id])
        self.invalidate_recordset(
            ['sale_order_id', 'quotation_ids', 'line_ids', 'source_filename', *_PREPARE_FIELDS]
        )
        if self.sale_order_id:
            self.sale_order_id.check_access('write')
            self.sale_order_id.flush_recordset(['state'])
            self.env.cr.execute('SELECT id FROM sale_order WHERE id = %s FOR UPDATE', [self.sale_order_id.id])
            self.sale_order_id.invalidate_recordset(['state'])
            if self.sale_order_id.state not in ('draft', 'sent'):
                raise UserError(_('Open a quotation to prepare bulk rack lines.'))

    def _open(self):
        self.ensure_one()
        return {
            'type': 'ir.actions.act_window',
            'res_model': self._name,
            'res_id': self.id,
            'views': [(self.env.ref('ribbon_medal.view_rm_bulk_order_form').id, 'form')],
            'target': 'current',
        }

    def action_open_quotation(self):
        self.ensure_one()
        self.check_access('read')
        order = self.sale_order_id
        order.check_access('read')
        if (
            order.state in ('draft', 'sent')
            and any(self[kind + '_rate_mode'] != 'auto' for kind, _label in RACK_TYPES)
            and self.has_access('write')
            and order.has_access('write')
            and self._active_rack_lines().has_access('write')
        ):
            self._lock_draft()
            self._apply_point_rates(strict=False)
        return {
            'type': 'ir.actions.act_window',
            'res_model': 'sale.order',
            'res_id': order.id,
            'views': [(False, 'form')],
            'target': 'current',
        }

    def action_upload_people(self):
        self._lock_draft()
        if self.source_filename:
            raise UserError(_('This bulk order already has an imported file. Correct its rows in the list.'))
        return {
            'type': 'ir.actions.act_window',
            'name': _('Upload Personnel List'),
            'res_model': 'rm.bulk.order.import',
            'views': [(False, 'form')],
            'target': 'new',
            'context': {'default_bulk_id': self.id},
        }

    def action_create_quotation(self):
        self.ensure_one()
        if self.sale_order_id:
            return self.action_open_quotation()
        self._lock_draft()
        staged = self._pricing_sets()[1]
        self._apply_point_rates(
            strict=False, lines=staged.filtered(lambda rack: not rack.rm_bulk_attachment_plan)
        )
        wizard = self.env['rm.bulk.quote.preview'].create({'bulk_id': self.id})
        return {
            'type': 'ir.actions.act_window',
            'name': _('Create Quotations'),
            'res_model': wizard._name,
            'res_id': wizard.id,
            'view_mode': 'form',
            'target': 'new',
        }

    def _quotation_items(self):
        self.ensure_one()
        ready = self.env['rm.bulk.order.rack']
        blocked = Counter()
        rows = self.line_ids.filtered(lambda row: not row.excluded)
        duplicates = self._duplicate_messages(rows)
        for row in rows:
            racks, issues = row._quotation_items(duplicate_issue='\n'.join(duplicates[row.id]))
            ready |= racks
            blocked.update(issues.keys())
        return ready, blocked

    def _create_ready_quotations(self):
        self._lock_draft()
        if self.sale_order_id or self.prepare_cursor:
            raise UserError(_('Finish rack preparation before creating quotations.'))
        staged = self._pricing_sets()[1]
        self._apply_point_rates(
            strict=False, lines=staged.filtered(lambda rack: not rack.rm_bulk_attachment_plan)
        )
        racks, _blocked = self._quotation_items()
        if not racks:
            raise UserError(_('There are no ready rack lines to quote.'))
        _eligible_index(self.env, racks._bulk_award_index(), strict=True)
        Sale = self.env['sale.order'].with_company(self.company_id)
        SaleLine = self.env['sale.order.line'].with_company(self.company_id)
        grouped = racks.grouped('rack_type')
        for kind, label in RACK_TYPES:
            items = grouped.get(kind)
            if not items:
                continue
            order = self.quotation_ids.filtered(
                lambda quote: (
                    quote.rm_bulk_rack_type == kind
                    and quote.state in ('draft', 'sent')
                    and not quote.locked
                    and quote.partner_id == self.partner_id
                    and quote.currency_id == self.currency_id
                )
            ).sorted('id', reverse=True)[:1]
            if not order:
                order = Sale._create_split_bulk_quote(
                    {
                        'partner_id': self.partner_id.id,
                        'company_id': self.company_id.id,
                        'origin': self.name,
                        'client_order_ref': _(label),
                        'rm_split_bulk_id': self.id,
                        'rm_bulk_rack_type': kind,
                    }
                )
            order.check_access('write')
            if order.currency_id != self.currency_id:
                raise UserError(_('The quotation currency must match the prepared rack currency.'))
            SaleLine.create(
                [
                    {
                        'order_id': order.id,
                        'product_id': rack.product_id.id,
                        'person_id': rack.person_id.id,
                        'rack_type': kind,
                        'product_uom_qty': rack.product_uom_qty,
                        'price_unit': rack.price_unit,
                        'rm_bulk_line_id': rack.rm_bulk_line_id.id,
                        'name': rack.name,
                        'rm_bulk_attachment_plan': rack.rm_bulk_attachment_plan,
                    }
                    for rack in items
                ]
            )
            items._discard()
        # Ensure concurrent actions on the same bulk order retry against the committed lines.
        super(RibbonBulkOrder, self).write({'quotations_reviewed': True})
        return self._open()

    def _default_quantities(self):
        self.ensure_one()
        return {
            'requested_qty': self.default_ribbon_qty,
            'tunic_qty': self.default_tunic_qty,
            'meskit_qty': self.default_meskit_qty,
        }

    def _import_rows(self, rows, filename):
        self._lock_draft()
        if self.source_filename:
            raise UserError(_('This bulk order already has an imported file. Correct its rows in the list.'))
        line_values = []
        for row in rows:
            vals = dict(row, bulk_id=self.id)
            if 'ribbon_qty' in vals:
                vals['requested_qty'] = vals.pop('ribbon_qty')
            line_values.append(vals)
        self.env['rm.bulk.order.line'].create(line_values)
        super(RibbonBulkOrder, self).write({'source_filename': filename})

    @api.depends('line_ids.needs_review')
    def _compute_review_counts(self):
        # Match the review action's domain, including its access rules.
        ids = [order.id for order in self if order.id]
        counts = {}
        if ids:
            counts = dict(
                self.env['rm.bulk.order.line']._read_group(
                    [('bulk_id', 'in', ids), ('needs_review', '=', True)],
                    ['bulk_id'],
                    ['__count'],
                )
            )
        for order in self:
            if order.id:
                order.review_count = counts.get(order, 0)
            else:
                order.review_count = sum(row.needs_review for row in order.line_ids)

    @api.depends('line_ids.status')
    def _compute_pending_count(self):
        for order in self:
            order.pending_count = sum(row.status == 'pending' for row in order.line_ids)

    def action_show_review(self):
        self.ensure_one()
        self.check_access('read')
        return {
            'type': 'ir.actions.act_window',
            'name': _('Rows to Review'),
            'res_model': 'rm.bulk.order.line',
            'target': 'current',
            'views': [
                (self.env.ref('ribbon_medal.view_rm_review_list').id, 'list'),
                (self.env.ref('ribbon_medal.view_rm_bulk_order_line_form').id, 'form'),
            ],
            'domain': [('bulk_id', '=', self.id), ('needs_review', '=', True)],
            'context': {'create': False, 'delete': False},
        }

    def action_prepare_lines(self):
        self._lock_draft()
        self._prepare_lines()
        action = self._open()
        if self.prepare_cursor:
            return {
                'type': 'ir.actions.client',
                'tag': 'ribbon_medal.bulk_prepare',
                'name': _('Prepare Rack Lines'),
                'params': {'bulk_id': self.id, 'return_action': action, **self._preparation_progress()},
            }
        return action

    def action_prepare_next_batch(self, cursor):
        self._lock_draft()
        if self.prepare_cursor and cursor == self.prepare_cursor:
            self._prepare_lines()
        return self._preparation_progress()

    def _preparation_progress(self):
        return {
            'cursor': self.prepare_cursor,
            'attempted': self.prepare_attempted,
            'total': self.prepare_total,
        }

    def _personnel_match_index(self, candidates, include_ignored=False):
        contacts = self.env['res.partner'].with_company(self.company_id).with_context(active_test=False)
        by_id, by_mobile = defaultdict(set), defaultdict(set)
        bp_keys, mobile_keys = set(), set()
        for row in candidates:
            bp, mobile = (
                (row.corrected_bp or row.source_bp, row.corrected_mobile or row.source_mobile)
                if include_ignored
                else row._match_inputs()
            )
            bp_key, mobile_key = _identifier(bp), _mobile_key(mobile)
            if bp_key:
                bp_keys.add(bp_key)
            if mobile_key:
                mobile_keys.add(mobile_key)
        if bp_keys or mobile_keys:
            people = contacts.search_fetch(
                [
                    ('is_company', '=', False),
                    ('type', '=', 'contact'),
                    ('company_id', 'in', (False, self.company_id.id)),
                    '|',
                    ('rm_bulk_bp_key', 'in', sorted(bp_keys)),
                    ('rm_bulk_mobile_key', 'in', sorted(mobile_keys)),
                ],
                [
                    'rm_bulk_bp_key',
                    'rm_bulk_mobile_key',
                    'id_number',
                    'mobile',
                    'force_id',
                    'active',
                    'is_person',
                    'company_id',
                    'is_company',
                    'rank_id',
                    'name_eng',
                    'name_bng',
                    'rm_joining_date',
                    'service_confirmation_date',
                ],
            )
            for person in people:
                if person.rm_bulk_bp_key in bp_keys:
                    by_id[person.rm_bulk_bp_key].add(person.id)
                if person.rm_bulk_mobile_key in mobile_keys:
                    by_mobile[person.rm_bulk_mobile_key].add(person.id)
        ranks = self.env['rm.ranks'].search([])
        return contacts, ranks, by_id, by_mobile

    def _linked_people(self, candidates, by_id, by_mobile):
        """Only fetch ownership for possible matches, including manual selections."""
        self.ensure_one()
        ids = set(candidates.person_id.ids) | set(candidates.selected_person_id.ids)
        for matches in (by_id, by_mobile):
            for group in matches.values():
                ids.update(group)
        if not ids:
            return {}
        linked = self.env['rm.bulk.order.line'].search_fetch(
            [('bulk_id', '=', self.id), ('person_id', 'in', sorted(ids))],
            ['person_id'],
        )
        return {row.person_id.id: row.id for row in linked}

    def _next_preparation_window(self, cursor, limit):
        """Fetch up to one batch plus a lookahead, skipping already prepared rows."""
        lines = self.env['rm.bulk.order.line']
        window = []
        while len(window) <= limit:
            size = limit + 1 - len(window)
            page = lines.search(
                [
                    ('bulk_id', '=', self.id),
                    ('excluded', '=', False),
                    ('id', '>', cursor),
                ],
                order='id',
                limit=limit + 1,
            )
            window.extend(_preparation_window(page, cursor, size - 1))
            if len(page) < limit + 1:
                break
            cursor = page[-1].id
        return window

    def _prepare_lines(self):
        self.ensure_one()
        cursor = self.prepare_cursor
        cached = self.prepare_duplicate_cache if cursor else False
        if cached:
            window = self._next_preparation_window(cursor, _PREPARE_BATCH_SIZE)
        else:
            # Only the initial scan needs the complete duplicate index and total.
            included = self.line_ids.filtered(lambda line: not line.excluded)
            window = _preparation_window(included, cursor, _PREPARE_BATCH_SIZE)
        batch = self.env['rm.bulk.order.line'].browse(window[:_PREPARE_BATCH_SIZE])
        if not batch:
            if self.prepare_cursor:
                super(RibbonBulkOrder, self).write(
                    {
                        'prepare_cursor': 0,
                        'prepare_total': self.prepare_attempted,
                        'prepare_duplicate_cache': False,
                    }
                )
            else:
                self._apply_point_rates(strict=False)
            return

        candidates = batch.filtered(lambda line: not line.pending_quantity_types)
        if not cached:
            cached = _pack_duplicate_messages(self._duplicate_messages(included))
        duplicates = _batch_messages(cached, batch.ids)
        contacts, ranks, by_id, by_mobile = self._personnel_match_index(candidates)
        # Batch lookup under the order lock. The SQL uniqueness constraint remains authoritative.
        owners = self._linked_people(candidates, by_id, by_mobile)
        rank_cache = {}
        deadline = monotonic() + _PREPARE_BATCH_SECONDS
        done = 0
        touched_ids = set()
        rack_cache = {}
        # Only prefetch contacts already identified by this batch. New/changed
        # eligibility is checked again after matching, inside the row savepoint.
        ids = set(batch.person_id.ids) | set(batch.selected_person_id.ids)
        for index in (by_id, by_mobile):
            for matches in index.values():
                if len(matches) == 1:
                    ids.update(matches)
        if len(ids) > 1:
            people = self.env['res.partner'].with_company(self.company_id).browse(sorted(ids))
            try:
                with self.env.cr.savepoint():
                    rack_cache['ledger'] = people._rm_batch_ledger()
            except (UserError, IntegrityError):
                # Preserve per-row error reporting if a batch read fails.
                rack_cache.clear()
        rack_model = 'sale.order.line' if self.sale_order_id else 'rm.bulk.order.rack'
        for line in batch:
            self._prepare_batch_row(
                line,
                duplicates,
                contacts,
                ranks,
                by_id,
                by_mobile,
                rack_cache,
                owners=owners,
                rank_cache=rank_cache,
            )
            touched_ids.update(line._rack_lines().ids)
            done += 1
            if monotonic() >= deadline:
                break

        lines = self.env[rack_model].browse(sorted(touched_ids))
        if self.sale_order_id:
            lines = lines.filtered(lambda line: not line.rm_cancelled and line.state != 'cancel')
        self._apply_point_rates(strict=False, lines=lines)
        attempted = self.prepare_attempted if self.prepare_cursor else 0
        super(RibbonBulkOrder, self).write(
            {
                'prepare_cursor': batch[done - 1].id if done < len(window) else 0,
                'prepare_attempted': attempted + done,
                'prepare_total': (
                    max(self.prepare_total, attempted + len(window))
                    if cursor and done < len(window)
                    else attempted + len(window)
                ),
                'prepare_duplicate_cache': cached if done < len(window) else False,
            }
        )

    def _update_staged_quantities(self, pending, duplicates):
        """Group simple header edits. Keep exceptions on the row recovery path."""
        if not pending or self.sale_order_id:
            return set()
        groups = defaultdict(list)
        for row in pending:
            kinds = row.pending_quantity_types
            if (len(kinds) != 1 or duplicates[row.id] or not row.person_id or row.sale_line_ids
                    or row.issue or row.rack_issues or row.quantity_issue or row.excluded):
                continue
            kind = kinds[0]
            quantity = row[QUANTITY_FIELDS[kind]]
            if not isfinite(quantity) or quantity <= 0 or quantity != int(quantity):
                continue
            racks = row.prepared_rack_ids.filtered(lambda rack: rack.rack_type == kind)
            if len(racks) == 1:
                groups[kind, quantity].append((row.id, racks.id))
        completed = set()
        for (_kind, quantity), pairs in groups.items():
            row_ids, rack_ids = zip(*pairs)
            try:
                with self.env.cr.savepoint():
                    self.env['rm.bulk.order.rack'].browse(rack_ids)._store({'product_uom_qty': quantity})
                    pending.browse(row_ids)._processing_write(
                        {'pending_quantity_types': False, 'quantity_issue': False, 'rack_issues': {}}
                    )
            except (UserError, ValidationError, IntegrityError):
                # The entire group rolled back. Retry each member in _prepare_batch_row.
                continue
            completed.update(row_ids)
        return completed

    def _prepare_batch_row(
        self, line, duplicates, contacts, ranks, by_id, by_mobile, rack_cache, owners=None, rank_cache=None
    ):
        if duplicates[line.id]:
            line._processing_write({'issue': '\n'.join(duplicates[line.id])})
            return
        if line.pending_quantity_types:
            kinds = [None] if self.sale_order_id else list(line.pending_quantity_types)
            for kind in kinds:
                try:
                    with self.env.cr.savepoint():
                        line._apply_requested_quantity_changes(kind=kind, rack_cache=rack_cache)
                except (UserError, ValidationError, IntegrityError) as error:
                    rack_cache.clear()
                    if kind:
                        issues = dict(line.rack_issues or {})
                        issues[kind] = line._issue_message(error)
                        line._processing_write({'rack_issues': issues})
                    else:
                        line._processing_write({'quantity_issue': line._issue_message(error)})
            return
        person = (
            line.person_id
            if line.sale_line_ids or line.prepared_rack_ids
            else line._link_person_from_source(
                contacts, ranks, by_id, by_mobile, owners=owners, rank_cache=rank_cache
            )
        )
        if not person:
            return
        if owners is not None:
            owners[person.id] = line.id
        if line.issue:
            line._processing_write({'issue': False})
        if person.id_number:
            by_id[_identifier(person.id_number)].add(person.id)
        if person.mobile:
            by_mobile[_mobile_key(person.mobile)].add(person.id)
        if self.sale_order_id:
            try:
                with self.env.cr.savepoint():
                    line._prepare_requested_racks(rack_cache=rack_cache)
            except (UserError, ValidationError, IntegrityError) as error:
                rack_cache.clear()
                line._processing_write({'issue': line._issue_message(error)})
        else:
            prepared = set(
                line.prepared_rack_ids.mapped('rack_type') + line.sale_line_ids.mapped('rack_type')
            )
            issues = {kind: msg for kind, msg in (line.rack_issues or {}).items() if kind in prepared}
            for kind, field in QUANTITY_FIELDS.items():
                quantity = line[field]
                if not quantity or kind in prepared:
                    continue
                try:
                    with self.env.cr.savepoint():
                        if not isfinite(quantity) or quantity < 0 or quantity != int(quantity):
                            raise UserError(_('Enter a positive whole quantity.'))
                        if line.extensions_per_rack < 0:
                            raise UserError(_('Enter a nonnegative number of extensions per rack.'))
                        line._prepare_rack_sale_line(kind, quantity, rack_cache=rack_cache)
                except (UserError, ValidationError, IntegrityError) as error:
                    rack_cache.clear()
                    issues[kind] = line._issue_message(error)
            line._processing_write({'rack_issues': issues})

    def _duplicate_messages(self, rows):
        messages = defaultdict(list)
        by_bp = defaultdict(list)
        for row in rows:
            bp = _identifier(row._match_inputs()[0])
            if bp:
                by_bp[bp].append(row)
        for duplicates in by_bp.values():
            if len(duplicates) < 2:
                continue

            def priority(row):
                serial = row.serial or ''
                return (
                    not bool(row.sale_line_ids),
                    not serial.isdecimal(),
                    int(serial) if serial.isdecimal() else row.id,
                    row.id,
                )

            winner = min(duplicates, key=priority)
            serials = ', '.join(row.serial for row in sorted(duplicates, key=priority))
            message = _(
                'Duplicate BP number found in serials %(serials)s. Serial %(winner)s was selected.',
                serials=serials,
                winner=winner.serial,
            )
            for row in duplicates:
                if row != winner:
                    messages[row.id].append(message)
        groups = defaultdict(list)
        for row in rows:
            if messages[row.id]:
                continue
            _bp, mobile = row._match_inputs()
            for label, value in (
                (_('mobile number'), _mobile_key(mobile)),
                (_('serial'), row.serial),
                (_('personnel selection'), row.selected_person_id.id if row.match_basis == 'both' else False),
            ):
                if value:
                    groups[label, value].append(row)
        for (label, _value), duplicates in groups.items():
            if len(duplicates) > 1:
                serials = ', '.join(row.serial for row in duplicates)
                message = _('Duplicate %(field)s found in serials %(serials)s.', field=label, serials=serials)
                for row in duplicates:
                    messages[row.id].append(message)
        return messages

    def _invalidate_duplicate_cache(self):
        orders = self.filtered('prepare_duplicate_cache')
        if orders:
            super(RibbonBulkOrder, orders).write({'prepare_duplicate_cache': False})

    def action_apply_rate(self):
        self._lock_draft()
        if not isfinite(self.rate_per_rack) or self.rate_per_rack <= 0 or self.rate_point_count < 0:
            raise UserError(_('Enter a positive rate and a nonnegative point count.'))
        lines = self.line_ids.filtered(
            lambda line: (
                line.status == 'ready'
                and (not self.rate_point_count or line.points_per_rack == self.rate_point_count)
            )
        )
        if not lines:
            raise UserError(_('Prepare at least one rack line that matches the selected point count.'))
        for row in lines:
            racks = row._rack_lines().filtered(
                lambda rack: rack.rack_type == 'ribbon' and self.ribbon_rate_mode == 'auto'
            )
            if self.sale_order_id:
                racks.write({'price_unit': self.rate_per_rack})
            else:
                racks._store({'auto_price_unit': self.rate_per_rack, 'price_unit': self.rate_per_rack})
        return self._open()
