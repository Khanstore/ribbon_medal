from odoo import _, api, fields, models
from odoo.exceptions import AccessError, UserError
from odoo.tools.float_utils import float_compare

from ..tools.production import (
    RackMaterialShortage,
    _CompletionPreviewRollback,
    approved_shortage,
)


class MrpProduction(models.Model):
    _inherit = 'mrp.production'
    rm_order_line_id = fields.Many2one('sale.order.line', index=True, copy=False, check_company=True)

    rm_batch_line_ids = fields.Many2many(
        'sale.order.line',
        'rm_bulk_mo_sale_line_rel',
        'mo_id',
        'line_id',
        string='Batch Sale Lines',
        copy=False,
        readonly=True,
    )
    rm_special_instructions = fields.Text(related='rm_order_line_id.rm_instructions', readonly=True)

    rm_recipe_level = fields.Selection([('finished', 'Finished Rack'), ('support', 'Rack Line / Medal Part')],
        copy=False, readonly=True, index=True)
    rm_pool_allocations = fields.Json(copy=False, readonly=True)
    rm_rack_stage = fields.Selection([('finished', 'Finished Rack'), ('support', 'Rack Line / Medal Part'),
        ('ordinary', 'Other Manufacturing')], compute='_compute_rm_rack_stage', store=True, index=True)
    rm_source_order_ids = fields.Many2many('sale.order', compute='_compute_rm_source_orders')

    @api.depends('rm_order_line_id.order_id', 'rm_batch_line_ids.order_id', 'sale_order_ref_id')
    def _compute_rm_source_orders(self):
        for mo in self:
            mo.rm_source_order_ids = (mo.rm_order_line_id | mo.rm_batch_line_ids).order_id | mo.sale_order_ref_id

    @api.depends('rm_recipe_level', 'product_id.rm_is_finished_rack',
                 'product_id.rm_catalog_ribbon_rack_ids', 'product_id.rm_catalog_medal_rack_ids',
                 'product_id.rm_catalog_rack_line_ids', 'product_id.rm_catalog_medal_part_ids',
                 'rm_order_line_id.product_id', 'move_finished_ids.move_dest_ids.sale_line_id',
                 'move_finished_ids.move_dest_ids.raw_material_production_id')
    def _compute_rm_rack_stage(self):
        for mo in self:
            product = mo.product_id
            if mo.rm_recipe_level:
                mo.rm_rack_stage = mo.rm_recipe_level
            elif (product.rm_is_finished_rack or product.rm_catalog_ribbon_rack_ids
                  or product.rm_catalog_medal_rack_ids
                  or (mo.rm_order_line_id and (product == mo.rm_order_line_id.product_id
                      or mo.move_finished_ids.move_dest_ids.sale_line_id))):
                mo.rm_rack_stage = 'finished'
            elif (product.rm_catalog_rack_line_ids or product.rm_catalog_medal_part_ids
                  or (mo.rm_order_line_id and mo.move_finished_ids.move_dest_ids.raw_material_production_id)):
                mo.rm_rack_stage = 'support'
            else:
                mo.rm_rack_stage = 'ordinary'

    def _rm_managed_productions(self):
        return self.filtered(lambda mo: mo.rm_order_line_id or mo.rm_recipe_level)

    def _rm_run_recipients(self):
        self.ensure_one()
        lines = self.rm_order_line_id | self.rm_batch_line_ids
        amounts = self.rm_pool_allocations or {}
        return [(line, amounts.get(str(line.id), line.rm_batch_make_qty or line.product_uom_qty))
                for line in lines.sorted(lambda l: (not l.order_id.commitment_date,
                    l.order_id.commitment_date or l.order_id.date_order,
                    l.order_id.date_order, l.id))]

    def _rm_run_steps(self):
        self.ensure_one()
        seen = set()
        ordered = []
        def visit(mo):
            if mo.id in seen:
                return
            seen.add(mo.id)
            for child in mo.move_raw_ids.move_orig_ids.production_id.filtered(
                    lambda m: m.state != 'cancel' and m.company_id == self.company_id):
                visit(child)
            ordered.append(mo.id)
        visit(self)
        return self.browse(ordered)

    def action_rm_print_run(self):
        self.check_access('read')
        return self.env.ref('ribbon_medal.action_rm_production_run').report_action(
            self.filtered(lambda mo: mo.rm_rack_stage == 'finished'))

    def action_cancel(self):
        if self.filtered('rm_order_line_id'):
            raise UserError(_('Cancel through the rack line so material recovery can be reviewed.'))
        return super().action_cancel()

    def _rm_cancel_for_line(self):
        return super().action_cancel()

    def write(self, vals):
        if {'rm_batch_line_ids', 'rm_pool_allocations', 'rm_recipe_level'}.intersection(vals):
            raise AccessError(_('Manufacturing batch allocations are managed by Start Bulk Production.'))
        for mo in self.filtered('rm_order_line_id'):
            if 'rm_order_line_id' in vals and vals['rm_order_line_id'] != mo.rm_order_line_id.id:
                raise UserError(_('The originating rack line cannot be changed.'))
            if mo.state != 'draft':
                for key in ('product_id', 'product_qty', 'product_uom_id', 'bom_id'):
                    if key in vals:
                        current = mo[key].id if mo._fields[key].type == 'many2one' else mo[key]
                        if vals[key] != current:
                            raise UserError(
                                _(
                                    'Cancel this rack line and create a replacement instead of changing its manufacturing recipe.'
                                )
                            )
        return super().write(vals)

    def unlink(self):
        if self.filtered('rm_order_line_id'):
            raise UserError(_('Keep rack manufacturing history; cancel instead of deleting.'))
        return super().unlink()

    def _rm_check_completion(self):
        self.check_access('write')
        (self.rm_order_line_id | self.rm_batch_line_ids)._rm_require_role('production')
        self._check_company()
        for mo in self:
            if (
                mo.qty_producing
                and float_compare(
                    mo.qty_producing + mo.qty_produced,
                    mo.product_qty,
                    precision_rounding=mo.product_uom_id.rounding,
                )
                != 0
            ):
                raise UserError(
                    _('Produce the full remaining MO quantity before completing %(mo)s.', mo=mo.display_name)
                )

    def _rm_completion_order(self):
        """Return supporting MOs before their parents, once per selection."""
        ordered = []
        visiting = set()
        visited = set()

        def visit(mo):
            if mo.id in visited:
                return
            if mo.id in visiting:
                raise UserError(_('A circular manufacturing dependency includes %(mo)s.', mo=mo.display_name))
            visiting.add(mo.id)
            for child in mo._rm_pending_child_productions():
                visit(child)
            visiting.remove(mo.id)
            visited.add(mo.id)
            ordered.append(mo.id)

        for mo in self:
            visit(mo)
        return self.browse(ordered)

    def _rm_completion_shortages(self):
        return self.move_raw_ids.filtered(
            lambda move: (
                move.state not in ('done', 'cancel')
                and move.product_id.is_storable
                and not move.picked
                and float_compare(
                    move.quantity, move.product_uom_qty, precision_rounding=move.product_uom.rounding
                )
                < 0
            )
        )

    def _rm_lock_completion(self):
        (self.rm_order_line_id | self.rm_batch_line_ids)._rm_lock()
        if self:
            self.flush_recordset()
            self.env.cr.execute('SELECT id FROM mrp_production WHERE id IN %s ORDER BY id FOR UPDATE', [tuple(self.ids)])
        self.invalidate_recordset(['state', 'qty_producing', 'move_raw_ids', 'qty_produced'])

    def button_mark_done(self):
        rack_orders = self._rm_managed_productions()
        if not rack_orders:
            return super().button_mark_done()
        managed = rack_orders.filtered(lambda mo: mo.state not in ('done', 'cancel'))
        managed._rm_check_completion()
        managed._rm_lock_completion()
        managed = managed.filtered(lambda mo: mo.state not in ('done', 'cancel'))
        ordinary = self - rack_orders
        if not managed:
            return super(MrpProduction, ordinary).button_mark_done() if ordinary else True
        ordered = managed._rm_completion_order()
        ordered._rm_check_completion()
        supporting = ordered & ordered.mapped(lambda mo: mo._rm_pending_child_productions())
        try:
            with self.env.cr.savepoint():
                managed._rm_force_complete(strict=True)
        except RackMaterialShortage:
            # The whole run was rolled back, including any supporting outputs.
            try:
                with self.env.cr.savepoint():
                    ordered.action_assign()
                    preview = [(move.raw_material_production_id.display_name,
                                move.product_id.display_name,
                                move.product_uom_qty - move.quantity,
                                move.product_uom.display_name)
                               for move in ordered._rm_completion_shortages()]
                    raise _CompletionPreviewRollback()
            except _CompletionPreviewRollback:
                return self.env['rm.mo.completion.wizard']._open(managed | ordinary, supporting, preview)
        return super(MrpProduction, ordinary).button_mark_done() if ordinary else True

    def _rm_force_complete(self, strict=False, approved=None):
        managed = self._rm_managed_productions().filtered(lambda mo: mo.state not in ('done', 'cancel'))
        managed._rm_check_completion()
        managed._rm_lock_completion()
        managed = managed.filtered(lambda mo: mo.state not in ('done', 'cancel'))
        ordered = managed._rm_completion_order()
        ordered._rm_check_completion()
        for mo in ordered:
            if mo.state == 'draft':
                mo.action_confirm()
            mo.action_assign()
            shortages = mo._rm_completion_shortages()
            if strict:
                partial = mo.move_raw_ids.filtered(
                    lambda m: (
                        m.picked
                        and m.product_id.is_storable
                        and m.state not in ('done', 'cancel')
                        and float_compare(
                            m.quantity, m.product_uom_qty, precision_rounding=m.product_uom.rounding
                        )
                        < 0
                    )
                )
                if partial:
                    raise UserError(
                        _('Review partially picked components on %s before completing production.')
                        % mo.display_name
                    )
                if any(
                    not approved_shortage(move, approved)
                    for move in shortages
                    if not approved or move.product_id.tracking == 'none'
                ):
                    raise RackMaterialShortage(
                        _("%s has missing materials. Check availability before completion.") % mo.display_name
                    )
            tracked = shortages.filtered(lambda move: move.product_id.tracking != 'none')
            if tracked:
                raise UserError(
                    _(
                        'Enter the lot or serial numbers on %(mo)s for: %(materials)s.',
                        mo=mo.display_name,
                        materials=', '.join(tracked.product_id.mapped('display_name')),
                    )
                )
            forced = [
                (
                    move.product_id.display_name,
                    move.product_uom_qty - move.quantity,
                    move.product_uom.display_name,
                )
                for move in shortages
            ]
            if (strict or shortages) and not mo.qty_producing and mo._auto_production_checks():
                mo._set_quantities()
            for move in shortages.filtered(lambda move: not move.picked):
                move._set_quantity_done(move.product_uom_qty)
                move.picked = True
            super(MrpProduction, mo.with_context(skip_redirection=True)).button_mark_done()
            if mo.state != 'done':
                raise UserError(
                    _(
                        'Open %(mo)s and complete its Odoo production checks before retrying this selection.',
                        mo=mo.display_name,
                    )
                )
            if forced:
                mo.message_post(
                    body=_(
                        'Material consumption approved with a stock shortage: %(materials)s.',
                        materials=', '.join('%s: %g %s' % item for item in forced),
                    )
                )

        ordinary = self.filtered(
            lambda mo: not (mo.rm_order_line_id or mo.rm_recipe_level) and mo not in ordered and mo.state not in ('done', 'cancel')
        )
        return super(MrpProduction, ordinary).button_mark_done() if ordinary else True
