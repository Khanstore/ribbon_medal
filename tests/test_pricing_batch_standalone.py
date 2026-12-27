"""Synthetic recordsets for the shipped bulk order methods, without Odoo."""
from collections import Counter, defaultdict
from contextlib import nullcontext
from math import isfinite
import unittest

from test_tuning_standalone import ROOT, NS, method

MODEL = 'models/rm_bulk_order.py'
TOOLS = 'tools/bulk_order.py'


class Rows(list):
    _name = 'rm.bulk.order.rack'
    person_id = NS(with_company=lambda company: NS(
        flush_recordset=lambda fields: None, _rm_acquisitions_by_person=lambda: {}))

    def filtered(self, fn):
        return Rows(r for r in self if fn(r))

    @property
    def id(self):
        return self[0].id

    def browse(self, ids):
        return NS(_store=lambda vals: self.write(ids, vals),
                  _processing_write=lambda vals: self.write(ids, vals))

    def write(self, ids, vals):
        self.calls[next(iter(vals))] += 1
        for i in ids:
            vars(self[i]).update(vals)

    def _bulk_award_index(self):
        return {('ribbon', 4): [2, 2]}


class Item(NS):
    def __getitem__(self, key):
        return getattr(self, key)


def simulate(root, mode, count=2000, strict=True, missing=False):
    calls = Counter()
    rows = Rows()
    rows.calls = calls
    product = NS(browse=lambda i: products[i])
    products = {i: type('Product', (), {'id': i})() for i in (7, 8)}
    bulk = Item(ensure_one=lambda: None, company_id=1, env={'product.template': product},
                ribbon_rate_mode=mode, ribbon_average_rate=12, ribbon_attachment_average_rate=2,
                rate_ids=[])
    bulk._sync_award_rates = lambda awards, totals: setattr(
        bulk, 'totals', {p.id: n for p, n in totals['ribbon'].items()})
    for source, i, value in [('award', 2, 10), ('attachment', 7, 0), ('attachment', 8, 5)]:
        if missing and i == 8:
            continue
        bulk.rate_ids.append(NS(_rate_key=lambda s=source, n=i: ('ribbon', s, n),
                                individual_rate_set=True, individual_rate=value))

    def plan(row, ids, ledger=None):
        return [[2, row.device, 2]]

    def store(ids):
        return NS(_store=lambda vals: rows.write(ids, vals))

    attach = method(TOOLS, '_rack_attachments', root)
    attach.__globals__['_rack_attachment_plan'] = plan
    price = method(TOOLS, '_rack_point_price', root)
    price.__globals__.update(_manual_rate=method(TOOLS, '_manual_rate', root), _rack_attachments=attach)

    def calculate(row, ids, rates, strict):
        calls['calculate'] += 1
        return price(row, ids, rates, strict, {})

    apply = method(MODEL, '_apply_point_rates', root)
    apply.__globals__.update(_eligible_index=lambda env, index, strict: index,
                             _rack_attachment_plan=plan, _rack_attachments=attach)
    if '_store_missing_plans' in apply.__code__.co_names:
        prepare = method(MODEL, '_store_missing_plans', root)
        prepare.__globals__['_rack_attachment_plan'] = plan
        bulk._store_missing_plans = lambda records, awards: prepare(bulk, records, awards)
    for i in range(count):
        row = Item(id=i, _name=rows._name, env=bulk.env, rm_bulk_line_id=NS(bulk_id=bulk),
                   rack_type='ribbon', device=7+i%2, _bulk_design_key=lambda: ('ribbon', 4),
                   product_uom_qty=1+i//2%2, price_ready=False, price_unit=-1,
                   auto_price_unit=i%11, rm_bulk_attachment_plan=False, _store=store([i])._store)
        row._bulk_point_price = lambda *args, r=row: calculate(r, *args)
        rows.append(row)
    # Filtered recordsets must write through to the original collection.
    rows.filtered = lambda fn: rows
    apply(bulk, strict=strict, lines=rows)
    return ([(r.price_unit, r.price_ready, r.rm_bulk_attachment_plan) for r in rows], bulk.totals), calls


class PricingBatch(unittest.TestCase):
    def test_modes(self):
        for mode in ('individual', 'average', 'auto'):
            (result, totals), calls = simulate(ROOT, mode, 20)
            self.assertEqual(totals, {7: 30, 8: 30})
            self.assertEqual(calls['rm_bulk_attachment_plan'], 2)
            self.assertEqual(calls['calculate'], 0 if mode == 'auto' else 4)
            for i, (price, ready, plan) in enumerate(result):
                self.assertTrue(ready)
                self.assertEqual(plan['items'], [[2, 7+i%2, 2]])
                self.assertEqual(price, {'individual': 20+10*(i%2), 'average': 28, 'auto': i%11}[mode])

    def test_unpriced_stays_unpriced(self):
        (result, _), calls = simulate(ROOT, 'individual', 20, strict=False, missing=True)
        self.assertEqual(calls['calculate'], 4)
        self.assertEqual([r[:2] for r in result], [(20, True), (0, False)]*10)

    def test_header_exceptions_and_rollback(self):
        update = method(MODEL, '_update_staged_quantities')
        update.__globals__.update(QUANTITY_FIELDS={'ribbon': 'qty'}, isfinite=isfinite,
                                  IntegrityError=RuntimeError)
        racks = Rows(Item(id=i, rack_type='ribbon') for i in range(12))
        rows = Rows(Item(id=i, pending_quantity_types=['ribbon'], sale_line_ids=[], person_id=1,
                         issue=False, rack_issues={}, quantity_issue=False, excluded=False,
                         prepared_rack_ids=Rows([r]), qty=2) for i, r in enumerate(racks))
        rows.calls = racks.calls = Counter()
        rows[2].qty = 0
        rows[3].qty = 1.5
        rows[4].sale_line_ids = [1]
        rows[5].rack_issues = {'ribbon': 'review'}
        rows[6].pending_quantity_types.append('tunic_medal')
        rows[7].excluded = True
        rows[8].prepared_rack_ids = Rows()
        rows[9].issue = 'review'
        rows[10].qty = float('nan')
        duplicates = defaultdict(list, {11: ['duplicate']})
        env = type('Env', (dict,), {'cr': NS(savepoint=nullcontext)})()
        env[racks._name] = NS(browse=lambda ids: NS(_store=lambda vals: (_ for _ in ()).throw(ValueError())))
        bulk = NS(env=env, sale_order_id=False)
        self.assertEqual(update(bulk, rows, duplicates), set())
        env[racks._name] = racks
        bulk.sale_order_id = 1
        self.assertEqual(update(bulk, rows, duplicates), set())
        bulk.sale_order_id = False
        self.assertEqual(update(bulk, rows, duplicates), {0, 1})
        self.assertEqual(rows.calls, {'product_uom_qty': 1, 'pending_quantity_types': 1})
        self.assertTrue(all(r.pending_quantity_types for r in rows[2:]))
