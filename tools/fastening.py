from odoo import _
from odoo.exceptions import UserError

FASTENINGS = [('pin', 'Safety Pin'), ('velcro', 'Velcro')]


def matches(rows, low, high):
    return low <= rows and (not high or rows <= high)


def install_fastener(root, standard_ids, material):
    # Preserve component order and the stock key for an unchanged standard pin.
    children = root['children']
    positions = [i for i, child in enumerate(children) if child['product'] in standard_ids]
    if len(positions) != 1:
        raise UserError(_('Review the FASTENER component on the ribbon rack BOM before confirming.'))
    children[positions[0]] = material
