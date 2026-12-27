from pathlib import Path
from unittest import TestCase
from xml.etree import ElementTree as ET

ROOT = Path(__file__).resolve().parents[1]


class TestRackPagination(TestCase):
    def test_production_group(self):
        report = ET.parse(ROOT / 'report/rack_order_templates.xml')
        table = report.find(".//table[@class='rack-production']")
        row = table.find("./tbody/tr[@t-foreach='rack_lines']")
        self.assertEqual(len(row.findall('td')), 5)
        self.assertFalse(row.findall('.//*[@t-att-rowspan]'))
        self.assertIsNotNone(row.find(".//table//tr[@t-foreach='components']"))
        self.assertIsNotNone(row.find(".//span[@t-field='line.price_subtotal']"))
        self.assertEqual(len(table.findall('./thead/tr/th')), 5)
