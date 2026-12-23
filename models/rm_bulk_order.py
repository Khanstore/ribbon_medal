import re
import unicodedata
from collections import Counter, defaultdict
from datetime import datetime
from math import isfinite
from time import monotonic

from markupsafe import Markup
from psycopg2 import IntegrityError

from odoo import _, api, fields, models
from odoo.exceptions import AccessError, UserError, ValidationError
from odoo.tools import format_amount

from .personnel_text import imported_english_name, police_rank_name


def _identifier(value):
    return ''.join(
        str(unicodedata.decimal(char)) if char.isdecimal() else char
        for char in (value or '').strip()
    ).casefold()


def _mobile_key(value):
    number = re.sub(r'[\s().-]', '', _identifier(value))
    if re.fullmatch(r'01[0-9]{9}', number):
        return '+88' + number
    if re.fullmatch(r'(?:\+?880|00880)1[0-9]{9}', number):
        return '+' + number[-13:]
    if re.fullmatch(r'\+[1-9][0-9]{6,14}', number) and not number.startswith('+880'):
        return number
    return ''


def _rank_key(value):
    return re.sub(r'[^a-z0-9]', '', _identifier(value))


def _personnel_date(value, label):
    value = _identifier(value)
    # Excel date cells arrive as ISO timestamps, and text dates can be day-first.
    try:
        return datetime.fromisoformat(value).date()
    except ValueError:
        pass
    for date_format in ('%d/%m/%Y', '%d-%m-%Y', '%d.%m.%Y'):
        try:
            return datetime.strptime(value, date_format).date()
        except ValueError:
            continue
    raise UserError(_('%(field)s must be a valid date. Use DD/MM/YYYY or YYYY-MM-DD.', field=label))


_POLICE_RANK_CODES = {
    'constable': 'pc',
    'naik': 'nk',
    'nayek': 'nk',
    'assistantsubinspector': 'asi',
    'assistantsubinspectorasi': 'asi',
    'assistanttownsubinspector': 'atsi',
    'assistanttownsubinspectoratsi': 'atsi',
    'subinspector': 'si',
    'sergeant': 'sgt',
    'inspector': 'inspector',
}


_PREPARE_BATCH_SIZE = 50
_PREPARE_BATCH_SECONDS = 12
_PREPARE_FIELDS = {'prepare_cursor', 'prepare_attempted', 'prepare_total', 'prepare_duplicate_cache'}

RACK_TYPES = [('ribbon', 'Ribbons'), ('tunic_medal', 'Tunic Medals'), ('meskit_medal', 'Meskit Medals')]
QUANTITY_FIELDS = {'ribbon': 'requested_qty', 'tunic_medal': 'tunic_qty', 'meskit_medal': 'meskit_qty'}
RATE_MODES = [('auto', 'Auto'), ('individual', 'Individual'), ('average', 'Average')]


def _rack_award_index(lines):
    if not lines:
        return {}
    result = {}
    keys = set()
    for line in lines:
        key = line._bulk_design_key()
        saved = line.rm_bulk_attachment_plan
        if saved and saved.get('design') == list(key):
            result[key] = saved['awards']
        else:
            keys.add(key)
    keys.difference_update(result)
    if not keys:
        return result
    ribbons = lines.env['rm.rack.product'].search([
        ('product_id', 'in', [product for kind, product in keys if kind == 'ribbon'])])
    for rack in ribbons:
        result['ribbon', rack.product_id.id] = [award.id for row in rack._get_own_rows() for award in row]
    medals = lines.env['rm.medal.rack'].search([
        ('product_id', 'in', [product for kind, product in keys if kind in ('tunic_medal', 'meskit_medal')])])
    for rack in medals:
        kind = 'tunic_medal' if rack.part_id.size == 'l' else 'meskit_medal'
        result[kind, rack.product_id.id] = [row.award_id.id for row in rack.part_id.award_ids]
    return result


def _eligible_index(env, index, strict=False):
    # One prefetch for all distinct points, including saved attachment plans.
    ids = {key for points in index.values() for key in points}
    awards = {award.id: award for award in env['rm.prb'].browse(list(ids))}
    active = {}
    for key, points in index.items():
        selected = [i for i in points if awards[i]._rm_rate_enabled(key[0])]
        if strict and len(selected) != len(points):
            raise UserError(_('An award type changed after preparation. Run Refresh from Acquisitions before quoting.'))
        active[key] = selected
    return active


def _preparation_window(included, cursor, limit):
    window = []
    for line in included.sorted('id'):
        if line.id > cursor and (line.pending_quantity_types or line._has_unprepared_requests()):
            window.append(line.id)
            if cursor and len(window) > limit:
                break
    return window


def _rack_attachment_plan(rack, award_ids, person=None, ledger=None):
    counts = Counter(award_ids)
    if not counts:
        return []
    person = (person or rack.person_id).with_company(rack.company_id)
    if ledger is not None:
        entries = ledger.get(person.id, person.env['rm.acquisition'])
        if rack.rack_type == 'ribbon':
            rows = person._custom_ribbon_rows() or entries.filtered('is_ribbon')
        else:
            size = 'l' if rack.rack_type == 'tunic_medal' else 's'
            flag = 'add_to_big_medal' if size == 'l' else 'add_to_mini_medal'
            rows = person._custom_medal_rows(size) or entries.filtered(lambda r: r.is_medal and r[flag])
    elif rack.rack_type == 'ribbon':
        rows = person._custom_ribbon_rows() or person.env['rm.acquisition'].search([
            ('person_id', '=', person.id), ('is_ribbon', '=', True)])
    else:
        rows = person._rm_medal_source_rows('l' if rack.rack_type == 'tunic_medal' else 's')
    plan = []
    for row in rows:
        award = row.award_id
        if counts[award.id]:
            attachment = row.attachment_id or award.attachment_id
            plan.append([award.id, attachment.device_product_tmpl_id.id or False, 1])
            counts[award.id] -= 1
    for award in rack.env['rm.prb'].browse([award_id for award_id, count in counts.items() if count]):
        plan.append([award.id, award.attachment_id.device_product_tmpl_id.id or False, counts[award.id]])
    return plan


def _rack_attachments(rack, award_ids, deposits=None):
    saved = rack.rm_bulk_attachment_plan
    if saved and saved.get('design') == list(rack._bulk_design_key()) and saved['awards'] == list(award_ids):
        plan = saved['items']
    else:
        plan = _rack_attachment_plan(rack, award_ids)
    products = Counter()
    # A deposited medal still needs its attachment.
    for _award_id, product_id, occurrences in plan:
        if product_id:
            products[rack.env['product.template'].browse(product_id)] += occurrences * rack.product_uom_qty
    return products


def _manual_rate(bulk, kind, rate, attachment=False):
    if bulk[kind + '_rate_mode'] == 'average':
        field = kind + ('_attachment_average_rate' if attachment else '_average_rate')
        value = bulk[field]
        return value if value or bulk[field + '_set'] else None
    if rate and (rate.individual_rate or rate.individual_rate_set):
        return rate.individual_rate
    return None


def _rack_point_price(line, award_ids, rates, strict, deposits):
    bulk = line.rm_bulk_line_id.bulk_id
    kind = line.rack_type
    quantity = line.product_uom_qty
    env = line.env
    counts = Counter(award_ids)
    values = {}
    for award_id in counts:
        rate = rates.get((kind, 'award', award_id))
        value = _manual_rate(bulk, kind, rate)
        if value is None:
            if strict:
                award = env['rm.prb'].browse(award_id)
                raise UserError(_('Enter a rate for %(award)s in %(type)s.',
                                  award=award.display_name, type=_(dict(RACK_TYPES)[kind])))
            return None
        values[award_id] = value
    if not counts:
        if strict:
            raise UserError(_('The prepared line has no rack points. Refresh from Acquisitions.'))
        return None
    if quantity <= 0:
        raise UserError(_('Rack quantities must be positive.'))
    amount = sum(count * values[key] for key, count in counts.items())
    if deposits and kind != 'ribbon':
        for award in env['rm.prb'].with_company(line.company_id).browse(list(deposits)):
            count = min(counts[award.id] * quantity, deposits[award.id])
            if count:
                deduction = line.company_id.currency_id._convert(award._rm_deposit_rate(kind),
                    line.currency_id, line.company_id, fields.Date.to_date(line.order_id.date_order), round=False)
                amount -= count / quantity * min(values[award.id], deduction)
    for product, required in _rack_attachments(line, award_ids, deposits).items():
        value = _manual_rate(bulk, kind, rates.get((kind, 'attachment', product.id)), attachment=True)
        if value is None:
            if strict:
                raise UserError(_('Enter an attachment rate for %(product)s in %(type)s.',
                                  product=product.display_name, type=_(dict(RACK_TYPES)[kind])))
            return None
        amount += required / quantity * value
    return amount


