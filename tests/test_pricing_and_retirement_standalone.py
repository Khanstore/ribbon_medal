"""Exercise the release's model methods without an Odoo registry."""
import ast
import base64
import logging
import unittest
from datetime import date
from io import BytesIO
from pathlib import Path
from types import SimpleNamespace as NS

from PIL import Image

ROOT = Path(__file__).resolve().parents[1]


def method(file, name, **scope):
    tree = ast.parse((ROOT / 'models' / file).read_text())
    node = next(n for n in ast.walk(tree) if isinstance(n, ast.FunctionDef) and n.name == name)
    node.decorator_list = []
    exec(compile(ast.Module([node], type_ignores=[]), file, 'exec'), scope)
    return scope[name]


def template(prices):
    variants = []
    for size, price in prices.items():
        value = NS(attribute_id=NS(name='Size'), product_attribute_value_id=NS(name=size))
        variants.append(NS(lst_price=price, product_template_attribute_value_ids=[value]))
    result = NS(active=True, product_variant_ids=variants, attribute_line_ids=[True], display_name='Test')
    result.with_context = lambda **kwargs: result
    return result


def artwork(color):
    data = BytesIO()
    Image.new('RGB', (2, 2), color).save(data, format='PNG')
    return base64.b64encode(data.getvalue())


class Patch60Tests(unittest.TestCase):
    def test_variant_price_and_device_precedence(self):
        resolve = method('rm_prb.py', '_rack_component_price')
        custom = method('res_partner.py', '_custom_row_price')
        device = lambda n: NS(rm_device_rate=n, device_product_tmpl_id=NS(list_price=999))
        award = NS(ensure_one=lambda: None, _rm_rate_enabled=lambda k: True, rm_ribbon_rate=15, rm_tunic_rate=150, rm_mini_rate=125, ribbon_id=NS(ribbon_product_tmpl_id=template({'S': 8, 'L': 12})),
                   medal_id=NS(medal_product_tmpl_id=template({'L': 125, 'S': 85})), attachment_id=device(7))
        variant = method('rm_prb.py', '_variant_reference_price')
        self.assertEqual([variant(award,k) for k in ('ribbon','tunic_medal','meskit_medal')],[12,125,85])
        award._rack_component_price = lambda kind: resolve(award, kind)
        row = NS(award_id=award, attachment_id=device(3))
        for kind, expected in [('ribbon', 18), ('tunic_medal', 153), ('meskit_medal', 128)]:
            self.assertEqual(custom(None, row, kind), expected)
        row.attachment_id = False
        self.assertEqual(custom(None, row, 'meskit_medal'), 132)

    def test_retirement_anniversary(self):
        today = date(2026, 11, 30)
        compute = method('res_partner.py', '_compute_service_age', fields=NS(Date=NS(today=lambda: today)))
        for retirement, expected in [(date(2010, 4, 1), 9), (date(2010, 4, 2), 10),
                                     (False, 26), (date(2030, 1, 1), 26)]:
            person = NS(service_confirmation_date=date(2000, 4, 2), retirement_date=retirement)
            compute([person])
            self.assertEqual(person.service_age, expected)

    def test_repeat_award_overlays_are_per_occurrence_and_medals_have_no_overlay(self):
        scope = dict(base64=base64, Image=Image, BytesIO=BytesIO, _logger=logging.getLogger(__name__))
        class Renderer:
            _RIBBON_CELL_W = _MEDAL_CELL_W = 2
            _RIBBON_CELL_H = _MEDAL_CELL_H = 2
            _MEDAL_ROW_W = 4
            _RIBBON_BG = 'white'
            _rm_pil_available = lambda self: True
            _rm_new_canvas = method('rm_rack_image_mixin.py', '_rm_new_canvas', **scope)
            _rm_paste_cell = method('rm_rack_image_mixin.py', '_rm_paste_cell', **scope)
            _rm_finalize_image = method('rm_rack_image_mixin.py', '_rm_finalize_image', **scope)
        product = NS(image_1920=artwork('blue'))
        red, green = NS(image=artwork('red')), NS(image=artwork('lime'))
        award = NS(ribbon_id=NS(ribbon_product_tmpl_id=product), medal_id=NS(medal_product_tmpl_id=product),
                   attachment_id=red)
        ribbon = method('rm_rack_product.py', '_rm_render_rack_image')
        medal = method('rm_medal_rack.py', '_rm_render_rack_image')
        def pixels(encoded):
            img = Image.open(BytesIO(base64.b64decode(encoded))).convert('RGB')
            return img.getpixel((0, 0)), img.getpixel((3, 0))
        self.assertEqual(pixels(ribbon(Renderer(), [[award, award]], [[green, red]])), ((0,255,0), (255,0,0)))
        self.assertEqual(pixels(medal(Renderer(), [award, award])), ((0,0,255), (0,0,255)))
