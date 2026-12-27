# -*- coding: utf-8 -*-
from odoo import _, api, fields, models
from odoo.exceptions import UserError
from odoo.osv import expression


class RmPersonSearchWizard(models.TransientModel):
    """Front-desk quick search: find an existing person by name, ID
    number, phone, mobile, email, rank, or unit - or fall through to
    creating a new one - then move straight into placing a Ribbon Rack
    order for them.

    Two modes, toggled by `deep_search`:
    - Off (default): one simple search box, matched against every
      searchable field via OR - the fast path for the common case.
    - On: the full per-field breakdown (Name/ID/Phone/Mobile/Email/
      Rank/Unit), each independently filterable, OR-combined across
      whichever ones are actually filled in.

    Confirming here only creates a Sale Order (with one Ribbon Rack
    line, priced at the person's current estimated rack price) - it
    does NOT trigger manufacturing yet. Manufacturing/allocation only
    happens only when staff apply the fulfillment choice on the
    confirmed rack line, so staff get a
    chance to review price/details first.
    """

    _name = 'rm.person.search.wizard'
    _description = 'Find or Create Person - Ribbon Rack Order'

    deep_search = fields.Boolean(
        string='Deep Search',
        help='Off: one simple search box, checked against every field. '
        'On: search each field (Name/ID/Phone/Mobile/Email/Rank/'
        'Unit) independently.',
    )
    search_term = fields.Char(string='Search')
    search_name = fields.Char(string='Search by Name')
    search_id_number = fields.Char(string='Search by ID Number')
    search_phone = fields.Char(string='Search by Phone')
    search_mobile = fields.Char(string='Search by Mobile')
    search_email = fields.Char(string='Search by Email')
    search_rank_id = fields.Many2one('rm.ranks', string='Search by Rank')
    search_unit_id = fields.Many2one('rm.unit', string='Search by Unit')
    result_person_ids = fields.Many2many('res.partner', string='Matches', compute='_compute_results')
    person_id = fields.Many2one(
        'res.partner',
        string='Selected Person',
        domain=[('is_person', '=', True)],
        help='Pick the matching person from the results above, or type '
        'a name/ID/phone/mobile/email directly into this field to '
        'search - or leave blank and use "No Match - Create New '
        'Person" instead.',
    )

    @api.depends(
        'deep_search',
        'search_term',
        'search_name',
        'search_id_number',
        'search_phone',
        'search_mobile',
        'search_email',
        'search_rank_id',
        'search_unit_id',
    )
    def _compute_results(self):
        Person = self.env['res.partner']
        for wizard in self:
            if wizard.deep_search:
                clauses = []
                if wizard.search_name:
                    clauses.append(('name', 'ilike', wizard.search_name))
                if wizard.search_id_number:
                    clauses.append(('id_number', 'ilike', wizard.search_id_number))
                if wizard.search_phone:
                    clauses.append(('phone', 'ilike', wizard.search_phone))
                if wizard.search_mobile:
                    clauses.append(('mobile', 'ilike', wizard.search_mobile))
                if wizard.search_email:
                    clauses.append(('email', 'ilike', wizard.search_email))
                if wizard.search_rank_id:
                    clauses.append(('rank_id', '=', wizard.search_rank_id.id))
                if wizard.search_unit_id:
                    clauses.append(('current_workplace', '=', wizard.search_unit_id.id))
            else:
                term = wizard.search_term
                clauses = (
                    [
                        ('name', 'ilike', term),
                        ('id_number', 'ilike', term),
                        ('rm_phone_mobile_search', 'ilike', term),
                        ('email', 'ilike', term),
                        ('rank_id.name', 'ilike', term),
                        ('current_workplace.name', 'ilike', term),
                    ]
                    if term
                    else []
                )
            if not clauses:
                wizard.result_person_ids = Person
                continue
            domain = expression.AND(
                [
                    [('is_person', '=', True)],
                    expression.OR([[c] for c in clauses]),
                ]
            )
            wizard.result_person_ids = Person.search(domain, limit=20)

    def action_create_new_person(self):
        """No match found - hand off to the standard Contacts form,
        pre-flagged as Personnel. Once saved there, come back to this
        wizard (or use the Decorations tab's own Issue/Build buttons
        directly) to place the order."""
        return {
            'type': 'ir.actions.act_window',
            'name': _('New Personnel'),
            'res_model': 'res.partner',
            'view_mode': 'form',
            'target': 'current',
            'context': {'default_is_person': True},
        }

    def action_confirm(self):
        """Create a Sale Order for the selected person with one Ribbon
        Rack line, priced at their current estimated rack price."""
        self.ensure_one()
        if not self.person_id:
            raise UserError(_('Select a person first (or create a new one).'))
        variant = self.person_id._resolve_rack_variant('ribbon')
        if not variant:
            raise UserError(
                _('%s has no acquisitions on the Acquisition Ledger yet to build a Ribbon Rack for.')
                % self.person_id.display_name
            )
        order = self.env['sale.order'].create(
            {
                'partner_id': self.person_id.id,
                'person_id': self.person_id.id,
                'order_line': [
                    (
                        0,
                        0,
                        {
                            'product_id': variant.id,
                            'rack_type': 'ribbon',
                            'product_uom_qty': 1,
                            'price_unit': self.person_id.rack_total_price,
                            'person_id': self.person_id.id,
                            'name': _('%s\n(For: %s)') % (variant.name, self.person_id.rm_rack_label()),
                        },
                    )
                ],
            }
        )
        return {
            'type': 'ir.actions.act_window',
            'name': _('Sale Order'),
            'res_model': 'sale.order',
            'view_mode': 'form',
            'res_id': order.id,
        }
