from hashlib import sha256

ACCESS = 'ribbon_medal.group_rm_sales,ribbon_medal.group_rm_delivery'


def signature(bill):
    return sha256(
        repr(
            (
                bill.id,
                bill.partner_id.id,
                bill.currency_id.id,
                bill.amount_total,
                bill.amount_tax,
                [
                    (l.id, l.name, l.quantity, l.price_unit, l.discount, l.tax_ids.ids, l.price_total)
                    for l in bill.invoice_line_ids
                ],
            )
        ).encode()
    ).hexdigest()
