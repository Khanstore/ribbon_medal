from datetime import datetime, time, timedelta

import pytz
from odoo import _, api, fields, models
from odoo.exceptions import AccessError, UserError
from odoo.osv import expression
from odoo.tools import format_amount, format_date

from ..tools.checkout import signature
from ..tools.order_control import STAGES, order_stage, scanned_id
from ..tools.production import RackMaterialShortage


class ControlOrder(models.Model):
    _inherit = 'sale.order'

    rm_control_stage = fields.Selection(STAGES, compute='_compute_control_stage', store=True, index=True)

    @api.depends('state', 'order_line.rack_type', 'order_line.rm_status')
    def _compute_control_stage(self):
        for order in self:
            order.rm_control_stage = order_stage(
                order.state, order.order_line.filtered('rack_type').mapped('rm_status')
            )

    def _rm_code(self):
        self.ensure_one()
        return 'RM-%d' % self.id

    def _rm_scan_url(self):
        return '%s/odoo/action-%d?rm_scan=%s' % (
            self.get_base_url().rstrip('/'),
            self.env.ref('ribbon_medal.action_rm_control').id,
            self._rm_code(),
        )

    def action_rm_control(self):
        self._rm_checked()
        return dict(
            self.env['ir.actions.actions']._for_xml_id('ribbon_medal.action_rm_control'),
            params={'orderId': self.id},
        )

    @api.model
    def _rm_roles(self):
        user = self.env.user
        roles = {k: user.has_group('ribbon_medal.group_rm_' + k) for k in ('sales', 'production', 'delivery')}
        if not any(roles.values()):
            raise AccessError(_('Rack operations access is required.'))
        roles['accounts'] = user.has_group('account.group_account_invoice')
        roles['manager'] = user.has_group('ribbon_medal.group_ribbon_medal_manager')
        roles['local_assistant'] = roles['sales'] and 'rm.local.assistant' in self.env
        return roles

    def _rm_checked(self):
        self.ensure_one()
        roles = self._rm_roles()
        self.check_access('read')
        if not self.exists() or self.company_id not in self.env.companies or not self.rm_control_stage:
            raise UserError(_('This rack order is unavailable in your active companies.'))
        return roles

    def _rm_card(self):
        def date(value):
            return (
                format_date(self.env, fields.Datetime.context_timestamp(self, value).date()) if value else ''
            )

        return dict(
            id=self.id,
            name=self.name,
            customer=self.partner_id.display_name,
            stage=self.rm_control_stage,
            status=dict(STAGES)[self.rm_control_stage],
            date=date(self.date_order),
            due=date(self.commitment_date),
            total=format_amount(self.env, self.amount_total, self.currency_id),
        )

    @api.model
    def rm_control_list(self, query='', tab='all', offset=0):
        roles = self._rm_roles()
        query = query.strip()[:512]
        base = [('company_id', 'in', self.env.companies.ids), ('rm_control_stage', '!=', False)]
        today = fields.Date.context_today(self)
        tz = pytz.timezone(self.env.user.tz or 'UTC')
        start, end = [
            tz.localize(datetime.combine(today + timedelta(days=n), time.min))
            .astimezone(pytz.utc)
            .replace(tzinfo=None)
            for n in (0, 1)
        ]
        active = [('rm_control_stage', 'not in', ['cancel', 'done'])]
        filters = {key: [('rm_control_stage', '=', key)] for key, _label in STAGES}
        filters.update(
            all=[],
            today=[('date_order', '>=', start), ('date_order', '<', end)],
            due=active + [('commitment_date', '>=', start), ('commitment_date', '<', end)],
            late=active + [('commitment_date', '<', start)],
            bulk=['|', ('rm_split_bulk_id', '!=', False), ('order_line.rm_bulk_line_id', '!=', False)],
        )
        if roles['accounts']:
            filters['unpaid'] = [
                (
                    'invoice_ids',
                    'any',
                    [
                        ('state', '=', 'posted'),
                        ('move_type', '=', 'out_invoice'),
                        ('amount_residual', '>', 0),
                    ],
                )
            ]
        if roles['production'] or roles['sales']:
            filters['short'] = active + [
                (
                    'order_line.rm_owned_production_ids.move_raw_ids.state',
                    'in',
                    ['confirmed', 'partially_available'],
                )
            ]
        if tab not in filters:
            raise UserError(_('Unavailable filter.'))
        code = scanned_id(query)
        if query.lower().startswith(('http://', 'https://', 'rm-')) and not code:
            raise UserError(_('Unrecognized rack barcode. Scan the code printed on a rack order.'))
        if query:
            if code:
                domain = base + [('id', '=', code)]
            else:
                exact = base + [('name', '=ilike', query)]
                domain = (
                    exact
                    if self.search_count(exact, limit=1)
                    else base
                    + expression.OR(
                        [
                            [(key, 'ilike', query)]
                            for key in (
                                'name',
                                'partner_id.name',
                                'partner_id.phone',
                                'partner_id.mobile',
                                'partner_id.id_number',
                                'order_line.person_id.id_number',
                                'order_line.person_id.mobile',
                                'order_line.person_id.phone',
                                'order_line.person_id.name',
                            )
                        ]
                    )
                )
        else:
            domain = base + filters[tab]
        result = self.search(domain, order='date_order desc, id desc', limit=31, offset=max(0, int(offset)))
        grouped = dict(self._read_group(base, ['rm_control_stage'], ['__count']))
        counts = {
            key: grouped.get(key, 0) for key in ('quote', 'confirmed', 'production', 'partial', 'ready')
        }
        counts['late'] = self.search_count(base + filters['late'])
        return dict(
            orders=[o._rm_card() for o in result[:30]], more=len(result) > 30, roles=roles, counts=counts
        )

    def _rm_dispatches(self):
        moves = self.order_line.filtered('rack_type').rm_move_ids
        return moves.filtered(
            lambda m: m.sale_line_id and m.state != 'cancel' and m.picking_id.picking_type_code == 'outgoing'
        ).picking_id.filtered(lambda p: p.state not in ('cancel', 'done'))

    def _rm_open_mos(self):
        return self.order_line.filtered(
            lambda l: l.rack_type and not l.rm_cancelled
        ).rm_production_ids.filtered(lambda m: m.state not in ('done', 'cancel') and m.rm_rack_stage != 'support')

    def _rm_complete_checked(self, mos, approved=None):
        # Follow component dependencies only within this sales order.
        linked = mos._rm_completion_order()
        if any(m.rm_order_line_id.order_id != self or m.rm_batch_line_ids.order_id - self for m in linked):
            raise UserError(_('This run serves more than one sales order. Complete the shared finished MO from Rack Operations → Finished Rack MOs.'))
        mos._rm_force_complete(strict=True, approved=approved)

    def _rm_balance(self):
        bills = self.invoice_ids.filtered(
            lambda b: b.state == 'posted' and b.move_type in ('out_invoice', 'out_refund')
        )
        if any(
            b.currency_id != self.currency_id
            or b.move_type == 'out_refund'
            or b.invoice_line_ids.sale_line_ids.order_id - self
            for b in bills
        ):
            return {}
        paid = sum(
            (b.amount_total - b.amount_residual) * (1 if b.move_type == 'out_invoice' else -1) for b in bills
        )
        return dict(
            paid=format_amount(self.env, paid, self.currency_id),
            balance=format_amount(self.env, max(0, self.amount_total - paid), self.currency_id),
        )

    def rm_control_detail(self, offset=0):
        roles = self._rm_checked()
        lines = self.order_line.filtered('rack_type')
        labels = dict(lines._fields['rm_status']._description_selection(self.env))
        offset = max(0, int(offset))
        items = []
        for line in lines[offset : offset + 40]:
            snap = line.rm_snapshot or {}
            items.append(
                dict(
                    id=line.id,
                    product=line.product_id.id,
                    name=line.product_id.display_name,
                    person=snap.get('person_name') or line.person_id.display_name or '',
                    bp=snap.get('person_bp') or line.person_id.id_number or '',
                    qty=line.product_uom_qty,
                    status=labels.get(line.rm_status, ''),
                    fastening=snap.get('pin_name')
                    or dict(line._fields['rm_fastening_type'].selection).get(line.rm_fastening_type, ''),
                    notes=line.rm_instructions or '',
                    parts=snap.get('rack_details', []),
                    mos=line.rm_production_ids.mapped('name')
                    if roles['sales'] or roles['production']
                    else [],
                )
            )
        data = self._rm_card()
        if roles['sales']:
            palette = self.env['rm.review.settings'].with_company(self.company_id)._current_palette()

            partner = self.partner_id.with_company(self.company_id)
            n = int(
                partner.rm_review_ids.filtered(lambda r: r.company_id == self.company_id and r.score)[
                    :1
                ].score
                or 0
            )
            data.update(
                rating='%s/10' % n if n else '', tint=palette.get(str(n), ['', ''])[0],
                ink=palette.get(str(n), ['', ''])[1], can_review=True
            )
        pending_lines = self._rm_bulk_start_lines()
        data.update(
            lines=items,
            length=len(lines),
            code=self._rm_code(),
            roles=roles,
            bp=self.partner_id.id_number,
            pending=len(pending_lines),
            transfers=len(self._rm_dispatches()),
            manufacturing=0,
        )
        if roles['production'] or roles['sales']:
            data['manufacturing'] = len(self._rm_open_mos())
        waiting = lines.filtered(
            lambda l: l.rm_supply_mode == 'stock' and l.rm_status in ('partial', 'waiting_stock')
        )
        data['stock_short'] = sum(l.product_uom_qty - l._rm_allocated_racks() for l in waiting)
        data['needs_production'] = any(l.rm_supply_mode != 'stock' for l in pending_lines)
        if roles['sales'] or roles['accounts']:
            try:
                data.update(self._rm_balance())
                active = self.invoice_ids.filtered(lambda b: b.state != 'cancel')
                data['settled'] = bool(
                    active
                    and self.invoice_status == 'invoiced'
                    and all(
                        b.state == 'posted'
                        and b.move_type == 'out_invoice'
                        and b.payment_state in ('paid', 'in_payment')
                        and b.currency_id.is_zero(b.amount_residual)
                        for b in active
                    )
                )
            except AccessError:
                pass
        if roles['sales'] or roles['delivery']:
            data['recipients'] = [p.rm_received_by for p in self.rm_handover_ids]
        return data

    def _rm_control_lock(self):
        self.flush_recordset()
        self.env.cr.execute('SELECT id FROM sale_order WHERE id=%s FOR UPDATE', [self.id])
        self.invalidate_recordset()
        self.order_line.filtered('rack_type')._rm_lock()

    def _rm_collect_payment(self, approval=None):
        """Post one eligible invoice. Only the cashier can submit payment."""
        self.ensure_one()
        self._rm_control_lock()
        if self.state != 'sale':
            raise UserError(_('Confirm this order before collecting payment.'))
        bills = self.invoice_ids.filtered(lambda inv: inv.state != 'cancel')
        if approval is not None and (approval.bill_id not in bills or approval.bill_id.state != 'draft'):
            raise UserError(_('The invoice changed. Reopen Collect Payment.'))
        if not bills:
            if self.invoice_status != 'to invoice':
                raise UserError(
                    _(
                        'Nothing is invoiceable yet. Check delivered quantities or use Create Invoice for a down payment.'
                    )
                )
            # Serialize competing cashiers under repeatable-read as well as row locking.
            self.env.cr.execute('UPDATE sale_order SET write_date = write_date WHERE id = %s', [self.id])
            self.env['account.move'].check_access_rights('create')
            bills = self._create_invoices().with_user(self.env.user)
            if not bills:
                raise UserError(_('No invoiceable lines were found.'))
        bills.check_access('read')

        def review():
            return dict(
                type='ir.actions.act_window',
                name=_('Review invoices before collecting payment'),
                res_model='account.move',
                target='current',
                domain=[('id', 'in', bills.ids)],
                views=[(False, 'form')] if len(bills) == 1 else [(False, 'list'), (False, 'form')],
                res_id=bills.id if len(bills) == 1 else False,
            )

        for bill in bills:
            if (
                bill.company_id != self.company_id
                or bill.currency_id != self.currency_id
                or bill.move_type != 'out_invoice'
                or bill.partner_id != self.partner_invoice_id
                or bill.invoice_line_ids.sale_line_ids.order_id != self
                or any(l.display_type == 'product' and not l.sale_line_ids for l in bill.invoice_line_ids)
            ):
                return review()
        drafts = bills.filtered(lambda b: b.state == 'draft')
        if drafts:
            if len(bills) != 1 or drafts.amount_total <= 0 or drafts.auto_post != 'no':
                return review()
            if approval is None:
                return self.env['rm.invoice.review']._open(self, drafts)
            if approval.fingerprint != signature(drafts):
                raise UserError(_('The invoice changed. Review the updated amounts before posting.'))
            drafts.check_access('write')
            action = drafts.action_post()
            if isinstance(action, dict):
                return action
            if drafts.state != 'posted':
                return review()
        due = bills.filtered(
            lambda b: (
                b.state == 'posted' and b.amount_residual > 0 and not b.currency_id.is_zero(b.amount_residual)
            )
        )
        if due:
            return due.action_register_payment()
        if self.invoice_status == 'to invoice':
            return self._rm_run_control('invoice') if self._rm_roles()['sales'] else review()
        if any(b.payment_state not in ('paid', 'in_payment') for b in bills):
            return review()
        return {
            'type': 'ir.actions.client',
            'tag': 'display_notification',
            'params': {
                'title': self.name,
                'type': 'info',
                'sticky': False,
                'message': _('Payment already registered.')
                if any(b.payment_state == 'in_payment' for b in bills)
                else _('Already paid.'),
            },
        }

    def rm_control_run(self, operation, line_id=False):
        return self._rm_run_control(operation, line_id)

    def _rm_run_control(self, operation, line_id=False, review=None, force=False):
        roles = self._rm_checked()
        if operation in (
            'confirm',
            'confirm_start',
            'start',
            'cancel',
            'invoice',
            'production_list',
            'stock',
            'print',
            'labels',
        ):
            if not roles['sales']:
                raise AccessError(_('Rack Sales access is required.'))
        if operation == 'receipts' and (roles['sales'] or roles['delivery']):
            return self.action_rm_receipts()
        if operation == 'share_review' and roles['sales']:
            return self.action_rm_share_review()
        if operation == 'feedback' and roles['sales']:
            return self.action_rm_review_customer()
        if operation == 'stock':
            line = self.order_line.filtered(lambda l: l.id == line_id and l.rack_type)
            line.ensure_one()
            return line.action_rm_open()
        if operation == 'print':
            return self.action_print_rack_report()
        if operation == 'labels':
            return self.env.ref('ribbon_medal.action_rm_labels').report_action(self)
        if operation == 'production_list':
            return self.action_print_rm_production_list()
        if operation == 'invoice':
            if self.state != 'sale':
                raise UserError(_('Confirm the quotation before invoicing.'))
            return dict(
                type='ir.actions.act_window',
                name=_('Create Invoice'),
                target='new',
                res_model='sale.advance.payment.inv',
                views=[(False, 'form')],
                context=dict(active_model=self._name, active_id=self.id, active_ids=self.ids),
            )
        if operation == 'pay':
            if not roles['accounts'] or self.state != 'sale':
                raise AccessError(_('Payment requires billing access and a confirmed order.'))
            return self.with_company(self.company_id)._rm_collect_payment()
        if operation == 'cancel' and roles['manager']:
            self._rm_control_lock()
            if self.state not in ('draft', 'sent'):
                raise UserError(_('Only open quotations can be cancelled from the scanner.'))
            return self.action_cancel()
        if operation not in ('confirm', 'confirm_start', 'start', 'finish', 'deliver', 'both'):
            raise AccessError(_('Unavailable action.'))
        self._rm_control_lock()
        if operation in ('confirm', 'confirm_start', 'start'):
            self.check_access('write')
            if (
                operation != 'confirm'
                and not roles['production']
                and any(line.rm_supply_mode != 'stock' for line in self._rm_bulk_start_lines())
            ):
                raise AccessError(_('Rack Production access is required for this fulfillment choice.'))
            if operation != 'start':
                if self.state not in ('draft', 'sent'):
                    raise UserError(_('This quotation is no longer awaiting confirmation.'))
                self.action_confirm()
            if operation == 'start' or (operation == 'confirm_start' and self._rm_bulk_start_lines()):
                self._rm_start_bulk_production()
        else:
            if self.state != 'sale':
                raise UserError(_('Only confirmed orders can be fulfilled.'))
            if operation in ('finish', 'both'):
                if not roles['production']:
                    raise AccessError(_('Rack Production access is required.'))
                mos = self._rm_open_mos()
                if not mos:
                    raise UserError(_('No open rack manufacturing orders. Refresh this order.'))
                if operation == 'both' and not roles['delivery']:
                    raise AccessError(_('Rack Delivery access is required.'))
                if review:
                    review._check_selection(self, mos, operation)
                try:
                    # An earlier supporting MO may have succeeded before a later shortage.
                    # Undo the entire attempt before displaying any review dialog.
                    with self.env.cr.savepoint():
                        self._rm_complete_checked(mos, review.approval if force and review else None)
                except RackMaterialShortage:
                    return self.env['rm.control.shortage']._open(self, mos, operation)
            if operation in ('deliver', 'both'):
                if not roles['delivery']:
                    raise AccessError(_('Rack Delivery access is required.'))
                transfers = self._rm_dispatches()
                if not transfers:
                    raise UserError(_('No open delivery orders.'))
                if any(
                    m.sale_line_id != m.rm_order_line_id or not m.rm_order_line_id
                    for m in transfers.move_ids.filtered(lambda m: m.state not in ('cancel', 'done'))
                ):
                    raise UserError(_('Review mixed deliveries in Inventory.'))
                return transfers.filtered(lambda p: p.move_ids.filtered(lambda m: m.state not in ('done', 'cancel') and m.quantity > 0))._rm_handover_prompt()
        log_target = self
        if operation in ('finish', 'deliver', 'both') and not self.has_access('write'):
            log_target = transfers[:1] if operation in ('both', 'deliver') else mos[:1]
        log_target.message_post(
            body=_('Order Control Centre · %s')
            % dict(
                confirm='Confirmed',
                confirm_start='Confirmed and started',
                start='Fulfillment started',
                finish='Manufacturing completed',
                deliver='Delivery validated',
                both='Manufacturing and delivery completed',
            )[operation]
        )
        return False
