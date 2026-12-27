import csv
from io import StringIO
from math import isfinite
from pathlib import Path

from .point_rates import RATE_FIELDS

TEMPLATE = Path(__file__).resolve().parents[1] / 'data' / 'point_rates.csv'
HEADERS = ('External ID', 'Award', 'Ribbon', 'Tunic', 'Mini', 'Tunic deduction', 'Mini deduction')


def parse_rates(raw):
    if len(raw) > 2_000_000:
        raise ValueError('CSV exceeds 2 MB')
    text = raw.decode('utf-8-sig')
    sep = ';' if text.partition('\n')[0].count(';') > 0 else ','
    reader = csv.reader(StringIO(text, newline=''), delimiter=sep, strict=True)
    if tuple(next(reader, ())) != HEADERS:
        raise ValueError('Keep the original seven CSV column headings and order.')
    result = {}
    for line, row in enumerate(reader, 2):
        if not any(cell.strip() for cell in row):
            continue
        if len(row) != len(HEADERS):
            raise ValueError('Line %s needs seven columns.' % line)
        key = row[0].strip()
        if not key.startswith('ribbon_medal.ribbon_medal_prb_') or key in result:
            raise ValueError('Missing, invalid or repeated External ID on line %s.' % line)
        values = {}
        for field, cell in zip(RATE_FIELDS, row[2:]):
            if not cell.strip():
                continue
            try:
                value = float(cell.strip())
                if not isfinite(value) or value < 0:
                    raise ValueError()
            except ValueError:
                raise ValueError(
                    'Invalid amount on line %s. Use a nonnegative number without currency symbols.' % line
                )
            values[field] = value
        result[key] = values
    return result
