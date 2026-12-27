import base64
import binascii
import csv
import re
from collections import Counter
from datetime import date, datetime
from difflib import SequenceMatcher
from io import BytesIO, StringIO
from math import isfinite
from pathlib import PurePath
from time import monotonic
from zipfile import ZipFile

from odoo import Command, _, api, fields, models
from odoo.exceptions import UserError

from ..tools.personnel_docx import PersonnelWordError, read_personnel_docx
from ..tools.personnel_ocr import (
    OCR_LANGUAGES,
    PHOTO_SUFFIXES,
    PersonnelOCRError,
    read_personnel_pdf_page,
    read_personnel_photo,
)
from ..tools.personnel_text import (
    column_key,
    has_bangla,
    latin_digits,
    transliterate_name,
)

_MAX_ROWS = 2000
_MAX_COLUMNS = 64
_MAX_BYTES = 5 * 1024 * 1024
_MAX_OCR_PAGES = 5
_DESTINATIONS = [
    ('serial', 'Serial'),
    ('source_name', 'Name (English)'),
    ('source_name_bng', 'Name (Bangla)'),
    ('source_bp', 'BP / ID Number'),
    ('source_mobile', 'Mobile'),
    ('source_rank', 'Rank'),
    ('source_joining_date', 'Joining Date'),
    ('source_service_confirmation_date', 'Service Confirmation Date'),
    ('requested_qty', 'Rack Quantity (Ribbon)'),
    ('tunic_qty', 'Tunic Medal Quantity'),
    ('meskit_qty', 'Meskit Medal Quantity'),
    ('ribbon_qty', 'Ribbon Quantity'),
    ('extensions_per_rack', 'Extensions per Rack'),
    ('notes', 'Keep in Source Details'),
    ('ignore', 'Ignore'),
]
_HEADERS = {
    'no': 'serial',
    'sl': 'serial',
    'serial': 'serial',
    'serialnumber': 'serial',
    'name': 'source_name',
    'nameenglish': 'source_name',
    'nameenglishtransliteration': 'source_name',
    'personnelname': 'source_name',
    'namebangla': 'source_name_bng',
    'namebengali': 'source_name_bng',
    'banglaname': 'source_name_bng',
    'bengaliname': 'source_name_bng',
    'bp': 'source_bp',
    'bpnumber': 'source_bp',
    'idnumber': 'source_bp',
    'mobile': 'source_mobile',
    'mobilenumber': 'source_mobile',
    'mobilephone': 'source_mobile',
    'phone': 'source_mobile',
    'rank': 'source_rank',
    'rankenglish': 'source_rank',
    'designation': 'source_rank',
    'joiningdate': 'source_joining_date',
    'dateofjoining': 'source_joining_date',
    'servicejoiningdate': 'source_joining_date',
    'serviceconfirmationdate': 'source_service_confirmation_date',
    'confirmationdate': 'source_service_confirmation_date',
    'dateofserviceconfirmation': 'source_service_confirmation_date',
    'qty': 'requested_qty',
    'quantity': 'requested_qty',
    'rackqty': 'requested_qty',
    'rackquantity': 'requested_qty',
    'ribbonqty': 'ribbon_qty',
    'ribbonquantity': 'ribbon_qty',
    'tunicqty': 'tunic_qty',
    'tunicmedalquantity': 'tunic_qty',
    'tunicquantity': 'tunic_qty',
    'meskitqty': 'meskit_qty',
    'meskitmedalquantity': 'meskit_qty',
    'meskitquantity': 'meskit_qty',
    'extensions': 'extensions_per_rack',
    'extensionsperrack': 'extensions_per_rack',
}
_HEADERS.update(
    {
        column_key(key): value
        for key, value in {
            'ক্রমিক': 'serial',
            'ক্রমিক নং': 'serial',
            'ক্রমিক নম্বর': 'serial',
            'ক্রমঃ নং': 'serial',
            'ক্রম নং': 'serial',
            'নাম': 'source_name',
            'সদস্যের নাম': 'source_name',
            'বাংলা নাম': 'source_name_bng',
            'বিপি নাম্বার': 'source_bp',
            'বিপি নম্বর (ইংরেজি)': 'source_bp',
            'নাম (বাংলা)': 'source_name_bng',
            'নাম (ইংরেজি)': 'source_name',
            'বিপি': 'source_bp',
            'বিপি নং': 'source_bp',
            'বিপি নম্বর': 'source_bp',
            'আইডি নম্বর': 'source_bp',
            'মোবাইল': 'source_mobile',
            'মোবাইল নং': 'source_mobile',
            'মোবাইল নম্বর': 'source_mobile',
            'পদবী': 'source_rank',
            'পদবি': 'source_rank',
            'পদ': 'source_rank',
            'যোগদানের তারিখ': 'source_joining_date',
            'চাকরিতে যোগদানের তারিখ': 'source_joining_date',
            'চাকুরিতে যোগদানের তারিখ': 'source_joining_date',
            'স্থায়ীকরণের তারিখ': 'source_service_confirmation_date',
            'চাকরি স্থায়ীকরণের তারিখ': 'source_service_confirmation_date',
        }.items()
    }
)
_REVIEW_FIELDS = tuple(
    key for key, _label in _DESTINATIONS if key not in ('notes', 'ignore', 'requested_qty')
) + ('source_details',)
_DATE_FIELDS = {'source_joining_date', 'source_service_confirmation_date'}
_NUMBER_COLUMNS = {
    'serial',
    'source_bp',
    'source_mobile',
    'requested_qty',
    'ribbon_qty',
    'tunic_qty',
    'meskit_qty',
    'extensions_per_rack',
} | _DATE_FIELDS


