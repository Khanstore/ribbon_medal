"""Pure recipe calculations, independent of the ORM."""

from copy import deepcopy


def scaled_recipe(recipe, quantity):
    """Convert per-parent recipe ratios to absolute quantities without mutation."""
    if quantity <= 0 or quantity != int(quantity):
        raise ValueError('Rack quantities must be positive whole numbers.')
    result = deepcopy(recipe)

    def scale(node, factor):
        node['qty'] *= factor
        for child in node['children']:
            scale(child, node['qty'])

    scale(result, quantity)
    return result


def deduct_supplied_medals(recipe, supplied_by_product):
    """Deduct TOTAL supplied medal quantities only from the root medal components.

    Ribbons, attachments and intermediate parts are intentionally untouched.
    The caller provides medal product IDs, never award IDs or ribbon IDs.
    """
    result = deepcopy(recipe)
    remaining = dict(supplied_by_product)
    if any(qty < 0 for qty in remaining.values()):
        raise ValueError('Supplied quantities cannot be negative.')
    for child in result['children']:
        deduction = min(child['qty'], remaining.get(child['product'], 0))
        child['qty'] -= deduction
        remaining[child['product']] = remaining.get(child['product'], 0) - deduction
    if any(qty > 0 for qty in remaining.values()):
        raise ValueError('Supplied medals exceed the frozen design requirement.')
    return result
