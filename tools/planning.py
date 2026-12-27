from math import ceil

INTENTS = {
    'margin': ('profit', 'margin', 'লাভ', 'মুনাফা'),
    'forecast': ('forecast', 'next month', 'demand', 'আগামী মাস', 'চাহিদা'),
    'duplicate': ('duplicate', 'ডুপ্লিকেট', 'একই নম্বর'),
    'awards': ('award', 'acquisition', 'অর্জন', 'পদক যাচাই'),
    'history': ('history', 'previous', 'আগে', 'ইতিহাস'),
    'stock': ('stock', 'shortage', 'স্টক', 'ঘাটতি'),
    'plan': ('production', 'manufacture', 'make', 'তৈরি', 'উৎপাদন'),
    'deliver': ('deliver', 'pending', 'বাকি', 'ডেলিভারি'),
}


def intent(text):
    text = (text or '').casefold()
    return next((k for k, words in INTENTS.items() if any(w in text for w in words)), None)


def leaves(node, qty=1):
    qty *= node.get('qty', 1)
    if not node.get('children'):
        yield node['product'], qty
    for child in node.get('children', []):
        yield from leaves(child, qty)


def shortfall(free, minimum, used, days):
    expected = used * days / 30
    return expected, max(0, minimum + expected - free)


def queue_day(units, capacity):
    return max(0, ceil(units / capacity) - 1)


def work_date(start, offset, schedule):
    """Count the first open day as day zero, skipping whole weeks at once."""
    from datetime import timedelta

    closed = {'daily': (), 'fri': (4,), 'fri_sat': (4, 5), 'sun': (6,)}[schedule]
    while start.weekday() in closed:
        start += timedelta(days=1)
    weeks, days = divmod(offset, 7 - len(closed))
    day = start + timedelta(weeks=weeks)
    while days:
        day += timedelta(days=1)
        if day.weekday() not in closed:
            days -= 1
    return day
