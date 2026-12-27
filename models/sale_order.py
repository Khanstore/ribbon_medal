from collections import Counter, defaultdict

from odoo import _, api, fields, models
from odoo.exceptions import UserError


class SaleOrder(models.Model):
    _inherit = 'sale.order'

    person_id = fields.Many2one(
        'res.partner',
        string='Person',
        index=True,
        domain=[('is_person', '=', True)],
        help='Legacy/fallback only - prefer setting Person directly on '
        'each rack order line instead, since one order can have '
        'rack lines (Ribbon Rack, Tunic Medal Rack, Meskit Medal '
        'Rack) for several different people. This is only used '
        'for a rack line that has no Person of its own set.',
    )

    rack_unit_id = fields.Many2one(
        'rm.rack.unit',
        string='Ribbon Rack Unit',
        readonly=True,
        copy=False,
        help='Set to the first Ribbon Rack Unit issued for this order, for '
        'quick reference - see each Ribbon Rack line for its own '
        'specific unit when there is more than one.',
    )
    rack_unit_id_state = fields.Selection(related='rack_unit_id.state', string='Ribbon Rack Unit Status')
    tunic_medal_rack_unit_id = fields.Many2one(
        'rm.medal.rack.unit',
        string='Tunic Medal Rack Unit',
        readonly=True,
        copy=False,
        help='Set to the first Tunic Medal Rack Unit issued for this order, '
        'for quick reference - see each line for its own specific unit '
        'when there is more than one.',
    )
    tunic_medal_rack_unit_id_state = fields.Selection(
        related='tunic_medal_rack_unit_id.state', string='Tunic Medal Rack Unit Status'
    )
    meskit_medal_rack_unit_id = fields.Many2one(
        'rm.medal.rack.unit',
        string='Meskit Medal Rack Unit',
        readonly=True,
        copy=False,
        help='Set to the first Meskit Medal Rack Unit issued for this order, '
        'for quick reference - see each line for its own specific unit '
        'when there is more than one.',
    )
    meskit_medal_rack_unit_id_state = fields.Selection(
        related='meskit_medal_rack_unit_id.state', string='Meskit Medal Rack Unit Status'
    )

    has_rack_lines = fields.Boolean(string='Has Rack Lines', compute='_compute_rack_report_flags')
    mrp_production_count = fields.Integer(
        string='Manufacturing Orders', compute='_compute_rm_production_count', groups='mrp.group_mrp_user'
    )

    @api.depends('order_line.rack_type', 'order_line.product_id.product_tmpl_id.rm_is_finished_rack', 'name')
    def _compute_rack_report_flags(self):
        for order in self:
            order.has_rack_lines = any(
                line.is_rack_line for line in order.order_line if not line.display_type
            )

    @api.depends(
        'name', 'company_id', 'order_line.rm_owned_production_ids', 'order_line.rm_shared_production_ids'
    )
    def _compute_rm_production_count(self):
        for order in self:
            order.mrp_production_count = len(order._rm_linked_finished_mos())

    def _rm_linked_finished_mos(self):
        self.ensure_one()
        Production = self.env['mrp.production']
        linked = self.order_line.rm_production_ids
        if self.name:
            linked |= Production.search([('origin', '=', self.name), ('company_id', '=', self.company_id.id)])
        return linked.filtered(lambda mo: mo.rm_rack_stage != 'support')

    def _rm_package_labels(self):
        self.ensure_one()
        packages = {}
        for line in self.order_line.filtered(lambda l: l.rack_type and not l.rm_cancelled):
            person = line.person_id or self.person_id or self.partner_id
            snapshot = line.rm_snapshot or {}
            pack = packages.setdefault(person.id, dict(
                person=snapshot.get('person_name') or person.name,
                rank=snapshot.get('person_rank') or person.rank_id.name or '',
                bp=snapshot.get('person_bp') or person.id_number or '',
                workplace=person.current_workplace.name or '',
                code='RM-%s-%s' % (self.id, person.id), quantities=Counter(), pins=Counter()))
            pack['quantities'][line.rack_type] += line.product_uom_qty
            if line.rack_type == 'ribbon':
                pin = ({'pin': _('Pin'), 'velcro': _('Velcro')}.get(line.rm_fastening_type)
                       if not line.rm_fastening_override else False)
                pin = pin or snapshot.get('pin_name') or line._rm_option_label('pin') or ''
                pack['pins'][pin] += line.product_uom_qty
        return list(packages.values())

    def action_print_rack_report(self):
        self.ensure_one()
        if not any(line.is_rack_line for line in self.order_line if not line.display_type):
            raise UserError(_('This Sale Order has no Ribbon Rack or Medal Rack lines.'))
        return self.env.ref('ribbon_medal.action_report_rack_order').report_action(self)

    def action_view_manufacturing_orders(self):
        self.ensure_one()
        productions = self._rm_linked_finished_mos()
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
            lines = order.order_line.filtered('rack_type')
            remaining = Counter(line.product_id.id for line in lines if not line.rm_snapshot)
            # A transaction-local cache for repeated catalogue products in this order only.
            catalogue = {}
            for line in lines:
                if not (line.person_id or order.person_id):
                    raise UserError(_('Select a person on every rack line.'))
                if line.rm_snapshot:
                    continue
                product_id = line.product_id.id
                remaining[product_id] -= 1
                if remaining[product_id]:
                    shared = catalogue.setdefault(product_id, {})
                else:
                    shared = catalogue.pop(product_id, None)
                line._rm_freeze_design(catalogue_cache=shared)
        result = super().action_confirm()
        for order in self.filtered(lambda order: order.state == 'sale'):
            moves = order._rm_confirmed_rack_delivery_moves()
            moves._rm_reserve_on_confirmation()
            order._rm_record_confirmed_usage()
        return result

    def _rm_record_confirmed_usage(self):
        """One use per confirmed recipient line. An extra stock unit is not another recipient."""
        self.ensure_one()
        pending = self.order_line.filtered(
            lambda line: line.rack_type and line.rm_snapshot and not line.rm_cancelled
            and not line.rm_usage_recorded)
        if not pending:
            return
        counts = defaultdict(Counter)
        for line in pending:
            model = 'rm.rack.product' if line.rack_type == 'ribbon' else 'rm.medal.rack'
            counts[model][line.rm_snapshot.get('base_product') or line.product_id.id] += 1
        now = fields.Datetime.now()
        for model, products in counts.items():
            racks = self.env[model].search([('product_id', 'in', list(products))], order='id')
            parts = Counter()
            by_total = defaultdict(list)
            for rack in racks:
                amount = products[rack.product_id.id]
                by_total[rack.use_count + amount].append(rack.id)
                if model == 'rm.rack.product':
                    for row in rack.rack_line_ids:
                        parts[row.line_id.id] += amount
                else:
                    parts[rack.part_id.id] += amount
            for total, ids in by_total.items():
                racks.browse(ids).write({'use_count': total, 'last_used_date': now})
            part_model = 'rm.rack.line' if model == 'rm.rack.product' else 'rm.medal.part'
            components = self.env[part_model].browse(sorted(filter(None, parts)))
            by_total.clear()
            for part in components:
                by_total[part.use_count + parts[part.id]].append(part.id)
            for total, ids in by_total.items():
                components.browse(ids).write({'use_count': total, 'last_used_date': now})
        pending._rm_write_control({'rm_usage_recorded': True})

    def _rm_confirmed_rack_delivery_moves(self):
        moves = self.env['stock.move']
        for order in self:
            lines = order.order_line.filtered(
                lambda line: (
                    line.rack_type
                    and not line.rm_cancelled
                    and not (
                        line.rack_unit_id or line.tunic_medal_rack_unit_id or line.meskit_medal_rack_unit_id
                    )
                )
            )
            moves |= lines._rm_ensure_delivery()
        return moves

    def action_rm_open_or_create_delivery(self):
        self.ensure_one()
        self.check_access('write')
        self.order_line._rm_require_role('sales')
        if self.state != 'sale':
            raise UserError(_('Confirm the sale order first.'))
        pickings = self._rm_confirmed_rack_delivery_moves().picking_id | self.picking_ids
        pickings = pickings.filtered(
            lambda picking: picking.picking_type_code == 'outgoing' and picking.state != 'cancel'
        )
        if not pickings:
            raise UserError(_('This sale order has no active rack lines eligible for delivery.'))
        if len(pickings) == 1:
            return {
                'type': 'ir.actions.act_window',
                'res_model': 'stock.picking',
                'res_id': pickings.id,
                'view_mode': 'form',
                'target': 'current',
            }
        return {
            'type': 'ir.actions.act_window',
            'res_model': 'stock.picking',
            'view_mode': 'list,form',
            'domain': [('id', 'in', pickings.ids)],
            'target': 'current',
        }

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
        wizard = self.env['rm.sale.line.person.wizard'].create(
            {'order_id': self.id, 'rack_type': rack_type, 'person_id': self.person_id.id}
        )
        return {
            'type': 'ir.actions.act_window',
            'name': _('Configure Rack'),
            'res_model': wizard._name,
            'res_id': wizard.id,
            'view_mode': 'form',
            'target': 'new',
        }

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
