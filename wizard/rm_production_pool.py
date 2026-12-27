"""Cross-order production planning, scoped to one company's warehouse."""
from hashlib import sha256

from odoo import _, api, fields, models, Command
from odoo.exceptions import AccessError, UserError
from odoo.tools.float_utils import float_compare

from ..tools.production_pool import allocate_run, group_key, plan_stock, priority_key


class ProductionPool(models.TransientModel):
    _name = 'rm.production.pool'
    _description = 'Combined rack production planner'

    warehouse_id = fields.Many2one('stock.warehouse', required=True,
        default=lambda self: self.env['stock.warehouse'].search(
            [('company_id', '=', self.env.company.id)], limit=1))
    group_ids = fields.One2many('rm.production.pool.group', 'wizard_id', string='Production requirements')
    loaded = fields.Boolean(readonly=True)
    notice = fields.Text(readonly=True)

    def _check(self):
        self.ensure_one()
        self.check_access('write')
        if not self.env.su and not all(self.env.user.has_group('ribbon_medal.group_rm_' + role)
                                      for role in ('sales', 'production')):
            raise AccessError(_('Rack Sales and Rack Production permissions are required to plan production.'))
        self.warehouse_id.check_access('read')
        if (self.warehouse_id.company_id != self.env.company
                or not self.warehouse_id.manu_type_id
                or self.warehouse_id.delivery_steps != 'ship_only'):
            raise UserError(_('Select a one-step delivery manufacturing warehouse in the active company.'))

    def _candidates(self):
        self._check()
        lines = self.env['sale.order.line'].search([
            ('order_id.state', '=', 'sale'), ('order_id.warehouse_id', '=', self.warehouse_id.id),
            ('company_id', '=', self.env.company.id), ('rack_type', '!=', False),
            ('rm_cancelled', '=', False), ('rm_supply_mode', 'in', ['mixed', 'manufacture']),
            '|', ('rm_started', '=', False), ('rm_pool_managed', '=', True),
        ])
        # Never add work to an open batch, or reuse legacy issued units.
        return lines.filtered(lambda l: l.rm_snapshot and l.rm_snapshot.get('attachments_in_recipe')
            and l.rm_snapshot.get('tree', {}).get('product') == l.product_id.id
            and not (l.rack_unit_id or l.tunic_medal_rack_unit_id or l.meskit_medal_rack_unit_id)
            and not l.rm_production_ids.filtered(lambda m: m.state not in ('done', 'cancel'))
            and (l.rm_pool_managed or not l.rm_production_ids)
            and l._rm_allocated_racks() < l.product_uom_qty)

    def _groups(self, lines):
        warehouse = self.warehouse_id
        products = lines.product_id.with_company(warehouse.company_id).with_context(
            location=warehouse.lot_stock_id.id)
        free = {p.id: max(0, p.free_qty) for p in products}
        groups = {}
        for line in lines.sorted(lambda l: priority_key(l.order_id.commitment_date, l.order_id.date_order, l.id)):
            deposit = bool(line._rm_deposit_quantities())
            key = group_key(line.rack_type, line.rm_supply_mode, line.rm_instructions,
                            line.rm_snapshot['tree'], line.id if deposit else 0)
            allocated = int(line._rm_allocated_racks())
            if deposit and allocated:
                raise UserError(_('A customer-medal line already has a stock allocation. Review that order first.'))
            qty = int(line.product_uom_qty)
            demand, stock = plan_stock(qty, allocated, free[line.product_id.id],
                                      line.rm_supply_mode == 'mixed' and not deposit)
            free[line.product_id.id] -= stock
            group = groups.setdefault(key, dict(lines=[], product=line.product_id, kind=line.rack_type,
                mode=line.rm_supply_mode, notes=line.rm_instructions or '', deposit=deposit,
                due=line.order_id.commitment_date, stock=0, demand=0, outstanding=0))
            group['lines'].append((line, demand, stock, allocated))
            group['stock'] += stock
            group['demand'] += demand
            group['outstanding'] += qty - allocated
        for group in groups.values():
            group['fingerprint'] = sha256(repr([(l.id, need, stock, allocated, l.order_id.commitment_date,
                l.order_id.date_order) for l, need, stock, allocated in group['lines']]).encode()).hexdigest()
        return groups

    def _open(self):
        return dict(type='ir.actions.act_window', name=_('Combined Production Planner'),
                    res_model=self._name, res_id=self.id, view_mode='form', target='new')

    def action_load(self):
        self._check()
        groups = self._groups(self._candidates())
        rows = [Command.clear()]
        for key, group in groups.items():
            rows.append(Command.create(dict(key=key, fingerprint=group['fingerprint'],
                product_id=group['product'].id, rack_type=group['kind'], supply_mode=group['mode'],
                instructions=group['notes'], deposit=group['deposit'], due=group['due'],
                recipients=len(group['lines']), outstanding=group['outstanding'],
                stock=group['stock'], demand=group['demand'], quantity=group['demand'])))
        self.write(dict(group_ids=rows, loaded=True, notice=_(
            'Pending confirmed demand, excluding existing stock reservations and open MOs. '
            'Change Make Now to create a smaller run. Reopen after completing it to plan the remainder. '
            'Customer-owned medals stay in a separate full-quantity run.')))
        return self._open()

    @api.onchange('warehouse_id')
    def _reset(self):
        self.group_ids = [Command.clear()]
        self.loaded = False

    def _destinations_for_quantity(self, moves, quantity):
        """Cap each linked destination at the planned output, not the whole open order.
        
        Splitting only the unreserved residual preserves prior reservations and prevents
        Odoo's normal assignment order from changing which recipient gets a partial run.
        """
        destinations = self.env['stock.move']
        for move in moves.sorted('id'):
            if not quantity:
                break
            if move.product_uom != move.product_id.uom_id:
                raise UserError(_('Rack deliveries must use the finished product inventory unit.'))
            unreserved = move.product_uom_qty - move.quantity
            if unreserved <= 0:
                continue
            amount = min(quantity, unreserved)
            if amount != int(amount):
                raise UserError(_('Review the fractional reservation before planning this rack.'))
            if amount < unreserved:
                original_demand = move.product_uom_qty
                original_reserved = move.quantity
                split_qty = unreserved - amount
                values = move._split(split_qty)
                if not values:
                    raise UserError(_('Could not split the outstanding rack demand.'))
                for val in values:
                    val.update(move_orig_ids=[Command.clear()], rm_order_line_id=move.rm_order_line_id.id)
                remainder = self.env['stock.move'].create(values)
                remainder._action_confirm(merge=False)
                rounding = move.product_uom.rounding
                if (float_compare(move.product_uom_qty, original_reserved + amount,
                                  precision_rounding=rounding) != 0
                    or float_compare(move.quantity, original_reserved, precision_rounding=rounding) != 0
                    or float_compare(sum(remainder.mapped('product_uom_qty')), split_qty,
                                     precision_rounding=rounding) != 0
                    or float_compare(move.product_uom_qty + sum(remainder.mapped('product_uom_qty')),
                                     original_demand, precision_rounding=rounding) != 0):
                    raise UserError(_('Odoo could not retain the reservation while splitting the run. Try a full-recipient run.'))
            destinations |= move
            quantity -= amount
        if quantity:
            raise UserError(_('The reserved quantities changed. Reload the planner.'))
        return destinations

    def action_create(self):
        self._check()
        self.env.cr.execute('SELECT id FROM rm_production_pool WHERE id=%s FOR UPDATE', [self.id])
        if not self.env.cr.fetchone():
            raise UserError(_('This planning request has already been processed.'))
        self.invalidate_recordset()
        selected = self.group_ids.filtered('selected')
        if not selected:
            raise UserError(_('Select at least one production group.'))
        candidates = self._candidates()
        candidates._rm_lock()
        groups = self._groups(self._candidates() & candidates)
        if len(set(selected.mapped('key'))) != len(selected):
            raise UserError(_('Duplicate production group. Reload the planner.'))
        # All rows are revalidated on the server; never trust editable transient values.
        for row in selected:
            group = groups.get(row.key)
            if not group or group['fingerprint'] != row.fingerprint:
                raise UserError(_('Orders or stock changed. Reload the planner before creating production.'))
            demand = group['demand']
            if (not 0 <= row.quantity <= demand or row.extra < 0
                or (row.extra and (row.quantity != demand or not demand))
                or (group['deposit'] and (row.quantity != demand or row.extra))):
                raise UserError(_('Check Make Now and Extra Stock. Extras require the full run; deposits cannot be split.'))
        selected_keys = set(selected.mapped('key'))
        selected_products = {groups[row.key]['product'].id for row in selected if groups[row.key]['stock']}
        if any(key not in selected_keys and g['product'].id in selected_products and g['stock']
               for key, g in groups.items()):
            raise UserError(_('Select all groups sharing the same available stock, or reload after reserving it.'))
        # Reserve in the same global priority order used in the preview, including across groups.
        planned_allocations = {row.key: allocate_run([(l.id, need) for l, need, _, _ in groups[row.key]['lines']], row.quantity)
                               for row in selected}
        planned = {line.id: (row, group, need, stock, allocated)
            for row in selected for group in [groups[row.key]]
            for line, need, stock, allocated in group['lines']}
        moves_by_line = {}
        for line in candidates.sorted(lambda l: priority_key(l.order_id.commitment_date, l.order_id.date_order, l.id)):
            if line.id not in planned:
                continue
            row, group, need, stock, allocated = planned[line.id]
            if not stock and line.id not in planned_allocations[row.key]:
                continue
            moves = line.rm_move_ids.filtered(lambda m: m.sale_line_id == line
                and m.picking_id.picking_type_code == 'outgoing' and m.state not in ('done', 'cancel'))
            if not moves:
                moves = line._rm_ensure_delivery().filtered(lambda m: m.state not in ('done', 'cancel'))
            if not moves or not line.product_id.is_storable or any(m.picked for m in moves):
                raise UserError(_('Review picked or missing delivery moves on %s first.') % line.order_id.name)
            line._rm_write_control({'rm_started': True, 'rm_pool_managed': True})
            if line.rm_supply_mode == 'mixed' and not group['deposit'] and stock:
                moves._action_assign()
            actual = int(line._rm_allocated_racks())
            if actual != allocated + stock:
                raise UserError(_('Stock changed during planning. Reload the planner.'))
            if line.order_id.commitment_date:
                moves.write({'date_deadline': line.order_id.commitment_date,
                             'date': line.order_id.commitment_date})
            moves_by_line[line.id] = moves
        roots = self.env['mrp.production']
        for row in selected:
            group = groups[row.key]
            allocation = planned_allocations[row.key]
            if not allocation:
                continue
            # A run's output only feeds the selected recipient moves. Partial demand is planned later.
            members = candidates.browse(list(allocation))
            owner = members[0]
            destination_ids = []
            for line_id, amount in allocation.items():
                destination_ids.extend(self._destinations_for_quantity(moves_by_line[line_id], amount).ids)
            destinations = self.env['stock.move'].browse(destination_ids)
            total = row.quantity + row.extra
            tree = owner._rm_tree_for_quantity(production_qty=total)
            source = ' + '.join(dict.fromkeys(members.order_id.mapped('name')))
            mo = owner._rm_manufacture_tree(tree, total, destinations,
                force=owner.rm_supply_mode == 'manufacture',
                batch_lines=members, pool_allocations=allocation, pool_origin=source)
            if row.extra:
                owner._rm_write_control({'rm_extra_produced_qty': owner.rm_extra_produced_qty + row.extra})
            roots |= mo
        self.unlink()
        if not roots:
            return {'type': 'ir.actions.act_window_close'}
        return dict(type='ir.actions.act_window', name=_('Combined manufacturing runs'),
                    res_model='mrp.production', view_mode='list,form',
                    domain=[('id', 'in', roots.ids)], target='current')


