from odoo.exceptions import UserError
from odoo.tests import TransactionCase, tagged


@tagged('post_install', '-at_install')
class TestPersonnelDashboard(TransactionCase):
    def setUp(self):
        super().setUp()
        self.env.user.write({"groups_id": [(4, self.env.ref("ribbon_medal.group_rm_sales").id)]})

    def test_profile_read_and_combined_draft(self):
        person = self.env['res.partner'].create({
            'name': 'Profile Test', 'id_number': 'PROFILE-96', 'is_person': True})
        prb = self.env['rm.prb'].search([
            ('rule_category_id.name', '=', 'award'), ('is_ribbon', '=', True),
            ('is_medal', '=', True), ('ribbon_id', '!=', False), ('medal_id', '!=', False)], limit=1)
        self.assertTrue(prb)
        self.env['rm.personal.acquisition'].create({
            'person_id': person.id, 'prb_id': prb.id, 'award_year': 2020,
            'add_to_ribbon': True, 'add_to_big_medal': True})
        sale = self.env['sale.order']
        count = sale.search_count([])
        data = person.rm_profile_data()
        self.assertEqual(len(data['cards']), 3)
        self.assertEqual(data['counts']['awards'], 1)
        self.assertEqual(count, sale.search_count([]))
        action = person.action_rm_profile_quote(['ribbon', 'tunic_medal'])
        order = sale.browse(action['res_id'])
        self.assertEqual(order.state, 'draft')
        self.assertEqual(order.order_line.person_id, person)
        self.assertEqual(len(order.order_line), 2)
        self.assertFalse(order.picking_ids)
        self.assertFalse(order.order_line.rm_production_ids)
        data = person.rm_profile_data()
        self.assertEqual(data['counts']['orders'], 0)
        self.assertEqual(data['history'][0]['id'], order.id)
        with self.assertRaises(UserError):
            person.action_rm_profile_quote(['ribbon', 'ribbon'])

    def test_custom_design_wins_only_for_selected_type(self):
        person = self.env['res.partner'].create({
            'name': 'Custom Profile', 'id_number': 'PROFILE-97', 'is_person': True})
        awards = self.env['rm.prb'].search([
            ('rule_category_id.name', '=', 'award'), ('is_ribbon', '=', True),
            ('is_medal', '=', True), ('ribbon_id', '!=', False), ('medal_id', '!=', False)], limit=2)
        self.assertEqual(len(awards), 2)
        self.env['rm.personal.acquisition'].create(dict(
            person_id=person.id, prb_id=awards[0].id, award_year=2020,
            add_to_ribbon=True, add_to_big_medal=True))
        self.env['rm.acquisition.custom'].create(dict(person_id=person.id,
            award_id=awards[1].id, add_to_ribbon=True))
        cards = {card['kind']: card for card in person.rm_profile_data()['cards']}
        self.assertEqual(cards['ribbon']['standard']['names'], [awards[0].name])
        self.assertEqual(cards['ribbon']['names'], [awards[1].name])
        self.assertNotIn('standard', cards['tunic_medal'])
        action = person.action_rm_profile_quote(['ribbon'])
        line = self.env['sale.order'].browse(action['res_id']).order_line
        rack = self.env['rm.rack.product'].search([('product_id', '=', line.product_id.id)])
        self.assertEqual([a.id for row in rack._get_own_rows() for a in row], [awards[1].id])
        self.assertFalse(line.rm_started)

    def test_previous_order_and_draft_follow_selected_fastening(self):
        person = self.env['res.partner'].create(dict(name='Profile 98', id_number='PROFILE-98', is_person=True))
        awards = self.env['rm.prb'].search([
            ('is_ribbon', '=', True), ('ribbon_id', '!=', False), ('attachment_id', '=', False)], limit=2)
        for index, award in enumerate(awards):
            self.env['rm.acquisition.custom'].create(dict(person_id=person.id, award_id=award.id,
                                                         sequence=index + 1, add_to_ribbon=True))
        for kind, label in (('velcro', 'Velcro'), ('pin', 'Safety Pin')):
            order = self.env['sale.order'].browse(person.action_rm_profile_quote(['ribbon'])['res_id'])
            line = order.order_line
            price = line.price_unit
            line.rm_fastening_type = kind
            variant = line.product_id
            self.assertIn(label, variant.product_template_attribute_value_ids.mapped('name'))
            self.assertEqual(line.price_unit, price)
            order.action_confirm()
            self.assertEqual(variant, line.product_id)
            self.assertEqual(variant.product_tmpl_id, self.env.ref('ribbon_medal.product_ribbon_rack'))
            card = next(c for c in person.rm_profile_data()['cards'] if c['kind'] == 'ribbon')
            self.assertEqual(card['previous']['order'], order.name)
            self.assertEqual(card['previous']['fastening'], kind)
            self.assertEqual(card['standard']['points'], 0)
