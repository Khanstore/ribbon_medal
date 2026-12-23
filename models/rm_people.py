from collections import defaultdict
from odoo import _, api, fields, models
from odoo.exceptions import AccessError, UserError
from .rm_preference import preference, split
from .rm_fastening import FASTENINGS

SALES = 'ribbon_medal.group_rm_sales'
MANAGER = 'ribbon_medal.group_ribbon_medal_manager'
LABELS = ['Unrated','Very Bad','Bad','Rough','Excessive Bargaining','Bargaining','Average','Good','Better','Very Good','Best']
COLORS = ['transparent','#ffd3d3','#ffe2de','#ffdbba','#ffead3','#ffedac','#fff7da','#e1f4dc','#c7eed4','#dbecff','#eadeff']


class Partner(models.Model):
    _inherit = 'res.partner'

    rm_pin_preference = fields.Selection(FASTENINGS, string='Preferred fastening')
    rm_history_note = fields.Text(compute='_rm_history_summary', string='Fastening history', groups=SALES)
    rm_review_ids = fields.One2many('rm.behaviour.review','partner_id',groups=SALES)
    rm_review_badge = fields.Html(compute='_rm_badge', groups=SALES, sanitize=False)
    rm_score = fields.Integer(company_dependent=True, readonly=True, copy=False, groups=SALES)
    rm_latest_comment = fields.Text(compute='_rm_badge', groups=SALES)

    @api.model_create_multi
    def create(self, vals_list):
        if any('rm_score' in v for v in vals_list) or 'default_rm_score' in self.env.context:
            raise AccessError(_('Set ratings using Review Customer.'))
        return super().create(vals_list)

    def write(self, vals):
        if 'rm_score' in vals:
            raise AccessError(_('Set ratings using Review Customer.'))
        return super().write(vals)

    def _rm_save_rating(self, value):
        super(Partner, self).write({'rm_score': value})

    @api.depends_context('company')
    @api.depends('rm_score','rm_review_ids')
    def _rm_badge(self):
        for p in self:
            reviews = p.rm_review_ids.filtered(lambda r: r.company_id == self.env.company)
            n = int(reviews.filtered('score')[:1].score or 0)
            p.rm_review_badge = '<div class="p-2 rounded fw-bold rm_tint_%s" style="background:%s;color:#20273a">%d/10 · %s</div>' % (n, COLORS[n], n, LABELS[n]) if n else False
            p.rm_latest_comment = reviews[:1].comment

    def action_rm_review_customer(self):
        self.ensure_one()
        self.check_access('read')
        return dict(type='ir.actions.act_window',res_model='rm.behaviour.review',target='new',
                    name=_('Review Customer'),views=[(False,'form')],context={'default_partner_id':self.id})

    @api.depends('is_person','rm_pin_preference')
    @api.depends_context('company')
    def _rm_history_summary(self):
        for p in self:
            p.rm_history_note = p._rm_pattern()[2] if p.is_person and p._origin else False

    def _rm_pattern(self,company=None):
        self.ensure_one()
        company = company or self.env.company
        rows = self.env['sale.order.line'].search([
            ('person_id','=',self._origin.id or 0),('company_id','=',company.id),('state','=','sale'),
            ('rack_type','=','ribbon'),('rm_cancelled','=',False),('rm_fastening_type','in',['pin','velcro'])])
        grouped = defaultdict(lambda:[0,0])
        for row in rows.sorted(lambda r:(r.order_id.date_order,r.order_id.id),reverse=True):
            grouped[row.order_id.id][int(row.rm_fastening_type=='velcro')] += int(row.product_uom_qty)
        pairs = [tuple(v) for v in grouped.values() if sum(v)]
        regular,last,alert = preference(pairs,self.rm_pin_preference,company.rm_default_fastener or 'pin')
        label = ('Safety Pin' if not regular[1] else 'Velcro' if not regular[0] else '%s pin / %s Velcro ratio' % regular)
        note = ('⚠ Check last order. ' if alert else '') + ('Override' if self.rm_pin_preference else 'Suggested') + ' · ' + label
        if pairs:
            note += '\nLast order · %s pin, %s Velcro. ' % last + 'Total · %s pin, %s Velcro.' % tuple(map(sum,zip(*pairs)))
        else:
            note += ' · No previous orders'
        return regular,last,note


