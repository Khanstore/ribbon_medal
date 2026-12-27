import json
from collections import defaultdict

from odoo import _, fields, models
from odoo.exceptions import UserError


class SaleOrder(models.Model):
    _inherit = 'sale.order'

    rm_delivery_picking_id = fields.Many2one('stock.picking', copy=False, readonly=True, check_company=True)

    def _rm_bulk_start_lines(self):
        self.ensure_one()
        return self.order_line.filtered(
            lambda line: (
                line.rack_type
                and not line.rm_started
                and not line.rm_cancelled
                and not (line.rack_unit_id or line.tunic_medal_rack_unit_id or line.meskit_medal_rack_unit_id)
            )
        )

    def action_rm_combined_production(self):
        self.ensure_one()
        self.check_access('read')
        wizard = self.env['rm.production.pool'].create({'warehouse_id': self.warehouse_id.id})
        return wizard.action_load()

    def action_rm_preview_bulk_production(self):
        return self._rm_open_production_preview()

    def _rm_open_production_preview(self, selected=None):
        self.ensure_one()
        self.check_access('write')
        self.order_line._rm_require_role('sales')
        if self.state != 'sale':
            raise UserError(_('Confirm the sales order first.'))
        vals = {'order_id': self.id}
        if selected:
            if selected not in self._rm_bulk_start_lines():
                raise UserError(_('This rack is no longer waiting for production.'))
            vals.update(selected_id=selected.id, extra_ids=[(0, 0, {'line_id': selected.id})])
        wizard = self.env['rm.bulk.production.preview'].create(vals)
        return {
            'type': 'ir.actions.act_window',
            'res_model': wizard._name,
            'res_id': wizard.id,
            'view_mode': 'form',
            'target': 'new',
            'name': _('Start with Extra Stock') if selected else _('Start Bulk Production'),
        }

    def _rm_start_bulk_production(self, extras=None, selected=None):
        self.ensure_one()
        self.check_access('write')
        lines = self._rm_bulk_start_lines()
        if selected:
            lines = lines & selected
        extras = extras or {}
        lines._rm_require_role('sales')
        lines._rm_lock()
        lines = self._rm_bulk_start_lines() & lines
        if self.state != 'sale' or not lines:
            raise UserError(_('There are no confirmed rack lines waiting to start.'))
        if extras:
            lines._rm_require_role('production')
            if not set(extras).issubset(lines.ids):
                raise UserError(_('Production changed. Reopen the preview before adding stock.'))
            for line in lines:
                if line.id in extras and (line.rm_supply_mode == 'stock' or
                        type(extras[line.id]) is not int or extras[line.id] <= 0):
                    raise UserError(_('Use positive extra quantities on manufacturing lines only.'))
        # The whole set is already locked. Keep allocations per line and in stock priority order.
        delivery = lines._rm_ensure_delivery().grouped(lambda move: move.rm_order_line_id.id)
        batches = defaultdict(list)
        for line in lines.sorted(lambda item: (item.rm_supply_mode != 'stock', item.id)):
            tree, missing, moves = line._rm_start_allocation(delivery_moves=delivery.get(line.id))
            extra = extras.get(line.id, 0)
            if extra:
                if not missing:
                    raise UserError(_('Stock now covers this line. Use Manufacture for Stock instead.'))
                # Scale the intact recipe first. Deduct the customer's total deposit only once.
                missing += extra
                tree = line._rm_tree_for_quantity(production_qty=missing)
                line._rm_write_control({'rm_extra_produced_qty': extra})
            if not missing:
                continue
            if line._rm_deposit_quantities():
                # Customer-supplied materials belong to one recipient.
                line._rm_manufacture_tree(tree, missing, moves, force=line.rm_supply_mode == 'manufacture')
                continue
            key = (
                line.rack_type,
                line.rm_supply_mode,
                line.rm_instructions or '',
                json.dumps(line.rm_snapshot['tree'], sort_keys=True),
            )
            batches[key].append((line, tree, missing, moves))
        for batch in batches.values():
            owner, tree, _qty, _moves = batch[0]
            recipients = lines.browse([line.id for line, _tree, _qty, _moves in batch])
            # Preserve the ordered union without rebuilding a growing recordset per recipient.
            destination_ids = {}
            by_quantity = defaultdict(list)
            quantity = 0
            for line, _tree, missing, moves in batch:
                destination_ids.update(dict.fromkeys(moves.ids))
                quantity += missing
                if len(batch) > 1:
                    by_quantity[missing].append(line.id)
            destinations = self.env['stock.move'].browse(list(destination_ids))
            for amount, line_ids in by_quantity.items():
                lines.browse(line_ids)._rm_write_control({'rm_batch_make_qty': amount})
            owner._rm_manufacture_tree(
                tree,
                quantity,
                destinations,
                force=owner.rm_supply_mode == 'manufacture',
                batch_lines=recipients if len(batch) > 1 else None,
            )
        if extras:
            self.message_post(body=_('Additional racks for stock: %s') % sum(extras.values()))
        self.message_post(body=_('Started fulfillment for %s rack lines.') % len(lines))
        if self.order_line.rm_production_ids:
            action = self.action_view_manufacturing_orders()
            action['name'] = _('Production for %s') % self.name
            return action
        return self.action_rm_open_or_create_delivery()

    def _rm_get_delivery_picking(self, line):
        self.ensure_one()
        order = self.with_company(self.company_id)
        warehouse = order.warehouse_id
        if warehouse.delivery_steps != 'ship_only':
            raise UserError(_('Use a warehouse configured for one-step delivery for rack fulfillment.'))

        order.flush_recordset(['procurement_group_id', 'rm_delivery_picking_id'])
        self.env.cr.execute('SELECT id FROM sale_order WHERE id = %s FOR UPDATE', [order.id])
        order.invalidate_recordset(['procurement_group_id', 'rm_delivery_picking_id'])
        if not order.procurement_group_id:
            values = dict(line._prepare_procurement_group_vals(), sale_id=order.id)
            order.procurement_group_id = order.env['procurement.group'].create(values)
        elif not order.procurement_group_id.sale_id:
            order.procurement_group_id.sale_id = order
        elif order.procurement_group_id.sale_id != order:
            raise UserError(_('The delivery procurement group is linked to a different sale order.'))

        values = {
            'company_id': order.company_id.id,
            'group_id': order.procurement_group_id.id,
            'picking_type_id': warehouse.out_type_id.id,
            'partner_id': order.partner_shipping_id.id,
            'location_id': warehouse.lot_stock_id.id,
            'location_dest_id': order.partner_shipping_id.property_stock_customer.id,
        }
        Picking = order.env['stock.picking']
        domain = [(field, '=', value) for field, value in values.items()]
        domain += [('state', 'not in', ('done', 'cancel')), ('return_id', '=', False)]
        picking = order.rm_delivery_picking_id.filtered_domain(domain) or Picking.search(
            domain, order='id', limit=1
        )
        if not picking:
            picking = Picking.create(dict(values, origin=order.name))
        if picking != order.rm_delivery_picking_id:
            # Persist the choice on the locked order so concurrent retries see the same transfer.
            order.rm_delivery_picking_id = picking
        return picking

    def action_cancel(self):
        self.order_line.filtered(
            lambda l: l.rack_type and not l.rm_cancelled and (l.rm_snapshot or l.rm_move_ids)
        ).action_rm_cancel()
        return super().action_cancel()
