"""Exercise the shipped methods on synthetic records, without loading Odoo."""
import ast
from collections import Counter, defaultdict
from copy import deepcopy
import hashlib
import json
from pathlib import Path
import re
from types import SimpleNamespace as NS
import unicodedata
import unittest

ROOT = Path(__file__).resolve().parents[1]


def method(path, name, root=ROOT):
    parsed = ast.parse((root / path).read_text(encoding='utf8'))
    fn = next(n for n in ast.walk(parsed) if isinstance(n, ast.FunctionDef) and n.name == name)
    fn.decorator_list = []
    scope = dict(globals(), UserError=ValueError, ValidationError=ValueError, _=lambda s, **kw: s % kw if kw else s)
    exec(ast.unparse(fn), scope)
    return scope[name]


FLOW = 'models/sale_order_line_workflow.py'
install_fastener = method('tools/fastening.py', 'install_fastener')
_identifier = method('tools/bulk_order.py', '_identifier')
_mobile_key = method('tools/bulk_order.py', '_mobile_key')


class Records(list):
    def filtered(self, predicate):
        if isinstance(predicate, str):
            return Records(r for r in self if getattr(r, predicate))
        return Records(r for r in self if predicate(r))

    def mapped(self, name):
        return NS(ids=[4])


class Options:
    display_name = ''

    def __or__(self, other):
        return []


class Fixture(dict):
    def __init__(self):
        super().__init__()
        self.calls = Counter()
        self.cr = NS(execute=lambda *args: None)
        self.rack = NS(bom_id=True, rack_line_ids=[1, 2, 3, 4], _get_own_rows=lambda: [])
        def fitted(company, tree, kind, caption, preview, extra=False):
            key = hashlib.sha256(json.dumps([company.id, tree], sort_keys=True).encode()).hexdigest()
            return NS(id=int(key[:8], 16), display_name='Configured')
        self.rack._rm_fitted_variant = fitted
        self['rm.rack.product'] = NS(search=self.search)
        self['rm.fastening.rule'] = NS(_resolve=self.fastening)
        standard = NS(scope='per_rack', category_id=NS(code='FASTENER'))
        self['rm.set.template'] = NS(search=lambda *a, **kw: NS(component_rule_ids=Records([standard])))
        self['product.template'] = NS(search=lambda domain, limit: NS(
            product_variant_id=NS(id=int(domain[0][-1][:8], 16)), display_name='Configured'))

    def search(self, *args, **kw):
        self.calls['rack'] += 1
        return self.rack

    def fastening(self, line, rows):
        self.calls['rule'] += 1
        kind = line.rm_fastening_type
        return kind, dict(product=4 if kind == 'pin' else 5, qty=line.length, uom=1, children=[])


class Line:
    rack_type = 'ribbon'
    product_id = NS(id=17, rm_fitted_base_id=False)
    company_id = NS(id=1)
    rm_backing_id = rm_pin_id = Options()
    rm_snapshot = False

    def __init__(self, env, i):
        self.env = env
        self.person_id = NS(id=i, rank_id=NS(name='A'), id_number=str(i), display_name='Person %d' % i)
        self.name = 'Rack %d' % i
        self.price_unit = i % 5 * 25
        self.product_uom_qty = 1 + i % 3
        self.rm_instructions = 'Pack %d' % i
        self.rm_fastening_type = 'pin' if i % 2 else 'velcro'
        self.rm_fastening_override = not i % 6
        self.length = i if self.rm_fastening_override else 1

    def ensure_one(self):
        pass

    def _rm_bom_tree(self, product, preview=False):
        self.env.calls['tree'] += 1
        return dict(product=product.id, name='Rack', children=[dict(product=4, qty=1, uom=1, children=[])])

    def _rm_add_missing_attachments(self, root, rack, person, repair_variant=True):
        if person.id % 7 == 0:
            root['children'].append(dict(product=700, qty=person.id, uom=1, children=[]))

    def _rm_report_rack_details(self):
        self.env.calls['details'] += 1
        return [('Rack line 1', ['A', 'B'])]

    def _rm_deposit_quantities(self):
        return {9: self.person_id.id % 2}

    def _rm_freeze_design(self, **kwargs):
        self.rm_snapshot = self._rm_design(**kwargs)


