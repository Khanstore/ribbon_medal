"""Exercise actual model helpers with instrumented recordsets, without an Odoo server."""
import ast
import unittest
from pathlib import Path
from types import SimpleNamespace as Row


def extract(file, method, **scope):
    path = Path(__file__).resolve().parents[1] / file
    node = next(n for n in ast.walk(ast.parse(path.read_text()))
                if isinstance(n, ast.FunctionDef) and n.name == method)
    node.decorator_list = []
    exec(compile(ast.Module([node], type_ignores=[]), file, 'exec'), scope)
    return scope[method]


window = extract('tools/bulk_order.py', '_preparation_window')
next_page = extract('models/rm_bulk_order.py', '_next_preparation_window', _preparation_window=window)
exact = extract('models/rm_rack_line.py', '_find_exact_line_ids')
linked = extract('models/rm_bulk_order.py', '_linked_people')


class Records(list):
    def sorted(self, field):
        return Records(sorted(self, key=lambda row: getattr(row, field)))


class BatchTest(unittest.TestCase):
    def check_pages(self, count, sparse=False, step=50):
        rows = Records(Row(id=i, excluded=sparse and i % 9 == 0, pending_quantity_types=False,
                           _has_unprepared_requests=lambda i=i: not sparse or i % 17 == 0)
                       for i in range(1, count + 1))
        included = Records(r for r in rows if not r.excluded)
        selected = len(rows)

        def search(domain, order, limit):
            nonlocal selected
            self.assertEqual(domain[:2], [('bulk_id', '=', 3), ('excluded', '=', False)])
            self.assertEqual(domain[2][:2], ('id', '>'))
            self.assertEqual(order, 'id')
            page = Records(r for r in included if r.id > domain[2][2])[:limit]
            selected += len(page)
            return Records(page)

        order = Row(id=3, env={'rm.bulk.order.line': Row(search=search)})
        full = window(included, 0, 50)
        page = full
        done = []
        while page:
            done.extend(page[:step])
            if len(page) <= step:
                break
            page = next_page(order, done[-1], 50)
            self.assertEqual(page, window(included, done[-1], 50))
        self.assertEqual(done, full)
        return selected

    def test_two_thousand_rows(self):
        self.assertEqual(self.check_pages(2000), 3988)

    def test_gaps_pause_and_exact_boundary(self):
        self.check_pages(2000, sparse=True, step=11)
        for length in [0, 1, 50, 51, 100, 101]:
            self.check_pages(length)

    def test_stock_lookup_order_repeats_and_missing(self):
        searches = []
        def search_fetch(domain, fields):
            searches.append(domain)
            return [Row(identity_key=i, id=i * 10) for i in [2, 1]]
        model = Row(search_fetch=search_fetch, _key_for_award_ids=lambda ids: ids[0])
        rows = [Row(ids=[i]) for i in [1, 2, 1, 2, 1, 2]]
        self.assertEqual(exact(model, rows), [10, 20, 10, 20, 10, 20])
        self.assertEqual(searches, [[('identity_key', 'in', [1, 2])]])
        self.assertEqual(exact(model, rows + [Row(ids=[3])]), [])

    def test_existing_and_manual_owners(self):
        def search_fetch(domain, fields):
            self.assertEqual(domain, [('bulk_id', '=', 8), ('person_id', 'in', [1, 3, 4, 5])])
            return [Row(id=20, person_id=Row(id=3))]
        order = Row(id=8, ensure_one=lambda: None, env={'rm.bulk.order.line': Row(search_fetch=search_fetch)})
        rows = Row(person_id=Row(ids=[1]), selected_person_id=Row(ids=[3]))
        self.assertEqual(linked(order, rows, {'bp': {4}}, {'mobile': {4, 5}}), {3: 20})
