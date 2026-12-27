from odoo import Command
from odoo.exceptions import ValidationError
from odoo.tests import TransactionCase, tagged


@tagged('post_install', '-at_install')
class TestUnifiedAcquisition(TransactionCase):
    def setUp(self):
        super().setUp()
        self.person = self.env['res.partner'].create({
            'name': 'Unified acquisition QA', 'is_person': True, 'id_number': 'QA84-UNIFIED',
        })
        self.award = self.env.ref('ribbon_medal.ribbon_medal_prb_bpm')
        self.mission = self.env.ref('ribbon_medal.ribbon_medal_prb_unamid')

    def test_both_tabs_and_ledger(self):
        self.person.write({'personal_acquisition_ids': [
            Command.create({'prb_id': self.award.id, 'award_year': 2020, 'add_to_ribbon': False}),
            Command.create({'prb_id': self.mission.id, 'award_year': 2021}),
        ]})
        self.assertEqual(self.person.personal_award_ledger_ids.prb_id, self.award)
        self.assertEqual(self.person.mission_ledger_ids.prb_id, self.mission)
        rows = self.env['rm.acquisition'].search([('person_id', '=', self.person.id)])
        self.assertEqual(set(rows.mapped('source')), {'personal', 'mission'})
        self.assertFalse(rows.filtered(lambda r: r.source == 'personal').add_to_ribbon)
        self.person.personal_award_ledger_ids.write({'prb_id': self.mission.id})
        self.assertFalse(self.person.personal_award_ledger_ids)
        self.assertEqual(len(self.person.mission_ledger_ids), 2)
        self.person.mission_ledger_ids.unlink()
        self.assertFalse(self.person.personal_acquisition_ids)

    def test_both_filtered_inputs(self):
        self.person.write({
            'personal_award_ledger_ids': [Command.create({'prb_id': self.award.id})],
            'mission_ledger_ids': [Command.create({'prb_id': self.mission.id})],
        })
        self.assertEqual(set(self.person.personal_acquisition_ids.mapped('acquisition_type')),
                         {'award', 'mission'})

    def test_invalid_acquisition(self):
        for prb, year in [(self.award, 1899),
                          (self.env.ref('ribbon_medal.ribbon_medal_prb_jesthata_1'), 2020)]:
            with self.assertRaises(ValidationError), self.env.cr.savepoint():
                self.env['rm.personal.acquisition'].create({
                    'person_id': self.person.id, 'prb_id': prb.id, 'award_year': year})
