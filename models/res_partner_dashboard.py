"""Read-only counter previews and explicit draft-only quotation commands."""
from collections import Counter
from dateutil.relativedelta import relativedelta

from odoo import _, fields, models
from odoo.exceptions import AccessError, UserError
from odoo.tools import format_amount

from ..tools.bulk_order import _rack_attachment_plan
from ..tools.feedback import SALES
from ..tools.production_list import _recipe_signature


class PersonnelDashboard(models.Model):
    _inherit = 'res.partner'

    rm_profile_order_lines = fields.One2many('sale.order.line', 'person_id', readonly=True, groups=SALES,
        domain=[('rack_type', '!=', False), ('rm_cancelled', '=', False), ('state', '!=', 'cancel')])
    rm_profile_exclusions = fields.One2many('rm.excluded.awards', 'person_id', string='Exclusions')
    rm_cap_size = fields.Char('Cap size')
    rm_belt_size = fields.Char('Belt size')
    rm_blood_group = fields.Selection([(s, s) for s in ('A+', 'A-', 'B+', 'B-', 'O+', 'O-', 'AB+', 'AB-')])
    rm_delivery_preference = fields.Selection([('counter', 'Counter'), ('courier', 'Courier'),
                                                ('other', 'Other')], string='Preferred delivery')

    def _rm_profile_check(self, sales=False):
        self.ensure_one()
        self.check_access('read')
        if not self.is_person or (self.company_id and self.company_id != self.env.company):
            raise UserError(_('Open this personnel record in its own company.'))
        if sales and not self.env.user.has_group(SALES):
            raise AccessError(_('Rack Sales access is required.'))

    def action_rm_profile_contact(self):
        self.ensure_one()
        self.check_access('read')
        return dict(type='ir.actions.act_window', res_model='res.partner', res_id=self.id,
                    name=_('Contact'), context={'default_is_person': False}, views=[(self.env.ref('base.view_partner_form').id, 'form')])

    def action_rm_profile(self):
        self._rm_profile_check()
        return dict(type='ir.actions.act_window', res_model='res.partner', res_id=self.id,
                    name=_('Personnel'), context={'default_is_person': True}, views=[(self.env.ref('ribbon_medal.view_rm_profile').id, 'form')])

    def _rm_profile_lines(self):
        return [('person_id', '=', self.id), ('company_id', '=', self.env.company.id),
                ('rack_type', '!=', False), ('rm_cancelled', '=', False), ('state', '!=', 'cancel')]

    def _rm_profile_orders(self, confirmed=False):
        domain = self._rm_profile_lines()
        if confirmed:
            domain = domain + [('state', '=', 'sale')]
        groups = self.env['sale.order.line']._read_group(domain, ['order_id'], [])
        return [order.id for order, in groups]

    def action_rm_profile_history(self, category='orders'):
        self._rm_profile_check(sales=True)
        if category in ('orders', 'confirmed'):
            model, domain = 'sale.order', [('id', 'in', self._rm_profile_orders(category == 'confirmed'))]
        elif category in ('pending', 'delivered'):
            model = 'stock.picking'
            domain = [('company_id', '=', self.env.company.id), ('picking_type_id.code', '=', 'outgoing'),
                      ('state', '=', 'done') if category == 'delivered' else ('state', 'not in', ['done', 'cancel']),
                      ('move_ids', 'any', [('state', '!=', 'cancel'), ('sale_line_id.person_id', '=', self.id),
                                          ('sale_line_id.rack_type', '!=', False)])]
        else:
            raise UserError(_('Unknown list.'))
        return dict(type='ir.actions.act_window', name=_('Rack history'), res_model=model,
                    views=[(False, 'list'), (False, 'form')], domain=domain, context={'create': False})

    def _rm_profile_history(self):
        ids = self._rm_profile_orders()
        orders = self.env['sale.order'].search([('id', 'in', ids)], order='date_order desc, id desc', limit=5)
        lines = self.env['sale.order.line'].search(self._rm_profile_lines() + [('order_id', 'in', orders.ids)])
        grouped = lines.grouped('order_id')
        index = lines._bulk_award_index()
        status = dict(lines._fields['rm_status']._description_selection(self.env))
        history = []
        for order in orders:
            rows = grouped[order]
            history.append(dict(
                id=order.id, name=order.name, date=str(fields.Datetime.context_timestamp(self, order.date_order).date()),
                types=', '.join(dict.fromkeys(self.env['sale.order']._get_rack_kind_config()[r.rack_type]['label']
                                              for r in rows)),
                points=sum(len(index.get(r._bulk_design_key(), [])) * r.product_uom_qty for r in rows),
                amount=format_amount(self.env, sum(rows.mapped('price_subtotal')), order.currency_id),
                status=', '.join(dict.fromkeys(status.get(r.rm_status, '') for r in rows))
                if order.state == 'sale' else _('Quotation')))
        counts = {category: self.env['stock.picking'].search_count(
            self.action_rm_profile_history(category)['domain']) for category in ('pending', 'delivered')}
        counts['orders'] = len(self._rm_profile_orders(confirmed=True))
        return history, counts

    def _rm_standard_comparison(self, kind, cache, selected):
        """Render entitlement without changing custom flags, products or a stored order."""
        if kind == 'ribbon':
            layout = self._ribbon_acquisition_layout(rack_cache=cache, standard=True)
            rows = [self.env['rm.prb'].browse([entry.award_id.id for entry in group]) for group in layout]
            devices = [[entry.attachment_id or entry.award_id.attachment_id for entry in group] for group in layout]
            entries = [item for group in layout for item in group]
            image = self.env['rm.rack.product']._rm_render_rack_image(rows, devices) if rows else False
            price_field = 'ribbon_list_price'
        else:
            large = kind == 'tunic_medal'
            flag = 'add_to_big_medal' if large else 'add_to_mini_medal'
            entries = self.rack_ledger_ids.filtered(lambda r: r.is_medal and r[flag] and r.award_id)
            entries = entries.sorted(key=lambda row: row.sequence, reverse=True)
            medals = self.env['rm.prb'].browse([row.award_id.id for row in entries])
            image = self.env['rm.medal.rack']._rm_render_rack_image(medals[::-1]) if medals else False
            price_field = 'medal_list_price' if large else 'meskit_list_price'
        amount = sum(entry[price_field] + entry.attachment_list_price for entry in entries)
        baseline = Counter(entry.award_id.id for entry in entries)
        current = Counter(award.id for award in selected)
        names = {entry.award_id.id: entry.award_id.name for entry in entries}
        names.update({award.id: award.name for award in selected})
        return dict(points=len(entries), price=format_amount(self.env, amount, self.env.company.currency_id),
                    names=[row.award_id.name for row in entries], image=image.decode('ascii') if image else '',
                    added=[names[i] for i in (current - baseline).elements()],
                    removed=[names[i] for i in (baseline - current).elements()])

    def _rm_profile_card(self, kind, label, warehouse, previous, sales, cache):
        ribbon = kind == 'ribbon'
        if ribbon:
            layout = self._ribbon_acquisition_layout(rack_cache=cache)
            rows = [self.env['rm.prb'].browse([entry.award_id.id for entry in group]) for group in layout]
            devices = [[entry.attachment_id or entry.award_id.attachment_id for entry in group] for group in layout]
            awards = [a for row in rows for a in row]
            Row = self.env['rm.rack.line']
            Rack = self.env['rm.rack.product']
            keys = [Row._key_for_award_ids(row.ids) for row in rows]
            found = {r.identity_key: r.id for r in Row.search([('identity_key', 'in', keys)])} if keys else {}
            key = Rack._key_for_line_ids([found[k] for k in keys]) if keys and all(k in found for k in keys) else ''
            image = Rack._rm_render_rack_image(rows, devices) if rows else False
        else:
            size = 'l' if kind == 'tunic_medal' else 's'
            awards = self._get_medal_rack_awards(size, rack_cache=cache)
            Rack = self.env['rm.medal.rack']
            key = self.env['rm.medal.part']._key_for_award_ids(awards.ids, size) if awards else ''
            pixels = ('medals', tuple(awards.ids))
            if pixels not in cache:
                cache[pixels] = Rack._rm_render_rack_image(awards[::-1]) if awards else False
            image = cache[pixels]
        ids = [award.id for award in awards]
        price = format_amount(self.env, self._rack_price(kind), self.env.company.currency_id)
        card = dict(kind=kind, label=label, price=price, points=len(ids), rows=len(rows) if ribbon else 0,
                    image=image.decode('ascii') if image else '', stock=None, pending=None, previous=None,
                    names=[a.name for a in awards], added=[], removed=[])
        if ids and (self._custom_ribbon_rows() if ribbon else self._custom_medal_rows(size)):
            card['standard'] = self._rm_standard_comparison(kind, cache, awards)
        if not sales:
            return card
        base = Rack.search([('identity_key', '=', key)], limit=1).product_id if key else False
        if ids and warehouse:
            try:
                product = False
                if base:
                    probe = self.env['sale.order.line'].new({
                        'company_id': self.env.company.id, 'person_id': self.id, 'product_id': base.id,
                        'rack_type': kind, 'product_uom_qty': 1, 'rm_fastening_type': 'pin' if ribbon else False,
                    })
                    product = probe._rm_design(preview=True)
                    if ribbon:
                        try:
                            alt = probe._rm_fit_probe(True)._rm_design(preview=True, for_stock=True)
                            alt_product = self.env['product.product'].browse(alt['product'])
                            card['velcro'] = max(0, alt_product.with_context(
                                location=warehouse.lot_stock_id.id).free_qty) if alt_product else 0
                        except (AccessError, UserError):
                            card['velcro'] = None
                card['stock'] = card['pending'] = 0
                if product:
                    location = warehouse.lot_stock_id
                    card['stock'] = max(0, product.with_context(location=location.id).free_qty)
                    pending = self.env['mrp.production'].search([
                        ('company_id', '=', self.env.company.id), ('product_id', '=', product.id),
                        ('location_dest_id', 'child_of', location.id),
                        ('state', 'in', ['confirmed', 'progress', 'to_close'])])
                    card['pending'] = sum(mo.product_uom_id._compute_quantity(
                        max(0, mo.product_qty - mo.qty_produced), product.uom_id, round=False) for mo in pending)
            except (AccessError, UserError) as error:
                card.update(stock=None, pending=None, warning=str(error))
        if previous:
            old = previous._bulk_award_index().get(previous._bulk_design_key(), [])
            prior = self.env['rm.prb'].browse(list(old)).exists()
            names = {a.id: a.name for a in prior}
            card['added'] = [self.env['rm.prb'].browse(i).name for i in (Counter(ids) - Counter(old)).elements()]
            card['removed'] = [names.get(i, '?') for i in (Counter(old) - Counter(ids)).elements()]
            card['previous'] = dict(line=previous.id, order=previous.order_id.name,
                                    date=str(fields.Datetime.context_timestamp(self, previous.order_id.date_order).date()),
                                    fastening=previous.rm_fastening_type or '',
                                    image=previous.product_id.id, points=len(old),
                                    names=[names.get(i, '?') for i in old],
                                    price=format_amount(self.env, previous.price_unit, previous.currency_id))
        return card

    def rm_profile_data(self):
        self._rm_profile_check()
        sales = self.env.user.has_group(SALES)
        ledger = self.rack_ledger_ids
        counts = dict(acquired=len(ledger), awards=len(self.personal_award_ledger_ids),
                      missions=len(self.mission_ledger_ids))
        history, warehouse = [], False
        if sales:
            history, totals = self._rm_profile_history()
            counts.update(totals)
            warehouse = self.env['stock.warehouse'].search([('company_id', '=', self.env.company.id)],
                                                           order='id', limit=1)
        cards = []
        cache = {'ledger': {self._rm_eligibility_key(): ledger}}
        for kind, config in self.env['sale.order']._get_rack_kind_config().items():
            previous = sales and self.env['sale.order.line'].search(
                self._rm_profile_lines() + [('rack_type', '=', kind), ('state', '=', 'sale')],
                order='order_date desc, id desc', limit=1)
            try:
                cards.append(self._rm_profile_card(kind, config['label'], warehouse, previous, sales, cache))
            except (AccessError, UserError) as error:
                cards.append(dict(kind=kind, label=config['label'], error=str(error)))
        timeline = []
        if self.service_confirmation_date and self.force_id:
            rules = self.env['rm.prb'].search([('rule_category_id.name', '=', 'seniority'),
                ('force_id', '=', self.force_id.id), ('service_age', '>', 0)], order='service_age, id')
            earned = set(ledger.award_id.ids)
            excluded = set(self.env['rm.excluded.awards'].search([('person_id', '=', self.id)]).decoration_name.ids)
            for rule in rules:
                if rule.ribbon_id.id in excluded or rule.medal_id.id in excluded:
                    continue
                date = self.service_confirmation_date + relativedelta(years=rule.service_age)
                if rule.id in earned or (date > fields.Date.today() and
                                         (not self.retirement_date or date <= self.retirement_date)):
                    timeline.append(dict(name=rule.name, date=str(date), earned=rule.id in earned))
        return dict(counts=counts, cards=cards, history=history, sales=sales, timeline=timeline,
                    warehouse=warehouse.display_name if warehouse else '')

    def action_rm_profile_quote(self, kinds, previous_id=False):
        """Build one draft for the selected types. Recheck the old variant before repeating it."""
        self._rm_profile_check(sales=True)
        Line = self.env['sale.order.line']
        Line._rm_require_role('sales')
        config = self.env['sale.order']._get_rack_kind_config()
        if (not isinstance(kinds, list) or not kinds or not all(isinstance(k, str) and k in config for k in kinds)
                or len(set(kinds)) != len(kinds) or (previous_id and len(kinds) != 1)):
            raise UserError(_('Choose one or more different rack types.'))
        if previous_id is not False and (type(previous_id) is not int or previous_id <= 0):
            raise UserError(_('Invalid rack reference.'))
        order = self.env['sale.order'].create({'partner_id': self.id, 'person_id': self.id})
        for kind in kinds:
            vals = dict(order_id=order.id, person_id=self.id, rack_type=kind, product_uom_qty=1,
                        rm_fastening_type='pin' if kind == 'ribbon' else False)
            if not previous_id:
                product = self._resolve_rack_variant(kind)
                if not product:
                    raise UserError(_('No eligible design for %s.') % config[kind]['label'])
                line = Line.create(dict(vals, product_id=product.id))
                line._apply_rack_person()
            else:
                source = Line.search(self._rm_profile_lines() + [
                    ('id', '=', previous_id), ('state', '=', 'sale'), ('rack_type', '=', kind)], limit=1)
                if not source or not source.rm_snapshot or not source.rm_snapshot.get('base_product'):
                    raise UserError(_('This previous design is unavailable.'))
                key = source._bulk_design_key()
                ids = source._bulk_award_index().get(key, [])
                if not ids:
                    raise UserError(_('The original rack components are unavailable.'))
                plan = source.rm_bulk_attachment_plan or dict(
                    design=list(key), awards=list(ids), items=_rack_attachment_plan(source, ids))
                planned = Counter()
                for award_id, _device, quantity in plan.get('items', []):
                    if type(quantity) is not int or quantity < 1:
                        raise UserError(_('Review the original attachment quantities.'))
                    planned[award_id] += quantity
                if plan.get('awards') != list(ids) or planned != Counter(ids):
                    raise UserError(_('Review the original attachments before quoting.'))
                vals.update(product_id=key[1], rm_bulk_attachment_plan=plan,
                            rm_backing_id=source.rm_backing_id.id, rm_pin_id=source.rm_pin_id.id,
                            **source._rm_fastening_defaults())
                line = Line.create(vals)
                check = line._rm_design(preview=True, for_stock=True)
                frozen = source.rm_snapshot.get('tree')
                if (not frozen or check['product'] != source.product_id.id
                        or _recipe_signature(check) != _recipe_signature(frozen)):
                    raise UserError(_('The old design no longer matches the catalogue. Review the current rack.'))
                cost = sum((line.rm_backing_id | line.rm_pin_id).mapped('price_extra'))
                for award_id in ids:
                    award = self.env['rm.prb'].browse(award_id)
                    if not award.active or not award._rm_rate_enabled(kind):
                        raise UserError(_('Review inactive points before repeating this rack.'))
                    cost += award._rack_component_price(kind)
                for _award, template, qty in plan['items']:
                    if template:
                        devices = self.env['rm.attachment'].search([('device_product_tmpl_id', '=', template)])
                        if len(devices) != 1:
                            raise UserError(_('Check the original attachment before repeating the design.'))
                        cost += devices.rm_device_rate * qty
                line.price_unit = order.company_id.currency_id._convert(
                    cost, order.currency_id, order.company_id, fields.Date.to_date(order.date_order),
                    round=False) + line._rm_fastening_charge()
        return dict(type='ir.actions.act_window', name=_('Rack Quotation'), res_model='sale.order',
                    views=[(False, 'form')], res_id=order.id)
