"""Backfill waiting transfers for unstarted, frozen 2.7.29 rack requirements."""
import logging
from odoo import api, SUPERUSER_ID

_logger = logging.getLogger(__name__)


def migrate(cr, version):
    env = api.Environment(cr, SUPERUSER_ID, {})
    lines = env['sale.order.line'].search([
        ('rack_type', '!=', False), ('order_id.state', '=', 'sale'),
        ('rm_snapshot', '!=', False), ('rm_started', '=', False),
        ('rm_cancelled', '=', False), ('product_uom_qty', '>', 0),
        ('rack_unit_id', '=', False), ('tunic_medal_rack_unit_id', '=', False),
        ('meskit_medal_rack_unit_id', '=', False)])
    count = 0
    for line in lines:
        if line.order_id.warehouse_id.delivery_steps != 'ship_only':
            _logger.warning('Waiting rack delivery not backfilled for line %s: warehouse requires multiple delivery steps', line.id)
            continue
        existing = line.rm_move_ids.filtered(lambda move: move.sale_line_id == line and move.picking_id.picking_type_id.code == 'outgoing' and move.state != 'cancel')
        if not existing:
            line.with_company(line.company_id)._rm_ensure_delivery()
            count += 1
    _logger.info('Ribbon Medal 2.7.30: prepared %s waiting rack deliveries without reservations or MOs', count)
