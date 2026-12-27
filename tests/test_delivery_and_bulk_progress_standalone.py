"""Isolated logic checks. Full stock transitions require the Odoo suite."""
import ast
import unittest
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import MagicMock
from xml.etree import ElementTree as ET

ROOT = Path(__file__).resolve().parents[1]


class Shortage(Exception):
    pass


def method(file, name):
    tree = ast.parse((ROOT / 'models' / file).read_text(encoding='utf8'))
    fn, = [n for n in ast.walk(tree) if isinstance(n, ast.FunctionDef) and n.name == name]
    fn.decorator_list = []
    env = dict(RackMaterialShortage=Shortage, UserError=ValueError,
               RACK_TYPES=[('ribbon', 'Ribbons')], _=lambda msg: msg)
    exec(compile(ast.Module(body=[fn], type_ignores=[]), file, 'exec'), env)
    return env[name]


class Release82(unittest.TestCase):
    def setUp(self):
        self.w = MagicMock()
        self.p = self.w.picking_id
        self.order = self.p._rm_control_lines.return_value.order_id
        self.order.__len__.return_value = 1
        self.order.state = 'sale'
        self.order._rm_dispatches.return_value = [self.p]
        self.p.move_ids.filtered.return_value = []
        self.review = self.w.env['rm.control.shortage']
        self.complete = method('../wizard/rm_dispatch_confirm.py', '_complete')

    def test_shortage_rolls_back_before_prompt(self):
        self.order._rm_complete_checked.side_effect = Shortage()
        self.assertIs(self.complete(self.w, True), self.review._open.return_value)
        self.review._open.assert_called_once_with(self.order, self.w.production_ids, 'both', picking=self.p)
        self.assertIs(self.w.env.cr.savepoint.return_value.__exit__.call_args.args[0], Shortage)
        self.p._rm_handover_prompt.assert_not_called()

    def test_force_prompts_handover(self):
        self.assertIs(self.complete(self.w, True, self.review, True), self.p._rm_handover_prompt.return_value)
        self.review._check_selection.assert_called_once_with(self.order, self.w.production_ids, 'both', picking=self.p)
        self.order._rm_complete_checked.assert_called_once_with(self.w.production_ids, self.review.approval)
        self.p.button_validate.assert_not_called()

    def test_unrelated_error_not_suppressed(self):
        self.order._rm_complete_checked.side_effect = ValueError('denied')
        with self.assertRaisesRegex(ValueError, 'denied'):
            self.complete(self.w, True)
        self.review._open.assert_not_called()

    def test_changed_delivery_rejected(self):
        self.order._rm_dispatches.return_value = []
        with self.assertRaises(ValueError):
            self.complete(self.w, True)
        self.order._rm_complete_checked.assert_not_called()

    def test_review_reasons(self):
        row = SimpleNamespace(issue='BP', quantity_issue='Quantity', excluded=False,
                              rack_issues={'ribbon': 'No awards'})
        method('rm_bulk_order_line.py', '_compute_review_summary')([row])
        self.assertEqual(row.review_summary.splitlines(), ['BP', 'Quantity', 'Ribbons — No awards'])

    def test_print_scope_and_repeat(self):
        xml = ET.parse(ROOT / 'report/rack_order_templates.xml')
        calls = xml.findall(".//t[@t-call='ribbon_medal.rm_scan_block']")
        for call in calls:
            self.assertEqual(call.find("t[@t-set='order']").get('t-value'), 'o')
        code = xml.find(".//span[@class='rm-medals']").get('t-out')
        names = ['Darfur', 'Darfur', 'Darfur', 'BPM']
        line = SimpleNamespace(ensure_one=lambda: None, rack_type='tunic_medal',
                               _rm_report_rack_details=lambda: [(1, names)])
        component, = method('sale_order_line_workflow.py', '_rm_print_rack_details')(line)
        self.assertEqual(eval(code, {'__builtins__': {}, 'component': component}),
                         'BPM · Darfur · Darfur · Darfur')
        self.assertEqual(names[0], 'Darfur')

    def test_data(self):
        node = ET.parse(ROOT / 'data/rm_ranks_data.xml').find(".//record[@id='Police_ranks_PC']")
        self.assertEqual(node.find("field[@name='name']").text, 'Constable')
        rows = (ROOT / 'data/rm.prb.csv').read_text(encoding='utf8').splitlines()
        self.assertIn('ribbon_medal_prb_nirapotta,4000,0,ribbon_medal.force_police,rule_category_missions,Nirapotta,ribbon_medal_decoration_nirapotta,ribbon_medal_decoration_nirapotta,Nirapotta,1,1,', rows)

    def test_window_progress_and_work(self):
        window = method('../tools/bulk_order.py', '_preparation_window')
        calls = 0
        def pending():
            nonlocal calls
            calls += 1
            return True
        rows = [SimpleNamespace(id=i, pending_quantity_types=[], _has_unprepared_requests=pending)
                for i in range(1, 2001)]
        included = SimpleNamespace(sorted=lambda field: rows)
        processed = []
        cursor = 0
        while True:
            ids = window(included, cursor, 50)
            processed.extend(ids[:50])
            if len(ids) <= 50:
                break
            cursor = processed[-1]
        self.assertEqual(processed, list(range(1, 2001)))
        self.assertEqual(calls, 3988)

    def test_window_sparse_and_interrupted(self):
        window = method('../tools/bulk_order.py', '_preparation_window')
        rows = [SimpleNamespace(id=i, pending_quantity_types=i == 4, _has_unprepared_requests=lambda i=i: i % 3 == 0)
                for i in range(1, 16)]
        included = SimpleNamespace(sorted=lambda field: rows)
        self.assertEqual(window(included, 0, 3), [3, 4, 6, 9, 12, 15])
        self.assertEqual(window(included, 3, 3), [4, 6, 9, 12])
        self.assertEqual(window(included, 12, 3), [15])


