import re
import unicodedata
from collections import Counter
from datetime import datetime

from odoo import _, fields
from odoo.exceptions import UserError


def _identifier(value):
    return ''.join(
        str(unicodedata.decimal(char)) if char.isdecimal() else char for char in (value or '').strip()
    ).casefold()


def _mobile_key(value):
    number = re.sub(r'[\s().-]', '', _identifier(value))
    if re.fullmatch(r'01[0-9]{9}', number):
        return '+88' + number
    if re.fullmatch(r'(?:\+?880|00880)1[0-9]{9}', number):
        return '+' + number[-13:]
    if re.fullmatch(r'\+[1-9][0-9]{6,14}', number) and not number.startswith('+880'):
        return number
    return ''


def _rank_key(value):
    return re.sub(r'[^a-z0-9]', '', _identifier(value))


def _personnel_date(value, label):
    value = _identifier(value)
    # Excel date cells arrive as ISO timestamps, and text dates can be day-first.
    try:
        return datetime.fromisoformat(value).date()
    except ValueError:
        pass
    for date_format in ('%d/%m/%Y', '%d-%m-%Y', '%d.%m.%Y'):
        try:
            return datetime.strptime(value, date_format).date()
        except ValueError:
            continue
    raise UserError(_('%(field)s must be a valid date. Use DD/MM/YYYY or YYYY-MM-DD.', field=label))


_POLICE_RANK_CODES = {
    'constable': 'pc',
    'naik': 'nk',
    'nayek': 'nk',
    'assistantsubinspector': 'asi',
    'assistantsubinspectorasi': 'asi',
    'assistanttownsubinspector': 'atsi',
    'assistanttownsubinspectoratsi': 'atsi',
    'subinspector': 'si',
    'sergeant': 'sgt',
    'inspector': 'inspector',
}


_PREPARE_BATCH_SIZE = 50
_PREPARE_BATCH_SECONDS = 12
_PREPARE_FIELDS = {'prepare_cursor', 'prepare_attempted', 'prepare_total', 'prepare_duplicate_cache'}

RACK_TYPES = [('ribbon', 'Ribbons'), ('tunic_medal', 'Tunic Medals'), ('meskit_medal', 'Meskit Medals')]
QUANTITY_FIELDS = {'ribbon': 'requested_qty', 'tunic_medal': 'tunic_qty', 'meskit_medal': 'meskit_qty'}
RATE_MODES = [('auto', 'Auto'), ('individual', 'Individual'), ('average', 'Average')]


def _rack_award_index(lines):
    if not lines:
        return {}
    result = {}
    keys = set()
    for line in lines:
        key = line._bulk_design_key()
        saved = line.rm_bulk_attachment_plan
        if saved and saved.get('design') == list(key):
            result[key] = saved['awards']
        else:
            keys.add(key)
    keys.difference_update(result)
    if not keys:
        return result
    ribbons = lines.env['rm.rack.product'].search(
        [('product_id', 'in', [product for kind, product in keys if kind == 'ribbon'])]
    )
    for rack in ribbons:
        result['ribbon', rack.product_id.id] = [award.id for row in rack._get_own_rows() for award in row]
    medals = lines.env['rm.medal.rack'].search(
        [('product_id', 'in', [product for kind, product in keys if kind in ('tunic_medal', 'meskit_medal')])]
    )
    for rack in medals:
        kind = 'tunic_medal' if rack.part_id.size == 'l' else 'meskit_medal'
        result[kind, rack.product_id.id] = [row.award_id.id for row in rack.part_id.award_ids]
    return result


def _eligible_index(env, index, strict=False):
    # One prefetch for all distinct points, including saved attachment plans.
    ids = {key for points in index.values() for key in points}
    awards = {award.id: award for award in env['rm.prb'].browse(list(ids))}
    active = {}
    for key, points in index.items():
        selected = [i for i in points if awards[i]._rm_rate_enabled(key[0])]
        if strict and len(selected) != len(points):
            raise UserError(
                _('An award type changed after preparation. Run Refresh from Acquisitions before quoting.')
            )
        active[key] = selected
    return active


def _pack_duplicate_messages(messages):
    # Keep each translated description once, even for a large duplicate group.
    codes = {}
    rows = {}
    for row_id, issues in messages.items():
        if issues:
            rows[str(row_id)] = [codes.setdefault(text, len(codes)) for text in issues]
    return {'texts': list(codes), 'messages': rows}


def _batch_messages(cached, ids):
    rows = cached['messages']
    if 'texts' not in cached:  # Resume an order paused on 18.0.2.7.91.
        return {i: rows.get(str(i), []) for i in ids}
    texts = cached['texts']
    return {i: [texts[n] for n in rows.get(str(i), [])] for i in ids}