class ProductionPoolGroup(models.TransientModel):
    _name = 'rm.production.pool.group'
    _description = 'Grouped exact rack requirements'
    wizard_id = fields.Many2one('rm.production.pool', required=True, ondelete='cascade')
    key = fields.Char(readonly=True)
    fingerprint = fields.Char(readonly=True)
    selected = fields.Boolean(default=True)
    product_id = fields.Many2one('product.product', readonly=True)
    rack_type = fields.Selection([('ribbon', 'Ribbon Rack'), ('tunic_medal', 'Tunic Medal'),
        ('meskit_medal', 'Messkit Medal')], readonly=True)
    supply_mode = fields.Selection([('mixed', 'Stock + Produce'), ('manufacture', 'Produce All')], readonly=True)
    instructions = fields.Text(readonly=True)
    deposit = fields.Boolean(readonly=True, string='Customer Medals')
    due = fields.Datetime(readonly=True, string='First Delivery')
    recipients = fields.Integer(readonly=True)
    outstanding = fields.Integer(readonly=True, string='Outstanding')
    stock = fields.Integer(readonly=True, string='New Stock Allocation')
    demand = fields.Integer(readonly=True, string='To Manufacture')
    quantity = fields.Integer(string='Make Now')
    extra = fields.Integer(string='Extra Stock')