def prepare(root, count):
    # Run the actual pre-confirmation loop. The parent's ORM call needs a live server.
    parsed = ast.parse((root / 'models/sale_order.py').read_text())
    loop = next(n for n in ast.walk(parsed) if isinstance(n, ast.FunctionDef) and n.name == 'action_confirm')
    loop.body = loop.body[:1]
    env = Fixture()
    cls = type('TestLine', (Line,), {'_rm_design': method(FLOW, '_rm_design', root)})
    rows = Records(cls(env, i + 1) for i in range(count))
    scope = {'Counter': Counter}
    exec(ast.unparse(loop), scope)
    scope['action_confirm']([NS(order_line=rows)])
    return [line.rm_snapshot for line in rows], env.calls


class PerformanceChecks(unittest.TestCase):
    def test_confirmation_preserves_snapshots(self):
        snapshots, calls = prepare(ROOT, 100)
        self.assertEqual(calls['tree'], 1)
        self.assertEqual(calls['details'], 1)
        for i, design in enumerate(snapshots, 1):
            line = Line(Fixture(), i)
            self.assertEqual(design, method_design(line))
        snapshots[0]['rack_details'][0][1].clear()
        snapshots[0]['tree']['children'].clear()
        self.assertTrue(snapshots[2]['rack_details'][0][1])
        self.assertTrue(snapshots[2]['tree']['children'])

    def test_resume_and_serial_messages(self):
        duplicate = method('models/rm_bulk_order.py', '_duplicate_messages')
        pack = method('tools/bulk_order.py', '_pack_duplicate_messages')
        unpack = method('tools/bulk_order.py', '_batch_messages')
        rows = [NS(id=i, serial=str(i), sale_line_ids=False, match_basis='both',
                   selected_person_id=NS(id=False), _match_inputs=lambda: ('12345', ''))
                for i in range(1, 2001)]
        messages = duplicate(None, rows)
        old = {'messages': {str(i): text for i, text in messages.items() if text}}
        new = json.loads(json.dumps(pack(messages)))
        self.assertLess(len(json.dumps(new)), len(json.dumps(old)) / 100)
        for start in range(1, 2001, 50):
            ids = range(start, start + 50)
            self.assertEqual(unpack(old, ids), unpack(new, ids))
        self.assertFalse(messages[1])
        self.assertIn('Serial 1 was selected.', messages[2000][0])

    def test_ledger_selection_and_invalidation(self):
        cls = type('Person', (), {fn: method('models/res_partner.py', fn) for fn in
                                  ('_rm_layout_entries', '_rm_eligibility_key')})
        p = cls()
        p.ensure_one = lambda: None
        p.id, p.is_person, p.force_id = 9, True, NS(id=1)
        p.env = NS(company=NS(id=1))
        p.service_confirmation_date, p.retirement_date = '2011-08-10', False
        class Entry(NS):
            def __getitem__(self, key):
                return getattr(self, key)
        entries = Records(Entry(sequence=i, source='personal', year=2020, is_ribbon=True, is_medal=True,
                             add_to_ribbon=i == 1, add_to_big_medal=i == 2, add_to_mini_medal=i == 3)
                          for i in (1, 2, 3))
        cache = {'ledger': {p._rm_eligibility_key(): entries}}
        for i, kind in enumerate(('ribbon', 'tunic_medal', 'meskit_medal')):
            self.assertEqual(p._rm_layout_entries(cache, kind), [entries[i]])
        entries.append(entries[0])
        self.assertIsNone(p._rm_layout_entries(cache, 'ribbon'))
        p.retirement_date = '2025-01-01'
        self.assertIsNone(p._rm_layout_entries(cache, 'tunic_medal'))

    def test_delivery_reuse_and_legacy_fallback(self):
        start = method(FLOW, '_rm_start_allocation')
        product = NS(id=3, is_storable=True)
        line = NS(ensure_one=lambda: None, rack_unit_id=False, tunic_medal_rack_unit_id=False,
                  meskit_medal_rack_unit_id=False, rack_type='ribbon', order_id=NS(state='sale'),
                  rm_cancelled=False, rm_started=False, rm_supply_mode='mixed', product_uom_qty=2,
                  _rm_require_role=lambda role: None, _rm_freeze_design=lambda: None,
                  _rm_deposit_quantities=lambda: {}, _rm_tree_for_quantity=lambda: {'product': 3},
                  env={'product.product': NS(browse=lambda i: product)}, _rm_write_control=lambda vals: None)
        events = []
        moves = Records([NS(state='confirmed', sale_line_id=line, rm_order_line_id=line, product_id=product,
                            picking_id=NS(picking_type_code='outgoing'))])
        moves._action_assign = lambda: events.append('assign')
        moves.mapped = lambda key: [1]
        line._rm_ensure_delivery = lambda: events.append('lookup') or moves
        line._rm_upgrade_unstarted_recipe = lambda: events.append('legacy')
        line.rm_snapshot = {'attachments_in_recipe': True}
        self.assertEqual(start(line, moves)[1], 1)
        self.assertEqual(events, ['assign'])
        events.clear()
        line.rm_snapshot = {'base_product': 3}
        start(line, moves)
        self.assertEqual(events, ['legacy', 'lookup', 'assign'])

    def test_deposit_limit(self):
        check = method('wizard/rm_sale_line_person_wizard.py', '_check_quantity')
        calls = []
        person = NS(id=17, _rm_medal_award_quantities=lambda size: calls.append(size) or {1: 2, 2: 1})
        wizard = NS(id=5, person_id=person, rack_type='tunic_medal', rack_quantity=2)
        rows = [NS(wizard_id=wizard, award_id=NS(id=i), quantity=v) for i, v in [(1, 4), (2, 2)]]
        check(rows)
        self.assertEqual(calls, ['l'])
        rows[1].quantity = 3
        with self.assertRaises(ValueError):
            check(rows)


