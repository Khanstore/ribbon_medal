from odoo import api, SUPERUSER_ID
from odoo.addons.ribbon_medal.models.rm_point_rates import seed_rates


def migrate(cr, version):
    seed_rates(api.Environment(cr, SUPERUSER_ID, {}))
