from odoo import fields, models


class Company(models.Model):
    _inherit = 'res.company'
    rm_new_award_rates = fields.Json(groups='ribbon_medal.group_ribbon_medal_manager')