class RibbonBulkOrder(models.Model):
    _name = 'rm.bulk.order'
    _description = 'Ribbon Rack Bulk Order'
    _order = 'id desc'
    _check_company_auto = True

    name = fields.Char(required=True, default='Bulk Order')
    partner_id = fields.Many2one(
        'res.partner', string='Responsible Partner', required=True, check_company=True)
    company_id = fields.Many2one('res.company', required=True, default=lambda self: self.env.company)
    sale_order_id = fields.Many2one(
        'sale.order', string='Quotation / Sale Order', readonly=True, copy=False,
        check_company=True, ondelete='restrict', index=True)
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
    default_fastening_type = fields.Selection([('pin', 'Safety Pin'), ('velcro', 'Velcro')],
        string='Default Ribbon Fastening', required=True, default='pin')
    default_ribbon_qty = fields.Integer(default=1, required=True, string='Default Ribbon Quantity')
    default_tunic_qty = fields.Integer(default=0, required=True, string='Default Tunic Medal Quantity')
    default_meskit_qty = fields.Integer(default=0, required=True, string='Default Meskit Medal Quantity')
    prepare_duplicate_cache = fields.Json(copy=False, readonly=True)
    rate_ids = fields.One2many('rm.bulk.order.rate', 'bulk_id')
    ribbon_rate_ids = fields.One2many('rm.bulk.order.rate', 'bulk_id',
        domain=[('rack_type', '=', 'ribbon'), ('award_id', '!=', False)])
    ribbon_attachment_rate_ids = fields.One2many('rm.bulk.order.rate', 'bulk_id',
        domain=[('rack_type', '=', 'ribbon'), ('attachment_product_id', '!=', False)])
    tunic_medal_rate_ids = fields.One2many('rm.bulk.order.rate', 'bulk_id',
        domain=[('rack_type', '=', 'tunic_medal'), ('award_id', '!=', False)])
    tunic_medal_attachment_rate_ids = fields.One2many('rm.bulk.order.rate', 'bulk_id',
        domain=[('rack_type', '=', 'tunic_medal'), ('attachment_product_id', '!=', False)])
    meskit_medal_rate_ids = fields.One2many('rm.bulk.order.rate', 'bulk_id',
        domain=[('rack_type', '=', 'meskit_medal'), ('award_id', '!=', False)])
    meskit_medal_attachment_rate_ids = fields.One2many('rm.bulk.order.rate', 'bulk_id',
        domain=[('rack_type', '=', 'meskit_medal'), ('attachment_product_id', '!=', False)])
    ribbon_rate_mode = fields.Selection(RATE_MODES, default='auto', required=True, string='Ribbon Rate Mode')
    tunic_medal_rate_mode = fields.Selection(RATE_MODES, default='auto', required=True, string='Tunic Rate Mode')
    meskit_medal_rate_mode = fields.Selection(RATE_MODES, default='auto', required=True, string='Meskit Rate Mode')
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
        string='Apply to Point Count', help='Use zero to apply the rate to every prepared rack line.')
    rack_count = fields.Float(compute='_compute_totals', string='Rack Quantity')
    point_total = fields.Float(compute='_compute_totals', string='Total Points')
    extension_total = fields.Float(compute='_compute_totals', string='Total Extensions')
    average_points = fields.Float(compute='_compute_totals', string='Average Points per Rack', digits=(16, 2))
    review_count = fields.Integer(compute='_compute_review_counts', string='Rows to Review')
    pending_count = fields.Integer(compute='_compute_review_counts', string='Pending Preparation')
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
            bulk.has_confirmed_quotation = bulk.sale_state == 'sale' or 'sale' in bulk.quotation_ids.mapped('state')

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
            lambda rack: rack.rack_type not in (rack.rm_bulk_line_id.pending_quantity_types or ()))

    @api.depends('sale_order_id.currency_id', 'partner_id', 'company_id')
    def _compute_currency(self):
        for bulk in self:
            pricelist = bulk.partner_id.with_company(bulk.company_id).property_product_pricelist
            bulk.currency_id = bulk.sale_order_id.currency_id or pricelist.currency_id or bulk.company_id.currency_id

    def _active_rack_lines(self):
        return self.line_ids.sale_line_ids.filtered(lambda line: not line.rm_cancelled and line.state != 'cancel')

    @api.depends('line_ids.status', 'line_ids.extensions_per_rack', 'line_ids.sale_line_ids.product_id',
                 'line_ids.sale_line_ids.product_uom_qty', 'line_ids.sale_line_ids.rm_snapshot',
                 'line_ids.sale_line_ids.price_subtotal', 'line_ids.excluded',
                 'line_ids.prepared_rack_ids.product_id', 'line_ids.prepared_rack_ids.product_uom_qty',
                 'line_ids.prepared_rack_ids.price_subtotal', 'line_ids.pending_quantity_types', 'sale_order_id')
    def _compute_totals(self):
        for bulk in self:
            groups = defaultdict(Counter)
            lines = []
            for records in bulk._pricing_sets():
                awards = records._bulk_award_index()
                for line in records:
                    groups[line.rack_type][len(awards.get(line._bulk_design_key(), ()))] += line.product_uom_qty
                lines.extend(records)
            bulk.has_prepared_racks = bool(lines)
            bulk.prepared_amount = sum(line.price_subtotal for line in lines)
            bulk.rack_count = sum(line.product_uom_qty for line in lines)
            bulk.point_total = sum(size * qty for sizes in groups.values() for size, qty in sizes.items())
            bulk.extension_total = sum(line.product_uom_qty * line.rm_bulk_line_id.extensions_per_rack
                                       for line in lines if line.rack_type == 'ribbon')
            bulk.average_points = bulk.point_total / bulk.rack_count if bulk.rack_count else 0
            tables = []
            for kind, label in RACK_TYPES:
                sizes = groups[kind]
                rows = Markup('').join(Markup('<tr><td>%s</td><td>%s</td><td>%s</td></tr>') %
                                        (size, '%g' % qty, '%g' % (size * qty)) for size, qty in sorted(sizes.items()))
                tables.append(Markup(
                    '<div class="col"><h5>%s</h5><table class="table table-sm"><thead>'
                    '<tr><th>%s</th><th>%s</th><th>%s</th></tr></thead><tbody>%s</tbody>'
                    '<tfoot><tr><th>%s</th><th>%s</th><th>%s</th></tr></tfoot></table></div>'
                ) % (_(label), _('Size'), _('Quantity'), _('Total Points'), rows, _('Total'),
                     '%g' % sum(sizes.values()), '%g' % sum(size * qty for size, qty in sizes.items())))
            bulk.point_summary = Markup('<div class="row row-cols-1 row-cols-lg-3 g-3">%s</div>') % Markup('').join(tables)

    ribbon_attachment_summary = fields.Html(compute='_compute_rate_summaries', sanitize=False)

    @api.depends('rate_ids.points', 'rate_ids.amount', 'ribbon_rate_mode',
                 'tunic_medal_rate_mode', 'meskit_medal_rate_mode', 'currency_id')
    def _compute_rate_summaries(self):
        for bulk in self:
            for kind, _label in RACK_TYPES:
                entries = bulk[kind + '_attachment_rate_ids']
                attachment_amount = sum(entries.mapped('amount'))
                rows = []
                if kind == 'ribbon':
                    for entry in entries.filtered('points').sorted(lambda rate: rate.attachment_product_id.display_name):
                        rows.append(Markup('<tr><td>%s</td><td>%g</td><td>%s</td><td>%s</td></tr>') %
                            (entry.attachment_product_id.display_name, entry.points,
                             format_amount(self.env, entry.rate, bulk.currency_id),
                             format_amount(self.env, entry.amount, bulk.currency_id)))
                table = Markup('')
                if rows:
                    table = Markup('<h6>%s</h6><table class="table table-sm"><thead><tr><th>%s</th><th>%s</th>'
                        '<th>%s</th><th>%s</th></tr></thead><tbody>%s</tbody></table>') % (
                        _('Required Attachments'), _('Product'), _('Quantity'), _('Rate'), _('Amount'), Markup('').join(rows))
                if kind == 'ribbon':
                    bulk.ribbon_attachment_summary = table or False
                rates = bulk.rate_ids.filtered(lambda rate: rate.rack_type == kind and rate.award_id)
                points, amount = sum(rates.mapped('points')), sum(rates.mapped('amount'))
                footer = _('Total points %(points)g · Award amount %(awards)s · Attachment amount %(attachments)s · Total amount %(total)s',
                    points=points, awards=format_amount(self.env, amount, bulk.currency_id),
                    attachments=format_amount(self.env, attachment_amount, bulk.currency_id),
                    total=format_amount(self.env, amount + attachment_amount, bulk.currency_id))
                if bulk[kind + '_rate_mode'] != 'average':
                    footer += ' · ' + _('Average rate per point %s',
                                        format_amount(self.env, amount / points if points else 0, bulk.currency_id))
                bulk[kind + '_rate_summary'] = Markup('<strong>%s</strong>') % footer

    @api.constrains('default_ribbon_qty', 'default_tunic_qty', 'default_meskit_qty', 'ribbon_average_rate', 'tunic_medal_average_rate', 'meskit_medal_average_rate')
    def _check_rate_inputs(self):
        for bulk in self:
            if any(quantity < 0 for quantity in bulk._default_quantities().values()):
                raise ValidationError(_('Default quantities must be nonnegative.'))
            if any(not isfinite(bulk[kind + '_average_rate']) or bulk[kind + '_average_rate'] < 0
                   for kind, _label in RACK_TYPES):
                raise ValidationError(_('Average rates must be finite and nonnegative.'))

    def _sync_award_rates(self, awards, attachments):
        self.ensure_one()
        existing = {rate._rate_key() for rate in self.rate_ids}
        required = {(kind, 'award', award_id) for (kind, _product), ids in awards.items() for award_id in ids}
        required.update((kind, 'attachment', product.id) for kind, products in attachments.items() for product in products)
        missing = required - existing
        if missing:
            self.env['rm.bulk.order.rate']._create_award_rates([
                {'bulk_id': self.id, 'rack_type': kind,
                 'award_id' if source == 'award' else 'attachment_product_id': record_id}
                for kind, source, record_id in sorted(missing)
            ])

    def _apply_point_rates(self, strict=True, lines=None):
        self.ensure_one()
        if lines is None:
            sold, staged = self._pricing_sets()
            self._apply_point_rates(strict=strict, lines=sold.filtered(lambda line: line.state in ('draft', 'sent') and not line.order_id.locked))
            self._apply_point_rates(strict=strict, lines=staged)
            return
        if not lines:
            return
        awards = _eligible_index(self.env, lines._bulk_award_index(), strict)
        attachments = defaultdict(Counter)
        ledger = None
        if lines._name == 'rm.bulk.order.rack':
            missing = lines.filtered(lambda r: not r.rm_bulk_attachment_plan)
            if missing:
                people = missing.person_id.with_company(self.company_id)
                people.flush_recordset(['force_id', 'service_confirmation_date', 'retirement_date', 'is_person'])
                ledger = people._rm_acquisitions_by_person()
        for line in lines:
            award_ids = awards.get(line._bulk_design_key(), ())
            if line._name == 'rm.bulk.order.rack' and not line.rm_bulk_attachment_plan:
                line._store({'rm_bulk_attachment_plan': {
                    'design': list(line._bulk_design_key()), 'awards': list(award_ids),
                    'items': _rack_attachment_plan(line, award_ids, ledger=ledger)}})
            deposits = line._rm_deposit_quantities() if line._name == 'sale.order.line' else {}
            attachments[line.rack_type].update(_rack_attachments(line, award_ids, deposits))
        self._sync_award_rates(awards, attachments)
        rates = {rate._rate_key(): rate for rate in self.rate_ids}
        for line in lines:
            mode = self[line.rack_type + '_rate_mode']
            if line._name == 'rm.bulk.order.rack':
                price = line.auto_price_unit if mode == 'auto' else line._bulk_point_price(
                    awards.get(line._bulk_design_key(), ()), rates, strict)
                ready = price is not None
                if line.price_ready != ready or line.price_unit != (price or 0):
                    line._store({'price_unit': price or 0, 'price_ready': ready})
            elif mode != 'auto':
                price = line._bulk_point_price(awards.get(line._bulk_design_key(), ()), rates, strict)
                if price is not None:
                    line.price_unit = price

    def action_apply_point_rates(self):
        self._lock_draft()
        self._apply_point_rates()
        return self._open()

    @api.depends('line_ids.excluded', 'line_ids.requested_qty', 'line_ids.tunic_qty', 'line_ids.meskit_qty')
    def _compute_requested_summary(self):
        for bulk in self:
            rows = bulk.line_ids.filtered(lambda row: not row.excluded)
            bulk.requested_summary = ' · '.join(
                '%s %g' % (_(label), sum(rows.mapped(QUANTITY_FIELDS[kind]))) for kind, label in RACK_TYPES)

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
            removed = (Counter(previous) - Counter(current))
            added = (Counter(current) - Counter(previous))
            def describe(counts):
                return ', '.join('%s × %s' % (qty, Award.browse(award_id).display_name)
                                 for award_id, qty in sorted(counts.items())) or _('None')
            changes.append(Markup('<li><strong>%s</strong> · %s · %s<br/>%s %s<br/>%s %s</li>') %
                           (line.rm_bulk_line_id.serial, person.display_name, _(dict(RACK_TYPES)[kind]),
                            _('Added'), describe(added), _('Removed'), describe(removed)))
        if not changes:
            return Markup('<p>%s</p>') % _('Award compositions match the prepared racks.')
        return Markup('<ul>%s</ul>') % Markup('').join(changes)

    def _compute_acquisition_changes(self):
        for bulk in self:
            sold, staged = bulk._pricing_sets()
            draft = sold.filtered(lambda line: line.state in ('draft', 'sent') and not line.order_id.locked)
            bulk.acquisition_changes = bulk._acquisition_changes(list(draft) + list(staged),
                index={**draft._bulk_award_index(), **staged._bulk_award_index()})

    def action_preview_acquisitions(self):
        self._lock_draft()
        return {'type': 'ir.actions.act_window', 'name': _('Refresh from Acquisitions'), 'res_model': self._name,
                'res_id': self.id, 'views': [(self.env.ref('ribbon_medal.view_rm_bulk_refresh_preview').id, 'form')],
                'target': 'new'}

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
        if ({'sale_order_id', 'source_filename', 'quotations_reviewed', 'quotation_ids'} | _PREPARE_FIELDS) & vals.keys():
            raise AccessError(_('The quotation and source are managed by bulk order actions.'))
        if self.filtered('locked'):
            raise UserError(_('The bulk order is locked with its sale order.'))
        if 'company_id' in vals and self.filtered(lambda bulk: bulk.sale_order_id or bulk.line_ids):
            raise UserError(_('Choose the company before adding personnel or a quotation.'))
        for bulk in self.sorted('id'):
            bulk._lock_draft()
        defaults = {
            'default_ribbon_qty': 'requested_qty', 'default_tunic_qty': 'tunic_qty',
            'default_meskit_qty': 'meskit_qty',
        }
        quantity_updates = {
            bulk: {field: vals[key] for key, field in defaults.items() if key in vals and vals[key] != bulk[key]}
            for bulk in self
        } if defaults.keys() & vals.keys() else {}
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
                        bulk.line_ids.filtered(lambda row: kind not in row.sale_line_ids.mapped('rack_type')).write({field: value})
                if not bulk.prepare_cursor:
                    pending = bulk.line_ids.filtered(lambda row: not row.excluded and row.pending_quantity_types)
                    rack_cache = {}
                    duplicates = bulk._duplicate_messages(bulk.line_ids.filtered(lambda row: not row.excluded)) if pending else {}
                    for row in pending:
                        bulk._prepare_batch_row(row, duplicates, None, None, None, None, rack_cache)
                    changed = pending.prepared_rack_ids
                    if bulk.sale_order_id:
                        changed = pending.sale_line_ids.filtered(lambda line: not line.rm_cancelled)
                    bulk._apply_point_rates(strict=False, lines=changed)
        if any(key.endswith(('_rate_mode', '_average_rate', '_average_rate_set')) for key in vals):
            for bulk in self:
                for line in bulk._active_rack_lines().filtered(lambda line: line.state in ('draft', 'sent') and not line.order_id.locked):
                    mode_field = line.rack_type + '_rate_mode'
                    if vals.get(mode_field) == 'auto':
                        line.price_unit = line._rm_price_values(line.person_id, line.rack_type,
                            line.product_uom_qty, line._rm_deposit_quantities(), line.company_id, line.currency_id,
                            fields.Date.to_date(line.order_id.date_order), line.rm_backing_id | line.rm_pin_id) + line._rm_fastening_charge()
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
        self.invalidate_recordset(['sale_order_id', 'quotation_ids', 'line_ids', 'source_filename', *_PREPARE_FIELDS])
        if self.sale_order_id:
            self.sale_order_id.check_access('write')
            self.sale_order_id.flush_recordset(['state'])
            self.env.cr.execute('SELECT id FROM sale_order WHERE id = %s FOR UPDATE', [self.sale_order_id.id])
            self.sale_order_id.invalidate_recordset(['state'])
            if self.sale_order_id.state not in ('draft', 'sent'):
                raise UserError(_('Open a quotation to prepare bulk rack lines.'))

    def _open(self):
        self.ensure_one()
        return {'type': 'ir.actions.act_window', 'res_model': self._name, 'res_id': self.id,
                'views': [(self.env.ref('ribbon_medal.view_rm_bulk_order_form').id, 'form')], 'target': 'current'}

    def action_open_quotation(self):
        self.ensure_one()
        self.check_access('read')
        order = self.sale_order_id
        order.check_access('read')
        if (order.state in ('draft', 'sent') and any(self[kind + '_rate_mode'] != 'auto' for kind, _label in RACK_TYPES)
                and self.has_access('write') and order.has_access('write') and self._active_rack_lines().has_access('write')):
            self._lock_draft()
            self._apply_point_rates(strict=False)
        return {'type': 'ir.actions.act_window', 'res_model': 'sale.order', 'res_id': order.id,
                'views': [(False, 'form')], 'target': 'current'}

    def action_upload_people(self):
        self._lock_draft()
        if self.source_filename:
            raise UserError(_('This bulk order already has an imported file. Correct its rows in the list.'))
        return {'type': 'ir.actions.act_window', 'name': _('Upload Personnel List'),
                'res_model': 'rm.bulk.order.import', 'views': [(False, 'form')],
                'target': 'new', 'context': {'default_bulk_id': self.id}}

    def action_create_quotation(self):
        self.ensure_one()
        if self.sale_order_id:
            return self.action_open_quotation()
        self._lock_draft()
        staged = self._pricing_sets()[1]
        self._apply_point_rates(strict=False, lines=staged.filtered(lambda rack: not rack.rm_bulk_attachment_plan))
        wizard = self.env['rm.bulk.quote.preview'].create({'bulk_id': self.id})
        return {'type': 'ir.actions.act_window', 'name': _('Create Quotations'),
                'res_model': wizard._name, 'res_id': wizard.id,
                'view_mode': 'form', 'target': 'new'}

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
        self._apply_point_rates(strict=False, lines=staged.filtered(lambda rack: not rack.rm_bulk_attachment_plan))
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
            order = self.quotation_ids.filtered(lambda quote: quote.rm_bulk_rack_type == kind
                and quote.state in ('draft', 'sent') and not quote.locked and quote.partner_id == self.partner_id
                and quote.currency_id == self.currency_id).sorted('id', reverse=True)[:1]
            if not order:
                order = Sale._create_split_bulk_quote({'partner_id': self.partner_id.id, 'company_id': self.company_id.id,
                    'origin': self.name, 'client_order_ref': _(label), 'rm_split_bulk_id': self.id,
                    'rm_bulk_rack_type': kind})
            order.check_access('write')
            if order.currency_id != self.currency_id:
                raise UserError(_('The quotation currency must match the prepared rack currency.'))
            SaleLine.create([
                {'order_id': order.id, 'product_id': rack.product_id.id, 'person_id': rack.person_id.id,
                 'rack_type': kind, 'product_uom_qty': rack.product_uom_qty, 'price_unit': rack.price_unit,
                 'rm_bulk_line_id': rack.rm_bulk_line_id.id, 'name': rack.name,
                 'rm_bulk_attachment_plan': rack.rm_bulk_attachment_plan}
                for rack in items
            ])
            items._discard()
        # Ensure concurrent actions on the same bulk order retry against the committed lines.
        super(RibbonBulkOrder, self).write({'quotations_reviewed': True})
        return self._open()

    def _default_quantities(self):
        self.ensure_one()
        return {'requested_qty': self.default_ribbon_qty, 'tunic_qty': self.default_tunic_qty,
                'meskit_qty': self.default_meskit_qty}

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

    @api.depends('line_ids.status')
    def _compute_review_counts(self):
        for bulk in self:
            counts = Counter(row.status for row in bulk.line_ids)
            bulk.review_count = counts['review']
            bulk.pending_count = counts['pending']

    def action_show_review(self):
        self.ensure_one()
        self.check_access('read')
        return {'type': 'ir.actions.act_window', 'name': _('Rows to Review'),
                'res_model': 'rm.bulk.order.line', 'target': 'current',
                'views': [(self.env.ref('ribbon_medal.view_rm_review_list').id, 'list'),
                          (self.env.ref('ribbon_medal.view_rm_bulk_order_line_form').id, 'form')],
                'domain': [('bulk_id', '=', self.id), ('needs_review', '=', True)],
                'context': {'create': False, 'delete': False}}

    def action_prepare_lines(self):
        self._lock_draft()
        self._prepare_lines()
        action = self._open()
        if self.prepare_cursor:
            return {'type': 'ir.actions.client', 'tag': 'ribbon_medal.bulk_prepare',
                    'name': _('Prepare Rack Lines'),
                    'params': {'bulk_id': self.id, 'return_action': action, **self._preparation_progress()}}
        return action

    def action_prepare_next_batch(self, cursor):
        self._lock_draft()
        if self.prepare_cursor and cursor == self.prepare_cursor:
            self._prepare_lines()
        return self._preparation_progress()

    def _preparation_progress(self):
        return {'cursor': self.prepare_cursor, 'attempted': self.prepare_attempted, 'total': self.prepare_total}

    def _personnel_match_index(self, candidates, include_ignored=False):
        contacts = self.env['res.partner'].with_company(self.company_id).with_context(active_test=False)
        by_id, by_mobile = defaultdict(set), defaultdict(set)
        bp_keys, mobile_keys = set(), set()
        for row in candidates:
            bp, mobile = ((row.corrected_bp or row.source_bp, row.corrected_mobile or row.source_mobile)
                          if include_ignored else row._match_inputs())
            bp_key, mobile_key = _identifier(bp), _mobile_key(mobile)
            if bp_key:
                bp_keys.add(bp_key)
            if mobile_key:
                mobile_keys.add(mobile_key)
        if bp_keys or mobile_keys:
            people = contacts.search_fetch([
                ('is_company', '=', False), ('type', '=', 'contact'),
                ('company_id', 'in', (False, self.company_id.id)),
                '|', ('rm_bulk_bp_key', 'in', sorted(bp_keys)), ('rm_bulk_mobile_key', 'in', sorted(mobile_keys)),
            ], ['rm_bulk_bp_key', 'rm_bulk_mobile_key', 'id_number', 'mobile', 'force_id', 'active', 'is_person',
                'company_id', 'is_company', 'rank_id', 'name_eng', 'name_bng', 'rm_joining_date', 'service_confirmation_date'])
            for person in people:
                if person.rm_bulk_bp_key in bp_keys:
                    by_id[person.rm_bulk_bp_key].add(person.id)
                if person.rm_bulk_mobile_key in mobile_keys:
                    by_mobile[person.rm_bulk_mobile_key].add(person.id)
        ranks = self.env['rm.ranks'].search([])
        return contacts, ranks, by_id, by_mobile

    def _linked_people(self):
        self.ensure_one()
        linked = self.env['rm.bulk.order.line'].search_fetch(
            [('bulk_id', '=', self.id), ('person_id', '!=', False)], ['person_id'])
        return [(row.id, row.person_id.id) for row in linked]

    def _prepare_lines(self):
        self.ensure_one()
        included = self.line_ids.filtered(lambda line: not line.excluded)
        # One lookahead tells the client whether another chunk is needed.
        cursor = self.prepare_cursor
        window = _preparation_window(included, cursor, _PREPARE_BATCH_SIZE)
        batch = included.browse(window[:_PREPARE_BATCH_SIZE])
        if not batch:
            if self.prepare_cursor:
                super(RibbonBulkOrder, self).write({'prepare_cursor': 0, 'prepare_total': self.prepare_attempted, 'prepare_duplicate_cache': False})
            else:
                self._apply_point_rates(strict=False)
            return

        candidates = batch.filtered(lambda line: not line.pending_quantity_types)
        cached = self.prepare_duplicate_cache if self.prepare_cursor else False
        if not cached:
            cached = {'messages': {str(row_id): issues for row_id, issues in self._duplicate_messages(included).items() if issues}}
        duplicates = defaultdict(list, {int(row_id): issues for row_id, issues in cached['messages'].items()})
        contacts, ranks, by_id, by_mobile = self._personnel_match_index(candidates)
        # Batch lookup under the order lock. The SQL uniqueness constraint remains authoritative.
        owners = {person_id: row_id for row_id, person_id in self._linked_people()}
        rank_cache = {}
        deadline = monotonic() + _PREPARE_BATCH_SECONDS
        done = 0
        touched_ids = set()
        rack_cache = {}
        rack_model = 'sale.order.line' if self.sale_order_id else 'rm.bulk.order.rack'
        for line in batch:
            self._prepare_batch_row(line, duplicates, contacts, ranks, by_id, by_mobile, rack_cache,
                                    owners=owners, rank_cache=rank_cache)
            touched_ids.update(line._rack_lines().ids)
            done += 1
            if monotonic() >= deadline:
                break

        lines = self.env[rack_model].browse(sorted(touched_ids))
        if self.sale_order_id:
            lines = lines.filtered(lambda line: not line.rm_cancelled and line.state != 'cancel')
        self._apply_point_rates(strict=False, lines=lines)
        attempted = self.prepare_attempted if self.prepare_cursor else 0
        super(RibbonBulkOrder, self).write({
            'prepare_cursor': batch[done - 1].id if done < len(window) else 0,
            'prepare_attempted': attempted + done,
            'prepare_total': (max(self.prepare_total, attempted + len(window)) if cursor and done < len(window) else attempted + len(window)),
            'prepare_duplicate_cache': cached if done < len(window) else False,
        })

    def _prepare_batch_row(self, line, duplicates, contacts, ranks, by_id, by_mobile, rack_cache, owners=None, rank_cache=None):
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
        person = line.person_id if line.sale_line_ids or line.prepared_rack_ids else line._link_person_from_source(
            contacts, ranks, by_id, by_mobile, owners=owners, rank_cache=rank_cache)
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
            prepared = set(line.prepared_rack_ids.mapped('rack_type') + line.sale_line_ids.mapped('rack_type'))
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
                return (not bool(row.sale_line_ids), not serial.isdecimal(),
                        int(serial) if serial.isdecimal() else row.id, row.id)
            winner = min(duplicates, key=priority)
            serials = ', '.join(row.serial for row in sorted(duplicates, key=priority))
            for row in duplicates:
                if row != winner:
                    messages[row.id].append(_('Duplicate BP number found in serials %(serials)s. Serial %(winner)s was selected.',
                                               serials=serials, winner=winner.serial))
        groups = defaultdict(list)
        for row in rows:
            if messages[row.id]:
                continue
            _bp, mobile = row._match_inputs()
            for label, value in ((_('mobile number'), _mobile_key(mobile)), (_('serial'), row.serial),
                                 (_('personnel selection'), row.selected_person_id.id if row.match_basis == 'both' else False)):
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
        lines = self.line_ids.filtered(lambda line: line.status == 'ready'
            and (not self.rate_point_count or line.points_per_rack == self.rate_point_count))
        if not lines:
            raise UserError(_('Prepare at least one rack line that matches the selected point count.'))
        for row in lines:
            racks = row._rack_lines().filtered(lambda rack: rack.rack_type == 'ribbon' and self.ribbon_rate_mode == 'auto')
            if self.sale_order_id:
                racks.write({'price_unit': self.rate_per_rack})
            else:
                racks._store({'auto_price_unit': self.rate_per_rack, 'price_unit': self.rate_per_rack})
        return self._open()


