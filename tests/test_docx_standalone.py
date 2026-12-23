"""Run directly or with unittest discovery without an Odoo database."""
import importlib.util
from io import BytesIO
from pathlib import Path
import unittest
from xml.sax.saxutils import escape
from zipfile import ZipFile

ROOT = Path(__file__).parents[1]


def load(name, path):
    spec = importlib.util.spec_from_file_location(name, ROOT / path)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


word = load('word_reader', 'wizard/personnel_docx.py')
text = load('personnel_text', 'models/personnel_text.py')
HEADERS = ['ক্রমিক নং', 'নাম', 'বিপি নম্বর', 'মোবাইল নম্বর', 'পদবি']


def table(rows):
    return '<w:tbl>' + ''.join('<w:tr>' + ''.join(
        '<w:tc><w:p><w:r><w:t>%s</w:t></w:r></w:p></w:tc>' % escape(value)
        for value in row) + '</w:tr>' for row in rows) + '</w:tbl>'


def document(body):
    buffer = BytesIO()
    with ZipFile(buffer, 'w') as archive:
        archive.writestr('word/document.xml',
            '<w:document xmlns:w="http://schemas.openxmlformats.org/wordprocessingml/2006/main">'
            '<w:body>%s</w:body></w:document>' % body)
    return buffer.getvalue()


def read(raw, **kwargs):
    return word.read_personnel_docx(raw, text.column_key,
        lambda row: 'বিপি নম্বর' in row and 'নাম' in row, **kwargs)


class TestWordPersonnel(unittest.TestCase):
    def test_bengali_identifiers_and_repeat_headers(self):
        person = ['০০৭', 'মোঃ কামাল হোসেন', '০০১২৩৪৫৬৭৮', '০১৭১১২৩৪৫৬৭', 'কনস্টেবল']
        rows = read(document(table([['Unit roster'], HEADERS, person, HEADERS])
                             + table([HEADERS, person])))
        self.assertEqual(rows, [HEADERS, person, person])
        self.assertEqual(text.transliterate_name(rows[1][1]), 'Md. Kamal Hossain')
        self.assertEqual(text.latin_digits(rows[1][2]), '0012345678')
        self.assertEqual(text.police_rank_name(rows[1][4]), 'Constable')

    def test_2000_rows_and_limit(self):
        person = ['1', 'Name', '0012345678', '01711234567', 'Constable']
        self.assertEqual(len(read(document(table([HEADERS] + [person] * 2000)))), 2001)
        with self.assertRaisesRegex(word.PersonnelWordError, 'at most'):
            read(document(table([HEADERS] + [person] * 2001)))

    def test_merged_personnel_cell_rejected(self):
        xml = table([HEADERS, ['1', 'Name', '01', '01711', 'Constable']])
        xml = xml.replace('<w:tc><w:p><w:r><w:t>Name',
                          '<w:tc><w:tcPr><w:vMerge/></w:tcPr><w:p><w:r><w:t>Name')
        with self.assertRaisesRegex(word.PersonnelWordError, 'Unmerge'):
            read(document(xml))

    def test_different_heading_rejected(self):
        first = table([HEADERS, ['1', 'Name', '01', '01711', 'Constable']])
        second = table([HEADERS[::-1], ['Constable', '01711', '01', 'Name', '2']])
        with self.assertRaisesRegex(word.PersonnelWordError, 'same column'):
            read(document(first + second))

    def test_picture_only_and_corrupt_files(self):
        for raw in (document('<w:p/>'), b'invalid zip'):
            with self.assertRaises(word.PersonnelWordError):
                read(raw)

    def test_existing_name_and_manual_correction(self):
        bn = 'মোঃ কামাল হোসেন'
        self.assertEqual(text.imported_english_name('Md. Kamal Hossain', bn, 'Kamal Hosain'), 'Kamal Hosain')
        self.assertEqual(text.imported_english_name('Kamal Hussain', bn, 'Kamal Hosain'), 'Kamal Hussain')
        self.assertEqual(text.imported_english_name('Md. Kamal Hossain', bn), 'Md. Kamal Hossain')

    def test_word_runs_and_line_breaks(self):
        xml = table([HEADERS, ['1', 'কামাল হোসেন', '001', '017', 'কনস্টেবল']])
        xml = xml.replace('কামাল হোসেন</w:t>', 'কামাল</w:t><w:br/><w:t>হোসেন</w:t>')
        self.assertEqual(read(document(xml))[1][1], 'কামাল হোসেন')


if __name__ == '__main__':
    unittest.main()