def _preparation_window(included, cursor, limit):
    window = []
    for line in included.sorted('id'):
        if line.id > cursor and (line.pending_quantity_types or line._has_unprepared_requests()):
            window.append(line.id)
            if cursor and len(window) > limit:
                break
    return window


def _rack_attachment_plan(rack, award_ids, person=None, ledger=None):
    counts = Counter(award_ids)
    if not counts:
        return []
    person = (person or rack.person_id).with_company(rack.company_id)
    if ledger is not None:
        entries = ledger.get(person.id, person.env['rm.acquisition'])
        if rack.rack_type == 'ribbon':
            rows = person._custom_ribbon_rows() or entries.filtered(
                lambda row: row.is_ribbon and row.add_to_ribbon
            )
        else:
            size = 'l' if rack.rack_type == 'tunic_medal' else 's'
            flag = 'add_to_big_medal' if size == 'l' else 'add_to_mini_medal'
            rows = person._custom_medal_rows(size) or entries.filtered(lambda r: r.is_medal and r[flag])
    elif rack.rack_type == 'ribbon':
        rows = person._custom_ribbon_rows() or person.env['rm.acquisition'].search(
            [('person_id', '=', person.id), ('is_ribbon', '=', True), ('add_to_ribbon', '=', True)]
        )
    else:
        rows = person._rm_medal_source_rows('l' if rack.rack_type == 'tunic_medal' else 's')
    plan = []
    for row in rows:
        award = row.award_id
        if counts[award.id]:
            attachment = row.attachment_id or award.attachment_id
            plan.append([award.id, attachment.device_product_tmpl_id.id or False, 1])
            counts[award.id] -= 1
    for award in rack.env['rm.prb'].browse([award_id for award_id, count in counts.items() if count]):
        plan.append([award.id, award.attachment_id.device_product_tmpl_id.id or False, counts[award.id]])
    return plan


def _rack_attachments(rack, award_ids, deposits=None):
    saved = rack.rm_bulk_attachment_plan
    if saved and saved.get('design') == list(rack._bulk_design_key()) and saved['awards'] == list(award_ids):
        plan = saved['items']
    else:
        plan = _rack_attachment_plan(rack, award_ids)
    products = Counter()
    # A deposited medal still needs its attachment.
    for _award_id, product_id, occurrences in plan:
        if product_id:
            products[rack.env['product.template'].browse(product_id)] += occurrences * rack.product_uom_qty
    return products


def _manual_rate(bulk, kind, rate, attachment=False):
    if bulk[kind + '_rate_mode'] == 'average':
        field = kind + ('_attachment_average_rate' if attachment else '_average_rate')
        value = bulk[field]
        return value if value or bulk[field + '_set'] else None
    if rate and (rate.individual_rate or rate.individual_rate_set):
        return rate.individual_rate
    return None


def _rack_point_price(line, award_ids, rates, strict, deposits):
    bulk = line.rm_bulk_line_id.bulk_id
    kind = line.rack_type
    quantity = line.product_uom_qty
    env = line.env
    counts = Counter(award_ids)
    values = {}
    for award_id in counts:
        rate = rates.get((kind, 'award', award_id))
        value = _manual_rate(bulk, kind, rate)
        if value is None:
            if strict:
                award = env['rm.prb'].browse(award_id)
                raise UserError(
                    _(
                        'Enter a rate for %(award)s in %(type)s.',
                        award=award.display_name,
                        type=_(dict(RACK_TYPES)[kind]),
                    )
                )
            return None
        values[award_id] = value
    if not counts:
        if strict:
            raise UserError(_('The prepared line has no rack points. Refresh from Acquisitions.'))
        return None
    if quantity <= 0:
        raise UserError(_('Rack quantities must be positive.'))
    amount = sum(count * values[key] for key, count in counts.items())
    if deposits and kind != 'ribbon':
        for award in env['rm.prb'].with_company(line.company_id).browse(list(deposits)):
            count = min(counts[award.id] * quantity, deposits[award.id])
            if count:
                deduction = line.company_id.currency_id._convert(
                    award._rm_deposit_rate(kind),
                    line.currency_id,
                    line.company_id,
                    fields.Date.to_date(line.order_id.date_order),
                    round=False,
                )
                amount -= count / quantity * min(values[award.id], deduction)
    for product, required in _rack_attachments(line, award_ids, deposits).items():
        value = _manual_rate(bulk, kind, rates.get((kind, 'attachment', product.id)), attachment=True)
        if value is None:
            if strict:
                raise UserError(
                    _(
                        'Enter an attachment rate for %(product)s in %(type)s.',
                        product=product.display_name,
                        type=_(dict(RACK_TYPES)[kind]),
                    )
                )
            return None
        amount += required / quantity * value
    return amount
