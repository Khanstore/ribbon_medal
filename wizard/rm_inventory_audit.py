from datetime import timedelta

from odoo import _, fields, models
from odoo.exceptions import AccessError, UserError

CATALOGUE = ('rm.rack.line', 'rm.medal.part', 'rm.rack.product', 'rm.medal.rack')


class Audit(models.TransientModel):
    _name = 'rm.inventory.audit'
    _description = 'Rack inventory audit'

    warehouse_id = fields.Many2one(
        'stock.warehouse',
        required=True,
        default=lambda s: s.env['stock.warehouse'].search([('company_id', '=', s.env.company.id)], limit=1),
    )
    days = fields.Integer(default=30, string='Reservation age in days')
    issue_ids = fields.One2many('rm.audit.issue', 'audit_id', readonly=True)
    summary = fields.Char(readonly=True)

    def _guard(self):
        self.ensure_one()
        self.check_access('write')
        self.warehouse_id.check_access('read')
        if (
            not self.env.user.has_group('ribbon_medal.group_ribbon_medal_manager')
            or self.warehouse_id.company_id != self.env.company
        ):
            raise AccessError(_('Choose a warehouse in your active company as a Ribbon Medal manager.'))

    def action_scan(self):
        self._guard()
        if self.days < 1:
            raise UserError(_('Enter a positive reservation age.'))
        self.issue_ids.unlink()
        wh = self.warehouse_id
        loc = wh.lot_stock_id.id
        company = wh.company_id
        company_domain = [('company_id', '=', company.id)]
        issues = []

        def add(reason, rec, product=None, qty=0, repair=False):
            issues.append(
                dict(
                    audit_id=self.id,
                    reason=reason,
                    model=rec._name,
                    record_id=rec.id,
                    reference='%s #%s' % (rec._description, rec.id),
                    product_id=product.id if product else False,
                    qty=qty,
                    repair=repair,
                )
            )

        seen = {}
        products = set()
        for model in CATALOGUE:
            records = self.env[model].search([])
            for rec in records:
                p = rec.product_id
                if p.company_id and p.company_id != company:
                    continue
                if not p:
                    add('Missing catalogue product', rec)
                    continue
                if p.id in seen:
                    add('Product also linked to %s' % seen[p.id], rec, p)
                seen[p.id] = '%s #%d' % (model, rec.id)
                products.add(p.id)
                bom = rec.bom_id
                if not bom:
                    add('Missing catalogue BOM', rec, p, repair=True)
                elif (
                    not bom.active
                    or not bom.bom_line_ids
                    or bom.product_tmpl_id != p.product_tmpl_id
                    or (bom.product_id and bom.product_id != p)
                    or bom.product_uom_id.category_id != p.uom_id.category_id
                    or any(
                        l.product_uom_id.category_id != l.product_id.uom_id.category_id
                        for l in bom.bom_line_ids
                    )
                    or getattr(rec, 'bom_incomplete', False)
                ):
                    add('Check BOM, components and units', rec, p)
                if bom:
                    products.update(bom.bom_line_ids.product_id.ids)
        Product = self.env['product.product']
        extra = Product.search(
            [
                ('company_id', 'in', [False, company.id]),
                '|',
                ('rm_configuration_key', '!=', False),
                ('rm_is_finished_rack', '=', True),
            ]
        )
        for p in extra:
            if p.id not in seen and not p.rm_configuration_key and not p.rm_fitted_key:
                add('Finished variant without catalogue link', p, p)
        products.update(extra.ids)
        mos = self.env['mrp.production'].search(
            company_domain
            + [
                ('location_dest_id', 'child_of', loc),
                ('state', '=', 'done'),
                '|',
                ('rm_order_line_id', '!=', False),
                ('product_id', 'in', list(products)),
            ]
        )
        for mo in mos:
            p = mo.product_id
            products.add(p.id)
            if not any(
                m.state == 'done' and m.product_id == p and m.quantity > 0 for m in mo.move_finished_ids
            ):
                add('Completed MO without finished output', mo, p, mo.product_qty)
        products = Product.browse(sorted(products)).exists()
        for p in products:
            if not p.is_storable:
                add('Inventory tracking disabled', p, p)
        quants = self.env['stock.quant'].search(
            company_domain + [('location_id', 'child_of', loc), ('product_id', 'in', products.ids)]
        )
        for q in quants:
            if q.quantity < 0:
                add('Negative stock · ' + q.location_id.display_name, q, q.product_id, q.quantity)
            if q.reserved_quantity > max(0, q.quantity) or q.reserved_quantity < 0:
                add(
                    'Reservation exceeds stock · ' + q.location_id.display_name,
                    q,
                    q.product_id,
                    q.reserved_quantity,
                )
        cutoff = fields.Datetime.now() - timedelta(days=self.days)
        moves = self.env['stock.move'].search(
            company_domain
            + [
                ('product_id', 'in', products.ids),
                ('location_id', 'child_of', loc),
                ('state', 'in', ['assigned', 'partially_available']),
            ]
        )
        for m in moves:
            line = m.rm_order_line_id
            if m.quantity and (
                m.write_date < cutoff or (line and (line.rm_cancelled or line.state == 'cancel'))
            ):
                add('Review old or cancelled reservation', m, m.product_id, m.quantity)
        if issues:
            self.env['rm.audit.issue'].create(issues)
        self.summary = _('%s products · %s completed MOs · %s findings', len(products), len(mos), len(issues))
        return dict(
            type='ir.actions.act_window',
            name=_('Rack Inventory Audit'),
            res_model=self._name,
            res_id=self.id,
            views=[(False, 'form')],
            target='current',
        )


