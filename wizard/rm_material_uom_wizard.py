from odoo import _, fields, models
from odoo.exceptions import AccessError, UserError


class MaterialUomWizard(models.TransientModel):
    _name = 'rm.material.uom.wizard'
    _description = 'Review Incompatible Material Units'

    line_ids = fields.One2many('rm.material.uom.wizard.line', 'wizard_id')

    def _require_manager(self):
        if not (self.env.su or self.env.user.has_group('ribbon_medal.group_ribbon_medal_manager')):
            raise AccessError(_('Only a Ribbon Medal Manager can correct material units.'))

    def _load_issues(self):
        self.ensure_one()
        self._require_manager()
        rules = self.env['rm.set.template.component'].search(
            [
                ('default_product_id', '!=', False),
                ('uom_id', '!=', False),
                ('default_product_id.company_id', 'in', [False] + self.env.companies.ids),
            ]
        )
        invalid = rules.filtered(
            lambda rule: rule.uom_id.category_id != rule.default_product_id.uom_id.category_id
        )
        self.line_ids = [(5, 0, 0)] + [
            (
                0,
                0,
                {
                    'rule_id': rule.id,
                    'product_id': rule.default_product_id.product_variant_id.id,
                    'source_quantity': rule.quantity,
                    'source_uom_id': rule.uom_id.id,
                    'source_write_date': rule.write_date,
                },
            )
            for rule in invalid
        ]

    def action_refresh(self):
        self._load_issues()
        return {
            'type': 'ir.actions.act_window',
            'res_model': self._name,
            'res_id': self.id,
            'view_mode': 'form',
            'target': 'new',
            'name': _('Material Unit Review'),
        }

    def action_apply(self):
        self.ensure_one()
        self._require_manager()
        selected = self.line_ids.filtered('apply_change')
        if not selected:
            raise UserError(_('Select a rule and enter the correct quantity in its product stock unit.'))
        for row in selected:
            rule = row.rule_id.exists()
            if not rule or rule.write_date != row.source_write_date:
                raise UserError(_('A rule changed since this review opened. Refresh and review it again.'))
            if row.corrected_quantity <= 0:
                raise UserError(
                    _(
                        'Enter a positive quantity in the product stock unit for %s. No weight-to-count conversion can be guessed.'
                    )
                    % row.product_id.display_name
                )
            if rule.default_product_id != row.product_id.product_tmpl_id:
                raise UserError(_('The material product changed. Refresh this review.'))
            rule.write({'quantity': row.corrected_quantity, 'uom_id': row.product_id.uom_id.id})
        return self.action_refresh()


class MaterialUomWizardLine(models.TransientModel):
    _name = 'rm.material.uom.wizard.line'
    _description = 'Material Unit Correction'

    wizard_id = fields.Many2one('rm.material.uom.wizard', required=True, ondelete='cascade')
    rule_id = fields.Many2one('rm.set.template.component', readonly=True, required=True)
    template_id = fields.Many2one(related='rule_id.template_id', readonly=True)
    product_id = fields.Many2one('product.product', readonly=True, required=True)
    source_quantity = fields.Float(readonly=True, string='Recipe Qty')
    source_uom_id = fields.Many2one('uom.uom', readonly=True, string='Recipe Unit')
    source_write_date = fields.Datetime(readonly=True)
    product_uom_id = fields.Many2one(related='product_id.uom_id', string='Stock Unit', readonly=True)
    corrected_quantity = fields.Float(string='Correct Qty in Stock Unit')
    apply_change = fields.Boolean(string='Apply')
