from odoo.exceptions import UserError
from odoo.tools.float_utils import float_compare


class RackMaterialShortage(UserError):
    """Only this exception opens the Control Centre shortage review."""


def approved_shortage(move, approved):
    item = (approved or {}).get(str(move.id))
    return bool(
        item
        and item['product'] == move.product_id.id
        and item['unit'] == move.product_uom.id
        and item['mo'] == move.raw_material_production_id.id
        and item['location'] == move.location_id.id
        and float_compare(
            move.product_uom_qty - move.quantity,
            item['missing'],
            precision_rounding=move.product_uom.rounding,
        )
        <= 0
    )


class _CompletionPreviewRollback(Exception):
    """Roll back temporary reservations made to calculate the preview."""
