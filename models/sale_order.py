# -*- coding: utf-8 -*-
import json

from odoo import _, api, fields, models
from odoo.exceptions import UserError


class SaleOrder(models.Model):
    _inherit = 'sale.order'

    person_id = fields.Many2one(
        'res.partner', string='Person', index=True, domain=[('is_person', '=', True)],
        help='Legacy/fallback only - prefer setting Person directly on '
             'each rack order line instead, since one order can have '
             'rack lines (Ribbon Rack, Tunic Medal Rack, Meskit Medal '
             'Rack) for several different people. This is only used '
             'for a rack line that has no Person of its own set.')

    rack_unit_id = fields.Many2one(
        'rm.rack.unit', string='Ribbon Rack Unit', readonly=True, copy=False,
        help='Set to the first Ribbon Rack Unit issued for this order, for '
             'quick reference - see each Ribbon Rack line for its own '
             'specific unit when there is more than one.')
    rack_unit_id_state = fields.Selection(related='rack_unit_id.state', string='Ribbon Rack Unit Status')
    tunic_medal_rack_unit_id = fields.Many2one(
        'rm.medal.rack.unit', string='Tunic Medal Rack Unit', readonly=True, copy=False,
        help='Set to the first Tunic Medal Rack Unit issued for this order, '
             'for quick reference - see each line for its own specific unit '
             'when there is more than one.')
    tunic_medal_rack_unit_id_state = fields.Selection(
        related='tunic_medal_rack_unit_id.state', string='Tunic Medal Rack Unit Status')
    meskit_medal_rack_unit_id = fields.Many2one(
        'rm.medal.rack.unit', string='Meskit Medal Rack Unit', readonly=True, copy=False,
        help='Set to the first Meskit Medal Rack Unit issued for this order, '
             'for quick reference - see each line for its own specific unit '
             'when there is more than one.')
    meskit_medal_rack_unit_id_state = fields.Selection(
        related='meskit_medal_rack_unit_id.state', string='Meskit Medal Rack Unit Status')

    has_rack_lines = fields.Boolean(string='Has Rack Lines', compute='_compute_rack_report_flags')
    mrp_production_count = fields.Integer(string='Manufacturing Orders', compute='_compute_rm_production_count', groups='mrp.group_mrp_user')

    @api.depends('order_line.rack_type', 'order_line.product_id.product_tmpl_id.rm_is_finished_rack', 'name')
    def _compute_rack_report_flags(self):
        for order in self:
            order.has_rack_lines = any(line.is_rack_line for line in order.order_line if not line.display_type)

    @api.depends('name', 'company_id', 'order_line.rm_owned_production_ids', 'order_line.rm_shared_production_ids')
    def _compute_rm_production_count(self):
        Production = self.env['mrp.production']
        for order in self:
            order.mrp_production_count = Production.search_count([('origin', '=', order.name), ('company_id', '=', order.company_id.id)]) if order.name else 0

    def action_print_rack_report(self):
        self.ensure_one()
        if not any(line.is_rack_line for line in self.order_line if not line.display_type):
            raise UserError(_('This Sale Order has no Ribbon Rack or Medal Rack lines.'))
        return self.env.ref('ribbon_medal.action_report_rack_order').report_action(self)

    def action_view_manufacturing_orders(self):
        self.ensure_one()
        productions = self.env['mrp.production'].search([('origin', '=', self.name), ('company_id', '=', self.company_id.id)]) if self.name else self.env['mrp.production']
        action = self.env['ir.actions.actions']._for_xml_id('mrp.mrp_production_action')
        action['domain'] = [('id', 'in', productions.ids)]
        action['context'] = dict(self.env.context, default_origin=self.name)
        return action

    @api.onchange('partner_id')
    def _onchange_partner_id_person(self):
        """If the Customer for this order is themselves marked as
        Personnel (is_person), default the order's Person field to
        them directly - only when Person isn't already set, so this
        never clobbers a Person the user (or the rack-line wizard)
        already chose. There's no separate lookup needed anymore:
        Person and Contact are the same record now, so "is this
        Customer also a Person" is just checking is_person."""
        if self.partner_id and self.partner_id.is_person and not self.person_id:
            self.person_id = self.partner_id

    @api.model
    def _get_rack_kind_config(self):
        """Central config for the three sale-order "rack" product
        types: Ribbon Rack, Tunic Medal Rack, Meskit Medal Rack. Keyed
        by rack_type, used throughout sale.order / sale.order.line /
        rm.sale.line.person.wizard, so adding a future rack type is a
        one-entry change here instead of touching every method.

        unit_field is the SAME field name on both sale.order and
        sale.order.line (each pointing at the matching unit model:
        rm.rack.unit for 'ribbon', rm.medal.rack.unit for the medal
        kinds) so it can be read/written generically with line[field].
        """
        return {
            'ribbon': {
                'product_xmlid': 'ribbon_medal.product_ribbon_rack',
                'label': _('Ribbon Rack'),
                'unit_field': 'rack_unit_id',
                'price_field': 'rack_total_price',
                'issue_method': '_issue_ribbon_rack_unit',
                'issue_args': (),
            },
            'tunic_medal': {
                'product_xmlid': 'ribbon_medal.product_tunic_medal_rack',
                'label': _('Tunic Medal Rack'),
                'unit_field': 'tunic_medal_rack_unit_id',
                'price_field': 'tunic_medal_rack_price',
                'issue_method': '_issue_medal_rack_unit',
                'issue_args': ('l',),
            },
            'meskit_medal': {
                'product_xmlid': 'ribbon_medal.product_meskit_medal_rack',
                'label': _('Meskit Medal Rack'),
                'unit_field': 'meskit_medal_rack_unit_id',
                'price_field': 'meskit_medal_rack_price',
                'issue_method': '_issue_medal_rack_unit',
                'issue_args': ('s',),
            },
        }

    def action_confirm(self):
        for order in self:
            for line in order.order_line.filtered('rack_type'):
                if not (line.person_id or order.person_id):
                    raise UserError(_('Select a person on every rack line.'))
                line._rm_freeze_design()
        result = super().action_confirm()
        for order in self.filtered(lambda order: order.state == 'sale'):
            moves = order._rm_confirmed_rack_delivery_moves()
            moves._rm_reserve_on_confirmation()
        return result

    def _rm_confirmed_rack_delivery_moves(self):
        moves = self.env['stock.move']
        for order in self:
            lines = order.order_line.filtered(lambda line: line.rack_type and not line.rm_cancelled
                and not (line.rack_unit_id or line.tunic_medal_rack_unit_id or line.meskit_medal_rack_unit_id))
            moves |= lines._rm_ensure_delivery()
        return moves

    def action_rm_open_or_create_delivery(self):
        self.ensure_one()
        self.check_access('write')
        self.order_line._rm_require_role('sales')
        if self.state != 'sale':
            raise UserError(_('Confirm the sale order first.'))
        pickings = self._rm_confirmed_rack_delivery_moves().picking_id | self.picking_ids
        pickings = pickings.filtered(lambda picking: picking.picking_type_code == 'outgoing' and picking.state != 'cancel')
        if not pickings:
            raise UserError(_('This sale order has no active rack lines eligible for delivery.'))
        if len(pickings) == 1:
            return {'type': 'ir.actions.act_window', 'res_model': 'stock.picking', 'res_id': pickings.id,
                    'view_mode': 'form', 'target': 'current'}
        return {'type': 'ir.actions.act_window', 'res_model': 'stock.picking',
                'view_mode': 'list,form', 'domain': [('id', 'in', pickings.ids)], 'target': 'current'}

    def _rm_order_line_action_views(self):
        """Same fallback-to-standard-list-view approach as
        res.partner._rack_line_action_views - kept as its own copy here
        (rather than a shared mixin) since it's a 2-line helper and
        SaleOrder/res.partner don't otherwise share a base."""
        list_view = self.env.ref('sale.view_order_line_tree', raise_if_not_found=False)
        return [(list_view.id if list_view else False, 'list'), (False, 'form')]

    def action_view_rack_units(self):
        """Combined replacement for the 3 separate "X Rack Unit"
        buttons - opens this order's own lines that have had a unit
        issued (any of the 3 types, delivered or not); the actual
        rm.rack.unit / rm.medal.rack.unit record is reachable from
        there via that line's Ribbon/Tunic/Meskit Rack Unit field."""
        self.ensure_one()
        Line = self.env['sale.order.line']
        return {
            'type': 'ir.actions.act_window',
            'name': _('Rack Units'),
            'res_model': 'sale.order.line',
            'views': self._rm_order_line_action_views(),
            'domain': [('order_id', '=', self.id)] + Line._rm_issued_domain_leaf(),
        }

    def action_open_rack_unit(self):
        self.ensure_one()
        return {
            'type': 'ir.actions.act_window',
            'name': _('Ribbon Rack Unit'),
            'res_model': 'rm.rack.unit',
            'view_mode': 'form',
            'res_id': self.rack_unit_id.id,
        }

    def action_open_tunic_rack_unit(self):
        self.ensure_one()
        return {
            'type': 'ir.actions.act_window',
            'name': _('Tunic Medal Rack Unit'),
            'res_model': 'rm.medal.rack.unit',
            'view_mode': 'form',
            'res_id': self.tunic_medal_rack_unit_id.id,
        }

    def action_open_meskit_rack_unit(self):
        self.ensure_one()
        return {
            'type': 'ir.actions.act_window',
            'name': _('Meskit Medal Rack Unit'),
            'res_model': 'rm.medal.rack.unit',
            'view_mode': 'form',
            'res_id': self.meskit_medal_rack_unit_id.id,
        }

    def _action_open_rack_line_wizard(self, rack_type):
        self.ensure_one()
        wizard = self.env['rm.sale.line.person.wizard'].create({
            'order_id': self.id, 'rack_type': rack_type, 'person_id': self.person_id.id})
        return {'type': 'ir.actions.act_window', 'name': _('Configure Rack'),
                'res_model': wizard._name, 'res_id': wizard.id,
                'view_mode': 'form', 'target': 'new'}

    def action_add_ribbon_rack_line(self):
        """Pops the Person-picker wizard and, on confirm, creates a
        brand-new Ribbon Rack line already priced and noted - so there's
        no need to manually pick the Ribbon Rack product from the line's
        product dropdown at all."""
        return self._action_open_rack_line_wizard('ribbon')

    def action_add_tunic_medal_rack_line(self):
        """Same idea as action_add_ribbon_rack_line, for a Tunic (large
        size) Medal Rack line."""
        return self._action_open_rack_line_wizard('tunic_medal')

    def action_add_meskit_medal_rack_line(self):
        """Same idea as action_add_ribbon_rack_line, for a Meskit
        (small size) Medal Rack line."""
        return self._action_open_rack_line_wizard('meskit_medal')


