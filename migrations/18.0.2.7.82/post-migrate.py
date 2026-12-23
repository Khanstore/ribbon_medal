from odoo import api, SUPERUSER_ID


def migrate(cr, version):
    if not version:
        return
    env = api.Environment(cr, SUPERUSER_ID, {})
    # Ranks are noupdate. Keep the same database IDs and personnel links.
    pc = env.ref('ribbon_medal.Police_ranks_PC')
    pc.write({'name': 'Constable', 'code': 'PC', 'seniority_level': 1,
              'force_id': env.ref('ribbon_medal.force_police').id})
    prb = env.ref('ribbon_medal.ribbon_medal_prb_nirapotta')
    missions = env.ref('ribbon_medal.rule_category_missions')
    if prb.rule_category_id != missions:
        prb.write({'rule_category_id': missions.id})
