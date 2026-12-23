"""Run directly: python3 ribbon_medal/tests/test_recipe_math_standalone.py"""
import importlib.util
from pathlib import Path
import unittest

spec = importlib.util.spec_from_file_location('workflow_math', Path(__file__).parents[1] / 'models/workflow_math.py')
math = importlib.util.module_from_spec(spec)
spec.loader.exec_module(math)


def node(product, qty=1, children=None):
    return {'product': product, 'qty': qty, 'uom': 1, 'children': children or []}


class RecipeMathTest(unittest.TestCase):
    def setUp(self):
        # Part contains three ribbons; root contains three medals and backing/pin.
        self.recipe = node(100, children=[
            node(50, children=[node(1), node(2), node(3)]),
            node(11), node(12), node(13), node(21), node(22)])

    def test_multiple_racks_scale_every_material(self):
        result = math.scaled_recipe(self.recipe, 3)
        self.assertEqual(result['qty'], 3)
        self.assertEqual([n['qty'] for n in result['children']], [3] * 6)
        self.assertEqual([n['qty'] for n in result['children'][0]['children']], [3] * 3)

    def test_original_recipe_never_changes(self):
        result = math.scaled_recipe(self.recipe, 2)
        math.deduct_supplied_medals(result, {11: 1})
        self.assertEqual(self.recipe['qty'], 1)
        self.assertEqual(self.recipe['children'][1]['qty'], 1)

    def test_customer_example_only_shadhinata_medal_exempt(self):
        result = math.deduct_supplied_medals(self.recipe, {11: 1})
        self.assertEqual([n['qty'] for n in result['children']], [1, 0, 1, 1, 1, 1])
        self.assertEqual([n['qty'] for n in result['children'][0]['children']], [1, 1, 1])

    def test_one_supplied_medal_across_three_racks(self):
        result = math.deduct_supplied_medals(math.scaled_recipe(self.recipe, 3), {11: 1})
        self.assertEqual(result['children'][1]['qty'], 2)
        self.assertEqual(result['children'][0]['children'][0]['qty'], 3)

    def test_all_medals_supplied_keeps_ribbons_and_accessories(self):
        result = math.deduct_supplied_medals(math.scaled_recipe(self.recipe, 2), {11: 2, 12: 2, 13: 2})
        self.assertEqual([n['qty'] for n in result['children']], [2, 0, 0, 0, 2, 2])

    def test_repeated_medal_product_deducted_once(self):
        result = math.deduct_supplied_medals(node(100, children=[node(11), node(11)]), {11: 1})
        self.assertEqual(sum(n['qty'] for n in result['children']), 1)

    def test_excess_supplied_quantity_rejected(self):
        with self.assertRaises(ValueError):
            math.deduct_supplied_medals(self.recipe, {11: 2})

    def test_unrelated_supplied_medal_rejected(self):
        with self.assertRaises(ValueError):
            math.deduct_supplied_medals(self.recipe, {99: 1})

    def test_negative_supplied_quantity_rejected(self):
        with self.assertRaises(ValueError):
            math.deduct_supplied_medals(self.recipe, {11: -1})

    def test_invalid_rack_quantities_rejected(self):
        for qty in [0, -1, 1.5]:
            with self.subTest(qty=qty), self.assertRaises(ValueError):
                math.scaled_recipe(self.recipe, qty)

    def test_uom_ratios_are_preserved(self):
        recipe = node(100, children=[node(50, 2, [node(1, 0.04)])])
        result = math.scaled_recipe(recipe, 3)
        self.assertAlmostEqual(result['children'][0]['children'][0]['qty'], 0.24)

    def test_supplied_map_is_not_mutated(self):
        deposits = {11: 1}
        math.deduct_supplied_medals(self.recipe, deposits)
        self.assertEqual(deposits, {11: 1})


if __name__ == '__main__':
    unittest.main(verbosity=2)
