from hashlib import sha256
from odoo import _, api, fields, models
from odoo.exceptions import UserError, AccessError

ACCESS = 'ribbon_medal.group_rm_sales,ribbon_medal.group_rm_delivery'


def signature(bill):
    return sha256(repr((bill.id,bill.partner_id.id,bill.currency_id.id,bill.amount_total,bill.amount_tax,
                        [(l.id,l.name,l.quantity,l.price_unit,l.discount,l.tax_ids.ids,l.price_total)
                         for l in bill.invoice_line_ids])).encode()).hexdigest()


class InvoiceReview(models.TransientModel):
    _name = 'rm.invoice.review'
    _description = 'Review invoice before posting'
    order_id = fields.Many2one('sale.order',required=True)
    bill_id = fields.Many2one('account.move',required=True)
    fingerprint = fields.Char(required=True)
    customer_id = fields.Many2one(related='bill_id.partner_id')
    currency_id = fields.Many2one(related='bill_id.currency_id')
    lines = fields.One2many(related='bill_id.invoice_line_ids',compute_sudo=False)
    total = fields.Monetary(related='bill_id.amount_total')
    taxes = fields.Monetary(related='bill_id.amount_tax')

    @api.model
    def _open(self,order,bill):
        row = self.create({'order_id':order.id,'bill_id':bill.id,'fingerprint':signature(bill)})
        return dict(type='ir.actions.act_window',name=_('Review invoice'),res_model=self._name,
                    views=[(False,'form')],target='new',res_id=row.id)

    def action_continue(self):
        self.ensure_one()
        self.check_access('read')
        order = self.order_id
        if not order._rm_checked()['accounts']:
            raise AccessError(_('Billing access is required.'))
        return order.with_company(order.company_id)._rm_collect_payment(approval=self)


class Picking(models.Model):
    _inherit = 'stock.picking'
    rm_handover = fields.Json(readonly=True,copy=False,groups=ACCESS)
    rm_received_by = fields.Char(readonly=True,copy=False,groups=ACCESS)
    rm_signature = fields.Binary(readonly=True,copy=False,groups=ACCESS,attachment=False)
    rm_receiver_summary = fields.Text(compute='_receiver_summary',groups=ACCESS)

    @api.depends('rm_handover')
    def _receiver_summary(self):
        for pick in self:
            data = pick.rm_handover or {}
            pick.rm_receiver_summary = '\n'.join('%s · %s' % (key,value) for key,value in data.items() if value)

    @api.model_create_multi
    def create(self,vals_list):
        if any(any(v.get(k) for k in ('rm_handover','rm_received_by','rm_signature')) for v in vals_list):
            raise AccessError(_('Use the rack handover form.'))
        return super().create(vals_list)

    def write(self,vals):
        if {'rm_handover','rm_received_by','rm_signature'}.intersection(vals):
            raise AccessError(_('Handover details are saved during delivery.'))
        return super().write(vals)

    def button_validate(self):
        racks = self.filtered(lambda p:p.picking_type_code=='outgoing' and p._rm_control_lines())
        if not racks:
            return super().button_validate()
        if len(racks)!=len(self):
            raise UserError(_('Validate other transfers separately from rack deliveries.'))
        if len(self)==1 and self.env.user.has_group('ribbon_medal.group_rm_production'):
            prompt = self._rm_completion_prompt()
            if prompt:
                return prompt
        return self._rm_handover_prompt()

    def _rm_handover_prompt(self):
        self.check_access('write')
        lines = self.mapped('move_ids.rm_order_line_id')
        lines._rm_require_role('delivery')
        if not self or len(lines.order_id)!=1 or any(not l.rm_started for l in lines):
            raise UserError(_('Select started rack deliveries for a single order.'))
        if lines.rm_production_ids.filtered(lambda mo:mo.state not in ('done','cancel')):
            raise UserError(_('Complete production first.'))
        people = lines.person_id
        contact = people if len(people)==1 else lines.order_id.partner_id
        vals = dict(picking_ids=[(6,0,self.ids)],kind='self' if len(people)==1 else 'unit')
        if len(people)==1:
            vals.update(self.env['rm.handover']._contact_values(contact),contact_id=contact.id)
        row = self.env['rm.handover'].create(vals)
        return dict(type='ir.actions.act_window',res_model=row._name,res_id=row.id,
                    target='new',name=_('Who received the racks?'),views=[(False,'form')])

    def _rm_sign_delivery(self,wizard):
        self.ensure_one()
        self.check_access('write')
        lines = self._rm_control_lines()
        lines._rm_require_role('delivery')
        if self.state in ('cancel','done') or self.picking_type_code!='outgoing' or not lines or self.rm_handover:
            raise UserError(_('This rack delivery is no longer available.'))
        active = self.move_ids.filtered(lambda move: move.state not in ('done', 'cancel'))
        if (any(not move.rm_order_line_id or move.sale_line_id != move.rm_order_line_id for move in active)
                or lines.rm_production_ids.filtered(lambda mo: mo.state not in ('done', 'cancel'))):
            raise UserError(_('Check the delivery contents and finish all linked manufacturing first.'))
        self.action_assign()
        result = super().button_validate()
        if self.state!='done':
            raise UserError(_('Complete the transfer checks and reserve all items before signing.'))
        details = {'Received by':wizard.name.strip(),'Capacity':dict(wizard._fields['kind'].selection)[wizard.kind],
            'Mobile':wizard.mobile,'Rank':wizard.rank,'BP / ID':wizard.bp,'Designation':wizard.relationship,
            'Workplace':wizard.workplace,'Notes':wizard.notes,'Delivered by':self.env.user.name,
            'User ID':self.env.uid,'Contact ID':wizard.contact_id.id,'Received UTC':fields.Datetime.to_string(self.date_done)}
        super().write({'rm_received_by':wizard.name.strip(),'rm_handover':details,
                       'rm_signature':wizard.with_context(bin_size=False).sign})
        return result

    def action_rm_receipt(self):
        self.check_access('read')
        if any(not p.rm_handover for p in self):
            raise UserError(_('No handover has been recorded.'))
        return self.env.ref('ribbon_medal.rm_receipt_action').report_action(self)


