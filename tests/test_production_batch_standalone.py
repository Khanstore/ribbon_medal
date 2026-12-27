"""Exercise production and availability logic with deterministic in-memory records."""
from collections import Counter
from pathlib import Path
import sys
import unittest

from markupsafe import Markup
from test_tuning_standalone import FLOW, NS, ROOT, Records, method


def production(root, count=2000):
    start = method('models/sale_order_workflow.py', '_rm_start_bulk_production', root)
    calls = Counter()
    assigned, made, allocations = {}, [], []

    class Moves:
        def __init__(self, ids=()):
            self.ids = list(ids)

        def browse(self, ids):
            return Moves(ids)

        def __or__(self, other):
            calls['unions'] += 1
            return Moves(dict.fromkeys(self.ids + other.ids))

    def write(ids, vals):
        calls['quantity_writes'] += 1
        assigned.update(dict.fromkeys(ids, vals['rm_batch_make_qty']))

    def make(tree, qty, destinations, force, batch_lines=None):
        made.append((tree, qty, destinations.ids, force, batch_lines.ids if batch_lines else []))

    def allocate(i, delivery_moves):
        allocations.append(i)
        return {'product': 1}, 0 if i == 3 else 1 + i % 2, delivery_moves

    class Lines(Records):
        def __and__(self, other):
            return self

        def sorted(self, fn):
            return sorted(self, key=fn)

        def browse(self, ids):
            return NS(ids=ids, _rm_write_control=lambda vals: write(ids, vals))

    lines = Lines()
    lines._rm_require_role = lambda role: None
    lines._rm_lock = lambda: None
    delivery = {i: Moves([2*i, 2*i+1]) for i in range(count)}
    lines._rm_ensure_delivery = lambda: NS(grouped=lambda fn: delivery)
    for i in reversed(range(count)):
        lines.append(NS(id=i, rack_type='ribbon', rm_instructions='', rm_snapshot={'tree': {'product': 1}},
                        rm_supply_mode='stock' if i == 3 else 'mixed',
                        _rm_start_allocation=lambda delivery_moves, i=i: allocate(i, delivery_moves),
                        _rm_deposit_quantities=lambda i=i: {6: 1} if i == 2 else {},
                        _rm_manufacture_tree=make,
                        _rm_write_control=lambda vals, i=i: write([i], vals)))
    order = NS(ensure_one=lambda: None, check_access=lambda role: None, state='sale',
               _rm_bulk_start_lines=lambda: lines, env={'stock.move': Moves()},
               message_post=lambda **kw: None, name='Test', order_line=NS(rm_production_ids=True),
               action_view_manufacturing_orders=lambda: {})
    start(order)
    return (allocations, assigned, made), calls


