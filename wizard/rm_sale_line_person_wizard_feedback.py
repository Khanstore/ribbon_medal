from odoo import _, api, fields, models
from odoo.exceptions import UserError

from ..tools.feedback import SALES
from ..tools.rm_preference import split


class RackWizard(models.TransientModel):
    _inherit = 'rm.sale.line.person.wizard'
    pin_qty = fields.Integer(string='Safety Pin')
    velcro_qty = fields.Integer(string='Velcro')
    history_note = fields.Text(compute='_history')
    has_history = fields.Boolean(compute='_history')

    def _pattern(self):
        if not self.env.user.has_group(SALES):
            return ((1, 0), (0, 0), '')
        return (
            self.person_id._rm_pattern((self.line_id.order_id or self.order_id).company_id)
            if self.person_id
            else ((1, 0), (0, 0), '')
        )

    @api.depends('person_id', 'preview_revision', 'rack_type')
    def _history(self):
        for w in self:
            regular, last, note = w._pattern() if w.rack_type == 'ribbon' else (None, (0, 0), '')
            w.history_note = note
            w.has_history = bool(sum(last))

    @api.model_create_multi
    def create(self, vals_list):
        records = super().create(vals_list)
        for w in records.filtered(lambda r: r.rack_type == 'ribbon' and not (r.pin_qty or r.velcro_qty)):
            kind = w.line_id.rm_fastening_type or w.rm_fastening_type
            pair = (int(kind == 'pin'), int(kind == 'velcro')) if kind else w._pattern()[0]
            w._fill(pair)
        return records

    def _fill(self, pair):
        p, v = split(max(0, int(self.rack_quantity)), pair)
        self.update({'pin_qty': p, 'velcro_qty': v, 'rm_fastening_type': 'velcro' if v else 'pin'})

    @api.onchange('person_id', 'rack_type')
    def _suggest(self):
        if self.rack_type == 'ribbon' and not self.configuration_locked:
            self._fill(self._pattern()[0])

    @api.onchange('rack_quantity')
    def _balance_total(self):
        if self.rack_type == 'ribbon' and self.pin_qty + self.velcro_qty != self.rack_quantity:
            self._fill(
                (self.pin_qty, self.velcro_qty) if self.pin_qty + self.velcro_qty else self._pattern()[0]
            )

    @api.onchange('pin_qty')
    def _pins(self):
        if self.rack_type == 'ribbon':
            self.pin_qty = max(0, min(self.pin_qty, int(self.rack_quantity)))
            self.velcro_qty = max(0, int(self.rack_quantity) - self.pin_qty)
            self.rm_fastening_type = 'velcro' if self.velcro_qty else 'pin'

    @api.onchange('velcro_qty')
    def _velcro(self):
        if self.rack_type == 'ribbon':
            self.velcro_qty = max(0, min(self.velcro_qty, int(self.rack_quantity)))
            self.pin_qty = max(0, int(self.rack_quantity) - self.velcro_qty)
            self.rm_fastening_type = 'velcro' if self.velcro_qty else 'pin'

    def action_regular(self):
        self._fill(self._pattern()[0])
        return self.action_refresh_stock()

    def action_last(self):
        self._fill(self._pattern()[1])
        return self.action_refresh_stock()

    def _portion(self, kind, qty, existing):
        return dict(
            order_id=(self.line_id.order_id or self.order_id).id,
            line_id=existing.id if existing else False,
            rack_type='ribbon',
            person_id=self.person_id.id,
            rack_quantity=qty,
            rm_supply_mode=self.rm_supply_mode,
            rm_fastening_type=kind,
            pin_qty=qty if kind == 'pin' else 0,
            velcro_qty=qty if kind == 'velcro' else 0,
            rm_fastening_override=kind == 'velcro' and self.rm_fastening_override,
            rm_fastening_product_id=self.rm_fastening_product_id.id,
            rm_fastening_extra=self.rm_fastening_extra,
            rm_fastening_cm=self.rm_fastening_cm,
        )

    def _rack_catalogue_preview(self):
        if self.rack_type != 'ribbon' or not (self.pin_qty and self.velcro_qty and self.rack_quantity > 0):
            return super()._rack_catalogue_preview()
        items = []
        for kind, qty in [('pin', self.pin_qty), ('velcro', self.velcro_qty)]:
            w = self.new(self._portion(kind, qty, self.line_id))
            image, parts = super(RackWizard, w)._rack_catalogue_preview()
            for name, product, n in parts:
                if name.startswith(_('Ribbon row %s', '').strip()) and kind == 'velcro':
                    continue
                common = name.startswith(_('Ribbon row %s', '').strip())
                items.append(
                    (
                        name if common else ('Pin · ' if kind == 'pin' else 'Velcro · ') + name,
                        product,
                        n if common else n * qty / self.rack_quantity,
                    )
                )
        return image, items

    def action_confirm(self):
        self.ensure_one()
        if self.rack_type != 'ribbon' or self.line_id.rm_snapshot:
            return super().action_confirm()
        if min(self.pin_qty, self.velcro_qty) < 0 or self.pin_qty + self.velcro_qty != self.rack_quantity:
            raise UserError(_('Pin and Velcro quantities must add up to the rack quantity.'))
        if not (self.pin_qty and self.velcro_qty):
            self.rm_fastening_type = 'velcro' if self.velcro_qty else 'pin'
            return super().action_confirm()
        if self.line_id.rm_bulk_line_id or self.line_id.rm_backing_id or self.line_id.rm_instructions:
            raise UserError(
                _(
                    'Split customised or bulk lines at their source to preserve the special instructions and pricing.'
                )
            )
        for kind, qty, line in [('pin', self.pin_qty, self.line_id), ('velcro', self.velcro_qty, False)]:
            portion = self.create(self._portion(kind, qty, line))
            result = super(RackWizard, portion).action_confirm()
        return result
