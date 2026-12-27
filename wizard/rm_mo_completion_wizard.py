from odoo import _, fields, models
from odoo.exceptions import AccessError


class RackMOCompletion(models.TransientModel):
    _name = 'rm.mo.completion.wizard'
    _description = 'Complete Rack Manufacturing Orders'

    production_ids = fields.Many2many('mrp.production', readonly=True, required=True)
    supporting_orders = fields.Text(readonly=True)
    shortage_details = fields.Text(readonly=True)

    def _open(self, productions, supporting, shortages):
        wizard = self.create(
            {
                'production_ids': [(6, 0, productions.ids)],
                'supporting_orders': '\n'.join(supporting.mapped('display_name')),
                'shortage_details': '\n'.join('%s — %s: %g %s' % item for item in shortages),
            }
        )
        return {
            'type': 'ir.actions.act_window',
            'name': _('Complete Rack Manufacturing'),
            'res_model': self._name,
            'res_id': wizard.id,
            'view_mode': 'form',
            'target': 'new',
        }

    def action_complete(self):
        self.ensure_one()
        self.check_access('read')
        if not self.env.user.has_group('ribbon_medal.group_rm_production'):
            raise AccessError(_('You do not have permission to complete rack manufacturing.'))
        result = self.production_ids._rm_force_complete()
        return result if isinstance(result, dict) else {'type': 'ir.actions.act_window_close'}
