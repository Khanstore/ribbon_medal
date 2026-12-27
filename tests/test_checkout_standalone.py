"""Run checkout methods against lightweight records, without an Odoo registry."""
import ast
from pathlib import Path
from types import SimpleNamespace as NS
import unittest
from unittest.mock import MagicMock

ROOT = Path(__file__).resolve().parents[1]

def method(module, name):
    src = ast.parse((ROOT / 'models' / (module + '.py')).read_text())
    fn = next(node for node in ast.walk(src) if getattr(node, 'name', None) == name)
    ns = {'signature':lambda b: 'current', '_': lambda text, *a, **kw: text, 'UserError': ValueError}
    exec(compile(ast.Module([fn], type_ignores=[]), module, 'exec'), ns)
    return ns[name]

pay = method('sale_order_control', '_rm_collect_payment')
reserve = method('stock_move', '_rm_reserve_on_confirmation')

class Rows(list):
    def filtered(self, test):
        return Rows(r for r in self if test(r))

    def __sub__(self, other):
        return Rows(r for r in self if r not in other)

    def __getattr__(self, key):
        if len(self) != 1:
            raise AssertionError(key)
        return getattr(self[0], key)

    def mapped(self, field):
        return [getattr(row, field) for row in self]

    def with_user(self, user):
        return self

class TestCheckout(unittest.TestCase):
    def setUp(self):
        o = self.order = MagicMock(state='sale', invoice_status='to invoice')
        o.currency_id.is_zero.return_value = False
        b = self.bill = MagicMock(state='draft', move_type='out_invoice', amount_total=45,
            amount_residual=45, auto_post='no', partner_id=o.partner_invoice_id,
            currency_id=o.currency_id, company_id=o.company_id)
        b.invoice_line_ids.sale_line_ids.order_id = o
        b.action_post.side_effect = lambda: setattr(b, 'state', 'posted')
        b.action_register_payment.return_value = 'register'
        o.env['rm.invoice.review']._open.return_value = 'review'
        o.invoice_ids = Rows([b])
        self.approval = NS(bill_id=b, fingerprint='current')
        o._create_invoices.return_value = Rows([b])

    def test_create_post_register(self):
        self.order.invoice_ids = Rows()
        self.assertEqual(pay(self.order), 'review')
        self.bill.action_post.assert_not_called()
        self.order.invoice_ids = Rows([self.bill])
        self.assertEqual(pay(self.order,self.approval), 'register')
        self.order._create_invoices.assert_called_once()
        self.bill.action_post.assert_called_once()

    def test_reuse_draft_on_retry(self):
        self.assertEqual(pay(self.order), 'review')
        self.assertEqual(pay(self.order,self.approval), 'register')
        self.bill.amount_residual = 17
        self.assertEqual(pay(self.order), 'register')
        self.bill.action_post.assert_called_once()
        self.order._create_invoices.assert_not_called()

    def test_paid(self):
        self.bill.state, self.bill.amount_residual, self.bill.payment_state = 'posted', 0, 'paid'
        self.order.invoice_status = 'invoiced'
        self.assertEqual(pay(self.order)['params']['message'], 'Already paid.')
        self.bill.action_register_payment.assert_not_called()

    def test_shared(self):
        self.bill.invoice_line_ids.sale_line_ids.order_id = object()
        self.assertEqual(pay(self.order)['res_model'], 'account.move')
        self.bill.action_post.assert_not_called()

    def test_not_invoiceable(self):
        self.order.invoice_ids = Rows()
        self.order.invoice_status = 'no'
        with self.assertRaises(ValueError):
            pay(self.order)
        self.order._create_invoices.assert_not_called()

    def test_cancelled_only(self):
        self.order.invoice_ids = Rows([NS(state='cancel')])
        self.assertEqual(pay(self.order), 'review')

    def test_stale_review(self):
        self.approval.fingerprint='previous'
        with self.assertRaises(ValueError):
            pay(self.order,self.approval)
        self.bill.action_post.assert_not_called()

    def test_credit(self):
        self.bill.move_type = 'out_refund'
        self.assertEqual(pay(self.order)['res_model'], 'account.move')
        self.bill.action_register_payment.assert_not_called()

    def test_reserve_matching_stock(self):
        for mode, filled in [('mixed',1), ('stock',1), ('stock',2), ('mixed',2), ('manufacture',0)]:
            line = MagicMock(rm_started=False,rm_supply_mode=mode,rm_snapshot={'tree':{'product':7}})
            line.product_id.id = 7
            line._rm_deposit_quantities.return_value = {}
            line._rm_write_control.side_effect = lambda vals: setattr(line,'rm_started',vals['rm_started'])
            move = MagicMock(rm_order_line_id=line,sale_line_id=line,state='confirmed',
                             product_id=line.product_id,product_uom_qty=2,quantity=filled)
            move._action_assign.side_effect = lambda: setattr(move,'state','assigned' if filled==2 else 'partially_available')
            reserve(Rows([move]))
            self.assertEqual(move._action_assign.called,mode!='manufacture')
            self.assertEqual(line.rm_started,mode=='stock' or filled==2)
