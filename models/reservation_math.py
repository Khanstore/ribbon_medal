"""Small pure helpers shared by reservation transfer and regression checks."""


def replacement_quantity(transferred, existing_shortage, exclusive_incoming):
    return max(0.0, transferred - max(0.0, exclusive_incoming - existing_shortage))


def recipe_node(tree, product_id):
    if tree.get('product') == product_id:
        return tree
    for child in tree.get('children', []):
        found = recipe_node(child, product_id)
        if found:
            return found
    return None
