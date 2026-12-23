from odoo import SUPERUSER_ID, api


# Apply changed defaults only when the shop still has the shipped value.
_UNIT_EDITS = (
    ('unit_police_sylhet_range', 'name', 'sylhet Range', 'Sylhet Range'),
    ('unit_police_barisal_range', 'name', 'Barisal Range', 'Barishal Range'),
    ('unit_police_wari_zone_dmp', 'parent_id', 'ribbon_medal.unit_police_dmp_hq', 'ribbon_medal.unit_police_wari_division_dmp'),
    ('unit_police_munshiganj_district', 'name', 'SP Munshigonj', 'SP, Munshiganj'),
    ('unit_police_nabinagar_dhaka', 'name', 'Nabi nagar Thana', 'Nabinagar Thana'),
    ('unit_police_nabinagar_dhaka', 'parent_id', 'ribbon_medal.unit_police_dhaka_district', 'ribbon_medal.unit_police_brahmanbaria_district'),
    ('unit_police_paltan_dmp', 'parent_id', 'ribbon_medal.unit_police_dmp_hq', 'ribbon_medal.unit_police_motijheel_division_dmp'),
    ('unit_police_shirajdikhan_munshigonj', 'name', 'Shirajdikhan Thana', 'Sirajdikhan Thana'),
    ('unit_police_sreenagar_munshigonj', 'name', 'Sree nagar Thana', 'Sreenagar Thana'),
)


def _quantity(qty, unit, gram):
    if unit and unit.category_id == gram.category_id:
        return unit._compute_quantity(qty, gram, round=False)
    # The previous recipes specified one portion for each cell.
    return qty


def _update_gum(env):
    gram = env.ref('uom.product_uom_gram')
    gum = env.ref('ribbon_medal.product_set_gum')
    legacy = env.ref('ribbon_medal.product_set_gum_legacy_81', raise_if_not_found=False)
    original = legacy or gum
    old_unit = original.uom_id
    if gum.uom_id != gram or gum.uom_po_id != gram:
        gum.write({'uom_id': gram.id, 'uom_po_id': gram.id})
    if legacy and not legacy.name.endswith(' (legacy stock)'):
        legacy.write({'name': legacy.name + ' (legacy stock)'})
    rules = env['rm.set.template.component'].search([
        ('default_product_id', '=', original.id)])
    for rule in rules:
        rule.write({'default_product_id': gum.id, 'uom_id': gram.id,
                    'quantity': _quantity(rule.quantity, rule.uom_id or old_unit, gram)})
    # Change only BoMs owned by this module. Existing moves and frozen orders
    # continue to refer to the product and unit they originally consumed.
    lines = env['mrp.bom.line'].search([
        ('product_id', 'in', original.product_variant_ids.ids)])
    if not lines:
        return
    owned = set()
    domain = [('bom_id', 'in', lines.bom_id.ids)]
    for model in ('rm.rack.line', 'rm.medal.part', 'rm.rack.product',
                  'rm.medal.rack', 'rm.set.order'):
        owned.update(env[model].search(domain).bom_id.ids)
    for line in lines:
        if line.bom_id.id in owned:
            line.write({'product_id': gum.product_variant_id.id,
                        'product_uom_id': gram.id,
                        'product_qty': _quantity(line.product_qty, line.product_uom_id, gram)})


def migrate(cr, version):
    if not version:
        return
    env = api.Environment(cr, SUPERUSER_ID, {'active_test': False})
    for key, field, prior, current in _UNIT_EDITS:
        unit = env.ref('ribbon_medal.' + key)
        if field == 'parent_id':
            prior, current = env.ref(prior), env.ref(current)
        if unit[field] == prior:
            unit.write({field: current.id if field == 'parent_id' else current})
    _update_gum(env)
