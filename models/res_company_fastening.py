from odoo import fields, models

from ..tools.fastening import FASTENINGS


class Company(models.Model):
    _inherit = 'res.company'
    rm_default_fastener = fields.Selection(FASTENINGS, default='pin', string='Default rack fastening')
