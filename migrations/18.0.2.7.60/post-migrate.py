from collections import defaultdict

from odoo import SUPERUSER_ID, api


def migrate(cr, version):
    env = api.Environment(cr, SUPERUSER_ID, {'active_test': False, 'bin_size': False})
    racks = env['rm.medal.rack']
    if not racks._rm_pil_available():
        raise RuntimeError('Pillow is required to rebuild stored medal rack images.')

    # Confirmed configured products copied their base rack picture on creation.
    cr.execute("""
        SELECT DISTINCT (rm_snapshot->>'base_product')::integer, product_id
          FROM sale_order_line
         WHERE rack_type IN ('tunic_medal', 'meskit_medal')
           AND rm_snapshot->>'base_product' IS NOT NULL
           AND product_id <> (rm_snapshot->>'base_product')::integer
    """)
    copies = defaultdict(list)
    for base, configured in cr.fetchall():
        copies[base].append(configured)

    last_id = 0
    while True:
        batch = racks.search([('id', '>', last_id), ('product_id', '!=', False)],
                             order='id', limit=100)
        if not batch:
            break
        for rack in batch:
            product = rack.product_id
            previous = product.image_variant_1920
            if not previous:
                continue
            image = rack._rm_render_rack_image(rack._get_own_row())
            if image == previous:
                continue
            for configured in env['product.product'].browse(copies[product.id]).exists():
                template = configured.product_tmpl_id
                if template.rm_configuration_key and template.image_1920 == previous:
                    template.image_1920 = image
            product.image_variant_1920 = image
        last_id = batch[-1].id
        env.invalidate_all()
