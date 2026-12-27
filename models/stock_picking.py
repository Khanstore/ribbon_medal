# -*- coding: utf-8 -*-
from collections import defaultdict

from markupsafe import Markup
from odoo import _, api, fields, models


class StockPicking(models.Model):
    _inherit = 'stock.picking'

    sale_order_ref_id = fields.Many2one(
        'sale.order',
        string='Sale Order',
        compute='_compute_sale_order_ref',
        store=True,
        help='Sale Order linked to this delivery.',
    )

    rm_packing_summary = fields.Html(compute='_compute_rm_packing_summary', sanitize=False)

    @api.depends(
        'picking_type_code',
        'move_ids.state',
        'move_ids.product_id.display_name',
        'move_ids.product_uom_qty',
        'move_ids.product_uom.name',
        'move_ids.rm_order_line_id.rack_type',
        'move_ids.rm_order_line_id.rm_snapshot',
        'move_ids.rm_order_line_id.person_id.display_name',
    )
    def _compute_rm_packing_summary(self):
        for picking in self:
            picking.rm_packing_summary = False
            if picking.picking_type_code != 'outgoing':
                continue
            moves = picking.move_ids.filtered(lambda move: move.state != 'cancel')
            if not moves.rm_order_line_id:
                continue

            groups = defaultdict(list)
            for move in moves.sorted('id'):
                line = move.rm_order_line_id
                recipient = (line.rm_snapshot or {}).get('person_name') or line.person_id.display_name
                groups[line.rack_type].append(
                    Markup('<tr><td>%s</td><td>%s</td><td class="text-end">%s %s</td></tr>')
                    % (
                        recipient or '',
                        move.product_id.display_name,
                        '%g' % move.product_uom_qty,
                        move.product_uom.name,
                    )
                )
            sections = []
            for kind, label in (
                ('ribbon', _('Ribbons')),
                ('tunic_medal', _('Tunic Medals')),
                ('meskit_medal', _('Meskit Medals')),
                (False, _('Other Products')),
            ):
                if groups[kind]:
                    sections.append(
                        Markup(
                            '<h5>%s</h5><table class="table table-sm"><thead><tr><th scope="col">%s</th>'
                            '<th scope="col">%s</th><th scope="col" class="text-end">%s</th></tr></thead>'
                            '<tbody>%s</tbody></table>'
                        )
                        % (
                            label,
                            _('Recipient'),
                            _('Product / Rack Design'),
                            _('Demand'),
                            Markup('').join(groups[kind]),
                        )
                    )
            picking.rm_packing_summary = Markup('').join(sections)

    @api.depends('sale_id', 'origin', 'company_id')
    def _compute_sale_order_ref(self):
        SaleOrder = self.env['sale.order']
        for picking in self:
            order = picking.sale_id if 'sale_id' in picking._fields else False
            if not order and picking.origin:
                order = SaleOrder.search(
                    [('name', '=', picking.origin.strip()), ('company_id', '=', picking.company_id.id)],
                    limit=1,
                )
            picking.sale_order_ref_id = order

    def _rm_related_productions(self):
        """Every top-level Rack/Medal Rack MO tied to this delivery's
        sale order - one per rack-type line, via that line's own
        specific unit's mrp_production_id (rack_unit_id /
        tunic_medal_rack_unit_id / meskit_medal_rack_unit_id) - that
        isn't done or cancelled yet.

        This legacy lookup is now used only to prevent premature handover.
        It never completes production and considers only this picking's lines.
        """
        self.ensure_one()
        order = self.sale_id
        if not order:
            return self.env['mrp.production']
        productions = self.env['mrp.production']
        for line in self.move_ids.filtered(lambda move: move.state not in ('done', 'cancel')).sale_line_id:
            unit = line.rack_unit_id or line.tunic_medal_rack_unit_id or line.meskit_medal_rack_unit_id
            if unit and unit.mrp_production_id:
                productions |= unit.mrp_production_id
        return productions.filtered(lambda p: p.state not in ('done', 'cancel'))
