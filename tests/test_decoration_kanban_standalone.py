"""Validate the decoration views against the model without importing Odoo."""
import ast
from pathlib import Path
import re
import unittest
from xml.etree import ElementTree as ET

ROOT = Path(__file__).resolve().parents[1]
VIEWS = ET.parse(ROOT / 'views/rm_decoration_views.xml')
MODEL = ast.parse((ROOT / 'models/rm_decoration.py').read_text())
CLASS = next(n for n in MODEL.body if isinstance(n, ast.ClassDef) and n.name == 'RmDecoration')
FIELDS = {n.targets[0].id for n in CLASS.body if isinstance(n, ast.Assign)
          and isinstance(n.value, ast.Call) and isinstance(n.value.func, ast.Attribute)
          and getattr(n.value.func.value, 'id', None) == 'fields'}


class DecorationCards(unittest.TestCase):
    def test_view_fields_exist(self):
        self.assertIn('from . import rm_decoration', (ROOT / 'models/__init__.py').read_text())
        for view in VIEWS.findall("./record[@model='ir.ui.view']"):
            self.assertEqual(view.find("field[@name='model']").text, 'rm.decoration')
            arch = view.find("field[@name='arch']")
            declared = {field.get('name') for field in arch.findall('.//field')}
            self.assertFalse(declared - FIELDS, (view.get('id'), declared - FIELDS))
            refs = set(re.findall(r'record\.(\w+)\.', ET.tostring(arch, encoding='unicode')))
            self.assertFalse(refs - declared, refs - declared)

    def test_image_selection(self):
        card = VIEWS.find(".//kanban/templates/t[@t-name='card']")
        branch = card.find(".//t[@t-if='record.is_medal.raw_value']")
        container = next(n for n in card.iter() if branch in list(n))
        medal, ribbon = list(container)
        self.assertIs(medal, branch)
        self.assertIn('t-else', ribbon.attrib)
        for node, kind in [(medal, 'medal'), (ribbon, 'ribbon')]:
            field = kind + '_image'
            selected, missing = list(node)
            self.assertEqual(selected.get('t-if'), 'record.' + field + '.raw_value')
            image, = selected.findall('field')
            self.assertEqual(image.get('name'), field)
            self.assertEqual(image.get('widget'), 'image')
            self.assertEqual(image.get('readonly'), '1')
            self.assertIn('t-else', missing.attrib)
            self.assertEqual(missing.text, 'No ' + kind + ' image')

    def test_existing_fields_and_action(self):
        action = VIEWS.find("./record[@id='action_rm_decoration']")
        self.assertEqual(action.find("field[@name='view_mode']").text, 'kanban,list,form')
        board = VIEWS.find('.//kanban')
        names = {f.get('name') for f in board.iter('field')}
        self.assertEqual(names, {'decoration_name', 'mission_name', 'attachment_id', 'is_medal',
                                 'is_ribbon', 'medal_image', 'ribbon_image'})
