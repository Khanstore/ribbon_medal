"""Compare exact fits. Rework consumes an alternative rack and a new fastener."""
from collections import Counter

from markupsafe import Markup

from odoo import _, api, fields, models
from odoo.exceptions import UserError

from ..tools.fastening import FASTENINGS
from ..tools.production_list import _recipe_signature


def _opposite(kind):
    if kind not in ('pin', 'velcro'):
        raise UserError(_('Select a fastening first.'))
    return 'velcro' if kind == 'pin' else 'pin'


def _conversion_tree(source, target, old, new):
    """Allow exactly one fastening replacement. Never fabricate a rack from accessories."""
    def remainder(tree, material):
        parts = Counter((p['qty'], _recipe_signature(p)) for p in tree['children'])
        item = (material['qty'], _recipe_signature(material))
        if parts[item] != 1 or tree['qty'] != 1:
            raise UserError(_('The fastening component is missing or ambiguous.'))
        del parts[item]
        return parts
    if (not source['product'] or not target['product'] or source['product'] == target['product']
            or source['uom'] != target['uom'] or old['product'] == new['product']
            or remainder(source, old) != remainder(target, new)):
        raise UserError(_('The two racks must match except for one fastening.'))
    return dict(target, children=[dict(source, children=[]), new])


class SaleLine(models.Model):
    _inherit = 'sale.order.line'

    rm_fit_table = fields.Html(compute='_compute_rm_fit_table', string='Fastening stock')

    def _rm_fit_probe(self, alternate=False):
        self.ensure_one()
        if self.rack_type != 'ribbon' or self.rm_pin_id or self.company_id != self.env.company:
            raise UserError(_('Select a ribbon rack with a standard fastening in the active company.'))
        values = self._rm_fastening_defaults()
        if alternate:
            values = dict(rm_fastening_type=_opposite(self.rm_fastening_type))
        return self.env['sale.order.line'].new(dict(
            product_id=self._bulk_design_key()[1], company_id=self.company_id.id,
            person_id=(self.person_id or self.order_id.person_id).id, rack_type='ribbon',
            product_uom_qty=1, rm_bulk_attachment_plan=self.rm_bulk_attachment_plan,
            rm_backing_id=self.rm_backing_id.id, **values))

    def _rm_fit_pair(self, warehouse, create_target=False):
        self.ensure_one()
        if not warehouse or warehouse.company_id != self.env.company:
            raise UserError(_('Check the warehouse and active company.'))
        warehouse.check_access('read')
        _opposite(self.rm_fastening_type)
        target = self._rm_fit_probe()
        tree = target._rm_design(preview=not create_target, for_stock=True)
        if self.rm_snapshot and _recipe_signature(tree) != _recipe_signature(self.rm_snapshot['tree']):
            raise UserError(_('The current catalogue differs from this frozen order. Review the design first.'))
        other = self._rm_fit_probe(True)
        alternative = other._rm_design(preview=True, for_stock=True)
        if tree['product'] and tree['product'] == alternative['product']:
            raise UserError(_('Both fastening rules resolve to the same product. Check the rules.'))
        return (target, tree), (other, alternative)

    def _rm_fit_table_html(self, warehouse):
        pair = self._rm_fit_pair(warehouse)
        products = self.env['product.product'].with_context(location=warehouse.lot_stock_id.id).browse(
            [tree['product'] for probe, tree in pair if tree['product']])
        rows = []
        for index, (probe, tree) in enumerate(pair):
            product = products.filtered(lambda p: p.id == tree['product'])
            on_hand, free = (product.qty_available, product.free_qty) if product else (0, 0)
            label = dict(FASTENINGS)[probe.rm_fastening_type]
            if probe.rm_fastening_override:
                label += ' / %s (%g cm)' % (probe.rm_fastening_product_id.display_name, probe.rm_fastening_cm)
            rows.append(Markup('<tr><td>%s</td><td>%s</td><td>%g</td><td>%g</td><td><b>%g</b></td></tr>') %
                        (label, _('Alternative') if index else _('Requested'), on_hand, max(0, on_hand-free), free))
        return Markup('<b>%s · %s</b><div class="table-responsive"><table class="table table-sm">'
                      '<thead><tr><th>%s</th><th>%s</th><th>%s</th><th>%s</th><th>%s</th></tr></thead>'
                      '<tbody>%s</tbody></table></div>') % (
            warehouse.display_name, self._rm_fit_probe().product_id.display_name, _('Fastening'),
            _('Choice'), _('On hand'), _('Reserved'), _('Available'), Markup('').join(rows))

    @api.depends('product_id', 'order_id.warehouse_id', 'rm_fastening_type', 'rm_backing_id',
                 'rm_fastening_override', 'rm_fastening_cm', 'rm_fastening_product_id', 'rm_snapshot')
    def _compute_rm_fit_table(self):
        for line in self:
            line.rm_fit_table = False
            if line.rack_type == 'ribbon' and line.rm_fastening_type:
                try:
                    line.rm_fit_table = line._rm_fit_table_html(line.order_id.warehouse_id)
                except UserError as exc:
                    line.rm_fit_table = str(Markup.escape(str(exc)))

    def action_rm_fit_stock(self):
        self.ensure_one()
        return self.env['rm.fastening.stock']._open({'line_id': self.id})


