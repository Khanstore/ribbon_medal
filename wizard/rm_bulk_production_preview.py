from collections import defaultdict

from markupsafe import Markup

from odoo import _, api, fields, models


class BulkProductionPreview(models.TransientModel):
    _name = 'rm.bulk.production.preview'
    _description = 'Start Bulk Rack Production'

    order_id = fields.Many2one('sale.order', required=True, readonly=True)
    summary = fields.Html(compute='_compute_summary', sanitize=False)
    can_start = fields.Boolean(compute='_compute_summary')

    @api.depends('order_id')
    def _compute_summary(self):
        for wizard in self:
            order = wizard.order_id
            order.check_access('read')
            lines = order._rm_bulk_start_lines() if order else self.env['sale.order.line']
            products = lines.product_id.with_company(order.company_id).with_context(
                location=order.warehouse_id.lot_stock_id.id) if lines else lines.product_id
            available = {product.id: max(0, product.free_qty) for product in products}
            groups = defaultdict(lambda: [0, 0, 0, 0])
            requirements = defaultdict(float)
            stock_only_short = False

            def add_components(node, factor, use_stock):
                for child in node['children']:
                    quantity = child['qty'] * factor
                    if not quantity:
                        continue
                    if child['children']:
                        if use_stock and child['product'] not in available:
                            product = self.env['product.product'].browse(child['product']).with_company(order.company_id)
                            available[child['product']] = max(0, product.with_context(
                                location=order.warehouse_id.lot_stock_id.id).free_qty)
                        stock = min(available[child['product']], quantity) if use_stock else 0
                        if stock:
                            available[child['product']] -= stock
                        add_components(child, factor * (quantity - stock) / quantity, use_stock)
                    else:
                        requirements[child['product']] += quantity

            for line in lines.sorted(lambda item: (item.rm_supply_mode != 'stock', item.id)):
                stock_only = line.rm_supply_mode == 'stock'
                use_stock = line.rm_supply_mode != 'manufacture' and not line._rm_deposit_quantities()
                quantity = line.product_uom_qty
                allocated = line._rm_allocated_racks() if use_stock else 0
                extra = min(available[line.product_id.id], quantity - allocated) if use_stock else 0
                available[line.product_id.id] -= extra
                stock = allocated + extra
                shortage = quantity - stock
                group = groups[line.product_id.display_name, line.product_id.id]
                group[0] += quantity
                group[1] += stock
                group[2] += 0 if stock_only else shortage
                group[3] += shortage if stock_only else 0
                stock_only_short |= bool(stock_only and shortage)
                if shortage and not stock_only and line.rm_snapshot:
                    tree = line._rm_preview_manufacturing_tree()
                    add_components(tree, shortage / quantity, line.rm_supply_mode != 'manufacture')

            rows = Markup('').join(Markup('<tr><td>%s</td><td>%g</td><td>%g</td><td>%g</td><td>%g</td></tr>')
                % (name, *totals) for (name, _product_id), totals in sorted(groups.items()))
            summary = Markup('<table class="table table-sm"><thead><tr><th>%s</th><th>%s</th><th>%s</th>'
                '<th>%s</th><th>%s</th></tr></thead><tbody>%s</tbody></table>') % (
                _('Rack Design'), _('Ordered'), _('From Stock'), _('To Make'), _('Stock Only Shortage'), rows)
            materials = self.env['product.product'].browse(list(requirements))
            if materials:
                materials = materials.with_company(order.company_id).with_context(location=order.warehouse_id.lot_stock_id.id)
                shortages = []
                for product in materials.sorted('display_name'):
                    shortage = requirements[product.id] - max(0, product.free_qty)
                    if not product.is_storable:
                        shortages.append(Markup('<li>%s · %s</li>') % (product.display_name, _('Enable Track Inventory')))
                    elif shortage > 0:
                        shortages.append(Markup('<li>%s · %g %s</li>') % (
                            product.display_name, shortage, product.uom_id.name))
                if shortages:
                    summary += Markup('<h5>%s</h5><ul>%s</ul>') % (_('Estimated Material Shortages'), Markup('').join(shortages))
            wizard.summary = summary if lines else _('There are no confirmed rack lines waiting to start.')
            if stock_only_short:
                wizard.summary += Markup('<p class="text-danger">%s</p>') % _(
                    'Change the fulfillment choice for stock-only lines with a shortage before starting.')
            wizard.can_start = bool(lines and not stock_only_short)

    def action_start(self):
        self.ensure_one()
        return self.order_id._rm_start_bulk_production()
