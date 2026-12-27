"""Dimensional validation without inventing weight/count conversion ratios."""


def inventory_quantity(product, quantity, source_uom):
    target = product.uom_id
    source = source_uom or target
    if source.category_id != target.category_id:
        raise ValueError(
            'Material unit mismatch for "%s": the recipe uses %s (%s), but the product is stocked in %s (%s). '
            'Open Material Unit Review or correct the Set Template / product. Weight and unit counts cannot be converted automatically.'
            % (
                product.display_name,
                source.display_name,
                source.category_id.display_name,
                target.display_name,
                target.category_id.display_name,
            )
        )
    return source._compute_quantity(quantity, target, round=False)