def panels(root, count=2000):
    compute = method(FLOW, '_compute_rm_stock_details', root)
    compute.__globals__.update(Markup=Markup, render_stock_panels=lambda items, entries: (items, entries))
    calls = Counter()

    def browse(ids):
        if isinstance(ids, int):
            return NS(id=ids)
        return [NS(id=i) for i in ids]

    def warehouse(records, free):
        for product in records if isinstance(records, list) else [records]:
            vars(product).update(free_qty=free, qty_available=7, rm_low_stock_min=2,
                                 is_storable=True, uom_id=NS(name='unit'))
        return records

    def search(domain):
        calls['move_searches'] += 1
        company = domain[0][2]
        person = NS(display_name='test')
        other = NS(id=1, order_id=NS(name=str(company)), person_id=person)
        moves = Records(NS(rm_order_line_id=False, sale_line_id=other, state='waiting',
                           product_id=NS(id=i, display_name=str(i)))
                        for i in (3, 1, 3, 2) if i in domain[1][2])
        moves._fields = {'state': NS(_description_selection=lambda env: [('waiting', 'Waiting')])}
        return moves

    rows = Records()
    rows.env = {'product.product': NS(browse=browse), 'stock.move': NS(search=search)}
    for i in range(count):
        child = 2 + i % 2
        recipe = dict(product=1, name='rack', qty=1, children=[
            dict(product=child, name='pin', qty=2, children=[])])
        rows.append(NS(env=rows.env, rack_type='ribbon', company_id=NS(id=i//2%2+1),
                       _rm_tree_for_quantity=lambda r=recipe: r,
                       _rm_stock_product=lambda records, free=i//4%3: warehouse(records, free)))
    compute(rows)
    return [row.rm_stock_details for row in rows], calls


def preview(root, count=2000):
    compute = method('wizard/rm_bulk_production_preview.py', '_compute_summary', root)
    compute.__globals__.update(Markup=Markup)
    calls = Counter()

    class Products(list):
        def with_context(self, location):
            if location != 17:
                raise AssertionError(location)
            return self

        def with_company(self, company):
            if company != 1:
                raise AssertionError(company)
            return self

        def sorted(self, key):
            return sorted(self, key=lambda item: getattr(item, key))

        @property
        def free_qty(self):
            return self[0].free_qty

        def browse(self, ids):
            ids = [ids] if isinstance(ids, int) else ids
            if set(ids) & {2, 3}:
                calls['assembly_browse'] += 1
            return Products(NS(id=i, display_name='Item%s' % i, uom_id=NS(name='unit'),
                               is_storable=True, free_qty=int(i in (2, 3))) for i in ids)

    products = Products().browse([1])
    tree = {'children': [dict(product=i, qty=1, children=[dict(product=4, qty=2, children=[])])
                         for i in (2, 3, 2)]}
    lines = Records(NS(id=i, product_id=products[0], rm_supply_mode='mixed', product_uom_qty=1,
                       rm_snapshot=True, _rm_allocated_racks=lambda: 0, _rm_deposit_quantities=lambda: {},
                       _rm_preview_manufacturing_tree=lambda: tree) for i in range(count))
    lines.product_id = products
    lines.sorted = lambda fn: sorted(lines, key=fn)
    wizard = NS(selected_id=False, extra_ids=[], order_id=NS(company_id=1, warehouse_id=NS(lot_stock_id=NS(id=17)),
                            check_access=lambda mode: None, _rm_bulk_start_lines=lambda: lines))
    wizards = Records([wizard])
    wizards.env = {'product.product': Products()}
    compute(wizards)
    return (wizard.can_start, wizard.summary), calls


class ProductionBatch(unittest.TestCase):
    def test_sibling_assemblies_share_stock_once(self):
        (allowed, summary), calls = preview(ROOT, 2)
        self.assertTrue(allowed)
        self.assertIn('Item4 · 8 unit', summary)
        self.assertEqual(calls['assembly_browse'], 1)

    def test_stock_first_deposits_and_destination_order(self):
        (sequence, quantities, made), calls = production(ROOT, 6)
        self.assertEqual(sequence, [3, 0, 1, 2, 4, 5])
        self.assertEqual(quantities, {0: 1, 1: 2, 4: 1, 5: 2})
        self.assertEqual(made[0][1:], (1, [4, 5], False, []))
        self.assertEqual(made[1][1:], (6, [0, 1, 2, 3, 8, 9, 10, 11], False, [0, 1, 4, 5]))
        self.assertEqual(calls['quantity_writes'], 2)

    def test_commitment_order_and_company_warehouse_scope(self):
        result, calls = panels(ROOT, 12)
        self.assertEqual(calls['move_searches'], 2)
        for i, (items, entries) in enumerate(result):
            self.assertEqual([e[2] for e in entries], ['3', '1'] if i % 2 else ['1', '2'])
            self.assertEqual({e[0] for e in entries}, {str(i//2%2+1)})
            self.assertEqual(items[1]['available'], i//4%3)


if __name__ == '__main__':
    if len(sys.argv) == 2 and Path(sys.argv[1]).is_dir():
        for run in (production, panels, preview):
            before, old = run(Path(sys.argv[1]))
            after, new = run(ROOT)
            if before != after:
                raise AssertionError(run.__name__)
            print(run.__name__, '2000 rows identical', dict(old), dict(new))
    else:
        unittest.main()