class RibbonBulkOrderLine(models.Model):
    _name = 'rm.bulk.order.line'
    _description = 'Bulk Order Personnel Row'
    _rec_name = 'serial'
    _order = 'id'
    _check_company_auto = True

    bulk_id = fields.Many2one('rm.bulk.order', required=True, ondelete='cascade', index=True)
    company_id = fields.Many2one(related='bulk_id.company_id', store=True, index=True)
    currency_id = fields.Many2one(related='bulk_id.currency_id')
    locked = fields.Boolean(related='bulk_id.locked')
    serial = fields.Char(required=True, string='Serial', default='New')
    person_id = fields.Many2one('res.partner', string='Personnel', check_company=True,
        ondelete='restrict', readonly=True, copy=False)
    person_joining_date = fields.Date(related='person_id.rm_joining_date', string='Saved Joining Date')
    person_confirmation_date = fields.Date(
        related='person_id.service_confirmation_date', string='Saved Service Confirmation Date')
    selected_person_id = fields.Many2one('res.partner', string='Select Existing Personnel', check_company=True,
        ondelete='restrict', domain=[('is_person', '=', True), ('is_company', '=', False)])
    source_name = fields.Char(string='Name from List')
    source_name_bng = fields.Char(string='Name (Bangla) from List')
    source_bp = fields.Char(string='BP / ID Number')
    source_mobile = fields.Char(string='Mobile from List')
    corrected_bp = fields.Char(string='Corrected BP / ID Number', copy=False)
    corrected_mobile = fields.Char(string='Corrected Mobile', copy=False)
    match_basis = fields.Selection([('both', 'Check BP and Mobile'), ('bp', 'Match by BP Only'),
                                   ('mobile', 'Match by Mobile Only')], default='both', required=True, copy=False)
    acquisition_changes = fields.Html(compute='_compute_acquisition_changes', sanitize=False)
    bp_match_ids = fields.Many2many('res.partner', compute='_compute_match_candidates', string='BP Matches')
    mobile_match_ids = fields.Many2many('res.partner', compute='_compute_match_candidates', string='Mobile Matches')
    normalized_mobile = fields.Char(compute='_compute_match_candidates')

    source_rank = fields.Char(string='Rank from List')
    source_joining_date = fields.Char(string='Joining Date from List')
    source_service_confirmation_date = fields.Char(string='Service Confirmation Date from List')
    rank_id = fields.Many2one('rm.ranks', string='Confirmed Rank')
    source_details = fields.Text(string='Other Source Details')
    fastening_type = fields.Selection([('pin', 'Safety Pin'), ('velcro', 'Velcro')],
        string='Fastening Override', help='Leave empty to use the bulk order default.')
    requested_qty = fields.Float(string='Ribbon Quantity')
    tunic_qty = fields.Float(string='Tunic Quantity')
    meskit_qty = fields.Float(string='Meskit Quantity')
    extensions_per_rack = fields.Integer(string='Extensions per Rack')
    rack_issues = fields.Json(readonly=True, copy=False)
    backorder_reason = fields.Text(compute='_compute_backorder_reason')
    pending_quantity_types = fields.Json(readonly=True, copy=False)
    quantity_issue = fields.Text(string='Quantity Review', readonly=True, copy=False)
    excluded = fields.Boolean(string='Exclude from Order')
    issue = fields.Text(string='Review Reason', readonly=True, copy=False)
    needs_review = fields.Boolean(compute='_compute_needs_review', store=True)
    review_summary = fields.Text(string='Review Reason', compute='_compute_review_summary')
    prepared_rack_ids = fields.One2many('rm.bulk.order.rack', 'rm_bulk_line_id', readonly=True, copy=False)
    sale_line_ids = fields.One2many('sale.order.line', 'rm_bulk_line_id', readonly=True, string='Linked Order Lines')
    sale_line_id = fields.Many2one('sale.order.line', compute='_compute_sale_line', string='Quotation Line')
    product_id = fields.Many2one('product.product', compute='_compute_sale_line')
    order_qty = fields.Float(compute='_compute_sale_line', string='Order Qty')
    unit_price = fields.Float(compute='_compute_sale_line', string='Unit Price')
    supply_mode = fields.Selection(
        selection=lambda self: self.env['sale.order.line']._fields['rm_supply_mode']._description_selection(self.env),
        compute='_compute_sale_line', string='Fulfillment Choice')
    points_per_rack = fields.Integer(compute='_compute_points', string='Points per Rack')
    status = fields.Selection(
        [('pending', 'Pending'), ('review', 'Review'), ('ready', 'Prepared'),
         ('excluded', 'Excluded'), ('cancelled', 'Cancelled')], compute='_compute_status')

    _sql_constraints = [
        ('unique_person', 'unique(bulk_id, person_id)', 'This person is already linked to the bulk order.'),
    ]

    def _has_unprepared_requests(self):
        prepared = set(self.prepared_rack_ids.mapped('rack_type') + self.sale_line_ids.mapped('rack_type'))
        return any(self[field] and kind not in prepared for kind, field in QUANTITY_FIELDS.items())

    def _quotation_items(self, duplicate_issue=None):
        ready = self.env['rm.bulk.order.rack']
        issues = {}
        if self.excluded or self.bulk_id.sale_order_id:
            return ready, issues
        quoted = set(self.sale_line_ids.mapped('rack_type'))
        staged = {rack.rack_type: rack for rack in self.prepared_rack_ids}
        for kind, field in QUANTITY_FIELDS.items():
            if not self[field] or kind in quoted:
                continue
            rack = staged.get(kind)
            if duplicate_issue or self.issue:
                issues[kind] = duplicate_issue or self.issue
            elif kind in (self.pending_quantity_types or ()):
                issues[kind] = (self.rack_issues or {}).get(kind) or self.quantity_issue or _('Prepare the updated quantity.')
            elif kind in (self.rack_issues or {}):
                issues[kind] = self.rack_issues[kind]
            elif not rack:
                issues[kind] = _('Prepare this rack.')
            elif not rack.price_ready:
                issues[kind] = _('Enter the required point rates.')
            elif rack.currency_id != self.bulk_id.currency_id:
                issues[kind] = _('Refresh the prepared rack in the current currency.')
            else:
                ready |= rack
        return ready, issues

    @api.depends('excluded', 'issue', 'pending_quantity_types', 'quantity_issue', 'sale_line_ids.rm_cancelled',
                 'sale_line_ids.state', 'requested_qty', 'tunic_qty', 'meskit_qty', 'prepared_rack_ids', 'rack_issues',
                 'sale_line_ids.rack_type', 'prepared_rack_ids.rack_type', 'bulk_id.sale_order_id')
    def _compute_needs_review(self):
        for row in self:
            row.needs_review = row.status == 'review'

    @api.depends('issue', 'quantity_issue', 'rack_issues', 'excluded')
    def _compute_review_summary(self):
        for row in self:
            reasons = [text for text in (row.issue, row.quantity_issue) if text]
            for kind, reason in (row.rack_issues or {}).items():
                if reason:
                    reasons.append('%s — %s' % (_(dict(RACK_TYPES).get(kind, kind)), reason))
            row.review_summary = '\n'.join(dict.fromkeys(reasons)) if not row.excluded else False

    def action_retry_row(self):
        self.ensure_one()
        self.check_access('write')
        bulk = self.bulk_id
        bulk._lock_draft()
        self.invalidate_recordset()
        if bulk.prepare_cursor:
            raise UserError(_('Finish the ongoing preparation before retrying one row.'))
        if self.excluded or self.status not in ('review', 'pending'):
            raise UserError(_('Select an included row that needs review or preparation.'))
        duplicates = bulk._duplicate_messages(bulk.line_ids.filtered(lambda r: not r.excluded))
        if duplicates[self.id]:
            self._processing_write({'issue': '\n'.join(duplicates[self.id])})
        else:
            cache = {}
            # Refresh only failed staged designs. Keep already quoted racks unchanged.
            if not self.pending_quantity_types and self.rack_issues:
                errors = dict(self.rack_issues)
                for rack in self.prepared_rack_ids:
                    if rack.rack_type not in errors:
                        continue
                    try:
                        with self.env.cr.savepoint():
                            self._prepare_rack_sale_line(rack.rack_type, rack.product_uom_qty,
                                                         existing=rack, rack_cache=cache)
                    except (UserError, IntegrityError) as exc:
                        cache.clear()
                        errors[rack.rack_type] = self._issue_message(exc)
                    else:
                        errors.pop(rack.rack_type)
                self._processing_write({'rack_issues': errors})
            if self.pending_quantity_types or self._has_unprepared_requests() or self.issue:
                bulk._prepare_batch_row(self, duplicates, *bulk._personnel_match_index(self), cache)
            editable = self._rack_lines()
            if bulk.sale_order_id:
                editable = editable.filtered(lambda l: not l.rm_cancelled and l.state in ('draft', 'sent'))
            bulk._apply_point_rates(strict=False, lines=editable)
        return self.action_open_backorder_row()

    def action_open_backorder_row(self):
        self.ensure_one()
        self.check_access('read')
        return {'type': 'ir.actions.act_window', 'res_model': self._name, 'res_id': self.id,
                'view_mode': 'form', 'target': 'current'}

    @api.depends('excluded', 'issue', 'rack_issues', 'quantity_issue', 'pending_quantity_types',
                 'requested_qty', 'tunic_qty', 'meskit_qty', 'sale_line_ids.rack_type',
                 'prepared_rack_ids.rack_type', 'prepared_rack_ids.price_ready',
                 'prepared_rack_ids.currency_id', 'bulk_id.currency_id', 'bulk_id.sale_order_id')
    def _compute_backorder_reason(self):
        for bulk, rows in self.grouped('bulk_id').items():
            duplicates = bulk._duplicate_messages(bulk.line_ids.filtered(lambda row: not row.excluded))
            for row in rows:
                ready, issues = row._quotation_items(duplicate_issue='\n'.join(duplicates[row.id]))
                issues.update({rack.rack_type: _('Ready to quote') for rack in ready})
                row.backorder_reason = '\n'.join('%s × %g — %s' % (_(label), row[QUANTITY_FIELDS[kind]], issues[kind])
                    for kind, label in RACK_TYPES if kind in issues)

    def _rack_lines(self):
        self.ensure_one()
        return self.sale_line_ids if self.bulk_id.sale_order_id else self.prepared_rack_ids

    @api.depends('sale_line_ids.product_uom_qty', 'sale_line_ids.product_id', 'sale_line_ids.price_unit',
                 'sale_line_ids.rm_supply_mode', 'requested_qty', 'tunic_qty', 'meskit_qty',
                 'prepared_rack_ids.product_id', 'prepared_rack_ids.product_uom_qty', 'prepared_rack_ids.price_unit',
                 'bulk_id.sale_order_id')
    def _compute_sale_line(self):
        for line in self:
            sale_line = line.sale_line_ids[:1]
            line.sale_line_id = sale_line
            racks = list(line.sale_line_ids) + list(line.prepared_rack_ids)
            first = racks[0] if racks else sale_line
            line.order_qty = sum(rack.product_uom_qty for rack in racks) if racks else sum(
                line[field] for field in QUANTITY_FIELDS.values())
            line.product_id = first.product_id
            line.unit_price = first.price_unit
            line.supply_mode = sale_line.rm_supply_mode

    @api.depends('sale_line_ids.product_id', 'sale_line_ids.rm_snapshot', 'prepared_rack_ids.product_id',
                 'bulk_id.sale_order_id')
    def _compute_points(self):
        awards = self.sale_line_ids._bulk_award_index()
        awards.update(self.prepared_rack_ids._bulk_award_index())
        for row in self:
            rack = row._rack_lines()[:1] or row.sale_line_ids[:1]
            row.points_per_rack = len(awards.get(rack._bulk_design_key(), ())) if rack else 0

    @api.depends('excluded', 'issue', 'pending_quantity_types', 'quantity_issue', 'sale_line_ids.rm_cancelled',
                 'sale_line_ids.state', 'requested_qty', 'tunic_qty', 'meskit_qty', 'prepared_rack_ids', 'rack_issues', 'bulk_id.sale_order_id')
    def _compute_status(self):
        for line in self:
            if line.sale_line_ids and not line._has_unprepared_requests() and not line.prepared_rack_ids and all(item.rm_cancelled or item.state == 'cancel' for item in line.sale_line_ids):
                line.status = 'cancelled'
            elif line.excluded or (not line.sale_line_ids and not any(line[field] for field in QUANTITY_FIELDS.values())):
                line.status = 'excluded'
            elif line.issue or line.quantity_issue or line.rack_issues:
                line.status = 'review'
            elif line.pending_quantity_types:
                line.status = 'pending'
            elif line._rack_lines() or line.sale_line_ids:
                line.status = 'ready'
            else:
                line.status = 'pending'

    @api.model_create_multi
    def create(self, vals_list):
        for bulk in self.env['rm.bulk.order'].browse(sorted({vals['bulk_id'] for vals in vals_list if vals.get('bulk_id')})):
            bulk._lock_draft()
        next_serial = {}
        vals_list = [dict(vals) for vals in vals_list]
        for vals in vals_list:
            bulk = self.env['rm.bulk.order'].browse(vals.get('bulk_id'))
            if bulk:
                for field, quantity in bulk._default_quantities().items():
                    vals.setdefault(field, quantity)
        for vals in vals_list:
            if {'issue', 'person_id', 'pending_quantity_types', 'quantity_issue', 'prepared_rack_ids', 'rack_issues'} & vals.keys():
                raise AccessError(_('Personnel links and review messages are set by the bulk order actions.'))
            bulk = self.env['rm.bulk.order'].browse(vals.get('bulk_id'))
            if bulk.locked:
                raise UserError(_('The bulk order is locked with its sale order.'))
            if not vals.get('serial') or vals['serial'] == 'New':
                if bulk.id not in next_serial:
                    used = [int(s) for s in bulk.line_ids.mapped('serial') if s and re.fullmatch(r'[0-9]{1,18}', s)]
                    next_serial[bulk.id] = max(used, default=0)
                next_serial[bulk.id] += 1
                vals['serial'] = str(next_serial[bulk.id])
        records = super().create(vals_list)
        records.bulk_id._invalidate_duplicate_cache()
        return records

    def write(self, vals):
        if {'bulk_id', 'issue', 'person_id', 'pending_quantity_types', 'quantity_issue', 'prepared_rack_ids', 'rack_issues'} & vals.keys():
            raise AccessError(_('The bulk order, personnel link and review messages are managed by the workflow.'))
        for bulk in self.bulk_id.sorted('id'):
            bulk._lock_draft()
        quantity_fields = set(QUANTITY_FIELDS.values())
        allowed = quantity_fields | {'extensions_per_rack'}
        for row in self.filtered(lambda row: not row.bulk_id.sale_order_id and row.sale_line_ids):
            for kind in row.sale_line_ids.mapped('rack_type'):
                field = QUANTITY_FIELDS[kind]
                if field in vals and vals[field] != row[field]:
                    raise UserError(_('Edit quoted quantities on their quotation.'))
        if self.sale_line_ids and vals.keys() - allowed:
            raise UserError(_('Edit the prepared quotation line, or remove it from the draft quotation first.'))
        if self.prepared_rack_ids and vals.keys() - (allowed | {'excluded', 'fastening_type'}):
            raise UserError(_('Edit quantities or exclude this prepared personnel row.'))
        if (self.sale_line_ids or self.prepared_rack_ids) and vals.get('extensions_per_rack', 0) < 0:
            raise UserError(_('Extensions per rack must be nonnegative.'))
        quantity_updates = {}
        if quantity_fields & vals.keys():
            for row in self.filtered(lambda row: (row.person_id and not row.issue) or row._rack_lines() or row.pending_quantity_types):
                changes = {kind for kind, field in QUANTITY_FIELDS.items() if field in vals and vals[field] != row[field]}
                if changes:
                    quantity_updates[row] = sorted(set(row.pending_quantity_types or ()) | changes)
        result = super().write(vals)
        if {'source_bp', 'corrected_bp', 'source_mobile', 'corrected_mobile', 'match_basis', 'serial',
                'selected_person_id', 'excluded'} & vals.keys():
            self.bulk_id._invalidate_duplicate_cache()
        for row, pending in quantity_updates.items():
            row._processing_write({'pending_quantity_types': pending, 'quantity_issue': False})
        return result

    def unlink(self):
        if self.sale_line_ids or self.bulk_id.filtered('locked'):
            raise UserError(_('Remove prepared quotation lines before removing personnel rows.'))
        bulks = self.bulk_id
        result = super().unlink()
        bulks._invalidate_duplicate_cache()
        return result

    def _processing_write(self, vals):
        return super(RibbonBulkOrderLine, self).write(vals)

    def _issue_message(self, error):
        if isinstance(error, IntegrityError):
            return _('The record conflicts with an existing contact or rack. Check the row and try again.')
        return str(error)

    def _match_inputs(self):
        self.ensure_one()
        return ('' if self.match_basis == 'mobile' else self.corrected_bp or self.source_bp,
                '' if self.match_basis == 'bp' else self.corrected_mobile or self.source_mobile)

    @api.depends('corrected_bp', 'corrected_mobile', 'source_bp', 'source_mobile', 'bulk_id')
    def _compute_match_candidates(self):
        # Resolve the displayed rows together. Shared contacts are matched in each order company.
        for bulk, rows in self.grouped('bulk_id').items():
            if bulk:
                contacts, _ranks, by_id, by_mobile = bulk._personnel_match_index(rows, include_ignored=True)
            for row in rows:
                bp = _identifier(row.corrected_bp or row.source_bp)
                mobile = _mobile_key(row.corrected_mobile or row.source_mobile)
                row.normalized_mobile = mobile
                row.bp_match_ids = contacts.browse(sorted(by_id[bp])) if bulk and bp else False
                row.mobile_match_ids = contacts.browse(sorted(by_mobile[mobile])) if bulk and mobile else False

    def action_resolve_contact(self):
        self.ensure_one()
        self.check_access('write')
        self.bulk_id._lock_draft()
        if self.excluded or self._rack_lines():
            raise UserError(_('Choose an included row without a prepared rack.'))
        return {'type': 'ir.actions.act_window', 'name': _('Resolve Contact Match'), 'res_model': self._name,
                'res_id': self.id, 'views': [(self.env.ref('ribbon_medal.view_rm_bulk_contact_resolution').id, 'form')],
                'target': 'new'}

    def action_recheck_contact(self):
        self.ensure_one()
        self.check_access('write')
        self.bulk_id._lock_draft()
        self.invalidate_recordset()
        if self.excluded or self._rack_lines():
            raise UserError(_('Choose an included row without a prepared rack.'))
        duplicates = self.bulk_id._duplicate_messages(self.bulk_id.line_ids.filtered(lambda row: not row.excluded))
        if duplicates[self.id]:
            self._processing_write({'issue': '\n'.join(duplicates[self.id])})
            return self.action_resolve_contact()
        person = self._link_person_from_source(*self.bulk_id._personnel_match_index(self), recheck=True)
        if not person:
            return self.action_resolve_contact()
        self._processing_write({'selected_person_id': person.id})
        return {'type': 'ir.actions.act_window_close'}

    def action_insert_as_person(self):
        self.ensure_one()
        self.check_access('write')
        self.bulk_id._lock_draft()
        self.invalidate_recordset()
        if self.excluded or self._rack_lines():
            raise UserError(_('Choose an included row without a prepared rack.'))
        person = self.person_id or self._link_person_from_source(*self.bulk_id._personnel_match_index(self))
        if person and not self.selected_person_id:
            self._processing_write({'selected_person_id': person.id})
        return {'type': 'ir.actions.client', 'tag': 'soft_reload'}

    def action_review_awards(self):
        self.ensure_one()
        self.check_access('read')
        if not self.person_id:
            raise UserError(_('Link a Personnel contact first.'))
        return self.person_id._rm_personnel_awards_action(from_bulk=True)

    def _link_person_from_source(self, contacts, ranks, by_id, by_mobile, recheck=False, owners=None, rank_cache=None):
        try:
            with self.env.cr.savepoint():
                person = self._match_person(contacts, ranks, by_id, by_mobile, recheck=recheck, owners=owners, rank_cache=rank_cache)
                self._processing_write({'person_id': person.id, 'issue': False})
        except (UserError, IntegrityError) as error:
            self._processing_write({'issue': self._issue_message(error)})
            return False
        return person

    def _resolved_rank(self, ranks, required=True):
        self.ensure_one()
        if self.rank_id or not self.source_rank:
            return self.rank_id
        key = _rank_key(police_rank_name(self.source_rank))
        police_code = _POLICE_RANK_CODES.get(key)
        if police_code:
            police = self.env.ref('ribbon_medal.force_police')
            matches = ranks.filtered(lambda rank: rank.force_id == police and _rank_key(rank.code) == police_code)
        else:
            matches = ranks.filtered(lambda rank: key and key in (_rank_key(rank.name), _rank_key(rank.code)))
        if len(matches) != 1:
            if required:
                raise UserError(_('Choose a confirmed rank for this row.'))
            return self.rank_id
        return matches

    def _match_person(self, contacts, ranks, by_id, by_mobile, recheck=False, owners=None, rank_cache=None):
        self.ensure_one()
        bp_input, mobile_input = self._match_inputs()
        bp = _identifier(bp_input)
        mobile = _mobile_key(mobile_input)
        if self.match_basis == 'bp' and not bp:
            raise UserError(_('Enter a BP number before matching by BP only.'))
        if self.match_basis == 'mobile' and not mobile:
            raise UserError(_('Enter a valid mobile number before matching by mobile only.'))
        if mobile_input and not mobile:
            raise UserError(_('Check the mobile number and its country code.'))
        by_bp = contacts.browse(sorted(by_id[bp]))
        by_phone = contacts.browse(sorted(by_mobile[mobile])).filtered(
            lambda person: _mobile_key(person.mobile) == mobile) if mobile else contacts
        matches = by_bp | by_phone
        selected = self.selected_person_id or (self.person_id if not recheck else contacts)
        if self.match_basis in ('bp', 'mobile'):
            selected = contacts
            if self.match_basis == 'mobile' and not matches:
                raise UserError(_('Mobile-only matching requires an existing contact.'))
        if len(matches) > 1 or (selected and matches and matches != selected):
            raise UserError(_('The BP number and mobile do not identify one contact. Resolve the matches first.'))
        person = selected or matches
        if person and (person.is_company or not person.active):
            raise UserError(_('Choose an active individual contact.'))
        if person and bp and person.id_number and _identifier(person.id_number) != bp:
            raise UserError(_('The matched mobile belongs to a contact with a different ID number.'))
        rank = (matches and person.rank_id) or self.rank_id
        if not rank:
            key = (self.source_rank, bool(matches))
            if rank_cache is not None and key in rank_cache:
                rank = rank_cache[key]
            else:
                rank = self._resolved_rank(ranks, required=not matches)
                if rank_cache is not None:
                    rank_cache[key] = rank
        if person and rank and person.force_id and person.force_id != rank.force_id:
            raise UserError(_('The matched contact belongs to a different force.'))
        if not (bp or person.id_number):
            raise UserError(_('Enter the ID number required for Personnel.'))
        if person and (person.company_id and person.company_id != self.company_id):
            raise UserError(_('Choose a contact in the bulk order company.'))
        vals = {'is_person': True}
        if self.source_name:
            vals['name_eng'] = imported_english_name(
                self.source_name, self.source_name_bng, person.name_eng if person else '')
        if self.source_name_bng:
            vals['name_bng'] = self.source_name_bng
        if bp and not person.id_number:
            vals['id_number'] = bp_input.strip()
        if mobile:
            vals['mobile'] = mobile
        if rank and rank != person.rank_id:
            vals['rank_id'] = rank.id
        if (self.source_joining_date or '').strip():
            vals['rm_joining_date'] = _personnel_date(self.source_joining_date, _('Joining Date'))
        if (self.source_service_confirmation_date or '').strip():
            vals['service_confirmation_date'] = _personnel_date(
                self.source_service_confirmation_date, _('Service Confirmation Date'))
        if person:
            conflict = (owners.get(person.id) not in (None, self.id) if owners is not None else
                        self.search_count([('bulk_id', '=', self.bulk_id.id), ('person_id', '=', person.id),
                                           ('id', '!=', self.id)], limit=1))
            if conflict:
                raise UserError(_('This contact is already linked to another serial in the bulk order.'))
            vals.update(contacts._rm_police_service_date_defaults(
                vals.get('id_number', person.id_number), rank or person.rank_id,
                vals.get('rm_joining_date', person.rm_joining_date),
                vals.get('service_confirmation_date', person.service_confirmation_date),
            ))
            if any(person[key] != (self.env['rm.ranks'].browse(value) if key == 'rank_id' else value)
                   for key, value in vals.items()):
                person.write(vals)
            return person
        if not self.source_name:
            raise UserError(_('Enter a name to create a new Personnel contact.'))
        return contacts.create(dict(vals, name=self.source_name, company_id=self.company_id.id))

    def _apply_requested_quantity_changes(self, kind=None, rack_cache=None):
        self.ensure_one()
        lines = {line.rack_type: line for line in self._rack_lines()}
        kinds = [kind] if kind else self.pending_quantity_types or []
        for kind in kinds:
            quantity = self[QUANTITY_FIELDS[kind]]
            if not isfinite(quantity) or quantity < 0 or quantity != int(quantity):
                raise UserError(_('Enter a nonnegative whole number for %s.', _(dict(RACK_TYPES)[kind])))
            line = lines.get(kind)
            if not line:
                if quantity:
                    self._prepare_rack_sale_line(kind, quantity, rack_cache=rack_cache)
                continue
            if line._name == 'rm.bulk.order.rack':
                if quantity:
                    line._store({'product_uom_qty': quantity})
                else:
                    line._discard()
                continue
            if line.rm_cancelled or line.state == 'cancel':
                raise UserError(_('A cancelled rack line cannot be changed.'))
            if quantity == line.product_uom_qty:
                continue
            deposits = line._rm_deposit_quantities()
            if not quantity:
                if deposits:
                    raise UserError(_('Clear the customer-supplied medals before removing this rack line.'))
                line.unlink()
                continue
            values = {'product_uom_qty': quantity, 'price_unit': line.price_unit}
            if deposits:
                awards = Counter(line._bulk_award_index().get(line._bulk_design_key(), ()))
                if any(count > awards[award_id] * quantity for award_id, count in deposits.items()):
                    raise UserError(_('Review the customer-supplied medals before reducing this quantity.'))
                if self.bulk_id[kind + '_rate_mode'] == 'auto':
                    options = line.rm_backing_id | line.rm_pin_id
                    date = fields.Date.to_date(line.order_id.date_order)
                    new_price = line._rm_price_values(line.person_id, kind, quantity, deposits,
                        line.company_id, line.currency_id, date, options)
                    old_price = line._rm_price_values(line.person_id, kind, line.product_uom_qty, deposits,
                        line.company_id, line.currency_id, date, options)
                    values['price_unit'] = line.price_unit + new_price - old_price
            line.write(values)
        issues = dict(self.rack_issues or {})
        for kind in kinds:
            issues.pop(kind, None)
        pending = [kind for kind in self.pending_quantity_types or () if kind not in kinds]
        self._processing_write({'pending_quantity_types': pending or False, 'quantity_issue': False, 'rack_issues': issues})

    def _prepare_requested_racks(self, rack_cache=None):
        self.ensure_one()
        quantities = {kind: self[field] for kind, field in QUANTITY_FIELDS.items()}
        if not any(quantities.values()) or any(
                not isfinite(qty) or qty < 0 or qty != int(qty) for qty in quantities.values()):
            raise UserError(_('Enter whole quantities and request at least one rack.'))
        if self.extensions_per_rack < 0:
            raise UserError(_('Enter a nonnegative whole number of extensions per rack.'))
        prepared = set(self.sale_line_ids.mapped('rack_type'))
        for kind, qty in quantities.items():
            if qty and kind not in prepared:
                self._prepare_rack_sale_line(kind, qty, rack_cache=rack_cache)

    def _prepare_rack_sale_line(self, kind, qty, existing=None, rack_cache=None):
        person = self.person_id.with_company(self.company_id)
        product = person._resolve_rack_variant(kind, rack_cache=rack_cache)
        if not product:
            if not person.rank_id:
                raise UserError(_('Choose Confirmed Rank to apply the service rules, or record verified awards in Review Awards.'))
            if not person.service_confirmation_date:
                raise UserError(_('Enter Service Confirmation Date from List, or record verified awards in Review Awards.'))
            raise UserError(_('No eligible awards for %(type)s on serial %(serial)s. Check service details or use Review Awards.',
                              type=_(dict(RACK_TYPES)[kind]), serial=self.serial))
        bulk = self.bulk_id
        order = existing.order_id if existing and existing._name == 'sale.order.line' else bulk.sale_order_id
        SaleLine = self.env['sale.order.line'].with_company(self.company_id)
        name = '%s\n%s' % (product.name, _('(For: %s)', person.rm_rack_label()))
        if not order:
            price = SaleLine._rm_price_values(person, kind, qty, {}, self.company_id,
                bulk.currency_id, fields.Date.context_today(bulk), self.env['rm.rack.accessory'])
            values = {'product_id': product.id, 'product_uom_qty': qty, 'auto_price_unit': price,
                      'name': name, 'currency_id': bulk.currency_id.id, 'rm_bulk_attachment_plan': False}
            if existing:
                existing._store(values)
            else:
                self.env['rm.bulk.order.rack']._create_prepared(
                    dict(values, rm_bulk_line_id=self.id, rack_type=kind))
            return
        options = (existing.rm_backing_id | existing.rm_pin_id) if existing else self.env['rm.rack.accessory']
        deposits = existing._rm_deposit_quantities() if existing else {}
        if deposits:
            available = person._rm_medal_award_quantities('l' if kind == 'tunic_medal' else 's')
            if any(count > available.get(int(award_id), 0) * qty for award_id, count in deposits.items()):
                raise UserError(_('Review the customer-supplied medals before refreshing this rack.'))
        price = SaleLine._rm_price_values(person, kind, qty, deposits, self.company_id,
            order.currency_id, fields.Date.to_date(order.date_order), options)
        if existing:
            tail = (existing.name or '').split('\n')[2:]
            values = {'product_id': product.id, 'product_uom': product.uom_id.id,
                      'name': '\n'.join([name, *tail]), 'rm_bulk_attachment_plan': False}
            if self.bulk_id[kind + '_rate_mode'] == 'auto' and not self.bulk_id.rate_per_rack:
                values['price_unit'] = price + existing._rm_fastening_charge()
            existing.write(values)
        else:
            SaleLine.create({
                'order_id': order.id, 'product_id': product.id, 'person_id': person.id, 'rack_type': kind,
                'product_uom_qty': qty, 'price_unit': price, 'rm_bulk_line_id': self.id, 'name': name,
            })

    def _compute_acquisition_changes(self):
        for row in self:
            sold = row.sale_line_ids.filtered(lambda line: line.state in ('draft', 'sent') and not line.rm_cancelled)
            staged = row.prepared_rack_ids
            row.acquisition_changes = row.bulk_id._acquisition_changes(list(sold) + list(staged),
                index={**sold._bulk_award_index(), **staged._bulk_award_index()})

    def action_preview_acquisitions(self):
        self.ensure_one()
        self.check_access('write')
        self.bulk_id._lock_draft()
        return {'type': 'ir.actions.act_window', 'name': _('Refresh from Acquisitions'), 'res_model': self._name,
                'res_id': self.id, 'views': [(self.env.ref('ribbon_medal.view_rm_bulk_line_refresh_preview').id, 'form')],
                'target': 'new'}

    def action_refresh_acquisitions(self):
        self.ensure_one()
        self.check_access('write')
        self.bulk_id._lock_draft()
        self.bulk_id._refresh_acquisitions(self)
        return {'type': 'ir.actions.client', 'tag': 'soft_reload'}

    def action_open_rack_line(self):
        self.ensure_one()
        self.check_access('read')
        self.sale_line_id.check_access('read')
        if len(self.sale_line_ids) == 1:
            return self.sale_line_id.action_rm_open()
        return {'type': 'ir.actions.act_window', 'name': _('Prepared Racks'), 'res_model': 'sale.order.line',
                'view_mode': 'list,form', 'domain': [('id', 'in', self.sale_line_ids.ids)],
                'context': {'create': False}}