class Issue(models.TransientModel):
    _name = 'rm.audit.issue'
    _description = 'Rack audit finding'
    audit_id = fields.Many2one('rm.inventory.audit', required=True, ondelete='cascade')
    reason = fields.Char()
    reference = fields.Char()
    product_id = fields.Many2one('product.product')
    model = fields.Char()
    record_id = fields.Integer()
    qty = fields.Float()
    repair = fields.Boolean()

    def _target(self):
        self.ensure_one()
        self.check_access('read')
        self.audit_id._guard()
        if self.model not in CATALOGUE + ('stock.move', 'mrp.production', 'stock.quant', 'product.product'):
            raise AccessError(_('Invalid audit entry.'))
        record = self.env[self.model].browse(self.record_id).exists()
        if not record:
            raise UserError(_('Run the audit again.'))
        record.check_access('read')
        return record

    def action_review(self):
        rec = self._target()
        if self.model == 'stock.quant':
            return dict(
                type='ir.actions.act_window',
                name=_('Stock by location'),
                res_model='stock.quant',
                views=[(False, 'list')],
                domain=[('id', '=', rec.id)],
                target='new',
            )
        return dict(
            type='ir.actions.act_window',
            res_model=self.model,
            res_id=rec.id,
            views=[(False, 'form')],
            target='new',
        )

    def action_moves(self):
        self._target()
        loc = self.audit_id.warehouse_id.lot_stock_id.id
        return dict(
            type='ir.actions.act_window',
            name=_('Warehouse movements'),
            res_model='stock.move',
            views=[(False, 'list'), (False, 'form')],
            domain=[
                ('product_id', '=', self.product_id.id),
                ('company_id', '=', self.env.company.id),
                '|',
                ('location_id', 'child_of', loc),
                ('location_dest_id', 'child_of', loc),
            ],
        )

    def action_count(self):
        quant = self._target()
        if self.model != 'stock.quant' or not self.env.user.has_group('stock.group_stock_manager'):
            raise AccessError(_('Inventory manager access required.'))
        if quant.company_id != self.env.company or quant.product_id != self.product_id:
            raise UserError(_('Run the warehouse scan again.'))
        ref = self.env.ref('stock.action_view_inventory_tree', raise_if_not_found=False)
        if not ref or ref.res_model != 'stock.quant':
            return self.action_review()
        action = self.env['ir.actions.actions']._for_xml_id('stock.action_view_inventory_tree')
        action.update(domain=[('id', '=', quant.id)], context={'inventory_mode': True, 'create': False})
        return action

    def action_repair(self):
        rec = self._target()
        if (
            self.model not in CATALOGUE
            or not self.repair
            or not self.product_id
            or rec.product_id != self.product_id
        ):
            raise UserError(_('Only missing catalogue BOMs can be rebuilt here.'))
        rec.check_access('write')
        if self.product_id.company_id and self.product_id.company_id != self.env.company:
            raise AccessError(_('Check the active company.'))
        self.env.cr.execute('SELECT pg_advisory_xact_lock(%s,%s)', [7518, self.product_id.id])
        rec.invalidate_recordset(['bom_id'])
        if rec.bom_id or self.env['mrp.bom'].search_count(
            [
                ('product_tmpl_id', '=', self.product_id.product_tmpl_id.id),
                ('product_id', 'in', [False, self.product_id.id]),
                ('company_id', 'in', [False, self.env.company.id]),
            ]
        ):
            raise UserError(_('An existing BOM needs manual review.'))
        rec._build_bom()
        if not rec.bom_id or not rec.bom_id.bom_line_ids or getattr(rec, 'bom_incomplete', False):
            raise UserError(_('Check missing materials before rebuilding the BOM.'))
        return self.audit_id.action_scan()
