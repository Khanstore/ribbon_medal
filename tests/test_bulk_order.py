from base64 import b64encode
from datetime import date
from io import BytesIO
from zipfile import ZipFile

from lxml import html

from odoo import Command
from odoo.exceptions import UserError
from odoo.tests import TransactionCase, tagged


@tagged('post_install', '-at_install')
class TestBulkOrder(TransactionCase):

    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls.buyer = cls.env['res.partner'].create({'name': 'Bulk Test Customer', 'is_company': True})
        cls.rank = cls.env.ref('ribbon_medal.Police_ranks_PC')
        cls.award = cls.env.ref('ribbon_medal.ribbon_medal_prb_jesthata_1')
        cls.second_award = cls.env.ref('ribbon_medal.ribbon_medal_prb_jesthata_2')
        cls.first, cls.second = cls.env['res.partner'].create([
            {'name': 'First Bulk Person', 'id_number': '0012345678', 'mobile': '01711-234567',
             'rank_id': cls.rank.id, 'is_person': True},
            {'name': 'Second Bulk Person', 'id_number': '0022345678', 'mobile': '01811234567',
             'rank_id': cls.rank.id, 'is_person': True},
        ])
        cls._give_award(cls.first, cls.award)
        cls._give_award(cls.second, cls.award)
        cls._give_award(cls.second, cls.second_award)

    @classmethod
    def _give_award(cls, person, award):
        cls.env['rm.acquisition.custom'].create({
            'person_id': person.id, 'award_id': award.id, 'source': 'personal', 'add_to_ribbon': True})

    def _bulk(self):
        return self.env['rm.bulk.order'].create({'name': 'Bulk QA', 'partner_id': self.buyer.id})

    def test_bengali_word_maps_reviews_and_preserves_existing_name(self):
        bulk = self._bulk()
        xml = ('<w:document xmlns:w="http://schemas.openxmlformats.org/wordprocessingml/2006/main">'
               '<w:body><w:tbl>')
        for values in (('ক্রমিক নং', 'নাম', 'বিপি নম্বর', 'পদবি', 'যোগদানের তারিখ'),
                       ('০০৭', 'মোঃ কামাল হোসেন', '০০১২৩৪৫৬৭৮', 'কনস্টেবল', '১২/১২/২০২০')):
            xml += '<w:tr>' + ''.join('<w:tc><w:p><w:r><w:t>%s</w:t></w:r></w:p></w:tc>' % value
                                     for value in values) + '</w:tr>'
        xml += '</w:tbl></w:body></w:document>'
        stream = BytesIO()
        with ZipFile(stream, 'w') as archive:
            archive.writestr('word/document.xml', xml)
        self.first.name_eng = 'Verified Kamal Hosain'
        wizard = self.env['rm.bulk.order.import'].create({
            'bulk_id': bulk.id, 'filename': 'বাংলা.docx', 'upload': b64encode(stream.getvalue())})
        wizard.action_read_file()
        self.assertEqual(wizard.file_type, 'word')
        self.assertTrue(wizard.review_required)
        wizard.action_review_people()
        self.assertEqual(wizard.review_line_ids.source_name, 'Md. Kamal Hossain')
        self.assertEqual(wizard.review_line_ids.source_bp, '0012345678')
        wizard.review_confirmed = True
        wizard.action_import()
        self.assertFalse(bulk.sale_order_id)
        self.assertEqual(bulk.line_ids.serial, '007')
        bulk.line_ids.action_insert_as_person()
        self.assertEqual(bulk.line_ids.person_id, self.first)
        self.assertEqual(self.first.name_eng, 'Verified Kamal Hosain')
        self.assertEqual(self.first.name_bng, 'মোঃ কামাল হোসেন')

    def test_import_matches_creates_and_continues_after_conflict(self):
        bulk = self._bulk()
        content = ('No.,Name (English transliteration),BP Number,Mobile Number,Rank (English),'
                   'Rack Quantity,Extensions per Rack,Joining Date\n'
                   '001,Verified Name,0012345678,+8801711234567,Constable,2,1,12/12/2020\n'
                   '004,Conflict,0032345678,01811234567,Constable,1,0,12/12/2020\n'
                   '020,New Personnel,9820234567,01911234567,Constable,1,0,12/12/2020\n')
        wizard = self.env['rm.bulk.order.import'].create({
            'bulk_id': bulk.id, 'filename': 'personnel.csv', 'upload': b64encode(content.encode())})
        wizard.action_read_file()
        self.assertEqual(wizard.row_count, 3)
        wizard.action_import()
        self.assertFalse(bulk.sale_order_id)
        bulk.action_prepare_lines()
        first, conflict, new = bulk.line_ids
        self.assertEqual(bulk.line_ids.mapped('serial'), ['001', '004', '020'])
        self.assertEqual(first.person_id, self.first)
        self.assertEqual(first.person_id.name_eng, 'Verified Name')
        self.assertEqual(first.status, 'ready')
        self.assertEqual(conflict.status, 'review')
        self.assertFalse(conflict.person_id)
        self.assertEqual(new.status, 'ready', new.issue)
        self.assertTrue(new.person_id.is_person)
        self.assertEqual(first.person_id.rm_joining_date, date(2020, 12, 12))
        self.assertEqual(new.person_id.rm_joining_date, date(2020, 12, 12))
        self.assertEqual(new.person_id.service_confirmation_date, date(2020, 12, 12))
        self.assertFalse(bulk.sale_order_id)
        self.assertEqual(first.prepared_rack_ids.product_uom_qty, 2)
        self.assertEqual((bulk.rack_count, bulk.extension_total), (3, 2))
        self.assertGreater(new.points_per_rack, 0)

        bulk.action_prepare_lines()
        bulk.action_prepare_lines()
        self.assertEqual(new.status, 'ready')
        self.assertEqual(len(bulk.line_ids.prepared_rack_ids), 2)
        action = bulk.action_create_quotation()
        preview = self.env[action['res_model']].browse(action['res_id'])
        self.assertTrue(preview.can_create)
        self.assertFalse(bulk.quotation_ids)
        preview.action_create_ready()
        self.assertEqual(first.sale_line_id.order_id.partner_id, self.buyer)
        self.assertEqual(len(bulk.quotation_ids.order_line), 2)
        self.assertEqual(bulk.backorder_row_ids, conflict)
        self.assertFalse(bulk.line_ids.prepared_rack_ids)
        with self.assertRaises(UserError):
            preview.action_create_ready()
        with self.assertRaises(UserError):
            wizard.action_import()

    def test_import_service_dates_preserves_blanks_and_retries_an_invalid_row(self):
        prior_dates = {'rm_joining_date': date(2020, 1, 9), 'service_confirmation_date': date(2021, 1, 9)}
        (self.first | self.second).write(prior_dates)
        bulk = self._bulk()
        content = ('No.,Name,BP Number,Joining Date,Service Confirmation Date\n'
                   '001,First Bulk Person,0012345678,31/02/2020,2021-06-12T00:00:00\n'
                   '002,Second Bulk Person,0022345678,,\n')
        wizard = self.env['rm.bulk.order.import'].create({
            'bulk_id': bulk.id, 'filename': 'dates.csv', 'upload': b64encode(content.encode())})
        wizard.action_read_file()
        self.assertEqual(wizard.column_ids.mapped('destination')[-2:],
                         ['source_joining_date', 'source_service_confirmation_date'])
        wizard.action_import()
        self.assertFalse(bulk.sale_order_id)
        bulk.action_prepare_lines()
        first, second = bulk.line_ids
        self.assertEqual((first.status, second.status), ('review', 'ready'))
        self.assertIn('Joining Date', first.issue)
        self.assertEqual(first.source_joining_date, '31/02/2020')
        self.assertEqual(self.first.service_confirmation_date, prior_dates['service_confirmation_date'])
        self.assertEqual(self.second.rm_joining_date, prior_dates['rm_joining_date'])
        self.assertEqual(self.second.service_confirmation_date, prior_dates['service_confirmation_date'])

        self.assertEqual(bulk.review_count, 1)
        self.assertEqual(bulk.pending_count, 0)
        self.assertEqual(first.search(bulk.action_show_review()['domain']), first)
        other_ids = second.prepared_rack_ids.ids
        first.source_joining_date = '২৯/০২/২০২০'
        first.action_retry_row()
        self.assertEqual(second.prepared_rack_ids.ids, other_ids)
        self.assertFalse(first.search(bulk.action_show_review()['domain']))
        self.assertFalse(bulk.sale_order_id)
        self.assertEqual(first.status, 'ready')
        self.assertEqual(self.first.rm_joining_date, date(2020, 2, 29))
        self.assertEqual(self.first.service_confirmation_date, date(2021, 6, 12))

    def test_bangla_name_review_saves_the_approved_spelling(self):
        bulk = self._bulk()
        original = 'মোঃ আব্দুর রহমান'
        content = ('ক্রমিক নং,নাম,বিপি নম্বর,পদবী\n'
                   f'২৯,{original},০০১২৩৪৫৬৭৮,কনস্টেবল\n')
        wizard = self.env['rm.bulk.order.import'].create({
            'bulk_id': bulk.id, 'filename': 'bangla.csv', 'upload': b64encode(content.encode())})
        wizard.action_read_file()
        self.assertTrue(wizard.review_required)
        wizard.action_import()
        self.assertEqual(wizard.state, 'review')
        self.assertFalse(bulk.line_ids)
        preview = wizard.review_line_ids
        self.assertEqual(preview.source_name, 'Md. Abdur Rahman')
        self.assertEqual(preview.source_name_bng, original)
        self.assertEqual(preview.source_bp, '0012345678')
        with self.assertRaises(UserError):
            wizard.action_import()
        preview.source_name = 'Mohammad Abdur Rahman'
        wizard.review_confirmed = True
        wizard.action_import()
        self.assertFalse(bulk.sale_order_id)
        bulk.action_prepare_lines()
        self.assertEqual(bulk.line_ids.person_id, self.first)
        self.assertEqual(bulk.line_ids.serial, '29')
        self.assertEqual(self.first.name_eng, 'Mohammad Abdur Rahman')
        self.assertEqual(self.first.name_bng, original)

    def test_insert_as_person_links_only_the_selected_row(self):
        bulk = self._bulk()
        source = {'bulk_id': bulk.id, 'source_name': 'New Bulk Person', 'source_bp': 'BULK-MANUAL-AWARD',
                  'source_mobile': '01922345678', 'source_rank': 'Constable'}
        first, repeat = self.env['rm.bulk.order.line'].create([
            dict(source, serial='007'), dict(source, serial='008')])
        bulk.action_prepare_lines()
        self.assertEqual((first.status, repeat.status), ('review', 'review'))

        first.action_insert_as_person()
        person = first.person_id
        self.assertTrue(person.is_person)
        self.assertEqual(first.selected_person_id, person)
        self.assertEqual(person.rank_id, self.rank)
        self.assertFalse(person.rm_joining_date)
        self.assertEqual(first.status, 'pending')
        self.assertFalse(bulk.sale_order_id)
        self.assertFalse(repeat.person_id)

        first.action_insert_as_person()
        self.assertEqual(first.person_id, person)
        self.assertEqual(first.selected_person_id, person)
        repeat.action_insert_as_person()
        self.assertFalse(repeat.person_id)
        self.assertFalse(repeat.selected_person_id)
        self.assertIn('already linked', repeat.issue)
        self.assertEqual(self.env['res.partner'].search([('id_number', '=', source['source_bp'])]), person)

        repeat.excluded = True
        with self.assertRaises(UserError):
            repeat.action_insert_as_person()
        bulk.action_prepare_lines()
        self.assertEqual(first.status, 'review')
        self.assertIn('Service Confirmation Date', first.issue)
        self.assertIn('Review Awards', first.issue)
        self.assertFalse(bulk.sale_order_id)

        bulk_dialog = first.action_review_awards()
        self.assertEqual(bulk_dialog['res_id'], person.id)
        self.assertTrue(bulk_dialog['context']['rm_awards_from_bulk'])
        for quote in (person.action_issue_ribbon_rack, person.action_issue_tunic_medal_rack,
                      person.action_issue_meskit_medal_rack):
            dialog = quote()
            self.assertEqual(dialog['res_model'], 'res.partner')
            self.assertEqual(dialog['res_id'], person.id)
            self.assertEqual(dialog['target'], 'new')
            self.assertFalse(dialog['context']['rm_awards_from_bulk'])

        person.write({'personal_award_ledger_ids': [Command.create({'prb_id': self.env.ref('ribbon_medal.ribbon_medal_prb_bpm').id})]})
        quote = person.action_issue_ribbon_rack()
        self.assertEqual(quote['res_model'], 'sale.order')
        self.assertEqual(self.env['sale.order'].browse(quote['res_id']).order_line.person_id, person)
        bulk.action_prepare_lines()
        self.assertEqual((first.status, repeat.status), ('ready', 'excluded'))

    def test_first_rack_uses_a_qualifying_service_confirmation_date(self):
        bulk = self._bulk()
        row = self.env['rm.bulk.order.line'].create({
            'bulk_id': bulk.id, 'source_name': 'New Personnel with Service Date',
            'source_bp': '8210567891', 'source_rank': 'Constable',
            'source_joining_date': '23/07/2010', 'source_service_confirmation_date': '12/11/2010',
        })
        row.action_insert_as_person()
        self.assertEqual(row.selected_person_id, row.person_id)
        self.assertEqual(row.person_id.rm_joining_date, date(2010, 7, 23))
        self.assertEqual(row.person_id.service_confirmation_date, date(2010, 11, 12))
        self.assertFalse(row.person_id.personal_award_ledger_ids)
        bulk.action_prepare_lines()
        self.assertEqual(row.status, 'ready', row.issue)

    def test_insert_estimates_bp_service_dates_and_preparation_repairs_old_rows(self):
        bulk = self._bulk()
        row = self.env['rm.bulk.order.line'].create({
            'bulk_id': bulk.id, 'source_name': 'BP Service Date Personnel',
            'source_bp': '৮২১০৫৬৭৮৯২', 'source_rank': 'Constable',
        })
        row.action_insert_as_person()
        person = row.person_id
        self.assertEqual(row.selected_person_id, person)
        estimate = date(2010, 1, 1)
        self.assertEqual(row.person_joining_date, estimate)
        self.assertEqual(row.person_confirmation_date, estimate)

        person.write({'rm_joining_date': False, 'service_confirmation_date': False})
        bulk.action_prepare_lines()
        self.assertEqual(row.person_joining_date, estimate)
        self.assertEqual(row.person_confirmation_date, estimate)
        self.assertEqual(row.status, 'ready', row.issue)

    def test_exact_identifiers_link_independently_of_roster_rank(self):
        other_rank = self.env['rm.ranks'].create({
            'name': 'Test Other Force Rank', 'code': 'QA-LINK',
            'force_id': self.env.ref('ribbon_medal.force_army').id,
        })
        for identifiers, rank_values in (
            ({'source_bp': self.first.id_number}, {}),
            ({'source_mobile': self.first.mobile}, {'source_rank': 'Unrecognized imported rank'}),
            ({'source_bp': self.first.id_number, 'source_mobile': self.first.mobile},
             {'rank_id': other_rank.id}),
        ):
            row = self.env['rm.bulk.order.line'].create({
                'bulk_id': self._bulk().id, **identifiers, **rank_values,
            })
            row.action_insert_as_person()
            self.assertEqual(row.person_id, self.first, row.issue)
            self.assertEqual(self.first.rank_id, self.rank)

    def test_invalid_rank_does_not_block_match_to_contact_without_rank(self):
        contact = self.env['res.partner'].create({'name': 'Contact Without Rank', 'id_number': 'QA-NO-RANK'})
        row = self.env['rm.bulk.order.line'].create({
            'bulk_id': self._bulk().id, 'source_bp': contact.id_number, 'source_rank': 'Unrecognized rank',
        })
        row.action_insert_as_person()
        self.assertEqual(row.person_id, contact, row.issue)
        self.assertFalse(contact.rank_id)

    def test_manual_duplicates_and_point_rate(self):
        bulk = self._bulk()
        rows = self.env['rm.bulk.order.line'].create([
            {'bulk_id': bulk.id, 'serial': '007', 'selected_person_id': self.first.id, 'requested_qty': 2},
            {'bulk_id': bulk.id, 'serial': '008', 'selected_person_id': self.first.id},
            {'bulk_id': bulk.id, 'serial': '011', 'selected_person_id': self.second.id},
        ])
        bulk.action_prepare_lines()
        self.assertEqual(rows.mapped('status'), ['review', 'review', 'ready'])
        rows[0].action_insert_as_person()
        self.assertEqual(rows[0].person_id, self.first)
        self.assertFalse(rows[0].sale_line_id)
        rows[1].excluded = True
        bulk.action_prepare_lines()
        self.assertEqual(rows.mapped('status'), ['ready', 'excluded', 'ready'])
        self.assertEqual(rows.mapped('serial'), ['007', '008', '011'])
        self.assertEqual(rows.mapped('points_per_rack'), [1, 0, 2])
        self.assertEqual((bulk.rack_count, bulk.point_total), (3, 4))
        second_price = rows[2].unit_price
        bulk.write({'rate_per_rack': 49, 'rate_point_count': 1})
        bulk.action_apply_rate()
        self.assertEqual(rows[0].unit_price, 49)
        self.assertEqual(rows[2].unit_price, second_price)

    def test_mixed_racks_individual_and_average_pricing(self):
        self.first.custom_ledger_ids.write({'add_to_big_medal': True, 'add_to_mini_medal': True})
        bulk = self._bulk()
        row = self.env['rm.bulk.order.line'].create({
            'bulk_id': bulk.id, 'selected_person_id': self.first.id,
            'requested_qty': 2, 'tunic_qty': 3, 'meskit_qty': 1,
        })
        bulk.action_prepare_lines()
        self.assertFalse(bulk.sale_order_id)
        lines = {line.rack_type: line for line in row.prepared_rack_ids}
        self.assertEqual({kind: line.product_uom_qty for kind, line in lines.items()},
                         {'ribbon': 2, 'tunic_medal': 3, 'meskit_medal': 1}, row.issue)
        self.assertEqual(bulk.rack_count, 6)
        self.assertEqual(bulk.point_total, 6)

        bulk.write({'ribbon_rate_mode': 'individual',
                    'tunic_medal_rate_mode': 'average', 'tunic_medal_average_rate': 17.25})
        ribbon = bulk.ribbon_rate_ids
        self.assertFalse(lines['ribbon'].price_ready)
        action = bulk.action_create_quotation()
        preview = self.env[action['res_model']].browse(action['res_id'])
        self.assertTrue(preview.can_create)
        self.assertIn('0 ready, 1 to review', preview.summary)
        self.assertFalse(bulk.quotation_ids)
        ribbon.individual_rate = 11
        self.assertEqual(lines['ribbon'].price_unit, 11)
        bulk.action_apply_point_rates()
        self.assertEqual((ribbon.points, ribbon.amount), (2, 22))
        self.assertEqual(lines['ribbon'].price_unit, 11)
        self.assertEqual(lines['tunic_medal'].price_unit, 17.25)
        self.assertEqual(bulk.tunic_medal_rate_ids.amount, 51.75)
        self.assertEqual(bulk.prepared_amount, sum(row.prepared_rack_ids.mapped('price_subtotal')))
        preview.action_create_ready()
        self.assertEqual(len(bulk.quotation_ids), 3)
        self.assertTrue(all(len(order.order_line) == 1 for order in bulk.quotation_ids))
        lines = {line.rack_type: line for line in row.sale_line_ids}
        self.assertEqual(lines['ribbon'].price_unit, 11)
        self.assertEqual(lines['tunic_medal'].price_unit, 17.25)
        lines['ribbon'].price_unit = 1
        lines['ribbon'].order_id.action_rm_open_split_quote()
        self.assertEqual(lines['ribbon'].price_unit, 11)

        self._give_award(self.first, self.second_award)
        bulk.invalidate_recordset(['acquisition_changes'])
        self.assertIn(self.second_award.display_name, bulk.acquisition_changes)
        row.action_refresh_acquisitions()
        self.assertEqual(row.sale_line_ids, lines['ribbon'] | lines['tunic_medal'] | lines['meskit_medal'])
        self.assertEqual(lines['ribbon'].product_uom_qty, 2)
        new_rate = bulk.ribbon_rate_ids.filtered(lambda rate: rate.award_id == self.second_award)
        new_rate.individual_rate = 15
        bulk.action_apply_point_rates()
        self.assertEqual(lines['ribbon'].price_unit, 26)
        self.assertEqual(sum(bulk.ribbon_rate_ids.mapped('points')), 4)

    def test_explicit_zero_ribbon_rate_is_ready(self):
        bulk = self._bulk()
        row = self.env['rm.bulk.order.line'].create({
            'bulk_id': bulk.id, 'selected_person_id': self.first.id,
        })
        bulk.action_prepare_lines()
        bulk.ribbon_rate_mode = 'individual'
        self.assertFalse(row.prepared_rack_ids.price_ready)
        bulk.ribbon_rate_ids.write({'individual_rate': 0.0})
        self.assertTrue(row.prepared_rack_ids.price_ready)
        self.assertEqual(row.prepared_rack_ids.price_unit, 0.0)
        action = bulk.action_create_quotation()
        self.env[action['res_model']].browse(action['res_id']).action_create_ready()
        self.assertEqual(row.sale_line_ids.price_unit, 0.0)

    def test_repeated_ribbons_keep_each_point_and_scale_on_save(self):
        for _index in range(15):
            self._give_award(self.first, self.award)
        bulk = self._bulk()
        row = self.env['rm.bulk.order.line'].create({
            'bulk_id': bulk.id, 'selected_person_id': self.first.id,
        })
        bulk.action_prepare_lines()
        self.assertEqual(row.points_per_rack, 16)
        self.assertEqual(bulk.point_total, 16)
        bulk.default_ribbon_qty = 2
        self.assertEqual(bulk.point_total, 32)
        self.assertEqual(sum(bulk.ribbon_rate_ids.mapped('points')), 32)

    def test_per_type_defaults_and_draft_quantity_edits(self):
        self.first.custom_ledger_ids.write({'add_to_big_medal': True, 'add_to_mini_medal': True})
        bulk = self._bulk()
        bulk.write({'default_ribbon_qty': 2, 'default_tunic_qty': 3, 'default_meskit_qty': 0})
        row = self.env['rm.bulk.order.line'].create({
            'bulk_id': bulk.id, 'selected_person_id': self.first.id,
        })
        self.assertEqual((row.requested_qty, row.tunic_qty, row.meskit_qty), (2, 3, 0))
        bulk.action_prepare_lines()
        bulk.default_ribbon_qty = 4
        self.assertEqual((row.requested_qty, row.tunic_qty, row.meskit_qty), (4, 3, 0))
        self.assertEqual(row.prepared_rack_ids.filtered(lambda rack: rack.rack_type == 'ribbon').product_uom_qty, 4)
        self.assertFalse(row.pending_quantity_types)
        action = bulk.action_create_quotation()
        self.env[action['res_model']].browse(action['res_id']).action_create_ready()
        self.assertEqual(len(bulk.quotation_ids), 2)
        self.assertEqual(bulk.rack_count, 7)

        bulk.default_meskit_qty = 2
        self.assertEqual(row.prepared_rack_ids.product_uom_qty, 2)
        self.assertEqual(bulk.rack_count, 9)
        action = bulk.action_create_quotation()
        self.env[action['res_model']].browse(action['res_id']).action_create_ready()
        self.assertEqual(len(bulk.quotation_ids), 3)
        self.assertEqual(bulk.rack_count, 9)

    def test_import_quantity_defaults_respect_explicit_zero(self):
        bulk = self._bulk()
        bulk.write({'default_ribbon_qty': 2, 'default_tunic_qty': 3, 'default_meskit_qty': 4})
        content = ('Name,BP Number,Ribbon Quantity,Tunic Medal Quantity,Meskit Medal Quantity\n'
                   'Test Personnel,1234567890,0,,7\n')
        wizard = self.env['rm.bulk.order.import'].create({
            'bulk_id': bulk.id, 'filename': 'quantities.csv', 'upload': b64encode(content.encode()),
        })
        wizard.action_read_file()
        wizard.action_import()
        row = bulk.line_ids
        self.assertEqual((row.requested_qty, row.tunic_qty, row.meskit_qty), (0, 3, 7))
        manual = self.env['rm.bulk.order.line'].create({'bulk_id': bulk.id, 'source_name': 'Manual Personnel'})
        bulk.write({'default_ribbon_qty': 5, 'default_tunic_qty': 0, 'default_meskit_qty': 2})
        for personnel in row | manual:
            self.assertEqual((personnel.requested_qty, personnel.tunic_qty, personnel.meskit_qty), (5, 0, 2))

    def test_import_two_thousand_rows_without_preparing(self):
        bulk = self._bulk()
        content = 'Serial,Name,BP Number\n' + ''.join(
            f'{index},Test Person {index},{index:010d}\n' for index in range(1, 2001)
        )
        wizard = self.env['rm.bulk.order.import'].create({
            'bulk_id': bulk.id, 'filename': 'large.csv', 'upload': b64encode(content.encode()),
        })
        wizard.action_read_file()
        self.assertEqual(wizard.row_count, 2000)
        wizard.action_import()
        self.assertEqual(len(bulk.line_ids), 2000)
        self.assertFalse(bulk.sale_order_id)
        self.assertFalse(bulk.line_ids.person_id)

    def test_resumable_preparation_checks_duplicates_across_batches(self):
        bulk = self._bulk()
        rows = self.env['rm.bulk.order.line'].create([
            {'bulk_id': bulk.id, 'serial': str(index), 'source_bp': self.first.id_number}
            for index in range(1, 52)
        ])
        action = bulk.action_prepare_lines()
        self.assertEqual(action['tag'], 'ribbon_medal.bulk_prepare')
        self.assertEqual(bulk.prepare_total, 51)
        self.assertGreater(bulk.prepare_attempted, 0)
        self.assertLess(bulk.prepare_attempted, 51)
        self.assertFalse(rows[0].issue)
        self.assertEqual(rows[0].person_id, self.first)
        self.assertIn('51', rows[1].issue)
        self.assertFalse(rows[-1].issue)
        before = bulk._preparation_progress()
        self.assertEqual(bulk.action_prepare_next_batch(before['cursor'] - 1), before)
        while bulk.prepare_cursor:
            bulk.action_prepare_next_batch(bulk.prepare_cursor)
        self.assertEqual(bulk.prepare_attempted, 51)
        self.assertIn('Duplicate BP number', rows[-1].issue)
        self.assertFalse(bulk.sale_order_id)

    def test_duplicate_reason_and_contact_recheck(self):
        bulk = self._bulk()
        Row = self.env['rm.bulk.order.line']
        first, duplicate = Row.create([
            {'bulk_id': bulk.id, 'serial': '7', 'source_bp': self.first.id_number,
             'source_mobile': 'invalid number'},
            {'bulk_id': bulk.id, 'serial': '80', 'source_bp': self.first.id_number},
        ])
        bulk.action_prepare_lines()
        self.assertIn('Duplicate BP number found in serials 7, 80', duplicate.issue)
        self.assertIn('Serial 7 was selected', duplicate.issue)
        duplicate.excluded = True
        first.match_basis = 'bp'
        first.action_recheck_contact()
        self.assertEqual(first.person_id, self.first)
        self.assertEqual(first.source_mobile, 'invalid number')
        self.assertEqual(self.first.mobile, '01711-234567')
        self.assertFalse(first.issue)

        another = Row.create({'bulk_id': self._bulk().id, 'source_bp': self.first.id_number,
                              'source_mobile': self.second.mobile})
        self.assertEqual(another.bp_match_ids, self.first)
        self.assertEqual(another.mobile_match_ids, self.second)
        another.corrected_mobile = self.first.mobile
        another.action_recheck_contact()
        self.assertEqual(another.person_id, self.first)
        self.assertEqual(another.source_mobile, self.second.mobile)

    def test_grouped_report_uses_shared_assembly_and_actual_manufacturing(self):
        products = self.env['product.product'].create([
            {'name': name, 'type': 'consu', 'is_storable': True}
            for name in ('QA Raw Ribbon', 'QA Pin', 'QA Row', 'QA Rack 1', 'QA Rack 4')])
        raw, pin, row, rack_1, rack_4 = products
        Bom = self.env['mrp.bom']
        for product, components in ((row, [(raw, 3)]), (rack_1, [(row, 1), (pin, 1)]), (rack_4, [(row, 1), (pin, 1)])):
            bom = Bom.create({
                'product_tmpl_id': product.product_tmpl_id.id, 'product_id': product.id, 'product_qty': 1,
                'bom_line_ids': [Command.create({
                    'product_id': part.id, 'product_qty': qty, 'product_uom_id': part.uom_id.id,
                }) for part, qty in components],
            })
            if product != row:
                self.env['rm.rack.product'].create({
                    'name': product.name, 'identity_key': 'bulk-qa-%s' % product.id,
                    'product_id': product.id, 'bom_id': bom.id})
        order = self.env['sale.order'].create({'partner_id': self.buyer.id})
        lines = self.env['sale.order.line'].create([
            {'order_id': order.id, 'product_id': product.id, 'person_id': person.id,
             'rack_type': 'ribbon', 'product_uom_qty': qty, 'rm_supply_mode': 'mixed'}
            for product, person, qty in ((rack_1, self.first, 10), (rack_4, self.second, 5))
        ])
        order.action_confirm()
        plan = order._rm_production_page(lines)
        self.assertEqual(plan['assemblies'][0]['make'], 15)
        self.assertEqual([rack['serial'] for rack in plan['finished']], [1, 2])
        location = order.warehouse_id.lot_stock_id
        self.env['stock.quant']._update_available_quantity(rack_1, location, 2)
        self.env['stock.quant']._update_available_quantity(row, location, 3)
        lines.action_rm_start()
        plan = order._rm_production_page(lines)
        self.assertEqual(len(plan['assemblies']), 1)
        group = plan['assemblies'][0]
        self.assertEqual((group['required'], group['stock'], group['make']), (13, 3, 10))
        materials = {item['product_id']: item for _category, rows in plan['materials'] for item in rows}
        self.assertEqual(materials[raw.id]['required'], 30)
        self.assertEqual(materials[pin.id]['required'], 13)
        report, kind = self.env['ir.actions.report']._render_qweb_html(
            'ribbon_medal.report_rm_production_list', [order.id])
        self.assertEqual(kind, 'html')
        document = html.fromstring(report)
        self.assertIn('QA Row', document.text_content())
        recipients = document.xpath('//table[thead/tr/th[normalize-space()="Rack Serial"]]/tbody/tr')
        self.assertEqual([tr.xpath('normalize-space(td[1])') for tr in recipients], ['1', '2'])

    def test_bulk_summary_reports_before_quotation(self):
        bulk = self._bulk()
        self.env['rm.bulk.order.line'].create({
            'bulk_id': bulk.id, 'selected_person_id': self.first.id, 'requested_qty': 2})
        bulk.action_prepare_lines()
        self.assertFalse(bulk.quotation_ids)
        sections = bulk._rm_summary_report_data()
        self.assertEqual(sections[0]['quantity'], 2)
        self.assertEqual(sum(s['points'] for s in sections), bulk.point_total)
        for xmlid in ('ribbon_medal.report_bulk_points', 'ribbon_medal.report_bulk_rates'):
            content, _ = self.env['ir.actions.report']._render_qweb_html(xmlid, bulk.ids)
            self.assertIn(b'Bulk QA', content)

    def test_bulk_reports_require_prepared_lines(self):
        with self.assertRaises(UserError):
            self._bulk()._rm_summary_report_data()

    def test_live_ledger_source_ids_and_batched_counts(self):
        personal = self.env['rm.personal.acquisition'].create({
            'person_id': self.first.id, 'prb_id': self.env.ref('ribbon_medal.ribbon_medal_prb_bpm').id})
        self.env.flush_all()
        Ledger = self.env['rm.acquisition']
        before = Ledger.search([('person_id', '=', self.first.id)])
        self.assertIn(personal.id, before.ids)
        self.env['rm.personal.acquisition'].create({
            'person_id': self.second.id, 'prb_id': self.env.ref('ribbon_medal.ribbon_medal_prb_bpm').id})
        self.env.flush_all()
        Ledger.invalidate_model()
        after = Ledger.search([('person_id', '=', self.first.id)])
        self.assertEqual(before.ids, after.ids)
        people = self.first | self.second
        people._compute_award_count()
        people._compute_rack_ledger_ids()
        for person in people:
            rows = Ledger.search([('person_id', '=', person.id)])
            self.assertEqual(person.award_count, len(rows))
            self.assertEqual(set(person.rack_ledger_ids.ids), set(rows.ids))