class SaleOrder(models.Model):
    _inherit = 'sale.order'

    rm_split_bulk_id = fields.Many2one('rm.bulk.order', copy=False, readonly=True, check_company=True, index=True, ondelete='restrict')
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
                raise UserError(_('Run Prepare Rack Lines and resolve any quantity review before confirming.'))
            if bulk.line_ids.filtered(lambda row: row.sale_line_ids and (row.issue or row.rack_issues)):
                raise UserError(_('Resolve the acquisition refresh issues before confirming this quotation.'))
            bulk._apply_point_rates()
        for bulk in self.rm_split_bulk_id.sorted('id'):
            bulk._lock_draft()
            lines = self.filtered(lambda order: order.rm_split_bulk_id == bulk).order_line.filtered('rm_bulk_line_id')
            if any(line.rack_type in (line.rm_bulk_line_id.rack_issues or {}) for line in lines if not line.rm_cancelled):
                raise UserError(_('Resolve the acquisition refresh issues on this quotation before confirming.'))
            bulk._apply_point_rates(lines=lines.filtered(lambda line: not line.rm_cancelled))
        return super().action_confirm()

    def action_rm_open_split_quote(self):
        self.ensure_one()
        self.check_access('read')
        if self.state in ('draft', 'sent') and not self.locked and self.has_access('write'):
            self.rm_split_bulk_id._lock_draft()
            self.rm_split_bulk_id._apply_point_rates(strict=False, lines=self.order_line.filtered('rm_bulk_line_id'))
        return {'type': 'ir.actions.act_window', 'res_model': self._name, 'res_id': self.id,
                'view_mode': 'form', 'target': 'current'}

    def action_rm_bulk_order(self):
        self.ensure_one()
        self.check_access('read')
        Bulk = self.env['rm.bulk.order']
        bulk = self.rm_split_bulk_id or Bulk.search([('sale_order_id', '=', self.id)], limit=1)
        if not bulk:
            self.check_access('write')
            bulk = Bulk.create({'name': _('Bulk Order / %s', self.name), 'sale_order_id': self.id,
                                'partner_id': self.partner_id.id, 'company_id': self.company_id.id})
        return bulk._open()


