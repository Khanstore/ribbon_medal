from odoo import api, SUPERUSER_ID


def migrate(cr, version):
    """Advance only unchanged defaults from the old noupdate XML."""
    env = api.Environment(cr, SUPERUSER_ID, {})
    police = env.ref('ribbon_medal.force_police')
    for code, old in [('IGP', 15), ('Add_IGP', 14), ('DIG', 13), ('Add_DIG', 12)]:
        rank = env.ref('ribbon_medal.Police_ranks_' + code, raise_if_not_found=False)
        if rank and rank.force_id == police and rank.seniority_level == old:
            rank.write({'seniority_level': old + 1})
