"""Validation shared by the public order form and its regression tests."""

import re

from ..tools.personnel_text import latin_digits

TEXT_LIMITS = {
    'customer_name': 120,
    'phone': 40,
    'email': 160,
    'person_name': 120,
    'bp_number': 40,
    'rank_name': 100,
    'unit_name': 160,
    'notes': 3000,
}
QUANTITIES = ('ribbon_qty', 'tunic_qty', 'meskit_qty')


def validate_order(values):
    cleaned = {}
    for name, limit in TEXT_LIMITS.items():
        value = str(values.get(name, '')).strip()
        if len(value) > limit:
            raise ValueError('Please shorten the text in the form and try again.')
        cleaned[name] = value
    if not cleaned['customer_name']:
        raise ValueError('Enter your name so we can contact you.')
    cleaned['phone'] = latin_digits(cleaned['phone'])
    if not re.fullmatch(r'[+()\d\s-]{7,40}', cleaned['phone'], flags=re.ASCII):
        raise ValueError('Enter a valid phone number, including the country code if outside Bangladesh.')
    if not 7 <= len(re.sub(r'\D', '', cleaned['phone'])) <= 15:
        raise ValueError('Enter a valid phone number.')
    if cleaned['email'] and not re.fullmatch(r'[^\s@]+@[^\s@]+\.[^\s@]+', cleaned['email']):
        raise ValueError('Check the email address.')
    for name in QUANTITIES:
        quantity = latin_digits(str(values.get(name, '0')).strip()) or '0'
        if not re.fullmatch(r'[0-9]{1,5}', quantity) or int(quantity) > 2000:
            raise ValueError('Enter a whole quantity between 0 and 2,000 for each rack type.')
        cleaned[name] = int(quantity)
    if not sum(cleaned[name] for name in QUANTITIES):
        raise ValueError('Choose at least one ribbon or medal rack.')
    cleaned['order_kind'] = values.get('order_kind', 'individual')
    if cleaned['order_kind'] not in ('individual', 'unit'):
        raise ValueError('Choose an individual or unit order.')
    if cleaned['order_kind'] == 'unit' and not cleaned['unit_name']:
        raise ValueError('Enter the unit or organisation name.')
    if values.get('consent') != 'yes':
        raise ValueError('Please agree that we may contact you about this order.')
    cleaned['bp_number'] = latin_digits(cleaned['bp_number'])
    return cleaned