class SaleOrderLine(models.Model):
    _inherit = 'sale.order.line'

    rm_bulk_attachment_plan = fields.Json(copy=False, readonly=True)
    rm_bulk_line_id = fields.Many2one('rm.bulk.order.line', copy=False, readonly=True,
        check_company=True, index=True, ondelete='restrict')

    _sql_constraints = [
        ('unique_bulk_row_kind', 'unique(rm_bulk_line_id, rack_type)', 'This person already has a line for this rack type.'),
    ]

    @api.constrains('rm_bulk_line_id', 'order_id', 'person_id', 'rack_type')
    def _check_rm_bulk_line(self):
        for line in self:
            row = line.rm_bulk_line_id
            if row and (line.rack_type not in QUANTITY_FIELDS or (line.order_id != row.bulk_id.sale_order_id and (
                            line.order_id.rm_split_bulk_id != row.bulk_id or line.order_id.rm_bulk_rack_type != line.rack_type))
                        or line.person_id != row.person_id or row.excluded):
                raise ValidationError(_('A bulk quotation line must use a rack type and the person of its source row.'))

    def write(self, vals):
        if 'rm_bulk_line_id' in vals:
            raise AccessError(_('Bulk links are assigned when preparing quotation lines.'))
        return super().write(vals)

    def _bulk_design_key(self):
        self.ensure_one()
        return self.rack_type, self.rm_snapshot.get('base_product', self.product_id.id) if self.rm_snapshot else self.product_id.id

    def _bulk_award_index(self):
        return _rack_award_index(self)

    def _bulk_point_price(self, award_ids, rates, strict):
        self.ensure_one()
        deposits = self._rm_deposit_quantities() if self.rack_type != 'ribbon' else {}
        amount = _rack_point_price(self, award_ids, rates, strict, deposits)
        if amount is None:
            return None
        options = self.rm_backing_id | self.rm_pin_id
        return amount + self._rm_fastening_charge() + self.company_id.currency_id._convert(sum(options.mapped('price_extra')),
            self.currency_id, self.company_id, fields.Date.to_date(self.order_id.date_order), round=False)

    def _apply_rack_person(self):
        super()._apply_rack_person()
        bulk = self.rm_bulk_line_id.bulk_id
        if bulk and self.rack_type and bulk[self.rack_type + '_rate_mode'] != 'auto':
            rates = {rate._rate_key(): rate for rate in bulk.rate_ids}
            index = _eligible_index(self.env, self._bulk_award_index())
            price = self._bulk_point_price(index.get(self._bulk_design_key(), ()), rates, False)
            if price is not None:
                self.price_unit = price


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
        ('unique_type_per_row', 'unique(rm_bulk_line_id, rack_type)', 'This rack type is already prepared for the person.'),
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


