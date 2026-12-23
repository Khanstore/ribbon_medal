"""Run directly without Odoo. Database tests are in test_order_workflow.py."""
import importlib.util
from pathlib import Path
import unittest
from markupsafe import Markup

ROOT = Path(__file__).parents[1]
def load(name):
    spec = importlib.util.spec_from_file_location(name, ROOT / 'models' / (name + '.py'))
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module
math = load('reservation_math')
presentation = load('workflow_presentation')

class TestReservationHelpers(unittest.TestCase):
    def test_new_replacement(self):
        self.assertEqual(math.replacement_quantity(2, 0, 0), 2)
    def test_reuse_exclusive_supply(self):
        self.assertEqual(math.replacement_quantity(2, 0, 2), 0)
    def test_supply_already_needed_does_not_cover_transfer(self):
        self.assertEqual(math.replacement_quantity(2, 4, 4), 2)
    def test_partial_supply(self):
        self.assertEqual(math.replacement_quantity(3, 2, 4), 1)
    def test_recursive_recipe(self):
        child = {'product': 2, 'children': [{'product': 3, 'children': []}]}
        tree = {'product': 1, 'children': [child]}
        self.assertIs(math.recipe_node(tree, 2), child)
        self.assertIsNone(math.recipe_node(tree, 9))
    def test_clickable_reserved_and_escaped_product_names(self):
        button = Markup('<button class="rm-reservation-link" data-product-id="4">2.00</button>')
        result = str(presentation.render_rack_stock_summary('Shop',
            [('<script>bad</script>', 'A & B', '2', ['3', '1', button, '0'], '')],
            ['Item', 'Need', 'On hand', 'Free', 'Reserved', 'Waiting'], 'Note'))
        self.assertIn('data-product-id="4"', result)
        self.assertIn('&lt;script&gt;', result)
        self.assertNotIn('<script>', result)

if __name__ == '__main__':
    unittest.main()
