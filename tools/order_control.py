import re
from urllib.parse import parse_qs, urlsplit

STAGES = [
    ('quote', 'Quotation'),
    ('confirmed', 'Confirmed'),
    ('production', 'In production'),
    ('partial', 'Partially ready'),
    ('ready', 'Ready'),
    ('done', 'Delivered'),
    ('cancel', 'Cancelled'),
]


def order_stage(state, statuses):
    if not statuses:
        return False
    live = set(statuses) - {'cancel'}
    if state == 'cancel' or not live:
        return 'cancel'
    if state in ('draft', 'sent'):
        return 'quote'
    if live == {'delivered'}:
        return 'done'
    if live <= {'ready', 'reserved', 'delivered'}:
        return 'ready'
    if live & {'partial', 'ready', 'reserved', 'delivered'}:
        return 'partial'
    return 'production' if 'production' in live else 'confirmed'


def scanned_id(text):
    if text.startswith(('https://', 'http://')):
        try:
            text = parse_qs(urlsplit(text).query).get('rm_scan', [''])[0]
        except ValueError:
            return None
    match = re.fullmatch(r'RM-([1-9][0-9]{0,9})', text, re.I)
    return int(match[1]) if match and int(match[1]) <= 2147483647 else None