class Company(models.Model):
    _inherit = 'res.company'
    rm_default_fastener = fields.Selection(FASTENINGS, default='pin',string='Default rack fastening')


class Review(models.Model):
    _name = 'rm.behaviour.review'
    _description = 'Internal customer feedback'
    _order = 'id desc'
    _rec_name = 'partner_id'
    partner_id = fields.Many2one('res.partner',required=True,index=True,ondelete='cascade')
    company_id = fields.Many2one('res.company',required=True,default=lambda self:self.env.company)
    order_id = fields.Many2one('sale.order',ondelete='set null')
    score = fields.Selection([(str(i),label) for i,label in enumerate(LABELS)],string='Rating')
    comment = fields.Text(required=True)

    @api.model_create_multi
    def create(self,vals_list):
        for vals in vals_list:
            if (vals.get('score') or self.env.context.get('default_score')) and not self.env.user.has_group(MANAGER):
                raise AccessError(_('Only managers can change a rating.'))
            if not (vals.get('comment') or '').strip():
                raise UserError(_('Describe the interaction.'))
            partner = self.env['res.partner'].browse(vals.get('partner_id'))
            partner.check_access('read')
            if vals.get('order_id'):
                order = self.env['sale.order'].browse(vals['order_id'])
                order.check_access('read')
                if order.partner_id != partner or order.company_id != self.env.company:
                    raise UserError(_('Select an order for this customer in the active company.'))
            vals['company_id'] = self.env.company.id
        reviews = super().create(vals_list)
        for review in reviews:
            review.partner_id.check_access('read')
            if review.company_id!=self.env.company or (review.partner_id.company_id and review.partner_id.company_id!=review.company_id):
                raise UserError(_('Review a customer in the active company.'))
            if review.order_id:
                review.order_id.check_access('read')
                if review.order_id.company_id!=review.company_id or review.order_id.partner_id!=review.partner_id:
                    raise UserError(_('Check review customer and order.'))
        for review in reviews.filtered('score'):
            if not self.env.user.has_group(MANAGER):
                raise AccessError(_('Only managers can change a rating.'))
            review.partner_id.with_company(review.company_id)._rm_save_rating(int(review.score))
        return reviews


class Sale(models.Model):
    _inherit = 'sale.order'
    rm_review_badge = fields.Html(related='partner_id.rm_review_badge',groups=SALES,sanitize=False)
    rm_latest_comment = fields.Text(related='partner_id.rm_latest_comment',groups=SALES,compute_sudo=False)

    def action_rm_review_customer(self):
        self.ensure_one()
        self.check_access('read')
        action = self.partner_id.action_rm_review_customer()
        action['context']['default_order_id'] = self.id
        return action