def _same_columns(first, next_table, scanned):
    first, next_table = list(map(column_key, first)), list(map(column_key, next_table))
    if not scanned:
        return first == next_table
    return len(first) == len(next_table) and all(
        not (left and right) or SequenceMatcher(None, left, right).ratio() >= 0.65
        for left, right in zip(first, next_table)
    )


def _text(value):
    if value is None:
        return ''
    if isinstance(value, (datetime, date)):
        return value.isoformat()
    if isinstance(value, float) and value.is_integer():
        return str(int(value))
    return str(value).strip()


def _scan_serial(value):
    return latin_digits(value).strip(' ।|.')


def _looks_like_serial_column(rows):
    serials = [_scan_serial(row[0]) if row else '' for row in rows]
    offsets = Counter(
        int(serial) - position
        for position, serial in enumerate(serials)
        if re.fullmatch(r'[0-9]{1,5}', serial)
    )
    return max(offsets.values(), default=0) >= max(2, (len(rows) * 2 + 2) // 3)


class BulkOrderImport(models.TransientModel):
    _name = 'rm.bulk.order.import'
    _description = 'Map and Import Bulk Order Personnel'

    bulk_id = fields.Many2one('rm.bulk.order', required=True, readonly=True, ondelete='cascade')
    upload = fields.Binary(string='Personnel File', attachment=False)
    filename = fields.Char()
    file_type = fields.Selection(
        [('table', 'Spreadsheet'), ('word', 'Word'), ('pdf', 'PDF'), ('image', 'Image')],
        compute='_compute_file_type',
    )
    state = fields.Selection(
        [('upload', 'Upload'), ('map', 'Map Fields'), ('review', 'Review')], default='upload', required=True
    )
    ocr_language = fields.Selection(OCR_LANGUAGES, string='OCR Language', default='ben+eng', required=True)
    used_ocr = fields.Boolean(readonly=True)
    ocr_warnings = fields.Json(readonly=True)
    row_count = fields.Integer(readonly=True, string='Rows Found')
    data_rows = fields.Json()
    column_ids = fields.One2many('rm.bulk.order.import.column', 'wizard_id', string='Column Mapping')
    review_required = fields.Boolean(compute='_compute_review_required')
    review_line_ids = fields.One2many('rm.bulk.order.import.row', 'wizard_id', string='Review Personnel')
    review_confirmed = fields.Boolean(string='I checked the names, IDs, mobile numbers and dates')

    @api.depends('filename')
    def _compute_file_type(self):
        for wizard in self:
            suffix = PurePath(wizard.filename or '').suffix.lower()
            wizard.file_type = (
                'image'
                if suffix in PHOTO_SUFFIXES
                else 'pdf'
                if suffix == '.pdf'
                else 'word'
                if suffix == '.docx'
                else 'table'
            )

    @api.depends('used_ocr', 'data_rows', 'column_ids.destination', 'column_ids.column_index')
    def _compute_review_required(self):
        for wizard in self:
            indices = wizard.column_ids.filtered(lambda col: col.destination == 'source_name').mapped(
                'column_index'
            )
            wizard.review_required = (
                wizard.used_ocr
                or 'source_name_bng' in wizard.column_ids.mapped('destination')
                or any(
                    has_bangla(_text(row[index]))
                    for row in (wizard.data_rows or [])
                    for index in indices
                    if 0 <= index < len(row)
                )
            )

    def _ocr_path(self):
        return self.env['ir.config_parameter'].sudo().get_param('ribbon_medal.tesseract_path') or None

    def _read_csv(self, raw):
        content = raw.decode('utf-8-sig')
        try:
            dialect = csv.Sniffer().sniff(content[:8192], delimiters=',;\t')
        except csv.Error:
            dialect = csv.excel
        return csv.reader(StringIO(content), dialect=dialect, strict=True)

    def _read_xlsx(self, raw):
        from openpyxl import load_workbook

        with ZipFile(BytesIO(raw)) as archive:
            if sum(item.file_size for item in archive.infolist()) > 48 * 1024 * 1024:
                raise UserError(_('Use a smaller spreadsheet for this import.'))
        workbook = load_workbook(BytesIO(raw), read_only=True, data_only=True, keep_links=False)
        try:
            sheet = workbook.worksheets[0]
            if sheet.max_column and sheet.max_column > _MAX_COLUMNS:
                raise UserError(_('Use at most %s columns.', _MAX_COLUMNS))
            for cells in sheet.iter_rows(max_col=_MAX_COLUMNS):
                values = []
                for cell in cells:
                    text = _text(cell.value)
                    fmt = getattr(cell, 'number_format', '') or ''
                    if (
                        isinstance(cell.value, (int, float))
                        and text.isdecimal()
                        and re.fullmatch(r'0{2,24}', fmt)
                    ):
                        text = text.zfill(len(fmt))
                    values.append(text)
                while values and not values[-1]:
                    values.pop()
                yield values
        finally:
            workbook.close()

    def _read_docx(self, raw):
        def is_personnel_header(values):
            mapped = {_HEADERS.get(column_key(value)) for value in values}
            return bool(mapped & {'source_bp', 'source_mobile'}) and bool(
                mapped & {'source_name', 'source_name_bng', 'source_rank', 'serial'}
            )

        return read_personnel_docx(raw, column_key, is_personnel_header, _MAX_ROWS, _MAX_COLUMNS)

    def _read_pdf(self, raw):
        try:
            import pdfplumber
        except ImportError as error:
            raise UserError(
                _('Install pdfplumber in the Odoo Python environment to read PDF tables.')
            ) from error

        with pdfplumber.open(BytesIO(raw)) as document:
            if len(document.pages) > 50:
                raise UserError(_('Use a PDF with at most 50 pages.'))
            pages = []
            for page in document.pages:
                found = page.extract_tables()
                tables = [[[_text(cell) for cell in row] for row in table] for table in found]
                tables = [[row for row in table if any(row)] for table in tables]
                tables = [table for table in tables if len(table) > 1]
                if tables or found or (page.images and not page.chars):
                    pages.append((page, tables))
            pages = pages or [(page, []) for page in document.pages]
            scan_count = sum(not tables for _page, tables in pages)
            if scan_count > _MAX_OCR_PAGES:
                raise UserError(_('Use at most %s pages that need OCR in one PDF.', _MAX_OCR_PAGES))
            executable = self._ocr_path() if scan_count else None
            deadline = monotonic() + 90
            rows, warnings = [], []
            for page, tables in pages:
                if tables:
                    blocks = [(table, [[] for row in table]) for table in tables]
                else:
                    remaining = deadline - monotonic()
                    if remaining <= 0:
                        raise UserError(_('PDF OCR timed out. Upload fewer scanned pages at a time.'))
                    blocks = [read_personnel_pdf_page(page, self.ocr_language, executable, timeout=remaining)]
                for table, weak in blocks:
                    if rows and not _same_columns(rows[0], table[0], scan_count):
                        raise UserError(
                            _('Use a PDF whose personnel tables repeat the same column headings.')
                        )
                    start = 1 if rows else 0
                    rows.extend(table[start:])
                    warnings.extend(weak[start:])
                    if len(rows) > _MAX_ROWS + 1:
                        raise UserError(_('Import at most %s personnel rows per bulk order.', _MAX_ROWS))
        return rows, warnings if scan_count else None

    def _read_file(self):
        self.ensure_one()
        encoded = self.with_context(bin_size=False).upload
        suffix = PurePath(self.filename or '').suffix.lower()
        readers = {'.csv': self._read_csv, '.xlsx': self._read_xlsx, '.docx': self._read_docx}
        if suffix == '.doc':
            raise UserError(
                _('Open the file in Word and save it as Word Document (.docx), then upload it again.')
            )
        if not encoded or suffix not in readers.keys() | PHOTO_SUFFIXES | {'.pdf'}:
            raise UserError(_('Upload a DOCX, PDF, JPG, PNG, UTF-8 CSV, or XLSX personnel list.'))
        if len(encoded) > 4 * ((_MAX_BYTES + 2) // 3):
            raise UserError(_('Use a file no larger than 5 MB.'))
        try:
            raw = base64.b64decode(encoded, validate=True)
            if len(raw) > _MAX_BYTES:
                raise UserError(_('Use a file no larger than 5 MB.'))
            warnings = None
            if suffix == '.pdf':
                extracted, warnings = self._read_pdf(raw)
            elif suffix in PHOTO_SUFFIXES:
                extracted, warnings = read_personnel_photo(raw, self.ocr_language, self._ocr_path())
            else:
                extracted = readers[suffix](raw)
            rows = []
            for row in extracted:
                cells = [_text(cell) for cell in row]
                if warnings is None and not any(cells):
                    continue
                if len(cells) > _MAX_COLUMNS or any(len(cell) > 2000 for cell in cells):
                    raise UserError(_('Use up to %s columns and 2,000 characters per cell.', _MAX_COLUMNS))
                rows.append(cells)
                if len(rows) > _MAX_ROWS + 1:
                    raise UserError(_('Import at most %s personnel rows per bulk order.', _MAX_ROWS))
        except UserError:
            raise
        except (PersonnelOCRError, PersonnelWordError) as error:
            raise UserError(str(error)) from None
        except (ValueError, UnicodeError, binascii.Error, csv.Error):
            raise UserError(
                _('Check the file format and column headings before uploading it again.')
            ) from None
        except Exception as error:
            raise UserError(
                _('The personnel file could not be read. Verify its format and upload it again.')
            ) from error
        if len(rows) < 2:
            raise UserError(_('Include a column heading row followed by at least one person.'))
        return rows[0], rows[1:], warnings[1:] if warnings is not None else None

    def _open(self):
        self.ensure_one()
        title = _('Review Personnel') if self.state == 'review' else _('Map Personnel Columns')
        return {
            'type': 'ir.actions.act_window',
            'name': title,
            'res_model': self._name,
            'res_id': self.id,
            'views': [(False, 'form')],
            'target': 'new',
        }

    def action_read_file(self):
        self.ensure_one()
        self.check_access('write')
        self.bulk_id.check_access('write')
        headings, rows, warnings = self._read_file()
        columns = []
        suggested = set()
        serial_detected = any(_HEADERS.get(column_key(name)) == 'serial' for name in headings)
        for index, name in enumerate(headings):
            destination = _HEADERS.get(column_key(name), 'notes')
            examples = [row[index] for row in rows if index < len(row) and row[index]]
            if (
                warnings is not None
                and index == 0
                and destination == 'notes'
                and not serial_detected
                and _looks_like_serial_column(rows)
            ):
                destination = 'serial'
            if destination == 'source_name' and examples and all(map(has_bangla, examples)):
                destination = 'source_name_bng'
            if destination != 'notes' and destination in suggested:
                destination = 'notes'
            suggested.add(destination)
            columns.append(
                Command.create(
                    {
                        'column_index': index,
                        'label': name or _('Column %s', index + 1),
                        'example': examples[0][:160] if examples else '',
                        'destination': destination,
                    }
                )
            )
        self.write(
            {
                'column_ids': [Command.clear(), *columns],
                'data_rows': rows,
                'row_count': len(rows),
                'used_ocr': warnings is not None,
                'ocr_warnings': warnings or [],
                'review_line_ids': [Command.clear()],
                'review_confirmed': False,
                'state': 'map',
            }
        )
        return self._open()

    def _mapped_rows(self):
        self.ensure_one()
        fields_to_map = Counter(self.column_ids.mapped('destination'))
        if any(count > 1 for field, count in fields_to_map.items() if field not in ('notes', 'ignore')):
            raise UserError(_('Map each personnel field to one source column.'))
        if not (fields_to_map['source_bp'] or fields_to_map['source_mobile']):
            raise UserError(_('Map the BP / ID Number or Mobile column.'))
        if not isinstance(self.data_rows, list) or not 0 < len(self.data_rows) <= _MAX_ROWS:
            raise UserError(_('Read a personnel file before importing the mapped rows.'))
        columns = [(col.column_index, col.destination, col.label) for col in self.column_ids]
        quantities = self.bulk_id._default_quantities()
        used_ocr = self.used_ocr
        for serial, row in enumerate(self.data_rows, 1):
            vals = {} if used_ocr and fields_to_map['serial'] else {'serial': str(serial)}
            details = []
            for index, target, label in columns:
                value = _text(row[index]) if 0 <= index < len(row) else ''
                if not value or target == 'ignore':
                    continue
                if target in _NUMBER_COLUMNS:
                    value = latin_digits(value)
                if used_ocr:
                    if target == 'serial':
                        value = _scan_serial(value)
                    elif target in ('source_bp', 'source_mobile'):
                        value = ''.join(value.split())
                    elif target in _DATE_FIELDS and value in ('-', '–', '—'):
                        continue
                if target == 'notes':
                    details.append('%s: %s' % (label, value))
                elif target in (
                    'requested_qty',
                    'ribbon_qty',
                    'tunic_qty',
                    'meskit_qty',
                    'extensions_per_rack',
                ):
                    try:
                        number = float(value)
                        if not isfinite(number) or abs(number) > 10**7:
                            raise ValueError()
                        if target == 'extensions_per_rack':
                            if not number.is_integer():
                                raise ValueError()
                            number = int(number)
                        vals[target] = number
                    except ValueError:
                        vals[target] = -1
                        details.append('%s: %s' % (label, value))
                else:
                    vals[target] = value
            if has_bangla(vals.get('source_name')):
                vals.setdefault('source_name_bng', vals.pop('source_name'))
            if vals.get('source_name_bng') and not vals.get('source_name'):
                vals['source_name'] = transliterate_name(vals['source_name_bng'])
            if 'requested_qty' in vals:
                vals.setdefault('ribbon_qty', vals.pop('requested_qty'))
            for field, quantity in quantities.items():
                vals.setdefault('ribbon_qty' if field == 'requested_qty' else field, quantity)
            vals['source_details'] = '\n'.join(details)
            yield vals

    def action_review_people(self):
        self.ensure_one()
        self.check_access('write')
        if self.state != 'map':
            raise UserError(_('Map the personnel columns before reviewing the rows.'))
        commands = [Command.clear()]
        for index, values in enumerate(self._mapped_rows()):
            flags = []
            if self.used_ocr:
                weak = self.ocr_warnings[index] if index < len(self.ocr_warnings or []) else []
                columns = self.column_ids.filtered(
                    lambda col: col.column_index in weak and col.destination != 'ignore'
                )
                if columns:
                    flags.append(_('Check OCR for %s.', ', '.join(columns.mapped('label'))))
                if not re.fullmatch(r'[0-9]+', values.get('serial') or ''):
                    flags.append(_('Check the source serial.'))
                if not (values.get('source_bp') or values.get('source_mobile')):
                    flags.append(_('Check the missing BP number and mobile.'))
            commands.append(Command.create(dict(values, sequence=index + 1, warning=' '.join(flags))))
        self.write({'review_line_ids': commands, 'review_confirmed': False, 'state': 'review'})
        return self._open()

    def action_back_to_mapping(self):
        self.ensure_one()
        self.check_access('write')
        self.write({'state': 'map', 'review_confirmed': False})
        return self._open()

    def _reviewed_rows(self):
        lines = self.review_line_ids.filtered('include_row')
        if not lines or len(lines) > _MAX_ROWS:
            raise UserError(_('Include between 1 and %s personnel rows.', _MAX_ROWS))
        for line in lines:
            if not line.serial:
                raise UserError(_('Enter the source serial for included row %s.', line.sequence))
            if has_bangla(line.source_name):
                raise UserError(_('Check the English spelling for serial %s.', line.serial))
            yield dict({name: line[name] for name in _REVIEW_FIELDS}, rank_id=line.rank_id.id)

    def action_import(self):
        self.ensure_one()
        self.check_access('write')
        if self.state == 'map':
            if self.review_required:
                return self.action_review_people()
            rows = list(self._mapped_rows())
        elif self.state == 'review' and self.review_confirmed:
            rows = list(self._reviewed_rows())
        else:
            raise UserError(_('Complete the mapping and confirm the review before importing.'))
        self.bulk_id._import_rows(rows, PurePath(self.filename or 'Personnel').name)
        return self.bulk_id._open()


class BulkOrderImportColumn(models.TransientModel):
    _name = 'rm.bulk.order.import.column'
    _description = 'Bulk Personnel Import Column'
    _order = 'column_index, id'

    wizard_id = fields.Many2one('rm.bulk.order.import', required=True, ondelete='cascade')
    column_index = fields.Integer(required=True, readonly=True)
    label = fields.Char(required=True, readonly=True, string='Source Column')
    example = fields.Char(readonly=True)
    destination = fields.Selection(_DESTINATIONS, default='ignore', required=True, string='Map To')


class BulkOrderImportRow(models.TransientModel):
    _name = 'rm.bulk.order.import.row'
    _description = 'Review Bulk Personnel Before Import'
    _order = 'sequence, id'

    wizard_id = fields.Many2one('rm.bulk.order.import', required=True, ondelete='cascade')
    sequence = fields.Integer(readonly=True)
    include_row = fields.Boolean(string='Include', default=True)
    serial = fields.Char(string='Serial')
    source_name = fields.Char(string='Name (English)')
    source_name_bng = fields.Char(string='Name (Bangla)')
    source_bp = fields.Char(string='BP / ID Number')
    source_mobile = fields.Char(string='Mobile')
    source_rank = fields.Char(string='Rank from List')
    rank_id = fields.Many2one('rm.ranks', string='Confirmed Rank')
    source_joining_date = fields.Char(string='Joining Date')
    source_service_confirmation_date = fields.Char(string='Service Confirmation Date')
    ribbon_qty = fields.Float(string='Ribbon Quantity')
    tunic_qty = fields.Float(string='Tunic Medal Quantity')
    meskit_qty = fields.Float(string='Meskit Medal Quantity')
    extensions_per_rack = fields.Integer(string='Extensions per Rack')
    source_details = fields.Text(string='Source Notes')
    warning = fields.Text(string='Review Note', readonly=True)

    @api.onchange('source_name_bng')
    def _onchange_bangla_name(self):
        for line in self:
            if not line.source_name or line.source_name == transliterate_name(line._origin.source_name_bng):
                line.source_name = transliterate_name(line.source_name_bng)
