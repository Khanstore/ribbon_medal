from odoo import api, SUPERUSER_ID


def migrate(cr, version):
    env = api.Environment(cr, SUPERUSER_ID, {})
    Part = env['rm.medal.part'].with_context(active_test=False)
    cursor = 0
    while True:
        parts = Part.search([('id', '>', cursor)], order='id', limit=250)
        if not parts:
            break
        parts._compute_display_identity()
        for part in parts:
            # Rename the existing combination value, never replace its variant.
            values = part.product_id.product_template_attribute_value_ids.filtered(
                lambda value: value.attribute_id.name == 'Medal Part Combination'
            ).product_attribute_value_id
            if len(values) == 1:
                label = '%s: %s' % ('Tunic' if part.size == 'l' else 'Meskit', part.display_identity)
                collision = env['product.attribute.value'].search([
                    ('attribute_id', '=', values.attribute_id.id),
                    ('name', '=', label), ('id', '!=', values.id)], limit=1)
                if not collision and values.name != label:
                    values.name = label
        cursor = parts[-1].id
        env.flush_all()
        env.invalidate_all(flush=False)