class RackWizard(models.TransientModel):
    _inherit = 'rm.sale.line.person.wizard'
    pin_qty = fields.Integer(string='Safety Pin')
    velcro_qty = fields.Integer(string='Velcro')
    history_note = fields.Text(compute='_history')
    has_history = fields.Boolean(compute='_history')

    def _pattern(self):
        if not self.env.user.has_group(SALES):
            return ((1,0),(0,0),'')
        return self.person_id._rm_pattern((self.line_id.order_id or self.order_id).company_id) if self.person_id else ((1,0),(0,0),'')

    @api.depends('person_id','preview_revision','rack_type')
    def _history(self):
        for w in self:
            regular,last,note = w._pattern() if w.rack_type=='ribbon' else (None,(0,0),'')
            w.history_note = note
            w.has_history = bool(sum(last))

    @api.model_create_multi
    def create(self,vals_list):
        records = super().create(vals_list)
        for w in records.filtered(lambda r:r.rack_type=='ribbon' and not (r.pin_qty or r.velcro_qty)):
            kind = w.line_id.rm_fastening_type or w.rm_fastening_type
            pair = (int(kind=='pin'),int(kind=='velcro')) if kind else w._pattern()[0]
            w._fill(pair)
        return records

    def _fill(self,pair):
        p,v = split(max(0,int(self.rack_quantity)),pair)
        self.update({'pin_qty':p,'velcro_qty':v,'rm_fastening_type':'velcro' if v else 'pin'})

    @api.onchange('person_id','rack_type')
    def _suggest(self):
        if self.rack_type=='ribbon' and not self.configuration_locked:
            self._fill(self._pattern()[0])

    @api.onchange('rack_quantity')
    def _balance_total(self):
        if self.rack_type=='ribbon' and self.pin_qty+self.velcro_qty!=self.rack_quantity:
            self._fill((self.pin_qty,self.velcro_qty) if self.pin_qty+self.velcro_qty else self._pattern()[0])

    @api.onchange('pin_qty')
    def _pins(self):
        if self.rack_type=='ribbon':
            self.pin_qty = max(0,min(self.pin_qty,int(self.rack_quantity)))
            self.velcro_qty = max(0,int(self.rack_quantity)-self.pin_qty)
            self.rm_fastening_type = 'velcro' if self.velcro_qty else 'pin'

    @api.onchange('velcro_qty')
    def _velcro(self):
        if self.rack_type=='ribbon':
            self.velcro_qty = max(0,min(self.velcro_qty,int(self.rack_quantity)))
            self.pin_qty = max(0,int(self.rack_quantity)-self.velcro_qty)
            self.rm_fastening_type = 'velcro' if self.velcro_qty else 'pin'

    def action_regular(self):
        self._fill(self._pattern()[0])
        return self.action_refresh_stock()

    def action_last(self):
        self._fill(self._pattern()[1])
        return self.action_refresh_stock()

    def _portion(self,kind,qty,existing):
        return dict(order_id=(self.line_id.order_id or self.order_id).id,line_id=existing.id if existing else False,
            rack_type='ribbon',person_id=self.person_id.id,rack_quantity=qty,rm_supply_mode=self.rm_supply_mode,
            rm_fastening_type=kind, pin_qty=qty if kind=='pin' else 0,velcro_qty=qty if kind=='velcro' else 0,
            rm_fastening_override=kind=='velcro' and self.rm_fastening_override,
            rm_fastening_product_id=self.rm_fastening_product_id.id,rm_fastening_extra=self.rm_fastening_extra,
            rm_fastening_cm=self.rm_fastening_cm)

    def _rack_catalogue_preview(self):
        if self.rack_type!='ribbon' or not (self.pin_qty and self.velcro_qty and self.rack_quantity>0):
            return super()._rack_catalogue_preview()
        items = []
        for kind,qty in [('pin',self.pin_qty),('velcro',self.velcro_qty)]:
            w = self.new(self._portion(kind,qty,self.line_id))
            image,parts = super(RackWizard,w)._rack_catalogue_preview()
            for name,product,n in parts:
                if name.startswith(_('Ribbon row %s', '').strip()) and kind=='velcro':
                    continue
                common = name.startswith(_('Ribbon row %s', '').strip())
                items.append((name if common else ('Pin · ' if kind=='pin' else 'Velcro · ')+name,
                              product,n if common else n*qty/self.rack_quantity))
        return image,items

    def action_confirm(self):
        self.ensure_one()
        if self.rack_type!='ribbon' or self.line_id.rm_snapshot:
            return super().action_confirm()
        if min(self.pin_qty,self.velcro_qty)<0 or self.pin_qty+self.velcro_qty!=self.rack_quantity:
            raise UserError(_('Pin and Velcro quantities must add up to the rack quantity.'))
        if not (self.pin_qty and self.velcro_qty):
            self.rm_fastening_type = 'velcro' if self.velcro_qty else 'pin'
            return super().action_confirm()
        if self.line_id.rm_bulk_line_id or self.line_id.rm_backing_id or self.line_id.rm_instructions:
            raise UserError(_('Split customised or bulk lines at their source to preserve the special instructions and pricing.'))
        for kind,qty,line in [('pin',self.pin_qty,self.line_id),('velcro',self.velcro_qty,False)]:
            portion = self.create(self._portion(kind,qty,line))
            result = super(RackWizard,portion).action_confirm()
        return result