class SaleOrderLine(models.Model):
    _inherit = 'sale.order.line'

    order_date = fields.Datetime(
        related='order_id.date_order', string='Order Date', store=True, readonly=True,
        help="The order's own Order Date, exposed here (stored, so it's "
             "groupable/sortable) for list views like the Person form's "
             "Ordered Racks / Racks Not Delivered smart buttons.")
    person_id = fields.Many2one(
        'res.partner', string='Person', domain=[('is_person', '=', True)],
        help="Whose rack this line is for (Ribbon Rack, Tunic Medal Rack, "
             "or Meskit Medal Rack - see rack_type). Selecting them prices "
             "the line at their current estimated price for that rack type "
             "and, on order confirmation, runs that rack type's Issue "
             "cascade for them (reuses ready stock where possible, "
             "manufactures and reserves a new unit otherwise).")
    rack_unit_id = fields.Many2one(
        'rm.rack.unit', string='Ribbon Rack Unit', readonly=True, copy=False,
        help='The specific Ribbon Rack Product unit produced or handed '
             'over for this line.')
    tunic_medal_rack_unit_id = fields.Many2one(
        'rm.medal.rack.unit', string='Tunic Medal Rack Unit', readonly=True, copy=False,
        help='The specific Tunic Medal Rack unit produced or handed over '
             'for this line.')
    meskit_medal_rack_unit_id = fields.Many2one(
        'rm.medal.rack.unit', string='Meskit Medal Rack Unit', readonly=True, copy=False,
        help='The specific Meskit Medal Rack unit produced or handed over '
             'for this line.')

    @api.model
    def _rm_issued_domain_leaf(self):
        """Domain fragment: this line has had a unit issued for at
        least one of the 3 rack types (regardless of delivered state).
        Shared by the Sale Order form's combined "Rack Unit" button."""
        return [
            '|', '|',
            ('rack_unit_id', '!=', False),
            ('tunic_medal_rack_unit_id', '!=', False),
            ('meskit_medal_rack_unit_id', '!=', False),
        ]

    rack_type = fields.Selection(
        [('ribbon', 'Ribbon Rack'), ('tunic_medal', 'Tunic Medal Rack'), ('meskit_medal', 'Meskit Medal Rack')],
        help='Which of the three rack product types this line is, if any - '
             'drives which Person-picker button/field shows on the line. '
             'A real, stored decision (set once, when the line is '
             'created) rather than derived from product_id - since '
             "product_id is now the person's own specific rack variant, "
             'not a fixed generic product it could otherwise be matched '
             'against.')
    is_rack_line = fields.Boolean(
        string='Is Rack Line',
        compute='_compute_is_rack_line',
        help='Technical flag used by the Sale Order line editor button.'
    )

    @api.depends('rack_type', 'product_id', 'product_id.product_tmpl_id.rm_is_finished_rack')
    def _compute_is_rack_line(self):
        for line in self:
            line.is_rack_line = bool(
                line.rack_type or
                (line.product_id and line.product_id.product_tmpl_id.rm_is_finished_rack)
            )

    def _infer_rack_type_from_product(self):
        self.ensure_one()
        if self.rack_type:
            return self.rack_type
        if not self.product_id:
            return False
        config = self.env['sale.order']._get_rack_kind_config()
        product_tmpl = self.product_id.product_tmpl_id
        for rack_type, cfg in config.items():
            tmpl = self.env.ref(cfg['product_xmlid'], raise_if_not_found=False)
            if tmpl and tmpl == product_tmpl:
                return rack_type
        return False

    deposited_award_quantities = fields.Text(
        string='Customer-Deposited Medal Quantities', copy=True,
        help='JSON map of award record IDs to quantities deposited by the customer. '
             'This records total quantities across the entire sale line for order pricing and manufacturing only; '
             'it does not create inventory receipts or stock moves.')

    def _rm_deposit_quantities(self):
        self.ensure_one()
        try:
            data = json.loads(self.deposited_award_quantities or '{}')
            return {int(key): max(0, int(value)) for key, value in data.items() if int(value) > 0}
        except (ValueError, TypeError, AttributeError):
            return {}

    def _rm_deposited_awards_display(self):
        self.ensure_one()
        quantities = self._rm_deposit_quantities()
        if not quantities:
            return _('None')
        awards = self.env['rm.prb'].browse(list(quantities)).exists()
        return ', '.join('%s × %s' % (award.display_name, quantities[award.id]) for award in awards) or _('None')

    def _rm_ribbon_list_display(self):
        """Return the actual ribbons for a Ribbon Rack line, one per line.

        The order follows the same rack-row calculation used to build the
        person's Ribbon Rack, so the printed list represents the ribbons
        that belong to that rack rather than the combined sale-line name.
        """
        self.ensure_one()
        if self.rack_type != 'ribbon':
            return []

        person = self.person_id or self.order_id.person_id
        if not person:
            return []

        ribbons = []
        for row in person._get_rack_rows():
            for award in row:
                ribbon = award.ribbon_id
                if ribbon:
                    ribbons.append(ribbon.display_name)
                else:
                    ribbons.append(award.display_name)
        return ribbons

    def _rm_medal_rack_stock_info(self):
        """Return the Medal Part and finished Medal Rack stock figures.

        The production slip intentionally shows these two stock levels only;
        it does not expand the rack BOM into a long component list.
        """
        self.ensure_one()
        if self.rack_type not in ('tunic_medal', 'meskit_medal') or not self.product_id:
            return False
        rack = self.env['rm.medal.rack'].search(
            [('product_id', '=', self.product_id.id)], limit=1)
        if not rack or not rack.part_id:
            return False
        return {
            'part_name': rack.part_id.display_identity or rack.part_id.product_id.display_name,
            'part_stock': rack.part_id.stock_count,
            'rack_stock': rack.stock_count,
        }

    def _rm_medal_list_display(self):
        """Return the actual medal names for a Medal Rack sale line.

        Tunic and Meskit Medal Racks are built from the person's
        medal-eligible award combination.  The report should therefore
        show the actual medals (rm.decoration) represented by those awards,
        rather than only the PRB/award names shown in the line description.
        """
        self.ensure_one()
        if self.rack_type not in ('tunic_medal', 'meskit_medal'):
            return ''

        person = self.person_id or self.order_id.person_id
        if not person:
            return _('None')

        size = 'l' if self.rack_type == 'tunic_medal' else 's'
        awards = person._get_medal_rack_awards(size)
        medals = awards.mapped('medal_id').filtered(lambda medal: medal)
        return ', '.join(medals.mapped('display_name')) or _('None')

    @api.onchange('product_id')
    def _onchange_product_id_rack_prompt(self):
        """Picking one of the three generic rack products directly
        (rather than via the "Add Ribbon/Tunic/Meskit" buttons, which
        set rack_type explicitly themselves) is a one-time trigger:
        detect rack_type from it here, then prompt for the Person it's
        for. Once a Person is picked, _apply_rack_person() replaces
        product_id with that person's actual specific rack variant -
        the generic product only ever exists on a line transiently,
        as this detection trigger, on this manual-entry path."""
        if not self.rack_type:
            config = self.env['sale.order']._get_rack_kind_config()
            for rack_type, cfg in config.items():
                tmpl = self.env.ref(cfg['product_xmlid'], raise_if_not_found=False)
                if tmpl and tmpl.product_variant_id == self.product_id:
                    self.rack_type = rack_type
                    break
        if not self.rack_type:
            return
        if self.person_id:
            self._apply_rack_person()
        else:
            label = self.env['sale.order']._get_rack_kind_config()[self.rack_type]['label']
            return {'warning': {
                'title': _('Select a Person'),
                'message': _(
                    "This is the %s product - use the Select Person button "
                    "on this line (save the order first if needed) so it "
                    "can be priced at their rack's current estimated price."
                ) % label,
            }}

    @api.onchange('person_id')
    def _onchange_person_id_rack(self):
        if self.rack_type:
            self._apply_rack_person()

    def action_open_person_wizard(self):
        """Open the rack configurator or the preview of an accepted design.

        Older/imported lines may have an empty stored rack_type even though
        their product is a finished rack. Repair that value before opening
        the same editor used for newly-created rack lines.
        """
        self.ensure_one()
        rack_type = self._infer_rack_type_from_product()
        if not rack_type:
            raise UserError(_('This Sale Order line is not a recognised rack line.'))
        if not self.rack_type:
            self.rack_type = rack_type
        wizard = self.env['rm.sale.line.person.wizard'].create({
            'line_id': self.id, 'person_id': self.person_id.id, 'rack_type': rack_type,
            'rack_quantity': self.product_uom_qty,
            'rm_supply_mode': self.rm_supply_mode,
            'initial_deposit_quantities': self.deposited_award_quantities or '{}'})
        return {'type': 'ir.actions.act_window', 'name': _('Configure Rack'),
                'res_model': wizard._name, 'res_id': wizard.id,
                'view_mode': 'form', 'target': 'new'}

    def _apply_rack_person(self):
        """Price this line at the Person's current estimated price for
        this line's rack_type (the workflow applies deposit deductions across the line), set product_id to their
        CURRENT actual specific rack variant (re-resolved every call,
        so this stays correct even if their combination changed since
        the line was last touched), and add a small note right after
        the product name in the line description, e.g. 'Rack #6 /
        (For: John Doe)'."""
        self.ensure_one()
        if self.person_id and self.rack_type:
            self.price_unit = self.person_id.with_company(self.company_id or self.env.company)._rack_price(self.rack_type)
            variant = self.person_id._resolve_rack_variant(self.rack_type)
            if variant:
                self.product_id = variant.id
        else:
            self.price_unit = 0.0
        # Always rebuild the description's first line from the CURRENT
        # product_id (rather than reusing whatever text was already
        # there) - product_id may have just changed above, and the
        # description should track it, not a stale snapshot.
        rest = [l for l in (self.name or '').split('\n')[1:]
                if not l.strip().startswith('(For:') and not l.strip().startswith('(Deposited:')]
        new_lines = [self.product_id.name or '']
        if self.person_id:
            new_lines.append(_('(For: %s)') % self.person_id.rm_rack_label())
        quantities = self._rm_deposit_quantities()
        if quantities:
            awards = self.env['rm.prb'].browse(list(quantities)).exists()
            new_lines.append(_('(Deposited: %s)') % ', '.join('%s × %s' % (award.display_name, quantities[award.id]) for award in awards))
        new_lines.extend(rest)
        self.name = '\n'.join(new_lines)