class BulkAwardRate(models.Model):
    _name = 'rm.bulk.order.rate'
    _description = 'Bulk Order Award Rate'
    _order = 'rack_type, award_id'

    bulk_id = fields.Many2one('rm.bulk.order', required=True, ondelete='cascade', index=True)
    company_id = fields.Many2one(related='bulk_id.company_id', store=True)
    currency_id = fields.Many2one(related='bulk_id.currency_id')
    rack_type = fields.Selection(RACK_TYPES, required=True)
    award_id = fields.Many2one('rm.prb', ondelete='restrict')
    attachment_product_id = fields.Many2one('product.template', string='Attachment', ondelete='restrict')
    individual_rate_set = fields.Boolean(string='Rate Set')
    individual_rate = fields.Float(string='Individual Rate', digits=(16, 6))
    rate = fields.Float(compute='_compute_rate', string='Rate', digits=(16, 6))
    points = fields.Float(compute='_compute_rate')
    amount = fields.Monetary(compute='_compute_rate')

    _sql_constraints = [
        ('unique_award_rate', 'unique(bulk_id, rack_type, award_id)', 'This award already has a rate for this rack type.'),
        ('unique_attachment_rate', 'unique(bulk_id, rack_type, attachment_product_id)', 'This attachment already has a rate for this rack type.'),
        ('rate_subject', 'CHECK ((award_id IS NULL) <> (attachment_product_id IS NULL))', 'Choose one award or attachment.'),
    ]

    rate_enabled = fields.Boolean(compute='_compute_rate_enabled')

    @api.depends('rack_type', 'award_id.rm_ribbon_enabled', 'award_id.rm_medal_enabled')
    def _compute_rate_enabled(self):
        for entry in self:
            entry.rate_enabled = not entry.award_id or entry.award_id._rm_rate_enabled(entry.rack_type)

    def _rate_key(self):
        self.ensure_one()
        if self.attachment_product_id:
            return self.rack_type, 'attachment', self.attachment_product_id.id
        return self.rack_type, 'award', self.award_id.id

    deposit_amount = fields.Monetary(compute='_compute_rate', string='Deposit deduction')

    @api.depends('rate_enabled', 'attachment_product_id', 'award_id.rm_ribbon_rate', 'award_id.rm_tunic_rate',
                 'award_id.rm_mini_rate', 'award_id.rm_tunic_deduction', 'award_id.rm_mini_deduction',
                 'individual_rate', 'individual_rate_set', 'bulk_id.line_ids.sale_line_ids.product_id',
                 'bulk_id.line_ids.sale_line_ids.product_uom_qty', 'bulk_id.line_ids.sale_line_ids.state',
                 'bulk_id.line_ids.sale_line_ids.rm_cancelled', 'bulk_id.line_ids.sale_line_ids.rm_snapshot',
                 'bulk_id.ribbon_rate_mode', 'bulk_id.tunic_medal_rate_mode', 'bulk_id.meskit_medal_rate_mode',
                 'bulk_id.ribbon_average_rate', 'bulk_id.tunic_medal_average_rate', 'bulk_id.meskit_medal_average_rate',
                 'bulk_id.currency_id', 'bulk_id.sale_order_id', 'bulk_id.line_ids.excluded',
                 'bulk_id.line_ids.prepared_rack_ids.product_id', 'bulk_id.line_ids.prepared_rack_ids.product_uom_qty',
                 'bulk_id.line_ids.pending_quantity_types', 'bulk_id.line_ids.sale_line_ids.deposited_award_quantities',
                 'bulk_id.ribbon_attachment_average_rate', 'bulk_id.tunic_medal_attachment_average_rate',
                 'bulk_id.meskit_medal_attachment_average_rate',
                 'bulk_id.line_ids.prepared_rack_ids.rm_bulk_attachment_plan',
                 'bulk_id.line_ids.sale_line_ids.rm_bulk_attachment_plan')
    def _compute_rate(self):
        for bulk, entries in self.grouped('bulk_id').items():
            counts = Counter()
            supplied = Counter()
            devices = self.env['rm.attachment'].with_context(active_test=False).with_company(bulk.company_id).search(
                [('device_product_tmpl_id', 'in', entries.attachment_product_id.ids)]) if entries.attachment_product_id else []
            device_rates = {device.device_product_tmpl_id.id: device.rm_device_rate for device in devices}
            include_attachments = bool(entries.attachment_product_id)
            for lines in bulk._pricing_sets():
                index = _eligible_index(self.env, lines._bulk_award_index())
                for line in lines:
                    award_ids = index.get(line._bulk_design_key(), ())
                    for award_id in award_ids:
                        counts[line.rack_type, 'award', award_id] += line.product_uom_qty
                    deposits = line._rm_deposit_quantities() if line._name == 'sale.order.line' else {}
                    for key, qty in deposits.items():
                        supplied[line.rack_type, key] += qty
                    if include_attachments:
                        for product, qty in _rack_attachments(line, award_ids, deposits).items():
                            counts[line.rack_type, 'attachment', product.id] += qty
            for entry in entries:
                kind = entry.rack_type
                mode = bulk[kind + '_rate_mode']
                if not entry.rate_enabled:
                    entry.points = entry.rate = entry.deposit_amount = entry.amount = 0.0
                    continue
                entry.points = counts[entry._rate_key()]
                if mode == 'individual':
                    entry.rate = entry.individual_rate
                elif mode == 'average':
                    entry.rate = bulk[kind + ('_attachment_average_rate' if entry.attachment_product_id else '_average_rate')]
                else:
                    award = entry.award_id.with_company(bulk.company_id)
                    attachment = entry.attachment_product_id.with_company(bulk.company_id)
                    amount = device_rates.get(attachment.id, 0.0) if attachment else award._rack_component_price(kind)
                    entry.rate = bulk.company_id.currency_id._convert(amount, bulk.currency_id, bulk.company_id,
                        fields.Date.to_date(bulk.sale_order_id.date_order) or fields.Date.context_today(bulk), round=False)
                deposited = supplied[kind, entry.award_id.id]
                entry.deposit_amount = 0
                if deposited and kind != 'ribbon':
                    deduction = entry.award_id.with_company(bulk.company_id)._rm_deposit_rate(kind)
                    deduction = bulk.company_id.currency_id._convert(deduction, bulk.currency_id, bulk.company_id,
                        fields.Date.to_date(bulk.sale_order_id.date_order) or fields.Date.context_today(bulk), round=False)
                    entry.deposit_amount = min(entry.points, deposited) * min(deduction, entry.rate)
                entry.amount = entry.points * entry.rate - entry.deposit_amount

    @api.model_create_multi
    def create(self, vals_list):
        raise AccessError(_('Award rates are generated from the prepared racks.'))

    @api.model
    def _create_award_rates(self, vals_list):
        return super().create(vals_list)

    def write(self, vals):
        if set(vals) - {'individual_rate', 'individual_rate_set'}:
            raise AccessError(_('Only the individual rate can be edited.'))
        if 'individual_rate' in vals and (not isfinite(vals['individual_rate']) or vals['individual_rate'] < 0):
            raise ValidationError(_('Enter a finite, nonnegative individual rate.'))
        bulks = self.bulk_id.sorted('id')
        for bulk in bulks:
            bulk._lock_draft()
        if any(not rate.rate_enabled for rate in self):
            raise UserError(_('This award type is inactive. The previous rate is preserved.'))
        if any(rate.bulk_id[rate.rack_type + '_rate_mode'] != 'individual' for rate in self):
            raise UserError(_('Choose Individual mode before editing award rates.'))
        vals = dict(vals)
        if 'individual_rate' in vals:
            vals.setdefault('individual_rate_set', True)
        result = super().write(vals)
        if {'individual_rate', 'individual_rate_set'} & vals.keys():
            for bulk in bulks:
                bulk._apply_point_rates(strict=False)
        return result