class Report83(unittest.TestCase):
    def test_both_scan_blocks_have_correct_order_and_copy(self):
        xml = ET.parse(ROOT / 'report/rack_order_templates.xml')
        calls = xml.findall(".//t[@t-call='ribbon_medal.rm_scan_block']")
        self.assertEqual(len(calls), 2)
        for call, flag in zip(calls, ['True', 'False']):
            self.assertEqual(call.find("t[@t-set='production_header']").get('t-value'), 'True')
            title = call.find("t[@t-call='ribbon_medal.rm_rack_copy_heading']")
            self.assertEqual(title.find("t[@t-set='customer_copy']").get('t-value'), flag)
        control = ET.parse(ROOT / 'report/rm_labels_templates.xml')
        cells = control.findall(".//template[@id='rm_scan_block']/table/tbody/tr/td")
        self.assertEqual(len(cells), 3)
        self.assertIn('QR', cells[0].find('div').get('t-options'))
        self.assertEqual(cells[1].find('t').get('t-out'), '0')
        self.assertIn('Code128', cells[2].find('div/div').get('t-options'))

    def test_award_edges_keep_only_outer_borders(self):
        xml = ET.parse(ROOT / 'report/rack_order_templates.xml')
        label, awards = xml.findall(".//tr[@t-as='component']/td")
        self.assertEqual(label.get('class'), 'rm-row-label')
        for first, last in [(True, True), (True, False), (False, False), (False, True)]:
            css = eval(awards.get('t-att-class'), {'__builtins__': {},
                       'component_first':first, 'component_last':last})
            self.assertEqual('rm-no-top' in css, not first)
            self.assertEqual('rm-no-bottom' in css, not last)

    def test_size_order_and_snapshots(self):
        fn = method('sale_order_line_workflow.py', '_rm_print_rack_details')
        stored = [['Part 2', ['A', 'B', 'B']]]
        for kind in ('tunic_medal', 'meskit_medal', 'ribbon'):
            line = SimpleNamespace(ensure_one=lambda: None, rack_type=kind,
                                   _rm_report_rack_details=lambda: stored)
            self.assertEqual(fn(line)[0][1], ['A','B','B'] if kind == 'ribbon' else ['B','B','A'])
            self.assertEqual(stored[0][1], ['A','B','B'])
        self.assertIn('line._rm_print_rack_details()', (ROOT/'report/sale_order_production.py').read_text(encoding='utf8'))

    def test_order_size(self):
        split = method('sale_order_line_workflow.py', '_rm_rack_report_split_copies')
        order = SimpleNamespace(name='S06395', partner_id=SimpleNamespace(name='Highway Police Head Quarters'))
        line = SimpleNamespace(name='Ribbon Rack\n(For: Test)', order_id=order,
                               rack_type='ribbon', rm_instructions='')
        components = [[('Rack 5', ['Election2024', 'Election2018']), ('Rack 6', ['A', 'B'])]]
        extras = [('', 'Safety Pin × 1', 'None')]
        self.assertFalse(split([line], components, extras))
        self.assertTrue(split([line]*4, components*4, extras*4))
        self.assertTrue(split([line], components, [('', '', 'Medal × 1, '*60)]))
        line.rm_instructions = 'one\n'*14
        self.assertTrue(split([line], components, extras))

    def test_currency_code(self):
        xml = ET.parse(ROOT / 'report/rack_order_templates.xml')
        self.assertEqual(len(xml.findall(".//span[@t-out='o.currency_id.name']")), 5)
        for node in xml.findall('.//*[@t-options]'):
            self.assertNotIn('monetary', node.get('t-options'))