class Handover(models.TransientModel):
    _name = 'rm.handover'
    _description = 'Record rack recipient'
    picking_ids = fields.Many2many('stock.picking',required=True)
    kind = fields.Selection([('self','Personnel'),('rep','Representative'),('unit','Unit representative'),
                             ('courier','Courier')],required=True)
    contact_id = fields.Many2one('res.partner')
    name = fields.Char()
    mobile = fields.Char()
    rank = fields.Char()
    bp = fields.Char(string='BP / ID')
    relationship = fields.Char(string='Relationship or designation')
    workplace = fields.Char()
    notes = fields.Text()
    sign = fields.Binary(string='Recipient signature')

    def _contact_values(self,p):
        return dict(name=p.name,mobile=p.mobile or p.phone,rank=p.rank_id.name,bp=p.id_number,
                    workplace=p.current_workplace.name)

    @api.onchange('contact_id')
    def _contact(self):
        self.update(self._contact_values(self.contact_id))

    @api.onchange('kind')
    def _reset(self):
        people = self.picking_ids.move_ids.rm_order_line_id.person_id
        self.contact_id = people if self.kind=='self' and len(people)==1 else False
        self.sign = False
        self.relationship = False
        self._contact()

    def action_deliver(self):
        self.ensure_one()
        self.check_access('read')
        picks = self.picking_ids
        picks.check_access('write')
        orders = picks.move_ids.rm_order_line_id.order_id
        if len(orders)!=1 or orders.company_id not in self.env.companies:
            raise UserError(_('Review the delivery order and company.'))
        orders.check_access('read')
        orders._rm_control_lock()
        picks.invalidate_recordset()
        if orders.state!='sale' or not (self.name or '').strip() or (self.kind!='self' and not (self.mobile or '').strip()):
            raise UserError(_('Check the order and enter a recipient name and representative mobile number.'))
        if self.kind=='self' and (not self.contact_id or picks.move_ids.rm_order_line_id.person_id!=self.contact_id):
            raise UserError(_('Select Representative when collecting for other personnel.'))
        for pick in picks:
            pick._rm_sign_delivery(self)
        return {'type':'ir.actions.act_window_close'}


class Sale(models.Model):
    _inherit = 'sale.order'
    rm_handover_ids = fields.Many2many('stock.picking',compute='_rm_handover_history',groups=ACCESS)

    @api.depends('picking_ids.rm_received_by')
    def _rm_handover_history(self):
        for order in self:
            order.rm_handover_ids = order.picking_ids.filtered('rm_received_by')

    def action_rm_receipts(self):
        self.ensure_one()
        self.check_access('read')
        return self.rm_handover_ids.action_rm_receipt()
