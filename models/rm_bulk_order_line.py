import re
from collections import Counter
from math import isfinite

from odoo import _, api, fields, models
from odoo.exceptions import AccessError, UserError
from psycopg2 import IntegrityError

from ..tools.bulk_order import (
    _POLICE_RANK_CODES,
    QUANTITY_FIELDS,
    RACK_TYPES,
    _identifier,
    _mobile_key,
    _personnel_date,
    _rank_key,
)
from ..tools.personnel_text import imported_english_name, police_rank_name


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
    person_id = fields.Many2one(
        'res.partner', string='Personnel', check_company=True, ondelete='restrict', readonly=True, copy=False
    )
    person_joining_date = fields.Date(related='person_id.rm_joining_date', string='Saved Joining Date')
    person_confirmation_date = fields.Date(
        related='person_id.service_confirmation_date', string='Saved Service Confirmation Date'
    )
    selected_person_id = fields.Many2one(
        'res.partner',
        string='Select Existing Personnel',
        check_company=True,
        ondelete='restrict',
        domain=[('is_person', '=', True), ('is_company', '=', False)],
    )
    source_name = fields.Char(string='Name from List')
    source_name_bng = fields.Char(string='Name (Bangla) from List')
    source_bp = fields.Char(string='BP / ID Number')
    source_mobile = fields.Char(string='Mobile from List')
    corrected_bp = fields.Char(string='Corrected BP / ID Number', copy=False)
    corrected_mobile = fields.Char(string='Corrected Mobile', copy=False)
    match_basis = fields.Selection(
        [('both', 'Check BP and Mobile'), ('bp', 'Match by BP Only'), ('mobile', 'Match by Mobile Only')],
        default='both',
        required=True,
        copy=False,
    )
    acquisition_changes = fields.Html(compute='_compute_acquisition_changes', sanitize=False)
    bp_match_ids = fields.Many2many('res.partner', compute='_compute_match_candidates', string='BP Matches')
    mobile_match_ids = fields.Many2many(
        'res.partner', compute='_compute_match_candidates', string='Mobile Matches'
    )
    normalized_mobile = fields.Char(compute='_compute_match_candidates')

    source_rank = fields.Char(string='Rank from List')
    source_joining_date = fields.Char(string='Joining Date from List')
    source_service_confirmation_date = fields.Char(string='Service Confirmation Date from List')
    rank_id = fields.Many2one('rm.ranks', string='Confirmed Rank')
    source_details = fields.Text(string='Other Source Details')
    fastening_type = fields.Selection(
        [('pin', 'Safety Pin'), ('velcro', 'Velcro')],
        string='Fastening Override',
        help='Leave empty to use the bulk order default.',
    )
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
    sale_line_ids = fields.One2many(
        'sale.order.line', 'rm_bulk_line_id', readonly=True, string='Linked Order Lines'
    )
    sale_line_id = fields.Many2one('sale.order.line', compute='_compute_sale_line', string='Quotation Line')
    product_id = fields.Many2one('product.product', compute='_compute_sale_line')
    order_qty = fields.Float(compute='_compute_sale_line', string='Order Qty')
    unit_price = fields.Float(compute='_compute_sale_line', string='Unit Price')
    supply_mode = fields.Selection(
        selection=lambda self: (
            self.env['sale.order.line']._fields['rm_supply_mode']._description_selection(self.env)
        ),
        compute='_compute_sale_line',
        string='Fulfillment Choice',
    )
    points_per_rack = fields.Integer(compute='_compute_points', string='Points per Rack')
    status = fields.Selection(
        [
            ('pending', 'Pending'),
            ('review', 'Review'),
            ('ready', 'Prepared'),
            ('excluded', 'Excluded'),
            ('cancelled', 'Cancelled'),
        ],
        compute='_compute_status',
    )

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
                issues[kind] = (
                    (self.rack_issues or {}).get(kind)
                    or self.quantity_issue
                    or _('Prepare the updated quantity.')
                )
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

    @api.depends(
        'excluded',
        'issue',
        'pending_quantity_types',
        'quantity_issue',
        'sale_line_ids.rm_cancelled',
        'sale_line_ids.state',
        'requested_qty',
        'tunic_qty',
        'meskit_qty',
        'prepared_rack_ids',
        'rack_issues',
        'sale_line_ids.rack_type',
        'prepared_rack_ids.rack_type',
        'bulk_id.sale_order_id',
    )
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
                            self._prepare_rack_sale_line(
                                rack.rack_type, rack.product_uom_qty, existing=rack, rack_cache=cache
                            )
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
        return {
            'type': 'ir.actions.act_window',
            'res_model': self._name,
            'res_id': self.id,
            'view_mode': 'form',
            'target': 'current',
        }

    @api.depends(
        'excluded',
        'issue',
        'rack_issues',
        'quantity_issue',
        'pending_quantity_types',
        'requested_qty',
        'tunic_qty',
        'meskit_qty',
        'sale_line_ids.rack_type',
        'prepared_rack_ids.rack_type',
        'prepared_rack_ids.price_ready',
        'prepared_rack_ids.currency_id',
        'bulk_id.currency_id',
        'bulk_id.sale_order_id',
    )
    def _compute_backorder_reason(self):
        for bulk, rows in self.grouped('bulk_id').items():
            duplicates = bulk._duplicate_messages(bulk.line_ids.filtered(lambda row: not row.excluded))
            for row in rows:
                ready, issues = row._quotation_items(duplicate_issue='\n'.join(duplicates[row.id]))
                issues.update({rack.rack_type: _('Ready to quote') for rack in ready})
                row.backorder_reason = '\n'.join(
                    '%s × %g — %s' % (_(label), row[QUANTITY_FIELDS[kind]], issues[kind])
                    for kind, label in RACK_TYPES
                    if kind in issues
                )

    def _rack_lines(self):
        self.ensure_one()
        return self.sale_line_ids if self.bulk_id.sale_order_id else self.prepared_rack_ids

    @api.depends(
        'sale_line_ids.product_uom_qty',
        'sale_line_ids.product_id',
        'sale_line_ids.price_unit',
        'sale_line_ids.rm_supply_mode',
        'requested_qty',
        'tunic_qty',
        'meskit_qty',
        'prepared_rack_ids.product_id',
        'prepared_rack_ids.product_uom_qty',
        'prepared_rack_ids.price_unit',
        'bulk_id.sale_order_id',
    )
    def _compute_sale_line(self):
        for line in self:
            sale_line = line.sale_line_ids[:1]
            line.sale_line_id = sale_line
            racks = list(line.sale_line_ids) + list(line.prepared_rack_ids)
            first = racks[0] if racks else sale_line
            line.order_qty = (
                sum(rack.product_uom_qty for rack in racks)
                if racks
                else sum(line[field] for field in QUANTITY_FIELDS.values())
            )
            line.product_id = first.product_id
            line.unit_price = first.price_unit
            line.supply_mode = sale_line.rm_supply_mode

    @api.depends(
        'sale_line_ids.product_id',
        'sale_line_ids.rm_snapshot',
        'prepared_rack_ids.product_id',
        'bulk_id.sale_order_id',
    )
    def _compute_points(self):
        awards = self.sale_line_ids._bulk_award_index()
        awards.update(self.prepared_rack_ids._bulk_award_index())
        for row in self:
            rack = row._rack_lines()[:1] or row.sale_line_ids[:1]
            row.points_per_rack = len(awards.get(rack._bulk_design_key(), ())) if rack else 0

    @api.depends(
        'excluded',
        'issue',
        'pending_quantity_types',
        'quantity_issue',
        'sale_line_ids.rm_cancelled',
        'sale_line_ids.state',
        'requested_qty',
        'tunic_qty',
        'meskit_qty',
        'prepared_rack_ids',
        'rack_issues',
        'bulk_id.sale_order_id',
    )
    def _compute_status(self):
        for line in self:
            if (
                line.sale_line_ids
                and not line._has_unprepared_requests()
                and not line.prepared_rack_ids
                and all(item.rm_cancelled or item.state == 'cancel' for item in line.sale_line_ids)
            ):
                line.status = 'cancelled'
            elif line.excluded or (
                not line.sale_line_ids and not any(line[field] for field in QUANTITY_FIELDS.values())
            ):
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
        for bulk in self.env['rm.bulk.order'].browse(
            sorted({vals['bulk_id'] for vals in vals_list if vals.get('bulk_id')})
        ):
            bulk._lock_draft()
        next_serial = {}
        vals_list = [dict(vals) for vals in vals_list]
        for vals in vals_list:
            bulk = self.env['rm.bulk.order'].browse(vals.get('bulk_id'))
            if bulk:
                for field, quantity in bulk._default_quantities().items():
                    vals.setdefault(field, quantity)
        for vals in vals_list:
            if {
                'issue',
                'person_id',
                'pending_quantity_types',
                'quantity_issue',
                'prepared_rack_ids',
                'rack_issues',
            } & vals.keys():
                raise AccessError(_('Personnel links and review messages are set by the bulk order actions.'))
            bulk = self.env['rm.bulk.order'].browse(vals.get('bulk_id'))
            if bulk.locked:
                raise UserError(_('The bulk order is locked with its sale order.'))
            if not vals.get('serial') or vals['serial'] == 'New':
                if bulk.id not in next_serial:
                    used = [
                        int(s)
                        for s in bulk.line_ids.mapped('serial')
                        if s and re.fullmatch(r'[0-9]{1,18}', s)
                    ]
                    next_serial[bulk.id] = max(used, default=0)
                next_serial[bulk.id] += 1
                vals['serial'] = str(next_serial[bulk.id])
        records = super().create(vals_list)
        records.bulk_id._invalidate_duplicate_cache()
        return records

    def write(self, vals):
        if {
            'bulk_id',
            'issue',
            'person_id',
            'pending_quantity_types',
            'quantity_issue',
            'prepared_rack_ids',
            'rack_issues',
        } & vals.keys():
            raise AccessError(
                _('The bulk order, personnel link and review messages are managed by the workflow.')
            )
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
            raise UserError(
                _('Edit the prepared quotation line, or remove it from the draft quotation first.')
            )
        if self.prepared_rack_ids and vals.keys() - (allowed | {'excluded', 'fastening_type'}):
            raise UserError(_('Edit quantities or exclude this prepared personnel row.'))
        if (self.sale_line_ids or self.prepared_rack_ids) and vals.get('extensions_per_rack', 0) < 0:
            raise UserError(_('Extensions per rack must be nonnegative.'))
        quantity_updates = {}
        if quantity_fields & vals.keys():
            for row in self.filtered(
                lambda row: (
                    (row.person_id and not row.issue) or row._rack_lines() or row.pending_quantity_types
                )
            ):
                changes = {
                    kind
                    for kind, field in QUANTITY_FIELDS.items()
                    if field in vals and vals[field] != row[field]
                }
                if changes:
                    quantity_updates[row] = sorted(set(row.pending_quantity_types or ()) | changes)
        result = super().write(vals)
        if {
            'source_bp',
            'corrected_bp',
            'source_mobile',
            'corrected_mobile',
            'match_basis',
            'serial',
            'selected_person_id',
            'excluded',
        } & vals.keys():
            self.bulk_id._invalidate_duplicate_cache()
        pending_groups = {}
        for row, pending in quantity_updates.items():
            pending_groups.setdefault(tuple(pending), []).append(row.id)
        for pending, ids in pending_groups.items():
            self.browse(ids)._processing_write({'pending_quantity_types': list(pending), 'quantity_issue': False})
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
        return (
            '' if self.match_basis == 'mobile' else self.corrected_bp or self.source_bp,
            '' if self.match_basis == 'bp' else self.corrected_mobile or self.source_mobile,
        )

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
                row.mobile_match_ids = (
                    contacts.browse(sorted(by_mobile[mobile])) if bulk and mobile else False
                )

    def action_resolve_contact(self):
        self.ensure_one()
        self.check_access('write')
        self.bulk_id._lock_draft()
        if self.excluded or self._rack_lines():
            raise UserError(_('Choose an included row without a prepared rack.'))
        return {
            'type': 'ir.actions.act_window',
            'name': _('Resolve Contact Match'),
            'res_model': self._name,
            'res_id': self.id,
            'views': [(self.env.ref('ribbon_medal.view_rm_bulk_contact_resolution').id, 'form')],
            'target': 'new',
        }

    def action_recheck_contact(self):
        self.ensure_one()
        self.check_access('write')
        self.bulk_id._lock_draft()
        self.invalidate_recordset()
        if self.excluded or self._rack_lines():
            raise UserError(_('Choose an included row without a prepared rack.'))
        duplicates = self.bulk_id._duplicate_messages(
            self.bulk_id.line_ids.filtered(lambda row: not row.excluded)
        )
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

    def _link_person_from_source(
        self, contacts, ranks, by_id, by_mobile, recheck=False, owners=None, rank_cache=None
    ):
        try:
            with self.env.cr.savepoint():
                person = self._match_person(
                    contacts, ranks, by_id, by_mobile, recheck=recheck, owners=owners, rank_cache=rank_cache
                )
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
            matches = ranks.filtered(
                lambda rank: rank.force_id == police and _rank_key(rank.code) == police_code
            )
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
        by_phone = (
            contacts.browse(sorted(by_mobile[mobile])).filtered(
                lambda person: _mobile_key(person.mobile) == mobile
            )
            if mobile
            else contacts
        )
        matches = by_bp | by_phone
        selected = self.selected_person_id or (self.person_id if not recheck else contacts)
        if self.match_basis in ('bp', 'mobile'):
            selected = contacts
            if self.match_basis == 'mobile' and not matches:
                raise UserError(_('Mobile-only matching requires an existing contact.'))
        if len(matches) > 1 or (selected and matches and matches != selected):
            raise UserError(
                _('The BP number and mobile do not identify one contact. Resolve the matches first.')
            )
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
                self.source_name, self.source_name_bng, person.name_eng if person else ''
            )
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
                self.source_service_confirmation_date, _('Service Confirmation Date')
            )
        if person:
            conflict = (
                owners.get(person.id) not in (None, self.id)
                if owners is not None
                else self.search_count(
                    [('bulk_id', '=', self.bulk_id.id), ('person_id', '=', person.id), ('id', '!=', self.id)],
                    limit=1,
                )
            )
            if conflict:
                raise UserError(_('This contact is already linked to another serial in the bulk order.'))
            vals.update(
                contacts._rm_police_service_date_defaults(
                    vals.get('id_number', person.id_number),
                    rank or person.rank_id,
                    vals.get('rm_joining_date', person.rm_joining_date),
                    vals.get('service_confirmation_date', person.service_confirmation_date),
                )
            )
            if any(
                person[key] != (self.env['rm.ranks'].browse(value) if key == 'rank_id' else value)
                for key, value in vals.items()
            ):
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
                    new_price = line._rm_price_values(
                        line.person_id,
                        kind,
                        quantity,
                        deposits,
                        line.company_id,
                        line.currency_id,
                        date,
                        options,
                    )
                    old_price = line._rm_price_values(
                        line.person_id,
                        kind,
                        line.product_uom_qty,
                        deposits,
                        line.company_id,
                        line.currency_id,
                        date,
                        options,
                    )
                    values['price_unit'] = line.price_unit + new_price - old_price
            line.write(values)
        issues = dict(self.rack_issues or {})
        for kind in kinds:
            issues.pop(kind, None)
        pending = [kind for kind in self.pending_quantity_types or () if kind not in kinds]
        self._processing_write(
            {'pending_quantity_types': pending or False, 'quantity_issue': False, 'rack_issues': issues}
        )

    def _prepare_requested_racks(self, rack_cache=None):
        self.ensure_one()
        quantities = {kind: self[field] for kind, field in QUANTITY_FIELDS.items()}
        if not any(quantities.values()) or any(
            not isfinite(qty) or qty < 0 or qty != int(qty) for qty in quantities.values()
        ):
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
                raise UserError(
                    _(
                        'Choose Confirmed Rank to apply the service rules, or record verified awards in Review Awards.'
                    )
                )
            if not person.service_confirmation_date:
                raise UserError(
                    _(
                        'Enter Service Confirmation Date from List, or record verified awards in Review Awards.'
                    )
                )
            raise UserError(
                _(
                    'No eligible awards for %(type)s on serial %(serial)s. Check service details or use Review Awards.',
                    type=_(dict(RACK_TYPES)[kind]),
                    serial=self.serial,
                )
            )
        bulk = self.bulk_id
        order = existing.order_id if existing and existing._name == 'sale.order.line' else bulk.sale_order_id
        SaleLine = self.env['sale.order.line'].with_company(self.company_id)
        name = '%s\n%s' % (product.name, _('(For: %s)', person.rm_rack_label()))
        if not order:
            price = SaleLine._rm_price_values(
                person,
                kind,
                qty,
                {},
                self.company_id,
                bulk.currency_id,
                fields.Date.context_today(bulk),
                self.env['rm.rack.accessory'],
            )
            values = {
                'product_id': product.id,
                'product_uom_qty': qty,
                'auto_price_unit': price,
                'name': name,
                'currency_id': bulk.currency_id.id,
                'rm_bulk_attachment_plan': False,
            }
            if existing:
                existing._store(values)
            else:
                self.env['rm.bulk.order.rack']._create_prepared(
                    dict(values, rm_bulk_line_id=self.id, rack_type=kind)
                )
            return
        options = (existing.rm_backing_id | existing.rm_pin_id) if existing else self.env['rm.rack.accessory']
        deposits = existing._rm_deposit_quantities() if existing else {}
        if deposits:
            available = person._rm_medal_award_quantities('l' if kind == 'tunic_medal' else 's')
            if any(count > available.get(int(award_id), 0) * qty for award_id, count in deposits.items()):
                raise UserError(_('Review the customer-supplied medals before refreshing this rack.'))
        price = SaleLine._rm_price_values(
            person,
            kind,
            qty,
            deposits,
            self.company_id,
            order.currency_id,
            fields.Date.to_date(order.date_order),
            options,
        )
        if existing:
            tail = (existing.name or '').split('\n')[2:]
            values = {
                'product_id': product.id,
                'product_uom': product.uom_id.id,
                'name': '\n'.join([name, *tail]),
                'rm_bulk_attachment_plan': False,
            }
            if self.bulk_id[kind + '_rate_mode'] == 'auto' and not self.bulk_id.rate_per_rack:
                values['price_unit'] = price + existing._rm_fastening_charge()
            existing.write(values)
        else:
            SaleLine.create(
                {
                    'order_id': order.id,
                    'product_id': product.id,
                    'person_id': person.id,
                    'rack_type': kind,
                    'product_uom_qty': qty,
                    'price_unit': price,
                    'rm_bulk_line_id': self.id,
                    'name': name,
                }
            )

    def _compute_acquisition_changes(self):
        for row in self:
            sold = row.sale_line_ids.filtered(
                lambda line: line.state in ('draft', 'sent') and not line.rm_cancelled
            )
            staged = row.prepared_rack_ids
            row.acquisition_changes = row.bulk_id._acquisition_changes(
                list(sold) + list(staged), index={**sold._bulk_award_index(), **staged._bulk_award_index()}
            )

    def action_preview_acquisitions(self):
        self.ensure_one()
        self.check_access('write')
        self.bulk_id._lock_draft()
        return {
            'type': 'ir.actions.act_window',
            'name': _('Refresh from Acquisitions'),
            'res_model': self._name,
            'res_id': self.id,
            'views': [(self.env.ref('ribbon_medal.view_rm_bulk_line_refresh_preview').id, 'form')],
            'target': 'new',
        }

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
        return {
            'type': 'ir.actions.act_window',
            'name': _('Prepared Racks'),
            'res_model': 'sale.order.line',
            'view_mode': 'list,form',
            'domain': [('id', 'in', self.sale_line_ids.ids)],
            'context': {'create': False},
        }
