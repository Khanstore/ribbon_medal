def _recipe_signature(node):
    return (
        node['product'],
        node['uom'],
        tuple(sorted((child['qty'], _recipe_signature(child)) for child in node['children'])),
    )


def _assemblies(node, result):
    for child in node['children']:
        if child['children']:
            result[child['product']] = child
            _assemblies(child, result)


def _group(groups, node, instructions='', variant_id=None):
    key = _recipe_signature(node), instructions
    return groups.setdefault(
        key,
        {
            'name': node['name'],
            'uom': node['uom'],
            'required': 0.0,
            'stock': 0.0,
            'made': 0.0,
            'make': 0.0,
            'waiting': 0.0,
            'recipients': [],
            'instructions': instructions,
            'variant_id': variant_id or node['product'],
        },
    )


def _add_material(materials, product_id, uom_id, name, quantity, reserved=0):
    row = materials.setdefault(
        (product_id, uom_id),
        {
            'product_id': product_id,
            'uom': uom_id,
            'name': name,
            'required': 0.0,
            'reserved': 0.0,
        },
    )
    row['required'] += quantity
    row['reserved'] += min(quantity, reserved)


def _display_qty(quantity):
    return ('%.8f' % quantity).rstrip('0').rstrip('.') if quantity else '0'
