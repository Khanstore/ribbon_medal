from collections import Counter
from datetime import datetime, time, timedelta

import pytz
from odoo import api, fields, models
from odoo.exceptions import AccessError, UserError

from ..tools.planning import intent, leaves, queue_day, shortfall, work_date

MANAGER = 'ribbon_medal.group_ribbon_medal_manager'
TOPICS = [
    ('deliver', 'Pending deliveries'),
    ('plan', 'Production priority'),
    ('history', 'Customer history'),
    ('duplicate', 'Check BP and mobile'),
    ('awards', 'Review ribbon differences'),
    ('stock', 'Low stock'),
    ('forecast', 'Material forecast'),
    ('margin', 'Estimated margin'),
]


class Insights(models.TransientModel):
    _name = 'rm.insights'
    _description = 'Rack operations assistant'
    question = fields.Char()
    topic = fields.Selection(TOPICS, default='deliver', required=True)
    person_id = fields.Many2one('res.partner', string='Customer or wearer')
    bulk_id = fields.Many2one('rm.bulk.order', string='Bulk order')
    warehouse_id = fields.Many2one('stock.warehouse')
    capacity = fields.Integer(default=20, string='Racks per day')
    schedule = fields.Selection(
        [
            ('daily', 'Open every day'),
            ('fri', 'Closed Friday'),
            ('fri_sat', 'Closed Friday and Saturday'),
            ('sun', 'Closed Sunday'),
        ],
        default='daily',
        required=True,
        string='Workshop schedule',
    )
    labour = fields.Float(
        string='Labour per rack',
        default=0.0,
        help='Optional estimate in company currency for each rack. No accounting entries are created.',
    )
    horizon = fields.Integer(default=30, string='Forecast days')
    days = fields.Integer(default=30, string='Past days')
    answer = fields.Text(readonly=True)

    @api.onchange('question')
    def _suggest(self):
        if self.question:
            self.topic = intent(self.question) or self.topic
            if 'today' in self.question.lower() or 'আজ' in self.question:
                self.days = 1
            elif 'last month' in self.question.lower() or 'গত মাস' in self.question:
                self.days = 30

    @api.onchange(
        'topic',
        'person_id',
        'bulk_id',
        'days',
        'capacity',
        'schedule',
        'labour',
        'warehouse_id',
        'horizon',
        'question',
    )
    def _clear_answer(self):
        self.answer = False

    def _report(self):
        self.ensure_one()
        self.check_access('read')
        user = self.env.user
        company = self.env.company
        if not user.has_group('ribbon_medal.group_rm_sales'):
            raise AccessError('Rack Sales access required.')
        topic = self.topic
        if self.question and intent(self.question) != topic:
            raise UserError('Use a supported question or clear the question and select a topic.')
        if topic in ('margin', 'forecast', 'stock') and not user.has_group(MANAGER):
            raise AccessError('A Ribbon Medal manager is required for costs and inventory.')
        p = self.person_id
        if topic in ('history', 'duplicate', 'awards') and not p:
            raise UserError('Choose the customer or wearer first.')
        if p and topic in ('history', 'duplicate', 'awards'):
            p.check_access('read')
            if p.company_id and p.company_id != company:
                raise UserError('Select a contact in the active company.')
        if topic == 'duplicate':
            keys = []
            for key in ('rm_bulk_bp_key', 'rm_bulk_mobile_key'):
                if p[key]:
                    keys.append((key, '=', p[key]))
            if not keys:
                raise UserError('This contact has no searchable BP or normalized mobile.')
            people = self.env['res.partner'].search(
                [('company_id', 'in', [False, company.id]), ('is_company', '=', False), ('id', '!=', p.id)]
                + (['|'] if len(keys) > 1 else [])
                + keys
            )
            return people, ['%s other contacts. Verify identities before editing.' % len(people)] + [
                '%s · %s'
                % (
                    r.display_name,
                    ' + '.join('BP' if k.endswith('bp_key') else 'Mobile' for k, _, v in keys if r[k] == v),
                )
                for r in people[:50]
            ]
        if topic in ('stock', 'forecast'):
            return self._materials(company)
        domain = [
            ('company_id', '=', company.id),
            ('state', '=', 'sale'),
            ('rack_type', '!=', False),
            ('rm_cancelled', '=', False),
        ]
        if topic in ('history', 'awards'):
            domain += (
                ['|', ('person_id', '=', p.id), ('order_id.partner_id', '=', p.id)]
                if topic == 'history'
                else [('person_id', '=', p.id), ('rack_type', '=', 'ribbon')]
            )
        if topic in ('plan', 'deliver'):
            domain += [
                (
                    'rm_status',
                    'in',
                    ['pending', 'partial', 'production', 'waiting_stock', 'reserved', 'ready']
                    if topic == 'deliver'
                    else ['pending', 'partial', 'production'],
                ),
            ]
            if topic == 'plan':
                domain += [('rm_supply_mode', '!=', 'stock')]
        if topic == 'margin':
            if self.bulk_id:
                self.bulk_id.check_access('read')
                if self.bulk_id.company_id != company:
                    raise UserError('Choose a bulk order in the active company.')
                domain += [('rm_bulk_line_id.bulk_id', '=', self.bulk_id.id)]
            else:
                if not 1 <= self.days <= 366:
                    raise UserError('Choose 1 to 366 days.')
                today = fields.Date.context_today(self)
                tz = pytz.timezone(user.tz or 'UTC')

                def midnight(d):
                    return (
                        tz.localize(datetime.combine(d, time.min)).astimezone(pytz.UTC).replace(tzinfo=None)
                    )

                if 'last month' in (self.question or '').lower() or 'গত মাস' in (self.question or ''):
                    end = today.replace(day=1)
                    start = (end - timedelta(days=1)).replace(day=1)
                else:
                    start, end = today - timedelta(days=self.days - 1), today + timedelta(days=1)
                domain += [
                    ('order_id.date_order', '>=', midnight(start)),
                    ('order_id.date_order', '<', midnight(end)),
                ]
        lines = self.env['sale.order.line'].search(domain, order='id desc')
        lines.order_id.check_access('read')
        if topic == 'margin':
            return self._margin(lines, company)
        if topic == 'awards':
            last = lines.filtered('rm_snapshot').sorted(
                lambda l: (l.order_id.date_order, l.id), reverse=True
            )[:1]
            if not last:
                return p, ['No confirmed ribbon snapshot to compare.']
            current = Counter(
                r.award_id.ribbon_id.display_name or r.award_id.display_name
                for r in p.rack_ledger_ids
                if r.is_ribbon
            )
            old = Counter(last.rm_snapshot.get('ribbons', []))
            show = lambda c: ', '.join('%s × %s' % item for item in c.items()) or 'none'
            return p, [
                'Compare current ledger with ' + last.order_id.name,
                'Only in current ledger · ' + show(current - old),
                'Only in previous rack · ' + show(old - current),
                'Custom layouts and renamed awards may explain differences. Verify before changing awards.',
            ]
        orders = lines.order_id
        summary = ['%s orders · %g rack units' % (len(orders), sum(lines.mapped('product_uom_qty')))]
        if topic == 'history':
            if p.is_person:
                summary.append(p._rm_pattern(company)[2])
            return orders, summary + [
                '%s · %s · %s · %g %s'
                % (o.name, o.date_order.date(), o.rm_control_stage, o.amount_total, o.currency_id.name)
                for o in orders.sorted('date_order', reverse=True)[:40]
            ] + ['Totals cover the entire order.']
        if topic == 'plan' and self.capacity < 1:
            raise UserError('Enter a positive daily capacity.')
        batches = lines.grouped('order_id')
        units = 0
        today = fields.Date.context_today(self)
        if topic == 'plan':
            schedule_label = dict(self._fields['schedule'].selection)[self.schedule]
            summary.append(
                '%s · %d racks per working day. Includes full quantities of open lines. Check holidays and materials.'
                % (schedule_label, self.capacity)
            )
            available = self.capacity if work_date(today, 0, self.schedule) == today else 0
            summary.append(
                'Today’s suggested workload · %g racks' % min(available, sum(lines.mapped('product_uom_qty')))
            )
        for o in orders.sorted(lambda x: (x.commitment_date or datetime.max, x.id))[:80]:
            count = sum(batches[o].mapped('product_uom_qty'))
            units += count
            due = (
                fields.Datetime.context_timestamp(self, o.commitment_date).date()
                if o.commitment_date
                else None
            )
            msg = '%s · %g · due %s' % (o.name, count, due or 'unset')
            if topic == 'plan':
                eta = work_date(today, queue_day(units, self.capacity), self.schedule)
                msg += ' · estimated ready %s' % eta + (' · AT RISK' if due and due < eta else '')
            summary.append(msg)
        return orders, summary + ['First 80 orders by promised date. Open records for the full list.']

    def _materials(self, company):
        wh = self.warehouse_id
        wh.check_access('read')
        if not wh or wh.company_id != company or not 1 <= self.horizon <= 365:
            raise UserError('Choose an active-company warehouse and 1 to 365 days.')
        domain = [
            ('company_id', '=', company.id),
            ('location_id', 'child_of', wh.lot_stock_id.id),
            ('raw_material_production_id', '!=', False),
            '|',
            ('raw_material_production_id.rm_order_line_id', '!=', False),
            ('raw_material_production_id.rm_batch_line_ids', '!=', False),
        ]
        moves = self.env['stock.move'].search(
            domain + [('state', '=', 'done'), ('date', '>=', fields.Datetime.now() - timedelta(days=30))]
        )
        used = Counter()
        for m in moves:
            used[m.product_id.id] += m.product_uom._compute_quantity(
                m.quantity, m.product_id.uom_id, round=False
            )
        products = (
            self.env['product.product']
            .with_context(warehouse=wh.id, location=wh.lot_stock_id.id)
            .search(
                [
                    ('company_id', 'in', [False, company.id]),
                    ('is_storable', '=', True),
                    '|',
                    ('id', 'in', list(used)),
                    ('rm_low_stock_min', '>', 0),
                ]
            )
        )
        rows = []
        ids = []
        for product in products:
            free = product.free_qty
            minimum = product.rm_low_stock_min
            expected, gap = shortfall(free, minimum, used[product.id], self.horizon)
            if (self.topic == 'forecast' and gap > 0) or (
                self.topic == 'stock' and (free <= 0 or free < minimum)
            ):
                ids.append(product.id)
                msg = '%s · free %.2f · minimum %.2f %s' % (
                    product.display_name,
                    free,
                    minimum,
                    product.uom_id.name,
                )
                if self.topic == 'forecast':
                    msg += ' · expected use %.2f · gap %.2f' % (expected, gap)
                rows.append(msg)
        return products.browse(ids), [
            '%s flagged products · %s' % (len(ids), wh.name),
            'Uses 30 days of completed rack MO consumption and products with configured minimums. Forecast excludes future receipts.',
        ] + rows[:80]

    def _margin(self, lines, company):
        if self.labour < 0:
            raise UserError('Labour per rack cannot be negative.')
        sales = cost = labour = 0
        skip = 0
        rows = []
        known = set()
        for l in lines:
            snap = l.rm_snapshot or {}
            tree = snap.get('tree') or {}
            if not tree.get('children') or snap.get('deposits'):
                skip += 1
                continue
            parts = Counter()
            for pid, qty in leaves(tree, l.product_uom_qty):
                parts[pid] += qty
            rows.append((l, parts))
            known.update(parts)
        products = self.env['product.product'].with_company(company).browse(list(known)).exists()
        prices = {r.id: r.standard_price for r in products}
        result = []
        for l, parts in rows:
            if any(prices.get(i, 0) <= 0 for i in parts):
                skip += 1
                continue
            revenue = l.currency_id._convert(
                l.price_subtotal, company.currency_id, company, l.order_id.date_order.date()
            )
            amount = sum(q * prices[i] for i, q in parts.items())
            sales += revenue
            cost += amount
            wages = self.labour * l.product_uom_qty
            labour += wages
            if len(result) < 50:
                result.append(
                    '%s · %s · %g units · sales %.2f · materials %.2f · labour %.2f · margin %.2f'
                    % (
                        l.order_id.name,
                        l.rack_type,
                        l.product_uom_qty,
                        revenue,
                        amount,
                        wages,
                        revenue - amount - wages,
                    )
                )
        return lines, [
            '%s · estimated margin %.2f · untaxed sales %.2f · components %.2f · labour %.2f at %.2f per rack'
            % (company.currency_id.name, sales - cost - labour, sales, cost, labour, self.labour),
            '%d lines excluded for deposits, missing recipes or missing/zero costs. Uses current component costs and confirmed quantities. Excludes overhead and returns.'
            % skip,
        ] + result

    def action_answer(self):
        records, rows = self._report()
        self.answer = '\n'.join(rows)
        return dict(
            type='ir.actions.act_window',
            res_model=self._name,
            res_id=self.id,
            views=[(False, 'form')],
            target='new',
            name='Rack insights',
        )

    def action_records(self):
        records, _rows = self._report()
        return dict(
            type='ir.actions.act_window',
            name=dict(TOPICS)[self.topic],
            res_model=records._name,
            views=[(False, 'list'), (False, 'form')],
            domain=[('id', 'in', records.ids)],
            target='current',
            context={'create': False},
        )