class BulkMatchContact(models.Model):
    _inherit = 'res.partner'

    rm_bulk_bp_key = fields.Char(compute='_compute_rm_bulk_match_keys', store=True, index=True)
    rm_bulk_mobile_key = fields.Char(compute='_compute_rm_bulk_match_keys', store=True, index=True)

    @api.depends('id_number', 'mobile')
    def _compute_rm_bulk_match_keys(self):
        for contact in self:
            contact.rm_bulk_bp_key = _identifier(contact.id_number) or False
            contact.rm_bulk_mobile_key = _mobile_key(contact.mobile) or False

    def action_rm_open_match_contact(self):
        self.ensure_one()
        self.check_access('read')
        return {'type': 'ir.actions.act_window', 'name': _('Contact'), 'res_model': 'res.partner',
                'res_id': self.id, 'view_mode': 'form', 'target': 'new'}


class BulkQuotationPreview(models.TransientModel):
    _name = 'rm.bulk.quote.preview'
    _description = 'Review Bulk Quotations'

    bulk_id = fields.Many2one('rm.bulk.order', required=True, readonly=True)
    summary = fields.Text(compute='_compute_preview')
    can_create = fields.Boolean(compute='_compute_preview')

    def _compute_preview(self):
        for wizard in self:
            ready, blocked = wizard.bulk_id._quotation_items()
            counts = Counter(ready.mapped('rack_type'))
            wizard.summary = '\n'.join(_('%(kind)s — %(ready)s ready, %(blocked)s to review',
                kind=_(label), ready=counts[kind], blocked=blocked[kind]) for kind, label in RACK_TYPES)
            wizard.can_create = bool(ready) and not wizard.bulk_id.prepare_cursor

    def action_create_ready(self):
        self.ensure_one()
        return self.bulk_id._create_ready_quotations()
