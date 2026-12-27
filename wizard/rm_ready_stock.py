"""Manufacture an exact catalogue configuration without creating a customer or sale."""
from collections import Counter

from odoo import _, api, fields, models
from odoo.exceptions import AccessError, UserError

from ..tools.fastening import FASTENINGS
from ..tools.workflow_math import scaled_recipe


def _open_stock(rack, field):
    rack.ensure_one()
    rack.check_access('read')
    Wizard = rack.env['rm.ready.stock']
    Wizard._check_producer()
    if not rack.product_id:
        rack._ensure_product()
    if not rack.bom_id:
        rack._build_bom()
    wizard = Wizard.create({field: rack.id})
    return {
        'type': 'ir.actions.act_window', 'name': _('Manufacture for Stock'),
        'res_model': Wizard._name, 'res_id': wizard.id, 'view_mode': 'form', 'target': 'new',
    }


class RibbonStock(models.Model):
    _inherit = 'rm.rack.product'

    def action_manufacture_stock(self):
        return _open_stock(self, 'ribbon_id')


class MedalStock(models.Model):
    _inherit = 'rm.medal.rack'

    def action_manufacture_stock(self):
        return _open_stock(self, 'medal_id')


class ReadyStock(models.TransientModel):
    _name = 'rm.ready.stock'
    _description = 'Manufacture racks for ready stock'

    ribbon_id = fields.Many2one('rm.rack.product', readonly=True, ondelete='cascade')
    medal_id = fields.Many2one('rm.medal.rack', readonly=True, ondelete='cascade')
    warehouse_id = fields.Many2one(
        'stock.warehouse', required=True,
        default=lambda self: self.env['stock.warehouse'].search(
            [('company_id', '=', self.env.company.id)], limit=1),
    )
    fastening = fields.Selection(FASTENINGS, default='pin')
    quantity = fields.Integer(default=1, required=True)
    image = fields.Image(compute='_compute_preview')
    configured_product_id = fields.Many2one('product.product', compute='_compute_preview')
    available = fields.Float(compute='_compute_preview')
    reserved = fields.Float(compute='_compute_preview')
    materials = fields.Text(compute='_compute_preview')

    @api.model
    def _check_producer(self):
        if not self.env.su and not self.env.user.has_group('ribbon_medal.group_rm_production'):
            raise AccessError(_('Rack Production access is required.'))

    def _recipe(self, preview):
        self.ensure_one()
        self._check_producer()
        warehouse = self.warehouse_id
        warehouse.check_access('read')
        if not warehouse or warehouse.company_id != self.env.company or not warehouse.manu_type_id:
            raise UserError(_('Select a manufacturing warehouse in the active company.'))
        if bool(self.ribbon_id) == bool(self.medal_id) or self.quantity <= 0:
            raise UserError(_('Choose one rack and a positive quantity.'))
        rack = self.ribbon_id or self.medal_id
        rack.check_access('read')
        if not rack.product_id or (rack.product_id.company_id and rack.product_id.company_id != self.env.company):
            raise UserError(_('Check the catalogue product and company.'))
        if self.ribbon_id:
            kind = 'ribbon'
            awards = [award for row in rack._get_own_rows() for award in row]
        else:
            kind = 'tunic_medal' if rack.size == 'l' else 'meskit_medal'
            awards = [entry.award_id for entry in rack.part_id.award_ids]
        if not awards:
            raise UserError(_('The rack has no decorations.'))
        # A virtual line shares the confirmed-sale variant rules without persisting a sale.
        line = self.env['sale.order.line'].new({
            'product_id': rack.product_id.id, 'company_id': warehouse.company_id.id,
            'rack_type': kind, 'product_uom_qty': self.quantity,
            'rm_fastening_type': self.fastening if self.ribbon_id else False,
            'rm_bulk_attachment_plan': {
                'awards': [a.id for a in awards],
                'items': [[a.id, a.attachment_id.device_product_tmpl_id.id or False, 1] for a in awards],
            },
        })
        tree = line._rm_design(preview=preview, for_stock=True)
        if not tree['children']:
            raise UserError(_('Check the rack bill of materials.'))
        return line, scaled_recipe(tree, self.quantity)

    @api.depends('quantity', 'warehouse_id', 'fastening', 'ribbon_id', 'medal_id')
    def _compute_preview(self):
        for wizard in self:
            wizard.configured_product_id = False
            wizard.available = wizard.reserved = 0
            wizard.materials = False
            wizard.image = (wizard.ribbon_id or wizard.medal_id).product_id.image_256
            if not wizard.warehouse_id or wizard.quantity < 1:
                continue
            try:
                _line, tree = wizard._recipe(True)
            except UserError as error:
                wizard.materials = str(error)
                continue
            products = self.env['product.product'].with_context(location=wizard.warehouse_id.lot_stock_id.id)
            if tree['product']:
                product = products.browse(tree['product'])
                wizard.configured_product_id = product
                wizard.available = product.free_qty
                wizard.reserved = max(0, product.qty_available - product.free_qty)
            # This action manufactures all assemblies. Check the total leaf requirements.
            needed = Counter()
            stack = list(tree['children'])
            while stack:
                child = stack.pop()
                if child['children']:
                    stack.extend(child['children'])
                else:
                    needed[child['product']] += child['qty']
            shortages = []
            for product in products.browse(list(needed)):
                short = needed[product.id] - max(0, product.free_qty)
                if not product.is_storable:
                    shortages.append(_('%s requires inventory tracking.') % product.display_name)
                elif short > 0:
                    shortages.append('%s · %g %s' % (product.display_name, short, product.uom_id.name))
            wizard.materials = (_('Estimated shortages') + '\n' + '\n'.join(shortages)
                                if shortages else _('Materials available'))

    def action_produce(self):
        self.ensure_one()
        self.check_access('write')
        self.env.cr.execute('SELECT id FROM rm_ready_stock WHERE id = %s FOR UPDATE', [self.id])
        if not self.env.cr.fetchone():
            raise UserError(_('This request has already been processed.'))
        self.invalidate_recordset()
        line, tree = self._recipe(False)
        if not self.env['product.product'].browse(tree['product']).is_storable:
            raise UserError(_('Enable inventory tracking on the finished rack.'))
        mo = line._rm_manufacture_tree(
            tree, self.quantity, self.env['stock.move'], force=True, stock_warehouse=self.warehouse_id)
        self.unlink()
        return {'type': 'ir.actions.act_window', 'res_model': 'mrp.production',
                'res_id': mo.id, 'view_mode': 'form', 'target': 'current'}