method_design = method(FLOW, '_rm_design')


class PrintAndPriceChecks(unittest.TestCase):
    def test_snapshot_and_line_overrides(self):
        fn = method(FLOW, '_rm_print_rows')
        calls = Counter()
        rows = []
        for i in range(8):
            line = Line(Fixture(), i + 1)
            if i in (2, 4):
                line.rm_snapshot = {'rack_details': ['frozen %s' % i]}
            def details(row=line):
                calls['details'] += 1
                return row.rm_snapshot['rack_details'] if row.rm_snapshot else ['live']
            def option(which, row=line):
                calls[which] += 1
                if which == 'backing':
                    return row.name
                return str(row.length) if row.rm_fastening_override else row.rm_fastening_type
            line._rm_option_label = option
            line._rm_print_rack_details = details
            line._rm_deposited_awards_display = lambda i=i: str(i)
            rows.append(line)
        expected = ([line._rm_print_rack_details() for line in rows],
                    [(line._rm_option_label('backing'), line._rm_option_label('pin'),
                      line._rm_deposited_awards_display()) for line in rows])
        calls.clear()
        self.assertEqual(fn(rows), expected)
        self.assertEqual(calls['details'], 3)
        self.assertEqual(calls['pin'], 5)

    def test_price_groups_preserve_unpriced_and_zero(self):
        apply = method('models/rm_bulk_order.py', '_apply_point_rates')
        apply.__globals__.update(_eligible_index=lambda env, awards, strict: awards,
                                 _rack_attachments=lambda *args: {})
        writes = []

        class Racks(Records):
            _name = 'rm.bulk.order.rack'
            def _bulk_award_index(self):
                return {}

            def browse(self, ids):
                return NS(_store=lambda vals: writes.append((ids, vals)))

        class Bulk:
            env = {}
            rate_ids = []
            def ensure_one(self):
                pass

            def _sync_award_rates(self, awards, attachments):
                pass

            def __getitem__(self, key):
                return 'individual'

        rows = Racks(NS(id=i, _name=Racks._name, rm_bulk_attachment_plan=True,
                        rack_type='ribbon', _bulk_design_key=lambda: ('ribbon', 1),
                        price_ready=True, price_unit=10, _bulk_point_price=lambda *args, v=v: v)
                     for i, v in enumerate([0, 0, None, 50, 50, 10]))
        apply(Bulk(), lines=rows)
        self.assertEqual(len(writes), 3)
        self.assertEqual({i: (v['price_unit'], v['price_ready']) for ids, v in writes for i in ids},
                         {0: (0, True), 1: (0, True), 2: (0, False), 3: (50, True), 4: (50, True)})
