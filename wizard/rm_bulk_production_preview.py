from collections import defaultdict

from markupsafe import Markup
from odoo import _, api, fields, models
from odoo.exceptions import UserError


class BulkProductionPreview(models.TransientModel):
    _name = 'rm.bulk.production.preview'
    _description = 'Start Bulk Rack Production'

    order_id = fields.Many2one('sale.order', required=True, readonly=True)
    summary = fields.Html(compute='_compute_summary', sanitize=False)
    can_start = fields.Boolean(compute='_compute_summary')

    selected_id = fields.Many2one('sale.order.line', readonly=True, ondelete='cascade')
    extra_ids = fields.One2many('rm.production.extra', 'wizard_id', string='Extra Production')

    def _extras(self):
        self.ensure_one()
        result = {}
        for entry in self.extra_ids:
            line = entry.line_id
            if not line:
                continue
            if (line.id in result or line.order_id != self.order_id or
                    (self.selected_id and line != self.selected_id) or entry.quantity < 0):
                raise UserError(_('Select each rack once and enter a nonnegative extra quantity.'))
            result[line.id] = entry.quantity
        return {key: value for key, value in result.items() if value}

    @api.depends('order_id', 'selected_id', 'extra_ids.quantity', 'extra_ids.line_id')
    def _compute_summary(self):
        for wizard in self:
            order = wizard.order_id
            order.check_access('read')
            lines = order._rm_bulk_start_lines() if order else self.env['sale.order.line']
            if wizard.selected_id:
                lines = lines & wizard.selected_id
            extras = wizard._extras() if wizard.extra_ids else {}
            products = (
                lines.product_id.with_company(order.company_id).with_context(
                    location=order.warehouse_id.lot_stock_id.id
                )
                if lines
                else lines.product_id
            )
            available = {product.id: max(0, product.free_qty) for product in products}
            groups = defaultdict(lambda: [0, 0, 0, 0])
            requirements = defaultdict(float)
            stock_only_short = False

            def add_components(node, factor, use_stock):
                # Read sibling assembly stock together, then consume it in the original BOM order.
                if use_stock and factor:
                    unknown = dict.fromkeys(
                        child['product'] for child in node['children']
                        if child['children'] and child['qty'] and child['product'] not in available
                    )
                    if unknown:
                        assemblies = products.browse(list(unknown))
                        available.update((item.id, max(0, item.free_qty)) for item in assemblies)
                for child in node['children']:
                    quantity = child['qty'] * factor
                    if not quantity:
                        continue
                    if child['children']:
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
                extra = extras.get(line.id, 0)
                if extra and (stock_only or not shortage):
                    stock_only_short = True
                if shortage and not stock_only and line.rm_snapshot:
                    if extra:
                        group[2] += extra
                        tree = line._rm_tree_for_quantity(production_qty=shortage + extra)
                        add_components(tree, 1, line.rm_supply_mode != 'manufacture')
                    else:
                        tree = line._rm_preview_manufacturing_tree()
                        add_components(tree, shortage / quantity, line.rm_supply_mode != 'manufacture')

            rows = Markup('').join(
                Markup('<tr><td>%s</td><td>%g</td><td>%g</td><td>%g</td><td>%g</td></tr>') % (name, *totals)
                for (name, _product_id), totals in sorted(groups.items())
            )
            summary = Markup(
                '<table class="table table-sm"><thead><tr><th>%s</th><th>%s</th><th>%s</th>'
                '<th>%s</th><th>%s</th></tr></thead><tbody>%s</tbody></table>'
            ) % (
                _('Rack Design'),
                _('Ordered'),
                _('From Stock'),
                _('To Make'),
                _('Stock Only Shortage'),
                rows,
            )
            materials = self.env['product.product'].browse(list(requirements))
            if materials:
                materials = materials.with_company(order.company_id).with_context(
                    location=order.warehouse_id.lot_stock_id.id
                )
                shortages = []
                for product in materials.sorted('display_name'):
                    shortage = requirements[product.id] - max(0, product.free_qty)
                    if not product.is_storable:
                        shortages.append(
                            Markup('<li>%s · %s</li>') % (product.display_name, _('Enable Track Inventory'))
                        )
                    elif shortage > 0:
                        shortages.append(
                            Markup('<li>%s · %g %s</li>')
                            % (product.display_name, shortage, product.uom_id.name)
                        )
                if shortages:
                    summary += Markup('<h5>%s</h5><ul>%s</ul>') % (
                        _('Estimated Material Shortages'),
                        Markup('').join(shortages),
                    )
            wizard.summary = summary if lines else _('There are no confirmed rack lines waiting to start.')
            if extras:
                total = sum(group[2] for group in groups.values())
                additional = sum(extras.values())
                wizard.summary += Markup('<p>%s %g + %s %g = <strong>%s %g</strong></p>') % (
                    _('Required production'), max(0, total - additional), _('Extra for stock'),
                    additional, _('Total production'), total)
            if stock_only_short:
                wizard.summary += Markup('<p class="text-danger">%s</p>') % _(
                    'Review stock-only shortages. Add extras only to lines that still need manufacturing.'
                )
            wizard.can_start = bool(lines and not stock_only_short)

    def action_start(self):
        self.ensure_one()
        self.check_access('read')
        return self.order_id._rm_start_bulk_production(extras=self._extras(), selected=self.selected_id)


class ProductionExtra(models.TransientModel):
    _name = 'rm.production.extra'
    _description = 'Extra rack quantity for ready stock'

    wizard_id = fields.Many2one('rm.bulk.production.preview', required=True, ondelete='cascade')
    line_id = fields.Many2one('sale.order.line', required=True, ondelete='cascade', string='Rack Line')
    person_id = fields.Many2one(related='line_id.person_id', readonly=True)
    product_id = fields.Many2one(related='line_id.product_id', readonly=True)
    ordered = fields.Float(related='line_id.product_uom_qty', string='Ordered', readonly=True)
    quantity = fields.Integer(default=0, string='Extra Production')