class BulkLine(models.Model):
    _inherit = 'rm.bulk.order.line'

    def action_rm_fit_stock(self):
        self.ensure_one()
        return self.env['rm.fastening.stock']._open({'bulk_id': self.id})


class Ready(models.TransientModel):
    _inherit = 'rm.ready.stock'

    fit_table = fields.Html(compute='_compute_fit_table')

    @api.depends('ribbon_id', 'warehouse_id', 'fastening', 'quantity')
    def _compute_fit_table(self):
        for record in self:
            record.fit_table = False
            if record.ribbon_id and record.fastening and record.warehouse_id:
                try:
                    line, tree = record._recipe(True)
                    record.fit_table = line._rm_fit_table_html(record.warehouse_id)
                except UserError as exc:
                    record.fit_table = str(Markup.escape(str(exc)))

    def action_rm_fit_stock(self):
        self.ensure_one()
        return self.env['rm.fastening.stock']._open({'ready_id': self.id})


class Catalogue(models.Model):
    _inherit = 'rm.rack.product'

    def action_rm_fit_stock(self):
        self.ensure_one()
        return self.env['rm.fastening.stock']._open({'catalogue_id': self.id})


class FitStock(models.TransientModel):
    _name = 'rm.fastening.stock'
    _description = 'Ribbon fastening stock and conversion'

    line_id = fields.Many2one('sale.order.line', readonly=True, ondelete='cascade')
    bulk_id = fields.Many2one('rm.bulk.order.line', readonly=True, ondelete='cascade')
    catalogue_id = fields.Many2one('rm.rack.product', readonly=True, ondelete='cascade')
    ready_id = fields.Many2one('rm.ready.stock', readonly=True, ondelete='cascade')
    warehouse_id = fields.Many2one('stock.warehouse', required=True)
    quantity = fields.Integer(required=True, default=1)
    stock = fields.Html(compute='_compute_info')
    can_switch = fields.Boolean(compute='_compute_info')
    planned_fit = fields.Selection(FASTENINGS, readonly=True)
    planned_base = fields.Many2one('product.product', readonly=True)

    @api.model
    def _open(self, values):
        origin = self.new(values)
        line, warehouse = origin._source()
        values.update(warehouse_id=warehouse.id, planned_fit=line.rm_fastening_type,
                      planned_base=line._bulk_design_key()[1])
        return dict(type='ir.actions.act_window', name=_('Fastening Stock'), res_model=self._name,
                    res_id=self.create(values).id, view_mode='form', target='new')

    def _source(self):
        self.ensure_one()
        if sum(map(bool, (self.line_id, self.bulk_id, self.ready_id, self.catalogue_id))) != 1:
            raise UserError(_('Select one stock request.'))
        line = self.line_id
        if self.catalogue_id:
            rack = self.catalogue_id
            rack.check_access('read')
            warehouse = self.warehouse_id or self.env['stock.warehouse'].search(
                [('company_id', '=', self.env.company.id)], order='id', limit=1)
            awards = [award for row in rack._get_own_rows() for award in row]
            if not awards or not rack.product_id or not warehouse:
                raise UserError(_('Prepare this rack and select a warehouse first.'))
            plan = dict(awards=[a.id for a in awards],
                        items=[[a.id, a.attachment_id.device_product_tmpl_id.id or False, 1] for a in awards])
            return self.env['sale.order.line'].new(dict(company_id=self.env.company.id,
                product_id=rack.product_id.id, rack_type='ribbon', product_uom_qty=1,
                rm_bulk_attachment_plan=plan, rm_fastening_type='pin')), warehouse
        if self.ready_id:
            self.ready_id.check_access('read')
            line, tree = self.ready_id._recipe(True)
            return line, self.ready_id.warehouse_id
        if self.bulk_id:
            row = self.bulk_id
            row.check_access('read')
            line = row.sale_line_ids.filtered(lambda r: r.rack_type == 'ribbon' and not r.rm_cancelled)
            if not line:
                rack = row.prepared_rack_ids.filtered(lambda r: r.rack_type == 'ribbon')
                if len(rack) != 1 or row.excluded:
                    raise UserError(_('Prepare this ribbon rack first.'))
                probe = self.env['sale.order.line'].new(dict(
                    company_id=row.company_id.id, product_id=rack.product_id.id, person_id=row.person_id.id,
                    rack_type='ribbon', product_uom_qty=1, rm_bulk_attachment_plan=rack.rm_bulk_attachment_plan,
                    rm_fastening_type=row.fastening_type or row.bulk_id.default_fastening_type))
                warehouse = self.warehouse_id or self.env['stock.warehouse'].search(
                    [('company_id', '=', row.company_id.id)], order='id', limit=1)
                return probe, warehouse
        if len(line) != 1 or line.rm_cancelled or line.state == 'cancel':
            raise UserError(_('Open one active ribbon order line.'))
        line.check_access('read')
        return line, line.order_id.warehouse_id

    @api.depends('warehouse_id', 'line_id', 'bulk_id', 'ready_id', 'catalogue_id')
    def _compute_info(self):
        for record in self:
            line, warehouse = record._source()
            record.stock = line._rm_fit_table_html(warehouse)
            record.can_switch = bool(not record.ready_id and not line.rm_snapshot and
                                     not line.rm_fastening_override and not line.rm_started and
                                     ((line.id and line.state == 'draft' and not line.rm_bulk_line_id)
                                      or (not line.id and record.bulk_id and not record.bulk_id.locked)))

    def _locked_source(self):
        self.ensure_one()
        self.check_access('write')
        self.env.cr.execute('SELECT id FROM rm_fastening_stock WHERE id=%s FOR UPDATE', [self.id])
        if not self.env.cr.fetchone():
            raise UserError(_('This request was already processed.'))
        self.invalidate_recordset()
        line, warehouse = self._source()
        if line.id:
            line._rm_lock()
        if (warehouse != self.warehouse_id or self.planned_base.id != line._bulk_design_key()[1]
                or self.planned_fit != line.rm_fastening_type):
            raise UserError(_('The order changed. Reopen Fastening Stock.'))
        return line, warehouse

    def action_switch(self):
        line, warehouse = self._locked_source()
        if not self.can_switch:
            raise UserError(_('Change this fastening through the original configuration or revision.'))
        line._rm_fit_pair(warehouse)
        next_fit = _opposite(line.rm_fastening_type)
        if line.id:
            line._rm_require_role('sales')
            line.write({'rm_fastening_type': next_fit})
        else:
            self.bulk_id.write({'fastening_type': next_fit})
        self.unlink()
        return {'type': 'ir.actions.client', 'tag': 'reload'}

    def action_convert(self):
        self.env['rm.ready.stock']._check_producer()
        line, warehouse = self._locked_source()
        if self.catalogue_id or self.quantity <= 0 or not warehouse.manu_type_id or line.rm_started:
            raise UserError(_('Check quantity, warehouse and production status.'))
        (target, tree), (source, other) = line._rm_fit_pair(warehouse, create_target=True)
        rack = self.env['rm.rack.product'].search([('product_id', '=', target.product_id.id)], limit=1)
        rules = self.env['rm.fastening.rule']
        rows = len(rack.rack_line_ids)
        old_label, old = rules._resolve(source, rows)
        new_label, new = rules._resolve(target, rows)
        recipe = _conversion_tree(other, tree, old, new)
        if not self.env['product.product'].browse(tree['product']).is_storable:
            raise UserError(_('Enable inventory tracking on the requested rack.'))
        mo = target._rm_manufacture_tree(recipe, self.quantity, self.env['stock.move'], stock_warehouse=warehouse)
        mo.origin = _('Fastening conversion · %s → %s') % (old_label, new_label)
        mo.action_assign()
        if len(mo.move_raw_ids) != 2 or any(m.state != 'assigned' for m in mo.move_raw_ids):
            raise UserError(_('Insufficient unreserved alternative racks or new fasteners. Refresh stock.'))
        mo.message_post(body=_('Remove and discard the old fastening. Fit the new material and complete the MO.'))
        self.unlink()
        return dict(type='ir.actions.act_window', res_model='mrp.production', res_id=mo.id,
                    view_mode='form', target='current')
