"""Opt-in database benchmark. Run only in a disposable Odoo test database."""
from base64 import b64encode
import logging
from time import perf_counter
from uuid import uuid4

from odoo.tests import TransactionCase, tagged


@tagged('-standard', '-at_install', 'post_install', 'rm_benchmark')
class TestRosterScale(TransactionCase):
    def test_roster(self):
        env = self.env
        prefix = 'BM' + uuid4().hex[:10].upper()
        rank = env.ref('ribbon_medal.Police_ranks_PC')
        award = env.ref('ribbon_medal.ribbon_medal_prb_jesthata_1')
        partners = env['res.partner'].with_context(tracking_disable=True, mail_create_nosubscribe=True)
        buyer = partners.create({'name':prefix, 'is_company':True})
        selected = []
        csv = ['No.,Name (English transliteration),BP Number,Rack Quantity']
        for start in range(0, 20000, 500):
            group = partners.create([
                {'name':f'QA Person {i}', 'is_person':True, 'rank_id':rank.id, 'id_number':prefix+str(i)}
                for i in range(start,start+500)])
            for person in group[::10]:
                selected.append(person.id)
                csv.append(f'{len(selected)},{person.name},{person.id_number},1')
        env['rm.acquisition.custom'].create([
            {'person_id':pid, 'award_id':award.id, 'source':'personal', 'add_to_ribbon':True}
            for pid in selected])
        batch = env['rm.bulk.order'].create({'name':prefix,'partner_id':buyer.id})
        env.flush_all()
        env.invalidate_all()
        start = perf_counter()
        wizard = env['rm.bulk.order.import'].create({
            'bulk_id':batch.id, 'filename':'benchmark.csv',
            'upload':b64encode(('\n'.join(csv)+'\n').encode())})
        wizard.action_read_file()
        wizard.action_import()
        env.flush_all()
        imported = perf_counter()
        self.assertEqual(len(batch.line_ids),2000)
        batch.action_prepare_lines()
        loops = 1
        while batch.prepare_cursor:
            cursor = batch.prepare_cursor
            batch.action_prepare_next_batch(cursor)
            self.assertNotEqual(batch.prepare_cursor,cursor)
            loops += 1
            self.assertLessEqual(loops,2001)
        env.flush_all()
        elapsed = perf_counter()-imported
        self.assertEqual(set(batch.line_ids.person_id.ids),set(selected))
        self.assertFalse(batch.sale_order_id)
        self.assertEqual(set(batch.line_ids.mapped('status')),{'ready'})
        logging.getLogger(__name__).info(
            '2,000 imported / 20,000 seeded contacts. Import %.2fs, preparation %.2fs in %d calls',
            imported-start,elapsed,loops)
