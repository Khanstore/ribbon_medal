"""Public order validation without an Odoo runtime."""
import ast
from pathlib import Path
import unittest

ROOT = Path(__file__).parents[1]
scope = {}
exec(compile((ROOT / 'models/personnel_text.py').read_text(), 'personnel_text.py', 'exec'), scope)
tree = ast.parse((ROOT / 'models/website_order_values.py').read_text())
tree.body = [node for node in tree.body if not isinstance(node, ast.ImportFrom)]
exec(compile(tree, 'website_order_values.py', 'exec'), scope)
validate = scope['validate_order']


class WebsiteOrderValues(unittest.TestCase):
    def values(self, **changes):
        return dict(customer_name='মোঃ কামাল', phone='০১৭১১২৩৪৫৬৭',
                    ribbon_qty='১', consent='yes', **changes)

    def test_bengali_and_leading_zeros(self):
        result = validate(self.values(bp_number='০০১২৩৪৫৬৭৮'))
        self.assertEqual(result['phone'], '01711234567')
        self.assertEqual(result['bp_number'], '0012345678')
        self.assertEqual(result['ribbon_qty'], 1)

    def test_only_allowlisted_fields_are_retained(self):
        result = validate(self.values(company_id=99, partner_id=4, state='processed'))
        self.assertNotIn('company_id', result)
        self.assertNotIn('partner_id', result)
        self.assertNotIn('state', result)

    def test_quantity_errors(self):
        for value in ('-1', '0.5', 'NaN', '2001', '1e3'):
            data = self.values()
            data['ribbon_qty'] = value
            with self.assertRaises(ValueError):
                validate(data)

    def test_no_products(self):
        data = self.values()
        data['ribbon_qty'] = '0'
        with self.assertRaises(ValueError):
            validate(data)

    def test_unit_requires_name(self):
        with self.assertRaises(ValueError):
            validate(self.values(order_kind='unit'))
        self.assertEqual(validate(self.values(order_kind='unit', unit_name='Unit A'))['unit_name'], 'Unit A')

    def test_contact_and_length_errors(self):
        for name, value in (('email', 'invalid'), ('phone', '<script>'),
                            ('notes', 'a' * 3001), ('customer_name', '')):
            data = self.values()
            data[name] = value
            with self.assertRaises(ValueError):
                validate(data)

    def test_consent_required(self):
        data = self.values()
        data.pop('consent')
        with self.assertRaises(ValueError):
            validate(data)


if __name__ == '__main__':
    unittest.main()
