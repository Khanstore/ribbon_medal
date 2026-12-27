# -*- coding: utf-8 -*-
from datetime import date

from dateutil.relativedelta import relativedelta
from odoo import _, api, fields, models
from odoo.exceptions import UserError, ValidationError


def _bp_year_start(id_number, offset, current_year):
    number = (id_number or '').strip()
    if len(number) != 10 or not number.isdecimal():
        return False
    year = current_year // 100 * 100 + int(number[offset : offset + 2])
    return date(year - 100 if year > current_year else year, 1, 1)


class ResPartner(models.Model):
    """Personnel attributes, merged directly onto res.partner (classical
    inheritance) - replacing the earlier res.person model, which used
    delegation inheritance (`_inherits`) to a separate table.

    A "Person" is now just any res.partner with is_person=True: there is
    no separate table, no separate id, and no separate record to keep in
    sync with its backing Contact - Personnel IS Contacts, filtered.

    See migrations/18.0.2.0.0/ for how existing res.person data - and
    every foreign key and chatter record that used to point at it - gets
    moved onto the corresponding res.partner row on upgrade.
    """

    _inherit = 'res.partner'

    rm_note = fields.Text(string='Access notes', copy=False)

    # Odoo 18 uses _rec_names_search for the fields searched by
    # relational-field autocomplete. Keep this declaration on res.partner
    # so the standard Odoo partner search can include ID Number without
    # overriding name_search() or _search_display_name().
    _rec_names_search = ['name', 'id_number', 'phone', 'mobile', 'email']

    is_person = fields.Boolean(
        string='Is Personnel',
        default=False,
        index=True,
        help='Tick to treat this Contact as a Personnel record (adds ID '
        "Number, Rank, Force, and the Decorations/Awards tracking "
        "below). An ID Number is required once this is ticked.",
    )

    id_number = fields.Char(string='ID Number', index='trigram')
    rank_id = fields.Many2one('rm.ranks', string='Rank', ondelete='restrict')

    _sql_constraints = [
        (
            'id_number_force_uniq',
            'unique(force_id, id_number)',
            'This ID Number is already used by another Personnel record in the same Force.',
        ),
    ]

    @api.model
    def _get_view(self, view_id=None, view_type='form', **options):
        arch, view = super()._get_view(view_id, view_type, **options)
        details = (
            arch.find("./sheet/notebook/page[@name='rm_contact_details']") if view_type == 'form' else None
        )
        if details is None:
            return arch, view

        # Move the composed group so local address fields and phone actions follow it.
        sheet = arch.find('sheet')
        contact_groups = set(
            sheet.xpath(
                "./group[.//*[@name='address_name'] or (.//field[@name='street'] and .//field[@name='email'])]"
            )
        )
        role_fields = {'is_writer', 'is_publisher'} | {
            name for name, field in self._fields.items() if field.string in ('Is a Writer', 'Is a Publisher')
        }
        for block in sheet.xpath('./group | ./div | ./field | ./label'):
            names = {node.get('name') for node in block.iter('field')}
            if (
                block in contact_groups
                or (names and names <= role_fields)
                or (block.tag == 'label' and block.get('for') in role_fields)
            ):
                details.append(block)

        notebook = details.getparent()
        personnel = notebook.find("page[@name='rm_personnel_workspace']")
        notebook.insert(0, details)
        if personnel is not None:
            notebook.insert(0, personnel)
        for page in notebook.iterchildren('page'):
            if page is not personnel:
                page.attrib.pop('autofocus', None)
        return arch, view

    @api.constrains('is_person', 'id_number')
    def _check_id_number_required_for_person(self):
        for partner in self:
            if partner.is_person and not partner.id_number:
                raise ValidationError(
                    _('ID Number is required once "Is Personnel" is ticked (%s).') % partner.display_name
                )

    @api.model_create_multi
    def create(self, vals_list):
        date_inputs = ('is_person', 'id_number', 'rank_id', 'rm_joining_date', 'service_confirmation_date')
        defaults = self.default_get(
            [field for field in date_inputs if any(field not in vals for vals in vals_list)]
        )
        values_list = []
        for vals in vals_list:
            values = {**defaults, **vals}
            if values.get('is_person'):
                rank = self.env['rm.ranks'].browse(values.get('rank_id'))
                dates = self._rm_police_service_date_defaults(
                    values.get('id_number'),
                    rank,
                    values.get('rm_joining_date'),
                    values.get('service_confirmation_date'),
                )
                vals = {**vals, **dates}
            values_list.append(vals)
        records = super().create(values_list)
        records.filtered('is_person')._rm_refresh_ledger()
        return records

    def write(self, vals):
        result = super().write(vals)
        if set(vals).intersection(self._LEDGER_DEPENDS + self._CUSTOM_LEDGER_DEPENDS):
            self.filtered('is_person')._rm_refresh_ledger()
        return result

    def _rm_refresh_ledger(self):
        if not self:
            return
        self.flush_recordset(
            ['is_person', 'force_id', 'rank_id', 'service_confirmation_date', 'retirement_date']
        )
        self.env['rm.personal.acquisition'].flush_model()
        self.env['rm.acquisition'].invalidate_model(flush=False)
        self.invalidate_recordset(
            [
                'award_count',
                'obtained_awards_ids',
                'rack_ledger_ids',
                'service_ledger_ids',
                'seniority_ledger_ids',
                'service_duration',
                'rack_total_price',
                'tunic_medal_rack_price',
                'meskit_medal_rack_price',
                'custom_ledger_display_ids',
            ],
            flush=False,
        )

    @api.model
    def name_search(self, name='', args=None, operator='ilike', limit=100, **kwargs):
        args = kwargs.get('domain', args)
        if name and self.env.context.get('rm_person_picker') and operator in ('ilike', 'like', '='):
            from odoo.osv import expression

            domain = expression.OR(
                [
                    [(key, operator, name)]
                    for key in (
                        'name',
                        'id_number',
                        'rm_phone_mobile_search',
                        'email',
                        'rank_id.name',
                        'current_workplace.name',
                    )
                ]
            )
            result = self.search(
                expression.AND([args or [], [('is_person', '=', True)], domain]), limit=limit
            )
            return [(p.id, p.display_name) for p in result]
        return super().name_search(name, args, operator, limit)

    def copy(self, default=None):
        """Duplicating a Personnel record must not carry over its ID
        Number - that would immediately collide with the (Force, ID
        Number) uniqueness constraint above on save."""
        default = dict(default or {})
        if self.is_person and 'id_number' not in default:
            default['id_number'] = False
        return super().copy(default)

    # Compute rank seniority level on the fly instead of storing it
    # This avoids registry issues during module loading
    rank_seniority_level = fields.Integer(
        string='Rank Seniority Level',
        compute='_compute_rank_seniority_level',
        store=False,
        help='Mirrors the seniority_level of the selected rank; used to '
        "restrict Current Workplace choices to units whose chief's "
        'rank is senior enough.',
    )

    @api.depends('rank_id.seniority_level')
    def _compute_rank_seniority_level(self):
        for partner in self:
            partner.rank_seniority_level = partner.rank_id.seniority_level or 0

    current_workplace = fields.Many2one(
        'rm.unit',
        string='Current Workplace',
        ondelete='restrict',
        domain="[('level', '>=', rank_seniority_level)]",
        help='Restricted to units whose chief has a seniority level at or '
        "above this person's own rank, so personnel cannot be posted "
        "somewhere their rank outranks the unit's chief.",
    )
    bcs_batch = fields.Many2one('rm.bcs.batch', string='BCS Batch')
    rm_joining_date = fields.Date(
        string='Joining Date',
        help='For Police Personnel, a missing date can be estimated as 1 January of the BP joining year.',
    )
    service_confirmation_date = fields.Date(
        string='Service Confirmation Date',
        help='Used by the service award rules. For Police Personnel, the joining date is the initial estimate '
        'when confirmation is blank. Enter the official confirmation date when available.',
    )

    obtained_awards_ids = fields.Many2many(
        'rm.prb', string='Obtained Awards', compute='_compute_obtained_awards_ids'
    )
    rack_ledger_ids = fields.Many2many(
        'rm.acquisition',
        string='Ribbon Rack Ledger',
        compute='_compute_rack_ledger_ids',
        help='Same acquisitions as obtained_awards_ids, but keeping each '
        "row's own attachment_id (the specific device received at "
        'that acquisition) for the Ribbon Rack widget to display.',
    )
    award_count = fields.Integer(compute='_compute_award_count')
    ordered_rack_count = fields.Integer(
        compute='_compute_ordered_rack_count',
        help='Number of sale order lines (any of the 3 rack types) for this person.',
    )
    undelivered_rack_count = fields.Integer(
        compute='_compute_undelivered_rack_count',
        help="Number of this person's own sale orders' outgoing stock "
        "deliveries that aren't Done yet - the real stock.picking "
        "record, not an approximation.",
    )
    rack_total_price = fields.Float(
        string='Ribbon Rack Price',
        compute='_compute_rack_total_price',
        help='Ribbon point rates plus the selected attachment rates.',
    )
    tunic_medal_rack_price = fields.Float(
        string='Tunic Medal Rack Price',
        compute='_compute_medal_rack_prices',
        help='Tunic point rates and attachments before deposit deductions.',
    )
    meskit_medal_rack_price = fields.Float(
        string='Meskit Medal Rack Price',
        compute='_compute_medal_rack_prices',
        help='Mini point rates and attachments before deposit deductions.',
    )
    force_id = fields.Many2one(
        'rm.forces', string='Force', related='rank_id.force_id', store=True, readonly=True
    )
    name_eng = fields.Char(string='Name (English)', help='Nameplate spelling in English.')
    name_bng = fields.Char(string='Name (Bengali)', help='Nameplate spelling in Bengali.')
    birth_date = fields.Date(string="Birth Date")
    retirement_date = fields.Date(string="Retirement Date")
    age = fields.Integer(string='Age', compute='_compute_age')
    service_duration = fields.Char(string='Service duration', compute='_compute_service_duration')

    @api.depends('service_confirmation_date', 'retirement_date')
    def _compute_service_duration(self):
        today = fields.Date.today()
        for person in self:
            start = person.service_confirmation_date
            if not start:
                person.service_duration = False
                continue
            end = min(today, person.retirement_date or today)
            duration = relativedelta(max(start, end), start)
            if person.retirement_date and person.retirement_date <= today:
                person.service_duration = _(
                    'Retired at %(years)s, %(months)s on %(date)s',
                    years=_('1 year') if duration.years == 1 else _('%s years', duration.years),
                    months=_('1 month') if duration.months == 1 else _('%s months', duration.months),
                    date=end.strftime('%d %b %Y'),
                )
                continue
            person.service_duration = _(
                '%(years)s, %(months)s, %(days)s',
                years=_('1 year') if duration.years == 1 else _('%s years', duration.years),
                months=_('1 month') if duration.months == 1 else _('%s months', duration.months),
                days=_('1 day') if duration.days == 1 else _('%s days', duration.days),
            )

    service_age = fields.Integer(string='Service Age', compute='_compute_service_age')
    is_retired = fields.Boolean(string='Retired', compute='_compute_is_retired')

    # Read-only views into the consolidated Acquisition Ledger, split by
    # source, for the three notebook pages on the form. rm.acquisition is
    # a SQL view (not a real table) but One2many works fine against it -
    # it's just a filtered search(), not a real foreign key.
    personal_acquisition_ids = fields.One2many(
        'rm.personal.acquisition', 'person_id', string='All Personal Acquisitions'
    )
    personal_award_ledger_ids = fields.One2many(
        'rm.personal.acquisition',
        'person_id',
        string='Personal Awards',
        domain=[('acquisition_type', '=', 'award')],
    )
    service_ledger_ids = fields.One2many(
        'rm.acquisition', 'person_id', string='Service', domain=[('source', '=', 'batch')]
    )
    mission_ledger_ids = fields.One2many(
        'rm.personal.acquisition',
        'person_id',
        string='Missions',
        domain=[('acquisition_type', '=', 'mission')],
    )
    seniority_ledger_ids = fields.One2many(
        'rm.acquisition', 'person_id', string='Seniority', domain=[('source', '=', 'seniority')]
    )
    custom_ledger_ids = fields.One2many('rm.acquisition.custom', 'person_id', string='Customised Ledger')
    custom_ledger_display_ids = fields.One2many(
        'rm.acquisition.custom',
        'person_id',
        string='Customised Ledger (Display)',
        help='Same rows as custom_ledger_ids, exposed under a second field '
        'name purely so the Compare page\'s read-only rack widgets '
        "never share a view field-node with the Customisation page's "
        'own editable list of the same records - two arch nodes for '
        'one field name can have their column widgets (e.g. the '
        "Sequence handle) merged/overwritten by the view compiler, "
        'which silently broke drag-reordering there.',
    )
    has_custom_rack = fields.Boolean(
        string='Has Customised Rack',
        compute='_compute_has_custom_rack',
        help='True as soon as any Customised Ledger row is ticked for at '
        'least one of the three racks. Drives the Compare page, which '
        'is pointless (and would show three empty customised racks) '
        'until something is actually ticked. Not stored, so it '
        'follows ticks made on an open, unsaved form.',
    )

    @api.depends(
        'custom_ledger_ids.add_to_ribbon',
        'custom_ledger_ids.add_to_big_medal',
        'custom_ledger_ids.add_to_mini_medal',
    )
    def _compute_has_custom_rack(self):
        for partner in self:
            partner.has_custom_rack = any(
                row.add_to_ribbon or row.add_to_big_medal or row.add_to_mini_medal
                for row in partner.custom_ledger_ids
            )

    @api.depends('birth_date')
    def _compute_age(self):
        today = fields.Date.today()
        for partner in self:
            if partner.birth_date:
                partner.age = (
                    today.year
                    - partner.birth_date.year
                    - ((today.month, today.day) < (partner.birth_date.month, partner.birth_date.day))
                )
            else:
                partner.age = 0

    @api.depends('service_confirmation_date', 'retirement_date')
    def _compute_service_age(self):
        today = fields.Date.today()
        for partner in self:
            if partner.service_confirmation_date:
                end = min(today, partner.retirement_date or today)
                partner.service_age = (
                    end.year
                    - partner.service_confirmation_date.year
                    - (
                        (end.month, end.day)
                        < (partner.service_confirmation_date.month, partner.service_confirmation_date.day)
                    )
                )
            else:
                partner.service_age = 0

    @api.depends('retirement_date')
    def _compute_is_retired(self):
        today = fields.Date.today()
        for partner in self:
            partner.is_retired = bool(partner.retirement_date and partner.retirement_date <= today)

    # Every compute below derives from the consolidated Acquisition Ledger
    # (rm.acquisition, a SQL view unioning Personal Awards + Missions +
    # the Seniority/Batch rules derived from force_id/service_confirmation_date).
    # The view itself can't be depended on directly, but the REAL fields that
    # feed it can be - depending on those is what makes Odoo actually
    # recompute (and the Ribbon/Medal Rack widgets refresh) whenever an
    # award is added/removed/edited, instead of only after a full reload.
    _LEDGER_DEPENDS = (
        'rank_id',
        'rm_joining_date',
        'bcs_batch',
        'is_person',
        'personal_award_ledger_ids',
        'mission_ledger_ids',
        'personal_acquisition_ids',
        'personal_acquisition_ids.prb_id',
        'personal_acquisition_ids.acquisition_type',
        'personal_acquisition_ids.active',
        'personal_acquisition_ids.attachment_id',
        'personal_acquisition_ids.award_year',
        'personal_acquisition_ids.note',
        'personal_acquisition_ids.add_to_ribbon',
        'personal_acquisition_ids.add_to_big_medal',
        'personal_acquisition_ids.add_to_mini_medal',
        'force_id',
        'service_confirmation_date',
        'retirement_date',
    )

    # Depends list for anything that must fall back to a person's
    # Customised Ledger (rm.acquisition.custom) instead of their live
    # Acquisition Ledger, whenever one exists for that rack - see
    # _custom_ribbon_rows/_custom_medal_rows.
    _CUSTOM_LEDGER_DEPENDS = (
        'custom_ledger_ids',
        'custom_ledger_ids.award_id',
        'custom_ledger_ids.sequence',
        'custom_ledger_ids.attachment_id',
        'custom_ledger_ids.is_medal',
        'custom_ledger_ids.is_ribbon',
        'custom_ledger_ids.add_to_ribbon',
        'custom_ledger_ids.add_to_big_medal',
        'custom_ledger_ids.add_to_mini_medal',
    )

    @api.depends(*_LEDGER_DEPENDS)
    def _compute_award_count(self):
        counts = dict(
            self.env['rm.acquisition']._read_group(
                [('person_id', 'in', self.ids)], ['person_id'], ['__count']
            )
        )
        for partner in self:
            partner.award_count = counts.get(partner, 0)

    @api.depends()
    def _compute_ordered_rack_count(self):
        counts = dict(
            self.env['sale.order.line']._read_group(
                [('person_id', 'in', self.ids), ('rack_type', '!=', False)], ['person_id'], ['__count']
            )
        )
        for partner in self:
            partner.ordered_rack_count = counts.get(partner, 0)

    @api.depends()
    def _compute_undelivered_rack_count(self):
        Picking = self.env['stock.picking']
        if len(self) > 1 and self.ids:
            # Reproduce the two branches of the smart button domain, counting each transfer once.
            from collections import defaultdict
            transfers = defaultdict(set)
            common = self._rm_open_outgoing_domain()
            people = set(self.ids)
            for picking in Picking.search([('move_ids.sale_line_id.person_id', 'in', self.ids)] + common):
                for pid in people.intersection(picking.move_ids.sale_line_id.person_id.ids):
                    transfers[pid].add(picking.id)
            for picking in Picking.search([
                ('move_ids.sale_line_id.person_id', '=', False),
                ('sale_id.person_id', 'in', self.ids),
            ] + common):
                transfers[picking.sale_id.person_id.id].add(picking.id)
            for partner in self:
                partner.undelivered_rack_count = len(transfers[partner._origin.id])
            return
        for partner in self:
            partner.undelivered_rack_count = (
                Picking.search_count(self._undelivered_picking_domain(partner.ids[0])) if partner.ids else 0
            )

    @api.model
    def _undelivered_picking_domain(self, person_id):
        """Real, not-yet-done outgoing stock.picking records for this
        Person's own sale orders (matched via stock.picking.sale_id ->
        sale.order.person_id, not by partner delivery-address, since a
        delivery address can differ from the Person themselves) - this
        is the actual delivery record, not an approximation."""
        return [
            '|',
            ('move_ids.sale_line_id.person_id', '=', person_id),
            '&',
            ('move_ids.sale_line_id.person_id', '=', False),
            ('sale_id.person_id', '=', person_id),
        ] + self._rm_open_outgoing_domain()

    @api.model
    def _rm_open_outgoing_domain(self):
        return [
            ('picking_type_id.code', '=', 'outgoing'),
            ('state', 'not in', ('done', 'cancel')),
        ]

    def _rack_line_action_views(self):
        """Reuse the standard sale.order.line list view (used by the
        product form's own "Sold" stat button) if it's available on
        this instance's sale module, so these buttons show a proper
        list instead of an auto-generated fallback; degrade gracefully
        if it isn't there."""
        list_view = self.env.ref('sale.view_order_line_tree', raise_if_not_found=False)
        return [(list_view.id if list_view else False, 'list'), (False, 'form')]

    def action_view_ordered_racks(self):
        self.ensure_one()
        return {
            'type': 'ir.actions.act_window',
            'name': _('Ordered Racks'),
            'res_model': 'sale.order.line',
            'views': self._rack_line_action_views(),
            'domain': [
                ('person_id', '=', self.id),
                ('rack_type', '!=', False),
            ],
            'context': {'group_by': ['order_id']},
        }

    def action_save_and_refresh(self):
        """Save whatever's pending on this form and hard-reload the
        page afterward - the simplest reliable fix for the Ribbon/Medal
        Rack ledger widgets not always re-rendering after a change made
        elsewhere."""
        self.ensure_one()
        return {'type': 'ir.actions.client', 'tag': 'reload'}

    def action_view_undelivered_racks(self):
        self.ensure_one()
        return {
            'type': 'ir.actions.act_window',
            'name': _('Not Delivered'),
            'res_model': 'stock.picking',
            'view_mode': 'list,form',
            'domain': self._undelivered_picking_domain(self.id),
        }

    def _rm_acquisitions_by_person(self, extra_domain=None):
        Acquisition = self.env['rm.acquisition']
        records = Acquisition.search([('person_id', 'in', self.ids)] + (extra_domain or []))
        ids_by_person = {}
        for row in records:
            ids_by_person.setdefault(row.person_id.id, []).append(row.id)
        prefetch = records.ids
        return {
            person_id: records.browse(ids).with_prefetch(prefetch) for person_id, ids in ids_by_person.items()
        }

    @api.depends(*_LEDGER_DEPENDS)
    def _compute_obtained_awards_ids(self):
        Acquisition = self.env['rm.acquisition']
        by_person = self._rm_acquisitions_by_person()
        for partner in self:
            acquisitions = by_person.get(partner.id, Acquisition)
            partner.obtained_awards_ids = acquisitions.mapped('award_id')

    @api.depends(*_LEDGER_DEPENDS)
    def _compute_rack_ledger_ids(self):
        Acquisition = self.env['rm.acquisition']
        by_person = self._rm_acquisitions_by_person()
        for partner in self:
            partner.rack_ledger_ids = by_person.get(partner.id, Acquisition)

    @api.depends(*_LEDGER_DEPENDS, *_CUSTOM_LEDGER_DEPENDS)
    @api.depends_context('company')
    def _compute_rack_total_price(self):
        Acquisition = self.env['rm.acquisition']
        by_person = self._rm_acquisitions_by_person()
        for partner in self:
            custom_rows = partner._custom_ribbon_rows()
            if custom_rows:
                partner.rack_total_price = sum(
                    partner._custom_row_price(row, 'ribbon') for row in custom_rows
                )
                continue
            acquisitions = by_person.get(partner.id, Acquisition).filtered(
                lambda row: row.is_ribbon and row.add_to_ribbon
            )
            partner.rack_total_price = sum(acquisitions.mapped('ribbon_list_price')) + sum(
                acquisitions.mapped('attachment_list_price')
            )

    @api.depends(*_LEDGER_DEPENDS, *_CUSTOM_LEDGER_DEPENDS)
    @api.depends_context('company')
    def _compute_medal_rack_prices(self):
        Acquisition = self.env['rm.acquisition']
        by_person = self._rm_acquisitions_by_person()
        for partner in self:
            custom_tunic = partner._custom_medal_rows('l')
            if custom_tunic:
                partner.tunic_medal_rack_price = sum(
                    partner._custom_row_price(row, 'tunic_medal') for row in custom_tunic
                )
            custom_meskit = partner._custom_medal_rows('s')
            if custom_meskit:
                partner.meskit_medal_rack_price = sum(
                    partner._custom_row_price(row, 'meskit_medal') for row in custom_meskit
                )
            if custom_tunic and custom_meskit:
                continue
            medal_acquisitions = by_person.get(partner.id, Acquisition).filtered('is_medal')
            if not custom_tunic:
                tunic = medal_acquisitions.filtered('add_to_big_medal')
                partner.tunic_medal_rack_price = sum(tunic.mapped('medal_list_price')) + sum(
                    tunic.mapped('attachment_list_price')
                )
            if not custom_meskit:
                meskit = medal_acquisitions.filtered('add_to_mini_medal')
                partner.meskit_medal_rack_price = sum(meskit.mapped('meskit_list_price')) + sum(
                    meskit.mapped('attachment_list_price')
                )

    @api.model
    def get_rack_widget_context(self, person_id, force_id, prb_ids):
        """RPC endpoint for the Ribbon/Medal Rack widgets' client-side
        (JavaScript) INSTANT ledger computation - see
        static/src/utils/rack_ledger.js. MAINTENANCE WARNING: kept in sync
        with rm.acquisition's SQL view BY HAND."""
        Prb = self.env['rm.prb'].with_context(bin_size=True)
        seniority_batch_rules = Prb
        if force_id:
            seniority_batch_rules = Prb.search(
                [
                    ('force_id', '=', force_id),
                    ('active', '=', True),
                    ('rule_category_id.name', 'in', ('seniority', 'batch')),
                ]
            )

        requested = Prb.browse(prb_ids).exists() if prb_ids else Prb.browse()
        all_prbs = requested | seniority_batch_rules

        def _attrs(prb):
            return {
                'id': prb.id,
                'name': prb.name,
                'sequence': prb.sequence,
                'is_ribbon': prb.rm_ribbon_enabled,
                'is_medal': prb.rm_medal_enabled,
                'has_ribbon_image': bool(prb.ribbon_id.ribbon_product_tmpl_id.image_1920),
                'has_medal_image': bool(prb.medal_id.medal_product_tmpl_id.image_1920),
                'ribbon_decoration_id': prb.ribbon_id.id or False,
                'medal_decoration_id': prb.medal_id.id or False,
                'default_attachment_id': prb.attachment_id.id or False,
            }

        prb_attrs = {prb.id: _attrs(prb) for prb in all_prbs}

        seniority_rules = []
        batch_rules = []
        for prb in seniority_batch_rules:
            category = prb.rule_category_id.name
            if category == 'seniority':
                if not prb.service_age:
                    continue
                row = dict(prb_attrs[prb.id])
                row['service_age'] = prb.service_age
                seniority_rules.append(row)
            elif category == 'batch':
                if not prb.starting_date:
                    continue
                row = dict(prb_attrs[prb.id])
                row['starting_date'] = prb.starting_date.isoformat()
                batch_rules.append(row)

        excluded_decoration_ids = []
        if person_id:
            exclusions = self.env['rm.excluded.awards'].search(
                [
                    ('person_id', '=', person_id),
                    ('active', '=', True),
                ]
            )
            excluded_decoration_ids = exclusions.mapped('decoration_name').ids

        return {
            'prb_attrs': prb_attrs,
            'seniority_rules': seniority_rules,
            'batch_rules': batch_rules,
            'excluded_decoration_ids': excluded_decoration_ids,
        }

    @api.model
    def _rm_police_service_date_defaults(self, id_number, rank, joining_date=False, confirmation_date=False):
        if not rank or (joining_date and confirmation_date):
            return {}
        police = self.env.ref('ribbon_medal.force_police', raise_if_not_found=False)
        if not police or rank.force_id != police:
            return {}

        today = fields.Date.today()
        dates = {}
        if not joining_date:
            joining_date = _bp_year_start(id_number, 2, today.year)
            if joining_date and (
                not confirmation_date or joining_date <= fields.Date.to_date(confirmation_date)
            ):
                dates['rm_joining_date'] = joining_date
        if not confirmation_date and joining_date and fields.Date.to_date(joining_date) <= today:
            dates['service_confirmation_date'] = fields.Date.to_date(joining_date)
        return dates

    @api.onchange('id_number', 'rank_id', 'is_person')
    def extract_years_from_id_number(self):
        police = self.env.ref('ribbon_medal.force_police', raise_if_not_found=False)
        for record in self:
            if record.is_person and police and record.rank_id.force_id == police:
                # New contacts get service defaults from their final inputs at save.
                if record._origin:
                    record.update(
                        record._rm_police_service_date_defaults(
                            record.id_number,
                            record.rank_id,
                            record.rm_joining_date,
                            record.service_confirmation_date,
                        )
                    )
                if not record.birth_date:
                    record.birth_date = _bp_year_start(record.id_number, 0, fields.Date.today().year)

    def get_sorted_awards(self):
        """Return obtained awards sorted for Ribbon Rack display: lowest
        `sequence` first (highest precedence, destined for the
        bottom-right position)."""
        self.ensure_one()
        return self.obtained_awards_ids.sorted(key=lambda decoration: decoration.sequence)

    def action_view_awards(self):
        self.ensure_one()
        return {
            'type': 'ir.actions.act_window',
            'name': 'Awards',
            'res_model': 'rm.acquisition',
            'view_mode': 'list',
            'domain': [('person_id', '=', self.id)],
        }

    def _rm_personnel_awards_action(self, *, from_bulk=False):
        self.ensure_one()
        self.check_access('read')
        return {
            'type': 'ir.actions.act_window',
            'name': _('Review Personnel Awards'),
            'res_model': 'res.partner',
            'res_id': self.id,
            'views': [(self.env.ref('ribbon_medal.view_res_partner_rm_awards_dialog').id, 'form')],
            'target': 'new',
            'context': {'rm_awards_from_bulk': from_bulk},
        }

    def action_generate_ribbon_rack(self):
        """Manual/direct path - always builds a fresh generic Ribbon
        Rack from raw materials, ignoring any Rack/Line stock. See
        action_issue_ribbon_rack for the stock-aware cascade."""
        self.ensure_one()
        SetOrder = self.env['rm.set.order']
        order = SetOrder.search([('person_id', '=', self.id)], limit=1)
        if not order:
            order = SetOrder.create({'person_id': self.id})
        return order.action_open_mo_wizard()

    RACK_COLUMNS = 4

    def _custom_ribbon_rows(self):
        """This person's Customised Ledger rows ticked for the Ribbon
        Rack, in precedence order (highest precedence FIRST - lowest
        manual `sequence` value, matching how dragging a row to the
        top of the Customisation list works). Empty recordset when the
        person has no customisation for this rack, in which case
        callers should fall back to the live Acquisition Ledger."""
        self.ensure_one()
        return self.custom_ledger_ids.filtered(
            lambda row: row.add_to_ribbon and row.is_ribbon and row.award_id
        ).sorted(key=lambda row: row.sequence)

    def _custom_medal_rows(self, size):
        """Same as _custom_ribbon_rows, for a Medal Rack size ('l' =
        Tunic, 's' = Meskit/Mini) - only rows both ticked for that
        size AND whose award actually has a medal."""
        self.ensure_one()
        flag_field = 'add_to_big_medal' if size == 'l' else 'add_to_mini_medal'
        return self.custom_ledger_ids.filtered(
            lambda row: row[flag_field] and row.is_medal and row.award_id
        ).sorted(key=lambda row: row.sequence)

    @api.model
    def _custom_row_price(self, row, kind):
        if not row.award_id._rm_rate_enabled(kind):
            return 0.0
        attachment = row.attachment_id or row.award_id.attachment_id
        return row.award_id._rack_component_price(kind) + attachment.rm_device_rate

    def _rm_eligibility_key(self):
        self.ensure_one()
        return (self.env.company.id, self.id, self.is_person, self.force_id.id,
                self.service_confirmation_date, self.retirement_date)

    def _rm_batch_ledger(self):
        # The view is not stored. Synchronize its inputs once per preparation window.
        for model in ('rm.personal.acquisition', 'rm.excluded.awards', 'rm.prb', 'res.partner'):
            self.env[model].flush_model()
        ledger = self.env['rm.acquisition']
        ledger.invalidate_model()
        people = self.filtered(lambda p: p.active and p.is_person)
        entries = people._rm_acquisitions_by_person() if people else {}
        return {p._rm_eligibility_key(): entries.get(p.id, ledger) for p in people}

    def _rm_layout_entries(self, cache, kind):
        if not cache or 'ledger' not in cache:
            return None
        entries = cache['ledger'].get(self._rm_eligibility_key())
        if entries is None:
            return None
        if kind == 'ribbon':
            rows = entries.filtered(lambda r: r.is_ribbon and r.add_to_ribbon)
        else:
            flag = 'add_to_big_medal' if kind == 'tunic_medal' else 'add_to_mini_medal'
            rows = entries.filtered(lambda r: r.is_medal and r[flag])
        # Do not impose a new order on ties that the single-person SQL resolves.
        seen = set()
        for row in rows:
            key = (row.sequence, row.source, row.year)
            if key in seen:
                return None
            seen.add(key)
        return rows

    def _get_rack_rows(self, rack_cache=None):
        return [
            self.env['rm.prb'].browse([row.award_id.id for row in group])
            for group in self._ribbon_acquisition_layout(rack_cache=rack_cache)
        ]

    def _ribbon_acquisition_layout(self, rack_cache=None, standard=False):
        """Order acquisition rows before projecting awards, keeping each device with its occurrence."""
        self.ensure_one()
        entries = None if standard else self._custom_ribbon_rows()
        if not entries:
            cached = self._rm_layout_entries(rack_cache, 'ribbon')
            if cached is not None:
                entries = cached.sorted(key=lambda row: row.sequence, reverse=True)
        if not entries:
            self.flush_recordset(['force_id', 'service_confirmation_date', 'retirement_date', 'is_person'])
            entries = (
                self.env['rm.acquisition']
                .search(
                    [
                        ('person_id', '=', self.id),
                        ('is_ribbon', '=', True),
                        ('add_to_ribbon', '=', True),
                    ]
                )
                .sorted(key=lambda row: row.sequence, reverse=True)
            )
        count = len(entries)
        if not count:
            return []
        ascending = entries[::-1]
        remainder = count % self.RACK_COLUMNS
        top_row_size = remainder or self.RACK_COLUMNS
        rows = [ascending[:top_row_size]]
        i = top_row_size
        while i < count:
            rows.append(ascending[i : i + self.RACK_COLUMNS])
            i += self.RACK_COLUMNS
        return rows

    def _rm_medal_source_rows(self, size, rack_cache=None):
        self.ensure_one()
        custom = self._custom_medal_rows(size)
        if custom:
            return custom
        cached = self._rm_layout_entries(rack_cache, 'tunic_medal' if size == 'l' else 'meskit_medal')
        if cached is not None:
            return cached
        for model in ('rm.personal.acquisition', 'rm.excluded.awards', 'rm.prb', 'res.partner'):
            self.env[model].flush_model()
        self.env['rm.acquisition'].invalidate_model()
        flag = 'add_to_big_medal' if size == 'l' else 'add_to_mini_medal'
        return self.env['rm.acquisition'].search(
            [('person_id', 'in', self.ids), ('is_medal', '=', True), (flag, '=', True)]
        )

    def _rm_medal_award_quantities(self, size):
        self.ensure_one()
        counts = {}
        for row in self._rm_medal_source_rows(size):
            if row.award_id:
                counts[row.award_id.id] = counts.get(row.award_id.id, 0) + 1
        return counts

    def _get_medal_rack_awards(self, size, rack_cache=None):
        rows = self._rm_medal_source_rows(size, rack_cache=rack_cache).sorted(key=lambda row: row.sequence, reverse=True)
        return self.env['rm.prb'].browse([row.award_id.id for row in rows if row.award_id])

    def _medal_rack_price(self, size, excluded_award_ids=None, deposited_award_quantities=None):
        """Single rack estimate. A deposit reduces only its award charge."""
        self.ensure_one()
        remaining = {int(k): max(0, int(v)) for k, v in (deposited_award_quantities or {}).items()}
        excluded = set(excluded_award_ids or [])
        kind = 'tunic_medal' if size == 'l' else 'meskit_medal'
        total = 0.0
        for row in self._rm_medal_source_rows(size):
            award = row.award_id
            if award.id in excluded:
                continue
            total += self._custom_row_price(row, kind)
            if remaining.get(award.id, 0):
                remaining[award.id] -= 1
                total -= award._rm_deposit_rate(kind)
        return total

    def _rack_price(self, rack_type, excluded_award_ids=None, deposited_award_quantities=None):
        """Return the rack estimate, keeping device charges on deposited medals."""
        self.ensure_one()
        config = self.env['sale.order']._get_rack_kind_config()
        cfg = config.get(rack_type)
        if not cfg:
            return 0.0
        if not excluded_award_ids and not deposited_award_quantities or rack_type == 'ribbon':
            return self[cfg['price_field']]
        size = 'l' if rack_type == 'tunic_medal' else 's'
        return self._medal_rack_price(
            size, excluded_award_ids=excluded_award_ids, deposited_award_quantities=deposited_award_quantities
        )

    def _resolve_rack_variant(self, rack_type, rack_cache=None):
        """Resolve (find-or-create identity + product ONLY - no stock
        check, no manufacturing, nothing committed) this person's
        CURRENT specific product.product for the given rack_type,
        based on their live Acquisition Ledger right now. This is what
        puts the real, specific rack product directly on a sale order
        line - both when the line is first created, and again at order
        confirmation in case the person's combination changed in
        between (a new award, say) - rather than the generic,
        undifferentiated "Ribbon Rack"/"Tunic Medal Rack"/"Meskit Medal
        Rack" product every such line used to carry regardless of who
        it was for.

        Deliberately calls the exact same get_or_create/_ensure_product
        methods _issue_ribbon_rack_unit/_issue_medal_rack_unit use
        internally, just without their stock-check/consume/manufacture
        steps - so "just resolve" and "resolve and commit" can never
        disagree about which specific product a given combination maps
        to.

        Returns a (possibly empty) product.product - empty when the
        person has no acquisitions yet for this rack_type, in which
        case callers should fall back to a generic/placeholder state
        rather than error."""
        self.ensure_one()
        if rack_type == 'ribbon':
            rows = self._get_rack_rows(rack_cache=rack_cache)
            if not rows:
                return self.env['product.product']
            key = rack_type, tuple(tuple(row.ids) for row in rows)
            if rack_cache is not None and key in rack_cache:
                return rack_cache[key]
            RackLine = self.env['rm.rack.line']
            RackProduct = self.env['rm.rack.product']
            line_ids = []
            for row in rows:
                line = RackLine.get_or_create(row.ids)
                line._ensure_product()
                line_ids.append(line.id)
            rack = RackProduct.get_or_create(line_ids)
            rack._ensure_product(reuse_image=rack_cache is not None)
            if rack_cache is not None:
                rack_cache[key] = rack.product_id
            return rack.product_id
        if rack_type in ('tunic_medal', 'meskit_medal'):
            size = 'l' if rack_type == 'tunic_medal' else 's'
            awards = self._get_medal_rack_awards(size, rack_cache=rack_cache)
            if not awards:
                return self.env['product.product']
            key = rack_type, tuple(awards.ids)
            if rack_cache is not None and key in rack_cache:
                return rack_cache[key]
            MedalPart = self.env['rm.medal.part']
            MedalRack = self.env['rm.medal.rack']
            part = MedalPart.get_or_create(awards.ids, size)
            part._ensure_product()
            rack = MedalRack.get_or_create(part.id)
            rack._ensure_product(reuse_image=rack_cache is not None)
            if rack_cache is not None:
                rack_cache[key] = rack.product_id
            return rack.product_id
        return self.env['product.product']

    def action_issue_ribbon_rack(self):
        self.ensure_one()
        unit, message = self._issue_ribbon_rack_unit()
        return self._issue_notification(message)

    def action_issue_tunic_medal_rack(self):
        self.ensure_one()
        unit, message = self._issue_medal_rack_unit('l')
        return self._issue_notification(message, title=_('Tunic Medal Rack Issued'))

    def action_issue_meskit_medal_rack(self):
        self.ensure_one()
        unit, message = self._issue_medal_rack_unit('s')
        return self._issue_notification(message, title=_('Meskit Medal Rack Issued'))

    def _issue_ribbon_rack_unit(self, deposited_award_ids=None):
        """Full stock-aware resolution cascade for handing this person a Ribbon Rack:

        1. If a complete Rack is in stock (actual product stock) → allocate it, no MOs created.
        2. If no complete Rack in stock:
           a. For each Line (row), check actual product stock quantity
           b. If stock < needed, manufacture ONLY the shortage
           c. If stock >= needed, use stock (no MO)
           d. Always manufacture the Rack assembly (unless a complete rack was found)

        deposited_award_ids is accepted only for a uniform calling
        convention with _issue_medal_rack_unit - customer-deposited
        medals don't apply to Ribbon Rack (there's no medal in it), so
        this is always ignored here.
        """
        self.ensure_one()
        RackLine = self.env['rm.rack.line']
        RackProduct = self.env['rm.rack.product']
        rows = self._get_rack_rows()
        if not rows:
            raise UserError(
                _('%s has no acquisitions on the Acquisition Ledger to build a ribbon rack for.')
                % self.display_name
            )

        exact_line_ids = RackLine._find_exact_line_ids(rows)
        if exact_line_ids:
            rack_key = RackProduct._key_for_line_ids(exact_line_ids)
            rack = RackProduct.search([('identity_key', '=', rack_key)], limit=1)
            if rack:
                rack._ensure_product()
                available_quantity = rack.get_available_stock_quantity()
                if available_quantity >= 1:
                    available_unit = rack.get_stock_units(1)
                    if available_unit:
                        available_unit.action_deliver(self.id)
                        rack.record_usage()
                        return available_unit, _(
                            'Handed over an existing Rack Product #%(id)s from stock (%(identity)s). '
                            'No manufacturing orders were created.'
                        ) % {'id': rack.id, 'identity': rack.display_identity}

        resolved_line_ids = []
        total_lines_manufactured = 0
        new_line_productions = self.env['mrp.production']

        for row in rows:
            award_ids = row.ids
            exact_line = RackLine.get_or_create(award_ids)
            exact_line._ensure_product()
            needed = 1
            available_quantity = exact_line.get_available_stock_quantity()

            if available_quantity >= needed:
                exact_line.consume_stock_units(needed, self.display_name)
            else:
                if available_quantity > 0:
                    exact_line.consume_stock_units(int(available_quantity), self.display_name)
                shortage = needed - int(available_quantity)
                if shortage > 0:
                    new_units = exact_line.manufacture_units(shortage)
                    for unit in new_units:
                        unit.write(
                            {
                                'state': 'consumed',
                                'consumed_note': _('Used for %s') % self.display_name,
                            }
                        )
                    total_lines_manufactured += shortage
                    new_line_productions |= new_units.mapped('mrp_production_id')

            exact_line.record_usage()
            resolved_line_ids.append(exact_line.id)

        rack = RackProduct.get_or_create(resolved_line_ids)
        rack._ensure_product()

        available_rack_quantity = rack.get_available_stock_quantity()
        if available_rack_quantity >= 1:
            available_unit = rack.get_stock_units(1)
            if available_unit:
                available_unit.action_deliver(self.id)
                rack.record_usage()

                if total_lines_manufactured == 0:
                    return available_unit, _(
                        'Used existing lines from stock and allocated an existing Rack Product #%(id)s from stock. '
                        'No manufacturing orders were created.'
                    ) % {'id': rack.id}
                else:
                    return available_unit, _(
                        'Manufactured %(count)d line unit(s) and allocated an existing Rack Product #%(id)s from stock.'
                    ) % {'count': total_lines_manufactured, 'id': rack.id}

        new_rack_unit = rack.manufacture_unit(
            reserved_person_id=self.id, component_productions=new_line_productions
        )
        rack.record_usage()

        if total_lines_manufactured == 0:
            return new_rack_unit, _(
                'Used all required lines from stock and manufactured a new Rack Product #%(id)s for %(name)s. '
                'Only the rack assembly MO was created (no line MOs).'
            ) % {'id': rack.id, 'name': self.display_name}
        else:
            return new_rack_unit, _(
                'Manufactured %(count)d line unit(s) (shortage from stock) and assembled a new Rack Product #%(id)s for %(name)s. '
                'Created MOs for %(count)d line(s) and the rack assembly.'
            ) % {'count': total_lines_manufactured, 'id': rack.id, 'name': self.display_name}

    def _medal_rack_label(self, size):
        return _('Tunic Medal Rack') if size == 'l' else _('Meskit Medal Rack')

    def _issue_medal_rack_unit(self, size, deposited_award_ids=None):
        """Full stock-aware resolution cascade for handing this person a
        Medal Rack (size 'l' = Tunic, 's' = Meskit).

        deposited_award_ids: award ids (rm.prb) whose medal the customer
        is supplying themselves for this build - the Medal Part (the
        ribbon-mount assembly) is unaffected by this (it never consumes
        the medal itself, see rm.medal.part's docstring), but any
        "already in stock, hand it over as-is" shortcut is skipped for
        the Rack tier specifically, since a generic stocked unit was
        built with a company-stocked medal, not this customer's own -
        see rm.medal.rack.manufacture_unit for where the deposited
        medal's own raw-material requirement actually gets dropped,
        on that one dedicated MO only."""
        self.ensure_one()
        MedalPart = self.env['rm.medal.part']
        MedalRack = self.env['rm.medal.rack']
        label = self._medal_rack_label(size)
        awards = self._get_medal_rack_awards(size)
        if not awards:
            raise UserError(
                _(
                    '%(person)s has no medal-eligible acquisitions on the Acquisition '
                    'Ledger flagged for a %(label)s.'
                )
                % {'person': self.display_name, 'label': label}
            )
        award_ids = awards.ids

        if not deposited_award_ids:
            part_key = MedalPart._key_for_award_ids(award_ids, size)
            existing_part = MedalPart.search([('identity_key', '=', part_key)], limit=1)
            if existing_part:
                rack = MedalRack.search([('identity_key', '=', existing_part.identity_key)], limit=1)
                if rack:
                    rack._ensure_product()
                    available_quantity = rack.get_available_stock_quantity()
                    if available_quantity >= 1:
                        available_unit = rack.get_stock_units(1)
                        if available_unit:
                            available_unit.action_deliver(self.id)
                            rack.record_usage()
                            return available_unit, _(
                                'Handed over an existing %(label)s #%(id)s from stock (%(identity)s). '
                                'No manufacturing orders were created.'
                            ) % {'label': label, 'id': rack.id, 'identity': rack.display_identity}

        part = MedalPart.get_or_create(award_ids, size)
        part._ensure_product()

        needed = 1
        part_manufactured = 0
        new_part_productions = self.env['mrp.production']
        available_quantity = part.get_available_stock_quantity()
        if available_quantity >= needed:
            part.consume_stock_units(needed, self.display_name)
        else:
            if available_quantity > 0:
                part.consume_stock_units(int(available_quantity), self.display_name)
            shortage = needed - int(available_quantity)
            if shortage > 0:
                new_units = part.manufacture_units(shortage)
                for unit in new_units:
                    unit.write(
                        {
                            'state': 'consumed',
                            'consumed_note': _('Used for %s') % self.display_name,
                        }
                    )
                part_manufactured = shortage
                new_part_productions |= new_units.mapped('mrp_production_id')
        part.record_usage()

        rack = MedalRack.get_or_create(part.id)
        rack._ensure_product()

        if not deposited_award_ids:
            available_rack_quantity = rack.get_available_stock_quantity()
            if available_rack_quantity >= 1:
                available_unit = rack.get_stock_units(1)
                if available_unit:
                    available_unit.action_deliver(self.id)
                    rack.record_usage()

                    if part_manufactured == 0:
                        return available_unit, _(
                            'Used the existing medal part from stock and allocated an existing '
                            '%(label)s #%(id)s from stock. No manufacturing orders were created.'
                        ) % {'label': label, 'id': rack.id}
                    else:
                        return available_unit, _(
                            'Manufactured a new medal part and allocated an existing '
                            '%(label)s #%(id)s from stock.'
                        ) % {'label': label, 'id': rack.id}

        new_rack_unit = rack.manufacture_unit(
            reserved_person_id=self.id,
            deposited_award_ids=deposited_award_ids,
            component_productions=new_part_productions,
        )
        rack.record_usage()

        deposit_note = ''
        if deposited_award_ids:
            deposit_note = _(' (customer-deposited medal(s) - not pulled from stock)')

        if part_manufactured == 0:
            return new_rack_unit, _(
                'Used the existing medal part from stock and manufactured a new %(label)s '
                '#%(id)s for %(name)s%(deposit_note)s. Only the rack assembly MO was created '
                '(no part MO).'
            ) % {'label': label, 'id': rack.id, 'name': self.display_name, 'deposit_note': deposit_note}
        else:
            return new_rack_unit, _(
                'Manufactured a new medal part (shortage from stock) and assembled a new '
                '%(label)s #%(id)s for %(name)s%(deposit_note)s. Created MOs for the part and '
                'the rack assembly.'
            ) % {'label': label, 'id': rack.id, 'name': self.display_name, 'deposit_note': deposit_note}

    def _issue_notification(self, message, title=None):
        return {
            'type': 'ir.actions.client',
            'tag': 'display_notification',
            'params': {
                'title': title or _('Ribbon Rack Issued'),
                'message': message,
                'type': 'success',
                'sticky': False,
            },
        }

    def action_copy_ledger_to_custom(self):
        """Snapshot this person's current Acquisition Ledger into their
        Customised Ledger (rm.acquisition.custom) - a real, editable copy
        that won't change on its own afterwards."""
        self.ensure_one()
        self.env['rm.acquisition.custom'].copy_from_ledger(self)
        return {
            'type': 'ir.actions.act_window',
            'name': 'Customised Ledger',
            'res_model': 'rm.acquisition.custom',
            'view_mode': 'list,form',
            'domain': [('person_id', '=', self.id)],
            'context': {'default_person_id': self.id},
        }

    def rm_rack_label(self):
        """ "Person" text used in every rack sale-order-line's own
        description (e.g. "(For: Md. Karim - 9901234563)") - includes
        ID Number, when set, so two people sharing a name are still
        distinguishable on the order/quotation printout."""
        self.ensure_one()
        if self.id_number:
            return _('%s - %s') % (self.display_name, self.id_number)
        return self.display_name
